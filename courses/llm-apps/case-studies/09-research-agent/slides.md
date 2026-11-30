---
title: "Design a deep research agent"
subtitle: "Case study 9: parallel workers, hard budgets and citations you can check"
---

<!-- layout: title -->
# Design a deep research agent
Plan, search, read and write a cited report in minutes

???
A good research report takes a person half a day: dozens of searches, forty pages, careful notes and a citation behind every number. In this case study we design an agent system that does this in about six minutes. The hard part is not searching. It is keeping context small, cost bounded and every citation honest.

---

<!-- layout: bullets -->
# Requirements
- Turn a question into a plan of 3 to 7 sub-questions
- Search the web and allowed internal docs, in parallel
- Every factual claim carries a source and a quote
- Stream progress; allow plan edits and cancel
- Hard budgets: time, tokens and cost per report

???
The user asks a question and gets a structured report, not a chat reply. The job is asynchronous, so progress events matter. The one requirement we will not trade away is that every claim is backed by a quote we can check.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **20,000** reports per day, 250 running at peak
- **~750k tokens** per report, 85% on the small model
- **$0.47** per report at hypothetical prices
- **26 M tokens/min** of small-model input at peak

???
These numbers are illustrative and the prices are hypothetical. Notice that the small model reads most of the tokens but costs only about a third of the money. At peak, tokens per minute is the limit we hit first, not requests per second.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
    U[User] --> L[Lead agent]
    L --> Q[Task queue]
    Q --> W[Workers]
    W --> T[Search and fetch]
    W --> N[(Notes)]
    N --> WR[Writer]
    WR --> V[Verifier]
```
The lead plans, workers research in parallel, the verifier gates the output.

???
The lead agent runs on a frontier model and only plans and reviews. Workers run on a small model, each with a clean context for one sub-question. They write notes to a store. The writer drafts from notes, and the verifier checks every citation before release.

---

<!-- layout: anim -->
# Fan-out with budgets
```anim
{
  "type": "graph",
  "title": "Workers under budget",
  "nodes": [
    { "id": "lead", "label": "Lead", "col": 0, "row": 1 },
    { "id": "w1", "label": "Worker 1", "col": 2, "row": 0 },
    { "id": "w2", "label": "Worker 2", "col": 2, "row": 1 },
    { "id": "w3", "label": "Worker 3", "col": 2, "row": 2 },
    { "id": "notes", "label": "Notes", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "lead", "to": "w1" },
    { "from": "lead", "to": "w2" },
    { "from": "lead", "to": "w3" },
    { "from": "w1", "to": "notes" },
    { "from": "w2", "to": "notes" },
    { "from": "w3", "to": "notes" }
  ],
  "frames": [
    { "active": ["lead"], "status": { "lead": "planning" }, "caption": "The lead splits the question into three sub-questions." },
    { "active": ["w1", "w2", "w3"], "edges": [["lead", "w1"], ["lead", "w2"], ["lead", "w3"]], "caption": "Three workers start at once, each with a 12-step budget." },
    { "active": ["w1", "w2", "notes"], "edges": [["w1", "notes"], ["w2", "notes"]], "status": { "w1": "done", "w2": "done", "w3": "step 12" }, "caption": "Two finish. Worker 3 reaches its step limit." },
    { "active": ["w3", "notes"], "edges": [["w3", "notes"]], "status": { "w3": "partial" }, "caption": "Worker 3 returns partial notes, marked incomplete, instead of failing." }
  ]
}
```

???
Watch the budget in action. Each worker has a step limit enforced in code. When worker three hits it, it does not crash the job. It returns what it found, marked incomplete, and the lead decides whether a second round is worth the money.

---

<!-- layout: bullets -->
# Keep worker context small
- Never put raw pages in the worker loop
- An extraction call turns a page into **notes with quotes**
- Rank search results; fetch only 2 or 3
- Workers return a ~2,000-token summary to the lead

???
Every step of an agent loop re-sends the whole context, so context size multiplies cost. A five-thousand-token page becomes about four hundred tokens of notes. The lead plans from short summaries, so five workers cost it ten thousand tokens instead of two hundred thousand.

---

<!-- layout: diagram -->
# Citations you can trust
```mermaid
flowchart TD
    D[Claim with note id] --> E{Note exists?}
    E -->|no| X[Remove]
    E -->|yes| Q{Quote in source text?}
    Q -->|no| X
    Q -->|yes| J{"Judge: quote supports claim?"}
    J -->|yes| K[Keep]
    J -->|no| X
```

???
The writer can only cite note ids, so it cannot invent a URL. A plain string match proves the quote exists in the stored page. Only the last question, whether the quote supports the claim, needs a model, and that model sees just the claim and the quote.

---

<!-- layout: numbers -->
# Latency budget, one report (p50)
- **20 s** plan
- **180 s** parallel workers
- **30–120 s** review and optional second round
- **80 s** write and verify

???
These are illustrative numbers. The parallel worker phase dominates. A second round costs about ninety seconds and ten cents, so the lead should spend it only on real gaps or conflicting numbers.

---

<!-- layout: compare -->
# Evaluation plan
## Offline
- 150 questions with expert key facts
- Fact recall, citation precision, trap rate
- Separate evals for planner and verifier
## Online
- Citation click and flag rates
- Cancel rate and time to report
- Grader calibrated on 50 human scores

???
Evaluate the whole report and each component. The verifier is a classifier, so measure its precision and recall on labelled claim and quote pairs. Model graders have biases, such as preferring longer reports, so calibrate them against human scores before you trust them.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- **Prompt injection** in web pages: workers have no write tools
- **Fabricated citations**: cite note ids only, verify quotes
- **Query drift**: restate the sub-question every step
- **Premise acceptance**: plan a sub-question that tests it
- **Stale numbers**: state the source date beside each figure

???
A research agent reads untrusted text by design, so its safety comes from what it cannot do. A poisoned page can bias notes, but it cannot send email or change data. The other failures are quieter: drifting off topic, agreeing with a false premise, or presenting a five-year-old price as current.

---

<!-- layout: compare -->
# Single loop or lead plus workers?
## Single agent loop
- Simple to build and trace
- Sequential, context fills up
- Best under 10 sources
## Lead plus workers
- Parallel, clean contexts
- More total tokens
- Best for broad questions

???
Parallel workers use more tokens in total because each one re-discovers context. You are buying wall-clock time and coverage with money. For narrow questions, let the lead choose a single worker.

---

<!-- layout: bullets -->
# Evolution
- **10×**: prompt caching, shared page cache, route easy questions
- **10×**: spread across accounts to stay under token limits
- **100×**: own models for extraction and verification
- **100×**: own index for common domains, scheduled re-research

???
At ten times the volume, model spend dominates, so cache fixed prompt prefixes and route easy questions to a cheaper path. At a hundred times, the narrow, high-volume tasks like extraction move to models you serve yourself. Per-team budgets then lead naturally to an LLM gateway.

---

<!-- layout: quiz -->
# Which step stops the writer citing a page nobody read?
- Asking the writer to be careful in the prompt
- The writer may cite only stored note ids (correct)
- Using a larger model for the writer
- Sampling 10% of citations for human review

???
Prompts reduce errors but do not remove them, and a bigger model still invents plausible URLs. Restricting citations to stored note ids makes a fabricated source impossible by construction. Sampling helps measure quality but lets most errors through.

---

<!-- layout: recap -->
# Recap
- Lead plans; parallel workers research in clean contexts
- Budgets live in code: steps, tokens, time, cost
- Notes with exact quotes are the unit of evidence
- Verify every citation before the reader sees it
- Evaluate recall, citation precision and traps

???
A deep research agent is a workflow of narrow agents, not one big prompt. Keep raw pages out of the loop, enforce budgets in code and treat citations as data you can check. Next we move from minutes to milliseconds with a real-time voice assistant.
