---
title: "Reproduce isolation anomalies"
slug: "05-isolation-anomalies"
number: 5
afterLesson: "17-isolation-levels-and-anomalies"
summary: "Simulate interleaved transactions to produce lost updates and write skew, then stop them with locks and checks."
estimatedMinutes: 30
status: "review"
---

## Goal

Concurrency bugs depend on timing, so they rarely show up on a laptop and often show up in production. The way to understand them is to control the timing yourself. In this lab you run two transactions step by step against a small simulated database, choosing exactly which one moves next. You will:

- reproduce dirty reads, non-repeatable reads, phantoms, lost updates and write skew;
- see which isolation level prevents which anomaly, and how (waiting, or aborting);
- fix lost updates and write skew in the application with `SELECT ... FOR UPDATE` and atomic updates;
- see why the serializable level needs retry logic.

It follows [Isolation levels and anomalies](../../lessons/17-isolation-levels-and-anomalies/index.md).

Why a simulation and not SQLite? SQLite allows only one writer at a time for the whole database, so two write transactions can never interleave and these anomalies cannot appear. Server databases lock and version individual rows, which is where the anomalies come from. The simulator in `anomalies.py` models that row-level behaviour in about 500 lines of Python, so you can read exactly what each level does.

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/05-isolation-anomalies
python3 anomalies.py --help
```

The simulator models four levels. Each description is what the code does, chosen to match how PostgreSQL-style engines behave:

| Level | Reads see | Write to a row changed since your snapshot | Extra check |
| --- | --- | --- | --- |
| `read-uncommitted` | latest value, even uncommitted | allowed | none |
| `read-committed` | latest committed value, per read | allowed (after waiting for the lock) | none |
| `repeatable-read` | snapshot taken at your first read or write | abort: first updater wins | none |
| `serializable` | snapshot | abort: first updater wins | track read-write dependencies; abort a transaction with one in and one out |

At every level a write takes an exclusive row lock and holds it until commit or rollback. So two transactions never overwrite each other's uncommitted data (a "dirty write").

Lesson 17 states snapshot isolation's write rule as **first committer wins**. PostgreSQL enforces it when the second transaction writes: it waits for the row lock, then aborts if the first one committed. The simulator does the same, and its output calls this "first updater wins".

Two notes on real products. PostgreSQL accepts `READ UNCOMMITTED` but runs it as read committed, so you will not see dirty reads there. The SQL standard lets repeatable read allow phantoms, but snapshot-based engines prevent them, as this simulator does.

The `serializable` level is a simplified form of **serializable snapshot isolation** (SSI). It records an edge `A -> B` whenever A read a row that a concurrent B wrote. A transaction with both an incoming and an outgoing edge sits in the middle of two consecutive read-write dependencies, the lesson's **dangerous structure**, so it is aborted at commit. Real SSI implementations track more detail and abort fewer transactions, but the idea is the same.

## Steps

1. **Run the whole matrix.** Each scenario uses a fixed, worst-case schedule.

   ```bash
   python3 anomalies.py
   ```

   Expected output (real run):

   ```text
   Fix: none. Each cell runs the scenario's fixed schedule at that level.

   scenario             read-uncommitted  read-committed  repeatable-read   serializable
   -------------------  ----------------  --------------  ----------------  ----------------
   dirty-read           ANOMALY           safe            safe              safe
   non-repeatable-read  ANOMALY           ANOMALY         safe              safe
   phantom              ANOMALY           ANOMALY         safe              safe
   lost-update          ANOMALY           ANOMALY         safe, T2 aborted  safe, T2 aborted
   write-skew           ANOMALY           ANOMALY         ANOMALY           safe, T1 aborted
   ```

   Read it diagonally. Each step up removes one row of anomalies. Notice also how the higher levels make things safe: by aborting a transaction. Nothing is free.

2. **Trace a lost update under read committed.**

   ```bash
   python3 anomalies.py --scenario lost-update --level read-committed
   ```

   ```text
   step  T1                  T2
   ----  ------------------  ------------------
   1     read counter -> 10
   2                         read counter -> 10
   3     write counter = 11
   4     COMMIT
   5                         write counter = 11
   6                         COMMIT

   Final committed state: counter=11
   Result: ANOMALY: 2 increments committed but counter is 11 (expected 12)
   ```

   Both transactions read 10 and both write 11. No lock conflict happens: T2's write at step 5 comes after T1 has committed and released its lock. Every read was of committed data, so read committed did its job. The bug is that the application computed the new value from a read that was stale by the time it wrote.

3. **Run the same schedule under repeatable read.**

   ```bash
   python3 anomalies.py --scenario lost-update --level repeatable-read
   ```

   ```text
   step  T1                  T2
   ----  ------------------  ---------------------------------------------------------
   1     read counter -> 10
   2                         read counter -> 10
   3     write counter = 11
   4     COMMIT
   5                         ABORT: counter changed after snapshot (concurrent update)

   Final committed state: counter=11
   Result: safe, T2 aborted
   ```

   T2's snapshot is from before T1 committed. When T2 tries to write `counter`, the engine sees a newer committed version than T2's snapshot, so T2 is aborted. PostgreSQL reports this as a serialization failure (SQLSTATE `40001`). The data is safe, but the application must retry T2, and on retry it reads 11 and writes 12.

4. **Write skew: the anomaly snapshots do not stop.** Alice and Bob are both on call. Each wants to go off call, and the rule is that at least one doctor stays on call. Each transaction checks the rule and then updates only its own row.

   ```bash
   python3 anomalies.py --scenario write-skew --level repeatable-read
   python3 anomalies.py --scenario write-skew --level serializable
   ```

   ```text
   step  T1                                 T2
   ----  ---------------------------------  ---------------------------------
   1     scan oncall:* -> {alice=1, bob=1}
   2                                        scan oncall:* -> {alice=1, bob=1}
   3     write oncall:alice = 0
   4                                        write oncall:bob = 0
   5     COMMIT
   6                                        COMMIT

   Final committed state: oncall:alice=0, oncall:bob=0
   Result: ANOMALY: nobody is on call (rule: at least 1)
   ```

   Under repeatable read, the two transactions write different rows, so first-updater-wins never triggers. Each one's check was true in its snapshot, and the combination breaks the rule. Under serializable, the second command ends differently:

   ```text
   5     ABORT: rw-dependencies T2 -> T1 -> T2 may form a cycle
   6                                                             COMMIT

   Final committed state: oncall:alice=1, oncall:bob=0
   Result: safe, T1 aborted
   ```

   T1 read Bob's row, which T2 then wrote (`T1 -> T2`). T2 read Alice's row, which T1 then wrote (`T2 -> T1`). That is a cycle, and no serial order of T1 and T2 produces "both off call". One transaction must go.

5. **Fix it in the application instead.** Run the matrix with each fix.

   ```bash
   python3 anomalies.py --fix for-update
   python3 anomalies.py --fix atomic
   ```

   ```text
   Fix: for-update. Each cell runs the scenario's fixed schedule at that level.
   ...
   lost-update          safe              safe            safe, T2 aborted  safe, T2 aborted
   write-skew           safe              safe            safe, T2 aborted  safe, T2 aborted
   ```

   `for-update` reads the rows it depends on with `SELECT ... FOR UPDATE`, which takes the row locks at read time. `atomic` replaces read-then-write with one statement, `UPDATE ... SET counter = counter + 1`, which reads the latest value after taking the lock. Trace the atomic version:

   ```bash
   python3 anomalies.py --scenario lost-update --level read-committed --fix atomic
   ```

   ```text
   step  T1                                       T2
   ----  ---------------------------------------  ---------------------------------------
   1     update counter = counter + 1 (10 -> 11)
   2                                              (waits for lock on counter held by T1)
   3                                              (waits for lock on counter held by T1)
   4     COMMIT
   5                                              update counter = counter + 1 (11 -> 12)
   6                                              COMMIT

   Final committed state: counter=12
   Result: safe
   ```

   Under read committed, the fix turns the conflict into a wait. Under repeatable read and serializable, the same fixes still end in an abort, because T2's snapshot is older than T1's commit. Atomic updates do not help write skew, because the check reads rows the update does not touch.

## Break it

1. **Lock only your own row.** A common half-fix for write skew is `SELECT ... FOR UPDATE` on the row you are about to change.

   ```bash
   python3 anomalies.py --scenario write-skew --level repeatable-read --fix lock-own-row
   ```

   ```text
   step  T1                                                     T2
   ----  -----------------------------------------------------  ---------------------------------------------------
   1     scan oncall:* (lock oncall:alice) -> {alice=1, bob=1}
   2                                                            scan oncall:* (lock oncall:bob) -> {alice=1, bob=1}
   3     write oncall:alice = 0
   4                                                            write oncall:bob = 0
   5     COMMIT
   6                                                            COMMIT

   Final committed state: oncall:alice=0, oncall:bob=0
   Result: ANOMALY: nobody is on call (rule: at least 1)
   ```

   The two locks never conflict, because each transaction locks a different row. To prevent write skew with locks, you must lock every row your decision depends on: here, both doctors. If the decision depends on rows that might be inserted (a phantom), there is no row to lock, and you need serializable isolation or a separate lock row.

2. **Trust a test that runs one transaction at a time.** Generate random interleavings of the two transactions and count outcomes.

   ```bash
   python3 anomalies.py --random 2000
   ```

   ```text
   2000 random interleavings per cell (seed 42), fix: none.
   Each cell: % of runs with the anomaly / % with an abort / % clean.

   scenario     read-uncommitted    read-committed      repeatable-read     serializable
   -----------  ------------------  ------------------  ------------------  ------------------
   lost-update   60% /   0% /  40%   89% /   0% /  11%    0% /  89% /  11%    0% /  89% /  11%
   write-skew    61% /   0% /  39%   90% /   0% /  10%   90% /   0% /  10%    0% /  90% /  10%
   ```

   Each transaction has 3 steps, so there are 20 possible orderings, and only 2 of them run one transaction fully before the other. Those are the "clean" 10% to 11%. A test that calls the two functions one after another always takes a clean path and always passes. In production, with real overlap, read committed loses an update in almost every overlapping case.

3. **Forget the retry loop.** Look at the serializable column again: in this worst-case workload (both transactions touch the same rows), 89% to 90% of runs abort one transaction. Serializable isolation makes anomalies impossible by turning them into errors. If the application does not catch SQLSTATE `40001` and rerun the whole transaction, those errors reach the user. Run the same table with the `for-update` fix:

   ```bash
   python3 anomalies.py --random 2000 --fix for-update
   ```

   ```text
   scenario     read-uncommitted    read-committed      repeatable-read     serializable
   -----------  ------------------  ------------------  ------------------  ------------------
   lost-update    0% /   0% / 100%    0% /   0% / 100%    0% /  89% /  11%    0% /  89% /  11%
   write-skew     0% /   0% / 100%    0% /   0% / 100%    0% /  90% /  10%    0% /  90% /  10%
   ```

   Under read committed, explicit locks make every run correct with no aborts: transactions wait instead. That is why many applications keep read committed and lock deliberately on the few paths that need it.

## Questions

1. In step 1, why does `dirty-read` show `safe` for read committed even though T1 wrote the balance before T2 read it?
2. The serializable level aborted T1 in step 4, not T2. Does it matter which one is aborted? What must the application do either way?
3. Write skew on two doctors is easy to see. Give a real example of write skew with money or bookings.
4. Why does `--fix for-update` under repeatable read still abort T2, when the same fix under read committed only makes T2 wait?
5. Add a scenario where two transactions each insert a booking for the same room and time after checking that none exists. Which levels prevent the double booking, and which fix in the schema prevents it at every level?

## Solution notes

1. T1's write is uncommitted, so it lives only in T1's private write set. A read-committed reader sees the latest committed version, which is still 100. The exclusive lock blocks other writers, not readers.
2. Correctness does not depend on which one aborts, as long as one does. Either way the application must catch the serialization failure and rerun the whole transaction from the start, including its reads, not just the failed statement. A real engine tries to abort a transaction that can succeed on retry.
3. Two withdrawals from two linked accounts, each checking that the combined balance stays above zero. Or two users booking the last two seats where a rule says a row must keep one aisle seat free. In both, each transaction checks a condition on rows it does not write.
4. Under repeatable read, T2's snapshot was taken at its first statement, before T1 committed. When T2 finally gets the lock, the row has a newer version than its snapshot, so updating it would base the write on stale data. The engine aborts instead. Under read committed, each statement sees the latest committed data, so after the wait T2 simply reads 11.
5. This is a phantom-based write skew: the check is a predicate (`no booking for room R at time T`) and the conflicting row does not exist yet, so there is nothing to lock. Only serializable prevents it (via the predicate read on the range). A unique constraint on `(room_id, slot)`, or an exclusion constraint for overlapping time ranges where the database supports one, prevents it at every level because the index enforces it.
