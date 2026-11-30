---
title: "Structured output"
subtitle: "Module 2: Prompting, structured output and evaluation"
---

<!-- layout: title -->
# Structured output
Turn "please reply in JSON" into a contract your code can trust.

???
In this lesson we make model output safe to feed into code. We write a schema, pick an output mode, see what constrained decoding does, and build a validation and repair loop with a fallback.

---

<!-- layout: numbers -->
# Small failure rates, big daily counts
- **20,000** tickets a day through triage (illustrative)
- **2%** malformed or off-schema replies (illustrative)
- **400** tickets a day that crash a parser or misroute

???
Our support inbox handles about twenty thousand tickets a day. If only two percent of replies are broken, that is four hundred tickets a day that crash a parser, land in the wrong queue or vanish. These rates are illustrative, so measure your own.

---

<!-- layout: diagram -->
# Ask, constrain, check, recover
```mermaid
flowchart LR
    S[Schema] --> M[Model]
    M --> V{Validate}
    V -->|valid| A[Use record]
    V -->|invalid| R[Repair prompt]
    R --> M
    V -->|out of attempts| H[Human queue]
```
Treat the model like an untrusted service behind an API.

???
The schema goes to the model, and the provider may constrain what it emits. Then we validate in our own code. If the reply fails, we send the errors back and try again a fixed number of times, then fall back to a human. Each layer catches what the one before it misses.

---

<!-- layout: code -->
# One schema, three jobs
```python
TICKET_SCHEMA = {
    "type": "object",
    "properties": {
        "evidence": {"type": "string", "maxLength": 300},
        "category": {"type": "string", "enum": [
            "billing", "bug", "account", "feature_request", "other"]},
        "priority": {"type": "string", "enum": ["low", "normal", "urgent"]},
        "customer_email": {"type": ["string", "null"]},
        "summary": {"type": "string", "maxLength": 200},
    },
    "required": ["evidence", "category", "priority",
                 "customer_email", "summary"],
    "additionalProperties": False,
}
```

???
A JSON Schema describes the shape: types, required fields, enums and whether extra fields are allowed. The same object instructs the model, configures the provider and drives your validator. Note that customer email is required but nullable: the model must answer, and null is a legal answer.

---

<!-- layout: bullets -->
# Four ways to get JSON
- **Prompt only:** describe the format; nothing is guaranteed
- **JSON mode:** always parses, shape unchecked
- **Schema-enforced mode:** matches the supported schema subset
- **Tool-based extraction:** read a forced tool call's arguments

???
Prompt only works on any model but fails most often. JSON mode removes syntax errors but you can still get the wrong fields. Schema-enforced mode is strongest where the provider supports it. Tool-based extraction defines a tool whose input schema is your record and makes the model call it.

---

<!-- layout: diagram -->
# Tool-based extraction
```mermaid
sequenceDiagram
    participant App
    participant Model
    App->>Model: ticket + record_ticket tool (required)
    Model-->>App: tool call with arguments
    App->>App: validate arguments, store record
```
The tool is a container, not an action.

???
You define one tool, say record ticket, with your record as its input schema, and require the model to call it. The arguments are your JSON object. You never run any tool; you just read and validate the arguments.

---

<!-- layout: section -->
# Constrained decoding
How a provider forces the shape, and what it cannot force.

???
Schema-enforced modes work by changing how tokens are picked. Let's look inside one generation step.

---

<!-- layout: anim -->
# Masking tokens at each step
```anim
{
  "type": "table",
  "title": "Masking tokens while generating the category field",
  "columns": ["step", "output so far", "allowed next", "top pick", "emitted"],
  "frames": [
    { "rows": [["1", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"]], "caption": "After the colon only a string can start." },
    { "rows": [["1", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"], ["2", "... \"category\": \"", "billing, bug, ...", "Billing", "billing"]], "highlight": [[1, 3], [1, 4]], "caption": "The model prefers Billing, but the mask removes it." },
    { "rows": [["1", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"], ["2", "... \"category\": \"", "billing, bug, ...", "Billing", "billing"], ["3", "... \"billing\"", ", or }", ",", ","]], "highlightRows": [2], "caption": "After a full enum value, only a comma or closing brace is legal." }
  ]
}
```
Illegal tokens get probability zero before sampling.

???
The schema is compiled into a grammar or state machine. At each step, tokens that would break the format get zero probability. In step two the model's favourite, capital B Billing, is not allowed, so the best allowed token, lowercase billing, wins. In step three only a comma or a closing brace can follow.

---

<!-- layout: compare -->
# What constrained decoding guarantees
## Guaranteed
- Output parses as JSON
- Supported keywords are respected
- Enum values are spelled right
## Not guaranteed
- The right value for the input
- A finished object if `max_tokens` hits
- Every JSON Schema keyword
- No refusal

???
The mask controls shape, not truth. It can force billing to be spelled right but cannot make the model pick bug when the ticket is a bug. Output can still be cut off at the token limit, unsupported keywords are rejected or ignored, and the model can still refuse.

---

<!-- layout: bullets -->
# Validate in three layers
- **Syntax:** check the stop reason, then parse
- **Schema:** types, required fields, enums, no extra fields
- **Semantics:** evidence is quoted, email appears in the ticket
- Write errors with the field path and the rule

???
Validate in your own code even when the provider promises the schema. Syntax first, after checking the reply was not cut off. Then the schema, with a library or a small checker. Then business rules the schema cannot express. Write error messages for two readers: the engineer and the model.

---

<!-- layout: code -->
# A bounded repair loop
```python
for attempt in range(1, max_attempts + 1):
    raw = complete(messages, schema=TICKET_SCHEMA, temperature=0)
    errors = validate(raw, ticket)   # syntax, schema, semantics
    if not errors:
        return json.loads(raw), attempt
    messages += [
        {"role": "assistant", "content": raw},
        {"role": "user", "content": "Your JSON failed validation:\n- "
         + "\n- ".join(errors) + "\nReturn only the corrected JSON."},
    ]
return None, max_attempts   # route to a human queue
```

???
This is a condensed version of the loop in the article, where validate stands for the three layers. On failure, we append the bad output and the exact errors and ask again. Fixing a named error is much easier than the original task. After the last attempt we stop and return nothing, so the caller routes the ticket to a person.

---

<!-- layout: anim -->
# The repair loop in action
```anim
{
  "type": "graph",
  "title": "A bounded repair loop",
  "nodes": [
    { "id": "app", "label": "App", "col": 0, "row": 1 },
    { "id": "model", "label": "Model", "col": 2, "row": 1 },
    { "id": "val", "label": "Validator", "col": 4, "row": 1 },
    { "id": "repair", "label": "Repair prompt", "col": 2, "row": 3 },
    { "id": "ok", "label": "Store record", "col": 5, "row": 0 },
    { "id": "human", "label": "Human queue", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "app", "to": "model", "label": "ticket + schema" },
    { "from": "model", "to": "val", "label": "JSON" },
    { "from": "val", "to": "repair", "label": "errors" },
    { "from": "repair", "to": "model", "label": "retry" },
    { "from": "val", "to": "ok", "label": "valid" },
    { "from": "val", "to": "human", "label": "out of attempts" }
  ],
  "frames": [
    { "active": ["app", "model"], "edges": [["app", "model"]], "status": { "app": "attempt 1" }, "caption": "The app sends the ticket and the schema." },
    { "active": ["model", "val"], "edges": [["model", "val"]], "status": { "val": "bad enum" }, "caption": "Attempt 1 says Billing, which is not in the enum." },
    { "active": ["val", "repair", "model"], "edges": [["val", "repair"], ["repair", "model"]], "status": { "repair": "attempt 2" }, "caption": "The bad output and the error go back to the model." },
    { "active": ["model", "val"], "edges": [["model", "val"]], "status": { "val": "email unseen" }, "caption": "Attempt 2 fixes the enum, but the email is not in the ticket." },
    { "active": ["val", "repair", "model"], "edges": [["val", "repair"], ["repair", "model"]], "status": { "repair": "attempt 3" }, "caption": "The semantic error goes back: use the real email or null." },
    { "active": ["val", "ok"], "edges": [["model", "val"], ["val", "ok"]], "status": { "val": "valid", "ok": "stored" }, "caption": "Attempt 3 passes all three layers and is stored." },
    { "active": ["human"], "edges": [["val", "human"]], "muted": ["ok"], "status": { "human": "fallback" }, "caption": "Had attempt 3 failed, the ticket would go to a human." }
  ]
}
```
Two exits: success, or a fallback after a fixed number of tries.

???
Attempt one uses a capitalised category, so the schema check fails and the error goes back. Attempt two fixes that but invents an email address that is not in the ticket, which only the semantic check catches. Attempt three passes and is stored. If it had failed, the cap would send the ticket to a human instead of looping forever.

---

<!-- layout: bullets -->
# Schemas a model can fill
- **Flat** beats deeply nested
- **Enums** for anything your code branches on
- **Nullable** fields so "unknown" is a legal answer
- **Evidence before conclusion** in field order
- Short **descriptions** and plain field names

???
A schema is also a prompt. Enums stop free-text variants. Nullable fields stop the model inventing values to fill required slots. Because the model writes fields in order, putting evidence before category makes it quote the ticket first and decide second.

---

<!-- layout: numbers -->
# What the repair loop costs
- **$0.00069** per first call, 900 in and 120 out tokens
- **$0.00078** per repair call, 1,080 in and 120 out
- **160** repairs a day adds about **$0.12** to **$13.80**

???
Prices here are hypothetical: fifty cents per million input tokens and two dollars per million output tokens for a small, fast model. A first call costs about seven hundredths of a cent, so twenty thousand calls cost about thirteen dollars eighty a day. One hundred sixty repairs add about twelve cents. The cost that matters more is the latency of each extra call.

---

<!-- layout: statement -->
# A valid record can still be wrong
Format guarantees stop at shape. Values need semantic checks and evals.

???
This is the single most important idea in the lesson. Constrained decoding and schema validation tell you the record is well formed. Only semantic rules and evaluation on labelled examples tell you it is right, and that is where lesson nine picks up.

---

<!-- layout: quiz -->
# Schema mode is on, yet emails appear that are not in tickets. Why?
- The provider ignored the schema
- `customer_email` is required and not nullable, so the model fills it (correct)
- JSON mode should have been used instead
- Temperature was too low

???
The schema forced a string, so when no email exists the model invents one. Make the field nullable, describe when to use null, and add a semantic check that the email appears in the ticket. JSON mode is weaker, not stronger, and temperature does not cause this.

---

<!-- layout: recap -->
# Recap
- One JSON Schema: instructs, configures and validates
- Prefer schema-enforced mode or tool-based extraction where available
- Constrained decoding guarantees shape, not truth or completion
- Validate syntax, schema and semantics in your own code
- Repair with precise errors, cap attempts, then fall back
- Design schemas with enums, nullable fields and evidence first

???
Use one schema as the contract. Let the provider constrain the shape when it can, but always validate in your own code. Repair with precise errors, a cap and a fallback. Next lesson, we look at reasoning and splitting work into smaller prompts.
