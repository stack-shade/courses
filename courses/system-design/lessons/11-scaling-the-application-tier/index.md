---
title: "Scaling the application tier"
slug: "11-scaling-the-application-tier"
number: 11
module: "building-blocks"
summary: "Stateless services, horizontal scaling, autoscaling, sessions, connection pools and concurrency models."
objectives:
  - "Make a service stateless and explain why it matters"
  - "Size a fleet and configure autoscaling signals"
  - "Avoid connection-pool and thread-pool exhaustion"
prerequisites: ["03-back-of-the-envelope-estimation", "04-how-a-request-travels"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Twelve-Factor App: Processes"
    url: "https://12factor.net/processes"
  - title: "Kubernetes: Horizontal Pod Autoscaling"
    url: "https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/"
  - title: "Amazon EC2 Auto Scaling: target tracking scaling policies"
    url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html"
  - title: "HikariCP: About Pool Sizing"
    url: "https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing"
  - title: "PgBouncer: features and pooling modes"
    url: "https://www.pgbouncer.org/features.html"
---

## Why this matters

Picture an online shop whose API runs on four servers. On a normal afternoon it handles 800 requests per second (req/s) and every server sits at about 30% CPU. Then a sale starts and traffic climbs to 6,000 req/s in ten minutes.

The team adds twenty servers. Things get worse, not better. Half the users are suddenly logged out, because their sessions lived in the memory of the original four servers. The new servers open their own database connections, and the database, which allows 100 connections by default in PostgreSQL, starts refusing them. Requests that wait for a connection hold a worker thread while they wait. Soon every thread on every server is blocked, and even the health-check endpoint times out. The load balancer marks healthy servers as dead and the outage spreads.

None of these failures is about raw CPU. They are about **state** that was stuck to one machine, and about **shared limits** (connections, threads) that grow when you add machines. This lesson is about building an application tier where adding a server is boring: it starts, takes traffic, and nothing else changes.

## Mental model

Think of a supermarket with many checkout lanes. Any customer can go to any lane, because the lane holds nothing personal: the prices live in a central system and the customer carries their own basket. When the queue grows, the manager opens another lane. When a lane breaks, customers move to the next one and lose nothing.

An application server should be a checkout lane. It holds no data that would be lost if it vanished. Everything durable lives behind it in shared stores. Requests arrive through a load balancer that can send any request to any instance.

```mermaid
flowchart LR
  U["Clients"] --> LB["Load balancer"]
  LB --> A1["App instance 1"]
  LB --> A2["App instance 2"]
  LB --> A3["App instance N"]
  A1 --> S["Session store"]
  A2 --> S
  A3 --> S
  A1 --> DB["Database via pooler"]
  A2 --> DB
  A3 --> DB
  A3 --> OBJ["Object storage"]
```

Notice two things. First, the arrows from the instances only point outward: no instance talks to another to find a user's data. Second, every arrow into a shared store is a shared limit. The session store, the database and the object store each have a maximum number of connections and a maximum throughput. Scaling the application tier is half about making instances interchangeable and half about protecting those shared stores from the fleet you just grew.

## Making a service stateless

"Stateless" does not mean the system has no state. It means an individual instance keeps no state that outlives a single request and that another instance would need. The Twelve-Factor App calls these "stateless, share-nothing processes".

### Where state hides

State tends to hide in a few places:

| State | Where it often hides | Where it should live |
|---|---|---|
| Login sessions | In-memory session map | Shared session store, or a signed token the client carries |
| Uploaded files | Local disk under `/tmp/uploads` | Object storage, uploaded directly by the client |
| Background jobs | An in-process timer or thread | A queue or a scheduler service |
| Caches | A big in-process map | A distributed cache, with only small local caches |
| Rate-limit counters | Per-instance counters | A shared counter store or the gateway |
| WebSocket connections | Pinned to one instance | Still pinned, but with a pub/sub layer for fan-out |

Local caches are fine as long as losing them only costs speed, not correctness. A per-instance cache of product data with a 30-second time to live (TTL) is stateless in the sense that matters: any instance can serve any request, and a restart only makes the next few requests slower.

### Three ways to handle sessions

**Sticky sessions.** The load balancer pins each user to one instance, usually with a cookie. This is the quickest fix for an existing stateful app. The cost is that a crash or a deploy logs those users out, load spreads unevenly when a few users are heavy, and scaling in has to wait for sessions to drain.

**Shared session store.** Each request carries a random session ID in a cookie. Any instance looks it up in a fast key-value store. This costs one network hop per request (typically well under a millisecond inside a data centre) and makes the store a dependency you must keep available.

**Signed tokens.** The server signs the session data (for example a JSON Web Token) and the client sends it back on each request. Any instance can verify the signature without a lookup. The catch is revocation: a token stays valid until it expires unless you add a deny-list, which is a shared store again. Many systems use short-lived access tokens (minutes) plus a refresh token checked against a store.

> [!TIP]
> A good test for statelessness: kill a random instance during a load test. If users see anything other than a few retried requests, some state is stuck to that instance.

### Why it matters

Stateless instances unlock almost everything else in this module. You can autoscale because new instances are useful immediately. You can deploy by replacing instances one at a time. You can spread instances across availability zones and lose a zone without losing data. You can use cheaper, interruptible capacity because a terminated instance loses nothing.

## Sizing a fleet

Before autoscaling, you need a baseline: how many instances does peak traffic need? Two tools do most of the work.

### Throughput per instance

Measure how much CPU time one request costs. If a request uses 20 ms of CPU and an instance has 4 vCPUs, the theoretical ceiling is 4 × (1,000 ms / 20 ms) = 200 req/s. You never run at the ceiling. Queueing theory says latency rises sharply as utilisation approaches 100%, so teams target something like 50–70% CPU at peak. At 60%, one instance handles about 120 req/s.

Measure this with a load test, not arithmetic alone. Garbage collection, serialization and lock contention often make the real figure lower than the CPU-time estimate.

### Little's law for concurrency

Little's law says that in a stable system, the average number of items inside equals the arrival rate times the average time each item spends inside:

```text
L = λ × W
in-flight requests = requests per second × seconds per request
```

If an instance receives 100 req/s and each request takes 50 ms end to end, about 100 × 0.05 = 5 requests are in flight at any moment. This tells you how many threads, connections or coroutines you need. It also warns you what happens when latency rises: if a downstream call slows from 50 ms to 2 s, in-flight requests jump from 5 to 200 even though traffic did not change.

### Headroom for failure

Size for the failure you plan to survive. If you run in three availability zones and want to survive losing one, the remaining two zones must carry the full peak. That means provisioning 1.5 times what peak needs. Add headroom for deploys too: a rolling deploy that replaces 25% of instances at a time removes a quarter of capacity while it runs, unless it adds new instances first (surge) and removes old ones after.

## Autoscaling

Autoscaling adds and removes instances based on a signal. It handles daily cycles and gradual growth well. It handles sudden spikes poorly, because new capacity takes time to arrive.

```mermaid
flowchart LR
  M["Metric: CPU, RPS, queue depth"] --> C["Controller compares to target"]
  C --> D["Desired instance count"]
  D --> P["Provision instance"]
  P --> W["Warm-up: boot, load, JIT"]
  W --> R["Ready check passes"]
  R --> T["Takes traffic"]
  T --> M
```

The loop has a delay at every step. Metrics are averaged over a window (often one minute). The controller acts on an interval. A virtual machine may take one to three minutes to boot; a container on an existing node may take seconds, but a new node takes minutes. The application then loads config, opens pools and warms caches before its readiness check passes. End to end, two to five minutes is common for VM-based fleets (illustrative; measure yours).

### Choosing a signal

| Signal | Good for | Weakness |
|---|---|---|
| CPU utilisation | CPU-bound services | Misses I/O-bound overload; a service waiting on a slow database shows low CPU |
| Requests per second per instance | Predictable per-request cost | Breaks when request mix changes |
| In-flight requests (concurrency) | I/O-bound services | Needs app or proxy metrics |
| Queue depth or consumer lag | Workers draining a queue | Needs a target "messages per worker" |
| Latency | User experience | Rises for reasons scaling will not fix, such as a slow database |

Scaling on latency is tempting but dangerous. If the database is the bottleneck, latency rises, the autoscaler adds instances, the new instances open more connections, and the database gets slower. Scale on a signal that more instances will actually reduce.

### Target tracking

Most platforms offer target tracking: you choose a metric and a target, and the controller computes the count. The Kubernetes Horizontal Pod Autoscaler uses:

```text
desiredReplicas = ceil(currentReplicas × currentMetric / targetMetric)
```

With 10 pods at 90% CPU and a 60% target, it asks for ceil(10 × 90 / 60) = 15 pods. The HPA ignores changes within a 10% tolerance by default and, by default, waits for a 300-second stabilisation window before scaling down, so a brief dip does not remove capacity you will need a minute later.

### Practical rules

- **Scale out fast, scale in slowly.** Adding an unneeded instance costs a few cents. Removing a needed one causes an incident.
- **Set a minimum.** Never let the fleet fall below what survives a zone failure at expected baseline traffic.
- **Set a maximum.** A maximum protects downstream stores and your budget from a runaway loop or a bot flood.
- **Use schedules for known events.** If a sale starts at 09:00, scale up at 08:45. Reactive scaling cannot beat a spike that arrives in seconds.
- **Make startup fast.** Smaller images, lazy loading of rarely used components and pre-warmed pools shorten the loop.
- **Drain on scale-in.** Stop sending new requests, let in-flight ones finish (for example a 30-second grace period), then terminate.

## Concurrency models and pools

Each instance must handle many requests at once. How it does that decides which limits you hit first.

### Concurrency models

**Thread per request.** Each request gets an operating-system thread from a pool. Code is simple and blocking calls are fine. Each thread costs memory for its stack (often around 1 MB reserved by default on 64-bit JVMs on Linux) and context switches, so pools usually hold tens to a few hundred threads.

**Event loop.** One thread (or one per core) handles many connections with non-blocking I/O, as in Node.js or Nginx. It handles thousands of idle connections cheaply. One CPU-heavy or accidentally blocking call stalls every request on that loop.

**Lightweight threads.** Goroutines, Java virtual threads (final in Java 21) and async/await coroutines let you write blocking-style code while the runtime multiplexes many tasks onto few OS threads. They make "a task per request" cheap, which is good. They also remove a natural limit: you can now start 50,000 concurrent tasks, and all of them will try to grab a database connection.

The lesson across all three: the concurrency model decides how cheaply you can *wait*. It does not make downstream systems faster. Something must still bound how much work you send downstream.

### Connection pools

Opening a database connection costs a TCP handshake, often TLS, and authentication; for PostgreSQL it also starts a backend process on the server. So applications keep a pool of open connections and lend one to each query.

Pools create a multiplication problem. Each instance has its own pool. The database sees the sum:

```text
total connections = instances × pool size per instance
```

Twenty instances with a pool of 20 is 400 connections. PostgreSQL's default `max_connections` is 100, and each connection is a process that uses memory, so raising the limit is not free. Bigger is also not faster. Throughput on a database peaks when active connections are roughly in proportion to its cores and disks; past that, extra connections add contention. The HikariCP pool-sizing guide makes this case with measurements and suggests starting near `(cores × 2) + effective spindle count` for the database server, then testing.

Fixes, in rough order:

1. **Size pools from Little's law, not guesses.** If an instance runs 80 req/s and each request holds a connection for 8 ms, it needs about 80 × 0.008 = 0.64 connections on average. A pool of 4 gives plenty of headroom.
2. **Put a pooler in front of the database.** A proxy such as PgBouncer in transaction mode lets thousands of client connections share a few dozen server connections, because a server connection is only assigned for the length of a transaction.
3. **Set a pool wait timeout.** If no connection is free within, say, 100 ms, fail fast. Waiting forever turns a database slowdown into thread exhaustion.
4. **Hold connections briefly.** Never hold a connection while calling another service.

### Thread-pool exhaustion

Thread pools fail the same way. Suppose an instance has 50 worker threads and normally runs 8 requests at once. A downstream payment service slows from 100 ms to 3 s. By Little's law, in-flight requests jump to 80 req/s × 3 s = 240. All 50 threads are now stuck waiting on payments. Requests that never touch payments, such as browsing the catalogue, queue behind them. Health checks queue too, fail, and the load balancer removes the instance. Its traffic moves to the others, which fail the same way.

```anim
{
  "type": "bars",
  "title": "In-flight requests against 50 worker threads at 80 req/s",
  "unit": "requests",
  "max": 240,
  "frames": [
    { "bars": [{ "label": "Worker threads", "value": 50 }, { "label": "In flight", "value": 8 }], "caption": "Payments take 100 ms: 80 × 0.1 = 8 requests in flight." },
    { "bars": [{ "label": "Worker threads", "value": 50 }, { "label": "In flight", "value": 40 }], "caption": "Payments slow to 500 ms: 40 in flight, still under 50 threads." },
    { "bars": [{ "label": "Worker threads", "value": 50 }, { "label": "In flight", "value": 80 }], "highlight": ["In flight"], "caption": "At 1 s, 80 in flight exceeds the pool and requests start to queue." },
    { "bars": [{ "label": "Worker threads", "value": 50 }, { "label": "In flight", "value": 240 }], "highlight": ["In flight"], "caption": "At 3 s, 240 in flight: every thread waits and health checks queue." }
  ]
}
```

Notice that traffic stays at 80 req/s throughout; latency alone pushes in-flight work past the pool.

```mermaid
sequenceDiagram
  participant LB as Load balancer
  participant App as App instance
  participant Pay as Slow payment service
  LB->>App: Requests at 80 per second
  App->>Pay: Call, now takes 3 s
  Note over App: All 50 threads waiting
  LB->>App: Health check
  Note over App: Health check queued behind payment calls
  LB-->>App: Mark unhealthy, move traffic
```

The defences are timeouts on every outbound call, a separate small pool (a bulkhead) for each risky dependency so it cannot take every thread, a health check that does not depend on downstream services, and load shedding when the queue is full. Lesson 16 covers timeouts, retries and bulkheads in depth.

## Worked example

A ticketing service expects a peak of 6,000 req/s when a popular event goes on sale. Assumptions (illustrative, from a load test):

- Each request uses 20 ms of CPU.
- Each request takes 50 ms end to end at normal latency.
- Each request makes two database queries and holds a connection for 8 ms in total.
- Instances have 4 vCPUs. We run in three availability zones and must survive losing one.
- The primary database has 16 cores.

**Step 1: capacity per instance.** Ceiling is 4 × 1,000 / 20 = 200 req/s. At a 60% CPU target, plan on 120 req/s per instance.

**Step 2: instances for peak.** 6,000 / 120 = 50 instances.

**Step 3: survive a zone loss.** The two surviving zones must hold 50 instances, so each zone needs 25. Three zones × 25 = **75 instances** at peak. Normal-zone traffic is 6,000 / 75 = 80 req/s per instance, about 40% CPU.

**Step 4: in-flight requests per instance.** 80 req/s × 0.05 s = 4 in flight. A worker pool of 32 threads leaves room for latency to rise 8× before saturating.

**Step 5: database connections.** Busy connections across the fleet: 6,000 req/s × 0.008 s = 48 on average. The default framework pool of 10 per instance would open 750 connections, far above PostgreSQL's default limit of 100 and far above what 16 cores use well. Instead:

- Set each instance's pool to 4 (2 needed at a burst of twice average, plus headroom). That is 300 client connections.
- Route them through a transaction-mode pooler. The pooler must hold more server connections than the 48 that are busy on average, or transactions queue without end. Start at 64 server connections. That is above the `16 × 2` starting point from the pool-sizing guide, which is fine here: the 8 ms a connection is held includes network round trips, so the database cores are not busy for all of it. Load test, and lower the number if throughput holds.

**Step 6: autoscaling.** Track CPU with a 50% target so the fleet scales before the 60% plan line. Set the minimum at 15 instances (5 per zone) for off-peak traffic of about 1,000 req/s. Set the maximum at 90 so a runaway loop cannot exceed the pooler's capacity. Because the sale starts at a known time, schedule the fleet to 75 instances fifteen minutes before.

**Step 7: protect against a slow dependency.** Give the payment client its own pool of 10 threads and a 2-second timeout. If payments slow down, at most 10 threads wait; browsing and search keep working.

The result: 75 instances, 300 pooled client connections funnelled into about 64 database connections, and a clear rule for when each limit bites.

```anim
{
  "type": "table",
  "title": "Sizing the ticketing fleet step by step",
  "columns": ["quantity", "calculation", "result"],
  "frames": [
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"]], "highlightRows": [0], "caption": "Four vCPUs at 20 ms of CPU each cap one instance at 200 req/s." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"]], "highlightRows": [1], "caption": "Plan at 60% CPU: 120 req/s per instance." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"], ["peak need", "6,000 / 120", "50 instances"]], "highlightRows": [2], "caption": "Peak traffic needs 50 instances." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"], ["peak need", "6,000 / 120", "50 instances"], ["survive a zone loss", "3 zones × 25", "75 instances"]], "highlightRows": [3], "caption": "Two zones must hold 50, so run 25 per zone, 75 in total." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"], ["peak need", "6,000 / 120", "50 instances"], ["survive a zone loss", "3 zones × 25", "75 instances"], ["in flight each", "80 req/s × 0.05 s", "4 requests"]], "highlightRows": [4], "caption": "Each instance sees 80 req/s, so only 4 requests are in flight." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"], ["peak need", "6,000 / 120", "50 instances"], ["survive a zone loss", "3 zones × 25", "75 instances"], ["in flight each", "80 req/s × 0.05 s", "4 requests"], ["busy DB connections", "6,000 × 0.008 s", "48"]], "highlightRows": [5], "caption": "Across the fleet only 48 connections are busy on average." },
    { "rows": [["ceiling", "4 × 1,000 / 20 ms", "200 req/s"], ["plan at 60% CPU", "200 × 0.6", "120 req/s"], ["peak need", "6,000 / 120", "50 instances"], ["survive a zone loss", "3 zones × 25", "75 instances"], ["in flight each", "80 req/s × 0.05 s", "4 requests"], ["busy DB connections", "6,000 × 0.008 s", "48"], ["client connections", "75 × pool of 4", "300"]], "highlightRows": [6], "caption": "Pools of 4 give 300 client connections, which the pooler maps to 64." }
  ]
}
```

Notice that the 75-instance fleet, not the 50-instance peak need, sets the 300 client connections.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Sticky sessions | No code change for stateful apps | Uneven load, logout on crash, slow scale-in | Migrating a legacy app as a stopgap |
| Shared session store | Any instance serves any user | Extra hop, a new critical dependency | Server-side sessions with revocation |
| Signed tokens | No lookup per request | Hard revocation, larger requests | Short-lived credentials across many services |
| Reactive autoscaling | Tracks real demand, saves cost | Minutes of lag | Gradual, daily traffic patterns |
| Scheduled scaling | Capacity ready before spikes | Needs a known calendar | Launches, sales, daily peaks |
| Thread per request | Simple blocking code | Memory per thread, limited concurrency | Moderate concurrency, CPU-heavy work |
| Event loop or lightweight threads | Cheap waiting, many connections | Easy to overload downstream; blocking calls hurt | I/O-heavy services, many idle connections |

Failure modes to plan for:

- **Connection storms.** A deploy restarts every instance, and each opens its full pool at once. Stagger startup, use a pooler, and open pools lazily.
- **Autoscaling feedback loops.** Scaling on latency when the database is slow adds load to the slow database. Scale on CPU or concurrency, and cap the maximum.
- **Thundering cold start.** New instances with empty caches and unwarmed code paths are slow, which raises latency and triggers more scaling. Warm up before the readiness check passes.
- **Retry amplification.** Clients retry timed-out requests, so overload doubles itself. Limit retries and shed load early.
- **Zone imbalance.** Autoscaling adds instances in whichever zone has capacity; a later zone failure removes more than a third. Use zone-balanced scaling groups.

## Common mistakes

- Storing sessions or uploads on local disk: the next deploy or scale-in loses them. Move sessions to a store or token and uploads to object storage.
- Copying the framework's default pool size to every instance: the database sees instances × pool. Size pools from Little's law and add a pooler.
- Scaling on latency alone: latency rises for reasons more instances will not fix. Scale on CPU, concurrency or queue depth, and alert on latency.
- No timeout on outbound calls: one slow dependency holds every thread. Set a timeout on every call and isolate risky dependencies in their own pool.
- Deep health checks that call the database: a database blip marks every instance unhealthy at once. Keep liveness shallow and use readiness for "can I serve now".
- Scaling in as fast as scaling out: oscillation removes capacity you need minutes later. Use a stabilisation window and drain connections before termination.

## In an interview

This topic appears in almost every design question, usually as "how does this scale?". Interviewers want to hear that you know the application tier is the easy part to scale, provided it is stateless, and that the real limits are shared resources.

A strong answer covers: stateless instances behind a load balancer; where each piece of state goes (sessions, files, jobs); a quick sizing calculation with a utilisation target and zone headroom; the autoscaling signal and why; and how you stop the fleet from overwhelming the database (pool sizing, a pooler, timeouts).

Likely follow-ups:

- **"Your traffic doubles in 30 seconds. Will autoscaling save you?"** Not by itself. Instances take minutes to become ready. Keep headroom, pre-scale for known events, and shed or queue load at the edge while capacity arrives.
- **"Why not just raise the database connection limit?"** Each connection costs server memory and contention. Throughput peaks with a modest number of active connections; beyond that it falls. Use a pooler so many clients share few server connections.
- **"How do you handle WebSockets if instances are stateless?"** The connection is pinned to one instance, so treat it as soft state: a client reconnects to any instance after a failure, and a pub/sub layer delivers messages to whichever instance holds the user's connection.

## Practice

1. A service runs 30 instances, each with a database pool of 25. The team wants to add 20 more instances for a launch. The database allows 500 connections. What happens, and what would you change?

> [!TIP]
> **Answer:** Today the fleet can open 30 × 25 = 750 connections, already above 500, so it only works because pools are not full. With 50 instances the ceiling becomes 1,250 and a traffic spike will hit the limit, causing connection errors across the fleet. Measure how long a request holds a connection, size the pool from Little's law (likely a handful per instance), add a transaction-mode pooler, and set a short pool wait timeout.

2. An instance handles 150 req/s with an average latency of 40 ms and has 64 worker threads. A dependency slows and average latency becomes 600 ms. Is the thread pool enough?

> [!TIP]
> **Answer:** Normally 150 × 0.04 = 6 requests are in flight. At 600 ms it is 150 × 0.6 = 90, more than 64 threads, so requests queue and latency climbs further. Add a timeout on the dependency, give it a bulkhead pool, and shed load when the queue is full.

3. You must survive the loss of one of four availability zones at a peak that needs 60 instances. How many do you run, and how are they spread?

> [!TIP]
> **Answer:** The three surviving zones must carry 60 instances, so each zone needs 20. Run 4 × 20 = 80 instances, 20 per zone, using a zone-balanced scaling group.

## Recap

- A stateless instance keeps nothing another instance would need; sessions, files, jobs and durable caches live in shared stores.
- Statelessness enables autoscaling, rolling deploys, zone redundancy and cheap interruptible capacity.
- Size fleets from measured per-request cost, a utilisation target around 50–70%, and headroom for losing a zone.
- Little's law (in-flight = rate × latency) sizes thread pools and connection pools and predicts what a slowdown does.
- Autoscaling has minutes of lag; scale out fast, scale in slowly, set min and max, and pre-scale for known events.
- The database sees instances × pool size; small pools plus a pooler beat large pools.
- Timeouts, bulkheads and shallow health checks stop one slow dependency from taking the fleet down.

## Further reading

- [The Twelve-Factor App: Processes](https://12factor.net/processes): the classic short statement of stateless, share-nothing processes.
- [Kubernetes: Horizontal Pod Autoscaling](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/): the scaling formula, tolerance and stabilisation behaviour in official docs.
- [Amazon EC2 Auto Scaling: target tracking](https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html): how a major cloud implements target tracking, warm-up and cooldowns.
- [HikariCP: About Pool Sizing](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing): a clear, measured argument for small database pools.
- [PgBouncer features](https://www.pgbouncer.org/features.html): session, transaction and statement pooling modes and their limits.
