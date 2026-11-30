---
title: "Topological sort"
subtitle: "Module 5: Graphs"
---

<!-- layout: title -->
# Topological sort
Put every task after the things it needs, or prove you cannot.

???
This lesson is about ordering things that depend on each other. We will see two linear-time algorithms, how they detect cycles, when the order is unique, and how a topological order powers critical-path scheduling.

---

<!-- layout: numbers -->
# Why brute force fails
- **1,200** packages to install
- **4,000** "needs" relationships
- **3,176 digits** in 1,200 factorial, the number of orderings
- **O(V + E)** for topological sort

???
A package manager cannot try every ordering: twelve hundred factorial has over three thousand digits. Topological sort finds a valid order, or proves none exists, in time proportional to the size of the dependency graph.

---

<!-- layout: diagram -->
# Dependencies as arrows
```mermaid
flowchart LR
    fetch --> compile
    config --> compile
    fetch --> lint
    compile --> test
    lint --> test
    test --> package
    package --> deploy
```
Arrows point from prerequisite to dependent.

???
Each task is a node, and each dependency is an arrow from the prerequisite to the task that needs it. A valid order puts every arrow pointing forward. That order exists exactly when the graph has no directed cycle, which is what DAG means.

---

<!-- layout: section -->
# Kahn's algorithm
Peel off tasks with nothing blocking them.

???
The first method comes from Arthur Kahn in 1962. It repeatedly removes tasks that have no remaining prerequisites.

---

<!-- layout: code -->
# Kahn in code
```python
queue = deque(n for n in nodes if indeg[n] == 0)
order = []
while queue:
    u = queue.popleft()
    order.append(u)
    for v in out[u]:
        indeg[v] -= 1
        if indeg[v] == 0:
            queue.append(v)
return order if len(order) == len(nodes) else None
```

???
Count in-degrees, queue every node with zero, then pop, output, and decrement. A node joins the queue when its last blocker is gone. If fewer than V nodes come out, the leftovers contain a cycle. Each node and edge is handled once, so this is O of V plus E.

---

<!-- layout: anim -->
# In-degrees count down

```anim
{
  "type": "graph",
  "title": "Kahn's algorithm: in-degrees count down",
  "nodes": [
    {"id": "fetch", "label": "fetch", "col": 0, "row": 0},
    {"id": "config", "label": "config", "col": 0, "row": 2},
    {"id": "lint", "label": "lint", "col": 1, "row": 0},
    {"id": "compile", "label": "compile", "col": 1, "row": 2},
    {"id": "test", "label": "test", "col": 2, "row": 1},
    {"id": "docs", "label": "docs", "col": 2, "row": 3},
    {"id": "package", "label": "package", "col": 3, "row": 2},
    {"id": "deploy", "label": "deploy", "col": 4, "row": 2}
  ],
  "edges": [
    {"from": "fetch", "to": "compile"},
    {"from": "config", "to": "compile"},
    {"from": "fetch", "to": "lint"},
    {"from": "compile", "to": "test"},
    {"from": "lint", "to": "test"},
    {"from": "compile", "to": "docs"},
    {"from": "test", "to": "package"},
    {"from": "docs", "to": "package"},
    {"from": "package", "to": "deploy"}
  ],
  "frames": [
    {"active": ["fetch", "config"], "status": {"fetch": "in=0", "config": "in=0", "lint": "in=1", "compile": "in=2", "test": "in=2", "docs": "in=1", "package": "in=2", "deploy": "in=1"}, "caption": "Count in-degrees. fetch and config have none, so both start in the queue."},
    {"active": ["fetch", "compile", "lint"], "edges": [["fetch", "compile"], ["fetch", "lint"]], "status": {"fetch": "#1", "config": "in=0", "lint": "in=0", "compile": "in=1", "test": "in=2", "docs": "in=1", "package": "in=2", "deploy": "in=1"}, "caption": "Output fetch as #1. Decrement compile, lint. lint reaches 0 and joins the queue."},
    {"active": ["config", "compile"], "edges": [["config", "compile"]], "status": {"fetch": "#1", "config": "#2", "lint": "in=0", "compile": "in=0", "test": "in=2", "docs": "in=1", "package": "in=2", "deploy": "in=1"}, "caption": "Output config as #2. Decrement compile. compile reaches 0 and joins the queue.", "muted": ["fetch"]},
    {"active": ["lint", "test"], "edges": [["lint", "test"]], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "in=0", "test": "in=1", "docs": "in=1", "package": "in=2", "deploy": "in=1"}, "caption": "Output lint as #3. Decrement test.", "muted": ["fetch", "config"]},
    {"active": ["compile", "test", "docs"], "edges": [["compile", "test"], ["compile", "docs"]], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "#4", "test": "in=0", "docs": "in=0", "package": "in=2", "deploy": "in=1"}, "caption": "Output compile as #4. Decrement test, docs. test, docs reach 0 and join the queue.", "muted": ["fetch", "config", "lint"]},
    {"active": ["test", "package"], "edges": [["test", "package"]], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "#4", "test": "#5", "docs": "in=0", "package": "in=1", "deploy": "in=1"}, "caption": "Output test as #5. Decrement package.", "muted": ["fetch", "config", "lint", "compile"]},
    {"active": ["docs", "package"], "edges": [["docs", "package"]], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "#4", "test": "#5", "docs": "#6", "package": "in=0", "deploy": "in=1"}, "caption": "Output docs as #6. Decrement package. package reaches 0 and joins the queue.", "muted": ["fetch", "config", "lint", "compile", "test"]},
    {"active": ["package", "deploy"], "edges": [["package", "deploy"]], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "#4", "test": "#5", "docs": "#6", "package": "#7", "deploy": "in=0"}, "caption": "Output package as #7. Decrement deploy. deploy reaches 0 and joins the queue.", "muted": ["fetch", "config", "lint", "compile", "test", "docs"]},
    {"active": ["deploy"], "edges": [], "status": {"fetch": "#1", "config": "#2", "lint": "#3", "compile": "#4", "test": "#5", "docs": "#6", "package": "#7", "deploy": "#8"}, "caption": "Output deploy as #8. All 8 tasks placed, so the graph has no cycle.", "muted": ["fetch", "config", "lint", "compile", "test", "docs", "package"]}
  ]
}
```

Badges show remaining in-degree, then output position.

???
fetch and config start ready. Outputting fetch drops compile to one and lint to zero. Outputting config drops compile to zero. The countdown continues until deploy comes out eighth, and because all eight came out, there is no cycle.

---

<!-- layout: bullets -->
# Leftover nodes prove a cycle
- Each leftover node has an arrow from another leftover node
- Walk backwards along those arrows
- Finitely many nodes, so you must revisit one
- That revisit is a directed cycle

???
This is why Kahn's output length is a reliable test. If the queue empties early, every stuck node is blocked by another stuck node. Following blockers backwards must eventually loop, and the loop is the cycle.

---

<!-- layout: section -->
# DFS ordering
Reverse finish order, with three colours.

???
The second method uses depth-first search from the last lesson. It gives the same guarantees and also hands you the actual cycle.

---

<!-- layout: compare -->
# Why three colours, not two
## Two colours
- Only visited or not
- A diamond reaches a node twice
- Reports a false cycle
## Three colours
- White, gray (on path), black (done)
- Only an edge into gray is a cycle
- Reverse postorder is a valid order

???
A plain visited flag cannot tell a finished node from a node on the current path. Reaching a finished node is harmless, but reaching a gray node means the path loops back on itself. In a DAG every edge goes to a node that finishes earlier, so reverse finish order is topological.

---

<!-- layout: anim -->
# Finding the back edge

```anim
{
  "type": "graph",
  "title": "Three-colour DFS finds a dependency cycle",
  "nodes": [
    {"id": "app", "label": "app", "col": 0, "row": 1},
    {"id": "auth", "label": "auth", "col": 1, "row": 0},
    {"id": "db", "label": "db", "col": 2, "row": 0},
    {"id": "cache", "label": "cache", "col": 3, "row": 0},
    {"id": "ui", "label": "ui", "col": 1, "row": 2},
    {"id": "theme", "label": "theme", "col": 2, "row": 2}
  ],
  "edges": [
    {"from": "app", "to": "auth"},
    {"from": "app", "to": "ui"},
    {"from": "auth", "to": "db"},
    {"from": "db", "to": "cache"},
    {"from": "cache", "to": "auth"},
    {"from": "ui", "to": "theme"}
  ],
  "frames": [
    {"active": ["app"], "edges": [], "status": {"app": "on path"}, "caption": "Enter app and mark it gray: it is on the current path."},
    {"active": ["auth"], "edges": [["app", "auth"]], "status": {"app": "on path", "auth": "on path"}, "caption": "Follow app to auth. Mark auth gray."},
    {"active": ["db"], "edges": [["app", "auth"], ["auth", "db"]], "status": {"app": "on path", "auth": "on path", "db": "on path"}, "caption": "Follow auth to db. Mark db gray."},
    {"active": ["cache"], "edges": [["app", "auth"], ["auth", "db"], ["db", "cache"]], "status": {"app": "on path", "auth": "on path", "db": "on path", "cache": "on path"}, "caption": "Follow db to cache. Mark cache gray."},
    {"active": ["auth", "db", "cache"], "edges": [["app", "auth"], ["auth", "db"], ["db", "cache"], ["cache", "auth"]], "status": {"app": "on path", "auth": "on path", "db": "on path", "cache": "on path"}, "caption": "Edge cache to auth hits a gray node: a back edge. Cycle auth > db > cache > auth."}
  ]
}
```

The cycle is found the moment DFS reaches a gray node.

???
DFS enters app, then auth, db and cache, marking each gray. When cache looks at auth, auth is still gray, so that edge is a back edge. The path from auth to cache plus that edge is the cycle we report to the user.

---

<!-- layout: statement -->
# The order is unique only if a Hamiltonian path exists
Check that every consecutive pair in the order is an edge.

???
If every neighbouring pair in the order is joined by an edge, the edges chain through all nodes and pin the order. If some pair is not joined, you can swap that pair and get a second valid order. Equivalently, Kahn's queue never holds more than one node.

---

<!-- layout: anim -->
# Critical path in topological order

```anim
{
  "type": "table",
  "title": "Earliest start times in topological order",
  "caption": "Durations are in minutes (illustrative).",
  "columns": ["task", "minutes", "waits for", "start", "finish"],
  "frames": [
    {"rows": [["fetch", 2, "no deps", 0, 2]], "highlight": [[0, 3], [0, 4]], "caption": "fetch starts at 0 (no prerequisites) and finishes at 2."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1]], "highlight": [[1, 3], [1, 4]], "caption": "config starts at 0 (no prerequisites) and finishes at 1."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3]], "highlight": [[2, 3], [2, 4]], "caption": "lint starts at 2 (after fetch) and finishes at 3."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3], ["compile", 4, "max(fetch, config)", 2, 6]], "highlight": [[3, 3], [3, 4]], "caption": "compile starts at 2 (after fetch and config) and finishes at 6."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3], ["compile", 4, "max(fetch, config)", 2, 6], ["test", 3, "max(compile, lint)", 6, 9]], "highlight": [[4, 3], [4, 4]], "caption": "test starts at 6 (after compile and lint) and finishes at 9."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3], ["compile", 4, "max(fetch, config)", 2, 6], ["test", 3, "max(compile, lint)", 6, 9], ["docs", 2, "max(compile)", 6, 8]], "highlight": [[5, 3], [5, 4]], "caption": "docs starts at 6 (after compile) and finishes at 8."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3], ["compile", 4, "max(fetch, config)", 2, 6], ["test", 3, "max(compile, lint)", 6, 9], ["docs", 2, "max(compile)", 6, 8], ["package", 1, "max(test, docs)", 9, 10]], "highlight": [[6, 3], [6, 4]], "caption": "package starts at 9 (after test and docs) and finishes at 10."},
    {"rows": [["fetch", 2, "no deps", 0, 2], ["config", 1, "no deps", 0, 1], ["lint", 1, "max(fetch)", 2, 3], ["compile", 4, "max(fetch, config)", 2, 6], ["test", 3, "max(compile, lint)", 6, 9], ["docs", 2, "max(compile)", 6, 8], ["package", 1, "max(test, docs)", 9, 10], ["deploy", 2, "max(package)", 10, 12]], "highlight": [[7, 3], [7, 4]], "caption": "deploy finishes at minute 12. That is the shortest possible build: the critical path.", "highlightRows": [0, 3, 4, 6, 7]}
  ]
}
```

Start time is the latest finish among prerequisites.

???
Walking tasks in topological order guarantees every prerequisite's finish time is known. fetch, compile, test, package and deploy start exactly when their slowest prerequisite ends, so they form the critical path of twelve minutes. lint and docs have slack.

---

<!-- layout: compare -->
# Kahn or DFS?
## Kahn
- Iterative, no recursion limit
- Gives parallel rounds directly
- Min-heap gives smallest order
## DFS
- Returns the exact cycle path
- Reuses DFS machinery
- Watch recursion depth in Python

???
Both are O of V plus E. Choose Kahn for schedulers and anything about rounds or readiness. Choose DFS when you need to report the cycle itself, or when the code already runs a DFS.

---

<!-- layout: bullets -->
# Common mistakes
- Arrow direction mixed up, so the order runs backwards
- Two-colour detection flags diamonds as cycles
- Postorder returned without reversing
- Isolated tasks dropped when nodes come from edges

???
Fix one arrow convention and test it with a known pair. Use three colours on directed graphs. Reverse the DFS postorder. And build the node list from the task list, not from the edges, or tasks with no dependencies vanish.

---

<!-- layout: quiz -->
# Kahn's algorithm outputs 6 of 9 nodes, then the queue empties. What do you know?
- The graph is disconnected
- The 3 leftover nodes include a directed cycle (correct)
- The graph has exactly one cycle of length 3
- The order of the 6 nodes is wrong

???
Every leftover node is blocked by another leftover node, so following blockers backwards must loop. That proves at least one cycle among the leftovers, though not its exact length. The six nodes already output are still correctly ordered.

---

<!-- layout: recap -->
# Recap
- Arrows run prerequisite to dependent; order exists iff DAG
- Kahn: peel in-degree 0 nodes; short output means cycle
- DFS: reverse postorder; gray-node edge means cycle
- Unique order iff a Hamiltonian path exists
- Topological order turns critical path into one O(V + E) pass

???
Topological sort orders dependencies in linear time and doubles as a cycle detector. Next lesson, we move to weighted graphs and shortest paths, where Dijkstra and Bellman-Ford take over from plain BFS.
