---
title: "Pages, buffers and storage layout"
slug: "21-pages-buffers-and-storage-layout"
number: 21
module: "internals"
summary: "Slotted pages, heap files, row layout, the buffer pool with LRU and clock sweep eviction, and why sequential I/O wins."
objectives:
  - "Describe how rows are stored in slotted pages"
  - "Explain the buffer pool and how LRU and clock sweep choose a victim"
  - "Estimate the I/O a query needs on SSD and HDD"
prerequisites: ["20-write-ahead-logging-and-recovery"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Database Physical Storage"
    url: "https://www.postgresql.org/docs/current/storage.html"
  - title: "PostgreSQL documentation: Database Page Layout"
    url: "https://www.postgresql.org/docs/current/storage-page-layout.html"
  - title: "PostgreSQL documentation: Resource Consumption (shared_buffers)"
    url: "https://www.postgresql.org/docs/current/runtime-config-resource.html"
  - title: "PostgreSQL source: buffer manager README (clock sweep)"
    url: "https://github.com/postgres/postgres/blob/master/src/backend/storage/buffer/README"
  - title: "MySQL Reference Manual: InnoDB Buffer Pool"
    url: "https://dev.mysql.com/doc/refman/8.0/en/innodb-buffer-pool.html"
---

## Why this matters

You have a table of 10 million orders, about 1.3 GB on disk. A report reads 1% of the rows, 100,000 of them, through an index. Another report reads every row. Which one is faster?

Most people guess the first. But suppose none of the table is in memory, and the 100,000 rows are scattered so each lives on a different page. On a spinning disk that does about 100 random reads per second, the index route needs 100,000 random reads, about 1,000 seconds. The full scan reads 1.3 GB in order at about 150 MB/s, about 9 seconds. The "smaller" query is 100 times slower.

On an SSD the gap shrinks but does not vanish: roughly 10 seconds for the random reads against well under a second for the scan. (These device numbers are illustrative; measure your own hardware.)

This is the whole lesson in one example. A database does not read rows. It reads **pages**, fixed-size blocks, and it keeps a cache of them in memory called the **buffer pool**. How rows are packed into pages, which pages stay in memory, and whether the disk is read in order or at random decide most of your query's speed. The query planner in lesson 13 made its choices using exactly this cost model.

## Mental model

Think of a library with a small reading room. The books on the shelves in the basement are the pages on disk. The reading room has a fixed number of desks, the buffer pool. Every request for a row is a request for the book that holds it. If the book is already on a desk, you read it at once. If not, a clerk fetches it from the basement, which is slow, and to make room must first send some other book back down.

```mermaid
flowchart LR
    Q["Query executor"] -->|"get page 42"| BP["Buffer pool (RAM)"]
    BP -->|"hit: return frame"| Q
    BP -->|"miss: read 8 KB"| D[("Data files on disk")]
    BP -->|"evict: write if dirty"| D
    W["WAL"] -.->|"must be flushed first"| D
```

Notice the three paths. A hit costs a memory access. A miss costs a device read. An eviction of a changed ("dirty") page also costs a write, and by the write-ahead rule from lesson 20 the log records for that page must reach disk before the page itself does.

## Pages and the slotted page layout

### Why fixed-size pages

Disks and SSDs transfer data in blocks, and operating systems cache files in pages of 4 KB. A database picks its own page size, usually a multiple of that, and does all I/O in whole pages. Fixed sizes make the buffer pool simple: every frame in memory is the same size, and page number *n* of a file lives at byte offset *n* × page size.

Two common defaults:

| Engine | Default page size | Can you change it? |
|---|---|---|
| PostgreSQL | 8 KB | Only when compiling the server (`BLCKSZ`) |
| MySQL InnoDB | 16 KB | At instance creation (`innodb_page_size`: 4, 8, 16, 32 or 64 KB) |
| SQLite | 4 KB | Per database file (`PRAGMA page_size`, applied at creation or by `VACUUM`) |

Bigger pages mean fewer I/Os for scans and more keys per B-tree node (lesson 22). Smaller pages waste less when you want one row.

### Inside a slotted page

Rows have different lengths, and rows get updated and deleted. A page needs a layout that packs variable-length records and still lets other structures point at a specific record. The standard answer is the **slotted page**.

```mermaid
flowchart LR
    H["Header 24 B"] --> S["Slot array: 4 B each, grows right"]
    S --> F["Free space"]
    F --> T["Tuples, grow left from the end"]
    T --> SP["Special space (indexes only)"]
```

In PostgreSQL, the documented layout is:

1. A **page header** of 24 bytes. It stores, among other things, two offsets: `pd_lower`, where free space starts, and `pd_upper`, where it ends.
2. An array of **item identifiers** (line pointers), 4 bytes each. Slot *k* holds the offset and length of tuple *k*. This array grows forward from the header.
3. **Free space** in the middle.
4. The **tuples** themselves, packed from the end of the page backwards.
5. A **special space** at the very end, empty for tables and used by index types for their own data.

A row's address is its **tuple identifier**: (page number, slot number). PostgreSQL calls this the `ctid`. Indexes store it. The indirection is the clever part. If the engine compacts a page to squeeze out holes, it moves tuple bytes and updates the slot array, but slot numbers do not change, so every index entry pointing at (42, 7) stays valid.

Inserting a row means: check that free space holds the tuple plus one more 4-byte slot, copy the tuple to `pd_upper − size`, add a slot, and move both offsets. Deleting a row in PostgreSQL does not free space at once; MVCC (lesson 19) keeps the old version until no transaction can see it, and vacuum (lesson 25) reclaims it later.

### Row layout and how many rows fit

Each PostgreSQL heap tuple has a header of 23 bytes, padded to 24 on typical 64-bit machines, followed by an optional null bitmap and the column data. Columns are **aligned**: a `bigint` must start at an 8-byte boundary, so the engine inserts padding before it if needed.

Column order therefore changes row size. Compare two definitions of the same four columns:

| Column order | Bytes for data (with padding) |
|---|---|
| `boolean, bigint, boolean, bigint` | 1 + 7 padding + 8 + 1 + 7 padding + 8 = 32 |
| `bigint, bigint, boolean, boolean` | 8 + 8 + 1 + 1 = 18 |

That is 14 bytes per row. On 100 million rows it is 1.4 GB of padding read by every scan.

To estimate rows per page, add the tuple header, the data and the 4-byte slot, then divide into the usable space. For an 8 KB page with a 24-byte header there are 8,168 usable bytes. A row with 100 bytes of data costs 24 + 100 + 4 = 128 bytes, so about 63 rows fit per page.

Values too large for a page, such as long text, are compressed or moved to a side table. PostgreSQL calls this TOAST, and lesson 25 covers it.

### Heap files versus clustered tables

Where do pages for a table live? Two broad designs:

- **Heap file.** Rows go wherever there is free space. The table is an unordered bag of pages, and every index, including the primary key, points at tuple identifiers. PostgreSQL works this way.
- **Clustered (index-organised) table.** Rows live inside the leaf pages of the primary key B-tree, sorted by key. Secondary indexes store the primary key, not a physical address. InnoDB works this way.

A heap makes inserts cheap and lets every index be equal. A clustered table makes primary-key range scans read neighbouring rows from the same pages, but a secondary-index lookup must then search the primary key tree as well.

## The buffer pool

### What it holds

The buffer pool is a fixed array of **frames** in shared memory, each the size of one page, plus a hash table that maps a page identifier (file, block number) to a frame. For each frame the engine tracks:

- the page it holds;
- a **pin count**, how many running operations are using it right now (a pinned frame cannot be evicted);
- a **dirty flag**, set when the page has been changed in memory but not yet written back;
- some recency or usage information for the eviction policy.

```mermaid
flowchart TD
    R["Request page P"] --> L{"P in hash table?"}
    L -->|"yes"| PIN["Pin frame, return"]
    L -->|"no"| V["Pick victim frame"]
    V --> DT{"Victim dirty?"}
    DT -->|"yes"| WB["Flush WAL, write victim"]
    DT -->|"no"| RD["Read P into frame"]
    WB --> RD
    RD --> PIN
```

Notice that a miss can cost two I/Os, a write and a read, when the victim is dirty. That is why engines run background writers that clean dirty pages ahead of time, so the query that needs a free frame usually finds a clean one.

In PostgreSQL the pool is sized by `shared_buffers`. The shipped default is 128 MB, and the documentation suggests about 25% of RAM as a starting point on a dedicated server. PostgreSQL also reads through the operating system's page cache, so a page can be cached twice; that is why it does not take most of RAM for itself. InnoDB sizes its pool with `innodb_buffer_pool_size` and usually bypasses the OS cache, so it is commonly given a much larger share of memory.

### Why hit ratio matters so much

Suppose a buffer hit costs about 1 µs of CPU work and a miss costs an SSD read of about 100 µs (illustrative numbers). The average cost per page is:

```text
average = hit_ratio × 1 µs + (1 − hit_ratio) × 100 µs
99% hits: 0.99 + 1.00  = 1.99 µs
90% hits: 0.90 + 10.00 = 10.90 µs
```

Dropping from 99% to 90% hits makes page access more than five times slower. The misses dominate. On a hard disk, with a miss near 10 ms, the gap is far larger.

### LRU and why plain LRU fails

The textbook policy is **least recently used (LRU)**: keep frames in a list, move a page to the front each time it is used, and evict from the back. It works well when recent use predicts future use, which is true for hot rows and index roots.

It fails badly on one common pattern: a large sequential scan. A scan touches each page once and never again, but under LRU each of those pages becomes "most recently used" and pushes out the pages your other queries actually reuse. This is called **sequential flooding**.

```anim
{
  "type": "array",
  "title": "LRU list flooded by a scan (front is most recent)",
  "frames": [
    { "values": ["root", "idx7", "acct9", "acct3", "acct5"], "highlight": [0, 1, 2], "caption": "Hot pages from many small queries sit near the front." },
    { "values": ["scan1", "root", "idx7", "acct9", "acct3"], "highlight": [0], "muted": [4], "caption": "A report starts a scan; scan page 1 enters at the front, acct5 is evicted." },
    { "values": ["scan3", "scan2", "scan1", "root", "idx7"], "highlight": [0, 1], "caption": "Two more scan pages push out acct9 and acct3." },
    { "values": ["scan5", "scan4", "scan3", "scan2", "scan1"], "muted": [0, 1, 2, 3, 4], "caption": "The pool now holds only scan pages that will never be read again." }
  ]
}
```

Notice that the scan pages are useless after one read, yet LRU ranks them above the index root. Every engine therefore modifies LRU:

- **InnoDB** uses midpoint insertion. A newly read page enters at the head of an "old" sublist, about 3/8 of the way from the tail (`innodb_old_blocks_pct` defaults to 37). It is promoted to the "new" part only if it is touched again after a short delay (`innodb_old_blocks_time`). A one-pass scan stays in the old part and ages out.
- **PostgreSQL** gives large sequential scans, `VACUUM` and bulk writes a small private **ring buffer**, so they recycle a few frames instead of the whole pool.
- Research policies such as **LRU-K** (evict by the time of the K-th most recent use) and **2Q** separate "seen once" from "seen repeatedly" for the same reason.

### Clock sweep

Exact LRU also has a cost: every hit must move an entry in a shared list, which needs a lock. On a busy server with many cores that lock becomes a bottleneck. **Clock** is a cheap approximation.

Arrange the frames in a circle with a "hand" pointing at one of them. Each frame has a usage counter. A hit increments the counter, up to a cap; nothing moves. To find a victim, the hand sweeps: if the frame under it is pinned, skip it; if its counter is above zero, decrement and move on; if it is zero, evict that frame.

PostgreSQL uses this **clock sweep**, with a cap of 5 on the usage count. A page used often builds up credit and survives several sweeps; a page used once is gone after the hand passes it once or twice.

```anim
{
  "type": "array",
  "title": "Clock sweep over 5 frames (page:usage count)",
  "frames": [
    { "values": ["A:2", "B:0", "C:1", "D:3", "E:1"], "pointers": { "hand": 0 }, "caption": "Page F is needed and every frame is full; the hand points at A." },
    { "values": ["A:1", "B:0", "C:1", "D:3", "E:1"], "pointers": { "hand": 1 }, "highlight": [0], "caption": "A has count 2, so it is decremented to 1 and the hand moves on." },
    { "values": ["A:1", "F:1", "C:1", "D:3", "E:1"], "pointers": { "hand": 2 }, "highlight": [1], "caption": "B has count 0, so B is evicted and F is loaded with count 1." },
    { "values": ["A:1", "F:1", "C:1", "D:4", "E:1"], "pointers": { "hand": 2 }, "highlight": [3], "caption": "A query hits D; its count rises to 4 and nothing moves." },
    { "values": ["A:1", "F:1", "C:0", "D:3", "E:0"], "pointers": { "hand": 0 }, "highlight": [2, 3, 4], "caption": "Page G is needed; the hand decrements C, D and E, then wraps to A." },
    { "values": ["A:0", "F:0", "G:1", "D:3", "E:0"], "pointers": { "hand": 3 }, "done": [2], "caption": "A and F drop to 0, C is now 0 and is evicted for G." }
  ]
}
```

Notice that D, the page queries keep hitting, never comes close to eviction, while pages read once are gone within one or two passes of the hand.

## Sequential versus random I/O

### What a device read costs

A device read has a fixed cost per request plus a cost per byte. The ratio between the two is what makes sequential access win.

**Hard disk (HDD).** To read a random block the arm must move to the track (seek) and wait for the platter to rotate under the head. Together that is several milliseconds. Once there, the data streams fast.

**SSD.** No moving parts, so per-request latency is around a hundred microseconds or less, and many requests can run in parallel. But each request still has overhead, so small random reads deliver much less data per second than streaming reads.

Illustrative round numbers (not measurements of any specific device):

| Device | Random 8 KB read | Random reads/s at queue depth 1 | Sequential throughput |
|---|---|---|---|
| HDD, 7,200 rpm | about 10 ms | about 100 (0.8 MB/s) | about 150 MB/s |
| NVMe SSD | about 0.1 ms | about 10,000 (80 MB/s) | about 2,000 MB/s |

On the HDD, random reads deliver about 0.8 MB/s against 150 MB/s for streaming: a factor of nearly 200. On the SSD the factor is about 25 at queue depth 1, and less with many reads in flight. Random I/O is still the expensive kind.

### How engines use this

- **Read-ahead and prefetching.** When the engine detects sequential access it asks for upcoming pages before they are needed, so the device sees large, in-order requests.
- **Cost model constants.** PostgreSQL's planner charges `seq_page_cost = 1.0` and `random_page_cost = 4.0` by default. On SSD-backed servers, people often lower `random_page_cost` towards 1.1 to 2, so the planner chooses index scans more often.
- **Layout choices.** Clustered tables, `CLUSTER` and sorted bulk loads put rows that are read together on neighbouring pages, turning random reads into sequential ones.
- **Append-only logs.** The WAL and, in lesson 23, LSM trees turn random writes into sequential ones.

```mermaid
flowchart LR
    A["Index finds 100,000 TIDs"] --> B{"Rows clustered?"}
    B -->|"yes"| C["Few pages, mostly sequential"]
    B -->|"no"| D["Up to 100,000 random page reads"]
    D --> E["Bitmap scan: sort TIDs by page"]
    E --> C
```

Notice the bitmap path. PostgreSQL's bitmap heap scan collects matching TIDs, sorts them by page, and reads each page once in file order. It turns scattered access into something close to a sequential scan of only the needed pages.

## Worked example

You own an `orders` table and want to predict the cost of two queries. Assumptions (illustrative):

- 10 million rows, 100 bytes of column data per row.
- PostgreSQL, 8 KB pages, 24-byte page header, 24-byte tuple header, 4-byte slot.
- The table is not in the buffer pool. Rows matching the filter are spread evenly, so each match is on a different page.
- Device numbers from the table above.

**Step 1: rows per page.** Each row costs 24 + 100 + 4 = 128 bytes. Usable space is 8,192 − 24 = 8,168 bytes. 8,168 / 128 ≈ 63.8, so 63 rows per page.

**Step 2: table size.** 10,000,000 / 63 ≈ 158,730 pages. × 8,192 bytes ≈ 1.30 GB.

**Step 3: full sequential scan.**

- HDD: 1.30 GB / 150 MB/s ≈ 8.7 s.
- SSD: 1.30 GB / 2,000 MB/s ≈ 0.65 s.

**Step 4: index scan for 1% of rows.** 100,000 matching rows on 100,000 different pages. Ignore the index pages themselves, which are few and mostly cached.

- HDD: 100,000 × 10 ms = 1,000 s, about 17 minutes.
- SSD at queue depth 1: 100,000 × 0.1 ms = 10 s. With prefetching and many reads in flight, perhaps 1 to 2 s.

**Step 5: find the break-even.** On the HDD, the index scan costs 10 ms per matching row and the scan costs 8.7 s in total. They are equal at 8.7 s / 10 ms ≈ 870 rows, under 0.01% of the table. On the SSD at queue depth 1, break-even is 0.65 s / 0.1 ms = 6,500 rows, about 0.065%.

**Step 6: add the cache.** Now suppose the buffer pool already holds 80% of the table's pages. The index scan needs only 20% of its 100,000 reads from disk: 20,000 × 0.1 ms = 2 s on the SSD. The scan reads only the missing 20%: about 0.13 s. The scan still wins, but if the matches had been 1,000 rows instead, the index would need about 200 disk reads, 20 ms. That is why the planner needs both selectivity estimates and caching assumptions.

```anim
{
  "type": "table",
  "title": "Estimating two plans for 10 M orders",
  "columns": ["Step", "Quantity", "HDD", "SSD"],
  "frames": [
    { "rows": [["1", "Rows per page", "63", "63"]], "highlight": [[0, 2], [0, 3]], "caption": "128 bytes per row fits 63 rows in 8,168 usable bytes." },
    { "rows": [["1", "Rows per page", "63", "63"], ["2", "Table size", "1.30 GB", "1.30 GB"]], "highlight": [[1, 2]], "caption": "158,730 pages of 8 KB is about 1.30 GB." },
    { "rows": [["1", "Rows per page", "63", "63"], ["2", "Table size", "1.30 GB", "1.30 GB"], ["3", "Full scan", "8.7 s", "0.65 s"]], "highlight": [[2, 2], [2, 3]], "caption": "Streaming the whole table takes seconds or less." },
    { "rows": [["1", "Rows per page", "63", "63"], ["2", "Table size", "1.30 GB", "1.30 GB"], ["3", "Full scan", "8.7 s", "0.65 s"], ["4", "Index, 100,000 rows", "1,000 s", "10 s"]], "highlightRows": [3], "caption": "Random reads for 1% of rows cost far more than the scan." },
    { "rows": [["1", "Rows per page", "63", "63"], ["2", "Table size", "1.30 GB", "1.30 GB"], ["3", "Full scan", "8.7 s", "0.65 s"], ["4", "Index, 100,000 rows", "1,000 s", "10 s"], ["5", "Break-even rows", "870", "6,500"]], "highlight": [[4, 2], [4, 3]], "caption": "The index only wins below a few thousand scattered rows." }
  ]
}
```

Notice that the conclusion flips depending on how the matches are spread. If the 100,000 rows were clustered on 1,600 neighbouring pages, the index scan would read 13 MB in order and beat the full scan easily.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Larger pages (16 KB+) | Fewer I/Os on scans, higher B-tree fan-out | More bytes read and written per single-row access | Scan-heavy or large-row workloads |
| Smaller pages (4 to 8 KB) | Less waste per point lookup, cheaper page rewrites | More pages to track, deeper trees | Point lookups and small updates dominate |
| Heap file | Cheap inserts, all indexes equal | Primary-key ranges are scattered | Many secondary indexes, mixed access |
| Clustered table | Primary-key ranges read neighbouring rows | Secondary lookups need a second tree search | Most access is by primary key or its ranges |
| Large buffer pool | Higher hit ratio | Less memory for sorts, hashes and the OS cache | Working set nearly fits in RAM |
| Clock sweep | Cheap hits, no list lock | Only approximates recency | High-concurrency OLTP |

Failure modes to plan for:

- **Cache flooding.** A nightly report or backup scan evicts the hot set, and latency for normal traffic jumps until the cache warms again. Use scan-resistant policies, run reports on a replica, or schedule them.
- **Cold start after restart or failover.** The buffer pool starts empty, so the first minutes run at disk speed.
- **Write stalls.** If background writers fall behind, queries must write dirty victims themselves before reading, and latency spikes during checkpoints.
- **Working set larger than RAM.** Once the hot data no longer fits, hit ratio drops sharply and the database becomes I/O-bound. The fix is more memory, less data per row, or partitioning hot and cold data.

## Common mistakes

- **Counting rows instead of pages:** "it only reads 1% of rows" ignores that those rows may sit on 100% of the pages. Estimate pages touched and whether access is random or sequential.
- **Ignoring column order and padding:** alternating narrow and 8-byte columns wastes bytes on every row. Put fixed-width 8-byte columns first, then narrower ones, then variable-length ones.
- **Setting the buffer pool to almost all of RAM:** in PostgreSQL this starves the OS cache and per-query memory, and the server may swap. Start near 25% of RAM and measure.
- **Trusting hit ratio alone:** a 99% hit ratio can hide a few queries doing millions of random reads. Look at reads per query, not only the global ratio.
- **Using HDD-era planner costs on SSDs:** a `random_page_cost` of 4 makes the planner avoid index scans that would be fast on flash. Tune it to your storage and verify with `EXPLAIN (ANALYZE, BUFFERS)`.

## In an interview

This topic appears as "why is this query slow?", "how does a database cache data?" or "why is an index not always faster?"

A strong answer covers: data is read in fixed-size pages; rows live in slotted pages addressed by (page, slot); the buffer pool caches pages and evicts with an LRU variant or clock sweep; a miss on a dirty page costs a write and a read; and random I/O is much more expensive than sequential I/O, so the planner compares pages touched, not rows.

Likely follow-ups:

- **"Why not use plain LRU?"** One large scan floods the cache with pages read once. Engines use midpoint insertion, ring buffers or clock with usage counts to resist that, and clock avoids a lock on every hit.
- **"Why do slotted pages use an indirection array?"** So tuples can move inside a page during compaction while their (page, slot) address, stored in indexes, stays the same.
- **"What changes on SSDs?"** Random reads get much cheaper, so index scans win over a wider range, but sequential reads still deliver far more bytes per second, and planner costs should be tuned.

## Practice

1. A row has 60 bytes of column data. Using an 8 KB PostgreSQL page with a 24-byte page header, a 24-byte tuple header and a 4-byte slot, how many rows fit per page? How many pages does a 50-million-row table need?

> [!TIP]
> **Answer:** Each row costs 24 + 60 + 4 = 88 bytes. 8,168 / 88 ≈ 92.8, so 92 rows per page. 50,000,000 / 92 ≈ 543,479 pages, about 4.45 GB at 8,192 bytes per page.

2. In the clock sweep animation, frames hold A:0, F:0, G:1, D:3, E:0 and the hand points at D. Page H is needed. Which frame is evicted, and what is D's count afterwards?

> [!TIP]
> **Answer:** The hand decrements D from 3 to 2 and moves to E. E has count 0, so E is evicted and H is loaded with count 1. D keeps count 2.

## Recap

- Databases read and write whole pages: 8 KB by default in PostgreSQL, 16 KB in InnoDB.
- A slotted page has a header, a slot array growing forward and tuples growing backward; a row's address is (page, slot).
- Row size includes a tuple header, alignment padding and a 4-byte slot; column order can change it.
- The buffer pool caches pages in frames with pin counts and dirty flags; a dirty victim costs a write before the read.
- Plain LRU is flooded by large scans; InnoDB uses midpoint insertion and PostgreSQL uses clock sweep with usage counts plus ring buffers.
- Random I/O costs far more than sequential I/O on HDD and still much more on SSD, so count pages and access patterns, not rows.

## Further reading

- [PostgreSQL: Database Physical Storage](https://www.postgresql.org/docs/current/storage.html): the official chapter on files, forks, pages and TOAST.
- [PostgreSQL: Database Page Layout](https://www.postgresql.org/docs/current/storage-page-layout.html): the exact page header, item identifier and tuple header formats.
- [PostgreSQL: Resource Consumption](https://www.postgresql.org/docs/current/runtime-config-resource.html): `shared_buffers` and related memory settings, with sizing guidance.
- [PostgreSQL buffer manager README](https://github.com/postgres/postgres/blob/master/src/backend/storage/buffer/README): how clock sweep, usage counts and ring buffers work in the source.
- [MySQL: InnoDB Buffer Pool](https://dev.mysql.com/doc/refman/8.0/en/innodb-buffer-pool.html): the midpoint insertion LRU and its tuning parameters.
