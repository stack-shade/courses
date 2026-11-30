---
title: "Queues, deques and monotonic queues"
subtitle: "Module 3: Linear structures"
---

<!-- layout: title -->
# Queues, deques and monotonic queues
First in, first out, and a deque that knows every window's maximum.

???
This lesson is about queues: structures that hand items out in arrival order. We will build a circular buffer, use Python's deque, and then use a deque to find the maximum of every sliding window in linear time.

---

<!-- layout: numbers -->
# One line of code, a quadratic bug
- **200,000** jobs waiting in a list
- **20 billion** reference moves with `list.pop(0)`
- **200,000** O(1) operations with `deque.popleft()`

???
A list is cheap at the end and expensive at the front. Popping from the front shifts every remaining item, so draining a big backlog is quadratic. A deque removes from the front in constant time.

---

<!-- layout: diagram -->
# A queue works at both ends
```mermaid
flowchart LR
    IN["enqueue"] --> B["back"]
    B --> M["waiting"]
    M --> F["front"]
    F --> OUT["dequeue"]
```
Arrivals at the back, departures at the front.

???
A queue is a checkout line. New items join at the back and the oldest item leaves from the front. Because work happens at both ends, the structure must be cheap at both ends.

---

<!-- layout: compare -->
# list or deque?
## list
- `append` O(1) amortised
- `pop(0)` O(n): shifts everything
- O(1) indexing anywhere
## collections.deque
- `append` and `popleft` O(1)
- `appendleft` and `pop` O(1)
- O(n) indexing in the middle

???
Use a list when you need indexing and only touch the end. Use a deque when you add or remove at the front. For threads, queue dot Queue adds locking and blocking on top.

---

<!-- layout: bullets -->
# BFS runs on a queue
- Start with the source in the queue
- `popleft` the oldest discovered node
- Append undiscovered neighbours with distance plus one
- FIFO order explores rings of equal distance

???
Breadth-first search is the classic queue algorithm. Because the queue hands out nodes in discovery order, every node at distance one is processed before any node at distance two. Swap popleft for pop and you get depth-first order and wrong distances.

---

<!-- layout: section -->
# Circular buffers
A bounded queue in a fixed array.

???
Sometimes memory must stay fixed, for example for audio, network rings or the last thousand log lines. Then we store the queue in an array and let the indices wrap around.

---

<!-- layout: code -->
# Enqueue and dequeue with wrap-around
```python
def enqueue(self, x):
    if self.size == len(self.buf):
        raise OverflowError("queue is full")
    tail = (self.head + self.size) % len(self.buf)
    self.buf[tail] = x
    self.size += 1

def dequeue(self):
    if self.size == 0:
        raise IndexError("queue is empty")
    x, self.buf[self.head] = self.buf[self.head], None
    self.head = (self.head + 1) % len(self.buf)
    self.size -= 1
    return x
```

???
We keep head, the oldest item, and size, the count. The next free slot is head plus size, modulo the capacity. Both operations are constant time and never allocate.

---

<!-- layout: anim -->
# A 6-slot ring buffer in action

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

Head and tail are equal both when empty and when full.

???
We enqueue four items, dequeue three, and keep enqueueing until the tail wraps past slot five back to slot zero. When the buffer is full, head and tail point at the same slot, just as they did when it was empty. That is why the class tracks size.

---

<!-- layout: bullets -->
# When the buffer is full
- **Reject** the new item and let the caller retry
- **Overwrite** the oldest: `deque(maxlen=N)`
- **Block** the producer: `queue.Queue(maxsize=N)`
- Choose on purpose; each loses something different

???
A bounded queue needs a policy for overflow. Rejecting loses new data, overwriting loses old data, and blocking slows the producer down. Logs usually overwrite; work queues usually block or reject.

---

<!-- layout: anim -->
# A queue from two stacks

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

Each item moves from the in-stack to the out-stack once.

???
Pushes go on the in-stack. A pop takes from the out-stack, refilling it from the in-stack only when it is empty, which reverses the order so the oldest item is on top. Each item is moved once, so operations are constant time amortised.

---

<!-- layout: section -->
# Sliding window maximum
A deque that discards from the back and expires from the front.

???
Now the main event. We want the maximum of every window of k values, in linear time. The trick is a deque kept in decreasing order.

---

<!-- layout: bullets -->
# Two rules keep the deque correct
- Deque holds **indices**, values decreasing front to back
- **Back rule:** pop while back value is less than or equal to new
- **Front rule:** pop the front if it left the window
- The front is the current window's maximum

???
A smaller value that arrived earlier can never be a window maximum once a bigger value arrives, so the back rule throws it away. The front rule expires the oldest index when the window slides past it. What remains is a short, decreasing list of candidates.

---

<!-- layout: code -->
# window_max in O(n)
```python
def window_max(nums, k):
    dq, out = deque(), []
    for i, x in enumerate(nums):
        while dq and nums[dq[-1]] <= x:
            dq.pop()                    # back rule
        dq.append(i)
        if dq[0] <= i - k:
            dq.popleft()                # front rule
        if i >= k - 1:
            out.append(nums[dq[0]])
    return out
```

???
Each index is appended once and removed at most once, from one end or the other. That bounds the total work at two n deque operations. The deque never holds more than k indices, so space is O(k).

---

<!-- layout: anim -->
# Window size 3 on 1 3 -1 -3 5 3 6 7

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

Highlighted cells are the deque, front first.

???
Watch the highlighted cells. When five arrives it evicts three smaller candidates at once, because none of them can beat five in a later window. The front of the deque is always the answer, and the maxima come out as three, three, five, five, six, seven.

---

<!-- layout: bullets -->
# Worked example: a sliding-log rate limiter
- Limit: **3 requests per 10 seconds** per client
- Deque of allowed timestamps
- Expire from the front while `t - front >= 10`
- Allow if fewer than 3 remain, then append

???
Requests at one, two and four are allowed, and the one at nine is rejected because all three still count. At eleven the request from second one expires, so it is allowed. Each timestamp is added and removed once, and memory per client never exceeds the limit.

---

<!-- layout: quiz -->
# A ring buffer has head equal to tail. What do you know?
- It is empty
- It is full
- It is either empty or full; check the size (correct)
- The buffer has overflowed

???
With only head and tail, an empty buffer and a full buffer look the same. You need a size counter, or you must leave one slot unused so that full is tail plus one equals head.

---

<!-- layout: recap -->
# Recap
- Queue: FIFO; use `deque` with `append` and `popleft`
- `list.pop(0)` is O(n): never use it as a dequeue
- Ring buffer: fixed array, `head`, `size`, modulo
- Bounded queues need a full policy
- Monotonic deque: sliding window max in O(n)

???
Use deque for queues in Python. Bound your queues and choose what happens when they fill. And when you need the extreme of every sliding window, keep a decreasing deque of indices.
