---
title: "Requirements and quality attributes"
subtitle: "From a vague idea to a testable spec"
---

<!-- layout: title -->
# Requirements and quality attributes
From a vague idea to a short, testable spec

???
In this lesson we take a vague product idea and turn it into a spec you can design against. This is the first step of the design loop from lesson 01. By the end, you will write latency, availability, durability and consistency targets as numbers, and you will know how to find the requirement that can sink a design.

---

<!-- layout: statement -->
# "Fast and never goes down" is not a requirement
You cannot test it, size it, or know when you are done.

???
Here is a typical request from a product owner. It sounds clear, but it tells you nothing about how many servers you need or which database to choose. Our job is to turn sentences like this into statements that a measurement or a test could check.

---

<!-- layout: numbers -->
# A launch night that went wrong
- **40 tables** released at 10:00
- **5,000 people** pressing Book in one minute
- **52 bookings** accepted for 40 tables

???
These numbers are illustrative. A booking service was fast and stayed up, yet it sold more tables than existed, because two requests could both read one table left. Nobody wrote down never double-book, so nobody designed for it. The cost was not downtime; it was angry diners at the door.

---

<!-- layout: diagram -->
# Three clauses of a requirements contract
```mermaid
flowchart LR
    Idea["Vague idea"] --> F["What: functional"]
    Idea --> N["How well: non-functional"]
    Idea --> C["Within what: constraints"]
    F --> Spec["Written spec"]
    N --> Spec
    C --> Spec
```
Every line must be checkable by a measurement or a test.

???
Think of requirements as a contract with three clauses. Functional requirements say what the system does. Non-functional requirements say how well. Constraints are the limits you must work within. All three end up in one short written spec.

---

<!-- layout: bullets -->
# Functional requirements: verbs and actors
- Write user actions as verbs: **search, book, cancel**
- Name the actor: diner, restaurant staff, job, partner API
- Rank: **must have**, should have, out of scope
- Writing out-of-scope is a decision, not an omission

???
Find functional requirements by listing what each actor does, as verbs. Then rank them. You can design two or three flows well, so pick the must-haves. Writing an explicit out-of-scope list stops scope creep and tells reviewers you made a choice.

---

<!-- layout: section -->
# Non-functional targets
Latency, availability, durability, consistency, freshness

???
Now the part where most design decisions come from. Two systems with identical features can need completely different architectures because of these numbers. We will make each one measurable.

---

<!-- layout: compare -->
# Latency: averages hide pain
## Average view
- 980 requests at 50 ms
- 20 requests at 2,000 ms
- Average: **89 ms**, looks fine
## Percentile view
- p99 is **2,000 ms**
- 20 calls per page: **33%** hit a slow one
- Write targets as p50 and p99

???
Here is why we use percentiles. The average of these thousand requests is under 90 milliseconds. But the p99 is two seconds, and a page that makes twenty such calls hits at least one slow call about a third of the time. Always state the operation, the percentile, the threshold and where it is measured.

---

<!-- layout: anim -->
# Average versus p99
```anim
{
  "type": "bars",
  "title": "1,000 requests, two summaries",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "980 requests", "value": 50 }, { "label": "20 requests", "value": 2000 }], "caption": "980 requests take 50 ms; 20 take 2,000 ms." },
    { "bars": [{ "label": "average", "value": 89 }, { "label": "p99", "value": 2000 }], "highlight": ["p99"], "caption": "The average says 89 ms; the p99 says 2 seconds." }
  ]
}
```
Write latency targets as percentiles.

???
Here are a thousand requests: nine hundred eighty take fifty milliseconds and twenty take two seconds. The average comes out at eighty-nine milliseconds, which looks fine on a dashboard. But sort them and the nine hundred ninetieth request takes two full seconds. That is the p99, and it is what your unluckiest users feel.

---

<!-- layout: diagram -->
# Fan-out makes rare slowness common
```mermaid
flowchart LR
    U["Request"] --> A["Aggregator"]
    A --> S1["Server 1"]
    A --> S2["Server ..."]
    A --> S3["Server 100"]
    S1 --> R["Wait for slowest"]
    S2 --> R
    S3 --> R
```
1% slow per server, 100 servers: about 63% of requests slow.

???
When one request waits on many servers, its latency is the slowest branch. Dean and Barroso's example: if each server is slow one percent of the time, a request touching a hundred servers is slow about sixty-three percent of the time. That is why tail latency targets matter so much in fan-out designs.

---

<!-- layout: numbers -->
# Availability: nines into minutes (30-day month)
- **99.9%** allows 43.2 minutes down
- **99.95%** allows 21.6 minutes down
- **99.99%** allows 4.32 minutes down
- **99.999%** allows 25.9 seconds down

???
Convert every availability target into allowed downtime: one minus the target, times the period. Three nines gives you about forty-three minutes a month. Four nines gives you four minutes, which is less than the time for a person to read an alert and log in. So four nines implies automatic failover, and that costs real money.

---

<!-- layout: compare -->
# Availability is not durability
## Availability
- Can users get a correct answer now?
- Outage: one hour of errors
- Fixed by redundancy and failover
## Durability
- Is accepted data still there later?
- Failure: a confirmed booking vanishes
- Fixed by replicas across failure domains

???
These two get confused all the time. A system can be down for an hour and lose nothing, or be up and silently missing yesterday's writes. State both. A good durability rule reads: a confirmed booking survives the loss of any single machine or zone.

---

<!-- layout: bullets -->
# Consistency as user-visible rules
- **No double booking:** one table, one slot, one holder
- **Read your writes:** my booking shows immediately for me
- **Bounded staleness:** others' search may lag 30 seconds
- **Freshness:** new restaurants appear in search within 5 minutes

???
At the requirements stage, do not name consistency models yet. Write rules a user could notice. The big win is seeing that different data needs different rules. Here only the booking itself is strict; search can be stale, which makes most of the system cheap.

---

<!-- layout: bullets -->
# Constraints cut the solution space
- Team size and skills
- Existing systems you must reuse
- Regulation such as **data residency**
- Deadline and monthly budget

???
Constraints are not goals to trade off. They are facts. A team of four who know a relational database well is a stronger argument against an exotic store than any benchmark. A data residency rule can decide where your servers live before you draw a single box.

---

<!-- layout: bullets -->
# Describe the traffic shape
- **Read/write ratio**, for example 50:1
- Access pattern: key lookup, range scan, search
- Object size and growth over 12 to 24 months
- **Peak-to-average** ratio and bursts
- **Hot keys:** one item gets far more traffic

???
Before estimating, collect the facts that shape traffic. The ratio tells you whether caches and replicas help. Bursts and hot keys often matter more than totals. Lesson 03 turns these facts into numbers.

---

<!-- layout: statement -->
# Find the riskiest requirement
The one that forces a redesign, not a tuning pass, if you get it wrong.

???
Look for strict invariants under contention, latency targets with no room for round trips, extreme fan-out, or regulatory rules about where data lives. Name it out loud. Then spend most of your design time on it, because standard building blocks usually cover the rest.

---

<!-- layout: numbers -->
# Worked example: table booking (illustrative)
- **10M searches/day**, about 580/s at dinner peak
- **200k bookings/day**, about 23/s at peak
- **83 attempts/s** on one restaurant during a release
- **50:1** read/write ratio

???
Here is the booking service in numbers. Ten million searches a day is about one hundred sixteen per second on average, and we assume five times that at dinner. Bookings are tiny in total. The number that matters is eighty-three attempts per second on forty rows for one restaurant. That is contention, not capacity.

---

<!-- layout: anim -->
# One place says yes exactly once
```anim
{
  "type": "sequence",
  "title": "Two diners race for the last table",
  "participants": ["Diner A", "Diner B", "Service", "Database"],
  "messages": [
    { "from": "Diner A", "to": "Service", "label": "book table 7", "caption": "Diner A asks for the last table." },
    { "from": "Diner B", "to": "Service", "label": "book table 7", "caption": "Diner B asks for it too." },
    { "from": "Service", "to": "Database", "label": "UPDATE if free (A)", "caption": "A's conditional update runs first." },
    { "from": "Database", "to": "Service", "label": "1 row updated", "caption": "A wins the row." },
    { "from": "Service", "to": "Database", "label": "UPDATE if free (B)", "caption": "B's update finds the row taken." },
    { "from": "Database", "to": "Service", "label": "0 rows updated", "caption": "B is rejected, not double-booked." }
  ]
}
```
The riskiest requirement shapes the core design.

???
This is the riskiest requirement in action. Two diners try to book the last table at the same moment. The service sends each booking as a conditional update that only succeeds if the table is still free. The first one updates one row and wins; the second updates zero rows and is told the table is gone.

---

<!-- layout: code -->
# The spec fits on one screen
```text
FUNCTIONAL: search; book; cancel; restaurant edits tables
OUT OF SCOPE: payments, reviews, deposits
SCALE: 10M searches/day, 200k bookings/day, 50:1
LATENCY: search p99 < 400 ms; booking p99 < 1 s
AVAILABILITY: search 99.9%, booking 99.95% (30 days)
CONSISTENCY: no double booking; search stale <= 30 s
DURABILITY: confirmed booking survives loss of one zone
CONSTRAINTS: 4 engineers, relational DB, EU data, 10 weeks
RISKIEST: contention on hot table releases
```

???
This is the output of fifteen minutes of questions. Notice how much architecture it already decides. Search can use caches and replicas. Every booking for a slot must go through one place that can say yes exactly once. We have not drawn a box yet.

---

<!-- layout: quiz -->
# A service targets 99.99% monthly availability. What does that imply?
- Nothing special; a good on-call engineer can fix outages
- About 43 minutes of downtime allowed per month
- About 4 minutes per month, so failover must be automatic (correct)
- Data can never be lost

???
Four nines over a thirty-day month is about four point three minutes. That is shorter than a human response, so recovery must be automated. Forty-three minutes is three nines. And availability says nothing about data loss; that is durability.

---

<!-- layout: recap -->
# Recap
- Spec = what, how well, within what limits
- Every target names metric, threshold, percentile and where measured
- Convert nines to minutes; availability is not durability
- Strict consistency only where invariants need it
- Describe ratio, peaks and hot keys
- Name the riskiest requirement and design around it

???
To recap: write requirements as a short spec of testable lines. Use percentiles and downtime minutes, not adjectives. Keep strict rules for the few places that need them. And find the riskiest requirement early, because it decides your main deep dive. Next, lesson 03 turns these assumptions into estimates.
