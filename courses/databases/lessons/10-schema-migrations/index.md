---
title: "Schema migrations"
slug: "10-schema-migrations"
number: 10
module: "schema-design"
summary: "Change a live schema without downtime: versioned migrations, expand and contract, lock timeouts, CREATE INDEX CONCURRENTLY, safe NOT NULL columns and batched backfills."
objectives:
  - "Write versioned migrations and decide when they can be reversed"
  - "Change a live schema without downtime using expand and contract"
  - "Add indexes and NOT NULL columns without long locks, and backfill large tables in batches"
prerequisites: ["08-data-types-and-keys", "09-common-modeling-patterns"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: ALTER TABLE"
    url: "https://www.postgresql.org/docs/current/sql-altertable.html"
  - title: "PostgreSQL documentation: CREATE INDEX (Building Indexes Concurrently)"
    url: "https://www.postgresql.org/docs/current/sql-createindex.html"
  - title: "PostgreSQL documentation: Explicit Locking"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "PostgreSQL documentation: Client Connection Defaults (lock_timeout)"
    url: "https://www.postgresql.org/docs/current/runtime-config-client.html"
  - title: "SQLite documentation: ALTER TABLE"
    url: "https://www.sqlite.org/lang_altertable.html"
  - title: "MySQL documentation: Online DDL Operations"
    url: "https://dev.mysql.com/doc/refman/8.0/en/innodb-online-ddl-operations.html"
---

## Why this matters

It is 14:00 on a weekday. A developer merges a migration that looks harmless:

```sql
ALTER TABLE orders ADD COLUMN channel text;
CREATE INDEX orders_channel_idx ON orders (channel);
```

`orders` has 120 million rows and takes 1,500 writes per second. Two things go wrong.

First, `ALTER TABLE` needs the strongest lock PostgreSQL has, `ACCESS EXCLUSIVE`, even though adding a nullable column is a quick catalog change. An analytics query has been reading `orders` for 9 minutes, so the `ALTER` waits for it. While the `ALTER` waits in the lock queue, every new query on `orders`, even a plain `SELECT`, queues behind it. Checkout stops.

Second, once the `ALTER` finally runs, the plain `CREATE INDEX` takes a lock that blocks all writes to `orders` for the whole build. On 120 million rows that is many minutes of failed orders.

Neither statement is wrong SQL. Both are wrong **operations** on a live table. This lesson is about changing a schema while the application keeps running: how to track changes as versioned migrations, how to split a change into backward-compatible steps (**expand and contract**), and how to do the risky operations (indexes, `NOT NULL`, backfills) without long locks. PostgreSQL is the default; SQLite and MySQL differences are noted where they matter.

## Mental model

Think of a schema change as **changing the tyres on a moving car**. You cannot stop the car, and at every moment at least one version of your code is reading and writing the table. During a rolling deploy, two versions run at once.

So every step must leave the schema compatible with **both** the code that is running now and the code that will run next. You get there by never doing a breaking change in one step:

```mermaid
flowchart LR
    A["Expand: add new, keep old"] --> B["Migrate: dual write and backfill"]
    B --> C["Switch: read the new shape"]
    C --> D["Contract: remove the old"]
    A -.->|"old code still works"| B
    C -.->|"new code no longer needs old"| D
```

Notice that the old structure is removed only after no running code uses it. Each arrow is a separate deploy, so each can be paused or rolled back on its own.

## Versioned migrations

### Migrations as code

A **migration** is a file that changes the schema from one version to the next. A migration tool, such as Flyway, Liquibase, Alembic or the one built into your web framework, applies them in order and records which have run in a table in the database itself:

```text
migrations/
  0001_create_customer.sql
  0002_create_orders.sql
  0003_add_orders_channel.sql
```

The rules that make this work:

- **Migrations are immutable once applied anywhere shared.** Fix a bad migration with a new one. Editing an applied file leaves environments that ran the old version out of step.
- **Every environment runs the same sequence.** Development, staging and production all reach version 0003 through the same files, so staging is a real rehearsal.
- **Schema and code changes ship separately.** A migration should be safe to run before the code that uses it is deployed.

### Transactions and reversibility

PostgreSQL can run most DDL inside a transaction, so a migration with three statements either applies fully or not at all. SQLite also has transactional DDL. MySQL does not: most DDL statements commit implicitly, so a migration that fails halfway leaves a half-applied schema that you must repair by hand.

Some PostgreSQL operations cannot run inside a transaction block, notably `CREATE INDEX CONCURRENTLY`. Migration tools usually wrap each file in a transaction, so they offer a per-migration switch to turn that off. Put such statements in their own migration file.

Many tools let you write a **down** migration to reverse each **up**. Down migrations are useful in development. In production, treat them with care: reversing "drop column" cannot bring the data back, and reversing a backfill may destroy writes made since. The more reliable strategy is **roll forward**: if a change is wrong, ship a new migration that fixes it. Expand and contract makes that easy, because each step is small and the old structure still exists until the very end.

### Rehearse on realistic data

A migration that takes 40 ms on a development database with 1,000 rows can take 40 minutes on 120 million. Lock behaviour also changes with traffic: on an idle staging database, nothing waits in the lock queue. Before a risky migration:

- Run it against a recent copy of production, restored from a backup, and time each statement.
- Check the lock each statement takes in the PostgreSQL documentation, not from memory.
- Write down the expected duration, the abort signal (for example "replica lag above 10 seconds") and who is watching.
- Keep a written rollback or roll-forward step for every migration that is not purely additive.

This is ordinary operational hygiene, and it catches most of the incidents in this lesson before they reach production.

## Locks: the hidden cost of DDL

### Why a quick ALTER can cause an outage

Every `ALTER TABLE` takes a lock. Many forms take `ACCESS EXCLUSIVE`, which conflicts with everything, including `SELECT`. Even when the change itself takes milliseconds, the lock must first be granted, and PostgreSQL grants locks in queue order.

```mermaid
sequenceDiagram
    participant R as Long report
    participant M as Migration
    participant A as App queries
    participant T as orders
    R->>T: SELECT, holds ACCESS SHARE for 9 min
    M->>T: ALTER TABLE, waits for exclusive lock
    A->>T: SELECT, queues behind the ALTER
    A->>T: INSERT, queues behind the ALTER
    R-->>T: finishes
    M-->>T: ALTER runs in 5 ms
    A-->>T: queued queries resume
```

Notice that the app queries do not conflict with the report at all. They are blocked only because the waiting `ALTER` sits in front of them in the queue.

The fix is to never wait long for a lock. Set `lock_timeout` in every migration session, and retry if it fires:

```sql
SET lock_timeout = '2s';
ALTER TABLE orders ADD COLUMN channel text;
```

If the lock is not granted within 2 seconds, the `ALTER` fails with an error instead of blocking traffic; the migration tool retries a little later. Also set `statement_timeout` so no single step can run for an hour by surprise.

### What each operation costs

The PostgreSQL documentation lists the lock each command takes. The pattern for common operations:

| Operation | Lock | Rewrites or scans table? | Safe pattern |
|---|---|---|---|
| Add nullable column, no default | `ACCESS EXCLUSIVE`, brief | No | `lock_timeout` and retry |
| Add column with a constant default (PG 11+) | `ACCESS EXCLUSIVE`, brief | No | `lock_timeout` and retry |
| `CREATE INDEX` | `SHARE`: blocks writes | Full build under the lock | `CREATE INDEX CONCURRENTLY` |
| Add `CHECK` or foreign key | `ACCESS EXCLUSIVE` for a check, `SHARE ROW EXCLUSIVE` for a foreign key, held during the scan | Full scan | `NOT VALID`, then `VALIDATE CONSTRAINT` |
| `SET NOT NULL` | `ACCESS EXCLUSIVE` | Full scan | Validated `CHECK` first (PG 12+) |
| Change column type | `ACCESS EXCLUSIVE` | Usually a full rewrite | New column and expand and contract |
| Rename column | `ACCESS EXCLUSIVE`, brief | No, but breaks running code | Expand and contract |

The "add column with a default" row changed in PostgreSQL 11. Before 11, adding a column with any default rewrote the whole table. From 11 on, a non-volatile default (a constant, or an expression like `now()` that is evaluated once) is stored in the catalog and no rewrite happens. A volatile default such as `random()` or `gen_random_uuid()` still rewrites the table.

## Indexes and NOT NULL without long locks

### CREATE INDEX CONCURRENTLY

A plain `CREATE INDEX` blocks inserts, updates and deletes until it finishes. `CREATE INDEX CONCURRENTLY` builds the index while writes continue:

```sql
CREATE INDEX CONCURRENTLY orders_channel_idx ON orders (channel);
```

It takes a weaker lock (`SHARE UPDATE EXCLUSIVE`, which allows normal reads and writes), scans the table twice, and waits for transactions that might still use an old snapshot. It therefore takes longer and uses more I/O than a normal build. Three rules:

- **It cannot run inside a transaction block.** Inside `BEGIN ... COMMIT` it fails with `CREATE INDEX CONCURRENTLY cannot run inside a transaction block`.
- **A failed build leaves an `INVALID` index.** If it fails (a deadlock, or a duplicate value for a unique index), the half-built index stays and still costs writes. Check `pg_index.indisvalid`, `DROP INDEX CONCURRENTLY` it, and try again.
- **Long transactions slow it down.** It waits for older transactions to finish, so a long-running report delays the build.

`DROP INDEX CONCURRENTLY` exists for removing indexes. MySQL's InnoDB builds most secondary indexes online with `ALGORITHM=INPLACE` and allows concurrent writes; check the online DDL table in the MySQL manual for each operation. SQLite builds indexes with a write lock on the database, which is usually fine for its embedded use.

```anim
{
  "type": "terminal",
  "title": "Building an index concurrently in psql",
  "frames": [
    { "lines": ["app=> BEGIN;", "BEGIN", "app=*> CREATE INDEX CONCURRENTLY orders_channel_idx ON orders (channel);", "ERROR:  CREATE INDEX CONCURRENTLY cannot run inside a transaction block"], "caption": "Inside a transaction block the command is refused." },
    { "lines": ["app=!> ROLLBACK;", "ROLLBACK", "app=> CREATE INDEX CONCURRENTLY orders_channel_idx ON orders (channel);", "CREATE INDEX"], "caption": "Outside a transaction it builds while writes continue." },
    { "lines": ["app=> SELECT indexrelid::regclass, indisvalid FROM pg_index", "app->   WHERE indrelid = 'orders'::regclass;", "     indexrelid     | indisvalid", "--------------------+------------", " orders_pkey        | t", " orders_channel_idx | t"], "caption": "Check indisvalid; a failed build would show f. Output simplified." }
  ]
}
```

Notice the last step. A concurrent build that fails does not roll back cleanly, so checking `indisvalid` belongs in the migration's verification.

```mermaid
stateDiagram-v2
    [*] --> Building: CREATE INDEX CONCURRENTLY
    Building --> Valid: both passes succeed
    Building --> Invalid: error or cancel
    Invalid --> Dropped: DROP INDEX CONCURRENTLY
    Dropped --> Building: fix cause and retry
    Valid --> [*]
```

Notice that there is no path from `Invalid` back to `Valid` without a rebuild. In PostgreSQL 12 and later, `REINDEX INDEX CONCURRENTLY` is an alternative to drop and recreate.

### Adding a NOT NULL column safely

Suppose every order needs a `channel`, and existing rows should be `'web'`.

**On PostgreSQL 11 or later**, if a constant default is right for old rows, one statement is enough, because the default is stored in the catalog without a rewrite:

```sql
SET lock_timeout = '2s';
ALTER TABLE orders ADD COLUMN channel text NOT NULL DEFAULT 'web';
```

**When old rows need computed values**, or you must make an existing column `NOT NULL`, you cannot use a single statement, because `SET NOT NULL` scans the whole table under an `ACCESS EXCLUSIVE` lock. Use a validated check constraint as a stepping stone:

```sql
-- 1. expand: nullable column, brief lock
ALTER TABLE orders ADD COLUMN channel text;

-- 2. backfill in batches (next section)

-- 3. add the rule without scanning; new writes are checked from now on
ALTER TABLE orders ADD CONSTRAINT orders_channel_not_null
  CHECK (channel IS NOT NULL) NOT VALID;

-- 4. scan existing rows with a lock that allows reads and writes
ALTER TABLE orders VALIDATE CONSTRAINT orders_channel_not_null;

-- 5. PostgreSQL 12+ uses the valid check to skip the scan
ALTER TABLE orders ALTER COLUMN channel SET NOT NULL;
ALTER TABLE orders DROP CONSTRAINT orders_channel_not_null;
```

`NOT VALID` makes PostgreSQL enforce the check for new and updated rows without checking old ones. `VALIDATE CONSTRAINT` then checks old rows while holding only a `SHARE UPDATE EXCLUSIVE` lock, so normal traffic continues. From PostgreSQL 12, `SET NOT NULL` skips its full scan when a valid `CHECK (col IS NOT NULL)` constraint already proves the rule. The same `NOT VALID` then `VALIDATE` pattern works for foreign keys.

SQLite's `ALTER TABLE ADD COLUMN` accepts `NOT NULL` only with a non-null default, and it cannot add a constraint to an existing column at all; for that, the documented procedure is to create a new table, copy the data and rename. MySQL can add columns online in many cases, and recent 8.0 releases support `ALGORITHM=INSTANT` for adding a column.

## Batched backfills

A **backfill** fills a new column or table from existing data. The tempting version is one statement:

```sql
UPDATE orders SET channel = 'web' WHERE channel IS NULL;   -- 120 million rows
```

On a large table this one transaction holds row locks on every row it touches until it commits, generates a huge burst of write-ahead log that replicas must replay, and in PostgreSQL leaves 120 million dead row versions for vacuum to clean. If it fails at 90%, all the work rolls back.

A **batched backfill** does the same work in many small transactions:

- Walk the table by primary key range, for example 5,000 ids per batch.
- Commit after each batch, so locks are held for milliseconds and progress is kept.
- Make each batch **idempotent** with `AND channel IS NULL`, so a restart can resume anywhere.
- Pause between batches and watch replica lag and latency; slow down if they rise.

Here is the loop in Python against SQLite, so you can run it anywhere. The same structure works against PostgreSQL with any driver:

```python
import sqlite3
import time

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE customer (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
db.executemany("INSERT INTO customer (name) VALUES (?)",
               [(f"user {i}",) for i in range(1, 50_001)])
db.execute("ALTER TABLE customer ADD COLUMN display_name TEXT")   # expand
db.commit()

BATCH = 10_000
last_id, total = 0, 0
max_id = db.execute("SELECT max(customer_id) FROM customer").fetchone()[0]
while last_id < max_id:
    upper = last_id + BATCH
    with db:                                    # one short transaction per batch
        cur = db.execute(
            "UPDATE customer SET display_name = name "
            "WHERE customer_id > ? AND customer_id <= ? AND display_name IS NULL",
            (last_id, upper))
    last_id, total = upper, total + cur.rowcount
    print(f"ids <= {upper:>6}: updated {cur.rowcount:>6}, total {total:>6}")
    time.sleep(0.01)                            # leave room for live traffic

left = db.execute("SELECT count(*) FROM customer WHERE display_name IS NULL").fetchone()[0]
print("rows left:", left)
```

```text
ids <=  10000: updated  10000, total  10000
ids <=  20000: updated  10000, total  20000
ids <=  30000: updated  10000, total  30000
ids <=  40000: updated  10000, total  40000
ids <=  50000: updated  10000, total  50000
rows left: 0
```

Ranges by primary key keep each batch an index range scan, so batch 16,000 is as fast as batch 1. Avoid `OFFSET`-based batches, which get slower as the offset grows. If ids have large gaps, a batch may update few rows; that is harmless.

```anim
{
  "type": "bars",
  "title": "Backfilling 120 million rows in batches",
  "unit": "million rows",
  "max": 120,
  "frames": [
    { "bars": [{ "label": "Done", "value": 0 }, { "label": "Remaining", "value": 120 }], "caption": "The new column is empty on all 120 million rows." },
    { "bars": [{ "label": "Done", "value": 30 }, { "label": "Remaining", "value": 90 }], "caption": "After 6,000 batches of 5,000 rows, a quarter is done." },
    { "bars": [{ "label": "Done", "value": 55 }, { "label": "Remaining", "value": 65 }], "highlight": ["Done"], "caption": "Replica lag rose, so the job paused, then resumed where it stopped." },
    { "bars": [{ "label": "Done", "value": 120 }, { "label": "Remaining", "value": 0 }], "highlight": ["Done"], "caption": "All 24,000 batches committed; the job verifies no NULLs remain." }
  ]
}
```

Notice the pause in the third step. Because each batch committed and filtered on `IS NULL`, pausing or crashing loses nothing.

## Worked example

Rename `customer.name` to `display_name` on a table with 80 million rows, 2,000 reads and 300 writes per second, deployed with rolling updates so two app versions overlap for about 10 minutes. A plain `ALTER TABLE customer RENAME COLUMN` takes milliseconds, but every running instance of the old code would fail on its next query that mentions `name`. So the team uses expand and contract.

```anim
{
  "type": "graph",
  "title": "Expand and contract: renaming name to display_name",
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
    { "active": ["e"], "status": { "e": "day 1" }, "caption": "Migration adds display_name as a nullable column; old code ignores it." },
    { "active": ["w"], "edges": [["e", "w"]], "status": { "w": "deploy 1" }, "caption": "New code writes both columns; a trigger covers old code during rollout." },
    { "active": ["b"], "edges": [["w", "b"]], "status": { "b": "40 min" }, "caption": "A batched job copies name into display_name for old rows." },
    { "active": ["r"], "edges": [["b", "r"]], "status": { "r": "deploy 2" }, "caption": "After verifying no NULLs, code reads display_name and NOT NULL is added." },
    { "active": ["s"], "edges": [["r", "s"]], "status": { "s": "deploy 3" }, "caption": "Code stops writing name; the trigger is dropped." },
    { "active": ["c"], "edges": [["s", "c"]], "status": { "c": "day 8" }, "caption": "After a quiet week, a migration drops the old column." }
  ]
}
```

Notice that each node is a separate deploy or migration. At every point, the code that is running works with the schema that exists.

**Step 1: expand.** `SET lock_timeout = '2s'; ALTER TABLE customer ADD COLUMN display_name text;` A catalog change; old code does not know the column exists.

**Step 2: dual write.** Deploy code that writes both `name` and `display_name`. During the rollout, old instances still write only `name`, so a temporary trigger fills the gap:

```sql
CREATE FUNCTION customer_sync_name() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.display_name IS NULL THEN
    NEW.display_name := NEW.name;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER customer_sync_name BEFORE INSERT OR UPDATE ON customer
FOR EACH ROW EXECUTE FUNCTION customer_sync_name();
```

**Step 3: backfill.** 80 million rows in batches of 5,000 is 16,000 batches. At an illustrative 50 ms per batch plus a 100 ms pause, that is 16,000 × 0.15 s = 2,400 s, about 40 minutes. The job watches replica lag and pauses above 5 seconds.

**Step 4: verify and constrain.** Run `SELECT count(*) FROM customer WHERE display_name IS NULL` (expect 0). Then add `CHECK (display_name IS NOT NULL) NOT VALID`, `VALIDATE` it, and `SET NOT NULL` as shown earlier.

**Step 5: switch reads.** Deploy code that reads `display_name`. It still writes both columns, so rolling back this deploy is safe.

**Step 6: stop writing the old column.** Deploy code that writes only `display_name`. Drop the trigger. Before this, make `name` nullable (`ALTER TABLE customer ALTER COLUMN name DROP NOT NULL`), or new inserts that omit it will fail.

**Step 7: contract.** After a week with no reads of `name` in query logs, `ALTER TABLE customer DROP COLUMN name`. In PostgreSQL this is a catalog change: the column is hidden immediately and its space is reclaimed as rows are rewritten later.

The rename took 3 deploys and about a week of calendar time instead of one statement, and nothing failed at any point.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One-step `ALTER` in a maintenance window | Simple | Downtime | Small tables, or downtime is acceptable |
| Expand and contract | No downtime, each step reversible | Several deploys, temporary dual writes | Renames, type changes, splits on live tables |
| `CREATE INDEX CONCURRENTLY` | Writes continue | Slower build, may leave an invalid index | Any index on a busy table |
| `NOT VALID` then `VALIDATE` | No long write-blocking scan | Two steps | Checks and foreign keys on large tables |
| Batched backfill | Short locks, resumable, controllable load | Takes longer, needs a job | Tables larger than a few hundred thousand rows |
| Trigger for dual writes | Covers every writer, including old code | Extra write cost, must be removed later | Rolling deploys where old code still writes |

Failure modes:

- **Lock queue pile-up.** An `ALTER` waiting behind a long transaction blocks everything behind it. Always set `lock_timeout`.
- **Invalid concurrent index.** A failed `CREATE INDEX CONCURRENTLY` leaves an index that slows writes and is not used for reads. Check `indisvalid` after every build.
- **Contract too early.** Dropping a column while a forgotten job or an old replica of the app still reads it breaks that reader. Check query logs before dropping.
- **Backfill races.** A row written by old code after its batch ran has a `NULL`. The dual-write trigger and a final verification query catch it.

## Common mistakes

- **Running `ALTER TABLE` without `lock_timeout`:** a waiting lock blocks all traffic on the table. Set a short timeout and retry.
- **Plain `CREATE INDEX` on a busy table:** writes are blocked for the whole build. Use `CREATE INDEX CONCURRENTLY` in its own non-transactional migration.
- **Renaming or dropping a column in one deploy:** running code still uses the old name. Use expand and contract across several deploys.
- **One giant backfill `UPDATE`:** long locks, WAL bursts, replica lag and a full rollback on failure. Backfill in idempotent primary-key batches.
- **`SET NOT NULL` directly on a large table:** a full scan under an exclusive lock. Add a `NOT VALID` check, validate it, then set `NOT NULL` (PostgreSQL 12+).
- **Editing an applied migration file:** environments diverge silently. Write a new migration instead.

## In an interview

Migrations come up as "how would you rename this column in production?" or "how do you add an index to a 500-million-row table?" Interviewers want to hear that you think about locks, running code and rollback, not just the final SQL.

A strong answer describes expand and contract with separate deploys, names the lock problems and their fixes (`lock_timeout`, `CONCURRENTLY`, `NOT VALID`), backfills in idempotent batches with throttling, and verifies before contracting.

Likely follow-ups:

- **"Why not just rename the column?"** The rename is instant, but old code still running during the deploy uses the old name and fails. Expand and contract keeps both versions working.
- **"What if `CREATE INDEX CONCURRENTLY` fails?"** It leaves an invalid index. Drop it with `DROP INDEX CONCURRENTLY` and retry, after fixing the cause, such as duplicates for a unique index.
- **"How do you know the backfill is finished?"** A verification query for remaining `NULL`s returns 0, and a validated `NOT NULL` or check constraint stops new ones.

## Practice

1. A migration file contains `BEGIN; CREATE INDEX CONCURRENTLY ...; COMMIT;`. What happens, and how do you fix it?

> [!TIP]
> **Answer:** PostgreSQL refuses: `CREATE INDEX CONCURRENTLY cannot run inside a transaction block`. Put the statement in its own migration and turn off the tool's automatic transaction for that file.

2. You must backfill 30 million rows at 5,000 rows per batch, with each batch taking 40 ms and a 60 ms pause. How long will it take?

> [!TIP]
> **Answer:** 30,000,000 / 5,000 = 6,000 batches. Each takes 0.04 + 0.06 = 0.1 s, so about 600 s, or 10 minutes, before any throttling for replica lag.

3. You want to change `orders.amount` from `integer` cents to `numeric(12,2)` on a large, busy table. Outline the safe steps.

> [!TIP]
> **Answer:** Expand: add `amount_numeric numeric(12,2)` as nullable. Dual write: new code (or a trigger) writes both columns. Backfill in batches with `amount_numeric = amount / 100.0` where it is `NULL`. Verify, add a `NOT VALID` check, validate it and set `NOT NULL`. Switch reads, stop writing `amount`, then drop it. A direct `ALTER COLUMN TYPE` would rewrite the table under an `ACCESS EXCLUSIVE` lock.

## Recap

- Track schema changes as ordered, immutable, versioned migrations; prefer rolling forward to down migrations.
- Every step must work with both the running code and the next code; expand, migrate, switch, then contract.
- DDL locks queue: set `lock_timeout` and retry so a waiting `ALTER` cannot block all traffic.
- Use `CREATE INDEX CONCURRENTLY` outside a transaction, and check for invalid indexes after.
- Add constraints with `NOT VALID` then `VALIDATE`; on PostgreSQL 12+, a validated check lets `SET NOT NULL` skip its scan.
- Backfill in idempotent primary-key batches with short transactions, throttling and a final verification.

## Further reading

- [PostgreSQL documentation: ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html): the lock each subcommand takes, `NOT VALID`, `VALIDATE CONSTRAINT` and when rewrites happen.
- [PostgreSQL documentation: CREATE INDEX](https://www.postgresql.org/docs/current/sql-createindex.html): the "Building Indexes Concurrently" section on locks, two-pass builds and invalid indexes.
- [PostgreSQL documentation: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html): the lock modes and their conflict table.
- [PostgreSQL documentation: Client Connection Defaults](https://www.postgresql.org/docs/current/runtime-config-client.html): `lock_timeout` and `statement_timeout`.
- [SQLite documentation: ALTER TABLE](https://www.sqlite.org/lang_altertable.html): what SQLite can alter in place and the twelve-step procedure for everything else.
- [MySQL documentation: Online DDL Operations](https://dev.mysql.com/doc/refman/8.0/en/innodb-online-ddl-operations.html): which InnoDB operations run instantly, in place or with a table copy.
