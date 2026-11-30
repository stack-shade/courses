---
title: "Queues, deques and monotonic queues"
slug: "13-queues-and-deques"
number: 13
module: "linear-structures"
summary: "FIFO queues, circular buffers, deques and the monotonic deque behind sliding-window maximum."
objectives:
  - "Implement a circular queue"
  - "Use deques for both-end operations"
  - "Solve sliding window maximum"
prerequisites: ["07-sliding-window", "12-stacks-and-monotonic-stacks"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: collections.deque"
    url: "https://docs.python.org/3/library/collections.html#collections.deque"
  - title: "Python tutorial: Using lists as queues"
    url: "https://docs.python.org/3/tutorial/datastructures.html#using-lists-as-queues"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A background worker processes jobs in the order they arrive. A developer stores pending jobs in a Python list, appends new jobs at the end, and takes the next job with `jobs.pop(0)`. It works in testing with 50 jobs.

In production a backlog of 200,000 jobs builds up overnight. `list.pop(0)` removes the first item and then shifts every remaining item one slot left, so draining the backlog moves about 200,000 × 200,000 / 2 = 20 billion references. The worker spends its time shuffling memory instead of doing jobs. Swapping the list for `collections.deque` and calling `popleft()` makes each removal O(1), so draining the same backlog costs 200,000 cheap operations.

That one-line fix is the heart of this lesson. A **queue** hands items out in the order they arrived. You will meet queues in breadth-first search, task schedulers, network buffers, rate limiters and streaming windows. This lesson covers the plain queue, the fixed-size **circular buffer**, the double-ended **deque**, and the **monotonic deque** that finds the maximum of every sliding window in linear time.

## Mental model

A queue is a checkout line. New people join at the back. The cashier serves the person at the front. Nobody cuts in: **first in, first out** (FIFO).

```mermaid
flowchart LR
    IN["enqueue: join at the back"] --> B["back"]
    B --> M["... waiting ..."]
    M --> F["front"]
    F --> OUT["dequeue: leave from the front"]
```

Notice that work happens at *both* ends: one end for arrivals, the other for departures. A stack touches one end; a queue touches two. That is why a Python list, which is only cheap at one end, makes a bad queue.

A **deque** (pronounced "deck", short for double-ended queue) lets you add and remove at either end. It can act as a stack, a queue, or something in between, and that flexibility is what the sliding-window trick needs.

## Queues in Python

`collections.deque` is the standard queue for single-threaded code. The Python documentation states that appends and pops from either end take approximately O(1) time, while indexing near the middle is O(n).

```python
from collections import deque

q = deque()
q.append("job-1")          # enqueue at the back, O(1)
q.append("job-2")
q.append("job-3")
assert q.popleft() == "job-1"   # dequeue from the front, O(1)
assert q[0] == "job-2"          # peek at the front, O(1)
assert len(q) == 2
q.appendleft("urgent")          # a deque can also add at the front
assert list(q) == ["urgent", "job-2", "job-3"]
```

| Structure | Add at back | Remove at front | Add or remove at front and back | Index in the middle |
|---|---|---|---|---|
| `list` | `append`, O(1) amortised | `pop(0)`, **O(n)** | front is O(n) | O(1) |
| `collections.deque` | `append`, O(1) | `popleft()`, O(1) | O(1) at both ends | O(n) |
| `queue.Queue` | `put`, thread-safe | `get`, blocks if empty | not supported | not supported |
| Circular buffer (array) | O(1) until full | O(1) | O(1) at both ends if you add it | O(1) with `(head + i) % cap` |

`queue.Queue` belongs to multi-threaded code: producers `put` and consumers `get`, and the queue handles the locking and waiting. For algorithm problems, use `deque`.

### Breadth-first search is a queue

The best-known queue algorithm is breadth-first search (BFS). It explores a graph in rings of increasing distance from the start, because the queue hands out nodes in the order they were discovered.

```python
from collections import deque


def bfs_distances(graph, start):
    """Time O(V + E): each node is enqueued once, each edge checked once.
    Space O(V) for the queue and the distance map."""
    dist = {start: 0}
    q = deque([start])
    while q:
        node = q.popleft()                 # oldest discovered node first
        for nb in graph[node]:
            if nb not in dist:
                dist[nb] = dist[node] + 1
                q.append(nb)
    return dist


g = {"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": ["e"], "e": []}
assert bfs_distances(g, "a") == {"a": 0, "b": 1, "c": 1, "d": 2, "e": 3}
```

If you replaced `popleft()` with `pop()`, the deque would act as a stack and you would get a depth-first order instead, and the distances would be wrong. Module 5 covers BFS in depth.

## Circular buffers

Sometimes you want a queue with a fixed capacity and no memory allocation after start-up: a keyboard buffer, an audio buffer, the last 1,000 log lines, a network card's receive ring. A **circular buffer** (or ring buffer) stores items in a fixed array and lets the front and back indices wrap around the end.

```mermaid
flowchart LR
    S0["slot 0"] --> S1["slot 1"]
    S1 --> S2["slot 2"]
    S2 --> S3["slot 3"]
    S3 --> S4["slot 4"]
    S4 --> S5["slot 5"]
    S5 -->|"wrap: index mod 6"| S0
```

Notice there is no first or last slot. Moving forward from slot 5 means going to slot 0, which the code expresses as `(index + 1) % capacity`.

You need two numbers. `head` is the index of the oldest item. `size` is how many items are stored. The next free slot, often called `tail`, is `(head + size) % capacity`.

```python
class CircularQueue:
    """Fixed-capacity FIFO queue on a Python list.
    enqueue, dequeue, peek: O(1) time. Space O(capacity), allocated once."""

    def __init__(self, capacity):
        self.buf = [None] * capacity
        self.head = 0
        self.size = 0

    def enqueue(self, x):
        if self.size == len(self.buf):
            raise OverflowError("queue is full")
        tail = (self.head + self.size) % len(self.buf)
        self.buf[tail] = x
        self.size += 1

    def dequeue(self):
        if self.size == 0:
            raise IndexError("queue is empty")
        x = self.buf[self.head]
        self.buf[self.head] = None          # drop the reference so it can be freed
        self.head = (self.head + 1) % len(self.buf)
        self.size -= 1
        return x

    def peek(self):
        if self.size == 0:
            raise IndexError("queue is empty")
        return self.buf[self.head]


q = CircularQueue(3)
for x in (1, 2, 3):
    q.enqueue(x)
try:
    q.enqueue(4)
    raise AssertionError("expected OverflowError")
except OverflowError:
    pass
assert q.dequeue() == 1
q.enqueue(4)                     # wraps into slot 0
assert q.buf == [4, 2, 3] and q.head == 1
assert [q.dequeue() for _ in range(3)] == [2, 3, 4]
```

Here is that class running on a 6-slot buffer. Every frame is the real `buf`, `head` and `tail` after the operation.

```anim
{
  "type": "array",
  "title": "A circular buffer with 6 slots",
  "caption": "Highlighted slots hold live items; tail is where the next item goes.",
  "interval": 2000,
  "frames": [
    {"values": ["-", "-", "-", "-", "-", "-"], "pointers": {"head": 0, "tail": 0}, "highlight": [], "caption": "Empty buffer of 6 slots. head = tail = 0."},
    {"values": ["A", "B", "C", "D", "-", "-"], "pointers": {"head": 0, "tail": 4}, "highlight": [0, 1, 2, 3], "caption": "Enqueue A, B, C, D. tail moves to slot 4."},
    {"values": ["-", "-", "-", "D", "-", "-"], "pointers": {"head": 3, "tail": 4}, "highlight": [3], "caption": "Dequeue three times: A, B, C leave. head moves to slot 3."},
    {"values": ["-", "-", "-", "D", "E", "-"], "pointers": {"head": 3, "tail": 5}, "highlight": [3, 4], "caption": "Enqueue E into slot 4. tail moves to slot 5."},
    {"values": ["-", "-", "-", "D", "E", "F"], "pointers": {"head": 3, "tail": 0}, "highlight": [3, 4, 5], "caption": "Enqueue F into slot 5. tail wraps to slot 0."},
    {"values": ["G", "-", "-", "D", "E", "F"], "pointers": {"head": 3, "tail": 1}, "highlight": [3, 4, 5, 0], "caption": "Enqueue G into slot 0. The data wraps past the end."},
    {"values": ["G", "H", "I", "D", "E", "F"], "pointers": {"head": 3, "tail": 3}, "highlight": [3, 4, 5, 0, 1, 2], "caption": "Enqueue H and I. size is 6, so the buffer is full."},
    {"values": ["G", "H", "I", "-", "E", "F"], "pointers": {"head": 4, "tail": 3}, "highlight": [4, 5, 0, 1, 2], "caption": "Dequeue returns D, the oldest item. head moves to slot 4."}
  ]
}
```

Notice the frame where the buffer is full: `head` and `tail` both point at slot 3. They are also equal when the buffer is empty. That is why the class keeps `size`. Without a separate count, you cannot tell full from empty by looking at the two indices alone. The other common fix is to never fill the last slot, so full means `tail + 1 == head` modulo capacity, at the cost of one wasted slot.

### What to do when the buffer is full

There are three policies, and picking one is a design decision:

- **Reject** the new item, as the class above does. Good when losing new data is acceptable, or when the caller can retry.
- **Overwrite** the oldest item. Good for "keep the last N" logs and metrics. In Python, `deque(maxlen=N)` does this: once full, each append discards an item from the opposite end.
- **Block** the producer until a consumer makes room. This is what `queue.Queue(maxsize=N)` does for threads, and it pushes back pressure onto whoever is producing too fast.

```python
from collections import deque

last_three = deque(maxlen=3)
for line in ["boot", "connect", "auth", "query", "close"]:
    last_three.append(line)
assert list(last_three) == ["auth", "query", "close"]   # the oldest lines were discarded
```

### A queue from two stacks

A classic interview question asks you to build a queue using only stack operations. Push new items onto an "in" stack. To dequeue, pop from an "out" stack; if it is empty, first move every item from "in" to "out", which reverses them so the oldest is on top.

```python
class TwoStackQueue:
    """push O(1); pop O(1) amortised: each item moves from inbox to outbox once.
    Space O(n)."""

    def __init__(self):
        self.inbox, self.outbox = [], []

    def push(self, x):
        self.inbox.append(x)

    def pop(self):
        if not self.outbox:
            while self.inbox:
                self.outbox.append(self.inbox.pop())
        return self.outbox.pop()


tq = TwoStackQueue()
for x in (1, 2, 3):
    tq.push(x)
assert tq.pop() == 1
tq.push(4)
assert [tq.pop(), tq.pop(), tq.pop()] == [2, 3, 4]
```

```anim
{
  "type": "table",
  "title": "A queue built from two stacks",
  "columns": ["operation", "in-stack", "out-stack", "returns"],
  "interval": 1900,
  "frames": [
    {"rows": [["push 1", "1", "empty", "-"]], "highlightRows": [0], "caption": "Push 1 onto the in-stack."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"]], "highlightRows": [1], "caption": "Push 2 onto the in-stack."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"]], "highlightRows": [2], "caption": "Push 3. The oldest item, 1, is at the bottom of the in-stack."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"], ["pop", "empty", "3 2", "1"]], "highlightRows": [3], "caption": "The out-stack is empty: move all 3 items over, reversing them, then pop 1."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"], ["pop", "empty", "3 2", "1"], ["push 4", "4", "3 2", "-"]], "highlightRows": [4], "caption": "New items still go to the in-stack."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"], ["pop", "empty", "3 2", "1"], ["push 4", "4", "3 2", "-"], ["pop", "4", "3", "2"]], "highlightRows": [5], "caption": "The out-stack is not empty, so pop 2 directly in O(1)."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"], ["pop", "empty", "3 2", "1"], ["push 4", "4", "3 2", "-"], ["pop", "4", "3", "2"], ["pop", "4", "empty", "3"]], "highlightRows": [6], "caption": "Pop 3 directly from the out-stack."},
    {"rows": [["push 1", "1", "empty", "-"], ["push 2", "1 2", "empty", "-"], ["push 3", "1 2 3", "empty", "-"], ["pop", "empty", "3 2", "1"], ["push 4", "4", "3 2", "-"], ["pop", "4", "3", "2"], ["pop", "4", "empty", "3"], ["pop", "empty", "empty", "4"]], "highlightRows": [7], "caption": "The out-stack is empty again: move 4 over, then pop it."}
  ]
}
```

Notice that the expensive transfer happens only when the out-stack is empty, and each item is moved exactly once. Over n operations there are at most n moves, so the cost per operation is O(1) amortised, the same argument as the monotonic stack in lesson 12. A single pop can still take O(n), which matters if you need a hard per-operation latency bound.

## Sliding window maximum with a monotonic deque

**Problem.** Given an array and a window size k, return the maximum of each window of k consecutive values. For `[1, 3, -1, -3, 5, 3, 6, 7]` and k = 3, the windows are `[1, 3, -1]`, `[3, -1, -3]` and so on, and the answer is `[3, 3, 5, 5, 6, 7]`.

Recomputing `max` for every window costs O(k) per window, O(nk) in total. For a million samples and a window of 10,000, that is about 10 billion comparisons. A heap brings it to O(n log n). A **monotonic deque** brings it to O(n).

### The idea

Keep a deque of indices whose values are **decreasing** from front to back. Two rules keep it small and correct:

1. **Back rule.** Before adding index i, pop from the back every index whose value is less than or equal to `nums[i]`. Those values can never be a window maximum again, because `nums[i]` is at least as large and stays in the window longer.
2. **Front rule.** If the front index has slid out of the window (index ≤ i − k), pop it from the front.

After both rules, the front of the deque is the maximum of the current window.

```mermaid
flowchart TD
    N["new index i"] --> BK{"back value <= nums[i]?"}
    BK -->|"yes"| PB["pop back"]
    PB --> BK
    BK -->|"no or empty"| AP["append i"]
    AP --> FR{"front index <= i - k?"}
    FR -->|"yes"| PF["pop front"]
    FR -->|"no"| OUT["front is the window max"]
    PF --> OUT
```

Notice that both ends are used: the back to discard useless candidates, and the front to expire old ones. A stack cannot expire old items from the bottom, and a queue cannot discard from the back. That is exactly why a deque is needed.

```python
from collections import deque


def window_max(nums, k):
    """Time O(n): each index enters and leaves the deque at most once.
    Space O(k): the deque never holds more than k indices."""
    dq = deque()                              # indices, values decreasing front to back
    out = []
    for i, x in enumerate(nums):
        while dq and nums[dq[-1]] <= x:       # back rule
            dq.pop()
        dq.append(i)
        if dq[0] <= i - k:                    # front rule
            dq.popleft()
        if i >= k - 1:
            out.append(nums[dq[0]])
    return out


assert window_max([1, 3, -1, -3, 5, 3, 6, 7], 3) == [3, 3, 5, 5, 6, 7]
assert window_max([4, 2], 1) == [4, 2]
assert window_max([9, 8, 7, 6], 4) == [9]
import random
rng = random.Random(1)
for _ in range(300):
    a = [rng.randint(-5, 5) for _ in range(rng.randint(1, 30))]
    k = rng.randint(1, len(a))
    assert window_max(a, k) == [max(a[j:j + k]) for j in range(len(a) - k + 1)]
```

Here is the run on the example. Highlighted cells are the indices in the deque after each step, front first; muted cells are outside the window.

```anim
{
  "type": "array",
  "title": "Sliding window maximum with a monotonic deque",
  "caption": "Highlighted cells are the indices in the deque, front first.",
  "interval": 2000,
  "frames": [
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {}, "caption": "Window size 3. The deque will hold indices with decreasing values."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 0}, "highlight": [0], "muted": [1, 2, 3, 4, 5, 6, 7], "caption": "Push 1."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 1}, "highlight": [1], "muted": [2, 3, 4, 5, 6, 7], "caption": "3 evicts 1 from the back."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 2, "max": 1}, "highlight": [1, 2], "muted": [3, 4, 5, 6, 7], "caption": "Push -1; max 3."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 3, "max": 1}, "highlight": [1, 2, 3], "muted": [0, 4, 5, 6, 7], "caption": "Push -3; max 3."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 4, "max": 4}, "highlight": [4], "muted": [0, 1, 5, 6, 7], "caption": "5 evicts -3, -1, 3 from the back; max 5."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 5, "max": 4}, "highlight": [4, 5], "muted": [0, 1, 2, 6, 7], "caption": "Push 3; max 5."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 6, "max": 6}, "highlight": [6], "muted": [0, 1, 2, 3, 7], "caption": "6 evicts 3, 5 from the back; max 6."},
    {"values": [1, 3, -1, -3, 5, 3, 6, 7], "pointers": {"i": 7, "max": 7}, "highlight": [7], "muted": [0, 1, 2, 3, 4], "caption": "Push 7 after evicting 6. Maxima: 3, 3, 5, 5, 6, 7.", "done": [7]}
  ]
}
```

Notice frame 6: when 5 arrives it evicts three candidates at once, -3, -1 and 3, because none of them can ever beat 5 in a later window. Also notice the deque never holds more than k = 3 indices.

The cost argument is the same amortised count as before: each index is appended once and removed at most once, from either end, so there are at most 2n deque operations in total. Why only one front check per step instead of a loop? The window moves one index at a time, so at most one index can expire per step.

### Variations

- **Sliding window minimum:** flip the comparison so values increase from front to back.
- **Both at once:** keep two deques, one for the max and one for the min. This solves "longest subarray where max − min ≤ limit" with two pointers in O(n).
- **Monotonic deque for dynamic programming:** when a recurrence takes the best value over the last k states, the same deque turns an O(nk) loop into O(n).

## Worked example

**Problem.** An API allows each client at most 3 requests in any 10-second window. Requests arrive at times (in seconds) 1, 2, 4, 9, 11, 12, 13, 21. Decide which are allowed.

**Step 1: choose the structure.** Keep a queue of the timestamps of this client's allowed requests. Old timestamps leave from the front when they fall out of the window; new ones join at the back. That is FIFO with removals at the front, so use a deque.

**Step 2: define "in the window".** A previous request at time p still counts against a new request at time t if t − p < 10.

**Step 3: run it.**

- t = 1: queue empty, allow. Queue: [1].
- t = 2: nothing expires, 1 item < 3, allow. Queue: [1, 2].
- t = 4: allow. Queue: [1, 2, 4].
- t = 9: 9 − 1 = 8 < 10, nothing expires. 3 items already, **reject**.
- t = 11: 11 − 1 = 10, so 1 expires; 11 − 2 = 9, so 2 stays. Queue [2, 4] has 2 items, allow. Queue: [2, 4, 11].
- t = 12: 12 − 2 = 10, so 2 expires. Queue [4, 11], allow. Queue: [4, 11, 12].
- t = 13: 13 − 4 = 9, nothing expires. 3 items, **reject**.
- t = 21: 4, 11 expire (21 − 11 = 10); 21 − 12 = 9 keeps 12. Queue [12], allow. Queue: [12, 21].

**Step 4: cost.** Each allowed timestamp is appended once and popped at most once, so the total work is O(n) for n requests, and memory per client is at most 3 timestamps, the limit.

```python
from collections import deque


class SlidingLogLimiter:
    """Allow at most `limit` requests in any `window` seconds.
    allow(): O(1) amortised time. Space O(limit) per client."""

    def __init__(self, limit, window):
        self.limit, self.window = limit, window
        self.log = deque()

    def allow(self, t):
        while self.log and t - self.log[0] >= self.window:
            self.log.popleft()                 # expired: no longer counts
        if len(self.log) < self.limit:
            self.log.append(t)
            return True
        return False


lim = SlidingLogLimiter(limit=3, window=10)
times = [1, 2, 4, 9, 11, 12, 13, 21]
assert [lim.allow(t) for t in times] == [True, True, True, False, True, True, False, True]
assert list(lim.log) == [12, 21]
```

The test checks every decision from the walkthrough plus the final contents of the log. Rejected requests are not stored, so a client hammering the API cannot grow the log beyond the limit. A production limiter keeps one deque per client in a dictionary, which is O(clients × limit) memory.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `list` as a queue | Familiar | `pop(0)` is O(n): quadratic draining | Never for a real queue |
| `collections.deque` | O(1) at both ends, optional `maxlen` | O(n) indexing in the middle | Default queue or deque in single-threaded code |
| `queue.Queue` | Thread-safe, blocking `get` and `put` | Locking overhead; no peeking at both ends | Producers and consumers on different threads |
| Circular buffer | Fixed memory, no allocation, O(1) indexing | Fixed capacity; needs a full policy | Embedded, audio, I/O rings, bounded logs |
| Two-stack queue | Only needs stacks; easy to make persistent | O(n) worst-case single pop | Interview puzzle; functional languages |
| Monotonic deque | O(n) sliding max or min | Subtle rules; only for windows that slide forward | Window extremes, bounded-range DP |

Failure modes:

- **Unbounded growth.** A queue between a fast producer and a slow consumer grows until memory runs out. Bound it, then decide whether to reject, overwrite or block.
- **Full versus empty confusion.** In a ring buffer with only `head` and `tail`, the two states look identical. Keep a `size` or waste one slot.
- **Silent overwrite.** `deque(maxlen=N)` discards old items without telling you. Fine for logs, wrong for a work queue where every job must run.
- **Stale front in a monotonic deque.** Forgetting the front rule returns a maximum from outside the window. Test windows where the maximum is the first element.

## Common mistakes

- Using `list.pop(0)` as a dequeue: each call shifts every remaining item, so draining n items is O(n²). Use `deque.popleft()`.
- Storing values instead of indices in the monotonic deque: you cannot tell when a value has left the window. Store indices.
- Using `<` instead of `<=` in the back rule: it is still correct, but equal values pile up and the deque can hold redundant entries. Using `<=` keeps only the newest of equal values, which lives longest.
- Comparing `head == tail` to test emptiness in a ring buffer: that is also true when it is full. Track the size.
- Reaching for a heap for sliding-window maximum: it works but costs O(n log n) and needs lazy deletion of expired items. The deque is O(n) and simpler once you know it.
- Indexing `dq[i]` in a loop over a large deque: middle access is O(n). Iterate the deque or use a list if you need random access.

## In an interview

Queues come up in BFS problems (shortest path in a grid, rotting oranges, word ladder), in design questions (rate limiter, task scheduler, hit counter, "design a circular queue") and in window problems (sliding window maximum, longest subarray with bounded difference, shortest subarray with sum at least k).

A strong answer says why the order of service matters (FIFO for BFS layers), picks `collections.deque` and says why `list.pop(0)` is wrong, states the invariant for a monotonic deque (indices in the window, values decreasing), and gives the amortised O(n) argument. For a ring buffer it explains how to tell full from empty and what happens when it is full.

Likely follow-ups:

- **"Why a deque and not a heap for window maximum?"** Expired items can be removed from the front of a deque in O(1), and dominated items never need to be stored. A heap needs O(log n) per operation and lazy deletion of stale entries.
- **"How do you make the circular queue thread-safe?"** Guard `enqueue` and `dequeue` with a lock, or use `queue.Queue`, which also lets consumers block until an item arrives.
- **"Your rate limiter stores a timestamp per request. Can you use less memory?"** A fixed-window counter or a token bucket stores O(1) per client, trading some precision at window edges for memory.

## Practice

1. Design a "hit counter" that records hits at integer seconds and returns the number of hits in the last 300 seconds. Hits arrive in non-decreasing time order. What is the cost of `hit` and `count`?

> [!TIP]
> **Answer:** Keep a deque of timestamps. `hit(t)` appends t. `count(t)` pops from the front while `t - front >= 300`, then returns `len(dq)`. Each timestamp is appended once and popped once, so both are O(1) amortised. If many hits share a second, store `[t, count]` pairs to bound memory at 300 entries.

2. Given `[8, 2, 4, 7]` and a limit of 4, find the length of the longest contiguous subarray whose max minus min is at most the limit.

> [!TIP]
> **Answer:** Use two monotonic deques (one for the max, one for the min) and a left pointer. Expand right; while max − min > 4, move left forward and drop expired fronts. Windows `[2, 4]` (difference 2) and `[4, 7]` (difference 3) fit, but `[2, 4, 7]` has difference 5. The answer is 2. O(n) time, O(n) space.

3. A ring buffer has capacity 5, `head = 3` and `size = 4`. Which slots hold items, where does the next enqueue go, and where is `head` after two dequeues?

> [!TIP]
> **Answer:** Items are in slots 3, 4, 0 and 1. The next enqueue goes to (3 + 4) % 5 = 2, which fills the buffer. After two dequeues, `head = (3 + 2) % 5 = 0` and `size = 2` (or 3 if the enqueue happened first).

## Recap

- A queue is first in, first out; in Python use `collections.deque` with `append` and `popleft`, both O(1).
- `list.pop(0)` is O(n) and turns queue draining into O(n²).
- A circular buffer stores a bounded queue in a fixed array with `head`, `size` and modulo arithmetic; track `size` to tell full from empty.
- When a bounded queue is full, choose deliberately: reject, overwrite (`deque(maxlen=N)`) or block (`queue.Queue(maxsize=N)`).
- A queue from two stacks has O(1) amortised operations because each item moves once.
- A monotonic deque keeps window candidates in decreasing order and solves sliding-window maximum in O(n).

## Further reading

- [Python docs: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque): O(1) appends and pops at both ends, `maxlen` behaviour, and the note that middle indexing is O(n).
- [Python tutorial: Using lists as queues](https://docs.python.org/3/tutorial/datastructures.html#using-lists-as-queues): the official explanation of why lists are slow at the front.
- [Python docs: queue module](https://docs.python.org/3/library/queue.html): thread-safe FIFO, LIFO and priority queues with blocking `put` and `get`.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 10 implements a queue in an array with wrap-around, and the amortised analysis chapter covers the counting argument.
- [MIT OCW 6.006 Introduction to Algorithms, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): sequence and dynamic array lectures, and breadth-first search.
