---
title: "Design a build dependency resolver"
subtitle: "Case study 4: order, parallelise and skip work with graphs"
---

<!-- layout: title -->
# Design a build dependency resolver
Topological levels, cycle paths and content-hash caching

???
A build tool is a graph algorithm with a user interface. In this case study we design the part that decides what to run, in which order, in parallel, and what to skip. We will write real code for the ordering and the cycle report, then design the cache around it.

---

<!-- layout: bullets -->
# Three complaints, three graph problems
- "It uses one core of eight": find **parallel levels**
- "It failed with a cycle. Where?": report the **cycle path**
- "One comment rebuilt 4,000 targets": decide staleness by **content**
- Targets are nodes; "needs" is a directed edge

???
Every complaint maps to a graph question. Parallelism is about which nodes have no unfinished dependencies. A cycle error is useless without the path. And unnecessary rebuilds come from asking the wrong question about what changed.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **30,000** targets, **240,000** dependency edges
- **270,000** steps for Kahn: well under 1 s in Python
- **6 GB** of sources: about 6 s to hash on one core
- **1 s** budget for a no-op build

???
These numbers are illustrative assumptions. The graph work is cheap, linear in nodes plus edges. Hashing every source on every build would blow the one-second budget, so we will need a file hash cache. Parsing and running commands dominate, so the design focuses on not running commands.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  P["Parse"] --> G["Validate + closure"]
  G --> L["Cycle check + levels"]
  L --> H["Action keys"]
  H --> AC[("Action cache")]
  H --> S["Scheduler"]
  S --> W["Workers"]
  W --> CAS[("Content store")]
```
Graph work happens once per build; commands are the expensive part.

???
We parse target declarations, check every dependency exists, and keep only the targets the request needs. Then we order them or report a cycle. Each target gets an action key; a cache hit means we reuse the stored output, a miss goes to a worker.

---

<!-- layout: code -->
# Kahn's algorithm, one level at a time
```python
level = sorted(t for t, n in indegree.items() if n == 0)
levels, done = [], 0
while level:
    levels.append(level)
    done += len(level)
    nxt = []
    for t in level:
        for u in dependents[t]:
            indegree[u] -= 1
            if indegree[u] == 0:
                nxt.append(u)
    level = sorted(nxt)
if done < len(deps):
    raise CycleError(find_cycle(leftover_subgraph))
```

???
Each target starts with a count of unbuilt dependencies. Everything at zero forms the current level. Finishing a level lowers its dependents' counts, and those reaching zero form the next level. If we finish with targets left over, those targets are on or behind a cycle. Sorting each level keeps the plan deterministic.

---

<!-- layout: anim -->
# Levels on seven targets
```anim
{
  "type": "graph",
  "title": "Kahn's algorithm, one level at a time",
  "interval": 2200,
  "nodes": [
    {"id": "proto", "label": "proto", "col": 0, "row": 0},
    {"id": "util", "label": "util", "col": 0, "row": 2},
    {"id": "docs", "label": "docs", "col": 1, "row": 0},
    {"id": "core", "label": "core", "col": 1, "row": 1},
    {"id": "api", "label": "api", "col": 2, "row": 0},
    {"id": "cli", "label": "cli", "col": 2, "row": 2},
    {"id": "app", "label": "app", "col": 3, "row": 1}
  ],
  "edges": [
    {"from": "proto", "to": "docs"},
    {"from": "proto", "to": "core"},
    {"from": "util", "to": "core"},
    {"from": "core", "to": "api"},
    {"from": "core", "to": "cli"},
    {"from": "util", "to": "cli"},
    {"from": "api", "to": "app"},
    {"from": "cli", "to": "app"}
  ],
  "frames": [
    {"status": {"proto": "in 0", "util": "in 0", "core": "in 2", "docs": "in 1", "api": "in 1", "cli": "in 2", "app": "in 2"}, "caption": "Count unbuilt dependencies for each target. proto and util have none."},
    {"active": ["proto", "util"], "muted": [], "status": {"proto": "level 0", "util": "level 0", "core": "in 2", "docs": "in 1", "api": "in 1", "cli": "in 2", "app": "in 2"}, "caption": "Level 0: proto and util have no unbuilt deps, so they build in parallel."},
    {"active": ["core", "docs"], "edges": [["proto", "core"], ["proto", "docs"], ["util", "core"], ["util", "cli"]], "muted": ["proto", "util"], "status": {"core": "in 0", "docs": "in 0", "api": "in 1", "cli": "in 1", "app": "in 2", "proto": "built", "util": "built"}, "caption": "Finishing level 0 lowers counts. Now ready: core, docs."},
    {"active": ["core", "docs"], "muted": ["proto", "util"], "status": {"core": "level 1", "docs": "level 1", "api": "in 1", "cli": "in 1", "app": "in 2", "proto": "built", "util": "built"}, "caption": "Level 1: core and docs have no unbuilt deps, so they build in parallel."},
    {"active": ["api", "cli"], "edges": [["core", "api"], ["core", "cli"]], "muted": ["proto", "util", "core", "docs"], "status": {"api": "in 0", "cli": "in 0", "app": "in 2", "proto": "built", "util": "built", "core": "built", "docs": "built"}, "caption": "Finishing level 1 lowers counts. Now ready: api, cli."},
    {"active": ["api", "cli"], "muted": ["proto", "util", "core", "docs"], "status": {"api": "level 2", "cli": "level 2", "app": "in 2", "proto": "built", "util": "built", "core": "built", "docs": "built"}, "caption": "Level 2: api and cli have no unbuilt deps, so they build in parallel."},
    {"active": ["app"], "edges": [["api", "app"], ["cli", "app"]], "muted": ["proto", "util", "core", "docs", "api", "cli"], "status": {"app": "in 0", "proto": "built", "util": "built", "core": "built", "docs": "built", "api": "built", "cli": "built"}, "caption": "Finishing level 2 lowers counts. Now ready: app."},
    {"active": ["app"], "muted": ["proto", "util", "core", "docs", "api", "cli"], "status": {"app": "level 3", "proto": "built", "util": "built", "core": "built", "docs": "built", "api": "built", "cli": "built"}, "caption": "Level 3: only app is left, and its deps are all built."},
    {"status": {"proto": "L0", "util": "L0", "core": "L1", "docs": "L1", "api": "L2", "cli": "L2", "app": "L3"}, "caption": "All 7 targets built in 4 parallel levels instead of 7 sequential steps."}
  ]
}
```
Each level is a set of targets that cannot depend on each other.

???
At the start, proto and util have no dependencies, so they form level 0. Finishing them makes core and docs ready, while cli still waits on core. Level 2 is api and cli, and app is last. Seven targets run in four parallel steps.

---

<!-- layout: compare -->
# Levels are a plan, not a schedule
## Level barrier
- Wait for the whole level to finish
- Example costs: **12 minutes**
- Easy to print and explain
## Ready queue
- Start a target when its own deps finish
- Same example: **10 minutes**, the critical path
- Prioritise the longest remaining chain

???
With a barrier, api waits for docs, which takes six minutes, even though api only needs core. A ready queue starts api as soon as core is done. With enough workers the total equals the critical path: proto, core, api and app, which add up to ten minutes.

---

<!-- layout: statement -->
# A cycle error is only useful if it names the cycle
"api -> core -> app -> api" beats "graph has a cycle"

???
Kahn's algorithm can tell you a cycle exists, but not where. The leftover targets all still have a leftover dependency, so a cycle must exist among them. We run a depth-first search on just that leftover set to recover the path.

---

<!-- layout: code -->
# Grey means "on the current path"
```python
while stack:
    node, children = stack[-1]
    child = next(children, None)
    if child is None:
        color[node] = BLACK
        stack.pop()
    elif color[child] == GREY:          # back edge
        path = [n for n, _ in stack]
        return path[path.index(child):] + [child]
    elif color[child] == WHITE:
        color[child] = GREY
        stack.append((child, iter(sorted(deps[child]))))
```

???
The DFS keeps an explicit stack, so a long chain cannot hit Python's recursion limit. An edge to a grey node points back into the current path, and that slice of the stack is the cycle in order. Black nodes are finished, so reaching one again is not a cycle.

---

<!-- layout: diagram -->
# The action key
```mermaid
flowchart LR
  N["name + command"] --> K["action key"]
  S["source hashes"] --> K
  D["dep output digests"] --> K
  K --> AC[("action cache")]
  AC --> O["output digest"]
```
No timestamps, hostnames or absolute paths in the key.

???
The key hashes everything that can change the output. If the key was seen before, the stored output is reused. Because dependency output digests are part of the key, a change only travels forward if it actually changes an output.

---

<!-- layout: compare -->
# Timestamps versus content hashes
## Timestamps
- One `stat` per file, no hashing
- Branch switch: needless rebuilds
- Copying old files: missed rebuilds
## Content hashes
- Correct if the key covers every input
- **Early cutoff**: same output stops the wave
- Reverts and teammates hit the cache

???
Timestamps answer "is this file newer?", which is the wrong question. Content hashes answer "have I seen these exact inputs?". We still use timestamps, but only as a hint for when to rehash a file, never to decide whether to rebuild.

---

<!-- layout: bullets -->
# Silent failures to design against
- **Undeclared inputs**: stale output reused; sandbox the actions
- **Nondeterministic outputs**: early cutoff and sharing stop working
- **Long critical path**: more workers stop helping
- **Slow parsing**: keep a daemon with the graph in memory

???
The worst failures raise no error. An undeclared header means a change does not change the key, so the build is wrong. Timestamps embedded in binaries make every output unique, so caching quietly decays. Reporting the critical path tells people which targets to split.

---

<!-- layout: quiz -->
# A comment-only edit to util rebuilds util with identical output. What runs next?
- Every target that depends on util
- Only core, because it is in the next level
- Nothing else: dependents keep the same keys (correct)
- The whole build, because util is at level 0

???
The dependents' keys include util's output digest, not util's source hash. If the output bytes are identical, the digest is identical, so core and cli compute the same keys as before and hit the cache. This is early cutoff, and it depends on deterministic outputs.

---

<!-- layout: recap -->
# Recap
- Kahn's algorithm gives an order, parallel levels and cycle detection in O(V + E)
- Schedule with a ready queue; the critical path bounds total time
- Find the cycle path with a grey/black DFS on the leftover targets
- Key actions by content hashes of every input; reuse cached outputs
- Early cutoff and reverts hitting the cache come free with content keys

???
The graph algorithms are short and linear time, so write them carefully and test them on cycles and diamonds. The system design effort goes into the action key: as long as it covers every input, caching is safe, shareable and fast. Next we move from ordering to distance with a route planner.
