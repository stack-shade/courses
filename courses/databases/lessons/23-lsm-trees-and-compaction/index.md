---
title: "LSM trees and compaction"
slug: "23-lsm-trees-and-compaction"
number: 23
module: "internals"
summary: "Memtables, the WAL, SSTables, Bloom filters, leveled and size-tiered compaction, and the read, write and space amplification trade-off."
objectives:
  - "Explain the LSM write and read paths"
  - "Compute Bloom filter false-positive rates and compare compaction strategies"
  - "Choose between B-trees and LSM trees using read, write and space amplification"
prerequisites: ["22-b-trees-in-depth"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "O'Neil, Cheng, Gawlick and O'Neil, The Log-Structured Merge-Tree (Acta Informatica, 1996)"
    url: "https://doi.org/10.1007/s002360050048"
  - title: "Chang et al., Bigtable: A Distributed Storage System for Structured Data (OSDI 2006)"
    url: "https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/"
  - title: "RocksDB wiki"
    url: "https://github.com/facebook/rocksdb/wiki"
  - title: "RocksDB wiki: Leveled Compaction"
    url: "https://github.com/facebook/rocksdb/wiki/Leveled-Compaction"
  - title: "RocksDB wiki: RocksDB Bloom Filter"
    url: "https://github.com/facebook/rocksdb/wiki/RocksDB-Bloom-Filter"
---

## Why this matters

A metrics service ingests 100,000 data points per second, each about 100 bytes. That is only 10 MB/s of new data. A modest SSD can write hundreds of MB/s sequentially. This should be easy.

Store the points in a B-tree keyed by (series, timestamp), and it is not. There are millions of series, so consecutive inserts land on different leaves all over the tree. Once the index outgrows memory, each insert needs its leaf read from disk, and each dirty 8 KB leaf is written back for a change of about 100 bytes. Lesson 22 showed that this write amplification can reach the hundreds for random inserts. The device spends its time on small random I/O, not on your data.

The **log-structured merge tree (LSM tree)**, introduced by O'Neil and colleagues in 1996, takes the opposite approach. Never update data in place. Collect writes in memory, sort them, and write them out in large sequential files. Merge those files in the background. Bigtable (2006) brought the design to large-scale systems, and storage engines such as LevelDB, RocksDB and Cassandra's are built on it.

The catch is that a key may now live in several files at once, so reads and disk space pay for the cheap writes. This lesson shows exactly how much, and how compaction strategies move the cost around.

## Mental model

Think of a busy office's paperwork. New forms go into an in-tray on the desk, which is fast. When the tray is full, someone sorts it and files it as one bundle. Over time there are many bundles, and finding a form means checking the tray and then the bundles from newest to oldest. So at night, a clerk merges bundles into bigger sorted binders and throws away forms that later forms replaced.

```mermaid
flowchart LR
    W["Write"] --> L["WAL append"]
    W --> M["Memtable (sorted, RAM)"]
    M -->|"full: flush"| S0["L0 SSTables"]
    S0 -->|"compaction"| S1["L1"]
    S1 -->|"compaction"| S2["L2 ... Ln"]
    R["Read"] --> M
    R --> S0
    R --> S1
```

Notice that the write path touches only memory and an append-only log. All disk writes of table data are large, sequential and done in the background. The read path, by contrast, may have to look in several places.

## The write path

### WAL and memtable

A write does two things:

1. Append the record to a **write-ahead log** (WAL) on disk, so it survives a crash. This is the same idea as lesson 20.
2. Insert the record into the **memtable**, an in-memory sorted structure. RocksDB uses a skip list by default.

The write is then acknowledged. No data file was touched. An update is just a new record for the same key with a newer sequence number. A delete is a new record too, called a **tombstone**, which says "this key is gone as of now".

### Flushing to SSTables

When the memtable reaches a size limit (RocksDB's `write_buffer_size` defaults to 64 MB), it becomes immutable, a fresh memtable takes new writes, and a background thread writes the old one to disk as a **sorted string table (SSTable)**. The name comes from Bigtable.

An SSTable is an immutable file of key-value pairs sorted by key. It is written once, sequentially, and never modified. It typically contains:

- **data blocks** of a few KB, each holding a run of sorted entries, often compressed;
- an **index block** with the first key of each data block, so one lookup reads one data block;
- a **Bloom filter** over the file's keys;
- a footer pointing to the rest.

Once the SSTable is safely written, the WAL segment that covered that memtable can be deleted.

```mermaid
flowchart TD
    SST["SSTable file (immutable)"] --> DB["Data blocks: sorted entries"]
    SST --> IB["Index block: first key per block"]
    SST --> BF["Bloom filter: is key maybe here?"]
    SST --> FT["Footer: offsets"]
```

Notice that the index block and Bloom filter are small enough to keep in memory, so checking one SSTable for a key usually costs zero or one disk reads.

## The read path and Bloom filters

### Looking up one key

A point lookup must find the **newest** version of the key, so it searches from newest to oldest:

1. The active memtable, then any immutable memtables waiting to flush.
2. Level 0 files, newest first. Files in L0 come straight from flushes, so their key ranges can overlap, and each one may need checking.
3. Each deeper level. From L1 down, files in a level do not overlap, so at most one file per level can hold the key.

The search stops at the first version it finds. If that version is a tombstone, the answer is "not found".

Without help, a missing key would cost a disk read in every file. The fix is a Bloom filter per file.

### How a Bloom filter works

A **Bloom filter** is a bit array of *m* bits with *k* hash functions. To add a key, set the *k* bits its hashes point to. To test a key, check those *k* bits. If any is 0, the key is definitely not in the file. If all are 1, the key is *probably* there; the bits may have been set by other keys. A Bloom filter never gives a false negative, only false positives.

After inserting *n* keys, the false-positive probability is approximately:

```text
p ≈ (1 − e^(−k·n/m))^k
```

It is lowest when *k* = (*m*/*n*) × ln 2. At that *k*, the formula simplifies to *p* ≈ 0.6185^(*m*/*n*). So the error rate depends only on **bits per key**:

| Bits per key (m/n) | Best k (rounded) | False-positive rate |
|---|---|---|
| 5 | 3 | about 9% |
| 8 | 6 | about 2.2% |
| 10 | 7 | about 0.82% |
| 16 | 11 | about 0.05% |

Ten bits per key, about 1% false positives, is a common choice; RocksDB's documentation uses it in its examples. A billion keys at 10 bits each need 1.25 GB of filter memory.

```python
import math

def bloom_fp(bits_per_key: float, k: int) -> float:
    """False-positive rate of a Bloom filter with m/n bits per key and k hashes."""
    return (1 - math.exp(-k / bits_per_key)) ** k

for b in (5, 8, 10, 16):
    k = max(1, round(b * math.log(2)))
    print(b, k, f"{bloom_fp(b, k):.4%}")
# 5 3 9.1849%
# 8 6 2.1577%
# 10 7 0.8194%
# 16 11 0.0459%
```

```anim
{
  "type": "graph",
  "title": "Point lookup for key d",
  "nodes": [
    { "id": "g", "label": "Get d", "col": 0, "row": 2 },
    { "id": "m", "label": "Memtable", "col": 1, "row": 0 },
    { "id": "f1", "label": "L0 file 2", "col": 2, "row": 1 },
    { "id": "f2", "label": "L0 file 1", "col": 3, "row": 2 },
    { "id": "l1", "label": "L1 file", "col": 4, "row": 3 },
    { "id": "blk", "label": "Data block", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "g", "to": "m" },
    { "from": "g", "to": "f1" },
    { "from": "g", "to": "f2" },
    { "from": "g", "to": "l1" },
    { "from": "l1", "to": "blk", "label": "1 read" }
  ],
  "frames": [
    { "active": ["g", "m"], "edges": [["g", "m"]], "status": { "m": "not here" }, "caption": "The memtable is checked first, in memory, and has no d." },
    { "active": ["g", "f1"], "edges": [["g", "f1"]], "status": { "m": "not here", "f1": "bloom: no" }, "caption": "The newest L0 file's Bloom filter says no, so no disk read." },
    { "active": ["g", "f2"], "edges": [["g", "f2"]], "status": { "m": "not here", "f1": "bloom: no", "f2": "bloom: no" }, "caption": "The older L0 file's filter also says no." },
    { "active": ["g", "l1"], "edges": [["g", "l1"]], "status": { "m": "not here", "f1": "bloom: no", "f2": "bloom: no", "l1": "bloom: maybe" }, "caption": "In L1 only one file covers d, and its filter says maybe." },
    { "active": ["l1", "blk"], "edges": [["l1", "blk"]], "status": { "m": "not here", "f1": "bloom: no", "f2": "bloom: no", "l1": "bloom: maybe", "blk": "d = 9" }, "caption": "One data block read finds d = 9: one disk read in total." }
  ]
}
```

Notice that four places were checked but only one disk read happened. The filters and index blocks did the rest in memory. Without filters, each L0 file would have cost a read.

### What Bloom filters cannot do

Bloom filters answer "is this exact key here?". They do not help range scans. A scan over keys `a` to `m` must open an iterator on every memtable and on every sorted run whose range overlaps, and merge them, keeping the newest version of each key. More sorted runs means more work per scan. That is why the number of runs, which compaction controls, matters so much.

## Compaction

Without cleanup, flushes would create an ever-growing pile of files. Reads would slow down, and overwritten values and tombstones would use space forever. **Compaction** reads several sorted files, merges them like the merge step of merge sort, keeps only the newest version of each key, drops tombstones once nothing older can be underneath them, and writes new sorted files. Then it deletes the inputs.

```anim
{
  "type": "table",
  "title": "Flush and compaction of a small LSM tree",
  "columns": ["Component", "Contents"],
  "frames": [
    { "rows": [["Memtable", "a=1 c=3 f=6"], ["L0", "-"], ["L1 (last)", "a=0 b=2 d=4"]], "highlightRows": [0], "caption": "New writes sit in the memtable; L1 holds older sorted data." },
    { "rows": [["Memtable", "-"], ["L0", "[a=1 c=3 f=6]"], ["L1 (last)", "a=0 b=2 d=4"]], "highlight": [[1, 1]], "caption": "The full memtable is flushed as one sorted L0 file." },
    { "rows": [["Memtable", "b=del d=9"], ["L0", "[a=1 c=3 f=6]"], ["L1 (last)", "a=0 b=2 d=4"]], "highlightRows": [0], "caption": "New writes arrive: a tombstone for b and a new value for d." },
    { "rows": [["Memtable", "-"], ["L0", "[b=del d=9] [a=1 c=3 f=6]"], ["L1 (last)", "a=0 b=2 d=4"]], "highlight": [[1, 1]], "caption": "A second flush adds another L0 file; L0 files may overlap." },
    { "rows": [["Memtable", "-"], ["L0", "-"], ["L1 (last)", "a=1 c=3 d=9 f=6"]], "highlight": [[2, 1]], "caption": "Compaction merges into L1, keeping newest values; b and its tombstone vanish." }
  ]
}
```

Notice the last step. Old `a=0` and `d=4` are dropped because newer versions exist. The tombstone for `b` can be dropped together with `b=2` only because L1 is the last level here; in a deeper tree it must travel down until it reaches the bottom, or an older `b` below could reappear.

There are two main strategies for deciding what to merge and when.

### Leveled compaction

Data is organised into levels L1, L2, … Ln. Each level is one sorted run split into many files with non-overlapping key ranges. Each level has a target size about 10 times the previous one. In RocksDB, `max_bytes_for_level_base` (256 MB by default) sets L1's size and `max_bytes_for_level_multiplier` (default 10) sets the ratio.

When a level exceeds its target, the engine picks one file in it, finds the files in the next level whose key ranges overlap it, merges them, and writes the result into the next level.

- **Reads:** at most one file per level beyond L0, so a point lookup checks about *L0 files + number of levels* filters.
- **Space:** with a ratio of 10, the last level holds about 90% of the data, so stale versions in upper levels add only about 11%. Space amplification is about 1.1.
- **Writes:** merging one file into a level 10 times larger can rewrite up to about 10 times as many bytes of the next level. A common rough estimate is that each byte is rewritten up to about the ratio at each level it passes through, so write amplification can reach the tens.

### Size-tiered compaction

Instead of fixed levels, the engine waits until there are several sorted runs of similar size, say 4, and merges them into one run about 4 times larger. Those larger runs eventually merge with each other, and so on. Cassandra calls this size-tiered compaction; RocksDB's closest equivalent is called universal compaction.

- **Writes:** each byte is rewritten once per tier. With a merge factor of 4, data that grows from a 64 MB flush to a 100 GB run passes through about log₄(1,600) ≈ 5 to 6 tiers, so write amplification is lower.
- **Reads:** there are more sorted runs alive at once, often several per tier, so lookups check more filters and range scans merge more iterators.
- **Space:** before a big merge finishes, both the inputs and the output exist. Merging the largest runs can briefly need about twice the data size on disk, and duplicates of overwritten keys live longer.

```mermaid
flowchart TD
    subgraph LV["Leveled"]
        A1["L1 256 MB"] --> A2["L2 2.56 GB"]
        A2 --> A3["L3 25.6 GB"]
    end
    subgraph ST["Size-tiered"]
        B1["4 runs of 64 MB"] --> B2["1 run of 256 MB"]
        B2 --> B3["4 runs of 256 MB, then 1 GB"]
    end
```

Notice the shape. Leveled keeps one sorted run per level and pays to keep it that way. Size-tiered lets runs pile up and merges them in bigger, rarer batches.

## Read, write and space amplification

Three ratios describe any storage engine:

- **Write amplification:** bytes written to the device ÷ bytes the application wrote.
- **Read amplification:** disk reads (or bytes read) per logical read.
- **Space amplification:** bytes on disk ÷ bytes of live data.

You cannot minimise all three at once. Compaction strategies, and the choice between B-trees and LSM trees, are choices about which one to pay.

| Engine | Write amp | Point read amp | Range scan cost | Space amp |
|---|---|---|---|---|
| B-tree, random updates | High: a page per small change | About 1 read, upper levels cached | Low: linked leaves | About 1.3 to 1.5 from partly full pages |
| LSM, leveled | Medium: up to tens | About 1 read plus filter false positives | Medium: one run per level | About 1.1 |
| LSM, size-tiered | Lower | More filter checks | Higher: many runs | Up to about 2 during big merges |

These are rough, order-of-magnitude comparisons. Real numbers depend heavily on key distribution, value size, cache size and tuning, so benchmark with your own workload before choosing.

```mermaid
flowchart TD
    Q{"Workload?"} -->|"write-heavy, random keys"| L["LSM tree"]
    Q -->|"read-heavy, many range scans"| B["B-tree"]
    L --> C{"Disk space tight?"}
    C -->|"yes"| LV["Leveled compaction"]
    C -->|"no, writes matter most"| ST["Size-tiered compaction"]
```

Notice that this is a starting point, not a rule. Many B-tree engines handle write-heavy loads fine when the working set fits in memory, and LSM engines can serve reads well with enough cache and filters.

## Worked example

You are choosing a compaction strategy for a key-value store. Assumptions (illustrative):

- 100 GB of live data, values about 1 KB.
- 10,000 writes per second, so 10 MB/s of user data, mostly overwrites of existing keys.
- Memtable 64 MB, L1 256 MB, level ratio 10, Bloom filters at 10 bits per key.
- One SSD, rated well above the write rates below.

**Step 1: flush rate.** 64 MB / 10 MB/s ≈ one flush every 6.4 s, each a 64 MB sequential write.

**Step 2: leveled layout.** L1 = 256 MB, L2 = 2.56 GB, L3 = 25.6 GB, L4 = up to 256 GB, holding most of the 100 GB. Four levels plus L0.

**Step 3: leveled write amplification.** WAL 1× + flush 1× + rough upper estimate of up to about 10× per level for L1 to L4: up to about 42×. Realistically lower, so call it 20 to 40×. Device writes: 10 MB/s × 30 ≈ 300 MB/s.

**Step 4: size-tiered write amplification.** WAL 1× + flush 1× + about 6 tiers at 1× each ≈ 8×. Device writes: about 80 MB/s.

**Step 5: space.** Leveled: about 100 GB × 1.11 ≈ 111 GB. Size-tiered: steady state perhaps 120 to 150 GB with overwrites, peaking near 200 GB during the largest merge. Provision disk for the peak.

**Step 6: point reads.** Leveled: up to 4 L0 files + 4 levels = 8 filter checks. Expected false-positive reads: 8 × 0.0082 ≈ 0.07, so about 1.07 disk reads per found key. Size-tiered, say 20 live runs: 20 × 0.0082 ≈ 0.16, so about 1.16 reads. Both are fine for point reads.

**Step 7: range scans.** Leveled merges about 8 runs per scan; size-tiered about 20. If the workload scans a lot, that difference matters more than the point reads.

**Decision.** If the SSD's write endurance and bandwidth can absorb about 300 MB/s and the workload does range scans, choose leveled. If disk space is generous and write bandwidth is the bottleneck, choose size-tiered and budget about twice the data size on disk.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| B-tree | Predictable reads and range scans, in-place updates | Random writes, page-sized write amplification | Read-heavy OLTP, working set near memory |
| LSM, leveled | Low space amp, good point and range reads | Higher write amp, compaction I/O | Mixed workloads with limited disk |
| LSM, size-tiered | Lowest write amp | More runs to read, up to about 2× space at peaks | Write-heavy ingest with spare disk |
| More Bloom bits per key | Fewer wasted reads | More memory per key | Many point lookups for absent keys |
| Larger memtable | Fewer, larger flushes | More memory, longer WAL replay after a crash | High write rates |

Failure modes to plan for:

- **Compaction debt.** If writes arrive faster than compaction can merge, L0 files pile up and reads slow down. Engines then throttle or stall writes; RocksDB calls this a write stall. Watch pending compaction bytes.
- **Tombstone buildup.** Deleting many keys creates tombstones that range scans must skip until compaction removes them. A queue pattern ("delete the oldest item") can make scans read thousands of tombstones.
- **Space spikes.** A large size-tiered merge needs room for inputs and output at once. A disk at 60% can fill during compaction.
- **Long recovery.** A large memtable means a long WAL to replay after a crash.

## Common mistakes

- **Assuming LSM is always faster for writes:** if the data fits in memory, a B-tree's writes are also cheap. Measure with your data size and key pattern.
- **Expecting Bloom filters to help range scans:** they answer exact-key questions only. Range-heavy workloads need fewer sorted runs, which means leveled compaction or prefix filters.
- **Sizing disk for live data only:** compaction needs headroom, up to about 2× for size-tiered. Plan for the peak, not the average.
- **Ignoring compaction in capacity planning:** user writes of 10 MB/s can become hundreds of MB/s of device writes. Check SSD bandwidth and endurance against the amplified rate.
- **Using delete-heavy queue patterns on an LSM:** tombstones accumulate in exactly the range every consumer scans. Use time-partitioned tables or ranges that can be dropped in bulk.

## In an interview

LSM trees come up in "design a key-value store", "design a metrics or logging system", or "why does Cassandra (or RocksDB) write so fast?"

A strong answer covers: writes go to a WAL and a memtable; full memtables flush to immutable sorted SSTables; reads check the memtable then SSTables newest first, using per-file Bloom filters and block indexes; compaction merges runs and drops old versions and tombstones; leveled compaction favours reads and space, size-tiered favours writes; and the three amplification factors frame the trade-off against B-trees.

Likely follow-ups:

- **"How do deletes work?"** By writing a tombstone. It hides older versions until compaction reaches the bottom level, where both can be dropped.
- **"How big should the Bloom filter be?"** About 10 bits per key gives roughly 1% false positives, from p ≈ 0.6185^(bits per key). Each extra 4.8 bits per key cuts the rate about tenfold.
- **"What happens if compaction falls behind?"** Sorted runs pile up, read amplification grows, and the engine eventually slows or stalls writes to let compaction catch up.

## Practice

1. A file holds 2 million keys and has a 3 MB Bloom filter. How many bits per key is that, and what is the approximate false-positive rate with the best *k*?

> [!TIP]
> **Answer:** 3 MiB = 3 × 8,388,608 bits ≈ 25.2 million bits, so about 12.6 bits per key (12 if you count 1 MB as 10⁶ bytes). The best k is about 12.6 × 0.69 ≈ 9, and p ≈ 0.6185^12.6 ≈ 0.23%, roughly 1 in 400.

2. A leveled LSM has 6 L0 files and 5 levels below. A point lookup is for a key that does not exist. With filters at 10 bits per key, how many disk reads do you expect?

> [!TIP]
> **Answer:** 6 + 5 = 11 filter checks, each with about a 0.82% false-positive rate: 11 × 0.0082 ≈ 0.09 expected reads. Without filters it would be up to 11 reads.

3. Why can't compaction drop a tombstone for key `k` while merging L1 into L2, if L3 exists?

> [!TIP]
> **Answer:** An older version of `k` may still sit in L3. Dropping the tombstone early would let that old value reappear on the next read. The tombstone can only be dropped when no older data below could contain `k`.

## Recap

- LSM trees never update in place: writes go to a WAL and a sorted memtable, which flushes to immutable SSTables.
- Reads search newest to oldest; per-file Bloom filters and block indexes keep a point lookup near one disk read.
- Bloom false-positive rate: p ≈ (1 − e^(−kn/m))^k, about 0.6185^(m/n) at the best k; 10 bits per key gives about 1%.
- Compaction merges sorted runs, keeps the newest version and drops tombstones at the bottom.
- Leveled compaction gives low space and read amplification at higher write cost; size-tiered gives cheaper writes with more runs and temporary space.
- Choose between B-trees and LSM trees by which amplification your workload can least afford.

## Further reading

- [O'Neil et al., The Log-Structured Merge-Tree (1996)](https://doi.org/10.1007/s002360050048): the original paper, with its cost model for multi-component merging.
- [Bigtable (OSDI 2006)](https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/): memtables, SSTables, minor and major compactions, and Bloom filters in a production system.
- [RocksDB wiki](https://github.com/facebook/rocksdb/wiki): the architecture, tuning guide and options of a widely used LSM engine.
- [RocksDB wiki: Leveled Compaction](https://github.com/facebook/rocksdb/wiki/Leveled-Compaction): level targets, file picking and how amplification arises.
- [RocksDB wiki: RocksDB Bloom Filter](https://github.com/facebook/rocksdb/wiki/RocksDB-Bloom-Filter): filter formats, bits per key and false-positive rates.
