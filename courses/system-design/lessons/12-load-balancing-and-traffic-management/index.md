---
title: "Load balancing and traffic management"
slug: "12-load-balancing-and-traffic-management"
number: 12
module: "building-blocks"
summary: "L4 and L7 balancing, algorithms, health checks, service discovery, API gateways and rate limiting."
objectives:
  - "Choose between L4 and L7 load balancing"
  - "Compare round robin, least connections and power of two choices"
  - "Design health checks and a rate limiter"
prerequisites: ["04-how-a-request-travels", "11-scaling-the-application-tier"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Mitzenmacher: The Power of Two Choices in Randomized Load Balancing"
    url: "https://www.eecs.harvard.edu/~michaelm/postscripts/tpds2001.pdf"
  - title: "Maglev: A Fast and Reliable Software Network Load Balancer (NSDI 2016)"
    url: "https://research.google/pubs/maglev-a-fast-and-reliable-software-network-load-balancer/"
  - title: "Envoy: supported load balancers"
    url: "https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers"
  - title: "RFC 6585: Additional HTTP Status Codes (429 Too Many Requests)"
    url: "https://www.rfc-editor.org/rfc/rfc6585"
  - title: "Kubernetes: container probes"
    url: "https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#container-probes"
  - title: "Cloudflare: How we built rate limiting capable of scaling to millions of domains"
    url: "https://blog.cloudflare.com/counting-things-a-lot-of-different-things/"
---

## Why this matters

A public API runs on 40 stateless instances, as in the previous lesson. Traffic peaks at 20,000 requests per second (req/s). The load balancer sends requests in strict rotation. Most requests take 30 ms, but report exports take 4 s. Rotation does not care: an instance that happens to get three exports in a row has a queue of slow work while its neighbours sit idle. The p99 latency for everyone on that instance jumps from 80 ms to over a second.

Then one customer's script goes into a loop and sends 5,000 req/s by itself, a quarter of total capacity. Nothing in the system distinguishes that script from real users, so everyone slows down.

Finally, an instance's disk fills up. It still accepts TCP connections, so the load balancer keeps sending it traffic, and one fortieth of all requests fail with errors.

All three problems live in the traffic layer: how requests are spread, how bad backends are detected, and how much any one client is allowed to send. This lesson covers each.

## Mental model

Think of a busy restaurant host. The host decides which table section each party goes to (the algorithm), watches which waiters are overwhelmed or missing (health checks), keeps a list of which waiters are on shift (service discovery), and turns away a group that keeps returning every two minutes to order one glass of water (rate limiting). The host never cooks. They just decide where work goes and whether it is admitted at all.

```mermaid
flowchart LR
  C["Clients"] --> E["Edge: DNS, CDN, anycast"]
  E --> L4["L4 balancer"]
  L4 --> L7["L7 proxy or gateway"]
  L7 --> RL["Rate limiter"]
  RL --> P1["Service pool A"]
  RL --> P2["Service pool B"]
  SD["Service discovery"] --> L7
  HC["Health checks"] --> L7
```

Large systems stack several of these hosts. DNS or anycast picks a region or point of presence. A layer-4 balancer spreads connections across a fleet of proxies. Those layer-7 proxies, often acting as an API gateway, look inside each HTTP request, apply authentication and rate limits, and route to the right service pool. Each layer does one job with the information it can see.

## L4 versus L7 balancing

The "L" refers to layers of the network model. A **layer-4 (L4)** balancer sees TCP or UDP: source and destination addresses and ports. A **layer-7 (L7)** balancer terminates the connection, parses the HTTP request, and sees the method, path, headers and cookies.

| | L4 balancer | L7 balancer |
|---|---|---|
| Unit of balancing | Connection (or packet flow) | Request |
| Sees | IPs, ports, protocol | Paths, headers, cookies, gRPC methods |
| TLS | Usually passes it through | Usually terminates it |
| Cost per request | Very low; can forward millions of packets per second per core | Higher; parses every request |
| Can do | Spread connections, preserve client IP, any protocol | Path routing, retries, header rewrites, auth, canary splits |
| Weak spot | Long-lived connections stay on one backend | More CPU, more config, another hop to operate |

A subtle problem with L4: it balances connections, not requests. HTTP/2 and gRPC multiplex many requests over one long-lived connection. If a client opens one connection, an L4 balancer pins all its requests to one backend for hours. An L7 proxy spreads each request independently. This is why gRPC services usually need an L7 proxy or client-side balancing.

L4 balancers are often software running on ordinary servers. Google's Maglev paper describes one such design: many identical balancers announce the same address, routers spread packets across them using equal-cost multipath (ECMP), and each balancer uses consistent hashing on the connection's 5-tuple so every packet of a connection reaches the same backend even when balancers are added or removed.

## Balancing algorithms

The algorithm decides which healthy backend gets the next request.

**Round robin.** Send to each backend in turn. Simple and fair when requests cost about the same and backends are identical. It ignores how busy each backend is, which is the failure in the opening story. **Weighted round robin** gives bigger machines a larger share.

**Least connections (or least outstanding requests).** Send to the backend with the fewest requests in progress. This adapts to slow requests and slow backends, because a backend stuck on exports accumulates outstanding requests and stops receiving new ones. The catch: with many balancer instances, each one only knows its own counts. When a new backend joins with zero connections, every balancer may send it everything at once (a herding effect).

**Power of two choices.** Pick two backends at random and send to the one with fewer outstanding requests. It sounds too simple to matter, but the result from Mitzenmacher's work is striking. In the classic model of throwing n balls into n bins, picking one bin at random gives a fullest bin of about log n / log log n. Picking the better of two random bins drops that to about log log n / log 2, an exponential improvement. In practice it gets most of the benefit of least-connections while avoiding herding, because two random picks rarely all land on the same new backend. Envoy's least-request balancer uses this approach by default.

```anim
{
  "type": "array",
  "title": "Power of two choices across six backends",
  "frames": [
    { "values": [5, 2, 7, 3, 1, 4], "caption": "Outstanding requests on backends 0 to 5 before three new requests arrive." },
    { "values": [5, 2, 7, 3, 1, 4], "pointers": { "a": 0, "b": 3 }, "highlight": [0, 3], "caption": "Random picks: backends 0 and 3. Backend 3 has fewer, 3 against 5." },
    { "values": [5, 2, 7, 4, 1, 4], "pointers": { "a": 2, "b": 4 }, "highlight": [2, 4], "done": [3], "caption": "Backend 3 now has 4. Next picks: 2 and 4, and 1 beats 7." },
    { "values": [5, 2, 7, 4, 2, 4], "pointers": { "a": 1, "b": 5 }, "highlight": [1, 5], "done": [4], "caption": "Backend 4 now has 2. Next picks: 1 and 5, and 2 beats 4." },
    { "values": [5, 3, 7, 4, 2, 4], "done": [1], "muted": [2], "caption": "Every request went to the lighter of its pair; backend 2 with 7 got none." }
  ]
}
```

Notice that the busiest backend is never chosen while any pair includes a lighter one, and no global view is needed.

**Hashing.** Hash a key (client IP, user ID, cache key) to choose a backend, so the same key reaches the same backend. This is useful when backends hold per-key caches. Plain `hash mod N` remaps almost every key when N changes, so use consistent hashing (ring hash, Maglev hashing) to move only about 1/N of keys. Lesson 10 covered consistent hashing for data; the same idea applies to traffic.

```mermaid
flowchart TD
  R["New request"] --> Q{"Need key affinity?"}
  Q -->|Yes| H["Consistent hashing"]
  Q -->|No| V{"Similar request cost?"}
  V -->|Yes| RR["Round robin"]
  V -->|No| P2["Power of two choices on outstanding requests"]
```

Read the diagram as a default path. If you need affinity, hash; if requests are uniform, round robin is fine; otherwise use least-outstanding with two random choices.

### Slow start and connection draining

When a backend joins, its caches are cold and its runtime may still be compiling hot code paths. Many balancers support **slow start**: ramp the new backend's weight up over, say, 30–60 seconds. When a backend leaves, **draining** stops new requests and lets in-flight ones finish before it is removed. Without draining, every deploy produces a burst of errors.

## Health checks

A health check answers one question for the balancer: should this backend receive traffic right now?

**Active checks.** The balancer calls an endpoint such as `/healthz` every few seconds. A backend is marked unhealthy after, say, 3 consecutive failures and healthy again after 2 successes. With a 5-second interval, detection takes about 15 seconds. During that time roughly 1/N of requests go to a broken backend.

**Passive checks (outlier detection).** The balancer watches real traffic. If a backend returns five consecutive 5xx errors or its latency is far above its peers, eject it for a period. Passive checks react in milliseconds under load and catch problems an endpoint check misses, such as a full disk that only breaks writes.

Use both. Active checks find backends that are down when traffic is low; passive checks find backends that are subtly broken under real load.

### What a health endpoint should test

Kubernetes separates three probes, and the split is useful everywhere:

- **Liveness**: is the process stuck? If it fails, restart the process. Keep it shallow: can the process answer at all?
- **Readiness**: can it serve traffic now? If it fails, stop routing to it but do not restart it. Fail readiness while warming up, while draining, or when the instance's own critical resource (such as its local disk) is broken.
- **Startup**: has it finished starting? Prevents slow-starting apps from being killed by liveness checks.

Do not make every instance's readiness depend on a shared database. If the database blips, every instance fails at once and the balancer has nowhere to send traffic.

> [!WARNING]
> Decide what happens when most backends look unhealthy. If a bad health check fails everywhere, ejecting everything causes a total outage. Envoy, for example, has a "panic threshold" (50% by default): when fewer than that share of hosts are healthy, it balances across all hosts and ignores health status. Failing open is usually better than serving nothing.

## Service discovery and API gateways

Instances come and go every minute in an autoscaled fleet, so the balancer needs a live list of backends.

**DNS-based discovery** returns a set of addresses for a name. It works with everything, but clients and resolvers cache answers for the TTL, and some clients ignore TTLs, so changes propagate slowly.

**A registry** (a key-value store or the orchestrator's API) holds the current set. Either a proxy watches it and updates its pool (**server-side discovery**), or a client library watches it and balances itself (**client-side discovery**). Client-side discovery removes a hop but puts balancing logic into every language's client. A service mesh moves that logic into a sidecar or node proxy that every service talks through.

An **API gateway** is an L7 proxy at the edge of your system with extra duties: terminate TLS, authenticate requests, enforce rate limits and quotas, route `/orders/*` to the order service, translate protocols, and record metrics per client. Keep business logic out of it. A gateway that knows about order validation becomes a shared bottleneck that every team must change.

## Rate limiting

A rate limiter decides whether a request is admitted, based on how many requests a client (an API key, user, IP or tenant) has sent recently. It protects capacity from one noisy client, enforces commercial quotas, and slows abuse such as credential stuffing. When it rejects, it returns HTTP `429 Too Many Requests` (defined in RFC 6585), ideally with a `Retry-After` header.

The algorithms differ in how they treat bursts and window edges. Use a limit of **100 requests per minute** as the running example.

### Fixed window counter

Keep a counter per client per calendar minute (key `client:12:05`). Reject when it reaches 100. It is cheap: one increment per request. Its flaw is the boundary. A client can send 100 requests at 12:05:59 and 100 more at 12:06:00: **200 requests in two seconds**, double the intended rate, without breaking the rule.

### Sliding window log

Store the timestamp of every request; count those in the last 60 seconds. It is exact, but it stores up to 100 timestamps per client. At a million active clients that is up to 100 million entries.

### Sliding window counter

Keep the counts for the current and previous fixed windows, and weight the previous one by how much of it still overlaps the sliding window:

```text
estimate = current_count + previous_count × (1 − elapsed_in_current / window)
```

Example: at 12:06:15 (15 s into the current minute), the previous minute had 84 requests and the current one has 36 so far. The estimate is 36 + 84 × (1 − 15/60) = 36 + 63 = **99**, so the next request is allowed (99 < 100) and the one after is rejected. The burst attack above now fails: at 12:06:00, the estimate is 0 + 100 × 1.0 = 100, so the second batch is rejected. It needs only two counters per client. It assumes requests in the previous window were evenly spread, so it is an approximation; Cloudflare reported in 2017 that this approach had a very small error rate across their traffic, which is good evidence it works at scale.

```anim
{
  "type": "bars",
  "title": "A boundary burst against a 100 per minute limit",
  "unit": "requests admitted",
  "max": 200,
  "frames": [
    { "bars": [{ "label": "Fixed window", "value": 100 }, { "label": "Sliding counter", "value": 100 }], "caption": "At 12:05:59 the client sends 100 requests; both algorithms admit all of them." },
    { "bars": [{ "label": "Fixed window", "value": 200 }, { "label": "Sliding counter", "value": 100 }], "highlight": ["Fixed window"], "caption": "At 12:06:00 a new fixed window opens, so 100 more pass: 200 in two seconds." },
    { "bars": [{ "label": "Fixed window", "value": 200 }, { "label": "Sliding counter", "value": 100 }], "highlight": ["Sliding counter"], "caption": "The sliding estimate is 0 + 100 × 1.0 = 100, so the second batch is rejected." }
  ]
}
```

Notice that the sliding counter stops the burst with only two counters, while the fixed window admits double the limit.

### Token bucket

Each client has a bucket holding at most **b** tokens. Tokens refill at **r** per second. Each request takes one token; if the bucket is empty, reject. Two parameters give two independent controls: the sustained rate and the allowed burst.

Example: r = 10 tokens/s, b = 50. A client idle for five seconds or more has 50 tokens and can send 50 requests instantly, then 10 per second after that. Over one minute starting from a full bucket, the maximum is 50 + 60 × 10 = **650 requests**. Over a long period, the average can never exceed 10/s. Storage per client: a token count and a last-refill timestamp. Refill is computed lazily on each request: `tokens = min(b, tokens + r × (now − last))`.

```anim
{
  "type": "table",
  "title": "Token bucket with r = 10 tokens/s and b = 50",
  "columns": ["time", "tokens before", "sent", "admitted", "rejected", "tokens after"],
  "frames": [
    { "rows": [["0 s", "50", "60", "50", "10", "0"]], "highlightRows": [0], "caption": "A full bucket absorbs a burst of 50; the other 10 requests are rejected." },
    { "rows": [["0 s", "50", "60", "50", "10", "0"], ["1 s", "10", "10", "10", "0", "0"]], "highlightRows": [1], "caption": "One second refills 10 tokens, exactly enough for 10 requests." },
    { "rows": [["0 s", "50", "60", "50", "10", "0"], ["1 s", "10", "10", "10", "0", "0"], ["2 s", "10", "20", "10", "10", "0"]], "highlightRows": [2], "caption": "Sending 20 in a second admits only the 10 sustained tokens." },
    { "rows": [["0 s", "50", "60", "50", "10", "0"], ["1 s", "10", "10", "10", "0", "0"], ["2 s", "10", "20", "10", "10", "0"], ["7 s", "50", "50", "50", "0", "0"]], "highlightRows": [3], "caption": "After 5 idle seconds the bucket is full again, capped at 50." }
  ]
}
```

Notice the two controls at work: b sets the size of the first burst, and r sets everything after it.

**Leaky bucket** is the mirror image: requests enter a queue that drains at a fixed rate, which smooths output rather than allowing bursts. It suits shaping traffic to a downstream that cannot handle bursts at all.

| Algorithm | State per client | Burst behaviour | Accuracy |
|---|---|---|---|
| Fixed window | 1 counter | Up to 2× at boundaries | Approximate |
| Sliding log | One timestamp per request | Exact | Exact, memory-heavy |
| Sliding window counter | 2 counters | Smooth | Close approximation |
| Token bucket | Tokens and timestamp | Up to b, then r per second | Exact for its model |
| Leaky bucket | Queue | None: output is smoothed | Exact, adds delay |

### Where the counters live

A single instance can keep counters in memory. A fleet of 40 gateway instances cannot, because each would allow the full limit and the client would get 40 times its quota. Options:

- **Central store.** Keep buckets in an in-memory store and update them atomically, for example with a server-side script that reads, refills, decrements and writes in one step. Cost: one round trip per request, and the store becomes critical. Decide whether to **fail open** (admit when the store is down, protecting availability) or **fail closed** (reject, protecting the backend). Most public APIs fail open for normal traffic.
```mermaid
sequenceDiagram
  participant C as Client
  participant G as Gateway
  participant S as Limiter store
  participant B as Backend
  C->>G: Request with API key
  G->>S: Atomic refill and take one token
  S-->>G: Allowed, 42 tokens left
  G->>B: Forward request
  Note over G,S: If no token, reply 429 with Retry-After
```

The diagram shows the cost: one extra round trip to the store on every request, before the backend sees anything. Keep the store close to the gateways and give that call a short timeout.

- **Local limits with a share.** Give each of N instances a limit of total / N. No coordination, but uneven balancing makes it inaccurate.
- **Local counting with periodic sync.** Count locally and push deltas every second. Cheap, slightly over-admits during the sync interval.

## Worked example

Design traffic management for the public API in the opening. Assumptions (illustrative):

- Peak 20,000 req/s across 40 backends; median 30 ms, exports 4 s and about 1% of requests.
- 1 million API keys, 50,000 active in any minute.
- Paid plan: 600 requests per minute, bursts up to 100.

**Step 1: layers.** A regional L4 balancer spreads TCP connections across 6 L7 gateway instances (about 3,300 req/s each at peak, leaving room to lose one). The gateways terminate TLS, authenticate the key and apply the rate limit.

**Step 2: algorithm.** Request cost varies by 100×, so use least-outstanding with two random choices. Put exports on their own pool (`/exports/*` routed by path at L7) so a burst of exports cannot slow normal requests at all.

**Step 3: estimate how bad round robin was.** With 1% exports at 20,000 req/s, 200 exports start per second, each lasting 4 s, so about 800 exports are in flight. Spread evenly that is 20 per backend, but random rotation makes some backends hold far more. Power of two choices keeps the spread tight; the separate pool removes the problem.

**Step 4: rate limiter parameters.** 600 per minute is 10 per second, so a token bucket with r = 10/s and b = 100. A client can burst 100 requests, then 10 per second.

**Step 5: rate limiter state.** One entry per active key: a token count and timestamp, about 100 bytes with key and overhead. 1 million keys × 100 bytes = **100 MB**, small for an in-memory store. Load: one atomic operation per request, so 20,000 operations per second, well within a small replicated cluster. Set entries to expire after 10 minutes idle so the store holds only active keys.

**Step 6: responses.** Rejected requests get `429` and a `Retry-After` computed from the refill rate (one token arrives every 100 ms). Return remaining quota in response headers so well-behaved clients can slow down; the IETF is standardising `RateLimit` header fields, so check the current draft before choosing names.

**Step 7: health.** Active readiness checks every 5 s, 3 failures to eject. Passive outlier detection ejects a backend after 5 consecutive 5xx responses for 30 s, catching the full-disk case in well under a second at this traffic level. A panic threshold keeps traffic flowing if a bad deploy fails checks everywhere.

The runaway script from the opening now gets 10 req/s, and everyone else is unaffected.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| L4 balancing | Very fast, protocol-agnostic | Balances connections, not requests | Front door for proxies, non-HTTP traffic |
| L7 balancing | Per-request routing, retries, auth | More CPU and config | HTTP and gRPC services |
| Round robin | Simple, no state | Ignores load | Uniform requests and backends |
| Power of two choices | Load-aware without herding | Needs outstanding counts | Mixed request costs |
| Consistent hashing | Key affinity for caches | Hot keys overload one backend | Backends hold per-key state |
| Token bucket | Separate rate and burst | Two parameters to tune | API quotas with bursty clients |
| Sliding window counter | Two counters, smooth | Approximate | Huge numbers of clients |

Failure modes:

- **Retry storms through the balancer.** L7 proxies that retry failed requests can double load on an already struggling pool. Cap retries with a retry budget (for example, retries at most 20% of requests).
- **Health checks that lie.** A check that returns 200 while real requests fail keeps sending traffic to a broken backend. Add passive outlier detection.
- **Health checks that all fail together.** A shared dependency in readiness empties the pool. Keep checks local and use a panic threshold.
- **Rate limiter as a single point of failure.** If every request needs the limiter store, its outage is your outage. Decide fail-open or fail-closed in advance and add a local fallback.
- **Long-lived connections.** WebSockets and HTTP/2 stick to the backend they started on, so new backends get no load after a scale-out. Rebalance by capping connection age.

## Common mistakes

- Using round robin for requests with very different costs: slow requests pile up on unlucky backends. Use least-outstanding or power of two choices, and isolate heavy endpoints.
- Balancing gRPC with an L4 balancer: one connection carries all requests to one backend. Use an L7 proxy or client-side balancing.
- Per-instance rate limits in a fleet: each instance grants the full quota. Use a shared store or divide the limit and accept the error.
- Fixed windows for strict limits: a client can send twice the limit across a boundary. Use a sliding window counter or token bucket.
- Deep readiness checks on shared dependencies: one database blip ejects every backend. Keep checks local and fail open below a threshold.
- No draining on deploy: in-flight requests are cut off. Fail readiness first, wait for in-flight work, then stop.

## In an interview

Load balancing comes up in nearly every design, usually in one line ("put a load balancer in front"). Rate limiting is often a full question by itself: "design a rate limiter".

A strong answer for a rate limiter covers: who is limited (key, user, IP, tenant); the algorithm and why (token bucket for bursts, sliding window counter for cheap smooth limits); where state lives and how it is updated atomically; memory and throughput math; the response (429, `Retry-After`); and the failure policy if the store is down.

Likely follow-ups:

- **"How do you limit across regions?"** Usually you do not synchronise globally per request. Give each region a share of the quota, or sync counts asynchronously and accept brief over-admission.
- **"Why not least connections everywhere?"** With many balancers, each sees only its own counts, and a new backend with zero connections attracts everything. Two random choices avoid that herding.
- **"How do you avoid the limiter adding latency?"** Keep the store in the same zone, use one atomic round trip, pipeline where possible, and fail open with a short timeout.

## Practice

1. A limit is 1,000 requests per hour using fixed windows. What is the most a client can send in any 2-minute period without being rejected?

> [!TIP]
> **Answer:** 2,000. It can send 1,000 in the last minute of one hour and 1,000 in the first minute of the next. A sliding window counter or token bucket closes that gap.

2. A token bucket has r = 5/s and b = 20. A client has been idle for a minute, then sends a constant 8 req/s. When does it first get rejected?

> [!TIP]
> **Answer:** The bucket starts full at 20. Net drain is 8 − 5 = 3 tokens per second, so it empties after about 20 / 3 ≈ 6.7 s. After that, about 3 of every 8 requests per second are rejected.

3. Using a sliding window counter with a limit of 200 per minute: the previous minute had 180 requests, the current one has 70, and 40 s have elapsed. Is the next request allowed?

> [!TIP]
> **Answer:** Estimate = 70 + 180 × (1 − 40/60) = 70 + 60 = 130. That is below 200, so it is allowed.

## Recap

- L4 balances connections cheaply; L7 balances requests and can route, retry and authenticate.
- Multiplexed protocols such as HTTP/2 and gRPC need L7 or client-side balancing.
- Round robin suits uniform work; power of two choices handles mixed costs without herding; consistent hashing gives affinity.
- Combine active and passive health checks; keep checks local and fail open below a threshold.
- Gateways handle cross-cutting concerns such as TLS, auth and limits, not business logic.
- Fixed windows allow 2× bursts at boundaries; sliding window counters fix that with two counters.
- Token buckets separate sustained rate (r) from burst (b); max in time T is b + r × T.
- Shared limiter state needs atomic updates, a memory estimate and a fail-open or fail-closed policy.

## Further reading

- [The Power of Two Choices in Randomized Load Balancing](https://www.eecs.harvard.edu/~michaelm/postscripts/tpds2001.pdf): the original analysis behind two random choices.
- [Maglev (NSDI 2016)](https://research.google/pubs/maglev-a-fast-and-reliable-software-network-load-balancer/): how one company built a software L4 balancer with consistent hashing.
- [Envoy load balancers](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers): clear documentation of least-request, ring hash, Maglev and panic thresholds.
- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585): defines 429 Too Many Requests and its use with Retry-After.
- [Kubernetes container probes](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#container-probes): the liveness, readiness and startup split.
- [Cloudflare on sliding window rate limiting](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/): one company's account of approximate counting at large scale.
