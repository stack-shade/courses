---
title: "Shortest paths"
subtitle: "Module 5: Graphs"
---

<!-- layout: title -->
# Shortest paths
BFS, 0-1 BFS, Dijkstra and Bellman-Ford, and how to choose.

???
Once edges carry weights, counting hops is no longer enough. This lesson covers the four shortest path tools you need, the one operation they all share, and the weight condition that decides which one is correct.

---

<!-- layout: numbers -->
# The wrong tool costs days
- **10⁶** intersections, **2.5 × 10⁶** road segments
- **About 7 × 10⁷** heap steps for Dijkstra
- **2.5 × 10¹²** edge checks for Bellman-Ford's worst case

???
On a city-sized road graph, Dijkstra does tens of millions of cheap steps. Bellman-Ford's worst case is trillions. Both are correct for non-negative weights, so the choice matters enormously when you have a choice.

---

<!-- layout: diagram -->
# One move: relaxation
```mermaid
flowchart LR
    U["dist[u] = 5"] -->|"w = 2"| V["dist[v] = 9"]
    V --> Q{"5 + 2 < 9 ?"}
    Q -->|"yes"| N["dist[v] = 7"]
    Q -->|"no"| K["keep 9"]
```
Distances only go down, and each is a real path length.

???
Every algorithm here repeats one move. If going through u gives v a shorter distance, update v and remember u as its parent. The algorithms differ only in which edges they relax and in what order.

---

<!-- layout: bullets -->
# Choose by the weights
- All equal: **BFS**, O(V + E)
- Only 0 and 1: **0-1 BFS** with a deque, O(V + E)
- Non-negative: **Dijkstra** with a heap, O((V + E) log V)
- Negative allowed: **Bellman-Ford**, O(V × E)
- Acyclic: relax in topological order, O(V + E)

???
Always ask about the weights first. Equal weights mean BFS. Zero-one weights mean a deque. Non-negative weights mean Dijkstra. Negative weights mean Bellman-Ford, unless the graph is a DAG, in which case one pass in topological order is enough.

---

<!-- layout: section -->
# Dijkstra's algorithm
Settle the closest node, relax its edges, repeat.

???
Dijkstra published this method in 1959. It is the workhorse for non-negative weights.

---

<!-- layout: code -->
# Dijkstra with heapq and lazy deletion
```python
dist, heap = {src: 0}, [(0, src)]
while heap:
    d, u = heapq.heappop(heap)
    if d > dist[u]:
        continue                 # stale entry
    for v, w in graph[u]:
        if d + w < dist.get(v, INF):
            dist[v] = d + w
            heapq.heappush(heap, (d + w, v))
```

???
heapq cannot lower a key in place, so we push a new entry and leave the old one. When the old one pops, its distance is bigger than the recorded one, and we skip it. At most one push per successful relaxation gives O of V plus E, times log V.

---

<!-- layout: anim -->
# Tentative distances settle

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

"final" marks a settled node; stale pops are skipped.

???
S settles first and gives A four and B one. B settles next and lowers A to three. A settles at three and lowers C to four, so the old entry for A at four is now stale and gets skipped when it pops. The run ends with T at eight along S, B, A, C, D, T.

---

<!-- layout: statement -->
# Dijkstra needs non-negative weights
"Smallest tentative distance is final" fails once an edge can subtract.

???
The proof says any other path must leave the settled region at a node at least as far away, then add more non-negative weight. A negative edge breaks the last step. Validate weights, or switch to Bellman-Ford.

---

<!-- layout: anim -->
# The distance table, row by row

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

A star marks a final distance.

???
Each settle adds one row and one new star. Stale heap entries never add a row because they are skipped before relaxing anything. The last row gives every server's delay from S, and the largest, eight milliseconds at T, is when the whole network has the message.

---

<!-- layout: section -->
# Bellman-Ford
Relax every edge, V − 1 times.

???
When some weights are negative, we give up cleverness and relax everything, repeatedly. It is slower, but it is correct and it detects negative cycles.

---

<!-- layout: anim -->
# Information travels one edge per round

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

A bad edge order is the worst case: four rounds for a four-edge path.

???
In round one only A, B and C get values. The negative edge from A to B pays off in round two. D's shortest path has four edges, so it needs all four rounds. A final pass changes nothing, which proves there is no reachable negative cycle.

---

<!-- layout: bullets -->
# Negative cycles
- A shortest path without cycles has at most **V − 1** edges
- After V − 1 rounds, distances are final, if they exist
- One extra pass still improves something: **negative cycle**
- Loop A>B>C>D>A at −3 makes costs unbounded

???
If a cycle has negative total weight and you can reach it, you can go round it forever and the cost keeps dropping, so no shortest path exists. Bellman-Ford's extra pass catches exactly this case.

---

<!-- layout: compare -->
# 0-1 BFS versus Dijkstra
## 0-1 BFS
- Weights only 0 or 1
- 0-weight to the front of a deque
- O(V + E), no heap
## Dijkstra
- Any non-negative weights
- Binary heap with lazy deletion
- O((V + E) log V)

???
When weights are only zero and one, the deque always holds two distance values in order, just like BFS. That removes the log factor. For anything more varied, use the heap.

---

<!-- layout: bullets -->
# Common mistakes
- Marking visited on push in Dijkstra
- Stopping when the target is pushed, not popped
- Dijkstra on a graph with a negative edge
- Skipping Bellman-Ford's extra check pass

???
A pushed distance is only tentative, so it cannot be treated as final. A target's distance is final when it is popped. Negative edges silently break Dijkstra. And without the check pass, Bellman-Ford can return numbers that are not real shortest distances.

---

<!-- layout: quiz -->
# Weights are 1 to 100 minutes, no negatives. Best choice?
- BFS
- Bellman-Ford
- Dijkstra with a binary heap (correct)
- 0-1 BFS

???
Weights differ, so BFS is wrong, and they are not just zero and one, so 0-1 BFS does not apply. Bellman-Ford is correct but slow. Dijkstra is correct and runs in O of V plus E times log V.

---

<!-- layout: recap -->
# Recap
- Everything is relaxation: lower dist[v] through u
- Weights decide: BFS, 0-1 BFS, Dijkstra, Bellman-Ford, DAG pass
- Dijkstra: heapq, lazy deletion, O((V + E) log V), non-negative only
- Bellman-Ford: V − 1 rounds, O(V × E), extra pass finds negative cycles
- Stop at the target when it is popped

???
Name the weight type, pick the algorithm, and say its cost. Next lesson, we keep using heaps and union-find, but the goal changes from the shortest path to the cheapest network that connects everything.
