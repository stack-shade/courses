---
title: "Streaming and UX"
slug: "21-streaming-and-ux"
number: 21
module: "production"
summary: "Server-sent events, partial rendering, cancellation and designing for slow, fallible output."
objectives:
  - "Stream tokens from server to browser with server-sent events"
  - "Handle cancellation and partial failure in the UI and on the server"
  - "Design interfaces that set the right expectations for slow, fallible output"
prerequisites: ["04-calling-a-model-api", "05-cost-and-latency"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "WHATWG HTML Standard: Server-sent events"
    url: "https://html.spec.whatwg.org/multipage/server-sent-events.html"
  - title: "MDN: Using server-sent events"
    url: "https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events"
  - title: "MDN: AbortController"
    url: "https://developer.mozilla.org/en-US/docs/Web/API/AbortController"
  - title: "WHATWG Streams Standard"
    url: "https://streams.spec.whatwg.org/"
  - title: "Python docs: asyncio task cancellation"
    url: "https://docs.python.org/3/library/asyncio-task.html#task-cancellation"
---

## Why this matters

A support assistant answers in about 400 tokens. Suppose the model generates 50 tokens per second after a 0.6 second wait for the first token. These numbers are illustrative, but the shape is typical. Without streaming, the user stares at a spinner for 0.6 + 400 / 50 = 8.6 seconds and then sees a wall of text. With streaming, the first words appear after 0.6 seconds and the rest arrive at about reading speed.

The total time is the same. The experience is not. Users judge a chat feature by how long they wait before *anything* happens, and 8.6 seconds of nothing feels broken.

Streaming also brings new problems that a single request and response never had:

- The connection can drop at token 230 of 400. What does the user see, and what does the server do?
- The user can press **Stop** at token 50. Does the server keep generating, and paying for, the other 350 tokens?
- A proxy between you and the browser can buffer the whole response, so you pay the complexity of streaming and get none of the benefit.
- The answer can be wrong, slow or refused. The interface has to say so honestly.

## Mental model

Think of a streamed answer as a pipe with three segments. Tokens flow from the model provider to your server, from your server to the browser, and from the browser's network buffer to the screen. Each segment can stall, buffer or break on its own, and cancellation has to travel the pipe backwards.

```mermaid
flowchart LR
    P["Model provider"] -->|"token stream"| S["Your server"]
    S -->|"SSE over HTTP"| X["Proxy or CDN"]
    X --> B["Browser"]
    B --> U["Rendered message"]
    U -.->|"Stop pressed"| B
    B -.->|"abort request"| S
    S -.->|"close upstream"| P
```

Notice the two directions. Data flows left to right. A stop signal must flow right to left through every segment, or some part of the pipe keeps working for nobody. Your server is the middle of the pipe, so it owns two jobs: keep the bytes moving forward without buffering, and pass cancellation backwards promptly.

Two numbers describe the forward flow: **time to first token (TTFT)**, including queueing, prompt processing and every hop, and the **output rate** in tokens per second after that. Total time is roughly TTFT + output tokens ÷ output rate. Streaming changes neither number. It changes *which one the user feels*.

## Server-sent events: the transport

Server-sent events (SSE) are a simple, one-way, text format for pushing messages from a server to a browser over an ordinary HTTP response. They are defined in the WHATWG HTML Standard, in the section on server-sent events, together with the browser's `EventSource` interface. Most model provider APIs also use an SSE-style format for their own streaming responses, so you will meet it on both sides of your server.

### The wire format

The server responds with `Content-Type: text/event-stream` and keeps the response open. The body is UTF-8 text made of fields, one per line, in the form `name: value`. A blank line ends an event.

| Field | Meaning |
|---|---|
| `data` | The payload. Several `data` lines in one event are joined with newlines. |
| `event` | The event type. Without it, the type is `message`. |
| `id` | The event ID. The browser remembers the last one it saw. |
| `retry` | How many milliseconds the browser should wait before reconnecting. |
| Line starting with `:` | A comment. Ignored by the parser; useful as a heartbeat. |

Here is a small Python helper that formats one event. It splits multi-line data so that a newline inside a token cannot end the event early.

```python
def sse_event(data: str, event: str | None = None, id: str | None = None) -> str:
    """Format one server-sent event. Each data line gets its own 'data:' field."""
    lines = []
    if event:
        lines.append(f"event: {event}")
    if id:
        lines.append(f"id: {id}")
    for part in data.split("\n"):
        lines.append(f"data: {part}")
    return "\n".join(lines) + "\n\n"   # a blank line ends the event

print(sse_event("Hel", id="1"), end="")
print(sse_event("line one\nline two", event="delta", id="2"), end="")
print(sse_event('{"reason": "stop"}', event="done", id="3"), end="")
```

Running it prints:

```text
id: 1
data: Hel

event: delta
id: 2
data: line one
data: line two

event: done
id: 3
data: {"reason": "stop"}
```

In practice most apps send each chunk as a small JSON object in `data`, such as `{"delta": "Hel"}`, and use a few event types: `delta` for text, `tool` for tool-call progress, `error`, and `done` with the finish reason and token usage. JSON escapes newlines inside strings, which removes the multi-line problem entirely.

You can watch a stream arrive with `curl -N`, which turns off curl's output buffering.

```anim
{
  "type": "terminal",
  "title": "Watching an SSE stream with curl",
  "frames": [
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'"], "caption": "Send a chat request and keep the response open." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "id: 1", "data: {\"delta\": \"Hello\"}", ""], "caption": "The first event arrives after the time to first token." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "id: 1", "data: {\"delta\": \"Hello\"}", "", "event: delta", "id: 2", "data: {\"delta\": \"! How can\"}", ""], "caption": "More deltas follow, each ended by a blank line." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "id: 2", "data: {\"delta\": \"! How can\"}", "", ": ping", "", "event: done", "id: 3", "data: {\"finish\": \"stop\", \"output_tokens\": 9}"], "caption": "A comment heartbeat, then a done event with usage. Output simplified." }
  ]
}
```

Notice the final `done` event. Without an explicit end marker, the client cannot tell a finished answer from a dropped connection, because both look like the stream closing.

### EventSource and its limits

The browser's built-in `EventSource` object parses this format for you, fires an event per message, and **reconnects automatically** when the connection drops. On reconnect it sends the last ID it saw in a `Last-Event-ID` request header, so a server that kept the events can resume from there. The spec also lets the server stop reconnection: a response of HTTP 204 No Content tells the browser not to try again.

`EventSource` has two limits that matter for LLM apps:

1. It only makes **GET** requests. Chat requests usually carry a long prompt and history in a POST body.
2. It cannot set arbitrary request headers, such as an `Authorization` header. It can only send cookies.

So many LLM front ends skip `EventSource` and use `fetch` with a streaming response body instead, parsing the SSE format themselves. You lose automatic reconnection and must handle it in your code, but you gain POST bodies, custom headers and a clean way to cancel. A second option is to POST the request, get back a job ID, and open an `EventSource` on `GET /jobs/{id}/events`. That keeps automatic reconnection and fits well with the resumable design later in this lesson.

Parsing the format is short. This parser follows the main rules of the spec: comments are skipped, one leading space after the colon is removed, and an event is dispatched at a blank line.

```python
def parse_sse(lines):
    """Yield (event, data, id) from an iterable of decoded text lines."""
    event, data, last_id = "message", [], None
    for raw in lines:
        line = raw.rstrip("\r\n")
        if line == "":                      # blank line: dispatch
            if data:
                yield event, "\n".join(data), last_id
            event, data = "message", []
            continue
        if line.startswith(":"):            # comment, e.g. a heartbeat
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            data.append(value)
        elif field == "event":
            event = value
        elif field == "id":
            last_id = value

stream = ["id: 1", "data: Hel", "", ": ping", "", "event: done", "data: {}", ""]
for ev in parse_sse(stream):
    print(ev)
# ('message', 'Hel', '1')
# ('done', '{}', '1')
```

Notice that the `done` event reports ID `1`. In SSE, the last event ID persists until a new `id` field replaces it. You will use the same parser shape when you read a provider's stream on your server.

### SSE compared with the alternatives

| Transport | Direction | Works through ordinary HTTP proxies | Reconnect built in | Fits LLM output when |
|---|---|---|---|---|
| SSE with `EventSource` | Server to client | Usually, if buffering is off | Yes, with `Last-Event-ID` | GET is acceptable, cookies carry auth |
| `fetch` with a streamed body | Server to client | Usually, if buffering is off | No, you write it | You need POST, headers and easy abort |
| WebSocket | Both ways | Needs upgrade support | No | The client also streams, for example live audio |
| Polling | Client pulls | Yes | Not needed | Streaming is blocked or answers are short |

For text generation, one-way is enough. WebSockets add a second protocol to secure and scale for little gain unless the client also streams.

## The server: relay without buffering

Your server sits between the provider and the browser. A request handler for a streamed chat does five things:

1. Authenticate the user and check rate limits *before* calling the model.
2. Open a streaming request to the provider.
3. For each chunk from the provider, translate it into your own event format and write it to the client immediately.
4. At the end, send a `done` event with the finish reason and usage, and record usage for billing.
5. On any error or client disconnect, close the provider stream and log what happened.

Do not forward the provider's raw events to the browser. Your own small schema hides provider details, eases fallback between providers (lesson 22), and gives you one place to filter output (lesson 24).

### Hidden buffers

Every layer that buffers the response breaks streaming. The bytes leave your handler, then sit in a buffer until it fills or the response ends. Common culprits:

- **Your framework** collecting the whole body. Use its streaming response type with an async generator.
- **Response compression.** A gzip layer may wait for enough bytes to compress. Turn compression off for `text/event-stream` or make sure it flushes each event.
- **Reverse proxies.** Many proxies buffer responses by default. For example, nginx honours a response header `X-Accel-Buffering: no` to turn buffering off for one response. Check your proxy's documentation.
- **Idle timeouts.** Load balancers often close connections that send nothing for a while. A reasoning step or a slow tool call can be silent for 20 seconds. Send a comment line such as `: ping` every 10 to 15 seconds.

> [!TIP]
> Test streaming through the full production path, not just against your local server. Run `curl -N` against the public URL. If all events appear at once at the end, something in between is buffering.

## Cancellation: stop means stop

Stop means three things: stop showing tokens, stop generating, and stop billing. The browser part is easy. The server part is where most apps leak.

### The browser side

With `fetch`, cancellation uses an `AbortController`. Calling `abort()` ends the request and closes the connection.

```javascript
// Browser: start a streamed request and cancel it on Stop.
const controller = new AbortController();
stopButton.onclick = () => controller.abort();
const res = await fetch("/chat", {
  method: "POST",
  body: JSON.stringify({ q }),
  signal: controller.signal,
});
```

### The server side

On the server, a client disconnect shows up differently per framework. In many Python async frameworks, the handler's task is cancelled or the next write fails. Either way, your code must then **close the upstream provider stream**. If it does not, the provider keeps generating, and many APIs bill output tokens for work that was produced even if nobody read it. Whether a provider stops and stops billing when you close the connection is provider-specific, so check its documentation.

Here is the pattern with `asyncio`, using a fake provider stream so it runs anywhere. The `finally` block is the important part.

```python
import asyncio

async def fake_model_stream(tokens: list[str], delay_s: float):
    """Stand-in for a provider stream that yields one token at a time."""
    try:
        for tok in tokens:
            await asyncio.sleep(delay_s)
            yield tok
    finally:
        print("upstream closed")             # where you close the provider request

async def relay(send, tokens):
    sent = 0
    stream = fake_model_stream(tokens, delay_s=0.02)
    try:
        async for tok in stream:
            await send(tok)
            sent += 1
    except asyncio.CancelledError:
        print(f"client gone after {sent} tokens")
        raise
    finally:
        await stream.aclose()                 # stop paying for tokens nobody reads

async def main():
    out = []
    async def send(tok):
        out.append(tok)
    task = asyncio.create_task(relay(send, ["tok"] * 100))
    await asyncio.sleep(0.11)                 # user presses Stop
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    print("tokens shown:", len(out))

asyncio.run(main())
```

Running it prints (timing may shift the count by one):

```text
upstream closed
client gone after 5 tokens
tokens shown: 5
```

Notice two details. The handler re-raises `CancelledError` instead of swallowing it, which the Python docs recommend so that cancellation completes. And the upstream is closed in `finally`, so it also runs on errors, not only on cancellation.

```anim
{
  "type": "sequence",
  "title": "Stop travels backwards through the pipe",
  "participants": ["User", "Browser", "Server", "Provider"],
  "messages": [
    { "from": "Browser", "to": "Server", "label": "POST /chat", "caption": "The browser opens a streamed request." },
    { "from": "Server", "to": "Provider", "label": "stream request", "caption": "The server opens a streamed call to the provider." },
    { "from": "Provider", "to": "Server", "label": "tokens 1 to 50", "caption": "Tokens start flowing back." },
    { "from": "Server", "to": "Browser", "label": "delta events", "caption": "The server relays each chunk as an event." },
    { "from": "User", "to": "Browser", "label": "presses Stop", "caption": "The user has seen enough." },
    { "from": "Browser", "to": "Server", "label": "abort, connection closed", "caption": "AbortController closes the request." },
    { "from": "Server", "to": "Provider", "label": "close upstream stream", "caption": "The server closes the provider stream in its cleanup." },
    { "from": "Server", "to": "Server", "label": "log usage: stopped", "caption": "Usage is recorded with a stopped finish reason." }
  ]
}
```

Notice the last step. Record the stop as its own outcome. A rising rate of stopped answers is a quality signal: users are stopping answers that are too long or going the wrong way (lesson 25).

### When stop should not mean stop

Some work should outlive the connection. An agent that has started a multi-step task, a long report, or anything that writes data may be better as a **background job**. The server runs generation in a worker, appends each event to a short-lived log keyed by job ID, and the browser subscribes to that log. Closing the tab no longer kills the job. Reconnecting with `Last-Event-ID` replays the events the browser missed.

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant W as Worker
    participant L as Event log
    B->>S: POST /jobs
    S->>W: start job 42
    S-->>B: 202 job 42
    B->>S: GET /jobs/42/events
    W->>L: append events 1 to 80
    S-->>B: events 1 to 80
    Note over B,S: network drops
    B->>S: GET events, Last-Event-ID 80
    S-->>B: events 81 onward from log
```

Notice that the worker never sees the network drop. Generation and delivery are decoupled. The cost is storage for the log and an explicit cancel endpoint, because closing the connection no longer cancels anything. Use it when answers are long or expensive; use the simpler direct relay for short chat replies.

## Partial failure mid-stream

A stream can fail after it starts. By then the HTTP status is already `200`, so you cannot signal the error with a status code. You need an in-band error event.

Typical failures: the provider errors mid-stream (say, an overload after 120 tokens), the connection drops, a length limit cuts the answer, or an output filter fires partway through (lesson 24). A simple contract:

```text
event: error
data: {"code": "upstream_overloaded", "retryable": true, "partial": true}
```

The client keeps the partial text, marks it as incomplete, and offers **Retry**. On retry, you usually regenerate from the start. Asking the model to "continue" from a cut-off point can work, but it can also repeat or contradict itself; test it on your own eval set before relying on it.

Treat a `max_tokens`-style finish reason as a different case from an error. The answer is complete as far as the model is concerned, but cut short. Show a **Continue** action or raise the limit for that feature.

A message in the UI can then be in one of a few clear states:

```mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Streaming: first token
    Waiting --> Failed: error before first token
    Streaming --> Done: done event
    Streaming --> Stopped: user pressed Stop
    Streaming --> Failed: error event or drop
    Streaming --> Truncated: length limit
    Failed --> Waiting: Retry
    Truncated --> Streaming: Continue
```

Notice that "Stopped", "Failed" and "Truncated" are different states with different actions. Collapsing them into one "something went wrong" message hides useful information from the user and from your metrics.

## Rendering partial output and setting expectations

The browser receives fragments, not words. A chunk can end in the middle of a word, a Markdown link or a code fence. Good streaming interfaces handle this calmly.

### Rendering

- **Append to a text buffer, render the buffer.** Re-render the whole message from the accumulated text on each animation frame, not on each token. At 50 tokens per second, rendering per token wastes work; batching to the display's frame rate is smooth enough.
- **Render incomplete Markdown safely.** An unclosed code fence would turn the rest of the message into code for a moment. Many renderers handle this; if yours does not, close open fences temporarily when rendering partial text.
- **Do not jump the page.** Auto-scroll only if the user is already at the bottom. If they scrolled up to reread something, leave them there.
- **Make it accessible.** Screen readers should not announce every token. Announce the message when it completes, or in sentence-sized pieces.
- **Escape everything.** Model output is untrusted text. Render it as text or through a sanitising Markdown renderer, never as raw HTML. Lesson 23 shows how auto-loaded images in output can leak data.

### Streaming structured output and tools

Not all output is prose. If a feature produces JSON, a half-received object is not valid JSON. Options: stream the prose parts and send structured parts as complete events, or use a partial-JSON parser and only display fields once they close. When an agent calls tools, the model may be silent for seconds while a tool runs. Send a `tool` event such as `{"status": "Searching the help centre"}` so the user sees progress, and the heartbeat keeps proxies from closing the connection.

### Expectations

Streaming makes text look confident and finished as it appears. A few patterns keep expectations honest:

- Show a **Stop** button the whole time the answer streams.
- Before the first token, show a short status such as "Reading 3 documents" rather than a bare spinner.
- Show sources as they arrive, and mark answers that could not be grounded.
- Say plainly when an answer was cut short or failed.

```anim
{
  "type": "bars",
  "title": "What the user waits for (illustrative)",
  "unit": "s",
  "frames": [
    { "bars": [{ "label": "Buffered", "value": 8.6 }], "caption": "Buffered: 400 tokens at 50 tokens/s after 0.6 s, then all at once." },
    { "bars": [{ "label": "Buffered", "value": 8.6 }, { "label": "Streamed TTFT", "value": 0.6 }], "highlight": ["Streamed TTFT"], "caption": "Streamed: the first words appear after 0.6 s." },
    { "bars": [{ "label": "Buffered", "value": 8.6 }, { "label": "Streamed TTFT", "value": 0.6 }, { "label": "Streamed total", "value": 8.6 }], "caption": "Total time is unchanged; only the wait before reading shrinks." }
  ]
}
```

Notice the last bar. Streaming moves the first useful moment from 8.6 s to 0.6 s but does not make the answer faster. To cut total time you need fewer output tokens, a faster model, or caching (lesson 22).

## Worked example

You run an internal policy assistant. Assumptions, all illustrative:

- Peak: 20 new chat requests per second.
- Typical answer: 350 output tokens at 40 tokens per second, after a TTFT of 0.8 s.
- Hypothetical price: $10 per million output tokens.
- 15% of answers are stopped by users, on average after 80 tokens.
- A load balancer in front of the app closes connections idle for 30 s. Some answers include a document search tool that takes up to 25 s.

**Step 1: user-visible latency.** Buffered, an answer takes 0.8 + 350 / 40 = 9.55 s. Streamed, the user starts reading at 0.8 s. That is the main reason to stream.

**Step 2: concurrent open streams.** Each stream stays open about 9.55 s. By Little's law, open streams = 20 requests/s × 9.55 s ≈ 191 concurrent connections at peak. Your server must handle about 200 long-lived connections, so use an async server rather than one thread per request.

**Step 3: the cost of ignoring Stop.** 15% of 20 requests/s is 3 stopped answers per second. If the server does not close the upstream stream, each still generates 350 − 80 = 270 unread tokens. That is 3 × 270 = 810 tokens/s, or about 70 million tokens per day at a constant peak rate. At the hypothetical $10 per million tokens, that is about $700 per day of output nobody reads, roughly 12% of output spend. Real traffic is not at peak all day, so the true figure is lower, but the fix is one `finally` block.

**Step 4: the idle timeout.** The 25 s tool call sends nothing for 25 s. That is under the 30 s idle timeout, but with no margin. Send a `tool` status event when the call starts and a `: ping` comment every 10 s. The longest silence drops to 10 s.

**Step 5: buffering.** Testing with `curl -N` through the public URL shows all events arriving at once. The reverse proxy buffers responses. Turning off buffering for `text/event-stream` responses fixes it; you confirm TTFT through the proxy is now about 0.8 s.

**Step 6: failure contract.** Add `done` with finish reason and usage, and `error` with a `retryable` flag. The UI keeps partial text, marks it, and offers Retry. Log stopped, failed and truncated outcomes separately.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Buffered response | Simplest; output can be checked before display | Long blank wait | Short outputs, batch jobs, strict output review |
| SSE with `EventSource` | Built-in parsing and reconnect | GET only, cookie auth only | Resumable job streams |
| `fetch` with streamed body | POST bodies, headers, easy abort | Write your own parser and reconnect | Most chat features |
| WebSocket | Two-way streaming | Separate protocol to scale and secure | Voice or collaborative clients |
| Background job plus event log | Survives disconnects; resumable | Storage, cancel endpoint, more moving parts | Long agent runs or expensive reports |

Failure modes to plan for:

- **Silent buffering.** Works locally, not in production. Test the real path.
- **Orphaned generation.** The user leaves, the provider keeps generating, you keep paying. Close upstream on disconnect.
- **Ambiguous endings.** No `done` event, so a dropped connection looks like a finished answer. Always send an explicit end marker.
- **Reconnect storms.** After a deploy, thousands of clients reconnect at once. Use the `retry` field and client jitter.
- **Streamed harm.** Text is on screen before an output check finishes. Lesson 24 covers buffering a few sentences or withdrawing a message.

## Common mistakes

- **Forwarding the provider's raw stream to the browser:** it ties your front end to one provider and skips your own filtering. Translate chunks into your own small event schema.
- **No end marker:** the client cannot tell a finished answer from a dropped connection. Send a `done` event with finish reason and usage.
- **Not closing the upstream on disconnect:** you pay for tokens nobody reads. Close the provider stream in a `finally` block and re-raise cancellation.
- **Rendering on every token:** it wastes CPU and makes the page stutter on long answers. Re-render from the accumulated buffer once per animation frame.
- **Auto-scrolling a user who scrolled up:** it fights the reader. Auto-scroll only when the view is already at the bottom.
- **Treating every ending as "error":** stopped, failed and truncated need different actions. Model them as separate states and log them separately.

## In an interview

Streaming comes up in any "design a chat assistant" question, often as "how would you make it feel fast?" or "what happens if the user closes the tab?"

A strong answer covers: TTFT versus total time; SSE or a streamed `fetch`, with reasons; an event schema with `done` and `error`; closing the upstream on disconnect; heartbeats and proxy buffering; and a UI that separates stopped, failed and truncated answers.

Likely follow-ups:

- **"Why not WebSockets?"** Output is one-way. SSE or a streamed HTTP response works through ordinary HTTP infrastructure and is simpler to secure and scale. Use WebSockets when the client also streams, for example audio.
- **"How do you resume after a dropped connection?"** Give each event an ID, keep recent events in a log keyed by job, and replay from the `Last-Event-ID` the client sends. This means generation runs as a job, not tied to the connection.
- **"How do you run safety checks on streamed output?"** Check in parallel and withdraw the message if a check fails, or hold back a small window of text until it passes. It is a trade between latency and the risk of showing harmful text briefly.

## Practice

1. An answer has a TTFT of 1.2 s and 600 output tokens at 60 tokens per second. How long does the user wait before reading with and without streaming? If 300 requests per second arrive at peak, about how many streams are open at once?

> [!TIP]
> **Answer:** Without streaming, 1.2 + 600 / 60 = 11.2 s. With streaming, 1.2 s. Open streams ≈ 300 × 11.2 ≈ 3,360 by Little's law, so you need an async server and enough file descriptors and proxy connection capacity.

2. Your stream works with `curl` against `localhost`, but through the public URL all events arrive at the end. List three places to look.

> [!TIP]
> **Answer:** Response compression that waits for more bytes, a reverse proxy or CDN that buffers responses (turn buffering off for `text/event-stream`), and your framework collecting the body instead of using a streaming response type.

3. A user presses Stop after 40 tokens of a 500-token answer. Your server has no disconnect handling. What happens, and what is the fix?

> [!TIP]
> **Answer:** The browser stops reading, but the server keeps reading from the provider until the answer completes, so you likely pay for about 460 unread output tokens. Close the provider stream in a `finally` block when the client disconnects or the handler is cancelled, and log the outcome as stopped.

## Recap

- Streaming cuts the wait before the user can read; it does not cut total generation time.
- SSE is a simple text format: `data`, `event`, `id` and `retry` fields, and a blank line ends each event.
- `EventSource` reconnects with `Last-Event-ID` but only does GET; `fetch` with a streamed body handles POST and abort.
- Define your own event schema with explicit `done` and `error` events.
- On disconnect, close the upstream stream so you stop generating and paying.
- Hunt buffering in compression, proxies and frameworks; send heartbeats through silent tool calls.
- Model stopped, failed and truncated answers as different UI states with different actions.

## Further reading

- [WHATWG HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html): the definitive spec for the event stream format, `EventSource`, reconnection and `Last-Event-ID`.
- [MDN: Using server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events): practical examples of the format and the browser API.
- [MDN: AbortController](https://developer.mozilla.org/en-US/docs/Web/API/AbortController): how the browser cancels a `fetch` request.
- [WHATWG Streams Standard](https://streams.spec.whatwg.org/): the readable streams behind `fetch` response bodies.
- [Python docs: asyncio task cancellation](https://docs.python.org/3/library/asyncio-task.html#task-cancellation): how cancellation propagates and why you should re-raise `CancelledError`.
