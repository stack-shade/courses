---
title: "A B-tree from scratch"
slug: "09-b-tree-from-scratch"
number: 9
afterLesson: "22-b-trees-in-depth"
summary: "Implement B-tree search, insert and node splits, and measure height and node reads as data grows."
estimatedMinutes: 30
status: "review"
---

## Goal

Almost every relational index is a B-tree, or more exactly a **B+tree**: keys and values live in the leaves, internal nodes only hold separator keys that route a search, and the leaves are linked so a range scan can walk sideways. In this lab you work with a B+tree written in under 400 lines of Python (`btree.py`), with tests. Each node stands for one disk page, and the tree counts every node it reads and writes. You will:

- watch inserts fill leaves, split them and grow the tree from the root;
- measure height and node reads per lookup as the tree grows from 200 to 200,000 keys;
- count node reads for range scans;
- measure fill factor, space amplification and write amplification, and see how insert order changes them.

It follows [B-trees in depth](../../lessons/22-b-trees-in-depth/index.md).

```mermaid
flowchart TD
    R["root: 45"] --> A["24, 38"]
    R --> B["91"]
    A --> L1["13, 23"]
    A --> L2["24, 27"]
    A --> L3["38, 41"]
    B --> L4["45, 79"]
    B --> L5["91, 96"]
    L1 -.-> L2
    L2 -.-> L3
    L3 -.-> L4
    L4 -.-> L5
```

This is the tree that step 1 builds. A lookup reads one node per level. The dotted arrows are the leaf links a range scan follows.

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/09-b-tree-from-scratch
python3 -m unittest -v test_btree.py
python3 btree.py --help
```

The tests check the tree against a Python `dict` for 30 combinations of node capacity, insert order and split policy. After every run they verify the B+tree invariants: keys sorted in every node, no node over capacity, all leaves at the same depth, every child's keys between its parent's separators, and a leaf chain that lists every key once in order. They should end with:

```text
Ran 8 tests in 0.683s

OK
```

Terms used in the output:

| Term | Meaning here |
| --- | --- |
| capacity | most keys a node can hold. A real 8 KB page with 16-byte keys holds a few hundred |
| height | number of levels, so node reads per lookup |
| leaf fill | keys stored / (leaves × capacity) |
| space amplification | bytes of pages / bytes of entries |
| write amplification | bytes of pages written / bytes of entries inserted |

## Steps

1. **Watch splits happen.** Insert 12 random keys into a tree whose nodes hold at most 3 keys.

   ```bash
   python3 btree.py walk
   ```

   Expected output (real run):

   ```text
   insert  91: fits in its leaf
   insert  24: fits in its leaf
   insert  13: fits in its leaf
   insert  45: leaf split: [13, 24] | [45, 91]  (separator 45 goes up); root split: new root [45], height is now 2
     level 0: [45]
     level 1: [13, 24]  [45, 91]
   insert  41: fits in its leaf
   insert  38: leaf split: [13, 24] | [38, 41]  (separator 38 goes up)
     level 0: [38, 45]
     level 1: [13, 24]  [38, 41]  [45, 91]
   insert  27: fits in its leaf
   insert  23: leaf split: [13, 23] | [24, 27]  (separator 24 goes up)
     level 0: [24, 38, 45]
     level 1: [13, 23]  [24, 27]  [38, 41]  [45, 91]
   insert  96: fits in its leaf
   insert  79: leaf split: [45, 79] | [91, 96]  (separator 91 goes up); internal split: [24, 38] | [91]  (separator 45 goes up); root split: new root [45], height is now 3
     level 0: [45]
     level 1: [24, 38]  [91]
     level 2: [13, 23]  [24, 27]  [38, 41]  [45, 79]  [91, 96]
   insert  21: fits in its leaf
   insert  85: fits in its leaf

   12 keys, height 3, 8 nodes, 5 splits, leaf fill 80%
   ```

   Two kinds of split. A **leaf split** copies the first key of the new right leaf up into the parent: 45 stays in a leaf and also appears as a separator. An **internal split** moves its middle key up: 45 leaves the internal node and becomes the new root. The tree only grows taller when the root splits, which is why every leaf is always at the same depth.

2. **Measure height as the tree grows.**

   ```bash
   python3 btree.py grow
   ```

   Expected output (real run, about 6 seconds):

   ```text
   capacity     keys  height   nodes  reads/lookup  if 100% full
   --------  -------  ------  ------  ------------  ------------
          8      200       3      44          3.00             3
          8    2,000       4     411          4.00             4
          8   20,000       6   4,102          6.00             5
          8  200,000       7  41,436          7.00             6
         64      200       2       5          2.00             2
         64    2,000       2      46          2.00             2
         64   20,000       3     450          3.00             3
         64  200,000       4   4,584          4.00             3
        256      200       1       1          1.00             1
        256    2,000       2      14          2.00             2
        256   20,000       2     120          2.00             2
        256  200,000       3   1,103          3.00             3
   ```

   Every lookup reads exactly `height` nodes. Height grows with the logarithm of the key count, with the node capacity as the base: 1,000× more keys add 1 to 4 levels. With capacity 256, 200,000 keys need 3 reads. A real index with a few hundred keys per page reaches about 4 levels for hundreds of millions of rows, and the top two or three levels are almost always in the buffer cache. The last column is the height if every node were full. Real trees are a little taller because random inserts leave nodes about 70% full.

3. **Count reads for range scans.**

   ```bash
   python3 btree.py scan
   ```

   ```text
   200,000 random keys, capacity 64, height 4, leaf fill 69%

   range width    rows  node reads  estimate (internal + leaves)
   -----------  ------  ----------  ----------------------------
             1       1           4                             4
            10      10           4                             4
           100     100           6                             6
         1,000   1,000          26                            26
        10,000  10,000         228                           228
   ```

   A range scan descends once (3 internal reads) and then reads leaves through the sibling links. Leaves hold about 64 × 0.69 ≈ 44 keys, so 10,000 rows need about 228 leaf reads. Cost is "height + rows per leaf", not "rows × height". This is why a B-tree index is good for `BETWEEN` and `ORDER BY ... LIMIT`.

4. **Measure the amplification factors.** Insert 100,000 entries of 64 bytes into 4 KB pages (64 entries per page) in three orders and with two split policies.

   ```bash
   python3 btree.py amplification
   ```

   ```text
   100,000 inserts, capacity 64 entries of 64 bytes (4,096-byte pages), checkpoint every 10,000 inserts

   insert order      split  leaf fill  pages  space amp  write amp (no cache)  write amp (checkpoint)  secs
   ------------  ---------  ---------  -----  ---------  --------------------  ----------------------  ----
         random     middle        70%  2,303       1.47                  66.9                    8.06   0.9
         random  rightmost        70%  2,301       1.47                  66.9                    8.05   0.9
     sequential     middle        50%  3,221       2.06                  68.1                    2.08   0.2
     sequential  rightmost        91%  1,778       1.14                  66.3                    1.16   0.2
        reverse     middle        52%  3,124       2.00                  68.0                    2.02   0.3
        reverse  rightmost        52%  3,124       2.00                  68.0                    2.02   0.3
   ```

   - **Space amplification** is 1 / fill. Random inserts settle near 70% full (theory says about ln 2 ≈ 69%), so the index takes 1.47× the space of its entries.
   - **Write amplification without a cache** is about 67: every 64-byte insert rewrites a whole 4,096-byte page (4,096 / 64 = 64), plus the pages touched by splits.
   - **With a checkpoint every 10,000 inserts**, each dirty page is written once per checkpoint, however many inserts changed it. Sequential inserts all hit the same few pages, so write amplification falls to about 2. Random inserts dirty pages all over the tree, so it stays near 8.

   The `secs` column is Python time, not I/O.

## Break it

1. **Tiny nodes.** Run the growth test with nodes that hold 3 keys.

   ```bash
   python3 btree.py grow --capacities 3 --n 20000
   ```

   ```text
   capacity    keys  height   nodes  reads/lookup  if 100% full
   --------  ------  ------  ------  ------------  ------------
          3      20       3      13          3.00             3
          3     200       5     128          5.00             5
          3   2,000       7   1,295          7.00             6
          3  20,000       9  12,902          9.00             8
   ```

   9 reads for 20,000 keys, against 2 with capacity 256. A binary search tree is the extreme case, with about 15 levels for 20,000 keys. The point of a B-tree is to make each node one page and put as many keys in it as fit, because a page read costs about the same whether it holds 3 keys or 300. Wide keys (long strings, many columns) lower the capacity and add levels.

2. **Sequential inserts with a plain middle split.** Look again at the `sequential middle` row in step 4: 50% fill and 2.06× space. Each leaf splits in half, and nothing is ever inserted into the left half again, so every leaf stays half empty forever. Watch it on a small tree:

   ```bash
   python3 btree.py walk --order sequential --n 8
   ```

   ```text
   insert   3: leaf split: [0, 1] | [2, 3]  (separator 2 goes up); root split: new root [2], height is now 2
   ...
   insert   5: leaf split: [2, 3] | [4, 5]  (separator 4 goes up)
   ...
   insert   7: leaf split: [4, 5] | [6, 7]  (separator 6 goes up)
   ```

   The `rightmost` policy fixes this for increasing keys: when the last leaf overflows because of an append, it keeps 90% and starts a new leaf (91% fill). Engines special-case this pattern because auto-increment ids and timestamps are so common. The `reverse` rows show the limit of the fix: descending keys always land in the leftmost leaf, the special case does not apply, and fill drops to 52% again.

3. **No page cache.** Write every changed page at once by checkpointing after every insert.

   ```bash
   python3 btree.py amplification --checkpoint 1
   python3 btree.py amplification --checkpoint 1000
   ```

   ```text
         random     middle        70%  2,303       1.47                  66.9                   66.94   0.3
   ```

   ```text
         random     middle        70%  2,303       1.47                  66.9                   38.93   0.4
   ```

   With a checkpoint after every insert, write amplification equals the no-cache column: about 67× for random keys. Every 1,000 inserts gives 39×. Every 10,000 gives 8×. Buffering dirty pages in memory, protected by the WAL from the previous module, is what makes B-tree writes affordable. Random keys such as UUIDv4 spread writes over many pages and get less benefit from that buffering than increasing keys.

## Questions

1. In step 1, why does 45 appear twice in the final tree (in the root and in a leaf), while 24 appears in an internal node and a leaf, but 13 only in a leaf?
2. A table has 500 million rows. Its index pages hold 300 entries. Estimate the height and the reads per lookup if the top two levels are cached.
3. Why are range scans cheap in a B+tree but awkward in a classic B-tree that stores values in internal nodes too?
4. In step 4, sequential inserts had lower write amplification with checkpoints than random inserts (2 versus 8). Explain in terms of dirty pages.
5. This tree never deletes. What would a delete need to do to keep nodes at least half full? Why do many engines skip that and leave pages under-full?

## Solution notes

1. Leaf splits copy the first key of the new right leaf into the parent, so every separator is also a key in some leaf. 45 was copied up by the first split. Later the internal node split and moved 45 up again into the new root. 13 was never the first key of a right-hand leaf, so it was never copied.
2. With about 70% fill, the effective fan-out is about 210. 210³ ≈ 9.3 million and 210⁴ ≈ 1.9 billion, so 4 levels. With the root and the second level cached, a lookup costs about 2 page reads from disk: the third level and the leaf.
3. In a B+tree, all keys are in the leaves, in order, linked to their neighbours. A range scan finds the first leaf and walks right. In a classic B-tree, keys in order alternate between leaves and internal nodes, so a scan has to move up and down the tree.
4. With sequential keys, all inserts between two checkpoints land in the last few leaves and the right edge of the tree. Each of those pages is written once per checkpoint, full of new entries. With random keys, 10,000 inserts dirty about as many different pages as there are leaves, and each one is written for only a few new entries.
5. When a node drops below half full, borrow a key from a sibling or merge with it, and remove a separator from the parent, which may cascade up to the root. Many engines skip merging, because deletes are often followed by inserts into the same key range, and merging then splitting again wastes work. They rely on a periodic rebuild or vacuum to reclaim empty pages instead.
