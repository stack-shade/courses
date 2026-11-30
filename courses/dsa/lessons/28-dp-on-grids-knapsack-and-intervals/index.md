---
title: "DP on grids, knapsack and intervals"
slug: "28-dp-on-grids-knapsack-and-intervals"
number: 28
module: "dynamic-programming"
summary: "Count and price paths on grids, pack a 0/1 or unbounded knapsack, split ranges with interval DP, and shrink each table to one row."
objectives:
  - "Solve grid and knapsack problems"
  - "Optimise DP space with rolling rows and the right loop direction"
  - "Recognise interval DP and fill it by length"
prerequisites: ["26-dynamic-programming-fundamentals", "27-dp-on-sequences-and-strings"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), sections 14.2 (matrix-chain multiplication) and 15.2 (0-1 versus fractional knapsack)"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Richard Bellman, Dynamic Programming (Princeton University Press, 1957; reprinted 2010)"
    url: "https://press.princeton.edu/books/paperback/9780691146683/dynamic-programming"
  - title: "Python docs: functools.cache"
    url: "https://docs.python.org/3/library/functools.html#functools.cache"
---

## Why this matters

A warehouse robot starts in the top-left corner of a 20 × 20 grid of aisles and must reach the bottom-right corner, moving only right or down. How many routes are there? Exactly C(38, 19) = **35,345,263,800**. Listing them one by one at 10 million routes per second would take about an hour. A DP table answers it with 400 additions.

A delivery drone can carry 6 kg. You have parcels with different weights and delivery fees. Which parcels maximise the fees? With 40 parcels there are 2⁴⁰ ≈ 1.1 trillion subsets. A DP table over (parcel, capacity) has about 40 × 7 = 280 cells when weights are whole kilograms.

A data pipeline multiplies four matrices of shapes 10×20, 20×5, 5×30 and 30×4. Matrix multiplication is associative, so any bracketing gives the same result. But one order costs 3,700 scalar multiplications and the best costs 1,800. With 20 matrices there are over a billion bracketings.

These are the three most common state shapes after sequences: a **position on a grid**, an **item plus a remaining capacity**, and an **interval** `[i, j]`. This lesson builds each one with the four-part recipe from lesson 26, then shrinks its memory.

## Mental model

Every DP state answers "what is the best (or the count) for this smaller version of the problem?" What changes between problem families is the *shape* of "smaller".

```mermaid
flowchart TD
    P["What makes a subproblem smaller?"] --> G["Fewer rows and columns: grid"]
    P --> K["Fewer items and less capacity: knapsack"]
    P --> I["A shorter range i to j: interval"]
    G --> G2["dp[r][c] from up and left"]
    K --> K2["dp[i][c] from row i-1: skip or take"]
    I --> I2["dp[i][j] from every split point k"]
```

Notice the arrows on the right. They are the transitions, and they decide the fill order. Grid and knapsack cells read the previous row, so you fill row by row. Interval cells read *shorter* intervals, so you fill by length: all intervals of length 1, then 2, and so on.

## Grid paths

Problem: count the paths from the top-left to the bottom-right of an R × C grid, moving only right or down, avoiding blocked cells.

- **State:** `dp[r][c]` = number of paths from the start to cell (r, c).
- **Transition:** the last move into (r, c) came from above or from the left, so `dp[r][c] = dp[r-1][c] + dp[r][c-1]`. A blocked cell is 0.
- **Base cases:** `dp[0][0] = 1`. Cells outside the grid count as 0, so the top row and left column have one path each until a rock blocks them.
- **Answer:** `dp[R-1][C-1]`.

Here is the real table for a 3 × 4 grid with one rock at (1, 1).

```anim
{
  "type": "table",
  "title": "Grid paths around one rock",
  "columns": ["row", "c0", "c1", "c2", "c3"],
  "frames": [
    {"rows": [["r0", ".", ".", ".", "."], ["r1", ".", "#", ".", "."], ["r2", ".", ".", ".", "."]], "highlight": [[1, 2]], "caption": "A 3 by 4 grid. Move right or down only. # is a rock."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", ".", "#", ".", "."], ["r2", ".", ".", ".", "."]], "highlightRows": [0], "caption": "Row 0: one path to each cell, straight along the top."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "#", ".", "."], ["r2", ".", ".", ".", "."]], "highlight": [[1, 1]], "caption": "(1,0) = up 1 + left 0 = 1."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", ".", "."], ["r2", ".", ".", ".", "."]], "highlight": [[1, 2]], "caption": "The rock at (1,1): zero paths go through it."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, "."], ["r2", ".", ".", ".", "."]], "highlight": [[1, 3]], "caption": "(1,2) = up 1 + left 0 = 1."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, 2], ["r2", ".", ".", ".", "."]], "highlight": [[1, 4]], "caption": "(1,3) = up 1 + left 1 = 2."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, 2], ["r2", 1, ".", ".", "."]], "highlight": [[2, 1]], "caption": "(2,0) = up 1 + left 0 = 1."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, 2], ["r2", 1, 1, ".", "."]], "highlight": [[2, 2]], "caption": "(2,1) = up 0 + left 1 = 1."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, 2], ["r2", 1, 1, 2, "."]], "highlight": [[2, 3]], "caption": "(2,2) = up 1 + left 1 = 2."},
    {"rows": [["r0", 1, 1, 1, 1], ["r1", 1, "# 0", 1, 2], ["r2", 1, 1, 2, 4]], "highlight": [[2, 4]], "caption": "(2,3) = up 2 + left 2 = 4 paths to the goal."}
  ]
}
```

Notice the cell just right of the rock, (1, 2): it gets 1 from above and 0 from the rock, so only 1 path. The rock removes every route that would have passed through it, and the goal ends with 4 paths instead of the 10 an open 3 × 4 grid has.

```python
def grid_paths(grid: list[str]) -> int:
    """grid rows use '.' for open and '#' for blocked."""
    R, C = len(grid), len(grid[0])
    row = [0] * C               # one rolling row: row[c] = paths to (r, c)
    row[0] = 1 if grid[0][0] == "." else 0
    for r in range(R):
        for c in range(C):
            if grid[r][c] == "#":
                row[c] = 0
            elif c > 0:
                row[c] += row[c - 1]   # row[c] still holds 'up'; add 'left'
    return row[-1]

assert grid_paths(["....", ".#..", "...."]) == 4
assert grid_paths(["...", "...", "..."]) == 6        # C(4, 2)
assert grid_paths(["." * 20] * 20) == 35_345_263_800  # C(38, 19)
assert grid_paths(["#."]) == 0
```

Time O(R·C). Space O(C), because of a neat property: before the update, `row[c]` still holds the value from the row above, which is exactly the "up" term. Adding `row[c-1]`, already updated for this row, adds the "left" term.

The same grid shape answers many questions by changing the combine step: **minimum path cost** uses `cost[r][c] + min(up, left)`, **maximum collected value** uses `max`, and "can the robot reach the goal" uses `or`.

## 0/1 knapsack

Problem: n items, each with a weight and a value, and a bag with capacity W. Each item is taken whole or not at all. Maximise the total value without exceeding W.

- **State:** `dp[i][c]` = best value using only the first `i` items with capacity `c`.
- **Transition:** item `i` (weight `w`, value `v`) is either skipped or taken: `dp[i][c] = max(dp[i-1][c], dp[i-1][c-w] + v)`, where the second option exists only if `w <= c`.
- **Base cases:** `dp[0][c] = 0`. With no items, nothing is gained.
- **Answer:** `dp[n][W]`.

Both options read row `i - 1`. That is how the "0/1" rule enters the maths: once you take item `i`, you jump to a row that does not include it, so it cannot be taken twice.

```mermaid
flowchart TD
    C["dp[i][c]: item i, capacity c"] --> Q{"weight w fits in c?"}
    Q -->|no| S["skip: dp[i-1][c]"]
    Q -->|yes| B["best of two"]
    B --> S2["skip: dp[i-1][c]"]
    B --> T["take: dp[i-1][c-w] + v"]
```

Notice that both arrows land in row `i - 1`: straight up for skip, up and `w` columns to the left for take. So a row can be filled in any column order as long as the previous row is complete. That freedom disappears when you squeeze the table into one row, as the next section shows.

The same skeleton covers a surprising number of problems. **Subset sum** ("can some of these numbers add up to exactly T?") is knapsack with booleans: `can[i][c] = can[i-1][c] or can[i-1][c-w]`. **Partition into two equal halves** is subset sum with T = total / 2. **Counting the ways to hit a target** swaps `max` for `+`. Recognising the skeleton under the story is most of the work.

```python
def knapsack(items: list[tuple[str, int, int]], W: int) -> tuple[int, list[str]]:
    """items are (name, weight, value). Returns best value and chosen names."""
    n = len(items)
    dp = [[0] * (W + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        _, w, v = items[i - 1]
        for c in range(W + 1):
            dp[i][c] = dp[i - 1][c]                       # skip item i
            if w <= c and dp[i - 1][c - w] + v > dp[i][c]:
                dp[i][c] = dp[i - 1][c - w] + v           # take item i
    chosen, c = [], W
    for i in range(n, 0, -1):          # walk up: a changed value means "taken"
        if dp[i][c] != dp[i - 1][c]:
            chosen.append(items[i - 1][0])
            c -= items[i - 1][1]
    return dp[n][W], sorted(chosen)

parcels = [("A", 1, 1), ("B", 3, 7), ("C", 4, 9), ("D", 2, 3)]
assert knapsack(parcels, 6) == (12, ["C", "D"])
assert knapsack(parcels, 0) == (0, [])
assert knapsack([], 5) == (0, [])
```

Time O(n·W), space O(n·W). Note what W means here: the *numeric value* of the capacity, not its length in digits. Doubling the number of digits in W squares the work. That makes this algorithm **pseudo-polynomial**. It is why knapsack is still hard in general even though the table looks efficient: subset sum, a special case, is one of the NP-complete problems in CLRS chapter 34. When weights are small integers it is fast; when they are arbitrary large numbers, it is not.

### Greedy does not work here

Sorting by value per kilogram and taking the best first is the natural guess. CLRS shows it is correct for the *fractional* knapsack, where you may take part of an item, and wrong for 0/1. The worked example below shows a concrete case where greedy loses.

## Space optimisation: one row and the loop direction

Each knapsack row reads only the row above. So keep one array `dp[c]` and update it in place for each item. The catch is direction.

If you loop `c` from small to large, then `dp[c - w]` has *already* been updated for the current item when you read it. Taking the item "again" on top of itself becomes possible: you have turned 0/1 knapsack into unbounded knapsack by accident. Looping `c` from **large to small** reads `dp[c - w]` before it changes, so it still holds the previous row.

The animation adds the last item, D (weight 2, value 3), to the one-row table that already holds items A, B and C.

```anim
{
  "type": "array",
  "title": "One row, right to left: adding item D",
  "frames": [
    {"values": [0, 1, 1, 7, 9, 10, 10], "caption": "dp after items A, B, C. Now add item D: weight 2, value 3."},
    {"values": [0, 1, 1, 7, 9, 10, 12], "pointers": {"c": 6, "c-w": 4}, "highlight": [6], "caption": "c = 6: max(10, dp[4] + 3 = 12) -> take D."},
    {"values": [0, 1, 1, 7, 9, 10, 12], "pointers": {"c": 5, "c-w": 3}, "highlight": [5], "caption": "c = 5: max(10, dp[3] + 3 = 10) -> keep 10."},
    {"values": [0, 1, 1, 7, 9, 10, 12], "pointers": {"c": 4, "c-w": 2}, "highlight": [4], "caption": "c = 4: max(9, dp[2] + 3 = 4) -> keep 9."},
    {"values": [0, 1, 1, 7, 9, 10, 12], "pointers": {"c": 3, "c-w": 1}, "highlight": [3], "caption": "c = 3: max(7, dp[1] + 3 = 4) -> keep 7."},
    {"values": [0, 1, 3, 7, 9, 10, 12], "pointers": {"c": 2, "c-w": 0}, "highlight": [2], "caption": "c = 2: max(1, dp[0] + 3 = 3) -> take D."},
    {"values": [0, 1, 3, 7, 9, 10, 12], "done": [6], "muted": [0, 1], "caption": "Capacities below 2 cannot fit D and stay as they were. Answer dp[6] = 12."}
  ]
}
```

Notice that every read at `c - w` is to the left of the pointer `c`, in a cell not yet touched for item D. At c = 6 the read is `dp[4] = 9`, still the old value, so D is counted once: 9 + 3 = 12.

```python
def knapsack_1d(items: list[tuple[int, int]], W: int) -> int:
    dp = [0] * (W + 1)
    for w, v in items:
        for c in range(W, w - 1, -1):     # right to left: each item once
            dp[c] = max(dp[c], dp[c - w] + v)
    return dp[W]

def unbounded_1d(items: list[tuple[int, int]], W: int) -> int:
    dp = [0] * (W + 1)
    for w, v in items:
        for c in range(w, W + 1):         # left to right: reuse allowed
            dp[c] = max(dp[c], dp[c - w] + v)
    return dp[W]

pairs = [(1, 1), (3, 7), (4, 9), (2, 3)]
assert knapsack_1d(pairs, 6) == 12
assert unbounded_1d(pairs, 6) == 14       # B twice: 7 + 7
assert unbounded_1d([(2, 3)], 7) == 9     # three copies, weight 6
```

Both run in O(n·W) time and O(W) space. The *only* difference between 0/1 and unbounded knapsack in one row is the loop direction. Lesson 26's coin change is an unbounded problem too: each coin can be reused, which is why its inner loop runs upward.

| State shape | Example | Cell reads | Fill order | Value-only space |
|---|---|---|---|---|
| Grid `dp[r][c]` | Paths, min path cost | up, left | rows top to bottom | O(C) |
| Item and capacity `dp[i][c]` | 0/1 knapsack, subset sum | row i−1 at c and c−w | items in order, c downward | O(W) |
| Capacity only `dp[c]` | Unbounded knapsack, coin change | dp[c−w] in the same pass | c upward | O(W) |
| Interval `dp[i][j]` | Matrix chain, merge costs | all shorter intervals inside | by increasing length | O(n²), rarely reducible |

## Interval DP

Some problems are about *ranges*: the best way to process items `i` to `j`. The last step splits the range at some point `k`, and the two sides are independent smaller ranges.

**Matrix-chain multiplication** is the CLRS example. Multiplying a p×q matrix by a q×r matrix costs p·q·r scalar multiplications. With matrices A (10×20), B (20×5), C (5×30) and D (30×4), the shapes are `d = [10, 20, 5, 30, 4]`.

- **State:** `cost[i][j]` = cheapest way to multiply matrices `i` to `j`.
- **Transition:** try every split `k` with `i <= k < j`: `cost[i][j] = min(cost[i][k] + cost[k+1][j] + d[i]·d[k+1]·d[j+1])`. The last term is the final multiplication of the two halves.
- **Base cases:** `cost[i][i] = 0`. A single matrix needs no work.
- **Answer:** `cost[0][n-1]`.

```mermaid
flowchart LR
    L1["length 1: cost 0"] --> L2["length 2: AB, BC, CD"]
    L2 --> L3["length 3: ABC, BCD"]
    L3 --> L4["length 4: ABCD"]
```

Notice that each interval needs only shorter intervals inside it, so filling by increasing length always has the inputs ready. Filling row by row, as in a grid, would read cells that are still empty.

```python
def matrix_chain(d: list[int]) -> tuple[int, str]:
    n = len(d) - 1                          # number of matrices
    cost = [[0] * n for _ in range(n)]
    split = [[0] * n for _ in range(n)]
    for length in range(2, n + 1):          # fill by interval length
        for i in range(n - length + 1):
            j = i + length - 1
            cost[i][j] = float("inf")
            for k in range(i, j):
                c = cost[i][k] + cost[k + 1][j] + d[i] * d[k + 1] * d[j + 1]
                if c < cost[i][j]:
                    cost[i][j], split[i][j] = c, k
    def paren(i: int, j: int) -> str:
        if i == j:
            return "ABCDEFGH"[i]
        k = split[i][j]
        return "(" + paren(i, k) + paren(k + 1, j) + ")"
    return cost[0][n - 1], paren(0, n - 1)

assert matrix_chain([10, 20, 5, 30, 4]) == (1800, "(A(B(CD)))")
assert matrix_chain([10, 30, 5, 60]) == (4500, "((AB)C)")
assert matrix_chain([7, 3]) == (0, "A")
```

Time O(n³): O(n²) intervals, each trying up to n splits. Space O(n²). The left-to-right bracketing ((AB)C)D costs 1,000 + 1,500 + 1,200 = 3,700, more than twice the optimum of 1,800.

Other interval problems with the same shape: the cheapest way to merge adjacent piles, the best order to cut a rod or stick at marked points, the longest palindromic subsequence, and optimal binary search trees (also in CLRS).

## Worked example

A drone can carry **6 kg**. Four parcels are waiting. Each has a weight and a delivery fee.

| Parcel | Weight (kg) | Fee | Fee per kg |
|---|---|---|---|
| A | 1 | 1 | 1.00 |
| B | 3 | 7 | 2.33 |
| C | 4 | 9 | 2.25 |
| D | 2 | 3 | 1.50 |

**Step 1: try greedy by fee per kg.** Take B (3 kg, fee 7). C would make 7 kg, too heavy. Take D (5 kg, fee 10). Take A (6 kg, fee 11). Greedy collects 11.

**Step 2: define the DP.** State `dp[i][c]` = best fee using the first `i` parcels with `c` kg of capacity. Transition: skip or take parcel `i`. Base row 0 is all zeros. Answer `dp[4][6]`. The table is 5 rows × 7 capacities.

**Step 3: fill the table.** Each frame below adds one parcel's row. Highlighted cells are where taking that parcel beats skipping it.

```anim
{
  "type": "table",
  "title": "0/1 knapsack, capacity 6",
  "columns": ["items", "0", "1", "2", "3", "4", "5", "6"],
  "frames": [
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", ".", ".", ".", ".", ".", ".", "."], ["+B 3/7", ".", ".", ".", ".", ".", ".", "."], ["+C 4/9", ".", ".", ".", ".", ".", ".", "."], ["+D 2/3", ".", ".", ".", ".", ".", ".", "."]], "highlightRows": [0], "caption": "Row 0: with no items every capacity is worth 0. Labels show weight/value."},
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", 0, 1, 1, 1, 1, 1, 1], ["+B 3/7", ".", ".", ".", ".", ".", ".", "."], ["+C 4/9", ".", ".", ".", ".", ".", ".", "."], ["+D 2/3", ".", ".", ".", ".", ".", ".", "."]], "highlight": [[1, 2], [1, 3], [1, 4], [1, 5], [1, 6], [1, 7]], "caption": "Item A (w 1, v 1): highlighted cells are better when A is taken."},
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", 0, 1, 1, 1, 1, 1, 1], ["+B 3/7", 0, 1, 1, 7, 8, 8, 8], ["+C 4/9", ".", ".", ".", ".", ".", ".", "."], ["+D 2/3", ".", ".", ".", ".", ".", ".", "."]], "highlight": [[2, 4], [2, 5], [2, 6], [2, 7]], "caption": "Item B (w 3, v 7): highlighted cells are better when B is taken."},
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", 0, 1, 1, 1, 1, 1, 1], ["+B 3/7", 0, 1, 1, 7, 8, 8, 8], ["+C 4/9", 0, 1, 1, 7, 9, 10, 10], ["+D 2/3", ".", ".", ".", ".", ".", ".", "."]], "highlight": [[3, 5], [3, 6], [3, 7]], "caption": "Item C (w 4, v 9): highlighted cells are better when C is taken."},
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", 0, 1, 1, 1, 1, 1, 1], ["+B 3/7", 0, 1, 1, 7, 8, 8, 8], ["+C 4/9", 0, 1, 1, 7, 9, 10, 10], ["+D 2/3", 0, 1, 3, 7, 9, 10, 12]], "highlight": [[4, 3], [4, 7]], "caption": "Item D (w 2, v 3): highlighted cells are better when D is taken."},
    {"rows": [["none", 0, 0, 0, 0, 0, 0, 0], ["+A 1/1", 0, 1, 1, 1, 1, 1, 1], ["+B 3/7", 0, 1, 1, 7, 8, 8, 8], ["+C 4/9", 0, 1, 1, 7, 9, 10, 10], ["+D 2/3", 0, 1, 3, 7, 9, 10, 12]], "highlight": [[4, 7], [3, 5], [2, 1], [1, 1], [0, 1]], "caption": "Best value 12. Walk up: a changed cell means the item was taken: C and D."}
  ]
}
```

**Step 4: read the rows.**

- Row A: any capacity of at least 1 kg is worth 1.
- Row B: from 3 kg the value jumps to 7, and at 4 kg to 8 (A + B).
- Row C: at 4 kg, C alone (9) beats A + B (8). At 5 kg, A + C = 10.
- Row D: at 2 kg, D alone (3) beats A (1). At 6 kg, `dp[3][4] + 3 = 9 + 3 = 12` beats the 10 from the row above.

**Step 5: trace back.** Start at `dp[4][6] = 12`. It differs from `dp[3][6] = 10`, so D was taken; move to capacity 6 − 2 = 4. `dp[3][4] = 9` differs from `dp[2][4] = 8`, so C was taken; move to capacity 0. The rest are 0. The drone carries **C and D: 6 kg, fee 12**, beating greedy's 11.

**Step 6: complexity.** 4 parcels × 7 capacities = 28 cells, each O(1): O(n·W) time. O(n·W) space with traceback; O(W) with one row if only the fee is needed. If weights were in grams (6,000 capacity units), the table would grow to 4 × 6,001 cells. Still fine here, but this is the pseudo-polynomial cost showing.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| 2D knapsack table | Traceback of chosen items | O(n·W) memory | You must list the items |
| 1D knapsack, right to left | O(W) memory | No traceback; direction is easy to get wrong | Only the best value is needed |
| Top-down knapsack with `@cache` on (i, c) | Visits only reachable capacities | Recursion depth n; hashing overhead | Weights are large and sparse, so few (i, c) pairs occur |
| Greedy by value per weight | O(n log n), no table | Wrong for 0/1; right only for fractional | Items can be split |
| Interval DP | Handles "best split" problems exactly | O(n³) time, O(n²) memory | n is up to a few hundred |

Failure modes:

- **Huge capacity.** W = 10⁹ makes the table impossible. Switch the state to `dp[i][value]` = lightest weight achieving that value if values are small, use meet-in-the-middle for n up to about 40, or accept an approximation.
- **Wrong loop direction.** A forward loop in 1D 0/1 knapsack silently allows reuse. Results are too large and only on some inputs, so tests with a single item that fits twice catch it fast.
- **Interval fill by row.** Filling `dp[i][j]` row by row reads `dp[k+1][j]` from a row not filled yet. Fill by length, or loop `i` downward and `j` upward.

## Common mistakes

- **Initialising blocked or impossible cells as 1 or 0 inconsistently:** a rock in the top row must stop every cell to its right. Compute the edges with the same transition as the interior, treating outside cells as 0.
- **Looping capacity upward in 1D 0/1 knapsack:** an item gets reused. Loop from W down to w.
- **Mixing up 0/1 and unbounded:** coin change and "items in unlimited supply" need the upward loop; "each item once" needs the downward loop.
- **Calling knapsack polynomial:** O(n·W) depends on the size of W, not the input length. Say "pseudo-polynomial" and mention the limits.
- **Tracing back from a 1D table:** the history is gone. Keep the 2D table, or a separate `taken[i][c]` bit table, if you need the items.
- **Forgetting the split cost in interval DP:** `cost[i][k] + cost[k+1][j]` without the cost of combining the two halves gives 0 everywhere.

## In an interview

Grid DP shows up as "unique paths", "minimum path sum" or "maximum gold collected". Knapsack shows up disguised: "can this array be split into two equal sums" (subset sum), "fewest coins", "number of ways to reach a target with +/− signs". Interval DP shows up as "burst", "merge", "cut" or "palindrome" problems on a range.

A strong answer names the state shape, states the transition, and gives the fill order explicitly: row by row, capacity downward, or by length. Then it gives time as states × work per state and offers the one-row version.

Likely follow-ups:

- **"Can you do it in O(W) space?"** Yes: one row, capacity loop from W down to each item's weight, so each item is used once.
- **"What if each item is available in unlimited supply?"** Same one-row code with the capacity loop running upward.
- **"Is knapsack polynomial?"** Pseudo-polynomial: O(n·W) in the numeric value of W. The decision version is NP-complete, so no known algorithm is polynomial in the number of input bits.

## Practice

1. A cleaning robot crosses a 3 × 3 floor from the top-left to the bottom-right, moving right or down. Each tile has a dirt cost: `[[2, 1, 4], [3, 8, 1], [5, 2, 1]]`. What is the cheapest total cost, including the start and end tiles, and which path achieves it?

> [!TIP]
> **Answer:** 9, along 2 → 1 → 4 → 1 → 1 (right, right, down, down). The table is `[[2, 3, 7], [5, 11, 8], [10, 12, 9]]`, using `cost[r][c] + min(up, left)`. Time O(R·C), space O(C) with one row.

2. A team has tasks lasting 3, 5, 9 and 11 hours. Can they be split between two people so that both work exactly the same number of hours?

> [!TIP]
> **Answer:** Yes. The total is 28, so each person needs 14. This is subset sum: a boolean 1D knapsack `can[c]` with capacity 14, looping c downward. 3 + 11 = 14 and 5 + 9 = 14. Time O(n·T) with T = 14, space O(T).

3. Three matrices have shapes 5×10, 10×3 and 3×12. What is the cheapest multiplication order and its cost?

> [!TIP]
> **Answer:** (AB)C costs 5·10·3 + 5·3·12 = 150 + 180 = 330. A(BC) costs 10·3·12 + 5·10·12 = 360 + 600 = 960. So (AB)C at 330. With `d = [5, 10, 3, 12]`, the interval DP gives `cost[0][2] = 330`.

## Recap

- Grid DP: `dp[r][c]` from up and left; blocked cells are 0; one row is enough.
- 0/1 knapsack: `dp[i][c] = max(skip, take)`, both reading row i−1; O(n·W) is pseudo-polynomial.
- One-row knapsack: loop capacity downward for 0/1, upward for unbounded.
- Greedy by value per weight is right only for the fractional knapsack.
- Interval DP: `dp[i][j]` tries every split k; fill by increasing length; O(n³).
- Trace back through the full table to list the chosen items or the bracketing.

## Further reading

- [Introduction to Algorithms (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): section 14.2 for matrix-chain multiplication, and the comparison of 0-1 and fractional knapsack in the greedy chapter.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): dynamic programming lectures covering subset sum, knapsack and pseudo-polynomial running time.
- [Bellman, Dynamic Programming (1957)](https://press.princeton.edu/books/paperback/9780691146683/dynamic-programming): the original treatment of multistage allocation problems, of which knapsack is an example.
- [Python docs: functools.cache](https://docs.python.org/3/library/functools.html#functools.cache): for top-down versions keyed by (item, capacity) or (i, j).
