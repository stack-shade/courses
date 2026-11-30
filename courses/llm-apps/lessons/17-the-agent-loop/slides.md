---
title: "The agent loop"
subtitle: "Module 4: Tools and agents"
---

<!-- layout: title -->
# The agent loop
Observe, decide, act, repeat, and know when to stop.

???
Last lesson the model made one tool call and answered. Now we let it keep going. The loop itself is short; the real work is the code that decides when it must stop.

---

<!-- layout: numbers -->
# Agent cost grows with the square of the steps
- **8 steps**: 58,000 input tokens, about $0.17
- **20 steps**: 325,000 tokens, about $0.98
- **50 steps**: 1.94 million tokens, about $5.81
- **6.25×** the steps, **33×** the tokens

???
These are illustrative numbers at a hypothetical three dollars per million input tokens. Every step resends the history and adds to it, so cost grows with the square of the step count. A stuck agent walks up this curve until something stops it.

---

<!-- layout: diagram -->
# A model in a loop, with a supervisor
```mermaid
flowchart LR
    T[Task] --> D["Model decides"]
    D -->|"tool call"| B{"Budget left?"}
    B -->|yes| A["Run tool"]
    A -->|observation| D
    B -->|no| S["Stop and report"]
    D -->|"final answer"| F[Done]
```
Two exits: the model's answer, and your code's stop.

???
The model picks the next action. Your harness checks budgets and loops before running anything. An agent with only the model's exit trusts the model to always know when to stop, and it will not.

---

<!-- layout: bullets -->
# Three roles
- **Policy**: the model picks the next action
- **Environment**: tools and the systems behind them
- **Harness**: your loop code, budgets, logs and stops
- Most of the engineering lives in the harness

???
Keep these roles separate. The model is the policy, the tools are the environment, and your code is the harness. When something goes wrong in production, the fix is usually in the harness.

---

<!-- layout: code -->
# ReAct: reasoning interleaved with actions
```text
Thought: I need the invoice status first.
Action: get_invoice[INV-88]
Observation: status=failed, attempts=2
Thought: Check why the payment failed.
Action: get_payment_attempts[INV-88]
Observation: card_declined twice
Action: finish[The card was declined twice...]
```

???
Yao and colleagues named this pattern ReAct in 2022. The model writes a thought, an action, and the harness pastes back an observation. Today native tool calls replace the text parsing, but the loop is the same.

---

<!-- layout: section -->
# Stop conditions and budgets
Several counters, each catching a different failure.

???
A stop condition is any rule that ends the loop. A budget is a stop condition with a counter. You need several, because each one catches something the others miss.

---

<!-- layout: bullets -->
# The stop conditions you need
- **Final answer** from the model
- **Step**, **token or money**, and **time** budgets
- **Repeat limit**: same call at most 2 times
- **Error limit**: 3 tool errors in a row
- **Human checkpoint** before risky writes

???
The final answer is the happy path. The budgets bound cost and latency. Repeat and error limits catch loops and spirals early. Human checkpoints protect the actions that matter most.

---

<!-- layout: anim -->
# Watch the counters on a stuck run
```anim
{
  "type": "table",
  "title": "Budget counters on a stuck run",
  "columns": ["step", "action", "tokens", "repeats", "status"],
  "frames": [
    { "rows": [["1", "search refund", "1,500", "1", "ok"]], "caption": "Step 1: one search, no hits." },
    { "rows": [["1", "search refund", "1,500", "1", "ok"], ["2", "search refund", "3,000", "2", "warn"]], "highlight": [[1, 3]], "caption": "Step 2: the same call. The repeat counter hits its limit." },
    { "rows": [["1", "search refund", "1,500", "1", "ok"], ["2", "search refund", "3,000", "2", "warn"], ["3", "search refund", "4,500", "3", "stop"]], "highlightRows": [2], "caption": "Step 3: a third repeat. The harness stops the run." }
  ]
}
```

???
Step one searches and finds nothing. Step two makes the identical call, so the repeat counter reaches two. Step three would be a third repeat, and the harness stops with loop on search. The step and token budgets were nowhere near empty, so they alone would have let this run to step eight.

---

<!-- layout: statement -->
# Set budgets from successful runs, not by feel
If 95% of successes finish in 6 steps, a cap of 50 only lets failures run longer.

???
Run your eval set with generous limits. Look at steps and tokens on the runs that succeeded. Set each cap a little above the ninety-fifth percentile.

---

<!-- layout: section -->
# How agents fail
Loops, drift, compounding errors and false success.

???
Now the failure modes. Each one needs either a counter in the harness or a check on the outcome.

---

<!-- layout: anim -->
# The supervisor owns the stop exit
```anim
{
  "type": "graph",
  "title": "The agent loop with a supervisor",
  "nodes": [
    { "id": "task", "label": "Task", "col": 0, "row": 1 },
    { "id": "model", "label": "Model decides", "col": 1, "row": 1 },
    { "id": "check", "label": "Harness checks", "col": 2, "row": 1 },
    { "id": "tool", "label": "Tool runs", "col": 3, "row": 0 },
    { "id": "stop", "label": "Stop + report", "col": 3, "row": 2 }
  ],
  "edges": [
    { "from": "task", "to": "model" },
    { "from": "model", "to": "check", "label": "tool call" },
    { "from": "check", "to": "tool", "label": "allowed" },
    { "from": "tool", "to": "model", "label": "observation" },
    { "from": "check", "to": "stop", "label": "loop" }
  ],
  "frames": [
    { "active": ["task", "model"], "edges": [["task", "model"]], "status": { "check": "step 0/8" }, "caption": "The task enters the loop." },
    { "active": ["model", "check", "tool"], "edges": [["model", "check"], ["check", "tool"]], "status": { "check": "step 1/8" }, "caption": "The model asks for a tool; the harness allows it." },
    { "active": ["tool", "model"], "edges": [["tool", "model"]], "status": { "check": "step 1/8" }, "caption": "The observation goes back to the model." },
    { "active": ["model", "check", "tool"], "edges": [["model", "check"], ["check", "tool"]], "status": { "check": "step 2/8", "tool": "repeat 2" }, "caption": "Step 2 repeats the same call." },
    { "active": ["check", "stop"], "edges": [["check", "stop"]], "status": { "check": "step 3/8", "stop": "loop" }, "caption": "A third repeat: the harness takes the stop exit." }
  ]
}
```

???
The task goes to the model, the model asks for a tool, the harness allows it and the observation comes back. On step two the same call repeats and the harness notes it. On step three the harness, not the model, chooses the stop exit.

---

<!-- layout: compare -->
# Easy loops versus hard loops
## Easy to catch
- Exact repeat of tool and arguments
- Same tool error three times
- Counter in the harness
## Harder to catch
- Near repeats: reworded searches
- Oscillation: A, B, A, B
- Needs "no new information" checks

???
Exact repeats are a dictionary lookup, after you normalize the arguments. Near repeats and cycles need more: track whether recent observations added anything new, and look for cycles in a short window. A nudge before the stop often lets the model recover.

---

<!-- layout: numbers -->
# Compounding errors
- **95%** right per step, 10 steps: about **60%** right overall
- **99%** right per step, 10 steps: about **90%**
- Fewer, better steps beat more steps

???
This is a rough model that assumes independent errors. Agents can sometimes fix earlier mistakes, but the direction holds. More steps means more chances to go wrong, so give tools more power per call and verify intermediate results.

---

<!-- layout: bullets -->
# Drift and false success
- **Drift**: fixing one test turns into a refactor
- Restate the task and done criteria every step
- **False success**: "all tests pass" without running them
- The harness verifies checkable outcomes itself

???
Drift happens when the original task is far back in a long history. Keep the task visible and the history short. And treat the model's final message as a claim. If you can check it, check it in code.

---

<!-- layout: numbers -->
# Worked example: invoice INV-88
- **6 steps**, **23,500** input tokens, about **$0.08**
- **1 nudge** stopped a repeated search at step 4
- **44,800 tokens**, about **$0.15**, without loop detection
- And the stuck run ends with **no answer**

???
With loop detection the billing agent answered in six steps for about eight cents, at hypothetical prices. Without it, the repeated search would run to the ten-step cap, cost nearly twice as much, and return nothing useful.

---

<!-- layout: quiz -->
# An agent calls read A, read B, read A, read B. What catches it?
- An "identical call at most 2 times" rule
- A cycle or "no new information" check (correct)
- A larger step budget
- A lower temperature

???
Each call appears only twice, so a simple repeat limit lets it through. A cycle detector over recent calls, or a check that recent observations added nothing new, catches it.

---

<!-- layout: recap -->
# Recap
- An agent is a model in a loop: decide, act, observe
- The **harness** owns budgets, loop detection and the stop exit
- Budgets come from the distribution of successful runs
- Cost grows with the **square** of the step count
- Detect loops, drift, error spirals and false success
- Stop with a status and a summary, and log the trace

???
That is the agent loop. Next lesson we look at the Model Context Protocol, a standard way to plug tools and data into any host that runs a loop like this one.
