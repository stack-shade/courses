---
title: "Transactions and ACID"
slug: "16-transactions-and-acid"
number: 16
module: "transactions"
summary: "Atomicity, consistency, isolation and durability, with what each one does and does not promise, and how to handle commits that fail."
objectives:
  - "Explain each ACID property precisely, including what it does not promise"
  - "Group related writes into transactions and use savepoints"
  - "Handle commit failures, serialization errors and retries safely"
prerequisites: ["05-writing-data-and-constraints"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Transactions (tutorial)"
    url: "https://www.postgresql.org/docs/current/tutorial-transactions.html"
  - title: "PostgreSQL documentation: Transaction Isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "PostgreSQL documentation: Reliability and the Write-Ahead Log"
    url: "https://www.postgresql.org/docs/current/wal-intro.html"
  - title: "PostgreSQL documentation: PostgreSQL Error Codes"
    url: "https://www.postgresql.org/docs/current/errcodes-appendix.html"
  - title: "Python documentation: sqlite3 module"
    url: "https://docs.python.org/3/library/sqlite3.html"
---

## Why this matters

A wallet app moves $25 from Asha to Ben. The code runs two statements: subtract $25 from Asha's row, add $25 to Ben's row. It handles 400 transfers per second at peak.

Now imagine the app server is killed between the two statements. A deploy restarts it, or the machine loses power. Asha has been charged, Ben has not been paid, and $25 has left the system. At 400 transfers per second, a restart that interrupts work in flight for even 50 ms can leave around 20 half-done transfers. Nobody can tell which ones without reading logs by hand.

The second problem is quieter. Two transfers out of Asha's account run at the same moment. Each reads her balance of $30, each checks that $25 fits, and each subtracts $25. Both succeed. Asha's balance is now -$20, even though your code checked the balance every time.

A **transaction** is the database feature that fixes both problems. You mark a group of statements as one unit. The database promises that either all of them take effect or none do, that concurrent units do not trip over each other in ways you did not allow, and that once it says "committed" the result survives a crash. Those promises are usually summarised as **ACID**. This lesson takes each letter in turn and is precise about where each promise stops, because most production bugs in this area come from assuming a letter means more than it does.

This module uses **PostgreSQL** as the default dialect. Where MySQL, SQL Server, Oracle or SQLite behave differently, the text says so.

## Mental model

Think of a transaction as a private draft. While the draft is open, you can make many edits. Other sessions keep seeing the last published version. When you **commit**, every edit is published at once. If you **roll back**, or the database crashes before the commit is durable, the draft is thrown away as if it never existed.

```mermaid
stateDiagram-v2
    [*] --> Active: BEGIN
    Active --> Active: statements run
    Active --> Failed: an error occurs
    Active --> Committing: COMMIT
    Committing --> Committed: commit record is durable
    Committing --> Aborted: crash before durable
    Failed --> Aborted: ROLLBACK
    Active --> Aborted: ROLLBACK
    Committed --> [*]
    Aborted --> [*]
```

Notice the two end states. There is no "half committed" state. Every transaction ends either fully committed or fully aborted, and the database must be able to decide which one even after a crash. Notice also the `Failed` state: in PostgreSQL, once any statement in a transaction fails, the transaction can only be rolled back.

The four letters map to four jobs:

- **Atomicity**: all or nothing.
- **Consistency**: each commit moves the data from one valid state to another, according to the rules you declared.
- **Isolation**: concurrent transactions behave as if they ran with limited or no overlap, depending on the level you choose.
- **Durability**: a committed transaction survives a crash.

## Transactions in SQL

### Begin, commit, roll back

In PostgreSQL you open a transaction with `BEGIN` (or `START TRANSACTION`) and close it with `COMMIT` or `ROLLBACK`.

```sql
BEGIN;
UPDATE accounts SET balance = balance - 25 WHERE id = 'asha';
UPDATE accounts SET balance = balance + 25 WHERE id = 'ben';
COMMIT;
```

If you send a statement without `BEGIN`, PostgreSQL runs it in its own transaction and commits it immediately. This is called **autocommit**. It is why the broken wallet code above was broken: each `UPDATE` was its own transaction, so the first one was already permanent when the crash came.

Many client libraries change this default. Python's DB-API drivers, for example, usually open a transaction implicitly before the first statement and wait for you to call `commit()`. Check what your driver and ORM do. A connection that silently sits in an open transaction is as dangerous as one that silently autocommits.

### Savepoints

A **savepoint** marks a point inside a transaction that you can roll back to without abandoning the whole transaction.

```sql
BEGIN;
INSERT INTO orders (id, customer_id) VALUES (501, 7);
SAVEPOINT before_coupon;
UPDATE coupons SET used = true WHERE code = 'SPRING' AND used = false;
-- the coupon turned out to be invalid for this order
ROLLBACK TO SAVEPOINT before_coupon;
COMMIT;  -- the order is kept, the coupon change is not
```

Savepoints are how ORMs implement "nested transactions". They are not free: each one costs some bookkeeping, and very many savepoints in one transaction can slow PostgreSQL down.

### The aborted-transaction state

In PostgreSQL, if a statement inside a transaction fails, for example on a unique constraint, the whole transaction enters a failed state. Every later statement returns `ERROR: current transaction is aborted, commands ignored until end of transaction block` (SQLSTATE `25P02`) until you send `ROLLBACK` or roll back to a savepoint taken before the error. Other databases differ: by default MySQL and SQL Server roll back only the failed statement and let the transaction continue, which makes it easy to commit a transaction that is missing a step.

### Dialect differences

| Behaviour | PostgreSQL | MySQL (InnoDB) | SQL Server | SQLite |
|---|---|---|---|---|
| Start a transaction | `BEGIN` | `START TRANSACTION` or `BEGIN` | `BEGIN TRANSACTION` | `BEGIN` (or `BEGIN IMMEDIATE`) |
| Default without one | Autocommit each statement | Autocommit each statement | Autocommit each statement | Autocommit each statement |
| DDL inside a transaction | Most DDL is transactional and can be rolled back | DDL causes an implicit commit | Most DDL is transactional | DDL is transactional |
| After a failed statement | Whole transaction must roll back | Statement rolled back, transaction continues | Depends on the error and `XACT_ABORT` | Statement rolled back, transaction continues |

Transactional DDL matters for migrations. In PostgreSQL a migration that adds a table and a column can be wrapped in one transaction and rolled back as a unit. In MySQL each DDL statement commits on its own, so a migration that fails halfway leaves a half-applied schema.

### A runnable demonstration

SQLite ships with Python, so you can watch atomicity work without a server. The script below enforces "no negative balance" with a `CHECK` constraint. The second transfer fails on its first statement, and the transaction rolls back, leaving both balances untouched.

```python
import sqlite3

db = sqlite3.connect(":memory:", isolation_level=None)  # we manage transactions
db.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY, balance INTEGER NOT NULL CHECK (balance >= 0))")
db.executemany("INSERT INTO accounts VALUES (?, ?)", [("asha", 30), ("ben", 0)])

def transfer(src: str, dst: str, amount: int) -> None:
    db.execute("BEGIN")
    try:
        db.execute("UPDATE accounts SET balance = balance - ? WHERE id = ?", (amount, src))
        db.execute("UPDATE accounts SET balance = balance + ? WHERE id = ?", (amount, dst))
        db.execute("COMMIT")
    except sqlite3.Error as exc:
        db.execute("ROLLBACK")
        print("rolled back:", exc)

transfer("asha", "ben", 25)
transfer("asha", "ben", 25)   # would make asha negative
print(db.execute("SELECT id, balance FROM accounts ORDER BY id").fetchall())
# rolled back: CHECK constraint failed: accounts   (SQLite 3.26 wording; it varies by version)
# [('asha', 5), ('ben', 25)]
```

Notice that the constraint did the checking, not the application. That is the safe way to stop the "-$20" bug from the opening: the database refuses the second write no matter how the two transfers interleave.

## The four properties, precisely

Each letter is a promise with a boundary. The table below states both sides.

| Property | What it promises | What it does not promise | Main mechanism |
|---|---|---|---|
| Atomicity | All writes of a transaction take effect, or none do, even across a crash | That concurrent readers never see partial effects (that is isolation) | Write-ahead log and commit records; rollback discards changes |
| Consistency | Every commit satisfies the constraints you declared | That your business rules hold if you never declared them | Constraints, foreign keys, triggers, plus your own code |
| Isolation | Concurrent transactions only interfere in the ways the chosen level allows | Full serializability, unless you pick SERIALIZABLE | Locks, multi-version concurrency control, conflict detection |
| Durability | After a successful commit, the data survives a database or OS crash | Survival of a lost disk or a lost data centre | Flushing the log to stable storage with fsync; replicas for wider failures |

```mermaid
flowchart LR
    A[Atomicity] --> W["Write-ahead log"]
    D[Durability] --> W
    D --> F["fsync at commit"]
    C[Consistency] --> K["Constraints and triggers"]
    C --> APP["Application logic"]
    I[Isolation] --> L["Locks"]
    I --> M["MVCC snapshots"]
```

Notice that one mechanism, the write-ahead log, carries two letters. Atomicity and durability are both about crashes, and lesson 20 covers how the log provides them.

### Atomicity is about failure, not concurrency

"Atomic" in ACID means "cannot be split by a failure". It is easy to confuse with "atomic" in multithreaded programming, which means "other threads cannot see a halfway state". Hiding halfway states from other sessions is the job of isolation. A database could, in principle, be atomic but let other sessions read uncommitted changes. That is what the lowest isolation level, READ UNCOMMITTED, permits in the SQL standard.

### Consistency is mostly your job

The C is the odd one out. The database can only enforce rules it knows about: `NOT NULL`, `CHECK`, `UNIQUE`, foreign keys, exclusion constraints and triggers. "The sum of all balances never changes" or "a room is never double-booked" are invariants of your application. The database helps by making transactions atomic and isolated, so that a transaction which preserves the invariant on its own also preserves it when run alongside others. But if your code computes the wrong number, the database will commit the wrong number. Prefer declaring rules as constraints wherever you can, as lesson 5 showed.

### Isolation comes in levels

Perfect isolation, called **serializability**, means the result is the same as if the transactions had run one at a time in some order. It is expensive, so databases offer weaker levels and most default to one of them. PostgreSQL, Oracle and SQL Server default to READ COMMITTED; MySQL's InnoDB engine defaults to REPEATABLE READ. Lesson 17 covers exactly which anomalies each level allows. For now, remember that "I used a transaction" does not mean "no concurrency bugs".

### Durability has a radius

Durability means the commit survives the failures the database was designed for: a process crash, a kernel panic, a power cut, provided the storage honours flush requests. It does not survive a dead disk. For that you need replication or backups, covered in module 6. It also depends on settings. PostgreSQL's `synchronous_commit = off` lets a commit return before its log record is flushed, trading a short window of possible loss for speed. Lesson 20 explains the trade.

## Commit failures and retries

A transaction can fail at any statement or at `COMMIT` itself. Your code needs a plan for each kind of failure, and the plans differ.

### Errors you should retry

Some errors mean "you collided with another transaction; try the whole thing again". In PostgreSQL the two common ones are:

- **SQLSTATE 40001, serialization failure.** Raised at REPEATABLE READ and SERIALIZABLE when your transaction could not be ordered consistently with a concurrent one. The message starts with `could not serialize access`.
- **SQLSTATE 40P01, deadlock detected.** Two or more transactions waited on each other, and the database aborted one to break the cycle. Lesson 18 covers why.

For both, the right response is to roll back and rerun the *whole transaction* from the start, including its reads. Retrying only the failed statement is wrong, because the reads that led to it are stale. Use a small cap on attempts and a short randomised backoff so that colliding transactions do not collide again.

Errors such as a unique violation (`23505`) or a check violation (`23514`) are not collisions. They mean the request is invalid in the current state of the data. Retrying will fail the same way.

### The ambiguous commit

The hard case is when the connection drops while `COMMIT` is in flight. The database may have made the commit durable and lost the reply, or it may have crashed before the commit record reached disk. Your code cannot tell which.

```anim
{
  "type": "sequence",
  "title": "A commit whose reply is lost",
  "participants": ["App", "Database", "Disk"],
  "messages": [
    { "from": "App", "to": "Database", "label": "BEGIN; two UPDATEs", "caption": "The app runs the transfer inside a transaction." },
    { "from": "App", "to": "Database", "label": "COMMIT", "caption": "The app asks the database to commit." },
    { "from": "Database", "to": "Disk", "label": "flush commit record", "caption": "The database makes the commit durable on disk." },
    { "from": "Disk", "to": "Database", "label": "flushed", "caption": "The transfer is now committed and will survive a crash." },
    { "from": "Database", "to": "App", "label": "OK (connection drops)", "caption": "The reply is lost, so the app sees a network error." },
    { "from": "App", "to": "Database", "label": "retry? check first", "caption": "A blind retry would pay Ben twice; the app must check first." }
  ]
}
```

Notice that the database did everything right. The commit is durable, yet the app sees an error. A blind retry of a non-idempotent transfer would move another $25.

The fix is to make the transaction idempotent. Give each logical operation a unique key, generated once by the caller, and insert it in the same transaction as the effect, under a `UNIQUE` constraint:

```sql
BEGIN;
INSERT INTO transfers (request_id, src, dst, amount)
VALUES ('7f3c9a1e-5d2b-4c8e-9f60-2a1b3c4d5e6f', 'asha', 'ben', 25);
UPDATE accounts SET balance = balance - 25 WHERE id = 'asha';
UPDATE accounts SET balance = balance + 25 WHERE id = 'ben';
COMMIT;
```

If the retry hits a unique violation on `request_id`, the first attempt committed, and the app can read the stored row and report success. If the retry succeeds, the first attempt never committed. Either way the money moves once.

### A retry loop

The sketch below uses the psycopg 3 driver for PostgreSQL. It retries only serialization failures and deadlocks, reruns the whole function, and backs off with jitter.

```python
import random
import time

import psycopg
from psycopg import errors

RETRYABLE = (errors.SerializationFailure, errors.DeadlockDetected)

def run_in_transaction(conn: psycopg.Connection, work, attempts: int = 5):
    """Run work(conn) in one transaction, retrying the whole thing on collisions."""
    for attempt in range(attempts):
        try:
            with conn.transaction():
                return work(conn)
        except RETRYABLE:
            if attempt == attempts - 1:
                raise
            time.sleep(random.uniform(0, 0.01 * 2 ** attempt))  # full jitter
```

`conn.transaction()` commits when the block exits normally and rolls back when it raises, so every attempt starts clean. The function passed as `work` must do all of its reads inside the transaction; anything it read before the loop is stale on a retry.

## Keeping transactions short

A transaction holds resources until it ends. Row locks taken by its `UPDATE` statements block other writers to those rows. In PostgreSQL, an open transaction also stops vacuum from removing row versions that the transaction might still need, which lesson 19 explains. Long transactions therefore cause lock queues and table bloat for everyone else.

```mermaid
sequenceDiagram
    participant App
    participant DB as Database
    participant Pay as Payment provider
    App->>DB: BEGIN, UPDATE order (row lock taken)
    App->>Pay: charge card (2 s, sometimes 30 s)
    Pay-->>App: approved
    App->>DB: UPDATE order status, COMMIT
    Note over DB: row locked for the whole call
```

Notice that the row lock is held while the app waits on a network call it does not control. If the provider is slow for 30 seconds, every other transaction that touches that order waits 30 seconds too.

Rules that keep transactions short:

- **Never wait on a person or a remote service inside a transaction.** Do the external call first, or use a state machine: commit "payment pending", call the provider, then commit "paid" in a second short transaction.
- **Read what you need, write, commit.** Do the computation before `BEGIN` when it does not depend on locked data.
- **Batch large jobs.** Deleting 50 million rows in one transaction holds locks and log space for the whole run. Delete in batches of, say, 10,000 rows per transaction.
- **Set guards.** PostgreSQL's `idle_in_transaction_session_timeout` ends sessions that sit idle inside an open transaction, and `statement_timeout` caps any one statement.

## Worked example

A ticketing service sells seats for a 2,000-seat hall. Each purchase must decrement the hall's remaining count, insert a ticket row, and record the payment reference. Assumptions (illustrative): 300 purchases per second at on-sale time, each transaction takes about 5 ms inside the database, and the app servers restart during deploys.

**Step 1: find the invariants.** Remaining seats never go below zero. Every ticket row matches one decrement. Every payment reference is used once.

**Step 2: declare what the database can enforce.**

```sql
CREATE TABLE events (
  id         bigint PRIMARY KEY,
  remaining  integer NOT NULL CHECK (remaining >= 0)
);
CREATE TABLE tickets (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_id    bigint NOT NULL REFERENCES events(id),
  payment_ref text   NOT NULL UNIQUE
);
```

The `CHECK` covers the first invariant. The `UNIQUE` on `payment_ref` covers the third and doubles as the idempotency key.

**Step 3: group the writes.**

```sql
BEGIN;
UPDATE events SET remaining = remaining - 1 WHERE id = 42;
INSERT INTO tickets (event_id, payment_ref) VALUES (42, 'pay_8812');
COMMIT;
```

The decrement is a single `UPDATE` that computes from the current value, so two concurrent purchases cannot both read 1 and both write 0. The second one waits for the first one's row lock, then applies its own decrement to the new value. When the count is 0, the `CHECK` fails and the transaction rolls back.

**Step 4: trace a crash.**

```anim
{
  "type": "table",
  "title": "Seat purchase with a crash and a sold-out hall",
  "columns": ["Step", "remaining", "tickets", "State"],
  "frames": [
    { "rows": [["start", "1", "1,999", "committed"]], "caption": "One seat is left and 1,999 tickets exist." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"]], "highlight": [[1, 1]], "caption": "T1 decrements to 0 inside its transaction." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"], ["crash", "1", "1,999", "T1 aborted"]], "highlightRows": [2], "caption": "The server crashes before COMMIT, so recovery discards T1." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"], ["crash", "1", "1,999", "T1 aborted"], ["T2 commit", "0", "2,000", "committed"]], "highlight": [[3, 1], [3, 2]], "caption": "T2 buys the last seat; count and tickets agree." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"], ["crash", "1", "1,999", "T1 aborted"], ["T2 commit", "0", "2,000", "committed"], ["T3 UPDATE", "0", "2,000", "CHECK fails"]], "highlightRows": [4], "caption": "T3 would make remaining -1, so the CHECK rolls it back." }
  ]
}
```

Notice that the counts always agree after every committed step. The crash left no trace, and the sold-out case was rejected by a declared rule.

**Step 5: handle the unknown commit.** A client's connection drops during `COMMIT` for `pay_8812`. It retries. If the retry fails with a unique violation on `payment_ref`, the first attempt committed; the app returns the existing ticket. If it succeeds, the first attempt did not commit. No double sale either way.

**Step 6: check the load.** 300 purchases per second against one hot `events` row, each holding the row lock for about 5 ms, means the row is locked 300 × 5 ms = 1,500 ms per second. That is more than one second of lock time per second, so purchases queue behind each other and latency grows without bound. The single counter is a contention point. Two common fixes: shorten the time the lock is held by doing the `UPDATE` last, just before `COMMIT`, or split the hall into sections with their own counters. The case study "Design inventory that never oversells" goes further.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Autocommit each statement | Simplest; locks held for one statement | No grouping; a crash can leave half a change | A single statement is the whole operation |
| Explicit short transaction | All-or-nothing grouping, consistent reads | Must handle retries and the aborted state | Several writes must agree |
| Savepoints inside a transaction | Recover from one failed step without losing the rest | Extra overhead; easy to hide errors | An optional step may fail, such as a coupon |
| One large transaction for a batch job | Simple to reason about | Long locks, bloat, huge rollback if it fails | Small batches only |
| Many small batch transactions | Short locks, progress survives failure | Job must be restartable and idempotent | Backfills, purges, migrations |

Failure modes to plan for:

- **Partial writes from autocommit.** Related statements sent without a transaction. A crash leaves one applied and one not.
- **Committing after an ignored error.** In databases that continue after a failed statement, code that swallows the error commits a transaction missing a step.
- **Ambiguous commit.** The commit succeeded, the reply was lost, and a blind retry repeats the effect.
- **Idle in transaction.** A session opens a transaction and then waits on user input or a slow call, holding locks and blocking cleanup.
- **Durability weaker than assumed.** Settings such as `synchronous_commit = off`, `fsync = off` or a disk cache without power-loss protection mean "committed" may not survive a power cut.

## Common mistakes

- **Assuming the ORM opened a transaction:** many ORMs autocommit unless you ask for a transaction block, so a two-step change is not atomic. Wrap related writes in an explicit transaction and test the crash path.
- **Checking a rule in code and then writing:** two concurrent transactions both pass the check and both write. Express the rule as a constraint or as a single conditional `UPDATE`.
- **Retrying only the failed statement:** after a serialization failure or deadlock, the earlier reads are stale. Roll back and rerun the whole transaction.
- **Retrying everything:** a unique or check violation will fail again on every attempt. Retry only `40001` and `40P01`, plus connection errors on idempotent work.
- **Calling external services inside a transaction:** locks are held for the length of the slowest call. Split the work into short transactions around the call.
- **Treating durability as backup:** a committed row on a failed disk is gone. Use replicas and tested backups for that radius.

## In an interview

Transactions come up in any design that moves money, stock or seats: "What happens if the server crashes halfway through?" or "How do you stop two users buying the last item?"

A strong answer names the invariant first, then says which part the database enforces (constraints, a single conditional `UPDATE`, a transaction around the related writes) and which isolation level is in use. It separates atomicity (crash safety) from isolation (concurrency), explains the ambiguous commit and solves it with an idempotency key stored in the same transaction, and keeps transactions short with no external calls inside.

Likely follow-ups:

- **"Is a transaction enough to prevent double-spending?"** Not by itself. At PostgreSQL's default READ COMMITTED level, a read followed by a write in application code can still lose an update. Use a single atomic `UPDATE` with a `CHECK`, a row lock, or SERIALIZABLE with retries.
- **"What does durability actually guarantee?"** That a commit acknowledged to the client survives a crash of the database or OS, provided the storage honours flushes. It does not cover disk loss; replication and backups do.
- **"When would you retry a transaction?"** On serialization failures and deadlocks, rerunning the whole transaction with a capped number of attempts and jittered backoff.

## Practice

1. A service sends `UPDATE stock SET qty = qty - 1 WHERE sku = 'A1'` and then `INSERT INTO order_lines ...` in autocommit mode. The insert fails on a foreign key. What state is the database in, and how do you fix the code?

> [!TIP]
> **Answer:** The stock decrement committed on its own, but no order line exists, so one unit has vanished. Wrap both statements in `BEGIN ... COMMIT`; the foreign key failure then rolls back the decrement too.

2. In PostgreSQL, a transaction runs three statements. The second fails with a unique violation and the code catches the exception and runs the third. What happens, and what would happen in MySQL?

> [!TIP]
> **Answer:** In PostgreSQL the third statement fails with "current transaction is aborted", and only a `ROLLBACK` (or rolling back to an earlier savepoint) ends the state. In MySQL the failed statement is rolled back but the transaction continues, so the third statement runs and a `COMMIT` would save the first and third statements without the second.

3. A hot counter row is updated by 500 transactions per second. Each holds the row lock for 3 ms. Is that sustainable?

> [!TIP]
> **Answer:** No. 500 × 3 ms = 1,500 ms of lock time per second exceeds one second, so the queue grows without bound. Shorten the lock hold, for example by updating the counter last, or split the counter into several rows and sum them on read.

## Recap

- A transaction groups statements so they commit together or not at all.
- Without `BEGIN`, PostgreSQL autocommits each statement; drivers and ORMs may change that default.
- Atomicity is about crashes and failures; isolation is about concurrent sessions.
- Consistency only covers rules you declared, so declare invariants as constraints.
- Durability survives crashes, not disk loss, and depends on flush settings.
- Retry the whole transaction on `40001` and `40P01`; never blindly retry an ambiguous commit without an idempotency key.
- Keep transactions short and never wait on people or remote services inside one.

## Further reading

- [PostgreSQL documentation: Transactions](https://www.postgresql.org/docs/current/tutorial-transactions.html): the tutorial chapter on `BEGIN`, `COMMIT` and savepoints.
- [PostgreSQL documentation: Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html): the levels and the retry advice for serialization failures.
- [PostgreSQL documentation: Reliability and the Write-Ahead Log](https://www.postgresql.org/docs/current/wal-intro.html): how durability depends on the log and on storage that honours flushes.
- [PostgreSQL documentation: Error Codes](https://www.postgresql.org/docs/current/errcodes-appendix.html): the SQLSTATE values, including `40001`, `40P01` and `25P02`.
- [Python sqlite3 documentation](https://docs.python.org/3/library/sqlite3.html): how the standard library driver opens and commits transactions.
