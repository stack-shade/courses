---
title: "Design a URL shortener"
subtitle: "Case study 1: unique codes, fast redirects, honest analytics"
---

<!-- layout: title -->
# Design a URL shortener
Unique codes, fast redirects, analytics that never slow the hot path

???
In this case study we design a URL shortener from a blank page. It looks like a toy, but it touches API design, ID generation, caching and asynchronous pipelines. We will follow the same review method we use for every design: clarify, estimate, API, data, high-level design, deep dives, and wrap-up.

---

<!-- layout: bullets -->
# What we must build
- **Create**: long URL in, short code out, unique forever
- **Redirect**: `GET /aZ3kP9q` answers with the long URL
- Optional custom alias and expiry time
- Daily click counts, up to 5 minutes stale
- Out of scope: editing a link's destination

???
Two jobs define the product: create a code and follow a code. Custom aliases, expiry and daily stats are nice extras. Notice that we explicitly rule out editing destinations. That one decision makes caching almost trivial, and we will say why later.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **200 creates/s** at peak, from 100 M links a month
- **20,000 redirects/s** at peak, a 100:1 read ratio
- **3 TB** of link data over 5 years, 9 TB with 3 replicas
- **3 GB** of cache holds the 10 M hottest links

???
With one hundred million links a month and a hundred to one read ratio, we get about two hundred creates and twenty thousand redirects per second at peak. Storage is modest, about three terabytes before replication. The workload shape is the key insight: tiny writes, heavy reads.

---

<!-- layout: compare -->
# How long should a code be?
## 6 characters
- 62^6 ≈ 56.8 billion codes
- 9× headroom over 6 B links
- Guessed codes hit real links more often
## 7 characters
- 62^7 ≈ 3.52 trillion codes
- Only 0.17% of the space used
- Random guesses almost never land

???
Base62 gives us sixty-two symbols per character. Six characters technically fit our six billion links. Seven characters make the space so sparse that random collisions and lucky guesses become negligible, so we pay one extra character for safety.

---

<!-- layout: code -->
# The create API
```http
POST /v1/links
Idempotency-Key: 6f1c2a9e-1b7d-4c55-9d1e-0a8f3e2b7c41

{ "long_url": "https://shop.example.com/sale",
  "custom_alias": null,
  "expires_at": "2027-06-01T00:00:00Z" }

201 Created
{ "code": "aZ3kP9q", "short_url": "https://sho.rt/aZ3kP9q" }
```

???
The create call is versioned and idempotent. If the client times out and retries with the same key, it gets the same link back instead of a duplicate. Errors are explicit: 409 when an alias is taken, 422 for an invalid or blocked URL, and 429 when the caller is over quota.

---

<!-- layout: code -->
# The data model
```sql
CREATE TABLE links (
  code        VARCHAR(16) PRIMARY KEY,
  long_url    TEXT NOT NULL,
  owner_id    BIGINT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at  TIMESTAMPTZ,
  disabled_at TIMESTAMPTZ
);
CREATE INDEX links_owner_created
  ON links (owner_id, created_at DESC);
```

???
The primary key on code is our uniqueness guarantee: if two writers race, the database lets exactly one win. We do not deduplicate long URLs globally, because that would leak that someone else shortened a private link. Disabling is a soft delete, so a code is never reused for another destination.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  U["Browser"] --> LB["Load balancer"]
  LB --> R["Redirect service"]
  LB --> W["Link API"]
  R --> C["Cache"]
  R --> DB[("Links DB")]
  W --> DB
  R --> Q["Click log"]
```
Redirects and creates are separate services with separate scaling.

???
The redirect service is small, stateless and sized for twenty thousand requests per second. The link API is sized for two hundred. Splitting them means a bad deploy of the management API cannot break redirects. Clicks flow to a log, never directly to the database.

---

<!-- layout: compare -->
# Generating codes
## Random, insert if absent
- No coordination at all
- 0.17% collision chance, retry on conflict
- Needs a secure random generator
## Counter ranges plus scramble
- Each server leases 100,000 IDs
- No collisions, no retries
- Keyed permutation hides the sequence

???
Both approaches are correct. Random codes rely on the primary key to catch rare collisions. Counter ranges avoid collisions by construction, and the allocator is called roughly once an hour per server. A keyed permutation, like a small Feistel network, scrambles sequential IDs so nobody can walk the code space.

---

<!-- layout: diagram -->
# Create flow
```mermaid
sequenceDiagram
  participant C as Client
  participant API as Link API
  participant A as Allocator
  participant DB as Links DB
  C->>API: POST /v1/links
  opt Block exhausted
    API->>A: Lease 100000 IDs
  end
  API->>DB: INSERT link and key
  API-->>C: 201 Created
```
The only coordination is the rare lease.

???
Read the sequence from top to bottom. Most creates never touch the allocator; they take the next ID from memory, scramble it, encode it, and insert one row. The link and its idempotency key commit in one transaction, so a retry always finds the original result.

---

<!-- layout: compare -->
# 301 or 302?
## 301 Moved Permanently
- Browsers may cache it indefinitely
- Fewer requests reach us
- Cannot revoke a bad link
## 302 Found
- Every click reaches us
- Analytics stay accurate
- Disable takes effect within a minute

???
RFC 9110 lets clients cache a 301 indefinitely. That is fast, but we lose repeat clicks and we can never take back a phishing link from those browsers. We default to 302 with a sixty-second private cache, and offer 301 only for trusted links that do not need analytics.

---

<!-- layout: anim -->
# Hit ratio sets database load
```anim
{
  "type": "bars",
  "title": "Database reads at 20,000 redirects per second",
  "unit": "reads/s",
  "max": 20000,
  "frames": [
    {
      "bars": [
        {
          "label": "0% hits",
          "value": 20000
        }
      ],
      "caption": "With no cache, all 20,000 redirects/s read the database."
    },
    {
      "bars": [
        {
          "label": "0% hits",
          "value": 20000
        },
        {
          "label": "90% hits",
          "value": 2000
        }
      ],
      "highlight": [
        "90% hits"
      ],
      "caption": "A 90% hit ratio leaves 2,000 reads/s: one primary plus a replica."
    },
    {
      "bars": [
        {
          "label": "0% hits",
          "value": 20000
        },
        {
          "label": "90% hits",
          "value": 2000
        },
        {
          "label": "99% hits",
          "value": 200
        }
      ],
      "highlight": [
        "99% hits"
      ],
      "caption": "At 99% only 200 reads/s reach the database, which is nearly idle."
    }
  ]
}
```
Each extra nine of hit ratio removes a factor of ten.

???
Start with no cache: every one of twenty thousand redirects per second becomes a database read. At ninety percent hits, the load drops to two thousand reads per second, which one primary and a replica handle. At ninety-nine percent, only two hundred reads per second reach the database. Links never change after creation, so a high hit ratio is cheap to keep.

---

<!-- layout: numbers -->
# Why the cache decides everything
- **20,000 DB reads/s** at a 0% hit ratio
- **2,000 DB reads/s** at 90%
- **200 DB reads/s** at 99%

???
Links never change after creation, so cache-aside with long TTLs works well. Add negative caching so bots probing random codes do not hit the database. And remember the flip side: if the cache dies, all twenty thousand requests land on the database, so size replicas for a realistic miss storm.

---

<!-- layout: bullets -->
# Analytics off the hot path
- Redirect returns first, then buffers the click event
- Ship buffers to a log every **100 ms** or 500 events
- Partition the log by `code` so one aggregator owns each link
- One `UPDATE` per link per batch, not per click
- Accept losing up to 100 ms of events on a crash

???
Writing a counter per click would put a database write on the hot path and create hot rows for viral links. Instead we buffer, ship to a log, and aggregate. A link getting five thousand clicks a second turns into one database update per batch. That loss window is fine for marketing stats, not for billing.

---

<!-- layout: bullets -->
# Failure modes to name
- **Cache down**: database gets 20× load, so keep in-process hot caches
- **Replica lag**: new link 404s, so retry the primary first
- **Viral link**: one hot key, so cache at instance and CDN
- **Phishing**: block bad schemes, check threat lists, allow fast disable

???
These are the failures an interviewer will poke at. The cold cache is the most dangerous. Replica lag gives a confusing 404 right after creation, so confirm on the primary before caching a negative result. And because shorteners hide destinations, abuse controls are a core requirement.

---

<!-- layout: quiz -->
# Why default to 302 instead of 301?
- 302 responses are smaller on the wire
- 302 lets us count clicks and revoke bad links (correct)
- 301 is not allowed for GET requests
- Browsers ignore the Location header on 301

???
The answer is the second option. Both statuses carry the same Location header and are valid for GET. The difference is caching: a 301 may be cached indefinitely by browsers, so later clicks never reach us and we cannot disable the link for those users.

---

<!-- layout: recap -->
# Recap
- Read-heavy: 100:1, so optimise and protect the redirect path
- 7-character base62 codes; uniqueness enforced by the primary key
- Counter ranges plus scramble remove retries and guessing
- 302 plus cache-aside plus negative caching
- Clicks go through a log and batch aggregation

???
A URL shortener is small, but it rewards careful thinking. Estimate first to see the read-heavy shape, let the database enforce uniqueness, and keep everything slow off the redirect path. Next, we will design the rate limiter that protects this API from abuse.
