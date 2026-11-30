---
title: "Minimum spanning trees"
subtitle: "Module 5: Graphs"
---

<!-- layout: title -->
# Minimum spanning trees
Connect everything at the lowest total cost.

???
This lesson is about building the cheapest network that connects every node. We will prove why greedy choices are safe with the cut property, then implement Kruskal's and Prim's algorithms.

---

<!-- layout: numbers -->
# Too many trees to check
- **6 offices**, **15** possible cables, **5** needed
- **1,296** spanning trees of 6 fully linked nodes
- **About 2.6 × 10²³** spanning trees for 20 nodes

???
A connected network without waste is a tree with V minus one edges. Cayley's formula says a complete graph on n nodes has n to the power n minus two spanning trees. That is over a thousand for six offices and astronomically many for twenty.

---

<!-- layout: diagram -->
# The example graph
```mermaid
flowchart LR
    A((A)) ---|"4"| B((B))
    A ---|"3"| C((C))
    B ---|"2"| C
    B ---|"5"| D((D))
    D ---|"6"| E((E))
    E ---|"1"| F((F))
```
Shown: the MST edges plus the rejected A-B.

???
This is the lesson's graph with only six of its nine edges drawn. The minimum spanning tree uses E-F, B-C, A-C, B-D and D-E for a total of seventeen. A-B is drawn because it is the edge Kruskal rejects: it would close a cycle with cheaper edges.

---

<!-- layout: statement -->
# The lightest edge across any cut is safe
Swap it in for another crossing edge and the tree never gets heavier.

???
Split the nodes into two groups. Any spanning tree must cross between them. If an MST skipped the lightest crossing edge, adding it creates a cycle that crosses the cut again somewhere else. Removing that other edge keeps a spanning tree and cannot add weight.

---

<!-- layout: diagram -->
# A cut in the example
```mermaid
flowchart LR
    subgraph X["Group X"]
        A((A))
        B((B))
        C((C))
    end
    subgraph Y["Group Y"]
        D((D))
        E((E))
        F((F))
    end
    B ---|"5"| D
    C ---|"7"| D
    C ---|"8"| E
```
Crossing edges 5, 7, 8: B-D is safe.

???
Take A, B and C on one side and D, E and F on the other. Three edges cross, weighing five, seven and eight. The cut property says the five-weight edge from B to D belongs to some minimum spanning tree, and here it belongs to the only one.

---

<!-- layout: section -->
# Kruskal's algorithm
Cheapest edge first, skip cycles.

???
Kruskal published this in 1956. It applies the cut property to whole components at a time.

---

<!-- layout: code -->
# Kruskal with union-find
```python
def kruskal(nodes, edges):
    dsu = DSU(nodes)
    total, tree = 0, []
    for u, v, w in sorted(edges, key=lambda e: e[2]):
        if dsu.union(u, v):          # different components?
            total += w
            tree.append((u, v, w))
            if len(tree) == len(nodes) - 1:
                break
    return total, tree
```

???
Sort the edges, then walk them in order. Union returns false when both ends are already in one component, which means the edge would close a cycle. The sort costs E log E, which is E log V, and union-find is effectively constant per edge.

---

<!-- layout: anim -->
# Components merge, cycles are refused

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

Badges show union-find components.

???
E-F, B-C and A-C are accepted and build two components. A-B is cheap, but A and B are already together, so it is rejected. B-D and D-E then join everything, and after five edges we stop with a total of seventeen.

---

<!-- layout: anim -->
# Kruskal's decision log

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

Each decision depends only on the current components.

???
The same run as a table. Four accepts, one reject, then the fifth accept completes the tree. The edges C-D, C-E and D-F are never examined because the tree already has V minus one edges.

---

<!-- layout: section -->
# Prim's algorithm
Grow one tree from a start node.

???
Prim described this at Bell Labs in 1957, though Jarník had an equivalent method in 1930. It applies the cut property to the cut between the tree and everything else.

---

<!-- layout: anim -->
# Prim grows the tree from A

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

A key is an outside node's cheapest edge into the tree.

???
From A, the cheapest crossing edge goes to C. Adding C lowers B's key to two, so B comes next. The stale entry for B at four is skipped later. D, E and F follow, and the total is seventeen, the same as Kruskal.

---

<!-- layout: compare -->
# Kruskal or Prim?
## Kruskal
- Works on an edge list
- O(E log V), sort dominates
- Natural minimum spanning forest
## Prim
- Works on adjacency lists
- O(E log V) with a heap
- O(V²) array version for dense graphs

???
Both are correct and both are O of E log V on sparse graphs. For a complete graph, such as points in a plane, the array version of Prim at O of V squared avoids building and sorting all the edges.

---

<!-- layout: numbers -->
# Worked example: six offices
- **15** possible links by Manhattan distance
- **5** links chosen by dense Prim
- **27 units**, 2.7 km of cable (illustrative)

???
With six offices on a street grid, every pair can be linked, so we use Prim with an array. Starting at office zero, it adds offices one, two, five, three and four, for twenty-seven units of a hundred metres each.

---

<!-- layout: bullets -->
# Common mistakes
- Using the MST for shortest routes between two nodes
- Accepting edges without the union-find cycle check
- Writing `key[v] = key[u] + w` in Prim
- Expecting a unique tree when weights tie

???
The MST minimises total weight, not any single path. Without the cycle check, Kruskal accepts too many edges. Prim's key is one edge weight, not a distance. And with ties, totals are unique but edge sets may differ.

---

<!-- layout: quiz -->
# Weights are distinct. Kruskal and Prim return different edge sets. What follows?
- Both are fine; MSTs are never unique
- One implementation has a bug (correct)
- Prim is wrong because it ignores global order
- Kruskal is wrong because sorting loses information

???
With distinct weights the MST is unique, which follows from the cut property. So two correct implementations must return the same edges. A difference means a bug, often a missing reverse edge in Prim's adjacency list.

---

<!-- layout: recap -->
# Recap
- Spanning tree: V − 1 edges, connected, no cycle
- Cut property: lightest crossing edge is safe
- Kruskal: sort plus union-find, O(E log V)
- Prim: grow with a heap, O(E log V), or O(V²) dense
- MST minimises total weight, not path length

???
Greedy works here because of the cut property. Kruskal and Prim are two ways of applying it. Next lesson, we leave efficient graph algorithms and look at backtracking, the systematic way to search spaces that really are exponential.
