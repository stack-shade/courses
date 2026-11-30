---
title: "Reasoning and task decomposition"
subtitle: "Module 2: Prompting, structured output and evaluation"
---

<!-- layout: title -->
# Reasoning and task decomposition
Spend thinking where it pays, and split work so you can check it.

???
This lesson is about three levers: letting the model reason, splitting a task into a chain of steps, and routing each request to the right path. Each one costs tokens or latency, so we will price them as we go.

---

<!-- layout: numbers -->
# One reasoning model for every ticket?
- **20,000** support tickets a day (illustrative)
- **$7.20/day** for direct triage on a small model
- **$1,085/day** with a frontier reasoning model
- **~20 s** extra wait per ticket at 100 tokens/s

???
Direct triage on a small model costs about seven dollars a day at hypothetical prices. Switching everything to a frontier reasoning model that writes two thousand reasoning tokens costs about a thousand and eighty-five dollars a day. That is roughly a hundred and fifty times more, plus about twenty seconds of waiting, and most tickets did not need it.

---

<!-- layout: diagram -->
# Three levers
```mermaid
flowchart LR
    T[Task] --> Q{"Hard or varied?"}
    Q --> R["Reason longer"]
    Q --> C["Chain steps"]
    Q --> RT["Route"]
    R --> E[Eval set]
    C --> E
    RT --> E
```
Every lever ends in the same place: measure it.

???
You can let the model reason longer inside one call, split the work into a chain of calls, or route each request to a different path. All three cost something and none is guaranteed to help your task. So every change ends on your eval set.

---

<!-- layout: section -->
# Thinking before answering
Written steps act as working memory.

???
Each token is computed with a fixed amount of work. When the model writes intermediate steps first, the next tokens can build on them.

---

<!-- layout: bullets -->
# Three ways to ask for reasoning
- **Chain-of-thought:** few-shot examples that show reasoning (Wei et al., 2022)
- **Zero-shot:** "think step by step", no examples (Kojima et al., 2022)
- **Self-consistency:** sample several chains, majority vote (Wang et al., 2022)
- Gains were largest on multi-step tasks and big models

???
Wei and colleagues showed exemplars with reasoning before the answer, and accuracy improved on multi-step benchmarks, mainly for the largest models. Kojima and colleagues got gains with just an instruction to think step by step. Wang and colleagues sampled several chains and took the most common answer.

---

<!-- layout: anim -->
# Self-consistency votes
```anim
{
  "type": "array",
  "title": "Five chains for one ticket's priority",
  "frames": [
    { "values": ["?", "?", "?", "?", "?"], "caption": "Sample five reasoning chains at temperature 0.8." },
    { "values": ["urgent", "urgent", "normal", "?", "?"], "highlight": [0, 1, 2], "caption": "Two say urgent, one says normal." },
    { "values": ["urgent", "urgent", "normal", "urgent", "normal"], "highlight": [3, 4], "caption": "All five answers are in." },
    { "values": ["urgent", "urgent", "normal", "urgent", "normal"], "done": [0, 1, 3], "muted": [2, 4], "caption": "Majority: urgent, with 60% agreement." }
  ]
}
```
Low agreement flags an ambiguous ticket.

???
We sample five chains for the same ticket. Three end in urgent and two in normal, so the vote is urgent with sixty percent agreement. Five out of five would be safe to automate. Three out of five suggests a human should look. Remember it costs about five times a single chain.

---

<!-- layout: bullets -->
# Reasoning models
- Trained to reason **before** answering, often thousands of tokens
- Reasoning tokens are **billed**, usually as output
- Time to first visible token grows by seconds
- A **budget or effort** setting caps the thinking
- Give goals and constraints, not rigid step lists

???
Reasoning models do the thinking by default. You pay for those tokens even if the API hides them or only returns a summary. Most providers offer a budget or effort setting, so check your provider's docs. Provider guides also suggest stating the goal and constraints rather than spelling out every step.

---

<!-- layout: compare -->
# When reasoning pays
## Usually helps
- Multi-step maths and planning
- Long policies with exceptions
- Ambiguous labels, if evals agree
## Rarely helps
- Simple lookup or one-label tasks
- Tone rewrites and free writing
- Latency budgets under 1 s

???
Reasoning helps when each step depends on earlier ones. It rarely helps on simple classification or rewriting, and it hurts when you have a tight latency budget. Treat this as a starting guess and test it on your own data.

---

<!-- layout: code -->
# Parse only the answer
```python
reply = complete(messages, temperature=0, max_tokens=400)
m = re.search(r"<answer>\s*([a-z_]+)\s*</answer>", reply)
if m is None or m.group(1) not in CATEGORIES:
    return "other"   # fall back, retry, or send to a human
return m.group(1)
```

???
Put reasoning in one tag and the answer in another, and parse only the answer. With structured output, put the reasoning field before the answer field, because the model writes fields in order. Leave room in max tokens for the reasoning, and handle a missing answer instead of crashing.

---

<!-- layout: section -->
# Chains and routes
Split distinct jobs, and send each request down the right path.

???
Now we move from one call to several. Chaining splits a task into steps. Routing picks a path per request.

---

<!-- layout: diagram -->
# A prompt chain with gates
```mermaid
flowchart LR
    T[Ticket] --> S1["Extract facts"]
    S1 --> G1{"Valid?"}
    G1 -->|yes| S2["Classify"]
    S2 --> S3["Draft reply"]
    S3 --> G3{"Amounts in policy?"}
    G1 -->|no| H[Human]
    G3 -->|no| H
```
Gates are plain code between model calls.

???
Each step does one job and passes its output on. Between steps, ordinary code checks the output: a schema check, a known category, no refund amount that is not in the policy. Anthropic's building effective agents article calls these gates.

---

<!-- layout: numbers -->
# Why gates matter
- **0.95³ ≈ 86%** end-to-end for three 95% steps
- **4.5 s** for steps of 0.8, 1.2 and 2.5 s in sequence
- **1 prompt per step** to version and test

???
Errors compound. Three steps that are each right ninety-five percent of the time give about eighty-six percent end to end. Latency adds up too. The payoff is that each step can be tested, versioned and given its own model.

---

<!-- layout: anim -->
# Routing one ticket
```anim
{
  "type": "graph",
  "title": "Router picks a path",
  "nodes": [
    { "id": "t", "label": "Ticket", "col": 0, "row": 2 },
    { "id": "r", "label": "Router (small)", "col": 1, "row": 2 },
    { "id": "s", "label": "Small path", "col": 3, "row": 0 },
    { "id": "f", "label": "Frontier path", "col": 3, "row": 2 },
    { "id": "h", "label": "Human queue", "col": 3, "row": 4 }
  ],
  "edges": [
    { "from": "t", "to": "r" },
    { "from": "r", "to": "s", "label": "easy" },
    { "from": "r", "to": "f", "label": "hard" },
    { "from": "r", "to": "h", "label": "other" }
  ],
  "frames": [
    { "active": ["t", "r"], "edges": [["t", "r"]], "caption": "A ticket reaches the small router." },
    { "active": ["r", "f"], "edges": [["r", "f"]], "status": { "r": "hard" }, "caption": "A charge dispute plus a bug is hard: frontier path." },
    { "active": ["r", "s"], "edges": [["r", "s"]], "status": { "r": "easy" }, "caption": "A password reset is easy: small-model path." },
    { "active": ["r", "h"], "edges": [["r", "h"]], "status": { "r": "other" }, "caption": "Anything the router cannot place goes to a human." }
  ]
}
```

???
The router only decides the path, which is far easier than solving the ticket, so a small model or simple rules can do it. Hard tickets go to the frontier path, easy ones to the small model, and unknowns to a human. When the router is unsure, it should pick the safe, expensive path.

---

<!-- layout: anim -->
# What routing saves
```anim
{
  "type": "bars",
  "title": "Daily drafting cost (hypothetical prices)",
  "unit": "USD/day",
  "frames": [
    { "bars": [{ "label": "All frontier", "value": 400 }], "caption": "Every ticket on the frontier model: $400 a day." },
    { "bars": [{ "label": "All frontier", "value": 400 }, { "label": "Routed", "value": 97.8 }], "highlight": ["Routed"], "caption": "85% on the small model plus the router: $97.80." },
    { "bars": [{ "label": "All frontier", "value": 400 }, { "label": "Routed", "value": 97.8 }, { "label": "+ hard reasoning", "value": 247.8 }], "highlight": ["+ hard reasoning"], "caption": "Reasoning on hard tickets adds $150. Keep it only if evals justify it." }
  ]
}
```

???
At hypothetical prices, sending all twenty thousand drafts to the frontier model costs four hundred dollars a day. Routing the eighty-five percent routine tickets to the small model brings it to ninety-seven eighty, a saving of about seventy-six percent. Turning on long reasoning for the three thousand hard tickets would add a hundred and fifty dollars a day, so that decision has to come from evals.

---

<!-- layout: statement -->
# Over-routing wastes money. Misrouting hurts customers.
Tune the router so the costly error is rare.

???
The two router errors are not equal. Sending an easy ticket to the frontier model costs a couple of cents. Sending a hard ticket to the cheap path gives a customer a worse answer, and nothing downstream notices. Build a labelled router eval and watch the hard-called-easy rate.

---

<!-- layout: quiz -->
# A reasoning model returns no answer tag. Most likely cause?
- The temperature was too low
- It used its whole max_tokens on reasoning (correct)
- Reasoning models cannot use tags
- The router misrouted the ticket

???
Reasoning comes before the answer, so a tight max tokens limit can cut the reply off before the answer appears. Size the limit for reasoning plus answer, and treat a missing answer as a handled failure.

---

<!-- layout: recap -->
# Recap
- Written steps help on multi-step tasks, and cost tokens and latency
- Self-consistency votes across chains; agreement flags ambiguity
- Reasoning models bill hidden reasoning and offer a budget setting
- Parse only the answer; put reasoning before it in schemas
- Chains need code gates; routers need their own evals

???
Reasoning, chaining and routing are three levers, and each has a price. Keep reasoning out of the parsed answer, check every step of a chain, and evaluate your router like any other component. Next lesson, we build the eval sets that make these decisions possible.
