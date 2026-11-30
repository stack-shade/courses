---
title: "Query planning and EXPLAIN"
subtitle: "Module 3: Indexes and query performance"
---

<!-- layout: title -->
# Query planning and EXPLAIN
See what the database decided, what it expected, and what really happened.

???
In this lesson we open the planner's box. We will read EXPLAIN and EXPLAIN ANALYZE output, meet the scan and join methods, and see how statistics drive every choice. Plan output on these slides is simplified, from PostgreSQL.

---

<!-- layout: numbers -->
# Same query, same indexes, new data
- **2 s** before an overnight import
- **9 min** the morning after
- **120,000** new customers the planner did not know about
- **1 command** to fix it: `ANALYZE`

???
A regional report went from two seconds to nine minutes. Nobody touched the query or the indexes. The statistics still described yesterday's data, so the planner chose a plan built for one row. Refreshing statistics fixed it.

---

<!-- layout: diagram -->
# How a plan is chosen
```mermaid
flowchart LR
    SQL["SQL"] --> G["Candidate plans"]
    S["Statistics"] --> E["Estimated rows and cost"]
    G --> E
    E --> C["Cheapest estimate"]
    C --> X["Executor"]
```
The planner compares estimates, never real runs.

???
The planner generates candidate plans, estimates how many rows each step produces and what it costs, and runs the cheapest estimate. If the estimates are wrong, the cheapest-looking plan can be the slowest real one.

---

<!-- layout: code -->
# Reading EXPLAIN
```text
Limit  (cost=0.56..30.20 rows=20 width=24)
  ->  Index Only Scan Backward using
        orders_cust_status_created_idx on orders
        (cost=0.56..47.80 rows=32 width=24)
        Index Cond: ((customer_id = 48213)
                     AND (status = 'paid'))
```

???
Each arrow is a node, and rows flow up from the most indented one. Cost shows startup and total in planner units. Rows and width are estimates. Index Cond is what searched the index; a Filter line would be rows checked after fetching.

---

<!-- layout: numbers -->
# Where cost units come from
- **1.0** `seq_page_cost` per sequential page
- **4.0** `random_page_cost` per random page
- **0.01** `cpu_tuple_cost` per row
- **225,000** units to scan 10M rows on 100,000 pages

???
These are PostgreSQL defaults. A sequential scan with one condition costs pages times one, plus rows times one hundredth, plus rows times a quarter of a hundredth for the check. That gives two hundred twenty-five thousand units for our orders table.

---

<!-- layout: bullets -->
# EXPLAIN ANALYZE adds the truth
- `actual time` in ms, **per loop**
- `actual rows`, **per loop**: multiply by `loops`
- `BUFFERS`: pages hit in cache and read from outside
- It **runs** the query: roll back writes

???
The most useful habit is comparing estimated rows with actual rows on every node. A gap of ten times or more is a warning. And remember it really executes, so wrap any update or delete in a transaction you roll back.

---

<!-- layout: compare -->
# Scan methods
## Few or ordered rows
- **Index Scan**: descend, fetch each row
- **Index Only Scan**: answer from the index
- Best for selective conditions
## Many rows
- **Seq Scan**: read every page in order
- **Bitmap Heap Scan**: collect TIDs, read pages once in order
- Bitmap is the middle ground

???
For a few rows, follow the index. For a large share of the table, read everything sequentially. In between, a bitmap scan gathers matching row addresses from the index, sorts them by page, and reads each heap page once.

---

<!-- layout: bullets -->
# Three join methods
- **Nested Loop**: per outer row, look up the inner side
- **Hash Join**: hash the smaller input, stream the larger
- **Merge Join**: walk two inputs sorted on the key
- Choice depends on **estimated row counts**

???
Nested loop is ideal when the outer side is small and the inner side has an index. Hash join wins for large unsorted equality joins. Merge join wins when both sides already come sorted. All three choices depend on how many rows the planner expects.

---

<!-- layout: diagram -->
# Choosing a join
```mermaid
flowchart TD
    Q{"Outer rows?"} -->|"few"| NL["Nested Loop"]
    Q -->|many| S{"Inputs sorted?"}
    S -->|yes| MJ["Merge Join"]
    S -->|no| HJ["Hash Join"]
```
A wrong row estimate leads straight to the wrong branch.

???
If the planner believes the outer side has one row, nested loop looks perfect. If it really has a hundred and twenty thousand, the inner lookup runs a hundred and twenty thousand times. That is the most common bad plan you will see.

---

<!-- layout: anim -->
# How a plan tree runs

```anim
{
  "type": "graph",
  "title": "Executing a plan tree",
  "nodes": [
    { "id": "lim", "label": "Limit 10", "col": 2, "row": 0 },
    { "id": "sort", "label": "Sort", "col": 2, "row": 1 },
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
    { "active": ["lim"], "caption": "Limit asks for a row; nothing has run yet." },
    { "active": ["sc", "h"], "edges": [["sc", "h"]], "status": { "h": "building" }, "caption": "Hash Join builds a hash table of customers first." },
    { "active": ["so", "hj"], "edges": [["so", "hj"]], "status": { "hj": "probing" }, "caption": "Orders stream past and probe the hash." },
    { "active": ["hj", "sort"], "edges": [["hj", "sort"]], "status": { "sort": "collecting" }, "caption": "Sort must collect every joined row." },
    { "active": ["sort", "lim"], "edges": [["sort", "lim"]], "status": { "lim": "10 rows" }, "caption": "Sort emits in order; Limit stops at 10." }
  ]
}
```

???
Execution is pulled from the top. The hash join first builds its hash table from customers, then streams orders past it. Matches go to the sort, which is a blocking step: it must see every row before it emits the first. Only then does the limit get its ten rows, so here the limit saves very little.

---

<!-- layout: code -->
# What the planner knows: pg_stats
```text
 attname | n_distinct | most_common_vals       | most_common_freqs
---------+------------+------------------------+-------------------
 status  |          3 | {paid,shipped,pending} | {0.8,0.195,0.005}

-- status = 'pending'  -> 10,000,000 x 0.005 = 50,000 rows
-- customer_id = 48213 -> 10,000,000 / 251,000 ~ 40 rows
```

???
ANALYZE samples about thirty thousand rows per table by default and stores null fractions, distinct counts, most common values and histograms. A common value is estimated from its frequency. Other values are assumed to be spread evenly.

---

<!-- layout: bullets -->
# When statistics mislead
- **Stale**: bulk load before autovacuum analyzes
- **Coarse**: raise `SET STATISTICS` on skewed columns
- **Correlated**: `city` and `country` multiplied as independent
- Fix correlation with `CREATE STATISTICS`

???
Autovacuum analyzes after about ten percent of a table changes, but your report may run first. Skewed columns may need a higher statistics target. And for correlated columns the default assumption of independence underestimates badly; extended statistics fix that.

---

<!-- layout: code -->
# The bad plan, simplified
```text
Nested Loop  (rows=1) (actual rows=4800000 loops=1)
  ->  Seq Scan on customers c
        (rows=1) (actual rows=120000 loops=1)
        Filter: (region = 'apac')
  ->  Index Scan using orders_customer_id_idx on orders o
        (rows=40) (actual rows=40 loops=120000)
        Index Cond: (customer_id = c.id)
```

???
Read from the bottom. The customer scan expected one row and got a hundred and twenty thousand. So the inner index scan ran a hundred and twenty thousand times, millions of random page reads. Every node above inherits that error.

---

<!-- layout: anim -->
# Estimates before and after ANALYZE

```anim
{
  "type": "table",
  "title": "Estimated versus actual rows",
  "columns": ["Node", "Estimated", "Actual"],
  "frames": [
    { "rows": [["Seq Scan customers", "1", "120,000"], ["Nested Loop", "1", "4,800,000"]], "highlight": [[0, 1], [0, 2]], "caption": "Before: the lowest node is off by 120,000 times." },
    { "rows": [["Seq Scan customers", "119,500", "120,000"], ["Hash Join", "4,790,000", "4,800,000"]], "highlightRows": [1], "caption": "After ANALYZE: estimates match and a hash join is chosen." },
    { "rows": [["Seq Scan customers", "119,500", "120,000"], ["Hash Join", "4,790,000", "4,800,000"], ["Runtime", "9 min", "2 s"]], "highlightRows": [2], "caption": "The report drops from about 9 minutes to about 2 seconds." }
  ]
}
```

???
Before ANALYZE, the customer scan estimate is one and the truth is a hundred and twenty thousand. After ANALYZE the estimates are within one percent, the planner switches to a hash join that reads orders once, and the report goes back to about two seconds.

---

<!-- layout: compare -->
# EXPLAIN across engines
## PostgreSQL and MySQL
- `EXPLAIN` for estimates
- `EXPLAIN ANALYZE` to run and measure
- MySQL 8.0.18+ for `EXPLAIN ANALYZE`
## SQLite
- `EXPLAIN QUERY PLAN`
- `SCAN` versus `SEARCH ... USING INDEX`
- `ANALYZE` fills `sqlite_stat1`

???
PostgreSQL gives the richest output. MySQL eight has a tree format and EXPLAIN ANALYZE. SQLite shows a compact plan without timings, but its planner also changes choices after ANALYZE, as the lesson's script shows.

---

<!-- layout: quiz -->
# A node shows actual rows=40 loops=120000. How many rows did it produce in total?
- 40
- 120,000
- 4,800,000 (correct)
- It depends on the estimate

???
Actual rows are reported per loop. Forty rows times a hundred and twenty thousand loops is four point eight million. Forgetting to multiply by loops is the most common misreading of a plan.

---

<!-- layout: recap -->
# Recap
- Plans are chosen on **estimates**; bad estimates make bad plans
- Read **bottom up**; compare estimated and actual rows
- Multiply actual rows by **loops**
- Nested loop, hash and merge joins each suit different sizes
- `ANALYZE` after bulk loads; extended stats for correlated columns

???
That is how to read a plan and why it was chosen. Next lesson we fix the query side: N plus one queries, pagination that stays fast at depth, and predicates that keep indexes usable.
