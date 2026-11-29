---
title: "Resilience and Disaster Recovery"
slug: 21-resilience-and-disaster-recovery
order: 21
stage: C
module: distributed-systems
summary: "Contain overload with bulkheads, backpressure, load shedding and degradation, test resilience with chaos experiments, and plan backups and disaster recovery against explicit RPO and RTO targets."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [15-partial-failure-timeouts-and-retries, 19-slos-and-reliability-engineering, 20-observability]
objectives:
  - "Explain bulkheads, backpressure, load shedding and graceful degradation and when each applies"
  - "Calculate bulkhead and concurrency limits with Little's law"
  - "Design a chaos experiment with a hypothesis, blast radius and abort conditions"
  - "Calculate RPO and RTO for a backup and restore plan and verify it with restore tests"
  - "Compare backup and restore, pilot light, warm standby and active-active DR strategies"
tags: [resilience, bulkhead, backpressure, load-shedding, chaos-engineering, backups, disaster-recovery, rpo, rto]
related:
  - ../labs/11-failure-injection-drill.md
  - ../case-studies/03-rate-limiter.md
  - ../case-studies/12-payments-and-ledger.md
  - ../projects/advanced-multi-region-chat/README.md
slides: ../slides/21-resilience-and-disaster-recovery.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A news site runs fine at 8,000 requests per second. A major story breaks and traffic jumps to 30,000 rps in two minutes. Every request still enters the system. Queues grow, latency climbs from 80 ms to 12 s, clients time out and retry, and the servers spend their CPU on requests whose callers have already left. Throughput, the number of *useful* responses per second, falls to almost zero at exactly the moment the most readers want the story. Rejecting 70% of requests quickly would have served 8,000 rps of real readers; accepting all of them served nearly none.

A month later a different disaster: an engineer's migration script runs against the production database instead of staging and drops the `subscriptions` table. The team has nightly backups, but nobody has restored one in a year. The restore takes 9 hours because the backup is in cold storage and has to be rehydrated first, and the newest usable backup is 20 hours old.

Resilience is about both kinds of event: staying useful under overload and partial failure, and recovering from the failures you cannot prevent, within limits you chose in advance.

## Mental model

Ships are divided into watertight compartments, **bulkheads**, so one breach floods one compartment instead of sinking the ship. A busy restaurant that is full stops seating people at the door (**load shedding**) rather than seating everyone and serving nobody; the kitchen tells the waiters to slow down when tickets pile up (**backpressure**); and when the grill breaks, it offers a shorter menu instead of closing (**graceful degradation**). And the restaurant keeps a copy of its recipes and supplier list somewhere other than the kitchen, and once a year actually cooks from that copy to be sure it works (**backups and restore tests**).

Precisely:

- **Resilience** is the ability of a system to keep providing acceptable service during faults and overload, and to return to normal afterwards.
- **Disaster recovery (DR)** is the set of plans and mechanisms for restoring service and data after a large failure: loss of a region, data corruption, deletion, ransomware.
- **RPO (recovery point objective)** is the maximum acceptable data loss, measured in time: "we may lose at most the last 5 minutes of writes".
- **RTO (recovery time objective)** is the maximum acceptable time to restore service: "we must be serving again within 1 hour".

## How it works

### Bulkheads

A **bulkhead** isolates resources so one failing dependency or tenant cannot consume everything. Examples: a separate thread pool or connection pool per downstream dependency; separate worker fleets for paid and free tiers; per-tenant concurrency limits; cell-based architecture, where the whole stack is replicated into independent cells, each serving a slice of customers.

Size bulkheads with **Little's law**: `concurrency = arrival rate × time in system`. If a dependency receives 400 rps with a p99 latency of 50 ms, steady-state concurrency is `400 × 0.05 = 20` in-flight calls. A pool of 40 gives 2× headroom. If the dependency slows to 2 s, the pool fills and further calls fail fast instead of consuming every thread in the service.

### Backpressure

**Backpressure** is a signal from a busy component to its producers to slow down. Forms include bounded queues that block or reject when full, TCP flow control, reactive streams with demand signals, Kafka consumers that simply read at their own pace, and HTTP `429` or `503` with `Retry-After`. The key rule: **every queue must be bounded**. An unbounded queue converts overload into unbounded latency and, eventually, out-of-memory crashes.

### Load shedding

**Load shedding** rejects some work early and cheaply so the remaining work completes within its deadline. Good shedding:

- Happens as early as possible (at the load balancer or the front of the request pipeline), before expensive work starts.
- Is based on a signal that tracks overload: concurrency in flight, queue wait time, CPU, or a measured latency target, rather than a fixed rps number that goes stale.
- Is **prioritised**: health checks and paid checkout requests are kept; prefetches, analytics beacons and recommendation widgets are shed first.
- Drops requests that have already waited longer than their caller's deadline, since any answer would be wasted (LIFO-style or deadline-aware queues help here).

### Graceful degradation

**Graceful degradation** serves a reduced but useful response when parts of the system are unavailable or overloaded: show cached prices with a "may be out of date" note, hide recommendations, disable search suggestions, switch a video to lower bitrate, accept orders and confirm them asynchronously. Decide degraded modes in advance, implement them behind feature flags, and test them; a degraded mode that has never run is a hope, not a plan.

### Rate limiting at the server

Client-facing rate limits (covered in the [rate limiter case study](../case-studies/03-rate-limiter.md)) protect against abuse and give fairness. Server-side **concurrency limits and adaptive limits** protect capacity. A token bucket per client (for example 100 requests per second sustained, bursts of 200) prevents one caller from starving others; an adaptive concurrency limiter (in the style of TCP congestion control) lowers the allowed in-flight count when latency rises. Return `429 Too Many Requests` with `Retry-After` so well-behaved clients back off.

```mermaid
flowchart LR
  C[Clients] --> LB["Load balancer: per-client token bucket"]
  LB --> AD{"In-flight over limit or queue wait over 100 ms?"}
  AD -->|"yes, low priority"| SH["Shed: 503 + Retry-After"]
  AD -->|no| APP[App server]
  APP --> BP1["Bulkhead: payments pool 40"]
  APP --> BP2["Bulkhead: recommendations pool 20"]
  BP2 -.->|"pool full or breaker open"| DG["Degrade: hide widget"]
```

Notice that rejection happens before the app spends work, and a slow recommendations service can only fill its own pool, never the payments pool.

### Chaos experiments

**Chaos engineering** is experimenting on a system to build confidence that it withstands turbulent conditions. A chaos experiment is a scientific test, not random breakage:

1. Define **steady state** with a measurable signal, usually an SLI (checkout success rate at least 99.5%).
2. State a **hypothesis**: "if one of three cache nodes is terminated, steady state holds".
3. Inject a real-world fault: kill instances, add 300 ms latency, drop packets, fill a disk, expire certificates, block a dependency.
4. Limit the **blast radius** (one cell, 1% of traffic, one availability zone) and set **abort conditions** (stop if the SLI drops below 99%).
5. Compare against a control group and record what you learned. Fix weaknesses, then automate the experiment so it keeps running.

Start in staging, then move to production with small blast radius during working hours with people watching. Game days, where a team rehearses a scenario together, also train the humans.

### Backups

The **3-2-1 rule**: keep at least **3** copies of data, on **2** different types of storage or media, with **1** copy off-site (another region or account). Modern variants add **1 immutable or air-gapped copy** (object lock, separate account with no delete permission) to survive ransomware or a compromised admin, and **0 errors** on verified restores.

Distinguish:

- **Replication** protects against hardware and zone failure, but it faithfully replicates mistakes: a dropped table is dropped on every replica within milliseconds.
- **Backups** are point-in-time copies that protect against deletion, corruption and bad deploys.
- **Point-in-time recovery (PITR)** combines a base backup with continuously archived transaction logs (for example PostgreSQL WAL archiving), letting you restore to any second, such as just before the bad migration ran.

**Restore testing** is the only proof that a backup works. Schedule automated restores into an isolated environment, run integrity checks (row counts, checksums, application-level queries), and measure how long it took. That measurement is your real RTO for a data-loss event.

### DR strategies

```mermaid
flowchart LR
  BR["Backup and restore: RPO hours, RTO hours to a day, cost $"] --> PL["Pilot light: RPO minutes, RTO tens of minutes to hours, cost $$"]
  PL --> WS["Warm standby: RPO seconds, RTO minutes, cost $$$"]
  WS --> AA["Active-active: RPO near zero, RTO near zero, cost $$$$"]
```

Notice that each step to the right buys lower RPO and RTO by keeping more of the system running in the recovery site all the time.

- **Backup and restore:** data backed up to another region; infrastructure defined as code and created only during a disaster. Cheapest; slowest.
- **Pilot light:** core data continuously replicated to the DR region (database replicas), but application servers are off or minimal. In a disaster, scale up compute and switch traffic.
- **Warm standby:** a scaled-down but fully functional copy runs in the DR region and can take traffic immediately; scale it up during failover.
- **Active-active (multi-site):** every region serves production traffic; losing one shifts load to the others. The subject of the next lesson.

Whatever the strategy, the failover procedure must be written as a runbook, automated where possible, and rehearsed.

## Worked example

A subscription service has a 2 TB PostgreSQL database, 3,000 writes per second at peak, and an SLO of 99.9%. The business sets RPO = 15 minutes and RTO = 2 hours for a region loss, and RPO = 5 minutes for accidental deletion.

**Option 1: nightly snapshots to another region.** Worst-case RPO is 24 hours (just before the next snapshot). Fails the 15-minute RPO.

**Option 2: daily base backup + continuous WAL archiving to another region's object storage.** WAL segments ship every 60 s or every 16 MB, whichever comes first, so RPO is about 1-2 minutes. Restore time:

- Download 2 TB at a sustained 500 MB/s: `2,000,000 MB ÷ 500 MB/s = 4,000 s ≈ 67 min`.
- Replay WAL since the base backup. WAL generated is about 3,000 writes/s × 1.5 KB = 4.5 MB/s at peak, say 200 GB per day on average. Replay at 100 MB/s worst case (a full day): `200,000 MB ÷ 100 MB/s = 2,000 s ≈ 33 min`.
- Start-up, checks and DNS or connection-string switch: about 15 min.
- Total about `67 + 33 + 15 = 115 min`. That is under 2 hours, but with only 5 minutes of margin. Taking base backups every 12 hours halves the replay and gives about 20 minutes of margin. This option is backup and restore with PITR.

**Option 3: pilot light.** An asynchronous streaming replica runs in the DR region on a smaller instance. Replication lag p99 is 2 s, so RPO for region loss is a few seconds. RTO is the time to promote the replica (about 1 min), scale the application tier from 0 to 20 instances from pre-built images (about 10 min), and switch traffic (about 5 min with a 60 s DNS TTL plus client caching): about 16 minutes. Extra cost: one replica database plus storage, roughly 30-40% of the primary database cost, and near-zero compute.

**Deletion events.** Options 2 and 3 handle region loss differently, but only option 2's PITR handles the dropped table: a replica would replay the `DROP TABLE` within 2 s. The design uses both: pilot light for region loss, PITR for corruption, each restore-tested monthly.

**Load-shedding check.** The app tier has 20 instances, each with 200 workers. Mean service time is 40 ms, so capacity is `20 × 200 ÷ 0.04 s = 100,000 rps`, theoretical. CPU saturates first at about 25,000 rps in load tests, so the adaptive limiter targets a queue wait under 50 ms and sheds anonymous traffic first when exceeded.

## Trade-offs and failure modes

| Technique | Benefit | Cost or risk |
|---|---|---|
| Bulkheads | Contain failures to one pool, tenant or cell | Unused capacity in idle compartments; tuning |
| Backpressure | Stops overload propagating as latency | Producers must handle rejection |
| Load shedding | Keeps goodput near capacity under overload | Some users see errors; priority logic to maintain |
| Graceful degradation | Useful service when parts fail | Extra code paths that rot unless tested |
| Chaos experiments | Find weaknesses before users do | Real risk if blast radius and aborts are weak |
| Backup and restore | Cheapest DR | RTO hours, RPO up to backup interval |
| Pilot light | Low RPO, moderate RTO | Replica cost; scale-up during disaster may hit capacity limits |
| Warm standby | Minutes RTO | Paying for idle-ish capacity |
| Active-active | Near-zero RTO | Highest cost, data conflicts, complex operations |

A notable failure mode: DR plans that depend on the failed region, such as a failover script stored in the region that died, or IAM and DNS control planes located there. AWS calls the goal **static stability**: the recovery path should not need to create or change things during the failure.

## Common mistakes

- Treating replication as a backup.
- Never testing restores, so the first real restore discovers the backup is broken or too slow.
- Unbounded queues and thread pools.
- Shedding load after doing the expensive work, or shedding health checks so the load balancer removes healthy hosts.
- Defining RPO and RTO without the business, or never measuring actual recovery times.
- Running chaos experiments without a hypothesis, steady-state metric or abort condition.
- Keeping the only backups in the same account, so one compromised credential deletes everything.

## Try it

Do [Lab 11: Failure-injection drill](../labs/11-failure-injection-drill.md). It runs a small Python service and lets you inject latency, errors and a dependency outage, then add a bulkhead and load shedding and compare goodput before and after.

Thought experiment: for your notification platform or the [advanced multi-region chat project](../projects/advanced-multi-region-chat/README.md), write RPO and RTO targets for three data types (messages, presence, user accounts) and pick a DR strategy for each.

## Knowledge check

1. A dependency receives 600 rps at p99 latency 80 ms. Size a bulkhead with 2× headroom.

<details><summary>Answer</summary>

Little's law: `600 × 0.08 = 48` concurrent calls. With 2× headroom, a pool of about 96.

</details>

2. Why does accepting all requests during overload often reduce useful throughput?

<details><summary>Answer</summary>

Queues grow, latency exceeds client timeouts, clients retry, and the server spends capacity on requests whose callers have already given up. Goodput collapses. Shedding early keeps latency low for the requests that are accepted.

</details>

3. Your database replicates synchronously to two zones. An engineer runs `DROP TABLE`. What protects you?

<details><summary>Answer</summary>

Not replication, which applies the drop everywhere. Only backups, ideally point-in-time recovery from a base backup and archived logs, let you restore to just before the drop.

</details>

4. State the 3-2-1 rule and one modern addition.

<details><summary>Answer</summary>

Three copies, on two different media or storage types, one off-site. Modern addition: one immutable or air-gapped copy (for example object lock in a separate account) to survive ransomware or credential compromise.

</details>

5. What distinguishes pilot light from warm standby?

<details><summary>Answer</summary>

Pilot light keeps data replicated but application compute off or minimal, so failover must scale it up (RTO tens of minutes or more). Warm standby keeps a scaled-down but fully working stack that can take traffic immediately, so RTO is minutes, at higher cost.

</details>

6. List the elements of a well-designed chaos experiment.

<details><summary>Answer</summary>

A steady-state metric, a hypothesis, a realistic injected fault, a limited blast radius, abort conditions, a control comparison, and a record of findings with follow-up fixes and eventual automation.

</details>

## Summary

- Bulkheads isolate failures; size them with Little's law.
- Bound every queue, propagate backpressure, and shed low-priority load early.
- Plan, flag and test degraded modes before you need them.
- Chaos experiments test hypotheses with limited blast radius and abort conditions.
- Replication is not backup: follow 3-2-1 plus an immutable copy, use PITR, and test restores.
- Choose DR strategy (backup and restore, pilot light, warm standby, active-active) from explicit RPO and RTO.

## Further reading

- [AWS Builders' Library: Using load shedding to avoid overload](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/) — goodput, prioritised shedding and deadline-aware queues.
- [Google SRE book, chapter 21: Handling Overload](https://sre.google/sre-book/handling-overload/) — client-side throttling, criticality and per-customer limits.
- [AWS whitepaper: Disaster Recovery of Workloads on AWS](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html) — the four DR strategies with RPO and RTO ranges.
- [AWS Builders' Library: Static stability using Availability Zones](https://aws.amazon.com/builders-library/static-stability-using-availability-zones/) — recovery that does not depend on the failing component.
- [Principles of Chaos Engineering](https://principlesofchaos.org/) — the original definition of a chaos experiment.
- [Release It!, second edition (Michael Nygard)](https://pragprog.com/titles/mnee2/release-it-second-edition/) — the book that named bulkheads and circuit breakers for software.

## Next

Continue with [Multi-region architecture](../lessons/22-multi-region-architecture.md). Practise these techniques in [Lab 11: Failure-injection drill](../labs/11-failure-injection-drill.md).
