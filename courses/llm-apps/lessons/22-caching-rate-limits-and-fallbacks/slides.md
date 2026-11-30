---
title: "Caching, rate limits and fallbacks"
subtitle: "Module 5: Production"
---

<!-- layout: title -->
# Caching, rate limits and fallbacks
Spend less, stay inside your quota, and survive a provider outage.

???
In this lesson we make an LLM feature cheaper and sturdier. We cover three kinds of cache, token-based rate limits, handling 429 errors, and falling back to another model. At the end we put it all in one gateway.

---

<!-- layout: numbers -->
# The same prefix, 200,000 times a day
- **8,000 tokens** of static prompt on every request
- **$6,000/day** at hypothetical prices
- **$4,800** of that pays for the repeated prefix
- **3× traffic** on launch day, then 429s

???
Here is a support assistant at two hundred thousand requests a day. Eighty percent of the bill pays to send the same eight thousand tokens again and again. On launch day it also runs out of rate limit. Prices here are hypothetical.

---

<!-- layout: diagram -->
# The request path
```mermaid
flowchart LR
    U[Request] --> C{"Response cache?"}
    C -->|hit| A[Answer]
    C -->|miss| L{"User budget?"}
    L -->|ok| P[Primary model]
    L -->|over| R[429]
    P -->|"5xx or 429"| F[Fallback]
```
Cheapest checks first, fallback last.

???
A request first checks the response cache, which costs nothing in tokens. Then the per-user limiter decides before any money is spent. The primary model runs with its prompt cache, and the fallback only runs when the primary fails in a way another model can fix.

---

<!-- layout: section -->
# Three kinds of cache
They save different things and carry different risks.

???
People say caching and mean three different things. Let us separate them, because the risks are very different.

---

<!-- layout: compare -->
# Prompt cache versus response cache
## Provider prompt cache
- Reuses work on an **exact prefix**
- Cheaper input, faster first token
- Lives for minutes
- No correctness risk
## Response cache
- Skips the model entirely
- Keyed on the full request
- Can go stale
- Can leak across users if keyed wrong

???
The prompt cache lives inside the provider and reuses work on an identical prefix. The model still reads the full prompt, so answers do not change. A response cache returns a stored answer without calling the model at all, which saves more but can return stale or wrong data.

---

<!-- layout: diagram -->
# Order the prompt static-first
```mermaid
flowchart LR
    T[Tool definitions] --> S[System prompt]
    S --> D[Reference docs]
    D --> H[History]
    H --> Q[New message]
```
A cache hit covers everything up to the first block that differs.

???
Each block changes more often than the one before it. Put a timestamp or the user's name at the top, and no two requests share a prefix, so nothing caches. Move variable data to the end.

---

<!-- layout: anim -->
# Miss versus hit
```anim
{
  "type": "bars",
  "title": "Time to first token (illustrative)",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "No cache", "value": 1200 }], "caption": "A full miss processes all 8,500 input tokens." },
    { "bars": [{ "label": "No cache", "value": 1200 }, { "label": "Prompt cache hit", "value": 500 }], "highlight": ["Prompt cache hit"], "caption": "A prompt cache hit skips the shared prefix." },
    { "bars": [{ "label": "No cache", "value": 1200 }, { "label": "Prompt cache hit", "value": 500 }, { "label": "Response cache hit", "value": 15 }], "highlight": ["Response cache hit"], "caption": "A response cache hit skips the model entirely." }
  ]
}
```
Illustrative numbers. Measure your own.

???
First, a full miss: the model reads every input token before it writes anything. Second, a prompt cache hit: the shared prefix is skipped, so the first token arrives sooner, but generation still takes time. Third, a response cache hit is just a key-value read. These numbers are illustrative.

---

<!-- layout: code -->
# An exact cache key
```python
def cache_key(model, prompt_version, params, messages):
    norm = [{"role": m["role"],
             "content": " ".join(m["content"].split())}
            for m in messages]
    blob = json.dumps({"model": model, "prompt": prompt_version,
                       "params": params, "messages": norm},
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()
```

???
The key must include everything that can change the answer: the model, the prompt version, the sampling parameters and the normalised messages. Sorting keys makes the hash ignore dictionary order. Including the prompt version retires old answers automatically when the prompt changes.

---

<!-- layout: compare -->
# Semantic cache: the false hit
## Looks the same
- "How do I cancel my order?"
- "How do I make sure my order is not cancelled?"
- Same topic, nearly the same words
## Means the opposite
- Similarity can clear the threshold
- Cache returns cancellation steps
- No error, just a wrong answer

???
A semantic cache matches by embedding similarity. Embeddings capture topic more than exact meaning, so a negation barely moves the vector. The cache returns a fluent, wrong answer and nothing flags it. Add an intent or entity check and measure false hits on an eval set.

---

<!-- layout: bullets -->
# When not to cache responses
- **Personalised** answers: balances, orders, account data
- **Sampled** drafts where users expect variety
- Requests with **side effects** like sending email
- **Fast-changing** facts such as stock levels

???
Personal answers either leak across users or never hit. Sampled output becomes the same draft every time. Replaying a cached answer skips side effects the user expected. And facts that change in minutes go stale.

---

<!-- layout: section -->
# Limits measured in tokens
Protect the shared quota from any one user.

???
Your provider limit is shared by everyone. Next we make sure no one user or runaway agent can use it all.

---

<!-- layout: anim -->
# A per-user token bucket
```anim
{
  "type": "table",
  "title": "One user's bucket during a burst",
  "columns": ["request", "estimate", "actual", "bucket after"],
  "frames": [
    { "rows": [["start", "-", "-", "60,000"]], "caption": "The bucket starts full at 60,000 tokens." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"]], "highlight": [[1, 3]], "caption": "Reserve 9,000, then refund 200 once real usage arrives." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"], ["2-6", "45,000", "44,000", "7,200"]], "highlight": [[2, 3]], "caption": "Five more requests drain it to about 7,200." },
    { "rows": [["start", "-", "-", "60,000"], ["1", "9,000", "8,800", "51,200"], ["2-6", "45,000", "44,000", "7,200"], ["7", "9,000", "rejected", "7,200"]], "highlightRows": [3], "caption": "The seventh needs 9,000, so it gets a 429." }
  ]
}
```
60,000-token burst, refilled at 300,000 tokens per hour.

???
The bucket starts full. Each request reserves an estimate, input plus max tokens, and settles the difference after the call. Six requests fit in the burst. The seventh is rejected before any money is spent, with a Retry-After of about twenty-two seconds.

---

<!-- layout: bullets -->
# When the provider says 429
- Honour **`Retry-After`** when it is present
- Otherwise **full jitter**: `random(0, min(cap, base × 2^n))`
- Cap attempts and retry at **one layer**
- Check the deadline before waiting

???
An immediate retry keeps you over the limit. Wait as long as the server asks, plus a little jitter. Without the header, use exponential backoff with full jitter and a cap. If the user's deadline is near, fail over or fail fast instead.

---

<!-- layout: section -->
# Fallbacks and gateways
Stay up when one model cannot answer.

???
Last, what to do when the primary model is down or saturated. Then we decide where all these rules should live.

---

<!-- layout: bullets -->
# Fallback models drift
- Fall back only on **429, 5xx and timeouts**
- JSON shape and tool-call format can differ
- Context window and tokenizer can differ
- Run the **eval set** against the fallback first

???
A 400 or a policy refusal will fail the same way on another model, so do not fall back on those. The real risk is behaviour drift: different formats, context limits and refusal styles. Validate output on both paths and know the fallback's eval score before an outage.

---

<!-- layout: diagram -->
# One gateway for every service
```mermaid
flowchart LR
    A[Chat service] --> G[LLM gateway]
    B[Batch jobs] --> G
    G --> K[(Cache and budgets)]
    G --> P1[Provider A]
    G --> P2[Provider B]
```
Keys, limits, cache, fallback and usage logs in one place.

???
App services hold no provider keys. The gateway enforces limits and budgets, runs the cache, applies retries and fallback, and logs tokens and cost for every request. It is now on the critical path, so it needs redundancy and streaming support.

---

<!-- layout: numbers -->
# Worked example: the result
- **$6,000 → $1,896/day** with prompt caching at 95% hits
- **≈ $1,612/day** after caching the suggested-question buttons
- **3.7M TPM** peak need against a 2M limit

???
Moving the date to the end of the prompt made the prefix cacheable and cut cost by sixty-eight percent. Caching the button answers saved fifteen percent more. The peak still needs almost twice the token limit, so the team raises it before launch and adds per-user buckets.

---

<!-- layout: quiz -->
# Prompt cache hits are near zero. Most likely cause?
- The model is too large
- A timestamp sits at the top of the prompt (correct)
- Temperature is above zero
- The response cache is full

???
The prompt cache needs an identical prefix from the very first token. A timestamp at the top makes every prefix unique. Temperature does not affect reading the prompt, so it does not stop prefix reuse.

---

<!-- layout: recap -->
# Recap
- Static content first, variable last, for **prompt caching**
- Exact cache keys include model, prompt version and params
- Semantic caches risk **false hits**; verify and measure
- Limit per user **in tokens**, reserve then settle
- Honour `Retry-After`; eval the **fallback** before you need it

???
Turn on prompt caching first, because it is nearly free. Use response caches only where answers are shared and stable. Limit by tokens, retry with discipline, and treat the fallback as a configuration you test. Next lesson we look at prompt injection and security.
