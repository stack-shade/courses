---
title: "DP on sequences and strings"
slug: "27-dp-on-sequences-and-strings"
number: 27
module: "dynamic-programming"
summary: "Longest increasing subsequence in O(n²) and O(n log n), longest common subsequence and edit distance, with the tables that rebuild each answer."
objectives:
  - "Solve subsequence problems with prefix states"
  - "Compute edit distance with the Wagner–Fischer table"
  - "Reconstruct the answer from the table"
prerequisites: ["26-dynamic-programming-fundamentals", "09-binary-search"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), section 14.4: Longest common subsequence"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "Wagner and Fischer, The String-to-String Correction Problem, Journal of the ACM 21(1), 1974"
    url: "https://doi.org/10.1145/321796.321811"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python docs: bisect"
    url: "https://docs.python.org/3/library/bisect.html"
---

## Why this matters

A user types `flaw` into a search box. The catalogue has no such word, but it has `lawn`, `claw` and `flow`. Which ones should the "did you mean" list show? You need a number for how far apart two strings are.

A version control tool compares two versions of a 2,000-line file. It wants to show the fewest lines added and removed. That means finding the longest run of lines the two versions share in order.

A sensor log has 5,000 readings. You want the longest stretch of readings, not necessarily adjacent, that only goes up.

All three are questions about **subsequences**: elements taken in order, with gaps allowed. A sequence of n items has 2ⁿ subsequences. For n = 50 that is about 10¹⁵, and these inputs have thousands of items. Brute force is not an option.

Dynamic programming handles all three with the same trick: make the state a **prefix**. "The best answer using the first `i` items" (and, for two strings, "the first `j` items of the other"). There are only n + 1 prefixes of a sequence, so the table stays small: O(n) cells for one sequence, O(n·m) for two.

## Mental model

For two strings `a` and `b`, picture a grid. Row `i` stands for the prefix `a[:i]`, column `j` for `b[:j]`. Each cell holds the answer for that pair of prefixes. Row 0 and column 0 are empty prefixes, the base cases.

```mermaid
flowchart LR
    D["diagonal: dp[i-1][j-1]"] -->|"use both a[i-1] and b[j-1]"| C["cell dp[i][j]"]
    U["up: dp[i-1][j]"] -->|"drop a[i-1]"| C
    L["left: dp[i][j-1]"] -->|"drop b[j-1]"| C
```

Notice that each cell looks at exactly three neighbours, and each neighbour corresponds to one decision about the *last* characters. Either both last characters are used together (diagonal), or one of them is dropped (up or left). That is the whole transition for both the longest common subsequence and edit distance; only the scoring changes.

Because every arrow points from an earlier row or an earlier column, filling rows top to bottom and each row left to right always has the inputs ready. The answer sits in the bottom-right cell, and the path of decisions that produced it can be traced back from there.

## Longest increasing subsequence in O(n²)

Problem: given `nums`, find the length of the longest strictly increasing subsequence (LIS). For `[3, 1, 8, 2, 5, 9, 4, 7]` the answer is 4, for example `1, 2, 5, 9` or `1, 2, 4, 7`.

The recipe from lesson 26:

- **State:** `dp[i]` = length of the longest increasing subsequence that *ends exactly at* index `i`.
- **Transition:** `dp[i] = 1 + max(dp[j])` over all `j < i` with `nums[j] < nums[i]`, or 1 if there is no such `j`.
- **Base case:** every element alone is a run of length 1.
- **Answer:** `max(dp)`, not `dp[-1]`. The best run may end anywhere.

"Ends exactly at" is the key phrase. A state like "best LIS within the first `i` elements" is not enough, because to extend a run you must know its last value. Pinning the last element into the state gives you that fact for free.

```anim
{
  "type": "array",
  "title": "O(n^2) LIS: dp values for 3 1 8 2 5 9 4 7",
  "frames": [
    {"values": [3, 1, 8, 2, 5, 9, 4, 7], "caption": "Input. dp[i] will be the longest increasing run that ends at index i."},
    {"values": ["1", "-", "-", "-", "-", "-", "-", "-"], "pointers": {"i": 0}, "highlight": [0], "caption": "dp[0] = 1: nothing smaller than 3 comes before it."},
    {"values": ["1", "1", "-", "-", "-", "-", "-", "-"], "pointers": {"i": 1}, "highlight": [1], "caption": "dp[1] = 1: nothing smaller than 1 comes before it."},
    {"values": ["1", "1", "2", "-", "-", "-", "-", "-"], "pointers": {"i": 2, "j": 0}, "highlight": [2, 0], "caption": "dp[2] = 2: 8 extends the run ending at 3 (index 0)."},
    {"values": ["1", "1", "2", "2", "-", "-", "-", "-"], "pointers": {"i": 3, "j": 1}, "highlight": [3, 1], "caption": "dp[3] = 2: 2 extends the run ending at 1 (index 1)."},
    {"values": ["1", "1", "2", "2", "3", "-", "-", "-"], "pointers": {"i": 4, "j": 3}, "highlight": [4, 3], "caption": "dp[4] = 3: 5 extends the run ending at 2 (index 3)."},
    {"values": ["1", "1", "2", "2", "3", "4", "-", "-"], "pointers": {"i": 5, "j": 4}, "highlight": [5, 4], "caption": "dp[5] = 4: 9 extends the run ending at 5 (index 4)."},
    {"values": ["1", "1", "2", "2", "3", "4", "3", "-"], "pointers": {"i": 6, "j": 3}, "highlight": [6, 3], "caption": "dp[6] = 3: 4 extends the run ending at 2 (index 3)."},
    {"values": ["1", "1", "2", "2", "3", "4", "3", "4"], "pointers": {"i": 7, "j": 4}, "highlight": [7, 4], "caption": "dp[7] = 4: 7 extends the run ending at 5 (index 4)."},
    {"values": ["1", "1", "2", "2", "3", "4", "3", "4"], "done": [5, 7], "caption": "The answer is max(dp) = 4, not dp[-1]. Two runs reach length 4."}
  ]
}
```

Notice the last frame. `dp[7]` happens to be 4 here, but `dp[5]` is also 4, and in other inputs the last element can be small, with `dp[-1] = 1`. Always take the maximum.

```python
def lis_quadratic(nums: list[int]) -> list[int]:
    n = len(nums)
    if n == 0:
        return []
    dp = [1] * n            # dp[i] = LIS length ending at i
    parent = [-1] * n       # previous index in that LIS
    for i in range(n):
        for j in range(i):
            if nums[j] < nums[i] and dp[j] + 1 > dp[i]:
                dp[i], parent[i] = dp[j] + 1, j
    i = max(range(n), key=dp.__getitem__)   # answer location: max(dp)
    out = []
    while i != -1:                          # walk the parent links back
        out.append(nums[i])
        i = parent[i]
    return out[::-1]

assert lis_quadratic([3, 1, 8, 2, 5, 9, 4, 7]) == [1, 2, 5, 9]
assert lis_quadratic([5, 4, 3]) == [5]
assert lis_quadratic([]) == []
assert len(lis_quadratic([2, 2, 2])) == 1    # strictly increasing
```

Time O(n²): for n = 5,000 that is 12.5 million comparisons, which takes on the order of a second or more in Python (illustrative). Space O(n) for `dp` and `parent`. The `parent` array is the reconstruction: each index remembers which earlier index it extended.

## Longest increasing subsequence in O(n log n)

The quadratic DP asks, for each new element, "which earlier run can I extend?" and scans every earlier index. A smarter state answers that with one binary search.

Keep an array `tails`, where `tails[k]` is the *smallest possible last value* of any increasing subsequence of length `k + 1` seen so far. Two facts make it work:

1. `tails` is always strictly increasing. A run of length 3 ends with something larger than the end of its own first 2 elements, so the best length-3 tail is larger than the best length-2 tail.
2. For a new value `x`, the longest run it can extend is the longest one whose tail is less than `x`. Because `tails` is sorted, `bisect_left(tails, x)` finds the position `k` at once.

Then: if `k == len(tails)`, `x` extends the longest run, so append it. Otherwise `x` makes a run of length `k + 1` that ends lower than before, so overwrite `tails[k] = x`. A lower tail can only help later elements.

```mermaid
flowchart TD
    X["next value x"] --> B["k = bisect_left(tails, x)"]
    B --> Q{"k == len(tails)?"}
    Q -->|yes| A["append x: a longer run exists"]
    Q -->|no| R["tails[k] = x: same length, lower end"]
    A --> N["next value"]
    R --> N
```

The name **patience sorting** comes from a card game: you deal cards onto piles, each card going onto the leftmost pile whose top card is not smaller. The number of piles equals the LIS length, and the pile tops are exactly the `tails` array.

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

Notice the frame where 4 replaces 5. The array `1, 2, 4, 9` is *not* a subsequence of the input, because 4 comes after 9. That is fine: `tails` is a summary of the best tail per length, not an answer. Its length is the answer. To recover a real subsequence, store indices and a parent link at each step.

```python
from bisect import bisect_left

def lis_fast(nums: list[int]) -> list[int]:
    tails: list[int] = []       # tails[k] = smallest tail of a run of length k+1
    tail_idx: list[int] = []    # index in nums of that tail
    parent = [-1] * len(nums)
    for i, x in enumerate(nums):
        k = bisect_left(tails, x)     # strict: equal values do not extend
        if k == len(tails):
            tails.append(x)
            tail_idx.append(i)
        else:
            tails[k] = x
            tail_idx[k] = i
        parent[i] = tail_idx[k - 1] if k > 0 else -1
    out, i = [], tail_idx[-1] if tail_idx else -1
    while i != -1:
        out.append(nums[i])
        i = parent[i]
    return out[::-1]

assert lis_fast([3, 1, 8, 2, 5, 9, 4, 7]) == [1, 2, 4, 7]
assert lis_fast([2, 2, 2]) == [2]
assert lis_fast([]) == []

import random
for _ in range(300):                 # agrees with the O(n^2) version on length
    arr = [random.randint(0, 9) for _ in range(random.randint(0, 12))]
    best = [1] * len(arr)
    for i in range(len(arr)):
        for j in range(i):
            if arr[j] < arr[i]:
                best[i] = max(best[i], best[j] + 1)
    assert len(lis_fast(arr)) == max(best, default=0)
```

Time O(n log n): n binary searches over an array of at most n items. For n = 5,000 that is roughly 5,000 × 13 ≈ 65,000 steps instead of 12.5 million. Space O(n).

For a non-decreasing subsequence (equal values allowed), use `bisect_right` instead, so an equal value goes after its twin and extends the run.

## Longest common subsequence

Problem: given strings `a` and `b`, find the longest sequence of characters that appears in both, in order, gaps allowed. For `CRANE` and `TRACE` it is `RAE`, length 3.

- **State:** `dp[i][j]` = LCS length of the prefixes `a[:i]` and `b[:j]`.
- **Transition:** if `a[i-1] == b[j-1]`, then `dp[i][j] = dp[i-1][j-1] + 1`: the shared last character joins the LCS of the shorter prefixes. Otherwise `dp[i][j] = max(dp[i-1][j], dp[i][j-1])`: at least one of the two last characters is not in the LCS, so drop one and keep the better result.
- **Base cases:** `dp[0][j] = dp[i][0] = 0`. An empty string shares nothing.
- **Answer:** `dp[m][n]`, the bottom-right cell.

CLRS proves the match case carefully: when the last characters are equal, some LCS uses both of them, so taking the diagonal is never a mistake.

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

Notice that the first row is filled cell by cell and later rows in one step each. The values only grow to the right and downwards, and they step up by 1 exactly at a match. The traceback in the last frame starts at the bottom-right, moves diagonally on a match, and otherwise moves towards the larger neighbour.

```python
def lcs(a: str, b: str) -> str:
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
    out, i, j = [], m, n
    while i and j:                      # trace back from the answer cell
        if a[i - 1] == b[j - 1]:
            out.append(a[i - 1]); i -= 1; j -= 1
        elif dp[i - 1][j] >= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return "".join(reversed(out))

assert lcs("CRANE", "TRACE") == "RAE"
assert lcs("", "ABC") == ""
assert lcs("ABCBDAB", "BDCABA") in {"BCBA", "BDAB", "BCAB"}
```

Time O(m·n), space O(m·n). For two files of 2,000 lines each that is 4 million cells: fine. For two 100,000-character strings it is 10¹⁰ cells, far too many, which is why real diff tools use smarter algorithms (case study 6 covers one).

If you only need the length, keep two rows, because row `i` reads only row `i - 1`:

```python
def lcs_length(a: str, b: str) -> int:
    if len(b) > len(a):
        a, b = b, a                    # keep the shorter string as the row
    prev = [0] * (len(b) + 1)
    for ch in a:
        cur = [0]
        for j, cb in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if ch == cb else max(prev[j], cur[j - 1]))
        prev = cur
    return prev[-1]

assert lcs_length("CRANE", "TRACE") == 3
assert lcs_length("ABCBDAB", "BDCABA") == 4
```

Space drops to O(min(m, n)). As in lesson 26, you lose the traceback. (Hirschberg's algorithm recovers the string in linear space with a divide-and-conquer trick; it is beyond this lesson.)

## Edit distance

The **edit distance** (Levenshtein distance) between two strings is the fewest single-character insertions, deletions and substitutions that turn one into the other. Wagner and Fischer published the table algorithm for it in the *Journal of the ACM* in 1974, and the table is often named after them.

- **State:** `dp[i][j]` = edit distance from `a[:i]` to `b[:j]`.
- **Transition:** if `a[i-1] == b[j-1]`, `dp[i][j] = dp[i-1][j-1]`: the last characters already agree, so they cost nothing. Otherwise take the cheapest of three edits, each costing 1:
  - delete `a[i-1]`: `1 + dp[i-1][j]` (up)
  - insert `b[j-1]`: `1 + dp[i][j-1]` (left)
  - substitute `a[i-1]` with `b[j-1]`: `1 + dp[i-1][j-1]` (diagonal)
- **Base cases:** `dp[i][0] = i` (delete everything), `dp[0][j] = j` (insert everything).
- **Answer:** `dp[m][n]`.

```mermaid
flowchart TD
    S{"a[i-1] == b[j-1]?"} -->|yes| M["copy diagonal: free match"]
    S -->|no| E["1 + min of three"]
    E --> DEL["up: delete a[i-1]"]
    E --> INS["left: insert b[j-1]"]
    E --> SUB["diagonal: substitute"]
```

Notice how close this is to LCS. Same grid, same three neighbours, same base-case shape. LCS maximises shared characters; edit distance minimises edits. If only insertions and deletions were allowed (no substitution), the distance would be exactly `m + n − 2·LCS`.

### Variants you will meet

The same grid answers a family of related questions once you change the scoring:

- **Minimum deletions to make two strings equal:** m + n − 2·LCS, as noted above.
- **Shortest common supersequence** (the shortest string that contains both as subsequences): m + n − LCS. Walk the LCS traceback and emit unmatched characters from both strings.
- **Longest common substring** (contiguous): on a match `dp[i][j] = dp[i-1][j-1] + 1`, on a mismatch reset to 0, and the answer is the largest cell anywhere, not the corner.
- **Weighted edits:** a spell checker might charge less for substituting neighbouring keys. Replace the constant 1 with a cost function; the fill order and traceback do not change.

Each of these is a one-line change to the transition or the answer location. That is the payoff of writing the recipe down explicitly: you change one part and keep the rest.

| Problem | State | Transition | Time | Space (value only) |
|---|---|---|---|---|
| LIS, quadratic | `dp[i]`: best run ending at i | 1 + max over smaller earlier values | O(n²) | O(n) |
| LIS, patience | `tails[k]`: lowest tail of length k+1 | binary search, append or replace | O(n log n) | O(n) |
| LCS | `dp[i][j]` on two prefixes | diagonal + 1 on match, else max(up, left) | O(m·n) | O(min(m, n)) |
| Edit distance | `dp[i][j]` on two prefixes | diagonal on match, else 1 + min of three | O(m·n) | O(min(m, n)) |

## Worked example

Back to the search box. The user typed `flaw`. Let us compute the edit distance to `lawn` by hand, then rank a few candidates.

**Step 1: set up.** `a = "FLAW"` (rows), `b = "LAWN"` (columns). Row 0 is 0, 1, 2, 3, 4 (insert that many letters). Column 0 is 0, 1, 2, 3, 4 (delete that many letters).

**Step 2: row F.** `F` matches nothing in `LAWN`, so every cell is 1 + the minimum of its three neighbours: 1, 2, 3, 4. Turning `F` into `L` is one substitution; into `LA` it is a substitution plus an insertion, and so on.

**Step 3: rows L, A, W.** Now the diagonal matches start. `L` meets `L` at column 1, so `dp[2][1] = dp[1][0] = 1`: delete `F`, keep `L`. `A` meets `A` and `W` meets `W` on the same diagonal, each copying the 1 from up-left.

**Step 4: the answer cell.** `dp[4][4]`: `W` is not `N`, so it is 1 + min(up 3, left 1, diagonal 2) = 2. The left neighbour wins: insert `N`.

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

Notice the traceback path in the last frame. Reading it from the top-left: delete `F`, match `L`, `A` and `W`, insert `N`. Two edits.

**Step 5: code it with the operations.**

```python
def edit_ops(a: str, b: str) -> tuple[int, list[str]]:
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = 1 + min(dp[i - 1][j],      # delete
                                   dp[i][j - 1],      # insert
                                   dp[i - 1][j - 1])  # substitute
    ops, i, j = [], m, n
    while i or j:
        if i and j and a[i - 1] == b[j - 1]:
            i, j = i - 1, j - 1
        elif i and j and dp[i][j] == dp[i - 1][j - 1] + 1:
            ops.append(f"substitute {a[i - 1]}->{b[j - 1]}"); i, j = i - 1, j - 1
        elif i and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(f"delete {a[i - 1]}"); i -= 1
        else:
            ops.append(f"insert {b[j - 1]}"); j -= 1
    return dp[m][n], ops[::-1]

assert edit_ops("FLAW", "LAWN") == (2, ["delete F", "insert N"])
assert edit_ops("", "abc")[0] == 3
assert edit_ops("kitten", "sitting")[0] == 3

typed = "flaw"
words = ["lawn", "claw", "flow", "flaws", "fly"]
ranked = sorted(words, key=lambda w: (edit_ops(typed, w)[0], w))
assert [edit_ops(typed, w)[0] for w in ranked] == [1, 1, 1, 2, 2]
print(ranked)   # ['claw', 'flaws', 'flow', 'fly', 'lawn']
```

**Step 6: read the result.** `claw`, `flaws` and `flow` are one edit away; `fly` and `lawn` are two. A real speller would break the ties with word frequency or keyboard distance, but edit distance does the heavy filtering.

**Step 7: complexity.** Each comparison is O(m·n) time; for 4-letter words that is 16 cells. Checking a 100,000-word dictionary is 1.6 million cells per query, so real systems first narrow the candidates (for example with a trie, lesson 18, or by length) and run the DP only on the survivors. Space is O(m·n) with traceback, O(min(m, n)) for the value alone.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| LIS O(n²) DP | Simple; easy to adapt to weights or extra rules | Slow past about 10⁴ elements in Python | n is small or the transition is unusual |
| LIS patience sorting | O(n log n) | `tails` is not the answer; reconstruction needs indices | n is large and you need plain LIS length or one sequence |
| Full LCS or edit table | Traceback gives the actual alignment | O(m·n) memory | Strings are short to medium and you need the edits |
| Two-row table | O(min(m, n)) memory | No traceback | You only need the distance or length |
| Bounded edit distance | Only fill cells within k of the diagonal: O(k·n) | Only answers "is it at most k?" | Spell checking with a small threshold |

Failure modes:

- **Quadratic memory on long inputs.** Two 50,000-character strings need 2.5 billion cells. Python lists of ints would need tens of gigabytes. Switch to the value-only version, a banded table or a specialised diff algorithm.
- **Wrong notion of "increasing".** Strict and non-decreasing give different answers on repeated values. `bisect_left` gives strict; `bisect_right` gives non-decreasing.
- **Off-by-one between table and string indices.** Row `i` means "first `i` characters", so the character is `a[i-1]`. Mixing the two is the most common bug in these tables.

## Common mistakes

- **Returning `dp[-1]` for LIS:** the longest run can end anywhere, so the last cell may be 1. Return `max(dp)`.
- **Treating `tails` as the subsequence:** it can contain values in an order that never appears in the input. Use its length, or track indices and parents.
- **Using `a[i]` instead of `a[i-1]` in a prefix table:** you skip the first character and read past the end. Keep "row i = first i characters" in a comment above the loop.
- **Forgetting the base row and column in edit distance:** with zeros there, deleting a whole prefix looks free. Set `dp[i][0] = i` and `dp[0][j] = j`.
- **Shrinking to two rows and then trying to trace back:** the history is gone. Keep the full table, or store the choices separately, if you need the edits.
- **Confusing substring and subsequence:** a substring is contiguous, a subsequence is not. "Longest common substring" uses a different transition: reset to 0 on a mismatch.

## In an interview

You will see LIS ("longest chain of increasing values", "how many to remove so the rest is sorted"), LCS ("longest shared sequence", "minimum deletions to make two strings equal") and edit distance ("one edit away", "minimum operations to convert").

A strong answer names the prefix state out loud, states the three-neighbour transition, sets the base row and column, and points at the answer cell. Then it gives O(m·n) time and offers O(min(m, n)) space for the value only.

Likely follow-ups:

- **"Can LIS be faster than O(n²)?"** Yes: patience sorting with a `tails` array and binary search, O(n log n). Explain why `tails` stays sorted.
- **"How would you return the actual LCS or the list of edits?"** Keep the full table and walk back from the bottom-right corner, following the decision that produced each cell.
- **"What if substitutions cost 2?"** Change the diagonal term to `2 + dp[i-1][j-1]`. The structure is identical; only the costs change, which is what Wagner and Fischer's general formulation allows.

## Practice

1. A warehouse logs box heights as they pass a scanner: `[12, 8, 3, 6, 4, 9, 50, 20]`. What is the length of the longest strictly increasing subsequence? Show the `tails` array after each value.

> [!TIP]
> **Answer:** 4. tails: `[12]`, `[8]`, `[3]`, `[3, 6]`, `[3, 4]`, `[3, 4, 9]`, `[3, 4, 9, 50]`, `[3, 4, 9, 20]`. One real subsequence is 3, 4, 9, 20. Time O(n log n), space O(n).

2. Two engineers each wrote a list of build steps: `PLAN` and `PALM` (one letter per step). How many steps must be deleted in total, from either list, so both lists are identical? Use LCS.

> [!TIP]
> **Answer:** LCS(`PLAN`, `PALM`) has length 2 (for example `PL` or `PA`). Deletions = (4 − 2) + (4 − 2) = 4. In general the answer is m + n − 2·LCS. Time O(m·n), space O(min(m, n)) for the length.

3. A form auto-corrects day names. What is the edit distance from `tuesday` to `thursday`, and which edits achieve it?

> [!TIP]
> **Answer:** 2. Insert `h` after the `t`, then substitute `e` with `r`: t-h-u-r-s-d-a-y. The table is 8 × 9 cells including the empty prefixes; the answer is in the bottom-right corner. Time O(m·n).

## Recap

- Subsequence problems use prefix states: "the best for the first i items" or "for a[:i] and b[:j]".
- LIS: `dp[i]` = best run ending at i, answer `max(dp)`, O(n²).
- Patience sorting keeps the lowest tail per length; `bisect_left` makes LIS O(n log n), and `len(tails)` is the answer.
- LCS: diagonal + 1 on a match, else max of up and left; answer in the bottom-right cell.
- Edit distance (Wagner–Fischer): diagonal on a match, else 1 + min of delete, insert, substitute; base row and column count up from 0.
- Keep the full table to trace back the alignment; keep two rows for O(min(m, n)) space when you only need the number.

## Further reading

- [Introduction to Algorithms (CLRS), section 14.4](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the LCS proof of optimal substructure and the traceback procedure.
- [Wagner and Fischer, The String-to-String Correction Problem (JACM, 1974)](https://doi.org/10.1145/321796.321811): the original paper on the edit-distance table, with general operation costs.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures that solve LCS and LIS with prefix and suffix subproblems.
- [Python docs: bisect](https://docs.python.org/3/library/bisect.html): `bisect_left` and `bisect_right`, the binary searches behind O(n log n) LIS.
