---
title: "Architecture reviews and ADRs"
slug: 28-architecture-reviews-and-adrs
order: 28
stage: D
module: architecture-mastery
summary: "Write a design document and Architecture Decision Records, run an architecture review that resolves real questions, defend decisions with evidence and evolve a design over time."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [27-security-operations-and-migrations]
objectives:
  - "Explain the purpose and structure of each section of a production design document."
  - "Design an ADR with context, decision, alternatives and consequences, including revisit triggers."
  - "Compare opinion-based and evidence-based defences of a design decision."
  - "Diagnose review feedback and classify it into blocking, non-blocking and out-of-scope."
  - "Design a process for superseding decisions as scale, cost or requirements change."
tags: [architecture, design-review, adr, documentation, communication]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../templates/adr.md
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/16-multi-tenant-saas.md
slides: ../slides/28-architecture-reviews-and-adrs.md
video: null
lastReviewed: 2026-11-29
---

# Architecture reviews and ADRs

## Why this matters

Eighteen months after Tabby, the expense-splitting app, launches, a new engineer joins the team and asks a reasonable question: "Why is the ledger in a single relational database instead of a sharded store? We are at 3 million users." Nobody who made the decision is still on the team. The design document exists, but it describes the system as it was planned, not why each fork in the road was taken. The new engineer spends two weeks building a prototype migration to a sharded store, then discovers in a load test that the current primary still has 20× write headroom. The work was not needed, and the original authors had known exactly when it would be.

Two artefacts would have prevented that: a short Architecture Decision Record (ADR) that said "we chose one primary because peak writes are under 100 per second; revisit when peak writes exceed 30% of measured primary capacity", and a review culture where decisions are defended with numbers, not seniority.

The rest of Stage D produced the pieces of a design: a scoped brief (lesson 23), a capacity and cost model (24), a compared set of options (25), APIs, schemas and data flows (26), and plans for security, rollout and migration (27). This lesson assembles them into a document other people can review, records decisions so they survive staff turnover, and shows how to run, survive and learn from an architecture review.

## Mental model

Think of a design document as a map drawn before a journey, and ADRs as the ship's log. The map says where you plan to go and why that route. The log records each time you changed course, what you knew at that moment, and what you expected to happen. A later navigator can disagree with a turn, but they can see the conditions under which it was sensible, and they can tell whether those conditions still hold.

Precisely:

- A **design document** is a reviewable proposal for a system or a significant change. It states the problem, goals and non-goals, the proposed design, alternatives considered, and how the design will be built, operated and verified.
- An **Architecture Decision Record** is a short, immutable note that captures one architecturally significant decision: its context, the decision, and its consequences. ADRs are numbered, dated and never edited in substance; a changed decision gets a new ADR that supersedes the old one.
- An **architecture review** is a structured conversation that tests a design against its requirements and risks, and ends with recorded decisions and owners for open questions.

## How it works

### The design document

A production design document usually has these sections. The [design doc template](../templates/design-doc.md) gives a fill-in version; each section points back to the Stage D lesson that teaches it.

| Section | Answers | Stage D source |
|---|---|---|
| Summary | What are we building, in 5 sentences? | All |
| Context and problem | Why now? What hurts today? | 23 |
| Goals, non-goals, requirements | What is in, deferred and out? Quality targets? | 23 |
| Estimates and cost | Peak QPS, storage, egress, monthly cost, sensitivity | 24 |
| Options considered | 2-3 candidates, decision matrix, reversibility | 25 |
| Proposed design | Diagrams, APIs, schema, read/write paths, consistency | 26 |
| Security and privacy | Threat model, data classification | 27, 14 |
| Reliability and operations | SLOs, observability, runbooks, DR | 19-21, 27 |
| Rollout and migration | Deployment strategy, expand/contract, backfills | 27 |
| Risks and open questions | What could make this wrong? Who decides? | 25 |
| Decision log | Links to ADRs | 28 |

Good design docs share three habits. They put the **summary and the decision requested** at the top, so a busy reviewer knows in 60 seconds what is being asked. They state **non-goals** as firmly as goals. And they show **alternatives honestly**, including "do nothing", because a design with no rejected alternatives has not been designed.

Length follows risk. A new internal endpoint might need 2 pages; a change to how money is stored might need 15 pages plus appendices.

### The ADR

Michael Nygard's 2011 format, used widely since, has a title and four parts. Many teams add alternatives and revisit triggers:

1. **Title and number.** `ADR-0007: Use a single relational primary for the ledger`.
2. **Status.** Proposed, accepted, deprecated, or superseded by ADR-NNNN.
3. **Context.** The forces at play: requirements, constraints, measurements, deadlines. Written neutrally, as facts.
4. **Decision.** One or two sentences in active voice: "We will..."
5. **Alternatives considered.** Each option with the reason it lost.
6. **Consequences.** What becomes easier, what becomes harder, what new risks exist. Include the bad ones.
7. **Revisit triggers.** Measurable conditions that should reopen the decision.

ADRs live in the repository (for example `docs/adr/0007-single-ledger-primary.md`) so they are versioned with the code and reviewed in pull requests. The [ADR template](../templates/adr.md) gives a fill-in version.

What counts as "architecturally significant"? A useful test: the decision is expensive to reverse (a one-way door, from lesson 25), affects more than one team, or constrains future choices. Picking a logging library usually is not; choosing the system of record for money is.

```mermaid
stateDiagram-v2
    [*] --> Proposed: author opens PR
    Proposed --> Accepted: review approves
    Proposed --> Rejected: review declines
    Accepted --> Superseded: new ADR replaces it
    Accepted --> Deprecated: context no longer applies
    Superseded --> [*]
    Deprecated --> [*]
    Rejected --> [*]
```

Notice that an accepted ADR never goes back to "proposed": changing a decision creates a new record, so the history of reasoning is preserved.

### Running a review

A review that works has a clear question, the right people, and a written outcome.

**Before the meeting.**

- Circulate the document 3-5 working days ahead with a list of the specific decisions you want approved.
- Name reviewers by concern: one for data and storage, one for security, one for operations, one from the consuming team. Four to six people is usually enough.
- Ask for comments in the document. Most clarifying questions should be resolved asynchronously.

**In the meeting (about 60 minutes).**

| Minutes | Activity |
|---|---|
| 0-5 | Author restates the problem, the decisions requested and what changed since circulation |
| 5-45 | Walk the open comment threads, highest risk first; no slide read-through |
| 45-55 | Decide: approve, approve with conditions, or revise and re-review |
| 55-60 | Assign owners and dates for each open question |

A note-taker records decisions and actions in the document, not in someone's notebook.

**After the meeting.** The author writes or updates ADRs for each decision, closes resolved threads, and posts a summary with links. If the outcome was "revise", the author schedules the next review with only the changed sections.

```mermaid
flowchart LR
    D["Design doc<br/>+ decisions requested"] --> A["Async comments<br/>3-5 days"]
    A --> T["Author triages<br/>blocking / non-blocking / out of scope"]
    T --> M["Review meeting<br/>open threads only"]
    M -->|approve| R["ADRs written<br/>work starts"]
    M -->|conditions| C["Conditions tracked<br/>with owners"]
    C --> R
    M -->|revise| D
```

Notice that triage happens before the meeting, so meeting time is spent only on threads that could change the decision.

### Surviving a review: triage and evidence

Not all feedback is equal. Sort every comment into one of three bins:

- **Blocking:** the design does not meet a requirement, or a risk has no mitigation. Must be resolved before approval.
- **Non-blocking:** a better approach exists but the current one is acceptable. Record it; decide whether to adopt it now or later.
- **Out of scope:** valid, but belongs to a different project or a deferred feature. Thank the reviewer and point to the brief's scope table.

Then answer blocking comments with **evidence**, ranked roughly from strongest to weakest:

1. **Measurements of your system:** load tests, production metrics, traces, cost reports.
2. **Experiments built for the question:** a prototype or benchmark with the code and data shape you will run.
3. **Published primary sources:** papers, official documentation, postmortems from other organisations.
4. **Calculations from stated assumptions:** capacity and cost models with a sensitivity analysis.
5. **Experience and analogy:** "we did this at my last job". Useful for raising questions, weak for settling them.

When you lack evidence, say so and propose how to get it cheaply: "I do not know whether p99 stays under 300 ms with 50-member groups. I will run a load test with synthetic groups before the next review." That answer is stronger than a confident guess.

Three behaviours make reviews survivable:

- **Separate the idea from yourself.** "The design assumes..." rather than "I think...".
- **Steelman the objection.** Restate the reviewer's concern in its strongest form before replying.
- **Concede quickly when wrong.** It builds the credibility you will need when you are right.

### Evolving a design over time

Designs decay as their context changes. Keep them honest with three practices:

- **Revisit triggers in every significant ADR.** They turn "we should re-evaluate someday" into an alert.
- **Supersede, do not edit.** When a trigger fires and the decision changes, write a new ADR that links the old one and explains what changed in the context.
- **Periodic architecture check-ins.** Every 6-12 months, review the ADR index against current metrics. Mark decisions deprecated when the context no longer applies.

Some teams automate triggers as fitness functions: tests or dashboards that fail when a property drifts, such as "p99 of the balance endpoint above 300 ms for 7 days" or "cost per MAU above H$0.01".

## Worked example

The expense app design document is in review. One reviewer leaves a blocking comment: "A single relational primary for the ledger will not scale. We should shard from day one."

**Step 1: Triage.** It is blocking, because if true, the design misses the 24-month requirement.

**Step 2: Gather evidence.** From lesson 24 and a new benchmark:

- Required peak writes at 2,000,000 MAU: about 77 expense writes/s. Each expense writes about 12 rows in one transaction (expense, shares, balance updates, group version, outbox and idempotency rows; lesson 26), so about `77 × 12 ≈ 920` row writes/s.
- Benchmark on the planned instance size with production-like rows and indexes: 18,000 row writes/s sustained at p99 commit latency under 20 ms.
- Headroom: `18,000 ÷ 920 ≈ 20×`.
- Growth: if MAU grows 50% per year after month 24, writes reach 30% of benchmark capacity (`5,400` rows/s) after about `log(5,400 ÷ 920) ÷ log(1.5) ≈ 4.4` years.
- Sharding cost estimate: about 10 engineer-weeks to add a shard key and routing, plus cross-shard queries for "all balances for a user".

**Step 3: Reply in the thread.**

> Thank you; the concern is that write volume outgrows one primary. Our modelled peak is about 920 row writes/s at 2 M MAU. The benchmark sustained 18,000/s on the planned instance, so we have about 20× headroom, and at 50% yearly growth we reach 30% of capacity in roughly 4.4 years. Sharding now costs about 10 engineer-weeks and makes per-user balance queries cross-shard. I propose a single primary now, `group_id` as the future shard key in every table, and a revisit trigger at 30% of measured capacity. Benchmark details are in Appendix B.

**Step 4: Record the ADR.**

```markdown
ADR-0007: Use a single relational primary for the ledger

Status: Accepted (2026-11-29)

### Context
Peak ledger writes at the 24-month target are about 920 row writes/s.
A benchmark on the planned instance sustained 18,000 row writes/s at
p99 commit < 20 ms (Appendix B). Sharding is estimated at 10
engineer-weeks and makes per-user balance queries cross-shard.

### Decision
We will store the ledger in one relational primary with two replicas.
Every ledger table includes group_id so we can shard by group later.

### Alternatives considered
- Shard by group_id now: rejected; ~20x headroom makes the cost premature.
- Distributed SQL database: rejected for v1; team has no operating
  experience and the cost model shows ~2x database spend.

### Consequences
+ Simple transactions across expense and split rows.
+ One backup and restore procedure.
- Vertical scaling only until we shard; instance size changes need a
  failover window.
- Future sharding migration must use expand/contract (lesson 27).

### Revisit triggers
- Peak row writes exceed 30% of the latest benchmark (5,400 rows/s).
- p99 commit latency above 50 ms for 7 consecutive days.
- A requirement for multi-region writes is accepted.
```

**Step 5: Evolve.** Three years later, a partnership brings a sudden 4× jump in users. A dashboard alert fires at 5,500 rows/s. The team writes ADR-0031, "Shard the ledger by group_id", which supersedes ADR-0007, cites the trigger, and uses the expand/contract plan from lesson 27.

## Trade-offs and failure modes

| Practice | Benefit | Cost | Fails when |
|---|---|---|---|
| Long design doc | Thorough review of risky changes | Days of writing; fewer readers | Used for small changes; nobody reads it |
| Short doc + ADRs | Fast, focused, durable reasoning | Can miss cross-cutting risks | Significant decisions never get an ADR |
| Large synchronous review | Many perspectives at once | Expensive meeting time; groupthink | Meeting replaces reading |
| Async-first review | Thoughtful comments, time-zone friendly | Slower convergence | Threads never close without a deadline |
| Formal review board | Consistency across teams | Bottleneck; rubber-stamping | Board lacks domain context |

Failure modes to watch:

- **Review as performance.** The meeting becomes a presentation. Fix: no slides; walk the open threads.
- **Bikeshedding.** Time goes to the easiest topic (naming, formatting). Fix: order the agenda by risk and time-box.
- **HiPPO decisions.** The highest-paid person's opinion wins without evidence. Fix: make the evidence ladder explicit and ask, "What would change your mind?"
- **Write-only documents.** Docs are written to pass a gate, then never updated. Fix: keep the ADR index current and link it from the service README.
- **ADR sprawl.** Hundreds of trivial ADRs hide the important ones. Fix: apply the "expensive to reverse or cross-team" test.

## Common mistakes

- Burying the decision requested on page 9 instead of the first paragraph.
- Presenting one option and calling the others "obviously worse" without a comparison.
- Editing an accepted ADR to reflect a new decision, which erases the history.
- Writing ADR consequences that are all positive; real decisions have costs.
- Leaving out revisit triggers, so decisions are never re-examined or are re-litigated constantly.
- Answering a blocking comment with authority ("I have built this before") instead of data.
- Treating every comment as blocking and trying to satisfy all reviewers, which produces an incoherent design.

## Try it

Choose one decision from your capstone or from any case study in this course, for example the storage choice in the [payments and ledger case study](../case-studies/12-payments-and-ledger.md).

1. Write a full ADR using the [ADR template](../templates/adr.md), including at least two alternatives and at least two negative consequences.
2. Add two revisit triggers that a dashboard could check automatically.
3. Ask a peer to write the strongest blocking comment they can against your decision.
4. Reply to it in under 150 words using evidence from at least two rungs of the evidence ladder. If you lack evidence, describe the cheapest experiment that would produce it.
5. Finally, open the [design doc template](../templates/design-doc.md) and fill in the Summary and Options sections for your [capstone](../projects/capstone/README.md).

## Knowledge check

1. What are the core parts of an ADR, and why are accepted ADRs not edited when a decision changes?

<details><summary>Answer</summary>

Title and number, status, context, decision and consequences, often with alternatives considered and revisit triggers. Accepted ADRs are immutable in substance because their value is recording what was known and decided at the time. A changed decision gets a new ADR that supersedes the old one, so the chain of reasoning stays visible and later readers can see why the context changed.
</details>

2. A reviewer comments: "Use a message queue between the API and the ledger for resilience." Your design writes synchronously. How do you triage and respond?

<details><summary>Answer</summary>

First decide whether it is blocking: does the synchronous path miss a requirement, such as the 99.9% add-expense SLO or read-your-writes consistency? If not, it is non-blocking. Respond by restating the concern (resilience to ledger outages), then give evidence: the ledger's availability and latency data, and the consistency requirement that the user sees their own expense immediately, which an async path would complicate. Record the alternative and its trade-offs in the ADR, and add a revisit trigger, for example if ledger write availability drops below the SLO.
</details>

3. Rank these as evidence for "p99 will stay under 300 ms": (a) a vendor blog post, (b) a load test against a staging copy with production-shaped data, (c) "it was fine at my last company", (d) a queueing calculation from measured service times.

<details><summary>Answer</summary>

(b) is strongest because it measures your system with your data shape. (d) is next: a calculation from measured inputs with stated assumptions. (a) is a published source but about someone else's workload. (c) is experience by analogy, useful for raising a question but weak for settling it.
</details>

4. What makes a good revisit trigger? Give one for a decision to use a single-region deployment.

<details><summary>Answer</summary>

A good trigger is measurable, observable on an existing dashboard or report, and tied to the context that justified the decision. For a single-region decision: "More than 20% of active users are more than 150 ms round-trip from the region for 30 consecutive days", or "A contract or regulation requiring in-country data residency is signed." Vague triggers such as "when we get bigger" do not work.
</details>

5. Why should the meeting part of an architecture review avoid a slide read-through?

<details><summary>Answer</summary>

Reviewers should have read the document asynchronously, so a read-through wastes the scarce synchronous time and favours whoever presents most confidently. The meeting is most valuable for resolving the open, high-risk threads that could change the decision, then recording decisions and owners. A read-through also hides the fact that people have not read the document.
</details>

## Summary

- A design document is a reviewable proposal; put the summary and decisions requested first, and state non-goals and alternatives honestly.
- ADRs record one significant decision each, with context, decision, alternatives, consequences and revisit triggers; they are superseded, never rewritten.
- Run reviews async-first, triage comments into blocking, non-blocking and out of scope, and spend meeting time only on open, high-risk threads.
- Defend decisions with evidence, strongest first: measurements, targeted experiments, primary sources, calculations, then experience.
- Designs evolve through revisit triggers and superseding ADRs, which keeps reasoning available long after the authors move on.

## Further reading

- [Michael Nygard, "Documenting Architecture Decisions" (2011)](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) — the original ADR proposal and still the clearest statement of why.
- [ADR GitHub organisation (adr.github.io)](https://adr.github.io/) — community-maintained catalogue of ADR formats, including MADR, and tooling.
- [Kazman, Klein and Clements, "ATAM: Method for Architecture Evaluation" (SEI, CMU/SEI-2000-TR-004)](https://insights.sei.cmu.edu/library/atam-method-for-architecture-evaluation/) — the primary source for structured, scenario-based architecture reviews.
- [Google SRE Book, "Postmortem Culture: Learning from Failure"](https://sre.google/sre-book/postmortem-culture/) — blameless review norms that transfer directly to design reviews.
- [Neal Ford, Rebecca Parsons and Patrick Kua, *Building Evolutionary Architectures*, 2nd ed.](https://www.oreilly.com/library/view/building-evolutionary-architectures/9781492097532/) — fitness functions as automated revisit triggers.

## Next

You have finished the lessons. Test yourself with [Checkpoint 04](../assessments/checkpoint-04.md), then bring every Stage D skill together in the [capstone project](../projects/capstone/README.md): a full design document, ADRs, a cost model and a recorded review. For a worked example of a decision-heavy design, read the [multi-tenant SaaS case study](../case-studies/16-multi-tenant-saas.md).
