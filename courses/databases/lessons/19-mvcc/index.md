---
title: "Multi-version concurrency control"
slug: "19-mvcc"
number: 19
module: "transactions"
summary: "Row versions, snapshots and visibility rules let readers and writers work without blocking each other, at the price of old versions that vacuum must clean up."
objectives:
  - "Explain how MVCC lets readers and writers not block each other"
  - "Apply snapshot visibility rules using xmin, xmax and a snapshot"
  - "Explain why old versions need cleanup and what holds cleanup back"
prerequisites: ["17-isolation-levels-and-anomalies"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Concurrency Control (MVCC)"
    url: "https://www.postgresql.org/docs/current/mvcc.html"
  - title: "PostgreSQL documentation: System Columns"
    url: "https://www.postgresql.org/docs/current/ddl-system-columns.html"
  - title: "PostgreSQL documentation: Routine Vacuuming"
    url: "https://www.postgresql.org/docs/current/routine-vacuuming.html"
  - title: "PostgreSQL documentation: System Information Functions (snapshots)"
    url: "https://www.postgresql.org/docs/current/functions-info.html"
  - title: "MySQL Reference Manual: InnoDB Multi-Versioning"
    url: "https://dev.mysql.com/doc/refman/8.0/en/innodb-multi-versioning.html"
---

## Why this matters

A finance team runs a month-end report. It scans 40 million ledger rows and takes 90 seconds. During those 90 seconds the payments service keeps writing, about 800 updates per second.

With a database that only uses locks, the two workloads fight. If the report takes shared locks on rows as it reads them and holds them to the end, every payment that touches a scanned row waits up to 90 seconds. That is 72,000 delayed payments. If the report reads without locks, it sees some rows before a payment and some after, and the totals do not balance.

**Multi-version concurrency control** (MVCC) removes the fight. Instead of overwriting a row, a write creates a new **version** of it. A reader picks the versions that match a consistent moment in time, its **snapshot**, and ignores the rest. The report sees the ledger exactly as it was when it started. The payments service never waits for the report, and the report never waits for payments. PostgreSQL, MySQL InnoDB, Oracle and SQL Server's snapshot modes all use some form of MVCC.

There is a cost. Old versions pile up and must be removed once no snapshot needs them. In PostgreSQL that job belongs to **vacuum**. When vacuum falls behind, or something stops it from removing versions, tables bloat and queries slow down. This lesson explains how versions and snapshots work in PostgreSQL, general enough to apply elsewhere, and why cleanup is unavoidable.

## Mental model

Think of a row as a stack of dated copies. Each copy is stamped with *who created it* and, once replaced or deleted, *who ended it*. A snapshot is a list of which transactions had finished when you took it. To read, walk the stack and pick the one copy whose creator is in your "finished" list and whose ender is not.

```mermaid
flowchart LR
    V1["v1 balance 100, made by 100, ended by 101"] --> V2["v2 balance 70, made by 101, ended by 103"]
    V2 --> V3["v3 balance 50, made by 103, still current"]
    S1{"Old snapshot: 100 done, 101 running"} -.->|sees| V1
    S2{"New snapshot: 101 done, 103 running"} -.->|sees| V2
```

Notice that two readers looking at the same row at the same instant can see different versions, and both are correct for their snapshot. Notice also that `v3` is invisible to both, because its creator, transaction 103, had not committed when either snapshot was taken.

The rest follows from this picture:

- Readers never block writers, because writers add a version instead of changing the one being read.
- Writers still conflict with writers on the same row, because only one can create the next version.
- Ended versions stay on disk until no snapshot could still pick them.

## Row versions in PostgreSQL

### Transaction IDs

Every transaction that writes gets a **transaction ID** (xid), a 32-bit counter that grows as transactions start. Read-only transactions do not consume one. You can see the current one with `SELECT pg_current_xact_id();` (PostgreSQL 13 and later; older versions use `txid_current()`).

### Header fields

Each stored row version, which PostgreSQL calls a **tuple**, carries hidden system columns. You can select them:

```sql
SELECT xmin, xmax, ctid, id, balance FROM accounts WHERE id = 1;
```

| Column | Meaning |
|---|---|
| `xmin` | The xid of the transaction that created this version |
| `xmax` | The xid of the transaction that deleted or replaced it, or 0 if none; also used to record a row lock |
| `ctid` | The physical location (page, slot) of this version |

The three write operations map onto these fields:

- **INSERT** writes a new tuple with `xmin` set to the inserting xid and `xmax` = 0.
- **DELETE** does not remove anything. It sets `xmax` on the current tuple to the deleting xid.
- **UPDATE** is a delete plus an insert. It sets `xmax` on the old tuple, writes a new tuple with a fresh `xmin`, and points the old tuple's `ctid` at the new one, forming a version chain.

So an `UPDATE` in PostgreSQL always writes a whole new row version, even if you change one integer column. That is a deliberate design choice, and it is why update-heavy tables need cleanup.

Row locks from `SELECT ... FOR UPDATE` are also recorded in the tuple header, using `xmax` plus flag bits. That is why PostgreSQL can lock millions of rows without running out of lock memory, and also why locking rows writes to the data pages.

### Commit status lives elsewhere

A tuple header says *which* transaction created it, not whether that transaction committed. Commit status lives in a separate structure, the **commit log** (`pg_xact`), with two bits per transaction: in progress, committed, aborted or sub-committed. The first reader to check a tuple's status sets **hint bits** on the tuple so later readers can skip the lookup. One surprise follows: a plain `SELECT` can dirty pages and cause writes, because it sets hint bits.

## Snapshots and visibility

### What a snapshot contains

A **snapshot** records which transactions had finished at one moment. In PostgreSQL it has three parts, visible with `SELECT pg_current_snapshot();`, which prints them as `xmin:xmax:xip_list`, for example `103:104:103`.

- **xmin**: the oldest xid still running. Every xid below it had already committed or aborted.
- **xmax**: one past the highest xid that had finished. Every xid at or above it had not finished, and is treated as running.
- **xip**: the list of xids between xmin and xmax that were still running.

A transaction "is visible to the snapshot" if it is below xmax, not in the xip list, and the commit log says it committed.

### The rule

A tuple is visible to a snapshot when both of these hold:

1. Its `xmin` transaction is visible to the snapshot (committed before the snapshot), or is your own transaction.
2. Its `xmax` is 0, or its `xmax` transaction aborted, or its `xmax` transaction is *not* visible to the snapshot.

```mermaid
flowchart TD
    A{"Creator xmin committed before snapshot?"} -->|no| N["Invisible"]
    A -->|yes| B{"xmax set?"}
    B -->|no| Y["Visible"]
    B -->|yes| C{"Ender xmax committed before snapshot?"}
    C -->|yes| N
    C -->|"no: running or aborted"| Y
```

Notice that an aborted transaction needs no cleanup to become invisible. Its tuples fail the first test forever, and its deletions fail the third. That is why rollback in PostgreSQL is nearly instant: it only flips the transaction's status in the commit log.

The rule fits in a few lines of Python. This sketch ignores details such as hint bits, subtransactions, command IDs within one transaction and row-lock-only `xmax` values:

```python
from dataclasses import dataclass
from typing import Optional

@dataclass(frozen=True)
class Snapshot:
    xmin: int          # every xid below this had finished when the snapshot was taken
    xmax: int          # every xid at or above this had not finished yet
    xip: frozenset     # xids between xmin and xmax still running at snapshot time

def committed_before(xid: int, snap: Snapshot, status: dict) -> bool:
    """Did xid commit before this snapshot was taken?"""
    if xid >= snap.xmax or xid in snap.xip:
        return False
    return status.get(xid) == "committed"

def visible(row_xmin: int, row_xmax: Optional[int], snap: Snapshot, status: dict) -> bool:
    if not committed_before(row_xmin, snap, status):
        return False                       # creator not visible yet
    if row_xmax is None:
        return True                        # never deleted or replaced
    return not committed_before(row_xmax, snap, status)  # ender not visible yet

status = {100: "committed", 101: "committed", 102: "aborted", 103: "in progress"}
snap = Snapshot(xmin=103, xmax=104, xip=frozenset({103}))
for name, xmin, xmax in [("v1", 100, 101), ("v2", 101, 103), ("v3", 103, None), ("v4", 102, None)]:
    print(name, visible(xmin, xmax, snap, status))
# v1 False   (replaced by 101, which committed)
# v2 True    (made by 101; 103 has not committed)
# v3 False   (made by 103, still running)
# v4 False   (made by 102, which aborted)
```

### Watching two snapshots

The animation runs the same table against two snapshots: an old one, taken while transaction 101 was still running, and a newer one, taken while 103 was running.

```anim
{
  "type": "table",
  "title": "Row versions of account 1 and what each snapshot sees",
  "columns": ["version", "balance", "xmin", "xmax", "old snapshot", "new snapshot"],
  "frames": [
    { "rows": [["v1", "100", "100", "0", "visible", "-"]], "highlight": [[0, 4]], "caption": "Transaction 100 inserts the row with balance 100 and commits." },
    { "rows": [["v1", "100", "100", "101", "visible", "-"], ["v2", "70", "101", "0", "invisible", "-"]], "highlight": [[0, 3], [1, 4]], "caption": "101 updates: v1 gets xmax 101, v2 is new. The old snapshot ignores 101." },
    { "rows": [["v1", "100", "100", "101", "visible", "invisible"], ["v2", "70", "101", "0", "invisible", "visible"]], "highlight": [[0, 5], [1, 5]], "caption": "101 commits. A new snapshot sees v2; the old one still sees v1." },
    { "rows": [["v1", "100", "100", "101", "visible", "invisible"], ["v2", "70", "101", "103", "invisible", "visible"], ["v3", "50", "103", "0", "invisible", "invisible"]], "highlight": [[1, 3], [2, 5]], "caption": "103 updates again but has not committed, so v3 is invisible to both." },
    { "rows": [["v1", "100", "100", "101", "visible", "invisible"], ["v2", "70", "101", "103", "invisible", "visible"], ["v3", "50", "103", "0", "invisible", "invisible"], ["v4", "20", "102", "0", "invisible", "invisible"]], "highlightRows": [3], "caption": "A version written by aborted 102 is invisible to every snapshot, forever." }
  ]
}
```

Notice that each snapshot sees exactly one version of the row, and that the answer never changes for a given snapshot. That stability is what makes the month-end report consistent.

### When snapshots are taken

The isolation level decides how often a transaction takes a new snapshot:

- **READ COMMITTED** takes a new snapshot at the start of every statement. Two statements in one transaction can see different data.
- **REPEATABLE READ** and **SERIALIZABLE** take one snapshot at the first statement and keep it for the whole transaction.

Lesson 17's behaviours fall out of this. Under REPEATABLE READ, if you try to update a row whose current version was created by a transaction your snapshot cannot see, PostgreSQL cannot apply your change to the version you read, so it raises a serialization failure.

## Writers still conflict

MVCC makes reads cheap. It does not make concurrent writes to the same row free. Only one transaction can set `xmax` on the current version. When T2 tries to update a row whose `xmax` is held by running T1, T2 waits for T1 to finish, exactly like a row lock. Then:

- If T1 aborted, T2 proceeds on the original version.
- If T1 committed, at READ COMMITTED T2 follows the version chain to the newest version, re-checks its `WHERE` clause and updates that. At REPEATABLE READ or SERIALIZABLE, T2 fails with `could not serialize access due to concurrent update`.

```mermaid
sequenceDiagram
    participant R as Reader
    participant T1 as Writer T1
    participant T2 as Writer T2
    T1->>T1: UPDATE row 1, sets xmax on v1
    R->>R: SELECT row 1, sees v1, no wait
    T2->>T2: UPDATE row 1, waits for T1
    T1->>T1: COMMIT
    T2->>T2: READ COMMITTED: update newest version
```

Notice that the reader never waited for T1, while T2 did. MVCC removes read-write blocking, not write-write blocking.

## Cleanup: vacuum and its enemies

### Why cleanup is needed

Every `UPDATE` and `DELETE` leaves a version behind. Once the transaction that ended it has committed and no running snapshot can still see it, that version is **dead**: no reader will ever pick it again. Dead versions still take space in the table's pages and in every index that points at them. A table updated 1,000 times per second creates 3.6 million dead versions per hour.

**VACUUM** finds dead versions and makes their space reusable for new rows. It also removes index entries that point to them, records pages that hold only visible-to-all rows in the **visibility map** (which lets index-only scans skip the heap), and **freezes** old tuples. Plain `VACUUM` runs alongside normal reads and writes. It usually does not shrink the table file; it frees space inside it. `VACUUM FULL` rewrites the table compactly but holds an `ACCESS EXCLUSIVE` lock while it does, blocking all access.

PostgreSQL runs **autovacuum** in the background. By default it vacuums a table once its dead tuples exceed 50 plus 20% of its row count (`autovacuum_vacuum_threshold` and `autovacuum_vacuum_scale_factor`). Large, busy tables often need a smaller scale factor so vacuum runs more often in smaller pieces.

### The horizon

Vacuum may only remove versions that are dead to *every* snapshot. The oldest snapshot still in use sets a **horizon**: versions ended after it must stay. Anything that holds an old snapshot or an old xid holds the horizon back for every table in its database, and replication slots and standby feedback hold it back for the whole cluster:

- A long-running query or transaction, including a session left **idle in transaction**.
- A replication slot that has not caught up, or a standby with `hot_standby_feedback` enabled that runs long queries.
- A forgotten prepared transaction from two-phase commit.

```anim
{
  "type": "bars",
  "title": "Dead versions in a hot table (illustrative)",
  "unit": "million dead versions",
  "frames": [
    { "bars": [{ "label": "0 h", "value": 0.1 }], "caption": "Autovacuum keeps dead versions near zero under 2,000 updates per second." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }], "highlight": ["1 h"], "caption": "A session is left idle in transaction; vacuum can remove nothing newer." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }, { "label": "2 h", "value": 14.4 }, { "label": "3 h", "value": 21.6 }], "highlight": ["3 h"], "caption": "After three hours, 21.6 million dead versions are pinned." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }, { "label": "2 h", "value": 14.4 }, { "label": "3 h", "value": 21.6 }, { "label": "after vacuum", "value": 0.1 }], "highlight": ["after vacuum"], "caption": "The session ends and vacuum frees the space, but the file stays large." }
  ]
}
```

Notice that vacuum was running the whole time. It was not slow; it was forbidden from removing anything newer than the idle session's snapshot.

### Freezing and transaction ID wraparound

Xids are 32 bits, so the counter wraps after about 4 billion transactions. PostgreSQL compares xids in a circle: about 2 billion are "in the past" and 2 billion "in the future" relative to the current one. A tuple with an xmin older than that window would suddenly appear to be from the future, and therefore invisible.

To prevent this, vacuum **freezes** tuples old enough to be visible to everyone, marking them as committed in the distant past regardless of xid. Autovacuum forces an anti-wraparound vacuum on any table whose oldest unfrozen xid is more than `autovacuum_freeze_max_age` (default 200 million) transactions old, even if autovacuum is otherwise disabled. If freezing still falls far enough behind, PostgreSQL stops assigning new xids, which means refusing writes, until a vacuum catches up. Long-held horizons block freezing as well as cleanup, which is why they are dangerous.

### HOT updates

Updating a row normally adds an index entry in every index on the table, pointing to the new version. PostgreSQL avoids this with **heap-only tuple** (HOT) updates: if no indexed column changed and the new version fits on the same page, the index keeps pointing to the old tuple, which redirects to the new one. Leaving free space in pages with a lower `fillfactor` makes HOT updates more likely on update-heavy tables.

### Other designs

Not every engine keeps old versions in the table.

| Engine | Where old versions live | Cleanup | Typical symptom when it falls behind |
|---|---|---|---|
| PostgreSQL | In the table heap, next to current versions | Vacuum, autovacuum | Table and index bloat |
| MySQL InnoDB | Updated in place; old versions rebuilt from the undo log | Purge threads | Growing undo log and history list length |
| Oracle | Updated in place; old versions in undo segments | Undo retention | "Snapshot too old" errors for long queries |

Undo-based designs keep the table compact and make updates cheaper, but long readers must walk back through undo to rebuild old versions, and rollback has to undo the change. PostgreSQL's design makes rollback instant and reads of old versions direct, at the price of vacuum.

## Worked example

An orders table holds 5 million live rows of about 200 bytes each, about 1 GB. The order service updates 2,000 rows per second, mostly status changes. Assumptions are illustrative.

**Step 1: steady state.** Autovacuum's trigger is 50 + 0.2 × 5,000,000 = 1,000,050 dead tuples. At 2,000 dead versions per second, that threshold is reached about every 500 seconds, roughly every 8 minutes. Between runs, up to about 1 million dead versions (about 200 MB) accumulate. That is about 20% overhead, which is tolerable, but lowering `autovacuum_vacuum_scale_factor` to 0.02 for this table would trigger vacuum at about 100,000 dead tuples, every 50 seconds, with about 20 MB of dead rows.

**Step 2: the incident.** A developer opens a `psql` session, runs `BEGIN; SELECT ...` on production, and goes home. The session is idle in transaction with an xid snapshot from 6 p.m.

**Step 3: compute the damage.** Vacuum cannot remove versions ended after 6 p.m. After 3 hours: 2,000 × 3 × 3,600 = 21.6 million dead versions, about 4.3 GB at 200 bytes each. The table has grown from 1 GB to over 5 GB. Index scans now visit pages full of dead versions, and the cache holds far less live data.

**Step 4: find it.** `pg_stat_activity` shows the session with `state = 'idle in transaction'` and an old `xact_start`. `pg_stat_user_tables` shows `n_dead_tup` climbing.

**Step 5: fix and prevent.** End the session with `pg_terminate_backend(pid)`. The next vacuum frees the space for reuse, but the file stays at 5 GB until rewritten (`VACUUM FULL` during a maintenance window, or an online rebuild tool). Set `idle_in_transaction_session_timeout` to, say, 5 minutes so this cannot recur, and alert on the age of the oldest transaction.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| MVCC with versions in the table (PostgreSQL) | Instant rollback, readers never block writers | Vacuum required; bloat when it falls behind | General OLTP with steady cleanup |
| MVCC with undo log (InnoDB, Oracle) | Compact tables, cheaper in-place updates | Long readers walk undo; purge lag | Update-heavy tables with short transactions |
| Locking without versions | No cleanup; simple storage | Readers and writers block each other | Rare today; some embedded engines |
| Lower autovacuum scale factor | Smaller, more frequent vacuum runs | More background I/O | Large tables with steady updates |
| Lower fillfactor | More HOT updates, fewer index writes | Larger table | Tables with frequent updates to unindexed columns |

Failure modes to plan for:

- **Bloat from a held horizon.** Idle-in-transaction sessions, stuck replication slots and long reports stop vacuum from freeing anything.
- **Autovacuum too slow for the write rate.** Dead tuples grow even with no blocker; raise its throughput or lower the scale factor.
- **Wraparound protection.** Freezing falls behind and PostgreSQL forces aggressive vacuums, then refuses new xids.
- **Write amplification.** Updating one column of a wide row writes a full new version plus index entries when HOT does not apply.

## Common mistakes

- **Thinking UPDATE changes the row in place:** in PostgreSQL every update writes a new version. Expect cleanup work proportional to your update rate.
- **Turning off autovacuum on a busy table:** dead tuples and wraparound risk grow without limit. Tune it to run more often, never off.
- **Leaving sessions idle in transaction:** one forgotten `BEGIN` holds back cleanup for every table in that database. Set `idle_in_transaction_session_timeout`.
- **Running `VACUUM FULL` to fix bloat during business hours:** it blocks all access to the table. Use plain vacuum for reuse, and rebuild only in a window or with an online tool.
- **Assuming MVCC prevents all conflicts:** it removes read-write blocking only. Concurrent writes to one row still wait or fail.

## In an interview

It comes up as "Why don't reads block writes in Postgres?" or "What is vacuum and why does it exist?"

A strong answer explains that writes create new row versions stamped with creator and ender xids, that a snapshot lists which transactions had finished, and that visibility combines the two. It notes that writers still conflict on the same row, that dead versions need cleanup, and names what holds cleanup back: long transactions, idle-in-transaction sessions and lagging replication slots. Mentioning undo-log designs as the alternative shows breadth.

Likely follow-ups:

- **"Why is rollback cheap in PostgreSQL?"** Rollback only marks the xid as aborted in the commit log. Its tuples become invisible by the visibility rule, and vacuum removes them later.
- **"What is transaction ID wraparound?"** Xids are 32-bit and compared in a circle; vacuum must freeze old tuples before they fall out of the 2-billion window, or PostgreSQL stops accepting writes.
- **"How do you spot bloat?"** Rising `n_dead_tup`, tables much larger than their live data, and old `xact_start` values in `pg_stat_activity`.

## Practice

1. A snapshot is `200:205:202,204`. Transactions 200, 201 and 203 have committed. A tuple has `xmin = 201` and `xmax = 203`. Is it visible? What about a tuple with `xmin = 203` and `xmax = 0`?

> [!TIP]
> **Answer:** 201 is below xmax, not in the xip list, and committed, so the creator is visible. 203 is also below 205, not in the list, and committed, so the ender is visible too. The first tuple is invisible: it was already replaced. The second tuple was created by 203, which is visible, and has no ender, so it is visible.

2. A table receives 500 updates per second. A replication slot for a decommissioned replica stopped advancing 12 hours ago. Estimate how many dead versions are pinned.

> [!TIP]
> **Answer:** 500 × 12 × 3,600 = 21.6 million dead versions that vacuum cannot remove. Drop the unused slot, and alert on slot lag in future.

3. Why does a plain `SELECT` sometimes cause disk writes in PostgreSQL?

> [!TIP]
> **Answer:** The first reader to check a tuple's commit status sets hint bits in the tuple header, which dirties the page. Those pages are later written out.

## Recap

- MVCC keeps several versions of a row so readers and writers do not block each other.
- In PostgreSQL each tuple has `xmin` (creator) and `xmax` (ender); an `UPDATE` writes a new version.
- A snapshot (xmin, xmax, in-progress list) says which transactions had finished.
- A version is visible if its creator is visible to the snapshot and its ender is not.
- READ COMMITTED takes a snapshot per statement; REPEATABLE READ and SERIALIZABLE take one per transaction.
- Writers to the same row still wait or fail; MVCC only removes read-write blocking.
- Vacuum removes dead versions, maintains the visibility map and freezes xids; long transactions block it.

## Further reading

- [PostgreSQL documentation: Concurrency Control](https://www.postgresql.org/docs/current/mvcc.html): the MVCC chapter, from snapshots to isolation and locking.
- [PostgreSQL documentation: System Columns](https://www.postgresql.org/docs/current/ddl-system-columns.html): what `xmin`, `xmax` and `ctid` mean.
- [PostgreSQL documentation: Routine Vacuuming](https://www.postgresql.org/docs/current/routine-vacuuming.html): dead tuples, the visibility map, freezing and wraparound.
- [PostgreSQL documentation: System Information Functions](https://www.postgresql.org/docs/current/functions-info.html): `pg_current_snapshot` and the snapshot format.
- [MySQL Reference Manual: InnoDB Multi-Versioning](https://dev.mysql.com/doc/refman/8.0/en/innodb-multi-versioning.html): the undo-log approach to MVCC and purge.
