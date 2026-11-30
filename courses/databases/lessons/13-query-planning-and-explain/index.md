---
title: "Query planning and EXPLAIN"
slug: "13-query-planning-and-explain"
number: 13
module: "performance"
summary: "How the planner turns SQL into a plan using statistics and costs, the scan and join methods it can choose, and how to read EXPLAIN and EXPLAIN ANALYZE to find bad estimates."
objectives:
  - "Read an EXPLAIN and EXPLAIN ANALYZE plan from the inside out"
  - "Explain nested loop, hash and merge joins and when each wins"
  - "Spot bad row estimates and fix stale or missing statistics"
prerequisites: ["11-how-indexes-work", "12-index-design"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Using EXPLAIN"
    url: "https://www.postgresql.org/docs/current/using-explain.html"
  - title: "PostgreSQL documentation: Statistics Used by the Planner"
    url: "https://www.postgresql.org/docs/current/planner-stats.html"
  - title: "PostgreSQL documentation: Row Estimation Examples"
    url: "https://www.postgresql.org/docs/current/row-estimation-examples.html"
  - title: "PostgreSQL documentation: pg_stats view"
    url: "https://www.postgresql.org/docs/current/view-pg-stats.html"
  - title: "PostgreSQL documentation: Query Planning configuration"
    url: "https://www.postgresql.org/docs/current/runtime-config-query.html"
  - title: "SQLite: EXPLAIN QUERY PLAN"
    url: "https://www.sqlite.org/eqp.html"
---

## Why this matters

A team imports 120,000 customers from a new region overnight, along with their 4.8 million orders. The next morning, a regional sales report that ran in 2 seconds takes 9 minutes. Nobody changed the query or the indexes.

What changed was the data, and the planner did not know. Its statistics still described yesterday's tables, in which the new region had no customers. So it estimated that the join would produce about 1 row and chose a plan that is perfect for 1 row: for each matching customer, look up their orders through an index. For 120,000 customers, that plan does 120,000 separate index descents and millions of random page reads. Running `ANALYZE` on the two tables brought the report back to 2 seconds.

You cannot fix this kind of problem by guessing. You need to see what plan the database chose, what it expected and what really happened. That is what `EXPLAIN` shows. This lesson teaches you to read it. Examples use PostgreSQL. SQLite's `EXPLAIN QUERY PLAN` and MySQL's `EXPLAIN` show less detail, and notes point out the differences. All plan output in this lesson is **simplified**: real output has more fields and different spacing.

## Mental model

A SQL query says *what* you want, not *how* to get it. The **planner** (also called the optimizer) turns it into a **plan**: a tree of operators, each of which produces rows for its parent.

```mermaid
flowchart LR
    SQL["SQL text"] --> P["Parse and rewrite"]
    P --> G["Generate candidate plans"]
    S["Statistics: row counts, value frequencies"] --> E["Estimate rows and cost"]
    G --> E
    E --> C["Pick the cheapest"]
    C --> X["Executor runs the plan tree"]
```

Notice where the statistics enter. The planner never runs candidate plans to compare them. It *estimates* how many rows each step will produce and what each step will cost, and picks the cheapest estimate. If the estimates are wrong, the cheapest-looking plan can be the slowest real one.

So almost every planner problem is one of two kinds:

1. **The estimate is wrong**, because statistics are stale, missing or too coarse. This is the common case.
2. **The estimate is right but the best plan is not available**, because the right index does not exist or the query is written in a way that hides it (lessons 12 and 14).

## Reading a plan

### EXPLAIN shows estimates

```sql
EXPLAIN
SELECT id, created_at, total_cents
FROM orders
WHERE customer_id = 48213 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 20;
```

Simplified output, using the index on `(customer_id, status, created_at) INCLUDE (id, total_cents)` from lesson 12:

```text
Limit  (cost=0.56..30.20 rows=20 width=24)
  ->  Index Only Scan Backward using orders_cust_status_created_idx on orders
        (cost=0.56..47.80 rows=32 width=24)
        Index Cond: ((customer_id = 48213) AND (status = 'paid'))
```

Read it like this:

- Each line starting with a node name (or `->`) is a **node**. Children are indented under their parent. Rows flow **up** from the most indented node.
- `cost=0.56..47.80` is the **startup cost** (before the first row comes out) and the **total cost** (for all rows), in arbitrary planner units. Costs include the costs of the node's children.
- `rows=32` is the estimated number of rows the node outputs. `width=24` is the estimated average row size in bytes.
- `Index Cond` is the condition used to search the index. A `Filter` line, when present, is a condition checked on each row after it is fetched. Rows removed by a filter are work the index did not save.

The `Limit` node's total cost is lower than its child's, because it expects to stop after 20 of 32 rows.

### Cost units come from a few settings

The units are calibrated so that reading one page sequentially costs 1.0. The main PostgreSQL settings and their defaults are:

| Setting | Default | Meaning |
|---|---|---|
| `seq_page_cost` | 1.0 | Read one page as part of a sequential scan |
| `random_page_cost` | 4.0 | Read one page at a random location |
| `cpu_tuple_cost` | 0.01 | Process one row |
| `cpu_index_tuple_cost` | 0.005 | Process one index entry |
| `cpu_operator_cost` | 0.0025 | Evaluate one operator, such as `=` |

For a sequential scan of the 10-million-row `orders` table (100,000 pages) with one `WHERE` condition, the estimate is 100,000 × 1.0 + 10,000,000 × 0.01 + 10,000,000 × 0.0025 = **225,000** units. The PostgreSQL docs walk through this same formula on their sample table. You do not need to compute costs by hand often, but knowing where they come from makes plans less mysterious.

### EXPLAIN ANALYZE shows what really happened

`EXPLAIN ANALYZE` runs the query and adds the actual numbers. Add `BUFFERS` to see pages touched.

```text
Limit  (cost=0.56..30.20 rows=20 width=24)
       (actual time=0.031..0.054 rows=20 loops=1)
  ->  Index Only Scan Backward using orders_cust_status_created_idx on orders
        (cost=0.56..47.80 rows=32 width=24)
        (actual time=0.030..0.051 rows=20 loops=1)
        Index Cond: ((customer_id = 48213) AND (status = 'paid'))
        Heap Fetches: 0
        Buffers: shared hit=4
Execution Time: 0.081 ms
```

- `actual time=0.030..0.051` is milliseconds to the first row and to the last row, **per loop**.
- `rows=20` is the actual output, **per loop**. `loops=1` is how many times the node ran. Inside a nested loop, an inner node may run thousands of times, and the true total is rows × loops.
- `Buffers: shared hit=4` means 4 pages were found in PostgreSQL's buffer cache. `read=` counts pages fetched from outside it.

> [!WARNING]
> `EXPLAIN ANALYZE` really executes the statement. For an `UPDATE` or `DELETE`, wrap it in `BEGIN; ... ROLLBACK;` so the change is undone.

The single most useful habit: **compare estimated rows with actual rows on every node.** A factor of 10 or more is a warning sign. The lowest node where the gap appears is usually the root cause, because every node above it was planned on a wrong input size.

### Other engines

| Engine | Show the plan | Show actual execution |
|---|---|---|
| PostgreSQL | `EXPLAIN` | `EXPLAIN (ANALYZE, BUFFERS)` |
| MySQL 8.0 | `EXPLAIN` (table format) or `EXPLAIN FORMAT=TREE` | `EXPLAIN ANALYZE` (8.0.18 and later) |
| SQLite | `EXPLAIN QUERY PLAN` | No timing output; time the query yourself |

## Scan and join methods

### Scans

PostgreSQL has these main ways to read one table:

- **Seq Scan:** read every page in order. Best when a large fraction of rows match.
- **Index Scan:** descend the index, fetch each matching row from the heap in index order. Best for few rows, or when the order is needed.
- **Index Only Scan:** like an index scan, but answer from the index alone when the visibility map allows (lesson 12).
- **Bitmap Index Scan + Bitmap Heap Scan:** first collect all matching TIDs from one or more indexes into a bitmap ordered by page, then read each needed heap page once, in page order. Best for a middle range of matches, and can combine two indexes with `BitmapAnd` or `BitmapOr`. The heap node shows a `Recheck Cond`, because a bitmap can become lossy (page-level only) when memory is short.

### Joins

A join combines rows from two inputs. The planner has three algorithms.

| Method | How it works | Cost shape | Wins when |
|---|---|---|---|
| Nested Loop | For each outer row, look up matching inner rows (ideally through an index) | Outer rows × cost of one inner lookup | Outer side is small and the inner side has an index on the join key |
| Hash Join | Build a hash table on the smaller input, then stream the larger one and probe it | Read each input once, plus memory for the hash | Large, unsorted inputs joined on equality |
| Merge Join | Read both inputs sorted on the join key and walk them together | Read each input once, plus sorting if not already sorted | Both inputs are already sorted, for example from indexes |

The hash table must fit in `work_mem` times `hash_mem_multiplier`, per hash operation, not per query. The defaults are 4 MB and 2.0 (the multiplier's default since PostgreSQL 15), so 8 MB. If it does not, PostgreSQL splits the work into batches and spills to temporary files. `EXPLAIN ANALYZE` shows this as `Batches: N` on the `Hash` node with N greater than 1.

```mermaid
flowchart TD
    Q{"How many outer rows?"} -->|"few, inner side indexed"| NL["Nested Loop"]
    Q -->|many| E{"Equality join?"}
    E -->|no| NL2["Nested Loop, often slow"]
    E -->|yes| S{"Both inputs already sorted?"}
    S -->|yes| MJ["Merge Join"]
    S -->|no| HJ["Hash Join"]
```

Notice that the first question is about row counts. That is why bad row estimates cause bad joins. If the planner thinks the outer side has 1 row, nested loop looks ideal. If it really has 120,000 rows, the nested loop runs its inner side 120,000 times.

### How a plan tree runs

Plans run on demand. The top node asks its child for a row, which asks its child, and so on. Some nodes can pass rows up as soon as they have them. Others, like `Sort` and the build side of a `Hash Join`, must consume their whole input first. Here is a report that returns the 10 newest orders for customers in one country.

```anim
{
  "type": "graph",
  "title": "Executing a plan tree",
  "nodes": [
    { "id": "lim", "label": "Limit 10", "col": 2, "row": 0 },
    { "id": "sort", "label": "Sort created_at", "col": 2, "row": 1 },
    { "id": "hj", "label": "Hash Join", "col": 2, "row": 2 },
    { "id": "so", "label": "Seq Scan orders", "col": 1, "row": 3 },
    { "id": "h", "label": "Hash", "col": 3, "row": 3 },
    { "id": "sc", "label": "Seq Scan customers", "col": 3, "row": 4 }
  ],
  "edges": [
    { "from": "sort", "to": "lim" },
    { "from": "hj", "to": "sort" },
    { "from": "so", "to": "hj", "label": "probe" },
    { "from": "h", "to": "hj", "label": "build" },
    { "from": "sc", "to": "h" }
  ],
  "frames": [
    { "active": ["lim"], "caption": "Limit asks Sort for its first row; nothing has run yet." },
    { "active": ["sc", "h"], "edges": [["sc", "h"]], "status": { "h": "building" }, "caption": "Hash Join first reads all matching customers into a hash table." },
    { "active": ["so", "hj"], "edges": [["so", "hj"]], "status": { "h": "ready", "hj": "probing" }, "caption": "Then it streams orders and probes the hash for each one." },
    { "active": ["hj", "sort"], "edges": [["hj", "sort"]], "status": { "sort": "collecting" }, "caption": "Matches flow up to Sort, which must collect all of them." },
    { "active": ["sort", "lim"], "edges": [["sort", "lim"]], "status": { "sort": "sorted", "lim": "10 rows" }, "caption": "Sort emits rows in order; Limit stops after 10." }
  ]
}
```

Notice that the `Limit` saves almost nothing here, because `Sort` has to see every joined row first. With an index that supplies rows in `created_at` order, the plan could stop early, which is why lesson 12 put the sort column in the index.

## Statistics and row estimates

### What the planner knows

`ANALYZE` reads a random sample of each table and stores a summary per column. The sample size is 300 × the statistics target, and the default target (`default_statistics_target`) is 100, so about 30,000 rows. The summary is in the `pg_statistic` catalog, and you read it through the `pg_stats` view:

```sql
SELECT attname, null_frac, n_distinct, most_common_vals,
       most_common_freqs, correlation
FROM pg_stats
WHERE tablename = 'orders' AND attname IN ('status', 'customer_id');
```

Simplified output:

```text
 attname     | null_frac | n_distinct | most_common_vals       | most_common_freqs     | correlation
-------------+-----------+------------+------------------------+-----------------------+------------
 status      |         0 |          3 | {paid,shipped,pending} | {0.8,0.195,0.005}     |       0.41
 customer_id |         0 |    -0.0251 |                        |                       |      0.003
```

- `null_frac`: the fraction of rows that are NULL.
- `n_distinct`: the number of distinct values. A negative number means a fraction of the row count, so -0.0251 means about 2.5% of rows are distinct values: 251,000 here, close to the true 250,000. -1 means every value is unique.
- `most_common_vals` and `most_common_freqs`: the most common values (MCVs) and how often each appears.
- `histogram_bounds` (not shown): values that split the remaining, non-MCV values into equal-sized buckets. This is how range conditions are estimated.
- `correlation`: how closely the physical row order matches the column's sort order, from -1 to 1. Near ±1 makes index range scans cheaper, because matching rows are on neighbouring pages.

The planner also uses the table's page and row counts from `pg_class` (`relpages`, `reltuples`).

```mermaid
flowchart LR
    T["Table: 10M rows"] --> A["ANALYZE samples ~30,000 rows"]
    AV["Autovacuum: enough rows changed"] --> A
    A --> PS["pg_statistic, read via pg_stats"]
    T --> PC["pg_class: relpages, reltuples"]
    PS --> PL["Planner row estimates"]
    PC --> PL
```

Notice that the value summaries are a snapshot. PostgreSQL scales its row count to the table's current size on disk, but it does not learn about new values, such as a new region, until the next `ANALYZE`.

### How estimates are made

For `status = 'pending'`, the value is an MCV with frequency 0.005, so the estimate is 10,000,000 × 0.005 = **50,000 rows**.

For `customer_id = 48213`, the value is not an MCV, so the planner assumes values are spread evenly: 10,000,000 / 251,000 ≈ **40 rows**.

For two conditions joined by `AND`, PostgreSQL by default **multiplies** the selectivities, assuming the columns are independent. That is fine for `status` and `customer_id`. It goes badly wrong for correlated columns such as `city = 'Lyon' AND country = 'FR'`: if 1% of rows are in Lyon and 5% in France, the planner estimates 0.05% instead of the true 1%, a 20-fold underestimate. **Extended statistics** fix this:

```sql
CREATE STATISTICS addresses_city_country (dependencies)
    ON city, country FROM addresses;
ANALYZE addresses;
```

### When statistics go wrong

- **Stale statistics.** Autovacuum runs `ANALYZE` on a table when the number of changed rows passes a threshold: by default 50 rows plus 10% of the table. A bulk load of 4.8 million rows into a 10-million-row table crosses that, but the analyze happens some time later, and your report may run first. Run `ANALYZE` yourself after bulk loads.
- **Too coarse.** With 100 MCVs and 100 histogram buckets, skewed columns can be misjudged. Raise the target for one column with `ALTER TABLE orders ALTER COLUMN customer_id SET STATISTICS 1000;` then `ANALYZE`.
- **Hidden behind expressions.** The planner has no statistics for `lower(email)` unless an expression index exists on it. Without stats, it falls back to fixed default selectivities.
- **Correlated columns.** Use `CREATE STATISTICS` as above.

SQLite keeps similar, simpler statistics: `ANALYZE` writes them to the `sqlite_stat1` table. MySQL InnoDB keeps persistent index statistics, refreshed automatically or with `ANALYZE TABLE`, and MySQL 8.0 adds optional column histograms.

## Worked example

Back to the regional report. The tables after the overnight import, all figures illustrative:

- `customers`: 370,000 rows, including 120,000 new ones with `region = 'apac'`.
- `orders`: 14.8 million rows on 148,000 pages, with an index on `customer_id`.
- Last `ANALYZE`: before the import. Statistics say no customer has `region = 'apac'`.

```sql
SELECT c.region, date_trunc('month', o.created_at) AS month,
       sum(o.total_cents) AS revenue
FROM customers c
JOIN orders o ON o.customer_id = c.id
WHERE c.region = 'apac'
GROUP BY 1, 2;
```

**Step 1: get the real plan.** Run `EXPLAIN (ANALYZE, BUFFERS)` in a session with a statement timeout so it cannot run forever. Simplified output:

```text
HashAggregate  (rows=1) (actual rows=12 loops=1)
  ->  Nested Loop  (rows=1) (actual rows=4800000 loops=1)
        ->  Seq Scan on customers c  (rows=1) (actual rows=120000 loops=1)
              Filter: (region = 'apac')
              Rows Removed by Filter: 250000
        ->  Index Scan using orders_customer_id_idx on orders o
              (rows=40) (actual rows=40 loops=120000)
              Index Cond: (customer_id = c.id)
              Buffers: shared hit=1800000 read=3100000
Execution Time: 541000 ms
```

**Step 2: compare estimates with actuals, bottom up.** The `Seq Scan on customers` expected 1 row and got 120,000: off by 120,000 times. Everything above it was planned on that wrong number.

**Step 3: see what the bad estimate caused.** With 1 outer row, a `Nested Loop` with an index lookup is the cheapest plan. With 120,000 outer rows, the inner index scan runs 120,000 times. Each run descends the index and fetches 40 scattered heap pages. The `Buffers` line shows about 4.9 million page accesses, 3.1 million of them read from outside the buffer cache.

**Step 4: fix the statistics.**

```sql
ANALYZE customers;
ANALYZE orders;
```

**Step 5: check the new plan.** Simplified output:

```text
HashAggregate  (rows=12) (actual rows=12 loops=1)
  ->  Hash Join  (rows=4790000) (actual rows=4800000 loops=1)
        Hash Cond: (o.customer_id = c.id)
        ->  Seq Scan on orders o  (rows=14800000) (actual rows=14800000 loops=1)
        ->  Hash  (rows=119500) (actual rows=120000 loops=1)
              Buckets: 131072  Batches: 1
              ->  Seq Scan on customers c  (rows=119500) (actual rows=120000 loops=1)
                    Filter: (region = 'apac')
Execution Time: 2100 ms
```

Estimates now match within 1%. The planner builds a hash table of the 120,000 customers, which fits in memory here (`Batches: 1`; with a small `work_mem` it could spill), and reads `orders` once, sequentially: 148,000 pages instead of millions of random reads.

```anim
{
  "type": "table",
  "title": "Estimated versus actual rows, before and after ANALYZE",
  "columns": ["Node", "Estimated", "Actual", "Gap"],
  "frames": [
    { "rows": [["Seq Scan customers", "1", "120,000", "120,000x"], ["Index Scan orders", "40 x 1 loop", "40 x 120,000 loops", "120,000x"], ["Nested Loop", "1", "4,800,000", "4.8Mx"]], "highlight": [[0, 3]], "caption": "Before ANALYZE: the lowest node is already off by 120,000 times." },
    { "rows": [["Seq Scan customers", "1", "120,000", "120,000x"], ["Index Scan orders", "40 x 1 loop", "40 x 120,000 loops", "120,000x"], ["Nested Loop", "1", "4,800,000", "4.8Mx"]], "highlightRows": [1, 2], "caption": "Every node above it inherits the error, so the planner chose a nested loop." },
    { "rows": [["Seq Scan customers", "119,500", "120,000", "1.00x"], ["Seq Scan orders", "14,800,000", "14,800,000", "1.00x"], ["Hash Join", "4,790,000", "4,800,000", "1.00x"]], "highlightRows": [2], "caption": "After ANALYZE: estimates match and the planner picks a hash join." },
    { "rows": [["Seq Scan customers", "119,500", "120,000", "1.00x"], ["Seq Scan orders", "14,800,000", "14,800,000", "1.00x"], ["Hash Join", "4,790,000", "4,800,000", "1.00x"]], "highlight": [[2, 3]], "caption": "Runtime drops from about 9 minutes to about 2 seconds." }
  ]
}
```

Notice that the fix touched neither the query nor the indexes. The planner was doing the right thing with the wrong facts.

**Step 6: prevent a repeat.** Add `ANALYZE` to the end of the import job. For a table that grows in large bursts, also consider lowering its `autovacuum_analyze_scale_factor` so autovacuum analyzes it sooner.

**Step 7: see statistics change a plan in SQLite.** SQLite's planner also uses statistics, gathered by `ANALYZE` into `sqlite_stat1`. Here it must choose between an index on a column with two values and an index on a column with many values.

```python
import random
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INT, status TEXT)")
random.seed(1)
con.executemany("INSERT INTO orders VALUES (?, ?, ?)", [
    (i, random.randint(1, 50_000), "paid" if random.random() < 0.99 else "refunded")
    for i in range(1, 200_001)
])
con.execute("CREATE INDEX orders_status_idx ON orders (status)")
con.execute("CREATE INDEX orders_customer_idx ON orders (customer_id)")
q = "SELECT id FROM orders WHERE status = 'paid' AND customer_id > 49990"

def plan(sql):
    return [row[-1] for row in con.execute("EXPLAIN QUERY PLAN " + sql)]

print("before ANALYZE:", plan(q))
con.execute("ANALYZE")
print("after ANALYZE: ", plan(q))
```

Output with SQLite 3.26:

```text
before ANALYZE: ['SEARCH TABLE orders USING INDEX orders_status_idx (status=?)']
after ANALYZE:  ['SEARCH TABLE orders USING INDEX orders_customer_idx (customer_id>?)']
```

Without statistics, SQLite falls back on built-in guesses and picks the `status` index, which matches 99% of rows. After `ANALYZE`, it knows `status` has only two values and switches to the `customer_id` range, which matches about 40 rows.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Plain `EXPLAIN` | Safe, instant, no execution | Shows only estimates | Checking a plan for a slow or risky query |
| `EXPLAIN (ANALYZE, BUFFERS)` | Real rows, times, pages | Runs the query, including writes | You need to find where estimates go wrong |
| Manual `ANALYZE` after bulk loads | Fresh stats right away | A few seconds of sampling | After imports, large deletes, or new partitions |
| Higher statistics target | Better estimates on skewed columns | Slower `ANALYZE`, slightly slower planning | Estimates on one column are off by 10× or more |
| Extended statistics | Correct estimates for correlated columns | Extra `ANALYZE` work, needs choosing column groups | Multi-column filters are badly underestimated |

Failure modes:

- **Plan flips.** A small data change pushes an estimate past a threshold and the plan changes overnight. Watch query latency per statement, not just averages.
- **Nested loop on a big outer side.** The classic result of an underestimate. Look for `loops=` in the tens of thousands.
- **Hash spills.** `Batches` above 1 means the hash did not fit in `work_mem`. Raising `work_mem` for that session or query can help, but it applies per operation, so raise it carefully.
- **Measuring a warm cache.** A second run of the same query is faster because pages are cached. Look at `Buffers: read=` to see cold reads.

## Common mistakes

- **Reading plans top down:** the cause is usually at the bottom. Start at the most indented node and work up, comparing estimated and actual rows.
- **Forgetting `loops`:** `actual rows=40 loops=120000` means 4.8 million rows, not 40. Multiply before you judge a node.
- **Running `EXPLAIN ANALYZE` on a `DELETE` in production:** it executes. Wrap writes in a transaction you roll back.
- **Adding an index when the estimate is the problem:** a new index will not fix a planner that thinks 120,000 rows are 1. Fix statistics first, then decide on indexes.
- **Turning planner features off globally:** `SET enable_nestloop = off` for the whole server hides one problem and creates others. Use such settings only to test a theory in one session.

## In an interview

Expect "a query got slow, how do you investigate?" or "explain the join algorithms".

A strong answer runs `EXPLAIN (ANALYZE, BUFFERS)`, reads the plan bottom up, compares estimated with actual rows, and traces the first big gap to stale, coarse or missing statistics, or to a query shape that hides an index. It names the three join methods with when each wins, and says why `Sort` and the hash build are blocking steps.

Likely follow-ups:

- **"Why would the planner choose a nested loop for a big join?"** Because it estimated a small outer side. Check the outer node's estimate against its actual rows.
- **"Why is my index not used?"** The planner estimated many matching rows and found a sequential scan cheaper, the condition is not sargable, or statistics are wrong. `EXPLAIN` shows which.
- **"How does PostgreSQL estimate WHERE a = 1 AND b = 2?"** It multiplies the two selectivities, assuming independence, unless extended statistics exist for those columns.

## Practice

1. A plan shows `Index Scan ... (rows=5) (actual rows=3 loops=25000)` under a `Nested Loop` whose outer node shows `(rows=10) (actual rows=25000)`. What is wrong and what do you check first?

> [!TIP]
> **Answer:** The outer side was estimated at 10 rows but produced 25,000, so the inner index scan ran 25,000 times and returned 75,000 rows in total. Check the outer node's statistics: run `ANALYZE` on that table, look at `pg_stats` for the filtered column, and check for correlated conditions.

2. `orders` has 100,000 pages and 10 million rows. Using the default cost settings, estimate the cost of `SELECT * FROM orders WHERE status = 'paid'` as a sequential scan.

> [!TIP]
> **Answer:** 100,000 × 1.0 for pages, plus 10,000,000 × 0.01 for rows, plus 10,000,000 × 0.0025 for the one `=` check: 100,000 + 100,000 + 25,000 = 225,000 cost units.

3. `pg_stats` for `status` shows `most_common_vals = {paid,shipped,pending}` and `most_common_freqs = {0.8,0.195,0.005}` on a 10-million-row table. How many rows does the planner expect for `status = 'shipped'`, and for `status = 'shipped' AND customer_id = 48213` if `customer_id` has 250,000 distinct values?

> [!TIP]
> **Answer:** 10,000,000 × 0.195 = 1,950,000 rows for `shipped`. For both conditions, the planner multiplies selectivities: 0.195 × (1 / 250,000) × 10,000,000 ≈ 7.8 rows.

## Recap

- The planner estimates rows and cost for candidate plans and picks the cheapest estimate. Bad estimates make bad plans.
- Read plans bottom up. Compare `rows=` estimated with actual, and multiply actual rows by `loops`.
- Costs come from settings like `seq_page_cost = 1.0` and `random_page_cost = 4.0`; `BUFFERS` shows real pages.
- Scans: Seq Scan, Index Scan, Index Only Scan, and Bitmap Index Scan plus Bitmap Heap Scan for the middle ground.
- Joins: Nested Loop for small outer sides with an indexed inner side, Hash Join for large unsorted equality joins, Merge Join for pre-sorted inputs.
- `ANALYZE` samples about 30,000 rows per table by default and fills `pg_stats`: null fraction, distinct count, MCVs, histograms, correlation.
- Run `ANALYZE` after bulk loads, raise targets for skewed columns, and use `CREATE STATISTICS` for correlated ones.

## Further reading

- [PostgreSQL: Using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html): plan structure, cost calculations and `EXPLAIN ANALYZE` caveats, with worked examples.
- [PostgreSQL: Statistics Used by the Planner](https://www.postgresql.org/docs/current/planner-stats.html): single-column and extended statistics and how `ANALYZE` gathers them.
- [PostgreSQL: Row Estimation Examples](https://www.postgresql.org/docs/current/row-estimation-examples.html): how MCVs, histograms and distinct counts become row estimates.
- [PostgreSQL: Query Planning configuration](https://www.postgresql.org/docs/current/runtime-config-query.html): cost constants, `work_mem`-related planner settings and `default_statistics_target`.
- [SQLite: EXPLAIN QUERY PLAN](https://www.sqlite.org/eqp.html): how to read SQLite's plan output.
- [Use The Index, Luke](https://use-the-index-luke.com/): execution plans and join methods explained across several databases.
