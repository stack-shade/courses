---
title: "Locking and deadlocks"
slug: "18-locking-and-deadlocks"
number: 18
module: "transactions"
summary: "Row and table locks, SELECT FOR UPDATE, SKIP LOCKED job queues, optimistic concurrency with version columns, and how deadlocks are detected and prevented."
objectives:
  - "Use explicit row and table locks correctly, including NOWAIT and SKIP LOCKED"
  - "Use optimistic concurrency with a version column"
  - "Prevent deadlocks with lock ordering and resolve them with retries"
prerequisites: ["17-isolation-levels-and-anomalies"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Explicit Locking"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "PostgreSQL documentation: SELECT, The Locking Clause"
    url: "https://www.postgresql.org/docs/current/sql-select.html"
  - title: "PostgreSQL documentation: Lock Management settings"
    url: "https://www.postgresql.org/docs/current/runtime-config-locks.html"
  - title: "PostgreSQL documentation: Transaction Isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "MySQL Reference Manual: InnoDB Locking"
    url: "https://dev.mysql.com/doc/refman/8.0/en/innodb-locking.html"
---

## Why this matters

A payments service moves money between accounts. Transfer A moves $10 from account 1 to account 2. Transfer B, at the same moment, moves $5 from account 2 to account 1. Each transfer locks the source row first, then the destination row. A locks row 1; B locks row 2. Now A waits for row 2 and B waits for row 1. Neither can ever finish. This is a **deadlock**. PostgreSQL notices after about one second (the default `deadlock_timeout`) and kills one of them with an error. At 500 transfers per second with many pairs of accounts trading back and forth, that can mean a steady stream of aborted transfers and one-second stalls.

Elsewhere in the same company, a job queue lives in a table. Twenty workers poll it with `SELECT ... WHERE status = 'queued' ORDER BY id LIMIT 1 FOR UPDATE`. All twenty pick the same oldest row. One gets the lock; nineteen wait for it. When it commits, the nineteen wake up, find the row no longer queued, and try again. The queue runs at roughly the speed of one worker.

Lesson 17 showed that the default isolation level allows lost updates and write skew, and that one fix is to lock the right rows. This lesson covers how locks work, which ones to take, how to use them for queues and for optimistic concurrency, and how to stop locks from deadlocking. Examples use PostgreSQL, with notes on MySQL InnoDB.

## Mental model

A **lock** is a reservation on a resource, such as a row or a table, held by a transaction. The database keeps a lock table: who holds what, in which mode, and who is waiting. When you ask for a lock that **conflicts** with one already held, you wait in a queue until the holder ends its transaction.

```mermaid
flowchart LR
    T1["T1 holds row 1"] --> R1[("Row 1")]
    T2["T2 wants row 1"] -.->|waits| R1
    T3["T3 wants row 1"] -.->|waits| R1
    R1 --> E{"T1 commits or rolls back"}
    E --> N["Next waiter gets the lock"]
```

Notice that row locks in PostgreSQL are released only when the transaction ends, not when the statement ends. A lock taken in the first statement of a 30-second transaction blocks others for 30 seconds. That is why lesson 16 insisted on short transactions.

Two broad strategies use locks differently:

- **Pessimistic**: lock first, then read and write. Others wait. Good when conflicts are common.
- **Optimistic**: read without locking, then write only if nothing changed in the meantime, and retry otherwise. Good when conflicts are rare.

## Row locks and SELECT FOR UPDATE

### Implicit locks from writes

Every `UPDATE` and `DELETE` locks the rows it changes until the transaction ends. A second transaction trying to change the same row waits. Plain `SELECT` takes no row locks in PostgreSQL. Thanks to multi-version concurrency control, covered in lesson 19, readers do not block writers and writers do not block readers.

### Explicit row locks

To lock rows you are about to change, before you change them, add a locking clause to `SELECT`:

```sql
BEGIN;
SELECT balance FROM accounts WHERE id = 1 FOR UPDATE;
-- application checks the balance, computes the new value
UPDATE accounts SET balance = 90 WHERE id = 1;
COMMIT;
```

Any other transaction that tries to `UPDATE`, `DELETE` or `SELECT ... FOR UPDATE` row 1 now waits until this one commits. This turns the two-step read-modify-write from lesson 17 into a safe one at READ COMMITTED: the second checkout waits, then reads the new value.

PostgreSQL has four row lock strengths. Weaker ones let more work run in parallel.

| Lock mode | Taken by | Conflicts with |
|---|---|---|
| `FOR KEY SHARE` | Foreign key checks on the referenced row | `FOR UPDATE` |
| `FOR SHARE` | Explicit request | `FOR NO KEY UPDATE`, `FOR UPDATE` |
| `FOR NO KEY UPDATE` | `UPDATE` that does not change key columns | `FOR SHARE`, `FOR NO KEY UPDATE`, `FOR UPDATE` |
| `FOR UPDATE` | `DELETE`, `UPDATE` of a key column, explicit request | All four |

The split between `FOR UPDATE` and `FOR NO KEY UPDATE` exists so that inserting a child row (which takes `FOR KEY SHARE` on its parent for the foreign key) does not wait behind an ordinary update to the parent's non-key columns.

### Not waiting: NOWAIT and lock_timeout

Sometimes waiting is the wrong answer. `FOR UPDATE NOWAIT` fails immediately with SQLSTATE `55P03` (lock not available) if any target row is locked. The `lock_timeout` setting caps how long any lock wait may last:

```sql
SET LOCAL lock_timeout = '200ms';
SELECT * FROM seats WHERE id = 17 FOR UPDATE;
```

Use these for user-facing requests where a fast "try again" beats a long hang.

### Table locks

Every statement also takes a table-level lock. PostgreSQL has eight table lock modes, from `ACCESS SHARE` (taken by `SELECT`) to `ACCESS EXCLUSIVE` (taken by most forms of `ALTER TABLE`, `DROP TABLE`, `TRUNCATE` and `VACUUM FULL`). Ordinary reads and writes take weak modes that do not conflict with each other. `ACCESS EXCLUSIVE` conflicts with everything, including plain `SELECT`.

The dangerous part is the queue. Lock requests wait in order. If a long-running query holds `ACCESS SHARE` and a migration asks for `ACCESS EXCLUSIVE`, the migration waits. Every new `SELECT` that arrives after the migration then queues behind it, even though it does not conflict with the long query. The table looks down.

```mermaid
sequenceDiagram
    participant R as Report (ACCESS SHARE)
    participant M as ALTER TABLE
    participant Q as New SELECTs
    R->>R: long query holds ACCESS SHARE
    M->>M: requests ACCESS EXCLUSIVE, waits
    Q->>Q: request ACCESS SHARE, queue behind ALTER
    Note over Q: reads stall until the report ends
```

Notice that the new `SELECT`s are blocked by a lock that has not even been granted yet. The fix is to run schema changes with a short `lock_timeout`, for example `SET lock_timeout = '2s'`, and retry, so a waiting migration gives up instead of stalling the table.

### Advisory locks

PostgreSQL also offers **advisory locks**: locks on an arbitrary 64-bit number that the database does not attach to any row. `pg_advisory_xact_lock(42)` takes one until the transaction ends. They are useful for "only one instance runs the nightly job" without a dedicated table.

## Queues with SKIP LOCKED

`SKIP LOCKED` tells a locking `SELECT` to pass over rows that another transaction has locked, instead of waiting. Each worker claims a different row.

```sql
WITH next_job AS (
  SELECT id
  FROM jobs
  WHERE status = 'queued'
  ORDER BY id
  LIMIT 1
  FOR UPDATE SKIP LOCKED
)
UPDATE jobs
SET status = 'running', started_at = now()
FROM next_job
WHERE jobs.id = next_job.id
RETURNING jobs.id, jobs.payload;
```

```anim
{
  "type": "table",
  "title": "Three workers claim jobs with SKIP LOCKED",
  "columns": ["job", "status", "locked by"],
  "frames": [
    { "rows": [["101", "queued", "-"], ["102", "queued", "-"], ["103", "queued", "-"], ["104", "queued", "-"]], "caption": "Four jobs wait in the queue, none locked." },
    { "rows": [["101", "running", "W1"], ["102", "queued", "-"], ["103", "queued", "-"], ["104", "queued", "-"]], "highlightRows": [0], "caption": "Worker 1 locks job 101, the oldest." },
    { "rows": [["101", "running", "W1"], ["102", "running", "W2"], ["103", "queued", "-"], ["104", "queued", "-"]], "highlightRows": [1], "caption": "Worker 2 skips locked 101 and takes 102 without waiting." },
    { "rows": [["101", "running", "W1"], ["102", "running", "W2"], ["103", "running", "W3"], ["104", "queued", "-"]], "highlightRows": [2], "caption": "Worker 3 skips both and takes 103." },
    { "rows": [["101", "done", "-"], ["102", "running", "W2"], ["103", "running", "W3"], ["104", "running", "W1"]], "highlight": [[0, 1], [3, 2]], "caption": "W1 commits 101 and claims 104; workers never queued behind each other." }
  ]
}
```

Notice that no worker ever waits. Without `SKIP LOCKED`, workers 2 and 3 would queue on job 101 and then retry.

Design points for table-backed queues:

- **Claim in a short transaction, work outside it.** If a job takes 2 minutes, commit the `running` status first and do the work afterwards. Holding the row lock for 2 minutes keeps the transaction open, and long transactions hurt vacuum. Use a `started_at` timestamp so a sweeper can requeue jobs whose worker died.
- **Index the claim query.** A partial index such as `CREATE INDEX ON jobs (id) WHERE status = 'queued'` keeps the scan short as the table grows.
- **Know the limits.** `SKIP LOCKED` gives an inconsistent view of the table on purpose, so use it only for work distribution, not for reports. MySQL 8.0 and later also support `SKIP LOCKED` and `NOWAIT`.

## Optimistic concurrency with a version column

Pessimistic locks fit short transactions inside the database. They do not fit a user who opens an edit form, goes to lunch and saves an hour later. You cannot hold a row lock for an hour.

**Optimistic concurrency control** adds a `version` column. You read the row and its version without locking. When you write, you require the version to be unchanged and bump it:

```sql
-- read (no lock): returns title, body, version = 7
SELECT title, body, version FROM documents WHERE id = 55;

-- later, write only if nobody else saved in between
UPDATE documents
SET    body = 'new text', version = version + 1
WHERE  id = 55 AND version = 7;
```

If the `UPDATE` reports 1 row changed, you won. If it reports 0 rows, someone else saved first. You then reload, merge or show a conflict to the user. Either way no update is lost silently.

```mermaid
sequenceDiagram
    participant A as Editor A
    participant DB as Database
    participant B as Editor B
    A->>DB: read doc 55, version 7
    B->>DB: read doc 55, version 7
    A->>DB: UPDATE ... WHERE version = 7
    DB-->>A: 1 row, now version 8
    B->>DB: UPDATE ... WHERE version = 7
    DB-->>B: 0 rows, conflict
```

Notice that B's write fails cleanly because its precondition is stale. The same idea maps onto HTTP: send the version as an `ETag`, and require `If-Match` on `PUT`, returning `412 Precondition Failed` on mismatch.

A timestamp column can serve as the version, but clock resolution and clock changes make it weaker than an integer. Many ORMs support this pattern directly, often called "optimistic locking".

| Approach | Holds locks while | Conflict shows up as | Best when |
|---|---|---|---|
| `SELECT ... FOR UPDATE` | The transaction is open | Waiting | Conflicts are frequent, transaction is short |
| `NOWAIT` or `lock_timeout` | The transaction is open | Immediate error | User-facing requests that should fail fast |
| Version column | Only during the final `UPDATE` | Zero rows updated | Long think time, rare conflicts |
| SERIALIZABLE | Nothing extra | `40001` at some statement or commit | Rules across many rows, rare conflicts |

## Deadlocks

### How they form

A deadlock is a cycle of waiting. The database models it with a **wait-for graph**: one node per transaction, and an arrow from T1 to T2 when T1 waits for a lock T2 holds. A cycle in the graph means none of the transactions in it can ever proceed.

```anim
{
  "type": "graph",
  "title": "A wait-for graph forms a cycle",
  "nodes": [
    { "id": "t1", "label": "T1 transfer 1 to 2", "col": 0, "row": 1 },
    { "id": "r1", "label": "Row 1", "col": 2, "row": 0 },
    { "id": "r2", "label": "Row 2", "col": 2, "row": 2 },
    { "id": "t2", "label": "T2 transfer 2 to 1", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "t1", "to": "r1", "label": "holds" },
    { "from": "t2", "to": "r2", "label": "holds" },
    { "from": "t1", "to": "r2", "label": "waits" },
    { "from": "t2", "to": "r1", "label": "waits" }
  ],
  "frames": [
    { "active": ["t1", "r1"], "edges": [["t1", "r1"]], "caption": "T1 locks row 1, its source account." },
    { "active": ["t2", "r2"], "edges": [["t1", "r1"], ["t2", "r2"]], "caption": "T2 locks row 2, its own source account." },
    { "active": ["t1", "r2"], "edges": [["t1", "r1"], ["t2", "r2"], ["t1", "r2"]], "status": { "t1": "waiting" }, "caption": "T1 asks for row 2 and waits for T2." },
    { "active": ["t2", "r1"], "edges": [["t1", "r1"], ["t2", "r2"], ["t1", "r2"], ["t2", "r1"]], "status": { "t1": "waiting", "t2": "waiting" }, "caption": "T2 asks for row 1 and waits for T1: a cycle." },
    { "active": ["t1", "r2"], "edges": [["t1", "r1"], ["t1", "r2"]], "status": { "t1": "granted", "t2": "aborted" }, "muted": ["t2"], "caption": "The detector aborts T2; its locks free and T1 gets row 2." }
  ]
}
```

Notice that each transaction did something reasonable on its own. The deadlock comes only from the opposite lock order.

### Detection

PostgreSQL does not check for cycles on every lock request, because that would be expensive. Instead, a transaction that has waited for `deadlock_timeout` (default 1 second) runs a check of the wait-for graph. If it finds a cycle, it aborts one transaction in it, with:

```text
ERROR:  deadlock detected
DETAIL:  Process 4121 waits for ShareLock on transaction 9001; blocked by process 4188.
```

The SQLSTATE is `40P01`. The PostgreSQL documentation notes that which transaction gets aborted is hard to predict, so code must not rely on it. The survivor continues as if nothing happened. The victim rolls back and should be retried as a whole, as lesson 16 described.

MySQL InnoDB detects deadlocks immediately by default (`innodb_deadlock_detect`) and rolls back the transaction it judges smaller, by rows changed. Where detection is turned off, `innodb_lock_wait_timeout` ends long waits instead.

### Prevention: lock ordering

The reliable cure is to make every transaction acquire locks in the same global order. If every transfer locks the lower account ID first, the cycle in the graph above cannot form: both transactions ask for row 1 first, one waits, and the other finishes.

```sql
BEGIN;
SELECT id FROM accounts WHERE id IN (1, 2) ORDER BY id FOR UPDATE;
UPDATE accounts SET balance = balance - 10 WHERE id = 1;
UPDATE accounts SET balance = balance + 10 WHERE id = 2;
COMMIT;
```

In practice PostgreSQL locks rows in the order the query returns them, so the `ORDER BY` sets the order. Other prevention habits:

- **Keep transactions short.** Fewer locks held for less time means fewer chances to overlap.
- **Update in a consistent order in batch jobs.** A bulk `UPDATE ... WHERE id IN (...)` running alongside another one in a different order can deadlock on its own.
- **Lock the parent first.** When a transaction changes an order and its lines, always lock the order row first.
- **Watch foreign keys and gap locks.** In InnoDB, gap locks from range scans and inserts cause deadlocks that do not appear in the SQL text. Read the deadlock report (`SHOW ENGINE INNODB STATUS`) to see which locks were involved.

## Worked example

A wallet service runs 500 transfers per second between 100,000 accounts. Some merchant accounts are very active, so pairs such as (merchant 7, user 4,210) see transfers in both directions within the same second. Assumptions (illustrative): each transfer holds its locks for 4 ms, and the current code locks source then destination.

**Step 1: observe.** The logs show bursts of `deadlock detected`. Each deadlock costs the victim's work plus at least the 1-second `deadlock_timeout` that elapses before detection runs. Both transactions in the cycle stall for that second, and anything queued behind their locks stalls too.

**Step 2: fix the order.** Change the transfer to lock both rows with `ORDER BY id FOR UPDATE` before updating. Deadlocks between two-account transfers disappear, because every transaction requests the lower ID first. The remaining contention is plain waiting: a transfer touching merchant 7 waits up to a few milliseconds for the one before it.

**Step 3: check the hot row.** Merchant 7 receives 150 of the 500 transfers per second. At 4 ms of lock time each, that is 150 × 4 ms = 600 ms of lock time per second on one row. That is 60% busy: workable, but bursts will queue. If the merchant grows to 300 transfers per second, it needs 1,200 ms per second and the queue grows without bound. Options then are to shorten the lock hold (do the merchant's `UPDATE` last, right before commit) or to split the merchant balance across several sub-account rows and sum them for display.

**Step 4: keep a retry anyway.** Lock ordering removes the cycles you know about. A new code path written next year may not follow the rule. Keep the whole-transaction retry on `40P01` and alert when its rate rises.

**Step 5: move the queue to SKIP LOCKED.** The payout job queue with 20 workers was running at about one worker's speed. With `FOR UPDATE SKIP LOCKED` and a partial index on queued jobs, each worker claims its own row. If one job takes 50 ms of work (illustrative), 20 workers can process up to about 20 / 0.05 s = 400 jobs per second, instead of about 20.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `SELECT ... FOR UPDATE` | Simple, correct read-modify-write | Waiting; deadlock risk if orders differ | Short transactions on contended rows |
| `NOWAIT` or `lock_timeout` | Fast failure instead of hanging | Callers must handle and retry errors | User requests, migrations |
| `SKIP LOCKED` | Parallel queue consumers without waiting | Inconsistent view; only for work claiming | Job and outbox queues in a table |
| Version column (optimistic) | No locks held during think time | Conflicts surface as errors to resolve | Edit forms, APIs with ETags |
| Lock ordering | Removes known deadlock cycles | Discipline across all code paths | Any transaction locking several rows |
| Advisory locks | Mutual exclusion without a table | Easy to leak with session-level locks | Singleton jobs, coarse coordination |

Failure modes to plan for:

- **Lock queue pile-up.** A waiting `ACCESS EXCLUSIVE` request blocks every later reader on the table.
- **Long holders.** A transaction that stays open, for example idle in transaction, blocks every writer to its rows.
- **Deadlock storms.** Many transactions locking the same rows in different orders produce frequent aborts and 1-second stalls.
- **Silent lost updates with optimistic locking.** Code that ignores the "0 rows updated" result loses the conflict it was meant to catch.
- **Session advisory locks that leak.** A session-level advisory lock held by a pooled connection stays held after the request ends. Prefer the transaction-level variant.

## Common mistakes

- **Reading without a lock, then updating a constant:** the lost update from lesson 17. Use `FOR UPDATE`, an atomic update or a version check.
- **Locking rows in request order:** two transactions touching the same rows in different orders deadlock. Sort keys and lock with `ORDER BY ... FOR UPDATE`.
- **Polling a queue with plain `FOR UPDATE`:** all workers line up behind the oldest row. Add `SKIP LOCKED` and claim in a short transaction.
- **Ignoring the row count on an optimistic update:** zero rows means a conflict, not success. Check it and handle it.
- **Running `ALTER TABLE` without `lock_timeout`:** a migration waiting behind one long query blocks all reads. Set a short timeout and retry.
- **Not retrying deadlock victims:** a `40P01` is a normal event under concurrency. Retry the whole transaction and alert on the rate.

## In an interview

Locking comes up in "two users book the last seat", "design a job queue on Postgres" and "how do you avoid deadlocks?"

A strong answer chooses between pessimistic and optimistic control based on conflict rate and think time, uses `SELECT ... FOR UPDATE` for short contended transactions, `SKIP LOCKED` for queues, and a version column for long edits. On deadlocks, it explains the wait-for graph, says the database detects cycles and aborts a victim, and prevents them with a consistent lock order plus a retry.

Likely follow-ups:

- **"How does the database detect a deadlock?"** It builds a wait-for graph of transactions and looks for a cycle. PostgreSQL runs the check after a transaction has waited `deadlock_timeout`; InnoDB checks on each wait by default.
- **"Optimistic or pessimistic?"** Optimistic when conflicts are rare or think time is long, because no lock is held. Pessimistic when conflicts are frequent, because repeated optimistic retries waste work.
- **"Why not use a message broker instead of SKIP LOCKED?"** You can. A table queue keeps the enqueue in the same transaction as the business write, which a separate broker cannot do without an outbox.

## Practice

1. Transaction A runs `UPDATE accounts ... WHERE id = 5` then `WHERE id = 9`. Transaction B runs the same two updates in the order 9 then 5. Draw the wait-for graph after each has done its first update and started its second. How do you fix it?

> [!TIP]
> **Answer:** A holds 5 and waits for 9; B holds 9 and waits for 5. The graph has edges A to B and B to A, a cycle. Fix it by locking both rows in ID order first, `SELECT ... WHERE id IN (5, 9) ORDER BY id FOR UPDATE`, so both request 5 first.

2. An edit form loads a document with `version = 12`. The user saves 20 minutes later and the `UPDATE ... WHERE id = 3 AND version = 12` reports 0 rows. What happened, and what should the app do?

> [!TIP]
> **Answer:** Someone else saved in between, bumping the version to 13 or later. The app should reload the current document and either merge the edits or show the conflict to the user. It must not retry the same write blindly.

3. Ten workers each take 200 ms per job. With plain `FOR UPDATE` they serialise on the oldest row. Roughly what throughput can `SKIP LOCKED` reach?

> [!TIP]
> **Answer:** About 10 / 0.2 s = 50 jobs per second, if claiming is cheap and the work happens after the claim commits, compared with about 5 per second when workers serialise.

## Recap

- Row locks last until the transaction ends; plain `SELECT` takes none in PostgreSQL.
- `SELECT ... FOR UPDATE` makes read-modify-write safe; weaker modes reduce blocking.
- `NOWAIT` and `lock_timeout` turn waits into fast errors; use them for migrations.
- `SKIP LOCKED` lets queue workers claim different rows without waiting.
- A version column gives optimistic concurrency with no lock during think time.
- Deadlocks are cycles in the wait-for graph; the database aborts a victim with `40P01`.
- Prevent deadlocks with a consistent lock order, and still retry victims.

## Further reading

- [PostgreSQL documentation: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html): table and row lock modes, conflict tables, deadlocks and advisory locks.
- [PostgreSQL documentation: SELECT](https://www.postgresql.org/docs/current/sql-select.html): the locking clause, including `NOWAIT` and `SKIP LOCKED`.
- [PostgreSQL documentation: Lock Management](https://www.postgresql.org/docs/current/runtime-config-locks.html): `deadlock_timeout` and related settings.
- [MySQL Reference Manual: InnoDB Locking](https://dev.mysql.com/doc/refman/8.0/en/innodb-locking.html): record, gap and next-key locks in InnoDB.
- [MySQL Reference Manual: Deadlocks in InnoDB](https://dev.mysql.com/doc/refman/8.0/en/innodb-deadlocks.html): how InnoDB detects deadlocks and chooses a victim.
