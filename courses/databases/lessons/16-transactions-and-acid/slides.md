---
title: "Transactions and ACID"
subtitle: "Module 4: Transactions and concurrency"
---

<!-- layout: title -->
# Transactions and ACID
What each letter promises, and where each promise stops.

???
This lesson opens the module on transactions and concurrency. We use PostgreSQL as the default dialect and point out where other databases differ. By the end you will know what ACID really guarantees and how to handle a commit that fails.

---

<!-- layout: numbers -->
# Two statements, one crash
- **$25** leaves Asha before the crash
- **$0** reaches Ben after it
- **400 transfers/s** at peak
- **~20** half-done transfers in a 50 ms interruption

???
A wallet transfer is two updates. If the app dies between them, money disappears. At four hundred transfers a second, even a fifty millisecond interruption can leave about twenty broken transfers that nobody can find without digging through logs.

---

<!-- layout: diagram -->
# A transaction is a private draft
```mermaid
stateDiagram-v2
    [*] --> Active: BEGIN
    Active --> Failed: error
    Active --> Committed: COMMIT durable
    Active --> Aborted: ROLLBACK or crash
    Failed --> Aborted: ROLLBACK
```
There is no half-committed state.

???
While a transaction is open, its changes are a private draft. Commit publishes every change at once, and rollback or a crash throws the draft away. In PostgreSQL, once a statement fails, the transaction can only be rolled back.

---

<!-- layout: code -->
# Group related writes
```sql
BEGIN;
UPDATE accounts SET balance = balance - 25 WHERE id = 'asha';
UPDATE accounts SET balance = balance + 25 WHERE id = 'ben';
COMMIT;
-- without BEGIN, each UPDATE autocommits on its own
```

???
Wrap related statements in BEGIN and COMMIT. Without BEGIN, PostgreSQL commits each statement immediately, which is called autocommit. Drivers and ORMs sometimes change this default, so check what yours does.

---

<!-- layout: section -->
# The four letters
Each one is a promise with a boundary.

???
Most bugs in this area come from assuming a letter means more than it does. So for each one we say what it promises and what it does not.

---

<!-- layout: compare -->
# Atomicity versus isolation
## Atomicity
- All or nothing, even across a crash
- About failures
- Provided by the log and rollback
## Isolation
- What concurrent sessions can see of each other
- About concurrency
- Provided by locks and snapshots

???
Atomic in ACID means a failure cannot split the transaction. It does not mean other sessions cannot see partial work; that is isolation. Keep the two apart and many design questions become easier.

---

<!-- layout: bullets -->
# Consistency is mostly your job
- The database enforces only **declared** rules
- `NOT NULL`, `CHECK`, `UNIQUE`, foreign keys, triggers
- Business invariants live in your code unless declared
- Prefer constraints over checks in application code

???
The C in ACID is the odd one out. The database can only enforce rules it knows about. If your code computes the wrong number, the database will happily commit it, so declare every rule you can.

---

<!-- layout: bullets -->
# Isolation and durability have limits
- PostgreSQL defaults to **READ COMMITTED**, not serializable
- MySQL InnoDB defaults to **REPEATABLE READ**
- Durability survives crashes, **not** a dead disk
- `synchronous_commit = off` trades a small loss window for speed

???
Using a transaction does not mean no concurrency bugs, because the default levels allow some anomalies. Durability covers process and power failures when storage honours flushes. For disk loss you need replicas and backups.

---

<!-- layout: anim -->
# A rollback leaves no trace

```anim
{
  "type": "table",
  "title": "Seat purchase with a crash",
  "columns": ["Step", "remaining", "tickets", "State"],
  "frames": [
    { "rows": [["start", "1", "1,999", "committed"]], "caption": "One seat is left." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"]], "highlight": [[1, 1]], "caption": "T1 decrements inside its draft." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"], ["crash", "1", "1,999", "T1 aborted"]], "highlightRows": [2], "caption": "A crash before COMMIT discards T1." },
    { "rows": [["start", "1", "1,999", "committed"], ["T1 UPDATE", "0", "1,999", "T1 draft"], ["crash", "1", "1,999", "T1 aborted"], ["T2 commit", "0", "2,000", "committed"]], "highlight": [[3, 1], [3, 2]], "caption": "T2 buys the last seat cleanly." }
  ]
}
```

Count and tickets agree after every commit.

???
One seat is left. T1 decrements the count inside its transaction, then the server crashes before commit. Recovery discards T1 completely. T2 then buys the last seat, and the count and the ticket rows still agree.

---

<!-- layout: section -->
# When commits fail
Know which errors to retry and which to report.

???
A transaction can fail on any statement or on COMMIT itself. The right response depends on the kind of failure.

---

<!-- layout: bullets -->
# Retry collisions, not invalid requests
- **40001** serialization failure: rerun the whole transaction
- **40P01** deadlock detected: rerun the whole transaction
- **23505** unique violation: do not retry, report it
- Cap attempts and add jittered backoff

???
Serialization failures and deadlocks mean you collided with another transaction, so you roll back and run everything again, including the reads. Constraint violations mean the request is invalid now, so retrying fails the same way. Always cap attempts and add a small random delay.

---

<!-- layout: anim -->
# The ambiguous commit

```anim
{
  "type": "sequence",
  "title": "A commit whose reply is lost",
  "participants": ["App", "Database", "Disk"],
  "messages": [
    { "from": "App", "to": "Database", "label": "COMMIT", "caption": "The app asks to commit." },
    { "from": "Database", "to": "Disk", "label": "flush commit record", "caption": "The commit becomes durable." },
    { "from": "Database", "to": "App", "label": "OK (connection drops)", "caption": "The reply is lost." },
    { "from": "App", "to": "Database", "label": "retry? check first", "caption": "A blind retry would pay twice." }
  ]
}
```

The app cannot tell success from failure.

???
The app sends COMMIT and the database flushes the commit record, so the transfer is durable. Then the connection drops before the reply arrives. The app sees an error even though the commit happened, and a blind retry would move the money a second time.

---

<!-- layout: code -->
# Make the transaction idempotent
```sql
BEGIN;
INSERT INTO transfers (request_id, src, dst, amount)
VALUES ('7f3c9a1e-...', 'asha', 'ben', 25);  -- UNIQUE
UPDATE accounts SET balance = balance - 25 WHERE id = 'asha';
UPDATE accounts SET balance = balance + 25 WHERE id = 'ben';
COMMIT;
-- retry hits 23505 on request_id => first attempt committed
```

???
The caller creates one request ID per transfer and reuses it on every retry. The ID is inserted in the same transaction as the money movement, under a unique constraint. A retry that hits the constraint proves the first attempt committed.

---

<!-- layout: statement -->
# Never wait on a network call inside a transaction
Row locks stay held for the slowest call you make.

???
If you call a payment provider while holding a row lock, every other transaction on that row waits as long as the provider does. Commit a pending state, make the call, then commit the result in a second short transaction.

---

<!-- layout: numbers -->
# A hot row has a hard limit
- **300/s** purchases on one counter row
- **5 ms** lock hold per purchase
- **1,500 ms** of lock time needed per second
- **> 1 s** means the queue grows without bound

???
Multiply the arrival rate by the lock hold time. If the product is more than one second per second, transactions queue faster than they finish. Shorten the hold or split the counter.

---

<!-- layout: quiz -->
# A connection drops during COMMIT. What do you know?
- The transaction rolled back
- The transaction committed
- The outcome is unknown until you check (correct)
- The database will retry it for you

???
The commit may have become durable with only the reply lost, or the server may have died first. You cannot know without checking. An idempotency key stored in the same transaction turns the check into a safe retry.

---

<!-- layout: recap -->
# Recap
- Transactions commit all or nothing
- Atomicity is about failure; isolation is about concurrency
- Declare invariants as constraints
- Durability covers crashes, not disk loss
- Retry `40001` and `40P01` by rerunning everything
- Keep transactions short; no remote calls inside

???
That is ACID with its boundaries. Next we look closely at isolation: the anomalies each level allows, and what PostgreSQL actually gives you at each level.
