---
title: "LSM trees and compaction"
subtitle: "Module 5: Storage engines and internals"
---

<!-- layout: title -->
# LSM trees and compaction
Cheap writes now, organised later.

???
This lesson covers the log-structured merge tree, the design behind many write-heavy storage engines. We follow a write and a read, size a Bloom filter, and compare compaction strategies.

---

<!-- layout: numbers -->
# Small writes, big bill
- **100,000 points/s** at **100 B** each: only **10 MB/s**
- **8 KB** leaf rewritten per random B-tree insert
- **Hundreds ×** write amplification once the index exceeds memory

???
The data rate is tiny compared with what an SSD can stream. But random inserts into a large B-tree turn each hundred-byte write into a page read and an eight kilobyte page write. The device drowns in small random I/O.

---

<!-- layout: statement -->
# Never update in place
Buffer writes in memory, write sorted files sequentially, merge them later.

???
That is the LSM idea from O'Neil and colleagues in 1996, popularised by Bigtable in 2006. Every data file is written once, in order, and never modified. The cost moves to reads and to background merging.

---

<!-- layout: diagram -->
# The write path
```mermaid
flowchart LR
    W["Write"] --> L["WAL append"]
    W --> M["Memtable"]
    M -->|"flush"| S0["L0 SSTables"]
    S0 -->|"compact"| S1["L1 ... Ln"]
```
The write is acknowledged after the WAL and memtable.

???
A write appends to the log for durability and inserts into a sorted in-memory table. When the memtable fills, it is written out as an immutable sorted file. Background compaction merges those files into deeper levels.

---

<!-- layout: bullets -->
# Inside an SSTable
- **Sorted** key-value pairs, written once, never changed
- **Data blocks** of a few KB, often compressed
- **Index block**: first key of each block
- **Bloom filter**: is the key maybe here?

???
The index block and filter are small and cached, so checking one file for a key usually costs zero or one disk reads. Updates are new records with newer sequence numbers, and deletes are tombstones.

---

<!-- layout: section -->
# Reads and Bloom filters
Finding the newest version of a key.

???
Because a key can live in several files, a read must search from newest to oldest. Bloom filters keep that search cheap for point lookups.

---

<!-- layout: anim -->
# A point lookup

```anim
{
  "type": "graph",
  "title": "Get d",
  "nodes": [
    { "id": "g", "label": "Get d", "col": 0, "row": 2 },
    { "id": "m", "label": "Memtable", "col": 1, "row": 0 },
    { "id": "f1", "label": "L0 file 2", "col": 2, "row": 1 },
    { "id": "f2", "label": "L0 file 1", "col": 3, "row": 2 },
    { "id": "l1", "label": "L1 file", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "g", "to": "m" },
    { "from": "g", "to": "f1" },
    { "from": "g", "to": "f2" },
    { "from": "g", "to": "l1" }
  ],
  "frames": [
    { "active": ["g", "m"], "edges": [["g", "m"]], "status": { "m": "not here" }, "caption": "Memtable first: no d." },
    { "active": ["g", "f1", "f2"], "edges": [["g", "f1"], ["g", "f2"]], "status": { "m": "not here", "f1": "bloom: no", "f2": "bloom: no" }, "caption": "Both L0 filters say no: no disk reads." },
    { "active": ["g", "l1"], "edges": [["g", "l1"]], "status": { "m": "not here", "f1": "bloom: no", "f2": "bloom: no", "l1": "d = 9" }, "caption": "The L1 filter says maybe; one block read finds d." }
  ]
}
```

???
The lookup checks the memtable in memory. The two L0 files overlap, so both filters are checked, and both say no. In L1 only one file can hold d, its filter says maybe, and a single block read finds the value.

---

<!-- layout: code -->
# Bloom filter false positives
```text
p ≈ (1 − e^(−k·n/m))^k        m bits, n keys, k hashes
best k = (m / n) × ln 2
then p ≈ 0.6185^(m / n)

 5 bits/key  ->  about 9%
10 bits/key  ->  about 0.82%
16 bits/key  ->  about 0.05%
```

???
A Bloom filter never misses a key that is present, but sometimes says maybe for one that is absent. With the best number of hashes, the rate depends only on bits per key. Ten bits per key gives under one percent, and a billion keys then need one point two five gigabytes of filter.

---

<!-- layout: section -->
# Compaction
Merging sorted runs before they pile up.

???
Flushes keep adding files. Compaction merges them, keeps the newest version of each key, and drops dead data.

---

<!-- layout: anim -->
# Flush, then compact

```anim
{
  "type": "table",
  "title": "A tiny LSM tree",
  "columns": ["Component", "Contents"],
  "frames": [
    { "rows": [["Memtable", "a=1 c=3 f=6"], ["L0", "-"], ["L1 (last)", "a=0 b=2 d=4"]], "caption": "Writes sit in the memtable." },
    { "rows": [["Memtable", "-"], ["L0", "[a=1 c=3 f=6]"], ["L1 (last)", "a=0 b=2 d=4"]], "highlight": [[1, 1]], "caption": "Flush: one sorted L0 file." },
    { "rows": [["Memtable", "-"], ["L0", "[b=del d=9] [a=1 c=3 f=6]"], ["L1 (last)", "a=0 b=2 d=4"]], "highlight": [[1, 1]], "caption": "A second flush adds a tombstone for b." },
    { "rows": [["Memtable", "-"], ["L0", "-"], ["L1 (last)", "a=1 c=3 d=9 f=6"]], "highlight": [[2, 1]], "caption": "Compaction keeps newest values and drops b." }
  ]
}
```

???
The memtable flushes to a sorted L0 file. A later flush carries a tombstone for b and a new d. Compaction merges everything into L1, keeps the newest a and d, and drops b with its tombstone because L1 is the bottom level.

---

<!-- layout: compare -->
# Two compaction strategies
## Leveled
- One sorted run per level, **10×** larger each
- Point read: about **one file per level**
- Space amp about **1.1**
- Write amp can reach the **tens**
## Size-tiered
- Merge **similar-sized runs**, for example 4 at a time
- Fewer rewrites per byte
- More runs to check and scan
- Up to about **2×** space during big merges

???
Leveled compaction keeps reads and space tight and pays with extra rewriting. Size-tiered compaction rewrites less but leaves more runs alive and needs room for big merges. RocksDB calls its size-tiered style universal compaction.

---

<!-- layout: numbers -->
# Worked example: 10 MB/s of writes (illustrative)
- **Leveled**: about **20 to 40×**, so roughly **300 MB/s** of device writes
- **Size-tiered**: about **8×**, so roughly **80 MB/s**
- **Space**: about **111 GB** versus a peak near **200 GB** for 100 GB live
- **Point reads**: about **1.07** versus **1.16** disk reads

???
For a hundred gigabytes of live data, leveled compaction writes far more but stays compact on disk. Size-tiered compaction saves write bandwidth but needs about twice the disk at its peak. Both serve point reads near one disk read thanks to the filters.

---

<!-- layout: diagram -->
# Choosing an engine
```mermaid
flowchart TD
    Q{"Workload?"} -->|"write-heavy"| L["LSM tree"]
    Q -->|"read and range heavy"| B["B-tree"]
    L --> C{"Disk tight?"}
    C -->|"yes"| LV["Leveled"]
    C -->|"no"| ST["Size-tiered"]
```
A starting point; benchmark with your own data.

???
Write-heavy workloads with random keys lean towards LSM trees, and read and range-heavy ones towards B-trees. Within LSM, tight disk favours leveled compaction. Always confirm with a benchmark, because cache size and key patterns change the answer.

---

<!-- layout: bullets -->
# What goes wrong
- **Compaction debt**: L0 grows, reads slow, writes stall
- **Tombstone buildup**: scans skip thousands of deletes
- **Space spikes** during large merges
- **Long WAL replay** with huge memtables

???
If writes outrun compaction, files pile up and the engine throttles writes. Delete-heavy queue patterns leave tombstones in exactly the range everyone scans. And a big merge can fill a disk that looked comfortable.

---

<!-- layout: quiz -->
# Why can a tombstone not be dropped while merging L1 into L2 if L3 exists?
- Tombstones are needed for the WAL
- An older value of the key in L3 would reappear (correct)
- Bloom filters require tombstones
- L2 files cannot hold deletes

???
A tombstone hides every older version below it. If it disappears before reaching the bottom, an old value in L3 becomes visible again. So tombstones travel down until nothing older can exist.

---

<!-- layout: recap -->
# Recap
- Writes: **WAL + memtable**, flushed to immutable **SSTables**
- Reads: newest to oldest, **Bloom filters** skip most files
- **p ≈ 0.6185^(bits per key)**: 10 bits gives about 1%
- **Leveled** favours reads and space; **size-tiered** favours writes
- Pick engines by **read, write and space amplification**

???
LSM trees trade read and space work for cheap sequential writes. Next lesson we change the layout in a different direction: storing data by column for analytics.
