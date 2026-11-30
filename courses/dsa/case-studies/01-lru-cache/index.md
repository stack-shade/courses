---
title: "Design an LRU cache"
slug: "01-lru-cache"
number: 1
level: "beginner"
summary: "Build a bounded cache with constant-time get and put from a hash map and a doubly linked list with sentinels, compare it with OrderedDict, then make it safe for many threads."
afterLesson: "11-linked-lists"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Python docs: collections.OrderedDict"
    url: "https://docs.python.org/3/library/collections.html#collections.OrderedDict"
  - title: "Python docs: functools.lru_cache"
    url: "https://docs.python.org/3/library/functools.html#functools.lru_cache"
  - title: "Python docs: threading.Lock"
    url: "https://docs.python.org/3/library/threading.html#lock-objects"
  - title: "PEP 703: Making the Global Interpreter Lock Optional in CPython"
    url: "https://peps.python.org/pep-0703/"
  - title: "Redis documentation: Key eviction"
    url: "https://redis.io/docs/latest/develop/reference/eviction/"
  - title: "Megiddo and Modha, ARC: A Self-Tuning, Low Overhead Replacement Cache (USENIX FAST 2003)"
    url: "https://www.usenix.org/conference/fast-03/arc-self-tuning-low-overhead-replacement-cache"
---

## The problem

A profile service answers "who is user 81723?" thousands of times a second. Each answer comes from a database query that takes about 5 ms. Most of the traffic is for a small group of active users: the same people open the app again and again within minutes. If the service kept recent answers in memory, it could reply in microseconds instead of milliseconds and send far fewer queries to the database.

Memory is not free, though. The service has 10 million users and each profile is about 1 KB once loaded, so caching everyone would need about 10 GB per process. The process has a budget of about 1.2 GB for the cache. So the cache must be **bounded**: when it is full and a new profile arrives, something has to go.

Which entry should go? A good guess is the one nobody has asked for in the longest time. That policy is called **least recently used**, or **LRU**. It bets that the recent past predicts the near future. For user sessions, product pages and DNS answers, that bet is usually good.

The data-structure problem is this: every `get` changes what "least recently used" means, and every `put` on a full cache must find the oldest entry. Both must be fast at tens of thousands of operations per second. This case study builds the classic answer, a hash map plus a doubly linked list, after [Linked lists](../../lessons/11-linked-lists/index.md). It then compares it with Python's `OrderedDict` and makes it safe when many threads share one cache.

## Requirements

### Functional requirements

- `get(key)` returns the cached value, or a default when the key is absent. A hit marks the key as most recently used.
- `put(key, value)` inserts or updates. An update also marks the key as most recently used.
- When the cache holds `capacity` entries and a new key arrives, evict the least recently used entry first.
- `delete(key)` removes an entry, for example when the profile changes in the database.
- Report hits and misses, so operators can see whether the cache is earning its memory.

### Non-functional requirements

- `get`, `put` and `delete` each run in **O(1)** time, independent of how many entries are cached.
- Memory is bounded by `capacity` entries plus a small, fixed overhead per entry.
- Many threads can share one cache without corrupting it.
- A slow database load for one key must not block lookups for other keys.

### Clarifying questions worth asking

- Is capacity counted in entries or in bytes? Profiles vary in size, so bytes may matter (covered under Evolution).
- Do entries expire after a time, even when they are popular? That is a TTL, a separate rule from LRU.
- Is it one process or shared across many machines? This case study is in-process. A shared cache across machines is a different design.
- Must the policy be exactly LRU, or is "close to LRU" fine? The answer changes the concurrency design a lot.

## Estimates

Illustrative assumptions for one service process:

- **20,000 `get` calls per second** at peak.
- Target **hit ratio 90%**, so 2,000 misses per second. Each miss loads from the database and calls `put`, so **2,000 `put` calls per second**, and once the cache is full almost every `put` evicts one entry.
- **Capacity: 1,000,000 entries**, enough for the active users of the day.
- **Value size: about 1 KB** per profile.

**Memory per entry.** The value dominates: 1,000,000 × 1 KB ≈ 1 GB. The bookkeeping is the part this design controls. In CPython 3.11, a list node class with `__slots__` for four fields measures 64 bytes with `sys.getsizeof`. The dictionary slot that maps the key to the node adds roughly 40 more bytes on average. Measured with `tracemalloc` on one machine, a cache of one million small integer keys used about 138 bytes per entry, of which about 32 bytes were the integer objects themselves. So budget roughly **100 bytes of bookkeeping per entry**, or about 100 MB for a million entries. That is about 10% on top of the values, which is acceptable. Your numbers will differ with key types and Python version, so measure.

**Complexity budget per operation.** 22,000 operations per second on one core leaves about 45 µs per operation, and most of that belongs to the request handler, not the cache. Compare the options for finding the eviction victim:

| Approach to find the LRU entry | Cost per eviction | At 1,000,000 entries and 2,000 evictions/s |
|---|---|---|
| Scan every entry's last-used timestamp | O(n) | About 1,000,000 × 50 ns = 50 ms each, so 100 s of CPU per second: impossible |
| Min-heap keyed by last-used time | O(log n), but every `get` must also update the heap | About 20 heap steps per `get` and per `put`; works, but slower and more complex |
| Hash map + doubly linked list | O(1) for everything | A handful of pointer writes per call |

On the machine used to test the code below, one `get` hit took about 2 µs in pure Python. That fits the budget with room to spare. The 50 ns per scanned entry is an illustrative figure for a tight loop; the conclusion does not change if it is ten times smaller.

## API

The interface is a small class. Keys must be hashable; values can be anything.

```python
from typing import Any, Hashable, Protocol


class Cache(Protocol):
    capacity: int

    def get(self, key: Hashable, default: Any = None) -> Any: ...
    def put(self, key: Hashable, value: Any) -> Hashable | None: ...   # returns the evicted key
    def delete(self, key: Hashable) -> bool: ...                       # True if it was present
    def __len__(self) -> int: ...
```

Three choices are worth defending in an interview:

- **`get` takes a default** instead of raising `KeyError`. A miss is normal for a cache, not an error. A sentinel default also lets callers cache `None` as a real value.
- **`put` returns the evicted key.** Callers that keep side data (metrics, a write-back queue) can react to the eviction. Most callers ignore it.
- **Capacity is a constructor argument and must be positive.** A cache of capacity 0 is legal in some libraries, but it makes every `put` both insert and evict, and is usually a configuration mistake. Rejecting it early is clearer.

A read-through helper, `get_or_load(key, loader)`, is added in the thread-safety section. It is the method application code actually calls.

## Data model

Two structures hold the same set of entries, each answering a different question.

- **A hash map from key to node** answers "where is this key?" in O(1) on average.
- **A doubly linked list of nodes in recency order** answers "which key is oldest?" in O(1). The node right after the head is the most recently used. The node right before the tail is the least recently used.

Each node stores `key`, `value`, `prev` and `next`. The node keeps its own key so that, when we evict the last node, we know which map entry to delete.

The list uses two **sentinel** nodes, `head` and `tail`. They hold no data and are never removed. With them, every real node always has a real `prev` and a real `next`, so insert and unlink need no special cases for "first node", "last node" or "empty list". This is the dummy-head idea from the linked list lesson, applied at both ends.

```mermaid
flowchart LR
  M["Hash map: key to node"] --> B
  M --> C
  M --> A
  H["head sentinel"] <--> C["C: most recent"]
  C <--> B["B"]
  B <--> A["A: least recent"]
  A <--> T["tail sentinel"]
```

The map points into the list, so a lookup lands directly on the node. The list order is the eviction order, read from the tail end.

**Invariants.** These must hold after every public call. The tests check them.

1. Every node in the list is in the map, and every map value is a node in the list. So `len(map)` equals the number of real nodes.
2. `len(map) <= capacity`.
3. Links agree in both directions: for every node `n` except the tail, `n.next.prev is n`.
4. Nodes are ordered by last access, most recent first.

If invariant 1 breaks, the cache leaks memory (a node that the map forgot) or crashes on eviction (a map entry whose node was unlinked). Both bugs are easy to write, which is why the tests walk the whole structure.

## High-level design

Inside one process, the cache sits between request handlers and the database client. A miss loads from the database and stores the answer. Updates to a profile delete the cached entry so the next read loads fresh data.

```mermaid
flowchart TD
  R["Request handlers"] --> L["get_or_load"]
  L --> C["LRU cache"]
  L --> D[("Profile database")]
  W["Profile updates"] --> X["delete key"]
  X --> C
  C --> S["Hit and miss metrics"]
```

Notice that writes do not update the cache in place. Deleting on change is simpler and avoids a race where an older value overwrites a newer one.

The sequence below shows a miss on a full cache. The eviction happens inside `put`, after the load, and costs the same as any other `put`.

```mermaid
sequenceDiagram
  participant H as Handler
  participant C as LRU cache
  participant D as Database
  H->>C: get(81723)
  C-->>H: miss
  H->>D: SELECT profile 81723
  D-->>H: row, about 5 ms
  H->>C: put(81723, profile)
  C->>C: evict tail.prev, push new node at head
  C-->>H: evicted key 40112
```

## Deep dives

### Hash map plus doubly linked list with sentinels

Here is the full implementation. Every list change goes through two primitives, `_unlink` and `_push_front`, each a fixed number of pointer writes.

```python
from typing import Any, Hashable


class _Node:
    __slots__ = ("key", "value", "prev", "next")

    def __init__(self, key: Hashable = None, value: Any = None) -> None:
        self.key = key
        self.value = value
        self.prev: _Node | None = None
        self.next: _Node | None = None


class LRUCache:
    """Hash map + doubly linked list. Most recent next to head, least recent next to tail."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._map: dict[Hashable, _Node] = {}
        self._head = _Node()  # sentinel: head.next is the most recently used
        self._tail = _Node()  # sentinel: tail.prev is the least recently used
        self._head.next = self._tail
        self._tail.prev = self._head

    # --- list primitives, each O(1) ---
    def _unlink(self, node: _Node) -> None:
        node.prev.next = node.next
        node.next.prev = node.prev

    def _push_front(self, node: _Node) -> None:
        node.prev = self._head
        node.next = self._head.next
        self._head.next.prev = node
        self._head.next = node

    # --- public API ---
    def get(self, key: Hashable, default: Any = None) -> Any:
        node = self._map.get(key)
        if node is None:
            return default
        self._unlink(node)
        self._push_front(node)
        return node.value

    def put(self, key: Hashable, value: Any) -> Hashable | None:
        """Insert or update. Returns the evicted key, if any."""
        node = self._map.get(key)
        if node is not None:
            node.value = value
            self._unlink(node)
            self._push_front(node)
            return None
        evicted = None
        if len(self._map) == self.capacity:
            lru = self._tail.prev
            self._unlink(lru)
            del self._map[lru.key]
            evicted = lru.key
        node = _Node(key, value)
        self._map[key] = node
        self._push_front(node)
        return evicted

    def delete(self, key: Hashable) -> bool:
        node = self._map.pop(key, None)
        if node is None:
            return False
        self._unlink(node)
        return True

    def __len__(self) -> int:
        return len(self._map)

    def keys_mru(self) -> list[Hashable]:
        """Keys from most to least recently used. O(n), for tests and debugging."""
        out, node = [], self._head.next
        while node is not self._tail:
            out.append(node.key)
            node = node.next
        return out
```

Walk through `get` on a hit: one dictionary lookup, then four pointer writes to unlink the node and four to push it after the head. Nothing depends on the number of entries. `put` on a full cache adds one more unlink (the node before the tail) and one dictionary deletion.

The order of the four writes in `_push_front` matters. It reads `self._head.next` before overwriting it. If you set `self._head.next = node` first, you lose the old first node and the list breaks. Drawing the four arrows on paper before coding is the cheapest way to get this right in an interview.

The animation below replays the exact calls tested next, on a cache of capacity 3. H and T are the sentinels.

```anim
{
  "type": "array",
  "title": "LRU list order on get and put",
  "frames": [
    {"values": ["H", "T"], "caption": "Empty cache of capacity 3 holds only the head and tail sentinels.", "muted": [0, 1]},
    {"values": ["H", "A", "T"], "pointers": {"MRU": 1, "LRU": 1}, "caption": "put A creates a node and links it right after the head.", "highlight": [1], "muted": [0, 2]},
    {"values": ["H", "B", "A", "T"], "pointers": {"MRU": 1, "LRU": 2}, "caption": "put B goes to the front, so A slides toward the tail.", "highlight": [1], "muted": [0, 3]},
    {"values": ["H", "C", "B", "A", "T"], "pointers": {"MRU": 1, "LRU": 3}, "caption": "put C fills the cache; A is now least recently used.", "highlight": [1], "muted": [0, 4]},
    {"values": ["H", "A", "C", "B", "T"], "pointers": {"MRU": 1, "LRU": 3}, "caption": "get A unlinks A and pushes it to the front, so B becomes least recent.", "highlight": [1], "muted": [0, 4]},
    {"values": ["H", "D", "A", "C", "T"], "pointers": {"MRU": 1, "LRU": 3}, "caption": "put D on a full cache evicts tail.prev, which is B, then pushes D.", "highlight": [1], "muted": [0, 4]},
    {"values": ["H", "C", "D", "A", "T"], "pointers": {"MRU": 1, "LRU": 3}, "caption": "put C=30 updates the value and moves C to the front.", "highlight": [1], "muted": [0, 4]}
  ],
  "caption": "H and T are sentinels. The front is most recent; the node before T is evicted."
}
```

Notice that `get` changes the order, so even a read is a write to the structure. That fact drives the whole thread-safety discussion later.

These tests replay the same sequence and then define an invariant checker that walks the list in both directions:

```python
cache = LRUCache(3)
cache.put("A", 1)
cache.put("B", 2)
cache.put("C", 3)
assert cache.keys_mru() == ["C", "B", "A"]
assert cache.get("A") == 1                 # a hit moves A to the front
assert cache.keys_mru() == ["A", "C", "B"]
assert cache.put("D", 4) == "B"            # full: evict the tail end
assert cache.keys_mru() == ["D", "A", "C"]
assert cache.put("C", 30) is None          # update moves C to the front
assert cache.keys_mru() == ["C", "D", "A"]
assert cache.get("B") is None and len(cache) == 3


def check_invariants(c: LRUCache) -> None:
    seen, node = 0, c._head
    while node.next is not None:            # forward links
        assert node.next.prev is node        # backward links agree
        node = node.next
        if node is not c._tail:
            assert c._map[node.key] is node  # every list node is in the map
            seen += 1
    assert node is c._tail and seen == len(c._map) <= c.capacity
```

### OrderedDict: the same idea, already built

Python's `collections.OrderedDict` remembers insertion order and has two methods that fit LRU exactly. `move_to_end(key)` moves a key to the end in O(1), and `popitem(last=False)` removes and returns the first item, which is the oldest. CPython keeps the order with its own linked structure, so neither method scans. The Python documentation notes that `OrderedDict` handles frequent reordering better than a plain `dict`, which is why this works.

```python
from collections import OrderedDict


class OrderedDictLRU:
    """Same behaviour, using OrderedDict. The end (last=True) is most recent."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._data: OrderedDict = OrderedDict()

    def get(self, key, default=None):
        if key not in self._data:
            return default
        self._data.move_to_end(key)          # mark as most recent
        return self._data[key]

    def put(self, key, value):
        if key in self._data:
            self._data.move_to_end(key)
            self._data[key] = value
            return None
        evicted = None
        if len(self._data) == self.capacity:
            evicted, _ = self._data.popitem(last=False)  # oldest first
        self._data[key] = value
        return evicted

    def delete(self, key) -> bool:
        return self._data.pop(key, _MISSING) is not _MISSING

    def __len__(self) -> int:
        return len(self._data)

    def keys_mru(self):
        return list(reversed(self._data))


_MISSING = object()
```

The direction is flipped: here the end of the dict is the most recent, and eviction pops from the front. `keys_mru` reverses the order so both classes report keys the same way.

To check that both classes behave identically, run them side by side on 20,000 random operations over a small key space. The small key space forces many hits, updates and evictions.

```python
import random


def differential_test(ops: int = 20_000, seed: int = 7) -> None:
    rng = random.Random(seed)
    a, b = LRUCache(8), OrderedDictLRU(8)
    for i in range(ops):
        key = rng.randrange(20)
        roll = rng.random()
        if roll < 0.5:
            assert a.get(key) == b.get(key)
        elif roll < 0.9:
            assert a.put(key, i) == b.put(key, i)
        else:
            assert a.delete(key) == b.delete(key)
        assert a.keys_mru() == b.keys_mru()
        check_invariants(a)


differential_test()
```

Which one should you use?

| | Hand-written map + list | `OrderedDict` |
|---|---|---|
| Lines of code | About 70 | About 30 |
| Time per call | O(1) | O(1) |
| Speed in CPython | Measured about 2 µs per hit on one machine | Similar; slightly slower in the same quick test |
| Memory per entry | About 100 bytes of bookkeeping (measured) | Similar (measured about 90 bytes) |
| Shows you understand the structure | Yes | Only if you can explain what it does inside |
| Easy to extend (size limits, TTL, segments) | Yes, you own every node | Harder; you cannot add fields to its internal links |

In production Python, prefer `OrderedDict` or `functools.lru_cache` for memoising a function. In an interview, the interviewer usually wants the hand-written version first, because the point is to see you manage pointers. Offer `OrderedDict` as the practical answer, and say so explicitly. The timing numbers above are from one quick run and are only illustrative; they depend on the interpreter version and the machine.

> [!NOTE]
> `functools.lru_cache` memoises a function, keyed by its arguments. In CPython it is also built from a dictionary and a circular doubly linked list. It is the right tool when the thing you cache is "the result of calling f(x)". It is the wrong tool when you need `delete`, custom sizing, or to share one cache across different functions.

### Thread safety

Suppose eight request threads share one cache. Two of them call `get` on different keys at the same moment. Each `get` performs eight pointer writes. If the threads interleave between those writes, both may read `self._head.next` before either has written it. One node then ends up linked from only one side. The list is corrupted silently, and the crash comes much later, on some unrelated eviction.

In CPython with the global interpreter lock (GIL), only one thread runs Python bytecode at a time, but the interpreter can switch threads between bytecodes. A single `dict` lookup is safe; a sequence of eight attribute writes is not. Free-threaded builds of CPython, described in PEP 703, remove the GIL, which makes the problem more likely to show up, not less. So you need explicit locking either way.

The simplest correct design is **one lock around every public operation**. Note that a readers-writer lock does not help: `get` reorders the list, so every `get` is a writer.

```python
import threading
from typing import Callable


class ThreadSafeLRU:
    """One lock around every operation. get() reorders the list, so it needs the lock too."""

    def __init__(self, capacity: int) -> None:
        self._cache = LRUCache(capacity)
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key, default=None):
        with self._lock:
            node = self._cache._map.get(key)
            if node is None:
                self.misses += 1
                return default
            self.hits += 1
            return self._cache.get(key)

    def put(self, key, value):
        with self._lock:
            return self._cache.put(key, value)

    def get_or_load(self, key, loader: Callable):
        """Read-through. The loader runs outside the lock, so a slow load blocks no one."""
        value = self.get(key, _MISSING)
        if value is not _MISSING:
            return value
        value = loader(key)
        self.put(key, value)
        return value


class ShardedLRU:
    """N independent caches, each with its own lock. Less contention, approximate global LRU."""

    def __init__(self, capacity: int, shards: int = 16) -> None:
        per_shard = max(1, capacity // shards)
        self._shards = [ThreadSafeLRU(per_shard) for _ in range(shards)]

    def _shard(self, key) -> ThreadSafeLRU:
        return self._shards[hash(key) % len(self._shards)]

    def get(self, key, default=None):
        return self._shard(key).get(key, default)

    def put(self, key, value):
        return self._shard(key).put(key, value)


def hammer(cache, threads: int = 8, ops: int = 5_000) -> int:
    gets = [0] * threads

    def worker(tid: int) -> None:
        rng = random.Random(tid)
        for i in range(ops):
            k = rng.randrange(64)
            if rng.random() < 0.7:
                cache.get(k)
                gets[tid] += 1
            else:
                cache.put(k, (tid, i))

    pool = [threading.Thread(target=worker, args=(t,)) for t in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    return sum(gets)


safe = ThreadSafeLRU(32)
total_gets = hammer(safe)
check_invariants(safe._cache)                 # the structure survived 8 threads
assert safe.hits + safe.misses == total_gets  # no lost counter updates
sharded = ShardedLRU(64, shards=4)
hammer(sharded)
for shard in sharded._shards:
    check_invariants(shard._cache)
```

Three design points are visible in this code.

1. **The counters live inside the lock.** `self.hits += 1` is a read, an add and a write. Outside a lock, two threads can both read 7 and both write 8. The test checks that hits plus misses equals the number of `get` calls exactly.
2. **The loader runs outside the lock.** A 5 ms database call while holding the lock would stall every thread, including those whose keys are cached. The cost is that two threads that miss on the same key at the same time will both load it. That duplicate work is the **cache stampede** problem. The fix is **single flight**: the first miss stores a future for the key, and later misses wait on that future instead of loading again.
3. **Sharding trades exactness for throughput.** `ShardedLRU` hashes each key to one of N independent caches, each with its own lock. Threads touching different shards never wait for each other. The price is that eviction is LRU only within a shard: a shard full of fairly recent keys may evict one while another shard still holds a much older key. With many shards and well-spread keys, the difference in hit ratio is usually small, but measure it on your own traffic.

```mermaid
flowchart LR
  K["key"] --> HSH["hash of key mod 4"]
  HSH --> S0["shard 0: lock + LRU"]
  HSH --> S1["shard 1: lock + LRU"]
  HSH --> S2["shard 2: lock + LRU"]
  HSH --> S3["shard 3: lock + LRU"]
```

Each shard is a full LRU cache with a quarter of the capacity. A hot key always lands on the same shard, so one very hot key still serialises on one lock.

Other approaches avoid locking on the read path. One is to **buffer reads**: record "key K was read" in a per-thread buffer and apply the reorderings in batches under the lock. Some JVM caching libraries use this idea. Another is to **give up exact LRU**: the CLOCK algorithm sets a "referenced" bit on a hit instead of moving a node, and a sweeping hand clears bits and evicts the first entry whose bit is already clear. A hit is then a single write that needs no list surgery. Redis, for example, documents that its LRU eviction is an approximation that samples a few keys and evicts the oldest among them.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Lock contention | Throughput stops rising as you add threads; p99 latency climbs | Shard the cache; buffer read reorderings; use CLOCK |
| Cache stampede | A popular key expires or is deleted and 200 threads load it at once | Single-flight loading per key; serve the stale value while one thread refreshes |
| Scan pollution | A nightly job reads 5 million cold profiles once and evicts the whole hot set | Bypass the cache for batch jobs; use a scan-resistant policy such as segmented LRU or ARC |
| Unequal value sizes | Capacity is 1 M entries but a few 5 MB values blow the memory budget | Count capacity in bytes and evict until under budget |
| Stale data | A profile changes but the cache keeps serving the old copy | Delete on write; add a TTL as a safety net |
| Pointer bug | Rare crash in eviction, long after the bad write | Keep the invariant checker in tests; run randomised differential tests |
| Mutable values | A caller edits the returned object and changes the cached copy for everyone | Cache immutable values or return copies |

Scan pollution deserves a word. LRU treats "read once, a second ago" as more valuable than "read 500 times, ten minutes ago". A one-off scan of many keys therefore flushes the cache. Policies such as **segmented LRU** (new keys enter a probation segment and move to a protected segment only on a second hit) and **ARC** (which adapts between recency and frequency) were designed for exactly this.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Hash map + doubly linked list (our choice) | Exact LRU, O(1) everything, full control | About 70 lines of pointer code to get right | Interviews; caches needing custom sizing or hooks |
| `OrderedDict` | Same complexity, far less code | Less control over internals | Most production Python code |
| `functools.lru_cache` | One decorator line | Keyed by function arguments only; no explicit delete of one key | Memoising pure functions |
| FIFO (evict the oldest insert) | Simplest; a hit changes nothing | Evicts popular keys just because they are old | Entries that all expire at similar times anyway |
| CLOCK or sampled LRU | Hits are a bit flip; good under concurrency | Only approximates LRU | Very high read rates on many cores |
| LFU, segmented LRU or ARC | Resist scans; keep frequently used keys | More state and tuning | Workloads mixing hot keys with large one-off scans |
| TTL only, no capacity bound | Freshness guarantee | Memory unbounded under load | Small key spaces with strict staleness limits |

## Evolution

**At 10× (200,000 gets per second per process).** A single lock becomes the bottleneck long before the data structure does. Move to a sharded cache with 16 to 64 shards, add single-flight loading, and switch capacity from entries to bytes so a few large profiles cannot blow the budget. At this rate it is also worth considering a compiled cache library or moving hot paths out of pure Python, because 2 µs per call is now 40% of one core.

**At 100× (2 million gets per second across a fleet).** One process can no longer hold the working set, and every process has its own cold cache after a deploy. Add a second tier: a shared, out-of-process cache cluster sharded by key across machines. Keep a small in-process LRU in front of it for the hottest keys. Invalidation now crosses the network, so a profile change publishes an event that every process consumes to delete its local copy. The in-process LRU you built here survives unchanged as the first tier; what changes is everything around it.

## Interview walkthrough

This problem is usually asked as a coding question with a design tail. A 45-minute plan:

| Minutes | Phase | What to say and do |
|---|---|---|
| 0–4 | Clarify | Capacity in entries or bytes? Does `get` count as a use? Return value for a miss? Single thread or many? |
| 4–8 | Targets | State O(1) for `get` and `put`. Rule out scanning (O(n)) and a heap (O(log n) plus update pain) with one sentence each. |
| 8–12 | Structure | Draw the map pointing into a doubly linked list. Explain sentinels. List the invariants out loud. |
| 12–27 | Code | Write `_Node`, `_unlink`, `_push_front`, then `get`, `put`. Say each pointer write as you type it. |
| 27–32 | Test | Trace capacity 3: put A, B, C, get A, put D evicts B. Then edge cases: capacity 1, update an existing key, delete a missing key. |
| 32–40 | Extend | `OrderedDict` version in five lines. Thread safety: why `get` needs the lock, then sharding and single flight. |
| 40–45 | Wrap up | Scan pollution and better policies; bytes-based capacity; the second tier at 100×. |

Likely follow-ups:

- **"Why a doubly linked list? Would a singly linked list work?"** Unlinking a node in O(1) needs its predecessor. In a singly linked list you would have to search for it, which is O(n). The map gives you the node, and `prev` gives you its neighbour.
- **"Why store the key inside the node?"** On eviction you hold the tail node and must delete its map entry. Without the key, you would have to search the map.
- **"How would you add a TTL?"** Store an expiry time in each node. On `get`, treat an expired node as a miss and delete it. For memory, also sweep expired entries lazily during `put` or with a background timer.
- **"Can `get` take a read lock?"** No. It reorders the list, so it mutates shared state. To make reads cheaper under contention, shard, buffer reorderings, or use CLOCK.

## Further reading

- [Python docs: collections.OrderedDict](https://docs.python.org/3/library/collections.html#collections.OrderedDict): `move_to_end` and `popitem(last=False)`, with an LRU recipe in the examples.
- [Python docs: functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache): the standard memoising decorator, its `maxsize` and `cache_info()`.
- [Python docs: threading lock objects](https://docs.python.org/3/library/threading.html#lock-objects): the primitive used for the thread-safe wrapper.
- [PEP 703](https://peps.python.org/pep-0703/): the proposal for CPython without the GIL, and why that raises the stakes for unsynchronised shared structures.
- [Redis: Key eviction](https://redis.io/docs/latest/develop/reference/eviction/): an example of approximated LRU by sampling, with the trade-off explained.
- [ARC: A Self-Tuning, Low Overhead Replacement Cache](https://www.usenix.org/conference/fast-03/arc-self-tuning-low-overhead-replacement-cache): the paper behind a widely studied scan-resistant policy.
