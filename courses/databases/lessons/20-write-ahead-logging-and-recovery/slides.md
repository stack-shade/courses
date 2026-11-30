---
title: "Write-ahead logging and recovery"
subtitle: "Module 4: Transactions and concurrency"
---

<!-- layout: title -->
# Write-ahead logging and recovery
Log first, write pages later, replay after a crash.

???
This lesson explains how a database makes commits durable without writing every changed page at commit time. We cover the write-ahead rule, fsync, checkpoints, torn pages and crash recovery, using PostgreSQL's terms.

---

<!-- layout: numbers -->
# Writing pages at commit is slow and unsafe
- **3+ pages** changed by one insert: table and two indexes
- **2 ms** per flush (illustrative)
- **~170 commits/s** per connection if pages were flushed at commit
- **1 append** to the log instead

???
One insert touches a table page and index pages in different places. Flushing them all at commit would cost several random writes, and a crash between them would leave the table and its indexes disagreeing. The write-ahead log replaces all that with one sequential append.

---

<!-- layout: diagram -->
# The ledger and the shelves
```mermaid
flowchart LR
    TX["Transaction"] --> B["Pages in memory"]
    TX --> L["WAL buffer"]
    L -->|"flush at COMMIT"| W[("WAL")]
    B -->|"later, any order"| D[("Data files")]
    W -->|"replay after crash"| D
```
The log is sequential and synchronous; pages are random and lazy.

???
Every change is first described in the log, like a sale written in a ledger. The shelves, our data pages, are updated whenever there is time. After a crash, the database replays the ledger from a known good point.

---

<!-- layout: bullets -->
# Three rules
- **Write-ahead**: log records reach disk before their data page
- **Commit**: report success only after the commit record is flushed
- **Recovery**: replay the log from a known-good point
- Each page stores the **LSN** of its last change

???
Every WAL record has a log sequence number, its position in the log. Each page remembers the LSN of its last change. Before a dirty page is written, the database makes sure the log is flushed at least that far, which enforces the write-ahead rule.

---

<!-- layout: diagram -->
# What happens at COMMIT
```mermaid
sequenceDiagram
    participant C as Client
    participant B as Backend
    participant W as WAL file
    C->>B: COMMIT
    B->>W: write and fsync to commit record
    W-->>B: durable
    B-->>C: COMMIT OK
```
No data file is touched before the client hears OK.

???
The only synchronous disk work at commit is flushing the log tail. Background processes write the dirty data pages later, in any order. That is why commits can be fast.

---

<!-- layout: bullets -->
# fsync has to be real
- fsync returns when the OS says data is **on stable storage**
- Volatile disk caches can **lie** and lose commits
- Use power-loss-protected storage; measure with `pg_test_fsync`
- `fsync = off` can **corrupt** data, not just lose it

???
Durability is only as honest as the storage. A drive that acknowledges flushes from a volatile cache can lose committed work on power loss. And turning fsync off in PostgreSQL risks a corrupted cluster, so it is only for data you can recreate.

---

<!-- layout: compare -->
# Group commit versus asynchronous commit
## Group commit
- One flush covers many concurrent commits
- Nothing committed is lost
- Automatic in PostgreSQL
## synchronous_commit = off
- COMMIT returns before the flush
- Can lose about 3 × `wal_writer_delay`
- No corruption; set per transaction

???
Group commit is free durability at scale: while one backend flushes, others queue and ride the next flush. Asynchronous commit goes further and does not wait at all, risking up to about six hundred milliseconds of commits with the default writer delay. Use it for click logs, never for payments.

---

<!-- layout: section -->
# Checkpoints
Bounding recovery time and WAL size.

???
Without checkpoints, recovery would replay the log from the beginning of time, and the log would grow forever. A checkpoint fixes a point before which nothing needs replaying.

---

<!-- layout: anim -->
# WAL append, then a checkpoint

```anim
{
  "type": "array",
  "title": "WAL records and the redo point",
  "frames": [
    { "values": ["L1", "L2", "L3", "-", "-", "-", "-", "-"], "pointers": { "redo": 0, "flushed": 2 }, "highlight": [0, 1, 2], "caption": "Records append and flush at commit." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "-", "-", "-"], "pointers": { "redo": 0, "flushed": 4 }, "highlight": [3, 4], "caption": "More records; pages are still in memory." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "CKPT", "-", "-"], "pointers": { "redo": 5, "flushed": 5 }, "highlight": [5], "caption": "Checkpoint flushes dirty pages and logs a record." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "CKPT", "L6", "L7"], "pointers": { "redo": 5, "flushed": 7 }, "muted": [0, 1, 2, 3, 4], "caption": "Older records can be recycled; replay starts at CKPT." }
  ]
}
```

Recovery replays only what lies after the redo point.

???
Records append to the log and are flushed at each commit. The data pages stay in memory. A checkpoint writes all dirty pages and logs a checkpoint record, moving the redo point forward. Everything before it can be recycled, and a crash now replays only the records after it.

---

<!-- layout: numbers -->
# PostgreSQL checkpoint defaults
- **5 min** `checkpoint_timeout`
- **1 GB** `max_wal_size`, whichever comes first
- **16 MB** WAL segment files
- **8 kB** data pages

???
A checkpoint starts every five minutes or when about a gigabyte of WAL has accumulated. Frequent checkpoints mean fast recovery but more writes. Infrequent ones mean fewer writes but longer recovery.

---

<!-- layout: bullets -->
# Torn pages and full-page writes
- An 8 kB page write can be **half old, half new** after power loss
- First change after a checkpoint logs a **full page image**
- Recovery restores the image, then applies later changes
- InnoDB uses a **doublewrite buffer** instead

???
Disks often only guarantee atomic writes of smaller blocks. A torn page cannot be repaired by applying a small change to it. So PostgreSQL logs a complete image on the first change after each checkpoint, which is also why WAL volume spikes right after a checkpoint.

---

<!-- layout: section -->
# Crash recovery
Replay until the pages match the log.

???
Now what happens when the server starts after a crash. The database cannot accept connections until replay finishes.

---

<!-- layout: anim -->
# Redo compares LSNs

```anim
{
  "type": "table",
  "title": "Replay from the redo point",
  "columns": ["record", "page", "page LSN", "action"],
  "frames": [
    { "rows": [["101 FPI", "orders p7", "95", "restore image"]], "highlight": [[0, 3]], "caption": "Restore the full page image." },
    { "rows": [["101 FPI", "orders p7", "95", "restore image"], ["102", "pk_idx p3", "102", "skip"]], "highlight": [[1, 3]], "caption": "Page already has 102: skip." },
    { "rows": [["101 FPI", "orders p7", "95", "restore image"], ["102", "pk_idx p3", "102", "skip"], ["103", "orders p7", "101", "apply"]], "highlight": [[2, 3]], "caption": "Page is at 101, older: apply." },
    { "rows": [["101 FPI", "orders p7", "95", "restore image"], ["102", "pk_idx p3", "102", "skip"], ["103", "orders p7", "101", "apply"], ["end", "-", "-", "open"]], "highlightRows": [3], "caption": "No commit record means aborted; open for traffic." }
  ]
}
```

Comparing LSNs makes replay idempotent.

???
Recovery starts at the redo point and walks the log. It restores full page images, skips records a page already has, and applies the rest. At the end, any transaction without a commit record counts as aborted, and MVCC keeps its versions invisible, so PostgreSQL needs no undo pass.

---

<!-- layout: diagram -->
# ARIES: analysis, redo, undo
```mermaid
flowchart LR
    A["Analysis"] --> R["Redo: repeat history"]
    R --> U["Undo losers, write CLRs"]
    U --> O["Open"]
```
Mohan et al., 1992: steal and no-force buffer policies.

???
Engines that update in place need undo, because uncommitted changes may have reached disk. ARIES first finds dirty pages and active transactions, then replays all history, then rolls back transactions that never committed. Compensation log records stop a second crash from undoing anything twice.

---

<!-- layout: compare -->
# Recovery in two designs
## PostgreSQL
- Redo only
- Uncommitted versions stay invisible
- Vacuum cleans up later
## ARIES-style (InnoDB)
- Analysis, redo, undo
- Undo records roll back in-place changes
- Purge cleans up later

???
The difference comes from MVCC design. PostgreSQL never overwrites a committed version, so redo alone restores a correct state. In-place engines must actively undo the losers after redoing history.

---

<!-- layout: quiz -->
# What can `synchronous_commit = off` cause after a crash?
- Corrupted data files
- Loss of the last fraction of a second of commits (correct)
- Loss of all data since the last checkpoint
- Nothing; it only affects replicas

???
The commit returns before its record is flushed, so the most recent commits can vanish, up to about three times the WAL writer delay. The write-ahead rule still holds for data pages, so there is no corruption.

---

<!-- layout: recap -->
# Recap
- Log before data; flush the log at commit
- Honest fsync makes durability real
- Group commit and async commit trade differently
- Checkpoints bound recovery and WAL size
- Full-page writes defeat torn pages
- PostgreSQL redoes; ARIES redoes then undoes

???
That completes the module on transactions and concurrency. You now know what ACID promises, which anomalies each level allows, how locks, MVCC and the WAL make it all work, and how to tune durability against speed.
