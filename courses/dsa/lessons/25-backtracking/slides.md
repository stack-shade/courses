---
title: "Backtracking"
subtitle: "Module 5: Graphs"
---

<!-- layout: title -->
# Backtracking
Choose, explore, undo, and cut dead branches early.

???
This lesson covers the systematic way to search spaces that really are exponential. We will generate subsets, permutations and combinations, then use pruning to make N-Queens tractable.

---

<!-- layout: numbers -->
# Eight queens, four ways to search
- **4,426,165,368** boards choosing any 8 of 64 squares
- **40,320** boards with one queen per row and column
- **2,057** nodes visited by backtracking
- **92** solutions

???
Choosing any eight squares gives over four billion boards. Restricting to one queen per row and column leaves forty thousand. Backtracking that checks diagonals as it goes visits only about two thousand partial boards and finds all ninety-two solutions.

---

<!-- layout: diagram -->
# Choose, explore, undo
```mermaid
flowchart LR
    S["state"] --> C["choose: append"]
    C --> E["explore: recurse"]
    E --> U["undo: pop"]
    U --> N{"more choices?"}
    N -->|"yes"| C
    N -->|"no"| B["return"]
```
One shared path, modified on the way down and restored on the way up.

???
Every backtracking solution is this loop. Make a choice, recurse, then undo exactly what you did. The undo is what lets one list of length n serve every branch of the tree.

---

<!-- layout: code -->
# Subsets in nine lines
```python
def subsets(nums):
    out, path = [], []
    def bt(start):
        out.append(path[:])          # copy, not path
        for i in range(start, len(nums)):
            path.append(nums[i])     # choose
            bt(i + 1)                # explore later elements
            path.pop()               # undo
    bt(0)
    return out
```

???
Every node of the tree is a subset, so we record a copy at each call. Each child only picks elements after the last one chosen, so nothing repeats. Two to the n results, each copied in O of n, gives O of n times two to the n.

---

<!-- layout: anim -->
# The path stack for subsets of [1, 2, 3]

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

Pops between records are the undo steps.

???
The path grows to one, then one two, then one two three. Then it pops three and two and tries three after one. Each frame records one subset, and after eight frames we have all two to the three subsets from a single list of length three.

---

<!-- layout: compare -->
# Permutations versus combinations
## Permutations
- Order matters: **n!** results
- Loop over all, skip `used`
- O(n × n!) time
## Combinations
- Order ignored: **C(n, k)** results
- Loop from `start` only
- Stop when too few elements remain

???
Permutations fill positions and need a used array to avoid reusing elements. Combinations pick in increasing order, so the start index prevents both one-two and two-one. The loop bound that leaves room for the remaining slots is a free prune.

---

<!-- layout: section -->
# Pruning
Kill a branch the moment it cannot succeed.

???
Generating everything is only necessary when you need everything. For constraint problems, most of the tree is invalid, and pruning skips it.

---

<!-- layout: code -->
# N-Queens with O(1) safety checks
```python
for c in range(n):
    if c in cols or r - c in diag1 or r + c in diag2:
        continue                       # attacked: prune
    cols.add(c); diag1.add(r - c); diag2.add(r + c)
    board.append(c)
    bt(r + 1)
    board.pop()
    cols.remove(c); diag1.remove(r - c); diag2.remove(r + c)
```

???
One queen per row handles row conflicts by construction. Three sets track used columns and both diagonal directions, where r minus c and r plus c are constant. Each check is constant time, and every change is undone after the recursive call.

---

<!-- layout: anim -->
# The 4-Queens search tree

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

Labels list each placed queen's column, row by row.

???
Column zero in row zero leads to two dead ends: after zero two, row two has no safe square, and after zero three one, row three has none. So row zero moves to column one. From there one three zero two completes the board, the first solution.

---

<!-- layout: statement -->
# Check constraints when you choose, not at the leaves
Late checks give correct answers at brute-force cost.

???
If you only test complete boards, you have written permutation enumeration with extra steps. Testing each choice immediately is what removes whole subtrees, which is where all the speed comes from.

---

<!-- layout: anim -->
# How fast search spaces grow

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

Counted by running the lesson's code.

???
Subsets double with each element and permutations multiply by n. The naive one-per-row count is n to the n. Meanwhile N-Queens solutions stay small: ninety-two at n equals eight. Nearly all of the space is invalid, which is why pruning pays.

---

<!-- layout: bullets -->
# Backtracking on graphs
- Same walk as DFS, but **unmark on the way out**
- Explores paths, not just reachability
- Word search: mark a cell, try 4 neighbours, unmark
- Can revisit a node once per path: exponential

???
DFS marks visited forever because it only cares whether a node can be reached. Backtracking cares about paths, so a cell used by one path must be free for the next. That is also why path problems like Hamiltonian path are exponential in general graphs.

---

<!-- layout: bullets -->
# Common mistakes
- Forgetting to undo state such as `used` or sets
- Appending `path` instead of `path[:]`
- Duplicates from repeated input: sort, skip equal siblings
- Restarting at 0 in combinations, giving [1, 2] and [2, 1]

???
Each of these produces wrong output that is hard to debug. Undo every change in reverse order. Record copies. Skip equal siblings at the same level when the input repeats. And pass a start index whenever order does not matter.

---

<!-- layout: quiz -->
# Your subsets function returns 8 empty lists. Why?
- The base case is wrong
- It appends `path` instead of a copy (correct)
- It forgot to sort the input
- Recursion depth was exceeded

???
All eight results point at the same list object. By the end every choice has been undone, so that list is empty, and all eight entries show it. Append path with a slice or list call to store a snapshot.

---

<!-- layout: recap -->
# Recap
- Choose, explore, undo on one shared path
- Subsets 2ⁿ, permutations n!, combinations C(n, k)
- Prune as soon as a choice breaks a constraint
- N-Queens: 2,057 nodes instead of 40,320 boards
- On graphs, unmark on the way out

???
Backtracking is depth-first search over decisions. The output size sets a floor on the cost, and pruning decides how close to that floor you get. That closes the graphs module; next comes dynamic programming, for when subproblems repeat.
