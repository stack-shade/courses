---
theme: default
title: "Scoping open-ended problems"
info: "StackShade · System Design · Lesson 23"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/23-scoping-open-ended-problems.md
---

# Scoping open-ended problems

From "let friends split expenses" to a one-page requirements brief

<!-- Say: Welcome to Stage D, architecture mastery. Every lesson in this stage builds one design end to end, and it starts here: with a vague prompt and the discipline of scoping it before drawing anything. -->

---

# Two engineers, one prompt

<v-clicks>

- Engineer 1 draws load balancers, Kafka and shards on day one
- Engineer 2 writes 11 questions and books a 20-minute call
- Real scope: 50,000-user pilot, one country, existing payments partner
- Real hard part: correct balances under edits, plus currency

</v-clicks>

<!-- Say: The first design was detailed and wrong because it solved a throughput problem that did not exist. The second engineer found the real problem, which was correctness, by asking questions. -->

---

# What scoping produces

A **requirements brief** with five parts:

1. Users and critical journeys
2. Functional scope: in, deferred, out
3. Quality attributes as numbers
4. Constraints
5. Success metrics

Done when two engineers would make the same top three decisions.

<!-- Say: Scoping converts an ambiguous goal into a bounded, testable problem statement. The test of a good brief is that two independent engineers would agree on the biggest decisions after reading it. -->

---

# The scoping pipeline

```mermaid
flowchart LR
    P[Vague prompt] --> Q[Questions]
    Q --> A[Answers + assumptions]
    A --> U[Users + journeys]
    U --> S[Scope line]
    S --> N[Quality targets]
    N --> B[Brief]
    B -. gap found .-> Q
```

<!-- Say: Notice the loop back. A gap found in review sends you back to questions, not straight to drawing boxes. -->

---

# Ask in four buckets

| Bucket | Example |
|---|---|
| Users and scale | MAU at launch and in 2 years? Group size? |
| Journeys | Edit past expenses? Multiple currencies? |
| Quality | How fresh must a balance be? |
| Constraints | Deadline, team, existing payments? |

<!-- Say: Buckets stop you forgetting a whole category. Prioritise questions by how much the answer would move the design. Button colour moves nothing; editing last year's expenses moves the data model. -->

---

# Unknown? Assume out loud

> "I will assume a maximum group size of 50. If groups can be 10,000, balance fan-out changes."

- Named assumptions are cheap to correct
- Hidden assumptions are expensive to discover

<!-- Say: When nobody can answer, state a specific assumption and say what would change if it were wrong. Reviewers and interviewers can then correct you in seconds. -->

---

# Critical user journeys

<v-clicks>

- **Add expense:** "Dinner, 120.00 EUR, split 4 ways" and all members see new balances
- **View balances:** who owes whom, fewest transfers
- **Settle up:** pay through the partner, debt clears

</v-clicks>

Journeys drive APIs, SLOs and load tests.

<!-- Say: List actors, not screens, and include system actors like the payments partner. Then write two to four journeys with a trigger, steps and an outcome. -->

---

# Draw the scope line in three columns

| In scope | Deferred | Out of scope |
|---|---|---|
| Groups up to 50 | Receipt OCR | Holding funds |
| Edit with history | Recurring expenses | Credit scoring |
| 30 currencies | Offline sync | Ads |

<!-- Say: Deferred is the honest home for wanted features that do not change the first design. Out of scope is for things that would change the architecture, the regulator or the team. Holding funds would make us a money transmitter. -->

---

# Adjectives become numbers

<v-clicks>

- View balances: p99 < 300 ms over 28 days
- Add expense: 99.9% monthly, about 43 minutes of downtime per 30 days
- Ledger RPO 0; analytics RPO 24 hours
- Own writes immediately; others within 5 s

</v-clicks>

<!-- Say: Fast, reliable and secure are not requirements. Notice the targets differ by journey. That difference later justifies two storage paths. -->

---

# Quick sizing at 2 M MAU

- `2,000,000 × 20 = 40 M expenses/month`
- `40 M ÷ 2.59 M s ≈ 15 writes/s`, peak 5× ≈ 77 writes/s
- Reads 10× writes: ≈ 770 reads/s peak
- `40 M × 1 KB ≈ 40 GB/month`

**Throughput is not the driver. Correctness is.**

<!-- Say: Under a thousand requests per second fits one relational primary with replicas. So the design effort goes to an append-only ledger, integer minor units for money, and idempotent settlement. -->

---

# Success metrics

- **Product:** 30% of groups settle within 30 days
- **Engineering:** Add-expense SLO 99.9%; cost per MAU
- **Guardrail:** wrong-balance tickets < 0.5 per 10,000 expenses

A metric without a target and window is a wish.

<!-- Say: Keep it to three to five metrics, each with an owner, a target and a measurement window. -->

---

# The 45-minute interview

| Min | Phase |
|---|---|
| 0-5 | Clarify and scope |
| 5-10 | Estimate |
| 10-15 | API and data model |
| 15-30 | High-level design + deep dive |
| 30-40 | Bottlenecks and trade-offs |
| 40-45 | Summarise |

<!-- Say: Five minutes of scoping feels slow, but it is why the next forty are about the right problem. The interviewer plays the product lead, so ask them the questions you would ask the real one. -->

---

# The real-work design review

<v-clicks>

1. Brief agreed with the product lead
2. Full design document written
3. Async comments for 3-5 days
4. 60-minute meeting on open questions only
5. Decisions recorded as ADRs

</v-clicks>

<!-- Say: At work, scoping happens before the meeting. The product lead signs off the brief first, so reviewers argue about solutions, not the problem. -->

---

# Failure modes

- Scope creep through the deferred column
- Precision theatre with three significant figures
- Missing the non-functional elephant: privacy, residency
- Ten metrics nobody collects

<!-- Say: Each of these has a cheap fix. Promotions from deferred require a brief edit. Use one significant figure. Always ask about privacy and regulation. Keep metrics few and owned. -->

---

# Recap

- Brief first, boxes second
- Four question buckets; assume out loud
- Journeys, three-column scope, numeric targets
- Same skill in a 45-minute interview and a week-long review

<!-- Say: If you remember one thing, it is that the out-of-scope list is the most valuable line in the brief. -->

---

# Next: Capacity and cost modeling

Turn the quick sizing into instances, storage, egress and a cost table.

[Lesson 24 →](../lessons/24-capacity-and-cost-modeling.md)

<!-- Say: Next lesson we take these numbers all the way to a monthly bill, with headroom and a sensitivity analysis. Before then, try scoping the library reservation prompt from the lesson. -->
