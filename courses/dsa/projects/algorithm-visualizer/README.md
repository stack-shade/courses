---
title: "Build an algorithm visualizer"
slug: "algorithm-visualizer"
level: "capstone"
afterLesson: "30-interview-strategy"
summary: "Build a tool that animates sorting, searching, graph and dynamic programming algorithms from their real execution, with tests that prove every frame sequence matches what the algorithm actually did."
estimatedHours: 20
status: "review"
---

## Brief

Many algorithm animations are drawn by hand. Someone decides what the array "should" look like at each step and writes the frames. Hand-drawn frames can be wrong, and nothing catches it. Your visualizer works the other way. The algorithm runs for real, on real data. Every comparison, swap, visit and table write it makes is recorded as an event. The frames are built from those events, and tests prove the frames match the run.

This capstone pulls the whole course together. You implement algorithms from every module, you design an event format (a small data-structure problem of its own), you test with references and invariants, and you explain each algorithm well enough that the captions teach it.

Python 3.10 or newer is the reference language for the algorithms and the tests. The player can be anything: a terminal UI using the standard library, a static HTML page that loads a JSON trace, or a desktop app. A common split is Python for algorithms and traces, and a small web page for playback.

Read first: [Interview strategy](../../lessons/30-interview-strategy/index.md) for the explanation habits the captions need, plus the lessons for each algorithm you choose. The course's own animated figures use the format in [the animations standard](../../../../shared/standards/animations.md); exporting to it is a stretch goal.

## Requirements

Functional:

- **Algorithms.** Visualize at least seven, covering all four groups:

| Group | Required | Choose at least one more from |
|---|---|---|
| Sorting | insertion sort, merge sort | quicksort (Lomuto or Hoare), heap sort, counting sort |
| Searching | binary search (lower bound) | two-pointer pair sum, sliding window maximum |
| Graphs | BFS on a grid, Dijkstra on a weighted graph | DFS, topological sort (Kahn), union-find, Prim |
| Dynamic programming | longest common subsequence or edit distance, with the table and the reconstructed answer | 0/1 knapsack, coin change |

- **One function, two modes.** Each algorithm is a normal function that also takes an optional tracer. With tracing off, it is the same code your tests compare against a reference. There is no second, "for display" copy of the algorithm.
- **Events, then frames.** The traced run produces an event log (for example `compare`, `swap`, `write`, `visit`, `relax`, `push`, `pop`, `cell`). A separate renderer turns the log into frames: the full visible state at each step, with highlights, pointers and a caption.
- **Player.** Play, pause, step forward, step back, restart, and choose speed. Show a counter of comparisons and writes so far. Load your own input (an array, a grid, a graph or two strings) as well as random input.
- **Captions** are generated from events and say what changed and why, in one short sentence ("Compare 7 and 3: out of order, swap them.").

Non-functional:

- Each algorithm's output matches a reference implementation on random inputs.
- Each frame sequence is proven to match the real execution (see the testing requirements below).
- Tracing off costs little. Measure the overhead of the disabled tracer on a large input and report it.
- Traces of large inputs stay usable: cap or sample frames for display, but never drop events from the log the tests check.

**Testing requirements.** These are the core of the project. For every algorithm, write all five kinds of test:

1. **Output against a reference.** Sorting against `sorted()`, binary search against `bisect.bisect_left`, BFS distances against a plain BFS you wrote separately, Dijkstra against Bellman-Ford, and LCS or edit distance against a memoised recursive version. Use at least 500 random inputs per algorithm, including empty inputs, single elements, duplicates and unreachable nodes.
2. **Replay.** Starting from the input, apply the events one by one with a small, independent `replay()` function. Every intermediate state must equal the corresponding frame, and the final state must equal the algorithm's real output.
3. **Invariants per frame.** Check the property that makes the algorithm correct, at every step. For example: after outer step i of insertion sort, the first i + 1 items are sorted and the multiset of values is unchanged. Binary search's answer always stays inside `[lo, hi]`. BFS visits nodes in non-decreasing distance. Dijkstra settles nodes in non-decreasing distance. Each DP cell, when written, equals the recurrence applied to cells already written.
4. **Counts against independent counters.** The number of `compare` events equals the number of comparisons counted by a wrapper class whose `__lt__` and `__le__` increment a counter. The number of `relax` events equals the edges examined. This catches algorithms that do work without emitting events.
5. **Golden traces.** For 2 or 3 small fixed inputs per algorithm, check the exact event list against one you worked out by hand and committed. These catch unintended changes when you refactor.

## Milestones

1. **Event model and tracer (3 h).** Define the event types and a `Tracer` that records them and is a no-op when disabled. Write `replay()` for array events. Instrument insertion sort and get all five kinds of test passing for it before you write any UI.
2. **Array algorithms (4 h).** Add merge sort (show the auxiliary array as part of the state), binary search with `lo`, `mid` and `hi` pointers, and your extra choice. Write the five kinds of test for each. Add the comparison-counting wrapper and use it for every sort.
3. **Renderer and player (4 h).** Turn event logs into frames with highlights, pointers and captions. Build the player with step back and forward. Frames must be pure data, so the player never calls the algorithm.
4. **Graph algorithms (4 h).** Add BFS on a grid (show the frontier and visited cells) and Dijkstra (show tentative distances, the heap's top and settled nodes). Write `replay()` for graph state, then the five kinds of test. Use Bellman-Ford as Dijkstra's reference.
5. **Dynamic programming (2 h).** Add LCS or edit distance. Emit one event per cell write, then events for the traceback. Check each cell against the recurrence in an invariant test, and the final answer against a memoised recursive reference.
6. **Measure, polish and present (3 h).** Measure tracer overhead (tracing off against an uninstrumented copy used only in the benchmark, and tracing on) at n = 1,000 and n = 100,000 for one sort. Check that the number of events grows the way the algorithm's complexity says it should: about n²/4 compares for insertion sort on random input, and at most about n log2 n for merge sort. Write the docs and record a 3-minute demo.

## Deliverables

- A repository with the algorithms, tracer, renderer, player and tests. One command runs all tests, and one command opens the player.
- `README.md`: how to run it, the event format with one example per event type, and a screenshot or text capture of the player.
- `TESTING.md`: for each algorithm, the reference used, the invariants checked, and the golden inputs.
- `REPORT.md`: the tracer overhead table, the events-against-n table with the complexity it supports, and one bug your tests caught that a hand-drawn animation would have hidden.
- A 3-minute recorded or written walkthrough of one algorithm, using your player to explain it as you would in an interview.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Frames from real execution | 20% | One function per algorithm with an optional tracer; no hand-written frames; frames are pure data built from events | Mostly traced; one or two algorithms use a separate display copy | Frames scripted by hand or by a second copy of the algorithm |
| Frame correctness tests | 25% | All five kinds of test for every algorithm; replay matches every frame; counts match independent counters; golden traces committed | Reference and replay tests for most algorithms | Output tests only |
| Algorithm correctness against references | 15% | 500+ random inputs per algorithm, with edge cases; failing seeds printed and replayable | Random tests for most algorithms | Hand-picked examples only |
| Complexity evidence | 15% | Event counts against n match the stated complexity for each sort and for Dijkstra; tracer overhead measured with tracing on and off | Counts for one or two algorithms | No measurements |
| Code quality and design | 15% | Clear separation of algorithm, tracer, renderer and player; typed event schema; small functions; documented | Works, but layers leak into each other | UI code inside algorithms |
| Explanation | 10% | Captions teach the step; walkthrough explains the invariant and the cost | Captions describe actions but not reasons | Missing or unclear |

## Stretch goals

- **Export to the course `anim` format.** Write `export_anim(trace)` that emits a JSON object in this course's `anim` format, defined in [the animations standard](../../../../shared/standards/animations.md): `array` for sorts and searches, `graph` for BFS and Dijkstra, and `table` for DP. The format has limits: 2 to 12 steps, at most 16 array values, at most 4 pointers, at most 8 table columns and rows, and captions of 20 words or fewer. So the exporter must choose key frames (for example one per outer-loop iteration, then the final state) and keep the first and last states. Add a test that validates every export against those limits and that each exported frame equals one of your real frames. Paste one export into a fenced `anim` block and check it with the course validator.
- **Code highlighting.** Show the source line that produced each event, using a line number recorded by the tracer.
- **Side-by-side races.** Play two sorts on the same input with shared counters, and show where one does more comparisons.
- **Property-based testing.** Use a library such as Hypothesis to generate inputs and shrink failing cases to the smallest example.

## Hints

- Start with the smallest working loop: one algorithm, events, `replay()` and the tests. A UI built before the tests tends to hide bugs.
- Keep events small and factual: what happened, to which index or node, with which values. Put explanation text in the renderer, not the algorithm.
- `replay()` must not import or call the algorithm. If it does, the replay test proves nothing.
- Here is a minimal version of the pattern for insertion sort, in two files. The same function runs with and without tracing, and the test rebuilds every frame from the events:

```python
# viz.py
from dataclasses import dataclass, field


@dataclass
class Tracer:
    """Records one event per real operation. Disabled means no recording."""
    enabled: bool = True
    events: list = field(default_factory=list)

    def emit(self, kind, **data):
        if self.enabled:
            self.events.append({"kind": kind, **data})


def insertion_sort(a, tracer=None):
    """Sorts a in place. The same function runs with or without tracing."""
    t = tracer or Tracer(enabled=False)
    for i in range(1, len(a)):
        j = i
        while j > 0:
            t.emit("compare", i=j - 1, j=j)
            if a[j - 1] <= a[j]:
                break
            a[j - 1], a[j] = a[j], a[j - 1]
            t.emit("swap", i=j - 1, j=j)
            j -= 1
    return a


def replay(start, events):
    """Rebuild every frame from the start state and the event log."""
    state, frames = list(start), [list(start)]
    for e in events:
        if e["kind"] == "swap":
            state[e["i"]], state[e["j"]] = state[e["j"]], state[e["i"]]
        frames.append(list(state))
    return frames
```

```python
# test_viz.py: run with pytest
import random

from viz import Tracer, insertion_sort, replay


def test_frames_match_real_execution():
    rng = random.Random(7)
    for _ in range(500):
        data = [rng.randint(0, 9) for _ in range(rng.randint(0, 12))]
        t = Tracer()
        result = insertion_sort(list(data), t)
        frames = replay(data, t.events)
        assert result == sorted(data)       # output matches the reference
        assert frames[-1] == result         # the last frame is the real result
        for e, before in zip(t.events, frames):
            if e["kind"] == "swap":         # every swap fixes an inversion
                assert before[e["i"]] > before[e["j"]]
```

- For merge sort, the state is the main array plus the auxiliary buffer. Emit `write` events with the target index and value, and replay them on both.
- For Dijkstra, a `relax` event should carry the old and the new tentative distance. Then the replay test can check that distances only decrease.
- A Python `dict` keeps insertion order, so JSON traces are deterministic if your algorithms are. Seed every random input and include the seed in the trace header.
- Measure the disabled tracer's overhead before you optimise it. If it matters, emit through a local variable bound to a no-op function, so the disabled path does almost nothing.
