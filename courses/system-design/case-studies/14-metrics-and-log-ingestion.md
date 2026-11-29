---
title: "Metrics and Log Ingestion"
slug: 14-metrics-and-log-ingestion
order: 14
summary: "Design an observability backend that ingests 10 million metric samples and 1 million log lines per second, stores them cheaply with time-series compression and downsampling, and keeps cardinality under control."
level: advanced
estimatedMinutes: 80
status: draft
prerequisites: [11-asynchronous-processing, 12-replication-and-partitioning, 13-search-media-and-object-storage, 20-observability]
tags: [observability, time-series, compression, downsampling, cardinality, kafka, object-storage]
lastReviewed: 2026-11-29
---

## Problem

A company runs 50,000 hosts and many thousands of services. Engineers need dashboards, alerts and the ability to search logs during an incident. A commercial vendor would cost millions per year at this volume, so the platform team is building an internal observability backend for metrics and logs (traces are a separate project).

The workload is the opposite of most products: **writes vastly outnumber reads**, data is append-only and time-ordered, most data is never read after the first day, and the moment it matters most (an outage) is exactly when write volume spikes and readers pile in. The design problems are a durable ingestion pipeline with backpressure, a storage format that makes a sample cost about 2 bytes, retention through downsampling, and **cardinality**: the number of distinct time series, which can silently grow until the system falls over.

## Requirements

### Functional

1. Ingest metrics (counters, gauges, histograms) with labels, via OpenTelemetry (OTLP) and Prometheus remote-write.
2. Ingest structured and unstructured logs with labels (service, environment, host, level).
3. Query metrics with a PromQL-style language over arbitrary time ranges: rates, aggregations by label, quantiles from histograms.
4. Search logs by labels and time range, with substring or regular expression filters on the line.
5. Evaluate alert rules every 30 seconds and send notifications.
6. Retention: raw metrics 15 days, 5-minute rollups 13 months, 1-hour rollups 3 years; logs 7 days hot, 90 days cold.
7. Multi-team: per-team quotas and usage reporting.

### Non-functional

1. Ingest availability 99.9%; agents buffer locally so short outages do not lose data.
2. Freshness: a sample is queryable within 30 seconds of being produced (alerts depend on it).
3. Query latency: p95 under 2 s for a dashboard panel over the last 6 hours; log search over 1 hour p95 under 5 s.
4. Durability: acknowledged data survives the loss of any single node or zone.
5. Cost: dominated by storage and compute; target under a fixed budget per million active series.
6. Degrade gracefully: under overload, prefer delaying or sampling low-priority data over dropping alerts.

## Assumptions and estimates

1. 50,000 hosts.
2. Each host exposes on average 2,000 active series (host, container and application metrics).
3. Collection interval 10 seconds.
4. Compressed sample on disk costs about 2 bytes including index overhead (Gorilla-style compression achieves around 1.37 bytes per sample on real data; we round up for index and metadata).
5. On the wire, a sample costs about 15 bytes after batching and compression (labels are sent per series per batch).
6. Each host emits on average 20 log lines/s of about 300 bytes; during incidents this triples.
7. Logs compress about 10x with a general-purpose compressor.
8. 50,000 alert rules evaluated every 30 seconds; 3,000 engineers, about 300 dashboards open at any time, each refreshing 20 panels every 30 seconds.
9. Replication factor 3 for in-flight data; long-term blocks live in object storage, which provides its own durability.

**Metrics ingest**

- Active series = `50,000 × 2,000 = 100,000,000`.
- Samples per second = `100,000,000 ÷ 10 s = 10,000,000 samples/s`.
- Wire bandwidth = `10,000,000 × 15 B = 150 MB/s` (1.2 Gbit/s).

**Metrics storage**

- Raw: `10,000,000 × 2 B = 20 MB/s`; per day `20 MB/s × 86,400 s = 1.728 TB/day`; 15 days `25.9 TB` in object storage.
- Recent in-memory/WAL window (2 hours) with RF 3: `20 MB/s × 7,200 s × 3 = 432 GB` across ingesters.
- 5-minute rollups store 5 aggregates (min, max, sum, count, last), about 10 bytes compressed per series per 5 minutes versus `30 samples × 2 B = 60 B` raw, a 6x reduction: `1.728 TB ÷ 6 = 288 GB/day`; 13 months (395 days) `113.8 TB`.
- 1-hour rollups: `288 GB ÷ 12 = 24 GB/day`; 3 years `24 × 1,095 = 26.3 TB`.
- Total metrics in object storage ≈ `25.9 + 113.8 + 26.3 = 166 TB`. Note that the rollup tier, not raw data, dominates long-term storage, so which aggregates we keep matters.

**Logs**

- Lines per second = `50,000 × 20 = 1,000,000 lines/s` average; `3,000,000` during incidents.
- Raw volume = `1,000,000 × 300 B = 300 MB/s`; per day `25.92 TB`.
- Compressed: `2.59 TB/day`. Hot tier 7 days on SSD with RF 2: `2.59 × 7 × 2 = 36.3 TB`. Cold tier 90 days in object storage: `2.59 × 90 = 233 TB`.
- Peak raw ingest during incidents = `900 MB/s`, which the buffer layer must absorb.

**Queries**

- Alert evaluations = `50,000 ÷ 30 s ≈ 1,667/s`, each touching a few hundred series over a few minutes of data.
- Dashboard panels = `300 × 20 ÷ 30 s = 200 queries/s` in normal times; 5-10x during incidents.

## API

Ingest uses standard protocols so existing agents work unchanged. See [API design](../lessons/05-api-design.md).

```http
POST /v1/metrics
Content-Type: application/x-protobuf
Content-Encoding: gzip
X-Tenant: payments-team
<OTLP ExportMetricsServiceRequest: resource {service.name=checkout, host=ip-10-2-3-4},
  sum http_requests_total {method=POST, route=/pay, status=200} value=88213 ts=1764424930000 ...>

200 OK
{"partialSuccess": {"rejectedDataPoints": 12, "errorMessage": "series limit exceeded for metric user_requests_total"}}
```

```http
POST /v1/logs
Content-Type: application/json
X-Tenant: payments-team
{"resourceLogs": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "checkout"}}]},
  "scopeLogs": [{"logRecords": [{"timeUnixNano": "1764424930123000000", "severityText": "ERROR",
    "body": {"stringValue": "psp timeout after 3000ms order=or_5521"}}]}]}]}

200 OK
```

When the pipeline is overloaded the gateway returns `429 Too Many Requests` with `Retry-After: 5` (or `503`), and agents back off and buffer to local disk.

Query endpoints:

```http
GET /v1/query_range?query=sum by (route) (rate(http_requests_total{service="checkout",status=~"5.."}[5m]))
    &start=2026-11-29T08:00:00Z&end=2026-11-29T14:00:00Z&step=60s
200 OK
{"status": "success", "data": {"resultType": "matrix", "result": [
  {"metric": {"route": "/pay"}, "values": [[1764403200, "0.42"], [1764403260, "0.51"]]}]},
 "stats": {"seriesScanned": 312, "samplesScanned": 112320, "resolution": "raw"}}
```

```http
GET /v1/logs/query?selector={service="checkout",level="ERROR"}&filter=psp timeout
    &start=2026-11-29T13:00:00Z&end=2026-11-29T14:00:00Z&limit=500
200 OK
{"lines": [{"ts": "2026-11-29T13:58:02.123Z", "labels": {"host": "ip-10-2-3-4"}, "line": "psp timeout after 3000ms order=or_5521"}],
 "stats": {"chunksScanned": 418, "bytesScanned": 2100000000}}
```

```http
GET /v1/cardinality?tenant=payments-team&top=10
200 OK {"activeSeries": 2104331, "limit": 3000000,
        "topMetrics": [{"name": "http_request_duration_seconds_bucket", "series": 640000}]}
```

## Data model

| Object | Key / layout | Access pattern |
|---|---|---|
| Series identity | `series_id = hash(tenant, sorted(label pairs))` (64-bit) | Computed on ingest; routes the series to an ingester |
| Inverted index (postings) | `(tenant, label_name, label_value) -> sorted list of series_id` | Label matchers intersect postings lists |
| Symbol table | interned label names and values per block | Shrinks index size |
| Chunk | `(series_id, start_ts) -> compressed samples` (about 120 samples or 2 hours, whichever first) | Sequential read per series and time range |
| Block (object storage) | directory per tenant per 2 h (later compacted to 24 h): `index`, `chunks/000001...`, `meta.json` (min/max time, resolution, stats) | Immutable; queried by time range |
| Rollup blocks | same layout, resolution `5m` or `1h`, with aggregate chunks (min, max, sum, count, last) | Used for long-range queries |
| Log stream | `stream_id = hash(tenant, sorted(stream labels))` | Low-cardinality labels only (service, env, level, host) |
| Log chunk | `(stream_id, start_ts, end_ts) -> compressed lines` (target 1-2 MB compressed) | Fetched by stream and time; filtered by brute-force scan |
| Log index | `(tenant, day, label pair) -> stream_ids`; `stream_id -> chunk refs` | Small, a few GB per day |
| Usage and limits | `tenant -> {active_series, samples_per_s, log_bytes_per_s, limits}` | Read by gateway on every request (cached) |

The key decision for logs is to index **only the labels**, not every word in the line. This keeps the index around 1% of the data instead of 50-100% for a full-text index, at the cost of scanning chunks for the text filter. See [Search, media and object storage](../lessons/13-search-media-and-object-storage.md).

## High-level design

```mermaid
flowchart LR
  subgraph Hosts
    AG[Agent / OTel collector: scrape, batch, disk buffer]
  end
  AG -->|OTLP / remote write| GW[Ingest gateway: auth, limits, validation]
  GW --> K[(Durable log: partitions by series / stream hash)]
  K --> ING[Metric ingesters: head block in memory + WAL]
  K --> LING[Log ingesters: per-stream chunk builders]
  ING -->|2 h blocks| OBJ[(Object storage)]
  LING -->|chunks + index| OBJ
  LING --> HOT[(Hot log tier: SSD, 7 days)]
  CMP[Compactor + downsampler] <--> OBJ
  Q[Query frontend: split, cache, limits] --> QR[Queriers]
  QR --> ING
  QR --> OBJ
  QR --> HOT
  RULER[Rule evaluator / alerting] --> Q
  RULER --> NOTIFY[Alert notifications]
  UI[Dashboards / log explorer] --> Q
```

Notice that the durable log decouples ingestion from storage, so a slow ingester or compaction does not push back on 50,000 agents, and that recent data is read from ingesters while older data is read from object storage.

The ingest gateway authenticates tenants, enforces per-tenant rate and series limits, validates labels and writes batches to a partitioned durable log (Kafka or similar; see [Asynchronous processing](../lessons/11-asynchronous-processing.md)). Metric ingesters consume partitions, keep the last 2 hours of each series in memory (the "head block") backed by a write-ahead log, and every 2 hours cut an immutable block to object storage. A compactor merges small blocks into larger ones and produces rollups. Queriers fan out to ingesters for recent data and to object storage for older blocks.

The critical path is a sample from an application to an alert:

```mermaid
sequenceDiagram
  participant A as Agent
  participant G as Ingest gateway
  participant K as Durable log
  participant I as Ingester (3 replicas)
  participant R as Rule evaluator
  participant N as Notifier
  A->>A: scrape every 10 s, batch 5 s, compress
  A->>G: POST /v1/metrics (tenant token)
  G->>G: auth, rate limit, series-limit check
  G->>K: produce to partition hash(series_id) (acks=all)
  K-->>G: ack
  G-->>A: 200 (agent drops batch from buffer)
  K->>I: consume batch
  I->>I: append to WAL, then head chunk
  loop every 30 s
    R->>I: evaluate rate(errors[5m]) > 0.05
    I-->>R: current values
    R->>R: condition true for 2 min (for: 2m)
    R->>N: fire alert (dedupe key)
  end
```

Notice that the agent only drops data after the durable log has acknowledged it, which is what gives at-least-once delivery end to end.

## Deep dives

### 1. The ingestion pipeline and backpressure

**Agents** do more work than they appear to: they scrape or receive metrics, attach resource labels (host, region, service), batch for 5 seconds or 1 MB, compress, and keep a **disk buffer** (for example 1 GB, roughly an hour of a busy host's data) so a backend outage of several minutes loses nothing. They retry with exponential backoff and jitter on `429` and `5xx` (see [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md)).

**The gateway** is stateless and horizontally scaled. It enforces, per tenant: samples per second, bytes per second, maximum labels per series, maximum label value length, and active series per metric. Rejections are reported in a partial-success response so the agent does not retry data that will never be accepted.

**The durable log** is the shock absorber. At 150 MB/s of metrics plus about 60 MB/s of compressed logs, with RF 3, the cluster writes about 630 MB/s to disk, which is a modest Kafka-style cluster. With 24 hours of retention in the log, ingesters can fall behind for hours during a bad deploy and catch up afterwards. Partitioning by `series_id` hash means one series always lands on one partition, which keeps samples in order and lets each ingester own a set of partitions. Partitioning by tenant would be simpler but creates hot partitions for big teams.

**Ingesters** consume their partitions and append to a WAL before acknowledging the offset. Each series lives on three ingesters (three consumer groups, or replicas assigned by a hash ring), so the loss of one ingester does not lose the head block. Queries deduplicate across replicas. Because delivery is at-least-once, a retried batch may arrive twice; samples with an identical `(series_id, timestamp)` are deduplicated on append, and out-of-order samples within a small window (for example 10 minutes) are accepted into a separate out-of-order buffer instead of rejected.

**Priority under overload.** During an incident, log volume triples and engineers hit dashboards hard. The gateway classifies traffic: metrics used by alert rules and SLOs are top priority; debug-level logs are lowest. If the log is filling faster than ingesters drain it, the gateway sheds or samples low-priority classes first (for example, keep 1 in 10 debug lines), and reports it in usage metrics so teams know.

### 2. Time-series storage, compression and downsampling

**Why a general database is a poor fit.** Storing `(series_id, timestamp, value)` rows in a B-tree costs at least 24 bytes per sample plus index overhead, so 10 million samples/s would be more than 20 TB/day. Time-series data has structure that a specialized format exploits: timestamps arrive at near-regular intervals, and consecutive values of a series are often equal or close.

**Gorilla-style chunk compression**, described in Facebook's Gorilla paper and used by Prometheus and many others:

- **Timestamps** use delta-of-delta encoding. With a 10-second interval, the deltas are 10, 10, 10, 11, 10, so the delta-of-delta is mostly 0, which is encoded in a single bit.
- **Values** are XORed with the previous value. Equal values XOR to zero (one bit). Close floating-point values share sign, exponent and leading mantissa bits, so only the meaningful bits in the middle are stored, with short headers for leading and trailing zero counts.
- On real production data this averages about 1.37 bytes per sample, compared with 16 bytes uncompressed.

**Blocks.** The head block holds the last 2 hours in memory as open chunks. Every 2 hours it is cut into an immutable block: an index file (symbol table, postings lists, series to chunk references) and chunk files. Blocks are uploaded to object storage and the local copy is deleted after a safety period. The compactor merges 2-hour blocks into 24-hour blocks, which shrinks the index (each series is listed once instead of 12 times) and speeds up long queries. Immutable blocks in object storage make the storage tier cheap and simple: no replication protocol, durability provided by the object store, and any querier can read any block. See [Storage engine internals](../lessons/07-storage-engine-internals.md).

**Query path.** A selector like `http_requests_total{service="checkout", status=~"5.."}` becomes: look up postings for `__name__=http_requests_total` and `service=checkout`, intersect them (sorted lists, so linear merge), then filter series whose `status` matches the regex. Only those series' chunks in the time range are read. The query frontend splits long queries into per-day pieces, runs them in parallel and caches results for completed time ranges, which makes repeated dashboard loads cheap.

**Downsampling.** A query over 30 days at 10-second resolution touches `30 × 8,640 = 259,200` samples per series, and dashboards cannot draw more than about a thousand points anyway. The compactor produces 5-minute and 1-hour rollup blocks. Each rollup point stores **min, max, sum, count and last** (or for counters, the increase), not just an average, because:

- an average of averages is wrong; `sum ÷ count` gives the correct average over any larger window;
- `max` preserves spikes that an average would hide (a 30-second latency spike disappears in a 1-hour average);
- `last` and counter increases allow `rate()` to be computed correctly at the coarse resolution.

The query engine picks the coarsest resolution whose step is still smaller than the requested `step`, and the response reports which resolution was used. Percentiles cannot be rolled up from percentiles; histograms must be rolled up bucket by bucket so quantiles can be recomputed.

### 3. Cardinality: the silent killer

**Cardinality** is the number of distinct label combinations, that is, distinct series. Cost scales with active series far more than with sample rate: each active series needs memory in the head block (roughly 1-4 KB including index entries), an entry in postings lists, and its own chunks.

Cardinality multiplies. A histogram `http_request_duration_seconds` with 12 buckets, labels `method` (5 values), `route` (200), `status` (15) and `pod` (300) has potentially `12 × 5 × 200 × 15 × 300 = 54,000,000` series from one metric, though in practice only combinations that actually occur exist. Adding a `user_id` label with a million values would multiply this into the billions. One careless deploy can double total series in minutes and exhaust ingester memory, taking down ingestion for everyone.

Controls, from cheapest to most involved:

1. **Limits at the gateway**: maximum active series per tenant and per metric name, maximum distinct values per label per metric. New series beyond the limit are rejected (existing series keep working), and the rejection is visible to the owning team.
2. **Label hygiene rules**: reject or strip label names known to be unbounded (`user_id`, `request_id`, `email`, `url` with query strings); normalize routes to templates (`/orders/{id}` instead of `/orders/8832`). Such identifiers belong in logs or traces, not metric labels.
3. **Visibility**: a cardinality API and dashboard showing top metrics and labels by series count, and the growth rate per tenant over 24 hours. Most explosions are found by a "new series created per minute" alert.
4. **Aggregation at the edge**: drop the `pod` label for metrics that are only ever queried by service, via recording rules or agent-side aggregation.
5. **Exemplars**: attach a sample trace id to histogram buckets instead of high-cardinality labels, so engineers can jump from a slow bucket to a specific trace.

**Churn** is cardinality over time. Every deploy in a container platform creates new `pod` label values, so a service with 300 pods deploying 10 times a day creates 3,000 new series per metric per day. Active series in the head block may be stable, but the index of a 24-hour block includes every series that existed that day. Block compaction and query planning must account for churned series, and short-lived series are a common reason why "the same" dashboard gets slower over a long range.

## Alternatives considered

| Decision | Chosen | Alternative | Trade-off |
|---|---|---|---|
| Metrics storage | Custom blocks with Gorilla-style chunks in object storage | Wide-column store (one row per series per time bucket) | Wide-column stores scale writes well but cost more per sample and need careful compaction tuning |
| Metrics storage | Same | Columnar OLAP database | Excellent for ad-hoc analytics on events; less efficient for very many tiny series and PromQL semantics |
| Log indexing | Labels only + chunk scanning | Full-text inverted index on every term | Full-text gives fast needle-in-haystack search but the index can be as big as the data and ingestion is far more expensive |
| Buffering | Durable partitioned log | Direct write from gateway to ingesters | Direct is simpler and lower latency but couples agent retries to storage health |
| Collection | Push via OTLP plus pull scraping where used | Pull only | Pull gives a built-in health signal (scrape failed), push suits short-lived jobs and serverless |
| Long-term data | Downsampled rollups | Keep raw forever | Raw forever costs about 630 TB/year and slows long queries |

## Bottlenecks and failure modes

- **Cardinality explosion**: the most common cause of outages for these systems. Per-metric limits and rapid detection are essential.
- **Query of death**: a dashboard asking for `{__name__=~".+"}` over 30 days can scan terabytes. The query frontend enforces limits on series scanned, bytes fetched and duration per query, and rejects with a clear message.
- **Incident thundering herd**: everyone opens the same dashboards at once. Results caching in the query frontend and deduplication of identical in-flight queries reduce load.
- **Ingester failure**: a replica is lost; the other two serve queries; a replacement replays the WAL or the durable log from its last committed offset.
- **Object storage latency**: long-range queries depend on it; caching block indexes and frequently read chunks on querier SSDs keeps p95 down.
- **Clock skew on hosts**: samples with timestamps far in the future or past are rejected beyond a window, otherwise one bad host can create blocks spanning years.
- **Alerting on the system itself**: the observability platform must be monitored by something independent (a small separate instance or an external probe), or its own outage will go unnoticed. See [Observability](../lessons/20-observability.md).

## Security and abuse

- **Tenant isolation**: every request is authenticated and carries a tenant id that the gateway stamps on every series; queries are scoped to the caller's tenants. Cross-tenant queries require explicit grants.
- **Sensitive data in logs**: logs routinely contain tokens, emails and card numbers by accident. Agents and the gateway apply redaction rules (patterns for keys, card numbers, emails); access to raw logs is audited; retention limits reduce exposure. Treat the log store as containing personal data.
- **Resource abuse**: per-tenant ingest and query limits prevent one team (or a compromised agent) from exhausting shared capacity, the same noisy-neighbor problem covered in [Multi-tenant SaaS](16-multi-tenant-saas.md).
- **Integrity**: agents authenticate with per-host credentials rather than one shared key, so a compromised host cannot inject data as another service.
- **Query injection**: query strings are parsed by the query engine, never concatenated into another language; regex matchers have complexity limits to avoid catastrophic backtracking. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs**:

- Ingest: 99.9% of well-formed requests within limits accepted (2xx) over 28 days.
- Freshness: 99% of samples queryable within 30 s; alert evaluation lag under 60 s.
- Query: 95% of dashboard queries over 6 hours return within 2 s.
- Durability: no acknowledged data loss.

**Key metrics** (the platform monitoring itself): accepted and rejected samples/s by reason; durable-log consumer lag per partition; head-block series count and memory per ingester; new series per minute per tenant; WAL replay time; block upload failures; compaction backlog; query latency and samples scanned; cache hit ratio; alert evaluation duration and missed evaluations.

**Alerts**: consumer lag above 2 minutes (freshness at risk); ingester memory above 80%; new-series rate 5x above baseline for a tenant; compaction backlog above 6 hours; rule evaluations missed; object storage error rate above 1%. See [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md).

**Cost drivers**: ingester memory (proportional to active series, about 100 million series × 3 replicas × a few KB = hundreds of GB of RAM), object storage (about 166 TB metrics plus 233 TB cold logs), the hot log SSD tier, and query compute. Show each team its usage (active series, log GB/day) and cost; usage visibility alone often cuts log volume by 20-40% because teams delete debug logging they forgot about. Sampling verbose logs and shortening raw metrics retention are the biggest levers.

## Evolution

**At 10x (1 billion active series, 10 million log lines/s):** shard ingesters and the durable log by tenant group into independent cells so a cardinality explosion in one cell cannot affect others; move log storage to a columnar format with bloom filters per chunk to skip chunks that cannot contain a search term; add per-tenant query queues with fair scheduling.

**At 100x:** treat metrics, logs and traces as one telemetry pipeline with shared collection, routing, redaction and tiered storage, and generate metrics from traces and logs at ingest (for example, error counts derived from log lines) so fewer raw signals need to be kept. Push more aggregation to the edge (agents compute histograms and drop per-pod labels). The constant across scales: the durable buffer, immutable blocks in object storage, and strict cardinality limits.

## Interview-style questions

1. Why does cardinality matter more than sample rate for cost?

<details><summary>Answer</summary>

Each active series has a fixed cost regardless of how often it is sampled: memory in the head block, entries in the inverted index and its own chunks. Compression makes additional samples in an existing series cost about 1-2 bytes, but each new series costs kilobytes of memory and index. A label with unbounded values multiplies the number of series and can exhaust memory even if total sample rate barely changes.
</details>

2. How does delta-of-delta encoding make timestamps cheap?

<details><summary>Answer</summary>

Samples arrive at a nearly fixed interval, so consecutive deltas are almost identical. Storing the difference between consecutive deltas yields mostly zeros, which are encoded in a single bit, with variable-length encodings for small deviations. A chunk of 120 regularly spaced timestamps compresses to little more than its first timestamp and interval.
</details>

3. Why keep min, max, sum and count in rollups instead of just the average?

<details><summary>Answer</summary>

An average of averages is mathematically wrong when windows have different counts, while `sum ÷ count` gives the correct average over any combined window. `max` and `min` preserve spikes and dips that averages hide, which is what engineers look for during incidents. Counters need increases (or last values) for correct rates. Storing these aggregates lets coarse data answer most questions correctly.
</details>

4. What happens if the storage layer is down for 20 minutes?

<details><summary>Answer</summary>

Agents keep sending to the gateway, which keeps writing to the durable log, which retains 24 hours. Ingesters (or block uploads) catch up when storage recovers, so data arrives late but is not lost. If the gateway or log is also down, agents buffer to local disk and retry with backoff. Alerts on recent data may be delayed, so the rule evaluator should alert on its own staleness.
</details>

5. Why index only labels for logs instead of all words?

<details><summary>Answer</summary>

A full-text index on every term can be as large as the data itself and makes ingestion several times more expensive, while most log queries are narrowed by service, environment and time first. Indexing labels keeps the index around 1% of the data; the text filter then scans compressed chunks for the selected streams, which is fast enough when parallelized over object storage. Full-text indexing can be added selectively for high-value audit logs.
</details>

## Further reading

- [Gorilla: A Fast, Scalable, In-Memory Time Series Database (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf) - the primary source for delta-of-delta and XOR compression.
- [Prometheus: Storage](https://prometheus.io/docs/prometheus/latest/storage/) - official description of head blocks, WAL, 2-hour blocks and compaction.
- [Prometheus: Metric and label naming](https://prometheus.io/docs/practices/naming/) - official guidance on labels, including the warning against unbounded label values.
- [OpenTelemetry Protocol (OTLP) specification](https://opentelemetry.io/docs/specs/otlp/) - the wire protocol for metrics and logs used in this design.
- [Grafana Loki documentation](https://grafana.com/docs/loki/latest/) - first-party docs of a log system that indexes labels only and stores chunks in object storage.
- [Apache Kafka documentation](https://kafka.apache.org/documentation/) - partitions, replication and retention for the durable buffer.
- Course lessons: [Observability](../lessons/20-observability.md), [Storage engine internals](../lessons/07-storage-engine-internals.md), [Asynchronous processing](../lessons/11-asynchronous-processing.md).
