---
title: "Cost and latency"
subtitle: "Module 1: How LLMs behave"
---

<!-- layout: title -->
# Cost and latency
Two meters and a clock: predicting the bill and the wait.

???
In this lesson we put numbers on model calls. We estimate cost per request and per month, break latency into its parts, and use caching, batching, shorter outputs and smaller models to cut both. All prices are hypothetical.

---

<!-- layout: numbers -->
# Two complaints, one morning
- **$9,000** monthly bill against a **$2,500** budget
- **About 9 s** before a draft is ready
- **20,000** requests a day
- **3,000 in, 400 out** tokens per request

???
Finance says the bill is far over budget. Support says drafts are too slow, so agents write by hand. With four numbers per request we can explain both and fix both. Prices here are hypothetical: three dollars per million input tokens and fifteen per million output.

---

<!-- layout: diagram -->
# Where the time goes
```mermaid
flowchart LR
    N[Network] --> Q[Queue]
    Q --> P["Prefill: read prompt"]
    P --> F["First token"]
    F --> D["Decode: token by token"]
    D --> E["Last token"]
```
Everything before the first token is TTFT.

???
Time to first token is network, queueing and prefill, where the prompt is processed in parallel. Then decode writes output tokens one at a time. Total latency is roughly time to first token plus output tokens divided by output speed.

---

<!-- layout: code -->
# The two formulas
```text
cost    = input_tokens × input_price
        + output_tokens × output_price

latency ≈ TTFT + output_tokens / output_tokens_per_second
TTFT    ≈ network + queue + prefill

Baseline: 3,000 × $3/M + 400 × $15/M = $0.015 per request
          0.45 s + 400 / 50 = 8.45 s total
```

???
These two formulas carry the whole lesson. For our assistant, input costs nine tenths of a cent and output six tenths, so a cent and a half per request. Latency is under half a second to the first token, then eight seconds of decoding.

---

<!-- layout: compare -->
# Hypothetical price tiers
## Small, fast model
- **$0.25** per 1M input tokens
- **$1.25** per 1M output tokens
- About one twelfth of the frontier price
## Frontier model
- **$3.00** per 1M input tokens
- **$15.00** per 1M output tokens
- Output costs 5× input

???
These prices are made up for teaching, but the shape is typical: output is priced several times higher than input, and small models cost a fraction of frontier ones. In our baseline, output is under twelve percent of the tokens but forty percent of the cost.

---

<!-- layout: bullets -->
# Costs that hide in totals
- **Chat history** is resent every turn
- 10 turns: **29,500** input tokens, not 11,500
- Multi-step pipelines make several calls
- Retries and regenerations are billed
- Hidden reasoning tokens bill as output

???
In a chat, turn ten resends everything before it, so cumulative input grows roughly with the square of the number of turns. Pipelines, retries and models that reason internally all add tokens you may not see in the visible text. Read the usage numbers.

---

<!-- layout: section -->
# Latency
Fewer tokens out, or faster tokens out.

???
For interactive features, two numbers matter: how soon the user sees something, and when the answer is complete. Measure both per call, and report percentiles rather than averages.

---

<!-- layout: anim -->
# Where the 8.5 seconds go
```anim
{
  "type": "bars",
  "title": "Where the 8.5 seconds go (illustrative)",
  "unit": "ms",
  "max": 8000,
  "frames": [
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 300 }, { "label": "decode", "value": 8000 }], "highlight": ["decode"], "caption": "Baseline: decode is 8,000 of 8,450 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 300 }, { "label": "decode", "value": 5000 }], "highlight": ["decode"], "caption": "Shorter replies, 250 tokens: decode 5,000 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 100 }, { "label": "decode", "value": 5000 }], "highlight": ["prefill"], "caption": "Cached prefix: prefill 100 ms, first token at 250 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 100 }, { "label": "decode", "value": 1667 }], "highlight": ["decode"], "caption": "Small model at 150 tokens per second: about 1,667 ms." }
  ]
}
```

???
At baseline, decoding four hundred tokens at fifty a second is eight of the eight and a half seconds. Shorter replies cut that to five. Caching the stable prefix lowers prefill, so the first token appears at a quarter of a second. A small model at a hundred and fifty tokens a second brings decode under two seconds.

---

<!-- layout: compare -->
# Prefill versus decode
## Prefill
- Whole prompt **in parallel**
- Grows with input length
- Sets time to first token
## Decode
- **One token per step**
- Limited by memory bandwidth
- Sets total time for long outputs

???
Each decode step has to read the model's weights to produce one token per sequence, so it is slow per token. Prefill processes many tokens per read. That is why output tokens dominate the wait and why they are priced higher.

---

<!-- layout: section -->
# Levers
Each one moves cost, latency or both, and each has a catch.

???
Now the fixes. Try the cheap, low-risk levers first and the ones that can affect quality last.

---

<!-- layout: diagram -->
# Prompt caching needs a stable prefix
```mermaid
flowchart LR
    S["System, 1,200"] --> T["Tools and policy, 800"]
    T --> H["History, 600"]
    H --> U["User, 400"]
    T -.->|"cache point"| C["Cached: 2,000"]
```
Stable content first, variable content last.

???
The provider can reuse a processed prefix if it matches exactly, bill it at a discount and skip most of its prefill. One changed character near the start breaks the match. Caches expire in minutes, so this pays off for steady traffic.

---

<!-- layout: bullets -->
# More levers
- **Shorter outputs**: ask for less, cap max tokens
- **Batch API**: discount for work that can wait hours
- **Route** easy requests to a small model, after evals
- **Trim input**: fewer passages, shorter history
- **Parallel** independent calls: same cost, less wait

???
Shorter outputs help cost and latency at once and are often overlooked. Batch suits nightly jobs: at a hypothetical half price, twenty thousand summaries drop from a hundred and eighty to ninety dollars. Routing gives the biggest savings but needs evals per request type.

---

<!-- layout: anim -->
# Monthly cost, step by step
```anim
{
  "type": "bars",
  "title": "Monthly cost after each change (hypothetical prices)",
  "unit": "$/month",
  "max": 9000,
  "frames": [
    { "bars": [{ "label": "baseline", "value": 9000 }], "caption": "Frontier model for everything: $9,000." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }], "highlight": ["+ caching"], "caption": "Cache the 2,000-token prefix: $5,760." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }, { "label": "+ shorter", "value": 4410 }], "highlight": ["+ shorter"], "caption": "Drafts of 250 tokens instead of 400: $4,410." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }, { "label": "+ shorter", "value": 4410 }, { "label": "+ routing", "value": 1626 }], "highlight": ["+ routing"], "caption": "70 percent on the small model: about $1,626." }
  ]
}
```

???
Caching the stable prefix takes the bill to five thousand seven hundred and sixty dollars. Shorter drafts take it to four thousand four hundred and ten. Routing seventy percent of requests to the small model, including the cost of a classifier, brings it to about sixteen hundred, inside the budget.

---

<!-- layout: numbers -->
# The result
- **$9,000 → about $1,626** a month
- **8.45 s → about 1.9 s** for 70% of drafts
- **About 250 ms** to the first streamed word
- **3 metrics** to watch: cache hits, output length, router accuracy

???
Every step came from a number in the logs, and every step needs a metric so it does not quietly regress. A timestamp at the top of the prompt breaks caching. Prompt edits make outputs creep longer. And the router needs evals per request type.

---

<!-- layout: quiz -->
# Drafts take 8 s; TTFT is 0.4 s. What helps total time most?
- Moving to a region closer to the provider
- Asking for shorter replies or using a faster model (correct)
- Prompt caching alone
- Raising temperature

???
Decode is about seven and a half of the eight seconds. Network and caching shave the first fraction of a second. Only fewer output tokens or faster output tokens shrink the big bar.

---

<!-- layout: recap -->
# Recap
- **Cost** = input × input price + output × output price
- **Latency** ≈ TTFT + output tokens ÷ output speed
- Decode usually dominates; cut **output length** first
- **Caching** needs a stable prefix first; **batch** work that can wait
- **Route** to smaller models only after evals
- Log usage per feature; watch percentiles and budgets

???
That completes module one. You know what an LLM app is, how tokens and sampling work, how to call a model reliably, and how to predict its cost and latency. Module two turns to prompting, structured output and measuring quality.
