---
title: "Search Autocomplete"
slug: 09-search-autocomplete
order: 9
summary: "Design a typeahead service that returns the top suggestions for any prefix in under 50 ms at hundreds of thousands of requests per second, and keeps them fresh as trends change."
level: intermediate
estimatedMinutes: 60
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 08-caching, 11-asynchronous-processing, 12-replication-and-partitioning, 13-search-media-and-object-storage]
tags: [search, autocomplete, trie, top-k, caching, stream-processing]
lastReviewed: 2026-11-29
---

## Problem

A large consumer search product wants a typeahead box. As a user types `how to b`, the box should show up to eight completions such as `how to boil eggs` and `how to buy bitcoin`, ranked by how likely the user is to pick them. Suggestions must appear fast enough to feel like part of typing, must reflect what people are searching for this week (and, for breaking news, this hour), and must never show offensive or legally blocked phrases.

Autocomplete looks like a simple string lookup, but it is a good design exercise because it combines a very high read rate, a strict latency budget, an offline data pipeline, a streaming freshness layer and a content-safety workflow. The core tension is that the best ranking needs heavy offline computation, while the read path must be almost free.

## Requirements

### Functional

1. Given a prefix, a language and a region, return up to `k` (default 8, max 10) ranked completions.
2. Rank primarily by recent popularity of the full query, with time decay so stale queries fade.
3. Surface trending queries within 15 minutes of a spike.
4. Support an operator-managed blocklist that takes effect within 5 minutes everywhere.
5. Optionally blend in a small number of the signed-in user's own recent searches (personal history).
6. Normalize input: case folding, Unicode normalization (NFKC), collapsing whitespace.

### Non-functional

1. Latency: p99 under 50 ms measured at the API edge, p50 under 15 ms. Typing feels broken above roughly 100 ms end to end.
2. Availability: 99.95% for the suggest endpoint. When it fails, the search box must still work without suggestions.
3. Freshness: global popularity rebuilt at least daily; trending layer updated every minute.
4. Consistency: eventual. Two users in different regions may see slightly different lists; that is acceptable.
5. Cost: the index must fit in memory on a modest number of servers per region.

### Out of scope

Spelling correction beyond simple prefix matching, the full search results page, and ad insertion.

## Assumptions and estimates

Numbered assumptions (all units decimal, 1 GB = 10^9 bytes):

1. 200 million daily active users (DAU).
2. Each user submits 6 searches per day.
3. The client debounces keystrokes (sends after 80 ms of no typing) and stops after the user selects a suggestion, so a submitted search generates on average 5 suggest requests.
4. Peak traffic is 3x the daily average.
5. A suggest response carries 8 suggestions of about 30 bytes each plus JSON overhead: about 500 bytes. A request with headers is about 200 bytes.
6. A logged search event is about 100 bytes (normalized query, locale, region, timestamp, hashed user id).
7. After filtering out queries seen fewer than 5 times in 30 days, there are about 100 million candidate phrases across all locales.
8. We index prefixes of 1 to 20 characters; after pruning prefixes whose best completion is very rare, about 300 million distinct prefixes remain.
9. Replication factor 3 for durable storage.

**Suggest traffic**

- Requests per day = `200,000,000 users × 6 searches × 5 requests = 6,000,000,000 requests/day`.
- Average QPS = `6,000,000,000 ÷ 86,400 s ≈ 69,444 requests/s`.
- Peak QPS = `69,444 × 3 ≈ 208,333 requests/s`.

**Search events (write path into the pipeline)**

- Events per day = `200,000,000 × 6 = 1,200,000,000 events/day`.
- Average event rate = `1,200,000,000 ÷ 86,400 ≈ 13,889 events/s`; peak ≈ `41,667 events/s`.
- Raw log volume = `1.2 × 10^9 × 100 B = 120 GB/day`.

**Storage**

- Raw event log kept 30 days: `120 GB × 30 = 3.6 TB`; with 3x replication `10.8 TB`.
- Daily aggregated counts (assume 50 million distinct queries per day at 40 bytes per row): `50,000,000 × 40 B = 2 GB/day`. Kept 2 years: `2 GB × 730 = 1.46 TB`, replicated `4.38 TB`.
- Serving index: prefix table of `300,000,000 prefixes × 10 entries × 12 B (8-byte phrase id + 4-byte score) = 36 GB`, plus a phrase dictionary of `100,000,000 × 40 B = 4 GB`. Total about **40 GB per full copy**, small enough to hold in RAM split across 4 shards of 10 GB each.

**Bandwidth at peak**

- Egress = `208,333 requests/s × 500 B ≈ 104 MB/s ≈ 833 Mbit/s` per globe, before CDN offload.
- Ingress = `208,333 × 200 B ≈ 42 MB/s`.

**Servers.** If one in-memory suggest node serves 20,000 requests/s at p99 under 10 ms, peak needs `208,333 ÷ 20,000 ≈ 11` nodes. With 4 shards, 3 regions and N+2 headroom, a deployment of roughly `4 shards × 5 replicas × 3 regions = 60` nodes is comfortable. An edge cache that absorbs 40-60% of short prefixes reduces this further (see [Caching](../lessons/08-caching.md)).

## API

The public endpoint is a cacheable `GET`, which matters: it lets browsers, CDNs and reverse proxies help us. Conventions follow [API design](../lessons/05-api-design.md).

```http
GET /v1/suggest?q=how%20to%20b&lang=en&region=IN&k=8 HTTP/1.1
Host: suggest.example.com
Accept: application/json
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: public, max-age=300
X-Index-Version: 2026-11-29T02:00Z+trend-1732860000

{
  "prefix": "how to b",
  "suggestions": [
    {"text": "how to boil eggs", "source": "global"},
    {"text": "how to buy bitcoin", "source": "global"},
    {"text": "how to build a website", "source": "global"},
    {"text": "how to bake bread", "source": "trending"}
  ],
  "indexVersion": "2026-11-29T02:00Z"
}
```

Personalized suggestions are fetched separately so the global response stays cacheable:

```http
GET /v1/suggest/personal?q=how%20to%20b&k=2
Authorization: Bearer <token>

200 OK
Cache-Control: private, no-store
{"suggestions": [{"text": "how to bleed brakes", "source": "history"}]}
```

Search events are not sent by the suggest client. The search backend publishes them when a query is submitted:

```json
{"type": "search.submitted", "ts": "2026-11-29T10:15:02Z", "q": "how to bake bread",
 "lang": "en", "region": "IN", "userHash": "u_9f2c", "fromSuggestion": true}
```

Operators manage the blocklist:

```http
POST /v1/admin/blocklist
Authorization: Bearer <operator token>
{"pattern": "some phrase", "match": "exact", "locales": ["*"], "reason": "legal-request-1234"}

201 Created
{"id": "bl_771", "effectiveBy": "2026-11-29T10:20:00Z"}
```

Errors: `400` for an empty or over-long `q` (more than 100 characters), `429` with `Retry-After` for abusive clients. On any `5xx` the client simply hides the dropdown.

## Data model

| Store | Key / schema | Access pattern |
|---|---|---|
| `search_events` (log topic) | partition key `hash(lang, region, q)`; value: event JSON | Append at 14k-42k/s; consumed by streaming and batch jobs |
| `daily_query_counts` (columnar table in object storage) | `date DATE, lang CHAR(5), region CHAR(2), q_norm VARCHAR(100), count BIGINT, clicks BIGINT` | Batch scans by date range |
| `phrases` | `phrase_id BIGINT PK, lang, region, text VARCHAR(100), score FLOAT, flags SMALLINT` | Built offline; loaded into memory |
| `prefix_topk` (immutable index file) | key `lang|region|prefix` (bytes); value: list of `(phrase_id INT64, score FLOAT32)` up to 10 | Point lookup by exact prefix; read-only in memory |
| `trending_overlay` | key `lang|region|prefix`; value: up to 5 `(text, score, expiresAt)` | Rewritten every minute; small (hundreds of MB) |
| `blocklist` | `id, pattern, match ENUM(exact, prefix, token), locales[], created_at, reason` | Read by builders and by serving nodes every 60 s |
| `user_history` | key `user_id`; value: last 50 normalized queries with timestamps | Point read on personal endpoint; TTL 90 days |

The serving index is deliberately **immutable**. A builder produces a new versioned file, serving nodes download and memory-map it, then atomically swap a pointer. Nothing on the hot path ever writes.

## High-level design

```mermaid
flowchart LR
  U[Browser / app] -->|GET /v1/suggest| CDN[CDN edge cache]
  CDN -->|miss| GW[API gateway + rate limiter]
  GW --> SR[Suggest router]
  SR --> S1[Suggest shard A-F]
  SR --> S2[Suggest shard G-M]
  SR --> S3[Suggest shard N-S]
  SR --> S4[Suggest shard T-Z + other scripts]
  SR --> TR[Trending overlay store]
  GW --> PH[Personal history service]
  SB[Search backend] -->|search.submitted| LOG[(Event log)]
  LOG --> STR[Stream job: windowed counts + heavy hitters]
  STR --> TR
  LOG --> LAKE[(Object storage: raw + daily counts)]
  LAKE --> BLD[Daily index builder]
  BL[(Blocklist)] --> BLD
  BL --> SR
  BLD -->|versioned index file| OBJ[(Index artifact store)]
  OBJ -->|download + swap| S1 & S2 & S3 & S4
```

Notice that the read path (top half) never touches the write path (bottom half) except through immutable index files and a tiny overlay, which is why reads can be fast and simple.

The request flow is: the CDN answers popular short prefixes directly. On a miss, the router picks the shard that owns the prefix, fetches the global top-k, fetches the trending overlay for the same key, merges, filters through the in-memory blocklist and returns. The heavy work, counting a billion events and computing top-k for 300 million prefixes, happens in batch and stream jobs (see [Asynchronous processing](../lessons/11-asynchronous-processing.md)).

```mermaid
sequenceDiagram
  participant C as Client
  participant E as CDN edge
  participant R as Suggest router
  participant S as Shard (in-memory index)
  participant T as Trending overlay
  C->>C: debounce 80 ms, normalize "How to B" to "how to b"
  C->>E: GET /v1/suggest?q=how%20to%20b&lang=en&region=IN
  alt cache hit (TTL 300 s)
    E-->>C: 200 cached list
  else cache miss
    E->>R: forward
    par
      R->>S: lookup("en|IN|how to b")
      S-->>R: top 10 (phrase ids + scores)
    and
      R->>T: get("en|IN|how to b")
      T-->>R: 0-5 trending items
    end
    R->>R: merge, dedupe, drop blocklisted, cut to k=8
    R-->>E: 200 + Cache-Control max-age=300
    E-->>C: 200 list
  end
```

Notice that the shard lookup is a single key read, not a tree walk, and that the trending fetch runs in parallel so it adds no serial latency.

## Deep dives

### 1. From trie to precomputed prefix top-k

The textbook structure is a **trie**: each node is a character, each path from root spells a prefix, and leaves mark complete queries with a count. To answer `how to b`, walk 8 nodes, then search the whole subtree under that node for the 8 highest counts. The walk is cheap (`O(length of prefix)`), but the subtree search is not: the subtree under `h` contains millions of queries.

The standard fix is to **cache the top-k at every node**. During the build, a post-order traversal computes each node's top-k by merging its children's top-k lists, which is `O(k × children)` per node. Now a lookup is just the walk plus reading a ready-made list. We can go one step further and drop the tree structure from the serving path entirely: flatten it into a hash map or sorted array keyed by the full prefix string (`en|IN|how to b`). A lookup becomes one hash probe.

Trade-offs between serving formats:

- **Pointer-based trie in memory**: flexible, but pointer overhead per node (often 30-60 bytes) makes 300 million nodes cost well over 10 GB before payload, and it fragments the heap.
- **Flat prefix map (our choice)**: 36 GB as estimated, trivially sharded by key range, memory-mappable, and rebuilt from scratch daily. It wastes space because `how to b`, `how to bo`, `how to boi` repeat many of the same phrase ids, which is why we store 8-byte ids, not strings.
- **Finite state transducer (FST)**: a minimized automaton that shares both prefixes and suffixes of keys, as used by Lucene's completion suggester. It is often 5-10x smaller than a flat map, at the cost of a more complex build and slightly slower lookup. A good next step if memory becomes the bottleneck.

**Pruning** keeps the index bounded. We stop at prefix length 20, because beyond that users are usually about to submit anyway, and we drop prefixes whose best completion has a score below a threshold. For very short prefixes (one or two characters) the list is extremely stable and very hot, so those are ideal for the CDN and for clients to cache for minutes.

**Sharding.** Sharding by first character is skewed (in English, `s` and `c` are far larger than `x`). Instead the builder computes cumulative index size by sorted prefix and cuts the key space into ranges of equal bytes. The router holds the range table. Because every key for a prefix lives on one shard, a lookup always hits exactly one shard. Hash partitioning would also work for exact-key lookups, but range partitioning keeps adjacent prefixes together, which helps compression and makes the router table tiny (see [Replication and partitioning](../lessons/12-replication-and-partitioning.md)).

### 2. Ranking and computing top-k at scale

**Score.** A simple and effective score is an exponentially decayed count:

`score(q) = Σ over days d of count(q, d) × 0.5^(age_in_days(d) ÷ half_life)`

With a 7-day half-life, a query searched 1,000 times today and a query searched 8,000 times three weeks ago (`8,000 × 0.5^3 = 1,000`) score about the same. Additional signals, such as click-through on the suggestion and whether the query led to a satisfying result, can be blended in later with a learned model, but decayed counts are the baseline.

**Daily batch build.** The builder runs once per day:

1. Aggregate yesterday's raw events into `daily_query_counts` (a group-by on `lang, region, q_norm`).
2. Compute decayed score over the last 60 days of counts; drop phrases below 5 occurrences and anything matched by the blocklist.
3. For every phrase of length L, emit `(prefix, phrase_id, score)` for each of its prefixes up to length 20. For 100 million phrases averaging 25 characters this is up to 2 billion rows, which is fine for a distributed batch engine.
4. Group by prefix and keep the top 10 by score using a bounded min-heap per group (`O(n log k)`).
5. Write sorted, range-partitioned index files, publish with a version number, run validation (size within 10% of yesterday, known canary prefixes return expected items), then signal serving nodes.

**Streaming freshness.** A daily build cannot react to a news event at 10:00. A streaming job consumes `search_events` with 1-minute tumbling windows and maintains, per locale, the heavy hitters of the last 60 minutes. Counting every distinct query exactly in memory is expensive, so we use a **Count-Min Sketch** to estimate counts with bounded overestimation and a **Space-Saving** style list to track the top few thousand candidates. A query is *trending* if its last-hour rate is far above its baseline rate (for example, 5x the decayed daily average and at least 200 searches in the hour). For trending phrases the job emits prefix entries into the small `trending_overlay` store, each with a 2-hour expiry.

At read time the router merges: take the global list, insert at most 2 trending items at positions computed by score, dedupe and cut to `k`. Keeping trending as an overlay rather than rebuilding the main index means a bad trend can be removed in seconds by deleting overlay keys.

### 3. Serving latency, caching and safety

The latency budget for p99 50 ms at the edge looks like this: TLS and network to the nearest region about 20-30 ms for most users, router plus shard lookup under 5 ms, merge under 1 ms. The remaining slack absorbs garbage collection pauses and queueing. Techniques that protect it:

- **Client behavior**: debounce, cancel in-flight requests when a new keystroke arrives, and keep a local cache of recent prefix responses so backspacing is instant. Prefetching the next likely character is possible but doubles traffic, so test it.
- **Edge caching**: responses for global suggestions depend only on `(q, lang, region, indexVersion)`, so they are safe to cache publicly for a few minutes. Short prefixes produce most of the hits. A cache key that includes the full user-agent or cookies would destroy the hit rate, so the CDN must key only on those query parameters.
- **Hedged requests**: the router sends the shard request to a second replica if the first has not answered within the p95 time (about 3 ms). This trims tail latency at a few percent extra load.
- **Index swaps**: nodes load the new file in the background, warm it by replaying a sample of recent prefixes, then swap a pointer. A node never serves from a half-loaded index.

**Blocklist enforcement happens twice.** The builder excludes blocked phrases so they never enter the index, and the router filters at read time using an in-memory set refreshed every 60 seconds. The read-time filter is what makes the 5-minute requirement achievable without rebuilding 40 GB. Cached CDN entries are the weak point, so a blocklist add also triggers a CDN purge for the affected prefixes.

## Alternatives considered

| Option | Pros | Cons | When to choose |
|---|---|---|---|
| Precomputed prefix top-k in memory (chosen) | Single-probe lookups, predictable latency, simple serving | Large index, daily rebuild, freshness needs an overlay | Very high QPS, global popularity ranking |
| Search engine completion suggester (FST-based, e.g. Lucene) | Compact, mature, supports fuzzy matching and contexts | Another cluster to run; index updates are segment-based | Moderate QPS, need fuzzy matching, already running a search cluster |
| SQL `LIKE 'prefix%'` on an indexed column | Trivial to build | Must sort by score at query time; collapses under load | Small catalogs (under a few million rows), internal tools |
| Edge n-gram inverted index | Matches words in the middle of a phrase | Larger index, ranking more complex | Product search where `boots` should match `rain boots` |
| Pure client-side list | Zero server cost after download | Only feasible for small vocabularies | Command palettes, country pickers |

## Bottlenecks and failure modes

- **Hot prefixes.** The single-letter prefixes are requested constantly. If the CDN fails or is bypassed, the shards owning `a`, `s` and `t` get hot. Mitigation: each router keeps an in-process LRU cache of the 100,000 most requested prefixes, and hot shards get more replicas.
- **Bad index build.** A bug that drops half the phrases would serve poor suggestions everywhere at once. Mitigation: validation gates (size, canary prefixes, overlap with yesterday's top 1,000 prefixes above 90%), staged rollout one region at a time, and keeping the previous three index versions for instant rollback.
- **Pipeline lag.** If the stream job falls behind, trending becomes stale but the system still works. Alert on consumer lag rather than failing reads.
- **Shard loss.** Losing every replica of a shard means a range of prefixes returns nothing. The router returns what it has (possibly an empty list) with `200`, never an error that breaks the search box.
- **Memory pressure during swap.** Loading a new 10 GB shard next to the old one needs 20 GB briefly. Size nodes for two versions, or memory-map files so the OS can page.
- **Feedback loops.** Suggestions influence what people search, which raises those queries' counts. Weight events where `fromSuggestion=true` slightly lower, or track click-through separately.

## Security and abuse

- **Manipulation.** Bots can submit a phrase millions of times to push it into suggestions (for spam, defamation or market manipulation). Defenses: count distinct users rather than raw events (with per-user caps per phrase per day), discount traffic from known automation, require a phrase to appear across many regions or networks before entering the global index, and have human review for phrases rising suddenly that match sensitive categories (names of people, health, violence).
- **Harmful content.** Blocklists, classifier scores for adult and hate content, and legal takedown workflows. Suggestions about named individuals need especially careful policy.
- **Privacy.** Never suggest a query seen from very few users, because rare queries can contain personal data (phone numbers, addresses). The 5-occurrence floor should be 5 *distinct users* at minimum, and higher for long queries. Personal history is stored per user, encrypted at rest, deletable by the user, and never cached publicly. See [Security fundamentals](../lessons/14-security-fundamentals.md).
- **Scraping and denial of service.** Per-IP and per-token rate limits at the gateway, and `429` responses. The endpoint is cheap, so the main risk is bandwidth, which the CDN absorbs.

## Operations and cost

**SLOs** (see [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md)):

- Availability: 99.95% of suggest requests return `200` within 100 ms, measured at the edge, over 28 days.
- Latency: p99 under 50 ms server-side including router.
- Freshness: the served global index is less than 36 hours old; trending overlay less than 5 minutes old.
- Blocklist: 99% of entries enforced within 5 minutes.

**Key metrics**: QPS by region; CDN hit ratio; p50/p95/p99 latency per shard; empty-result rate by prefix length; suggestion click-through rate (the product health metric); index version per node; stream consumer lag; build duration and size delta.

**Alerts**: p99 above 50 ms for 10 minutes; CDN hit ratio drops by more than 20 percentage points; any node serving an index older than 48 hours; consumer lag above 10 minutes; click-through rate drops more than 15% after a rollout (a quality regression signal). See [Observability](../lessons/20-observability.md).

**Cost drivers**: RAM for the serving fleet (about 60 nodes with 32-64 GB each), CDN egress, and the daily batch job that processes 2 billion prefix rows. The event log and lake storage (about 15 TB) are cheap relative to compute. The biggest lever is the CDN hit ratio: every 10 points of hit ratio removes roughly 20,000 requests/s at peak from origin.

## Evolution

**At 10x (2 billion requests per day of users, about 2 million peak QPS):** add edge points of presence with small suggest replicas serving the top 1 million prefixes per locale (the hot set fits in a few GB), so most traffic never crosses an ocean. Switch the serving format to an FST to cut memory 5x. Move from one global daily build to per-locale builds that run in parallel and ship independently.

**At 100x:** treat suggestions as a product family rather than one index: per-market ranking models, entity-aware suggestions (`weather in` completes with the user's city), learned ranking from click logs with online experiments, and multiple overlays (trending, local, seasonal). The architecture shape survives: immutable precomputed indexes plus small mutable overlays merged at read time. The pipeline grows, while the serving path stays a single lookup.

## Interview-style questions

1. Why precompute top-k at every prefix instead of searching the trie subtree at query time?

<details><summary>Answer</summary>

Searching the subtree is proportional to the number of completions under the prefix, which for one- or two-character prefixes is millions of nodes. At 200,000 requests per second that cost is unaffordable and the latency is unpredictable. Precomputing makes reads `O(1)` after locating the prefix, at the cost of a larger index and a periodic rebuild. Since rankings change slowly, the trade is good.
</details>

2. A breaking news event causes a new phrase to be searched 50,000 times in 10 minutes. How does it appear in suggestions, and how fast?

<details><summary>Answer</summary>

The streaming job's 1-minute windows show a last-hour rate far above the phrase's baseline (which is near zero), so it qualifies as trending within one or two windows. The job writes prefix entries into the trending overlay with a 2-hour expiry. Routers merge up to 2 trending items into results. Edge caches with a 300-second TTL delay it a few more minutes, so it appears within about 5-7 minutes. The next daily build then includes it in the main index with its decayed score.
</details>

3. Why is the global suggest endpoint a `GET` without cookies, and personal suggestions a separate call?

<details><summary>Answer</summary>

Global suggestions depend only on prefix, language, region and index version, so they can be cached publicly by browsers and CDNs, which removes a large share of origin traffic. Mixing in personal history would make every response private and uncacheable. Splitting them lets the cacheable part stay cacheable and limits the personal call to signed-in users.
</details>

4. How do you prevent someone from making a defamatory phrase appear in suggestions?

<details><summary>Answer</summary>

Count distinct users with per-user caps instead of raw events, discount bot-like traffic, require geographic and network diversity before a phrase enters the index, apply content classifiers and extra review for phrases involving named people, and keep an operator blocklist enforced both at build time and at read time with CDN purges. No single layer is enough on its own.
</details>

5. Memory for the index grows 5x. What are your options?

<details><summary>Answer</summary>

Switch from a flat prefix map to an FST that shares prefixes and suffixes; lower the maximum prefix length or raise the pruning threshold; store fewer entries for deep prefixes (for example top 5 beyond length 12); shard further with range partitioning; or keep only the hot prefixes in RAM and memory-map the rest from local SSD. Measure which prefixes are actually requested before deciding: a long tail of never-requested prefixes is pure cost.
</details>

## Further reading

- [Elasticsearch completion suggester](https://www.elastic.co/guide/en/elasticsearch/reference/current/search-suggesters.html) - official documentation of an FST-backed production suggester and its context filters.
- [Index 1,600,000,000 keys with automata and Rust (Andrew Gallant)](https://blog.burntsushi.net/transducers/) - a first-party, detailed explanation of FSTs by the author of a widely used implementation.
- [An improved data stream summary: the Count-Min Sketch (Cormode and Muthukrishnan)](http://dimacs.rutgers.edu/~graham/pubs/papers/cm-full.pdf) - the original paper behind approximate counting in the trending layer.
- [Efficient computation of frequent and top-k elements in data streams (Metwally, Agrawal, El Abbadi)](https://doi.org/10.1007/978-3-540-30570-5_27) - the Space-Saving algorithm for streaming heavy hitters.
- [Unicode Standard Annex #15: Normalization Forms](https://unicode.org/reports/tr15/) - the primary reference for NFKC normalization of user input.
- Course lessons: [Caching](../lessons/08-caching.md), [Search, media and object storage](../lessons/13-search-media-and-object-storage.md), [Replication and partitioning](../lessons/12-replication-and-partitioning.md).
