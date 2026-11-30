---
title: "Reasoning and task decomposition"
slug: "08-reasoning-and-decomposition"
number: 8
module: "prompting-and-evals"
summary: "When step-by-step reasoning pays for itself, how reasoning models change the cost and latency maths, and how to split work into chains and routes."
objectives:
  - "Decide when step-by-step reasoning helps, and price it in tokens and seconds"
  - "Split a task into a chain of smaller prompts with checks between steps"
  - "Route requests to the right prompt or model, and estimate what routing saves"
prerequisites: ["06-prompt-design-fundamentals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models (Wei et al., 2022)"
    url: "https://arxiv.org/abs/2201.11903"
  - title: "Large Language Models are Zero-Shot Reasoners (Kojima et al., 2022)"
    url: "https://arxiv.org/abs/2205.11916"
  - title: "Self-Consistency Improves Chain of Thought Reasoning in Language Models (Wang et al., 2022)"
    url: "https://arxiv.org/abs/2203.11171"
  - title: "Building effective agents (Anthropic)"
    url: "https://www.anthropic.com/research/building-effective-agents"
  - title: "Prompt engineering overview (Anthropic docs)"
    url: "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview"
  - title: "Reasoning models guide (OpenAI docs)"
    url: "https://developers.openai.com/api/docs/guides/reasoning"
---

## Why this matters

Your support inbox gets about 20,000 tickets a day (illustrative). A triage prompt on a small, fast model reads each ticket and returns one category: billing, bug, account, feature_request or other. It reads about 600 input tokens and writes about 30 output tokens. At hypothetical prices of $0.50 per million input tokens and $2.00 per million output tokens, one ticket costs:

```text
600 × $0.50 / 1M + 30 × $2.00 / 1M = $0.00030 + $0.00006 = $0.00036
20,000 tickets × $0.00036 = $7.20 per day
```

Accuracy on your eval set is fine for simple tickets. It drops on tickets like "I was charged twice after the export crashed and lost my board". Is that billing or bug? Should it be urgent? The model answers instantly and is often wrong.

Someone suggests switching every ticket to a frontier reasoning model. Say it writes about 2,000 reasoning tokens plus a 50-token answer (illustrative). At hypothetical frontier prices of $5 per million input and $25 per million output:

```text
600 × $5 / 1M + 2,050 × $25 / 1M = $0.003 + $0.05125 = $0.05425 per ticket
20,000 × $0.05425 = $1,085 per day
```

That is about 150 times the cost. If the model writes 100 tokens per second (illustrative), each ticket also waits about 20 seconds instead of under one. Most tickets did not need it.

This lesson is about spending thinking where it pays: asking the model to reason, using reasoning models, splitting work into steps, and sending each request down the right path.

## Mental model

Treat the model like a capable colleague with no scratch paper. If you ask a hard question and demand a one-word answer, they guess. Give them paper and they do better on multi-step problems, but they take longer and you pay for the paper. Split a big job into memos and you can check each memo. Send easy questions to the junior and hard ones to the expert, and the team costs less.

You have three levers.

```mermaid
flowchart LR
    T[Task] --> Q{"How hard and how varied?"}
    Q -->|"multi-step, one call"| R["Reason longer in one call"]
    Q -->|"several distinct jobs"| C["Chain smaller prompts"]
    Q -->|"mix of easy and hard"| RT["Route to the right path"]
    R --> E[Evaluate on your eval set]
    C --> E
    RT --> E
```

Notice that all three end in the same box. None of these levers is free, and none is guaranteed to help your task. Lesson 09 shows how to measure whether a change helped. This lesson shows what the levers are and what they cost.

## Thinking before answering

A language model produces one token at a time, and each token is computed with a fixed amount of work. A one-word answer gives the model very little room to work through a problem. When the model first writes intermediate steps, each step becomes part of the context that the next tokens are conditioned on. The written steps act as working memory.

### Chain-of-thought prompting

Wei et al. (2022) called this **chain-of-thought prompting**. Their few-shot prompts included worked examples where the answer came after a short written reasoning chain, not just question and answer. On arithmetic, commonsense and symbolic reasoning benchmarks, this improved accuracy over standard few-shot prompting. The gains appeared mainly in the largest models they tested. Smaller models often wrote fluent chains that led to wrong answers, and sometimes did worse than without them.

A chain-of-thought exemplar for triage might look like this:

```text
Ticket: "My card was charged for 12 seats but we only have 9 users."
Reasoning: The customer disputes a charge amount. Nothing is broken in the product.
Money is involved but no outage, so priority is normal.
Answer: billing, normal
```

### Zero-shot: just ask for steps

Kojima et al. (2022) found that you do not always need worked exemplars. Adding an instruction like "Let's think step by step" before the answer gave large gains on arithmetic and symbolic reasoning benchmarks, with no examples at all. In practice, provider prompt guides describe the same idea: ask the model to think before answering, and give it a place to do so.

### Self-consistency: sample several chains and vote

A single reasoning chain can go wrong early and never recover. Wang et al. (2022) proposed **self-consistency**: sample several reasoning chains at a non-zero temperature, take each chain's final answer, and pick the answer that appears most often. Different chains make different mistakes, so the majority is more often right than any single greedy chain.

```anim
{
  "type": "array",
  "title": "Self-consistency on one ticket's priority",
  "frames": [
    { "values": ["?", "?", "?", "?", "?"], "caption": "Sample five reasoning chains for the same ticket at temperature 0.8." },
    { "values": ["urgent", "urgent", "?", "?", "?"], "highlight": [0, 1], "caption": "The first two chains both end in urgent." },
    { "values": ["urgent", "urgent", "normal", "urgent", "?"], "highlight": [2], "caption": "Chain three ends in normal. It missed the lost board." },
    { "values": ["urgent", "urgent", "normal", "urgent", "normal"], "highlight": [4], "caption": "Chain five also says normal. All five answers are in." },
    { "values": ["urgent", "urgent", "normal", "urgent", "normal"], "done": [0, 1, 3], "muted": [2, 4], "caption": "Majority vote: urgent, with 3 of 5 agreeing, so 60% agreement." }
  ]
}
```

Notice the 60% agreement. That number is useful on its own. When the chains agree 5 of 5, the answer is usually safe to automate. When they split 3 to 2, the ticket is ambiguous, and you might send it to a human. The cost is the catch: five chains cost about five times one chain.

```python
from collections import Counter

def vote(answers: list[str]) -> tuple[str, float]:
    """Majority vote over sampled final answers; also return the agreement rate."""
    top, n = Counter(answers).most_common(1)[0]
    return top, n / len(answers)

samples = ["urgent", "urgent", "normal", "urgent", "normal"]
print(vote(samples))  # ('urgent', 0.6)
```

### Reasoning models

Some models are trained to produce an extended reasoning phase before they answer. These are often called **reasoning models**. Instead of you prompting for steps, the model reasons by default, sometimes for thousands of tokens. Details differ by provider, but a few things are common:

- **You pay for the reasoning.** Reasoning tokens are usually billed as output tokens, even when you never see them.
- **Latency grows.** The reasoning is generated before the first answer token, so time to first visible token can be many seconds.
- **There is usually a control.** Providers expose a budget or effort setting that caps or nudges how much the model reasons. Check your provider's docs for the exact name and range.
- **The reasoning may be hidden or summarised.** Some APIs return the full reasoning, some return a summary, some return nothing.
- **Prompt them differently.** Provider guides suggest giving reasoning models a clear goal and constraints, rather than spelling out every step. Detailed step lists written for older models can get in the way.

### When reasoning helps and when it hurts

| Task shape | Extra reasoning | Why |
|---|---|---|
| Multi-step maths, logic, planning | Usually helps | Each step depends on earlier ones |
| Applying a long policy with exceptions | Often helps | The model must check several conditions |
| Ambiguous classification (two labels fit) | Sometimes helps | Writing out evidence can settle ties, test it |
| Simple lookup or one-label classification | Rarely helps | Adds cost and latency for no gain |
| Free-form writing, tone rewrites | Rarely helps | No chain of steps to get right |
| Strict latency budget under 1 s | Hurts | Reasoning tokens arrive before the answer |

The table is a starting guess, not a rule. Measure on your own eval set.

## Keeping reasoning out of the answer

If the model writes reasoning and an answer in the same reply, your code must separate them. Never parse the whole reply as the answer, and never show raw reasoning to a customer. It can contain guesses, internal policy notes or text quoted from the ticket.

There are two common ways to keep them apart:

1. **Tags.** Ask for reasoning inside `<reasoning>` tags and the final answer inside `<answer>` tags. Parse only the answer tag.
2. **Structured output.** Use a schema with a `reasoning` field *before* the `category` field (lesson 07). Order matters: the model writes fields in order, so reasoning written after the answer cannot inform it.

```python
# Runnable demo: complete() is a fake that returns one canned reply.
import re

def complete(messages, **opts):
    return ("<reasoning>Charged twice after an export crash. The crash is real, "
            "but the customer asks for money back.</reasoning>\n"
            "<answer>billing</answer>")

CATEGORIES = {"billing", "bug", "account", "feature_request", "other"}

def classify(ticket: str) -> str:
    reply = complete([
        {"role": "system", "content": "Think inside <reasoning> tags, then give "
         "one category inside <answer> tags."},
        {"role": "user", "content": ticket},
    ], temperature=0, max_tokens=400)
    m = re.search(r"<answer>\s*([a-z_]+)\s*</answer>", reply)
    if m is None or m.group(1) not in CATEGORIES:
        return "other"  # unparseable: fall back, retry, or send to a human
    return m.group(1)

print(classify("I was charged twice after the export crashed."))  # billing
```

The `complete()` here stands in for the provider-neutral helper from module 1. Notice the fallback. A reasoning chain can run long and hit `max_tokens` before the answer tag appears. Set `max_tokens` with room for the reasoning, and treat a missing answer as a failure you handle, not a crash.

> [!WARNING]
> Written reasoning is not a reliable explanation of why the model chose its answer. The steps can look sound while the answer came from somewhere else. Log the reasoning for debugging, but judge the system by its answers on an eval set.

## Prompt chaining

Some tasks are not one hard question but several different jobs. Writing a reply to a ticket means: pull out the facts, decide the category and priority, look up the policy, then write. One giant prompt that does all four is hard to debug. When it fails you cannot tell which job failed.

**Prompt chaining** splits the task into a fixed sequence of calls. Each call does one job, and its output becomes input to the next. Anthropic's "Building effective agents" describes this pattern and recommends programmatic checks, which it calls gates, between steps.

```mermaid
flowchart LR
    T[Ticket] --> S1["1. Extract facts as JSON"]
    S1 --> G1{"Schema valid?"}
    G1 -->|no| H[Human queue]
    G1 -->|yes| S2["2. Classify from facts"]
    S2 --> G2{"Known category?"}
    G2 -->|no| H
    G2 -->|yes| S3["3. Draft reply with policy"]
    S3 --> G3{"No invented refund amount?"}
    G3 -->|no| H
    G3 -->|yes| D[Draft for agent review]
```

Notice that each gate is ordinary code: a schema check, a set membership test, a regex for amounts that are not in the policy text. Gates are cheap and deterministic, so they catch errors before they flow downstream.

Gates matter because errors compound. If three steps are each right 95% of the time and fail independently, the whole chain is right 0.95 × 0.95 × 0.95 ≈ 0.857 of the time, or about 86%. A gate that catches most step-one failures and sends them to a human stops a bad extraction from producing a confident, wrong reply.

Chaining has costs too:

- **Latency adds up.** Three sequential calls at 0.8 s, 1.2 s and 2.5 s take 4.5 s. Run independent steps in parallel where you can.
- **Context is lost between steps.** Step three only sees what you pass it. If step one drops a detail, later steps cannot recover it.
- **More prompts to version.** Each step is its own prompt with its own tests (lesson 10).

The upside is control. You can put a small model on the easy steps, a stronger one on the hard step, and test each step on its own eval set.

## Routing

Your 20,000 tickets are not all alike. Most are routine: password resets, invoice copies, "how do I export to CSV". A few are hard: disputed charges mixed with bugs, angry enterprise customers, legal threats. One prompt and one model for all of them means you either overpay on the easy ones or underperform on the hard ones.

**Routing** sends each request down a different path based on a quick first decision. The router can be a cheap model call, a classic classifier, or plain rules (for example, "enterprise plan and the word refund"). Each path has its own prompt, model and tools.

```anim
{
  "type": "graph",
  "title": "Routing one support ticket",
  "nodes": [
    { "id": "t", "label": "Ticket", "col": 0, "row": 2 },
    { "id": "r", "label": "Router (small)", "col": 1, "row": 2 },
    { "id": "s", "label": "Small model path", "col": 3, "row": 0 },
    { "id": "f", "label": "Frontier path", "col": 3, "row": 2 },
    { "id": "h", "label": "Human queue", "col": 3, "row": 4 },
    { "id": "o", "label": "Draft reply", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "t", "to": "r" },
    { "from": "r", "to": "s", "label": "easy" },
    { "from": "r", "to": "f", "label": "hard" },
    { "from": "r", "to": "h", "label": "other" },
    { "from": "s", "to": "o" },
    { "from": "f", "to": "o" }
  ],
  "frames": [
    { "active": ["t", "r"], "edges": [["t", "r"]], "caption": "A ticket arrives and the small router reads it." },
    { "active": ["r"], "status": { "r": "billing, hard" }, "caption": "The router labels it billing with hard complexity: a dispute plus a bug." },
    { "active": ["r", "f"], "edges": [["r", "f"]], "muted": ["s", "h"], "caption": "Hard tickets go to the frontier path with the full refund policy." },
    { "active": ["f", "o"], "edges": [["f", "o"]], "status": { "o": "ready" }, "caption": "The frontier model drafts the reply for an agent to review." },
    { "active": ["r", "s", "o"], "edges": [["r", "s"], ["s", "o"]], "muted": ["f", "h"], "status": { "r": "account, easy" }, "caption": "A password reset ticket takes the cheap small-model path instead." }
  ]
}
```

Notice that the router only needs to decide which path to take, not solve the ticket. That makes it a much easier task than the work behind it, so a small model or simple rules can often do it well.

A router in code is short. Note what it does when it is unsure: it picks the safe, expensive path.

```python
# Runnable demo: complete() is a fake router reply; real code calls your provider.
import json

def complete(messages, **opts):
    return '{"category": "billing", "complexity": "hard"}'

def route(ticket: str) -> str:
    raw = complete([{"role": "user", "content": "Classify:\n" + ticket}],
                   model="small", temperature=0)
    try:
        d = json.loads(raw)
    except json.JSONDecodeError:
        return "large"            # unsure: take the safe, expensive path
    if d.get("category") == "other":
        return "human"
    return "large" if d.get("complexity") == "hard" else "small"

print(route("Refund the duplicate charge and fix the export bug."))  # large
```

Routing has its own failure mode: misroutes. A hard ticket sent down the easy path gets a worse answer, and nothing downstream notices. Measure the router like any other component. Its eval set needs labelled hard tickets, and the number to watch is how many hard tickets it calls easy.

```mermaid
flowchart TD
    A["Router says easy"] --> B{"Was it hard?"}
    B -->|"no: correct"| C["Cheap and good"]
    B -->|"yes: misroute"| D["Cheap but worse answer"]
    E["Router says hard"] --> F{"Was it hard?"}
    F -->|"yes: correct"| G["Expensive and good"]
    F -->|"no: over-route"| H["Good but wasted money"]
```

Notice that the two errors cost different things. Over-routing wastes money. Misrouting hurts customers. Tune the router so the costly error is rare, even if that means more over-routing.

## Worked example

Goal: draft first replies for all 20,000 daily tickets, keep quality on hard tickets, and spend less. All numbers are illustrative, and all prices are hypothetical: small model $0.50 input and $2.00 output per million tokens, frontier model $5 input and $25 output per million tokens.

**Step 1: price the baseline.** Every ticket goes to the frontier model. Each draft reads about 2,000 input tokens (ticket, policy, history) and writes about 400 output tokens.

```text
per ticket: 2,000 × $5 / 1M + 400 × $25 / 1M = $0.010 + $0.010 = $0.020
per day:    20,000 × $0.020 = $400
```

**Step 2: measure the mix.** You label a sample of 500 recent tickets. About 85% are routine and 15% are hard. On the routine ones, a small model's drafts score as well as the frontier model's on your eval set. On the hard ones, the small model is clearly worse.

**Step 3: add a router.** The router call is the triage prompt from the opening: 600 input and 30 output tokens on the small model, $0.00036 per ticket.

```text
router:          20,000 × $0.00036                            = $7.20
easy drafts:     17,000 × (2,000 × $0.50 + 400 × $2.00) / 1M  = 17,000 × $0.0018 = $30.60
hard drafts:      3,000 × $0.020                              = $60.00
total per day:                                                 $97.80
```

Routing cuts the daily cost from $400 to $97.80, a saving of about 76%. The router itself is under 2% of the new bill.

**Step 4: price the misroutes.** Suppose the router labels 10% of hard tickets as easy. That is 300 tickets a day that get a weaker draft. Moving those 300 back to the frontier path would add only 300 × ($0.020 − $0.0018) = $5.46 per day. So the fix is cheap: bias the router toward "hard" when in doubt, as the code above does on unparseable output.

**Step 5: decide where reasoning goes.** Do not turn on long reasoning for everything. Test it only on the hard path. If frontier reasoning adds 2,000 output tokens per hard ticket, that is 3,000 × 2,000 × $25 / 1M = $150 more per day, which more than doubles the bill. Run both versions of the hard path on your eval set. Keep the reasoning only if hard-ticket quality improves enough to be worth $150 a day and the extra seconds of latency.

**Step 6: price self-consistency for priority.** For the triage step, five samples with short reasoning (600 in, 300 out each) cost 5 × $0.0009 = $0.0045 per ticket, or $90 per day across all tickets. Apply it only to tickets the router marks ambiguous, say 10%, and it costs $9 per day.

```anim
{
  "type": "bars",
  "title": "Daily drafting cost by design (hypothetical prices)",
  "unit": "USD/day",
  "frames": [
    { "bars": [{ "label": "All frontier", "value": 400 }], "caption": "Baseline: every ticket on the frontier model costs $400 a day." },
    { "bars": [{ "label": "All frontier", "value": 400 }, { "label": "Routed", "value": 97.8 }], "highlight": ["Routed"], "caption": "Routing 85% of tickets to the small model cuts it to $97.80." },
    { "bars": [{ "label": "All frontier", "value": 400 }, { "label": "Routed", "value": 97.8 }, { "label": "Routed + safer", "value": 103.26 }], "highlight": ["Routed + safer"], "caption": "Fixing 300 misroutes adds only $5.46 a day." },
    { "bars": [{ "label": "All frontier", "value": 400 }, { "label": "Routed", "value": 97.8 }, { "label": "Routed + safer", "value": 103.26 }, { "label": "+ hard reasoning", "value": 253.26 }], "highlight": ["+ hard reasoning"], "caption": "Long reasoning on hard tickets adds $150. Keep it only if evals justify it." }
  ]
}
```

Notice the shape: routing is the big saving, and reasoning is the big new cost. The decision about reasoning should come from your eval results, not from habit.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Direct answer, no reasoning | Cheapest and fastest | Weak on multi-step tasks | Simple classification, lookup, rewriting |
| Prompted chain-of-thought | Better multi-step accuracy | More output tokens and latency; must parse answer out | Hard tasks on a non-reasoning model |
| Self-consistency (n samples) | Higher accuracy, plus an agreement signal | About n times the cost | High-stakes answers with a single short final value |
| Reasoning model | Strong on hard problems with little prompt work | Many billed reasoning tokens; seconds of extra latency | Planning, maths, complex policy, where evals show gains |
| Prompt chain with gates | Debuggable steps; mix models per step | Latency adds up; context lost between steps | A task made of distinct jobs |
| Routing | Big cost savings on mixed traffic | Misroutes; one more component to evaluate | Traffic is mostly easy with a hard tail |

Failure modes to plan for:

- **Truncated reasoning.** The model spends its whole `max_tokens` on reasoning and never writes the answer. Size the limit for reasoning plus answer, and detect a missing answer.
- **Confident wrong chains.** A fluent chain can reach a wrong answer. Written steps make output look more trustworthy than it is.
- **Silent misroutes.** The router sends hard tickets down the cheap path and nothing complains. Track router accuracy on labelled hard cases.
- **Chain drift.** Step one's output format changes after a prompt edit and step two quietly misreads it. Validate between steps.
- **Latency blowups.** A reasoning model inside a three-step chain can turn a 2 s feature into a 40 s one. Budget latency per step.

## Common mistakes

- **Turning on reasoning everywhere:** you pay for reasoning tokens on tasks that did not need them. Test reasoning per task and keep it where evals show a gain.
- **Parsing the whole reply as the answer:** reasoning text breaks your parser or leaks to users. Put the answer in a tag or a schema field, and parse only that.
- **Putting the reasoning field after the answer:** the model writes fields in order, so later reasoning cannot change an earlier answer. Put reasoning first.
- **Writing detailed step lists for a reasoning model:** rigid steps can constrain a model that already plans well. State the goal, constraints and output format instead, then test.
- **Chains without gates:** an error in step one becomes a confident wrong answer in step three. Add code checks between steps and a path to a human.
- **A router nobody evaluates:** misroutes are invisible in cost dashboards. Build a labelled router eval and watch the hard-called-easy rate.

## In an interview

This comes up as "Our LLM feature is too slow and expensive, what would you do?" or "Would you use a reasoning model here?"

A strong answer starts by asking about the task mix and the quality bar. It then covers: reasoning helps on multi-step tasks and costs output tokens and latency; reasoning models bill hidden reasoning tokens and usually offer a budget control; chaining makes hard tasks debuggable, with code gates between steps; routing sends easy traffic to cheap paths. It finishes with the numbers and with how you would measure each change on an eval set.

Likely follow-ups:

- **"How do you know reasoning helped?"** Run both variants on the same labelled eval set and compare accuracy, cost and latency. Lesson 10 covers how many examples you need to trust the difference.
- **"What if the router is wrong?"** Measure misroutes on labelled data, bias toward the safe path when unsure, and let downstream gates escalate to a human.
- **"Why not one big prompt instead of a chain?"** A chain lets you test, version and swap each step, and put cheap models on easy steps. One big prompt is simpler and faster when the task is small enough to get right in one call.

## Practice

1. A chain has four steps, each 97% accurate, with independent errors. What is the end-to-end accuracy? If a gate after step one sends 80% of its failures to a human, what fraction of tickets now reach the end with a step-one error?

> [!TIP]
> **Answer:** 0.97⁴ ≈ 0.885, so about 88.5%. Step one fails on 3% of tickets. The gate catches 80% of those, so 3% × 0.2 = 0.6% of tickets continue with a step-one error.

2. Using the hypothetical prices in this lesson, a triage call on the small model with chain-of-thought reads 600 tokens and writes 300. What does self-consistency with 7 samples cost per day for 20,000 tickets? What if you apply it only to the 10% of tickets the router marks ambiguous?

> [!TIP]
> **Answer:** One sample costs 600 × $0.50 / 1M + 300 × $2.00 / 1M = $0.0003 + $0.0006 = $0.0009. Seven samples cost $0.0063 per ticket, so 20,000 × $0.0063 = $126 per day. On 2,000 ambiguous tickets it costs $12.60 per day.

3. Your router sends 20% of traffic to the frontier path. Product wants to cut that to 10% to save money. What do you check before agreeing?

> [!TIP]
> **Answer:** Check how many truly hard tickets would move to the cheap path. On a labelled eval set, compare quality of the small-model path on those tickets with the frontier path. If the extra misroutes hurt quality on hard tickets, the saving is not worth it.

## Recap

- Writing intermediate steps gives the model working memory. Chain-of-thought helps most on multi-step tasks and in larger models.
- "Think step by step" works without examples. Self-consistency samples several chains and votes, and its agreement rate flags ambiguous inputs.
- Reasoning models reason by default, bill reasoning tokens, add latency and usually expose a budget or effort setting.
- Keep reasoning separate from the answer with tags or a schema field placed before the answer, and parse only the answer.
- Prompt chains split distinct jobs into steps, with code gates between them, because errors compound.
- Routing sends easy traffic to cheap paths. In the example it cut daily cost from $400 to $97.80 (hypothetical prices).
- Every lever costs tokens or latency. Decide with an eval set, not habit.

## Further reading

- [Chain-of-Thought Prompting Elicits Reasoning in Large Language Models (Wei et al., 2022)](https://arxiv.org/abs/2201.11903): the original few-shot chain-of-thought experiments and how gains depend on model scale.
- [Large Language Models are Zero-Shot Reasoners (Kojima et al., 2022)](https://arxiv.org/abs/2205.11916): reasoning prompted with a single instruction and no exemplars.
- [Self-Consistency Improves Chain of Thought Reasoning (Wang et al., 2022)](https://arxiv.org/abs/2203.11171): sampling many reasoning paths and taking a majority vote.
- [Building effective agents (Anthropic)](https://www.anthropic.com/research/building-effective-agents): prompt chaining with gates, routing and other workflow patterns.
- [Prompt engineering overview (Anthropic docs)](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview): provider guidance on letting the model think and separating reasoning from output.
- [Reasoning models guide (OpenAI docs)](https://developers.openai.com/api/docs/guides/reasoning): how one provider bills, controls and returns reasoning.
