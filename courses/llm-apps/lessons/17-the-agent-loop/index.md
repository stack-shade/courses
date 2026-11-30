---
title: "The agent loop"
slug: "17-the-agent-loop"
number: 17
module: "tools-and-agents"
summary: "Observe, decide, act, repeat: how an agent loop works, and the stop conditions, budgets and loop detection that keep it from running away."
objectives:
  - "Implement a basic agent loop around tool calls"
  - "Set stop conditions, step, token and time budgets"
  - "Recognise loops, drift, error spirals and false success, and detect them in code"
prerequisites: ["16-tool-calling"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "ReAct: Synergizing Reasoning and Acting in Language Models (Yao et al., 2022)"
    url: "https://arxiv.org/abs/2210.03629"
  - title: "Building effective agents (Anthropic Engineering)"
    url: "https://www.anthropic.com/research/building-effective-agents"
  - title: "Reflexion: Language Agents with Verbal Reinforcement Learning (Shinn et al., 2023)"
    url: "https://arxiv.org/abs/2303.11366"
  - title: "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering (Yang et al., 2024)"
    url: "https://arxiv.org/abs/2405.15793"
---

## Why this matters

In lesson 16 the model made one or two tool calls and answered. Many tasks need more. "Find out why invoice INV-88 failed and draft a reply to the customer" might take five lookups, and the model cannot know in advance which five. So you let it keep going: call a tool, read the result, decide what next, until it is done. That loop is an **agent**.

Loops have a cost curve that surprises people. Every step resends the whole history, and every step adds to it. Assume (illustrative) that the first step sends 2,000 input tokens and each step adds 1,500 tokens of tool call and result. Step *n* then sends 2,000 + 1,500 × (*n* − 1) tokens, and the total over *N* steps is 2,000*N* + 1,500 × *N*(*N* − 1)/2.

| Steps | Total input tokens | Cost at a hypothetical $3 per million |
|---|---|---|
| 8 | 58,000 | $0.17 |
| 20 | 325,000 | $0.98 |
| 50 | 1,937,500 | $5.81 |

Going from 8 steps to 50 is 6.25 times more steps but 33 times more tokens, because the cost grows with the square of the step count. An agent stuck repeating the same search will happily walk up that curve until something stops it. If nothing does, a bug turns into a bill, and the user waits minutes for nothing.

This lesson builds the loop and, more importantly, the code around it: stop conditions, budgets and loop detection.

## Mental model

An agent is a model inside a `while` loop, with a supervisor holding the stopwatch and the wallet. The model decides the next action. The supervisor, which is your code, decides whether another step is allowed.

```mermaid
flowchart LR
    T[Task] --> D["Model decides next step"]
    D -->|"tool call"| B{"Budget left and no loop?"}
    B -->|yes| A["App runs the tool"]
    A -->|observation| D
    B -->|no| S["Stop and report"]
    D -->|"final answer"| F[Done]
```

Notice the two exits. One is chosen by the model (a final answer). The other is chosen by your code (a budget or a detected loop). An agent without the second exit trusts the model to always know when to stop, and it will not always know.

Keep three roles separate in your head:

1. **The policy** is the model: given the history, pick the next action.
2. **The environment** is your tools and the systems behind them: they return observations.
3. **The harness** is your loop code: it carries messages, enforces budgets, detects loops, logs every step and decides when to stop.

Most of the engineering lives in the harness.

## From ReAct to native tool calls

### The ReAct pattern

The ReAct paper by Yao and colleagues (2022) gave this loop its best-known name. ReAct stands for reasoning plus acting. The model writes interleaved text:

```text
Thought: I need the invoice status first.
Action: get_invoice[INV-88]
Observation: status=failed, attempts=2
Thought: Two failed attempts. I should check why the payment failed.
Action: get_payment_attempts[INV-88]
Observation: attempt 1 card_declined, attempt 2 card_declined
Thought: Declined twice. I can answer now.
Action: finish[The card was declined twice...]
```

The harness parsed each `Action`, ran it, and pasted the `Observation` back. The paper evaluated this on question answering, fact checking and two interactive environments (a text-based household game and a simulated web shop). It reported that interleaving reasoning with actions beat both reasoning-only and acting-only prompting on several of those tasks. The reasoning helps the model plan and recover; the actions ground it in real data instead of memory.

### The same loop with native tool calls

Today most model APIs return tool calls as structured data (lesson 16), so you no longer parse `Action:` lines out of text. The loop is the same idea:

- **Observe:** the history, including the latest tool results.
- **Decide:** one model call that returns tool calls or a final answer. Many models also produce reasoning text or hidden reasoning before the call.
- **Act:** the harness validates and runs the calls.
- **Repeat** until a stop condition fires.

```mermaid
sequenceDiagram
    participant H as Harness
    participant M as Model
    participant T as Tools
    H->>M: task + tools
    M-->>H: call get_invoice
    H->>T: get_invoice INV-88
    T-->>H: failed, 2 attempts
    H->>M: history + result
    M-->>H: call get_payment_attempts
    H->>T: get_payment_attempts
    T-->>H: card_declined x2
    H->>M: history + result
    M-->>H: final answer
```

Notice that the harness is in the middle of every exchange. The model never talks to a tool directly, so every step is a chance to check a budget, log the call, or stop.

## Stop conditions and budgets

A **stop condition** is any rule that ends the loop. A **budget** is a stop condition with a counter. You need several, because each one catches a different failure.

| Stop condition | Typical setting (illustrative) | What it catches |
|---|---|---|
| Final answer | Model returns text, not a tool call | Normal success |
| Step budget | 8 to 20 model calls | Wandering, slow progress |
| Token or cost budget | 50,000 tokens or $0.50 per task | Large results, long histories |
| Wall-clock budget | 60 to 300 s | Slow tools, long chains |
| Repeated call limit | Same tool and arguments at most 2 times | Exact loops |
| Consecutive error limit | 3 tool errors in a row | Error spirals |
| Human checkpoint | Before any write above a threshold | Risky actions |
| User cancel | Any time | The user changed their mind |

It helps to treat a run as a small state machine. Every run ends in exactly one named state, which makes the outcome easy to log, count and alert on.

```mermaid
stateDiagram-v2
    [*] --> Running
    Running --> Running: tool step within budget
    Running --> AwaitingApproval: risky write requested
    AwaitingApproval --> Running: user approves
    AwaitingApproval --> Cancelled: user declines
    Running --> Done: final answer
    Running --> StoppedBudget: step, token or time cap
    Running --> StoppedLoop: repeat or error limit
    Done --> [*]
    StoppedBudget --> [*]
    StoppedLoop --> [*]
    Cancelled --> [*]
```

Notice that only one path ends in `Done`, and the model controls it. Every other terminal state is chosen by the harness or the user.

Pick the numbers from data. Run your eval set (lesson 9) with generous budgets, look at the distribution of steps and tokens on **successful** runs, and set each budget a little above, for example the 95th percentile plus 20%. If 95% of successful runs finish in 6 steps, a 20-step cap only lets failures run longer.

### What happens when a budget runs out

Stopping is not the same as failing silently. When the harness stops the loop, it should:

1. Return a clear status: "stopped: token budget", not an empty string.
2. Return what was learned so far. You can make one last model call with tools disabled: "Summarize what you found and what is still unknown."
3. Log the full trace so you can see why the run was expensive.
4. Optionally offer the user a choice: "This needs more steps. Continue?"

### The harness in code

Here is a provider-neutral loop with five budgets. The fake model is scripted to repeat the same search forever, so you can watch loop detection fire.

```python
import json
import time
from dataclasses import dataclass

@dataclass
class Budget:
    max_steps: int = 8
    max_tokens: int = 40_000
    max_seconds: float = 60.0
    max_repeats: int = 2          # same tool with the same arguments
    max_errors_in_a_row: int = 3

def run_agent(task, call_model, tools, budget=None):
    budget = budget or Budget()
    messages = [{"role": "user", "content": task}]
    tokens, errors, seen = 0, 0, {}
    start = time.monotonic()
    for step in range(1, budget.max_steps + 1):
        if time.monotonic() - start > budget.max_seconds:
            return "stopped: time budget", step
        reply, used = call_model(messages, list(tools))
        tokens += used
        if tokens > budget.max_tokens:
            return "stopped: token budget", step
        if "tool_calls" not in reply:
            return reply["text"], step                    # normal finish
        messages.append({"role": "assistant", "tool_calls": reply["tool_calls"]})
        for call in reply["tool_calls"]:
            key = (call["name"], call["arguments"])
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > budget.max_repeats:
                return f"stopped: loop on {call['name']}", step
            try:
                result = tools[call["name"]](**json.loads(call["arguments"]))
                errors = 0
            except Exception as exc:                       # becomes a tool result
                result, errors = {"error": str(exc)}, errors + 1
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(result)})
        if errors >= budget.max_errors_in_a_row:
            return "stopped: repeated tool errors", step
    return "stopped: step budget", budget.max_steps

def stuck_model(messages, tools):
    """Fake model that searches for the same thing every step."""
    n = sum(1 for m in messages if m["role"] == "assistant")
    call = {"id": f"call_{n}", "name": "search", "arguments": '{"q": "refund policy"}'}
    return {"tool_calls": [call]}, 1_500

def search(q):
    return {"hits": []}

print(run_agent("Find the refund policy", stuck_model, {"search": search}))
# ('stopped: loop on search', 3)
```

A production harness adds the checks from lesson 16 (validation, authorization, confirmation on writes), a cost counter in money, and a trace record per step. Note that the repeat key compares the raw argument string, so `{"q":"x"}` and `{"q": "x"}` count as different. Normalize by parsing and re-serializing with sorted keys.

Watch the counters fill up on a run that gets stuck:

```anim
{
  "type": "table",
  "title": "Budget counters on a stuck run",
  "columns": ["step", "action", "tokens", "repeats", "status"],
  "frames": [
    { "rows": [["1", "search refund policy", "1,500", "1", "ok"]], "caption": "Step 1: the model searches. One call, no hits." },
    { "rows": [["1", "search refund policy", "1,500", "1", "ok"], ["2", "search refund policy", "3,000", "2", "warn"]], "highlight": [[1, 3]], "caption": "Step 2: the same call again. The repeat counter reaches the limit of 2." },
    { "rows": [["1", "search refund policy", "1,500", "1", "ok"], ["2", "search refund policy", "3,000", "2", "warn"], ["3", "search refund policy", "4,500", "3", "stop"]], "highlightRows": [2], "caption": "Step 3: a third identical call. The harness stops with 'loop on search'." },
    { "rows": [["1", "search refund policy", "1,500", "1", "ok"], ["2", "search refund policy", "3,000", "2", "warn"], ["3", "search refund policy", "4,500", "3", "stop"], ["-", "budget left", "35,500", "-", "saved"]], "highlightRows": [3], "caption": "Without loop detection it would burn all 40,000 tokens and 8 steps." }
  ]
}
```

Notice that the token and step budgets were never close to running out. Loop detection caught the problem at step 3; the step cap alone would have let it run to step 8.

## How agents fail

### Loops

Exact repeats are the easy case. Harder ones:

- **Near repeats:** `search("refund policy")`, then `search("refund policies")`, then `search("policy for refunds")`. Each is new, none helps. Detect "no progress": the last *k* observations added no new facts, for example the same empty result 3 times.
- **Oscillation:** A, B, A, B. Open file X, open file Y, open file X. Track a short window of recent (tool, arguments) pairs and stop when a cycle repeats.
- **Retry storms:** a tool keeps failing and the model keeps retrying. The consecutive error limit catches this.

A useful middle ground is a **nudge** before a stop. On the first repeat, do not run the tool; return a tool result such as "You already ran this exact search at step 2 and got no hits. Try a different approach or answer with what you have." Models often change course after a nudge like this. On the next repeat, stop.

```anim
{
  "type": "graph",
  "title": "The agent loop with a supervisor",
  "nodes": [
    { "id": "task", "label": "Task", "col": 0, "row": 1 },
    { "id": "model", "label": "Model decides", "col": 1, "row": 1 },
    { "id": "check", "label": "Harness checks", "col": 2, "row": 1 },
    { "id": "tool", "label": "Tool runs", "col": 3, "row": 0 },
    { "id": "stop", "label": "Stop + report", "col": 3, "row": 2 },
    { "id": "done", "label": "Final answer", "col": 2, "row": 3 }
  ],
  "edges": [
    { "from": "task", "to": "model" },
    { "from": "model", "to": "check", "label": "tool call" },
    { "from": "check", "to": "tool", "label": "allowed" },
    { "from": "tool", "to": "model", "label": "observation" },
    { "from": "check", "to": "stop", "label": "budget or loop" },
    { "from": "model", "to": "done", "label": "text" }
  ],
  "frames": [
    { "active": ["task", "model"], "edges": [["task", "model"]], "status": { "check": "step 0/8" }, "caption": "The task enters the loop. No steps used yet." },
    { "active": ["model", "check", "tool"], "edges": [["model", "check"], ["check", "tool"]], "status": { "check": "step 1/8" }, "caption": "The model asks for a tool. The harness allows it." },
    { "active": ["tool", "model"], "edges": [["tool", "model"]], "status": { "check": "step 1/8" }, "caption": "The observation goes back to the model." },
    { "active": ["model", "check", "tool"], "edges": [["model", "check"], ["check", "tool"]], "status": { "check": "step 2/8", "tool": "repeat 2" }, "caption": "Step 2 repeats the same call. The harness notes it." },
    { "active": ["check", "stop"], "edges": [["model", "check"], ["check", "stop"]], "status": { "check": "step 3/8", "stop": "loop" }, "caption": "A third repeat: the harness takes the stop exit." },
    { "active": ["model", "done"], "edges": [["model", "done"]], "muted": ["stop"], "status": { "done": "ok" }, "caption": "On a healthy run the model exits by answering in text." }
  ]
}
```

Notice that the stop exit belongs to the harness, not the model. The model only ever reaches "Final answer" by choosing to; it reaches "Stop" because your code decided.

### Drift

**Drift** is when the agent slowly works on something other than the task. Asked to fix one failing test, it starts refactoring the module. Causes include a long history in which the original task is far back, and tool results that suggest interesting side quests. Defences: restate the task and the done criteria in the system prompt every step, keep the history short (lesson 19), and give the agent a clear "definition of done".

### Compounding errors

If each step is right 95% of the time and errors are independent, a 10-step task is fully right only 0.95¹⁰ ≈ 60% of the time. At 99% per step it is about 90%. This is a rough model, because agents can sometimes notice and fix earlier mistakes, but the direction is real: more steps means more chances to go wrong. Shorter loops, better tools that do more per call, and checks that verify intermediate results all help.

### False success

The agent says "Done, all tests pass" when it never ran the tests. The model's final message is a claim, not evidence. For tasks with a checkable outcome, have the harness verify it: run the tests, re-read the record, or check the file exists. Reflexion (Shinn and colleagues, 2023) is one research example of feeding such verification signals back so the agent can try again.

## Worked example

An internal billing assistant must answer: "Why did invoice INV-88 fail, and draft a reply to the customer." Assumptions (all illustrative): a mid-size model at a hypothetical $3 per million input tokens and $15 per million output tokens, about 80 output tokens per step, and four read-only tools: `get_invoice`, `get_payment_attempts`, `search_docs` and `get_customer`.

**Step 1: set budgets from data.** On 200 eval tasks with generous limits, successful runs used a median of 4 steps and a 95th percentile of 7 steps and 30,000 input tokens. You set: 10 steps, 50,000 input tokens, 120 s, 2 identical calls, 3 errors in a row.

**Step 2: run it, with loop detection.**

| Step | Model action | Input tokens | Cumulative | Note |
|---|---|---|---|---|
| 1 | `get_invoice(INV-88)` | 2,500 | 2,500 | status failed, 2 attempts |
| 2 | `get_payment_attempts(INV-88)` | 3,000 | 5,500 | card declined twice |
| 3 | `search_docs("card declined retry")` | 3,600 | 9,100 | returns 2 docs |
| 4 | `search_docs("card declined retry")` | 4,500 | 13,600 | exact repeat: harness nudges, does not run |
| 5 | `get_customer(C-311)` | 4,700 | 18,300 | gets name and email |
| 6 | Final answer and draft reply | 5,200 | 23,500 | done |

Cost: 23,500 × $3/1M + 6 × 80 × $15/1M = $0.0705 + $0.0072 ≈ $0.08.

**Step 3: compare with no loop detection.** Suppose instead the model kept repeating the search from step 4 to the step cap. Steps 5 to 10 would send about 4,700, 4,900, 5,100, 5,300, 5,500 and 5,700 tokens, which is 31,200 more. Total: 2,500 + 3,000 + 3,600 + 4,500 + 31,200 = 44,800 input tokens and 800 output tokens, about $0.15. That is nearly twice the cost, and the run ends with "stopped: step budget" and no answer.

**Step 4: handle the stop well.** When a budget fires, the harness makes one final call with tools disabled: "Summarize what you found about INV-88 and what is missing." The user gets "The card was declined twice; I could not find the retry policy" instead of an error.

**Step 5: watch the numbers in production.** Track steps per task, tokens per task, the share of runs ending in each stop reason, and the success rate from spot checks. If "stopped: loop" rises from 1% to 6% after a prompt change, the change made the agent worse even if average cost looks similar.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Tight step budget | Bounded cost and latency | Cuts off hard but valid tasks | Most tasks are short and you have eval data |
| Loose step budget | Solves long tasks | Failures run long and cost more | Tasks vary a lot and users accept waiting |
| Token or money budget | Caps the real cost directly | Needs token counting per step | Always, as the backstop |
| Hard stop on repeat | Simple, predictable | Can end runs that would recover | Tools are cheap and deterministic |
| Nudge, then stop | Agent often recovers | One wasted step, more harness code | Repeats are usually confusion, not bugs |
| Ask the user to extend | User decides on long tasks | Interrupts the flow | Interactive tools where the user is present |
| Harness verifies "done" | Catches false success | Needs a checkable outcome | Code, data updates, anything testable |

Failure modes to plan for: exact and near loops, oscillation, error spirals, drift away from the task, compounding errors over many steps, false claims of success, and silent stops that return nothing. Each needs either a counter in the harness or a check on the outcome.

## Common mistakes

- **No step cap:** a confused agent runs until the context window fills, which can cost many times a normal run. Always cap steps, tokens and time.
- **Only a step cap:** ten steps with 20,000-token tool results is 200,000 tokens. Add a token or money budget too.
- **Budgets picked by feel:** a cap of 50 when successful runs need 6 only lets failures run longer. Set caps from the distribution on your eval set.
- **Stopping with nothing:** the user sees an error after a minute of waiting. Return a status and a summary of what was found.
- **Trusting "I'm done":** the agent claims success it did not achieve. Verify checkable outcomes in the harness.
- **Comparing raw argument strings for loops:** whitespace changes hide repeats. Normalize arguments before comparing, and also track "no new information".

## In an interview

Agent questions often start as "design an assistant that can do multi-step task X" and quickly become "what stops it from running forever or doing something wrong?"

A strong answer covers:

- The loop: the model decides, the harness executes, observations go back, repeat. Mention ReAct as the origin of the pattern.
- Several stop conditions: final answer, step, token or money, and time budgets, repeat and error limits, and human checkpoints.
- How you pick budget values: from the distribution of successful runs on an eval set.
- Failure modes: loops, drift, compounding errors and false success, with a detection for each.
- What the user sees when the agent stops early.

Likely follow-ups:

- **"Why is a long agent run so expensive?"** Each step resends the growing history, so total tokens grow roughly with the square of the step count.
- **"How do you detect a loop that is not an exact repeat?"** Track whether recent observations added new information, and look for cycles in a short window of recent calls.
- **"When should you not use an agent loop at all?"** When the steps are known in advance. A fixed workflow is cheaper and easier to test (lesson 20).

## Practice

1. Using the illustrative model above (2,000 tokens on step 1, plus 1,500 per step), how many input tokens does a 12-step run use? What is it at a hypothetical $3 per million?

> [!TIP]
> **Answer:** 2,000 × 12 + 1,500 × 12 × 11 / 2 = 24,000 + 99,000 = 123,000 tokens. At $3 per million that is about $0.37.

2. An agent has a 10-step cap and no other budget. Its tools return about 15,000 tokens each. Estimate the worst-case input tokens and say which budget is missing.

> [!TIP]
> **Answer:** History grows by about 15,000 tokens a step, so step *n* sends roughly 15,000 × (*n* − 1) plus the prompt. Over 10 steps that is about 15,000 × 45 = 675,000 tokens, plus the base prompt each step. A token or money budget is missing, and the tools should return smaller results.

3. The agent calls `read_file("a.py")`, `read_file("b.py")`, `read_file("a.py")`, `read_file("b.py")`. Would an "identical call at most 2 times" rule catch this by step 4? What would?

> [!TIP]
> **Answer:** No. Each call appears exactly twice, which is within the limit. A cycle detector over the last few calls (A, B, A, B) or a "no new information" check would catch it, since the third and fourth reads return content the agent already has.

## Recap

- An agent is a model in a loop: decide, act through tools, observe, repeat.
- ReAct named the pattern of interleaving reasoning with actions; native tool calls implement the same loop without parsing text.
- The harness, not the model, owns the second exit: step, token, money and time budgets, repeat and error limits, and human checkpoints.
- Set budgets from the distribution of successful runs on an eval set, not by feel.
- Cost grows roughly with the square of the step count, because each step resends the history.
- Watch for loops, oscillation, drift, compounding errors and false success. Detect them in code and verify checkable outcomes.
- When the loop stops early, return a status and a summary, and log the trace.

## Further reading

- [ReAct (Yao et al., 2022)](https://arxiv.org/abs/2210.03629): the paper that introduced interleaved reasoning and acting, with traces worth reading.
- [Building effective agents (Anthropic Engineering)](https://www.anthropic.com/research/building-effective-agents): when to use an agent loop at all, and advice on stopping conditions and tool design.
- [Reflexion (Shinn et al., 2023)](https://arxiv.org/abs/2303.11366): agents that reflect on failure signals and retry, a research take on recovering from mistakes.
- [SWE-agent (Yang et al., 2024)](https://arxiv.org/abs/2405.15793): shows how the design of the tool interface changes how well an agent loop performs on coding tasks.
