---
title: "What is system design?"
slug: 01-what-is-system-design
order: 1
stage: A
module: foundations
summary: "Describe any software product as a set of components, boundaries and trade-offs, and draw a context diagram that others can reason about."
level: beginner
estimatedMinutes: 40
status: draft
prerequisites: []
objectives:
  - "Explain what system design is and how it differs from code design and from choosing products"
  - "Identify the five common component types in a system: clients, services, data stores, queues and external dependencies"
  - "Draw a context diagram that shows the system boundary, its users and its external dependencies"
  - "Decompose a product into components and state at least one trade-off for each decision"
  - "Describe the understand, apply, measure, defend learning loop used in this course"
tags: [fundamentals, systems-thinking, architecture, trade-offs]
related:
  - ../projects/foundation-url-shortener/README.md
  - ../case-studies/01-url-shortener.md
slides: ../slides/01-what-is-system-design.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

Picture a two-person startup that builds a link-shortening service. Version one is a single Python process and a SQLite file on a small virtual machine. It works. Then a popular newsletter links to it, and in one afternoon traffic goes from 2 requests per second to 4,000. Pages time out. The database file is locked by writers. A short link printed in a magazine stops resolving, and nobody knows why, because nobody can see inside the process.

None of those problems is a bug in a single function. Each one is a question about the *shape* of the system: where state lives, how requests flow, what happens when one part is slow, and what the team promised its users. Answering those questions on purpose, before an outage answers them for you, is system design.

You will face these questions whether you are a student shipping a side project, a developer in an interview, or a staff engineer reviewing a migration plan. The vocabulary in this lesson is the vocabulary of every later lesson, so it is worth getting precise now.

## Mental model

Think of a city's water network. A city planner does not design faucets. The planner decides where reservoirs go, how big the main pipes are, where pumping stations sit, what happens when a pipe bursts, and how much the whole thing costs to run. Each decision is a trade-off: a bigger reservoir costs more but survives a longer drought. The planner works with *components* (reservoirs, pipes, pumps), *flows* (water moving between them), *boundaries* (what the city owns versus what the river authority owns) and *constraints* (budget, terrain, law).

A software system is the same kind of object. **System design is the practice of choosing the components of a software system, the boundaries between them and the ways data and requests flow across those boundaries, so that the system meets its functional requirements and its quality targets (latency, availability, durability, cost, security) under stated constraints.**

Three things follow from this definition:

- **It is not code design.** Class hierarchies and function signatures matter, but they live *inside* one component. System design is about the relationships *between* components, usually across a network.
- **It is not product selection.** "Use Redis and Kafka" is not a design. A design says "we need a low-latency read path that tolerates stale data for 60 seconds, so we add a cache in front of the database." Redis might implement that later.
- **It is always about trade-offs.** There is no best design, only a design that fits a set of requirements better than the alternatives. If you cannot name what you gave up, you have not finished the design.

## How it works

### Systems thinking

A *system* is a set of parts whose interactions produce behavior that no single part has on its own. The behavior people care about, such as "the page loads in 200 ms" or "no order is lost," is an *emergent* property of the whole. A fast database behind a slow network still yields a slow page.

Systems thinking means asking three questions about every part:

1. **What does it depend on?** If a dependency slows down or disappears, what happens here?
2. **What depends on it?** Who is harmed if this part fails, and how quickly?
3. **What state does it hold?** State is the hardest thing to move, copy, scale or recover. Stateless parts are cheap to replace; stateful parts are where most design effort goes.

Feedback loops matter too. A slow database makes requests wait longer, which keeps more connections open, which uses more database memory, which makes the database slower. Many outages are positive feedback loops like this one. Later lessons (15 and 21) teach timeouts, backpressure and load shedding, which are tools to break such loops.

### The five component types

Almost every design diagram you will draw uses five kinds of boxes.

| Component | What it does | Examples | Key question |
|---|---|---|---|
| **Client** | Starts requests on behalf of a user or machine | Browser, mobile app, CLI, another company's server | What network and device does it run on? |
| **Service** | Runs business logic, usually stateless | API server, worker, authentication service | Can I run N copies of it? |
| **Data store** | Holds durable or cached state | Relational DB, key-value store, object storage, cache | What happens to the data if a machine dies? |
| **Queue or stream** | Holds work or events between producers and consumers | Job queue, log-based stream | What if consumers fall behind? |
| **External dependency** | A system you call but do not control | Payment processor, email provider, maps API | What is its SLA, and what do I do when it fails? |

Connections between boxes are as important as the boxes. Each arrow should say whether the call is *synchronous* (the caller waits for an answer) or *asynchronous* (the caller hands off work and continues). Synchronous chains add their latencies and multiply their failure probabilities. If a request passes through four services that are each available 99.9% of the time, the chain is available at most `0.999^4 ≈ 0.996`, or about 99.6%.

### Boundaries

A *boundary* separates what you own and change from what you do not. Boundaries appear at several levels:

- **System boundary:** everything your team deploys, versus users and third parties.
- **Service boundary:** the API one component exposes to another. Inside, you can refactor freely; across it, you must keep a contract.
- **Trust boundary:** where data crosses from less trusted to more trusted code, such as from the public internet into your network. Input must be validated and authenticated here (lesson 14).
- **Failure boundary:** the blast radius of one failure. A good boundary means one broken part degrades a feature rather than the whole product.

Drawing boundaries well is most of the craft. A boundary in the wrong place forces two components to change together on every release, or makes one request cross the network ten times.

### Abstraction and decomposition

*Abstraction* hides detail behind an interface. Callers of a "short-link store" need `put(code, url)` and `get(code)`. They do not need to know whether it is one PostgreSQL table or a sharded key-value cluster. Good abstractions let you change the implementation later, which is how designs evolve without rewrites.

*Decomposition* splits a large problem into parts with clear responsibilities. Useful ways to split are:

- **By data ownership:** each piece of state has exactly one owner that writes it.
- **By rate of change:** things that change together stay together.
- **By load profile:** a read path that serves 10,000 requests per second has different needs from an admin path that serves 1 per minute.
- **By failure tolerance:** the path that must never lose data (payments) is isolated from the path that can drop work (analytics).

Decompose only as far as the requirements demand. A single well-structured service is often the right answer at small scale, and lesson 10 compares monoliths and services in depth.

### Context diagrams

The C4 model, created by Simon Brown, describes software at four zoom levels: **Context**, **Containers**, **Components** and **Code**. The first level, the *system context diagram*, is the most useful single picture at the start of a design. It shows one box for your system, the people who use it and the external systems it talks to. Nothing inside the box is shown yet.

```mermaid
flowchart LR
    visitor([Link visitor<br/>clicks short links])
    creator([Link creator<br/>creates and manages links])
    subgraph boundary [System boundary]
        sys[URL shortener<br/>creates codes, redirects, counts clicks]
    end
    idp[(Identity provider<br/>external OAuth login)]
    safe[(Safe-browsing API<br/>external malware check)]
    creator -- "HTTPS: create link" --> sys
    visitor -- "HTTPS: GET /code" --> sys
    sys -- "verify login token" --> idp
    sys -- "check destination URL" --> safe
```

Notice that the diagram names who calls whom and what crosses the boundary, but says nothing yet about databases or caches; that detail belongs at the container level.

At the next zoom level you open the box and draw *containers*: separately deployable or runnable units such as the API service, the database and a background worker. Each arrow gets a protocol and a direction. That container diagram is what most interviewers mean by "the high-level design."

### Trade-offs

Every design decision moves along one or more axes:

- **Latency vs. consistency:** serving from a nearby replica is fast but may be stale.
- **Availability vs. consistency:** during a network split you can keep answering (and risk divergence) or refuse (and be down).
- **Cost vs. headroom:** spare capacity absorbs spikes but costs money every hour it sits idle.
- **Simplicity vs. flexibility:** one database is easy to run; five specialized stores each fit their workload better but multiply operational work.
- **Time to build vs. time to change:** a quick hack ships today and slows every future change.

The discipline is to write the trade-off down next to the decision. Lesson 28 formalizes this as an Architecture Decision Record (ADR), but even one sentence ("We chose X over Y because Z; we accept W") is enough to start.

### The design process and the course learning loop

A repeatable design process looks like this:

```mermaid
flowchart TD
    A[Clarify requirements<br/>functional + quality targets] --> B[Estimate load<br/>QPS, storage, bandwidth]
    B --> C[Define API and data model]
    C --> D[Draw high-level design<br/>containers and flows]
    D --> E[Deep-dive bottlenecks<br/>and failure modes]
    E --> F[State trade-offs<br/>and alternatives]
    F -->|new information| A
```

The loop back from trade-offs to requirements is the point: designs improve when an estimate or failure analysis reveals that a requirement was vague or wrong.

This course teaches each topic with a matching learning loop: **Understand** (define and draw the concept), **Apply** (choose it for a scenario), **Measure** (run an experiment in a lab and observe real behavior) and **Defend** (explain the trade-offs and alternatives out loud). Lessons cover Understand and Apply; labs cover Measure; case studies, checkpoints and projects make you Defend.

## Worked example

Let us decompose the URL shortener from the opening scenario and attach numbers to each decision. These estimates are rough; lesson 3 teaches the method in detail.

**Assumptions**

- 1,000,000 new short links created per day.
- Each link is clicked 100 times on average over its life, so reads outnumber writes 100:1.
- Clicks are spread over the day but peak at 3x the average.

**Step 1: rates.** Average creates per second = `1,000,000 ÷ 86,400 s ≈ 11.6 writes/s`. Average redirects per second = `11.6 × 100 ≈ 1,157 reads/s`. Peak redirects = `1,157 × 3 ≈ 3,472 reads/s`.

**Step 2: identify components.**

| Need | Component | Why |
|---|---|---|
| Accept HTTP from browsers | Stateless API service, several copies | 3,472 reads/s at peak is more than one small process should carry with headroom |
| Store code → URL mapping durably | Data store (relational or key-value) | Losing a mapping breaks a printed link forever, so durability matters |
| Make redirects fast | Cache in front of the store | 100:1 read ratio means most reads repeat; caching avoids database load |
| Count clicks for analytics | Queue + worker | Counting must not slow the redirect; it can lag by seconds |
| Block malware links | External safe-browsing API | Only called on create, 11.6/s, so its latency does not affect redirects |

**Step 3: state trade-offs.**

- Writing click events to a queue means analytics may be up to a minute behind. Accepted, because redirect latency matters more to users than live counts.
- The cache may serve a deleted link for up to its time-to-live (say 300 s). Accepted for normal deletions; for abuse takedowns we add explicit cache invalidation.
- One relational database is enough for 11.6 writes/s. We accept a single primary as a scaling limit for now and note sharding (lesson 12) as a future step.

The result is a container-level design with five boxes, each one justified by a number or a requirement, and three written trade-offs. That is a complete first pass.

## Trade-offs and failure modes

| Approach | Works well when | Fails when | Cost |
|---|---|---|---|
| Single process + local DB | Low traffic, small team, quick iteration | One machine dies or saturates; no redundancy | Lowest |
| Stateless services + shared DB | Read-heavy web apps, moderate scale | DB becomes the bottleneck or single point of failure | Moderate |
| Many services, each with own store | Many teams, distinct load profiles | Cross-service calls multiply latency and failure; data consistency gets hard | High operational cost |
| Heavy use of async queues | Work that can lag; spiky producers | Users need an immediate answer; queues grow without bound | Moderate, plus monitoring |

Failure modes to expect in any design:

- **Single points of failure:** one component whose loss stops everything.
- **Cascading failure:** a slow dependency causes callers to pile up and fail in turn.
- **Hidden coupling:** two services share a database table, so a schema change in one breaks the other.
- **Unbounded growth:** a queue, log or table that grows forever until disk fills.

## Common mistakes

- Jumping to products ("we'll use Kafka") before stating the requirement the product meets.
- Drawing boxes without arrows, or arrows without direction and protocol.
- Ignoring the read/write ratio, which drives most early decisions.
- Splitting into many services at small scale and paying network and operational cost for no benefit.
- Forgetting external dependencies, then having no plan when the payment or email provider is down.
- Presenting a design without naming a single trade-off, which signals the alternatives were never considered.
- Treating the first design as final instead of revisiting it when estimates change.

## Try it

Pick an app you use every day, such as a music streaming app.

1. Draw its system context diagram: one box for the system, the kinds of people who use it, and at least three external systems it probably depends on (payments, content licensing, push notifications).
2. Open the box and list five containers you expect inside. For each, label it client, service, data store, queue or external dependency.
3. Write one trade-off sentence for two of them, using the form "We chose X over Y because Z; we accept W."
4. Compare your diagram with a classmate's. Where you disagree on a boundary, write down which requirement would settle the question.

Then skim the [URL shortener case study](../case-studies/01-url-shortener.md) and the [foundation project brief](../projects/foundation-url-shortener/README.md) to see the shape of the work you will do at the end of Stage A.

## Knowledge check

1. A teammate says the design for a new feature is "Next.js, PostgreSQL and Redis." Why is that not yet a system design?

<details><summary>Answer</summary>

It lists products, not decisions. A design states the requirements (for example, "redirect p99 under 50 ms, tolerate 60 s staleness"), the components that meet them, how data flows between them, and the trade-offs accepted. Products may implement the components later, but without the requirements and trade-offs nobody can judge whether they fit.

</details>

2. A request passes synchronously through three services, each 99.9% available. What is the best-case availability of the chain, and what design change would improve it?

<details><summary>Answer</summary>

`0.999^3 ≈ 0.997`, about 99.7%, assuming independent failures. Improvements include making some calls asynchronous, adding redundancy so each step is more available, caching results so a dependency outage does not block the request, or removing a hop by merging services.

</details>

3. What does a C4 system context diagram show, and what does it deliberately leave out?

<details><summary>Answer</summary>

It shows one box for the system, the people who use it and the external systems it interacts with, with labeled arrows across the boundary. It leaves out internal structure such as databases, caches and services; those belong in the container diagram.

</details>

4. Why does state deserve more design attention than stateless logic?

<details><summary>Answer</summary>

Stateless components can be replaced, restarted or copied freely because any instance can serve any request. State must be stored durably, replicated, backed up, kept consistent and migrated when schemas change. Losing or corrupting state is often unrecoverable, while losing a stateless process costs only a restart.

</details>

5. Give two good criteria for deciding where to draw a service boundary.

<details><summary>Answer</summary>

Any two of: single ownership of a piece of data; things that change together stay together; distinct load profiles (a hot read path versus a rare admin path); distinct failure tolerance (payments isolated from analytics); trust boundaries where input must be validated.

</details>

## Summary

- System design chooses components, boundaries and flows so a system meets functional requirements and quality targets under constraints.
- Most diagrams use five component types: clients, services, data stores, queues and external dependencies; arrows need direction and sync/async labels.
- Boundaries (system, service, trust, failure) and decomposition by data ownership and load profile are the core craft.
- A C4 context diagram is the best first picture; the container diagram is the usual "high-level design."
- Every decision is a trade-off; write down what you gave up.
- This course follows Understand, Apply, Measure, Defend.

## Further reading

- [The C4 model for visualising software architecture](https://c4model.com/) by Simon Brown: the primary source for context, container, component and code diagrams.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapter 1: a clear statement of reliability, scalability and maintainability as design goals.
- [Google SRE Book, chapter 3 "Embracing Risk"](https://sre.google/sre-book/embracing-risk/): explains why 100% reliability is the wrong target and frames availability as a trade-off with cost and velocity.
- Donella Meadows, *Thinking in Systems: A Primer* (Chelsea Green, 2008): general systems thinking, feedback loops and emergent behavior.
- [Michael Nygard, "Documenting Architecture Decisions" (2011)](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions): the original short proposal for ADRs.

## Next

Continue to [Lesson 02: Requirements and quality attributes](../lessons/02-requirements-and-quality-attributes.md), where you turn a vague product prompt into measurable targets. Keep the [URL shortener case study](../case-studies/01-url-shortener.md) open as a running example.
