---
title: "Segment trees and Fenwick trees"
subtitle: "Module 4: Trees"
---

<!-- layout: title -->
# Segment trees and Fenwick trees
Range queries and point updates, both in logarithmic time.

???
Prefix sums answer range sums instantly, until the array changes. This lesson builds two structures that keep both updates and queries fast: segment trees and Fenwick trees.

---

<!-- layout: numbers -->
# Updates and queries, mixed
- **1,000,000** daily counters
- **10¹¹** steps for 100,000 updates and 100,000 queries, either simple way
- **About 20** steps per operation with a tree
- **About 4 million** steps for the same workload

???
A plain array makes queries slow. Prefix sums make updates slow. When both arrive all day, each simple design costs around a hundred billion steps. A logarithmic structure brings that down to a few million.

---

<!-- layout: diagram -->
# Precompute blocks at every size
```mermaid
flowchart TD
    R["a[0..7]"] --> L["a[0..3]"]
    R --> RR["a[4..7]"]
    L --> L1["a[0..1]"]
    L --> L2["a[2..3]"]
    RR --> R1["a[4..5]"]
    RR --> R2["a[6..7]"]
```
Any range is a few blocks. Any position is in one block per level.

???
Store the sum of each block, halving at each level. A range like one to six is glued from four blocks. A single position sits in one block per level, so an update rewrites log n blocks. That is the whole idea.

---

<!-- layout: section -->
# Segment trees
A tree of ranges, each storing its answer.

???
A segment tree stores exactly that tree of blocks. It works for sums, minimums, maximums, or any associative operation.

---

<!-- layout: bullets -->
# Three cases at each node
- **Outside** the query: return 0
- **Inside** the query: return the stored sum
- **Partial**: ask both children, add the answers
- At most about 4 nodes per level, so O(log n)

???
The query descends from the root. Whole blocks inside the range answer immediately. Only the nodes holding the two ends of the range split further, which is why the work per level stays small.

---

<!-- layout: anim -->
# Query a[1..4]

```anim
{
  "type": "graph",
  "title": "Segment tree range sum a[1..4]",
  "nodes": [
    {"id": "s0_5", "label": "[0..5] = 27", "col": 3, "row": 0},
    {"id": "s0_2", "label": "[0..2] = 16", "col": 1, "row": 1},
    {"id": "s3_5", "label": "[3..5] = 11", "col": 4, "row": 1},
    {"id": "s0_1", "label": "[0..1] = 8", "col": 1, "row": 2},
    {"id": "s2_2", "label": "[2] = 8", "col": 2, "row": 2},
    {"id": "s3_4", "label": "[3..4] = 7", "col": 4, "row": 2},
    {"id": "s5_5", "label": "[5] = 4", "col": 5, "row": 2},
    {"id": "s0_0", "label": "[0] = 5", "col": 0, "row": 3},
    {"id": "s1_1", "label": "[1] = 3", "col": 1, "row": 3},
    {"id": "s3_3", "label": "[3] = 6", "col": 3, "row": 3},
    {"id": "s4_4", "label": "[4] = 1", "col": 4, "row": 3}
  ],
  "edges": [
    {"from": "s0_5", "to": "s0_2"},
    {"from": "s0_2", "to": "s0_1"},
    {"from": "s0_1", "to": "s0_0"},
    {"from": "s0_1", "to": "s1_1"},
    {"from": "s0_2", "to": "s2_2"},
    {"from": "s0_5", "to": "s3_5"},
    {"from": "s3_5", "to": "s3_4"},
    {"from": "s3_4", "to": "s3_3"},
    {"from": "s3_4", "to": "s4_4"},
    {"from": "s3_5", "to": "s5_5"}
  ],
  "frames": [
    {"active": [], "caption": "a = 5 3 8 6 1 4. Query sum of a[1..4]. Each box stores its range sum."},
    {"active": ["s0_5"], "edges": [], "status": {"s0_5": "split"}, "caption": "[0..5] overlaps partly: ask both children."},
    {"active": ["s0_2"], "edges": [["s0_5", "s0_2"]], "status": {"s0_5": "split", "s0_2": "split"}, "caption": "[0..2] overlaps partly: ask both children."},
    {"active": ["s0_1"], "edges": [["s0_2", "s0_1"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split"}, "caption": "[0..1] overlaps partly: ask both children."},
    {"active": ["s0_0"], "edges": [["s0_1", "s0_0"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside"}, "caption": "[0] lies outside [1..4]: return 0."},
    {"active": ["s1_1"], "edges": [["s0_1", "s1_1"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside", "s1_1": "use 3"}, "caption": "[1] fits inside [1..4]: use its stored sum 3."},
    {"active": ["s2_2"], "edges": [["s0_2", "s2_2"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside", "s1_1": "use 3", "s2_2": "use 8"}, "caption": "[2] fits inside [1..4]: use its stored sum 8."},
    {"active": ["s3_5"], "edges": [["s0_5", "s3_5"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside", "s1_1": "use 3", "s2_2": "use 8", "s3_5": "split"}, "caption": "[3..5] overlaps partly: ask both children."},
    {"active": ["s3_4"], "edges": [["s3_5", "s3_4"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside", "s1_1": "use 3", "s2_2": "use 8", "s3_5": "split", "s3_4": "use 7"}, "caption": "[3..4] fits inside [1..4]: use its stored sum 7."},
    {"active": ["s5_5"], "edges": [["s3_5", "s5_5"]], "status": {"s0_5": "split", "s0_2": "split", "s0_1": "split", "s0_0": "outside", "s1_1": "use 3", "s2_2": "use 8", "s3_5": "split", "s3_4": "use 7", "s5_5": "outside"}, "caption": "[5] lies outside [1..4]: return 0. Total 3 + 8 + 6 + 1 = 18."},
    {"active": ["s1_1", "s2_2", "s3_4"], "status": {"s1_1": "use 3", "s2_2": "use 8", "s3_4": "use 7"}, "caption": "Answer 18 from 3 stored sums. On big arrays a query touches O(log n) boxes."}
  ]
}
```

Three stored sums answer the query.

???
The root overlaps partly, so it asks both children. On the left, index zero is outside and indices one and two are inside. On the right, the box for three to four is inside and five is outside. Three plus eight plus seven gives eighteen.

---

<!-- layout: anim -->
# The same tree as a flat array

```anim
{
  "type": "array",
  "title": "Segment tree as an array: update a[2] = 1",
  "caption": "Index 0 is unused. Children of i are 2i and 2i+1; the parent of i is i // 2.",
  "frames": [
    {"values": ["-", 36, 22, 14, 8, 14, 5, 9, 5, 3, 8, 6, 1, 4, 7, 2], "muted": [0], "highlight": [8, 9, 10, 11, 12, 13, 14, 15], "caption": "Leaves a[0..7] sit at indices 8-15. Index i stores t[2i] + t[2i+1]."},
    {"values": ["-", 36, 22, 14, 8, 14, 5, 9, 5, 3, 8, 6, 1, 4, 7, 2], "muted": [0], "highlight": [1], "done": [2, 3], "caption": "Index 1 is the root: 36 = 22 + 14, the sum of everything."},
    {"values": ["-", 36, 22, 14, 8, 14, 5, 9, 5, 3, 1, 6, 1, 4, 7, 2], "muted": [0], "highlight": [10], "pointers": {"i": 10}, "caption": "Set a[2] = 1: write leaf index 10."},
    {"values": ["-", 36, 22, 14, 8, 7, 5, 9, 5, 3, 1, 6, 1, 4, 7, 2], "muted": [0], "highlight": [5], "done": [10, 11], "pointers": {"i": 5}, "caption": "i = i // 2 = 5. Recompute t[5] = 1 + 6 = 7."},
    {"values": ["-", 36, 15, 14, 8, 7, 5, 9, 5, 3, 1, 6, 1, 4, 7, 2], "muted": [0], "highlight": [2], "done": [4, 5], "pointers": {"i": 2}, "caption": "i = i // 2 = 2. Recompute t[2] = 8 + 7 = 15."},
    {"values": ["-", 29, 15, 14, 8, 7, 5, 9, 5, 3, 1, 6, 1, 4, 7, 2], "muted": [0], "highlight": [1], "done": [2, 3], "pointers": {"i": 1}, "caption": "Root is now 29. Four writes for n = 8, one per level: O(log n)."}
  ]
}
```

Leaves at n..2n − 1. Parent of i is i // 2.

???
The iterative layout puts leaves at indices eight to fifteen. Setting a of two to one writes index ten, then climbs with integer division by two: five, two, one. Each step recomputes one sum. Four writes for eight elements.

---

<!-- layout: code -->
# Iterative segment tree update
```python
def update(t, n, i, value):
    i += n
    t[i] = value
    while i > 1:
        i //= 2
        t[i] = t[2 * i] + t[2 * i + 1]
```

???
That is the whole update. No recursion and no range bookkeeping, just a climb to the root. The query climbs from both ends of the range at once and takes a node whenever an end is not aligned with a block.

---

<!-- layout: section -->
# Fenwick trees
Prefix sums from the binary digits of the index.

???
Peter Fenwick described this structure in 1994 for frequency tables in data compression. It uses one array of n plus one numbers and loops of about three lines.

---

<!-- layout: bullets -->
# What index i stores
- Positions are 1-based
- `i & -i` is the lowest set bit of i
- Index i stores positions **(i − lowbit(i), i]**
- 6 (110) stores 5..6; 8 (1000) stores 1..8

???
The lowest set bit decides the block size. Odd indices store one position. Index four stores four positions, index eight stores eight. Those blocks are arranged so any prefix splits into one block per set bit.

---

<!-- layout: anim -->
# Prefix sum: i -= i & -i

```anim
{
  "type": "array",
  "title": "Fenwick prefix sum of positions 1-7",
  "caption": "Each jump clears the lowest set bit of i: 7 (111), 6 (110), 4 (100).",
  "frames": [
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "caption": "Prefix sum of positions 1 to 7. Start with i = 7, total 0."},
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "highlight": [7], "done": [], "pointers": {"i": 7}, "caption": "Add bit[7] = 7, total 7. Next: i -= i & -i, 7 - 1 = 6."},
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "highlight": [6], "done": [7], "pointers": {"i": 6}, "caption": "Add bit[6] = 5, total 12. Next: i -= i & -i, 6 - 2 = 4."},
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "highlight": [4], "done": [7, 6], "pointers": {"i": 4}, "caption": "Add bit[4] = 22, total 34. Next: i -= i & -i, 4 - 4 = 0."},
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "done": [7, 6, 4], "caption": "i reached 0. Sum of positions 1-7 is 34 from three cells: 7, 6, 4."}
  ]
}
```

Each jump clears one set bit.

???
For the prefix up to seven, add the block at seven, then jump to six and add it, then to four. Four minus four is zero, so we stop. Three blocks, positions seven, five to six and one to four, cover one to seven exactly.

---

<!-- layout: anim -->
# Update: i += i & -i

```anim
{
  "type": "array",
  "title": "Fenwick update: add 4 at position 3",
  "caption": "Positions are 1-based. Each jump adds the lowest set bit of i.",
  "frames": [
    {"values": ["-", 5, 8, 8, 22, 1, 5, 7, 36], "muted": [0], "caption": "Fenwick array for a = 5 3 8 6 1 4 7 2. Index 0 is unused."},
    {"values": ["-", 5, 8, 12, 22, 1, 5, 7, 36], "muted": [0], "highlight": [3], "done": [], "pointers": {"i": 3}, "caption": "Add 4 at index 3. Next: i += i & -i, 3 + 1 = 4."},
    {"values": ["-", 5, 8, 12, 26, 1, 5, 7, 36], "muted": [0], "highlight": [4], "done": [3], "pointers": {"i": 4}, "caption": "Add 4 at index 4. Next: i += i & -i, 4 + 4 = 8."},
    {"values": ["-", 5, 8, 12, 26, 1, 5, 7, 40], "muted": [0], "highlight": [8], "done": [3, 4], "pointers": {"i": 8}, "caption": "Add 4 at index 8. Next i would be 16, past n = 8: stop."},
    {"values": ["-", 5, 8, 12, 26, 1, 5, 7, 40], "muted": [0], "done": [3, 4, 8], "caption": "Every stored range that covers position 3 grew by 4. Three writes, O(log n)."}
  ]
}
```

Visit every block that contains the position.

???
Adding four at position three touches index three, then three plus one is four, then four plus four is eight, then sixteen is past the end. Those are exactly the blocks that contain position three.

---

<!-- layout: code -->
# A Fenwick tree in full
```python
class Fenwick:
    def __init__(self, n):
        self.n, self.bit = n, [0] * (n + 1)
    def add(self, i, delta):
        while i <= self.n:
            self.bit[i] += delta
            i += i & -i
    def prefix(self, i):
        total = 0
        while i > 0:
            total += self.bit[i]
            i -= i & -i
        return total
```

???
Both loops run at most about log two of n times. A range sum from l to r is prefix of r minus prefix of l minus one. That subtraction is why Fenwick trees need an invertible operation like sum.

---

<!-- layout: compare -->
# Fenwick or segment tree?
## Fenwick tree
- n + 1 integers, shortest code
- Sum, count, XOR: invertible
- Cannot do range minimum
## Segment tree
- 2n to 4n slots
- Min, max, gcd, any associative op
- Lazy propagation for range updates

???
For sums and counts with point updates, the Fenwick tree is smaller and simpler. For minimum or maximum, or when you need to add to whole ranges, use a segment tree.

---

<!-- layout: numbers -->
# Counting inversions with a Fenwick tree
- **Right to left**: count seen values smaller than x, then add x
- **6 inversions** in 3 5 1 4 2
- **O(n log n)** instead of O(n²)
- **3.4 million** steps instead of 5 billion for n = 100,000

???
Scan the array from the right. Everything already seen lies to the right, so the seen values smaller than x are inversions with x. That is a prefix count and a point update per element. Compress large values to ranks first.

---

<!-- layout: quiz -->
# Range minimum with point updates on 1M numbers. Which structure?
- Prefix minimums, rebuilt on each update
- A Fenwick tree with prefix(r) − prefix(l − 1)
- A segment tree storing each block's minimum (correct)
- A sorted copy of the array

???
Minimum has no inverse, so the Fenwick subtraction trick gives wrong answers. Rebuilding prefix minimums costs O of n per update. A segment tree handles any associative operation, including minimum, in O of log n.

---

<!-- layout: recap -->
# Recap
- Static array: prefix sums, O(1) queries
- Changing array: O(log n) trees for both operations
- Segment tree: blocks per level, splits only at the ends
- Fenwick: `i & -i` jumps, needs an invertible operation
- Lazy propagation adds fast range updates

???
Ask first whether the array changes. If it does, pick a Fenwick tree for sums and counts, and a segment tree for minimum, maximum or range updates. Next lesson, union-find answers connectivity questions with an even cheaper tree.
