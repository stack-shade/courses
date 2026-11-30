---
title: "Streaming and UX"
subtitle: "Module 5: Production"
---

<!-- layout: title -->
# Streaming and UX
Get words on screen fast, stop cleanly, and fail honestly.

???
This lesson is about the part of an LLM feature users feel first: waiting. We will stream tokens with server-sent events, cancel properly, and design an interface for output that is slow and sometimes fails.

---

<!-- layout: numbers -->
# The blank-screen problem
- **0.6 s** to the first token (illustrative)
- **400 tokens** at 50 tokens/s
- **8.6 s** of spinner without streaming
- **0.6 s** before reading with streaming

???
The total time is the same either way. Without streaming, the user stares at nothing for over eight seconds. With streaming, they start reading in well under a second. Users judge the feature by that first wait.

---

<!-- layout: diagram -->
# The pipe has three segments
```mermaid
flowchart LR
    P[Provider] -->|tokens| S[Server]
    S -->|SSE| X[Proxy]
    X --> B[Browser]
    B -.->|abort| S
    S -.->|close| P
```
Data flows right; Stop must flow left through every segment.

???
Tokens flow from the provider to your server, through proxies, to the browser. Any segment can buffer or break. Cancellation has to travel the other way, or some part keeps working for nobody.

---

<!-- layout: section -->
# Server-sent events
A one-way text format over plain HTTP.

???
Server-sent events are defined in the WHATWG HTML Standard. Most provider streaming APIs use the same style of format, so you will parse it on the server and produce it for the browser.

---

<!-- layout: code -->
# The wire format
```text
Content-Type: text/event-stream

event: delta
id: 1
data: {"delta": "Hello"}

: ping

event: done
id: 2
data: {"finish": "stop", "output_tokens": 9}
```

???
Each field is a line: data, event, id or retry. A blank line ends the event. A line starting with a colon is a comment, which makes a handy heartbeat. Always end with an explicit done event, so a dropped connection never looks like a finished answer.

---

<!-- layout: anim -->
# Watching a stream arrive
```anim
{
  "type": "terminal",
  "title": "curl -N against a chat endpoint",
  "frames": [
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'"], "caption": "Send a request and keep the response open." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "data: {\"delta\": \"Hello\"}", ""], "caption": "The first event arrives after the time to first token." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "data: {\"delta\": \"Hello\"}", "", "event: delta", "data: {\"delta\": \"! How can\"}", ""], "caption": "More deltas follow, each ended by a blank line." },
    { "lines": ["$ curl -N -X POST localhost:8000/chat -d '{\"q\": \"Hi\"}'", "event: delta", "data: {\"delta\": \"! How can\"}", "", ": ping", "", "event: done", "data: {\"finish\": \"stop\"}"], "caption": "A heartbeat comment, then the done event. Output simplified." }
  ]
}
```

???
Curl with the dash N flag turns off its own buffering, so you see events as they arrive. First the request, then the first delta after the time to first token. Then more deltas. Finally a heartbeat comment and the done event that closes the answer.

---

<!-- layout: compare -->
# EventSource versus fetch streaming
## EventSource
- Built-in parser
- Auto-reconnect with `Last-Event-ID`
- GET only, cookies only
## fetch with streamed body
- POST bodies and custom headers
- Clean cancel with `AbortController`
- You write parser and reconnect

???
The browser's EventSource object parses the format and reconnects for you, but it only makes GET requests and cannot set an Authorization header. Most chat front ends use fetch with a streamed body instead. A hybrid is to POST a job, then open an EventSource on the job's event stream.

---

<!-- layout: bullets -->
# Hidden buffers break streaming
- Framework collecting the whole body
- Compression waiting for more bytes
- Reverse proxy buffering, for example nginx `X-Accel-Buffering`
- Idle timeouts during silent tool calls: send `: ping`

???
Streaming that works locally often fails in production because something in between buffers. Test with curl through the public URL. If every event shows up at the end, find the buffer. Send a heartbeat every ten to fifteen seconds so idle timeouts do not close the connection.

---

<!-- layout: section -->
# Cancellation
Stop showing, stop generating, stop paying.

???
When a user presses Stop, the browser side is easy. The server side is where most apps leak money.

---

<!-- layout: anim -->
# Stop travels backwards
```anim
{
  "type": "sequence",
  "title": "Cancelling a streamed answer",
  "participants": ["Browser", "Server", "Provider"],
  "messages": [
    { "from": "Browser", "to": "Server", "label": "POST /chat", "caption": "The browser opens a streamed request." },
    { "from": "Server", "to": "Provider", "label": "stream request", "caption": "The server opens a streamed provider call." },
    { "from": "Provider", "to": "Server", "label": "tokens", "caption": "Tokens flow back." },
    { "from": "Server", "to": "Browser", "label": "delta events", "caption": "The server relays each chunk." },
    { "from": "Browser", "to": "Server", "label": "abort", "caption": "The user presses Stop; the connection closes." },
    { "from": "Server", "to": "Provider", "label": "close upstream", "caption": "Cleanup closes the provider stream." }
  ]
}
```

???
The browser aborts the request with an AbortController. The server sees the disconnect, usually as a cancelled task or a failed write. Its cleanup must close the provider stream. If it does not, the provider keeps generating tokens that nobody reads.

---

<!-- layout: code -->
# Close upstream in finally
```python
async def relay(send, stream):
    try:
        async for tok in stream:
            await send(tok)
    except asyncio.CancelledError:
        log_outcome("stopped")
        raise                      # let cancellation finish
    finally:
        await stream.aclose()      # stop paying for unread tokens
```

???
The finally block runs on success, on errors and on cancellation. Re-raise the cancellation rather than swallowing it, as the Python docs recommend. Log stopped answers as their own outcome, because a rising stop rate is a quality signal.

---

<!-- layout: numbers -->
# What ignoring Stop costs (illustrative)
- **3 stopped answers/s** at peak
- **270 unread tokens** each
- **~70 million tokens/day** at constant peak
- **~$700/day** at a hypothetical $10 per million

???
In the worked example, fifteen percent of answers are stopped after eighty tokens. Without closing upstream, each still generates two hundred seventy tokens. At a constant peak that is about seventy million wasted tokens a day. The fix is one finally block.

---

<!-- layout: diagram -->
# Message states in the UI
```mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Streaming: first token
    Streaming --> Done: done event
    Streaming --> Stopped: Stop pressed
    Streaming --> Failed: error or drop
    Streaming --> Truncated: length limit
```
Each end state gets its own action.

???
A message is waiting, streaming, or in one of four end states. Done needs nothing. Stopped keeps the partial text. Failed keeps the text, marks it and offers Retry. Truncated offers Continue. Do not collapse them into one error message.

---

<!-- layout: bullets -->
# Render partial output calmly
- Re-render from the buffer once per animation frame
- Close open code fences while rendering partial Markdown
- Auto-scroll only if the reader is at the bottom
- Announce to screen readers per message, not per token
- Render as sanitised text, never raw HTML

???
The browser receives fragments that can end mid-word or mid-fence. Batch rendering to the frame rate. Respect a reader who scrolled up. And treat model output as untrusted text, which matters for the security lesson.

---

<!-- layout: statement -->
# Streaming changes which wait the user feels, not how long the answer takes
To cut total time, generate fewer tokens, use a faster model, or cache.

???
This is the one idea to keep. Streaming is a perception fix. If total time is the problem, look at output length, model choice and caching, which is the next lesson.

---

<!-- layout: quiz -->
# A user presses Stop. What must the server do?
- Nothing, the browser already closed the connection
- Finish generating so usage is billed correctly
- Close the provider stream and log the stop (correct)
- Send HTTP 204 to the browser

???
The browser closing the connection does not stop your server's provider call. The server must close it, usually in a finally block, and record the outcome. HTTP 204 is how a server tells EventSource not to reconnect, which is a different job.

---

<!-- layout: recap -->
# Recap
- Streaming cuts the wait to first words, not total time
- SSE: `data`, `event`, `id`, `retry`, blank line ends an event
- Own event schema with explicit `done` and `error`
- Close upstream on disconnect; re-raise cancellation
- Find hidden buffers; send heartbeats
- Separate stopped, failed and truncated states

???
That is streaming end to end: transport, server relay, cancellation and interface. Next we make the same features cheaper and more reliable with caching, rate limits and fallbacks.
