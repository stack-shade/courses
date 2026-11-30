---
title: "Design an analytics warehouse"
subtitle: "CDC, ELT, star schemas, column stores and freshness"
---

<!-- layout: title -->
# Design an analytics warehouse
Move reporting off production without losing a single cent

???
This case study moves dashboards off a production PostgreSQL database into a columnar warehouse. We will capture changes from the write-ahead log, model a star schema, and set a freshness target we can measure. Treat it as a database design interview.

---

<!-- layout: statement -->
# OLTP and OLAP want opposite storage layouts
Checkout reads a few rows; a dashboard reads billions of rows but four columns.

???
The production database is tuned for small, indexed reads and writes. A revenue dashboard scans most of a 90-day range. Running both on the same machine hurts both, so we separate them.

---

<!-- layout: bullets -->
# Requirements
- Revenue, orders and refunds by product, country, segment and channel
- History-correct: old orders keep the customer's old country
- **Under 15 minutes** stale for operational dashboards
- Finance days closed by 06:00 UTC and exact to the cent
- Under 5% extra CPU on the production primary

???
The functional list is about slicing measures by attributes. The non-functional list is what shapes the design: freshness, exactness, and no harm to production. Write the freshness definition down: now minus the commit time of the newest fully applied change.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **15 M** order lines per day, **5.5 B** per year
- **2,200/s** change events at peak
- **162 GB** read by the 90-day query in a row store
- **~5 GB** read by the same query in a column store

???
Fifteen million lines a day gives five and a half billion a year. The heaviest dashboard reads one point three five billion rows. In a row store that is 162 gigabytes; reading only four compressed columns is about five. That thirty-fold gap decides the storage choice.

---

<!-- layout: diagram -->
# The pipeline
```mermaid
flowchart LR
    PG[("OLTP primary")] -->|"WAL via slot"| CDC["CDC connector"]
    CDC --> LOG["Change log"]
    LOG --> RAW[("raw changes")]
    RAW --> ELT["ELT every 5 min"]
    ELT --> DW[("Star schema")]
    DW --> BI["Dashboards"]
```
Load raw first, transform inside the warehouse: ELT.

???
Changes leave production through a logical replication slot. A connector writes them to a durable log, a loader appends them to a raw table, and ELT jobs build the star schema every five minutes. Keeping raw data means any table can be rebuilt after a transform bug.

---

<!-- layout: compare -->
# Why CDC beats an updated_at extract
## Batch extract
- Misses deleted rows
- Skips rows whose transactions commit late
- Collapses several changes into one
- Scans hot tables on production
## CDC from the WAL
- Every committed change, in commit order
- Deletes included
- Consistent snapshot, then a stream
- Production only decodes WAL it already writes

???
The updated-at query looks simple but loses data in two quiet ways: deletes and late commits. Change data capture reads the write-ahead log, which already has every committed change in order. It starts with a snapshot at a fixed log position and streams from there.

---

<!-- layout: bullets -->
# The slot is the operational risk
- A slot keeps WAL until the consumer confirms it
- A stopped connector can fill the primary's disk
- Alert on retained WAL bytes per slot
- Cap with `max_slot_wal_keep_size` (PostgreSQL 13+)
- Heartbeat table keeps the watermark moving when idle

???
The replication slot is what makes CDC lossless, and it is also what can take production down. If the connector stops, WAL accumulates. Alert early, cap retention, and accept a re-snapshot if the cap is hit. A heartbeat row stops false staleness alarms at night.

---

<!-- layout: diagram -->
# Star schema
```mermaid
flowchart LR
    F["fact_order_line"] --> D["dim_date"]
    F --> C["dim_customer SCD2"]
    F --> P["dim_product SCD2"]
    F --> H["dim_channel"]
    R["fact_refund"] --> D
    R --> C
    R --> P
```
Grain: one order line at the moment of purchase.

???
The fact table holds one row per order line with additive measures in integer cents. Every dimension is one join away. Refunds are a separate fact so that closed days never change when a refund arrives weeks later.

---

<!-- layout: anim -->
# SCD type 2: keep history by versioning
```anim
{
  "type": "table",
  "title": "Customer 42 moves from DE to FR",
  "columns": ["key", "country", "valid_from", "valid_to", "current"],
  "frames": [
    { "rows": [["901", "DE", "2025-01-01", "infinity", "yes"]], "caption": "One current version. October orders point to key 901." },
    { "rows": [["901", "DE", "2025-01-01", "2026-11-30", "no"]], "highlight": [[0, 3], [0, 4]], "caption": "Close the current version at the change time." },
    { "rows": [["901", "DE", "2025-01-01", "2026-11-30", "no"], ["1733", "FR", "2026-11-30", "infinity", "yes"]], "highlightRows": [1], "caption": "Open a new version with a new surrogate key." }
  ]
}
```
No fact row changes; old facts already point at the old version.

???
First, the customer has one current row, key 901. When they move, we close that row at the change time. Then we open a new row with key 1733. October orders keep pointing at 901 and still count for Germany.

---

<!-- layout: code -->
# Append facts idempotently
```sql
INSERT INTO dw.fact_order_line (date_key, placed_at, customer_key,
  product_key, channel_key, order_id, line_no, quantity,
  gross_cents, discount_cents, net_cents)
SELECT ...
FROM batch_lines i
JOIN stg.orders o      ON o.order_id = i.order_id
JOIN dw.dim_customer c ON c.customer_id = o.customer_id
                      AND o.placed_at >= c.valid_from
                      AND o.placed_at <  c.valid_to
ON CONFLICT (date_key, order_id, line_no) DO NOTHING;
```

???
Each new line joins to the customer version valid when the order was placed. The conflict clause makes a replayed batch harmless, which matters because the connector delivers at least once. Load dimensions before facts, or the inner join silently drops rows.

---

<!-- layout: anim -->
# Why the column store wins
```anim
{
  "type": "bars",
  "title": "Data read for the 90-day query (illustrative)",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Row store", "value": 162 }], "caption": "Row store reads every column: about 162 GB." },
    { "bars": [{ "label": "Row store", "value": 162 }, { "label": "4 columns raw", "value": 27 }], "highlight": ["4 columns raw"], "caption": "Read only four columns: 27 GB." },
    { "bars": [{ "label": "Row store", "value": 162 }, { "label": "4 columns raw", "value": 27 }, { "label": "Compressed", "value": 5.4 }], "highlight": ["Compressed"], "caption": "Compress about 5x: roughly 5.4 GB." }
  ]
}
```

???
The first bar is the row store, which must read whole rows. The second reads only the four needed columns. The third adds compression. Partition pruning, zone maps and vectorised execution add more on top, but column pruning is most of the win.

---

<!-- layout: bullets -->
# Freshness you can trust
- Watermark advances in the same transaction as its batch
- Every step idempotent, so retries repeat the same result
- Worst case about 12 minutes against a 15-minute target
- Daily reconciliation of counts and sums closes finance days

???
The watermark and the data it describes commit together, so the displayed staleness is never a lie. The four stages add up to about twelve minutes in the worst case. Finance only reads days that a reconciliation job has matched against the source.

---

<!-- layout: compare -->
# At 10x and at 100x
## 10x: 150 M lines per day
- Parallel ELT per touched partition
- Rollup tables for hot tiles
- Distribute facts, replicate dimensions
## 100x: add clickstream
- Open columnar files on object storage
- Streaming for a few sub-minute metrics
- Micro-batch and nightly for the rest

???
At ten times the volume, the batch has to stay under five minutes, so we parallelise and add rollups. At a hundred times, raw data moves to open file formats on object storage. The core rules survive both steps: append-only facts, kept raw data, and measured freshness.

---

<!-- layout: quiz -->
# A refund arrives 3 weeks after the sale. What should happen?
- Update the sale row's net amount in the fact table
- Insert a row into a separate refund fact (correct)
- Rebuild the whole fact table
- Ignore it until month end

???
Insert a new refund fact dated on the refund. Updating the sale row would change a closed day and break finance's numbers. It would also force an expensive update in a column store.

---

<!-- layout: recap -->
# Recap
- Separate OLTP and analytics; production never serves scans
- CDC from the WAL; watch slot retention closely
- Star schema at a declared grain, SCD2 for history
- Columnar storage reads about 30x less for this workload
- Idempotent batches, transactional watermarks, daily reconciliation

???
We moved dashboards off production with change data capture and an ELT pipeline. The star schema keeps queries simple and history correct. Columnar storage makes the scans cheap. Freshness is measured and shown, and finance numbers are reconciled every day.
