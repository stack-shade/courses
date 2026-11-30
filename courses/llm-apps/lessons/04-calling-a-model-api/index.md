---
title: "Calling a model API"
slug: "04-calling-a-model-api"
number: 4
module: "foundations"
summary: "Messages and roles, system prompts, streaming, errors, rate limits and safe retries, all wrapped behind one small, testable helper."
objectives:
  - "Build a request with system, user and assistant messages"
  - "Handle streaming responses, errors and rate limits"
  - "Wrap a provider behind a small, testable interface"
prerequisites: ["01-what-an-llm-app-is", "03-how-generation-works"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "OpenAI API reference"
    url: "https://developers.openai.com/api/reference/overview"
  - title: "Anthropic Messages API reference"
    url: "https://platform.claude.com/docs/en/api/messages"
  - title: "HTML Living Standard: Server-sent events"
    url: "https://html.spec.whatwg.org/multipage/server-sent-events.html"
  - title: "RFC 6585: Additional HTTP Status Codes (429 Too Many Requests)"
    url: "https://www.rfc-editor.org/rfc/rfc6585"
  - title: "RFC 9110: HTTP Semantics (Retry-After)"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "Exponential Backoff And Jitter (AWS Architecture Blog)"
    url: "https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/"
---

## Why this matters

A team's first LLM feature grew fast. Six months later, model calls live in 14 places in the codebase, each written a little differently. Then a busy afternoon arrives. The numbers here are illustrative.

- The provider starts returning HTTP 429, "too many requests", on about 5% of calls. Eleven of the 14 call sites have no retry, so users see an error page.
- One call site retries immediately in a loop, up to 10 times with no wait. During the busy hour it sends many extra requests at exactly the moment the account is over its limit, which keeps it over the limit.
- One call site has no timeout. A few requests hang for minutes, holding web-server workers, until the app itself stops responding.
- Nobody can say what the afternoon cost, because only some call sites logged token usage.

None of this is about prompts or model quality. It is ordinary remote-API engineering, and it is the difference between a demo and a feature people can rely on. This lesson covers the shape of a model API request, streaming, errors and rate limits, and how to put all of it behind one small function that the rest of your app calls.

## Mental model

A chat model API is a **stateless remote function over HTTPS**. You send a list of messages and some settings. You get back one new message, the reason generation stopped, and how many tokens were used. The server keeps nothing between calls, so each request must carry everything the model needs.

```mermaid
flowchart LR
    F1[Feature A] --> H["complete() helper"]
    F2[Feature B] --> H
    F3[Feature C] --> H
    H --> T["HTTP: auth, timeout"]
    T --> P["Provider or local server"]
    H --> R["Retries with backoff"]
    H --> L["Logs: tokens, latency"]
```

Notice that features never talk to the provider directly. One helper owns authentication, timeouts, retries, logging and response parsing. Features hand it messages and get back a small result object. If you switch providers, add a fallback model or need to count tokens per feature, you change one file.

## Messages, roles and the request shape

### Roles

Chat APIs take a list of **messages**, each with a **role** and some content. Three roles appear in almost every API:

| Role | Who writes it | Typical content |
|---|---|---|
| `system` | You, the developer | Behaviour, rules, output format, background facts |
| `user` | The end user, or your code on their behalf | The question, the document to process |
| `assistant` | The model, in earlier turns | Previous replies, sent back as history |

The **system prompt** sets up the task for the whole conversation. Models are trained to give it more weight than user messages, but it is not a security boundary: user content can still override it (lesson 23). Some APIs take the system prompt as a separate top-level field instead of a message, and some newer APIs add other roles. The idea is the same.

Because the API is stateless, a multi-turn chat is just a longer list. Turn three sends the system message, the first user message, the first assistant reply, the second user message, the second reply and the new user message. That is why history uses up the context window (lesson 02) and why you pay for it again on every turn.

```mermaid
sequenceDiagram
    participant A as App
    participant M as Model API
    A->>M: system, user 1
    M-->>A: assistant 1
    A->>M: system, user 1, assistant 1, user 2
    M-->>A: assistant 2
    A->>M: system, user 1 to 3, assistant 1 and 2
    M-->>A: assistant 3
```

Notice that each request is longer than the last. The app, not the API, holds the conversation and decides how much of it to resend.

You can also write `assistant` messages yourself. A pair of made-up user and assistant turns placed before the real question works as an example of the format you want. This is called a **few-shot** example, and lesson 06 covers it in depth.

### What goes over the wire

Stripped of provider details, a request is a JSON body sent with `POST` over HTTPS, with an API key in a header. Many hosted providers and local model servers accept a body shaped like this:

```json
{
  "model": "your-model-id",
  "messages": [
    {"role": "system", "content": "You write short, polite replies for a support team."},
    {"role": "user", "content": "My parcel shows delivered but I did not get it."}
  ],
  "max_tokens": 300,
  "temperature": 0.3
}
```

And the response, again simplified, looks like this:

```json
{
  "choices": [
    {
      "message": {"role": "assistant", "content": "I'm sorry your parcel hasn't arrived..."},
      "finish_reason": "stop"
    }
  ],
  "usage": {"prompt_tokens": 41, "completion_tokens": 58}
}
```

Field names differ between providers. One family calls the stop reason `finish_reason` and the counts `prompt_tokens` and `completion_tokens`. Another returns a list of content blocks with a `stop_reason`, `input_tokens` and `output_tokens`. Every provider returns the same three things you need: the text, why it stopped and the token counts.

Here is the same call with two widely used official Python SDKs. Both need the SDK installed and an API key in an environment variable. Use the model ID from your provider's documentation.

```python
import os

# OpenAI Python SDK, Chat Completions (docs: developers.openai.com/api/docs)
from openai import OpenAI
client = OpenAI()                                   # reads OPENAI_API_KEY
resp = client.chat.completions.create(
    model=os.environ["MODEL_ID"],
    messages=[{"role": "system", "content": "Be brief."},
              {"role": "user", "content": "What is a token?"}],
    max_completion_tokens=200,                      # replaces the older max_tokens
)
print(resp.choices[0].message.content, resp.choices[0].finish_reason,
      resp.usage.prompt_tokens, resp.usage.completion_tokens)

# Anthropic Python SDK, Messages API (docs: platform.claude.com/docs)
import anthropic
client = anthropic.Anthropic()                      # reads ANTHROPIC_API_KEY
resp = client.messages.create(
    model=os.environ["MODEL_ID"],
    system="Be brief.",                             # system prompt is a separate field
    messages=[{"role": "user", "content": "What is a token?"}],
    max_tokens=200,
)
print(resp.content[0].text, resp.stop_reason,
      resp.usage.input_tokens, resp.usage.output_tokens)
```

> [!WARNING]
> Keep API keys on your server. A key shipped in a browser or mobile app can be copied and used to run up your bill. The client talks to your backend, and your backend talks to the model.

## Streaming responses

A 400-token reply generated at an illustrative 50 tokens per second takes 8 seconds. Without streaming, the user stares at a spinner for 8 seconds and then sees everything at once. With **streaming**, the server sends each piece of text as soon as it is generated, so the first words appear after well under a second and the rest flows in at reading speed. Total time is the same; perceived wait is much shorter.

Most hosted APIs stream with **server-sent events (SSE)**, a simple format defined in the HTML standard: the response stays open, and the server writes lines that start with `data: `, each followed by a blank line. You ask for it with a flag such as `"stream": true`. Here is a stream seen from the command line, simplified:

```anim
{
  "type": "terminal",
  "title": "A streamed chat response (simplified)",
  "frames": [
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" \\", "    -H \"Authorization: Bearer $LLM_API_KEY\" -H \"Content-Type: application/json\" \\", "    -d '{\"model\":\"my-model\",\"stream\":true,\"messages\":[{\"role\":\"user\",\"content\":\"Hi\"}]}'"], "caption": "Send the request with streaming turned on; -N stops curl buffering output." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" ...", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}"], "caption": "The first event arrives as soon as the first token exists." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" ...", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}", "data: {\"choices\":[{\"delta\":{\"content\":\" there! How can I help?\"}}]}"], "caption": "Each later event carries a small delta of new text." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" ...", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}", "data: {\"choices\":[{\"delta\":{\"content\":\" there! How can I help?\"}}]}", "data: {\"choices\":[{\"delta\":{},\"finish_reason\":\"stop\"}]}", "data: [DONE]"], "caption": "The last events carry the stop reason and an end marker. Real events have more fields." }
  ]
}
```

Notice that each event carries only the new text, called a **delta**. Your code concatenates deltas to build the full reply. The end marker and the exact event names vary by provider: one family ends with `data: [DONE]`, another sends named events such as a message-stop event. Usage counts usually arrive at the end, sometimes only if you ask for them.

A small parser for the event shape above:

```python
import json
from typing import Iterable, Iterator

def stream_text(lines: Iterable[str]) -> Iterator[str]:
    """Yield text pieces from server-sent event lines (OpenAI-compatible shape)."""
    for line in lines:
        if not line.startswith("data: "):
            continue                       # skip blank lines, comments, other fields
        payload = line[len("data: "):]
        if payload == "[DONE]":
            return
        delta = json.loads(payload)["choices"][0]["delta"]
        if delta.get("content"):
            yield delta["content"]

raw = [
    'data: {"choices":[{"delta":{"role":"assistant"}}]}', "",
    'data: {"choices":[{"delta":{"content":"Your refund"}}]}', "",
    'data: {"choices":[{"delta":{"content":" is on its way."}}]}', "",
    "data: [DONE]",
]
print("".join(stream_text(raw)))   # Your refund is on its way.
```

Streaming brings its own edge cases:

- **Errors can arrive mid-stream.** The HTTP status was 200, then the stream breaks or sends an error event. Decide whether to show the partial text, retry, or both.
- **Validate at the end.** You cannot validate JSON or check citations until the stream is complete. Show partial text as "in progress" and check it before acting on it.
- **Cancellation saves money.** If the user closes the page, close the connection so the server can stop generating. Whether you are billed for tokens generated before the cancel depends on the provider.
- **Use an idle timeout.** A total timeout of 30 seconds may kill a healthy long reply. Instead, fail if no event arrives for, say, 10 seconds.

Lesson 21 covers streaming from your server to a browser.

## Errors, rate limits and retries

Model APIs fail in the same ways as other remote APIs, plus a few of their own. The first question for every error is whether retrying can help.

| Error | Typical signal | Retry? | What to do |
|---|---|---|---|
| Bad request, invalid parameter | 400 | No | Fix the request; log it |
| Input too long for the context window | 400 with a message about length | No | Trim or chunk (lesson 02) |
| Authentication or permission | 401, 403 | No | Check the key; alert |
| Unknown model ID | 404 or 400 | No | Fix the configuration |
| Rate limit exceeded | 429, often with `Retry-After` | Yes, after a wait | Back off; smooth traffic |
| Server error or overloaded | 500, 502, 503 and some provider-specific codes | Yes, with backoff | Retry a few times, then fall back |
| Connection error, timeout | No response | Usually yes | Retry with backoff |
| Content refused by a safety filter | A normal response with a refusal, or a specific error | No | Handle as an outcome, not a fault |

### Rate limits

Providers limit how much one account can send, usually as several limits at once: **requests per minute (RPM)** and **tokens per minute (TPM)**, sometimes split into input and output tokens, and sometimes daily caps. Whichever limit you hit first is the one that matters. Some providers count your maximum output tokens setting against the token limit when the request arrives, so an oversized `max_tokens` can use up quota you never actually spend. Check your provider's rate-limit page, and read the remaining-quota headers many providers return on every response.

When you exceed a limit, the API returns **429 Too Many Requests**, defined in RFC 6585. The response may include a `Retry-After` header, defined in RFC 9110, that says how many seconds to wait.

### Retrying safely

A model call has no side effects on your systems, so a retry will not double-charge a customer. It still costs tokens, and a retry storm makes a rate-limit problem worse. Follow these rules:

1. Retry only errors that can succeed later: 429, 5xx, timeouts and connection failures.
2. Wait before each retry. Use exponential backoff with **full jitter**: a random wait between 0 and `min(cap, base × 2^attempt)`. If the server sent `Retry-After`, wait that long instead.
3. Cap attempts, typically 2 or 3 in total for a user-facing call, and respect the user's overall deadline.
4. Retry at one layer only. If your HTTP client, SDK and helper each retry 3 times, a single call can become 27 attempts.
5. Set a timeout on every call. Without one, a stuck connection holds a worker indefinitely.

```mermaid
flowchart TD
    E[Error] --> R{"429, 5xx or timeout?"}
    R -->|no| N["Do not retry: fix or report"]
    R -->|yes| A{"Attempts left and deadline ok?"}
    A -->|no| F["Fallback or error to user"]
    A -->|yes| W["Wait: Retry-After or jittered backoff"]
    W --> T[Try again]
```

Notice that a retryable error still ends in a fallback when attempts or time run out. A fallback can be a smaller model, a cached answer or a clear message to the user.

Here is a retry against a rate limit as a sequence of messages:

```anim
{
  "type": "sequence",
  "title": "A rate-limited call, retried once",
  "participants": ["Feature", "Helper", "Provider"],
  "messages": [
    { "from": "Feature", "to": "Helper", "label": "complete(messages)", "caption": "A feature asks the helper for a completion." },
    { "from": "Helper", "to": "Provider", "label": "POST, attempt 1", "caption": "The helper sends the request with a timeout." },
    { "from": "Provider", "to": "Helper", "label": "429, Retry-After: 2", "caption": "The account is over its token limit; wait 2 seconds." },
    { "from": "Helper", "to": "Helper", "label": "sleep 2 s", "caption": "The helper waits as told instead of retrying at once." },
    { "from": "Helper", "to": "Provider", "label": "POST, attempt 2", "caption": "The second attempt is sent after the wait." },
    { "from": "Provider", "to": "Helper", "label": "200, text + usage", "caption": "This time the call succeeds." },
    { "from": "Helper", "to": "Feature", "label": "Completion", "caption": "The feature sees one clean result; the retry stays hidden." }
  ]
}
```

Notice that the feature does not know a retry happened. The helper should still log it, because a rising retry rate is the early warning that you are near your limits.

## A small, testable interface

Put all of the above in one function. The feature code passes messages and a few options. The helper returns a small result object with text, token counts and stop reason. The actual HTTP call is a separate **transport** function, so tests can pass in a fake one with no network and no cost.

The version below uses only the Python standard library and talks to an **OpenAI-compatible** chat endpoint, a shape that many hosted providers and local servers support. For another provider, you would change the transport and the parsing, not the features.

```python
import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    stop_reason: str            # "stop", "length", ...

class RetryableError(Exception):
    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.retry_after = retry_after

class PermanentError(Exception):
    pass

Transport = Callable[[dict], dict]   # request body in, response body out

def http_transport(body: dict) -> dict:
    """POST to an OpenAI-compatible chat endpoint (many hosted and local servers offer one)."""
    req = urllib.request.Request(
        os.environ["LLM_BASE_URL"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LLM_API_KEY"],
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code >= 500:
            ra = e.headers.get("Retry-After")
            raise RetryableError(f"HTTP {e.code}", float(ra) if ra and ra.isdigit() else None)
        raise PermanentError(f"HTTP {e.code}: {e.read()[:200]!r}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise RetryableError(str(e))

def complete(messages: list[dict], *, model: str, max_tokens: int = 512,
             temperature: float = 0.0, transport: Transport = http_transport,
             max_attempts: int = 3) -> Completion:
    body = {"model": model, "messages": messages,
            "max_tokens": max_tokens, "temperature": temperature}
    for attempt in range(max_attempts):
        try:
            data = transport(body)
            choice = data["choices"][0]
            return Completion(
                text=choice["message"]["content"],
                input_tokens=data["usage"]["prompt_tokens"],
                output_tokens=data["usage"]["completion_tokens"],
                stop_reason=choice["finish_reason"],
            )
        except RetryableError as e:
            if attempt == max_attempts - 1:
                raise
            ceiling = min(8.0, 0.5 * 2 ** attempt)          # seconds
            time.sleep(e.retry_after or random.uniform(0, ceiling))
    raise AssertionError("unreachable")
```

And a test that runs offline. The fake transport fails once with a rate limit, then succeeds:

```python
from llm import complete, RetryableError   # the module above, saved as llm.py

calls = []
def fake_transport(body: dict) -> dict:
    calls.append(body)
    if len(calls) == 1:
        raise RetryableError("HTTP 429", retry_after=0.01)
    return {"choices": [{"message": {"role": "assistant", "content": "billing"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 1}}

out = complete([{"role": "user", "content": "Classify: I was charged twice"}],
               model="test-model", transport=fake_transport)
print(out)          # Completion(text='billing', input_tokens=42, output_tokens=1, stop_reason='stop')
print(len(calls))   # 2: one rate-limited attempt, one success
```

A production helper adds a few things you can bolt on in the same place: a log line per call (feature name, model, tokens, latency, attempts, stop reason), a per-request deadline, a streaming variant, and a fallback model. Because it is one function, each addition reaches every feature at once.

## Worked example

A support team adds AI-drafted replies. Assumptions, all illustrative:

- Each request: 3,000 input tokens (instructions, ticket, short history) and up to 400 output tokens.
- Account limits: 500 requests per minute and 200,000 tokens per minute, counting input plus requested output.
- Peak traffic: 80 draft requests per minute.
- Output speed about 50 tokens per second, and about 1 second before the first token.

**Step 1: find the binding limit.** Each request counts 3,000 + 400 = 3,400 tokens against TPM. 200,000 / 3,400 ≈ 58 requests per minute. RPM allows 500. So tokens per minute is the binding limit, at about 58 requests per minute, below the peak of 80.

**Step 2: predict the failure.** At 80 requests per minute, about 22 per minute exceed the limit and get a 429. Without backoff, immediate retries add more requests in the same minute and the problem gets worse.

**Step 3: reduce tokens per request.** The history sent with each ticket is trimmed from 1,200 to 400 tokens, so input becomes 2,200 tokens. Logs show 95% of good drafts are under 250 tokens, so `max_tokens` drops from 400 to 300. Now each request counts 2,500 tokens: 200,000 / 2,500 = 80 requests per minute. That just meets peak, with no headroom.

**Step 4: smooth and back off.** Drafts are not urgent to the millisecond, so the helper uses a small client-side limiter that releases at most 75 requests per minute and queues the rest for a few seconds. Real 429s are retried using `Retry-After` or full jitter, at most 3 attempts. The team also asks the provider for a higher limit, which is often possible but not instant.

**Step 5: set timeouts.** A 300-token draft takes about 1 + 300 / 50 = 7 seconds. The drafts are streamed to the agent's screen, so the helper uses a 10-second idle timeout between events and a 30-second overall deadline. Without streaming, a 30-second total timeout would be the main guard.

**Step 6: handle every outcome.** A length stop shows the draft with a "may be incomplete" note. A permanent error or exhausted retries shows "Draft unavailable, write manually", and the agent carries on. Every call logs tokens, latency and attempts, so next month's cost (lesson 05) and rate-limit headroom come from data.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Call the SDK directly from features | Quick to start | Scattered settings, retries and logging; hard to switch | One prototype, one call site |
| One in-house `complete()` helper | One place for retries, logs, fallbacks, tests | A little code to own | Any real app |
| A shared gateway service | Central keys, quotas and logs across teams | Another service to run; extra hop | Many teams or apps (case study 12) |
| Non-streaming calls | Simple; validate before showing | Long wait before anything appears | Background jobs, short outputs |
| Streaming calls | Fast first words | Mid-stream errors; validate after the end | Interactive text for people |
| Aggressive retries | Fewer visible errors on brief faults | More load and cost; storms under rate limits | Never; cap attempts and back off |

Failure modes to plan for:

- **Retry storms.** Several layers retrying, or retries without waits, multiply load at your limit. Retry at one layer with backoff and jitter.
- **Hung calls.** No timeout means a stuck connection holds a worker. Set connect and read timeouts, and an idle timeout for streams.
- **Silent truncation.** A length stop is treated as a full answer. Check the stop reason in the helper.
- **Leaked keys.** A key in client code or a log gets copied. Keep keys in server-side secrets, and redact them from logs.
- **Provider drift.** A field is renamed or a default changes in a new SDK version. Pin SDK versions and keep the parsing in one place with tests.

## Common mistakes

- **Calling the provider from many places:** retries, timeouts and logging end up inconsistent. Route every call through one helper.
- **No timeout:** one slow response ties up a worker and can stall the app. Set a timeout on every call, and an idle timeout on streams.
- **Retrying everything immediately:** 400-level errors fail again, and instant retries on 429 keep you over the limit. Retry only 429, 5xx and network errors, with jittered backoff and a cap.
- **Ignoring token usage in responses:** you cannot explain your bill or spot a runaway prompt. Log input and output tokens for every call, by feature.
- **Putting the API key in the frontend:** anyone can copy it and spend your quota. Call the model from your backend only.
- **Assuming the server remembers the conversation:** the model sees only what you send. Send the history you want it to use, within your token budget.

## In an interview

This shows up as "How would you call an LLM from our backend reliably?" or as a follow-up in any LLM design question: "What happens when the provider rate-limits you?"

A strong answer describes a stateless request of system, user and assistant messages; one wrapper that owns auth, timeouts, retries with backoff and jitter, logging and parsing; streaming for interactive text with validation after the stream ends; rate limits in both requests and tokens per minute, with client-side smoothing; and a fallback when retries run out.

Likely follow-ups:

- **"Which errors do you retry?"** Rate limits, server errors and network failures, with jittered backoff and a cap. Not bad requests, auth failures or over-long inputs, which fail the same way every time.
- **"How do you test code that calls a model?"** Inject the transport. Unit tests use a fake transport that returns fixed responses or errors; quality is measured separately with evals.
- **"Why stream if the total time is the same?"** Users see the first words in about a second instead of waiting for the whole reply, which feels much faster and lets them stop a reply early.

## Practice

1. Your limits are 1,000 requests per minute and 400,000 tokens per minute. Each request has 6,000 input tokens and you set `max_tokens` to 2,000. Assume the token limit counts input plus requested output. What is the maximum request rate, and what simple change raises it if real outputs are rarely over 500 tokens?

> [!TIP]
> **Answer:** Each request counts 8,000 tokens, so 400,000 / 8,000 = 50 requests per minute, far below the request limit. Lowering `max_tokens` to about 600 gives 6,600 tokens per request and about 60 requests per minute. Trimming the input helps more: at 3,000 input tokens and 600 output, it is about 111 per minute.

2. Your HTTP client retries 3 times, the SDK retries 2 more on top, and your helper wraps it all in 3 attempts. In the worst case, how many requests reach the provider for one feature call? What would you change?

> [!TIP]
> **Answer:** Attempts multiply. If the client makes up to 4 attempts (1 plus 3 retries), the SDK 3 (1 plus 2) and the helper 3, that is 4 × 3 × 3 = 36 requests. Turn off retries in the lower layers and keep them in the helper only, with 2 or 3 attempts in total.

3. A streamed reply breaks after 120 tokens with a network error. The user can already see those tokens. List two reasonable ways to handle it.

> [!TIP]
> **Answer:** (a) Keep the partial text visible, mark it as interrupted, and offer a "continue" or "retry" button. (b) Retry the whole request automatically once, replacing the partial text when the new stream starts, and fall back to an error message if that also fails. Either way, log the failure and do not treat the partial text as a validated answer.

## Recap

- A chat API is a stateless function: messages in; text, stop reason and token usage out.
- Roles: `system` sets the task, `user` brings input, `assistant` carries earlier replies or examples.
- Streaming with server-sent events shows the first words quickly; validate only after the stream ends.
- Retry only rate limits, server errors and network failures, with jittered backoff, a cap and a deadline.
- Rate limits apply to requests and tokens per minute; the tighter one binds.
- Keep API keys on the server, and set a timeout on every call.
- Wrap the provider in one small helper with an injectable transport, so features stay simple and tests run offline.

## Further reading

- [OpenAI API reference](https://developers.openai.com/api/reference/overview): request and response fields, streaming events and error codes for one widely used API.
- [Anthropic Messages API reference](https://platform.claude.com/docs/en/api/messages): a second widely used shape, with the system prompt as its own field and content blocks in responses.
- [Server-sent events (HTML Living Standard)](https://html.spec.whatwg.org/multipage/server-sent-events.html): the format most streaming model APIs use.
- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585) and [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110): the definitions of 429 Too Many Requests and the Retry-After header.
- [Exponential Backoff And Jitter (AWS Architecture Blog)](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/): why full jitter spreads retries and reduces total work.
