---
theme: default
title: "Observability"
info: "StackShade · System Design · Lesson 20"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/20-observability.md
---

# Observability

Lesson 20 · Stage C · Distributed systems and resilience

<!-- Say: Observability is the ability to ask new questions about a running system from the data it emits. Today: logs, metrics, traces, and how to keep them affordable. -->

---

# Forty minutes to find one loop

<v-clicks>

- Checkout p99: 400 ms to **2.5 s** on Friday at 19:05
- Nine downstream services, nine green dashboards
- Logs: `ERROR something went wrong`, no request ID
- Cause: promotions makes one DB query per cart item

</v-clicks>

<!-- Say: One trace would have shown 38 sequential spans under promotions in under a minute. -->

---

# Three signals

| Signal | Like | Answers |
|---|---|---|
| Metrics | Heart monitor | *That* something is wrong |
| Traces | Patient's journey | *Where* time went |
| Logs | Nurse's notes | *What* exactly happened |

Linked by the **trace ID**.

<!-- Say: You need all three, joined by the same identifier, or each one is a dead end. -->

---

# Structured logs

```json
{"level":"error","service":"promotions",
 "msg":"promo apply failed","cart_items":38,
 "duration_ms":1934,"error.type":"DBTimeout",
 "trace_id":"4bf92f35...","span_id":"00f067aa..."}
```

One event per line. Consistent fields. Always a trace ID. Never secrets.

<!-- Say: Machines can filter and group these. The unstructured version can only be grepped and hoped over. -->

---

# Metric types

<v-clicks>

- **Counter:** only goes up; query its rate
- **Gauge:** goes up and down; queue depth, memory
- **Histogram:** bucket counts; percentiles that **aggregate**

</v-clicks>

<v-click>

Never average p99s across pods.

</v-click>

<!-- Say: Sum the histogram buckets across pods first, then estimate the percentile. That is why histograms beat precomputed percentiles. -->

---

# RED and USE

- **RED** for services: Rate, Errors, Duration
- **USE** for resources: Utilisation, Saturation, Errors

RED says users hurt. USE says which resource is why.

<!-- Say: Tom Wilkie's RED and Brendan Gregg's USE are short checklists. Use RED on every service entry point and USE on CPU, memory, disk, network and pools. -->

---

# Cardinality multiplies

`service 20 × endpoint 50 × status 8 × pod 100 = 800,000 series`

<v-click>

Add `user_id` with 1 M values: **800 billion**. The backend dies.

</v-click>

<v-click>

IDs go in logs and span attributes, not labels.

</v-click>

<!-- Say: Every unique label combination is a stored time series. This is the most common way teams take down their own metrics system. -->

---

# Context propagation

```mermaid
sequenceDiagram
  participant GW as Gateway
  participant CO as Checkout
  participant PR as Promotions
  GW->>CO: traceparent T, parent A
  Note over CO: span B
  CO->>PR: traceparent T, parent B
  Note over PR: span C
```

<!-- Say: Same trace ID at every hop, each span becomes the next parent. Queues need the same headers in message metadata, or traces break at async hops. -->

---

# W3C traceparent

```text
00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
version  trace-id (32 hex)        parent-id (16 hex) flags
```

`01` = sampled.

<!-- Say: This is a W3C standard, so services in different languages and vendors interoperate. tracestate carries optional vendor data. -->

---

# OpenTelemetry

<v-clicks>

- APIs and SDKs, plus auto-instrumentation
- Semantic conventions: `http.response.status_code`, `db.system`
- OTLP wire protocol
- Collector: batch, filter, sample, redact, export

</v-clicks>

<!-- Say: Instrument once with OpenTelemetry and you can switch backends without touching application code. -->

---

# Sampling math

10,000 rps × 25 spans × 600 B = **150 MB/s = 13 TB/day**

| Strategy | Per day | Errors kept |
|---|---|---|
| None | 13 TB | all |
| Head 1% | 130 GB | about 1% |
| Tail: errors + slow + 1% | 219 GB | all |

<!-- Say: Tail sampling costs a bit more than head sampling but keeps every error and every slow trace. It needs Collector memory and trace-ID routing. -->

---

# Dashboards and alerts

<v-clicks>

- Top row: SLIs and RED at the entry point
- Then one row per dependency, then USE
- Deploy markers on the time axis
- **Page on symptoms** (SLO burn), dashboard the causes (CPU)

</v-clicks>

<!-- Say: Every page must be actionable, urgent and tied to user impact. Anything else teaches people to ignore the pager. -->

---

# Recap

- Metrics, traces, logs: that, where, what
- Histograms aggregate; percentiles do not
- Cardinality multiplies; keep IDs out of labels
- Propagate `traceparent` across every hop
- OpenTelemetry for portability; tail sampling for errors
- Alert on symptoms

<!-- Say: Good observability is a design decision, not an afterthought you buy later. -->

---

# Next

**Lesson 21: Resilience and disaster recovery**

Case study: Metrics and log ingestion

<!-- Say: Next we design systems that degrade gracefully under overload and recover from disasters, with measurable RPO and RTO. -->
