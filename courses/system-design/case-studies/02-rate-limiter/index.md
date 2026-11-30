---
title: "Design a rate limiter"
slug: "02-rate-limiter"
number: 2
level: "beginner"
summary: "Enforce per-client request limits across a fleet of gateways with sub-millisecond overhead, fair algorithms and a safe failure policy."
afterLesson: "12-load-balancing-and-traffic-management"
estimatedMinutes: 45
status: "review"
sources:
  - title: "RFC 6585: Additional HTTP Status Codes (429 Too Many Requests)"
    url: "https://www.rfc-editor.org/rfc/rfc6585"
  - title: "IETF draft: RateLimit header fields for HTTP"
    url: "https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/"
  - title: "Stripe engineering: Scaling your API with rate limiters"
    url: "https://stripe.com/blog/rate-limiters"
  - title: "Cloudflare engineering: How we built rate limiting capable of scaling to millions of domains"
    url: "https://blog.cloudflare.com/counting-things-a-lot-of-different-things/"
  - title: "Envoy documentation: Global rate limiting"
    url: "https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/other_features/global_rate_limiting"
  - title: "Redis documentation: Scripting with Lua"
    url: "https://redis.io/docs/latest/develop/interact/programmability/eval-intro/"
---

## The problem

A public API serves thousands of customers. One night, a single customer deploys a bug: a retry loop with no delay. Their client sends 30,000 requests per second, ten times their usual traffic and half of the API's total capacity. Database connections run out, latency for every other customer climbs past 5 seconds, and the on-call engineer has to block the customer's key by hand.

A **rate limiter** stops this automatically. It counts requests per client (per API key, per user, per IP address) and rejects requests above an agreed limit with `429 Too Many Requests`, before they consume expensive resources.

Rate limiting serves several goals at once:

- **Protection**: one client cannot exhaust shared capacity.
- **Fairness**: each tenant gets its share.
- **Cost control**: a free tier cannot run up a large compute bill.
- **Security**: slow down credential stuffing and scraping.

This case study builds on [Load balancing and traffic management](../../lessons/12-load-balancing-and-traffic-management/index.md), which introduces where limiters sit in the traffic path. We follow the method from [The design review framework](../../lessons/29-the-design-review-framework/index.md).

## Requirements

### Functional requirements

- Limit requests per **key**, where a key is built from request attributes: API key, user ID, IP address, endpoint, or a combination.
- Support several rules per request, for example "100 requests per minute per API key" **and** "10 login attempts per hour per IP".
- Allow short **bursts** above the steady rate, up to a configured size.
- Return `429` with headers that tell the client when to retry.
- Change limits without redeploying the gateways.
- Support a **shadow mode** that logs what would have been blocked, without blocking.

### Non-functional requirements

| Attribute | Target |
|---|---|
| Added latency | p99 under 2 ms per request for the limit check |
| Scale | 50,000 requests/s peak across 40 gateway instances |
| Accuracy | A client may exceed its limit by at most a few percent |
| Availability | A limiter failure must never take the API down |
| Consistency | Limits apply across all gateways, not per gateway |

Two requirements pull against each other: **accuracy across the fleet** needs shared state, and **low latency plus high availability** want each gateway to decide on its own. That tension is the heart of the design.

### Clarifying questions worth asking

- Is the limit a hard business contract (billing) or a protective guard? We assume protective, so small overshoots are fine.
- Are limits per region or global? We assume per region; a client in two regions gets the limit in each.
- Do we limit by request count, or by cost (some endpoints are 10× more expensive)? We support a per-request **cost**.

## Estimates

Illustrative assumptions:

- 50,000 requests/s at peak, through 40 gateway instances (1,250 req/s each).
- 10 million API keys exist; 1 million are active in any hour.
- Each request is checked against 2 rules on average.

**Limiter operations**

- 50,000 × 2 = **100,000 limit checks/s** at peak.
- If each check is one round trip to a shared in-memory store, that is 100,000 operations/s. A single in-memory store node can typically serve on the order of 100,000 simple operations/s (this varies widely with hardware and command mix, so measure). We plan for **4 shards** to run at about 25% of capacity each.

**Memory per algorithm**

| Algorithm | State per key | 1 M keys × 2 rules |
|---|---|---|
| Fixed window counter | One counter (~8 bytes) plus key and store overhead ≈ 80 B | ≈ 160 MB |
| Token bucket | Tokens + last refill time ≈ 16 B plus overhead ≈ 100 B | ≈ 200 MB |
| Sliding window log, limit 100/min | Up to 100 timestamps × ~16 B (sorted set entries cost more) ≈ 2 KB+ | ≈ 4 GB+ |

The token bucket fits easily in memory. The sliding log is 20 times larger and grows with the limit itself, which rules it out for high limits.

**Latency budget**

- A same-zone network round trip inside a data centre is typically a few hundred microseconds.
- One round trip plus a sub-millisecond script execution fits the 2 ms p99 budget, as long as we never make more than one round trip per request.

## API

The rate limiter has three interfaces: what clients see, what gateways call, and how operators configure rules.

### What clients see

RFC 6585 defines `429 Too Many Requests` and allows a `Retry-After` header. The IETF `RateLimit` header fields draft standardises how to advertise the policy and remaining quota. Header names in that draft have changed between revisions, so pin a version in your docs.

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 3
RateLimit-Policy: "per-key";q=100;w=60
RateLimit: "per-key";r=0;t=3
Content-Type: application/problem+json

{
  "type": "https://api.example.com/problems/rate-limited",
  "title": "Too many requests",
  "detail": "Limit of 100 requests per 60 seconds exceeded for this API key.",
  "retry_after_seconds": 3
}
```

Successful responses carry the same `RateLimit` header with the remaining count, so well-behaved clients can slow down before they hit the wall.

### What gateways call

The check is an internal RPC. Its shape is similar to the descriptor model used by Envoy's global rate limit service:

```json
{
  "domain": "public-api",
  "descriptors": [
    { "entries": [ { "key": "api_key", "value": "key_8f2a" } ] },
    { "entries": [ { "key": "ip", "value": "203.0.113.7" }, { "key": "route", "value": "/v1/login" } ] }
  ],
  "cost": 1
}
```

```json
{
  "overall": "OVER_LIMIT",
  "statuses": [
    { "rule": "api-key-standard", "code": "OK", "remaining": 41, "reset_after_ms": 0 },
    { "rule": "login-per-ip", "code": "OVER_LIMIT", "remaining": 0, "reset_after_ms": 2700 }
  ]
}
```

The overall result is `OVER_LIMIT` if any rule is over. The gateway uses the largest `reset_after_ms` among failed rules for `Retry-After`.

### How operators configure rules

Rules live in a versioned config file, reviewed like code, and pushed to gateways and limiter nodes.

```yaml
domain: public-api
rules:
  - id: api-key-standard
    match: { api_key: "*" }
    algorithm: token_bucket
    capacity: 100          # burst size
    refill_per_second: 1.67  # about 100 per minute
    mode: enforce
  - id: login-per-ip
    match: { ip: "*", route: "/v1/login" }
    algorithm: token_bucket
    capacity: 10
    refill_per_second: 0.0028  # about 10 per hour
    mode: enforce
  - id: search-expensive
    match: { api_key: "*", route: "/v1/search" }
    algorithm: token_bucket
    capacity: 20
    refill_per_second: 0.33
    mode: shadow             # log only
```

## Data model

There are two kinds of data, with very different properties.

**Rules (configuration).** Small (kilobytes), read on every request, changed a few times a week. Stored in a config repository, distributed to every gateway, and cached in memory. A bad rule push is one of the most dangerous changes in the system, so roll it out gradually ([Deployment and safe evolution](../../lessons/25-deployment-and-evolution/index.md)).

**Counters (state).** Large in count (millions), tiny each, written on every request, and **disposable**: if a counter is lost, the worst outcome is that a client gets a fresh burst. That property is why an in-memory store without disk persistence is acceptable.

Token bucket state per rule and key:

| Field | Type | Example |
|---|---|---|
| Key | string | `rl:api-key-standard:{key_8f2a}` |
| `tokens` | float | `41.5` |
| `ts` | float, seconds | `1795947300.125` |
| TTL | seconds | 2 × (capacity / refill rate), so idle keys disappear |

The `{...}` braces in the key are a hash tag: in a clustered in-memory store such as Redis Cluster, only the part inside braces is hashed to choose a shard. We put the client ID inside, which spreads keys across shards by client while keeping all of one client's state together. A tempting mistake is `rl:{api-key-standard}:key_8f2a`, which hashes the rule ID and so puts **every key for that rule on one shard**. The difference is small to write and large in production.

## High-level design

```mermaid
flowchart LR
  C["Clients"] --> E["Edge: per-IP limits"]
  E --> G["API gateway fleet"]
  G --> L["Limiter client library"]
  L --> S[("Counter store, 4 shards")]
  G --> B["Backend services"]
  CFG["Rules config"] --> G
  G --> M["Metrics and logs"]
```

Read the diagram as layers. The edge (a CDN or L4/L7 load balancer) blocks obvious floods per IP before they cost anything. The gateway fleet applies per-key and per-route rules using a shared counter store, so all 40 gateways see the same counts. Backends can add their own **concurrency** limits (for example, at most 50 in-flight report queries per tenant), which protect resources that request rates do not capture.

We embed the limiter as a **library in the gateway** that talks directly to the counter store, rather than a separate limiter service. That removes one network hop. A separate service (like Envoy's rate limit service) is a fine alternative when many different proxies need the same logic.

```mermaid
sequenceDiagram
  participant C as Client
  participant G as Gateway
  participant S as Counter store
  participant B as Backend
  C->>G: GET /v1/orders with API key
  G->>G: Match rules from cached config
  G->>S: EVALSHA token_bucket for each matched key
  S-->>G: allowed, remaining, retry_after
  alt Allowed
    G->>B: Forward request
    B-->>G: 200 OK
    G-->>C: 200 OK with RateLimit header
  else Over limit
    G-->>C: 429 with Retry-After
  end
```

Note that the check happens **before** any backend work. Rejected requests cost one round trip to the counter store and nothing else. Multiple rules for one request can be checked in a single pipelined call, so the request still pays one round trip.

## Deep dives

### Choosing an algorithm

| Algorithm | How it counts | Burst behaviour | Memory | Accuracy |
|---|---|---|---|---|
| Fixed window | Counter per key per minute, reset at the boundary | Up to 2× the limit across a boundary | Lowest | Poor at edges |
| Sliding window log | Store every request timestamp, count those in the last 60 s | None beyond the limit | Highest, grows with limit | Exact |
| Sliding window counter | Weighted mix of this window and the previous window | Small | Low (two counters) | Approximate, usually within a few percent |
| Token bucket | Tokens refill at a steady rate up to a capacity; each request spends tokens | Up to `capacity` at once | Low | Exact for its model |
| Leaky bucket (as a queue) | Requests queue and drain at a fixed rate | Smoothed, adds delay | Queue per key | Exact |

**The fixed window boundary problem**, in numbers: the limit is 100 per minute. A client sends 100 requests at 10:00:59 and 100 more at 10:01:00. Both windows see exactly 100, so all 200 pass in two seconds. For protecting a backend, that 2× spike may be exactly what you were trying to prevent.

**The sliding window counter** fixes most of this cheaply. At 10:01:15, a quarter of the way into the current window, estimate:

`count ≈ previous_window × (1 − 0.25) + current_window`

With 100 in the previous window and 0 in the current, the estimate is 75, so only 25 more requests are allowed in the first quarter-minute. It assumes requests in the previous window were evenly spread, which is why it is approximate. Cloudflare's engineering post describes using this approach at very large scale.

```anim
{
  "type": "bars",
  "title": "Requests passed around a minute boundary",
  "unit": "requests",
  "max": 200,
  "frames": [
    {
      "bars": [
        {
          "label": "fixed: 10:00",
          "value": 100
        }
      ],
      "caption": "The limit is 100 per minute; a client sends 100 at 10:00:59."
    },
    {
      "bars": [
        {
          "label": "fixed: 10:00",
          "value": 100
        },
        {
          "label": "fixed: 10:01",
          "value": 100
        }
      ],
      "highlight": [
        "fixed: 10:01"
      ],
      "caption": "The counter resets at 10:01:00, so 100 more pass."
    },
    {
      "bars": [
        {
          "label": "fixed: 10:00",
          "value": 100
        },
        {
          "label": "fixed: 10:01",
          "value": 100
        },
        {
          "label": "fixed: 2 s total",
          "value": 200
        }
      ],
      "highlight": [
        "fixed: 2 s total"
      ],
      "caption": "Fixed windows let 200 requests through in two seconds, 2x the limit."
    },
    {
      "bars": [
        {
          "label": "fixed: 2 s total",
          "value": 200
        },
        {
          "label": "sliding: estimate",
          "value": 75
        },
        {
          "label": "sliding: allowed",
          "value": 25
        }
      ],
      "highlight": [
        "sliding: allowed"
      ],
      "caption": "At 10:01:15 the sliding counter estimates 75, so only 25 more pass."
    }
  ]
}
```

Notice that the fixed window doubles the limit at the boundary, while the sliding estimate keeps the burst close to 100.

**The token bucket** is our choice. It has two parameters that product managers understand: a **sustained rate** (refill per second) and a **burst size** (capacity). It handles per-request cost naturally (an expensive call spends 10 tokens). And its state is two numbers, updated lazily: we never run a timer to add tokens; we compute how many would have been added since the last request.

`tokens_now = min(capacity, tokens_then + (now − ts) × refill_rate)`

GCRA (the generic cell rate algorithm) is a mathematically equivalent formulation that stores a single timestamp ("theoretical arrival time") instead of two numbers. It is worth knowing as an optimisation.

### Making the check atomic across 40 gateways

The naive implementation reads the counter, checks it in the gateway, then writes it back. Two gateways doing this at the same moment both read "1 token left", both allow, both write "0". The client got 2 requests for 1 token. Under load, this race lets clients exceed their limits by a lot.

```anim
{
  "type": "sequence",
  "title": "Two gateways spend one token twice",
  "participants": [
    "Gateway A",
    "Counter store",
    "Gateway B"
  ],
  "messages": [
    {
      "from": "Gateway A",
      "to": "Counter store",
      "label": "read tokens",
      "caption": "Gateway A reads the bucket: 1 token left."
    },
    {
      "from": "Gateway B",
      "to": "Counter store",
      "label": "read tokens",
      "caption": "Gateway B reads at the same moment and also sees 1 token."
    },
    {
      "from": "Gateway A",
      "to": "Counter store",
      "label": "write tokens = 0",
      "caption": "A allows its request and writes 0."
    },
    {
      "from": "Gateway B",
      "to": "Counter store",
      "label": "write tokens = 0",
      "caption": "B also allows and writes 0: two requests passed for one token."
    },
    {
      "from": "Gateway A",
      "to": "Counter store",
      "label": "EVALSHA token_bucket",
      "caption": "The fix: send the whole read, decide, write as one script."
    },
    {
      "from": "Counter store",
      "to": "Gateway A",
      "label": "allowed, 0 left",
      "caption": "The script runs atomically, so A gets the last token."
    },
    {
      "from": "Gateway B",
      "to": "Counter store",
      "label": "EVALSHA token_bucket",
      "caption": "B's script runs after A's finishes on that shard."
    },
    {
      "from": "Counter store",
      "to": "Gateway B",
      "label": "rejected, retry_after",
      "caption": "B sees 0 tokens and returns 429 to its client."
    }
  ]
}
```

Notice that the race needs no bug in either gateway; only moving the decision into one atomic step on the shard removes it.

The fix is to make **read, decide, write** one atomic operation inside the store. In Redis, a Lua script runs atomically: no other command runs on that shard while it executes. This is the token bucket as a script (Redis 7 or later, where scripts may call `TIME` before writing):

```lua
-- KEYS[1] = bucket key
-- ARGV[1] = capacity, ARGV[2] = refill per second, ARGV[3] = cost
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])

local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000

local state = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1]) or capacity
local ts = tonumber(state[2]) or now

tokens = math.min(capacity, tokens + math.max(0, now - ts) * rate)

local allowed = 0
local retry_after = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
else
  retry_after = (cost - tokens) / rate
end

redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', tostring(now))
redis.call('EXPIRE', KEYS[1], math.ceil(2 * capacity / rate))
-- Lua numbers become integers in Redis replies, so return strings
return { allowed, tostring(tokens), tostring(retry_after) }
```

Three details make this production-safe:

1. **Time comes from the store**, not the gateways. Forty gateways have forty slightly different clocks ([Time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md)); one shard has one clock. The `math.max(0, ...)` guards against the shard's clock stepping backwards after a failover.
2. **The TTL** removes idle keys automatically, which keeps memory proportional to active keys, not all keys ever seen.
3. **One key per script call** means the script never crosses shards. A request with two rules runs two script calls, pipelined in one round trip.

### Failure policy: fail open, fail closed, or fall back

The counter store will sometimes be slow or unreachable. What should the gateway do?

| Policy | Behaviour when the store is down | Risk |
|---|---|---|
| Fail closed | Reject all requests | The limiter becomes the outage; a 99.9% limiter caps the API at 99.9% |
| Fail open | Allow all requests | No protection during the failure, exactly when an attacker might strike |
| Fall back to local limits | Each gateway enforces `limit / number_of_gateways` in memory | Approximate, slightly unfair, but bounded |

```mermaid
stateDiagram-v2
  [*] --> Shared
  Shared --> Local: store timeouts exceed threshold
  Local --> Probing: after 10 s cool-down
  Probing --> Shared: probe checks succeed
  Probing --> Local: probe check fails
```

The gateway moves between these states per store shard. In `Shared` it uses the atomic script; in `Local` it enforces a slice of each limit in memory; in `Probing` it sends a small share of checks to the store to see whether it has recovered. This is the circuit breaker pattern applied to the limiter itself.

We choose **fall back to local limits**, with a strict timeout on the store call (for example 5 ms) and a circuit breaker so a dead store is not retried on every request ([Partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md)). With 40 gateways and a limit of 100/min, each gateway allows 2.5/min per key while degraded. A client whose traffic is spread evenly by the load balancer still gets roughly its full limit.

Security-sensitive rules, such as login attempts per IP, may justify failing closed for that rule only. Make the policy a per-rule setting.

### Trading accuracy for latency: local counting with periodic sync

If even one round trip is too slow, or the store cannot keep up, each gateway can count locally and sync with the store in the background:

1. Each gateway keeps a local counter per key and decides immediately.
2. Every 100 ms, it sends its local increments to the store (`INCRBY`) and reads back the global total.
3. It uses the last global total plus its own unsynced local count to decide.

The error is bounded. In the worst case, every gateway allows requests for one sync interval without seeing the others. With 40 gateways, a 100 ms interval and a client sending at 1,000 req/s spread evenly, the overshoot is about 1,000 × 0.1 = 100 extra requests per sync interval, regardless of how many gateways there are. For a limit of 6,000/min that is under 2%, which meets "a few percent". For a limit of 10/min, it is meaningless, so keep strict rules on the synchronous path.

```mermaid
flowchart TD
  R["Request arrives"] --> RULE{"Rule is strict?"}
  RULE -->|"Yes"| SYNC["Atomic script in counter store"]
  RULE -->|"No"| LOCAL["Local counter plus last global total"]
  LOCAL --> BG["Background sync every 100 ms"]
  SYNC --> DEC{"Allowed?"}
  LOCAL --> DEC
  DEC -->|"Yes"| FWD["Forward to backend"]
  DEC -->|"No"| REJ["Return 429"]
```

The decision node on the left is the useful idea: you do not need one strategy for all rules. Low, security-relevant limits go synchronous; high, protective limits go local.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Hot key | One very busy client sends all its checks to one shard | Local counting for that client's high-volume rules; spread keys well (hash tag on client ID) |
| Store failover | Counters on the failed shard reset; clients get a fresh burst | Acceptable for protective limits; replicas reduce the window |
| Slow store | Every request waits | 5 ms timeout, circuit breaker, local fallback |
| Bad rule push | A typo sets a limit to 0 and blocks everyone | Shadow mode first, staged rollout, config validation, instant rollback |
| Retry storms | Rejected clients retry immediately and multiply load | Honest `Retry-After`; publish client guidance on exponential backoff with jitter |
| Clock skew between gateways | Windows disagree | Use store time, as in the script |
| Per-IP limits behind shared NAT | A whole office or mobile carrier shares one IP and gets blocked | Prefer API key or user ID; use generous IP limits only as a flood guard |

A useful operational habit: emit a metric for every rule with labels for decision (allowed, limited, shadow-limited). A sudden rise in `limited` for many keys at once usually means a bad rule, not a sudden wave of abuse ([Observability](../../lessons/22-observability/index.md)).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Central in-memory store with atomic scripts (our choice) | Accurate fleet-wide limits, simple model | One network round trip per request; a store to operate | Most APIs, up to hundreds of thousands of checks/s |
| Local-only limits per gateway | Zero added latency, no dependency | Inaccurate when traffic is uneven across gateways; limit changes with fleet size | Coarse flood protection |
| Local counting plus periodic sync | Low latency, bounded error | Overshoot of about one sync interval of traffic | Very high limits and very high request rates |
| Separate rate limit service | Shared across many proxies and languages | Extra hop and service to run | Many different gateways or service meshes |
| Edge or CDN rate limiting | Stops floods before they reach your network | Coarser keys (IP, path), vendor limits | Volumetric abuse and anonymous traffic |
| Concurrency limits in services | Protect the actual scarce resource | Do not express "per minute" contracts | Slow or expensive operations |

Stripe's engineering post describes using several limiter types together: request-rate limiters, concurrent request limiters, and load shedders that prioritise critical traffic. That is one company's setup, but the layering idea generalises.

## Evolution

**At 10× (500,000 req/s, 1 M checks/s).**

- Scale the counter store to around 40 shards, or move high-volume rules to local counting with sync to cut shard load by an order of magnitude.
- Pre-aggregate in the gateway: batch increments for the same key inside a 10 ms window into one call.
- Add per-tenant **concurrency** limits in backends, because at this scale a few slow endpoints will dominate capacity.

**At 100× (5 M req/s, many regions).**

- Limits become **regional** by default. A truly global limit needs cross-region coordination on every request, adding tens of milliseconds, so it is used only where a contract demands it, and then with local counting plus asynchronous sync between regions ([Multi-region architecture](../../lessons/26-multi-region-architecture/index.md)).
- Move from fixed rules to **adaptive** limits that react to backend health, such as lowering limits for low-priority traffic when error rates climb ([Resilience and disaster recovery](../../lessons/23-resilience-and-disaster-recovery/index.md)).
- Isolate tenants in cells so one tenant's surge only affects its own cell ([Architecture styles](../../lessons/27-architecture-styles/index.md)).

The rate limiter also reappears in later designs: the [notification system](../04-notification-system/index.md) uses the same token bucket to cap messages per user and to respect provider limits.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | What is limited (key, user, IP)? Hard contract or protection? Global or regional? Burst allowed? What happens when the limiter fails? |
| 5–9 | Estimate | 50,000 req/s, 100,000 checks/s, 1 M active keys, ~200 MB of token bucket state, 2 ms budget |
| 9–14 | API | 429 with `Retry-After` and `RateLimit` headers; internal check RPC; rule config with shadow mode |
| 14–18 | Data | Counters are disposable; key design with hash tags; TTL |
| 18–25 | High level | Edge, gateway library, shared store, backend concurrency limits; the sequence diagram |
| 25–40 | Deep dives | Algorithm table and boundary problem; the race and the atomic script; failure policy; local plus sync with the error bound |
| 40–45 | Wrap-up | Hot keys, bad rule pushes, retry storms; 10× and 100× changes |

Likely follow-ups:

- **"Why not just use a fixed window? It is simpler."** It allows up to 2× the limit across a window boundary. If that is fine for your purpose, it is a valid choice; say so explicitly.
- **"How do you limit a client that rotates API keys?"** Add rules on a more stable key, such as the account ID or a device fingerprint, and combine with per-IP flood limits at the edge.
- **"What if the limit must be exact for billing?"** Then the counter is not disposable. Store it durably, make the check part of the same transaction as the billable action, and accept the latency. That is a metering system, not a rate limiter.

## Further reading

- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585): defines `429 Too Many Requests` and its use with `Retry-After`.
- [IETF draft: RateLimit header fields for HTTP](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/): the emerging standard for advertising quotas to clients; check the current revision before implementing.
- [Stripe: Scaling your API with rate limiters](https://stripe.com/blog/rate-limiters): a first-party account of layering rate, concurrency and load-shedding limiters.
- [Cloudflare: How we built rate limiting capable of scaling to millions of domains](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/): the sliding window counter approximation explained with real constraints.
- [Envoy: Global rate limiting](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/other_features/global_rate_limiting): how a widely used proxy separates local and global limiting with a descriptor-based service.
- [Redis: Scripting with Lua](https://redis.io/docs/latest/develop/interact/programmability/eval-intro/): the atomicity guarantees that make the token bucket script safe.
