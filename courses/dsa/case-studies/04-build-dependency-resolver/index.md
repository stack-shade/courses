---
title: "Design a build dependency resolver"
slug: "04-build-dependency-resolver"
number: 4
level: "intermediate"
summary: "Order and parallelise build tasks with topological sort, report cycles with the exact path, and rebuild only what changed using content hashes."
afterLesson: "22-topological-sort"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Kahn (1962), Topological sorting of large networks, Communications of the ACM"
    url: "https://doi.org/10.1145/368996.369025"
  - title: "Tarjan (1972), Depth-first search and linear graph algorithms, SIAM Journal on Computing"
    url: "https://doi.org/10.1137/0201010"
  - title: "Mokhov, Mitchell, Peyton Jones (2018), Build systems à la carte, ICFP"
    url: "https://doi.org/10.1145/3236774"
  - title: "Python documentation: graphlib"
    url: "https://docs.python.org/3/library/graphlib.html"
  - title: "Ninja build system manual"
    url: "https://ninja-build.org/manual.html"
  - title: "Bazel documentation: remote caching"
    url: "https://bazel.build/remote/caching"
---

## The problem

A team keeps all its code in one repository. A full build compiles protocol definitions, then libraries, then services, then runs the linker and packages everything. It has 30,000 build targets. Built one at a time, it takes about 50 minutes on a developer laptop.

Three complaints arrive in the same week:

1. "My laptop has 8 cores, but the build uses one." Targets run one after another even when they do not depend on each other.
2. "The build hung, then failed with `cannot order targets`. Which targets?" Somebody added a dependency that closed a loop, and the tool did not say where the loop is.
3. "I changed one comment and it rebuilt 4,000 targets." The tool decides what is stale by file modification times, and a branch switch touched every file.

All three are graph problems. Targets are nodes. "A needs B built first" is a directed edge. The build order is a **topological order** of that graph, the groups of targets that can run at the same time are its **levels**, a loop is a **cycle**, and "what changed" is a question about which nodes have new inputs.

This case study designs the resolver at the heart of a build tool: the component that reads the dependency graph and decides what to run, in which order and in parallel, and what to skip. It builds on [Topological sort](../../lessons/22-topological-sort/index.md) and [Graphs: BFS and DFS](../../lessons/21-graphs-bfs-and-dfs/index.md). It is written for a coding-plus-design interview: you are expected to write working code for the core algorithms and then talk about the system around them.

## Requirements

### Functional requirements

- Read target declarations: each target has a name, a command, a list of source files and a list of dependencies.
- Given one or more requested targets, build them and everything they need, and nothing else.
- Run independent targets in parallel, up to a configured number of workers.
- If the graph has a cycle, fail before running anything and print the cycle as a path, for example `api -> core -> app -> api`.
- If a dependency names a target that does not exist, fail and name both targets.
- Skip a target when its inputs are the same as in a previous build, and reuse the stored output.
- Explain why a target was rebuilt (`--explain`).

### Non-functional requirements

| Attribute | Target (illustrative) |
|---|---|
| No-op build (nothing changed) | Under 1 s for 30,000 targets |
| One-file edit | Rebuild only the targets that can see the change |
| Correctness | Never reuse an output whose inputs changed |
| Determinism | Same inputs, same plan, same output order in logs |
| Worker usage | Keep all workers busy while ready work exists |

Correctness beats speed. A build tool that is fast but sometimes skips a needed rebuild is worse than a slow one, because people stop trusting it and run clean builds, which throws all the speed away.

### Clarifying questions worth asking

- Are dependencies declared by people, or discovered by scanning source files? We assume declared, as in most large build tools. Discovered dependencies add a scanning step but do not change the algorithms.
- Do commands run locally or on remote machines? We start local and add remote execution in the Evolution section.
- Can outputs be shared between developers? We design the cache so they can.

## Estimates

All numbers below are illustrative assumptions for a mid-sized monorepo. Measure your own repository before you rely on any of them.

**Graph size**

- V = 30,000 targets.
- Average 8 direct dependencies per target, so E = 240,000 edges.
- Longest dependency chain: 25 targets. This is the depth of the graph and the number of levels.
- 400,000 source files, 6 GB in total.

**Operations**

- Kahn's algorithm touches each node once and each edge once: about V + E = 270,000 basic steps. In Python that is well under a second. In a compiled language it is a few milliseconds.
- Cycle detection with depth-first search is also O(V + E).
- Hashing: reading and hashing 6 GB of sources at an assumed 1 GB/s per core takes about 6 seconds on one core. That breaks the 1 s no-op budget, so we must avoid rehashing unchanged files (see the file hash cache below).
- A typical edit changes 1 to 20 files. With a stat-based cache, the no-op path is 400,000 `stat` calls plus hashing of the few changed files.

**Time budget for a no-op build (illustrative)**

| Step | Cost |
|---|---|
| Load and parse target declarations | 200 to 400 ms (often the largest step) |
| Check graph and compute levels | under 100 ms |
| `stat` 400,000 files, hash the changed ones | 200 to 400 ms with a warm OS cache |
| Compute 30,000 action keys, look them up | under 100 ms |

**Memory**

- In a compact form (integer IDs, arrays of edges), the graph needs about 240,000 × 4 bytes ≈ 1 MB for edges plus per-target metadata.
- In plain Python objects, budget roughly 1 KB per target including names and lists: about 30 MB.
- File hash cache: 400,000 entries of path, size, modification time and a 32-byte digest. At an assumed 200 bytes each in Python, about 80 MB. A compact on-disk format is much smaller.

The numbers tell us where the work is. The graph algorithms are cheap. Parsing, file I/O and running the actual commands dominate. So the resolver should do the graph work exactly once per build and spend its design effort on not running commands.

## API

The resolver has two interfaces: the command line people use, and a library interface the rest of the build tool calls.

### Command line

```text
$ build //app --jobs 8
$ build //app --explain
$ build //app --dry-run      # print the plan as levels, run nothing
```

A cycle fails fast with the path:

```text
$ build //app
error: dependency cycle: api -> core -> app -> api
  (each arrow means "depends on")
```

### Library interface

```python
# Pseudocode: the shape of the interface, not a full implementation.
from dataclasses import dataclass

@dataclass
class Target:
    command: str
    sources: list[str]
    deps: list[str]

class Resolver:
    def __init__(self, targets: dict[str, Target]) -> None: ...
    def closure(self, requested: list[str]) -> set[str]: ...        # requested + everything they need
    def levels(self, names: set[str]) -> list[list[str]]: ...       # raises CycleError(path)
    def plan(self, names: set[str]) -> list[str]: ...               # targets whose action key is not cached
    def run(self, names: set[str], jobs: int) -> dict[str, str]: ...  # name -> output digest
```

Two design choices are visible here. First, `levels` raises an error that carries the cycle path as data, not only as a message, so an editor plugin can highlight the files. Second, `plan` and `run` are separate, so `--dry-run` and `--explain` share the same logic as a real build.

## Data model

| Structure | Shape | Invariant |
|---|---|---|
| Targets | `name -> Target(command, sources, deps)` | Every name in `deps` is a key in the map. |
| Reverse edges | `name -> [dependents]` | `u in dependents[t]` exactly when `t in deps[u]`. |
| In-degree counters | `name -> int` | Equals the number of dependencies not yet built. Never negative. |
| File hash cache | `path -> (size, mtime_ns, digest)` | If size and mtime match the file on disk, the digest is the hash of its content. |
| Action cache | `action key -> output digest` | The key is a pure function of every input to the action. |
| Content store | `digest -> bytes` | Entries are immutable. The digest is the hash of the bytes. |

The **action key** is the most important idea in the data model. It is a hash of everything that can affect a target's output: its name, its command, the content hashes of its source files and the output digests of its dependencies. If two builds compute the same key, they must produce the same output, so the second one can reuse the first one's result.

Notice what the key does not contain: timestamps, the machine name or the absolute path of the checkout. Anything that changes between runs without changing the output would make every key unique and the cache useless.

```mermaid
flowchart LR
  N["name + command"] --> K["action key"]
  S["source content hashes"] --> K
  D["dependency output digests"] --> K
  K --> AC[("action cache")]
  AC --> O["output digest"]
  O --> CAS[("content store")]
```

Read the diagram from left to right. Three kinds of input feed one hash. The hash looks up an output digest, and the digest finds the bytes. Because dependency output digests are inputs, a change flows forward through the graph only if it actually changes an output.

## High-level design

```mermaid
flowchart TD
  B["Target files"] --> P["Parser"]
  P --> G["Graph + validation"]
  G --> C["Closure of requested targets"]
  C --> L["Cycle check + levels"]
  L --> H["Hasher + action keys"]
  H --> AC[("Action cache")]
  H --> S["Scheduler"]
  S --> W["Worker pool"]
  W --> CAS[("Content store")]
```

The pipeline runs top to bottom once per build:

1. **Parse** target declarations into the `Target` map.
2. **Validate**: every dependency exists.
3. **Closure**: walk from the requested targets along dependency edges with a BFS or DFS. Only these targets matter. Asking for `//cli` should not build `//docs`.
4. **Order**: Kahn's algorithm computes levels, or reports a cycle.
5. **Plan**: walk the levels in order, compute each action key and look it up. A hit means the output is reused.
6. **Schedule**: hand ready targets to workers as soon as their dependencies finish.
7. **Store**: each finished action writes its output to the content store and records `key -> digest` in the action cache.

The sequence for a build where one file changed looks like this:

```mermaid
sequenceDiagram
  participant Dev as Developer
  participant R as Resolver
  participant FH as File hash cache
  participant AC as Action cache
  participant W as Worker
  Dev->>R: build //app
  R->>R: closure, cycle check, levels
  R->>FH: stat sources
  FH-->>R: digests, rehash 1 changed file
  R->>AC: lookup key(cli)
  AC-->>R: miss
  R->>W: run cli
  W-->>R: output digest
  R->>AC: lookup key(app) with new cli digest
  AC-->>R: miss
  R->>W: run app
  W-->>R: done
  R-->>Dev: 2 rebuilt, 5 cached
```

Notice that the key for `app` can only be computed after `cli` has finished, because it includes `cli`'s output digest. Planning and running are interleaved level by level. A dry run cannot know for sure whether `app` will be rebuilt. It can only say "rebuild unless `cli`'s output turns out to be unchanged".

## Deep dives

### Topological levels for parallel builds

Kahn's algorithm keeps a count of unbuilt dependencies for each target. Targets with a count of zero are ready. When a target finishes, each of its dependents loses one from its count, and any that reach zero become ready.

The level-by-level version processes all ready targets as one batch. Level 0 is everything with no dependencies. Level k is everything whose last dependency was in level k − 1. A target's level equals the length of the longest dependency chain below it, so the number of levels is the depth of the graph.

```python
class CycleError(Exception):
    def __init__(self, path: list[str]):
        super().__init__("dependency cycle: " + " -> ".join(path))
        self.path = path


def check_graph(deps: dict[str, set[str]]) -> None:
    for target, ds in deps.items():
        for d in ds:
            if d not in deps:
                raise KeyError(f"{target} depends on unknown target {d}")


def find_cycle(deps: dict[str, set[str]]) -> list[str] | None:
    """Return one cycle as a path [a, b, ..., a], or None. Iterative DFS."""
    WHITE, GREY, BLACK = 0, 1, 2
    color = {t: WHITE for t in deps}
    for root in sorted(deps):
        if color[root] != WHITE:
            continue
        stack = [(root, iter(sorted(deps[root])))]
        color[root] = GREY
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                color[node] = BLACK
                stack.pop()
            elif color[child] == GREY:
                path = [n for n, _ in stack]
                return path[path.index(child):] + [child]
            elif color[child] == WHITE:
                color[child] = GREY
                stack.append((child, iter(sorted(deps[child]))))
    return None


def topo_levels(deps: dict[str, set[str]]) -> list[list[str]]:
    """Kahn's algorithm, one level at a time. deps[t] = targets t needs first."""
    check_graph(deps)
    indegree = {t: len(ds) for t, ds in deps.items()}
    dependents: dict[str, list[str]] = {t: [] for t in deps}
    for t, ds in deps.items():
        for d in ds:
            dependents[d].append(t)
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
        # Only targets on or behind a cycle keep indegree > 0.
        stuck = {t for t, n in indegree.items() if n > 0}
        raise CycleError(find_cycle({t: deps[t] & stuck for t in stuck}))
    return levels
```

Three details matter for a real tool:

- **Validation first.** `check_graph` rejects a dependency on an unknown target before any counting. Otherwise a typo shows up later as a confusing `KeyError`.
- **Sorted levels.** Sorting each level makes the plan deterministic, so logs and test output are stable. It costs O(V log V), which is fine at 30,000 targets.
- **Cycle check for free.** If the loop ends before every target has been placed, the leftover targets are on a cycle or depend on one. That is the trigger for cycle reporting, described in the next section.

Run it on a small graph with seven targets:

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

Notice two things. Each level is a set of targets that cannot depend on each other, so they are safe to run at the same time. And `cli` needs two levels to become ready: its count goes from 2 to 1 after level 0, and to 0 after level 1.

The code was tested with python3.11 like this, including a property test on random graphs that checks every dependency lands in an earlier level:

```python
deps = {
    "proto": set(), "util": set(),
    "core": {"proto", "util"}, "docs": {"proto"},
    "api": {"core"}, "cli": {"core", "util"},
    "app": {"api", "cli"},
}
assert topo_levels(deps) == [["proto", "util"], ["core", "docs"], ["api", "cli"], ["app"]]
```

#### Levels are a plan, not a schedule

Levels are easy to explain and print, but running them with a barrier (wait for the whole level to finish before starting the next) wastes time. Suppose the costs, in minutes, are proto 2, util 1, core 4, docs 6, api 3, cli 2 and app 1. With a barrier, level 1 waits for `docs` (6 minutes) even though `api` only needs `core` (4 minutes). The total is 2 + 6 + 3 + 1 = 12 minutes.

A **ready-queue scheduler** starts a target the moment its own dependencies finish. With enough workers, the total is the **critical path**, the most expensive chain: proto 2 + core 4 + api 3 + app 1 = 10 minutes. When there are fewer workers than ready targets, give priority to the target with the longest remaining chain, because it is the one most likely to delay the end of the build.

```python
import heapq

from build import topo_levels


def critical_path(deps, cost):
    """Longest cost from each target to the end of the build (itself included)."""
    dependents = {t: [] for t in deps}
    for t, ds in deps.items():
        for d in ds:
            dependents[d].append(t)
    tail = {}
    for level in reversed(topo_levels(deps)):
        for t in level:
            tail[t] = cost[t] + max((tail[u] for u in dependents[t]), default=0)
    return tail


def simulate(deps, cost, workers):
    """Ready-queue scheduler: start a task the moment its deps finish.
    Ties go to the task with the longest critical path. Returns makespan."""
    tail = critical_path(deps, cost)
    waiting = {t: len(ds) for t, ds in deps.items()}
    dependents = {t: [] for t in deps}
    for t, ds in deps.items():
        for d in ds:
            dependents[d].append(t)
    ready = [(-tail[t], t) for t, n in waiting.items() if n == 0]
    heapq.heapify(ready)
    running, now, free = [], 0, workers   # running: (finish time, task)
    while ready or running:
        while ready and free:
            _, t = heapq.heappop(ready)
            heapq.heappush(running, (now + cost[t], t))
            free -= 1
        now, t = heapq.heappop(running)
        free += 1
        for u in dependents[t]:
            waiting[u] -= 1
            if waiting[u] == 0:
                heapq.heappush(ready, (-tail[u], u))
    return now


def level_barrier(levels, cost):
    """Makespan when each level waits for the whole previous level (unlimited workers)."""
    return sum(max(cost[t] for t in level) for level in levels)
```

Tested with the costs above:

```python
cost = {"proto": 2, "util": 1, "core": 4, "docs": 6, "api": 3, "cli": 2, "app": 1}
assert level_barrier(topo_levels(deps), cost) == 12
assert simulate(deps, cost, workers=8) == 10   # the critical path
assert simulate(deps, cost, workers=1) == 19   # one worker: the sum of all costs
```

Two facts bound any schedule. You cannot finish faster than the critical path, and you cannot finish faster than total work divided by the number of workers. With 2 workers this example takes 11 minutes, close to both bounds. The critical path is also the best answer to "why is my build slow?": shortening any target that is not on it does not help.

Python's standard library has this pattern built in. `graphlib.TopologicalSorter` offers `get_ready()` and `done()`, which is the ready-queue interface, and raises `graphlib.CycleError` with the cycle as a list of nodes.

### Cycle reporting with the cycle path

A cycle means no valid build order exists. The tool must stop, and the error message is the product. "Graph has a cycle" makes a developer search 30,000 targets. "api -> core -> app -> api" tells them which three files to open.

Kahn's algorithm detects a cycle but cannot name it. When it gets stuck, the leftover targets include every target on a cycle, plus targets that merely depend on one. Every leftover target still has at least one leftover dependency, so following dependencies inside the leftover set must eventually repeat a node. We hand that smaller set to a depth-first search that finds the path.

The DFS colours each target:

- **White**: not visited yet.
- **Grey**: on the current DFS path, still being explored.
- **Black**: finished; all its dependencies are explored and none lead back.

An edge to a grey node is a **back edge**: it points to a node on the current path, so the path from that node to here, plus the edge, is a cycle. The stack already holds that path in order.

```mermaid
flowchart LR
  A["api (grey)"] --> C["core (grey)"]
  C --> P["app (grey)"]
  P -->|"back edge"| A
  C --> U["util (black)"]
```

Notice that `util` is black, so reaching it again is not a cycle. Only an edge back to a grey node closes a loop.

The `find_cycle` function in the code above uses an explicit stack of `(node, iterator over children)` pairs instead of recursion. Python's default recursion limit is about 1,000 frames, and a long chain of targets could exceed it. With the test graph plus a bad edge `core -> app`, it reports:

```python
bad = dict(deps, core={"proto", "util", "app"})
try:
    topo_levels(bad)
except CycleError as e:
    print(e)          # dependency cycle: api -> core -> app -> api
    for a, b in zip(e.path, e.path[1:]):
        assert b in bad[a]   # every arrow is a real dependency
```

The test suite checks that property on hundreds of random graphs with injected cycles.

Some practical choices:

- **Report one cycle or all?** One cycle is enough to unblock the developer, and they fix one at a time. To report every problem at once, run Tarjan's strongly connected components algorithm (also O(V + E)). Each component with more than one node, or with a self-loop, contains at least one cycle. Print one cycle from each.
- **Self-loops.** A target that lists itself is a cycle of length one: `find_cycle({"a": {"a"}})` returns `["a", "a"]`.
- **Map back to source lines.** Store the file and line where each dependency was declared, and print them next to each arrow.

### Incremental rebuild from content hashes

The third complaint was "I changed one comment and it rebuilt 4,000 targets". There are two classic ways to decide that a target is stale.

**Timestamps.** Rebuild a target if any input is newer than its output. This is cheap, since it needs one `stat` per file. But it is wrong in both directions. Switching branches, restoring from a backup or a clock change can make old content look new, which causes wasted rebuilds. Copying an older file over a newer one can make new content look old, which causes a missed rebuild.

**Content hashes.** Rebuild a target if the hash of its inputs has not been seen before. This is correct as long as the key covers every input. It also gives two strong extra properties:

- **Shared caching.** The same key on another machine means the same output, so a team can share one cache.
- **Early cutoff.** If a rebuilt target produces the same output bytes as before, its output digest does not change, so its dependents' keys do not change, and the rebuild stops spreading.

```python
import hashlib
from dataclasses import dataclass, field


def h(*parts: str) -> str:
    sha = hashlib.sha256()
    for p in parts:
        sha.update(p.encode())
        sha.update(b"\0")
    return sha.hexdigest()[:16]


@dataclass
class Target:
    command: str
    sources: list[str]
    deps: list[str] = field(default_factory=list)


def incremental_build(targets, files, levels, cache, run):
    """Rebuild only targets whose action key is not in the cache.

    files: path -> file content. cache: action key -> output hash.
    run(name) builds one target and returns its output content.
    Returns (outputs: name -> output hash, rebuilt: list of names).
    """
    outputs, rebuilt = {}, []
    for level in levels:
        for name in level:
            t = targets[name]
            key = h(name, t.command,
                    *(h(p, files[p]) for p in sorted(t.sources)),
                    *(outputs[d] for d in sorted(t.deps)))
            if key not in cache:
                cache[key] = h(run(name))
                rebuilt.append(name)
            outputs[name] = cache[key]
    return outputs, rebuilt
```

The function walks levels in order, so every dependency's output digest is known before its dependents' keys are computed. This is a sequential version for clarity. A parallel version computes each key when the target becomes ready in the scheduler.

We tested it with a fake `run` function, a dictionary of file contents and the same seven targets:

```python
cache = {}
out1, r1 = incremental_build(targets, files, levels, cache, run)
assert r1 == ["proto", "util", "core", "docs", "api", "cli", "app"]  # cold cache

_, r2 = incremental_build(targets, files, levels, cache, run)
assert r2 == []                                # nothing changed: nothing runs

files["cli/m.py"] = "main v2"
_, r3 = incremental_build(targets, files, levels, cache, run)
assert r3 == ["cli", "app"]                    # only cli and what depends on it

files["util/u.py"] = "def u(): 1# note"        # comment-only edit
_, r4 = incremental_build(targets, files, levels, cache, run)
assert r4 == ["util"]                          # early cutoff: same output

files["cli/m.py"] = "main"                     # revert the cli edit
_, r5 = incremental_build(targets, files, levels, cache, run)
assert r5 == []                                # old keys are still cached
```

The `r4` case is early cutoff. The fake `run` drops comments from `util`'s output, so after the comment edit `util` rebuilds but produces identical output. `core` and `cli` see the same `util` digest and keep their keys. The `r5` case shows something timestamps cannot do: reverting a change hits the cache from two builds ago, so nothing runs.

```mermaid
stateDiagram-v2
  [*] --> Waiting
  Waiting --> Keyed: all deps finished
  Keyed --> Cached: key in action cache
  Keyed --> Running: key missing
  Running --> Done: store output digest
  Cached --> Done
  Done --> [*]
```

Each target moves through these states. A target can only be keyed once all its dependencies are done, because their output digests are part of its key.

#### Making hashing cheap

Hashing 6 GB on every build would break the 1-second budget. The file hash cache stores `(size, mtime_ns, digest)` per path. On the next build, if size and modification time are unchanged, reuse the digest without reading the file. Otherwise read and hash it. Timestamps are used here only as a hint that the file might have changed, and a changed timestamp costs one rehash, not a rebuild. The rebuild decision is still based on content.

There is one known gap. A file modified twice within the timestamp resolution, with the same size, can keep a stale digest. Tools handle this by distrusting entries whose timestamp is very close to the time the cache was written, and rehashing those.

#### What the key must include

The cache is only correct if every input is in the key. Common misses are:

- **Undeclared inputs**: a compiler reads a header that is not listed in `sources`. Change the header and the key does not change, so a stale output is reused. Sandboxing actions so they can only see declared files catches this early.
- **Tool versions and flags**: upgrading the compiler must change the key. Treat the toolchain as an input.
- **Environment variables** that change the output.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Undeclared input | Stale output reused after an edit | Sandbox actions; treat any file read outside the declared list as an error |
| Non-deterministic output (timestamps, random IDs in binaries) | Early cutoff never fires; shared cache hit rate drops | Strip timestamps, sort archive entries, fix seeds |
| Long critical path | Adding workers stops helping | Report the critical path; split the long targets |
| Parsing target files | No-op build slower than budget | Keep a resident daemon that holds the parsed graph and reparses only changed files |
| Hashing large files | Slow no-op builds after branch switch | Stat-based hash cache; hash in parallel |
| Cache poisoned by a bad write | Wrong output served to everyone | Verify digests on read; content store entries are immutable |
| Remote cache slow or down | Builds stall on lookups | Time out lookups and fall back to local execution |
| Huge fan-out target (everything depends on `util`) | Any edit there rebuilds most of the repo | Split the target; early cutoff on stable interfaces |

The two failures that hurt most are the silent ones: an undeclared input and a nondeterministic output. Neither causes an error. The first produces wrong builds, and the second slowly erodes cache hits until someone asks why builds got slow.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Kahn's algorithm | Levels and ready queue fall out naturally; detects cycles | Cannot name the cycle alone | Scheduling builds |
| DFS post-order topological sort | One pass gives an order and the cycle path | No natural notion of "ready now" | Static ordering, cycle reports |
| Level barrier | Simple; easy to print and reason about | Waits for the slowest target in each level | Small builds, explanations, dry runs |
| Ready-queue scheduler | Total time near the critical path | More state; needs priorities to be good | Real builds |
| Timestamp staleness | One `stat` per file; no hashing | Wrong after branch switches and copies; no sharing | Small local projects |
| Content-hash keys | Correct, shareable, early cutoff, reverts hit the cache | Hashing cost; must capture every input | Any build that is shared or large |

Content hashes with a stat-based hash cache combine the speed of timestamps with the correctness of hashes. That is why most modern build tools use some form of it.

## Evolution

**At 10× (300,000 targets, a team of hundreds).**

- Parsing dominates. Run a long-lived build daemon that keeps the graph in memory and watches the file system, so a no-op build only reparses changed declaration files.
- Share the action cache and content store between developers and CI. A developer pulling the main branch gets most outputs from the cache instead of building them.
- Store the graph with integer IDs and flat arrays instead of string-keyed dictionaries. This cuts memory by roughly an order of magnitude and speeds up traversal.

**At 100× (3 million targets, thousands of machines).**

- **Remote execution**: workers become a cluster. Actions are sent with their input digests, and the worker fetches inputs from the content store. The resolver stays the same; only `run` changes.
- The local machine can no longer afford to download every output. Fetch only what the developer asked for, and leave intermediate outputs in the remote store.
- **Incremental graph updates**: instead of recomputing levels from scratch, update in-degrees and levels only around the edges that changed.
- Cache eviction becomes a real problem. Evict by least recent use, and never evict an entry that an in-flight build depends on.

## Interview walkthrough

This is a coding-plus-design interview. Expect to write the ordering and cycle code for real, then discuss the system.

| Minutes | Phase | What to say and do |
|---|---|---|
| 0–5 | Clarify | Inputs (targets, deps), outputs (order, parallel groups), cycles, missing deps, scale (30,000 targets) |
| 5–15 | Code levels | Write Kahn with levels; state O(V + E); mention sorting for determinism |
| 15–22 | Code cycles | Explain why Kahn's leftover set contains a cycle; write the grey/black DFS; return the path |
| 22–28 | Test | Diamond graph, self-loop, two-node cycle, missing dependency, empty graph |
| 28–38 | Design | Action keys from content hashes; early cutoff; stat-based hash cache; undeclared inputs |
| 38–45 | Scale | Ready queue and critical path; shared cache; remote execution at 100× |

Likely follow-ups:

- **"Why not just use recursion for the DFS?"** A deep chain can exceed Python's default recursion limit of about 1,000 frames. An explicit stack has no such limit and makes the path easy to read off.
- **"Your levels are correct. Are they the fastest schedule?"** No. A barrier per level waits for the slowest target in each level. A ready queue with critical-path priority is closer to optimal. With limited workers, finding the truly optimal schedule is NP-hard, so priority heuristics are the practical answer.
- **"How do you know your cache is correct?"** It is correct exactly when the key covers every input. Sandbox actions so undeclared reads fail, and in CI occasionally rebuild with the cache off and compare outputs.
- **"A developer reverts a change. What runs?"** Nothing, if the old outputs are still in the cache, because the old keys come back. Timestamp-based tools would rebuild.

## Further reading

- [Kahn (1962), Topological sorting of large networks](https://doi.org/10.1145/368996.369025): the original in-degree-counting algorithm.
- [Tarjan (1972), Depth-first search and linear graph algorithms](https://doi.org/10.1137/0201010): strongly connected components in linear time, useful for reporting every cycle at once.
- [Mokhov, Mitchell, Peyton Jones (2018), Build systems à la carte](https://doi.org/10.1145/3236774): a clear framework that separates the scheduler from the rebuild strategy, including early cutoff and cloud caches.
- [Python graphlib documentation](https://docs.python.org/3/library/graphlib.html): a standard-library topological sorter with a `get_ready()` and `done()` interface for parallel work.
- [Ninja manual](https://ninja-build.org/manual.html): a small, fast build executor; its notes on dependency discovery and restat are worth reading.
- [Bazel remote caching](https://bazel.build/remote/caching): how one build tool splits an action cache from a content-addressed store.
