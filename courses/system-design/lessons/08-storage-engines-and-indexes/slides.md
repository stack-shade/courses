---
title: "Storage engines and indexes"
subtitle: "Read, write and space amplification"
---

<!-- layout: title -->
# Storage engines and indexes
Every engine pays on reads, writes or space. Put numbers on it.

???
This lesson goes inside the database. We will see how a write becomes durable, how B-trees and LSM-trees store data, and how to quantify their costs. Then we design an index and read a real query plan.

---

<!-- layout: numbers -->
# An event store that wears out its disks
- **20,000 writes/s** of 100-byte records
- **2 MB/s** of new data from the app
- **100 MB/s** of writes hitting the SSDs

???
Here is the puzzle. The application writes two megabytes per second, but the disks see about fifty times that. Nothing is broken. This is write amplification, and every engine has a characteristic amount of it.

---

<!-- layout: diagram -->
# The path of every durable write

```mermaid
flowchart LR
    W["Write"] --> LOG["Append to WAL"]
    LOG --> MEM["Apply in memory"]
    MEM --> ACK["Acknowledge"]
    MEM -.->|"later"| DISK["On-disk structure"]
```

Engines differ only in the shape of the on-disk structure.

???
Log first, so the write cannot be lost. Apply it in memory, so it can be read. Write it into the main structure later, in the background. B-trees and LSM-trees share this path and differ in that last box.

---

<!-- layout: bullets -->
# Three numbers for any engine
- **Read amplification:** disk reads per logical read
- **Write amplification:** device bytes per application byte
- **Space amplification:** disk bytes per live byte
- RUM conjecture: optimise two, pay on the third

???
These three numbers let you compare engines honestly. The RUM conjecture says an access method can make two of reads, updates and memory overhead cheap, but not all three. Keep asking which one a design is paying.

---

<!-- layout: diagram -->
# The write-ahead log

```mermaid
sequenceDiagram
    participant C as Client
    participant DB as Database
    participant L as WAL
    C->>DB: COMMIT
    DB->>L: append records and fsync
    L-->>DB: durable
    DB-->>C: committed
```

Data pages are written later, at checkpoints.

???
The commit is acknowledged after the log record is safely on disk, not after the data pages are. After a crash the database replays the log from the last checkpoint. Group commit lets many transactions share one fsync, which is why commit throughput can be much higher than one over fsync time.

---

<!-- layout: diagram -->
# B-tree: shallow and sorted

```mermaid
flowchart TD
    R["Root"] --> I1["Internal"]
    R --> I2["Internal"]
    I1 --> L1["Leaf"]
    I1 --> L2["Leaf"]
    I2 --> L3["Leaf"]
    I2 --> L4["Leaf"]
```

Fixed-size pages, updated in place.

???
A B-tree stores keys in fixed pages, eight kilobytes in PostgreSQL and sixteen by default in InnoDB. Each page holds hundreds of keys, so even a billion rows need only about four levels. A lookup walks root to leaf; a range scan walks leaves in order.

---

<!-- layout: numbers -->
# One billion rows in a B-tree
- **4 levels** with 8 KB pages
- **320 MB** of internal pages, cached
- **1 disk read** per point lookup

???
With about sixty-four rows per leaf and four hundred keys per internal page, a billion rows give fifteen point six million leaves and about thirty-nine thousand internal pages. Those internal pages fit in memory, so each lookup costs one disk read for the leaf.

---

<!-- layout: anim -->
# Building the tree from the leaves up

```anim
{
  "type": "table",
  "title": "B-tree levels for 1 billion rows",
  "columns": ["Level", "Pages"],
  "frames": [
    { "rows": [["Leaves", "15.6 M"]], "caption": "64 rows per 8 KB leaf: about 15.6 million leaves." },
    { "rows": [["Leaves", "15.6 M"], ["Internal", "39,000"]], "highlight": [[1, 1]], "caption": "400 keys per internal page divides by 400." },
    { "rows": [["Leaves", "15.6 M"], ["Internal", "39,000"], ["Internal", "98"]], "highlight": [[2, 1]], "caption": "Divide by 400 again: about 98 pages." },
    { "rows": [["Leaves", "15.6 M"], ["Internal", "39,000"], ["Internal", "98"], ["Root", "1"]], "highlightRows": [3], "caption": "One root: 4 levels, about 320 MB above the leaves." }
  ]
}
```

???
We build the tree bottom up. A billion rows at sixty-four per page need about 15.6 million leaves. Each internal level divides by four hundred: thirty-nine thousand pages, then ninety-eight, then one root. Everything above the leaves is about 320 megabytes, so it stays in memory and a lookup costs one disk read.

---

<!-- layout: bullets -->
# B-tree costs
- Reads: about **1 disk read**, fast range scans
- Writes: a 100-byte change dirties an 8 KB page
- Up to **80×** write amplification for random updates
- Space: random inserts leave pages about **69% full**

???
B-trees are excellent for reads. The pain is small random writes: change one hundred bytes and an eight-kilobyte page eventually goes back to disk. Random inserts also split pages, so the tree is about one point four five times the data size.

---

<!-- layout: diagram -->
# LSM-tree: append, then merge

```mermaid
flowchart LR
    W["Writes"] --> MT["Memtable"]
    MT -->|"flush"| L0["L0 files"]
    L0 -->|"compact"| L1["L1 256 MB"]
    L1 -->|"compact"| L2["L2 2.56 GB"]
    L2 -->|"compact"| L3["L3 25.6 GB"]
    L3 -->|"compact"| L4["L4 256 GB"]
```

Each level is 10 times the one above.

???
An LSM-tree buffers writes in memory, flushes them as immutable sorted files, and merges files into bigger levels in the background. Nothing is updated in place. Deletes are tombstones that compaction eventually removes.

---

<!-- layout: compare -->
# Same 100 GB, two engines
## B-tree
- Point read: about 1 disk read
- Write amp: up to about 80×
- Space amp: about 1.45×
- Cache: 320 MB of internal pages
## LSM, leveled
- Point read: about 1.08 with Bloom filters
- Write amp: about 15 to 33×
- Space amp: about 1.1×
- Cache: 1.25 GB of Bloom filters

???
These are illustrative estimates for one billion hundred-byte keys. The LSM writes much less and stores more compactly. It pays with memory for Bloom filters, background compaction, and range scans that must merge about nine sorted runs.

---

<!-- layout: anim -->
# The event store's disk writes

```anim
{
  "type": "bars",
  "title": "Device writes for 2 MB/s of data",
  "unit": "MB/s",
  "frames": [
    { "bars": [{ "label": "App data", "value": 2 }], "caption": "The application writes 2 MB/s." },
    { "bars": [{ "label": "App data", "value": 2 }, { "label": "B-tree worst", "value": 160 }, { "label": "B-tree seen", "value": 100 }], "highlight": ["B-tree seen"], "caption": "Page rewrites push the B-tree to 100 MB/s, worst case 160." },
    { "bars": [{ "label": "App data", "value": 2 }, { "label": "B-tree worst", "value": 160 }, { "label": "B-tree seen", "value": 100 }, { "label": "LSM typical", "value": 30 }, { "label": "LSM worst", "value": 66 }], "highlight": ["LSM typical", "LSM worst"], "caption": "Leveled LSM: about 30 to 66 MB/s." }
  ]
}
```

???
The application only writes two megabytes per second. On a B-tree, each random small change can flush a whole eight kilobyte page, so the worst case is about 160 megabytes per second, and we observed 100. A leveled LSM with fifteen to thirty-three times amplification writes about 30 to 66, which is why it suits this workload.

---

<!-- layout: statement -->
# B-trees favour reads; LSM-trees favour writes and space
No engine wins all three.

???
That is the summary of the comparison. Choose by your workload's shape: read-heavy with range queries leans B-tree, write-heavy and append-mostly leans LSM. Then plan for the cost you chose to pay.

---

<!-- layout: bullets -->
# Designing a composite index
- Equality columns first, then range or sort column
- `(project_id, status, due_date)` serves filter and order
- `INCLUDE` extra columns for a covering index
- Every index slows writes to its columns

???
An index is usable from its leftmost column. Put the equality conditions first so the engine jumps to one contiguous range, then the column you sort or range over. A covering index lets the engine skip the table entirely. Each index is one more tree to update on write.

---

<!-- layout: code -->
# Before: a sequential scan

```text
Limit (actual time=912.4..912.5 rows=50)
  ->  Sort  Sort Key: due_date
        ->  Seq Scan on tasks
              Filter: ((project_id = 812) AND (status = 'open'))
              Rows Removed by Filter: 8999813
Execution Time: 912.6 ms
```

???
Read plans from the inside out. The database scans all nine million rows, discards almost all of them, sorts the rest, and returns fifty. That is nearly a second per board load, which cannot survive real traffic.

---

<!-- layout: code -->
# After: an index-only scan

```text
Limit (actual time=0.031..0.118 rows=50)
  ->  Index Only Scan using tasks_board_idx on tasks
        Index Cond: ((project_id = 812) AND (status = 'open'))
        Heap Fetches: 3
Execution Time: 0.14 ms
```

???
With the composite covering index, there is no sort node because the index is already in due-date order, and the scan stops after fifty entries. Heap fetches of three means only three entries needed a visibility check in the table. The query drops from about nine hundred milliseconds to a fraction of one.

---

<!-- layout: quiz -->
# Which index serves WHERE customer_id = ? ORDER BY created_at?
- `(created_at, customer_id)`
- `(customer_id, created_at)` (correct)
- Separate indexes on each column
- `(created_at)` only

???
Equality first, then the sort column. With customer first, the engine jumps to one customer's entries, already ordered by time, and stops when it has enough. With time first, it must walk every customer's orders.

---

<!-- layout: recap -->
# Recap
- Log first, apply in memory, write structure later
- WAL plus fsync makes commits durable; group commit adds throughput
- B-tree: about one read per lookup, high random-write amplification
- LSM: low write and space amplification, slower scans, compaction
- Composite indexes: equality, then range or sort
- Read plans with `EXPLAIN ANALYZE` and price every index

???
Next lesson takes that write-ahead log and ships it to other machines. That is replication, and it brings a whole new class of anomalies caused by lag.
