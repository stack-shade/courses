---
title: "Caching"
subtitle: "Less work for the database, without lying to users"
---

<!-- layout: title -->
# Caching
Hit ratios, patterns, invalidation and stampedes.

???
Caching is the most common way to scale reads. It is also a common source of stale data and sudden overload. This lesson gives you the math and the patterns to get the benefit without the bugs.

---

<!-- layout: numbers -->
# Why cache at all?
- **50,000 reads/s** at peak
- **10,000/s** the database can serve (illustrative)
- **95%** hit ratio leaves 2,500/s for the database

???
Here is the problem. Fifty thousand reads a second against a database that can serve about ten thousand. A cache that answers ninety-five percent of reads leaves two and a half thousand. The cache does not make the database faster. It makes the database see less.

---

<!-- layout: statement -->
# A cache is a notebook next to a library
Check the notebook first. Walk to the library only on a miss.

???
Hits are answered from the notebook. Misses walk to the library and copy the answer down. The notebook has limited pages, so old entries get rubbed out. And when a book changes, the notebook is wrong until you fix it.

---

<!-- layout: diagram -->
# A stack of caches
```mermaid
flowchart LR
  B["Browser"] --> CDN["CDN edge"]
  CDN --> APP["App local cache"]
  APP --> DC["Distributed cache"]
  DC --> DB["Database buffer pool"]
  DB --> D["Disk"]
```
Each layer only sees the misses of the layer before.

???
Real systems stack caches from the browser down to the database's own memory. Each layer is faster and closer than the next. The same three questions apply at every layer: what is the hit ratio, how stale can it be, and what happens on a miss storm.

---

<!-- layout: numbers -->
# Each nine divides backend load by ten
- **90%** hit: 5,000/s reach the database
- **99%** hit: 500/s
- **99.9%** hit: 50/s
- **0%** after a cold restart: 50,000/s

???
Backend load is total reads times the miss ratio. Going from ninety to ninety-nine percent looks small but cuts load ten times. The last line is the warning. If the cache restarts empty, the database gets everything at once.

---

<!-- layout: anim -->
# Watch the database load fall
```anim
{
  "type": "bars",
  "title": "Database reads at 50,000 reads/s",
  "unit": "reads/s",
  "max": 5000,
  "frames": [
    { "bars": [{ "label": "90% hit", "value": 5000 }], "caption": "90% hits: 5,000 reads/s reach the database." },
    { "bars": [{ "label": "90% hit", "value": 5000 }, { "label": "99% hit", "value": 500 }], "highlight": ["99% hit"], "caption": "99%: 500 reads/s, ten times less." },
    { "bars": [{ "label": "90% hit", "value": 5000 }, { "label": "99% hit", "value": 500 }, { "label": "99.9% hit", "value": 50 }], "highlight": ["99.9% hit"], "caption": "99.9%: 50 reads/s, ten times less again." }
  ]
}
```

???
At ninety percent hits, five thousand reads per second still reach the database. Moving to ninety-nine percent looks like a small gain, but load drops to five hundred. One more nine takes it to fifty. Run it backwards and you see the danger: an empty cache multiplies database load.

---

<!-- layout: code -->
# Latency: the average hides the tail
```text
avg ≈ t_cache + (1 − h) × t_backend
t_cache = 0.5 ms, t_backend = 10 ms

h = 0.90  → 1.5 ms
h = 0.99  → 0.6 ms
p99 is a miss unless h > 0.99
```

???
Every read pays the cache lookup, and misses also pay the backend. Averages look great. But if more than one percent of reads miss, the ninety-ninth percentile request is a miss and pays the full backend time. Track hit ratio and p99 together.

---

<!-- layout: bullets -->
# Four ways to wire a cache
- **Cache-aside**: app reads DB on miss, deletes key on write
- **Read-through**: the cache loads from the source itself
- **Write-through**: write cache and DB before acknowledging
- **Write-back**: acknowledge now, flush later, risk losing writes

???
Cache-aside is the default because it is simple and only caches what is read. Read-through moves loading into the cache. Write-through keeps reads fresh at the cost of slower writes. Write-back is fastest but can lose acknowledged writes, so use it only for loss-tolerant data.

---

<!-- layout: diagram -->
# Cache-aside on a miss
```mermaid
sequenceDiagram
  participant App
  participant Cache
  participant DB
  App->>Cache: GET product 42
  Cache-->>App: miss
  App->>DB: read product 42
  App->>Cache: SET with TTL 300 s
```
On update: write the database, then delete the key.

???
The app checks the cache, misses, reads the database and fills the cache with a TTL. On a write, it updates the database and deletes the key. Deleting, not setting, matters, because two writers setting values can land in the wrong order.

---

<!-- layout: diagram -->
# The stale-write race
```mermaid
sequenceDiagram
  participant R as Reader
  participant C as Cache
  participant DB as Database
  participant W as Writer
  R->>DB: read v1 after a miss
  W->>DB: write v2
  W->>C: DELETE key
  R->>C: SET key = v1
```
The cache now holds v1 until the TTL expires.

???
Walk through it slowly. The reader misses and reads version one. A writer updates to version two and deletes the key, which is not even there yet. Then the reader's slow SET lands, and the old value sits in the cache until the TTL. Rare, but real at high read rates.

---

<!-- layout: bullets -->
# Closing the race
- **TTL** bounds how long staleness lasts
- **Leases**: a delete voids the reader's SET token
- **Versioned SET**: only newer versions may overwrite
- **CDC invalidation** follows true commit order
- Fill from the primary right after writes

???
A TTL limits the damage. Leases, as described in the Facebook memcache paper, stop a stale SET from landing at all. Versions do the same with a compare. Driving deletes from the database's change log catches every writer. And beware of filling from a lagging replica.

---

<!-- layout: bullets -->
# Eviction when memory is full
- **LRU**: drop least recently used; scans hurt it
- **LFU**: drop least frequently used; needs aging
- **Admission** like TinyLFU: is the newcomer worth it?
- Check the full-cache policy: `noeviction` rejects writes

???
When the cache fills, something must go. LRU is the usual default but a big scan can flush hot keys. LFU resists scans. Admission policies decide whether a new key deserves a slot at all. And know your cache's setting, because some reject writes when full.

---

<!-- layout: anim -->
# LRU, one read at a time
```anim
{
  "type": "array",
  "title": "Four slots, least recent on the left",
  "frames": [
    { "values": ["A", "B", "C", "D"], "pointers": { "LRU": 0 }, "caption": "The cache is full." },
    { "values": ["B", "C", "D", "A"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read A: hit, A becomes most recent." },
    { "values": ["C", "D", "A", "E"], "pointers": { "LRU": 0 }, "highlight": [3], "caption": "Read E: miss, B is evicted." },
    { "values": ["S1", "S2", "S3", "S4"], "highlight": [0, 1, 2, 3], "caption": "A four-key scan evicts everything hot." }
  ]
}
```

???
The cache holds four keys, with the least recently used on the left. Reading A is a hit, so A moves to the right end. Reading E is a miss, and B, now the oldest, is evicted. Then a scan of four one-off keys pushes out every hot entry, which is why frequency-aware policies exist.

---

<!-- layout: numbers -->
# Anatomy of a stampede
- **20,000 reads/s** on one key
- **200 ms** to rebuild it
- **4,000** identical database queries on expiry

???
A popular key expires. Every request in the next two hundred milliseconds misses and rebuilds the same value. That is four thousand identical queries. If they slow the database, the rebuild takes longer and even more requests pile in.

---

<!-- layout: bullets -->
# Stampede defences
- **Single-flight**: one rebuild per process
- **Lock or lease**: one rebuild per fleet
- **Stale-while-revalidate**: serve old, refresh in background
- **Early expiry** (XFetch): refresh probabilistically before TTL
- **TTL jitter** so bulk-loaded keys do not expire together

???
Coalesce misses inside each process. Take a short lock or lease so only one request across the fleet rebuilds. Serve the stale value while one request refreshes it. Or refresh early with a probability that rises near expiry. And add jitter so keys loaded together do not all expire together.

---

<!-- layout: bullets -->
# CDN and HTTP caching
- `Cache-Control: max-age`, `s-maxage`, `private`, `no-store`
- `ETag` revalidation returns `304 Not Modified`
- Version asset URLs, cache them for a year
- Keep the cache key tight; never share per-user pages

???
CDNs are caches near users, controlled by standard HTTP headers. Versioned asset URLs mean you never purge; a release just changes the URL. Keep cookies and stray query parameters out of the cache key. Caching a logged-in page as public leaks one user's data to others.

---

<!-- layout: numbers -->
# Worked example: product pages
- **40,000 reads/s**, database safe at 4,000/s
- **≥ 90%** hit ratio required; about 97% expected
- **6 GB** caches all 2 million products
- **0.84 ms** average latency at 97%

???
The database can take one read in ten, so the hit ratio must be at least ninety percent. Caching every product costs about six gigabytes. Four hundred writes a second each cause a future miss, giving roughly ninety-seven percent. Then plan for the cold-start case with replication, warm-up and a cap on database concurrency.

---

<!-- layout: quiz -->
# Why delete the key on write instead of setting the new value?
- Deletes are faster than sets
- Concurrent writers' sets can land out of order and cache the older value (correct)
- Setting values is not allowed in cache-aside
- Deletes remove the need for a TTL

???
Two writers can update the database in one order and the cache in the other. With sets, the older value may win. A delete is order-independent. It does not remove the need for a TTL, because the stale-write race still exists.

---

<!-- layout: recap -->
# Recap
- Backend load = reads × (1 − h); each nine is 10×
- p99 is a miss unless h > 99%
- Cache-aside plus delete-on-write plus TTL is the default
- Close the stale-write race with leases or versions
- Stop stampedes with coalescing, leases or serving stale
- Plan for the cache being empty

???
Do the hit-ratio math first, because it sizes everything else. Use cache-aside with deletes and always set a TTL. Know the stale-write race and how to close it. And remember the database is now sized for the cache, so plan for the day it is cold. Next lesson moves work off the request path entirely, with queues and logs.
