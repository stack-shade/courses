---
theme: default
title: "Caching"
info: "StackShade · System Design · Lesson 08"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/08-caching.md
---

# Caching

Lesson 08 · Building blocks

Store the answer once, serve it many times

<!-- Say: Today we look at caching: where caches live, how reads and writes flow through them, the math of hit ratio, and how caches fail when traffic spikes. -->

---

# The problem

- Product page = 4 queries = 12 ms
- 500 views/s = 2,000 queries/s: fine
- Viral link: 20,000 views/s = 80,000 queries/s
- Same answer computed 20,000 times a second

<!-- Say: Nothing about the product changed, but the database recomputed the same answer twenty thousand times a second, and every other page slowed down with it. A cache removes that repeated work. -->

---

# What a cache is

A **bounded, lossy copy** of data whose truth lives elsewhere, placed closer to the reader.

<v-clicks>

- Bounded: it must evict
- Lossy: losing it costs speed, never data
- Described by **hit ratio** and **miss penalty**

</v-clicks>

<!-- Say: If losing your cache loses data, it is not a cache. It is an unreliable database. Keep that rule in mind for every pattern we look at. -->

---

# Where caches live

```mermaid
flowchart LR
  U[Client] --> C[CDN edge]
  C --> A[App in-process]
  A --> D[Distributed cache]
  D --> DB[(DB buffer pool)]
```

Left = cheaper hit, smaller scope. Right = wider scope, more latency.

<!-- Say: Client caches cost nothing but you control them only through headers. CDN edges serve everyone near them. In-process caches are nanoseconds but each server has its own copy. A distributed cache like Redis is shared at about half a millisecond. And the database buffer pool caches pages automatically. -->

---

# Cache-aside: the default

```mermaid
sequenceDiagram
  participant App
  participant Cache
  participant DB
  App->>Cache: GET key
  Cache-->>App: miss
  App->>DB: SELECT
  App->>Cache: SET key EX 300
  App->>DB: UPDATE (write)
  App->>Cache: DEL key
```

<!-- Say: On read, check the cache, fall back to the database, then populate. On write, update the database and delete the key. Delete, not set, because two writers racing on set can leave the older value behind. -->

---

# Four patterns

| Pattern | Win | Cost |
|---|---|---|
| Cache-aside | Simple, safe | Miss pays DB + SET |
| Read-through | Logic in one place | Cache needs DB access |
| Write-through | Fresh after write | Slower writes |
| Write-back | Fastest writes | Can lose acked writes |

<!-- Say: Write-back is the one that breaks the lossy rule. Use it only for data you can lose or rebuild, like view counters. Never for orders or messages. -->

---

# TTL and eviction

<v-clicks>

- **TTL** bounds staleness even when invalidation fails
- Pick TTL from business tolerance, not target hit ratio
- **LRU**: adapts fast, a cold scan can flush the hot set
- **LFU**: protects a stable hot set, slower to follow trends

</v-clicks>

<!-- Say: TTL is your safety net. Choose it by asking how stale this data may be. Eviction decides what to drop when memory is full; Redis approximates LRU and LFU by sampling keys. -->

---

# Invalidation options

1. TTL only
2. Delete on write
3. Change data capture from the DB log
4. Versioned keys: `app.3f9c2.js`, `product:42:v17`

<!-- Say: Each option catches more writers than the last. Delete on write misses writers that forget the cache. CDC catches all of them. Versioned keys avoid deletion entirely and are the standard for static assets. -->

---

# Hit ratio math

`latency = h × 0.5 ms + (1 − h) × 13 ms`

| h | Latency | DB requests/s (of 20k) |
|---|---|---|
| 0.90 | 1.75 ms | 2,000 |
| 0.95 | 1.13 ms | 1,000 |
| 0.99 | 0.63 ms | 200 |

<!-- Say: Database load is proportional to the miss ratio. Ninety to ninety-nine percent looks like nine points, but it is a ten times cut in database traffic. Always reason in misses. -->

---

# Cache outage = DB outage

At 95% hits, losing the cache multiplies DB load by `1 / 0.05 = 20×`

- Warm from a snapshot or top-key list
- Restart shards one at a time
- Plan load shedding in advance

<!-- Say: A database sized for the miss rate cannot absorb the full rate. Cold start after a restart is the same problem. Decide ahead of time how you degrade. -->

---

# Hot keys

One key, one shard, whole cluster's traffic

- Tiny in-process cache in front (TTL 1-5 s)
- Replicate key: `product:42#0` … `#7`, read one at random
- Read replicas of the shard

<!-- Say: Distributed caches spread keys, not load. If one key is hot, one shard melts. Spread that key or absorb it in process memory. -->

---

# Stampede

Key expires · 5,000 req/s · rebuild 200 ms → ~1,000 DB hits at once

<v-clicks>

- **Coalescing**: one rebuilds, others wait (`SET lock NX EX 5`)
- **Probabilistic early expiry**: someone refreshes before TTL
- **Stale-while-revalidate**: serve old, refresh in background

</v-clicks>

<!-- Say: The thundering herd happens exactly when a popular key expires. All three fixes ensure only one request does the expensive work. -->

---

# Negative caching

- Cache "not found" with a short TTL
- Stops random-ID requests from bypassing the cache
- DNS has done this since RFC 2308

<!-- Say: If you never cache misses, an attacker requesting random IDs gets a zero percent hit ratio and goes straight to your database. Combine this with rate limiting. -->

---

# Common mistakes

- Cache as source of truth
- Set on write instead of delete
- No TTL on changing data
- Caching errors as empty results
- CDN caching per-user pages without varying the key

<!-- Say: That last one is a security bug, not a performance bug. It leaks one user's page to another. -->

---

# Recap

- Cache = bounded, lossy copy close to the reader
- Cache-aside + delete-on-write + TTL is the safe default
- DB load scales with `1 − h`
- Plan for hot keys, stampedes, cold start and missing keys

<!-- Say: If you remember one formula, make it the miss ratio. If you remember one rule, make it that a cache must be safe to lose. -->

---

# Next

**Lesson 09: Traffic management and load balancing**

Practise: Lab 04 cache-aside experiment

<!-- Say: Next we look at how requests get spread across many servers in the first place: reverse proxies, load balancing algorithms and health checks. -->
