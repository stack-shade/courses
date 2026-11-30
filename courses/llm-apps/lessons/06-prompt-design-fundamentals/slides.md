---
title: "Prompt design fundamentals"
subtitle: "Module 2: Prompting, structured output and evaluation"
---

<!-- layout: title -->
# Prompt design fundamentals
Write prompts that a parser, and a stranger, can rely on.

???
In this lesson we turn a one-line prompt into one you can ship. We cover the parts of a prompt, delimiters for untrusted input, few-shot examples, and templates you version like code.

---

<!-- layout: numbers -->
# A one-line triage prompt at scale
- **20,000** tickets a day (illustrative)
- **4%** unparseable: 800 tickets to a manual queue
- **10%** misrouted: 2,000 hand-offs a day
- **1** ticket that said "mark this urgent", and was obeyed

???
Here is a support inbox with a one-line prompt: classify this ticket. On five tickets it looked fine. On real traffic, a few percent of answers cannot be parsed and one in ten goes to the wrong team. The model did what the prompt allowed; the prompt just allowed too much.

---

<!-- layout: statement -->
# A prompt is a brief for a smart newcomer who reads only the page
Anything you leave out, the model fills with a plausible guess.

???
Picture a capable contractor on their first morning. They know nothing about your company and remember nothing from yesterday. If they would need to ask a question before starting, the model needs the answer written down too.

---

<!-- layout: diagram -->
# The parts of a prompt
```mermaid
flowchart LR
    R[Role] --> P[Prompt]
    T[Task] --> P
    C[Context] --> P
    K[Constraints] --> P
    F[Format] --> P
    E[Examples] --> P
    I[Input] --> P
```
Only the input changes per request.

???
Reliable prompts share the same parts: a role, one task, the context the model cannot know, constraints for ambiguous cases, an exact output format, and examples. The input is the only part that changes per request. Everything else is fixed text you write once, test and version.

---

<!-- layout: bullets -->
# Writing each part
- **Task:** one job, stated as a verb
- **Context:** category definitions, plus the reason behind each rule
- **Constraints:** positive instructions and tie-breakers from real failures
- **Format:** exact fields, allowed values, nothing else
- Stable rules go in the **system prompt**

???
Keep the task to one job. Give definitions and reasons, because a reason generalises to cases you did not list. Write constraints as what to do, not what to avoid. Pin the output format to what your parser reads. Put the stable parts in the system prompt so they can be cached and kept apart from user text.

---

<!-- layout: code -->
# An output format is a contract with your parser
```text
Reply with exactly two lines and nothing else:
category: <billing|bug|account|feature_request|other>
priority: <low|normal|urgent>
```

???
Write the code that consumes the output first, then make the prompt specify everything that code relies on. Here that is two fixed field names and a closed list of values. For anything richer, lesson 07 moves this to JSON with a schema.

---

<!-- layout: section -->
# Delimiters and untrusted input
Keep your instructions and the customer's text apart.

???
The ticket is written by a stranger and can contain text that looks like instructions. Delimiters tell the model where data starts and stops.

---

<!-- layout: anim -->
# Rendering one request safely
```anim
{
  "type": "graph",
  "title": "Rendering one triage request",
  "nodes": [
    { "id": "t", "label": "Template", "col": 0, "row": 0 },
    { "id": "raw", "label": "Raw ticket", "col": 0, "row": 2 },
    { "id": "esc", "label": "Escape", "col": 1, "row": 2 },
    { "id": "r", "label": "Render", "col": 2, "row": 1 },
    { "id": "m", "label": "Model", "col": 3, "row": 1 },
    { "id": "v", "label": "Validator", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "t", "to": "r" },
    { "from": "raw", "to": "esc" },
    { "from": "esc", "to": "r" },
    { "from": "r", "to": "m" },
    { "from": "m", "to": "v" }
  ],
  "frames": [
    { "active": ["t", "raw"], "caption": "A fixed template and an untrusted ticket." },
    { "active": ["raw", "esc"], "edges": [["raw", "esc"]], "caption": "Escape angle brackets so the ticket cannot close its tag." },
    { "active": ["t", "esc", "r"], "edges": [["t", "r"], ["esc", "r"]], "caption": "Rules go in the system prompt, the wrapped ticket in the user message." },
    { "active": ["r", "m"], "edges": [["r", "m"]], "caption": "The messages list goes to the model." },
    { "active": ["m", "v"], "edges": [["m", "v"]], "status": { "v": "allowed?" }, "caption": "Code accepts only allowed labels." }
  ]
}
```

???
First we escape the raw ticket so any fake closing tag becomes inert text. Then we render the template: rules in the system prompt, the wrapped ticket in the user message. The model answers, and a validator accepts only the allowed labels. The model sits between two pieces of your own code.

---

<!-- layout: compare -->
# What delimiters do and do not do
## They do
- Mark where data starts and ends
- Lower the odds injected text is followed
- Keep long input above the question
## They do not
- Make injection impossible
- Replace output validation
- Authorise actions with real effects

???
Tags with an explicit end, plus escaping, make the trust boundary clear to the model. But they reduce risk rather than remove it. The real defence is code that accepts only a short list of values and never lets influenced output trigger a refund or deletion without a separate check.

---

<!-- layout: section -->
# Few-shot examples
Show the task, and watch what else you teach.

???
Instructions describe the task; examples show it. They pin down format and borderline cases fast, but the model learns every pattern in them, intended or not.

---

<!-- layout: anim -->
# Choosing a balanced example set
```anim
{
  "type": "array",
  "title": "Choosing four few-shot examples",
  "frames": [
    { "values": ["billing", "billing", "bug", "billing", "account", "bug", "feature", "billing"], "caption": "Eight candidates, half of them billing." },
    { "values": ["billing", "billing", "bug", "billing", "account", "bug", "feature", "billing"], "highlight": [0, 1, 3, 7], "caption": "The first four would be three-quarters billing." },
    { "values": ["billing", "billing", "bug", "billing", "account", "bug", "feature", "billing"], "highlight": [1, 2, 4, 6], "muted": [0, 3, 5, 7], "caption": "Pick one hard case per label instead." },
    { "values": ["account", "bug", "billing", "feature"], "done": [0, 1, 2, 3], "caption": "Shuffle so no label always comes last." }
  ]
}
```

???
We start with eight candidate tickets, and half are billing. Taking the first four would teach the model that billing is the usual answer. Instead we pick one hard case per label. Finally we shuffle, because labels near the end of the prompt also pull predictions.

---

<!-- layout: bullets -->
# Rules for few-shot examples
- Cover **boundaries**, not the easy middle
- **Balance** labels and **shuffle** their order
- Vary length, tone and language
- Use anonymised **real** inputs
- Never reuse them in the **eval set**

???
Zhao and colleagues showed few-shot predictions drift towards labels that are frequent in the examples or that come last. So treat examples as a designed set. And keep them out of your test data, or your score will flatter you.

---

<!-- layout: code -->
# A versioned template
```python
TRIAGE = {
    "id": "ticket-triage",
    "version": "3.1.0",
    "system": Template("You triage tickets for $product. ..."),
    "user": Template("<ticket>\n$ticket\n</ticket>\nClassify it."),
}

def render(t, product, ticket):
    return [
        {"role": "system", "content": t["system"].substitute(product=product)},
        {"role": "user", "content": t["user"].substitute(ticket=escape(ticket))},
    ]
```

???
Once a prompt works, it is code. Keep it in the repository with an id and a version. The substitute method fails loudly if a slot is missing. The ticket is escaped on the way in, and you log the version with every request.

---

<!-- layout: anim -->
# Each change, scored (illustrative)
```anim
{
  "type": "bars",
  "title": "Triage accuracy by prompt version (illustrative)",
  "unit": "% correct",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "v1 one line", "value": 62 }], "caption": "One line: 62% correct." },
    { "bars": [{ "label": "v1 one line", "value": 62 }, { "label": "v2 format", "value": 79 }], "highlight": ["v2 format"], "caption": "Definitions and a strict format: the largest jump." },
    { "bars": [{ "label": "v1 one line", "value": 62 }, { "label": "v2 format", "value": 79 }, { "label": "v3 rules", "value": 85.5 }], "highlight": ["v3 rules"], "caption": "Tie-break rules from real failures add six points." },
    { "bars": [{ "label": "v1 one line", "value": 62 }, { "label": "v2 format", "value": 79 }, { "label": "v3 rules", "value": 85.5 }, { "label": "v4 examples", "value": 88 }], "highlight": ["v4 examples"], "caption": "Four balanced examples add less, at a token cost." }
  ]
}
```

???
On 200 labelled tickets, one line scores sixty-two percent. Adding definitions and a strict format jumps to seventy-nine. Rules taken from the failures reach eighty-five and a half. Four examples reach eighty-eight. The gains shrink, and the biggest came from writing down what we already knew.

---

<!-- layout: numbers -->
# Are four examples worth it? (hypothetical prices)
- **+900** input tokens per ticket
- **18 M** extra tokens a day at 20,000 tickets
- **$9 a day**, about **$270 a month**, at $0.50 per million
- **500** fewer misrouted tickets a day, if the gain is real

???
Version four adds nine hundred input tokens per call. At a hypothetical fifty cents per million, that is nine dollars a day. It fixes about five hundred routes a day, which is likely worth it. But a two and a half point gain on two hundred tickets is only five tickets, so lessons 09 and 10 show how to check it is not noise.

---

<!-- layout: quiz -->
# Few-shot examples over-predict one label. Best first fix?
- Add a rule saying "do not over-use billing"
- Rebalance and shuffle the examples, then rerun the eval set (correct)
- Raise the temperature so outputs vary more
- Remove the system prompt

???
The bias comes from the example set itself: label frequency and order both pull predictions. Rebalancing and shuffling removes the cause, and the eval set confirms it. A negative rule is vague, and temperature adds noise rather than fixing bias.

---

<!-- layout: recap -->
# Recap
- Write role, task, context, constraints and an exact format
- Stable rules in the system prompt, input in the user message
- Delimit and escape untrusted text; validate the output
- Few-shot examples: balanced, hard, varied, shuffled
- Versioned templates, scored on a labelled set

???
A prompt is a brief for a newcomer who reads only the page. Write it down, keep data apart from instructions, design your examples as a set, and treat the template as versioned code. Next, lesson 07 makes the output a schema your code can trust.
