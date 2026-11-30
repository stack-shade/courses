---
title: "Caching"
slug: "13-caching"
number: 13
module: "building-blocks"
summary: "Cache layers, read and write patterns, eviction, invalidation, stampedes and CDNs."
objectives:
  - "Choose cache-aside, read-through, write-through or write-back"
  - "Estimate the effect of hit ratio on load and latency"
  - "Prevent stampedes and stale-data bugs"
prerequisites: ["09-replication", "12-load-balancing-and-traffic-management"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Scaling Memcache at Facebook (NSDI 2013)"
    url: "https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala"
  - title: "RFC 9111: HTTP Caching"
    url: "https://www.rfc-editor.org/rfc/rfc9111"
  - title: "RFC 5861: HTTP Cache-Control Extensions for Stale Content"
    url: "https://www.rfc-editor.org/rfc/rfc5861"
  - title: "Vattani, Chierichetti, Lowenstein: Optimal Probabilistic Cache Stampede Prevention (VLDB 2015)"
    url: "https://www.vldb.org/pvldb/vol8/p886-vattani.pdf"
  - title: "Redis: key eviction"
    url: "https://redis.io/docs/latest/develop/reference/eviction/"
---

## Why this matters

A product catalogue serves 50,000 reads per second at peak. Each read is a database query that takes about 10 ms and some CPU on the database. A well-sized relational primary with a few read replicas might handle 10,000 such queries per second in total (illustrative; it depends on the query). Without help, the database is five times over capacity.

Put a cache in front that answers 95% of reads. Now only 2,500 reads per second reach the database, comfortably within budget. Raise the hit ratio to 99% and it drops to 500. The cache did not make the database faster. It made the database see far less work.

That is the whole appeal of caching, and also its danger. The database is now sized for the cache being there. If the cache restarts empty, or a popular key expires and 20,000 requests miss at once, the database sees five times its capacity in an instant. And every cached value is a copy that can disagree with the source. This lesson covers how to get the load reduction while keeping those two risks, overload on a miss and stale data, under control.

## Mental model

A cache is a small, fast notebook kept next to a large, slow library. Before walking to the library, you check the notebook. If the answer is there (a **hit**), you are done in seconds. If not (a **miss**), you walk to the library, copy the answer into the notebook, and use it. The notebook has limited pages, so you rub out entries you have not used in a while (**eviction**). And if a book in the library is updated, your notebook entry is now wrong until you rub it out or it reaches its "check again" date (**invalidation** and **TTL**).

```mermaid
flowchart LR
  B["Browser cache"] --> CDN["CDN edge"]
  CDN --> RP["Reverse proxy cache"]
  RP --> APP["App with local cache"]
  APP --> DC["Distributed cache"]
  DC --> DB["Database buffer pool"]
  DB --> DISK["Disk"]
```

Real systems have a stack of notebooks. Each layer is faster and closer to the user than the one after it, and each layer only sees the misses of the layer before. A browser cache saves a network round trip entirely. A CDN edge saves a trip across the internet. An in-process cache saves a network hop inside the data centre. A distributed cache saves a database query. The database's own buffer pool saves a disk read. The questions are the same at every layer: what is the hit ratio, how stale can it be, and what happens on a miss storm.

## Hit ratio math

The **hit ratio** h is the share of reads served by the cache. The **miss ratio** is 1 − h. Two formulas explain most caching decisions.

### Load on the backing store

```text
backend reads per second = total reads per second × (1 − h)
```

| Hit ratio | Misses per 100 reads | Backend load at 50,000 reads/s |
|---|---|---|
| 80% | 20 | 10,000/s |
| 90% | 10 | 5,000/s |
| 95% | 5 | 2,500/s |
| 99% | 1 | 500/s |
| 99.9% | 0.1 | 50/s |

The important pattern: going from 90% to 99% looks like a 9-point gain, but it cuts backend load by **10×**. Each extra "nine" in hit ratio divides backend load by ten. Hit ratio is the number to watch, and small changes near the top matter a lot.

```anim
{
  "type": "bars",
  "title": "Database reads at 50,000 reads/s as hit ratio rises",
  "unit": "reads/s",
  "max": 10000,
  "frames": [
    { "bars": [{ "label": "80% hit", "value": 10000 }], "caption": "At 80% hits, 10,000 reads/s still reach the database." },
    { "bars": [{ "label": "80% hit", "value": 10000 }, { "label": "90% hit", "value": 5000 }], "caption": "At 90%, misses halve to 5,000 reads/s." },
    { "bars": [{ "label": "80% hit", "value": 10000 }, { "label": "90% hit", "value": 5000 }, { "label": "95% hit", "value": 2500 }], "caption": "At 95%, 2,500 reads/s." },
    { "bars": [{ "label": "80% hit", "value": 10000 }, { "label": "90% hit", "value": 5000 }, { "label": "95% hit", "value": 2500 }, { "label": "99% hit", "value": 500 }], "highlight": ["99% hit"], "caption": "At 99%, 500 reads/s: ten times less than at 90%." },
    { "bars": [{ "label": "80% hit", "value": 10000 }, { "label": "90% hit", "value": 5000 }, { "label": "95% hit", "value": 2500 }, { "label": "99% hit", "value": 500 }, { "label": "99.9% hit", "value": 50 }], "highlight": ["99.9% hit"], "caption": "At 99.9%, 50 reads/s: another nine, another ten times." }
  ]
}
```

Notice that each added nine shrinks the bar tenfold.

The reverse is also true. If the cache restarts and h falls from 99% to 0%, backend load rises 100×. Size your recovery plan for that moment.

### Average latency

Every read pays the cache lookup. Misses also pay the backend:

```text
average latency ≈ t_cache + (1 − h) × t_backend
```

With t_cache = 0.5 ms and t_backend = 10 ms:

- h = 0.90: 0.5 + 0.10 × 10 = **1.5 ms**
- h = 0.95: 0.5 + 0.05 × 10 = **1.0 ms**
- h = 0.99: 0.5 + 0.01 × 10 = **0.6 ms**

Averages hide the tail. With h = 0.95, one read in 20 is a miss, so the 99th-percentile request is a miss and takes at least 10.5 ms. To make p99 a cache hit you need a hit ratio above 99%. When someone says "the cache made p99 fast", check the miss ratio first.

### What drives hit ratio

Hit ratio depends on how skewed access is and how much fits in the cache. Real workloads are often heavily skewed: a small share of keys gets most reads. If the hottest 10% of products get 90% of reads, caching only that 10% gives about a 90% hit ratio. It also depends on TTL (a short TTL forces refreshes even for hot keys) and on churn (keys written often are invalidated often).

## Read and write patterns

There are four common ways to wire a cache to its source. They differ in who loads the cache and when writes reach the source.

**Cache-aside (lazy loading).** The application checks the cache; on a miss it reads the database and writes the result into the cache. On a write, the application updates the database and then **deletes** the cache key. The cache knows nothing about the database. This is the most common pattern because it is simple, works with any store, and caches only what is actually read.

**Read-through.** The cache sits in the read path and loads from the database itself on a miss, using a loader you configure. Application code is simpler and loading logic lives in one place. Many in-process cache libraries and some managed caches work this way.

**Write-through.** Writes go to the cache, which synchronously writes to the database before acknowledging. Reads after a write always hit and are fresh. The cost is write latency (two writes on the critical path) and caching data that may never be read.

**Write-back (write-behind).** Writes go to the cache and are acknowledged immediately; the cache flushes them to the database later, often in batches. This gives the lowest write latency and absorbs write bursts. The cost is durability: if the cache node fails before flushing, acknowledged writes are lost. Use it only when losing recent writes is acceptable (view counters, metrics) or when the cache itself is replicated and durable.

A fifth variant, **write-around**, writes only to the database and lets the next read populate the cache. It avoids filling the cache with data that is written once and rarely read.

```mermaid
sequenceDiagram
  participant App
  participant Cache
  participant DB
  App->>Cache: GET product:42
  Cache-->>App: miss
  App->>DB: SELECT product 42
  DB-->>App: row
  App->>Cache: SET product:42, TTL 300 s
  Note over App,DB: On update: write DB, then DELETE product:42
```

This is cache-aside. Notice the update deletes the key rather than writing the new value. The next section explains why.

## Invalidation and the stale-write race

TTL is the safety net: every entry expires after a bounded time, so any bug in invalidation heals itself within that bound. Pick the TTL from how stale the data may be. A price may tolerate 60 seconds; a stock count used for checkout may tolerate none and should be read from the database at checkout time.

On top of TTL, explicit invalidation keeps the cache close to the source. The rule "update the database, then delete the key" is standard, but it has a well-known race.

### The race in cache-aside

```mermaid
sequenceDiagram
  participant R as Reader
  participant C as Cache
  participant DB as Database
  participant W as Writer
  R->>C: GET k (miss)
  R->>DB: read k = v1
  W->>DB: write k = v2
  W->>C: DELETE k
  R->>C: SET k = v1
  Note over C: Cache holds v1 until TTL
```

Read the steps in order. The reader misses and reads v1. Before it writes v1 to the cache, a writer updates the database to v2 and deletes the key (which was not there yet). Then the reader's delayed SET puts v1 in the cache. The cache now holds stale data, and nothing will remove it until the TTL expires. The window is small, but at high read rates with GC pauses or network delays it happens.

Why "delete" and not "set the new value"? If two writers each update the database and then SET the cache, their cache writes can arrive in the opposite order from their database writes, leaving the older value cached. A delete is order-independent: whichever arrives last, the key is gone.

### Fixes for the stale-write race

- **Short TTL as a bound.** Accept the race and limit its damage to the TTL. Often enough.
- **Leases.** The Facebook memcache paper describes this. On a miss, the cache hands the reader a lease token. A delete invalidates outstanding leases. When the reader tries to SET with an invalidated token, the cache rejects it. The stale value never lands.
- **Versioned writes.** Store a version (a row version or update timestamp from the database) with each cached value, and only allow a SET if its version is newer than what is cached, using an atomic compare in the cache. This also needs the delete to leave a short-lived "tombstone" with the new version, or the race returns.
- **Delayed double delete.** Delete after the write, then delete again a short time later (for example 1 s). Cheap and crude: it narrows the window without closing it.
- **Invalidate from the change log.** Use change data capture (CDC) from the database's replication log to drive deletes. Invalidation then follows the database's true commit order and also catches writes made by other services or scripts that forget to delete.

Replication lag adds a second race: if the reader fills the cache from a lagging replica, it can cache an old value after the delete. Fill from the primary for keys that were just written, or delay the delete until replicas catch up. Lesson 9 covered replication lag in detail.

## Eviction

A cache has finite memory. When it is full, an **eviction policy** chooses what to drop.

- **LRU (least recently used)** drops the entry unused for longest. Good default for recency-driven workloads. A single large scan can flush hot entries.
- **LFU (least frequently used)** drops the entry used least often. Resists scans, but needs aging so yesterday's hot keys do not stay forever.
- **TTL-based** drops entries closest to expiry.
- **Admission policies** such as TinyLFU decide whether a new item is worth caching at all, by comparing its estimated frequency with the victim's. In-process libraries like Caffeine use a variant (W-TinyLFU) and achieve high hit ratios on skewed workloads.

```anim
{
  "type": "array",
  "title": "An LRU cache with four slots",
  "frames": [
    { "values": ["A", "B", "C", "D"], "pointers": { "LRU": 0 }, "caption": "Reads of A, B, C and D fill the cache; the left end is least recently used." },
    { "values": ["B", "C", "D", "A"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read A: a hit, so A moves to the most recent end." },
    { "values": ["C", "D", "A", "E"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read E: a miss with the cache full, so B is evicted." },
    { "values": ["D", "A", "E", "C"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read C: a hit, so C moves to the most recent end." },
    { "values": ["A", "E", "C", "F"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read F: a miss, so D, now least recent, is evicted." },
    { "values": ["S1", "S2", "S3", "S4"], "highlight": [0, 1, 2, 3], "caption": "A scan reads four one-off keys and evicts every hot entry." }
  ]
}
```

Notice the last step: four one-off reads flush every hot key.

Redis does not track exact LRU order. It samples a few keys and evicts the best candidate among them, which approximates LRU or LFU cheaply. Its `maxmemory-policy` setting chooses between `noeviction`, `allkeys-lru`, `allkeys-lfu`, `volatile-*` variants that only evict keys with a TTL, and others. With `noeviction`, a full cache rejects writes, which surprises teams who expected it to behave like a cache.

## Stampedes and hot keys

A **cache stampede** (also called a thundering herd or dog-pile) happens when a popular key is missing and many requests miss at once, all recomputing the same value.

Numbers make the danger clear. A home-page fragment is read 20,000 times per second. Rebuilding it takes a 200 ms database query. When it expires, every request in the next 200 ms misses: 20,000 × 0.2 = **4,000 identical queries** hit the database before the first one finishes and refills the cache. If those queries slow the database, rebuilding takes longer and even more requests pile in.

Defences, from simplest:

- **Request coalescing (single-flight).** Within one process, only the first miss for a key calls the database; others wait for its result. With 100 app instances, the 4,000 queries become at most 100.
- **A distributed lock or lease.** The first miss across the fleet takes a short lock (`SET lock:k NX PX 5000`) and rebuilds; others wait briefly and retry the cache, or serve a stale copy. The memcache leases above also do this: the cache hands out one lease per key per few seconds.
- **Serve stale while revalidating.** Keep the old value past its soft expiry. One request refreshes it in the background; everyone else gets the slightly old copy. HTTP has this built in with `stale-while-revalidate` (RFC 5861).
- **Probabilistic early expiration.** Each reader recomputes early with a probability that rises as expiry approaches. The XFetch algorithm (Vattani et al.) recomputes when `now − delta × beta × ln(random()) ≥ expiry`, where delta is the time the recompute takes and beta is usually 1. Because `ln(random())` is negative, the term pushes some readers to refresh slightly before expiry, and usually exactly one does.
- **TTL jitter.** If you load 1 million keys at once with the same TTL, they all expire together. Add ±10% random jitter to spread expirations.

A **hot key** is a single key so popular it overloads the one cache node that holds it, even with a perfect hit ratio. Fix it with a small in-process cache (an L1) in front of the distributed cache for the hottest keys, or by replicating the key under several names (`k#1` … `k#8`) and reading a random copy.

## CDNs and HTTP caching

A content delivery network is a cache run at hundreds of locations near users. It is the most effective cache for static assets and public content, because a hit saves the whole trip to your origin.

HTTP caching is controlled by response headers defined in RFC 9111:

- `Cache-Control: max-age=300` lets browsers and shared caches reuse the response for 300 s.
- `s-maxage` overrides `max-age` for shared caches like CDNs only.
- `private` forbids shared caches from storing it (use for per-user responses).
- `no-store` forbids storing at all.
- `ETag` plus `If-None-Match` lets a cache revalidate cheaply: the origin replies `304 Not Modified` without a body.
- `stale-while-revalidate=60` lets caches serve a stale copy for up to 60 s while refreshing.

Two habits make CDNs safe. First, use **immutable, versioned URLs** for assets (`app.3f9a2c.js` with a year-long `max-age`); a new release changes the URL, so you never need to purge. Second, keep the **cache key** tight: if the CDN includes every query parameter or cookie in its key, hit ratio collapses. And never let a CDN cache a response that depends on a user's cookie unless the cookie is in the key; caching a logged-in page as public is a classic data leak.

## Worked example

A product page service serves 40,000 reads/s at peak and 400 writes/s (price and stock updates). Assumptions (illustrative): database query 8 ms; distributed cache lookup 0.6 ms; the database can safely serve 4,000 reads/s; 2 million products, 3 KB each cached; the hottest 200,000 products receive 95% of reads.

**Step 1: required hit ratio.** The database can take 4,000 of 40,000 reads, so the miss ratio must be at most 10%. Target h ≥ 0.90, and design for 0.97 to leave headroom.

**Step 2: cache size.** Caching only the hot 200,000 products: 200,000 × 3 KB = 600 MB, giving about 95%. Caching all 2 million: 6 GB, giving close to 100% for reads, minus invalidations. 6 GB plus overhead fits easily on a small cluster, so cache everything that is read and let LRU drop the cold tail.

**Step 3: invalidation churn.** 400 writes/s each delete one key. Each delete causes one future miss on that key, so up to 400 extra misses per second. At h ≈ 0.98 from capacity alone, the invalidation misses add 400 / 40,000 = 1%, so the expected hit ratio is about 97%.

**Step 4: load and latency.** Database reads: 40,000 × 0.03 = 1,200/s, well under 4,000. Average latency: 0.6 + 0.03 × 8 = **0.84 ms**. The p99 is still a miss (3% > 1%), so p99 is about 8.6 ms; fine for this page.

**Step 5: cold start.** If the cache restarts empty, all 40,000 reads/s go to the database, 10× its limit. Mitigations: replicate the cache so one node loss does not empty it; warm it from a key list before sending traffic; and cap concurrent database queries in the app (a semaphore of, say, 200) so excess requests get a fast error or a stale copy instead of crushing the database.

**Step 6: stampede.** The home page lists 50 featured products, each read 5,000 times per second. Use single-flight per instance plus soft TTL with stale-while-revalidate for these keys.

**Step 7: staleness.** Product descriptions: TTL 10 minutes plus delete on write. Price: delete on write plus CDC-driven invalidation to catch writes from the pricing batch job, TTL 60 s as the safety net. Stock at checkout: read from the database, never from cache.

```anim
{
  "type": "table",
  "title": "Product page cache, step by step",
  "columns": ["quantity", "calculation", "result"],
  "frames": [
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"]], "highlightRows": [0], "caption": "The database can take 4,000 of 40,000 reads, so h must be at least 0.90." },
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"], ["cache size", "2,000,000 × 3 KB", "6 GB"]], "highlightRows": [1], "caption": "Caching every product needs 6 GB plus overhead." },
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"], ["cache size", "2,000,000 × 3 KB", "6 GB"], ["invalidation misses", "400 / 40,000", "1%"]], "highlightRows": [2], "caption": "400 deletes per second add 1% misses, so h is about 97%." },
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"], ["cache size", "2,000,000 × 3 KB", "6 GB"], ["invalidation misses", "400 / 40,000", "1%"], ["database reads", "40,000 × 0.03", "1,200/s"]], "highlightRows": [3], "caption": "Database reads fall to 1,200/s, well under 4,000." },
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"], ["cache size", "2,000,000 × 3 KB", "6 GB"], ["invalidation misses", "400 / 40,000", "1%"], ["database reads", "40,000 × 0.03", "1,200/s"], ["average latency", "0.6 + 0.03 × 8", "0.84 ms"]], "highlightRows": [4], "caption": "Average latency is 0.84 ms." },
    { "rows": [["max miss ratio", "4,000 / 40,000", "10%"], ["cache size", "2,000,000 × 3 KB", "6 GB"], ["invalidation misses", "400 / 40,000", "1%"], ["database reads", "40,000 × 0.03", "1,200/s"], ["average latency", "0.6 + 0.03 × 8", "0.84 ms"], ["cold start load", "40,000 × 1.0", "40,000/s"]], "highlightRows": [5], "caption": "An empty cache sends 40,000 reads/s, ten times the safe limit." }
  ]
}
```

Notice that the last row shows what an empty cache costs.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Cache-aside | Simple, caches only what is read | Stale-write race, first-read miss | Default for read-heavy data |
| Read-through | Loading logic in one place | Cache must know the source | In-process caches, uniform loaders |
| Write-through | Fresh reads after writes | Slower writes, caches unread data | Read-after-write matters, moderate writes |
| Write-back | Fast writes, absorbs bursts | Acknowledged writes can be lost | Counters, metrics, loss-tolerant data |
| Long TTL | High hit ratio | Longer staleness | Rarely changing data |
| CDC invalidation | Follows true commit order | Pipeline to build and run | Many writers, strict freshness |

Failure modes:

- **Cold cache after restart or failover.** Backend load jumps by 1 / (1 − h). Replicate, warm up, and cap backend concurrency.
- **Stampede on a hot key.** Thousands of identical recomputations. Coalesce, lock or serve stale.
- **Stale data that never heals.** Entries without TTL plus a missed invalidation. Always set a TTL.
- **Cache as hidden source of truth.** Write-back or long-lived data that exists only in the cache. Treat a cache as disposable unless it is designed as a store.
- **Caching errors or empty results forever.** A transient "not found" cached for an hour hides a fixed record. Cache negative results with a much shorter TTL.

## Common mistakes

- Setting the new value in the cache on write: concurrent writers can leave the older value cached. Delete the key and let the next read fill it.
- No TTL "because we invalidate on write": one missed invalidation path lives forever. Always set a TTL as a bound.
- Sizing the database for cached load only: a cold cache sends 10–100× load. Plan warm-up and backend concurrency limits.
- Reporting average latency: the tail is made of misses. Track hit ratio and p99 together.
- Caching per-user responses at a shared layer: users see each other's data. Use `private` or include the user in the cache key.
- Same TTL on keys loaded together: they expire together. Add jitter.

## In an interview

Caching comes up whenever reads dominate. Interviewers listen for whether you treat it as a calculated trade, not a reflex.

A strong answer states what is cached and at which layer, the pattern (usually cache-aside with delete on write), the TTL and why, the expected hit ratio and resulting backend load, how stampedes are prevented, and what happens when the cache is empty.

Likely follow-ups:

- **"How do you keep the cache consistent with the database?"** You cannot make it perfectly consistent cheaply. Delete on write, bound staleness with TTL, close the stale-write race with leases or versions, and read critical values from the source.
- **"What if the cache goes down?"** Hit ratio goes to zero and backend load multiplies. Replicate the cache, limit backend concurrency, serve stale or degraded responses, and warm up on recovery.
- **"A celebrity's profile is read a million times per second. Now what?"** That is a hot key. Add an in-process L1 cache with a short TTL, replicate the key across nodes, and coalesce misses.

## Practice

1. Reads are 30,000/s. The database can serve 1,500/s. What hit ratio do you need, and what happens to database load if hit ratio drops from that value to 90%?

> [!TIP]
> **Answer:** Misses must be at most 1,500 / 30,000 = 5%, so h ≥ 95%. At 90%, misses are 3,000/s, twice what the database can serve.

2. A key is read 8,000 times per second and takes 250 ms to rebuild. With no protection, about how many rebuilds start when it expires? With single-flight on 40 app instances?

> [!TIP]
> **Answer:** About 8,000 × 0.25 = 2,000 rebuilds. With per-instance single-flight, at most 40, one per instance. A shared lease or stale-while-revalidate reduces it to about one.

3. With t_cache = 1 ms and t_backend = 20 ms, compare average latency at h = 0.9 and h = 0.99. What is p99 in each case?

> [!TIP]
> **Answer:** 1 + 0.1 × 20 = 3 ms and 1 + 0.01 × 20 = 1.2 ms. At h = 0.9 the p99 request is a miss, about 21 ms. At h = 0.99, misses are exactly 1%, so p99 sits on the boundary; you need h above 0.99 to make p99 a hit reliably.

## Recap

- Backend load = reads × (1 − h); each extra nine of hit ratio divides it by ten.
- Average latency ≈ t_cache + (1 − h) × t_backend, but p99 is a miss unless h > 99%.
- Cache-aside with delete-on-write is the default; write-back trades durability for speed.
- The stale-write race lets a slow reader cache an old value after a delete; bound it with TTL, close it with leases or versions.
- Stampedes multiply rebuilds by rate × rebuild time; coalesce, lock, serve stale or expire early.
- Eviction policies trade recency against frequency; check what your cache does when full.
- A cache your database depends on is a capacity dependency: plan for it being empty.

## Further reading

- [Scaling Memcache at Facebook (NSDI 2013)](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala): one company's account of leases, stampede control and invalidation from the commit log.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111): the standard for Cache-Control, freshness and validation.
- [RFC 5861: stale-while-revalidate and stale-if-error](https://www.rfc-editor.org/rfc/rfc5861): serving stale content safely.
- [Optimal Probabilistic Cache Stampede Prevention (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf): the XFetch algorithm and its analysis.
- [Redis key eviction](https://redis.io/docs/latest/develop/reference/eviction/): eviction policies and approximate LRU and LFU in a widely used cache.
