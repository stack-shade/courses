---
title: "Binary search variants"
slug: "03-binary-search-variants"
number: 3
afterLesson: "09-binary-search"
summary: "Implement lower bound, upper bound and search on the answer, and fuzz them against a linear scan."
estimatedMinutes: 30
status: "review"
---

## Goal

Binary search is short to write and easy to get wrong. Most bugs live in three places: the starting range, the comparison, and how the range shrinks. A few hand-picked tests rarely catch them. A fuzzer does: it runs thousands of small random cases and compares each answer with a slow, obviously correct linear scan.

In this lab you will:

- count how many loop iterations binary search needs as n grows;
- trace `lower_bound` on a list with duplicates;
- use "search on the answer" to find the smallest ship capacity that meets a deadline;
- plant three classic bugs and let the fuzzer find the smallest input that breaks each one.

It follows [Binary search](../../lessons/09-binary-search/index.md).

| Function | Returns | Standard-library twin |
|---|---|---|
| `lower_bound(xs, t)` | first index with `xs[i] >= t` | `bisect.bisect_left` |
| `upper_bound(xs, t)` | first index with `xs[i] > t` | `bisect.bisect_right` |
| `min_capacity(w, d)` | smallest capacity that ships all `w` in `d` days | none; checked by trying every capacity |

```mermaid
flowchart TD
    A["lo = 0, hi = len"] --> B{"lo < hi?"}
    B -->|"no"| F["return lo"]
    B -->|"yes"| C["mid = (lo + hi) // 2"]
    C --> D{"xs[mid] < t?"}
    D -->|"yes"| E1["lo = mid + 1"]
    D -->|"no"| E2["hi = mid"]
    E1 --> B
    E2 --> B
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/03-binary-search-variants
python3 bsearch.py --test
```

Expected output:

```text
self-test passed: 20,000 lower/upper bound cases vs linear scan and bisect, 300 capacity cases vs linear search
```

The fuzzer uses short lists (0 to 12 items) with values 0 to 9, so duplicates, empty lists and targets outside the range all show up often. Small values are a feature: when a case fails, it is small enough to trace by hand. The seed is fixed (`--seed 3`), so every run checks the same cases.

## Steps

1. **Run the main demo.** It prints three things: iteration counts, two traces and the capacity table.

   ```bash
   python3 bsearch.py
   ```

   Expected output, first part (real run):

   ```text
   Loop iterations for lower_bound on sorted lists (target not present, worst case).
              n      binary  ceil(log2 n+1)       linear scan
   ------------  ----------  --------------  ----------------
             10           4               4                10
            100           7               7               100
          1,000          10              10             1,000
         10,000          14              14            10,000
        100,000          17              17           100,000
      1,000,000          20              20         1,000,000
   ```

   Each iteration halves the range, so a million items need 20 iterations. A linear scan may need a million. The binary column matches ⌈log₂(n + 1)⌉ exactly: there are n + 1 possible answers (0 to n), and each iteration cuts their number in half.

2. **Read the traces.** The list is `[1, 3, 3, 3, 5, 8, 9, 12]`, with three copies of 3.

   ```text
   Trace: lower_bound([1, 3, 3, 3, 5, 8, 9, 12], 3)
      lo  hi  mid  xs[mid]  decision         range
       0   8    4        5  xs[mid] >= t: hi=mid    1  3  3  3  5^ 8  9 12
       0   4    2        3  xs[mid] >= t: hi=mid    1  3  3^ 3  .. .. .. ..
       0   2    1        3  xs[mid] >= t: hi=mid    1  3^ .. .. .. .. .. ..
       0   1    0        1  xs[mid] < t: lo=mid+1   1^ .. .. .. .. .. .. ..
     answer: index 1 (bisect_left says 1)

   Trace: lower_bound([1, 3, 3, 3, 5, 8, 9, 12], 4)
      lo  hi  mid  xs[mid]  decision         range
       0   8    4        5  xs[mid] >= t: hi=mid    1  3  3  3  5^ 8  9 12
       0   4    2        3  xs[mid] < t: lo=mid+1   1  3  3^ 3  .. .. .. ..
       3   4    3        3  xs[mid] < t: lo=mid+1   .. .. .. 3^ .. .. .. ..
     answer: index 4 (bisect_left says 4)
   ```

   `^` marks `mid`, and `..` marks values already ruled out. When `xs[mid]` equals the target, the search does **not** stop. It sets `hi = mid` and keeps going left, which is how it finds the first copy. When the target is missing (4), the answer is the index where 4 would be inserted. Both facts follow from one invariant: everything left of `lo` is `< t`, and everything from `hi` on is `>= t`.

3. **Search on the answer.** The last table asks: what is the smallest daily capacity that ships 40 packages, in order, within `d` days? You cannot binary search a list here. You binary search the **capacity**, because the question "can capacity c finish in d days?" is monotone. If c works, every larger capacity works too.

   ```text
   Search on the answer: 40 packages, weights 1..50 (seeded), total 1077 kg, max 50 kg
     days     min cap   bin probes      linear tries
   ------  ----------  -----------  ----------------
        1        1077           10             1,028
        2         540           10               491
        5         224           10               175
       10         122           10                73
       20          69           10                20
       40          50           11                 1
   ```

   The search range is from 50 kg (the heaviest package must fit) to 1,077 kg (everything in one day). That is about 1,028 candidates, so binary search needs about 10 checks. Each check costs one O(n) pass over the packages, so the total is O(n log(range)).

## Break it

Each bug below is one character or one token away from the correct code. Run the fuzzer against each one.

1. **Start with `hi = len(xs) - 1`.**

   ```bash
   python3 bsearch.py --bug hi-len-minus-1
   ```

   Expected output (real run, abridged):

   ```text
   bug 'hi-len-minus-1': 3,587 of 20,000 fuzz cases fail

   smallest distinct failing cases:
     xs                                  t      got     want
     [0]                                 1        0        1
     [0]                                 2        0        1
   ```

   The answer can be `len(xs)` (the target is bigger than everything), but this range never contains it. Closed ranges `[lo, hi]` and half-open ranges `[lo, hi)` both work, but each needs its own matching loop condition and updates. Mixing them is the bug.

2. **Write `lo = mid` instead of `lo = mid + 1`.**

   ```bash
   python3 bsearch.py --bug lo-equals-mid
   ```

   Expected output (real run, abridged):

   ```text
   bug 'lo-equals-mid': 13,142 of 20,000 fuzz cases fail

   smallest distinct failing cases:
     xs                                  t      got     want
     [0]                                 1     loop        1
     [0]                                 2     loop        1
   ```

   With `lo = 0` and `hi = 1`, `mid` is 0. If the code sets `lo = mid`, the range never shrinks and the loop runs forever. The script's iteration counter stops it after 200 rounds and reports `loop`. Every branch must shrink the range by at least one.

3. **Compare with `<=` instead of `<`.**

   ```bash
   python3 bsearch.py --bug le-instead-of-lt
   ```

   Expected output (real run, abridged):

   ```text
   bug 'le-instead-of-lt': 7,091 of 20,000 fuzz cases fail

   smallest distinct failing cases:
     xs                                  t      got     want
     [0]                                 0        1        0
     [1]                                 1        1        0
   ```

   This bug does not crash. It quietly turns `lower_bound` into `upper_bound`, and the two agree whenever the target is not in the list. A test suite with only distinct values would miss it.

4. **Start the capacity search below its valid range.**

   ```bash
   python3 bsearch.py --bad-low 1
   ```

   Expected output (real run):

   ```text
   weights max 50 kg. Starting the search at lo = 1 instead.
     days        binary       correct  ok
        1          1077          1077  yes
        5           224           224  yes
       10           122           122  yes
       20            69            69  yes
       40            16            50  NO
   ```

   With 40 days, the search tries a capacity of 16 kg. The `days_needed` helper assumes every package fits, so it ships each one on its own day, counts 40 days and says "yes". The predicate is only correct for capacities of at least 50 kg. Search on the answer is only as correct as its predicate, over the whole range you search.

## Questions

1. Why does `lower_bound` return `len(xs)` and not `-1` when every value is smaller than the target?
2. How do you count how many times `t` appears in a sorted list using only the two bound functions? What is the cost?
3. Bug 3 passes every test where the list has no duplicates. Write one test of three numbers that catches it.
4. Name two other problems you can solve with search on the answer. What is the monotone yes/no question in each?
5. In step 3, one check costs 40 additions. Estimate the total work for 1,000,000 packages that weigh up to 1,000 kg each.

## Solution notes

1. `len(xs)` is the correct insertion point, so the result can be used directly with `xs.insert(i, t)` or as a slice bound. Returning −1 would need a special case in every caller.
2. `upper_bound(xs, t) - lower_bound(xs, t)`. Two searches, so O(log n), even if `t` appears a million times.
3. `xs = [5, 5, 5]`, `t = 5`. The correct answer is 0; the buggy version returns 3.
4. Integer square root (largest x with x² ≤ n). The minimum time for k workers to finish jobs (can they finish within T?). The largest minimum distance when placing k items in positions (can every gap be at least D?). In each case, if the answer works for some value, it works for every easier value.
5. The range is up to about 1,000 × 1,000,000 = 10⁹ kg, so about log₂(10⁹) ≈ 30 checks. Each check is a pass over 1,000,000 packages, so about 30 million steps. A linear search over capacities could need up to 10⁹ checks.
