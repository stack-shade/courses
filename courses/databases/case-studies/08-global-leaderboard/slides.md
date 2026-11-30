---
title: "Design a global leaderboard"
subtitle: "Sorted sets for speed, PostgreSQL for truth"
---

<!-- layout: title -->
# Design a global leaderboard
Exact ranks for 30 million players, rebuildable in minutes

???
A mobile game shows every player their rank after each match. We will serve ranks from sorted sets in an in-memory store, keep PostgreSQL as the source of truth, and make sure the fast layer can always be rebuilt. Treat it as a backend design interview.

---

<!-- layout: statement -->
# A B-tree finds a row fast but cannot count fast
Rank 15 million means walking 15 million index entries.

???
The top 100 is cheap in SQL: an index scan that stops early. A player's own rank needs a count of everyone ahead, and a B-tree keeps no counts in its inner pages. At around fifteen million entries per second, a deep rank takes about a second, thousands of times per second.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **80 M** match results per day, **4,600/s** at peak
- **18,400/s** board updates across four boards
- **~35,000/s** sorted-set operations at peak
- **~12 GB** of sorted sets at about 100 bytes per member

???
Each result updates four boards: season, daily, weekly and regional. Reads add about seventeen thousand commands per second. Our quick test on Redis 7.4 measured about 94 bytes per member, so twelve gigabytes covers every live board.

---

<!-- layout: diagram -->
# Architecture
```mermaid
flowchart LR
    GS["Game servers"] --> API["Score API"]
    API --> PG[("PostgreSQL")]
    API --> RS[("Sorted sets")]
    PG --> RL["Outbox relay"]
    RL --> RS
    CL["Clients"] --> BA["Board API"]
    BA --> RS
```
Writes go to PostgreSQL first; reads come from sorted sets.

???
Game servers submit results to the score API. It commits to PostgreSQL, then updates the sorted sets. If that second step fails, the outbox relay applies it. Clients read boards only from the sorted sets.

---

<!-- layout: code -->
# Best score, idempotently
```sql
INSERT INTO board_entries AS e
  (board_id, player_id, best_score, achieved_sec)
SELECT b.board_id, ins.player_id, ins.score, ins.sec
FROM ins CROSS JOIN unnest($7::text[]) AS b(board_id)
ON CONFLICT (board_id, player_id) DO UPDATE
SET best_score   = EXCLUDED.best_score,
    achieved_sec = EXCLUDED.achieved_sec
WHERE EXCLUDED.sort_key > e.sort_key;
```

???
The ins common table expression inserts the match result and returns nothing on a duplicate, so retries cannot double count. The upsert only replaces a player's entry when the new result ranks higher. sort_key is a generated column that both stores use to order players.

---

<!-- layout: numbers -->
# One number carries score and time
- **24 bits** best score, up to 16,777,215
- **28 bits** reversed seconds since season start, about 8.5 years
- **2^52 − 1** largest composite, exact as a double
- **Zero-padded ids** make byte order match numeric order

???
A sorted-set score is a double, exact for integers up to two to the fifty-three. We put the best score in the high bits and two to the twenty-eight minus one, minus the achievement second, in the low bits. Earlier achievement therefore means a bigger number.

---

<!-- layout: anim -->
# Ties: first to reach the score wins
```anim
{
  "type": "table",
  "title": "Composite scores and ranks",
  "columns": ["player", "best", "achieved_sec", "rank"],
  "frames": [
    { "rows": [["4242", "4870", "7842005", "?"], ["1730", "4870", "7841405", "?"], ["0125", "4875", "8000000", "?"]], "caption": "Three players. Two share a best score of 4870." },
    { "rows": [["0125", "4875", "8000000", "1"], ["1730", "4870", "7841405", "?"], ["4242", "4870", "7842005", "?"]], "highlightRows": [0], "caption": "The higher best score wins regardless of time." },
    { "rows": [["0125", "4875", "8000000", "1"], ["1730", "4870", "7841405", "2"], ["4242", "4870", "7842005", "3"]], "highlightRows": [1, 2], "caption": "Equal scores: 1730 got there ten minutes earlier and ranks higher." }
  ]
}
```

???
Player 125 has the highest score, so it ranks first no matter when it was reached. Players 1730 and 4242 tie on score. Player 1730 reached it six hundred seconds earlier, so its reversed time part is bigger and it ranks second.

---

<!-- layout: code -->
# Serving commands
```text
ZADD     lb:{alltime:s12} GT 1307541264170 000000004242
ZRANGE   lb:{alltime:s12} 0 99 REV WITHSCORES
ZREVRANK lb:{alltime:s12} 000000004242
ZRANGE   lb:{alltime:s12} r-5 r+5 REV WITHSCORES
ZMSCORE  lb:{alltime:s12} <friend ids>
ZCOUNT   lb:{alltime:s12} (1307549106175 +inf
```

???
ZADD with GT keeps the larger score, which matches the best-score rule. ZREVRANK gives an exact rank in logarithmic time. ZCOUNT on the raw score band gives a shared rank if the product wants one, two, two, four. GT and ZMSCORE need Redis 6.2 or later.

---

<!-- layout: statement -->
# Max is safe to replay in any order
ZADD GT keeps the larger score, so duplicates and reordering change nothing.

???
This is why the outbox relay can retry freely. Whether an update arrives once, twice or after a later one, the board ends at the maximum. The same property makes rebuild overlap harmless.

---

<!-- layout: diagram -->
# Daily and weekly windows
```mermaid
stateDiagram-v2
    [*] --> open
    open --> closing: window ends
    closing --> final: grace over, standings frozen
    final --> expired: key TTL
    expired --> [*]
```
Results count by finished_at in UTC, with 10 minutes of grace.

???
Each window is its own key, created by its first ZADD. After the window ends, slow game servers get ten minutes of grace. Then the close job freezes prize standings from PostgreSQL, not from memory, and the key expires two days later.

---

<!-- layout: bullets -->
# Rebuild from the source of truth
- Note outbox id W
- Stream entries from PostgreSQL into a rebuild key
- RENAME onto the live key, atomically
- Replay outbox from W with ZADD GT
- About 2 to 3 minutes for 30 M members (illustrative)

???
The hash tag in the key name puts the live and rebuild keys on the same node, which RENAME needs in a cluster. Results that arrive during the rebuild are in the outbox, and replaying them is harmless. The same replay repairs writes lost in a failover.

---

<!-- layout: compare -->
# At 10x and at 100x
## 10x: 300 M players
- Split one board by score range
- Rank = rank in shard + higher shards' counts
- Cache the top 100 for one second
## 100x
- Exact sets for the top few million
- Score histogram for everyone else
- Regional clusters, global top from regional tops

???
At ten times, one board no longer fits a comfortable single node, so we shard it by score band and add up counts. At a hundred times, exact ranks for everyone are not worth the cost, and a percentile is what most players care about anyway.

---

<!-- layout: quiz -->
# Why commit to PostgreSQL before updating the sorted set?
- The sorted set is slower to write
- So the board never shows a score the truth lacks (correct)
- ZADD cannot run inside a transaction
- PostgreSQL computes the rank

???
If the sorted set were written first and the database commit failed, players would see a score that does not exist in the source of truth. Committing first, with an outbox row, means every shown score is recorded, and missed updates are repaired by the relay.

---

<!-- layout: recap -->
# Recap
- SQL counts are O(rank); sorted sets rank in O(log N)
- PostgreSQL records each result once and decides prizes
- One composite score encodes best score and first-to-reach
- ZADD GT makes updates idempotent and order-free
- Windows close with grace; rebuild by RENAME plus replay

???
We serve ranks from sorted sets and keep PostgreSQL as the truth. Ties are settled by one number both stores agree on. Because the update rule is a maximum, retries, replays and rebuilds are all safe.
