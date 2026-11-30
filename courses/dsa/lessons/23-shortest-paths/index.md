---
title: "Shortest paths"
slug: "23-shortest-paths"
number: 23
module: "graphs"
summary: "Pick the right shortest path algorithm for the edge weights you have: BFS, 0-1 BFS, Dijkstra with a heap, or Bellman-Ford with negative-cycle detection."
objectives:
  - "Choose the right shortest path algorithm from the edge weights"
  - "Implement Dijkstra with heapq and lazy deletion in O((V + E) log V)"
  - "Handle negative weights and detect negative cycles with Bellman-Ford"
prerequisites: ["21-graphs-bfs-and-dfs", "14-heaps-and-priority-queues"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Dijkstra, E. W. (1959). A note on two problems in connexion with graphs. Numerische Mathematik 1"
    url: "https://doi.org/10.1007/BF01386390"
  - title: "Introduction to Algorithms, 4th edition (CLRS): single-source shortest paths"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020: weighted shortest paths, Bellman-Ford and Dijkstra"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python documentation: heapq"
    url: "https://docs.python.org/3/library/heapq.html"
---

## Why this matters

A delivery app needs the quickest route from a depot to a customer. The road graph has edges with travel times: 2 minutes along a side street, 9 minutes on a congested avenue, 4 minutes on the ring road.

BFS from lesson 21 counts edges, so it would happily send the driver down one 30-minute road instead of five 3-minute roads. Trying every route is hopeless, as before. You need an algorithm that respects weights.

There is no single best one. The right choice depends on what the weights look like:

- All weights equal: BFS, O(V + E).
- Weights only 0 or 1: 0-1 BFS, O(V + E).
- Any non-negative weights: Dijkstra, O((V + E) log V) with a binary heap.
- Some negative weights: Bellman-Ford, O(V × E), which also detects negative cycles.

For a city road graph with 1 million intersections and 2.5 million road segments, Dijkstra does roughly (1 + 2.5) × 10⁶ × 20 ≈ 70 million basic heap steps (log₂ of a million is about 20). Bellman-Ford's worst case is 10⁶ × 2.5 × 10⁶ = 2.5 × 10¹² edge checks. Picking the wrong tool is the difference between under a minute in Python and days.

## Mental model

Every shortest path algorithm in this lesson is built from one move, **relaxation**. Keep a tentative distance dist[v] for every node, starting at infinity except the source at 0. To relax an edge u → v with weight w, ask: is going through u better than what I know?

```mermaid
flowchart LR
    U["dist[u] = 5"] -->|"edge weight 2"| V["dist[v] = 9"]
    V --> Q{"5 + 2 < 9 ?"}
    Q -->|"yes"| N["dist[v] = 7, parent[v] = u"]
    Q -->|"no"| K["keep 9"]
```

Notice that relaxation only ever lowers a distance, and every value it writes is the length of a real path. So tentative distances are always upper bounds that move down towards the truth.

The algorithms differ only in which edges they relax and in what order:

- **Dijkstra** relaxes the edges of the closest unsettled node, once each. Clever order, little repetition.
- **Bellman-Ford** relaxes every edge, again and again, V − 1 times. No cleverness, works with negative weights.
- **DAG shortest paths** relax each node's edges once, in topological order (lesson 22).

## Choosing the algorithm

```mermaid
flowchart TD
    S["Shortest path needed"] --> W{"Edge weights?"}
    W -->|"all equal"| B["BFS"]
    W -->|"only 0 and 1"| Z["0-1 BFS with a deque"]
    W -->|"non-negative"| D["Dijkstra with a heap"]
    W -->|"some negative"| G{"Graph is a DAG?"}
    G -->|"yes"| T["Relax in topological order"]
    G -->|"no"| F["Bellman-Ford"]
```

Notice that the question is always about the weights first. Graph size decides how much the choice matters, not which choice is correct.

| Algorithm | Weights allowed | Time | Space | Extra power |
|---|---|---|---|---|
| BFS | All equal | O(V + E) | O(V) | Simplest |
| 0-1 BFS | 0 or 1 | O(V + E) | O(V) | Deque instead of heap |
| Dijkstra (binary heap, lazy deletion) | Non-negative | O((V + E) log V) | O(V + E) | Can stop when the target is popped |
| DAG relaxation | Any, but no cycles | O(V + E) | O(V) | Also gives longest paths |
| Bellman-Ford | Any | O(V × E) | O(V) | Detects negative cycles; caps path length by rounds |

## Dijkstra's algorithm

Edsger Dijkstra published this method in 1959, in a three-page paper that also covered minimum spanning trees.

### The mechanism

Keep a min-priority queue of (tentative distance, node).

1. Push (0, source).
2. Pop the entry with the smallest distance. If it is out of date, skip it. Otherwise the node is now **settled**: its distance is final.
3. Relax each outgoing edge. Whenever a distance improves, push the new (distance, node) pair.
4. Repeat until the heap is empty, or until the target is popped if you only need one target.

Python's `heapq` has no "decrease key" operation. Instead of updating an entry inside the heap, push a new one and leave the old one in place. When the old entry eventually pops, its distance is larger than dist[node], so you skip it. This is **lazy deletion**.

```python
import heapq
import random
from collections import deque

INF = float("inf")

def dijkstra(graph, source):
    """Single-source shortest paths for NON-NEGATIVE weights.
    graph: {node: [(neighbour, weight), ...]}.
    Time O((V + E) log V): at most one push per successful relaxation,
    so the heap holds O(E) entries and log E <= 2 log V.
    Space O(V + E) for dist, parent and the heap."""
    dist = {source: 0}
    parent = {source: None}
    heap = [(0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue                       # stale entry: lazy deletion
        for v, w in graph[u]:
            nd = d + w
            if nd < dist.get(v, INF):
                dist[v] = nd
                parent[v] = u
                heapq.heappush(heap, (nd, v))
    return dist, parent

def path_to(parent, target):
    path = []
    while target is not None:
        path.append(target)
        target = parent[target]
    return path[::-1]

ROADS = {"S": [("A", 4), ("B", 1)], "A": [("C", 1)], "B": [("A", 2), ("C", 5), ("D", 8)],
         "C": [("D", 3), ("T", 6)], "D": [("T", 1)], "T": []}
dist, parent = dijkstra(ROADS, "S")
assert dist == {"S": 0, "A": 3, "B": 1, "C": 4, "D": 7, "T": 8}
assert path_to(parent, "T") == ["S", "B", "A", "C", "D", "T"]
```

Here is that run. Badges show tentative distances; "final" marks a settled node.

```anim
{
  "type": "graph",
  "title": "Dijkstra from S with lazy deletion",
  "caption": "Badges show tentative distances; 'final' marks settled nodes.",
  "nodes": [
    {"id": "S", "label": "S", "col": 0, "row": 1},
    {"id": "A", "label": "A", "col": 1, "row": 0},
    {"id": "B", "label": "B", "col": 1, "row": 2},
    {"id": "C", "label": "C", "col": 2, "row": 1},
    {"id": "D", "label": "D", "col": 3, "row": 2},
    {"id": "T", "label": "T", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "S", "to": "A", "label": "4"},
    {"from": "S", "to": "B", "label": "1"},
    {"from": "B", "to": "A", "label": "2"},
    {"from": "A", "to": "C", "label": "1"},
    {"from": "B", "to": "C", "label": "5"},
    {"from": "B", "to": "D", "label": "8"},
    {"from": "C", "to": "D", "label": "3"},
    {"from": "C", "to": "T", "label": "6"},
    {"from": "D", "to": "T", "label": "1"}
  ],
  "frames": [
    {"active": ["S"], "status": {"S": "0", "A": "inf", "B": "inf", "C": "inf", "D": "inf", "T": "inf"}, "caption": "S starts at 0, everything else at infinity. The heap holds (0, S)."},
    {"active": ["S", "A", "B"], "edges": [["S", "A"], ["S", "B"]], "status": {"S": "0 final", "A": "4", "B": "1", "C": "inf", "D": "inf", "T": "inf"}, "caption": "Pop S at 0, now final. Relax: A inf to 4; B inf to 1."},
    {"active": ["B", "A", "C", "D"], "edges": [["B", "A"], ["B", "C"], ["B", "D"]], "muted": ["S"], "status": {"S": "0 final", "A": "3", "B": "1 final", "C": "6", "D": "9", "T": "inf"}, "caption": "Pop B at 1, now final. Relax: A 4 to 3; C inf to 6; D inf to 9."},
    {"active": ["A", "C"], "edges": [["A", "C"]], "muted": ["B", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4", "D": "9", "T": "inf"}, "caption": "Pop A at 3, now final. Relax: C 6 to 4."},
    {"active": ["A"], "muted": ["B", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4", "D": "9", "T": "inf"}, "caption": "Pop (4, A). Stale: A is already final at 3. Skip it."},
    {"active": ["C", "D", "T"], "edges": [["C", "D"], ["C", "T"]], "muted": ["A", "B", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7", "T": "10"}, "caption": "Pop C at 4, now final. Relax: D 9 to 7; T inf to 10."},
    {"active": ["C"], "muted": ["A", "B", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7", "T": "10"}, "caption": "Pop (6, C). Stale: C is already final at 4. Skip it."},
    {"active": ["D", "T"], "edges": [["D", "T"]], "muted": ["A", "B", "C", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7 final", "T": "8"}, "caption": "Pop D at 7, now final. Relax: T 10 to 8."},
    {"active": ["T"], "edges": [], "muted": ["A", "B", "C", "D", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7 final", "T": "8 final"}, "caption": "Pop T at 8, now final. No edge improves anything."},
    {"active": ["D"], "muted": ["A", "B", "C", "S", "T"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7 final", "T": "8 final"}, "caption": "Pop (9, D). Stale: D is already final at 7. Skip it."},
    {"active": ["T"], "muted": ["A", "B", "C", "D", "S"], "status": {"S": "0 final", "A": "3 final", "B": "1 final", "C": "4 final", "D": "7 final", "T": "8 final"}, "caption": "Pop (10, T): stale, skip. Heap empty. Shortest S to T is 8 via B, A, C, D.", "edges": [["S", "B"], ["B", "A"], ["A", "C"], ["C", "D"], ["D", "T"]]}
  ]
}
```

Notice the three stale pops. A was pushed at 4 from S, then improved to 3 through B, so the (4, A) entry is left behind and skipped later. The same happens to (6, C), (9, D) and (10, T). Skipping costs one heap pop each, which is why the bound counts E heap entries, not V.

### Why settled means final

When u is popped with the smallest tentative distance d, could a shorter path to u exist? Any other path must leave the settled region at some unsettled node x, and dist[x] ≥ d because u was the minimum. The rest of the path from x to u adds weights that are all ≥ 0. So the alternative path costs at least d. Done.

That proof breaks the moment a weight can be negative: the "rest of the path" could subtract.

```mermaid
flowchart LR
    S((S)) -->|"2"| A((A))
    S -->|"3"| B((B))
    B -->|"-2"| A
```

Notice that the cheaper-looking edge into A is not the cheaper route. Take S → A with weight 2, S → B with weight 3, B → A with weight −2. Dijkstra settles A at 2 first, but S → B → A costs 1. The textbook version, which never touches a settled node again, returns 2: wrong. The lazy `heapq` version above would re-push A and fix it here, but then nodes can be processed many times and the O((V + E) log V) bound no longer holds; on adversarial inputs the work grows exponentially. **Dijkstra requires non-negative weights.** Check the input, or use Bellman-Ford.

### Practical details

- **Early exit.** If you only need dist[target], return when the target is popped. Its distance is final at that moment.
- **Ties.** Entries are tuples, so equal distances compare the node values next. That works for strings and integers. If nodes are not comparable, push (distance, counter, node) with an increasing counter.
- **Undirected graphs.** Add each edge in both directions.
- **Grids with costs.** Treat each cell as a node, generate the four neighbours on the fly, and use the cell's cost as the weight.
- **Many queries.** Dijkstra answers one source at a time. If many queries share a source, run it once and keep `dist` and `parent`. For distances between all pairs of a small, dense graph, Floyd-Warshall's O(V³) triple loop is simpler than running Dijkstra V times.

## Negative weights: Bellman-Ford

Negative weights are not exotic. They appear in currency exchange (log of rates), in rebates and credits, and in difference-constraint systems used by schedulers.

### The mechanism

A shortest path without cycles has at most V − 1 edges. So:

1. Set dist[source] = 0 and everything else to infinity.
2. Repeat V − 1 times: relax every edge in the graph.
3. Do one more pass. If any edge still relaxes, a **negative cycle** is reachable from the source, and shortest paths are undefined, because looping round it again lowers the cost forever.

After round k, every node whose shortest path uses at most k edges has its final distance. That is why V − 1 rounds always suffice.

```python
def bellman_ford(nodes, edges, source):
    """Shortest paths with any real weights.
    Returns dist, or None if a negative cycle is reachable from source.
    Time O(V * E). Space O(V)."""
    dist = {n: INF for n in nodes}
    dist[source] = 0
    for _ in range(len(nodes) - 1):
        changed = False
        for u, v, w in edges:
            if dist[u] != INF and dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                changed = True
        if not changed:
            break                          # early exit: already final
    for u, v, w in edges:
        if dist[u] != INF and dist[u] + w < dist[v]:
            return None                    # still improving: negative cycle
    return dist

NODES = ["S", "A", "B", "C", "D"]
EDGES = [("C", "D", 2), ("B", "C", 3), ("A", "B", -2), ("S", "A", 4),
         ("S", "B", 3), ("A", "C", 4), ("D", "B", 1)]
assert bellman_ford(NODES, EDGES, "S") == {"S": 0, "A": 4, "B": 2, "C": 5, "D": 7}
assert bellman_ford(NODES, EDGES + [("D", "A", -6)], "S") is None   # A>B>C>D>A sums to -3
```

The edge list is deliberately in a bad order, so information travels one edge per round:

```anim
{
  "type": "table",
  "title": "Bellman-Ford rounds with a negative edge",
  "caption": "Edge order: C>D, B>C, A>B, S>A, S>B, A>C, D>B.",
  "columns": ["round", "S", "A", "B", "C", "D"],
  "frames": [
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"]], "highlight": [], "caption": "Start: S is 0, the rest infinity. Edges are scanned in a fixed order every round."},
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"], ["round 1", "0", "4", "3", "8", "inf"]], "highlight": [[1, 2], [1, 3], [1, 4]], "caption": "Round 1: A, B, C improve."},
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"], ["round 1", "0", "4", "3", "8", "inf"], ["round 2", "0", "4", "2", "6", "10"]], "highlight": [[2, 3], [2, 4], [2, 5]], "caption": "Round 2: B, C, D improve."},
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"], ["round 1", "0", "4", "3", "8", "inf"], ["round 2", "0", "4", "2", "6", "10"], ["round 3", "0", "4", "2", "5", "8"]], "highlight": [[3, 4], [3, 5]], "caption": "Round 3: C, D improve."},
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"], ["round 1", "0", "4", "3", "8", "inf"], ["round 2", "0", "4", "2", "6", "10"], ["round 3", "0", "4", "2", "5", "8"], ["round 4", "0", "4", "2", "5", "7"]], "highlight": [[4, 5]], "caption": "Round 4: D improves."},
    {"rows": [["init", "0", "inf", "inf", "inf", "inf"], ["round 1", "0", "4", "3", "8", "inf"], ["round 2", "0", "4", "2", "6", "10"], ["round 3", "0", "4", "2", "5", "8"], ["round 4", "0", "4", "2", "5", "7"], ["check", "ok", "ok", "ok", "ok", "ok"]], "highlightRows": [5], "caption": "One more pass over all edges relaxes nothing, so there is no negative cycle."}
  ]
}
```

Notice that B improves in round 2 even though S → B (weight 3) was relaxed in round 1: the negative edge A → B only pays off once A is known. D needs all 4 rounds because its shortest path S → A → B → C → D has 4 edges. A better edge order would finish sooner, which is why the early exit helps in practice, but V − 1 rounds is the guarantee.

The second assert adds an edge D → A with weight −6. The loop A → B → C → D → A then costs −2 + 3 + 2 − 6 = −3, so the extra pass still finds an improvement and the function returns None.

### Bounded hops

Bellman-Ford has a bonus. After exactly k rounds, if each round relaxes from a copy of the previous round's distances, dist[v] is the cheapest path using at most k edges. That answers "cheapest flight with at most k stops", where Dijkstra would need a modified state.

## Faster special cases

Two weight patterns let you beat Dijkstra's log factor.

### 0-1 BFS

When every weight is 0 or 1, for example "moving with the conveyor belt is free, moving against it costs 1", a heap is overkill. Use a deque. Push a node reached by a 0-weight edge on the **front** and one reached by a 1-weight edge on the **back**. The deque then always holds at most two distance values, d and d + 1, in order, just like BFS. Cost: O(V + E) time, O(V) space.

```python
def zero_one_bfs(graph, source):
    """Shortest paths when every weight is 0 or 1. O(V + E) time, O(V) space."""
    dist = {source: 0}
    dq = deque([source])
    while dq:
        u = dq.popleft()
        for v, w in graph[u]:
            nd = dist[u] + w
            if nd < dist.get(v, INF):
                dist[v] = nd
                if w == 0:
                    dq.appendleft(v)
                else:
                    dq.append(v)
    return dist

# cross-check every algorithm on random graphs
rng = random.Random(23)
for _ in range(200):
    n = rng.randint(1, 8)
    g01 = {i: [] for i in range(n)}
    gw = {i: [] for i in range(n)}
    edge_list = []
    for _ in range(rng.randint(0, 20)):
        u, v = rng.randrange(n), rng.randrange(n)
        g01[u].append((v, rng.randint(0, 1)))
        w = rng.randint(0, 9)
        gw[u].append((v, w))
        edge_list.append((u, v, w))
    assert zero_one_bfs(g01, 0) == dijkstra(g01, 0)[0]
    bf = bellman_ford(list(range(n)), edge_list, 0)
    assert {k: d for k, d in bf.items() if d != INF} == dijkstra(gw, 0)[0]
```

The random test checks that 0-1 BFS agrees with Dijkstra on 0/1 weights, and that Dijkstra agrees with Bellman-Ford on non-negative weights.

### DAG relaxation

If the graph has no cycles, negative weights are harmless. Take a topological order (lesson 22) and relax each node's outgoing edges once, in that order. When you reach a node, every path into it has already been relaxed, because all its predecessors come earlier. That gives exact shortest distances in O(V + E) time, with any weights.

```python
def dag_shortest(nodes, edges, source):
    """Shortest paths in a DAG with any weights. O(V + E) time and space."""
    out = {n: [] for n in nodes}
    indeg = {n: 0 for n in nodes}
    for u, v, w in edges:
        out[u].append((v, w))
        indeg[v] += 1
    queue = deque(n for n in nodes if indeg[n] == 0)
    dist = {n: INF for n in nodes}
    dist[source] = 0
    while queue:                           # Kahn's order, relaxing as we go
        u = queue.popleft()
        for v, w in out[u]:
            if dist[u] != INF and dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    return dist

DAG = [("S", "A", 1), ("S", "B", 4), ("A", "B", 2), ("B", "C", -3), ("A", "C", 5)]
assert dag_shortest(["S", "A", "B", "C"], DAG, "S") == {"S": 0, "A": 1, "B": 3, "C": 0}
```

Negate every weight and the same pass returns the negatives of the longest path lengths, which is the critical path computation from lesson 22 in another form.

## Worked example

A message starts at server S and spreads across a network. Each link has a one-way latency in milliseconds (illustrative): S → A 4, S → B 1, B → A 2, A → C 1, B → C 5, B → D 8, C → D 3, C → T 6, D → T 1. When has every server received the message?

**Step 1: pick the algorithm.** Latencies are non-negative and differ, so Dijkstra. The answer is the largest shortest-path distance from S.

**Step 2: run it and track the table.** Each row is written when a node is settled.

```anim
{
  "type": "table",
  "title": "Dijkstra's distance table, one row per settled node",
  "caption": "A star marks a final distance.",
  "columns": ["step", "S", "A", "B", "C", "D", "T"],
  "frames": [
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"]], "highlight": [[0, 1]], "caption": "Before any pop: S is 0 and the rest are infinity."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"]], "highlight": [[1, 2], [1, 3]], "highlightRows": [1], "caption": "Settle S at 0. A, B improve."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"], ["pop B", "0*", "3", "1*", "6", "9", "inf"]], "highlight": [[2, 2], [2, 4], [2, 5]], "highlightRows": [2], "caption": "Settle B at 1. A, C, D improve."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"], ["pop B", "0*", "3", "1*", "6", "9", "inf"], ["pop A", "0*", "3*", "1*", "4", "9", "inf"]], "highlight": [[3, 4]], "highlightRows": [3], "caption": "Settle A at 3. C improves."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"], ["pop B", "0*", "3", "1*", "6", "9", "inf"], ["pop A", "0*", "3*", "1*", "4", "9", "inf"], ["pop C", "0*", "3*", "1*", "4*", "7", "10"]], "highlight": [[4, 5], [4, 6]], "highlightRows": [4], "caption": "Settle C at 4. D, T improve."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"], ["pop B", "0*", "3", "1*", "6", "9", "inf"], ["pop A", "0*", "3*", "1*", "4", "9", "inf"], ["pop C", "0*", "3*", "1*", "4*", "7", "10"], ["pop D", "0*", "3*", "1*", "4*", "7*", "8"]], "highlight": [[5, 6]], "highlightRows": [5], "caption": "Settle D at 7. T improves."},
    {"rows": [["start", "0", "inf", "inf", "inf", "inf", "inf"], ["pop S", "0*", "4", "1", "inf", "inf", "inf"], ["pop B", "0*", "3", "1*", "6", "9", "inf"], ["pop A", "0*", "3*", "1*", "4", "9", "inf"], ["pop C", "0*", "3*", "1*", "4*", "7", "10"], ["pop D", "0*", "3*", "1*", "4*", "7*", "8"], ["pop T", "0*", "3*", "1*", "4*", "7*", "8*"]], "highlight": [], "highlightRows": [6], "caption": "Settle T at 8. Every row is final. Stale heap entries never appear here."}
  ]
}
```

Notice that every row adds exactly one star. Stale heap entries, like (4, A), never produce a row, because they are skipped before any relaxation.

**Step 3: read the result.** Final distances: S 0, B 1, A 3, C 4, D 7, T 8. The last server to receive the message is T at 8 ms, along S → B → A → C → D → T.

**Step 4: count the work.** 6 nodes and 9 edges. The heap saw 10 pushes (one for S plus 9 successful relaxations) and 10 pops, 4 of them stale. That matches the bound: pushes ≤ E + 1.

```python
def network_delay(times, n_nodes, source):
    """Time for a signal from source to reach every node, or -1 if some never hear it.
    times: list of (u, v, ms). O((V + E) log V) time, O(V + E) space."""
    graph = {i: [] for i in range(n_nodes)}
    for u, v, w in times:
        graph[u].append((v, w))
    dist, _ = dijkstra(graph, source)
    return max(dist.values()) if len(dist) == n_nodes else -1

S, A, B, C, D, T = range(6)
LINKS = [(S, A, 4), (S, B, 1), (B, A, 2), (A, C, 1), (B, C, 5),
         (B, D, 8), (C, D, 3), (C, T, 6), (D, T, 1)]
assert network_delay(LINKS, 6, S) == 8
assert network_delay(LINKS, 7, S) == -1          # node 6 has no incoming link
```

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| BFS | O(V + E), trivial code | Wrong if weights differ | Every edge costs the same |
| 0-1 BFS | O(V + E) with two weight values | Only weights 0 and 1 | Free moves plus unit-cost moves |
| Dijkstra with heapq | Fast on large sparse graphs; early exit | Wrong guarantees with any negative weight | Non-negative weights, the common case |
| Bellman-Ford | Negative weights, cycle detection, hop limits | O(V × E), far slower on big graphs | Negative edges, "at most k edges" questions, arbitrage checks |
| DAG relaxation | O(V + E), any weights | Needs an acyclic graph | Schedules, pipelines, DP over DAGs |

Failure modes to plan for:

- **A negative weight slips into Dijkstra.** No error is raised; the answer is quietly wrong or slow. Validate weights at the boundary.
- **Negative cycle in Bellman-Ford ignored.** Without the extra pass you return numbers that are not shortest distances. Always run the check.
- **Overflow of "infinity".** In languages with fixed-size integers, adding a weight to a sentinel such as INT_MAX wraps around. In Python, use `float("inf")` and check `dist[u] != INF` before adding.
- **Heap growth.** With lazy deletion the heap can hold E entries, not V. On dense graphs that is real memory.

## Common mistakes

- **Using a visited set marked on push in Dijkstra:** a node's first tentative distance is not final, so later improvements get ignored. Mark settled on pop, or use the `d > dist[u]` stale check.
- **Running Dijkstra with negative weights:** the settled-means-final proof fails. Use Bellman-Ford, or reweight with Johnson's method if you need all pairs.
- **Stopping Dijkstra when the target is pushed:** a pushed distance can still improve. Stop when the target is popped.
- **Forgetting that 0-1 BFS can see a node twice:** a node can be improved after it was first queued. Compare against dist before relaxing, as the code does.
- **Bellman-Ford with too few rounds:** V − 2 rounds can miss the last edge of a long path. Use V − 1 rounds, then a check pass.

## In an interview

Typical prompts: "network delay time", "cheapest flight with at most k stops", "path with minimum effort on a height grid", "minimum cost to reach the bottom-right corner", "detect an arbitrage opportunity".

A strong answer states the weight type out loud and maps it to an algorithm, writes Dijkstra with `heapq` and lazy deletion from memory, explains why the stale check is needed, and gives O((V + E) log V). For negative weights, it names Bellman-Ford and its O(V × E) cost and explains the extra pass.

Likely follow-ups:

- **"Why can't Dijkstra handle negative edges?"** Its correctness rests on "the smallest tentative distance is final", which needs every later edge to add a non-negative amount.
- **"Cheapest route with at most k stops?"** Run k + 1 rounds of Bellman-Ford, each relaxing from a copy of the previous round, or run Dijkstra on (node, stops used) states.
- **"How would you detect arbitrage between currencies?"** Use edge weight −log(rate). A cycle whose product of rates exceeds 1 becomes a cycle with negative total weight, which Bellman-Ford's extra pass detects.

## Practice

1. A grid of heights: moving between adjacent cells costs the absolute height difference. You want the route from top-left to bottom-right whose *largest single step* is smallest. Which algorithm, and what changes?

> [!TIP]
> **Answer:** Dijkstra still works because the cost only grows along a path and never goes negative. Replace `d + w` with `max(d, w)` when relaxing. The first time the bottom-right cell is popped, its value is the answer. O(R × C × log(R × C)) time.

2. Edges: S → A 1, S → B 4, A → B 2, B → C −3, A → C 5. Which algorithms give correct shortest distances from S, and what are they?

> [!TIP]
> **Answer:** There is a negative edge, so plain Dijkstra's guarantee does not hold. The graph is acyclic, so DAG relaxation in topological order (S, A, B, C) works, and so does Bellman-Ford. Distances: S 0, A 1, B 3 (via A), C 0 (via A and B).

3. In a city, walking along a street costs 1 and riding a free shuttle between certain stops costs 0. The graph has 200,000 nodes and 600,000 edges. Compare the cost of Dijkstra and 0-1 BFS.

> [!TIP]
> **Answer:** Dijkstra is O((V + E) log V) ≈ 800,000 × 18 ≈ 14 million heap steps. 0-1 BFS is O(V + E) ≈ 800,000 deque operations, with no heap at all. Both are correct; 0-1 BFS is simpler and faster here.

## Recap

- Every algorithm here repeats one move, relaxation: if dist[u] + w < dist[v], update v.
- Choose by weights: equal means BFS, 0/1 means 0-1 BFS, non-negative means Dijkstra, negative means Bellman-Ford (or DAG relaxation if acyclic).
- Dijkstra with `heapq` and lazy deletion runs in O((V + E) log V) and needs non-negative weights.
- Skip stale heap entries with `if d > dist[u]: continue`; stop at the target only when it is popped.
- Bellman-Ford relaxes every edge V − 1 times, O(V × E), and an extra pass that still relaxes proves a reachable negative cycle.
- 0-1 BFS replaces the heap with a deque: 0-weight to the front, 1-weight to the back.

## Further reading

- [Dijkstra (1959), A note on two problems in connexion with graphs](https://doi.org/10.1007/BF01386390): the original description of the shortest path method, alongside a spanning tree method.
- [Introduction to Algorithms, 4th edition (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the single-source shortest paths chapter proves relaxation properties, Bellman-Ford and Dijkstra correctness.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on weighted shortest paths, DAG relaxation, Bellman-Ford and Dijkstra.
- [Python documentation: heapq](https://docs.python.org/3/library/heapq.html): the binary heap functions, and notes on handling priority updates by marking entries as removed.
