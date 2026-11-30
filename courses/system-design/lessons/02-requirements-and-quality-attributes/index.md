---
title: "Requirements and quality attributes"
slug: "02-requirements-and-quality-attributes"
number: 2
module: "foundations"
summary: "Turn a vague product idea into functional requirements, non-functional targets and explicit constraints."
objectives:
  - "Separate functional from non-functional requirements"
  - "Write measurable targets for latency, availability, durability and consistency"
  - "Identify the read/write shape and the riskiest requirement"
prerequisites: ["01-what-is-system-design"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Site Reliability Engineering, Chapter 4: Service Level Objectives"
    url: "https://sre.google/sre-book/service-level-objectives/"
  - title: "The Site Reliability Workbook, Chapter 2: Implementing SLOs"
    url: "https://sre.google/workbook/implementing-slos/"
  - title: "The Tail at Scale (Dean and Barroso, 2013)"
    url: "https://research.google/pubs/the-tail-at-scale/"
  - title: "ISO/IEC 25010 product quality model"
    url: "https://iso25000.com/index.php/en/iso-25000-standards/iso-25010"
  - title: "AWS Well-Architected Framework: Reliability Pillar"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html"
---

## Why this matters

A product manager says: "We want people to book restaurant tables online. It should be fast and never go down." That sentence sounds like a requirement. It is not one. It cannot tell you how many servers you need, which database to pick, or whether your design is finished.

Imagine a team that builds a simple service with one database and a cache. It works well in testing. On launch night, a popular restaurant releases 40 tables at 10:00 and about 5,000 people press "Book" within the same minute (illustrative numbers). The service sells 52 tables, because two requests could read "one table left" at the same moment. The service was fast and it stayed up. It still failed, because the property that mattered most was never written down.

A second team spends 20 minutes asking questions first. They learn that searches outnumber bookings about 50 to 1, that search results may be 30 seconds stale, and that a booking must never be double-sold. Now the design almost picks itself: cache and replicate the search path freely, and route every booking through one place that enforces "one table, one booking".

Requirements feed every later step of the design loop from lesson 01. If they are vague, every estimate and trade-off after them is a guess. This lesson turns a vague idea into a short spec of testable statements.

## Mental model

Think of requirements as a contract with three clauses:

- **What** the system does (functional requirements).
- **How well** it does it (non-functional requirements, also called quality attributes).
- **Within what limits** it must be built (constraints).

```mermaid
flowchart LR
    Idea["Vague product idea"] --> F["Functional: what it does"]
    Idea --> N["Non-functional: how well"]
    Idea --> C["Constraints: within what limits"]
    F --> Spec["Short written spec"]
    N --> Spec
    C --> Spec
    Spec --> Design["Estimates and first design"]
```

The arrows go one way here, but in practice they loop back: when a first design shows a target is very expensive, you return to the spec and negotiate.

The test for every line in the spec is simple: **could someone check it with a measurement or a test?** "Fast" fails that test. "95% of search requests complete in under 300 ms, measured at the load balancer" passes it.

## Functional requirements: what the system does

A functional requirement describes a behaviour a user or another system can observe. The easiest way to find them is to write user actions as verbs:

- A diner can search restaurants by city, date, time and party size.
- A diner can book an available table and receive a confirmation.
- A diner can cancel a booking up to 2 hours before the slot.
- A restaurant can publish its tables and opening hours.
- The system sends a reminder 24 hours before the booking.

### Keep the list short and ranked

You can design two or three core flows well, in an interview or in a first release. Rank the rest:

| Priority | Meaning | Example (table booking) |
|---|---|---|
| Must have | The product makes no sense without it | Search availability, book, cancel |
| Should have | Valuable, but the first version can ship without it | Reminders, waitlist |
| Out of scope | Explicitly not designed now | Payments, reviews, loyalty points |

The "out of scope" row stops scope creep and tells reviewers you saw those features and chose to defer them.

### Name the actors and the interfaces

Each requirement has an actor: a diner on a phone, restaurant staff on a tablet, an internal job, or a partner API. Actors have different quality needs. A diner searching wants low latency; a restaurant uploading next month's schedule can wait seconds. Listing actors stops you applying the strictest target to everything.

## Non-functional requirements: how well it does it

Most design decisions come from these numbers: two systems with the same features can need different architectures. The ISO/IEC 25010 model lists many quality attributes, such as performance efficiency, reliability, security and maintainability. For a first design, focus on the handful below and make each one measurable.

### Latency: use percentiles, not averages

Latency is the time from request to response. An average hides the slow requests that users remember. Use percentiles instead. The p99 latency is the value that 99% of requests beat; the slowest 1% are above it.

Suppose 1,000 requests arrive. 980 take 50 ms and 20 take 2,000 ms. The average is (980 × 50 + 20 × 2,000) / 1,000 = 89 ms, which looks fine. But sort the requests and the 990th one takes 2,000 ms, so the p99 is 2 seconds. A page that makes 20 such requests has a 1 − 0.98^20 ≈ 33% chance of hitting at least one slow one.

```anim
{
  "type": "bars",
  "title": "Why the average hides the slow requests",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "980 requests", "value": 50 }, { "label": "20 requests", "value": 2000 }], "caption": "Of 1,000 requests, 980 take 50 ms and 20 take 2,000 ms." },
    { "bars": [{ "label": "980 requests", "value": 50 }, { "label": "20 requests", "value": 2000 }, { "label": "average", "value": 89 }], "highlight": ["average"], "caption": "The average is 89 ms, which looks healthy." },
    { "bars": [{ "label": "average", "value": 89 }, { "label": "p50", "value": 50 }, { "label": "p99", "value": 2000 }], "highlight": ["p99"], "caption": "Sorted, the 990th request takes 2,000 ms, so p99 is 2 seconds." }
  ]
}
```

Notice that the average sits far closer to the fast requests than to the slow ones that users remember.

Tail latency grows when one request fans out to many servers. Dean and Barroso give the classic example: if each server is slow 1% of the time, a request that must wait for 100 servers is slow 1 − 0.99^100 ≈ 63% of the time.

```mermaid
flowchart LR
    U["User request"] --> A["Aggregator"]
    A --> S1["Server 1"]
    A --> S2["Server 2"]
    A --> S3["Server ..."]
    A --> S4["Server 100"]
    S1 --> R["Response waits for slowest"]
    S2 --> R
    S3 --> R
    S4 --> R
```

The point to notice: the response time is the maximum of all the branches, so rare slowness on each branch becomes common slowness for the whole request. When you write a latency target, say which operation, which percentile, and where it is measured:

> Search: p50 < 100 ms, p99 < 400 ms, measured at the load balancer, excluding client network time.

### Availability: translate nines into minutes

Availability is the fraction of time (or of requests) the system serves correctly. People quote it in "nines". The numbers become real once you convert them into allowed downtime. The table assumes a 30-day month and a 365-day year.

| Availability | Downtime per 30-day month | Downtime per year |
|---|---|---|
| 99% ("two nines") | 7.2 hours | 3.65 days |
| 99.9% ("three nines") | 43.2 minutes | 8.76 hours |
| 99.95% | 21.6 minutes | 4.38 hours |
| 99.99% ("four nines") | 4.32 minutes | 52.6 minutes |
| 99.999% ("five nines") | 25.9 seconds | 5.26 minutes |

The arithmetic is (1 − availability) × period. For 99.9% over a month: 0.001 × 30 × 24 × 60 min = 43.2 minutes.

```anim
{
  "type": "table",
  "title": "Nines into minutes for a 30-day month",
  "columns": ["availability", "(1 − A) × 43,200 min", "allowed downtime"],
  "frames": [
    { "rows": [["99%", "0.01 × 43,200", "7.2 hours"]], "highlight": [[0, 2]], "caption": "Two nines allow 432 minutes, or 7.2 hours, a month." },
    { "rows": [["99%", "0.01 × 43,200", "7.2 hours"], ["99.9%", "0.001 × 43,200", "43.2 minutes"]], "highlight": [[1, 2]], "caption": "Each extra nine divides the budget by ten." },
    { "rows": [["99%", "0.01 × 43,200", "7.2 hours"], ["99.9%", "0.001 × 43,200", "43.2 minutes"], ["99.95%", "0.0005 × 43,200", "21.6 minutes"]], "highlight": [[2, 2]], "caption": "A half step, 99.95%, halves it to 21.6 minutes." },
    { "rows": [["99%", "0.01 × 43,200", "7.2 hours"], ["99.9%", "0.001 × 43,200", "43.2 minutes"], ["99.95%", "0.0005 × 43,200", "21.6 minutes"], ["99.99%", "0.0001 × 43,200", "4.32 minutes"]], "highlight": [[3, 2]], "caption": "Four nines leave 4.32 minutes, less than a human response." },
    { "rows": [["99%", "0.01 × 43,200", "7.2 hours"], ["99.9%", "0.001 × 43,200", "43.2 minutes"], ["99.95%", "0.0005 × 43,200", "21.6 minutes"], ["99.99%", "0.0001 × 43,200", "4.32 minutes"], ["99.999%", "0.00001 × 43,200", "25.9 seconds"]], "highlight": [[4, 2]], "caption": "Five nines leave 25.9 seconds a month." }
  ]
}
```

Notice how fast the budget shrinks: from 99.9% to 99.99% you go from time to fix things by hand to time only automation can use.

Two things follow. First, each extra nine allows ten times less downtime and usually costs much more: more replicas, regions, automation and on-call discipline. Four minutes a month is less than it takes a human to read an alert and log in, so four nines implies automated failover. Second, define availability per user journey: "search 99.9%, booking 99.95%" beats one number for the whole product.

Google's SRE book frames these as service level objectives (SLOs): a target value for a measured indicator (an SLI), such as "the proportion of booking requests that succeed in under 1 second". Lesson 21 covers SLOs and error budgets in depth. For now, write availability as a ratio of good requests to all requests over a window.

### Durability: how likely is data loss?

Durability is the probability that data you accepted is still there later. It is different from availability. A system can be down for an hour (an availability failure) and lose nothing. It can also be up while silently missing yesterday's writes (a durability failure).

Storage providers quote durability in nines too. Amazon S3, for example, is designed for 99.999999999% ("eleven nines") annual object durability. Read that as an expected loss rate: with 10 million objects, 10^7 × 10^-11 = 10^-4 objects lost per year, about one every 10,000 years. That covers the storage layer only. A bug in your code that deletes rows does not care how many replicas the disk has.

For a design, durability is usually stated as rules:

> A booking acknowledged to the user must survive the loss of any single machine or availability zone.

That one sentence forces a decision: the write must reach at least two failure domains before you say "confirmed".

### Consistency: what can a reader see after a write?

Consistency describes which version of the data a reader may see after someone writes. Lesson 18 defines the models precisely. At the requirements stage, phrase consistency as user-visible rules:

- **No double booking:** two diners can never hold the same table for the same slot. This is a strong rule and needs a single point of agreement.
- **Read your own writes:** after I book, my "My bookings" page shows the booking immediately.
- **Bounded staleness for others:** other diners' search results may show a table as available for up to 30 seconds after it is booked; the booking step will reject it.

Different data in one product can follow different rules. Discovering that early lets you make most of the system cheap and only a small part strict.

### Freshness and other attributes

Freshness is how old the data a reader sees may be. It applies to derived data such as search indexes, feeds, counters and analytics: "a new restaurant appears in search within 5 minutes". It is a cousin of consistency, but it is usually easier to measure: record when a change happened and when it became visible.

Add one line each for **throughput**, **growth**, **security and privacy**, **cost** and **operability** when they matter.

## Constraints, shape and risk

### Constraints: limits you do not choose

Constraints are facts the design must accept. They are not goals to trade off; they cut the solution space.

- **Team and skills:** "Three engineers, all familiar with PostgreSQL and one cloud provider."
- **Existing systems:** "Must use the company's existing login service."
- **Regulation:** "Personal data of EU users must be stored in the EU."
- **Time and budget:** "Launch in one city in 8 weeks; infrastructure under a stated monthly budget."
- **Client limits:** "Restaurants use old tablets on shared Wi-Fi."

A constraint like the team's skills can rule out an exotic database more firmly than any benchmark.

### The read/write shape

Before estimating, describe the shape of the traffic. Lesson 03 turns this into numbers; here you collect the facts that drive it.

- **Read/write ratio:** how many reads per write. Search versus booking here might be 50:1.
- **Access pattern:** point lookups by key, range scans by time, full-text search, or aggregations.
- **Object size:** a booking row is under 1 KB; a restaurant photo is hundreds of KB.
- **Burstiness:** the ratio of peak to average. Dinner hours and table releases create spikes.
- **Hot keys:** a few items that get far more traffic than others, like one famous restaurant.
- **Growth and retention:** how much data accumulates and how long you keep it.

```mermaid
flowchart TD
    Q["What does the traffic look like?"] --> RW{"Read heavy or write heavy?"}
    RW -->|"Read heavy"| RH["Caches, replicas, CDN"]
    RW -->|"Write heavy"| WH["Partitioning, append-friendly storage, queues"]
    Q --> HK{"Hot keys or bursts?"}
    HK -->|"Yes"| HOT["Plan for contention and load spikes"]
    Q --> CON{"Strict invariant on writes?"}
    CON -->|"Yes"| ONE["Single point of agreement for that data"]
```

Each answer points at techniques later modules teach. One system often gives several answers: the booking product is read heavy overall, but bursty and strict on one write path.

### Find the riskiest requirement

The riskiest requirement is the one that, if you get it wrong, forces a redesign rather than tuning. Look for:

- a strict invariant under contention ("never double-sell"),
- a latency target that leaves no room for network round trips,
- an extreme ratio or a huge fan-out ("a celebrity post goes to 50 million followers"),
- a regulatory rule that dictates where data lives.

Name it out loud and spend most of your design time on it. Standard building blocks usually cover the rest.

## Worked example

Prompt: "Design an online table booking service for restaurants." Below is a 15-minute requirements pass. All numbers are illustrative assumptions for this exercise, of the kind you would confirm with the product owner.

**Step 1: users and core flows.** Actors are diners (web and mobile) and restaurant staff (tablet). Must-have flows: search availability, book, cancel, restaurant edits tables. Out of scope: payments, reviews, deposits.

**Step 2: scale assumptions.** 20,000 restaurants in the first year. 2 million monthly active diners. 200,000 bookings per day. Each booking follows about 50 searches, so 10 million searches per day.

**Step 3: rough rates.** A day has 86,400 seconds; use about 10^5 for quick maths.

- Searches: 10,000,000 / 86,400 ≈ 116 per second on average.
- Bookings: 200,000 / 86,400 ≈ 2.3 per second on average.
- Assume dinner peaks at 5× average for search and 10× for bookings: about 580 searches/s and 23 bookings/s.
- A hot table release: 5,000 attempts in 60 seconds for one restaurant ≈ 83 attempts/s on one key.

The read/write ratio is 10,000,000 / 200,000 = 50:1. The hot key matters more than the total: 83 attempts per second on 40 rows is a contention problem, not a capacity problem.

**Step 4: measurable non-functional targets.**

| Attribute | Search | Booking |
|---|---|---|
| Latency | p99 < 400 ms | p99 < 1 s |
| Availability | 99.9% of requests succeed (43 min/month budget) | 99.95% of requests succeed (22 min/month budget) |
| Consistency | May be stale up to 30 s | No double booking; read-your-writes for the diner |
| Durability | Rebuildable from source data | Confirmed booking survives loss of one zone |

**Step 5: constraints.** Four engineers who know a relational database well. EU users' data stays in the EU. Launch in one city in 10 weeks.

**Step 6: riskiest requirement.** "No double booking during a table release" is the riskiest. It drives the core design: every booking for a given restaurant slot must pass through one place that can say "yes" exactly once, such as a database row with a uniqueness constraint or a conditional update. Search, by contrast, can use replicas and caches because 30 seconds of staleness is allowed.

```anim
{
  "type": "sequence",
  "title": "Two diners race for the last table",
  "participants": ["Diner A", "Diner B", "Booking service", "Database"],
  "messages": [
    { "from": "Diner A", "to": "Booking service", "label": "book table 7 at 19:00", "caption": "Diner A asks for the last free table." },
    { "from": "Diner B", "to": "Booking service", "label": "book table 7 at 19:00", "caption": "Diner B asks for the same table a moment later." },
    { "from": "Booking service", "to": "Database", "label": "UPDATE if free (A)", "caption": "The service claims the table with a conditional update." },
    { "from": "Database", "to": "Booking service", "label": "1 row updated", "caption": "The row was free, so A's update succeeds." },
    { "from": "Booking service", "to": "Database", "label": "UPDATE if free (B)", "caption": "B's update runs against the same row." },
    { "from": "Database", "to": "Booking service", "label": "0 rows updated", "caption": "The row is no longer free, so nothing changes." },
    { "from": "Booking service", "to": "Diner A", "label": "confirmed", "caption": "Diner A gets the table." },
    { "from": "Booking service", "to": "Diner B", "label": "sorry, just taken", "caption": "Diner B is told the truth instead of being double-booked." }
  ]
}
```

Notice that the database row, not the service, decides the winner, so the answer stays correct with any number of service copies.

**Step 7: the spec.** The result fits on one screen:

```text
SERVICE: table booking, v1 (one city)
FUNCTIONAL (must): search availability; book; cancel (>= 2 h before); restaurant edits tables
OUT OF SCOPE: payments, reviews, deposits, loyalty
SCALE (assumed): 2M MAU, 10M searches/day, 200k bookings/day, read:write 50:1
PEAKS: search ~580/s, booking ~23/s, hot release ~83/s on one restaurant
LATENCY: search p99 < 400 ms; booking p99 < 1 s (server side)
AVAILABILITY: search 99.9%, booking 99.95% (good requests / all requests, 30 days)
CONSISTENCY: no double booking; read-your-writes for own bookings; search stale <= 30 s
DURABILITY: confirmed booking survives loss of one zone
CONSTRAINTS: 4 engineers, relational DB skills, EU data residency, 10 weeks
RISKIEST: contention on hot table releases
```

Notice how much of the architecture is already decided by this text, before any boxes are drawn.

## Trade-offs and failure modes

Requirements themselves involve trade-offs. Stricter targets cost money, time and complexity, so each one should earn its place.

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One availability target for the whole product | Simple to state and measure | Over-engineers minor paths or under-protects critical ones | Very small systems with one main flow |
| Per-journey targets | Spend effort where users feel it | More SLIs to measure and explain | Products with distinct flows like search versus checkout |
| Strong consistency everywhere | Easiest to reason about | Higher latency, lower availability during failures, harder to scale | Small data sets or money and inventory paths |
| Strong only on invariants, relaxed elsewhere | Cheap reads, strict where it matters | Must document which data follows which rule | Most read-heavy products |
| Tight p99 latency targets | Smooth user experience | More capacity headroom, caching, and careful dependencies | User-facing interactive paths |
| Loose latency, high throughput | Cheaper, batch-friendly | Not suitable for interactive users | Background jobs, analytics, imports |

### Failure modes of requirements work

- **Missing invariant.** The rule everyone assumed ("never double-sell") is not written, so the design does not enforce it.
- **Forgotten peak.** Daily averages look tiny; the burst at 19:00 or at a product drop melts the system.
- **Gold-plated targets.** Five nines on a feature nobody uses at night wastes months of engineering.
- **Silent scope growth.** Payments sneak in halfway through, and the data model was never designed for money.

## Common mistakes

- **Jumping to boxes before requirements:** you design for the wrong problem and must redo it. Spend the first part of any design pinning down flows, numbers and invariants.
- **Writing adjectives instead of numbers:** "fast", "scalable" and "reliable" cannot guide a decision. Write a metric, a percentile or ratio, a threshold, and where it is measured.
- **Confusing availability with durability:** a design that is always up can still lose data. State both separately, with their own rules.
- **Using one consistency level for everything:** strict everywhere is slow and costly; loose everywhere breaks invariants. Assign a rule per kind of data.
- **Ignoring the shape of traffic:** totals hide hot keys and bursts. Ask for the peak-to-average ratio and the most popular item's share.
- **Not writing what is out of scope:** reviewers assume you forgot it. List it, so the omission is a decision.
- **Treating the spec as final:** when a target turns out to be very expensive, renegotiate it with numbers instead of silently missing it.

## In an interview

Most interviews open with a deliberately vague prompt such as "Design a URL shortener". The interviewer watches whether you clarify before designing. Spend roughly the first 5 to 8 minutes of 45 on requirements.

A strong answer covers:

- the 2 to 4 core functional flows, plus an explicit out-of-scope list,
- scale assumptions stated as numbers and confirmed with the interviewer,
- 3 or 4 measurable non-functional targets, with different values per flow where it matters,
- the read/write shape, including peaks and hot keys,
- the riskiest requirement, named out loud, which then becomes your main deep dive.

Write the spec where the interviewer can see it, and point back to it when you justify decisions.

**Likely follow-ups:**

- *"Why not make everything strongly consistent?"* It raises latency and reduces availability during network faults, and it limits how you can scale. Only the booking invariant needs it; search can tolerate seconds of staleness.
- *"What does 99.99% mean for this system?"* About 4.3 minutes of failed requests per 30-day month. That is too short for manual recovery, so it implies redundancy and automatic failover, which raises cost.
- *"Your traffic just grew 10×. Which requirement breaks first?"* Usually the hot-key contention or the tail latency of fan-out paths, not raw storage. Explain how the riskiest requirement behaves at the new peak.

## Practice

**Exercise 1.** A product owner says: "The photo gallery must be fast and always available." Rewrite this as two measurable requirements.

> [!TIP]
> **Answer:** For example: "Thumbnail page loads: p95 < 200 ms and p99 < 500 ms server side, measured at the edge." And: "99.9% of gallery requests succeed over each 30-day window, which allows about 43 minutes of failures per month." Any version works if it names the operation, a percentile or ratio, a threshold, and a measurement point.

**Exercise 2.** A ticketing service sells 50,000 seats for a concert. Searches and seat-map views happen 200 times per purchase. Name the riskiest requirement, and say which parts of the system can be relaxed.

> [!TIP]
> **Answer:** The riskiest requirement is "each seat is sold at most once" under a massive burst at sale start, since many buyers contend for the same seats. Seat-map views (the 200:1 read side) can be served from caches or replicas with a few seconds of staleness. The purchase step must re-check and claim the seat in one place that can say yes exactly once.

**Exercise 3.** Your service has a 99.95% monthly availability target. A deploy causes 15 minutes of full outage on day 3, and a dependency causes 10 minutes of partial outage (half of requests fail) on day 20. Did you meet the target? Assume a 30-day month and uniform traffic.

> [!TIP]
> **Answer:** The budget is 0.0005 × 43,200 minutes = 21.6 minutes of full outage equivalent. The partial outage counts as 10 × 0.5 = 5 minutes. The total is 15 + 5 = 20 minutes, which is under 21.6 minutes, so the target is met, with only 1.6 minutes of budget left for the rest of the month.

## Recap

- Requirements have three parts: what the system does, how well, and within which constraints.
- Every line of the spec must be testable: a metric, a threshold, a percentile or ratio, and a place to measure it.
- Use percentiles for latency; fan-out makes rare slowness common.
- Convert availability nines into minutes; each extra nine costs far more than the last.
- Durability and availability are different properties; state both.
- Write consistency as user-visible rules, and apply strict rules only where invariants need them.
- Describe the traffic shape: ratio, peaks, hot keys, sizes, growth.
- Name the riskiest requirement and spend most of your design time on it.

## Further reading

- [Site Reliability Engineering, Chapter 4: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/): how SLIs and SLOs turn "reliable" into measurable targets.
- [The Site Reliability Workbook, Chapter 2: Implementing SLOs](https://sre.google/workbook/implementing-slos/): a practical walk-through of choosing indicators and targets per user journey.
- [The Tail at Scale (Dean and Barroso, 2013)](https://research.google/pubs/the-tail-at-scale/): why tail latency dominates in fan-out systems, with the source of the 63% example.
- [ISO/IEC 25010 product quality model](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010): a standard checklist of quality attributes to scan for anything you missed.
- [AWS Well-Architected Framework: Reliability Pillar](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html): one cloud provider's guidance on defining availability and recovery targets.
