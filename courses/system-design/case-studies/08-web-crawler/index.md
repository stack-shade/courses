---
title: "Design a web crawler"
slug: "08-web-crawler"
number: 8
level: "intermediate"
summary: "Crawl billions of pages a month without hurting any website: a host-partitioned URL frontier, robots.txt and politeness, fingerprint dedup and defences against crawler traps."
afterLesson: "16-partial-failure-timeouts-and-retries"
estimatedMinutes: 55
status: "review"
sources:
  - title: "RFC 9309: Robots Exclusion Protocol"
    url: "https://www.rfc-editor.org/rfc/rfc9309"
  - title: "Introduction to Information Retrieval, chapter 20: Web crawling and indexes"
    url: "https://nlp.stanford.edu/IR-book/html/htmledition/web-crawling-and-indexes-1.html"
  - title: "Detecting Near-Duplicates for Web Crawling (WWW 2007)"
    url: "https://research.google/pubs/detecting-near-duplicates-for-web-crawling/"
  - title: "Sitemaps XML protocol"
    url: "https://www.sitemaps.org/protocol.html"
  - title: "RFC 9110: HTTP Semantics"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
---

## The problem

A web crawler starts with a few seed URLs, downloads each page, extracts the links, and repeats. The core loop fits in ten lines of code:

```python
# Pseudocode: the naive crawler. Correct on a laptop, harmful at scale.
from collections import deque
queue, seen = deque(seeds), set(seeds)
while queue:
    url = queue.popleft()
    html = http_get(url)
    for link in extract_links(html, base=url):
        if link not in seen:
            seen.add(link)
            queue.append(link)
```

Scale this to billions of pages and every line breaks. `queue` and `seen` no longer fit in memory. Breadth-first order means that when you find a site with 50,000 links, you fire 50,000 requests at one small server in a row, which looks like a denial-of-service attack. `http_get` hangs forever on a server that accepts the connection and never answers. A calendar page with a "next month" link generates infinite unique URLs. Half the pages you download are copies of pages you already have.

A production crawler is defined by how it handles those problems: **politeness** (never overload a site, always obey its rules), the **URL frontier** (what to crawl next, at what rate), **deduplication** (of URLs and of content), and **traps**. This case study builds one for a search or dataset-building use case. It is a natural follow-on to [partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md), because a crawler talks to millions of servers it does not control, and every kind of partial failure shows up daily.

## Requirements

### Functional

- Given seed URLs and a scope (the whole web, or a set of domains), discover and fetch HTML pages.
- Store raw responses and extracted text, links and metadata for downstream indexing.
- Re-crawl pages on a schedule that reflects how often they change.
- Obey robots.txt (RFC 9309) and site-specific rate limits; identify the crawler with a clear user agent and a contact URL.
- Skip duplicate URLs and detect duplicate and near-duplicate content.
- Avoid crawler traps.

### Out of scope

Rendering JavaScript-heavy pages in a headless browser (discussed as an extension), indexing and ranking, and media files.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Throughput | 3 billion pages per 30-day cycle | Keeps a large index fresh |
| Politeness | At most 1 concurrent connection per host by default, with a delay between requests | Non-negotiable. A crawler that hurts sites gets blocked, and it is wrong to do. |
| Robustness | Survive malformed HTML, slow and hostile servers, and machine failures without losing frontier state | The web is adversarial and messy |
| Extensibility | New content types and processors plug in | Requirements change |
| Freshness | Important pages re-crawled within days, others within the cycle | Stale indexes return dead links |

## Estimates

All figures are illustrative assumptions. Method from [back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

**Assumptions**

- 3 billion pages fetched per 30 days.
- Average HTML size 100 KB uncompressed, about 25 KB compressed for storage.
- Average fetch time (DNS, connect, TLS, transfer) about 1 second, because the long tail of slow servers dominates.
- On average each page yields about 10 not-yet-seen URLs early in a crawl. The set of known URLs grows to about 10 times the pages crawled.

**Throughput**

- 3 × 10⁹ / 30 days = 100 million pages per day ≈ 1,160 pages per second. Plan for **2,000 pages per second** to cover retries, re-crawls and catch-up after outages.
- Concurrent fetches, by Little's law (concurrency = arrival rate × time in system): 2,000 per second × 1 s = **2,000 fetches in flight**. With asynchronous I/O at 500 concurrent fetches per node, that is 4 nodes of pure fetching. Parsing, dedup and storage need more, so plan around 20 to 30 crawler nodes.

**Bandwidth**

- 2,000 × 100 KB = 200 MB/s ≈ 1.6 Gbit/s of inbound HTML before transfer compression. Significant but ordinary for a data centre.

**Storage**

- 100M pages per day × 25 KB = 2.5 TB per day, about 75 TB per 30-day cycle. Keeping 3 cycles of history: about 225 TB before replication, in object storage.

**Frontier and seen-set**

- Known URLs: about 30 billion. At an average of 100 bytes each, the frontier's URL data is about 3 TB. It must live on disk with an in-memory head.
- Seen-URL set with 8-byte fingerprints: 30 × 10⁹ × 8 B = 240 GB. Split across 30 nodes, that is 8 GB each, which fits in memory.
- Alternative: a Bloom filter at a 1% false-positive rate needs about 9.6 bits per URL: 30 × 10⁹ × 9.6 / 8 ≈ 36 GB in total. A false positive means a URL is wrongly skipped, which is tolerable for a crawler.

**Politeness arithmetic**

- If each host gets at most one request every 5 seconds on average, then to sustain 2,000 pages per second the frontier must have **at least 2,000 × 5 = 10,000 different hosts** with ready URLs at every moment.
- A large site with 1 million pages at one page per 5 seconds takes 5 million seconds, about **58 days**, longer than the cycle. Big sites need a higher, measured per-host rate (many large sites can easily take several requests per second) or an explicit crawl rate agreed through their crawl-rate settings.

**What the numbers tell us**

1. The bottleneck is not CPU or bandwidth. It is **politeness**: how many distinct hosts you can keep busy at once.
2. The frontier and the seen-set are too big for one machine and must be partitioned.
3. Most of the engineering goes into scheduling, not fetching.

## API

A crawler is an internal system, so its API is used by operators and downstream pipelines rather than end users.

### Operator API

```http
POST /v1/crawls
Content-Type: application/json

{
  "name": "news-refresh-2026-12",
  "seeds": ["https://example.org/", "https://example.net/sitemap.xml"],
  "scope": { "domains": ["example.org", "example.net"], "maxDepth": 12 },
  "maxPages": 5000000,
  "defaultHostDelaySeconds": 5,
  "userAgent": "ExampleBot/2.1 (+https://bot.example.com/about)"
}
```

```http
HTTP/1.1 202 Accepted
{ "crawlId": "cr_5512", "status": "starting" }
```

```http
GET /v1/crawls/cr_5512/stats
-> { "fetchedPerSecond": 1874, "frontierSize": 412000000,
     "activeHosts": 11240, "errorsByType": { "timeout": 0.021, "http5xx": 0.008 } }

PUT /v1/hosts/example.org/policy
{ "maxRequestsPerSecond": 0.2, "paused": false }
```

The host-policy endpoint matters operationally: when a site owner emails the contact address in the user agent asking you to slow down, an operator must be able to act in minutes.

### Internal frontier contract

```text
frontier.lease(worker_id, max=100)
  -> [{url, url_fp, host, priority, lease_until}]   -- only URLs whose host is ready now
frontier.complete(url_fp, outcome, http_status, fetch_ms, next_crawl_at)
frontier.add(urls[], source_url_fp, depth)          -- idempotent by url_fp
```

Leases, not pops: if a worker dies holding a URL, the lease expires and the URL becomes available again. This is the at-least-once pattern from [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md).

### Output

Each fetch produces a record in a WARC-style container file (the standard web archive format) in object storage, plus an event for downstream consumers:

```json
{
  "type": "PageFetched",
  "url": "https://example.org/guides/caching",
  "urlFp": "9f2c4a1b77e0d3a5",
  "status": 200,
  "fetchedAt": "2026-11-30T09:15:02Z",
  "contentHash": "sha256:4be1...",
  "simhash": "b3a1c09e44f2d781",
  "warc": "s3://crawl/2026/11/30/node-07/part-00412.warc.gz",
  "offset": 18822144,
  "outLinks": 57
}
```

## Data model

```sql
-- Per-URL state, partitioned by host hash so a host's URLs live together
CREATE TABLE url_state (
  url_fp         BIGINT PRIMARY KEY,   -- 64-bit fingerprint of the normalised URL
  url            TEXT NOT NULL,
  host           TEXT NOT NULL,
  depth          SMALLINT,
  priority       REAL,
  status         SMALLINT,             -- new, leased, fetched, failed, excluded
  last_fetch_at  TIMESTAMP,
  next_fetch_at  TIMESTAMP,
  etag           TEXT,
  last_modified  TEXT,
  content_hash   BYTEA,                -- exact duplicate detection
  simhash        BIGINT,               -- near-duplicate detection
  fail_count     SMALLINT DEFAULT 0
);

-- Per-host state: politeness and robots
CREATE TABLE host_state (
  host               TEXT PRIMARY KEY,
  ip                 INET,
  dns_expires_at     TIMESTAMP,
  robots_body        BYTEA,
  robots_fetched_at  TIMESTAMP,
  robots_status      SMALLINT,          -- ok, unavailable_4xx, unreachable_5xx
  min_delay_ms       INT,
  next_allowed_at    TIMESTAMP,
  error_rate         REAL,
  pages_this_cycle   INT,
  page_budget        INT               -- trap defence
);
```

Raw content does not go into these tables. It goes into large append-only container files (about 1 GB each) in object storage, referenced by file and offset. Small objects per page would mean billions of tiny files, which object stores handle poorly and bill per request; see [blob storage](../../lessons/15-blob-storage-search-and-specialized-stores/index.md).

**Partition by host.** Every table above is partitioned by `hash(host)` using consistent hashing (see [partitioning](../../lessons/10-partitioning-and-sharding/index.md)). One node owns all URLs and all state for a host. That makes politeness a local decision with no cross-node coordination, and it makes the seen-set check local too, because a URL's fingerprint lives on the node that owns its host.

## High-level design

```mermaid
flowchart LR
  SEED["Seeds and sitemaps"] --> FR["URL frontier"]
  FR --> FW["Fetch workers"]
  FW --> DNS["DNS cache"]
  FW --> RB["Robots cache"]
  FW --> WEB["Websites"]
  FW --> ST[("Object storage")]
  FW --> PA["Parser"]
  PA --> DD["Dedup and filters"]
  DD --> RT["Router by host hash"]
  RT --> FR
  PA --> EV["PageFetched events"]
```

Follow the loop. The frontier hands out URLs whose host is ready to be contacted. Fetch workers resolve DNS from a local cache, check robots rules, download with strict timeouts and store the response. The parser extracts links and text. Links are normalised, fingerprinted and deduplicated, then routed to the node that owns their host, where they enter the frontier. Events go to downstream indexers.

Each crawler node runs all of these components for the hosts it owns. Cross-node traffic is only the batched routing of discovered links to their owner.

```anim
{
  "type": "graph",
  "title": "One URL around the crawl loop",
  "nodes": [
    {
      "id": "fr",
      "label": "Frontier",
      "col": 0,
      "row": 1
    },
    {
      "id": "fw",
      "label": "Fetch worker",
      "col": 1,
      "row": 1
    },
    {
      "id": "rb",
      "label": "Robots cache",
      "col": 1,
      "row": 0
    },
    {
      "id": "dn",
      "label": "DNS cache",
      "col": 1,
      "row": 2
    },
    {
      "id": "web",
      "label": "Website",
      "col": 2,
      "row": 1
    },
    {
      "id": "st",
      "label": "Object storage",
      "col": 3,
      "row": 0
    },
    {
      "id": "pa",
      "label": "Parser",
      "col": 3,
      "row": 1
    },
    {
      "id": "dd",
      "label": "Dedup",
      "col": 4,
      "row": 1
    },
    {
      "id": "rt",
      "label": "Router",
      "col": 4,
      "row": 2
    }
  ],
  "edges": [
    {
      "from": "fr",
      "to": "fw",
      "label": "lease"
    },
    {
      "from": "fw",
      "to": "rb"
    },
    {
      "from": "fw",
      "to": "dn"
    },
    {
      "from": "fw",
      "to": "web",
      "label": "GET"
    },
    {
      "from": "fw",
      "to": "st"
    },
    {
      "from": "fw",
      "to": "pa"
    },
    {
      "from": "pa",
      "to": "dd",
      "label": "links"
    },
    {
      "from": "dd",
      "to": "rt"
    },
    {
      "from": "rt",
      "to": "fr",
      "label": "by host"
    }
  ],
  "frames": [
    {
      "active": [
        "fr",
        "fw"
      ],
      "edges": [
        [
          "fr",
          "fw"
        ]
      ],
      "status": {
        "fr": "host ready"
      },
      "caption": "The frontier leases a URL only for a host whose delay has passed."
    },
    {
      "active": [
        "fw",
        "rb",
        "dn"
      ],
      "edges": [
        [
          "fw",
          "rb"
        ],
        [
          "fw",
          "dn"
        ]
      ],
      "status": {
        "rb": "allowed"
      },
      "caption": "The worker checks cached robots rules and resolves DNS from a local cache."
    },
    {
      "active": [
        "fw",
        "web"
      ],
      "edges": [
        [
          "fw",
          "web"
        ]
      ],
      "status": {
        "web": "200 or 304"
      },
      "caption": "It downloads with strict timeouts; the average fetch takes about 1 second."
    },
    {
      "active": [
        "fw",
        "st",
        "pa"
      ],
      "edges": [
        [
          "fw",
          "st"
        ],
        [
          "fw",
          "pa"
        ]
      ],
      "status": {
        "st": "25 KB"
      },
      "caption": "The page is stored, about 25 KB compressed, and handed to the parser."
    },
    {
      "active": [
        "pa",
        "dd"
      ],
      "edges": [
        [
          "pa",
          "dd"
        ]
      ],
      "status": {
        "dd": "seen?"
      },
      "caption": "Extracted links are normalised and checked against 8-byte fingerprints in the seen-set."
    },
    {
      "active": [
        "dd",
        "rt",
        "fr"
      ],
      "edges": [
        [
          "dd",
          "rt"
        ],
        [
          "rt",
          "fr"
        ]
      ],
      "status": {
        "fr": "new URLs"
      },
      "caption": "New links go to the node that owns their host and join its frontier."
    }
  ]
}
```

Notice that the loop closes on the frontier: at 2,000 pages per second and about 10 new URLs per page early on, the frontier grows far faster than it drains.

### One fetch cycle

```mermaid
sequenceDiagram
  participant F as Frontier
  participant W as Fetch worker
  participant R as Robots cache
  participant D as DNS cache
  participant S as Website
  participant O as Object storage
  W->>F: lease(max 100)
  F-->>W: URLs for ready hosts
  W->>R: is path allowed for host?
  R-->>W: allowed, delay 5 s
  W->>D: resolve host
  D-->>W: IP from cache
  W->>S: GET with If-None-Match and timeouts
  S-->>W: 200 with body, or 304 Not Modified
  W->>O: append record to container file
  W->>F: complete(status, fetch time, next crawl time)
  F->>F: set host next_allowed_at
```

Notice the conditional request. On a re-crawl, the worker sends the stored `ETag` (and `Last-Modified`) so an unchanged page returns `304 Not Modified` with no body, as defined in [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110). Also notice that completion sets the host's next allowed time, which is how the frontier enforces politeness.

## Deep dives

### Politeness and robots.txt

Politeness has two parts: obeying what a site asks, and not overloading what it did not ask about.

**robots.txt.** Before fetching any URL on a host, fetch `/robots.txt` and follow the rules for your user agent. Key points from RFC 9309:

- Rules are `Allow` and `Disallow` path prefixes grouped by `User-agent`. The most specific (longest) matching rule wins. If an allow and a disallow rule match equally, allow wins.
- **Status handling.** If robots.txt returns a 4xx "unavailable" status (for example 404), the crawler may access any resource. If it returns a 5xx status or is unreachable, the crawler must assume complete disallow. That second rule is easy to get backwards, and it protects struggling servers.
- **Caching.** Crawlers should not use a cached robots.txt for more than 24 hours, except when it is unreachable.
- **Limits.** Crawlers must parse at least the first 500 KiB, and should follow up to 5 redirects to find the file.
- `Crawl-delay` is a widely seen extension that is **not** part of RFC 9309. Many crawlers honour it anyway as a signal of what the site wants.

The robots cache lives on the node that owns the host, keyed by host, and is refreshed when older than 24 hours. Because each host has one owner, robots.txt is fetched once per host per day, not once per worker.

**Rate per host.** Even when robots.txt says nothing, apply defaults:

- One connection per host at a time.
- A delay between requests: the larger of the site's requested delay, a configured minimum (say 1 to 5 seconds), and a multiple of the last response time. A classic heuristic from the Mercator crawler, described in the IR textbook chapter, is to wait about 10 times as long as the last fetch took. A slow server gets fewer requests automatically.
- **Back off on distress.** On `429 Too Many Requests` (RFC 6585) or `503 Service Unavailable` (RFC 9110), honour the `Retry-After` header if present, and otherwise back off exponentially with jitter, as in [the timeouts and retries lesson](../../lessons/16-partial-failure-timeouts-and-retries/index.md). A per-host circuit breaker stops all fetches to a host whose error rate spikes, and probes again later.
- **Shared IPs.** Thousands of small sites can share one server IP. Apply a second, looser limit per IP so that crawling 1,000 virtual hosts on one machine does not add up to an overload.

**Timeouts.** Every fetch has a connect timeout (for example 5 seconds), a total timeout (for example 30 seconds) and a maximum body size (for example 10 MB). Without a total timeout, a server that sends one byte every 20 seconds holds a connection slot forever. This "slow drip" is a common trap.

### The URL frontier

The frontier decides two things: **priority** (which URLs matter most) and **politeness** (when each host may be contacted). A single priority queue cannot do both, because the highest-priority URLs often cluster on the same few hosts. The classic design, from the Mercator crawler and described in the IR textbook, splits the frontier into two layers.

```mermaid
flowchart LR
  IN["New URLs"] --> P["Prioritiser"]
  P --> F1["Front queue: high"]
  P --> F2["Front queue: medium"]
  P --> F3["Front queue: low"]
  F1 --> BS["Biased selector"]
  F2 --> BS
  F3 --> BS
  BS --> B["Back queues, one host each"]
  B --> HP["Heap by next allowed time"]
  HP --> W["Fetch workers"]
```

How it works:

1. **Front queues (priority).** The prioritiser scores each URL, for example from the page's estimated importance, how often it changes, and its depth, and puts it in one of F front queues.
2. **Back queues (politeness).** There are B back queues. Each holds URLs from **exactly one host**. A table maps host to back queue.
3. **Refill.** When a back queue empties, the selector pulls from the front queues, biased toward high priority, until it finds a URL for a host that does not already have a back queue, assigns that host to the empty queue, and moves the host's waiting URLs in.
4. **Heap.** A min-heap holds one entry per back queue, keyed by the earliest time that host may be contacted again.
5. **Lease.** A worker pops the heap top, waits until its time if needed, takes the head URL from that back queue, fetches it, and pushes the queue back onto the heap with `now + delay`.

```anim
{
  "type": "table",
  "title": "The heap releases the earliest ready host",
  "columns": [
    "host",
    "next allowed",
    "queue head"
  ],
  "frames": [
    {
      "rows": [
        [
          "a.example",
          "t=0 s",
          "/news/1"
        ],
        [
          "b.example",
          "t=2 s",
          "/p/7"
        ],
        [
          "c.example",
          "t=3 s",
          "/blog"
        ],
        [
          "d.example",
          "t=6 s",
          "/"
        ]
      ],
      "highlightRows": [
        0
      ],
      "caption": "Ordered by next allowed time, a.example is at the top and ready now."
    },
    {
      "rows": [
        [
          "b.example",
          "t=2 s",
          "/p/7"
        ],
        [
          "c.example",
          "t=3 s",
          "/blog"
        ],
        [
          "a.example",
          "t=5 s",
          "/news/2"
        ],
        [
          "d.example",
          "t=6 s",
          "/"
        ]
      ],
      "highlight": [
        [
          2,
          1
        ]
      ],
      "caption": "A worker fetches /news/1; a.example goes back into the heap at t=5 s."
    },
    {
      "rows": [
        [
          "c.example",
          "t=3 s",
          "/blog"
        ],
        [
          "a.example",
          "t=5 s",
          "/news/2"
        ],
        [
          "d.example",
          "t=6 s",
          "/"
        ],
        [
          "b.example",
          "t=7 s",
          "/p/8"
        ]
      ],
      "highlight": [
        [
          3,
          1
        ]
      ],
      "caption": "At t=2 s, b.example is ready; it is fetched and pushed back to t=7 s."
    },
    {
      "rows": [
        [
          "c.example",
          "t=3 s",
          "/blog"
        ],
        [
          "a.example",
          "t=5 s",
          "/news/2"
        ],
        [
          "d.example",
          "t=6 s",
          "/"
        ],
        [
          "b.example",
          "t=7 s",
          "/p/8"
        ]
      ],
      "highlightRows": [
        0
      ],
      "caption": "No host is contacted before its 5 s delay ends, and the next ready host waits on top."
    }
  ]
}
```

Notice that the heap interleaves hosts instead of draining one: that is why 2,000 fetches per second with a 5-second delay need at least 10,000 ready hosts.

A common rule of thumb from the same source is to have about three times as many back queues as fetch threads, so there are always ready hosts. In our numbers, with 2,000 fetches in flight and a 5-second delay, we need at least 10,000 hosts ready, so 10,000 to 30,000 back queues across the cluster.

**Disk-backed.** Only the heads of the queues live in memory. Each queue is a file of URLs on local disk, appended at the tail and read in blocks at the head, so a frontier of 30 billion URLs needs memory only for queue heads and the heap.

**Re-crawl scheduling.** After a fetch, compute `next_fetch_at` from how often the page has changed. If the last 3 fetches found the content unchanged, double the interval, up to the cycle length; if it changed, halve it, down to a minimum such as 1 day for important pages. Sitemaps can provide `lastmod` hints. The scheduler re-injects due URLs into the front queues.

### Deduplication with fingerprints

Duplicates come in three kinds, each with its own check.

**1. Duplicate URLs.** The same page has many spellings. Normalise before fingerprinting:

| Raw | Normalised | Rule |
|---|---|---|
| `HTTP://Example.ORG:80/a` | `http://example.org/a` | Lowercase scheme and host, drop default port |
| `https://example.org/a#section-2` | `https://example.org/a` | Drop fragment |
| `https://example.org/a/./b/../c` | `https://example.org/a/c` | Resolve dot segments |
| `https://example.org/p?utm_source=x&id=7` | `https://example.org/p?id=7` | Drop known tracking parameters |
| `https://example.org/p?b=2&a=1` | `https://example.org/p?a=1&b=2` | Sort query parameters (only when it is safe for the site) |

Then hash the normalised URL to a 64-bit fingerprint and check the seen-set on the owning node. With 30 billion URLs and a 64-bit hash, the chance of any collision is not negligible (the birthday bound puts the expected number of colliding pairs at roughly 30 × 10⁹ squared divided by 2⁶⁵, about 24). A handful of skipped URLs is acceptable for a crawler; use 128 bits if it is not. Also respect `rel="canonical"` hints, which tell you the site's preferred URL.

**2. Exact duplicate content.** Mirrors and URL variants serve byte-identical bodies. Hash the normalised content (for example SHA-256 of the extracted text) and look it up in a content-hash index. If found, store a pointer instead of a second copy and lower the priority of that URL pattern.

**3. Near-duplicate content.** Pages that differ only by a timestamp, an ad or a counter defeat exact hashing. Use **SimHash**: split the text into features (for example overlapping word shingles), hash each to 64 bits, add or subtract each feature's weight for every bit position depending on whether that bit is 1 or 0, and keep the sign of each position. Similar documents produce fingerprints that differ in only a few bits. Manku, Jain and Das Sarma reported that, for 8 billion pages with 64-bit SimHash fingerprints, treating pages within a Hamming distance of 3 as near-duplicates worked well, and they showed how to find such matches quickly using several permuted, sorted tables of fingerprints.

```mermaid
flowchart TD
  L["Discovered link"] --> N["Normalise URL"]
  N --> U{"URL fingerprint seen?"}
  U -->|"Yes"| X["Drop"]
  U -->|"No"| Q["Add to frontier"]
  Q --> FE["Fetch page"]
  FE --> C{"Content hash seen?"}
  C -->|"Yes"| PTR["Store pointer, lower pattern priority"]
  C -->|"No"| S{"SimHash within 3 bits?"}
  S -->|"Yes"| ND["Mark near-duplicate"]
  S -->|"No"| K["Keep and parse links"]
```

The diagram shows the two checkpoints: URL dedup happens before fetching (cheap, saves bandwidth), content dedup happens after (catches what URL rules miss). Near-duplicate rates per host also feed trap detection.

### Crawler traps

A crawler trap is any structure that generates an unbounded number of URLs with little new content. Some are accidental, some deliberate.

| Trap | Example | Defence |
|---|---|---|
| Infinite calendars | `/calendar?month=2026-12`, next month link forever | Per-host page budget; detect date-like parameters that increment |
| Session IDs in URLs | `/page;jsessionid=A81F...` on every link | Strip known session parameters; detect parameters whose value changes on every fetch of the same page |
| Faceted navigation | `?color=red&size=m&sort=price&page=4` in every combination | Cap distinct query-parameter combinations per path; deprioritise deep parameter sets |
| Path loops | `/a/b/a/b/a/b/...` from relative links or symlinks | Maximum URL length (for example 2,048 characters), maximum path depth, detect repeated path segments |
| Soft 404s | Every unknown URL returns 200 with "not found" text | Fetch a random nonsense URL per host; if it returns 200, compare SimHash with that template |
| Slow-drip servers | One byte every few seconds | Total fetch timeout and minimum transfer rate |
| Generated link farms | Endless pages of random words linking to each other | Low content quality score and low inbound links from other hosts reduce priority |

The general defence is **budgets plus feedback**. Give each host a page budget proportional to its importance (for example derived from how many other hosts link to it). Track per-host signals, such as the near-duplicate rate, the share of URLs with very long query strings, and the yield of new unique content. When signals look like a trap, lower that host's or path pattern's priority rather than banning it outright, because legitimate sites also have calendars and filters.

## Bottlenecks and failure modes

- **Too few ready hosts.** If the frontier is dominated by a few big sites, politeness throttles throughput and workers sit idle. Monitor active-host count and ensure the prioritiser keeps host diversity.
- **DNS.** Each new host needs a lookup, and public resolvers rate-limit. Run a local caching resolver per node, respect DNS TTLs, and prefetch DNS for hosts about to reach the head of their queue. See [caching](../../lessons/13-caching/index.md).
- **Node failure.** A crashed node's hosts move to other nodes through consistent hashing. Frontier files and seen-sets must be durable (replicated disk or periodic snapshots to object storage plus a log of additions) so the new owner resumes instead of re-crawling from scratch. Leased URLs expire and are re-issued, so a page may be fetched twice; downstream consumers dedupe by URL fingerprint and fetch time.
- **Hot host after rebalance.** Moving a host must move its politeness state too, or the new owner may start fetching immediately and double the rate briefly. Carry `next_allowed_at` with the host.
- **Storage write amplification.** Many small appends to object storage are slow and expensive. Buffer records locally and upload in 1 GB container files.
- **Parsing failures.** Malformed HTML, huge pages and unusual encodings crash parsers. Run parsing in isolated worker processes with memory limits, and send failures to a dead-letter queue for inspection.
- **Being blocked.** If sites block the crawler, coverage drops silently. Track per-host 403 and CAPTCHA rates. The fix is better behaviour and a clear contact page, never evasion.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Partition by host | Local politeness and dedup, no coordination | Big hosts make one node hot; rebalancing moves state | Default for broad crawls |
| Partition by URL hash | Even load | Politeness needs a global rate limiter per host | Narrow crawls of a few large sites with explicit permission for high rates |
| Exact seen-set of fingerprints | No false skips, supports deletes | 240 GB across the cluster | Default when memory allows |
| Bloom filter seen-set | About 36 GB at 1% false positives | Skips some new URLs, no deletes | Memory-constrained crawls where missing 1% is acceptable |
| BFS order | Simple, finds important pages early in practice | No notion of change rate or importance | Small crawls |
| Prioritised frontier | Spends budget where it matters | Needs importance and change estimates | Large or continuous crawls |
| Plain HTTP fetch | Cheap: about 1 second and little CPU per page | Misses content that only appears after JavaScript runs | Most pages |
| Headless browser rendering | Sees JavaScript-built content | Ten times or more CPU and time per page | A selected subset of pages that need it |

## Evolution

**At 10 times (30 billion pages per cycle, 20,000 pages per second).** Politeness needs at least 100,000 ready hosts at all times, so host diversity in the frontier becomes the main tuning problem. Move to a multi-region fleet that crawls hosts from a region near them, cutting latency and cross-region bandwidth (see [multi-region architecture](../../lessons/26-multi-region-architecture/index.md)). The seen-set grows to 2.4 TB, so either more nodes or a tiered design with a Bloom filter in memory and exact fingerprints on SSD.

**At 100 times.** The crawl becomes continuous rather than cycle-based, driven by change prediction per URL. Push-based discovery protocols, where sites notify crawlers of changes, and sitemaps replace much blind re-crawling. A rendering tier for JavaScript-heavy pages becomes its own large fleet with its own scheduler. Cost modelling (see [capacity and cost modelling](../../lessons/28-capacity-and-cost-modeling/index.md)) decides which pages deserve rendering.

## Interview walkthrough

| Minutes | Phase | What you do and say |
|---|---|---|
| 0 to 5 | Clarify | Purpose (search index or dataset), scale (3 billion pages per month), HTML only, re-crawl needed, robots.txt mandatory. Ask about JavaScript rendering. |
| 5 to 10 | Estimate | 1,160 pages per second, plan 2,000. Little's law gives 2,000 fetches in flight. 2.5 TB per day. 30 billion known URLs. Politeness needs 10,000 ready hosts. Conclude: the scheduler is the hard part. |
| 10 to 14 | API | Operator API for crawls and host policy. Internal lease and complete contract. PageFetched output. |
| 14 to 19 | Data | url_state and host_state partitioned by host hash; content in container files in object storage. |
| 19 to 26 | High level | Draw the loop. Walk one fetch cycle including robots, DNS, conditional GET and completion. |
| 26 to 40 | Deep dives | Front and back queues with the heap. robots.txt status rules. URL normalisation and fingerprints, then SimHash. Traps and budgets. |
| 40 to 45 | Wrap up | Node failure and lease expiry, too few ready hosts, what changes at 10 times. |

Likely follow-up questions:

- **"How do you make sure two workers never hit the same host at once?"** All URLs for a host live on one node, in one back queue, and the heap only releases a queue after its delay. No cross-node coordination is needed.
- **"robots.txt times out. Do you crawl the site?"** No. Unreachable or 5xx means assume complete disallow, then retry robots.txt later.
- **"How do you detect that two different URLs are the same article?"** Exact content hash for identical bodies, SimHash with a small Hamming distance for near-identical ones, and the page's canonical link as a hint.

## Further reading

- [RFC 9309: Robots Exclusion Protocol](https://www.rfc-editor.org/rfc/rfc9309): the standard for robots.txt, including the status-code, caching and size rules used above.
- [Introduction to Information Retrieval, chapter 20](https://nlp.stanford.edu/IR-book/html/htmledition/web-crawling-and-indexes-1.html): a clear university-textbook treatment of crawler architecture and the front and back queue frontier.
- [Detecting Near-Duplicates for Web Crawling](https://research.google/pubs/detecting-near-duplicates-for-web-crawling/): the paper that applies SimHash at billions-of-pages scale and explains fast Hamming-distance lookup.
- [Sitemaps XML protocol](https://www.sitemaps.org/protocol.html): how sites tell crawlers which URLs exist and when they changed.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): conditional requests, 304 Not Modified, 503 and Retry-After. (429 is defined separately in RFC 6585.)
