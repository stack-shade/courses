---
title: "Build a collections library"
slug: "collections-library"
level: "foundation"
afterLesson: "14-heaps-and-priority-queues"
summary: "Implement a dynamic array, hash map, linked list, stack, queue and heap from scratch, prove each one matches a reference implementation with randomised tests, and check every complexity claim with measurements."
estimatedHours: 12
status: "review"
---

## Brief

Every language ships a list, a dictionary, a queue and a priority queue. You use them every day, and in interviews you are expected to know what each operation costs and why. The fastest way to really know is to build them yourself and then check your claims.

In this project you write a small collections library: six structures, each with a clear interface, tests that compare it against a trusted reference, and benchmarks that check the cost of each operation. You are not trying to beat the built-ins. CPython's `list` and `dict` are written in C and will be faster. You are trying to show that your versions are correct and that they grow the way you say they do.

Python 3.10 or newer is the reference language, and the tests below assume it. You may use another language if you swap in that language's standard containers as the reference. Use only the standard library for the structures themselves. A test runner such as pytest is fine.

Read first: [Big-O and complexity](../../lessons/02-big-o-and-complexity/index.md), [Arrays and strings](../../lessons/03-arrays-and-strings/index.md), [Hash maps and sets](../../lessons/04-hash-maps-and-sets/index.md), [Linked lists](../../lessons/11-linked-lists/index.md), [Queues, deques and monotonic queues](../../lessons/13-queues-and-deques/index.md) and [Heaps and priority queues](../../lessons/14-heaps-and-priority-queues/index.md). [Lab 01: Measuring complexity](../../labs/01-measuring-complexity/README.md) and [Lab 05: A heap from scratch](../../labs/05-heap-from-scratch/README.md) are good warm-ups.

## Requirements

Functional. Build these six structures. Do not wrap the matching built-in: a `DynamicArray` that stores items in a Python `list` and calls `append` defeats the point. You may use a fixed-size Python list as raw storage (allocate it once as `[None] * capacity` and never call `append` or `insert` on it).

| Structure | Required operations | Target cost |
|---|---|---|
| `DynamicArray` | `append`, `pop`, `__getitem__`, `__setitem__`, `insert(i, x)`, `__len__`, `__iter__` | `append` and `pop` amortised O(1); index O(1); `insert` O(n) |
| `HashMap` | `__setitem__`, `__getitem__`, `__delitem__`, `__contains__`, `get`, `__len__`, `keys` | expected O(1) per operation; resize keeps load factor under a stated bound |
| `LinkedList` (doubly linked) | `push_front`, `push_back`, `pop_front`, `pop_back`, `remove(node)`, `__iter__`, `__len__` | O(1) for all except iteration |
| `Stack` | `push`, `pop`, `peek`, `__len__` | O(1), amortised where it rests on the array |
| `Queue` (circular buffer) | `enqueue`, `dequeue`, `peek`, `__len__` | amortised O(1); no O(n) shift on dequeue |
| `MinHeap` | `push`, `pop`, `peek`, `heapify(iterable)`, `__len__`, optional `key` function | `push` and `pop` O(log n); `heapify` O(n) |

- Errors match the built-in behaviour: `IndexError` on popping an empty structure or indexing out of range, `KeyError` on a missing key.
- The hash map handles collisions (separate chaining or open addressing; you choose and justify it) and deletes correctly. With open addressing, deletion needs tombstones or backward-shift deletion. Explain which one you used.
- The heap is stable for equal priorities if you claim it is. If you do not claim stability, say so in the docs.

Non-functional:

- Every structure has a differential test against a reference: `list` for `DynamicArray` and `Stack`, `dict` for `HashMap`, `collections.deque` for `LinkedList` and `Queue`, and `heapq` for `MinHeap`.
- Every cost in the table above has evidence: an operation count, a timing curve, or both.
- The whole test suite runs in under 60 seconds on a laptop, and benchmarks run with one command.

## Milestones

1. **Harness first (1.5 h).** Set up the repository, a test runner and a `bench.py` entry point. Write a generic differential tester: it takes a factory for your structure, a factory for the reference, and a list of operations with argument generators. It applies the same random sequence of 1,000 operations to both and compares every return value, every raised exception type and the final contents. Seed the random generator and print the seed on failure, so a failing case can be replayed.
2. **Dynamic array and stack (2 h).** Implement `DynamicArray` with geometric growth (pick a factor, such as 2 or 1.5) and optional shrinking when it is a quarter full. Add a counter for element copies during resizes. Test: 10,000 random operations against `list`, including `insert` at index 0, at the end and in the middle. Then build `Stack` on top of it.
3. **Linked list and queue (2 h).** Implement a doubly linked list with a sentinel node, so there are no special cases for empty lists. Implement `Queue` as a circular buffer with `head` and `size` that grows when full. Test both against `collections.deque`, and add a test that 100,000 alternating enqueues and dequeues never grow the buffer past twice the peak size.
4. **Hash map (3 h).** Implement the map with your own probing or chaining over a fixed-size table. Resize when the load factor passes your bound (for example 0.75 for chaining or 0.5 to 0.7 for linear probing). Test against `dict` with a small key space (keys 0 to 50) so collisions, overwrites and deletes happen often. Add one adversarial test: a key class whose `__hash__` always returns the same value. The map must stay correct, even though it becomes slow.
5. **Heap (2 h).** Implement `push` with sift-up, `pop` with sift-down and bottom-up `heapify`. After every operation in the test, assert the heap property for every parent and child pair. Compare the sequence of popped values with `heapq` on 10,000 random operations, including duplicates.
6. **Benchmarks and report (1.5 h).** For each claim in the table, produce evidence (see Hints for the method). Write `REPORT.md` with one table per structure: operation, claimed cost, measured slope or operation count, and a verdict.

## Deliverables

- A repository with the six structures in a package, the tests, and `bench.py`.
- `README.md`: how to run the tests and benchmarks, and the interface of each structure.
- `REPORT.md`: the evidence table for each structure, two or three plots or text tables of operation counts against n, and one paragraph on a claim the numbers did not support at first and why.
- `DECISIONS.md`: one short entry per design choice (growth factor, collision strategy, deletion strategy, heap stability), each with the alternative you rejected.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Correctness against references | 30% | Seeded differential tests for all six structures cover errors, duplicates, deletes and resizes; failing seeds replay | Differential tests for most structures; some edge cases missing | Hand-picked examples only, or a structure wraps the built-in |
| Invariants and edge cases | 10% | Heap property, size counters and sentinel links asserted after every operation; adversarial hash test passes | Some invariant checks | No invariant checks; empty-structure errors untested |
| Complexity evidence | 25% | Every claim backed by an operation count and a timing curve; amortised resize cost shown as total copies divided by n; anomalies explained | Timing curves for main operations only | Claims stated without evidence |
| Code quality | 20% | Small, typed, documented classes; no duplicated logic; consistent errors; type hints pass a checker such as mypy | Readable but uneven; some duplication | Hard to follow; inconsistent interfaces |
| Report and decisions | 15% | Clear tables; each decision names the rejected alternative and a measured consequence | Report present but thin | No report or decisions |

## Stretch goals

- Add an ordered map (a skip list or a balanced tree such as a treap) with `floor`, `ceiling` and range iteration. Test it against a `dict` plus `sorted()` reference.
- Add an indexed priority queue with `decrease_key`. You will need it in the [route planning project](../route-planning-service/README.md).
- Make the hash map resist hash flooding by mixing a random per-instance seed into the hash, and show the adversarial test no longer degrades as badly for integer keys.
- Compare growth factors 1.5 and 2 for the dynamic array: total copies, peak memory measured with `tracemalloc`, and append time.

## Hints

- **Count operations, then time.** Timings are noisy; counts are exact. Add counters (element copies, probes, comparisons, sift steps) that are enabled only in benchmark mode. For amortised O(1) append, total copies divided by n should stay below a constant as n grows: with doubling, it stays below 2. For `pop` on the heap, comparisons per pop should stay below a constant times log2(n).
- **Check growth with a slope.** Time each operation at sizes that double, take the best of several runs, and fit a line to log(time) against log(n). A slope near 1 suggests linear growth, near 2 suggests quadratic, and O(n log n) usually lands a little above 1. Use the counts to settle borderline cases. This helper uses only the standard library:

```python
import math
import random
import time


def measure(fn, make_input, sizes, repeats=5):
    """Return (n, best seconds) for each size. Best-of-k cuts noise."""
    rows = []
    for n in sizes:
        best = float("inf")
        for _ in range(repeats):
            data = make_input(n)
            t0 = time.perf_counter()
            fn(data)
            best = min(best, time.perf_counter() - t0)
        rows.append((n, best))
    return rows


def loglog_slope(rows):
    """Least-squares slope of log(time) against log(n)."""
    xs = [math.log(n) for n, _ in rows]
    ys = [math.log(t) for _, t in rows]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den


if __name__ == "__main__":
    sizes = [2_000, 4_000, 8_000, 16_000, 32_000]
    rows = measure(sorted, lambda n: [random.random() for _ in range(n)], sizes)
    print(f"slope for sorted(): {loglog_slope(rows):.2f}")
```

- To time a single O(1) operation, time a batch of many calls and divide. One call is too short for the clock.
- **Measure amortised cost honestly.** Time n appends starting from an empty array, not one append on a large array, or you will miss the resizes.
- The hash map's `__eq__` check matters: two different keys can share a hash. Always compare the key itself after the hash matches.
- Write the heap index arithmetic once: children of `i` are `2*i + 1` and `2*i + 2`, and the parent is `(i - 1) // 2`.
- For a circular buffer, keep `head` and `size`, not `head` and `tail`. Then "full" and "empty" are never confused.
