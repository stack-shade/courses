---
title: "Monitoring, logging and alerting"
slug: "28-monitoring-logging-and-alerting"
number: 28
module: "production"
summary: "Metrics tell you that something is wrong, logs tell you what happened, traces tell you where: collect all three, choose what to measure with RED and USE, and page people only for symptoms users feel."
objectives:
  - "Instrument a service with metrics, structured logs and traces"
  - "Query metrics with PromQL and build a RED and USE dashboard"
  - "Write alerts on symptoms, not causes, using error rates and burn rates"
prerequisites: ["27-kubernetes-in-practice", "09-memory-cpu-and-performance"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Prometheus docs: Overview"
    url: "https://prometheus.io/docs/introduction/overview/"
  - title: "Prometheus docs: Querying basics"
    url: "https://prometheus.io/docs/prometheus/latest/querying/basics/"
  - title: "Prometheus docs: Alerting practices"
    url: "https://prometheus.io/docs/practices/alerting/"
  - title: "Google SRE book: Monitoring Distributed Systems"
    url: "https://sre.google/sre-book/monitoring-distributed-systems/"
  - title: "Google SRE workbook: Alerting on SLOs"
    url: "https://sre.google/workbook/alerting-on-slos/"
  - title: "Brendan Gregg: The USE Method"
    url: "https://www.brendangregg.com/usemethod.html"
---

## Why this matters

A checkout service runs on 20 pods. On a Saturday, a new release ships with a bug that makes 1 in 25 payment requests fail. Users see "Something went wrong" and give up. Nothing pages anyone. The CPU graph is flat, memory is flat, every pod passes its probes. The team finds out on Monday from a support ticket and a revenue report showing 4% fewer orders over the weekend.

The same team also has 60 alerts on CPU, memory, disk and queue length. Most nights, three or four fire. Each one is checked, found harmless and acknowledged. Engineers on call have learned to ignore their pagers.

Both failures are monitoring failures. The team measured the machines, not the users' experience, and they alerted on causes ("CPU is high") instead of symptoms ("checkout is failing"). This lesson fixes both: what to collect, how to query it, and when to wake someone up.

## Mental model

Observability rests on three kinds of signal. Each answers a different question, at a different cost.

```mermaid
flowchart LR
    S[Your service] --> M["Metrics: numbers over time"]
    S --> L["Logs: one record per event"]
    S --> T["Traces: one request across services"]
    M --> Q1["Is something wrong? How much?"]
    L --> Q2["What exactly happened?"]
    T --> Q3["Where did the time or error come from?"]
```

Notice the order of questions. In practice you go left to right during an incident: a metric-based alert says *something is wrong*, a trace or a dashboard narrows *where*, and logs explain *what*.

| Signal | Unit of data | Cost grows with | Good at | Weak at |
|---|---|---|---|---|
| Metrics | A number per time series per scrape | Number of distinct series | Trends, rates, percentiles, alerting | Explaining one specific request |
| Logs | A text or JSON record per event | Number of events and their size | Detail for one event or user | Aggregates over billions of events |
| Traces | A tree of timed spans per request | Requests traced, so usually sampled | Latency across service hops | Cheap complete coverage |

## Metrics and the Prometheus pull model

A **metric** is a named number measured over time. Each distinct combination of a metric name and its **labels** (key-value pairs) is a **time series**: a list of (timestamp, value) samples.

Prometheus, the open-source monitoring system that most Kubernetes setups use, collects metrics by **pulling**. Each service exposes its current values as plain text on an HTTP endpoint, usually `/metrics`. Prometheus **scrapes** every target on a fixed interval, often 15 to 60 seconds, stores the samples in its time-series database, and evaluates rules over them.

```mermaid
flowchart LR
    D["Service discovery (Kubernetes API)"] --> P[Prometheus]
    A["web pods /metrics"] -->|"scraped every 15 s"| P
    N["node exporter /metrics"] -->|"scraped"| P
    P --> R["Recording and alerting rules"]
    R --> AM[Alertmanager]
    AM --> PG["Pager, chat"]
    P --> G["Dashboards"]
```

Notice where the arrows start. Prometheus finds targets through service discovery and reaches out to them; the services do not need to know where Prometheus is. Pull has practical benefits: a target that stops answering produces an `up == 0` series you can alert on, and you can open `/metrics` in a browser to see exactly what is exposed. For short batch jobs that end before a scrape, Prometheus offers a separate Pushgateway.

### What the endpoint returns

Here is part of what a web service might expose:

```text
# HELP http_requests_total Total HTTP requests handled.
# TYPE http_requests_total counter
http_requests_total{route="/api/orders",status="200"} 10423
http_requests_total{route="/api/orders",status="500"} 17
# HELP http_request_duration_seconds Request latency.
# TYPE http_request_duration_seconds histogram
http_request_duration_seconds_bucket{route="/api/orders",le="0.1"} 9800
http_request_duration_seconds_bucket{route="/api/orders",le="0.5"} 10350
http_request_duration_seconds_bucket{route="/api/orders",le="+Inf"} 10440
http_request_duration_seconds_sum{route="/api/orders"} 812.4
http_request_duration_seconds_count{route="/api/orders"} 10440
```

You do not write this by hand; a client library for your language maintains the values and renders the text.

Prometheus has four metric types:

- **Counter**: only goes up, resets to 0 on restart. Requests served, errors, bytes sent. You almost always look at its rate, not its raw value.
- **Gauge**: goes up and down. Memory in use, queue length, temperature.
- **Histogram**: counts observations into buckets (`le` means "less than or equal"), plus a sum and a count. Lets you compute percentiles across many pods.
- **Summary**: computes quantiles inside the client. Cheap to query, but quantiles from different pods cannot be combined correctly, so histograms are usually the better default.

### PromQL in five queries

PromQL is Prometheus's query language. These five cover most dashboards.

```promql
# 1. Requests per second, per route, averaged over 5 minutes
sum by (route) (rate(http_requests_total[5m]))

# 2. Error ratio: share of requests that returned 5xx
sum(rate(http_requests_total{status=~"5.."}[5m]))
  / sum(rate(http_requests_total[5m]))

# 3. 99th percentile latency across all pods
histogram_quantile(0.99, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))

# 4. CPU utilization per node, from the node exporter
1 - avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m]))

# 5. Targets that failed their last scrape
up == 0
```

`rate(x[5m])` takes the samples of a counter from the last 5 minutes and returns the average increase per second, correcting for counter resets when a pod restarts. Here is the arithmetic for one series scraped every 15 seconds:

```anim
{
  "type": "table",
  "title": "From a counter to a rate",
  "columns": ["time", "counter value", "increase", "per second"],
  "frames": [
    { "rows": [["10:00:00", "1000", "-", "-"]], "caption": "The counter reads 1,000 at the first scrape." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"]], "highlight": [[1, 3]], "caption": "15 s later it reads 1,150: 150 more requests, 10 per second." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"], ["10:00:30", "1330", "180", "12"], ["10:00:45", "1450", "120", "8"]], "caption": "Each interval differs, because traffic is bursty." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"], ["10:00:30", "1330", "180", "12"], ["10:00:45", "1450", "120", "8"], ["10:01:00", "1600", "150", "10"], ["total 60 s", "-", "600", "10"]], "highlightRows": [5], "caption": "Over the full minute the increase is 600, so rate over 1m is 10 per second." }
  ]
}
```

Notice that the raw counter, 1,600, means nothing on its own. Only the change over a window is useful, which is why counters are graphed through `rate`.

### Labels and cardinality

Every unique label combination is a separate series that Prometheus must store. Suppose `http_requests_total` has labels for 20 routes, 5 status classes and 3 methods, on 30 pods: 20 × 5 × 3 × 30 = 9,000 series. That is fine. Add a `user_id` label with 1 million users and it could become billions. Never use unbounded values such as user IDs, email addresses or full URLs as labels. Put those in logs and traces instead.

## What to measure: RED, USE and the golden signals

You cannot graph everything usefully. Two short checklists cover most needs.

The **RED method**, popularised by Tom Wilkie, is for **request-driven services**. For each service, measure:

- **Rate**: requests per second.
- **Errors**: failed requests per second, or as a share of the rate.
- **Duration**: how long requests take, as a distribution (p50, p99), not an average.

The **USE method**, by Brendan Gregg, is for **resources**: CPUs, memory, disks, network interfaces, and also software resources like connection pools. For each resource, measure:

- **Utilization**: the share of time the resource was busy, or the share of capacity used.
- **Saturation**: extra work it cannot service yet, usually a queue. CPU run-queue length, swap activity, disk I/O wait queue.
- **Errors**: error events, such as disk errors or dropped packets.

The Google SRE book's **four golden signals** (latency, traffic, errors, saturation) combine the two views: RED plus saturation.

| Method | Applies to | Questions | Example metrics |
|---|---|---|---|
| RED | Each service or endpoint | Are users being served, correctly and fast? | Requests/s, 5xx ratio, p99 latency |
| USE | Each resource | Is a resource the bottleneck? | CPU busy %, run-queue length, disk await, NIC drops |
| Golden signals | A user-facing system | Is the system healthy from outside, and how close to full? | Latency, traffic, errors, saturation |

A good service dashboard puts RED on the top row (what users feel) and USE for the pods and nodes underneath (why it might be happening). The top row tells you whether to care; the rows below help you find the cause.

> [!TIP]
> Saturation is often the earliest warning. Utilization can sit at 70% while a queue is already growing, because averages over 1 minute hide bursts of 100% inside it (lesson 9).

## Logs and traces

### Structured logs

A log line is the most detailed record you have of one event. Write logs as **structured** records, one JSON object per line, so tools can filter by field instead of using regular expressions on free text.

```python
import json, logging, sys, time, uuid

class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
                 "level": record.levelname.lower(), "msg": record.getMessage()}
        entry.update(getattr(record, "fields", {}))
        return json.dumps(entry)

handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("web")
log.addHandler(handler)
log.setLevel(logging.INFO)

request_id = str(uuid.uuid4())
log.info("payment failed", extra={"fields": {"request_id": request_id,
         "route": "/api/orders", "status": 502, "duration_ms": 1840}})
```

This prints one line such as `{"ts": "...", "level": "info", "msg": "payment failed", "request_id": "...", "route": "/api/orders", "status": 502, "duration_ms": 1840}`.

Practical rules:

- Write to stdout and stderr. In containers, the runtime captures them, and a node agent ships them to a central store. `kubectl logs` only shows what is still on the node.
- Include a **request ID** (or trace ID) in every line, so you can pull every line for one request across services.
- Use levels consistently, and do not log at `debug` in production by default. Log volume is often the largest monitoring cost.
- Never log secrets, tokens, passwords or full card numbers. Logs are copied widely and kept for a long time.

### Traces

A **trace** follows one request through every service it touches. It is a tree of **spans**: each span is one operation with a start time, a duration, a service name and attributes. The trace ID travels between services in a request header; the W3C Trace Context standard defines it as the `traceparent` header. OpenTelemetry is the common open standard and set of libraries for producing traces, metrics and logs.

```mermaid
flowchart TD
    A["GET /checkout 1,900 ms (gateway)"] --> B["POST /orders 1,850 ms (orders)"]
    B --> C["SELECT cart 12 ms (database)"]
    B --> D["POST /charge 1,790 ms (payments)"]
    D --> E["call card network 1,760 ms (external)"]
```

Notice how the trace answers "where did 1.9 s go?" at a glance: almost all of it is the external card network call, not the database or the order service.

Tracing every request is expensive, so most systems **sample**, for example keeping 1% of normal requests plus every request that errored or was slow.

## Alerting on symptoms

An alert that pages a human should mean: *users are being hurt now, or will be soon, and a human must act*. The SRE book and the Prometheus alerting guidance both say to alert on **symptoms** (what users experience: errors, latency, unavailability) rather than **causes** (high CPU, a full queue, one pod restarting).

Why? A cause may not hurt anyone. CPU at 95% with p99 latency at 120 ms is a well-used machine, not an incident. And causes are endless: you cannot list every way the payment path can break, but every one of them shows up as failed or slow checkouts. Cause metrics belong on dashboards, to help diagnose once a symptom alert fires.

There are two useful exceptions: alert on causes that will certainly become symptoms soon and need a human, such as a disk that will be full in 4 hours or a TLS certificate that expires in 7 days.

### An alerting rule

```yaml
groups:
  - name: checkout
    rules:
      - alert: CheckoutHighErrorRate
        expr: |
          sum(rate(http_requests_total{job="checkout",status=~"5.."}[5m]))
            / sum(rate(http_requests_total{job="checkout"}[5m])) > 0.02
        for: 5m
        labels:
          severity: page
        annotations:
          summary: "Checkout is failing {{ $value | humanizePercentage }} of requests"
          runbook_url: "https://runbooks.example.com/checkout/high-error-rate"
```

`for: 5m` means the condition must hold on every evaluation for 5 minutes before the alert fires. Until then the alert is **pending**. That filters out one bad scrape or a 30-second blip.

```mermaid
stateDiagram-v2
    [*] --> Inactive
    Inactive --> Pending: expr true
    Pending --> Inactive: expr false
    Pending --> Firing: true for 5m
    Firing --> Inactive: expr false
```

Prometheus sends firing alerts to **Alertmanager**, a separate component that **groups** related alerts into one notification, **routes** them by label (severity `page` to the pager, `ticket` to a queue), **inhibits** lower alerts when a higher one is firing, and supports **silences** during planned work.

Here is the rule above as the error rate climbs after a bad release at 10:02:

```anim
{
  "type": "bars",
  "title": "Checkout 5xx ratio per minute, threshold 2%",
  "unit": "%",
  "max": 5,
  "frames": [
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }], "caption": "Normal traffic: about 0.3% errors, far under the 2% threshold." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }], "highlight": ["10:02"], "caption": "The bad release lands; 2.4% is above 2%, so the alert is pending." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }, { "label": "10:03", "value": 2.9 }, { "label": "10:04", "value": 3.3 }], "highlight": ["10:03", "10:04"], "caption": "Still above for 2 minutes; still pending, no page yet." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }, { "label": "10:03", "value": 2.9 }, { "label": "10:04", "value": 3.3 }, { "label": "10:05", "value": 3.6 }, { "label": "10:06", "value": 4.0 }], "highlight": ["10:05", "10:06"], "caption": "Four minutes above the line; the for clock has not run out." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }, { "label": "10:03", "value": 2.9 }, { "label": "10:04", "value": 3.3 }, { "label": "10:05", "value": 3.6 }, { "label": "10:06", "value": 4.0 }, { "label": "10:07", "value": 4.2 }], "highlight": ["10:07"], "caption": "Five minutes above 2%: the alert fires and Alertmanager pages the on-call engineer." }
  ]
}
```

Notice the trade-off in `for`: it stopped a page for a 1-minute blip, but it also delayed this real page by 5 minutes, during which about 3% of checkouts failed.

### Better: alert on error budget burn

A fixed 2% threshold is a guess. A sharper approach starts from a **service level objective (SLO)**, such as "99.9% of checkout requests succeed over 30 days". The other 0.1% is the **error budget**. The **burn rate** is how fast you are spending it: an error ratio of 0.1% is burn rate 1 (the budget lasts exactly 30 days), and 1.44% is burn rate 14.4.

The Google SRE workbook works through this and recommends pairing a long and a short window:

- **Page** if the burn rate is above 14.4 over the last 1 hour *and* the last 5 minutes. At 14.4×, one hour uses 2% of the monthly budget (14.4 × 1 h / 720 h = 0.02).
- **Page** if it is above 6 over the last 6 hours *and* 30 minutes (5% of the budget).
- **Ticket** for slower burns, such as above 1 over 3 days.

The long window proves the problem is real and significant; the short window makes the alert stop soon after the problem is fixed. Big outages page within minutes, slow leaks page within hours, and a 30-second blip never pages.

## Worked example

Back to the checkout team from the opening. Assumptions (illustrative): 50 requests per second at peak, 20 pods, SLO 99.9% success over 30 days.

**Step 1: instrument RED.** Add a counter `http_requests_total` with labels `route`, `status` and `method`, and a histogram `http_request_duration_seconds` with buckets from 0.05 s to 5 s. Series count: 12 routes × 5 status classes × 3 methods × 20 pods = 3,600 counter series, plus the histogram's buckets. Well within one Prometheus server.

**Step 2: build the dashboard.** Top row: query 1 (rate), query 2 (error ratio) and query 3 (p99) from above, filtered to `job="checkout"`. Second row, USE per pod: CPU usage against request, memory against limit, CPU throttling. Third row, dependencies: RED for the payment provider calls.

**Step 3: replace the alerts.** Delete the 60 cause alerts from pages. Keep CPU and memory on the dashboard. Keep two cause alerts that predict certain harm, as tickets: disk full within 4 hours, certificate expiring within 7 days. Add two symptom pages: fast burn and slow burn on the checkout error ratio. Add one latency page: p99 above 1.5 s for 10 minutes.

**Step 4: check the Saturday bug against the new alerts.** 1 in 25 payment requests fails, and payments are about half of checkout traffic, so the checkout error ratio is about 2%. Burn rate = 2% / 0.1% = 20. That is above 14.4, and the 5-minute window crosses it almost at once. The 1-hour window averages in the good traffic from before the release, so it crosses 14.4 about 44 minutes in (20 × 44 / 60 ≈ 14.7). The page arrives within the first hour, not on Monday.

By then about 50 × 2,640 s × 0.02 ≈ 2,600 requests have failed. If that is too many, a faster rule (for example burn rate above 40 over 15 minutes) or a canary deployment (lesson 23) catches it sooner.

**Step 5: link the signals.** Each alert's annotation links a runbook and the dashboard. Each log line carries the trace ID, and the latency histogram records exemplar trace IDs, so the on-call engineer can go from "error ratio is 2%" to one failing request's trace to its log lines in three clicks.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Pull scraping | Simple targets, `up` health for free, easy to inspect | Needs network reach and discovery of targets | Long-running services in one network |
| Push (agents or a gateway) | Works for short jobs and behind firewalls | Harder to tell "dead" from "quiet" | Batch jobs, edge devices |
| Static threshold alert | Easy to read and write | Guessed threshold; noisy or late | No SLO yet; simple systems |
| Burn-rate alerts on an SLO | Pages scale with user harm; few false pages | Needs an agreed SLO and more rules | Any user-facing service you care about |
| Full log retention | Every detail available | Storage and query cost grow with traffic | Low-volume or regulated systems |
| Sampled traces | Low cost, still shows typical paths | Misses rare paths unless errors are kept | High-volume services |

Failure modes:

- **Alert fatigue.** Too many non-urgent pages train people to ignore the pager, and then a real page is missed.
- **Cardinality explosion.** A new label with unbounded values multiplies series until Prometheus runs out of memory, and you lose monitoring exactly when you deploy the change that caused it.
- **Monitoring that shares the failure.** If Prometheus runs on the same cluster that is failing, it may go down with it. Monitor the monitor from outside, at least with a simple "is Prometheus up" check.
- **Averages hide pain.** A mean latency of 80 ms can hide a p99 of 3 s. Graph percentiles from histograms.
- **Silent absence.** A service that stops reporting produces no errors, so error-ratio alerts stay quiet. Alert on `up == 0` and on traffic that drops to near zero.

## Common mistakes

- **Paging on CPU or memory:** these are causes that often hurt no one, and they train people to ignore pages. Page on errors and latency users feel; put CPU on the dashboard.
- **Alerting on a raw counter:** the value only grows, so thresholds on it are meaningless. Use `rate()` or `increase()`.
- **Averaging latency:** means hide the slow tail where users complain. Record histograms and graph p99.
- **User IDs or URLs as labels:** series multiply until Prometheus falls over. Keep labels bounded; put identifiers in logs and traces.
- **Alerts without a runbook:** the person paged at 03:00 has to guess what to do. Link a runbook from every page.
- **Logging secrets or personal data:** logs are copied and kept widely, so a leak spreads. Redact at the source.

## In an interview

Common prompts: "How would you monitor this service?", "What would you alert on?", or "What is the difference between monitoring and observability?"

A strong answer covers: metrics, logs and traces and what each is for; RED for services and USE for resources; histograms for latency percentiles; the pull model and service discovery; alerting on symptoms tied to an SLO, with multiwindow burn rates; routing and grouping in Alertmanager; runbooks; and cardinality and cost control.

Likely follow-ups:

- **"Why not alert when CPU is above 90%?"** It is a cause, not a symptom. It fires when users are fine and stays quiet for failures that do not use CPU. Watch it on a dashboard; page on errors and latency.
- **"How do you compute p99 across 20 pods?"** Sum the histogram bucket rates across pods by `le`, then apply `histogram_quantile`. You cannot average per-pod p99 values.
- **"What if the service stops sending metrics?"** Pull-based scraping records `up == 0`; alert on that and on traffic dropping to near zero.

## Practice

1. Your SLO is 99.5% success over 30 days. What error ratio corresponds to a burn rate of 14.4, and what share of the monthly budget does one hour at that rate consume?

> [!TIP]
> **Answer:** The budget is 0.5%, so burn rate 14.4 is an error ratio of 14.4 × 0.5% = 7.2%. One hour at that rate uses 14.4 × 1 / 720 = 2% of the 30-day budget, the same share as for any SLO.

2. Classify each as symptom or cause, and say whether it should page: (a) p99 checkout latency above 2 s for 10 minutes; (b) one pod restarted; (c) database CPU at 95%; (d) 30% of login requests returning 500.

> [!TIP]
> **Answer:** (a) symptom, page. (b) cause, no page; the Deployment replaces it, so put restarts on a dashboard. (c) cause, no page; check it while diagnosing a symptom. (d) symptom, page immediately.

3. A metric has labels `route` (15 values), `status` (5), `region` (4) and runs on 40 pods. A developer wants to add `customer_id` (50,000 values). How many series before and after, in the worst case?

> [!TIP]
> **Answer:** Before: 15 × 5 × 4 × 40 = 12,000. After, if every customer reaches every combination: 12,000 × 50,000 = 600 million. Put customer IDs in logs or trace attributes instead.

## Recap

- Metrics say *that* something is wrong, traces say *where*, logs say *what*.
- Prometheus pulls `/metrics` from discovered targets; counters are read through `rate()`, latency through histograms and `histogram_quantile`.
- RED (rate, errors, duration) for services; USE (utilization, saturation, errors) for resources.
- Keep labels bounded: every combination is a series.
- Write structured logs with a request or trace ID; sample traces but keep errors.
- Page on symptoms users feel, ideally error budget burn rates over a long and a short window; send causes to dashboards and tickets.
- Every page links a runbook.

## Further reading

- [Prometheus docs: Overview](https://prometheus.io/docs/introduction/overview/): architecture, the pull model and where Alertmanager fits.
- [Prometheus docs: Querying basics](https://prometheus.io/docs/prometheus/latest/querying/basics/): selectors, range vectors and operators for PromQL.
- [Prometheus docs: Alerting practices](https://prometheus.io/docs/practices/alerting/): the case for alerting on symptoms and keeping alerts simple.
- [Google SRE book: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): the four golden signals and what makes a page worth sending.
- [Google SRE workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/): burn rates and multiwindow alerts, worked step by step.
- [Brendan Gregg: The USE Method](https://www.brendangregg.com/usemethod.html): utilization, saturation and errors for every resource, with checklists.
