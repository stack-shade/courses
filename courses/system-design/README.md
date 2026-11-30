# System Design: From First Principles to Production

Design, estimate, explain and evolve systems that survive real traffic.

This is the companion classroom for the StackShade system design series. It takes you from "what is a load balancer?" to running a design review and writing a design document that holds up under questions. Every lesson starts from a concrete problem, builds a mental model, shows the mechanism, works through real numbers, and ends with the trade-offs and failure modes that matter in production and in interviews.

## Who this course is for

- Students and early-career developers who want to understand how real systems are built.
- Developers preparing for system design interviews.
- Engineers moving toward senior or architecture responsibilities.

You should be comfortable writing small programs in any language. Basic familiarity with HTTP and SQL helps but is not required. The labs need Python 3.10 or newer and nothing else.

By the end you will be able to:

- turn an ambiguous prompt into requirements and estimates;
- choose and justify data stores, caches, queues and partitioning;
- reason about partial failure, consistency and consensus;
- define SLOs, observability and resilience plans;
- run a design review and write a design doc with ADRs.

## How the course is organised

The course has six modules and 30 lessons, about 45 hours in total including labs and projects. Each module ends with a checkpoint. Around the lessons sit four kinds of practice:

| Type | What it is | Where |
|---|---|---|
| Lesson | A 2,500–3,500 word article, a slide deck and a short quiz | `lessons/NN-slug/` |
| Case study | A full design of a well-known kind of system, in interview order, with a slide deck | `case-studies/NN-slug/` |
| Lab | A small Python simulation that makes one concept measurable, plus "break it" experiments | `labs/NN-slug/` |
| Project | A multi-day build or design exercise with milestones and a rubric | `projects/<slug>/` |
| Checkpoint | 10–12 questions across a module plus one design prompt with a rubric | `checkpoints/` |

The [glossary](glossary.json) defines about 150 terms and names the lesson that teaches each one.

```mermaid
flowchart LR
    A["Lesson article"] --> B["Quiz"]
    B --> C["Lab"]
    C --> D["Case study"]
    D --> E["Checkpoint"]
    E --> F["Project"]
```

A typical path through one topic: read the lesson, take its quiz, run the lab that measures it, then see it used inside a complete case study. Checkpoints close each module, and projects tie several modules together.

## Modules and lessons

### Module 1: Foundations: thinking in systems

How to approach a design, pin down requirements, estimate load, and understand what happens on the wire.

| # | Lesson | What you learn |
|---|---|---|
| 1 | [What system design is and how to approach it](lessons/01-what-is-system-design/index.md) | The design loop: requirements, estimates, a first design, bottlenecks, trade-offs and iteration. |
| 2 | [Requirements and quality attributes](lessons/02-requirements-and-quality-attributes/index.md) | Turn a vague product idea into functional requirements, non-functional targets and explicit constraints. |
| 3 | [Back-of-the-envelope estimation](lessons/03-back-of-the-envelope-estimation/index.md) | Estimate QPS, peak load, storage, bandwidth and memory fast enough to guide a design. |
| 4 | [How a request travels](lessons/04-how-a-request-travels/index.md) | DNS, TCP, TLS, HTTP versions, CDNs and proxies: every hop between a click and a response. |
| 5 | [API design](lessons/05-api-design/index.md) | Design clean, evolvable APIs: REST, gRPC, GraphQL and real-time; pagination, idempotency, versioning and errors. |

Checkpoint: [`checkpoint-01`](checkpoints/checkpoint-01.json)

### Module 2: Data: storing and serving state

Data models, transactions, storage engines, replication and sharding: where most design decisions live.

| # | Lesson | What you learn |
|---|---|---|
| 6 | [Data modeling and choosing a database](lessons/06-data-modeling-and-database-choice/index.md) | Relational, document, key-value, wide-column and graph models, and how access patterns drive the choice. |
| 7 | [Transactions and isolation](lessons/07-transactions-and-isolation/index.md) | ACID, isolation levels, anomalies, MVCC and locking, with the bugs each level prevents. |
| 8 | [Storage engines and indexes](lessons/08-storage-engines-and-indexes/index.md) | B-trees, LSM-trees, write-ahead logs and secondary indexes, and how they shape read and write cost. |
| 9 | [Replication](lessons/09-replication/index.md) | Leader-follower, multi-leader and leaderless replication, replication lag and the anomalies it causes. |
| 10 | [Partitioning and sharding](lessons/10-partitioning-and-sharding/index.md) | Range and hash partitioning, consistent hashing, rebalancing, hot keys and cross-shard queries. |

Checkpoint: [`checkpoint-02`](checkpoints/checkpoint-02.json)

### Module 3: Building blocks for scale

Stateless services, load balancers, caches, queues and specialised stores: the parts every large system reuses.

| # | Lesson | What you learn |
|---|---|---|
| 11 | [Scaling the application tier](lessons/11-scaling-the-application-tier/index.md) | Stateless services, horizontal scaling, autoscaling, sessions, connection pools and concurrency models. |
| 12 | [Load balancing and traffic management](lessons/12-load-balancing-and-traffic-management/index.md) | L4 and L7 balancing, algorithms, health checks, service discovery, API gateways and rate limiting. |
| 13 | [Caching](lessons/13-caching/index.md) | Cache layers, read and write patterns, eviction, invalidation, stampedes and CDNs. |
| 14 | [Asynchronous messaging](lessons/14-asynchronous-messaging/index.md) | Queues and logs, pub/sub, delivery guarantees, ordering, backpressure and dead-letter queues. |
| 15 | [Blob storage, search and specialised stores](lessons/15-blob-storage-search-and-specialized-stores/index.md) | Object storage and media pipelines, inverted indexes, time-series, geospatial and vector stores. |

Checkpoint: [`checkpoint-03`](checkpoints/checkpoint-03.json)

### Module 4: Distributed systems

Partial failure, time, consistency, consensus and distributed transactions: what changes when one machine becomes many.

| # | Lesson | What you learn |
|---|---|---|
| 16 | [Partial failure, timeouts and retries](lessons/16-partial-failure-timeouts-and-retries/index.md) | Timeouts, retries with backoff and jitter, idempotency, circuit breakers, bulkheads and hedged requests. |
| 17 | [Time, clocks and ordering](lessons/17-time-clocks-and-ordering/index.md) | Why wall clocks lie, and how Lamport clocks, vector clocks and hybrid logical clocks order events. |
| 18 | [Consistency models and CAP](lessons/18-consistency-models-and-cap/index.md) | Linearizability, sequential, causal and eventual consistency, CAP and PACELC, without the myths. |
| 19 | [Consensus and coordination](lessons/19-consensus-and-coordination/index.md) | Raft, leader election, leases, fencing tokens, and coordination services like etcd and ZooKeeper. |
| 20 | [Distributed transactions and event pipelines](lessons/20-distributed-transactions-and-event-pipelines/index.md) | Two-phase commit, sagas, the outbox pattern, change data capture, and stream versus batch processing. |

Checkpoint: [`checkpoint-04`](checkpoints/checkpoint-04.json)

### Module 5: Running systems in production

Reliability targets, observability, resilience, security and safe change: what keeps a design alive after launch.

| # | Lesson | What you learn |
|---|---|---|
| 21 | [Reliability, SLOs and error budgets](lessons/21-reliability-slos-and-error-budgets/index.md) | SLIs, SLOs, SLAs, availability math, redundancy and error budgets. |
| 22 | [Observability](lessons/22-observability/index.md) | Metrics, logs and traces, cardinality, alerting on symptoms and burn rates, and debugging unknown failures. |
| 23 | [Resilience and disaster recovery](lessons/23-resilience-and-disaster-recovery/index.md) | Load shedding, graceful degradation, backups, RPO and RTO, failover drills and chaos engineering. |
| 24 | [Security architecture](lessons/24-security-architecture/index.md) | Authentication, authorisation, OAuth and OIDC, secrets, encryption, multi-tenancy and threat modelling. |
| 25 | [Deployment and safe evolution](lessons/25-deployment-and-evolution/index.md) | CI/CD, blue-green and canary releases, feature flags, and zero-downtime schema migrations. |

Checkpoint: [`checkpoint-05`](checkpoints/checkpoint-05.json)

### Module 6: Design at scale and practice

Multi-region systems, architecture styles, cost, and the repeatable process for running and writing up a design.

| # | Lesson | What you learn |
|---|---|---|
| 26 | [Multi-region architecture](lessons/26-multi-region-architecture/index.md) | Active-passive and active-active regions, data placement, global routing and conflict resolution. |
| 27 | [Architecture styles](lessons/27-architecture-styles/index.md) | Monoliths, modular monoliths, microservices, event-driven systems, serverless and cell-based architecture. |
| 28 | [Capacity and cost modelling](lessons/28-capacity-and-cost-modeling/index.md) | Turn estimates into fleet sizes, storage plans and a monthly cost, and find the biggest cost levers. |
| 29 | [The design review framework](lessons/29-the-design-review-framework/index.md) | A step-by-step method for interviews and real design reviews, with timing, prompts and pitfalls. |
| 30 | [Design docs and ADRs](lessons/30-design-docs-and-adrs/index.md) | Write design documents and architecture decision records that get read, reviewed and remembered. |

Checkpoint: [`checkpoint-06`](checkpoints/checkpoint-06.json)

## Case studies

| # | Case study | Level | Take it after |
|---|---|---|---|
| 01 | [Design a URL shortener](case-studies/01-url-shortener/index.md) | Beginner | Lesson 5: API design |
| 02 | [Design a rate limiter](case-studies/02-rate-limiter/index.md) | Beginner | Lesson 12: Load balancing and traffic management |
| 03 | [Design a distributed key-value store](case-studies/03-distributed-key-value-store/index.md) | Intermediate | Lesson 10: Partitioning and sharding |
| 04 | [Design a notification system](case-studies/04-notification-system/index.md) | Intermediate | Lesson 14: Asynchronous messaging |
| 05 | [Design a news feed](case-studies/05-news-feed/index.md) | Intermediate | Lesson 13: Caching |
| 06 | [Design a chat system](case-studies/06-chat-system/index.md) | Intermediate | Lesson 15: Blob storage, search and specialised stores |
| 07 | [Design search autocomplete](case-studies/07-search-autocomplete/index.md) | Intermediate | Lesson 15: Blob storage, search and specialised stores |
| 08 | [Design a web crawler](case-studies/08-web-crawler/index.md) | Intermediate | Lesson 16: Partial failure, timeouts and retries |
| 09 | [Design a video streaming platform](case-studies/09-video-streaming-platform/index.md) | Advanced | Lesson 15: Blob storage, search and specialised stores |
| 10 | [Design ride-hailing dispatch](case-studies/10-ride-hailing-dispatch/index.md) | Advanced | Lesson 19: Consensus and coordination |
| 11 | [Design a payment system](case-studies/11-payment-system/index.md) | Advanced | Lesson 20: Distributed transactions and event pipelines |
| 12 | [Design a ticket booking system](case-studies/12-ticket-booking/index.md) | Advanced | Lesson 20: Distributed transactions and event pipelines |

## Labs

| # | Lab | Take it after |
|---|---|---|
| 01 | [Build an estimation calculator](labs/01-estimation-calculator/README.md) | Lesson 3: Back-of-the-envelope estimation |
| 02 | [Cache hit ratio and stampedes](labs/02-cache-hit-ratio/README.md) | Lesson 13: Caching |
| 03 | [Load-balancing algorithms under load](labs/03-load-balancer-algorithms/README.md) | Lesson 12: Load balancing and traffic management |
| 04 | [Consistent hashing and rebalancing](labs/04-consistent-hashing/README.md) | Lesson 10: Partitioning and sharding |
| 05 | [Retries, jitter and idempotent consumers](labs/05-retries-and-idempotency/README.md) | Lesson 16: Partial failure, timeouts and retries |
| 06 | [Quorums and replication lag](labs/06-quorum-replication/README.md) | Lesson 9: Replication |
| 07 | [Raft leader election](labs/07-raft-leader-election/README.md) | Lesson 19: Consensus and coordination |
| 08 | [SLO burn-rate alerting](labs/08-slo-burn-rate/README.md) | Lesson 22: Observability |

## Projects

| Project | Level | Take it after |
|---|---|---|
| [Build a production-style URL shortener](projects/url-shortener-build/README.md) | Foundation | Lesson 10: Partitioning and sharding |
| [Design and prototype a notification platform](projects/notification-platform/README.md) | Intermediate | Lesson 20: Distributed transactions and event pipelines |
| [Design a multi-region chat service](projects/global-chat-design/README.md) | Advanced | Lesson 26: Multi-region architecture |
| [Capstone: write and defend a design document](projects/capstone-design-doc/README.md) | Capstone | Lesson 30: Design docs and ADRs |

## How to use each part

### Lessons

Each lesson follows the same order: why it matters, a mental model, two to five topic sections, a worked example, a trade-offs table, common mistakes, an interview section, practice exercises with hidden answers, a recap and further reading. Read the mental model first even if you know the topic; later sections build on it. Try each practice exercise before you open its answer. Then take the quiz in `quiz.json`; every answer has an explanation, so a wrong answer is still useful.

### Case studies

Case studies follow the order of a real design interview: problem, requirements, estimates, API, data model, high-level design, deep dives, bottlenecks, trade-offs, evolution at 10× and 100×, and a timed 45-minute walkthrough. Before reading one, give yourself 30 minutes to sketch your own design from the problem statement alone. Then compare: the differences teach more than the reading.

### Labs

Labs are short Python programs that use only the standard library and run in seconds. Each README lists exact commands with the real output they produce, then "break it" experiments that use command-line flags to show a failure mode, then questions with solution notes.

```bash
cd courses/system-design/labs/02-cache-hit-ratio
python3 cache_sim.py --help
python3 cache_sim.py --protection none --warm-start --ttl-jitter 0 --keys 2000 --capacity 2000 --db-ms 200
```

Predict the result before you run each command. Changing one flag at a time and writing down what moved is the point of the lab.

### Projects

Projects are larger: 12 to 30 hours each. Each has a brief, requirements, milestones with time estimates, deliverables and a rubric table you can use to grade yourself or a peer. The four projects grow in scope: build one service, prototype a pipeline, design a multi-region system, then write and defend a complete design document.

### Checkpoints

Take the checkpoint at the end of each module. Score the multiple-choice part, then spend 30–45 minutes on the design prompt and grade it against its rubric. If you miss several questions on one lesson, reread its mental model and worked example.

## Presenting the slides

Every lesson and case study has a `slides.md` deck written for recording or teaching live. Slides are separated by `---` lines. Each slide begins with a layout directive such as `<!-- layout: diagram -->`, and its speaker notes follow a `???` line at the end of the slide. Lesson decks have 14–20 slides and case-study decks 12–16, which fits a 10–20 minute video.

- **In the browser:** the course website renders each deck in a presenter view with the layouts applied and the notes shown to the presenter only. Open any lesson on https://stack-shade.github.io/courses/system-design/ and choose **Slides**; press `?` for the keyboard shortcuts.
- **As PowerPoint:** the site build generates a `.pptx` from each `slides.md`. Generated files are build artifacts and are not committed.
- **Without tooling:** `slides.md` is plain Markdown. You can present from any Markdown viewer and read the notes from the `???` sections.

Tips for presenting: the notes are written as what you say, so read them aloud once before recording. Diagram slides carry the explanation, so slow down on them. Quiz slides mark the right option with `(correct)`; pause before revealing it.

## Contributing and checking content

The file format is defined in [the content format](../../shared/standards/content-format.md), and `course.json` is the single source of truth for slugs, titles and order. Before submitting a change, run the validator from the repository root:

```bash
python3 scripts/validate-content.py --course system-design
```

It reports missing files as warnings and structural problems in existing files as errors.
