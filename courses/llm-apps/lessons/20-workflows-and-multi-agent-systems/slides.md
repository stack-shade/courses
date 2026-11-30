---
title: "Workflows and multi-agent systems"
subtitle: "Module 4: Tools and agents"
---

<!-- layout: title -->
# Workflows and multi-agent systems
Choose the simplest structure that solves the task.

???
This lesson closes the module. We compare fixed workflows with agents, walk through the common patterns, build an orchestrator-worker system, and put numbers on its cost and failure risk. We also cover when not to use agents at all.

---

<!-- layout: numbers -->
# Why restraint pays
- **0.95⁵ ≈ 77%**: five hand-offs, each 95% right
- **About 4×** chat tokens for single agents, in one reported system
- **About 15×** for its multi-agent setup
- **4 steps**: the release-notes workflow that replaced 5 agents

???
Hand-off errors compound, and tokens multiply. The four and fifteen times figures come from Anthropic's write-up of its multi-agent research system, where the cost was worth it for broad research. For release notes, a fixed four-step workflow was cheaper, faster and testable.

---

<!-- layout: diagram -->
# A spectrum of control
```mermaid
flowchart LR
    A["Single call"] --> B["Workflow"]
    B --> C["Agent"]
    C --> D["Multi-agent"]
```
Each step right buys flexibility and costs predictability.

???
At the left, code decides everything. At the right, models decide what to do and even start other models. Every move to the right needs a measured reason.

---

<!-- layout: compare -->
# Workflow versus agent
## Workflow
- Models and tools on **predefined code paths**
- Fixed cost per request
- Each step testable on its own
## Agent
- The model **directs its own process**
- Variable steps, cost and latency
- Adapts to what it finds

???
This is the line Anthropic's Building effective agents post draws. Its advice is to start with the simplest solution, often a single call with retrieval, and add steps only when they show a gain.

---

<!-- layout: section -->
# Workflow patterns
Five patterns cover most systems.

???
These come from the same post. You have already used pieces of most of them in earlier lessons.

---

<!-- layout: bullets -->
# The five patterns
- **Prompt chaining** with code gates between steps
- **Routing** to specialized prompts or models
- **Parallelization**: sectioning or voting
- **Orchestrator-workers**: a model plans subtasks at run time
- **Evaluator-optimizer**: produce, critique, repeat

???
Chaining suits fixed stages. Routing suits mixed traffic. Parallelization splits independent parts or votes for confidence. Orchestrator-workers lets a model decide the subtasks. Evaluator-optimizer loops until a check passes, with a cap on rounds.

---

<!-- layout: diagram -->
# Routing with a gate
```mermaid
flowchart LR
    I[Ticket] --> R{Router}
    R --> P1[Refund prompt]
    R --> P2[Bug prompt]
    P1 --> G{"Gate: code check"}
    P2 --> G
    G --> O[Reply]
```
Gates are ordinary code, so you can test them.

???
A router classifies each ticket and sends it to a specialist prompt. A gate checks the output before it leaves, for example that a refund reply cites an order id. Measure the router like any classifier; even ninety-seven percent accuracy misroutes three in a hundred.

---

<!-- layout: section -->
# Orchestrator-workers
When you cannot list the subtasks in advance.

???
Now the pattern most people mean by multi-agent. An orchestrator plans at run time and hands each part to a worker with its own fresh context.

---

<!-- layout: anim -->
# Fan-out with one failure
```anim
{
  "type": "graph",
  "title": "Orchestrator-worker fan-out with one failure",
  "nodes": [
    { "id": "orch", "label": "Orchestrator", "col": 1, "row": 2 },
    { "id": "w1", "label": "Worker A", "col": 3, "row": 0 },
    { "id": "w2", "label": "Worker B", "col": 3, "row": 1 },
    { "id": "w3", "label": "Worker C", "col": 3, "row": 3 },
    { "id": "w4", "label": "Worker D", "col": 3, "row": 4 },
    { "id": "report", "label": "Report", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "orch", "to": "w1" },
    { "from": "orch", "to": "w2" },
    { "from": "orch", "to": "w3" },
    { "from": "orch", "to": "w4" },
    { "from": "orch", "to": "report" }
  ],
  "frames": [
    { "active": ["orch"], "status": { "orch": "planning" }, "caption": "The orchestrator plans four subtasks." },
    { "active": ["orch", "w1", "w2", "w3", "w4"], "edges": [["orch", "w1"], ["orch", "w2"], ["orch", "w3"], ["orch", "w4"]], "status": { "w1": "running", "w2": "running", "w3": "running", "w4": "running" }, "caption": "Four workers start in parallel with briefs and budgets." },
    { "active": ["w1", "w2", "w3", "w4"], "status": { "w1": "done", "w2": "done", "w3": "timeout", "w4": "done" }, "caption": "Worker C times out at its step budget." },
    { "active": ["orch", "w3"], "edges": [["orch", "w3"]], "status": { "w3": "retry" }, "caption": "The orchestrator retries C once with a narrower brief." },
    { "active": ["orch", "report"], "edges": [["orch", "report"]], "status": { "report": "4 of 4" }, "caption": "All summaries arrive and the report is written." }
  ]
}
```

???
The orchestrator plans, then four workers run in parallel, each with a brief and a budget. Worker C times out, so the orchestrator retries it once with a narrower brief. Then it writes the report. Notice the workers never talk to each other, which keeps every trace readable.

---

<!-- layout: bullets -->
# A worker knows only its brief
- **Goal**: one concrete question
- **Scope**: what is in and out
- **Output**: format and length, with sources
- **Budget**: steps and tokens
- **Tools**: only the ones it needs

???
Vague briefs cause duplicated and off-target work. Write each brief so a capable stranger could do the job without asking a question, and make scopes non-overlapping.

---

<!-- layout: code -->
# Parallel fan-out with retries and gaps
```python
async def orchestrate(topics):
    briefs = [{"topic": t, "max_steps": 6} for t in topics]
    results = await asyncio.gather(
        *(run_with_retry(b, timeout_s=60) for b in briefs))
    done = [r for r in results if "summary" in r]
    missing = [r["topic"] for r in results if "error" in r]
    return {"sections": done, "missing": missing}
```

???
Each worker gets a timeout and one retry. The orchestrator never fails as a whole because one worker did. It returns what it has and lists exactly what is missing, so the synthesis can say so.

---

<!-- layout: anim -->
# Isolation can save tokens, until workers explore
```anim
{
  "type": "bars",
  "title": "Input tokens for the same research task",
  "unit": "tokens",
  "frames": [
    { "bars": [{ "label": "single agent", "value": 624000 }], "caption": "One agent, 24 steps in one growing context." },
    { "bars": [{ "label": "single agent", "value": 624000 }, { "label": "multi-agent", "value": 202000 }], "highlight": ["multi-agent"], "caption": "Four 6-step workers plus an orchestrator: about a third." },
    { "bars": [{ "label": "single agent", "value": 624000 }, { "label": "multi-agent", "value": 202000 }, { "label": "18-step workers", "value": 1450000 }], "highlight": ["18-step workers"], "caption": "Let workers run 18 steps and it jumps to 1.45 million." }
  ]
}
```

???
One agent doing twenty-four steps in one context pays the quadratic history cost: six hundred twenty-four thousand tokens. Four workers in fresh contexts plus an orchestrator use about two hundred thousand. But raise each worker to eighteen steps and the total passes one point four million. Budget the workers.

---

<!-- layout: numbers -->
# Reliability compounds
- **0.9⁴ ≈ 66%**: four workers, no retries
- **0.99⁴ ≈ 96%**: one retry each
- **Partial results**: the report always ships, gaps listed

???
If each worker succeeds ninety percent of the time, all four succeed only two times in three. One retry lifts each worker to ninety-nine percent. Accepting partial results means the user always gets something useful.

---

<!-- layout: bullets -->
# Coordination failures
- **Duplicated work** from overlapping briefs
- **Lost constraints** in hand-offs
- **Conflicting writes** to the same file or record
- **Nobody verifies** worker summaries
- Fix: one writer, clear scopes, a check step

???
Research on multi-agent failures groups many problems under poor specification, misalignment and weak verification. Keep workers read-only or partitioned, pass constraints in every brief, and verify claims that matter.

---

<!-- layout: statement -->
# Don't use an agent when you can write the steps down
Known steps, tight latency, low value per request: use a workflow.

???
Extraction, classification, summarization and drafting are workflows. Use agents for open-ended, breadth-first, valuable tasks like research or investigation, where each finding changes the next step.

---

<!-- layout: quiz -->
# Which task most needs an agent rather than a workflow?
- Route incoming emails to sales, support or billing
- Translate articles and check them against a glossary
- Find why a nightly job fails only on Tuesdays (correct)
- Summarize every merged pull request

???
Routing, translation with a check, and summarization all have steps you can write down. Investigating an intermittent failure does not: each finding changes what to look at next, which is what an agent loop is for.

---

<!-- layout: recap -->
# Recap
- Workflows follow code paths; agents direct their own
- Start simple; add autonomy only for a measured gain
- Chaining, routing, parallelization, orchestrator-workers, evaluator-optimizer
- Workers need briefs, budgets, timeouts and retries
- Tokens multiply and success compounds: ship partial results
- No agents when steps are known or latency is tight

???
That completes the tools and agents module. You can now call tools safely, run a bounded agent loop, connect servers through MCP, manage context and memory, and choose the right structure for a task. Next module takes all of this into production.
