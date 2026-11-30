---
title: "Sorting"
slug: "10-sorting"
number: 10
module: "patterns"
summary: "Merge sort, quicksort, heap sort and counting sort, stability, the Ω(n log n) lower bound, and sorting as the first step of a solution."
objectives:
  - "Implement merge sort and quicksort"
  - "Compare sorts on time, space and stability"
  - "Use sorting to simplify problems"
prerequisites: ["05-recursion", "09-binary-search"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "Python Sorting HOWTO"
    url: "https://docs.python.org/3/howto/sorting.html"
  - title: "CPython listsort.txt: design notes for list.sort"
    url: "https://github.com/python/cpython/blob/main/Objects/listsort.txt"
  - title: "MIT OCW 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A game has 1,000,000 players. Product wants three things: a leaderboard ordered by score, the rank of any given score, and a check for duplicate account emails.

Without sorting, finding duplicates means comparing every pair: about 5 × 10¹¹ comparisons. Finding a player's rank means scanning everyone: 10⁶ steps per lookup.

Sort once and all three get easy. A good comparison sort needs about n log₂ n ≈ 2 × 10⁷ comparisons for n = 10⁶. After that, duplicates sit next to each other (one O(n) pass finds them), and a rank is a binary search (about 20 comparisons, lesson 09).

Sorting is the most common first step in algorithm design. To use it well you need to know four things: how the main algorithms work, what each costs in time and memory, which ones are **stable** (keep equal items in their original order), and why no comparison sort can beat O(n log n).

## Mental model

Most fast sorts are **divide and conquer**: split the problem, solve the halves, combine. They differ in where the work happens.

- **Merge sort** splits blindly in the middle, sorts both halves, and does the real work when it *merges* two sorted halves.
- **Quicksort** does the real work up front, when it *partitions* the array around a pivot. After that, the two sides only need sorting on their own, and nothing needs combining.

```mermaid
flowchart TD
    A["5 2 8 1 9 3 7 4"] --> B["5 2 8 1"]
    A --> C["9 3 7 4"]
    B --> D["2 5"]
    B --> E["1 8"]
    C --> F["3 9"]
    C --> G["4 7"]
    D --> H["1 2 5 8"]
    E --> H
    F --> I["3 4 7 9"]
    G --> I
    H --> J["1 2 3 4 5 7 8 9"]
    I --> J
```

Notice the shape. Each level of the tree does O(n) total merge work, and halving n until it reaches 1 takes log₂ n levels. That product, O(n log n), is the cost of merge sort, and the same counting argument shows up in every divide-and-conquer sort.

| Algorithm | Best | Average | Worst | Extra space | Stable | In place |
|---|---|---|---|---|---|---|
| Insertion sort | O(n) | O(n²) | O(n²) | O(1) | Yes | Yes |
| Merge sort | O(n log n) | O(n log n) | O(n log n) | O(n) | Yes | No |
| Quicksort (random pivot) | O(n log n) | O(n log n) expected | O(n²) | O(log n) stack expected | No | Yes |
| Heap sort | O(n log n) | O(n log n) | O(n log n) | O(1) | No | Yes |
| Counting sort (keys 0 to k − 1) | O(n + k) | O(n + k) | O(n + k) | O(n + k) | Yes | No |
| Python `sorted` / `list.sort` (Timsort) | O(n) | O(n log n) | O(n log n) | up to O(n) | Yes | `list.sort` sorts the list itself |

## Merge sort

Merge sort is the cleanest O(n log n) sort. Split the list in half, sort each half recursively, then merge.

The merge is the heart of it. Two sorted lists are merged by repeatedly taking the smaller front element. Each comparison outputs one element, so merging lists of total length n costs at most n − 1 comparisons.

```python
def merge(left: list, right: list) -> list:
    """Merge two sorted lists. Ties take from left, which keeps the sort stable.

    Time O(len(left) + len(right)), space O(len(left) + len(right)) for the output.
    """
    out = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:      # <= (not <) is what makes merge sort stable
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    out.extend(left[i:])
    out.extend(right[j:])
    return out


def merge_sort(a: list) -> list:
    """Return a sorted copy. Time O(n log n) in every case, extra space O(n)."""
    if len(a) <= 1:
        return a[:]
    mid = len(a) // 2
    return merge(merge_sort(a[:mid]), merge_sort(a[mid:]))


assert merge([1, 4, 6, 9], [2, 3, 7, 10]) == [1, 2, 3, 4, 6, 7, 9, 10]
assert merge_sort([5, 2, 8, 1, 9, 3, 7, 4]) == [1, 2, 3, 4, 5, 7, 8, 9]
assert merge_sort([]) == [] and merge_sort([1]) == [1]
```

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

Notice that each step outputs one value, and once the left half runs out, the rest of the right half is copied without any comparison. The `<=` on ties is a deliberate choice: when two equal keys meet, the one from the left half, which came first in the input, goes first.

**Cost.** The recurrence is T(n) = 2T(n / 2) + O(n), which solves to O(n log n) whatever the input looks like. The price is memory: the merge needs an output buffer of size n. Merge sort also works well on data that does not fit in memory, because merging reads each input sequentially. Database engines sort large tables this way, as an external merge sort.

## Quicksort

Quicksort picks a **pivot**, partitions the array so that smaller values come before it and larger ones after it, and recurses on both sides. The pivot ends up in its final position after one partition.

### The partition step

The Lomuto partition, used in CLRS, keeps one boundary index `i`. Everything left of `i` is smaller than the pivot. A scan index `j` walks the array; when it finds a smaller value, it swaps that value to position `i` and advances `i`. Finally the pivot is swapped into position `i`.

```python
import random


def partition(a: list, lo: int, hi: int) -> int:
    """Lomuto partition of a[lo..hi] around a[hi]. Returns the pivot's final index.

    Time O(hi - lo + 1), extra space O(1).
    """
    pivot = a[hi]
    i = lo
    for j in range(lo, hi):
        if a[j] < pivot:
            a[i], a[j] = a[j], a[i]
            i += 1
    a[i], a[hi] = a[hi], a[i]
    return i


def quicksort(a: list, lo: int = 0, hi: int | None = None) -> None:
    """Sort a in place. Expected O(n log n) time, worst O(n^2).

    Extra space: O(log n) expected recursion depth.
    """
    if hi is None:
        hi = len(a) - 1
    while lo < hi:
        r = random.randint(lo, hi)            # random pivot defeats sorted-input worst case
        a[r], a[hi] = a[hi], a[r]
        p = partition(a, lo, hi)
        if p - lo < hi - p:                   # recurse on the smaller side,
            quicksort(a, lo, p - 1)           # loop on the larger one: depth O(log n)
            lo = p + 1
        else:
            quicksort(a, p + 1, hi)
            hi = p - 1


demo = [5, 2, 8, 1, 9, 3, 7, 4]
assert partition(demo, 0, 7) == 3 and demo == [2, 1, 3, 4, 9, 8, 7, 5]
nums = [5, 2, 8, 1, 9, 3, 7, 4, 4, 0]
quicksort(nums)
assert nums == sorted([5, 2, 8, 1, 9, 3, 7, 4, 4, 0])
```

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

Notice that `i` only moves when a smaller value is found, and that the order of the larger values changes along the way (5, 8, 9, 7 end up as 9, 8, 7, 5). Those long-distance swaps are why quicksort is not stable.

### Why pivot choice matters

If every pivot splits the array evenly, quicksort has log₂ n levels of O(n) partitioning: O(n log n). If every pivot is the smallest or largest value, one side is empty and the other has n − 1 elements, giving n + (n − 1) + ... + 1 = O(n²).

Always picking the last element hits that worst case on input that is already sorted, which is common in practice. A random pivot makes the expected time O(n log n) for every input, which CLRS proves in chapter 7. The expected number of comparisons is about 2n ln n ≈ 1.39 n log₂ n, so a random-pivot quicksort does roughly 39% more comparisons than the lower bound, and makes up for it with cheap, cache-friendly inner loops.

```mermaid
flowchart LR
    P["Pivot choice"] --> G["Balanced split: about n/2 each"]
    P --> B["Extreme split: 0 and n - 1"]
    G --> G2["log n levels: O(n log n)"]
    B --> B2["n levels: O(n²)"]
```

Notice that the work per level is O(n) either way; pivot choice only changes how many levels there are.

Two more practical fixes:

- **Recurse on the smaller side, loop on the larger.** This caps the recursion depth at O(log n) even in a bad case, which matters in Python, whose default recursion limit is 1,000 frames.
- **Use a three-way partition when there are many duplicates.** Lomuto puts every copy of the pivot value on one side; with all-equal input, that is O(n²) again. The three-pointer partition from lesson 06 groups the equal values in the middle and skips them.

## Heap sort and counting sort

### Heap sort: O(n log n) worst case in O(1) space

Heap sort turns the array into a max-heap (a tree stored in the array where every parent is at least as large as its children), then repeatedly swaps the maximum to the end and repairs the heap. Lesson 14 covers heaps in depth; here is the whole sort.

```python
def heap_sort(a: list) -> None:
    """Sort in place. Time O(n log n) worst case, extra space O(1). Not stable."""
    def sift_down(root: int, end: int) -> None:
        while (child := 2 * root + 1) < end:
            if child + 1 < end and a[child + 1] > a[child]:
                child += 1                    # pick the larger child
            if a[root] >= a[child]:
                return
            a[root], a[child] = a[child], a[root]
            root = child

    n = len(a)
    for i in range(n // 2 - 1, -1, -1):       # build the heap bottom-up: O(n)
        sift_down(i, n)
    for end in range(n - 1, 0, -1):           # move the max to the end, n - 1 times
        a[0], a[end] = a[end], a[0]
        sift_down(0, end)


h = [5, 2, 8, 1, 9, 3, 7, 4]
heap_sort(h)
assert h == [1, 2, 3, 4, 5, 7, 8, 9]
```

Heap sort has the best worst-case guarantees of the three: O(n log n) time and O(1) extra space. In practice it is usually slower than quicksort, because jumping between parent and child indices makes poor use of the CPU cache, and it is not stable.

### Counting sort: beating n log n by not comparing

If the keys are small integers, you do not need comparisons at all. Count how many times each key appears, turn the counts into starting positions, and place each item directly.

```python
def counting_sort(a: list[int], k: int) -> list[int]:
    """Stable sort of integers in range(k). Time O(n + k), extra space O(n + k)."""
    count = [0] * k
    for x in a:
        count[x] += 1
    pos, total = [0] * k, 0
    for key in range(k):                      # starting slot for each key
        pos[key], total = total, total + count[key]
    out = [0] * len(a)
    for x in a:                               # left to right keeps equal keys in order
        out[pos[x]] = x
        pos[x] += 1
    return out


assert counting_sort([3, 1, 4, 1, 0, 3, 1], 5) == [0, 1, 1, 1, 3, 3, 4]
assert counting_sort([], 10) == []
```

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

Notice that no two input values are ever compared with each other. That is how counting sort escapes the comparison lower bound.

**The range condition.** Counting sort costs O(n + k), where k is the number of possible key values. It is linear only when k is O(n). Sorting 1,000 exam scores from 0 to 100 is ideal: k = 101. Sorting 1,000 values that can be anything up to 10⁹ would allocate a billion counters, which is far worse than any comparison sort. Radix sort extends the idea by running a stable counting sort on each digit, which handles larger keys in O(d · (n + b)) for d digits in base b.

## Stability and the lower bound

### Stability

A sort is **stable** if items with equal keys keep their original relative order. With plain numbers it does not matter, because equal numbers are indistinguishable. With records it matters a lot.

Python's `sorted` and `list.sort` use Timsort, a merge-sort hybrid designed for Python by Tim Peters. It is stable, runs in O(n log n) in the worst case, and takes O(n) on input that is already sorted, because it detects runs that are already in order and merges them. The Python docs guarantee stability, and the Sorting HOWTO points out the trick it enables: **sort by the secondary key first, then by the primary key**, and the second sort keeps the first sort's order among ties.

```python
records = [("ana", "sales"), ("ben", "eng"), ("chen", "sales"), ("dev", "eng")]

by_dept = sorted(records, key=lambda r: r[1])     # stable: names stay in input order
assert by_dept == [("ben", "eng"), ("dev", "eng"), ("ana", "sales"), ("chen", "sales")]

# Two stable passes: secondary key first, then primary key.
people = [("ana", 31), ("ben", 25), ("chen", 31), ("dev", 25)]
step = sorted(people, key=lambda p: p[0], reverse=True)   # name, descending
step = sorted(step, key=lambda p: p[1])                   # then age, ascending
assert step == [("dev", 25), ("ben", 25), ("chen", 31), ("ana", 31)]
```

Quicksort and heap sort are not stable, so a hand-written quicksort would break the second example. If you need stability from an unstable sort, add the original index to the key, such as `(key, index)`, at the cost of O(n) extra memory.

### The Ω(n log n) lower bound for comparison sorts

Why does no comparison sort beat O(n log n)? Model any comparison sort as a **decision tree**: each internal node is one comparison, and each leaf is a final ordering. Here is the tree for three items a, b, c:

```mermaid
flowchart TD
    R{"a < b?"} -->|"yes"| X{"b < c?"}
    R -->|"no"| Y{"a < c?"}
    X -->|"yes"| L1["a b c"]
    X -->|"no"| Z{"a < c?"}
    Z -->|"yes"| L2["a c b"]
    Z -->|"no"| L3["c a b"]
    Y -->|"yes"| L4["b a c"]
    Y -->|"no"| W{"b < c?"}
    W -->|"yes"| L5["b c a"]
    W -->|"no"| L6["c b a"]
```

Notice that there are 3! = 6 leaves, one per possible order, and the deepest path needs 3 comparisons.

A correct sort must be able to produce every one of the n! orderings, so the tree has at least n! leaves. A binary tree of height h has at most 2ʰ leaves. So 2ʰ ≥ n!, which gives h ≥ log₂(n!). By Stirling's approximation, log₂(n!) ≈ n log₂ n − 1.44 n, which is Ω(n log n). The height is the worst-case number of comparisons, so **every comparison sort needs Ω(n log n) comparisons in the worst case**, and the same bound holds on average over random inputs.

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

Notice that merge sort stays within a few percent of the log₂(n!) bound at every size, while insertion sort's quadratic count pulls away: about 30 times the bound at n = 1,024. These are counts from one run on random input with a fixed seed; another input gives slightly different numbers.

Counting sort and radix sort do not contradict the bound. They are not comparison sorts: they read the keys as numbers and use them as array indices.

## Worked example

**Problem.** A game stores results as `(player, score, finish_time)`. Build a leaderboard ordered by score from high to low, breaking ties by earlier finish time. Then answer "how many players scored strictly more than s?" for many values of s.

Input:

```text
("kai", 90, 340), ("lea", 75, 300), ("mo", 90, 310), ("nia", 60, 280), ("oz", 75, 290)
```

**Step 1: choose the key.** Python compares tuples element by element, so a key of `(-score, finish_time)` sorts by score descending (negating flips the order) and then by time ascending. One sort, O(n log n).

**Step 2: sort.** Keys: kai (−90, 340), lea (−75, 300), mo (−90, 310), nia (−60, 280), oz (−75, 290). In key order: mo (−90, 310), kai (−90, 340), oz (−75, 290), lea (−75, 300), nia (−60, 280).

**Step 3: answer rank queries with binary search.** Keep the negated scores of the sorted board: `[-90, -90, -75, -75, -60]`. That list is ascending. "Score strictly more than s" means "negated score strictly less than −s", and the number of such entries is `bisect_left(neg, -s)`. For s = 75: `bisect_left([-90, -90, -75, -75, -60], -75) = 2`, so 2 players beat 75.

```python
import bisect


def leaderboard(results: list[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    """Score descending, then finish time ascending. O(n log n) time, O(n) space."""
    return sorted(results, key=lambda r: (-r[1], r[2]))


def count_above(board: list[tuple[str, int, int]], s: int) -> int:
    """Players with score > s. O(n) once to build neg (cache it), then O(log n)."""
    neg = [-r[1] for r in board]              # ascending, because board is score-descending
    return bisect.bisect_left(neg, -s)


results = [("kai", 90, 340), ("lea", 75, 300), ("mo", 90, 310), ("nia", 60, 280), ("oz", 75, 290)]
board = leaderboard(results)
assert [r[0] for r in board] == ["mo", "kai", "oz", "lea", "nia"]
assert count_above(board, 75) == 2
assert count_above(board, 100) == 0
assert count_above(board, 0) == 5
```

**Step 4: complexity.** Sorting n results costs O(n log n). Building the negated list costs O(n) once; in production you would cache it instead of rebuilding it per query, as the function above does for brevity. Each query is then O(log n). For 1,000,000 players and 100,000 queries: about 2 × 10⁷ comparisons to sort, then about 2 × 10⁶ for all the queries, instead of 10¹¹ for scanning.

**Step 5: why sorting made this easy.** After sorting, "beats s" became a prefix of the list, and a prefix boundary is exactly what binary search finds. The same move, sort and then use order, powers duplicate detection (equal items become neighbours), interval merging (lesson 15) and two pointers (lesson 06).

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Built-in `sorted` / `list.sort` | Stable, O(n log n) worst case, fast on partly sorted data | O(n) extra memory in the worst case | Almost always in Python |
| Merge sort | Guaranteed O(n log n), stable, sequential access | O(n) extra memory | Linked lists, external sorting of data larger than memory |
| Quicksort | In place, fast in practice, good cache use | O(n²) worst case, not stable | In-place sorting where stability does not matter |
| Heap sort | O(n log n) worst case with O(1) space | Not stable, slower in practice | Hard memory limits with a worst-case guarantee |
| Counting or radix sort | O(n + k), no comparisons | Needs small integer keys or fixed-width keys | Ages, scores, bytes, fixed-length IDs |
| Partial sort (heap of size k) | O(n log k) for the top k | Only the top k are ordered | You need the top 10, not the full order |

Failure modes:

- **Quicksort on sorted input with a fixed pivot.** O(n²) time and, in Python, a `RecursionError`. Use a random pivot and recurse on the smaller side.
- **Counting sort with a huge range.** k = 10⁹ allocates gigabytes. Check the range first.
- **Losing tie order.** An unstable sort reorders equal keys, which breaks multi-pass sorting. Use a stable sort or add the index to the key.
- **Sorting inside a loop.** Re-sorting after each insert costs O(n log n) per insert. Use `bisect.insort` for a few inserts or a heap for a stream.

## Common mistakes

- **Using `<` instead of `<=` in the merge:** ties then take from the right half and the sort is no longer stable. Take from the left on ties.
- **Always picking the first or last element as pivot:** sorted and reverse-sorted input become O(n²). Pick a random pivot.
- **Assuming counting sort is always O(n):** it is O(n + k). With k much larger than n, a comparison sort is faster and uses less memory.
- **Writing a custom sort in Python for speed:** the built-in sort runs in C and is far faster than any pure-Python sort. Write your own only to learn or for special keys.
- **Sorting with a `cmp` function out of habit:** Python 3 sorts take a `key` function. Use `functools.cmp_to_key` only when a key really cannot express the order.
- **Forgetting that sorting loses original positions:** if the answer needs indices, sort `(value, index)` pairs or sort the indices by value.

## In an interview

Sorting comes up in two ways. Directly: "implement merge sort" or "why is quicksort O(n²) in the worst case?" Indirectly, and far more often: the fastest solution to a problem starts with a sort, and the interviewer expects you to notice.

A strong answer states the time, space and stability of the sort it uses, says that Python's built-in is a stable O(n log n) Timsort, and checks whether the problem's constraints allow something faster, such as counting sort for small integer keys. When the sort is a first step, it explains what property the sorted order gives (neighbouring duplicates, monotone prefixes, ordered intervals).

Likely follow-ups:

- **"Can you sort faster than n log n?"** Not with comparisons: the decision-tree bound is Ω(n log n). With small integer keys, counting or radix sort runs in O(n + k).
- **"Is your sort stable, and does it matter here?"** Name the sort's stability, and point out where ties carry extra data.
- **"You only need the 10 largest of 10 million values."** A size-10 min-heap gives O(n log 10), or `heapq.nlargest`. A full sort is wasted work.

## Practice

1. Sort the list `[3, 1, 2]` with the Lomuto partition (pivot = last element) and list the array after the first partition.

> [!TIP]
> **Answer:** The pivot is 2. `j = 0`: 3 ≥ 2, leave it. `j = 1`: 1 < 2, swap with index 0, giving `[1, 3, 2]`, and `i` becomes 1. Finally swap the pivot into index 1: `[1, 2, 3]`. The pivot is at index 1; both sides have one element and are already sorted. O(n) for the partition.

2. You must sort 50,000,000 ages in years (0 to 130). Which algorithm do you pick, and what does it cost?

> [!TIP]
> **Answer:** Counting sort with k = 131: O(n + k) ≈ 50 million steps and 131 counters (plus the output array). A comparison sort would need about n log₂ n ≈ 1.3 × 10⁹ comparisons.

3. Given a list of integers, decide whether any value appears twice, using O(1) extra space besides sorting in place.

> [!TIP]
> **Answer:** Sort the list in place (`list.sort()`), then scan once and compare each element with its neighbour. Duplicates are adjacent after sorting. O(n log n) time; the scan uses O(1) extra space. A hash set gives O(n) time but O(n) space.

## Recap

- Merge sort splits blindly and merges carefully: O(n log n) always, O(n) extra memory, stable.
- Quicksort partitions carefully and needs no merge: O(n log n) expected with a random pivot, O(n²) worst case, in place, not stable.
- Heap sort guarantees O(n log n) with O(1) extra space but is not stable and is slower in practice.
- Counting sort is O(n + k) and only pays off when the key range k is O(n).
- A stable sort keeps equal keys in input order, which enables multi-key sorting in several passes.
- Python's `sorted` and `list.sort` are Timsort: stable, O(n log n) worst case, O(n) on sorted input.
- Every comparison sort needs Ω(n log n) comparisons, because a decision tree with n! leaves has height at least log₂(n!).

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): merge sort (chapter 2), heap sort (chapter 6), quicksort with its expected-time proof (chapter 7), and the decision-tree lower bound with counting and radix sort (chapter 8).
- [Python Sorting HOWTO](https://docs.python.org/3/howto/sorting.html): key functions, the stability guarantee and multi-pass sorting.
- [CPython listsort.txt](https://github.com/python/cpython/blob/main/Objects/listsort.txt): the design notes for Python's list sort, including run detection, galloping and the merge strategy.
- [MIT OCW 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on sorting, the comparison lower bound and linear-time sorting.
