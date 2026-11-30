---
title: "Dynamic programming tables"
slug: "10-dp-table-builder"
number: 10
afterLesson: "27-dp-on-sequences-and-strings"
summary: "Fill and print the tables for LCS, edit distance and knapsack, and reconstruct each answer."
estimatedMinutes: 30
status: "review"
---

## Goal

A dynamic programming solution is a table plus a rule. Each cell answers a smaller version of the problem, and the rule fills a cell from cells that are already filled. The final answer sits in one corner. To get the actual solution (which letters, which edits, which items), you walk back from that corner and ask at each cell which neighbour it came from.

In this lab you print three tables, mark the walk-back path in each, and check every answer against a brute force:

| Problem | Cell `T[i][j]` means | Rule reads | Brute force |
|---|---|---|---|
| Longest common subsequence | LCS length of `a[:i]` and `b[:j]` | up, left, diagonal | try every subsequence |
| Edit distance | edits to turn `a[:i]` into `b[:j]` | up, left, diagonal | plain recursion |
| 0/1 knapsack | best value from the first `i` items within capacity `c` | up, up-left by item weight | try every subset |

Then you break the two things that make DP work: reusing answers (memoisation) and the fill order.

It follows [DP on sequences and strings](../../lessons/27-dp-on-sequences-and-strings/index.md).

```mermaid
flowchart LR
    A["Define T[i][j]"] --> B["Fill base row and column"]
    B --> C["Fill cells in dependency order"]
    C --> D["Read answer in corner"]
    D --> E["Walk back to reconstruct"]
```

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/dsa/labs/10-dp-table-builder
python3 dp.py --test
```

Expected output:

```text
self-test passed: 300 random cases; LCS vs subsequence brute force, edit distance vs plain recursion, knapsack vs all subsets; every reconstruction is checked
```

The test does more than compare numbers. It checks that the reconstructed LCS really is a subsequence of both strings, that applying the reconstructed edits to `a` produces `b`, and that the chosen knapsack items fit and add up to the reported value. A table can have the right number in the corner and still be walked back wrongly.

## Steps

1. **Print all three tables.**

   ```bash
   python3 dp.py
   ```

   Expected output (real run). `[x]` marks the cells on the walk-back path.

   ```text
   LCS of 'ABCBDAB' and 'BDCABA'.  T[i][j] = LCS length of a[:i], b[:j].  [x] = walk-back path
            -   B   D   C   A   B   A
       -   0   0   0   0   0   0   0
       A   0   0   0   0   1   1   1
       B   0  [1] [1]  1   1   2   2
       C   0   1   1  [2] [2]  2   2
       B   0   1   1   2   2  [3]  3
       D   0   1   2   2   2  [3]  3
       A   0   1   2   2   3   3  [4]
       B   0   1   2   2   3   4  [4]
   LCS length 4 : 'BCBA'   (brute force over subsequences says 4)
   ```

   Read the LCS table from the corner. At row B, column A (bottom-right), the letters differ, so the value 4 came from the larger neighbour: up. At row A, column A they match, so the walk goes diagonally and takes the letter A. Each diagonal step on a match adds one letter, and the path spells BCBA backwards. Other LCSs of length 4 exist (BDAB is one). Which one you get depends on how the walk breaks ties.

   ```text
   Edit distance 'SUNDAY' -> 'SATURDAY'.  T[i][j] = edits to turn a[:i] into b[:j]
            -   S   A   T   U   R   D   A   Y
       -  [0]  1   2   3   4   5   6   7   8
       S   1  [0] [1] [2]  3   4   5   6   7
       U   2   1   1   2  [2]  3   4   5   6
       N   3   2   2   2   3  [3]  4   5   6
       D   4   3   3   3   3   4  [3]  4   5
       A   5   4   3   4   4   4   4  [3]  4
       Y   6   5   4   4   5   5   5   4  [3]
   distance 3   (memoised recursion says 3)
   edits: insert A, insert T, replace N -> R
   ```

   The first row and column are the base cases: turning an empty string into `b[:j]` takes j inserts. On the path, a horizontal step is an insert, a vertical step is a delete, and a diagonal step is a keep (value unchanged) or a replace (value + 1). The two horizontal steps in row S are the two inserts.

   ```text
   0/1 knapsack, capacity 7.  T[i][c] = best value from the first i items within capacity c
   items: A(w=1,v=1), B(w=3,v=4), C(w=4,v=5), D(w=5,v=7)
            0   1   2   3   4   5   6   7
       -  [0]  0   0   0   0   0   0   0
       A  [0]  1   1   1   1   1   1   1
       B   0   1   1  [4]  5   5   5   5
       C   0   1   1   4   5   6   6  [9]
       D   0   1   1   4   5   7   8  [9]
   best value 9 with B + C (weight 7)   brute force over all 16 subsets says 9
   ```

   Walk up from the bottom-right. Row D has the same 9 as row C, so D was not taken. Row C changed from 5 to 9, so C was taken: jump left by C's weight (4) to column 3. Row B changed from 1 to 4 at column 3, so B was taken: jump to column 0. The greedy choice "best value per kg first" would pick D (1.4 per kg) and then only A, for a value of 8.

2. **Try your own strings.**

   ```bash
   python3 dp.py --only edit --a kitten --b sitting
   ```

   Expected output (real run):

   ```text
   Edit distance 'kitten' -> 'sitting'.  T[i][j] = edits to turn a[:i] into b[:j]
            -   s   i   t   t   i   n   g
       -  [0]  1   2   3   4   5   6   7
       k   1  [1]  2   3   4   5   6   7
       i   2   2  [1]  2   3   4   5   6
       t   3   3   2  [1]  2   3   4   5
       t   4   4   3   2  [1]  2   3   4
       e   5   5   4   3   2  [2]  3   4
       n   6   6   5   4   3   3  [2] [3]
   distance 3   (memoised recursion says 3)
   edits: replace k -> s, replace e -> i, insert g
   ```

   The table is (len(a) + 1) × (len(b) + 1) cells and each cell takes constant work, so the cost is O(n·m) time. Keeping only the previous row cuts memory to O(m), but you then lose the walk-back.

3. **Use your own knapsack items.** Items are `name:weight:value`, separated by commas.

   ```bash
   python3 dp.py --only knapsack --items A:2:3,B:3:4,C:4:5 --capacity 9
   ```

   Expected output (real run):

   ```text
   0/1 knapsack, capacity 9.  T[i][c] = best value from the first i items within capacity c
   items: A(w=2,v=3), B(w=3,v=4), C(w=4,v=5)
            0   1   2   3   4   5   6   7   8   9
       -  [0]  0   0   0   0   0   0   0   0   0
       A   0   0  [3]  3   3   3   3   3   3   3
       B   0   0   3   4   4  [7]  7   7   7   7
       C   0   0   3   4   5   7   8   9   9 [12]
   best value 12 with A + B + C (weight 9)   brute force over all 8 subsets says 12
   ```

   The table has (items + 1) × (capacity + 1) cells. That is why knapsack is called **pseudo-polynomial**: the cost grows with the numeric value of the capacity, not with the number of digits used to write it.

## Break it

1. **Remove the memo.** The plain recursion for edit distance computes the same subproblems again and again. The worst case is two strings with no letters in common, because every call then branches three ways.

   ```bash
   python3 dp.py --no-memo 9
   ```

   Expected output (real run; call counts are exact, times are machine-dependent):

   ```text
   Edit distance, worst case: the two strings share no letters (times are machine-dependent)
    len    naive calls   naive time     memo calls    memo time      same
   ---- -------------- ------------ -------------- ------------ ---------
      1              4       0.0 ms              4      0.00 ms       yes
      2             19       0.0 ms             13      0.01 ms       yes
      3             94       0.0 ms             28      0.01 ms       yes
      4            481       0.1 ms             49      0.02 ms       yes
      5          2,524       0.7 ms             76      0.03 ms       yes
      6         13,483       3.7 ms            109      0.06 ms       yes
      7         72,958      19.9 ms            148      0.07 ms       yes
      8        398,593     106.5 ms            193      0.10 ms       yes
      9      2,193,844     596.1 ms            244      0.12 ms       yes
   ```

   Each extra letter multiplies the naive call count by about 5.5. The memoised version makes two or three calls per table cell: at length 9 the table has (9 + 1)² = 100 cells, and it makes 244 calls. Same answer, 9,000 times fewer calls. At length 10 the naive version takes over 3 seconds on the test machine; at 20 it would not finish in your lifetime.

2. **Fill the one-row knapsack in the wrong direction.** A common memory saving keeps only one row, `best[c]`, and updates it in place for each item. The capacity loop must run from high to low.

   ```bash
   python3 dp.py --ascending --items A:2:3,B:3:4,C:4:5 --capacity 9
   ```

   Expected output (real run):

   ```text
   items: A(w=2,v=3), B(w=3,v=4), C(w=4,v=5)
    capacity        2-D table      1-D downwards  1-D upwards
           0                0                  0            0
           1                0                  0            0
           2                3                  3            3
           3                4                  4            4
           4                5                  5            6
           5                7                  7            7
           6                8                  8            9
           7                9                  9           10
           8                9                  9           12
           9               12                 12           13
   ```

   Upwards, `best[c - w]` has **already** been updated for the current item, so the item can be counted again. At capacity 8 the upward version takes A four times (4 × 3 = 12). That is the answer to the **unbounded** knapsack, where each item can be used any number of times. The same code with one loop reversed solves a different problem, and on the default items it differs only at capacity 2, which is easy to miss in a quick test.

## Questions

1. In the LCS table, why can a cell never be more than 1 larger than its upper-left diagonal neighbour?
2. Edit distance uses unit costs. How would the rule change if a replace cost 2 (so replace is never better than delete plus insert)? Which classic problem does that turn edit distance into?
3. Why does the knapsack walk-back decide "taken or not" by comparing `T[i][c]` with `T[i-1][c]`, rather than by looking at the item's value?
4. The naive edit-distance call count grows by about 5.5× per letter. Why is it not exactly 3×?
5. Knapsack with capacity 10⁹ and 100 items: is the table approach practical? What would you do instead?

## Solution notes

1. Adding one letter to each string can extend a common subsequence by at most that one matched pair. So `T[i][j] ≤ T[i-1][j-1] + 1`.
2. Replace the diagonal mismatch term `T[i-1][j-1] + 1` with `T[i-1][j-1] + 2`. Then the cheapest script only inserts and deletes, and the distance equals `len(a) + len(b) - 2 × LCS(a, b)`. It becomes the LCS problem.
3. If the value did not change, there is an optimal solution without item i (the row above already achieves it), so skipping it is safe. If it changed, item i must be in every optimal solution for that cell. Looking at values alone cannot tell you which cell you came from.
4. Each call branches three ways, but the branches shrink by different amounts: two of them shorten only one string. The calls form a tree whose size grows like (3 + 2√2)ⁿ ≈ 5.8ⁿ (the central Delannoy numbers), not like 3ⁿ.
5. No: 100 × 10⁹ cells. If values are small, flip the table: index by total value and store the minimum weight to reach it. Otherwise use branch and bound, or accept an approximation scheme that rounds the values. Meet in the middle (enumerate each half of the items) needs 2⁵⁰ subsets per half here, so it only helps up to about 40 items.
