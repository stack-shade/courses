---
title: "Cost and latency"
slug: "05-cost-and-latency"
number: 5
module: "foundations"
summary: "Per-token pricing, time to first token, output speed, prompt caching, batching and smaller models, with worked numbers at hypothetical prices."
objectives:
  - "Estimate cost per request and per month"
  - "Break latency into queueing, prefill and decode"
  - "Cut cost and latency with caching, batching and smaller models"
prerequisites: ["02-tokens-and-context-windows", "03-how-generation-works", "04-calling-a-model-api"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Prompt caching (Anthropic documentation)"
    url: "https://platform.claude.com/docs/en/build-with-claude/prompt-caching"
  - title: "Prompt caching (OpenAI documentation)"
    url: "https://developers.openai.com/api/docs/guides/prompt-caching"
  - title: "Batch API (OpenAI documentation)"
    url: "https://developers.openai.com/api/docs/guides/batch"
  - title: "Efficiently Scaling Transformer Inference (Pope et al., 2022)"
    url: "https://arxiv.org/abs/2211.05102"
  - title: "Efficient Memory Management for Large Language Model Serving with PagedAttention (Kwon et al., 2023)"
    url: "https://arxiv.org/abs/2309.06180"
---

## Why this matters

A support assistant has been live for a month. Two messages arrive on the same morning.

Finance writes: "The model bill was $9,000. We budgeted $2,500." The support lead writes: "Agents say drafts take about 9 seconds to appear. They have started writing replies by hand."

Both problems look vague until you write down four numbers per request: input tokens, output tokens, price per token and output speed. This assistant handles 20,000 requests a day. Each request sends about 3,000 input tokens and gets back about 400 output tokens from a frontier model. With hypothetical prices of $3.00 per million input tokens and $15.00 per million output tokens, that is $0.015 per request and $9,000 a month. At an illustrative 50 output tokens per second, 400 tokens take 8 seconds to generate, before the time spent waiting for the first token.

Every price and speed in this lesson is hypothetical or illustrative, because real ones change often and differ between providers. The method does not change: once you have the four numbers, you can predict the bill and the wait, and you can see which lever moves each one. In the worked example the same assistant ends up at about $1,600 a month and under 2 seconds for most replies.

## Mental model

Think of a model call as a taxi ride with two meters. One meter runs on the tokens you send (input). The other runs on the tokens the model writes (output), and it charges several times more per token. The clock also has two parts: a short wait for the taxi to arrive (time to first token) and the ride itself, which is long when the output is long.

```mermaid
flowchart LR
    S[Send request] --> N[Network]
    N --> Q["Queue at provider"]
    Q --> P["Prefill: read the prompt"]
    P --> F["First token"]
    F --> D["Decode: one token at a time"]
    D --> E["Last token"]
```

Notice where the time goes. Everything up to the first token is the **time to first token (TTFT)**: network, queueing and **prefill**, where the model processes the whole prompt in parallel. After that, **decode** produces output tokens one after another (lesson 03), at a speed measured in **output tokens per second**. So:

```text
cost    = input_tokens × input_price + output_tokens × output_price
latency ≈ TTFT + output_tokens / output_tokens_per_second
TTFT    ≈ network + queue + prefill (grows with input length)
```

Two consequences follow. Output tokens usually dominate both the bill and the wait, because they cost more per token and are produced one at a time. And input tokens mostly matter in bulk: long prompts sent many times.

## Estimating cost

### Per request

Providers price per token, usually quoted per million tokens, with separate prices for input and output. Output is typically priced several times higher than input. Smaller, faster models cost far less than frontier models. The prices below are hypothetical and are used throughout this course:

| Model tier (hypothetical) | Input, $ per 1M tokens | Output, $ per 1M tokens | Cached input, $ per 1M tokens |
|---|---|---|---|
| Small, fast model | 0.25 | 1.25 | 0.025 |
| Frontier model | 3.00 | 15.00 | 0.30 |

Cost per request is a direct calculation:

```python
from dataclasses import dataclass

@dataclass
class Price:                       # hypothetical USD per million tokens
    input: float
    output: float
    cached_input: float

FRONTIER = Price(input=3.00, output=15.00, cached_input=0.30)
SMALL = Price(input=0.25, output=1.25, cached_input=0.025)

def request_cost(p: Price, input_tokens: int, output_tokens: int,
                 cached_tokens: int = 0) -> float:
    """Cost in USD of one call; cached_tokens is the part of input read from cache."""
    fresh = input_tokens - cached_tokens
    return (fresh * p.input + cached_tokens * p.cached_input
            + output_tokens * p.output) / 1_000_000

per_request = request_cost(FRONTIER, 3_000, 400)
print(f"${per_request:.4f} per request, ${per_request * 20_000 * 30:,.0f} per month")
# $0.0150 per request, $9,000 per month
```

Look at the split: input is 3,000 × $3 / 1M = $0.009 and output is 400 × $15 / 1M = $0.006. The output is under 12% of the tokens but 40% of the cost.

### Costs that hide in the totals

Per-request estimates often miss multipliers. Check each one against your logs:

- **Conversation history.** In a chat, every turn resends the earlier turns. With a 1,000-token system prompt and each turn adding 150 user tokens and 250 assistant tokens, turn *k* sends 1,000 + 400 × (*k* − 1) + 150 input tokens. Over 10 turns that totals 29,500 input tokens, not the 11,500 you get by multiplying the first turn by 10. Cumulative input grows roughly with the square of the number of turns.
- **Multi-step pipelines.** A feature that classifies, retrieves, answers and then checks its answer makes three or four calls, each with its own input.
- **Retries and regenerations.** Every retry and every "regenerate" click is billed.
- **Hidden reasoning tokens.** Some models generate internal reasoning before the visible answer, and providers generally bill those as output tokens even when you do not see them. Read the usage numbers, not the length of the visible text.
- **Tool definitions and retrieved documents.** They are input tokens on every call that includes them.

### Per month

Multiply by volume, then add a margin for the multipliers above. A useful habit is to record cost per request per feature from real usage logs (lesson 04) and compare it with your estimate every week.

## Understanding latency

### The parts of the wait

For interactive features, two latency numbers matter: TTFT, which decides how quickly the user sees something, and total time, which decides when the answer is complete and usable.

| Part | What it depends on | Illustrative size |
|---|---|---|
| Network | Distance to the provider, connection reuse | Tens of ms |
| Queueing | Provider load, your rate limits, your own queues | 0 ms to seconds |
| Prefill | Input length, model size, caching | Hundreds of ms for a few thousand tokens |
| Decode | Output length ÷ output speed | Seconds for hundreds of tokens |

The sizes are illustrative and vary widely by model, provider and load. Measure them: log TTFT and total time per call, and look at percentiles, not averages. If the median total is 4 seconds but the 95th percentile is 15 seconds, one user in twenty waits 15 seconds, and those are the users who complain.

Prefill is fast per token because the prompt tokens are processed in parallel. Decode is slow per token because each step depends on the one before. Pope and colleagues (2022) analyse why: during decode, each step must read the model's weights from memory to produce a single token per sequence, so decode is limited by memory bandwidth more than by arithmetic. Serving systems run many requests together to share those reads, which is one reason a busy provider may give you lower output speed than a quiet one.

### Watching the time add up

Here is the support assistant's latency as it changes through the fixes in the worked example. The values are illustrative milliseconds.

```anim
{
  "type": "bars",
  "title": "Where the 8.5 seconds go (illustrative)",
  "unit": "ms",
  "max": 8000,
  "frames": [
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 300 }, { "label": "decode", "value": 8000 }], "highlight": ["decode"], "caption": "Baseline: decoding 400 tokens at 50 per second is 8,000 of 8,450 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 300 }, { "label": "decode", "value": 5000 }], "highlight": ["decode"], "caption": "Asking for shorter replies, 250 tokens, cuts decode to 5,000 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 100 }, { "label": "decode", "value": 5000 }], "highlight": ["prefill"], "caption": "A cached 2,000-token prefix leaves 1,000 tokens to prefill: TTFT 250 ms." },
    { "bars": [{ "label": "network", "value": 50 }, { "label": "queue", "value": 100 }, { "label": "prefill", "value": 100 }, { "label": "decode", "value": 1667 }], "highlight": ["decode"], "caption": "A small model at 150 tokens per second decodes 250 tokens in about 1,667 ms." }
  ]
}
```

Notice that only the decode bar is large. Cutting prefill makes the first token appear sooner, which matters with streaming, but total time is mostly about output length and output speed. To make a reply finish sooner, write fewer tokens or write them faster.

### Streaming changes what users feel

With streaming (lesson 04), the user starts reading at TTFT. People read at a few words per second, so a stream that produces text faster than reading speed feels responsive even if the total is several seconds. Streaming does not help when your code needs the complete output before acting, such as parsing JSON, so for those features total time is what counts.

## Levers for cost and latency

Each lever moves cost, latency or both, and each has a catch.

```mermaid
flowchart TD
    A["Slow or expensive?"] --> O{"Long outputs?"}
    O -->|yes| O1["Ask for less; cap max tokens"]
    O -->|no| I{"Same long prefix every call?"}
    I -->|yes| I1[Prompt caching]
    I -->|no| U{"Can it wait hours?"}
    U -->|yes| U1[Batch API]
    U -->|no| M{"Easy requests common?"}
    M -->|yes| M1["Route to a smaller model"]
    M -->|no| T["Trim input: retrieval, history"]
```

Notice that the first question is about output. It is the cheapest change to try, it helps both cost and latency, and it is often overlooked.

### Shorter outputs

Ask for exactly what you need: "three bullet points", "a reply under 120 words", "JSON with these four fields". Set max output tokens with margin (lesson 03). Fewer output tokens reduce cost at the higher output price and cut decode time in direct proportion.

### Prompt caching

Many calls start with the same long prefix: the system prompt, tool definitions, a policy document, or a long document the user asks several questions about. **Prompt caching** lets the provider keep the processed prefix for a short time and reuse it on the next call with the same prefix. Providers that offer it typically bill cached input tokens at a large discount and skip most of the prefill work for that part, which cuts TTFT.

The rules that matter in practice, which differ by provider, so check the docs:

- **Only an exact prefix matches.** Put stable content first and variable content (the user's question, timestamps, retrieved passages) last. One changed character early in the prompt breaks the match for everything after it.
- **Caches expire.** Lifetimes are typically minutes, not days, so caching pays off for steady traffic, not one call an hour.
- **Some providers cache automatically; others need you to mark cache points.** Some charge more for the first write into the cache.
- **Usage responses report cached tokens.** Log them to see your real hit rate.

```mermaid
flowchart LR
    P1["System prompt, 1,200"] --> P2["Tools and policy, 800"]
    P2 --> V1["History, 600"]
    V1 --> V2["User message, 400"]
    P2 -.->|"cache point"| C["Cached prefix: 2,000 tokens"]
```

Notice the order: the 2,000 stable tokens come first and can be cached; the 1,000 variable tokens come after the cache point and are billed at the normal rate every time.

### Batching

Not every job needs an answer in seconds. Nightly summaries, bulk classification and evaluation runs can wait. Several providers offer an asynchronous **batch API**: you upload many requests in one file and collect results later, within a stated window such as 24 hours, at a discount. With a hypothetical 50% discount, a nightly job of 20,000 ticket summaries at 2,000 input and 200 output tokens each drops from $180 to $90 a night on the frontier prices above. The catch is the wait, and that failures come back per item, so your code must handle partial results.

### Smaller models and routing

A small, fast model costs a fraction of a frontier model per token in our hypothetical table (about one twelfth), and usually produces tokens faster. Many requests in a real workload are easy: "where is my order?", "reset my password". **Routing** sends easy requests to the small model and hard ones to the large model, using a rule or a cheap classifier. The catch is quality: you must measure the small model on your eval set (lesson 09) per type of request, and watch misroutes.

### Other levers

- **Trim input.** Retrieve fewer, more relevant passages; trim or summarise history (lesson 02).
- **Cache whole responses.** Identical questions can reuse a stored answer with no model call at all (lesson 22).
- **Run independent calls in parallel.** Three independent checks run at the same time take as long as the slowest, not the sum. Parallel calls cost the same but use more rate limit at once.

| Lever | Cost effect | Latency effect | Catch |
|---|---|---|---|
| Shorter outputs | Down, at the output price | Down, in proportion | Too short loses content |
| Prompt caching | Down on cached input | Lower TTFT | Needs stable prefix and steady traffic |
| Batch API | Down (discount) | Hours instead of seconds | Only for work that can wait |
| Smaller model or routing | Way down | Usually down | Quality must be measured |
| Trim input | Down | Lower TTFT | Risk of dropping needed context |
| Response cache | Near zero on hits | Near zero on hits | Only for repeated identical requests |
| Parallel calls | Unchanged | Down for independent steps | More burst load on rate limits |

## Worked example

Fix the support assistant from the opening. Assumptions (prices hypothetical, speeds illustrative):

- 20,000 requests a day, 30 days a month: 600,000 requests.
- Each request: 3,000 input tokens (1,200 system prompt, 800 tool and policy text, 600 history, 400 ticket) and 400 output tokens.
- Frontier model: $3.00 in, $15.00 out, $0.30 cached input per million tokens; 50 output tokens per second.
- Small model: $0.25 in, $1.25 out, $0.025 cached input per million; 150 output tokens per second.
- Network 50 ms, queue 100 ms, prefill 10,000 input tokens per second.

**Step 1: baseline.** $0.009 input + $0.006 output = $0.015 per request, so **$9,000 a month**. Latency: TTFT = 50 + 100 + 3,000 / 10,000 s = 450 ms. Decode = 400 / 50 = 8 s. Total about **8.45 s**.

**Step 2: prompt caching.** Reorder the prompt so the 2,000 stable tokens (system prompt, tools, policy) come first. Assume nearly every request hits the cache, because traffic is steady (in practice, measure the hit rate). Input cost becomes 1,000 × $3 / 1M + 2,000 × $0.30 / 1M = $0.003 + $0.0006 = $0.0036. Per request $0.0096, so **$5,760 a month**. If only uncached tokens need prefill, TTFT drops to 50 + 100 + 100 = 250 ms.

**Step 3: shorter outputs.** Agents only need a draft of about 120 words. The prompt now asks for that, and max tokens drops to 350. Average output falls from 400 to 250 tokens. Output cost: 250 × $15 / 1M = $0.00375. Per request $0.00735, so **$4,410 a month**. Decode: 250 / 50 = 5 s, so total about 5.25 s.

**Step 4: route easy tickets to the small model.** On the eval set, the small model's drafts are rated as good as the frontier model's for order status, password and delivery questions, which are 70% of traffic. A rule-based router handles most cases, with a small-model classifier (300 input tokens, 1 output token) for the rest; to be safe, assume every request pays for the classifier.

- Small model request: 1,000 × $0.25 + 2,000 × $0.025 + 250 × $1.25 = $0.0006125.
- Classifier: 300 × $0.25 + 1 × $1.25 = about $0.000076.
- Blended: 0.7 × $0.0006125 + 0.3 × $0.00735 + $0.000076 ≈ $0.00271 per request, so about **$1,626 a month**.
- Latency for the 70%: decode 250 / 150 ≈ 1.67 s, total about **1.9 s**. The other 30% stay at about 5.25 s.

**Step 5: check the result.** The bill falls from $9,000 to about $1,626 a month, inside the $2,500 budget with room for growth. Most drafts finish in under 2 seconds, and with streaming every draft starts to appear in about a quarter of a second. Each step came from a number in the logs, and each step needs monitoring: cache hit rate, output length and router accuracy.

Here are the monthly totals step by step:

```anim
{
  "type": "bars",
  "title": "Monthly cost after each change (hypothetical prices)",
  "unit": "$/month",
  "max": 9000,
  "frames": [
    { "bars": [{ "label": "baseline", "value": 9000 }], "caption": "Frontier model, 3,000 in and 400 out per request: $9,000." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }], "highlight": ["+ caching"], "caption": "Caching the 2,000-token stable prefix: $5,760." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }, { "label": "+ shorter", "value": 4410 }], "highlight": ["+ shorter"], "caption": "Shorter drafts, 250 output tokens: $4,410." },
    { "bars": [{ "label": "baseline", "value": 9000 }, { "label": "+ caching", "value": 5760 }, { "label": "+ shorter", "value": 4410 }, { "label": "+ routing", "value": 1626 }], "highlight": ["+ routing"], "caption": "70 percent of requests on the small model: about $1,626." }
  ]
}
```

Notice that the biggest single saving came from routing, but it was also the change with the most quality risk. Caching and shorter outputs were nearly free in quality terms, so they came first.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Frontier model for everything | Best quality on hard cases | Highest cost; slower output | Low volume, or hard tasks throughout |
| Small model for everything | Cheapest and fastest | Quality drops on hard cases | Simple, well-measured tasks |
| Routing between models | Most of the savings, most of the quality | Router errors; two models to evaluate | Mixed workloads with many easy requests |
| Prompt caching | Cheaper input, faster first token | Prompt order constraints; cache misses | Long stable prefixes, steady traffic |
| Batch API | Discounted bulk work | Results take hours; partial failures | Offline jobs |
| Streaming | Fast perceived response | Validation only after the end | Text read by people |

Failure modes to plan for:

- **Silent cache misses.** A timestamp or user name added to the top of the system prompt breaks caching for every call. Watch the cached-token count in usage logs and alert when the hit rate drops.
- **Output creep.** Prompt edits make replies longer over time, and cost and latency rise together. Track average output tokens per feature.
- **Runaway loops.** A retry loop or an agent that calls the model repeatedly can spend a day's budget in an hour. Set per-request and per-day token budgets in your helper.
- **Averages hiding tails.** Mean latency looks fine while p95 is terrible. Report percentiles.
- **Price or model changes.** Prices, discounts and model lines change. Keep prices in configuration and recompute estimates when they change.

## Common mistakes

- **Estimating with input tokens only:** output is priced several times higher and can dominate. Always count both, using real averages from logs.
- **Multiplying the first chat turn by the number of turns:** history is resent every turn, so cumulative input grows much faster. Sum the turns, or cap history.
- **Putting variable content at the start of the prompt:** it breaks prefix caching for everything after it. Put stable content first and per-request content last.
- **Optimising prefill when decode dominates:** a faster first token does not shorten an 8-second generation. Cut output length or use a faster model.
- **Switching to a cheaper model without evals:** savings look great until quality drops on the hard cases. Measure each request type on an eval set before routing.
- **No budget guards:** a bug or loop can spend thousands before anyone notices. Enforce token budgets per request, per user and per day.

## In an interview

Cost and latency come up in almost every LLM design question: "What will this cost at 1 million requests a day?", "How do you get responses under 2 seconds?" or "The bill tripled. Where do you look?"

A strong answer writes the formulas, states assumptions (tokens in and out, hypothetical prices, output speed), computes per request and per month, and separates TTFT from total time. It then names levers in order of risk: shorter outputs, prompt caching, batch for offline work, routing to smaller models with evals, and trimming input, each with its catch.

Likely follow-ups:

- **"Why is output more expensive than input?"** Output tokens are produced one at a time in the decode phase, which uses the hardware less efficiently than processing input in parallel during prefill, and providers price accordingly.
- **"Your p95 latency is 4 times your median. Why?"** Long outputs on some requests, queueing at busy times, cache misses or retries. Break latency into TTFT and decode per request to see which.
- **"How do you stop one user from running up the bill?"** Per-user and per-day token budgets in the helper or gateway, rate limits, and max tokens per call.

## Practice

1. A feature sends 1,500 input tokens and receives 500 output tokens per request, 50,000 times a day, on the frontier model at the hypothetical prices above. What does it cost per month (30 days), and what share is output?

> [!TIP]
> **Answer:** Per request: 1,500 × $3 / 1M = $0.0045, plus 500 × $15 / 1M = $0.0075, total $0.012. Per month: $0.012 × 50,000 × 30 = $18,000. Output is $0.0075 / $0.012 = 62.5% of the cost.

2. A model's TTFT is 600 ms and it produces 80 output tokens per second. How long does a 320-token answer take in total? What would halving the output length do?

> [!TIP]
> **Answer:** 0.6 s + 320 / 80 s = 0.6 + 4.0 = 4.6 s. Halving the output to 160 tokens gives 0.6 + 2.0 = 2.6 s, a 43% cut in total time, while TTFT stays the same.

3. A chatbot's system prompt is 2,000 tokens and each turn adds 100 user tokens and 300 assistant tokens. Ignoring caching, how many input tokens does a 6-turn conversation use in total?

> [!TIP]
> **Answer:** Turn *k* sends 2,000 + 400 × (*k* − 1) + 100 input tokens. The sum over 6 turns is 6 × 2,100 + 400 × (0 + 1 + 2 + 3 + 4 + 5) = 12,600 + 6,000 = 18,600 input tokens.

## Recap

- Cost = input tokens × input price + output tokens × output price; output is usually priced several times higher.
- Watch hidden multipliers: resent chat history, multi-step pipelines, retries, hidden reasoning tokens and tool definitions.
- Latency ≈ TTFT + output tokens ÷ output speed; TTFT is network, queue and prefill.
- Decode usually dominates total time, so shorter outputs and faster models help most.
- Prompt caching cuts input cost and TTFT when a long, stable prefix comes first and traffic is steady.
- Batch APIs discount work that can wait; routing sends easy requests to smaller models, after evals.
- Measure per feature from usage logs, report percentiles, and set token budgets.

## Further reading

- [Prompt caching (Anthropic documentation)](https://platform.claude.com/docs/en/build-with-claude/prompt-caching): explicit cache points, lifetimes and how cached tokens are reported.
- [Prompt caching (OpenAI documentation)](https://developers.openai.com/api/docs/guides/prompt-caching): automatic prefix caching and how to structure prompts for it.
- [Batch API (OpenAI documentation)](https://developers.openai.com/api/docs/guides/batch): one provider's asynchronous batch interface for work that can wait.
- [Efficiently Scaling Transformer Inference (Pope et al.)](https://arxiv.org/abs/2211.05102): why prefill and decode have different costs, and the latency and throughput trade-offs of serving.
- [PagedAttention (Kwon et al.)](https://arxiv.org/abs/2309.06180): how a serving system batches many requests efficiently, which shapes the speeds and prices you see.
