---
title: "Cost and latency calculator"
slug: "03-cost-latency-calculator"
number: 3
afterLesson: "05-cost-and-latency"
summary: "Model cost per request and per month, time to first token and total latency, and see what caching and batching save."
estimatedMinutes: 30
status: "review"
---

## Goal

Two numbers decide whether an LLM feature survives contact with production: what it costs per month and how long users wait. Both follow from token counts with simple arithmetic. In this lab you will:

- compute input cost, output cost and monthly cost for one request type;
- compute **time to first token** (TTFT) and total latency from prefill and decode speeds;
- compare five levers: prompt caching, shorter answers, a different model tier, offline batch jobs, and a combination;
- find the cache hit rate below which caching costs you money;
- see which part of the request dominates latency as inputs and outputs grow.

This lab goes with [Cost and latency](../../lessons/05-cost-and-latency/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/03-cost-latency-calculator
python3 calc.py --help
```

> [!IMPORTANT]
> Every price in this lab is **hypothetical** and every speed is **illustrative**. They are round numbers chosen so you can check the arithmetic by hand. Before you make a decision, plug in your provider's current prices and latencies you measured yourself.

The two model tiers:

| Tier | Input $ / 1M tokens | Output $ / 1M tokens | Prefill speed | Decode speed |
|---|---|---|---|---|
| small | 0.20 | 0.80 | 20,000 tok/s | 150 tok/s |
| large | 3.00 | 15.00 | 5,000 tok/s | 50 tok/s |

The default request is a support assistant: a 3,000-token shared prefix (instructions, examples, tool definitions), 1,000 tokens of per-request input, and a 400-token answer, 50,000 times a day.

```mermaid
flowchart LR
    Q["Request sent"] --> O["Overhead: 300 ms"]
    O --> P["Prefill: input / prefill speed"]
    P --> F["First token (TTFT)"]
    F --> D["Decode: output / decode speed"]
    D --> E["Last token"]
```

The formulas:

- `TTFT = overhead + uncached input tokens / prefill speed`
- `total = TTFT + output tokens / decode speed`
- `cost = input tokens x input price + output tokens x output price`
- With caching, cached prefix tokens cost 0.1x the input price and skip prefill. On a cache miss, the prefix is written to cache at 1.25x. Both multipliers are hypothetical; providers differ, and some do not charge for writes.

## Steps

1. **Run the default scenario table.**

   ```bash
   python3 calc.py
   ```

   ```text
   model=small (hypothetical: $0.20 in / $0.80 out per 1M tokens, prefill 20,000 tok/s, decode 150 tok/s)
   request: prefix 3,000 + input 1,000 -> output 400 tokens; 50,000 requests/day (1,500,000/month)

   scenario                        in $/req out $/req   $/month vs base  TTFT ms  total ms
   ---------------------------------------------------------------------------------------
   baseline                         0.00080   0.00032    $1,680   1.00x      500      3167
   prompt caching (90% hit)         0.00033   0.00032      $974   0.58x      365      3032
   shorter answer (150)             0.00080   0.00012    $1,380   0.82x      500      1500
   large model                      0.01200   0.00600   $27,000  16.07x     1100      9100
   batch (50% off, offline)         0.00040   0.00016      $840   0.50x    hours     hours
   caching + shorter answer         0.00033   0.00012      $674   0.40x      365      1365

   vs base = cost as a multiple of baseline; batch jobs finish within hours, not interactively
   ```

   Check the baseline by hand: 4,000 input tokens x $0.20 / 1M = $0.0008, and 400 output tokens x $0.80 / 1M = $0.00032. Input is 10 times larger than output but only 2.5 times the cost, because output tokens cost 4 times as much.

   Now look at latency. TTFT is 500 ms, but the answer takes 3.2 s, and 2.7 s of that is decoding 400 tokens at 150 tokens per second. Caching cuts cost by 42% but saves only 135 ms. A shorter answer halves the wait.

2. **Switch to the large tier.**

   ```bash
   python3 calc.py --model large
   ```

   ```text
   scenario                        in $/req out $/req   $/month vs base  TTFT ms  total ms
   ---------------------------------------------------------------------------------------
   baseline                         0.01200   0.00600   $27,000   1.00x     1100      9100
   prompt caching (90% hit)         0.00494   0.00600   $16,402   0.61x      560      8560
   shorter answer (150)             0.01200   0.00225   $21,375   0.79x     1100      4100
   small model                      0.00080   0.00032    $1,680   0.06x      500      3167
   batch (50% off, offline)         0.00600   0.00300   $13,500   0.50x    hours     hours
   caching + shorter answer         0.00494   0.00225   $10,778   0.40x      560      3560
   ```

   (Header lines omitted.) No prompt trick comes close to choosing the right tier: the small model is 6% of the cost. But the table does not show quality. You only know whether the small model is good enough after you run an eval (lab 5).

3. **Sweep the answer length.**

   ```bash
   python3 calc.py --sweep output
   ```

   ```text
   sweep of output tokens (no caching)

    output tok  $/request    $/month  TTFT ms  total ms
   ----------------------------------------------------
            50    0.00084     $1,260      500       833
           100    0.00088     $1,320      500      1167
           200    0.00096     $1,440      500      1833
           400    0.00112     $1,680      500      3167
           800    0.00144     $2,160      500      5833
         1,600    0.00208     $3,120      500     11167
         3,200    0.00336     $5,040      500     21833
   ```

   TTFT does not move. Total latency grows by 6.7 ms per output token. Streaming hides some of that from users, because they start reading at the first token, but the request still holds a connection and a slot on the server for the full time.

## Break it

1. **Cache with a low hit rate.**

   ```bash
   python3 calc.py --cache-hit 0.1
   ```

   ```text
   scenario                        in $/req out $/req   $/month vs base  TTFT ms  total ms
   baseline                         0.00080   0.00032    $1,680   1.00x      500      3167
   prompt caching (10% hit)         0.00088   0.00032    $1,802   1.07x      485      3152
   ```

   (Rows shortened.) With a 1.25x write price, a cache that rarely hits makes every miss more expensive. Break-even is where `h x 0.1 + (1 - h) x 1.25 = 1`, so `h` is about 22%. Hit rates fall when the prefix changes between requests: a timestamp at the top of the system prompt, tools listed in a random order, or traffic too sparse to keep the cache warm.

2. **Let answers run long.**

   ```bash
   python3 calc.py --output-tokens 2000
   ```

   ```text
   scenario                        in $/req out $/req   $/month vs base  TTFT ms  total ms
   baseline                         0.00080   0.00160    $3,600   1.00x      500     13833
   prompt caching (90% hit)         0.00033   0.00160    $2,894   0.80x      365     13698
   shorter answer (150)             0.00080   0.00012    $1,380   0.38x      500      1500
   ```

   (Rows shortened.) Output now dominates both cost and latency. Caching saves only 20%. A length limit, or a prompt that asks for a short answer, saves 62% and turns a 14-second wait into 1.5 seconds.

3. **Stuff the context.**

   ```bash
   python3 calc.py --sweep input
   ```

   ```text
     input tok  $/request    $/month  TTFT ms  total ms
   ----------------------------------------------------
           500    0.00102     $1,530      475      3142
         2,000    0.00132     $1,980      550      3217
         8,000    0.00252     $3,780      850      3517
        32,000    0.00732    $10,980     2050      4717
        64,000    0.01372    $20,580     3650      6317
       128,000    0.02652    $39,780     6850      9517
   ```

   Pasting a whole 128,000-token document into every request costs 26 times the 500-token version and adds over 6 seconds before the first token. This model is linear. Real prefill time grows faster than linear at long lengths, because attention compares every token with every other one. Retrieval (sending the relevant 2,000 tokens) is usually both cheaper and faster.

## Questions

1. In the baseline, input tokens are 91% of the tokens but what share of the cost?
2. Why does prompt caching barely change total latency in step 1? When would it cut latency a lot? (Try `python3 calc.py --prefix-tokens 60000`.)
3. A batch discount halves the cost. Which features in a typical product could accept results hours later?
4. Your PM proposes moving from the small to the large tier "for quality". Using step 2, what would you ask for before agreeing?
5. Rewrite the cache break-even formula for a provider that does not charge extra for cache writes. What is the break-even hit rate now?

## Solution notes

1. Input is $0.0008 of $0.00112, so 71% of the cost. Output tokens are fewer but 4 times the price.
2. In step 1, decode takes 2.7 of 3.2 seconds, and caching does not change decoding. With a 60,000-token prefix, prefill dominates: TTFT drops from 3,350 ms to 650 ms at a 90% hit rate, and cost falls to 0.25x. Caching helps most for long, stable prefixes: big system prompts, few-shot examples, tool definitions, or a document many questions are asked about.
3. Nightly summaries, tagging or classifying a backlog, generating embeddings for a corpus, running eval suites, and drafting content that a human reviews later. Anything a user waits for on screen cannot use it.
4. An eval showing the quality difference on your own task, in numbers. Then the trade: the large tier costs about 16 times more (about $25,000 more per month here) and is about 3 times slower. Ask whether routing only the hard requests to the large model gets most of the quality for a fraction of the cost.
5. Without a write premium, cost is `h x 0.1 + (1 - h) x 1.0`, which is below 1.0 for any `h > 0`. Caching then never costs more, and the only question is how much it saves.

Further reading:

- Your provider's pricing page and its prompt caching documentation. Prices, cache multipliers, minimum cacheable lengths and cache lifetimes differ between providers and change often.
- [Efficient Memory Management for Large Language Model Serving with PagedAttention](https://arxiv.org/abs/2309.06180): Kwon et al. (2023), useful background on why prefill and decode behave differently on the server.
