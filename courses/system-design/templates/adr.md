# ADR-NNNN: <Short decision title in active voice>

Use one ADR per architecturally significant decision: expensive to reverse, affecting more than one team, or constraining future choices. Store ADRs in the repository (for example `docs/adr/NNNN-short-title.md`), number them sequentially, and never rewrite an accepted ADR. To change a decision, write a new ADR and mark this one as superseded. See [Lesson 28: Architecture reviews and ADRs](../lessons/28-architecture-reviews-and-adrs.md).

Delete the guidance in italics when you fill this in.

| Field | Value |
|---|---|
| Status | Proposed / Accepted / Rejected / Deprecated / Superseded by ADR-NNNN |
| Date | YYYY-MM-DD |
| Deciders | *Names or roles of the people who approved this* |
| Consulted | *Reviewers and teams whose input shaped it* |
| Related | *Design doc link, earlier ADRs, tickets* |
| Reversibility | One-way door / Two-way door *(see lesson 25)* |

## Context

*State the forces at play as neutral facts: the requirement or problem, constraints (deadline, team, budget, regulation), and the measurements that matter. Include numbers with units and where they came from.*

- Requirement: *e.g. "Add expense" availability 99.9% per month; peak 460 row inserts/s at 2 M MAU.*
- Constraint: *e.g. two backend engineers; launch in 12 weeks.*
- Evidence: *e.g. benchmark sustained 9,500 row inserts/s at p99 commit < 20 ms (link).*

## Decision

*One or two sentences in active voice, starting with "We will ...". Be specific enough that someone could check whether the code follows it.*

We will ...

## Alternatives considered

*List every serious option, including "do nothing". For each, give the main reason it lost. A decision matrix may be linked or summarised here.*

| Option | Summary | Why not chosen |
|---|---|---|
| A (chosen) | | |
| B | | |
| C | | |

## Consequences

*What becomes easier, what becomes harder, and what new risks appear. Include at least one negative consequence; every real decision has costs.*

Positive:

- 

Negative:

- 

Risks and mitigations:

- *Risk:* ... *Mitigation:* ...

## Evidence

*Links to load tests, benchmarks, cost models, prototypes, primary sources or postmortems that support this decision. Mark anything that is an assumption rather than a measurement.*

- 

## Revisit triggers

*Measurable conditions that should reopen this decision. Prefer conditions a dashboard or test can check automatically.*

- *e.g. Peak inserts exceed 30% of the latest benchmark for 7 consecutive days.*
- *e.g. A requirement for multi-region writes is accepted.*

## Follow-up actions

| Action | Owner | Due |
|---|---|---|
| | | |
