---
title: "Design an analytics warehouse"
slug: "05-analytics-warehouse"
number: 5
level: "advanced"
summary: "Move reporting off the production database into a columnar warehouse, using change data capture from the write-ahead log, an ELT pipeline, a star schema with slowly changing dimensions and a measured freshness target."
afterLesson: "24-column-stores-and-analytics"
estimatedMinutes: 60
status: "review"
sources:
  - title: "PostgreSQL documentation: logical decoding"
    url: "https://www.postgresql.org/docs/current/logicaldecoding.html"
  - title: "PostgreSQL documentation: logical replication"
    url: "https://www.postgresql.org/docs/current/logical-replication.html"
  - title: "PostgreSQL documentation: MERGE"
    url: "https://www.postgresql.org/docs/current/sql-merge.html"
  - title: "Kimball Group: dimensional modeling techniques"
    url: "https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/"
  - title: "Debezium connector for PostgreSQL"
    url: "https://debezium.io/documentation/reference/stable/connectors/postgresql.html"
  - title: "C-Store: a column-oriented DBMS (Stonebraker et al., VLDB 2005)"
    url: "https://www.vldb.org/archives/website/2005/program/paper/thu/p553-stonebraker.pdf"
---

## The problem

An online shop runs on one PostgreSQL primary with two read replicas. The primary holds 2 TB. It serves the checkout, the account pages and the admin tools well: most queries touch a handful of rows through an index and finish in a few milliseconds.

Then the business asks for dashboards. "Revenue by product category per day for the last 90 days." "Refund rate by country this quarter." Someone points a business intelligence tool at a read replica. Each tile on the dashboard runs a query that scans tens of millions of order lines, joins them to products and customers, and groups the result. A single tile takes 40 seconds. Twenty people open the dashboard on Monday morning, and the replica's disks are saturated. Replica lag climbs to several minutes, and the account pages that read from that replica start showing stale orders. Long-running queries on the replica also hold back cleanup, or get cancelled by replication conflicts, depending on settings.

The production database is built for **online transaction processing (OLTP)**: many small reads and writes, each touching a few rows. Reporting is **online analytical processing (OLAP)**: few queries, each reading a large fraction of the data but only a few columns. One storage layout cannot be best at both. This case study designs a separate **analytics warehouse**: a database laid out for scans, fed continuously from production, with a schema built for questions rather than for transactions, and with a stated **freshness target**, the maximum age of the data a dashboard shows.

It builds on [column stores and analytics](../../lessons/24-column-stores-and-analytics/index.md), [write-ahead logging](../../lessons/20-write-ahead-logging-and-recovery/index.md) and [normalization and denormalization](../../lessons/07-normalization-and-denormalization/index.md).

## Requirements

### Functional

- Daily and hourly revenue, order counts, units and average order value, sliced by product, category, customer country, customer segment and sales channel.
- Refunds as their own measure, so you can report both gross and net revenue.
- **History-correct reports**: if a customer moves from Germany to France in November, their October orders still count for Germany.
- Ad hoc SQL for about 50 analysts.
- A finance view of each closed day that does not change after sign-off.

**Out of scope:** clickstream events, machine learning features and real-time fraud detection. They need different pipelines.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Freshness, operational dashboards | p95 staleness under 15 minutes | Ops teams react within the hour. |
| Freshness, finance | each day closed by 06:00 UTC the next day | Month-end close needs a fixed number. |
| Dashboard latency | p95 under 5 s for a 1-year range | People abandon slower tiles. |
| Load on production | under 5% extra CPU on the primary | Checkout must not notice the pipeline. |
| Correctness | daily totals equal the source exactly | Finance reconciles to the cent. |
| Recovery | rebuild any table from raw data | Transform bugs happen; raw data is the backstop. |

Freshness is defined as **now minus the commit time of the newest source change that is fully applied to the reporting tables**. It is measured, not assumed, and it is reported next to every dashboard.

## Estimates

All numbers are illustrative assumptions for a mid-sized shop.

**Rows.**

- 5 million orders per day, 3 lines per order on average: **15 million order lines per day**.
- One year: 15 M × 365 ≈ **5.5 billion order lines**. Three years of history: about 16 billion.
- Refunds: 3% of lines, about 450,000 per day.
- Dimensions are small: 20 million customers, 2 million products, 3 channels, 3,650 dates for ten years.

**Change rate for the pipeline.** Each order is inserted once and updated about 3 times as its status moves (placed, paid, shipped, delivered). Order lines are inserted once. Customers and products change rarely.

- Orders: 5 M × 4 changes = 20 M change events per day.
- Order lines: 15 M. Refunds, customers, products: about 2 M.
- Total ≈ **37 M change events per day ≈ 430 per second on average**. Shopping peaks at about 5× average, so plan for **2,200 per second**.
- At about 500 bytes per event as JSON, that is roughly 18 GB per day of change data.

**Row size and storage.**

- In the OLTP row store, an order line with its tuple header is about 120 bytes. One year is 5.5 B × 120 B ≈ **660 GB** of heap, before indexes.
- In a columnar warehouse, the fact table stores each column separately and compresses it. Integer keys, dates and small amounts compress well. Assume 5× compression (illustrative; measure your own data): about **130 GB per year**. Three years fit comfortably on a small cluster.
- Columnar warehouses usually keep no B-tree indexes on fact tables. They rely on partition pruning and per-block minimum and maximum values (often called **zone maps**), which cost kilobytes, not gigabytes.

**Query load.**

- 200 dashboards, each with 10 tiles, auto-refreshing every 5 minutes while open. If all are open: 200 × 10 ÷ 300 s ≈ **7 queries per second**, plus 50 analysts.
- The heaviest common query: revenue by category per day for 90 days. It reads 15 M × 90 = **1.35 billion fact rows**.

That last number decides the design. In the row store, reading 1.35 B rows means reading every byte of every row: 1.35 B × 120 B ≈ **162 GB**. The query needs only four columns (date key, product key, quantity, net amount), about 20 bytes per row: 27 GB uncompressed, about 5 GB compressed. A columnar engine reads about 30 times less data for the same answer.

## API

The "API" of a warehouse is the set of queries and transactions that move data in and read it out. There are five.

**1. Capture changes on the source.** In PostgreSQL, a publication declares which tables are streamed, and a logical replication slot remembers how far the consumer has read in the write-ahead log (WAL). A change data capture (CDC) connector, such as Debezium, creates and reads the slot.

```sql
CREATE PUBLICATION warehouse_cdc
  FOR TABLE customers, products, orders, order_items, refunds, cdc_heartbeat;

-- Usually created by the CDC connector, shown here for clarity.
SELECT slot_name
FROM pg_create_logical_replication_slot('warehouse_cdc', 'pgoutput');
```

**2. Apply a batch of changes to a staging mirror.** Raw change events land in an append-only table. Every few minutes, a job takes the events between two log positions, keeps the newest event per primary key, and merges them into a staging copy of each source table. `MERGE` needs PostgreSQL 15 or later.

```sql
WITH batch AS (
  SELECT DISTINCT ON ((pk->>'order_id')::bigint)
         (pk->>'order_id')::bigint AS order_id, op, after
  FROM raw.cdc_changes
  WHERE source_table = 'orders'
    AND commit_lsn > $1 AND commit_lsn <= $2
  ORDER BY (pk->>'order_id')::bigint, commit_lsn DESC, change_seq DESC
)
MERGE INTO stg.orders AS t
USING batch AS b ON t.order_id = b.order_id
WHEN MATCHED AND b.op = 'd' THEN DELETE
WHEN MATCHED THEN UPDATE SET
  customer_id = (b.after->>'customer_id')::bigint,
  channel     = b.after->>'channel',
  status      = b.after->>'status',
  placed_at   = (b.after->>'placed_at')::timestamptz
WHEN NOT MATCHED AND b.op <> 'd' THEN INSERT
  (order_id, customer_id, channel, status, placed_at)
  VALUES ((b.after->>'order_id')::bigint, (b.after->>'customer_id')::bigint,
          b.after->>'channel', b.after->>'status',
          (b.after->>'placed_at')::timestamptz);
```

**3. Append new facts.** New order lines in the batch become fact rows. Each joins to the dimension row that was valid *when the order was placed*. `ON CONFLICT DO NOTHING` makes a replayed batch harmless.

```sql
INSERT INTO dw.fact_order_line
  (date_key, placed_at, customer_key, product_key, channel_key, order_id,
   line_no, quantity, gross_cents, discount_cents, net_cents)
SELECT to_char(o.placed_at AT TIME ZONE 'UTC', 'YYYYMMDD')::int,
       o.placed_at, c.customer_key, p.product_key, ch.channel_key, o.order_id,
       i.line_no, i.quantity, i.gross, i.discount, i.gross - i.discount
FROM (
  SELECT (after->>'order_id')::bigint   AS order_id,
         (after->>'line_no')::smallint  AS line_no,
         (after->>'product_id')::bigint AS product_id,
         (after->>'quantity')::int      AS quantity,
         (after->>'quantity')::bigint * (after->>'unit_price_cents')::bigint AS gross,
         (after->>'discount_cents')::bigint AS discount
  FROM raw.cdc_changes
  WHERE source_table = 'order_items' AND op IN ('c', 'r')
    AND commit_lsn > $1 AND commit_lsn <= $2
) AS i
JOIN stg.orders o      ON o.order_id = i.order_id
JOIN dw.dim_customer c ON c.customer_id = o.customer_id
                      AND o.placed_at >= c.valid_from AND o.placed_at < c.valid_to
JOIN dw.dim_product p  ON p.product_id = i.product_id
                      AND o.placed_at >= p.valid_from AND o.placed_at < p.valid_to
JOIN dw.dim_channel ch ON ch.channel = o.channel
ON CONFLICT (date_key, order_id, line_no) DO NOTHING;
```

**4. Read: the dashboard query.**

```sql
SELECT d.full_date, p.category, sum(f.net_cents) / 100.0 AS revenue
FROM dw.fact_order_line f
JOIN dw.dim_date d    ON d.date_key = f.date_key
JOIN dw.dim_product p ON p.product_key = f.product_key
WHERE f.date_key >= 20260901 AND f.date_key < 20261201
GROUP BY d.full_date, p.category
ORDER BY d.full_date, revenue DESC;
```

**5. Read: freshness.** Every dashboard shows this number.

```sql
SELECT now() - min(applied_commit_ts) AS staleness
FROM dw.pipeline_watermark;
```

## Data model

The warehouse has three layers, each in its own schema:

| Layer | Schema | Contents | Mutable? |
|---|---|---|---|
| Raw | `raw` | every change event exactly as captured | append-only |
| Staging | `stg` | current-state mirrors of source tables | merged each batch |
| Presentation | `dw` | star schema: facts and dimensions | facts append, dimensions versioned |

The presentation layer is a **star schema**. A **fact table** holds one row per business event at a declared **grain**, here "one order line at the moment of purchase", with numeric measures you can add up. **Dimension tables** hold the descriptive attributes you filter and group by. Each fact row points to dimensions through **surrogate keys**: integers the warehouse assigns, separate from the source system's ids.

```mermaid
flowchart LR
    F["fact_order_line"]
    R["fact_refund"]
    D["dim_date"]
    C["dim_customer (SCD2)"]
    P["dim_product (SCD2)"]
    H["dim_channel"]
    F --> D
    F --> C
    F --> P
    F --> H
    R --> D
    R --> C
    R --> P
```

Notice that the facts sit in the middle and every dimension is one join away. Queries never chain joins through dimensions, which keeps plans simple and predictable.

The DDL below is PostgreSQL. On a columnar engine, the same logical tables are created with that engine's storage. Some PostgreSQL extensions offer a columnar table access method (for example `USING columnar` with the Citus extension), and dedicated warehouses have their own syntax. The design does not change.

```sql
CREATE SCHEMA raw;
CREATE TABLE raw.cdc_changes (
  source_table text        NOT NULL,
  commit_lsn   pg_lsn      NOT NULL,   -- commit position of the source transaction
  change_seq   integer     NOT NULL,   -- position of the change inside that transaction
  op           char(1)     NOT NULL CHECK (op IN ('c', 'u', 'd', 'r')),  -- r = snapshot read
  commit_ts    timestamptz NOT NULL,
  pk           jsonb       NOT NULL,
  after        jsonb,                  -- NULL for deletes
  loaded_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (source_table, commit_lsn, change_seq)
);

CREATE SCHEMA stg;
CREATE TABLE stg.orders (
  order_id    bigint PRIMARY KEY,
  customer_id bigint      NOT NULL,
  channel     text        NOT NULL,
  status      text        NOT NULL,
  placed_at   timestamptz NOT NULL
);

CREATE SCHEMA dw;
CREATE TABLE dw.dim_date (
  date_key    integer PRIMARY KEY,     -- 20261130
  full_date   date     NOT NULL UNIQUE,
  year        smallint NOT NULL,
  quarter     smallint NOT NULL,
  month       smallint NOT NULL,
  iso_week    smallint NOT NULL,
  day_of_week smallint NOT NULL,
  is_weekend  boolean  NOT NULL
);

CREATE TABLE dw.dim_customer (
  customer_key bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id  bigint      NOT NULL,   -- natural key from the source
  country      text        NOT NULL,
  segment      text        NOT NULL,
  valid_from   timestamptz NOT NULL,
  valid_to     timestamptz NOT NULL DEFAULT 'infinity',
  is_current   boolean     NOT NULL DEFAULT true,
  CHECK (valid_from < valid_to)
);
CREATE UNIQUE INDEX dim_customer_current
  ON dw.dim_customer (customer_id) WHERE is_current;
CREATE INDEX dim_customer_lookup
  ON dw.dim_customer (customer_id, valid_from);

CREATE TABLE dw.dim_product (
  product_key bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id  bigint      NOT NULL,
  name        text        NOT NULL,
  category    text        NOT NULL,
  valid_from  timestamptz NOT NULL,
  valid_to    timestamptz NOT NULL DEFAULT 'infinity',
  is_current  boolean     NOT NULL DEFAULT true,
  CHECK (valid_from < valid_to)
);
CREATE UNIQUE INDEX dim_product_current
  ON dw.dim_product (product_id) WHERE is_current;

CREATE TABLE dw.dim_channel (
  channel_key smallint PRIMARY KEY,
  channel     text NOT NULL UNIQUE
);

CREATE TABLE dw.fact_order_line (
  date_key       integer     NOT NULL,
  placed_at      timestamptz NOT NULL,
  customer_key   bigint      NOT NULL,
  product_key    bigint      NOT NULL,
  channel_key    smallint    NOT NULL,
  order_id       bigint      NOT NULL,  -- degenerate dimension
  line_no        smallint    NOT NULL,
  quantity       integer     NOT NULL,
  gross_cents    bigint      NOT NULL,
  discount_cents bigint      NOT NULL,
  net_cents      bigint      NOT NULL,
  PRIMARY KEY (date_key, order_id, line_no)
) PARTITION BY RANGE (date_key);

CREATE TABLE dw.fact_order_line_2026_11
  PARTITION OF dw.fact_order_line FOR VALUES FROM (20261101) TO (20261201);

CREATE TABLE dw.fact_refund (
  date_key     integer     NOT NULL,
  refunded_at  timestamptz NOT NULL,
  refund_id    bigint      NOT NULL,
  order_id     bigint      NOT NULL,
  line_no      smallint    NOT NULL,
  customer_key bigint      NOT NULL,
  product_key  bigint      NOT NULL,
  amount_cents bigint      NOT NULL,
  PRIMARY KEY (date_key, refund_id)
) PARTITION BY RANGE (date_key);

CREATE TABLE dw.fact_refund_2026_11
  PARTITION OF dw.fact_refund FOR VALUES FROM (20261101) TO (20261201);

CREATE TABLE dw.pipeline_watermark (
  source_table      text        PRIMARY KEY,
  applied_lsn       pg_lsn      NOT NULL,
  applied_commit_ts timestamptz NOT NULL,
  updated_at        timestamptz NOT NULL DEFAULT now()
);
```

Design decisions worth saying out loud:

- **Money is `bigint` cents**, never floating point, so daily sums match the source exactly. The shop sells in one currency; a multi-currency shop adds a currency dimension and a converted measure.
- **Refunds are a separate fact.** A refund can arrive weeks after the sale. If refunds updated the sale row, closed partitions would change and finance numbers would drift. Net revenue for a day is `sum(net_cents)` from sales minus `sum(amount_cents)` from refunds, aggregated separately and then subtracted.
- **Foreign keys are not declared on facts.** Loading enforces them through the joins, and most columnar engines do not enforce them anyway. A nightly check counts orphans.
- **The date key is an integer such as 20261130.** It is readable, it sorts correctly, and it partitions cleanly by month.

## High-level design

```mermaid
flowchart LR
    APP["Shop app"] --> PG[("OLTP primary")]
    PG -->|"WAL via slot"| CDC["CDC connector"]
    CDC --> LOG["Durable change log"]
    LOG --> LOAD["Loader"]
    LOAD --> RAW[("raw.cdc_changes")]
    RAW --> ELT["ELT jobs every 5 min"]
    ELT --> DW[("Columnar star schema")]
    DW --> BI["Dashboards and SQL"]
    ELT --> WM["Watermarks"]
    WM --> BI
```

Follow one order from left to right. The app commits it on the primary. The WAL record is decoded through the replication slot by the CDC connector, which writes a change event to a durable log, such as a Kafka topic. A loader appends events to the raw table in micro-batches. Every 5 minutes, ELT jobs merge staging tables, version dimensions, append facts and advance the watermark. Dashboards read the star schema and display the watermark.

This is **ELT** (extract, load, transform), not ETL. Data is loaded raw first and transformed with SQL inside the warehouse. That order matters: when a transform has a bug, you fix the SQL and rebuild from raw, without asking production for the data again.

The production database does almost no extra work. Logical decoding reads WAL that the primary writes anyway. The cost is some CPU for decoding and the WAL that the slot retains until the connector confirms it.

```mermaid
sequenceDiagram
    participant App as Shop app
    participant PG as OLTP primary
    participant CDC as CDC connector
    participant Log as Change log
    participant WH as Warehouse
    App->>PG: COMMIT order 1001
    PG->>CDC: decoded insert at commit LSN
    CDC->>Log: append change event
    CDC->>PG: confirm flushed LSN
    Log->>WH: loader appends to raw
    WH->>WH: ELT merges batch up to LSN X
    WH->>WH: advance watermark to LSN X
```

The important arrow is "confirm flushed LSN". The connector tells the primary it may discard WAL only *after* the event is safely in the change log. If the connector crashes before confirming, it restarts from the last confirmed position and sends some events twice. Every later step is therefore written to tolerate duplicates.

## Deep dives

### CDC from the WAL versus batch extracts

The obvious first pipeline is a nightly query: `SELECT * FROM orders WHERE updated_at > :last_run`. It is simple, and it has four problems.

1. **It misses deletes.** A deleted row has no `updated_at` to find.
2. **It misses rows whose transactions commit late.** The 10:00:00 run reads rows with `updated_at` up to 10:00:00 and saves 10:00:00 as the next cutoff. A transaction that set `updated_at` to 09:59:58 but committed at 10:00:03 was invisible to that run. The next run asks only for `updated_at > 10:00:00`, so the row is skipped forever.
3. **It only sees the final state.** Three status changes between runs collapse into one.
4. **It loads production.** Range scans on `updated_at` need an index on a hot table, and big extracts compete with checkout.

**Change data capture from the WAL** fixes all four. Every committed change is in the WAL, in commit order, including deletes. Logical decoding turns WAL records into row-level change events. PostgreSQL emits a transaction's changes only when it commits, so consumers never see uncommitted data.

A CDC pipeline starts with a **consistent snapshot**. The connector creates the slot, which fixes a starting log position, and copies the existing tables as of that position (events with `op = 'r'`). Then it streams changes after that position. Nothing is missed and nothing is double counted, provided the snapshot and the stream meet at that one position. CDC tools such as Debezium handle this handshake.

The main risk is the slot. **A replication slot keeps WAL on the primary until the consumer confirms it.** If the connector stops for a day, the primary keeps a day of WAL: at the illustrative 18 GB of change data per day, the raw WAL is several times larger, because it also holds index updates and full-page images. That can fill the disk and stop the primary. Three defences:

- Alert on retained WAL per slot (`pg_replication_slots` plus `pg_wal_lsn_diff`) well before the disk fills.
- Cap it. PostgreSQL 13 and later have `max_slot_wal_keep_size`; past the cap, the slot is invalidated instead of filling the disk. The warehouse then needs a fresh snapshot, which is slow but safe.
- Run the connector with the same on-call care as the database itself.

A second subtlety is idle tables. If no orders arrive at 03:00, the commit time of the last applied change stops moving, and the freshness metric reports growing staleness even though nothing is missing. The fix is a tiny **heartbeat table** on the source that a job updates every 30 seconds. It flows through the same pipeline, so the watermark always advances when the pipeline is healthy.

### Star schema and slowly changing dimensions

Why not copy the normalised OLTP schema and query that? Because analysts would join seven tables for every question, the planner would struggle, and history would be wrong. In OLTP, a customer row holds the customer's *current* country. If you join October orders to it after the customer moves, October revenue silently shifts from Germany to France.

A **slowly changing dimension of type 2 (SCD2)** keeps history by versioning rows. When a tracked attribute changes, the current row is closed and a new row is opened. Each version has its own surrogate key, so a fact row points to the exact version that was true when the event happened.

```sql
BEGIN;
UPDATE dw.dim_customer
SET valid_to = '2026-11-30 12:00:00+00', is_current = false
WHERE customer_id = 42 AND is_current;

INSERT INTO dw.dim_customer (customer_id, country, segment, valid_from)
VALUES (42, 'FR', 'retail', '2026-11-30 12:00:00+00');
COMMIT;
```

```anim
{
  "type": "table",
  "title": "Customer 42 moves from DE to FR",
  "columns": ["key", "customer_id", "country", "valid_from", "valid_to", "current"],
  "frames": [
    { "rows": [["901", "42", "DE", "2025-01-01", "infinity", "yes"]], "caption": "One current version. October orders point to key 901." },
    { "rows": [["901", "42", "DE", "2025-01-01", "2026-11-30", "no"]], "highlight": [[0, 4], [0, 5]], "caption": "The change arrives. Close the current version at the change time." },
    { "rows": [["901", "42", "DE", "2025-01-01", "2026-11-30", "no"], ["1733", "42", "FR", "2026-11-30", "infinity", "yes"]], "highlightRows": [1], "caption": "Open a new version with a new surrogate key, 1733." },
    { "rows": [["901", "42", "DE", "2025-01-01", "2026-11-30", "no"], ["1733", "42", "FR", "2026-11-30", "infinity", "yes"]], "highlight": [[0, 0], [1, 0]], "caption": "Old orders keep key 901 and count for DE. New orders get key 1733." }
  ]
}
```

Notice that no fact row is updated. History is preserved because the facts already point at the old version.

Two rules keep this correct:

- **Process dimensions before facts in every batch.** The fact load uses inner joins. If a new customer's dimension row is not loaded yet, the fact row is silently dropped. Loading dimensions first, within the same batch window, prevents that.
- **Handle late-arriving dimensions explicitly.** If a fact still finds no dimension (for example, the customer row was filtered out by mistake), insert an **inferred member**: a placeholder dimension row with the natural key and "unknown" attributes. Fill it in when the real row arrives. A row count check between staging and facts catches what slips through.

Not every attribute deserves history. A typo fix in a product name should overwrite in place (SCD type 1). Decide per column, write it down, and make the merge job follow the list.

### Why the columnar store wins this workload

Take the heaviest query: revenue by category per day, 90 days, 1.35 billion fact rows.

A row store keeps each row's columns together on 8 KB pages. To sum one column, it must read every page, because every page contains every column. A **column store** keeps each column in its own sequence of blocks. The query reads only the four columns it needs.

Three more effects compound:

1. **Compression.** A column holds values of one type that often repeat or change slowly. Dates in a sorted partition compress with run-length encoding; product keys with dictionary encoding; amounts with bit-packing. Five times is a modest illustrative ratio.
2. **Pruning.** Monthly partitions skip 9 of 12 months. Inside a partition, each block records the minimum and maximum value of each column. A filter `date_key >= 20260901` skips blocks whose maximum is below it without reading them.
3. **Vectorised execution.** The engine processes a batch of a thousand or more values per operator call, in tight loops that suit modern CPUs, instead of one row at a time.

```anim
{
  "type": "bars",
  "title": "Data read for the 90-day revenue query (illustrative)",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Row store", "value": 162 }], "caption": "Row store: every column of 1.35 billion rows, about 162 GB." },
    { "bars": [{ "label": "Row store", "value": 162 }, { "label": "4 columns raw", "value": 27 }], "highlight": ["4 columns raw"], "caption": "Read only four columns, about 20 bytes per row: 27 GB." },
    { "bars": [{ "label": "Row store", "value": 162 }, { "label": "4 columns raw", "value": 27 }, { "label": "Compressed", "value": 5.4 }], "highlight": ["Compressed"], "caption": "Compress those columns about 5x: roughly 5.4 GB to read." }
  ]
}
```

The bars show where the 30× comes from: most of it is column pruning, and the rest is compression. On a cluster that scans 10 GB per second in total (illustrative), the columnar query reads its data in about half a second, while the row store needs about 16 seconds just for I/O.

The price is write behaviour. Column stores are poor at single-row updates and deletes: changing one row touches one block per column, and many engines implement it as delete plus insert with later compaction. That is why the design makes facts **append-only**: sales never change, refunds are new rows, and only the small staging and dimension tables take updates.

### Freshness and correctness

A freshness target is only useful if it is measured honestly. The pipeline has four stages, and each adds delay:

| Stage | Typical delay (illustrative) | Bounded by |
|---|---|---|
| Commit to change log | 1 to 5 s | connector health, decoding speed |
| Change log to raw table | 30 to 60 s | loader micro-batch size |
| Raw to star schema | up to 5 min plus run time | ELT schedule |
| Dashboard cache | up to 5 min | BI tool refresh setting |

The worst case is about 12 minutes, inside the 15-minute target with a small margin. If the target dropped to 1 minute, micro-batches would no longer do; you would need streaming transforms, which is a different system.

The watermark is advanced **in the same transaction** as the batch it describes. The job reads the current watermark, picks an upper LSN, applies all tables for that range, writes the new watermark and commits.

```mermaid
flowchart TD
    A["Read watermark W"] --> B["Pick upper LSN X"]
    B --> C["Merge dimensions W to X"]
    C --> D["Merge staging W to X"]
    D --> E["Append facts W to X"]
    E --> F["Set watermark to X"]
    F --> G["COMMIT"]
    G --> A
```

Notice the order inside the loop: dimensions before staging before facts, and the watermark last. Everything between "read" and "commit" is one transaction, so a reader never sees facts without their watermark, or a watermark without its facts. A crash mid-batch rolls back everything, and the job retries the same range. Because every step is idempotent (`DISTINCT ON` plus `MERGE` for staging, `ON CONFLICT DO NOTHING` for facts), a retry produces the same result.

For finance, each day is **closed** by a reconciliation job at 05:00 UTC. It compares counts and sums per day with a query on a source replica:

- `count(*)` and `sum(quantity * unit_price_cents - discount_cents)` of order lines placed that day, in the source, versus the same measures in the fact partition.
- If they match, the day is marked closed in a `closed_days` table, and finance dashboards read only closed days.
- If they do not match, the job rebuilds that day's partition from raw and checks again before paging a human.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| CDC connector stops | WAL piles up on the primary | retained-WAL alert, `max_slot_wal_keep_size`, on-call ownership |
| Slot invalidated | change stream has a gap | re-snapshot affected tables, then resume; reconciliation verifies |
| Schema change on source | events fail to parse | additive changes only; schema registry or contract tests on the CDC topic |
| Duplicate events after restart | double-counted revenue | idempotent merges, `ON CONFLICT DO NOTHING` on fact keys |
| Dimension loaded after fact | facts silently dropped | dimensions first; inferred members; row count check |
| Primary failover | slot may not exist on the new primary | use failover-capable slots where supported, or re-snapshot |
| Ad hoc query scans 3 years | warehouse saturated | workload queues, per-user limits, query timeouts |
| Idle source | false staleness alarms | heartbeat table |

The failover row needs care. Logical replication slots historically lived only on the primary where they were created. After a failover, the new primary has no slot, and the connector cannot resume from where it was. Recent PostgreSQL versions add slot synchronisation to standbys; check the documentation for your version. Without it, plan a re-snapshot after failover, and make sure your runbook says so.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Reports on a read replica | no new system | slow scans, replica lag, query conflicts | under ~10 GB, few users |
| Nightly batch extract | simple | misses deletes and late commits; 24 h stale | small data, daily reports only |
| CDC plus ELT micro-batches | minutes of staleness, full history, deletes | slot operations, more moving parts | this case: 15-minute target |
| Streaming transforms | seconds of staleness | stateful stream jobs, harder backfills | sub-minute operational metrics |
| Star schema | fast, simple joins; history via SCD2 | modelling effort; facts fixed at a grain | stable business questions |
| Wide denormalised table | one scan, no joins | history and changes hard; big rewrites | a single heavy dashboard |
| Data lake files plus query engine | cheap storage, open formats | more tuning, file compaction to manage | very large or multi-engine data |

A related option is **materialised rollups**: a daily table of revenue by category, refreshed every batch. It makes the top dashboards instant and costs another table to keep correct. Add rollups for the five hottest tiles once you know which they are, not before.

## Evolution

**At 10× (150 M order lines per day).** One year becomes about 1.3 TB compressed. The ELT batch must finish well inside 5 minutes, so it processes partitions in parallel and touches only the partitions that the batch's changes affect. Rollup tables carry the hot dashboards. The change log gets more partitions, keyed by source primary key so per-row order is preserved. The warehouse scales out to more nodes, with the fact table distributed by a hash of `order_id` and the small dimensions replicated to every node, so joins stay local.

**At 100×.** Add clickstream and events, at billions of rows per day. Raw data moves to object storage in an open columnar file format such as Parquet, organised as tables with snapshots, and several engines query it. Freshness targets split by use: streaming for a handful of operational metrics, micro-batches for the rest, and nightly for finance. The production side does not change much, because CDC from the WAL already scales with the source's write rate, not with query load.

What does not change: production never serves analytics scans, facts are append-only at a declared grain, raw data is kept so any table can be rebuilt, and freshness is a number on the dashboard.

## Interview walkthrough

Frame this as a database design interview: the interviewer wants to see you separate workloads, pick a data model for analytics, and reason about correctness of a pipeline.

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Which questions, how fresh, how exact, how much history? Agree on 15-minute freshness and exact daily totals. |
| 5 to 10 min | Estimate | 15 M lines per day, 5.5 B per year; 90-day query reads 162 GB in a row store and about 5 GB in a column store. Conclude: separate columnar warehouse. |
| 10 to 15 min | API | CDC capture, batch merge, fact append, dashboard query, freshness query. |
| 15 to 23 min | Data model | Star schema; grain is one order line at purchase; SCD2 customers and products; refunds as a separate fact; cents as `bigint`. |
| 23 to 30 min | High-level | WAL, slot, connector, log, raw, ELT, star schema, watermark. Draw the sequence with "confirm flushed LSN". |
| 30 to 40 min | Deep dives | Why CDC beats `updated_at` extracts; SCD2 worked example; columnar maths; idempotent batches and watermarks. |
| 40 to 45 min | Wrap-up | Slot retention risk, failover, reconciliation, rollups at 10×, lake at 100×. |

Likely follow-up questions:

- **"Why not just add indexes on the replica?"** Indexes help selective queries. These queries read most of a 90-day range, so an index cannot avoid the I/O. The row layout reads every column regardless.
- **"How do you know the dashboard is right?"** Daily reconciliation of counts and sums against the source, plus a displayed watermark so users know how old the data is.
- **"What happens when the CDC connector is down for six hours?"** The slot retains WAL; alerts fire on retained bytes; when the connector returns it resumes from its confirmed position and the pipeline catches up. If the cap was hit, re-snapshot.

## Further reading

- [PostgreSQL: logical decoding](https://www.postgresql.org/docs/current/logicaldecoding.html): slots, output plugins and the guarantees CDC relies on.
- [PostgreSQL: logical replication](https://www.postgresql.org/docs/current/logical-replication.html): publications, row filters and the restrictions that also shape CDC.
- [PostgreSQL: MERGE](https://www.postgresql.org/docs/current/sql-merge.html): the statement used to apply change batches to staging tables.
- [Kimball Group: dimensional modeling techniques](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/): grain, facts, dimensions and slowly changing dimension types, from the people who named them.
- [Debezium connector for PostgreSQL](https://debezium.io/documentation/reference/stable/connectors/postgresql.html): a widely used CDC connector, including snapshots, heartbeats and slot handling.
- [C-Store: a column-oriented DBMS](https://www.vldb.org/archives/website/2005/program/paper/thu/p553-stonebraker.pdf): the research system behind many ideas in modern column stores.
