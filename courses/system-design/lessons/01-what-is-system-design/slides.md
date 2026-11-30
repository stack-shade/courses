---
title: "What system design is and how to approach it"
subtitle: "Lesson 01 · Foundations"
---

<!-- layout: title -->
# What system design is
The design loop you will use for the whole course

???
Welcome to the first lesson of the system design course. In this lesson we answer two questions: what system design actually is, and how to approach any design problem. By the end you will have one loop you can reuse for every lesson, case study and interview.

---

<!-- layout: numbers -->
# A weekend project meets real traffic
- **2 → 2,000 req/s** after one popular link (illustrative)
- **125 MB/s** is all a 1 Gbit/s link can move
- **1,000 MB/s** needed to serve 500 KB photos at that rate
- **1 server** so one restart means a full outage

???
Picture a recipe site built over a weekend on one server. A popular link sends traffic from two to two thousand requests per second. The photos alone need eight times what the network link can carry, the database runs out of connections, and any restart takes everything down. None of that is a code bug. It is a problem with the shape of the system.

---

<!-- layout: statement -->
# System design is choosing the shape of a system
Components, connections and data flow that meet requirements for load, speed, reliability and cost.

???
That shape is what system design is about. You choose the components, how they connect, and how data moves between them. And you explain those choices so other people can check them. Notice that requirements appear in the definition: a design is only good relative to what it has to do.

---

<!-- layout: statement -->
# The core skill is making trade-offs on purpose
Every choice buys something and pays for it with something else.

???
You will not succeed by memorising architectures. A cache makes reads faster but can serve stale data. A second database copy improves availability but raises the question of which copy is right. The skill is seeing those trade-offs, putting numbers on them, and choosing deliberately.

---

<!-- layout: diagram -->
# The design loop
```mermaid
flowchart LR
    R["Requirements"] --> E["Estimates"]
    E --> D["First design"]
    D --> B["Bottlenecks"]
    B --> T["Trade-offs"]
    T --> I["Iterate"]
    I --> R
```
Start with requirements, not boxes. The loop comes back around.

???
Here is the loop we use everywhere in this course. Clarify requirements, estimate the load, sketch a first design, find the bottleneck, weigh the trade-offs, and iterate. Two things matter: it starts with requirements rather than boxes, and the last step points back to the first, because fixing one problem often changes your assumptions.

---

<!-- layout: bullets -->
# What each step produces
- **Requirements:** features, measurable targets, constraints
- **Estimates:** peak QPS, storage, bandwidth, memory
- **First design:** boxes, data flow, where state lives
- **Bottlenecks:** the part that breaks first
- **Trade-offs:** options, costs, a choice and its reason

???
Each step has an output, and if you finish a step without that output you are not done with it. Requirements give you targets you can test. Estimates give you numbers. The first design gives you boxes and arrows. The bottleneck step names what breaks first, and the trade-off step ends with a decision and a reason.

---

<!-- layout: section -->
# The building blocks
Read any architecture diagram

???
Most large systems are built from the same small set of parts. Let us learn the job of each one, so you can read any architecture diagram you meet.

---

<!-- layout: diagram -->
# A typical web system
```mermaid
flowchart LR
    U["Client"] --> CDN["CDN edge"]
    CDN --> LB["Load balancer"]
    LB --> A["App servers"]
    A --> C["Cache"]
    A --> DB[("Database")]
    A --> Q["Queue"]
    Q --> W["Workers"]
```
Read it left to right and name each box's job.

???
A client reaches the nearest CDN edge. Anything the edge cannot answer goes to a load balancer, which spreads requests across identical app servers. App servers read hot data from a cache, durable data from the database, and push slow work onto a queue for background workers. DNS and object storage complete the usual picture.

---

<!-- layout: compare -->
# State is the hard part
## Stateless
- Load balancer
- App servers
- Add or remove copies freely
## Stateful
- Database, queue, object storage
- Cache (a rebuildable copy)
- Copies must agree, which costs time and money

???
Split the boxes into two groups. Stateless parts hold nothing you need between requests, so you can run ten copies and kill any of them. Stateful parts hold data that must survive, and copies of it must agree. That agreement is where most hard design decisions live, which is why two whole modules focus on it.

---

<!-- layout: bullets -->
# Common trade-off axes
- **Latency vs consistency:** nearby copy or authoritative copy
- **Availability vs consistency:** keep serving or refuse during splits
- **Cost vs reliability:** one copy or three across zones
- **Simplicity vs scale:** one database or many shards
- **Speed vs safety:** ship to all or canary first

???
Most decisions move you along a few familiar axes. You cannot max them all out, so the requirements decide where you sit. Each of these axes gets its own lesson later in the course.

---

<!-- layout: numbers -->
# Worked example: estimates
- **10M views/day** from 1M users × 10 views
- **≈116 req/s** average, **≈350 req/s** at a 3× peak
- **25 GB/day** of new photos, about 9 TB per year
- **≈4.2 Gbit/s** photo bandwidth at peak

???
Back to the recipe site, with stated assumptions. A million daily users viewing ten pages is ten million views a day, about one hundred sixteen per second, and three hundred fifty at a three times peak. That load is modest for two app servers. The bandwidth number is the one that jumps out: over four gigabits per second of photos.

---

<!-- layout: diagram -->
# Worked example: after one pass
```mermaid
flowchart LR
    U["Users"] --> CDN["CDN"]
    CDN --> OS["Object storage"]
    U --> LB["Load balancer"]
    LB --> A["App servers x2"]
    A --> P[("Primary DB")]
    P --> S[("Standby DB")]
```
Bandwidth pointed at the CDN. Durability pointed at the standby.

???
The bandwidth estimate led to a CDN in front of object storage, since photos never change after upload. With an assumed ninety-five percent hit ratio, origin traffic drops to about twenty-six megabytes per second. The requirement that a recipe is never lost led to a synchronous standby database. Both changes came from numbers and requirements, not from a favourite pattern.

---

<!-- layout: section -->
# How this course is organised
Six modules, one loop

???
Now let us look at how the course is laid out, so you know what is coming and how the pieces fit together.

---

<!-- layout: bullets -->
# Six modules
- **Foundations:** the loop, requirements, estimation, requests, APIs
- **Data:** models, transactions, storage engines, replication, sharding
- **Building blocks:** app tier, load balancing, caching, messaging
- **Distributed systems:** failure, clocks, consistency, consensus
- **Production and design practice:** SLOs, security, multi-region, design docs

???
There are six modules and thirty lessons. Foundations gives you the method. Data and building blocks give you the parts. Distributed systems explains what changes when one machine becomes many. Production covers running it, and the last module covers multi-region design, cost, design reviews and design documents.

---

<!-- layout: bullets -->
# Five kinds of material
- **Lessons:** article, slides and quiz for one idea
- **Checkpoints:** module quiz plus a design prompt
- **Case studies:** the full loop on 12 classic problems
- **Labs:** 8 small Python programs you run
- **Projects:** 4 builds, ending with a defended design doc

???
Lessons teach one idea each. Checkpoints close every module. Case studies, from a URL shortener to a payment system, run the whole loop on one problem, and the first one comes right after this module. Labs let you see mechanisms behave on your own machine, and projects are longer work you build or write yourself.

---

<!-- layout: compare -->
# How much design up front?
## Light design
- One loop, a page of notes
- Catches obvious bottlenecks cheaply
- Fits most new features
## Full design doc
- Review with others
- Finds risks early, costs days
- Fits hard-to-reverse choices

???
Design effort should match how hard a decision is to reverse. Swapping a load balancer is easy, so a page of notes is enough. Changing a data model, a public API or anything that touches money is very hard to undo, so those deserve a written design and a review.

---

<!-- layout: bullets -->
# Common mistakes
- Starting with products before requirements
- "Scalable" with no number attached
- Hiding the costs of each choice
- Ignoring what happens when state fails
- Arguing over 116 versus 120 req/s

???
These are the mistakes that show up most often. Naming products first leaves you unable to justify anything. Vague targets cannot be tested. Hiding costs makes reviewers distrust you. And over-precise estimates waste time: one significant figure is enough.

---

<!-- layout: quiz -->
# Which step should come first in a new design?
- Choose the database
- Draw the load balancer and app servers
- Clarify requirements and targets (correct)
- Shard the data

???
Pause and answer. The right first step is to clarify requirements and targets. Every other choice on this list can only be judged once you know what the system must do and how well.

---

<!-- layout: recap -->
# Recap
- System design chooses the shape of a system to meet requirements
- Trade-offs, made on purpose and explained, are the core skill
- Loop: requirements, estimates, design, bottlenecks, trade-offs, iterate
- Stateless parts scale easily; stateful parts hold the hard decisions
- Numbers point at the real bottleneck

???
To recap: system design is about the shape of a system, and the core skill is trade-offs. Use the loop every time, keep an eye on where state lives, and let numbers tell you what to fix. Next lesson, we go deep on the first step of the loop: requirements.
