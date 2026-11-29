---
title: "Traffic management and load balancing"
slug: 09-traffic-management-and-load-balancing
order: 9
stage: B
module: building-blocks
summary: "Spread requests across many servers with the right load balancer layer and algorithm, keep traffic away from unhealthy nodes, and size autoscaling around its real reaction time."
level: intermediate
estimatedMinutes: 50
status: draft
prerequisites: [04-internet-fundamentals, 08-caching]
objectives:
  - "Explain what a reverse proxy does and compare L4 and L7 load balancing"
  - "Compare round robin, least connections, consistent hashing and power of two choices under uneven load"
  - "Design health checks and connection draining that remove bad instances without dropping requests"
  - "Calculate the headroom needed to cover autoscaling lag"
  - "Describe how DNS and global server load balancing route users to a region"
tags: [load-balancing, networking, scalability, autoscaling]
related:
  - ../labs/05-load-balancing-simulation.md
  - ../labs/07-consistent-hashing.md
  - ../case-studies/03-rate-limiter.md
  - ../case-studies/08-video-streaming.md
slides: ../slides/09-traffic-management-and-load-balancing.md
video: null
lastReviewed: 2026-11-29
---

# Traffic management and load balancing

## Why this matters

A ticketing site runs on one server. When sales for a popular concert open at 10:00, 40,000 people press "buy" in the same minute and the server falls over. The team adds nine more servers, but now they need answers to new questions. Which server should each request go to? What happens when one server's disk fills and it starts returning errors? How do you deploy new code without cutting off people halfway through checkout? How do users in Singapore avoid a round trip to Virginia?

Every one of those is a traffic management question. The component that answers most of them is the **load balancer**, usually a reverse proxy that sits in front of a pool of identical servers. Choosing its layer, algorithm and health-check settings decides whether one bad server causes a 1% error blip or a full outage.

## Mental model

Think of the host at a busy restaurant. Guests do not pick their own table; the host does. A good host knows which tables are free, notices when a waiter is overwhelmed, stops seating a section whose kitchen is on fire, and lets guests who are already eating finish before closing a section for cleaning. The host also hides the floor plan: guests only see the front door.

Precisely: **a load balancer is an intermediary that accepts client connections or requests on one address and forwards each to one of several backend instances, chosen by an algorithm and filtered by health.** A **reverse proxy** is any server that accepts requests on behalf of backends (as opposed to a forward proxy, which acts on behalf of clients). Most modern load balancers are reverse proxies that also terminate TLS, rewrite headers, retry, compress, cache and rate-limit.

## How it works

### The request path

```mermaid
flowchart LR
  User --> DNS[DNS / GSLB]
  DNS --> Edge[Regional L4 LB]
  Edge --> P1[L7 proxy 1]
  Edge --> P2[L7 proxy 2]
  P1 --> A1[App 1]
  P1 --> A2[App 2]
  P2 --> A2
  P2 --> A3[App 3]
  HC[Health checker] -.probes.-> A1
  HC -.-> A2
  HC -.-> A3
```

Notice the layering: DNS picks a region, a fast L4 tier spreads connections across L7 proxies, and the L7 proxies make per-request decisions.

### L4 versus L7

**Layer 4** load balancers work on TCP or UDP connections. They see IP addresses and ports, not HTTP. Once a connection is assigned to a backend, every byte on it goes there. They are very fast (millions of packets per second per node), protocol-agnostic, and can pass TLS through untouched. Examples include cloud network load balancers, Linux IPVS and Google's Maglev.

**Layer 7** load balancers parse the application protocol, usually HTTP. They can route `/api/*` to one pool and `/static/*` to another, route by header or cookie, retry a failed request on a different backend, add tracing headers and enforce rate limits. They must terminate TLS to read the request, so they cost more CPU and add a little latency. Examples: NGINX, HAProxy, Envoy, cloud application load balancers.

| | L4 | L7 |
|---|---|---|
| Unit of balancing | Connection | Request |
| Sees | IPs, ports | URLs, headers, cookies, gRPC methods |
| TLS | Pass-through or terminate | Must terminate |
| HTTP/2 multiplexing | One long connection pins to one backend | Spreads streams across backends |
| Cost | Very low per byte | Higher CPU per request |

The HTTP/2 row matters in practice. A gRPC client opens one HTTP/2 connection and sends thousands of requests on it. An L4 balancer pins all of them to one backend, so adding backends does not help that client. Use an L7 proxy (or client-side balancing) for gRPC.

### Algorithms

- **Round robin.** Send request *n* to backend *n mod N*. Fair when every request costs the same and every backend is equal. Weighted round robin handles unequal machines.
- **Least connections (or least outstanding requests).** Send to the backend with the fewest active requests. Adapts when some requests are slow, because a backend stuck on slow requests accumulates connections and stops being chosen.
- **Power of two choices.** Pick two backends at random and send to the less loaded one. Mitzenmacher showed this gets almost all of the benefit of checking every backend while needing only two lookups, and it avoids the herd effect where every balancer sends to the same "least loaded" node at once.
- **Consistent hashing.** Hash a key (user ID, cache key) to a point on a ring; the request goes to the next backend clockwise. When a backend is added or removed only about `1/N` of keys move. Use it when backends hold per-key state, such as cache shards. Lesson 12 and [Lab 07](../labs/07-consistent-hashing.md) cover it in depth.
- **Random.** Surprisingly decent with many balancers and many backends, and stateless.

### Health checks

A balancer must stop sending traffic to broken instances. Two kinds:

- **Active checks** probe each backend, for example `GET /healthz` every 5 s; mark unhealthy after 3 consecutive failures and healthy again after 2 successes. Detection time is about interval × failure threshold: 5 s × 3 = 15 s.
- **Passive checks (outlier detection)** watch real traffic. If a backend returns 5 consecutive 5xx responses, eject it for 30 s.

A health endpoint should report whether *this instance* can serve. If `/healthz` checks a shared database and the database blips, every instance fails at once and the balancer has nothing to route to. Keep **liveness** (process is up) separate from **readiness** (ready for traffic), and be careful about deep dependency checks. Many proxies also have a "panic threshold": if too many backends look unhealthy, route to all of them anyway, on the theory that the checks are wrong.

### Connection draining

To remove an instance for a deploy, first mark it as draining: the balancer stops sending new requests but lets in-flight ones finish, up to a timeout such as 30 s. Then stop the process. Without draining, every deploy drops whatever requests were in flight on the old instances.

### Sticky sessions

Session affinity sends one client to the same backend each time, using a cookie or a hash of the client IP. It is needed when a server holds per-user state in memory. It also has costs: load skews when a few users are very active, a server failure loses those sessions, and new servers take a while to receive traffic. Prefer stateless servers with sessions in a shared store (Lesson 10) and keep stickiness for cases where it is a cache-locality optimization, not a correctness requirement.

### TLS termination

Terminating TLS at the load balancer centralizes certificates and offloads handshake CPU from app servers. Traffic from the balancer to backends is then either plaintext on a trusted network or re-encrypted, often with mutual TLS in zero-trust networks. The balancer passes the original client IP in a header such as `X-Forwarded-For` or the standardized `Forwarded` (RFC 7239), or via the PROXY protocol at L4.

### Autoscaling

Autoscalers add or remove instances based on a signal: CPU utilization, requests per second per instance, queue depth, or latency. The trap is **lag**. A scale-out decision takes time to observe (metric window, often 1-3 minutes), decide, boot an instance, start the app, warm caches and pass health checks. Five minutes end to end is common for virtual machines; containers on warm nodes can be well under one minute. During that window existing instances must carry the load, so you need headroom. Scale-in should be slower than scale-out to avoid flapping.

### DNS and global load balancing

Before any of this, DNS decides which region a user reaches. **GSLB** (global server load balancing) answers DNS queries differently based on the resolver's location, region health and capacity. DNS changes take effect only as TTLs expire, and some resolvers ignore low TTLs, so DNS failover takes tens of seconds to minutes. **Anycast** advertises the same IP from many locations and lets BGP routing deliver packets to the nearest one, which is how most CDNs and public DNS resolvers work.

## Worked example

The ticketing site expects a sale peak of 12,000 requests/s. Measurements:

- One app instance handles 400 requests/s at 60% CPU with p99 latency under 200 ms. Above about 80% CPU, latency climbs sharply.
- Normal traffic is 2,000 requests/s.
- Traffic during a sale ramps from 2,000 to 12,000 requests/s in about 3 minutes.
- Autoscaling lag is 4 minutes from threshold breach to a new instance serving traffic.

**Step 1: steady-state fleet.** At 2,000 requests/s and 400 per instance: 2,000 / 400 = 5 instances. Add N+1 for a single failure: 6 instances.

**Step 2: peak fleet.** 12,000 / 400 = 30 instances. With N+2 spare for failures and a deploy in progress: 32.

**Step 3: can autoscaling alone cover it?** Traffic rises by (12,000 − 2,000) / 180 s ≈ 56 requests/s every second. Autoscaling takes 240 s to react, by which time traffic is at peak. The 6 starting instances can absorb at most about 6 × 530 ≈ 3,200 requests/s before reaching 80% CPU (530 being 400 × 80/60). That is far short of 12,000. Reactive autoscaling fails here.

**Step 4: the fix.** Because the sale time is known, schedule scale-out to 32 instances 15 minutes before 10:00. Keep reactive autoscaling as a backstop. For truly unpredictable spikes, keep enough headroom to survive one lag period: if traffic can double within 4 minutes, run at no more than about 40% of capacity, which is expensive. A queue in front of checkout (a virtual waiting room) is the other option: it converts an overload into a wait.

**Step 5: health check impact.** With 32 instances and active checks every 5 s and 3 failures to eject, a crashed instance receives traffic for up to about 15 s. At 12,000 / 32 = 375 requests/s per instance, that is up to 5,600 failed requests, unless passive outlier detection ejects it sooner or the proxy retries idempotent requests on another backend. Turning on passive ejection after 5 consecutive errors removes it in milliseconds.

## Trade-offs and failure modes

| Choice | Strength | Weakness |
|---|---|---|
| Round robin | Simple, stateless | Ignores slow requests and unequal backends |
| Least connections | Adapts to slow requests | Needs shared view; new instances get flooded at start |
| Power of two choices | Near-optimal, avoids herding | Needs a load signal per backend |
| Consistent hashing | Key locality, minimal movement | Hot keys overload one backend |
| Sticky sessions | Works with stateful servers | Skew, lost sessions on failure |

Failure modes:

- **The balancer as single point of failure.** Run at least two, in active-active or with a floating IP, and make the L4 tier highly available.
- **Retry storms.** A proxy that retries every failure on another backend can triple load when the whole pool is struggling. Cap retries with a retry budget (for example, retries at most 20% of requests). Lesson 15 covers this.
- **Slow start flood.** A new instance with zero connections gets every request under least connections, before its caches and JIT are warm. Use slow-start ramps.
- **Health check that tests a shared dependency.** Turns one database blip into "every instance unhealthy".
- **Long-lived connections.** WebSockets and HTTP/2 pin to one backend; adding instances does not rebalance them until clients reconnect.

## Common mistakes

- Using an L4 balancer for gRPC and wondering why one backend is at 100% CPU.
- Sticky sessions as the only place user state lives.
- Health checks that call the database, cache and three other services.
- No connection draining, so every deploy drops requests.
- Assuming autoscaling reacts instantly; ignoring metric windows, boot time and warm-up.
- Low DNS TTLs treated as instant failover.
- Losing the client IP because `X-Forwarded-For` is not forwarded or is trusted from the internet.

## Try it

Run [Lab 05: load balancing simulation](../labs/05-load-balancing-simulation.md). It simulates a pool of servers with uneven request costs in Python and compares round robin, least connections and power of two choices on p99 latency.

Thought experiment before the lab: you have 10 backends, and 1% of requests take 2 s while the rest take 10 ms. Under round robin, how often will a backend be holding a 2 s request when a new fast request arrives? Predict which algorithm will have the best p99, then check.

## Knowledge check

1. A gRPC service sits behind an L4 load balancer with 8 backends. One backend runs at 95% CPU and the rest are idle. What is happening and how do you fix it?

<details><summary>Answer</summary>

gRPC uses long-lived HTTP/2 connections that multiplex many requests. An L4 balancer assigns connections, not requests, so a client with one connection sends everything to one backend. Fix it with an L7 proxy that balances per request (per stream), or with client-side load balancing across backends.
</details>

2. Why does power of two choices work better than "always pick the least loaded backend" when you have many load balancers?

<details><summary>Answer</summary>

With many balancers acting on slightly stale load information, "least loaded" makes them all pick the same backend at the same moment, overloading it (herding). Picking two at random and choosing the better one spreads decisions while still avoiding heavily loaded backends, and it needs only two load lookups.
</details>

3. Your health check is every 10 s with 3 failures to eject. An instance serving 300 requests/s crashes. Roughly how many requests fail, and what reduces that?

<details><summary>Answer</summary>

Detection takes up to about 10 s × 3 = 30 s, so up to 300 × 30 = 9,000 requests may fail. Passive outlier detection (eject after a few consecutive 5xx or connection errors), shorter intervals, and retrying idempotent requests on another backend all reduce the damage.
</details>

4. Traffic doubles in 2 minutes, and your autoscaler needs 5 minutes to add capacity. What are your options?

<details><summary>Answer</summary>

Reactive autoscaling cannot keep up, so you need one of: enough standing headroom to absorb a doubling (run at about 40% utilization if 80% is the safe ceiling), scheduled or predictive scaling if the spike is foreseeable, faster scaling units (pre-warmed instances, containers on warm nodes), or a queue/waiting room and load shedding to protect the service while capacity arrives.
</details>

5. What is connection draining and what goes wrong without it?

<details><summary>Answer</summary>

Draining marks an instance so the balancer sends it no new requests while in-flight requests finish, up to a timeout. Without it, stopping an instance during a deploy or scale-in drops every in-flight request, producing an error spike on every release.
</details>

## Summary

- A load balancer is a reverse proxy that picks a healthy backend for each connection (L4) or request (L7).
- L4 is fast and protocol-agnostic; L7 understands HTTP and can route, retry and balance multiplexed streams.
- Least connections and power of two choices handle uneven request cost far better than round robin; consistent hashing preserves key locality.
- Health checks, outlier detection and draining decide how many requests fail when an instance breaks or is replaced.
- Autoscaling has minutes of lag; cover it with headroom, scheduled scaling or queues, and route between regions with DNS/GSLB or anycast.

## Further reading

- [Mitzenmacher, "The Power of Two Choices in Randomized Load Balancing" (IEEE TPDS, 2001)](https://www.eecs.harvard.edu/~michaelm/postscripts/tpds2001.pdf) — the result behind two-choice balancing.
- [Eisenbud et al., "Maglev: A Fast and Reliable Software Network Load Balancer" (NSDI 2016)](https://research.google/pubs/maglev-a-fast-and-reliable-software-network-load-balancer/) — how Google builds L4 balancing with consistent hashing at scale.
- [Envoy documentation: load balancing and outlier detection](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/overview) — clear explanations of algorithms, panic thresholds and slow start.
- [RFC 7239: Forwarded HTTP Extension](https://www.rfc-editor.org/rfc/rfc7239) — the standard header for passing client information through proxies.
- [HAProxy PROXY protocol specification](https://www.haproxy.org/download/2.9/doc/proxy-protocol.txt) — passing client addresses through L4 proxies.
- [Kubernetes documentation: liveness, readiness and startup probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/) — the distinction between "alive" and "ready for traffic".
- Google SRE Book, ["Load Balancing in the Datacenter"](https://sre.google/sre-book/load-balancing-datacenter/) — subsetting, weighted round robin and lame-duck state from production experience.

## Next

Continue with [Lesson 10: Application architecture and concurrency](../lessons/10-application-architecture-and-concurrency.md). Practise in [Lab 05: load balancing simulation](../labs/05-load-balancing-simulation.md), and see traffic management applied in the [rate limiter case study](../case-studies/03-rate-limiter.md).
