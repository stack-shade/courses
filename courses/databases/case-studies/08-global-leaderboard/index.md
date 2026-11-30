---
title: "Design a global leaderboard"
slug: "08-global-leaderboard"
number: 8
level: "advanced"
summary: "Rank tens of millions of players in real time with sorted sets in an in-memory store, keep PostgreSQL as the source of truth, break ties deterministically, run daily and weekly boards, and rebuild the serving layer from the database when it fails."
afterLesson: "29-search-time-series-and-vector-databases"
estimatedMinutes: 60
status: "review"
sources:
  - title: "Redis documentation: sorted sets"
    url: "https://redis.io/docs/latest/develop/data-types/sorted-sets/"
  - title: "Redis command reference: ZADD"
    url: "https://redis.io/docs/latest/commands/zadd/"
  - title: "Redis command reference: ZRANGE"
    url: "https://redis.io/docs/latest/commands/zrange/"
  - title: "Redis documentation: persistence"
    url: "https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/"
  - title: "PostgreSQL documentation: INSERT and ON CONFLICT"
    url: "https://www.postgresql.org/docs/current/sql-insert.html"
  - title: "Skip lists: a probabilistic alternative to balanced trees (Pugh, CACM 1990)"
    url: "https://dl.acm.org/doi/10.1145/78973.78977"
---

## The problem

A mobile game has 50 million registered players and 10 million who play each day. After every match, the player sees a screen with three things: the top 100 players this season, their own rank ("you are #1,482,330"), and the five players just above and below them. There are also daily and weekly boards with prizes, and a board per region.

The first version stored scores in PostgreSQL and computed rank with a count:

```sql
SELECT count(*) + 1 AS rank
FROM board_entries
WHERE board_id = 'alltime:s12' AND sort_key > $1;
```

The top 100 is fast: an index scan that stops after 100 rows. The player's own rank is not. To answer "how many players are ahead of me?", the database walks every index entry above the player. For a player ranked 15 millionth, that is 15 million entries. At an illustrative 15 million index entries per second, the query takes about one second, and the result screen asks for it thousands of times per second at peak. A B-tree can find a row by key in a few page reads, but it does not keep counts in its inner pages, so it cannot jump to "the 15 millionth entry".

The structure that can is an **order-statistic** structure: a sorted structure that also knows how many elements sit below each node, so it can compute rank in logarithmic time. In-memory stores offer one ready-made: the **sorted set** in Redis (or compatible stores such as Valkey), built on a skip list with span counts. This case study uses a sorted set as the **serving layer**, keeps PostgreSQL as the **source of truth**, and designs the path between them so that the serving layer can always be rebuilt. It builds on [search, time-series and vector databases](../../lessons/29-search-time-series-and-vector-databases/index.md) and [NoSQL data models](../../lessons/28-nosql-data-models/index.md).

## Requirements

### Functional

- Submit a match result for a player: score from 0 to 16,777,215, once per match.
- Boards: season (all-time for the current season), daily (UTC day), weekly (ISO week), and season per region.
- Each board ranks players by their **best single-match score** in the board's window.
- Read: top 100; my rank and score; five neighbours above and below; my friends' ranks (up to 500 friends).
- **Ties**: players with equal best scores are ordered by who reached that score first. Product also wants an optional "shared rank" display (1, 2, 2, 4).
- At the end of each daily and weekly window, freeze final standings for prizes.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Rank read latency | p99 under 20 ms at the API | it is on the post-match screen |
| Update visibility | own rank reflects a new score within 1 s | players check immediately |
| Durability of results | no accepted result is lost | prizes depend on it |
| Prize correctness | final standings computed from the source of truth | money-like value, disputes |
| Recovery | serving layer rebuilt within 10 minutes | in-memory data can be lost |
| Availability | board reads degrade, never fail completely | a stale board beats an error |

## Estimates

Illustrative numbers.

**Rows and growth.**

- 10 M daily players × 8 matches = **80 M match results per day**.
- Average 80 M ÷ 86,400 ≈ 930 results per second; evening peak 5× ≈ **4,600 per second**.
- A season lasts 3 months; about 30 M distinct players appear on the season board.
- Board sizes: season 30 M members, regional season boards 30 M in total, daily about 10 M, weekly about 20 M.

**Writes.** Each result touches four boards (season, daily, weekly, regional season): 4,600 × 4 = **18,400 board updates per second** at peak, in both PostgreSQL and the sorted sets. Most PostgreSQL updates are no-ops, because a new result rarely beats the player's best.

**Reads.**

- 10 M players × 10 board views per day = 100 M views per day, about 5,800 per second at peak.
- Each view runs about 3 sorted-set commands (top 100, my rank, neighbours): **about 17,000 reads per second**.
- Together with writes, the serving layer handles about **35,000 operations per second** at peak.

**Memory for sorted sets.** A sorted set member costs its member string plus skip-list and hash-table overhead. In a quick test on Redis 7.4 with 1 million members of 12-character ids, `MEMORY USAGE` reported about 94 bytes per member; treat 100 bytes as a planning figure and measure your own.

- Season board: 30 M × 100 B ≈ 3 GB. Regional season boards: about 3 GB in total.
- Daily boards (today and yesterday kept): 2 × 1 GB. Weekly boards (this week and last): 2 × 2 GB.
- Total ≈ **12 GB**, comfortably in memory.

**PostgreSQL storage.**

- Match results: about 120 bytes per row including index entries: 80 M × 120 B ≈ **10 GB per day**. Kept 90 days in daily partitions: about 900 GB.
- Board entries: about 165 bytes per row with the primary key and rank index. Season board 30 M rows ≈ 5 GB. Daily and weekly entries are deleted after their final standings are frozen.

## API

Clients call an HTTP API. Results come only from authenticated game servers, never from game clients.

```http
POST /v1/matches/{matchId}/results        (game server only)
{ "playerId": 4242, "score": 4870, "finishedAt": "2026-11-30T18:20:05Z" }

GET /v1/boards/{boardId}/top?limit=100
GET /v1/boards/{boardId}/players/{playerId}?neighbours=5
GET /v1/boards/{boardId}/friends/{playerId}
```

Behind them, these are the transactions and commands.

**Submit a result (PostgreSQL, one transaction).** The match insert is idempotent on `(match_id, player_id, finished_at)`. The board upsert only replaces the stored best when the new result ranks higher.

```sql
BEGIN;
WITH ins AS (
  INSERT INTO match_results (match_id, player_id, season_id, score, finished_at)
  VALUES ($1, $2, $3, $4, $5)
  ON CONFLICT DO NOTHING
  RETURNING player_id, score,
            extract(epoch FROM finished_at - $6::timestamptz)::integer AS sec
)
INSERT INTO board_entries AS e (board_id, player_id, best_score, achieved_sec)
SELECT b.board_id, ins.player_id, ins.score, ins.sec
FROM ins CROSS JOIN unnest($7::text[]) AS b(board_id)
ON CONFLICT (board_id, player_id) DO UPDATE
SET best_score = EXCLUDED.best_score, achieved_sec = EXCLUDED.achieved_sec
WHERE EXCLUDED.sort_key > e.sort_key
RETURNING board_id, sort_key;
INSERT INTO leaderboard_outbox (board_ids, player_id, sort_key) VALUES ($7, $2, $8);
COMMIT;
```

Here `$6` is the season start, `$7` the list of board ids the result counts for, and `$8` the composite sort key computed by the API from the score and `sec` (defined in Data model).

**Update the serving layer (after commit).** One pipelined round trip:

```text
ZADD lb:{alltime:s12}       GT 1307541264170 000000004242
ZADD lb:{daily:2026-11-30}  GT 1307541264170 000000004242
ZADD lb:{weekly:2026-W49}   GT 1307541264170 000000004242
ZADD lb:{region:eu:s12}     GT 1307541264170 000000004242
```

**Read top 100, my rank, neighbours, friends.**

```text
ZRANGE    lb:{alltime:s12} 0 99 REV WITHSCORES
ZREVRANK  lb:{alltime:s12} 000000004242          -> r (0-based)
ZRANGE    lb:{alltime:s12} r-5 r+5 REV WITHSCORES   (clamp r-5 at 0)
ZMSCORE   lb:{alltime:s12} <friend ids ...>      then sort in the API
```

`ZADD` with `GT` and `ZMSCORE` need Redis 6.2 or later. `ZRANGE ... REV` replaces the older `ZREVRANGE`.

## Data model

### PostgreSQL: the source of truth

```sql
CREATE TABLE players (
  player_id    bigint      PRIMARY KEY,
  display_name text        NOT NULL,
  region       text        NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE seasons (
  season_id integer     PRIMARY KEY,
  starts_at timestamptz NOT NULL,
  ends_at   timestamptz NOT NULL,
  CHECK (starts_at < ends_at),
  CHECK (ends_at <= starts_at + interval '8 years')   -- keeps achieved_sec within 28 bits
);

CREATE TABLE match_results (
  match_id    uuid        NOT NULL,
  player_id   bigint      NOT NULL REFERENCES players,
  season_id   integer     NOT NULL REFERENCES seasons,
  score       integer     NOT NULL CHECK (score BETWEEN 0 AND 16777215),
  finished_at timestamptz NOT NULL,
  received_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (match_id, player_id, finished_at)
) PARTITION BY RANGE (finished_at);

CREATE TABLE match_results_2026_11_30 PARTITION OF match_results
  FOR VALUES FROM ('2026-11-30 00:00+00') TO ('2026-12-01 00:00+00');

CREATE TABLE boards (
  board_id  text        PRIMARY KEY,   -- 'alltime:s12', 'daily:2026-11-30'
  kind      text        NOT NULL CHECK (kind IN ('alltime', 'daily', 'weekly')),
  season_id integer     NOT NULL REFERENCES seasons,
  region    text,                      -- NULL for global boards
  opens_at  timestamptz NOT NULL,
  closes_at timestamptz,               -- NULL while the season is open
  grace     interval    NOT NULL DEFAULT interval '10 minutes',
  status    text        NOT NULL DEFAULT 'open'
              CHECK (status IN ('open', 'closing', 'final'))
);

CREATE TABLE board_entries (
  board_id     text    NOT NULL REFERENCES boards,
  player_id    bigint  NOT NULL REFERENCES players,
  best_score   integer NOT NULL CHECK (best_score BETWEEN 0 AND 16777215),
  achieved_sec integer NOT NULL CHECK (achieved_sec BETWEEN 0 AND 268435455),
  sort_key     bigint  GENERATED ALWAYS AS
                 (best_score::bigint * 268435456 + (268435455 - achieved_sec)) STORED,
  PRIMARY KEY (board_id, player_id)
);
CREATE INDEX board_entries_rank
  ON board_entries (board_id, sort_key DESC, player_id DESC);

CREATE TABLE board_final_standings (
  board_id   text    NOT NULL REFERENCES boards,
  rank       integer NOT NULL CHECK (rank > 0),
  player_id  bigint  NOT NULL REFERENCES players,
  best_score integer NOT NULL,
  PRIMARY KEY (board_id, rank),
  UNIQUE (board_id, player_id)
);

CREATE TABLE leaderboard_outbox (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  board_ids  text[] NOT NULL,
  player_id  bigint NOT NULL,
  sort_key   bigint NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
```

The match results primary key includes `finished_at` because PostgreSQL requires the partition key in every unique constraint on a partitioned table. That is safe for idempotency only because the game server sets `finished_at` once and sends the same value on every retry.

### The serving layer: sorted sets

| Key | Members | Score | Lifetime |
|---|---|---|---|
| `lb:{alltime:s12}` | 12-digit zero-padded player id | composite sort key | season plus 30 days |
| `lb:{daily:2026-11-30}` | same | same | 2 days after close |
| `lb:{weekly:2026-W49}` | same | same | 14 days after close |
| `lb:{region:eu:s12}` | same | same | season plus 30 days |

The braces are a **hash tag**: in a clustered deployment, only the text inside braces decides which node holds the key. A board's live key and its rebuild key (`lb:{alltime:s12}:rebuild`) therefore land on the same node, which an atomic `RENAME` between them requires.

## High-level design

```mermaid
flowchart LR
    GS["Game servers"] --> API["Score API"]
    API --> PG[("PostgreSQL: results, entries, outbox")]
    API --> RS[("Sorted sets, primary")]
    PG --> RELAY["Outbox relay"]
    RELAY --> RS
    RS --> RR[("Sorted sets, replica")]
    CL["Game clients"] --> RAPI["Board API"]
    RAPI --> RS
    RAPI --> RR
    JOB["Window close job"] --> PG
```

Writes go to PostgreSQL first, then to the sorted sets. Reads go only to the sorted sets: "my rank" goes to the primary so a player sees their new score at once, and top-100 lists can come from replicas. The outbox relay repairs any sorted-set update that failed after the database commit. The window close job computes prize standings from PostgreSQL, never from memory.

```mermaid
sequenceDiagram
    participant G as Game server
    participant A as Score API
    participant P as PostgreSQL
    participant R as Sorted sets
    participant O as Outbox relay
    G->>A: POST result, match 5f1c
    A->>P: insert result, upsert 4 entries, outbox row
    P-->>A: COMMIT ok
    A->>R: pipeline 4 x ZADD GT
    R-->>A: ok
    A-->>G: 202 accepted
    O->>P: read outbox since last id
    O->>R: replay ZADD GT, harmless if applied
```

The key property is in the last arrow. `ZADD ... GT` keeps the larger of the stored and new score. Taking a maximum gives the same answer in any order and any number of times, so the relay may replay events freely. Even if the API's own write and the relay's replay race, the board ends up with the correct best score.

## Deep dives

### Ranks, ties and the composite score

A sorted set orders members by a numeric score, and members with equal scores by their bytes. We want: higher best score first, and among equal scores, whoever got there first. A single number must carry both.

The score is a 64-bit floating-point number, which represents every integer exactly up to 2^53. Split that space into two fields:

- **High part: the best score**, 0 to 2^24 − 1 (16,777,215).
- **Low part: 2^28 − 1 minus the seconds since the season started.** 2^28 seconds is about 8.5 years, more than any season. Subtracting from the maximum turns "earlier" into "bigger".

```text
composite = best_score × 2^28 + (2^28 − 1 − achieved_sec)
max       = (2^24 − 1) × 2^28 + (2^28 − 1) = 2^52 − 1   < 2^53, exact as a double
```

The same formula is the generated `sort_key` column in PostgreSQL, so both stores order identically. For two players with the same score reached in the same second, the sorted set orders them by member bytes. In a descending command such as `ZRANGE ... REV`, that means **reverse** byte order. Zero-padding ids to 12 digits makes byte order equal numeric order, so the final tie-break is "higher player id first", and PostgreSQL matches it with `ORDER BY sort_key DESC, player_id DESC`.

```anim
{
  "type": "table",
  "title": "Building composite scores and ranks",
  "columns": ["player", "best", "achieved_sec", "composite", "rank"],
  "frames": [
    { "rows": [["4242", "4870", "7842005", "?", "?"], ["1730", "4870", "7841405", "?", "?"], ["0125", "4875", "8000000", "?", "?"]], "caption": "Three players. Two share a best score of 4870." },
    { "rows": [["4242", "4870", "7842005", "4870 x 2^28 + 260593450", "?"], ["1730", "4870", "7841405", "4870 x 2^28 + 260594050", "?"], ["0125", "4875", "8000000", "4875 x 2^28 + 260435455", "?"]], "highlight": [[0, 3], [1, 3], [2, 3]], "caption": "Low part is 2^28 - 1 minus achieved_sec, so earlier means bigger." },
    { "rows": [["0125", "4875", "8000000", "4875 x 2^28 + 260435455", "1"], ["1730", "4870", "7841405", "4870 x 2^28 + 260594050", "2"], ["4242", "4870", "7842005", "4870 x 2^28 + 260593450", "3"]], "highlightRows": [0], "caption": "Higher best score wins regardless of time: player 125 is first." },
    { "rows": [["0125", "4875", "8000000", "4875 x 2^28 + 260435455", "1"], ["1730", "4870", "7841405", "4870 x 2^28 + 260594050", "2"], ["4242", "4870", "7842005", "4870 x 2^28 + 260593450", "3"]], "highlightRows": [1, 2], "caption": "Equal scores: 1730 reached 4870 ten minutes earlier, so it ranks above 4242." }
  ]
}
```

Notice that the best score always dominates: no amount of time difference can lift a lower score above a higher one, because the low part is always smaller than 2^28.

**Rank queries.** `ZREVRANK` returns a 0-based position in descending order, in O(log N) time, because each skip-list link stores how many elements it skips. Add 1 for display. Neighbours are an index range around that rank. For the optional **shared rank** ("1, 2, 2, 4"), count players with a strictly higher *best score*, ignoring time: everyone with a raw score above 4870 has a composite of at least 4871 × 2^28, so `ZCOUNT key (1307549106175 +inf` plus 1 is the shared rank. That number is 4871 × 2^28 − 1, and the `(` makes the bound exclusive. That is also O(log N).

**Why `GT` gives the right tie behaviour.** A later match with the same score produces a *smaller* composite, because its achieved time is later. `ZADD ... GT` ignores it, so the player keeps their earlier timestamp. A higher score produces a bigger composite and replaces the old one. The PostgreSQL upsert has the same rule: `WHERE EXCLUDED.sort_key > e.sort_key`.

### The relational source of truth

Why keep PostgreSQL at all if the sorted sets answer every read? Because the sorted sets are the wrong place for three jobs:

1. **Durability.** Most in-memory stores replicate asynchronously. When a primary fails and a replica is promoted, the last moments of acknowledged writes can be lost. Persistence settings (append-only file with `fsync` every second, snapshots) narrow the window but do not close it. Prize money cannot depend on that window.
2. **Idempotency and audit.** `match_results` records each result exactly once, with its match id, so a retried submission cannot double count, and support can answer "why did my score not count?".
3. **Rebuild.** If the sorted sets are lost, corrupted, or need a new encoding, they must be recreated from somewhere authoritative.

The order of writes follows from this: **commit in PostgreSQL first, then update the sorted set.** If the API crashes between the two, the outbox row is already committed and the relay applies it within a second or two. The reverse order would let the board show a score that the source of truth never recorded.

PostgreSQL still answers some reads well. The top 100 is an index scan on `board_entries_rank` that stops after 100 rows. Friends lists of up to 500 players are a primary key lookup with `player_id = ANY($1)`. What it cannot do cheaply is deep rank, which is the reason the sorted sets exist.

### Time-window boards

Daily and weekly boards are separate keys with the window in the name. A result counts for a window by its `finished_at`, not by when it arrived, and each window has a lifecycle:

```mermaid
stateDiagram-v2
    [*] --> open
    open --> closing: closes_at reached
    closing --> final: grace over, standings frozen
    final --> expired: key TTL reached
    expired --> [*]
```

- **open.** Results with `finished_at` inside the window are applied to the board.
- **closing.** For 10 minutes of grace after the window ends, late results that finished inside the window are still accepted. This covers game servers that report slowly.
- **final.** The close job computes standings **from PostgreSQL** and stores them, then sets the board's status. Results arriving later still count for the season board, but not for this window.

```sql
INSERT INTO board_final_standings (board_id, rank, player_id, best_score)
SELECT board_id,
       row_number() OVER (ORDER BY sort_key DESC, player_id DESC),
       player_id, best_score
FROM board_entries
WHERE board_id = $1
ORDER BY sort_key DESC, player_id DESC
LIMIT 1000;
```

- **expired.** The sorted-set key gets `EXPIREAT` set to two days after close for daily boards, so "yesterday's board" still loads from memory. After that, the final standings table serves it. Daily `board_entries` rows are deleted in batches once final standings exist.

The new day's key does not need creating: the first `ZADD` creates it. The API computes the board ids for a result from `finished_at` in UTC, which also decides the weekly key by ISO week.

### Rebuilding the serving layer

Rebuild is a planned, rehearsed operation, not an emergency improvisation. It runs when a node is lost without a good replica, when reconciliation finds drift, or when the key layout changes.

```mermaid
flowchart TD
    A["Note outbox id W"] --> B["Stream board_entries from PostgreSQL"]
    B --> C["ZADD batches into the rebuild key"]
    C --> D["RENAME rebuild key onto live key"]
    D --> E["Replay outbox from W with ZADD GT"]
    E --> F["Reconcile a sample of players"]
```

1. Record the current outbox id, W. Every result committed after this point is in the outbox.
2. Read the board's entries with a server-side cursor, in batches of 10,000, and pipeline `ZADD` into `lb:{alltime:s12}:rebuild`. Live traffic keeps using the old key, if it still exists.
3. `RENAME` the rebuild key onto the live key. This is atomic: readers see either the old board or the complete new one.
4. Replay the outbox from W. Results that landed during the rebuild may already be in the snapshot; `ZADD ... GT` makes the overlap harmless.
5. Compare a random sample of 10,000 players between `ZSCORE` and `sort_key` in PostgreSQL. Zero differences is the pass mark.

How long does it take? Reading 30 M rows from PostgreSQL at an illustrative 1 M rows per second takes about 30 seconds. Loading 30 M members with pipelined `ZADD` at an illustrative 300,000 per second takes about 100 seconds. The season board is back in about **2 to 3 minutes**, and all boards together well inside the 10-minute target. During that time, the board API serves top-100 lists from PostgreSQL and shows "rank updating" instead of a deep rank.

The same procedure runs after a failover where the promoted replica may have missed the last second of writes: replay the outbox from a few minutes before the failover, and every lost `ZADD` returns.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Sorted-set primary fails | promoted replica misses recent writes | replay outbox from before the failover |
| API crashes after commit, before `ZADD` | board misses one update | outbox relay applies it within seconds |
| One board key gets all traffic | that node saturates | read top 100 from replicas; cache the top 100 for 1 s |
| Composite overflows 2^53 | silent rounding, wrong order | score and season length limits enforced by `CHECK` constraints |
| Clock differences between game servers | wrong tie order | use the game server's match end time, checked against receive time |
| Window boundary confusion | results in the wrong daily board | windows by `finished_at` in UTC, with grace and a final freeze |
| Cheated scores | wrong winners | results only from authenticated servers; review top ranks before prizes |
| Reconciliation finds drift | wrong ranks shown | rebuild the board from PostgreSQL |

The hot-key row deserves numbers. All updates and rank reads for the season board hit one key, so one node. At about 35,000 operations per second at peak, one node handles it, since each command is O(log N) on memory. The top-100 list is identical for every viewer, so a 1-second cache in the board API removes most of those reads. "My rank" needs the primary only right after the player's own match; otherwise a replica is fine.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| PostgreSQL only | one system, exact, durable | deep rank is O(rank) | under ~1 M players or top-N only |
| Sorted sets only | simplest fast path | results lost on failover; no audit | casual boards with no prizes |
| PostgreSQL truth plus sorted sets (chosen) | fast ranks, durable truth, rebuildable | two stores, outbox relay | large boards with prizes |
| Approximate rank (percentile buckets) | tiny memory, any scale | "top 12%" instead of an exact number | very large boards, deep ranks |
| Score-range sharded sets | spreads one board over many nodes | rank = sum of counts across shards | one board beyond one node |
| Periodic batch ranking | very cheap | ranks minutes or hours old | daily summaries only |

A useful hybrid shows exact ranks for the top million and a percentile for everyone else. Most players care whether they are in the top 10% or the top 50%, not whether they are 14,000,001st or 14,000,002nd.

## Evolution

**At 10× (46,000 results per second, 300 M season players).** One season board needs about 30 GB and about 350,000 operations per second at peak, beyond a comfortable single node. Split the board by score range: shard 0 holds scores above a threshold, shard 1 the next band, and so on. A player's rank is their rank within their shard plus the `ZCARD` of every higher shard, which the API caches for a second. PostgreSQL `board_entries` is partitioned by board and sharded by player id, and match results move to a log-structured or time-series store with daily partitions.

**At 100×.** Exact ranks for everyone are no longer worth their cost. Keep exact sorted sets for the top few million, and compute a score histogram every minute for the rest: rank ≈ number of players in higher buckets plus an interpolated position within the bucket. Regional boards run in each region's own serving cluster, while the global board is computed from regional top lists.

What does not change: the database records every result once, the sorted set is a rebuildable cache with a monotonic update rule, ties are decided by one number both stores agree on, and prizes are computed from the source of truth.

## Interview walkthrough

Frame this as a backend or database design interview. The interviewer wants to hear why a relational index cannot rank cheaply, how the serving layer stays correct, and what happens when it is lost.

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Best score or cumulative? Tie rule? Which windows? Prizes? Agree on best score, first-to-reach wins ties, daily and weekly prizes. |
| 5 to 10 min | Estimate | 80 M results per day, 4,600 per second peak, 18,400 board updates per second, 30 M players on the season board, about 12 GB of sorted sets. |
| 10 to 15 min | Why not SQL count | Rank by `count(*)` walks every entry above the player: about a second for rank 15 M. Sorted sets rank in O(log N). |
| 15 to 22 min | Data model | `match_results`, `board_entries` with generated `sort_key`, final standings, outbox; key naming with hash tags. |
| 22 to 30 min | Write path | Commit first, then `ZADD GT`; outbox relay; why max is safe to replay. Draw the sequence. |
| 30 to 40 min | Deep dives | Composite score maths and tie order; windows with grace and final standings; rebuild with `RENAME` and replay. |
| 40 to 45 min | Wrap-up | Hot key, failover, score-range sharding at 10×, histograms at 100×. |

Likely follow-up questions:

- **"What if scores are cumulative rather than best-of?"** Use `ZINCRBY` for the score part, but then the tie-break time changes on every increment, so the update becomes read-modify-write. Do it in a server-side script that reads the current total, adds, and writes the new composite atomically, and accept that replays are no longer harmless: deduplicate by match id first.
- **"How do you show a friend leaderboard?"** `ZMSCORE` for up to 500 friend ids on the season key, sort in the API, and compute each friend's global rank only if the screen needs it.
- **"What happens if the sorted set and the database disagree?"** The database wins. Reconciliation detects drift, and the rebuild procedure replaces the key atomically.

## Further reading

- [Redis: sorted sets](https://redis.io/docs/latest/develop/data-types/sorted-sets/): ordering rules, including how equal scores are ordered.
- [Redis: ZADD](https://redis.io/docs/latest/commands/zadd/): the `GT`, `LT`, `NX` and `XX` options and their version history.
- [Redis: ZRANGE](https://redis.io/docs/latest/commands/zrange/): index, score and reverse ranges, which replace older `ZREV*` range commands.
- [Redis: persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/): snapshots and append-only files, and what each can lose.
- [PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html): the conditional upsert used for best scores.
- [Skip lists: a probabilistic alternative to balanced trees](https://dl.acm.org/doi/10.1145/78973.78977): the data structure behind sorted sets.
