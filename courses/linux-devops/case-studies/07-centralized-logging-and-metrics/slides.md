---
title: "Design centralized logging and metrics"
subtitle: "Case study 7: hundreds of hosts, bounded cost, the right alerts"
---

<!-- layout: title -->
# Design centralized logging and metrics
400 hosts, one system, alerts that mean something

???
Every team monitoring its own way leads to blind incidents, a log bill nobody can explain and pages for the wrong things. In this case study we design one system for logs and metrics. It keeps cost bounded and attributable, and it pages on what users feel.

---

<!-- layout: bullets -->
# Requirements
- Metrics and logs from **every** host and container
- Five shared labels: `env`, `cluster`, `host`, `service`, `team`
- 15 days of fast metrics, 13 months downsampled; 30 days of logs
- Page on SLO symptoms; route to the owning team
- Survive a 3× log spike; alerting independent of logs

???
The functional list is about coverage and consistent labels. The non-functional list is what makes it hard. The system must keep working during the incident it is watching, and its cost must be visible per team.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **1.5 M** active series, **50,000** samples per second
- **~9 GB/day** of metrics at 2 bytes per sample
- **800 GB/day** of logs: 9 MB/s average, 28 MB/s at incident peak
- **~5,800 vs ~50** hypothetical monthly storage: full-text vs label index

???
Series come from host exporters, application histograms and cluster state. Prometheus documents about one to two bytes per sample on disk. For logs, the indexing design dominates cost: a full-text index on SSD with two copies costs about a hundred times more to store than compressed chunks in object storage.

---

<!-- layout: code -->
# The log line contract
```json
{"ts":"2026-11-30T09:14:03.218Z",
 "level":"error",
 "service":"checkout",
 "trace_id":"4bf92f3577b34da6a3ce929d0e0e4736",
 "msg":"payment provider timeout",
 "route":"/v1/orders",
 "duration_ms":3002}
```

???
Applications write one JSON object per line to standard output. Fixed field names mean one query works across every service. IDs such as the trace ID live inside the line, never in labels, because labels are the unit of cost.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  H["Hosts and pods"] --> M["Collector pair"]
  H --> A["Log agents"]
  M --> AM["Alertmanager"]
  M --> LT[("Long-term metrics")]
  A --> Q["Buffer queue"]
  Q --> I["Ingesters"]
  I --> OS[("Object storage")]
```
The alert path never touches the log pipeline.

???
Two identical collectors scrape every target and evaluate the same rules. Alertmanager deduplicates their alerts. Log agents ship through a buffer queue to ingesters that write compressed chunks to object storage. The two paths share labels and storage, not failure modes.

---

<!-- layout: anim -->
# Cardinality multiplies
```anim
{
  "type": "bars",
  "title": "Series from one histogram",
  "unit": "thousand series",
  "frames": [
    { "bars": [{ "label": "routes x codes", "value": 0.1 }], "caption": "20 routes times 5 codes: 100 series." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }], "caption": "12 histogram buckets: 1,200 series." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }, { "label": "x 30 pods", "value": 36 }], "caption": "30 pods: 36,000 series." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }, { "label": "x 30 pods", "value": 36 }, { "label": "x 50k user_id", "value": 1800000 }], "highlight": ["x 50k user_id"], "caption": "A user_id label: 1.8 billion series." }
  ]
}
```

???
Every label multiplies. Routes and codes give a hundred series. Twelve histogram buckets make twelve hundred. Thirty pods make thirty-six thousand, which is normal. Adding a user ID label makes one point eight billion, and the collector runs out of memory.

---

<!-- layout: bullets -->
# Four cardinality controls
- A label contract: route templates, never raw paths or IDs
- `sample_limit` per scrape: a bad target fails loudly
- `metric_relabel_configs` drop unused metrics at ingest
- Weekly active-series report per `team`

???
Prevention beats cleanup. The label contract stops most problems in code review. The sample limit turns an explosion into a down target instead of a dead database. Per-team reports make cost visible to the people who can change it.

---

<!-- layout: anim -->
# Surviving a log spike
```anim
{
  "type": "graph",
  "title": "Buffers absorb an incident spike",
  "nodes": [
    { "id": "a", "label": "Agents", "col": 0, "row": 1 },
    { "id": "d", "label": "Agent disk", "col": 0, "row": 3 },
    { "id": "q", "label": "Queue", "col": 2, "row": 1 },
    { "id": "i", "label": "Ingesters", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "a", "to": "q" },
    { "from": "a", "to": "d" },
    { "from": "q", "to": "i" }
  ],
  "frames": [
    { "active": ["a", "q", "i"], "edges": [["a", "q"], ["q", "i"]], "status": { "q": "lag 5 s" }, "caption": "Normal: 9 MB/s, seconds of lag." },
    { "active": ["a", "q"], "edges": [["a", "q"]], "status": { "a": "28 MB/s", "q": "lag 4 min" }, "caption": "Volume triples; the queue grows." },
    { "active": ["a", "d"], "edges": [["a", "d"]], "status": { "q": "down", "d": "spooling" }, "caption": "If the queue fails, agents spool to disk." },
    { "active": ["a", "q", "i"], "edges": [["a", "q"], ["q", "i"]], "status": { "q": "lag 10 s" }, "caption": "After recovery the backlog drains." }
  ]
}
```

???
On a normal day logs flow through with seconds of lag. During an incident volume triples, ingesters fall behind and the queue absorbs the difference. If the queue itself fails, each agent spools to a fixed disk budget, dropping debug before errors. After recovery, everything drains.

---

<!-- layout: numbers -->
# Burn-rate arithmetic (99.9% SLO)
- **0.1%** error budget over 30 days
- **14.4×** burn spends 2% of budget in 1 hour: page
- **6×** burn spends 5% in 6 hours: page
- **5%** errors is a 50× burn: page in about 20 minutes, not 50

???
A burn rate of one spends the whole budget in exactly thirty days. Fourteen point four times that spends two percent in an hour. With five percent of requests failing, the one-hour window passes the threshold after about seventeen minutes, and the page lands around twenty. A total outage pages in about four.

---

<!-- layout: code -->
# The fast-burn alert
```yaml
- alert: ApiErrorBudgetFastBurn
  expr: |
    job:http_errors:ratio_rate1h{job="api"} > (14.4 * 0.001)
    and
    job:http_errors:ratio_rate5m{job="api"} > (14.4 * 0.001)
  for: 2m
  labels:
    severity: page
  annotations:
    runbook_url: "https://runbooks.example.com/api-error-budget"
```

???
The long window proves the problem is big enough to matter. The short window proves it is still happening, so the alert resolves quickly after recovery. Recording rules precompute the ratios, which keeps evaluation cheap.

---

<!-- layout: diagram -->
# From error to page
```mermaid
sequenceDiagram
  participant P as Collector
  participant A as Alertmanager
  participant O as On-call
  P->>P: Rule true, pending
  P->>A: Firing after 2m
  A->>A: Group for 30 s
  A->>O: One page, runbook link
```

???
After the condition becomes true, the pipeline adds up to three and a half minutes: scrape, evaluation, the for duration and grouping. Grouping and inhibition mean a cluster outage sends one page, not forty.

---

<!-- layout: compare -->
# Log store designs
## Label index, object storage
- Indexes only labels; chunks compressed
- ~100× cheaper storage (illustrative)
- Broad word searches scan chunks
## Full-text index
- Every word indexed, fast search
- High SSD and memory cost
- Fits security analytics and ad-hoc search

???
Most operational questions start with a service and a time range, which a label index answers cheaply. Full-text indexing pays off when people search for arbitrary words across everything. Many teams use the cheap store for all logs and a full-text index only for a small security stream.

---

<!-- layout: bullets -->
# Monitoring the monitoring
- **Watchdog** alert always fires; external heartbeat pages if it stops
- Collector pairs; Alertmanager cluster of 3
- Alert on agents that go quiet for 15 minutes
- Scale ingesters on queue lag, not CPU

???
The observability system fails at the worst moment, so it needs its own checks. The Watchdog is a dead man's switch that proves the whole alert path works. Silent agents are dangerous because no logs looks the same as no errors.

---

<!-- layout: quiz -->
# Why use two windows in a burn-rate alert?
- To halve the storage needed for rules
- Long window shows significance; short window shows it is still happening (correct)
- Because Alertmanager requires two expressions
- To page on CPU and memory together

???
A long window alone keeps firing for a long time after recovery. A short window alone is noisy. Requiring both gives fast, significant pages that also resolve quickly. Alertmanager has no such requirement; the rule logic is ours.

---

<!-- layout: recap -->
# Recap
- Labels are the unit of cost; budget series and streams per team
- Two pipelines, one label contract, alerting independent of logs
- Buffers at the queue and the agent absorb spikes and failures
- Page on SLO burn rates; ticket on causes
- A Watchdog proves the alert path works

???
Numbers first: series, samples, bytes per day. Then separate the alert path from the log path. Then show the burn-rate arithmetic, because that is what convinces an interviewer the right alerts will fire.
