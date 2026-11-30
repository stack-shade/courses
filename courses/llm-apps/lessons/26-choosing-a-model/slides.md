---
title: "Choosing a model"
subtitle: "Module 6: Models, serving and shipping"
---

<!-- layout: title -->
# Choosing a model
Measure on your task, price the whole system, then pick the cheapest that passes.

???
In this lesson we replace "this model feels best" with a measurement. We will compare candidates on our own eval set, put error bars on the results, and include latency, licence and the cost of mistakes in the decision.

---

<!-- layout: numbers -->
# A router that felt right
- **2 million** tickets a month
- **$21,600 a month** on a frontier model (hypothetical prices)
- **2.1 s** p95 latency against a 1.5 s target
- **0** measurements of its accuracy

???
A team built a ticket router on the top model of a leaderboard. It looked good on a dozen examples. Then the bill and the latency numbers came in, and nobody could say whether a cheaper model would do the same job, because nobody had measured.

---

<!-- layout: diagram -->
# Benchmarks shortlist, your evals decide
```mermaid
flowchart LR
    R["Hard limits"] --> S["Shortlist"]
    S --> E["Your eval set"]
    E --> P["Price whole system"]
    P --> D{"Meets targets?"}
    D -->|yes| C["Cheapest that passes"]
    D -->|no| E
```
Re-run the loop whenever models or prices change.

???
Think of hiring. The benchmark table is the CV: it tells you who to interview. Your eval set is the work sample that decides. Filter on hard limits first, then measure, then pick the cheapest model that meets every target.

---

<!-- layout: bullets -->
# What to compare
- **Task quality:** pass rate on your eval set
- **Cost:** tokens per request × price × volume
- **Latency:** TTFT and tokens per second, at p95
- **Context:** quality near the limit, not the advertised size
- **Licence and data terms:** commercial use, retention

???
Capability is one column of many. Measure latency at your real prompt length, because time to first token grows with input. And read the licence and data terms before you build, not after.

---

<!-- layout: section -->
# Hosted or open weights
Three ways to get a model, one decision tree.

???
Next we look at where the model runs. This is a separate question from which model is good enough, and it is mostly about data rules, volume and your team.

---

<!-- layout: compare -->
# Hosted API versus self-hosted
## Hosted API
- Strongest models, no infrastructure
- Pay per token, scales with traffic
- Provider controls updates and retirement
## Self-hosted open weights
- Data stays on your network
- Fixed cost per GPU-hour
- Pays off only when GPUs stay busy

???
Hosted APIs are the easy default. Self-hosting gives control, but a GPU you rent all day and use for three hours costs eight times its full-load price per token. There is a middle path too: open weights served by an inference provider.

---

<!-- layout: numbers -->
# Break-even check, illustrative
- **$2 per hour** hypothetical GPU rental
- **5.4M tokens per hour** at 1,500 tokens/s, full load
- **$0.37 per million** tokens at full load
- **$1.48 per million** at 25% utilisation

???
Divide the hourly price by the tokens produced. At full load this GPU looks cheap. At a quarter utilisation the price per token quadruples. Compare that number with an API of similar quality on your evals, and add the engineering time.

---

<!-- layout: section -->
# Reading benchmarks
Useful for a shortlist, weak for a decision.

???
Benchmarks are fixed question sets with known answers. That makes them easy to compare and easy to fool, often by accident.

---

<!-- layout: diagram -->
# How contamination happens
```mermaid
flowchart LR
    B["Benchmark online"] --> W["Copied widely"]
    W --> CR["Web crawl"]
    CR --> T["Training data"]
    T --> S["Score up, skill same"]
```
Nobody has to cheat for this to happen.

???
Public test questions spread across the web and end up in training crawls. A model can then score by recall. Researchers check by writing fresh questions in the same style; some models score noticeably lower on the fresh set, which points to memorisation.

---

<!-- layout: bullets -->
# Questions for any benchmark claim
- How close is the benchmark to **my task**?
- Is the test set **public and old**?
- Same **template, attempts and grader** for every model?
- How many questions? **2 points on 200** is noise
- Who ran it, and can it be **reproduced**?

???
Ask these five questions before you trust a number. Saturated benchmarks, prompt sensitivity and vendor-specific setups all move scores. Preference leaderboards measure what people like in open chat, which is real but is not your task.

---

<!-- layout: code -->
# Put error bars on pass rates
```python
import math

def wilson(passes: int, n: int, z: float = 1.96):
    p = passes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n
                         + z * z / (4 * n * n)) / denom
    return centre - half, centre + half

wilson(376, 400)  # (0.912, 0.959)
wilson(366, 400)  # (0.884, 0.939)
```

???
On four hundred cases, a ninety percent pass rate has an interval of about plus or minus three points. These two models overlap. A paired bootstrap on the same cases says A beats B in about ninety-three percent of resamples: suggestive, not conclusive.

---

<!-- layout: anim -->
# Three models, one eval set
```anim
{
  "type": "table",
  "title": "Three models on 400 ticket cases",
  "columns": ["model", "pass rate", "p95 latency", "verdict"],
  "frames": [
    { "rows": [["A", "-", "-", "-"], ["B", "-", "-", "-"], ["C", "-", "-", "-"]], "caption": "Same 400 cases, same grader, for every model." },
    { "rows": [["A", "94.0%", "2.1 s", "too slow"], ["B", "-", "-", "-"], ["C", "-", "-", "-"]], "highlightRows": [0], "caption": "A is most accurate but misses the latency target." },
    { "rows": [["A", "94.0%", "2.1 s", "too slow"], ["B", "91.5%", "0.9 s", "-"], ["C", "84.0%", "0.4 s", "too weak"]], "highlightRows": [2], "caption": "C is fast but well below 90%." },
    { "rows": [["A", "94.0%", "2.1 s", "too slow"], ["B", "91.5%", "0.9 s", "passes"], ["C", "84.0%", "0.4 s", "too weak"]], "highlight": [[1, 3]], "caption": "Only B meets both targets." }
  ]
}
```
Targets: 90% accuracy, p95 under 1.5 s.

???
We run all three candidates on the same four hundred tickets. A is the most accurate at ninety-four percent but takes two point one seconds. C is fast but only eighty-four percent. B passes ninety-one and a half percent at under a second, so it is the only one that meets both targets.

---

<!-- layout: anim -->
# Price the mistakes too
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
Hypothetical prices, illustrative error costs.

???
Token cost alone makes C look like the winner. Add ten cents per misrouted ticket and B is cheapest at about nineteen thousand dollars a month. If a mistake costs fifty cents, A becomes the cheapest system, even though it is the most expensive per token.

---

<!-- layout: statement -->
# Choose the cheapest model that meets every target
Extra capability beyond your targets is cost you pay for nothing.

???
Once a model passes on quality, latency and constraints, stop. Record the eval results, prices and date with the decision, so anyone can repeat it. Then consider a cascade, but test it on the same eval set first.

---

<!-- layout: bullets -->
# Failure modes to plan for
- **Silent updates:** pin dated versions, re-run evals
- **Deprecation:** keep prompts and evals portable
- **Eval overfitting:** keep a held-out slice
- **Vendor outage:** a tested fallback model

???
Hosted model aliases can change underneath you. Providers retire models on their schedule, not yours. If you tune against the same cases for months, your score rises while real quality does not. And a single provider is a single point of failure.

---

<!-- layout: quiz -->
# Model Q passes 180 of 200 cases, model R passes 184. What next?
- Switch to R: it is 2 points better
- Keep Q: smaller models are always safer
- Look at paired disagreements and add cases (correct)
- Run a public benchmark to break the tie

???
Ninety versus ninety-two percent on two hundred cases is inside the noise, with intervals of about four points each. The useful information is in the cases where the two models disagree. Add more of those and re-run before deciding.

---

<!-- layout: recap -->
# Recap
- Filter on hard limits: data, modality, context, licence
- Benchmarks build the shortlist; your evals decide
- Watch for contamination, saturation and setup differences
- Use confidence intervals and paired comparison
- Price tokens, latency and mistakes together
- Re-run the comparison when anything changes

???
Choosing a model is a measurement, not an opinion. Shortlist from public data, decide on your own eval set with honest error bars, price the whole system, and keep the comparison scripted so you can re-run it when the market moves.
