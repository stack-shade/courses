---
title: "Monitoring, logging and alerting"
subtitle: "Module 6: Operating in production"
---

<!-- layout: title -->
# Monitoring, logging and alerting
See what users feel, and page people only when it matters.

???
This lesson is about seeing inside a running system. We cover metrics, logs and traces, what to measure with RED and USE, how to query Prometheus, and how to write alerts that people trust.

---

<!-- layout: numbers -->
# Two monitoring failures in one team
- **1 in 25** payments failing all weekend, no page
- **4%** fewer orders, found on Monday
- **60** cause alerts, **3 to 4** harmless pages a night

???
This team measured machines, not users. Their CPU and memory graphs were flat while checkout failed. Meanwhile dozens of cause alerts paged people for nothing, so they stopped trusting the pager.

---

<!-- layout: diagram -->
# Three signals, three questions
```mermaid
flowchart LR
    S[Service] --> M["Metrics: is it wrong?"]
    S --> T["Traces: where?"]
    S --> L["Logs: what happened?"]
```
In an incident you usually go metrics, then traces, then logs.

???
Metrics are cheap numbers over time and are what you alert on. Traces follow one request across services and show where time or errors come from. Logs carry the full detail of individual events.

---

<!-- layout: diagram -->
# Prometheus pulls
```mermaid
flowchart LR
    D["Service discovery"] --> P[Prometheus]
    A["pods /metrics"] -->|"scrape 15 s"| P
    P --> R[Rules]
    R --> AM[Alertmanager]
    AM --> PG[Pager]
```
A target that stops answering shows up as `up == 0`.

???
Services expose plain text on a metrics endpoint. Prometheus discovers targets, for example from the Kubernetes API, and scrapes them on an interval. It evaluates rules and sends firing alerts to Alertmanager, which groups and routes them.

---

<!-- layout: bullets -->
# Four metric types
- **Counter**: only goes up; read it with `rate()`
- **Gauge**: goes up and down, like memory in use
- **Histogram**: buckets, sum, count; percentiles across pods
- **Summary**: client-side quantiles; cannot be combined

???
Most of what you need is counters and histograms. A counter's raw value is meaningless; its rate is what matters. Histograms let you compute a ninety-ninth percentile across all pods, which summaries cannot do correctly.

---

<!-- layout: anim -->
# From a counter to a rate

```anim
{
  "type": "table",
  "title": "rate over one minute",
  "columns": ["time", "counter", "increase", "per second"],
  "frames": [
    { "rows": [["10:00:00", "1000", "-", "-"]], "caption": "The counter reads 1,000." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"]], "highlight": [[1, 3]], "caption": "150 more in 15 s: 10 per second." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"], ["10:00:30", "1330", "180", "12"], ["10:00:45", "1450", "120", "8"], ["10:01:00", "1600", "150", "10"]], "caption": "Each interval varies with bursts." },
    { "rows": [["10:00:00", "1000", "-", "-"], ["10:00:15", "1150", "150", "10"], ["10:00:30", "1330", "180", "12"], ["10:00:45", "1450", "120", "8"], ["10:01:00", "1600", "150", "10"], ["60 s", "-", "600", "10"]], "highlightRows": [5], "caption": "600 over 60 s: rate is 10 per second." }
  ]
}
```

The raw value 1,600 means nothing; the change does.

???
Every fifteen seconds Prometheus records the counter. The difference between scrapes is the number of requests in that interval. Over the full minute the counter grew by six hundred, so the rate is ten requests per second.

---

<!-- layout: code -->
# PromQL you will use every day
```promql
sum by (route) (rate(http_requests_total[5m]))

sum(rate(http_requests_total{status=~"5.."}[5m]))
  / sum(rate(http_requests_total[5m]))

histogram_quantile(0.99,
  sum by (le) (rate(http_request_duration_seconds_bucket[5m])))

up == 0
```

???
The first query is request rate per route. The second is the error ratio, the share of requests returning a five hundred class status. The third is the ninety-ninth percentile latency across every pod, and the last finds targets that failed their scrape.

---

<!-- layout: compare -->
# RED for services, USE for resources
## RED (services)
- **Rate**: requests per second
- **Errors**: failed requests
- **Duration**: latency distribution
## USE (resources)
- **Utilization**: share of time busy
- **Saturation**: queued work
- **Errors**: device or software errors

???
RED asks whether users are being served correctly and quickly. USE, from Brendan Gregg, asks whether a resource such as CPU, disk or a connection pool is the bottleneck. Put RED on the top row of a dashboard and USE underneath.

---

<!-- layout: statement -->
# Every label combination is a separate series
20 routes × 5 statuses × 3 methods × 30 pods = 9,000 series.

???
Bounded labels are fine. Add a user ID label with a million values and the series count explodes until Prometheus runs out of memory. Put identifiers like user IDs in logs and traces instead.

---

<!-- layout: bullets -->
# Logs and traces
- Logs: **one JSON object per line**, to stdout
- Put a request or trace ID in every line
- Never log secrets, tokens or card numbers
- Traces: spans linked by a `traceparent` header
- Sample normal requests; keep errors and slow ones

???
Structured logs let tools filter by field instead of regular expressions. The request ID ties lines from different services together. Traces show where time went across hops, and sampling keeps their cost bounded.

---

<!-- layout: section -->
# Alerting
Page for symptoms users feel, not for causes.

???
An alert that pages a human must mean users are hurt now or soon, and a human must act. Everything else belongs on a dashboard or in a ticket queue.

---

<!-- layout: compare -->
# Symptoms versus causes
## Symptoms: page
- Checkout errors above budget
- p99 latency above target
- Service not reachable
## Causes: dashboard
- CPU at 95%
- One pod restarted
- Queue longer than usual

???
A cause may hurt nobody, and causes are endless, but every failure that matters shows up as a symptom. The exceptions are causes that will certainly hurt soon and need a human, such as a disk filling within hours or a certificate about to expire.

---

<!-- layout: code -->
# An alerting rule
```yaml
- alert: CheckoutHighErrorRate
  expr: |
    sum(rate(http_requests_total{job="checkout",status=~"5.."}[5m]))
      / sum(rate(http_requests_total{job="checkout"}[5m])) > 0.02
  for: 5m
  labels:
    severity: page
  annotations:
    runbook_url: "https://runbooks.example.com/checkout/high-error-rate"
```

???
The expression is the error ratio from before, compared with two percent. The for clause means it must stay true for five minutes before firing, which filters blips. Every paging rule links a runbook.

---

<!-- layout: anim -->
# Watch the alert fire

```anim
{
  "type": "bars",
  "title": "Checkout 5xx ratio, threshold 2%",
  "unit": "%",
  "max": 5,
  "frames": [
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }], "caption": "Normal: about 0.3% errors." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }], "highlight": ["10:02"], "caption": "Above 2%: the alert is pending." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }, { "label": "10:03", "value": 2.9 }, { "label": "10:04", "value": 3.3 }, { "label": "10:05", "value": 3.6 }], "highlight": ["10:05"], "caption": "Still pending: the 5-minute clock runs." },
    { "bars": [{ "label": "10:00", "value": 0.3 }, { "label": "10:01", "value": 0.4 }, { "label": "10:02", "value": 2.4 }, { "label": "10:03", "value": 2.9 }, { "label": "10:04", "value": 3.3 }, { "label": "10:05", "value": 3.6 }, { "label": "10:06", "value": 4.0 }, { "label": "10:07", "value": 4.2 }], "highlight": ["10:07"], "caption": "Five minutes above: firing, and the pager goes off." }
  ]
}
```

`for` filters blips but delays real pages.

???
Errors sit near a third of a percent until the bad release at two minutes past ten. The ratio crosses two percent and the alert goes pending. It stays above the line for five minutes, so at seven minutes past it fires and Alertmanager pages the on-call engineer.

---

<!-- layout: numbers -->
# Burn-rate alerts on a 99.9% SLO
- **0.1%** error budget over 30 days
- **14.4×** burn over 1 h and 5 min: page, 2% of budget gone
- **6×** burn over 6 h and 30 min: page, 5% of budget gone
- **1×** burn over 3 days: ticket

???
Burn rate is how fast you spend the error budget. Fourteen point four times for one hour uses two percent of a thirty day budget. Pairing a long window with a short one means big outages page fast, slow leaks page later, and the alert clears soon after a fix.

---

<!-- layout: quiz -->
# Which of these should page someone at 03:00?
- Database CPU at 95% for 10 minutes
- One web pod restarted
- 30% of login requests returning 500 (correct)
- Disk usage at 70%

???
Login failures are a symptom users feel right now, so they page. High CPU and a single restart are causes that may hurt nobody. A disk at seventy percent is worth a ticket only if it is predicted to fill soon.

---

<!-- layout: recap -->
# Recap
- Metrics say **that**, traces say **where**, logs say **what**
- Prometheus **pulls**; read counters with `rate()`
- **RED** for services, **USE** for resources
- Keep labels bounded; every combination is a series
- Page on **symptoms** and burn rates; link a runbook

???
You now know what to collect and when to wake someone. Next lesson covers what that person does when the pager goes off: troubleshooting method, incident roles and blameless postmortems.
