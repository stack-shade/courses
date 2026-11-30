---
title: "Deadlock detection"
slug: "06-deadlock-detection"
number: 6
afterLesson: "18-locking-and-deadlocks"
summary: "Build a lock manager with a wait-for graph, create deadlocks and resolve them by choosing a victim."
estimatedMinutes: 30
status: "review"
---

## Goal

Two transactions each hold a lock the other needs. Neither can move, and neither will give up on its own. That is a deadlock, and every database that uses row locks must notice it and break it by aborting one transaction. In this lab you run a small lock manager, written in Python, that does exactly that. You will:

- read a wait-for graph and find the cycle in it;
- watch the detector choose a victim and the survivors finish;
- compare cycle detection with lock-wait timeouts on a busy random workload;
- see how lock ordering removes deadlocks entirely and how a bad victim rule starves a transaction.

It follows [Locking and deadlocks](../../lessons/18-locking-and-deadlocks/index.md).

```mermaid
flowchart LR
    T1["T1 holds A"] -->|"waits for B"| T2["T2 holds B"]
    T2 -->|"waits for A"| T1
```

Each arrow in a wait-for graph means "this transaction waits for that one". A cycle means nobody in it can ever proceed. Breaking any one arrow, by aborting one transaction in the cycle, frees the rest.

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/06-deadlock-detection
python3 deadlock.py --help
```

How `deadlock.py` works:

- **Locks.** Each row has shared (`S`) and exclusive (`X`) locks. `S` is compatible with `S`; everything else conflicts. They stand in for PostgreSQL's `FOR SHARE` and `FOR UPDATE` row locks from lesson 18. Locks are held until commit or abort (strict two-phase locking).
- **Queues.** A request that conflicts waits in a FIFO queue on that row. New requests do not jump ahead of incompatible waiters. Lock upgrades (`S` to `X` by a holder) wait at the front.
- **Time.** The simulation runs in ticks. Each tick, every transaction that is not waiting runs one operation, in a seeded random order.
- **Wait-for graph.** For every waiting request, there is an edge to each incompatible holder and to each incompatible request ahead of it in the queue.
- **Policies.** `graph` searches the graph for a cycle after every tick and aborts one member. `timeout` aborts any transaction that has waited a set number of ticks. `none` does nothing.
- **Victims.** An aborted transaction releases all its locks, waits 1 to 3 ticks and restarts from the beginning, keeping its original age.

Real engines use both approaches. MySQL's InnoDB checks the wait-for graph as soon as a transaction has to wait, and also has a lock wait timeout. PostgreSQL waits for `deadlock_timeout` (1 second by default) before it runs its cycle check, so that short waits do not pay for a search.

## Steps

1. **The classic deadlock.** T1 locks A then B, T2 locks B then A.

   ```bash
   python3 deadlock.py
   ```

   Expected output (real run):

   ```text
   Programs:
     T1: X(A), X(B) then COMMIT
     T2: X(B), X(A) then COMMIT
   Policy: graph (victim: youngest)

   tick  T1                     T2                                   detector
   ----  ---------------------  -----------------------------------  -------------------------------
      1                         lock X(B)
      1  lock X(A)
      2                         wait X(A), held by T1
      2  wait X(B), held by T2
      2                                                              cycle T1 -> T2 -> T1; victim T2
      2                         ABORT (deadlock victim), releases B
      2  granted X(B)
      3  COMMIT, releases A,B
      5                         lock X(B)
      6                         lock X(A)
      7                         COMMIT, releases A,B
   ```

   At tick 2 both are waiting and the graph has the cycle `T1 -> T2 -> T1`. The detector picks the youngest member (T2 started second), aborts it and releases B. T1's queued request is granted at once. T2 restarts after a short back-off and commits at tick 7. The application sees an error for T2's first attempt (in PostgreSQL, `deadlock detected` with SQLSTATE `40P01`) and must retry it.

2. **A deadlock with only one row.** Two readers both try to upgrade their shared lock.

   ```bash
   python3 deadlock.py --workload upgrade
   ```

   ```text
   tick  T1                     T2                                   detector
   ----  ---------------------  -----------------------------------  -------------------------------
      1                         lock S(A)
      1  lock S(A)
      2                         wait X(A), held by T1
      2  wait X(A), held by T2
      2                                                              cycle T1 -> T2 -> T1; victim T2
      2                         ABORT (deadlock victim), releases A
      2  granted X(A)
      3  COMMIT, releases A
   ```

   This is the "read, then update the row I just read" pattern under shared locks. In PostgreSQL a plain `SELECT` takes no row lock, so you get it with `SELECT ... FOR SHARE` followed by `UPDATE`. Each `X` request conflicts with the other's `S` lock. The fix in SQL is to take the strong lock first: `SELECT ... FOR UPDATE`, then update.

3. **A busy random workload.** 300 transactions each lock 2 to 4 of 20 rows, with 8 running at a time.

   ```bash
   python3 deadlock.py --workload random
   ```

   ```text
   300 transactions, 20 rows, 8 running at once, 2-4 locks each (70% X), seed 42

   strategy                    commits  deadlocks  aborts  false aborts  wasted ops  wait ticks  max aborts/txn  ticks
   --------------------------  -------  ---------  ------  ------------  ----------  ----------  --------------  -----
   graph, victim youngest          300         33      33             0          51         801               2    276
   graph, victim oldest            300         31      31             0          64         875               4    285
   graph, victim fewest locks      300         39      39             0          52         858               2    282
   timeout 2 ticks                 300         32     191           159         200         680               9    320
   timeout 20 ticks                300         46     101            55         126        4894               6    819
   lock rows in sorted order       300          0       0             0           0         740               0    252
   ```

   The columns:

   | Column | Meaning |
   | --- | --- |
   | `deadlocks` | aborts of a transaction that really was in a cycle |
   | `aborts` | all aborts, real or not |
   | `false aborts` | timeouts of a transaction that was only waiting, not deadlocked |
   | `wasted ops` | lock operations thrown away by aborts and redone |
   | `wait ticks` | total ticks spent waiting for locks |
   | `max aborts/txn` | the unluckiest transaction's abort count |
   | `ticks` | time to finish all 300 |

   Graph detection aborts only transactions that are really deadlocked. A short timeout aborts 191 times to break 32 deadlocks: 159 of its victims were waiting normally and would have finished. A long timeout aborts less often but leaves deadlocked transactions stuck, and everyone queued behind them waits too, so the run takes 3× as long.

4. **Remove deadlocks by design.** The last row runs the same transactions, but each one locks its rows in sorted order. If everyone acquires locks in the same global order, no cycle can form: a transaction only ever waits for a lock "later" than every lock it holds. Zero deadlocks, zero aborts, and it finishes fastest. Sorting the ids you are about to update (for example `SELECT ... WHERE id IN (...) ORDER BY id FOR UPDATE`) is often the cheapest deadlock fix in a real application.

## Break it

1. **No detection.** Three transactions form a ring.

   ```bash
   python3 deadlock.py --workload three-way --policy none
   ```

   ```text
   tick  T1                     T2                     T3                     detector
   ----  ---------------------  ---------------------  ---------------------  ------------------------------------------
      1                         lock X(B)
      1  lock X(A)
      1                                                lock X(C)
      2                                                wait X(A), held by T1
      2                         wait X(C), held by T3
      2  wait X(B), held by T2
      2                                                                       every active transaction is waiting: stuck

   Wait-for graph when stuck:
     T1 waits for T2
     T2 waits for T3
     T3 waits for T1
   Cycle: T1 -> T2 -> T3
   ```

   No pair of transactions conflicts in both directions, so a check that only looks at pairs would miss this. The cycle has length 3. Without a detector or a timeout, these three wait forever, holding their locks, and every later transaction that touches A, B or C joins the queue.

2. **A timeout that is too short or too long.** Run the classic case with a 4-tick timeout.

   ```bash
   python3 deadlock.py --policy timeout --timeout 4
   ```

   ```text
   tick  T1                                                   T2                     detector
   ----  ---------------------------------------------------  ---------------------  --------
      2                                                       wait X(A), held by T1
      2  wait X(B), held by T2
      6  ABORT (lock wait timeout after 4 ticks), releases A
      6                                                       granted X(A)
   ```

   The deadlock from tick 2 lasts until tick 6. With graph detection it was broken in the same tick. In step 3, a timeout of 2 aborted 159 healthy transactions and a timeout of 20 made the whole run 3× slower. There is no timeout value that is both quick to break deadlocks and safe for slow but legitimate waits, which is why engines that rely on timeouts usually also run a graph check.

3. **Starve a transaction with the wrong victim rule.** Raise contention: 8 rows, 12 transactions at a time.

   ```bash
   python3 deadlock.py --workload random --rows 8 --mpl 12
   ```

   ```text
   300 transactions, 8 rows, 12 running at once, 2-4 locks each (70% X), seed 42

   strategy                    commits  deadlocks  aborts  false aborts  wasted ops  wait ticks  max aborts/txn  ticks
   --------------------------  -------  ---------  ------  ------------  ----------  ----------  --------------  -----
   graph, victim youngest          300        502     502             0         677        6319               8    780
   graph, victim oldest            300        671     671             0         747        6149              69    800
   graph, victim fewest locks      300        514     514             0         401        4457              14    603
   timeout 2 ticks                 300        593    2007          1414        1234        5441              72   1022
   timeout 20 ticks                300        748    2145          1397        1399       64123              78   6001
   lock rows in sorted order       300          0       0             0           0        3978               0    443
   ```

   With "abort the oldest", one transaction was aborted 69 times. Because a restarted transaction keeps its age, the oldest one stays the oldest and keeps losing. "Abort the youngest" guarantees progress: the oldest transaction is never chosen, so it eventually finishes, and then another becomes the oldest. Sorted lock order still wins on every measure.

## Questions

1. In step 1, the detector aborted T2. What would change if it aborted T1 instead?
2. Why does the wait-for graph include an edge to a transaction that is only *queued* ahead of you, not holding the lock?
3. Lock ordering removed every deadlock in step 4. Name a situation where an application cannot know all the rows it will lock up front.
4. "Fewest locks" had the least wasted work at high contention. Why? What could go wrong with that rule?
5. Graph detection after every tick is not free in a real engine. How does PostgreSQL's approach (wait `deadlock_timeout`, then search) trade detection speed for cost?

## Solution notes

1. T1 would release A, T2 would get A and commit, and T1 would restart. The total work is about the same. The difference is who sees an error. Engines differ. InnoDB rolls back the transaction that changed fewer rows, so the retry is cheap. PostgreSQL makes no promise about which one it aborts, as lesson 18 notes, so code must not depend on it.
2. With a FIFO queue, a request behind an incompatible waiter cannot be granted before that waiter, even if the holder releases. If you leave those edges out, the detector misses cycles that go through the queue, and those transactions wait forever.
3. When the rows to lock depend on what you read: for example, "reserve the first free seat", "update the parent of this row", or any loop that reads a row and then decides which row to touch next. Also when two code paths, written by different teams, update the same tables in different orders.
4. The victim with the fewest locks has usually done the least work, so less is thrown away. It can starve a transaction that is small and keeps colliding with large ones; here one transaction was aborted 14 times. Production engines combine work done with other factors.
5. Most lock waits end quickly on their own. Waiting 1 second before searching means the search runs only for the few waits that last that long, so the common case pays nothing. The price is that a real deadlock holds its locks for at least `deadlock_timeout` before it is broken.
