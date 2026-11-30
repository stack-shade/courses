---
title: "Calling a model API"
subtitle: "Module 1: How LLMs behave"
---

<!-- layout: title -->
# Calling a model API
Messages, streaming, errors and retries behind one small helper.

???
This lesson is about the plumbing that turns a model into a dependable feature. We build requests from messages, stream responses, handle errors and rate limits, and wrap it all in one helper the rest of the app calls.

---

<!-- layout: numbers -->
# One busy afternoon
- **14** places in the code call the provider
- **5%** of calls get HTTP 429, too many requests
- **10** instant retries in one loop make it worse
- **0** timeouts on one call site, so workers hang

???
These numbers are illustrative. Most call sites had no retry, so users saw errors. One retried instantly ten times, keeping the account over its limit. One had no timeout and stalled the app. None of this was about prompts. It was ordinary remote-API engineering.

---

<!-- layout: diagram -->
# One helper owns the call
```mermaid
flowchart LR
    F1[Feature A] --> H["complete()"]
    F2[Feature B] --> H
    H --> P[Provider]
    H --> R[Retries]
    H --> L[Logs]
```
Features pass messages; the helper does the rest.

???
A chat API is a stateless function over HTTPS. Messages go in; text, a stop reason and token counts come out. Put authentication, timeouts, retries, logging and parsing in one helper, and switching providers or adding a fallback becomes a one-file change.

---

<!-- layout: bullets -->
# Three roles
- `system`: your rules, task and output format
- `user`: the end user's input, or your code's
- `assistant`: earlier model replies, or written examples
- The server **remembers nothing**: resend the history

???
The system prompt sets up the task and is weighted heavily, but it is not a security boundary. Because the API is stateless, a chat is just a longer list each turn, which is why history eats the context window and costs tokens every time.

---

<!-- layout: code -->
# The request on the wire
```json
{
  "model": "your-model-id",
  "messages": [
    {"role": "system", "content": "You write short support replies."},
    {"role": "user", "content": "My parcel shows delivered but isn't here."}
  ],
  "max_tokens": 300,
  "temperature": 0.3
}
```

???
Stripped of provider details, a request is a JSON body sent with POST and an API key in a header. Many hosted APIs and local servers accept this shape. Field names differ elsewhere, and some APIs take the system prompt as a separate field.

---

<!-- layout: compare -->
# Two response shapes, same information
## Chat Completions style
- `choices[0].message.content`
- `finish_reason`
- `usage.prompt_tokens`, `completion_tokens`
## Messages style
- `content[0].text`
- `stop_reason`
- `usage.input_tokens`, `output_tokens`

???
Two widely used official APIs return the same three things with different names: the text, why generation stopped, and the token counts. Your helper translates whichever one you use into one small result object, so features never see the difference.

---

<!-- layout: section -->
# Streaming
First words in under a second.

???
A four-hundred-token reply at fifty tokens a second takes eight seconds. Streaming does not change the total, but it shows the first words almost at once.

---

<!-- layout: anim -->
# A streamed response
```anim
{
  "type": "terminal",
  "title": "A streamed chat response (simplified)",
  "frames": [
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" -d '{... \"stream\":true ...}'"], "caption": "Request with streaming on; -N stops curl buffering." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" -d '{... \"stream\":true ...}'", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}"], "caption": "The first event arrives as soon as the first token exists." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" -d '{... \"stream\":true ...}'", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}", "data: {\"choices\":[{\"delta\":{\"content\":\" there! How can I help?\"}}]}"], "caption": "Each event carries a small delta of new text." },
    { "lines": ["$ curl -sN \"$LLM_BASE_URL/chat/completions\" -d '{... \"stream\":true ...}'", "data: {\"choices\":[{\"delta\":{\"content\":\"Hello\"}}]}", "data: {\"choices\":[{\"delta\":{\"content\":\" there! How can I help?\"}}]}", "data: {\"choices\":[{\"delta\":{},\"finish_reason\":\"stop\"}]}", "data: [DONE]"], "caption": "Then the stop reason and an end marker. Output is simplified." }
  ]
}
```

???
This is server-sent events. The connection stays open and the server writes lines starting with data. Each carries only the new text, called a delta, and your code joins them. The last events carry the stop reason and an end marker, which varies by provider.

---

<!-- layout: bullets -->
# Streaming edge cases
- Errors can arrive **after** a 200 status
- Validate JSON and citations **after** the stream ends
- Close the connection when the user cancels
- Use an **idle timeout**, not only a total timeout

???
A stream can break halfway, so decide what to do with partial text. You cannot validate structured output until it is complete. Cancelling lets the server stop generating. And a long healthy reply can exceed a total timeout, so watch for silence between events instead.

---

<!-- layout: section -->
# Errors and rate limits
Retry what can succeed later, and nothing else.

???
Model APIs fail like other remote APIs, plus a few ways of their own. For every error, the first question is whether a retry can help.

---

<!-- layout: compare -->
# Retry or not?
## Retry with backoff
- **429** rate limit, honour `Retry-After`
- **500, 502, 503**, overloaded
- Timeouts and connection errors
## Do not retry
- **400** bad request or input too long
- **401, 403** key or permission
- Unknown model ID

???
Rate limits, server errors and network failures can succeed on a later try. Bad requests, auth failures and over-long inputs fail the same way every time, so retrying only wastes time. Fix the request, trim the input or alert someone.

---

<!-- layout: anim -->
# A rate-limited call, retried once
```anim
{
  "type": "sequence",
  "title": "A rate-limited call, retried once",
  "participants": ["Feature", "Helper", "Provider"],
  "messages": [
    { "from": "Feature", "to": "Helper", "label": "complete(messages)", "caption": "A feature asks for a completion." },
    { "from": "Helper", "to": "Provider", "label": "POST, attempt 1", "caption": "The helper sends it with a timeout." },
    { "from": "Provider", "to": "Helper", "label": "429, Retry-After: 2", "caption": "Over the token limit: wait 2 seconds." },
    { "from": "Helper", "to": "Helper", "label": "sleep 2 s", "caption": "The helper waits instead of retrying at once." },
    { "from": "Helper", "to": "Provider", "label": "POST, attempt 2", "caption": "The second attempt goes out." },
    { "from": "Provider", "to": "Helper", "label": "200, text + usage", "caption": "It succeeds." },
    { "from": "Helper", "to": "Feature", "label": "Completion", "caption": "The feature sees one clean result." }
  ]
}
```

???
The provider says the account is over its limit and to wait two seconds. The helper waits, tries again and succeeds. The feature never sees the retry, but the helper logs it, because a rising retry rate is your early warning.

---

<!-- layout: bullets -->
# Retry rules
- Wait with **full jitter**: random(0, min(cap, base × 2^n))
- Cap at **2 to 3 attempts** for user-facing calls
- Retry at **one layer** only; attempts multiply
- Set a **timeout** on every call
- Fall back when attempts or time run out

???
Jitter stops many clients retrying in lockstep. Caps and a deadline keep a bad minute from becoming a bad hour. If the client, SDK and helper each retry three times, one call can become twenty-seven. And without a timeout, a stuck connection holds a worker forever.

---

<!-- layout: code -->
# The helper's core
```python
def complete(messages, *, model, max_tokens=512, temperature=0.0,
             transport=http_transport, max_attempts=3) -> Completion:
    body = {"model": model, "messages": messages,
            "max_tokens": max_tokens, "temperature": temperature}
    for attempt in range(max_attempts):
        try:
            return parse(transport(body))   # text, tokens, stop reason
        except RetryableError as e:
            if attempt == max_attempts - 1:
                raise
            ceiling = min(8.0, 0.5 * 2 ** attempt)
            time.sleep(e.retry_after or random.uniform(0, ceiling))
```

???
This is a condensed version of the helper in the article, where parsing is written out in full. The transport is a parameter, so tests pass a fake one that returns fixed responses or raises a rate-limit error. That makes retry logic testable offline, with no cost.

---

<!-- layout: numbers -->
# Worked example: which limit binds?
- **3,400 tokens** per request, input plus max output
- **200,000 TPM** allows about **58** requests a minute
- **80** requests a minute at peak, so 429s
- **2,500 tokens** after trimming: exactly **80** a minute

???
The request limit was five hundred a minute, but the token limit binds first at about fifty-eight. Trimming history and lowering max tokens brings each request to two thousand five hundred tokens, enough for eighty a minute with no headroom. So the team also smooths traffic with a client-side limiter and asks for a higher limit.

---

<!-- layout: quiz -->
# Which error should your helper retry?
- 401 Unauthorized
- 400 input longer than the context window
- 429 Too Many Requests with Retry-After: 3 (correct)
- 404 unknown model ID

???
Only the rate limit can succeed on a later try, after waiting the three seconds the server asked for. The others fail identically every time: fix the key, trim the input or correct the model ID.

---

<!-- layout: recap -->
# Recap
- A chat API is **stateless**: resend what the model needs
- `system`, `user`, `assistant` roles; keys stay on the server
- **Stream** for people; validate after the stream ends
- Retry 429, 5xx, timeouts with **jittered backoff** and a cap
- Requests and **tokens per minute**: the tighter one binds
- One helper with an injectable transport

???
That is the plumbing. Next lesson we put numbers on it: what each call costs, where the latency comes from, and how caching, batching and smaller models cut both.
