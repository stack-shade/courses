---
title: "Architecture styles"
slug: "27-architecture-styles"
number: 27
module: "design-practice"
summary: "Monoliths, modular monoliths, microservices, event-driven systems, serverless and cell-based architecture."
objectives:
  - "Compare architecture styles by team and system needs"
  - "Split a monolith along sensible boundaries"
  - "Explain cell-based architecture and blast radius"
prerequisites: ["11-scaling-the-application-tier", "14-asynchronous-messaging", "25-deployment-and-evolution"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Martin Fowler and James Lewis: Microservices"
    url: "https://martinfowler.com/articles/microservices.html"
  - title: "Martin Fowler: MonolithFirst"
    url: "https://martinfowler.com/bliki/MonolithFirst.html"
  - title: "Martin Fowler: Strangler Fig Application"
    url: "https://martinfowler.com/bliki/StranglerFigApplication.html"
  - title: "AWS Well-Architected: Reducing the Scope of Impact with Cell-Based Architecture"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/reducing-scope-of-impact-with-cell-based-architecture.html"
  - title: "Melvin Conway: How Do Committees Invent?"
    url: "https://www.melconway.com/Home/Committees_Paper.html"
  - title: "Jonas et al.: Cloud Programming Simplified: A Berkeley View on Serverless Computing"
    url: "https://arxiv.org/abs/1902.03383"
---

## Why this matters

Two teams, two opposite problems.

Team one is 6 engineers building a marketplace. They read that large companies use microservices, so they start with 14 services, each with its own repository, database and pipeline. Six months in, a simple feature ("let sellers offer a discount") touches five services, needs three coordinated deploys, and fails in staging because one service still emits the old event shape. Half their time goes to plumbing.

Team two is 80 engineers on a single codebase that has grown for eight years. The test suite takes 50 minutes. Deploys happen twice a week because every deploy carries everyone's changes, and one bad change rolls back all of them. A memory leak in the reporting code takes down checkout, because both run in the same process.

Both teams chose an architecture style that did not fit their size or their system. The style you choose decides how code is grouped, which data each part owns, what deploys together, and what fails together. Getting it wrong costs months. This lesson compares the main styles honestly, shows how to split a monolith when the time comes, and explains cell-based architecture, the style that limits how much of your customer base one failure can touch.

## Mental model

An architecture style is a choice about **four boundaries**:

1. **Code boundary**: which modules can call which, and through what interface.
2. **Data boundary**: who owns each table or store, and whether others may read it directly.
3. **Deploy boundary**: what ships together.
4. **Failure boundary**: what goes down together.

```mermaid
flowchart LR
  M["Monolith"] --> MM["Modular monolith"]
  MM --> MS["Services"]
  MS --> C["Cells of services"]
```

Read the arrow as "more boundaries become real". A monolith has one deploy and one failure boundary, and its code boundaries are only conventions. A modular monolith makes code and data boundaries enforced but keeps one deploy. Microservices make all four boundaries real per service. Cells replicate the whole stack so that the failure boundary also cuts across customers. Each step buys independence and pays in network calls, operational work and harder consistency. Move right only when the pain of the shared boundary exceeds the cost of splitting it.

A second idea helps: **Conway's law**. Melvin Conway observed in 1968 that organisations design systems whose structure copies their communication structure. If three teams build a compiler, you get a three-pass compiler. Use this deliberately: service boundaries that match team boundaries let teams move independently, and boundaries that cut across teams create meetings.

## Monoliths and modular monoliths

A **monolith** is one deployable unit containing all the application's features, usually with one database. It is the right default for a new product and small team.

Gains: one build, one deploy, function calls instead of network calls, transactions across any tables, easy refactoring with an IDE, one place to debug. You can still scale it horizontally: run 20 identical copies behind a load balancer.

Costs grow with team size and age. Without enforced boundaries, any module can read any table, so coupling creeps in. Build and test times grow. A deploy carries everyone's changes. A fault in one feature (a memory leak, a runaway query) affects all features. You cannot scale one hot feature independently, though in practice this matters less than people think.

A **modular monolith** keeps one deployable but enforces internal boundaries:

- Each module has a public interface; other modules may not import its internals. Build tools or architecture tests enforce this.
- Each module owns its tables. Other modules call its interface instead of querying its tables. Separate schemas in one database make the ownership visible.
- Modules communicate through in-process calls or an in-process event bus.

This captures most of the design benefit of microservices (clear ownership, independent reasoning) without the network. It is also the best starting point for a later split, because the seams already exist. Martin Fowler's "MonolithFirst" argument is that you rarely know the right boundaries early, and moving a boundary inside one codebase is cheap while moving it between services is expensive.

## Microservices

**Microservices** are independently deployable services, each owning its data and a business capability, communicating over the network.

What you gain:

- **Independent deploys.** A team ships its service many times a day without coordinating a release train.
- **Fault isolation**, if you design for it with timeouts, circuit breakers and graceful degradation. Without those, one slow service stalls its callers and the failure spreads.
- **Independent scaling and technology choices** per service.
- **Team autonomy** that matches Conway's law.

What you pay:

- **Network calls replace function calls.** Each hop adds latency (often around 1 ms inside a data centre, more at the tail) and a new way to fail.
- **Availability multiplies down.** If a request needs five services in series and each is 99.9% available, the chain is at best 0.999^5 ≈ 99.5% available, unless calls are made optional or cached.
- **No cross-service transactions.** You need sagas, outbox patterns and idempotency (lesson 20).
- **Operational load.** Each service needs pipelines, dashboards, alerts, on-call and dependency upgrades. A platform team usually becomes necessary.
- **Distributed debugging.** You need tracing to follow a request.

```mermaid
flowchart LR
  G["API gateway"] --> O["Orders"]
  G --> P["Catalogue"]
  O --> PAY["Payments"]
  O --> INV["Inventory"]
  O --> Q["Event bus"]
  Q --> N["Notifications"]
  Q --> R["Reporting"]
```

Notice what is synchronous and what is not. Orders must call payments and inventory before it can confirm, so those are request-response calls on the critical path. Notifications and reporting only need to know an order happened, so they subscribe to events and can be down without blocking checkout. Making non-essential dependencies asynchronous is the main tool for keeping the availability product high.

> [!WARNING]
> A "distributed monolith" is the worst of both worlds: services that must be deployed together, share a database, or call each other in long synchronous chains. You pay microservice costs and get monolith coupling. If two services always change together, they are one service.

## Event-driven, serverless and cell-based styles

### Event-driven architecture

In an **event-driven** system, components announce facts ("OrderPlaced") and others react. It is not a separate alternative to services; it is a way services talk. Two coordination patterns:

- **Choreography**: each service reacts to events and emits its own. No central controller. Loosely coupled, but the end-to-end flow exists only implicitly, scattered across subscribers, which makes it hard to see and change.
- **Orchestration**: a workflow component tells each participant what to do next and tracks state. The flow is explicit and observable; the orchestrator is a component you must run reliably.

Use choreography for fan-out side effects (send email, update search index). Use orchestration for multi-step business processes with compensations, such as booking plus payment plus confirmation. Event-driven systems trade immediate consistency for decoupling: consumers see changes later, so the user interface must tolerate "processing" states.

### Serverless

**Serverless** (functions as a service plus managed backends) means you deploy functions and the platform runs, scales and bills them per invocation and duration. The Berkeley paper on serverless computing summarises the attraction (no servers to manage, scale to zero, pay per use) and the limits.

Gains: no capacity planning for spiky or low traffic, zero cost when idle, fast to build glue and event handlers. Costs:

- **Cold starts**: a new instance must initialise, adding latency from tens of milliseconds to seconds depending on runtime and package size.
- **Limits** on execution time, memory and concurrency set by the platform.
- **Cost at steady high load**: per-invocation pricing that is cheap for spiky traffic can exceed the cost of always-on servers at sustained throughput. Model it (lesson 28).
- **Downstream overload**: a function that scales to 1,000 concurrent instances can open 1,000 database connections. Use pooling proxies or queues.
- **Vendor coupling** to the platform's triggers and services.

Serverless fits event handlers, scheduled jobs, spiky APIs and early products. It is a deployment model, not a boundary model: you can build a serverless monolith or serverless microservices.

### Cell-based architecture

Microservices limit failures to a function of the system ("payments is down"). They do not limit failures to a subset of customers. A bad deploy or a poison request in the payments service hits every customer.

**Cell-based architecture** partitions the whole stack. A **cell** is a complete, independent copy of the service (application tier and its own data stores) serving a fixed subset of customers. A thin **cell router** maps each customer to a cell. Cells share nothing on the request path.

```mermaid
flowchart TD
  U["Requests"] --> CR["Cell router"]
  CR --> C1["Cell 1: app and data"]
  CR --> C2["Cell 2: app and data"]
  CR --> C3["Cell 3: app and data"]
  CP["Control plane"] -.-> CR
  CP -.-> C1
```

The **blast radius** of a failure in one cell is the share of customers in that cell. With 20 equal cells, a cell-level fault hits about 5% of customers. Deployments roll out cell by cell, so a bad change is caught while it affects one cell. A cell also has a known maximum size, so you can load-test it at that size and know it works; growth means adding cells, not scaling one ever-larger system into territory nobody has tested.

```anim
{
  "type": "bars",
  "title": "Share of customers hit by one fault",
  "unit": "% of customers",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "No cells", "value": 100 }], "highlight": ["No cells"], "caption": "A bad deploy in the shared payments service hits every customer." },
    { "bars": [{ "label": "No cells", "value": 100 }, { "label": "20 equal cells", "value": 5 }], "highlight": ["20 equal cells"], "caption": "With 20 equal cells, a cell-level fault hits about 5% of customers." }
  ]
}
```

Notice that cells shrink the blast radius without making any single component more reliable.

Design rules for cells:

- **Choose a partition key** that keeps most requests inside one cell: customer, tenant or account. Requests that span cells (admin reports, cross-tenant search) need a separate path.
- **Keep the router simple and stable.** It is shared by everyone, so it is the one component that can still take everything down. It should do a lookup and forward, and keep working from cached mappings if the control plane is unavailable.
- **Cap cell size** and add cells for growth. Plan how to migrate a customer between cells.
- **Handle noisy neighbours**: a very large tenant may need its own cell.

Costs: duplicate infrastructure per cell, under-utilisation in small cells, cross-cell features become hard, and you must build the router, placement and migration tooling.

## Splitting a monolith

When the monolith's shared deploy or failure boundary hurts, split along seams, gradually.

### Find the seams

- **Business capabilities and bounded contexts.** Domain-driven design calls a region where a model and its words stay consistent a bounded context. "Product" in the catalogue (description, images) is different from "product" in inventory (stock per warehouse). Different contexts are candidate services.
- **Data ownership.** A good seam is one where the module's tables are rarely joined with others. Map which modules read and write each table; clusters with few cross-links are seams.
- **Change coupling.** Mine version control: files that change together in the same commits belong together. If billing and invoicing always change together, keep them together.
- **Different operational needs.** A component with very different scaling, latency or reliability needs (image processing, search indexing) is a cheap first extraction.

### Extract with the strangler fig

The **strangler fig** pattern, named by Martin Fowler after a vine that grows around a tree, replaces a system piece by piece:

```mermaid
flowchart LR
  C["Clients"] --> F["Routing facade"]
  F -->|"/search"| S["New search service"]
  F -->|"everything else"| M["Monolith"]
  M -.->|"change events"| S
```

1. Put a routing facade in front of the monolith (a reverse proxy or API gateway).
2. Make the module a clean internal boundary first (modular monolith step).
3. Build the new service, fed by change events or dual reads from the monolith's data.
4. Route a small share of traffic for that capability to the new service, compare results, then move all of it.
5. Move data ownership: the service becomes the source of truth, the monolith calls it.
6. Delete the old code. The last step is the one teams skip, and it is where the payoff is.

```anim
{
  "type": "graph",
  "title": "Strangling out a search service",
  "nodes": [
    { "id": "c", "label": "Clients", "col": 0, "row": 1 },
    { "id": "f", "label": "Routing facade", "col": 1, "row": 1 },
    { "id": "m", "label": "Monolith", "col": 3, "row": 2 },
    { "id": "s", "label": "Search service", "col": 3, "row": 0 }
  ],
  "edges": [
    { "from": "c", "to": "f" },
    { "from": "f", "to": "m", "label": "everything else" },
    { "from": "f", "to": "s", "label": "/search" },
    { "from": "m", "to": "s", "label": "events, then calls" }
  ],
  "frames": [
    { "active": ["c", "f", "m"], "edges": [["c", "f"], ["f", "m"]], "muted": ["s"], "caption": "A facade sits in front of the monolith; all traffic still goes there." },
    { "active": ["m", "s"], "edges": [["m", "s"]], "status": { "s": "building" }, "caption": "The new service is built and fed by change events from the monolith." },
    { "active": ["c", "f", "m", "s"], "edges": [["c", "f"], ["f", "m"], ["f", "s"]], "status": { "s": "small share" }, "caption": "A small share of search traffic goes to the new service; results are compared." },
    { "active": ["c", "f", "s"], "edges": [["c", "f"], ["f", "s"]], "status": { "s": "all search" }, "caption": "All search traffic moves once the results match." },
    { "active": ["m", "s"], "edges": [["m", "s"]], "status": { "s": "owns data", "m": "code deleted" }, "caption": "The service owns the data, the monolith calls it, and the old code is deleted." }
  ]
}
```

Notice that traffic moves before data ownership does, and deleting the old code comes last.

Data is the hard part. Avoid having the new service read the monolith's tables directly, because that turns the schema into a shared contract that neither side can change.

## Worked example

An online learning platform runs a monolith. 40 engineers in 6 teams. Peak 3,000 req/s. Pain points: 45-minute CI, deploys twice a week, video transcoding jobs occasionally starve web requests of CPU, and a bug in the discussion forum took down course playback last quarter.

**Step 1: name the pain precisely.** Slow deploys (deploy boundary), transcoding contention and the forum outage (failure boundary). Nothing here says "we need 30 services".

**Step 2: cheap isolation first.** Move transcoding to a separate worker pool fed by a queue. It already has a natural interface ("transcode this file") and very different resource needs. This removes CPU contention without splitting any data model.

**Step 3: modularise.** Define modules: catalogue, enrolment and billing, playback, discussion, transcoding. Add architecture tests that forbid cross-module imports of internals. Give each module its own schema. Over two months, replace 120 cross-module joins with interface calls. CI is split per module so a change runs only affected tests, bringing typical CI time down (the team measures it rather than assuming).

**Step 4: extract where boundaries hurt most.** Discussion is owned by one team, changes weekly and had the outage. Extract it with a strangler facade. Playback no longer depends on it at runtime: course pages load discussion asynchronously and render without it if it is down.

**Step 5: check the availability maths.** A course page now calls playback and, optionally, discussion. Playback stays on the critical path; discussion does not. If discussion is 99.5% available, the page's core availability is unaffected, because a failed discussion call shows "comments unavailable".

```anim
{
  "type": "sequence",
  "title": "A course page while discussion is down",
  "participants": ["Browser", "Course page", "Playback", "Discussion"],
  "messages": [
    { "from": "Browser", "to": "Course page", "label": "GET course page", "caption": "A learner opens a course page." },
    { "from": "Course page", "to": "Playback", "label": "load video", "caption": "Playback is on the critical path, so the page calls it first." },
    { "from": "Playback", "to": "Course page", "label": "video ready", "caption": "Playback answers and the page can render." },
    { "from": "Course page", "to": "Browser", "label": "page with video", "caption": "The page renders without waiting for discussion." },
    { "from": "Browser", "to": "Discussion", "label": "load comments (async)", "caption": "Discussion loads asynchronously after the page." },
    { "from": "Discussion", "to": "Browser", "label": "error: service down", "caption": "Discussion is down, so the call fails." },
    { "from": "Browser", "to": "Browser", "label": "show comments unavailable", "caption": "The page shows a notice; course playback is unaffected." }
  ]
}
```

Notice that the discussion outage changes one panel of the page, not the page's availability.

**Step 6: decide on cells later.** At 3,000 req/s and one region, cells are not justified yet. Revisit when the platform signs large institutional tenants whose outages carry contractual penalties; per-tenant cells would then cap blast radius.

Result: one service extracted, one worker pool, a modular monolith for the rest. Five teams still share a deploy but with module-level tests; the team with different needs got independence.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Monolith | Simple build, deploy, debug, transactions | Coupling grows, shared deploy and failure boundary | New product, small team, unclear domain |
| Modular monolith | Enforced ownership, cheap refactor, no network | Still one deploy and one failure domain | Growing team, want clear boundaries without ops cost |
| Microservices | Independent deploy and scale, team autonomy | Network failures, no cross-service transactions, ops load | Many teams blocked by a shared deploy, stable domain boundaries |
| Event-driven | Decoupled producers and consumers, easy fan-out | Eventual consistency, implicit flows, harder debugging | Side effects and integrations that need not block the user |
| Serverless | No servers, scale to zero, pay per use | Cold starts, limits, cost at steady load, vendor coupling | Spiky or low traffic, event glue, small teams |
| Cell-based | Bounded blast radius, tested max size, safe rollouts | Duplicate infrastructure, router and migration tooling, cross-cell queries | Large customer base where a full outage is unacceptable |

Failure modes:

- **Distributed monolith**: services deployed in lockstep or sharing a database. Merge them or separate the data.
- **Synchronous call chains**: long chains multiply latency and unavailability. Make non-essential calls async or optional.
- **Retry storms across services**: every layer retries, multiplying load on the failing one. Retry at one layer with budgets.
- **Cell router as single point of failure**: keep it minimal, cached and statically stable.
- **Half-finished strangler**: old and new paths both live for years. Set a deletion date.

## Common mistakes

- **Starting with microservices for a small team:** every feature becomes a cross-service change. Start with a modular monolith and extract when a boundary hurts.
- **Splitting by technical layer (UI service, logic service, data service):** every feature then touches every service. Split by business capability.
- **Sharing a database between services:** the schema becomes an unchangeable contract. Give each service its own data and expose an API or events.
- **Using events for everything:** a request that must return an answer to a user becomes a maze of async hops. Use request-response where the caller needs the result now.
- **Ignoring serverless cost at scale:** per-invocation pricing can overtake always-on servers at steady high load. Model both before committing.
- **Building cells without a plan for cross-cell work:** reporting and admin break. Design a separate read path, such as an analytics pipeline fed by all cells.

## In an interview

Architecture style questions appear as "Would you use microservices here?" or "How would you break this up as the company grows?" A strong answer ties the style to team size, domain stability and failure requirements, not fashion. Name the four boundaries, state what is synchronous on the critical path, and mention blast radius.

Likely follow-ups:

- **"How do you keep data consistent across services?"** Each service owns its data. Use a saga for multi-step processes, the outbox pattern to publish events reliably with local transactions, and idempotent consumers.
- **"How would you limit the impact of a bad deploy?"** Canary releases within a service, plus cells so a deploy reaches one slice of customers first, plus fast automated rollback.
- **"When would you not use serverless?"** Sustained high throughput where always-on capacity is cheaper, tight latency budgets that cold starts would break, or workloads exceeding platform limits on duration or memory.

## Practice

1. A request passes through an API gateway and then four services in series. Each component is 99.95% available. What is the best-case availability of the chain? How would you raise it without making any component more reliable?

> [!TIP]
> **Answer:** Five components in series: 0.9995^5 ≈ 0.9975, about 99.75%, which is roughly 22 hours of downtime a year if failures do not overlap. Raise it by removing services from the critical path: make non-essential calls asynchronous or optional with fallbacks, cache results of read calls so a dependency outage serves slightly stale data, or merge services that are always called together.

2. A SaaS platform has 4,000 tenants. The largest 10 produce 30% of traffic. You want any single cell failure to affect under 5% of tenants and under 10% of traffic. Sketch a cell layout.

> [!TIP]
> **Answer:** Put each of the 10 largest tenants in a dedicated or small shared cell, so a failure there touches at most 3% of traffic on average (depends on the biggest tenant's share; check it is under 10%). Split the remaining 3,990 tenants, 70% of traffic, across at least 21 cells so each holds under 5% of tenants (190 tenants each) and around 3.3% of traffic. Cap cell size and add cells for growth.

3. Version control shows that the "pricing" and "promotions" modules change in the same commit 70% of the time. Product wants them split into two services owned by two teams. What do you recommend?

> [!TIP]
> **Answer:** Keep them together. High change coupling means most features would need coordinated changes and deploys across two services, a distributed monolith. Either assign both to one team as one service, or first refactor to find a cleaner seam (for example, promotions as rules evaluated by pricing through a stable interface) and only split once change coupling drops.

## Recap

- An architecture style is a choice of code, data, deploy and failure boundaries.
- Start with a monolith or modular monolith; enforce module boundaries and data ownership early.
- Microservices buy independent deploys and team autonomy and cost network failures, sagas and operations.
- Keep non-essential dependencies off the critical path; serial availability multiplies down.
- Event-driven choreography suits side effects; orchestration suits multi-step business processes.
- Serverless removes server management but brings cold starts, limits and steady-load cost.
- Cells partition customers so one failure has a bounded blast radius; keep the router minimal.
- Split a monolith along business seams with the strangler fig, moving data ownership last and deleting old code.

## Further reading

- [Microservices, by James Lewis and Martin Fowler](https://martinfowler.com/articles/microservices.html): the article that defined the term's common characteristics, including decentralised data.
- [MonolithFirst](https://martinfowler.com/bliki/MonolithFirst.html): the argument for discovering boundaries inside a monolith before splitting.
- [Strangler Fig Application](https://martinfowler.com/bliki/StranglerFigApplication.html): the incremental replacement pattern used in this lesson.
- [Reducing the Scope of Impact with Cell-Based Architecture](https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/reducing-scope-of-impact-with-cell-based-architecture.html): cell sizing, partition keys, routers and migration, from one cloud provider's guidance.
- [How Do Committees Invent?](https://www.melconway.com/Home/Committees_Paper.html): Conway's original 1968 paper behind Conway's law.
- [Cloud Programming Simplified: A Berkeley View on Serverless Computing](https://arxiv.org/abs/1902.03383): a balanced academic view of serverless strengths and limits.
