---
title: "Cache hit ratio and stampedes"
slug: "02-cache-hit-ratio"
number: 2
afterLesson: "13-caching"
summary: "Measure how cache size, key skew and TTL set the hit ratio, then trigger a cache stampede and fix it with request coalescing, TTL jitter and early refresh."
estimatedMinutes: 45
status: "review"
---

## Goal

A cache is only as good as its hit ratio, and a cache that is usually good can still take the database down in the few hundred milliseconds after a popular key expires. This lab makes both effects measurable. You will:

- build a table of hit ratio against cache size and key skew, and see where adding memory stops helping;
- see how TTL caps the hit ratio no matter how much memory you add;
- cause a stampede (many misses for the same key at once), watch it turn into a self-sustaining overload, and fix it three ways.

It follows [Caching](../../lessons/13-caching/index.md).

```mermaid
flowchart LR
    C["Client requests (Zipf keys)"] --> L["LRU cache with TTL"]
    L -->|hit, 1 ms| C
    L -->|miss| G{"Load already in flight?"}
    G -->|"yes, coalesce"| W["Wait for that load"]
    G -->|"no, or protection off"| D["Database query"]
    D --> L
```

The `--protection` flag controls the diamond. With `none`, every miss goes to the database, even when a query for the same key is already running.

## Setup

You need Python 3.10 or newer. The lab uses the standard library only, so there is nothing to install.

```bash
cd courses/system-design/labs/02-cache-hit-ratio
python3 cache_sim.py --help
```

How the simulator works (all numbers are illustrative defaults, change them with flags):

- Requests arrive as a Poisson process, 2,000 per second, for 60 simulated seconds. Time is simulated, so a run takes about half a second.
- Keys follow a Zipf distribution: the key with rank k is requested with probability proportional to 1/k^s. The default catalog is 100,000 keys with s = 1.0.
- The cache is an LRU of 10,000 entries. Each entry lives for a TTL of 10 s, randomized by ±10%.
- A hit costs 1 ms. A miss costs a database query of 100 ms. The database is modeled crudely: once more than 100 queries run at once, every new query slows down in proportion (`latency = db_ms × in_flight / db_capacity`). This is enough to show overload feeding on itself. It is not a model of any specific database.
- `duplicate db queries` counts queries started for a key that already had a query running. That is pure wasted work, and it is the direct measure of a stampede.

## Steps

1. **Run the default.**

   ```bash
   python3 cache_sim.py
   ```

   Expected output (real run):

   ```text
   keys=100,000 zipf=1.0 capacity=10,000 ttl=10.0s jitter=+/-10% rate=2,000/s protection=coalesce warm_start=False

   requests                   119,839
   hit ratio                    64.6%
   db queries                  41,528
   duplicate db queries             0
   coalesced misses               837
   db peak queries/s            1,138
   db peak in flight              249
   latency p50 (ms)               1.0
   latency p99 (ms)             192.0
   latency p99.9 (ms)           229.0
   ```

   A 10% cache serves about 65% of reads. The median request is a hit (1 ms), but the p99 is a miss. This is normal: with a hit ratio under 99%, your p99 latency is your miss latency. The peak of 1,138 queries per second happens in the first seconds, while the cache is still empty (a cold start).

2. **Sweep cache size and skew.**

   ```bash
   python3 cache_sim.py --sweep
   ```

   Expected output (real run, 20 simulated seconds per cell):

   ```text
   Hit ratio by cache size (rows, % of keys) and Zipf skew s (columns)
     cache size    s=0.6    s=0.8    s=1.0    s=1.2
          0.1%      0.3%     2.1%    19.9%    57.9%
          1.0%      3.9%    14.9%    49.0%    77.4%
          5.0%     11.7%    29.4%    61.9%    81.8%
         10.0%     16.3%    34.6%    63.2%    81.8%
         20.0%     16.7%    35.2%    63.2%    81.8%
         50.0%     16.7%    35.2%    63.2%    81.8%
   ```

   Read across a row: skew matters more than size. With s = 1.2, a cache holding 0.1% of keys (100 entries) beats a cache holding 50% of keys when s = 0.6. Read down a column: hit ratio stops rising around 5–10%. Past that point the misses are not capacity misses. They are first-time (cold) misses and TTL expiries, and more memory cannot remove either.

3. **Change the TTL.** Keep everything else fixed.

   ```bash
   python3 cache_sim.py --ttl 2
   python3 cache_sim.py --ttl 60
   ```

   Expected output (hit ratio line only):

   ```text
   hit ratio                    50.3%
   hit ratio                    71.3%
   ```

   A shorter TTL makes data fresher and the hit ratio lower. Now shrink the cache instead:

   ```bash
   python3 cache_sim.py --capacity 1000
   python3 cache_sim.py --capacity 1000 --ttl 600
   ```

   ```text
   hit ratio                    49.4%
   hit ratio                    49.9%
   ```

   With a small cache, LRU evicts entries long before they expire, so a longer TTL barely helps. The TTL only matters when entries survive long enough to reach it. Find out which limit binds before you tune either knob.

## Break it

The stampede experiments use a small, hot catalog: 2,000 keys that all fit in the cache, a slower 200 ms query, and `--warm-start`, which fills the cache at t = 0 the way a bulk refill after a deploy or flush might. With `--ttl-jitter 0`, every entry expires at exactly t = 10 s.

1. **Synchronized expiry without protection.**

   ```bash
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 2000 --db-ms 200 --warm-start --ttl-jitter 0 --protection none
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 2000 --db-ms 200 --warm-start --ttl-jitter 0 --protection coalesce
   ```

   Expected output (abridged, `none` first):

   ```text
   hit ratio                    91.4%
   db queries                  10,334
   duplicate db queries         2,719
   db peak queries/s            1,208
   db peak in flight              826
   latency p99 (ms)            1419.0

   hit ratio                    91.9%
   db queries                   7,710
   duplicate db queries             0
   db peak queries/s              640
   db peak in flight              258
   latency p99 (ms)             201.0
   ```

   The average hit ratio is almost the same, which is why stampedes hide in dashboards that show averages. Without coalescing, 26% of all database queries were duplicates, peak concurrency was 3× higher, and p99 latency was 7× worse. Coalescing (also called single-flight) lets the first miss load the key while later misses for the same key wait for that result.

2. **Push it into a self-sustaining overload.** Raise the request rate to 5,000 per second and watch the database per second.

   ```bash
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 5000 --db-ms 200 --warm-start --ttl-jitter 0 --protection none --duration 20 --timeline
   ```

   Expected output (abridged timeline):

   ```text
   second  db queries
        9           0
       10       2,704  ############################################################
       11       1,627  ############################################################
       12       1,195  ###########################################################
       13         927  ##############################################
       14         708  ###################################
       ...
       19         215  ##########
   ```

   Over a full 60 s run the summary shows 85,204 duplicate queries, 64,218 queries in flight at the peak and a p99 of about 124 seconds. Here is the loop: misses make the database slow, a slow database keeps keys missing for longer, and longer misses send even more duplicates. The overload sustains itself after the trigger is gone. This is a metastable failure, and it is why stampede protection belongs in the design, not in a post-incident fix. The same command with `--protection coalesce` finishes with zero duplicates and a p99 of 201 ms.

3. **Spread expiries with TTL jitter, or refresh early.**

   ```bash
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 2000 --db-ms 200 --warm-start --ttl-jitter 0 --duration 25 --timeline
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 2000 --db-ms 200 --warm-start --ttl-jitter 0.1 --duration 25 --timeline
   ```

   Expected output (abridged, seconds 9 to 12, coalescing on in both):

   ```text
   jitter 0:    9: 0     10: 640   11: 317   12: 220
   jitter 10%:  9: 202   10: 401   11: 349   12: 235
   ```

   With ±10% jitter, the refill spreads across several seconds and the peak drops by about a third. Now try probabilistic early refresh (`--protection early`, the XFetch idea from Vattani et al.). A hit close to expiry may start a refresh in the background, so the hottest keys are reloaded before anyone misses.

   ```bash
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 5000 --db-ms 200 --warm-start --ttl-jitter 0.1 --protection coalesce
   python3 cache_sim.py --keys 2000 --capacity 2000 --rate 5000 --db-ms 200 --warm-start --ttl-jitter 0.1 --protection early
   ```

   ```text
   hit ratio                    95.1%      hit ratio                    96.9%
   db peak in flight              269      db peak in flight              285
   ```

   Early refresh raises the hit ratio because hot keys rarely expire in front of a reader. It costs a few extra queries (9,476 against 9,193) for keys that got refreshed but were not needed again.

## Questions

1. In step 2, why does the s = 0.6 column stop at about 17% even with half the catalog cached?
2. Your p99 latency target is 50 ms, hits cost 1 ms and misses cost 100 ms. What hit ratio do you need, at minimum?
3. Why did the unprotected stampede in Break it 2 keep going after all keys had been reloaded once?
4. Coalescing removes duplicate queries inside one cache server. What happens with 50 application servers, each with its own local coalescing?
5. When is serving a stale value during refresh not acceptable?

## Solution notes

1. With low skew, traffic is spread thinly across many keys. In a 20 s run, most keys are requested for the first time during the run, so most misses are cold misses. The cache cannot hit on a key it has never seen. A longer run raises this ceiling somewhat. The TTL also caps it, because each key must be reloaded every 10 s.
2. The p99 is a hit only if more than 99% of requests are hits. So you need a hit ratio above 99%. At 98%, the slowest 2% are misses and the p99 is about 100 ms. This is why tail latency targets push designs toward very high hit ratios or faster misses.
3. Each slow query kept its key missing for longer, so more requests arrived and missed during each load. In the simplified model, every new query also saw a longer queue and became slower. The cycle needs no trigger once it starts. Real systems break it with coalescing, load shedding, timeouts with backoff, or by serving stale data.
4. Each server coalesces its own misses, so one hot key can still cause up to 50 concurrent queries. Fixes include a shared lock or lease in the cache tier (for example a short "I am loading this" marker with its own TTL), routing a key to one server, or refreshing hot keys from a single background job.
5. When the value guards correctness: permissions, account balances, inventory that must not oversell, or a revoked token. For those, use a short TTL plus explicit invalidation, or read from the source of truth.

Sources behind this lab: Vattani, Chierichetti and Lowenstein, [Optimal Probabilistic Cache Stampede Prevention (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p886-vattani.pdf) for XFetch; Bronson et al., [Metastable Failures in Distributed Systems (HotOS 2021)](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf) for the self-sustaining overload pattern; and Nishtala et al., [Scaling Memcache at Facebook (NSDI 2013)](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf) for leases as a stampede control in a shared cache tier.
