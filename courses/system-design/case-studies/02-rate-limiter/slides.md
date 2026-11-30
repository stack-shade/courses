---
title: "Design a rate limiter"
subtitle: "Case study 2: fair limits across a fleet, in under 2 ms"
---

<!-- layout: title -->
# Design a rate limiter
Fair limits across a fleet of gateways, in under two milliseconds

???
One client with a retry bug can take down an API for everyone. In this case study we design the component that stops that: a rate limiter shared by a fleet of gateways. We will see why the hard part is not counting, but counting correctly across forty machines without slowing every request.

---

<!-- layout: bullets -->
# Requirements
- Limit by API key, user, IP or route, with several rules per request
- Allow bursts up to a configured size
- Return `429` with `Retry-After` and `RateLimit` headers
- Change rules without deploys; support **shadow mode**
- Never let a limiter failure take the API down

???
The functional side is simple: count by key and reject over the limit. The non-functional side is where the design lives. The check must add less than two milliseconds, work across the whole fleet, and fail safely. Shadow mode lets us test a new rule by logging instead of blocking.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **50,000 req/s** at peak through 40 gateways
- **100,000 checks/s**, with 2 rules per request
- **~200 MB** of token bucket state for 1 M active keys
- **2 ms** p99 budget: one round trip, no more

???
Two rules per request double the check rate. Token bucket state is tiny, about a hundred bytes per key with overhead, so a million active keys fit in a couple of hundred megabytes. The latency budget allows exactly one network round trip, which shapes everything that follows.

---

<!-- layout: code -->
# What clients see
```http
HTTP/1.1 429 Too Many Requests
Retry-After: 3
RateLimit-Policy: "per-key";q=100;w=60
RateLimit: "per-key";r=0;t=3
Content-Type: application/problem+json

{ "title": "Too many requests",
  "retry_after_seconds": 3 }
```

???
RFC 6585 defines the 429 status. The RateLimit header fields come from an IETF draft whose names have changed between revisions, so pin the version you implement. Honest retry hints matter: they turn a retry storm into a polite pause.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  C["Clients"] --> E["Edge: per-IP"]
  E --> G["Gateway fleet"]
  G --> S[("Counter store")]
  G --> B["Backends"]
  CFG["Rules config"] --> G
```
Layers: edge floods, gateway per-key rules, backend concurrency.

???
The edge blocks obvious floods by IP before they cost anything. Gateways run the limiter as a library that talks straight to a sharded in-memory counter store, so all forty gateways see the same counts. Backends can add concurrency limits for expensive operations.

---

<!-- layout: diagram -->
# The check, step by step
```mermaid
sequenceDiagram
  participant C as Client
  participant G as Gateway
  participant S as Counter store
  participant B as Backend
  C->>G: Request with API key
  G->>S: Atomic token bucket script
  S-->>G: allowed, remaining
  G->>B: Forward if allowed
  G-->>C: 200, or 429 with Retry-After
```

???
The check happens before any backend work. A rejected request costs one round trip to the store and nothing else. When a request matches two rules, both scripts are pipelined into the same round trip.

---

<!-- layout: compare -->
# Fixed window versus token bucket
## Fixed window
- One counter per minute, reset at the boundary
- 100 at 10:00:59 plus 100 at 10:01:00
- Up to **2×** the limit in two seconds
## Token bucket
- Refill at a steady rate up to a capacity
- Burst size and rate are separate knobs
- Per-request cost fits naturally

???
The fixed window is simple but leaks double the limit across a boundary. The sliding window counter fixes most of that with two counters and a weighted estimate. We choose the token bucket because its two knobs, sustained rate and burst size, are easy to explain, and expensive calls can spend more tokens.

---

<!-- layout: statement -->
# Read, decide, write must be one atomic step
Two gateways reading "1 token left" at once will both allow.

???
This is the classic race. If each gateway reads the counter, decides locally and writes back, concurrent requests double-spend tokens. The fix is to move the whole decision into the store, where a script runs atomically on its shard.

---

<!-- layout: anim -->
# The double-spend race and its fix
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

???
Two gateways read the same bucket at the same moment and both see one token. Both allow, both write zero, and the client got two requests for one token. The fix sends one script to the store, which runs it atomically on its shard. The second gateway then sees zero tokens and returns a 429.

---

<!-- layout: code -->
# Token bucket, inside the store
```lua
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local s = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(s[1]) or capacity
local ts = tonumber(s[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - ts) * rate)
local allowed = 0
if tokens >= cost then tokens = tokens - cost; allowed = 1 end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', tostring(now))
redis.call('EXPIRE', KEYS[1], math.ceil(2 * capacity / rate))
return { allowed, tostring(tokens) }
```

???
This is a condensed version of the script in the article, where capacity, rate and cost are read from the arguments. Three details matter. Time comes from the store, so forty gateway clocks cannot disagree. Tokens are refilled lazily from elapsed time, with no timers. And the TTL makes idle keys disappear, so memory tracks active clients only.

---

<!-- layout: compare -->
# When the store fails
## Fail closed or fail open
- Closed: the limiter becomes the outage
- Open: no protection during the incident
## Fall back to local limits
- 5 ms timeout plus circuit breaker
- Each gateway enforces `limit / 40`
- Strict login rules may fail closed

???
Failing closed makes the limiter's availability a ceiling on the API's availability. Failing open removes protection exactly when an attacker might be active. Falling back to a per-gateway slice of the limit keeps approximate protection with no dependency, and security-critical rules can still choose to fail closed.

---

<!-- layout: numbers -->
# Local counting with sync: the error bound
- **100 ms** sync interval between gateway and store
- **1,000 req/s** from one client, spread evenly
- **≈ 100** extra requests per interval, at most
- **< 2%** overshoot on a 6,000/min limit

???
If one round trip is too slow, gateways can count locally and sync every hundred milliseconds. The worst case is one interval of the client's traffic passing unseen. That is fine for high protective limits, and useless for a limit of ten logins per hour, so strict rules stay synchronous.

---

<!-- layout: bullets -->
# Failure modes to name
- **Hot key**: one client floods one shard, so count it locally
- **Bad rule push**: limit 0 blocks everyone, so use shadow mode first
- **Retry storms**: honest `Retry-After` and client backoff with jitter
- **Shared NAT**: per-IP limits block whole offices, so prefer keys

???
The most damaging failure is usually self-inflicted: a bad rule pushed to the whole fleet. Treat rule changes like code, with validation, shadow mode and staged rollout. Watch a metric of limited requests per rule; a sudden rise across many keys usually means a bad rule, not an attack.

---

<!-- layout: bullets -->
# At 10× and 100×
- **10×**: more shards, batch increments per key in 10 ms windows
- **10×**: per-tenant concurrency limits in backends
- **100×**: regional limits by default; global only when contracts demand
- **100×**: adaptive limits driven by backend health

???
At ten times the traffic, we shard the store further and move high-volume rules to local counting. At a hundred times, a global limit costs a cross-region round trip, so limits become regional and adaptive, lowering low-priority traffic first when backends struggle.

---

<!-- layout: quiz -->
# The store is unreachable. What should a gateway do by default?
- Reject every request until the store returns
- Allow every request with no limit at all
- Enforce a local slice of each limit, with a circuit breaker (correct)
- Retry the store until the request times out

???
The best default is the local fallback. Rejecting everything makes the limiter the outage, allowing everything removes protection, and retrying until timeout adds latency to every request while the store is down. A circuit breaker stops the gateway from waiting on a dead dependency.

---

<!-- layout: recap -->
# Recap
- Rate limiting protects capacity, fairness and cost
- Token bucket: rate plus burst, two numbers per key
- Atomic script in a shared store prevents double-spending
- Fail to local limits, not open or closed, by default
- Local counting plus sync trades bounded error for latency

???
A rate limiter is a small component with outsized blast radius. Pick an algorithm whose knobs people understand, make the decision atomic, keep exactly one round trip, and decide in advance how it fails. Next we go deeper into data, designing the distributed key-value store that systems like this rely on.
