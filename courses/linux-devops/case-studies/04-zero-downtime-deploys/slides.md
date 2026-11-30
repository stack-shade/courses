---
title: "Design zero-downtime deploys"
subtitle: "Case study 4: drain, canary, expand, roll back"
---

<!-- layout: title -->
# Design zero-downtime deploys
Twenty deploys a day at peak, with no errors users can see

???
An ordering API runs on six VMs behind Nginx with one PostgreSQL primary. Today it deploys once a day at 7 a.m. because every deploy causes errors. We will design deploys that are safe at dinner time.

---

<!-- layout: bullets -->
# Why deploys hurt today
- **40 seconds** of 502s and resets per deploy
- A schema change once locked `orders` for minutes
- Rollback rebuilds the old version: **15 minutes**
- 30 commits per deploy: blame is guesswork

???
Each pain maps to a technique. Draining fixes the 502s. Expand and contract fixes the locks. Immutable artifacts fix rollback time. And once deploys are safe, they get small, which fixes blame.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **1,500 req/s** peak; **400 req/s** per host
- **133%** of peak with one of six hosts out
- **About 1,500** failed requests per host killed in place
- **About 13 min** deploy: 10-minute canary plus 6 × 26 s

???
Four hosts carry peak, so we can take one out and keep a third spare. Killing a host before the load balancer notices fails about two hundred fifty requests a second for six seconds. That number, not in-flight requests, is what draining removes.

---

<!-- layout: compare -->
# Live versus ready
## /livez
- Is the process running?
- Failing means restart it
- Stays 200 while draining
## /readyz
- Should it get new traffic?
- 503 while warming up
- 503 as soon as SIGTERM arrives

???
A draining instance is alive but not ready. That distinction is the whole of graceful shutdown. A third endpoint, version, tells the deploy script what is actually running.

---

<!-- layout: diagram -->
# The draining sequence
```mermaid
sequenceDiagram
    participant D as Deploy
    participant LB as Nginx
    participant A as Old process
    participant N as New process
    D->>LB: Mark host down, reload
    D->>A: SIGTERM after drain wait
    A-->>D: In-flight done, exit
    D->>N: Start, wait readyz x3
    D->>LB: Mark host up, reload
```
Traffic stops before the process does.

???
Nginx reload is graceful: old workers finish their requests while new workers skip the host. Only then does the process get SIGTERM. The host comes back only after three readiness passes, so cold instances never take traffic.

---

<!-- layout: code -->
# Upstream with a draining host
```nginx
upstream app {
    server 10.0.1.11:8080 weight=1;    # canary, about 1%
    server 10.0.1.12:8080 weight=19;
    server 10.0.1.13:8080 down;        # draining
    server 10.0.1.14:8080 weight=19;
    keepalive 32;
}
```

???
Open-source Nginx checks health passively, so the deploy script controls membership by rewriting this file and reloading. Weights give the canary a small share. Do not add non_idempotent to proxy_next_upstream, or a retried POST could place an order twice.

---

<!-- layout: anim -->
# Canary, then rolling
```anim
{
  "type": "terminal",
  "title": "Canary then rolling deploy",
  "frames": [
    { "lines": ["$ ./rollout.sh --version 3f9c2ab --canary-minutes 10"], "caption": "Start the deploy." },
    { "lines": ["$ ./rollout.sh --version 3f9c2ab --canary-minutes 10", "[10.0.1.11] drain 10s  stop  start  ready 3/3  up  (27s)", "canary weight 1 of 96 for 10 min"], "caption": "One host becomes the canary at about 1%. Output simplified." },
    { "lines": ["[10.0.1.11] drain 10s  stop  start  ready 3/3  up  (27s)", "canary: 5xx 0.04% vs 0.05%  p99 790ms vs 810ms  PASS"], "caption": "Canary matches the baseline." },
    { "lines": ["canary: 5xx 0.04% vs 0.05%  p99 790ms vs 810ms  PASS", "[10.0.1.12..16] drain, stop, start, ready, up", "deploy 3f9c2ab complete in 12m41s; previous=77e0f1a"], "caption": "The rest roll one at a time; the previous SHA is saved." }
  ]
}
```

???
First the command. Then the canary host drains, restarts and returns with about one percent of traffic. After ten minutes its error rate and p99 match the other hosts, so the rollout continues one host at a time. The script records the previous version for rollback.

---

<!-- layout: bullets -->
# Canary analysis
- Compare canary with **baseline now**, not yesterday
- Stop if 5xx exceeds baseline by **0.5 points** for 2 min
- Stop if p99 exceeds **1.5×** baseline for 2 min
- Include a business metric, such as orders per request
- Know what 9,400 requests can and cannot detect

???
Both groups see the same traffic, so time-of-day effects cancel out. The business metric catches the release that returns 200 with an empty menu. A one percent canary for ten minutes sees big error changes, not subtle latency shifts.

---

<!-- layout: numbers -->
# Blast radius of a 30% error release
- **54,000** failed requests deploying to all at once
- **27,000** with rolling, noticed halfway
- **About 600** with a 1% canary stopped in 2 minutes

???
These are illustrative numbers at fifteen hundred requests per second over two minutes. The canary figure is sixteen requests a second, times thirty percent, times one hundred twenty seconds. A canary turns an incident into a blip.

---

<!-- layout: statement -->
# A quick ALTER can still freeze the table
Waiting for its lock, it blocks every query that arrives after it

???
Many ALTER TABLE forms in PostgreSQL need an exclusive lock. If a slow report holds a conflicting lock, the ALTER waits, and every new query queues behind it. Always set lock_timeout so the migration gives up and retries instead.

---

<!-- layout: code -->
# Safe schema changes in PostgreSQL
```sql
SET lock_timeout = '2s';
ALTER TABLE orders ADD COLUMN customer_note text;
CREATE INDEX CONCURRENTLY idx_orders_rest ON orders (restaurant_id);
ALTER TABLE orders ADD CONSTRAINT note_nn
  CHECK (customer_note IS NOT NULL) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT note_nn;
```

???
Adding a nullable column is metadata only. CREATE INDEX CONCURRENTLY does not block writes but cannot run inside a transaction. NOT VALID then VALIDATE splits a constraint into a short lock and a scan that allows reads and writes.

---

<!-- layout: diagram -->
# Expand and contract a rename
```mermaid
flowchart LR
    A[Add new column] --> B[Write both]
    B --> C[Backfill in batches]
    C --> D[Read new]
    D --> E[Write new only]
    E --> F[Drop old column]
```
Every step works with the previous version.

???
Each box is a separate deploy. At every point the current and previous code both run against the schema, so rollback is always safe. Only the final drop is irreversible, and it runs separately, days later, with approval.

---

<!-- layout: bullets -->
# Rollback under two minutes
- Previous artifact already on every host
- Same `rollout.sh` path: drain and health-check as usual
- Two hosts per batch, no canary: about **78 s**
- Never reverse migrations; old code fits the new schema
- On-call may roll back without asking

???
A rollback that rebuilds is not a rollback. Using the same path as a deploy means it is exercised twenty times a day. Expand-only migrations mean the code can go back while the schema stays.

---

<!-- layout: quiz -->
# Why must the old process leave the load balancer before SIGTERM?
- SIGTERM is ignored by most servers
- Otherwise traffic keeps arriving at a closing port until checks notice (correct)
- Nginx cannot reload while a host is up
- It makes the migration run faster

???
With passive detection, the load balancer only learns a host is gone when requests fail. Removing the host first means no new requests reach it. Then the process finishes in-flight work and exits cleanly.

---

<!-- layout: recap -->
# Recap
- Drain before stop; ready before traffic
- Canary about 1% and compare with live baseline
- `lock_timeout`, `CONCURRENTLY` and `NOT VALID` for schema changes
- Expand and contract across deploys
- Rollback is a normal deploy of the previous artifact
- At 10×: batches, progressive delivery, immutable images

???
Zero downtime is five habits working together. Mechanics stop healthy deploys from failing requests. Canaries and fast rollback limit the damage of a bad release. Careful migrations keep the one shared component, the database, from taking everything down.
