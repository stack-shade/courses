---
title: "Minimum spanning trees"
slug: "24-minimum-spanning-trees"
number: 24
module: "graphs"
summary: "Connect every node at the lowest total cost with Kruskal's or Prim's algorithm, and see why the cut property makes greedy choices safe."
objectives:
  - "Implement Kruskal with union-find and Prim with a heap"
  - "Explain the cut property and use it to argue correctness"
  - "Apply spanning trees to network design and clustering problems"
prerequisites: ["20-union-find", "14-heaps-and-priority-queues", "23-shortest-paths"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Kruskal, J. B. (1956). On the shortest spanning subtree of a graph and the traveling salesman problem. Proceedings of the AMS 7(1)"
    url: "https://doi.org/10.1090/S0002-9939-1956-0078686-7"
  - title: "Prim, R. C. (1957). Shortest connection networks and some generalizations. Bell System Technical Journal 36(6)"
    url: "https://doi.org/10.1002/j.1538-7305.1957.tb01515.x"
  - title: "Introduction to Algorithms, 4th edition (CLRS): minimum spanning trees"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A company has 6 offices and wants to link them with private fibre so every office can reach every other, directly or through other offices. Each possible link has a cost to lay. Linking every pair would need 15 cables. You only need enough to keep everything connected, and you want the cheapest such set.

The cheapest connected set never contains a cycle: if it did, you could remove the most expensive cable on the cycle and stay connected for less. So the answer is a tree that touches every node, a **spanning tree**, with exactly V − 1 = 5 edges.

How many spanning trees are there to choose from? If every pair of offices can be linked, Cayley's formula says n^(n−2): 6⁴ = 1,296 for 6 offices, and 20¹⁸ ≈ 2.6 × 10²³ for 20. Checking them all is out.

A **minimum spanning tree (MST)** is a spanning tree with the smallest total weight. Two greedy algorithms find one: Kruskal's (1956) in O(E log E) and Prim's (1957) in O(E log V) with a heap. Both are short, and both are correct for the same reason, the cut property.

## Mental model

Think of it as buying cables from cheapest to dearest, but refusing any cable that only links two offices that are already connected.

```mermaid
flowchart LR
    A((A)) ---|"4"| B((B))
    A ---|"3"| C((C))
    B ---|"2"| C
    B ---|"5"| D((D))
    C ---|"7"| D
    C ---|"8"| E((E))
    D ---|"6"| E
    D ---|"9"| F((F))
    E ---|"1"| F
```

This is the graph used throughout the lesson. Notice that it has 9 edges and 6 nodes, so the MST keeps 5 edges and drops 4. The dropped ones are A-B (4), C-D (7), C-E (8) and D-F (9). Each of them would close a cycle with cheaper edges.

Three facts define the territory:

- A spanning tree of V nodes has exactly V − 1 edges, is connected and has no cycle.
- If all edge weights are distinct, the MST is unique. With ties, several MSTs can exist, but they all have the same total weight.
- Weights can be negative. Unlike Dijkstra, MST algorithms only compare weights; they never add them along a path.

## The cut property

Why is greedy safe here when it fails for so many other problems? Split the nodes into two non-empty groups, any way you like. That split is a **cut**. Edges with one end in each group **cross** the cut.

**Cut property:** for any cut, a lightest edge crossing it belongs to some MST. If it is the unique lightest crossing edge, it belongs to every MST.

```mermaid
flowchart LR
    subgraph left["Group X"]
        A((A))
        B((B))
        C((C))
    end
    subgraph right["Group Y"]
        D((D))
        E((E))
        F((F))
    end
    B ---|"5 lightest crossing"| D
    C ---|"7"| D
    C ---|"8"| E
```

Notice the three crossing edges for the cut {A, B, C} versus {D, E, F}: 5, 7 and 8. Any spanning tree must use at least one of them, or the two groups would be disconnected. The cut property says B-D (5) is a safe one to take.

**Proof by exchange.** Suppose an MST T does not contain the lightest crossing edge e = (u, v). Adding e to T creates a cycle. That cycle goes from u's side to v's side through e, so it must cross back somewhere else, through another crossing edge f. Remove f. The result is still a spanning tree, and it weighs T − w(f) + w(e) ≤ T, because e is a lightest crossing edge. So a spanning tree containing e is at least as cheap as T, which makes it an MST too.

Both algorithms are this proof applied over and over:

- **Kruskal** takes the globally lightest remaining edge that joins two different components. Use the cut "this component versus everything else": the edge crosses it, and nothing lighter does (all lighter edges were already handled).
- **Prim** keeps one growing tree. The cut is "tree versus everything else", and it always adds the lightest edge crossing it.

There is a mirror image, the **cycle property**: the unique heaviest edge on any cycle is in no MST. That is why Kruskal can reject an edge that closes a cycle without a second thought.

## Kruskal's algorithm

Joseph Kruskal published his method in 1956, in a short note whose title also names the travelling salesman problem.

1. Sort all edges by weight.
2. Start with every node in its own component.
3. For each edge in order: if its ends are in different components, accept it and merge the components; otherwise reject it.
4. Stop after V − 1 accepted edges.

```mermaid
flowchart TD
    S["Sort edges by weight"] --> N["Take next edge u-v"]
    N --> F{"find(u) == find(v)?"}
    F -->|"yes: same component"| R["Reject, it closes a cycle"]
    F -->|"no"| A["Accept, union(u, v)"]
    A --> D{"V - 1 edges?"}
    R --> N
    D -->|"no"| N
    D -->|"yes"| T["Done: MST"]
```

Notice that the only question asked per edge is whether its ends are already connected. "Are u and v already connected?" is exactly what union-find from lesson 20 answers in near-constant amortised time.

```python
import heapq
import itertools
import random

class DSU:
    """Union-find with path halving and union by size.
    find/union are O(alpha(V)) amortised, effectively constant."""
    def __init__(self, items):
        self.parent = {x: x for x in items}
        self.size = {x: 1 for x in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        return True

def kruskal(nodes, edges):
    """MST of an undirected graph. edges: (u, v, w).
    Returns (total, tree_edges), or None if the graph is disconnected.
    Time O(E log E) for the sort, which is O(E log V). Space O(V + E)."""
    dsu = DSU(nodes)
    total, tree = 0, []
    for u, v, w in sorted(edges, key=lambda e: e[2]):
        if dsu.union(u, v):
            total += w
            tree.append((u, v, w))
            if len(tree) == len(nodes) - 1:
                break
    return (total, tree) if len(tree) == len(nodes) - 1 else None

NODES = ["A", "B", "C", "D", "E", "F"]
EDGES = [("A", "B", 4), ("A", "C", 3), ("B", "C", 2), ("B", "D", 5), ("C", "D", 7),
         ("C", "E", 8), ("D", "E", 6), ("D", "F", 9), ("E", "F", 1)]
total, tree = kruskal(NODES, EDGES)
assert total == 17
assert tree == [("E", "F", 1), ("B", "C", 2), ("A", "C", 3), ("B", "D", 5), ("D", "E", 6)]
assert kruskal(["A", "B", "C"], [("A", "B", 1)]) is None
```

Here is the run. Badges show each node's component in the union-find structure.

```anim
{
  "type": "graph",
  "title": "Kruskal: cheapest safe edge first",
  "caption": "Badges show each node's union-find component. Edges are undirected.",
  "nodes": [
    {"id": "A", "label": "A", "col": 0, "row": 1},
    {"id": "B", "label": "B", "col": 1, "row": 0},
    {"id": "C", "label": "C", "col": 1, "row": 2},
    {"id": "D", "label": "D", "col": 3, "row": 0},
    {"id": "E", "label": "E", "col": 3, "row": 2},
    {"id": "F", "label": "F", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "A", "to": "B", "label": "4"},
    {"from": "A", "to": "C", "label": "3"},
    {"from": "B", "to": "C", "label": "2"},
    {"from": "B", "to": "D", "label": "5"},
    {"from": "C", "to": "D", "label": "7"},
    {"from": "C", "to": "E", "label": "8"},
    {"from": "D", "to": "E", "label": "6"},
    {"from": "D", "to": "F", "label": "9"},
    {"from": "E", "to": "F", "label": "1"}
  ],
  "frames": [
    {"active": [], "status": {"A": "{A}", "B": "{B}", "C": "{C}", "D": "{D}", "E": "{E}", "F": "{F}"}, "caption": "Sort the 9 edges by weight. Every node starts as its own component."},
    {"active": ["E", "F"], "edges": [["E", "F"]], "status": {"A": "{A}", "B": "{B}", "C": "{C}", "D": "{D}", "E": "{EF}", "F": "{EF}"}, "caption": "Edge E-F (1) joins two components. Accept. Tree weight 1."},
    {"active": ["B", "C"], "edges": [["E", "F"], ["B", "C"]], "status": {"A": "{A}", "B": "{BC}", "C": "{BC}", "D": "{D}", "E": "{EF}", "F": "{EF}"}, "caption": "Edge B-C (2) joins two components. Accept. Tree weight 3."},
    {"active": ["A", "C"], "edges": [["E", "F"], ["B", "C"], ["A", "C"]], "status": {"A": "{ABC}", "B": "{ABC}", "C": "{ABC}", "D": "{D}", "E": "{EF}", "F": "{EF}"}, "caption": "Edge A-C (3) joins two components. Accept. Tree weight 6."},
    {"active": ["A", "B"], "edges": [["E", "F"], ["B", "C"], ["A", "C"]], "status": {"A": "{ABC}", "B": "{ABC}", "C": "{ABC}", "D": "{D}", "E": "{EF}", "F": "{EF}"}, "caption": "Edge A-B (4): both ends already in one component. Reject, it would close a cycle."},
    {"active": ["B", "D"], "edges": [["E", "F"], ["B", "C"], ["A", "C"], ["B", "D"]], "status": {"A": "{ABCD}", "B": "{ABCD}", "C": "{ABCD}", "D": "{ABCD}", "E": "{EF}", "F": "{EF}"}, "caption": "Edge B-D (5) joins two components. Accept. Tree weight 11."},
    {"active": ["D", "E"], "edges": [["E", "F"], ["B", "C"], ["A", "C"], ["B", "D"], ["D", "E"]], "status": {"A": "{ABCDEF}", "B": "{ABCDEF}", "C": "{ABCDEF}", "D": "{ABCDEF}", "E": "{ABCDEF}", "F": "{ABCDEF}"}, "caption": "Edge D-E (6) joins two components. Accept. Tree weight 17. Five edges: done."}
  ]
}
```

Notice frame 5. A-B costs only 4, but A and B are already in the component {ABC} through A-C and B-C, so A-B would close a cycle and is rejected. The algorithm stops after D-E because 5 = V − 1 edges are in, so C-D, C-E and D-F are never even examined.

The same decisions as a log:

```anim
{
  "type": "table",
  "title": "Kruskal's edge log",
  "columns": ["edge", "weight", "decision", "tree weight"],
  "frames": [
    {"rows": [["E-F", 1, "accept", "1"]], "highlightRows": [0], "caption": "E-F weight 1: accept, tree weight now 1."},
    {"rows": [["E-F", 1, "accept", "1"], ["B-C", 2, "accept", "3"]], "highlightRows": [1], "caption": "B-C weight 2: accept, tree weight now 3."},
    {"rows": [["E-F", 1, "accept", "1"], ["B-C", 2, "accept", "3"], ["A-C", 3, "accept", "6"]], "highlightRows": [2], "caption": "A-C weight 3: accept, tree weight now 6."},
    {"rows": [["E-F", 1, "accept", "1"], ["B-C", 2, "accept", "3"], ["A-C", 3, "accept", "6"], ["A-B", 4, "reject", "cycle"]], "highlightRows": [3], "caption": "A-B weight 4: reject, both ends already connected."},
    {"rows": [["E-F", 1, "accept", "1"], ["B-C", 2, "accept", "3"], ["A-C", 3, "accept", "6"], ["A-B", 4, "reject", "cycle"], ["B-D", 5, "accept", "11"]], "highlightRows": [4], "caption": "B-D weight 5: accept, tree weight now 11."},
    {"rows": [["E-F", 1, "accept", "1"], ["B-C", 2, "accept", "3"], ["A-C", 3, "accept", "6"], ["A-B", 4, "reject", "cycle"], ["B-D", 5, "accept", "11"], ["D-E", 6, "accept", "17"]], "highlightRows": [5], "caption": "D-E weight 6: accept, tree weight now 17. Stop at V - 1 = 5 edges."}
  ]
}
```

Notice that the decision for each edge depends only on the components at that moment, not on the edge's weight compared with others. The sort already took care of the order.

**Cost.** Sorting is O(E log E). Since E ≤ V², log E ≤ 2 log V, so this is O(E log V). The union-find work is O(E × α(V)), where α is the inverse Ackermann function, at most 4 for any practical input size. The sort dominates.

### Using the cut property by hand

You can check any single Kruskal decision without running the algorithm. Take the moment B-D (5) was accepted. The components were {A, B, C}, {D} and {E, F}. Cut {A, B, C} from the rest. The crossing edges are B-D 5, C-D 7 and C-E 8, and B-D is the lightest, so the cut property says it is safe. Now take A-B (4), which was rejected. A, B and C were already joined by B-C (2) and A-C (3), so A-B is the heaviest edge on the cycle A-B-C. By the cycle property it is in no MST.

Kruskal also degrades gracefully. If the graph is disconnected, remove the early stop and let it scan every edge. It then returns a **minimum spanning forest**: one MST per connected piece, which is what clustering and "how many separate networks" questions need.

## Prim's algorithm

Robert Prim described this method at Bell Labs in 1957; Vojtěch Jarník had published an equivalent one in 1930, and Dijkstra's 1959 paper gives it too. It grows a single tree from any start node.

1. Put the start node in the tree. Push its edges onto a min-heap keyed by weight.
2. Pop the lightest edge. If its far end is already in the tree, skip it (stale). Otherwise add that node and edge, then push the new node's edges to outside nodes.
3. Stop when the tree has V nodes.

```python
def prim(graph, start):
    """MST weight and edges from start. graph: {u: [(v, w), ...]}, undirected.
    Lazy heap version: time O(E log V), space O(V + E).
    Returns None if some node is unreachable."""
    in_tree = {start}
    tree, total = [], 0
    heap = [(w, start, v) for v, w in graph[start]]
    heapq.heapify(heap)
    while heap and len(in_tree) < len(graph):
        w, u, v = heapq.heappop(heap)
        if v in in_tree:
            continue                          # stale: both ends already inside
        in_tree.add(v)
        tree.append((u, v, w))
        total += w
        for x, wx in graph[v]:
            if x not in in_tree:
                heapq.heappush(heap, (wx, v, x))
    return (total, tree) if len(in_tree) == len(graph) else None

GRAPH = {n: [] for n in NODES}
for u, v, w in EDGES:
    GRAPH[u].append((v, w))
    GRAPH[v].append((u, w))
p_total, p_tree = prim(GRAPH, "A")
assert p_total == 17
assert [(u, v) for u, v, _ in p_tree] == [("A", "C"), ("C", "B"), ("B", "D"), ("D", "E"), ("E", "F")]
```

On the same graph, starting from A. Each outside node's badge is its **key**, the cheapest edge connecting it to the tree so far:

```anim
{
  "type": "graph",
  "title": "Prim: grow one tree from A",
  "caption": "Badges show each outside node's key: its cheapest edge into the tree.",
  "nodes": [
    {"id": "A", "label": "A", "col": 0, "row": 1},
    {"id": "B", "label": "B", "col": 1, "row": 0},
    {"id": "C", "label": "C", "col": 1, "row": 2},
    {"id": "D", "label": "D", "col": 3, "row": 0},
    {"id": "E", "label": "E", "col": 3, "row": 2},
    {"id": "F", "label": "F", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "A", "to": "B", "label": "4"},
    {"from": "A", "to": "C", "label": "3"},
    {"from": "B", "to": "C", "label": "2"},
    {"from": "B", "to": "D", "label": "5"},
    {"from": "C", "to": "D", "label": "7"},
    {"from": "C", "to": "E", "label": "8"},
    {"from": "D", "to": "E", "label": "6"},
    {"from": "D", "to": "F", "label": "9"},
    {"from": "E", "to": "F", "label": "1"}
  ],
  "frames": [
    {"active": ["A"], "status": {"A": "key 0"}, "caption": "Start the tree at A. The heap holds (0, A)."},
    {"active": ["A", "B", "C"], "edges": [], "status": {"A": "in tree", "B": "key 4", "C": "key 3"}, "caption": "Add A. Its edges set keys: B 4, C 3."},
    {"active": ["C", "B", "D", "E"], "edges": [["A", "C"]], "status": {"A": "in tree", "B": "key 2", "C": "in tree", "D": "key 7", "E": "key 8"}, "caption": "Add C via A-C (3). Tree weight 3. Lower keys: B 2, D 7, E 8."},
    {"active": ["B", "D"], "edges": [["A", "C"], ["B", "C"]], "status": {"A": "in tree", "B": "in tree", "C": "in tree", "D": "key 5", "E": "key 8"}, "caption": "Add B via C-B (2). Tree weight 5. Lower keys: D 5."},
    {"active": ["B"], "edges": [["A", "C"], ["B", "C"]], "status": {"A": "in tree", "B": "in tree", "C": "in tree", "D": "key 5", "E": "key 8"}, "caption": "Pop (4, B). B is already in the tree. Skip the stale entry."},
    {"active": ["D", "E", "F"], "edges": [["A", "C"], ["B", "C"], ["B", "D"]], "status": {"A": "in tree", "B": "in tree", "C": "in tree", "D": "in tree", "E": "key 6", "F": "key 9"}, "caption": "Add D via B-D (5). Tree weight 10. Lower keys: E 6, F 9."},
    {"active": ["E", "F"], "edges": [["A", "C"], ["B", "C"], ["B", "D"], ["D", "E"]], "status": {"A": "in tree", "B": "in tree", "C": "in tree", "D": "in tree", "E": "in tree", "F": "key 1"}, "caption": "Add E via D-E (6). Tree weight 16. Lower keys: F 1."},
    {"active": ["F"], "edges": [["A", "C"], ["B", "C"], ["B", "D"], ["D", "E"], ["E", "F"]], "status": {"A": "in tree", "B": "in tree", "C": "in tree", "D": "in tree", "E": "in tree", "F": "in tree"}, "caption": "Add F via E-F (1). Tree weight 17. All 6 nodes in: total 17, same as Kruskal."}
  ]
}
```

Notice that Prim adds edges in a different order from Kruskal, A-C first and E-F last, yet ends with the same 5 edges and the same total of 17. With distinct weights the MST is unique, so any correct algorithm must agree.

**Cost.** Each edge is pushed at most twice (once from each end), so the heap holds O(E) entries and each operation is O(log E) = O(log V). Total O(E log V). For a dense graph where E is close to V², a version without a heap, which scans an array of keys to pick the minimum each time, is O(V²) and beats the heap. The worked example uses it.

## Worked example

Six offices sit on a city grid. Cable runs along streets, so the cost to link two offices is their Manhattan distance |x₁ − x₂| + |y₁ − y₂|, in units of 100 m (illustrative). Office positions: O0 (0, 0), O1 (4, 1), O2 (1, 5), O3 (6, 6), O4 (9, 2), O5 (3, 8). What is the cheapest network?

**Step 1: model it.** Every pair can be linked, so this is a complete graph: 6 × 5 / 2 = 15 edges. The graph is dense, so use the O(V²) array version of Prim and never build the edge list.

**Step 2: compute a few distances.** O0-O1 = 4 + 1 = 5. O0-O2 = 1 + 5 = 6. O2-O5 = 2 + 3 = 5. O3-O5 = 3 + 2 = 5. O1-O4 = 5 + 1 = 6. O2-O3 = 5 + 1 = 6.

**Step 3: run Prim from O0.** All keys start at infinity except O0 at 0.

| Step | Add | Via | Cost | Tree total | Keys after the update |
|---|---|---|---|---|---|
| 1 | O0 | start | 0 | 0 | O1 5, O2 6, O3 12, O4 11, O5 11 |
| 2 | O1 | O0 | 5 | 5 | O2 6, O3 7, O4 6, O5 8 |
| 3 | O2 | O0 | 6 | 11 | O3 6, O4 6, O5 5 |
| 4 | O5 | O2 | 5 | 16 | O3 5, O4 6 |
| 5 | O3 | O5 | 5 | 21 | O4 6 |
| 6 | O4 | O1 | 6 | 27 | none |

In step 3, O2 and O4 are tied at key 6; the code picks the lower index, O2. Either choice leads to an MST of the same weight.

**Step 4: answer.** The network uses O0-O1, O0-O2, O2-O5, O5-O3 and O1-O4, for 27 units, 2.7 km of cable.

```python
def min_cable(points):
    """MST weight over Manhattan distances. Dense Prim with an array:
    O(V^2) time, O(V) space; no edge list is built."""
    n = len(points)
    INF = float("inf")
    key = [INF] * n
    key[0] = 0
    in_tree = [False] * n
    total = 0
    for _ in range(n):
        u = min((i for i in range(n) if not in_tree[i]), key=key.__getitem__)
        in_tree[u] = True
        total += key[u]
        for v in range(n):
            if not in_tree[v]:
                d = abs(points[u][0] - points[v][0]) + abs(points[u][1] - points[v][1])
                if d < key[v]:
                    key[v] = d
    return total

OFFICES = [(0, 0), (4, 1), (1, 5), (6, 6), (9, 2), (3, 8)]
assert min_cable(OFFICES) == 27

# cross-check Kruskal, heap Prim and dense Prim against brute force on random graphs
def brute_mst(nodes, edges):
    best = None
    for combo in itertools.combinations(edges, len(nodes) - 1):
        d = DSU(nodes)
        if all(d.union(u, v) for u, v, _ in combo):
            w = sum(e[2] for e in combo)
            best = w if best is None else min(best, w)
    return best

rng = random.Random(24)
for _ in range(150):
    n = rng.randint(2, 6)
    pts = [(rng.randint(0, 9), rng.randint(0, 9)) for _ in range(n)]
    es = [(i, j, abs(pts[i][0] - pts[j][0]) + abs(pts[i][1] - pts[j][1]))
          for i in range(n) for j in range(i + 1, n)]
    g = {i: [] for i in range(n)}
    for i, j, w in es:
        g[i].append((j, w))
        g[j].append((i, w))
    want = brute_mst(list(range(n)), es)
    assert kruskal(list(range(n)), es)[0] == want == prim(g, 0)[0] == min_cable(pts)
```

The last loop checks all three implementations against brute force, which tries every set of V − 1 edges.

### Beyond cables

MSTs show up wherever "connect everything cheaply" or "group similar things" appears:

- **Clustering.** Build the MST of the points, then delete the k − 1 heaviest MST edges. The remaining components are k clusters with the largest possible minimum gap between clusters. This is single-linkage clustering.
- **Approximating a tour.** For a travelling salesman tour whose distances obey the triangle inequality, walking around the MST and skipping repeated cities gives a tour at most twice the optimum. Kruskal's 1956 title already names the travelling salesman problem.
- **Bottleneck paths.** In an MST, the path between two nodes minimises the heaviest edge used, over all paths in the original graph.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Kruskal with union-find | Simple; works on an edge list; handles forests naturally | Needs all edges sorted, O(E log E) | Sparse graphs, edges given as a list, clustering |
| Prim with a heap | Grows from one node; adjacency list friendly | Stale heap entries; O(E log V) | Sparse graphs stored as adjacency lists |
| Prim with an array | O(V²), no heap, no edge list | Slower than heap versions on sparse graphs | Dense or complete graphs, such as points in a plane |
| Brute force over subsets | Obviously correct | Exponential | Testing on 6 nodes or fewer |

Failure modes to plan for:

- **Disconnected input.** No spanning tree exists. Kruskal ends with fewer than V − 1 edges and Prim cannot reach every node. Both functions above return None; a real tool should report the separate pieces (a **minimum spanning forest**).
- **Directed graphs.** The cut property and both algorithms assume undirected edges. The directed version, a minimum arborescence, needs a different algorithm (Chu-Liu/Edmonds).
- **Confusing MST with shortest paths.** The MST minimises total cable, not the distance between any particular pair. Two offices can be far apart inside the MST.

## Common mistakes

- **Using an MST to answer "shortest route from A to B":** the MST path can be much longer than the shortest path. Use Dijkstra for routes and MSTs for networks.
- **Forgetting to check for cycles in Kruskal:** accepting every cheap edge produces a cycle and too many edges. Accept only when `union` returns True.
- **Adding undirected edges once in Prim's adjacency list:** the tree cannot grow across edges stored only in the other direction. Add both directions.
- **Comparing Prim's keys to path distances:** Prim's key is one edge's weight, not the distance from the start. Writing `key[v] = key[u] + w` turns it into a broken Dijkstra.
- **Expecting a unique tree with tied weights:** the total is unique, the edge set may not be. Tests should compare totals, or break ties deterministically.

## In an interview

Common prompts: "minimum cost to connect all points", "connect all cities with the cheapest roads", "find edges that appear in every MST", "optimise water distribution with wells and pipes" (add a virtual node for the wells).

A strong answer names the structure (spanning tree, V − 1 edges, no cycle), picks Kruskal or Prim with a reason tied to density, cites the cut property for correctness, and gives the cost: O(E log V) for both, or O(V²) for dense Prim.

Likely follow-ups:

- **"Why does greedy work here?"** The cut property: the lightest edge across any cut is in some MST, proved by swapping it for another crossing edge on the cycle it would create.
- **"Points in the plane, n = 2,000. Which version?"** A complete graph has about 2 million edges. Dense Prim is O(V²) = 4 million steps with no edge list. Kruskal would build and sort 2 million edges first.
- **"How do you find edges in every MST?"** An edge is in every MST if removing it raises the MST weight (or disconnects the graph). With distinct weights, every MST edge qualifies.

## Practice

1. Graph: S-A 1, A-B 1, S-B 1.5. Compare the MST with the shortest-path tree from S.

> [!TIP]
> **Answer:** The MST takes S-A and A-B for a total of 2. The shortest-path tree from S takes S-A (distance 1) and S-B (distance 1.5), total 2.5. In the MST, B is 2 away from S, not 1.5. The two trees optimise different things.

2. All edge weights in a connected graph are distinct. Prove the MST is unique, using the cut property.

> [!TIP]
> **Answer:** Suppose two different MSTs T1 and T2 exist. Let e be the lightest edge that is in exactly one of them, say T1. Removing e from T1 splits the nodes into two groups, a cut, and e is T1's only edge across it. The path in T2 between e's endpoints must cross that cut through some edge f. f is not in T1, so f is in T2 only, and w(f) > w(e) because e is the lightest such edge and weights are distinct. Then T2 − f + e is a spanning tree lighter than T2, which contradicts T2 being minimum.

3. You have 300 customer locations and want 4 delivery zones that keep different zones as far apart as possible. How do you use an MST?

> [!TIP]
> **Answer:** Build the MST of the locations (dense Prim, O(V²) = 90,000 distance computations). Remove the 3 heaviest MST edges. The 4 remaining components are the zones, and the smallest gap between any two zones is as large as it can be.

## Recap

- A spanning tree connects all V nodes with V − 1 edges and no cycle; an MST is the cheapest one.
- The cut property makes greedy safe: the lightest edge crossing any cut belongs to some MST.
- Kruskal (1956) sorts edges and uses union-find to skip cycle-closing edges: O(E log V).
- Prim (1957) grows one tree from a start node with a heap: O(E log V), or O(V²) with an array for dense graphs.
- Distinct weights give a unique MST; ties give equal totals with possibly different edges.
- MSTs minimise total weight, not path lengths; use Dijkstra for routes.

## Further reading

- [Kruskal (1956), On the shortest spanning subtree of a graph and the traveling salesman problem](https://doi.org/10.1090/S0002-9939-1956-0078686-7): the original sorted-edges construction.
- [Prim (1957), Shortest connection networks and some generalizations](https://doi.org/10.1002/j.1538-7305.1957.tb01515.x): the grow-one-tree method, motivated by telephone network design.
- [Introduction to Algorithms, 4th edition (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the minimum spanning trees chapter, with the generic safe-edge argument behind both algorithms.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): course materials on graphs, greedy algorithms and union-find.
