---
title: "Heaps and priority queues"
subtitle: "Module 3: Linear structures"
---

<!-- layout: title -->
# Heaps and priority queues
Always know the smallest item, and update it in O(log n).

???
This lesson covers the binary heap, the usual way to build a priority queue. We will store a tree in an array, implement push and pop, build a heap in linear time, and use heaps for top-k and merging sorted streams.

---

<!-- layout: numbers -->
# The 10 slowest of 50 million
- **1.3 billion** comparisons to sort everything
- **50 million** values held in memory to sort
- **10** values held with a size-10 heap
- **About 3.3** levels per heap update

???
Sorting finds the slowest ten requests but does far more work than needed and holds every value. A heap of size ten keeps only the current top ten and compares each new latency with the smallest of them. Most values are discarded after one comparison.

---

<!-- layout: diagram -->
# Every parent is no larger than its children
```mermaid
flowchart TD
    R["1"] --> A["5"]
    R --> B["2"]
    A --> C["9"]
    A --> D["6"]
    B --> E["8"]
    B --> F["3"]
```
The root is the minimum; siblings are not ordered.

???
A min-heap only promises that each parent is less than or equal to its children. So the root is the smallest item, but the rest is only partly ordered. Three sits on the bottom row even though it is smaller than five, and that is allowed.

---

<!-- layout: bullets -->
# A complete tree lives in an array
- Children of `i`: `2*i + 1` and `2*i + 2`
- Parent of `i`: `(i - 1) // 2`
- No pointers, no gaps
- Height is about **log2 n**: 20 levels for a million items

???
Because every level is full except the last, which fills left to right, we can number nodes level by level and store them in a list. The index formulas replace pointers. The height stays logarithmic, which bounds every operation.

---

<!-- layout: code -->
# Push: append, then sift up
```python
def heap_push(h, x):
    h.append(x)
    i = len(h) - 1
    while i > 0:
        parent = (i - 1) // 2
        if h[i] >= h[parent]:
            break
        h[i], h[parent] = h[parent], h[i]
        i = parent
```

???
Appending keeps the tree complete. The new value may be smaller than its parent, so we swap it upwards until it is not. At most one swap per level means O(log n).

---

<!-- layout: anim -->
# push(1) into a heap of six

```anim
{
  "type": "graph",
  "title": "push(1): sift up",
  "interval": 1900,
  "caption": "Node labels are array indices; the badge is the value stored there.",
  "nodes": [
    {"id": "i0", "label": "[0]", "col": 2, "row": 0},
    {"id": "i1", "label": "[1]", "col": 1, "row": 1},
    {"id": "i2", "label": "[2]", "col": 4, "row": 1},
    {"id": "i3", "label": "[3]", "col": 0, "row": 2},
    {"id": "i4", "label": "[4]", "col": 2, "row": 2},
    {"id": "i5", "label": "[5]", "col": 3, "row": 2},
    {"id": "i6", "label": "[6]", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "i0", "to": "i1"},
    {"from": "i0", "to": "i2"},
    {"from": "i1", "to": "i3"},
    {"from": "i1", "to": "i4"},
    {"from": "i2", "to": "i5"},
    {"from": "i2", "to": "i6"}
  ],
  "frames": [
    {"active": [], "edges": [], "status": {"i0": "2", "i1": "5", "i2": "3", "i3": "9", "i4": "6", "i5": "8"}, "muted": ["i6"], "caption": "A valid min-heap of 6 values. Slot [6] is empty."},
    {"active": ["i6"], "edges": [], "status": {"i0": "2", "i1": "5", "i2": "3", "i3": "9", "i4": "6", "i5": "8", "i6": "1"}, "muted": [], "caption": "push(1): append 1 at the first free slot, index 6."},
    {"active": ["i2", "i6"], "edges": [["i2", "i6"]], "status": {"i0": "2", "i1": "5", "i2": "3", "i3": "9", "i4": "6", "i5": "8", "i6": "1"}, "muted": [], "caption": "Compare 1 with its parent 3 at [2]. 1 is smaller."},
    {"active": ["i2"], "edges": [["i2", "i6"]], "status": {"i0": "2", "i1": "5", "i2": "1", "i3": "9", "i4": "6", "i5": "8", "i6": "3"}, "muted": [], "caption": "Swap them. 1 moves up to index 2."},
    {"active": ["i0", "i2"], "edges": [["i0", "i2"]], "status": {"i0": "2", "i1": "5", "i2": "1", "i3": "9", "i4": "6", "i5": "8", "i6": "3"}, "muted": [], "caption": "Compare 1 with its parent 2 at [0]. 1 is smaller."},
    {"active": ["i0"], "edges": [["i0", "i2"]], "status": {"i0": "1", "i1": "5", "i2": "2", "i3": "9", "i4": "6", "i5": "8", "i6": "3"}, "muted": [], "caption": "1 reaches the root. Two swaps, O(log n). Heap order holds again."}
  ]
}
```

Labels are indices; badges are the values in each slot.

???
We append one at index six. Its parent at index two holds three, so they swap. Its new parent at the root holds two, so they swap again. Only the path from the leaf to the root changed.

---

<!-- layout: code -->
# Pop: last item to the root, then sift down
```python
def sift_down(h, i):
    n = len(h)
    while True:
        l, r, s = 2 * i + 1, 2 * i + 2, i
        if l < n and h[l] < h[s]:
            s = l
        if r < n and h[r] < h[s]:
            s = r
        if s == i:
            return
        h[i], h[s] = h[s], h[i]
        i = s
```

???
To pop, we take the root, move the last item into its place and shrink the list. Then we sift the new root down, always swapping with the smaller child. Swapping with the larger child would leave a parent bigger than its other child.

---

<!-- layout: anim -->
# pop() from a heap of seven

```anim
{
  "type": "graph",
  "title": "pop(): sift down",
  "interval": 1900,
  "caption": "Node labels are array indices; the badge is the value stored there.",
  "nodes": [
    {"id": "i0", "label": "[0]", "col": 2, "row": 0},
    {"id": "i1", "label": "[1]", "col": 1, "row": 1},
    {"id": "i2", "label": "[2]", "col": 4, "row": 1},
    {"id": "i3", "label": "[3]", "col": 0, "row": 2},
    {"id": "i4", "label": "[4]", "col": 2, "row": 2},
    {"id": "i5", "label": "[5]", "col": 3, "row": 2},
    {"id": "i6", "label": "[6]", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "i0", "to": "i1"},
    {"from": "i0", "to": "i2"},
    {"from": "i1", "to": "i3"},
    {"from": "i1", "to": "i4"},
    {"from": "i2", "to": "i5"},
    {"from": "i2", "to": "i6"}
  ],
  "frames": [
    {"active": ["i0"], "edges": [], "status": {"i0": "1", "i1": "5", "i2": "2", "i3": "9", "i4": "6", "i5": "8", "i6": "3"}, "muted": [], "caption": "pop() returns the root, 1, the smallest value."},
    {"active": ["i0"], "edges": [], "status": {"i0": "3", "i1": "5", "i2": "2", "i3": "9", "i4": "6", "i5": "8"}, "muted": ["i6"], "caption": "Move the last value, 3, into the root. Slot [6] is now empty."},
    {"active": ["i0", "i1", "i2"], "edges": [["i0", "i1"], ["i0", "i2"]], "status": {"i0": "3", "i1": "5", "i2": "2", "i3": "9", "i4": "6", "i5": "8"}, "muted": ["i6"], "caption": "Children of 3 are 5 and 2. The smaller is 2."},
    {"active": ["i2"], "edges": [["i0", "i2"]], "status": {"i0": "2", "i1": "5", "i2": "3", "i3": "9", "i4": "6", "i5": "8"}, "muted": ["i6"], "caption": "Swap. 3 moves down to index 2."},
    {"active": ["i2", "i5"], "edges": [["i2", "i5"]], "status": {"i0": "2", "i1": "5", "i2": "3", "i3": "9", "i4": "6", "i5": "8"}, "muted": ["i6"], "caption": "3 is not bigger than its children. Stop."}
  ]
}
```

Swap with the smaller child, every time.

???
Pop returns one. The last value, three, moves into the root. Its children are five and two, so it swaps with two. At index two its only child is eight, so it stops.

---

<!-- layout: statement -->
# Heapify is O(n), not O(n log n)
Half the nodes are leaves; only the few near the top sink far.

???
Building by pushing one item at a time costs n log n. Bottom-up heapify sifts down from the last internal node to the root. Most nodes are near the bottom and move at most a level or two, and the total sums to linear.

---

<!-- layout: anim -->
# Heapify on the array view

```anim
{
  "type": "array",
  "title": "Bottom-up heapify on the array view",
  "interval": 1900,
  "frames": [
    {"values": [9, 4, 7, 1, 8, 2, 3], "pointers": {}, "caption": "Unsorted array. Leaves (indices 3 to 6) are already one-item heaps."},
    {"values": [9, 4, 2, 1, 8, 7, 3], "pointers": {"i": 2}, "highlight": [2, 5], "caption": "Sift down from index 2: swap 7 with smaller child 2."},
    {"values": [9, 1, 2, 4, 8, 7, 3], "pointers": {"i": 1}, "highlight": [1, 3], "caption": "Sift down from index 1: swap 4 with smaller child 1."},
    {"values": [1, 9, 2, 4, 8, 7, 3], "pointers": {"i": 0}, "highlight": [0, 1], "caption": "Sift down from index 0: swap 9 with smaller child 1."},
    {"values": [1, 4, 2, 9, 8, 7, 3], "pointers": {"i": 1}, "highlight": [1, 3], "caption": "Sift down from index 1: swap 9 with smaller child 4."},
    {"values": [1, 4, 2, 9, 8, 7, 3], "pointers": {}, "done": [0, 1, 2, 3, 4, 5, 6], "caption": "Done: 1 4 2 9 8 7 3 is a valid min-heap, built in O(n)."}
  ]
}
```

Each frame is the array after one swap.

???
We start at index two, the last internal node, and swap seven with its smaller child two. Then index one swaps four with one. Finally nine at the root sinks two levels, and the array is a valid heap.

---

<!-- layout: compare -->
# Python's heapq
## What it gives you
- `heappush`, `heappop`: O(log n)
- `heapify`: O(n)
- `nlargest`, `nsmallest`, `merge`
## What to watch
- **Min-heap only**: negate for max
- Ties compare the next tuple field
- Use `(priority, counter, item)`

???
The heapq module implements this exact array heap on a list, and heap index zero is always the smallest. For a max-heap, push negated numbers. When priorities can tie, add a counter so Python never tries to compare the payloads.

---

<!-- layout: diagram -->
# Top k with a min-heap of size k
```mermaid
flowchart LR
    X["next x"] --> S{"k items yet?"}
    S -->|"no"| P["push x"]
    S -->|"yes"| C{"x > root?"}
    C -->|"yes"| R["heapreplace"]
    C -->|"no"| D["discard"]
```
The root is the one to beat.

???
To keep the k largest items, use a min-heap of size k. Its root is the smallest of the current winners. A new item only gets in if it beats the root, so the heap never grows beyond k and each step costs log k.

---

<!-- layout: bullets -->
# Worked example: merge three sorted logs
- Seed the heap with each server's first event
- Pop the smallest, push the next from that server
- **8 events, 3 servers:** each step costs about log2 3
- Total **O(N log k)**, and it streams

???
The next event in the combined log is always the smallest of the three current fronts. A heap of size three holds those fronts. Every event is pushed and popped once, so the cost is N log k, much better than sorting everything when there are many events.

---

<!-- layout: quiz -->
# For the 100 largest of a billion values, which heap?
- A max-heap of all billion values
- A min-heap of size 100 (correct)
- A max-heap of size 100
- A min-heap of all billion values

???
A min-heap of size one hundred keeps the current winners with the smallest on top, ready to be replaced. Memory is one hundred items and each step costs log one hundred. A max-heap of size one hundred would put the wrong item on top.

---

<!-- layout: bullets -->
# Interview follow-ups
- **Running median:** max-heap for low half, min-heap for high half
- **Change a priority:** push again, skip stale entries
- **One k-th query on in-memory data:** quickselect, O(n) average
- **Dijkstra:** a heap of tentative distances

???
These come up often after a heap question. Two heaps balance the halves of a stream to give the median. Because heapq has no decrease-key, we push a fresh entry and ignore outdated ones when they surface.

---

<!-- layout: recap -->
# Recap
- Min-heap: parent no larger than children; root is the min
- Array layout: `2i + 1`, `2i + 2`, `(i - 1) // 2`
- Push sifts up, pop sifts down: O(log n)
- Heapify is O(n); `heapq` is a min-heap
- Top-k: size-k min-heap; k-way merge: heap of fronts

???
A heap keeps just enough order to find the minimum fast. It fits in an array, updates in logarithmic time and builds in linear time. Reach for it whenever a problem says top k, k-th, merge sorted, or next by priority.
