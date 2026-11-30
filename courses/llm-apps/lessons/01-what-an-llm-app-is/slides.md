---
title: "What an LLM app is"
subtitle: "Module 1: How LLMs behave"
---

<!-- layout: title -->
# What an LLM app is
A probabilistic component inside a deterministic system.

???
This lesson sets up the whole course. We look at what an LLM application really is, why the model's output needs checking, and how to tell whether a task suits a language model at all.

---

<!-- layout: numbers -->
# A demo that passed, a launch that leaked
- **20 of 20** tickets routed correctly in the demo
- **4,000** tickets a day in production
- **3%** of answers matched no queue name
- **360** tickets lost over one weekend

???
These numbers are illustrative, but the pattern is common. The model wrote "Billing." with a full stop or a whole sentence, the code compared strings exactly, and tickets fell into a queue nobody watched. Nothing crashed. The software around the model assumed it would always return one of six strings.

---

<!-- layout: statement -->
# The model proposes; your code decides.
Most of the engineering is in the ordinary code around the model.

???
Keep this sentence in mind for the whole course. The model produces likely text. Your code builds the prompt, checks the output, and decides what actually happens.

---

<!-- layout: diagram -->
# A deterministic shell around a probabilistic core
```mermaid
flowchart LR
    U[Input] --> B[Build prompt]
    B --> M[Model]
    M --> V{Validate}
    V -->|ok| A[Act]
    V -->|bad| F[Fallback]
    A --> L[Log]
    F --> L
```
Only one box is a guess.

???
The model is one box out of seven. Building the prompt, validating, falling back and logging are all ordinary code you can test. Think of the model as a fast contractor working from a brief: often excellent, sometimes careless, and you always check the work.

---

<!-- layout: bullets -->
# Three facts about the model
- It only sees **this call's prompt**; no memory between calls
- It returns text, produced piece by piece, often **with randomness**
- It cannot tell **trusted instructions** from untrusted data
- Everything else about your app follows from these

???
If you want the model to remember a conversation, you send the history again. If you want a fixed format, you ask for it and then check it. And because instructions and data arrive as one stream of text, data can carry instructions.

---

<!-- layout: section -->
# The parts of an LLM app
What sits around the model call.

???
Most LLM features, from a one-call classifier to an agent, are built from the same parts. Knowing them tells you where to look when something goes wrong.

---

<!-- layout: bullets -->
# Common parts
- **Interface** and **orchestration** code
- **Prompt builder** with templates and context sources
- **Model call**, hosted or local, behind one helper
- **Output handling**: parse, validate, repair
- **Tools**, **guardrails**, **logging and evals**

???
All of these except the model call are deterministic code. Some use a model internally, such as a guardrail classifier, but you still own the logic. This course wraps every call in a small helper called complete, so swapping models or adding logs happens in one place.

---

<!-- layout: anim -->
# One request, step by step
```anim
{
  "type": "graph",
  "title": "One request through an LLM feature",
  "nodes": [
    { "id": "u", "label": "User", "col": 0, "row": 1 },
    { "id": "a", "label": "App", "col": 1, "row": 1 },
    { "id": "r", "label": "Search", "col": 2, "row": 0 },
    { "id": "m", "label": "Model", "col": 3, "row": 2 },
    { "id": "v", "label": "Validator", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "u", "to": "a" },
    { "from": "a", "to": "r", "label": "query" },
    { "from": "a", "to": "m", "label": "prompt" },
    { "from": "m", "to": "v", "label": "text" },
    { "from": "v", "to": "u", "label": "answer" }
  ],
  "frames": [
    { "active": ["u", "a"], "edges": [["u", "a"]], "caption": "The question reaches your app." },
    { "active": ["a", "r"], "edges": [["a", "r"]], "status": { "r": "5 passages" }, "caption": "The app fetches relevant passages." },
    { "active": ["a", "m"], "edges": [["a", "m"]], "status": { "m": "generating" }, "caption": "The app sends a built prompt to the model." },
    { "active": ["m", "v"], "edges": [["m", "v"]], "status": { "v": "checking" }, "caption": "The validator checks the reply." },
    { "active": ["v", "u"], "edges": [["v", "u"]], "status": { "v": "passed" }, "caption": "Only a valid answer reaches the user." }
  ]
}
```

???
Step through it. The app receives the question and searches for passages. It builds the prompt and calls the model, which is the only non-deterministic step. Then the validator checks the reply before anything reaches the user, and the call is logged.

---

<!-- layout: section -->
# Variable and untrusted
Why you check every completion.

???
Model output differs from ordinary function output in two ways. It varies between calls, and it cannot be trusted to be correct or safe.

---

<!-- layout: anim -->
# Same prompt, five runs
```anim
{
  "type": "table",
  "title": "One prompt, five runs (illustrative)",
  "columns": ["run", "raw output", "exact match?"],
  "frames": [
    { "rows": [["1", "billing", "yes"]], "caption": "Run 1 returns exactly one queue name." },
    { "rows": [["1", "billing", "yes"], ["2", "Billing", "no"], ["3", "billing.", "no"]], "highlight": [[1, 1], [2, 1]], "caption": "Runs 2 and 3 change case and punctuation." },
    { "rows": [["1", "billing", "yes"], ["2", "Billing", "no"], ["3", "billing.", "no"], ["4", "Queue: billing", "no"], ["5", "billing", "yes"]], "highlightRows": [0, 4], "caption": "Only two of five pass a naive check, though all mean billing." }
  ]
}
```

???
These outputs are illustrative. All five runs mean billing to a person, yet only two pass an exact string comparison. The fault is in the parser, not the model's judgement. Normalise and validate against an allowlist instead.

---

<!-- layout: bullets -->
# Why output varies
- **Sampling** picks tokens at random from a distribution
- **Wording**: small prompt edits change answers
- **Model updates** change behaviour behind the same name
- **Context** differs per call: history, retrieved documents

???
Sampling is the subject of lesson three. Even with randomness turned down, many hosted APIs do not promise identical output. And your own app changes the effective prompt every time it adds different history or documents.

---

<!-- layout: compare -->
# Variable versus untrusted
## Variable
- Format drifts: case, punctuation, extra words
- Answers change between calls
- Fix with schemas and tolerant validation
## Untrusted
- Fluent but false answers
- Instructions hidden in data get followed
- Never pipe into SQL, shell or payments unchecked

???
Variability is a reliability problem. Untrustworthiness is a correctness and security problem. Prompt injection, where data steers the model, is the first item in the OWASP Top 10 for LLM applications.

---

<!-- layout: code -->
# Validate against an allowlist
```python
QUEUES = {"billing", "shipping", "account",
          "technical", "returns", "other"}

def parse_queue(raw: str) -> str | None:
    cleaned = (raw.strip().lower()
               .removeprefix("queue:").strip().rstrip("."))
    return cleaned if cleaned in QUEUES else None

parse_queue("Queue: billing")   # 'billing'
parse_queue("urgent")           # None -> retry or human
```

???
This small function accepts harmless format drift and rejects anything outside the six queues. That includes "urgent", written because a customer told the model to. The rejected case still needs a plan: retry once, use a rule, or send it to a person.

---

<!-- layout: diagram -->
# Should this task use an LLM?
```mermaid
flowchart TD
    Q["Messy language input?"] -->|no| C[Ordinary code]
    Q -->|yes| R["Rule good enough?"]
    R -->|yes| C
    R -->|no| E["Errors checkable or tolerable?"]
    E -->|no| H[Human in charge]
    E -->|yes| L[LLM with validation]
```

???
Ask these questions in order. Can ordinary code do it? Can a rule get most of the way? And can you detect or absorb the model's mistakes? Only then reach for a model, with validation around it.

---

<!-- layout: compare -->
# Good fit and poor fit
## Good fit
- Classify free text into fixed labels
- Extract fields you can validate
- Draft text a human will edit
## Poor fit
- Arithmetic and exact lookups
- Today's prices or stock levels, without a tool
- High-stakes decisions with no review

???
The pattern is simple. Models are good with messy language where an answer can be checked or is reviewed. They are poor at exact work, fresh facts they were never given, and decisions where an unnoticed error is costly.

---

<!-- layout: numbers -->
# Worked example: ticket routing, fixed
- **200** held-out tickets as the eval set
- **71% → 95%** keyword baseline to validated prompt
- **40 a day** reach human triage after one retry
- **About $19 a month** at hypothetical small-model prices

???
We measured a keyword baseline first, then a prompt with an allowlist validator. Invalid answers get one retry and then go to a human, so nothing is lost. At a hypothetical twenty-five cents per million input tokens, routing four thousand tickets a day costs about nineteen dollars a month.

---

<!-- layout: quiz -->
# A model is right 95% of the time. When is that not good enough?
- When the prompt is longer than 1,000 tokens
- When errors are silent and each one is costly (correct)
- When temperature is above 0
- When the model is hosted rather than local

???
Accuracy alone does not decide fit. If you can catch the five percent and route it to a person, ninety-five percent can be fine. If wrong answers go unnoticed and move money or data, it is not.

---

<!-- layout: recap -->
# Recap
- An LLM app is ordinary code around **one probabilistic part**
- The model sees only this call's prompt, as one stream of text
- Treat output as **variable** and **untrusted**
- Validate, then retry, fall back or ask a human
- Use models for messy language; code for exact work
- Measure on a **held-out eval set**, not a demo

???
That is the frame for everything that follows. Next we look inside the prompt itself: how text becomes tokens, and why token counts drive cost, limits and context budgets.
