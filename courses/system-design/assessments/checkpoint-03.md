---
title: "Checkpoint 3: Distributed systems and resilience"
slug: checkpoint-03
order: 3
stage: C
summary: "Test whether you can reason about partial failure, consistency, consensus, data patterns, SLOs, observability, disaster recovery and multi-region trade-offs."
status: draft
covers:
  - 15-partial-failure-timeouts-and-retries
  - 16-consistency-models
  - 17-consensus-and-coordination
  - 18-distributed-data-patterns
  - 19-slos-and-reliability-engineering
  - 20-observability
  - 21-resilience-and-disaster-recovery
  - 22-multi-region-architecture
lastReviewed: 2026-11-29
---

# Checkpoint 3: Distributed systems and resilience

## How to use this checkpoint

This checkpoint covers Stage C, lessons 15 to 22. Take it after [lesson 22](../lessons/22-multi-region-architecture.md) and the advanced project.

- Set aside about 70 minutes. Do the first two parts closed-book with a calculator.
- Write your answer before you open a `<details>` block.
- Spend 30 minutes on the design exercise. Focus on failure behaviour, not only the happy path.
- Use 30 days per month (43,200 minutes) for error-budget questions unless stated.
- Explanations point to the lesson to revisit.

## Multiple choice

**1.** A request passes through three layers: gateway, service and database client. Each layer makes up to 3 attempts (1 try plus 2 retries) on failure. The database is down. How many database calls can one user request cause?

- A. 3
- B. 9
- C. 27
- D. 81

<details><summary>Answer</summary>

**C.** Retries multiply across layers: 3 × 3 × 3 = 27 attempts per user request. During an outage this turns a struggling dependency into a dead one. The fixes are to retry at one layer only (usually closest to the caller that knows the operation is idempotent), use a retry budget (for example retries at most 10% of requests) and add backoff with jitter. See [lesson 15](../lessons/15-partial-failure-timeouts-and-retries.md).

</details>

**2.** A circuit breaker is in the open state. What does it do with new calls?

- A. Sends every call to the dependency with a longer timeout
- B. Fails them fast (or serves a fallback) without calling the dependency, then after a cool-down lets a few trial calls through in the half-open state
- C. Queues them until the dependency recovers
- D. Retries each call 10 times

<details><summary>Answer</summary>

**B.** An open breaker protects both the caller (no threads stuck on timeouts) and the dependency (no load while it recovers). After the cool-down, the half-open state sends a small number of probes. Success closes the breaker; failure opens it again. Unbounded queueing, as in C, just moves the overload into memory. See [lesson 15](../lessons/15-partial-failure-timeouts-and-retries.md).

</details>

**3.** Which statement best defines linearizability?

- A. All replicas eventually converge if writes stop.
- B. Each operation appears to take effect atomically at a single point between its start and its end, so once a write completes, every later read returns it or a newer value.
- C. Each client sees its own writes.
- D. Operations from one client are applied in the order that client sent them.

<details><summary>Answer</summary>

**B.** Linearizability is a real-time, single-copy illusion across all clients. A is eventual consistency. C is read-your-writes. D is a per-client ordering guarantee (often called monotonic writes or FIFO). These weaker session guarantees are cheaper and are often enough. See [lesson 16](../lessons/16-consistency-models.md).

</details>

**4.** A leaderless store has N = 3 replicas. Which read and write quorum sizes guarantee that every read quorum overlaps every write quorum?

- A. W = 1, R = 1
- B. W = 1, R = 2
- C. W = 2, R = 2
- D. W = 3, R = 0

<details><summary>Answer</summary>

**C.** Overlap requires R + W > N. With N = 3, 2 + 2 = 4 > 3, so at least one replica in any read set holds the latest acknowledged write. A and B give R + W ≤ 3, so a read can miss the write. Overlap alone is not full linearizability: concurrent writes, sloppy quorums and repair still matter. See [lesson 16](../lessons/16-consistency-models.md).

</details>

**5.** A Raft cluster has 5 nodes. How many node failures can it tolerate while still electing a leader and committing writes?

- A. 1
- B. 2
- C. 3
- D. 4

<details><summary>Answer</summary>

**B.** Raft needs a majority, which is 3 of 5 nodes. It survives 2 failures. A 4-node cluster also needs 3, so it tolerates only 1 failure, which is why clusters usually have an odd number of nodes. See [lesson 17](../lessons/17-consensus-and-coordination.md).

</details>

**6.** A worker holds a lease on a job and pauses for 40 seconds during garbage collection. The lease expires, another worker takes the job, and then the first worker wakes and writes its result. What prevents the stale write?

- A. Synchronized wall clocks
- B. A fencing token: a number that increases with each lease grant, which the storage checks and rejects if it is older than one it has already seen
- C. A longer lease
- D. Retrying the write

<details><summary>Answer</summary>

**B.** The paused worker cannot know its lease has expired, so the protected resource must enforce ordering. Fencing tokens make the storage reject token 33 after it has accepted token 34. Clocks drift and pauses are unbounded, so A and C reduce the chance without removing it. See [lesson 17](../lessons/17-consensus-and-coordination.md).

</details>

**7.** An order service writes an order to its database and then publishes an `OrderPlaced` event to a broker. Sometimes the database commit succeeds and the publish fails. Which pattern fixes this?

- A. Two-phase commit across the database and every consumer
- B. Transactional outbox: write the event to an outbox table in the same database transaction, and have a relay publish outbox rows to the broker
- C. Publish first, then write to the database
- D. Retry the publish forever in the request thread

<details><summary>Answer</summary>

**B.** The outbox makes the state change and the intent to publish atomic in one local transaction. The relay delivers at least once, so consumers must be idempotent. C has the mirror-image bug (event without order). D blocks the user and still loses the event if the process crashes. See [lesson 18](../lessons/18-distributed-data-patterns.md).

</details>

**8.** A service has an availability SLO of 99.9% over 30 days. How much full downtime does the error budget allow?

- A. 4.32 minutes
- B. 43.2 minutes
- C. 7.2 hours
- D. 8.76 hours

<details><summary>Answer</summary>

**B.** Budget = (1 − 0.999) × 43,200 min = 43.2 min per 30 days. A is 99.99%. D is 99.9% over a full year (525,600 min × 0.001 = 525.6 min ≈ 8.76 h). Request-based SLOs count failed requests instead of minutes, but the arithmetic is the same. See [lesson 19](../lessons/19-slos-and-reliability-engineering.md).

</details>

**9.** You want to find which of 12 services made one slow checkout request slow. Which signal answers this most directly?

- A. A CPU utilization dashboard
- B. A distributed trace, where each service records spans that share a propagated trace ID
- C. A daily log summary
- D. An uptime ping

<details><summary>Answer</summary>

**B.** A trace shows the call tree for one request with the duration of each span, so the slow hop stands out. Metrics tell you that latency is high in aggregate. Logs give detail for one service and become far more useful when they carry the same trace ID. Context propagation, for example the W3C `traceparent` header, is what joins the spans. See [lesson 20](../lessons/20-observability.md).

</details>

**10.** A payments database has an RPO of 5 minutes and an RTO of 1 hour. What do these mean?

- A. Backups run every 5 minutes and take 1 hour.
- B. You may lose at most 5 minutes of committed data, and service must be restored within 1 hour of the incident.
- C. The system can be down 5 minutes per hour.
- D. Replication lag must be under 1 hour.

<details><summary>Answer</summary>

**B.** RPO (recovery point objective) bounds data loss measured in time. RTO (recovery time objective) bounds time to restore service. A 5-minute RPO rules out nightly backups alone; you need continuous log shipping or replication. Both targets only count if a restore drill has proved them. See [lesson 21](../lessons/21-resilience-and-disaster-recovery.md).

</details>

## Short answer

**1.** A request-based SLO says 99.95% of requests succeed over 30 days. The service handles 10 million requests per month. How many failures does the budget allow? An incident fails 2% of requests for 3 hours at a steady 14,000 requests/hour. What fraction of the budget did it use?

<details><summary>Answer</summary>

Allowed failures = 10,000,000 × (1 − 0.9995) = 5,000 requests. Incident failures = 14,000 requests/hour × 3 h × 0.02 = 840 requests. Fraction used = 840 ÷ 5,000 = 16.8% of the monthly budget. A good answer adds what the team does with that number: a fast burn-rate alert should have paged, and the remaining 83% shapes how much risky change ships this month. See [lesson 19](../lessons/19-slos-and-reliability-engineering.md).

</details>

**2.** A user-facing API has a 1 s deadline. It calls service B, which calls service C. Explain deadline propagation and why each layer should not just set its own fixed 1 s timeout.

<details><summary>Answer</summary>

With fixed per-layer timeouts, B might wait 1 s for C after the user's request already spent 600 ms elsewhere, so B keeps working long after the user has given up. That wastes capacity exactly when the system is slow. Deadline propagation passes the remaining time budget (for example as a header or gRPC deadline) with each call. Each layer subtracts its own elapsed time and gives up early when the budget is gone, and C can refuse work that cannot finish in time. Timeouts at each hop should be shorter than the caller's, never longer. See [lesson 15](../lessons/15-partial-failure-timeouts-and-retries.md).

</details>

**3.** Describe a saga for booking a trip (flight, hotel, car). What happens when the car booking fails?

<details><summary>Answer</summary>

A saga splits one business transaction into local transactions, each with a compensating action. Steps: reserve flight, reserve hotel, reserve car, then confirm. If the car reservation fails, the saga runs compensations in reverse order: cancel the hotel reservation, then cancel the flight reservation. An orchestrator (a workflow service) or choreography (services reacting to events) drives the steps. Compensations must be idempotent and retryable. The saga gives no isolation, so other users can briefly see the reserved-then-released hotel room. Model intermediate states such as `PENDING` explicitly. See [lesson 18](../lessons/18-distributed-data-patterns.md).

</details>

**4.** Why is high cardinality a problem for metrics but not for traces or logs? Give an example.

<details><summary>Answer</summary>

A metrics system stores one time series per unique combination of label values. Adding a `user_id` label to `http_requests_total` with 5 million users and 20 endpoints can create up to 100 million series, which exhausts memory and makes queries slow and expensive. Traces and logs are per-event records, so a user ID is just a field on each event and costs storage proportional to event volume, not to combinations. Keep metric labels bounded (endpoint, status class, region) and put high-cardinality identifiers in traces and logs. See [lesson 20](../lessons/20-observability.md).

</details>

**5.** A company serves EU and US users from two regions. EU law requires EU personal data to stay in the EU. How does this constrain the multi-region design?

<details><summary>Answer</summary>

You cannot simply replicate the whole database to both regions. Partition users by home region: an EU user's personal data lives and is processed in the EU region, and its backups stay in the EU too. A global routing layer sends each user to their home region. Anything replicated globally (for example a user directory for login routing) must hold only data allowed to leave, such as an opaque ID and home region. Failover for EU users must target another EU location, not the US region. That raises cost and means some cross-region features (global search, analytics) need aggregated or anonymised data. See [lesson 22](../lessons/22-multi-region-architecture.md).

</details>

## Design exercise

**Prompt: a shopping-cart service in two regions.** An online store runs in region West and wants to add region East so that it survives a full region outage. Carts are read on every page view and updated on add, remove and quantity change. Peak traffic is 20,000 cart reads/s and 2,000 cart writes/s. Targets: cart availability 99.95% per month; RPO under 1 minute for carts; RTO under 15 minutes for a region loss. Checkout (payment) stays in a separate service and is out of scope.

In 30 minutes, produce:

1. A replication topology choice (active-passive or active-active) with the reason.
2. How you handle two concurrent updates to the same cart from different regions, if your design allows them.
3. Timeout, retry and circuit-breaker settings for calls from the web tier to the cart service.
4. SLIs and two alerts.
5. A failover runbook outline and how you will prove the RTO.

<details><summary>Answer</summary>

**Model outline.**

*Topology.* Either is defensible if justified. A strong answer picks **active-active with home-region routing**: each cart has a home region (where its user is routed), both regions serve their own users, and cart data replicates asynchronously to the other region. That keeps reads local and avoids an idle region. Async replication lag under a few seconds meets the 1-minute RPO. Active-passive is simpler and also acceptable; then the answer must explain how the passive region stays warm and how traffic shifts.

*Concurrent updates.* With home-region routing, conflicting writes are rare and only happen around failover. Model the cart as a set of line items keyed by `product_id`, each with a quantity and a version or timestamp. Merge per item rather than last-writer-wins on the whole cart, so an "add item A" in one region and "add item B" in the other both survive. Removals need tombstones so a removed item does not reappear (an observed-remove set, a type of CRDT). State that a rare duplicated or resurrected item is an acceptable cart anomaly because checkout re-validates.

*Client settings.* Cart read timeout around 100 ms against a p99 of about 30 ms. Retry once on a different instance for idempotent reads with jittered backoff. Writes use an idempotency key per client action, so they can be retried once. A circuit breaker opens after, for example, 50% failures over 20 requests in 10 s. Fallback: render the page with an "unable to load cart" placeholder, never block the whole page.

*SLIs and alerts.* SLIs: proportion of cart requests served successfully in under 200 ms; replication lag in seconds between regions. Alerts: multi-window burn rate (for example 14.4× budget burn over 1 h confirmed over 5 min) pages on-call; replication lag above 30 s for 5 minutes pages, because it threatens the 1-minute RPO.

*Failover.* Detect: region health checks and burn-rate alerts. Decide: an on-call human confirms (to avoid flapping on partial failures). Act: change global routing (DNS with a low TTL or anycast load balancer) to send all users to the survivor; confirm the survivor has capacity (pre-provision about 2× steady-state or autoscale with tested limits). Verify: SLIs recover, error rate falls. Fail back later, after replication catches up. Prove the RTO with a scheduled game day that fails a region in staging, then production at low traffic, timing each step.

```mermaid
flowchart LR
  U[Users] --> GR[Global routing]
  GR -->|home West| W[West cart service]
  GR -->|home East| E[East cart service]
  W --- WD[(West cart store)]
  E --- ED[(East cart store)]
  WD <-->|async replication, lag SLI| ED
```

Each region owns its users' carts and replicates to the other, so a region loss costs at most the replication lag of recent changes.

**Rubric (15 points).**

| Criterion | Points | Full marks look like |
|---|---|---|
| Topology | 3 | Clear choice, justified against RPO, RTO, latency and cost |
| Conflicts | 3 | Per-item merge or an explicit, justified rule; handles removals; states acceptable anomalies |
| Client resilience | 3 | Timeouts below caller budget, bounded retries, idempotent writes, breaker with fallback |
| SLIs and alerts | 3 | User-centred SLI; burn-rate alert; replication-lag alert tied to RPO |
| Failover and proof | 3 | Detect, decide, act, verify steps; capacity in survivor; drill that measures RTO |

</details>

## Scoring guide

| Part | Questions | Points each | Total |
|---|---|---|---|
| Multiple choice | 10 | 1 | 10 |
| Short answer | 5 | 3 | 15 |
| Design exercise | 1 | 15 | 15 |
| **Total** | | | **40** |

Short answers: 3 points for correct numbers or mechanism and a clear consequence, 2 for correct but incomplete, 1 for a partly correct idea, 0 otherwise.

- **34 to 40:** ready for Stage D. Start [lesson 23](../lessons/23-scoping-open-ended-problems.md).
- **26 to 33:** pass. Review the lessons linked from missed questions, especially any consistency or SLO errors.
- **Below 26:** revisit [lesson 15](../lessons/15-partial-failure-timeouts-and-retries.md), [lesson 16](../lessons/16-consistency-models.md) and [lesson 19](../lessons/19-slos-and-reliability-engineering.md), then retake.
