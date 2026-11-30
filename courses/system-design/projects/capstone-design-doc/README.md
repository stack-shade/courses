---
title: "Capstone: write and defend a design document"
slug: "capstone-design-doc"
level: "capstone"
afterLesson: "30-design-docs-and-adrs"
summary: "Pick a real problem, write a complete design document with ADRs, defend it in a timed review, and revise it based on what the review found."
estimatedHours: 30
status: "review"
---

## Brief

The capstone tests the whole course with one question: can you take an ambiguous problem, design a system for it, and convince a skeptical reviewer that the design is sound, while being honest about what you do not know?

Choose one problem from the list below or propose your own of similar size:

- a ticket booking system for a stadium on-sale, where 500,000 people try to buy 50,000 seats in the first minute;
- a feature flag and remote config service for a fleet of 20,000 servers and 30 million mobile clients;
- a metrics ingestion and query system for 2 million time series written every 10 seconds;
- a document collaboration backend with offline editing;
- a ledger for a digital wallet with strict audit requirements.

All numbers above are illustrative starting points. Your document must justify its own.

Read first: [The design review framework](../../lessons/29-the-design-review-framework/index.md), [Design docs and ADRs](../../lessons/30-design-docs-and-adrs/index.md) and [Reliability, SLOs and error budgets](../../lessons/21-reliability-slos-and-error-budgets/index.md).

## Requirements

Your design document must contain:

- Context and goals, plus explicit non-goals.
- Functional and non-functional requirements with measurable targets, and SLOs for the two most important user journeys.
- Estimates with arithmetic: traffic, storage, bandwidth, and a first-pass cost.
- API and data model, with access patterns mapped to indexes or keys.
- A high-level design, then deep dives on the two riskiest parts.
- Consistency and failure analysis: what happens under partial failure, overload and region loss.
- Operations: observability (SLIs, dashboards, alerts), deployment and rollback, and capacity plan.
- Security and privacy: trust boundaries, authentication, authorization, secrets and data retention.
- Alternatives considered, with the reason each was rejected.
- A rollout plan and the open questions you could not close.

Constraints: at most 12 pages plus appendices. Every claim about a technology's behavior links a primary source.

## Milestones

1. **Problem framing (4 h).** Write context, goals, non-goals and requirements. Get a peer to challenge the scope and record the changes.
2. **Estimates and first design (6 h).** Estimates, API, data model and high-level design. Write the first ADRs as you decide.
3. **Deep dives (8 h).** The two riskiest components in detail, each with a diagram, a failure analysis and the numbers that prove it fits. Prototype or simulate one of them if a key number is a guess.
4. **Operations and security (4 h).** SLOs, alerting, deployment, capacity, threat model.
5. **Review (3 h).** A 45-minute review with one or two reviewers: 10 minutes presenting, 30 minutes of questions, 5 minutes to agree on actions. Record the questions and your answers.
6. **Revision (5 h).** Update the document and ADRs. Add a changelog that lists what the review changed and why.

## Deliverables

- The design document (Markdown or PDF), with diagrams.
- Four to eight ADRs in a consistent format (context, decision, consequences, status).
- Slides or a one-page summary used in the review.
- Review notes and the changelog.
- Optional: a prototype or simulation with results.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Problem framing | 10% | Sharp goals and non-goals; requirements measurable; riskiest requirement named | Requirements complete but some unmeasurable | Scope unclear |
| Estimates and cost | 10% | Arithmetic shown; numbers drive design choices; cost estimated with stated prices | Numbers present but not used | Missing |
| Architecture quality | 20% | Simple design that meets the requirements; every component earns its place | Works but has unjustified parts | Over- or under-built for the requirements |
| Deep dives | 20% | Two risky areas analyzed with mechanisms, failure modes and evidence | Deep dives present but shallow | Missing or on the wrong areas |
| Reliability, operations and security | 15% | SLOs, alerting, rollout, rollback and threat model are concrete and consistent with the design | Covered generically | Missing |
| Alternatives and ADRs | 10% | Real alternatives compared; ADRs record context and consequences | ADRs present, thin | No alternatives |
| Review and revision | 15% | Review questions answered honestly; meaningful changes made and logged | Review held; small changes | No review or no changes |

## Stretch goals

- Turn one deep dive into a runnable simulation and include its results.
- Write the on-call runbook for the top three alerts.
- Present the design as a recorded 15-minute talk using the course slide format.
- Do a second review with a different reviewer and compare what each found.

## Hints

- Start from the requirements, not from a favorite technology. A reviewer's first question is usually "why do you need this component?"
- Name the riskiest assumption early and spend your prototype time there.
- Write "we do not know yet" where it is true, with a plan to find out. Reviewers trust honest gaps more than confident guesses.
- Keep the main document short. Move long tables, raw estimates and benchmark output to appendices.
- An ADR records a decision at a point in time. When a decision changes, write a new ADR that supersedes the old one instead of editing history.
