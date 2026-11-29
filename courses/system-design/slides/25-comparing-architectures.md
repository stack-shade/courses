---
theme: default
title: "Comparing architectures"
info: "StackShade · System Design · Lesson 25"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/25-comparing-architectures.md
---

# Comparing architectures

Weighted criteria, evidence and reversibility

Running example: **Tabby**, a group expense-splitting app

<!-- Say: Today we learn how to end the "my design is better" argument. We compare designs against criteria the product actually needs, and we spend our care on the decisions that are hard to undo. -->

---

# The meeting that goes in circles

<v-clicks>

- Engineer 1: one service on Postgres
- Engineer 2: event sourcing on a log
- Engineer 3: serverless on a document store
- Nobody has said what "better" means

</v-clicks>

<!-- Say: All three proposals are reasonable. The problem is not the designs, it is that the team has not agreed on what it is optimising for. -->

---

# Tabby in numbers

- 2 M monthly active users, 600 k daily
- Peak: about 1,400 req/s, about 77 expense writes/s
- Team of 5, launch in 4 months
- Hard rule: **balances are never wrong**

<!-- Say: These come from the brief and the capacity model in lessons 23 and 24. Every criterion we use today must trace back to something on this slide. -->

---

# Step 1: criteria come from requirements

| Criterion | From the brief |
|---|---|
| Correctness | Balances never wrong |
| Ops simplicity | 5 engineers, no SRE |
| Time to release | 4 months |
| Auditability | Users dispute balances |
| Cost | Budget |
| Scale headroom | 10x in 2 years |

<!-- Say: Notice what is not here: "modern", "event-driven", "cloud-native". Those describe solutions. If they matter, they matter because they serve one of these rows. -->

---

# Step 2: two or three real candidates

```mermaid
flowchart LR
  A[A: monolith + Postgres<br/>one ACID transaction]
  B[B: event log + projection<br/>async balances]
  C[C: functions + doc store<br/>conditional write per group]
```

<!-- Say: Good candidates differ on the axes that matter. Here the key difference is where the correctness boundary sits: one transaction, one log partition, or one document. -->

---

# Step 3: weights before scores

| Criterion | Weight |
|---|---|
| Correctness | 30 |
| Ops simplicity | 20 |
| Time to release | 15 |
| Auditability | 15 |
| Cost | 10 |
| Scale headroom | 10 |

<!-- Say: Spread 100 points before anyone scores. If you score first, you will be tempted to bend the weights toward your favourite. -->

---

# Step 4: score with evidence

| (weight) | A | B | C |
|---|---|---|---|
| Correctness (30) | 5 | 3 | 4 |
| Ops (20) | 4 | 2 | 4 |
| Release (15) | 5 | 2 | 3 |
| Audit (15) | 3 | 5 | 2 |
| Cost (10) | 4 | 2 | 4 |
| Scale (10) | 3 | 5 | 4 |
| **Total / 500** | **420** | **305** | **355** |

<!-- Say: Each cell in the lesson has a reason next to it: an estimate, a cost figure, engineer-weeks. A score without evidence is just confidence. -->

---

# Step 5: sensitivity check

<v-clicks>

- Move 1 point from Release to Audit: A -2, B +3
- Gap closes by 5 per point
- Gap is 115, so 23+ points must move
- Release only has 15: **A stays ahead**

</v-clicks>

<!-- Say: Always ask how fragile the winner is. If a small weight change flips it, the decision is close and you should argue about that one criterion directly. -->

---

# Borrow, do not just pick

- A is weakest on auditability (3)
- Borrow B's idea: append-only expenses, reversing entries
- Keep outbox events as history
- A's audit score rises to 4 at small cost

<!-- Say: The matrix shows you where the winner is weak. Often the best outcome is an improved candidate that steals one idea from a loser. -->

---

# One-way and two-way doors

```mermaid
flowchart TD
  D[Decision] --> Q{Cheap to undo in weeks?}
  Q -- yes --> T[Two-way: decide fast, measure]
  Q -- no --> O[One-way: prototype, review, ADR]
```

<!-- Say: This framing comes from Amazon's 2015 shareholder letter. When unsure, treat a decision as one-way, because the expensive mistake is treating a one-way door as two-way. -->

---

# Tabby's doors

| Decision | Door |
|---|---|
| Relational store for balances | One-way |
| Shard key `group_id` | One-way |
| Public API shape | One-way once apps ship |
| Monolith vs services | Mostly two-way |
| Queue product behind outbox | Two-way |
| Cache TTL | Two-way |

<!-- Say: Spend prototype time on the top three rows. For the bottom rows, pick something sensible today and measure. -->

---

# Résumé-driven design

<v-clicks>

- Technology appears before the requirement
- Benefits vivid, costs and on-call missing
- Familiar option scored vaguely
- Rule: every component names the requirement that forces it

</v-clicks>

<!-- Say: We have all felt the pull of the exciting new tool. The matrix plus that one rule is the best defence, because it makes the trade visible. -->

---

# Matrix failure modes

- False precision: under 10% difference is a tie
- Correlated criteria double-count familiarity
- All candidates share a hidden assumption
- Legal constraints are filters, not weights

<!-- Say: The matrix is a tool for conversation, not an oracle. Watch for these four traps every time you build one. -->

---

# Recap

- Criteria from requirements, weights before scores
- Two or three genuinely different candidates
- Evidence in every cell, then a sensitivity check
- Analyse one-way doors deeply, decide two-way doors fast
- Improve the winner by borrowing ideas

<!-- Say: If you remember one thing, it is this: agree on what better means before arguing about which design is better. -->

---

# Next lesson

**26 · Designing APIs, schemas and data flows**

Candidate A becomes a contract, a schema and read/write paths.

<!-- Say: Next time we take Tabby's winning design and make it concrete: endpoints, tables, access patterns and the sync and async paths. -->
