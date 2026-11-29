---
theme: default
title: "Requirements and quality attributes"
info: "StackShade · System Design · Lesson 02"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/02-requirements-and-quality-attributes.md
---

# Requirements and quality attributes

From "fast and reliable" to numbers you can test

StackShade · System Design · Lesson 02

<!-- Say: In this lesson we learn to turn vague product language into requirements you can measure, and we do the downtime math behind the nines. -->

---

# Same sentence, two disasters

"Fast, reliable photo sharing. It should scale."

<v-clicks>

- Team 1: one server, local disk → loses every photo
- Team 2: multi-region, 3 replicas, CDN → 9 months, $40,000/month for 2,000 users

</v-clicks>

Both "met the requirements."

<!-- Say: Words without numbers cannot be judged right or wrong. Both teams did what the sentence said, and both failed. -->

---

# Three kinds of requirement

| Kind | Example |
|---|---|
| Functional | A user can upload a photo and share a link |
| Non-functional | 99% of photo page loads under 300 ms at the load balancer |
| Constraint | EU data stays in the EU; team of three; 8 weeks |

Test for an NFR: *could a dashboard tell you if it is met?*

<!-- Say: Functional says what, non-functional says how well, constraints are fixed limits. If no dashboard could check it, it is a wish. -->

---

# Latency is a distribution

- p50: half of requests are faster
- p99: 99% are faster
- Never "average latency"

Page with 20 calls: `0.99^20 ≈ 0.818`

→ **~18%** of page loads hit at least one p99-slow call

<!-- Say: Tail latency compounds in fan-out. With twenty backend calls, nearly one page load in five sees a p99-slow call. Averages hide this completely. -->

---

# The nines

| Availability | Per year | Per 30-day month |
|---|---|---|
| 99% | 3.65 days | 7.2 h |
| 99.9% | 8.76 h | 43.2 min |
| 99.95% | 4.38 h | 21.6 min |
| 99.99% | 52.56 min | 4.32 min |
| 99.999% | 5.26 min | 25.9 s |

`downtime = (1 − availability) × period`

<!-- Say: Each nine divides allowed downtime by ten. Four nines is about four minutes a month, less time than it takes a human to wake up and log in, so it effectively requires automated failover. -->

---

# Check one row

A year has `365 × 24 × 60 = 525,600 min`.

99.9% → `0.001 × 525,600 = 525.6 min = 8.76 h`

<!-- Say: Always be able to derive the table. Minutes per year times the unavailable fraction. -->

---

# Availability ≠ durability ≠ consistency

<v-clicks>

- **Availability:** can I get a correct answer now?
- **Durability:** is acknowledged data never lost?
- **Consistency:** do readers see the latest write?

</v-clicks>

A system can be down without losing data, or up while data is gone.

<!-- Say: These three are different properties needing different mechanisms. Durability comes from replication and backups; availability from redundancy and failover; consistency from coordination. -->

---

# More quality attributes

- **Scalability:** 10x peak with config + machines only
- **Cost:** per unit, e.g. < $0.002 per MAU
- **Security:** TLS 1.2+, private photos owner-only, deletion in 30 days
- Also: maintainability, observability, compliance

<!-- Say: Cost and security are requirements too. Write them per unit and make them testable. -->

---

# Anatomy of a measurable NFR

```mermaid
flowchart LR
    m[Metric] --> t[Target] --> p[Percentile / window] --> s[Scope] --> mp[Measurement point]
```

"p99 of `GET /feed` under 300 ms over 5-min windows, measured at the load balancer."

<!-- Say: Five parts. Each removes one source of ambiguity. The finished sentence becomes a dashboard and an alert. -->

---

# Vague → measurable

| Vague | Measurable |
|---|---|
| Highly available | 99.9% of valid redirects return 3xx in 1 s, per month, at the edge |
| Never lose data | RPO = 0 for metadata, 15 min for analytics |
| Scales to millions | 5,000 redirects/s peak, p99 < 50 ms, plan 3x in 12 months |

<!-- Say: Practice rewriting. If you cannot fill in all five parts, ask the product owner the question that is missing. -->

---

# Constraints, assumptions, scope

- **Constraints** eliminate options: budget, skills, law, deadline
- **Assumptions** must be written so others can challenge them
- **Scope:** in, out, open questions
- Tier targets: view path 99.95%, comments 99.5%

<!-- Say: Tiering targets by feature is one of the most effective ways to control cost. Not everything needs four nines. -->

---

# Worked example: URL shortener

- FRs: create code, redirect, custom alias, click counts
- Out: editing, QR codes, geo analytics
- Redirect: p99 < 50 ms; 99.95%/month → 21.6 min
- Create: 99.9%/month → 43.2 min
- Durability: RPO 0 for mappings, 5 min for clicks
- Cost: < $3,000/month

<!-- Say: Notice the redirect path gets stricter targets than the create path. Users care far more about old links working than about creating new ones. -->

---

# Do the numbers hang together?

500,000 links/day × 200 clicks = 100,000,000 clicks/day

`100,000,000 ÷ 86,400 ≈ 1,157 redirects/s` average

→ the path to design most carefully

<!-- Say: A quick consistency check. This rate is where our strictest targets apply, and it is the input to the next lesson. -->

---

# Common mistakes

- "Average latency"
- Mixing availability and durability
- Wrong period in downtime math
- Ten FRs, none deep
- No measurement point
- Unwritten assumptions

<!-- Say: The measurement point one is subtle: client and server teams will report different numbers for the same NFR unless you say where it is measured. -->

---

# Recap

- FR = what; NFR = how well, measurable; constraint = fixed
- Percentiles, not averages
- Downtime = `(1 − A) × period`
- Five-part NFRs
- Scope and tier targets

<!-- Say: You can now write a requirement set that a design can be judged against. -->

---

# Next: Back-of-the-envelope estimation

QPS, storage, bandwidth and growth in minutes.

[Lesson 03 →](../lessons/03-back-of-the-envelope-estimation.md) · [Lab 01](../labs/01-capacity-estimation.md)

<!-- Say: Next we turn these assumptions into QPS, storage and bandwidth. Then practice in lab one. -->
