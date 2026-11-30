---
title: "Build a durable key-value store"
slug: "key-value-store"
level: "advanced"
afterLesson: "23-lsm-trees-and-compaction"
summary: "Build a key-value store with a write-ahead log, crash recovery, an LSM or B-tree index and benchmarks, and prove it never loses an acknowledged write with a crash test harness."
estimatedHours: 18
status: "review"
---

## Brief

Every database you have used in this course makes one promise above all others: once it says "committed", the data survives a crash. In this project you make that promise yourself, then try hard to break it.

You will build a single-node key-value store as a library with a small command-line or network front end. It keeps a write-ahead log, recovers after a crash, stores data in an on-disk index you build (an LSM tree or a B-tree), and comes with benchmarks. Most importantly, it comes with a **crash test harness**: a separate program that kills the store at random moments, thousands of times, and checks after each restart that every acknowledged write is still there.

Read first: [Write-ahead logging and recovery](../../lessons/20-write-ahead-logging-and-recovery/index.md), [Pages, buffers and storage layout](../../lessons/21-pages-buffers-and-storage-layout/index.md), [B-trees in depth](../../lessons/22-b-trees-in-depth/index.md) and [LSM trees and compaction](../../lessons/23-lsm-trees-and-compaction/index.md). [Lab 08](../../labs/08-wal-and-crash-recovery/README.md), [Lab 09](../../labs/09-b-tree-from-scratch/README.md) and [Lab 10](../../labs/10-lsm-tree-from-scratch/README.md) are small versions of the pieces you will build here.

### Setup options

No database server is needed. You are writing the database.

- **Language:** any. Python 3.10+ with only the standard library is fine and is what the labs use. Go, Rust, Java, C and C++ give faster benchmarks but are not required.
- **Operating system:** Linux or macOS is easiest, because the harness kills processes with `SIGKILL`. On Windows, use WSL or `TerminateProcess` and say so.
- **Comparison baseline (optional):** for the benchmark milestone you may compare against SQLite through Python's built-in `sqlite3` module (a single table with a primary key, WAL mode) or against PostgreSQL in Docker (`docker run --name pgkv -e POSTGRES_PASSWORD=devpass -p 5432:5432 -d postgres:16`). This puts your numbers in context; it is not a race.

> [!WARNING]
> On macOS, `fsync()` does not force data through the drive's own write cache; `fcntl(fd, F_FULLFSYNC)` does. On Linux, data in the drive cache may also be at risk on some hardware. Your harness tests process crashes, not power loss, unless you build the simulated power-loss mode below. Say in your report which failures you tested and which you did not.

## Requirements

Store:

- Operations: `put(key, value)`, `get(key)`, `delete(key)` and `scan(start, end)` returning keys in sorted order. Keys up to 1 KB and values up to 64 KB, both byte strings.
- **Write-ahead log.** Each record holds a length, a checksum (CRC32 or stronger) over the record, a sequence number and the operation. A write is acknowledged only after its log record is durable under the chosen sync mode.
- **Sync modes,** chosen at open time: `always` (fsync before every acknowledgement), `group` (batch writes and fsync every N milliseconds or K writes, acknowledge after the batch's fsync) and `none` (no fsync; for benchmarks only, never acknowledged as durable).
- **Index.** Choose one:
  - an LSM tree: an in-memory sorted memtable, immutable sorted files (SSTables) with a sparse index and a Bloom filter each, a manifest that lists the live files, and at least one compaction strategy (size-tiered or levelled);
  - a B-tree: fixed-size pages (4 KB or 8 KB), a page cache with eviction, node splits, and a way to make page writes crash-safe (redo from the WAL, or copy-on-write pages with an atomic root switch).
- **Recovery.** On open, the store finds the last consistent state and replays the log after it. A record with a bad checksum or a short length at the tail of the log is a torn write: recovery stops there and truncates it. A bad record in the middle of the log is corruption: the store refuses to open and reports the offset.
- **Atomic file changes.** New files (SSTables, manifests, B-tree roots) are written to a temporary name, fsynced, renamed into place, and then the directory is fsynced. Write down where your code does each step.
- Log truncation: once data is safely in the index files, old log segments are deleted, so the log does not grow forever.

Crash test harness (required):

- A separate program that runs the store in a child process and sends it a random workload from a seeded generator: puts with new and existing keys, deletes and overwrites, with a configurable mix.
- The child reports each acknowledgement to the harness (over a pipe or socket) only after the store returned success. The harness keeps its own model of the expected state: every acknowledged operation, plus the one operation that may have been in flight at the crash.
- **Kill mode.** After a random delay, the harness sends `SIGKILL`. It then restarts the store, runs recovery and checks:
  - every acknowledged put is present with its latest acknowledged value;
  - every acknowledged delete is absent;
  - an in-flight operation is either fully applied or fully absent, never partial;
  - no key or value appears that was never written;
  - `scan` over the full range returns keys in sorted order with no duplicates.
- **Crash-point mode.** The store has named crash points that the harness can enable through an environment variable, for example `CRASH_AT=after_wal_append_before_fsync:37` to exit on the 37th time that point is reached. At least six points: before and after the log fsync, mid SSTable or page write, before and after the manifest or root rename, and mid compaction or mid split.
- **Torn-tail mode.** After a kill, the harness damages the end of the log before restart: it truncates the last record at a random byte, or appends random bytes. Recovery must drop the damaged tail and keep everything before it.
- **Simulated power-loss mode** (required in `always` mode only): the store records, in a side file used only for testing, the log length at each successful fsync. After a kill, the harness truncates the log to a random length between the last synced length and the current length. No acknowledged write may be lost.
- Every run prints its seed. Re-running with the same seed and crash point replays the same failure.
- The harness runs at least **1,000 iterations** across all modes with zero failures in your final submission, and finishes in under 30 minutes on a laptop.

Benchmarks:

- Write throughput (operations per second) in each sync mode, with 100-byte values and 16-byte keys, single-threaded.
- Read latency p50 and p99 for point reads, for a dataset of at least 1,000,000 keys and for a dataset larger than your memtable or page cache.
- **Write amplification:** total bytes written to disk divided by bytes of user data written, after loading 1,000,000 keys and overwriting each key twice.
- **Space amplification:** bytes on disk divided by bytes of live data, before and after compaction.
- **Recovery time** against log size: 10 MB, 100 MB and 500 MB of unflushed log.

## Milestones

1. **Log and recovery (3 h).** Implement the log format, the sync modes, and recovery by replaying the whole log into an in-memory map. No index yet. Write unit tests for torn and corrupt records.
2. **Crash test harness (4 h).** Build the harness against the milestone 1 store, with kill and torn-tail modes. Run 1,000 iterations. You will probably find a bug here; record it in the report.
3. **On-disk index (5 h).** Build the LSM tree or B-tree. Add crash points along the flush, compaction or split paths. Add crash-point and simulated power-loss modes to the harness and run it after every change.
4. **Log truncation and compaction (2 h).** Delete old log segments once their data is durable in index files. Compact SSTables or reclaim B-tree pages. Run the harness again.
5. **Benchmarks (2 h).** Measure everything in the benchmark list. Run each benchmark at least three times and report the median.
6. **Report (2 h).** Write the design, the failure cases you found, and what your numbers say about the B-tree versus LSM trade-off.

## Deliverables

- A repository with the store, its unit tests, the crash test harness, the benchmark scripts, and a `make test`, `make crash` and `make bench` (or equivalent scripts).
- `DESIGN.md` (3 to 5 pages): on-disk formats with byte layouts, the write path, the read path, recovery steps, the fsync and rename sequence for each file type, and a diagram of each.
- `CRASH.md`: the harness design, the list of crash points, the number of iterations per mode with the pass count, and every bug the harness found, with the seed that reproduced it and the fix.
- `BENCH.md`: machine and disk details, a results table for every benchmark, and two paragraphs on what limits throughput in each sync mode.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Durability and recovery | 25% | All five harness checks pass for 1,000+ iterations across kill, crash-point, torn-tail and simulated power-loss modes; corruption mid-log is detected, not silently skipped | Kill mode passes; one mode missing or flaky | Acknowledged writes lost, or no harness |
| Crash test harness quality | 20% | Seeded and reproducible; 6+ crash points; independent expected-state model; at least one real bug found and fixed with its seed recorded | Random kills with a basic check | Manual testing only |
| Index correctness | 15% | Sorted scans, overwrites and deletes (tombstones or page updates) correct after compaction or splits; unit tests cover edge cases | Works for simple cases | Scans unsorted or deletes reappear |
| File safety | 10% | Temp file, fsync, rename and directory fsync used for every new file; each step pointed to in code | Rename used, directory fsync missing | Files overwritten in place |
| Benchmarks | 20% | Throughput per sync mode, p50 and p99 reads in and out of memory, write and space amplification and recovery time, each with three-run medians and an explanation | Some measurements, single runs | No numbers |
| Write-up | 10% | Byte-level formats, clear diagrams, honest limits (what was not tested) | Complete but vague on formats | Missing |

## Stretch goals

- Implement both an LSM tree and a B-tree behind the same interface and compare them on the same benchmarks.
- Add snapshots: a reader sees a consistent view while writes continue, using sequence numbers as in [MVCC](../../lessons/19-mvcc/index.md).
- Add a second compaction strategy and plot write amplification against read latency for both.
- Add a network protocol and run the harness against a server, killing the server rather than an in-process child.
- Run the harness on a filesystem layer that drops unsynced writes, instead of simulating it in your own code.

## Hints

- Write the checksum over the length and the payload together. If you checksum only the payload, a torn length field can make recovery read garbage as a valid record.
- Distinguish a torn tail from corruption by position: damage in the last record after a crash is expected; a bad record followed by good records means something else went wrong.
- The harness must not trust the store to report what it wrote. Keep the expected state in the harness process, built only from acknowledgements.
- `SIGKILL` stops the process but leaves the operating system's page cache intact, so data written but not fsynced usually survives a kill. That is why kill mode alone can pass with a buggy fsync path, and why the simulated power-loss mode exists.
- In an LSM tree, a delete is a tombstone. A tombstone can only be dropped by a compaction that includes the oldest file holding that key; drop it earlier and old values come back.
- Bloom filters make misses cheap. Measure point reads for keys that do not exist with and without them.
- Start with `always` sync mode and make it correct. Add `group` mode only after the harness passes; it is the easiest place to acknowledge a write before its fsync.
