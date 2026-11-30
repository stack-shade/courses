---
title: "Design a URL shortener"
slug: "01-url-shortener"
number: 1
level: "beginner"
summary: "Turn long links into short codes and redirect billions of clicks fast, with unique code generation, caching and click analytics."
afterLesson: "05-api-design"
estimatedMinutes: 45
status: "review"
sources:
  - title: "RFC 9110: HTTP Semantics (redirect status codes)"
    url: "https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx"
  - title: "RFC 4648: The Base16, Base32, and Base64 Data Encodings"
    url: "https://www.rfc-editor.org/rfc/rfc4648"
  - title: "Snowflake: Twitter's original ID generation service (archived repository)"
    url: "https://github.com/twitter-archive/snowflake"
  - title: "OWASP Unvalidated Redirects and Forwards Cheat Sheet"
    url: "https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html"
  - title: "Google Safe Browsing APIs"
    url: "https://developers.google.com/safe-browsing"
---

## The problem

A marketing team pastes a 180-character tracking link into a text message. The link wraps across three lines, gets cut by the phone, and half the recipients land on an error page. They want something like `https://sho.rt/aZ3kP9q` instead: short, safe to paste anywhere, and still pointing at the long URL.

A URL shortener does two jobs:

1. **Create**: take a long URL and hand back a short code that is unique forever (or until it expires).
2. **Redirect**: when anyone opens the short URL, answer with an HTTP redirect to the long URL, fast.

It looks like a toy. It is a good first case study because almost every big idea in this course shows up in a small, clear form: an API with idempotent writes ([API design](../../lessons/05-api-design/index.md)), unique ID generation, a read-heavy workload that lives or dies by its cache ([Caching](../../lessons/13-caching/index.md)), partitioning by key ([Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md)), and an analytics pipeline that must never slow down the hot path ([Asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md)).

We will follow the design review method from [The design review framework](../../lessons/29-the-design-review-framework/index.md): clarify, estimate, API, data, high-level design, deep dives, wrap-up.

## Requirements

Start by asking questions. In an interview, the interviewer answers; in real life, the product owner does. Here are reasonable answers.

### Functional requirements

- A user (signed in or anonymous) submits a long URL and receives a short URL.
- Optional custom alias, for example `sho.rt/spring-sale`.
- Optional expiry time. After it, the short URL returns "gone".
- Opening a short URL redirects to the long URL.
- The owner can see click counts per day, and can disable a link.

### Out of scope (say it out loud)

- Editing the destination of an existing link. This keeps caching simple. We discuss it in Evolution.
- Full user accounts, billing, and teams. We assume an auth service exists.
- Real-time per-click dashboards. Counts may lag by a few minutes.

### Non-functional requirements

| Attribute | Target | Why |
|---|---|---|
| Redirect latency | p99 under 20 ms at our servers (excluding the client's network) | A slow redirect delays every page view behind it |
| Redirect availability | 99.99% (about 4.3 minutes of downtime a month) | A broken short link breaks every place it was printed |
| Create availability | 99.9% | Creating is less urgent; users can retry |
| Durability | A created link is never lost | Links live in printed flyers and old emails |
| Uniqueness | Two long URLs never get the same code | A wrong redirect is a security bug, not just a bug |
| Predictability | Codes should not be easy to enumerate | Stops people scraping every private link |
| Analytics freshness | Within 5 minutes | Dashboards, not billing |

The riskiest requirement is uniqueness under concurrency, followed by redirect latency at peak. Everything else is ordinary.

## Estimates

All numbers below are illustrative assumptions, stated so you can redo the math with your own. The method is from [Back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

**Assumptions**

- 100 million new links per month.
- Read-to-write ratio of 100:1, so 10 billion redirects per month.
- Peak traffic is 5 times the average.
- Links are kept for 5 years by default.
- One month is about 2.6 million seconds (30 × 86,400 = 2,592,000).

**Write rate**

- 100,000,000 / 2,592,000 s ≈ **39 creates/s** on average.
- Peak: 39 × 5 ≈ **200 creates/s**.

**Read rate**

- 10,000,000,000 / 2,592,000 s ≈ **3,860 redirects/s** on average.
- Peak: 3,860 × 5 ≈ **19,300 redirects/s**, call it 20,000/s.

**Storage**

- Links over 5 years: 100 M × 12 × 5 = **6 billion links**.
- Per link: code (8 bytes), long URL (about 150 bytes on average, up to a 2,048-byte cap), owner, timestamps, flags, plus index overhead. Budget **500 bytes**.
- 6 B × 500 B = **3 TB** of link data. With 3 replicas, **9 TB**. This fits on a handful of database nodes; it does not need exotic storage.

**Code length**

Base62 uses `0-9`, `a-z`, `A-Z`.

| Length | Possible codes | Enough for 6 B links? |
|---|---|---|
| 6 | 62^6 ≈ 56.8 billion | Yes, about 9× headroom |
| 7 | 62^7 ≈ 3.52 trillion | Yes, about 580× headroom |
| 8 | 62^8 ≈ 218 trillion | Far more than needed |

Six characters would technically fit. We choose **7** because the extra space makes random codes sparse: only 6 B / 3.52 T ≈ 0.17% of the space is used, so a guessed code almost never hits a real link, and a random code almost never collides.

**Bandwidth**

- A redirect response is roughly 300 to 500 bytes (status line, `Location` header, a few other headers).
- 20,000/s × 500 B = **10 MB/s** outbound at peak. Small.

**Cache memory**

- Reads follow a power law: a small share of links get most clicks. Assume the hottest 10 million links serve most redirects on a given day.
- 10 M × (code + URL + overhead ≈ 300 B) = **3 GB**. This fits in memory on one cache node; we will run a small cluster for availability.

**Click events**

- 10 B clicks/month ≈ 333 M clicks/day. At about 200 bytes per raw event, that is **67 GB/day** of raw events. Raw events go to cheap storage; the dashboards read pre-aggregated daily counts.

The shape is clear now: **tiny writes, heavy reads, modest storage**. The design should optimise the redirect path and keep the create path simple and correct.

## API

Two audiences use this API: programs that create links, and browsers that follow them. Following [API design](../../lessons/05-api-design/index.md), the create call is idempotent and versioned; the redirect path is not versioned because it is part of the public short URL.

### Create a link

```http
POST /v1/links HTTP/1.1
Host: api.sho.rt
Authorization: Bearer <token>
Idempotency-Key: 6f1c2a9e-1b7d-4c55-9d1e-0a8f3e2b7c41
Content-Type: application/json

{
  "long_url": "https://shop.example.com/sale?utm_source=sms&utm_campaign=spring",
  "custom_alias": null,
  "expires_at": "2027-06-01T00:00:00Z"
}
```

```http
HTTP/1.1 201 Created
Location: https://api.sho.rt/v1/links/aZ3kP9q
Content-Type: application/json

{
  "code": "aZ3kP9q",
  "short_url": "https://sho.rt/aZ3kP9q",
  "long_url": "https://shop.example.com/sale?utm_source=sms&utm_campaign=spring",
  "created_at": "2026-11-30T10:15:00Z",
  "expires_at": "2027-06-01T00:00:00Z"
}
```

The `Idempotency-Key` header matters. If the client times out and retries, the server returns the same link instead of creating a second one. See [Partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md).

Errors:

| Status | When |
|---|---|
| 400 Bad Request | Malformed JSON |
| 409 Conflict | `custom_alias` already taken |
| 422 Unprocessable Content | `long_url` is not a valid `http` or `https` URL, or is on a block list |
| 429 Too Many Requests | Caller is over its creation quota (see the [rate limiter case study](../02-rate-limiter/index.md)) |

### Follow a link

```http
GET /aZ3kP9q HTTP/1.1
Host: sho.rt
```

```http
HTTP/1.1 302 Found
Location: https://shop.example.com/sale?utm_source=sms&utm_campaign=spring
Cache-Control: private, max-age=60
```

Unknown codes return `404 Not Found`. Expired or disabled codes return `410 Gone`, which tells crawlers the link is not coming back.

### Manage and inspect

```http
GET    /v1/links/{code}                                   -> link metadata
DELETE /v1/links/{code}                                   -> disable (soft delete)
GET    /v1/links/{code}/stats?from=2026-11-01&to=2026-11-30  -> daily click counts
GET    /v1/links?owner=me&cursor=...&limit=50            -> list my links (cursor pagination)
```

## Data model

The core access pattern is a single lookup by code. That is a key-value access pattern, so we could use any store that does fast point reads. We start with a relational database because the data is small, the schema is stable, and a unique constraint gives us correctness for free. [Data modeling and choosing a database](../../lessons/06-data-modeling-and-database-choice/index.md) explains this kind of choice.

```sql
CREATE TABLE links (
  code         VARCHAR(16)  PRIMARY KEY,         -- base62 code or custom alias
  long_url     TEXT         NOT NULL,
  owner_id     BIGINT,                           -- NULL for anonymous links
  created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
  expires_at   TIMESTAMPTZ,
  disabled_at  TIMESTAMPTZ
);

-- "List my links, newest first"
CREATE INDEX links_owner_created ON links (owner_id, created_at DESC);

CREATE TABLE idempotency_keys (
  owner_id     BIGINT       NOT NULL,
  key          UUID         NOT NULL,
  code         VARCHAR(16)  NOT NULL,
  created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
  PRIMARY KEY (owner_id, key)
);

-- Pre-aggregated analytics; raw events live in object storage
CREATE TABLE link_daily_clicks (
  code    VARCHAR(16) NOT NULL,
  day     DATE        NOT NULL,
  clicks  BIGINT      NOT NULL,
  PRIMARY KEY (code, day)
);
```

Notes on the choices:

- The **primary key on `code`** is our uniqueness guarantee. Two writers racing for the same code: one insert wins, the other gets a unique-violation error and retries with a new code. The database does the hard part.
- We **do not deduplicate long URLs** globally. If two users shorten the same URL, they get two codes. Global dedup would need an index on a hash of the long URL, and it would leak information (anyone could learn that someone else already shortened a private URL). Per-owner dedup is a reasonable product option.
- **Soft delete** with `disabled_at` keeps the code reserved, so it is never reused for a different destination.
- Idempotency keys can be deleted after 24 hours by a background job.

## High-level design

```mermaid
flowchart LR
  U["Browser or app"] --> CDN["CDN edge"]
  CDN --> LB["Load balancer"]
  LB --> R["Redirect service"]
  LB --> W["Link API service"]
  R --> C["Cache cluster"]
  R --> DB[("Links DB")]
  W --> DB
  W --> IDS["ID range allocator"]
  R --> Q["Click event queue"]
  Q --> AGG["Click aggregator"]
  AGG --> DB
  AGG --> OBJ[("Object storage")]
```

Notice that reads and writes are **separate services** behind the same load balancer. The redirect service is tiny, stateless and scaled for 20,000 requests per second. The link API is scaled for 200. Splitting them means a bug or deploy in the management API cannot take down redirects, and each can autoscale on its own signal ([Scaling the application tier](../../lessons/11-scaling-the-application-tier/index.md)).

The **create path**: the link API validates the URL, takes a fresh code from its locally leased ID range, inserts the row, and returns.

The **redirect path**: the redirect service looks the code up in the cache, falls back to the database on a miss, writes the result into the cache, emits a click event to a queue without waiting, and returns a 302.

The **analytics path**: an aggregator reads click events in batches, writes raw events to object storage, and adds counts into `link_daily_clicks`.

```anim
{
  "type": "graph",
  "title": "One redirect at 20,000 per second",
  "nodes": [
    {
      "id": "b",
      "label": "Browser",
      "col": 0,
      "row": 1
    },
    {
      "id": "r",
      "label": "Redirect service",
      "col": 2,
      "row": 1
    },
    {
      "id": "c",
      "label": "Cache",
      "col": 4,
      "row": 0
    },
    {
      "id": "d",
      "label": "Links DB",
      "col": 4,
      "row": 2
    },
    {
      "id": "q",
      "label": "Click queue",
      "col": 2,
      "row": 3
    }
  ],
  "edges": [
    {
      "from": "b",
      "to": "r",
      "label": "GET /code"
    },
    {
      "from": "r",
      "to": "c",
      "label": "get"
    },
    {
      "from": "r",
      "to": "d",
      "label": "on miss"
    },
    {
      "from": "r",
      "to": "q",
      "label": "async"
    },
    {
      "from": "r",
      "to": "b",
      "label": "302"
    }
  ],
  "frames": [
    {
      "active": [
        "b",
        "r"
      ],
      "edges": [
        [
          "b",
          "r"
        ]
      ],
      "caption": "A click reaches the redirect service, one of 20,000 per second at peak."
    },
    {
      "active": [
        "r",
        "c"
      ],
      "edges": [
        [
          "r",
          "c"
        ]
      ],
      "status": {
        "c": "hit"
      },
      "caption": "Most lookups hit the 3 GB cache of hot links."
    },
    {
      "active": [
        "r",
        "d"
      ],
      "edges": [
        [
          "r",
          "c"
        ],
        [
          "r",
          "d"
        ]
      ],
      "status": {
        "c": "miss"
      },
      "caption": "On a miss the service reads the database and fills the cache."
    },
    {
      "active": [
        "r",
        "q"
      ],
      "edges": [
        [
          "r",
          "q"
        ]
      ],
      "status": {
        "q": "queued"
      },
      "caption": "The click event goes to the queue without waiting."
    },
    {
      "active": [
        "r",
        "b"
      ],
      "edges": [
        [
          "r",
          "b"
        ]
      ],
      "status": {
        "b": "302"
      },
      "caption": "The browser gets a 302 with the long URL."
    }
  ]
}
```

Notice that the database is only touched on a cache miss and the click event never sits on the response path.

## Deep dives

### Generating unique, short, hard-to-guess codes

There are three common approaches. Each one is fine for some products.

| Approach | How it works | Gains | Costs |
|---|---|---|---|
| Hash and truncate | Take the first 7 base62 characters of a hash of the long URL | Same URL gives the same code | Collisions are possible and grow with volume; you still need a check-and-retry loop |
| Random code, insert if absent | Generate 7 random base62 characters; insert; on unique violation, retry | Simple; codes are unguessable | One DB round trip per attempt; retries grow as the space fills |
| Counter plus encoding | Take the next integer from a counter; encode it in base62 | No collisions, no retries | Sequential codes are guessable unless you scramble them; the counter must be coordinated |

**Random codes** are the easiest correct answer for our scale. With 6 B links in a space of 3.52 T, the chance that a single random code collides is about 0.17%. The expected number of attempts is 1 / (1 − 0.0017) ≈ 1.002. Retries are rare, and the primary key catches every one. The random source must be a cryptographically secure generator, or codes become predictable.

**Counter with ID ranges** is what we will use, because it removes retries entirely and works without any database round trip for uniqueness checking. It works like this:

1. A small allocator service owns one counter, stored durably (one row in a strongly consistent store, or a key in a coordination service such as etcd; see [Consensus and coordination](../../lessons/19-consensus-and-coordination/index.md)).
2. Each link API instance leases a block, for example 100,000 IDs. The allocator atomically advances the counter by 100,000 and returns the range.
3. The instance hands out IDs from its block in memory. At 200 creates/s across 10 instances, each instance uses about 20 IDs/s, so a block lasts more than an hour. The allocator sees about one request per instance per hour.
4. If an instance crashes, the unused part of its block is simply skipped. Gaps cost nothing: 62^7 is 580 times what we need.

```anim
{
  "type": "table",
  "title": "Leasing ID blocks of 100,000",
  "columns": [
    "holder",
    "range",
    "next ID",
    "left"
  ],
  "frames": [
    {
      "rows": [
        [
          "allocator",
          "counter at 4,200,000",
          "-",
          "-"
        ],
        [
          "API 1",
          "none",
          "-",
          "0"
        ],
        [
          "API 2",
          "none",
          "-",
          "0"
        ]
      ],
      "caption": "The allocator holds one durable counter; no instance has a block yet."
    },
    {
      "rows": [
        [
          "allocator",
          "counter at 4,300,000",
          "-",
          "-"
        ],
        [
          "API 1",
          "4,200,000-4,299,999",
          "4,200,000",
          "100,000"
        ],
        [
          "API 2",
          "none",
          "-",
          "0"
        ]
      ],
      "highlight": [
        [
          0,
          1
        ],
        [
          1,
          1
        ]
      ],
      "caption": "API 1 leases a block; the counter jumps by 100,000 atomically."
    },
    {
      "rows": [
        [
          "allocator",
          "counter at 4,400,000",
          "-",
          "-"
        ],
        [
          "API 1",
          "4,200,000-4,299,999",
          "4,200,000",
          "100,000"
        ],
        [
          "API 2",
          "4,300,000-4,399,999",
          "4,300,000",
          "100,000"
        ]
      ],
      "highlight": [
        [
          0,
          1
        ],
        [
          2,
          1
        ]
      ],
      "caption": "API 2 leases the next block; the two ranges never overlap."
    },
    {
      "rows": [
        [
          "allocator",
          "counter at 4,400,000",
          "-",
          "-"
        ],
        [
          "API 1",
          "4,200,000-4,299,999",
          "4,272,000",
          "28,000"
        ],
        [
          "API 2",
          "4,300,000-4,399,999",
          "4,372,000",
          "28,000"
        ]
      ],
      "highlight": [
        [
          1,
          2
        ],
        [
          2,
          2
        ]
      ],
      "caption": "At about 20 IDs/s each, an hour uses 72,000 IDs with no coordination."
    },
    {
      "rows": [
        [
          "allocator",
          "counter at 4,400,000",
          "-",
          "-"
        ],
        [
          "API 1",
          "crashed",
          "-",
          "skipped"
        ],
        [
          "API 2",
          "4,300,000-4,399,999",
          "4,372,001",
          "27,999"
        ]
      ],
      "highlightRows": [
        1
      ],
      "caption": "If API 1 crashes, its unused IDs are skipped; gaps cost nothing."
    }
  ]
}
```

Notice that the allocator is touched once per block, so uniqueness costs one write per instance per hour, not one per link.

Sequential IDs are guessable: `aZ3kP9q` would be followed by `aZ3kP9r`. To fix this, pass the integer through a **reversible scramble** before encoding: a keyed permutation of the 42-bit space (62^7 is just under 2^42), such as a small Feistel network with a secret key. Because it is a permutation, distinct inputs still give distinct outputs, so uniqueness is preserved. Outputs that land above 62^7 − 1 are re-scrambled until they fit (a technique called cycle walking).

```mermaid
sequenceDiagram
  participant C as Client
  participant API as Link API
  participant A as ID allocator
  participant DB as Links DB
  C->>API: POST /v1/links with Idempotency-Key
  API->>DB: Look up idempotency key
  DB-->>API: Not found
  opt Local ID block exhausted
    API->>A: Lease next 100000 IDs
    A-->>API: Range 4200000 to 4299999
  end
  API->>API: Scramble ID and encode base62
  API->>DB: INSERT link and idempotency key in one transaction
  DB-->>API: Committed
  API-->>C: 201 Created with short_url
```

Read it top to bottom: the only coordination is the rare `opt` block. Everything else is local work plus one transactional insert. Custom aliases skip the allocator and rely on the primary key: if the insert fails with a unique violation, return 409.

Base62 avoids `+` and `/`, which would need escaping in URLs. The URL-safe base64 alphabet from RFC 4648 (with `-` and `_`) is another option and gives 64^7 ≈ 4.4 trillion codes, at the cost of characters that look odd to people reading the link aloud.

### The redirect path: status codes and caching

**Which redirect status?** RFC 9110 defines several:

| Status | Meaning | Effect for us |
|---|---|---|
| 301 Moved Permanently | Clients and caches may reuse it indefinitely | Fastest for repeat visitors, but we never see repeat clicks, and we can never disable the link for those browsers |
| 302 Found | Temporary; ask again next time | Every click reaches us; analytics are complete; we can disable the link |
| 307 / 308 | Like 302 / 301 but the method and body must not change | Only matters for non-GET requests, which redirects here never are |

We use **302 with a short `Cache-Control: private, max-age=60`**. That keeps analytics roughly honest, lets us disable a malicious link within a minute, and still absorbs double-clicks. If a customer does not need analytics and wants speed, 301 is a reasonable per-link option.

**Cache-aside** is the right pattern here ([Caching](../../lessons/13-caching/index.md)): links never change after creation, so invalidation is almost free. The only mutation is disable, which deletes the cache entry.

```mermaid
sequenceDiagram
  participant B as Browser
  participant R as Redirect service
  participant C as Cache
  participant DB as Links DB replica
  participant Q as Click log
  B->>R: GET /aZ3kP9q
  R->>C: GET link:aZ3kP9q
  alt Cache hit
    C-->>R: long_url
  else Cache miss
    C-->>R: nil
    R->>DB: SELECT long_url, expires_at, disabled_at
    DB-->>R: Row
    R->>C: SET link:aZ3kP9q with TTL 24h
  end
  R--)Q: Click event, fire and forget
  R-->>B: 302 Found, Location long_url
```

The dashed arrow to the click log is asynchronous: the browser gets its redirect without waiting for analytics. Expiry and disable checks happen in the redirect service, using the fields stored with the cached value.

Let us work the numbers. At 20,000 redirects/s:

| Hit ratio | DB reads/s | Note |
|---|---|---|
| 0% | 20,000 | Needs several read replicas |
| 90% | 2,000 | One primary plus a replica handles this comfortably |
| 99% | 200 | The DB is nearly idle |

A cache hit costs well under a millisecond inside a data centre; a database point read on an indexed key costs a few milliseconds. With a 95% hit ratio, average lookup time stays around 0.05 × 5 ms + 0.95 × 0.5 ms ≈ 0.7 ms (illustrative). That leaves plenty of our 20 ms budget.

Two cache details prevent real incidents:

- **Negative caching.** Bots probe random codes. Without care, every miss for a non-existent code hits the database. Cache "not found" for a short time (for example 60 seconds), keyed by code.
- **Stampede protection.** When a link goes viral, thousands of requests can miss at the same moment after an eviction. Let one request fill the entry while others wait briefly or serve a just-expired value (request coalescing).

At even larger scale, the **CDN edge** can serve redirects itself: the response is a few hundred bytes and identical for everyone, so a CDN with a 60-second TTL absorbs most traffic for hot links. The cost is that clicks served by the CDN do not reach our servers, so analytics must come from CDN logs.

### Analytics without slowing redirects

Writing a counter row on every click would put a database write on the hot path and create a hot row for viral links. Instead:

1. The redirect service appends a small event (`code`, timestamp, country from IP, referrer, user-agent class) to a local buffer and returns the redirect. It does not wait.
2. A background thread ships the buffer to a durable log or queue every 100 ms or 500 events.
3. An aggregator consumes the log in batches, writes raw events to object storage in hourly files, and runs `UPDATE link_daily_clicks SET clicks = clicks + n` once per code per batch.

```mermaid
flowchart LR
  R["Redirect service"] --> B["Local buffer"]
  B --> L["Event log, partitioned by code"]
  L --> AG["Aggregator"]
  AG --> RAW[("Hourly raw files")]
  AG --> D[("Daily counts table")]
  D --> S["Stats API"]
```

Partitioning the log by `code` sends all events for one link to one aggregator, so it can sum them in memory before writing. A viral link with 5,000 clicks/s becomes one database update per batch instead of 5,000.

The trade-off: if a redirect instance crashes, up to 100 ms of buffered events are lost. For marketing analytics this is acceptable. If clicks were billable, we would write to the log synchronously and accept a millisecond or two of extra latency.

### Abuse and safety

A shortener hides the destination, which makes it attractive for phishing and malware. Treat this as a requirement, not an afterthought (see [Security architecture](../../lessons/24-security-architecture/index.md) and the OWASP guidance on unvalidated redirects):

- Accept only `http` and `https` schemes. Reject `javascript:`, `data:` and `file:` URLs.
- Check new URLs against a threat list such as a safe-browsing service, and re-check popular links periodically, because a clean page can turn malicious later.
- Rate-limit creation per user and per IP.
- Offer a preview page (`sho.rt/aZ3kP9q+`) that shows the destination without redirecting.
- Make disabling a link take effect quickly: delete from cache, and keep CDN TTLs short.

## Bottlenecks and failure modes

| Failure | What users see | Mitigation |
|---|---|---|
| Cache cluster down | All 20,000 req/s fall to the DB; latency spikes, DB may tip over | Read replicas sized for at least 50% miss traffic; per-instance in-process cache for the top few thousand links; load shedding |
| Primary DB down | Creates fail; redirects that miss the cache fail | Automatic failover to a synchronous replica ([Replication](../../lessons/09-replication/index.md)); redirects keep working from cache and replicas |
| Replica lag | A link created 50 ms ago returns 404 if the read goes to a lagging replica | On a cache miss that returns 404 from a replica, retry on the primary before caching the negative result |
| ID allocator down | New leases fail | Instances hold enough IDs for an hour; lease the next block when 20% remains, not at zero |
| Viral link | One cache key gets 10,000 req/s | In-process cache in each redirect instance; CDN caching |
| Enumeration scraping | Bots walk the code space | Scrambled codes, negative caching, per-IP rate limits |
| Analytics backlog | Stats lag behind | Lag is tolerated by the requirements; alert when lag exceeds 5 minutes |

The single biggest risk is a **cold or missing cache under peak load**. A redirect fleet that depends on a 95% hit ratio is really a fleet that cannot survive at 0%. Size database read capacity for a realistic miss storm, and test it ([Resilience and disaster recovery](../../lessons/23-resilience-and-disaster-recovery/index.md)).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Relational DB (our choice) | Unique constraint, simple ops, transactions for idempotency | Manual sharding beyond a few TB of hot data | Up to a few billion rows and tens of thousands of reads/s with a cache |
| Distributed key-value store | Horizontal scale built in, multi-region replication | Uniqueness needs conditional writes; weaker ad hoc queries | Tens of billions of links or multi-region writes |
| Random codes | No coordination at all | Retry loop; needs a CSPRNG | Small teams, early stage |
| Counter ranges plus scramble | No retries, no collisions | An allocator to run and a secret key to protect | Steady high write rates |
| 302 redirects | Accurate analytics, links can be disabled | Every click costs a round trip to us | Analytics or safety matter |
| 301 redirects | Fewer requests to us | Browser caches forever; cannot revoke | Static, trusted links without analytics |

A common alternative question is "why not use a hash of the URL?" Hashing gives free dedup, but you still need collision handling, the same URL gets the same code for every user (a privacy leak and an analytics mess), and expiry gets confusing. Random or counter-based codes are simpler to reason about.

## Evolution

**At 10× (1 B new links/month, 200,000 redirects/s peak).**

- Storage grows to about 30 TB over 5 years before replication. Shard the `links` table by a hash of `code` ([Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md)). Point reads by code always hit one shard; listing "my links" becomes a scatter query or moves to a secondary table keyed by `owner_id`.
- Put the CDN in front of redirects for hot links.
- Grow the cache cluster by consistent hashing so adding nodes moves only a fraction of keys.
- The allocator still sees only a few requests per minute. Larger blocks keep it that way.

**At 100× (10 B new links/month, 2 M redirects/s peak).**

- Serve redirects from several regions. Each region holds a full read replica of the link data, because a 7-character lookup must be local to be fast ([Multi-region architecture](../../lessons/26-multi-region-architecture/index.md)).
- Make creates multi-region by giving each region its own disjoint ID ranges (for example, the allocator in each region owns a different slice of the counter space). No cross-region coordination is needed per write.
- Consider moving to a distributed key-value store with built-in multi-region replication ([distributed key-value store case study](../03-distributed-key-value-store/index.md)).
- Replace the click aggregator with a stream processor, and accept approximate counts (for example HyperLogLog for unique visitors) where exact numbers are not needed.

**If the product adds editable destinations**, caches can no longer be treated as never-stale. Every edit must delete the cache entry and purge the CDN, and you must accept up to one TTL of stale redirects or switch to shorter TTLs.

## Interview walkthrough

A 45-minute plan for this prompt. Times are a guide; spend extra minutes wherever the interviewer pushes.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Create and redirect; custom alias; expiry; analytics freshness; scale (ask for links/month and read ratio); 99.99% redirects; no edits |
| 5–10 | Estimate | 40 creates/s, 4,000 redirects/s average, 20,000/s peak; 6 B links, 3 TB; 7-character base62; cache of a few GB |
| 10–15 | API | `POST /v1/links` with idempotency key; `GET /{code}` returning 302; 404 versus 410; stats endpoint |
| 15–20 | Data | `links` table with code as primary key; why no global dedup; daily counts table |
| 20–27 | High level | Separate redirect and link services; cache; DB with replicas; async click pipeline |
| 27–40 | Deep dives | Code generation (compare three approaches, pick one, show the sequence); caching and 301 versus 302; analytics batching |
| 40–45 | Wrap-up | Biggest risk is a cold cache; abuse controls; what changes at 10× and 100× |

Likely follow-ups and short answers:

- **"How do you guarantee two users never get the same code?"** The primary key on `code` makes duplicates impossible at the storage layer. Counter ranges make collisions impossible by construction; random codes rely on the constraint plus retry.
- **"What if the allocator is a single point of failure?"** It is called once an hour per instance. Lease early, keep it replicated behind a consensus store, and a 30-minute outage is invisible.
- **"How would you count unique visitors?"** Exact uniques need a set per link per day, which is expensive. A HyperLogLog sketch per link per day uses about 12 KB in common implementations with roughly 1% error.

## Further reading

- [RFC 9110, section 15.4: Redirection 3xx](https://www.rfc-editor.org/rfc/rfc9110#name-redirection-3xx): the exact meaning of 301, 302, 307 and 308, and what caches may do with them.
- [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648): defines base64 and the URL-safe alphabet, useful when choosing a code alphabet.
- [Snowflake archived repository](https://github.com/twitter-archive/snowflake): a first-party example of coordination-light unique ID generation using time, machine and sequence bits.
- [OWASP Unvalidated Redirects and Forwards Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html): why open redirects are dangerous and how to validate destinations.
- [Google Safe Browsing APIs](https://developers.google.com/safe-browsing): an example of a threat-list service for checking submitted URLs.
