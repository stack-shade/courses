---
title: "Backtracking"
slug: "25-backtracking"
number: 25
module: "graphs"
summary: "Choose, explore, undo: generate subsets, permutations and combinations, and prune whole branches of the search tree, as in N-Queens."
objectives:
  - "Write backtracking with a clean choose, explore, undo structure"
  - "Generate subsets (2^n), permutations (n!) and combinations (n choose k)"
  - "Prune the search space with constraints and bounds"
prerequisites: ["05-recursion", "21-graphs-bfs-and-dfs"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Knuth, The Art of Computer Programming, Volume 4 (combinatorial algorithms and backtrack programming)"
    url: "https://www-cs-faculty.stanford.edu/~knuth/taocp.html"
  - title: "OEIS A000170: number of ways of placing n non-attacking queens on an n × n board"
    url: "https://oeis.org/A000170"
  - title: "Python documentation: itertools (permutations, combinations, product)"
    url: "https://docs.python.org/3/library/itertools.html"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

Place 8 queens on a chessboard so that no two attack each other: no shared row, column or diagonal.

The most naive search picks any 8 of the 64 squares: 4,426,165,368 placements to test. Putting exactly one queen per row cuts that to 8⁸ = 16,777,216. One per row and one per column leaves the 8! = 40,320 permutations. Only 92 of them are solutions.

**Backtracking** does better than all three. It places queens one row at a time and abandons a partial board the moment two queens attack each other, without ever filling in the rest. On 8 × 8, the code in this lesson visits 2,057 partial boards in total, including the 92 complete solutions. That is about 1 in 20 of the 40,320 permutations, and the gap widens as n grows.

Some problems really do need exponential output. A set of 20 items has 2²⁰ = 1,048,576 subsets, and 10 items have 10! = 3,628,800 orderings. You cannot list them faster than their count. What you can do is generate them without duplicates, with O(n) extra memory, and skip every branch that cannot lead to a valid answer. That is the whole craft.

## Mental model

Every backtracking problem is a walk through a **decision tree**. Each level makes one choice: include this item or not, which number goes in position 3, which column gets the queen in row 2. A path from the root to a leaf is one complete candidate.

```mermaid
flowchart TD
    R["path = [ ]"] --> A["choose 1: [1]"]
    R --> B["choose 2: [2]"]
    R --> C["choose 3: [3]"]
    A --> AB["[1, 2]"]
    A --> AC["[1, 3]"]
    B --> BC["[2, 3]"]
    AB --> ABC["[1, 2, 3]"]
```

This is the tree for subsets of [1, 2, 3], where each node is a subset and each child adds a larger element. Notice that the tree has 8 nodes, one per subset, and nothing is generated twice, because each child only picks elements after the last one chosen.

You never build the tree in memory. You walk it depth first, like DFS in lesson 21, with one shared `path` that you modify on the way down and restore on the way back up:

```mermaid
flowchart LR
    S["state"] --> C["choose: path.append(x)"]
    C --> E["explore: recurse"]
    E --> U["undo: path.pop()"]
    U --> N{"more choices?"}
    N -->|"yes"| C
    N -->|"no"| B["return to parent"]
```

Notice the undo step. Without it, the choices from one branch leak into the next, which is the single most common backtracking bug.

The **pruning** idea sits on top. Before exploring a child, ask: can this partial path still lead to a valid answer? If not, skip the entire subtree below it.

## The template, and subsets

### The template

```python
# Pseudocode skeleton: is_complete, choices and is_valid are per-problem hooks.
def backtrack_template(state, path, results):
    if is_complete(state, path):
        results.append(list(path))       # copy: path keeps changing
        return
    for choice in choices(state, path):
        if not is_valid(state, path, choice):
            continue                     # prune this branch
        path.append(choice)              # choose
        backtrack_template(state, path, results)   # explore
        path.pop()                       # undo
```

The template is only a shape; the hooks `is_complete`, `choices` and `is_valid` differ per problem. Two rules hold every time: append a **copy** of `path` to the results, and undo exactly what you did, in reverse order.

### Designing the tree before the code

Most of the work in a backtracking problem is deciding what one level of the tree means. Three questions settle it.

**What does each level decide?** For subsets, one level can mean "the next element to add" (the loop form above) or "is element i in or out" (a binary tree). For N-Queens, one level is one row, so the row rule is satisfied by construction. A good level definition removes a whole class of invalid candidates for free.

**How big is the tree?** Estimate the branching factor b and depth d; the tree has up to about b^d leaves. Sudoku with 50 empty cells and up to 9 digits each is at most 9⁵⁰ leaves on paper, which looks hopeless, yet backtracking solves typical puzzles quickly because almost every branch dies within a few levels. The estimate tells you the worst case; pruning decides the real cost.

**Which choice should go first?** Try the most constrained decision first. In Sudoku, fill the empty cell with the fewest legal digits; a cell with one option costs nothing to branch on, and a cell with zero options proves the current branch dead immediately. Ordering does not change correctness, only how early dead branches are found.

When the answer is "the tree has 10¹² leaves and little can be pruned", backtracking is the wrong tool. Look for overlapping subproblems (dynamic programming), a greedy rule with a proof, or a smaller input.

### Subsets: 2^n of them

Every element is either in or out, so n elements give 2ⁿ subsets. The loop form records the current path at every node, then tries each later element as the next one.

```python
import itertools
import math

def subsets(nums):
    """All 2^n subsets. Time O(n * 2^n): 2^n results, each copied in O(n).
    Space O(n) for the recursion and path, plus the output."""
    out, path = [], []

    def bt(start):
        out.append(path[:])              # every node is a subset
        for i in range(start, len(nums)):
            path.append(nums[i])         # choose
            bt(i + 1)                    # explore only later elements
            path.pop()                   # undo

    bt(0)
    return out

assert subsets([1, 2, 3]) == [[], [1], [1, 2], [1, 2, 3], [1, 3], [2], [2, 3], [3]]
assert all(len(subsets(list(range(n)))) == 2 ** n for n in range(8))
```

Here is the `path` stack during that call, one frame per recorded subset:

```anim
{
  "type": "array",
  "title": "Choose, explore, undo: subsets of [1, 2, 3]",
  "caption": "The row is the path stack; _ marks an empty slot.",
  "frames": [
    {"values": ["_", "_", "_"], "caption": "Record the empty subset. path is empty; result has 1 subset."},
    {"values": ["1", "_", "_"], "caption": "Record {1}. Result now has 2 subsets.", "highlight": [0], "pointers": {"top": 0}},
    {"values": ["1", "2", "_"], "caption": "Record {1,2}. Result now has 3 subsets.", "highlight": [1], "pointers": {"top": 1}},
    {"values": ["1", "2", "3"], "caption": "Record {1,2,3}. Result now has 4 subsets.", "highlight": [2], "pointers": {"top": 2}},
    {"values": ["1", "3", "_"], "caption": "Undo 3, undo 2, choose 3: record {1,3}. Result now has 5 subsets.", "highlight": [1], "pointers": {"top": 1}},
    {"values": ["2", "_", "_"], "caption": "Undo 3, undo 1, choose 2: record {2}. Result now has 6 subsets.", "highlight": [0], "pointers": {"top": 0}},
    {"values": ["2", "3", "_"], "caption": "Record {2,3}. Result now has 7 subsets.", "highlight": [1], "pointers": {"top": 1}},
    {"values": ["3", "_", "_"], "caption": "Undo 3, undo 2, choose 3: record {3}. All 8 = 2^3 subsets found.", "highlight": [0], "pointers": {"top": 0}}
  ]
}
```

Notice frames 5, 6 and 8. Between two records, the path shrinks by one or two elements before growing again. Those pops are the undo steps that let a single list of length 3 serve all 8 subsets.

An alternative is the include/exclude form: at depth i, recurse once without nums[i] and once with it. It builds the same 2ⁿ leaves with a binary tree. For n up to about 20, a bitmask loop over 0 to 2ⁿ − 1 is also fine, but it cannot prune.

## Permutations and combinations

### Permutations: n! orderings

A permutation fills position after position, each time picking an element not used yet. The first position has n choices, the next n − 1, and so on: n! leaves.

```mermaid
flowchart TD
    R["[ ]"] --> A["[1]"]
    R --> B["[2]"]
    R --> C["[3]"]
    A --> A2["[1, 2]"]
    A --> A3["[1, 3]"]
    A2 --> A23["[1, 2, 3]"]
    A3 --> A32["[1, 3, 2]"]
    B --> B1["[2, 1] ..."]
    C --> C1["[3, 1] ..."]
```

Notice the branching: 3 children at the root, 2 below each of those, then 1. That is 3 × 2 × 1 = 6 leaves, and the subtrees under [2] and [3] mirror the one drawn under [1].

```python
def permutations(nums):
    """All n! orderings. Time O(n * n!). Space O(n) besides the output."""
    out, path = [], []
    used = [False] * len(nums)

    def bt():
        if len(path) == len(nums):
            out.append(path[:])
            return
        for i, x in enumerate(nums):
            if used[i]:
                continue
            used[i] = True               # choose
            path.append(x)
            bt()                         # explore
            path.pop()                   # undo, in reverse order
            used[i] = False

    bt()
    return out

assert permutations([1, 2, 3]) == [[1, 2, 3], [1, 3, 2], [2, 1, 3], [2, 3, 1], [3, 1, 2], [3, 2, 1]]
for n in range(7):
    perms = permutations(list(range(n)))
    assert len(perms) == math.factorial(n)
    assert perms == [list(p) for p in itertools.permutations(range(n))]
```

The `used` array is the state, and it is undone just like the path. Forgetting `used[i] = False` makes every branch after the first see fewer available numbers.

### Combinations: n choose k, with a free prune

To choose k of n items, take elements in increasing order, as in subsets, but stop at length k. There is also a free prune: if fewer elements remain than slots left to fill, the branch cannot finish, so the loop bound skips it.

```python
def combinations(n, k):
    """All k-element subsets of 1..n. Time O(k * C(n, k)). Space O(k)."""
    out, path = [], []

    def bt(start):
        if len(path) == k:
            out.append(path[:])
            return
        need = k - len(path)
        for x in range(start, n - need + 2):     # leave room for the rest
            path.append(x)
            bt(x + 1)
            path.pop()

    bt(1)
    return out

assert combinations(4, 2) == [[1, 2], [1, 3], [1, 4], [2, 3], [2, 4], [3, 4]]
for n in range(1, 9):
    for k in range(n + 1):
        assert len(combinations(n, k)) == math.comb(n, k)
```

### Duplicates in the input

If the input has repeated values, such as [1, 2, 2], the code above returns repeated subsets. Sort the input, then at each level skip an element equal to the previous one at the same level: `if i > start and nums[i] == nums[i - 1]: continue`. The skip happens across siblings, not along a path, so [2, 2] is still produced once.

| Problem | Count | Time | Prune or rule |
|---|---|---|---|
| Subsets | 2ⁿ | O(n × 2ⁿ) | Choose only later elements |
| Permutations | n! | O(n × n!) | Skip used elements |
| Combinations of size k | C(n, k) | O(k × C(n, k)) | Stop when too few elements remain |
| N-Queens | 92 solutions for n = 8 | Exponential, far below n! | Column and diagonal sets |

## Pruning: N-Queens

Pruning is where backtracking beats enumeration. In N-Queens, place one queen per row. A column c in row r is safe if no earlier queen shares its column, its "\" diagonal (where r − c is constant) or its "/" diagonal (where r + c is constant). Keep three sets so each check is O(1).

```python
def solve_n_queens(n):
    """All solutions as lists: entry r is the queen's column in row r.
    Exponential time, but each partial board is checked in O(1) per column.
    Space O(n) for the sets and path. Returns (solutions, nodes_visited)."""
    cols, diag1, diag2 = set(), set(), set()
    board, solutions = [], []
    visited = 0

    def bt(r):
        nonlocal visited
        visited += 1
        if r == n:
            solutions.append(board[:])
            return
        for c in range(n):
            if c in cols or (r - c) in diag1 or (r + c) in diag2:
                continue                          # prune: attacked square
            cols.add(c); diag1.add(r - c); diag2.add(r + c); board.append(c)
            bt(r + 1)
            board.pop(); cols.remove(c); diag1.remove(r - c); diag2.remove(r + c)

    bt(0)
    return solutions, visited

sols4, nodes4 = solve_n_queens(4)
assert sols4 == [[1, 3, 0, 2], [2, 0, 3, 1]] and nodes4 == 17
sols8, nodes8 = solve_n_queens(8)
assert len(sols8) == 92 and nodes8 == 2057
assert [len(solve_n_queens(n)[0]) for n in range(1, 9)] == [1, 0, 0, 2, 10, 4, 40, 92]
```

Here is the search on a 4 × 4 board until the first solution. Each node is a partial board; its label lists the column of the queen in each row so far.

```anim
{
  "type": "graph",
  "title": "Backtracking tree for 4-Queens",
  "caption": "A label lists the queen's column in each row so far.",
  "nodes": [
    {"id": "root", "label": "[]", "col": 2, "row": 0},
    {"id": "n0", "label": "[0]", "col": 0, "row": 1},
    {"id": "n1", "label": "[1]", "col": 3, "row": 1},
    {"id": "n02", "label": "[0,2]", "col": 0, "row": 2},
    {"id": "n03", "label": "[0,3]", "col": 1, "row": 2},
    {"id": "n13", "label": "[1,3]", "col": 3, "row": 2},
    {"id": "n031", "label": "[0,3,1]", "col": 1, "row": 3},
    {"id": "n130", "label": "[1,3,0]", "col": 3, "row": 3},
    {"id": "n1302", "label": "[1,3,0,2]", "col": 3, "row": 4}
  ],
  "edges": [
    {"from": "root", "to": "n0"},
    {"from": "n0", "to": "n02"},
    {"from": "n0", "to": "n03"},
    {"from": "n03", "to": "n031"},
    {"from": "root", "to": "n1"},
    {"from": "n1", "to": "n13"},
    {"from": "n13", "to": "n130"},
    {"from": "n130", "to": "n1302"}
  ],
  "frames": [
    {"active": ["root"], "status": {}, "caption": "Empty 4 by 4 board. Each level of the tree places one queen in the next row."},
    {"active": ["n0"], "edges": [["root", "n0"]], "status": {}, "caption": "Place row 0 queen in column 0: path [0]."},
    {"active": ["n02"], "edges": [["root", "n0"], ["n0", "n02"]], "status": {"n02": "dead end"}, "caption": "Place row 1 queen in column 2: path [0,2]. Row 2 has no safe column: prune and undo."},
    {"active": ["n03"], "edges": [["root", "n0"], ["n0", "n03"]], "status": {"n02": "dead end"}, "caption": "Place row 1 queen in column 3: path [0,3]."},
    {"active": ["n031"], "edges": [["root", "n0"], ["n0", "n03"], ["n03", "n031"]], "status": {"n02": "dead end", "n031": "dead end"}, "caption": "Place row 2 queen in column 1: path [0,3,1]. Row 3 has no safe column: prune and undo."},
    {"active": ["n1"], "edges": [["root", "n1"]], "status": {"n02": "dead end", "n031": "dead end", "n03": "exhausted", "n0": "exhausted"}, "caption": "Both [0] branches died, so undo row 0. Place it in column 1: path [1]."},
    {"active": ["n13"], "edges": [["root", "n1"], ["n1", "n13"]], "status": {"n02": "dead end", "n031": "dead end", "n03": "exhausted", "n0": "exhausted"}, "caption": "Place row 1 queen in column 3: path [1,3]."},
    {"active": ["n130"], "edges": [["root", "n1"], ["n1", "n13"], ["n13", "n130"]], "status": {"n02": "dead end", "n031": "dead end", "n03": "exhausted", "n0": "exhausted"}, "caption": "Place row 2 queen in column 0: path [1,3,0]."},
    {"active": ["n1302"], "edges": [["root", "n1"], ["n1", "n13"], ["n13", "n130"], ["n130", "n1302"]], "status": {"n02": "dead end", "n031": "dead end", "n03": "exhausted", "n0": "exhausted", "n1302": "solution"}, "caption": "Place row 3 queen in column 2. All four queens are safe: solution [1,3,0,2]."}
  ]
}
```

Notice how little of the tree is drawn. From [0, 2], every square in row 2 is attacked, so nothing below it is ever generated. The same happens at [0, 3, 1]. A permutation search would have built all 24 orderings and tested each at the end; backtracking discards dead prefixes at depth 2 or 3.

Two kinds of pruning appear in practice:

- **Feasibility pruning:** the partial answer already breaks a rule (two queens attack, a sum already exceeds the target).
- **Bound pruning:** the partial answer cannot beat the best complete answer found so far. This turns backtracking into **branch and bound** for optimisation problems.

```python
def combination_sum(candidates, target):
    """Distinct positive candidates, each used at most once; all subsets summing
    to target. Sorting lets one failure end the whole loop.
    Worst case O(n * 2^n) time; O(n) space besides the output."""
    candidates = sorted(candidates)
    out, path = [], []

    def bt(start, remaining):
        if remaining == 0:
            out.append(path[:])
            return
        for i in range(start, len(candidates)):
            if candidates[i] > remaining:
                break                    # sorted: every later one is bigger too
            path.append(candidates[i])
            bt(i + 1, remaining - candidates[i])
            path.pop()

    bt(0, target)
    return out

assert combination_sum([5, 2, 3], 7) == [[2, 5]]
assert combination_sum([1, 2, 3, 4, 5], 6) == [[1, 2, 3], [1, 5], [2, 4]]
```

The `break` is the prune. Because the candidates are sorted, if one is too big, all later ones are too, so the loop stops instead of trying them.

## Backtracking on a graph

Backtracking and DFS are the same walk. The difference is what "visited" means. DFS in lesson 21 marks a node visited forever, because it only asks whether a node is reachable. Backtracking asks about **paths**, so a cell used on one path must be free again for another. You mark on the way in and unmark on the way out.

Take a word search: does the word appear as a path of side-adjacent letters in the grid, using each cell at most once?

```text
S E A T
E N D O
```

Searching for SEAT from S at (0, 0), trying down first: S → E at (1, 0). Its neighbours are S (already on the path) and N, so the branch dies. Unmark E and back up. Next S tries right: E at (0, 1), then A at (0, 2), then T at (0, 3). Found.

```python
def word_in_grid(grid, word):
    """True if word is a path of side-adjacent cells, each used once.
    Time O(R * C * 3^(L-1)) for word length L: after the first step each cell
    has at most 3 unused neighbours. Space O(L) recursion and path."""
    rows, cols = len(grid), len(grid[0])
    on_path = set()

    def bt(r, c, i):
        if not (0 <= r < rows and 0 <= c < cols):
            return False
        if (r, c) in on_path or grid[r][c] != word[i]:
            return False
        if i == len(word) - 1:
            return True
        on_path.add((r, c))                      # choose
        found = any(bt(r + dr, c + dc, i + 1)    # explore
                    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        on_path.discard((r, c))                  # undo
        return found

    return any(bt(r, c, 0) for r in range(rows) for c in range(cols))

GRID = ["SEAT", "ENDO"]
assert word_in_grid(GRID, "SEAT") and word_in_grid(GRID, "TODA")
assert not word_in_grid(GRID, "SENSE")          # would need to reuse cells
```

That unmark step is also why backtracking on graphs is expensive. DFS in lesson 21 visits each node once, so it costs O(V + E). Backtracking can visit the same node once for every path that reaches it, and the number of simple paths grows exponentially. That is why problems such as "find a Hamiltonian path" or "find the longest simple path" in a general graph have no known polynomial algorithm, while the same questions on a DAG take one O(V + E) pass in topological order (lesson 22).

## Worked example

How much work does pruning save on the 8-Queens problem? Count the nodes each strategy touches.

**Step 1: no structure.** Choose 8 squares from 64: C(64, 8) = 4,426,165,368 boards, each checked at the end.

**Step 2: one queen per row.** Each row picks one of 8 columns: 8⁸ = 16,777,216 boards. Rows can no longer clash, but columns and diagonals still can.

**Step 3: one per row and column.** Only permutations remain: 8! = 40,320 complete boards. Generating them as a tree visits every prefix too: 1 + 8 + 8 × 7 + … + 8! = 109,601 nodes.

**Step 4: backtracking with diagonal checks.** The `solve_n_queens` code counts its own calls: 2,057 nodes, 92 of which are solutions. Compared with the 109,601-node permutation tree, that is about 53 times fewer nodes. Compared with step 1, it is about 2 million times fewer boards.

```python
assert math.comb(64, 8) == 4_426_165_368
assert 8 ** 8 == 16_777_216
assert sum(math.perm(8, k) for k in range(9)) == 109_601
assert solve_n_queens(8)[1] == 2_057
```

**Step 5: see how the counts grow.** Subsets double with each extra element; permutations multiply by n; queen solutions stay tiny by comparison.

```anim
{
  "type": "table",
  "title": "How fast the search spaces grow",
  "caption": "Counted by running the code in this lesson.",
  "columns": ["n", "subsets 2^n", "perms n!", "naive n^n", "queens"],
  "frames": [
    {"rows": [[1, 2, 1, 1, 1]], "highlightRows": [0], "caption": "n = 1: 2^n = 2, n! = 1, N-Queens solutions = 1."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0]], "highlightRows": [2], "caption": "n = 3: 2^n = 8, n! = 6, N-Queens solutions = 0."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0], [4, 16, 24, 256, 2]], "highlightRows": [3], "caption": "n = 4: 2^n = 16, n! = 24, N-Queens solutions = 2."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0], [4, 16, 24, 256, 2], [5, 32, 120, 3125, 10]], "highlightRows": [4], "caption": "n = 5: 2^n = 32, n! = 120, N-Queens solutions = 10."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0], [4, 16, 24, 256, 2], [5, 32, 120, 3125, 10], [6, 64, 720, 46656, 4]], "highlightRows": [5], "caption": "n = 6: 2^n = 64, n! = 720, N-Queens solutions = 4."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0], [4, 16, 24, 256, 2], [5, 32, 120, 3125, 10], [6, 64, 720, 46656, 4], [7, 128, 5040, 823543, 40]], "highlightRows": [6], "caption": "n = 7: 2^n = 128, n! = 5040, N-Queens solutions = 40."},
    {"rows": [[1, 2, 1, 1, 1], [2, 4, 2, 4, 0], [3, 8, 6, 27, 0], [4, 16, 24, 256, 2], [5, 32, 120, 3125, 10], [6, 64, 720, 46656, 4], [7, 128, 5040, 823543, 40], [8, 256, 40320, 16777216, 92]], "highlightRows": [7], "caption": "n = 8: 256 subsets, 40,320 permutations, but only 92 queen placements survive."}
  ]
}
```

Notice the last row. By n = 8 there are 40,320 permutations, 16,777,216 one-per-row boards, and only 92 surviving placements. Pruning pays because nearly all of the space is invalid, and most invalid boards are already invalid after two or three queens.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Backtracking with pruning | Skips whole invalid subtrees; O(depth) memory | Still exponential in the worst case | Constraint problems: puzzles, placements, schedules |
| Library generators (`itertools`) | Fast, short, well tested | No pruning: every candidate is generated | You really need every combination or permutation |
| Bitmask enumeration | Simple loop, no recursion | Cannot prune; n limited to about 20 to 25 | Small n, quick brute force |
| Dynamic programming | Polynomial when subproblems repeat | Needs overlapping structure; more memory | Count or optimise, not list every answer |

Failure modes to plan for:

- **Exponential output.** Asking for all subsets of 40 items means 2⁴⁰ ≈ 1.1 × 10¹² results. No algorithm fixes that. Check n before you start.
- **Recursion depth.** Depth equals path length, which is usually small (n ≤ 20 or so), but a long word or deep puzzle can hit Python's default limit of about 1,000.
- **Shared mutable results.** Appending `path` instead of `path[:]` stores the same list many times; at the end every entry is empty.

## Common mistakes

- **Forgetting to undo:** state from one branch leaks into the next and the output is wrong in confusing ways. Undo every change, in the reverse order you made it.
- **Appending `path` instead of a copy:** all results point at one list, which ends empty. Append `path[:]` or `list(path)`.
- **Generating duplicates with repeated input:** [1, 2, 2] yields [1, 2] twice. Sort, then skip equal siblings at the same level.
- **Restarting the loop at 0 for combinations:** produces both [1, 2] and [2, 1]. Pass `start` and loop from it.
- **Checking constraints only at the leaves:** correct but no faster than brute force. Check as soon as a choice is made, so dead prefixes die early.
- **Using a global visited set that is never cleared in grid search:** the second path cannot reuse cells from the first. Unmark on the way out.

## In an interview

Common prompts: subsets (with or without duplicates), permutations, combinations, combination sum, letter combinations of a phone number, palindrome partitioning, N-Queens, Sudoku, word search, generate valid parentheses.

A strong answer sketches the decision tree first (what does each level decide, how many children), writes the choose-explore-undo loop, names the pruning rule, and states the count of results with its cost: O(n × 2ⁿ) for subsets, O(n × n!) for permutations.

Likely follow-ups:

- **"How do you avoid duplicates when the input repeats?"** Sort, then skip an element equal to its left sibling at the same level of the tree.
- **"Can you make N-Queens faster?"** Represent columns and diagonals as bitmasks, so the free squares in a row come from one bitwise expression, and use the board's mirror symmetry to search only half the first-row positions.
- **"When would you switch to DP?"** When you only need a count or a best value and subproblems repeat, such as "how many subsets sum to T" with small T. DP is the topic of module 6.

## Practice

1. Generate every string of n pairs of balanced parentheses. What do you prune, and how many strings are there for n = 3?

> [!TIP]
> **Answer:** Build the string one character at a time. Add "(" only while fewer than n have been used, and add ")" only while it would not exceed the number of "(" so far. Every leaf is then valid, with no final check needed. For n = 3 there are 5: ((())), (()()), (())(), ()(()), ()()(). The counts are the Catalan numbers.

2. Given [1, 1, 2], list the distinct permutations. What change to the permutation code removes duplicates?

> [!TIP]
> **Answer:** The distinct permutations are [1, 1, 2], [1, 2, 1] and [2, 1, 1]. Sort the input, then in the loop skip index i if nums[i] equals nums[i − 1] and nums[i − 1] is not currently used. That forces equal values to be placed in their original order, so each arrangement appears once.

3. A phone keypad maps 2 to "abc", 3 to "def" and 7 to "pqrs". How many letter strings come from the digits "237", and what is the cost?

> [!TIP]
> **Answer:** 3 × 3 × 4 = 36 strings. Backtrack one digit per level, trying each of its letters. Time O(L × 4^L) for L digits in the worst case, since each leaf is a string of length L; space O(L) besides the output. There is nothing to prune because every combination is valid.

## Recap

- Backtracking walks a decision tree depth first: choose, explore, undo.
- Record copies of the path, and undo every change in reverse order.
- Subsets: 2ⁿ results in O(n × 2ⁿ). Permutations: n! results in O(n × n!). Combinations: C(n, k).
- Pruning skips whole subtrees: check constraints as soon as a choice is made.
- N-Queens with column and diagonal sets visits 2,057 nodes on 8 × 8 against 109,601 in the full permutation tree, and finds all 92 solutions.
- Backtracking on a graph is DFS where "visited" is undone on the way out, because it explores paths rather than reachability.

## Further reading

- [Knuth, The Art of Computer Programming](https://www-cs-faculty.stanford.edu/~knuth/taocp.html): Volume 4 treats combinatorial generation and backtrack programming in depth, including N-Queens.
- [OEIS A000170](https://oeis.org/A000170): the sequence of N-Queens solution counts (1, 0, 0, 2, 10, 4, 40, 92, …) with references.
- [Python documentation: itertools](https://docs.python.org/3/library/itertools.html): `combinations`, `permutations` and `product`, useful when you need every candidate and no pruning.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): recursion, brute force and the move from exhaustive search to dynamic programming.
