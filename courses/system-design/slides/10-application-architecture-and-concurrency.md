---
theme: default
title: "Application architecture and concurrency"
info: "StackShade · System Design · Lesson 10"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/10-application-architecture-and-concurrency.md
---

# Application architecture and concurrency

Lesson 10 · Building blocks

How code is split, and how each server juggles requests

<!-- Say: Two questions today. How should we split our code into deployable units? And inside one server, how do we handle many requests at once without running out of threads or connections? -->

---

# Two cautionary tales

- 8 engineers split into 12 services: one change touches 4 deploys, p99 doubles
- One monolith with no boundaries: 40-minute tests, every module reads every table

<!-- Say: Both teams chose without asking what problem the choice solved. The fix for one is not the fix for the other. -->

---

# Mental model: kitchens

<v-clicks>

- **Monolith**: one kitchen, reach any ingredient
- **Modular monolith**: one kitchen, marked stations, pass plates across the counter
- **Microservices**: separate buildings, delivery drivers between them

</v-clicks>

<!-- Say: Separate buildings let each kitchen renovate on its own schedule, but every handoff now takes a drive and can get lost. That is the network. -->

---

# Three styles

```mermaid
flowchart LR
  subgraph Modular["Modular monolith"]
    O[Orders] -->|interface| P[Payments]
    O --> OS[(orders schema)]
    P --> PS[(payments schema)]
  end
  subgraph Micro["Microservices"]
    OS2[Orders svc] -->|network| PS2[Payments svc]
    OS2 --> D1[(DB)]
    PS2 --> D2[(DB)]
  end
```

<!-- Say: The modular monolith already has the seams of microservices: owned schemas and calls through interfaces. It just keeps one deploy and in-process calls. -->

---

# When each fits

| Style | Fits | Costs |
|---|---|---|
| Monolith | 1-2 teams, early | Coupling over time |
| Modular monolith | Several teams, one deploy | Enforcing boundaries |
| Microservices | Many teams, different scaling | Network, data, ops |

<!-- Say: Microservices mainly solve an organizational problem: many teams blocked on each other's releases. Without that problem, they are mostly cost. -->

---

# The distributed monolith

- Services share one database
- Services must release together
- All the costs, none of the independence

<!-- Say: If you split and still share tables or deploy in lockstep, you have the worst of both worlds. Data ownership is the real boundary. -->

---

# Stateless servers

Any instance can serve any request

- Sessions → shared store or signed token
- Uploads → object storage
- Background work → queue

<!-- Say: Load balancers and autoscalers assume instances are interchangeable and disposable. Anything kept on local memory or disk breaks that assumption. -->

---

# Concurrency models

<v-clicks>

- **Thread per request**: simple, hundreds to thousands per box
- **Event loop**: tens of thousands of connections, one blocking call stalls all
- **Async / green threads**: loop efficiency, straight-line code

</v-clicks>

<!-- Say: Most web work is I/O-bound waiting. The models differ in how cheaply a waiting request can sit around. CPU-bound work needs cores, not more concurrency. -->

---

# Little's Law

`L = λ × W`

in-flight = arrival rate × time in system

500 req/s × 0.12 s = **60 in flight**

<!-- Say: This one formula sizes thread pools, connection pools and queues. Memorize it. It holds for any stable system regardless of the arrival pattern. -->

---

# Sizing threads

300 req/s per instance × 278 ms ≈ **83 in flight**

Payment p99 = 2 s → up to **600 in flight**

<!-- Say: Size for the slow days, not the average. A thread pool of 200 would fill when the payment provider slows down. An async runtime holds 600 waiting requests for a few kilobytes each. -->

---

# Sizing connection pools

600 queries/s × 4 ms = **2.4 connections** in use

Pool of 8 per instance · 10 instances = 80 total

<!-- Say: Small pools are usually enough. Bigger pools do not make queries faster; past the database's core count they mostly add contention. Watch the fleet-wide total against max_connections. -->

---

# The hold-time trap

Connection held across a 250 ms external call

300 × 0.258 s ≈ **77 per instance → 770 fleet-wide**

<!-- Say: Hold time, not query time, sets the pool size. Release the connection before calling anything remote, and the same service needs thirty times fewer connections. -->

---

# Backpressure

```mermaid
flowchart LR
  Client -->|429 / 503 Retry-After| API
  API -->|bounded pool, 100 ms timeout| DB[(DB)]
```

Every queue and pool: a bound and a timeout

<!-- Say: Without backpressure, slow parts make queues grow until memory or latency gives out. Bounded pools that fail fast, and clear rejection codes, keep failures local. -->

---

# Common mistakes

- Microservices to fix messy code
- Shared DB between "independent" services
- Sessions only in instance memory
- Pools of hundreds "to be safe"
- CPU work on an event loop

<!-- Say: Each of these looks harmless in a design review and hurts in production. -->

---

# Recap

- Modular monolith is a strong default
- Split for teams, scaling profile or fault isolation
- Stateless instances make scaling safe
- `L = λ × W` sizes pools; bound everything

<!-- Say: Choose structure by team shape, keep instances disposable, and let Little's Law do your sizing. -->

---

# Next

**Lesson 11: Asynchronous processing**

Apply it: intermediate notification platform project

<!-- Say: Next we move work off the request path entirely, with queues, streams, consumers and retries. -->
