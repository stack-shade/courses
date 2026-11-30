---
title: "Guardrails, safety and privacy"
subtitle: "Module 5: Production"
---

<!-- layout: title -->
# Guardrails, safety and privacy
Check what goes in and out, and keep personal data small and short-lived.

???
This lesson covers the checks around a model and the personal data that flows through them. We will place guardrails cheapest first, measure their false positives, and handle personal data across prompts, logs and providers.

---

<!-- layout: numbers -->
# A month of support traffic (illustrative)
- **100,000** messages per day
- **2%** flagged by a hasty filter: **2,000** customers refused daily
- **Forever** retention of full prompts with phone numbers

???
These are system failures, not model failures. Out-of-scope questions get confident answers. A rushed filter refuses thousands of legitimate customers. And the logs have become the biggest store of personal data in the company.

---

<!-- layout: diagram -->
# Checkpoints, not a wall
```mermaid
flowchart LR
    U[Input] --> I[Input checks]
    I --> M[Model]
    M --> T[Tool checks]
    M --> O[Output checks]
    O --> S[User]
    O --> H[Human review]
```
Each checkpoint passes, blocks or routes to a slower path.

???
Guardrails sit before the model, around tool calls, and after the model. Each one has three outcomes, not two. The middle outcome, routing to a slower and more careful path, is often the most useful.

---

<!-- layout: bullets -->
# Cheapest checks first
- **Rules:** length, schema, card-number regex, under 1 ms
- **Classifiers:** broad harm categories, tens of milliseconds
- **Model graders:** nuanced policy, hundreds of milliseconds or more
- **Humans:** hard and high-stakes cases only

???
Order checks by cost and stop early when one decides. Deterministic rules catch known patterns almost for free. Classifiers cover broad categories. Save model graders and people for the cases that need them. The latencies are illustrative.

---

<!-- layout: compare -->
# Input checks versus output checks
## Input
- Size and format limits
- Scope router: redirect off-topic requests
- Moderation for disallowed requests
- Redact personal data
## Output
- Schema validation
- Policy and grounding checks
- Leak checks for secrets and PII
- Link and image filtering

???
Input checks decide whether and how a request reaches the model. Output checks decide whether an answer can be shown. General moderation scores are one input, but your policy is specific to your business, so you need your own checks too.

---

<!-- layout: diagram -->
# Check input in parallel with generation
```mermaid
sequenceDiagram
    participant A as App
    participant C as Check
    participant M as Model
    A->>C: classify
    A->>M: start generation
    C-->>A: allowed
    M-->>A: tokens shown
```
If blocked, cancel and discard. Hold tokens until the verdict.

???
Start the check and the model at the same time. Almost every request is allowed, so you save the check's latency on nearly all traffic. On the rare blocked request you waste a few tokens. Hold early tokens until the verdict arrives.

---

<!-- layout: compare -->
# Checking streamed output
## Safer
- Buffer the whole answer
- Or release sentence windows after each passes
- For medical, legal, financial features
## Faster
- Stream freely, check at the end
- Retract the message if it fails
- For low-stakes features

???
Streaming shows text before a full check can run. Buffering is safest but loses streaming. Sentence windows are a good middle. Check-and-retract keeps speed, but the user may already have read the text, so use it only where that is acceptable.

---

<!-- layout: anim -->
# Two requests through the pipeline
```anim
{
  "type": "graph",
  "title": "Guardrail pipeline",
  "nodes": [
    { "id": "u", "label": "Request", "col": 0, "row": 1 },
    { "id": "r", "label": "Rules", "col": 1, "row": 1 },
    { "id": "c", "label": "Classifier", "col": 2, "row": 1 },
    { "id": "m", "label": "Model", "col": 3, "row": 1 },
    { "id": "o", "label": "Output check", "col": 4, "row": 1 },
    { "id": "x", "label": "Redirect", "col": 2, "row": 3 }
  ],
  "edges": [
    { "from": "u", "to": "r" },
    { "from": "r", "to": "c" },
    { "from": "c", "to": "m" },
    { "from": "m", "to": "o" },
    { "from": "c", "to": "x", "label": "out of scope" }
  ],
  "frames": [
    { "active": ["u", "r", "c"], "edges": [["u", "r"], ["r", "c"]], "status": { "c": "billing" }, "caption": "A billing question passes the rules and is in scope." },
    { "active": ["m", "o"], "edges": [["c", "m"], ["m", "o"]], "status": { "o": "pass" }, "caption": "The model answers and the output check passes." },
    { "active": ["u", "r", "c"], "edges": [["u", "r"], ["r", "c"]], "status": { "c": "legal advice" }, "caption": "A second request asks for legal advice." },
    { "active": ["x"], "edges": [["c", "x"]], "status": { "x": "redirected" }, "caption": "It stops before the model and gets a helpful redirect." }
  ]
}
```

???
The first request passes each checkpoint and is answered. The second is labelled out of scope by the classifier and redirected. It never costs a model call. That is the value of putting cheap checks first.

---

<!-- layout: section -->
# False positives versus harm
No threshold is free.

???
Every classifier gives a score and you pick a threshold. Lower thresholds block more harm and more innocent users. You have to measure both sides.

---

<!-- layout: numbers -->
# When harm is rare, precision is low
- **100** harmful messages in **100,000**
- **90** caught: recall **90%**
- **1,900** legitimate messages blocked too
- **4.5%** precision: most blocks are wrong

???
With only point one percent harmful traffic, a small false positive rate on the rest swamps the true blocks. Ninety divided by one thousand nine hundred ninety is about four and a half percent. This is why you measure on a labelled set before choosing a threshold.

---

<!-- layout: bullets -->
# Tiered outcomes beat one threshold
- High score: block, with a helpful message
- Middle: cautious answer plus output check, or human review
- Low: pass
- Thresholds per category; re-measure every release

???
In the worked example, a middle band turned sixteen hundred refusals a day into helped customers, while the twenty harmful messages in that band still faced an output check. Let users report wrong blocks, and add each report to your eval set.

---

<!-- layout: diagram -->
# One message, many copies
```mermaid
flowchart TD
    U["Message with PII"] --> P["App"]
    P --> M["Provider"]
    P --> L["Logs and traces"]
    P --> C["Cache"]
    P --> E["Eval sets"]
    P --> V["Vector index"]
```
Privacy work is mostly cutting this fan-out.

???
Personal data in one message can be copied to the provider, logs, traces, caches, eval sets and memory. Each copy has its own access list and lifetime. Minimise what enters, and you shrink every copy at once.

---

<!-- layout: anim -->
# Pseudonymising before the model call
```anim
{
  "type": "table",
  "title": "Placeholders for personal values",
  "columns": ["original", "placeholder", "sent to model"],
  "frames": [
    { "rows": [["asha.k@example.com", "-", "no"], ["+44 20 7946 0958", "-", "no"], ["plan name", "-", "no"]], "caption": "The message has an email, a phone number and a plan." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "placeholder"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan name", "-", "no"]], "highlight": [[0, 1], [1, 1]], "caption": "Email and phone become stable placeholders." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "placeholder"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan name", "kept", "as is"]], "highlight": [[2, 2]], "caption": "The plan is not personal and is needed, so it stays." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "restored"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan name", "kept", "as is"]], "highlightRows": [0], "caption": "The server-side map restores the email in the reply." }
  ]
}
```

???
Structured values like emails and phone numbers are replaced with stable placeholders, so the model can still refer to them. The mapping stays on your server and restores values in the final answer. Names and addresses need proper entity detection, and some will still slip through.

---

<!-- layout: bullets -->
# Logs, traces and providers
- Redact before writing; sample full text
- Restrict and audit access to full-text logs
- Automatic retention windows; tag every record with a user ID
- Never put personal answers in a shared cache
- Check and record your provider's retention terms

???
Logs quietly become the biggest store of personal data. Redact, sample, restrict and expire. A user ID on every record is what makes deletion requests possible. And the provider is another copy, so read its current data usage terms.

---

<!-- layout: quiz -->
# A filter blocks 45 of 50 harmful and 500 legitimate messages. Precision?
- 90%
- About 8%  (correct)
- 50%
- 99%

???
Precision is true blocks divided by all blocks: forty-five over five hundred forty-five, about eight percent. Ninety percent is the recall. Low precision for rare harms is normal, which is why tiered outcomes help.

---

<!-- layout: recap -->
# Recap
- Checkpoints at input, tools and output: pass, block or route
- Cheapest first; parallel input checks; pick a streaming strategy
- Measure precision and recall; tier outcomes; refuse helpfully
- Minimise and pseudonymise personal data
- Redact, sample, restrict and expire every copy

???
Guardrails and privacy controls are about placing the right check in the right spot and measuring what it costs. Next, observability: how you see what is actually happening in production and feed it back into evals.
