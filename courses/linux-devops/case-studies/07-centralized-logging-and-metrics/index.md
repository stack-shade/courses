---
title: "Design centralized logging and metrics"
slug: "07-centralized-logging-and-metrics"
number: 7
level: "advanced"
summary: "Collect logs and metrics from 400 hosts into one system, keep storage cost bounded with budgets and retention tiers, and alert on symptoms with error-budget burn rates."
afterLesson: "28-monitoring-logging-and-alerting"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Prometheus documentation: Storage"
    url: "https://prometheus.io/docs/prometheus/latest/storage/"
  - title: "Prometheus documentation: Alerting rules"
    url: "https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/"
  - title: "Prometheus documentation: Alertmanager configuration"
    url: "https://prometheus.io/docs/alerting/latest/configuration/"
  - title: "Google SRE Workbook: Alerting on SLOs"
    url: "https://sre.google/workbook/alerting-on-slos/"
  - title: "OpenTelemetry documentation: Collector"
    url: "https://opentelemetry.io/docs/collector/"
  - title: "OpenMetrics specification"
    url: "https://github.com/prometheus/OpenMetrics/blob/main/specification/OpenMetrics.md"
---

## The problem

A company runs 400 Linux hosts: virtual machines for databases and legacy services, plus Kubernetes nodes running about 3,000 containers. Each team set up its own monitoring. One team has a metrics server on a single VM. Another ships logs to a full-text search cluster that costs more each month than the application it watches. A third team reads logs with `ssh` and `grep`.

Three things keep going wrong:

- **Incidents start blind.** When checkout fails, the on-call engineer has to log into six hosts to find the error, because logs never leave the machines.
- **Costs grow without anyone choosing them.** The log bill doubled in a year. Nobody can say which service produces most of the volume.
- **Alerts fire for the wrong things.** The pager goes off 40 times a week for "CPU above 80%". Meanwhile, a real outage where 5% of requests failed did not page anyone for 50 minutes.

The goal is one system that collects **logs and metrics from every host**, keeps **cost bounded and attributable** to teams, and makes **the right alerts fire**: few, actionable and tied to what users feel.

This builds on [Monitoring, logging and alerting](../../lessons/28-monitoring-logging-and-alerting/index.md). Tools appear as examples of a category; the design works with several of them.

## Requirements

### Functional requirements

- Collect host metrics (CPU, memory, disk, network) and application metrics from every host and container.
- Collect logs from system services, containers and applications, with consistent labels: environment, cluster, host, service and team.
- Query metrics for the last 15 days quickly, and keep downsampled metrics for 13 months for capacity planning.
- Search logs from the last 30 days, and keep audit logs for 1 year.
- Alert on service level objectives (SLOs), route alerts to the owning team, and group related alerts into one notification.
- Show per-team usage: active series, log bytes per day and estimated cost.

### Non-functional requirements

- **Survive the incident it is watching.** During an outage, log volume can triple. The pipeline must buffer, not drop silently, and the alerting path must not depend on the log store.
- **Bounded cost.** Each team has a budget for active series and log bytes, with enforcement at the edges.
- **Freshness.** Metrics visible within 1 minute. Logs searchable within 2 minutes.
- **Availability.** Alerting keeps working if one monitoring server or one zone fails.
- **Security.** Logs may contain personal data. Access is by team, and some fields are redacted at the agent.

### Clarifying questions worth asking

- Do we need full-text search over every log line, or mostly filtering by service and time, then grepping?
- Who pays for observability, and should teams see their own costs?
- Are there regulations that set log retention or forbid certain fields in logs?
- Is there an existing tracing system? (Not in scope here, but the labels should match.)

## Estimates

All figures are illustrative. Measure your own systems; prices are hypothetical.

### Metrics

- **Host metrics:** a typical host exporter exposes several hundred to a couple of thousand series per host. Assume 1,000. 400 hosts × 1,000 = **400,000 series**.
- **Application metrics:** 3,000 containers × 300 series each (request counters and latency histograms per route and status) = **900,000 series**.
- **Cluster state metrics** (pods, deployments, nodes): about **200,000 series**.
- **Total:** about **1.5 million active series**.

At a 30-second scrape interval, ingestion is 1,500,000 / 30 = **50,000 samples per second**.

Prometheus's own documentation says its storage uses about 1 to 2 bytes per sample on disk after compression. At 2 bytes: 50,000 × 86,400 s × 2 B ≈ **8.6 GB per day**, so 15 days of local retention is about **130 GB** per replica. Two replicas for high availability double that to about 260 GB.

Long-term storage keeps raw data for 30 days and downsampled data (5-minute resolution, about 10× fewer samples) for 13 months: 30 × 8.6 GB + 365 × 0.86 GB ≈ 258 + 314 = **about 570 GB** in object storage.

### Logs

- **Volume:** 400 hosts × 2 GB per day on average = **800 GB per day** raw. During incidents, error logging can triple this for a few hours.
- **Rate:** 800 GB / 86,400 s ≈ **9.3 MB/s** average, about **28 MB/s** at incident peak.
- **Lines:** at 300 bytes per line, 9.3 MB/s is about **31,000 lines per second**.

Storage depends on how logs are indexed:

| Log store design | What is indexed | Bytes stored per raw byte (illustrative) | 30 days of 800 GB/day | Hypothetical monthly cost |
|---|---|---|---|---|
| Full-text index on SSD, 2 copies | Every word | ~1.2 × 2 = 2.4 | ~58 TB | ~5,800 at 0.10 per GB-month |
| Label index, compressed chunks in object storage | Only labels | ~0.1 (10× compression) | ~2.4 TB | ~50 at 0.02 per GB-month, plus query compute |

The second design is about 100 times cheaper to store, but a search scans compressed chunks for the chosen labels and time range, so broad searches are slower. That trade-off drives the log design below.

### Hosts for the observability system itself

- Metrics: 2 replicas per cluster or region, each with about 16 GB of memory for 1.5 M series (budget a few KB of memory per active series and measure).
- Logs: 3 to 6 ingester or indexer nodes, plus a buffer cluster sized for 1 hour of peak traffic: 28 MB/s × 3,600 s ≈ **100 GB** of buffer, replicated.

## API

The system has more interfaces than most, because it sits between every service and every engineer.

### What services expose

- **Metrics endpoint:** each process serves `GET /metrics` in the Prometheus text format or OpenMetrics. The collector pulls it on a schedule. Short-lived batch jobs that cannot be scraped push to a gateway or send metrics over OTLP instead.
- **Logs:** applications write structured JSON lines to standard output. The container runtime writes them to files on the node, and the agent tails those files. Applications never ship logs over the network themselves.
- **OTLP:** services instrumented with OpenTelemetry can send metrics, logs and traces to a local collector over OTLP, on port 4317 for gRPC and 4318 for HTTP by default.

The log line contract is small and enforced in code review:

```json
{"ts":"2026-11-30T09:14:03.218Z","level":"error","service":"checkout","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","msg":"payment provider timeout","route":"/v1/orders","duration_ms":3002}
```

Fixed field names (`ts`, `level`, `service`, `msg`) mean one query works across all services. The `trace_id` links a log line to a trace.

### What the platform exposes

- **Query APIs:** PromQL over HTTP for metrics, and the log store's query language over HTTP for logs. Dashboards and engineers use the same APIs.
- **Rule files:** alerting and recording rules live in Git as YAML, one file per team, deployed by the pipeline after `promtool check rules` passes.
- **Alert routing:** Alertmanager sends notifications to receivers through webhooks, chat and paging integrations.
- **Remote write:** collectors forward samples to the long-term store with the Prometheus remote write protocol.

### The label contract

Every metric series and log stream carries the same five labels, added by the agent from host or pod metadata, never typed by hand: `env`, `cluster`, `host` or `pod`, `service`, `team`. Labels are the join key between metrics, logs and cost reports.

## Data model

| Data | Shape | Where it lives | Retention |
|---|---|---|---|
| Metric series | Name plus label set, for example `http_requests_total{service="checkout",code="500"}` | Collector TSDB, then long-term store | 15 days local; 30 days raw and 13 months downsampled long-term |
| Sample | (timestamp in ms, float64 value) | Inside a series | As above |
| Log stream | A label set, for example `{service="checkout", env="prod"}` | Log store index | 30 days |
| Log entry | (timestamp, line) inside a stream; JSON fields parsed at query time | Compressed chunks in object storage | 30 days; audit streams 1 year |
| Recording rule output | A new series computed from others | Collector TSDB | Same as metrics |
| Alert | Labels, annotations, state, start time | Rule evaluator and Alertmanager memory | While active, plus notification history |
| Silences | Matchers, author, expiry | Alertmanager, replicated between peers | Until expiry |

A **series** is the unit of cost for metrics. Each unique combination of metric name and label values is a separate series with its own memory and index entry. A **stream** plays the same role for a label-indexed log store. This is why the label contract forbids high-cardinality values such as user IDs, request IDs or full URLs in labels. Those belong inside the log line, not in labels.

An alert moves through three states:

```mermaid
stateDiagram-v2
  [*] --> Inactive
  Inactive --> Pending: expr true
  Pending --> Inactive: expr false before for
  Pending --> Firing: true for the for duration
  Firing --> Inactive: expr false, resolved sent
```

The `for` duration is a filter for blips. An expression must stay true for the whole duration before the alert fires and Alertmanager hears about it.

## High-level design

```mermaid
flowchart LR
  H["Hosts and pods"] --> MA["Metrics collector pair"]
  H --> LA["Log agent per node"]
  MA --> LT[("Long-term metrics store")]
  MA --> AM["Alertmanager cluster"]
  LA --> BUF["Buffer queue"]
  BUF --> LI["Log ingesters"]
  LI --> OS[("Object storage")]
  LT --> OS
  AM --> PG["Pager and chat"]
  Q["Dashboards and queries"] --> LT
  Q --> LI
```

The two pipelines share labels, object storage and dashboards, but nothing in the alerting path depends on the log pipeline:

- **Metrics:** a pair of identical collectors per cluster scrapes every target. Both evaluate the same alert rules and send alerts to an Alertmanager cluster, which deduplicates them. Both remote-write to a long-term store, which deduplicates the two copies and keeps data in object storage.
- **Logs:** an agent on every node tails files, parses JSON, adds labels, redacts sensitive fields and drops debug lines in production. It ships to a buffer queue. Ingesters read from the queue, build compressed chunks and write them to object storage, with a small index of labels.

The alert path, from a failing request to a page:

```mermaid
sequenceDiagram
  participant S as Service
  participant P as Collector
  participant A as Alertmanager
  participant O as On-call
  P->>S: GET /metrics every 30 s
  S-->>P: counters incl. 5xx errors
  P->>P: Evaluate rules every 30 s
  P->>P: Burn rate high, pending
  P->>A: Alert firing after for 2m
  A->>A: Wait group_wait 30 s, group
  A->>O: One page with runbook link
  O->>A: Acknowledge or silence
```

Once the alert condition becomes true, the pipeline adds up to one scrape interval, one evaluation interval, the `for` duration and the group wait: 30 + 30 + 120 + 30 = about **3.5 minutes** in the worst case. How long the condition itself takes to become true depends on the rule, as the burn-rate deep dive shows.

## Deep dives

### Cardinality: the metric budget

Metric cost scales with active series, and series multiply. Consider one latency histogram:

```anim
{
  "type": "bars",
  "title": "Series from one histogram as labels are added",
  "unit": "thousand series",
  "frames": [
    { "bars": [{ "label": "routes x codes", "value": 0.1 }], "caption": "20 routes times 5 status codes gives 100 series." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }], "caption": "A histogram with 12 buckets multiplies that by 12: 1,200 series." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }, { "label": "x 30 pods", "value": 36 }], "caption": "Every pod has its own copy: 36,000 series for one metric." },
    { "bars": [{ "label": "routes x codes", "value": 0.1 }, { "label": "x 12 buckets", "value": 1.2 }, { "label": "x 30 pods", "value": 36 }, { "label": "x 50k user_id", "value": 1800000 }], "highlight": ["x 50k user_id"], "caption": "Adding user_id as a label would mean 1.8 billion series. The system falls over." }
  ]
}
```

Notice that every step is multiplication, not addition. The first three steps are normal and affordable. The last one is the classic mistake: a well-meaning engineer adds a user ID label to find slow customers, and the collector runs out of memory within hours.

Four controls keep cardinality bounded:

1. **A label contract.** Only bounded labels are allowed: route templates such as `/v1/orders/{id}`, not raw paths; status classes or codes; never IDs.
2. **Per-target limits.** Prometheus scrape configs support `sample_limit`, which fails a scrape that returns too many samples. The target shows as down, which is loud and safe, rather than flooding the database.
3. **Drop at ingestion.** `metric_relabel_configs` can drop unused metrics before they are stored. Many exporters expose hundreds of series nobody queries.
4. **Per-team budgets.** Report active series per `team` label weekly. Teams over budget get a ticket and a list of their top metrics by series count.

```yaml
# prometheus.yml (excerpt)
global:
  scrape_interval: 30s
  evaluation_interval: 30s
  external_labels:
    cluster: prod-eu-1
    replica: a

scrape_configs:
  - job_name: kubernetes-pods
    sample_limit: 20000
    kubernetes_sd_configs:
      - role: pod
    relabel_configs:
      - source_labels: [__meta_kubernetes_pod_label_app_kubernetes_io_name]
        target_label: service
      - source_labels: [__meta_kubernetes_namespace]
        target_label: namespace
    metric_relabel_configs:
      - source_labels: [__name__]
        regex: "go_gc_.*|process_.*_fds"
        action: drop

remote_write:
  - url: https://metrics-store.example.com/api/v1/push
    queue_config:
      max_shards: 50
      capacity: 10000
      max_samples_per_send: 2000
```

The `replica` external label is what lets the long-term store deduplicate the two identical collectors. Real configs keep only pods that opt in to scraping, through a `keep` relabel rule on an annotation or label; that rule is left out here for space.

### The log pipeline: buffering, backpressure and cost

Logs are bursty, and the bursts come exactly when you need logs most. The pipeline has to absorb a 3× spike without losing the error lines that explain the incident.

```anim
{
  "type": "graph",
  "title": "A log spike during an incident",
  "nodes": [
    { "id": "a", "label": "Node agents", "col": 0, "row": 1 },
    { "id": "d", "label": "Agent disk", "col": 0, "row": 3 },
    { "id": "q", "label": "Buffer queue", "col": 2, "row": 1 },
    { "id": "i", "label": "Ingesters", "col": 4, "row": 1 },
    { "id": "o", "label": "Object store", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "a", "to": "q", "label": "ship" },
    { "from": "a", "to": "d", "label": "spool" },
    { "from": "q", "to": "i", "label": "consume" },
    { "from": "i", "to": "o", "label": "flush chunks" }
  ],
  "frames": [
    { "active": ["a", "q", "i", "o"], "edges": [["a", "q"], ["q", "i"], ["i", "o"]], "status": { "q": "lag 5 s" }, "caption": "Normal day: 9 MB/s flows through with seconds of lag." },
    { "active": ["a", "q"], "edges": [["a", "q"]], "status": { "a": "28 MB/s", "q": "lag 4 min" }, "caption": "An incident triples volume. Ingesters fall behind and the queue grows." },
    { "active": ["q", "i"], "edges": [["q", "i"]], "status": { "q": "lag 4 min", "i": "scaling" }, "caption": "The queue holds up to an hour of peak, so nothing is lost while ingesters scale." },
    { "active": ["a", "d"], "edges": [["a", "d"]], "status": { "q": "down", "d": "spooling" }, "caption": "If the queue itself fails, agents spool to local disk instead of dropping." },
    { "active": ["a", "q", "i", "o"], "edges": [["a", "q"], ["q", "i"], ["i", "o"]], "status": { "q": "lag 10 s" }, "caption": "After recovery, agents replay the spool and the backlog drains." }
  ]
}
```

Notice the two buffers. The queue absorbs load spikes. The agent's disk buffer absorbs failures of the queue. Each agent should have a fixed disk budget, such as 2 GB, and a clear policy when it fills: drop debug and info first, keep warnings and errors.

The buffer queue is optional at small scale. Without it, agents write straight to ingesters and rely on their own disk buffers. It becomes worth its operating cost when several consumers read the same logs (the log store, a security system, an archive), or when spikes regularly exceed what ingesters can absorb.

Inside each agent, every line passes through the same fixed stages before it leaves the host:

```mermaid
flowchart LR
  T["Tail container files"] --> P["Parse JSON"]
  P --> L["Add labels from pod metadata"]
  L --> R["Redact secrets"]
  R --> F["Drop debug, sample 2xx"]
  F --> B["Disk buffer"]
  B --> Q["Ship to queue"]
```

The order matters. Labels are added before filtering, so filter rules can use `service` and `env`. Redaction happens before the disk buffer, so sensitive values never touch disk in the clear.

Cost control happens mostly at the agent, because a byte dropped there is never shipped, indexed or stored:

- **Drop debug logs in production** by default, with a per-service override that expires.
- **Sample noisy success logs.** Keep 1 in 10 access-log lines for `2xx` responses and every line for `4xx` and `5xx`. The error rate still comes from metrics, not from counting logs.
- **Redact** fields that must not leave the host, such as card numbers or tokens, with patterns in the agent.
- **Route** audit logs to a separate stream with 1-year retention and stricter access, instead of keeping all logs for a year.

With debug dropped and success logs sampled, volume often falls a lot; the exact saving depends on the services. Measure per-service bytes before and after, and show each team its share.

### Alerts that fire for the right reasons

The old system paged on causes: CPU, memory, disk. Most of those pages needed no action. The new rule is: **page on symptoms users feel, create tickets for causes that will soon hurt.**

Symptoms come from SLOs. Suppose the API has an availability SLO of 99.9% of requests succeeding over 30 days. The **error budget** is 0.1% of requests. The **burn rate** is how fast you spend it: a burn rate of 1 uses exactly the whole budget in 30 days. A burn rate of 14.4 spends 2% of the 30-day budget in 1 hour (14.4 × 1 h / 720 h = 0.02).

The Google SRE Workbook recommends alerting on burn rate over two windows at once: a long window that proves the problem is significant, and a short window (one twelfth of the long one) that proves it is still happening. That combination pages quickly for big outages and stops paging quickly after recovery.

| Severity | Burn rate | Long window | Short window | Budget spent before alert |
|---|---|---|---|---|
| Page | 14.4 | 1 hour | 5 minutes | 2% |
| Page | 6 | 6 hours | 30 minutes | 5% |
| Ticket | 1 | 3 days | 6 hours | 10% |

The rules, with recording rules to keep the alert expressions cheap:

```yaml
# rules/api-slo.yml
groups:
  - name: api-slo-recording
    rules:
      - record: job:http_errors:ratio_rate5m
        expr: |
          sum by (job) (rate(http_requests_total{code=~"5.."}[5m]))
            /
          sum by (job) (rate(http_requests_total[5m]))
      - record: job:http_errors:ratio_rate30m
        expr: |
          sum by (job) (rate(http_requests_total{code=~"5.."}[30m]))
            /
          sum by (job) (rate(http_requests_total[30m]))
      - record: job:http_errors:ratio_rate1h
        expr: |
          sum by (job) (rate(http_requests_total{code=~"5.."}[1h]))
            /
          sum by (job) (rate(http_requests_total[1h]))
      - record: job:http_errors:ratio_rate6h
        expr: |
          sum by (job) (rate(http_requests_total{code=~"5.."}[6h]))
            /
          sum by (job) (rate(http_requests_total[6h]))

  - name: api-slo-alerts
    rules:
      - alert: ApiErrorBudgetFastBurn
        expr: |
          job:http_errors:ratio_rate1h{job="api"} > (14.4 * 0.001)
          and
          job:http_errors:ratio_rate5m{job="api"} > (14.4 * 0.001)
        for: 2m
        labels:
          severity: page
          team: payments
        annotations:
          summary: "API is spending its 30-day error budget 14.4 times too fast"
          runbook_url: "https://runbooks.example.com/api-error-budget"
      - alert: ApiErrorBudgetSlowBurn
        expr: |
          job:http_errors:ratio_rate6h{job="api"} > (6 * 0.001)
          and
          job:http_errors:ratio_rate30m{job="api"} > (6 * 0.001)
        for: 15m
        labels:
          severity: page
          team: payments
        annotations:
          summary: "API is spending its 30-day error budget 6 times too fast"
          runbook_url: "https://runbooks.example.com/api-error-budget"
      - alert: Watchdog
        expr: vector(1)
        labels:
          severity: none
        annotations:
          summary: "Always firing. If this stops arriving, the alert pipeline is broken."
```

Check the example outage from the problem statement: 5% of requests failing is a burn rate of 0.05 / 0.001 = 50. The 5-minute window crosses the 1.44% threshold within a few minutes. The 1-hour window is slower, because it averages the new errors with an hour of healthy traffic: its ratio is about 5% × (minutes since start / 60), which passes 1.44% after 60 × 1.44 / 5 ≈ 17 minutes. Add the pipeline delay of about 3.5 minutes and the page arrives after about 20 minutes, instead of 50. A total outage, with every request failing, crosses both thresholds in under a minute and pages in about 4. That is the design: the bigger the fire, the faster the page.

The **Watchdog** alert always fires. Alertmanager sends it every minute to an external heartbeat service. If the heartbeat stops, that service pages through a separate path. This is a dead man's switch: it proves the whole alert path works, end to end.

Rules are checked in CI before they ship:

```anim
{
  "type": "terminal",
  "title": "Checking rules and routing in CI",
  "frames": [
    { "lines": ["$ promtool check rules rules/api-slo.yml"], "caption": "CI checks the rule file syntax and PromQL expressions." },
    { "lines": ["$ promtool check rules rules/api-slo.yml", "Checking rules/api-slo.yml", "  SUCCESS: 7 rules found"], "caption": "Four recording rules and three alerts parse correctly." },
    { "lines": ["$ promtool check rules rules/api-slo.yml", "Checking rules/api-slo.yml", "  SUCCESS: 7 rules found", "$ amtool check-config alertmanager.yml", "Checking 'alertmanager.yml'  SUCCESS"], "caption": "Simplified output: the routing config also validates before deploy." }
  ]
}
```

Notice that syntax checks do not prove an alert fires when it should. `promtool test rules` runs unit tests against synthetic series, and is worth adding for every paging alert.

Routing sends pages to the owning team, groups related alerts and suppresses noise during larger failures:

```yaml
# alertmanager.yml
route:
  receiver: default-ticket
  group_by: ["alertname", "cluster", "job"]
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 4h
  routes:
    - matchers: ['alertname="Watchdog"']
      receiver: heartbeat
      group_wait: 0s
      repeat_interval: 1m
    - matchers: ['severity="page"']
      receiver: oncall-pager

inhibit_rules:
  - source_matchers: ['alertname="ClusterUnreachable"']
    target_matchers: ['severity="page"']
    equal: ["cluster"]

receivers:
  - name: default-ticket
    webhook_configs:
      - url: "https://tickets.example.com/hooks/alertmanager"
  - name: oncall-pager
    webhook_configs:
      - url: "https://pager.example.com/hooks/alertmanager"
  - name: heartbeat
    webhook_configs:
      - url: "https://heartbeat.example.com/ping/alertmanager"
```

The inhibit rule means that when a whole cluster is unreachable, the 40 service alerts from that cluster do not page separately. One page says the cluster is down.

### Monitoring the monitoring

The observability system fails too, and it fails at the worst moment. Three rules keep it honest:

- **Keep the alert path short and independent.** Collectors evaluate rules locally and talk straight to Alertmanager. Alerting never waits on the long-term store, the log pipeline or dashboards.
- **Run pairs.** Two collectors scrape the same targets. Alertmanager runs as a cluster of 3 that gossips notification state, so each alert is sent once even though two collectors report it.
- **Watch from outside.** The Watchdog heartbeat and a small external probe check that the system as a whole still works. A second, very small collector in another region can scrape the main collectors' own `up` metrics.

## Bottlenecks and failure modes

- **Cardinality explosion.** A deploy adds a high-cardinality label. Memory climbs until the collector is killed and restarts, then is killed again while replaying its write-ahead log. Defence: `sample_limit`, relabel drops, a per-team series dashboard and an alert on head series growth.
- **Remote write falling behind.** If the long-term store slows, the collector's write queue grows. Local data and alerts are unaffected, but long-term dashboards show a gap. Watch the remote write lag metrics and size shards for peak.
- **Log ingest saturation.** Ingesters cannot keep up. The buffer queue grows and freshness drops from seconds to minutes. Scale ingesters on queue lag, not on CPU.
- **Expensive queries.** Someone searches 30 days of all logs for a word. In a label-indexed store that scans every chunk. Set per-query limits on time range and bytes scanned, and teach engineers to filter by labels first.
- **Alert fatigue returns.** Cause-based alerts creep back. Review every page weekly: was it actionable? Delete or demote alerts that were not.
- **Silent agent failure.** An agent on one host stops shipping. Nobody notices because no logs means no errors. Alert on "host has sent no logs for 15 minutes" from a metric the agent exposes, and on `up == 0` for its metrics endpoint.
- **Clock skew.** A host with a wrong clock sends samples with bad timestamps, which may be rejected as out of order or too old. Run time sync on every host and alert on clock offset.

## Trade-offs and alternatives

| Decision | Gains | Costs | Choose when |
|---|---|---|---|
| Pull-based metrics | Collector knows what should exist; `up` shows dead targets | Needs service discovery and network reach to targets | Long-running services in known networks |
| Push (OTLP) metrics | Works through firewalls, for short jobs | Silent target loss unless you track heartbeats | Batch jobs, serverless, edge devices |
| Label-indexed log store | Very cheap storage; simple operations | Slow broad full-text searches | Most operational logging |
| Full-text log index | Fast search for any word | High storage and memory cost | Security analytics, heavy ad-hoc search |
| Buffer queue for logs | Absorbs spikes; many consumers | Another stateful system to run | High volume or several log consumers |
| Burn-rate SLO alerts | Few, user-focused pages | Needs SLOs and good request metrics first | Any user-facing service |
| Threshold alerts on causes | Simple to write | Noisy, often not actionable | Tickets, not pages |

A managed observability vendor is a real alternative. It removes most of the operating work and usually costs more per gigabyte and per series. The same budgets and label contracts apply either way, because vendors also bill by volume and cardinality.

## Evolution

**At 10×** (4,000 hosts, 15 M series, 8 TB of logs per day):

- Shard collection: one collector pair per cluster or per region, with the long-term store giving a global query view.
- The long-term store becomes horizontally scaled, with separate write, read and compaction components.
- The log buffer becomes mandatory, and ingestion is partitioned by tenant (team) with per-tenant rate limits.
- Cost reports become monthly chargeback to teams.

**At 100×** (40,000 hosts):

- Aggregate at the edge: collectors run recording rules and forward only aggregated series for most metrics, keeping raw per-pod series local and short-lived.
- Logs are tiered: a few days hot and searchable, then cold in object storage and queried on demand with slower, cheaper scans.
- Adaptive sampling of logs and traces, with full fidelity for errors and slow requests.
- The observability platform has its own SLOs, for example "95% of logs searchable within 2 minutes", and its own on-call.

## Interview walkthrough

This is an SRE design interview. The interviewer wants to hear numbers early, a clear split between the metrics and logs paths, and an alerting strategy that starts from users.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Host and container counts, retention needs, full-text search needs, compliance, who pays |
| 5–12 | Estimate | 1.5 M series, 50 k samples/s, ~9 GB/day of metrics; 800 GB/day of logs, 9 MB/s average, 3× incident peak; hypothetical cost of two log store designs |
| 12–16 | Interfaces | `/metrics` pull, JSON logs to stdout, OTLP, rule files in Git, the five-label contract |
| 16–20 | Data | Series and streams as cost units; retention table; alert states |
| 20–27 | High level | Two pipelines sharing labels and object storage; alert path independent of logs; the alert sequence diagram |
| 27–40 | Deep dives | Cardinality multiplication and controls; buffers and backpressure; burn-rate alerts with numbers; Watchdog |
| 40–45 | Wrap-up | Failure modes of the monitoring system itself; 10× and 100× |

Likely follow-ups:

- **"Why not alert on CPU above 80%?"** High CPU is often fine, for example during a batch job. Users do not feel CPU; they feel errors and latency. Alert on SLO burn, and use CPU as a ticket-level capacity signal or a dashboard panel.
- **"How do you find which service is driving the log bill?"** Every stream carries `service` and `team` labels, so the ingest path can count bytes per label pair. Publish that as a metric and a weekly report.
- **"The collector restarts and loses an hour of data. Why, and how do you prevent it?"** Usually memory exhaustion from a cardinality spike. Prevent it with `sample_limit` and relabel drops; recover faster by keeping the second replica, so dashboards fall back to it while the first replays its write-ahead log.

## Further reading

- [Prometheus: Storage](https://prometheus.io/docs/prometheus/latest/storage/): on-disk format, the bytes-per-sample estimate, retention flags and remote storage integration.
- [Prometheus: Alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/): rule syntax, `for`, labels and annotations.
- [Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/): routing trees, grouping, inhibition and receivers.
- [Google SRE Workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/): the derivation of multiwindow, multi-burn-rate alerts used here.
- [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/): a vendor-neutral agent and gateway for metrics, logs and traces.
- [OpenMetrics specification](https://github.com/prometheus/OpenMetrics/blob/main/specification/OpenMetrics.md): the exposition format for metrics endpoints.
