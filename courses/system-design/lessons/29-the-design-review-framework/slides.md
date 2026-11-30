---
title: "The design review framework"
subtitle: "Lesson 29 · Design at scale and practice"
---

<!-- layout: title -->
# The design review framework
A repeatable 45-minute method

???
This is the method every case study in this course follows. It works for interviews and for real design reviews. It gives you phases, a time budget, a question bank, and a way to handle pushback.

---

<!-- layout: compare -->
# Same knowledge, different outcomes
## With a method
- Requirements and numbers on the board
- API, schema, diagram
- Two deep dives on the hard parts
## Without one
- A lovely queue diagram
- No idea of comments per second
- Moderation requirement appears at minute 30

???
Two engineers, same prompt, same knowledge. One finishes with a complete, justified design. The other spent twenty minutes on a favourite topic and got blindsided by a requirement. The difference is process, not knowledge.

---

<!-- layout: diagram -->
# The session is a funnel
```mermaid
flowchart TD
  C["Clarify"] --> E["Estimate"]
  E --> A["API"]
  A --> D["Data"]
  D --> H["High-level"]
  H --> DD["Deep dives"]
  DD --> W["Wrap-up"]
```
Each phase's output constrains the next.

???
You cannot choose a database without access patterns, or access patterns without an API, or judge the API without numbers. Skipping a phase means a later decision rests on a guess.

---

<!-- layout: numbers -->
# The minute budget for 45 minutes
- **5 + 4** clarify, then estimate
- **4 + 5** API, then data
- **10** high-level design
- **13 + 4** deep dives, then wrap-up

???
Five minutes to clarify, four to estimate, four on the API, five on data, ten on the high-level design, thirteen on deep dives, and four to wrap up. That adds to forty-five. With more time, grow the deep dives first.

---

<!-- layout: bullets -->
# Phase 1: clarify
- List 3-5 core actions
- Write scale, latency, consistency and durability targets
- State what is **out of scope**
- Ask only questions whose answers change the design

???
Turn the vague prompt into a short agreed list on the board. The out-of-scope list protects your time and shows judgement. Do not interrogate; pick the questions that matter.

---

<!-- layout: bullets -->
# Phase 2: estimate
- Peak read and write QPS
- Read-to-write ratio
- Storage per year
- One sentence: **what the numbers imply**

???
Only compute numbers that change the design, round hard, and say assumptions aloud. Then say what they mean, for example: reads outnumber writes four hundred to one, so this is a caching problem.

---

<!-- layout: bullets -->
# Phases 3 and 4: API and data
- 3-6 operations with pagination
- Idempotency keys for retried writes
- Entities, keys, top three queries
- Partition key and hot-key risk

???
The API is the contract the data model must serve. Then pick a store from the access patterns, not habit. If data must be sharded, name the partition key and check whether one key could get too much traffic.

---

<!-- layout: bullets -->
# Phases 5 to 7
- **High-level**: every requirement traced end to end, simply
- **Deep dives**: you propose the 2-3 hard parts
- Each: options, criteria, choice, cost, failure
- **Wrap-up**: bottleneck, failure mode, monitoring, 10×

???
The high-level design should be simple and complete. Add queues and shards in the deep dives, where numbers justify them. Always save four minutes for the wrap-up, where you show you know the design's limits.

---

<!-- layout: bullets -->
# Questions that change designs
- How spiky is traffic? Any known peak events?
- Can a user see data 5 seconds stale?
- Can we ever lose a write?
- One region or global? Residency rules?
- What breaks first at 10× load?

???
This is a slice of the question bank. Each question can change a component: spikes mean caching or queues, staleness tolerance decides consistency, durability decides replication, geography decides regions.

---

<!-- layout: bullets -->
# Present trade-offs in four beats
- **Options**: at least two real alternatives
- **Criteria**: tie to a requirement or number
- **Choice**: say why it wins here
- **Cost**: what you give up, when you would switch

???
Use the same shape for every significant decision. It makes your reasoning easy to follow and easy to challenge, which is exactly what a reviewer wants.

---

<!-- layout: diagram -->
# Handling pushback
```mermaid
stateDiagram-v2
  [*] --> Restate
  Restate --> Probe
  Restate --> Flaw
  Restate --> NewConstraint
  Probe --> Defend
  Flaw --> Adapt
  NewConstraint --> Adapt
```
Restate first, then decide which kind it is.

???
Restate the concern before answering. A probe tests whether you understand your choice, so defend it with numbers. A real flaw deserves a quick acknowledgement and a fix. A new constraint goes into the requirements list first, then you trace its effects.

---

<!-- layout: anim -->
# A probe, answered with numbers

```anim
{
  "type": "sequence",
  "title": "Answering a probe",
  "participants": ["Interviewer", "Candidate"],
  "messages": [
    { "from": "Interviewer", "to": "Candidate", "label": "Why not a wide-column store?", "caption": "The interviewer questions the relational choice." },
    { "from": "Candidate", "to": "Candidate", "label": "classify: a probe", "caption": "Nothing broke and nothing changed: it is a probe." },
    { "from": "Candidate", "to": "Interviewer", "label": "restate: writes peak ~50/s", "caption": "Restate the criterion with its number." },
    { "from": "Candidate", "to": "Interviewer", "label": "flips at tens of thousands/s", "caption": "Say when the choice would flip." }
  ]
}
```

Defend with the criterion, then name the limit.

???
The interviewer asks why not a wide-column store for write scale. The candidate first classifies it as a probe, because nothing is broken and no requirement changed. Then the answer restates the number that drove the choice: about fifty writes per second at peak. Finally it names when the choice would flip, at sustained writes in the tens of thousands per second.

---

<!-- layout: bullets -->
# Red flags reviewers watch for
- Boxes before any questions
- Numbers computed, then ignored
- Brand names instead of mechanisms
- Complexity the numbers do not justify
- Caving at the first question, or defending a real flaw
- No time left for deep dives or wrap-up

???
These are the patterns that sink sessions. Most come from skipping a phase or losing track of time. The checklist is the antidote.

---

<!-- layout: numbers -->
# Worked example: news comments
- **~23,000 req/s** peak comment reads in breaking news
- **~50 writes/s** at peak
- **~300 GB/year** of comments
- **3 s** CDN TTL on the hot first page

???
The numbers tell us the story: a read-heavy hot-key problem with tiny storage. So a relational database with replicas is enough, and the deep dive goes to caching the hot article at the edge with a short TTL that still meets the five-second freshness target.

---

<!-- layout: anim -->
# The board at each phase

```anim
{
  "type": "table",
  "title": "The board fills in",
  "columns": ["Clock", "Board"],
  "frames": [
    { "rows": [["0-9", "targets, 23,000 reads/s"]], "caption": "Clarify and estimate: targets and the read peak." },
    { "rows": [["0-9", "targets, 23,000 reads/s"], ["9-28", "API, schema, diagram"]], "highlight": [[1, 1]], "caption": "API, data model and high-level design follow." },
    { "rows": [["0-9", "targets, 23,000 reads/s"], ["9-28", "API, schema, diagram"], ["28-45", "deep dives, risks"]], "highlightRows": [2], "caption": "Deep dives and wrap-up close the session." }
  ]
}
```

Each phase leaves an artefact the next one uses.

???
By minute nine the board holds the targets and the peak of twenty-three thousand reads per second. The next nineteen minutes add the API, the schema and the high-level diagram. The last seventeen minutes go to deep dives and the wrap-up list of risks.

---

<!-- layout: quiz -->
# Minute 22 and still on the data model. What now?
- Keep exploring until the choice is perfect
- Skip to wrap-up
- Decide now, note the open question, move to high-level design (correct)
- Ask the interviewer to pick the database

???
Make a decision with a one-line rationale and park the alternatives as an open question. You are four minutes behind, so keep the high-level design simple and protect your deep-dive time.

---

<!-- layout: recap -->
# Recap
- Seven phases: 5, 4, 4, 5, 10, 13, 4 minutes
- Ask questions that change the design; write answers down
- Let the numbers pick the deep dives
- Options, criteria, choice, cost for every decision
- Restate pushback, classify it, defend or adapt
- Reuse the checklist for every case study

???
This method is reusable everywhere in the course. Every case study's interview walkthrough follows these phases. Next lesson shows how to write the design down so it gets reviewed and remembered.
