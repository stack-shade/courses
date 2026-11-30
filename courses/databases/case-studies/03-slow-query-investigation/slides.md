---
title: "Investigate a slow query"
subtitle: "From 12 seconds to 50 milliseconds"
---

<!-- layout: title -->
# Investigate a slow query
A merchant dashboard from 12 seconds to 50 milliseconds

???
This case study is a performance investigation rather than a fresh design. A marketplace dashboard query got slow as the biggest merchant grew, and one Monday it took checkout down with it. We will find the query, read its plan, fix the predicate, design the right index and pre-aggregate what indexes cannot fix.

---

<!-- layout: numbers -->
# The numbers (illustrative)
- **120 M** orders, **19 GB**, about 50 rows per page
- **9.6 M** orders for the largest merchant
- **231,000** rows actually needed for 30 days
- **3.3 loads/s × 12 s = 40** busy connections

???
The table is big but not huge. The largest merchant owns eight percent of it, and the dashboard only needs about two hundred thirty thousand of those rows. The last line is Little's law: slow dashboard loads fill all forty connections in the pool, so checkout waits.

---

<!-- layout: diagram -->
# How a slow read broke checkout
```mermaid
sequenceDiagram
    participant D as Dashboards
    participant P as Pool of 40
    participant DB as PostgreSQL
    D->>P: borrow connection
    P->>DB: 12 s query
    Note over P: all 40 connections busy
    D->>P: checkout waits for a connection
    DB-->>P: result, connection freed
```
Checkout never ran a slow query. It waited for a connection.

???
Slow queries hold connections. When every connection is held by a dashboard query, checkout requests wait in the pool even though they are fast. The same-day fix was a statement timeout for the dashboard role and a separate small pool. The real fix was making the query fast.

---

<!-- layout: diagram -->
# The investigation loop
```mermaid
flowchart LR
    F[Find] --> M[EXPLAIN ANALYZE]
    M --> E{"Estimates right?"}
    E -->|no| S[Fix stats or predicate]
    E -->|yes| C[Change one thing]
    S --> M
    C --> V[Verify]
    V --> F
```
Change one thing at a time, then measure again.

???
Find the costly query with pg stat statements, sorted by total time. Measure with EXPLAIN ANALYZE and BUFFERS. Check whether estimated rows match actual rows before anything else. Then change one thing and verify, so you know what helped and what it cost.

---

<!-- layout: code -->
# The query the ORM wrote
```sql
SELECT created_at::date AS day,
       count(*), sum(total_cents)
FROM orders
WHERE merchant_id = $1
  AND status <> 'cancelled'
  AND created_at::date >= current_date - 30
GROUP BY 1 ORDER BY 1;
```

???
It looks harmless. The problem is the cast on created at in the WHERE clause. It also groups days in the server's time zone, not the merchant's, so the panel was wrong for a merchant in New York as well as slow.

---

<!-- layout: code -->
# The before plan (simplified, timings illustrative)
```text
GroupAggregate (actual rows=31)
  -> Sort (actual rows=231000)
    -> Bitmap Heap Scan on orders
         (est rows=3200000) (actual rows=231000)
         Filter: status <> 'cancelled'
           AND (created_at)::date >= CURRENT_DATE - 30
         Rows Removed by Filter: 9369000
         Buffers: hit=690000 read=1670000
      -> Bitmap Index Scan on orders_merchant_idx
           (actual rows=9600000)
Execution Time: 11925 ms
```

???
Read from the inside out. The merchant index finds nine point six million rows, and the heap scan visits almost every page of the table to fetch them. Then the filter throws away all but two hundred thirty one thousand. The estimate of three point two million is a default one-third guess, because the planner has no statistics for the cast expression.

---

<!-- layout: bullets -->
# Two findings
- Cast on the column: **not sargable**, so only a filter
- Planner guessed **1/3** selectivity for the unknown expression
- 2.36 M pages visited to keep 231,000 rows
- Time zone bug: days grouped in UTC

???
Sargable means an index can use the condition to find rows. Wrapping a column in a cast or function breaks that for a plain index. The estimate error did not change this plan much, but in a join it would pick the wrong join method. The time zone bug was a bonus find.

---

<!-- layout: code -->
# The rewrite
```sql
SELECT (date_trunc('day', created_at AT TIME ZONE $3))::date AS day,
       count(*), sum(total_cents)
FROM orders
WHERE merchant_id = $1
  AND status <> 'cancelled'
  AND created_at >= $2   -- start of window, merchant zone
GROUP BY 1 ORDER BY 1;
```

???
The application computes the start of the window in the merchant's time zone and passes it as a timestamp with time zone. The column is compared raw, so indexes on created at work again. Grouping uses the merchant's zone. With the old indexes, this alone takes the query to about two seconds.

---

<!-- layout: code -->
# The covering index
```sql
CREATE INDEX CONCURRENTLY orders_merchant_created_cov
  ON orders (merchant_id, created_at)
  INCLUDE (status, total_cents);   -- PostgreSQL 11+

-- After: (simplified)
-- HashAggregate
--   -> Index Only Scan using orders_merchant_created_cov
--        Heap Fetches: 0   Buffers: hit=1720
-- Execution Time: 48 ms
```

???
Equality column first, range column second, so the scan reads only merchant forty two's last thirty days. Including status and total cents lets PostgreSQL answer from the index alone, about seventeen hundred pages instead of two million. Build it concurrently so checkout writes are not blocked.

---

<!-- layout: anim -->
# Step by step
```anim
{
  "type": "bars",
  "title": "Panel 1 for the largest merchant",
  "unit": "ms (illustrative)",
  "frames": [
    { "bars": [{ "label": "Before", "value": 11925 }], "caption": "The original query reads nearly the whole table." },
    { "bars": [{ "label": "Before", "value": 11925 }, { "label": "Sargable", "value": 2105 }], "highlight": ["Sargable"], "caption": "The rewrite lets two indexes combine: about 2 s." },
    { "bars": [{ "label": "Before", "value": 11925 }, { "label": "Sargable", "value": 2105 }, { "label": "Composite", "value": 400 }], "highlight": ["Composite"], "caption": "A merchant and time index reads only the window." },
    { "bars": [{ "label": "Before", "value": 11925 }, { "label": "Sargable", "value": 2105 }, { "label": "Composite", "value": 400 }, { "label": "Covering", "value": 48 }], "highlight": ["Covering"], "caption": "The covering index skips the table: about 48 ms." }
  ]
}
```

???
These timings are illustrative. The biggest single step is the rewrite, which costs nothing to deploy. The composite index removes wasted index reads, and the covering index removes table visits. Each step was measured on its own.

---

<!-- layout: diagram -->
# Why Heap Fetches can creep back
```mermaid
flowchart LR
    I[Index entry] --> VM{"Page all-visible?"}
    VM -->|yes| R[Use index values]
    VM -->|no| H[Fetch table page]
    V[VACUUM] -->|sets bit| VM
    U[UPDATE] -->|clears bit| VM
```
Recent orders are updated most, so their pages are least often all-visible.

???
An index-only scan trusts the index only for pages the visibility map marks all-visible. Inserts and updates clear that bit, and vacuum sets it again. With default settings this large table was vacuumed rarely, so heap fetches rose. A fixed per-table vacuum threshold of one hundred thousand dead rows fixed it.

---

<!-- layout: compare -->
# Panel 2: indexes were not enough
## Missing FK index
- Seq Scan on 300 M order items
- About 39 s, timed out
- Add index on `order_id`
- Nested Loop: about 1.5 s
## Summary table
- Units per merchant, day, product
- Job recomputes last 3 days every 5 min
- Reads a few thousand rows
- A few milliseconds, 5 min stale

???
PostgreSQL does not index the referencing side of a foreign key for you. Adding it turned a full scan into a nested loop, but summing five hundred eighty thousand rows scattered across the table is still slow. Since the team accepted five minutes of staleness, a small summary table answers the question instead.

---

<!-- layout: quiz -->
# The plan says Index Only Scan, but it is slow. What do you check first?
- Whether the index is a B-tree
- `Heap Fetches` and when the table was last vacuumed (correct)
- Whether `work_mem` is large enough for the sort
- Whether the query uses `LIMIT`

???
An index-only scan still visits the table for pages that are not marked all-visible. A high heap fetch count means the visibility map is stale, which points to vacuum settings on that table.

---

<!-- layout: recap -->
# Recap
- Find by **total time**, measure with `EXPLAIN (ANALYZE, BUFFERS)`
- Compare **estimated** and **actual** rows first
- Never wrap an indexed column in a cast or function
- Equality columns first, range next, `INCLUDE` the rest
- Build indexes **concurrently**; keep vacuum ahead of updates
- Pre-aggregate what stays large after indexing

???
The method matters more than any single fix. The rewrite was free and gave the biggest gain. The covering index needed vacuum tuning to stay fast. And when the work is inherently large, a summary table with an agreed staleness is the honest answer.
