---
title: "Segment trees and Fenwick trees"
slug: "19-segment-trees-and-fenwick-trees"
number: 19
module: "trees"
summary: "Range queries with point updates in logarithmic time, and how to choose between segment trees, Fenwick trees and prefix sums."
objectives:
  - "Build a segment tree and answer range queries with point updates"
  - "Build a Fenwick tree and explain its index jumps"
  - "Choose between prefix sums, a Fenwick tree and a segment tree"
prerequisites: ["08-prefix-sums", "16-binary-trees-and-traversals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Fenwick, A New Data Structure for Cumulative Frequency Tables, Software: Practice and Experience 24(3), 1994"
    url: "https://doi.org/10.1002/spe.4380240306"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python documentation: itertools.accumulate"
    url: "https://docs.python.org/3/library/itertools.html#itertools.accumulate"
---

## Why this matters

A sales dashboard keeps one number per day for the last 1,000,000 days of shop activity across many stores (think of it as one array of a million counters). Two things happen all day: a refund or late order changes one day's number, and an analyst asks "what was the total from day l to day r?".

Two simple designs both fail:

- **Plain array.** An update is O(1). A range sum adds up to 1,000,000 numbers.
- **Prefix sums** (lesson 8). A range sum is O(1): `prefix[r + 1] - prefix[l]`. But changing day 10 changes every prefix after it, so an update rewrites up to 1,000,000 entries.

With 100,000 updates and 100,000 queries mixed together, either design does on the order of 100,000 × 1,000,000 = 10¹¹ basic operations. That is minutes to hours of CPU time.

Segment trees and Fenwick trees make *both* operations O(log n). For a million entries that is about 20 steps each, so the same workload takes about 200,000 × 20 = 4 million steps. This lesson builds both structures, shows the index arithmetic that makes them fast, and explains when each is the right choice.

## Mental model

Precompute the sums of blocks of different sizes, arranged so that any range can be glued together from a few blocks, and any single position belongs to only a few blocks.

```mermaid
flowchart TD
    R["sum of a[0..7]"] --> L["a[0..3]"]
    R --> RR["a[4..7]"]
    L --> L1["a[0..1]"]
    L --> L2["a[2..3]"]
    RR --> R1["a[4..5]"]
    RR --> R2["a[6..7]"]
```

Notice two properties. Any range, such as a[1..6], can be covered by at most about two blocks per level: here a[1], a[2..3], a[4..5] and a[6]. And any single position, such as a[2], sits in exactly one block per level: a[2], a[2..3], a[0..3] and the root. With log₂ n levels, a query reads O(log n) blocks and an update rewrites O(log n) blocks.

A **segment tree** stores exactly this tree of blocks. A **Fenwick tree** (also called a **binary indexed tree**) stores a cleverer, smaller set of blocks for prefix sums, chosen so the block boundaries fall out of the binary digits of the index.

## Segment trees

### Structure and query

Each node of a segment tree covers a contiguous range of the array and stores the answer for that range: a sum here, but any **associative** operation works, such as min, max or greatest common divisor. Leaves cover single elements. An internal node covering [lo..hi] has children covering [lo..mid] and [mid+1..hi].

A query for [ql..qr] starts at the root and does one of three things at each node:

1. **Outside:** the node's range does not overlap the query. Return the neutral value (0 for a sum).
2. **Inside:** the node's range sits entirely inside the query. Return its stored value without going deeper.
3. **Partial overlap:** ask both children and combine.

Here is a query for the sum of a[1..4] on a = 5 3 8 6 1 4:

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

Notice that the query never descends below [3..4], because that box is fully inside the range. At each level at most two nodes are partial (the ones holding the two ends of the range), which is where the O(log n) bound comes from: at most about 4 nodes are visited per level.

```python
class RecSegTree:
    """Recursive segment tree for range sums. Teaching version."""

    def __init__(self, a: list[int]):
        self.n = len(a)
        self.t = [0] * (4 * self.n)      # 4n is always enough room
        self._build(a, 1, 0, self.n - 1)

    def _build(self, a, node, lo, hi):
        if lo == hi:
            self.t[node] = a[lo]
            return
        mid = (lo + hi) // 2
        self._build(a, 2 * node, lo, mid)
        self._build(a, 2 * node + 1, mid + 1, hi)
        self.t[node] = self.t[2 * node] + self.t[2 * node + 1]

    def query(self, ql, qr, node=1, lo=0, hi=None) -> int:
        if hi is None:
            hi = self.n - 1
        if qr < lo or hi < ql:
            return 0                              # outside
        if ql <= lo and hi <= qr:
            return self.t[node]                   # inside
        mid = (lo + hi) // 2                      # partial
        return (self.query(ql, qr, 2 * node, lo, mid) +
                self.query(ql, qr, 2 * node + 1, mid + 1, hi))

    def update(self, i, value, node=1, lo=0, hi=None) -> None:
        if hi is None:
            hi = self.n - 1
        if lo == hi:
            self.t[node] = value
            return
        mid = (lo + hi) // 2
        if i <= mid:
            self.update(i, value, 2 * node, lo, mid)
        else:
            self.update(i, value, 2 * node + 1, mid + 1, hi)
        self.t[node] = self.t[2 * node] + self.t[2 * node + 1]


st = RecSegTree([5, 3, 8, 6, 1, 4])
assert st.query(1, 4) == 18
st.update(2, 1)
assert st.query(1, 4) == 11 and st.query(0, 5) == 20
```

Build is **O(n)**: each of the roughly 2n nodes is computed once. Query and update are **O(log n)** time and use O(log n) recursion stack. Memory is **O(n)**; the 4n array is a safe upper bound for any n.

### The flat array layout

The tree above is stored in an array using the heap numbering from lesson 14: node i has children 2i and 2i + 1, and parent i // 2. There is an even simpler version for sums and other operations where order does not matter: put the n leaves at indices n to 2n − 1 and fill indices n − 1 down to 1 from their children. Index 0 is unused.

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

Notice that an update touches exactly one index per level: 10, 5, 2, 1. Each step is just `i //= 2` and one addition. No recursion, no range bookkeeping.

```python
class SegTree:
    """Iterative segment tree for range sums over a half-open range [l, r)."""

    def __init__(self, a: list[int]):
        self.n = n = len(a)
        self.t = [0] * n + list(a)
        for i in range(n - 1, 0, -1):
            self.t[i] = self.t[2 * i] + self.t[2 * i + 1]

    def update(self, i: int, value: int) -> None:
        i += self.n
        self.t[i] = value
        while i > 1:
            i //= 2
            self.t[i] = self.t[2 * i] + self.t[2 * i + 1]

    def query(self, l: int, r: int) -> int:
        """Sum of a[l:r]."""
        total = 0
        l += self.n
        r += self.n
        while l < r:
            if l & 1:            # l is inside but its parent is not: take it
                total += self.t[l]
                l += 1
            if r & 1:            # r - 1 is inside but its parent is not: take it
                r -= 1
                total += self.t[r]
            l //= 2
            r //= 2
        return total


s = SegTree([5, 3, 8, 6, 1, 4, 7, 2])
assert s.t[1] == 36 and s.query(1, 5) == 18
s.update(2, 1)
assert s.t[1] == 29 and s.query(0, 8) == 29 and s.query(2, 3) == 1
```

The query climbs from both ends of the range at once. Whenever an end is not aligned with a block boundary, it takes that single node and moves inward. Both ends meet after at most log₂ n levels: **O(log n)** time and O(1) extra space. This version works for any n, not only powers of two, as long as the operation is associative and commutative, like sum, min or max.

### Range updates, briefly

If the updates themselves cover ranges ("add 5 to every day from l to r"), a point-update tree would touch r − l + 1 leaves. **Lazy propagation** fixes that: a node fully inside the update range records a pending "add 5" and does not push it to its children until a later query or update needs to go below it. Both range update and range query then stay O(log n). The code is longer and not needed for this lesson; know that it exists and what it buys.

## Fenwick trees

Peter Fenwick published this structure in 1994 for cumulative frequency tables in data compression. It answers prefix sums and point updates in O(log n), like a segment tree, but it uses one array of n + 1 numbers and loops of about three lines.

### Which range each index stores

Fenwick trees use 1-based positions. Let **lowbit(i)** be the value of the lowest set bit of i. In two's complement arithmetic that is `i & -i`: for 6 (binary 110) it is 2, for 8 (1000) it is 8. Index i of the Fenwick array stores the sum of the lowbit(i) positions ending at i, the range (i − lowbit(i), i].

| i | binary | lowbit(i) | covers positions | stored value for a = 5 3 8 6 1 4 7 2 |
|---|---|---|---|---|
| 1 | 0001 | 1 | 1 | 5 |
| 2 | 0010 | 2 | 1 to 2 | 8 |
| 3 | 0011 | 1 | 3 | 8 |
| 4 | 0100 | 4 | 1 to 4 | 22 |
| 5 | 0101 | 1 | 5 | 1 |
| 6 | 0110 | 2 | 5 to 6 | 5 |
| 7 | 0111 | 1 | 7 | 7 |
| 8 | 1000 | 8 | 1 to 8 | 36 |

The jumps `i += i & -i` link the indices into an implicit tree. Each arrow below goes from an index to the next larger block that contains it.

```mermaid
flowchart LR
    I1["1: [1]"] --> I2["2: [1..2]"]
    I2 --> I4["4: [1..4]"]
    I3["3: [3]"] --> I4
    I4 --> I8["8: [1..8]"]
    I5["5: [5]"] --> I6["6: [5..6]"]
    I6 --> I8
    I7["7: [7]"] --> I8
```

Notice that the odd indices hold single positions and index 8 holds everything. No pointers are stored: the arrows are pure arithmetic on the index.

### Prefix sum: strip the lowest bit

To get the sum of positions 1 to i, add the block stored at i, which ends at i and starts just after i − lowbit(i). Then jump to i − lowbit(i) and repeat until i is 0. Each jump clears one set bit, so there are at most log₂ n + 1 jumps.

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

Notice the binary pattern: 7 (111), 6 (110), 4 (100), 0. The three blocks are positions 7, 5 to 6 and 1 to 4, which together cover 1 to 7 with no gaps or overlaps.

### Update: add the lowest bit

To add a delta at position i, update every block that contains i. The block at i contains it. The next larger block containing i is at i + lowbit(i), and so on until you pass n.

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

Notice that 3, 4 and 8 are exactly the indices whose ranges in the table include position 3: [3], [1..4] and [1..8]. The jump `i += i & -i` finds them without storing any tree structure at all.

```python
class Fenwick:
    """Fenwick tree (binary indexed tree) over positions 1..n."""

    def __init__(self, n: int):
        self.n = n
        self.bit = [0] * (n + 1)          # index 0 unused

    def add(self, i: int, delta: int) -> None:
        while i <= self.n:
            self.bit[i] += delta
            i += i & -i                   # next block that contains i

    def prefix(self, i: int) -> int:
        """Sum of positions 1..i."""
        total = 0
        while i > 0:
            total += self.bit[i]
            i -= i & -i                   # drop the block just used
        return total

    def range_sum(self, l: int, r: int) -> int:
        """Sum of positions l..r, both inclusive."""
        return self.prefix(r) - self.prefix(l - 1)


f = Fenwick(8)
for pos, v in enumerate([5, 3, 8, 6, 1, 4, 7, 2], start=1):
    f.add(pos, v)
assert f.bit[1:] == [5, 8, 8, 22, 1, 5, 7, 36]
assert f.prefix(7) == 34 and f.range_sum(2, 5) == 18
f.add(3, 4)
assert f.bit[1:] == [5, 8, 12, 26, 1, 5, 7, 40]
```

`add` and `prefix` are each **O(log n)** time and O(1) extra space. Building by n calls to `add` is O(n log n); a linear O(n) build exists (add each `bit[i]` into `bit[i + lowbit(i)]` once), but the simple version is usually fast enough. Memory is n + 1 integers, about a quarter of the recursive segment tree's 4n.

A Fenwick tree needs an **invertible** operation to turn prefix answers into range answers, because `range_sum` subtracts. Sums and XOR work. Range minimum does not, since you cannot "subtract" a minimum. For range min or max with updates, use a segment tree.

## Choosing the structure

```mermaid
flowchart TD
    Q{"Does the array change?"} -->|"no"| P["Prefix sums: O(1) query"]
    Q -->|"yes"| O{"Operation?"}
    O -->|"sum or XOR"| F["Fenwick tree"]
    O -->|"min, max, gcd"| S["Segment tree"]
    S --> R{"Range updates?"}
    R -->|"yes"| L["Segment tree with lazy propagation"]
```

Notice that the first question is whether the array changes at all. If it is fixed, prefix sums beat both trees: O(n) to build, then O(1) per query.

| Structure | Build | Point update | Range query | Memory | Operations |
|---|---|---|---|---|---|
| Prefix sums | O(n) | O(n) | O(1) | n + 1 | Invertible (sum, XOR) |
| Fenwick tree | O(n log n) simple, O(n) linear | O(log n) | O(log n) | n + 1 | Invertible (sum, XOR) |
| Iterative segment tree | O(n) | O(log n) | O(log n) | 2n | Associative and commutative |
| Recursive segment tree | O(n) | O(log n) | O(log n) | up to 4n | Any associative, plus lazy range updates |

## Worked example

**Problem.** Count the **inversions** in an array: pairs of positions i < j with a[i] > a[j]. The inversion count measures how far an array is from sorted. Use a = [3, 5, 1, 4, 2].

**Step 1: brute force.** Check every pair: n(n − 1)/2 = 10 pairs here, O(n²) in general. For n = 100,000 that is about 5 × 10⁹ comparisons, too slow.

**Step 2: the idea.** Walk the array from right to left. For each value x, every value already seen sits to its right. The ones smaller than x form inversions with x. So we need "how many seen values are less than x?" and then "mark x as seen". That is a prefix count plus a point update: a Fenwick tree indexed by value.

**Step 3: compress values.** Fenwick positions must be 1..m. If values are large or negative, replace each by its rank among the sorted distinct values. Here the values are already 1 to 5.

**Step 4: run it.**

| Step | x | prefix(x − 1): seen values below x | Inversions so far | Seen set after add(x, 1) |
|---|---|---|---|---|
| 1 | 2 | 0 | 0 | {2} |
| 2 | 4 | 1 (the 2) | 1 | {2, 4} |
| 3 | 1 | 0 | 1 | {1, 2, 4} |
| 4 | 5 | 3 (1, 2, 4) | 4 | {1, 2, 4, 5} |
| 5 | 3 | 2 (1, 2) | 6 | {1, 2, 3, 4, 5} |

The answer is 6: the pairs (3, 1), (3, 2), (5, 1), (5, 4), (5, 2) and (4, 2).

**Step 5: code.**

```python
def count_inversions(a: list[int]) -> int:
    ranks = {v: r for r, v in enumerate(sorted(set(a)), start=1)}
    f = Fenwick(len(ranks))
    inversions = 0
    for x in reversed(a):
        r = ranks[x]
        inversions += f.prefix(r - 1)     # seen values strictly smaller
        f.add(r, 1)
    return inversions


assert count_inversions([3, 5, 1, 4, 2]) == 6
assert count_inversions([1, 2, 3]) == 0
assert count_inversions([3, 2, 1]) == 3
assert count_inversions([2, 2, 1]) == 2          # equal values are not inversions
assert count_inversions([-5, 10**9, 0]) == 1     # ranks handle any values
```

**Step 6: cost.** Sorting for ranks is O(n log n). Each of the n elements does one `prefix` and one `add`, both O(log n). Total **O(n log n) time and O(n) space**. For n = 100,000 that is about 100,000 × 2 × 17 = 3.4 million Fenwick steps instead of 5 billion comparisons. Merge sort can also count inversions in O(n log n); the Fenwick version generalises more easily to questions like "for each element, how many smaller elements lie to its right?".

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Prefix sums | O(1) queries, trivial code | O(n) per update | The array never changes after building |
| Fenwick tree | Smallest memory, shortest code, fast in practice | Needs an invertible operation; 1-based indexing | Prefix or range sums and counts with point updates |
| Iterative segment tree | 2n memory, no recursion, any associative and commutative operation | Harder to extend to range updates | Range min, max or sum with point updates |
| Recursive segment tree with lazy propagation | Range updates and range queries, any associative operation | 4n memory, longest code, slower constants | "Add to a range" and "query a range" both needed |

Failure modes:

- **Off-by-one at index 0.** Calling `add(0, v)` loops forever, because 0 & −0 is 0 and `i += i & -i` never moves. Shift inputs to 1-based before calling `add`.
- **Using a Fenwick tree for range minimum.** `prefix(r) − prefix(l − 1)` has no meaning for min. The answer is silently wrong, not an error.
- **Undersized recursive tree.** Allocating 2n slots for the recursive layout overflows for some n that are not powers of two. Use 4n, or use the iterative layout, which needs exactly 2n.

## Common mistakes

- **Rebuilding prefix sums after every update:** each rebuild is O(n), so 100,000 updates on 1M entries cost 10¹¹ steps. Switch to a Fenwick tree as soon as updates and queries mix.
- **Confusing "set" with "add" in a Fenwick tree:** `add(i, v)` adds v; to set position i to v you must add `v - current`, so keep the raw array alongside.
- **Mixing inclusive and half-open ranges:** the iterative segment tree here uses [l, r), the Fenwick `range_sum` uses inclusive l..r. Write the convention in the docstring and test both ends.
- **Forgetting to compress large values:** a Fenwick tree indexed by raw values up to 10⁹ needs 10⁹ slots. Map values to ranks first.
- **Assuming the recursive query visits only log n nodes:** it visits up to about 4 per level, so 4 log n. Still O(log n), but expect a larger constant than the Fenwick tree.

## In an interview

These structures come up as "range sum query with updates", "count of smaller numbers after self", "count inversions", "range minimum with updates", and in design questions about leaderboards and rolling counters.

A strong answer first asks whether the array changes (if not, prefix sums), then picks Fenwick for sums and counts or a segment tree for min and max, gives O(log n) for both operations with the reason (one block per level), and handles index conventions carefully.

Likely follow-ups:

- **"Why does `i & -i` give the lowest set bit?"** In two's complement, −i flips all bits of i and adds 1, which turns the lowest set bit and the zeros below it back into the original pattern while every higher bit is flipped. AND keeps only that lowest bit.
- **"How do you support range updates with point queries in a Fenwick tree?"** Store differences: add v at l and −v at r + 1. Then `prefix(i)` gives the current value at position i.
- **"Can a segment tree answer 'first index where the prefix sum reaches k'?"** Yes: descend from the root, going left if the left child's sum is at least the remaining k, otherwise subtract it and go right. O(log n).

## Practice

1. Design a structure that supports `update(i, v)` and `range_min(l, r)` on 1,000,000 numbers, with 200,000 operations. Which structure, what costs, and why not a Fenwick tree?

> [!TIP]
> **Answer:** A segment tree storing the minimum of each block, with the neutral value `float("inf")` for empty ranges. Both operations are O(log n), about 20 steps, so 200,000 operations take about 4 million steps. A Fenwick tree answers prefixes and needs subtraction to isolate a range, and minimum has no inverse.

2. In a Fenwick tree with n = 16, which indices does `add(5, 1)` touch, and which does `prefix(13)` read?

> [!TIP]
> **Answer:** `add(5, 1)`: 5 (0101), then 5 + 1 = 6 (0110), 6 + 2 = 8 (1000), 8 + 8 = 16, then 32 is past n. So 5, 6, 8, 16. `prefix(13)`: 13 (1101), 13 − 1 = 12 (1100), 12 − 4 = 8 (1000), 8 − 8 = 0. So 13, 12, 8.

3. For each element of an array, return how many elements to its right are smaller. For [5, 2, 6, 1] the answer is [2, 1, 1, 0]. Outline the solution and its cost.

> [!TIP]
> **Answer:** It is the inversion count, kept per element. Compress values to ranks, scan right to left, and for each x record `prefix(rank(x) - 1)` before calling `add(rank(x), 1)`. Reverse the recorded list at the end, or write into a result array by index. O(n log n) time, O(n) space.

## Recap

- Prefix sums give O(1) queries but O(n) updates; a plain array is the opposite. Trees make both O(log n).
- A segment tree stores the answer for a tree of ranges; a query uses whole blocks and splits only at the two ends.
- The iterative segment tree keeps leaves at n..2n − 1; an update climbs with `i //= 2`.
- A Fenwick tree stores the range (i − lowbit(i), i] at index i; `i & -i` is the lowest set bit.
- Prefix queries jump with `i -= i & -i`; updates jump with `i += i & -i`.
- Fenwick trees need an invertible operation such as sum; use a segment tree for min and max.
- Lazy propagation adds O(log n) range updates to a segment tree.

## Further reading

- [Fenwick, A New Data Structure for Cumulative Frequency Tables (1994)](https://doi.org/10.1002/spe.4380240306): the original description of the binary indexed tree and its lowest-bit index jumps.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the chapter on augmenting data structures explains how storing subtree summaries supports fast range queries.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on binary trees and subtree augmentation, the idea behind segment trees.
- [Python docs: itertools.accumulate](https://docs.python.org/3/library/itertools.html#itertools.accumulate): the one-line way to build prefix sums for static arrays.
