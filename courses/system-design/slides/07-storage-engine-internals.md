---
theme: default
title: "Storage engine internals"
info: "StackShade · System Design · Lesson 07"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/07-storage-engine-internals.md
---

# Storage engine internals

Pages, WAL, B-trees, LSM-trees, indexes and query plans

StackShade · System Design · Lesson 07

<!-- Say: This is where the guarantees from lesson six meet the physics from lesson three: memory is fast, disks are slow, random is slower than sequential. -->

---

# 4 ms → 9 s with no code change

- "My links" page: 10,000 rows → 300 million rows
- Query always scanned every row
- Disk saturated; redirects slowed for everyone
- One `CREATE INDEX` fixed it

<!-- Say: The query was always doing a full scan. At small sizes it was cheap enough to hide. -->

---

# Pages are the unit of I/O

- PostgreSQL 8 KB · InnoDB 16 KB · SQLite 4 KB
- Read a 100-byte row → read its whole page
- Buffer pool keeps hot pages in memory

Cost = **pages touched** and cache misses, not rows returned.

<!-- Say: Think in pages. A query that returns ten rows can still touch a million pages. -->

---

# Write-ahead log

```mermaid
sequenceDiagram
    participant T as Txn
    participant BP as Buffer pool
    participant W as WAL
    participant D as Data files
    T->>BP: modify page in memory
    T->>W: append + COMMIT + fsync
    W-->>T: durable
    BP->>D: dirty pages later (checkpoint)
```

Crash → replay WAL from last checkpoint.

<!-- Say: The only synchronous write on commit is a small sequential append. Recovery redoes committed changes and drops uncommitted ones. Group commit shares one fsync across many transactions. -->

---

# B-tree

```mermaid
flowchart TD
    R["Root: g | p"] --> A["a-f"]
    R --> B["g-o"]
    R --> C["p-z"]
    B --> L1["g h i"]
    B --> L2["j k l"]
    L1 -.next.-> L2
```

- High fanout → shallow tree
- Updates in place; full pages split
- Linked leaves → fast range scans

<!-- Say: A lookup walks one path from root to leaf. Hundreds of keys per page keep the tree just three or four levels deep. -->

---

# LSM-tree

<v-clicks>

1. Write → WAL + in-memory **memtable**
2. Memtable full → immutable sorted **SSTable**
3. **Compaction** merges files, drops old versions and tombstones
4. Read: memtable, then newest to oldest SSTables
5. **Bloom filter** per file: ~10 bits/key → ~1% false positives

</v-clicks>

<!-- Say: LSM trees turn random writes into sequential ones. The price is background compaction and reads that may check several files. -->

---

# Compaction strategies

| | Size-tiered | Leveled |
|---|---|---|
| Write cost | Lower | Higher |
| Files per read | More | ≤ 1 per level |
| Space overhead | Up to ~2x | ~1.1x |

<!-- Say: Size-tiered favors writes. Leveled favors reads and disk space. Choose by workload. -->

---

# Three amplifications

- **Write:** disk bytes ÷ app bytes (8 KB page for 100 B row ≈ 82x)
- **Read:** disk reads per logical read
- **Space:** disk bytes ÷ live bytes

RUM conjecture: optimize two, pay with the third.

<!-- Say: Every engine trades read, update and memory overhead. No design minimizes all three. -->

---

# B-tree vs LSM-tree

| | B-tree | LSM (leveled) |
|---|---|---|
| Writes | Random, in place | Sequential, merged |
| Write amp. | Moderate-high | ~10-30x |
| Point reads | 1-2 misses | Several files, Bloom-filtered |
| Latency | Steady | Compaction spikes |
| Fit | Transactional, read-heavy | Write-heavy ingestion |

<!-- Say: PostgreSQL, InnoDB and SQLite use B-trees. RocksDB, Cassandra and HBase use LSM trees. -->

---

# Index types

- **Primary:** clustered (InnoDB, SQLite) or heap + index (PostgreSQL)
- **Secondary:** value → row pointer; usually two lookups
- **Composite:** `(owner_id, created_at)`; leftmost prefix only
- **Covering:** all needed columns → index-only scan
- **Unique:** enforces constraints

Every index slows every write to its columns.

<!-- Say: The leftmost prefix rule is the most common index mistake. An index on owner then created-at does not help a query on created-at alone. -->

---

# Reading a query plan

| SQLite says | Meaning |
|---|---|
| `SCAN links` | Full table scan |
| `SEARCH links USING INDEX ...` | Index seek + row fetch |
| `USING COVERING INDEX` | Index only |
| `USE TEMP B-TREE FOR ORDER BY` | Extra sort |

Older SQLite prints `SCAN TABLE links`.

<!-- Say: Look for full scans on large hot tables, sort steps an index could remove, and big gaps between estimated and actual rows. -->

---

# Worked example: B-tree depth

1 billion keys, 8 KB pages, fanout ≈ 300

<v-clicks>

- Leaves: `10^9 ÷ 300 ≈ 3,333,334` → 27.3 GB
- Then 11,112 → 38 → 1 root: **4 levels**
- Internal pages ≈ 91 MB → all in RAM
- Lookup ≈ **1 disk read** (~100 µs)

</v-clicks>

<!-- Say: Because internal pages fit in memory, even a billion-row index costs about one disk read per lookup. -->

---

# Worked example: the slow page

- 300M rows × 250 B = 75 GB
- Full scan at 1 GB/s ≈ **75 s** cold
- With `(owner_id, created_at)`: 4 levels + ~50 row reads ≈ **5 ms** cold

<!-- Say: Seventy-five seconds versus five milliseconds. That is the difference one index makes. -->

---

# Worked example: LSM endurance

- 50 GB/day app writes × write amp 20 = **1 TB/day**
- 3.84 TB SSD at 1 drive write/day → 26% of rating
- Traffic 4x → endurance becomes a constraint

<!-- Say: Budget compaction I/O and SSD endurance. LSM writes are not free. -->

---

# Block vs object storage

- **Block:** random reads, in-place writes, sub-ms → database pages, WAL
- **Object:** whole immutable objects over HTTP, very durable, cheap, tens of ms → blobs, backups

<!-- Say: Keep live database files on block storage and put blobs and backups in object storage. Lesson thirteen goes deeper. -->

---

# Common mistakes

- Indexing every column "just in case"
- Wrong composite column order
- Assuming an index is used without `EXPLAIN`
- Ignoring compaction I/O
- Database files on object storage
- Benchmarking with `fsync` off

<!-- Say: Always confirm with the query plan. The planner may ignore an index you think it uses. -->

---

# Recap

- Pages + buffer pool; WAL for durability and atomicity
- B-trees: steady reads, range scans
- LSM-trees: fast writes, compaction cost
- Indexes trade write cost for reads; leftmost prefix
- Read the plan

<!-- Say: That completes Stage A foundations. -->

---

# Next

- [Checkpoint 01](../assessments/checkpoint-01.md)
- [Lesson 08: Caching →](../lessons/08-caching.md)
- [Lab 03: Indexes and query plans](../labs/03-indexes-and-query-plans.md)

<!-- Say: Take checkpoint one to test Stage A, try lab three to time indexes yourself, then move on to caching in lesson eight. -->
