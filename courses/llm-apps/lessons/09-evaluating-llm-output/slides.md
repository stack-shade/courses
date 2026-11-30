---
title: "Evaluating LLM output"
subtitle: "Module 2: Prompting, structured output and evaluation"
---

<!-- layout: title -->
# Evaluating LLM output
Measure quality instead of reading ten outputs and guessing.

???
In this lesson we replace vibes with measurement. We build an eval set, grade it with code, model judges and people, and work out how many examples you need before a score means anything.

---

<!-- layout: numbers -->
# A prompt change nobody measured
- **20,000** tickets a day (illustrative)
- **400** truly urgent tickets a day, about 2%
- **10** hand-picked tickets checked before shipping
- **40** urgent tickets a day misrouted after the change

???
A teammate made the triage prompt clearer, read ten answers and shipped it. Urgent recall dropped from ninety to eighty percent. The ten tickets contained only one urgent ticket, so the check could never have seen it.

---

<!-- layout: diagram -->
# An eval is a test suite for a random function
```mermaid
flowchart LR
    D[Eval set] --> R[Runner]
    P["Prompt + model + settings"] --> R
    R --> O[Outputs]
    O --> G[Graders]
    G --> Rep["Report with intervals"]
```
Change the prompt, model or settings and you test a different system.

???
The eval set holds inputs and what good means for each. The runner calls your prompt on every case, graders score the outputs, and the report adds them up. Unlike a unit test, you get a pass rate, so the report needs intervals, not just one number.

---

<!-- layout: section -->
# Building the eval set
The inputs decide what you measure.

???
A perfect grader on the wrong inputs measures the wrong thing. So we start with the data.

---

<!-- layout: bullets -->
# Where eval cases come from
- **Real traffic**, sampled at random and masked
- **Logged failures** with corrected labels
- **Edge cases** you write: languages, empty bodies, huge pastes
- **Adversarial inputs** like "ignore your instructions"
- Tag every case with its source and slice

???
Random real traffic predicts what users see. Logged failures keep old bugs fixed. Edge cases and adversarial inputs cover what random sampling rarely finds. Tags let you report each group separately.

---

<!-- layout: bullets -->
# Labels, slices and leakage
- Write a **labelling guide** with borderline cases first
- Two people label 50 tickets; disagreement means the guide is unclear
- **Oversample** rare, costly slices like urgent tickets
- Never reuse eval cases as **few-shot examples**

???
A label only helps if two people would give the same one. At a two percent base rate, three hundred random tickets hold about six urgent ones, so oversample that slice. And keep eval cases out of the prompt, or the model just copies their labels.

---

<!-- layout: code -->
# Code graders: free, fast, exact
```python
def grade_triage(output: str, expected: dict) -> dict:
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return {"valid_json": False, "category": False, "priority": False}
    category = normalise(str(data.get("category", "")))
    return {
        "valid_json": True,
        "category": category in CATEGORIES and category == expected["category"],
        "priority": normalise(str(data.get("priority", ""))) == expected["priority"],
    }
```

???
Use code whenever the answer can be checked mechanically: exact or normalised match, regex, schema checks, numeric tolerance, or running generated code. Return one score per field, so you know which instruction to fix. Code fails on free text like summaries, which is where judges come in.

---

<!-- layout: compare -->
# Pointwise or pairwise judge?
## Pointwise with a rubric
- Sees one output and a rubric
- Absolute bar: "faithful, yes or no"
- One criterion per call
## Pairwise
- Sees two outputs for one input
- Picks the better one, or a tie
- Good for comparing prompt A and B

???
A pointwise judge checks one output against a rubric, which suits quality bars. A pairwise judge compares two outputs, which suits choosing between variants. Either way, use small scales, and make the judge write its reason before its verdict.

---

<!-- layout: bullets -->
# Three judge biases (Zheng et al., 2023)
- **Position:** favours one slot, often the first answer
- **Verbosity:** prefers longer answers, even padded ones
- **Self-preference:** may favour its own or similar models' answers
- Strong judges still matched experts at about human-human agreement

???
The paper that popularised LLM-as-judge also measured its flaws. Swapping two answers often changed the verdict. Padding answers with repetition fooled several judges. Self-preference showed up for some judges, though the evidence was limited. Judges are useful, but not neutral.

---

<!-- layout: anim -->
# Swap the order, count only consistent wins
```anim
{
  "type": "sequence",
  "title": "Pairwise judging with an order swap",
  "participants": ["Runner", "Judge"],
  "messages": [
    { "from": "Runner", "to": "Judge", "label": "ticket, answer A, answer B", "caption": "First call: answer A is shown first." },
    { "from": "Judge", "to": "Runner", "label": "winner: first (A)", "caption": "The judge picks the first answer, A." },
    { "from": "Runner", "to": "Judge", "label": "ticket, answer B, answer A", "caption": "Second call: same answers, order swapped." },
    { "from": "Judge", "to": "Runner", "label": "winner: first (B)", "caption": "The judge picks the first answer again, now B." },
    { "from": "Runner", "to": "Runner", "label": "verdicts disagree: tie", "caption": "The winner followed the position, so it counts as a tie." }
  ]
}
```

???
First the judge sees A then B, and picks A. Then it sees B then A, and picks B. Both times it picked whatever came first. Only the pair of calls reveals that, so a disagreement counts as a tie. It doubles the judge cost and removes most of the position effect.

---

<!-- layout: anim -->
# Is the judge as good as a person?
```anim
{
  "type": "table",
  "title": "From a confusion table to Cohen's kappa",
  "columns": ["quantity", "value"],
  "frames": [
    { "rows": [["both pass", "120"], ["both fail", "50"], ["human pass only", "10"], ["judge pass only", "20"]], "caption": "Count the four cells for 200 summaries." },
    { "rows": [["both pass", "120"], ["both fail", "50"], ["observed agreement", "0.85"]], "highlight": [[2, 1]], "caption": "They agree on 170 of 200 cases: 0.85." },
    { "rows": [["human pass rate", "0.65"], ["judge pass rate", "0.70"], ["chance agreement", "0.56"]], "highlight": [[2, 1]], "caption": "Chance agreement: 0.65 x 0.70 + 0.35 x 0.30 = 0.56." },
    { "rows": [["observed agreement", "0.85"], ["chance agreement", "0.56"], ["kappa", "0.66"]], "highlight": [[2, 1]], "caption": "Kappa = (0.85 - 0.56) / 0.44, about 0.66." }
  ]
}
```

???
Raw agreement is eighty-five percent. But each rater's pass rate implies fifty-six percent agreement by pure chance. Cohen's kappa removes that: zero point eight five minus zero point five six, over zero point four four, is about zero point six six. A judge that always says pass can hit ninety percent agreement and still have a kappa of zero.

---

<!-- layout: diagram -->
# Where people stay in the loop
```mermaid
stateDiagram-v2
    [*] --> Graded
    Graded --> Accepted: graders agree
    Graded --> HumanQueue: disagree or sampled
    HumanQueue --> Accepted: confirmed
    HumanQueue --> GuideFix: unclear rule
    GuideFix --> Graded: relabel
```
Disagreements often mean the definition of good is unclear.

???
People write the labels, calibrate the judges and read failures to learn why they happen. Keep it cheap by sampling each slice and reviewing every case where graders disagree. Hide which variant produced each output so reviewers cannot favour the new prompt.

---

<!-- layout: numbers -->
# Is B really better than A?
- **82%** prompt A, 164 of 200 tickets
- **86%** prompt B, 172 of 200 different tickets
- **±5.3 points** 95% margin on A alone
- **4 ± 7.2 points** margin on the difference

???
Standard error is the square root of p times one minus p over n. For A that is about zero point zero two seven, so the margin is five point three points. For the difference of two independent runs the variances add, giving plus or minus seven point two. The interval runs from minus three to plus eleven, so it includes zero.

---

<!-- layout: anim -->
# Precision grows with the square root of n
```anim
{
  "type": "bars",
  "title": "95% margin on an 82% score as the eval set grows",
  "unit": "± points",
  "frames": [
    { "bars": [{ "label": "n = 50", "value": 10.6 }], "caption": "With 50 cases, 82% means anywhere from about 71% to 93%." },
    { "bars": [{ "label": "n = 50", "value": 10.6 }, { "label": "n = 200", "value": 5.3 }], "caption": "Four times the cases halves the margin to 5.3 points." },
    { "bars": [{ "label": "n = 50", "value": 10.6 }, { "label": "n = 200", "value": 5.3 }, { "label": "n = 800", "value": 2.7 }], "caption": "800 cases: 2.7 points." },
    { "bars": [{ "label": "n = 50", "value": 10.6 }, { "label": "n = 200", "value": 5.3 }, { "label": "n = 800", "value": 2.7 }, { "label": "n = 3,200", "value": 1.3 }], "highlight": ["n = 3,200"], "caption": "3,200 cases: 1.3 points. Each halving costs four times the data." }
  ]
}
```

???
With fifty cases, an eighty-two percent score could really be anywhere from seventy-one to ninety-three. Two hundred cases give five point three points, eight hundred give two point seven, thirty-two hundred give one point three. Every halving of the margin costs four times the data.

---

<!-- layout: code -->
# How many examples to see a 4-point gap?
```text
n per variant = (z_alpha + z_power)^2 × (pA(1-pA) + pB(1-pB)) / d^2
              = (1.96 + 0.84)^2 × (0.1476 + 0.1204) / 0.04^2
              = 7.84 × 0.268 / 0.0016
              ≈ 1,313
```

???
For ninety-five percent confidence and eighty percent power with independent samples, you need about thirteen hundred examples per variant. That is why reading thirty outputs proves nothing. Running both prompts on the same examples, a paired comparison, needs far fewer, and that is lesson ten.

---

<!-- layout: quiz -->
# A judge agrees with humans 90% of the time. Is it good?
- Yes, 90% is above the usual 80% bar
- Not necessarily: check kappa against human-to-human agreement (correct)
- Yes, if it is a frontier model
- No, judges are never reliable

???
Raw agreement can be high by chance. If ninety percent of outputs pass, a judge that always says pass agrees ninety percent of the time and has a kappa of zero. Compute kappa and compare it with how well two of your people agree.

---

<!-- layout: recap -->
# Recap
- Build the eval set from real traffic, failures, edge cases and attacks
- Code graders where possible; one-criterion judges with reasons for free text
- Swap order, watch length, and calibrate judges with **Cohen's kappa**
- SE = sqrt(p(1 − p)/n): **±5 points** at 200 cases
- A 4-point gap needs about **1,300 cases per variant** unpaired

???
An eval is a fixed, labelled set, graders and a report with intervals. Use code first, judges for free text, and people for labels, calibration and reading failures. Treat every score as an estimate. Next lesson, we turn this into a loop that gates every prompt change, with paired comparisons.
