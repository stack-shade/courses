---
title: "Pages, buffers and storage layout"
subtitle: "Module 5: Storage engines and internals"
---

<!-- layout: title -->
# Pages, buffers and storage layout
Why a database thinks in pages, not rows.

???
This lesson opens the storage engine module. We look at how rows are packed into pages, how the buffer pool decides which pages stay in memory, and why reading in order beats reading at random.

---

<!-- layout: numbers -->
# The smaller query is slower
- **100,000 rows** via an index on HDD: about **1,000 s**
- **10 million rows** by full scan on HDD: about **9 s**
- **1.3 GB** table, nothing cached (illustrative devices)

???
An index scan that reads one percent of the rows can be a hundred times slower than reading every row. The reason is that scattered rows mean scattered page reads. Random reads on a hard disk cost about ten milliseconds each, while a scan streams at about one hundred and fifty megabytes per second.

---

<!-- layout: diagram -->
# The mental model
```mermaid
flowchart LR
    Q["Executor"] -->|"get page"| BP["Buffer pool"]
    BP -->|"hit"| Q
    BP -->|"miss: read"| D[("Disk")]
    BP -->|"evict dirty: write"| D
```
A hit costs memory time. A miss costs a device read.

???
Every row access is really a page access. The buffer pool either has the page, which is cheap, or must fetch it, which is slow. If the frame it reuses holds a changed page, that page must be written first, after its log records are flushed.

---

<!-- layout: section -->
# Pages
Fixed-size blocks, packed with variable-size rows.

???
First, what a page is and how rows fit inside it. Every later structure in this module, from B-trees to column files, is built from pages.

---

<!-- layout: compare -->
# Default page sizes
## PostgreSQL
- **8 KB** pages
- Set at compile time (`BLCKSZ`)
- Tables are heap files
## InnoDB
- **16 KB** pages
- Set at instance creation (`innodb_page_size`)
- Tables are clustered on the primary key

???
PostgreSQL uses eight kilobyte pages and InnoDB uses sixteen by default. Bigger pages help scans and B-tree fan-out, while smaller pages waste less on single-row reads. The two engines also differ in where rows live: a heap in PostgreSQL, the primary key tree in InnoDB.

---

<!-- layout: diagram -->
# The slotted page
```mermaid
flowchart LR
    H["Header 24 B"] --> S["Slots 4 B each"]
    S --> F["Free space"]
    F --> T["Tuples from the end"]
```
A row's address is (page, slot), which PostgreSQL calls the ctid.

???
The header records where free space starts and ends. The slot array grows forward and the tuples grow backward from the end. Because indexes point at slot numbers, the engine can move tuple bytes during compaction without breaking any index entry.

---

<!-- layout: code -->
# Column order changes row size
```sql
-- 32 bytes of data per row: padding after each boolean
CREATE TABLE a (f1 boolean, n1 bigint, f2 boolean, n2 bigint);

-- 18 bytes of data per row: 8-byte columns first
CREATE TABLE b (n1 bigint, n2 bigint, f1 boolean, f2 boolean);
```

???
A bigint must start on an eight byte boundary, so a boolean before it wastes seven bytes. Reordering the same columns saves fourteen bytes per row. On a hundred million rows that is about one point four gigabytes that every scan no longer reads.

---

<!-- layout: numbers -->
# How many rows fit?
- **24 + 100 + 4 = 128 B** per row with 100 B of data
- **8,168 B** usable in an 8 KB page
- **63 rows** per page
- **158,730 pages** for 10 M rows, about **1.3 GB**

???
To estimate, add the tuple header, the data and the slot, and divide into the usable space. These are the numbers behind the opening example, and you will reuse this method whenever you estimate I/O.

---

<!-- layout: section -->
# The buffer pool
Which pages stay in memory, and which go.

???
Now the cache that sits between the executor and the disk. Its job is to turn as many reads as possible into memory reads.

---

<!-- layout: bullets -->
# What each frame tracks
- The page it holds, found through a **hash table**
- A **pin count**: pinned frames cannot be evicted
- A **dirty flag**: changed in memory, not yet written
- **Usage data** for the eviction policy

???
The buffer pool is an array of page-sized frames in shared memory. A hash table maps page identifiers to frames. Pins protect pages in use, and dirty flags tell the engine which victims need writing before reuse.

---

<!-- layout: anim -->
# Plain LRU is flooded by a scan

```anim
{
  "type": "array",
  "title": "LRU list, front is most recent",
  "frames": [
    { "values": ["root", "idx7", "acct9", "acct3", "acct5"], "highlight": [0, 1, 2], "caption": "Hot pages sit near the front." },
    { "values": ["scan1", "root", "idx7", "acct9", "acct3"], "highlight": [0], "caption": "A scan page enters the front; acct5 is evicted." },
    { "values": ["scan3", "scan2", "scan1", "root", "idx7"], "highlight": [0, 1], "caption": "More scan pages push out hot pages." },
    { "values": ["scan5", "scan4", "scan3", "scan2", "scan1"], "muted": [0, 1, 2, 3, 4], "caption": "Only pages that will never be reused remain." }
  ]
}
```

???
Under plain LRU, every page a scan touches becomes the most recently used. Hot pages such as the index root slide towards the tail and are evicted. After a few steps the pool holds only scan pages, which nobody will read again.

---

<!-- layout: compare -->
# Two fixes for flooding
## InnoDB midpoint insertion
- New pages enter the **old sublist**, 37% by default
- Promoted only if touched again later
- One-pass scans age out quietly
## PostgreSQL
- **Clock sweep** with usage counts up to 5
- Large scans use a small **ring buffer**
- No list lock on every hit

???
InnoDB keeps LRU but inserts new pages near the tail, so a page must prove itself twice before it becomes hot. PostgreSQL uses an approximation called clock sweep and gives big scans their own small ring of buffers.

---

<!-- layout: anim -->
# Clock sweep finds a victim

```anim
{
  "type": "array",
  "title": "Clock sweep (page:usage count)",
  "frames": [
    { "values": ["A:2", "B:0", "C:1", "D:3", "E:1"], "pointers": { "hand": 0 }, "caption": "Page F is needed; the hand is at A." },
    { "values": ["A:1", "B:0", "C:1", "D:3", "E:1"], "pointers": { "hand": 1 }, "highlight": [0], "caption": "A's count drops from 2 to 1." },
    { "values": ["A:1", "F:1", "C:1", "D:3", "E:1"], "pointers": { "hand": 2 }, "highlight": [1], "caption": "B is at 0, so F replaces B." },
    { "values": ["A:1", "F:1", "C:1", "D:4", "E:1"], "pointers": { "hand": 2 }, "highlight": [3], "caption": "A hit on D raises its count; nothing moves." }
  ]
}
```

???
The hand sweeps round the frames. A non-zero count is decremented and the hand moves on. A zero count means the frame is evicted. A hit only increments a counter, which is why clock scales better than exact LRU on many cores.

---

<!-- layout: code -->
# Hit ratio dominates cost
```text
average = hit × 1 µs + (1 − hit) × 100 µs   # illustrative SSD

99% hits: 0.99 + 1.00  = 1.99 µs per page
90% hits: 0.90 + 10.00 = 10.90 µs per page
```

???
With an illustrative one microsecond for a hit and one hundred for a miss, dropping from ninety-nine to ninety percent hits makes every page access more than five times slower. Misses dominate the average, and on a hard disk the gap is far wider.

---

<!-- layout: numbers -->
# Sequential beats random (illustrative)
- **HDD**: 10 ms random read, **0.8 MB/s** random vs **150 MB/s** streaming
- **NVMe SSD**: 0.1 ms random read, **80 MB/s** at depth 1 vs **2,000 MB/s**
- **Break-even** for the 1.3 GB table: about **870** rows on HDD, **6,500** on SSD

???
These are round illustrative numbers, not measurements. On a hard disk, streaming delivers nearly two hundred times more bytes per second than random reads. On an SSD the factor is smaller but still large, so an index only wins when few, scattered rows match.

---

<!-- layout: quiz -->
# A frame's page is dirty when it is chosen as a victim. What happens?
- It is discarded; the WAL will rebuild it
- Its WAL is flushed, the page is written, then the new page is read (correct)
- The new page waits until the next checkpoint
- The frame is skipped forever

???
A dirty page holds changes not yet on disk, so it must be written before the frame is reused. By the write-ahead rule its log records go first. This is why background writers clean pages ahead of time.

---

<!-- layout: recap -->
# Recap
- Engines read **pages**: 8 KB in PostgreSQL, 16 KB in InnoDB
- Slotted pages give rows a stable **(page, slot)** address
- The buffer pool caches frames with **pins** and **dirty flags**
- Plain LRU floods; use **midpoint insertion** or **clock sweep**
- Count **pages** and **random versus sequential** I/O, not rows

???
That is the foundation for the rest of the module. Next lesson we build the B-tree on top of these pages and work out why it stays only three or four levels deep.
