---
title: "Topological sort"
slug: "22-topological-sort"
number: 22
module: "graphs"
summary: "Order tasks so every dependency comes first, with Kahn's algorithm or DFS finish times, and detect the cycles that make ordering impossible."
objectives:
  - "Order tasks with topological sort using Kahn's algorithm and DFS"
  - "Detect cycles in directed graphs and report one"
  - "Model dependencies as graphs and compute critical paths over a DAG"
prerequisites: ["21-graphs-bfs-and-dfs"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Kahn, A. B. (1962). Topological sorting of large networks. Communications of the ACM 5(11)"
    url: "https://doi.org/10.1145/368996.369025"
  - title: "Introduction to Algorithms, 4th edition (CLRS): topological sort and DFS edge classification"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A build pipeline has 8 steps: fetch dependencies, read config, lint, compile, test, build docs, package, deploy. Some steps need others first. You cannot test before compiling, and you cannot package before tests and docs are done.

With 8 steps you can work out an order by hand. A package manager installing 1,200 libraries with 4,000 "needs" relationships cannot. There are up to 1,200! orderings of 1,200 items, a number with over 3,000 digits, and most of them break some dependency. Worse, if two packages each need the other, no valid order exists at all, and the tool must say so clearly instead of hanging or installing half the set.

**Topological sort** solves both problems in O(V + E) time. It produces an order where every task appears after everything it depends on, or it proves there is a cycle and points at it. Build tools, schedulers, spreadsheet recalculation, course planners and database migration runners all rely on it.

## Mental model

Draw each task as a node and each dependency as an arrow from the prerequisite to the task that needs it. "compile must run before test" becomes compile → test.

```mermaid
flowchart LR
    fetch --> compile
    config --> compile
    fetch --> lint
    compile --> test
    lint --> test
    compile --> docs
    test --> package
    docs --> package
    package --> deploy
```

Notice that fetch and config have no arrows coming in. Nothing blocks them, so either can go first. Once they are done, cross them off: compile and lint lose their blockers and become ready. Keep peeling off ready tasks until the graph is empty.

A **topological order** is a line-up of all nodes where every arrow points forward. It exists exactly when the graph has no directed cycle. A directed graph with no cycle is called a **DAG** (directed acyclic graph). If a cycle exists, peeling stalls: every remaining node is still blocked by another remaining node.

## Kahn's algorithm: peel off ready nodes

Arthur Kahn described this method in 1962 for ordering large project networks. It turns "peel off ready tasks" into code.

1. Compute each node's **in-degree**, the number of arrows coming into it.
2. Put every node with in-degree 0 in a queue.
3. Pop a node, append it to the output, and decrement the in-degree of each node it points to. Any node that drops to 0 joins the queue.
4. When the queue is empty, if the output holds all V nodes, it is a valid order. If not, the leftover nodes contain a cycle.

```python
from collections import deque

def kahn_topo(nodes, edges):
    """Topological order of a directed graph, or None if it has a cycle.
    Time O(V + E): each node is queued once, each edge decremented once.
    Space O(V + E) for the adjacency list and in-degree map."""
    out = {n: [] for n in nodes}
    indeg = {n: 0 for n in nodes}
    for u, v in edges:
        out[u].append(v)
        indeg[v] += 1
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

TASKS = ["fetch", "config", "lint", "compile", "test", "docs", "package", "deploy"]
DEPS = [("fetch", "compile"), ("config", "compile"), ("fetch", "lint"),
        ("compile", "test"), ("lint", "test"), ("compile", "docs"),
        ("test", "package"), ("docs", "package"), ("package", "deploy")]
order = kahn_topo(TASKS, DEPS)
assert order == ["fetch", "config", "lint", "compile", "test", "docs", "package", "deploy"]
pos = {t: i for i, t in enumerate(order)}
assert all(pos[u] < pos[v] for u, v in DEPS)          # every arrow points forward
assert kahn_topo(["a", "b"], [("a", "b"), ("b", "a")]) is None
```

Here is the same run with each node's remaining in-degree as a badge. Output nodes show their position instead.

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

Notice that compile needs two decrements before it is ready: one when fetch is output and one when config is. Its badge counts down 2, 1, 0. A node joins the queue only when its last blocker is gone.

### Why the leftover nodes prove a cycle

Suppose the queue empties with some nodes still not output. Each of them has in-degree at least 1 from another leftover node (arrows from output nodes were already subtracted). Start at any leftover node and walk backwards along an incoming arrow. You always land on another leftover node, and there are only finitely many, so you must eventually revisit one. That revisit is a directed cycle. So "output shorter than V" is a reliable cycle test, not just a symptom.

## DFS order and cycle detection

The second classic method reuses depth-first search from lesson 21. Recall that DFS gives each node a finish time, the moment all its descendants are done.

**Claim:** in a DAG, for every edge u → v, v finishes before u. So listing nodes by decreasing finish time (the **reverse postorder**) is a topological order.

Why: when DFS is inside u and looks at the edge u → v, v is in one of three states.

- **White** (not yet visited): DFS visits v now, and v finishes before u does.
- **Black** (finished): v already finished, so it finished before u.
- **Gray** (started but not finished): v is on the current recursion path, so there is a path v → … → u, and with the edge u → v that closes a cycle. In a DAG this cannot happen.

That third case is also the cycle detector. An edge into a gray node is called a **back edge**, and a directed graph has a cycle if and only if DFS finds a back edge.

```mermaid
stateDiagram-v2
    [*] --> White
    White --> Gray: DFS enters node
    Gray --> Black: all neighbours done
    Gray --> Cycle: edge to a gray node
    Black --> [*]
```

Notice there are three states, not two. A plain "visited" flag cannot tell a finished node (harmless) from a node on the current path (a cycle).

```python
def dfs_topo(nodes, edges):
    """Reverse-postorder topological sort with three-colour cycle detection.
    Returns (order, None) for a DAG or (None, cycle) otherwise.
    Time O(V + E). Space O(V + E); recursion depth up to V."""
    out = {n: [] for n in nodes}
    for u, v in edges:
        out[u].append(v)
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in nodes}
    path, postorder = [], []

    def visit(u):
        color[u] = GRAY
        path.append(u)
        for v in out[u]:
            if color[v] == GRAY:                      # back edge: cycle found
                return path[path.index(v):] + [v]
            if color[v] == WHITE:
                cycle = visit(v)
                if cycle:
                    return cycle
        color[u] = BLACK
        path.pop()
        postorder.append(u)                           # u finishes now
        return None

    for n in nodes:
        if color[n] == WHITE:
            cycle = visit(n)
            if cycle:
                return None, cycle
    return postorder[::-1], None

order2, cyc = dfs_topo(TASKS, DEPS)
pos2 = {t: i for i, t in enumerate(order2)}
assert cyc is None and all(pos2[u] < pos2[v] for u, v in DEPS)

MODULES = ["app", "auth", "db", "cache", "ui", "theme"]
IMPORTS = [("app", "auth"), ("app", "ui"), ("auth", "db"), ("db", "cache"),
           ("cache", "auth"), ("ui", "theme")]
assert dfs_topo(MODULES, IMPORTS) == (None, ["auth", "db", "cache", "auth"])
assert kahn_topo(MODULES, IMPORTS) is None
```

Here is the cycle search on that module import graph:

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

Notice that the cycle is found the moment DFS follows cache → auth, because auth is still gray. Kahn's algorithm would also report "cycle", but only as a set of stuck nodes; DFS hands you the exact loop to show in an error message.

Two DFS details matter in practice. First, the outer loop over all nodes is required, because a DAG may have several starting points. Second, for graphs with tens of thousands of nodes, convert `visit` to an explicit stack or raise Python's recursion limit, for the same reason as in lesson 21.

## Is the order unique?

Most DAGs have many valid orders. In the build graph, fetch and config can swap, and so can test and docs. Sometimes you need to know whether only one order exists, for example when reconstructing a sequence from pairwise "comes before" facts.

**A topological order is unique if and only if the DAG has a Hamiltonian path**, a path that visits every node exactly once. In practice: the order is unique exactly when every consecutive pair in it is joined by an edge.

The argument has two halves.

- If every consecutive pair (a, b) in the order has an edge a → b, the edges form a chain through all V nodes. Every valid order must respect that chain, so only one order exists.
- If some consecutive pair (a, b) has no edge a → b, swap them. No edge b → a can exist (b comes after a in a valid order), and every other node keeps its position. The swapped list is also valid, so the order is not unique.

```mermaid
flowchart LR
    subgraph unique["Unique: chain covers every node"]
        A1[a] --> B1[b] --> C1[c] --> D1[d]
        A1 --> C1
    end
    subgraph many["Not unique: b and c can swap"]
        A2[a] --> B2[b] --> D2[d]
        A2 --> C2[c] --> D2
    end
```

Notice the left graph has an extra edge a → c, but it does not matter: the chain a → b → c → d already pins the order. On the right, nothing orders b and c relative to each other.

The same fact shows up inside Kahn's algorithm: the order is unique exactly when the queue never holds more than one node. Both checks are O(V + E). The code below tests the theorem against brute force on every small DAG it generates.

```python
import itertools
import random

def topo_is_unique(nodes, edges):
    """True iff exactly one topological order exists. O(V + E)."""
    order = kahn_topo(nodes, edges)
    if order is None:
        return False                     # a cycle means zero orders
    eset = set(edges)
    return all((order[i], order[i + 1]) in eset for i in range(len(order) - 1))

def count_orders_brute(nodes, edges):
    """Count valid orders by trying every permutation. O(V! * E); tests only."""
    total = 0
    for perm in itertools.permutations(nodes):
        p = {n: i for i, n in enumerate(perm)}
        total += all(p[u] < p[v] for u, v in edges)
    return total

rng = random.Random(7)
for _ in range(300):
    n = rng.randint(1, 6)
    nodes = list(range(n))
    edges = [(u, v) for u in nodes for v in nodes if u < v and rng.random() < 0.5]
    rng.shuffle(edges)
    assert topo_is_unique(nodes, edges) == (count_orders_brute(nodes, edges) == 1)
```

## Modelling dependencies

Most mistakes with topological sort happen before any algorithm runs, when the problem is turned into a graph. Three questions settle the model.

**What is a node?** Usually the thing being scheduled: a task, a course, a package, a spreadsheet cell, a database migration. Sometimes it is less obvious. In the alien-alphabet puzzle the nodes are letters, not words.

**Which way does the arrow point?** Pick "prerequisite → dependent" and never mix it. "B needs A" becomes A → B. With that convention, Kahn's algorithm outputs prerequisites first, which is the order you execute in. If an input file lists "B depends on A" as the pair (B, A), flip it when you build the graph.

**Do you need the order, or the rounds?** A single order suits one worker. With many workers, what matters is which tasks can run at the same time. Run Kahn's algorithm one level at a time: everything in the queue at the start of a round is ready together.

```python
def parallel_rounds(nodes, edges):
    """Group a DAG into rounds of tasks that can run together.
    O(V + E) time and space. Raises ValueError on a cycle."""
    out = {n: [] for n in nodes}
    indeg = {n: 0 for n in nodes}
    for u, v in edges:
        out[u].append(v)
        indeg[v] += 1
    ready = [n for n in nodes if indeg[n] == 0]
    rounds, placed = [], 0
    while ready:
        rounds.append(ready)
        placed += len(ready)
        nxt = []
        for u in ready:
            for v in out[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    nxt.append(v)
        ready = nxt
    if placed < len(nodes):
        raise ValueError("dependency cycle")
    return rounds

assert parallel_rounds(TASKS, DEPS) == [["fetch", "config"], ["lint", "compile"],
                                        ["test", "docs"], ["package"], ["deploy"]]
assert parallel_rounds(list("ABCDE"), [("A", "B"), ("A", "C"), ("B", "D"),
                                       ("C", "D"), ("D", "E")]) == [["A"], ["B", "C"], ["D"], ["E"]]
```

The number of rounds equals the number of nodes on the longest path, counted in tasks. With unit-time tasks and unlimited workers, that is the fastest possible schedule. With real durations, you need the critical path computation in the worked example below.

## Worked example

Back to the build pipeline. Each task has a duration in minutes (illustrative): fetch 2, config 1, lint 1, compile 4, test 3, docs 2, package 1, deploy 2. With unlimited parallel workers, how soon can deploy finish, and which tasks have no slack?

**Step 1: get a topological order.** Kahn's algorithm gave fetch, config, lint, compile, test, docs, package, deploy.

**Step 2: walk the order and compute earliest start times.** A task can start when its slowest prerequisite finishes: start(t) = max(finish(p) for each prerequisite p), or 0 if it has none. Then finish(t) = start(t) + duration(t). Because we process tasks in topological order, every prerequisite's finish time is known by the time we need it.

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

Notice the highlighted rows in the final frame. fetch, compile, test, package and deploy each start exactly when their slowest prerequisite ends. That chain is the **critical path**: 2 + 4 + 3 + 1 + 2 = 12 minutes. Speeding up lint or docs does not help; speeding up compile does.

**Step 3: read off slack.** docs finishes at 8 but package does not start until 9, so docs has 1 minute of slack. lint finishes at 3 and test starts at 6, so lint has 3 minutes of slack. config finishes at 1 but compile waits for fetch until 2, so config has 1 minute.

```python
def earliest_finish(durations, edges):
    """Earliest finish time of every task with unlimited parallelism.
    This is the longest path in a DAG. O(V + E) time and space."""
    nodes = list(durations)
    order = kahn_topo(nodes, edges)
    if order is None:
        raise ValueError("dependency cycle")
    preds = {n: [] for n in nodes}
    for u, v in edges:
        preds[v].append(u)
    finish = {}
    for t in order:
        start = max((finish[p] for p in preds[t]), default=0)
        finish[t] = start + durations[t]
    return finish

DUR = {"fetch": 2, "config": 1, "lint": 1, "compile": 4,
       "test": 3, "docs": 2, "package": 1, "deploy": 2}
finish = earliest_finish(DUR, DEPS)
assert finish["deploy"] == 12
assert (finish["docs"], finish["lint"]) == (8, 3)
```

This is a **longest path** computation. Longest simple path is NP-hard in general graphs, but in a DAG it is easy, because the topological order lets you finish every predecessor before you look at a node. The same pattern, "process in topological order, combine predecessors' answers", is dynamic programming over a DAG, and it returns in module 6.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Kahn's algorithm | Iterative, no recursion limit; shows which tasks are ready in parallel | Reports a cycle only as stuck nodes | Schedulers, build tools, "how many rounds" questions |
| DFS reverse postorder | Returns the actual cycle path; fits other DFS work | Recursion depth up to V; three colours needed | Cycle reporting, dependency resolvers, compilers |
| Kahn with a min-heap instead of a queue | Lexicographically smallest order, deterministic output | O(V log V + E) instead of O(V + E) | Reproducible builds, "smallest order" puzzles |
| Brute-force permutations | Counts every order | O(V! × E) | Testing on 6 nodes or fewer, never in production |

Failure modes to plan for:

- **Edge direction reversed.** Writing test → compile instead of compile → test produces a valid-looking order that is backwards. Fix one convention ("arrow from prerequisite to dependent") and test with one known pair.
- **Missing isolated nodes.** Building the node list from edges drops tasks with no dependencies at all. Build the node list from the task list.
- **Cycle reported, user confused.** "Cycle detected" with no detail is hard to act on. Report the cycle path from DFS.
- **Duplicate edges.** Kahn counts in-degree per edge, so a duplicated edge needs two decrements. That still works, but deduplicate if the input is noisy and you also check uniqueness.

## Common mistakes

- **Two-colour cycle detection on a directed graph:** a diamond (a → b, a → c, b → d, c → d) reaches d twice and gets reported as a cycle. Use three colours and flag only edges into gray nodes.
- **Undirected cycle logic for directed graphs:** "a visited neighbour that is not my parent" detects cycles in undirected graphs only. Directed graphs need in-degrees or colours.
- **Returning postorder without reversing it:** DFS postorder lists dependents before their prerequisites. Reverse it.
- **Assuming the order is unique:** two runs with different input order can return different valid orders. If you need one canonical answer, use a min-heap or check the Hamiltonian path condition.
- **Forgetting the outer loop in DFS:** starting only from the first node misses parts of the graph not reachable from it. Loop over every node and start a DFS from each white one.

## In an interview

Common disguises: "can you finish all courses given prerequisites", "return an order to take the courses", "derive the alphabet of an alien language from a sorted word list", "minimum number of semesters", "build order for projects".

A strong answer:

1. States the edge direction explicitly: prerequisite → dependent.
2. Picks Kahn's algorithm (or DFS) and says why.
3. Explains cycle detection: Kahn's output is shorter than V, or DFS meets a gray node.
4. Gives O(V + E) time and space.

Likely follow-ups:

- **"How do you find the minimum number of semesters if you can take any number of courses at once?"** Run Kahn's algorithm level by level: everything in the queue at one time forms one semester. The number of levels equals the number of nodes on the longest path.
- **"Is the order unique?"** Only if every consecutive pair in it is an edge, which is the same as the DAG having a Hamiltonian path. In Kahn's terms, the queue never holds two nodes.
- **"What if the graph is too big for recursion?"** Use Kahn's algorithm, which is iterative, or an explicit-stack DFS.

## Practice

1. A sorted dictionary in an unknown alphabet contains, in order: "wt", "wf", "er", "ett", "rftt". What ordering of letters can you deduce, and is it unique?

> [!TIP]
> **Answer:** Compare each adjacent pair of words at the first differing letter: wt/wf gives t → f, wf/er gives w → e, er/ett gives r → t, ett/rftt gives e → r. The edges form w → e → r → t → f, which is a Hamiltonian path through all five letters, so the order w, e, r, t, f is unique. Watch for the invalid case where a longer word comes before its own prefix, such as "abc" before "ab".

2. You need the lexicographically smallest valid order of tasks labelled 0 to n − 1. What changes in Kahn's algorithm, and what does it cost?

> [!TIP]
> **Answer:** Replace the queue with a min-heap (`heapq`), so the smallest ready label always comes out first. Each node is pushed and popped once, so the cost becomes O(V log V + E) time and O(V + E) space. DFS reverse postorder cannot give this guarantee directly.

3. Courses: A needs nothing, B needs A, C needs A, D needs B and C, E needs D. If you can take any number of courses per semester, how many semesters are needed, and which courses go together?

> [!TIP]
> **Answer:** Run Kahn's algorithm in levels. Semester 1: A. Semester 2: B and C. Semester 3: D. Semester 4: E. Four semesters, equal to the number of nodes on the longest path A → B → D → E.

## Recap

- Model dependencies as arrows from prerequisite to dependent. A valid order exists if and only if the graph is a DAG.
- Kahn's algorithm (1962) repeatedly outputs in-degree-0 nodes; if fewer than V nodes come out, there is a cycle.
- DFS reverse postorder is also a topological order; an edge to a gray node is a back edge and proves a cycle.
- Both methods run in O(V + E) time.
- The order is unique if and only if the DAG has a Hamiltonian path: every consecutive pair is an edge.
- Processing nodes in topological order turns longest paths and critical paths into an O(V + E) pass.

## Further reading

- [Kahn (1962), Topological sorting of large networks](https://doi.org/10.1145/368996.369025): the original in-degree peeling method, written for large project networks.
- [Introduction to Algorithms, 4th edition (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): proves that reverse finish order is a topological sort and classifies DFS edges into tree, back, forward and cross edges.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lecture notes on DFS, topological sort and shortest paths in DAGs.
