---
title: "Observability"
slug: 20-observability
order: 20
stage: C
module: distributed-systems
summary: "Instrument a distributed system with structured logs, well-chosen metrics and distributed traces, control cardinality and sampling costs, and alert on symptoms."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [19-slos-and-reliability-engineering]
objectives:
  - "Explain what logs, metrics and traces each answer and when to use which"
  - "Compare counters, gauges and histograms and apply the RED and USE methods"
  - "Calculate metric cardinality and trace storage volume, and choose sampling to control them"
  - "Explain context propagation with W3C Trace Context and OpenTelemetry"
  - "Design dashboards and symptom-based alerts for a service"
tags: [observability, logging, metrics, tracing, opentelemetry, cardinality, alerting]
related:
  - ../labs/11-failure-injection-drill.md
  - ../labs/10-slo-and-error-budgets.md
  - ../case-studies/14-metrics-and-log-ingestion.md
  - ../projects/advanced-multi-region-chat/README.md
slides: ../slides/20-observability.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A food delivery app's checkout p99 latency jumps from 400 ms to 2.5 s at 19:05 on a Friday. The checkout service calls nine others: pricing, promotions, inventory, payment, fraud, address validation, courier estimate, loyalty and notifications. Each team says its own dashboard looks fine. The logs contain lines like `ERROR something went wrong` with no request ID. Forty minutes of screen-sharing later, someone notices the promotions service is making a new database query per item in the cart, and Friday dinner carts are large.

With a trace for one slow checkout, the answer would have been visible in under a minute: a waterfall showing 40 sequential 50 ms spans under `promotions.apply`. Observability is the property that lets you ask new questions about a running system, including ones you did not think of in advance, by looking at the data it emits. It is what turns "something is slow" into "this call, in this service, for these requests".

## Mental model

Think of a hospital. A **metric** is the heart-rate monitor: a cheap number sampled continuously that tells you *that* something is wrong. A **log** is the nurse's notes: detailed, timestamped records of discrete events. A **trace** is the patient's journey through the hospital: admissions, then X-ray, then surgery, then recovery, with how long each step took and who handed off to whom. You need all three, and you need them linked by the same patient ID.

Precisely:

- **Logs** are timestamped records of discrete events. **Structured logs** encode each record as key-value fields (usually JSON) so they can be filtered and aggregated by machines.
- **Metrics** are numeric measurements aggregated over time, identified by a name and a set of labels (dimensions). They are cheap to store and query at any volume of traffic because they are pre-aggregated.
- **Traces** record the path of one request through a distributed system as a tree of **spans**. Each span is a timed operation with a trace ID, its own span ID, its parent's span ID, attributes and status.

## How it works

### Structured logs

Compare:

```text
2026-11-27 19:05:12 ERROR failed to apply promo for user 8812
```

```json
{"ts":"2026-11-27T19:05:12.481Z","level":"error","service":"promotions",
 "msg":"promo apply failed","promo_id":"FRIDAY20","cart_items":38,
 "duration_ms":1934,"trace_id":"4bf92f3577b34da6a3ce929d0e0e4736",
 "span_id":"00f067aa0ba902b7","error.type":"DBTimeout"}
```

The second can be filtered by `error.type`, grouped by `promo_id`, and joined to the trace. Rules: one event per line, consistent field names across services, always include `trace_id`, never log secrets or full payment data, and log at the level of decisions and failures rather than every function call. Logs are the most expensive signal per event; use sampling or lower levels for high-volume success paths.

### Metrics: types and methods

Three core metric types:

- **Counter:** a value that only increases (requests served, bytes sent, errors). You query its *rate*, for example requests per second over the last 5 minutes. It resets to zero on restart, which query engines handle.
- **Gauge:** a value that goes up and down (queue depth, memory in use, active connections).
- **Histogram:** counts observations into buckets (for example latency buckets at 5, 10, 25, 50, 100, 250, 500, 1,000, 2,500 ms). Percentiles are estimated from bucket counts and can be aggregated across instances, which pre-computed percentiles cannot: you cannot average p99s from ten pods and get the fleet p99.

Two checklists tell you what to measure:

- **RED** (for request-driven services, from Tom Wilkie): **R**ate, **E**rrors, **D**uration of requests.
- **USE** (for resources, from Brendan Gregg): **U**tilisation, **S**aturation, **E**rrors of each resource (CPU, memory, disk, network, connection pools, thread pools).

RED tells you whether users are hurting; USE tells you which resource is the cause.

### Cardinality

Each unique combination of metric name and label values is a separate **time series** that the metrics system must store and index. Cardinality multiplies: a counter with labels `service` (20 values), `endpoint` (50), `status` (8) and `pod` (100) has up to `20 × 50 × 8 × 100 = 800,000` series. Add a `user_id` label with 1 million values and it becomes 800 billion potential series, which no metrics system can hold. High-cardinality identifiers (user IDs, request IDs, email addresses, full URLs) belong in logs and trace attributes, not metric labels.

### Distributed tracing and context propagation

For a trace to cross service boundaries, each outgoing call must carry the trace context, and each receiving service must continue it. The **W3C Trace Context** standard defines the `traceparent` HTTP header:

```text
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
             ^  ^ trace-id (16 bytes, 32 hex)    ^ parent-id (8 bytes)  ^ flags (01 = sampled)
             version
```

and an optional `tracestate` header for vendor-specific data. Message queues need the same context in message headers, or traces break at every asynchronous hop.

```mermaid
sequenceDiagram
  participant GW as API gateway
  participant CO as Checkout
  participant PR as Promotions
  participant DB as Promo DB
  GW->>CO: POST /checkout (traceparent: T, parent=A)
  Note over CO: span B, parent A
  CO->>PR: apply (traceparent: T, parent=B)
  Note over PR: span C, parent B
  PR->>DB: query x38 (parent=C)
  DB-->>PR: 38 rows, 1.9 s total
  PR-->>CO: discounts
  CO-->>GW: 200 OK, 2.4 s
```

Notice that every hop reuses trace ID `T` and passes its own span as the next parent, so the backend can rebuild one tree and show the 38 sequential queries under span C.

### OpenTelemetry

**OpenTelemetry (OTel)** is the vendor-neutral CNCF project that standardises how telemetry is produced and shipped. It provides:

- **APIs and SDKs** in many languages to create spans, metrics and logs, plus automatic instrumentation for common HTTP, gRPC and database libraries.
- **Semantic conventions**: standard attribute names such as `http.request.method`, `http.response.status_code`, `db.system`, so dashboards work across services.
- **OTLP**, a wire protocol for sending telemetry.
- The **Collector**, a separate process that receives, processes (batches, filters, samples, redacts) and exports telemetry to one or more backends.

Instrument with OTel once and you can change backends without re-instrumenting code.

### Sampling

Recording every span of every request is usually too expensive. Two strategies:

- **Head sampling:** decide at the start of the trace (for example keep 1%), and propagate the decision in the `sampled` flag so all services agree. Cheap, but it decides before knowing whether the request will be slow or fail.
- **Tail sampling:** buffer all spans of a trace in the Collector until it completes, then keep it if it matches rules (any error, latency over 1 s, or a 1% random sample of the rest). Captures the interesting traces, at the cost of buffering memory and needing all spans of a trace to reach the same Collector instance.

### Dashboards and alerting on symptoms

Good dashboards follow the request path: a top row of SLIs and RED metrics for the user-facing entry point, then one row per dependency, then USE metrics for key resources. Show percentiles from histograms, not averages, and mark deploys on the time axis.

Alert on **symptoms** that users feel (SLO burn rate, error ratio, latency SLI), not on **causes** (CPU at 85%, one pod restarted). Cause-based signals belong on dashboards and in tickets. Every page should be actionable, urgent and tied to user impact; anything else trains people to ignore pages.

## Worked example

A platform has 60 services handling 10,000 requests per second at the edge. An average request creates 25 spans. An average span with attributes is 600 bytes. Each request produces 2 log lines of 400 bytes each in steady state.

**Trace volume, unsampled.** `10,000 rps × 25 spans × 600 B = 150,000,000 B/s = 150 MB/s`. Per day: `150 MB/s × 86,400 s ≈ 12.96 TB/day`. Stored for 7 days: about 91 TB. Too much for most budgets.

**With head sampling at 1%.** `12.96 TB × 0.01 ≈ 130 GB/day`. But the error rate is 0.2%, so 20 failing requests per second, and a 1% head sample keeps only about 0.2 of them per second, roughly 12 failing traces per minute, chosen at random.

**With tail sampling.** Keep 100% of errors (20 rps), 100% of requests over 1 s (say 0.5%, 50 rps), and 1% of the rest (about 99 rps). Kept traces: about 169 per second, `169 × 25 × 600 B ≈ 2.5 MB/s ≈ 219 GB/day`. Roughly 1.7× the head-sampled cost, but it contains every error and every slow request.

**Collector buffering.** If traces complete within 10 s, the tail-sampling Collector fleet buffers `150 MB/s × 10 s = 1.5 GB` of spans in memory, plus overhead. Spread over 6 Collector instances, about 250 MB each before overhead.

**Logs.** `10,000 × 2 × 400 B = 8 MB/s ≈ 691 GB/day`. Dropping debug-level success logs and keeping one structured log line per request halves it to about 346 GB/day.

**Metric cardinality.** A latency histogram with 12 buckets has 14 series per label set (12 buckets + `_sum` + `_count`). With labels `service` (60), `route` (avg 15 per service, so 900 service-route pairs), `status_class` (5) and `pod` (avg 8 per service): `900 × 5 × 8 × 14 = 504,000` series. Dropping `pod` from the histogram (keep it on a simple request counter for debugging) cuts it to `63,000` series.

## Trade-offs and failure modes

| Signal | Answers | Cost driver | Failure mode |
|---|---|---|---|
| Metrics | Is something wrong? How much? Trend? | Number of series (cardinality) | Label explosion takes down the metrics backend |
| Logs | What exactly happened in this event? | Bytes per event × volume | Unstructured text, missing IDs, secrets in logs |
| Traces | Where did this request spend time? | Spans × sampling rate | Broken context at async hops; sampling misses rare errors |
| Head sampling | Cheap trace volume control | Low | Drops most error traces |
| Tail sampling | Keeps interesting traces | Collector memory, routing by trace ID | Collector overload under traffic spikes |

## Common mistakes

- Logging unstructured strings with no request or trace ID.
- Putting user IDs, request IDs or raw URLs into metric labels.
- Averaging percentiles across instances instead of aggregating histograms.
- Losing trace context across queues, thread pools or async callbacks.
- Paging on CPU, memory or disk usage that has no user impact.
- Building dashboards with 80 panels and no top-level SLI row.
- Instrumenting with a vendor-specific SDK everywhere, making a backend change a rewrite.

## Try it

Write a 30-line Python script that simulates two services in one process. Service A creates a 32-hex trace ID and a 16-hex span ID with `secrets.token_hex`, builds a `traceparent` header, and "calls" service B by passing a dict of headers. Service B parses the header, creates a child span ID, and both print JSON log lines with `trace_id`, `span_id`, `parent_id` and `duration_ms`. Pipe the output through `sort` and confirm you can reconstruct the call tree from the logs alone.

Then use the [failure-injection drill in Lab 11](../labs/11-failure-injection-drill.md) and write down which signal (metric, log or trace) first showed each injected fault.

## Knowledge check

1. Why can you not get a fleet-wide p99 by averaging each pod's p99?

<details><summary>Answer</summary>

Percentiles are not additive; the average of p99s is not the p99 of the combined distribution and can be far off when load or latency differs across pods. Histograms can be summed across pods first, and the percentile estimated from the summed buckets.

</details>

2. A counter has labels `route` (200 values), `status` (6) and `customer_id` (50,000). How many series, and what would you change?

<details><summary>Answer</summary>

Up to `200 × 6 × 50,000 = 60,000,000` series. Remove `customer_id` from the metric and record it as a log field or span attribute instead, leaving 1,200 series.

</details>

3. What do the four fields in `traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01` mean?

<details><summary>Answer</summary>

Version `00`; trace ID (16 bytes as 32 hex characters) shared by every span in the trace; parent ID (8 bytes) of the calling span; trace flags, where `01` means the trace is sampled.

</details>

4. When would you choose tail sampling over head sampling?

<details><summary>Answer</summary>

When you need to keep all error and slow traces while sampling the normal ones heavily. Head sampling decides before the outcome is known, so it drops most rare failures. Tail sampling costs Collector memory and requires routing all spans of a trace to the same Collector.

</details>

5. Classify as RED or USE: connection pool wait time, request error ratio, disk utilisation, request latency histogram.

<details><summary>Answer</summary>

Connection pool wait time: USE (saturation). Request error ratio: RED (errors). Disk utilisation: USE (utilisation). Request latency histogram: RED (duration).

</details>

6. Give one example each of a symptom alert and a cause signal for a checkout service.

<details><summary>Answer</summary>

Symptom: checkout availability SLO burning at more than 14.4× over 1 hour and 5 minutes. Cause: payment service connection pool at 100% saturation. The first pages; the second belongs on a dashboard to guide diagnosis.

</details>

## Summary

- Metrics tell you that something is wrong, traces tell you where, logs tell you exactly what happened; link them with trace IDs.
- Use counters, gauges and histograms correctly; aggregate histograms, never average percentiles.
- RED for services, USE for resources.
- Cardinality multiplies across labels; keep high-cardinality IDs out of metrics.
- W3C Trace Context and OpenTelemetry make tracing portable; propagate context across every hop including queues.
- Sample traces deliberately (tail sampling keeps errors) and alert on symptoms, not causes.

## Further reading

- [OpenTelemetry documentation](https://opentelemetry.io/docs/) — concepts, SDKs, semantic conventions, the Collector and sampling.
- [W3C Trace Context recommendation](https://www.w3.org/TR/trace-context/) — the exact `traceparent` and `tracestate` header format.
- [Sigelman et al., Dapper, a Large-Scale Distributed Systems Tracing Infrastructure (Google, 2010)](https://research.google/pubs/dapper-a-large-scale-distributed-systems-tracing-infrastructure/) — the paper that shaped modern tracing and sampling.
- [Brendan Gregg: The USE Method](https://www.brendangregg.com/usemethod.html) — the primary description of utilisation, saturation and errors.
- [Google SRE book, chapter 6: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/) — golden signals and symptom-versus-cause alerting.
- [Prometheus documentation: Metric types and histograms](https://prometheus.io/docs/concepts/metric_types/) — counters, gauges, histograms and their trade-offs.

## Next

Continue with [Resilience and disaster recovery](../lessons/21-resilience-and-disaster-recovery.md). See telemetry pipelines designed at scale in the [metrics and log ingestion case study](../case-studies/14-metrics-and-log-ingestion.md), and use your signals in [Lab 11: Failure-injection drill](../labs/11-failure-injection-drill.md).
