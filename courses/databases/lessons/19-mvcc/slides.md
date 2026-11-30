---
title: "Multi-version concurrency control"
subtitle: "Module 4: Transactions and concurrency"
---

<!-- layout: title -->
# Multi-version concurrency control
Many versions of a row, one consistent view per reader.

???
This lesson explains why reads and writes in PostgreSQL do not block each other. We look at row versions, snapshots, the visibility rule, and the cleanup that all of this needs.

---

<!-- layout: numbers -->
# A report versus the payments service
- **90 s** month-end report over 40 million rows
- **800 updates/s** from payments meanwhile
- **72,000** payments delayed if the report holds read locks
- **0** delayed with MVCC

???
With locks alone, a long report either blocks writers or reads an inconsistent mix of before and after. MVCC lets the report read a consistent snapshot while payments keep writing, and neither waits for the other.

---

<!-- layout: diagram -->
# A row is a stack of dated copies
```mermaid
flowchart LR
    V1["v1: made by 100, ended by 101"] --> V2["v2: made by 101, ended by 103"]
    V2 --> V3["v3: made by 103"]
    S1{"Old snapshot"} -.-> V1
    S2{"New snapshot"} -.-> V2
```
Each reader picks the one version its snapshot allows.

???
Each version records who created it and who ended it. A reader with an older snapshot still sees v1, a newer reader sees v2, and nobody sees v3 until transaction 103 commits. Both readers are correct at the same instant.

---

<!-- layout: bullets -->
# Tuple header fields in PostgreSQL
- `xmin`: transaction that **created** this version
- `xmax`: transaction that **deleted or replaced** it, or 0
- `ctid`: physical location; old version points to new
- Commit status lives separately in the **commit log**

???
You can select these system columns yourself. A delete only sets xmax. An update sets xmax on the old version and writes a whole new version. Whether those transactions committed is looked up in the commit log, pg_xact.

---

<!-- layout: compare -->
# What each write does
## INSERT and DELETE
- INSERT: new tuple, xmin = me, xmax = 0
- DELETE: set xmax = me on current tuple
- Nothing is removed yet
## UPDATE
- Set xmax = me on the old tuple
- Write a full new tuple, xmin = me
- Chain old to new through ctid

???
An update in PostgreSQL is a delete plus an insert, even if you change one integer. That design is why update-heavy tables create many dead versions that need cleanup later.

---

<!-- layout: section -->
# Snapshots and visibility
Which version does a reader see?

???
Now the rule that picks one version per reader. It needs only the version's two stamps and the reader's snapshot.

---

<!-- layout: bullets -->
# A snapshot is three numbers and a list
- **xmin**: oldest xid still running
- **xmax**: one past the highest finished xid
- **xip**: xids in between still running
- Example: `pg_current_snapshot()` returns `103:104:103`

???
Anything below xmin had finished. Anything at or above xmax had not. Between the two, the in-progress list says who was still running. A transaction is visible to the snapshot if it finished in time and the commit log says it committed.

---

<!-- layout: diagram -->
# The visibility rule
```mermaid
flowchart TD
    A{"Creator visible?"} -->|no| N["Invisible"]
    A -->|yes| B{"Ender set?"}
    B -->|no| Y["Visible"]
    B -->|yes| C{"Ender visible?"}
    C -->|yes| N
    C -->|no| Y
```
Aborted transactions are never visible, so rollback is instant.

???
A version is visible when its creator committed before the snapshot, and its ender either does not exist or had not committed before the snapshot. Rollback just marks the transaction aborted in the commit log, and its versions fail this test forever.

---

<!-- layout: anim -->
# Two snapshots, one row

```anim
{
  "type": "table",
  "title": "Versions of account 1",
  "columns": ["version", "balance", "xmin", "xmax", "old snap", "new snap"],
  "frames": [
    { "rows": [["v1", "100", "100", "0", "visible", "-"]], "caption": "100 inserts balance 100 and commits." },
    { "rows": [["v1", "100", "100", "101", "visible", "-"], ["v2", "70", "101", "0", "invisible", "-"]], "highlight": [[1, 4]], "caption": "101 updates; the old snapshot ignores it." },
    { "rows": [["v1", "100", "100", "101", "visible", "invisible"], ["v2", "70", "101", "0", "invisible", "visible"]], "highlight": [[0, 5], [1, 5]], "caption": "101 commits; a new snapshot sees v2." },
    { "rows": [["v1", "100", "100", "101", "visible", "invisible"], ["v2", "70", "101", "103", "invisible", "visible"], ["v3", "50", "103", "0", "invisible", "invisible"]], "highlightRows": [2], "caption": "Uncommitted 103's version is invisible to both." }
  ]
}
```

Each snapshot sees exactly one version, and its answer never changes.

???
Transaction one hundred inserts the row. One hundred and one updates it, and the old snapshot keeps seeing v1. After one hundred and one commits, a newer snapshot sees v2. When one hundred and three updates again without committing, v3 is invisible to both.

---

<!-- layout: bullets -->
# When snapshots are taken
- **READ COMMITTED**: new snapshot every statement
- **REPEATABLE READ** and **SERIALIZABLE**: one per transaction
- Writers to the **same row** still wait for each other
- MVCC removes read-write blocking only

???
The isolation level decides how often you take a snapshot, which explains the behaviours from lesson 17. MVCC does not remove write-write conflicts. Only one transaction can end the current version, so a second writer waits, then either follows the chain or fails.

---

<!-- layout: section -->
# Cleanup
Old versions do not delete themselves.

???
Every update and delete leaves a version behind. Once no snapshot can see it, it is dead, but it still takes space.

---

<!-- layout: bullets -->
# What vacuum does
- Frees space held by **dead** versions for reuse
- Removes index entries that point to them
- Updates the **visibility map** for index-only scans
- **Freezes** old tuples to prevent xid wraparound

???
Vacuum runs alongside normal traffic. It usually does not shrink the file; it makes space inside it reusable. Autovacuum runs it in the background once dead tuples pass fifty plus twenty percent of the table by default.

---

<!-- layout: anim -->
# One idle session pins everything

```anim
{
  "type": "bars",
  "title": "Dead versions at 2,000 updates/s (illustrative)",
  "unit": "million",
  "frames": [
    { "bars": [{ "label": "0 h", "value": 0.1 }], "caption": "Autovacuum keeps up." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }], "caption": "A session sits idle in transaction." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }, { "label": "3 h", "value": 21.6 }], "highlight": ["3 h"], "caption": "21.6 million dead versions are pinned." },
    { "bars": [{ "label": "0 h", "value": 0.1 }, { "label": "1 h", "value": 7.2 }, { "label": "3 h", "value": 21.6 }, { "label": "session ends", "value": 0.1 }], "highlight": ["session ends"], "caption": "Vacuum frees the space; the file stays large." }
  ]
}
```

Vacuum was running; the old snapshot forbade it to remove anything.

???
At two thousand updates a second, each hour adds seven point two million dead versions. A forgotten open transaction holds back the horizon, so after three hours more than twenty million are pinned. When the session ends, vacuum frees the space for reuse, but the table file stays big.

---

<!-- layout: bullets -->
# What holds the horizon back
- Long queries and **idle in transaction** sessions
- Replication slots that stopped advancing
- Standby queries with `hot_standby_feedback`
- Forgotten prepared transactions

???
Vacuum can only remove versions dead to every snapshot. Anything that keeps an old snapshot or xid alive holds cleanup back for every table in its database, or the whole cluster for slots and standby feedback. Set idle_in_transaction_session_timeout and alert on the oldest transaction age and slot lag.

---

<!-- layout: compare -->
# Versions in the table versus undo
## PostgreSQL
- Old versions in the table
- Rollback is instant
- Needs vacuum; risk of bloat
## InnoDB and Oracle
- Update in place, old versions in undo
- Compact tables
- Long readers walk undo; purge lag

???
Both are MVCC. PostgreSQL keeps versions next to current rows, so rollback is cheap but cleanup is separate work. Undo-based engines keep tables compact, but long readers must rebuild old versions and rollback has to undo changes.

---

<!-- layout: quiz -->
# Why is rollback nearly instant in PostgreSQL?
- It deletes the transaction's tuples immediately
- It marks the xid aborted; its tuples become invisible (correct)
- It restores pages from the undo log
- It runs vacuum on the affected tables

???
Rollback only flips the transaction's status in the commit log. The visibility rule then hides its versions from every snapshot. Vacuum removes them later.

---

<!-- layout: recap -->
# Recap
- Writes create versions; readers pick one by snapshot
- Tuples carry `xmin` and `xmax`; commit status is separate
- Visible if creator visible and ender not
- Same-row writers still conflict
- Vacuum frees dead versions and freezes xids
- Long transactions block cleanup for everyone

???
That is MVCC: versions, snapshots, visibility and cleanup. Next lesson covers the write-ahead log, which makes all of these changes survive a crash.
