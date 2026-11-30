---
title: "Scaling the application tier"
subtitle: "Stateless services, autoscaling and the limits you share"
---

<!-- layout: title -->
# Scaling the application tier
Make adding a server boring.

???
In this lesson we look at the layer of servers that runs your business logic. The goal is simple to say: adding a server should be boring. It starts, it takes traffic, and nothing else breaks.

---

<!-- layout: numbers -->
# A sale that went wrong
- **800 → 6,000 req/s** in ten minutes
- **20** new servers added in a hurry
- **100** default PostgreSQL connection limit
- **0** healthy instances after the cascade

???
Here is an illustrative story. A shop scales from 800 to 6,000 requests per second and adds twenty servers. Users get logged out, the database refuses connections, threads block, and health checks fail. None of it was about CPU. It was about state and shared limits.

---

<!-- layout: statement -->
# An app server should be a checkout lane
Any customer, any lane, nothing personal left behind.

???
Think of supermarket checkout lanes. Any customer can use any lane because the lane holds nothing personal. When the queue grows you open a lane. When a lane breaks, customers move and lose nothing. That is what a stateless instance looks like.

---

<!-- layout: diagram -->
# The shape of a stateless tier
```mermaid
flowchart LR
  U["Clients"] --> LB["Load balancer"]
  LB --> A1["Instance 1"]
  LB --> A2["Instance N"]
  A1 --> S["Session store"]
  A2 --> S
  A1 --> DB["Database via pooler"]
  A2 --> DB
```
Every arrow into a shared store is a shared limit.

???
Instances only talk outward, to shared stores. No instance asks another for a user's data. But notice that every arrow into the session store or the database is a limit that grows as the fleet grows. Half of scaling is protecting those stores.

---

<!-- layout: bullets -->
# Where state hides
- **Sessions** in an in-memory map
- **Uploads** on local disk
- **Background jobs** on in-process timers
- **Rate-limit counters** per instance
- Small local caches are fine if losing them only costs speed

???
State hides in a few predictable places. Sessions, uploaded files, timers and counters all tend to end up in one process. Move them to shared stores, queues or object storage. A small local cache is fine, because losing it only makes the next requests slower.

---

<!-- layout: compare -->
# Three ways to handle sessions
## Pin or look up
- **Sticky sessions**: quick fix, uneven load
- Crash or deploy logs users out
- **Session store**: one fast hop per request
## Carry it
- **Signed token** verified without a lookup
- Revocation needs a deny-list
- Use short-lived access tokens plus refresh

???
Sticky sessions pin a user to an instance. They are a fine stopgap but they break on every crash and deploy. A shared session store costs one hop and works everywhere. Signed tokens avoid the lookup but are hard to revoke, so keep them short-lived.

---

<!-- layout: code -->
# Little's law sizes everything
```text
in-flight = arrival rate × time in system

100 req/s × 0.05 s  = 5 in flight
100 req/s × 2.00 s  = 200 in flight
```

???
Little's law is the most useful formula in this lesson. In-flight work equals the arrival rate times the time each item spends inside. Notice the second line: traffic did not change, latency did, and in-flight requests went up forty times. That is how slow dependencies exhaust pools.

---

<!-- layout: numbers -->
# Sizing one instance
- **20 ms** CPU per request
- **200 req/s** ceiling on 4 vCPUs
- **120 req/s** planned at a 60% CPU target

???
Measure the CPU cost of one request with a load test. Four cores at twenty milliseconds each gives a ceiling of two hundred requests per second. We never run at the ceiling, because latency climbs steeply near full utilisation. Plan at around sixty percent.

---

<!-- layout: bullets -->
# Headroom for failure
- Size for the failure you plan to survive
- Three zones, lose one: provision **1.5×** peak need
- Rolling deploys remove capacity unless you surge first
- Minimum fleet must survive a zone loss at baseline

???
If you run in three zones and want to survive losing one, the other two must carry the whole peak. That means running one and a half times what peak needs. Deploys also remove capacity, so add new instances before removing old ones.

---

<!-- layout: diagram -->
# The autoscaling loop has lag
```mermaid
flowchart LR
  M["Metric window"] --> C["Controller"]
  C --> P["Provision"]
  P --> W["Warm-up"]
  W --> R["Ready"]
  R --> M
```
Two to five minutes end to end is common for VM fleets.

???
Every step in the loop adds delay. Metrics are averaged, the controller acts on an interval, machines boot, and the app warms up before it is ready. For virtual machines this is often several minutes. Autoscaling follows demand; it cannot beat a spike that arrives in seconds.

---

<!-- layout: bullets -->
# Pick a signal more instances will fix
- **CPU** for CPU-bound services
- **Concurrency** for I/O-bound services
- **Queue depth** for workers
- **Latency** alone can scale you into a slow database

???
Choose a signal that more instances will actually reduce. If the database is slow, latency rises, and scaling on latency adds instances that open more connections and make the database slower. Alert on latency, but scale on CPU, concurrency or queue depth.

---

<!-- layout: bullets -->
# Autoscaling rules that hold up
- Scale out fast, scale in slowly
- Set a minimum and a maximum
- Pre-scale for known events
- Drain in-flight requests before termination

???
Adding an unneeded instance costs cents. Removing a needed one causes an incident. Set a minimum for zone failure and a maximum to protect downstream stores. For sales and launches, scale on a schedule. And always drain before you terminate.

---

<!-- layout: compare -->
# Concurrency models
## Threads
- Simple blocking code
- About 1 MB stack reserved per thread
- Tens to hundreds per pool
## Event loop or lightweight threads
- Cheap waiting, many connections
- One blocking call can stall a loop
- Easy to flood downstream stores

???
Thread per request is simple but each thread costs memory. Event loops and lightweight threads such as goroutines or Java virtual threads make waiting cheap. The catch is that they remove a natural limit. Fifty thousand tasks can now all ask for a database connection.

---

<!-- layout: numbers -->
# The pool multiplication problem
- **20 instances × 20** pool = 400 connections
- **100** PostgreSQL default `max_connections`
- **0.64** connections needed at 80 req/s × 8 ms

???
Each instance has its own pool, and the database sees the total. Twenty times twenty is four hundred connections, four times the PostgreSQL default. Yet Little's law says one instance needs less than one connection on average. Size pools from measurement, and put a pooler in front.


---

<!-- layout: anim -->
# Latency alone exhausts the pool
```anim
{
  "type": "bars",
  "title": "In flight vs 50 threads at 80 req/s",
  "unit": "requests",
  "max": 240,
  "frames": [
    { "bars": [{ "label": "Threads", "value": 50 }, { "label": "In flight", "value": 8 }], "caption": "Payments at 100 ms: 8 in flight." },
    { "bars": [{ "label": "Threads", "value": 50 }, { "label": "In flight", "value": 80 }], "highlight": ["In flight"], "caption": "At 1 s: 80 in flight, more than 50 threads." },
    { "bars": [{ "label": "Threads", "value": 50 }, { "label": "In flight", "value": 240 }], "highlight": ["In flight"], "caption": "At 3 s: 240 in flight, every thread is stuck." }
  ]
}
```
Traffic never changes; only latency does.

???
The instance gets eighty requests per second the whole time. At one hundred milliseconds per payment call, only eight requests are in flight. When payments slow to one second, eighty are in flight, more than the fifty threads. At three seconds it is two hundred and forty, and every thread is stuck waiting.

---

<!-- layout: diagram -->
# How one slow dependency takes the fleet
```mermaid
sequenceDiagram
  participant LB as Load balancer
  participant App as App
  participant Pay as Payments
  App->>Pay: Calls now take 3 s
  Note over App: All 50 threads waiting
  LB-->>App: Health check fails
```
Fix: timeouts, a bulkhead pool, shallow health checks.

???
Payments slow to three seconds. In-flight requests jump past the thread pool, so every thread waits. Health checks queue, fail, and the load balancer moves traffic to other instances that fail the same way. Timeouts, a separate small pool for the risky dependency, and a health check that does not call it stop the cascade.

---

<!-- layout: numbers -->
# Worked example: ticket sale
- **6,000 req/s** peak at 120 per instance = 50
- **75 instances** to survive one of three zones
- **300 → 64** client to server connections via pooler

???
Fifty instances carry the peak. To survive losing a zone, run twenty-five per zone, seventy-five in total. With pools of four per instance and a transaction-mode pooler, three hundred client connections share about sixty-four database connections. Schedule the scale-up before the sale opens.

---

<!-- layout: anim -->
# Sizing the ticket sale fleet
```anim
{
  "type": "table",
  "title": "From peak traffic to connections",
  "columns": ["quantity", "result"],
  "frames": [
    { "rows": [["per instance", "120 req/s"]], "highlightRows": [0], "caption": "60% of a 200 req/s ceiling." },
    { "rows": [["per instance", "120 req/s"], ["peak need", "50"]], "highlightRows": [1], "caption": "6,000 / 120 = 50 instances." },
    { "rows": [["per instance", "120 req/s"], ["peak need", "50"], ["zone-safe fleet", "75"]], "highlightRows": [2], "caption": "25 per zone in three zones survives losing one." },
    { "rows": [["per instance", "120 req/s"], ["peak need", "50"], ["zone-safe fleet", "75"], ["client connections", "300"]], "highlightRows": [3], "caption": "75 instances × pool of 4." },
    { "rows": [["per instance", "120 req/s"], ["peak need", "50"], ["zone-safe fleet", "75"], ["client connections", "300"], ["server connections", "64"]], "highlightRows": [4], "caption": "A pooler funnels 300 into 64 database connections." }
  ]
}
```

???
Start with one instance: sixty percent of a two hundred request ceiling is one hundred and twenty. The peak of six thousand needs fifty instances. Surviving a zone loss raises that to seventy-five. Pools of four give three hundred client connections, and a transaction-mode pooler funnels them into about sixty-four on the database.

---

<!-- layout: quiz -->
# A dependency slows from 50 ms to 2 s. What happens to in-flight requests at 100 req/s?
- They stay at 5 because traffic did not change
- They rise to about 200 (correct)
- They fall because requests time out
- They double to 10

???
Apply Little's law: one hundred per second times two seconds is two hundred. Traffic is the same, but each request stays forty times longer. This is why timeouts matter more than raw capacity.

---

<!-- layout: recap -->
# Recap
- Stateless instances keep nothing another instance needs
- Size from measured cost, a utilisation target and zone headroom
- Little's law sizes pools and predicts slowdowns
- Autoscaling lags; pre-scale, scale in slowly, cap the max
- Small pools plus a pooler protect the database
- Timeouts and bulkheads contain slow dependencies

???
Make instances interchangeable, then protect the shared stores behind them. Use Little's law to size pools and to predict what a slowdown does. Treat autoscaling as a slow helper, not an emergency response. Next we look at the load balancer that spreads traffic across this fleet.
