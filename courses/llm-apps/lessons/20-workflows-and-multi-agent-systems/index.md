---
title: "Workflows and multi-agent systems"
slug: "20-workflows-and-multi-agent-systems"
number: 20
module: "tools-and-agents"
summary: "Fixed workflows versus agents, the common workflow patterns, orchestrator-worker designs with parallel fan-out, their cost and failure risk, and when not to use agents at all."
objectives:
  - "Choose between a single call, a workflow and an agent for a given task"
  - "Design an orchestrator-worker system with briefs, budgets and partial-failure handling"
  - "Estimate the token cost, latency and failure risk of multi-agent designs"
prerequisites: ["17-the-agent-loop", "19-context-engineering-and-memory"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Building effective agents (Anthropic Engineering)"
    url: "https://www.anthropic.com/research/building-effective-agents"
  - title: "How we built our multi-agent research system (Anthropic Engineering)"
    url: "https://www.anthropic.com/research/multi-agent-research-system"
  - title: "Why Do Multi-Agent LLM Systems Fail? (Cemri et al., 2025)"
    url: "https://arxiv.org/abs/2503.13657"
  - title: "AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation (Wu et al., 2023)"
    url: "https://arxiv.org/abs/2308.08155"
---

## Why this matters

A team wants release notes written from merged pull requests. Their first design has five agents: a planner, a reader per repository, a writer, a critic and an editor, all talking to each other. It works in the demo. In production it is slow, expensive and hard to debug. When the notes come out wrong, nobody can say which agent caused it.

A second design is a fixed pipeline: fetch merged pull requests with plain code, ask a model to classify each one (feature, fix, internal), ask a model to write a section per class, then run a check that every pull request number appears once. Four steps, all known in advance. It is cheaper, faster and every step can be tested.

The numbers explain why. Suppose (illustrative) each hand-off between agents goes right 95% of the time. A chain of 5 hand-offs is fully right 0.95⁵ ≈ 77% of the time. And tokens multiply: Anthropic reported in its write-up of a multi-agent research system that its agents used about 4 times the tokens of a chat interaction, and its multi-agent setup about 15 times. They found it worth it for broad research tasks where the answer is valuable. For release notes it is not.

This lesson is about choosing the simplest structure that solves the task, and, when you do need several agents, building them so the cost and failure risk stay bounded.

## Mental model

Think of a spectrum of control. At one end, your code decides every step and the model fills in blanks. At the other end, models decide what to do next, including whether to start other models.

```mermaid
flowchart LR
    A["Single call"] --> B["Workflow: code decides the path"]
    B --> C["Agent: model decides the path"]
    C --> D["Multi-agent: models start models"]
```

Moving right buys flexibility for open-ended tasks. It costs predictability, testability, latency and money. Anthropic's "Building effective agents" draws the key line in the middle:

- **Workflows** are systems where models and tools are orchestrated through **predefined code paths**.
- **Agents** are systems where the model **dynamically directs** its own process and tool use.

Its advice is to start with the simplest solution, often a single well-prompted call with retrieval, and to add steps only when they show a measured gain. Treat that as the default for this whole lesson: every arrow to the right needs a reason.

## Workflow patterns

The same post describes a small set of workflow patterns that cover most real systems. You have seen pieces of them already.

| Pattern | How it works | Good for | Watch out for |
|---|---|---|---|
| Prompt chaining | Step 1 output feeds step 2, with code checks (gates) between | Tasks with clear fixed stages, such as outline, then draft, then format | Errors early in the chain carry forward |
| Routing | A classifier sends each input to a specialized prompt or model | Mixed traffic: refunds, bugs and sales questions | Misrouted inputs; measure router accuracy |
| Parallelization: sectioning | Independent parts run at the same time and are combined | Checking a document against 5 separate policies | Parts that are not really independent |
| Parallelization: voting | The same task runs several times and the answers are combined | Higher confidence on a yes/no judgment | N times the cost |
| Orchestrator-workers | A model breaks the task into subtasks at run time and hands them to workers | Tasks whose subtasks are not known in advance | Cost, coordination, partial failure |
| Evaluator-optimizer | One call produces, another critiques, repeat until a check passes | Translation, writing with clear criteria | Loops that never pass; cap rounds |

Notice that orchestrator-workers is the one pattern where a model decides the shape of the work at run time. The post still files it under workflows, because the outer structure (plan, fan out, combine) is fixed in code. In the others, code fixes the path and models fill in steps.

### Chaining and routing in practice

```mermaid
flowchart LR
    I[Ticket] --> R{"Router: classify"}
    R -->|refund| P1["Refund prompt + tools"]
    R -->|bug| P2["Bug triage prompt"]
    R -->|other| P3["General answer prompt"]
    P1 --> G{"Gate: policy check"}
    P2 --> G
    P3 --> G
    G -->|pass| O[Reply]
    G -->|fail| H[Human queue]
```

Notice the gate. Code checks each output before it leaves: a refund reply must cite an order id, a bug reply must include a ticket link. Gates are where workflows earn their reliability, because each check is ordinary code you can test.

A router is a classification task, so evaluate it like one (lesson 9): build a labelled set of 200 tickets, measure accuracy per class, and look at the confusion between classes. A router that is 97% accurate still sends 3 tickets in 100 to the wrong specialist, so the specialists need a way to say "this is not mine".

### Evaluator-optimizer loops

An evaluator-optimizer pairs a producer call with a critic call. The critic checks the draft against explicit criteria, such as "every glossary term is translated as listed", and returns specific feedback. The producer revises. Code caps the rounds.

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Evaluate
    Evaluate --> Done: all criteria pass
    Evaluate --> Revise: feedback, round under 3
    Revise --> Evaluate
    Evaluate --> Human: round limit reached
    Done --> [*]
    Human --> [*]
```

Notice the exit to a human. Without a round limit, a critic that is never satisfied turns this workflow into an unbounded loop.

### When is a workflow enough?

Use a workflow when you can write the steps down before you see the input. Most business features fit: extract, classify, summarize, draft, check. You get fixed cost per request, simple tests per step, and traces that read like a recipe. Reach for an agent only when the number or kind of steps truly depends on what the model finds along the way, such as debugging, open-ended research or navigating an unfamiliar codebase.

## Orchestrator-worker systems

When a task splits into parts you cannot list in advance, an **orchestrator** agent plans the parts at run time and hands each to a **worker**: a separate model call or agent loop with its own fresh context. Workers report back; the orchestrator combines the results.

### Why separate contexts help

The main benefit is not "more intelligence". It is **context isolation** (lesson 19). A worker that reads 30 web pages about vendor C keeps those 60,000 tokens in its own context and returns a 500-token summary. The orchestrator's context grows by 500 tokens, not 60,000. Independent workers can also run in parallel, which cuts wall-clock time.

```anim
{
  "type": "graph",
  "title": "Orchestrator-worker fan-out with one failure",
  "nodes": [
    { "id": "user", "label": "User task", "col": 0, "row": 2 },
    { "id": "orch", "label": "Orchestrator", "col": 1, "row": 2 },
    { "id": "w1", "label": "Worker: vendor A", "col": 3, "row": 0 },
    { "id": "w2", "label": "Worker: vendor B", "col": 3, "row": 1 },
    { "id": "w3", "label": "Worker: vendor C", "col": 3, "row": 3 },
    { "id": "w4", "label": "Worker: vendor D", "col": 3, "row": 4 },
    { "id": "report", "label": "Report", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "user", "to": "orch" },
    { "from": "orch", "to": "w1", "label": "brief" },
    { "from": "orch", "to": "w2", "label": "brief" },
    { "from": "orch", "to": "w3", "label": "brief" },
    { "from": "orch", "to": "w4", "label": "brief" },
    { "from": "orch", "to": "report", "label": "synthesis" }
  ],
  "frames": [
    { "active": ["user", "orch"], "edges": [["user", "orch"]], "status": { "orch": "planning" }, "caption": "The orchestrator reads the task and plans four subtasks." },
    { "active": ["orch", "w1", "w2", "w3", "w4"], "edges": [["orch", "w1"], ["orch", "w2"], ["orch", "w3"], ["orch", "w4"]], "status": { "w1": "running", "w2": "running", "w3": "running", "w4": "running" }, "caption": "Four workers start in parallel, each with a brief and a budget." },
    { "active": ["w1", "w2", "w3", "w4"], "status": { "w1": "done", "w2": "done", "w3": "timeout", "w4": "done" }, "caption": "Three finish. Worker C times out at its step budget." },
    { "active": ["orch", "w3"], "edges": [["orch", "w3"]], "status": { "w1": "done", "w2": "done", "w3": "retry", "w4": "done" }, "caption": "The orchestrator retries worker C once with a narrower brief." },
    { "active": ["orch", "report"], "edges": [["orch", "report"]], "status": { "w3": "done", "report": "4 of 4" }, "caption": "All four summaries arrive and the orchestrator writes the report." }
  ]
}
```

Notice that the workers never talk to each other. Every message goes through the orchestrator, which keeps the design debuggable: you can read one trace per worker and one for the orchestrator.

### Writing a good brief

A worker knows only what its brief says. Vague briefs are the most common cause of duplicated or off-target work. A good brief has:

- **Goal:** "Find vendor C's current pricing tiers and their main feature limits."
- **Scope and boundaries:** "Only vendor C. Ignore reviews older than 12 months."
- **Output format:** "At most 300 words, a table of tiers, every claim with a source URL."
- **Budget:** "At most 6 tool calls and 40,000 tokens."
- **Tools:** only the ones this worker needs.

### Orchestration in code

Here the workers are stand-ins that sometimes fail. The orchestrator runs them in parallel with a timeout, retries each failure once, and returns partial results with a list of what is missing.

```python
import asyncio
import random

async def run_worker(brief: dict) -> dict:
    """Stand-in for a worker agent with its own fresh context and budget."""
    await asyncio.sleep(random.uniform(0.1, 0.3))      # pretend to work
    if random.random() < 0.2:                          # some workers fail
        raise RuntimeError("worker hit its step budget")
    return {"topic": brief["topic"], "summary": f"3 findings about {brief['topic']}"}

async def run_with_retry(brief: dict, timeout_s: float, attempts: int = 2) -> dict:
    for _ in range(attempts):
        try:
            return await asyncio.wait_for(run_worker(brief), timeout=timeout_s)
        except (RuntimeError, asyncio.TimeoutError) as exc:
            error = f"{type(exc).__name__}: {exc}"
    return {"topic": brief["topic"], "error": error}

async def orchestrate(topics: list[str]) -> dict:
    briefs = [{"topic": t, "goal": "pricing and features", "max_steps": 6,
               "output": "<= 300 words, cite sources"} for t in topics]
    results = await asyncio.gather(*(run_with_retry(b, timeout_s=1.0) for b in briefs))
    done = [r for r in results if "summary" in r]
    missing = [r["topic"] for r in results if "error" in r]
    return {"sections": [r["summary"] for r in done], "missing": missing}

random.seed(7)
print(asyncio.run(orchestrate(["vendor A", "vendor B", "vendor C", "vendor D"])))
# With this seed, A and C fail twice:
# {'sections': ['3 findings about vendor B', '3 findings about vendor D'],
#  'missing': ['vendor A', 'vendor C']}
```

In a real system the orchestrator is itself a model that writes the briefs and the synthesis, and each worker is an agent loop with the budgets from lesson 17. The control structure stays the same: parallel fan-out, a timeout per worker, bounded retries and an explicit list of gaps.

## Cost and failure risk

### Tokens multiply

Every worker re-reads its brief, its system prompt and its tool definitions, and runs its own loop. The orchestrator then reads all the summaries. So a multi-agent system usually spends more tokens than one agent doing the same task, often much more, because teams let each worker explore more widely. Anthropic's research system post reports roughly 15 times the tokens of a chat interaction, and notes that token usage explained most of the variance in performance on its browsing evaluation. More tokens bought better answers there, at a price.

Isolation can also save tokens, because a single agent that does everything in one context pays the quadratic history cost from lesson 17. The worked example below shows both effects.

### Reliability compounds

If each of 4 workers succeeds 90% of the time, all four succeed 0.9⁴ ≈ 66% of the time. Two design choices fix most of this:

- **Retry failures once,** perhaps with a narrower brief. A worker then succeeds with probability 1 − 0.1² = 0.99, and all four with 0.99⁴ ≈ 96%.
- **Accept partial results.** A report on 3 of 4 vendors, with a clear note that vendor C is missing, is usually more useful than no report.

### Coordination failures

Research on multi-agent failures, such as the taxonomy by Cemri and colleagues (2025), groups many problems under poor specification, misalignment between agents and weak verification. In practice that looks like:

- **Duplicated work:** two workers research the same thing because the briefs overlap.
- **Lost context in hand-offs:** a worker does not know a constraint the user gave the orchestrator.
- **Conflicting actions:** two workers edit the same file or record. Keep workers read-only or give each its own area; let only one component write.
- **Nobody checks:** the orchestrator trusts every summary. Add a verification step for claims that matter.

```anim
{
  "type": "bars",
  "title": "Input tokens for the same research task",
  "unit": "tokens",
  "frames": [
    { "bars": [{ "label": "single agent", "value": 624000 }], "caption": "One agent, 24 steps in one growing context: 624,000 tokens." },
    { "bars": [{ "label": "single agent", "value": 624000 }, { "label": "worker A", "value": 48000 }, { "label": "worker B", "value": 48000 }, { "label": "worker C", "value": 48000 }, { "label": "worker D", "value": 48000 }, { "label": "orchestrator", "value": 10000 }], "caption": "Four workers with 6 steps each in fresh contexts, plus the orchestrator." },
    { "bars": [{ "label": "single agent", "value": 624000 }, { "label": "multi-agent", "value": 202000 }], "highlight": ["multi-agent"], "caption": "For the same work, isolation cuts input tokens by about two thirds." },
    { "bars": [{ "label": "single agent", "value": 624000 }, { "label": "multi-agent", "value": 202000 }, { "label": "18-step workers", "value": 1450000 }], "highlight": ["18-step workers"], "caption": "Raise each worker to 18 steps and the total jumps to 1.45 million." }
  ]
}
```

Notice the last frame. Multi-agent systems often cost more in practice not because the structure is wasteful but because it makes broad exploration easy: tripling worker steps multiplies their tokens by about 7.5, because each worker's own history still grows quadratically. Budget the workers, not just the orchestrator.

## When not to use agents

Use a single call or a workflow, not an agent or a team of agents, when:

- **The steps are known in advance.** Extraction, classification, summarization and drafting pipelines are workflows.
- **You need predictable cost and latency.** A support reply with a 3-second target cannot wait for a variable number of steps.
- **The task is tightly coupled.** Editing one codebase in parallel invites conflicts; one agent with good tools often does better than several sharing state.
- **Volume is high and the value per request is low.** Agent token costs only pay off when each answer is worth it.
- **Errors are costly and hard to detect.** Every extra autonomous step is another chance to go wrong without a checkpoint.

Use agents, and possibly several, when the task is open-ended, breadth-first and valuable: research across many sources, investigation where each finding changes the next step, or independent subtasks that benefit from parallel exploration.

## Worked example

A product team wants a competitive report on 4 vendors: pricing, features and recent changes. Assumptions (all illustrative): each research step adds 2,000 tokens of search results to the context; the base prompt is 3,000 tokens; each model step takes about 8 s; each vendor needs about 6 steps; a hypothetical $3 per million input tokens. Output tokens are left out for simplicity.

**Option 1: one agent does everything.** 24 steps in one context. Using the formula from lesson 17, total input = 3,000 × 24 + 2,000 × (24 × 23 / 2) = 72,000 + 552,000 = 624,000 tokens, about $1.87. Latency: 24 × 8 s = 192 s. By the end, the context holds about 49,000 tokens of mixed vendor notes, and facts about vendor A sit deep in the middle.

**Option 2: orchestrator and 4 workers.**

- Each worker: 3,000 × 6 + 2,000 × (6 × 5 / 2) = 18,000 + 30,000 = 48,000 tokens. Four workers: 192,000.
- Orchestrator: a planning call plus a synthesis call that reads four 1,000-token summaries, about 10,000 tokens in total.
- Total: about 202,000 tokens, about $0.61.
- Latency: planning 8 s + workers in parallel 6 × 8 s = 48 s + synthesis about 10 s = about 66 s.

**Option 3: a workflow.** If the vendor list and the questions are always the same, you do not need an orchestrator. Code fans out 4 fixed research prompts in parallel, then one synthesis call. Cost and latency are close to option 2 but fixed, and each step can be tested. If the questions change per request, option 2's planning step earns its place.

**Step 4: reliability.** Say each worker finishes within budget 90% of the time. Without retries, all 4 succeed about 66% of the time. With one retry each, about 96%. With partial results allowed, the report always ships, with a note on any missing vendor.

**Step 5: decide.** Option 2 is about 3 times cheaper in tokens and about 3 times faster than option 1 for this task, because isolation avoids one giant context and parallelism cuts wall-clock time. If the team later raises worker budgets to 18 steps "for depth", worker cost becomes 3,000 × 18 + 2,000 × 153 = 360,000 tokens each, 1.44 million for four, and the saving reverses. The cap on worker steps is a product decision, not a detail.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Single call | Cheapest, fastest, easiest to test | Limited to what one prompt can do | The task fits in one prompt with retrieval |
| Workflow (chain, route, parallel) | Predictable cost, testable steps, clear traces | Cannot adapt the path at run time | Steps are known in advance |
| Single agent | Adapts to what it finds | Variable cost, quadratic context growth | Open-ended but sequential tasks |
| Orchestrator-workers | Context isolation, parallel speed | More tokens overall, coordination, partial failure | Broad tasks with independent subtasks |
| Evaluator-optimizer loop | Higher quality on clear criteria | Extra calls per round, may not converge | Output can be checked against a rubric |

Failure modes to plan for: compounding hand-off errors, overlapping briefs, lost constraints, conflicting writes, unchecked summaries, budget blow-ups when workers explore freely, and systems so complex that nobody can explain a bad output.

## Common mistakes

- **Starting with multiple agents:** complexity arrives before any evidence it helps. Start with a single call or a workflow and add autonomy when evals show a gain.
- **Agents that chat freely with each other:** traces become impossible to follow and costs unbounded. Route all messages through an orchestrator with budgets.
- **Vague worker briefs:** workers duplicate or miss work. Give each a goal, scope, output format, budget and tool list.
- **All-or-nothing results:** one failed worker sinks the whole task. Retry once, then ship partial results with the gaps listed.
- **Parallel writers on shared state:** two workers edit the same file. Keep workers read-only or partition what each may change.
- **Budgeting only the orchestrator:** workers explore freely and multiply the bill. Cap steps and tokens per worker too.

## In an interview

This comes up as "design a research assistant" or "would you use multiple agents for X?" Interviewers want to see restraint as much as design skill.

A strong answer covers:

- The workflow-versus-agent distinction: code-defined paths versus model-directed ones, and starting with the simplest structure.
- The main workflow patterns and which one fits the task.
- For orchestrator-workers: context isolation, briefs, parallel fan-out, per-worker budgets, retries and partial results.
- Cost and reliability with numbers: token multiplication and compounding success rates.
- When not to use agents.

Likely follow-ups:

- **"Why use multiple agents instead of one with more steps?"** Isolation keeps each context small and focused, and independent subtasks can run in parallel. The price is more total work, coordination and harder debugging.
- **"How do you stop two workers from doing the same thing?"** Write briefs with explicit, non-overlapping scopes, and have the orchestrator check plans for overlap before fanning out.
- **"Your multi-agent system is too expensive. What do you change first?"** Measure tokens per worker, cap worker steps, reduce the number of workers, and check whether a fixed workflow would do.

## Practice

1. A pipeline has 6 sequential model steps, each correct 97% of the time with independent errors. What is the chance the whole pipeline is correct? What if a code gate after step 3 catches and fixes all errors from steps 1 to 3?

> [!TIP]
> **Answer:** 0.97⁶ ≈ 0.833, so about 83%. If the gate fixes all errors from the first three steps, only steps 4 to 6 can fail: 0.97³ ≈ 0.913, about 91%. Gates help most when they are cheap, reliable code checks.

2. Classify each as a workflow or an agent task, and name the pattern: (a) translate support articles and check them against a glossary; (b) find why a nightly job fails only on Tuesdays; (c) send each incoming email to sales, support or billing.

> [!TIP]
> **Answer:** (a) Workflow: evaluator-optimizer, or a chain with a glossary check gate. (b) Agent: the steps depend on what each finding shows. (c) Workflow: routing.

3. An orchestrator fans out to 5 workers, each succeeding 85% of the time. What is the chance all 5 succeed with no retries, and with one retry each?

> [!TIP]
> **Answer:** No retries: 0.85⁵ ≈ 0.44. With one retry, each worker fails only if both attempts fail: 1 − 0.15² = 0.9775, and 0.9775⁵ ≈ 0.89. Partial results raise the chance of a useful report further.

## Recap

- Workflows follow code-defined paths; agents let the model direct the path. Start with the simplest structure that works.
- The core workflow patterns are chaining, routing, parallelization (sectioning and voting), orchestrator-workers and evaluator-optimizer.
- Gates, which are code checks between steps, are where workflows get their reliability.
- Orchestrator-workers gives context isolation and parallel speed; workers need clear briefs, budgets and tool lists.
- Tokens multiply and success rates compound: retry failed workers once and accept partial results.
- Keep workers from talking to each other or writing shared state; route everything through the orchestrator.
- Do not use agents when steps are known, latency must be predictable, or value per request is low.

## Further reading

- [Building effective agents (Anthropic Engineering)](https://www.anthropic.com/research/building-effective-agents): the workflow-versus-agent distinction and the five workflow patterns, with advice to start simple.
- [How we built our multi-agent research system (Anthropic Engineering)](https://www.anthropic.com/research/multi-agent-research-system): a first-party account of an orchestrator-worker system, its token costs and lessons on briefs and evaluation.
- [Why Do Multi-Agent LLM Systems Fail? (Cemri et al., 2025)](https://arxiv.org/abs/2503.13657): a taxonomy of failure modes observed in multi-agent systems.
- [AutoGen (Wu et al., 2023)](https://arxiv.org/abs/2308.08155): a framework paper on agents that converse to solve tasks, useful for seeing the design space.
