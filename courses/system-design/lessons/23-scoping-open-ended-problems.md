---
title: "Scoping open-ended problems"
slug: 23-scoping-open-ended-problems
order: 23
stage: D
module: architecture-mastery
summary: "Turn a vague product prompt into a written requirements brief with users, journeys, scope, success metrics and a time-boxed plan for an interview or a design review."
level: advanced
estimatedMinutes: 50
status: draft
prerequisites: [02-requirements-and-quality-attributes, 03-back-of-the-envelope-estimation, 22-multi-region-architecture]
objectives:
  - "Explain why scoping is the highest-leverage step of any open-ended design."
  - "Design a set of clarifying questions that separate users, journeys, constraints and quality attributes."
  - "Write a one-page requirements brief with explicit in-scope, out-of-scope and success metrics."
  - "Compare the structure of a 45-minute design interview with a real-work design review."
  - "Diagnose a scope that is too broad, too narrow or missing a decision-forcing constraint."
tags: [requirements, scoping, interviews, design-review, architecture]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../case-studies/05-news-feed.md
  - ../case-studies/11-food-delivery.md
  - ../case-studies/16-multi-tenant-saas.md
slides: ../slides/23-scoping-open-ended-problems.md
video: null
lastReviewed: 2026-11-29
---

# Scoping open-ended problems

## Why this matters

A product lead drops a one-line message into your team channel: "We want to let friends split group expenses in the app. Can you design it?" The feature will ship as Tabby, and this stage follows its design from prompt to review. Two engineers start the same day. The first opens a diagramming tool and draws a load balancer, three services, a Kafka cluster and a sharded database. The second writes eleven questions and books a 20-minute call.

A week later, the first design is detailed and wrong. It assumed real-time balances for millions of concurrent users, but the product lead wanted a pilot for 50,000 users in one country, with settlement through an existing payments partner. The expensive part of the problem was never throughput. It was correctness of balances when people edit or delete past expenses, plus currency conversion. The second engineer found that in the call.

Open-ended prompts are open on purpose. In both cases, the first deliverable is not an architecture. It is a shared, written understanding of **who** the system serves, **what** it must do, **how well** it must do it, and **what it will not do**. Every later decision in Stage D (capacity, cost, architecture comparison, API design, migrations and reviews) is only as good as that brief.

## Mental model

Think of scoping as drawing the frame before painting the picture. An architect asked to "design a house" first asks how many people will live there, what the budget is, where the plot is, and whether anyone uses a wheelchair. None of those answers is a drawing. All of them change the drawing.

More precisely: **scoping is the process of converting an ambiguous goal into a bounded, testable problem statement.** Its output is a requirements brief with five parts:

1. **Users and journeys.** Who acts on the system, and the few end-to-end paths that matter most.
2. **Functional scope.** What the system must do now (in scope), later (deferred) and never (out of scope).
3. **Quality attributes.** Measurable targets for latency, availability, durability, consistency, privacy and cost.
4. **Constraints.** Facts you cannot change: deadlines, team size, existing systems, regulation, budget.
5. **Success metrics.** How everyone will know the system worked, in product terms and engineering terms.

A brief is "done" when two engineers reading it would make the same top three design decisions.

## How it works

### Step 1: Restate and identify the decision-forcing unknowns

Start by restating the prompt in your own words. "So we are building a way for a group of people to record shared costs and see who owes whom?"

Then ask: **which unknowns would change the architecture?** Not every question matters equally. "What colour is the button?" changes nothing. "Do balances have to be exact to the cent at all times?" changes the data model, the consistency boundary and the test strategy. Prioritise questions by how much the answer would move the design.

### Step 2: Ask clarifying questions in four buckets

A useful checklist groups questions so you do not forget a whole category:

| Bucket | Example questions for the expense app | Why the answer matters |
|---|---|---|
| Users and scale | How many users at launch and in 2 years? Group size? Expenses per user per month? | Drives QPS, storage, partitioning |
| Journeys and features | Must users edit past expenses? Multiple currencies? Settle up inside the app? | Drives data model and integrations |
| Quality attributes | How fresh must a balance be? Acceptable downtime? Is losing an expense ever acceptable? | Drives consistency, replication, backups |
| Constraints | Deadline? Team size? Existing auth and payments? Regulatory region? | Drives build-vs-buy and how ambitious to be |

When nobody can answer, **state an assumption out loud and write it down**: "I will assume a maximum group size of 50 people; if groups can be 10,000, the fan-out on balance updates changes." Named assumptions let reviewers correct you cheaply.

### Step 3: Name users and map the critical journeys

List actors, not screens. For the expense app: a group member, a group creator, a payments partner (a system actor) and a support agent. Then write the two to four **critical user journeys** (CUJs) end to end. A journey has a trigger, steps and an outcome:

- *Add expense:* member enters "Dinner, 120.00 EUR, split equally among 4" and every member sees updated balances.
- *View balances:* member opens a group and sees who owes whom, simplified to the fewest transfers.
- *Settle up:* member pays another member through the partner and the debt clears.

CUJs become the backbone of the API (lesson 26), the SLOs (lesson 19) and the load test in your capstone.

```mermaid
flowchart LR
    P["Vague prompt<br/>'let friends split expenses'"] --> Q["Clarifying questions<br/>4 buckets"]
    Q --> A["Answers +<br/>named assumptions"]
    A --> U["Users and<br/>critical journeys"]
    U --> S["Scope:<br/>in / deferred / out"]
    S --> N["Quality targets<br/>and constraints"]
    N --> M["Success metrics"]
    M --> B["One-page<br/>requirements brief"]
    B -. "review finds gap" .-> Q
```

Notice the dashed loop: a brief is reviewed and revised, and a gap found later sends you back to questions, not straight to diagrams.

### Step 4: Draw the scope line in three columns

Use three columns, not two. "Deferred" is the honest home for features someone wants but that would not change the first design.

| In scope (v1) | Deferred (v2+) | Out of scope |
|---|---|---|
| Groups up to 50 members | Receipt photo OCR | Acting as a bank or holding funds |
| Equal, exact and percentage splits | Recurring expenses | Credit scoring |
| Edit and delete with full history | Multi-country tax reports | Crypto settlement |
| Single currency per expense, 30 currencies | Offline-first mobile sync | Ads |
| Settle up via existing payments partner | Public API for third parties | |

A good test for an out-of-scope item: would including it force a different architecture, a different regulator or a different team? "Holding funds" would make you a regulated money transmitter; that alone justifies a hard line.

### Step 5: Turn adjectives into numbers

"Fast", "reliable" and "secure" are not requirements. Convert each into a measurable target tied to a journey:

- *View balances* p99 latency under 300 ms at the server, measured over 28 days.
- *Add expense* availability 99.9% monthly (about 43 minutes of allowed downtime per 30-day month).
- Durability: zero acknowledged expenses lost; recovery point objective (RPO) 0 for the ledger, 24 hours for analytics.
- Consistency: a member sees their own write immediately (read-your-writes); other members within 5 seconds.

Notice that targets differ by journey. Analytics can be stale; the ledger cannot lose data.

### Step 6: Define success metrics

Success metrics answer "did this work?" Use a mix:

- **Product metrics:** weekly active groups, percentage of groups that settle at least once in 30 days, support tickets per 1,000 expenses about wrong balances.
- **Engineering metrics:** SLO attainment for the three CUJs, cost per monthly active user, deploy frequency.
- **Guardrails:** things that must not get worse, such as payment dispute rate or app crash rate.

A metric without a target and a measurement window is a wish. "Wrong-balance tickets below 0.5 per 10,000 expenses, measured monthly" is a metric.

### Step 7: Write the brief

The brief fits on one page. It is the "Context", "Goals and non-goals" and "Requirements" sections of the design document template you will use in lesson 28 (see [the design doc template](../templates/design-doc.md)). Keep it in version control next to the design so changes are visible.

### Two time-boxed structures

The same scoping skill shows up in two very different settings.

**A 45-minute design interview.** The interviewer wants to see your process under time pressure. A structure that works:

| Minutes | Phase | Output on the whiteboard |
|---|---|---|
| 0-5 | Clarify and scope | Users, 2-3 CUJs, in/out of scope, 3-4 quality targets |
| 5-10 | Estimate | Peak QPS, storage per year, one bandwidth number |
| 10-15 | API and data model sketch | 3-5 endpoints, core entities and keys |
| 15-30 | High-level design, then one or two deep dives | Box diagram; the hardest component in detail |
| 30-40 | Bottlenecks, failure modes, trade-offs | What breaks first, what you would change at 10x |
| 40-45 | Summarise and take questions | Restated decisions and open risks |

Spending 5 minutes on scope feels slow. It is the reason the next 40 minutes are about the right problem.

**A real-work design review.** At work, scoping happens before the meeting, asynchronously, and with more people. A typical shape:

1. Author circulates the brief to the product lead and one senior engineer (1-2 days).
2. Author writes the full design document (lessons 24-27 fill its sections).
3. Reviewers comment in the document for 3-5 working days.
4. A 60-minute meeting resolves only the open questions, not a read-through.
5. Decisions are recorded as ADRs (lesson 28).

The interview compresses all of this into one conversation, so the interviewer plays the product lead. Ask them the questions you would ask the real one.

```mermaid
sequenceDiagram
    participant Eng as Engineer
    participant PM as Product lead
    participant Rev as Reviewers
    Eng->>PM: Restated problem + 11 questions
    PM-->>Eng: Answers, 3 left open
    Eng->>Eng: Write brief with named assumptions
    Eng->>PM: Brief for sign-off
    PM-->>Eng: Approved, scope line moved for OCR
    Eng->>Rev: Full design doc
    Rev-->>Eng: Async comments
    Eng->>Rev: Review meeting on open questions only
```

Notice that the product lead signs off the brief before reviewers see the design, so the review argues about solutions, not about the problem.

## Worked example

Prompt: "Design the expense-splitting feature." Here is the brief produced after a 20-minute clarification call.

**Restated problem.** Let members of a group record shared expenses, see simplified balances and settle through our existing payments partner.

**Answers and assumptions.**

- 50,000 monthly active users (MAU) at pilot; plan for 2,000,000 MAU in 24 months. *(answered)*
- Average 3 active groups per user, average group size 6, maximum 50. *(assumed: max 50)*
- 20 expenses per active user per month. *(answered from a competitor survey)*
- Daily active users are 30% of MAU. *(assumed)*

**Quick sizing at the 24-month target** (full method in lesson 24):

- Expenses per month: `2,000,000 users × 20 = 40,000,000 expenses/month`.
- Average write rate: `40,000,000 ÷ (30 × 86,400 s) ≈ 15.4 writes/s`.
- Peak write rate, assuming peak is 5× average (evenings and weekends): `≈ 77 writes/s`.
- Balance reads, assuming 10 views per expense written: `≈ 154 reads/s average, ≈ 770 reads/s peak`.
- Storage, assuming 1 KB per expense including split rows: `40,000,000 × 1 KB = 40 GB/month`, about `480 GB/year` before replication.

**What the numbers tell us.** Under 1,000 expense and balance requests per second at peak and under 1 TB per year is comfortably within one well-provisioned relational primary with read replicas. Throughput is not the design driver. The drivers are:

1. **Correctness of balances under edits and deletes.** This pushes toward an append-only ledger of expense events with derived balances.
2. **Currency handling.** Store amounts as integer minor units with an ISO 4217 code; fix the exchange rate at the time of the expense.
3. **Integration with the payments partner.** Settlement is asynchronous and must be idempotent.

**Success metrics.** 30% of pilot groups settle at least once within 30 days; wrong-balance tickets below 0.5 per 10,000 expenses; *Add expense* SLO 99.9% monthly; infrastructure cost below 0.02 (hypothetical currency units) per MAU per month.

**Decision-forcing open question.** "Can a group mix currencies in one balance?" If yes, simplification of debts needs a conversion policy, and that is a product decision, not an engineering one. It goes to the product lead with a recommended default: show balances per currency.

Notice how the brief turned a vague prompt into three concrete design drivers and one escalated question. A reviewer can disagree with any named assumption in seconds.

## Trade-offs and failure modes

| Scoping approach | Works when | Fails when | Cost |
|---|---|---|---|
| Ask everything up front | Stakeholders are available; stakes are high | Interview time is short; stakeholders do not know | Time; can look indecisive |
| Assume and state | Answers are unknowable now | Assumptions are hidden or never revisited | Rework if a key assumption is wrong |
| Narrow v1 aggressively | Uncertain demand; small team | Narrow scope bakes in a one-way door (lesson 25) | Later migration effort |
| Broad v1 | Contractual or regulatory scope is fixed | Team capacity is limited | Delay; diluted quality |

Common failure modes:

- **Scope creep through the deferred column.** Deferred items get promoted silently. Fix: any promotion requires an edit to the brief and a re-estimate.
- **Precision theatre.** Spending 15 minutes of a 45-minute interview computing storage to three significant figures. Fix: one-significant-figure estimates unless a number sits near a threshold.
- **Missing the non-functional elephant.** The prompt says "chat" and you scope features, but the real requirement is end-to-end encryption, which changes everything. Fix: always ask about privacy, regulation and data residency.
- **Gold-plated success metrics.** Ten metrics no one will collect. Fix: three to five metrics, each with an owner and a dashboard.

## Common mistakes

- Drawing boxes before writing down a single requirement.
- Asking questions whose answers would not change the design.
- Treating "out of scope" as rude; it is the most useful line in the brief.
- Writing quality attributes as adjectives ("highly available") instead of numbers with windows.
- Using one consistency or durability target for the whole system instead of per journey.
- In an interview, never checking the clock and running out of time before the deep dive.

## Try it

Take this prompt: **"Design a system for a city library to let people reserve books online."** Set a 10-minute timer.

1. Write 8 clarifying questions, at least 2 per bucket (users and scale, journeys, quality attributes, constraints). Star the 3 that would change the architecture most.
2. Answer them yourself with named assumptions.
3. Write 3 critical user journeys with trigger, steps and outcome.
4. Fill a three-column scope table with at least 3 rows.
5. Write 2 product metrics, 2 engineering metrics and 1 guardrail, each with a target and window.

Then swap with a peer and try to find one assumption in their brief that, if wrong, would change the design. For a larger exercise, use this process to write the brief for the [capstone project](../projects/capstone/README.md). For a worked scenario with similar scoping decisions, read the [ticket booking case study](../case-studies/13-ticket-booking.md).

## Knowledge check

1. Why is "Deferred" a separate column from "Out of scope"?

<details><summary>Answer</summary>

"Deferred" holds features that are wanted but would not change the first design, so they can be revisited without implying they are rejected. "Out of scope" holds things the system will not do because they would change the architecture, the regulator or the team (for example, holding customer funds). Separating them prevents silent scope creep and avoids arguments about whether a request has been refused or postponed.
</details>

2. Rewrite "the balance page must be fast and always up" as measurable requirements.

<details><summary>Answer</summary>

For example: "*View balances* p99 server latency below 300 ms measured over a rolling 28-day window" and "*View balances* availability of 99.9% per calendar month, measured as the fraction of successful requests at the load balancer." Each target names a journey, a percentile or ratio, a threshold and a measurement window.
</details>

3. In a 45-minute interview, the interviewer says "assume whatever you like" about scale. What should you do?

<details><summary>Answer</summary>

Pick a specific, plausible number, say it out loud and write it down (for example, "10 million DAU, 5× peak-to-average"). Mention which design choice would change if the number were 10× larger or smaller. This shows judgement and keeps the interview moving, instead of either stalling or silently designing for an unstated scale.
</details>

4. Which of these questions most changes the architecture of the expense app: (a) "Should the add button be blue?", (b) "Can users edit expenses from last year?", (c) "Do we need dark mode?" Why?

<details><summary>Answer</summary>

(b). Editing historical expenses means balances must be recomputable from history, which pushes toward an append-only event log or a versioned ledger, audit trails and careful handling of concurrent edits. The other two are presentation choices with no effect on storage, APIs or consistency.
</details>

5. How does a real-work design review differ from a 45-minute interview in how scoping happens?

<details><summary>Answer</summary>

At work, scoping happens asynchronously before the meeting: the brief is agreed with the product lead, the design document is circulated, reviewers comment over several days, and the meeting focuses only on open questions, with decisions recorded as ADRs. In an interview, all of this is compressed into the first 5 minutes of one conversation, and the interviewer plays the role of the product lead.
</details>

## Summary

- The first deliverable of any open-ended design is a written requirements brief, not a diagram.
- Ask clarifying questions in four buckets and prioritise the ones that would change the architecture; state named assumptions for the rest.
- Map users (including system actors) and 2-4 critical user journeys; they drive APIs, SLOs and load tests.
- Draw the scope line in three columns and convert every quality adjective into a number with a measurement window.
- Success metrics mix product, engineering and guardrail measures, each with a target.
- A 45-minute interview and a real-work review use the same skill on different time scales.

## Further reading

- [Google SRE Workbook, "Implementing SLOs"](https://sre.google/workbook/implementing-slos/) — primary source for turning journeys into measurable targets with windows.
- [ISO/IEC 25010 product quality model](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010) — the standard vocabulary for quality attributes to check your brief against.
- [Michael Nygard, "Documenting Architecture Decisions" (2011)](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) — origin of the lightweight ADR, which records scoping decisions that later matter.
- [Len Bass, Paul Clements and Rick Kazman, *Software Architecture in Practice*, 4th ed.](https://www.oreilly.com/library/view/software-architecture-in/9780136885979/) — quality attribute scenarios, a rigorous form of "turn adjectives into numbers".
- [Gojko Adzic, *Impact Mapping*](https://www.impactmapping.org/) — a technique for connecting features to measurable goals, useful for success metrics.

## Next

Continue to [Capacity and cost modeling](24-capacity-and-cost-modeling.md), where the quick sizing from this brief becomes an end-to-end model of instances, storage, egress and cost. Apply this lesson to the [capstone project](../projects/capstone/README.md) brief, and compare with the scoping in the [news feed case study](../case-studies/05-news-feed.md).
