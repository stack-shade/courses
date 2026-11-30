---
title: "Union-find"
slug: "20-union-find"
number: 20
module: "trees"
summary: "Disjoint sets with path compression and union by rank for connectivity and cycle problems in near-constant amortised time."
objectives:
  - "Implement union-find with union by rank and path compression"
  - "Solve connectivity and component-counting problems"
  - "Detect cycles in undirected graphs"
prerequisites: ["16-binary-trees-and-traversals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Tarjan, Efficiency of a Good But Not Linear Set Union Algorithm, Journal of the ACM 22(2), 1975"
    url: "https://doi.org/10.1145/321879.321884"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Tarjan and van Leeuwen, Worst-case Analysis of Set Union Algorithms, Journal of the ACM 31(2), 1984"
    url: "https://doi.org/10.1145/62.2160"
---

## Why this matters

A messaging app has 1,000,000 users. Friendships arrive one at a time, 5,000,000 of them over a day. Between arrivals, a spam filter asks "are these two users connected through any chain of friends?" 100,000 times.

You could answer each question with a breadth-first search over the friendship graph. One BFS visits up to every user and every edge: about 6 million steps. Across 100,000 questions that is 6 × 10¹¹ steps, and the answer changes every time a new friendship arrives, so you cannot cache it.

**Union-find**, also called a **disjoint-set union (DSU)**, answers this with two operations: `union(a, b)` when a friendship arrives, and `find(a) == find(b)` for each question. With two small optimisations, each operation costs amortised O(α(n)) time, where α(n) is at most 4 for any input size you could ever store. In practice, that is constant time. The whole day's workload drops to tens of millions of steps.

It is also the engine behind cycle detection in undirected graphs and Kruskal's minimum spanning tree algorithm (lesson 24).

## Mental model

Each group is a tree, and each element only knows its parent. The **root** of a tree points to itself and acts as the group's name, its **representative**. Two elements are in the same group exactly when they lead to the same root.

```mermaid
flowchart TD
    B["1"] --> A["0 (root)"]
    C["2"] --> A
    D["3"] --> C
    F["5"] --> E["4 (root)"]
    G["6"] --> E
```

Notice that the arrows go from child to parent, so the diagram draws each root below its members. That direction is the opposite of the trees earlier in this module, and it is the whole trick. Nobody keeps a list of members. To ask "which group is 3 in?" you climb 3, 2, 0 and report root 0. To merge two groups you make one root point at the other: a single pointer change, no matter how big the groups are.

The data is just one array: `parent[i]` holds i's parent, and `parent[i] == i` marks a root.

## The basic operations and their worst case

The simplest version takes a few lines.

```python
class NaiveDSU:
    def __init__(self, n: int):
        self.parent = list(range(n))   # everyone starts as their own root

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False               # already in the same set
        self.parent[ra] = rb           # attach one root under the other
        return True


d = NaiveDSU(5)
for i in range(4):
    d.union(i, i + 1)                  # root i goes under i + 1: a chain
assert d.find(0) == 4 and d.parent == [1, 2, 3, 4, 4]
```

`union` costs two `find` calls plus O(1). `find` costs one step per level of the tree, so everything depends on the tree's height.

Without care, the height can reach n − 1. If each union hangs a tall tree under a single node, you build a chain, and every `find` near the bottom climbs the whole chain. With n elements, n − 1 such unions followed by n finds take O(n²) time.

Here is `find(4)` on a 5-node chain left by naive unions:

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

Notice that every hop is real work, and nothing about the walk makes the next `find(4)` any cheaper. Two optimisations fix both problems: one keeps trees short when they are built, the other flattens them when they are used.

## Union by rank

When merging two trees, attach the **shorter** one under the root of the taller one. The taller tree's height does not change. Only when both have the same height does the result grow, by one.

Storing exact heights is awkward once path compression starts changing the trees, so the standard approach stores a **rank** per root: an upper bound on its height. Every element starts at rank 0. When two roots of equal rank merge, the new root's rank goes up by 1. Otherwise ranks do not change. (**Union by size**, which attaches the smaller set under the larger, gives the same guarantees and also tells you each set's size.)

Why this keeps trees short: a root of rank r always has at least 2^r elements below it. Rank 0 is one element. To reach rank r + 1 you must merge two rank-r trees, which gives at least 2^r + 2^r = 2^(r+1) elements. So with n elements, no rank exceeds log₂ n, and no tree is taller than log₂ n. For n = 1,000,000 that is at most 19 levels.

Here is the `parent` array during eight unions on 8 elements:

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

Notice that the ranks double the set size each time they grow: rank 1 at 2 elements, rank 2 at 4 and rank 3 at 8. Also notice the last step. `union(1, 7)` merges nothing, because both are already in the same set, but the `find(7)` inside it rewrote two entries of the array. That is path compression at work, which comes next.

## Path compression

During `find(x)`, you climb from x to the root. Every node on that path has the same root. So once you know the root, point every node on the path straight at it. The current `find` pays for the climb once, and every later `find` on those nodes takes one hop.

```python
class DSU:
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank = [0] * n
        self.count = n                     # number of disjoint sets

    def find(self, x: int) -> int:
        root = x
        while self.parent[root] != root:   # pass 1: find the root
            root = self.parent[root]
        while self.parent[x] != root:      # pass 2: point the path at it
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:  # make ra the taller root
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        self.count -= 1
        return True

    def connected(self, a: int, b: int) -> bool:
        return self.find(a) == self.find(b)


d = DSU(8)
for a, b in [(0, 1), (2, 3), (0, 2), (4, 5), (6, 7), (4, 6), (0, 4)]:
    d.union(a, b)
assert d.parent == [0, 0, 0, 2, 0, 4, 4, 6] and d.rank[0] == 3
assert d.count == 1
assert not d.union(1, 7)                    # already connected
assert d.parent == [0, 0, 0, 2, 0, 4, 0, 0] # find(7) compressed 7 and 6
```

The two-pass loop avoids recursion, so it is safe on long paths in Python. A recursive version is shorter (`if parent[x] != x: parent[x] = find(parent[x])`), but on a chain of 100,000 nodes it would hit Python's recursion limit.

Back to the chain from earlier. After one `find(4)` with compression, the tree looks like this:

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

Notice that the chain of height 4 became a star of height 1. The first `find(4)` paid 4 hops; every later `find` on those nodes pays 1. That is the meaning of **amortised** cost: an occasional expensive operation buys many cheap ones, so the average over the sequence stays small.

```mermaid
flowchart LR
    S["Start: n roots"] --> U["union: find both roots"]
    U --> C{"Same root?"}
    C -->|"yes"| N["No change: already connected"]
    C -->|"no"| R["Lower rank root points to higher"]
    U --> P["Each find compresses its path"]
```

Notice that compression happens inside every `find`, including the finds inside `union`. You never call it separately.

## How fast is near-constant?

Each optimisation helps alone. Together they are much stronger than either.

| Variant | Cost per operation (worst case or amortised) |
|---|---|
| Naive: link roots arbitrarily, no compression | O(n) worst case per find |
| Union by rank only | O(log n) worst case per find |
| Path compression only | O(log n) amortised |
| Union by rank and path compression | O(α(n)) amortised, effectively constant |

Robert Tarjan proved in 1975 that with both optimisations, any sequence of m operations on n elements takes O(m α(m, n)) time, where α is the **inverse Ackermann function**. He also showed that this bound is tight for this algorithm: it is not secretly constant. The Ackermann function grows so fast that its inverse is tiny. CLRS shows α(n) ≤ 4 for every n up to a number far larger than the count of atoms in the observable universe. In practice, treat each operation as constant time, and say "amortised O(α(n))" when asked for the precise bound.

Space is O(n): one parent entry and one rank per element.

Union-find has one notable limit: it only merges. There is no cheap way to split a set or delete an edge, because the trees do not remember which union created which link. If friendships can end, you need a different structure, or you rebuild.

## Recognising union-find problems

Union-find fits a problem when three things are true: items fall into groups, groups only ever merge, and the questions are about membership ("same group?", "how many groups?", "how big is my group?"). It does not fit when you need the path between two items, distances, or edge direction.

```mermaid
flowchart TD
    Q{"Do groups only merge?"} -->|"no, edges are removed"| X["Rebuild, or a dynamic connectivity structure"]
    Q -->|"yes"| W{"Need a path or distance?"}
    W -->|"yes"| B["BFS or DFS"]
    W -->|"no"| D{"Directed edges?"}
    D -->|"yes"| T["DFS or topological sort"]
    D -->|"no"| U["Union-find"]
```

Notice that the questions are about the shape of the problem, not its story. "Accounts that share an email", "variables that must be equal", "computers joined by cables" and "pixels of the same colour that touch" are all the same problem.

Two adaptations come up often.

**Keys that are not integers.** Real inputs use strings such as email addresses. Keep a dictionary from each key to the next free index, then run the array-based structure on the indices. A dictionary-based parent map also works and grows as new keys appear.

```python
class KeyedDSU:
    """Union-find over hashable keys, creating sets on first sight."""

    def __init__(self):
        self.index: dict = {}
        self.dsu = DSU(0)

    def _id(self, key) -> int:
        if key not in self.index:
            self.index[key] = len(self.dsu.parent)
            self.dsu.parent.append(len(self.dsu.parent))
            self.dsu.rank.append(0)
            self.dsu.count += 1
        return self.index[key]

    def union(self, a, b) -> bool:
        return self.dsu.union(self._id(a), self._id(b))

    def connected(self, a, b) -> bool:
        return self.dsu.find(self._id(a)) == self.dsu.find(self._id(b))


k = KeyedDSU()
k.union("ana@example.com", "acct-1")
k.union("acct-1", "ana.work@example.com")
assert k.connected("ana@example.com", "ana.work@example.com")
assert not k.connected("ana@example.com", "bo@example.com")
assert k.dsu.count == 2                     # one group of 3, one of 1
```

Each operation is still amortised O(α(n)), plus an average O(1) dictionary lookup per key.

**Cycle detection in an undirected graph.** Process the edges one at a time. If an edge's two ends already have the same root, a path between them exists, so this edge closes a cycle. This is exactly the check Kruskal's algorithm uses to skip edges in lesson 24. It works only for undirected graphs. In a directed graph, the edges a→b, a→c and c→b would trip the check on the third edge, yet they contain no directed cycle.

## Worked example

**Problem.** A data centre has 6 servers, numbered 0 to 5. Cables are installed in this order: 0-1, 1-2, 3-4, 2-0, 4-5, 2-3. After each cable, report the number of separate networks. Also report the first cable that was redundant, meaning both ends were already connected, so adding it closed a loop.

**Step 1: set up.** `DSU(6)`, so `count = 6` and every server is its own root.

**Step 2: process cables.** For each cable u-v, compare `find(u)` and `find(v)`. Different roots: merge and decrease the count. Same root: the cable is redundant, which in graph terms is a cycle.

Here is the same idea on a smaller graph, as a table that fills in edge by edge:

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

Notice that edge 2-0 is flagged at the moment both ends already share root 0. The traversal never had to look for the loop explicitly.

**Step 3: trace the data centre.**

| Cable | find(u) | find(v) | Action | Networks |
|---|---|---|---|---|
| start | | | | 6 |
| 0-1 | 0 | 1 | merge, 1 under 0 | 5 |
| 1-2 | 0 | 2 | merge, 2 under 0 | 4 |
| 3-4 | 3 | 4 | merge, 4 under 3 | 3 |
| 2-0 | 0 | 0 | redundant: first loop | 3 |
| 4-5 | 3 | 5 | merge, 5 under 3 | 2 |
| 2-3 | 0 | 3 | merge, both rank 1, 3 under 0 | 1 |

**Step 4: code.**

```python
def network_report(n: int, cables: list[tuple[int, int]]):
    dsu = DSU(n)
    counts, first_redundant = [], None
    for u, v in cables:
        if not dsu.union(u, v) and first_redundant is None:
            first_redundant = (u, v)
        counts.append(dsu.count)
    return counts, first_redundant


counts, loop = network_report(6, [(0, 1), (1, 2), (3, 4), (2, 0), (4, 5), (2, 3)])
assert counts == [5, 4, 3, 3, 2, 1]
assert loop == (2, 0)
```

**Step 5: cost.** n elements and m cables give O(n) to initialise and O(m α(n)) for the unions: effectively **O(n + m)**. Space is **O(n)**. The same report with a BFS after every cable would cost O(m × (n + m)).

For the opening problem, 1,000,000 users, 5,000,000 friendships and 100,000 questions are about 5.1 million operations, each a few array reads: tens of millions of steps instead of 6 × 10¹¹.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Union-find with rank and compression | Effectively O(1) per operation; one array | Merge only; no path or distance info | Online connectivity, cycle checks, Kruskal |
| BFS or DFS per query | Gives the actual path and distances | O(V + E) per query | Few queries, or you need the path |
| Components labelled once by BFS | O(1) queries after O(V + E) work | Must relabel after each new edge | The graph is static |
| Union-find with union by size | Also tracks each set's size | One integer per element | You need "how big is my group?" |

Failure modes:

- **Deletions.** Union-find cannot undo a union. If edges can disappear, rebuild periodically, process deletions offline in reverse as unions, or use a dynamic connectivity structure.
- **Comparing parents instead of roots.** `parent[a] == parent[b]` is not the same as being connected; two nodes can have different parents and the same root. Always compare `find(a)` and `find(b)`.
- **Recursion on long paths.** A recursive `find` without union by rank can recurse n deep on its first call in Python. Use the iterative version or keep ranks.

## Common mistakes

- **Linking the original nodes instead of their roots:** `parent[a] = b` when a is not a root cuts a out of its tree and orphans the rest. Always link `find(a)` to `find(b)`.
- **Forgetting the "already connected" check:** merging a root with itself does nothing harmful, but the component count goes down when it should not. Return early when the roots match.
- **Increasing rank on every union:** rank grows only when two equal-rank roots merge. Growing it every time destroys the log n height bound.
- **Using union-find for directed graphs:** it models undirected connectivity. A directed cycle needs a DFS with colours or a topological sort (lesson 22).
- **Mapping string IDs on the fly without a dictionary:** keep a dict from each key, such as an email address, to an integer index, then run the array-based DSU on the integers.

## In an interview

Union-find shows up in "number of connected components", "redundant connection", "accounts merge", "number of islands" when land is added over time, "satisfiability of equality equations", "smallest string with swaps" and Kruskal's algorithm.

A strong answer recognises the signal (groups that only ever merge, plus "are these together?" questions), writes both optimisations from memory, states O(α(n)) amortised with Tarjan's result, and mentions that union-find cannot split sets.

Likely follow-ups:

- **"Why not just BFS?"** BFS is fine for one query on a static graph. With edges arriving between many queries, BFS repeats O(V + E) work each time, while union-find updates incrementally.
- **"What does rank mean after path compression?"** It is only an upper bound on height. Compression can make a tree shorter without lowering its rank, and that is fine for the analysis.
- **"How would you group accounts that share an email?"** Give each account an index, union an account with the first account seen for each of its emails, then collect accounts by `find(i)`. O((total emails) α(n)) plus sorting the output.

## Practice

1. A grid of 1,000 × 1,000 cells starts as water. Land cells are added one at a time, and after each addition you must report the number of islands (4-directionally connected land groups). Outline a solution and its cost.

> [!TIP]
> **Answer:** Map cell (r, c) to index r × 1,000 + c. When a cell becomes land, increase the island count by 1, then for each of its up to 4 land neighbours, union them; each successful union lowers the count by 1. Each addition is O(α(n)) with n = 1,000,000, so k additions cost O(k α(n)) plus O(n) to set up.

2. Given equations like "a == b" and "b != c" over single-letter variables, decide whether they can all be true at once. Why is union-find a good fit, and in what order do you process the equations?

> [!TIP]
> **Answer:** Equality is transitive, so equal variables form groups that only merge. First process every "==" as a union. Then check every "!=": if both sides share a root, the system is contradictory. Processing "!=" first would miss equalities that come later. With 26 letters the cost is O(e α(26)) for e equations.

3. Starting from 8 separate elements with union by rank, what is the smallest number of unions that can produce a root of rank 3? What is the tallest tree you can build?

> [!TIP]
> **Answer:** Rank 3 needs two rank-2 trees, each needing two rank-1 trees, each needing two single elements: 4 + 2 + 1 = 7 unions, using all 8 elements. The tallest tree has height 3 = log₂ 8, which matches the rule that rank r needs at least 2^r elements.

## Recap

- Each set is a tree with parent pointers going up; the root names the set.
- Two elements are connected exactly when `find` returns the same root for both.
- Union by rank attaches the lower-rank root under the higher one; height stays at most log₂ n.
- Path compression points every node on a `find` path straight at the root.
- Together they give O(α(n)) amortised time per operation (Tarjan, 1975), effectively constant.
- A union that finds the same root on both sides means the new edge closes a cycle.
- Union-find only merges; it cannot split sets or report paths.

## Further reading

- [Tarjan, Efficiency of a Good But Not Linear Set Union Algorithm (JACM, 1975)](https://doi.org/10.1145/321879.321884): the proof of the inverse Ackermann bound for path compression with balanced unions.
- [Tarjan and van Leeuwen, Worst-case Analysis of Set Union Algorithms (JACM, 1984)](https://doi.org/10.1145/62.2160): compares many linking and compression variants, including path halving and splitting.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the disjoint-sets chapter covers the forest implementation, both heuristics, and a full analysis.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): graph connectivity and minimum spanning trees, where union-find is used.
