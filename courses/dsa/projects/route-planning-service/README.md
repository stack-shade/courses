---
title: "Build a route planning service"
slug: "route-planning-service"
level: "advanced"
afterLesson: "24-minimum-spanning-trees"
summary: "Load a real road graph, answer shortest-path queries with Dijkstra, A* and bidirectional search behind a small API, prove every route is optimal against a reference, and measure how much work each algorithm does."
estimatedHours: 16
status: "review"
---

## Brief

Ask a map app for a route and the answer comes back in a fraction of a second, even though the road network has millions of junctions. Most of the work is shortest-path search on a weighted graph, done carefully. In this project you build the core of such a service: load a real road network, answer "fastest route from A to B" queries, and prove two things with evidence. First, every route you return is truly shortest. Second, each speed-up you add really reduces the work done, and by how much.

Python 3.10 or newer is the reference language. Other languages are allowed, and a compiled language will make the larger graphs more pleasant. Use only the standard library for the graph and the search code (`heapq` is fine). You may use any framework for the HTTP layer.

**Data.** Use one of these:

- The road networks from the [9th DIMACS Implementation Challenge: Shortest Paths (archived download page)](https://web.archive.org/web/20261008070953/http://www.diag.uniroma1.it/challenge9/download.shtml). Each region has a `.gr` file (arcs with integer weights, in distance and travel-time versions) and a `.co` file (node coordinates). Start with the smallest region and move up.
- An [OpenStreetMap](https://www.openstreetmap.org/) extract for a city, converted to nodes and weighted edges with a tool of your choice. OpenStreetMap data is licensed under the ODbL, so credit it in your README.

Read first: [Graphs, BFS and DFS](../../lessons/21-graphs-bfs-and-dfs/index.md), [Shortest paths](../../lessons/23-shortest-paths/index.md) and [Heaps and priority queues](../../lessons/14-heaps-and-priority-queues/index.md). The [route planner case study](../../case-studies/05-route-planner/index.md) and [Lab 09: Dijkstra and A*](../../labs/09-dijkstra-and-a-star/README.md) are the direct warm-ups.

## Requirements

Functional:

- **Load** the graph into a compact form: compressed sparse row (CSR) arrays, meaning one array of edge targets, one of weights, and one of offsets per node. Avoid a dictionary of dictionaries. Print node count, edge count, load time and memory.
- **Query** `route(source, target)` returns the total cost, the list of node ids on the path, and the number of nodes settled (removed from the priority queue for the last time).
- Implement three algorithms behind the same interface:
  1. Dijkstra with a binary heap and lazy deletion (skip stale heap entries).
  2. A* with a heuristic from coordinates that you **prove** is consistent on your graph (see Hints).
  3. Bidirectional Dijkstra with a correct stopping rule.
- **Nearest node:** `nearest(lat, lon)` snaps a coordinate to the closest node. A linear scan is acceptable for the first version; a grid index is better.
- **API:** `GET /route?from=<id>&to=<id>&algo=dijkstra|astar|bidi` and `GET /route?from_lat=..&from_lon=..&to_lat=..&to_lon=..`. Respond in JSON. Return 404 when no path exists and 400 for invalid ids.

Non-functional:

- Every algorithm returns exactly the same cost as the reference on every tested query.
- Every returned path is valid: consecutive nodes are joined by an edge, and the edge weights sum to the reported cost.
- Report p50 and p95 query time and the mean number of settled nodes for 1,000 random reachable pairs per algorithm.
- The service answers queries without reloading the graph. Load once at start-up.

## Milestones

1. **Loader and graph stats (3 h).** Parse the `.gr` and `.co` files (or your OSM conversion) into CSR arrays. Test the loader on a hand-written 6-node file whose answers you know. Print stats, and check that the graph is what you expect: number of weakly connected components (use [union-find](../../lessons/20-union-find/index.md) or BFS) and the largest component's size. Restrict random queries to the largest component.
2. **Dijkstra and the reference (3 h).** Implement Dijkstra with parent pointers for path reconstruction. Build the correctness reference: Bellman-Ford on random small subgraphs (2,000 nodes cut out by BFS from a random node), and Floyd-Warshall on tiny random graphs of 50 nodes. Compare costs for every pair on the tiny graphs, and for 1,000 random pairs on the subgraphs.
3. **A* with a checked heuristic (3 h).** Compute the scale factor for the heuristic from the data (see Hints), then assert consistency on **every** edge before you trust it. Test that A* and Dijkstra costs are identical on 1,000 random pairs of the full graph, and record settled nodes for both.
4. **Bidirectional Dijkstra (2 h).** Search forward from the source and backward from the target on the reversed graph. Stop when the smallest keys of the two queues add up to at least the best path found so far. Test against Dijkstra on 1,000 pairs, including pairs where source equals target and pairs that are neighbours.
5. **Service (2 h).** Load once, expose the endpoints, and add `nearest`. Write API tests for success, no path, bad ids and coordinates far outside the map.
6. **Benchmarks and write-up (3 h).** Run the 1,000-pair benchmark per algorithm. Then check the complexity claim: run Dijkstra on growing subgraphs (for example 25%, 50% and 100% of the nodes, cut by BFS so they stay road-like) and report settled nodes, heap pushes and time. Compare with what O((V + E) log V) predicts.

## Deliverables

- A repository with the loader, the three algorithms, the reference implementations, tests, the service and `bench.py`.
- `README.md`: data source and licence, how to download the data, how to start the service, and example requests with real responses.
- `REPORT.md`: graph stats; a table with p50, p95 and mean settled nodes per algorithm; the heuristic proof and its scale factor; the scaling table from milestone 6 with your interpretation; and a short section on the slowest query you found and why it was slow.
- A diagram of the service: loader, graph arrays, search algorithms and API.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Correctness against references | 30% | Bellman-Ford and Floyd-Warshall references; all algorithms agree on every tested pair; every path validated edge by edge; edge cases (same node, no path, neighbours) tested | Costs compared on random pairs only | No reference, or A* trusted without checks |
| Heuristic and stopping rules | 15% | Consistency asserted on every edge; bidirectional stopping rule stated and tested | Heuristic argued in prose; tests pass | Heuristic overestimates, or stopping rule wrong |
| Benchmarks and complexity claims | 25% | 1,000-pair benchmark per algorithm; settled nodes and heap pushes counted; scaling table matches the predicted growth or explains why not | Timings for one algorithm or few queries | No measurements |
| Code quality | 20% | Graph, algorithms, service and benchmarks are separate; shared interface; types and docstrings; memory-conscious representation | Works, some duplication | One script; graph stored as nested dictionaries with no reason given |
| Report and communication | 10% | Clear tables and diagram; a reader can reproduce the numbers from the README | Complete but hard to reproduce | Missing |

## Stretch goals

- **ALT (A*, landmarks and the triangle inequality).** Precompute distances from 8 to 16 landmarks and use them as a heuristic. Compare settled nodes with the coordinate heuristic. Goldberg and Harrelson's 2005 paper "Computing the Shortest Path: A* Search Meets Graph Theory" introduced the method.
- **Contraction hierarchies.** Precompute shortcuts by contracting nodes in order of importance, then answer queries with a bidirectional upward search. Compare preprocessing time, extra edges and query time. Geisberger, Sanders, Schultes and Delling described the method in 2008.
- **Alternatives and constraints.** Return a second-best route that shares less than 70% of its edges with the best one, or avoid a set of closed roads given in the request.
- **Many-to-many.** Answer a 50 × 50 distance matrix faster than 2,500 separate queries, and measure the speed-up.

## Hints

- **A consistent heuristic from coordinates.** Let `d(u, v)` be the straight-line (great-circle) distance between two nodes' coordinates. Compute `c = min(w(u, v) / d(u, v))` over every edge with `d(u, v) > 0`. Then `h(v) = c * d(v, target)` is consistent: for every edge, `h(u) <= w(u, v) + h(v)`, by the triangle inequality. The same method works for distance and travel-time weights, because `c` absorbs the units. Assert the inequality on every edge in a test, with a small tolerance for floating point.
- **Lazy deletion.** Push `(dist, node)` whenever you find a shorter distance, and when you pop, skip entries whose `dist` is larger than the best known distance. This keeps the heap simple at the cost of extra pushes; count those pushes.
- **Bidirectional stopping rule.** Keep `best`, the shortest complete path seen whenever a node is reached from both sides. Stop when `top_forward + top_backward >= best`. Stopping at the first node settled by both searches is a classic bug; write a test graph that catches it.
- **Settled-node counts beat timings for comparing algorithms.** They do not depend on the machine. Report both.
- **Random pairs mislead.** Most random pairs are far apart. Also report a bucket of short queries, for example pairs within 50 BFS hops, because users ask for those often.
- Python integers and lists cost memory. Use the `array` module for the CSR arrays and report the difference with `tracemalloc`.
