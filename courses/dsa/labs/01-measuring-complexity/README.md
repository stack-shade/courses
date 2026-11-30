---
title: "Measuring complexity"
slug: "01-measuring-complexity"
number: 1
afterLesson: "02-big-o-and-complexity"
summary: "Time functions of different complexity on growing inputs and match the curves to their Big-O."
estimatedMinutes: 30
status: "review"
---

## Goal

Big-O tells you how running time grows when the input grows. You can check that claim with a stopwatch, but only if you measure the right thing. One timing tells you almost nothing. What tells you the class is the **ratio** between two timings when you double n:

| Class | Time ratio when n doubles |
|---|---|
| O(1) | 1 |
| O(log n) | a little above 1 (each doubling adds one step) |
| O(n) | 2 |
| O(n log n) | a little above 2 |
| O(n²) | 4 |

In this lab you time five functions with known classes, read their ratios, and then catch a function that looks linear but is quadratic. You will also see how bad measurement (one sample, tiny inputs) hides the real growth.

It follows [Big-O and complexity](../../lessons/02-big-o-and-complexity/index.md).

```mermaid
flowchart LR
    A["Pick n"] --> B["Build seeded input"]
    B --> C["Time best of 5 runs"]
    C --> D["Double n"]
    D --> B
    C --> E["Ratio t(2n) / t(n)"]
    E --> F["Guess the class"]
```

## Setup

You need Python 3.10 or newer. The lab uses the standard library only.

```bash
cd courses/dsa/labs/01-measuring-complexity
python3 --version
python3 complexity.py --test
```

Expected output:

```text
self-test passed: 300 random lists checked against sum, sorted, set, dict and bisect
```

The self-test checks every function against a trusted answer from the standard library (`sum`, `sorted`, `set`, `bisect`) on 300 random lists. Always do this first: a fast function that returns the wrong answer is not worth timing.

The script `complexity.py` uses a fixed seed (`--seed 42`), so the inputs are the same on every run. The timings are not. **All times in this lab are machine-dependent.** They come from one run on a shared Linux server with CPython 3.11. Your numbers will differ; the ratios should be close.

## Steps

1. **Time all five functions.** Each one runs on n = 1,000, 2,000, 4,000 and so on. The all-pairs check is slow, so it runs on 500 to 4,000 only.

   ```bash
   python3 complexity.py
   ```

   Expected output (real run, abridged, machine-dependent):

   ```text
   Timings are machine-dependent. Compare the ratio column, not the absolute times.
   seed=42  repeats=5  python=3.11.9

   O(1) first_item   expected class O(1), expected ratio per doubling 1.0
           n         time    ratio  growth (bar = log scale)
   ---------  -----------  -------  ------------------------------
       1,000      43.9 ns        -  #
       2,000      43.7 ns     0.99  #
   ...
      64,000      58.4 ns     0.93  ###
   median ratio of last 3 doublings: 0.93  ->  looks like O(1) or O(log n)

   O(log n) binary_search   expected class O(log n), expected ratio per doubling ~1.1
       1,000     885.0 ns        -  #
       2,000      1.19 us     1.34  ###
   ...
      64,000      1.68 us     1.08  #####
   median ratio of last 3 doublings: 1.08  ->  looks like O(1) or O(log n)

   O(n) total   expected class O(n), expected ratio per doubling 2.0
       1,000     31.17 us        -  #
       2,000     62.04 us     1.99  #####
       4,000    123.92 us     2.00  #########
       8,000    246.75 us     1.99  #############
   ...
   median ratio of last 3 doublings: 2.46  ->  looks like O(n) or O(n log n)

   O(n log n) merge_sort   expected class O(n log n), expected ratio per doubling ~2.1
       1,000      1.73 ms        -  #
       2,000      3.73 ms     2.16  #####
       4,000      8.11 ms     2.17  ##########
   ...
   median ratio of last 3 doublings: 2.43  ->  looks like O(n) or O(n log n)

   O(n^2) all_pairs   expected class O(n^2), expected ratio per doubling 4.0
         500      4.01 ms        -  #
       1,000     15.96 ms     3.98  #########
       2,000     65.90 ms     4.13  #################
       4,000    267.97 ms     4.07  #########################
   median ratio of last 3 doublings: 4.07  ->  looks like O(n^2)
   ```

   Read the ratio column first. The all-pairs check lands on 4.0 almost exactly. The linear sum sits on 2.0 for small n. O(1) hovers around 1. Binary search adds about 8% per doubling, which is one extra loop step out of about 12.

   The bar is on a log scale: each extra 4 characters means the time doubled. A steeper staircase means a faster-growing function.

2. **Notice where the clean ratios bend.** In step 1 the O(n) sum is 2.0 up to 8,000 and then drifts to 2.4 or more. The algorithm did not change. The list grew past the CPU's fast caches, so each element costs a little more. Big-O counts steps; real hardware does not charge the same price for every step. Run only that function a few times to see how stable the drift is:

   ```bash
   python3 complexity.py --only n
   ```

   You should see ratios close to 2 for small n and a noisier tail for large n. Do not read the class from one noisy row; the script prints the median of the last three ratios for that reason.

3. **Tell n log n from n.** The ratios for merge sort and the sum overlap at large n (both about 2.4). Look at the small-n rows instead: merge sort stays at 2.1 to 2.2 from the start, while the sum is 2.0. The extra log factor grows very slowly: log₂(2,000) / log₂(1,000) ≈ 1.10, so you expect a ratio of 2 × 1.10 = 2.2. Timing alone separates n from n log n only with careful measurement. Counting steps (as lab 4 does with comparisons) separates them cleanly.

4. **Look at constants.** Compare the absolute times at n = 4,000: the all-pairs check takes about 268 ms, merge sort 8 ms, the sum 0.12 ms. At n = 1,000, merge sort is already 50 times slower than the sum even though their classes differ only by a log factor. Big-O drops constants; your users do not.

## Break it

1. **Time one call, once.** Remove the best-of-5 and the loop that makes each sample at least 2 ms long.

   ```bash
   python3 complexity.py --only n --once
   ```

   Expected output (real run, machine-dependent):

   ```text
   O(n) total   expected class O(n), expected ratio per doubling 2.0
           n         time    ratio  growth (bar = log scale)
   ---------  -----------  -------  ------------------------------
       1,000     42.75 us        -  #
       2,000     57.58 us     1.35  ###
       4,000    124.53 us     2.16  #######
       8,000    256.71 us     2.06  ###########
      16,000    621.18 us     2.42  ################
      32,000      4.54 ms     7.31  ############################
      64,000      6.37 ms     1.40  ##############################
   ```

   A ratio of 7.31 followed by 1.40 is noise: the operating system paused the process, or memory was allocated, during one sample. A single sample is a measurement of everything else running on the machine too. Your bad row will be in a different place.

2. **Use inputs that are too small.**

   ```bash
   python3 complexity.py --only n --start 1 --doublings 6
   ```

   Expected output (real run, machine-dependent):

   ```text
           n         time    ratio  growth (bar = log scale)
   ---------  -----------  -------  ------------------------------
           1      91.0 ns        -  #
           2     109.8 ns     1.21  ##
           4     180.3 ns     1.64  #####
           8     305.5 ns     1.69  ########
          16     574.5 ns     1.88  ############
   ```

   For n = 1 to 4, the cost of calling the function is larger than the loop. The ratio starts near 1, so a linear function looks almost constant. Big-O is a statement about large n. Measure where the input is big enough for the loop to dominate.

3. **Hide a quadratic inside a linear loop.** Both functions remove duplicates and keep the first copy. One checks `x not in seen` on a set. The other checks `x not in out` on a list, and a list membership test scans the whole list.

   ```bash
   python3 complexity.py --hidden-quadratic
   ```

   Expected output (real run, abridged, machine-dependent):

   ```text
   dedupe_with_set   expected class O(n), expected ratio per doubling 2.0
       1,000     73.29 us        -  #
       2,000    162.51 us     2.22  ######
   ...
      16,000      2.79 ms     3.38  ######################
   median ratio of last 3 doublings: 2.46  ->  looks like O(n) or O(n log n)

   dedupe_with_list   expected class O(n^2), expected ratio per doubling 4.0
       1,000      3.47 ms        -  #
       2,000     15.97 ms     4.61  ##########
       4,000     64.24 ms     4.02  ##################
       8,000    264.22 ms     4.11  ##########################
      16,000      1.23 s      4.66  ###################################
   median ratio of last 3 doublings: 4.11  ->  looks like O(n^2)
   ```

   The code has one visible loop, yet the ratio is 4. At 16,000 items the list version is about 440 times slower. This bug is common in real code because `in` reads the same for a list and a set.

## Questions

1. Binary search on 64,000 items takes about 12 to 16 loop steps. Predict its ratio per doubling from that number, and compare with the table.
2. Why does the script make every sample at least 2 ms long before it trusts the timer?
3. The all-pairs check needs 268 ms at n = 4,000 on the test machine. Estimate the time at n = 64,000 without running it.
4. The sum's ratio drifts above 2 for large n. Is the function now worse than O(n)? How would you prove it either way?
5. Which other built-in operations look cheap but scan a whole list? Name two.

## Solution notes

1. Each doubling adds one step to roughly log₂ n ≈ 10 to 16 steps, so the ratio should be about 1 + 1/14 ≈ 1.07. The table shows 1.05 to 1.10, which matches. The first row (1.34) is noise from measuring a sub-microsecond call.
2. `time.perf_counter` has a finite resolution and every call has fixed overhead. If the measured interval is a few hundred nanoseconds, the overhead and jitter are a large fraction of it. Repeating the call until the sample is long dilutes both, and the best of several samples removes most interruptions.
3. 64,000 is 16 times 4,000, and quadratic time grows by 16² = 256. So about 0.268 s × 256 ≈ 69 s on that machine. That is why the script stops the quadratic function at 4,000.
4. No. The number of loop steps is still exactly n; the cost per step rose because the data outgrew the CPU caches. To prove it, count operations instead of timing them (add a counter in the loop) and check that the count doubles exactly.
5. `list.index`, `list.remove`, `list.count`, `x in some_list`, `list.insert(0, x)` and `list.pop(0)` all take time proportional to the list length. `str` concatenation in a loop can also copy the whole string each time.

The habit to keep: verify correctness first, double n, take the best of several runs, and read the ratio, not the raw time.
