---
title: "Transactions and isolation"
subtitle: "The bugs each isolation level prevents"
---

<!-- layout: title -->
# Transactions and isolation
The bugs each isolation level prevents, and the ones it does not.

???
This lesson is about what happens when many transactions touch the same data at once. We will name each concurrency anomaly with a short timeline, then see exactly which isolation level or lock prevents it, in the SQL standard and in PostgreSQL.

---

<!-- layout: numbers -->
# A flash sale
- **100 seats** on sale
- **2,000 buyers** in about 4 seconds
- **0 errors** reported, yet seats sold twice

???
Here is the motivating bug. The purchase code reads the remaining count, checks it, and writes back count minus one. Two buyers read one seat left at the same moment and both succeed. The database reports no error, because each statement did what it was told.

---

<!-- layout: compare -->
# What ACID promises
## Atomicity and durability
- All writes happen or none do
- Committed data survives a crash
- About failure, not concurrency
## Consistency and isolation
- Invariants hold between transactions
- Concurrent work does not interfere
- Only as strong as the level chosen

???
ACID is four different guarantees. Atomicity and durability deal with crashes. Consistency is mostly the application's invariants, enforced with help from the database. Isolation handles concurrency, and it is where our flash-sale bug lives.

---

<!-- layout: diagram -->
# The isolation ladder

```mermaid
flowchart LR
    RU["Read uncommitted"] --> RC["Read committed"]
    RC --> RR["Repeatable read"]
    RR --> SER["Serializable"]
```

Each step removes anomalies and costs blocking, aborts, or both.

???
Serializable means the result matches some one-at-a-time order of the transactions. Every weaker level allows some interleavings no serial order could produce. Moving up the ladder removes anomalies, but you pay in waiting or in retried transactions.

---

<!-- layout: diagram -->
# Dirty read

```mermaid
sequenceDiagram
    participant A as Txn A
    participant B as Txn B
    A->>A: write balance 50, not committed
    B->>A: read balance, gets 50
    A->>A: ROLLBACK
```

B acted on a value that never existed. Read committed prevents it.

???
Transaction A writes but has not committed. B reads that uncommitted value, and then A rolls back. B used a value that was never real. Every level from read committed up prevents this, and PostgreSQL never allows it, even at read uncommitted.

---

<!-- layout: diagram -->
# Lost update

```mermaid
sequenceDiagram
    participant A as Txn A
    participant DB as Database
    participant B as Txn B
    A->>DB: read remaining, gets 1
    B->>DB: read remaining, gets 1
    A->>DB: write 0, commit
    B->>DB: write 0, commit
```

Two seats sold, count dropped by one.

???
This is the flash-sale bug. Both transactions read one seat left, both write zero, and one decrement is lost. Read committed allows this when the read and the write are separate statements in application code.

---

<!-- layout: diagram -->
# Write skew

```mermaid
sequenceDiagram
    participant A as Alice
    participant DB as Database
    participant B as Bob
    A->>DB: count on-call, gets 2
    B->>DB: count on-call, gets 2
    A->>DB: set Alice off call
    B->>DB: set Bob off call
```

Different rows written, invariant broken: zero on call.

???
Both doctors check that someone else is on call, then each takes themselves off. They wrote different rows, so no write conflict exists to detect. Snapshot isolation allows this. Only serializable, or locking the rows that were read, prevents it.

---

<!-- layout: bullets -->
# Non-repeatable reads and phantoms
- **Non-repeatable read:** same row read twice, different values
- **Read skew:** two related rows read at different moments
- **Phantom:** a query's matching set changes after an insert
- Deciding on absence is the dangerous phantom case

???
A non-repeatable read happens when another transaction commits between two reads. Read skew is its cousin across related rows, like seeing an account before a transfer and another after. A phantom is a new row that matches your condition. The worst case is checking that no booking exists and then inserting one.

---

<!-- layout: compare -->
# SQL standard versus PostgreSQL
## SQL standard
- Read committed: no dirty reads
- Repeatable read: no non-repeatable reads
- Repeatable read may show phantoms
- Silent on lost update and write skew
## PostgreSQL
- Read uncommitted behaves as read committed
- Repeatable read is snapshot isolation, no phantoms
- Repeatable read aborts lost updates with `40001`
- Serializable (SSI) also stops write skew

???
The standard defines levels by three phenomena only. PostgreSQL is stronger in places: its repeatable read hides phantoms and turns lost updates into serialization errors. Write skew is still possible there. Only serializable, implemented as serializable snapshot isolation, prevents it.

---

<!-- layout: statement -->
# Never trust the name of an isolation level
Check your engine's documentation, or test it.

???
The same level name means different guarantees in different databases. For example, InnoDB's repeatable read can still lose an update when you read and then write in application code. Some products have shipped a level called serializable that is really snapshot isolation.

---

<!-- layout: code -->
# Fix 1: atomic conditional update

```sql
UPDATE events
SET remaining = remaining - 1
WHERE id = 7 AND remaining > 0
RETURNING remaining;
-- no row returned: sold out
```

???
This single statement is safe at read committed in PostgreSQL. The update locks the row, waits for any earlier writer, then re-checks the condition on the newest version. No retries, no oversell.

---

<!-- layout: anim -->
# Why the atomic update cannot oversell

```anim
{
  "type": "sequence",
  "title": "Two buyers, one seat, atomic update",
  "participants": ["Txn A", "Database", "Txn B"],
  "messages": [
    { "from": "Txn A", "to": "Database", "label": "UPDATE ... remaining > 0", "caption": "A locks the row and sets remaining to 0." },
    { "from": "Txn B", "to": "Database", "label": "UPDATE ... remaining > 0", "caption": "B waits for A's row lock." },
    { "from": "Txn A", "to": "Database", "label": "COMMIT", "caption": "A commits and releases the lock." },
    { "from": "Database", "to": "Txn B", "label": "re-check: 0 rows", "caption": "B re-checks the newest version and matches nothing: sold out." }
  ]
}
```

???
Here is the fix running. A's update takes the row lock and decrements the last seat. B's update on the same row has to wait. When A commits, PostgreSQL re-checks B's WHERE clause against the newest version, where remaining is zero, so B updates no rows and reports sold out.

---

<!-- layout: bullets -->
# Other tools
- `SELECT ... FOR UPDATE` locks rows you read
- Version column: optimistic check, retry on zero rows
- Unique and exclusion constraints stop double booking
- `CHECK (remaining >= 0)` as a safety net

???
Pessimistic locks are exact but serialise everyone on that row and can deadlock. Optimistic version checks suit rare conflicts. Constraints are often the cleanest fix because the database enforces them at every isolation level.

---

<!-- layout: numbers -->
# The hot-row ceiling
- **2 ms** lock hold per purchase
- **500/s** maximum on one row
- **300 ms** payment call inside: about **3/s**

???
Every purchase holds the same row lock until commit. If that takes two milliseconds, one row tops out at five hundred purchases per second. Put a slow external call inside the transaction and the ceiling collapses. Keep transactions short, or split the hot row into buckets.

---

<!-- layout: anim -->
# Lock-hold time sets the ceiling

```anim
{
  "type": "bars",
  "title": "Hot-row ceiling versus demand",
  "unit": "purchases/s",
  "frames": [
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }], "caption": "At 2 ms per purchase the row tops out at exactly the demand." },
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }, { "label": "300 ms hold", "value": 3 }], "highlight": ["300 ms hold"], "caption": "A payment call in the transaction cuts it to about 3." },
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }, { "label": "300 ms hold", "value": 3 }, { "label": "10 buckets", "value": 5000 }], "highlight": ["10 buckets"], "caption": "Ten bucket rows raise it to about 5,000." }
  ]
}
```

Ceiling per row = 1 / lock-hold time.

???
Demand is five hundred purchases per second. With a two millisecond lock hold, one row can serve exactly five hundred, so the queue sits at its limit. Put a three hundred millisecond payment call inside the transaction and the ceiling falls to about three. Split the seats into ten bucket rows and the ceiling rises roughly tenfold.

---

<!-- layout: bullets -->
# Choosing a strategy
- Counters and stock: atomic update at read committed
- Rare edit conflicts: optimistic version column
- Complex invariants, low contention: serializable plus retries
- Double booking: unique or exclusion constraint
- Always retry `40001` and deadlocks

???
Match the tool to the race. Use the cheapest tool that is provably correct. Whatever you choose, if the database can return a serialization failure or a deadlock error, the application needs a bounded retry loop.

---

<!-- layout: quiz -->
# PostgreSQL repeatable read still allows which anomaly?
- Dirty read
- Lost update
- Write skew (correct)
- Phantom read

???
Repeatable read in PostgreSQL is snapshot isolation. It blocks dirty reads, non-repeatable reads and phantoms, and turns lost updates into errors. Write skew remains, because the two transactions write different rows.

---

<!-- layout: recap -->
# Recap
- Most data races are isolation bugs, not atomicity bugs
- Learn anomalies as timelines: dirty, lost update, skew, phantom
- PostgreSQL levels differ from the standard's minimums
- Atomic updates and constraints fix many races cheaply
- Hot rows cap at one over the lock-hold time
- Serialization errors need a retry loop

???
Those are the essentials. Next lesson goes one level down, into the storage engine: how B-trees, LSM-trees and the write-ahead log turn these transactions into bytes on disk.
