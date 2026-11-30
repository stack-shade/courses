---
title: "Storage engines and indexes"
slug: "08-storage-engines-and-indexes"
number: 8
module: "data"
summary: "B-trees, LSM-trees, write-ahead logs and secondary indexes, and how they shape read and write cost."
objectives:
  - "Compare B-tree and LSM-tree read, write and space amplification"
  - "Explain why a write-ahead log makes writes durable"
  - "Design indexes for a query and read a query plan"
prerequisites: ["06-data-modeling-and-database-choice", "07-transactions-and-isolation"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Log-Structured Merge-Tree (O'Neil et al., 1996)"
    url: "https://www.cs.umb.edu/~poneil/lsmtree.pdf"
  - title: "Designing Access Methods: The RUM Conjecture (Athanassoulis et al., EDBT 2016)"
    url: "https://stratos.seas.harvard.edu/files/stratos/files/rum.pdf"
  - title: "RocksDB wiki: Leveled compaction"
    url: "https://github.com/facebook/rocksdb/wiki/Leveled-Compaction"
  - title: "PostgreSQL documentation: Write-Ahead Logging (WAL)"
    url: "https://www.postgresql.org/docs/current/wal-intro.html"
  - title: "PostgreSQL documentation: Using EXPLAIN"
    url: "https://www.postgresql.org/docs/current/using-explain.html"
  - title: "PostgreSQL documentation: Multicolumn indexes"
    url: "https://www.postgresql.org/docs/current/indexes-multicolumn.html"
---

## Why this matters

A team runs an event-tracking service. Each user action is a 100-byte record keyed by `(device_id, timestamp)`. The service ingests 20,000 records per second and holds about 1 billion recent records, roughly 100 GB of raw data. It serves point lookups and "last hour for one device" range reads.

On a B-tree-based relational database, reads are fast, but the disks report about 100 MB/s of writes while the application writes 2 MB/s, and the SSDs' write endurance is draining far faster than planned. An LSM-tree store cuts device writes several-fold, but range scans get slower and disk usage swings during compaction.

Both engines are doing what they are designed to do. Every engine pays on reads, writes or space. The skill is to put numbers on those three costs, and to design indexes so the important queries touch as few pages as possible.

## Mental model

Every durable write follows the same path: append to a log so it cannot be lost, apply it in memory so it can be read, and later write it into an on-disk structure organised for lookups.

```mermaid
flowchart LR
    W["Write"] --> LOG["Append to write-ahead log"]
    LOG --> MEM["Apply in memory"]
    MEM --> ACK["Acknowledge commit"]
    MEM -.->|"later, in background"| DISK["On-disk structure"]
    R["Read"] --> MEM
    R --> DISK
```

Engines differ in the on-disk structure. A **B-tree** keeps one sorted tree of fixed-size pages, updated in place. An **LSM-tree** (log-structured merge-tree) writes sorted, immutable files and merges them later. Three numbers describe any engine:

- **Read amplification**: storage reads per logical read.
- **Write amplification**: bytes written to storage per byte the application writes.
- **Space amplification**: bytes on disk per byte of live data.

The RUM conjecture (Athanassoulis and colleagues, 2016) says an access method can optimise at most two of read cost, update cost and memory or space overhead.

## The write-ahead log

### Why a log makes writes durable

Disks write in blocks, and a crash can leave a data page half-written or leave some modified pages on disk and others only in memory. The write-ahead log (WAL) solves this with one rule: **the description of a change must reach stable storage before the changed data pages do**.

```mermaid
sequenceDiagram
    participant C as Client
    participant DB as Database
    participant L as WAL on disk
    participant P as Data pages
    C->>DB: COMMIT
    DB->>L: append change records and commit record
    DB->>L: fsync
    L-->>DB: durable
    DB-->>C: committed
    DB->>P: write dirty pages later at checkpoint
```

Notice that the client is acknowledged after the log fsync, not after the data pages are written. Log appends are small and sequential; page writes are random and large, and are batched later. After a crash, the database replays the log from the last checkpoint, so nothing acknowledged is lost.

### What the log costs

- **Fsync latency per commit.** Tens of microseconds on an SSD with power-loss protection; milliseconds on storage without it or on network block storage (typical ranges; measure your hardware).
- **Group commit.** Commits that arrive together share one fsync, so commit throughput can far exceed 1 / fsync time.
- **Full-page images.** With PostgreSQL's default `full_page_writes = on`, the first change to a page after each checkpoint logs the whole page so a torn page can be repaired. Frequent checkpoints mean more WAL.
- **Relaxing durability.** PostgreSQL's `synchronous_commit = off` acknowledges before the fsync. A crash can lose the last fraction of a second of commits but cannot corrupt the database: fine for loss-tolerant data, dangerous for money.

Replication (lesson 09) ships this same log to other machines.

## B-trees

### Structure

A B-tree stores keys in fixed-size pages (8 KB in PostgreSQL, 16 KB by default in InnoDB). Internal pages hold keys and child pointers; leaves hold rows or pointers to them. Each page holds hundreds of keys, so the tree is shallow.

```mermaid
flowchart TD
    ROOT["Root page"] --> I1["Internal page: keys 1 to 5M"]
    ROOT --> I2["Internal page: keys 5M to 10M"]
    I1 --> L1["Leaf page"]
    I1 --> L2["Leaf page"]
    I2 --> L3["Leaf page"]
    I2 --> L4["Leaf page"]
    L1 -.->|"sibling link"| L2
    L2 -.->|"sibling link"| L3
    L3 -.->|"sibling link"| L4
```

A lookup walks root to leaf. A range scan finds the first leaf and follows sibling links; it touches pages, not rows, so 50 matching rows on 2 leaves cost 2 page reads.

### Sizing one: height and cache

Take 1 billion rows of about 100 bytes in a B-tree with 8 KB pages (illustrative, ignoring per-row overhead differences between engines):

- A leaf holds about 64 rows after page overhead and free space, so there are about 1,000,000,000 / 64 ≈ 15.6 million leaf pages, or about 125 GB.
- An internal page holds about 400 keys with pointers (16-byte keys plus pointers and overhead), so the levels above the leaves have 15.6 M / 400 ≈ 39,000 pages, then 39,000 / 400 ≈ 98 pages, then 1 root.
- Height: 4 levels. The internal pages total about 39,100 × 8 KB ≈ 320 MB.

```anim
{
  "type": "table",
  "title": "Build the B-tree for 1 billion rows, bottom up",
  "columns": ["Level", "Entries per page", "Pages", "Size"],
  "frames": [
    { "rows": [["Leaves", "64 rows", "15.6 M", "125 GB"]], "highlight": [[0, 2]], "caption": "1 billion rows at 64 per leaf need about 15.6 million leaf pages." },
    { "rows": [["Leaves", "64 rows", "15.6 M", "125 GB"], ["Level above", "400 keys", "39,000", "312 MB"]], "highlight": [[1, 2]], "caption": "400 keys per internal page: 15.6 M / 400 is about 39,000 pages." },
    { "rows": [["Leaves", "64 rows", "15.6 M", "125 GB"], ["Level above", "400 keys", "39,000", "312 MB"], ["Next level", "400 keys", "98", "784 KB"]], "highlight": [[2, 2]], "caption": "39,000 / 400 is about 98 pages." },
    { "rows": [["Leaves", "64 rows", "15.6 M", "125 GB"], ["Level above", "400 keys", "39,000", "312 MB"], ["Next level", "400 keys", "98", "784 KB"], ["Root", "98 keys", "1", "8 KB"]], "highlight": [[3, 2]], "caption": "98 pointers fit in one root page, so the tree has 4 levels." },
    { "rows": [["Leaves", "64 rows", "15.6 M", "125 GB"], ["Level above", "400 keys", "39,000", "312 MB"], ["Next level", "400 keys", "98", "784 KB"], ["Root", "98 keys", "1", "8 KB"]], "highlightRows": [1, 2, 3], "caption": "The internal levels total about 320 MB and stay cached." }
  ]
}
```

Notice how fast the levels shrink: each step up divides by 400, so only the 125 GB of leaves lives on disk.

That fits in memory, so a point lookup reads the upper 3 levels from cache and does **one** disk read for the leaf.

### Amplification

- **Read amplification:** about 1 disk read per point lookup when internal pages are cached; range scans read only the leaves that hold matching keys. B-trees are excellent for reads.
- **Write amplification:** changing one 100-byte row dirties an 8 KB page. If it is flushed before anything else on it changes, the device writes 8,192 bytes for 100 bytes of data, about 80×, plus WAL (and possibly a full-page image). Batching several changes per page before a flush reduces this, which happens for clustered keys, not for random keys over a large table.
- **Space amplification:** with random insertion order, page splits leave pages about 69% full on average (a classic analytical result, ln 2), so the tree is about 1 / 0.69 ≈ 1.45× the data. Sequential inserts fill pages almost completely. MVCC engines add dead row versions until cleanup runs (lesson 07).

## LSM-trees

### Structure

An LSM-tree buffers writes in an in-memory sorted table, the **memtable**. When it fills, it is written out as an immutable sorted file (an SSTable). Background **compaction** merges these files into larger sorted runs organised in levels, discarding overwritten values and deleted keys (deletes are written as markers called tombstones).

```mermaid
flowchart LR
    W["Writes"] --> WAL["WAL"]
    W --> MT["Memtable 64 MB"]
    MT -->|"flush"| L0["L0: overlapping files"]
    L0 -->|"compact"| L1["L1: 256 MB"]
    L1 -->|"compact"| L2["L2: 2.56 GB"]
    L2 -->|"compact"| L3["L3: 25.6 GB"]
    L3 -->|"compact"| L4["L4: 256 GB"]
```

```anim
{
  "type": "graph",
  "title": "A write's life in a leveled LSM-tree",
  "nodes": [
    { "id": "w", "label": "Write", "col": 0, "row": 1 },
    { "id": "wal", "label": "WAL", "col": 1, "row": 0 },
    { "id": "mt", "label": "Memtable 64 MB", "col": 1, "row": 2 },
    { "id": "l0", "label": "L0 files", "col": 2, "row": 2 },
    { "id": "l1", "label": "L1 256 MB", "col": 3, "row": 2 },
    { "id": "l2", "label": "L2 2.56 GB", "col": 4, "row": 2 },
    { "id": "l3", "label": "L3 25.6 GB", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "w", "to": "wal", "label": "append" },
    { "from": "w", "to": "mt", "label": "insert" },
    { "from": "mt", "to": "l0", "label": "flush" },
    { "from": "l0", "to": "l1", "label": "compact" },
    { "from": "l1", "to": "l2", "label": "compact" },
    { "from": "l2", "to": "l3", "label": "compact" }
  ],
  "frames": [
    { "active": ["w", "wal"], "edges": [["w", "wal"]], "status": { "wal": "write 1" }, "caption": "The write is appended to the WAL first, so it survives a crash." },
    { "active": ["w", "mt"], "edges": [["w", "mt"]], "status": { "wal": "write 1", "mt": "filling" }, "caption": "It is inserted into the sorted in-memory memtable and acknowledged." },
    { "active": ["mt", "l0"], "edges": [["mt", "l0"]], "status": { "mt": "full", "l0": "write 2" }, "caption": "At 64 MB the memtable is flushed as an immutable sorted file." },
    { "active": ["l0", "l1"], "edges": [["l0", "l1"]], "status": { "l1": "write 3" }, "caption": "Compaction merges L0 files into the single sorted run of L1." },
    { "active": ["l1", "l2"], "edges": [["l1", "l2"]], "status": { "l2": "up to 10x" }, "caption": "Merging down rewrites up to 10 times as many bytes in the next level." },
    { "active": ["l2", "l3"], "edges": [["l2", "l3"]], "status": { "l3": "up to 10x" }, "caption": "Each deeper merge repeats that cost: this is write amplification." }
  ]
}
```

Notice that every byte is written once to the WAL and once more at each level, which is where the 15 to 33× figure below comes from.

The sizes follow a common leveled configuration (RocksDB's long-standing defaults, usually tuned): 64 MB memtable, 256 MB first level, each level 10 times the previous (fanout T = 10). In **leveled compaction**, each level below L0 is one sorted run. In **size-tiered compaction**, a level holds several overlapping runs, merged when enough similar-sized runs accumulate.

### Amplification, worked for the same 100 GB

**Write amplification (leveled, T = 10).** Each byte is written once to the WAL, once when the memtable flushes to L0, roughly once more into L1, and then, at each later level, it is rewritten together with up to about T bytes already in the next level when its file is merged down. With L1 to L4 that is three level-to-level merges below L1:

- Rough worst case: 1 (WAL) + 1 (flush) + 1 (L0 to L1) + 3 × 10 ≈ 33×.
- Merges often overlap only part of the next level's data, so a typical figure is lower, closer to half: roughly 15 to 20×.

These are estimates; RocksDB reports measured values in its statistics. Size-tiered compaction lowers write amplification (about one rewrite per tier) at the cost of space and more runs to read.

**Read amplification.** A point lookup checks the memtable, then each L0 file, then one file per level. Each file has a **Bloom filter**, a compact in-memory structure that answers "definitely not here" or "maybe here". With 10 bits per key, the false-positive rate is about 1%. With 4 L0 files and 4 levels, a lookup consults about 8 filters, and expects about 1 real disk read plus 8 × 0.01 ≈ 0.08 wasted reads. The price is memory: 10 bits × 1 billion keys ≈ 1.25 GB of filters, which must stay cached to keep reads cheap.

Range scans are where LSM-trees pay. Bloom filters cannot help a range query, so the engine must merge iterators over the memtable, every L0 file and every level, here about 9 sorted runs, and skip obsolete versions as it goes.

**Space amplification (leveled).** If the last level holds about 90% of the data, upper levels contain at most about 11% extra in stale versions, so space is about 1.1× the live data. Size-tiered compaction can temporarily need about 2× during a large merge, because the old runs are kept until the merged run is complete. Dense immutable files also compress well.

### Side by side

| Cost (1 billion 100-byte keys, illustrative) | B-tree, 8 KB pages | LSM-tree, leveled, T = 10 |
|---|---|---|
| Point read | About 1 disk read with internal pages cached | About 1.08 disk reads with Bloom filters cached |
| Range scan | Sequential walk of matching leaves | Merge across about 9 sorted runs |
| Write amplification | Up to about 80× for random small updates, plus WAL | About 15 to 33× including WAL |
| Space amplification | About 1.45× for random inserts | About 1.1× (size-tiered: up to about 2× transiently) |
| Memory to stay fast | About 320 MB of internal pages | About 1.25 GB of Bloom filters plus index blocks |
| Background work | Checkpoints, vacuum or purge | Continuous compaction competing for disk bandwidth |

The pattern behind the numbers: B-trees optimise reads and range scans, and pay on random small writes. LSM-trees turn random writes into sequential ones and keep space tight, and pay on range reads and in background compaction.

## Indexes and query plans

### Primary and secondary indexes

The **primary index** decides how rows are located. In InnoDB the table itself is a B-tree clustered on the primary key, and every secondary index stores the primary key as its pointer, so a secondary lookup is two tree walks. In PostgreSQL the table is an unordered heap, and every index, including the primary key, points to a row's physical location.

Each index speeds some reads and adds write amplification to every write that changes its columns. PostgreSQL skips index maintenance for an update that changes no indexed column and fits on the same page (a HOT update), one reason not to index frequently changing columns.

### Designing a composite index

For a query, order the index columns as: **equality conditions first, then the range or sort column**. The index can only be used efficiently from its leftmost column onward.

| Query | Good index | Why |
|---|---|---|
| `WHERE project_id = ? AND status = ?` | `(project_id, status)` | Both equality; one contiguous range of entries |
| `WHERE project_id = ? ORDER BY due_date LIMIT 50` | `(project_id, due_date)` | Entries already sorted; read 50 and stop |
| `WHERE project_id = ? AND status = ? ORDER BY due_date` | `(project_id, status, due_date)` | Equalities pin a range, which is already in due-date order |
| `WHERE due_date < ?` alone | `(due_date)` | `(project_id, due_date)` does not help without `project_id` |
| Same as row 3, returning only `id, title` | `(project_id, status, due_date) INCLUDE (title)` | Covering index: answers from the index alone |

A **covering index** contains every column the query needs, so the engine can skip the table. In PostgreSQL this is an index-only scan, and it skips the heap only for pages that the visibility map marks as all-visible, which depends on vacuum keeping up.

### Reading a plan

## Worked example

**Scenario.** The task board query from lesson 06, on a PostgreSQL table of 9 million tasks (one shard; numbers illustrative):

```sql
SELECT id, title, due_date
FROM tasks
WHERE project_id = 812 AND status = 'open'
ORDER BY due_date
LIMIT 50;
```

**Step 1: read the current plan.** `EXPLAIN ANALYZE` runs the query and shows the chosen plan with actual times and rows; read it from the innermost node outward. With only a primary key on `id`:

```text
Limit  (cost=231043.11..231043.24 rows=50 width=52) (actual time=912.4..912.5 rows=50 loops=1)
  ->  Sort  (cost=231043.11..231043.61 rows=198 width=52) (actual time=912.4..912.4 rows=50 loops=1)
        Sort Key: due_date
        Sort Method: top-N heapsort  Memory: 32kB
        ->  Seq Scan on tasks  (cost=0.00..231036.53 rows=198 width=52) (actual time=0.9..912.1 rows=187 loops=1)
              Filter: ((project_id = 812) AND (status = 'open'::text))
              Rows Removed by Filter: 8999813
Planning Time: 0.2 ms
Execution Time: 912.6 ms
```

Read from the inside: a sequential scan reads all 9 million rows, throws away 8,999,813 of them, sorts the 187 survivors, and returns 50. About 0.9 s per board load. At 15,000 loads per second that is impossible.

**Step 2: design the index.** Two equality columns, then the sort column: `(project_id, status, due_date)`. The query also needs `title`, so include it to make the index covering.

```sql
CREATE INDEX CONCURRENTLY tasks_board_idx
ON tasks (project_id, status, due_date) INCLUDE (title);
```

`CONCURRENTLY` builds the index without blocking writes, which matters on a live table.

**Step 3: read the new plan.**

```text
Limit  (cost=0.56..48.91 rows=50 width=52) (actual time=0.031..0.118 rows=50 loops=1)
  ->  Index Only Scan using tasks_board_idx on tasks  (cost=0.56..191.98 rows=198 width=52) (actual time=0.030..0.109 rows=50 loops=1)
        Index Cond: ((project_id = 812) AND (status = 'open'::text))
        Heap Fetches: 3
Planning Time: 0.3 ms
Execution Time: 0.14 ms
```

No sort node, because the index already returns rows in `due_date` order; the scan stops after 50 entries. `Heap Fetches: 3` means three entries were on pages not yet marked all-visible, so the table was checked for those. Execution falls from about 912 ms to about 0.14 ms.

**Step 4: price the index.** Each index entry (three keys, the included title and per-entry overhead) is about 60 bytes, so 9 million rows add roughly 9 M × 60 B ≈ 540 MB, plus page overhead, call it 0.7 to 0.8 GB. Every insert, and every update to `status`, `due_date` or `title`, now writes this index and cannot be a HOT update. At 3,000 status changes per second that is real write work, and a fair price for 0.9 s becoming 0.14 ms.

**Step 5: the event store from "Why this matters".** For 20,000 writes per second of 100 bytes (2 MB/s of data):

- B-tree with random keys over a table much larger than memory: up to about 80 × 2 MB/s ≈ 160 MB/s of page writes in the worst case, plus WAL. The observed 100 MB/s sits within that range.
- LSM, leveled, write amplification about 15 to 33×: about 30 to 66 MB/s.
- The range query "last hour for one device" works in both if the key is `(device_id, timestamp)`; the LSM pays a merge across runs.

```anim
{
  "type": "bars",
  "title": "Device writes for 2 MB/s of application data",
  "unit": "MB/s",
  "frames": [
    { "bars": [{ "label": "App data", "value": 2 }], "caption": "20,000 records per second at 100 bytes is 2 MB/s." },
    { "bars": [{ "label": "App data", "value": 2 }, { "label": "B-tree worst", "value": 160 }], "highlight": ["B-tree worst"], "caption": "Each random 100-byte change can flush a whole 8 KB page: up to 80x." },
    { "bars": [{ "label": "App data", "value": 2 }, { "label": "B-tree worst", "value": 160 }, { "label": "B-tree seen", "value": 100 }], "highlight": ["B-tree seen"], "caption": "The observed 100 MB/s sits inside that range." },
    { "bars": [{ "label": "App data", "value": 2 }, { "label": "B-tree worst", "value": 160 }, { "label": "B-tree seen", "value": 100 }, { "label": "LSM typical", "value": 30 }, { "label": "LSM worst", "value": 66 }], "highlight": ["LSM typical", "LSM worst"], "caption": "A leveled LSM at 15 to 33x writes about 30 to 66 MB/s." }
  ]
}
```

Notice that even the LSM's worst case writes less than the B-tree's observed rate, which is why it wears the SSDs more slowly.

The LSM fits this write-heavy, append-mostly workload better, provided you plan memory for Bloom filters and disk bandwidth for compaction.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| B-tree engine | Predictable point and range reads, mature, in-place updates | High write amplification for random small writes, page splits leave space | Read-heavy OLTP, range queries, general-purpose relational work |
| LSM, leveled compaction | Lower write amplification, about 1.1× space, good compression | Compaction I/O, slower range scans, Bloom filter memory | Write-heavy key-value, large datasets on SSD |
| LSM, size-tiered compaction | Lowest write amplification | Up to about 2× space transiently, more runs to read | Very write-heavy, append-mostly data with spare disk |
| More secondary indexes | Fast reads for more queries | Slower writes, more space, more WAL | The query is frequent and the column changes rarely |
| Covering index | Index-only reads, no table visits | Larger index, more columns to maintain | A hot query reads few columns |
| Relaxed commit durability | Lower commit latency | Last moments of commits lost on crash | The data is reproducible or loss-tolerant |

Failure modes:

- **Compaction falls behind:** L0 files pile up, reads slow, and the engine throttles or stalls writes.
- **Tombstone build-up:** a range scan reads millions of delete markers until compaction removes them.
- **Dead-row bloat:** under MVCC, if vacuum lags, tables and indexes grow and scans slow.
- **Too many indexes:** each looked cheap alone; together they multiply write cost and WAL volume.
- **Stale statistics:** after a bulk load the optimiser misestimates rows and picks a bad plan; run `ANALYZE`.

## Common mistakes

- **Indexing every column separately:** queries with several conditions still scan, and writes slow down. Build composite indexes for real queries, equality columns first.
- **Putting the range column first in a composite index:** `(due_date, project_id)` cannot jump to one project. Order as equality, then range or sort.
- **Choosing an LSM store for "fast writes" without checking reads:** range scans and compaction I/O surprise you later. Estimate all three amplifications for your workload.
- **Disabling fsync or durable commits to fix latency:** you trade a performance problem for data loss on crash. Use group commit, faster log storage, or relax durability only for loss-tolerant data.
- **Building indexes on a live table with a blocking command:** writes stall for the duration. Use the engine's online option, such as `CREATE INDEX CONCURRENTLY`.

## In an interview

Storage engines come up with write-heavy components ("store every click") or as "why would this be slow?" A strong answer:

1. States the read and write shape: point reads, range scans, write rate and record size.
2. Picks a structure and quantifies at least one amplification ("small random updates on a B-tree rewrite whole 8 KB pages").
3. Names the durability mechanism: WAL plus fsync, and group commit for throughput.
4. Designs the index for the main query, in the right column order, and mentions its write cost.

Likely follow-ups:

- **"Why are LSM-trees faster for writes?"** They turn random writes into sequential appends and large sequential merges; the cost moves to background compaction and range reads.
- **"This query is slow. What do you do?"** Run `EXPLAIN ANALYZE`, find the node with the most time or the largest rows-removed count, compare estimated and actual rows, and add or reorder an index to match the predicate and sort.

## Practice

1. A leveled LSM store has a 64 MB memtable, L1 = 512 MB and fanout 10. Data is 500 GB. How many levels, and what rough worst-case write amplification should you plan for?

> [!TIP]
> **Answer:** L1 = 0.5 GB, L2 = 5 GB, L3 = 50 GB, L4 = 500 GB, so 4 levels. Worst case is about 1 (WAL) + 1 (flush) + 1 (L0 to L1) + 3 × 10 ≈ 33×, with a typical figure perhaps half that. At 10 MB/s of application writes, plan for roughly 150 to 330 MB/s of device writes.

2. The query is `SELECT id FROM orders WHERE customer_id = ? AND created_at > ? ORDER BY created_at DESC LIMIT 20`. Which index, and why not `(created_at, customer_id)`?

> [!TIP]
> **Answer:** `(customer_id, created_at)`. The equality column comes first, so the index jumps to one customer's entries, which are already sorted by time; the engine reads the newest 20 backwards and stops. With `created_at` first, the index orders all customers' orders by time, so the engine must scan every order after the cutoff and filter by customer.

## Recap

- Every durable write is logged first, applied in memory, and written to the main structure later.
- The WAL makes commits durable: acknowledge after the log fsync, replay after a crash, batch with group commit.
- B-trees: shallow trees of fixed pages, about one disk read per lookup, high write amplification for random small updates.
- LSM-trees: memtable, immutable sorted files and compaction; lower write and space amplification, slower range scans, memory for Bloom filters.
- Put numbers on read, write and space amplification for your workload; no engine wins all three.
- Composite indexes go equality columns first, then range or sort; covering indexes skip the table.
- Read plans with `EXPLAIN ANALYZE`, and price every index in write cost.

## Further reading

- [The Log-Structured Merge-Tree](https://www.cs.umb.edu/~poneil/lsmtree.pdf): the original LSM paper and its cost analysis of batching writes.
- [The RUM Conjecture](https://stratos.seas.harvard.edu/files/stratos/files/rum.pdf): a short paper framing read, update and memory overhead as a three-way trade-off.
- [RocksDB: Leveled compaction](https://github.com/facebook/rocksdb/wiki/Leveled-Compaction): how one widely used LSM engine sizes levels and picks files to compact.
- [PostgreSQL: Write-Ahead Logging](https://www.postgresql.org/docs/current/wal-intro.html): the WAL rule and why it reduces disk writes while guaranteeing durability.
- [PostgreSQL: Using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html): how to read plan nodes, costs and actual row counts.
- [PostgreSQL: Multicolumn indexes](https://www.postgresql.org/docs/current/indexes-multicolumn.html): which conditions can use which columns of a composite index.
