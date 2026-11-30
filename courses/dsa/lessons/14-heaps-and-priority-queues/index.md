---
title: "Heaps and priority queues"
slug: "14-heaps-and-priority-queues"
number: 14
module: "linear-structures"
summary: "Binary heaps stored in arrays, sift up and sift down, O(n) heapify, top-k problems and merging sorted streams."
objectives:
  - "Implement push and pop on a binary heap"
  - "Solve top-k problems"
  - "Merge k sorted lists"
prerequisites: ["10-sorting", "13-queues-and-deques"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: heapq, heap queue algorithm"
    url: "https://docs.python.org/3/library/heapq.html"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A monitoring service records 50 million request latencies a day, and the on-call dashboard shows the 10 slowest. One approach sorts all 50 million values and takes the last 10. Sorting costs about n log₂ n ≈ 50,000,000 × 26 ≈ 1.3 billion comparisons, and it needs all 50 million values in memory at once.

A better approach keeps only the 10 slowest seen so far, in a structure that can tell you the *smallest* of those 10 in O(1) and replace it in O(log 10) ≈ 3.3 steps. Each new latency is compared with that smallest one, and most are thrown away immediately. Memory drops from 50 million values to 10, and the work drops to at most about n × log₂ 10 ≈ 170 million basic steps in the worst case, far fewer in practice.

That structure is a **heap**, and the abstract idea it implements is a **priority queue**: a collection where you always remove the item with the highest priority, not the oldest one. Priority queues schedule operating system tasks, drive Dijkstra's shortest-path algorithm, merge sorted files, run event simulations and pick the top k of anything.

## Mental model

Picture a company where every manager earns less than each of their direct reports. Nobody claims the org chart is sorted: two people in different departments can be in any order. But the CEO at the top is guaranteed to earn the least. That is a **min-heap**: every parent is less than or equal to its children, so the root is the minimum.

```mermaid
flowchart TD
    R["1 (root, index 0)"] --> A["5 (index 1)"]
    R --> B["2 (index 2)"]
    A --> C["9 (index 3)"]
    A --> D["6 (index 4)"]
    B --> E["8 (index 5)"]
    B --> F["3 (index 6)"]
```

Notice what the rule does and does not say. 5 is above 9 and 6, and 2 is above 8 and 3, but 5 and 2 are not compared, and 3 sits on the bottom row even though it is smaller than 5. The heap only promises a partial order. That weaker promise is why insert and remove are cheap: O(log n) instead of the O(n) a sorted array needs.

The tree is also **complete**: every level is full except possibly the last, which fills from left to right. That shape means the tree can live in a plain array with no pointers.

## The binary heap in an array

Number the nodes level by level, left to right, starting at 0. For a node at index i:

- its left child is at `2*i + 1`
- its right child is at `2*i + 2`
- its parent is at `(i - 1) // 2`

```mermaid
flowchart LR
    A0["[0] 1"] --- A1["[1] 5"]
    A1 --- A2["[2] 2"]
    A2 --- A3["[3] 9"]
    A3 --- A4["[4] 6"]
    A4 --- A5["[5] 8"]
    A5 --- A6["[6] 3"]
```

Notice that the array `[1, 5, 2, 9, 6, 8, 3]` *is* the tree above. The children of index 1 are at 3 and 4 (values 9 and 6), and the parent of index 6 is (6 − 1) // 2 = 2 (value 2). Because the tree is complete, there are no gaps, and a heap with n items has height ⌊log₂ n⌋. A million items fit in 20 levels.

### Push: append, then sift up

To insert, put the new value in the first free slot, the end of the array. That keeps the shape complete but may break the order: the new value might be smaller than its parent. Fix it by swapping it with its parent while it is smaller. Each swap moves it up one level, so this costs at most the height, O(log n).

```python
def sift_up(h, i):
    """Move h[i] up until its parent is not larger. Time O(log n). Space O(1)."""
    while i > 0:
        parent = (i - 1) // 2
        if h[i] >= h[parent]:
            break
        h[i], h[parent] = h[parent], h[i]
        i = parent


def heap_push(h, x):
    """Time O(log n) (amortised, because list.append may resize). Space O(1) extra."""
    h.append(x)
    sift_up(h, len(h) - 1)


def is_min_heap(h):
    return all(h[(i - 1) // 2] <= h[i] for i in range(1, len(h)))


h = [2, 5, 3, 9, 6, 8]
heap_push(h, 1)
assert h == [1, 5, 2, 9, 6, 8, 3] and is_min_heap(h)
```

The animation shows the tree view of this exact call. Node labels are array indices, and each badge is the value stored in that slot at that moment.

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

Notice that only the path from the new leaf to the root is touched. The left subtree under index 1 never changes. That is why a push costs O(log n) and not O(n).

### Pop: move the last item to the root, then sift down

The minimum is at index 0. To remove it, you cannot leave a hole at the top. Instead, move the *last* item into the root and shrink the array by one. Shape is fine again, but the new root is probably too big. Fix it by swapping it with its **smaller** child while it is larger than that child. Swapping with the smaller child matters: it is the only choice that makes the new parent no larger than both children.

```python
def sift_down(h, i):
    """Move h[i] down until both children are not smaller. Time O(log n). Space O(1)."""
    n = len(h)
    while True:
        left, right, smallest = 2 * i + 1, 2 * i + 2, i
        if left < n and h[left] < h[smallest]:
            smallest = left
        if right < n and h[right] < h[smallest]:
            smallest = right
        if smallest == i:
            return
        h[i], h[smallest] = h[smallest], h[i]
        i = smallest


def heap_pop(h):
    """Remove and return the smallest item. Time O(log n). Space O(1)."""
    last = h.pop()               # raises IndexError on an empty heap
    if not h:
        return last
    top, h[0] = h[0], last
    sift_down(h, 0)
    return top


h = [1, 5, 2, 9, 6, 8, 3]
assert heap_pop(h) == 1
assert h == [2, 5, 3, 9, 6, 8] and is_min_heap(h)
```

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

Notice the comparison in the third frame: 3 has children 5 and 2, and it swaps with 2, the smaller one. Had it swapped with 5, the root would hold 5, which is larger than its new child 2, and the heap would be broken.

### Heapify in O(n)

To turn an unsorted array into a heap, you could push items one at a time for O(n log n). The bottom-up method is faster. Every leaf is already a one-item heap, and leaves are the last half of the array. So walk backwards from the last internal node, index n // 2 − 1, down to 0, and sift each one down.

```python
def heapify(a):
    """Bottom-up heap construction. Time O(n). Space O(1)."""
    for i in range(len(a) // 2 - 1, -1, -1):
        sift_down(a, i)


import heapq
import random

a = [9, 4, 7, 1, 8, 2, 3]
heapify(a)
b = [9, 4, 7, 1, 8, 2, 3]
heapq.heapify(b)
assert a == b == [1, 4, 2, 9, 8, 7, 3]

rng = random.Random(14)
for _ in range(200):
    data = [rng.randint(0, 50) for _ in range(rng.randint(0, 40))]
    mine, ref = list(data), list(data)
    heapify(mine)
    heapq.heapify(ref)
    assert is_min_heap(mine) and is_min_heap(ref)    # layouts may differ; both are valid
    for x in [rng.randint(0, 50) for _ in range(10)]:
        heap_push(mine, x)
        heapq.heappush(ref, x)
    assert is_min_heap(mine)
    out_mine = [heap_pop(mine) for _ in range(len(mine))]
    out_ref = [heapq.heappop(ref) for _ in range(len(ref))]
    assert out_mine == out_ref == sorted(out_ref)
```

Here is the array view of heapify on `[9, 4, 7, 1, 8, 2, 3]`. Each frame is the array after one swap.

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

Notice that 9 sinks two levels in the last two swaps. Only nodes near the top can sink far, and there are few of them.

Why is this O(n) and not O(n log n)? About half the nodes are leaves and do no work. A quarter sit one level up and sink at most 1 level, an eighth sink at most 2, and so on. The total is at most n × (1/4 + 2/8 + 3/16 + ...), and that series adds up to n. CLRS gives the full proof. The randomised test above also checks the hand-written heap against `heapq`: after random pushes, both pop the same values in the same sorted order. The arrays themselves can differ slightly, because `heapq` uses a different but equally valid sift strategy, and a heap with a given set of values can have many valid layouts.

| Operation | Binary heap | Sorted array | Unsorted array |
|---|---|---|---|
| Peek at minimum | O(1) | O(1) | O(n) |
| Insert | O(log n) | O(n) | O(1) amortised |
| Remove minimum | O(log n) | O(1) from the end, if sorted descending | O(n) |
| Build from n items | O(n) | O(n log n) | O(1) |
| Find an arbitrary item | O(n) | O(log n) | O(n) |

## Python's heapq

The standard library's `heapq` module implements exactly the array heap above, on a plain list. Its documentation is explicit that it is a **min-heap**: `heap[0]` is always the smallest item.

| Function | Effect | Time |
|---|---|---|
| `heapq.heappush(h, x)` | push | O(log n) |
| `heapq.heappop(h)` | pop the smallest | O(log n) |
| `heapq.heapify(lst)` | turn a list into a heap in place | O(n) |
| `heapq.heappushpop(h, x)` | push then pop, faster than both | O(log n) |
| `heapq.heapreplace(h, x)` | pop then push; the heap must be non-empty | O(log n) |
| `heapq.nlargest(k, it)` / `nsmallest` | top k of an iterable | about O(n log k) |
| `heapq.merge(*sorted_iters)` | lazily merge sorted inputs | O(log k) per item |

### Max-heaps and priorities

There is no max-heap flag. Two standard tricks:

- **Negate numbers.** Push `-x`, and negate again when you pop.
- **Use tuples.** Tuples compare element by element, so `(priority, item)` orders by priority first. Add a running counter as a tie-breaker, so two equal priorities never fall through to comparing the items, which may not be comparable at all.

```python
import heapq
import itertools

# max-heap by negation
h = []
for x in [3, 10, 4]:
    heapq.heappush(h, -x)
assert -heapq.heappop(h) == 10

# priority queue of tasks: (priority, tie-breaker, task)
counter = itertools.count()
tasks = []
heapq.heappush(tasks, (2, next(counter), {"name": "email"}))
heapq.heappush(tasks, (1, next(counter), {"name": "page on-call"}))
heapq.heappush(tasks, (2, next(counter), {"name": "backup"}))
order = [heapq.heappop(tasks)[2]["name"] for _ in range(3)]
assert order == ["page on-call", "email", "backup"]   # equal priorities keep insertion order
```

Without the counter, the two priority-2 entries would compare the dictionaries and raise `TypeError`.

## Top-k and k-way merge

### Top k with a heap of size k

To keep the k *largest* items from a stream, use a **min**-heap of size k. Its root is the smallest of the current top k, the one to beat. If a new item is larger, it replaces the root.

```mermaid
flowchart LR
    X["next item x"] --> S{"heap has k items?"}
    S -->|"no"| P["push x"]
    S -->|"yes"| C{"x > heap[0]?"}
    C -->|"yes"| R["heapreplace: drop root, add x"]
    C -->|"no"| D["discard x"]
```

Notice that the heap never grows beyond k, so memory is O(k) and each step is O(log k), even for a stream that never ends.

```python
import heapq
import random


def top_k(stream, k):
    """k largest items, largest first. Time O(n log k). Space O(k)."""
    h = []
    for x in stream:
        if len(h) < k:
            heapq.heappush(h, x)
        elif x > h[0]:
            heapq.heapreplace(h, x)
    return sorted(h, reverse=True)


rng = random.Random(5)
data = [rng.randint(1, 10_000) for _ in range(5_000)]
assert top_k(data, 10) == sorted(data, reverse=True)[:10] == heapq.nlargest(10, data)
assert top_k([3, 1], 5) == [3, 1]
```

The usual mistake is to reach for a max-heap of all n items and pop k times. That works, but it costs O(n) memory and O(n + k log n) time, and it cannot handle a stream you cannot hold in memory.

### Merging k sorted lists

You have k sorted lists with N items in total and want one sorted output. The next output item is always the smallest of the k current fronts. A heap of size k holds those fronts.

```python
import heapq


def merge_k(lists):
    """Time O(N log k) for N total items. Space O(k) for the heap, plus the output."""
    h = [(lst[0], i, 0) for i, lst in enumerate(lists) if lst]
    heapq.heapify(h)
    out = []
    while h:
        val, i, j = heapq.heappop(h)
        out.append(val)
        if j + 1 < len(lists[i]):
            heapq.heappush(h, (lists[i][j + 1], i, j + 1))
    return out


lists = [[1, 4, 9], [2, 3, 10, 11], [], [5]]
assert merge_k(lists) == [1, 2, 3, 4, 5, 9, 10, 11]
assert list(heapq.merge(*lists)) == merge_k(lists)
assert merge_k([]) == []
```

The list index `i` in each tuple is the tie-breaker: when two fronts are equal, the tuples compare by `i` instead of failing or picking arbitrarily. In real code, `heapq.merge` does the same lazily, which means it can merge files far larger than memory.

## Worked example

**Problem.** Three servers each write a log sorted by timestamp. You need one combined log in timestamp order. Server A has events at 1, 4, 9; server B at 2, 3, 10, 11; server C at 5. Use the k-way merge and track the heap.

**Step 1: seed the heap with each list's first item.** Heap entries are `(time, server, position)`: (1, A, 0), (2, B, 0), (5, C, 0). After heapify, the root is (1, A, 0).

**Step 2: pop and refill.** Each pop emits one event and pushes the next event from the same server.

| Pop | Emit | Push next from that server | Heap contents after (times) |
|---|---|---|---|
| 1 | 1 (A) | 4 (A) | 2, 4, 5 |
| 2 | 2 (B) | 3 (B) | 3, 4, 5 |
| 3 | 3 (B) | 10 (B) | 4, 5, 10 |
| 4 | 4 (A) | 9 (A) | 5, 9, 10 |
| 5 | 5 (C) | nothing, C is done | 9, 10 |
| 6 | 9 (A) | nothing, A is done | 10 |
| 7 | 10 (B) | 11 (B) | 11 |
| 8 | 11 (B) | nothing, B is done | empty |

**Step 3: count the work.** There are N = 8 events and k = 3 servers. Each event is pushed once and popped once, and every heap operation is on at most 3 items, so each costs at most about log₂ 3 ≈ 1.6 levels. The total is O(N log k).

**Step 4: compare alternatives.** Concatenating and sorting costs O(N log N) and needs everything in memory. Merging pairs one at a time costs O(Nk) in the worst case, because early items get copied in every round. For 100 servers and 1 billion events, log₂ 100 ≈ 7 versus log₂ 10⁹ ≈ 30 is the difference between the heap merge and the full sort, and only the heap merge streams.

The output is `[1, 2, 3, 4, 5, 9, 10, 11]`, exactly what `merge_k` and `heapq.merge` return in the code above.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `heapq` on a list | O(log n) push and pop, O(n) heapify, in C | Min-heap only; no decrease-key; O(n) search | Default priority queue in Python |
| Sort once | Simple; full order | O(n log n); everything in memory | You need all items in order, once |
| Size-k heap for top-k | O(n log k) time, O(k) memory, streams | Unordered inside; sort k at the end | k is much smaller than n |
| `heapq.nlargest` | One line | Builds a list of k | Top-k of an iterable, k small |
| Quickselect | O(n) average for the k-th item | O(n²) worst case; needs all data | One-off k-th element on in-memory data |
| Balanced BST or sorted container | Ordered iteration, delete any item | More memory and code | You also need delete-by-key or range queries |

Failure modes:

- **Uncomparable payloads.** Equal priorities make Python compare the next tuple field. If that is a dict or a custom object, you get `TypeError`. Add a counter.
- **Stale entries.** `heapq` has no "decrease key". Dijkstra and schedulers push a new entry and skip outdated ones when popped. Without that check, you process old priorities.
- **Wrong heap for top-k.** Using a max-heap for the k largest makes you keep everything. Use a min-heap of size k.
- **Mutating items inside the heap.** Changing a priority in place breaks the heap order silently. Push a new entry instead.
- **Popping an empty heap.** `heappop([])` raises `IndexError`. Check first.

## Common mistakes

- Assuming `heapq` is a max-heap: `heap[0]` is the smallest. Negate values or use tuples for max-heap behaviour.
- Thinking the heap list is sorted: only `h[0]` is guaranteed. `h[1]` may not be the second smallest; use `heappop` or `nsmallest`.
- Building with n pushes when you have all the data: it costs O(n log n). Call `heapify` for O(n).
- Swapping with any larger-priority child in sift down: you must swap with the smaller child, or the order breaks.
- Pushing `(priority, obj)` without a tie-breaker: equal priorities compare `obj` and may raise `TypeError`. Use `(priority, counter, obj)`.
- Sorting everything for top-k: O(n log n) time and O(n) memory when O(n log k) and O(k) are available.

## In an interview

Heaps show up whenever a problem says "k-th", "top k", "smallest so far", "merge sorted", "next event" or "schedule by priority": k closest points, top k frequent words, k-th largest in a stream, merge k sorted lists, median of a data stream, task scheduler with cooldowns, meeting rooms, and Dijkstra.

A strong answer names the heap type and size ("a min-heap of size k, root is the one to beat"), states what goes in each entry and why the tie-breaker is there, gives O(n log k) time and O(k) space, and mentions `heapq` is a min-heap. If asked to implement a heap, it writes sift up and sift down with the index formulas and explains O(n) heapify.

Likely follow-ups:

- **"How do you find the running median?"** Two heaps: a max-heap (negated) for the lower half and a min-heap for the upper half, kept within one item in size. The median is a root or the average of the two roots. O(log n) per insert, O(1) per query.
- **"How would you support changing a priority?"** Push a new entry and mark the old one invalid, skipping invalid entries when they are popped ("lazy deletion"). Or keep a position map and sift the changed item, which `heapq` does not provide.
- **"When is quickselect better than a heap?"** For one k-th element query on data already in memory, quickselect is O(n) on average. For a stream or repeated queries, the heap wins.

## Practice

1. Insert 4 into the min-heap `[1, 3, 2, 7, 8, 5]`. Show the array after the push, then pop once and show the array again.

> [!TIP]
> **Answer:** Append 4 at index 6, whose parent is index 2 (value 2). 4 > 2, so it stays: `[1, 3, 2, 7, 8, 5, 4]`. Pop returns 1; move the last item, 4, to the root: `[4, 3, 2, 7, 8, 5]`. Children of 4 are 3 and 2; swap with 2: `[2, 3, 4, 7, 8, 5]`. Children of index 2 are index 5 (value 5) only; 4 < 5, stop. Result `[2, 3, 4, 7, 8, 5]`.

2. Return the k points closest to the origin from a list of n points. Which heap, of what size, and what is the cost?

> [!TIP]
> **Answer:** Keep a max-heap of size k keyed by squared distance, using `(-(x*x + y*y), x, y)` in `heapq`. For each point, push it; if the size exceeds k, pop the farthest. O(n log k) time, O(k) space. `heapq.nsmallest(k, points, key=lambda p: p[0]**2 + p[1]**2)` does the same in one line.

3. Explain why heapify on n = 1,023 items (a full tree of 10 levels) needs at most about 1,013 swaps.

> [!TIP]
> **Answer:** A node at height h can sink at most h levels. A full tree of 1,023 nodes has 512 leaves (h = 0), 256 nodes at h = 1, 128 at h = 2, down to 1 root at h = 9. The sum 256×1 + 128×2 + 64×3 + 32×4 + 16×5 + 8×6 + 4×7 + 2×8 + 1×9 = 1,013, which is less than n. Pushing one at a time could cost up to about n log n ≈ 10,000 swaps.

## Recap

- A binary min-heap keeps every parent no larger than its children, so the minimum is at the root; the order is partial, not sorted.
- A complete tree fits in an array: children of i are 2i + 1 and 2i + 2, the parent is (i − 1) // 2.
- Push appends and sifts up; pop moves the last item to the root and sifts down by swapping with the smaller child. Both are O(log n).
- Bottom-up heapify is O(n), because most nodes are near the bottom and sink only a little.
- Python's `heapq` is a min-heap on a list; use negation or `(priority, counter, item)` tuples for max-heaps and safe ties.
- Top-k uses a min-heap of size k for O(n log k) time and O(k) memory; k-way merge uses a heap of the k fronts for O(N log k).

## Further reading

- [Python docs: heapq](https://docs.python.org/3/library/heapq.html): the min-heap invariant, every function's contract, and the documented priority-queue recipe with a counter tie-breaker.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the heapsort chapter covers MAX-HEAPIFY, the O(n) BUILD-MAX-HEAP proof and priority queues.
- [MIT OCW 6.006 Introduction to Algorithms, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): the binary heaps lecture and recitation, including the array representation and heap sort.
- [Python docs: sorting techniques](https://docs.python.org/3/howto/sorting.html): tuple comparison and key functions, which `heapq` entries rely on.
