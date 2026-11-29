---
title: "Capstone: production-style architecture"
slug: capstone
order: 4
stage: D
summary: "Choose an open-ended product, then deliver a production-style design document with diagrams and ADRs, a working vertical slice, a load test, a failure drill, a cost model and a recorded walkthrough."
level: advanced
estimatedHours: 40
status: draft
prerequisites:
  - 23-scoping-open-ended-problems
  - 24-capacity-and-cost-modeling
  - 25-comparing-architectures
  - 26-designing-apis-schemas-and-data-flows
  - 27-security-operations-and-migrations
  - 28-architecture-reviews-and-adrs
lastReviewed: 2026-11-29
---

## Brief

The capstone is your proof that you can do the whole job of a system designer, on a problem nobody has scoped for you:

1. Scope an ambiguous product.
2. Estimate its load and its cost.
3. Compare real alternatives.
4. Design APIs, data and flows.
5. Plan security, operations and migration.
6. Build the riskiest part.
7. Measure it and break it.
8. Defend the result in a review.

The deliverables match what a staff-level engineer would bring to an architecture review. Stage D lessons are the method: [Scoping open-ended problems](../../lessons/23-scoping-open-ended-problems.md), [Capacity and cost modeling](../../lessons/24-capacity-and-cost-modeling.md), [Comparing architectures](../../lessons/25-comparing-architectures.md), [Designing APIs, schemas and data flows](../../lessons/26-designing-apis-schemas-and-data-flows.md), [Security, operations and migrations](../../lessons/27-security-operations-and-migrations.md) and [Architecture reviews and ADRs](../../lessons/28-architecture-reviews-and-adrs.md).

### Choose a problem

Pick one of these, or propose your own of similar difficulty (your reviewer must approve it at milestone 1):

| Problem | Why it is hard | Related case study |
|---|---|---|
| Ticket booking for stadium events | Contention on seats, fairness, flash crowds, holds and payments | [Ticket booking](../../case-studies/13-ticket-booking.md) |
| Payments ledger for a marketplace | Double-entry correctness, idempotency, reconciliation, audit | [Payments and ledger](../../case-studies/12-payments-and-ledger.md) |
| Food delivery dispatch | Geospatial matching, real-time location, three-sided marketplace | [Food delivery](../../case-studies/11-food-delivery.md) |
| Multi-tenant SaaS analytics | Tenant isolation, noisy neighbours, per-tenant cost, migrations | [Multi-tenant SaaS](../../case-studies/16-multi-tenant-saas.md) |
| Distributed job scheduler | Exactly-once-ish execution, leases, time zones, backfills | [Distributed job scheduler](../../case-studies/15-distributed-job-scheduler.md) |
| Metrics and log ingestion | High write volume, retention tiers, query cost, cardinality | [Metrics and log ingestion](../../case-studies/14-metrics-and-log-ingestion.md) |

Do not read the related case study until your design (milestone 3) is frozen. Afterwards, add a section to your document comparing your design with it.

## Requirements

Your submission must meet all of the following.

### Scope

- **R1** A problem statement, users and personas, functional requirements (prioritized as must, should, could), and explicit non-goals.
- **R2** Quality attributes with numbers: latency targets per key operation, availability SLOs, durability, RPO and RTO, consistency needs per data type, and a security and compliance posture.
- **R3** At least 5 open questions that you answer with stated assumptions, each with the risk if the assumption is wrong.

### Design

- **R4** An estimate and capacity model: traffic (average and peak), storage growth over 3 years, bandwidth, and fleet size per tier. Show the formulas.
- **R5** At least two end-to-end architecture alternatives, compared on a weighted decision matrix (for example latency, cost, operability, team skills and time to market). Choose one.
- **R6** C4-style diagrams in Mermaid: a context diagram, a container diagram, and at least two sequence diagrams for the critical flows. Each diagram is followed by one sentence on what to notice.
- **R7** API contracts (OpenAPI excerpt or equivalent) for the critical flows, with error codes, idempotency and pagination.
- **R8** A data model with ownership per service, partition keys, indexes, retention, and the consistency mechanism for every cross-service invariant (transaction, saga, outbox or reconciliation).
- **R9** A security design: a threat model (STRIDE or similar) for the top risks, authentication and authorization, secrets, encryption, abuse controls and data privacy.
- **R10** An operations plan: SLIs, SLOs and burn-rate alerts, dashboards, runbooks for the top 3 incidents, deployment strategy and rollback, and backup and restore.
- **R11** A migration or rollout plan from a stated "today" (for example a monolith or a vendor product) to the new design, with reversible steps.

### Evidence

- **R12** A vertical slice: a working implementation of the *riskiest* flow end to end (for example "hold seat, then pay, then confirm" for ticket booking), with real storage and at least one asynchronous step.
- **R13** A load test of the slice with a stated goal, the method, the results (throughput, p50, p95 and p99, error rate) and the first bottleneck you found.
- **R14** A failure drill on the slice: at least 3 injected faults, with observed behaviour against expected behaviour, and a postmortem for one of them.
- **R15** A cost model: monthly cost at launch scale and at 10 times the scale, by component, with unit cost per business transaction (for example cost per 1,000 bookings). State the price assumptions and the biggest cost lever.

## Deliverables

1. **Design document** of 15 to 25 pages, based on the [design doc template](../../templates/design-doc.md). It covers R1 to R11 and R15, and includes a "comparison with the case study" appendix.
2. **ADRs**: at least 5, using the [ADR template](../../templates/adr.md). At least one must record a decision *against* the option you first preferred.
3. **Diagrams**: all Mermaid source in the repository, rendered in the document.
4. **Vertical slice repository** (R12) with one-command start, tests, and a README.
5. **Load test report** (R13): a 1- or 2-page appendix with charts or tables and the raw numbers.
6. **Failure drill report and postmortem** (R14).
7. **Cost spreadsheet or script** (R15), with inputs separated from formulas so a reviewer can change assumptions.
8. **Recorded walkthrough** of 12 to 15 minutes: the problem and key requirements (2 min), the architecture and one deep dive (6 min), evidence from load test and drill (4 min), trade-offs and what you would do next (2 min). Publish it as unlisted video and link it.
9. **Review log**: questions from at least one peer or mentor review, and how you answered or changed the design.

## Milestones

| # | Milestone | Output | Gate | Suggested time |
|---|---|---|---|---|
| 1 | Problem selection and scope | R1-R3, a one-page brief | Reviewer approves scope and non-goals | 4 h |
| 2 | Estimates and alternatives | R4-R5, first ADRs | Numbers checked by a peer | 5 h |
| 3 | Detailed design | R6-R11, design frozen | Architecture review (45 min, peer or mentor) | 10 h |
| 4 | Vertical slice | R12, tests | Demo of the critical flow | 10 h |
| 5 | Evidence | R13-R14, postmortem | Results reviewed against goals | 6 h |
| 6 | Cost, polish and walkthrough | R15, case-study comparison, recording, review log | Final submission | 5 h |

If the review at milestone 3 finds a major flaw, record it in an ADR and fix it. Do not hide it. Changing your mind with evidence scores higher than defending a weak choice.

## Evaluation rubric

Score each criterion from 0 to 4 and multiply by the weight. 100 points in total. 75 or more is a pass. 90 or more is distinction.

| Criterion | Weight | 0-1 (missing / weak) | 2 (adequate) | 3-4 (strong) |
|---|---|---|---|---|
| Scoping and requirements | 3 | Feature list only | Prioritized requirements with some numbers | Sharp non-goals, quantified quality attributes, assumptions with risk |
| Estimation and capacity | 2 | Missing or wrong by orders of magnitude | Correct traffic and storage | Full capacity model per tier, peak handling, growth, sensitivity analysis |
| Alternatives and decisions | 3 | One option presented | Two options compared | Weighted matrix, honest trade-offs, ADRs including a reversed decision |
| Architecture, API and data design | 4 | Boxes and arrows only | Coherent design with APIs and schema | Clear ownership, partitioning, invariants and their mechanisms, idempotency, evolution path |
| Security and operations | 3 | Afterthought | Auth, basic SLOs and monitoring | Threat model, abuse controls, SLO alerts, runbooks, rollback, backup and restore tested or credibly planned |
| Vertical slice | 3 | Does not run | Critical flow works | Riskiest flow end to end with an asynchronous step, tests, one-command start |
| Load test and failure drill | 3 | Missing | Numbers reported | Goal-driven tests, bottleneck found and explained, 3 or more faults with expected vs observed, good postmortem |
| Cost model | 2 | Missing | Monthly total | By component, at two scales, unit economics, top cost lever named |
| Communication and walkthrough | 2 | Unclear or too long | Clear and within time | Tells a story from problem to evidence, handles trade-offs, diagrams carry the explanation |

Total = sum of (score × weight). The maximum is `4 × 25 = 100`.

## Stretch goals

- Multi-region version of the critical flow, with a failover drill and measured RPO and RTO.
- A chaos experiment that runs automatically in CI against the slice (for example kill a worker during the load test and assert on the invariant).
- A schema migration rehearsal: expand, migrate and contract with dual writes, run under load with zero errors.
- A capacity plan for a predicted 50 times event (a big launch or sale), with pre-scaling, load shedding and a war-room runbook.
- An external review: present to someone outside the course and include their written feedback.

## Hints

- Find the riskiest assumption first and build the slice around it. A slice that proves the easy part proves nothing.
- Write the non-goals early and defend them. Most capstones fail by scope creep, not by bad architecture.
- Estimates do not need to be precise, but they must be traceable. Every number in the cost model should point back to an input.
- In the decision matrix, set the weights *before* you score the options. Otherwise the matrix only justifies what you already wanted.
- For the load test, decide what "good" means before you run it (for example "500 bookings/s at p99 under 300 ms with 0 oversold seats"). A number without a target is not a result.
- The failure drill should test your design's specific claims ("a worker crash does not double-charge"), not only generic faults.
- Rehearse the walkthrough with a timer. Cut slides, not evidence.
- Revisit the earlier projects: your URL shortener estimates, notification queue design and chat failover drill are all reusable patterns. [Foundation](../foundation-url-shortener/README.md), [Intermediate](../intermediate-notification-platform/README.md), [Advanced](../advanced-multi-region-chat/README.md).
