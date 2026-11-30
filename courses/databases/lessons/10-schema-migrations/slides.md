---
title: "Schema migrations"
subtitle: "Module 2: Schema design"
---

<!-- layout: title -->
# Schema migrations
Change the tyres on a moving car.

???
In this lesson we change a live schema while the application keeps running. We cover versioned migrations, expand and contract, lock timeouts, concurrent index builds, safe NOT NULL columns and batched backfills, using PostgreSQL by default.

---

<!-- layout: numbers -->
# Two harmless lines, one outage
- **120 million** rows in `orders`
- **1,500** writes per second
- **9 min** analytics query holding a lock
- **0** queries served while the ALTER waits

???
The migration only adds a nullable column and an index. But the ALTER waits behind a long report, and every new query queues behind the ALTER. Then a plain CREATE INDEX blocks all writes for the whole build. Correct SQL, wrong operation.

---

<!-- layout: diagram -->
# Expand, migrate, switch, contract
```mermaid
flowchart LR
    A["Expand: add new"] --> B["Dual write and backfill"]
    B --> C["Switch reads"]
    C --> D["Contract: drop old"]
```
Each arrow is a separate deploy.

???
During a rolling deploy two versions of the code run at once. So each schema step must work with both. You add the new structure, fill it, move reads over, and only then remove the old structure, when no running code uses it.

---

<!-- layout: bullets -->
# Versioned migrations
- Ordered files, applied once, recorded in the database
- **Never edit** an applied migration; write a new one
- PostgreSQL and SQLite DDL is transactional; MySQL's mostly is not
- Prefer **roll forward** over down migrations in production

???
A migration tool applies numbered files in order and records them in a table. Editing an applied file makes environments diverge. PostgreSQL can roll back a failed multi-statement migration, but MySQL commits most DDL implicitly. Down migrations cannot bring dropped data back, so in production you usually fix forward.

---

<!-- layout: section -->
# Locks
Fast DDL can still cause an outage.

???
The surprising part of migrations is not how long the change takes. It is how long the change waits for its lock, and what queues behind it.

---

<!-- layout: diagram -->
# The lock queue
```mermaid
sequenceDiagram
    participant R as Report
    participant M as ALTER
    participant A as App
    R->>M: holds lock for 9 min
    M->>A: waits, blocks everyone behind
    R-->>M: done
    M-->>A: runs in 5 ms, queue drains
```
App queries do not conflict with the report, only with the waiting ALTER.

???
ACCESS EXCLUSIVE conflicts with everything, and locks are granted in queue order. So a waiting ALTER blocks every query that arrives after it. The fix is a short lock timeout: if the lock is not granted in two seconds, give up and retry later.

---

<!-- layout: code -->
# Always set a lock timeout
```sql
SET lock_timeout = '2s';
SET statement_timeout = '15min';
ALTER TABLE orders ADD COLUMN channel text;
-- on timeout: error, traffic flows, tool retries later
```

???
With a lock timeout the migration fails fast instead of stalling the table. Statement timeout stops any single step from running far longer than planned. Both belong in every migration session.

---

<!-- layout: compare -->
# CREATE INDEX versus CONCURRENTLY
## CREATE INDEX
- `SHARE` lock: blocks writes
- One table scan
- Fine for small or idle tables
## CREATE INDEX CONCURRENTLY
- Writes continue during the build
- Two scans, waits for old transactions
- Not in a transaction block; may leave an invalid index

???
A plain build blocks inserts, updates and deletes until it finishes. The concurrent build takes a weaker lock so traffic continues, but it is slower and must run outside a transaction. If it fails, it leaves an invalid index that you drop and retry.

---

<!-- layout: anim -->
# Building an index concurrently

```anim
{
  "type": "terminal",
  "title": "psql session",
  "frames": [
    { "lines": ["app=> BEGIN;", "BEGIN", "app=*> CREATE INDEX CONCURRENTLY orders_channel_idx ON orders (channel);", "ERROR:  CREATE INDEX CONCURRENTLY cannot run inside a transaction block"], "caption": "Refused inside a transaction block." },
    { "lines": ["app=!> ROLLBACK;", "ROLLBACK", "app=> CREATE INDEX CONCURRENTLY orders_channel_idx ON orders (channel);", "CREATE INDEX"], "caption": "Outside a transaction it builds while writes continue." },
    { "lines": ["app=> SELECT indexrelid::regclass, indisvalid FROM pg_index", "app->   WHERE indrelid = 'orders'::regclass;", " orders_pkey        | t", " orders_channel_idx | t"], "caption": "Verify indisvalid is true. Output simplified." }
  ]
}
```

???
Inside BEGIN the command is refused, so migration tools need a switch to skip their automatic transaction for this file. Outside a transaction it builds while writes continue. Afterwards, check pg_index for indisvalid, because a failed concurrent build leaves an invalid index behind.

---

<!-- layout: code -->
# NOT NULL without a long lock
```sql
ALTER TABLE orders ADD COLUMN channel text;          -- expand
-- batched backfill here
ALTER TABLE orders ADD CONSTRAINT orders_channel_nn
  CHECK (channel IS NOT NULL) NOT VALID;             -- new rows only
ALTER TABLE orders VALIDATE CONSTRAINT orders_channel_nn;  -- reads and writes continue
ALTER TABLE orders ALTER COLUMN channel SET NOT NULL;      -- PG 12+: no scan
ALTER TABLE orders DROP CONSTRAINT orders_channel_nn;
```

???
SET NOT NULL on its own scans the whole table under an exclusive lock. A NOT VALID check enforces the rule for new rows immediately. VALIDATE scans old rows with a lock that allows traffic. From PostgreSQL 12, SET NOT NULL trusts the valid check and skips its scan. If a constant default is right for old rows, PostgreSQL 11 and later can add the column with NOT NULL DEFAULT in one cheap step.

---

<!-- layout: section -->
# Backfills
Do big updates in small pieces.

???
Filling a new column on a large table is where most migrations spend their time. One giant UPDATE is the wrong tool.

---

<!-- layout: bullets -->
# Rules for a batched backfill
- Walk by **primary key range**, never `OFFSET`
- One short transaction per batch, then commit
- Filter `WHERE new_col IS NULL` so restarts are safe
- Pause between batches; back off on replica lag

???
A single update holds locks on every row, floods the write-ahead log, lags replicas and rolls back entirely if it fails. Key-range batches stay fast all the way through, commit their progress, and can be paused or restarted at any point because each batch is idempotent.

---

<!-- layout: anim -->
# Backfill progress

```anim
{
  "type": "bars",
  "title": "120 million rows, 5,000 per batch",
  "unit": "million rows",
  "max": 120,
  "frames": [
    { "bars": [{ "label": "Done", "value": 0 }, { "label": "Remaining", "value": 120 }], "caption": "Nothing filled yet." },
    { "bars": [{ "label": "Done", "value": 30 }, { "label": "Remaining", "value": 90 }], "caption": "6,000 batches in, a quarter is done." },
    { "bars": [{ "label": "Done", "value": 55 }, { "label": "Remaining", "value": 65 }], "highlight": ["Done"], "caption": "Replica lag rose; the job paused and resumed." },
    { "bars": [{ "label": "Done", "value": 120 }, { "label": "Remaining", "value": 0 }], "highlight": ["Done"], "caption": "24,000 batches done; verify zero NULLs." }
  ]
}
```

???
The job starts with every row empty. Each batch of five thousand commits, so after six thousand batches a quarter is done. When replica lag crosses its threshold the job pauses, and because each batch filters on IS NULL, it resumes exactly where it left off. At the end, a verification query confirms nothing is left.

---

<!-- layout: anim -->
# Renaming a column with expand and contract

```anim
{
  "type": "graph",
  "title": "name to display_name",
  "nodes": [
    { "id": "e", "label": "Expand", "col": 0, "row": 1 },
    { "id": "w", "label": "Dual write", "col": 1, "row": 1 },
    { "id": "b", "label": "Backfill", "col": 2, "row": 1 },
    { "id": "r", "label": "Switch reads", "col": 3, "row": 1 },
    { "id": "s", "label": "Stop old writes", "col": 4, "row": 1 },
    { "id": "c", "label": "Contract", "col": 5, "row": 1 }
  ],
  "edges": [
    { "from": "e", "to": "w" },
    { "from": "w", "to": "b" },
    { "from": "b", "to": "r" },
    { "from": "r", "to": "s" },
    { "from": "s", "to": "c" }
  ],
  "frames": [
    { "active": ["e"], "status": { "e": "day 1" }, "caption": "Add display_name as nullable." },
    { "active": ["w"], "edges": [["e", "w"]], "status": { "w": "deploy 1" }, "caption": "Write both; a trigger covers old code." },
    { "active": ["b"], "edges": [["w", "b"]], "status": { "b": "40 min" }, "caption": "Batched copy of old rows." },
    { "active": ["r"], "edges": [["b", "r"]], "status": { "r": "deploy 2" }, "caption": "Verify, add NOT NULL, read the new column." },
    { "active": ["s"], "edges": [["r", "s"]], "status": { "s": "deploy 3" }, "caption": "Stop writing name; drop the trigger." },
    { "active": ["c"], "edges": [["s", "c"]], "status": { "c": "day 8" }, "caption": "Drop the old column after a quiet week." }
  ]
}
```

???
A rename is instant in SQL but breaks every running instance that still says name. So we add the new column, write both, backfill eighty million rows in about forty minutes, then switch reads. Only after the old column has had no readers for a week do we drop it. Three deploys and no errors at any point.

---

<!-- layout: numbers -->
# Backfill arithmetic
- **80 million** rows / **5,000** per batch = **16,000** batches
- **50 ms** work + **100 ms** pause per batch
- **2,400 s**, about **40 min**, before throttling

???
Always do this arithmetic before you start. It tells you whether the job fits in a working day and how much load it adds. The per-batch times here are illustrative; measure yours on a copy of production.

---

<!-- layout: quiz -->
# Which step makes SET NOT NULL skip its full scan on PostgreSQL 12+?
- Running it inside a transaction
- A validated `CHECK (col IS NOT NULL)` constraint (correct)
- Setting `lock_timeout`
- Creating an index on the column

???
PostgreSQL 12 and later use a valid check constraint that proves the column has no nulls, so SET NOT NULL does not need to scan. A lock timeout only limits waiting, and an index does not prove anything about nulls for this purpose.

---

<!-- layout: recap -->
# Recap
- Versioned, immutable migrations; roll forward
- Expand, dual write, backfill, switch, contract
- `lock_timeout` on every migration session
- `CREATE INDEX CONCURRENTLY`, then check `indisvalid`
- `NOT VALID`, `VALIDATE`, then `SET NOT NULL`
- Backfill in idempotent key-range batches

???
That closes the schema design module. You can now model a domain, normalize it, pick types and keys, apply common patterns, and change the schema safely in production. Next module we look at how indexes work and how to make queries fast.
