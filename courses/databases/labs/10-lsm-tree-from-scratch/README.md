---
title: "An LSM tree from scratch"
slug: "10-lsm-tree-from-scratch"
number: 10
afterLesson: "23-lsm-trees-and-compaction"
summary: "Build a memtable, SSTables, Bloom filters and compaction, then measure read and write amplification."
estimatedMinutes: 30
status: "review"
---

## Goal

A B-tree updates pages in place. A log-structured merge tree (LSM tree) never does. It buffers writes in memory, writes them out as sorted, immutable files, and merges those files in the background. Writes become cheap sequential appends. The price is paid elsewhere: a read may have to look in several files, and old versions take space until a merge removes them. Every LSM design is a choice about where to pay.

In this lab you work with an LSM tree in about 400 lines of Python (`lsm.py`), with tests. It counts every byte it writes and every table it reads. You will:

- watch the memtable flush into SSTables and compaction merge them into levels;
- follow a lookup through the memtable, Bloom filters and tables;
- measure write, read and space amplification for leveled compaction, size-tiered compaction and no compaction;
- turn off Bloom filters and compaction to see what they were buying.

It follows [LSM trees and compaction](../../lessons/23-lsm-trees-and-compaction/index.md).

```mermaid
flowchart TD
    W["put or delete"] --> M["memtable in memory"]
    M -->|"flush when full"| L0["L0: overlapping tables"]
    L0 -->|"compact 4 tables"| L1["L1: sorted, no overlap"]
    L1 -->|"compact one table"| L2["L2: 10x larger"]
    G["get"] --> M
    G --> L0
    G --> L1
    G --> L2
```

A write touches only the memtable. A get checks the memtable, then tables from newest to oldest, and stops at the first version it finds, which may be a delete marker (a tombstone).

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/10-lsm-tree-from-scratch
python3 -m unittest -v test_lsm.py
python3 lsm.py --help
```

The tests compare the tree with a Python `dict` under random puts and deletes, for all three strategies with and without Bloom filters. They also check that leveled tables never overlap within a level, that compaction reduces space, and that tombstones are dropped at the bottom level. They should end with `Ran 6 tests ... OK`.

What `lsm.py` models:

| Part | In this lab |
| --- | --- |
| Memtable | a dict; flushed when it holds `--memtable` distinct keys (default 1,000) |
| SSTable | sorted keys, sequence numbers and values, a key range and a Bloom filter. The key index is assumed to be in memory, so one "table read" is one data block read |
| Bloom filter | 10 bits per key and 7 hash functions by default |
| Leveled | L0 holds up to 4 overlapping tables. L1 holds as much as L0, and each level below holds 10× more. A full level pushes one table, chosen round-robin by key, into the level below |
| Tiered | when 4 tables fall in the same size tier (tiers grow by 4×), merge them into one bigger table |
| Tombstones | dropped only when no older table outside the merge could still hold the key |

The three measures:

- **Write amplification** = bytes written to tables (flushes and compactions) / bytes the user wrote.
- **Read amplification** = tables actually read per get. A table skipped by its key range or Bloom filter does not count.
- **Space amplification** = bytes stored in tables / bytes of the live data (newest value of every key not deleted).

## Steps

1. **Watch flushes and compactions.** The demo uses a memtable of 4 keys, so things happen fast.

   ```bash
   python3 lsm.py demo
   ```

   Expected output (real run, long lines shortened here):

   ```text
     4. delete k17     flush memtable -> T1[k03..k17] (4 entries)
        shape: L0:1
     8. put k17=v7     flush memtable -> T2[k02..k17] (4 entries)
        shape: L0:2
    12. put k05=v11    flush memtable -> T3[k00..k17] (4 entries)
        shape: L0:3
    17. put k11=v16    flush memtable -> T4[k06..k12] (4 entries) | compact L0 [T1, T2, T3, T4] + L1 [] -> L1 [T5[k00..k05], T6[k06..k14], T7[k16..k17]]
        shape: L0:0 L1:3
   ...
    33. put k05=v32    flush memtable -> T11[k02..k11] (4 entries) | compact L0 [T8, T9, T10, T11] + L1 [T5, T6, T7] -> L1 [T12[k00..k03], T13[k04..k07], T14[k08..k14], T15[k16..k19]] | compact L1 [T12[k00..k03]] + L2 [] -> L2 [T16[k00..k03]]
        shape: L0:0 L1:3 L2:1
   ```

   L0 tables overlap: T1, T2 and T3 all cover `k0x` to `k17`, because each is just whatever the memtable held. At the fourth table, compaction merges all of L0 into L1 and writes non-overlapping tables. 16 entries went in and 3 tables came out, because some keys had several versions. At step 33, L1 grows past its limit and pushes one table (T12) down into L2.

2. **Follow lookups.** The same command ends with:

   ```text
   Lookups (memtable first, then tables newest to oldest):
   key          result  in memtable  bloom checks  skipped by bloom  tables read
   ---  --------------  -----------  ------------  ----------------  -----------
   k01             v38          yes             0                 0            0
   k05             v32           no             1                 0            1
   k07             v33           no             1                 0            1
   k13  deleted/absent           no             2                 2            0
   k15  deleted/absent           no             1                 1            0
   k18  deleted/absent           no             1                 1            0
   ```

   `k01` is answered from memory. `k07` is in the newest L0 table, found with one read. `k13` falls inside the key ranges of two tables, but both Bloom filters say "definitely not here", so the lookup reads nothing. A Bloom filter can say "maybe" for a key that is not there (a false positive), but never "no" for a key that is.

3. **Compare the strategies.** Write 100,000 entries (5% deletes) over 20,000 keys, then run 2,000 gets of existing keys and 2,000 gets of keys that were never written.

   ```bash
   python3 lsm.py compare
   ```

   Expected output (real run, about 4 seconds):

   ```text
   100,000 writes (5% deletes) over 20,000 keys, 100-byte values, memtable 1,000 entries.
   Reads: 2,000 gets of written keys and 2,000 gets of keys never written.

   strategy  bloom bits            shape  flushes  compactions  write amp  reads/get (hit)  reads/get (miss)  space amp  bloom FP
   --------  ----------  ---------------  -------  -----------  ---------  ---------------  ----------------  ---------  --------
    leveled          10  L0:2 L1:3 L2:22       98          104        4.7             0.97              0.03       1.19      1.0%
     tiered          10         2 tables       98           32        3.0             0.99              0.02       1.86      0.8%
       none          10        98 tables       98            0        1.0             1.17              0.84       4.96      0.9%
   ```

   Read across the trade-off:

   - **Leveled** writes each byte 4.7 times, because a table is rewritten every time it moves down a level and merges with the level below. In return it stores only 1.19× the live data: each key has at most one version per level, and most data sits in the last level.
   - **Tiered** writes less (3.0×), because it merges only similar-sized tables. But a key can exist in several tiers at once, so it stores 1.86× the live data.
   - **No compaction** writes each byte once and has 98 tables holding 5× the live data. With Bloom filters, reads are still cheap here, which hides the cost until step 1 of Break it.

   The measured false positive rate of about 1% matches the textbook estimate for 10 bits per key, roughly 0.8%.

4. **Add levels and watch write amplification grow.** Use more keys and a smaller memtable so leveled compaction needs a fourth level.

   ```bash
   python3 lsm.py compare --ops 100000 --keys 50000 --memtable 250 --strategies leveled tiered
   ```

   ```text
   strategy  bloom bits                   shape  flushes  compactions  write amp  reads/get (hit)  reads/get (miss)  space amp  bloom FP
   --------  ----------  ----------------------  -------  -----------  ---------  ---------------  ----------------  ---------  --------
    leveled          10  L0:3 L1:4 L2:41 L3:168      399          771        9.7             0.87              0.04       1.22      0.7%
     tiered          10                6 tables      399          131        4.1             0.88              0.05       1.84      0.8%
   ```

   Each extra level adds another rewrite, and with a size ratio of 10, each table merge can rewrite up to about 10 tables' worth of the level below. Leveled write amplification roughly doubled to 9.7, while space amplification stayed near 1.2. Production LSM stores with many levels commonly report leveled write amplification in the tens. Tiered grew more slowly.

## Break it

1. **No Bloom filters.**

   ```bash
   python3 lsm.py compare --bloom-bits 0
   ```

   ```text
   strategy  bloom bits            shape  flushes  compactions  write amp  reads/get (hit)  reads/get (miss)  space amp  bloom FP
   --------  ----------  ---------------  -------  -----------  ---------  ---------------  ----------------  ---------  --------
    leveled           0  L0:2 L1:3 L2:22       98          104        4.7             3.25              3.52       1.19         -
     tiered           0         2 tables       98           32        3.0             1.08              2.00       1.86         -
       none           0        98 tables       98            0        1.0            20.45             97.83       4.96         -
   ```

   Every table whose key range covers the key must now be read. For leveled that is one per level plus the L0 tables: about 3.5 reads per get. Without compaction it is worse: a missing key needs all 98 tables read, and even an existing key needs 20 reads on average before its newest version turns up. Bloom filters and compaction solve different problems: filters skip tables that do not hold the key, and compaction keeps the number of tables small.

2. **A filter that is too small.** Give each key only 2 bits.

   ```bash
   python3 lsm.py compare --bloom-bits 2 --strategies none
   ```

   ```text
       none           2  98 tables       98            0        1.0             8.73             38.70       4.96     39.6%
   ```

   With 2 bits per key and one hash function, about 40% of "not here" answers become "maybe", and each one costs a wasted read. The 98 tables now cost 38.7 reads for a missing key. Filter memory is cheap compared with a disk read: at 10 bits per key, a billion keys need about 1.25 GB of filter.

3. **Delete without compaction.** Look again at the `none` rows: space amplification is 4.96. Every overwrite and every delete adds an entry and removes nothing, because only a merge can discard an old version or a tombstone. A tombstone also has to survive until it reaches the oldest data that might hold its key. Drop it earlier and the deleted value comes back. The `tiered` strategy in `lsm.py` drops tombstones only when a merge includes every table. Try changing that rule in `_compact_tiered` to drop them in any merge, then run `python3 -m unittest test_lsm.py` and watch the `dict` comparison find resurrected keys.

## Questions

1. In step 3, why is "reads/get (hit)" below 1.0 for leveled and tiered?
2. Leveled compaction's write amplification grows with the number of levels. Roughly how many levels does a store need for 1 TB of data with a 64 MB memtable and a size ratio of 10?
3. Why do L0 tables overlap while L1 tables do not? What does that cost on reads?
4. Your workload is 95% writes of time-series points that are never updated. Which compaction strategy would you start with, and why?
5. Compare with the B-tree lab: for random inserts with a checkpoint every 10,000 inserts, the B-tree measured about 8× write amplification. Under what conditions would you expect an LSM tree to win on writes, and when would it lose?

## Solution notes

1. Some gets are answered from the memtable, which costs no table read. A few keys were never written by the random workload and are filtered out by Bloom filters. Both pull the average below one.
2. The last level holds most of the data, about 1 TB. Going up, the levels hold about 100 GB, 10 GB, 1 GB and so on, until a level is about the size of L0 (a few memtables, a few hundred MB). That is about 4 or 5 levels below L0. Each byte is rewritten about once per level, and each rewrite can drag in up to about 10× as much data from the level below, which is how leveled write amplification reaches the tens.
3. An L0 table is one flushed memtable, which covers whatever keys arrived, so its range overlaps every other L0 table. L1 and below are produced by merges that split output by key, so ranges are disjoint. A get must check every L0 table whose range matches but only one table per lower level. This is why engines limit the number of L0 tables and slow down writes when compaction falls behind.
4. Size-tiered, or a time-window variant that only merges tables of the same time range. Data is written once and never overwritten, so leveled compaction would rewrite it repeatedly for no space benefit. Reads usually target recent time ranges, which a time-window layout keeps in a few tables.
5. The LSM tree wins when writes are random and the data is much larger than memory: its writes are large sequential appends and merges, while a B-tree must write a random page for scattered inserts. It loses for read-heavy workloads with many point lookups or range scans across levels, and when the data fits in memory so that the B-tree's page writes are already buffered.
