---
title: "Observability and feedback"
subtitle: "Module 5: Production"
---

<!-- layout: title -->
# Observability and feedback
See inside every request, then turn failures into tests.

???
An LLM feature can return HTTP 200, answer fast, and still be wrong or expensive. In this lesson we trace requests step by step, build cost, latency and quality views, and close the loop from production failures back to evals.

---

<!-- layout: bullets -->
# Three questions your logs cannot answer
- Why did the model bill rise **60%** last week?
- Why did the assistant quote a **retired policy**?
- Did last week's **prompt change** help or hurt?

???
These are the questions that arrive in the first month. A log line with status code and latency answers none of them. You need to know what happened inside each request, and you need to add it up by feature and version.

---

<!-- layout: diagram -->
# A trace is a tree of spans
```mermaid
flowchart TD
    R["chat request 4.1 s"] --> Q["retrieve 0.3 s"]
    R --> L1["LLM plan 0.9 s"]
    R --> T["tool 0.4 s"]
    R --> L2["LLM answer 2.3 s"]
```
Every request gets a trace ID; everything else attaches to it.

???
The root span is the request. Its children are the steps it took, each with a duration and attributes. Here most of the time is the final model call. Metrics, eval scores and user feedback all hang off this tree by trace ID.

---

<!-- layout: bullets -->
# What an LLM span records
- Model requested and model that answered
- Input, output and cached **token counts**
- Duration and **time to first token**
- Finish reason, errors, retries, fallback
- Feature, tenant and **prompt version**

???
These attributes answer cost, latency and quality questions later. The prompt version is the one most often forgotten and most often needed, because the first question after any change in quality is what changed.

---

<!-- layout: statement -->
# OpenTelemetry has GenAI conventions under a `gen_ai.` prefix
Still evolving: pin the version your library uses.

???
OpenTelemetry's semantic conventions give standard names for model calls, token usage, finish reasons, tools and agents. Using them means any compatible backend can read your traces. They are still marked as in development, and they treat recording prompt and completion text as opt-in.

---

<!-- layout: anim -->
# Spans through one request
```anim
{
  "type": "sequence",
  "title": "Spans opened and closed through one request",
  "participants": ["App", "Retriever", "Model API", "Tool", "Collector"],
  "messages": [
    { "from": "App", "to": "App", "label": "open root span", "caption": "The request starts a trace." },
    { "from": "App", "to": "Retriever", "label": "search, traceparent", "caption": "The retriever opens a child span in the same trace." },
    { "from": "App", "to": "Model API", "label": "plan call", "caption": "An LLM span records model, version and tokens." },
    { "from": "App", "to": "Tool", "label": "lookup_order", "caption": "A tool span records name, status and duration." },
    { "from": "App", "to": "Model API", "label": "answer, streamed", "caption": "The answer span also records time to first token." },
    { "from": "App", "to": "Collector", "label": "export in batch", "caption": "Spans export in the background, off the request path." }
  ]
}
```

???
The root span opens. The retriever receives the trace context in a traceparent header, so its span joins the same tree. Each model and tool call adds a span with its own attributes. At the end the spans are exported in a batch, so tracing does not slow the user down.

---

<!-- layout: code -->
# A span recorder in a few lines
```python
@contextmanager
def span(name, **attrs):
    parent = _current.get()
    s = {"name": name, "parent": parent and parent["id"],
         "id": uuid.uuid4().hex[:8], "attrs": attrs}
    token = _current.set(s)
    start = time.perf_counter()
    try:
        yield s
    finally:
        s["ms"] = (time.perf_counter() - start) * 1000
        _current.reset(token)
        SPANS.append(s)
```

???
A context variable holds the current span, so nested spans find their parent, even across asyncio tasks. The finally block records duration on success and on error. Real systems use an OpenTelemetry SDK, but this is the core idea.

---

<!-- layout: compare -->
# Should you log prompts and completions?
## Always keep
- Tokens, timings, IDs
- Model and prompt version
- Outcome and errors
## Keep selectively
- Content for sampled or flagged traces
- Redacted before storage
- Short retention, deletable by user

???
Metadata is safe to keep for a long time. Full content is the most useful debugging data and the most sensitive. Sample it, redact personal data first, store it with stricter access and a short retention window, and make sure a user's traces can be deleted.

---

<!-- layout: section -->
# Dashboards
Add spans up by feature, tenant, model and version.

???
Traces explain one request. Dashboards show trends across all of them. The key is splitting by the attributes you recorded.

---

<!-- layout: numbers -->
# Cost from spans (hypothetical prices)
- **$0.02344** per support conversation
- **40,000** conversations per day
- **$937.60** per day for support chat
- **+$600/day** when input grows by 3,000 tokens

???
Cost is input tokens times input price plus output tokens times output price, per call, summed per request. Compute it from spans with a dated price table, not from the invoice. Then a prompt change that doubles input tokens shows up the next hour, split by version.

---

<!-- layout: anim -->
# Daily cost per feature
```anim
{
  "type": "bars",
  "title": "Daily cost per feature (hypothetical prices)",
  "unit": "$/day",
  "frames": [
    { "bars": [{ "label": "support v12", "value": 938 }, { "label": "summarise", "value": 330 }], "caption": "Baseline: support about $938 a day, summaries $330." },
    { "bars": [{ "label": "support v12", "value": 938 }, { "label": "summarise", "value": 330 }, { "label": "support v13", "value": 1538 }], "highlight": ["support v13"], "caption": "v13 doubles answer input and adds about $600 a day." },
    { "bars": [{ "label": "summarise", "value": 330 }, { "label": "support v13", "value": 1538 }, { "label": "support v14", "value": 1088 }], "highlight": ["support v14"], "caption": "v14 trims retrieval and cost falls back." }
  ]
}
```

???
Here is the worked example as a dashboard. The baseline shows support chat and summaries. Prompt v13 adds retrieved chunks and support cost jumps by about six hundred dollars a day. Summaries never move, which is how you know the cause is the support prompt. Version 14 trims retrieval and cost falls.

---

<!-- layout: section -->
# Quality on live traffic
Online evals, explicit feedback and implicit feedback.

???
Offline evals test before release. Online signals tell you what happens with real users, real questions and real documents.

---

<!-- layout: diagram -->
# Online evals run off the request path
```mermaid
flowchart LR
    A[App] --> C[Collector]
    C --> S[Trace store]
    S --> SM["Sample 2% plus flagged"]
    SM --> E["Checks and judge"]
    E --> D["Dashboards and alerts"]
```

???
The eval worker reads traces from storage, so a slow judge never slows a user down. Run cheap code checks on every trace and a calibrated judge on a sample. Add flagged traces, but keep them separate in your metrics so they do not drag the average down.

---

<!-- layout: compare -->
# Explicit versus implicit feedback
## Explicit
- Thumbs up or down, optional reason
- Low response rate
- Selection bias
## Implicit
- Regenerate, stop, rephrase
- Copy, edit distance on drafts
- Abandonment or escalation

???
Thumbs are direct but rare, and the people who rate are not typical. Report the response rate alongside the score. Implicit signals are high volume and honest but noisy, so watch their rates per prompt version rather than reading single events.

---

<!-- layout: diagram -->
# Close the loop
```mermaid
flowchart LR
    P[Production] --> F["Flag failures"]
    F --> T["Triage by cause"]
    T --> E["Add eval cases"]
    E --> R["Regression suite"]
    R --> P
```
Your best eval cases come from real failures.

???
Each week, collect flagged traces, read a sample, and group them by cause. Turn a few from each group into labelled eval cases, redacted. Then every future change runs against them, so the same failure is caught before it ships again.

---

<!-- layout: quiz -->
# Cost rose 47% overnight. What finds the cause fastest?
- Read the provider's monthly invoice
- Average latency across all requests
- Cost per request split by feature and prompt version (correct)
- Count of HTTP 500 errors

???
The invoice is late and cannot be split. Latency and error counts do not measure cost. Cost per request, computed from spans and split by feature and version, points at the exact change, as it did for prompt v13.

---

<!-- layout: recap -->
# Recap
- One trace per request; spans for retrieval, model calls and tools
- Spans carry tokens, timing, model, **prompt version**, outcome
- OpenTelemetry GenAI conventions: standard `gen_ai.` names, still evolving
- Content selectively, redacted, short retention
- Cost, latency and quality split by feature and version
- Production failures become regression eval cases

???
That completes the production module: streaming, caching and limits, security, guardrails, and now observability. Next we look at choosing and running models themselves.
