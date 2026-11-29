---
theme: default
title: "Architecture reviews and ADRs"
info: "StackShade · System Design · Lesson 28"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/28-architecture-reviews-and-adrs.md
---

# Architecture reviews and ADRs

Write it down, review it with evidence, keep it honest over time

<!-- Say: This is the last lesson of Stage D. We assemble everything from lessons 23 to 27 into a document people can review, and we record decisions so they outlive the people who made them. -->

---

# The two-week mistake

<v-clicks>

- New engineer: "Why one ledger database at 3 M users?"
- Nobody who decided is still on the team
- Two weeks building a sharding prototype
- Load test: the primary still had **20× write headroom**

</v-clicks>

<!-- Say: The original authors knew exactly when sharding would be needed. They just never wrote it down in a place a newcomer would find. -->

---

# Map and ship's log

- **Design doc:** the planned route and why
- **ADR:** each course change, what was known, what was expected
- **Review:** tests the route against requirements and risks

<!-- Say: A later navigator can disagree with a turn, but with a log they can see the conditions that made it sensible and check whether those still hold. -->

---

# Design doc sections

| Section | Lesson |
|---|---|
| Summary + decisions requested | all |
| Context, goals, non-goals | 23 |
| Estimates and cost | 24 |
| Options and decision matrix | 25 |
| APIs, schema, data flows | 26 |
| Security, rollout, migration | 27 |
| Risks, open questions, ADR log | 28 |

<!-- Say: Each section maps to a lesson in this stage. Put the summary and decisions requested at the top so a busy reviewer knows in sixty seconds what you are asking. -->

---

# Anatomy of an ADR

<v-clicks>

1. Number and title: `ADR-0007: Single relational primary for the ledger`
2. Status
3. Context: neutral facts and numbers
4. Decision: "We will ..."
5. Alternatives and why they lost
6. Consequences, including the bad ones
7. Revisit triggers

</v-clicks>

<!-- Say: Nygard's original format is context, decision, status and consequences. Adding alternatives and revisit triggers makes the record far more useful later. -->

---

# ADR lifecycle

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Accepted
    Proposed --> Rejected
    Accepted --> Superseded
    Accepted --> Deprecated
```

Supersede. Never edit.

<!-- Say: An accepted ADR is never rewritten. A changed decision gets a new ADR that links the old one, so the history of reasoning survives. -->

---

# What deserves an ADR?

- Expensive to reverse: a one-way door
- Affects more than one team
- Constrains future choices

Logging library: usually no. System of record for money: yes.

<!-- Say: Too few ADRs and reasoning is lost. Too many and the important ones are buried. Use this three-part test. -->

---

# Running the review

```mermaid
flowchart LR
    D[Doc + decisions] --> A[Async comments]
    A --> T[Triage]
    T --> M[Meeting: open threads]
    M -->|approve| R[ADRs + work]
    M -->|revise| D
```

<!-- Say: Circulate three to five days ahead. Triage before the meeting so the meeting is spent only on threads that could change the decision. -->

---

# The 60-minute meeting

| Min | Activity |
|---|---|
| 0-5 | Restate problem and decisions requested |
| 5-45 | Open threads, highest risk first |
| 45-55 | Approve, conditions, or revise |
| 55-60 | Owners and dates |

No slide read-through.

<!-- Say: A read-through wastes the scarce synchronous time and hides the fact that people have not read the document. -->

---

# Triage every comment

- **Blocking:** misses a requirement or unmitigated risk
- **Non-blocking:** better idea, current one acceptable
- **Out of scope:** valid, belongs elsewhere

<!-- Say: Trying to satisfy every comment produces an incoherent design. Triage first, then put your effort into the blocking ones. -->

---

# The evidence ladder

<v-clicks>

1. Measurements of your system
2. Experiments built for the question
3. Published primary sources
4. Calculations from stated assumptions
5. Experience and analogy

</v-clicks>

<!-- Say: Experience is good for raising a question and weak for settling one. When you lack evidence, say so and propose the cheapest experiment that would produce it. -->

---

# Worked defence: "shard from day one"

- Peak need: `77 expenses/s × 12 rows ≈ 920 row writes/s`
- Benchmark: 18,000 row writes/s at p99 < 20 ms
- Headroom: **≈ 20×**
- 50%/year growth hits 30% capacity in ≈ 4.4 years
- Sharding now: ≈ 10 engineer-weeks

<!-- Say: Restate the concern, then answer with numbers. Keep group_id in every table as the future shard key, and add a revisit trigger at thirty percent of measured capacity. -->

---

# Revisit triggers

- Peak row writes > 5,400/s (30% of benchmark)
- p99 commit > 50 ms for 7 days
- Multi-region writes accepted as a requirement

Three years later the trigger fires: ADR-0031 supersedes ADR-0007.

<!-- Say: Good triggers are measurable and tied to the context that justified the decision. They turn "we should revisit someday" into an alert. -->

---

# Surviving the room

<v-clicks>

- "The design assumes..." not "I think..."
- Steelman the objection before replying
- Concede quickly when wrong
- Ask: "What would change your mind?"

</v-clicks>

<!-- Say: These habits protect against bikeshedding and against decisions made by the highest-paid person's opinion. -->

---

# Recap

- Design doc: summary and decisions first, honest alternatives
- ADR: context, decision, alternatives, consequences, triggers
- Async-first reviews; triage; meeting on open threads only
- Defend with evidence; supersede, never edit

<!-- Say: If your reasoning is written down with its triggers, the next engineer can disagree with you productively instead of rediscovering your work. -->

---

# Next: Checkpoint 04 and the capstone

- [Checkpoint 04 →](../assessments/checkpoint-04.md)
- [Capstone project →](../projects/capstone/README.md)

<!-- Say: Take the Stage D checkpoint, then start the capstone: a full design document, ADRs, a cost model and a recorded review using the templates from this lesson. -->
