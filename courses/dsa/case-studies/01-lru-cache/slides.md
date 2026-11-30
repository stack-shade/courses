---
title: "Design an LRU cache"
subtitle: "Case study 1: constant-time get and put, then many threads"
---

<!-- layout: title -->
# Design an LRU cache
Constant-time get and put with a hash map and a doubly linked list

???
A profile service spends five milliseconds per database lookup, and most lookups repeat. In this case study we build the cache that sits in front of that database. We will write it from scratch, compare it with OrderedDict, and then make it safe for many threads.

---

<!-- layout: bullets -->
# Requirements
- `get(key)` returns the value and marks it **most recent**
- `put(key, value)` inserts or updates, evicting the **least recent** when full
- `delete(key)` for invalidation when data changes
- Every operation **O(1)**, memory bounded by capacity
- Safe when many threads share one cache

???
The functional part is small: three methods. The hard constraints are constant time for every call and safety under concurrency. Notice that get changes the recency order, so even a read modifies the structure.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **20,000 gets/s** and **2,000 puts/s** per process at peak
- **1,000,000 entries** of about **1 KB** each: about 1 GB of values
- **~100 bytes** of bookkeeping per entry, measured in CPython 3.11
- **~45 µs** per operation budget; a pure Python hit took about 2 µs

???
These are illustrative numbers for one process. The values dominate memory, and the node plus dictionary slot add about ten percent. A linear scan to find the oldest entry would cost tens of milliseconds per eviction, so it is ruled out immediately.

---

<!-- layout: compare -->
# Finding the eviction victim
## Tempting but slow
- Scan all timestamps: **O(n)** per eviction
- Min-heap by last use: **O(log n)**, and every get must update it
## Constant time
- Map finds the node in **O(1)**
- List order gives the oldest at `tail.prev`
- Moving a node is a few pointer writes

???
A scan over a million entries, two thousand times a second, is impossible. A heap works but every get has to fix the heap too. The map plus list gives constant time for every operation, which is the answer interviewers expect.

---

<!-- layout: diagram -->
# Data model
```mermaid
flowchart LR
  M["Hash map"] --> C
  M --> A
  H["head"] <--> C["C: newest"]
  C <--> B["B"]
  B <--> A["A: oldest"]
  A <--> T["tail"]
```
Sentinels at both ends remove every special case.

???
The map points straight into the list, so a lookup lands on the node. The list holds recency order: newest after the head, oldest before the tail. Head and tail are sentinels that hold no data, so every real node always has two real neighbours.

---

<!-- layout: bullets -->
# Invariants to check after every call
- Every list node is in the map, and the reverse
- `len(map) <= capacity`
- `n.next.prev is n` for every node
- Order is by last access, newest first

???
Say these invariants out loud before you code. Breaking the first one either leaks memory or crashes on a later eviction. The test suite walks the whole list and checks all four after every random operation.

---

<!-- layout: code -->
# The two list primitives
```python
def _unlink(self, node):
    node.prev.next = node.next
    node.next.prev = node.prev

def _push_front(self, node):
    node.prev = self._head
    node.next = self._head.next
    self._head.next.prev = node
    self._head.next = node
```

???
Everything else is built from these two functions. Notice the order in push front: we read head dot next before we overwrite it. Swap the last two lines and you lose the old first node.

---

<!-- layout: anim -->
# get and put reorder the list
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
H and T are sentinels; the node before T is the next victim.

???
We start with an empty cache of capacity three and put A, B and C, each landing right after the head. Then get A moves A to the front, which makes B the least recent. Put D on a full cache evicts tail dot prev, which is B. Finally put C with a new value updates it and moves it to the front.

---

<!-- layout: compare -->
# Hand-written vs OrderedDict
## Map + linked list
- About 70 lines, full control
- Easy to add byte limits, TTL, shards
- What interviewers usually want first
## OrderedDict
- About 30 lines, same O(1)
- `move_to_end(key)` marks a key as recent
- `popitem(last=False)` evicts the oldest

???
OrderedDict already keeps a linked order inside, so move to end and pop item with last equals false map exactly onto LRU. In production Python, use it. In an interview, write the linked version first, then show you know the shortcut.

---

<!-- layout: statement -->
# A get is a write, so it needs the lock
A readers-writer lock does not help, because every hit reorders the list.

???
Two threads interleaving eight pointer writes can corrupt the list silently. The GIL does not save you, because threads can switch between bytecodes, and free-threaded Python removes the GIL entirely. Put every public operation under one lock, including the hit and miss counters.

---

<!-- layout: bullets -->
# Scaling past one lock
- **Shard**: N caches, N locks, key hashed to one shard
- **Load outside the lock** so a slow query blocks no one
- **Single flight** stops a stampede of duplicate loads
- **CLOCK** or sampled LRU: a hit flips a bit instead

???
Sharding removes contention between keys on different shards, at the price of LRU being exact only within each shard. Loading outside the lock keeps a five millisecond query from stalling everyone, but two threads may load the same key, which single flight fixes. CLOCK approximates LRU so that a hit is a single write.

---

<!-- layout: diagram -->
# A miss on a full cache
```mermaid
sequenceDiagram
  participant H as Handler
  participant C as Cache
  participant D as Database
  H->>C: get(81723)
  C-->>H: miss
  H->>D: load profile
  D-->>H: row, about 5 ms
  H->>C: put(81723, profile)
  C-->>H: evicted 40112
```

???
The handler misses, loads from the database without holding any lock, and then puts the result. The put evicts the least recent key in constant time. The caller can ignore the evicted key or use it for metrics.

---

<!-- layout: quiz -->
# Why must the list be doubly linked?
- To iterate from newest to oldest
- To unlink a node in O(1) given only the node (correct)
- To save memory per entry
- Because Python lists cannot hold nodes

???
The map hands us the node, but unlinking it requires its predecessor. With a prev pointer that is one step; with a singly linked list we would search, which is linear. Iterating in one direction would work with a singly linked list, so that is not the reason.

---

<!-- layout: recap -->
# Recap
- Map for lookup, doubly linked list for recency: **O(1)** everything
- Sentinels at both ends remove edge cases
- `OrderedDict` gives the same in a few lines
- `get` mutates, so lock it; shard to scale
- Watch for stampedes, scans and unequal value sizes

???
The map answers where a key is, and the list answers which key is oldest. Sentinels keep the pointer code short and safe. For production, reach for OrderedDict or a library, and remember that concurrency and scan pollution are where real caches get into trouble.
