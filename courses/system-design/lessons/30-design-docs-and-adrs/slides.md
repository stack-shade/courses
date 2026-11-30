---
title: "Design docs and ADRs"
subtitle: "Lesson 30 · Design at scale and practice"
---

<!-- layout: title -->
# Design docs and ADRs
Write designs that get read, reviewed and remembered

???
This last lesson of the module is about writing. A design doc gets you feedback before code exists. An architecture decision record remembers why a choice was made. We will build a template for each and practise reviewing.

---

<!-- layout: statement -->
# Nobody remembered why the outbox existed
So someone removed it, and events started disappearing

???
Here is the failure we want to prevent. A team added an outbox table for a good reason, never wrote the reason down, and eighteen months later a new engineer removed it as needless complexity. The original problem came straight back.

---

<!-- layout: diagram -->
# Two artefacts, two jobs
```mermaid
flowchart LR
  P["Problem"] --> DD["Design doc"]
  DD --> R["Review"]
  R --> A1["ADR 1"]
  R --> A2["ADR 2"]
  A1 -.-> A3["ADR 3 supersedes 1"]
```
Docs start the conversation. ADRs are the memory.

???
The design doc is written to be challenged, for reviewers this month. ADRs are short immutable records of single decisions, for engineers years from now. When context changes, a new ADR supersedes the old one.

---

<!-- layout: compare -->
# Design doc vs ADR
## Design doc
- 3-10 pages
- For reviewers now
- Explores options, gets feedback
- Frozen after it is built
## ADR
- 1-2 pages
- For maintainers later
- Records one decision and its context
- Never edited, only superseded

???
Keep the two separate. A design doc can produce several ADRs. The doc goes quiet once the work ships; the ADRs live as long as the system does.

---

<!-- layout: bullets -->
# What makes a doc reviewable
- Problem, goals and **non-goals** first, with numbers
- At least two real alternatives, described fairly
- Risks and open questions named
- Reviewers with focus areas, a decider, a deadline
- Short enough to read in one sitting

???
Reviewers can only act on what they can find and judge. If the goals are wrong, they should be able to stop on page one. Naming focus areas and a deadline turns a vague invitation into a real review.

---

<!-- layout: code -->
# Design doc skeleton
```markdown
# Title
Status · Authors · Reviewers and focus · Deadline
1. Summary          6. Alternatives considered
2. Context          7. Security, observability, cost
3. Goals, non-goals 8. Rollout and rollback
4. Requirements     9. Risks and open questions
5. Proposed design 10. Decisions (links to ADRs)
```

???
This is the template from the article, compressed. It follows the same order as our design review framework: requirements and numbers, then the design, then alternatives, operations, rollout and risks. The last section links the ADRs that came out of the review.

---

<!-- layout: diagram -->
# A doc's lifecycle
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> InReview
  InReview --> Draft
  InReview --> Approved
  InReview --> Abandoned
  Approved --> Implemented
```
Abandoned is a good outcome if the work was not worth doing.

???
A doc moves from draft to review and back until the decider approves it. Sometimes review shows the work is not worth it. Recording that saves the next person from repeating the analysis.

---

<!-- layout: bullets -->
# When to write an ADR
- Real alternatives, and costly to reverse
- A reviewer asked why and the answer was long
- You accept a known downside on purpose
- You are overturning an earlier decision

???
ADRs are for architecturally significant decisions: structure, interfaces, technology, non-functional properties. Do not write them for choices that are cheap to undo or dictated by an existing standard.

---

<!-- layout: code -->
# ADR skeleton
```markdown
# ADR-NNNN: Use X for Y
Status: Proposed | Accepted | Superseded by ADR-NNNN
Date · Deciders · Related
## Context
## Decision drivers
## Options considered
## Decision
## Consequences
```

???
Michael Nygard's original format had context, decision and consequences. Variants like MADR add drivers and options. The essential part is that context and consequences sit next to the decision.

---

<!-- layout: bullets -->
# Example: ADR-0007, transactional outbox
- **Context**: order commit and event publish are separate systems
- **Driver**: no lost events during 10-minute broker outages
- **Decision**: write event rows in the same transaction
- **Cost**: at-least-once delivery, idempotent consumers, relay to monitor

???
The filled example records why the outbox exists. Two broker maintenance windows lost events last quarter. The outbox guarantees an event exists if and only if the order does. The price is duplicates downstream and one more component to watch.

---

<!-- layout: anim -->
# Supersede, never edit

```anim
{
  "type": "table",
  "title": "ADR-0007 over time",
  "columns": ["ADR", "Status"],
  "frames": [
    { "rows": [["ADR-0007 outbox", "Proposed"]], "caption": "The outbox decision is proposed." },
    { "rows": [["ADR-0007 outbox", "Accepted"]], "highlight": [[0, 1]], "caption": "It is accepted and its text is now fixed." },
    { "rows": [["ADR-0007 outbox", "Accepted"], ["ADR-00NN CDC", "Proposed"]], "highlight": [[1, 1]], "caption": "New context brings a change data capture proposal." },
    { "rows": [["ADR-0007 outbox", "Superseded"], ["ADR-00NN CDC", "Accepted"]], "highlight": [[0, 1], [1, 1]], "caption": "The new ADR is accepted; only the old status changes." }
  ]
}
```

The history stays true because nothing is rewritten.

???
ADR-0007 starts as a proposal and is accepted, and from then on its content is fixed. Later, a schema-mapping layer makes change data capture attractive, so a new ADR is proposed rather than an edit. When it is accepted, ADR-0007 only gets a new status pointing to its successor.

---

<!-- layout: diagram -->
# A review process that works
```mermaid
sequenceDiagram
  participant A as Author
  participant R as Reviewers
  participant D as Decider
  A->>R: Doc, focus areas, deadline
  R-->>A: Labelled comments
  A->>R: Meeting on blocking issues only
  D-->>A: Decision as ADRs
```
Written pass first. Meetings only for what comments could not settle.

???
Reviewers read and comment asynchronously. The author answers each comment. A short meeting handles only the blocking issues left. The decider records the outcome as ADRs.

---

<!-- layout: bullets -->
# How to read a design
- Goals first: right and measurable?
- Recompute one or two numbers
- Walk failure paths: slow, down, wrong data
- Is the strongest alternative described fairly?
- How will they detect problems and roll back?

???
Read in order of leverage. A wrong goal makes everything else moot. Recomputing a single estimate often finds a ten-times error. Failure paths and operability are where designs most often fall short.

---

<!-- layout: bullets -->
# Label every comment
- `issue (blocking)`: must be resolved before approval
- `question`: I do not understand; may be fine
- `suggestion (non-blocking)`: optional improvement
- `nitpick`: trivial, ignore freely
- `praise`: worth keeping

???
Labels tell the author how much weight each comment carries. Without them, authors either fix everything or ignore everything. Comment on the design, not the author, and say why.

---

<!-- layout: numbers -->
# One recomputed number saved the review
- **2,000 emails/s** at peak checkout
- **500/s** provider rate limit
- **900,000** backlog after a 10-minute burst
- **30+ min** to drain, against a 60 s goal

???
In the worked example, one reviewer multiplied two numbers from the doc and found the plan could not meet its own goal at peak. That blocking comment was worth more than the rest of the review. The fix was a higher rate plan, recorded as an ADR.

---

<!-- layout: anim -->
# How the backlog builds

```anim
{
  "type": "bars",
  "title": "Email backlog in a 10-minute peak",
  "unit": "emails waiting",
  "max": 900000,
  "frames": [
    { "bars": [{ "label": "Minute 0", "value": 0 }], "caption": "2,000 emails/s arrive; the provider sends 500/s." },
    { "bars": [{ "label": "Minute 0", "value": 0 }, { "label": "Minute 10", "value": 900000 }], "highlight": ["Minute 10"], "caption": "After 10 minutes, 900,000 emails wait." },
    { "bars": [{ "label": "Minute 0", "value": 0 }, { "label": "Minute 10", "value": 900000 }, { "label": "Minute 40", "value": 0 }], "highlight": ["Minute 40"], "caption": "Draining at 500/s takes 30 more minutes." }
  ]
}
```

The 60 s goal fails by half an hour.

???
At peak, two thousand emails per second arrive but the provider sends only five hundred. Fifteen hundred extra per second for six hundred seconds leaves nine hundred thousand waiting. At five hundred per second that takes at least thirty more minutes to drain, so the sixty-second goal fails badly.

---

<!-- layout: quiz -->
# The team replaces the outbox with change data capture. What happens to ADR-0007?
- Edit it to describe change data capture
- Delete it
- Write a new ADR and mark 0007 superseded (correct)
- Nothing, ADRs are optional

???
ADRs are never rewritten. A new ADR explains the new context and links the old one, and the old one's status becomes superseded. The history stays true.

---

<!-- layout: recap -->
# Recap
- Docs get feedback before code; ADRs remember after
- Lead with goals, non-goals, numbers and real alternatives
- Name reviewers, focus areas, a decider and a deadline
- ADRs: context, decision, consequences, never edited
- Review goals, numbers and failure paths first
- Label comments by weight

???
Writing is part of design, not paperwork after it. That completes the module. The checkpoint asks you to bring multi-region, styles, cost, the review method and an ADR together in one design.
