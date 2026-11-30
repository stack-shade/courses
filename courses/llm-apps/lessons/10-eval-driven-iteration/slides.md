---
title: "Eval-driven iteration"
subtitle: "Module 2: Prompting, structured output and evaluation"
---

<!-- layout: title -->
# Eval-driven iteration
Change prompts and models without breaking what already works.

???
In this lesson we turn evals into a habit. Every change runs a regression suite, variants are compared with a paired test, prompts are versioned together with models, and changes reach users in small steps.

---

<!-- layout: numbers -->
# A two-sentence fix, shipped on a Friday (illustrative)
- **10** tickets checked by hand, none of them urgent
- **94% → 84%** urgent recall after the change
- **30** more urgent tickets a day left in the normal queue

???
A teammate fixed feature-request routing and checked ten tickets. None of them were urgent. Urgent recall quietly fell ten points, which meant about thirty urgent tickets a day waited hours. The change fixed what was checked and broke what was not.

---

<!-- layout: diagram -->
# The iteration loop
```mermaid
flowchart LR
    F["Read failures"] --> H["One hypothesis"]
    H --> C["One change"]
    C --> S["Run suite"]
    S --> D{"Better, no slice worse?"}
    D -->|yes| SH["Ship in steps"]
    D -->|no| F
    SH --> F
```
Production failures feed the next round.

???
Treat the prompt as a function you cannot read inside, and test it before and after each change. Make one change at a time, so a score change can be attributed. And close the loop: real failures become new test cases.

---

<!-- layout: section -->
# Regression suites
Fixed cases that every change must pass.

???
A regression suite for an LLM feature has three layers. Each catches a different kind of breakage.

---

<!-- layout: bullets -->
# Three layers of a suite
- **Must-pass cases:** 30 to 100 assertions, each run three times
- **Scored set:** hundreds of labelled cases, metrics **per slice**
- **Production replays:** every real failure, anonymised and added
- Run on any change to template, examples, model, params, schema or parser

???
Must-pass cases are assertions, such as data-loss tickets are always urgent; one failure blocks. The scored set reports accuracy per slice with thresholds written in advance. Replays grow every week and become the most valuable layer. Any change to any part of the configuration triggers the suite.

---

<!-- layout: anim -->
# The gate catches a slice regression
```anim
{
  "type": "terminal",
  "title": "The regression gate on a candidate prompt",
  "frames": [
    { "lines": ["$ python3 gate.py"], "caption": "Compare candidate scores with the baseline and thresholds." },
    { "lines": ["$ python3 gate.py", "FAIL", "urgent_recall: 0.840 below minimum 0.92", "urgent_recall: dropped 0.100, limit 0.02"], "caption": "Overall rose four points, but the urgent slice fails both rules." }
  ]
}
```

???
The gate compares each slice with its minimum and its allowed drop. Here the candidate improved overall accuracy and billing, yet urgent recall fell below ninety-two percent and dropped ten points. The overall gain does not buy an exception.

---

<!-- layout: section -->
# Comparing two variants
Use the same examples, and count disagreements.

???
The gate tells you whether something broke. Now we ask whether a change helped, and how many examples we need to believe it.

---

<!-- layout: anim -->
# Only disagreements carry information
```anim
{
  "type": "table",
  "title": "Building the paired table for 400 tickets",
  "columns": ["", "B right", "B wrong", "total"],
  "frames": [
    { "rows": [["A right", "-", "-", "-"], ["A wrong", "-", "-", "-"]], "caption": "Score A and B on the same 400 tickets." },
    { "rows": [["A right", "322", "-", "-"], ["A wrong", "-", "34", "-"]], "highlight": [[0, 1], [1, 2]], "caption": "356 tickets agree and cancel out." },
    { "rows": [["A right", "322", "14", "336"], ["A wrong", "30", "34", "64"]], "highlight": [[0, 2], [1, 1]], "caption": "44 disagree: 14 favour A, 30 favour B." }
  ]
}
```

???
We score both variants on the same four hundred tickets. Three hundred and fifty-six come out the same for both, so they say nothing about which is better. Only forty-four disagree: fourteen favour A and thirty favour B. B's four-point lead is those sixteen extra tickets.

---

<!-- layout: code -->
# Paired arithmetic
```text
b = 14 (only A right)   c = 30 (only B right)   n = 400
diff = (c - b) / n = 16 / 400 = 4.0 points
SE   = sqrt(b + c - (b - c)^2 / n) / n
     = sqrt(44 - 0.64) / 400 = 0.0165
95% CI = 4.0 ± 3.2  ->  [0.8, 7.2] points
McNemar = (b - c)^2 / (b + c) = 256 / 44 = 5.82 > 3.84
```

???
The difference is four points. The paired standard error is one point six five, so the ninety-five percent interval runs from about one to seven points, entirely above zero. McNemar's statistic of five point eight two beats the five percent critical value of three point eight four.

---

<!-- layout: compare -->
# Same scores, two conclusions
## Paired
- SE 0.0165
- CI [0.8, 7.2] points
- B is better
## Unpaired
- SE 0.0245
- CI [-0.8, 8.8] points
- Cannot tell

???
Treat the same scores as two unrelated samples and the interval widens to include zero. Pairing removes the noise from which tickets happened to be sampled. So always score variants on the same set and compare them pairwise.

---

<!-- layout: bullets -->
# Noise you add yourself
- **Non-determinism:** run each variant 2 to 3 times, report spread
- **Many variants:** 20 tries gives a **64%** chance of a false win
- **Peeking:** fix the sample size before you run
- **Overfitting:** keep a **held-out** set for the final check

???
Even at temperature zero, many hosted APIs do not promise identical output, so measure run-to-run spread. Each comparison at five percent has a five percent false-win rate, so twenty tries make a false win likely. Stopping when the score looks good does the same. And a prompt tuned for weeks on one set fits that set, so confirm on held-out data.

---

<!-- layout: diagram -->
# Version a bundle, not a prompt
```mermaid
flowchart LR
    T["Template 3.2.0"] --> B["Bundle id"]
    M["Model snapshot"] --> B
    P["Parameters"] --> B
    S["Schema v2"] --> B
    E["Examples v4"] --> B
    B --> L["Logged per request"]
```
Pin snapshots; aliases move.

???
The same template behaves differently on another model or temperature. So version everything that decides the output as one bundle with its own id. Pin the model snapshot, not an alias the provider can move. Log the bundle id with every request, and keep the old bundle deployable so rollback is a config switch.

---

<!-- layout: diagram -->
# Shipping in steps
```mermaid
stateDiagram-v2
    [*] --> Offline
    Offline --> Shadow: suite passes
    Shadow --> Canary: outputs sane
    Canary --> Rollout: metrics hold
    Canary --> Rollback: metrics drop
    Rollout --> [*]
```

???
Offline evals are a sample of yesterday. Shadow mode runs the new bundle on live inputs without showing the output. A canary sends a small share of real traffic, compared with a control. Rollout goes in steps, and rollback just points production at the old bundle id.

---

<!-- layout: anim -->
# Worked example: a new model snapshot (illustrative)
```anim
{
  "type": "bars",
  "title": "Urgent recall on 50 urgent tickets (illustrative)",
  "unit": "% recall",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "current", "value": 94 }], "caption": "Current bundle: 47 of 50 urgent tickets caught." },
    { "bars": [{ "label": "current", "value": 94 }, { "label": "new model", "value": 84 }], "highlight": ["new model"], "caption": "Only the model swapped: 42 of 50, gate fails." },
    { "bars": [{ "label": "current", "value": 94 }, { "label": "new model", "value": 84 }, { "label": "new + rule", "value": 96 }], "highlight": ["new + rule"], "caption": "One rule for calm data-loss reports: 48 of 50." }
  ]
}
```

???
The new snapshot wins overall by four points, but urgent recall drops from forty-seven to forty-two of fifty. Reading the five misses shows calm data-loss reports. One sentence in the template fixes it, two of those tickets become must-pass cases, and the bundle then ships through shadow and canary.

---

<!-- layout: quiz -->
# Overall accuracy rose but urgent recall fell below its threshold. What now?
- Ship, because the overall score improved
- Block, read the failing urgent cases, make one targeted fix and rerun (correct)
- Lower the urgent threshold to match the new result
- Add more tickets until the slice passes

???
The threshold was written in advance precisely for this case, so the gate blocks. Reading the failures usually reveals a pattern you can fix with one change. Lowering the bar or adding data until it passes defeats the purpose of the gate.

---

<!-- layout: recap -->
# Recap
- Every config change runs must-pass cases, slices and replays
- Compare variants pairwise: only disagreements carry information
- Repeat runs, fix sample sizes, keep a held-out set
- Version a bundle with a pinned model snapshot; log its id
- Ship through shadow, canary and staged rollout

???
Evals only help if every change runs them. Pair your comparisons and respect the noise. Version the prompt together with the model and everything else that shapes the output. And let changes reach users in small, reversible steps.
