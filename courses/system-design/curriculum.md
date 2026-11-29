# Curriculum

This is the full inventory of lessons, labs, case studies, projects and checkpoints. The [roadmap](roadmap.md) explains the learning order and the outcome of each stage. [`course.json`](course.json) holds the same structure in machine-readable form.

## Lessons

| # | Lesson | Stage | Key ideas | Deck |
|---:|---|:---:|---|---|
| 01 | [What is system design?](lessons/01-what-is-system-design.md) | A | Components, boundaries, abstraction, trade-offs | [Slides](slides/01-what-is-system-design.md) |
| 02 | [Requirements and quality attributes](lessons/02-requirements-and-quality-attributes.md) | A | Functional vs non-functional, percentiles, nines, measurable NFRs | [Slides](slides/02-requirements-and-quality-attributes.md) |
| 03 | [Back-of-the-envelope estimation](lessons/03-back-of-the-envelope-estimation.md) | A | QPS, peak, storage, bandwidth, latency numbers | [Slides](slides/03-back-of-the-envelope-estimation.md) |
| 04 | [Internet fundamentals](lessons/04-internet-fundamentals.md) | A | DNS, TCP/UDP, TLS 1.3, HTTP/1.1-2-3, proxies, CDNs | [Slides](slides/04-internet-fundamentals.md) |
| 05 | [API design](lessons/05-api-design.md) | A | REST, RPC, errors, pagination, versioning, idempotency | [Slides](slides/05-api-design.md) |
| 06 | [Data models and transactions](lessons/06-data-models-and-transactions.md) | A | Relational, document, key-value; ACID; isolation anomalies | [Slides](slides/06-data-models-and-transactions.md) |
| 07 | [Storage engine internals](lessons/07-storage-engine-internals.md) | A | B-trees, LSM-trees, WAL, indexes, query plans | [Slides](slides/07-storage-engine-internals.md) |
| 08 | [Caching](lessons/08-caching.md) | B | Cache-aside, write policies, eviction, invalidation, stampedes | [Slides](slides/08-caching.md) |
| 09 | [Traffic management and load balancing](lessons/09-traffic-management-and-load-balancing.md) | B | L4/L7, algorithms, health checks, autoscaling | [Slides](slides/09-traffic-management-and-load-balancing.md) |
| 10 | [Application architecture and concurrency](lessons/10-application-architecture-and-concurrency.md) | B | Monolith vs services, statelessness, pools, Little's Law | [Slides](slides/10-application-architecture-and-concurrency.md) |
| 11 | [Asynchronous processing](lessons/11-asynchronous-processing.md) | B | Queues vs logs, delivery semantics, DLQs, idempotent consumers | [Slides](slides/11-asynchronous-processing.md) |
| 12 | [Replication and partitioning](lessons/12-replication-and-partitioning.md) | B | Leader/follower, leaderless, sharding, rebalancing | [Slides](slides/12-replication-and-partitioning.md) |
| 13 | [Search, media and object storage](lessons/13-search-media-and-object-storage.md) | B | Inverted indexes, presigned uploads, media pipelines, CDN | [Slides](slides/13-search-media-and-object-storage.md) |
| 14 | [Security fundamentals](lessons/14-security-fundamentals.md) | B | Threat modeling, OAuth/OIDC, TLS, secrets, abuse | [Slides](slides/14-security-fundamentals.md) |
| 15 | [Partial failure, timeouts and retries](lessons/15-partial-failure-timeouts-and-retries.md) | C | Timeouts, backoff, jitter, circuit breakers, deadlines | [Slides](slides/15-partial-failure-timeouts-and-retries.md) |
| 16 | [Consistency models](lessons/16-consistency-models.md) | C | Linearizability to eventual, CAP/PACELC, quorums, CRDTs | [Slides](slides/16-consistency-models.md) |
| 17 | [Consensus and coordination](lessons/17-consensus-and-coordination.md) | C | Raft, leases, fencing tokens, clocks, split-brain | [Slides](slides/17-consensus-and-coordination.md) |
| 18 | [Distributed data patterns](lessons/18-distributed-data-patterns.md) | C | Outbox, CDC, saga, CQRS, event sourcing | [Slides](slides/18-distributed-data-patterns.md) |
| 19 | [SLOs and reliability engineering](lessons/19-slos-and-reliability-engineering.md) | C | SLIs, error budgets, burn-rate alerts, incidents | [Slides](slides/19-slos-and-reliability-engineering.md) |
| 20 | [Observability](lessons/20-observability.md) | C | Logs, metrics, traces, OpenTelemetry, alerting | [Slides](slides/20-observability.md) |
| 21 | [Resilience and disaster recovery](lessons/21-resilience-and-disaster-recovery.md) | C | Bulkheads, load shedding, chaos, RPO/RTO | [Slides](slides/21-resilience-and-disaster-recovery.md) |
| 22 | [Multi-region architecture](lessons/22-multi-region-architecture.md) | C | Active-passive vs active-active, failover, residency | [Slides](slides/22-multi-region-architecture.md) |
| 23 | [Scoping open-ended problems](lessons/23-scoping-open-ended-problems.md) | D | Clarifying questions, scope, success metrics | [Slides](slides/23-scoping-open-ended-problems.md) |
| 24 | [Capacity and cost modeling](lessons/24-capacity-and-cost-modeling.md) | D | QPS to instances, overheads, cost model, sensitivity | [Slides](slides/24-capacity-and-cost-modeling.md) |
| 25 | [Comparing architectures](lessons/25-comparing-architectures.md) | D | Decision matrices, reversibility, candidate designs | [Slides](slides/25-comparing-architectures.md) |
| 26 | [Designing APIs, schemas and data flows](lessons/26-designing-apis-schemas-and-data-flows.md) | D | Access patterns, read/write paths, consistency boundaries | [Slides](slides/26-designing-apis-schemas-and-data-flows.md) |
| 27 | [Security, operations and migrations](lessons/27-security-operations-and-migrations.md) | D | Canary, blue/green, expand/contract, backfills | [Slides](slides/27-security-operations-and-migrations.md) |
| 28 | [Architecture reviews and ADRs](lessons/28-architecture-reviews-and-adrs.md) | D | Design docs, ADRs, defending decisions | [Slides](slides/28-architecture-reviews-and-adrs.md) |

## Labs

| # | Lab | After lesson |
|---:|---|---|
| 01 | [Capacity estimation](labs/01-capacity-estimation.md) | 03 |
| 02 | [Tracing a web request](labs/02-tracing-a-web-request.md) | 04 |
| 03 | [Indexes and query plans](labs/03-indexes-and-query-plans.md) | 07 |
| 04 | [Cache-aside experiment](labs/04-cache-aside-experiment.md) | 08 |
| 05 | [Load-balancing simulation](labs/05-load-balancing-simulation.md) | 09 |
| 06 | [Queue workers and retries](labs/06-queue-workers-and-retries.md) | 11 |
| 07 | [Consistent hashing](labs/07-consistent-hashing.md) | 12 |
| 08 | [Retries, backoff and jitter](labs/08-retries-backoff-and-jitter.md) | 15 |
| 09 | [Quorum simulation](labs/09-quorum-simulation.md) | 16 |
| 10 | [SLOs and error budgets](labs/10-slo-and-error-budgets.md) | 19 |
| 11 | [Failure-injection drill](labs/11-failure-injection-drill.md) | 21 |

## Case studies

| # | Case study | Main ideas |
|---:|---|---|
| 01 | [URL shortener](case-studies/01-url-shortener.md) | ID generation, read-heavy caching, redirects |
| 02 | [Pastebin](case-studies/02-pastebin.md) | Object storage, expiry, abuse |
| 03 | [Rate limiter](case-studies/03-rate-limiter.md) | Token bucket, sliding window, distributed counters |
| 04 | [Notification service](case-studies/04-notification-service.md) | Fan-out, providers, retries, preferences |
| 05 | [News feed](case-studies/05-news-feed.md) | Fan-out on write vs read, ranking, celebrities |
| 06 | [Chat and presence](case-studies/06-chat-and-presence.md) | WebSockets, ordering, presence heartbeats |
| 07 | [File storage and sync](case-studies/07-file-storage-and-sync.md) | Chunking, dedup, sync conflicts |
| 08 | [Video streaming](case-studies/08-video-streaming.md) | Transcoding ladder, adaptive bitrate, CDN |
| 09 | [Search autocomplete](case-studies/09-search-autocomplete.md) | Prefix indexes, top-k, freshness |
| 10 | [Ride-hailing](case-studies/10-ride-hailing.md) | Geospatial cells, matching, location streams |
| 11 | [Food delivery](case-studies/11-food-delivery.md) | Order state machine, dispatch, ETAs |
| 12 | [Payments and ledger](case-studies/12-payments-and-ledger.md) | Double-entry, idempotency, reconciliation |
| 13 | [Ticket booking](case-studies/13-ticket-booking.md) | Seat holds, oversell prevention, queues |
| 14 | [Metrics and log ingestion](case-studies/14-metrics-and-log-ingestion.md) | Pipelines, time series, cardinality |
| 15 | [Distributed job scheduler](case-studies/15-distributed-job-scheduler.md) | Leases, at-least-once execution, sharding |
| 16 | [Multi-tenant SaaS](case-studies/16-multi-tenant-saas.md) | Isolation models, noisy neighbours, tenant limits |

## Projects and checkpoints

| Stage | Project | Checkpoint |
|:---:|---|---|
| A | [URL shortener](projects/foundation-url-shortener/README.md) | [Checkpoint 01](assessments/checkpoint-01.md) |
| B | [Notification platform](projects/intermediate-notification-platform/README.md) | [Checkpoint 02](assessments/checkpoint-02.md) |
| C | [Multi-region chat](projects/advanced-multi-region-chat/README.md) | [Checkpoint 03](assessments/checkpoint-03.md) |
| D | [Capstone](projects/capstone/README.md) | [Checkpoint 04](assessments/checkpoint-04.md) |

## Questions every lesson answers

1. What problem does this concept solve?
2. What happens under the hood?
3. Which assumptions does it depend on?
4. What are the alternatives?
5. What fails first, and how would we know?
6. How do we test it?
7. What changes at 10× or 100× the traffic?
8. Which sources support the explanation?
