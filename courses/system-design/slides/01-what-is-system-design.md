---
theme: default
title: "What is system design?"
info: "StackShade · System Design · Lesson 01"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/01-what-is-system-design.md
---

# What is system design?

Components, boundaries, flows and trade-offs

StackShade · System Design · Lesson 01

<!-- Say: Welcome to the first lesson of System Design, Beginner to Advanced. Today we build the vocabulary every later lesson uses: components, boundaries, flows and trade-offs. -->

---

# A side project meets real traffic

<v-clicks>

- One Python process + one SQLite file
- A newsletter links to it: 2 → 4,000 requests/s
- Writers lock the database file
- A printed short link stops resolving
- Nobody can see inside the process

</v-clicks>

None of these is a bug in one function.

<!-- Say: Here is our running story. A tiny link shortener goes from two requests per second to four thousand in an afternoon. Every failure here is about the shape of the system: where state lives, how requests flow, and what we promised users. -->

---

# The definition

> System design chooses the **components**, the **boundaries** between them and the **flows** across those boundaries, so a system meets its **functional requirements** and **quality targets** under **constraints**.

- Not code design: it lives *between* components
- Not product selection: "Redis + Kafka" is not a design
- Always a trade-off: name what you gave up

<!-- Say: Memorize this definition. Notice what it excludes. Class diagrams live inside one component. Product names come later. And if you cannot name what you gave up, you are not done. -->

---

# Systems thinking: three questions per part

<v-clicks>

1. **What does it depend on?** What happens if that slows or dies?
2. **What depends on it?** Who is harmed, and how fast?
3. **What state does it hold?** State is the hard part to scale and recover

</v-clicks>

Watch for feedback loops: slow DB → more open connections → more memory → slower DB.

<!-- Say: Ask these three questions of every box you draw. And look for loops. Many real outages are positive feedback loops, which later lessons teach you to break with timeouts and load shedding. -->

---

# Five component types

| Component | Key question |
|---|---|
| Client | What network and device? |
| Service | Can I run N copies? |
| Data store | What if the machine dies? |
| Queue / stream | What if consumers fall behind? |
| External dependency | What is its SLA? |

<!-- Say: Almost every diagram uses these five boxes. Each comes with one question you should always be able to answer. -->

---

# Arrows matter as much as boxes

- **Synchronous:** caller waits; latencies add up
- **Asynchronous:** hand off work and continue

Four sync hops at 99.9% each:

`0.999^4 ≈ 0.996` → about **99.6%** best case

<!-- Say: Label every arrow sync or async. Synchronous chains multiply failure probability. Four services at three nines each give you only about ninety-nine point six percent for the whole chain. -->

---

# Boundaries

<v-clicks>

- **System:** what your team deploys vs. users and third parties
- **Service:** the contract between components
- **Trust:** where input must be validated and authenticated
- **Failure:** the blast radius of one broken part

</v-clicks>

<!-- Say: Drawing boundaries well is most of the craft. A boundary in the wrong place forces two components to change together, or makes one request cross the network ten times. -->

---

# Abstraction and decomposition

Abstraction: `put(code, url)` / `get(code)` hides one table vs. a sharded cluster.

Split by:

- data ownership
- rate of change
- load profile
- failure tolerance

Decompose only as far as requirements demand.

<!-- Say: Abstraction lets you change implementations later. Decomposition splits the problem. But a single well-structured service is often right at small scale. -->

---

# C4 context diagram

```mermaid
flowchart LR
    creator([Link creator]) -- "create link" --> sys[URL shortener]
    visitor([Link visitor]) -- "GET /code" --> sys
    sys -- "verify token" --> idp[(Identity provider)]
    sys -- "check URL" --> safe[(Safe-browsing API)]
```

One box for the system. People and external systems around it. No internals yet.

<!-- Say: The C4 model by Simon Brown has four zoom levels. The first, the context diagram, is the best first picture. Next level, containers, is what interviewers call the high-level design. -->

---

# Trade-off axes

- Latency vs. consistency
- Availability vs. consistency
- Cost vs. headroom
- Simplicity vs. flexibility
- Time to build vs. time to change

Write it down: *"We chose X over Y because Z; we accept W."*

<!-- Say: Every decision moves along one of these axes. The one-sentence template here is the seed of an architecture decision record, which we formalize in lesson 28. -->

---

# A repeatable process

```mermaid
flowchart LR
    A[Requirements] --> B[Estimates]
    B --> C[API + data model]
    C --> D[High-level design]
    D --> E[Deep dives]
    E --> F[Trade-offs]
    F -->|new info| A
```

<!-- Say: This is the loop we use for every case study. The arrow back to requirements is the point: estimates and failure analysis often reveal a vague requirement. -->

---

# Worked example: rates

Assume 1,000,000 links/day, 100 clicks each, peak 3x.

<v-clicks>

- Writes: `1,000,000 ÷ 86,400 ≈ 11.6/s`
- Reads: `11.6 × 100 ≈ 1,157/s`
- Peak reads: `1,157 × 3 ≈ 3,472/s`

</v-clicks>

Read-heavy, 100:1.

<!-- Say: Numbers drive design. Eleven writes per second is nothing. Three and a half thousand reads per second at peak, with a hundred-to-one ratio, tells us caching will matter. -->

---

# Worked example: components

| Need | Component |
|---|---|
| Accept HTTP | Stateless API, several copies |
| Store code → URL | Durable data store |
| Fast redirects | Cache |
| Count clicks | Queue + worker |
| Block malware | External safe-browsing API |

Accepted: analytics lag ~1 min; cache TTL 300 s; single DB primary for now.

<!-- Say: Five boxes, each justified by a number or a requirement, and three written trade-offs. That is a complete first pass. -->

---

# Common mistakes

- Products before requirements
- Boxes without labeled arrows
- Ignoring the read/write ratio
- Microservices at small scale
- No plan for external dependency failure
- No trade-offs named

<!-- Say: Each of these signals that alternatives were never considered. Check your own diagrams against this list. -->

---

# Recap

- Design = components + boundaries + flows + trade-offs
- Five boxes; arrows say sync or async
- Boundaries: system, service, trust, failure
- Start with a C4 context diagram
- Learn by Understand → Apply → Measure → Defend

<!-- Say: That is the vocabulary. Lessons cover understand and apply, labs cover measure, case studies and projects make you defend. -->

---

# Next: Requirements and quality attributes

Turn "fast, reliable, scalable" into numbers.

[Lesson 02 →](../lessons/02-requirements-and-quality-attributes.md)

<!-- Say: Next lesson we turn vague words like fast and reliable into measurable targets, with real downtime math. -->
