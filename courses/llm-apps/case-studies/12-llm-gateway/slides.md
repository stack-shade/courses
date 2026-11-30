---
title: "Design an LLM gateway for a company"
subtitle: "Case study 12: routing, quotas, caching, redaction and cost attribution"
---

<!-- layout: title -->
# Design an LLM gateway
One entry point for every team and every model

???
Forty teams call language models, each with its own provider, key and retry logic. Nobody knows which feature drives the bill, and one provider outage breaks a dozen features. In this case study we design the gateway that sits between every application and every model.

---

<!-- layout: bullets -->
# What goes wrong without one
- Bill jumps 40% and nobody knows which feature
- One provider outage breaks 12 features
- Customer emails in prompts and in logs
- A batch job starves a customer-facing chat

???
These are the symptoms that usually lead a company to build a gateway. Each one is a missing central control: cost attribution, fallback, redaction and fair quotas. The gateway puts all four in one place.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **8.6 M** requests per day, 400/s at peak
- **72 M** input tokens per minute at peak
- **~$32,000** per day at hypothetical prices
- **20%** of tokens on the frontier tier, **~80%** of spend

???
At three thousand input tokens per request, tokens per minute is the limit that matters. With hypothetical prices, a fifth of the tokens cost four fifths of the money. Routing each request to the right tier is the gateway's biggest cost lever.

---

<!-- layout: diagram -->
# The request pipeline
```mermaid
flowchart LR
    A[App] --> AU[Auth]
    AU --> RD[Redact]
    RD --> CA[Cache]
    CA --> QU[Quota]
    QU --> RT[Router]
    RT --> P[Providers]
    RT --> S[Self-hosted]
```
Usage, traces and config all stay off the hot path.

???
Each step is small and fast, so the whole pipeline fits a twenty millisecond budget. Redaction is the slowest step, because it runs a small entity model. Usage records go to a queue and are processed asynchronously.

---

<!-- layout: code -->
# Teams call an alias, not a model
```http
POST /v1/chat/completions
Authorization: Bearer gw_live_support_7Kq...
X-Gateway-Feature: reply-draft

{ "model": "chat-frontier", "max_tokens": 400,
  "messages": [...], "stream": true }

HTTP/1.1 200 OK
X-Gateway-Route: chat-frontier -> provider-a/frontier
X-Gateway-Cache: miss
X-Gateway-Redactions: email=1
```

???
The request body is elided for space. Teams send a virtual key, a model alias and a feature tag. The gateway picks the concrete target and reports what it did in response headers. Because teams never name a provider model, the platform team can move traffic without any code change.

---

<!-- layout: anim -->
# Fallback when a provider fails
```anim
{
  "type": "graph",
  "title": "Circuit breaker and fallback",
  "nodes": [
    { "id": "gw", "label": "Router", "col": 0, "row": 1 },
    { "id": "a", "label": "Provider A", "col": 3, "row": 0 },
    { "id": "b", "label": "Provider B", "col": 3, "row": 1 },
    { "id": "s", "label": "Self-hosted", "col": 3, "row": 2 }
  ],
  "edges": [
    { "from": "gw", "to": "a", "label": "90%" },
    { "from": "gw", "to": "b", "label": "10%" },
    { "from": "gw", "to": "s" }
  ],
  "frames": [
    { "active": ["gw", "a", "b"], "edges": [["gw", "a"], ["gw", "b"]], "caption": "Normal split: 90% to A, 10% to B keeps B warm." },
    { "active": ["gw", "b"], "edges": [["gw", "b"]], "status": { "a": "circuit open" }, "muted": ["a"], "caption": "A fails; its circuit opens and traffic moves to B." },
    { "active": ["gw", "b", "s"], "edges": [["gw", "b"], ["gw", "s"]], "status": { "a": "circuit open", "b": "TPM limit" }, "muted": ["a"], "caption": "B hits its token limit; overflow goes to self-hosted." },
    { "active": ["gw", "a", "b"], "edges": [["gw", "a"], ["gw", "b"]], "status": { "a": "recovered" }, "caption": "Probes succeed and the 90/10 split returns." }
  ]
}
```

???
Follow the four steps. Normal traffic splits ninety ten, so the fallback is always warm and measured. When provider A fails, its circuit opens and B takes the load, until B hits its own token limit and overflow moves to self-hosted models. Size fallback capacity in advance, or the plan fails at the worst moment.

---

<!-- layout: bullets -->
# Fallback rules
- Retry elsewhere only on connection errors, 5xx and 429
- Never retry a 400: the request itself is wrong
- Streams: fall back only before the first token
- Test every feature's prompts against every target

???
Fallback is safe only for errors that are not the caller's fault. Once a stream has started, switching models would mix two answers, so return an error instead. And because models behave differently, teams with strict output formats must test on every target in their route.

---

<!-- layout: compare -->
# Quotas: reserve and settle
## Before the call
- Estimate input tokens
- Add `max_tokens` for output
- Reserve; return 429 if short
## After the call
- Read provider-reported usage
- Replace the reservation with actuals
- Refund the difference

???
Output length is unknown until the response ends, so the gateway reserves the worst case and settles later. Requiring max tokens on every request keeps reservations honest. Priority classes then let interactive traffic keep its share when batch jobs surge.

---

<!-- layout: bullets -->
# Cost attribution you can trust
- Tag every request: team, app, feature, environment
- Price from provider-reported tokens, cached tokens separate
- Date-versioned price table
- Reconcile with invoices monthly, within 1%
- Show unattributed spend per team

???
Cost reports are only useful if finance and teams believe them. Use the token counts the provider reports, not estimates, because tokenizers differ. A missing feature tag shows up as unattributed spend, and making that visible fixes it quickly.

---

<!-- layout: compare -->
# Caching and redaction
## Caching
- Exact match, tenant in the key
- Only repeatable requests, opt-in
- Semantic cache off by default
## Redaction
- Patterns plus a small entity model
- Typed placeholders, restored on return
- Logs written from redacted text only

???
An exact cache never answers a different question, so it is the safe default. A semantic cache can return the answer to "cancel my order" for "can I cancel my order". Redaction replaces values with placeholders before the request leaves, and restores them in the response, but it has false negatives, so treat it as reducing exposure, not a guarantee.

---

<!-- layout: compare -->
# Evaluation plan
## Route changes
- Replay each feature's eval set on the new target
- Canary at 1%, 10%, 50%
- Watch output tokens per request
## Gateway components
- Redaction recall on 2,000 labelled prompts
- Semantic cache false-hit rate
- Overhead p99 at 2× peak

???
Every gateway change can change the answers of forty features, so route changes are gated by each team's eval set, then canaried. The gateway's own parts have their own evals. A jump in output tokens after a route change often means a wordier model, which costs money even when quality holds.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- Fallback changes behaviour: formats break on another model
- Tokenizer mismatch skews quotas and estimates
- Cross-tenant cache leaks
- Redaction misses names, or masks what the task needs
- Prompt logs become the riskiest data store

???
These are failures a plain API gateway does not have. Models differ in tokens, formats and refusals, so the gateway records which target served every request. Prompt logs need redaction, short retention and strict access, or the gateway creates the leak it was built to prevent.

---

<!-- layout: quiz -->
# Provider A fails mid-stream after 50 tokens. What should the gateway do?
- Switch to provider B and continue the stream
- Restart the request on B and resend from the start
- Send an error event and let the app decide (correct)
- Keep waiting on provider A until it recovers

???
Switching or restarting mid-stream would show the user half an answer from one model followed by another, or a duplicate start. Waiting indefinitely holds the connection with no progress. A clean error lets the application retry in a way that makes sense for its user interface.

---

<!-- layout: recap -->
# Recap
- Aliases let you move traffic without code changes
- Fallback with circuit breakers, before the first token
- Quotas in tokens and dollars: reserve, then settle
- Exact cache by default; redact before anything leaves
- Attribute cost by feature and reconcile with invoices

???
An LLM gateway is a small set of controls that every team would otherwise rebuild badly. Keep it fast, stateless and on the critical path only where it must be. With routing, quotas, caching, redaction and cost attribution in one place, the company can run many models as one platform.
