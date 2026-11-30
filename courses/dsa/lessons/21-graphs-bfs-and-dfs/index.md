---
title: "Graphs, BFS and DFS"
slug: "21-graphs-bfs-and-dfs"
number: 21
module: "graphs"
summary: "Store a graph as an adjacency list, explore it layer by layer with BFS or branch by branch with DFS, and treat grids as graphs."
objectives:
  - "Represent graphs in code with adjacency lists, matrices and edge lists"
  - "Traverse with BFS and DFS and state their O(V + E) cost"
  - "Solve grid, shortest-hop and connected component problems"
prerequisites: ["05-recursion", "13-queues-and-deques"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), chapter 20: Elementary graph algorithms"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020: lectures on breadth-first and depth-first search"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python documentation: collections.deque"
    url: "https://docs.python.org/3/library/collections.html#collections.deque"
---

## Why this matters

A warehouse robot sits in the corner of a floor plan of 1,000 by 1,000 cells. Some cells hold shelves. You need the fewest moves to reach the packing station.

Try every route and you lose. Even on a tiny 10 by 10 open floor, the number of simple paths between opposite corners is far more than a billion. On a million cells, the count is beyond astronomical.

Breadth-first search answers the same question by touching each cell once. A million cells, each with at most 4 neighbours, means at most about 4 million neighbour checks. In Python that runs in a few seconds; in a compiled language, well under one.

That is the deal graphs offer. Once you see the problem as **nodes** (things) joined by **edges** (relationships), two traversals, BFS and DFS, solve a huge range of tasks in time proportional to the size of the graph: shortest hop counts, reachability, connected pieces, cycle checks, flood fill, and the starting point for every algorithm in the rest of this module.

## Mental model

Picture dropping a stone in a pond versus exploring a cave.

**Breadth-first search (BFS)** is the ripple. It visits everything 1 edge away, then everything 2 edges away, then 3. The set of nodes waiting to be visited is called the **frontier**, and BFS keeps it in a queue so the oldest discoveries go first.

**Depth-first search (DFS)** is the caver with a ball of string. It walks down one passage as far as it can, and only when it hits a dead end does it back up to the last junction with an unexplored passage. It keeps its frontier on a stack, which recursion gives you for free.

```mermaid
flowchart LR
    S["Start node"] --> Q{"Frontier structure?"}
    Q -->|"queue (FIFO)"| B["BFS: layer 0, 1, 2 ..."]
    Q -->|"stack (LIFO)"| D["DFS: one branch to the end"]
    B --> B1["Fewest-edge distances"]
    D --> D1["Discovery and finish times"]
    B1 --> U["Both: O(V + E), visit each node once"]
    D1 --> U
```

Notice that the only difference in the core loop is the frontier's data structure. Everything else, including the visited set and the cost, is shared.

Two words you will see constantly: **V** is the number of nodes (vertices) and **E** is the number of edges. "O(V + E)" means the work grows with the size of the graph, not with the number of paths through it.

## Representing a graph in code

Before you can search a graph you must store it. There are three common choices.

```mermaid
flowchart LR
    A((A)) --- B((B))
    A --- C((C))
    B --- D((D))
    C --- E((E))
    D --- F((F))
    E --- F
```

Take this 6-node, 6-edge undirected graph. Notice that each node touches only 2 or 3 others. Most real graphs look like this: road networks, social graphs, dependency graphs and grids all have far fewer edges than the V² maximum. Such graphs are called **sparse**.

| Representation | Space | Check "is u-v an edge?" | List u's neighbours | Best for |
|---|---|---|---|---|
| Adjacency list (dict or list of lists) | O(V + E) | O(degree of u) | O(degree of u) | Almost everything; sparse graphs |
| Adjacency matrix (V × V booleans) | O(V²) | O(1) | O(V) | Dense graphs, small V, fast edge checks |
| Edge list (list of pairs) | O(E) | O(E) | O(E) | Input format; Kruskal's algorithm (lesson 24) |

The **degree** of a node is how many edges touch it. For a graph with 1 million nodes and 4 million edges, an adjacency list stores about 8 million neighbour entries (each undirected edge appears twice). A matrix would need 10¹² cells, about 125 GB even as packed bits. That is why the adjacency list is the default.

```python
from collections import deque

def build_graph(edges, directed=False):
    """Adjacency list from an edge list. O(V + E) time and space."""
    graph = {}
    for u, v in edges:
        graph.setdefault(u, []).append(v)
        graph.setdefault(v, [])
        if not directed:
            graph[v].append(u)
    return graph

EDGES = [("A", "B"), ("A", "C"), ("B", "D"), ("C", "E"), ("D", "F"),
         ("E", "F"), ("F", "G"), ("E", "H"), ("G", "H")]
graph = build_graph(EDGES)
assert graph["A"] == ["B", "C"]
assert graph["E"] == ["C", "F", "H"]
assert sum(len(n) for n in graph.values()) == 2 * len(EDGES)
```

Inputs come in many shapes: an edge list, an adjacency matrix, a grid of characters, or a rule such as "words that differ by one letter". Your first step is always the same: decide what a node is, decide what an edge is, then either build the list or write a function that yields neighbours on demand.

A **directed** graph has one-way edges (a follows b; task a must run before task b). An **undirected** graph has two-way edges (a road, a friendship). In code, the only difference is whether you add the reverse entry.

## Breadth-first search

### The mechanism

BFS needs three things: a queue of nodes to process, a record of which nodes have been seen, and, usually, each node's distance from the start.

1. Put the start node in the queue with distance 0.
2. Pop the oldest node u from the queue.
3. For each neighbour v of u that has not been seen, record dist[v] = dist[u] + 1 and push v.
4. Repeat until the queue is empty.

```python
def bfs(graph, start):
    """Fewest-edge distance from start to every reachable node.
    Time O(V + E): each node is queued once, each edge scanned twice.
    Space O(V) for the queue and the distance map."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        u = queue.popleft()
        for v in graph[u]:
            if v not in dist:            # mark when you enqueue, not when you pop
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist

assert bfs(graph, "A") == {"A": 0, "B": 1, "C": 1, "D": 2, "E": 2,
                           "F": 3, "H": 3, "G": 4}
```

Here is that exact run on the 8-node graph from the code. The badge on each node is its distance; the highlighted edges form the **BFS tree**, the edge each node was discovered through.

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

Notice the queue never holds more than two distance values at once: all the 1s come out before any 2 is processed. That ordering is the whole reason BFS distances are correct.

### Why the distances are right

Here is the argument in plain words. The queue always contains nodes at distance d followed by nodes at distance d + 1, never anything else. So nodes leave the queue in order of distance. When a node v is first discovered from u, no earlier-processed node had an edge to v, and every earlier-processed node is at least as close as u. So no path to v can be shorter than dist[u] + 1. CLRS proves this formally as the BFS correctness theorem.

The result only holds when every edge counts as 1 step. If edges have different lengths (kilometres, milliseconds), BFS gives the fewest edges, not the shortest total length. That case needs Dijkstra's algorithm, in lesson 23.

### Recovering the path

Distances tell you how far; often you also need the route. Store each node's **parent**, the node it was discovered from, then walk back from the target.

```python
def bfs_path(graph, start, target):
    """Shortest path by edge count, or None. O(V + E) time, O(V) space."""
    parent = {start: None}
    queue = deque([start])
    while queue:
        u = queue.popleft()
        if u == target:
            break
        for v in graph[u]:
            if v not in parent:
                parent[v] = u
                queue.append(v)
    if target not in parent:
        return None
    path = []
    while target is not None:
        path.append(target)
        target = parent[target]
    return path[::-1]

assert bfs_path(graph, "A", "G") == ["A", "B", "D", "F", "G"]
assert bfs_path(build_graph([("X", "Y")]) | graph, "A", "X") is None
```

Stopping as soon as you pop the target is safe in BFS, because the target's distance was fixed the moment it was discovered.

## Depth-first search

### Recursive DFS with discovery and finish times

DFS goes deep first. When it enters a node, it stamps a **discovery time**. When every neighbour has been handled, it stamps a **finish time** and returns to the caller, which is the backtracking step.

```python
def dfs_times(graph, start):
    """Recursive DFS. Returns (discovery, finish) stamps.
    Time O(V + E). Space O(V), including the recursion stack."""
    disc, fin = {}, {}
    clock = 0

    def visit(u):
        nonlocal clock
        clock += 1
        disc[u] = clock
        for v in graph[u]:
            if v not in disc:
                visit(v)
        clock += 1
        fin[u] = clock

    visit(start)
    return disc, fin

disc, fin = dfs_times(graph, "A")
assert sorted(disc, key=disc.get) == ["A", "B", "D", "F", "E", "C", "H", "G"]
assert (disc["A"], fin["A"]) == (1, 16) and (disc["C"], fin["C"]) == (6, 7)
```

Run it on the same graph and the order is very different from BFS:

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

Notice frame 7. C is a dead end (both its neighbours are already visited), so DFS finishes C and backs up to E, the most recent node with an unexplored edge. In the last frame, each node's interval from discovery to finish sits inside its parent's interval. That nesting is the **parenthesis property**, and lesson 22 uses it to order tasks and detect cycles.

### Iterative DFS

Python's default recursion limit is 1,000 frames (`sys.getrecursionlimit()`), so recursive DFS on a 100,000-node path crashes with `RecursionError`. An explicit stack avoids that.

```python
def dfs_iterative(graph, start):
    """Visit order of an explicit-stack DFS. O(V + E) time, O(V + E) space,
    because a node can sit on the stack once per incoming edge."""
    seen, order = set(), []
    stack = [start]
    while stack:
        u = stack.pop()
        if u in seen:
            continue                   # pushed twice; skip the stale copy
        seen.add(u)
        order.append(u)
        for v in reversed(graph[u]):   # reversed so the first neighbour pops first
            if v not in seen:
                stack.append(v)
    return order

assert dfs_iterative(graph, "A") == ["A", "B", "D", "F", "E", "C", "H", "G"]
```

This version marks a node when it is popped, not when it is pushed, so the visit order matches the recursive one. The cost is that a node can be pushed several times, once per edge, which is why the stack is O(V + E) in the worst case. If you only need reachability, marking on push is fine and keeps the stack at O(V).

### Connected components

A **connected component** is a maximal group of nodes that can all reach each other. To count them, start a traversal from every node not yet seen. Each start discovers one whole component.

```python
def count_components(n, edges):
    """Components of an undirected graph on nodes 0..n-1. O(V + E) time and space."""
    graph = [[] for _ in range(n)]
    for u, v in edges:
        graph[u].append(v)
        graph[v].append(u)
    seen = [False] * n
    count = 0
    for s in range(n):
        if seen[s]:
            continue
        count += 1
        seen[s] = True
        stack = [s]
        while stack:
            u = stack.pop()
            for v in graph[u]:
                if not seen[v]:
                    seen[v] = True
                    stack.append(v)
    return count

assert count_components(6, [(0, 1), (1, 2), (3, 4)]) == 3   # {0,1,2}, {3,4}, {5}
assert count_components(1, []) == 1
```

The outer loop runs V times and every edge is scanned twice in total, so the whole thing is still O(V + E). Union-find (lesson 20) answers the same question and also handles edges arriving one at a time.

## Grids as graphs

Many problems hide a graph inside a 2D grid. Each open cell is a node. Each pair of open cells that share a side is an edge. You never build the adjacency list; you compute neighbours on the fly with four direction offsets.

```mermaid
flowchart TD
    C["cell (r, c)"] --> N["(r-1, c) up"]
    C --> S["(r+1, c) down"]
    C --> W["(r, c-1) left"]
    C --> E["(r, c+1) right"]
    N --> K{"inside grid and not a wall and unseen?"}
    S --> K
    W --> K
    E --> K
```

Notice that each cell has at most 4 edges, so E ≤ 4V and O(V + E) becomes O(rows × cols).

### Counting islands

An **island** is a connected group of land cells. Count them by flood-filling each unseen land cell, which is the components algorithm on an implicit graph.

```python
def count_islands(grid):
    """Number of 4-connected groups of '1'. O(R*C) time, O(R*C) space."""
    rows, cols = len(grid), len(grid[0])
    seen = set()
    islands = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != "1" or (r, c) in seen:
                continue
            islands += 1
            seen.add((r, c))
            queue = deque([(r, c)])
            while queue:
                cr, cc = queue.popleft()
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = cr + dr, cc + dc
                    if (0 <= nr < rows and 0 <= nc < cols
                            and grid[nr][nc] == "1" and (nr, nc) not in seen):
                        seen.add((nr, nc))
                        queue.append((nr, nc))
    return islands

assert count_islands(["11000", "11010", "00011", "10000"]) == 3
```

### Multi-source BFS

Sometimes you want each cell's distance to the *nearest* of several sources: the closest exit, the closest hospital, how long until rot spreads from several rotten fruits. Run one BFS with all sources in the queue at distance 0. The layers then grow from every source at once, and each cell is claimed by whichever source reaches it first.

Here is a single grid row with exits at cells 1 and 9 and a wall at cell 5.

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

Notice that cells 4 and 6 are both 3 steps away but from different exits, because the wall at 5 stops the two waves from meeting. One multi-source BFS costs O(R × C). Running a separate BFS from each of k sources would cost k times as much.

```python
def nearest_exit_distances(row):
    """Multi-source BFS on one row: 'S' = exit, '#' = wall, '.' = open.
    None marks cells no exit can reach. O(n) time and space."""
    dist = [None] * len(row)
    queue = deque()
    for i, ch in enumerate(row):
        if ch == "S":
            dist[i] = 0
            queue.append(i)
    while queue:
        i = queue.popleft()
        for j in (i - 1, i + 1):
            if 0 <= j < len(row) and row[j] != "#" and dist[j] is None:
                dist[j] = dist[i] + 1
                queue.append(j)
    return dist

assert nearest_exit_distances(".S...#...S..") == [1, 0, 1, 2, 3, None, 3, 2, 1, 0, 1, 2]
```

## Worked example

A robot starts at S in the top-left of this warehouse floor and must reach the packing station G. `#` is a shelf. It moves one cell up, down, left or right per step. How many steps does it need, and which route?

```text
S . . # . .
. # . # . #
. # . . . .
. . # # . #
# . . . . G
```

**Step 1: model it.** Nodes are the 21 open cells (30 cells minus 9 shelves). Edges join side-adjacent open cells. Every move costs 1, so BFS gives the fewest moves.

**Step 2: run BFS from S at (0, 0).** Layer by layer, the distances fill in like this:

```text
 0  1  2  #  8  9
 1  #  3  #  7  #
 2  #  4  5  6  7
 3  4  #  #  7  #
 #  5  6  7  8  9
```

- Layer 1: (0, 1) and (1, 0).
- Layer 2: (0, 2) and (2, 0).
- Layer 3: (1, 2) and (3, 0). Two separate waves now travel: one down the left side, one through the gap at (1, 2).
- Layers 4 to 7: the left wave runs along the bottom row; the right wave crosses row 2.
- Layer 9: G at (4, 5) is reached, from (4, 4) on the bottom wave and from nowhere shorter.

**Step 3: read the answer.** G is 9 steps away. Walking back along parents gives one shortest route.

```python
def grid_shortest_path(grid, start, goal):
    """Fewest 4-directional moves on a grid, with the route.
    O(R*C) time and space."""
    rows, cols = len(grid), len(grid[0])
    parent = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell == goal:
            break
        r, c = cell
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (r + dr, c + dc)
            if (0 <= nxt[0] < rows and 0 <= nxt[1] < cols
                    and grid[nxt[0]][nxt[1]] != "#" and nxt not in parent):
                parent[nxt] = cell
                queue.append(nxt)
    if goal not in parent:
        return None
    route = []
    while goal is not None:
        route.append(goal)
        goal = parent[goal]
    return route[::-1]

FLOOR = ["S..#..",
         ".#.#.#",
         ".#....",
         "..##.#",
         "#....G"]
route = grid_shortest_path(FLOOR, (0, 0), (4, 5))
assert len(route) - 1 == 9
assert route == [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (4, 1),
                 (4, 2), (4, 3), (4, 4), (4, 5)]
```

**Step 4: check for ties.** The top route, (0, 0) → (0, 2) → (2, 2) → (2, 4) → (4, 4) → G, also takes 9 moves. BFS returns whichever route its neighbour order finds first. If the task asks for all shortest routes, keep a list of parents per cell instead of one.

**Step 5: cost.** The robot's search scanned 21 cells and at most 4 neighbours each, at most 84 checks. On the full 1,000 × 1,000 floor, the same code scans at most 10⁶ cells and 4 × 10⁶ neighbour checks.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| BFS with a deque | Fewest-edge distances; finds near targets early | Frontier can hold a whole layer, O(V) memory on wide graphs | Shortest hops, nearest-something, level order |
| Recursive DFS | Shortest code; natural discovery and finish times | Python recursion limit about 1,000; stack overflow on long paths | Small or shallow graphs, tree-like recursion, topological order |
| Iterative DFS | No recursion limit | Finish times need extra bookkeeping | Large graphs, reachability, components |
| Adjacency list | O(V + E) memory, fast neighbour scans | O(degree) edge lookup | Default choice |
| Adjacency matrix | O(1) edge lookup | O(V²) memory and O(V) neighbour scans | Dense graphs with a few thousand nodes at most |

Failure modes to plan for:

- **Infinite loop on cycles.** A traversal without a visited set walks round a cycle forever. Every graph search needs one.
- **Duplicate queue entries.** Marking nodes seen when popped instead of when pushed lets the same node enter the BFS queue many times. On a dense graph that can blow the queue up from O(V) towards O(E) and slow things badly.
- **Disconnected input.** A single BFS from node 0 misses every other component. Loop over all nodes when the question is about the whole graph.
- **Weighted edges treated as hops.** BFS on a graph whose edges carry different costs returns a wrong "shortest" answer without any error.

## Common mistakes

- **Using a Python list as the BFS queue:** `list.pop(0)` shifts every element, so BFS becomes O(V²). Use `collections.deque` and `popleft()`, which is O(1).
- **Marking visited on pop in BFS:** the same node gets queued once per incoming edge. Mark it the moment you enqueue it.
- **Forgetting the reverse edge for undirected input:** half the graph becomes unreachable from one side. Add both directions when you build the adjacency list.
- **Recursive DFS on a big grid:** a 500 × 500 snake-shaped grid makes a path 250,000 cells deep and raises `RecursionError`. Use an explicit stack or BFS.
- **Mutating the grid to mark visited, then reusing it:** a later query sees cells it thinks are walls. Use a separate `seen` set, or copy the grid first.
- **Checking bounds after indexing:** `grid[r][c]` with r = -1 silently reads the last row in Python. Check `0 <= r < rows` first.

## In an interview

Graph problems often hide. "Minimum number of moves", "fewest transfers", "can every room be reached", "how many separate groups", "word ladder" and "spread of fire" are all BFS or DFS once you name the nodes and edges.

A strong answer does four things out loud:

1. Names the nodes, the edges and whether edges are directed or weighted.
2. Picks BFS for fewest steps with equal-cost edges, and either BFS or DFS for reachability or components.
3. Mentions the visited set and where it is updated.
4. States O(V + E) time and O(V) space, or O(R × C) for a grid.

Likely follow-ups:

- **"Why BFS and not DFS for the shortest path?"** DFS can reach the target along a long detour first. BFS processes nodes in order of distance, so the first time it reaches a node is along a shortest path.
- **"What if the grid is 10⁴ × 10⁴?"** That is 10⁸ cells. A Python `set` of tuples would take gigabytes; use a flat `bytearray` of seen flags indexed by `r * cols + c`, and consider bidirectional BFS, which searches from both ends and meets in the middle.
- **"Some edges cost 0 and some cost 1. Still BFS?"** Use 0-1 BFS: a deque where 0-cost neighbours go on the front and 1-cost neighbours go on the back. Lesson 23 covers it.

## Practice

1. A school must split 6 students into two rooms so that no two rivals share a room. Rival pairs: (0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0). Is it possible? What changes if (0, 2) are also rivals?

> [!TIP]
> **Answer:** Model students as nodes and rivalries as edges, then try to 2-colour the graph with BFS: give the start room 0 and every neighbour the opposite room. A conflict (an edge whose ends got the same room) means it is impossible. The 6-cycle alternates cleanly (rooms 0, 1, 0, 1, 0, 1), so yes. Adding (0, 2) creates the triangle 0-1-2, an odd cycle, which can never be 2-coloured, so it becomes impossible. O(V + E) time.

2. You are given an n × n matrix where `m[i][j] = 1` means city i and city j share a road. How many separate road networks are there, and what does the representation cost you?

> [!TIP]
> **Answer:** Count connected components: loop over every city and start a DFS or BFS from each unseen one. Because the input is a matrix, listing a city's neighbours costs O(n), so the whole count is O(n²) time, regardless of how few roads there are. O(n) extra space for the seen flags.

3. On a grid of open cells, walls and several fire exits, every person wants the distance to their nearest exit. A teammate proposes running a BFS from every person. With 2,000 people and 3 exits on a 1,000 × 1,000 grid, how much work is that compared with the best approach?

> [!TIP]
> **Answer:** One BFS per person is up to 2,000 × 10⁶ = 2 × 10⁹ cell visits. A single multi-source BFS that starts from all 3 exits at distance 0 visits each cell once, about 10⁶ visits, and gives every person's answer at the same time. Distances are symmetric on an undirected grid, so searching from the exits is equivalent.

## Recap

- Model the problem first: what is a node, what is an edge, directed or not, weighted or not.
- Store sparse graphs as adjacency lists: O(V + E) memory. A matrix costs O(V²).
- BFS uses a queue, explores in layers, and gives fewest-edge distances. Mark nodes when you enqueue them.
- DFS uses a stack or recursion, goes deep first, and produces nested discovery and finish times.
- Both run in O(V + E) time with a visited set; without it, cycles loop forever.
- Grids are implicit graphs with at most 4 edges per cell, so traversals cost O(rows × cols).
- Multi-source BFS starts every source at distance 0 and answers "nearest of many" in one pass.

## Further reading

- [Introduction to Algorithms, 4th edition (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 20 proves BFS distances correct and defines DFS discovery and finish times and the parenthesis theorem.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lecture notes and videos on graph representations, BFS and DFS.
- [Python documentation: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque): the O(1) append and pop at both ends that BFS relies on.
