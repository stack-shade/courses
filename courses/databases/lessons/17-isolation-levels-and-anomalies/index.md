---
title: "Isolation levels and anomalies"
slug: "17-isolation-levels-and-anomalies"
number: 17
module: "transactions"
summary: "Dirty reads, non-repeatable reads, phantoms, lost updates and write skew, the levels that prevent them, and what PostgreSQL and MySQL actually do at each level."
objectives:
  - "Name the anomalies each isolation level allows, in the standard and in PostgreSQL"
  - "Reproduce lost updates and write skew with two sessions"
  - "Choose an isolation level and a fix for a given workload"
prerequisites: ["16-transactions-and-acid"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Transaction Isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "A Critique of ANSI SQL Isolation Levels (Berenson et al., SIGMOD 1995)"
    url: "https://arxiv.org/abs/cs/0701157"
  - title: "Serializable Isolation for Snapshot Databases (Cahill, Röhm and Fekete, SIGMOD 2008)"
    url: "https://doi.org/10.1145/1376616.1376690"
  - title: "Serializable Snapshot Isolation in PostgreSQL (Ports and Grittner, VLDB 2012)"
    url: "https://arxiv.org/abs/1208.4179"
  - title: "MySQL Reference Manual: Transaction Isolation Levels"
    url: "https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html"
---

## Why this matters

A shop sells a limited sneaker drop. The stock row says `qty = 10`. Two checkout requests arrive 2 ms apart. Each one reads `qty`, sees 10, computes 9 in application code, and writes `qty = 9`. Both commit. Two pairs left the warehouse, but the row says only one did. Run that at 200 checkouts per second for a few minutes and the stock count drifts far from reality. This is a **lost update**, and it happens inside transactions at PostgreSQL's default isolation level.

A hospital rota has a rule: at least one doctor must be on call each night. Two doctors, both on call, each open the app at the same moment and ask to go off call. Each transaction counts the on-call doctors, sees 2, decides one more can leave, and updates *its own* row. Both commit. Nobody is on call. No row was written twice, so no lock conflict happened. This is **write skew**, and it slips through even at a level called REPEATABLE READ.

Both bugs pass every test that runs one request at a time. They appear only under concurrency, usually in production. This lesson names each anomaly, shows which **isolation level** prevents it, and is exact about what PostgreSQL, the default dialect for this module, gives you at each level, because the SQL standard's names do not tell the whole story.

## Mental model

Isolation is about what a transaction can see of other transactions that run at the same time, and what it is allowed to do based on what it saw.

Picture each transaction as a person editing a shared spreadsheet. At the weakest setting, you see other people's typing as it happens, even edits they will later undo. Stronger settings show you only saved edits, then a frozen copy taken when you started, and finally a guarantee that the end result matches some one-at-a-time order of everybody's work.

```mermaid
flowchart TD
    RU["READ UNCOMMITTED: may see unsaved edits"] --> RC["READ COMMITTED: sees saved edits, each statement fresh"]
    RC --> RR["REPEATABLE READ: rows you read do not change under you"]
    RR --> S["SERIALIZABLE: same result as some serial order"]
```

Notice that each step down the ladder removes a class of surprises and adds cost: more waiting, more aborted transactions to retry, or both. The goal is the cheapest level that is still correct for your transaction, plus targeted fixes such as row locks or atomic updates where a weaker level falls short.

**Serializability** is the gold standard. It means that whatever interleaving actually happened, the outcome equals running the committed transactions one at a time in *some* order. If every transaction is correct alone, they stay correct together.

## The anomalies

An **anomaly** is an outcome that could not happen in any serial order. Each one below uses two transactions, T1 and T2.

### Dirty read

T2 reads a row that T1 has changed but not committed. T1 then rolls back. T2 acted on data that never officially existed. Example: a report reads a balance of $1,000 from a deposit that later fails.

### Non-repeatable read

T1 reads a row. T2 updates it and commits. T1 reads the same row again and gets a different value. Example: an invoice job reads a customer's discount at the start and again at the end, and the two reads disagree.

### Phantom

T1 runs a query with a condition, such as "orders for customer 7 placed today". T2 inserts a new row that matches and commits. T1 runs the same query and a new row, a phantom, appears. Locking the rows T1 already read does not stop this, because the new row did not exist yet.

### Lost update

T1 and T2 both read the same value, both compute a new value from it, and both write. The second write overwrites the first, and the first change is lost. This is the sneaker bug. It needs a read-modify-write cycle done in two steps.

```anim
{
  "type": "sequence",
  "title": "Two checkouts lose an update at READ COMMITTED",
  "participants": ["T1", "Database", "T2"],
  "messages": [
    { "from": "T1", "to": "Database", "label": "SELECT qty -> 10", "caption": "T1 reads the stock count: 10." },
    { "from": "T2", "to": "Database", "label": "SELECT qty -> 10", "caption": "T2 reads the same count before T1 writes." },
    { "from": "T1", "to": "Database", "label": "UPDATE qty = 9; COMMIT", "caption": "T1 writes 10 - 1 = 9 and commits." },
    { "from": "T2", "to": "Database", "label": "UPDATE qty = 9; COMMIT", "caption": "T2 also writes 9, computed from its stale read." },
    { "from": "Database", "to": "Database", "label": "qty = 9, should be 8", "caption": "Two sales were made but only one was recorded." }
  ]
}
```

Notice that T2's `UPDATE` sets a constant computed in the application. The database cannot know that 9 came from an old read, so nothing stops it.

### Write skew

T1 and T2 read an overlapping set of rows, check a rule that depends on all of them, and then each writes a *different* row. Each write is fine alone; together they break the rule. The on-call bug is the classic shape. Because the two transactions write different rows, row-level write conflicts never fire.

### Summary

| Anomaly | Shape | Example |
|---|---|---|
| Dirty write | T2 overwrites T1's uncommitted write | Prevented at every level in practice |
| Dirty read | Read uncommitted data that later rolls back | Report counts a failed deposit |
| Non-repeatable read | Same row read twice, different values | Discount changes mid-invoice |
| Phantom | Same query twice, new matching rows | Daily order count changes mid-report |
| Lost update | Read, compute, write; one write overwrites another | Stock count drifts |
| Write skew | Read a set, write different rows, rule breaks | No doctor on call |

## The ANSI levels and their critique

The SQL standard defines four levels by which of three phenomena they forbid: dirty reads, non-repeatable reads and phantoms.

| Level (SQL standard) | Dirty read | Non-repeatable read | Phantom |
|---|---|---|---|
| READ UNCOMMITTED | Possible | Possible | Possible |
| READ COMMITTED | Not possible | Possible | Possible |
| REPEATABLE READ | Not possible | Not possible | Possible |
| SERIALIZABLE | Not possible | Not possible | Not possible |

In 1995, Hal Berenson, Phil Bernstein, Jim Gray and co-authors published "A Critique of ANSI SQL Isolation Levels". Their main points, in short:

- The standard's phenomena are worded ambiguously. Read strictly, forbidding the three phenomena does not give serializability.
- The list is incomplete. They added **dirty write** (P0), which every level must forbid, **lost update** (P4) and **read skew** and **write skew** (A5A and A5B).
- They defined **snapshot isolation**: each transaction reads from a snapshot of committed data taken when it starts, and a transaction aborts if it tries to write a row that a concurrent transaction already wrote and committed (**first committer wins**). Snapshot isolation prevents dirty reads, non-repeatable reads, phantoms in the ANSI sense and lost updates, yet it is *not* serializable, because it allows write skew.

That last point explains much of today's landscape. Several databases implemented snapshot isolation and called it REPEATABLE READ or even SERIALIZABLE. The level names are a rough guide; the anomalies you can still hit are what matter.

## What PostgreSQL actually provides

PostgreSQL accepts all four standard level names but implements three behaviours. You set the level per transaction:

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
-- or: SET TRANSACTION ISOLATION LEVEL SERIALIZABLE; as the first statement
```

| Requested level | PostgreSQL behaviour | Dirty read | Non-repeatable | Phantom | Lost update | Write skew |
|---|---|---|---|---|---|---|
| READ UNCOMMITTED | Same as READ COMMITTED | No | Yes | Yes | Yes | Yes |
| READ COMMITTED (default) | New snapshot per statement | No | Yes | Yes | Yes | Yes |
| REPEATABLE READ | Snapshot isolation | No | No | No | No (error) | Yes |
| SERIALIZABLE | Serializable snapshot isolation | No | No | No | No (error) | No (error) |

"No (error)" means PostgreSQL prevents the anomaly by aborting one transaction with SQLSTATE `40001`, which your code must retry.

### READ COMMITTED

Each statement sees a fresh snapshot of data committed before that statement began. Two `SELECT`s in the same transaction can see different data. When an `UPDATE` or `DELETE` finds that its target row was changed by a transaction that committed after the statement started, it waits for that transaction if needed, then re-checks its `WHERE` clause against the newest version of the row and applies itself to that version.

That re-check is why this is safe at READ COMMITTED:

```sql
UPDATE products SET qty = qty - 1 WHERE sku = 'SNK-01' AND qty > 0;
```

The second checkout waits for the first one's row lock, then evaluates `qty - 1` and `qty > 0` on the new value. No update is lost and stock never goes negative. The bug is only in the two-step pattern where the application reads, computes and writes a constant.

### REPEATABLE READ is snapshot isolation

At REPEATABLE READ the transaction takes one snapshot, at its first statement (not at `BEGIN`), and every read uses it. You never see changes committed after that point, not even new rows, so phantoms do not appear in PostgreSQL at this level, which is stronger than the standard requires.

If the transaction tries to update or lock a row that a concurrent transaction changed and committed after the snapshot, PostgreSQL raises:

```text
ERROR:  could not serialize access due to concurrent update
```

So the sneaker bug becomes a retryable error instead of a silent wrong answer. Write skew still gets through, because the two doctors update different rows.

### SERIALIZABLE is SSI

PostgreSQL's SERIALIZABLE, available since version 9.1, implements **serializable snapshot isolation** (SSI), from Cahill, Röhm and Fekete's 2008 paper. It runs transactions exactly like REPEATABLE READ, on snapshots without extra blocking, and adds a monitor:

- Reads take lightweight **predicate locks** (shown as `SIReadLock` in `pg_locks`). They never block anyone; they only record what was read.
- When a transaction writes something another concurrent transaction read, the monitor records a **read-write dependency** between them.
- Cahill's result is that every non-serializable execution under snapshot isolation contains a "dangerous structure": two consecutive read-write dependencies between concurrent transactions. When PostgreSQL sees one forming, it aborts a transaction with SQLSTATE `40001`.

```mermaid
flowchart LR
    T1["T1 counted Asha and Ravi"] -->|"rw: T2 then writes Ravi's row"| T2["T2 counted Asha and Ravi"]
    T2 -->|"rw: T1 then writes Asha's row"| T1
```

Notice that each arrow means "the source read something the target later wrote". In the on-call case the two arrows form a cycle, so there is no serial order in which both transactions saw what they saw. Two consecutive arrows between concurrent transactions are enough for PostgreSQL to act.

```anim
{
  "type": "table",
  "title": "Write skew: REPEATABLE READ versus SERIALIZABLE",
  "columns": ["Step", "T1 (Asha)", "T2 (Ravi)", "Doctors on call"],
  "frames": [
    { "rows": [["1", "count on call = 2", "", "2"]], "highlight": [[0, 1]], "caption": "T1 counts doctors on call and sees two." },
    { "rows": [["1", "count on call = 2", "", "2"], ["2", "", "count on call = 2", "2"]], "highlight": [[1, 2]], "caption": "T2 runs the same count on its own snapshot: also two." },
    { "rows": [["1", "count on call = 2", "", "2"], ["2", "", "count on call = 2", "2"], ["3", "set Asha off", "set Ravi off", "2"]], "highlightRows": [2], "caption": "Each updates a different row, so no write conflict fires." },
    { "rows": [["1", "count on call = 2", "", "2"], ["2", "", "count on call = 2", "2"], ["3", "set Asha off", "set Ravi off", "2"], ["RR", "COMMIT ok", "COMMIT ok", "0"]], "highlight": [[3, 3]], "caption": "At REPEATABLE READ both commit and nobody is on call." },
    { "rows": [["1", "count on call = 2", "", "2"], ["2", "", "count on call = 2", "2"], ["3", "set Asha off", "set Ravi off", "2"], ["SER", "COMMIT ok", "40001 error", "1"]], "highlight": [[3, 2], [3, 3]], "caption": "At SERIALIZABLE one fails with 40001; a retry sees one doctor and refuses." }
  ]
}
```

Notice that the two levels behave identically until commit. SSI does not block the reads or the writes; it detects the dangerous pattern and aborts one transaction, and the retry sees the new state.

Costs of SSI:

- **False positives.** Predicate locks can be coarsened from rows to pages to whole relations to save memory, and the detection is conservative, so some transactions abort that would have been fine. Your retry loop absorbs these.
- **All participants must be SERIALIZABLE.** A transaction at a lower level is not monitored, so it can still create anomalies with serializable ones.
- **Read-only transactions** can be declared `SERIALIZABLE READ ONLY DEFERRABLE`. Such a transaction may wait at its start for a safe snapshot, then runs with no risk of serialization failure. That suits long reports.

## Other databases, briefly

**MySQL InnoDB** defaults to REPEATABLE READ, but its behaviour differs from PostgreSQL's in two ways that matter.

- Plain `SELECT` statements are **consistent reads** from a snapshot established by the first read in the transaction. **Locking reads** (`SELECT ... FOR UPDATE`, `FOR SHARE`) and `UPDATE` and `DELETE` instead act on the latest committed version of the rows.
- To stop phantoms for locking reads, InnoDB takes **next-key locks**: a lock on each index record scanned plus a **gap lock** on the gap before it. Another transaction cannot insert into a locked gap. This prevents phantoms but can block inserts into ranges you merely scanned, and it is a common source of deadlocks.

The consequence: InnoDB REPEATABLE READ does not raise an error on the sneaker pattern. A plain `SELECT` reads 10 from the snapshot, and the later `UPDATE ... SET qty = 9` happily overwrites the newer value. Lost updates remain possible unless you use a locking read or an atomic `UPDATE`. InnoDB's SERIALIZABLE works by turning plain `SELECT`s into share-locking reads when autocommit is off, so it relies on locks and waiting rather than on SSI's detect-and-abort.

**Oracle** offers READ COMMITTED (default) and a level it calls SERIALIZABLE that is snapshot isolation, so write skew is possible there. **SQL Server** defaults to a locking READ COMMITTED, with an option (`READ_COMMITTED_SNAPSHOT`) to use row versions instead, plus a separate SNAPSHOT level.

## Worked example

Back to the hospital rota. The table is:

```sql
CREATE TABLE on_call (
  doctor   text PRIMARY KEY,
  shift    date NOT NULL,
  on_call  boolean NOT NULL
);
-- night of 2026-12-01: asha and ravi are on call
```

The "go off call" transaction is:

```sql
BEGIN;
SELECT count(*) FROM on_call WHERE shift = '2026-12-01' AND on_call;
-- application: if count >= 2, continue; else ROLLBACK
UPDATE on_call SET on_call = false WHERE doctor = 'asha' AND shift = '2026-12-01';
COMMIT;
```

**Step 1: the default.** At READ COMMITTED, both sessions count 2 and both commit. Zero doctors on call.

**Step 2: try REPEATABLE READ.** Each transaction reads from its own snapshot. The count is still 2 in both, and the updates touch different rows, so there is no concurrent-update error. Zero doctors. Snapshot isolation does not catch write skew.

**Step 3: try SERIALIZABLE.** Each transaction's `count(*)` takes predicate locks on what it read. T1's update writes a row T2 read, and T2's update writes a row T1 read. That forms the dangerous structure, and PostgreSQL aborts one with `40001`. The retry starts a new snapshot, counts 1 doctor, and the application refuses. One doctor stays on call.

**Step 4: alternatives that work at READ COMMITTED.** Two other fixes exist.

- **Materialize the conflict.** Lock a row that both transactions must touch, for example the shift row: `SELECT * FROM shifts WHERE day = '2026-12-01' FOR UPDATE;` before counting. Now the second transaction waits for the first and then counts 1. Lesson 18 covers row locks.
- **Lock the rows you count.** `SELECT ... FROM on_call WHERE shift = '2026-12-01' AND on_call FOR UPDATE` locks both doctors' rows, so the second transaction waits. This works here because the rows already exist; it would not stop a phantom insert.

```mermaid
flowchart TD
    Q{"Rule fits one row?"} -->|yes| U["Atomic UPDATE or CHECK"]
    Q -->|no| C{"Rule fits a constraint?"}
    C -->|yes| X["UNIQUE or EXCLUDE constraint"]
    C -->|no| H{"High contention on the same rows?"}
    H -->|yes| L["Explicit row locks"]
    H -->|no| S["SERIALIZABLE with retries"]
```

Notice that SERIALIZABLE is the general answer, but cheaper tools win when the rule is small enough to express directly.

**Step 5: pick one.** Retry cost decides. Assume (illustrative) 50 rota changes per hour. Conflicts are rare and transactions are tiny, so SERIALIZABLE with a three-attempt retry loop is simplest and protects every future rule written in the same style. A queue-heavy table with thousands of writes per second might prefer explicit locks, to avoid a high abort rate.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| READ COMMITTED + atomic `UPDATE` | Fast, no retries for simple counters | Two-step read-modify-write still loses updates | Single-row changes expressible in one statement |
| READ COMMITTED + `FOR UPDATE` | Precise, blocks only the rows involved | Waiting, deadlock risk, easy to forget a path | Hot rows where aborts would be expensive |
| REPEATABLE READ | Stable snapshot; lost updates become errors | Must retry `40001`; write skew still possible | Reports and multi-read logic without set-based rules |
| SERIALIZABLE (SSI) | No anomalies; correct by construction | Aborts, including false positives; all writers must use it | Rules that span many rows; low to moderate contention |
| Constraint or exclusion constraint | Enforced for every writer, no retries | Only expresses some rules | The rule fits `UNIQUE`, `CHECK` or `EXCLUDE` |

Failure modes to plan for:

- **Silent lost updates at the default level.** Most frameworks run at READ COMMITTED and read-compute-write in application code.
- **No retry loop.** Moving to REPEATABLE READ or SERIALIZABLE without retries turns silent anomalies into user-visible errors.
- **Mixed levels.** One code path still runs at READ COMMITTED and breaks the rule the serializable paths protect.
- **Abort storms.** Under heavy contention on the same rows, SERIALIZABLE can abort a large share of transactions, and naive retries make contention worse.

## Common mistakes

- **Trusting the level's name:** REPEATABLE READ means snapshot isolation in PostgreSQL and something different in MySQL, and neither prevents write skew. Check which anomalies the engine allows, not the label.
- **Reading, computing in code, then writing a constant:** this loses updates at READ COMMITTED. Use `SET qty = qty - 1` or lock the row first.
- **Assuming InnoDB REPEATABLE READ stops lost updates:** its `UPDATE` reads the latest version and overwrites it without error. Use `SELECT ... FOR UPDATE` or an atomic update.
- **Switching to SERIALIZABLE without retries:** `40001` errors will reach users. Wrap every serializable transaction in a retry loop.
- **Running long reports at SERIALIZABLE without `READ ONLY DEFERRABLE`:** they can be aborted after minutes of work. Mark them deferrable or run them at REPEATABLE READ.

## In an interview

It comes up as "Two users click buy at the same time; what happens?" or "What isolation level would you use?"

A strong answer names the specific anomaly (lost update or write skew), says which level prevents it in the engine at hand, and picks the cheapest correct fix: an atomic `UPDATE`, a row lock, a constraint, or SERIALIZABLE with retries. It also mentions that PostgreSQL's REPEATABLE READ is snapshot isolation and that snapshot isolation allows write skew, citing Berenson et al.

Likely follow-ups:

- **"Why not always use SERIALIZABLE?"** Aborts and retries cost throughput under contention, every writer must use it, and false positives happen. For simple counters an atomic update is cheaper.
- **"How does SSI differ from two-phase locking?"** Two-phase locking blocks conflicting reads and writes until commit. SSI lets everything run on snapshots and aborts a transaction only when it detects a dangerous pattern of read-write dependencies.
- **"Is a phantom possible at PostgreSQL REPEATABLE READ?"** Not in the ANSI sense, because the whole transaction reads one snapshot. Write skew that involves inserted rows is still possible.

## Practice

1. Two transactions at PostgreSQL REPEATABLE READ both read `qty = 10` and then each run `UPDATE products SET qty = 9 WHERE sku = 'A'`. T1 commits first. What happens to T2?

> [!TIP]
> **Answer:** T2's `UPDATE` waits for T1's row lock, then fails with `could not serialize access due to concurrent update` (SQLSTATE `40001`), because the row changed after T2's snapshot. T2 must retry and will read 9.

2. A meeting-room app checks "no overlapping booking exists" with a `SELECT`, then inserts a booking. Which anomaly can break it at REPEATABLE READ, and name two fixes.

> [!TIP]
> **Answer:** Write skew involving phantom rows: both transactions see no overlap on their snapshots and each inserts its own booking. Fixes: an exclusion constraint on room and time range (`EXCLUDE USING gist`), or running the transaction at SERIALIZABLE with retries.

3. The same sneaker code runs on MySQL InnoDB at its default level. Does the lost update happen?

> [!TIP]
> **Answer:** Yes. The plain `SELECT` is a consistent read from the snapshot, and the `UPDATE` writes 9 over the newer value without error. Use `SELECT ... FOR UPDATE` or `UPDATE ... SET qty = qty - 1`.

## Recap

- An anomaly is an outcome no serial order could produce; serializability rules them all out.
- The standard levels are defined by dirty reads, non-repeatable reads and phantoms, which Berenson et al. showed is ambiguous and incomplete.
- Lost update and write skew are the anomalies that bite real applications.
- PostgreSQL: READ UNCOMMITTED acts as READ COMMITTED; REPEATABLE READ is snapshot isolation; SERIALIZABLE is SSI.
- Snapshot isolation stops lost updates (with an error) but not write skew.
- SSI aborts transactions with `40001`, so every serializable transaction needs a retry loop.
- MySQL InnoDB defaults to REPEATABLE READ, uses next-key and gap locks for locking reads, and can still lose updates.

## Further reading

- [PostgreSQL documentation: Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html): the definitive table of what each level allows in PostgreSQL.
- [A Critique of ANSI SQL Isolation Levels (Berenson et al., 1995)](https://arxiv.org/abs/cs/0701157): defines lost update, write skew and snapshot isolation.
- [Serializable Isolation for Snapshot Databases (Cahill, Röhm and Fekete, 2008)](https://doi.org/10.1145/1376616.1376690): the SSI algorithm behind PostgreSQL's SERIALIZABLE.
- [Serializable Snapshot Isolation in PostgreSQL (Ports and Grittner, 2012)](https://arxiv.org/abs/1208.4179): how SSI was built into PostgreSQL, including read-only optimisations.
- [MySQL Reference Manual: Transaction Isolation Levels](https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html): InnoDB's consistent reads, locking reads and next-key locks.
