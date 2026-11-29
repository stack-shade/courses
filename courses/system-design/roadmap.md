# Roadmap

The course has four stages. Each stage ends with a checkpoint and a project. Move on when you can pass the checkpoint without notes and explain the project's main trade-offs out loud.

```mermaid
flowchart LR
  A["Stage A<br/>Foundations<br/>Lessons 01-07"] --> B["Stage B<br/>Building blocks<br/>Lessons 08-14"]
  B --> C["Stage C<br/>Distributed systems<br/>Lessons 15-22"]
  C --> D["Stage D<br/>Architecture mastery<br/>Lessons 23-28"]
  A -.-> PA["URL shortener"]
  B -.-> PB["Notification platform"]
  C -.-> PC["Multi-region chat"]
  D -.-> PD["Capstone"]
```

Each stage builds on the one before it. The dotted lines show the project that closes each stage.

## Stage A · Foundations

**After this stage you can:** turn a vague prompt into requirements, estimate load and storage, trace a web request, design a clean API, and choose a data model with the right transactional guarantees.

- [01 · What is system design?](lessons/01-what-is-system-design.md)
- [02 · Requirements and quality attributes](lessons/02-requirements-and-quality-attributes.md)
- [03 · Back-of-the-envelope estimation](lessons/03-back-of-the-envelope-estimation.md)
- [04 · Internet fundamentals](lessons/04-internet-fundamentals.md)
- [05 · API design](lessons/05-api-design.md)
- [06 · Data models and transactions](lessons/06-data-models-and-transactions.md)
- [07 · Storage engine internals](lessons/07-storage-engine-internals.md)

Practice: [Lab 01](labs/01-capacity-estimation.md) · [Lab 02](labs/02-tracing-a-web-request.md) · [Lab 03](labs/03-indexes-and-query-plans.md) · [Project: URL shortener](projects/foundation-url-shortener/README.md) · [Checkpoint 01](assessments/checkpoint-01.md)

## Stage B · Building blocks and scaling

**After this stage you can:** place caches and load balancers deliberately, choose between sync and async work, partition and replicate data, build upload and search paths, and secure a system end to end.

- [08 · Caching](lessons/08-caching.md)
- [09 · Traffic management and load balancing](lessons/09-traffic-management-and-load-balancing.md)
- [10 · Application architecture and concurrency](lessons/10-application-architecture-and-concurrency.md)
- [11 · Asynchronous processing](lessons/11-asynchronous-processing.md)
- [12 · Replication and partitioning](lessons/12-replication-and-partitioning.md)
- [13 · Search, media and object storage](lessons/13-search-media-and-object-storage.md)
- [14 · Security fundamentals](lessons/14-security-fundamentals.md)

Practice: [Lab 04](labs/04-cache-aside-experiment.md) · [Lab 05](labs/05-load-balancing-simulation.md) · [Lab 06](labs/06-queue-workers-and-retries.md) · [Lab 07](labs/07-consistent-hashing.md) · [Project: Notification platform](projects/intermediate-notification-platform/README.md) · [Checkpoint 02](assessments/checkpoint-02.md)

## Stage C · Distributed systems and resilience

**After this stage you can:** reason about partial failure and consistency, explain consensus, keep data correct across services, set SLOs, instrument a system, and plan for regional failure.

- [15 · Partial failure, timeouts and retries](lessons/15-partial-failure-timeouts-and-retries.md)
- [16 · Consistency models](lessons/16-consistency-models.md)
- [17 · Consensus and coordination](lessons/17-consensus-and-coordination.md)
- [18 · Distributed data patterns](lessons/18-distributed-data-patterns.md)
- [19 · SLOs and reliability engineering](lessons/19-slos-and-reliability-engineering.md)
- [20 · Observability](lessons/20-observability.md)
- [21 · Resilience and disaster recovery](lessons/21-resilience-and-disaster-recovery.md)
- [22 · Multi-region architecture](lessons/22-multi-region-architecture.md)

Practice: [Lab 08](labs/08-retries-backoff-and-jitter.md) · [Lab 09](labs/09-quorum-simulation.md) · [Lab 10](labs/10-slo-and-error-budgets.md) · [Lab 11](labs/11-failure-injection-drill.md) · [Project: Multi-region chat](projects/advanced-multi-region-chat/README.md) · [Checkpoint 03](assessments/checkpoint-03.md)

## Stage D · Architecture mastery

**After this stage you can:** scope an open-ended problem, model capacity and cost, compare designs with evidence, plan migrations and operations, and defend a design in a review.

- [23 · Scoping open-ended problems](lessons/23-scoping-open-ended-problems.md)
- [24 · Capacity and cost modeling](lessons/24-capacity-and-cost-modeling.md)
- [25 · Comparing architectures](lessons/25-comparing-architectures.md)
- [26 · Designing APIs, schemas and data flows](lessons/26-designing-apis-schemas-and-data-flows.md)
- [27 · Security, operations and migrations](lessons/27-security-operations-and-migrations.md)
- [28 · Architecture reviews and ADRs](lessons/28-architecture-reviews-and-adrs.md)

Practice: [Capstone](projects/capstone/README.md) · [Checkpoint 04](assessments/checkpoint-04.md)

## Progression inside every topic

- **Understand:** define the concept and draw it.
- **Apply:** choose it for a scenario.
- **Measure:** run an experiment and observe the behaviour.
- **Defend:** explain the trade-offs and the alternatives you rejected.
