---
title: "What system design is and how to approach it"
slug: "01-what-is-system-design"
number: 1
module: "foundations"
summary: "The design loop: requirements, estimates, a first design, bottlenecks, trade-offs and iteration."
objectives:
  - "Explain what system design is and why trade-offs are its core skill"
  - "Use the design loop to structure any problem"
  - "Read a simple architecture diagram and name each component's job"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "AWS Well-Architected Framework"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html"
  - title: "Google SRE book, Chapter 3: Embracing Risk"
    url: "https://sre.google/sre-book/embracing-risk/"
  - title: "Jeff Dean, Designs, Lessons and Advice from Building Large Distributed Systems (LADIS 2009)"
    url: "https://www.cs.cornell.edu/projects/ladis2009/talks/dean-keynote-ladis2009.pdf"
  - title: "Martin Fowler, Who Needs an Architect? (IEEE Software, 2003)"
    url: "https://martinfowler.com/ieeeSoftware/whoNeedsArchitect.pdf"
  - title: "The Twelve-Factor App"
    url: "https://12factor.net/"
---

## Why this matters

Imagine you build a recipe-sharing site over a weekend. One server runs the web app and a database. Photos sit on the same disk. With 200 friends using it, every page loads in about 100 ms and nothing ever breaks.

Then a cooking channel links to it. Traffic goes from roughly 2 requests per second to roughly 2,000 requests per second within an hour. These figures are illustrative, but the shape is common. Here is what happens next:

- The database runs out of connections, so requests wait and then time out.
- Photos fill the network link. A 1 Gbit/s link moves about 125 MB/s; 2,000 requests per second for 500 KB photos needs about 1,000 MB/s, eight times that.
- When the one server restarts, the whole site is down.

None of these is a bug in your code. The failure is in the **shape** of the system: what runs where, what talks to what, what happens when a part is slow or gone, and what growth costs.

That shape is what system design is about. **System design** is choosing the components of a system, how they connect and how data flows between them, so the system meets its requirements for features, load, speed, reliability and cost. It also means explaining those choices so others can check them.

The core skill is not memorising architectures. It is making **trade-offs** on purpose. A cache makes reads faster and adds a way to serve stale data. A second database copy improves availability and raises the question of which copy is right. This course teaches you to see those trade-offs, put numbers on them, and choose.

## Mental model

Think of system design as a loop, not a diagram. A diagram is a snapshot; the loop is how you reach a good one and change it when the world changes.

```mermaid
flowchart LR
    R["1. Clarify requirements"] --> E["2. Estimate load"]
    E --> D["3. Sketch a first design"]
    D --> B["4. Find bottlenecks"]
    B --> T["5. Weigh trade-offs"]
    T --> I["6. Iterate"]
    I --> R
```

Notice two things. The loop starts with requirements, not boxes: you cannot judge a design until you know what it must do and how well. And step 6 points back to step 1, because fixing a bottleneck often changes your assumptions.

A building architect works the same way. They do not start by picking bricks. They ask who will use the building, for what, on what budget, then sketch, test and revise. Software adds one twist: traffic can grow 100 times in a year, so the plan must say how it will grow.

Every lesson, case study and project in this course uses this loop. The case-study headings "Requirements", "Estimates", "High-level design", "Bottlenecks" and "Trade-offs" are its steps.

## The building blocks of a system

Most web-scale systems are built from a small set of reusable parts. You will study each one in depth later. For now, learn what job each one does, so you can read any architecture diagram.

```mermaid
flowchart LR
    U["Client"] --> DNS["DNS"]
    U --> CDN["CDN edge"]
    CDN --> LB["Load balancer"]
    LB --> A1["App server"]
    LB --> A2["App server"]
    A1 --> C["Cache"]
    A1 --> DB[("Database")]
    A2 --> Q["Queue"]
    Q --> W["Worker"]
    W --> OS["Object storage"]
```

Read it left to right. A client finds the service through DNS and reaches the nearest CDN edge. Requests the edge cannot answer go to a load balancer, which spreads them across identical app servers. App servers read hot data from a cache, durable data from a database, and push slow work onto a queue for workers.

```anim
{
  "type": "graph",
  "title": "One request through the building blocks",
  "nodes": [
    { "id": "c", "label": "Client", "col": 0, "row": 1 },
    { "id": "dns", "label": "DNS", "col": 1, "row": 0 },
    { "id": "cdn", "label": "CDN edge", "col": 1, "row": 1 },
    { "id": "lb", "label": "Load balancer", "col": 2, "row": 1 },
    { "id": "app", "label": "App server", "col": 3, "row": 1 },
    { "id": "cache", "label": "Cache", "col": 4, "row": 0 },
    { "id": "db", "label": "Database", "col": 4, "row": 1 },
    { "id": "q", "label": "Queue", "col": 4, "row": 2 },
    { "id": "w", "label": "Worker", "col": 5, "row": 2 },
    { "id": "os", "label": "Object storage", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "c", "to": "dns", "label": "lookup" },
    { "from": "c", "to": "cdn" },
    { "from": "cdn", "to": "lb", "label": "miss" },
    { "from": "lb", "to": "app" },
    { "from": "app", "to": "cache", "label": "get" },
    { "from": "app", "to": "db", "label": "query" },
    { "from": "app", "to": "q", "label": "enqueue" },
    { "from": "q", "to": "w" },
    { "from": "w", "to": "os", "label": "write" }
  ],
  "frames": [
    { "active": ["c", "dns"], "edges": [["c", "dns"]], "caption": "The client asks DNS for the service's IP addresses." },
    { "active": ["c", "cdn"], "edges": [["c", "cdn"]], "status": { "cdn": "miss" }, "caption": "The nearest CDN edge cannot answer this request." },
    { "active": ["cdn", "lb", "app"], "edges": [["cdn", "lb"], ["lb", "app"]], "caption": "The load balancer passes it to a healthy app server." },
    { "active": ["app", "cache"], "edges": [["app", "cache"]], "status": { "cache": "miss" }, "caption": "The app checks the cache for hot data first." },
    { "active": ["app", "db"], "edges": [["app", "db"]], "caption": "On a miss it reads the durable copy from the database." },
    { "active": ["app", "q"], "edges": [["app", "q"]], "caption": "Slow work, such as resizing a photo, goes onto the queue." },
    { "active": ["q", "w", "os"], "edges": [["q", "w"], ["w", "os"]], "status": { "os": "stored" }, "caption": "A worker takes the job and writes the file to object storage." }
  ]
}
```

Notice that the request touches stateless boxes on the way in, and every box it reads from or writes to at the end holds state.

| Component | Its job | Typical question it raises |
|---|---|---|
| Client | Shows the UI and sends requests (browser, mobile app, another service) | What can the client retry or cache itself? |
| DNS | Turns a name like `api.example.com` into IP addresses | How fast can we move traffic if an address fails? |
| CDN edge | Serves cached content from servers close to users | Which responses are safe to cache, and for how long? |
| Load balancer | Spreads requests across servers and skips unhealthy ones | How does it know a server is unhealthy? |
| App server | Runs the business logic; ideally holds no user state | Can we add or remove servers at any time? |
| Cache | Keeps hot data in memory for fast reads | What happens when cached data is out of date? |
| Database | Stores the durable source of truth | How much data, how many writes, what consistency? |
| Queue | Holds work to be done later, smoothing bursts | What if a message is processed twice? |
| Worker | Does background jobs from the queue | How do we know a job failed? |
| Object storage | Stores large files such as photos and videos | How are files served to millions of users? |

> [!NOTE]
> A box in a diagram is a *role*, not a product. "Cache" might be an in-process map, a cache cluster, or a CDN. Name the role first, then choose a product that fills it.

### State is the hard part

Look at the table again. Some components hold **state**: data that must survive between requests. The database, cache, queue and object storage hold state. The load balancer and the app servers ideally do not.

Stateless parts are easy to scale: if an app server holds nothing you need, run ten copies and kill any of them. Stateful parts are hard, because copies must agree on the data, and agreement costs time and money. Modules 2 and 4 are mostly about state for this reason.

A good first habit: circle every box that holds state, and ask how it is copied, how it is split and what happens when it fails.

## Trade-offs are the job

Every design decision moves you along a few common axes. You cannot max out all of them at once, so you choose based on the requirements.

| Axis | Pulling one way | Pulling the other way |
|---|---|---|
| Latency vs consistency | Answer from a nearby copy, fast | Check the authoritative copy, always correct |
| Availability vs consistency | Keep serving during a network split | Refuse requests rather than risk wrong answers |
| Cost vs reliability | One copy in one zone, cheap | Three copies across zones, more resilient |
| Simplicity vs scale | One database, one service, easy to reason about | Many shards and services, handles more load |
| Speed of change vs safety | Ship straight to everyone | Canary releases and reviews, slower but safer |

A worked trade-off: suppose one server is down about 8.76 hours a year (illustrative), which is 99.9% availability (0.1% of 8,760 hours). With two servers that can each carry all traffic, the service is down only when both are. If failures were independent, that is 0.1% × 0.1% = 0.0001% of the time. Real failures are correlated (same bug, same power, same deploy), so the gain is smaller, and you now pay for a second server and a load balancer that can itself fail. Lesson 21 does this math properly.

The SRE book makes the same point from the other side: 100% is the wrong target, because each extra "nine" costs far more than the last and users stop noticing. Find the level that is good enough and stop there.

> [!IMPORTANT]
> "It depends" is the start of a good answer, never the end. Say what it depends on, pick an option for the stated requirements, and say what would make you change your mind.

## The design loop in detail

Each step of the loop has a clear output. If you finish a step without that output, you are not done with it.

```mermaid
flowchart TD
    R["Requirements"] -->|"features, targets, constraints"| E["Estimates"]
    E -->|"QPS, storage, bandwidth"| D["First design"]
    D -->|"boxes and data flow"| B["Bottlenecks"]
    B -->|"what breaks first"| T["Trade-offs"]
    T -->|"chosen option and why"| I["Iterate"]
```

The labels on the arrows are the outputs that each step hands to the next.

**1. Clarify requirements.** List what the system must do (functional, such as "users can upload a recipe with photos") and how well (non-functional, such as "the recipe page loads in under 300 ms at the 99th percentile"). Add constraints: budget, team, regions, existing systems. Lesson 02 covers this.

**2. Estimate load.** Turn requirements into numbers: average and peak requests per second, storage per year, bandwidth, memory. Rough is fine; you need to know one server or a thousand. Lesson 03 covers this.

**3. Sketch a first design.** Draw the simplest design that meets the functional requirements, showing the main request path and where data lives. Lessons 04 and 05 cover the request path and the API.

**4. Find bottlenecks.** Walk the numbers through the design. What hits its limit first? Often the database write rate, one network link, a hot key or a slow external call.

**5. Weigh trade-offs.** For the worst bottleneck, list two or three options with gains and costs. Pick one for the stated requirements and say why.

**6. Iterate.** Apply the change and check again. Did it create a new bottleneck or break a requirement? Repeat until the design meets its targets with headroom.

In a 45-minute interview the loop runs once fully, then two or three times on deep dives. In a real project it continues after launch, when real traffic replaces your estimates.

## How this course is organised

The course follows the order in which you need the ideas, from the first sketch to running a system in production. It has six modules.

| Module | Lessons | What you learn |
|---|---|---|
| 1. Foundations | 01–05 | The design loop, requirements, estimation, the request path, API design |
| 2. Data | 06–10 | Data models, transactions, storage engines, replication, sharding |
| 3. Building blocks | 11–15 | Stateless services, load balancing, caching, messaging, specialised stores |
| 4. Distributed systems | 16–20 | Partial failure, clocks, consistency, consensus, distributed transactions |
| 5. Production | 21–25 | SLOs, observability, resilience, security, safe deployment |
| 6. Design practice | 26–30 | Multi-region design, architecture styles, cost, design reviews, design docs |

Each part of the course has a different job:

- **Lessons** (30) teach one idea each, with an article, a slide deck and a quiz. Articles share one order: problem, mental model, mechanism, worked example, trade-offs, mistakes, interview tips, practice.
- **Checkpoints** close each module with a longer quiz and a design prompt with a rubric.
- **Case studies** (12, from a URL shortener to a payment system) run the whole loop on one problem, placed after the lessons they need. The URL shortener follows this module.
- **Labs** (8) are small standard-library Python programs that show a mechanism behaving: estimation, cache hit ratios, consistent hashing, retries, quorums, Raft elections, burn-rate alerts.
- **Projects** (4) are longer pieces you build or write, ending with a capstone design document you defend.

Short on time before interviews? Do Module 1, then lessons 09–14, 16, 18 and 29, plus case studies. Already run production systems? Skim Module 1 and focus on Modules 4 and 5.

## Worked example

Let us run the loop once on the recipe-sharing site from the start of this lesson. All numbers are illustrative assumptions, stated so you can change them.

**Step 1: Requirements.**

- Functional: users can post a recipe with up to 5 photos; anyone can view a recipe; users can search by title.
- Non-functional: recipe pages load in under 300 ms at the 99th percentile for users in one country; the site is available 99.9% of the time (about 8.8 hours of downtime a year); a posted recipe is never lost.
- Constraints: a team of two engineers; a small monthly budget.

**Step 2: Estimates.**

- Assume 1,000,000 daily active users, each viewing 10 recipe pages a day. That is 10,000,000 views per day.
- A day has 86,400 seconds. 10,000,000 / 86,400 ≈ 116 views per second on average.
- Assume peak traffic is 3 times the average: about 350 views per second.
- Assume 1% of users post one recipe a day: 10,000 new recipes per day, about 0.12 writes per second. Reads outnumber writes by roughly 1,000 to 1.
- Each recipe has 5 photos at 500 KB each, so 2.5 MB per recipe. 10,000 × 2.5 MB = 25 GB of photos per day, about 9 TB per year.
- Each page view loads, say, 3 photos: 350 × 3 × 500 KB ≈ 525 MB/s at peak, which is about 4.2 Gbit/s.

```anim
{
  "type": "table",
  "title": "Estimating the recipe site, one line at a time",
  "columns": ["quantity", "calculation", "result"],
  "frames": [
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"]], "highlight": [[0, 2]], "caption": "One million users viewing 10 pages each gives 10 million views a day." },
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"], ["average views/s", "10,000,000 / 86,400", "≈ 116"]], "highlight": [[1, 2]], "caption": "Divide by 86,400 seconds: about 116 views per second." },
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"], ["average views/s", "10,000,000 / 86,400", "≈ 116"], ["peak views/s", "116 × 3", "≈ 350"]], "highlight": [[2, 2]], "caption": "A 3× peak factor gives about 350 views per second." },
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"], ["average views/s", "10,000,000 / 86,400", "≈ 116"], ["peak views/s", "116 × 3", "≈ 350"], ["writes/s", "10,000 / 86,400", "≈ 0.12"]], "highlight": [[3, 2]], "caption": "Ten thousand posts a day is only 0.12 writes per second." },
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"], ["average views/s", "10,000,000 / 86,400", "≈ 116"], ["peak views/s", "116 × 3", "≈ 350"], ["writes/s", "10,000 / 86,400", "≈ 0.12"], ["photos per day", "10,000 × 2.5 MB", "25 GB"]], "highlight": [[4, 2]], "caption": "Five 500 KB photos per post add 25 GB of photos a day." },
    { "rows": [["views per day", "1,000,000 × 10", "10,000,000"], ["average views/s", "10,000,000 / 86,400", "≈ 116"], ["peak views/s", "116 × 3", "≈ 350"], ["writes/s", "10,000 / 86,400", "≈ 0.12"], ["photos per day", "10,000 × 2.5 MB", "25 GB"], ["peak photo traffic", "350 × 3 × 500 KB", "525 MB/s"]], "highlight": [[5, 2]], "highlightRows": [5], "caption": "Three photos per view at peak need 525 MB/s, about 4.2 Gbit/s." }
  ]
}
```

Notice that the request rate looks small while the last row, bandwidth, is the number that will shape the design.

**Step 3: First design.** One load balancer, two stateless app servers, one relational database for recipes and users, and photos stored in object storage. The app server returns the page with photo URLs that point at object storage.

**Step 4: Bottlenecks.** Walk the numbers through:

- 350 page requests per second is modest for two app servers and a database with an index on recipe ID. Not the bottleneck yet.
- Photo bandwidth is about 4.2 Gbit/s at peak. If photos are served from the same region as storage with no caching, every user pays the full round trip and the egress bill is large. This is the first real bottleneck.
- The database is a single copy. If it fails, we break the availability target and might lose recipes. This breaks a requirement, even if it is not a load problem.

**Step 5: Trade-offs.**

- For photos: put a CDN in front of object storage. Photos never change after upload, so they can be cached for a long time, cutting origin bandwidth and latency. The cost is a CDN bill and handling deletes (a deleted photo stays cached until it expires or is purged).
- For the database: add a standby in a second availability zone with automatic failover. The cost is a second database and a short failover window where writes fail. Asynchronous replication could lose the last writes before a crash, which breaks "never lost", so we choose synchronous replication and accept slightly slower writes. At 0.12 writes per second, that is cheap.

**Step 6: Iterate.** With a CDN and an assumed 95% hit ratio, origin photo traffic drops to 5% of 525 MB/s, about 26 MB/s. The next question is search: a `LIKE '%term%'` query scans every row once the table holds millions of recipes. That sends us back to requirements. Typo-tolerant search needs a search index (lesson 15); "starts with" matching on titles might work with an ordinary index.

```anim
{
  "type": "bars",
  "title": "Peak photo traffic before and after the CDN",
  "unit": "MB/s",
  "frames": [
    { "bars": [{ "label": "Peak photo need", "value": 525 }], "caption": "At peak, photos need about 525 MB/s from the origin." },
    { "bars": [{ "label": "Peak photo need", "value": 525 }, { "label": "1 Gbit/s link", "value": 125 }], "highlight": ["Peak photo need"], "caption": "One 1 Gbit/s link moves only about 125 MB/s." },
    { "bars": [{ "label": "Peak photo need", "value": 525 }, { "label": "1 Gbit/s link", "value": 125 }, { "label": "Origin with CDN", "value": 26 }], "highlight": ["Origin with CDN"], "caption": "With a 95% CDN hit ratio, the origin serves about 26 MB/s." }
  ]
}
```

Notice that the CDN does not make photos smaller; it moves 95% of the traffic away from the origin.

```mermaid
flowchart LR
    U["Users"] --> CDN["CDN"]
    CDN -->|"photo misses"| OS["Object storage"]
    U --> LB["Load balancer"]
    LB --> A["App servers x2"]
    A --> P[("Primary DB")]
    P -->|"sync replication"| S[("Standby DB")]
```

Notice that the changes came from numbers and requirements: bandwidth pointed at the CDN, durability at the standby. Neither came from a favourite pattern.

## Trade-offs and failure modes

The biggest trade-off in this lesson is about process: how much design to do before building.

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Build first, design later | Fast feedback, no wasted planning | Expensive rewrites when the shape is wrong | Prototypes, low traffic, easy to throw away |
| Light design (one loop, a page of notes) | Catches the obvious bottlenecks cheaply | May miss rare failure modes | Most new features and services |
| Full design doc and review | Shared understanding, risks found early | Days or weeks of effort; can go stale | Hard-to-reverse choices: data models, public APIs, money |
| Copy a known architecture | Proven parts, quick start | May not fit your requirements or scale | Your problem truly matches the reference |

Failure modes of the design process itself:

- **Designing for imagined scale.** Building for 100 million users when you have 1,000 adds cost and slows you down. Design for 10 times growth; know what you would change at 100 times.
- **Designing without numbers.** You may shard a database that fits on one machine, or skip a CDN you badly need.
- **Ignoring failure.** A design that needs every part healthy will fail in production. Ask what happens when each stateful part is slow, down or wrong.
- **Never revisiting.** Estimates are guesses. After launch, check the design against real metrics.

> [!WARNING]
> Hard-to-reverse decisions deserve the most care. Changing a load balancer is easy. Changing a primary key format, a public API or the database used by every service is very hard. Spend your design time where reversal is expensive.

## Common mistakes

- **Starting with boxes:** jumping to "we use Kafka and Redis" before requirements means you cannot justify anything. Start with requirements and numbers, then choose components.
- **Treating "scalable" as a requirement:** it has no number, so you cannot test it. Write "handles 5,000 requests per second at peak with p99 under 200 ms" instead.
- **One design for every problem:** a chat system and a batch reporting system have opposite needs. Let the read/write shape and the latency targets drive the design.
- **Hiding trade-offs:** presenting a design as having no downsides makes reviewers distrust it. Name what each choice costs and when you would choose differently.
- **Forgetting the data:** drawing servers but not how data is stored, copied and split. Ask the state questions for every stateful box.
- **Over-precise estimates:** arguing 116 versus 120 requests per second wastes time. Round to one significant figure; you need the order of magnitude.

## In an interview

Interviews start with an open prompt such as "Design a photo-sharing app." There is no single correct diagram. The interviewer watches whether you ask good questions, use numbers, find weak points and reason about trade-offs.

A strong answer follows the loop, out loud:

1. Spend about 5 minutes on requirements: users, features, scale and the quality that matters most.
2. Do quick estimates and say which ones drive the design.
3. Draw a simple high-level design and walk one request through it.
4. Pick the biggest bottleneck or the riskiest requirement and go deep.
5. State trade-offs plainly and say how the design changes at 10 times the load.

Lesson 29 gives a full timed plan for a 45-minute session.

Likely follow-up questions:

- **"What if this database goes down?"** Describe failover, how long it takes, what happens to writes meanwhile, and whether data can be lost.
- **"What changes at 10 times the traffic?"** Rerun the estimates, find what breaks first and name the change.
- **"Why not just use X?"** Compare X with your choice on the requirements that matter. If X wins, say so and adjust.

## Practice

**Exercise 1.** A small team runs a forum on one server with the app and database together. They want 99.9% availability. Name the single biggest risk to that target and one change that addresses it, with its cost.

> [!TIP]
> **Answer:** The single server is a single point of failure: any crash, disk failure or deploy takes the forum down. Move the database to its own machine with a standby, and run two or more app servers behind a load balancer. The cost is more machines, a load balancer, failover complexity, and app servers that must keep no local user state.

**Exercise 2.** A service gets 5,000,000 requests per day with a peak factor of 4. Estimate the peak requests per second and say whether one ordinary app server is likely enough, assuming it can handle about 500 simple requests per second.

> [!TIP]
> **Answer:** 5,000,000 / 86,400 ≈ 58 requests per second on average. Times 4 gives about 230 requests per second at peak. One server could handle that on paper, but it gives no redundancy. Run at least two, so one can fail or be redeployed while the other carries the load.

**Exercise 3.** For each component, say whether it normally holds state: load balancer, app server, cache, queue, CDN edge.

> [!TIP]
> **Answer:** Load balancer: no durable state. App server: should be stateless. Cache: holds a copy that can be rebuilt from the database. Queue: holds state that matters, because unprocessed messages would be lost. CDN edge: holds cached copies that can be refetched from the origin.

## Recap

- System design is choosing components, connections and data flow so a system meets its requirements for features, load, speed, reliability and cost.
- The core skill is making trade-offs on purpose and explaining them.
- The design loop is: clarify requirements, estimate load, sketch a first design, find bottlenecks, weigh trade-offs, iterate.
- Most systems reuse the same building blocks: DNS, CDN, load balancer, stateless app servers, cache, database, queue, workers and object storage.
- Stateless parts scale easily; stateful parts are where the hard decisions live.
- Numbers drive the design. Rough estimates are enough to find the first bottleneck.
- The course has six modules of lessons, plus checkpoints, case studies, labs and projects that all use the same loop.

## Further reading

- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html): a vendor's checklist of design questions across reliability, performance, cost and security; useful as a review list beyond one cloud.
- [Google SRE book, Chapter 3: Embracing Risk](https://sre.google/sre-book/embracing-risk/): why 100% reliability is the wrong goal and how to pick a target.
- [Jeff Dean, Designs, Lessons and Advice from Building Large Distributed Systems](https://www.cs.cornell.edu/projects/ladis2009/talks/dean-keynote-ladis2009.pdf): a 2009 talk on designing with estimates and planning for failure at one large company; the reasoning still applies.
- [Martin Fowler, Who Needs an Architect?](https://martinfowler.com/ieeeSoftware/whoNeedsArchitect.pdf): a short essay arguing that architecture is about the decisions that are hard to change.
- [The Twelve-Factor App](https://12factor.net/): practical rules for stateless, easy-to-scale services, which the building-blocks module builds on.
