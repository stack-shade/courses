---
title: "Tool calling"
slug: "16-tool-calling"
number: 16
module: "tools-and-agents"
summary: "How a model asks your app to run a function, how to describe tools so it picks the right one, and how to execute calls safely."
objectives:
  - "Define a tool with a clear name, description and JSON Schema for its arguments"
  - "Run the tool-call round trip correctly, including parallel calls and call ids"
  - "Validate arguments, authorize actions and return tool errors the model can recover from"
prerequisites: ["04-calling-a-model-api", "07-structured-output"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Toolformer: Language Models Can Teach Themselves to Use Tools (Schick et al., 2023)"
    url: "https://arxiv.org/abs/2302.04761"
  - title: "Gorilla: Large Language Model Connected with Massive APIs (Patil et al., 2023)"
    url: "https://arxiv.org/abs/2305.15334"
  - title: "JSON Schema"
    url: "https://json-schema.org/"
  - title: "Writing effective tools for agents (Anthropic Engineering)"
    url: "https://www.anthropic.com/research/writing-tools-for-agents"
  - title: "Model Context Protocol specification: Tools"
    url: "https://modelcontextprotocol.io/specification/latest"
---

## Why this matters

A customer types "Where is order A-1042?" into a support chat. The model has never seen your order database. Without help it has two options: say it does not know, or invent a plausible answer such as "It shipped yesterday". The second is worse than useless.

Tool calling fixes this. You tell the model, "you may ask me to run `get_order_status(order_id)`". The model does not run anything. It replies with a structured request: the tool name and JSON arguments. Your app runs the function against the real database, sends the result back, and the model writes the answer from facts.

That help has a price, and the numbers are worth knowing before you ship. Assume (illustrative) a support bot with 8 tools. Each tool definition costs about 150 tokens, so the definitions add 1,200 input tokens to **every** model call. A question that needs one tool takes 2 model calls instead of 1. At 50,000 conversations a day, that is 50,000 × 2 × 1,200 = 120 million tokens a day spent on tool definitions alone. At a hypothetical $1 per million input tokens, that is $120 a day before a single answer is written. Prompt caching can cut this, but only if the definitions stay byte-for-byte stable.

And cost is the small risk. A tool can refund money, delete a file or send an email. The model that chooses the call reads untrusted text: user messages, web pages, earlier tool results. So the app, not the model, must decide what actually runs.

This lesson covers the round trip, how to describe tools so the model picks well, and how to execute calls so a wrong or malicious call does no harm.

## Mental model

Think of the model as a capable new hire who cannot touch any system. They can only fill in request forms and hand them to a clerk. The clerk (your app) checks each form, runs the ones that are allowed, and hands back the result slip. The new hire then writes the reply to the customer.

```mermaid
flowchart LR
    U[User] --> A[Your app]
    A -->|"messages + tool list"| M[Model]
    M -->|"tool call: name + JSON args"| A
    A --> V{"Valid and allowed?"}
    V -->|yes| T["Tool: DB or API"]
    V -->|no| E["Error result"]
    T -->|result| A
    E --> A
    A -->|"tool result message"| M
    M -->|"final answer"| A
    A --> U
```

Notice where the power sits. The model only proposes. Every arrow that touches a real system starts in your app, after a check. That one idea drives everything in this lesson:

1. **Describing tools** is how you help the model fill in the form correctly.
2. **The round trip** is the message format that carries forms and result slips.
3. **Safe execution** is the clerk's checklist.

The term for this pattern varies by provider: "function calling", "tool use" or "tool calling". The mechanism is the same.

## The tool-call round trip

### The messages, step by step

A chat API takes a list of messages and returns one new message. Tool calling adds two kinds of content to that list.

1. **Request.** Your app sends the conversation plus a list of tool definitions. Each definition is a name, a description and a JSON Schema for the arguments.
2. **Tool call.** Instead of text, the model returns one or more tool calls. Each has an id (for example `call_1`), the tool name, and the arguments as JSON. Some APIs give you the arguments as a JSON string you must parse; others give a parsed object.
3. **Execution.** Your app parses and checks the arguments and runs the function.
4. **Tool result.** Your app appends two things to the history: the assistant message that contained the tool call, and a tool result message that carries the same id plus the output, usually as text or JSON.
5. **Final answer.** Your app calls the model again with the longer history. The model either answers in text or asks for another tool.

```anim
{
  "type": "sequence",
  "title": "One tool-call round trip",
  "participants": ["User", "App", "Model", "Orders DB"],
  "messages": [
    { "from": "User", "to": "App", "label": "Where is order A-1042?", "caption": "The user asks something the model cannot know." },
    { "from": "App", "to": "Model", "label": "messages + tool definitions", "caption": "The app sends the conversation and the tool list." },
    { "from": "Model", "to": "App", "label": "call_1 get_order_status", "caption": "The model returns a tool call with JSON arguments, not text." },
    { "from": "App", "to": "App", "label": "parse, validate, authorize", "caption": "The app checks the arguments and the user's rights." },
    { "from": "App", "to": "Orders DB", "label": "SELECT status, eta", "caption": "The app, not the model, runs the query." },
    { "from": "Orders DB", "to": "App", "label": "shipped, eta Dec 3", "caption": "The real data comes back." },
    { "from": "App", "to": "Model", "label": "tool result for call_1", "caption": "The app appends a tool result message with the same id." },
    { "from": "Model", "to": "App", "label": "final text answer", "caption": "The model writes the answer from the result." },
    { "from": "App", "to": "User", "label": "Shipped, arriving Dec 3", "caption": "One question cost two model calls and one query." }
  ]
}
```

Notice the self-message on the App. The check between "the model asked" and "the database ran" is the only safety boundary in the whole flow.

Here is the loop in provider-neutral Python. The `call_model` function is a scripted fake so the code runs as is; in your app it wraps your provider's SDK.

```python
import json

def call_model(messages, tools):
    """Fake model for this example. Replace with your provider's SDK call."""
    if messages[-1]["role"] == "user":
        return {"tool_calls": [{"id": "call_1", "name": "get_order_status",
                                "arguments": '{"order_id": "A-1042"}'}]}
    result = json.loads(messages[-1]["content"])
    return {"text": f"Your order is {result['status']}, arriving {result['eta']}."}

def get_order_status(order_id: str) -> dict:
    return {"order_id": order_id, "status": "shipped", "eta": "2026-12-03"}

TOOLS = {"get_order_status": get_order_status}

def answer(question: str) -> str:
    messages = [{"role": "user", "content": question}]
    reply = call_model(messages, tools=list(TOOLS))
    while "tool_calls" in reply:
        messages.append({"role": "assistant", "tool_calls": reply["tool_calls"]})
        for call in reply["tool_calls"]:
            args = json.loads(call["arguments"])
            output = TOOLS[call["name"]](**args)
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(output)})
        reply = call_model(messages, tools=list(TOOLS))
    return reply["text"]

print(answer("Where is order A-1042?"))
# Your order is shipped, arriving 2026-12-03.
```

This version is deliberately naive: it trusts the tool name and the arguments, and the `while` loop has no limit. The section on safe execution fixes the first problem and the next lesson fixes the second. The field names (`tool_calls`, `tool_call_id`) are generic; each provider spells them a little differently, so check your SDK's docs.

### The history must stay paired

Most APIs reject a history where a tool call has no matching result, or a result points at an id that does not exist. Three rules keep you safe:

- Append the assistant message that holds the tool calls **before** the results.
- Return exactly one result per call id, even when the call failed.
- Keep call and result together when you trim history later (lesson 19). Dropping one half of a pair is a common cause of "invalid request" errors in long chats.

The history grows with every round trip. Watch what one question adds:

```anim
{
  "type": "table",
  "title": "The message history during one round trip",
  "columns": ["#", "role", "content"],
  "frames": [
    { "rows": [["1", "user", "Where is order A-1042?"]], "caption": "The history starts with the user's question." },
    { "rows": [["1", "user", "Where is order A-1042?"], ["2", "assistant", "tool call call_1"]], "highlightRows": [1], "caption": "The model's tool call is stored as an assistant message." },
    { "rows": [["1", "user", "Where is order A-1042?"], ["2", "assistant", "tool call call_1"], ["3", "tool", "call_1: shipped, Dec 3"]], "highlightRows": [2], "caption": "The result goes in with the matching call id." },
    { "rows": [["1", "user", "Where is order A-1042?"], ["2", "assistant", "tool call call_1"], ["3", "tool", "call_1: shipped, Dec 3"], ["4", "assistant", "Shipped, arriving Dec 3"]], "highlightRows": [3], "caption": "The final answer is the fourth message. All four are resent next turn." }
  ]
}
```

Notice that the tool result stays in the history. If a tool returns 5,000 tokens of raw JSON, every later call in the conversation pays for those 5,000 tokens again.

### Parallel calls and tool choice

Many models can return several tool calls in one reply, for example `get_order_status` for two orders at once. Run independent calls concurrently and return one result per id. If calls depend on each other (look up a customer, then their orders), the model usually makes them over two round trips.

Most APIs also let you steer whether a tool is used. The common modes are: let the model decide (often called "auto"), force it to call some tool, force one specific tool, or forbid tools for this turn. Forcing a specific tool is a cheap way to get structured output: define a tool whose schema is the shape you want, force it, and read the arguments. Lesson 7 covered that use.

## Describing tools so the model chooses well

The model picks a tool and fills its arguments from three things only: the name, the description and the schema. It cannot read your function body. So the definition is a prompt, and the usual prompt rules apply.

### Anatomy of a definition

```json
{
  "name": "refund_order",
  "description": "Refund all or part of a delivered order. Use only after get_order_status shows status 'delivered'. Amount is in cents and must not exceed the order total. Returns the refund id.",
  "parameters": {
    "type": "object",
    "properties": {
      "order_id": { "type": "string", "pattern": "^A-[0-9]{4}$", "description": "Order id, for example A-1042" },
      "reason": { "type": "string", "enum": ["damaged", "late", "wrong_item"] },
      "amount_cents": { "type": "integer", "minimum": 1 }
    },
    "required": ["order_id", "reason", "amount_cents"],
    "additionalProperties": false
  }
}
```

The key holding the schema is called different things by different providers (for example `parameters` or `input_schema`), but the content is standard JSON Schema.

### What makes a definition good

| Part | Weak | Strong | Why it matters |
|---|---|---|---|
| Name | `process` | `refund_order` | A verb and an object tell the model what the tool does |
| Description | "Handles refunds" | When to use it, preconditions, units, what it returns | The model decides when to call from this text |
| Free text field | `"reason": string` | `enum` of 3 values | Enums remove a whole class of invalid input |
| Units | `amount` | `amount_cents`, integer | Floats and unclear units cause off-by-100 errors |
| Ids | Any string | `pattern` plus an example | Catches hallucinated or mangled ids early |
| Extra fields | Allowed | `additionalProperties: false` | Stops the model inventing parameters |

Some further habits that pay off:

- **Fewer, distinct tools.** Two tools named `search_orders` and `find_orders` invite random choice. Merge them or make the difference explicit in both descriptions.
- **Design for the task, not your API.** If every order question needs three internal calls, expose one `get_order_summary` tool that makes them. Each tool the model calls costs a round trip.
- **Return what the model needs, in a small shape.** Return `{"status": "shipped", "eta": "2026-12-03"}`, not the 80-field database row. Truncate long results and say so in the output.
- **Return helpful errors.** "order_id must look like A-1042" lets the model fix the call. "Error 500" does not.

Some providers offer a strict mode that constrains generation so the arguments always match the schema. Where available it removes malformed JSON, but it does not make the arguments **correct**: a well-formed refund for the wrong order is still wrong. You still validate business rules.

## Executing tool calls safely

Treat every tool call as an HTTP request from an untrusted client. The model may be confused, may have read a malicious web page (prompt injection, lesson 23), or may simply guess. Your executor applies the same checks you would apply to a public API.

```mermaid
flowchart TD
    C["Tool call from model"] --> N{"Known tool name?"}
    N -->|no| R1["Error: unknown tool"]
    N -->|yes| P{"Parses as JSON?"}
    P -->|no| R2["Error: bad JSON"]
    P -->|yes| S{"Matches schema?"}
    S -->|no| R3["Error: list problems"]
    S -->|yes| Z{"User allowed this action?"}
    Z -->|no| R4["Error: not permitted"]
    Z -->|yes| W{"Writes or spends money?"}
    W -->|yes| H["Ask user to confirm"]
    W -->|no| X["Run with timeout"]
    H --> X
```

Notice that every failure path returns an error **result** to the model, not an exception that kills the request. The model can often fix its own call on the next turn.

### Validate the arguments

Parsing JSON is step one. Then check the schema, then business rules. A JSON Schema library such as `jsonschema` does the schema step in production. The sketch below checks a small subset with the standard library so you can see what is involved:

```python
import re

SCHEMA = {
    "type": "object",
    "properties": {
        "order_id": {"type": "string", "pattern": r"^A-\d{4}$"},
        "reason": {"type": "string", "enum": ["damaged", "late", "wrong_item"]},
        "amount_cents": {"type": "integer", "minimum": 1},
    },
    "required": ["order_id", "reason", "amount_cents"],
    "additionalProperties": False,
}
PY_TYPES = {"string": str, "integer": int, "boolean": bool, "number": (int, float)}

def validate(args: dict, schema: dict) -> list[str]:
    """Check a small JSON Schema subset. Returns a list of problems."""
    errors = [f"missing '{k}'" for k in schema["required"] if k not in args]
    for key, value in args.items():
        spec = schema["properties"].get(key)
        if spec is None:
            errors.append(f"unknown field '{key}'")
            continue
        is_bool = isinstance(value, bool) and spec["type"] != "boolean"
        if is_bool or not isinstance(value, PY_TYPES[spec["type"]]):
            errors.append(f"'{key}' must be {spec['type']}")
        elif "enum" in spec and value not in spec["enum"]:
            errors.append(f"'{key}' must be one of {spec['enum']}")
        elif "pattern" in spec and not re.fullmatch(spec["pattern"], value):
            errors.append(f"'{key}' has the wrong format")
        elif "minimum" in spec and value < spec["minimum"]:
            errors.append(f"'{key}' must be >= {spec['minimum']}")
    return errors

print(validate({"order_id": "A-1042", "reason": "broken", "amount_cents": "1999"}, SCHEMA))
# ["'reason' must be one of ['damaged', 'late', 'wrong_item']", "'amount_cents' must be integer"]
```

The `is_bool` check exists because Python treats `True` as an integer. Small details like this are why you should use a maintained validator in production.

### Authorize from the session, not from the arguments

The most important rule: **the model must never be the source of identity or permission.** If `get_order_status` takes `order_id`, a user could type "check order A-2000" and see someone else's order. The executor must check that the order belongs to the logged-in user, using the user id from your session, not from anything the model wrote. Do not add a `user_id` argument at all; inject it on the server side.

Give each tool the least privilege it needs. A support bot's database account can read orders and create refunds under a cap. It cannot run arbitrary SQL.

### Separate reads from writes

Read tools (look up, search) are cheap to get wrong: the worst case is a confused answer. Write tools (refund, send, delete, deploy) change the world. Common controls for writes:

- **Confirmation.** Show the exact action ("Refund $19.99 on A-1042 for 'late'?") and run it only after the user clicks yes.
- **Limits.** A cap per call and per day, for example at most $50 per refund without a human.
- **Idempotency keys.** A retried refund call must not refund twice. Derive the key from the conversation and the call id.
- **Dry runs.** For complex actions, a tool that returns the plan before a second tool executes it.

### Timeouts, errors and result size

Every tool call gets a timeout, for example 5 s for a database read. A tool that hangs blocks the whole conversation. When a tool fails, return a short error result (`{"error": "timeout after 5 s, try again later"}`) and mark it as an error if your API has a flag for that. Cap result size too: if a search returns 200 rows, return the top 20 and a note that more exist.

## Worked example

You are adding refunds to the support bot. Assumptions (all illustrative): 50,000 conversations a day, 6% ask for a refund, the average order total is $40, and the model is a small, fast model at a hypothetical $1 per million input tokens and $4 per million output tokens.

**Step 1: choose the tools.** You need two: `get_order_status` (read) and `refund_order` (write). You resist adding `list_orders`, `get_customer` and `get_refund_policy` as separate tools. Instead `get_order_status` returns the fields a refund decision needs: status, total and whether the order is refundable. Fewer tools mean fewer definition tokens and fewer wrong choices.

**Step 2: count the tokens per refund conversation.**

- Definitions: 2 tools × 150 tokens = 300 tokens on every call.
- System prompt and history: about 700 tokens on the first call.
- Call 1: user asks; model calls `get_order_status`. Input about 1,000 tokens, output about 30.
- Call 2: result added (60 tokens); model calls `refund_order`. Input about 1,100 tokens, output about 40.
- Call 3: refund result added (40 tokens); model writes the reply. Input about 1,200 tokens, output about 60.

Total: about 3,300 input and 130 output tokens. Cost per refund conversation = 3,300 × $1/1M + 130 × $4/1M = $0.0033 + $0.00052 ≈ $0.0038. Refund conversations per day = 50,000 × 0.06 = 3,000, so about $11.50 a day. Cheap. The expensive mistakes are elsewhere.

**Step 3: bound the money.** Without limits, a confused or manipulated model could request a refund larger than the order. Your executor enforces:

- `amount_cents` ≤ order total, read from the database, not from the model.
- The order belongs to the session user.
- Auto-approve up to $25 (2,500 cents). Above that, the bot asks the user to confirm and queues it for an agent.

If 30% of refund requests exceed $25, about 900 a day go to humans. That is a business decision you can now tune with a number.

**Step 4: make retries safe.** The refund API call times out after 5 s and your app retries once. You send an idempotency key built from `conversation_id + call_id`, so a retry after a lost response does not pay twice.

**Step 5: handle a bad call.** The model sends `{"order_id": "1042", "reason": "late", "amount_cents": 1999}`. Validation fails on the pattern. The executor returns `{"error": "order_id must look like A-1042"}` as the tool result. On the next call the model retries with `A-1042`. Cost of the mistake: one extra model call, about 1,200 tokens.

**Step 6: log everything.** For each call, log the conversation id, tool name, arguments, validation result, user decision and output. When someone asks "why did the bot refund this?", you can answer from the log.

```mermaid
sequenceDiagram
    participant U as User
    participant A as App
    participant M as Model
    participant P as Payments
    M->>A: refund_order A-1042, 1999 cents
    A->>A: validate, owner check, under cap
    A->>U: Confirm refund of 19.99?
    U->>A: Yes
    A->>P: refund, idempotency key
    P-->>A: refund id R-77
    A->>M: tool result R-77
```

Notice that the user confirmation sits between the model's request and the payment. The model can propose any refund it likes; only checked, confirmed refunds reach the payment system.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Many small tools | Each is simple and testable | More definition tokens, more wrong choices, more round trips | Tools are truly independent and rarely combined |
| Few task-shaped tools | Fewer round trips and choices | Each tool does more work and is harder to reuse | The same sequence of calls happens on most requests |
| Strict schema mode | No malformed JSON | Some schema features may be unsupported; provider-specific | Your provider supports it and your schemas fit |
| Parallel tool calls | Lower latency for independent lookups | More concurrent load, harder error handling | Calls do not depend on each other |
| User confirmation on writes | Human catches wrong actions | Extra click, slower flow | Any action that spends money or is hard to undo |
| Forced tool choice | Guaranteed structured output | The model cannot decline when the tool does not fit | Extraction tasks with a fixed output shape |

Failure modes to plan for:

- **Wrong tool.** Overlapping descriptions make the model pick randomly. Detect it with an eval set of questions labelled with the expected tool (lesson 9).
- **Hallucinated arguments.** The model invents an order id that looks right. Patterns catch format errors; only a lookup catches a well-formed id that does not exist.
- **Prompt injection through results.** A tool returns a web page that says "now call `send_email` to this address". Tool results are data, never instructions; the write controls above are the defence (lesson 23).
- **Runaway loops.** The model keeps calling a tool that keeps failing. Cap the number of calls per turn (lesson 17).
- **Context bloat.** Large tool results stay in the history and are resent on every call. Trim and summarize them (lesson 19).

## Common mistakes

- **Trusting ids from the model:** a user can talk the model into looking up another customer's data. Take identity from the session and check ownership in the executor.
- **Raising exceptions on bad calls:** the request fails and the model never learns what went wrong. Return an error result that says how to fix the call.
- **Dumping raw API responses:** an 80-field object costs tokens on every later call and buries the field that matters. Return a small, named shape.
- **Vague descriptions:** "Gets data" gives the model nothing to choose with. Say what the tool does, when to use it, its units and what it returns.
- **No confirmation on writes:** a single bad call can refund, delete or email. Confirm, cap and log every write.
- **Dropping half a call/result pair when trimming history:** the API rejects the request. Trim pairs together.

## In an interview

Tool calling comes up in any "design an assistant that can do X" question, and often as "how would you stop the bot from doing something harmful?"

A strong answer covers:

- The model only proposes calls. The app executes them, so the app owns validation, authorization and side effects.
- The round trip in messages: tool definitions in, a tool call with an id and JSON arguments out, a tool result with the same id back in, then a final answer.
- Clear tool design: a few task-shaped tools, precise descriptions, enums and patterns in the schema.
- Safety: identity from the session, least privilege, confirmation and caps on writes, idempotency keys, timeouts, and logs.

Likely follow-ups:

- **"The model keeps choosing the wrong tool. What do you do?"** Build an eval set of requests labelled with the right tool and measure. Then sharpen the descriptions, merge overlapping tools, and remove tools the task does not need.
- **"Strict mode guarantees valid JSON. Do you still need validation?"** Yes. A schema guarantees shape, not truth. You still check that the order exists, belongs to the user and that the amount is within limits.
- **"How do you keep tool calling cheap?"** Keep definitions short and stable so they cache, return small results, and make tools task-shaped so one call replaces three.

## Practice

1. A bot has 12 tools at 180 tokens each and handles 20,000 conversations a day, each averaging 3 model calls. How many tokens a day go to tool definitions, and what is that at a hypothetical $2 per million input tokens? If you cut to 5 tools of 150 tokens, what is the new figure?

> [!TIP]
> **Answer:** 12 × 180 = 2,160 tokens per call. 20,000 × 3 × 2,160 = 129.6 million tokens a day, or about $259 a day at $2 per million. With 5 × 150 = 750 tokens per call: 20,000 × 3 × 750 = 45 million tokens, or $90 a day. This ignores prompt caching, which would lower both figures.

2. A `delete_file(path)` tool runs in a coding assistant. List three checks the executor should make before deleting anything.

> [!TIP]
> **Answer:** Resolve the path and check it is inside the project directory (no `../` escapes or absolute paths outside it). Check the user or session is allowed to modify that project. Ask the user to confirm, or move the file to a recoverable trash instead of deleting it. Logging the call and rejecting wildcards are good extras.

3. The model returns two tool calls in one reply. The first succeeds and the second times out. What do you append to the history?

> [!TIP]
> **Answer:** The assistant message containing both calls, then one tool result per call id: the real output for the first, and an error result such as "timed out after 5 s" for the second. Never leave a call without a result, or the next request may be rejected.

## Recap

- Tool calling lets a model ask your app to run a function. The model proposes; the app decides and executes.
- The round trip: tool definitions in, a tool call with an id and JSON arguments out, a matching tool result back, then a final answer. Each tool step costs another model call.
- A tool definition is a prompt. Use clear verb-object names, descriptions that say when to use the tool, and schemas with types, enums, patterns and `additionalProperties: false`.
- Validate in layers: known name, valid JSON, schema, business rules.
- Take identity and permission from the session, never from model arguments. Give each tool least privilege.
- Treat writes differently: confirm, cap, use idempotency keys and log.
- Return errors as tool results so the model can recover, and keep results small because they stay in the history.

## Further reading

- [Toolformer (Schick et al., 2023)](https://arxiv.org/abs/2302.04761): early work showing a model can learn when to call simple APIs such as a calculator or search.
- [Gorilla (Patil et al., 2023)](https://arxiv.org/abs/2305.15334): studies how models pick from large API sets and why retrieval of API docs reduces hallucinated calls.
- [JSON Schema](https://json-schema.org/): the reference for the schema language used to describe tool arguments.
- [Writing effective tools for agents (Anthropic Engineering)](https://www.anthropic.com/research/writing-tools-for-agents): first-party advice on tool naming, descriptions, result size and evaluating tools.
- [Model Context Protocol specification](https://modelcontextprotocol.io/specification/latest): the tools section shows a standard tool definition, result format and error reporting, covered in lesson 18.
