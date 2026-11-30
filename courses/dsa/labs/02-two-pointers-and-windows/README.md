---
title: "Two pointers and sliding windows"
slug: "02-two-pointers-and-windows"
number: 2
afterLesson: "07-sliding-window"
summary: "Solve pair, partition and window problems, and compare each with its brute force on large inputs."
estimatedMinutes: 30
status: "review"
---

## Goal

Two pointers and sliding windows turn many O(n²) "try every pair" or "try every subarray" searches into one O(n) pass. The trick works only when a property of the input lets you throw away candidates safely: the array is sorted, or every number is positive, or a window that is invalid stays invalid when it grows.

In this lab you run four patterns, check each against a brute force, and race them. Then you remove the property each pattern depends on and watch it give wrong answers.

| Problem | Pattern | Needs | Brute force |
|---|---|---|---|
| Pair with a given sum | Two pointers from both ends | Sorted input | All pairs, O(n²) |
| Three-way partition | Three pointers, one pass | Nothing | Sort, O(n log n) |
| Longest substring without repeats | Variable window | Shrink until valid again | Every start, O(n·k) |
| Shortest subarray with sum ≥ target | Variable window | All values positive | Every subarray, O(n²) |

It follows [Two pointers](../../lessons/06-two-pointers/index.md) and [Sliding window](../../lessons/07-sliding-window/index.md).

```mermaid
flowchart LR
    A["Grow: right += 1"] --> B{"Window valid?"}
    B -->|"yes"| C["Record answer"]
    C --> A
    B -->|"no"| D["Shrink: left += 1"]
    D --> B
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/02-two-pointers-and-windows
python3 windows.py --test
```

Expected output:

```text
self-test passed: 500 random cases per problem, each checked against brute force
```

The self-test builds 500 small random inputs per problem with a fixed seed and checks the fast answer against the brute-force answer. For the partition it checks that the output is a permutation of the input and that every `<` value comes before every `==` value, which comes before every `>` value.

## Steps

1. **Trace the two patterns on tiny inputs.**

   ```bash
   python3 windows.py --demo
   ```

   Expected output (real run):

   ```text
   Pair sum, target 14, on a sorted array [1, 2, 3, 4, 6, 8, 9]:
      lo  hi   sum   move
       0   6    10   lo += 1 (too small)
       1   6    11   lo += 1 (too small)
       2   6    12   lo += 1 (too small)
       3   6    13   lo += 1 (too small)
       4   6    15   hi -= 1 (too big)
       4   5    14   found

   Longest substring without repeats in 'abcabcbb':
     right ch  window      best
         0  a  [a].......     1
         1  b  [ab]......     2
         2  c  [abc].....     3
         3  a  .[bca]....     3
         4  b  ..[cab]...     3
         5  c  ...[abc]..     3
         6  b  .....[cb].     3
         7  b  .......[b]     3
   ```

   In the pair trace, each row removes one candidate. When the sum is 10 (too small), the value 1 cannot pair with anything: 9 is the largest partner and it is still not enough. So `lo` moves and never comes back. That argument needs sorted input.

   In the window trace, the brackets show the current window. At `right = 6` the new `b` repeats, so the left edge jumps two places, past the old `b`. Each index enters the window once and leaves once, so the total work is at most 2n.

2. **Race the patterns against brute force.**

   ```bash
   python3 windows.py
   ```

   Expected output (real run; step counts are exact, times are machine-dependent):

   ```text
   Race on n = 3,000 (seed 7). Steps are exact; times are machine-dependent.

   problem                fast steps  brute steps     ratio       fast      brute    agree
   -------------------- ------------ ------------ --------- ---------- ---------- --------
   pair sum (no pair)          2,999    4,498,500     1500x     0.68ms    464.2ms      yes
   longest distinct            5,987       21,409        4x     1.34ms      7.6ms      yes
   min window sum              5,705    4,501,500      789x     0.82ms    614.3ms      yes

   partition3 on 3,000 values in 0..2: 3,000 steps (one per element), partitioned=True
   ```

   The pair search uses a target that no pair can hit (odd target, all values even), which is the worst case for both versions. The brute force does n(n−1)/2 = 4,498,500 checks; the two pointers do n − 1 = 2,999.

   The "longest distinct" brute force is only 4 times slower in steps. Its inner loop stops at the first repeat, and with a 26-letter alphabet no window is longer than 26. So the brute force is O(n·26), not O(n²). Look at the shape of the input before you call a brute force hopeless.

3. **Double n and check the ratio.**

   ```bash
   python3 windows.py --n 6000
   ```

   Expected output (real run, machine-dependent times):

   ```text
   pair sum (no pair)          5,999   17,997,000     3000x     1.35ms   1881.1ms      yes
   longest distinct           11,990       41,758        3x     2.36ms     24.2ms      yes
   min window sum             11,411   18,003,000     1578x     1.55ms   2500.1ms      yes
   ```

   The fast steps doubled and the brute steps quadrupled, so the speed-up doubled from 1,500× to 3,000×. That is what O(n) against O(n²) means in practice: the gap grows with the input.

## Break it

1. **Run the pair search on unsorted input.**

   ```bash
   python3 windows.py --unsorted
   ```

   Expected output (real run):

   ```text
   two-pointer pair sum on UNSORTED input: 1,652 of 2,000 answers wrong (83%)
   Every miss is 'no pair' when a pair exists: the pointer moves throw away good candidates.
   ```

   The code still runs and still returns quickly. It never returns a wrong pair, because it checks the sum before it returns. It returns "no pair" when one exists. Silent misses like this are why the self-test compares with a brute force.

2. **Allow negative numbers in the minimum window.**

   ```bash
   python3 windows.py --negatives
   ```

   Expected output (real run):

   ```text
   min-length window with NEGATIVE numbers: 521 of 2,000 answers wrong (26%)
   example: xs=[-9, 2, 6] target=2  window says None, brute force says 1
   ```

   With only positive numbers, adding an element always raises the sum, and removing one always lowers it. So once the window reaches the target, growing it further cannot help. With −9 at the left edge, the sum of `[-9, 2, 6]` is −1, and the window never shrinks to find `[2]` or `[6]`. The window pattern needs a monotone condition. For arrays with negative values, use prefix sums with a monotonic deque instead.

3. **Shrink with `if` instead of `while`.**

   ```bash
   python3 windows.py --shrink-with-if
   ```

   Expected output (real run):

   ```text
   distinct window shrinking with `if`: 1,616 of 2,000 answers wrong (81%)
   example: s='acccd'  window says 3, brute force says 2
   ```

   With `if`, the left edge moves one step per new character. In `acccd`, after the third `c` the window still holds two copies of `c`, so the code counts an invalid window of length 3. The rule is: after you grow the window, shrink **until** it is valid again.

## Questions

1. Why can the pair search move `lo` forward when the sum is too small, and never move it back?
2. The window pattern for "longest substring without repeats" does at most 2n steps. Explain the bound in one sentence.
3. In step 2, how would you make the "longest distinct" brute force truly O(n²)? Change the input, not the code.
4. Three-way partition uses one pass and no extra list. Where would you use it inside another algorithm?
5. Break it 2 fails with negative values. Which problem from the prefix-sums lesson handles "subarray sum equals k" for any sign?

## Solution notes

1. The array is sorted, so `xs[hi]` is the largest value still in play. If `xs[lo] + xs[hi]` is below the target, `xs[lo]` plus any smaller partner is below it too. `xs[lo]` can never be part of an answer, so dropping it is safe.
2. Each index is added once by `right` and removed at most once by `left`, and both pointers only move forward, so the loop does at most 2n pointer moves.
3. Give it an input with no repeats at all, for example `"".join(chr(0x4E00 + i) for i in range(3000))`, a string of 3,000 different characters. Then every inner loop runs to the end, and the brute force does n(n+1)/2 steps.
4. Quicksort with many equal keys: partitioning into `<`, `==` and `>` stops equal keys from causing quadratic behaviour (lab 4 shows this failure). It is also the core of quickselect.
5. Prefix sums with a hash map: store how many times each prefix sum has appeared, and for each new prefix `p` add the count of `p − k`. It is O(n) and does not care about signs.
