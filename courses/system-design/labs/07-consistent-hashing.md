---
title: "Consistent hashing"
slug: 07-consistent-hashing
order: 7
stage: B
summary: "Compare mod-N hashing with a consistent hashing ring, measure the share of keys that move when a node joins or leaves, and see how virtual nodes even out the load."
level: intermediate
estimatedMinutes: 40
status: draft
prerequisites: [12-replication-and-partitioning]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will measure the two properties that make consistent hashing useful for caches and partitioned stores:

- **Minimal movement**: when one of N nodes is added or removed, only about `1/N` of keys should move.
- **Balance**: every node should own about the same number of keys.

You will see that mod-N fails the first property and that a ring with one point per node fails the second. Virtual nodes fix both. Background: [Replication and partitioning](../lessons/12-replication-and-partitioning.md).

## Setup

- Python 3.10+, standard library only. Runtime is about 5 to 10 seconds.
- The script uses MD5 only as a fast, stable hash to spread keys. It is not used for security. Python's built-in `hash()` is randomized per process for strings, so it would give different placements on every run and on every machine.

## Steps

1. Save the script as `hashing.py` and run `python3 hashing.py`.
2. Predict first: with mod-N and 10 nodes, what fraction of keys keep their node when you go to 11 nodes? (A key stays only if `h % 10 == h % 11`.)
3. Read the `moved on add` and `moved on remove` columns. Compare each with the ideal values printed at the top.
4. Read `stddev/mean` (coefficient of variation) and `max/mean` (the hottest node's load compared with the average). The hottest node is what fills up or falls over first.
5. Change the vnode counts to `[1, 2, 5, 50, 200, 1000]`. Plot `stddev/mean` against vnodes in your notebook. It falls roughly as `1 / sqrt(vnodes)`.
6. Add replication: write `lookup_n(key, n)` that walks clockwise from the key's position and returns the first `n` *distinct* physical nodes.

```python
"""Mod-N hashing vs consistent hashing with virtual nodes (Lab 07)."""
import bisect
import hashlib
import statistics

KEYS = [f"user:{i}" for i in range(100_000)]


def h(value: str) -> int:
    """Stable 64-bit hash (Python's built-in hash() is randomized per process)."""
    return int.from_bytes(hashlib.md5(value.encode()).digest()[:8], "big")


KEY_HASHES = {k: h(k) for k in KEYS}


class ModN:
    def __init__(self, nodes):
        self.nodes = list(nodes)

    def lookup(self, key):
        return self.nodes[KEY_HASHES[key] % len(self.nodes)]


class Ring:
    def __init__(self, nodes, vnodes):
        self.vnodes = vnodes
        self.points = []          # sorted hash positions
        self.owner = {}           # position -> node
        for n in nodes:
            self.add(n)

    def add(self, node):
        for i in range(self.vnodes):
            p = h(f"{node}#{i}")
            bisect.insort(self.points, p)
            self.owner[p] = node

    def remove(self, node):
        for i in range(self.vnodes):
            p = h(f"{node}#{i}")
            self.points.pop(bisect.bisect_left(self.points, p))
            del self.owner[p]

    def lookup(self, key):
        idx = bisect.bisect_right(self.points, KEY_HASHES[key]) % len(self.points)
        return self.owner[self.points[idx]]


def assignment(router):
    return {k: router.lookup(k) for k in KEYS}


def moved(before, after):
    return sum(1 for k in KEYS if before[k] != after[k]) / len(KEYS)


def balance(assign, nodes):
    counts = [0] * len(nodes)
    index = {n: i for i, n in enumerate(nodes)}
    for node in assign.values():
        counts[index[node]] += 1
    mean = len(KEYS) / len(nodes)
    return statistics.pstdev(counts) / mean, max(counts) / mean


NODES = [f"node-{i}" for i in range(10)]

print(f"{len(KEYS):,} keys, {len(NODES)} nodes. Ideal move on add = 1/11 = {1/11:.1%}, on remove = 1/10 = {1/10:.1%}\n")
print(f"{'scheme':<22} {'moved on add':>13} {'moved on remove':>16} {'stddev/mean':>12} {'max/mean':>9}")

base = assignment(ModN(NODES))
add = assignment(ModN(NODES + ["node-10"]))
rem = assignment(ModN(NODES[:-1]))
cv, peak = balance(base, NODES)
print(f"{'mod-N':<22} {moved(base, add):>13.1%} {moved(base, rem):>16.1%} {cv:>12.3f} {peak:>9.2f}")

for v in [1, 10, 100, 500]:
    ring = Ring(NODES, v)
    base = assignment(ring)
    cv, peak = balance(base, NODES)
    ring.add("node-10")
    add = assignment(ring)
    ring.remove("node-10")
    ring.remove("node-9")
    rem = assignment(ring)
    print(f"{'ring, ' + str(v) + ' vnodes/node':<22} {moved(base, add):>13.1%} {moved(base, rem):>16.1%} {cv:>12.3f} {peak:>9.2f}")
```

## Expected results

The hash is deterministic, so you should see exactly this:

```text
100,000 keys, 10 nodes. Ideal move on add = 1/11 = 9.1%, on remove = 1/10 = 10.0%

scheme                  moved on add  moved on remove  stddev/mean  max/mean
mod-N                          90.7%            90.2%        0.010      1.02
ring, 1 vnodes/node            11.2%             0.3%        0.919      2.78
ring, 10 vnodes/node            9.4%             9.6%        0.274      1.63
ring, 100 vnodes/node           7.8%            10.8%        0.051      1.08
ring, 500 vnodes/node           8.7%             9.6%        0.038      1.07
```

What to notice:

- **mod-N moves about 90% of keys** on any membership change. For a cache that means a near-total miss storm right after you add capacity, which is exactly when you needed it.
- **The ring moves about 1/N.** Results range from 8% to 11%, close to the ideal 9.1% and 10%, and they get closer as vnodes increase.
- **One point per node is badly unbalanced.** `max/mean ≈ 2.8` means the hottest node holds almost 3 times its fair share. With 1 vnode, removing `node-9` moved only 0.3% of keys, because `node-9` happened to own a tiny arc. The removed node's arc size decides the movement.
- **100 to 500 vnodes per node** bring imbalance to a few percent (`max/mean ≈ 1.07`). The cost is memory and lookup time: 5,000 points in the ring instead of 10, with an `O(log P)` binary search per lookup.

## Break it

1. **Use `hash()` instead of MD5.** Replace `h` with `hash(value) & (2**64 - 1)` and run the script twice. The placements change between runs, because `PYTHONHASHSEED` is random. Two servers that compute placements independently would disagree.
2. **Heterogeneous nodes.** Give `node-0` 400 vnodes and the others 100. Confirm that `node-0` owns about 4 times as many keys. This is how rings express capacity weights.
3. **Hot key.** Make 10% of all requests go to `user:42`. No hashing scheme spreads a single key. You need replication of hot keys, request coalescing or a local cache ([Caching](../lessons/08-caching.md)).
4. **Cascading failure.** With 1 vnode per node, remove the node that owns the largest arc. All of its keys land on one neighbour. If that neighbour was already near capacity, it fails too, and its load moves on again. With many vnodes, a removed node's load is spread across all survivors.

## Reflection

- Why does mod-N move about `1 - 1/(N+1)` of keys when you add a node, instead of `1/(N+1)`?
- A cache cluster of 20 nodes holds 400 GB. You add one node. Roughly how many GB of cache entries become misses with mod-N? With a ring and 200 vnodes?
- Rendezvous (highest random weight) hashing gives similar movement guarantees with no ring. What does a lookup cost there?
- Why do many databases use a fixed number of partitions (for example 1,024) mapped to nodes, instead of hashing keys directly onto nodes?

## Solution notes

- mod-N: a key keeps its node only when `h mod N == h mod (N+1)`. For uniformly spread hashes, that happens with probability of about `1/(N+1)`. So about `N/(N+1)` of keys move. For N = 10 that is about 91%, which matches the output.
- 400 GB across 20 nodes. mod-N moves about `20/21 ≈ 95%`, so about 380 GB of entries miss. A ring moves about `1/21 ≈ 4.8%`, so about 19 GB miss: only the slice the new node takes over.
- Rendezvous hashing computes `hash(key, node)` for every node and picks the highest. A lookup costs `O(N)` hash computations. That is fine for tens of nodes, and it needs no ring structure. Removing a node moves only that node's keys.
- Fixed partitions (for example 1,024 slots mapped to nodes) separate "which partition is this key in" (stable, by hash) from "which node holds this partition" (a small table that operators can change). You move whole partitions during rebalancing, and you track them in metadata. That makes rebalancing explicit, observable and throttleable. Redis Cluster's 16,384 hash slots and many sharded databases work this way.
- Vnode trade-off: more points give better balance and smoother rebalancing. They also mean more metadata, and more small ranges to stream when a node joins.
