---
title: "Caching"
slug: 08-caching
order: 8
stage: B
module: building-blocks
summary: "Decide where to cache, pick a read/write pattern, and calculate how hit ratio changes latency and database load, including how to survive hot keys and stampedes."
level: intermediate
estimatedMinutes: 50
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 07-storage-engine-internals]
objectives:
  - "Explain the cache layers between a user and a database and what each one is good at"
  - "Compare cache-aside, read-through, write-through and write-back by consistency, latency and failure behaviour"
  - "Calculate effective latency and database load from a hit ratio"
  - "Diagnose hot keys and cache stampedes and choose a mitigation"
  - "Design TTL, eviction and invalidation rules for a concrete read path"
tags: [caching, latency, performance, consistency]
related:
  - ../labs/04-cache-aside-experiment.md
  - ../case-studies/01-url-shortener.md
  - ../case-studies/05-news-feed.md
  - ../case-studies/09-search-autocomplete.md
slides: ../slides/08-caching.md
video: null
lastReviewed: 2026-11-29
---

# Caching

## Why this matters

Picture a product page on a busy online shop. Each view runs four database queries: the product row, the price, stock level, and the top reviews. Together they take about 12 ms on a healthy database. At 500 views per second that is 2,000 queries per second, which a single primary handles fine. Then a creator with ten million followers posts a link, traffic jumps to 20,000 views per second for one product, and the database CPU pins at 100%. Every page on the site, not only the popular one, slows down because they all share the same database.

Nothing about that product changed. The database was asked the same question 20,000 times a second and computed the same answer 20,000 times. A cache removes that waste: it stores a recently computed answer somewhere cheaper and faster, and serves repeat questions from there. Caching is the most common first move when a read path gets slow, and it is also one of the most common sources of subtle bugs, because every cache is a second copy of the truth that can drift from the first.

## Mental model

Think of a cache as a sticky note on your monitor. The full answer lives in a filing cabinet across the room (the database). Walking there is slow, so you copy the answers you need often onto sticky notes. The monitor only has room for so many notes (capacity), so you throw away the ones you have not looked at in a while (eviction). Some notes go stale when someone updates the file, so you write an expiry time on each note (TTL) or someone tells you to tear it off (invalidation).

Precisely: **a cache is a bounded, usually lossy store that holds copies of data whose source of truth lives elsewhere, placed closer to the consumer so that repeated reads are cheaper.** "Bounded" means it must evict. "Lossy" means losing it must not lose data, only speed. If losing your cache loses data, you do not have a cache, you have an unreliable database.

Two numbers describe any cache: the **hit ratio** `h` (fraction of reads served from it) and the **miss penalty** (extra cost of fetching from the source and populating the cache).

## How it works

### Where caches live

A single request can pass through five or more caches. Each sits at a different distance from the user and has a different scope.

```mermaid
flowchart LR
  U[Browser / app cache] --> C[CDN edge cache]
  C --> LB[Load balancer]
  LB --> A[App server in-process cache]
  A --> D[Distributed cache cluster]
  D --> DB[(Database buffer pool)]
  DB --> Disk[(Disk)]
```

Notice that each hop to the right serves more users per copy but costs more latency to reach, so the cheapest hit is the one furthest left.

| Layer | Typical hit latency | Scope | Good for | Invalidation control |
|---|---|---|---|---|
| Client (browser, mobile) | ~0 ms (no network) | One user | Static assets, user's own data | Weak: you can only set headers and wait |
| CDN edge | 5-30 ms | Everyone near one edge | Images, video, public pages, public API responses | Purge APIs, TTL, versioned URLs |
| In-process (app memory) | ~100 ns-1 µs | One server process | Config, feature flags, tiny hot sets | Per process; hard to keep N copies in sync |
| Distributed (Redis, Memcached) | 0.2-1 ms in-datacenter | All app servers | Sessions, computed views, query results | Explicit delete, TTL |
| DB buffer pool | ~µs once query reaches DB | One DB node | Hot pages and index nodes | Automatic, managed by the engine |

The database buffer pool from Lesson 07 is a cache too, but every query still pays connection, parsing and planning costs; application caches skip them.

### Read and write patterns

**Cache-aside (lazy loading).** The application owns the logic. On read: check the cache; on a miss, read the database and write the result into the cache. On write: update the database, then delete the cache key.

```mermaid
sequenceDiagram
  participant App
  participant Cache
  participant DB
  App->>Cache: GET product:42
  Cache-->>App: miss
  App->>DB: SELECT ... WHERE id=42
  DB-->>App: row
  App->>Cache: SET product:42 row EX 300
  Note over App,DB: Write path
  App->>DB: UPDATE product 42
  App->>Cache: DEL product:42
```

Notice that the write path deletes rather than updates the key, so the next reader repopulates from the database.

Deleting is safer than setting on write. If two writers race and each sets the cache after its own update, the cache can end up holding the older value permanently (until TTL). Deleting leaves at most a short window where a slow reader can write back a stale value; a TTL bounds that window.

**Read-through.** The cache itself loads from the database on a miss, through a loader you configure. The application only talks to the cache. Logic is centralized, but the cache layer now needs database access and knowledge of your schema.

**Write-through.** Every write goes to the cache, and the cache synchronously writes to the database before acknowledging. Reads after writes are fresh, at the cost of write latency (two writes on the critical path) and of caching data nobody may read.

**Write-back (write-behind).** Writes go to the cache and are acknowledged immediately; the cache flushes to the database later, often in batches. Write latency is excellent and the database sees fewer, larger writes. The cost is durability: if the cache node dies before flushing, acknowledged writes are lost. Use it only for data you can afford to lose or rebuild, such as view counters.

### TTL and eviction

A **TTL** (time to live) bounds staleness: a key set with a 300 s TTL is at most 300 s stale even if every invalidation fails. Choose TTL from the business tolerance for staleness, not from the hit ratio you want. A price shown for 5 minutes after a change may be acceptable; an account balance is not.

**Eviction** decides what to drop when memory is full:

- **LRU** (least recently used) drops the key untouched for the longest time. It adapts quickly to shifting popularity but a single scan of cold keys can flush the hot set.
- **LFU** (least frequently used) drops the key with the fewest accesses, usually with decay so old popularity fades. It protects a stable hot set against scans but reacts slower to new trends.
- Redis approximates both by sampling a handful of keys and evicting the best candidate among them, which avoids the memory cost of exact bookkeeping.

### Invalidation

Invalidation is the step that keeps the copy honest. Common approaches, from simplest to strongest:

1. **TTL only.** Accept up to TTL seconds of staleness. Simple and robust.
2. **Delete on write.** The service that writes the database deletes the key. Fails if another service writes the table without knowing about the cache.
3. **Change data capture.** A process tails the database's replication log and deletes keys for every changed row. Catches every writer, at the cost of another pipeline.
4. **Versioned keys.** Put a version in the key (`product:42:v17`) or in the URL (`app.3f9c2.js`). New data gets a new key, so nothing needs deleting. This is the standard approach for CDN-served assets.

### Hot keys

A **hot key** is one key that receives a large share of traffic, like the viral product. In a distributed cache, each key lives on one shard, so one shard takes the load of the whole cluster. Mitigations: an in-process cache in front of the distributed cache for the few hottest keys (with a short TTL, such as 1-5 s); replicating the key under several names (`product:42#0` to `product:42#7`) and reading a random one; or using read replicas of the cache shard.

### Stampedes (thundering herd)

When a popular key expires, every concurrent request misses at once and all of them query the database. If the key takes 200 ms to rebuild and gets 5,000 requests per second, about 1,000 requests pile onto the database in that window. Mitigations:

- **Request coalescing (single-flight).** Only the first miss rebuilds; others wait for its result. Within one process this is a lock per key; across a fleet, a short-lived lock key in the cache (`SET lock:product:42 NX EX 5`).
- **Probabilistic early expiration.** Each reader, before expiry, recomputes with a small probability that rises as expiry approaches. One request usually refreshes the value early, so the key never fully expires under load. The XFetch algorithm (Vattani et al., 2015) gives a formula for this.
- **Serve stale while revalidating.** Keep the expired value and return it while one background job refreshes. HTTP standardizes this as `stale-while-revalidate` (RFC 5861).

### Negative caching

If a lookup finds nothing (user 999 does not exist), cache the "not found" result with a short TTL. Otherwise every request for a missing key goes to the database, and an attacker can bypass your cache entirely by requesting random IDs. DNS resolvers do this for NXDOMAIN answers (RFC 2308).

## Worked example

A product-detail service has these measured numbers:

- Peak reads: 20,000 requests/s.
- Database read latency (four queries combined): 12 ms.
- Distributed cache GET latency: 0.5 ms.
- Each database node comfortably serves about 5,000 read queries/s. Each request that reaches the database costs 4 queries.

**Step 1: database load without a cache.** 20,000 requests/s × 4 queries = 80,000 queries/s. At 5,000 queries/s per node that is 16 database nodes just for this page.

**Step 2: effective latency with a cache.** On a hit we pay 0.5 ms. On a miss we pay the cache check, the database, and a cache SET: about 0.5 + 12 + 0.5 = 13 ms.

`effective latency = h × 0.5 ms + (1 − h) × 13 ms`

| Hit ratio h | Effective latency | Requests/s reaching DB | DB queries/s |
|---|---|---|---|
| 0.80 | 0.4 + 2.6 = 3.0 ms | 4,000 | 16,000 |
| 0.90 | 0.45 + 1.3 = 1.75 ms | 2,000 | 8,000 |
| 0.95 | 0.475 + 0.65 = 1.13 ms | 1,000 | 4,000 |
| 0.99 | 0.495 + 0.13 = 0.63 ms | 200 | 800 |

**Step 3: read the table.** Going from 90% to 99% hit ratio looks like a 9-point improvement but cuts database load by 10× (2,000 to 200 requests/s). Database load is proportional to the **miss ratio** `1 − h`, so always reason about misses. At 95% hits, 4,000 queries/s fits on one node; at 80% you need four. A team that says "we have a 95% hit ratio" is also saying "5% of traffic, 1,000 requests/s, hits the database", and should check that the database can take that if the hit ratio dips.

**Step 4: size the cache.** The catalog has 2,000,000 products; each cached product view is about 4 KB serialized. Caching everything needs 2,000,000 × 4 KB = 8 GB, plus roughly 50% overhead for keys and allocator fragmentation, so about 12 GB. If access follows a skewed distribution where 20% of products receive 90% of views, caching the top 400,000 products (about 2.4 GB with overhead) reaches roughly a 90% hit ratio. Whether the extra 9.6 GB is worth the last points of hit ratio depends on the table above: the jump from 0.90 to 0.99 removes 7,200 DB queries/s, which is probably worth more than 10 GB of RAM.

**Step 5: the cold start.** After a cache cluster restart, `h` is near 0 for a few minutes. The database must absorb 80,000 queries/s or the site falls over. Plans: warm the cache from a snapshot or a list of top keys before taking traffic, restart shards one at a time, or rate-limit misses with coalescing.

## Trade-offs and failure modes

| Pattern | Read latency | Write latency | Staleness risk | Data loss risk | Best fit |
|---|---|---|---|---|---|
| Cache-aside | Miss pays DB + SET | DB write + DEL | Short window on races, bounded by TTL | None | General default for read-heavy data |
| Read-through | Same as cache-aside | Depends on write pattern | Same | None | Teams that want caching logic in one library or service |
| Write-through | Hits after writes | Higher (cache + DB) | Low | None | Read-after-write paths, small hot data sets |
| Write-back | Hits after writes | Lowest | Low in cache, high in DB | Yes, unflushed writes | Counters, metrics, rebuildable aggregates |

Failure modes to plan for:

- **Cache outage turns into database outage.** If the database is sized for the miss rate, losing the cache multiplies its load by `1 / (1 − h)`: 20× at 95%. Decide in advance whether you shed load or degrade.
- **Stale data after a missed invalidation.** Some writer forgot to delete the key. TTL is your safety net; never set "no expiry" on data that changes.
- **Inconsistent in-process caches.** Ten servers each cache a feature flag for 60 s; after a change, users see different behaviour for up to a minute depending on which server they hit.
- **Caching errors.** A database timeout returned as an empty result and cached for an hour looks like data loss to users.

## Common mistakes

- Treating the cache as the source of truth (write-back without accepting loss, or no database copy at all).
- Updating the cache on write instead of deleting it, which allows races to leave old values in place.
- Picking a TTL to hit a target hit ratio rather than from how stale the data may be.
- Forgetting negative caching, so missing IDs bypass the cache.
- Measuring only average latency; misses dominate the p99.
- Caching per-user responses at a CDN without varying the cache key on the user, which leaks one user's data to another.
- No plan for cold start or a full cache outage.

## Try it

Run [Lab 04: cache-aside experiment](../labs/04-cache-aside-experiment.md). It uses Python and SQLite to measure latency with and without a cache, then varies TTL and key skew.

Before you start, predict: with 1,000 keys accessed uniformly, what hit ratio does a 100-key cache reach? (About 10%.) Then switch to a skewed distribution and compare. Finally, expire every key at once, count database calls in the next second, add a per-key lock and count again.

## Knowledge check

1. A service reports a 98% cache hit ratio at 50,000 requests/s. How many requests per second reach the database, and how many would reach it if the cache failed?

<details><summary>Answer</summary>

Miss ratio is 2%, so 0.02 × 50,000 = 1,000 requests/s reach the database. If the cache fails, all 50,000 requests/s do, a 50× increase. The database is almost certainly not sized for that, so the design needs load shedding, a warm standby cache, or a degraded mode.
</details>

2. Why does cache-aside delete the key on write instead of setting the new value?

<details><summary>Answer</summary>

Two concurrent writers can update the database in one order and the cache in the opposite order, leaving the older value in the cache until TTL expires. Deleting means the next reader loads whatever the database currently holds. A small race remains (a slow reader can write back a value it read before the update), which is why a TTL still matters.
</details>

3. When is write-back caching acceptable, and when is it not?

<details><summary>Answer</summary>

It is acceptable when losing the most recent unflushed writes is tolerable or the data can be rebuilt, such as approximate view counters or metrics. It is not acceptable for anything a user was told was saved: orders, payments, messages. The cache acknowledges before the durable store has the data.
</details>

4. A popular key with a 60 s TTL takes 300 ms to recompute and receives 3,000 requests/s. Describe what happens at expiry and two ways to prevent it.

<details><summary>Answer</summary>

In the 300 ms rebuild window roughly 900 requests miss and each recomputes, hammering the database (a stampede). Prevent it with request coalescing (a lock so only one request rebuilds while the rest wait or get the stale value) or probabilistic early expiration (some request refreshes before the TTL actually expires). Serving stale while revalidating also works.
</details>

5. An attacker requests `/users/<random-uuid>` at 10,000 requests/s. Your cache hit ratio drops to near zero. What is missing?

<details><summary>Answer</summary>

Negative caching, plus rate limiting. Without caching "not found" results, every request for a missing ID reaches the database. Cache the miss with a short TTL (for example 30-60 s) and rate-limit per client so random keys cannot be used to bypass the cache.
</details>

## Summary

- A cache is a bounded, lossy copy placed closer to the reader; losing it should cost speed, never data.
- Caches exist at the client, CDN, application process, distributed tier and database buffer pool, each with different scope and invalidation control.
- Cache-aside with delete-on-write and a TTL is the safe default; write-through trades write latency for fresh reads, and write-back trades durability for write speed.
- Database load scales with the miss ratio `1 − h`; moving from 90% to 99% hits cuts misses by 10×.
- Hot keys, stampedes and missing negative caching are the classic ways caches fail under load; coalescing, early expiry and stale-while-revalidate are the fixes.

## Further reading

- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) — the authoritative rules for `Cache-Control`, freshness and validation used by browsers and CDNs.
- [RFC 5861: HTTP Cache-Control Extensions for Stale Content](https://www.rfc-editor.org/rfc/rfc5861) — defines `stale-while-revalidate` and `stale-if-error`.
- [RFC 2308: Negative Caching of DNS Queries](https://www.rfc-editor.org/rfc/rfc2308) — the original, well-reasoned case for caching "not found".
- [Nishtala et al., "Scaling Memcache at Facebook" (NSDI 2013)](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala) — leases for stampedes and stale sets, regional pools and cold-cluster warm-up at very large scale.
- [Vattani, Chierichetti, Lowenstein, "Optimal Probabilistic Cache Stampede Prevention" (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf) — the XFetch algorithm for early recomputation.
- [Redis documentation: key eviction](https://redis.io/docs/latest/develop/reference/eviction/) — how approximated LRU and LFU policies work in practice.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapters 3 and 11 — background on storage, derived data and keeping copies in sync.

## Next

Continue with [Lesson 09: Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md). Practise this lesson in [Lab 04: cache-aside experiment](../labs/04-cache-aside-experiment.md), and see caching decisions in context in the [news feed case study](../case-studies/05-news-feed.md).
