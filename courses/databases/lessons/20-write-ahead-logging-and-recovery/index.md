---
title: "Write-ahead logging and recovery"
slug: "20-write-ahead-logging-and-recovery"
number: 20
module: "transactions"
summary: "The write-ahead log, fsync, group commit, checkpoints, full-page writes and crash recovery, and how durability settings trade safety for speed."
objectives:
  - "Explain why the log is written and flushed before the data pages"
  - "Describe checkpoints, full-page writes and redo-based crash recovery"
  - "Weigh durability settings such as synchronous_commit against speed"
prerequisites: ["16-transactions-and-acid", "19-mvcc"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Write-Ahead Logging (WAL)"
    url: "https://www.postgresql.org/docs/current/wal-intro.html"
  - title: "PostgreSQL documentation: Reliability"
    url: "https://www.postgresql.org/docs/current/wal-reliability.html"
  - title: "PostgreSQL documentation: WAL Configuration"
    url: "https://www.postgresql.org/docs/current/wal-configuration.html"
  - title: "PostgreSQL documentation: Asynchronous Commit"
    url: "https://www.postgresql.org/docs/current/wal-async-commit.html"
  - title: "ARIES: A Transaction Recovery Method (Mohan et al., ACM TODS 1992)"
    url: "https://doi.org/10.1145/128765.128770"
---

## Why this matters

A transaction inserts one order. To store it, the database must change at least three 8 kB pages: the table page that holds the new row, a page in the primary key index, and a page in the index on `customer_id`. Those pages sit in different places on disk.

If the database wrote all three pages to disk before saying "committed", every commit would pay for several random writes and flushes. On storage where one flush takes 2 ms (illustrative), three of them cost about 6 ms per commit before anything else, so one connection could commit at most about 170 times per second. Worse, a crash after the first page write but before the third leaves the table and its indexes disagreeing: a row the primary key index cannot find.

The **write-ahead log** (WAL) solves both problems. At commit, the database appends a compact description of the changes, often a few hundred bytes, to one sequential file and flushes only that. The data pages are written later, in the background, in any order. If the machine crashes, the database replays the log to bring the pages up to date. One sequential flush per commit replaces many random ones, and a crash can never leave a half-applied change that the log cannot repair.

This is how PostgreSQL, MySQL InnoDB (its redo log), SQL Server, Oracle and SQLite in WAL mode all provide atomicity and durability. This lesson uses PostgreSQL's terms and settings, explains checkpoints and torn pages, and relates it all to ARIES, the recovery design most textbooks describe.

## Mental model

Think of a shop's paper ledger and its shelves. Every sale is first written as a line in the ledger, in pen, in order. Restocking the shelves to match happens whenever staff have time. If the lights go out mid-restock, nobody panics: the next morning they read the ledger from the last point they know the shelves were correct, and redo each line.

```mermaid
flowchart LR
    TX["Transaction"] --> B["Buffer pool pages in memory"]
    TX --> L["WAL buffer"]
    L -->|"flush at COMMIT"| W[("WAL on disk")]
    B -->|"written later, any order"| D[("Data files")]
    W -->|"replayed after a crash"| D
```

Notice the two paths to disk. The WAL path is sequential and synchronous with commit. The data path is random but lazy, so it can absorb many changes to the same page into one write. The arrow from the WAL back to the data files is recovery.

Three rules keep this correct:

1. **Write-ahead rule.** A data page may not be written to disk until the WAL records describing its changes are on disk.
2. **Commit rule.** A transaction is not reported committed until its commit record is on disk.
3. **Recovery rule.** After a crash, replay the WAL from a known-good point so every page reflects every logged change.

## The write-ahead rule and commit

### Log sequence numbers

Every WAL record has a **log sequence number** (LSN), its byte position in the ever-growing log. Every data page stores the LSN of the last WAL record that changed it, in its header. Before the buffer manager writes a dirty page, it checks that the WAL has been flushed at least up to that page's LSN, and flushes the WAL first if not. That single check enforces the write-ahead rule.

### What happens at COMMIT

```mermaid
sequenceDiagram
    participant C as Client
    participant B as Backend
    participant W as WAL file
    participant D as Data files
    C->>B: INSERT, UPDATE (pages changed in memory)
    B->>B: WAL records appended to WAL buffer
    C->>B: COMMIT
    B->>W: write and fsync up to the commit record
    W-->>B: durable
    B-->>C: COMMIT OK
    Note over D: dirty pages written later by background writers
```

Notice that no data file is touched before the client hears "OK". The only synchronous disk work is flushing the log tail.

### fsync and honest storage

Writing to a file normally only copies bytes into the operating system's page cache. To make them durable, the database calls **fsync** (or an equivalent such as `fdatasync` or opening the file with `O_DSYNC`; PostgreSQL's `wal_sync_method` picks one). The call returns only when the OS reports the data is on stable storage.

That promise depends on the hardware. A drive with a volatile write cache that acknowledges a flush before the data is safe can lose "committed" transactions on power loss. Server SSDs with power-loss protection, or a controller with a battery-backed cache, make flushes both safe and fast. PostgreSQL ships `pg_test_fsync` to measure how quickly your storage completes flushes; numbers that look impossibly fast for the hardware are a warning sign.

A related lesson came in 2018: on Linux, if fsync reports an error, the kernel may already have discarded the dirty pages, so retrying fsync can falsely report success. PostgreSQL now treats an fsync failure on data files as fatal by default, crashes, and recovers from the WAL instead of trusting the retry.

> [!WARNING]
> PostgreSQL's `fsync = off` setting skips flushes entirely. A crash can then corrupt the database, not just lose recent commits. It is only for throwaway data, such as loading a database you can recreate from scratch.

### Group commit

If 200 sessions commit at nearly the same moment, the database does not need 200 flushes. One flush of the WAL up to the latest commit record makes all of them durable. This is **group commit**, and it happens naturally in PostgreSQL: while one backend is flushing, others queue, and the next flush covers them all. The `commit_delay` setting can add a short wait to gather bigger groups, though it is 0 by default. Group commit is why throughput can far exceed "1 / flush time" when there are many concurrent clients.

### Asynchronous commit

`synchronous_commit = off` lets `COMMIT` return before the commit record is flushed. A background WAL writer flushes soon afterwards. A crash can lose the most recent commits, up to three times `wal_writer_delay` (default 200 ms, so up to about 600 ms of commits), but cannot corrupt data, because the write-ahead rule still holds for data pages. You can set it per transaction:

```sql
BEGIN;
SET LOCAL synchronous_commit = off;  -- this transaction only
INSERT INTO page_views (url, viewed_at) VALUES ('/home', now());
COMMIT;
```

That is a reasonable trade for click logs. It is a poor one for payments. Other values of the setting (`remote_write`, `remote_apply`) control how long commits wait for synchronous replicas, covered in module 6.

| Setting | A crash can lose | Can corrupt data | Use for |
|---|---|---|---|
| `synchronous_commit = on` (default) | Nothing committed | No | Anything that matters |
| `synchronous_commit = off` | Recent commits, up to about 3 × `wal_writer_delay` | No | High-volume, low-value writes |
| `fsync = off` | Anything | Yes | Disposable data only |
| Volatile disk cache without flush support | Recent commits, maybe more | Possibly | Never for production |

## Checkpoints

### Why checkpoints exist

If data pages were never forced to disk, recovery would have to replay the WAL from the beginning of time, and the WAL would grow forever. A **checkpoint** bounds both. During a checkpoint, PostgreSQL writes every page that was dirty when the checkpoint started, flushes the data files, and then writes a checkpoint record to the WAL. That record names a **redo point**: the LSN from which recovery must start. All changes before it are known to be in the data files.

After a checkpoint, WAL segment files older than the redo point are no longer needed for crash recovery, so PostgreSQL recycles or removes them, unless something else still needs them, such as archiving or a replication slot. The WAL is stored as 16 MB segment files by default.

```anim
{
  "type": "array",
  "title": "WAL records appended, then a checkpoint",
  "frames": [
    { "values": ["L1", "L2", "L3", "-", "-", "-", "-", "-"], "pointers": { "redo": 0, "flushed": 2 }, "highlight": [0, 1, 2], "caption": "Three records are appended and flushed at a commit; recovery would start at L1." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "-", "-", "-"], "pointers": { "redo": 0, "flushed": 4 }, "highlight": [3, 4], "caption": "More changes append L4 and L5; data pages are still only in memory." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "CKPT", "-", "-"], "pointers": { "redo": 5, "flushed": 5 }, "highlight": [5], "caption": "A checkpoint writes all dirty pages, then logs a checkpoint record." },
    { "values": ["L1", "L2", "L3", "L4", "L5", "CKPT", "L6", "L7"], "pointers": { "redo": 5, "flushed": 7 }, "muted": [0, 1, 2, 3, 4], "highlight": [6, 7], "caption": "Records before the redo point are no longer needed and can be recycled." },
    { "values": ["CKPT", "L6", "L7", "-", "-", "-", "-", "-"], "pointers": { "redo": 0, "flushed": 2 }, "done": [0, 1, 2], "caption": "After recycling, a crash replays only CKPT onward: L6 and L7." }
  ]
}
```

Notice that the checkpoint moves the redo pointer forward. Recovery time depends on how much WAL lies after it, not on the total history.

In the animation the redo point and the checkpoint record coincide for simplicity. In PostgreSQL the redo point is the WAL position when the checkpoint *started*, because the checkpoint writes pages over a period while new WAL keeps arriving.

### When checkpoints happen

PostgreSQL starts a checkpoint every `checkpoint_timeout` (default 5 minutes) or when the WAL written since the last one approaches `max_wal_size` (default 1 GB), whichever comes first. To avoid an I/O spike, it spreads the page writes over a fraction of the interval set by `checkpoint_completion_target`. You can also run `CHECKPOINT` by hand, for example before a planned shutdown to make it faster.

The trade-off is simple to state:

- **Frequent checkpoints**: less WAL to replay after a crash, so faster recovery, but more data-page writes and more full-page images (see below).
- **Infrequent checkpoints**: fewer writes and less WAL volume, but longer recovery and more disk for WAL.

## Torn pages and full-page writes

A PostgreSQL page is 8 kB. Disks and file systems often guarantee atomic writes of only 512 bytes or 4 kB. If power fails while an 8 kB page is being written, the page on disk can be half old and half new: a **torn page**. Replaying a WAL record that says "change bytes 120 to 140" onto a torn page produces garbage, because the rest of the page is not in a known state.

PostgreSQL's answer is **full-page writes** (`full_page_writes = on`, the default). The first time a page is modified after a checkpoint, the WAL record includes a complete image of the page. During recovery, that image is restored first, and later records apply on top of a known-good page. Subsequent changes to the same page before the next checkpoint log only the change.

This is why WAL volume spikes right after each checkpoint: every page touched for the first time costs a full 8 kB image. It is also a second reason not to checkpoint too often. MySQL InnoDB solves the same problem differently, with a **doublewrite buffer**: pages are first written to a separate area and flushed, then written to their real location, so a torn copy can always be repaired from the other.

## Crash recovery

### PostgreSQL: redo only

When PostgreSQL starts after a crash, it reads the control file to find the latest checkpoint record, goes to its redo point, and replays every WAL record from there to the end of the valid log. For each record, it compares the record's LSN with the LSN stored on the target page. If the page already has the change, recovery skips it; otherwise it applies it. Replay is therefore **idempotent**: running it twice gives the same result.

```anim
{
  "type": "table",
  "title": "Redo after a crash: compare page LSN with record LSN",
  "columns": ["WAL record", "target page", "page LSN on disk", "action"],
  "frames": [
    { "rows": [["LSN 101 (FPI)", "orders p7", "95", "restore image"]], "highlight": [[0, 3]], "caption": "The first change to page 7 after the checkpoint carries a full image, so restore it." },
    { "rows": [["LSN 101 (FPI)", "orders p7", "95", "restore image"], ["LSN 102", "pk_idx p3", "102", "skip"]], "highlight": [[1, 2], [1, 3]], "caption": "Index page 3 already reached disk with this change, so skip it." },
    { "rows": [["LSN 101 (FPI)", "orders p7", "95", "restore image"], ["LSN 102", "pk_idx p3", "102", "skip"], ["LSN 103", "orders p7", "101", "apply"]], "highlight": [[2, 3]], "caption": "Page 7 is at 101 now, older than 103, so apply the change." },
    { "rows": [["LSN 101 (FPI)", "orders p7", "95", "restore image"], ["LSN 102", "pk_idx p3", "102", "skip"], ["LSN 103", "orders p7", "101", "apply"], ["LSN 104", "commit xid 900", "-", "mark committed"]], "highlightRows": [3], "caption": "A commit record marks transaction 900 committed in the commit log." },
    { "rows": [["LSN 101 (FPI)", "orders p7", "95", "restore image"], ["LSN 102", "pk_idx p3", "102", "skip"], ["LSN 103", "orders p7", "101", "apply"], ["LSN 104", "commit xid 900", "-", "mark committed"], ["end of log", "-", "-", "open for traffic"]], "highlightRows": [4], "caption": "At the end of valid WAL, any transaction without a commit record counts as aborted." }
  ]
}
```

Notice that recovery never needs to undo anything. A transaction that had not committed simply has no commit record, so its row versions stay invisible under the MVCC rules from lesson 19, and vacuum removes them later. PostgreSQL gets away with redo-only recovery because of its MVCC design.

The same idea fits in a few lines of Python, as a model of the logic:

```python
# Data pages on disk after the crash: value and LSN of the last change applied.
pages = {"A": {"value": 10, "lsn": 1}, "B": {"value": 5, "lsn": 0}}

# Flushed WAL records: (lsn, page, new_value). Replay starts at the redo point.
wal = [(1, "A", 10), (2, "B", 7), (3, "A", 12)]
redo_point = 1

for lsn, page, new_value in wal:
    if lsn < redo_point:
        continue
    if pages[page]["lsn"] >= lsn:
        print(f"LSN {lsn}: page {page} already has it, skip")
        continue
    pages[page] = {"value": new_value, "lsn": lsn}
    print(f"LSN {lsn}: redo on page {page} -> {new_value}")

print(pages)
# LSN 1: page A already has it, skip
# LSN 2: redo on page B -> 7
# LSN 3: redo on page A -> 12
# {'A': {'value': 12, 'lsn': 3}, 'B': {'value': 7, 'lsn': 2}}
```

### ARIES: redo, then undo

Engines that update rows in place cannot rely on visibility rules to hide uncommitted changes that reached disk. They need to undo them. The standard design is **ARIES**, published by C. Mohan and colleagues at IBM in 1992. It allows two policies that make buffer management flexible:

- **Steal**: a dirty page holding uncommitted changes may be written to disk, for example to free buffer space.
- **No-force**: a committing transaction's pages need not be written at commit; the log is enough.

Steal means disk can hold changes that must be undone; no-force means disk can lack changes that must be redone. ARIES handles both with three passes:

```mermaid
flowchart LR
    A["Analysis: from last checkpoint, find dirty pages and active transactions"] --> R["Redo: repeat history, reapply all logged changes"]
    R --> U["Undo: roll back transactions that never committed"]
    U --> O["Open for traffic"]
```

Notice that redo replays *everything*, including changes of transactions that will be undone. ARIES calls this "repeating history": it first restores the exact state at the crash, then rolls back the losers. During undo it writes **compensation log records** (CLRs), so if the system crashes again during recovery, it does not undo the same change twice. InnoDB's recovery follows this shape, with its redo log for the redo pass and its undo logs for the undo pass.

| Aspect | PostgreSQL | ARIES-style engines (for example InnoDB) |
|---|---|---|
| Where uncommitted changes go | New row versions, invisible until commit | In place, with undo records |
| Recovery passes | Redo only | Analysis, redo, undo |
| Torn-page protection | Full-page images in WAL | Doublewrite buffer (InnoDB) |
| Cost paid later | Vacuum removes aborted versions | Purge removes old undo |

### The same log, more uses

Once every change is in an ordered log, other features come almost free. Streaming replication ships WAL to standbys, which replay it continuously, the same redo process as crash recovery. Point-in-time recovery restores a base backup and replays archived WAL up to a chosen moment. Module 6 covers both.

## Worked example

An event-ticketing database generates WAL at 30 MB/s during on-sales (illustrative). It runs PostgreSQL's defaults: `checkpoint_timeout = 5min`, `max_wal_size = 1GB`. Assume, for simplicity, that a checkpoint starts when about `max_wal_size` of WAL has been written since the last one. The real trigger is somewhat earlier, because PostgreSQL spreads checkpoint writes.

**Step 1: how often do checkpoints run?** Time-based: every 300 s. Size-based: 1,024 MB ÷ 30 MB/s ≈ 34 s. Size wins, so during on-sales a checkpoint starts about every 34 seconds.

**Step 2: what does that cost?** Every checkpoint means the next first touch of each hot page writes a full 8 kB image into the WAL. Suppose 50,000 distinct pages are touched in each interval. That is 50,000 × 8 kB ≈ 400 MB of page images per checkpoint, about 12 MB/s on average and more just after each checkpoint starts. A large share of the 30 MB/s is full-page images caused by checkpointing so often. Each checkpoint also writes all dirty pages, so hot pages get written roughly every 34 s instead of being absorbed in memory.

**Step 3: what does recovery cost?** Worst case after a crash, PostgreSQL replays roughly one checkpoint interval of WAL, about 1 GB. If replay runs at 60 MB/s (illustrative, and replay is largely single-threaded), recovery takes about 17 s.

**Step 4: tune.** Set `max_wal_size = 16GB` and `checkpoint_timeout = 15min`. Now size-based: 16,384 MB ÷ 30 MB/s ≈ 546 s, about 9 minutes, which is less than 15, so checkpoints run about every 9 minutes during peaks and every 15 minutes otherwise. Full-page images now cover a hot page roughly once per 9 minutes instead of once per 34 seconds, and total WAL volume drops. The cost: worst-case recovery replays up to about 16 GB, about 16,384 ÷ 60 ≈ 270 s, around 4.5 minutes, and `pg_wal` needs room for roughly 16 GB or more.

**Step 5: decide.** If the database has a hot standby that can take over in seconds, a 4.5-minute crash recovery on the primary rarely matters, and the lower write load is worth it. If this single server is the only copy and every minute of downtime hurts, choose a middle value, such as `max_wal_size = 4GB` for about 70 s of worst-case replay. Either way, keep `synchronous_commit = on` for ticket sales, and consider `off` only for the clickstream table.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `synchronous_commit = on` | No committed data lost on crash | One WAL flush per commit group | Default; anything that matters |
| `synchronous_commit = off` | Lower commit latency, higher throughput | Up to about 3 × `wal_writer_delay` of commits lost | Logs, metrics, analytics events |
| Short checkpoint interval | Fast crash recovery, less WAL kept | More page writes and full-page images | Single server, strict recovery time |
| Long checkpoint interval | Less I/O and WAL volume | Slower recovery, more WAL disk | High write rate, standby for failover |
| `full_page_writes = off` | Less WAL | Torn pages can corrupt data | Only on storage that guarantees atomic 8 kB writes |
| `fsync = off` | Fastest bulk loads | Crash can corrupt the cluster | Disposable data only |

Failure modes to plan for:

- **Lying storage.** Disk caches without power-loss protection acknowledge flushes early, so "durable" commits vanish on power loss.
- **WAL disk full.** If `pg_wal` fills, for example because archiving fails or a replication slot stops advancing, PostgreSQL stops. Monitor WAL disk use and slot lag.
- **Checkpoint storms.** Checkpoints triggered every few seconds by a small `max_wal_size` multiply writes and full-page images. PostgreSQL logs a warning when checkpoints happen too often.
- **Long recovery.** A huge checkpoint interval plus a high write rate can mean minutes of replay before the database accepts connections.

## Common mistakes

- **Turning off `fsync` to speed up production:** a crash can then corrupt data, not just lose it. Use `synchronous_commit = off` for the tables that can lose a moment of data.
- **Assuming the disk honours flushes:** consumer drives and some virtual disks may not. Use storage with power-loss protection and test with `pg_test_fsync`.
- **Leaving `max_wal_size` at the default on a busy server:** checkpoints run every few seconds and full-page images inflate WAL. Size it from your WAL rate and recovery target.
- **Confusing WAL with backups:** WAL protects against crashes of a healthy disk. Pair it with base backups and archived WAL for point-in-time recovery.
- **Ignoring replication slots:** an abandoned slot keeps every WAL segment forever until the disk fills. Drop unused slots and alert on retained WAL.

## In an interview

WAL comes up as "How does a database survive a crash?", "Why is commit fast if data pages are not written?" or in designing a durable key-value store.

A strong answer states the write-ahead rule and the commit rule, explains that commit flushes only the sequential log and that data pages are written lazily, and describes checkpoints as the mechanism that bounds recovery time and WAL size. It mentions torn pages and full-page writes, and contrasts PostgreSQL's redo-only recovery with ARIES's analysis, redo and undo passes.

Likely follow-ups:

- **"Why not just fsync the data pages at commit?"** Many random writes per transaction instead of one sequential append, and a crash between page writes would leave pages inconsistent with no way to repair them.
- **"What does `synchronous_commit = off` risk?"** Losing the last fraction of a second of commits on a crash, without corruption, because the write-ahead rule still holds for data pages.
- **"Why doesn't PostgreSQL need an undo pass?"** Uncommitted changes are separate row versions that stay invisible without a commit record; vacuum removes them later.

## Practice

1. A server generates WAL at 10 MB/s. `max_wal_size = 2GB` and `checkpoint_timeout = 5min`. Roughly how often do checkpoints run, and roughly how much WAL must recovery replay in the worst case? Use the simplified trigger from the worked example.

> [!TIP]
> **Answer:** Size-based: 2,048 MB ÷ 10 MB/s ≈ 205 s, which is under 300 s, so about every 3.4 minutes. Worst-case replay is about one interval of WAL, roughly 2 GB.

2. A page has LSN 500 on disk. During recovery, the WAL contains records for that page at LSN 480, 500 and 520. Which ones are applied?

> [!TIP]
> **Answer:** Only LSN 520. The page already reflects every change up to 500, so 480 and 500 are skipped. This comparison is what makes replay idempotent.

3. Why does WAL volume jump right after a checkpoint begins?

> [!TIP]
> **Answer:** With `full_page_writes = on`, the first change to each page after a checkpoint logs a full 8 kB page image to protect against torn pages. Many hot pages are touched for the first time just after the checkpoint.

## Recap

- The WAL records every change before the changed data page may reach disk.
- Commit flushes only the log up to the commit record; data pages are written lazily.
- fsync and honest storage make the flush real; `fsync = off` risks corruption.
- Group commit lets one flush cover many concurrent commits.
- `synchronous_commit = off` can lose recent commits but not corrupt data.
- Checkpoints bound recovery time and WAL size; full-page writes protect against torn pages.
- PostgreSQL recovers with redo only; ARIES engines use analysis, redo and undo.

## Further reading

- [PostgreSQL documentation: Write-Ahead Logging](https://www.postgresql.org/docs/current/wal-intro.html): the write-ahead rule and why it reduces flushes.
- [PostgreSQL documentation: Reliability](https://www.postgresql.org/docs/current/wal-reliability.html): disk caches, torn pages and full-page writes.
- [PostgreSQL documentation: WAL Configuration](https://www.postgresql.org/docs/current/wal-configuration.html): checkpoints, `max_wal_size` and `checkpoint_completion_target`.
- [PostgreSQL documentation: Asynchronous Commit](https://www.postgresql.org/docs/current/wal-async-commit.html): exactly what `synchronous_commit = off` can lose.
- [ARIES (Mohan, Haderle, Lindsay, Pirahesh and Schwarz, 1992)](https://doi.org/10.1145/128765.128770): the recovery method with analysis, redo and undo passes and compensation log records.
