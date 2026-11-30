---
title: "Design a route planner"
subtitle: "Case study 5: exact shortest paths that settle fewer nodes"
---

<!-- layout: title -->
# Design a route planner
Dijkstra, A*, bidirectional search and precomputation

???
Dijkstra already gives the right answer on a road map. The problem is that it explores everything within the target's travel time, in every direction. In this case study we keep the answer exact and make each query settle far fewer nodes, and for each trick we ask why it is still optimal.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **20 M** nodes, **48 M** directed edges
- **~620 MB** as flat arrays
- **~6 µs** per settled node in our Python test
- **100 ms** p99 budget at **2,000** queries/s

???
These are illustrative numbers for a large country. A cross-country Dijkstra can settle millions of nodes. At six microseconds each in Python, that is around a minute, and even compiled code is over budget. So the goal is to settle thousands of nodes per query, not millions.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  C["Client"] --> API["Route API"]
  API --> SN["Snapper"]
  API --> Q["Query engine"]
  Q --> PRE[("Landmarks or shortcuts")]
  Q --> U["Unpacker"]
  OFF["Offline preprocessing"] --> PRE
```
Preprocessing runs offline; queries only read.

???
The API snaps both points to the nearest road with a spatial index. The query engine searches using precomputed tables, which an offline job rebuilds whenever weights change and swaps in atomically. If the search used shortcuts, the unpacker expands them back into real road segments.

---

<!-- layout: code -->
# A* is Dijkstra with a different key
```python
heap = [(h(s), s)]
while heap:
    _, u = heapq.heappop(heap)
    if u in done:
        continue                      # lazy deletion
    done.add(u)
    if u == t:
        return dist[t], unwind(parent, t), len(done)
    for v, w in g[u]:
        nd = dist[u] + w
        if nd < dist.get(v, math.inf):
            dist[v], parent[v] = nd, u
            heapq.heappush(heap, (nd + h(v), v))
```

???
The only change from Dijkstra is the priority: distance so far plus an estimate of what remains. With h equal to zero it is exactly Dijkstra. Python's heap has no decrease-key, so we push duplicates and skip stale entries when they come out.

---

<!-- layout: statement -->
# Admissible: h(v) never exceeds the true remaining cost
For travel time: straight-line metres divided by the network's top speed

???
Dividing by the top speed matters. Divide by a typical city speed and a motorway trip can be overestimated, and A* may then return a slower route. For real coordinates, use great-circle distance.

---

<!-- layout: bullets -->
# Why admissibility gives optimality
- Suppose A* would pop t with cost **above** the optimum C*
- Some node n on an optimal path waits in the queue
- Its key is d(s, n) + h(n) ≤ d(s, n) + d(n, t) = C*
- So n pops before t, and so does the rest of the path
- t is then reached at cost C*: contradiction

???
This is the argument to say out loud in an interview. The middle step is exactly where admissibility is used. Our code also never reopens a settled node, which needs the stronger property called consistency; straight-line distance and landmark bounds both have it.

---

<!-- layout: anim -->
# Dijkstra versus A* on a grid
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
Same path cost, far fewer settled cells.

???
Dijkstra spreads evenly, including to the left, away from the target, and settles 30 cells. A* with Manhattan distance only settles cells whose g plus h is at most the optimal cost of 8, and settles 17. These frames come from running the actual code on this grid.

---

<!-- layout: anim -->
# How much each idea saves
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
One synthetic 100 by 100 grid query; illustrative.

???
The straight-line heuristic is weak for travel time, because it divides by the top speed, so it saves only about 13 percent here. Bidirectional search saves more without any heuristic. Four landmarks cut the work to about a tenth. All four methods return the same travel time.

---

<!-- layout: compare -->
# Bidirectional search: when to stop
## Wrong
- Stop when a node is settled by both sides
- The best route may cross on an edge between them
- Example: meeting node gives 10, best is 9
## Right
- Track mu, the best complete route seen
- Update mu on every edge into the other side
- Stop when top_f + top_b ≥ mu

???
Two half-size balls cover about half the area of one big ball. The catch is the stopping rule. Any undiscovered route passes through a node unsettled on both sides, so it costs at least the sum of the two queue minimums. When that sum reaches mu, nothing better exists.

---

<!-- layout: code -->
# Landmarks give tight lower bounds
```python
def alt_heuristic(tables, t):
    def h(v):
        best = 0.0
        for from_l, to_l in tables:   # d(L, .) and d(., L)
            best = max(best,
                       from_l[t] - from_l[v],   # d(L,t) - d(L,v)
                       to_l[v] - to_l[t])       # d(v,L) - d(t,L)
        return best
    return h
```

???
Both lines are rearranged triangle inequalities, so each is a true lower bound and the maximum is too. Bounds are tight when a landmark sits behind the target, which is why landmarks go near the edge of the map. The price is memory: sixteen landmarks on twenty million nodes is about 2.6 gigabytes.

---

<!-- layout: diagram -->
# Contraction: add a shortcut, drop a node
```mermaid
flowchart LR
  U["u (rank 5)"] -->|"3"| V["v (rank 1)"]
  V -->|"4"| W["w (rank 6)"]
  U -.->|"shortcut 7"| W
```
A witness search skips the shortcut if another path is as short.

???
Contraction hierarchies order nodes by importance and remove them one by one, adding a shortcut whenever the removed node was the only shortest way between two neighbours. A query then runs bidirectional Dijkstra that only climbs to higher-ranked nodes. It is exact because some shortest path always goes up in rank and then down.

---

<!-- layout: compare -->
# Landmarks versus contraction hierarchies
## Landmarks (ALT)
- Simple; reuses A* unchanged
- Weight change: rerun Dijkstra per landmark
- Memory grows with landmark count
## Contraction hierarchies
- Very fast queries, few settled nodes
- Preprocessing; shortcuts need unpacking
- Traffic needs re-customization

???
Both are exact. Landmarks are easier to build and update but use a lot of memory. Contraction hierarchies give much faster queries on road networks, and published experiments report hundreds of settled nodes per query. Live traffic pushes designs toward methods that split preprocessing into a slow structural part and a fast weight part.

---

<!-- layout: quiz -->
# Your heuristic divides by 50 km/h, but motorways allow 130 km/h. What happens?
- A* is still optimal, only slower
- A* may return a slower route on motorway trips (correct)
- A* fails with an error
- Nothing changes, because h is only a tie-breaker

???
Dividing by fifty instead of one hundred and thirty makes h overestimate on motorways, so it is not admissible. A* can then pop the target through a slower route before exploring the motorway. There is no error, which is why you test every optimised method against plain Dijkstra.

---

<!-- layout: recap -->
# Recap
- Dijkstra is exact but explores every direction
- A* with an admissible, consistent heuristic stays exact and explores less
- Bidirectional search needs the `mu` stopping rule
- Landmarks and contraction hierarchies trade preprocessing for fast queries
- Property-test every method against plain Dijkstra

???
Each speed-up keeps the answer exact for a reason you can state in one sentence. Write those reasons down in the interview, because the follow-up questions target them. The silent failure in all of them is a plausible but slower route, so compare against Dijkstra on many random queries.
