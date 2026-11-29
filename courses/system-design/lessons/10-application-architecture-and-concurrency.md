---
title: "Application architecture and concurrency"
slug: 10-application-architecture-and-concurrency
order: 10
stage: B
module: building-blocks
summary: "Choose between a monolith, modular monolith and microservices for a given team and load, keep servers stateless, and size threads and connection pools with Little's Law."
level: intermediate
estimatedMinutes: 50
status: draft
prerequisites: [06-data-models-and-transactions, 09-traffic-management-and-load-balancing]
objectives:
  - "Compare monoliths, modular monoliths and microservices by team size, deploy coupling and operational cost"
  - "Explain why stateless servers matter and where session state should live"
  - "Compare thread-per-request, event-loop and async concurrency models for I/O-bound work"
  - "Calculate connection pool and worker counts with Little's Law"
  - "Describe backpressure and recognize where a system lacks it"
tags: [architecture, microservices, concurrency, performance]
related:
  - ../labs/05-load-balancing-simulation.md
  - ../projects/intermediate-notification-platform/README.md
  - ../case-studies/16-multi-tenant-saas.md
slides: ../slides/10-application-architecture-and-concurrency.md
video: null
lastReviewed: 2026-11-29
---

# Application architecture and concurrency

## Why this matters

A food-ordering startup has eight engineers and one Rails app. A new engineering manager reads that large companies run hundreds of microservices, and the team splits the app into twelve services over six months. Afterwards, a simple change to how discounts apply touches four services, each with its own deploy pipeline. Checkout now makes seven network calls instead of seven function calls, and p99 latency doubles. An outage starts when one service's connection pool to the database fills up and every caller waits on it.

Meanwhile a second startup kept its monolith but let it grow without internal boundaries. Every module reads every other module's tables, tests take 40 minutes, and nobody can change the order model without breaking reports.

Both teams made architecture choices without asking what problem the choice solved. This lesson gives you the vocabulary and numbers to choose deliberately: how code is split into deployable units, why servers should be stateless, how a server handles many requests at once, and how to size the pools that connect it to everything else.

## Mental model

Think of a kitchen. A **monolith** is one kitchen where every cook can reach every ingredient. It is fast to work in while it is small. A **modular monolith** is the same kitchen with clearly marked stations (grill, pastry, salad) and a rule that cooks pass plates across the counter instead of reaching into each other's fridges. **Microservices** are separate kitchens in separate buildings, connected by delivery drivers: each kitchen can renovate on its own schedule, but every handoff now takes a drive and can get lost.

Concurrency is about how each cook works. A **thread-per-request** cook stands at the oven waiting for each dish. An **event-loop** cook puts the dish in, sets a timer and starts the next order, coming back when the timer rings.

Precisely:

- An **architecture style** decides the unit of deployment and the boundary between components. In a monolith, all modules ship as one process. In microservices, each service owns its data and deploys independently, communicating over the network.
- A **stateless server** keeps no client-specific state between requests in local memory or disk; any instance can serve any request.
- **Concurrency** is how a process makes progress on many requests at overlapping times; **parallelism** is doing work on multiple CPU cores at the same instant.

## How it works

### Three architecture styles

```mermaid
flowchart TB
  subgraph Monolith
    M1[Orders] --- M2[Payments] --- M3[Menu]
    M1 --- DB1[(Shared DB)]
    M2 --- DB1
    M3 --- DB1
  end
  subgraph Modular["Modular monolith"]
    O[Orders module] -->|public interface| P[Payments module]
    O --> OS[(orders schema)]
    P --> PS[(payments schema)]
  end
  subgraph Micro["Microservices"]
    OSvc[Orders service] -->|HTTP / gRPC / events| PSvc[Payments service]
    OSvc --> ODB[(Orders DB)]
    PSvc --> PDB[(Payments DB)]
  end
```

Notice that the modular monolith already has the boundaries of microservices (separate schemas, calls through interfaces) but keeps a single deploy and in-process calls.

**Monolith.** One codebase, one deployable, usually one database. Strengths: function calls are nanoseconds and cannot partially fail; transactions span everything; one thing to deploy, monitor and debug. Weaknesses appear with size: build and test times grow, one team's bug can take down everything, and without discipline modules couple through shared tables.

**Modular monolith.** Still one deployable, but modules have explicit public interfaces and own their tables; other modules may not query them directly. Tools such as architecture tests can enforce the rules. You keep the operational simplicity of a monolith while making a later split cheap, because the seams already exist.

**Microservices.** Each service is owned by one team, deploys on its own, owns its data and talks to others over the network. Benefits: independent deploys and scaling, fault isolation (if done well), and the ability for many teams to work without coordinating every release. Costs: every call can fail or be slow, data consistency needs patterns like the outbox and sagas (Lesson 18), you need service discovery, tracing, per-service CI/CD and on-call, and local development becomes harder.

A useful rule: **microservices solve an organizational scaling problem more than a technical one.** If you do not have several teams blocked on each other's deploys, the costs usually outweigh the benefits. Split when a module needs a different scaling profile (an image-processing worker that needs GPUs), a different release cadence, or strong fault isolation.

### Statelessness and sessions

Load balancing (Lesson 09) and autoscaling assume any instance can serve any request. That holds only if instances keep no client state locally. Where does state go instead?

- **Shared session store.** A session ID in a cookie; session data in Redis or a database. Every instance can look it up in about 1 ms.
- **Client-held tokens.** A signed token (for example a JWT) carries the claims; the server verifies the signature without a lookup. Revocation becomes harder (Lesson 14).
- **Database.** Durable user state such as carts can simply live in the database.

Uploaded files should go to object storage, not local disk (Lesson 13). Background jobs should go to a queue, not in-process timers (Lesson 11). A stateless instance can be killed at any time and replaced, which is what makes autoscaling, rolling deploys and spot instances safe.

### Concurrency models

Most web requests are **I/O-bound**: they spend most of their time waiting for the database, a cache or another service.

- **Thread (or process) per request.** Each request gets a thread that blocks on I/O. Simple code, easy debugging. Each OS thread costs memory (stack reservations of 1-8 MB of virtual memory, with tens to hundreds of KB actually touched) and context switches, so a server typically runs hundreds to a few thousand threads, not hundreds of thousands. Classic Java servlet containers, Rails with Puma, and Gunicorn sync workers work this way.
- **Event loop.** One thread runs a loop over non-blocking sockets; when I/O would block, the request registers a callback and the loop moves on. One thread can juggle tens of thousands of connections. Node.js, NGINX and Redis use this model. The catch: any CPU-heavy work or accidental blocking call stalls every request on that loop.
- **Async/await and lightweight threads.** Language features (Python `asyncio`, Rust `tokio`, C# `async`) or runtime-managed green threads (Go goroutines, Java virtual threads) give event-loop efficiency with straight-line code. Go multiplexes many goroutines onto a few OS threads, so blocking calls are cheap.

For **CPU-bound** work (image resizing, encryption, compression), concurrency beyond the number of cores does not help; you need parallelism across cores or machines, usually via a worker pool fed by a queue.

### Little's Law and pool sizing

Little's Law relates three averages for any stable system:

`L = λ × W`

where `L` is the average number of items in the system, `λ` is the arrival rate and `W` is the average time each item spends inside. It applies to requests in a server, connections in a pool and messages in a queue.

**Connection pools** exist because opening a database connection costs a TCP handshake, TLS and authentication, often 5-50 ms, and because databases cap connections (each PostgreSQL connection is a backend process using several MB). A pool keeps connections open and lends them out.

Pool sizing with Little's Law: if each instance issues 200 queries/s and each holds a connection for 5 ms, then the average number of connections in use is 200 × 0.005 s = 1. A pool of 4-5 gives headroom for bursts. Larger pools do not make queries faster; past the database's core count, more concurrent queries mostly add contention.

### Backpressure

**Backpressure** is a signal from a slow component that tells upstream to slow down. Without it, queues grow until memory runs out or latency becomes useless. Basic forms:

- **Bounded queues and pools.** When the pool is exhausted, wait at most a short timeout (say 100 ms) and then fail fast, instead of waiting forever.
- **Rejecting with a clear signal.** Return HTTP 503 or 429 with `Retry-After` so callers can back off.
- **Flow control in protocols.** TCP windows and HTTP/2 stream windows stop a fast sender from overrunning a slow receiver.

Lesson 21 covers load shedding and bulkheads in depth; for now, the rule is that every queue and pool must have a bound and a timeout.

## Worked example

An order service runs on 10 instances behind a load balancer. Peak load is 3,000 requests/s total. Each request makes 2 database queries, each holding a connection for 4 ms on average, and calls a payment provider that takes 250 ms on average.

**Step 1: concurrent requests per instance.** Each instance gets 300 requests/s. Average request time is about 2 × 4 ms + 250 ms + 20 ms of app work ≈ 278 ms. Little's Law: `L = 300 × 0.278 s ≈ 83` requests in flight per instance.

**Step 2: thread-per-request sizing.** You need at least 83 threads per instance, and bursts and p99 latencies push it higher. If the payment provider's p99 is 2 s, during a slow spell `L` can approach 300 × 2 = 600. A thread pool of 200 would fill and requests would queue. An async runtime handles 600 waiting requests easily because a waiting request costs a few KB, not a thread.

**Step 3: database pool sizing.** Queries per instance: 300 × 2 = 600 queries/s. Connections in use: 600 × 0.004 s = 2.4. A pool of 8 per instance gives generous headroom. Across 10 instances that is 80 connections, well under a typical PostgreSQL `max_connections` of 100-500 and leaving room for autoscaling to 30 instances (240 connections), which is near the limit. If you scale beyond that, add a connection pooler such as PgBouncer in front of the database.

**Step 4: the anti-pattern.** Suppose the code holds the database connection for the whole request, including the 250 ms payment call. Then each request holds a connection for about 258 ms: 300 × 0.258 ≈ 77 connections per instance, 770 across the fleet. That exceeds the database limit and the service falls over at a fraction of its capacity. The fix is to release the connection before calling external services. Little's Law shows the problem instantly: hold time, not query time, sets the pool size.

## Trade-offs and failure modes

| Style | Best fit | Main cost | Typical failure |
|---|---|---|---|
| Monolith | One or two teams, early product | Coupling as code grows | "Big ball of mud", slow builds |
| Modular monolith | Several teams sharing one deploy | Enforcing boundaries | Boundaries erode without tooling |
| Microservices | Many teams, divergent scaling needs | Network, consistency and ops overhead | Distributed monolith: services that must deploy together |

| Concurrency model | Strength | Weakness |
|---|---|---|
| Thread per request | Simple, debuggable, uses blocking libraries | Limited concurrency per instance |
| Event loop | Huge numbers of idle connections | One blocking call stalls everything |
| Async / green threads | Efficiency with readable code | Mixed sync/async libraries, harder stack traces |

Failure modes:

- **Distributed monolith.** Services share a database or must release in lockstep. You pay all the costs of microservices and get none of the independence.
- **Pool exhaustion cascade.** A slow downstream fills a pool; callers wait without timeouts; their pools fill; the failure spreads upstream.
- **Chatty services.** A page that needs 30 sequential service calls at 5 ms each spends 150 ms on network alone.
- **Local state left behind.** An instance that stored uploads on its disk loses them when the autoscaler removes it.

## Common mistakes

- Splitting into microservices to fix a code-quality problem, which moves the mess onto the network.
- Sharing a database between "independent" services.
- Storing sessions in instance memory and relying on sticky sessions for correctness.
- Setting pool sizes to hundreds "to be safe", which overloads the database.
- Holding a database connection or transaction open across a remote call.
- Running CPU-heavy code on an event loop.
- Unbounded queues and pools with no acquire timeout.

## Try it

Thought experiment with numbers: your API gets 1,200 requests/s per instance and the average request takes 50 ms. How many requests are in flight on average? (60.) A dependency degrades and average time rises to 400 ms. How many now? (480.) If your thread pool is 200, what happens to new requests, and what timeout and rejection policy would you set?

Then, using Python's standard library, start a `ThreadPoolExecutor(max_workers=10)` and submit 100 tasks that each `time.sleep(0.1)`. Predict the total runtime (about 1 s), then measure. Repeat with `asyncio` and `asyncio.sleep(0.1)` for 10,000 tasks and compare memory and runtime.

The [intermediate notification platform project](../projects/intermediate-notification-platform/README.md) asks you to choose service boundaries; use this lesson's table to justify yours.

## Knowledge check

1. A team of six engineers has one product and one database. They want microservices for "scalability". What would you recommend and why?

<details><summary>Answer</summary>

A modular monolith. With one team, the organizational benefit of independent deploys is small and the costs (network failures, distributed data, per-service ops) are large. A monolith scales horizontally behind a load balancer if it is stateless. Clear module boundaries keep a later split cheap if a specific module needs independent scaling.
</details>

2. Why must servers be stateless for autoscaling to work safely?

<details><summary>Answer</summary>

Autoscaling adds and removes instances at any time, and load balancers send requests to any instance. If an instance holds sessions, uploads or job state locally, removing it loses that state and requests landing elsewhere cannot see it. Moving state to shared stores makes every instance interchangeable and disposable.
</details>

3. An instance receives 500 requests/s with an average latency of 120 ms. How many requests are in flight, and is a thread pool of 50 enough?

<details><summary>Answer</summary>

By Little's Law, `L = 500 × 0.12 = 60` requests in flight on average. A pool of 50 is too small even for the average, so requests would queue and latency would rise further. You need a larger pool with headroom for bursts, or an async model.
</details>

4. A service holds a database connection for its whole request, including a 300 ms external call. What is the effect on the pool and how do you fix it?

<details><summary>Answer</summary>

Pool demand is arrival rate × hold time, so holding connections for 300 ms instead of a few milliseconds multiplies required connections by roughly 50-100×, exhausting the pool and possibly the database's connection limit. Fix it by doing database work, releasing the connection (and committing the transaction), then calling the external service.
</details>

5. What is backpressure, and give two concrete mechanisms?

<details><summary>Answer</summary>

Backpressure is a signal that lets a slow consumer tell producers to slow down instead of letting work pile up unbounded. Mechanisms: bounded queues or pools with acquire timeouts that fail fast; HTTP 429/503 responses with `Retry-After`; TCP and HTTP/2 flow-control windows.
</details>

## Summary

- Monolith, modular monolith and microservices trade simplicity against independent deployment; microservices mainly solve team-scaling problems.
- A modular monolith with owned schemas and interfaces is a strong default that keeps future splits cheap.
- Stateless servers with sessions, files and jobs in shared stores make load balancing and autoscaling safe.
- Thread-per-request, event loops and async runtimes differ in how many waiting requests each instance can hold.
- Little's Law (`L = λ × W`) sizes threads, pools and queues; hold time, not query time, sets pool size; every pool needs a bound and a timeout.

## Further reading

- [Little, "A Proof for the Queuing Formula: L = λW" (Operations Research, 1961)](https://pubsonline.informs.org/doi/10.1287/opre.9.3.383) — the original result behind pool sizing.
- [Martin Fowler, "MonolithFirst"](https://martinfowler.com/bliki/MonolithFirst.html) and ["Microservices"](https://martinfowler.com/articles/microservices.html) — the clearest primary articulation of the style and when to adopt it.
- [The Twelve-Factor App, "VI. Processes"](https://12factor.net/processes) — the statelessness rule for web processes.
- [PostgreSQL documentation: connection settings](https://www.postgresql.org/docs/current/runtime-config-connection.html) — what `max_connections` costs and why it is bounded.
- [HikariCP wiki, "About Pool Sizing"](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing) — evidence that smaller pools often outperform larger ones.
- [Node.js documentation, "Don't Block the Event Loop"](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop) — how event-loop servers fail under CPU work.
- Sam Newman, *Building Microservices*, 2nd ed. (O'Reilly, 2021) — boundaries, data ownership and migration from monoliths.

## Next

Continue with [Lesson 11: Asynchronous processing](../lessons/11-asynchronous-processing.md). Apply the service-boundary choices in the [intermediate notification platform project](../projects/intermediate-notification-platform/README.md).
