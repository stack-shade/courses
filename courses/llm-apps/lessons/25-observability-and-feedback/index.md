---
title: "Observability and feedback"
slug: "25-observability-and-feedback"
number: 25
module: "production"
summary: "Tracing LLM calls, cost and quality dashboards, online evals and user feedback loops."
objectives:
  - "Trace a multi-step LLM request end to end with spans and useful attributes"
  - "Track cost, latency and quality per feature, tenant and model"
  - "Turn production failures into new eval cases through a feedback loop"
prerequisites: ["10-eval-driven-iteration", "17-the-agent-loop"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "OpenTelemetry: Semantic conventions for generative AI systems"
    url: "https://opentelemetry.io/docs/specs/semconv/gen-ai/"
  - title: "OpenTelemetry: Traces"
    url: "https://opentelemetry.io/docs/concepts/signals/traces/"
  - title: "W3C Trace Context"
    url: "https://www.w3.org/TR/trace-context/"
  - title: "Google SRE book: Monitoring Distributed Systems"
    url: "https://sre.google/sre-book/monitoring-distributed-systems/"
  - title: "Google SRE workbook: Alerting on SLOs"
    url: "https://sre.google/workbook/alerting-on-slos/"
---

## Why this matters

A support assistant has run in production for a month. On Monday the finance team asks why the model bill went up 60% last week. On Tuesday a customer posts a screenshot of the assistant quoting a refund policy that was retired in March. On Wednesday the product manager asks whether last week's prompt change made answers better or worse.

Your logs show HTTP 200 for every request, an average latency of 4.1 s, and nothing else. You cannot answer any of the three questions.

An LLM feature fails in ways ordinary monitoring does not see. The request succeeds, the latency is fine, and the answer is wrong. Or it is right but cost three times what it did yesterday, because a retrieval change tripled the prompt size. Or the agent took 14 steps instead of 3 and still got there.

Say the assistant handles 40,000 conversations a day, each with about three model calls, a retrieval step and sometimes a tool call. That is roughly 200,000 operations a day where something can drift. You need three things:

- **Traces** that show what happened inside each request, step by step.
- **Dashboards** that add those traces up into cost, latency and quality per feature.
- **A feedback loop** that turns bad answers found in production into test cases, so the same failure is caught before the next release.

## Mental model

Think of each user request as a tree of timed steps. The root is the request. Its children are the steps it took: retrieve documents, call the model, call a tool, call the model again. Each step records how long it took and a few facts about itself, such as token counts and the prompt version. This tree is a **trace**, and each node is a **span**.

```mermaid
flowchart TD
    R["chat request 4.1 s"] --> G["guardrail check 0.1 s"]
    R --> Q["retrieve 0.3 s"]
    R --> L1["LLM call: plan 0.9 s"]
    R --> T["tool: lookup_order 0.4 s"]
    R --> L2["LLM call: answer 2.3 s"]
    Q --> E["embed query 0.05 s"]
    Q --> V["vector search 0.2 s"]
```

Notice that you can now answer questions an average latency hides. Most of the 4.1 s is the final model call. The tool is quick. Retrieval is cheap. If the bill jumps, the span attributes tell you which call's input tokens grew.

Everything else in this lesson is built from those spans:

- **Metrics** are spans added up: tokens per feature per hour, p95 latency per model, cost per tenant.
- **Online evals** are scores attached to sampled traces.
- **Feedback** is a user signal attached to a trace by its ID.

So the one habit that pays off most is this: give every request a trace ID, and attach everything else to it.

## Traces and spans for LLM calls

### What a span records

A span has a name, a start time, a duration, a parent, a status and a set of key-value **attributes**. For LLM work the useful attributes fall into groups:

| Group | Examples | Answers |
|---|---|---|
| Request | operation type, model name requested, temperature, max output tokens | What did we ask for? |
| Response | model that answered, finish reason, response ID | What did we get, and why did it stop? |
| Usage | input tokens, output tokens, cached input tokens | What did it cost? |
| Timing | total duration, time to first token | Where did the time go? |
| App context | feature, tenant, user ID (pseudonymous), prompt version, trace of retrieved doc IDs | Who and what was this for? |
| Outcome | error type, retries, fallback used, guardrail verdict | Did it work? |

The **prompt version** attribute matters more than it looks. When quality changes, the first question is "what changed?", and you can only answer by splitting metrics by prompt version and model (lesson 10).

### A common vocabulary: OpenTelemetry GenAI conventions

OpenTelemetry is an open standard for traces, metrics and logs. Its **semantic conventions** define standard attribute names so different tools can read the same data. There is a set of conventions for generative AI. They put attributes under a `gen_ai.` prefix for things like the operation, the requested and response model, token usage and finish reasons, and they describe spans for model calls, embeddings, tool execution and agents.

Two cautions. First, these conventions are still marked as in development and have changed between releases, so pin the version your instrumentation library uses and check the official page before relying on exact names. Second, the conventions treat recording the actual prompt and completion text as opt-in, because that content is often sensitive. That is the right default.

Using the standard names, even partly, means your traces can be read by any backend that understands them, and you are not locked into one vendor's SDK.

### Propagating context

A trace crosses process boundaries. Your web server calls a retrieval service, which calls an embedding service; an agent worker calls a tool server. To keep one tree, each hop passes the trace ID and parent span ID along, usually in the W3C `traceparent` HTTP header. Without it you get several disconnected trees and lose the story.

```anim
{
  "type": "sequence",
  "title": "Spans opened and closed through one request",
  "participants": ["App", "Retriever", "Model API", "Tool", "Collector"],
  "messages": [
    { "from": "App", "to": "App", "label": "open root span", "caption": "The request starts a trace with a new trace ID." },
    { "from": "App", "to": "Retriever", "label": "search, traceparent header", "caption": "The retriever opens a child span under the same trace." },
    { "from": "Retriever", "to": "App", "label": "5 doc ids, 0.3 s", "caption": "Its span records doc IDs and duration, then closes." },
    { "from": "App", "to": "Model API", "label": "plan call", "caption": "An LLM span records model, prompt version and tokens." },
    { "from": "App", "to": "Tool", "label": "lookup_order", "caption": "A tool span records the tool name, status and duration." },
    { "from": "App", "to": "Model API", "label": "answer call, streamed", "caption": "The answer span also records time to first token." },
    { "from": "App", "to": "App", "label": "close root span", "caption": "The root closes with total time and outcome." },
    { "from": "App", "to": "Collector", "label": "export spans in batch", "caption": "Spans are exported in the background, off the request path." }
  ]
}
```

Notice the last step. Exporting happens in batches in the background. Tracing should add microseconds to a request, not a network round trip.

### A minimal span recorder

Real systems use an OpenTelemetry SDK. To see what it does, here is a small span recorder in standard-library Python. It keeps the current span in a context variable, so nested spans find their parent automatically, including across `asyncio` tasks.

```python
import contextvars, time, uuid
from contextlib import contextmanager

SPANS: list[dict] = []
_current = contextvars.ContextVar("current_span", default=None)

@contextmanager
def span(name: str, **attrs):
    """Record one span with a parent link, duration and attributes."""
    parent = _current.get()
    s = {"id": uuid.uuid4().hex[:8], "parent": parent["id"] if parent else None,
         "trace": parent["trace"] if parent else uuid.uuid4().hex[:8],
         "name": name, "attrs": dict(attrs)}
    token = _current.set(s)
    start = time.perf_counter()
    try:
        yield s
    except Exception as exc:
        s["attrs"]["error"] = type(exc).__name__
        raise
    finally:
        s["ms"] = round((time.perf_counter() - start) * 1000)
        _current.reset(token)
        SPANS.append(s)

with span("chat_request", feature="support", prompt_version="v12"):
    with span("retrieve", top_k=5):
        time.sleep(0.03)
    with span("llm_call", input_tokens=2400, output_tokens=310) as s:
        time.sleep(0.05)
        s["attrs"]["finish_reason"] = "stop"

for s in sorted(SPANS, key=lambda s: s["parent"] is not None):
    print(f'{s["name"]:<13} parent={s["parent"] or "-":<8} {s["ms"]:>3} ms {s["attrs"]}')
```

Running it prints something like this (IDs and timings vary):

```text
chat_request  parent=-         80 ms {'feature': 'support', 'prompt_version': 'v12'}
retrieve      parent=ef9ca62b  30 ms {'top_k': 5}
llm_call      parent=ef9ca62b  50 ms {'input_tokens': 2400, 'output_tokens': 310, 'finish_reason': 'stop'}
```

Notice that the error is recorded and then re-raised. Instrumentation must never change the program's behaviour, only describe it.

### Should you log prompts and completions?

Token counts and timings are safe to keep for a long time. Full prompt and completion text is far more useful for debugging, and far more dangerous. It contains whatever users typed, retrieved documents, and tool results, so it often holds personal data.

A workable policy:

- Record metadata (tokens, timings, IDs, versions) on every span.
- Record content only for a sample, or only for traces flagged by an error, an eval failure or negative feedback.
- Redact or pseudonymise personal data before content is stored, using the same tools as your guardrails (lesson 24).
- Store content in a separate place with stricter access and a short retention window, for example 30 days, while metrics live for a year.
- Make deletion work: if a user asks to be forgotten, their trace content must be findable by user ID and removable.

## Dashboards: cost, latency and quality

### Cost per feature, tenant and model

Cost is computed from usage attributes on LLM spans and a price table. Do this in your pipeline, not by reading the monthly invoice, so you can split it by any attribute you recorded.

```python
from collections import defaultdict

# Hypothetical prices in dollars per million tokens.
PRICES = {"small": {"in": 0.50, "out": 2.00}, "large": {"in": 5.00, "out": 20.00}}

def call_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    p = PRICES[model]
    return (input_tokens * p["in"] + output_tokens * p["out"]) / 1_000_000

spans = [  # (feature, model, input tokens, output tokens) from LLM call spans
    ("support_chat", "large", 3000, 400),
    ("support_chat", "small", 800, 20),
    ("summarise", "small", 6000, 300),
    ("summarise", "small", 5000, 250),
]
by_feature = defaultdict(float)
for feature, model, tin, tout in spans:
    by_feature[feature] += call_cost(model, tin, tout)
for feature, dollars in sorted(by_feature.items()):
    print(f"{feature:<13} ${dollars:.6f}")
# summarise     $0.006600
# support_chat  $0.023440
```

Keep the price table versioned with dates, because prices change. If your provider discounts cached input tokens (lesson 22), record cached tokens separately and price them separately, or your dashboard will overstate cost.

The views worth building first:

- **Cost per request, per feature**, as a time series. A step change usually means a prompt, retrieval or model change.
- **Cost per tenant or per user**, to spot one customer or one script driving spend, and to feed budgets and rate limits.
- **Tokens per request, split into input and output.** Input growth points to context bloat; output growth points to verbose prompts or loops.
- **Calls per request.** For agents, more steps per task is often the earliest sign of trouble.

### Latency

Report percentiles, not averages. For streamed features track **time to first token** (TTFT) as well as total time (lesson 21). A p50 TTFT of 0.7 s with a p95 of 6 s means one user in twenty waits as long as a buffered answer. Split latency by model and by step, so you can tell a slow provider from a slow retriever.

### Quality

Quality has no single number, so you track several signals and watch for change:

- **Code checks** on every response: did the JSON parse, does it cite a source, is it within length, did a guardrail fire?
- **Online eval scores** on a sample (next section).
- **User feedback rates**: thumbs up and down, regenerate, stop.
- **Outcome metrics** the business cares about: ticket resolved without escalation, suggestion accepted.

The Google SRE book's advice for distributed systems applies directly: alert on symptoms users feel, keep dashboards for diagnosis, and make every page actionable. For an LLM feature, "answer groundedness fell by 8 points after a deploy" is a symptom; "the embedding service p99 rose" is a cause you look up on the dashboard.

## Online evals and feedback

Offline evals (lesson 9) run on a fixed dataset before release. **Online evals** run on live traffic after release. They catch problems your dataset did not imagine: new kinds of questions, stale documents, a provider-side change.

### Online evals on sampled traffic

An online eval takes a sample of real traces and scores them, asynchronously, off the request path.

```mermaid
flowchart LR
    A["App"] --> C["Trace collector"]
    C --> S["Trace store"]
    C --> M["Metrics"]
    S --> SM["Sampler: 2% plus flagged"]
    SM --> EV["Eval worker: checks and judge"]
    EV --> SC["Scores on traces"]
    SC --> D["Dashboard and alerts"]
```

Notice that the eval worker reads from the trace store, not from the live request. A slow or failing judge never slows a user down.

What to run:

- **Code checks** are cheap enough to run on every trace: schema validity, citation present, cited document actually retrieved, banned phrases absent.
- **A model grader** (LLM-as-judge) on a sample, for things like groundedness and relevance. Use the same rubric and calibration as your offline judge, and measure its agreement with human labels (lesson 9).
- **Human review** on a small, targeted sample: low-scoring traces, negative feedback, new topics.

Sample deliberately. A flat 2% sample gives a stable average. Add all traces with errors, negative feedback or guardrail hits, because those are where you learn the most. Keep the two groups separate in your metrics, or the flagged traces will make quality look worse than it is.

```anim
{
  "type": "table",
  "title": "Online eval scores fill in for sampled traces",
  "columns": ["trace", "prompt", "cites source", "grounded", "feedback"],
  "frames": [
    { "rows": [["a17", "v12", "-", "-", "-"], ["b42", "v13", "-", "-", "-"], ["c09", "v13", "-", "-", "-"]], "caption": "Three traces are sampled from live traffic." },
    { "rows": [["a17", "v12", "yes", "-", "-"], ["b42", "v13", "yes", "-", "-"], ["c09", "v13", "no", "-", "-"]], "highlight": [[2, 2]], "caption": "A code check runs first: trace c09 cites nothing." },
    { "rows": [["a17", "v12", "yes", "0.95", "-"], ["b42", "v13", "yes", "0.62", "-"], ["c09", "v13", "no", "0.40", "-"]], "highlight": [[1, 3], [2, 3]], "caption": "The judge scores groundedness; both v13 traces score low." },
    { "rows": [["a17", "v12", "yes", "0.95", "up"], ["b42", "v13", "yes", "0.62", "down"], ["c09", "v13", "no", "0.40", "none"]], "highlightRows": [1, 2], "caption": "User feedback joins by trace ID. v13 traces go to triage." }
  ]
}
```

Notice that the scores are joined by trace ID and grouped by prompt version. That is what lets you say "v13 is worse" rather than "something is worse". The numbers here are illustrative.

### Explicit feedback

Thumbs up and down are cheap to add and useful, with known limits:

- **Low response rates.** Often only a small percentage of answers get any rating. Report the rate along with the score.
- **Selection bias.** People who rate are not typical. Unhappy users rate more readily in some products, happy ones in others.
- **Ambiguity.** A thumbs-down can mean wrong, too long, too slow or "I did not like the policy". A short optional reason list ("incorrect", "not helpful", "unsafe") makes it actionable.

Always store feedback with the trace ID, so a rating leads straight to the full request.

### Implicit feedback

What users do is often more honest than what they click:

- **Regenerate** suggests the first answer was not good enough.
- **Stop** during streaming suggests the answer went the wrong way or ran long.
- **Copy** of an answer or code block suggests it was useful.
- **Edit before sending**, for drafting features, measures how far the draft was from acceptable. Edit distance is a strong signal.
- **Rephrase and ask again** within a minute suggests the answer missed.
- **Abandonment**: the user leaves right after an answer, or escalates to a human.

Each of these is noisy on its own. Watch their rates per prompt version and per feature, and look at the traces behind any change.

### Alerting on drift

Alert on sustained change in a few chosen signals, not on single bad answers. Good candidates: cost per request, p95 TTFT, error and fallback rates, the code-check failure rate, the online judge score, and the thumbs-down rate. Compare against a recent baseline, require the change to last for a window (for example an hour), and include the prompt version and model in the alert so the on-call person knows what changed. The SRE workbook's guidance on alerting from error budgets over windows works for quality signals too.

## Closing the loop

Monitoring only helps if what you find changes the product. The loop that makes LLM features better over time is short:

```mermaid
flowchart LR
    P["Production traces"] --> F["Flag: low score, thumbs down, error"]
    F --> T["Triage: group by failure type"]
    T --> L["Label: correct answer or rule"]
    L --> E["Add to eval set"]
    E --> R["Regression suite"]
    R --> C["Prompt or system change"]
    C --> P
```

Notice that the eval set grows from real failures. Lesson 10 showed how to run a regression suite on every change; this is where most of its best cases come from.

How to run it in practice:

1. **Flag.** Each week, collect flagged traces: low judge scores, negative feedback, errors, regenerates.
2. **Triage.** Read a sample, say 50, and group them by cause: retrieval missed the right document, document was stale, the model ignored an instruction, the tool failed, the question was out of scope.
3. **Label.** For each group, turn a few traces into eval cases with the expected answer or a checkable rule. Redact personal data first.
4. **Fix and test.** Change the prompt, retrieval or data. Run the regression suite, including the new cases, and compare against the old version.
5. **Ship and watch.** Deploy, and watch the same dashboards for the same signals.

Many fixes are not prompt changes at all. A stale document is a data problem; a retrieval miss is an index problem. Traces tell you which.

## Worked example

Back to the opening support assistant. Assumptions, all illustrative and with hypothetical prices:

- 40,000 support conversations per day. Each makes a router call on a small model (800 input, 20 output tokens) and an answer call on a large model (3,000 input, 400 output tokens).
- 100,000 document summaries per day on the small model, averaging 5,500 input and 275 output tokens.
- Hypothetical prices per million tokens: small model $0.50 input and $2.00 output; large model $5.00 input and $20.00 output.

**Step 1: baseline cost.** Per support conversation: router (800 × 0.50 + 20 × 2.00) / 1,000,000 = $0.00044, answer (3,000 × 5.00 + 400 × 20.00) / 1,000,000 = $0.023. Total $0.02344, so 40,000 × $0.02344 = **$937.60 per day**. Per summary: (5,500 × 0.50 + 275 × 2.00) / 1,000,000 = $0.0033, so **$330 per day**. Total about $1,268 per day.

**Step 2: the spike.** Prompt v13 adds more retrieved chunks, and the answer call's input grows from 3,000 to 6,000 tokens. The extra 3,000 × $5.00 / 1,000,000 = $0.015 per conversation adds **$600 per day**. Support cost per conversation goes from $0.0234 to $0.0384, up 64%. Total spend goes from about $1,268 to $1,868, up 47%. The cost-per-request dashboard, split by prompt version, shows the step on the day v13 shipped.

```anim
{
  "type": "bars",
  "title": "Daily cost per feature (hypothetical prices)",
  "unit": "$/day",
  "frames": [
    { "bars": [{ "label": "support v12", "value": 938 }, { "label": "summarise", "value": 330 }], "caption": "Baseline: support chat costs about $938 a day, summaries $330." },
    { "bars": [{ "label": "support v12", "value": 938 }, { "label": "summarise", "value": 330 }, { "label": "support v13", "value": 1538 }], "highlight": ["support v13"], "caption": "v13 doubles answer input tokens and adds about $600 a day." },
    { "bars": [{ "label": "summarise", "value": 330 }, { "label": "support v13", "value": 1538 }, { "label": "support v14", "value": 1088 }], "highlight": ["support v14"], "caption": "v14 keeps 4 chunks instead of 8, and cost falls back." }
  ]
}
```

Notice that the summary feature never moved. Splitting by feature and prompt version points straight at the cause; a single total would not.

**Step 3: quality.** Online evals sample 2% of support traces, 800 a day. A judge call on the small model uses about 2,000 input and 100 output tokens: (2,000 × 0.50 + 100 × 2.00) / 1,000,000 = $0.0012, so under $1 a day. The groundedness score on v13 falls from 0.91 to 0.84, and the thumbs-down rate rises from 4% to 6% of rated answers. More context did not help; it added stale documents.

**Step 4: triage.** You read 50 low-scoring v13 traces. 31 cite a retired refund policy that ranks high for refund questions. 12 are long answers that users stopped. 7 are scattered.

**Step 5: fix and lock in.** You remove the retired policy from the index, cut retrieval back to 4 chunks (v14), and add 25 new eval cases built from the triaged traces, with personal data redacted. The regression suite passes, the dashboard shows support at about $1,088 per day (answer input around 3,750 tokens), and the groundedness score returns to 0.90.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Metadata-only traces | Cheap, safe to keep long | Hard to debug individual answers | Always, as the base layer |
| Full content on every trace | Maximum debug detail | Privacy risk, storage cost | Rarely; short-lived internal tools |
| Content on sampled or flagged traces | Most debug value, bounded risk | Some failures not captured | Most production features |
| Online LLM-as-judge | Quality signal on real traffic | Judge cost, judge bias, needs calibration | Open-ended answers at meaningful volume |
| Explicit feedback | Direct user voice | Low response rate, selection bias | Any user-facing feature |
| Implicit feedback | High volume, honest behaviour | Noisy, needs interpretation | Chat, drafting and search features |

Failure modes to plan for:

- **Broken trace context.** Spans from the tool server do not link to the request. Propagate `traceparent` across every hop and queue.
- **Cardinality explosions.** Using user ID or raw prompt text as a metric label creates millions of series. Keep high-cardinality values on spans, not metric labels.
- **Judge drift.** The grader model changes and scores shift with no real quality change. Pin the judge version and recheck agreement with humans.
- **Telemetry as a leak.** Traces copied into a third-party tool carry personal data. Redact before export and check retention.

## Common mistakes

- **Logging only HTTP status and total latency:** a wrong answer returns 200 just like a right one. Record tokens, model, prompt version, finish reason and outcome on every LLM span.
- **No prompt version on spans:** you cannot tell whether a change helped. Tag every span with prompt and model version.
- **Computing cost from the invoice:** it arrives late and cannot be split. Compute cost per span from usage and a dated price table.
- **Storing full prompts forever:** it piles up personal data. Sample content, redact it and set a short retention window.
- **Reading thumbs-down rates without response rates:** 10% negative of 1% who rated tells you little. Report both, and add implicit signals.
- **Finding failures but not adding them to evals:** the same bug returns next release. Turn triaged failures into regression cases.

## In an interview

This comes up as "how would you know your assistant is working in production?" or "costs doubled overnight, how do you find out why?"

A strong answer covers: a trace per request with spans for retrieval, each model call and each tool, carrying tokens, timing, model and prompt version; a standard vocabulary such as the OpenTelemetry GenAI conventions; cost, latency and quality dashboards split by feature, tenant and version; online evals on sampled traffic plus explicit and implicit feedback; careful handling of prompt content; and a loop that turns production failures into regression cases.

Likely follow-ups:

- **"How do you measure quality without labels?"** Code checks on every response, a calibrated judge on a sample, user signals such as regenerate and stop, and periodic human review of a small sample.
- **"Would you log every prompt?"** Not in full. Keep metadata always; keep redacted content for a sample and for flagged traces, with a short retention window and deletion by user.
- **"What do you alert on?"** Sustained changes in user-facing symptoms: cost per request, p95 TTFT, error and fallback rate, judge score and negative feedback, each tied to model and prompt version.

## Practice

1. A feature makes one call per request with 4,000 input and 500 output tokens, at hypothetical prices of $3 per million input and $15 per million output. It serves 25,000 requests per day. What is the daily cost? A prompt change adds 2,000 input tokens. What is the new daily cost?

> [!TIP]
> **Answer:** Per request: (4,000 × 3 + 500 × 15) / 1,000,000 = $0.0195, so 25,000 × $0.0195 = $487.50 per day. With 6,000 input tokens: (18,000 + 7,500) / 1,000,000 = $0.0255, so $637.50 per day, up $150 or about 31%.

2. Thumbs-down rate rose from 5% to 8% after a release, but only 1.5% of answers are rated. What else would you check before concluding quality fell?

> [!TIP]
> **Answer:** Whether the rating rate or the user mix changed, implicit signals such as regenerate and stop rates, online eval scores split by prompt version, and a sample of the negatively rated traces to see what the complaints are about.

3. Your tool server's spans appear as separate traces from the chat request. What is missing?

> [!TIP]
> **Answer:** Trace context propagation. The caller must send the trace ID and parent span ID, for example in a W3C `traceparent` header, and the tool server must start its spans as children of that context.

## Recap

- A trace is a tree of spans for one request; give every request a trace ID and attach everything to it.
- LLM spans carry model, prompt version, token usage, timing, finish reason and outcome.
- OpenTelemetry's GenAI conventions give standard `gen_ai.` attribute names; they are still evolving, so pin a version.
- Record content selectively, redacted and with short retention; keep metadata always.
- Build cost, latency and quality views split by feature, tenant, model and prompt version.
- Online evals, explicit feedback and implicit feedback together give a quality signal on live traffic.
- Turn triaged production failures into regression eval cases.

## Further reading

- [OpenTelemetry: Semantic conventions for generative AI systems](https://opentelemetry.io/docs/specs/semconv/gen-ai/): the standard span and attribute names for model calls, embeddings, tools and agents.
- [OpenTelemetry: Traces](https://opentelemetry.io/docs/concepts/signals/traces/): spans, context and propagation explained.
- [W3C Trace Context](https://www.w3.org/TR/trace-context/): the `traceparent` header that links spans across services.
- [Google SRE book: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): symptoms versus causes, and what makes an alert worth paging on.
- [Google SRE workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/): window-based alerting that avoids paging on noise.
