---
title: "Storage engine internals"
slug: 07-storage-engine-internals
order: 7
stage: A
module: foundations
summary: "Explain how databases store and find data on disk with pages, B-trees, LSM-trees and a write-ahead log, and use indexes and query plans to make queries fast."
level: intermediate
estimatedMinutes: 60
status: draft
prerequisites: [06-data-models-and-transactions]
objectives:
  - "Explain how a write-ahead log provides atomicity and durability and how recovery uses it"
  - "Compare B-trees and LSM-trees in terms of write, read and space amplification"
  - "Calculate B-tree depth and index size for a given row count and page size"
  - "Design primary, secondary, composite and covering indexes for a set of queries"
  - "Diagnose a slow query by reading its query plan"
tags: [databases, storage, b-tree, lsm-tree, indexes, query-plans]
related:
  - ../labs/03-indexes-and-query-plans.md
  - ../projects/foundation-url-shortener/README.md
  - ../case-studies/01-url-shortener.md
slides: ../slides/07-storage-engine-internals.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A URL shortener's dashboard has a "My links" page. With 10,000 links in the table it loads in 4 ms. A year later, with 300 million links, it takes 9 seconds, and while it runs the database's disk is saturated, so redirects for everyone else slow down too. Nothing in the code changed. The query was always reading every row in the table; at small sizes that was cheap enough to hide.

One `CREATE INDEX` statement brings the page back to a few milliseconds. This lesson explains why, what that index costs on every write, and when a different storage engine fits better. Storage engines are where the guarantees of lesson 6 meet the physical facts of lesson 3.

## Mental model

Think of a reference book. Reading it cover to cover to find one topic is a *full scan*; the sorted index at the back finds the page in a few steps, like a *B-tree index*. A newsroom receiving thousands of corrections an hour cannot reprint per correction, so it keeps a notebook of corrections and merges it into a new edition nightly; readers check the notebook first. That is an *LSM-tree*. And an editor who journals each intended change before making it can finish or undo it after a power cut: that is the *write-ahead log*.

Precisely: **a storage engine is the component of a database that lays out data and indexes on disk and in memory, executes reads and writes against them, and uses a log to recover a consistent state after a crash.** The two dominant designs are **B-trees**, which update sorted pages in place, and **log-structured merge trees (LSM-trees)**, which buffer writes in memory and write immutable sorted files that are merged in the background.

## How it works

### Pages: the unit of I/O

Disks and SSDs read and write in blocks, and databases organize storage into fixed-size **pages** that are read and written as a whole. Common defaults: 8 KB in PostgreSQL, 16 KB in MySQL InnoDB, 4 KB in SQLite. Reading one 100-byte row means reading its whole page. A **buffer pool** (or page cache) keeps recently used pages in memory, so hot data is served at memory speed and only misses go to disk.

This has a key consequence: performance depends on **how many pages** a query touches, and whether those pages are already in memory, much more than on how many rows it returns.

### The write-ahead log

A database cannot safely overwrite pages in place and hope nothing crashes mid-write. Instead it uses a **write-ahead log (WAL)**: an append-only file recording every change *before* the change is applied to data pages.

1. A transaction's changes are appended to the WAL in memory.
2. On commit, the WAL is flushed to stable storage with `fsync`. Only then is success returned. This is **durability**.
3. Modified data pages ("dirty pages") stay in the buffer pool and are written to their home locations later, in the background, at a **checkpoint**.
4. After a crash, recovery reads the WAL from the last checkpoint, **redoes** committed changes that had not reached data pages, and ignores or **undoes** changes from transactions that never committed. This is **atomicity**.

```mermaid
sequenceDiagram
    participant App as Transaction
    participant BP as Buffer pool (memory)
    participant WAL as WAL file (disk)
    participant Data as Data files (disk)
    App->>BP: UPDATE row (modify page in memory)
    App->>WAL: append change record
    App->>WAL: COMMIT record + fsync
    WAL-->>App: durable, return success
    Note over BP,Data: later, at checkpoint
    BP->>Data: write dirty pages
    Note over WAL,Data: after a crash, replay WAL from last checkpoint
```

Notice that the only synchronous disk write on commit is a small sequential append to the log; the expensive random page writes happen later and can be batched.

Because `fsync` is slow (tens of microseconds to milliseconds), databases use **group commit**: many transactions committing at the same moment share one flush. The WAL also feeds replication: replicas apply the same log stream (lesson 12).

### B-trees

A **B-tree** (strictly, most databases use the B+-tree variant) keeps keys in sorted order in a tree of pages. Internal pages hold keys and pointers to child pages; leaf pages hold keys plus either the row itself or a pointer to it. Leaves are linked to their neighbors so range scans can walk sideways.

```mermaid
flowchart TD
    R["Root page<br/>keys: g | p"] --> A["Internal: a-f<br/>keys: c | e"]
    R --> B["Internal: g-o<br/>keys: j | m"]
    R --> C["Internal: p-z<br/>keys: s | v"]
    B --> L1["Leaf: g h i"]
    B --> L2["Leaf: j k l"]
    B --> L3["Leaf: m n o"]
    L1 -.next.-> L2
    L2 -.next.-> L3
```

Notice that a lookup follows one path from root to leaf, so the cost is the tree's height, and the linked leaves make range queries a sequential walk.

Each page holds hundreds of keys, so the **fanout** is high and the tree is shallow. To find key `k`, read the root, choose a child by comparing keys, and repeat until you reach a leaf. An insert finds the right leaf and adds the key; if the leaf is full it **splits** into two half-full pages and pushes a separator key up to the parent. Updates modify the page in place (through the buffer pool and WAL).

Strengths: predictable lookups, efficient range scans, each key in one place. Weaknesses: random writes and rewriting a whole page to change a few bytes.

### LSM-trees

An **LSM-tree** turns random writes into sequential ones.

1. A write is appended to a WAL (for durability) and inserted into an in-memory sorted structure, the **memtable**.
2. When the memtable reaches a size limit (for example 64 MB), it is written to disk as an immutable, sorted file called an **SSTable** (sorted string table). This is one sequential write.
3. Over time, many SSTables accumulate. A background **compaction** process merges them, keeping only the newest version of each key and dropping deleted keys (deletes are written as markers called **tombstones**).
4. A read checks the memtable, then SSTables from newest to oldest, stopping at the first match. To avoid opening every file, each SSTable has a **Bloom filter**, a compact bit array that answers "definitely not here" or "maybe here." With about 10 bits per key, the false-positive rate is about 1%.

Two main compaction strategies:

- **Size-tiered:** merge several similar-sized SSTables into one larger one. Lower write cost, but more files to check on read and up to 2x temporary disk space during a merge.
- **Leveled:** organize files into levels L0, L1, L2, ..., each about 10 times larger than the previous, with non-overlapping key ranges inside each level from L1 down. Reads check at most one file per level; space overhead is low (about 10%); but data is rewritten more often.

Examples: RocksDB, LevelDB, Apache Cassandra, ScyllaDB and HBase use LSM designs. PostgreSQL, MySQL InnoDB and SQLite use B-trees.

### Amplification: the three costs

Every storage engine trades among three kinds of amplification:

- **Write amplification:** bytes written to disk ÷ bytes the application wrote. A B-tree that rewrites an 8 KB page to change a 100-byte row has a page-level write amplification of about 82 for that write (before batching). An LSM rewrites data during each compaction it passes through.
- **Read amplification:** disk reads per logical read. A B-tree point lookup reads one page per level not in cache. An LSM may check several files, though Bloom filters skip most.
- **Space amplification:** bytes on disk ÷ bytes of live data. B-trees leave pages partly empty after splits (often 60-80% full). LSMs keep obsolete versions until compaction removes them.

| | B-tree | LSM-tree (leveled) |
|---|---|---|
| Write pattern | Random in-place page writes | Sequential appends and merges |
| Write amplification | Moderate to high for small random updates | Typically 10-30x from compaction |
| Read amplification (point) | Tree height, usually 1-2 misses | Memtable + one file per level, Bloom filters help |
| Range scans | Excellent (linked leaves) | Good, merges across levels |
| Space amplification | Fragmentation from half-full pages | ~1.1x leveled, up to ~2x size-tiered |
| Latency predictability | Steady | Compaction can cause spikes |
| Typical fit | Read-heavy, transactional, mixed workloads | Write-heavy ingestion, time series, large datasets on SSD |

The RUM conjecture (Athanassoulis et al., 2016) states that you cannot minimize **R**ead, **U**pdate and **M**emory (space) overheads at the same time; optimizing two costs the third.

### Indexes

An **index** is an extra data structure, usually a B-tree, that maps column values to rows so the engine can avoid a full scan.

- **Primary index:** organized by the primary key. In a *clustered* layout (InnoDB, SQLite rowid tables) the table rows themselves live in the primary-key B-tree, so a primary-key lookup reaches the row directly. In a *heap* layout (PostgreSQL) rows sit in an unordered heap file and every index, including the primary key, points to a row location.
- **Secondary index:** on non-key columns, such as `owner_id`. Its leaves store the indexed value plus a pointer to the row (a row ID or the primary key). Using it usually costs two lookups: the index, then the row.
- **Composite index:** on several columns, such as `(owner_id, created_at)`. Entries are sorted by the first column, then the second within it. It serves queries that filter on a **leftmost prefix**: `owner_id = ?` or `owner_id = ? AND created_at > ?`, and sorts by `created_at` within one owner for free. It does not help a query on `created_at` alone.
- **Covering index:** an index that contains every column a query needs, so the engine answers from the index without visiting the table (an *index-only scan*). PostgreSQL lets you add non-key payload columns with `INCLUDE`.
- **Unique index:** enforces that no two rows share the value, which is how the constraints of lesson 6 are implemented.

Every index speeds up some reads and slows every write that touches its columns, and it takes disk and buffer-pool memory. Index for the queries you actually run.

### Query plans

The **query planner** chooses how to execute SQL: which index to use, in what order to join tables, whether to sort. It estimates costs from table statistics. `EXPLAIN` shows the chosen plan; PostgreSQL's `EXPLAIN ANALYZE` also runs the query and reports actual row counts and times.

In SQLite, `EXPLAIN QUERY PLAN` reports lines such as:

- `SCAN links`: full table scan, reads every row.
- `SEARCH links USING INDEX idx_links_owner_created (owner_id=?)`: index seek, then fetch rows.
- `SEARCH links USING COVERING INDEX ...`: index-only, no table access.
- `USE TEMP B-TREE FOR ORDER BY`: the result is sorted separately, which costs time and memory.

(Older SQLite versions print `SCAN TABLE links` and `SEARCH TABLE links`; the meaning is the same.)

What to look for: full scans on large tables in hot queries, separate sort steps that an index could eliminate, and large gaps between estimated and actual rows (stale statistics, fixed with `ANALYZE`).

### Block storage vs object storage

Databases run on **block storage**: a disk (local NVMe, or a network volume such as a cloud block volume) addressed by block number, with a filesystem on top. It supports small random reads and in-place writes with sub-millisecond latency, which pages and WALs need.

**Object storage** (Amazon S3, Google Cloud Storage, Azure Blob Storage) stores whole immutable objects addressed by key over HTTP. It is very durable, cheap per GB and nearly unlimited in size, but has higher per-request latency (tens of milliseconds) and no in-place partial updates. Use it for blobs, backups and exported logs, not for a database's live pages. Some LSM-style engines keep their immutable SSTables in object storage with a local cache. Lesson 13 covers object storage in depth.

## Worked example

**B-tree depth for 1 billion rows.** Secondary index on a 64-bit `owner_id` with an 8-byte row pointer, in 8 KB pages.

- Entry size including per-item overhead: about 20 bytes. Raw capacity: `8,192 ÷ 20 ≈ 409` entries per page.
- Pages are about 70-75% full in practice, so use **fanout ≈ 300**.
- Leaf pages: `1,000,000,000 ÷ 300 ≈ 3,333,334`.
- Level above leaves: `3,333,334 ÷ 300 ≈ 11,112` pages. Next: `11,112 ÷ 300 ≈ 38`. Then one root.
- Height: **4 levels** (root, 38, 11,112, 3,333,334). Check: `300^4 = 8.1 × 10^9 ≥ 10^9`, while `300^3 = 2.7 × 10^7` is too small.

Index size: leaves are `3,333,334 × 8 KB ≈ 27.3 GB`; internal pages are `(1 + 38 + 11,112) × 8 KB ≈ 91 MB`. The internal pages fit easily in memory, so a point lookup costs **about one disk read** (the leaf), roughly 100 µs on an NVMe SSD, plus one more read for the table row if the index is not covering.

**The slow "My links" query.** Table `links` has 300 million rows of about 250 bytes, so about `300,000,000 × 250 B = 75 GB`. Without an index, `WHERE owner_id = 42` scans the whole table. At an optimistic 1 GB/s sequential read, that is `75 GB ÷ 1 GB/s = 75 s` if the data is not cached, which is why the page took seconds and starved other queries. With `(owner_id, created_at)`, the database descends 4 levels and reads 50 adjacent leaf entries plus up to 50 row fetches: about 50 random reads at 100 µs, or about **5 ms** cold, and under 1 ms when cached.

**Write cost of an extra index.** Each link insert updates the primary index plus each secondary index. With 2 secondary indexes, one insert writes to 3 B-trees. At 17.4 inserts/s peak (lesson 3) that is about 52 index updates per second, which is negligible. The same choice on a table taking 50,000 inserts/s would mean 150,000 index updates per second, and then the index count becomes a real design decision.

**LSM write amplification for an ingestion workload.** A metrics service writes 50 GB/day of new data into a leveled LSM with a measured write amplification of 20. The SSD absorbs `50 GB × 20 = 1 TB/day`. A 3.84 TB drive rated at 1 drive write per day tolerates 3.84 TB/day, so the drive is within its endurance rating at about 26% of it. If traffic grows 4x, endurance becomes a constraint; switching to size-tiered compaction or adding nodes would be the response.

## Trade-offs and failure modes

| Decision | Benefit | Cost or risk |
|---|---|---|
| More indexes | Faster reads for more query shapes | Slower writes, more disk, more memory pressure |
| Covering index | Index-only reads, fewer I/Os | Larger index; must change when queries change |
| B-tree engine | Steady reads, good for transactions | Random write load; page splits and fragmentation |
| LSM engine | High write throughput, compact on disk | Compaction spikes, read amplification, tuning effort |
| Frequent `fsync` per commit | Strong durability | Lower commit throughput; use group commit |
| Relaxed durability (async commit) | Higher throughput | Last few milliseconds of commits lost on crash |

Failure modes: compaction falling behind write rate so SSTables pile up and reads slow down; a disk filling with WAL because a replica or checkpoint stalled; queries silently switching to full scans after statistics go stale; an index on a low-selectivity column (such as `status` with three values) that the planner ignores; and `UPDATE`-heavy tables bloating with dead row versions until vacuum or compaction catches up.

## Common mistakes

- Adding an index for every column "just in case," then wondering why writes slowed down.
- Creating a composite index in the wrong column order, so it cannot serve the query's leftmost prefix.
- Assuming the database uses an index without checking the query plan.
- Using `OFFSET` deep pagination and blaming the index (lesson 5).
- Treating LSM stores as free writes without budgeting compaction I/O and disk headroom.
- Putting a database's data files on object storage, or serving user images from database blobs.
- Disabling `fsync` for benchmarks and forgetting to re-enable it.

## Try it

In Python's standard library (no install), watch a query plan change:

```python
import sqlite3
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE links(code TEXT PRIMARY KEY, owner_id INTEGER NOT NULL,"
           " long_url TEXT NOT NULL, created_at INTEGER NOT NULL)")
q = ("SELECT code, created_at FROM links WHERE owner_id = 42 "
     "ORDER BY created_at DESC LIMIT 50")
plan = lambda: [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + q)]
print(plan())
db.execute("CREATE INDEX idx_owner_created ON links(owner_id, created_at)")
print(plan())
db.execute("CREATE INDEX idx_owner_created_code ON links(owner_id, created_at, code)")
print(plan())
```

Expected: first a full scan plus a temporary B-tree for `ORDER BY`; then `SEARCH ... USING INDEX idx_owner_created (owner_id=?)` with no sort step; then `USING COVERING INDEX idx_owner_created_code`. [Lab 03: Indexes and query plans](../labs/03-indexes-and-query-plans.md) loads a million rows and times each version.

## Knowledge check

1. Why does a database flush the WAL, not the data pages, before acknowledging a commit?

<details><summary>Answer</summary>

The WAL is a small sequential append, so one `fsync` (shared by group commit) makes the transaction durable cheaply. Data pages are scattered random writes; they can be written later because, after a crash, recovery replays the WAL to reconstruct any committed change that had not reached its page.

</details>

2. A B-tree has a fanout of 500. How many levels are needed for 100 million keys?

<details><summary>Answer</summary>

`500^2 = 250,000` is too small; `500^3 = 125,000,000 ≥ 100,000,000`. So 3 levels. With the root and the second level cached, a lookup needs about one disk read.

</details>

3. You have a composite index on `(country, city, created_at)`. Which of these can use it efficiently: (a) `WHERE country='IN' AND city='Pune'`, (b) `WHERE city='Pune'`, (c) `WHERE country='IN' ORDER BY city`?

<details><summary>Answer</summary>

(a) and (c) use a leftmost prefix (`country`, then `city`), so they can seek and read in index order. (b) skips the first column, so the index cannot seek on `city` alone; the planner would scan the whole index or the table.

</details>

4. Why does an LSM-tree generally accept writes faster than a B-tree, and what does it pay for that?

<details><summary>Answer</summary>

It buffers writes in a memtable and flushes them as sequential, immutable SSTables, avoiding random in-place page writes. It pays with background compaction I/O (write amplification), reads that may check several files (read amplification, mitigated by Bloom filters), temporary space for obsolete versions, and possible latency spikes when compaction falls behind.

</details>

5. A query plan shows `SCAN orders` for `SELECT * FROM orders WHERE customer_id = ?` on a 200-million-row table. List two possible causes and fixes.

<details><summary>Answer</summary>

No index on `customer_id`: create one. An index exists but the planner thinks it is not selective (stale statistics or a skewed value): run `ANALYZE` and recheck. Other causes include a type mismatch or a function on the column (`WHERE CAST(customer_id AS TEXT) = ?`) that prevents index use; rewrite the predicate to match the indexed column and type.

</details>

## Summary

- Databases read and write fixed-size pages; performance depends on pages touched and cache hits.
- The WAL makes commits durable with one sequential flush and lets recovery restore atomicity.
- B-trees update sorted pages in place: shallow, steady reads and great range scans.
- LSM-trees buffer and merge immutable files: fast writes, at the cost of compaction and read amplification.
- Indexes (primary, secondary, composite, covering) trade write cost and space for read speed; respect the leftmost prefix.
- Read query plans to confirm index use; keep block storage for live data and object storage for blobs.

## Further reading

- Rudolf Bayer and Edward McCreight, ["Organization and Maintenance of Large Ordered Indexes", *Acta Informatica* 1972](https://doi.org/10.1007/BF00288683): the original B-tree paper.
- Patrick O'Neil et al., ["The Log-Structured Merge-Tree (LSM-Tree)", *Acta Informatica* 1996](https://doi.org/10.1007/s002360050048): the original LSM-tree paper.
- C. Mohan et al., ["ARIES: A Transaction Recovery Method...", *ACM TODS* 1992](https://doi.org/10.1145/128765.128770): the classic write-ahead logging and recovery algorithm.
- Manos Athanassoulis et al., ["Designing Access Methods: The RUM Conjecture", EDBT 2016](https://openproceedings.org/2016/conf/edbt/paper-12.pdf): the read/update/memory trade-off.
- [SQLite documentation: EXPLAIN QUERY PLAN](https://www.sqlite.org/eqp.html) and [PostgreSQL documentation: Using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html): how to read query plans.
- [RocksDB wiki: Leveled Compaction](https://github.com/facebook/rocksdb/wiki/Leveled-Compaction): an official description of leveled compaction and its amplification.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapter 3: storage and retrieval, comparing log-structured and page-oriented engines.

## Next

Stage A ends here. Test yourself with [Checkpoint 01](../assessments/checkpoint-01.md), then continue to [Lesson 08: Caching](../lessons/08-caching.md). Measure indexes yourself in [Lab 03: Indexes and query plans](../labs/03-indexes-and-query-plans.md) and bring everything together in the [foundation URL shortener project](../projects/foundation-url-shortener/README.md).
