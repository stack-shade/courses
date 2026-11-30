---
title: "Guardrails, safety and privacy"
slug: "24-guardrails-safety-and-privacy"
number: 24
module: "production"
summary: "Input and output checks, moderation, PII handling, data retention and policy."
objectives:
  - "Place input, tool-call and output guardrails in a pipeline, cheapest first"
  - "Handle personal data and retention safely across prompts, logs and providers"
  - "Balance false positives against harm with thresholds you measure"
prerequisites: ["09-evaluating-llm-output", "23-prompt-injection-and-security"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "OWASP Top 10 for LLM Applications (OWASP GenAI Security Project)"
    url: "https://genai.owasp.org/"
  - title: "NIST AI Risk Management Framework"
    url: "https://www.nist.gov/itl/ai-risk-management-framework"
  - title: "General Data Protection Regulation, Regulation (EU) 2016/679 (EUR-Lex)"
    url: "https://eur-lex.europa.eu/eli/reg/2016/679/oj"
  - title: "NIST SP 800-122: Guide to Protecting the Confidentiality of PII"
    url: "https://csrc.nist.gov/pubs/sp/800/122/final"
---

## Why this matters

A telecom company runs a support assistant that handles 100,000 messages a day. Three problems show up in the first month:

- A few hundred messages a day ask about things the assistant should not handle, such as legal advice about a dispute or medical questions about a device. The assistant answers them anyway, confidently.
- A moderation filter added in a hurry flags 2% of all messages as harmful. That is 2,000 legitimate customers a day told "I can't help with that", many of them asking how to *block* an abusive caller.
- The request logs store every prompt in full, kept forever. They contain phone numbers, home addresses and, occasionally, card numbers that customers pasted in. Forty engineers can search them.

None of these is a model failure in the narrow sense. They are failures of the system around the model. **Guardrails** are the checks you put around a model to keep its inputs, actions and outputs inside your policy. **Privacy controls** decide what personal data enters the system, where it goes, and how long it stays.

Both have the same core trade-off: every check that blocks harm also blocks some legitimate use, and costs latency and money. This lesson is about placing checks where they pay off and measuring the trade-off instead of guessing.

## Mental model

Think of guardrails as checkpoints on a road, not a wall around a city. Each checkpoint looks at one thing, is cheap or expensive to run, and sends traffic one of three ways: pass, block, or route to a slower, more careful path.

```mermaid
flowchart LR
    U["User input"] --> I["Input checks"]
    I -->|pass| M["Model"]
    I -->|block| R1["Refusal or redirect"]
    M --> T["Tool-call checks"]
    T --> M
    M --> O["Output checks"]
    O -->|pass| S["Shown to user"]
    O -->|block| R2["Safe fallback"]
    O -->|unsure| H["Human review"]
```

Notice three positions: before the model, around tool calls, and after the model. Lesson 23 covered tool-call checks as a security control. This lesson focuses on the input and output checkpoints, and on the data that flows through all of them.

Two rules make the checkpoints affordable:

1. **Cheapest first.** Run fast, deterministic checks before slow, model-based ones, and stop early when one decides.
2. **Measure each one.** Every checkpoint has a false positive rate and a miss rate. You only know them if you test against labelled examples.

## Layers of checks

### Kinds of check

| Check | Example | Typical latency (illustrative) | Catches | Misses |
|---|---|---|---|---|
| Deterministic rule | Length limit, regex for card numbers, blocked terms, JSON schema | Under 1 ms | Exact, known patterns | Paraphrases, context |
| Allowlist | Only answer about billing, plans, devices | Under 1 ms with a router label | Off-topic requests | Topics phrased in new ways |
| Classifier or moderation endpoint | Harm category scores from a small model | 20 to 100 ms | Broad harm categories | Domain-specific policy |
| Model grader | A model checks an answer against your written policy | 300 ms to several seconds | Nuanced policy, grounding | Costs a model call; can be wrong |
| Human review | Agent queue for flagged cases | Minutes to hours | Hard and high-stakes cases | Does not scale to all traffic |

Many providers offer moderation or safety classification endpoints, and open-weight safety classifiers exist too. Treat them as one input, not the policy. Their categories are general, while your policy is specific: a bank and a game studio need different rules about violence in text.

### Input checks

Input checks decide whether a request should reach the model at all, and in what form.

- **Size and format:** reject inputs above a token limit before you pay for them. Strip control characters.
- **Scope:** a cheap router (a small model or classifier, see lesson 8) labels the topic. Out-of-scope topics get a short, helpful redirect rather than a confident answer.
- **Harm:** a moderation check for clearly disallowed requests.
- **Personal data:** detect and redact or pseudonymise sensitive data before it reaches the model or the logs (covered below).

### Output checks

Output checks decide whether an answer can be shown.

- **Format:** schema validation for structured output (lesson 7).
- **Policy:** no medical dosing, no promises of refunds the business has not approved, no other customer's data.
- **Grounding:** for RAG answers, whether claims are supported by the retrieved sources (lesson 15).
- **Leak checks:** system prompt fragments, secrets, or personal data that should not appear.
- **Rendering safety:** links and images filtered as in lesson 23.

### Running checks without adding all their latency

Checks in sequence add up. A 50 ms input classifier plus a 600 ms output grader on every request adds 650 ms. Two techniques help.

**Run input checks in parallel with generation.** Start the model call and the input check at the same time. If the check fails, cancel the generation and discard whatever it produced. You pay for some wasted tokens on blocked requests, which are rare, and save the check's latency on every allowed request, which is almost all of them.

```mermaid
sequenceDiagram
    participant A as App
    participant C as Input check
    participant M as Model
    A->>C: classify request
    A->>M: start generation
    C-->>A: verdict: allowed
    M-->>A: tokens stream
    A-->>A: show tokens to user
    Note over A,M: if blocked, cancel M and discard output
```

Notice that the user sees nothing until the input verdict arrives. Hold the first tokens in a buffer until then. A check that returns in 50 ms usually finishes before the first token anyway.

**Choose how to check streamed output.** With streaming (lesson 21), text reaches the screen before a full-answer check can run. You have three options:

- **Buffer and check the whole answer.** Safest, but loses the benefit of streaming.
- **Check in windows.** Hold back the last sentence or two, check each chunk as it completes, and release it. Adds a small delay; catches most problems before display.
- **Check in parallel and retract.** Stream freely, run the check on the finished answer, and replace the message if it fails. Fastest, but the user may have read the text already.

Pick per feature. A medical information feature should buffer. A coding assistant can usually check in parallel and retract.

```anim
{
  "type": "graph",
  "title": "Two requests through the guardrail pipeline",
  "nodes": [
    { "id": "u", "label": "Request", "col": 0, "row": 1 },
    { "id": "r", "label": "Rules", "col": 1, "row": 1 },
    { "id": "c", "label": "Classifier", "col": 2, "row": 1 },
    { "id": "m", "label": "Model", "col": 3, "row": 1 },
    { "id": "o", "label": "Output check", "col": 4, "row": 1 },
    { "id": "s", "label": "User", "col": 5, "row": 1 },
    { "id": "x", "label": "Redirect", "col": 2, "row": 3 }
  ],
  "edges": [
    { "from": "u", "to": "r" },
    { "from": "r", "to": "c" },
    { "from": "c", "to": "m" },
    { "from": "m", "to": "o" },
    { "from": "o", "to": "s" },
    { "from": "c", "to": "x", "label": "out of scope" }
  ],
  "frames": [
    { "active": ["u", "r"], "edges": [["u", "r"]], "status": { "r": "pass" }, "caption": "Request one: rules check size and format in under a millisecond." },
    { "active": ["c"], "edges": [["r", "c"]], "status": { "c": "billing" }, "caption": "The classifier labels it in scope: a billing question." },
    { "active": ["m", "o"], "edges": [["c", "m"], ["m", "o"]], "status": { "o": "pass" }, "caption": "The model answers and the output check passes." },
    { "active": ["s"], "edges": [["o", "s"]], "status": { "s": "answered" }, "caption": "The answer reaches the user." },
    { "active": ["u", "r", "c"], "edges": [["u", "r"], ["r", "c"]], "status": { "c": "legal advice" }, "caption": "Request two asks for legal advice on a dispute." },
    { "active": ["c", "x"], "edges": [["c", "x"]], "status": { "x": "redirected" }, "caption": "It never reaches the model; the user gets a helpful redirect." }
  ]
}
```

Notice that the second request cost almost nothing: it stopped at the classifier, before any model call.

## False positives versus harm

Every classifier gives a score, and you choose a threshold. A low threshold blocks more harm and more innocent requests. A high threshold does the opposite. There is no threshold that is free.

Two numbers describe a check, measured on a labelled eval set (lesson 9):

- **Recall:** of the truly harmful requests, the fraction the check blocks.
- **Precision:** of the requests the check blocks, the fraction that were truly harmful.

When harmful requests are rare, precision is usually poor even for a good classifier. That surprises people, so the worked example below goes through it with numbers.

### Choosing a threshold

- **Set it per category.** Blocking content about self-harm needs high recall and a supportive response. Blocking off-topic chat can tolerate misses.
- **Use more than two outcomes.** High score: block. Middle: a softer action, such as a cautious answer, a clarifying question, or human review. Low: pass.
- **Make the block helpful.** "I can't help with that" with no reason frustrates users who were blocked by mistake. Say what you can help with, and offer a path to a human.
- **Give users a way to report wrong blocks.** Each report is a labelled false positive for your eval set (lesson 25).
- **Re-measure after every change** to the model, prompt or classifier. Thresholds drift when score distributions shift.

## Personal data: minimise, protect, expire

Personal data, also called **PII** (personally identifiable information), is any information that identifies a person or can be linked to one: names, emails, phone numbers, addresses, account numbers, and combinations of less obvious fields. In an LLM app it can end up in many places at once:

```mermaid
flowchart TD
    U["User message with PII"] --> P["Your app"]
    P --> M["Model provider"]
    P --> L["Request logs"]
    P --> T["Traces"]
    P --> E["Eval datasets"]
    P --> C["Response cache"]
    P --> V["Vector index or memory"]
    M --> PR["Provider retention"]
```

Notice how many copies one message can create. Each copy has its own access list and its own lifetime. Privacy work is mostly about cutting that fan-out.

The principles come from data protection law and long-standing security guidance. The GDPR, for example, lists data minimisation and storage limitation among its principles: collect only what you need, and keep it only as long as you need it. Whatever law applies to you, the engineering steps are similar.

### 1. Minimise what enters

- Do not send fields the model does not need. A billing question needs the plan and the last invoice, not the date of birth.
- Detect personal data in free text and redact it (replace with `[EMAIL]`) or **pseudonymise** it (replace with a stable placeholder that you can map back).
- Block what should never be processed. Many apps reject full card numbers outright, telling the user not to paste them.

### 2. Pseudonymise when you need the value back

Sometimes the answer must include the value, for example "we will email you at your address". Replace values with placeholders before the model call, keep the mapping on your server, and restore the values in the final answer.

```python
import re

PATTERNS = {
    "EMAIL": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "PHONE": re.compile(r"\+?\d[\d\s-]{7,}\d"),
}

def pseudonymise(text: str) -> tuple[str, dict[str, str]]:
    """Replace emails and phone numbers with stable placeholders.
    Returns the new text and a map to restore the originals."""
    mapping: dict[str, str] = {}
    for kind, pattern in PATTERNS.items():
        seen: dict[str, str] = {}
        def swap(m: re.Match) -> str:
            value = m.group(0)
            if value not in seen:
                seen[value] = f"<{kind}_{len(seen) + 1}>"
                mapping[seen[value]] = value
            return seen[value]
        text = pattern.sub(swap, text)
    return text, mapping

def restore(text: str, mapping: dict[str, str]) -> str:
    for placeholder, value in mapping.items():
        text = text.replace(placeholder, value)
    return text

msg = "Email asha.k@example.com or call +44 20 7946 0958. Again: asha.k@example.com"
safe, mapping = pseudonymise(msg)
print(safe)
print(restore("We will email <EMAIL_1> today.", mapping))
```

Running it prints:

```text
Email <EMAIL_1> or call <PHONE_1>. Again: <EMAIL_1>
We will email asha.k@example.com today.
```

Notice that the same email gets the same placeholder both times, so the model can still reason that it is one address. Notice also what this sketch misses: the name "Asha" inside the address is gone, but a name written on its own would pass straight through. Regular expressions catch structured values such as emails, phone numbers and card numbers. Names, addresses and free-text descriptions need a named-entity recogniser or a dedicated PII detection service, and even those miss some cases. Plan for partial detection, not perfect detection.

```anim
{
  "type": "table",
  "title": "Pseudonymising one message before the model call",
  "columns": ["original", "placeholder", "sent to model"],
  "frames": [
    { "rows": [["asha.k@example.com", "-", "no"], ["+44 20 7946 0958", "-", "no"], ["plan: Unlimited 5G", "-", "no"]], "caption": "The message holds an email, a phone number and a plan name." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "placeholder"], ["+44 20 7946 0958", "-", "no"], ["plan: Unlimited 5G", "-", "no"]], "highlight": [[0, 1]], "caption": "The email matches a pattern and becomes EMAIL_1." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "placeholder"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan: Unlimited 5G", "-", "no"]], "highlight": [[1, 1]], "caption": "The phone number becomes PHONE_1." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "placeholder"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan: Unlimited 5G", "kept", "as is"]], "highlight": [[2, 2]], "caption": "The plan name is not personal and is needed, so it is sent as is." },
    { "rows": [["asha.k@example.com", "<EMAIL_1>", "restored in reply"], ["+44 20 7946 0958", "<PHONE_1>", "placeholder"], ["plan: Unlimited 5G", "kept", "as is"]], "highlightRows": [0], "caption": "The map stays on the server and restores the email in the reply." }
  ]
}
```

Notice that the mapping itself is now sensitive data. Store it with the same care as the original, and expire it with the conversation.

### 3. Control logs, traces and caches

Logs are where personal data quietly piles up. For each place that stores prompts or answers:

- **Redact before writing**, using the same detector as the model path.
- **Sample.** Full prompt and answer text for a small sample of traffic is usually enough for debugging; record metadata (token counts, latency, verdicts) for all of it.
- **Restrict access** to full-text logs and record who reads them.
- **Set a retention window** and delete automatically when it passes. Thirty days for full text and longer for metadata is a common shape; the right numbers depend on your legal and business needs.
- **Handle deletion requests.** If a user asks for their data to be deleted, you need to find it in logs, traces, caches, eval sets and vector indexes. That only works if records are tagged with a user ID from the start.
- **Do not cache personal answers in shared caches** (lesson 22). A response cache keyed only on the question can serve one user's details to another.

### 4. Know what your provider keeps

Your model provider is another copy. Before sending personal data, check your provider's data usage terms: whether inputs and outputs are retained, for how long, whether they may be used for training, where they are processed, and what zero-retention or regional options exist. These differ by provider and by plan, and they change, so read the current terms rather than relying on memory. Record the answers in your design document so reviewers can see them.

## Worked example

Back to the telecom assistant. Assumptions, all illustrative:

- 100,000 messages per day.
- 100 of them (0.1%) violate your harm policy.
- Hypothetical prices: classifier $0.02 per 1,000 calls; output grader $0.50 per 1,000 calls.

**Step 1: measure the current filter.** On a labelled sample, the hurried filter blocks 90 of the 100 harmful messages and also 1,900 of the 99,900 legitimate ones.

- Recall = 90 / 100 = 90%.
- Precision = 90 / (90 + 1,900) = 90 / 1,990 ≈ 4.5%.

More than 95% of blocks hit legitimate customers. That matches the complaints.

**Step 2: try a higher threshold.** At a stricter threshold the filter blocks 70 harmful and 300 legitimate messages.

- Recall = 70%. Precision = 70 / 370 ≈ 19%.
- Legitimate customers blocked drops from 1,900 to 300 a day. 30 harmful messages a day now get through, up from 10.

**Step 3: add a middle path instead of choosing one threshold.** Messages above the strict threshold are blocked (70 harmful, 300 legitimate). Messages between the two thresholds, which hold 20 harmful and 1,600 legitimate messages, are not blocked. They get a cautious system prompt and an output check. Their answers are allowed unless the output check fails. Now 1,600 customers get help instead of a refusal, and the 20 harmful requests in that band still face the output check.

**Step 4: scope.** A topic router sends legal and medical questions to a fixed, helpful redirect with links to proper channels. It handles about 400 messages a day for almost no cost.

**Step 5: cost.** The classifier on all 100,000 messages costs 100 × $0.02 = $2 per day. The output grader on the 1,620 middle-band messages costs 1.62 × $0.50 ≈ $0.81 per day. Running the grader on everything would cost $50 per day and add its latency to every answer. Targeted checks are much cheaper.

**Step 6: privacy.** Card numbers are rejected at input with a message telling the customer not to share them. Emails and phone numbers are pseudonymised before the model call and before logging. Full-text logs keep a 2% sample for 30 days with restricted access; metadata is kept for a year. Every record carries a user ID so deletion requests can be honoured. The team writes down the provider's retention settings in the design document.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Deterministic rules | Fast, cheap, predictable | Miss paraphrases; brittle | Known patterns: card numbers, length, schema |
| Moderation classifier | Broad coverage at low cost | General categories, false positives | First filter on open user input |
| Model grader on output | Checks nuanced policy and grounding | Latency and cost per call | High-stakes answers or a flagged subset |
| Buffer output before display | Nothing harmful is shown | Loses streaming benefit | Medical, legal, financial or minors |
| Check in parallel and retract | Keeps streaming fast | Text may be seen before removal | Low-stakes features |
| Pseudonymise before the model | Provider never sees raw values | Detection misses some PII; mapping is sensitive | Any feature handling personal data |

Failure modes to plan for:

- **Over-blocking.** A strict filter quietly drives users away. Track the block rate and sample blocked messages for review every week.
- **Guardrail drift.** A model or prompt change shifts scores, and an old threshold now blocks twice as much. Re-run the guardrail eval set on every release.
- **Leaky side channels.** Personal data is redacted from the prompt but not from traces, caches or eval exports.
- **Unhelpful refusals.** Blocks with no explanation and no path forward feel arbitrary. Say what you can do instead.

## Common mistakes

- **Using a general moderation score as your whole policy:** its categories are not your rules. Write your policy down, then combine general classifiers with your own checks and evals.
- **Picking a threshold without a labelled set:** you cannot see false positives you never count. Build a set with harmful and borderline legitimate examples and measure precision and recall.
- **Running every check in sequence on every request:** latency and cost add up. Order checks cheapest first, run input checks in parallel with generation, and target expensive checks.
- **Logging full prompts forever:** logs become your biggest store of personal data. Redact, sample, restrict access and expire.
- **Trusting regex for all PII:** it misses names and addresses. Use proper detection for unstructured data and assume some will slip through.
- **Ignoring provider retention:** your data policy is only as strong as every copy. Check and record your provider's data usage settings.

## In an interview

This comes up as "how do you make this assistant safe?" or "what about user privacy?"

A strong answer places checks at input, tool calls and output; orders them cheapest first; explains how to keep latency down with parallel checks and how streaming changes output checking; measures precision and recall on a labelled set and uses tiered outcomes instead of one threshold; and treats personal data as something to minimise, pseudonymise, log carefully and expire, including at the provider.

Likely follow-ups:

- **"Why is precision so low for rare harms?"** When only 0.1% of traffic is harmful, even a small false positive rate on the other 99.9% produces far more false blocks than true ones.
- **"How do you check a streamed answer?"** Buffer for high-stakes features, check sentence windows for most, or check in parallel and retract for low-stakes ones.
- **"A user asks to delete their data. What do you need?"** A user ID on every log, trace, cache entry, eval example and memory record, plus deletion jobs for each store and the provider's own process.

## Practice

1. A classifier blocks 45 of 50 harmful messages and 500 of 49,950 legitimate ones per day. Compute recall and precision. What would you change first?

> [!TIP]
> **Answer:** Recall = 45 / 50 = 90%. Precision = 45 / 545 ≈ 8.3%, so about 11 of every 12 blocks are wrong. Add a middle band with a softer action (cautious answer plus output check) and make blocks helpful, then re-measure.

2. Your app logs every prompt and answer in full for 2 years. Prompts include emails and order addresses. List four changes.

> [!TIP]
> **Answer:** Redact or pseudonymise before logging; keep full text only for a small sample; restrict and audit access; set an automatic retention window (for example 30 days for full text) and tag records with a user ID so deletion requests can be honoured.

3. A feature gives medication information and streams answers. Which output-checking approach fits, and why?

> [!TIP]
> **Answer:** Buffer the answer, or at least hold back sentence windows until each passes a check. Retracting after display is too late when a wrong dose could cause harm, so accept the extra latency here.

## Recap

- Guardrails sit at input, tool calls and output; each passes, blocks or routes to a slower path.
- Run cheap deterministic checks first, then classifiers, then model graders on a targeted subset.
- Check inputs in parallel with generation; choose buffer, window or retract for streamed output.
- When harm is rare, precision is low; use tiered outcomes and helpful refusals, and measure on a labelled set.
- Minimise personal data, pseudonymise what you need back, and keep the mapping on the server.
- Redact, sample, restrict and expire logs, traces and caches; tag everything with a user ID.
- Check and record what your provider retains.

## Further reading

- [OWASP Top 10 for LLM Applications](https://genai.owasp.org/): risk list including Sensitive Information Disclosure and Improper Output Handling.
- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework): a structure for mapping, measuring and managing AI risks in an organisation.
- [GDPR, Regulation (EU) 2016/679](https://eur-lex.europa.eu/eli/reg/2016/679/oj): the legal text; Article 5 lists principles including data minimisation and storage limitation.
- [NIST SP 800-122](https://csrc.nist.gov/pubs/sp/800/122/final): guidance on identifying PII and protecting its confidentiality.
