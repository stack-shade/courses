---
title: "Observability"
subtitle: "Metrics, logs, traces and burn-rate alerts"
---

<!-- layout: title -->
# Observability
Know when users hurt, then find out why.

???
This lesson is about seeing inside a running system. We will cover the three signals, the cost of labels, how to page on error budget burn, and how to read a trace. By the end you should be able to design the alerting for any service with an SLO.

---

<!-- layout: numbers -->
# Two bad nights
- **90 minutes** before anyone noticed failed payments
- **0 pages** because CPU sat at 35%
- **11 pages** the next week, none affecting users

???
Here is the problem. One night, real failures went unnoticed because every machine looked healthy. A week later, the pager fired eleven times for things no user felt. Both failures come from measuring machines instead of user experience.

---

<!-- layout: diagram -->
# Mental model: vitals, notes and scans
```mermaid
flowchart LR
  S["Services"] --> M["Metrics"]
  S --> L["Logs"]
  S --> T["Traces"]
  M --> A["Alert on symptoms"]
  A --> H["On-call"]
  H --> T
  H --> L
```
Alerts come from metrics; diagnosis moves to traces and logs.

???
Think of metrics as the vital signs monitor, logs as the nurse's notes, and traces as the scan. Metrics are cheap enough to evaluate every few seconds, so alerts come from them. When an alert fires, you zoom into traces and logs for the detail.

---

<!-- layout: compare -->
# Metrics versus logs
## Metrics
- One number per series per interval
- Cost does not grow with traffic
- Best for alerts, dashboards, trends
- Loses per-request detail
## Logs
- One record per event
- Full detail, structured as JSON
- Cost grows with traffic
- Sample successes, keep all errors

???
Metrics store aggregates, so a busy service and a quiet one cost the same if the labels are the same. Logs store every event, so they keep detail but cost scales with traffic. At five thousand requests per second and one kilobyte per line, that is about four hundred thirty-two gigabytes a day.

---

<!-- layout: bullets -->
# Traces
- A trace is a tree of **spans** sharing one trace ID
- Each span: start, duration, parent, attributes
- Answers "where did the time go?" across services
- Design follows Google's Dapper paper: propagate context, sample

???
A trace follows one request across every service it touches. Each span is a unit of work with timing and a parent. That tree is what lets you see which dependency was slow or failed, something metrics and per-service logs cannot show alone.

---

<!-- layout: compare -->
# RED and USE
## RED: services
- **Rate** of requests
- **Errors** per second or ratio
- **Duration** as a histogram
- Alert on these
## USE: resources
- **Utilisation** of CPU, pools, disks
- **Saturation**: queued work
- **Errors** from the resource
- Use these to diagnose

???
RED describes what users experience, so it is what we alert on. USE describes resources like connection pools and disks, so it helps explain a symptom. A saturated pool explains slow requests, but it is not worth a page if users are fine.

---

<!-- layout: numbers -->
# Cardinality multiplies
- **200 × 4 × 5 × 50** route, method, status class, instance
- **200,000** label combinations
- **× 14** series per histogram (12 buckets, sum, count)
- **2.8 million** series for one metric

???
Every unique combination of label values is its own time series. So the count is the product of the number of values per label. One latency histogram with four ordinary labels already reaches two point eight million series as an upper bound.

---

<!-- layout: bullets -->
# Keep labels bounded
- Never label with user IDs, request IDs or raw URLs
- Normalise routes: `/orders/{id}`, not `/orders/83127`
- Coarsen: `status_class` instead of every code
- Aggregate away `instance`: 2.8M becomes 56,000
- High-cardinality fields go in logs and spans

???
The fix is to keep metric labels low in distinct values. Normalise routes, coarsen status codes, and sum away labels the alert does not need. Dropping the instance label alone takes our histogram from two point eight million series to fifty-six thousand.

---

<!-- layout: statement -->
# Page on symptoms, ticket on causes
A page means users hurt now and a human must act.

???
High CPU or a full-ish disk might never hurt a user. Paging on them creates noise, and noise trains people to ignore the pager. Page on the user-facing SLIs, the same ones in your SLO, and route cause-level warnings to a ticket queue.

---

<!-- layout: numbers -->
# Burn rate for a 99.9% SLO
- **0.1%** error budget over 30 days
- **1x** = 0.1% errors, budget lasts 30 days
- **10x** = 1% errors, budget lasts 3 days
- **1000x** = total outage, gone in 43.2 minutes

???
Burn rate is the error ratio divided by the budget fraction. A burn rate of one spends the budget exactly over the month. A total outage burns a thousand times faster and empties the month's budget in about forty-three minutes.

---

<!-- layout: numbers -->
# Multi-window, multi-burn-rate (SRE workbook)
- **14.4x** over 1 h and 5 m: page, 2% of budget spent
- **6x** over 6 h and 30 m: page, 5% spent
- **1x** over 3 d and 6 h: ticket, 10% spent

???
This is the design from the Google SRE workbook. Each row has a long window that measures how much budget is at risk and a short window, one twelfth as long, that checks the problem is still happening. The short window lets the alert clear within minutes of a fix.

---

<!-- layout: code -->
# The page rule
```yaml
- alert: CheckoutErrorBudgetBurn
  expr: |
    (job:slo_errors_per_request:ratio_rate1h > (14.4 * 0.001)
     and job:slo_errors_per_request:ratio_rate5m > (14.4 * 0.001))
    or
    (job:slo_errors_per_request:ratio_rate6h > (6 * 0.001)
     and job:slo_errors_per_request:ratio_rate30m > (6 * 0.001))
  labels:
    severity: page
```

???
Here is the rule in Prometheus style. Recording rules compute the error ratio over each window. Both windows in a pair must exceed the same threshold. Watch out for low-traffic services, where a single failure looks like a huge burn rate.

---

<!-- layout: diagram -->
# OpenTelemetry pipeline
```mermaid
flowchart LR
  A["App + SDK"] -->|OTLP| C["Collector"]
  B["Service + SDK"] -->|OTLP| C
  C --> M["Metrics store"]
  C --> T["Trace store"]
  C --> L["Log store"]
```
API in code, SDK configures, OTLP moves data, collector routes it.

???
OpenTelemetry splits concerns. Libraries call the API, the application configures the SDK, data travels over OTLP, and the collector batches, filters, redacts and samples before exporting. The collector is where you change backends or drop a bad label without redeploying services.

---

<!-- layout: code -->
# Context propagation
```text
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
             version-trace id (16 bytes)-parent span id (8 bytes)-flags
```

???
Every hop passes the W3C traceparent header. The trace ID stays the same through the whole request, while the parent span ID changes at each hop so the tree can be rebuilt. Any proxy or queue that drops this header breaks the trace into pieces.

---

<!-- layout: anim -->
# One trace ID, new parent at each hop

```anim
{
  "type": "sequence",
  "title": "traceparent across three services",
  "participants": ["Gateway", "Checkout", "Payments"],
  "messages": [
    { "from": "Gateway", "to": "Checkout", "label": "POST /checkout (T, parent g1)", "caption": "The gateway sends trace T with its span g1 as parent." },
    { "from": "Checkout", "to": "Payments", "label": "POST /charge (T, parent c1)", "caption": "Checkout keeps trace T and sets its own span c1 as parent." },
    { "from": "Payments", "to": "Checkout", "label": "200 OK", "caption": "Payments replies; every span carries trace T." },
    { "from": "Checkout", "to": "Gateway", "label": "200 OK", "caption": "The backend rebuilds the tree from the parent span IDs." }
  ]
}
```

The trace ID is fixed; the parent span ID changes.

???
The gateway starts trace T and passes its span g1 as the parent. Checkout keeps the same trace ID but sends its own span c1 as the parent when it calls payments. The responses come back, and the backend joins every span with the same trace ID into one tree. If any hop dropped the header, the trace would split here.

---

<!-- layout: compare -->
# Head versus tail sampling
## Head
- Decide at the root, from the trace ID
- Cheap and consistent across services
- Blind: drops most rare errors
## Tail
- Decide after the trace completes
- Keep all errors and slow traces
- Needs buffering and trace-ID routing

???
Head sampling is simple but cannot know which requests will fail. Tail sampling, usually in the collector, keeps exactly the traces you care about. Its cost is memory and the need to route every span of a trace to the same collector.

---

<!-- layout: bullets -->
# Reading a trace
- Follow the **critical path**, ignore shorter parallel siblings
- One long leaf: slow query or dependency
- Many short spans in a row: N+1 loop
- Gaps inside a span: local work or missing spans
- Example: 40 × 31 ms lookups = 1,240 ms of 1,820 ms

???
To find where latency goes, follow the chain of spans that sets the total duration. In our example, forty sequential price lookups took over a second of a one point eight second request. Batching them into one query is the fix.

---

<!-- layout: anim -->
# Where the 1.8 seconds went

```anim
{
  "type": "bars",
  "title": "Span durations in the checkout trace",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 1760 }, { "label": "charge", "value": 430 }], "highlight": ["build_order"], "caption": "build_order takes 1,760 ms of the 1,820 ms request." },
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 1760 }, { "label": "charge", "value": 430 }, { "label": "SELECT price x40", "value": 1240 }], "highlight": ["SELECT price x40"], "caption": "Inside it, 40 sequential lookups take 1,240 ms." },
    { "bars": [{ "label": "POST /checkout", "value": 1820 }, { "label": "authenticate", "value": 22 }, { "label": "build_order", "value": 555 }, { "label": "charge", "value": 430 }, { "label": "batched SELECT", "value": 35 }], "highlight": ["build_order"], "caption": "One batched query cuts build_order to about 555 ms." }
  ]
}
```

Fix the long leaf on the critical path.

???
The root span says the request took one point eight two seconds. Almost all of it sits under build_order. Drilling in, forty sequential price lookups of thirty-one milliseconds each add up to one point two four seconds. A single batched query of about thirty-five milliseconds would cut build_order to about five hundred and fifty-five milliseconds.

---

<!-- layout: quiz -->
# A 2% error ratio hits a 99.9% SLO. Which alert pages first?
- The 3-day ticket rule
- The 6 h and 30 m rule, after 108 minutes
- The 1 h and 5 m rule, after about 43 minutes (correct)
- None, 2% is below every threshold

???
Burn rate is twenty. The one-hour average reaches the 1.44 percent threshold after forty-three point two minutes, so that rule pages first. The six-hour rule would take one hundred and eight minutes.

---

<!-- layout: recap -->
# Recap
- Metrics alert, traces and logs explain
- Series = product of label values; keep labels bounded
- Page on symptoms with multi-window burn rates
- OpenTelemetry: API, SDK, OTLP, collector, `traceparent`
- Tail sampling keeps the errors head sampling drops

???
Metrics tell you something is wrong; traces and logs tell you why. Watch label cardinality. Page on how fast you spend error budget, using paired windows. Instrument with OpenTelemetry and propagate context on every hop.
