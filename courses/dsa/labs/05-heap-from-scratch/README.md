---
title: "A heap from scratch"
slug: "05-heap-from-scratch"
number: 5
afterLesson: "14-heaps-and-priority-queues"
summary: "Build a binary heap, verify it against heapq and use it for top-k and k-way merge."
estimatedMinutes: 30
status: "review"
---

## Goal

A binary heap is a complete binary tree stored in a plain list. The parent of index `i` is `(i - 1) // 2`, and its children are `2i + 1` and `2i + 2`. One rule holds everywhere: a parent is never larger than its children. That rule makes the smallest item always sit at index 0.

In this lab you:

- print a heap as a tree and watch `pop` restore the rule;
- count swaps to see why bottom-up `heapify` is O(n) while n pushes are O(n log n);
- use a heap of size k to find the top k of 200,000 numbers;
- merge k sorted lists with a heap of size k;
- break `sift_down` and the top-k heap, and let the checks catch it.

| Operation | Cost | How |
|---|---|---|
| `peek` | O(1) | read `a[0]` |
| `push` | O(log n) | append, then sift up |
| `pop` | O(log n) | move the last leaf to the root, then sift down |
| `heapify` | O(n) | sift down every internal node, bottom level first |

It follows [Heaps and priority queues](../../lessons/14-heaps-and-priority-queues/index.md).

```mermaid
flowchart TD
    A["pop()"] --> B["Save a[0]"]
    B --> C["Move last leaf to a[0]"]
    C --> D{"Smaller child < node?"}
    D -->|"yes"| E["Swap with smaller child"]
    E --> D
    D -->|"no"| F["Return saved value"]
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/05-heap-from-scratch
python3 heap.py --test
```

Expected output:

```text
self-test passed: 50,000 random push/pop/pushpop ops match heapq; heapify, top-k and k-way merge match heapq.nlargest, heapq.merge and sorted on 200 cases
```

The test runs 50,000 random operations on `MinHeap` and on a plain list managed by `heapq`, side by side. After every operation it checks that the sizes and the smallest items agree. Then it checks heapify, top-k and k-way merge against `heapq.nlargest`, `heapq.merge` and `sorted`.

## Steps

1. **See the heap as a tree.**

   ```bash
   python3 heap.py
   ```

   Expected output, first part (real run, seed 5):

   ```text
   Input: [80, 33, 95, 46, 89, 95, 84, 68, 4, 60, 32, 84, 7, 21, 15]

   After heapify (array: [4, 32, 7, 33, 60, 84, 15, 68, 46, 80, 89, 95, 95, 21, 84]):

                                  4
                  32                              7
          33              60              84              15
      68      46      80      89      95      95      21      84

   Popped 5 times: [4, 7, 15, 21, 32]  (each pop moves the last leaf to the root and sifts it down)

   Heap now (array: [33, 46, 84, 68, 60, 95, 84, 89, 95, 80]):

                                  33
                  46                              84
          68              60              95              84
      89      95      80
   ```

   Read the array left to right and the tree row by row: they are the same thing. Check the rule on any parent, for example 7 at index 2: its children are at indexes 5 and 6 (84 and 15), and both are larger. Notice what the heap does **not** promise: 32 and 7 are siblings in the wrong order, and the bottom row is not sorted. A heap is only partly ordered, which is why it is cheaper to maintain than a sorted list.

2. **Compare two ways to build a heap.** The same output prints a swap count for building from descending input, the worst case for pushes.

   ```text
   Building a heap: n pushes (sift up each) vs bottom-up heapify (sift down)
            n      push swaps   heapify swaps     ratio
   ----------  --------------  --------------  --------
        1,000           7,987             992      8.1x
       10,000         113,631           9,992     11.4x
      100,000       1,468,946          99,990     14.7x
   ```

   Pushes cost about n log₂ n swaps: every new item climbs to the root. Heapify stays close to n. Half the nodes are leaves and never move. A quarter can move one level, an eighth two levels, and so on. The sum n/4 × 1 + n/8 × 2 + n/16 × 3 + … is below n. The ratio grows with log n, so heapify wins by more as the input grows.

3. **Find the top 10 of 200,000 numbers.** To keep the k **largest** items, use a size-k **min**-heap. Its root is the weakest of the current top k. A new number either loses to the root and is skipped, or replaces it.

   ```text
   Top-10 of 200,000 numbers (times are machine-dependent):
   method                           time  same answer as sorted()
   size-k min-heap (ours)        33.5 ms  yes
   heapq.nlargest                 5.2 ms  yes
   sort everything               78.5 ms  yes
   full heap of n, pop k        123.6 ms  yes
   memory: the size-k heap holds 10 items; the full heap holds 200,000
   ```

   The size-k heap costs O(n log k) time and O(k) memory, and it works on a stream you cannot hold in memory. Our pure-Python heap beats a sort written in C, even though the C sort runs many times faster per step. `heapq.nlargest` uses the same idea in C, so it is fastest. In production, use `heapq`; build your own only to learn how it works.

4. **Merge k sorted lists.** The heap holds one `(value, list id, index)` entry per list. Pop the smallest, then push the next item from the same list.

   ```text
   k-way merge of 4 sorted lists:
     list 0: [17, 30, 35, 92, 97]
     list 1: [11, 23, 69, 96, 98]
     list 2: [7, 11, 38, 81, 91]
     list 3: [2, 21, 29, 33, 42]
     merged: [2, 7, 11, 11, 17, 21, 23, 29, 30, 33, 35, 38, 42, 69, 81, 91, 92, 96, 97, 98]
     equals heapq.merge: True
   ```

   With N items in total across k lists, this costs O(N log k). It is how external sorting merges sorted chunks from disk, and how a database merges sorted runs.

## Break it

1. **Sift down to the left child only.** A common slip is to compare the node with its left child and forget the right one.

   ```bash
   python3 heap.py --bug left-child-only
   ```

   Expected output (real run):

   ```text
   bug 'left-child-only': 849 of 1,000 heap sorts came out wrong
   first failure
     input:  [94, 45, 88, 94, 83, 67, 3, 59, 99, 31]
     popped: [45, 59, 83, 94, 3, 88, 31, 94, 67, 99]
     sorted: [3, 31, 45, 59, 67, 83, 88, 94, 94, 99]
   ```

   The heap must swap with the **smaller** child. If it swaps with the left child while the right child is smaller, the right child ends up below a larger parent, and the root is no longer the minimum. Small values like 3 get stuck in the right subtree.

2. **Keep the top k in a max-heap.** It sounds natural: we want the largest values, so use a max-heap.

   ```bash
   python3 heap.py --topk-heap max
   ```

   Expected output (real run):

   ```text
   stream: [637, 261, 759, 367, 814, 707, 965, 861, 757, 667, 944, 542, 29, 860, 476, 794, 965, 255, 664, 53]
   top-5 with a min-heap (correct): [965, 965, 944, 861, 860]
   top-5 with a max-heap (bug):     [367, 261, 255, 53, 29]
   heapq.nlargest(5):               [965, 965, 944, 861, 860]
   ```

   When the heap is full, you must evict the weakest of the top k. A max-heap gives you cheap access to the strongest, so it evicts the best item each time and returns the 5 **smallest** values. Rule: for the k largest, use a min-heap of size k; for the k smallest, use a max-heap of size k.

3. **Grow the stream.** Run the race with a larger stream and a larger k to see the O(n log k) cost.

   ```bash
   python3 heap.py --n 400000 --k 1000
   ```

   Expected output (real run, abridged, machine-dependent):

   ```text
   Top-1000 of 400,000 numbers (times are machine-dependent):
   method                           time  same answer as sorted()
   size-k min-heap (ours)       114.7 ms  yes
   heapq.nlargest                36.5 ms  yes
   sort everything              180.1 ms  yes
   full heap of n, pop k        307.5 ms  yes
   memory: the size-k heap holds 1000 items; the full heap holds 400,000
   ```

   The input doubled, but the heap time grew by about 3.4×, while sorting grew by about 2.3×. Each heap operation now walks about log₂ 1,000 ≈ 10 levels instead of about 3, and more items beat the root and enter the heap. The heap's lead shrinks as k grows. When k gets close to n, sorting everything wins.

## Questions

1. In the drawn heap, where can the second-smallest item be? Where can the largest item be?
2. Why does `pop` move the **last** leaf to the root, rather than promoting a child?
3. Heapify sifts down starting at index `n // 2 - 1`. Why not start at `n - 1`?
4. How would you build a max-heap from this `MinHeap` class without changing its code?
5. You must find the median of a stream at any time. Which two heaps would you keep, and what invariant links them?

## Solution notes

1. The second-smallest is always a child of the root (index 1 or 2). The largest is always a leaf, because any node with a child has a smaller-or-equal value than that child.
2. Removing the last leaf keeps the tree complete, so the list has no holes and the index formulas still work. Promoting children would leave a gap somewhere in the middle of the list.
3. Indexes `n // 2` and above are leaves. A single node is already a valid heap, so sifting them down does nothing.
4. Push negated numbers and negate them again when you pop. For items that are not numbers, push `(-priority, item)` tuples or wrap items in a class with a reversed `__lt__`.
5. A max-heap for the lower half and a min-heap for the upper half. Keep their sizes equal or the max-heap one larger, and keep every value in the max-heap ≤ every value in the min-heap. The median is the max-heap root, or the average of both roots.
