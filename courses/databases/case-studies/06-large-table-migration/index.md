---
title: "Migrate a billion-row table without downtime"
slug: "06-large-table-migration"
number: 6
level: "advanced"
summary: "Change a hot 1.2-billion-row table from integer to bigint keys and into partitions while it serves traffic, using expand and contract, trigger-based dual writes, a throttled batched backfill, checksum verification and a cutover you can roll back."
afterLesson: "25-inside-a-relational-database"
estimatedMinutes: 60
status: "review"
sources:
  - title: "PostgreSQL documentation: ALTER TABLE"
    url: "https://www.postgresql.org/docs/current/sql-altertable.html"
  - title: "PostgreSQL documentation: table partitioning"
    url: "https://www.postgresql.org/docs/current/ddl-partitioning.html"
  - title: "PostgreSQL documentation: explicit locking"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "PostgreSQL documentation: SELECT, the locking clause"
    url: "https://www.postgresql.org/docs/current/sql-select.html"
  - title: "PostgreSQL documentation: ALTER SEQUENCE"
    url: "https://www.postgresql.org/docs/current/sql-altersequence.html"
  - title: "Online migrations at scale (Stripe engineering blog)"
    url: "https://stripe.com/blog/online-migrations"
---

## The problem

A chat product stores every message in one PostgreSQL table, `messages`. It has 1.2 billion rows. Its primary key is `id serial`, a 4-byte integer, and the largest id issued so far is 1.62 billion. A 4-byte signed integer stops at 2,147,483,647. When the sequence passes that number, every insert fails, and nobody can send a message.

At 4 million new messages per day, the remaining 527 million ids last about **132 days**. That sounds like plenty. It is not, because the obvious fix does not work on a table this size:

```sql
ALTER TABLE messages ALTER COLUMN id TYPE bigint;
```

Changing `integer` to `bigint` changes the on-disk format, so PostgreSQL rewrites the whole table and rebuilds every index, while holding an `ACCESS EXCLUSIVE` lock. That lock blocks reads as well as writes. At an illustrative 300 MB/s, rewriting 1.1 TB of heap takes about an hour, and index rebuilds add more. The product would be down for one to two hours, and the replicas would then receive a terabyte of WAL in one burst.

While the table is being touched, the team also wants to fix a second problem: retention. Messages older than three years are deleted nightly with `DELETE`, which leaves dead rows for vacuum to clean and bloats the table. If the table were **partitioned** by id range, old data could be removed by dropping a whole partition, which is almost free.

So the job is: change the key type and the storage layout of a 1.2-billion-row table that serves 12,000 reads per second, with at most a few seconds of blocked writes, and with a way back at every step. This case study builds on [schema migrations](../../lessons/10-schema-migrations/index.md), [locking](../../lessons/18-locking-and-deadlocks/index.md) and [inside a relational database](../../lessons/25-inside-a-relational-database/index.md).

## Requirements

### Functional

- New table: `id bigint`, range-partitioned by `id` in blocks of 100 million.
- Same columns and same query behaviour for the application.
- Every row present and identical at cutover, including rows inserted, edited or deleted during the migration.
- Retention by dropping old partitions after the migration.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Blocked writes | under 5 s in total, at cutover only | users notice failed sends quickly |
| Read latency | p99 within 20% of normal during backfill | conversation pages must stay fast |
| Replica lag | under 10 s throughout | reads go to replicas |
| Correctness | zero row differences, proven | messages are user data |
| Reversibility | rollback in under 1 minute until the contract step | cutover bugs show up under real traffic |
| Deadline | contract step done before ids reach 2,147,483,647 | the old table cannot take larger ids |

## Estimates

Illustrative numbers for this table.

**Rows and growth.**

- 1.2 billion rows; ids issued up to 1.62 billion (gaps come from rolled-back inserts and deletions).
- 4 M inserts per day: 46 per second on average, about 400 per second at peak.
- About 30 updates per second (edits and soft deletes).
- Remaining ids: 2,147,483,647 − 1,620,000,000 ≈ 527 M, so about **132 days** of runway.

**Row and index size.**

- Average message row, including the 24-byte tuple header: about 900 bytes. Heap: 1.2 B × 900 B ≈ **1.1 TB**.
- Primary key B-tree: about 22 bytes per entry including page overhead, so about 26 GB. The `(conversation_id, id)` index: about 28 bytes per entry, about 34 GB.
- A useful detail: on 64-bit machines, PostgreSQL pads index tuples and many heap columns to 8-byte boundaries. In this table, `id` is followed by a `bigint` column, so the 4-byte `integer` already sits next to 4 bytes of padding. Switching to `bigint` costs almost no space here. Check your own column order before assuming the same.

**Query load.**

- 12,000 reads per second at peak, mostly "latest 50 messages in a conversation", served by the `(conversation_id, id)` index.
- Point reads by id: about 500 per second.

**Backfill cost.**

- Copying a row into the new table writes the heap tuple and its primary key entry to the WAL: about 1 KB per row, or **1.2 TB of WAL** for the whole copy. Full-page images after checkpoints add more, so plan for about 1.5 TB.
- Replicas must replay that WAL. If they comfortably replay 40 MB/s on top of normal traffic (illustrative), a budget of 25 MB/s for the backfill gives 1.5 TB ÷ 25 MB/s = 60,000 s ≈ **17 hours** of copy time. With automatic pauses during peaks, plan for two to three days.
- In batches of 5,000 rows: 240,000 batches, each writing about 5 MB of WAL. At 25 MB/s that is about 5 batches per second.

**Disk.** The new table needs another 1.1 TB plus about 60 GB of indexes until the old one is dropped. The volume is 4 TB with 1.6 TB used, so there is room. Check this first: running out of disk mid-migration is the most common way these projects fail.

## API

Six statements carry the migration. Each is safe to run while the application serves traffic.

**1. Install dual writes.** A trigger copies every insert, update and delete on the old table to the new one, in the same transaction.

```sql
CREATE TRIGGER messages_sync
AFTER INSERT OR UPDATE OR DELETE ON messages
FOR EACH ROW EXECUTE FUNCTION messages_sync();
```

**2. Copy one backfill batch.** The worker repeats this for consecutive id ranges.

```sql
INSERT INTO messages_new
  (id, conversation_id, sender_id, body, created_at, edited_at, deleted)
SELECT id, conversation_id, sender_id, body, created_at, edited_at, deleted
FROM messages
WHERE id >= $1 AND id < $2
ORDER BY id
FOR SHARE
ON CONFLICT (id) DO NOTHING;
```

**3. Verify one chunk.** Run on a replica, in one snapshot, for both tables.

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT count(*) AS n, md5(string_agg(t::text, ',' ORDER BY t.id)) AS h
FROM (SELECT id, conversation_id, sender_id, body, created_at, edited_at, deleted
      FROM messages WHERE id >= $1 AND id < $2) AS t;
SELECT count(*) AS n, md5(string_agg(t::text, ',' ORDER BY t.id)) AS h
FROM (SELECT id, conversation_id, sender_id, body, created_at, edited_at, deleted
      FROM messages_new WHERE id >= $1 AND id < $2) AS t;
COMMIT;
```

**4. Build secondary indexes without long locks.** An index on a partitioned table cannot be built `CONCURRENTLY` in one step, so you create it on the parent only, build each partition's index concurrently, and attach them.

```sql
CREATE INDEX messages_new_conversation ON ONLY messages_new (conversation_id, id);
CREATE INDEX CONCURRENTLY messages_new_p00_conversation
  ON messages_new_p00 (conversation_id, id);
ALTER INDEX messages_new_conversation
  ATTACH PARTITION messages_new_p00_conversation;
-- repeat for each partition; the parent index becomes valid
-- when every partition has an attached index
```

**5. Cut over.** One short transaction swaps names and turns the sync around.

```sql
BEGIN;
SET LOCAL lock_timeout = '2s';
LOCK TABLE messages, messages_new IN ACCESS EXCLUSIVE MODE;
DROP TRIGGER messages_sync ON messages;
ALTER TABLE messages RENAME TO messages_old;
ALTER TABLE messages_new RENAME TO messages;
ALTER SEQUENCE messages_id_seq AS bigint;
ALTER SEQUENCE messages_id_seq OWNED BY messages.id;
ALTER TABLE messages ALTER COLUMN id SET DEFAULT nextval('messages_id_seq');
CREATE TRIGGER messages_reverse_sync
AFTER INSERT OR UPDATE OR DELETE ON messages
FOR EACH ROW EXECUTE FUNCTION messages_reverse_sync();
COMMIT;
```

**6. Roll back** (until the contract step). The same swap in reverse.

```sql
BEGIN;
SET LOCAL lock_timeout = '2s';
LOCK TABLE messages, messages_old IN ACCESS EXCLUSIVE MODE;
DROP TRIGGER messages_reverse_sync ON messages;
ALTER TABLE messages RENAME TO messages_new;
ALTER TABLE messages_old RENAME TO messages;
ALTER SEQUENCE messages_id_seq OWNED BY messages.id;
CREATE TRIGGER messages_sync
AFTER INSERT OR UPDATE OR DELETE ON messages
FOR EACH ROW EXECUTE FUNCTION messages_sync();
COMMIT;
```

## Data model

The existing table:

```sql
CREATE TABLE messages (
  id              serial      PRIMARY KEY,
  conversation_id bigint      NOT NULL,
  sender_id       bigint      NOT NULL,
  body            text        NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  edited_at       timestamptz,
  deleted         boolean     NOT NULL DEFAULT false
);
CREATE INDEX messages_conversation ON messages (conversation_id, id);
```

The new table is partitioned by **id range**, not by `created_at`. That choice matters. PostgreSQL requires a primary key on a partitioned table to include the partition key. Partitioning by `id` keeps the primary key as plain `(id)`, so ids stay globally unique and a lookup by id touches one partition. Because ids come from a sequence, an id range is also roughly a time range, so retention can still drop the oldest partitions.

```sql
CREATE TABLE messages_new (
  id              bigint      NOT NULL,
  conversation_id bigint      NOT NULL,
  sender_id       bigint      NOT NULL,
  body            text        NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  edited_at       timestamptz,
  deleted         boolean     NOT NULL DEFAULT false,
  PRIMARY KEY (id)
) PARTITION BY RANGE (id);

-- 30 partitions of 100 M ids: room up to 3 billion; add more ahead of need
DO $$
BEGIN
  FOR i IN 0..29 LOOP
    EXECUTE format(
      'CREATE TABLE messages_new_p%s PARTITION OF messages_new
         FOR VALUES FROM (%s) TO (%s)',
      lpad(i::text, 2, '0'), i::bigint * 100000000, (i + 1)::bigint * 100000000);
  END LOOP;
END $$;
```

The sync trigger function. It is an `AFTER` trigger, so it sees the final row, and it runs inside the writer's transaction, so the two tables can never disagree about a committed change. The design assumes `id` is never updated.

```sql
CREATE FUNCTION messages_sync() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    DELETE FROM messages_new WHERE id = OLD.id;
    RETURN NULL;
  END IF;
  INSERT INTO messages_new
    (id, conversation_id, sender_id, body, created_at, edited_at, deleted)
  VALUES
    (NEW.id, NEW.conversation_id, NEW.sender_id, NEW.body,
     NEW.created_at, NEW.edited_at, NEW.deleted)
  ON CONFLICT (id) DO UPDATE SET
    conversation_id = EXCLUDED.conversation_id,
    sender_id       = EXCLUDED.sender_id,
    body            = EXCLUDED.body,
    created_at      = EXCLUDED.created_at,
    edited_at       = EXCLUDED.edited_at,
    deleted         = EXCLUDED.deleted;
  RETURN NULL;
END $$;
```

`messages_reverse_sync` is the mirror image: it writes from the new table into `messages_old`. Row-level triggers on partitioned tables need PostgreSQL 11 or later.

Two small bookkeeping tables make the migration resumable and auditable:

```sql
CREATE TABLE migration_progress (
  migration  text    PRIMARY KEY,
  next_id    bigint  NOT NULL,
  end_id     bigint  NOT NULL,
  batch_size integer NOT NULL,
  paused     boolean NOT NULL DEFAULT false,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE migration_checks (
  migration  text    NOT NULL,
  lo_id      bigint  NOT NULL,
  hi_id      bigint  NOT NULL,
  src_count  bigint  NOT NULL,
  dst_count  bigint  NOT NULL,
  src_hash   text    NOT NULL,
  dst_hash   text    NOT NULL,
  matched    boolean GENERATED ALWAYS AS
               (src_count = dst_count AND src_hash = dst_hash) STORED,
  checked_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (migration, lo_id)
);
```

## High-level design

The pattern is **expand and contract**. First you *expand*: add the new structure next to the old one and keep both correct. Then you *migrate*: copy history and switch reads and writes. Finally you *contract*: remove the old structure. Every phase can stop and wait, and every phase before contract can be undone.

```mermaid
stateDiagram-v2
    [*] --> Expand
    Expand --> Backfill: sync trigger live
    Backfill --> Verify: all ranges copied
    Verify --> Backfill: mismatch, recopy range
    Verify --> Index: all chunks match
    Index --> Cutover: indexes valid
    Cutover --> Observe: names swapped
    Observe --> Rollback: errors or slow queries
    Rollback --> Cutover: fixed
    Observe --> Contract: two clean weeks
    Contract --> [*]
```

Notice the two backward arrows. Verification can send a range back to be copied again, and observation can send the whole system back to the old table. The only one-way door is Contract, and it comes last.

The moving parts during the backfill:

```mermaid
flowchart LR
    APP["App"] --> OLD[("messages")]
    OLD -->|"trigger, same txn"| NEW[("messages_new")]
    BF["Backfill worker"] -->|"batches of 5,000"| NEW
    BF -->|"reads range"| OLD
    MON["Lag and latency signals"] --> BF
    REP[("Replica")] --> VER["Verifier"]
    VER --> CHK[("migration_checks")]
```

The application does not change at all until cutover, and even then only the table behind the name changes. The trigger keeps new writes in sync. The backfill worker copies history. The verifier compares the two tables on a replica, so its large reads never touch the primary.

## Deep dives

### Dual writes: trigger, application or logical replication

There are three common ways to keep the new copy current while history is copied.

**Trigger in the database (chosen).** Every change to the old table is applied to the new one inside the same transaction. If the writer rolls back, so does the copy. There is no window in which one table has a change and the other does not. The cost is extra write work per change: at 400 inserts per second at peak, the trigger adds 400 small inserts per second, which this primary handles easily. Installing the trigger takes a brief lock on the table, so set a `lock_timeout` and retry rather than queueing behind a long transaction.

**Dual writes in the application.** The application writes to both tables. If both writes are in the same database transaction, this is equivalent to the trigger but spreads migration logic across every code path that writes messages, including ones you forgot. If the tables are in different databases, the two writes are not atomic: a crash between them leaves the copies different, and only verification will find it.

**Logical replication to a new cluster.** If you are also moving to new hardware or a new major version, publish the old table and subscribe from a new cluster whose table already has the new shape. PostgreSQL's logical replication matches tables by name and columns by name, so the subscriber's `bigint` column accepts the old `integer` values, and PostgreSQL 13 and later can replicate into a partitioned table. Cutover means stopping writes, waiting until the subscriber has applied everything, setting sequence values on the new cluster (logical replication does not copy sequence values unless the publisher runs PostgreSQL 19 or later, which can sync them on demand with `ALTER SUBSCRIPTION ... REFRESH SEQUENCES`), and pointing the application at the new cluster. Rollback means a reverse subscription that was set up before cutover. Tools for other databases follow the same idea; for example, gh-ost for MySQL tails the binary log instead of using triggers.

Our table stays on the same cluster, so the trigger is the simplest option that is atomic.

### Backfill: batching, races and throttling

The backfill copies id ranges in order: `[1, 5001)`, `[5001, 10001)`, and so on, recording `next_id` in `migration_progress` after each batch. If the worker crashes, it resumes from `next_id`, and `ON CONFLICT DO NOTHING` makes a repeated batch harmless.

The subtle part is the race between the backfill and live writes to the same rows. The backfill reads a row from the old table, and a user edits or deletes that row at the same moment. Without care, the backfill can write a stale copy *after* the trigger wrote the fresh one, and the stale copy wins.

Two parts of the batch statement prevent this:

- **`FOR SHARE`** locks the rows the batch reads. If a writer is in the middle of changing a row, the batch waits for it to commit and then reads the newest version; a row deleted in the meantime is skipped. If the batch locks first, the writer waits for the batch to commit, then its trigger overwrites the copy with the new values.
- **`ON CONFLICT (id) DO NOTHING`** means the backfill never overwrites a row that the trigger already copied. The trigger's version is always at least as new.

Here is the full set of interleavings for one row, R:

| What happens | Result in new table |
|---|---|
| Edit commits before the batch reads R | batch reads the edited R, or finds the trigger's copy and does nothing |
| Batch locks R first, edit waits | batch copies R; edit's trigger then overwrites with new values |
| Delete commits before the batch reads R | batch skips R; trigger already deleted nothing |
| Batch locks R first, delete waits | batch copies R; delete's trigger then removes it |

The cost of `FOR SHARE` is that a user editing a message in a batch's range waits up to one batch duration, about 50 ms. Batches of 5,000 rows keep that wait small.

Throttling is a control loop, not a fixed sleep. Before each batch, the worker checks three signals and backs off when any is above its limit:

- replica replay lag above 5 s,
- primary p99 read latency more than 20% above its baseline,
- WAL generation above the 25 MB/s budget.

```mermaid
flowchart TD
    A["Read next_id"] --> B{"Lag, p99, WAL within limits?"}
    B -->|"no"| C["Sleep, double the wait"]
    C --> B
    B -->|"yes"| D["Copy batch of 5,000"]
    D --> E["Save next_id"]
    E --> F{"next_id past end?"}
    F -->|"no"| B
    F -->|"yes"| G["Done"]
```

Notice that the check happens before every batch, and that the wait grows while the system stays unhealthy. When the signals recover, the wait resets and the worker returns to full speed.

```anim
{
  "type": "array",
  "title": "Backfill cursor across id ranges (100 M each)",
  "frames": [
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 0 }, "highlight": [0], "caption": "Start at id 0. The trigger already syncs every new write." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 2 }, "done": [0, 1], "highlight": [2], "caption": "Ranges 0 and 1 copied in 5,000-row batches; cursor saved after each." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 3 }, "done": [0, 1, 2], "highlight": [3], "muted": [4, 5, 6, 7], "caption": "Replica lag passes 5 s at peak. The worker pauses on range 3." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 6 }, "done": [0, 1, 2, 3, 4, 5], "highlight": [6], "caption": "Lag recovers. The worker resumes from the saved cursor." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "All ranges copied. Verification starts, chunk by chunk." }
  ]
}
```

Notice that the worker never loses its place. Pausing costs time, not correctness, because the trigger keeps every already-copied row current while the worker waits.

The secondary index on `(conversation_id, id)` is built *after* the backfill. Building one index at the end is much cheaper than updating it for 1.2 billion single-row inserts, and the trigger only needs the primary key while the backfill runs.

### Verification by checksums

"The row counts match" is not proof. A bug in the trigger could copy every row with the wrong `edited_at`. Verification compares content.

The verifier splits the id space into chunks of 10,000 ids. For each chunk, it computes a row count and an MD5 hash over the text form of every row, in id order, in both tables. Both queries run in one `REPEATABLE READ` transaction, so they see the same snapshot. Because the trigger updates both tables in the same transaction, a consistent snapshot of a fully backfilled range must match exactly. There is no "recent writes" excuse.

Running the verifier on a physical replica keeps 2.2 TB of reads off the primary. A streaming replica has the same data as the primary, so a snapshot there is just as consistent.

- 1.62 B ids ÷ 10,000 = 162,000 chunks. Each chunk reads about 9 MB per table. At an illustrative 200 MB/s, the full pass takes about 3 hours.
- Each result goes into `migration_checks`. A mismatched chunk is recopied (delete the range from the new table, rerun the batch) and checked again.
- Compare columns by name in an explicit list, as in the API section. `integer` and `bigint` print the same text, so the hashes match across the type change.

Before cutover, the gate is simple: every chunk has `matched = true`, and a final count of the newest 1 million ids also matches.

### Cutover and rollback

The cutover transaction is small, but it takes the strongest lock there is. Two details keep it to seconds:

- **`lock_timeout`.** `LOCK TABLE` waits behind any running transaction that touches `messages`, and while it waits, every new query queues behind *it*. A 2-second timeout turns a possible outage into a failed attempt that you retry a minute later.
- **Nothing slow inside.** Renames, one sequence change and one trigger are catalogue updates. No data moves.

```mermaid
sequenceDiagram
    participant Op as Operator
    participant DB as Primary
    participant App as App servers
    Op->>DB: BEGIN, lock_timeout 2s
    Op->>DB: LOCK both tables
    App->>DB: writes queue for about 1 s
    Op->>DB: drop sync, swap names
    Op->>DB: sequence AS bigint, add reverse sync
    Op->>DB: COMMIT
    DB-->>App: queued writes run on new table
    Op->>DB: check errors and p99 latency
```

The sequence keeps issuing the same numbers, so no id is reused. `ALTER SEQUENCE ... AS bigint` raises the sequence's maximum to the `bigint` limit, because its old maximum was the `integer` limit. `OWNED BY` moves ownership to the new column so that dropping the old table later does not drop the sequence.

**Rollback** is the reverse swap, shown in the API section. It works because the reverse trigger kept `messages_old` exact after cutover. Plan it, write it down, and rehearse it on a staging copy before the real cutover.

**The contract deadline.** The reverse trigger writes into an `integer` column. Once the sequence passes 2,147,483,647, the reverse trigger fails, and because it runs inside the user's transaction, the user's insert fails too. So the contract step (drop the reverse trigger, then drop `messages_old`) has a hard deadline, well before the id limit. In this case that leaves about 120 days of slack after a two-week observation period, which is comfortable. Put an alert on the sequence value anyway.

One more check before cutover: **foreign keys follow tables, not names**. If another table declared `REFERENCES messages (id)`, after the rename that constraint would point to `messages_old`. List every dependent object (foreign keys, views, functions, publications, grants) with the system catalogues before cutover, and recreate each one on the new table. Grants and row-level security policies are also per table.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Disk fills during backfill | primary stops accepting writes | check free space first; alert at 70% |
| Backfill outruns replicas | stale reads, possible failover trouble | throttle on replay lag and WAL rate |
| Long transaction blocks the lock | cutover queues all traffic | `lock_timeout`, retry, kill idle-in-transaction sessions first |
| Trigger bug copies wrong values | silent corruption | checksum verification of every chunk |
| Missing dependent objects | broken foreign keys, views, grants | catalogue inventory and a rehearsal |
| Plans change on the partitioned table | some queries slower | compare top queries on a staging copy; check `EXPLAIN` |
| Ids pass the integer limit before contract | reverse sync fails user writes | contract deadline with an alert |
| Autovacuum on the old table | competes with backfill I/O | expected; include in the I/O budget |

The plan-change row deserves attention. The "latest 50 messages" query now runs over 30 partitions, 17 of them holding data. PostgreSQL can merge the per-partition index scans in order and stop after 50 rows, but each partition's index is still probed. Measure the top ten queries on a full-size staging copy, not on a small test database.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `ALTER COLUMN TYPE` in place | one statement | hours of full lock, WAL burst | small tables or a planned outage |
| New table, trigger sync (chosen) | atomic sync, rollback, no app change | extra write work, double disk for weeks | same cluster, strict uptime |
| App-level dual writes | works across databases | not atomic across stores, code spread | data moving to another service |
| Logical replication to a new cluster | also changes hardware or version | sequence sync, more setup | combined upgrade and reshape |
| Partition by `created_at` | natural time retention | key must include `created_at`; id lookups hit every partition | queries always filter by time |
| Partition by `id` (chosen) | plain `(id)` key, one-partition lookups | retention by id, which only approximates time | sequence ids, lookups by id |

A cheaper option for the key overflow alone exists: start the sequence at -2,147,483,648 and use the negative half. It buys another 2 billion ids with no migration. It is a reasonable emergency measure, but it surprises code that assumes ids are positive and does not fix retention.

## Evolution

**At 10× (40 M messages per day).** The new table's runway is effectively unlimited, but the partitions fill every 2.5 days. Create partitions automatically weeks ahead, with an alert if fewer than 30 days of empty partitions remain. The backfill pattern stays the same, but the WAL budget, not the row count, sets the duration, so the next big migration might copy one partition at a time and verify it before moving on.

**At 100× (400 M per day).** One primary can no longer absorb the write rate, and the table moves to a sharded design, sharded by conversation (see [sharding a growing database](../07-sharding-a-growing-database/index.md)). The same expand, backfill, verify, cutover and contract sequence then applies per shard, with logical replication doing the copying.

What does not change: never rewrite a hot table under a long lock, keep both copies exact while you move, prove equality by content, and keep the way back open until you are sure.

## Interview walkthrough

Frame this as a database or backend design interview about a risky change to production data.

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Why migrate? Integer overflow in 132 days and delete-based retention. Downtime budget: seconds. |
| 5 to 10 min | Estimate | 1.2 B rows, 1.1 TB heap, 60 GB indexes; `ALTER TYPE` means an hour or more of full lock; backfill writes about 1.5 TB of WAL, about 17 hours at 25 MB/s. |
| 10 to 15 min | Data model | New table partitioned by id range; why the primary key stays `(id)`. |
| 15 to 22 min | High-level | Expand, backfill, verify, index, cutover, observe, contract. Draw the state diagram with the backward arrows. |
| 22 to 38 min | Deep dives | Trigger versus app writes versus logical replication; `FOR SHARE` plus `DO NOTHING` race table; throttling signals; checksum chunks on a replica; cutover transaction. |
| 38 to 45 min | Wrap-up | Rollback via reverse trigger, contract deadline, foreign keys follow tables, sharding at 100×. |

Likely follow-up questions:

- **"Why not just run `ALTER TABLE` at 3 a.m.?"** The rewrite holds an `ACCESS EXCLUSIVE` lock for an hour or more, which blocks reads too, and chat traffic never drops to zero. It also sends a terabyte of WAL to replicas at once.
- **"How do you know the copy is identical?"** Per-chunk count and MD5 over ordered row text, in one snapshot on a replica, for every chunk, with mismatches recopied and rechecked.
- **"What if the cutover lock cannot be acquired?"** `lock_timeout` makes the attempt fail after 2 seconds instead of stalling traffic. Find and end the long transaction, then retry.

## Further reading

- [PostgreSQL: ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html): which changes rewrite the table and which lock levels each form takes.
- [PostgreSQL: table partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html): partition keys, unique constraints and the `ON ONLY` index procedure.
- [PostgreSQL: explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html): lock modes and what each one blocks.
- [PostgreSQL: SELECT locking clause](https://www.postgresql.org/docs/current/sql-select.html): how `FOR SHARE` waits for concurrent writers and re-reads rows under Read Committed.
- [PostgreSQL: ALTER SEQUENCE](https://www.postgresql.org/docs/current/sql-altersequence.html): changing a sequence's data type and ownership.
- [Online migrations at scale](https://stripe.com/blog/online-migrations): a first-party account of the dual-write, backfill and cutover pattern.
