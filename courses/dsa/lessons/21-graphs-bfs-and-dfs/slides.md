---
title: "Graphs, BFS and DFS"
subtitle: "Module 5: Graphs"
---

<!-- layout: title -->
# Graphs, BFS and DFS
Two traversals that visit each node once and answer a surprising number of questions.

???
This lesson starts the graphs module. We will store a graph in code, explore it with breadth-first and depth-first search, and see that grids are graphs in disguise. Every later algorithm in the module builds on these two traversals.

---

<!-- layout: numbers -->
# Fewest moves for a warehouse robot
- **10⁶ cells** on a 1,000 by 1,000 floor
- **Over 10⁹** routes even on a 10 by 10 open floor
- **About 4 × 10⁶** neighbour checks for one BFS

???
Enumerating routes is hopeless: the count explodes even on a tiny floor. Breadth-first search touches each cell once and checks at most four neighbours, so a million cells costs a few million cheap steps.

---

<!-- layout: diagram -->
# Same loop, different frontier
```mermaid
flowchart LR
    S["Start"] --> Q{"Frontier?"}
    Q -->|"queue"| B["BFS: layers 0, 1, 2"]
    Q -->|"stack"| D["DFS: one branch deep"]
    B --> U["O(V + E)"]
    D --> U
```
A queue gives ripples; a stack gives a caver with string.

???
The only real difference between the two searches is the data structure holding the frontier. A queue processes the oldest discovery first, so the search spreads in rings. A stack processes the newest first, so the search dives down one path and backs up at dead ends.

---

<!-- layout: compare -->
# Adjacency list or matrix?
## Adjacency list
- **O(V + E)** memory
- Neighbour scan costs the node's degree
- Default for sparse real graphs
## Adjacency matrix
- **O(V²)** memory
- O(1) "is u-v an edge?"
- Only for dense graphs with small V

???
Most real graphs are sparse: each node touches a handful of others. A million-node graph with four million edges is about eight million list entries, but a matrix would need a trillion cells. Use the list unless you have a dense graph and need constant-time edge checks.

---

<!-- layout: section -->
# Breadth-first search
Layer by layer from the start.

???
First, breadth-first search. It is the tool for fewest steps whenever every edge costs the same.

---

<!-- layout: code -->
# BFS in ten lines
```python
def bfs(graph, start):
    dist = {start: 0}
    queue = deque([start])
    while queue:
        u = queue.popleft()
        for v in graph[u]:
            if v not in dist:       # mark on enqueue
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist
```

???
The distance map doubles as the visited set. The key detail is marking a node when it is enqueued, so it can never enter the queue twice. Each node is queued once and each edge scanned twice, so this is O of V plus E time and O of V space.

---

<!-- layout: anim -->
# Watch the frontier grow

```anim
{
  "type": "graph",
  "title": "BFS from A: the frontier grows one layer at a time",
  "caption": "Undirected graph; arrows only show how each edge is drawn.",
  "nodes": [
    {"id": "A", "label": "A", "col": 0, "row": 1},
    {"id": "B", "label": "B", "col": 1, "row": 0},
    {"id": "C", "label": "C", "col": 1, "row": 2},
    {"id": "D", "label": "D", "col": 2, "row": 0},
    {"id": "E", "label": "E", "col": 2, "row": 2},
    {"id": "F", "label": "F", "col": 3, "row": 1},
    {"id": "G", "label": "G", "col": 4, "row": 0},
    {"id": "H", "label": "H", "col": 4, "row": 2}
  ],
  "edges": [
    {"from": "A", "to": "B"},
    {"from": "A", "to": "C"},
    {"from": "B", "to": "D"},
    {"from": "C", "to": "E"},
    {"from": "D", "to": "F"},
    {"from": "E", "to": "F"},
    {"from": "F", "to": "G"},
    {"from": "E", "to": "H"},
    {"from": "G", "to": "H"}
  ],
  "frames": [
    {"active": ["A"], "status": {"A": "d=0"}, "caption": "Start at A with distance 0. The queue holds only A."},
    {"active": ["A", "B", "C"], "edges": [["A", "B"], ["A", "C"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1"}, "caption": "Pop A. Discover B, C at distance 1. Queue: B C."},
    {"active": ["B", "D"], "edges": [["A", "B"], ["A", "C"], ["B", "D"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2"}, "caption": "Pop B. Discover D at distance 2. Queue: C D."},
    {"active": ["C", "E"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2"}, "caption": "Pop C. Discover E at distance 2. Queue: D E."},
    {"active": ["D", "F"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"], ["D", "F"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2", "F": "d=3"}, "caption": "Pop D. Discover F at distance 3. Queue: E F."},
    {"active": ["E", "H"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"], ["D", "F"], ["E", "H"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2", "F": "d=3", "H": "d=3"}, "caption": "Pop E. Discover H at distance 3. Queue: F H."},
    {"active": ["F", "G"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"], ["D", "F"], ["E", "H"], ["F", "G"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2", "F": "d=3", "H": "d=3", "G": "d=4"}, "caption": "Pop F. Discover G at distance 4. Queue: H G."},
    {"active": ["H"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"], ["D", "F"], ["E", "H"], ["F", "G"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2", "F": "d=3", "H": "d=3", "G": "d=4"}, "caption": "Pop H. All neighbours already seen. Queue: G."},
    {"active": ["G"], "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "E"], ["D", "F"], ["E", "H"], ["F", "G"]], "status": {"A": "d=0", "B": "d=1", "C": "d=1", "D": "d=2", "E": "d=2", "F": "d=3", "H": "d=3", "G": "d=4"}, "caption": "Pop G. Queue empty. Every node now has its fewest-edges distance from A."}
  ]
}
```

Badges are fewest-edge distances from A.

???
We start with A at distance zero. Popping A discovers B and C at distance one. Every distance-one node leaves the queue before any distance-two node, so distances come out in order. When G is popped the queue is empty and every badge is final.

---

<!-- layout: statement -->
# BFS distances count edges, not kilometres
With unequal edge weights you need Dijkstra instead.

???
The correctness argument relies on every edge adding exactly one. If edges carry different costs, BFS still runs and still returns numbers, but they are fewest hops, not cheapest routes. Lesson twenty-three fixes that.

---

<!-- layout: section -->
# Depth-first search
Go deep, back up at dead ends.

???
Now depth-first search. It is the tool for reachability, components, and anything that needs the structure of the search, such as ordering or cycle detection.

---

<!-- layout: anim -->
# DFS discovery order

```anim
{
  "type": "graph",
  "title": "DFS from A: discovery order",
  "caption": "Neighbours are tried in alphabetical order.",
  "nodes": [
    {"id": "A", "label": "A", "col": 0, "row": 1},
    {"id": "B", "label": "B", "col": 1, "row": 0},
    {"id": "C", "label": "C", "col": 1, "row": 2},
    {"id": "D", "label": "D", "col": 2, "row": 0},
    {"id": "E", "label": "E", "col": 2, "row": 2},
    {"id": "F", "label": "F", "col": 3, "row": 1},
    {"id": "G", "label": "G", "col": 4, "row": 0},
    {"id": "H", "label": "H", "col": 4, "row": 2}
  ],
  "edges": [
    {"from": "A", "to": "B"},
    {"from": "A", "to": "C"},
    {"from": "B", "to": "D"},
    {"from": "C", "to": "E"},
    {"from": "D", "to": "F"},
    {"from": "E", "to": "F"},
    {"from": "F", "to": "G"},
    {"from": "E", "to": "H"},
    {"from": "G", "to": "H"}
  ],
  "frames": [
    {"active": ["A"], "edges": [], "status": {"A": "#1"}, "caption": "Visit A first. It gets discovery number 1."},
    {"active": ["B", "A"], "edges": [["A", "B"]], "status": {"A": "#1", "B": "#2"}, "caption": "From A go deeper to unvisited B, discovery #2."},
    {"active": ["D", "B"], "edges": [["A", "B"], ["B", "D"]], "status": {"A": "#1", "B": "#2", "D": "#3"}, "caption": "From B go deeper to unvisited D, discovery #3."},
    {"active": ["F", "D"], "edges": [["A", "B"], ["B", "D"], ["D", "F"]], "status": {"A": "#1", "B": "#2", "D": "#3", "F": "#4"}, "caption": "From D go deeper to unvisited F, discovery #4."},
    {"active": ["E", "F"], "edges": [["A", "B"], ["B", "D"], ["D", "F"], ["E", "F"]], "status": {"A": "#1", "B": "#2", "D": "#3", "F": "#4", "E": "#5"}, "caption": "From F go deeper to unvisited E, discovery #5."},
    {"active": ["C", "E"], "edges": [["A", "B"], ["B", "D"], ["D", "F"], ["E", "F"], ["C", "E"]], "status": {"A": "#1", "B": "#2", "D": "#3", "F": "#4", "E": "#5", "C": "#6"}, "caption": "From E go deeper to unvisited C, discovery #6."},
    {"active": ["H", "E"], "edges": [["A", "B"], ["B", "D"], ["D", "F"], ["E", "F"], ["C", "E"], ["E", "H"]], "status": {"A": "#1", "B": "#2", "D": "#3", "F": "#4", "E": "#5", "C": "#6", "H": "#7"}, "caption": "C finished, so back up to E. Go deeper to H, discovery #7."},
    {"active": ["G", "H"], "edges": [["A", "B"], ["B", "D"], ["D", "F"], ["E", "F"], ["C", "E"], ["E", "H"], ["G", "H"]], "status": {"A": "#1", "B": "#2", "D": "#3", "F": "#4", "E": "#5", "C": "#6", "H": "#7", "G": "#8"}, "caption": "From H go deeper to unvisited G, discovery #8."},
    {"active": [], "edges": [["A", "B"], ["B", "D"], ["D", "F"], ["E", "F"], ["C", "E"], ["E", "H"], ["G", "H"]], "status": {"A": "1/16", "B": "2/15", "D": "3/14", "F": "4/13", "E": "5/12", "C": "6/7", "H": "8/11", "G": "9/10"}, "caption": "Done. Badges show discovery/finish times. A is open from 1 to 16 and contains every other interval."}
  ]
}
```

Intervals nest: each child's interval sits inside its parent's.

???
From A, DFS dives to B, D, F, E and C. C is a dead end, so DFS finishes it and backs up to E, the latest node with an unexplored edge. The final badges show discovery and finish times, and every child's interval nests inside its parent's. Lesson twenty-two uses those finish times.

---

<!-- layout: bullets -->
# Recursive or iterative DFS?
- Python's default recursion limit is about **1,000** frames
- A long path raises `RecursionError` in recursive DFS
- Explicit stack: no limit, same O(V + E) time
- Mark on pop to match recursive order

???
Recursion is the shortest code, but Python stops at around a thousand nested calls by default. On large graphs, use an explicit stack. If you need the same visit order as the recursive version, push neighbours in reverse and mark nodes when they are popped.

---

<!-- layout: diagram -->
# Grids are implicit graphs
```mermaid
flowchart TD
    C["cell (r, c)"] --> N["up"]
    C --> S["down"]
    C --> W["left"]
    C --> E["right"]
    N --> K{"in bounds, open, unseen?"}
    E --> K
```
At most four edges per cell, so traversal is O(rows × cols).

???
You almost never build an adjacency list for a grid. Each open cell is a node, and its neighbours are the four cells that share a side. Check bounds before indexing, and check walls and the seen set before enqueuing.

---

<!-- layout: anim -->
# Multi-source BFS on one row

```anim
{
  "type": "array",
  "title": "Multi-source BFS along one grid row",
  "caption": "Each number is the step count to the nearest exit S.",
  "frames": [
    {"values": [".", 0, ".", ".", ".", "#", ".", ".", ".", 0, ".", "."], "highlight": [1, 9], "pointers": {"src1": 1, "src2": 9}, "caption": "Both exits start in the queue at distance 0. The wall # blocks movement."},
    {"values": [1, 0, 1, ".", ".", "#", ".", ".", 1, 0, 1, "."], "highlight": [0, 2, 8, 10], "done": [1, 9], "caption": "Layer 1: cells 0, 2, 8, 10 are 1 step from the nearest exit."},
    {"values": [1, 0, 1, 2, ".", "#", ".", 2, 1, 0, 1, 2], "highlight": [3, 7, 11], "done": [0, 1, 2, 8, 9, 10], "caption": "Layer 2: cells 3, 7, 11 are 2 steps from the nearest exit."},
    {"values": [1, 0, 1, 2, 3, "#", 3, 2, 1, 0, 1, 2], "highlight": [4, 6], "done": [0, 1, 2, 3, 7, 8, 9, 10, 11], "caption": "Layer 3: cells 4 and 6 are farthest, 3 steps away. The queue is empty."}
  ]
}
```

All sources start at distance 0 in the same queue.

???
Both exits enter the queue at distance zero. Each layer grows outward from both at once, and each cell is claimed by whichever exit reaches it first. The wall stops the waves, so cells four and six are each three steps from different exits.

---

<!-- layout: numbers -->
# The worked example in numbers
- **21** open cells out of 30
- **9 moves** from S to G
- **2** different shortest routes, BFS returns one

???
On the six by five warehouse floor, BFS from the top-left corner reaches the packing station in nine moves. There are two routes of length nine; BFS returns whichever its neighbour order finds first. Keep a parent pointer per cell to rebuild the route.

---

<!-- layout: bullets -->
# Common mistakes
- `list.pop(0)` makes BFS **O(V²)**; use `deque.popleft()`
- Marking on pop queues nodes many times
- Forgetting the reverse edge for undirected input
- One BFS misses other components; loop over all nodes

???
These four mistakes cause most wrong or slow graph solutions. The list pop shifts every element. Marking late lets duplicates flood the queue. A missing reverse edge hides half the graph. And a question about the whole graph needs a loop over every start node.

---

<!-- layout: quiz -->
# Unweighted grid, fewest moves: which search?
- DFS, because it is shorter to write
- BFS, because it processes nodes in distance order (correct)
- Either, they give the same distances
- Dijkstra, because grids are weighted

???
BFS is the answer. DFS can reach the target along a long detour first, so its first answer is not necessarily shortest. Dijkstra would work but is slower and unnecessary when every move costs one.

---

<!-- layout: recap -->
# Recap
- Name nodes and edges first; store sparse graphs as adjacency lists
- BFS: queue, layers, fewest-edge distances
- DFS: stack or recursion, nested discovery and finish times
- Both O(V + E) with a visited set
- Grids: four neighbours per cell, O(rows × cols)

???
Model the problem as a graph, then pick the traversal. BFS gives fewest hops; DFS gives structure. Both visit each node once. Next lesson, we use DFS finish times and in-degrees to order tasks with dependencies.
