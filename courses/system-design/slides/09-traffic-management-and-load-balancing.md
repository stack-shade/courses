---
theme: default
title: "Traffic management and load balancing"
info: "StackShade · System Design · Lesson 09"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/09-traffic-management-and-load-balancing.md
---

# Traffic management and load balancing

Lesson 09 · Building blocks

Many servers, one front door

<!-- Say: Once you have more than one server, something has to decide where each request goes. Today: reverse proxies, L4 versus L7, algorithms, health checks, draining, autoscaling and DNS. -->

---

# The problem

- Concert sale: 40,000 buyers in one minute
- Ten servers. Which one gets each request?
- One server's disk fills. Who stops sending to it?
- Deploy without cutting off checkout

<!-- Say: Each of these questions is answered by the load balancer: which backend, which ones are healthy, and how to retire one gracefully. -->

---

# Mental model: the restaurant host

<v-clicks>

- Knows which tables are free
- Notices an overwhelmed waiter
- Stops seating a section on fire
- Lets diners finish before closing a section

</v-clicks>

<!-- Say: Those four behaviours map to the algorithm, load awareness, health checks and connection draining. And like a host, the balancer hides the floor plan behind one address. -->

---

# The request path

```mermaid
flowchart LR
  User --> DNS[DNS / GSLB]
  DNS --> L4[L4 tier]
  L4 --> P1[L7 proxy]
  L4 --> P2[L7 proxy]
  P1 --> A1[App]
  P1 --> A2[App]
  P2 --> A2
  P2 --> A3[App]
```

<!-- Say: DNS picks the region. A fast L4 tier spreads connections across L7 proxies. The L7 proxies make per-request decisions about which app instance serves each call. -->

---

# L4 vs L7

| | L4 | L7 |
|---|---|---|
| Balances | Connections | Requests |
| Sees | IP, port | URL, headers, cookies |
| TLS | Pass or terminate | Must terminate |
| HTTP/2, gRPC | Pins to one backend | Spreads streams |

<!-- Say: The gRPC row bites people constantly. One HTTP/2 connection carries thousands of requests. An L4 balancer sends all of them to the same backend. -->

---

# Algorithms

<v-clicks>

- **Round robin**: fair only if requests cost the same
- **Least connections**: adapts to slow requests
- **Power of two choices**: pick 2 at random, take the lighter
- **Consistent hashing**: key locality, ~1/N keys move on change

</v-clicks>

<!-- Say: Power of two choices is the quiet hero. Two random lookups get almost all the benefit of checking every server, and it avoids every balancer stampeding to the same least-loaded node. -->

---

# Health checks

- Active: `GET /healthz` every 5 s, eject after 3 fails ≈ 15 s
- Passive: eject after 5 consecutive 5xx, in milliseconds
- Liveness ≠ readiness
- Do not deep-check shared dependencies

<!-- Say: If every instance's health check calls the shared database, a database blip marks every instance unhealthy, and the balancer has nowhere to send traffic. -->

---

# Draining and stickiness

- **Draining**: no new requests, finish in-flight, then stop
- **Sticky sessions**: same client to same backend
- Stickiness costs: skew, lost sessions, slow new nodes

<!-- Say: Without draining, every deploy drops in-flight requests. Sticky sessions are fine as a cache-locality trick but dangerous when they are the only place state lives. -->

---

# TLS termination

```mermaid
flowchart LR
  C[Client] -- TLS --> LB[Load balancer]
  LB -- plaintext or mTLS --> A[App]
```

Pass the client IP: `Forwarded`, `X-Forwarded-For`, PROXY protocol

<!-- Say: Terminating at the balancer centralizes certificates. Behind it you either trust the network or re-encrypt with mutual TLS. Always forward the original client IP, and never trust that header from the open internet. -->

---

# Autoscaling lag

Observe (1-3 min) → decide → boot → warm → healthy

**≈ 4-5 min for VMs**

- Headroom covers the lag
- Scale in slower than scale out

<!-- Say: The autoscaler is not instant. During those minutes your existing instances carry everything, so the question is always: how much can traffic grow in one lag period? -->

---

# Worked example

- Peak 12,000 req/s, 400 req/s per instance → 30 + 2 spare = 32
- Start with 6; safe ceiling ≈ 3,200 req/s
- Ramp to peak in 3 min, lag 4 min → reactive scaling fails

<!-- Say: Traffic hits peak before the first new instance arrives. Because the sale time is known, schedule the scale-out fifteen minutes early, and keep reactive scaling as a backstop. -->

---

# Health check math

32 instances · 375 req/s each · 15 s to eject

**≈ 5,600 failed requests** per crashed instance

Passive ejection + retries on idempotent calls → near zero

<!-- Say: Detection time multiplied by per-instance traffic tells you the blast radius of one crash. Outlier detection shrinks it dramatically. -->

---

# DNS and global routing

- **GSLB**: DNS answers by location, health and capacity
- Failover waits for TTLs; some resolvers ignore low TTLs
- **Anycast**: one IP, many sites, BGP picks the nearest

<!-- Say: DNS is the outermost load balancer. It is slow to change, so do not count on it for fast failover. Anycast is how CDNs and public resolvers reach the nearest site. -->

---

# Failure modes

- Balancer as single point of failure
- Retry storms: cap with a retry budget
- New instance flooded under least connections: slow start
- Long-lived connections never rebalance

<!-- Say: Each of these has burned production systems. Run redundant balancers, budget your retries, ramp new instances, and plan reconnects for WebSockets. -->

---

# Recap

- L4 balances connections, L7 balances requests
- Least connections / two choices beat round robin on uneven work
- Health checks + draining set your error budget per incident
- Autoscaling lag needs headroom or scheduling

<!-- Say: Pick the layer for your protocol, the algorithm for your request shape, and size headroom for your scaling lag. -->

---

# Next

**Lesson 10: Application architecture and concurrency**

Practise: Lab 05 load balancing simulation

<!-- Say: Load balancing assumes servers are interchangeable. Next lesson covers how to make them stateless, how they handle concurrency, and how to size connection pools. -->
