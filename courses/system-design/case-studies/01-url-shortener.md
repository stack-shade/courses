---
title: "URL Shortener"
slug: 01-url-shortener
order: 1
summary: "Design a read-heavy service that turns long URLs into short codes and serves redirects in milliseconds, with collision-free ID generation and abuse controls."
level: beginner
estimatedMinutes: 60
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 05-api-design, 06-data-models-and-transactions, 08-caching]
tags: [url-shortener, id-generation, caching, read-heavy, redirects]
lastReviewed: 2026-11-29
---

## Problem

A marketing team pastes a 240-character tracking link into a text message and the carrier splits it across two messages. A support engineer wants to print a link on a sticker. A social app wants to show how many people clicked a link without trusting the destination site. All three need the same thing: a short, stable alias such as `https://sho.rt/aZ3kP9q` that redirects to the long URL, quickly and for years.

The service looks like a two-column table. The hard parts hide in the numbers: reads outnumber writes 100 to 1, one viral link can out-draw the rest of the system, every code must be unique across many writers, and phishers love the service.

## Requirements

### Functional requirements

1. **Shorten.** Given a long URL, return a short URL (optional per-account deduplication).
2. **Redirect.** `GET /{code}` responds with an HTTP redirect to the long URL.
3. **Custom aliases.** Paying accounts may choose a code such as `sho.rt/launch-2027` if it is free.
4. **Expiry.** A link may have an optional expiry time. After it, the redirect returns `410 Gone`.
5. **Analytics.** Owners can see click counts per day, referrer domain and country. Counts may lag by up to 5 minutes.
6. **Management.** Owners can list, disable and delete their links.

### Non-functional requirements

1. **Low redirect latency.** p99 redirect latency under 50 ms at the edge for cached links, under 150 ms for cache misses.
2. **High availability for redirects.** 99.99% monthly availability for `GET /{code}` (about 4.3 minutes of downtime per month). Link creation can be 99.9%.
3. **Durability.** A link must never change target or vanish before expiry; printed stickers depend on it.
4. **Uniqueness.** No two live links share a code.
5. **Non-guessability (soft).** Codes should not be trivially enumerable, so that private links are not easy to scrape.
6. **Scalability.** Handle 10x growth without a data-model redesign.

### Out of scope

Link previews, QR codes, A/B destination splitting and team permissions.

## Assumptions and estimates

All units are decimal (1 GB = 10^9 bytes). The arithmetic follows the approach in [Back-of-the-envelope estimation](../lessons/03-back-of-the-envelope-estimation.md).

### Numbered assumptions

1. 100 million new short links per month.
2. Read to write ratio of 100:1 (each link is clicked 100 times on average over its life, most of it in the first week).
3. Peak traffic is 5 times the daily average (campaign launches, timezone overlap).
4. One stored record (code, long URL, owner, timestamps, flags, index overhead) averages 500 bytes. Long URLs average 200 bytes; the rest is metadata and storage-engine overhead.
5. Links are kept for 5 years by default.
6. The database keeps 3 replicas of every record.
7. A redirect response (status line, `Location` header, a few other headers) is about 500 bytes on the wire.
8. 20% of links receive 80% of clicks (a Pareto distribution), and most clicks happen within 30 days of creation.

### Write and read rates

- Writes per day: `100,000,000 links/month ÷ 30 days = 3,333,333 links/day`.
- Average write QPS: `3,333,333 ÷ 86,400 s = 38.6 writes/s`.
- Peak write QPS: `38.6 × 5 = 193 writes/s`.
- Average read QPS: `38.6 × 100 = 3,858 redirects/s`.
- Peak read QPS: `3,858 × 5 = 19,290 redirects/s`.

One relational primary absorbs 193 inserts per second easily. Reads at nearly 20,000 per second are where design effort goes, and most should never reach the database.

### Storage

- Links over 5 years: `100,000,000 × 12 months × 5 years = 6,000,000,000 links`.
- Raw size: `6 × 10^9 × 500 bytes = 3 × 10^12 bytes = 3 TB`.
- With 3 replicas: `3 TB × 3 = 9 TB`.

Nine terabytes fits in a small cluster. Storage is not the hard part.

### Key space

A 7-character code over the 62-symbol alphabet `[0-9a-zA-Z]` gives `62^7 = 3,521,614,606,208` codes, about 3.5 trillion. Six billion links use `6 × 10^9 ÷ 3.52 × 10^12 = 0.17%` of the space. Six characters would give `62^6 = 56.8 billion` codes, enough for 5 years but with less headroom for 10x growth and with denser occupancy, which makes random guessing more effective. Seven characters is the choice.

### Bandwidth

- Redirect egress average: `3,858 req/s × 500 bytes = 1.93 MB/s ≈ 15.4 Mbit/s`.
- Redirect egress peak: `19,290 × 500 bytes = 9.6 MB/s ≈ 77 Mbit/s`.
- Ingress for creation: `193 req/s × 1 KB request ≈ 0.19 MB/s` at peak.

Bandwidth is negligible; request rate and tail latency are the constraints.

### Cache size

Clicks concentrate on recent and popular links. Cache 20% of the links created in the last 30 days: `100,000,000 × 0.2 × 500 bytes = 10 GB`. Even doubled for overhead, 20 GB fits in the RAM of one cache node; we run a small cluster for availability, not capacity.

## API

The API follows the conventions from [API design](../lessons/05-api-design.md): JSON bodies, bearer-token authentication for management endpoints, and idempotency keys on creation.

### Create a short link

```http
POST /v1/links
Authorization: Bearer <token>
Idempotency-Key: 6f1c2a9e-3b7d-4c55-9a10-2e8f0b7d4411
Content-Type: application/json

{
  "longUrl": "https://shop.example.com/sale/winter?utm_source=sms&utm_campaign=w27",
  "customAlias": null,
  "expiresAt": "2027-03-01T00:00:00Z"
}
```

```http
HTTP/1.1 201 Created
Content-Type: application/json

{
  "code": "aZ3kP9q",
  "shortUrl": "https://sho.rt/aZ3kP9q",
  "longUrl": "https://shop.example.com/sale/winter?utm_source=sms&utm_campaign=w27",
  "createdAt": "2026-11-29T10:15:02Z",
  "expiresAt": "2027-03-01T00:00:00Z"
}
```

Errors: `400` for a malformed or disallowed URL, `409 Conflict` when a custom alias is taken, `422` when the destination is on a blocklist, `429` when the account exceeds its creation quota. A retry with the same `Idempotency-Key` returns the original `201` body instead of creating a second link.

### Redirect

```http
GET /aZ3kP9q HTTP/1.1
Host: sho.rt
```

```http
HTTP/1.1 302 Found
Location: https://shop.example.com/sale/winter?utm_source=sms&utm_campaign=w27
Cache-Control: private, max-age=60
```

Unknown codes return `404`. Expired or disabled codes return `410 Gone`. The choice between `301` and `302` is a deep dive below.

### Manage links

```http
GET /v1/links?cursor=eyJpZCI6IjEyMyJ9&limit=50
DELETE /v1/links/aZ3kP9q
PATCH /v1/links/aZ3kP9q      {"disabled": true}
```

### Analytics

```http
GET /v1/links/aZ3kP9q/stats?from=2026-11-01&to=2026-11-29&groupBy=day
```

```json
{
  "code": "aZ3kP9q",
  "totalClicks": 18342,
  "series": [
    {"date": "2026-11-27", "clicks": 9120},
    {"date": "2026-11-28", "clicks": 6011},
    {"date": "2026-11-29", "clicks": 3211}
  ],
  "dataFreshness": "2026-11-29T10:10:00Z"
}
```

## Data model

Two stores with very different shapes: a key-value mapping that serves redirects, and an analytics store that absorbs click events. See [Data models and transactions](../lessons/06-data-models-and-transactions.md) for the reasoning behind choosing a store by access pattern.

### `links` (primary store, partitioned by `code`)

| Column | Type | Notes |
| --- | --- | --- |
| `code` | `VARCHAR(16)` primary key | 7 characters for generated codes, up to 16 for custom aliases |
| `long_url` | `VARCHAR(2048)` | Normalized; length cap protects the store |
| `owner_id` | `BIGINT` | Null for anonymous links if allowed |
| `created_at` | `TIMESTAMP` | UTC |
| `expires_at` | `TIMESTAMP NULL` | Null means the default 5-year retention |
| `status` | `SMALLINT` | 0 active, 1 disabled, 2 blocked for abuse |
| `url_hash` | `BINARY(32)` | SHA-256 of normalized URL, for optional per-owner dedup |

Access patterns:

1. Point read by `code` (the redirect path, about 99% of traffic). Served from cache, falling back to the primary key.
2. Insert by `code` with a uniqueness guarantee.
3. List by `owner_id` ordered by `created_at` (management UI). Served by a secondary index `(owner_id, created_at DESC)` or a separate owner table.
4. Optional lookup by `(owner_id, url_hash)` for deduplication.

Because patterns 1 and 2 dominate and need no joins, a key-value store (DynamoDB, Cassandra) or a sharded relational database both work. At 9 TB and 193 peak writes per second, a relational database with a few shards is simpler to operate and gives transactional uniqueness for custom aliases.

### `click_events` (append-only log, then aggregated)

| Field | Type | Notes |
| --- | --- | --- |
| `code` | string | Partition key in the event stream |
| `ts` | timestamp | Event time |
| `country` | char(2) | From IP geolocation at the edge; raw IP is not stored |
| `referrer_domain` | string | Domain only, not the full referrer URL |
| `ua_class` | enum | browser, bot, app |

Events are rolled up into `daily_clicks(code, date, country, referrer_domain, count)`, keyed by `(code, date)`.

## High-level design

```mermaid
flowchart LR
    U[Browser or app] --> CDN[Edge / CDN<br/>TLS, short-TTL cache]
    CDN --> LB[Load balancer]
    LB --> RS[Redirect service<br/>stateless]
    LB --> WS[Write API service<br/>stateless]
    RS --> C[(Cache cluster<br/>code -> long URL)]
    RS --> DB[(Links DB<br/>sharded by code)]
    WS --> IDG[ID allocator<br/>range leases]
    WS --> SAFE[URL safety check]
    WS --> DB
    RS -- click event --> Q[[Event stream]]
    Q --> AGG[Aggregator]
    AGG --> OLAP[(Analytics store)]
    WS --> OLAP
```

Notice that the redirect path and the write path are separate services, so a surge of creations cannot starve redirects, and click analytics leave the hot path through an asynchronous stream.

The stateless redirect service reads the cache, falls back to the database on a miss, and writes back with a TTL (cache-aside). It buffers click events locally and ships them asynchronously, so analytics failures never slow a redirect (see [Asynchronous processing](../lessons/11-asynchronous-processing.md)).

The write API validates the URL, runs a safety check, obtains a code, and inserts the row. Codes are never reused, so invalidation only matters on disable and delete.

### Critical path: redirect

```mermaid
sequenceDiagram
    participant B as Browser
    participant E as Edge
    participant R as Redirect service
    participant C as Cache
    participant D as Links DB
    participant S as Event stream
    B->>E: GET /aZ3kP9q
    E->>R: forward (edge cache miss)
    R->>C: GET link:aZ3kP9q
    alt cache hit
        C-->>R: long URL, status, expiry
    else cache miss
        C-->>R: nil
        R->>D: SELECT by code
        D-->>R: row (or not found)
        R->>C: SET link:aZ3kP9q TTL 1h (or negative entry TTL 60s)
    end
    R--)S: click event (async, buffered)
    R-->>E: 302 Location: long URL
    E-->>B: 302
```

Notice the negative cache entry for unknown codes: without it, a scanner requesting random codes would turn every request into a database read.

## Deep dives

### Deep dive 1: generating unique short codes

There are four common ways to produce a code. Each has a different answer to the question "how do two writers avoid producing the same code?"

**Option A: hash the long URL and truncate.** Compute `base62(SHA-256(longUrl))[0:7]`. It is stateless and gives the same code for the same URL, which is free deduplication. The problem is collisions. With `N = 3.52 × 10^12` possible codes and `n` existing links, the probability that a new link collides is about `n ÷ N`. At 6 billion links that is `0.17%` per insert, roughly 5,700 collisions per day at 3.3 million inserts per day. Each collision needs a retry with a salt, and the retry must check the database, so every insert becomes a read-then-write that must be atomic. It also leaks information: anyone can compute the code for a known URL and check whether it was shortened.

**Option B: random codes with an insert-if-absent.** Draw 7 random base62 characters from a cryptographically secure generator and insert with a uniqueness constraint (`INSERT ... ON CONFLICT DO NOTHING`, or a DynamoDB conditional put with `attribute_not_exists(code)`). On conflict, draw again. The collision rate is the same 0.17% at the 5-year mark, but the retry is cheap and the database enforces correctness. Codes are non-enumerable. This is a strong default for small and medium systems.

**Option C: a global counter encoded in base62.** Keep a monotonically increasing 64-bit integer and encode it: `125 → "21"`, `3,521,614,606,207 → "zzzzzzz"`. There are no collisions by construction. A single counter is a bottleneck and a single point of failure, so production systems use **range leasing**: an allocator (backed by a strongly consistent store such as etcd, ZooKeeper or a single-row table updated in a transaction) hands each write server a block of, say, 10,000 IDs. The server allocates from its block in memory and asks for a new block when it runs out. At 193 writes per second across 10 servers, each server consumes a block every `10,000 ÷ 19.3 = 518 s`, so the allocator sees about 1 request per minute. If a server crashes, the rest of its block is simply skipped, which wastes IDs but never duplicates them. The [Consensus and coordination](../lessons/17-consensus-and-coordination.md) lesson covers why the allocator itself needs linearizable writes.

Sequential codes are enumerable: anyone who sees `aZ3kP9q` can try `aZ3kP9r`. The fix is to permute the counter before encoding, using a keyed bijection over the 62^7 space (for example a format-preserving cipher or a Feistel network keyed with a secret). The mapping stays collision-free because it is a permutation, and adjacent counters produce unrelated codes.

**Option D: Snowflake-style IDs.** `timestamp | worker id | sequence` in 64 bits needs no per-ID coordination, but 64-bit values need 11 base62 characters. Good for internal row IDs, not short codes.

| Approach | Collisions | Coordination | Enumerable | Code length | Dedup for free |
| --- | --- | --- | --- | --- | --- |
| Hash + truncate | Yes, grows with fill | None, but needs check | No (but computable) | 7 | Yes |
| Random + conditional insert | Yes, cheap retry | None | No | 7 | No |
| Counter ranges | No | Allocator, rare | Yes, unless permuted | 7 | No |
| Snowflake | No | Worker ID assignment | Partially | 11 | No |

**Decision.** Use random codes with a conditional insert for the first version: one moving part, correctness enforced by the database. Move to permuted counter ranges if the collision retry rate or the conditional-write cost becomes visible, or if the database chosen cannot do cheap conditional writes. Custom aliases always use a conditional insert, since the user picked the value.

### Deep dive 2: 301 or 302, and where to cache

HTTP semantics (RFC 9110) define `301 Moved Permanently` and `308 Permanent Redirect` as cacheable by default, and `302 Found` and `307 Temporary Redirect` as not cacheable unless headers say so. The choice has product consequences:

- **301** lets browsers and intermediaries cache the redirect indefinitely. Repeat clicks never reach the service, which cuts load but also cuts analytics, and disabling an abusive link does not take effect for users who already cached it.
- **302 with a short `Cache-Control: private, max-age=60`** lets the browser reuse the answer for a minute (a user double-clicking) while keeping control. Every new visit is counted.

Analytics and takedowns are requirements, so the design uses `302`. The edge may still cache popular codes for 60 seconds: a 60-second takedown delay is acceptable, and it turns a viral link's 50,000 requests per second into 1 origin request per minute per edge location. The edge ships its own request logs into the event stream so counts stay accurate.

There are three cache layers, each with a different TTL and invalidation story:

| Layer | TTL | Invalidation on disable | Hit rate target |
| --- | --- | --- | --- |
| Browser | 60 s (`private`) | None, waits out TTL | Low, repeat clicks only |
| Edge / CDN | 60 s | Purge API for urgent abuse cases | High for viral links |
| Service cache (Redis or Memcached) | 1 h, refreshed on read | Delete key on disable/delete | Over 95% |

A 95% service cache hit rate at peak sends `19,290 × 0.05 = 965` reads per second to the database, which a few replicas handle easily.

### Deep dive 3: the hot-key problem and the analytics pipeline

A link shared by a celebrity can receive 100,000 requests per second, all for one key. With a sharded cache, one key lives on one shard, and that shard saturates. Three mitigations stack:

1. **Edge caching** (above) absorbs most of it before it reaches the origin.
2. **An in-process cache** in each redirect server, holding the top few thousand codes for 5 to 10 seconds. With 50 redirect servers, the cache shard sees at most 50 requests per 5 seconds per hot key.
3. **Request coalescing** on cache misses, so that 1,000 concurrent misses for the same code cause one database read, not 1,000.

Analytics has its own hot-key issue. Writing `UPDATE counts SET n = n + 1 WHERE code = ?` per click would create a row-lock hotspot. Instead, redirect servers emit events into a partitioned stream (Kafka, Kinesis). The aggregator pre-aggregates in memory per `(code, minute, country, referrer_domain)` and flushes one row per minute per combination. A viral link generating 100,000 clicks per minute becomes a handful of rows. The 5-minute freshness requirement leaves room for this batching. Link-preview bots from chat apps are classified by user agent and counted separately.

## Alternatives considered

| Decision | Chosen | Alternative | Why not the alternative |
| --- | --- | --- | --- |
| Code generation | Random 7-char + conditional insert | Counter ranges with permutation | More moving parts; revisit if collision retries grow |
| Primary store | Sharded relational DB | DynamoDB / Cassandra | Both work; relational chosen for transactional aliases and familiar tooling. A managed KV store is a fine choice if the team already runs one |
| Redirect status | 302 with short cache | 301 | 301 breaks analytics and abuse takedowns |
| Click counting | Event stream + rollups | Synchronous counter update | Hot rows, adds latency to redirects |
| Expiry | Check on read, sweep later | Delete exactly at expiry | Exact deletion is unnecessary; a read-time check is cheap and correct |
| Dedup of identical URLs | Per owner, optional | Global | Global dedup leaks whether someone else shortened a URL and merges unrelated analytics |

## Bottlenecks and failure modes

- **Cache cluster loss.** All redirects fall to the database: up to 19,290 reads per second at peak. Size read replicas so that they survive at least 50% of peak without cache (about 10,000 reads per second), and enable request coalescing plus the in-process cache so a cold cache warms within minutes. See [Caching](../lessons/08-caching.md) on stampedes.
- **Database primary failure.** Redirects continue from cache and replicas; creation fails until failover completes. That matches the different availability targets (99.99% vs 99.9%).
- **Replica lag after creation.** A link clicked 100 ms after creation can 404 on a lagging replica. Write-through to the cache on creation fixes it ([Replication and partitioning](../lessons/12-replication-and-partitioning.md) covers read-your-writes).
- **ID allocator outage (counter design only).** Servers keep allocating from leased blocks. With 10,000-ID blocks, each server has about 8 minutes of runway; larger blocks buy more runway at the cost of more wasted IDs.
- **Event stream outage.** Servers buffer events up to a limit, then drop and count them. Lost analytics is acceptable; slow redirects are not.
- **Negative-cache poisoning.** A custom alias probed before creation is cached as "not found" for 60 s. Write-through on creation overwrites it.

## Security and abuse

Shorteners hide the destination, which phishers want. Security here is mostly abuse prevention (general controls: [Security fundamentals](../lessons/14-security-fundamentals.md)).

1. **Destination scanning.** Check new URLs against a reputation service such as Google Safe Browsing and an internal blocklist. Re-scan popular links, since clean domains can turn malicious.
2. **Interstitials.** Suspicious links, or links from new anonymous accounts, show a preview page naming the destination domain.
3. **Rate limits on creation.** Per account, per IP and per destination domain. See [Rate limiter](03-rate-limiter.md) for the mechanism.
4. **Enumeration resistance.** Random or permuted codes, negative caching, and rate limits on 404 responses per client IP make scraping expensive.
5. **Open redirect hygiene.** Only allow `http` and `https` schemes; reject `javascript:`, `data:` and `file:` URLs. Normalize and validate with a real URL parser, not a regex.
6. **Privacy.** Store country and referrer domain, not raw IPs or full referrer URLs.
7. **Takedown.** A disable flag deletes the cache key at once and reaches the edge within its TTL; purge for urgent cases.
8. **Authorization.** Management tokens are scoped to the owner.

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Redirect availability (non-5xx responses / all valid requests) | 99.99% per 30 days |
| Redirect latency, origin, p99 | under 150 ms |
| Creation availability | 99.9% per 30 days |
| Analytics freshness | 99% of minutes visible within 5 minutes |

[SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md) explains how to turn these into error budgets.

### Key metrics and alerts

- Redirect request rate, error rate and p50/p99 latency, split by edge hit vs origin.
- Service cache hit ratio (alert if below 90% for 10 minutes).
- Database read QPS and replica lag (alert if lag exceeds 5 s).
- Creation collision retries per minute (rising means the key space is filling or the generator is broken).
- Safe-browsing check latency and failure rate (decide whether to fail open or closed; this design queues creations for re-check and fails closed for anonymous users).
- Event stream consumer lag and dropped event count.
- Abuse signals: links disabled per day, 404 rate per client.

### Cost drivers

The bill is small. In order: CDN requests (about 10 billion redirects per month), the analytics store (about 10 billion raw events per month before rollup), cache memory, and 9 TB of database storage. Raise the edge hit ratio and roll up events early to cut cost.

## Evolution

**At 10x (1 billion links per month, about 193,000 peak redirects per second).** Storage grows to 30 TB raw, 90 TB replicated over 5 years. Random codes spread uniformly, so adding shards with consistent hashing is straightforward (see [Replication and partitioning](../lessons/12-replication-and-partitioning.md)). Collision retries at 60 billion links reach `60 × 10^9 ÷ 3.52 × 10^12 = 1.7%`, still acceptable, but this is the point to consider moving to permuted counter ranges or 8-character codes. Edge caching becomes essential.

**At 100x (10 billion links per month, about 1.9 million peak redirects per second).** 120 billion links per year fill `120 × 10^9 ÷ 3.52 × 10^12 = 3.4%` of the 7-character space every year, so move to 8 characters (`62^8 = 218 trillion`). Serve redirects from multiple regions with a replicated, read-mostly store in each region and route creations to a home region per account, as in [Multi-region architecture](../lessons/22-multi-region-architecture.md). Replace per-link analytics rollups with a columnar store and approximate counting (HyperLogLog for unique visitors). Abuse handling needs a dedicated pipeline with machine-learned scoring.

## Interview-style questions

1. Why is a 7-character base62 code a reasonable choice, and when would you add an eighth character?
<details><summary>Answer</summary>

`62^7 ≈ 3.52 trillion` codes. Six billion links over 5 years fill 0.17% of that, so random collisions stay rare and guessing a valid code at random succeeds only about 1 time in 590. Add a character when the fill ratio pushes collision retries or enumeration success above your tolerance, for example above 1 to 2%, which happens around 35 to 70 billion links.

</details>

2. A product manager wants `301` because "it is faster". What do you say?
<details><summary>Answer</summary>

`301` is cached by browsers indefinitely, so repeat clicks skip the service. That is faster for repeat visitors, but it loses click analytics and means disabled phishing links keep working for anyone who cached them. A `302` with a short `max-age` plus edge caching for hot links gives almost the same latency for viral links while keeping control. If analytics and takedowns did not matter, `301` would be a fine choice.

</details>

3. How do you guarantee two write servers never issue the same code?
<details><summary>Answer</summary>

Let the database enforce uniqueness with a conditional insert (random codes, retry on conflict), or use disjoint counter ranges leased from a linearizable allocator. A crashed server wastes its range but never duplicates it, because ranges are never re-issued.

</details>

4. One link receives 200,000 requests per second. Walk through what happens and how you protect the system.
<details><summary>Answer</summary>

Unprotected, every request hits one cache shard and saturates it. The edge caches the 302 for 60 s (about one origin request per minute per location). In-process caches hold hot codes for seconds, and coalescing collapses concurrent misses. Clicks are pre-aggregated in the stream, so analytics sees a few rows per minute instead of 200,000 updates per second.

</details>

5. A user creates a link and immediately gets a 404 when testing it. What are two likely causes and fixes?
<details><summary>Answer</summary>

Replica lag (the read hit a replica that had not applied the insert), or a negative cache entry written before the link existed. Writing the mapping through to the cache on creation fixes both.

</details>

## Further reading

- [RFC 9110: HTTP Semantics, section 15.4 (Redirection 3xx)](https://www.rfc-editor.org/rfc/rfc9110#section-15.4) — the normative definitions of 301, 302, 307 and 308 and their caching defaults.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) — how `Cache-Control` and heuristic freshness interact with redirects.
- [RFC 9562: Universally Unique IDentifiers (UUIDs)](https://www.rfc-editor.org/rfc/rfc9562) — UUIDv7 and the trade-offs of time-ordered random identifiers.
- [Announcing Snowflake (Twitter Engineering)](https://blog.twitter.com/engineering/en_us/a/2010/announcing-snowflake) — the original description of coordination-free 64-bit ID generation.
- [Sharding & IDs at Instagram (Instagram Engineering)](https://instagram-engineering.com/sharding-ids-at-instagram-1cf5a71e5a5c) — generating IDs inside a sharded PostgreSQL fleet.
- [Amazon DynamoDB: condition expressions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html) — how `attribute_not_exists` gives insert-if-absent semantics.
- [Google Safe Browsing](https://developers.google.com/safe-browsing) — the reputation API used for destination scanning.
- Course lessons: [Caching](../lessons/08-caching.md), [Replication and partitioning](../lessons/12-replication-and-partitioning.md), [Security fundamentals](../lessons/14-security-fundamentals.md).
