---
title: "WAL and crash recovery"
slug: "08-wal-and-crash-recovery"
number: 8
afterLesson: "20-write-ahead-logging-and-recovery"
summary: "Write a key-value store with a write-ahead log, crash it at random points and recover every committed write."
estimatedMinutes: 30
status: "review"
---

## Goal

A database says "committed" and then the machine dies. When it comes back, the committed change must be there, and a change that was never committed must not be, not even half of it. The write-ahead log (WAL) is how databases keep both promises. In this lab you use a small key-value store, `walkv.py`, that follows the WAL rules. Then you kill it with `os._exit` at random points, hundreds of times, and check every recovery against what the client was told. You will:

- read a log, a checkpoint and a recovery report;
- see why the commit record must be fsynced before the client hears "OK";
- see why recovery must ignore changes without a commit record;
- see why recovery must cut off a torn record at the end of the log, and how a checksum finds it.

It follows [Write-ahead logging and recovery](../../lessons/20-write-ahead-logging-and-recovery/index.md).

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Store
    participant L as wal.log
    participant T as Table in memory
    C->>S: commit(put alice=70)
    S->>L: append put record
    S->>L: append COMMIT record
    S->>L: fsync
    S->>T: apply alice=70
    S-->>C: OK
```

The order is the whole idea. Until the fsync returns, the commit may vanish, so the client must not hear "OK" yet. After it returns, the change is safe even though the table and the snapshot have not been written to disk.

## Setup

You need Python 3.10 or newer, on Linux or macOS. The script uses `os.fsync`, `os.replace` and `os._exit` from the standard library. All files go into temporary directories that are deleted afterwards.

```bash
cd courses/databases/labs/08-wal-and-crash-recovery
python3 walkv.py --help
python3 walkv.py crash-test --help
```

How the store works:

- **Log format.** Each record is a frame: 4-byte payload length, 4-byte CRC32 of the payload, 8-byte log sequence number (LSN), then a JSON payload such as `{"t":"put","k":"alice","v":70,"tx":2}`.
- **Commit.** Each change in a transaction is appended to the log. Then a `commit` record is appended and the log is fsynced. Only then is the change applied to the in-memory table.
- **No undo needed.** The snapshot is written from the in-memory table, which only ever holds committed data. Engines that update rows in place and may write uncommitted changes to disk (the ARIES "steal" policy, as in InnoDB) also need an undo pass during recovery. PostgreSQL also writes uncommitted pages, but MVCC keeps those row versions invisible, so it recovers with redo only (lesson 20). This store avoids both to keep recovery short.
- **Checkpoint.** Every 10 transactions: write the table and the last LSN to `snapshot.json.tmp`, fsync it, rename it over `snapshot.json`, fsync the directory, then empty the log. This is a simplified checkpoint: the snapshot's LSN plays the role of the redo point in lesson 20, and the snapshot file stands in for the data files. It is not an MVCC snapshot from lesson 19.
- **Recovery.** Load the snapshot. Read log records in order until the first one that is incomplete or fails its checksum. Replay the changes of each transaction that has a `commit` record and an LSN newer than the snapshot. Cut the log back to the last good record. A torn log record at the tail is a different problem from the torn data pages in lesson 20, which PostgreSQL repairs with full-page writes.

The crash test runs a child process that executes random transactions on 40 keys. Before each commit the child prints `BEGIN <changes>`, and after `commit()` returns it prints `ACK`, which plays the role of the reply to the client. The child dies with `os._exit(1)` at a randomly chosen point:

| Crash point | What is on disk |
| --- | --- |
| `put: torn record` (also `del`, `commit`) | half of a log record |
| `put: written, not fsynced` (also `del`, `commit`) | the full record, in the OS page cache |
| `commit returned, not yet acknowledged` | a durable commit the client never heard about |
| `checkpoint: temp file written` | a partial `snapshot.json.tmp` |
| `checkpoint: snapshot renamed, log not emptied` | a new snapshot and an old log |

The parent then runs recovery on the files and compares the result with the acknowledged transactions. Each trial runs 3 rounds of crash and restart on the same directory, so recovery also has to cope with leftovers from earlier crashes.

## Steps

1. **Look inside the log.** The demo writes four transactions with a checkpoint after the second, then leaves a change without a commit and half a record at the end.

   ```bash
   python3 walkv.py demo
   ```

   Expected output (real run):

   ```text
   Snapshot (snapshot.json): {"lsn": 6, "tx": 2, "data": {"alice": 70, "bob": 80}}

   Log (wal.log), 232 bytes:
   lsn  txn  record
   ---  ---  -------------
     7    3  delete bob
     8    3  COMMIT
     9    4  put carol = 5
    10    4  COMMIT
    11   99  put alice = 0
   then 9 bytes that do not form a record (torn header)

   Recovery report:
   field               value
   ------------------  -----------
   snapshot_lsn                  6
   records                       5
   skipped                       0
   txns_replayed                 2
   uncommitted_txns              1
   tail_bytes_dropped            9
   stop_reason         torn header
   next_txn                    100

   Recovered table: {"alice": 70, "carol": 5}
   Log after recovery: 223 bytes (torn tail cut off)
   ```

   The snapshot covers LSNs up to 6, so the log only holds what happened after the checkpoint. Recovery replays transactions 3 and 4. Transaction 99 has a change but no commit, so `alice = 0` is never applied. The last 9 bytes are less than a header, so recovery stops there and cuts them off.

2. **Crash the store 60 times.**

   ```bash
   python3 walkv.py crash-test
   ```

   Expected output (real run, about 6 seconds, abridged):

   ```text
   Crash test: 20 trials x 3 rounds, 30 txns per round, mode: process crash (OS keeps written bytes)

   trial  round  crash point                            acked  replayed  log ended by  bytes cut  verdict
   -----  -----  -------------------------------------  -----  --------  ------------  ---------  -------
       1      1  clean exit                                30         0  clean end             0  ok
       1      2  commit returned, not yet acknowledged      7         8  clean end             0  ok
       1      3  commit: written, not fsynced               3        12  clean end             0  ok
       2      1  clean exit                                30         0  clean end             0  ok
       2      2  clean exit                                30         0  clean end             0  ok
       2      3  commit: torn record                        3         3  torn payload         19  ok
       3      1  put: written, not fsynced                 20         0  clean end             0  ok
   ...
   Crash points hit:
   crash point                                    rounds
   ---------------------------------------------  ------
   clean exit                                         19
   commit returned, not yet acknowledged               9
   checkpoint: temp file written                       8
   ...

   Verdicts: 60 ok
   ```

   `acked` is how many transactions the client was told about in that round. `replayed` is how many committed transactions recovery found in the log after the snapshot. `ok` means the recovered table equals the result of every acknowledged transaction, optionally plus the one in flight. That one is allowed: in trial 1 round 2, the commit was durable but the process died before it could say so. The client saw an error or a timeout, and the change is there. That is why clients must be able to check or retry safely.

3. **Crash the machine, not just the process.** A process crash leaves written bytes in the OS page cache, and the OS writes them later. A power cut loses anything not fsynced. `--power-loss` simulates that: after a crash, it cuts the log back to the last fsynced size plus a random part of the unsynced bytes.

   ```bash
   python3 walkv.py crash-test --power-loss
   ```

   ```text
   trial  round  crash point                            acked  replayed  log ended by  bytes cut  verdict
   -----  -----  -------------------------------------  -----  --------  ------------  ---------  -------
       1      3  commit: written, not fsynced               3        11  torn payload         38  ok
       2      3  commit: torn record                        3         3  torn payload         72  ok
   ...
   Verdicts: 60 ok
   ```

   Now records are cut in random places, and recovery still ends correctly every time. Compare trial 1 round 3 with step 2: the commit record that was written but not fsynced survived a process crash (12 replayed) but not a power cut (11 replayed). Both are correct, because that transaction was never acknowledged.

## Break it

1. **Acknowledge before fsync.** Skip the fsync on commit.

   ```bash
   python3 walkv.py crash-test --no-fsync
   python3 walkv.py crash-test --no-fsync --power-loss
   ```

   ```text
   Verdicts: 60 ok
   ```

   ```text
   Crash test: 20 trials x 3 rounds, 30 txns per round, mode: power loss (unsynced bytes may vanish); BROKEN: no_fsync

   trial  round  crash point                           acked  replayed  log ended by  bytes cut  verdict
   -----  -----  ------------------------------------  -----  --------  ------------  ---------  -------------------------
       1      2  commit returned, not yet acknowledged      7         1  torn payload        869  LOST 6 acked txns missing
       3      1  put: written, not fsynced                24         0  torn payload        724  LOST 4 acked txns missing
   ...
   Verdicts: 24 LOST, 36 ok
   ```

   With process crashes only, removing fsync changes nothing: the OS still has the bytes. This is why the bug survives testing. With power loss, 24 of 60 rounds lose transactions the client was told were committed. Settings that relax commit durability, such as PostgreSQL's `synchronous_commit = off`, make this trade on purpose: a small window of recent commits (up to about 3 × `wal_writer_delay`) can be lost in exchange for faster commits, but the database stays consistent.

2. **Replay changes that never committed.**

   ```bash
   python3 walkv.py crash-test --apply-uncommitted
   ```

   ```text
   trial  round  crash point                 acked  replayed  log ended by  bytes cut  verdict
   -----  -----  --------------------------  -----  --------  ------------  ---------  -------
       5      2  put: written, not fsynced      18         8  clean end             0  PARTIAL
       7      2  put: torn record               19         9  torn payload         26  PARTIAL
   ...
   Verdicts: 6 PARTIAL, 54 ok
   ```

   Recovery now applies each change as soon as it reads it. When the crash hits in the middle of a multi-change transaction, the first change is applied and the rest are not: a partial transaction, which breaks atomicity. The changes reach the log before the commit record on purpose, so recovery must wait for the commit record. (Rows shown are filtered from `--show 60`.)

3. **Leave the torn tail in place.** Turn off checkpoints so the log keeps growing across rounds, and skip the truncation step in recovery.

   ```bash
   python3 walkv.py crash-test --no-truncate-tail --checkpoint-every 1000
   ```

   ```text
   trial  round  crash point                  acked  replayed  log ended by       bytes cut  verdict
   -----  -----  ---------------------------  -----  --------  -----------------  ---------  -------------------------
       6      2  commit: torn record             16        30  torn payload              19  ok
       6      3  clean exit                      30        30  checksum mismatch       4306  LOST 30 acked txns missing
   ...
   Verdicts: 9 LOST, 51 ok
   ```

   In round 2 the crash left half a record. Recovery read correctly up to it but left it there. Round 3 then appended 30 good transactions after the garbage. On the next recovery, the old half-record's length field swallows the start of the new records, the checksum does not match, and recovery stops there. Everything after is lost, even though it was fsynced and acknowledged. The checksum did its job by refusing garbage. Cutting the log back to the last good record is what keeps new records reachable.

## Questions

1. In step 2, why is "commit returned, not yet acknowledged" counted as `ok` when the recovered table has one more transaction than the client was told about?
2. The checkpoint fsyncs the temporary file before the rename, and fsyncs the directory after it. What could go wrong without each one?
3. After a crash in "checkpoint: snapshot renamed, log not emptied", the log holds records that the snapshot already includes. Why does recovery not apply them twice?
4. The store gets transaction ids from the snapshot and the log after a restart. An earlier version of this lab restarted them at 1 after each restart and failed the crash test now and then. Why?
5. Every commit pays for one fsync. How do real databases commit thousands of transactions per second on a disk that does far fewer fsyncs per second?

## Solution notes

1. The commit record was fsynced, so the transaction is committed. The client never got the reply, so from its point of view the outcome is unknown, not failed. A correct client treats "no reply" as "maybe" and checks, or retries with an idempotency key. Recovery must not undo a durable commit just because the reply was lost.
2. Without the file fsync, the rename can reach the disk before the file's contents, and a power cut leaves `snapshot.json` empty or partial. Without the directory fsync, the rename itself may not be durable, so after a power cut the old snapshot is back while the log has already been emptied, and the transactions in between are lost.
3. Every record has an LSN, and the snapshot stores the last LSN it includes. Recovery skips records with an LSN at or below it. Replaying "put" twice would be harmless here, but replaying "add 1 to x" would not, so engines compare LSNs, which makes replay idempotent even for such records. PostgreSQL and ARIES both store a page LSN in every data page and skip records at or below it.
4. Records from an earlier crashed transaction can stay in the log, with no commit record. If a new transaction reused the same id and committed, recovery would treat the old orphaned changes as part of the new transaction and apply them. Ids, like LSNs, must never repeat for the life of the log.
5. Group commit. Transactions that reach the commit point at about the same time share one fsync: the log writer flushes once and wakes every transaction whose commit record is now durable. Batteries or capacitors on enterprise disks and RAID controllers can also make fsync fast, because the device can safely acknowledge from its cache.
