---
title: "Locking and deadlocks"
subtitle: "Module 4: Transactions and concurrency"
---

<!-- layout: title -->
# Locking and deadlocks
Take the right locks, claim queue work in parallel, and break cycles.

???
Last lesson showed that the default isolation level allows lost updates and write skew. One fix is to lock the right rows. Today we cover how locks work, optimistic concurrency, job queues, and deadlocks.

---

<!-- layout: numbers -->
# Two everyday lock problems
- **2 transfers** in opposite directions deadlock
- **1 s** default wait before PostgreSQL checks for deadlock
- **20 workers** queue behind one job row
- **~1 worker** of real queue throughput

???
Opposite transfers each lock their source first and then wait on each other forever, until the database breaks the cycle. Meanwhile a job queue polled with plain FOR UPDATE makes twenty workers line up on the same oldest row, so the queue runs at about the speed of one worker.

---

<!-- layout: diagram -->
# A lock is a reservation with a queue
```mermaid
flowchart LR
    T1["T1 holds"] --> R1[("Row 1")]
    T2["T2 waits"] -.-> R1
    T3["T3 waits"] -.-> R1
    R1 --> E{"T1 ends"}
    E --> N["Next waiter runs"]
```
Row locks last until the transaction ends.

???
The database keeps a table of who holds which lock and who waits. A conflicting request joins a queue. In PostgreSQL row locks are released at commit or rollback, not at the end of the statement, which is why long transactions block others.

---

<!-- layout: code -->
# Lock before you read-modify-write
```sql
BEGIN;
SELECT balance FROM accounts
WHERE id = 1
FOR UPDATE;              -- others wait here
-- check and compute in the app
UPDATE accounts SET balance = 90 WHERE id = 1;
COMMIT;
```

???
FOR UPDATE locks the row as you read it. A second transaction doing the same thing waits until the first commits, then reads the new balance. This makes the two-step pattern safe at read committed.

---

<!-- layout: bullets -->
# Four row lock strengths
- `FOR UPDATE`: deletes and key changes; conflicts with all
- `FOR NO KEY UPDATE`: ordinary updates
- `FOR SHARE`: blocks updates, allows other sharers
- `FOR KEY SHARE`: foreign key checks; blocks only `FOR UPDATE`

???
Weaker modes let more work run in parallel. An ordinary update takes no key update, so inserting a child row, which takes key share on the parent, does not wait behind it. Ask for the weakest mode that protects what you need.

---

<!-- layout: bullets -->
# Do not wait forever
- `FOR UPDATE NOWAIT`: fail at once with `55P03`
- `SET LOCAL lock_timeout = '200ms'`: cap any wait
- Use for user requests that should fail fast
- Always use for migrations taking strong table locks

???
Sometimes a fast error beats a hang. NOWAIT fails immediately if the row is locked. lock_timeout caps any wait and is essential for schema changes, as the next slide shows.

---

<!-- layout: diagram -->
# A waiting ALTER blocks all reads
```mermaid
sequenceDiagram
    participant R as Long report
    participant M as ALTER TABLE
    participant Q as New SELECTs
    R->>R: holds ACCESS SHARE
    M->>M: wants ACCESS EXCLUSIVE, waits
    Q->>Q: queue behind ALTER
```
Set a short `lock_timeout` on migrations and retry.

???
Lock requests wait in order. A migration waiting for access exclusive sits in front of every new select, even though those selects do not conflict with the long report. The table looks down until the report ends, so give migrations a short lock timeout.

---

<!-- layout: section -->
# Queues and optimistic control
Two patterns that avoid waiting.

???
Next, two patterns that reduce waiting: skip locked for job queues, and version columns for optimistic concurrency. Both keep locks short or avoid them entirely.

---

<!-- layout: anim -->
# SKIP LOCKED claims different rows

```anim
{
  "type": "table",
  "title": "Three workers claim jobs",
  "columns": ["job", "status", "locked by"],
  "frames": [
    { "rows": [["101", "queued", "-"], ["102", "queued", "-"], ["103", "queued", "-"]], "caption": "Three jobs wait, none locked." },
    { "rows": [["101", "running", "W1"], ["102", "queued", "-"], ["103", "queued", "-"]], "highlightRows": [0], "caption": "W1 locks the oldest job." },
    { "rows": [["101", "running", "W1"], ["102", "running", "W2"], ["103", "queued", "-"]], "highlightRows": [1], "caption": "W2 skips 101 and takes 102." },
    { "rows": [["101", "running", "W1"], ["102", "running", "W2"], ["103", "running", "W3"]], "highlightRows": [2], "caption": "W3 takes 103; nobody waited." }
  ]
}
```

Claim in a short transaction, then do the work.

???
Worker one locks the oldest job. Worker two's query skips the locked row and takes the next one, and worker three does the same. No worker waits. Commit the claim quickly and do the slow work outside the transaction.

---

<!-- layout: code -->
# Optimistic concurrency with a version
```sql
-- read without a lock: version = 7
SELECT body, version FROM documents WHERE id = 55;

-- write only if unchanged
UPDATE documents
SET    body = 'new text', version = version + 1
WHERE  id = 55 AND version = 7;
-- 1 row: you won.  0 rows: someone saved first.
```

???
You cannot hold a row lock while a user thinks for twenty minutes. Instead, read the version, and make the write conditional on it. Zero rows updated means a conflict, so reload and merge or tell the user.

---

<!-- layout: compare -->
# Pessimistic versus optimistic
## Pessimistic
- Lock first, others wait
- Cost is waiting and deadlock risk
- Best for frequent conflicts, short transactions
## Optimistic
- Check a version at write time
- Cost is retries on conflict
- Best for rare conflicts, long think time

???
Choose by conflict rate and how long the work takes. If conflicts are common, optimistic retries waste work. If think time is long, pessimistic locks block everyone.

---

<!-- layout: section -->
# Deadlocks
Cycles of waiting.

???
Now the problem from the opening: two transactions waiting on each other forever. We will see how the database finds them and how you stop them forming.

---

<!-- layout: anim -->
# A wait-for graph with a cycle

```anim
{
  "type": "graph",
  "title": "Opposite transfers deadlock",
  "nodes": [
    { "id": "t1", "label": "T1", "col": 0, "row": 1 },
    { "id": "r1", "label": "Row 1", "col": 2, "row": 0 },
    { "id": "r2", "label": "Row 2", "col": 2, "row": 2 },
    { "id": "t2", "label": "T2", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "t1", "to": "r1", "label": "holds" },
    { "from": "t2", "to": "r2", "label": "holds" },
    { "from": "t1", "to": "r2", "label": "waits" },
    { "from": "t2", "to": "r1", "label": "waits" }
  ],
  "frames": [
    { "active": ["t1", "r1", "t2", "r2"], "edges": [["t1", "r1"], ["t2", "r2"]], "caption": "Each transfer locks its source row." },
    { "active": ["t1", "r2"], "edges": [["t1", "r1"], ["t2", "r2"], ["t1", "r2"]], "status": { "t1": "waiting" }, "caption": "T1 waits for row 2, held by T2." },
    { "active": ["t2", "r1"], "edges": [["t1", "r1"], ["t2", "r2"], ["t1", "r2"], ["t2", "r1"]], "status": { "t1": "waiting", "t2": "waiting" }, "caption": "T2 waits for row 1: a cycle." },
    { "active": ["t1", "r2"], "edges": [["t1", "r1"], ["t1", "r2"]], "status": { "t1": "granted", "t2": "aborted" }, "muted": ["t2"], "caption": "The detector aborts T2 and T1 proceeds." }
  ]
}
```

Each transaction alone is fine; the order clash is the bug.

???
T1 locks row one and T2 locks row two. T1 then waits for row two and T2 waits for row one, which closes the cycle. After the deadlock timeout, PostgreSQL finds the cycle and aborts one transaction with error 40P01. The other gets its lock and finishes.

---

<!-- layout: bullets -->
# Detection
- PostgreSQL checks after **`deadlock_timeout`** (default 1 s)
- Victim gets `40P01` **deadlock detected**; which one is unpredictable
- InnoDB checks on each wait by default; aborts the smaller
- Retry the victim's whole transaction

???
Checking for cycles on every lock request would be expensive, so PostgreSQL waits a second first. The victim must be retried from the start. InnoDB detects immediately by default and rolls back the transaction that changed fewer rows.

---

<!-- layout: code -->
# Prevent cycles with lock ordering
```sql
BEGIN;
SELECT id FROM accounts
WHERE  id IN (1, 2)
ORDER  BY id
FOR UPDATE;           -- everyone locks the lower id first
UPDATE accounts SET balance = balance - 10 WHERE id = 1;
UPDATE accounts SET balance = balance + 10 WHERE id = 2;
COMMIT;
```

???
If every transaction takes locks in the same global order, no cycle can form. Both transfers ask for row one first, so one simply waits for the other. Keep the retry on 40P01 anyway, for code paths that break the rule.

---

<!-- layout: quiz -->
# 20 workers poll a job table with plain FOR UPDATE. What is the fix?
- Raise `deadlock_timeout`
- Add `SKIP LOCKED` and claim in a short transaction (correct)
- Switch to SERIALIZABLE
- Add `NOWAIT` and sleep on errors

???
All twenty workers target the same oldest row. Skip locked lets each one take the next unlocked row without waiting. NOWAIT would just turn the waits into errors and retries.

---

<!-- layout: recap -->
# Recap
- Row locks last until the transaction ends
- `FOR UPDATE` for short read-modify-write
- `SKIP LOCKED` for queues; `lock_timeout` for migrations
- Version columns for long think time
- Deadlocks are wait-for cycles; victims get `40P01`
- Lock in a consistent order, and still retry

???
That is the locking toolkit. Next lesson we look under the hood at multi-version concurrency control, which is why plain reads in PostgreSQL never wait for these locks.
