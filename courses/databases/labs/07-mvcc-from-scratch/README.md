---
title: "MVCC from scratch"
slug: "07-mvcc-from-scratch"
number: 7
afterLesson: "19-mvcc"
summary: "Implement row versions and snapshot visibility, then see why old versions pile up without cleanup."
estimatedMinutes: 30
status: "review"
---

## Goal

Multi-version concurrency control (MVCC) lets readers and writers work at the same time without blocking each other. An update does not overwrite a row. It writes a new version and marks the old one as replaced. Each reader uses a snapshot to decide which version is "its" version. The cost is that old versions stay behind until something cleans them up.

In this lab you work with a PostgreSQL-style MVCC store in under 400 lines of Python (`mvcc.py`). You will:

- trace snapshots, `xmin` and `xmax` through a concurrent update;
- apply the visibility rule by hand and check it against the code;
- see how two concurrent updates of one row are resolved under read committed and repeatable read;
- watch dead versions pile up, and see how one long-running transaction stops cleanup.

It follows [Multi-version concurrency control](../../lessons/19-mvcc/index.md).

```mermaid
flowchart LR
    V1["v1 alice=100, xmin 100, xmax 101"] -->|"replaced by"| V3["v3 alice=70, xmin 101, xmax none"]
    S1["snapshot of xid 102"] -.->|"sees"| V1
    S2["snapshot of xid 103"] -.->|"sees"| V3
```

Both versions exist at once. Which one you see depends only on your snapshot.

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/07-mvcc-from-scratch
python3 mvcc.py --help
python3 -m unittest test_mvcc.py
```

The tests should end with:

```text
Ran 13 tests in 0.001s

OK
```

The model, as implemented in `mvcc.py`:

| Concept | In the code |
| --- | --- |
| Transaction id (xid) | an increasing integer from 100, given at `BEGIN` |
| Commit log | `status[xid]`: in progress, committed or aborted |
| Row version | `key, value, xmin, xmax`. `xmin` created it; `xmax` deleted or replaced it |
| Snapshot | `xmin` (oldest running xid), `xmax` (next xid to be given out) and the list of xids running at that moment |
| Repeatable read | one snapshot, taken at the first statement |
| Read committed | a new snapshot for every statement |
| VACUUM | delete versions whose `xmax` committed before every running snapshot began |

Two simplifications differ from PostgreSQL as lesson 19 describes it. PostgreSQL gives a transaction an xid only at its first write, not at `BEGIN`. And its snapshot `xmax` is one past the highest finished xid, not the next xid to be handed out. Both rules treat every xid at or above `xmax` as not yet visible, so visibility comes out the same. Only the printed numbers differ: PostgreSQL would show xid 102's snapshot in step 1 as `101:101:`.

The **visibility rule** has two parts. A version is visible to your snapshot when:

1. its creator (`xmin`) is you, or committed and visible to the snapshot; and
2. it has no deleter (`xmax`), or the deleter is neither you nor committed and visible to the snapshot.

A transaction is "visible to a snapshot" when it committed and was not running when the snapshot was taken: its xid is below the snapshot's `xmax` and not in the running list.

## Steps

1. **Trace two snapshots.** A writer updates Alice's balance while a repeatable-read reader starts.

   ```bash
   python3 mvcc.py snapshots
   ```

   Expected output (real run):

   ```text
   step  who      action
   ----  -------  ----------------------------------------------------------------------------------
      1  xid 100  insert alice=100, bob=50; COMMIT
      2  xid 101  BEGIN; update alice = 70 (not committed yet)
      3  xid 102  BEGIN repeatable read; read alice -> 100   snap(xmin=101, xmax=103, running=[101])
      4  xid 101  COMMIT
      5  xid 102  read alice -> 100   (same snapshot as before)
      6  xid 103  BEGIN repeatable read; read alice -> 70   snap(xmin=102, xmax=104, running=[102])
   ```

   At step 3, xid 101 is running, so it goes into xid 102's snapshot as "running". At step 5, xid 101 has committed, but xid 102 still uses its old snapshot, which says 101 was running. So xid 102 still sees 100. xid 103 takes its snapshot after the commit and sees 70. The writer never blocked the reader, and the reader never blocked the writer.

2. **Read the heap and the visibility table.** The same command prints:

   ```text
   Heap after these steps (every version is still stored):
   version  key    value  xmin (creator)   xmax (deleter)
   -------  -----  -----  ---------------  ---------------
   v1       alice    100  100 (committed)  101 (committed)
   v2       bob       50  100 (committed)  -
   v3       alice     70  101 (committed)  -

   Visibility of each version to each snapshot:
   version       reader   visible  why
   ------------  -------  -------  --------------------------------------------------------------
   v1 alice=100  xid 102  yes      creator visible; deleter not (xid 101 was running at snapshot)
   v1 alice=100  xid 103  no       deleted by a visible xid (xid 101 committed)
   v2 bob=50     xid 102  yes      creator visible, never deleted
   v2 bob=50     xid 103  yes      creator visible, never deleted
   v3 alice=70   xid 102  no       creator not visible (xid 101 was running at snapshot)
   v3 alice=70   xid 103  yes      creator visible, never deleted
   ```

   The update wrote `xmax = 101` on v1 and added v3 with `xmin = 101`. Apply the two-part rule to each row yourself before reading the `why` column. For every key, each snapshot sees exactly one version.

3. **Two writers, one row, under repeatable read.** Both transactions read `stock = 10` and try to write `stock - 1`.

   ```bash
   python3 mvcc.py conflict
   ```

   ```text
   Two transactions both decrement stock (starts at 10). Level: repeatable-read

   step  who      action
   ----  -------  ---------------------------------------------------------------------------
      1  xid 101  read stock -> 10
      2  xid 102  read stock -> 10
      3  xid 101  update stock = 9
      4  xid 102  update blocked: row stock is being changed by xid 101; wait for it
      5  xid 101  COMMIT
      6  xid 102  ERROR could not serialize: stock was changed by xid 101 after this snapshot
      7  xid 102  ROLLBACK (the application must retry the whole transaction)

   Final stock: 9
   ```

   MVCC removes reader-writer blocking, not writer-writer conflicts. At step 4, the version xid 102 wants to replace already has `xmax = 101` from a running transaction, so xid 102 must wait. Once 101 commits, xid 102's snapshot is out of date for this row. Repeatable read cannot silently update a version it cannot see, so it raises an error. PostgreSQL behaves this way and reports SQLSTATE `40001`.

4. **The same conflict under read committed.**

   ```bash
   python3 mvcc.py conflict --level read-committed
   ```

   ```text
      4  xid 102  update blocked: row stock is being changed by xid 101; wait for it
      5  xid 101  COMMIT
      6  xid 102  retry: read stock -> 9, update stock = 8
      7  xid 102  COMMIT

   Final stock: 8
   ```

   Read committed takes a fresh snapshot per statement, so after the wait xid 102 sees 9 and writes 8. In this demo, the script re-reads and re-applies the decrement after the wait. That matches `UPDATE stock SET n = n - 1`, which PostgreSQL re-evaluates against the newest row version after the lock is released.

5. **Cleanup that keeps up.** Run 4,000 one-row update transactions on 10 hot rows, with VACUUM every 300 transactions.

   ```bash
   python3 mvcc.py bloat
   ```

   ```text
   4000 update transactions on 10 hot rows, VACUUM every 300 transactions.

   txns  versions  live  dead  removable now  removed so far  horizon  versions read per lookup
   ----  --------  ----  ----  -------------  --------------  -------  ------------------------
    500       210    10   200            200             300      602  21.0
   1000       110    10   100            100             900     1103  11.0
   1500        10    10     0              0            1500     1604  1.0
   2000       210    10   200            200            1800     2105  21.0
   2500       110    10   100            100            2400     2606  11.0
   3000        10    10     0              0            3000     3107  1.0
   3500       210    10   200            200            3300     3608  21.0
   4000       110    10   100            100            3900     4109  11.0
   ```

   Every update leaves one dead version. The **horizon** is the oldest xid that any running transaction might still need. Versions deleted by a committed xid below the horizon are invisible to everyone and can be removed. Between vacuums, dead versions grow to at most 300, and a lookup reads up to 30 versions of a key to find the one it can see. That last column is the read cost of bloat.

## Break it

1. **A long-running transaction.** Keep one repeatable-read transaction open during the whole run, as a forgotten `BEGIN` in a console session or a long report would.

   ```bash
   python3 mvcc.py bloat --long-reader
   ```

   ```text
   txns  versions  live  dead  removable now  removed so far  horizon  versions read per lookup
   ----  --------  ----  ----  -------------  --------------  -------  ------------------------
    500       510    10   500              0               0      101  51.0
   1000      1010    10  1000              0               0      101  101.0
   ...
   4000      4010    10  4000              0               0      101  401.0

   The reader still sees row0 = 0 from its snapshot. It now commits.
   VACUUM after the reader ends: removed 4000 versions, 10 remain (horizon now 4110).
   ```

   VACUUM still runs every 300 transactions but removes nothing. The horizon is stuck at 101, the reader's xid, because that snapshot might still need any of these versions. The table grows by one version per update, and every lookup gets slower. The moment the reader ends, all 4,000 are removable at once. In production, a transaction left open for hours causes exactly this.

2. **No cleanup at all.**

   ```bash
   python3 mvcc.py bloat --vacuum-every 0
   ```

   ```text
   4000 update transactions on 10 hot rows, no VACUUM.

   txns  versions  live  dead  removable now  removed so far  horizon  versions read per lookup
   ----  --------  ----  ----  -------------  --------------  -------  ------------------------
    500       510    10   500            500               0      602  51.0
   ...
   4000      4010    10  4000           4000               0     4109  401.0
   ```

   The storage and read cost are the same as in break 1, but now every dead version *could* be removed. The difference matters when you investigate bloat: "removable now" tells you whether the problem is that cleanup is not running (here) or that something is holding the horizon back (break 1).

3. **Drop the running list from the snapshot.** A tempting shortcut is "visible if xid is below the snapshot's `xmax` and committed", checking the commit log at read time.

   ```bash
   python3 mvcc.py snapshots --bug ignore-running
   ```

   ```text
      3  xid 102  BEGIN repeatable read; read alice -> 100   snap(xmin=101, xmax=103, running=[101])
      4  xid 101  COMMIT
      5  xid 102  read alice -> 70   (same snapshot as before)
   ```

   xid 101 is below xid 102's `xmax`, and by step 5 it has committed, so the buggy rule shows its update. The same transaction now reads 100 and then 70: a non-repeatable read at the repeatable-read level. The running list exists for this case: a transaction that started before you but commits after your snapshot.

## Questions

1. In step 2, which versions could VACUUM remove right after step 6, while xid 102 and xid 103 are still open? Which after both commit?
2. Why does the snapshot need both `xmax` and the running list? What would go wrong with only the running list?
3. In break 1, the reader only read `row0`. Why can VACUUM not remove old versions of `row1` to `row9` either?
4. Read committed avoided the error in step 4. Is it always safe to "re-read and re-apply"? Give a case where it is wrong.
5. Each update here writes a full new version. What does that cost for a row with a 2 KB text column when only an integer column changes? How do real engines reduce it?

## Solution notes

1. While xid 102 is open, the horizon is 101 (xid 102's snapshot has 101 running), so nothing can be removed: v1 is still visible to xid 102. After both commit, v1 has `xmax = 101`, committed and below the new horizon, so it can be removed. v2 and v3 are live.
2. The running list covers transactions that started before the snapshot but had not finished. `xmax` covers transactions that started after it; those are not in the list because they did not exist yet. Without `xmax`, any transaction that starts and commits after your snapshot would look committed and visible.
3. The horizon is one number for the whole database: "the oldest snapshot still running". The store does not track which rows a snapshot will read, so it must assume the reader could read any row. PostgreSQL works the same way, which is why one long transaction causes bloat in every table of its database.
4. It is safe for self-contained updates such as `n = n - 1`. It is wrong when the decision came from an earlier read. Example: read `stock = 1`, decide "enough stock, sell it", then the update waits while someone else buys the last item. Re-applying `n = n - 1` gives `-1`. Put the condition in the update (`WHERE n >= 1`) or use `SELECT ... FOR UPDATE`.
5. Each update copies about 2 KB to change 4 bytes, and the old copy stays until VACUUM. Engines reduce this by storing large values out of line, so the new version only points to the same large value. PostgreSQL does this with TOAST: an unchanged value that is already stored out of line is not copied again. A 2 KB value sits near the TOAST threshold (lesson 25), so it may stay inline and still be copied. HOT updates (lesson 19) save the index writes, not the row copy. Some engines instead update in place and keep old values in an undo log, which moves the cost from the table to the log.
