---
title: "DP on grids, knapsack and intervals"
subtitle: "Module 6: Dynamic programming and beyond"
---

<!-- layout: title -->
# DP on grids, knapsack and intervals
Three state shapes: a position, an item with capacity, and a range.

???
After sequences, these are the three most common shapes of DP state. We will build each one with the same four-part recipe, then shrink its memory to a single row where we can.

---

<!-- layout: numbers -->
# Why enumeration fails
- **35,345,263,800** right-or-down routes across a 20 × 20 grid
- **2⁴⁰ ≈ 1.1 trillion** subsets of 40 parcels
- **Over 1 billion** bracketings of 20 matrices
- **400** additions solve the grid with DP

???
Each of these problems has a search space far too large to list. The DP tables are tiny by comparison: four hundred cells for the grid, items times capacity for the knapsack, and n squared intervals for the matrices.

---

<!-- layout: diagram -->
# Three shapes of "smaller"
```mermaid
flowchart TD
    P["Smaller subproblem"] --> G["Grid: fewer rows, columns"]
    P --> K["Knapsack: fewer items, less capacity"]
    P --> I["Interval: shorter range"]
    G --> G2["fill row by row"]
    K --> K2["fill item by item"]
    I --> I2["fill by length"]
```

???
The shape of the state decides the fill order. Grid and knapsack cells read the previous row, so you go row by row. Interval cells read shorter intervals, so you fill by length.

---

<!-- layout: bullets -->
# Grid paths: the recipe
- **State:** `dp[r][c]` = paths from start to (r, c)
- **Transition:** up + left; a rock is 0
- **Base:** `dp[0][0] = 1`, outside cells are 0
- **Answer:** the bottom-right cell

???
The last move into a cell came from above or from the left, so the counts add. A blocked cell holds zero, which removes every route through it. Swap the plus for a min and you get minimum path cost.

---

<!-- layout: anim -->
# Counting paths around a rock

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

The rock removes 6 of the 10 open-grid routes.

???
The top row has one path per cell. Each interior cell adds the cell above and the cell to its left. Next to the rock, a cell gets only one side. The goal ends with four paths, against ten in an open three by four grid.

---

<!-- layout: section -->
# 0/1 knapsack
Each item is taken whole, at most once.

???
Now the state is an item index and a remaining capacity. This shape covers subset sum, partition and many disguised interview problems.

---

<!-- layout: code -->
# Skip or take
```python
def knapsack(items, W):
    n = len(items)
    dp = [[0] * (W + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        w, v = items[i - 1]
        for c in range(W + 1):
            dp[i][c] = dp[i - 1][c]
            if w <= c:
                dp[i][c] = max(dp[i][c], dp[i - 1][c - w] + v)
    return dp[n][W]

assert knapsack([(1, 1), (3, 7), (4, 9), (2, 3)], 6) == 12
```

???
Both choices read row i minus one. That is how the at-most-once rule enters the maths: after taking item i you jump to a row that does not include it. Time and space are n times W.

---

<!-- layout: anim -->
# The drone's table, one parcel per row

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

Walk up from the corner: a changed value means the parcel was taken.

???
Row zero is all zeros. Each row adds one parcel and highlights the capacities where taking it wins. Parcel D lifts capacity six from ten to twelve. Walking up, D and C are the changed cells, so the drone carries C and D for a fee of twelve.

---

<!-- layout: compare -->
# Greedy versus DP for the drone
## Greedy by fee per kg
- B, then D, then A
- 6 kg, fee **11**
- Right only for fractional knapsack
## DP table
- C and D
- 6 kg, fee **12**
- Right for 0/1 knapsack

???
Greedy grabs B because it has the best fee per kilo, and then C no longer fits. The table considers every capacity, and finds that C with D uses the space better. Greedy is only correct when items can be split.

---

<!-- layout: anim -->
# One row, right to left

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

Every read at c − w is a cell not yet updated for D.

???
With one array, the loop direction matters. Going from high capacity to low, the cell at c minus w still holds the value from before item D. So D is counted at most once. Capacity six reads dp of four, nine, and becomes twelve.

---

<!-- layout: code -->
# 0/1 versus unbounded: only the direction changes
```python
def knapsack_1d(items, W):
    dp = [0] * (W + 1)
    for w, v in items:
        for c in range(W, w - 1, -1):  # each item once
            dp[c] = max(dp[c], dp[c - w] + v)
    return dp[W]

def unbounded_1d(items, W):
    dp = [0] * (W + 1)
    for w, v in items:
        for c in range(w, W + 1):      # reuse allowed
            dp[c] = max(dp[c], dp[c - w] + v)
    return dp[W]
```

???
Loop downward and each item is used at most once. Loop upward and the read sees this item's own update, so items can repeat. Coin change from lesson twenty-six is the upward kind.

---

<!-- layout: statement -->
# O(n·W) is pseudo-polynomial
The cost grows with the value of W, not with its number of digits.

???
Capacity six thousand means six thousand columns. Adding three digits to W multiplies the work by a thousand. Subset sum, a special case of knapsack, is NP-complete, so no known algorithm is polynomial in the input size.

---

<!-- layout: section -->
# Interval DP
The best way to handle items i to j.

???
The third shape is a range. The last step splits the range at some point k, and the two halves are independent.

---

<!-- layout: bullets -->
# Matrix-chain multiplication
- **State:** `cost[i][j]` for matrices i to j
- **Transition:** min over k of left + right + `d[i]·d[k+1]·d[j+1]`
- **Base:** a single matrix costs 0
- **Fill by length:** 2, then 3, then 4
- Shapes 10×20, 20×5, 5×30, 30×4: best **1,800**, left to right **3,700**

???
Each split costs the two halves plus the final multiplication that joins them. Each interval reads only shorter intervals, so we fill by length. For these four matrices the best bracketing costs eighteen hundred, less than half of the left to right order.

---

<!-- layout: quiz -->
# In one-row 0/1 knapsack, what goes wrong if c loops upward?
- Nothing; the direction does not matter
- Items can be taken more than once (correct)
- Small capacities are never filled
- The answer is always zero

???
Looping upward, dp of c minus w has already been updated for the current item, so you may take it again on top of itself. That is unbounded knapsack. For zero-one knapsack, loop downward.

---

<!-- layout: bullets -->
# Common mistakes
- Upward capacity loop in 0/1 knapsack
- Calling O(n·W) polynomial
- Tracing back from a one-row table
- Filling interval tables row by row
- Forgetting the join cost of a split

???
The loop direction is the classic bug, and it only shows up on some inputs. Test with a single item that could fit twice. For intervals, check that every cell you read is a shorter range that is already filled.

---

<!-- layout: recap -->
# Recap
- Grid: up + left, one rolling row
- 0/1 knapsack: skip or take from row i − 1
- One row: downward for 0/1, upward for unbounded
- Interval: split at every k, fill by length, O(n³)
- Keep the full table when you need the choices

???
Grids, knapsacks and intervals cover most DP problems you will meet after sequences. Next lesson steps away from tables to bit manipulation and maths: masks, modular arithmetic, primes and fast powers.
