---
title: "Distributed Rate Limiter"
slug: 03-rate-limiter
order: 3
summary: "Design a rate limiter for a public API that enforces per-key quotas across a fleet of gateways with sub-millisecond overhead, and choose between token bucket and sliding window algorithms."
level: intermediate
estimatedMinutes: 65
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 08-caching, 09-traffic-management-and-load-balancing, 15-partial-failure-timeouts-and-retries]
tags: [rate-limiting, token-bucket, sliding-window, redis, api-gateway]
lastReviewed: 2026-11-29
---

## Problem

A public API serves thousands of customers. One customer's buggy script retries in a tight loop and sends 40,000 requests per second; the database behind the API slows down for everyone. A credential-stuffing botnet tries 2 million passwords against the login endpoint. A free-tier user scrapes the catalogue. Each of these is a different reason to cap request rates, and each needs the same mechanism: count requests per identity over time and reject the excess quickly.

On one server, rate limiting is a dictionary of counters. Across 200 gateway instances behind a load balancer, the counters must be shared or coordinated, the check must add less than a millisecond, and the limiter must not become the single point of failure that takes the API down. This case study designs that shared limiter. It builds on [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md), where rate limiting appears as one of several overload controls.

## Requirements

### Functional requirements

1. Enforce limits per **key**, where a key combines an identity and a scope: API key, user ID, client IP, or tenant, optionally combined with an endpoint or method (for example `apikey:k_123:POST /v1/orders`).
2. Support multiple limits per request, all of which must pass: for example 100 requests per second burst and 50,000 per day per API key, plus 5 login attempts per minute per username.
3. Rules are configured centrally and change without redeploying gateways (propagation within 60 seconds).
4. Rejected requests get `429 Too Many Requests` with `Retry-After` and rate-limit headers describing the quota.
5. Support a **shadow mode** that evaluates new rules and logs would-be rejections without enforcing them.

### Non-functional requirements

1. Added latency: p99 under 1 ms for the limiter check at the gateway, p99.9 under 5 ms.
2. Accuracy: a client may exceed its limit by at most 5% under normal conditions, and by more only during limiter-store failures.
3. Availability: the limiter must never be the reason a valid request fails. If the limiter store is unavailable, fail open for most rules (with local fallback limits) and fail closed for security-critical rules such as login attempts.
4. Scale: 1 million requests per second at peak across the fleet.

### Out of scope

DDoS mitigation at the network layer (volumetric attacks are absorbed by the edge provider before HTTP) and per-request cost-based billing.

## Assumptions and estimates

### Numbered assumptions

1. Peak traffic is 1,000,000 requests per second; average is 300,000 requests per second.
2. 10 million distinct keys are active per day; 2 million are active in any one minute.
3. Each request is checked against 2 limits on average (a short burst limit and a long daily quota).
4. The limiter store is Redis (or a Redis-compatible store) in the same availability zone as the gateways, with a network round trip of 0.2 to 0.5 ms.
5. One Redis shard can execute about 100,000 small Lua scripts per second at comfortable CPU (Redis runs commands on a single thread; simple commands go higher, scripts lower). We plan for 50% utilisation.
6. Each counter or bucket state costs about 100 bytes in Redis including key, value and overhead.
7. 200 gateway instances at peak.

### Store load

- Limit checks per second at peak: `1,000,000 × 2 = 2,000,000 checks/s`.
- If both checks for one request run in a single script (one round trip), store operations are `1,000,000 scripts/s`.
- Shards needed at 50% utilisation: `1,000,000 ÷ (100,000 × 0.5) = 20 shards`.
- With one replica each for failover: 40 Redis processes.

### Memory

- Active keys: `10,000,000 keys × 2 limits × 100 bytes = 2 GB`.
- With replicas: `4 GB`. Memory is trivial; CPU and round trips are the constraint.

### Latency budget

A gateway request already pays for TLS, routing and the upstream call. One in-zone round trip of about 0.3 ms plus script execution of about 0.02 ms fits the 1 ms p99 budget. A second sequential round trip would not leave much margin, which is why all limits for one request are checked in one script call.

### Local alternative

If each gateway counted locally without sharing, each would see `1 ÷ 200` of a client's traffic (with round-robin load balancing), so a 100-requests-per-second limit would become 20,000 per second fleet-wide. Local-only counting does not work for per-key limits unless traffic for a key is pinned to one gateway.

## API

The limiter is used in two ways: as a library inside the gateway that talks to the store directly, and as a small internal service for non-gateway callers (batch jobs, other services). The internal service API:

```http
POST /v1/ratelimit/check
Content-Type: application/json

{
  "descriptors": [
    {"rule": "apikey-burst", "key": "apikey:k_123"},
    {"rule": "apikey-daily", "key": "apikey:k_123"}
  ],
  "cost": 1
}
```

```json
{
  "allowed": false,
  "results": [
    {"rule": "apikey-burst", "allowed": false, "limit": 100, "remaining": 0, "resetMs": 350},
    {"rule": "apikey-daily", "allowed": true, "limit": 50000, "remaining": 31877, "resetMs": 40211000}
  ],
  "retryAfterMs": 350
}
```

The client-facing response when a request is rejected:

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 1
RateLimit-Policy: "burst";q=100;w=1, "daily";q=50000;w=86400
RateLimit: "burst";r=0;t=1
Content-Type: application/problem+json

{"type": "https://api.example.com/errors/rate-limited",
 "title": "Rate limit exceeded",
 "detail": "Burst limit of 100 requests per second for this API key."}
```

`429` and `Retry-After` are standardised (RFC 6585 and RFC 9110). The `RateLimit` and `RateLimit-Policy` fields follow an IETF HTTP API working group draft whose exact syntax has changed across revisions; many APIs still use the older `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset` headers. Pick one form and document it.

Rule configuration (admin API):

```http
PUT /v1/ratelimit/rules/apikey-burst
{
  "match": {"keyType": "apikey"},
  "algorithm": "token_bucket",
  "capacity": 100,
  "refillPerSecond": 100,
  "mode": "enforce",
  "onStoreFailure": "fail_open_local"
}
```

## Data model

### Rule configuration (relational DB, cached in every gateway)

| Column | Type | Notes |
| --- | --- | --- |
| `rule_id` | `VARCHAR(64)` primary key | |
| `match` | `JSONB` | Key type, endpoint pattern, tenant tier |
| `algorithm` | `ENUM` | `token_bucket`, `sliding_window` |
| `limit` / `capacity` | `INT` | Requests or tokens |
| `window_s` / `refill_per_s` | `INT` / `DOUBLE` | |
| `mode` | `ENUM` | `enforce`, `shadow`, `off` |
| `on_store_failure` | `ENUM` | `fail_open`, `fail_open_local`, `fail_closed` |
| `version` | `BIGINT` | Incremented on change |

Gateways load all rules (a few thousand rows, under 1 MB) at start and poll or subscribe for version changes. Rule evaluation needs no network call.

### Limiter state (Redis, sharded by key)

| Key | Value | TTL | Algorithm |
| --- | --- | --- | --- |
| `rl:{apikey:k_123}:burst` | hash `{tokens: 37.5, ts_ms: 1764411302123}` | `capacity ÷ refill + 1 s` | Token bucket |
| `rl:{apikey:k_123}:daily:20261129` | integer counter | 2 days | Fixed window (daily quotas) |
| `rl:{user:42}:login:29411830` | integer counter for the current minute | 2 minutes | Sliding window counter (current) |
| `rl:{user:42}:login:29411829` | integer counter for the previous minute | 2 minutes | Sliding window counter (previous) |

The `{...}` braces are a Redis Cluster hash tag: all keys for the same identity land on the same shard, so one Lua script can check every limit for that identity atomically. Access pattern: read-modify-write of a few keys per request, never scans.

## High-level design

```mermaid
flowchart LR
    C[Clients] --> EDGE[Edge / CDN<br/>coarse IP limits]
    EDGE --> LB[Load balancer]
    LB --> G1[Gateway 1<br/>rules cache + local fallback]
    LB --> G2[Gateway 2]
    LB --> GN[Gateway N]
    G1 & G2 & GN --> RC[(Redis cluster<br/>20 shards, hash-tagged keys)]
    G1 & G2 & GN --> UP[Upstream services]
    CFG[(Rules DB)] --> RS[Rules service] -. push versions .-> G1 & G2 & GN
    G1 & G2 & GN -. decisions, shadow logs .-> LOG[[Metrics + log stream]]
```

Notice the layering: the edge drops abusive IP floods cheaply before they reach the gateways, and the shared Redis cluster handles precise per-key limits.

### Critical path: a rate-limited request

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant R as Redis shard for apikey k_123
    participant U as Upstream
    C->>G: POST /v1/orders (API key k_123)
    G->>G: authenticate key, match rules (in memory)
    G->>R: EVALSHA check_limits(keys, now_ms, cost=1)
    alt store responds within 2 ms
        R-->>G: [allowed=1, remaining=37, reset_ms=0]
        G->>U: forward request
        U-->>G: 201
        G-->>C: 201 + RateLimit headers
    else store timeout or error
        G->>G: apply local fallback bucket (limit ÷ gateway count)
        G->>U: forward if local bucket allows
        G-->>C: response (decision logged as degraded)
    end
```

Notice the strict 2 ms timeout on the store call and the explicit degraded path, which is what keeps the limiter from becoming an outage amplifier ([Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md)).

## Deep dives

### Deep dive 1: token bucket vs sliding window

Four algorithms are common. Their differences show up at window boundaries and in burst behaviour.

**Fixed window counter.** Count requests in the current calendar window (for example, the current minute) and reject once the count exceeds the limit. One integer per key per window, one `INCR` per request. The flaw is the boundary: with a limit of 100 per minute, a client can send 100 requests at 12:00:59 and 100 more at 12:01:00, which is 200 requests in 2 seconds. Acceptable for daily quotas, poor for protecting a backend.

**Sliding window log.** Store a timestamp per request in a sorted set; on each request, remove entries older than the window and count the rest. Exact, but memory is proportional to the limit: a 10,000-per-hour limit stores up to 10,000 timestamps per key. At 10 million keys that is too much.

**Sliding window counter.** Keep counts for the current and previous fixed windows and weight the previous one by how much of it still overlaps the sliding window:

```text
estimate = prev_count × (1 − elapsed_in_current ÷ window) + curr_count
allow if estimate + cost ≤ limit
```

Example: limit 100 per minute; the previous minute had 80 requests; we are 15 seconds into the current minute, which has 30 requests so far. `estimate = 80 × (1 − 15/60) + 30 = 80 × 0.75 + 30 = 90`. The next request is allowed (91 ≤ 100). The approximation assumes the previous window's requests were evenly spread. Cloudflare reported that on real traffic this approach had a very small error rate compared with an exact log. It costs two integers per key.

**Token bucket.** A bucket holds up to `capacity` tokens and refills at `rate` tokens per second. Each request removes `cost` tokens or is rejected. State is two numbers: token count and last refill time. Refill is computed lazily on each request:

```text
tokens = min(capacity, tokens + (now − last_ts) × rate)
if tokens ≥ cost: tokens −= cost; allow
else: reject; retry_after = (cost − tokens) ÷ rate
```

Example: capacity 100, rate 10 per second. An idle client can burst 100 requests instantly, then sustain 10 per second. After a burst empties the bucket, the next token arrives in 0.1 s. Token bucket separates **burst size** from **sustained rate**, which matches how most APIs want to behave: allow a page load that fires 30 calls at once, but not 30 calls every second forever. **Leaky bucket** is the mirror image: requests enter a queue that drains at a constant rate, which smooths output but adds queueing delay, so it suits traffic shaping more than API admission.

| Algorithm | State per key | Boundary burst | Burst control | Exactness | Best use |
| --- | --- | --- | --- | --- | --- |
| Fixed window | 1 int | Up to 2x limit | None | Exact per window | Daily/monthly quotas |
| Sliding log | O(limit) timestamps | None | None | Exact | Low limits, high-value actions |
| Sliding window counter | 2 ints | Small | None | Approximate | Login attempts, per-minute limits |
| Token bucket | 1 float + 1 timestamp | None | Explicit capacity | Exact for the model | General API rate limits |

**Decision.** Token bucket for per-second and per-minute API limits; fixed window for daily quotas (where boundary bursts do not matter and humans read "resets at midnight UTC"); sliding window counter for login and other security limits, where a predictable "no more than 5 in any 60 seconds" is easy to explain.

The token bucket script, run atomically in Redis:

```lua
-- KEYS[1] = bucket key; ARGV = capacity, refill_per_ms, now_ms, cost
local cap, rate, now, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), tonumber(ARGV[4])
local b = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(b[1]) or cap
local ts = tonumber(b[2]) or now
tokens = math.min(cap, tokens + math.max(0, now - ts) * rate)
local allowed = 0
if tokens >= cost then tokens = tokens - cost; allowed = 1 end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(cap / rate) + 1000)
return {allowed, math.floor(tokens)}
```

Passing `now_ms` from the gateway means gateway clock skew affects refill. An alternative is to call `redis.call('TIME')` inside the script so the shard's clock is the only clock, which removes skew between gateways. Newer Redis versions replicate script effects rather than the script itself, which makes reading `TIME` inside scripts safe for replication.

### Deep dive 2: where the counters live

Three architectures trade accuracy against latency and availability.

**Centralised store (chosen).** Every check is a round trip to a sharded Redis cluster. Accuracy is exact within the algorithm. Cost: 0.3 ms of latency per request and a hard dependency on the store, mitigated by the failure policy below.

**Local counters with periodic synchronisation.** Each gateway keeps local buckets and every 100 ms or so pushes deltas to the store and pulls the global total. No per-request round trip. Over-admission is bounded by the sync interval: with 200 gateways and a 100 ms interval, a client can overshoot by up to about `rate × 0.1 s` per gateway in the worst case before the global view catches up. Good for very high-volume, low-precision limits (for example per-tenant 1 million per second), poor for small limits such as 5 logins per minute.

**Sticky routing.** Route all traffic for a key to one gateway (consistent hashing on the API key at the load balancer) so local counting is exact. This removes the store but makes the load balancer key-aware, creates hot gateways for heavy customers, and loses state on gateway restarts.

A hybrid is common: a cheap local pre-check rejects obviously abusive keys (a client already 10x over its limit) without a round trip, and everything else goes to the central store. Envoy's architecture reflects this split, offering both a local rate-limit filter and a global rate-limit service.

**Hot keys.** One very busy key maps to one shard. A tenant sending 200,000 requests per second would use 2 shards' worth of capacity on one shard. Options: give that tenant a local-sync limit instead of a central one, or split its bucket into `n` sub-buckets on different shards, each with `limit ÷ n`, and pick one at random per request. Splitting trades accuracy for throughput.

### Deep dive 3: failure policy and correctness under failure

The limiter protects the API; it must not take the API down. Decide per rule what happens when the store is slow or unavailable:

- **Fail open with local fallback** (default for traffic-shaping rules). The gateway switches to a local token bucket sized `limit ÷ number of healthy gateways`, plus a safety margin. Clients may see slightly uneven enforcement for the duration, which is better than a total outage.
- **Fail closed** (login attempts, password reset, SMS sending, anything that costs money or enables abuse). If the store is unavailable, reject with `503` and `Retry-After`. Brief unavailability of login is preferable to unbounded password guessing.
- **Circuit breaker.** After a run of store timeouts, the gateway stops calling the store for a few seconds and uses the fallback, so a struggling store is not hammered by retries.

Redis replication is asynchronous. If a primary fails, a replica may be a few hundred milliseconds behind, so some counts are lost and clients get a little extra quota. For rate limiting this is acceptable; for billing it would not be, which is why billing quotas should be reconciled from request logs rather than from limiter state ([Consistency models](../lessons/16-consistency-models.md)).

**Retry storms.** Clients that receive `429` often retry immediately. Return an accurate `Retry-After` (computed from the bucket's refill time) and document exponential backoff with jitter. Rejecting a request costs a few microseconds of gateway CPU and one store call; to make rejection cheaper still, cache "this key is blocked until T" in the gateway for the `Retry-After` duration, so repeated attempts are rejected locally.

## Alternatives considered

| Decision | Chosen | Alternative | Why not |
| --- | --- | --- | --- |
| Main algorithm | Token bucket | Sliding window log | Memory grows with the limit |
| State location | Central Redis cluster | Local + periodic sync | Inaccurate for small limits |
| Store | Redis with Lua scripts | Relational DB counters | Row locks and disk writes at 1 million ops per second are impractical |
| Store | Redis | Managed KV store with atomic counters | Workable; higher per-op latency (several ms) breaks the 1 ms budget |
| Deployment | Library in gateway | Separate limiter service on every call | Extra network hop; service kept only for non-gateway callers |
| Failure mode | Per-rule policy | Global fail-open | Unsafe for login and SMS endpoints |

## Bottlenecks and failure modes

- **Single shard overload** from a hot key. Detect with per-key request rates in the gateway; mitigate with sub-bucket splitting or local-sync rules for that tenant.
- **Store latency regression** (a slow command, a large key, a noisy neighbour). The 2 ms timeout and circuit breaker cap the blast radius; alert on p99 store latency over 1 ms.
- **Clock skew** across gateways corrupting refill calculations when `now` is passed in. Use the store's clock or bound skew with NTP monitoring.
- **Rule misconfiguration** (a limit of 10 instead of 10,000). Shadow mode first, staged rollout of rule changes, and an alert on a sudden rise in `429` rate per rule.
- **Memory leak through unbounded key cardinality.** An attacker sending random API keys or spoofed headers creates millions of buckets. Rate-limit only after authentication for per-key rules; for per-IP rules, keys are naturally bounded by real IPs, and every key has a TTL.
- **Load balancer imbalance** making local fallback limits unfair. The fallback is deliberately approximate; it only runs during incidents.

## Security and abuse

1. **Choose identity carefully.** Client IPs are shared by NATs, mobile carriers and corporate proxies, so per-IP limits must be generous. Prefer authenticated identities. Read the client IP only from the header set by your own edge (for example the rightmost untrusted entry in `X-Forwarded-For`), never from client-controlled headers.
2. **Multi-dimensional limits for login.** Limit per username (stops guessing one account), per IP (stops one source), and globally per endpoint (stops distributed credential stuffing). Combine with breached-password checks and step-up challenges ([Security fundamentals](../lessons/14-security-fundamentals.md)).
3. **Cost-weighted limits.** An expensive search query can consume 10 tokens; a cheap read 1. This stops attackers from choosing the most expensive endpoint.
4. **Information leakage.** Rate-limit headers reveal quotas; that is fine for API keys but avoid exposing remaining login attempts per username.
5. **Enumeration via `429` timing.** Responses for valid and invalid usernames should be limited identically.

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Limiter check latency p99 (gateway-observed) | under 1 ms |
| Requests failed because of the limiter itself (not legitimate 429s) | under 0.001% |
| Rule propagation time | 99% within 60 s |

### Metrics and alerts

- Decisions per rule: allowed, rejected, shadow-rejected, degraded (fallback used). Alert when degraded decisions exceed 1% for 5 minutes.
- `429` rate per rule and per top-N keys. Alert on a step change after a rule deploy.
- Redis CPU per shard (alert above 70%), p99 command latency, replication lag, memory and evictions (evictions should be zero; set `maxmemory-policy` to `volatile-ttl` or `noeviction` deliberately).
- Gateway circuit-breaker state.
- Top keys by request rate, to spot hot keys before they hurt a shard.

### Cost drivers

The limiter is cheap compared with what it protects. At 1 million checks per second the main cost is 40 Redis processes (20 primaries and 20 replicas) sized for CPU, not memory, and the cross-zone network traffic if gateways call shards in other zones. Keep shards zone-local and replicate across zones. The hidden cost is engineering: rule management, shadow mode tooling and customer support for "why was I limited". Good rate-limit headers and a self-serve quota page reduce that.

## Evolution

**At 10x (10 million requests per second).** 200 shards at the same utilisation. At that point consider a two-tier scheme: local-sync limits for large tenants with high quotas (where 1% overshoot is a rounding error) and central checks for small limits. Move rule evaluation for the edge tier into the CDN so floods never reach the origin.

**At 100x or multi-region.** A single global count requires cross-region round trips of 50 to 150 ms, far outside the budget. Options: split each global limit across regions in proportion to recent traffic (each region enforces its share locally and rebalances every few seconds), or accept per-region limits and document them. Rebalancing shares is a small control loop; see [Multi-region architecture](../lessons/22-multi-region-architecture.md). At this scale, adaptive concurrency limits (reject based on observed upstream latency, not only fixed quotas) become more valuable than static rules.

## Interview-style questions

1. Explain why a fixed window limiter can allow twice the limit, and how token bucket avoids it.
<details><summary>Answer</summary>

Fixed windows reset at boundaries, so a client can use the full limit at the end of one window and again at the start of the next: 100 at 12:00:59 and 100 at 12:01:00. Token bucket has no boundaries. Tokens refill continuously at the sustained rate, and the bucket's capacity caps how many can be spent at once, so the most a client can do in any interval `t` is `capacity + rate × t`.

</details>

2. Your Redis cluster for rate limiting goes down. What happens to the API?
<details><summary>Answer</summary>

It depends on per-rule policy. Most rules fail open to a local bucket sized at the limit divided by the number of gateways, so traffic flows with approximate enforcement. Security and cost-sensitive rules (login, SMS) fail closed and return `503`. A circuit breaker stops gateways from hammering the store, and alerts fire on degraded decisions. The API stays up.

</details>

3. Why check all limits for a request in one Lua script?
<details><summary>Answer</summary>

One round trip keeps the check within the 1 ms latency budget, and running inside one script makes the check-and-update atomic, so concurrent requests from the same key cannot both read the same remaining count. Hash-tagging keys by identity puts them on one shard so one script can touch all of them.

</details>

4. A customer complains they are limited at 80 requests per second although their limit is 100. What could cause it?
<details><summary>Answer</summary>

Possibilities: requests cost more than 1 token on some endpoints; a second rule (per IP or per endpoint) is stricter; the store was degraded and local fallback limits were in effect with uneven load balancing; the customer's traffic is bursty, so the bucket empties during spikes even though the average is 80; or clock skew affected refill. The decision logs per rule identify which.

</details>

5. How would you rate limit a tenant across three regions to 10,000 requests per second total?
<details><summary>Answer</summary>

Do not do a cross-region check per request. Give each region a share (for example in proportion to the last minute's traffic: 5,000, 3,000, 2,000), enforce locally with token buckets, and have a coordinator rebalance shares every few seconds. Total overshoot is bounded by the rebalance interval. If the business accepts it, simpler per-region limits are also valid.

</details>

## Further reading

- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585) — defines `429 Too Many Requests`.
- [RFC 9110: HTTP Semantics, Retry-After](https://www.rfc-editor.org/rfc/rfc9110#field.retry-after) — how clients should interpret retry timing.
- [IETF draft: RateLimit header fields for HTTP](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/) — the work-in-progress standard for quota headers.
- [Scaling your API with rate limiters (Stripe)](https://stripe.com/blog/rate-limiters) — a first-party account of request rate limiters, concurrency limiters and load shedders.
- [How we built rate limiting capable of scaling to millions of domains (Cloudflare)](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/) — the sliding window counter approximation measured on real traffic.
- [Envoy: global rate limiting](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/other_features/global_rate_limiting) — how a proxy integrates local and global limits.
- [Redis: scripting with Lua](https://redis.io/docs/latest/develop/interact/programmability/eval-intro/) — atomicity and replication semantics of scripts.
- Course lessons: [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md), [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).
