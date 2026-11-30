---
title: "Build an eval harness"
slug: "05-eval-harness"
number: 5
afterLesson: "09-evaluating-llm-output"
summary: "Run a prompt over an eval set, score it with exact, fuzzy and rubric checks, and compare two variants."
estimatedMinutes: 30
status: "review"
---

## Goal

"The new prompt feels better" is not evidence. An eval harness runs each variant over a fixed set of cases, scores every output the same way, and tells you whether the difference is bigger than the noise. In this lab you will:

- run two prompt variants over 24 labelled support questions;
- score each output three ways: exact match, fuzzy match and a rubric of checks;
- see exact match pick the wrong winner with confidence;
- put a 95% confidence interval on the difference with a paired bootstrap;
- see how often a small eval set, or a single run, gives you the wrong answer.

This lab goes with [Evaluating LLM output](../../lessons/09-evaluating-llm-output/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/05-eval-harness
python3 evals.py --help
```

**The eval set** is 24 questions for a made-up online shop. Each case has a reference answer, accepted aliases, a plausible wrong answer and a flag for hard cases. For example: "How long do I have to return an item?", reference `30 days`, aliases `thirty days` and `30-day`, wrong answer `14 days`.

**The simulated model.** There is no real model. Each variant is a seeded simulation that answers every question in one of four ways:

| Kind | Example output |
|---|---|
| terse | `30 days.` |
| verbose | `Thanks for asking! Under our policy the answer is 30 days. Anything else?` |
| wrong | `14 days.` |
| hedge | `I'm not sure about that. Please contact support for help.` |

Variant A stands for a short prompt: mostly terse, but wrong about 20% of the time on easy cases and 50% on hard ones. Variant B stands for a prompt that includes the policy text: chattier, but right more often (85% on easy cases, 60% on hard ones). All rates are illustrative. Because this is a simulation, the script also prints the **truth**: the share of answers that are actually right. With a real model you never get that row, which is the whole problem.

**The scorers:**

- **exact:** the normalised output (lower case, punctuation removed) equals the reference or an alias.
- **fuzzy:** an alias appears in the output as a phrase, or the token F1 against an alias is at least `--fuzzy` (default 0.8).
- **rubric:** all four checks pass: the right fact is present, the wrong fact is absent, the answer has at most `--max-words` words (default 25), and it does not hedge.

```mermaid
flowchart LR
    E["Eval set: 24 cases"] --> A["Variant A"]
    E --> B["Variant B"]
    A --> S["Scorers: exact, fuzzy, rubric"]
    B --> S
    S --> C["Pass rates per variant"]
    C --> D["Paired bootstrap: 95% CI of B - A"]
```

The bootstrap resamples the 24 cases with replacement 2,000 times and recomputes B minus A each time. If the middle 95% of those differences is entirely above zero, B is better; entirely below, A is better; otherwise the result is unclear.

## Steps

1. **Compare the variants.**

   ```bash
   python3 evals.py
   ```

   ```text
   24 cases, seed=2, fuzzy F1 >= 0.8, rubric max 25 words

   scorer       A      B   B - A    95% CI of B - A  verdict
   --------------------------------------------------------------
   exact      62%    29%    -33%       [-54%, -12%]  A better
   fuzzy      67%    83%    +17%        [-8%, +42%]  unclear
   rubric     67%    83%    +17%        [-8%, +42%]  unclear
   truth      67%    83%    +17%  (share of answers that are actually right)

   what each variant actually said (hidden truth of the simulation)
   variant    terse verbose   wrong   hedge
   A             15       1       5       3
   B              7      13       4       0
   ```

   Exact match says A is better, and the interval says it is sure. It is wrong. B is right more often, but it answers in full sentences, and exact match fails every one of them. A scorer can be precise and measure the wrong thing.

   Fuzzy and rubric agree with the truth. But even a real 17-point gain is "unclear" with 24 cases: the interval runs from -8% to +42%.

2. **Read the cases.**

   ```bash
   python3 evals.py --show-cases
   ```

   ```text
    # kind A  E F R  kind B  E F R  question
   ------------------------------------------------------------------------------
    1 terse   Y Y Y  terse   Y Y Y  How long do I have to return an item?
    2 terse   Y Y Y  terse   Y Y Y  Do you ship to Canada?
    3 terse   Y Y Y  verbose . Y Y  What is the standard delivery time?
    4 terse   Y Y Y  verbose . Y Y  Is express shipping available?
    5 wrong   . . .  verbose . Y Y  How much is standard shipping?
   ...
   17 terse   Y Y Y  wrong   . . .  Do you ship to PO boxes?
   ...

   E F R = exact, fuzzy, rubric (Y = pass)
   ```

   (Rows shortened.) Always look at the rows, not just the totals. Here you can see that every exact-match failure for B is a `verbose` answer that is correct. You can also see B's regressions: on case 17 A was right and B was wrong. An aggregate gain can hide new failures on cases that used to pass.

3. **Repeat the run with different seeds.** Each seed stands for running the same eval again with a non-deterministic model.

   ```bash
   python3 evals.py --seeds 8 --seed 1
   ```

   ```text
   24 cases, rubric pass rate per seed

   seed      A      B   B - A  winner
   ----------------------------------
      1    67%   100%    +33%  B
      2    67%    83%    +17%  B
      3    75%    79%     +4%  B
      4    71%    83%    +12%  B
      5    83%    67%    -17%  A
      6    71%    75%     +4%  B
      7    50%    67%    +17%  B
      8    58%    83%    +25%  B
   ```

   The true gap in the simulation is about 10 points. Single runs report anything from -17 to +33 points. One run in eight picks the wrong winner.

## Break it

1. **Shrink the eval set.**

   ```bash
   python3 evals.py --cases 6 --seeds 8 --seed 1
   ```

   ```text
   6 cases, rubric pass rate per seed

   seed      A      B   B - A  winner
   ----------------------------------
      1    67%   100%    +33%  B
      2    83%   100%    +17%  B
      3    50%    83%    +33%  B
      4    67%   100%    +33%  B
      5    50%    50%     +0%  tie
      6    83%    83%     +0%  tie
      7    50%    50%     +0%  tie
      8    33%   100%    +67%  B
   ```

   With 6 cases each one is worth 17 points, and three runs in eight show no difference at all. The first 6 cases also contain no hard cases, so they overstate both variants. A handful of hand-picked examples is a demo, not an eval.

2. **Loosen the fuzzy threshold.**

   ```bash
   python3 evals.py --fuzzy 0.5
   python3 evals.py --fuzzy 0.5 --show-cases
   ```

   ```text
   scorer       A      B   B - A    95% CI of B - A  verdict
   --------------------------------------------------------------
   exact      62%    29%    -33%       [-54%, -12%]  A better
   fuzzy      75%    83%     +8%       [-12%, +29%]  unclear
   rubric     67%    83%    +17%        [-8%, +42%]  unclear
   truth      67%    83%    +17%  (share of answers that are actually right)

    5 wrong   . Y .  verbose . Y Y  How much is standard shipping?
   22 wrong   . Y .  verbose . Y Y  What time does support open?
   ```

   (Second command filtered to the changed rows.) `Free over 100 dollars` shares 3 of 4 words with `free over 50 dollars`, so its token F1 is 0.75 and it passes. Same for `8 am` against `9 am`. Word overlap rewards answers that differ in exactly the detail that matters: the number.

3. **Put style into the rubric too strictly.**

   ```bash
   python3 evals.py --max-words 10
   ```

   ```text
   scorer       A      B   B - A    95% CI of B - A  verdict
   --------------------------------------------------------------
   exact      62%    29%    -33%       [-54%, -12%]  A better
   fuzzy      67%    83%    +17%        [-8%, +42%]  unclear
   rubric     62%    29%    -33%       [-54%, -12%]  A better
   truth      67%    83%    +17%  (share of answers that are actually right)
   ```

   A 10-word limit makes the rubric fail every verbose answer, and it now agrees with exact match. If brevity matters, score it as a separate check and report it separately. Do not let it silently outvote correctness.

## Questions

1. Exact match gave a confident, wrong verdict in step 1. What property of variant B caused it, and how would you have noticed without the truth row?
2. Why does the harness use a *paired* bootstrap, resampling cases rather than resampling A and B separately?
3. Roughly how many cases would you need to detect a 10-point difference reliably? Try `--seeds` with different `--cases` values to get a feel, then reason about it.
4. In step 2, variant B fixed 7 cases that A got wrong and broke 3 that A got right. Should you ship it? What would you do about the 3?
5. Where would an LLM-as-judge scorer fit in this harness, and what would you check before trusting it?

## Solution notes

1. B answers in full sentences, and exact match cannot see a correct answer inside a sentence. You notice it by reading failing cases (step 2): when most failures of a "worse" variant are actually correct answers, the scorer is broken, not the variant. Read 10 to 20 failures from every new scorer before you trust it.
2. Both variants answer the same questions, and some questions are harder than others. Pairing keeps that link: each resampled case contributes its A score and its B score together, so case difficulty cancels out and the interval is narrower. Resampling separately treats a hard case for A and an easy case for B as comparable.
3. For a pass rate near 70 to 80%, the standard error of a single proportion with n cases is about `sqrt(0.2 x 0.8 / n)`. With n = 24 that is about 8 points per variant, so a 10-point difference is lost in the noise. With a few hundred cases it is about 2 to 3 points and a 10-point gap is clear. Pairing helps, but plan for hundreds of cases for small differences, and dozens only for large ones.
4. Probably yes, since it is better on net, but look at the 3 regressions first. Here they share a pattern: cases 17, 19 and 21 are all flagged hard. Add more cases like them and fix the prompt. Keep them in the eval set as regression tests so the next change does not break them again.
5. As a fourth scorer, for questions where the right answer cannot be matched with rules (summaries, explanations). Before trusting it, score a sample of 50 to 100 outputs by hand and measure how often the judge agrees with you. Also check that it does not prefer longer answers or the answer it sees first.

Further reading:

- [Holistic Evaluation of Language Models](https://arxiv.org/abs/2211.09110): Liang et al. (2022), on evaluating models across many scenarios and metrics.
- [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685): Zheng et al. (2023), on the agreement and biases of model judges.
- [An Introduction to the Bootstrap](https://doi.org/10.1201/9780429246593): Efron and Tibshirani's textbook on bootstrap confidence intervals.
