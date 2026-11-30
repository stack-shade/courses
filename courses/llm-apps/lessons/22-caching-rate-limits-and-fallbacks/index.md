---
title: "Caching, rate limits and fallbacks"
slug: "22-caching-rate-limits-and-fallbacks"
number: 22
module: "production"
summary: "Prompt caching, exact and semantic response caches, token-based rate limits, retries and model fallbacks behind a gateway."
objectives:
  - "Choose between prompt, exact and semantic caching, and know when not to cache"
  - "Enforce token-based rate limits and budgets with a token bucket"
  - "Fail over between models without breaking behaviour"
prerequisites: ["05-cost-and-latency", "11-embeddings-and-similarity"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Prompt caching (OpenAI API docs)"
    url: "https://developers.openai.com/api/docs/guides/prompt-caching"
  - title: "Prompt caching (Anthropic docs)"
    url: "https://platform.claude.com/docs/en/build-with-claude/prompt-caching"
  - title: "Rate limits (OpenAI API docs)"
    url: "https://developers.openai.com/api/docs/guides/rate-limits"
  - title: "RFC 6585: Additional HTTP Status Codes (429 Too Many Requests)"
    url: "https://www.rfc-editor.org/rfc/rfc6585"
  - title: "RFC 9110: HTTP Semantics (Retry-After)"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "Exponential Backoff And Jitter (AWS Architecture Blog)"
    url: "https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/"
---

## Why this matters

A support assistant answers 200,000 questions a day. Every request sends the same 8,000-token system prompt and help-centre extract, plus a 500-token user message, and gets back about 300 tokens. At hypothetical prices of $3 per million input tokens and $15 per million output tokens, that is:

- Input: 8,500 × 200,000 = 1.7 billion tokens, so $5,100 per day.
- Output: 300 × 200,000 = 60 million tokens, so $900 per day.

That is $6,000 a day, and $4,800 of it, 80%, pays to send the same 8,000 tokens over and over.

Then launch day arrives. Traffic triples, and the provider returns HTTP 429 (too many requests). Your code retries at once, so the 429s multiply. One user's script sends 4,000 requests in ten minutes and eats your quota. When the provider has a partial outage, the feature goes dark, because only one model can answer.

This lesson fixes all four problems with caches, token-based limits, disciplined retries and fallbacks, usually placed together in one service called a gateway.

## Mental model

Think of every model call as an expensive trip to a far-away warehouse. You want to avoid the trip when you can (response cache), make the trip cheaper when you must go (prompt cache), control how many trips each customer can order (rate limits and budgets), and have a second warehouse ready when the first one is closed (fallback).

```mermaid
flowchart LR
    U[User request] --> RC{"Response cache hit?"}
    RC -->|yes| A[Return stored answer]
    RC -->|no| L{"Within user budget?"}
    L -->|no| R["429 with Retry-After"]
    L -->|yes| P["Primary model (prompt cache)"]
    P -->|"ok"| S[Store and return]
    P -->|"429, 5xx, timeout"| F[Fallback model]
    F --> S
```

Notice the order. The cheapest checks run first: a cache lookup takes milliseconds and costs no tokens. The limiter runs before you spend money. The prompt cache lives inside the provider, so it cheapens every trip that does reach a model. The fallback runs last, and only on failures a different model can fix.

## Three kinds of cache

"Caching" means three different things in LLM apps. They save different costs and carry different risks.

| Cache | What it stores | Key | Saves | Main risk |
|---|---|---|---|---|
| Provider prompt cache | Model's processed state for a prompt prefix | Exact token prefix | Input cost and time to first token | Almost none; misses if the prefix changes |
| Exact response cache | Final answer text | Hash of the full normalised request | The whole call | Stale answers; leaking one user's answer to another |
| Semantic response cache | Final answer text | Embedding of the question, matched by similarity | The whole call for paraphrases | False hits: a similar question with a different meaning |

### Provider prompt caching

A model computes internal state for every prompt token. If the first 8,000 tokens are identical on every request, so is that work. Many providers keep the state briefly and reuse it when the next request starts with the same prefix. Details differ by provider, so read the docs. The general shape is:

- **Exact prefix match.** Reuse only works for the longest identical run of tokens from the very start of the prompt. One changed character early on breaks everything after it.
- **Cheaper, faster input.** Cached input tokens are billed at a discount and the model skips recomputing them, which cuts time to first token on long prompts. Some providers also charge a premium to write the cache the first time.
- **Short lifetime.** Cached prefixes typically live for minutes, unless the provider offers a longer option, and are usually refreshed when reused. A feature with steady traffic keeps its prefix warm. One that gets a request every hour mostly misses.
- **Minimum length.** Very short prompts are not cached. Providers set a minimum prefix length, often around a thousand tokens.
- **Automatic or marked.** Some providers cache eligible prefixes automatically. Others ask you to mark where the cacheable part ends.

The rule that follows is simple: **put static content first and variable content last.**

```mermaid
flowchart LR
    T["Tool definitions (static)"] --> SP["System prompt (static)"]
    SP --> D["Reference docs (changes daily)"]
    D --> H["Conversation history (grows)"]
    H --> Q["New user message (always new)"]
```

Notice that each block changes more often than the one before it. A cache hit can cover everything up to the first block that differs. If you put a timestamp, a request ID or the user's name at the top of the system prompt, every request has a unique prefix and nothing is ever cached. Move those values to the end, after the static blocks.

Multi-turn chat benefits too: earlier turns are an unchanged prefix, so each new turn can hit the cache for most of the history.

Prompt caching has almost no correctness risk, because the model still sees the full prompt. Turn it on first.

### Exact response caching

An exact response cache skips the model entirely. You store the final answer under a key, and when the same request arrives again, you return the stored answer.

The key must include **everything that can change the answer**:

- the model identifier,
- the prompt template version,
- sampling parameters such as temperature and maximum output tokens,
- the messages, after normalising whitespace,
- any retrieved context or tool results that went into the prompt.

```python
import hashlib
import json


def cache_key(model: str, prompt_version: str, params: dict,
              messages: list[dict]) -> str:
    """Hash everything that can change the answer."""
    norm = [{"role": m["role"], "content": " ".join(m["content"].split())}
            for m in messages]
    blob = json.dumps({"model": model, "prompt": prompt_version,
                       "params": params, "messages": norm},
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


k1 = cache_key("small-model", "faq-v3", {"temperature": 0, "max_tokens": 300},
               [{"role": "user", "content": "What is  your refund window?"}])
k2 = cache_key("small-model", "faq-v3", {"max_tokens": 300, "temperature": 0},
               [{"role": "user", "content": "What is your refund window? "}])
print(k1 == k2)  # True: whitespace and key order do not matter
```

`sort_keys=True` makes the hash ignore dictionary order. The prompt version in the key retires old answers when the prompt changes.

Exact caching works when users send literally the same request: suggested-question buttons, repeated classifications, summaries of one public document. Free-typed chat rarely repeats exactly.

The bars below compare latency on a long-prompt request. The numbers are illustrative, not measurements.

```anim
{
  "type": "bars",
  "title": "Time to first token: miss versus hit (illustrative)",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "No cache", "value": 1200 }], "caption": "A full miss: the model processes all 8,500 input tokens first." },
    { "bars": [{ "label": "No cache", "value": 1200 }, { "label": "Prompt cache hit", "value": 500 }], "highlight": ["Prompt cache hit"], "caption": "A prompt cache hit skips the 8,000-token prefix. The model still generates." },
    { "bars": [{ "label": "No cache", "value": 1200 }, { "label": "Prompt cache hit", "value": 500 }, { "label": "Response cache hit", "value": 15 }], "highlight": ["Response cache hit"], "caption": "A response cache hit skips the model entirely: one key-value lookup." }
  ],
  "caption": "Illustrative numbers. Measure your own."
}
```

Notice that a prompt cache hit still pays for generation, while a response cache hit costs one key-value read.

### Semantic caching and false hits

A semantic cache tries to catch paraphrases. It embeds the incoming question, searches stored questions for the nearest one, and returns that stored answer if the cosine similarity is above a threshold such as 0.92.

The trouble is that embeddings capture topic more than exact meaning. Negation and small qualifiers barely move a vector. Consider:

- "How do I cancel my order?"
- "How do I make sure my order is not cancelled?"

These share almost every word and the same topic, so they can score very close. A semantic cache that returns the cancellation steps for the second question gives the user the opposite of what they asked for. The same happens with "refund window for EU customers" against "refund window for US customers", or "reset my password" against "reset my partner's password".

That is a **false hit**: the cache returns a confident, wrong answer, and nothing in the system notices. A miss only costs money. A false hit costs trust.

```mermaid
flowchart TD
    Q[New question] --> E[Embed]
    E --> N[Nearest stored question]
    N --> T{"Similarity over threshold?"}
    T -->|no| M[Call the model]
    T -->|yes| G{"Same intent and entities?"}
    G -->|no| M
    G -->|yes| H[Return stored answer]
```

Notice the second check. A higher threshold alone cannot see a flipped negation. Add a cheap verification: compare extracted entities (order ID, region), or ask a small, fast model whether the two questions have the same answer. Then build an eval set of near-duplicate pairs and measure the false-hit rate at your threshold.

### When not to cache responses

- **Personalised answers.** "What is my balance?" depends on who asks. If the user ID is not in the key, one user sees another user's data. If it is in the key, the hit rate is near zero. Do not response-cache these at all.
- **Sampling for variety.** At temperature above zero, users may expect different drafts. Caching returns the same draft every time.
- **Side effects.** If the request triggers tool calls that send email or change records, replaying a cached answer skips the action. Cache tool results only when the tool is a pure read.
- **Fast-changing facts.** Stock levels and order status go stale in minutes.

## Rate limits measured in tokens

### Provider limits

Providers limit each account or project on several axes, commonly requests per minute (RPM) and tokens per minute (TPM). Exceeding any one returns HTTP 429. How tokens are counted (estimated from `max_tokens` or actual output, and how cached input counts) differs by provider, so check the docs and the rate-limit response headers.

TPM is usually hit first. One 8,800-token request uses as much TPM as eighty 110-token requests, so request counts are the wrong unit for your own limits too.

### Your own limits: a token bucket per user

Your provider limit is shared by all users, so one heavy user or runaway agent loop can cause 429s for everyone. A **token bucket** per user fixes this. The bucket has a capacity (the largest burst) and refills at a steady rate. Each request takes LLM tokens out, so long requests cost more. You only know real usage after the call, so reserve an estimate up front (input tokens plus `max_tokens`) and settle the difference afterwards.

```python
import time


class TokenBucket:
    """Per-user budget in LLM tokens, refilled continuously."""

    def __init__(self, capacity: int, refill_per_s: float) -> None:
        self.capacity = capacity
        self.refill_per_s = refill_per_s
        self.tokens = float(capacity)
        self.updated = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        self.tokens = min(self.capacity,
                          self.tokens + (now - self.updated) * self.refill_per_s)
        self.updated = now

    def try_reserve(self, estimate: int) -> bool:
        """Take an estimate before the call. False means reject with 429."""
        self._refill()
        if self.tokens >= estimate:
            self.tokens -= estimate
            return True
        return False

    def settle(self, estimate: int, actual: int) -> None:
        """After the call, refund or charge the difference."""
        self._refill()
        self.tokens = min(self.capacity, self.tokens + estimate - actual)


# 60,000-token burst, refilled at 300,000 tokens per hour
bucket = TokenBucket(capacity=60_000, refill_per_s=300_000 / 3600)
for i in range(8):
    ok = bucket.try_reserve(9_000)
    print(i, ok, round(bucket.tokens))
    if ok:
        bucket.settle(9_000, 8_800)
```

Running it prints (simplified to the key lines):

```text
0 True 51000
5 True 7000
6 False 7200
```

The first six requests fit in the burst. The seventh is rejected because only about 7,200 tokens remain. At 300,000 tokens per hour the bucket refills about 83 tokens per second, so the user can send roughly one more 9,000-token request every 108 seconds. In production you keep the bucket state in a shared store, such as Redis, so every app server sees the same balance.

The table animation shows a user's bucket over a short burst.

```anim
{
  "type": "table",
  "title": "One user's token bucket during a burst",
  "columns": ["request", "estimate", "actual", "bucket after"],
  "frames": [
    { "rows": [["start", "-", "-", "60,000"]], "caption": "The bucket starts full at 60,000 tokens." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"]], "highlight": [[1, 3]], "caption": "Reserve 9,000, then refund 200 after the real usage arrives." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"], ["2-6", "45,000", "44,000", "7,200"]], "highlight": [[2, 3]], "caption": "Five more requests drain the bucket to about 7,200." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"], ["2-6", "45,000", "44,000", "7,200"], ["7", "9,000", "rejected", "7,200"]], "highlightRows": [3], "caption": "The seventh needs 9,000 and only 7,200 remain, so it gets a 429." }
  ]
}
```

Notice that rejection happens before any money is spent. Return 429 to your own client with a `Retry-After` value computed from the shortfall: (9,000 − 7,200) ÷ 83 per second ≈ 22 seconds.

### Budgets

A rate limit controls speed. A **budget** controls total spend per day or month, per user, team, feature and account. Use the same reserve-and-settle pattern against a daily counter. At the cap, degrade gracefully: a smaller model, a shorter context, or a clear message. Add an account-wide alarm, because a looping agent can spend a month's budget overnight.

### Handling 429 from the provider

When the provider says 429, the worst response is an immediate retry. The system design course lesson on retries and the Google SRE book explain why: retries arrive exactly when the server is saturated.

1. **Honour `Retry-After`.** HTTP defines this header (RFC 9110) and RFC 6585 says a 429 may include it. If it is present, wait at least that long.
2. **Otherwise use exponential backoff with full jitter.** Wait a random time between 0 and min(cap, base × 2^n).
3. **Cap attempts,** for example 3 in total, and retry at one layer only.
4. **Check the deadline.** If the user's request has 2 seconds left, a 12-second wait is pointless; fail over or fail fast instead.

```python
import random


def retry_delay(attempt: int, retry_after_s: float | None,
                base_s: float = 1.0, cap_s: float = 30.0) -> float:
    """Honour Retry-After when the server sends it, else full jitter."""
    if retry_after_s is not None:
        return retry_after_s + random.uniform(0, 1.0)
    return random.uniform(0, min(cap_s, base_s * 2 ** attempt))
```

The small random addition to `Retry-After` stops every client that got the same header from returning in the same millisecond.

## Fallbacks and gateways

### Model fallback

A fallback sends the request to a different model when the primary cannot answer: a 429 that will not clear in time, a 5xx error, or a timeout. The fallback might be the same model in another region, a different provider, or a smaller model.

Fall back only on failures another model can fix. A 400 caused by a malformed request or an oversized prompt will fail the same way elsewhere. A content-policy refusal should not be laundered through a second model.

```mermaid
stateDiagram-v2
    [*] --> Primary
    Primary --> Done: success
    Primary --> Retry: 429 or 5xx, time left
    Retry --> Primary: after jittered wait
    Retry --> Fallback: attempts used or deadline near
    Primary --> Failed: 400 or policy refusal
    Fallback --> Done: success
    Fallback --> Failed: also fails
```

Notice that `Failed` is a real state. When both models fail, the user needs a clear message, not a spinner.

The hard part is not routing. It is **behaviour drift**. Two models given the same prompt do not behave the same:

- **Output format.** One returns clean JSON, the other wraps it in prose or misses a required field. Validate against the schema on both paths.
- **Tool calling.** Tool definitions and tool-call formats differ between APIs. A thin adapter layer must translate both ways.
- **Context length and tokenizer.** The fallback may have a smaller context window, and the same text may be a different number of tokens. A prompt that fits the primary can be rejected by the fallback.
- **Tone and refusals.** A smaller model may refuse more often, or follow the system prompt less closely.

So treat the fallback as a second product configuration, with its own prompt variant if needed, and run your eval set against it. A known drop from 96% to 92% is a choice you make on purpose. An unmeasured one is something users find during an outage.

Pair fallback with a circuit breaker. When the primary fails on more than, say, 50% of calls over 30 seconds, send traffic straight to the fallback for a cool-down period instead of making every request time out first.

### Gateways

Caching, limits, retries and fallback should not be copied into every service. A **gateway** (also called an LLM proxy or router) is one service that sits between your app code and all model providers.

```mermaid
flowchart LR
    A1[Chat service] --> G[LLM gateway]
    A2[Search service] --> G
    A3[Batch jobs] --> G
    G --> K[(Cache and budgets)]
    G --> P1[Provider A]
    G --> P2[Provider B]
    G --> LG[Usage logs]
```

Notice that app services hold no provider keys. The gateway is the one place that:

- stores provider API keys, so they never ship inside app code,
- enforces per-user, per-team and per-feature limits and budgets,
- runs the response cache with consistent keys,
- applies retry, circuit-breaker and fallback rules,
- records tokens, cost, latency and errors per request, which lesson 25 turns into dashboards.

A gateway is now on the critical path, so it needs redundancy, low added latency, and streaming support so it never buffers whole responses.

## Worked example

Return to the support assistant: 200,000 requests a day, an 8,000-token static prefix, a 500-token user message, a 300-token answer. All prices are hypothetical: $3 per million input tokens, $0.30 per million cached input tokens, $15 per million output tokens. Assume the provider charges no extra to write the cache.

**Step 1: baseline.** As computed earlier, $5,100 input plus $900 output is **$6,000 per day**.

**Step 2: turn on prompt caching.** First, fix the prompt. The team finds the current date at the top of the system prompt. They move it to the end, next to the user message. Now the 8,000-token prefix is identical on every request. With steady traffic, assume 95% of requests find it cached.

- Cached prefix: 8,000 × 190,000 = 1.52 billion tokens × $0.30/M = $456.
- Uncached prefix: 8,000 × 10,000 = 80 million × $3/M = $240.
- User messages: 500 × 200,000 = 100 million × $3/M = $300.
- Output: unchanged at $900.
- Total: **$1,896 per day**, a 68% cut, and time to first token falls too.

**Step 3: add an exact response cache.** 15% of traffic comes from the six suggested-question buttons, which send identical requests. Each button's answer is cached for 24 hours under a key that includes the prompt version. Those requests now cost almost nothing: saving 15% × $1,896 ≈ $284. New total: **about $1,612 per day**.

**Step 4: decide on a semantic cache.** Most of the remaining traffic is about the user's own orders. A semantic cache would either leak answers across users or never hit. The team does not add one.

**Step 5: check the rate limit.** The account's hypothetical limit is 2,000,000 TPM. Average traffic is 200,000 ÷ 1,440 ≈ 139 requests per minute. A launch-day peak of 3× is about 417 requests per minute. Each request counts about 8,800 tokens, so the peak needs 417 × 8,800 ≈ 3.7 million TPM. That is 1.8× the limit. Some providers count cached tokens differently, but the team assumes the worst. Options: ask for a higher limit before launch, spread traffic across two regions or deployments, and send the button traffic through the response cache so it never counts.

**Step 6: protect the shared quota.** Each user gets the bucket from earlier: 60,000-token burst, 300,000 tokens per hour, about 34 full requests per hour. A script sending 4,000 requests in ten minutes is now cut off after 6, instead of consuming a large share of the account's limit.

**Step 7: add a fallback.** The team picks a smaller model from a second provider. On the 300-case eval set, the primary passes 96% and the fallback 91% (illustrative). They accept that for outages, validate the schema on both paths, and route to the fallback when the primary's circuit breaker opens.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Provider prompt cache | Lower input cost and latency, no correctness risk | Prompt must be ordered static-first; short lifetime | Long shared prefixes and steady traffic |
| Exact response cache | Skips the model entirely | Low hit rate on free text; staleness; cross-user leaks if keyed wrongly | Identical requests repeat: buttons, public docs, classifiers |
| Semantic cache | Hits on paraphrases | False hits that return wrong answers; needs evals | Generic, non-personal FAQs with a verification step |
| Per-user token bucket | Fair share of quota; stops runaway loops | Legitimate heavy users get 429s | Any multi-user product on a shared provider limit |
| Model fallback | Survives provider outages | Behaviour drift; a second config to eval and maintain | The feature must stay up through outages |
| Gateway | One place for keys, limits, cache, fallback, logs | Extra hop; a new critical service to run | More than one service or provider calls models |

Failure modes to plan for:

- **Silent prompt-cache misses.** A timestamp added to the prompt's top triples cost overnight. Watch the reported cached-token ratio.
- **Cache poisoning across users.** A response cache keyed without the tenant ID returns one customer's data to another.
- **Retry storms on 429.** Immediate retries keep the account above its limit. Use `Retry-After`, jitter and capped attempts.
- **Fallback that has never run.** It breaks at the first outage because its key expired or its schema drifted. Send a small share of traffic through it.

## Common mistakes

- **Variable data at the top of the prompt:** a date or user name early in the prompt breaks the prefix match, so nothing is cached. Put static content first and variable content last.
- **Response-cache keys without the model or prompt version:** after a prompt change, users keep getting old answers. Include model, prompt version and parameters in the key.
- **Semantic caching with only a similarity threshold:** negations and swapped entities pass the threshold and return the wrong answer. Add an entity or intent check and measure false hits on an eval set.
- **Retrying 429s immediately:** retries keep you over the limit and extend the outage. Honour `Retry-After` and use jittered backoff with a cap.
- **An untested fallback:** it returns a different JSON shape and breaks the UI during an outage. Run the eval set against it and validate output on both paths.

## In an interview

This topic comes up as "your LLM feature costs too much" or "how do you keep it up when the provider is rate limiting you?".

A strong answer separates the three caches, orders the prompt for prefix caching, avoids semantic caching for personal answers because of false hits, limits per user in tokens, handles 429 with `Retry-After` and jitter, and evaluates the fallback model. It puts this in a gateway and backs it with numbers.

Likely follow-ups:

- **"Why not just semantic-cache everything?"** Because a false hit returns a fluent, wrong answer with no error. The savings rarely justify that on personal or action-taking queries.
- **"Your prompt cache hit rate is 10%. Why?"** Something variable sits early in the prompt, traffic is too sparse to keep the prefix alive, or the prefix is below the minimum length. Check the prompt diff first.

## Practice

1. A prompt is: a 300-token preamble that includes the user's first name, then 6,000 tokens of tool definitions and policy, then the user message. Prompt cache hits are near zero. What do you change, and roughly how many tokens become cacheable?

> [!TIP]
> **Answer:** Move the user's name out of the preamble and put it at the end, next to the user message. The preamble (now static, about 300 tokens minus the name) plus the 6,000 tokens of tools and policy form an identical prefix of about 6,300 tokens on every request, which can be cached.

2. A user bucket has capacity 40,000 tokens and refills at 120,000 tokens per hour. It holds 4,000 tokens. A request needs an estimate of 10,000 tokens. How long until it can be admitted?

> [!TIP]
> **Answer:** The refill rate is 120,000 ÷ 3,600 ≈ 33.3 tokens per second. The shortfall is 6,000 tokens, so about 6,000 ÷ 33.3 ≈ 180 seconds. Return 429 with `Retry-After: 180`.

## Recap

- Prompt caching reuses an exact prefix: put static content first, variable content last.
- An exact response cache skips the model; key on model, prompt version, parameters and normalised messages.
- Semantic caches hit on paraphrases but can return wrong answers; verify intent and measure false hits.
- Do not response-cache personalised, sampled or side-effecting requests.
- Limit per user in tokens with a token bucket: reserve an estimate, then settle the real usage.
- On 429, honour `Retry-After`, otherwise back off with full jitter, and cap attempts.
- Fall back only on errors another model can fix, and eval the fallback before you need it.
- Put keys, limits, caches, fallback and usage logs in one gateway.

## Further reading

- [Prompt caching (OpenAI API docs)](https://developers.openai.com/api/docs/guides/prompt-caching): one provider's automatic prefix caching, its minimum length and how cached tokens are reported.
- [Prompt caching (Anthropic docs)](https://platform.claude.com/docs/en/build-with-claude/prompt-caching): another provider's approach with explicit cache breakpoints and cache lifetimes.
- [Rate limits (OpenAI API docs)](https://developers.openai.com/api/docs/guides/rate-limits): how request and token limits work, and the headers that report remaining quota.
- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585): defines 429 Too Many Requests.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): defines the `Retry-After` header.
- [Exponential Backoff And Jitter (AWS Architecture Blog)](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/): why full jitter spreads retries and reduces total work.
