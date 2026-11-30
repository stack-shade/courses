---
title: "Design an LLM gateway for a company"
slug: "12-llm-gateway"
number: 12
level: "advanced"
summary: "Give every team one entry point for many models, with routing and fallbacks, token and dollar quotas, caching, redaction of sensitive data, and cost reports down to the feature."
afterLesson: "25-observability-and-feedback"
estimatedMinutes: 45
status: "review"
sources:
  - title: "OpenTelemetry: Semantic conventions for generative AI systems"
    url: "https://opentelemetry.io/docs/specs/semconv/gen-ai/"
  - title: "RFC 6585: Additional HTTP Status Codes (429 Too Many Requests)"
    url: "https://www.rfc-editor.org/rfc/rfc6585"
  - title: "Google SRE book: Handling Overload"
    url: "https://sre.google/sre-book/handling-overload/"
  - title: "Microsoft Presidio: data protection and de-identification SDK"
    url: "https://microsoft.github.io/presidio/"
  - title: "FinOps Foundation"
    url: "https://www.finops.org/"
---

## The problem

A company has 60 product teams, and 40 of them now ship features that call language models. Each team picked its own provider, wrote its own retry logic and pasted its own API key into its own config. Six months in, the problems pile up:

- The monthly model bill is large and nobody can say which feature caused last month's 40% jump.
- One provider has a two-hour outage, and 12 features break at once, because none of them had a fallback.
- A security review finds customer email addresses and phone numbers in prompts sent to an outside provider, and in plain-text application logs.
- A key leaks in a public repository. Rotating it means finding every service that uses it.
- A batch job from one team uses up the account's tokens-per-minute limit, and a customer-facing chat feature from another team starts returning errors.

An **LLM gateway** fixes this by putting one service between every application and every model. Applications call the gateway with a team key and a model alias. The gateway decides which provider and model serve the call, enforces quotas, serves cache hits, removes sensitive data, records usage and attributes the cost.

This case study builds on [Observability and feedback](../../lessons/25-observability-and-feedback/index.md) and [Caching, rate limits and fallbacks](../../lessons/22-caching-rate-limits-and-fallbacks/index.md).

## Requirements

### Functional requirements

- One HTTP API for chat-style generation and embeddings, with streaming.
- **Virtual keys** per team and application. Provider keys live only in the gateway.
- **Model aliases** such as `chat-small`, `chat-frontier` and `embed-default`, mapped to concrete provider models by config.
- **Routing** by alias, with weighted splits, fallbacks on failure and constraints such as data region.
- **Quotas**: requests per minute, tokens per minute and dollars per month, per key and per team.
- **Caching**: exact-match response cache for repeatable requests; pass-through of provider prompt caching.
- **Redaction**: detect and mask personal data and secrets before a request leaves the company, and in logs.
- **Cost attribution** by team, application, feature and environment, with daily reports.
- Traces and metrics for every request, in the company's observability stack.

### Non-functional requirements

| Attribute | Target (illustrative) |
|---|---|
| Added latency | p99 under 20 ms before the first byte, excluding the provider |
| Availability | 99.95%, higher than any single provider, because of fallbacks |
| Throughput | 400 requests/s at peak, 3,200 open streams |
| Cost accuracy | Within 1% of provider invoices each month |
| Data handling | No prompt text stored unless a team opts in; stored text is redacted |
| Isolation | One team's traffic cannot use up another team's quota or read its cache |

The gateway is now on the critical path of every LLM feature, so its own availability and latency matter more than any feature it adds.

### Clarifying questions worth asking

- Cloud providers only, or also models we host? We assume both: two outside providers and one self-hosted cluster.
- Chargeback or showback? We assume showback first: teams see their costs, finance does not bill them yet.
- Can prompts be logged? We assume metadata always, full text only by opt-in and redacted.

## Estimates

All numbers are illustrative. Prices are hypothetical: a small model at $0.20 per million input and $0.80 per million output tokens, a frontier model at $3 and $15.

**Traffic**

- 100 requests/s on average, 400 requests/s at peak. Per day: 100 × 86,400 = **8.64 million requests**.
- Average request: 3,000 input tokens and 400 output tokens.
- Per day: 8.64 M × 3,000 ≈ **26 billion input tokens** and 8.64 M × 400 ≈ **3.5 billion output tokens**.
- At peak: 400 × 3,000 × 60 = **72 million input tokens per minute**. Provider tokens-per-minute limits, not request rates, decide how many accounts and deployments we need.

**Spend**

With 80% of tokens on the small model and 20% on the frontier model:

| Part | Calculation | Per day |
|---|---|---|
| Small, input | 0.8 × 25.9 B × $0.20 / M | $4,147 |
| Frontier, input | 0.2 × 25.9 B × $3 / M | $15,552 |
| Small, output | 0.8 × 3.46 B × $0.80 / M | $2,212 |
| Frontier, output | 0.2 × 3.46 B × $15 / M | $10,368 |
| **Total** | | **about $32,000** |

That is about $970,000 per month at hypothetical prices. Notice that the frontier model handles 20% of tokens and costs about 80% of the money. Routing a request to the right tier is the gateway's biggest cost lever.

**Gateway overhead budget (p99)**

| Step | Time |
|---|---|
| Authenticate key (local cache) | 0.5 ms |
| Quota check (shared in-memory store) | 2 ms |
| Redaction (patterns plus a small entity model) | 8 ms |
| Cache lookup | 2 ms |
| Routing decision | 0.5 ms |
| Headroom | 7 ms |
| **Total** | **20 ms** |

Redaction is the most expensive step. A small entity-recognition model on a 3,000-token prompt is the reason the budget is 20 ms and not 5 ms.

**Streams and storage**

- Average request lasts about 8 s while streaming, so at peak 400 × 8 = **3,200 open connections**. The gateway must handle long-lived connections, not just short requests.
- Usage metadata at about 1 KB per request: 8.6 GB per day.
- Opt-in prompt logs, assuming 20% of traffic at about 15 KB each: about 26 GB per day.

## API

The gateway accepts a chat-completions style request, a shape that many providers and client libraries already use, so teams change a base URL and a key rather than their code.

```http
POST /v1/chat/completions
Authorization: Bearer gw_live_support_7Kq...
X-Gateway-Feature: reply-draft
X-Gateway-End-User: u_19f3
Content-Type: application/json

{
  "model": "chat-frontier",
  "messages": [
    { "role": "system", "content": "You draft replies to customer emails." },
    { "role": "user", "content": "Customer jane.doe@example.com asks about order 55120..." }
  ],
  "max_tokens": 400,
  "temperature": 0.2,
  "stream": true
}
```

The response is the normal model response plus headers the gateway adds:

```http
HTTP/1.1 200 OK
X-Gateway-Request-Id: req_01J2
X-Gateway-Route: chat-frontier -> provider-a/frontier
X-Gateway-Cache: miss
X-Gateway-Redactions: email=1
```

After the stream ends, a final event carries usage and cost:

```json
{ "usage": { "input_tokens": 3120, "cached_input_tokens": 2048, "output_tokens": 311 }, "gateway": { "cost_usd": 0.00843, "fallback": false } }
```

When a quota is exhausted, the gateway returns `429 Too Many Requests` with `Retry-After` and a body that says which quota was hit, so the team knows whether to slow down or ask for more budget:

```json
{ "error": { "type": "quota_exceeded", "quota": "team:support:tokens_per_minute", "limit": 2000000, "retry_after_s": 12 } }
```

Admin endpoints (for the platform team and team leads):

- `POST /admin/keys`: create a virtual key with team, app, allowed aliases, quotas and data class.
- `PUT /admin/routes/{alias}`: change the targets behind an alias. Routes are versioned and rolled out gradually.
- `GET /admin/usage?group_by=team,feature&from=2026-11-01`: cost and token reports.

## Data model

| Entity | Key fields | Notes |
|---|---|---|
| `virtual_key` | key_hash, team, app, env, allowed_aliases, quotas, data_class, status | Store only a hash of the key |
| `route` | alias, version, targets[] (provider, model, weight, region), fallbacks[], conditions | Versioned config |
| `price` | provider, model, token_type, usd_per_million, effective_from | Hypothetical in this case study; versioned by date |
| `usage_record` | request_id, ts, key, team, app, feature, alias, target, tokens (in, cached, out), cost_usd, latency_ms, cache, status | One per request, append-only |
| `quota_counter` | scope, window, used, reserved | In a shared in-memory store, disposable |
| `cache_entry` | tenant, key_hash, response, created_at, ttl | Scoped per tenant |
| `redaction_map` | request_id, placeholder, original (encrypted), ttl | Short-lived, for restoring values in responses |

Two choices matter here. The `price` table is versioned by date, so you can recompute last month's cost after a price change. And `usage_record` stores the token counts the provider reported, not the gateway's estimate, because tokenizers differ between models.

## High-level design

```mermaid
flowchart LR
    A[Apps] --> GW[Gateway edge]
    GW --> AU[Auth and policy]
    AU --> RD[Redaction]
    RD --> CA[Cache]
    CA --> QU[Quota check]
    QU --> RT[Router]
    RT --> P1[Provider A]
    RT --> P2[Provider B]
    RT --> SH[Self-hosted models]
    GW --> EV[Usage events queue]
    EV --> WH[(Usage store and reports)]
```

The request path is a pipeline of small, fast steps. Everything slow happens off the path: usage events go to a queue and are processed asynchronously into the usage store, traces go to the tracing system, and config changes arrive by push from a config service.

The gateway is stateless apart from caches. Quota counters live in a shared in-memory store; cache entries live in a separate store. Gateway instances can be added and removed freely.

```mermaid
sequenceDiagram
    participant App
    participant G as Gateway
    participant Q as Quota store
    participant P as Provider
    participant U as Usage queue
    App->>G: request with virtual key
    G->>G: auth, redact, cache miss
    G->>Q: reserve estimated tokens
    Q-->>G: ok
    G->>P: request to routed target
    P-->>G: stream tokens
    G-->>App: stream, values restored
    P-->>G: final usage
    G->>Q: settle actual tokens
    G->>U: usage record with cost
```

Notice the two quota steps: reserve before the call, settle after. Until the provider finishes, the gateway does not know how many tokens the request will use.

## Deep dives

### Routing and fallbacks

Applications ask for an alias, never a concrete model. That one indirection lets the platform team move traffic between providers, roll out a new model version or recover from an outage without any team changing code.

A route for `chat-small` might say: 90% to provider A, 10% to provider B (to keep the fallback warm and measured), and if the primary fails, try the other provider, then the self-hosted model. Conditions can narrow targets, for example "keys with `data_class: eu-only` may only use EU-region targets".

Fallback is decided per target by health:

- Track error rate and time to first token per target over a sliding window.
- When errors pass a threshold, open a **circuit breaker** and stop sending traffic to that target for a cool-down period. Send a small trickle of probes to detect recovery.

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: error rate over threshold
    Open --> HalfOpen: cool-down ends
    HalfOpen --> Closed: probes succeed
    HalfOpen --> Open: probes fail
```

Each target has its own breaker. In the closed state all routed traffic flows; in the open state none does; in the half-open state only a few probe requests pass.
- Retry on a different target only for errors that are safe to retry: connection failures, 5xx and provider 429s. Never retry a 400; the request itself is wrong.
- For streams, fall back only **before the first token reaches the client**. After that, a switch would produce half an answer from one model and half from another. Return an error event and let the application decide.

```anim
{
  "type": "graph",
  "title": "Fallback when a provider fails",
  "nodes": [
    { "id": "app", "label": "App", "col": 0, "row": 1 },
    { "id": "gw", "label": "Gateway router", "col": 2, "row": 1 },
    { "id": "a", "label": "Provider A", "col": 4, "row": 0 },
    { "id": "b", "label": "Provider B", "col": 4, "row": 1 },
    { "id": "s", "label": "Self-hosted", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "app", "to": "gw" },
    { "from": "gw", "to": "a", "label": "90%" },
    { "from": "gw", "to": "b", "label": "10%" },
    { "from": "gw", "to": "s", "label": "last resort" }
  ],
  "frames": [
    { "active": ["app", "gw", "a", "b"], "edges": [["app", "gw"], ["gw", "a"], ["gw", "b"]], "status": { "a": "healthy", "b": "healthy" }, "caption": "Normal traffic: 90% to provider A, 10% to provider B." },
    { "active": ["gw", "a"], "edges": [["gw", "a"]], "status": { "a": "errors 30%" }, "caption": "Provider A starts failing; its error rate passes the threshold." },
    { "active": ["gw", "b"], "edges": [["app", "gw"], ["gw", "b"]], "status": { "a": "circuit open", "b": "100%" }, "muted": ["a"], "caption": "The circuit opens. All traffic shifts to provider B, which is already warm." },
    { "active": ["gw", "b", "s"], "edges": [["gw", "b"], ["gw", "s"]], "status": { "a": "circuit open", "b": "TPM limit", "s": "overflow" }, "muted": ["a"], "caption": "Provider B hits its token limit; overflow goes to self-hosted models." },
    { "active": ["gw", "a", "b"], "edges": [["gw", "a"], ["gw", "b"]], "status": { "a": "recovered", "b": "healthy" }, "caption": "Probes succeed, the circuit closes and the 90/10 split returns." }
  ]
}
```

Notice step four. The fallback has its own limits. If provider B can only take half of provider A's traffic, a fallback plan that assumes it can take all of it will fail at the worst moment. Size fallback capacity, and decide which traffic gets shed first.

Fallbacks also change behaviour. Two models given the same prompt produce different text, follow formats differently and refuse different things. A team whose feature depends on exact JSON output must test its prompts against every target in its route. The gateway helps by recording which target served each request, so quality drops can be traced to a fallback.

### Quotas and cost attribution

**Quotas count tokens and dollars, not just requests.** One request can be 200 tokens or 200,000. Each key and team has limits on requests per minute, tokens per minute and dollars per month. The shared in-memory store holds token buckets, as in a classic rate limiter.

The difficulty is that output tokens are unknown until the response ends. The gateway uses **reserve and settle**:

1. Before the call, estimate input tokens (a fast local tokenizer or characters ÷ 4) and add `max_tokens` for output. Reserve that amount from the bucket.
2. If the reservation fails, return 429 at once, before spending anything.
3. After the call, settle: replace the reservation with the actual usage the provider reported, and give back the difference.

Requiring `max_tokens` on every request keeps reservations honest. Without it, a reservation has to assume the model's maximum output.

**Priority classes** protect customer-facing traffic. Interactive keys and batch keys draw on separate shares of the provider's tokens-per-minute limit. When the shared limit is near, batch traffic is slowed first. This is the same idea as load shedding by criticality in the SRE literature.

**Cost attribution** turns usage records into answers like "the search team's answer feature cost $4,100 last week, up 35%". Every record carries team, app, feature and environment from the key and the `X-Gateway-Feature` header. Cost is computed from provider-reported tokens and the price that was in effect at that time:

```python
from collections import defaultdict

# Hypothetical prices in dollars per million tokens, versioned by date in a real system.
PRICES = {
    "provider-a/small": {"in": 0.20, "cached_in": 0.02, "out": 0.80},
    "provider-a/frontier": {"in": 3.00, "cached_in": 0.30, "out": 15.00},
    "provider-b/small": {"in": 0.25, "cached_in": 0.025, "out": 1.00},
}

# Usage records as the gateway writes them, using token counts reported by the provider.
USAGE = [
    {"team": "support", "feature": "reply-draft", "target": "provider-a/frontier", "in": 4_000, "cached_in": 3_000, "out": 300},
    {"team": "support", "feature": "triage", "target": "provider-a/small", "in": 1_200, "cached_in": 0, "out": 20},
    {"team": "search", "feature": "query-rewrite", "target": "provider-b/small", "in": 600, "cached_in": 0, "out": 40},
    {"team": "search", "feature": "answer", "target": "provider-a/frontier", "in": 9_000, "cached_in": 6_000, "out": 500},
]


def cost(rec: dict) -> float:
    p = PRICES[rec["target"]]
    fresh = rec["in"] - rec["cached_in"]
    return (fresh * p["in"] + rec["cached_in"] * p["cached_in"] + rec["out"] * p["out"]) / 1e6


by_feature = defaultdict(float)
for rec in USAGE:
    by_feature[(rec["team"], rec["feature"])] += cost(rec)
for (team, feature), usd in sorted(by_feature.items()):
    print(f"{team:<8} {feature:<14} ${usd:.6f}")
print(f"{'total':<23} ${sum(by_feature.values()):.6f}")
```

This prints $0.0183 for search's answer feature and $0.0084 for support's reply drafts, out of $0.0271 in total. Notice that cached input tokens are priced separately; ignoring them would overstate the cost of features that use prompt caching well.

Three details make the numbers trustworthy:

- **Reconcile monthly** against provider invoices. A gap over 1% means a missing record type, a wrong price or a token type you forgot (for example cached or reasoning tokens).
- **Allocate shared costs.** Self-hosted GPUs cost the same whether they are busy or idle. Split their cost by each team's share of tokens or GPU-seconds, and show idle capacity as a separate line.
- **Tag at the source.** A missing feature header becomes "unattributed". Report the unattributed share per team; it drops quickly once it is visible.

### Caching and redaction

**Exact-match cache.** The cache key is a hash of the tenant, the resolved target model and version, the full message list and every parameter that affects output. Cache only when the result is meant to be repeatable: temperature 0, no tools with side effects, and the team has opted in. Classification, extraction and repeated FAQ-style queries benefit; open chat rarely does. Scope entries per tenant so one team's cached answer is never served to another.

**Semantic cache.** Matching "similar" prompts by embedding can raise hit rates, but it returns an answer to a question the user did not ask. "Cancel my order" and "can I cancel my order?" are close in embedding space and need different responses. Offer it only per feature, with a high similarity threshold, and measure its false-hit rate before enabling it.

**Provider prompt caching** is different: the provider reuses computation for a repeated prompt prefix and charges less for those input tokens. The gateway cannot do this itself, but it can help: keep system prompts stable, avoid putting timestamps or request ids at the start of prompts, and report cached token counts so teams see the benefit.

**Redaction** runs before the request leaves the company:

1. Detect sensitive values with patterns (emails, phone numbers, card numbers with a checksum test, API key formats) and a small entity-recognition model (names, addresses).
2. Replace each value with a typed placeholder: `jane.doe@example.com` becomes `[EMAIL_1]`. Keep the mapping in a short-lived, encrypted `redaction_map`.
3. Send the redacted prompt to the provider.
4. On the way back, replace placeholders in the response with the original values, so the user sees a normal answer.
5. Write logs from the redacted version only.

```mermaid
flowchart LR
    R[Raw prompt] --> D[Detect values]
    D --> M[Replace with placeholders]
    M --> K[(Encrypted map, short TTL)]
    M --> P[Provider]
    P --> O[Response with placeholders]
    O --> X[Restore values]
    K --> X
    X --> A[App]
    M --> L[Logs: redacted only]
```

Notice that the original values never leave the company and never reach the logs. They live only in the short-lived map, long enough to restore the response.

Redaction policy depends on the key's data class. A key marked `restricted` may block the request entirely when it finds a card number, rather than masking it.

> [!WARNING]
> Redaction has false negatives. Patterns miss unusual formats; entity models miss names in other languages or inside code. Treat redaction as reducing exposure, not as a guarantee, and pair it with contracts and data-handling terms with each provider.

Redaction also has a quality cost. If the task is "check whether this address is valid", masking the address makes the task impossible. Teams need per-feature control, and their evals should run on redacted inputs to catch this.

### Evaluation plan

A gateway does not answer questions itself, but every change to it can change the answers of 40 features. Evaluate its own components, and give teams the tools to evaluate route changes.

| What changes | How it is evaluated | Gate (illustrative) |
|---|---|---|
| Route or model version behind an alias | Teams register an eval set per feature. The gateway replays it against the new target and runs the team's graders. Then a canary at 1%, 10%, 50% | No feature's eval score drops more than its stated tolerance |
| Redaction rules or model | Labelled set of 2,000 prompts with planted personal data in many formats and languages | Recall ≥ 98% on emails, phones, cards; precision ≥ 90% |
| Semantic cache for a feature | 1,000 labelled prompt pairs: same intent or different | False-hit rate ≤ 0.5% |
| Cost attribution | Monthly reconciliation with invoices | Within 1% |
| Gateway overhead | Load test at 2× peak with streaming | p99 overhead ≤ 20 ms |

Online, track per alias and per target: error rate, time to first token, fallback rate, cache hit rate, redactions per request and cost per request. Alert on sudden shifts. A rise in output tokens per request after a route change often means the new model is wordier, which costs money even when quality holds.

## Bottlenecks and failure modes

**Infrastructure**

- **The gateway is a single point of failure.** Run it in several zones, keep it stateless, and let it keep serving with stale config if the config service is down. Teams with strict needs can keep an emergency direct path with a sealed key.
- **Quota store outage.** Fall back to per-instance local limits (the limit divided by the instance count) rather than failing open or closed.
- **Long-lived streams.** 3,200 open connections at peak. Deploys must drain connections; load balancers need long idle timeouts.
- **Retry storms.** When a provider slows down, client retries plus gateway retries multiply load. Use retry budgets: at most 10% of requests may be retries.

**LLM-specific failure modes**

| Failure | What it looks like | Defence |
|---|---|---|
| Behaviour change on fallback | JSON breaks or tone shifts when traffic moves to provider B | Per-feature evals against every target; record served target |
| Silent model updates | Quality changes with no route change | Pin model versions where providers allow it; replay evals on schedule |
| Tokenizer mismatch | Quotas and estimates off by 10–30% between models | Settle on provider-reported usage; per-model estimators |
| Semantic cache false hits | Users get answers to a different question | Off by default; per-feature thresholds; false-hit evals |
| Cross-tenant cache leak | One team's answer, with its data, served to another | Tenant in cache key; tests that try to cross tenants |
| Redaction breaks the task | Model cannot reason about a masked value | Per-feature policy; evals on redacted inputs |
| Missed redaction | A name in another language reaches the provider | Layered detectors; data class blocks; provider data terms |
| Prompt logs as a liability | Opt-in logs become the most sensitive data store in the company | Redact before write, short retention, strict access |

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Central gateway service (this design) | One place for keys, quotas, routing, cost and policy | Extra hop, a critical dependency, a platform team to run it | Many teams and several providers |
| Shared client library | No extra hop, no new service | Every language needs a version; upgrades are slow; keys still spread | Few teams, one language |
| Direct provider access per team | Simplest, fastest to start | No central cost view, no fallback, keys everywhere | Very early, one or two features |
| Exact cache only | Never returns a wrong answer for a different prompt | Lower hit rate | Default |
| Semantic cache | Higher hit rate | False hits, harder to evaluate | FAQ-like features with measured thresholds |
| Showback | Low friction, teams see costs | Weaker incentive to cut cost | First year |
| Chargeback | Strong incentive | Disputes over attribution and shared costs | After attribution is trusted |

## Evolution

**At 10× (4,000 requests/s at peak, about $9.7 M per month at hypothetical prices).**

- Run regional gateway deployments close to apps and providers, with routes that respect data region.
- Shard the quota store and move high-volume keys to local counting with periodic sync.
- Move high-volume, narrow tasks to self-hosted models behind the same aliases. The aliases make this invisible to teams. See [Serving models at scale](../../lessons/28-serving-models-at-scale/index.md).
- Add automatic routing by difficulty: a small classifier sends easy requests to the small tier.

**At 100×.**

- The gateway becomes a platform with its own product: per-team dashboards, budget alerts, self-service routes and eval-gated model rollouts.
- Usage records feed a data warehouse; finance uses them for chargeback.
- Policy moves into a dedicated engine shared with other systems, so the same data-class rules apply to model calls, file storage and analytics.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | How many teams and providers? Self-hosted models? Prompt logging allowed? Showback or chargeback? Data regions? |
| 5–10 | Estimate | 8.6 M requests/day, 26 B input tokens, ~$32,000/day at hypothetical prices with the frontier tier at ~80% of spend; 72 M tokens/min at peak; 20 ms overhead budget |
| 10–14 | API | Chat-completions style API, virtual keys, aliases, feature header, cost in final event, 429 body naming the quota |
| 14–18 | Data | Versioned routes and prices; usage records with provider-reported tokens; tenant-scoped cache |
| 18–24 | High level | Pipeline: auth, redact, cache, quota, route; async usage path; sequence diagram with reserve and settle |
| 24–38 | Deep dives | Fallback with circuit breakers and stream rules; token quotas with reserve and settle; cost attribution and reconciliation; caching and redaction; evaluation of route changes |
| 38–43 | Failures | Fallback behaviour change, tokenizer mismatch, semantic cache false hits, cross-tenant leaks, gateway as single point of failure |
| 43–45 | Wrap-up | Regional gateways, self-hosted overflow, eval-gated rollouts at 10× and 100× |

Likely follow-ups:

- **"How do you rate-limit when you don't know the output length?"** Reserve input estimate plus `max_tokens`, reject early if the bucket cannot cover it, and settle with provider-reported usage when the response ends.
- **"Can you fall back in the middle of a stream?"** Only before the first token is sent to the client. After that, return an error event; mixing two models in one answer is worse than a clean failure.
- **"How do you prove the cost numbers?"** Provider-reported tokens, a date-versioned price table, separate cached and output token types, and monthly reconciliation against invoices within 1%.

## Further reading

- [OpenTelemetry semantic conventions for generative AI](https://opentelemetry.io/docs/specs/semconv/gen-ai/): standard attribute names for model calls, tokens and providers in traces.
- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585): defines `429 Too Many Requests` and `Retry-After` use.
- [Google SRE book: Handling Overload](https://sre.google/sre-book/handling-overload/): per-client quotas, criticality and retry budgets.
- [Microsoft Presidio](https://microsoft.github.io/presidio/): an open-source toolkit for detecting and masking personal data, an example of the redaction layer.
- [FinOps Foundation](https://www.finops.org/): practices for cost allocation, showback and chargeback.
