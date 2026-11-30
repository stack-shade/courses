---
title: "Structured output"
slug: "07-structured-output"
number: 7
module: "prompting-and-evals"
summary: "Get JSON your code can trust: JSON Schema, structured-output modes, tool-based extraction, constrained decoding, validation and bounded repair loops."
objectives:
  - "Get JSON that matches a schema, and pick between prompt-only, JSON mode, schema-enforced mode and tool-based extraction"
  - "Validate model output in three layers and repair it safely with a bounded loop"
  - "Design schemas that are easy for a model to fill"
prerequisites: ["06-prompt-design-fundamentals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "JSON Schema specification"
    url: "https://json-schema.org/specification"
  - title: "OpenAI: Structured Outputs guide"
    url: "https://developers.openai.com/api/docs/guides/structured-outputs"
  - title: "Anthropic: Tool use"
    url: "https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview"
  - title: "Efficient Guided Generation for Large Language Models (Willard and Louf, 2023)"
    url: "https://arxiv.org/abs/2307.09702"
  - title: "Anthropic: Prompt engineering overview"
    url: "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview"
---

## Why this matters

Your support inbox gets about 20,000 tickets a day (illustrative). In lesson 06 you wrote a prompt that triages each one. Now the rest of the system needs the answer as data: a `category` to pick a queue, a `priority` to set a deadline, a `customer_email` to look up the account.

So you ask the model to "reply in JSON". Most replies are fine. Some are not:

- `Sure! Here is the JSON you asked for:` followed by the object.
- The object wrapped in a Markdown code fence.
- `"category": "Billing issue"` when your code expects `billing`.
- A missing `priority`, or an extra `sentiment` field nobody asked for.
- A trailing comma, so `json.loads` raises an exception.

Suppose 2% of replies break in one of these ways (an illustrative rate; measure your own). That is 400 tickets a day that crash a parser, land in the wrong queue, or vanish. Worse, a reply can be perfectly valid JSON and still be wrong: an email address that appears nowhere in the ticket, invented by the model.

This lesson turns "please reply in JSON" into a contract. You describe the shape with a schema, make the model follow it as closely as your provider allows, check every reply in code, and recover from failures in a bounded way.

## Mental model

Treat the model as an untrusted service on the other side of an API boundary. You would never pass a third party's response straight into your database. You would parse it, validate it and handle errors. Model output deserves the same treatment, with one twist: you can ask the service to try again and tell it exactly what was wrong.

```mermaid
flowchart LR
    S["Schema (the contract)"] --> P["Prompt + output mode"]
    P --> M[Model]
    M --> V{"Parse and validate"}
    V -->|"valid"| A["App uses the record"]
    V -->|"invalid, attempts left"| R["Repair prompt with errors"]
    R --> M
    V -->|"invalid, out of attempts"| H["Fallback: human queue"]
```

Notice the four jobs, in order. **Ask**: put the schema in front of the model. **Constrain**: let the provider limit what the model can emit. **Check**: validate in your own code no matter what the provider promised. **Recover**: retry with the errors, a fixed number of times, then fall back. Each layer catches failures the layer before it lets through.

## JSON Schema: writing the contract

**JSON Schema** is a vocabulary, written in JSON itself, for describing what a JSON document must look like. Providers that support schema-enforced output accept a JSON Schema (often a subset of it), and validation libraries in every major language understand it. One schema then does three jobs: it instructs the model, it configures the provider, and it drives your validator.

Here is the record for a support ticket, written as a Python dict:

```python
TICKET_SCHEMA = {
    "type": "object",
    "properties": {
        "evidence": {
            "type": "string",
            "maxLength": 300,
            "description": "Short quote from the ticket that shows the problem.",
        },
        "category": {
            "type": "string",
            "enum": ["billing", "bug", "account", "feature_request", "other"],
        },
        "priority": {"type": "string", "enum": ["low", "normal", "urgent"]},
        "customer_email": {
            "type": ["string", "null"],
            "description": "Email written in the ticket, or null if none.",
        },
        "plan": {"enum": ["free", "team", "business", None]},
        "summary": {"type": "string", "maxLength": 200},
    },
    "required": ["evidence", "category", "priority",
                 "customer_email", "plan", "summary"],
    "additionalProperties": False,
}
```

The keywords you will use most:

| Keyword | What it says | Example in the ticket schema |
|---|---|---|
| `type` | The JSON type: object, array, string, number, integer, boolean, null | `"type": "object"` at the top |
| `properties` | The schema for each named field of an object | one entry per field |
| `required` | Fields that must be present | all six fields |
| `enum` | The value must be one of a fixed list | `category`, `priority`, `plan` |
| `additionalProperties` | Whether unlisted fields are allowed | `false`: no surprise fields |
| `description` | Free text for humans, and for the model | what `evidence` should contain |
| `maxLength`, `minimum`, `pattern` | Limits on strings and numbers | `summary` at most 200 characters |

Two details trip people up. First, `required` and `null` are different ideas. A required field must be *present*, but its value can still be `null` if the type allows it. `customer_email` is required and nullable: the model must always say something, and "nothing found" is an explicit `null`. Second, `"type": ["string", "null"]` is how JSON Schema writes a union; `None` in the Python dict becomes `null` when you serialise it.

> [!NOTE]
> JSON Schema has several published drafts, and providers usually support only part of the language. Recursive schemas, `oneOf`, string `format` checks and numeric limits are the parts most often missing or ignored. Check your provider's structured-output docs for the supported subset before you rely on a keyword.

## Four ways to get JSON

Providers offer several output modes. The names and request fields differ, so this section describes them in general terms.

| Mode | How you use it | Guarantees | Still your job |
|---|---|---|---|
| Prompt only | Describe the format and show an example | Nothing | Strip fences, parse, validate everything |
| JSON mode | Set a flag so output must be syntactically valid JSON | Parses as JSON (if not cut off) | Field names, types, enums, values |
| Schema-enforced mode | Pass a JSON Schema with the request | Matches the schema (supported subset) | Semantic checks, truncation, refusals |
| Tool-based extraction | Define a tool whose input schema is your record, and require the call | Arguments match the schema when the provider enforces it, otherwise usually close | Same as above; read arguments, not text |

**Prompt only** works surprisingly often with a clear format description and one example, and it is the only option on some local models. It fails in the ways listed at the top of this lesson.

**JSON mode** removes syntax errors but not shape errors. You can still get `{"cat": "Billing"}`.

**Schema-enforced mode** is the strongest option when your provider supports it. The provider compiles your schema and restricts generation so the output fits it. You will see how in the next section.

**Tool-based extraction** reuses tool calling (covered fully in lesson 16). You define one tool, say `record_ticket`, whose input schema is your record. You tell the model it must call that tool. The model's reply is then a tool call whose arguments are your JSON object. You never run a real tool; you just read the arguments.

```json
{
  "name": "record_ticket",
  "description": "Record the triage result for one support ticket.",
  "input_schema": {"type": "object", "properties": {"category": {"type": "string"}}}
}
```

The shape above is illustrative: the key that holds the schema and the option that forces a tool call have different names at different providers. The idea carries over everywhere.

```mermaid
sequenceDiagram
    participant App
    participant Model
    App->>Model: ticket text + tool record_ticket (required)
    Model-->>App: tool call record_ticket with arguments
    App->>App: parse and validate arguments
    App->>App: store record, no tool is actually run
```

Notice that the tool is a container, not an action. Tool-based extraction is popular because tool calling has been supported for a long time, models are trained hard to produce well-formed arguments, and the same code path handles one record or several record types (one tool per type).

## Constrained decoding

Recall from lesson 03 that a model generates one token at a time. At each step it produces a score for every token in its vocabulary, and the sampler picks one. **Constrained decoding** adds a filter between those two steps: before sampling, it sets the probability of every token that would break the format to zero. The model can only pick from what is left.

To know which tokens are allowed, the system turns the schema into a grammar or a state machine. At each position it knows where it is in the JSON: inside a key, after a colon, inside an enum value. Willard and Louf (2023) showed that you can precompute, for each state, which vocabulary tokens are legal, so the check costs little per step.

```anim
{
  "type": "table",
  "title": "Masking tokens while generating the category field",
  "columns": ["step", "output so far", "allowed next", "model's top pick", "emitted"],
  "frames": [
    { "rows": [["1", "{", "\"evidence\"", "\"evidence\"", "\"evidence\""]], "caption": "Schema order and required fields decide which key may come next." },
    { "rows": [["1", "{", "\"evidence\"", "\"evidence\"", "\"evidence\""], ["2", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"]], "highlight": [[1, 2]], "caption": "After the colon only a string can start, so only quote tokens survive." },
    { "rows": [["1", "{", "\"evidence\"", "\"evidence\"", "\"evidence\""], ["2", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"], ["3", "... \"category\": \"", "billing, bug, account, ...", "Billing", "billing"]], "highlight": [[2, 3], [2, 4]], "caption": "The model prefers Billing, but the mask removes it. The best allowed token wins." },
    { "rows": [["1", "{", "\"evidence\"", "\"evidence\"", "\"evidence\""], ["2", "... \"category\": ", "a quote mark", "a quote mark", "a quote mark"], ["3", "... \"category\": \"", "billing, bug, account, ...", "Billing", "billing"], ["4", "... \"billing\"", ", or }", ",", ","]], "highlightRows": [3], "caption": "After a complete enum value, only a comma or closing brace is legal." }
  ]
}
```

Notice step 3. The model's own favourite was not allowed, so the output followed the schema even though the model "wanted" something else. That is both the strength and the limit of constrained decoding.

What it guarantees:

- The output parses and matches the supported part of the schema, as long as generation finishes.

What it does not guarantee:

- **Correct values.** The mask can force `"billing"` to be spelled right. It cannot make the model pick `billing` for a ticket that is really a `bug`. An invented email address is still a valid string.
- **Completion.** If the output hits the `max_tokens` limit, you get a cut-off object that does not parse. Always check the stop reason.
- **Every keyword.** Unsupported schema features are rejected or ignored, depending on the provider.
- **No refusal.** Some providers return a refusal message instead of the object when a request is declined, and signal it in a separate field.

> [!WARNING]
> Forcing a format can also hurt quality a little when the format fights the model. If the only legal next token is one the model rates very low, the rest of the output may drift. Good schema design (later in this lesson) keeps the model's preferences and the grammar aligned.

Self-hosted inference servers and libraries offer the same idea under names such as guided decoding, grammars or JSON-constrained generation. If you run local models (lesson 27), you can apply constraints yourself.

## Validate, then repair

Whatever the provider promises, validate in your own code. Providers change, fall back to other models, or support fewer keywords than you assumed. Validation is cheap; a bad record in your database is not.

### Three layers of validation

1. **Syntax.** Does it parse? Check the stop reason first: a reply cut off by `max_tokens` will fail here.
2. **Schema.** Are the types, required fields and enum values right? A library such as `jsonschema` or Pydantic does this in one call. The function below covers just the keywords this lesson uses, with the standard library only, so you can see what a validator does.
3. **Semantics.** Rules the schema cannot say. Is the quoted evidence really in the ticket? Is the email in the ticket at all? Is an invoice total equal to the sum of its lines?

```python
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool,
         "integer": int, "number": (int, float), "null": type(None)}


def is_type(value, name):
    if isinstance(value, bool) and name in ("integer", "number"):
        return False  # in Python, True is an int; in JSON it is not
    return isinstance(value, TYPES[name])


def check(value, schema, path="$"):
    """Return error strings for a small subset of JSON Schema."""
    types = schema.get("type")
    if types:
        types = [types] if isinstance(types, str) else types
        if not any(is_type(value, t) for t in types):
            return [f"{path}: expected {' or '.join(types)}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{path}: {value!r} is not one of {schema['enum']}"]
    errors = []
    if isinstance(value, str) and len(value) > schema.get("maxLength", 10**9):
        errors.append(f"{path}: longer than {schema['maxLength']} characters")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required field '{key}'")
        for key, item in value.items():
            if key in props:
                errors += check(item, props[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected field '{key}'")
    return errors


def semantic_errors(data, ticket):
    """Business rules a schema cannot express."""
    errors = []
    if data["evidence"] not in ticket:
        errors.append("$.evidence: must be an exact quote from the ticket")
    email = data["customer_email"]
    if email is not None and email not in ticket:
        errors.append("$.customer_email: not found in the ticket; use null")
    return errors
```

Notice that the error messages name the field and say what to do. They are written for two readers: the engineer reading logs, and the model reading a repair prompt.

### The repair loop

When validation fails, you have the original messages, the bad output and a precise list of errors. Send all three back and ask for a corrected object. This is a **repair loop**. It works because fixing a named error is a much easier task than the original extraction.

```python
import json

def extract(ticket, max_attempts=3):
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"<ticket>\n{ticket}\n</ticket>"},
    ]
    for attempt in range(1, max_attempts + 1):
        raw = complete(messages, schema=TICKET_SCHEMA, temperature=0)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            errors = [f"not valid JSON: {e.msg} at line {e.lineno}"]
        else:
            errors = check(data, TICKET_SCHEMA)
            if not errors:
                errors = semantic_errors(data, ticket)
            if not errors:
                return data, attempt
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "Your JSON failed validation:\n- "
             + "\n- ".join(errors) + "\nReturn only the corrected JSON object."},
        ]
    return None, max_attempts  # give up: route to a human queue
```

To run it without a provider, put the schema, `check`, `semantic_errors` and `extract` in one file with this fake model, which returns a bad enum, then an invented email, then a correct object:

```python
# Fake model for this demo: it returns scripted replies in order.
SYSTEM = "Extract the ticket fields. Reply with one JSON object."
TICKET = ("Hi, I was charged twice for the Team plan this month. "
          "Please refund one charge. Reach me at ana@example.com")
GOOD = ('{"evidence": "charged twice", "category": "billing", '
        '"priority": "normal", "customer_email": "ana@example.com", '
        '"plan": "team", "summary": "Double charge on Team plan"}')
REPLIES = [
    GOOD.replace('"billing"', '"Billing"'),               # bad enum value
    GOOD.replace("ana@example.com", "ana@example.org"),   # invented email
    GOOD,
]

def complete(messages, **opts):
    turn = sum(1 for m in messages if m["role"] == "assistant")
    return REPLIES[min(turn, len(REPLIES) - 1)]

data, attempts = extract(TICKET)
print(attempts, data["category"], data["customer_email"])  # 3 billing ana@example.com
```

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
    { "active": ["val", "repair", "model"], "edges": [["val", "repair"], ["repair", "model"]], "status": { "repair": "attempt 2" }, "caption": "The bad output and the error message go back to the model." },
    { "active": ["model", "val"], "edges": [["model", "val"]], "status": { "val": "email unseen" }, "caption": "Attempt 2 fixes the enum, but the email is not in the ticket." },
    { "active": ["val", "repair", "model"], "edges": [["val", "repair"], ["repair", "model"]], "status": { "repair": "attempt 3" }, "caption": "The semantic error goes back: use the real email or null." },
    { "active": ["val", "ok"], "edges": [["model", "val"], ["val", "ok"]], "status": { "val": "valid", "ok": "stored" }, "caption": "Attempt 3 passes all three layers, and the app stores it." },
    { "active": ["human"], "edges": [["val", "human"]], "muted": ["ok"], "status": { "human": "fallback" }, "caption": "Had attempt 3 failed, the ticket would go to a human." }
  ]
}
```

Notice that the loop has an exit on both sides: success, or a fallback after a fixed number of attempts. Without the cap, one stubborn ticket could loop forever and multiply your bill.

```mermaid
stateDiagram-v2
    [*] --> Generate
    Generate --> Validate
    Validate --> Done: passes all layers
    Validate --> Repair: fails, attempts left
    Repair --> Generate
    Validate --> Fallback: fails, no attempts left
    Done --> [*]
    Fallback --> [*]
```

Rules that keep a repair loop safe:

- **Cap attempts.** Two or three in total. If the third attempt fails, more rarely help, because the problem is usually the input or the schema.
- **Send precise errors.** "Invalid output" gives the model nothing to fix. "`$.category`: 'Billing' is not one of [...]" does.
- **Keep the original context.** Include the ticket, not only the broken JSON, or the model will "fix" fields by guessing.
- **Log every repair.** A rising repair rate is an early signal that a prompt, schema or model changed. Lesson 25 covers monitoring.
- **Have a real fallback.** A human queue, a default category such as `other` with a flag, or an error the caller can handle. Never pass an unvalidated object through.

> [!TIP]
> Some failures are cheaper to fix in code than with another model call. Stripping a Markdown fence, trimming whitespace or lowercasing an enum value is deterministic and free. Do those first, then validate, then repair with the model only for what is left.

## Designing schemas a model can fill

A schema is also a prompt. The field names, order, enums and descriptions all shape what the model writes. Small design choices change error rates.

- **Keep it flat.** Two or three levels of nesting are fine. Deep trees of objects inside arrays inside objects make long outputs and more ways to go wrong.
- **Use enums for anything your code branches on.** A free-text `category` invites "Billing issue" and "billing / payments". An enum forces one of five values.
- **Add short descriptions.** "Email written in the ticket, or null if none" tells the model what to do when the email is missing. Without it, the model may invent one.
- **Make "unknown" a legal answer.** Use a nullable type or an explicit `unknown` enum value. If every field must be filled, the model fills it, with a guess. Required plus nullable is usually the right combination.
- **Put evidence before conclusions.** The model writes fields in order, one token at a time. If `evidence` comes before `category`, the model quotes the ticket first and then classifies based on that quote. If `category` comes first, the evidence is written to justify a decision already made. The same idea is behind asking for reasoning before an answer (lesson 08).
- **Avoid numbers the model cannot know.** A field like `confidence: 0.87` looks precise but is not calibrated. If you need a confidence signal, prefer a small enum such as `clear` / `ambiguous`, or measure agreement across samples.
- **Name fields plainly.** `customer_email` is better than `ce` or `contactInfoPrimary`. The model reads the name.
- **Version the schema.** The schema is part of your prompt version (lesson 10). Adding an enum value is a change that needs a test run.

## Worked example

You run the triage pipeline on the 20,000 tickets a day. All rates below are illustrative; your eval set (lesson 09) gives you real ones. Prices are hypothetical: a small, fast model at $0.50 per million input tokens and $2.00 per million output tokens.

**Step 1: measure the baseline.** With the prompt-only approach, you sample 1,000 tickets and find:

- 15 replies fail to parse (fences, chatter, trailing commas): 1.5%.
- 12 parse but break the schema (bad enum, missing field): 1.2%.
- 8 pass the schema but fail a semantic check (evidence not quoted, invented email): 0.8%.

That is 35 of 1,000, or 3.5%, which is 700 tickets a day.

**Step 2: switch to schema-enforced mode.** Syntax and schema failures drop to near zero, as long as you also check the stop reason for cut-off output. Semantic failures stay, because constrained decoding cannot check values. You set `max_tokens` to 400, well above the roughly 120 output tokens a typical record needs, so truncation is rare. Now about 0.8% fail, or 160 tickets a day.

**Step 3: add the repair loop.** Each first call uses about 900 input tokens (system prompt, schema, ticket) and 120 output tokens:

```text
first call   = 900 × $0.50/1M + 120 × $2.00/1M
             = $0.00045 + $0.00024 = $0.00069
per day      = 20,000 × $0.00069 = $13.80   (hypothetical)
```

A repair call resends the conversation plus the bad output and the error list, about 900 + 120 + 60 = 1,080 input tokens, and again about 120 output tokens:

```text
repair call  = 1,080 × $0.50/1M + 120 × $2.00/1M
             = $0.00054 + $0.00024 = $0.00078
160 repairs  = 160 × $0.00078 ≈ $0.12 per day   (hypothetical)
```

The repair loop adds under 1% to the daily bill.

**Step 4: count what is left.** Suppose the first repair fixes 70% of the 160 failures (illustrative), and a second repair fixes half of the rest:

```text
after repair 1: 160 × 0.30 = 48 still failing
after repair 2:  48 × 0.50 = 24 still failing
```

Those 24 tickets a day go to the human queue with the errors attached. A reviewer clears them in minutes, and each one is a candidate for your eval set, because it shows where the prompt or schema is weak.

**Step 5: watch the latency.** Every repair is another full model call. If a call takes 1.5 s (illustrative), a ticket that needs two repairs takes about 4.5 s. Ticket triage is asynchronous, so this is fine. In a chat reply, you might allow only one repair and fall back sooner.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Prompt only | Works with any model | Highest failure rate, needs cleanup code | No structured mode available, or quick prototypes |
| JSON mode | No syntax errors | Shape and values unchecked | Provider lacks schema mode |
| Schema-enforced mode | Shape guaranteed for supported keywords | Schema subset limits; first-request compile delay at some providers | Your provider supports it and your schema fits the subset |
| Tool-based extraction | Mature, widely supported; several record types via several tools | Slightly more request plumbing | You already use tools, or need one of several shapes |
| Repair loop | Fixes most remaining errors cheaply | Extra latency and tokens per failure | Always, with a cap and a fallback |
| Self-hosted constrained decoding | Full control, any grammar | You run and tune the server | Local or self-served models |

Failure modes to plan for:

- **Truncation.** The output hits `max_tokens` and stops mid-object. Check the stop reason and raise the limit or shorten the schema.
- **Valid but wrong.** A perfectly shaped record with a wrong category or an invented value. Only semantic checks and evals catch this.
- **Silent schema drift.** Someone adds an enum value in code but not in the prompt examples, or the reverse. Keep one schema object as the single source and generate everything from it.
- **Refusals.** The model declines and the reply is not your object. Detect it and route it separately, not to the repair loop.
- **Repair loops that hide bugs.** A 15% repair rate that "works" is a broken prompt that costs 15% more. Alert on the rate.

## Common mistakes

- **Trusting the provider's guarantee:** a schema-enforced reply can still be cut off, refused or semantically wrong. Validate every reply in your own code.
- **Forcing every field to have a value:** the model invents emails and plans to fill them. Make fields nullable and say when to use null.
- **Free text where code branches:** "Billing issue" never matches `"billing"`. Use enums for categories, priorities and statuses.
- **Repairing without limits:** one bad input loops forever and burns tokens. Cap at two or three attempts and fall back.
- **Vague repair messages:** "Try again" gets the same mistake back. Send the field path, the bad value and the rule it broke.
- **Conclusion before evidence:** putting `category` first makes the evidence a justification. Order fields so the model gathers facts before deciding.
- **Using the model for deterministic cleanup:** stripping code fences or lowercasing a value costs nothing in code. Do that before any repair call.

## In an interview

This comes up when an LLM feeds another system: "How do you make sure the model returns valid JSON?" or "Design an extraction pipeline for invoices."

A strong answer covers: a JSON Schema as the single contract; schema-enforced output or tool-based extraction where available, and what constrained decoding does and does not guarantee; validation in three layers (syntax, schema, semantics) in your own code; a bounded repair loop that sends precise errors back; a fallback path; schema design that allows "unknown"; and monitoring the repair rate.

Likely follow-ups:

- **"If the provider guarantees the schema, why validate?"** The guarantee covers shape, not truth, and not cut-off or refused replies. Providers also support only part of JSON Schema. Validation is cheap insurance.
- **"How many repair attempts?"** Two or three in total. Beyond that, failures usually come from the input or the schema, so more attempts waste money. Route the rest to a human or a safe default.
- **"How would you cut the remaining errors?"** Look at the failures: tighten descriptions, add an enum value the model keeps reaching for, reorder fields, or add a few-shot example. Then check the change against an eval set.

## Practice

1. Your schema has `"plan": {"type": "string", "enum": ["free", "team", "business"]}` and it is required. Reviewers find that the model reports `team` for many tickets that never mention a plan. Why, and what do you change?

> [!TIP]
> **Answer:** The schema forces a value, so the model guesses the most common plan. Make the field nullable (add `null` to the type and `None` or `null` to the enum), keep it required, and add a description: "Plan named in the ticket, or null if not mentioned." Then a semantic check can flag a plan that never appears in the text.

2. A repair call adds 1,080 input and 120 output tokens on a model priced (hypothetically) at $0.50 and $2.00 per million. If 5% of 20,000 daily tickets need one repair and 1% need two, what does repair cost per day?

> [!TIP]
> **Answer:** One repair costs 1,080 × $0.50/1M + 120 × $2.00/1M = $0.00054 + $0.00024 = $0.00078. Repairs per day: 5% × 20,000 = 1,000 tickets need at least one, and 1% × 20,000 = 200 need a second, so 1,200 repair calls. 1,200 × $0.00078 ≈ $0.94 per day. The cost is small; the real problem a 5% repair rate signals is a weak prompt or schema.

3. Constrained decoding is on. A ticket says "the app crashes when I export a board", and the model returns `"category": "feature_request"`. Which layer should catch this, and how?

> [!TIP]
> **Answer:** None of the format layers can: the value is valid. This is a quality problem, caught by evals (lesson 09) on labelled tickets, and reduced by better instructions, field order (evidence first) and examples. A semantic rule might flag obvious conflicts, such as the word "crash" with a non-bug category, but rules like that are brittle.

## Recap

- Treat model output like a response from an untrusted service: parse, validate, then use.
- A JSON Schema is the single contract: it instructs the model, configures the provider and drives validation.
- Output modes, weakest to strongest: prompt only, JSON mode, schema-enforced mode; tool-based extraction reads a forced tool call's arguments.
- Constrained decoding masks tokens that would break the grammar, so shape is guaranteed but values, completion and refusals are not.
- Validate in three layers: syntax, schema, semantics.
- Repair with precise errors, cap at two or three attempts, then fall back to a human or a safe default.
- Design schemas a model can fill: flat, enums, descriptions, nullable fields and evidence before conclusions.

## Further reading

- [JSON Schema specification](https://json-schema.org/specification): the official specification and its drafts; read the core and validation vocabularies.
- [OpenAI: Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs): one provider's schema-enforced mode, its supported subset and how refusals are signalled.
- [Anthropic: Tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview): defining tools with input schemas and forcing a tool call, the basis of tool-based extraction.
- [Efficient Guided Generation for Large Language Models (Willard and Louf, 2023)](https://arxiv.org/abs/2307.09702): how to compile regular expressions and grammars into token masks.
- [Anthropic: Prompt engineering overview](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview): guidance on clear formats, examples and ordering that also applies to schemas.
