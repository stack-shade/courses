---
title: "Isolation levels and anomalies"
subtitle: "Module 4: Transactions and concurrency"
---

<!-- layout: title -->
# Isolation levels and anomalies
What concurrent transactions can do to each other, level by level.

???
Using a transaction does not mean you are safe from concurrency bugs. In this lesson we name the anomalies, see which isolation levels stop them, and look at what PostgreSQL and MySQL actually do.

---

<!-- layout: bullets -->
# Two bugs that pass every test
- Two checkouts read **qty = 10**, both write **9**
- Two doctors each see **2 on call**, both go off
- No error, no lock conflict, wrong data
- Only appears under real concurrency

???
The first bug is a lost update: one sale vanishes from the stock count. The second is write skew: a rule that spans rows breaks even though no row was written twice. Neither shows up when you test one request at a time.

---

<!-- layout: diagram -->
# The isolation ladder
```mermaid
flowchart TD
    RU["READ UNCOMMITTED"] --> RC["READ COMMITTED"]
    RC --> RR["REPEATABLE READ"]
    RR --> S["SERIALIZABLE"]
```
Each step removes surprises and adds waiting or aborts.

???
Each level down the ladder hides more of other transactions' work. Serializable means the result equals some one-at-a-time order. Your goal is the cheapest level that is still correct, plus targeted fixes where it falls short.

---

<!-- layout: section -->
# The anomalies
Six shapes of interference.

???
An anomaly is an outcome that no serial order could produce. We will go through the six that matter.

---

<!-- layout: bullets -->
# Read anomalies
- **Dirty read**: see data that later rolls back
- **Non-repeatable read**: same row, two different values
- **Phantom**: same query, new matching rows appear
- **Dirty write**: forbidden at every level in practice

???
A dirty read sees uncommitted work. A non-repeatable read sees a row change between two reads. A phantom is a new row that matches a query you already ran. Dirty writes, overwriting someone's uncommitted write, are blocked everywhere.

---

<!-- layout: anim -->
# Lost update

```anim
{
  "type": "sequence",
  "title": "Two checkouts at READ COMMITTED",
  "participants": ["T1", "Database", "T2"],
  "messages": [
    { "from": "T1", "to": "Database", "label": "SELECT qty -> 10", "caption": "T1 reads 10." },
    { "from": "T2", "to": "Database", "label": "SELECT qty -> 10", "caption": "T2 also reads 10." },
    { "from": "T1", "to": "Database", "label": "UPDATE qty = 9; COMMIT", "caption": "T1 writes 9." },
    { "from": "T2", "to": "Database", "label": "UPDATE qty = 9; COMMIT", "caption": "T2 writes 9 from a stale read." },
    { "from": "Database", "to": "Database", "label": "qty = 9, should be 8", "caption": "One sale is lost." }
  ]
}
```

The database cannot know 9 came from an old read.

???
T1 and T2 both read ten. T1 writes nine and commits. T2 also writes nine, a constant it computed from its stale read. Two sales happened but the count only went down by one.

---

<!-- layout: compare -->
# Lost update versus write skew
## Lost update
- Both write the **same** row
- Second write overwrites the first
- Snapshot isolation catches it
## Write skew
- Each writes a **different** row
- A rule across rows breaks
- Snapshot isolation misses it

???
The difference is which rows are written. A lost update collides on one row, so a write-conflict check can catch it. Write skew writes different rows, so only a check on what was read, such as serializable isolation, can catch it.

---

<!-- layout: section -->
# Standard versus reality
The names are a rough guide.

???
The SQL standard defines levels by three phenomena. Real engines implement something different, so you must know the engine.

---

<!-- layout: bullets -->
# Berenson et al., 1995
- ANSI phenomena are **ambiguous** and **incomplete**
- Added dirty write, lost update, read skew, write skew
- Defined **snapshot isolation**, first committer wins
- Snapshot isolation is **not** serializable: write skew

???
A Critique of ANSI SQL Isolation Levels showed that the standard's definitions do not pin down serializability. It added the missing anomalies and defined snapshot isolation. Its key finding is that snapshot isolation still allows write skew.

---

<!-- layout: bullets -->
# What PostgreSQL gives you
- READ UNCOMMITTED behaves as **READ COMMITTED**
- READ COMMITTED: fresh snapshot **per statement** (default)
- REPEATABLE READ: **snapshot isolation**, no phantoms
- SERIALIZABLE: **SSI**, aborts with `40001`

???
PostgreSQL accepts four names but has three behaviours. Read committed takes a new snapshot for every statement. Repeatable read takes one snapshot for the whole transaction and raises an error on concurrent updates. Serializable adds detection of dangerous patterns.

---

<!-- layout: code -->
# Safe at READ COMMITTED
```sql
-- re-evaluated on the newest row version after waiting
UPDATE products
SET    qty = qty - 1
WHERE  sku = 'SNK-01' AND qty > 0;

-- unsafe: constant computed from an earlier SELECT
UPDATE products SET qty = 9 WHERE sku = 'SNK-01';
```

???
An UPDATE that computes from the current value is safe at read committed. If another transaction changed the row, PostgreSQL waits, then re-checks the WHERE clause on the new version. The bug is only in reading first and writing a constant later.

---

<!-- layout: anim -->
# Write skew at two levels

```anim
{
  "type": "table",
  "title": "REPEATABLE READ versus SERIALIZABLE",
  "columns": ["Step", "T1", "T2", "On call"],
  "frames": [
    { "rows": [["1", "count = 2", "count = 2", "2"]], "caption": "Both transactions count two doctors on call." },
    { "rows": [["1", "count = 2", "count = 2", "2"], ["2", "Asha off", "Ravi off", "2"]], "highlightRows": [1], "caption": "Each updates its own row: no write conflict." },
    { "rows": [["1", "count = 2", "count = 2", "2"], ["2", "Asha off", "Ravi off", "2"], ["RR", "commit", "commit", "0"]], "highlight": [[2, 3]], "caption": "REPEATABLE READ commits both: nobody on call." },
    { "rows": [["1", "count = 2", "count = 2", "2"], ["2", "Asha off", "Ravi off", "2"], ["SER", "commit", "40001", "1"]], "highlight": [[2, 2], [2, 3]], "caption": "SERIALIZABLE aborts one; the retry refuses." }
  ]
}
```

SSI detects the pattern at commit time.

???
Both transactions count two doctors and each takes its own doctor off call. At repeatable read both commit and nobody is on call. At serializable, PostgreSQL sees the read-write dependencies and aborts one transaction. Its retry counts one doctor and refuses.

---

<!-- layout: bullets -->
# How SSI works
- Runs on snapshots, like REPEATABLE READ
- Reads take non-blocking **predicate locks**
- Tracks read-write dependencies between concurrent transactions
- Two in a row: abort one with `40001`

???
This is the algorithm from Cahill, Röhm and Fekete, 2008. Reads never block. The database records who read what, and when it sees two consecutive read-write dependencies between concurrent transactions, it aborts one. Some aborts are false positives, so you always need a retry loop.

---

<!-- layout: bullets -->
# MySQL InnoDB is different
- Default level is **REPEATABLE READ**
- Plain `SELECT` reads a snapshot; locking reads see latest
- **Next-key and gap locks** block inserts into scanned ranges
- Lost updates still happen without `FOR UPDATE`

???
InnoDB's repeatable read uses a snapshot for plain reads, but UPDATE and locking reads act on the latest version. Gap locks stop phantoms for locking reads but can block unrelated inserts. And because UPDATE does not raise an error, the sneaker bug still loses updates there.

---

<!-- layout: statement -->
# Choose the cheapest fix that is correct
Atomic update, constraint, row lock, or SERIALIZABLE with retries.

???
If the rule fits one row, use an atomic update or a check constraint. If it fits a unique or exclusion constraint, declare it. Otherwise choose row locks under heavy contention, or serializable with retries when conflicts are rare.

---

<!-- layout: quiz -->
# Which anomaly does PostgreSQL REPEATABLE READ still allow?
- Dirty read
- Lost update
- Write skew (correct)
- Non-repeatable read

???
Repeatable read in PostgreSQL is snapshot isolation. It blocks dirty reads and non-repeatable reads, and turns lost updates into errors. Write skew writes different rows, so it slips through.

---

<!-- layout: recap -->
# Recap
- Anomalies are outcomes no serial order could give
- Lost update and write skew bite real apps
- PostgreSQL: RC per statement, RR is SI, SERIALIZABLE is SSI
- SI stops lost updates, not write skew
- Serializable transactions need a retry loop
- InnoDB REPEATABLE READ can still lose updates

???
Know the anomaly, know your engine, and pick the cheapest correct fix. Next lesson we look at the locks behind these levels and at deadlocks.
