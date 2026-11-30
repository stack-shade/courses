---
title: "Resilience and disaster recovery"
slug: "23-resilience-and-disaster-recovery"
number: 23
module: "production"
summary: "Load shedding, graceful degradation, backups, RPO and RTO, failover drills and chaos engineering."
objectives:
  - "Shed load and degrade gracefully under overload"
  - "Set RPO and RTO and design backups that restore"
  - "Plan and run a failure drill"
prerequisites: ["16-partial-failure-timeouts-and-retries", "21-reliability-slos-and-error-budgets"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Google SRE book: Handling Overload"
    url: "https://sre.google/sre-book/handling-overload/"
  - title: "Google SRE book: Addressing Cascading Failures"
    url: "https://sre.google/sre-book/addressing-cascading-failures/"
  - title: "Fail at Scale (ACM Queue)"
    url: "https://queue.acm.org/detail.cfm?id=2839461"
  - title: "Using load shedding to avoid overload (Amazon Builders' Library)"
    url: "https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/"
  - title: "PostgreSQL documentation: Continuous Archiving and Point-in-Time Recovery"
    url: "https://www.postgresql.org/docs/current/continuous-archiving.html"
  - title: "Principles of Chaos Engineering"
    url: "https://principlesofchaos.org/"
---

## Why this matters

Picture a checkout service that can process 2,000 requests per second (req/s). A flash sale sends 3,000 req/s for one minute. Nothing crashes. Every extra request simply waits in a queue.

Do the arithmetic. The queue grows by 1,000 requests every second. After 4 seconds it holds 4,000 requests, and at 2,000 req/s the newest one waits 2 seconds before a worker even looks at it. The clients have a 2-second timeout. From that moment, a first-in-first-out queue hands workers requests whose callers have already given up. The servers run at 100% CPU and produce almost no useful answers. Then the clients retry, and the incoming rate climbs above 3,000 req/s. The service is busy, healthy by every CPU graph, and useless.

Now a quieter problem. An engineer runs a cleanup script against the wrong environment and deletes 40,000 orders. Within milliseconds, both replicas in other zones delete the same orders, because copying every change is their job.

The first story is **overload**: too much work right now. The second is **disaster**: data or a whole site is lost. Both need designs made in advance, not improvised at 3 a.m.

## Mental model

Think of a busy restaurant.

- The **host at the door** watches the kitchen. When it is full, new guests hear "not right now" in five seconds instead of waiting an hour. That is **load shedding**.
- **Reservations** cap tables per party, whatever the kitchen is doing. That is **rate limiting**.
- On a packed night the kitchen serves a **short menu**. That is **graceful degradation**.
- **Insurance, a second location and fire drills** matter only when the building burns. That is **backup, disaster recovery and drills**.

```mermaid
flowchart LR
    C["Clients"] --> RL["Rate limiter: per-client quota"]
    RL --> LS["Load shedder: server capacity"]
    LS --> APP["Service"]
    APP --> DG["Degrade: drop optional features"]
    APP --> DB[("Primary database")]
    DB --> REP[("Replicas")]
    DB --> BK["Backups + log archive"]
    BK --> DR["Restore or fail over"]
```

The first three boxes decide **which work to accept** while the system is alive. The last three decide **what you can rebuild** after a loss. Notice that replicas and backups are separate boxes: they protect against different failures.

## Overload: why queues make it worse

A queue smooths short bursts. When arrivals stay above capacity, a queue cannot create capacity. It only adds waiting.

### Little's law and goodput

**Little's law** says that, in a stable system, the average number of requests in flight equals arrival rate times time in the system: `L = λ × W`. If a service handles 2,000 req/s at 50 ms each, about 100 requests are in flight. If in-flight work grows to 1,000 while throughput stays at 2,000 req/s, each request now spends about 500 ms in the system. The extra 450 ms is pure queueing.

Two measures matter here:

- **Throughput**: requests the server finishes per second.
- **Goodput**: requests finished **while the caller still wants the answer**.

Under sustained overload with a long first-in-first-out queue, throughput stays flat and goodput falls toward zero. Then health checks time out, load moves to the remaining servers, and they overload too. That chain is a **cascading failure**.

### Three things that make it worse

1. **Retries.** Every timeout returns as new requests. Without the retry budgets from lesson 16, overload multiplies itself.
2. **Unbounded queues.** Pools and brokers often default to huge queues that hide overload until memory runs out.
3. **Expensive rejection.** If a request is parsed, authenticated and half-processed before rejection, rejecting it costs almost as much as serving it.

### Bound the time, not only the length

The right queue length depends on how slow each request is, so bound **time spent waiting** instead.

- **Queue timeouts.** Each request carries its arrival time and the caller's deadline. A worker drops a request past its deadline without doing the work.
- **CoDel (Controlled Delay).** Built for routers by Nichols and Jacobson, CoDel drops when queueing delay stays above a small target for a whole interval, meaning the queue never drains. Servers borrow the idea: if the queue has not been empty recently, cut the allowed wait to a few milliseconds.
- **Adaptive LIFO.** Under overload, serve the **newest** request first, because its caller is most likely still waiting. The "Fail at Scale" paper describes using controlled delay and adaptive LIFO together in production.

> [!NOTE]
> Last-in-first-out is unfair to old requests by design. That is acceptable only under overload, when those old requests are probably dead anyway. In normal operation, keep first-in-first-out.

## Load shedding versus rate limiting

Both reject requests. They answer different questions, and a healthy system needs both.

| Question | Rate limiting | Load shedding |
|---|---|---|
| What does it protect? | Fairness between clients, and cost | The server's ability to finish work |
| Decision is based on | One client's request count against a quota | The server's current capacity signal |
| Who sets the limit? | Product or contract: "100 req/min per API key" | The system itself, from live load |
| Typical response | `429 Too Many Requests` with `Retry-After` | `503 Service Unavailable`, often with `Retry-After` |

A rate limiter alone does not save the checkout service from the flash sale. Every shopper stays under their personal quota, and the sum is still 3,000 req/s. A load shedder alone does not stop one scraper from using 40% of capacity on a quiet afternoon.

### What signal should trigger shedding?

- **Concurrency (in-flight requests).** Cheap and tied to Little's law. Cap a bit above normal, such as 120 for the service above. Adaptive limiters tune the cap from observed latency.
- **Queueing delay.** The most direct overload signal.
- **CPU utilisation.** Easy to read, but it lags, and the collapse point differs per service.

### Shed by priority

Tag each request with a **criticality** level at the edge and pass it downstream. Google's SRE book describes four levels. Three are often enough:

```mermaid
flowchart TD
    R["Incoming request"] --> Q{"Over quota for this client?"}
    Q -->|"yes"| R429["Reject 429"]
    Q -->|"no"| L{"Server over capacity?"}
    L -->|"no"| S["Serve"]
    L -->|"yes"| P{"Criticality?"}
    P -->|"sheddable: prefetch, analytics"| D1["Reject 503 first"]
    P -->|"normal: browse, search"| D2["Reject if still overloaded"]
    P -->|"critical: checkout, login"| S
```

The cheap per-client check comes first. The shedding check uses server state and drops the least important work first.

### Reject early and cheaply

A rejection should cost far less than a success. Shed in the load balancer, gateway or first middleware, before parsing bodies or calling databases. Return a small response with `Retry-After`. Measure the cost of rejecting: a service that spends heavily to reject can still fall over.

### Graceful degradation

Shedding refuses some requests. **Degradation** serves every request with less: stale cached data, no recommendations, but checkout still works.

Plan the tiers before the incident:

| Tier | Feature | Under pressure |
|---|---|---|
| 0, must work | Add to cart, checkout, login | Never degraded; capacity reserved |
| 1, important | Search, product details | Serve from cache, possibly stale up to 5 minutes |
| 2, nice to have | Recommendations, reviews, recently viewed | Turn off and show a static block |
| 3, background | Analytics events, prefetch, thumbnails regen | Drop or queue for later |

Three rules make degradation real:

- **Switch by flag, not by deploy.** Kill switches flip in seconds and get tested regularly.
- **Fail the dependency, not the page.** Wrap tier-2 calls in short timeouts and circuit breakers, and render a fallback.
- **Keep fallbacks cheap.** A fallback that queries a cold database can cause a second overload. Static or cached is safest.

## Backups, RPO and RTO

Overload ends when traffic falls. Disasters do not end on their own. Two numbers define what "recovered" means:

- **RPO, Recovery Point Objective**: the most data, measured in time, you accept losing. RPO of 5 minutes means at most the last 5 minutes of writes may be gone.
- **RTO, Recovery Time Objective**: the longest you accept being down, from the start of the incident to service restored.

Set them **per failure scenario**. Losing a disk, a zone, a region, or data by mistake need different answers.

### Replicas are not backups

A replica copies every change, including `DELETE FROM orders`. It protects against a machine or zone dying, not against bad writes or ransomware. A **backup** is a copy from the past that later mistakes cannot reach.

```anim
{
  "type": "graph",
  "title": "A bad delete meets replicas and a backup",
  "nodes": [
    { "id": "s", "label": "Cleanup script", "col": 0, "row": 1 },
    { "id": "p", "label": "Primary", "col": 2, "row": 1 },
    { "id": "b", "label": "Replica zone B", "col": 4, "row": 0 },
    { "id": "c", "label": "Replica zone C", "col": 4, "row": 2 },
    { "id": "k", "label": "Backup (past copy)", "col": 2, "row": 3 }
  ],
  "edges": [
    { "from": "s", "to": "p", "label": "DELETE" },
    { "from": "p", "to": "b", "label": "replicate" },
    { "from": "p", "to": "c", "label": "replicate" },
    { "from": "k", "to": "p", "label": "restore" }
  ],
  "frames": [
    { "active": ["p", "b", "c", "k"], "caption": "The primary, two replicas and a backup all hold the orders." },
    { "active": ["s", "p"], "edges": [["s", "p"]], "status": { "p": "deleted" }, "caption": "A script run against the wrong environment deletes 40,000 orders." },
    { "active": ["p", "b", "c"], "edges": [["p", "b"], ["p", "c"]], "status": { "p": "deleted", "b": "deleted", "c": "deleted" }, "caption": "Within milliseconds both replicas apply the same delete." },
    { "active": ["k"], "status": { "p": "deleted", "b": "deleted", "c": "deleted", "k": "intact" }, "caption": "The backup is a copy from the past, so the delete never reaches it." },
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "restored", "k": "intact" }, "caption": "Recovery comes from the backup, not from the replicas." }
  ]
}
```

Notice that the replicas copy the mistake faithfully; only the backup is out of its reach.

### Point-in-time recovery

The most useful database backup combines a periodic full copy with a continuous change log. In PostgreSQL this is a **base backup** plus an archive of the **write-ahead log (WAL)**. MySQL uses the binary log.

```mermaid
flowchart LR
    B1["Base backup 00:00"] --> W["WAL segments archived every minute"]
    W --> M["Mistake at 14:32"]
    B1 --> RS["Restore base backup"]
    RS --> RP["Replay WAL to 14:31"]
    W --> RP
    RP --> OK["Database as of 14:31"]
```

RPO depends on how often log segments reach safe storage. RTO is base backup copy time plus log replay time. More frequent base backups shorten the replay.

### Strategies compared

All ranges below are illustrative. Real numbers depend on data size, network speed and how much is automated.

| Strategy | How it works | Typical RPO | Typical RTO | Survives a bad delete? | Relative cost |
|---|---|---|---|---|---|
| Nightly snapshot | Full copy once a day | Up to 24 h | Hours, grows with size | Yes, to last night | Low |
| Snapshot + log archive (PITR) | Base backup plus continuous WAL | About 1 min | Hours: restore plus replay | Yes, to any second | Low to medium |
| Async replica | Streams changes, lags by seconds | Seconds | Minutes to promote | No | Medium |
| Sync replica | Commit waits for replica | Zero for committed writes | Seconds to minutes | No | Medium to high, adds write latency |
| Cold standby region | Backups copied to another region, servers built on demand | Minutes to hours | Hours to a day | Yes, from backups | Low |
| Warm standby region | Scaled-down copy running, async replication | Seconds to minutes | Tens of minutes | No, unless backups too | Medium |
| Hot standby or active-active | Full capacity in two or more regions | Near zero to seconds | Seconds to minutes | No, unless backups too | High, roughly double |

Read the "bad delete" column. Every strategy that fails over fast also replicates mistakes fast. Real designs combine replicas or standby regions **for site failures** with point-in-time backups **for data failures**. Lesson 26 covers multi-region designs.

## Restore testing and protecting the backups

A backup that has never been restored is a hope, not a backup. Backups fail silently: a job stopped after a credentials change, an archive missing one WAL segment, keys stored only on the dead server.

### Restore on a schedule

- **Automate a restore drill**, for example weekly, into an isolated environment, replaying logs to a target time.
- **Verify content, not exit codes.** Compare row counts and checksums for key tables, and run application queries such as "newest order is within 5 minutes of the target time".
- **Record measured RTO.** A 95-minute drill against a 60-minute target means the target is fiction.
- **Alert on backup age**, such as "WAL archive more than 5 minutes behind".

### Logical versus physical backups

A **logical** backup, such as `pg_dump` output, stores rows or SQL. It is portable across versions and good for restoring one table, but slow for large databases and has no point-in-time recovery. A **physical** backup copies database files or blocks. It restores at near disk speed and supports PITR with the log archive, but usually needs the same major version. Many teams use physical backups as the main path and logical dumps of critical tables for surgical restores.

### Keep backups out of reach

Backups face the same threats as the database: bad scripts, stolen admin credentials, ransomware.

- **3-2-1 rule**: at least 3 copies of the data, on 2 different kinds of storage, with 1 copy off-site.
- **Isolation**: a separate account with separate credentials. Production can write backups but not delete them.
- **Immutability**: object lock or write-once storage with a retention period.
- **Keys**: back up the encryption keys needed to restore, stored apart from the data.

## Drills, game days and chaos engineering

**Failover drills** test whether the whole service moves when a site fails: traffic routing, database promotion, cache warm-up, target capacity and the runbook.

```mermaid
sequenceDiagram
    participant Op as Operator
    participant LB as Global load balancer
    participant A as Region A primary
    participant B as Region B standby
    Op->>A: Block writes, record replication lag
    Op->>B: Promote standby database
    B-->>Op: Promoted, last applied position
    Op->>LB: Shift traffic to region B
    LB->>B: All requests
    Op->>Op: Check SLIs, measure RPO and RTO
```

Notice the last step. A drill produces numbers, seconds of lost writes and minutes of errors, that replace guesses in the RPO and RTO table.

### Game days

A **game day** is a planned exercise in which a team injects a realistic failure and practises the response. A useful game day has:

- A scenario and hypothesis: "losing one zone causes under 1% errors for 2 minutes".
- **Abort criteria** agreed in advance: "stop if checkout errors exceed 2% for 1 minute".
- Observers noting missing dashboards, unclear runbook steps and missing permissions.
- A write-up with action items, like a real incident review.

### Chaos engineering

**Chaos engineering** makes this continuous and scientific. The Principles of Chaos Engineering describe the method:

1. Define **steady state** as a measurable output that reflects user experience, such as successful checkouts per minute, not CPU.
2. Hypothesise that steady state continues in both a control group and an experimental group.
3. Introduce real-world events: kill instances, add latency to a dependency, fill a disk, drop a zone.
4. Try to disprove the hypothesis by comparing the groups.

The principles also say to run in production when possible, automate experiments, and **minimise the blast radius**: start with one instance or a small traffic share, keep a one-click stop, and widen gradually. It is controlled experimentation, not random breakage.

## Worked example

A shop's order database holds 2 TB and produces about 40 GB of WAL per day. The business asks for RPO 5 minutes and RTO 1 hour. All throughput figures below are illustrative assumptions for one team's hardware.

**Step 1: split by scenario.** Machine dies, zone fails, or someone deletes data by mistake.

**Step 2: machine and zone failure.** An async replica in a second zone lags under 1 second, and automated promotion takes about 2 minutes. Both targets met, but this does nothing for a bad delete.

**Step 3: bad delete, first attempt.** Nightly base backup plus WAL archived every 60 seconds.

- RPO: about 1 minute of archive delay. Target of 5 minutes met.
- Restore the base backup: 2 TB at an assumed 400 MB/s is 2,000,000 MB ÷ 400 MB/s = 5,000 s, about 83 minutes.
- Replay WAL: the worst case is just before the next nightly backup, so 40 GB. At an assumed replay rate of 20 MB/s, that is 40,000 MB ÷ 20 MB/s = 2,000 s, about 33 minutes.
- Total: about 116 minutes, not counting time to notice. Target missed.

**Step 4: improve.** Take base backups every 6 hours. Worst-case WAL drops to 10 GB, so replay takes 500 s, about 8 minutes. Total is about 91 minutes. Still too slow, because copying 2 TB dominates.

**Step 5: add a delayed replica** that applies changes 1 hour late (PostgreSQL: `recovery_min_apply_delay`). If a bad delete is noticed within that hour, the team stops replay just before the mistake and recovers in minutes.

```anim
{
  "type": "bars",
  "title": "Recovery time for a bad delete",
  "unit": "min",
  "frames": [
    { "bars": [{ "label": "RTO target", "value": 60 }, { "label": "Nightly + WAL", "value": 116 }], "highlight": ["Nightly + WAL"], "caption": "Restore 83 minutes plus replay 33 minutes gives about 116, target missed." },
    { "bars": [{ "label": "RTO target", "value": 60 }, { "label": "Nightly + WAL", "value": 116 }, { "label": "6-hourly + WAL", "value": 91 }], "highlight": ["6-hourly + WAL"], "caption": "6-hourly base backups cut replay to 8 minutes: about 91, still missed." },
    { "bars": [{ "label": "RTO target", "value": 60 }, { "label": "Nightly + WAL", "value": 116 }, { "label": "6-hourly + WAL", "value": 91 }, { "label": "Delayed replica", "value": 15 }], "highlight": ["Delayed replica"], "caption": "A 1-hour delayed replica recovers in about 15 minutes." }
  ]
}
```

Notice that copying 2 TB dominates both backup options, so only the delayed replica meets the target.

**Step 6: write down honest targets.**

| Scenario | Mechanism | RPO | RTO |
|---|---|---|---|
| Machine or zone loss | Async replica, auto-promote | Seconds | About 5 min |
| Bad delete noticed within 1 h | Delayed replica | About 1 min | About 15 min |
| Bad delete noticed later | 6-hourly base backup + WAL | About 1 min | About 2 h |

The business accepts 2 hours for the rare late case. In this illustrative story, the first weekly restore drill takes 104 minutes because WAL downloads serially. After parallelising it, the next drill takes 88 minutes, and that measured number goes into the runbook.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Rate limiting | Fairness, cost control, abuse protection | Does not protect total capacity | Public or multi-tenant APIs |
| Load shedding | Keeps goodput near capacity under overload | Some users see errors; needs priority tagging | Any service that can receive more than it can serve |
| Graceful degradation | Most users keep core features | Fallback code paths to build and test | Pages with optional dependencies |
| PITR backups | Recover to any second, cheap storage | Restore time grows with data size | Every stateful system |
| Delayed replica | Fast undo for recent mistakes | One more server; window is fixed | Large databases with tight RTO for human error |
| Hot standby region | Minutes of RTO for a region loss | About double the cost; replicates mistakes | Revenue or safety-critical systems |

Failure modes to plan for:

- **Retry storm after recovery**: every client retries at once. Use jittered backoff and keep shedding on.
- **Shedding at the wrong layer**: the gateway sheds, but batch jobs skip it and overload an internal service.
- **Undersized failover site**: a standby at 30% capacity collapses under 100% of traffic. Plan to shed and degrade during failover.
- **Split brain**: both regions accept writes because the old primary was not fenced (see lesson 19).
- **Silent backup rot**: a broken job goes unnoticed for weeks. Alert on backup age.

## Common mistakes

- **Treating replicas as backups**: replicas copy deletes and corruption within seconds. Keep point-in-time backups that later writes cannot touch.
- **Unbounded queues "for safety"**: they turn a short overload into minutes of serving dead requests. Bound queue wait time and drop expired work.
- **Rejecting expensively**: authenticating, parsing and querying before shedding leaves little capacity saved. Shed at the edge, before costly work.
- **One RPO and RTO for everything**: a zone loss and a bad migration need different mechanisms. Set targets per scenario and per data set.
- **Never restoring**: you learn the backup is broken on the worst day. Run automated restore drills and track measured RTO.
- **Backups in the same blast radius**: backups deletable by the same credentials as production fall with production. Use a separate account and object lock.
- **Chaos without a stop button**: an experiment that cannot be halted becomes an incident. Define abort criteria and start with a tiny blast radius.

## In an interview

Resilience appears at the end of most design questions: "What if traffic spikes 10×?" or "What if this region goes down?"

A strong answer:

- Separates rate limiting per client from load shedding on server capacity, and puts both at the edge.
- Names a priority scheme and says which features degrade first.
- States RPO and RTO per scenario with numbers, and picks mechanisms to match.
- Says out loud that replicas are not backups and proposes point-in-time recovery.
- Mentions restore drills and failover drills with measured results.

Likely follow-ups:

- **"Why not just autoscale?"** Autoscaling takes minutes and has limits, and databases often cannot scale quickly. Shedding protects the system during those minutes.
- **"How do you choose RTO?"** Weigh the cost of downtime against the cost of the mechanism. An hour is fine for an internal tool, not for checkout during a sale.
- **"Doesn't active-active solve DR?"** It solves site loss but replicates bad writes everywhere, so you still need backups.

## Practice

1. A search service handles 5,000 req/s at an average of 40 ms. Use Little's law to estimate in-flight requests. Where would you set a concurrency limit, and what should happen to requests above it?

> [!TIP]
> **Answer:** In-flight requests ≈ 5,000 req/s × 0.04 s = 200. Set the limit modestly above normal, for example 240 to 260, so normal bursts pass but sustained overload is caught. Requests above the limit get a fast `503` with `Retry-After` at the first layer, with sheddable traffic such as prefetch dropped before user searches.

2. A team has a synchronous replica in another zone and says their RPO is zero, so they do not need backups. What scenario breaks this claim?

> [!TIP]
> **Answer:** Any bad write: a buggy migration, a mistaken `DELETE`, application corruption or ransomware. The sync replica commits the same bad change, so its RPO for logical errors is unbounded. They need point-in-time backups stored separately and protected from deletion.

3. Design a game day to test zone failure for an API with three zones. Include the hypothesis, the injection, the abort criteria and what you will measure.

> [!TIP]
> **Answer:** Hypothesis: with one zone lost, errors fall below 1% within 2 minutes and p99 latency stays under 500 ms. Injection: block one zone's instances for 30 minutes, starting with a small traffic share if possible. Abort if errors exceed 2% for 1 minute. Measure time to detect, time to rebalance, errors and latency over time, headroom in the other zones, and unclear runbook steps.

## Recap

- Sustained overload plus long queues means servers busy with requests nobody waits for. Bound wait time, drop expired work, and consider adaptive LIFO.
- Rate limiting enforces per-client quotas. Load shedding protects server capacity. You need both.
- Shed by criticality, early and cheaply, with `429` or `503` plus `Retry-After`.
- Graceful degradation keeps core features alive by turning off optional ones through tested kill switches.
- RPO is data you can lose. RTO is time you can be down. Set both per failure scenario.
- Replicas protect against site failure. Point-in-time backups protect against bad writes. Use both.
- An untested backup is a hope. Automate restores, verify content and record measured RTO.
- Game days and chaos experiments turn assumptions into measurements, with a small blast radius and a stop button.

## Further reading

- [Google SRE book: Handling Overload](https://sre.google/sre-book/handling-overload/): per-client limits, criticality levels and client-side throttling as used at Google.
- [Google SRE book: Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/): how overload spreads and the controls that stop it, including queue management.
- [Fail at Scale (ACM Queue)](https://queue.acm.org/detail.cfm?id=2839461): one company's experience with controlled delay and adaptive LIFO queues in production.
- [Using load shedding to avoid overload (Amazon Builders' Library)](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/): goodput, cheap rejections and how to test shedding.
- [PostgreSQL: Continuous Archiving and Point-in-Time Recovery](https://www.postgresql.org/docs/current/continuous-archiving.html): the reference for base backups, WAL archiving and restoring to a target time.
- [Principles of Chaos Engineering](https://principlesofchaos.org/): the short, original statement of steady state, hypotheses and blast radius.
