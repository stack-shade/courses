---
title: "Transactions and isolation"
slug: "07-transactions-and-isolation"
number: 7
module: "data"
summary: "ACID, isolation levels, anomalies, MVCC and locking, with the bugs each level prevents."
objectives:
  - "Explain what each ACID property guarantees"
  - "Recognise dirty reads, lost updates, write skew and phantoms"
  - "Pick an isolation level or locking strategy for a workload"
prerequisites: ["06-data-modeling-and-database-choice"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Transaction isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "PostgreSQL documentation: Explicit locking"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "A Critique of ANSI SQL Isolation Levels (Berenson et al., 1995)"
    url: "https://www.microsoft.com/en-us/research/publication/a-critique-of-ansi-sql-isolation-levels/"
  - title: "Serializable Snapshot Isolation in PostgreSQL (Ports and Grittner, VLDB 2012)"
    url: "https://vldb.org/pvldb/vol5/p1850_danrkports_vldb2012.pdf"
  - title: "Hermitage: testing transaction isolation levels"
    url: "https://github.com/ept/hermitage"
---

## Why this matters

A ticketing service runs a flash sale: 100 seats, 2,000 people pressing "Buy" within the same few seconds. The purchase code looks reasonable:

```python
# pseudocode: read-modify-write in application code
row = db.query("SELECT remaining FROM events WHERE id = %s", event_id)
if row.remaining > 0:
    db.execute("UPDATE events SET remaining = %s WHERE id = %s",
               row.remaining - 1, event_id)
    db.execute("INSERT INTO tickets (event_id, buyer_id) VALUES (%s, %s)",
               event_id, buyer_id)
```

With one user at a time, it is perfect. In production, two requests read `remaining = 1` at the same moment, both pass the check, both write `remaining = 0`, and both insert a ticket. Seat 100 is sold twice, and the database reports no error, because each statement did exactly what it was told.

Bugs like this never show up in unit tests and are easy to blame on "a glitch". The tools that prevent them are transactions, isolation levels and locks. To use them you must know which anomaly you face and exactly which tool prevents it, because isolation level names promise less than they sound like.

## Mental model

Imagine every transaction as a person editing a shared spreadsheet. **Isolation** is the question: how much can each person see of the others' unsaved and freshly saved work, and what happens when two people edit related cells at the same time?

The strongest answer, **serializable**, means the final result is the same as if the people had taken turns, one complete transaction at a time, in some order. Every weaker level allows some interleavings that no turn-taking order could produce. Those interleavings are the anomalies.

```mermaid
flowchart LR
    RU["Read uncommitted"] --> RC["Read committed"]
    RC --> RR["Repeatable read or snapshot"]
    RR --> SER["Serializable"]
    RC -.->|"blocks"| A1["Dirty reads"]
    RR -.->|"also blocks"| A2["Non-repeatable reads"]
    SER -.->|"also blocks"| A3["Write skew and phantoms"]
```

Read the diagram as a ladder: each step up removes more anomalies and costs more in blocking, aborts or both. The rest of the lesson makes each anomaly concrete, then pins down what each rung prevents in the SQL standard and in PostgreSQL, which differ.

## What ACID actually promises

ACID is four separate guarantees, and they are often confused.

- **Atomicity**: all of a transaction's writes happen or none do, even if the process crashes midway. It is about failure, not concurrency.
- **Consistency**: invariants hold before and after each transaction. The database enforces declared constraints (`NOT NULL`, `UNIQUE`, foreign keys, `CHECK`); other invariants ("seats sold never exceed capacity") are the application's job, helped by the other three. This "C" is unrelated to the "C" in CAP (lesson 18).
- **Isolation**: concurrent transactions interfere only as much as the isolation level allows. The anomalies live here.
- **Durability**: once committed, data survives a crash, because the commit record reached a write-ahead log on stable storage (lesson 08).

The flash-sale bug is not an atomicity failure; each transaction completed fully. It is an isolation failure.

## The anomalies, one timeline each

Each timeline shows two transactions, A and B, against a single row or table. Time runs downward.

### Dirty write

Transaction B overwrites a value that A wrote but has not committed. If A then rolls back, it is unclear what the value should be. Every mainstream database prevents dirty writes at every isolation level by holding a row lock from the write until commit. PostgreSQL does this at all levels.

### Dirty read

B reads a value A wrote but has not committed.

```mermaid
sequenceDiagram
    participant A as Txn A
    participant DB as Database
    participant B as Txn B
    A->>DB: UPDATE balance to 50 (uncommitted)
    B->>DB: SELECT balance
    DB-->>B: 50
    A->>DB: ROLLBACK
    Note over B: B used a value that never existed
```

Read committed and above prevent this.

### Non-repeatable read (read skew)

B reads the same data twice in one transaction and gets different answers because A committed in between.

| Step | Txn A | Txn B |
|---|---|---|
| 1 | | `SELECT balance FROM accounts WHERE id = 1` returns 100 |
| 2 | `UPDATE accounts SET balance = 0 WHERE id = 1; COMMIT` | |
| 3 | | `SELECT balance FROM accounts WHERE id = 1` returns 0 |

A related form, **read skew**, is reading two related rows at different moments, such as one account before a transfer and the other after, so the total looks wrong. Long reports and backups are most exposed. Repeatable read prevents both by giving B one snapshot.

### Lost update

Two transactions read the same value, compute a new value from it, and write it back. One write silently overwrites the other. This is the flash-sale bug.

```mermaid
sequenceDiagram
    participant A as Txn A
    participant DB as Database
    participant B as Txn B
    A->>DB: SELECT remaining
    DB-->>A: 1
    B->>DB: SELECT remaining
    DB-->>B: 1
    A->>DB: UPDATE remaining to 0, COMMIT
    B->>DB: UPDATE remaining to 0, COMMIT
    Note over DB: Two seats sold, count dropped by one
```

```anim
{
  "type": "table",
  "title": "Lost update on the last seat at read committed",
  "columns": ["Step", "Txn A", "Txn B", "remaining", "tickets"],
  "frames": [
    { "rows": [["0", "-", "-", "1", "0"]], "caption": "One seat is left and no ticket has been sold for it." },
    { "rows": [["0", "-", "-", "1", "0"], ["1", "reads 1", "-", "1", "0"]], "highlight": [[1, 1]], "caption": "A reads remaining = 1 and passes the check." },
    { "rows": [["0", "-", "-", "1", "0"], ["1", "reads 1", "-", "1", "0"], ["2", "-", "reads 1", "1", "0"]], "highlight": [[2, 2]], "caption": "B also reads 1, because A has not written yet." },
    { "rows": [["0", "-", "-", "1", "0"], ["1", "reads 1", "-", "1", "0"], ["2", "-", "reads 1", "1", "0"], ["3", "writes 0, commits", "-", "0", "1"]], "highlight": [[3, 3]], "caption": "A writes 1 - 1 = 0 and inserts a ticket." },
    { "rows": [["0", "-", "-", "1", "0"], ["1", "reads 1", "-", "1", "0"], ["2", "-", "reads 1", "1", "0"], ["3", "writes 0, commits", "-", "0", "1"], ["4", "-", "writes 0, commits", "0", "2"]], "highlightRows": [4], "caption": "B also writes 0: two tickets sold, count dropped by one." }
  ]
}
```

Notice the last two rows: the counter says 0 both times, while the tickets column says 2, and no statement failed.

Notice that no read was dirty and no read was repeated. Read committed allows this interleaving. The fix is either an atomic update, a lock on the read, or an isolation level that detects the conflict.

### Write skew

Two transactions read the same set of rows, each checks an invariant, and each writes to a **different** row. Neither overwrote the other, yet together they break the invariant.

The classic example: a hospital rule says at least one doctor must be on call. Two doctors, both on call, each ask to go off call at the same moment.

```mermaid
sequenceDiagram
    participant A as Txn A (Alice)
    participant DB as Database
    participant B as Txn B (Bob)
    A->>DB: COUNT on-call doctors
    DB-->>A: 2
    B->>DB: COUNT on-call doctors
    DB-->>B: 2
    A->>DB: UPDATE Alice off call, COMMIT
    B->>DB: UPDATE Bob off call, COMMIT
    Note over DB: Zero doctors on call
```

Write skew catches teams who believe snapshot isolation is "basically serializable". Each transaction saw a consistent snapshot, and the writes touched different rows, so there was no write-write conflict to detect. Only serializable isolation, or locking the rows that were read, prevents it.

### Phantom

A transaction runs a query with a condition, and another transaction inserts or deletes a row that matches the condition. Re-running the query returns a different set of rows.

| Step | Txn A | Txn B |
|---|---|---|
| 1 | | `SELECT count(*) FROM bookings WHERE room = 7 AND day = '2026-12-01'` returns 0 |
| 2 | `INSERT INTO bookings (room, day) VALUES (7, '2026-12-01'); COMMIT` | |
| 3 | | `INSERT INTO bookings (room, day) VALUES (7, '2026-12-01'); COMMIT` |

B decided based on the absence of rows, and the room is double-booked. The conflicting row did not exist when checked, so `SELECT ... FOR UPDATE` has nothing to lock. Cures: serializable isolation, a unique or exclusion constraint, or locking something that does exist (a row per room per day).

## Isolation levels: the standard versus PostgreSQL

The SQL standard defines four levels by which of three phenomena they allow: dirty read, non-repeatable read and phantom. Berenson and colleagues showed in 1995 that this definition is ambiguous and leaves out anomalies such as lost update and write skew, and that snapshot isolation does not fit neatly anywhere on the ladder. Real databases implement levels with different mechanisms, so the same name can mean different guarantees.

### What the SQL standard requires

| Level | Dirty read | Non-repeatable read | Phantom |
|---|---|---|---|
| Read uncommitted | Possible | Possible | Possible |
| Read committed | Prevented | Possible | Possible |
| Repeatable read | Prevented | Prevented | Possible |
| Serializable | Prevented | Prevented | Prevented |

The standard also states that serializable must produce results equivalent to some serial execution, which is stronger than just ruling out the three phenomena.

### What PostgreSQL actually does

PostgreSQL implements three distinct behaviours behind the four names, using multi-version concurrency control (MVCC). The table below follows the PostgreSQL documentation (checked November 2026; the serializable behaviour dates from PostgreSQL 9.1, which introduced SSI), extended with the two anomalies the standard does not list.

| Level in PostgreSQL | Dirty read | Non-repeatable read | Phantom | Lost update | Write skew |
|---|---|---|---|---|---|
| Read uncommitted | Prevented (behaves as read committed) | Possible | Possible | Possible | Possible |
| Read committed (default) | Prevented | Possible | Possible | Possible for read-then-write in app code; prevented for single atomic `UPDATE` | Possible |
| Repeatable read | Prevented | Prevented | Prevented | Prevented: the second writer gets a serialization error | Possible |
| Serializable | Prevented | Prevented | Prevented | Prevented | Prevented: one transaction gets a serialization error |

The details that matter in practice:

- **Read committed takes a new snapshot for every statement.** Two `SELECT`s in one transaction can see different committed data. An `UPDATE` whose target row is being changed by another transaction waits for it to finish, then re-checks its `WHERE` clause against the newest row version. That is why `UPDATE ... SET remaining = remaining - 1 WHERE id = 7 AND remaining > 0` is safe at read committed and the read-then-write is not.
- **Repeatable read is snapshot isolation.** The transaction sees one snapshot taken at its first statement, so rows committed later stay invisible and phantoms do not appear in reads, stronger than the standard requires. Updating a row changed by another transaction after the snapshot fails with `could not serialize access due to concurrent update` (SQLSTATE `40001`), turning a lost update into a retryable error.
- **Serializable is serializable snapshot isolation (SSI).** It runs like repeatable read and also tracks read-write dependencies between concurrent transactions; when a pattern could produce a non-serializable result, it aborts one with `40001`. Reads take no blocking locks. Some aborts are false positives, so retries are mandatory.

Other engines differ. MySQL's InnoDB defaults to repeatable read, but its plain `SELECT` reads a snapshot while `UPDATE` acts on the latest committed row, so a read-then-write can still lose an update. Some databases have offered a "serializable" level that is really snapshot isolation; the Hermitage test suite documents such differences. Check your engine's documentation, or test it.

## Mechanisms: MVCC, locks and optimistic checks

### MVCC

Under MVCC, an update does not overwrite a row in place. It writes a new version and marks the old one as superseded. Each transaction reads the versions visible in its snapshot. The headline benefit is that **readers do not block writers and writers do not block readers**.

```mermaid
flowchart LR
    V1["Row v1: remaining 2"] --> V2["Row v2: remaining 1"]
    V2 --> V3["Row v3: remaining 0"]
    S1["Old snapshot"] -.->|"sees"| V1
    S2["Newer snapshot"] -.->|"sees"| V2
    S3["Latest snapshot"] -.->|"sees"| V3
    GC["Vacuum or purge"] -.->|"removes once no snapshot needs it"| V1
```

The cost is housekeeping: old versions are removed once no transaction can see them (`VACUUM` in PostgreSQL). A transaction left open for hours, for example a session that ran an `UPDATE` and then sat idle without committing, or a long repeatable read report, holds back the cleanup horizon, and tables and indexes bloat. Monitor the age of the oldest open transaction.

### Pessimistic locking

Take the lock before you read, so nobody else can change the row until you commit.

```sql
BEGIN;
SELECT remaining FROM events WHERE id = 7 FOR UPDATE;  -- row lock held until COMMIT
-- application checks remaining > 0
UPDATE events SET remaining = remaining - 1 WHERE id = 7;
INSERT INTO tickets (event_id, buyer_id) VALUES (7, 42);
COMMIT;
```

`FOR UPDATE` fixes lost updates and write skew on existing rows at any isolation level. It serialises everyone touching that row, and locking rows in different orders in different code paths causes deadlocks, so lock in a consistent order (for example by primary key).

### Optimistic concurrency

Do not lock; detect the conflict at write time and retry.

```sql
-- version column incremented on every write
UPDATE tasks
SET status = 'done', version = version + 1
WHERE id = 912 AND version = 17;
-- 0 rows updated means someone else changed it: re-read and retry
```

This suits rare conflicts, such as two people occasionally editing one task, and fails badly on a hot row where most attempts retry.

### Constraints as concurrency control

Often the cleanest fix is a constraint. A unique index on `(room, day)` makes the double booking impossible at any isolation level. PostgreSQL exclusion constraints extend this to overlapping time ranges. `CHECK (remaining >= 0)` turns an oversell into a failed statement.

## Worked example

**Scenario.** The flash sale: 100 seats, 2,000 buy attempts arriving over about 4 seconds, so about 500 attempts per second, all for the same row. The database is PostgreSQL at the default read committed level. Numbers are illustrative.

**Option 1: read-then-write in the application (the original code).** Lost updates are possible, so this oversells. Rejected.

**Option 2: one atomic conditional update.**

```sql
BEGIN;
UPDATE events SET remaining = remaining - 1
WHERE id = 7 AND remaining > 0
RETURNING remaining;
-- if a row came back, insert the ticket; otherwise the event is sold out
INSERT INTO tickets (event_id, buyer_id) VALUES (7, 42);
COMMIT;
```

Each `UPDATE` takes the row lock, waits for any earlier holder to commit, re-checks `remaining > 0` on the newest version, and either decrements or matches zero rows. No oversell is possible at read committed.

```anim
{
  "type": "sequence",
  "title": "Two buyers race with an atomic conditional update",
  "participants": ["Txn A", "Database", "Txn B"],
  "messages": [
    { "from": "Txn A", "to": "Database", "label": "UPDATE ... WHERE remaining > 0", "caption": "A takes the row lock and decrements remaining from 1 to 0." },
    { "from": "Database", "to": "Txn A", "label": "1 row, remaining 0", "caption": "A got the last seat and inserts its ticket." },
    { "from": "Txn B", "to": "Database", "label": "UPDATE ... WHERE remaining > 0", "caption": "B targets the same row." },
    { "from": "Database", "to": "Database", "label": "B waits for A's row lock", "caption": "B blocks until A commits or rolls back." },
    { "from": "Txn A", "to": "Database", "label": "COMMIT", "caption": "A commits and releases the lock." },
    { "from": "Database", "to": "Txn B", "label": "re-check: 0 rows updated", "caption": "B re-checks its WHERE on the newest version, where remaining is 0." },
    { "from": "Txn B", "to": "Database", "label": "ROLLBACK: sold out", "caption": "B inserts no ticket, so the sale cannot oversell." }
  ]
}
```

Notice that B does not fail: it waits, re-reads the committed row and matches nothing.

Throughput check: every purchase holds the row lock from `UPDATE` to `COMMIT`. If that takes 2 ms, the row supports at most 1 / 0.002 s = 500 purchases per second, exactly the demand, so the lock queue sits at its limit and p99 climbs. Two improvements:

- Shorten the lock hold: keep only these two statements in the transaction. A 300 ms payment call inside it would drop the ceiling to about 3 purchases per second.
- Remove the single hot row: split the 100 seats into 10 bucket rows of 10, and have each buyer pick a random non-empty bucket. Ten locks raise the ceiling roughly tenfold, and counts stay exact.

```anim
{
  "type": "bars",
  "title": "Purchase ceiling of the hot row versus demand",
  "unit": "purchases/s",
  "frames": [
    { "bars": [{ "label": "Demand", "value": 500 }], "caption": "2,000 attempts over about 4 seconds is 500 per second." },
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }], "highlight": ["2 ms hold"], "caption": "A 2 ms lock hold caps one row at 500 per second: no headroom." },
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }, { "label": "300 ms hold", "value": 3 }], "highlight": ["300 ms hold"], "caption": "A payment call inside the transaction drops the ceiling to about 3." },
    { "bars": [{ "label": "Demand", "value": 500 }, { "label": "2 ms hold", "value": 500 }, { "label": "300 ms hold", "value": 3 }, { "label": "10 buckets", "value": 5000 }], "highlight": ["10 buckets"], "caption": "Ten bucket rows at 2 ms each raise the ceiling to about 5,000." }
  ]
}
```

Notice that the ceiling is one over the lock-hold time per row, so shortening the hold or adding rows are the only levers.

**Option 3: serializable isolation with the original code.** Correct, but at 500 conflicting attempts per second most transactions abort with `40001` and retry, so the database does several times the useful work. Serializable suits complex invariants with low contention, not one red-hot counter.

**Option 4: the on-call rule (write skew).** The transactions update different rows, so the atomic-update trick does not apply. Run them at serializable with retries (contention is a few requests per day), or lock the rows read with `SELECT ... FROM doctors WHERE on_call FOR UPDATE`, so the second transaction waits and then re-reads the first one's change.

**Decision.** Atomic conditional update with seat buckets for the sale, a `CHECK (remaining >= 0)` constraint as a safety net, and serializable with a retry loop for low-contention invariants like on-call scheduling.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Read committed plus atomic updates | High concurrency, simple, the default in many engines | You must write each invariant as a single atomic statement or add locks yourself | Most OLTP work, counters, conditional updates |
| Repeatable read (snapshot) | Stable view for multi-statement reads, lost updates become errors in PostgreSQL | Write skew still possible, retries needed, long snapshots hold back cleanup | Reports and multi-read transactions needing one consistent view |
| Serializable (SSI in PostgreSQL) | No anomalies, invariants hold without hand-written locks | Serialization failures under contention, every transaction needs a retry loop | Complex invariants across rows with low to moderate contention |
| `SELECT ... FOR UPDATE` | Exact control, no false-positive aborts | Blocking, deadlock risk, serialises hot rows | A small known set of rows guards an invariant |
| Optimistic version column | No locks held, works across requests and user think time | Wasted work and retries under contention | Conflicts are rare, such as collaborative edits |
| Constraints (unique, check, exclusion) | Enforced by the database at every level | Only expresses some invariants | The invariant can be written as a constraint |

Failure modes:

- **Missing retry loop:** `40001` treated as fatal, so users see errors instead of a transparent retry.
- **Long transactions:** waiting on a user or remote API holds locks and old snapshots.
- **Hot-row lock convoys:** latency climbs sharply as demand nears 1 / lock-hold time.
- **Deadlocks:** two code paths lock rows in opposite orders; one is aborted.
- **Non-portable names:** code correct on one engine's repeatable read may lose updates on another's.

## Common mistakes

- **Read-modify-write in application code at read committed:** lost updates under concurrency. Use an atomic `UPDATE ... SET x = x - 1 WHERE ...`, `FOR UPDATE`, or a version check.
- **Believing snapshot isolation is serializable:** write skew slips through when transactions write different rows. Use serializable, lock the rows read, or encode the rule as a constraint.
- **Checking for absence, then inserting:** phantoms cause duplicates that `FOR UPDATE` cannot prevent. Add a unique or exclusion constraint.
- **Calling external services inside a transaction:** a 300 ms call holds locks and snapshots for 300 ms. Do the call before or after, and use an outbox for side effects (lesson 20).
- **No retry on serialization failure or deadlock:** correct isolation turns into user-visible errors. Wrap transactions in a bounded retry with backoff, and make the transaction body safe to re-run.

## In an interview

Transactions appear whenever money, inventory, bookings or counters do. A strong answer names the anomaly ("two buyers both see one seat left: a lost update"), gives the cheapest correct fix ("a conditional atomic update at read committed"), and discusses contention ("one hot row caps throughput at one over the lock-hold time, so keep the transaction short or split the row").

Likely follow-ups:

- **"Why not make everything serializable?"** Serializable in PostgreSQL is reasonably cheap when conflicts are rare, but under contention it aborts many transactions, and every code path needs a retry loop. Use it where invariants are complex and contention is low.
- **"How do you prevent double booking of a meeting room?"** A unique constraint on `(room, slot)` for fixed slots, or an exclusion constraint on overlapping time ranges. Both work at any isolation level.
- **"What happens if the client times out after commit?"** The transaction may have committed. The retry must be idempotent, for example by using an idempotency key with a unique constraint (lesson 05).

## Practice

1. A wallet service runs `SELECT balance` then `UPDATE wallets SET balance = <computed>` at read committed. Name the anomaly and give two fixes.

> [!TIP]
> **Answer:** Lost update: two concurrent debits both read the same balance and one overwrites the other. Fixes: a single atomic `UPDATE wallets SET balance = balance - 30 WHERE id = 5 AND balance >= 30`, or `SELECT ... FOR UPDATE` before computing. Running the transaction at repeatable read in PostgreSQL also works, because the second writer gets a serialization error and retries.

2. A team runs a booking flow at PostgreSQL repeatable read: check that no booking overlaps, then insert. They still see double bookings. Why, and what is the cleanest fix?

> [!TIP]
> **Answer:** It is write skew via a phantom. Both transactions see a snapshot with no overlapping booking, and each inserts a different new row, so there is no write-write conflict for repeatable read to detect. The cleanest fix is an exclusion constraint on room and time range. Serializable isolation with retries also works.

## Recap

- Atomicity is about crashes, isolation is about concurrency; most data races are isolation bugs.
- Know the anomalies by their timelines: dirty read, non-repeatable read, lost update, write skew, phantom.
- The SQL standard defines levels by three phenomena only; real engines differ, so check your engine.
- PostgreSQL: read committed is per-statement snapshots, repeatable read is snapshot isolation that errors on lost updates, serializable is SSI that also catches write skew.
- Atomic conditional updates and constraints fix many races at read committed with no retries.
- Locks and serializable both cost throughput on hot rows; the ceiling is one over the lock-hold time.
- Any level that can raise `40001` needs a retry loop and a re-runnable transaction body.

## Further reading

- [PostgreSQL: Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html): the authoritative table and the precise behaviour of each level, including update re-checks at read committed.
- [PostgreSQL: Explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html): row locks, `FOR UPDATE` variants, advisory locks and deadlocks.
- [A Critique of ANSI SQL Isolation Levels](https://www.microsoft.com/en-us/research/publication/a-critique-of-ansi-sql-isolation-levels/): the paper that defined lost update, write skew and snapshot isolation precisely.
- [Serializable Snapshot Isolation in PostgreSQL](https://vldb.org/pvldb/vol5/p1850_danrkports_vldb2012.pdf): how SSI tracks dependencies and why it aborts rather than blocks.
- [Hermitage](https://github.com/ept/hermitage): tests showing which anomalies each database's levels actually allow.
