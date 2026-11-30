---
title: "Observability"
slug: "22-observability"
number: 22
module: "production"
summary: "Metrics, logs and traces, cardinality, alerting on symptoms and burn rates, and debugging unknown failures."
objectives:
  - "Choose metrics, logs and traces for a service"
  - "Design alerts on symptoms and SLO burn rate"
  - "Use a trace to find where latency goes"
prerequisites: ["21-reliability-slos-and-error-budgets"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Site Reliability Workbook: Alerting on SLOs"
    url: "https://sre.google/workbook/alerting-on-slos/"
  - title: "Site Reliability Engineering: Monitoring Distributed Systems"
    url: "https://sre.google/sre-book/monitoring-distributed-systems/"
  - title: "W3C Trace Context"
    url: "https://www.w3.org/TR/trace-context/"
  - title: "OpenTelemetry documentation: Concepts"
    url: "https://opentelemetry.io/docs/concepts/"
  - title: "OpenTelemetry documentation: Sampling"
    url: "https://opentelemetry.io/docs/concepts/sampling/"
  - title: "Prometheus: Metric and label naming"
    url: "https://prometheus.io/docs/practices/naming/"
  - title: "Brendan Gregg: The USE Method"
    url: "https://www.brendangregg.com/usemethod.html"
---

## Why this matters

A checkout service handles 1,000 requests per second (illustrative scenario). At 02:10 on a Saturday, 2% of payments start failing. Nobody is paged: CPU is at 35%, memory is flat, every host check is green. The first signal is a support ticket ninety minutes later.

The next week the pager fires eleven times in one night: a disk at 85%, a restarted pod, a queue briefly over 1,000 messages. None of these hurt a single user. By Wednesday the on-call engineer has muted the channel.

Both failures have one root. The team measured machines instead of what users feel, and alerted on causes instead of symptoms. This lesson covers which signal answers which question, why one innocent label can multiply your metrics bill a thousandfold, how to page on the speed you spend error budget (lesson 21), and how a trace shows where 1.8 seconds went.

## Mental model

Think of a production system as a hospital patient. **Metrics** are the vital signs monitor: cheap, always on, good at saying "something is wrong now". **Logs** are the nurse's notes: detailed records of individual events. **Traces** are the scan: they follow one request through every organ and show where it got stuck. You watch the vitals, an alarm fires on a symptom, then you zoom in.

```mermaid
flowchart LR
  U["Users"] --> S["Services"]
  S --> M["Metrics: counts and latency"]
  S --> L["Logs: individual events"]
  S --> T["Traces: one request end to end"]
  M --> A["Alert on symptoms"]
  A --> H["On-call engineer"]
  H --> T
  H --> L
  T --> F["Root cause"]
  L --> F
```

Notice the direction of travel. Alerts come from metrics, which are cheap to evaluate every few seconds. Diagnosis moves to traces and logs, which carry detail. A system is *observable* when an engineer can answer a new question about it, one nobody predicted, without shipping new code.

## The three signals and when to use each

### Metrics

A metric is a numeric measurement aggregated over time, identified by a name and a set of labels. `http_requests_total{route="/checkout", code="500"}` is a counter that only goes up. A dashboard computes a rate from it, such as "12 errors per second over the last 5 minutes".

Metrics store one number per time series per interval, however many requests happened. A service at 1,000 req/s and one at 1,000,000 req/s cost the same to record if the labels match. That makes metrics right for alerting, dashboards and trends. Use **counters** (requests, errors; query their rate), **gauges** (queue depth) and **histograms** (durations in buckets). Histograms from many instances can be merged into a fleet percentile; precomputed percentiles cannot be averaged.

The weakness: aggregation throws away detail. A histogram says p99 rose to 1.8 seconds, not which customer or query caused it.

### Logs

A log records one event. Write **structured logs**: one JSON object per line with consistent fields such as `trace_id`, `route`, `status` and `duration_ms`. Free text is hard to search and impossible to aggregate.

Logs keep full detail, so they are expensive. Illustrative: 5,000 req/s × one 1 KB line = 5 MB/s, or 432 GB per day before indexing. Common controls: keep every error and slow request, sample fast successes (say 1%), and keep hot storage short.

### Traces

A trace records one request's path as a tree of **spans**. Each span is one unit of work (a handler, a query, a call to another service) with a start, a duration, a parent and attributes. All spans share a **trace ID**. Traces answer "where did the time go?" and "which dependency failed?" across services, which metrics and per-service logs cannot do alone.

### RED and USE: what to measure

| Method | Applies to | Signals | Question it answers |
|---|---|---|---|
| RED | Request-driven services | Rate, Errors, Duration | Are users being served well? |
| USE | Resources (CPU, disk, pools, queues) | Utilisation, Saturation, Errors | Is a resource the bottleneck? |
| Four golden signals | Any user-facing system | Latency, traffic, errors, saturation | Combined view from the Google SRE book |

RED (popularised by Tom Wilkie) describes what users experience; alert on it. USE (Brendan Gregg) describes what resources experience; use it while diagnosing. A saturated connection pool explains a latency symptom, but is not worth waking someone if users are fine.

## Cardinality: the hidden cost of labels

### Why labels multiply

Each unique combination of label values is a separate **time series**. The series count for one metric is the product of each label's distinct values. This **cardinality** drives memory, storage and, in hosted products, the bill. Illustrative latency histogram:

| Label | Distinct values |
|---|---|
| `route` | 200 |
| `method` | 4 |
| `status_class` (2xx, 3xx, 4xx, 5xx, other) | 5 |
| `instance` | 50 |

Combinations: 200 × 4 × 5 × 50 = 200,000. With 12 buckets plus `_sum` and `_count`, each is 14 series: **2.8 million series** for one metric. Many combinations never occur, so this is an upper bound. If each active series costs roughly 3 KB of memory (an illustrative assumption), that is about 8.4 GB. Add `user_id` with 1 million values and the bound becomes 2.8 trillion; even a sliver of that exhausts the backend.

### How to keep cardinality in check

- **Never put unbounded values in labels:** user IDs, email addresses, request IDs, full URLs with IDs in the path, or error messages. Put them in logs and span attributes instead.
- **Normalise routes:** record `/orders/{id}`, not `/orders/83127`.
- **Coarsen values:** `status_class` instead of every status code, if the alert does not need the detail.
- **Aggregate before storing:** most alerts do not need `instance`. A recording rule or collector processor can sum it away. Dropping `instance` from the histogram above cuts it from 2.8 million to 56,000 series (4,000 combinations × 14).

Rule of thumb: metrics answer questions about many requests, so labels need few values. Questions about one request belong in traces and logs, which store events, not series.

> [!WARNING]
> A one-line label change can take down monitoring during the incident you need it for. Enforce a series limit in the pipeline.

## Alerting on symptoms and burn rate

### Symptoms, not causes

A page should mean: users are hurting, or soon will be, and a human must act now. Disk at 85%, a restarted pod or high CPU are causes that may never hurt users; paging on them trains people to ignore the pager. Page on **symptoms** measured close to the user, ideally your SLO's SLIs. Send cause-level risks (disk full in 4 days, certificate expiring in 14) to tickets.

### What burn rate means

A 99.9% SLO over 30 days gives an error budget of 0.1% of requests. **Burn rate** is how fast you spend it relative to the pace that uses exactly all of it by the end of the window.

- Burn rate 1: error ratio 0.1%. The budget runs out in exactly 30 days.
- Burn rate 10: error ratio 1%. The budget runs out in 3 days.
- Burn rate 1000: error ratio 100%. The budget runs out in 43.2 minutes.

Burn rate = observed error ratio ÷ (1 − SLO). Budget consumed in a window = burn rate × window length ÷ SLO period.

Naive alerts fail. "Error ratio above 0.1% over 5 minutes" fires on every blip. A single long window detects slowly and keeps firing long after a fix.

### Multi-window, multi-burn-rate alerts

The Google SRE workbook recommends several burn-rate thresholds, each with a long window that measures significance and a short window that confirms the problem is still happening. For 99.9% over 30 days (720 hours):

| Severity | Long window | Short window | Burn rate | Error ratio threshold | Budget consumed when it fires |
|---|---|---|---|---|---|
| Page | 1 hour | 5 minutes | 14.4 | 1.44% | 14.4 × 1 h ÷ 720 h = 2% |
| Page | 6 hours | 30 minutes | 6 | 0.6% | 6 × 6 h ÷ 720 h = 5% |
| Ticket | 3 days | 6 hours | 1 | 0.1% | 1 × 72 h ÷ 720 h = 10% |

Row one reads: "the last hour burned at 14.4 times the sustainable pace, we lost 2% of the month's budget, and at this pace it is all gone in 50 hours". That deserves a page. Row two catches a slower leak (6x empties the budget in 5 days). Row three catches a drip that matters this week, not tonight.

The short window, one twelfth of the long one, asks "is it still burning?" Without it, a 1-hour window keeps firing for up to an hour after a fix. Requiring both lets the alert reset within minutes.

```mermaid
flowchart TD
  E["Error ratio from SLI"] --> W1{"1h and 5m both above 1.44%?"}
  W1 -->|yes| P["Page"]
  W1 -->|no| W2{"6h and 30m both above 0.6%?"}
  W2 -->|yes| P
  W2 -->|no| W3{"3d and 6h both above 0.1%?"}
  W3 -->|yes| K["Ticket"]
  W3 -->|no| N["No alert"]
```

Notice that each lower row catches problems too slow for the row above, and that only the first two wake a person.

Detection time = ((1 − SLO) ÷ error ratio) × window × burn rate. A total outage: (0.001 ÷ 1) × 60 min × 14.4 = 0.86 minutes, about 52 seconds. A 2% error ratio: (0.001 ÷ 0.02) × 60 × 14.4 = 43.2 minutes. Big fires page fast, small ones slower, and each loses about the same 2% of budget first. A Prometheus-style rule for the two pages:

```yaml
groups:
  - name: checkout-slo
    rules:
      - record: job:slo_errors_per_request:ratio_rate5m
        expr: |
          sum by (job) (rate(http_requests_total{job="checkout", code=~"5.."}[5m]))
          /
          sum by (job) (rate(http_requests_total{job="checkout"}[5m]))
      # Repeat the recording rule for 30m, 1h, 6h windows.
      - alert: CheckoutErrorBudgetBurn
        expr: |
          (job:slo_errors_per_request:ratio_rate1h{job="checkout"} > (14.4 * 0.001)
           and job:slo_errors_per_request:ratio_rate5m{job="checkout"} > (14.4 * 0.001))
          or
          (job:slo_errors_per_request:ratio_rate6h{job="checkout"} > (6 * 0.001)
           and job:slo_errors_per_request:ratio_rate30m{job="checkout"} > (6 * 0.001))
        labels:
          severity: page
```

Two caveats. Low traffic breaks the maths: at 10 requests per hour, one failure is a 10% error ratio. Add synthetic traffic or a minimum request count. Latency SLOs work the same way, with "fraction of requests slower than 300 ms" as the SLI. The course lab 08-slo-burn-rate simulates these windows.

## OpenTelemetry and distributed tracing

### What OpenTelemetry is

OpenTelemetry (OTel) is a vendor-neutral CNCF standard for producing and moving telemetry. Four parts matter:

- **API:** what code calls to create spans and metrics. Libraries depend only on it, so they add no vendor lock-in.
- **SDK:** the implementation configured at startup: samplers, batching, `service.name`, exporters.
- **OTLP:** the wire protocol for traces, metrics and logs, over gRPC (default port 4317) or HTTP (4318).
- **Collector:** a process that receives, batches, filters, redacts, samples and exports telemetry.

```mermaid
flowchart LR
  A["App + OTel SDK"] -->|OTLP| C["Collector"]
  B["Other service + SDK"] -->|OTLP| C
  C --> P["Processors: batch, filter, sample"]
  P --> M["Metrics backend"]
  P --> T["Trace backend"]
  P --> L["Log backend"]
```

The collector is the lever: change backends, drop a bad label or redact personal data in one place, without redeploying services.

### Context propagation

Every hop must know its trace. Services pass context in the **W3C Trace Context** `traceparent` header: version, 16-byte trace ID, 8-byte parent span ID and flags (including "sampled"), in hex:

```text
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
```

A `tracestate` header carries vendor data; W3C Baggage carries application key-value pairs such as a tenant ID.

```mermaid
sequenceDiagram
  participant G as Gateway
  participant C as Checkout
  participant P as Payments
  G->>C: POST /checkout with traceparent (trace T, parent span g1)
  C->>P: POST /charge with traceparent (trace T, parent span c1)
  P-->>C: 200 OK
  C-->>G: 200 OK
```

Notice the trace ID stays fixed while the parent span ID changes, so the backend can rebuild the tree. For queues, put context in message headers. A hop that drops the header splits the trace into pieces.

### Sampling: head versus tail

At 1,000 req/s with 30 spans each, full tracing is 30,000 spans per second.

- **Head sampling** decides at the root, usually from the trace ID (keep 5%). The `sampled` flag makes every service agree. Cheap, but blind: it keeps only 5% of errors too.
- **Tail sampling** decides after the trace completes, in the collector: "keep every error, every trace over 1 s, and 2% of the rest". The collector must buffer spans, and all spans of a trace must reach the same instance, usually via a tier that routes by trace ID.

**Exemplars** link signals: a histogram bucket stores a sample trace ID, so you can click from a latency spike into a matching trace.

### Reading a trace to find latency

Follow the **critical path**: the chain of spans where any speed-up shortens the request. A span running in parallel with a longer sibling is off it. Look for: (1) one long leaf, a slow query or dependency; (2) many short spans in sequence, such as N+1 queries; (3) gaps inside a parent, meaning local work (CPU, locks, garbage collection) or missing instrumentation.

## Worked example

Illustrative setup: checkout averages 1,000 req/s, with a 99.9% availability SLO over 30 days and a latency SLO of 99% of requests under 800 ms.

**Step 1: budget.** 1,000 req/s × 2,592,000 s in 30 days = 2.592 billion requests. Budget = 0.1% = 2.592 million failed requests.

**Step 2: an incident.** At 02:10 a payment dependency rejects 2% of calls and checkout returns 500. Burn rate = 2% ÷ 0.1% = 20.

**Step 3: which alert fires, and when?**

- 1-hour/5-minute page (threshold 1.44%): the 5-minute window crosses 1.44% within a few minutes. The 1-hour average crosses 1.44% after 1.44 ÷ 2 × 60 = 43.2 minutes. The page fires at about 02:53.
- 6-hour/30-minute page (threshold 0.6%): fires after 0.6 ÷ 2 × 360 = 108 minutes. The first rule wins.
- Budget lost at page time: 20 × 43.2 min ÷ 43,200 min = 2%, about 51,840 failed requests.

```anim
{
  "type": "table",
  "title": "Which page fires at a 2% error ratio",
  "columns": ["Rule", "Threshold", "Fires after", "Outcome"],
  "frames": [
    { "rows": [["1 h and 5 m", "1.44%", "-", "waiting"], ["6 h and 30 m", "0.6%", "-", "waiting"]], "caption": "At 02:10 the error ratio jumps to 2%, a burn rate of 20." },
    { "rows": [["1 h and 5 m", "1.44%", "43.2 min", "page at 02:53"], ["6 h and 30 m", "0.6%", "-", "waiting"]], "highlightRows": [0], "caption": "The 1-hour average crosses 1.44% after 43.2 minutes and pages." },
    { "rows": [["1 h and 5 m", "1.44%", "43.2 min", "page at 02:53"], ["6 h and 30 m", "0.6%", "108 min", "too late"]], "highlight": [[1, 2]], "caption": "The 6-hour rule would need 108 minutes, so the first rule wins." }
  ]
}
```

Notice that the page arrives after about 2% of the budget is gone, as the alert table promised.

**Step 4: a slower leak.** At 0.5% errors (burn rate 5), neither page fires (thresholds 1.44% and 0.6%). The ticket fires after (0.001 ÷ 0.005) × 4,320 min = 864 minutes (14.4 hours), having spent 5 × 864 ÷ 43,200 = 10% of budget. Nobody wakes for a leak that needs 6 days to empty the budget.

**Step 5: diagnose with a trace.** The engineer clicks an exemplar on the error graph and opens this trace (durations illustrative):

| Span | Service | Duration | Notes |
|---|---|---|---|
| POST /checkout | gateway | 1,820 ms | root |
| authenticate | auth | 22 ms | fine |
| build_order | checkout | 1,760 ms | on critical path |
| SELECT price (×40 sequential) | checkout to DB | 40 × 31 ms = 1,240 ms | N+1 queries |
| charge | payments | 430 ms | includes 2 retries |
| (gap inside build_order) | checkout | 90 ms | local work |

The errors come from the payments span: `retry.count=2` and a 503 from the provider. Separately, 40 sequential price lookups threaten the latency SLO; one batched query (about 35 ms, illustrative) would cut build_order to about 555 ms.

```anim
{
  "type": "bars",
  "title": "Span durations in the checkout trace",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "POST /checkout", "value": 1820 }], "caption": "The root span shows the whole request took 1,820 ms." },
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 1760 }, { "label": "charge", "value": 430 }], "highlight": ["build_order"], "caption": "Of the children, build_order dominates at 1,760 ms." },
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 1760 }, { "label": "charge", "value": 430 }, { "label": "SELECT price x40", "value": 1240 }, { "label": "gap", "value": 90 }], "highlight": ["SELECT price x40"], "caption": "Inside it, 40 sequential 31 ms lookups take 1,240 ms." },
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 555 }, { "label": "charge", "value": 430 }, { "label": "batched SELECT", "value": 35 }, { "label": "gap", "value": 90 }], "highlight": ["build_order", "batched SELECT"], "caption": "One batched query of about 35 ms would cut build_order to about 555 ms." }
  ]
}
```

Notice that the long leaf sits on the critical path, so shrinking it shrinks the request, while authenticate barely matters.

**Step 6: confirm with logs.** Filtering logs by `trace_id` shows the provider's error body: a rate limit. That one-off detail belongs in logs, never in a metric.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Metrics-first with RED | Cheap, fast alerting, long retention | No per-request detail; label limits | Always, as the alerting base |
| Full structured logs | Complete detail per event | Volume cost; slow broad queries | Errors, audits, low-volume services |
| Sampled logs | Big cost cut | Missing events for rare cases | High-volume success paths |
| Head-sampled traces | Simple, low overhead | Misses most rare errors and outliers | Starting out; very high volume |
| Tail-sampled traces | Keeps errors and slow traces | Collector memory; trace-ID routing tier | Mature systems with clear policies |
| Multi-window burn-rate alerts | High precision and recall, fast reset | More rules; needs enough traffic | Any service with an SLO |
| Cause-based alerts (CPU, disk) | Early warning of known risks | Noise if paged; misses unknown failures | Tickets and dashboards, not pages |

Failure modes to plan for:

- **Monitoring shares fate with the system.** An outage in the same cluster blinds you. Run alerting independently and probe the user journey externally.
- **Cardinality explosion.** One new label overloads the backend. Enforce per-metric series limits.
- **Broken propagation.** A proxy that drops `traceparent` splits traces. Test propagation across every hop in CI.
- **Alert fatigue.** Track pages per shift; delete alerts that never needed action.
- **Personal data in telemetry.** Logs and spans leak emails or tokens. Redact in the collector.

## Common mistakes

- **Paging on CPU, memory or disk:** users may be fine, so engineers learn to ignore pages. Page on SLO symptoms; send resource warnings to tickets.
- **Putting IDs in metric labels:** each unique value creates a new series and can multiply cost a thousandfold. Keep IDs in logs and span attributes.
- **Averaging percentiles across hosts:** the average of p99s is not the fleet p99. Record histograms and compute percentiles from merged buckets.
- **Alerting on a single short window:** a 5-minute threshold at the SLO error rate pages on every blip. Use burn-rate thresholds with a long and a short window.
- **Logging free text:** you cannot filter or aggregate it reliably. Emit structured logs with a `trace_id` field on every line.
- **Head sampling at 1% and expecting to find rare errors:** 99% of failing traces are thrown away. Add tail-sampling policies that keep errors and slow requests.
- **Instrumenting only your own services:** the slow part is often a database, cache or third-party call. Use client-library instrumentation so dependency calls produce spans.

## In an interview

It appears near the end of a design question: "How would you know this works?" A weak answer lists tools. A strong answer:

- Names the user-facing SLIs for the main journey (error ratio, latency percentile) and ties them to an SLO.
- Explains RED metrics per service, USE for key resources, structured logs with trace IDs, and distributed tracing with propagated context.
- Describes paging on burn rate with a long and short window, and sending cause-based conditions to tickets.
- Mentions cardinality limits and sampling as the two cost controls.
- Keeps alerting independent of the system it watches.

Likely follow-ups:

1. **"Why not alert when errors exceed the SLO rate?"** A 5-minute blip at 0.2% spends almost no budget. Burn-rate windows scale alerts to budget at risk.
2. **"A span has a gap. What is it?"** Uninstrumented local work: CPU, lock or pool waits, garbage collection. Add spans or profile.
3. **"How do you cut tracing cost without losing errors?"** Tail sampling that keeps errors and outliers plus a low baseline, routed by trace ID.

## Practice

1. A service has a 99.95% availability SLO over 30 days. Compute the error-ratio thresholds for the three rows of the multi-window table (burn rates 14.4, 6 and 1).

> [!TIP]
> **Answer:** Budget = 0.05%. Thresholds: 14.4 × 0.05% = 0.72% (page); 6 × 0.05% = 0.3% (page); 0.05% (ticket). Budget consumed at firing stays 2%, 5% and 10%, because burn rate and window set it, not the SLO.

2. A request-count metric has labels `route` (150 values), `method` (4), `code` (12) and `pod` (80). Estimate the upper bound on series, then propose two changes that cut it by at least 90%.

> [!TIP]
> **Answer:** 150 × 4 × 12 × 80 = 576,000. Aggregating away `pod` gives 7,200 (98.75% cut). Also replacing `code` with a 5-value `status_class` gives 3,000. Keep per-pod health in a separate low-label metric.

3. A checkout trace takes 2.1 s. Its children are: inventory 300 ms and pricing 1,500 ms running in parallel, then payment 250 ms. Which spans are on the critical path, and what is the biggest saving available if you could make inventory instantly fast?

> [!TIP]
> **Answer:** Pricing (1,500 ms) then payment (250 ms), plus a 350 ms uninstrumented gap. Inventory runs beside the longer pricing span, so making it instant saves nothing.

## Recap

- Metrics answer "is something wrong?" cheaply; logs keep per-event detail; traces show where one request spent its time.
- Use RED for services and alert on it; use USE for resources while diagnosing.
- Series count is the product of label value counts. Keep unbounded values out of metric labels.
- Page on user-facing symptoms. Send cause-level warnings to tickets.
- Burn rate = error ratio ÷ error budget fraction. For 99.9% over 30 days, page at 14.4x (1 h and 5 m) and 6x (6 h and 30 m); ticket at 1x (3 d and 6 h).
- OpenTelemetry separates API, SDK, the OTLP protocol and the collector, and propagates context with the W3C `traceparent` header.
- Head sampling is cheap but blind; tail sampling keeps errors and slow traces at the cost of buffering.
- Read traces along the critical path and look for long leaves, sequential loops and gaps.

## Further reading

- [The Site Reliability Workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/): the source of the multi-window, multi-burn-rate design, with each rejected alternative explained.
- [Site Reliability Engineering: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): symptoms versus causes, the four golden signals, and what deserves a page.
- [W3C Trace Context](https://www.w3.org/TR/trace-context/): the exact format of `traceparent` and `tracestate`.
- [OpenTelemetry concepts](https://opentelemetry.io/docs/concepts/) and [sampling](https://opentelemetry.io/docs/concepts/sampling/): signals, the collector, and head versus tail sampling from the project itself.
- [Prometheus: Metric and label naming](https://prometheus.io/docs/practices/naming/): naming rules and the official warning about high-cardinality labels.
- [Brendan Gregg: The USE Method](https://www.brendangregg.com/usemethod.html): a checklist for finding resource bottlenecks.
