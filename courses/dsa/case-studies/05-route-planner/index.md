---
title: "Design a route planner"
slug: "05-route-planner"
number: 5
level: "advanced"
summary: "Find fast routes on a road graph with Dijkstra, A* with an admissible heuristic, bidirectional search and landmark precomputation, and explain why each stays correct."
afterLesson: "23-shortest-paths"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Dijkstra (1959), A note on two problems in connexion with graphs, Numerische Mathematik"
    url: "https://doi.org/10.1007/BF01386390"
  - title: "Hart, Nilsson, Raphael (1968), A formal basis for the heuristic determination of minimum cost paths, IEEE Transactions on Systems Science and Cybernetics"
    url: "https://doi.org/10.1109/TSSC.1968.300136"
  - title: "Goldberg and Harrelson (2005), Computing the shortest path: A* search meets graph theory, SODA"
    url: "https://www.microsoft.com/en-us/research/publication/computing-the-shortest-path-a-search-meets-graph-theory/"
  - title: "Geisberger, Sanders, Schultes, Delling (2008), Contraction hierarchies: faster and simpler hierarchical routing in road networks, WEA"
    url: "https://doi.org/10.1007/978-3-540-68552-4_24"
  - title: "Bast et al. (2016), Route planning in transportation networks (survey)"
    url: "https://arxiv.org/abs/1504.05140"
---

## The problem

A delivery company plans thousands of routes a minute. A dispatcher picks a pickup and a drop-off on a map and expects the fastest driving route back before they finish moving the mouse. The first version runs textbook Dijkstra on a road graph of the whole country. Short trips inside a city come back quickly. A trip across the country takes many seconds and uses one CPU core the whole time.

Dijkstra is correct. The trouble is that it is blind. It explores outward in every direction by travel time, so to find a route 600 km north, it first settles every road within that travel time in every direction, including south, into the sea and across the border. Most of that work cannot be on the answer.

This case study designs a route planner that stays exactly correct but explores far less of the graph. We start with Dijkstra, add A* with a heuristic that provably never overestimates, search from both ends at once, and finally precompute information so that queries settle a tiny fraction of the graph. At each step we ask the interview question that matters: why is the answer still optimal?

It builds on [Shortest paths](../../lessons/23-shortest-paths/index.md) and [Heaps and priority queues](../../lessons/14-heaps-and-priority-queues/index.md).

## Requirements

### Functional requirements

- Given two points (latitude and longitude), return the fastest driving route: total travel time, distance and the list of road segments.
- Respect one-way streets. The graph is directed.
- Edge weights are travel times in seconds, derived from length and speed.
- Return "no route" when the destination cannot be reached.
- Support a batch of queries from the same origin (a dispatcher comparing drivers).

### Non-functional requirements

| Attribute | Target (illustrative) |
|---|---|
| Correctness | The returned route is optimal for the current weights, not approximately optimal |
| Latency | p99 under 100 ms per query, including path unpacking |
| Throughput | 2,000 queries/s at peak |
| Memory | The graph and precomputed data fit in one server's RAM |
| Freshness | Weight updates (closures, new roads) visible within an hour |

### Clarifying questions worth asking

- Do we need live traffic? If weights change every few minutes, heavy precomputation must be redone often. We assume weights change rarely (road closures, a nightly speed update) and discuss traffic in Evolution.
- Fastest or shortest? We optimise travel time. The algorithms work for any non-negative weight.
- Do we need turn costs (a left turn takes longer)? Turn costs can be modelled by making edges into nodes. We leave them out to keep the graph simple.

## Estimates

All figures are illustrative assumptions for a large country. Measure your own data.

**Graph size**

- V = 20 million intersections and shape points kept as nodes.
- E = 48 million directed edges (most roads are two-way, so about 2.4 directed edges per node).

**Memory in a compact array layout (compressed sparse row)**

| Array | Size | Bytes |
|---|---|---|
| Edge offsets per node | 20 M × 4 B | 80 MB |
| Edge targets | 48 M × 4 B | 192 MB |
| Edge weights (seconds, 32-bit) | 48 M × 4 B | 192 MB |
| Node coordinates (two 32-bit numbers) | 20 M × 8 B | 160 MB |
| Total | | about 620 MB |

Plain Python dictionaries of lists would need ten times or more. A production engine uses flat arrays in a compiled language. The Python code below is for clarity and testing.

**Work per query**

- Dijkstra costs O((V + E) log V) in the worst case, with a binary heap. A cross-country query may settle a large fraction of the 20 million nodes.
- We measured our Python Dijkstra at roughly 6 microseconds per settled node on a 90,000-node test grid on one machine. At that rate, settling 10 million nodes would take about a minute. Compiled code is much faster, but even a 50× speed-up leaves over a second, far above the 100 ms budget.
- At 2,000 queries/s, settling millions of nodes per query is not affordable on any hardware we would want to pay for. We need queries that settle thousands of nodes, not millions.

That is the core of the design. Correctness is easy: Dijkstra already has it. Speed means settling fewer nodes without losing correctness.

## API

```text
GET /v1/route?from=52.5200,13.4050&to=48.1374,11.5755
```

```json
{
  "seconds": 21480,
  "meters": 584200,
  "segments": [10442, 10443, 99812],
  "polyline": "encoded-path-string"
}
```

Internally the query engine exposes a smaller interface:

```python
# Pseudocode: the shape of the engine interface.
class RouteEngine:
    def snap(self, lat: float, lon: float) -> int: ...               # nearest routable node
    def route(self, s: int, t: int) -> tuple[float, list[int]]: ...  # seconds, node path
    def update_weights(self, changes: dict[int, float]) -> None: ... # edge id -> seconds
```

Snapping a point to the graph is its own small problem. Users click on buildings, not intersections. A spatial index (a grid of buckets or a k-d tree) finds the nearest road segment in microseconds. Snapping to the wrong side of a divided highway is a classic bug, so production engines snap to segments and consider both directions.

## Data model

| Structure | Shape | Invariant |
|---|---|---|
| Forward graph | node -> list of (neighbour, seconds) | Every weight is non-negative |
| Reverse graph | node -> list of (predecessor, seconds) | Edge u→v with weight w in forward iff v→u with weight w in reverse |
| Coordinates | node -> (lat, lon) | Used only by heuristics and snapping |
| Max speed | one number | No edge is faster than this; needed for an admissible heuristic |
| Landmark tables | per landmark: d(L, v) and d(v, L) for all v | Exact shortest-path distances for the current weights |
| Contraction order and shortcuts | rank per node; extra edges | Every shortcut's weight equals a real path's weight |

Two invariants carry the whole design. **Non-negative weights** make Dijkstra correct. **Lower bounds that never overestimate** make A* and its variants correct. Any precomputed table must be rebuilt, or at least checked, when weights change, or it silently stops being a lower bound.

## High-level design

```mermaid
flowchart LR
  C["Client"] --> API["Route API"]
  API --> SN["Snapper + spatial index"]
  API --> Q["Query engine"]
  Q --> G[("Graph arrays")]
  Q --> PRE[("Landmarks or shortcuts")]
  Q --> U["Path unpacker"]
  OFF["Offline preprocessing"] --> PRE
  W["Weight updates"] --> OFF
```

Preprocessing runs offline and produces tables the query engine loads into memory. Queries never wait for preprocessing. When weights change, a new set of tables is built in the background and swapped in atomically.

```mermaid
sequenceDiagram
  participant C as Client
  participant A as Route API
  participant S as Snapper
  participant Q as Query engine
  participant U as Unpacker
  C->>A: GET /route from, to
  A->>S: snap(from), snap(to)
  S-->>A: node s, node t
  A->>Q: route(s, t)
  Q->>Q: search with heuristic or shortcuts
  Q-->>A: seconds, packed path
  A->>U: unpack shortcuts
  U-->>A: road segments
  A-->>C: seconds, meters, polyline
```

Notice the unpacker step. When the search uses shortcuts (precomputed edges that stand for whole paths), the path it returns must be expanded back into real road segments before it is drawn.

## Deep dives

### Dijkstra and A* with an admissible heuristic

Dijkstra keeps a priority queue of nodes ordered by their best known distance from the start, `g(v)`. It repeatedly takes the closest unsettled node and relaxes its edges. When the target comes out of the queue, its distance is final, because every other node left in the queue is at least as far away and weights are non-negative.

A* changes only the ordering. It orders the queue by `f(v) = g(v) + h(v)`, where `h(v)` is an estimate of the remaining travel time from `v` to the target. With `h = 0`, A* is Dijkstra.

```python
import heapq
import math

Graph = dict[int, list[tuple[int, float]]]   # node -> [(neighbour, seconds)]


def dijkstra(g: Graph, s: int, t: int):
    """Return (seconds, path, settled count). Lazy deletion: stale heap entries are skipped."""
    dist, parent, done = {s: 0.0}, {s: None}, set()
    heap = [(0.0, s)]
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == t:
            return d, unwind(parent, t), len(done)
        for v, w in g[u]:
            nd = d + w
            if nd < dist.get(v, math.inf):
                dist[v], parent[v] = nd, u
                heapq.heappush(heap, (nd, v))
    return math.inf, [], len(done)


def astar(g: Graph, s: int, t: int, h):
    """A*: order the frontier by g(v) + h(v). With a consistent h each node settles once."""
    dist, parent, done = {s: 0.0}, {s: None}, set()
    heap = [(h(s), s)]
    while heap:
        _, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == t:
            return dist[t], unwind(parent, t), len(done)
        for v, w in g[u]:
            nd = dist[u] + w
            if nd < dist.get(v, math.inf):
                dist[v], parent[v] = nd, u
                heapq.heappush(heap, (nd + h(v), v))
    return math.inf, [], len(done)


def unwind(parent, t):
    path = []
    while t is not None:
        path.append(t)
        t = parent[t]
    return path[::-1]
```

Both functions use **lazy deletion**: Python's `heapq` has no decrease-key operation, so we push a new entry when a distance improves and skip stale entries when they come out. That adds at most one heap entry per relaxation, so the heap holds O(E) entries in the worst case.

#### The heuristic for travel time

On a road graph, the straight-line distance from `v` to the target is never more than the road distance. To turn it into a lower bound on **time**, divide by the fastest speed allowed anywhere in the graph:

`h(v) = straight_line_metres(v, t) / max_speed_m_per_s`

Use the true maximum, including motorways. If you divide by a typical city speed instead, `h` can overestimate on a motorway trip and A* may return a slower route. For real coordinates use the great-circle (haversine) distance, not the flat-plane distance between latitude and longitude numbers.

#### Why admissibility guarantees optimality

A heuristic is **admissible** if `h(v) ≤ d(v, t)` for every node `v`, where `d(v, t)` is the true shortest travel time from `v` to the target. It never overestimates.

Here is the argument that A* then returns an optimal path. Let `C*` be the optimal cost from `s` to `t`. Suppose A* is about to pop `t` with a cost `g(t) > C*`, which would be a wrong answer.

1. Take any optimal path from `s` to `t`. While `t` has not been settled through it, some node `n` on that path is in the queue with its optimal distance, `g(n) = d(s, n)`. (The start is on the path, and each time a node on the path is settled, it relaxes the next one with the correct distance.)
2. Its priority is `f(n) = d(s, n) + h(n) ≤ d(s, n) + d(n, t) = C*`, using admissibility in the middle step.
3. So `f(n) ≤ C* < g(t) = f(t)`, because `h(t) = 0`. The queue pops the smaller key first, so `n` comes out before `t`.
4. Repeat along the path. Each node on the optimal path is popped before `t` with a key of at most `C*`, until `t` itself is relaxed with cost `C*`. Contradiction.

An overestimating heuristic breaks step 2. A node on the optimal path can then have a key above a suboptimal `t`, and A* stops with the worse route.

There is one more condition, because our code never re-opens a settled node. A heuristic is **consistent** if `h(u) ≤ w(u, v) + h(v)` for every edge. Consistency implies admissibility, and it guarantees that when a node is settled its distance is already final, just like in Dijkstra. Straight-line distance divided by maximum speed is consistent, because of the triangle inequality. The landmark heuristic below is also consistent. With a heuristic that is admissible but not consistent, you must allow a settled node to be re-opened when a shorter path to it appears.

#### Watch it on a small grid

The grid below has unit-cost moves and a wall. A* uses Manhattan distance, which is consistent on a 4-neighbour unit grid. The frames come from running the two functions above on this grid.

```anim
{
  "type": "table",
  "title": "Dijkstra versus A* on a small grid",
  "columns": ["", "c0", "c1", "c2", "c3", "c4", "c5", "c6"],
  "interval": 2200,
  "frames": [
    {"rows": [["r0", ".", ".", ".", ".", ".", ".", "."], ["r1", ".", ".", ".", "#", ".", ".", "."], ["r2", ".", "S", ".", "#", ".", "T", "."], ["r3", ".", ".", ".", "#", ".", ".", "."], ["r4", ".", ".", ".", ".", ".", ".", "."]], "caption": "Unit-cost grid. S is the start, T the target, # is a wall."},
    {"rows": [["r0", ".", "x", ".", ".", ".", ".", "."], ["r1", ".", "x", ".", "#", ".", ".", "."], ["r2", "x", "S", "x", "#", ".", "T", "."], ["r3", ".", "x", ".", "#", ".", ".", "."], ["r4", ".", ".", ".", ".", ".", ".", "."]], "caption": "Dijkstra has settled 6 cells, spreading evenly in all directions."},
    {"rows": [["r0", "x", "x", "x", ".", ".", ".", "."], ["r1", "x", "x", "x", "#", ".", ".", "."], ["r2", "x", "S", "x", "#", ".", "T", "."], ["r3", "x", "x", "x", "#", ".", ".", "."], ["r4", "x", "x", ".", ".", ".", ".", "."]], "caption": "Dijkstra has settled 14 cells, spreading evenly in all directions."},
    {"rows": [["r0", "x", "*", "*", "*", "*", "*", "x"], ["r1", "x", "*", "x", "#", "x", "*", "x"], ["r2", "x", "S", "x", "#", "x", "T", "."], ["r3", "x", "x", "x", "#", "x", "x", "."], ["r4", "x", "x", "x", "x", "x", "x", "x"]], "caption": "Dijkstra reaches T after settling 30 cells. Path cost 8."},
    {"rows": [["r0", ".", ".", ".", ".", ".", ".", "."], ["r1", ".", "x", "x", "#", ".", ".", "."], ["r2", ".", "S", "x", "#", ".", "T", "."], ["r3", ".", ".", ".", "#", ".", ".", "."], ["r4", ".", ".", ".", ".", ".", ".", "."]], "caption": "A* with Manhattan distance: 4 cells settled, pulled toward T."},
    {"rows": [["r0", ".", "x", "x", ".", ".", ".", "."], ["r1", ".", "x", "x", "#", ".", ".", "."], ["r2", "x", "S", "x", "#", ".", "T", "."], ["r3", ".", "x", "x", "#", ".", ".", "."], ["r4", ".", ".", ".", ".", ".", ".", "."]], "caption": "A* with Manhattan distance: 9 cells settled, pulled toward T."},
    {"rows": [["r0", ".", "x", "*", "*", "*", "*", "."], ["r1", "x", "x", "*", "#", "x", "*", "."], ["r2", "x", "S", "*", "#", "x", "T", "."], ["r3", ".", "x", "x", "#", ".", ".", "."], ["r4", ".", ".", ".", ".", ".", ".", "."]], "caption": "A* reaches T after 17 cells. Same cost 8, fewer cells."}
  ]
}
```

Notice where the effort goes. Dijkstra spreads out evenly, including to the left of the start, away from the target. A* only settles cells whose `g + h` is at most the optimal cost of 8, so it ignores the left side. Both find a path of cost 8.

#### How much A* helps depends on the heuristic

We ran all four methods in this case study on a 100 × 100 grid road network with random speeds between 8 and 30 m/s, for one long query across the grid. Separately, the test suite asserts that all four return the same travel time as Dijkstra on 200 random queries over twenty 40 × 40 grids.

```anim
{
  "type": "bars",
  "title": "Nodes settled for one long query, 100 x 100 grid",
  "unit": "nodes",
  "max": 10000,
  "frames": [
    {"bars": [{"label": "Dijkstra", "value": 9928}], "highlight": ["Dijkstra"], "caption": "Dijkstra settles 9,928 of 10,000 nodes to cross the grid."},
    {"bars": [{"label": "Dijkstra", "value": 9928}, {"label": "A* straight line", "value": 8632}], "highlight": ["A* straight line"], "caption": "A* with straight-line time saves only 13%: the bound uses the top speed."},
    {"bars": [{"label": "Dijkstra", "value": 9928}, {"label": "A* straight line", "value": 8632}, {"label": "Bidirectional", "value": 7741}], "highlight": ["Bidirectional"], "caption": "Bidirectional Dijkstra settles 7,741: two smaller balls instead of one big one."},
    {"bars": [{"label": "Dijkstra", "value": 9928}, {"label": "A* straight line", "value": 8632}, {"label": "Bidirectional", "value": 7741}, {"label": "ALT, 4 landmarks", "value": 1017}], "highlight": ["ALT, 4 landmarks"], "caption": "ALT with 4 corner landmarks settles 1,017, about a tenth of Dijkstra."}
  ]
}
```

These counts are from one synthetic test, so treat them as illustrative. The lesson is in the shape. The straight-line heuristic is weak for travel time. It divides by the fastest speed, and grid roads are longer than the straight line, so in this test it estimated only 52% to 63% of the real remaining time on 50 random queries. A weak bound still guarantees optimality but prunes little. The landmark heuristic is much tighter, and it prunes about 90% of the work in this test.

### Bidirectional search

The second idea needs no heuristic. Run one Dijkstra forward from `s` on the graph, and one backward from `t` on the **reverse** graph, and alternate between them. Roughly speaking, instead of one ball of radius `C*` you grow two balls of radius about `C*/2`. On a map that is close to two-dimensional, a ball's area grows with the square of its radius, so two half-size balls cover about half the area of one full one.

```python
import heapq
import math


def reverse(g):
    r = {u: [] for u in g}
    for u, edges in g.items():
        for v, w in edges:
            r[v].append((u, w))
    return r


def bidirectional(g, rg, s, t):
    """Bidirectional Dijkstra. Returns (seconds, settled count).

    Stop when the two queue minimums add up to at least the best meeting
    cost mu: no undiscovered path can then be shorter.
    """
    dist = [{s: 0.0}, {t: 0.0}]
    heaps = [[(0.0, s)], [(0.0, t)]]
    done = [set(), set()]
    graphs = [g, rg]
    mu = 0.0 if s == t else math.inf
    while heaps[0] and heaps[1]:
        if heaps[0][0][0] + heaps[1][0][0] >= mu:
            break
        side = 0 if heaps[0][0][0] <= heaps[1][0][0] else 1
        d, u = heapq.heappop(heaps[side])
        if u in done[side]:
            continue
        done[side].add(u)
        other = dist[1 - side]
        for v, w in graphs[side][u]:
            nd = d + w
            if nd < dist[side].get(v, math.inf):
                dist[side][v] = nd
                heapq.heappush(heaps[side], (nd, v))
            if v in other:
                mu = min(mu, nd + other[v])
    return mu, len(done[0]) + len(done[1])
```

The subtle part is **when to stop**. It is tempting to stop when the two searches first touch a common node. That is wrong. The first meeting node can be on a longer route, while the true best route crosses between the two searches over an edge that neither has settled yet.

```mermaid
flowchart LR
  S["s"] -->|"5"| M["m"]
  M -->|"5"| T["t"]
  S -->|"3"| A["a"]
  A -->|"3"| B["b"]
  B -->|"3"| T
```

Alternate the two searches on this example. Forward settles `s` then `a` (3). Backward settles `t` then `b` (3). Then both settle `m` (5 from each end), so `m` is the first node settled by both, and its route costs 10. The best route is `s → a → b → t` with cost 9. It crosses from the forward search to the backward search over the edge `a → b`, and no node on it was settled by both sides.

The correct rule keeps `mu`, the cost of the best complete route seen so far. Every time either search relaxes an edge into a node the other search has reached, it checks the combined cost. Stop when `top_forward + top_backward ≥ mu`. Any route not yet discovered must pass through a node that is unsettled in both searches, so it costs at least the sum of the two queue minimums. Once that sum reaches `mu`, nothing better can exist.

Bidirectional search pairs naturally with precomputation. Contraction hierarchies, below, are a bidirectional search on an augmented graph. Combining bidirectional search with A* is also possible, but the two heuristics must be balanced so that both sides agree on the potential, which is a known source of subtle bugs.

### Precomputation: landmarks and contraction hierarchies

Queries need to settle thousands of nodes, not millions. The way to get there is to do work once, offline, that every query can reuse. We look at two classic approaches.

#### Landmarks (ALT)

ALT stands for A*, Landmarks and the Triangle inequality. Pick a small set of **landmark** nodes, usually spread around the edge of the map. For each landmark `L`, run a full Dijkstra forward and backward and store `d(L, v)` and `d(v, L)` for every node.

The triangle inequality then gives lower bounds on the remaining distance to any target:

- `d(L, t) ≤ d(L, v) + d(v, t)`, so `d(v, t) ≥ d(L, t) − d(L, v)`.
- `d(v, L) ≤ d(v, t) + d(t, L)`, so `d(v, t) ≥ d(v, L) − d(t, L)`.

Take the largest bound over all landmarks (and 0). Each bound is a true lower bound, so their maximum is admissible. It is also consistent, so the A* code above is correct with it unchanged.

```python
import heapq
import math


def all_distances(g, src):
    """Plain Dijkstra from one node to every node (used for preprocessing)."""
    dist = {src: 0.0}
    heap = [(0.0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, w in g[u]:
            if d + w < dist.get(v, math.inf):
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    return dist


def build_landmarks(g, rg, landmarks):
    """For each landmark L store d(L, v) and d(v, L) for every node v."""
    return [(all_distances(g, L), all_distances(rg, L)) for L in landmarks]


def alt_heuristic(tables, t):
    """Lower bound on d(v, t) from the triangle inequality, for a directed graph.

    d(v, t) >= d(L, t) - d(L, v)   and   d(v, t) >= d(v, L) - d(t, L).
    """
    def h(v):
        best = 0.0
        for from_l, to_l in tables:
            best = max(best, from_l[t] - from_l[v], to_l[v] - to_l[t])
        return best
    return h
```

The bound is tight when a landmark sits "behind" the target, so the best route to the target lies on the way to that landmark. That is why landmarks go near the boundary of the map. A common way to choose them is greedy: pick a node, then repeatedly add the node farthest from all chosen landmarks.

Costs, with the illustrative graph of 20 million nodes and 16 landmarks:

- Preprocessing: 32 full Dijkstra runs (forward and backward per landmark). It is easy to parallelise.
- Memory: 16 × 2 × 20 M × 4 bytes ≈ 2.6 GB. This is often the limiting factor, so engines store distances in fewer bits or only use a few of the best landmarks per query.
- The code assumes every node can reach every landmark and back. On a real map, restrict to the largest strongly connected component, or handle unreachable entries as "no bound".

#### Contraction hierarchies (conceptual)

Contraction hierarchies take a different approach. Instead of guiding the search, they add **shortcut** edges so that the search needs far fewer steps.

Preprocessing:

1. Order the nodes by importance. Local residential intersections come first, motorway junctions last. The order comes from heuristics, such as how many shortcuts removing a node would create.
2. **Contract** nodes in that order. To contract `v`, look at each pair of remaining neighbours `u → v → w`. If the path through `v` is the only shortest path from `u` to `w`, add a shortcut edge `u → w` with weight `w(u, v) + w(v, w)`. A small local Dijkstra search, called a **witness search**, checks whether another path that avoids `v` is just as short. If it is, no shortcut is needed.
3. Keep all original edges and all shortcuts, and record each node's rank in the order.

```mermaid
flowchart LR
  U["u (rank 5)"] -->|"3"| V["v (rank 1)"]
  V -->|"4"| W["w (rank 6)"]
  U -.->|"shortcut 7"| W
```

When `v` is contracted, the path `u → v → w` costs 7. If no other route from `u` to `w` costs 7 or less, the shortcut `u → w` with weight 7 preserves that distance without `v`.

Query: run a bidirectional Dijkstra where the forward search only follows edges to **higher-ranked** nodes, and the backward search only follows reverse edges from higher-ranked nodes. The two searches climb the hierarchy and meet near the top.

Why this is still exact: take any shortest path from `s` to `t`. Look at the lowest-ranked node in its interior. When that node was contracted, its two neighbours on the path were still present, so either a shortcut was added between them or a witness path of equal length exists. Replacing the node with that shortcut or witness gives a path of the same length. Repeating this argument shows there is always a shortest path whose ranks go strictly up and then strictly down. The upward forward search finds the first half, the upward backward search finds the second half, and they meet at the highest-ranked node on it.

The returned path contains shortcuts, so the unpacker replaces each shortcut with the two edges it stands for, recursively, until only real road segments remain. Store the middle node with each shortcut to make this fast.

Published experiments on continental road networks report that contraction hierarchy queries settle only hundreds of nodes and answer in well under a millisecond, after preprocessing that takes minutes. See the survey in Further reading for measured figures on standard benchmark graphs.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Heuristic uses a speed below the real maximum | Occasionally slower routes, no error | Compute max speed from the data; test against plain Dijkstra on random queries |
| Bidirectional search stops at first meeting | Rare suboptimal routes | Use the `top_f + top_b ≥ mu` rule; property-test against Dijkstra |
| Landmark tables stale after weight changes | Bounds may overestimate, so wrong routes | Rebuild tables with every weight version; tag tables with the version |
| Negative or zero-length errors in data | Dijkstra's correctness argument fails | Validate weights on load; reject negatives |
| Disconnected components (islands, private roads) | Exhaustive search before "no route" | Precompute components; answer "no route" in O(1) |
| Bad snapping | Route starts on the wrong carriageway | Snap to segments; try both directions |
| Long unpacking | Latency dominated by path expansion | Store middle nodes; cache unpacked popular shortcuts |
| Memory | Landmark tables exceed RAM | Fewer landmarks; compress distances; use contraction hierarchies |

The most dangerous failures in route planning return a plausible route that is not optimal. They raise no error. The only defence is a test harness that compares every optimised method against plain Dijkstra on many random queries, which is exactly what we did for the code here.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Dijkstra | Simple, exact, no preprocessing | Settles everything within the target's distance | Small graphs, one-off queries, reference tests |
| A*, straight-line heuristic | No preprocessing; easy | Weak for travel time; small gains | Distance metrics, games, grids |
| Bidirectional Dijkstra | About half the work; no preprocessing | Two queues; subtle stopping rule | Point-to-point queries without preprocessing |
| ALT (landmarks) | Large speed-up; easy to update | GBs of tables; full Dijkstra per landmark | Weights change often; memory available |
| Contraction hierarchies | Very fast queries | Preprocessing; weight change needs re-contraction or re-customization | Static or slowly changing weights, high query volume |

## Evolution

**At 10× (20,000 queries/s, several countries).**

- Replicate the read-only graph and tables across many servers. Queries share no state, so they scale horizontally.
- Precompute and cache answers for popular origin-destination pairs, such as depots to city centres.
- Use one-to-many queries for dispatch: one forward search from a driver can answer many destinations.

**At 100× (a continent, live traffic).**

- The graph no longer fits comfortably on one cheap server alongside large landmark tables. Contraction hierarchies are compact relative to their speed, and partitioning the graph into regions with precomputed boundary distances keeps memory bounded.
- Live traffic changes weights every few minutes. Full re-preprocessing is too slow. Approaches that split preprocessing into a slow, weight-independent part (the node order or the partition) and a fast weight-dependent part are the usual answer. The survey in Further reading covers these "customizable" methods.
- Departure-time-dependent weights (rush hour) make edge costs functions of time. Dijkstra still works if waiting never helps (the FIFO property), but precomputation becomes much harder.

## Interview walkthrough

This is a coding-plus-design interview. Expect to write Dijkstra and A* for real, prove correctness out loud and then discuss scale.

| Minutes | Phase | What to say and do |
|---|---|---|
| 0–5 | Clarify | Directed graph, travel-time weights, non-negative, exact or approximate, traffic, scale |
| 5–14 | Code Dijkstra | Binary heap with lazy deletion; early exit at the target; path via parent map |
| 14–22 | Code A* | Change the key to `g + h`; straight-line distance over max speed; prove admissibility gives optimality |
| 22–27 | Test | Compare with Dijkstra on random queries; unreachable target; start equals target |
| 27–35 | Bidirectional | Reverse graph; the `mu` stopping rule and why first meeting is wrong |
| 35–42 | Precompute | Landmarks with the triangle inequality; contraction hierarchies and why up-down paths suffice |
| 42–45 | Scale | Memory estimates; replicas; traffic and customizable preprocessing |

Likely follow-ups:

- **"What if the heuristic overestimates a little?"** A* may return a suboptimal route. Some systems accept that on purpose (weighted A* with `f = g + 1.2h` returns a route at most 1.2× the optimum), but then you must say the result is approximate.
- **"Why do you need consistency and not just admissibility?"** Our code never reopens a settled node. With a consistent heuristic, a settled node's distance is already final. With only admissibility, a better path to a settled node could appear later.
- **"Can Dijkstra handle negative weights?"** No. Its proof needs settled distances to be final, and a negative edge could improve a settled node. Travel times are never negative, so road routing is safe.
- **"How would you test all this?"** Property tests: on random graphs and random queries, every method must return Dijkstra's distance, and the path's edge weights must add up to that distance.

## Further reading

- [Dijkstra (1959)](https://doi.org/10.1007/BF01386390): the original shortest-path paper, short and readable.
- [Hart, Nilsson, Raphael (1968)](https://doi.org/10.1109/TSSC.1968.300136): introduces A* and proves optimality with an admissible heuristic.
- [Goldberg and Harrelson, Computing the shortest path: A* search meets graph theory](https://www.microsoft.com/en-us/research/publication/computing-the-shortest-path-a-search-meets-graph-theory/): the ALT method, landmark selection and bidirectional variants.
- [Geisberger et al. (2008), Contraction hierarchies](https://doi.org/10.1007/978-3-540-68552-4_24): node ordering, witness search and the upward query.
- [Bast et al., Route planning in transportation networks](https://arxiv.org/abs/1504.05140): a survey that compares many speed-up techniques with measured results on standard benchmarks.
