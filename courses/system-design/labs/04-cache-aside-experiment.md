---
title: "Cache-aside experiment"
slug: 04-cache-aside-experiment
order: 4
stage: B
summary: "Simulate a cache-aside LRU cache in front of a slow database, measure hit ratio against cache size for skewed and uniform traffic, and reproduce and fix a cache stampede."
level: intermediate
estimatedMinutes: 50
status: draft
prerequisites: [08-caching]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will build the cache-aside pattern from [Caching](../lessons/08-caching.md) and measure it:

- How hit ratio grows with cache size when key popularity is skewed (Zipf-like) and when it is uniform.
- How a short TTL lowers the hit ratio and raises database load.
- How a cache stampede (many requests for one expired hot key) multiplies database reads, and how a single-flight lock fixes it.

## Setup

- Python 3.10+, standard library only.
- The script runs in about 3 to 5 seconds.

Model used by the script:

- 10,000 distinct keys in a fake database.
- 50,000 requests per experiment.
- Key ranks drawn with `P(rank k) ∝ 1 / (k+1)^s`. `s = 0.8` is mildly skewed, `s = 1.1` is strongly skewed (similar to many web workloads), and uniform has no skew.
- An LRU cache built on `OrderedDict`, with an optional TTL and an injectable clock, so the TTL experiment runs in simulated time.

## Steps

1. Save the script as `cache_aside.py` and run `python3 cache_aside.py`.
2. Before you read the output, predict the hit ratio for a 1,000-entry cache (10% of keys) under each distribution.
3. Read section 1. Find the cache size at which strongly skewed traffic reaches about 80% hits.
4. Read section 2. Compare DB reads at `TTL=None` and `TTL=1`.
5. Read section 3. Explain why exactly one DB read happens with the lock.
6. Change `KEYS` to 100,000 and keep cache sizes as they are. What happens to the hit ratio at a fixed cache size?
7. Add an `LFU` variant or a "write-through" helper (`write(key, value)` that updates the DB and the cache) if you want to go further.

```python
"""Cache-aside experiment (Lab 04): hit ratio vs cache size, TTL, and stampede."""
import bisect
import itertools
import random
import threading
import time
from collections import OrderedDict

random.seed(7)

KEYS = 10_000          # distinct keys in the "database"
REQUESTS = 50_000      # requests per experiment


class FakeDB:
    def __init__(self, latency_s=0.0):
        self.latency_s = latency_s
        self.reads = 0
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            self.reads += 1
        if self.latency_s:
            time.sleep(self.latency_s)
        return f"value-{key}"


class LRUCache:
    def __init__(self, capacity, ttl_s=None, clock=time.monotonic):
        self.capacity = capacity
        self.ttl_s = ttl_s
        self.clock = clock
        self.data = OrderedDict()   # key -> (value, expires_at)
        self.hits = self.misses = 0

    def get(self, key):
        item = self.data.get(key)
        if item is None:
            self.misses += 1
            return None
        value, expires_at = item
        if expires_at is not None and self.clock() >= expires_at:
            del self.data[key]
            self.misses += 1
            return None
        self.data.move_to_end(key)
        self.hits += 1
        return value

    def set(self, key, value):
        expires_at = self.clock() + self.ttl_s if self.ttl_s else None
        self.data[key] = (value, expires_at)
        self.data.move_to_end(key)
        if len(self.data) > self.capacity:
            self.data.popitem(last=False)   # evict least recently used

    def hit_ratio(self):
        total = self.hits + self.misses
        return self.hits / total if total else 0.0


def zipf_sampler(n, s):
    """Return a function that draws ranks 0..n-1 with P(rank k) ~ 1/(k+1)^s."""
    weights = [1 / (k + 1) ** s for k in range(n)]
    cum = list(itertools.accumulate(weights))
    total = cum[-1]
    return lambda: bisect.bisect_left(cum, random.random() * total)


def read_through(cache, db, key):
    """Cache-aside read: try cache, on miss read DB and populate cache."""
    value = cache.get(key)
    if value is None:
        value = db.get(key)
        cache.set(key, value)
    return value


def experiment_hit_ratio():
    print("=== 1. Hit ratio vs cache size (LRU, no TTL) ===")
    print(f"{'cache size':>10} {'% of keys':>9} {'zipf s=0.8':>11} {'zipf s=1.1':>11} {'uniform':>8}")
    samplers = {"0.8": zipf_sampler(KEYS, 0.8), "1.1": zipf_sampler(KEYS, 1.1),
                "uni": lambda: random.randrange(KEYS)}
    for size in [10, 100, 500, 1_000, 2_000, 5_000]:
        ratios = []
        for name in ["0.8", "1.1", "uni"]:
            cache, db = LRUCache(size), FakeDB()
            draw = samplers[name]
            for _ in range(REQUESTS):
                read_through(cache, db, draw())
            ratios.append(cache.hit_ratio())
        print(f"{size:>10,} {size / KEYS:>8.1%} {ratios[0]:>11.1%} {ratios[1]:>11.1%} {ratios[2]:>8.1%}")


def experiment_ttl():
    print("\n=== 2. Effect of TTL (cache size 1,000, zipf s=1.1, simulated clock) ===")
    draw = zipf_sampler(KEYS, 1.1)
    print(f"{'TTL (s)':>8} {'hit ratio':>10} {'DB reads':>9}")
    for ttl in [None, 60, 10, 1]:
        now = [0.0]
        cache = LRUCache(1_000, ttl_s=ttl, clock=lambda: now[0])
        db = FakeDB()
        for _ in range(REQUESTS):
            now[0] += 0.001          # 1,000 req/s => 50 s of simulated traffic
            read_through(cache, db, draw())
        print(f"{str(ttl):>8} {cache.hit_ratio():>10.1%} {db.reads:>9,}")


def experiment_stampede(use_lock):
    db = FakeDB(latency_s=0.05)      # slow recompute: 50 ms
    cache = LRUCache(100)
    locks = {}
    locks_guard = threading.Lock()

    def get_hot_key():
        key = "homepage"
        value = cache.get(key)
        if value is not None:
            return value
        if not use_lock:
            value = db.get(key)
            cache.set(key, value)
            return value
        with locks_guard:
            lock = locks.setdefault(key, threading.Lock())
        with lock:                    # single-flight: one thread recomputes
            value = cache.get(key)    # re-check after waiting
            if value is None:
                value = db.get(key)
                cache.set(key, value)
        return value

    barrier = threading.Barrier(50)

    def worker():
        barrier.wait()                # all 50 requests arrive at once after expiry
        get_hot_key()

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return db.reads


if __name__ == "__main__":
    t0 = time.perf_counter()
    experiment_hit_ratio()
    experiment_ttl()
    print("\n=== 3. Stampede: 50 concurrent requests for one expired hot key ===")
    print(f"without single-flight lock: {experiment_stampede(False)} DB reads")
    print(f"with single-flight lock:    {experiment_stampede(True)} DB reads")
    print(f"\nTotal runtime {time.perf_counter() - t0:.1f} s")
```

## Expected results

The script seeds its random generator, so sections 1 and 2 are the same on every run with the same Python version. Section 3 depends on thread timing but almost always prints `50` and `1`.

```text
=== 1. Hit ratio vs cache size (LRU, no TTL) ===
cache size % of keys  zipf s=0.8  zipf s=1.1  uniform
        10     0.1%        2.8%       23.0%     0.1%
       100     1.0%       15.9%       52.7%     0.9%
       500     5.0%       32.6%       70.6%     4.7%
     1,000    10.0%       43.4%       77.7%    10.1%
     2,000    20.0%       55.5%       83.3%    19.4%
     5,000    50.0%       75.0%       88.8%    46.8%

=== 2. Effect of TTL (cache size 1,000, zipf s=1.1, simulated clock) ===
 TTL (s)  hit ratio  DB reads
    None      77.5%    11,229
      60      77.6%    11,219
      10      76.4%    11,795
       1      63.2%    18,423

=== 3. Stampede: 50 concurrent requests for one expired hot key ===
without single-flight lock: 50 DB reads
with single-flight lock:    1 DB reads

Total runtime 2.6 s
```

What to notice:

- **Skew decides everything.** With `s = 1.1`, a cache that holds 1% of keys serves about 50% of reads, and 10% of keys serves about 78%. Uniform traffic gives a hit ratio roughly equal to the fraction of keys cached. A cache is worth little for uniform access.
- **Diminishing returns.** Going from 2,000 to 5,000 entries (2.5 times the memory) adds only about 5 points of hit ratio for `s = 1.1`. The long tail is expensive to cache.
- **TTL.** A 60 s TTL barely changes anything in 50 s of traffic. A 1 s TTL drops the hit ratio by about 14 points and raises DB reads by about 60%. The TTL sets your staleness bound, and you pay for it in DB load.
- **Stampede.** Without coordination, 50 concurrent misses mean 50 DB reads of the same slow query. With a per-key lock and a re-check, the first request recomputes and the other 49 wait and then read from the cache.

## Break it

1. **Cache everything forever.** Set the capacity to 10,000 and TTL to `None`. The hit ratio approaches `1 - distinct_keys_seen / requests`. Now imagine one database row changes. How long do clients see the old value? This is why cache-aside needs either a TTL or explicit invalidation on write.
2. **Invalidate in the wrong order.** Write a helper that deletes the cache entry first and updates the DB second. Interleave a reader between the two steps (sleep in between). The reader repopulates the cache with the old value. Repeat with "update DB, then delete cache" and explain why it is safer but still not perfect.
3. **Synchronized expiry.** Give 1,000 keys the same TTL, all set at the same moment. Count DB reads per simulated second after expiry. Fix it by adding random jitter to each TTL, such as `ttl * random.uniform(0.9, 1.1)`.
4. **Lock leak.** In the stampede code, make `db.get` raise an exception for the first caller. Does the lock release? (`with` releases it. A hand-written `acquire()` without `try/finally` would not.)

## Reflection

- Lab 01 sized the URL shortener's cache at 20% of a day's links. Using section 1, what hit ratio would you expect if link popularity looks like `s = 1.1`? What if it is closer to `s = 0.8`?
- The DB can serve 2,000 reads/s and the service receives 20,000 reads/s. What is the minimum hit ratio that keeps the DB alive? What happens during a cold start after a cache restart?
- When is a stampede lock worse than the stampede? Think about a lock held across a slow call that times out.
- Where would you put this lock in a fleet of 50 app servers, each with its own process?

## Solution notes

- Required hit ratio: the DB must absorb `20,000 × (1 - h) ≤ 2,000`, so `h ≥ 90%`. From the table, that needs much more than 10% of keys cached for `s = 1.1`. A cold cache starts at `h = 0` and sends the full 20,000 reads/s to the DB. Mitigations: warm the cache before it takes traffic, shift traffic in gradually, or use request coalescing and admission control at the DB.
- In-process single-flight protects one process. Across 50 servers, you can still get 50 concurrent recomputes (one per process). Options: a distributed lock or lease in the cache (for example "set if not exists" with a short expiry), stale-while-revalidate (serve the old value while one worker refreshes), or probabilistic early refresh before the TTL ends.
- Cache-aside consistency: "update DB, then delete cache" is the usual order. A race remains: a reader that missed before the update can write the old value after the delete. A short TTL bounds how long that stale value lives. Versioned values or leases close the gap.
- LRU is a good default. Scan-heavy workloads (one-off reads of many cold keys) evict the hot set. Admission policies such as TinyLFU help there.
- The URL shortener: with `s ≈ 1.1`, caching 20% of a day's links should give 80% hits or more, and redirects are immutable, so invalidation is rare. That makes the shortener an almost ideal caching workload.
