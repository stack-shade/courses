---
title: "Comparing architectures"
slug: 25-comparing-architectures
order: 25
stage: D
module: architecture-mastery
summary: "Compare two or three candidate architectures for one prompt with weighted criteria, reversibility and evidence, and pick one you can defend."
level: advanced
estimatedMinutes: 50
status: draft
prerequisites: [24-capacity-and-cost-modeling]
objectives:
  - "Explain why architecture choices must be compared against explicit, weighted criteria derived from requirements"
  - "Calculate a weighted decision matrix score and test how sensitive the winner is to the weights"
  - "Compare one-way and two-way door decisions and adjust the amount of analysis to match"
  - "Design two or three genuinely different candidate architectures for one prompt"
  - "Diagnose résumé-driven and novelty-driven design in a proposal"
tags: [architecture, trade-offs, decision-making, adr]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../templates/adr.md
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/16-multi-tenant-saas.md
slides: ../slides/25-comparing-architectures.md
video: null
lastReviewed: 2026-11-29
---

# Comparing architectures

## Why this matters

Your team is building **Tabby**, a group expense-splitting app. Friends on a trip add expenses ("Ana paid 120 EUR for dinner, split four ways"). Tabby keeps a running balance for every group and suggests the fewest payments that settle everyone up. Lessons 23 and 24 produced the brief and the numbers: 2 million monthly active users, about 600,000 daily active users, a peak of roughly 1,400 requests per second of which about 77 per second add expenses, and a hard requirement that balances must never be wrong. A wrong balance tells one friend to pay another money they do not owe.

In the first design meeting three engineers propose a single Postgres-backed service, an event-sourced system on a streaming platform, and serverless functions on a managed document store. Each proposal is reasonable. The meeting goes in circles because nobody has said what "better" means.

This lesson gives you a repeatable way to end that circle: criteria from requirements, weights, evidence-backed scores, a sensitivity check, and the most care on decisions that are hardest to undo. The goal is not a number that decides for you, but a conversation about the product instead of about taste.

## Mental model

Think of buying a used car with a friend. Instead of arguing about which one "feels better", you agree first that safety matters most and running cost second, then check each car against that list. You also notice that the paint can be changed later for little money, while the engine cannot.

Precisely: an **architecture comparison** evaluates a small set of candidate designs against **criteria** derived from functional and non-functional requirements. Each criterion has a **weight** that reflects its importance to this product, now. Each candidate gets a **score** per criterion backed by evidence: an estimate, a benchmark, a prototype, prior incident data or a documented constraint. The **weighted score** is the sum of weight times score. Alongside the scores, each decision is classified by **reversibility**: a **two-way door** can be undone cheaply (change a cache TTL, swap a load balancer algorithm), while a **one-way door** is expensive or impossible to undo (choose the primary datastore, publish a public API, pick a data residency region). One-way doors deserve slow, careful analysis. Two-way doors deserve a quick decision and a measurement.

## How it works

### Step 1: derive criteria from requirements, not from technology

Criteria come from the brief. For Tabby they are:

| Criterion | Source in the brief | How we will measure it |
|---|---|---|
| Correctness of balances | "Balances must never be wrong" | Can the design make an expense and its balance changes atomic? |
| Operational simplicity | Team of 5 engineers, no dedicated SRE | Count of distinct systems on call; failure modes per system |
| Cost at current scale | Budget target from lesson 24 | Monthly cost from the cost model |
| Scale headroom | 10x growth in 2 years | Peak write and read QPS the design handles without re-architecture |
| Time to first release | Launch in 4 months | Estimated engineer-weeks to an end-to-end slice |
| Auditability | Users dispute balances | Can we show exactly which expenses produced a balance? |

Notice what is missing: "modern", "event-driven", "cloud-native". Those are properties of solutions, not needs. "Event-driven" might serve auditability, but then auditability is the criterion.

### Step 2: generate genuinely different candidates

Two or three candidates is the sweet spot: one is not a comparison, and five means weak ones were not eliminated. Candidates should differ on the axes that matter, not only in vendor names.

- **A. Modular monolith on a relational database.** One deployable service with modules for groups, expenses, balances and notifications. One Postgres primary with a synchronous standby and two read replicas. An expense insert and the balance updates commit in one transaction. Notifications go through an outbox table to a queue.
- **B. Event-sourced services on a log.** Expenses are events appended to a partitioned log keyed by group. A balance service consumes events and maintains a projection. Reads hit the projection. The log is the source of truth.
- **C. Serverless on a managed document store.** Functions behind an API gateway. Each group is a document holding members, recent expenses and balances. Writes use conditional updates on the group document.

```mermaid
flowchart LR
  subgraph A[Candidate A: modular monolith]
    A1[API + modules] --> A2[(Postgres primary)]
    A2 --> A3[(Read replicas)]
    A1 --> A4[Outbox -> queue -> notifier]
  end
  subgraph B[Candidate B: event sourced]
    B1[Command API] --> B2[[Partitioned log]]
    B2 --> B3[Balance projector]
    B3 --> B4[(Projection store)]
    B5[Query API] --> B4
  end
  subgraph C[Candidate C: serverless]
    C1[API gateway] --> C2[Functions]
    C2 --> C3[(Document store: group docs)]
  end
```

Notice that the three candidates put the correctness boundary in different places: one database transaction in A, one log partition plus an asynchronous projection in B, and one document's conditional write in C.

### Step 3: weight the criteria

Spread 100 points across criteria before scoring, so the weights cannot be bent to favour a candidate you already like. For Tabby:

| Criterion | Weight |
|---|---|
| Correctness of balances | 30 |
| Operational simplicity | 20 |
| Time to first release | 15 |
| Auditability | 15 |
| Cost at current scale | 10 |
| Scale headroom | 10 |

Scale headroom is only 10 because lesson 24 showed 10x growth still means only about 770 expense writes per second (roughly 9,000 row writes per second) at peak, which a well-indexed relational primary with partitioning by group could plausibly handle, and a later split is possible. If the brief had said "100 million users at launch", the weights would be different. Weights are a statement about context.

### Step 4: score with evidence

Score each candidate from 1 (poor) to 5 (excellent) per criterion, with the evidence written next to each score. A score without evidence is an opinion.

### Step 5: classify reversibility and decide the depth of analysis

List the decisions inside each candidate and mark each one. In candidate A, "Postgres as primary store" is a one-way door: migrating years of financial data later is a project (see lesson 27). "Modular monolith rather than services" is closer to a two-way door if the module boundaries are enforced, because a well-bounded module can be extracted later. "Which queue for notifications" is a two-way door behind the outbox. Spend your prototype time on the one-way doors.

```mermaid
flowchart TD
  D[Decision] --> Q1{Cheap to undo within weeks?}
  Q1 -- yes --> T[Two-way door: decide fast, measure, revisit]
  Q1 -- no --> Q2{Does it lock in data shape, public contract or vendor?}
  Q2 -- yes --> O[One-way door: prototype, review, write ADR]
  Q2 -- no --> M[Treat as one-way until proven cheap]
```

Notice that the default for an unclear case is to treat it as one-way: misclassifying a one-way door as two-way is the costly error.

### Step 6: run a sensitivity check and record the decision

Change the weights within plausible ranges and see if the winner changes. If a small change flips the result, the decision is close and the real driver is whatever criterion moved it, so discuss that criterion directly. Record the outcome in an ADR (lesson 28) with the rejected options and the reasons.

## Worked example

Here is the scored matrix for Tabby. Scores are 1 to 5. Weighted score equals weight times score.

| Criterion (weight) | A: monolith + Postgres | B: event sourced | C: serverless + doc store |
|---|---|---|---|
| Correctness (30) | 5: one ACID transaction covers expense plus balances | 3: log append is atomic per partition, but projection lag means reads can be stale; needs idempotent projector | 4: conditional write on one group document is atomic; cross-group features would need transactions the store may limit |
| Ops simplicity (20) | 4: one service, one database, a queue | 2: log cluster, projector, projection store, replay tooling | 4: little to run, but cold starts, limits and vendor tooling to learn |
| Time to release (15) | 5: team has shipped this shape before; estimate 10 engineer-weeks | 2: new paradigm; estimate 22 engineer-weeks | 3: estimate 14 engineer-weeks |
| Auditability (15) | 3: expense rows are immutable and an audit table records edits | 5: the event log is the audit trail | 2: group document is overwritten; needs separate history |
| Cost (10) | 4: about H$7,700/month (hypothetical, from the lesson 24 model) | 2: about H$17,500/month (hypothetical) | 4: about H$7,000/month at current load (hypothetical) |
| Scale headroom (10) | 3: 10x growth is about 9,000 row writes/s, one primary with care; shard by group later | 5: partitions scale out | 4: scales per document; hot large groups hit per-item write limits |

Weighted totals:

- A: 30x5 + 20x4 + 15x5 + 15x3 + 10x4 + 10x3 = 150 + 80 + 75 + 45 + 40 + 30 = **420**
- B: 30x3 + 20x2 + 15x2 + 15x5 + 10x2 + 10x5 = 90 + 40 + 30 + 75 + 20 + 50 = **305**
- C: 30x4 + 20x4 + 15x3 + 15x2 + 10x4 + 10x4 = 120 + 80 + 45 + 30 + 40 + 40 = **355**

The maximum possible is 100 x 5 = 500, so A scores 84% of maximum, C 71% and B 61%.

**Sensitivity check.** Suppose a reviewer argues that auditability deserves 25 and time to release only 5. New totals: A = 150 + 80 + 25 + 75 + 40 + 30 = 400; B = 90 + 40 + 10 + 125 + 20 + 50 = 335; C = 120 + 80 + 15 + 50 + 40 + 40 = 345. A still wins. How far would weights have to move for B to beat A? Each point moved from time to release to auditability changes A by (3 - 5) = -2 and B by (5 - 2) = +3, so the gap closes by 5 per point. The starting gap is 420 - 305 = 115, so more than 23 points would have to move. Time to release only has 15 points to give, so this shift alone can never make B win. The conclusion is robust.

**Hybrid move.** The matrix also shows where A is weak: auditability scores 3. You do not have to adopt B to fix that. Make expense rows append-only (edits become reversing entries, like a ledger) and keep the outbox events as a durable history. That raises A's auditability to 4 at small cost, borrowing the best idea of B without its operational load. Good comparisons often end in an improved candidate, not a pure winner.

**Reversibility map for A.**

| Decision | Door | Why | Analysis depth |
|---|---|---|---|
| Relational store for balances | One-way | Financial history is costly to migrate | Prototype the balance transaction, load test at 3x peak |
| Partition key = `group_id` if sharded later | One-way | Rewrites every row and every query | Validate with access patterns in lesson 26 |
| Public API shape `/groups/{id}/expenses` | One-way once mobile apps ship | Old app versions live for years | Review contract, version from day one |
| Monolith rather than services | Mostly two-way | Module boundaries allow later extraction | Enforce module boundaries in CI |
| Notification queue product | Two-way | Hidden behind outbox relay | Pick the one the team knows |
| Cache TTL for group summaries | Two-way | Config change | Pick 30 s, measure |

## Trade-offs and failure modes

Decision matrices are useful, but they have failure modes of their own.

| Technique | Helps with | Fails when | Mitigation |
|---|---|---|---|
| Weighted decision matrix | Making priorities explicit; separating weighting from scoring | Weights are tuned after scoring to favour a pet design; false precision | Fix weights first; run sensitivity checks; show evidence per cell |
| Prototype or spike | Replacing guesses with measurements on one-way doors | Prototype becomes production without hardening | Time-box; delete or explicitly productize |
| Architecture Tradeoff Analysis (ATAM-style) | Large, high-risk systems with many stakeholders | Too heavy for a five-person team | Borrow the idea of quality-attribute scenarios, skip the ceremony |
| "Industry standard" argument | Reducing novelty risk | The standard was built for a different scale or problem | Ask for the requirement the standard serves |

Other failure modes:

- **False precision.** 420 against 405 is a tie. Treat differences under about 10% of maximum as close.
- **Correlated criteria.** "Ops simplicity" and "time to release" both reward familiarity, so one advantage can be counted twice.
- **Résumé-driven design.** Choosing a technology because it looks good on a CV, then justifying it backwards. Signs: the technology appears before the requirement it serves; its benefits are vivid while its cost and on-call burden are absent. The cure is the matrix plus one rule: every component must name the requirement that forces it.

## Common mistakes

- Comparing products ("Kafka vs RabbitMQ") before comparing shapes ("log with replay vs queue with deletion").
- Scoring without evidence, so the matrix reflects confidence instead of facts.
- Ignoring the team: a design the team cannot operate at 3 a.m. is not a good design for that team.
- Treating every decision as one-way, which slows everything, or every decision as two-way, which locks in mistakes.
- Presenting only the winner instead of the rejected options and why they lost.

## Try it

Take the Tabby prompt and add one requirement: "Groups can include members in two countries with different data residency rules, and each member's personal data must stay in their country."

1. Add a criterion for data residency and give it a weight. Remove points from other criteria so the total stays 100.
2. Re-score A, B and C on the new criterion. What evidence would you need for each score?
3. Recompute totals. Does the winner change?
4. Identify which decisions just became one-way doors.
5. Write a one-paragraph decision, listing the rejected options and why. Keep it; you will turn it into an ADR in lesson 28 using [the ADR template](../templates/adr.md).

Self-check: legal constraints are often better treated as **filters** (a candidate that cannot meet them is eliminated) than as weighted criteria.

## Knowledge check

1. Why should weights be fixed before candidates are scored?

<details><summary>Answer</summary>
Weights express what the product needs. If you score first, you know which candidate each weight favours, and it becomes easy, consciously or not, to tune the weights so your preferred design wins. Fixing weights first keeps the priorities independent of the candidates, and a sensitivity check afterwards shows whether the result depends on a contested weight.
</details>

2. Candidate X scores 410 and candidate Y scores 395 out of 500. What should you conclude, and what should you do next?

<details><summary>Answer</summary>
The difference is 15 points, 3% of the maximum, which is within scoring noise. Treat it as a tie. Identify the one or two highest-weight criteria where the candidates differ most, gather better evidence for those (prototype, benchmark, cost model), and decide on that basis. Also check reversibility: if one option keeps more doors open, prefer it when scores are close.
</details>

3. Classify each as a one-way or two-way door and explain: (a) choosing `user_id` as the shard key for a 20 TB table, (b) switching a load balancer from round robin to least connections, (c) publishing a public REST endpoint used by third-party integrators.

<details><summary>Answer</summary>
(a) One-way: changing the shard key means rewriting and moving all 20 TB and changing every query that relies on the key. (b) Two-way: it is a configuration change that can be reverted in minutes and measured directly. (c) One-way in practice: once external clients depend on the contract, removing or changing it needs a long deprecation period, so design and review it carefully and version it.
</details>

4. A proposal adds a graph database "for future social features" to an app whose current requirements involve no graph queries. What is the problem, and how would you respond in a review?

<details><summary>Answer</summary>
This looks like résumé-driven or speculative design: a component that does not trace to any current requirement. It adds operational load, cost and another failure mode now, for a benefit that may never arrive. In review, ask which requirement forces it. If none does, defer it, note the possible future need in the design doc's "future work", and keep the data model flexible enough (for example, a relationships table) that the decision can be made later with real access patterns.
</details>

## Summary

- Derive criteria from the requirements brief; a technology property is not a criterion unless it serves a requirement.
- Generate two or three candidates that differ on the axes that matter, including one that breaks the main assumption.
- Fix weights before scoring, score with written evidence, and run a sensitivity check; small differences are ties.
- Classify decisions by reversibility and spend analysis on one-way doors; decide two-way doors quickly and measure.
- Guard against résumé-driven design by requiring every component to name the requirement that forces it.
- Good comparisons often end with an improved candidate that borrows the best ideas of the others.

## Further reading

- [Jeff Bezos, 2015 Letter to Shareholders](https://www.aboutamazon.com/news/company-news/2015-letter-to-shareholders) — the original description of Type 1 (one-way) and Type 2 (two-way) door decisions.
- [Kazman, Klein and Clements, "ATAM: Method for Architecture Evaluation" (SEI technical report CMU/SEI-2000-TR-004)](https://insights.sei.cmu.edu/library/atam-method-for-architecture-evaluation/) — the primary source for scenario-based evaluation of quality-attribute trade-offs.
- [Michael Nygard, "Documenting Architecture Decisions"](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) — the short post that introduced ADRs, where comparison results end up.
- [Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly)](https://dataintensive.net/) — chapters 1, 7 and 11 give the vocabulary to score correctness and scale criteria honestly.
- [Dan McKinley, "Choose Boring Technology"](https://mcfunley.com/choose-boring-technology) — a practitioner's argument for spending limited "innovation tokens" carefully, the antidote to résumé-driven design.

## Next

Continue with [Designing APIs, schemas and data flows](26-designing-apis-schemas-and-data-flows.md), where candidate A becomes a concrete API contract, schema and read/write paths. Practise the comparison method on [the payments and ledger case study](../case-studies/12-payments-and-ledger.md) and record your choice for the [capstone](../projects/capstone/README.md).
