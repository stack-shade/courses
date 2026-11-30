---
title: "Design docs and ADRs"
slug: "30-design-docs-and-adrs"
number: 30
module: "design-practice"
summary: "Write design documents and architecture decision records that get read, reviewed and remembered."
objectives:
  - "Structure a design document reviewers can act on"
  - "Record decisions as ADRs with context and consequences"
  - "Review someone else's design constructively"
prerequisites: ["29-the-design-review-framework"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Michael Nygard: Documenting Architecture Decisions"
    url: "https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions"
  - title: "Architectural Decision Records (adr.github.io)"
    url: "https://adr.github.io/"
  - title: "MADR: Markdown Architectural Decision Records"
    url: "https://adr.github.io/madr/"
  - title: "Malte Ubl: Design Docs at Google"
    url: "https://www.industrialempathy.com/posts/design-docs-at-google/"
  - title: "Google Engineering Practices: How to write code review comments"
    url: "https://google.github.io/eng-practices/review/reviewer/comments.html"
  - title: "Conventional Comments"
    url: "https://conventionalcomments.org/"
---

## Why this matters

Eighteen months ago, a team chose to publish order events through a database outbox table instead of writing to the message broker directly. Today a new engineer sees the outbox, decides it is needless complexity, and opens a change to remove it. Nobody remembers why it exists. The original author has left. The change ships, and two weeks later the system starts losing events whenever the broker has a brief outage, which is exactly the failure the outbox was built to prevent.

The opposite failure is just as common. A team writes a 30-page design document. Five reviewers are invited; two skim it, none comment on the risky part on page 22, and the doc is never opened again after approval. Its decisions are buried in prose nobody will search.

Both failures come from treating writing as a formality. A design document is a tool for getting the right feedback before code exists, when changes are cheap. An architecture decision record (ADR) is a tool for remembering why a decision was made, so the next person can change it deliberately instead of accidentally. This lesson gives you a template for each, a filled example, and a method for reviewing other people's designs in a way that improves them.

## Mental model

Design docs and ADRs do different jobs over different lifetimes.

```mermaid
flowchart LR
  P["Problem"] --> DD["Design doc: explore and get feedback"]
  DD --> R["Review"]
  R --> A1["ADR: decision 1"]
  R --> A2["ADR: decision 2"]
  A1 --> CODE["Code and operations"]
  A2 --> CODE
  CODE -.->|"new context"| A3["ADR: supersedes decision 1"]
```

The design doc is a **conversation starter**: it is written to be challenged, and it is mostly finished once the team has agreed and built the thing. ADRs are **the memory**: short, immutable records of individual decisions, each with the context that made it right. When the context changes, you do not edit an old ADR; you write a new one that supersedes it. That chain is the history of your architecture.

A useful test: a design doc answers "What should we build and why?" for reviewers this month. An ADR answers "Why is it like this?" for an engineer two years from now.

| Artefact | Length | Audience | Lifetime | Changes after approval |
|---|---|---|---|---|
| Design doc | 3-10 pages | Reviewers, stakeholders | Weeks to months of active use | Updated during review, then mostly frozen |
| ADR | 1-2 pages | Future maintainers | As long as the system lives | Never edited in substance; superseded by new ADRs |
| Runbook | As needed | On-call engineers | As long as the system lives | Updated whenever operations change |

## Writing a design doc reviewers can act on

### What makes a doc reviewable

Reviewers can only act on what they can find and judge. Five properties matter most:

1. **The problem and goals come first**, with numbers. Reviewers who disagree with the goals should be able to stop at page one.
2. **Non-goals are explicit.** They stop reviewers from asking for features you deliberately excluded.
3. **Alternatives are real.** At least two serious options with honest pros and cons. A doc with one option is a notification, not a design.
4. **Risks and open questions are named**, so reviewers spend their attention where you are least sure.
5. **It is short enough to read in one sitting.** Most designs fit in 3-10 pages. Move detail into appendices.

The structure below follows the same flow as the design review framework in lesson 29: requirements and numbers, then API and data, then architecture, then deep dives and risks.

### Design doc template

```markdown
# <Title: what is being built or changed>

Status: Draft | In review | Approved | Implemented | Abandoned
Author(s): <names>    Reviewers: <names and what each should focus on>
Last updated: <YYYY-MM-DD>    Decision deadline: <YYYY-MM-DD>

## 1. Summary
Three to five sentences: the problem, the proposed solution, and the main trade-off.

## 2. Context and problem
What exists today, what is wrong with it, and evidence (metrics, incidents, user reports).

## 3. Goals and non-goals
Goals: measurable outcomes (for example "p99 checkout latency under 300 ms at 5,000 req/s").
Non-goals: things this design deliberately does not do.

## 4. Requirements and estimates
Functional requirements. Quality targets (availability, latency, durability, consistency).
Load and storage estimates with stated assumptions.

## 5. Proposed design
### 5.1 Architecture overview (one diagram, then a walk through one read and one write)
### 5.2 API and interfaces
### 5.3 Data model and storage
### 5.4 Key flows and failure handling

## 6. Alternatives considered
For each alternative: a short description, why it is attractive, why it was not chosen.

## 7. Cross-cutting concerns
Security and privacy. Observability (metrics, alerts, dashboards). Cost estimate.
Capacity plan. Compliance.

## 8. Rollout and migration
Phases, feature flags, data migration, rollback plan, success criteria per phase.

## 9. Risks and open questions
Each risk with likelihood, impact and mitigation. Each open question with an owner.

## 10. Decisions
Links to ADRs created from this design.

## Appendix
Detailed calculations, benchmarks, schemas, references.
```

Two fields deserve emphasis. **Reviewers and focus** (one reviewer on the data model, another on security) turns a vague invitation into a specific request, which gets better reviews. **Decision deadline** stops reviews from drifting for weeks.

### The lifecycle of a doc

```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> InReview: author requests review
  InReview --> Draft: major changes needed
  InReview --> Approved: decision makers agree
  InReview --> Abandoned: problem no longer worth solving
  Approved --> Implemented: built and launched
  Implemented --> [*]
  Abandoned --> [*]
```

Notice that `Abandoned` is a legitimate outcome. A design doc that reveals the work is not worth doing has saved months. Record it so the next person who has the same idea finds the analysis.

Keep docs in a searchable place with a predictable name and the status at the top. Many teams keep them next to the code in a `docs/design/` folder, or in a shared wiki with an index page; what matters is that people can find them.

## Architecture decision records

### What an ADR is

Michael Nygard proposed ADRs in 2011: short documents, one per architecturally significant decision, stored with the code, numbered in sequence and never rewritten. "Architecturally significant" means a decision that affects structure, non-functional properties, interfaces or technology choices, and that would be costly to reverse.

The core sections are few: a title, a status, the **context** (the forces at play when the decision was made), the **decision** itself, and the **consequences**, good and bad. Variants such as MADR add explicit options considered and decision drivers. The point is not the format; it is that context and consequences are recorded alongside the decision.

### When to write one

- You chose between real alternatives and the choice is hard to reverse (database, messaging pattern, consistency model, API style, tenancy model).
- A reviewer asked "why?" and the answer took more than a sentence.
- You are deliberately accepting a known downside.
- You are overturning an earlier decision (write a new ADR that supersedes it).

Do not write ADRs for decisions that are cheap to reverse or dictated by an existing standard.

### ADR template

```markdown
# ADR-<NNNN>: <Short decision title in the imperative, e.g. "Use X for Y">

Status: Proposed | Accepted | Deprecated | Superseded by ADR-<NNNN>
Date: <YYYY-MM-DD>
Deciders: <names or roles>
Related: <design doc link, issues, earlier ADRs>

## Context
The situation and forces: requirements, constraints, numbers, and what is wrong today.
Write it so a reader with no history understands why a decision was needed.

## Decision drivers
- <driver 1, e.g. "No lost events if the broker is unavailable for up to 10 minutes">
- <driver 2>

## Options considered
1. <Option A>: one line on what it is.
2. <Option B>
3. <Option C>

## Decision
We will <decision>. One paragraph on why it best meets the drivers.

## Consequences
Positive: <what gets better>
Negative: <what gets worse, costs accepted>
Follow-ups: <work this creates, metrics to watch, conditions that would trigger revisiting>
```

### A filled example

```markdown
# ADR-0007: Publish order events through a transactional outbox

Status: Accepted
Date: 2026-03-12
Deciders: Orders team lead, Platform architect
Related: Design doc "Order event pipeline v2"; ADR-0003 (Use a log-based message broker)

## Context
The orders service writes an order row to its relational database and then publishes
an OrderPlaced event to the message broker. These are two separate systems, so there
is no transaction spanning both. If the process crashes or the broker is unreachable
after the database commit, the event is lost. Downstream, fulfilment and email never
learn about the order.

We see about 120 orders/s at peak. In the last quarter, two broker maintenance windows
of about 4 minutes each caused publish failures. Each order lost from the event stream
needs manual repair by support.

## Decision drivers
- No order may be committed without its event eventually being published.
- Broker outages of up to 10 minutes must not block order placement.
- Added checkout latency must stay under 5 ms at p99.
- Downstream consumers may see an event more than once.

## Options considered
1. Publish directly after commit, with retries in the request path.
2. Two-phase commit between database and broker.
3. Transactional outbox: write the event to an outbox table in the same database
   transaction as the order; a relay process publishes rows to the broker and marks them sent.
4. Change data capture on the orders table, deriving events from the database log.

## Decision
We will use a transactional outbox (option 3). The order row and the event row commit
atomically, so an event exists if and only if the order does. A relay polls the outbox
every 100 ms and publishes in order. Option 1 still loses events on crash and blocks
checkout during outages. Option 2 is not supported by our broker and couples availability
of both systems. Option 4 is attractive but exposes the internal table schema as the event
contract; we may revisit it if we adopt a schema-mapping layer.

## Consequences
Positive: no lost events on crash or broker outage; checkout keeps working during broker
maintenance; events are published in commit order per order.
Negative: delivery is at least once, so every consumer must be idempotent using the event ID.
Event delivery delay rises by up to about 100 ms plus relay lag. The outbox table needs
cleanup (rows deleted 7 days after publishing) and a relay that must itself be monitored.
Follow-ups: alert when the oldest unpublished outbox row is older than 60 s; add idempotency
checks to fulfilment and email consumers; revisit if sustained throughput exceeds what one
relay can publish.
```

Read the example against the story in "Why this matters". An engineer who finds this file before removing the outbox learns, in two minutes, what it protects against and what would break. That is the whole value of the practice.

```anim
{
  "type": "table",
  "title": "Superseding ADR-0007 without editing it",
  "columns": ["ADR", "Decision", "Status"],
  "frames": [
    { "rows": [["ADR-0003", "Log-based message broker", "Accepted"], ["ADR-0007", "Transactional outbox", "Proposed"]], "highlight": [[1, 2]], "caption": "ADR-0007 is proposed on top of the earlier broker decision." },
    { "rows": [["ADR-0003", "Log-based message broker", "Accepted"], ["ADR-0007", "Transactional outbox", "Accepted"]], "highlight": [[1, 2]], "caption": "The deciders accept it; its context and consequences are now fixed." },
    { "rows": [["ADR-0003", "Log-based message broker", "Accepted"], ["ADR-0007", "Transactional outbox", "Accepted"], ["ADR-00NN", "Change data capture", "Proposed"]], "highlight": [[2, 2]], "caption": "A schema-mapping layer changes the context, so a new ADR is proposed." },
    { "rows": [["ADR-0003", "Log-based message broker", "Accepted"], ["ADR-0007", "Transactional outbox", "Superseded by ADR-00NN"], ["ADR-00NN", "Change data capture", "Accepted"]], "highlight": [[1, 2], [2, 2]], "caption": "The new ADR is accepted and only ADR-0007's status changes." }
  ]
}
```

Notice that the old record keeps its reasoning; only its status line points to the newer decision.

## Reviewing someone else's design

A review exists to make the design better and to spread understanding, not to prove the reviewer is clever.

### A review process that works

```mermaid
sequenceDiagram
  participant A as Author
  participant R as Reviewers
  participant D as Decider
  A->>R: Doc with focus areas and deadline
  R->>R: Read goals, then the risky parts
  R-->>A: Labelled comments
  A->>A: Revise or answer each comment
  A->>R: Short review meeting on open blocking issues
  R-->>D: Recommendations
  D-->>A: Decision recorded as ADRs
```

The written pass comes before any meeting. Meetings are for the few blocking issues that comments could not settle, not for reading the document together.

### How to read a design

1. **Goals first.** Are they right and measurable? A wrong goal makes every later comment moot.
2. **Numbers.** Recompute one or two estimates. Errors of 10× are common and change the design.
3. **Failure paths.** For each component on the critical path, ask: what if it is slow, down, or returns wrong data?
4. **Alternatives.** Is the strongest alternative described fairly? Is there an obvious one missing?
5. **Operability.** How will the team know it is broken, and how will they roll back?

### Write comments people can act on

Label every comment so the author knows its weight. The Conventional Comments convention offers labels such as `issue`, `suggestion`, `question` and `nitpick`, with a `(blocking)` or `(non-blocking)` decoration.

| Label | Meaning | Example |
|---|---|---|
| issue (blocking) | Must be resolved before approval | "issue (blocking): Section 5.4 has no plan if the relay falls behind; at 120 orders/s, a 10-minute stall is 72,000 rows. What alerts and how does it catch up?" |
| question | Reviewer does not understand; may be fine | "question: Why poll every 100 ms rather than use database notifications?" |
| suggestion | Optional improvement | "suggestion (non-blocking): Consider partitioning the outbox by order ID so two relays can run." |
| nitpick | Trivial; ignore freely | "nitpick: 'Fulfillment' is spelled two ways." |
| praise | Something worth keeping | "praise: The rollback plan per phase is clear." |

Good comments are specific, explain why, and propose a direction when you have one. Comment on the design, not the author: "this path loses events if the broker is down" rather than "you forgot failures". Google's code review guidance makes the same points for code, and they transfer directly.

## Worked example

A team writes a design doc: "Move notification sending off the checkout path." Today checkout calls the email provider synchronously; the provider's p99 is 800 ms, and checkout p99 is 1.4 s against a 1 s target.

**Step 1: the doc.** Summary: publish an event after order commit; a notification worker sends email. Goals: checkout p99 under 1 s at 2,000 req/s; 99% of emails sent within 60 s. Non-goals: SMS and push notifications, email template redesign. Estimates: 2,000 checkouts/s at peak, so up to 2,000 emails/s; the provider allows 500/s on the current plan. Alternatives: async worker via queue; keep synchronous but add a 200 ms timeout and skip email on timeout; batch emails every minute.

**Step 2: the review.** Three reviewers, each with a focus. Labelled comments:

- *issue (blocking)*: Peak 2,000 emails/s exceeds the provider's 500/s limit. During a peak, a 10-minute burst creates a backlog of (2,000 − 500) × 600 = 900,000 emails, which takes at least 30 minutes to drain at 500/s after the burst ends. This breaks the 60 s goal. Resolve with a higher plan, a second provider, or a revised goal for peaks.
- *question*: How is an order's event published if the process crashes after commit? (Points to the outbox, ADR-0007.)
- *suggestion (non-blocking)*: Make the worker idempotent on order ID; at-least-once delivery will produce duplicates.
- *nitpick*: The diagram labels the queue two different ways.

```anim
{
  "type": "bars",
  "title": "Email backlog during a 10-minute peak",
  "unit": "emails waiting",
  "max": 900000,
  "frames": [
    { "bars": [{ "label": "Minute 0", "value": 0 }], "caption": "The peak starts: 2,000 emails/s arrive, the provider sends 500/s." },
    { "bars": [{ "label": "Minute 0", "value": 0 }, { "label": "Minute 10", "value": 900000 }], "highlight": ["Minute 10"], "caption": "After 10 minutes, (2,000 - 500) x 600 = 900,000 emails are waiting." },
    { "bars": [{ "label": "Minute 0", "value": 0 }, { "label": "Minute 10", "value": 900000 }, { "label": "Minute 40", "value": 0 }], "highlight": ["Minute 40"], "caption": "Draining at 500/s takes at least 30 more minutes, far past the 60 s goal." }
  ]
}
```

Notice that one recomputed number turned a vague worry into a blocking issue with a size.

**Step 3: the outcome.** The author confirms with the provider that a higher plan allows 2,500/s for an illustrative extra cost, adds it to the cost section, and keeps the 60 s goal. The idempotency suggestion is accepted. Two ADRs are written: "Send transactional email asynchronously via a queue" and "Use the provider's higher rate plan rather than a second provider", each with context and consequences. The doc status moves to Approved.

```anim
{
  "type": "sequence",
  "title": "From blocking comment to approval",
  "participants": ["Author", "Reviewers", "Provider", "Decider"],
  "messages": [
    { "from": "Author", "to": "Reviewers", "label": "doc with three focus areas", "caption": "The author sends the doc to three reviewers, each with a focus." },
    { "from": "Reviewers", "to": "Author", "label": "blocking: 2,000/s over 500/s", "caption": "A reviewer recomputes the peak and finds the rate-limit gap." },
    { "from": "Author", "to": "Provider", "label": "higher rate plan available?", "caption": "The author checks options with the email provider." },
    { "from": "Provider", "to": "Author", "label": "higher plan: 2,500/s", "caption": "A higher plan allows 2,500 emails per second." },
    { "from": "Author", "to": "Reviewers", "label": "cost added, 60 s goal kept", "caption": "The author adds the cost and keeps the 60 s goal." },
    { "from": "Decider", "to": "Author", "label": "approved, record two ADRs", "caption": "The doc is approved and two ADRs record the decisions." }
  ]
}
```

Notice that the review ends in written records, not only in a changed design.

The blocking comment was worth more than the rest of the review combined, and it came from recomputing one number.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Full design doc | Early feedback on a large change, shared understanding | Author time, review time, can delay start | Work spans teams, takes weeks, or is hard to reverse |
| One-page proposal | Fast, low ceremony | Less room for alternatives and risks | Smaller change within one team |
| ADR only | Captures the decision cheaply | No broad review of the overall design | A single significant decision inside an agreed design |
| Synchronous review meeting | Resolves disagreements quickly | Expensive, favours the loudest voice | Few blocking issues remain after written review |
| Asynchronous written review | Thoughtful, inclusive across time zones | Slower, can stall without a deadline | Default first pass for every doc |

Failure modes:

- **Write-only docs**: approved and never read again. Link ADRs from the code and the service catalogue so they are found.
- **Review by silence**: nobody objects because nobody read it. Assign focus areas and require explicit approval from named reviewers.
- **Doc as justification**: written after the decision to bless it. Alternatives become straw men. Write the doc while the choice is still open.
- **Edited history**: an ADR is rewritten when the decision changes, erasing why it was once right. Supersede instead.
- **Endless review**: no deadline and no decider. Name both at the top.

## Common mistakes

- **Leading with the solution:** reviewers cannot judge a solution without the problem and goals. Put context, goals and non-goals first.
- **One alternative:** a doc that considers nothing else invites the review to do your thinking. Describe at least two real options fairly.
- **No numbers:** "it should scale" cannot be reviewed. Include estimates and the assumptions behind them.
- **ADRs without context:** "We use X" with no forces or consequences tells a future reader nothing. Write the context as if the reader has no history.
- **Unlabelled review comments:** authors cannot tell a blocker from a preference and either ignore everything or fix everything. Label each comment.
- **Reviewing style before substance:** typo comments first signal that the reviewer did not engage with the design. Start with goals, numbers and failure paths.

## In an interview

Design docs come up in senior and staff interviews as "Tell me about a design you wrote" or "How do you drive technical decisions across teams?" A strong answer describes the problem with numbers, the alternatives, how reviewers were chosen and what feedback changed the design, and how the decision was recorded. In a system design round, you can show the habit by ending with "I would record these three decisions as ADRs: ..." during the wrap-up.

Likely follow-ups:

- **"How do you handle a reviewer who strongly disagrees?"** Restate their concern, find whether it is about goals, facts or values, gather data if facts differ, and if disagreement remains, escalate to the named decider and record the dissent in the ADR's context.
- **"How do you keep docs from going stale?"** Do not try to keep design docs current; freeze them as historical. Keep ADRs immutable and superseded, and keep runbooks and interface docs living.
- **"What makes a decision worth an ADR?"** It has real alternatives, is costly to reverse, or accepts a known downside.

## Practice

1. A colleague's design doc has a 2-page solution section, one alternative described in one sentence ("we could use a queue but it adds complexity"), and no estimates. Write three labelled review comments.

> [!TIP]
> **Answer:** Examples: "issue (blocking): Please add load and storage estimates with assumptions; without peak QPS I cannot judge whether the single database in 5.3 is enough." "issue (blocking): The queue alternative needs a fair description: what it would gain (decoupling, smoothing spikes), what it costs, and why it loses against our goals." "question: Goal 2 says 'fast'; what latency target and percentile do we need to meet?"

2. Your team switches from the transactional outbox in ADR-0007 to change data capture after adopting a schema-mapping layer. What do you do with ADR-0007?

> [!TIP]
> **Answer:** Do not edit its content. Write ADR-00NN, "Derive order events with change data capture", whose context explains what changed (the schema-mapping layer removes the contract concern) and links ADR-0007. Then set ADR-0007's status to "Superseded by ADR-00NN". The history now shows why each choice was right at its time.

3. A design doc invites eight reviewers with no focus areas and no deadline. After three weeks, two have commented. What would you change?

> [!TIP]
> **Answer:** Reduce to three or four reviewers, assign each a focus (for example data model, security, operations), set a decision deadline, and name a decider. Ask for explicit approval or blocking comments from each named reviewer, so silence is not treated as agreement.

## Recap

- Design docs get feedback before code; ADRs remember decisions after it.
- A reviewable doc leads with problem, goals and non-goals, gives numbers, and compares real alternatives.
- Name reviewers with focus areas, a decider and a deadline at the top.
- An ADR records context, decision and consequences; it is short, numbered and never rewritten.
- Supersede old ADRs instead of editing them, so the history stays true.
- Review goals first, recompute a number, then walk failure paths.
- Label review comments by weight and comment on the design, not the author.

## Further reading

- [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions): Michael Nygard's original short post proposing ADRs and their sections.
- [Architectural Decision Records](https://adr.github.io/): an index of ADR templates, tools and practices maintained by practitioners.
- [MADR](https://adr.github.io/madr/): a widely used Markdown ADR template that adds decision drivers and options.
- [Design Docs at Google](https://www.industrialempathy.com/posts/design-docs-at-google/): one company's view of what design docs are for and when they are worth writing.
- [How to write code review comments](https://google.github.io/eng-practices/review/reviewer/comments.html): guidance on kind, specific, explained comments that applies to design reviews.
- [Conventional Comments](https://conventionalcomments.org/): the labelling convention used in this lesson for review comments.
