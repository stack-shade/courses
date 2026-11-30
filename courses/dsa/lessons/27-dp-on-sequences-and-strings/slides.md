---
title: "DP on sequences and strings"
subtitle: "Module 6: Dynamic programming and beyond"
---

<!-- layout: title -->
# DP on sequences and strings
Longest increasing subsequence, longest common subsequence and edit distance.

???
This lesson applies the dynamic programming recipe to sequences and strings. Every problem here uses the same idea: make the state a prefix. We will also rebuild the actual answer from the table, not just its length.

---

<!-- layout: numbers -->
# Brute force is hopeless here
- **2ⁿ** subsequences of an n-item sequence
- **About 10¹⁵** for n = 50
- **n + 1** prefixes, which is all DP needs
- **O(n·m)** cells for two strings

???
A subsequence takes items in order with gaps allowed, so there are two to the n of them. Even fifty items is far too many to enumerate. But a sequence has only n plus one prefixes, and that is what we put in the state.

---

<!-- layout: diagram -->
# One cell, three neighbours
```mermaid
flowchart LR
    D["diagonal"] -->|"use both last chars"| C["dp[i][j]"]
    U["up"] -->|"drop a[i-1]"| C
    L["left"] -->|"drop b[j-1]"| C
```
Every arrow comes from an earlier row or column.

???
For two strings, row i is the first i characters of a and column j is the first j characters of b. Each cell decides what happens to the last characters: use both, or drop one. Filling row by row, left to right, always has the inputs ready.

---

<!-- layout: section -->
# Longest increasing subsequence
Two solutions: O(n²) and O(n log n).

???
We start with one sequence. The problem is to find the longest strictly increasing subsequence.

---

<!-- layout: bullets -->
# LIS in O(n²): the recipe
- **State:** `dp[i]` = best run ending exactly at i
- **Transition:** 1 + max `dp[j]` for earlier smaller values
- **Base:** every element alone has length 1
- **Answer:** `max(dp)`, not `dp[-1]`

???
Pinning the last element into the state is what lets us extend runs, because we know the value we must beat. The answer is the maximum over all cells, because the best run can end anywhere.

---

<!-- layout: anim -->
# Patience sorting: the tails array

```anim
{
  "type": "array",
  "title": "Patience sorting: the tails array for 3 1 8 2 5 9 4 7",
  "frames": [
    {"values": ["-", "-", "-", "-", "-", "-", "-", "-"], "caption": "tails[k] = smallest last value of any increasing run of length k+1. Empty."},
    {"values": ["3", "-", "-", "-", "-", "-", "-", "-"], "pointers": {"k": 0}, "highlight": [0], "caption": "3 is bigger than every tail: append. Length 1 run now exists."},
    {"values": ["1", "-", "-", "-", "-", "-", "-", "-"], "pointers": {"k": 0}, "highlight": [0], "caption": "1 replaces 3 at index 0: a length-1 run can now end lower."},
    {"values": ["1", "8", "-", "-", "-", "-", "-", "-"], "pointers": {"k": 1}, "highlight": [1], "caption": "8 is bigger than every tail: append. Length 2 run now exists."},
    {"values": ["1", "2", "-", "-", "-", "-", "-", "-"], "pointers": {"k": 1}, "highlight": [1], "caption": "2 replaces 8 at index 1: a length-2 run can now end lower."},
    {"values": ["1", "2", "5", "-", "-", "-", "-", "-"], "pointers": {"k": 2}, "highlight": [2], "caption": "5 is bigger than every tail: append. Length 3 run now exists."},
    {"values": ["1", "2", "5", "9", "-", "-", "-", "-"], "pointers": {"k": 3}, "highlight": [3], "caption": "9 is bigger than every tail: append. Length 4 run now exists."},
    {"values": ["1", "2", "4", "9", "-", "-", "-", "-"], "pointers": {"k": 2}, "highlight": [2], "caption": "4 replaces 5 at index 2: a length-3 run can now end lower."},
    {"values": ["1", "2", "4", "7", "-", "-", "-", "-"], "pointers": {"k": 3}, "highlight": [3], "caption": "7 replaces 9 at index 3: a length-4 run can now end lower."},
    {"values": ["1", "2", "4", "7", "-", "-", "-", "-"], "done": [0, 1, 2, 3], "caption": "Answer: len(tails) = 4. Tails 1 2 4 7 happen to be a real LIS here."}
  ]
}
```

`len(tails)` is the answer; `tails` itself may not be a subsequence.

???
tails of k is the smallest last value of any increasing run of length k plus one. Each value either extends the longest run, so we append, or lowers the tail of a shorter run, so we overwrite. When four replaces five, the array is no longer a real subsequence, but its length is still correct. The answer here is four.

---

<!-- layout: code -->
# LIS in O(n log n)
```python
from bisect import bisect_left

def lis_length(nums: list[int]) -> int:
    tails: list[int] = []
    for x in nums:
        k = bisect_left(tails, x)
        if k == len(tails):
            tails.append(x)
        else:
            tails[k] = x
    return len(tails)

assert lis_length([3, 1, 8, 2, 5, 9, 4, 7]) == 4
```

???
tails stays sorted, so a binary search finds where each value belongs. That is n searches of log n each. Use bisect right instead if equal values may extend a run.

---

<!-- layout: section -->
# Two strings
Longest common subsequence and edit distance.

???
Now the state has two indices, one prefix of each string, and the table is a grid. Both problems in this part share that grid and differ only in how a cell is scored.

---

<!-- layout: bullets -->
# LCS: the recipe
- **State:** LCS length of `a[:i]` and `b[:j]`
- **Match:** diagonal + 1
- **No match:** max of up and left
- **Base:** row 0 and column 0 are 0
- **Answer:** bottom-right cell

???
When the last characters match, some longest common subsequence uses both, so we take the diagonal plus one. Otherwise at least one of them is unused, so we drop one and keep the better result.

---

<!-- layout: anim -->
# Filling the LCS table for CRANE and TRACE

```anim
{
  "type": "table",
  "title": "LCS of CRANE and TRACE",
  "columns": ["", "-", "T", "R", "A", "C", "E"],
  "frames": [
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, ".", ".", ".", ".", "."], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlightRows": [0], "caption": "Row 0 and column 0 are 0: an empty string shares nothing."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, ".", ".", ".", "."], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[1, 2]], "caption": "C vs T: no match, take max of up and left = 0."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, ".", ".", "."], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[1, 3]], "caption": "C vs R: no match, take max of up and left = 0."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, ".", "."], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[1, 4]], "caption": "C vs A: no match, take max of up and left = 0."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, "."], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[1, 5]], "caption": "C vs C: match, so diagonal + 1 = 1."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, ".", ".", ".", ".", "."], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[1, 6]], "caption": "C vs E: no match, take max of up and left = 1."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, 0, 1, 1, 1, 1], ["A", 0, ".", ".", ".", ".", "."], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[2, 3]], "caption": "Row R: the R column matches, so diagonal + 1. Other cells copy the larger neighbour."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, 0, 1, 1, 1, 1], ["A", 0, 0, 1, 2, 2, 2], ["N", 0, ".", ".", ".", ".", "."], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [[3, 4]], "caption": "Row A: the A column matches, so diagonal + 1. Other cells copy the larger neighbour."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, 0, 1, 1, 1, 1], ["A", 0, 0, 1, 2, 2, 2], ["N", 0, 0, 1, 2, 2, 2], ["E", 0, ".", ".", ".", ".", "."]], "highlight": [], "caption": "Row N: no letter of TRACE is N, so every cell copies the larger neighbour."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, 0, 1, 1, 1, 1], ["A", 0, 0, 1, 2, 2, 2], ["N", 0, 0, 1, 2, 2, 2], ["E", 0, 0, 1, 2, 2, 3]], "highlight": [[5, 6]], "caption": "Row E: the E column matches, so diagonal + 1. Other cells copy the larger neighbour."},
    {"rows": [["-", 0, 0, 0, 0, 0, 0], ["C", 0, 0, 0, 0, 1, 1], ["R", 0, 0, 1, 1, 1, 1], ["A", 0, 0, 1, 2, 2, 2], ["N", 0, 0, 1, 2, 2, 2], ["E", 0, 0, 1, 2, 2, 3]], "highlight": [[5, 6], [3, 4], [2, 3]], "caption": "Bottom-right is 3. Walk back through the match cells: R, A, E."}
  ]
}
```

Values step up by one exactly at a match.

???
Row zero and column zero are zero. The first row fills cell by cell: C only matches C. Each later row adds one on its match and otherwise copies the larger neighbour. The bottom-right cell is three, and walking back through the match cells gives R, A, E.

---

<!-- layout: bullets -->
# Edit distance: the recipe
- **State:** edits to turn `a[:i]` into `b[:j]`
- **Match:** copy the diagonal, free
- **Else:** 1 + min of delete, insert, substitute
- **Base:** `dp[i][0] = i`, `dp[0][j] = j`
- Published as a table method by Wagner and Fischer, 1974

???
Same grid, same three neighbours as LCS, but now we minimise cost. Up is a delete, left is an insert and diagonal is a substitution. The base row and column count up, because turning a prefix into nothing costs one delete per character.

---

<!-- layout: anim -->
# Edit distance from FLAW to LAWN

```anim
{
  "type": "table",
  "title": "Edit distance from FLAW to LAWN",
  "columns": ["", "-", "L", "A", "W", "N"],
  "frames": [
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, ".", ".", ".", "."], ["L", 2, ".", ".", ".", "."], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlightRows": [0], "caption": "Base cases: turning a prefix into the empty string costs its length."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, ".", ".", "."], ["L", 2, ".", ".", ".", "."], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlight": [[1, 2]], "caption": "F to L: 1 + min(up 1, left 1, diag 0) = 1."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, ".", "."], ["L", 2, ".", ".", ".", "."], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlight": [[1, 3]], "caption": "F to LA: 1 + min(up 2, left 1, diag 1) = 2."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, "."], ["L", 2, ".", ".", ".", "."], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlight": [[1, 4]], "caption": "F to LAW: 1 + min(up 3, left 2, diag 2) = 3."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, 4], ["L", 2, ".", ".", ".", "."], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlight": [[1, 5]], "caption": "F to LAWN: 1 + min(up 4, left 3, diag 3) = 4."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, 4], ["L", 2, 1, 2, 3, 4], ["A", 3, ".", ".", ".", "."], ["W", 4, ".", ".", ".", "."]], "highlightRows": [2], "caption": "Row L filled. Each cell is the cheapest of delete, insert or substitute."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, 4], ["L", 2, 1, 2, 3, 4], ["A", 3, 2, 1, 2, 3], ["W", 4, ".", ".", ".", "."]], "highlightRows": [3], "caption": "Row A filled. Each cell is the cheapest of delete, insert or substitute."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, 4], ["L", 2, 1, 2, 3, 4], ["A", 3, 2, 1, 2, 3], ["W", 4, 3, 2, 1, 2]], "highlightRows": [4], "caption": "Row W filled. Each cell is the cheapest of delete, insert or substitute."},
    {"rows": [["-", 0, 1, 2, 3, 4], ["F", 1, 1, 2, 3, 4], ["L", 2, 1, 2, 3, 4], ["A", 3, 2, 1, 2, 3], ["W", 4, 3, 2, 1, 2]], "highlight": [[4, 5], [4, 4], [3, 3], [2, 2], [1, 1], [0, 1]], "caption": "Distance 2. The path back: insert N at the end, match W, A, L, delete F."}
  ]
}
```

Traceback: delete F, match L, A, W, insert N.

???
The base row and column count up from zero. The F row fills one cell at a time, each a substitution or insertion. The L, A and W rows find matches on one diagonal, each copying a one. The answer cell is two, reached by inserting N, and the path back shows the full edit script.

---

<!-- layout: code -->
# Two rows are enough for the value
```python
def lcs_length(a: str, b: str) -> int:
    if len(b) > len(a):
        a, b = b, a
    prev = [0] * (len(b) + 1)
    for ch in a:
        cur = [0]
        for j, cb in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if ch == cb
                       else max(prev[j], cur[j - 1]))
        prev = cur
    return prev[-1]
```

???
Row i reads only row i minus one, so two rows are enough. Space drops to the length of the shorter string. As always, the price is that you can no longer trace back the alignment.

---

<!-- layout: compare -->
# LCS versus edit distance
## LCS
- Maximise shared characters
- Match: diagonal + 1
- Else: max(up, left)
## Edit distance
- Minimise edits
- Match: diagonal, free
- Else: 1 + min of three

???
These are two views of one alignment grid. If only inserts and deletes were allowed, the edit distance would be m plus n minus twice the LCS. Substitution is what makes edit distance a separate problem.

---

<!-- layout: numbers -->
# Costs to quote
- **O(n²)** LIS by DP; **O(n log n)** with patience sorting
- **O(m·n)** time for LCS and edit distance
- **O(min(m, n))** space for the value only
- **4 million** cells for two 2,000-line files

???
These are the numbers to give in an interview. Two files of two thousand lines each is four million cells, which is fine. Two strings of a hundred thousand characters would be ten billion cells, which is where specialised diff algorithms come in.

---

<!-- layout: quiz -->
# For nums = [4, 1, 3], what is dp[-1] and what is the LIS length?
- dp[-1] = 1, LIS = 1
- dp[-1] = 2, LIS = 2 (correct)
- dp[-1] = 3, LIS = 3
- dp[-1] = 2, LIS = 3

???
dp of zero is one for four, dp of one is one for one, and dp of two is two, because three extends the run ending at one. The longest run is one then three, length two. Here dp of minus one happens to equal the maximum, but that is luck, not a rule.

---

<!-- layout: bullets -->
# Common mistakes
- Returning `dp[-1]` instead of `max(dp)` for LIS
- Treating `tails` as the subsequence itself
- Reading `a[i]` where the prefix table needs `a[i-1]`
- Zeros in the edit-distance base row and column
- Tracing back after shrinking to two rows

???
Most bugs here are index bugs. Row i means the first i characters, so the character you compare is at i minus one. And decide early whether you need the alignment, because the space optimisation throws it away.

---

<!-- layout: recap -->
# Recap
- Subsequence problems use **prefix states**
- LIS: best run ending at i, answer `max(dp)`
- Patience sorting: `bisect_left` on tails, O(n log n)
- LCS and edit distance share one three-neighbour grid
- Trace back from the bottom-right to rebuild the answer

???
Prefix states, three-neighbour grids and a traceback are the tools for strings. Next lesson moves to grids, knapsack and intervals, where the state is a position, a capacity, or a range.
