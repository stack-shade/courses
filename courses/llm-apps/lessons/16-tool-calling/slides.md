---
title: "Tool calling"
subtitle: "Module 4: Tools and agents"
---

<!-- layout: title -->
# Tool calling
How a model asks your app to act, and how your app decides whether it may.

???
In this lesson we let a model use functions in your app. We will run the round trip, write tool definitions the model can use well, and build an executor that stays safe when the model is wrong.

---

<!-- layout: numbers -->
# The cost of one extra capability
- **8 tools × 150 tokens** = 1,200 tokens on every call
- **2 model calls** per question that needs a tool
- **120 million tokens/day** at 50,000 conversations
- **$120/day** at a hypothetical $1 per million input tokens

???
These numbers are illustrative, but the shape is real. Tool definitions ride along on every call, and each tool use adds a model call. Know this cost before you add your tenth tool.

---

<!-- layout: diagram -->
# The model proposes, the app disposes
```mermaid
flowchart LR
    A[App] -->|"messages + tools"| M[Model]
    M -->|"tool call + JSON args"| A
    A --> V{"Valid and allowed?"}
    V -->|yes| T[Tool]
    T -->|result| A
    A -->|"tool result"| M
```
Every arrow that touches a real system starts in your app.

???
Think of the model as a new hire who can only fill in request forms. Your app is the clerk who checks each form and runs only the allowed ones. That check is the single safety boundary in the whole design.

---

<!-- layout: section -->
# The round trip
Five steps and two model calls.

???
Let's look at the exact messages that move between your app and the model. Getting this format right avoids a whole class of API errors.

---

<!-- layout: anim -->
# One tool-call round trip
```anim
{
  "type": "sequence",
  "title": "One tool-call round trip",
  "participants": ["User", "App", "Model", "Orders DB"],
  "messages": [
    { "from": "User", "to": "App", "label": "Where is order A-1042?", "caption": "The user asks something the model cannot know." },
    { "from": "App", "to": "Model", "label": "messages + tool definitions", "caption": "The app sends the conversation and the tool list." },
    { "from": "Model", "to": "App", "label": "call_1 get_order_status", "caption": "The model returns a tool call with JSON arguments." },
    { "from": "App", "to": "App", "label": "validate, authorize", "caption": "The app checks the arguments and the user's rights." },
    { "from": "App", "to": "Orders DB", "label": "SELECT status, eta", "caption": "The app, not the model, runs the query." },
    { "from": "App", "to": "Model", "label": "tool result for call_1", "caption": "The result goes back with the same call id." },
    { "from": "Model", "to": "App", "label": "final text answer", "caption": "The model answers from real data." }
  ]
}
```

???
The user asks about an order. The app sends the conversation plus the tool list. The model replies with a tool call, not text. The app validates and runs the query, then sends the result back tagged with the same call id. Only then does the model write the answer.

---

<!-- layout: code -->
# The loop in provider-neutral Python
```python
reply = call_model(messages, tools)
while "tool_calls" in reply:
    messages.append({"role": "assistant",
                     "tool_calls": reply["tool_calls"]})
    for call in reply["tool_calls"]:
        args = json.loads(call["arguments"])
        output = TOOLS[call["name"]](**args)
        messages.append({"role": "tool",
                         "tool_call_id": call["id"],
                         "content": json.dumps(output)})
    reply = call_model(messages, tools)
return reply["text"]
```

???
This is the whole mechanism. Append the assistant message with the calls, then one result per call id, then call the model again. This version is naive on purpose: it trusts the arguments and never stops. We fix both.

---

<!-- layout: anim -->
# The history grows every round trip
```anim
{
  "type": "table",
  "title": "Message history for one question",
  "columns": ["#", "role", "content"],
  "frames": [
    { "rows": [["1", "user", "Where is A-1042?"]], "caption": "The history starts with the question." },
    { "rows": [["1", "user", "Where is A-1042?"], ["2", "assistant", "tool call call_1"]], "highlightRows": [1], "caption": "The tool call is stored as an assistant message." },
    { "rows": [["1", "user", "Where is A-1042?"], ["2", "assistant", "tool call call_1"], ["3", "tool", "call_1: shipped"]], "highlightRows": [2], "caption": "The result goes in with the matching id." },
    { "rows": [["1", "user", "Where is A-1042?"], ["2", "assistant", "tool call call_1"], ["3", "tool", "call_1: shipped"], ["4", "assistant", "Shipped, Dec 3"]], "highlightRows": [3], "caption": "All four messages are resent on the next turn." }
  ]
}
```

???
Watch the history fill in. The call and its result are a pair: keep them together and in order. And everything here is resent next turn, so a five-thousand-token tool result costs you again on every later call.

---

<!-- layout: section -->
# Describing tools
The definition is a prompt.

???
The model chooses a tool from its name, description and schema. It never sees your code. So you write definitions the way you write prompts: precisely.

---

<!-- layout: compare -->
# Weak versus strong definitions
## Weak
- Name: `process`
- "Handles refunds"
- `reason`: any string
- `amount`: unclear units
## Strong
- Name: `refund_order`
- When to use, preconditions, return value
- `reason`: enum of 3 values
- `amount_cents`: integer, minimum 1

???
A verb-object name says what the tool does. The description says when to use it and what comes back. Enums, patterns and explicit units remove whole classes of bad input before your code even runs.

---

<!-- layout: bullets -->
# Habits that pay off
- **Fewer, distinct tools**: no `search_orders` next to `find_orders`
- **Task-shaped tools**: one call instead of three
- **Small results**: 3 fields, not an 80-field row
- **Helpful errors**: say how to fix the call
- `additionalProperties: false` stops invented fields

???
Overlapping tools make the model guess. Task-shaped tools save round trips. Small results save tokens on every later call. And an error that says what the right format is lets the model fix itself.

---

<!-- layout: section -->
# Executing safely
Treat every call like a request from an untrusted client.

???
The model might be confused, might be guessing, or might have read a malicious page. Your executor applies the same checks you would apply to a public API.

---

<!-- layout: diagram -->
# The executor's checklist
```mermaid
flowchart TD
    C[Tool call] --> N{"Known tool?"}
    N -->|yes| S{"Schema valid?"}
    S -->|yes| Z{"User allowed?"}
    Z -->|yes| W{"A write?"}
    W -->|yes| H[Confirm with user]
    W -->|no| X[Run with timeout]
    H --> X
```
Every "no" returns an error result to the model.

???
Check the name, parse and validate the arguments, then check that this user may do this. Writes get a confirmation step. Every failure becomes an error result, so the model can try again instead of the request crashing.

---

<!-- layout: statement -->
# Identity comes from the session, never from the model
Inject the user id server-side and check ownership on every call.

???
If the tool takes an order id, a user can ask about someone else's order. The executor must check that the order belongs to the logged-in user. Never add a user id argument the model can fill in.

---

<!-- layout: numbers -->
# Worked example: refunds
- **3 model calls** per refund conversation
- **about $0.004** per conversation at hypothetical prices
- **$25 cap** before a human confirms
- **1 idempotency key** per call so retries never pay twice

???
Adding refunds costs about eleven dollars a day in tokens in our illustrative setup. The real risk is money leaving, so the executor checks ownership, caps the amount, asks the user to confirm and uses an idempotency key.

---

<!-- layout: quiz -->
# Strict mode guarantees valid JSON. Do you still validate?
- No, the schema guarantees correctness
- Only for write tools
- Yes: shape is not truth, check business rules (correct)
- Only when the model is small

???
A well-formed refund for the wrong order is still wrong. Strict mode removes malformed JSON, but you still check that the order exists, belongs to the user and that the amount is within limits.

---

<!-- layout: recap -->
# Recap
- The model **proposes** calls; the app validates and executes
- Round trip: call with id and JSON args, result with the same id
- Definitions are prompts: clear names, descriptions, enums, patterns
- Identity from the session; least privilege per tool
- Writes need confirmation, caps, idempotency keys and logs
- Errors go back as results; keep results small

???
That is tool calling. In the next lesson we put this round trip inside a loop and let the model take many steps, which means we need stop conditions, budgets and loop detection.
