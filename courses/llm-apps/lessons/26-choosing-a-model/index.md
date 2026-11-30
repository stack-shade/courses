---
title: "Choosing a model"
slug: "26-choosing-a-model"
number: 26
module: "models-and-shipping"
summary: "Pick a model by testing candidates on your own eval set, weighing capability against cost, latency, context and licence, and reading benchmark claims with care."
objectives:
  - "Compare models on your own eval set"
  - "Weigh open-weight against hosted models"
  - "Read a benchmark claim critically"
prerequisites: ["05-cost-and-latency", "09-evaluating-llm-output"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Holistic Evaluation of Language Models (Liang et al., 2022)"
    url: "https://arxiv.org/abs/2211.09110"
  - title: "Chatbot Arena: An Open Platform for Evaluating LLMs by Human Preference (Chiang et al., 2024)"
    url: "https://arxiv.org/abs/2403.04132"
  - title: "A Careful Examination of Large Language Model Performance on Grade School Arithmetic (Zhang et al., 2024)"
    url: "https://arxiv.org/abs/2405.00332"
  - title: "Model Cards for Model Reporting (Mitchell et al., 2018)"
    url: "https://arxiv.org/abs/1810.03993"
---

## Why this matters

A team builds a support ticket router. It reads each incoming ticket and picks one of 12 queues. They prototype with the most capable model they can find, because it tops a public leaderboard. It works well. Then the bill arrives.

The router handles 2 million tickets a month. Each ticket is about 900 input tokens and 60 output tokens. At a hypothetical price of $10 per million input tokens and $30 per million output tokens, that is about $0.011 per ticket, or **$21,600 a month**. The p95 latency is 2.1 seconds, and the product team wanted under 1.5 seconds.

A mid-sized model at a hypothetical $1 and $4 per million tokens would cost **$2,280 a month**. Is it good enough? Nobody knows. The team never measured the big model's accuracy either. They only knew it "felt right" on a dozen examples, and that it scored well on benchmarks that test maths olympiad problems and graduate science questions, not ticket routing.

This lesson is about replacing that guess with a measurement. You will pick candidates, run them on your own eval set, put error bars on the result, and price the whole system, including the cost of the model's mistakes.

## Mental model

Think of choosing a model like hiring for a specific job. A CV (the benchmark table) tells you who to interview. It does not tell you who to hire. The interview is a work sample on your actual task, and the offer depends on salary (cost), availability (latency and rate limits) and contract terms (licence and data handling).

```mermaid
flowchart LR
    R["Requirements and hard limits"] --> S["Shortlist from benchmarks and docs"]
    S --> E["Run your eval set"]
    E --> P["Price the whole system"]
    P --> D{"Meets every target?"}
    D -->|yes| C["Choose cheapest that passes"]
    D -->|no| T["Change prompt, retrieval or task split"]
    T --> E
    C --> M["Re-run evals when models change"]
```

Notice where public benchmarks sit: at the shortlist step, not the decision step. The decision comes from your eval set, and it repeats. Providers update models, prices change, and new open-weight models appear every few months, so the choice is never final.

Three rules follow from this picture:

1. **Hard limits first.** Some requirements are yes or no: the data cannot leave your network, the model must accept images, the context must hold a 200-page contract. Filter on these before you measure anything.
2. **Measure on your task.** A model that is better on average can be worse on your task.
3. **Pick the cheapest model that passes.** Once a model meets your quality and latency targets, extra capability is cost you pay for nothing.

## What to compare

Capability is one column of many. Here is what a model comparison usually covers, and how to measure each item.

| Dimension | What it means | How to measure |
|---|---|---|
| Task quality | Pass rate on your eval set | Run every candidate on the same cases with the same grader |
| Cost | Price per input and output token, plus your token counts | Tokens per request × hypothetical or quoted price × volume |
| Latency | Time to first token (TTFT) and output tokens per second | Load test at your real prompt sizes, record p50 and p95 |
| Context window | Maximum tokens per request, and quality near the limit | Test long inputs, not only the advertised number |
| Features | Tool calling, structured output, images, streaming | Check docs, then test with your schemas |
| Limits | Rate limits, quotas, regions, uptime commitments | Provider docs and contract |
| Licence and data | Can you use outputs commercially, is data retained or trained on | Licence text and data processing terms |

Two of these deserve more detail.

### Latency is two numbers

From lesson 5, a response's latency is roughly TTFT plus output tokens divided by decode speed. A model with 300 ms TTFT and 50 tokens per second needs 300 + 60 / 50 × 1,000 = 1,500 ms to write 60 tokens. For a router that writes 60 tokens, TTFT dominates. For a model that writes 800-token answers, decode speed dominates. Measure both at your real prompt length, because TTFT grows with input size.

### The context window is a ceiling, not a guarantee

A model that accepts 128,000 tokens may still miss facts buried in the middle of a long input. If your feature relies on long context, put a test in your eval set where the key fact sits at different depths of a long document, and check the pass rate at each depth. Often, retrieving the right 4,000 tokens (lesson 15) beats sending 100,000.

## Hosted versus open-weight models

There are three common ways to get a model:

- **Hosted, closed weights.** You call a provider's API. You cannot download the model.
- **Open weights, hosted by someone else.** The weights are public, and an inference provider runs them for you behind an API.
- **Open weights, self-hosted.** You download the weights and run them on your own hardware, with a runtime such as llama.cpp, Ollama or vLLM (lessons 27 and 28).

"Open weights" means you can download the trained parameters. It does not always mean open source. Licences vary: some allow any use, some restrict commercial use above a certain size, and some restrict using outputs to train other models. Read the licence before you build on a model.

```mermaid
flowchart TD
    Q1{"Must data stay on your network?"} -->|yes| SH["Self-host open weights"]
    Q1 -->|no| Q2{"Volume high and steady?"}
    Q2 -->|no| H["Hosted API"]
    Q2 -->|yes| Q3{"Team can run GPUs on call?"}
    Q3 -->|no| OH["Open weights via a provider"]
    Q3 -->|yes| CMP["Compare self-host cost with API cost"]
```

Notice that capability is not in this tree. It is a separate filter: if no open-weight model passes your eval, the tree does not matter. If several do, the tree decides how you run them.

The trade-off in plain terms:

- **Hosted APIs** give you the strongest models with no infrastructure, and you pay per token. Your cost scales linearly with traffic, and the provider controls model updates and deprecation dates.
- **Self-hosting** gives you control over data, versions and latency, and fixed cost per GPU-hour. It only pays off when the GPUs stay busy. A GPU you rent for 24 hours a day but use for 3 costs eight times more per token than its full-load price.

A rough break-even check: if a GPU you rent at a hypothetical $2 per hour sustains 1,500 output tokens per second for your workload at full load, it produces 5.4 million tokens per hour, or about $0.37 per million output tokens. At 25% average utilisation, that becomes about $1.48 per million. Compare that with the API price for a model of similar quality on your eval, and add the engineering time to run it.

## Reading benchmarks with care

Public benchmarks are useful for building a shortlist. They are a poor tool for the final decision. Here is why.

### Contamination

A benchmark is a fixed set of questions with known answers, often published on the web. Language models are trained on large web crawls. If the questions, or their answers, end up in the training data, the model can score well by recall instead of skill. This is **benchmark contamination**.

```mermaid
flowchart LR
    B["Benchmark published online"] --> W["Copied to forums, repos, blogs"]
    W --> CR["Web crawl"]
    CR --> TD["Training data"]
    TD --> M["Model memorises answers"]
    M --> S["Score rises, skill unchanged"]
```

Notice that nobody has to cheat for this to happen. Contamination can be accidental, and it is hard to rule out from outside because training data is rarely published in full.

One way researchers test for it is to write a fresh set of questions in the same style and difficulty, then compare scores. Zhang et al. (2024) did this for grade-school maths: they wrote a new set of about 1,200 problems matched to a popular benchmark and found that several models scored noticeably lower on the new set, which is consistent with some memorisation of the original. Other models showed little gap. The point is not that benchmarks are useless. It is that a high score on an old public test is weaker evidence than it looks.

### Other ways benchmark numbers mislead

- **Saturation.** When the best models all score above 90%, the remaining gap is often label noise in the benchmark itself.
- **Prompt sensitivity.** Scores move with the prompt template, the number of examples shown, and how the answer is extracted. Two reports of "the same" benchmark may not be comparable.
- **Self-reported setups.** A vendor's table may use a different template, more attempts per question, or a different grader than the table it compares against.
- **Task mismatch.** A maths benchmark says little about whether a model follows your JSON schema or your refund policy.
- **Preference leaderboards.** Leaderboards built from human votes between two answers, such as Chatbot Arena (Chiang et al., 2024), measure what users prefer in open chat. Style and length can sway votes. That is a real signal, but it is not your task.

### Questions to ask of any benchmark claim

1. What exactly does the benchmark test, and how close is that to my task?
2. Is the test set public, and how old is it? Is there a fresh or held-out version?
3. Which prompt template, number of attempts and grader were used? Are all models run the same way?
4. How large is the test set? A 2-point gap on 200 questions is within noise.
5. Who ran it? Independent, reproducible evaluations, such as HELM (Liang et al., 2022), are stronger than a single vendor table.

## Building your own comparison

Your eval set from lessons 9 and 10 is the core tool. To compare models with it:

- **Same cases, same grader.** Every model sees the same inputs and is scored the same way. Store per-case results, not just a total.
- **Adapt the prompt fairly.** Models respond differently to the same prompt. Give each candidate a short, equal amount of prompt tuning, or you will measure your prompt, not the model.
- **Put error bars on pass rates.** On 400 cases, a 90% pass rate has a 95% interval of roughly ±3 points.
- **Compare paired results.** Because both models answer the same cases, look at the cases where they disagree. A paired bootstrap resamples cases and asks how often model A beats model B.

```python
import math
import random


def wilson(passes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a pass rate."""
    p = passes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return centre - half, centre + half


def paired_bootstrap(a: list[int], b: list[int], rounds: int = 10_000, seed: int = 0) -> float:
    """Share of resamples in which model A passes more cases than model B."""
    rng = random.Random(seed)
    n = len(a)
    wins = 0
    for _ in range(rounds):
        idx = [rng.randrange(n) for _ in range(n)]
        if sum(a[i] - b[i] for i in idx) > 0:
            wins += 1
    return wins / rounds


# both pass 350, only A passes 26, only B passes 16, both fail 8
model_a = [1] * 350 + [1] * 26 + [0] * 16 + [0] * 8   # 376/400 = 94.0%
model_b = [1] * 350 + [0] * 26 + [1] * 16 + [0] * 8   # 366/400 = 91.5%
for name, r in [("A", model_a), ("B", model_b)]:
    lo, hi = wilson(sum(r), len(r))
    print(f"{name}: {sum(r) / len(r):.1%}  95% CI {lo:.1%} to {hi:.1%}")
print(f"P(A beats B) = {paired_bootstrap(model_a, model_b):.2f}")
```

Running it prints:

```text
A: 94.0%  95% CI 91.2% to 95.9%
B: 91.5%  95% CI 88.4% to 93.9%
P(A beats B) = 0.93
```

The intervals overlap, and A beats B in 93% of resamples. That is suggestive, not conclusive. The two models disagree on only 42 of 400 cases, and those 42 cases carry all the information. If the decision matters, add more cases of the kind they disagree on.

## Worked example

Back to the ticket router. The requirements are: at least 90% routing accuracy, p95 latency under 1.5 s, 2 million tickets a month, and no restriction on where data is processed. A wrong route costs a support agent time to move the ticket. Assume (illustratively) that costs $0.10 per mistake.

**Step 1: shortlist.** From docs and benchmark tables, pick three candidates: model A (a frontier hosted model), model B (a mid-sized hosted model) and model C (a small open-weight model served by a provider). Prices are hypothetical, per million tokens.

| Model | Input price | Output price | p95 latency |
|---|---|---|---|
| A | $10 | $30 | 2.1 s |
| B | $1 | $4 | 0.9 s |
| C | $0.20 | $0.60 | 0.4 s |

**Step 2: run the eval set.** The team has 400 labelled tickets, sampled from real traffic and including the hard cases from last quarter's misroutes. Each model gets the same prompt, tuned for 30 minutes per model.

```anim
{
  "type": "table",
  "title": "Three models on 400 ticket cases",
  "columns": ["model", "pass rate", "95% CI", "p95 latency", "verdict"],
  "frames": [
    { "rows": [["A", "-", "-", "-", "-"], ["B", "-", "-", "-", "-"], ["C", "-", "-", "-", "-"]], "caption": "Same 400 cases, same grader, for every model." },
    { "rows": [["A", "94.0%", "91.2-95.9", "2.1 s", "-"], ["B", "-", "-", "-", "-"], ["C", "-", "-", "-", "-"]], "highlightRows": [0], "caption": "A is the most accurate but misses the latency target." },
    { "rows": [["A", "94.0%", "91.2-95.9", "2.1 s", "too slow"], ["B", "91.5%", "88.4-93.9", "0.9 s", "-"], ["C", "-", "-", "-", "-"]], "highlightRows": [1], "caption": "B passes 91.5% at 0.9 s." },
    { "rows": [["A", "94.0%", "91.2-95.9", "2.1 s", "too slow"], ["B", "91.5%", "88.4-93.9", "0.9 s", "-"], ["C", "84.0%", "80.1-87.3", "0.4 s", "too weak"]], "highlightRows": [2], "caption": "C is fast but well below 90%." },
    { "rows": [["A", "94.0%", "91.2-95.9", "2.1 s", "too slow"], ["B", "91.5%", "88.4-93.9", "0.9 s", "passes"], ["C", "84.0%", "80.1-87.3", "0.4 s", "too weak"]], "highlight": [[1, 4]], "caption": "Only B meets both targets." }
  ]
}
```

Notice that B's interval dips below 90%. The point estimate passes, but the team should watch it in production and grow the eval set where B fails.

**Step 3: price the whole system.** Per request, the token cost is input tokens × input price plus output tokens × output price:

- A: 900 × $10 / 1M + 60 × $30 / 1M = $0.0108. Times 2M tickets: **$21,600** a month.
- B: 900 × $1 / 1M + 60 × $4 / 1M = $0.00114. Times 2M: **$2,280**.
- C: 900 × $0.20 / 1M + 60 × $0.60 / 1M = $0.000216. Times 2M: **$432**.

Now add mistakes. Error rate × 2M tickets × $0.10:

- A: 6.0% → 120,000 errors → $12,000.
- B: 8.5% → 170,000 errors → $17,000.
- C: 16.0% → 320,000 errors → $32,000.

```anim
{
  "type": "bars",
  "title": "Monthly cost: tokens plus mistakes",
  "unit": "USD per month",
  "frames": [
    { "bars": [{ "label": "A tokens", "value": 21600 }, { "label": "B tokens", "value": 2280 }, { "label": "C tokens", "value": 432 }], "caption": "On token cost alone, C looks fifty times cheaper than A." },
    { "bars": [{ "label": "A total", "value": 33600 }, { "label": "B total", "value": 19280 }, { "label": "C total", "value": 32432 }], "highlight": ["B total"], "caption": "Add $0.10 per misroute and B is cheapest overall." },
    { "bars": [{ "label": "A total", "value": 81600 }, { "label": "B total", "value": 87280 }, { "label": "C total", "value": 160432 }], "highlight": ["A total"], "caption": "At $0.50 per misroute, A becomes cheapest in total." }
  ]
}
```

Notice how the answer flips with the cost of a mistake. At $0.10 per error, B wins with $19,280 against A's $33,600 and C's $32,432. At $0.50 per error, A wins on cost (it still fails the latency target). The cheapest model per token is the most expensive system when mistakes are costly.

**Step 4: decide.** Choose B. It meets both targets and has the lowest total cost at the assumed error cost. Record the decision with the eval results, the prices and the date, so it can be repeated.

**Step 5: consider a cascade.** One more option: send each ticket to C first, and pass it to B only when C's confidence is low. If C is confident on 70% of tickets and is 97% accurate on those, the cascade could cut token cost further. That is a hypothesis, not a result. Test it on the same eval set before you build it.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Frontier hosted model | Highest capability, no infrastructure | Highest price per token, higher latency | The task is hard and volume is modest |
| Small hosted model | Low cost, low latency | Lower ceiling on hard cases | Evals show it passes; high volume |
| Open weights via a provider | Lower price, choice of providers, no lock-in to one vendor | Fewer features, quality varies by host | A suitable open model passes your evals |
| Self-hosted open weights | Data control, fixed versions, no per-token fee | GPUs, on-call, utilisation risk | Data rules require it, or volume keeps GPUs busy |
| Cascade of small then large | Pays for the large model only when needed | Two prompts to maintain, routing errors | Most requests are easy and confidence is reliable |

Failure modes to plan for:

- **Silent model updates.** A hosted model alias can change behaviour when the provider updates it. Pin a dated version where the provider offers one, and re-run evals before you move.
- **Deprecation.** Providers retire models. Keep your prompts and evals portable, so moving to a new model is a day of testing, not a rewrite.
- **Eval overfitting.** If you tune prompts against the same 400 cases for months, scores rise while real quality does not. Keep a held-out slice you rarely look at.
- **Single-vendor outage.** If one provider is down, so is your feature. A tested fallback model (lesson 22) limits the damage.

## Common mistakes

- **Choosing by leaderboard rank:** benchmarks rarely match your task and may be contaminated. Use them only to build a shortlist, then run your own eval set.
- **Testing on a dozen hand-picked examples:** a dozen cases cannot separate a 91% model from a 94% one. Use a few hundred cases with confidence intervals.
- **Comparing token prices instead of system cost:** a cheap model that makes more mistakes can cost more in total. Price tokens, retries and the cost of errors together.
- **Ignoring latency at real prompt sizes:** TTFT grows with input length, so a demo with short prompts hides it. Load test with production-sized inputs and report p95.
- **Skipping the licence:** some open-weight licences restrict commercial use or using outputs to train other models. Read the licence before you build on the model.
- **Treating the choice as permanent:** models and prices change every few months. Keep a scripted comparison you can re-run in an afternoon.

## In an interview

This comes up as "Which model would you use for this?" or "How would you cut the cost of this feature?" A weak answer names a model. A strong answer names a process.

A strong answer covers: hard constraints first (data residency, modality, context size); a shortlist from docs and benchmarks with their caveats; an eval set drawn from real traffic; pass rate with confidence intervals and paired comparison; latency at p95 at real prompt sizes; total cost including errors; and a plan to re-evaluate when models change.

Likely follow-ups:

- **"The vendor's benchmark says model X is best. Why not use it?"** The benchmark may not match the task, may be contaminated, and may use a different setup. It earns a place on the shortlist, not the job.
- **"Your eval shows 92% versus 90%. Is that real?"** On 400 cases, each interval is about ±3 points, so it is probably noise. Look at paired disagreements and add cases.
- **"When would you self-host?"** When data rules require it, or when steady volume keeps GPUs busy enough that per-token cost beats the API, and the team can run it.

## Practice

1. Model P costs a hypothetical $3 per million input tokens and $15 per million output tokens. Each request uses 2,000 input and 400 output tokens. What is the monthly token cost at 500,000 requests?

> [!TIP]
> **Answer:** Per request: 2,000 × $3 / 1M = $0.006, plus 400 × $15 / 1M = $0.006, so $0.012. Times 500,000 is $6,000 a month.

2. On 200 eval cases, model Q passes 180 and model R passes 184. Should you switch to R for quality? What would you look at next?

> [!TIP]
> **Answer:** Not on this evidence. 90% versus 92% on 200 cases is within noise; each interval is roughly ±4 points. Look at the paired disagreements: how many cases each passes that the other fails, and what kind they are. Add more cases of those kinds and re-run.

3. A vendor reports a new model scoring 96% on a five-year-old public maths benchmark. List three reasons to doubt that this predicts performance on your invoice extraction task.

> [!TIP]
> **Answer:** The task is different (maths, not extraction into a schema). The test set is old and public, so it may be in the training data. The vendor's prompt template, number of attempts and grader may differ from other reported numbers. Run your own extraction eval.

## Recap

- Filter on hard limits first: data location, modality, context size, licence.
- Use public benchmarks to build a shortlist, never to make the final choice.
- Benchmarks can be contaminated, saturated, prompt-sensitive and unrelated to your task.
- Compare candidates on your own eval set with the same cases and grader, with confidence intervals and paired comparison.
- Price the whole system: tokens, latency, and the cost of the model's mistakes.
- Choose the cheapest model that meets every target, and record why.
- Re-run the comparison when models, prices or your traffic change.

## Further reading

- [Holistic Evaluation of Language Models (Liang et al.)](https://arxiv.org/abs/2211.09110): an evaluation framework that measures many models on many scenarios and metrics under the same setup.
- [Chatbot Arena (Chiang et al.)](https://arxiv.org/abs/2403.04132): how a pairwise human-preference leaderboard works, and what it does and does not measure.
- [A Careful Examination of LLM Performance on Grade School Arithmetic (Zhang et al.)](https://arxiv.org/abs/2405.00332): a fresh, matched test set used to look for benchmark contamination.
- [Model Cards for Model Reporting (Mitchell et al.)](https://arxiv.org/abs/1810.03993): what a model's documentation should state about intended use, evaluation and limits.
