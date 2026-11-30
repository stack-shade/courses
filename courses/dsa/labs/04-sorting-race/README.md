---
title: "Sorting race"
slug: "04-sorting-race"
number: 4
afterLesson: "10-sorting"
summary: "Implement five sorts, count comparisons and swaps, and race them on random, sorted and reversed data."
estimatedMinutes: 30
status: "review"
---

## Goal

"Quicksort is O(n log n)" and "insertion sort is O(n²)" are both true and both incomplete. The input shape changes the answer. Insertion sort is the fastest sort here on already-sorted data. Quicksort with a careless pivot is quadratic on the same data.

In this lab you race five sorts and count two things for each run:

- **comparisons**: how many times two elements were compared;
- **writes**: how many times an element was stored into the list (a swap counts as 2).

Counts are exact and the same on every machine. Times are a rough check that the counts matter.

| Sort | Best | Average | Worst | Stable | Extra memory |
|---|---|---|---|---|---|
| Insertion | n | n² | n² | yes | O(1) |
| Selection | n² | n² | n² | no | O(1) |
| Merge | n log n | n log n | n log n | yes | O(n) |
| Quick (random pivot) | n log n | n log n | n² (unlikely) | no | O(log n) expected stack |
| Heap | n log n | n log n | n log n | no | O(1) |

It follows [Sorting](../../lessons/10-sorting/index.md).

```mermaid
flowchart LR
    A["Seeded input"] --> B["Copy per sort"]
    B --> C["Sort with counters"]
    C --> D{"Equals sorted()?"}
    D -->|"yes"| E["Print counts and time"]
    D -->|"no"| F["Stop with an error"]
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/04-sorting-race
python3 sorts.py --test
```

Expected output:

```text
self-test passed: 5 sorts (6 quicksort variants) on 400 random lists match sorted(); insertion and merge are stable
```

The test runs every sort, and every pivot and partition combination of quicksort, on 400 random lists (some with many duplicates). It compares each result with Python's `sorted`. The race also asserts this on every run, so a wrong sort cannot win.

## Steps

1. **Run the race at n = 1,000.**

   ```bash
   python3 sorts.py
   ```

   Expected output (real run; counts are exact for seed 11, times are machine-dependent):

   ```text
   n = 1,000. Comparisons and writes are exact for this seed; times are machine-dependent.

   data        sort          comparisons        writes       time
   ----------- ----------- ------------- ------------- ----------
   random      insertion         242,096       242,106    35.9 ms
   random      selection         499,500         1,988    37.6 ms
   random      merge               8,715         9,976     2.5 ms
   random      quick*             17,369        22,012     3.8 ms
   random      heap               16,894        18,218     2.9 ms

   sorted      insertion             999           999     0.2 ms
   sorted      selection         499,500             0    37.2 ms
   sorted      merge               4,932         9,976     2.0 ms
   sorted      quick*             17,728        22,742     2.8 ms
   sorted      heap               17,583        19,416     3.0 ms

   reversed    insertion         499,500       500,499    60.5 ms
   reversed    selection         499,500         1,000    37.4 ms
   reversed    merge               5,044         9,976     2.0 ms
   reversed    quick*             17,673        24,272     3.3 ms
   reversed    heap               15,965        16,632     2.9 ms

   few-unique  insertion         204,186       204,187    30.4 ms
   few-unique  selection         499,500         1,606    38.5 ms
   few-unique  merge               8,222         9,976     2.1 ms
   few-unique  quick*              4,011         3,216     0.5 ms
   few-unique  heap               14,489        14,836     2.4 ms

   * quick = pivot random, partition three-way
   ```

   Check the numbers against the theory:

   - Selection sort always does n(n−1)/2 = 499,500 comparisons, whatever the input. It never writes more than 2(n−1), which is why it is used when writes are expensive.
   - Insertion sort on random data does about n²/4 ≈ 250,000 comparisons. On sorted data it does n − 1 = 999. On reversed data it hits the worst case, 499,500.
   - Merge sort does at most n log₂ n ≈ 10,000 comparisons, and the same number of writes for every input, about n log₂ n (9,976 here). On sorted input it compares less because one half runs out early.
   - Three-way quicksort is the fastest on few-unique data. With only 5 distinct values, each partition puts all copies of the pivot in their final place at once.

2. **Double n.** Watch which columns grow by 4× and which by a little over 2×.

   ```bash
   python3 sorts.py --n 2000 --data random
   ```

   Expected output (real run, machine-dependent times):

   ```text
   random      insertion       1,003,732     1,003,742   148.9 ms
   random      selection       1,999,000         3,988   152.8 ms
   random      merge              19,412        21,952     5.4 ms
   random      quick*             37,898        48,922     7.4 ms
   random      heap               37,722        40,264     6.2 ms
   ```

   Insertion and selection went from about 250,000 and 500,000 to about 1,000,000 and 2,000,000 comparisons, which is 4×. Merge, quick and heap grew by about 2.2×, which is the n log n signature. At n = 2,000 the quadratic sorts are already 20 to 30 times slower.

3. **Check stability.** A stable sort keeps records with equal keys in their original order. It matters when you sort by one field after another, for example by date and then by customer.

   ```bash
   python3 sorts.py --stability
   ```

   Expected output (real run):

   ```text
   Stability: sort records by number only. Letters show the original order.
     input       2a 1b 2c 1d 2e 1f
     insertion   1b 1d 1f 2a 2c 2e   stable
     selection   1b 1d 1f 2a 2e 2c   NOT stable
     merge       1b 1d 1f 2a 2c 2e   stable
     heap        1f 1b 1d 2c 2e 2a   NOT stable
   ```

   Selection sort swaps an element over a long distance, past equal keys. Merge sort stays stable because it takes from the left half when two keys are equal (`<=` in the merge step).

## Break it

1. **Use the last element as the pivot on sorted data.** This is the textbook quicksort with the Lomuto partition.

   ```bash
   python3 sorts.py --sorts quick,merge --pivot last --partition lomuto --data random --data sorted
   ```

   Expected output (real run, machine-dependent times):

   ```text
   data        sort          comparisons        writes       time
   ----------- ----------- ------------- ------------- ----------
   random      quick*             10,911        14,348     1.8 ms
   random      merge               8,715         9,976     2.2 ms

   sorted      quick*            499,500     1,002,996    74.8 ms
   sorted      merge               4,932         9,976     1.9 ms

   * quick = pivot last, partition lomuto
   ```

   On random data this quicksort is fine. On sorted data the last element is always the maximum, so each partition removes one element and quicksort becomes selection sort with extra writes: 499,500 comparisons. Sorted and nearly sorted input is common in real systems (log files, already-ordered IDs). This script uses an explicit stack. A recursive version would also crash with `RecursionError` at around n = 1,000, because the recursion depth equals n.

   Now fix only the pivot:

   ```bash
   python3 sorts.py --sorts quick --pivot median3 --partition lomuto --data sorted
   ```

   ```text
   sorted      quick*              9,520         9,920     1.5 ms
   ```

   Median-of-three picks the middle element on sorted data, which splits it in half.

2. **Sort many equal keys with a two-way partition.** A random pivot does not help here.

   ```bash
   python3 sorts.py --sorts quick,merge --partition lomuto --data all-equal
   ```

   Expected output (real run, machine-dependent times):

   ```text
   all-equal   quick*            499,500         3,996    35.4 ms
   all-equal   merge               4,932         9,976     2.1 ms

   * quick = pivot random, partition lomuto
   ```

   Lomuto sends every element equal to the pivot to one side. With all keys equal, every split is 0 and n − 1, so it is quadratic. Switch back to the default three-way partition:

   ```bash
   python3 sorts.py --sorts quick --partition three-way --data all-equal
   ```

   ```text
   all-equal   quick*              2,000             2     0.3 ms
   ```

   One partition pass groups all 1,000 equal keys in the middle, and both sides are empty. Done in 2,000 comparisons.

## Questions

1. Insertion sort did 999 comparisons on sorted data. Why exactly n − 1?
2. When would you pick selection sort despite its 499,500 comparisons?
3. Python's built-in `sorted` uses Timsort, a merge-based sort that detects runs that are already in order. Predict how it does on the "sorted" and "reversed" rows compared with this merge sort.
4. Merge sort wrote exactly 9,976 elements for every input kind. Explain why the input order does not change that number.
5. Break it 1 shows quicksort turning quadratic. Name two fixes, and say which one also fixes Break it 2.

## Solution notes

1. Each new element is compared with its left neighbour once, finds it is not larger, and stops. There are n − 1 elements after the first, so there are n − 1 comparisons.
2. When writing to memory is much more expensive than reading it, for example on flash storage with limited write cycles. Selection sort does at most n − 1 swaps. It is also simple enough to reason about in tiny embedded code.
3. Both should take about n comparisons. Timsort finds one ascending run in sorted data, and it reverses a strictly descending run in place before merging. This merge sort always splits down to single elements, so it does about n log₂ n / 2 comparisons on sorted data and still writes n log₂ n elements.
4. The split points depend only on n, not on the values. Every merge writes each element of its range exactly once, whatever the comparisons decide, so the total is fixed by n (about n log₂ n). Only the comparison count depends on the data.
5. A random pivot or a median-of-three pivot fixes sorted input. Neither fixes many equal keys with a two-way partition. A three-way partition fixes Break it 2, and with a random pivot it handles both.
