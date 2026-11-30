---
title: "Load balancing and traffic management"
subtitle: "Where requests go, and whether they get in at all"
---

<!-- layout: title -->
# Load balancing and traffic management
Algorithms, health checks, gateways and rate limits.

???
This lesson is about the traffic layer. It decides where each request goes, which backends are fit to receive it, and whether a request is admitted at all. Get it wrong and a healthy fleet still serves errors.

---

<!-- layout: numbers -->
# Three failures in one afternoon
- **4 s** exports piling onto unlucky backends
- **5,000 req/s** from one runaway script
- **1 in 40** requests sent to a broken backend

???
Here is an illustrative afternoon. Round robin piles slow exports onto some backends. One client's script eats a quarter of capacity. And a backend with a full disk keeps getting traffic because it still accepts connections. Each is a traffic-layer problem.

---

<!-- layout: statement -->
# The load balancer is a restaurant host
It never cooks. It decides where work goes and what gets in.

???
A good host seats parties evenly, notices when a waiter is swamped or missing, knows who is on shift, and turns away the group that abuses the place. Those are algorithms, health checks, discovery and rate limits.

---

<!-- layout: diagram -->
# Layers of the traffic path
```mermaid
flowchart LR
  C["Clients"] --> E["DNS or anycast"]
  E --> L4["L4 balancer"]
  L4 --> L7["L7 gateway"]
  L7 --> RL["Rate limiter"]
  RL --> S["Service pools"]
```
Each layer uses only what it can see.

???
DNS or anycast picks a region. An L4 balancer spreads connections over a fleet of proxies. The L7 gateway reads each request, authenticates it, limits it and routes it. Big systems stack these because each layer is cheap at its own job.

---

<!-- layout: compare -->
# L4 versus L7
## L4
- Sees IPs and ports only
- Balances **connections**
- Very cheap, any protocol
## L7
- Sees paths, headers, cookies
- Balances **requests**
- Routes, retries, terminates TLS

???
An L4 balancer forwards packets of a connection and never reads HTTP. An L7 balancer parses each request. The key difference is the unit: connections versus requests. That matters a lot for protocols that multiplex.

---

<!-- layout: statement -->
# gRPC over L4 pins everything to one backend
One long-lived connection carries every request.

???
HTTP/2 and gRPC send many requests over one connection. An L4 balancer picks a backend once per connection, so a client can stick to one backend for hours. Use an L7 proxy or client-side balancing for these protocols.

---

<!-- layout: bullets -->
# Balancing algorithms
- **Round robin**: fair when requests cost the same
- **Least outstanding**: adapts, but many balancers herd
- **Power of two choices**: pick two at random, take the less busy
- **Consistent hashing**: same key, same backend

???
Round robin ignores load. Least outstanding adapts, but with many balancers each sees only its own counts, and they all pile onto a new empty backend. Two random choices gets most of the benefit without herding. Hashing gives affinity when backends hold per-key caches.

---

<!-- layout: numbers -->
# Why two choices works
- **log n / log log n** fullest bin with one random choice
- **log log n / log 2** with the better of two

???
This is the classic balls-into-bins result. Choosing the less loaded of two random bins shrinks the worst bin exponentially. In practice it means a balancer can be load-aware without global state and without herding.

---

<!-- layout: anim -->
# Two random choices in action
```anim
{
  "type": "array",
  "title": "Outstanding requests on six backends",
  "frames": [
    { "values": [5, 2, 7, 3, 1, 4], "caption": "Six backends and their outstanding requests." },
    { "values": [5, 2, 7, 3, 1, 4], "pointers": { "a": 0, "b": 3 }, "highlight": [0, 3], "caption": "Pick 0 and 3; send to 3, which has fewer." },
    { "values": [5, 2, 7, 4, 1, 4], "pointers": { "a": 2, "b": 4 }, "highlight": [2, 4], "done": [3], "caption": "Pick 2 and 4; send to 4." },
    { "values": [5, 2, 7, 4, 2, 4], "done": [4], "muted": [2], "caption": "The busiest backend, with 7, is skipped." }
  ]
}
```
Two random picks, keep the lighter one.

???
Each request picks two backends at random and goes to the one with fewer outstanding requests. The first request compares five against three and goes to backend three. The second compares seven against one and goes to backend four. The busiest backend keeps getting skipped, and no balancer needs a global view.

---

<!-- layout: compare -->
# Health checks: use both
## Active
- Balancer calls `/healthz` every few seconds
- Finds dead backends at low traffic
- Detection: interval × failure threshold
## Passive
- Watches real responses
- Ejects after repeated 5xx or high latency
- Catches subtle breakage under load

???
Active checks probe an endpoint. With a five-second interval and three failures, detection takes about fifteen seconds. Passive checks, also called outlier detection, watch real traffic and react in milliseconds. Use both.

---

<!-- layout: bullets -->
# Liveness, readiness, startup
- **Liveness** fails: restart the process
- **Readiness** fails: stop routing, keep running
- **Startup**: do not judge until boot completes
- Never make readiness depend on a shared database
- Fail open below a panic threshold

???
Liveness answers whether the process is stuck. Readiness answers whether it should get traffic now. If every instance's readiness depends on one database, a blip empties the pool. And if most backends look unhealthy, sending traffic everywhere is usually better than sending it nowhere.

---

<!-- layout: bullets -->
# Discovery and gateways
- DNS: universal, but cached answers lag changes
- Registry: proxies or clients watch the live set
- Gateway: TLS, auth, limits, routing, metrics
- Keep business logic out of the gateway

???
Autoscaled fleets change every minute, so the balancer needs a live list. DNS works everywhere but lags. A registry is fresher. An API gateway handles cross-cutting concerns at the edge. Once it starts holding business rules, every team has to change it.

---

<!-- layout: numbers -->
# Fixed windows leak at the boundary
- **100/min** intended limit
- **100** at 12:05:59 plus **100** at 12:06:00
- **200 requests** in two seconds, no rule broken

???
A fixed window counter is one increment per request, which is cheap. But windows reset on the clock. A client can spend a full quota at the end of one minute and another at the start of the next. That is twice the intended rate.

---

<!-- layout: code -->
# Sliding window counter
```text
estimate = current + previous × (1 − elapsed / window)

limit 100/min, 15 s into the minute
previous = 84, current = 36
estimate = 36 + 84 × 0.75 = 99  → allow
```

???
Keep two counters per client. Weight the previous window by how much still overlaps the last sixty seconds. Here the estimate is ninety-nine, so one more request is allowed. It assumes the previous window was evenly spread, so it is an approximation, but a close one.

---

<!-- layout: anim -->
# The boundary burst, fixed versus sliding
```anim
{
  "type": "bars",
  "title": "Admitted around 12:06:00 with a 100/min limit",
  "unit": "requests",
  "max": 200,
  "frames": [
    { "bars": [{ "label": "Fixed window", "value": 100 }, { "label": "Sliding counter", "value": 100 }], "caption": "100 requests at 12:05:59 pass both." },
    { "bars": [{ "label": "Fixed window", "value": 200 }, { "label": "Sliding counter", "value": 100 }], "highlight": ["Fixed window"], "caption": "100 more at 12:06:00: fixed admits them all." },
    { "bars": [{ "label": "Fixed window", "value": 200 }, { "label": "Sliding counter", "value": 100 }], "highlight": ["Sliding counter"], "caption": "Sliding estimate is 100, so it rejects the batch." }
  ]
}
```

???
The client sends one hundred requests at one second before the minute, and both algorithms admit them. At the minute boundary it sends one hundred more. The fixed window has just reset, so it admits all of them, two hundred in two seconds. The sliding counter weights the previous minute fully, estimates one hundred, and rejects the second batch.

---

<!-- layout: numbers -->
# Token bucket
- **r = 10/s** sustained refill rate
- **b = 50** burst capacity
- **650** max requests in the first minute from full
- **10/s** long-run average, never more

???
A token bucket gives you two independent dials. The rate sets the long-run average, and the capacity sets how big a burst can be. From a full bucket, a client can send fifty at once and then ten a second, so six hundred and fifty in the first minute. Refill is computed lazily on each request.

---

<!-- layout: bullets -->
# Where limiter state lives
- Per-instance counters grant N times the quota
- Central store with one **atomic** update per request
- Local counting with periodic sync over-admits briefly
- Decide **fail open** or **fail closed** in advance

???
Forty gateways each keeping their own counters would give a client forty times its quota. A central store fixes that with one atomic read-refill-decrement per request. Decide in advance what happens when that store is down. Most public APIs fail open.

---

<!-- layout: numbers -->
# Worked example: public API limiter
- **600/min, burst 100**: r = 10/s, b = 100
- **1M keys × 100 B** = 100 MB of state
- **20,000** atomic ops per second at peak

???
A paid plan of six hundred a minute becomes a token bucket with rate ten and capacity one hundred. A million keys at about a hundred bytes each is a hundred megabytes. Twenty thousand operations a second is comfortable for a small replicated in-memory store. Rejections return 429 with Retry-After.

---

<!-- layout: quiz -->
# Which algorithm suits requests whose cost varies 100×?
- Round robin
- Power of two choices on outstanding requests (correct)
- Hash of client IP
- Fixed weights by machine size

???
Round robin and fixed weights ignore how busy each backend is. Hashing gives affinity, not balance. Picking the less busy of two random backends adapts to slow requests without the herding of global least connections.

---

<!-- layout: recap -->
# Recap
- L4 balances connections; L7 balances requests
- Two random choices beats round robin for mixed costs
- Active plus passive health checks; fail open below a threshold
- Fixed windows allow 2× bursts; sliding counters fix it
- Token bucket: max in time T is b + r × T
- Shared limiter state needs atomic updates and a failure policy

???
Choose the layer by what you need to see. Choose the algorithm by how uneven your requests are. Keep health checks local and honest. And pick a rate-limit algorithm by how it treats bursts and boundaries. Next, we add caches to take load off the stores behind all this.
