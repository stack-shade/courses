---
title: "Design search autocomplete"
slug: "07-search-autocomplete"
number: 7
level: "intermediate"
summary: "Suggest the top completions for every keystroke in under 100 ms by precomputing top-k per prefix in an offline pipeline and serving it from memory."
afterLesson: "15-blob-storage-search-and-specialized-stores"
estimatedMinutes: 50
status: "review"
sources:
  - title: "Elasticsearch reference: suggesters"
    url: "https://www.elastic.co/guide/en/elasticsearch/reference/current/search-suggesters.html"
  - title: "Using Finite State Transducers in Lucene"
    url: "https://blog.mikemccandless.com/2010/12/using-finite-state-transducers-in.html"
  - title: "An Improved Data Stream Summary: The Count-Min Sketch and its Applications"
    url: "https://doi.org/10.1016/j.jalgor.2003.12.001"
  - title: "Redis ZRANGEBYLEX command"
    url: "https://redis.io/docs/latest/commands/zrangebylex/"
---

## The problem

A user types `how to b` into a search box. Before they type the next letter, a list appears: `how to boil eggs`, `how to block a number`, `how to buy bitcoin`. The list changes on every keystroke, it has to appear in about the time it takes to press a key, and it should reflect what people are actually searching for this week, not last year.

Three things make this harder than it looks:

- **Request volume.** Every keystroke can be a request. Search traffic multiplied by query length makes autocomplete one of the highest-QPS services a search product runs.
- **The latency budget is tiny.** Users type a character roughly every 100 to 300 ms. A suggestion that arrives after the next keystroke is useless.
- **The answer is an aggregate.** "Top completions for a prefix" is the result of counting billions of past queries. Computing that on request is impossible, so the real system is a data pipeline with a small, fast lookup service on the end.

The central design idea: **do all the expensive work offline, and turn the online request into a single in-memory lookup**. This case study uses [caching](../../lessons/13-caching/index.md), [specialised stores](../../lessons/15-blob-storage-search-and-specialized-stores/index.md), [partitioning](../../lessons/10-partitioning-and-sharding/index.md) and [stream and batch pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md).

## Requirements

### Functional

- Given a prefix, return up to 10 query suggestions ranked by popularity.
- Suggestions match the beginning of the query (prefix match), after normalisation: case-insensitive, extra whitespace collapsed.
- Rankings reflect recent behaviour: popular this week matters more than popular last year.
- Trending queries (a sudden news event) appear within about 15 minutes.
- Harmful, illegal and personally identifying suggestions are never shown.
- Support multiple languages and regions; suggestions are per language and region.

### Out of scope

Spelling correction ("did you mean"), infix matching (typing `eggs` to find `how to boil eggs`), and deep personalisation. We add a light personal layer as an extension.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Latency | Server p99 under 20 ms; visible within 100 ms of a keystroke | Must beat the next keystroke |
| Availability | 99.99% | If it fails, the search box still works, but the product feels broken |
| Freshness | Daily for the main ranking, 15 minutes for trending | Balance cost against relevance |
| Consistency | Eventual. Two users may briefly see different lists. | Nobody can tell |
| Safety | Zero tolerance for blocklisted suggestions | Suggestions read as an endorsement |

## Estimates

All figures are illustrative assumptions. Method from [back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

**Assumptions**

- 100 million DAU who search, 6 searches each per day.
- Average query length 20 characters. With a client debounce of about 100 ms and fast typists skipping requests, about 6 suggestion requests per search.
- Peak is 3 times average.
- Client and CDN caches absorb about half of requests, mostly short prefixes (to be measured).

**Traffic**

- Searches: 100M × 6 = 600 million per day.
- Suggestion requests: 600M × 6 = 3.6 billion per day ≈ 42,000 per second on average, about 125,000 per second at peak.
- After caches: about 60,000 per second at peak reach the suggestion service.
- Logged queries: 600M per day ≈ 7,000 per second of input to the pipeline, 18 billion per 30 days.

**Corpus**

- Suppose 3 billion distinct query strings appear in a 30-day window. Most appear once or twice and are useless as suggestions, and rare queries are a privacy risk because they can identify a person.
- Keep only queries issued by at least 20 distinct users in the window (an illustrative threshold). Suppose that leaves 100 million candidate queries.
- Query dictionary: 100M × 25 bytes ≈ 2.5 GB.

**Prefix index**

- Each query of length L has L prefixes, but popular queries share prefixes heavily. Cap precomputed prefixes at 15 characters. Suppose this yields around 400 million distinct prefixes (illustrative; measure it on your data).
- Each prefix entry stores its top 10 as (query ID 4 bytes, score 4 bytes) = 80 bytes, plus about 20 bytes for the key and overhead: about 100 bytes.
- 400M × 100 B = 40 GB per language-region index. That fits in memory if split into 8 shards of about 5 GB, each replicated for throughput.

**What the numbers tell us**

1. The online path must be an O(1) or O(prefix length) memory lookup; at 60,000 per second there is no room for scanning.
2. The index is tens of gigabytes, which fits in RAM when sharded. No disk on the hot path.
3. The pipeline input (7,000 per second) is modest. The expensive offline step is expanding queries into prefixes and keeping top-k per prefix.

## API

One read endpoint, designed to be cacheable. See [API design](../../lessons/05-api-design/index.md).

```http
GET /v1/suggest?q=how%20to%20b&lang=en&region=IN&limit=10
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: public, max-age=300
ETag: "idx-2026-11-30T06"

{
  "q": "how to b",
  "suggestions": [
    { "text": "how to boil eggs", "source": "popular" },
    { "text": "how to block a number", "source": "popular" },
    { "text": "how to buy a used car", "source": "trending" }
  ],
  "indexVersion": "2026-11-30T06"
}
```

Design notes:

- **GET, no auth, no cookies** on the shared path so CDNs can cache by URL. The key is the normalised prefix plus language and region. Personal suggestions, if any, come from the client's local history and are merged on the device.
- **`Cache-Control: max-age=300`**: a 5-minute staleness is invisible, and short prefixes such as `h` or `ho` are requested by millions of users, so CDN hit rates for them are very high.
- **Scores are not exposed.** Clients only need the order, and hiding scores keeps the ranking model private.
- **Client behaviour is part of the API.** Debounce (wait about 50 to 100 ms after the last keystroke), cancel in-flight requests when a new character arrives, cache responses per prefix, and filter locally: if the response for `how to b` is cached and the user types `o`, the client can show the subset matching `how to bo` instantly while the real request is in flight.

The offline side exposes an internal contract too: the pipeline writes immutable index snapshots with a manifest that serving nodes poll.

```json
{
  "indexVersion": "2026-11-30T06",
  "langRegion": "en-IN",
  "shards": 8,
  "files": ["s3://suggest-index/en-IN/2026-11-30T06/shard-0.bin", "..."],
  "checksum": "sha256:9b1c...",
  "builtFromWindow": ["2026-10-31", "2026-11-30"]
}
```

## Data model

```sql
-- Hourly counts produced by the stream job (append-only, partitioned by hour)
CREATE TABLE query_counts_hourly (
  hour         TIMESTAMP,
  lang_region  TEXT,
  query_norm   TEXT,
  count        BIGINT,
  distinct_users_hll BYTEA,     -- HyperLogLog sketch for distinct users
  PRIMARY KEY (hour, lang_region, query_norm)
);

-- Daily scored candidates (output of the batch job)
CREATE TABLE query_scores (
  lang_region  TEXT,
  query_id     INT,
  query_norm   TEXT,
  score        REAL,            -- time-decayed popularity
  distinct_users BIGINT,
  flags        SMALLINT,        -- blocked, sensitive, trending
  PRIMARY KEY (lang_region, query_id)
);
```

The serving index is not a database table. It is an immutable binary file per shard:

```text
prefix_topk  (per language-region, per shard)
  key:   normalised prefix, up to 15 characters      e.g. "how to b"
  value: [(query_id, score)] x up to 10, sorted by score desc
plus
query_dictionary: query_id -> display text
blocklist_version: id of the filter list applied
```

Distinct-user counting uses a HyperLogLog sketch so the pipeline can enforce "at least 20 distinct users" without storing user IDs next to queries, which also limits privacy exposure.

## High-level design

```mermaid
flowchart LR
  U["Browser or app"] --> CDN["CDN cache"]
  CDN --> SS["Suggest service"]
  SS --> IX[("In-memory prefix shards")]
  SS --> TR[("Trending overlay")]
  U --> SR["Search service"]
  SR --> LOG["Query log stream"]
  LOG --> AGG["Stream aggregator"]
  AGG --> HB[("Hourly counts")]
  HB --> BUILD["Daily index builder"]
  BUILD --> OBJ[("Object storage snapshots")]
  OBJ --> IX
  AGG --> TR
```

There are two loops running at different speeds. The **serving loop** on the left answers requests from memory. The **data loop** turns submitted searches (not keystrokes; only completed searches count) into hourly counts, then into a daily index snapshot that serving nodes load. A fast side path feeds the trending overlay every few minutes.

```anim
{
  "type": "bars",
  "title": "Suggestion traffic at each stage",
  "unit": "req/s",
  "frames": [
    {
      "bars": [
        {
          "label": "Average",
          "value": 42000
        }
      ],
      "caption": "3.6 billion suggestion requests per day average about 42,000 per second."
    },
    {
      "bars": [
        {
          "label": "Average",
          "value": 42000
        },
        {
          "label": "Peak",
          "value": 125000
        }
      ],
      "highlight": [
        "Peak"
      ],
      "caption": "Peak is 3 times average: about 125,000 per second."
    },
    {
      "bars": [
        {
          "label": "Average",
          "value": 42000
        },
        {
          "label": "Peak",
          "value": 125000
        },
        {
          "label": "After caches",
          "value": 60000
        }
      ],
      "highlight": [
        "After caches"
      ],
      "caption": "Client and CDN caches absorb about half, so about 60,000 per second reach the service."
    },
    {
      "bars": [
        {
          "label": "Average",
          "value": 42000
        },
        {
          "label": "Peak",
          "value": 125000
        },
        {
          "label": "After caches",
          "value": 60000
        },
        {
          "label": "Pipeline input",
          "value": 7000
        }
      ],
      "highlight": [
        "Pipeline input"
      ],
      "caption": "Only submitted searches feed the data loop: about 7,000 per second."
    }
  ]
}
```

Notice the gap between the two loops: the serving loop takes about 60,000 requests per second at peak, nearly 9 times the pipeline input, so it only does memory lookups.

### Serving a keystroke

```mermaid
sequenceDiagram
  participant U as Client
  participant C as CDN
  participant S as Suggest service
  participant X as Prefix shard
  participant T as Trending overlay
  U->>U: debounce 80 ms, check local cache
  U->>C: GET /v1/suggest?q=how to b
  C->>S: cache miss, forward
  S->>S: normalise prefix, hash to shard 5
  S->>X: get top 10 for prefix how to b
  X-->>S: 10 query IDs with scores
  S->>T: get trending for prefix how to b
  T-->>S: 1 trending query
  S->>S: merge, filter blocklist, map IDs to text
  S-->>C: 200 with max-age 300
  C-->>U: suggestions
```

Notice that the service does exactly two memory lookups and a tiny merge. No counting and no sorting of large sets happen at request time. If the suggest service holds all shards locally (a 40 GB index fits on one large-memory host), the shard lookup is an in-process call; with more languages it becomes one network hop to a shard replica.

```anim
{
  "type": "graph",
  "title": "Serving the prefix how to b",
  "nodes": [
    {
      "id": "u",
      "label": "Client",
      "col": 0,
      "row": 1
    },
    {
      "id": "c",
      "label": "CDN",
      "col": 1,
      "row": 1
    },
    {
      "id": "s",
      "label": "Suggest service",
      "col": 2,
      "row": 1
    },
    {
      "id": "x",
      "label": "Prefix shard",
      "col": 3,
      "row": 0
    },
    {
      "id": "t",
      "label": "Trending overlay",
      "col": 3,
      "row": 2
    }
  ],
  "edges": [
    {
      "from": "u",
      "to": "c",
      "label": "GET suggest"
    },
    {
      "from": "c",
      "to": "s",
      "label": "miss"
    },
    {
      "from": "s",
      "to": "x",
      "label": "top 10"
    },
    {
      "from": "s",
      "to": "t",
      "label": "trending"
    }
  ],
  "frames": [
    {
      "active": [
        "u"
      ],
      "status": {
        "u": "debounce"
      },
      "caption": "The client waits out the debounce and misses its local cache."
    },
    {
      "active": [
        "u",
        "c"
      ],
      "edges": [
        [
          "u",
          "c"
        ]
      ],
      "status": {
        "c": "miss"
      },
      "caption": "The CDN has no fresh copy, so it forwards the request."
    },
    {
      "active": [
        "c",
        "s"
      ],
      "edges": [
        [
          "c",
          "s"
        ]
      ],
      "status": {
        "s": "shard 5"
      },
      "caption": "The service normalises the prefix and hashes it to shard 5."
    },
    {
      "active": [
        "s",
        "x"
      ],
      "edges": [
        [
          "s",
          "x"
        ]
      ],
      "status": {
        "x": "10 IDs"
      },
      "caption": "One memory lookup returns 10 query IDs with scores."
    },
    {
      "active": [
        "s",
        "t"
      ],
      "edges": [
        [
          "s",
          "t"
        ]
      ],
      "status": {
        "t": "1 query"
      },
      "caption": "A second lookup adds one trending query."
    },
    {
      "active": [
        "u",
        "c",
        "s"
      ],
      "edges": [
        [
          "u",
          "c"
        ],
        [
          "c",
          "s"
        ]
      ],
      "status": {
        "c": "max-age 300"
      },
      "caption": "The merged, filtered list goes back, and the CDN caches it for 300 seconds."
    }
  ]
}
```

Notice that nothing is counted or sorted on this path: two lookups and a small merge are the whole cost of a keystroke.

## Deep dives

### Trie versus prefix index

Autocomplete is the textbook use for a **trie**: a tree where each edge is a character and each path from the root spells a prefix. Finding all completions of `how to b` means walking 8 edges, then exploring the subtree below. Exploring the subtree on every request is too slow when it contains millions of queries, so the standard optimisation is to **store the top 10 completions at every node**. A lookup becomes: walk to the node, return its cached list.

```mermaid
flowchart TD
  R["root"] --> H["h"]
  H --> HO["ho: top 10 cached"]
  HO --> HOW["how: top 10 cached"]
  HOW --> HT["how to: top 10 cached"]
  HT --> HTB["how to b: top 10 cached"]
  HTB --> E1["how to boil eggs"]
  HTB --> E2["how to block a number"]
```

The diagram shows why the cached list matters. Without it, a request for `ho` would need to search everything below `ho`. With it, every prefix is one node visit.

Once each node stores its own top-k, notice that the tree structure is only used to find the node. A **prefix hash table** that maps the prefix string directly to its top-k list gives the same answer in one lookup. The comparison:

| Structure | Lookup | Memory | Sharding | Updates | Fits when |
|---|---|---|---|---|---|
| Trie with top-k per node | O(prefix length) pointer walk | Pointer-heavy, high per-node overhead | Hard: shard by subtree, and subtrees are very uneven (`s` versus `x`) | In-place updates need locking; rebuilding is simpler | Single-process, small corpus, or a library |
| Prefix hash table (prefix to top-k) | One hash lookup | Repeats prefix strings as keys, but keys are short | Easy: hash the full prefix, each request hits exactly one shard | Rebuild and swap | Large-scale serving, the choice here |
| Sorted list with range scan | Binary search, then scan | Compact | Range-partition by prefix | Rebuild | When you also need "all completions", for example a sorted set with `ZRANGEBYLEX` |
| Finite state transducer | O(prefix length) | Very compact; shares prefixes and suffixes | Build per shard | Immutable | Search-engine libraries, for example Lucene's completion suggester |

The decisive property of the prefix hash table is **sharding by the whole prefix**. `how to b` and `how to bo` hash to different shards, but each request names exactly one key, so it hits exactly one shard. A trie sharded by first letter would put every query starting with `s` on one overloaded shard.

The cost is that updating a single query's score means updating every prefix list that contains it. That is why we do not update in place. We rebuild the whole table offline and swap snapshots.

**Deep prefixes.** We only precompute up to 15 characters. For a longer prefix, the serving node takes the 15-character entry's list and filters it by the longer prefix. If fewer than 10 survive, it is acceptable to show fewer: at that depth the user has typed most of the query.

### The top-k aggregation pipeline

The pipeline turns raw searches into the prefix table. It has five stages.

**1. Collect.** The search service, not the suggest service, logs each submitted search: `(timestamp, lang_region, raw_query, user_hash)`. Logging keystrokes would count abandoned typing and inflate short prefixes. Events go onto a partitioned log, as described in [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md).

**2. Normalise and count (stream, every hour).** A stream job lowercases, trims and collapses whitespace, applies Unicode normalisation, drops queries that look like personal data (emails, phone numbers, long digit strings), and produces hourly counts per `(lang_region, query_norm)` along with a HyperLogLog sketch of distinct users.

**3. Score (batch, daily).** Combine the last 30 days of hourly counts with exponential time decay:

```text
score(q) = sum over hours h of count(q, h) * 0.5 ^ (age_in_days(h) / 7)
```

A 7-day half-life means a search from last week counts half as much as one today, and one from four weeks ago counts about one sixteenth. Drop queries with fewer than 20 distinct users. Apply the blocklist and safety classifiers. Assign each surviving query an integer ID.

**4. Expand and keep top-k (batch).** This is the expensive step. For each query, emit one row per prefix:

```python
# Pseudocode: prefix expansion with a bounded heap per prefix (map, combine, reduce)
def map_query(query_id, text, score, max_len=15):
    for i in range(1, min(len(text), max_len) + 1):
        yield text[:i], (score, query_id)

def reduce_prefix(prefix, scored_ids, k=10):
    return prefix, heapq.nlargest(k, scored_ids)   # keeps memory at O(k) per prefix
```

100 million queries times an average of about 15 prefixes each is roughly 1.5 billion rows. A **combiner** runs the same top-k on each mapper before the shuffle, so each mapper sends at most 10 entries per prefix instead of every row. This is exact: each query's full score lives on exactly one mapper, so any query in the global top 10 for a prefix must also be in its own mapper's local top 10. The shuffle shrinks dramatically for popular prefixes such as `h`, which would otherwise receive tens of millions of rows.

**5. Build and publish.** Group prefixes by `hash(prefix) mod 8`, write each shard as a sorted, immutable binary file with an index block (the same idea as an SSTable in [storage engines](../../lessons/08-storage-engines-and-indexes/index.md)), upload to object storage, then publish the manifest. Serving nodes download the new version in the background, verify the checksum, load it into memory next to the old one, and switch an atomic pointer. Old versions are kept for quick rollback.

```mermaid
flowchart LR
  L["Search logs"] --> N["Normalise and filter"]
  N --> H["Hourly counts"]
  H --> S["Decay-weighted scores"]
  S --> E["Expand to prefixes"]
  E --> K["Top 10 per prefix"]
  K --> B["Shard files and manifest"]
  B --> V["Serving nodes swap version"]
```

Every arrow in this pipeline is a batch boundary with a durable output, so any stage can be re-run. If a bad blocklist ships, rebuild from the stored hourly counts without touching the logs.

### Freshness and trending

A daily rebuild is too slow for news. When an event happens, people start searching for it within minutes, and the daily index will not know until tomorrow. Waiting for the next daily score is not acceptable, and rebuilding 40 GB every few minutes is wasteful.

The answer is a small **trending overlay**:

1. A stream job counts queries in 5-minute windows. To keep memory bounded on a high-cardinality stream, it can use a heavy-hitters algorithm (Space-Saving or a Count-Min sketch with a candidate heap) rather than an exact counter for every string.
2. It compares the latest window with the same query's baseline from the daily scores. A query whose recent rate is many times its baseline, and above a minimum volume, becomes trending.
3. Trending queries pass the same safety filters, plus a stricter check because trending content is what attackers target.
4. The overlay holds perhaps a few thousand queries, expanded to their prefixes. It is tiny and is pushed to all serving nodes every few minutes.
5. At serve time, merge the overlay's results into the top 10, for example by reserving up to 2 slots for trending queries.

This is a classic lambda-shaped design: an accurate, slow batch layer plus a fast, approximate speed layer, as covered in [distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md).

**CDN interaction.** A 5-minute `max-age` plus a 5-minute trending window means a trending suggestion can take up to about 15 minutes to reach every user, which matches the requirement. If faster is needed, shorten `max-age` only for responses where the overlay contributed.

### Safety and quality filters

Autocomplete suggestions are read as recommendations, so the filter step is a hard requirement, not a polish item.

- **Blocklists** of terms and patterns per language, applied in the pipeline and again at serve time, so an urgent addition takes effect in minutes without a rebuild.
- **Privacy floor.** The distinct-user threshold stops one person's unique query (their own address, a name plus an illness) from ever becoming a suggestion.
- **Manipulation resistance.** Bots can submit thousands of searches to push a suggestion. Count distinct users rather than raw searches, discount traffic flagged as automated, and require trending candidates to come from many networks.
- **Policy categories.** Sensitive topics (for example, suggestions that pair a person's name with an accusation) need human-reviewed policy, not just word lists.

## Bottlenecks and failure modes

- **Hot prefixes.** `a`, `h`, `w` are requested constantly. They are also the best-cached responses. Make sure the CDN and client caches catch them, and replicate the shard holding them.
- **Bad index push.** A corrupted or unfiltered snapshot is the worst failure, because it serves bad suggestions everywhere. Mitigate with checksums, automated sanity checks (size within 10% of the previous version, blocklist spot-checks), and a canary rollout to a few nodes before all of them, as in [deployment and safe evolution](../../lessons/25-deployment-and-evolution/index.md).
- **Memory doubling during swap.** Loading a new 5 GB shard beside the old one needs 10 GB briefly. Size hosts for two versions.
- **Pipeline delay.** If the daily build fails, serve yesterday's index. It is slightly stale but correct. Alert on index age.
- **Request storms.** Without debouncing, a client sends a request per keystroke and multiplies load. Server-side rate limits per client protect the service; see [load balancing and traffic management](../../lessons/12-load-balancing-and-traffic-management/index.md).
- **Tail latency.** At 20 ms p99, a garbage collection pause in the serving process shows up directly. Store the index off-heap or in a compact binary layout, and hedge requests to a second replica after a few milliseconds ([partial failure](../../lessons/16-partial-failure-timeouts-and-retries/index.md)).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Precomputed top-k per prefix | O(1) serving, predictable latency | Rebuild cost, staleness, memory per prefix | High QPS, popularity ranking |
| Search engine completion suggester | Ready-made, supports fuzzy matching | Less control over pipeline and ranking | Product catalogue or site search at moderate scale |
| Query the main search index per keystroke | Always fresh, supports infix | Far too slow and expensive per keystroke | Small datasets only |
| In-place trie updates | Real-time counts | Locking, contention, complex consistency | Rarely; prefer snapshot plus overlay |
| Daily batch plus trending overlay | Accurate base, fast news | Two code paths to maintain | Default here |
| Server-side personalisation | Richer suggestions | Breaks shared CDN caching, privacy exposure | When personal history is a core feature; otherwise merge on the client |

## Evolution

**At 10 times (more languages, regions and traffic).** Build one index per language and region in parallel. Give each a separate shard fleet, sized by its traffic. The pipeline's prefix expansion becomes the biggest batch job, so make it incremental: only re-score queries whose counts changed and patch the affected prefixes, then compact into a full snapshot weekly. Add hedged requests to protect the tail.

**At 100 times.** Popularity alone stops being good enough. Add a learned ranker that reorders the top 50 candidates per prefix using context (location, time of day, session history), keeping the precomputed lists as the candidate generator. Add fuzzy matching for typos with a finite-state approach. At this point the system is a small search engine of its own, and the offline pipeline is the main engineering investment.

## Interview walkthrough

| Minutes | Phase | What you do and say |
|---|---|---|
| 0 to 5 | Clarify | Prefix match only, top 10, popularity-ranked, per language. Ask about freshness (daily versus trending) and safety rules. |
| 5 to 10 | Estimate | 600M searches per day, 6 requests per search, 125k requests per second at peak, half absorbed by caches. Index about 40 GB. Conclude: in-memory lookup, offline aggregation. |
| 10 to 14 | API | Cacheable `GET /v1/suggest`. Client debounce, cancel and local filtering. |
| 14 to 19 | Data | Hourly counts, daily scores, immutable prefix-to-top-k shards and a manifest. |
| 19 to 26 | High level | Draw the serving loop and the data loop. Walk one keystroke through the sequence. |
| 26 to 40 | Deep dives | Trie versus prefix table and why the prefix table shards cleanly. Then the top-k pipeline with the combiner argument. Then trending. |
| 40 to 45 | Wrap up | Bad index pushes, hot prefixes, what changes at 10 times. |

Likely follow-up questions:

- **"Why not update counts in the trie in real time?"** Every search would update up to 15 prefix lists under locks at 7,000 searches per second, while serving 60,000 reads per second. Batch builds plus an overlay give the same user-visible freshness at a fraction of the complexity.
- **"How do you get the top 10 when data is split across many workers?"** Each query's total score lives in one worker, so each worker's local top 10 per prefix contains every global top-10 member it owns. Merge the local lists.
- **"How would you add personal suggestions?"** On the client: keep the user's last 100 searches locally, match the prefix and show up to 2 of them above the shared list. The shared response stays cacheable.

## Further reading

- [Elasticsearch reference: suggesters](https://www.elastic.co/guide/en/elasticsearch/reference/current/search-suggesters.html): the documentation for a production completion suggester, useful to compare a ready-made option with a custom pipeline.
- [Using Finite State Transducers in Lucene](https://blog.mikemccandless.com/2010/12/using-finite-state-transducers-in.html): a first-party explanation of the compact automaton structure behind Lucene's suggesters.
- [An Improved Data Stream Summary: The Count-Min Sketch and its Applications](https://doi.org/10.1016/j.jalgor.2003.12.001): the paper behind bounded-memory frequency counting for the trending path.
- [Redis ZRANGEBYLEX](https://redis.io/docs/latest/commands/zrangebylex/): shows how a sorted set can serve prefix range queries, the simple alternative for small corpora.
