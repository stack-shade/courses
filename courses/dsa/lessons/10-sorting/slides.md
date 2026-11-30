---
title: "Sorting"
subtitle: "Module 2: Core patterns"
---

<!-- layout: title -->
# Sorting
Four algorithms, one lower bound, and the habit of sorting first.

???
This lesson covers merge sort, quicksort, heap sort and counting sort. We compare them on time, space and stability, prove that comparison sorts cannot beat n log n, and use sorting as the first step of a real problem.

---

<!-- layout: numbers -->
# One million players
- **5 × 10¹¹** pair comparisons to find duplicates without sorting
- **2 × 10⁷** comparisons to sort first
- **20** comparisons per rank lookup after sorting

???
Without sorting, duplicates need every pair compared. Sorting costs about n log n, roughly twenty million comparisons. After that, duplicates are neighbours and each rank is a binary search.

---

<!-- layout: diagram -->
# Merge sort: split, sort, merge
```mermaid
flowchart TD
    A["5 2 8 1 9 3 7 4"] --> B["5 2 8 1"]
    A --> C["9 3 7 4"]
    B --> D["1 2 5 8"]
    C --> E["3 4 7 9"]
    D --> F["1 2 3 4 5 7 8 9"]
    E --> F
```
log n levels, O(n) merge work per level.

???
Merge sort splits blindly in the middle and sorts each half recursively. The real work is the merge. Each level of recursion merges n elements in total, and there are log n levels, so the cost is n log n in every case.

---

<!-- layout: anim -->
# The merge step
```anim
{
  "type": "array",
  "title": "The merge step of merge sort",
  "frames": [
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 0, "j": 4}, "highlight": [0, 4], "caption": "Two sorted halves. i scans the left half, j scans the right half."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 1, "j": 4}, "highlight": [1, 4], "done": [0], "caption": "1 <= 2, take left. Output: 1."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 1, "j": 5}, "highlight": [1, 5], "done": [0, 4], "caption": "2 < 4, take right. Output: 1 2."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 1, "j": 6}, "highlight": [1, 6], "done": [0, 4, 5], "caption": "3 < 4, take right. Output: 1 2 3."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 2, "j": 6}, "highlight": [2, 6], "done": [0, 1, 4, 5], "caption": "4 <= 7, take left. Output: 1 2 3 4."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 3, "j": 6}, "highlight": [3, 6], "done": [0, 1, 2, 4, 5], "caption": "6 <= 7, take left. Output: 1 2 3 4 6."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"i": 3, "j": 7}, "highlight": [3, 7], "done": [0, 1, 2, 4, 5, 6], "caption": "7 < 9, take right. Output: 1 2 3 4 6 7."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "pointers": {"j": 7}, "highlight": [7], "done": [0, 1, 2, 3, 4, 5, 6], "caption": "9 <= 10, take left. Output: 1 2 3 4 6 7 9."},
    {"values": [1, 4, 6, 9, 2, 3, 7, 10], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "left is empty, take 10. Output: 1 2 3 4 6 7 9 10."},
    {"values": [1, 2, 3, 4, 6, 7, 9, 10], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "Merged in 8 steps, one comparison or less per output value. Ties take left: stable."}
  ]
}
```

???
Two pointers walk the sorted halves. Each step takes the smaller front value. When values tie, we take from the left, which keeps the sort stable. Once one half runs out, the rest of the other half is copied with no comparisons.

---

<!-- layout: code -->
# Merge sort in Python
```python
def merge_sort(a):
    if len(a) <= 1:
        return a[:]
    m = len(a) // 2
    left, right = merge_sort(a[:m]), merge_sort(a[m:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i]); i += 1
        else:
            out.append(right[j]); j += 1
    return out + left[i:] + right[j:]

assert merge_sort([5, 2, 8, 1, 9, 3, 7, 4]) == [1, 2, 3, 4, 5, 7, 8, 9]
```

???
This is O(n log n) time in every case and O(n) extra memory. The less-than-or-equal on ties is what makes it stable. It also suits linked lists and data too large for memory.

---

<!-- layout: anim -->
# Quicksort's partition
```anim
{
  "type": "array",
  "title": "Quicksort partition around the last value",
  "frames": [
    {"values": [5, 2, 8, 1, 9, 3, 7, 4], "pointers": {"i": 0, "j": 0, "pivot": 7}, "highlight": [7], "caption": "Lomuto partition. Pivot is the last value, 4. Cells left of i hold values below 4."},
    {"values": [5, 2, 8, 1, 9, 3, 7, 4], "pointers": {"i": 0, "j": 0, "pivot": 7}, "highlight": [0], "caption": "a[j] = 5 >= 4: leave it. Only j moves."},
    {"values": [2, 5, 8, 1, 9, 3, 7, 4], "pointers": {"i": 1, "j": 1, "pivot": 7}, "highlight": [1], "done": [0], "caption": "a[j] = 2 < 4: swap it to index 0, then advance i."},
    {"values": [2, 5, 8, 1, 9, 3, 7, 4], "pointers": {"i": 1, "j": 2, "pivot": 7}, "highlight": [2], "done": [0], "caption": "a[j] = 8 >= 4: leave it. Only j moves."},
    {"values": [2, 1, 8, 5, 9, 3, 7, 4], "pointers": {"i": 2, "j": 3, "pivot": 7}, "highlight": [3], "done": [0, 1], "caption": "a[j] = 1 < 4: swap it to index 1, then advance i."},
    {"values": [2, 1, 8, 5, 9, 3, 7, 4], "pointers": {"i": 2, "j": 4, "pivot": 7}, "highlight": [4], "done": [0, 1], "caption": "a[j] = 9 >= 4: leave it. Only j moves."},
    {"values": [2, 1, 3, 5, 9, 8, 7, 4], "pointers": {"i": 3, "j": 5, "pivot": 7}, "highlight": [5], "done": [0, 1, 2], "caption": "a[j] = 3 < 4: swap it to index 2, then advance i."},
    {"values": [2, 1, 3, 5, 9, 8, 7, 4], "pointers": {"i": 3, "j": 6, "pivot": 7}, "highlight": [6], "done": [0, 1, 2], "caption": "a[j] = 7 >= 4: leave it. Only j moves."},
    {"values": [2, 1, 3, 4, 9, 8, 7, 5], "pointers": {"i": 3}, "done": [3], "caption": "Swap the pivot into index 3. Smaller values left, larger right. Pivot is final."}
  ]
}
```

???
The pivot is the last value, four. Index i marks the end of the small region. When j finds a value below four, it swaps it to i and i moves on. At the end, the pivot swaps into index three, its final position.

---

<!-- layout: compare -->
# Good pivot or bad pivot
## Balanced splits
- About n/2 on each side
- log n levels
- **O(n log n)**
## Extreme splits
- 0 and n − 1 elements
- n levels
- **O(n²)**, e.g. last-element pivot on sorted input

???
Each level of partitioning costs O(n) either way. Pivot choice decides how many levels there are. A random pivot gives O(n log n) expected time on every input, and recursing on the smaller side keeps the stack at O(log n).

---

<!-- layout: bullets -->
# Heap sort and counting sort
- **Heap sort:** O(n log n) worst case, O(1) space, not stable
- **Counting sort:** O(n + k), no comparisons, stable
- Counting sort pays off only when k is O(n)
- Ages 0 to 130: ideal; values up to 10⁹: terrible

???
Heap sort has the best worst-case guarantees but is slower in practice because of poor cache use. Counting sort avoids comparisons by using keys as indices. Its cost depends on the key range k, so check the range before you use it.

---

<!-- layout: anim -->
# Counting sort
```anim
{
  "type": "array",
  "title": "Counting sort for small integer keys",
  "frames": [
    {"values": [0, 0, 0, 0, 0], "caption": "Count array for keys 0 to 4. Input is [3, 1, 4, 1, 0, 3, 1]."},
    {"values": [1, 3, 0, 2, 1], "highlight": [0, 1, 2, 3, 4], "caption": "After one pass: counts are [1, 3, 0, 2, 1]."},
    {"values": [0, 1, 4, 4, 6], "highlight": [0, 1, 2, 3, 4], "caption": "Running totals give each key's first output slot: [0, 1, 4, 4, 6]."},
    {"values": [0, 1, 1, 1, 3, 3, 4], "done": [0, 1, 2, 3, 4, 5, 6], "caption": "Place each input value at its slot, left to right, which keeps it stable."}
  ]
}
```

???
First, count each key. Then turn the counts into starting slots with running totals. Finally, place each input value at its slot, left to right. Going left to right keeps equal keys in input order, so the sort is stable.

---

<!-- layout: statement -->
# A stable sort keeps equal keys in their input order.
Python's sorted is Timsort: stable, O(n log n) worst case.

???
Stability matters when records carry more than the key. Python guarantees that sorted and list sort are stable. Timsort also runs in linear time on input that is already sorted, because it detects ordered runs.

---

<!-- layout: code -->
# Multi-key sorting with stable passes
```python
people = [("ana", 31), ("ben", 25), ("chen", 31), ("dev", 25)]

step = sorted(people, key=lambda p: p[0], reverse=True)
step = sorted(step, key=lambda p: p[1])

assert step == [("dev", 25), ("ben", 25), ("chen", 31), ("ana", 31)]
```

???
Sort by the secondary key first, then by the primary key. Because the second sort is stable, ties on age keep the name order from the first pass. With an unstable sort like quicksort, this trick breaks.

---

<!-- layout: diagram -->
# The decision-tree argument
```mermaid
flowchart TD
    R{"a < b?"} --> X{"b < c?"}
    R --> Y{"a < c?"}
    X --> L["... 6 leaves, one per order"]
    Y --> L
```
n! leaves need height at least log₂(n!).

???
Any comparison sort is a binary tree of comparisons whose leaves are final orders. It needs at least n factorial leaves. A tree of height h has at most two to the h leaves, so h is at least log two of n factorial, which is about n log n.

---

<!-- layout: anim -->
# Comparisons on random input
```anim
{
  "type": "bars",
  "title": "Comparisons used on random input (seed 42)",
  "unit": "comparisons",
  "frames": [
    {"bars": [{"label": "insertion sort", "value": 978}, {"label": "merge sort", "value": 307}, {"label": "log2(n!) bound", "value": 296}], "caption": "n = 64 random values: insertion 978, merge 307, bound 296."},
    {"bars": [{"label": "insertion sort", "value": 16267}, {"label": "merge sort", "value": 1735}, {"label": "log2(n!) bound", "value": 1684}], "caption": "n = 256 random values: insertion 16,267, merge 1,735, bound 1,684."},
    {"bars": [{"label": "insertion sort", "value": 267098}, {"label": "merge sort", "value": 8945}, {"label": "log2(n!) bound", "value": 8770}], "highlight": ["merge sort"], "caption": "n = 1024 random values: insertion 267,098, merge 8,945, bound 8,770."}
  ]
}
```

???
These are measured counts from one run on random input with a fixed seed. Merge sort stays within a few percent of the lower bound. Insertion sort grows quadratically and is about thirty times the bound at one thousand and twenty-four items.

---

<!-- layout: bullets -->
# Sort first, then use the order
- Duplicates become neighbours: one O(n) scan
- Ranks become prefix boundaries: binary search
- Leaderboard key: `(-score, finish_time)`
- Intervals, two pointers and greedy all start here

???
Sorting is the most common first step in algorithm design. In the leaderboard example, one sort with a tuple key orders by score descending and time ascending. After that, counting players above a score is one binary search.

---

<!-- layout: quiz -->
# You must sort 10 million ages (0 to 130). Best choice?
- Quicksort with a random pivot
- Merge sort
- Counting sort (correct)
- Heap sort

???
Counting sort. The key range is 131, tiny compared with ten million, so it runs in O(n plus k) with no comparisons. Any comparison sort needs about n log n comparisons, over two hundred million here.

---

<!-- layout: recap -->
# Recap
- Merge sort: O(n log n) always, O(n) space, stable
- Quicksort: random pivot, O(n log n) expected, in place, unstable
- Counting sort: O(n + k), only when k is small
- Python's `sorted` is stable Timsort, O(n log n) worst case
- Comparison sorts need Ω(n log n): n! leaves

???
Know each sort's time, space and stability, and use the built-in sort in real Python code. Remember the decision-tree bound, and that counting sort escapes it by not comparing. That completes the core patterns module.
