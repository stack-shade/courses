---
title: "Union-find"
subtitle: "Module 4: Trees"
---

<!-- layout: title -->
# Union-find
Groups that only merge, answered in effectively constant time.

???
This lesson closes the trees module with the simplest tree of all: one array of parent pointers. With two small tricks it answers connectivity questions in near-constant time.

---

<!-- layout: numbers -->
# Connectivity, the slow way
- **1,000,000** users, **5,000,000** friendships
- **100,000** "are they connected?" questions
- **About 6 million** steps per BFS
- **6 × 10¹¹** steps if every question runs a BFS

???
Friendships keep arriving, so you cannot compute components once and cache them. A breadth-first search per question repeats almost the whole graph every time. Union-find updates incrementally instead.

---

<!-- layout: diagram -->
# Each set is a tree of parent pointers
```mermaid
flowchart TD
    B["1"] --> A["0 (root)"]
    C["2"] --> A
    D["3"] --> C
    F["5"] --> E["4 (root)"]
    G["6"] --> E
```
Same root means same set.

???
Every element stores only its parent. A root points to itself and names the set. To find an element's set, climb to the root. To merge two sets, point one root at the other: one write, however big the sets are.

---

<!-- layout: code -->
# The naive version
```python
n = 8
parent = list(range(n))           # everyone is a root

def find(x):
    while parent[x] != x:
        x = parent[x]
    return x

def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[ra] = rb
```

???
That is the whole idea, and it is correct. The problem is speed: find costs one step per level, and careless unions can build a chain where finds cost O of n.

---

<!-- layout: anim -->
# find on a chain

```anim
{
  "type": "graph",
  "title": "find(4) before path compression",
  "nodes": [
    {"id": "u0", "label": "0", "col": 2, "row": 0},
    {"id": "u1", "label": "1", "col": 2, "row": 1},
    {"id": "u2", "label": "2", "col": 2, "row": 2},
    {"id": "u3", "label": "3", "col": 2, "row": 3},
    {"id": "u4", "label": "4", "col": 2, "row": 4}
  ],
  "edges": [
    {"from": "u1", "to": "u0", "label": "parent"},
    {"from": "u2", "to": "u1", "label": "parent"},
    {"from": "u3", "to": "u2", "label": "parent"},
    {"from": "u4", "to": "u3", "label": "parent"}
  ],
  "frames": [
    {"active": ["u4"], "status": {"u0": "root"}, "caption": "find(4) on a chain left by naive unions. Start at 4."},
    {"active": ["u3"], "edges": [["u4", "u3"]], "status": {"u0": "root"}, "caption": "parent[4] = 3. Climb to 3."},
    {"active": ["u2"], "edges": [["u3", "u2"]], "status": {"u0": "root"}, "caption": "parent[3] = 2. Climb to 2."},
    {"active": ["u1"], "edges": [["u2", "u1"]], "status": {"u0": "root"}, "caption": "parent[2] = 1. Climb to 1."},
    {"active": ["u0"], "edges": [["u1", "u0"]], "status": {"u0": "root"}, "caption": "parent[1] = 0. Climb to 0. It points to itself: root found."},
    {"active": ["u4", "u3", "u2", "u1"], "status": {"u4": "p will be 0", "u3": "p will be 0", "u2": "p will be 0", "u0": "root"}, "caption": "Root is 0 after 4 hops. Compression's second pass will set the parents of 4, 3 and 2 to 0."}
  ]
}
```

Every hop is real work, and the next call pays it again.

???
Naive unions left a chain. Finding the root of four climbs to three, two, one and zero: four hops. Without compression, calling find of four again would climb the same four hops.

---

<!-- layout: section -->
# Two optimisations
Keep trees short when you build them, flatten them when you use them.

???
Union by rank works at merge time. Path compression works at find time. Each helps alone, and together they are much stronger.

---

<!-- layout: bullets -->
# Union by rank
- Rank: an upper bound on a root's height
- Attach the **lower-rank** root under the higher one
- Equal ranks: pick one, its rank goes up by 1
- Rank r needs at least **2^r** elements, so height ≤ log₂ n

???
A tree only gets taller when two trees of equal rank merge, and that doubles its minimum size. So with a million elements, no tree is taller than nineteen. Union by size, attaching the smaller set under the larger, gives the same bound.

---

<!-- layout: anim -->
# The parent array under union by rank

```anim
{
  "type": "array",
  "title": "parent[] under union by rank",
  "caption": "Highlighted cells changed in that step. The other marked cells are roots, where parent[i] = i.",
  "frames": [
    {"values": [0, 1, 2, 3, 4, 5, 6, 7], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "Eight elements, each its own root: parent[i] = i, rank 0."},
    {"values": [0, 0, 2, 3, 4, 5, 6, 7], "highlight": [1], "done": [0, 2, 3, 4, 5, 6, 7], "caption": "union(0, 1): root 1 now points to 0; equal rank 0, so root 0 gains rank."},
    {"values": [0, 0, 2, 2, 4, 5, 6, 7], "highlight": [3], "done": [0, 2, 4, 5, 6, 7], "caption": "union(2, 3): root 3 now points to 2; equal rank 0, so root 2 gains rank."},
    {"values": [0, 0, 0, 2, 4, 5, 6, 7], "highlight": [2], "done": [0, 4, 5, 6, 7], "caption": "union(0, 2): root 2 now points to 0; equal rank 1, so root 0 gains rank."},
    {"values": [0, 0, 0, 2, 4, 4, 6, 7], "highlight": [5], "done": [0, 4, 6, 7], "caption": "union(4, 5): root 5 now points to 4; equal rank 0, so root 4 gains rank."},
    {"values": [0, 0, 0, 2, 4, 4, 6, 6], "highlight": [7], "done": [0, 4, 6], "caption": "union(6, 7): root 7 now points to 6; equal rank 0, so root 6 gains rank."},
    {"values": [0, 0, 0, 2, 4, 4, 4, 6], "highlight": [6], "done": [0, 4], "caption": "union(4, 6): root 6 now points to 4; equal rank 1, so root 4 gains rank."},
    {"values": [0, 0, 0, 2, 0, 4, 4, 6], "highlight": [4], "done": [0], "caption": "union(0, 4): root 4 now points to 0; equal rank 2, so root 0 gains rank."},
    {"values": [0, 0, 0, 2, 0, 4, 0, 0], "highlight": [6, 7], "done": [0], "caption": "union(1, 7): both roots are 0, already connected. No merge; find compressed 6 and 7 to point at 0."}
  ]
}
```

The last step merges nothing but still rewrites two entries.

???
Pairs merge at rank one, then pairs of pairs at rank two, then the two halves at rank three. The final union of one and seven finds both roots are zero, so it merges nothing. But the find of seven inside it compressed the path, pointing seven and six straight at zero.

---

<!-- layout: code -->
# Path compression in find
```python
def find(x):
    root = x
    while parent[root] != root:      # pass 1: find the root
        root = parent[root]
    while parent[x] != root:         # pass 2: repoint the path
        parent[x], x = root, parent[x]
    return root
```

???
The first loop finds the root. The second walks the same path and points every node straight at the root. It is iterative on purpose: a recursive version can hit Python's recursion limit on a long chain.

---

<!-- layout: anim -->
# After compression

```anim
{
  "type": "graph",
  "title": "The same set after path compression",
  "nodes": [
    {"id": "u0", "label": "0", "col": 2, "row": 0},
    {"id": "u1", "label": "1", "col": 0, "row": 1},
    {"id": "u2", "label": "2", "col": 1, "row": 2},
    {"id": "u3", "label": "3", "col": 3, "row": 2},
    {"id": "u4", "label": "4", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "u1", "to": "u0", "label": "parent"},
    {"from": "u2", "to": "u0", "label": "parent"},
    {"from": "u3", "to": "u0", "label": "parent"},
    {"from": "u4", "to": "u0", "label": "parent"}
  ],
  "frames": [
    {"active": ["u0"], "status": {"u0": "root"}, "caption": "After find(4) with compression, nodes 1-4 all point straight at 0."},
    {"active": ["u4"], "status": {"u0": "root"}, "caption": "Call find(4) again. Start at 4."},
    {"active": ["u0"], "edges": [["u4", "u0"]], "status": {"u0": "root"}, "caption": "One hop to root 0. The first call paid 4 hops; this one pays 1."},
    {"active": ["u3", "u0"], "edges": [["u3", "u0"]], "status": {"u0": "root", "u3": "1 hop"}, "caption": "find(3) and find(2) now cost one hop too."}
  ]
}
```

The chain became a star.

???
After one find with compression, nodes one to four all point at zero. The first call paid four hops. Every later find on those nodes pays one. That is amortised cost: an occasional expensive call buys many cheap ones.

---

<!-- layout: numbers -->
# How fast, exactly?
- **O(n)** per find: naive linking
- **O(log n)**: union by rank alone
- **O(α(n))** amortised: rank plus compression (Tarjan, 1975)
- **α(n) ≤ 4** for any input you could store

???
Tarjan proved that with both optimisations, m operations take O of m times alpha time, where alpha is the inverse Ackermann function. It grows so slowly that it never exceeds four in practice. He also showed the bound is tight for this algorithm.

---

<!-- layout: anim -->
# Cycle detection

```anim
{
  "type": "table",
  "title": "Cycle check, one edge at a time",
  "columns": ["edge", "find(u)", "find(v)", "result"],
  "frames": [
    {"rows": [["0-1", "0", "1", "union"]], "highlightRows": [0], "caption": "Edge 0-1. Roots 0 and 1 differ: merge the sets."},
    {"rows": [["0-1", "0", "1", "union"], ["1-2", "0", "2", "union"]], "highlightRows": [1], "caption": "Edge 1-2. Roots 0 and 2 differ: merge the sets."},
    {"rows": [["0-1", "0", "1", "union"], ["1-2", "0", "2", "union"], ["3-4", "3", "4", "union"]], "highlightRows": [2], "caption": "Edge 3-4. Roots 3 and 4 differ: merge the sets."},
    {"rows": [["0-1", "0", "1", "union"], ["1-2", "0", "2", "union"], ["3-4", "3", "4", "union"], ["2-0", "0", "0", "CYCLE"]], "highlightRows": [3], "caption": "Edge 2-0. Both ends have root 0: this edge closes a cycle."},
    {"rows": [["0-1", "0", "1", "union"], ["1-2", "0", "2", "union"], ["3-4", "3", "4", "union"], ["2-0", "0", "0", "CYCLE"], ["2-3", "0", "3", "union"]], "highlightRows": [4], "caption": "Edge 2-3. Roots 0 and 3 differ: merge the sets."}
  ]
}
```

Same root on both ends means the edge closes a loop.

???
Process undirected edges one at a time. Zero-one, one-two and three-four all join different sets. Edge two-zero finds root zero on both ends, so a path already existed: it closes a cycle. Kruskal's algorithm uses exactly this check.

---

<!-- layout: compare -->
# When to reach for it
## Union-find fits
- Groups that only merge
- "Same group?" and "how many groups?"
- Undirected cycle checks, Kruskal
## Use something else
- Edges get deleted
- You need the actual path or distance
- Directed graphs

???
The signal is merging groups plus membership questions. Union-find cannot split sets, cannot give you a path, and does not understand edge direction. For those, use a traversal or a different structure.

---

<!-- layout: quiz -->
# Two roots both have rank 2. What happens after union?
- Nothing; equal ranks cannot merge
- One root goes under the other; the new root becomes rank 3 (correct)
- Both ranks reset to 0
- The new root becomes rank 4

???
Equal ranks are the only case where the merged tree may get taller, so the surviving root's rank goes up by one. If the ranks differed, the lower one would go under the higher and no rank would change.

---

<!-- layout: recap -->
# Recap
- One parent array; roots name the sets
- Union by rank keeps height at most log₂ n
- Path compression flattens every find path
- Together: O(α(n)) amortised, effectively constant
- Same root on an edge's ends means a cycle

???
Union-find is one array and two short loops. Write both optimisations from memory, quote the inverse Ackermann bound, and remember that it only merges. Next module, graphs, uses it again for minimum spanning trees.
