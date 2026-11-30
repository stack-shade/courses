---
title: "Subqueries, CTEs and window functions"
slug: "04-subqueries-ctes-and-window-functions"
number: 4
module: "sql"
summary: "Subqueries, common table expressions, recursive queries and window functions for rankings and running totals."
objectives:
  - "Use subqueries and CTEs to structure complex queries, and avoid the NOT IN trap"
  - "Use window functions for ranks, top-N per group, running totals and comparisons with the previous row"
  - "Query hierarchies and generate series with recursive CTEs"
prerequisites: ["03-joins-and-aggregation"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: WITH Queries (Common Table Expressions)"
    url: "https://www.postgresql.org/docs/current/queries-with.html"
  - title: "PostgreSQL documentation: Window Functions tutorial"
    url: "https://www.postgresql.org/docs/current/tutorial-window.html"
  - title: "PostgreSQL documentation: Subquery Expressions"
    url: "https://www.postgresql.org/docs/current/functions-subquery.html"
  - title: "SQLite: Window Functions"
    url: "https://www.sqlite.org/windowfunctions.html"
  - title: "SQLite: The WITH Clause"
    url: "https://www.sqlite.org/lang_with.html"
  - title: "CMU 15-445/645 Database Systems (course page)"
    url: "https://15445.courses.cs.cmu.edu/"
---

## Why this matters

The shop's dashboard needs three things: each customer's most recent order, the top two products in each category, and revenue per day with a running total.

A first attempt does it in application code. It fetches all customers, then runs one query per customer for their latest order. With 50,000 customers and an assumed 0.5 ms round trip per query, that is 50,000 × 0.5 ms = 25 s just in round trips, before any work. The running total is computed in a loop, and days with no sales are missing from the chart because no rows exist for them.

A second attempt stays in SQL but tries `GROUP BY customer_id` with `MAX(order_date)`. That gives the latest date, but not which order it was. Joining back on the date breaks when two orders share a date.

Meanwhile, a marketing query asks for "customers who have not referred anyone":

```sql
SELECT name FROM customers
WHERE customer_id NOT IN (SELECT referred_by FROM customers);
```

It returns **zero rows**. Chen, Dina and Eli have referred nobody, so the right answer has 3 rows.

All three problems have clean answers in SQL: subqueries and CTEs to break a query into named steps, window functions to compute per-row results over related rows, and recursive CTEs to generate rows such as missing days. Queries use the PostgreSQL dialect, with notes for SQLite and MySQL.

## Mental model

Think of three tools, each answering a different question.

- A **subquery** is a query used where a value or a table is expected. "Products priced above *(the average price)*."
- A **CTE** (common table expression, the `WITH` clause) is a named step. A long query becomes a short pipeline of small, named tables, each built from the ones before.
- A **window function** answers "for this row, what about the rows related to it?" without collapsing them. Each row keeps its identity and gains a column such as its rank or the running total so far.

```mermaid
flowchart LR
    R["6 order rows"] --> G["GROUP BY customer"]
    G --> G2["4 rows: one per customer"]
    R --> W["Window: PARTITION BY customer"]
    W --> W2["6 rows, each with its rank"]
```

Notice the difference in output size. `GROUP BY` folds each group into one row and loses the details. A window keeps every row and adds information computed from its group. That is why "latest order per customer" is easy with a window and awkward with `GROUP BY`.

## Subqueries

### Kinds of subquery

| Kind | Returns | Used in | Example |
|---|---|---|---|
| Scalar | One value (one row, one column) | `SELECT`, `WHERE` | `price > (SELECT AVG(price) FROM products)` |
| Row set for `IN` or `EXISTS` | A column of values, or just "any rows?" | `WHERE` | `customer_id IN (SELECT customer_id FROM orders)` |
| Derived table | A whole table | `FROM` | `FROM (SELECT ... GROUP BY order_id) AS t` |
| Correlated | Any of the above, re-evaluated per outer row | Anywhere | `(SELECT MAX(order_date) FROM orders o WHERE o.customer_id = c.customer_id)` |

A scalar subquery must return at most one row. `WHERE price > (SELECT price FROM products WHERE category = 'home')` fails in PostgreSQL with `more than one row returned by a subquery used as an expression`, because there are three home products. If it returns no rows, its value is `NULL`.

A **correlated** subquery refers to a column of the outer query, so logically it runs once per outer row:

```sql
SELECT c.name,
       (SELECT MAX(o.order_date)
        FROM orders AS o
        WHERE o.customer_id = c.customer_id) AS last_order
FROM customers AS c;
```

This gives Asha 2026-03-05, Ben 2026-03-10, Chen 2026-03-07, Dina 2026-03-09 and Eli `NULL`. Planners can often turn correlated subqueries into joins, but not always, so check the plan on large tables (lesson 13).

### EXISTS, IN and the NOT IN trap

`EXISTS (subquery)` is true if the subquery returns at least one row. It does not care what the rows contain, which is why people write `SELECT 1` inside it.

```sql
-- customers with at least one shipped order: Asha, Ben, Chen
SELECT name
FROM customers AS c
WHERE EXISTS (
  SELECT 1 FROM orders AS o
  WHERE o.customer_id = c.customer_id AND o.status = 'shipped'
);
```

`IN` with a subquery gives the same answer here. The difference appears with negation and `NULL`.

`x NOT IN (a, b, NULL)` means `x <> a AND x <> b AND x <> NULL`. The last test is always unknown, so the whole expression can never be true. In the opening query, `referred_by` is `NULL` for Asha and Eli, so the subquery's list contains `NULL`, and no customer passes. Zero rows, no error.

```mermaid
flowchart TD
    Q["customer_id NOT IN (1, 2, 1, NULL, NULL)"] --> A{"Equal to 1 or 2?"}
    A -->|yes| F["false: dropped"]
    A -->|no| U["compare with NULL: unknown"]
    U --> D["unknown: dropped"]
```

Notice that no branch leads to true. That is the whole bug.

The fix is `NOT EXISTS`, which only asks whether a matching row exists:

```sql
-- customers who have referred nobody: Chen, Dina, Eli
SELECT name
FROM customers AS c
WHERE NOT EXISTS (
  SELECT 1 FROM customers AS r
  WHERE r.referred_by = c.customer_id
);
```

Make it a habit: use `NOT EXISTS` for anti-joins, and use `NOT IN` only with a literal list or a subquery column that is declared `NOT NULL`.

### LATERAL: a derived table that can see the outer row

A plain derived table in `FROM` cannot refer to other tables in the same `FROM`. PostgreSQL's `LATERAL` keyword lifts that rule: the subquery runs once per outer row and may use its columns. That makes "the latest N rows per parent" read naturally:

```sql
SELECT c.name, recent.order_id, recent.order_date
FROM customers AS c
CROSS JOIN LATERAL (
  SELECT o.order_id, o.order_date
  FROM orders AS o
  WHERE o.customer_id = c.customer_id
  ORDER BY o.order_date DESC, o.order_id DESC
  LIMIT 1
) AS recent
ORDER BY c.customer_id;
```

This returns Asha 103, Ben 106, Chen 104 and Dina 105. Eli is missing because `CROSS JOIN` behaves like an inner join; write `LEFT JOIN LATERAL (...) AS recent ON true` to keep him with `NULL`s. With an index on `orders (customer_id, order_date)`, each lateral subquery is a short index lookup, which can beat a window function when each customer has thousands of orders and you want only one. MySQL supports `LATERAL` from 8.0.14. SQLite does not have it, so use a window function or a correlated subquery there.

## Common table expressions

### Naming the steps

A CTE names a subquery at the top of a statement. Here is lesson 3's fan-out-safe report rewritten as a pipeline, now asking which customers spent more than the average customer:

```sql
WITH order_goods AS (
  SELECT order_id, SUM(quantity * unit_price) AS goods
  FROM order_items
  GROUP BY order_id
),
customer_spend AS (
  SELECT o.customer_id, SUM(g.goods) AS spent
  FROM orders AS o
  JOIN order_goods AS g ON g.order_id = o.order_id
  WHERE o.status <> 'cancelled'
  GROUP BY o.customer_id
)
SELECT c.name, s.spent
FROM customers AS c
JOIN customer_spend AS s ON s.customer_id = c.customer_id
WHERE s.spent > (SELECT AVG(spent) FROM customer_spend)
ORDER BY s.spent DESC;
```

| name | spent |
|---|---|
| Chen | 128.00 |
| Ben | 120.00 |

The average over the three spending customers is (78 + 120 + 128) / 3 ≈ 108.67, so Asha's 78.00 is below it. Notice that `customer_spend` is used twice, once in the join and once in the scalar subquery. With derived tables you would have to write it out twice.

```mermaid
flowchart LR
    OI[order_items] --> G["order_goods: 1 row per order"]
    G --> S["customer_spend: 1 row per customer"]
    O[orders] --> S
    S --> F["final SELECT: above average"]
    C[customers] --> F
```

Notice that each box states its grain. Naming steps this way is the easiest defence against the fan-out bugs from lesson 3.

### Do CTEs cost anything?

A CTE is mainly a readability tool, but it can affect the plan. In PostgreSQL before version 12, every CTE was computed once and stored, and the planner could not push filters from the outer query into it. From version 12, a non-recursive CTE that has no side effects and is referenced once is inlined like a subquery. You can force either behaviour with `WITH name AS MATERIALIZED (...)` or `AS NOT MATERIALIZED (...)`. Other engines make their own choices, so on large data look at the plan rather than assuming.

Support: PostgreSQL has had `WITH` for a long time, SQLite since version 3.8.3, and MySQL since 8.0.

## Window functions

### OVER, PARTITION BY and ORDER BY

A window function is an aggregate or ranking function followed by `OVER (...)`. Inside `OVER`:

- `PARTITION BY` splits rows into groups, like `GROUP BY`, but without collapsing them.
- `ORDER BY` orders rows within each partition, which ranking and running totals need.
- An optional **frame** says which rows around the current row to include.

Latest order per customer, solved:

```sql
SELECT order_id, customer_id, order_date
FROM (
  SELECT order_id, customer_id, order_date,
         ROW_NUMBER() OVER (
           PARTITION BY customer_id
           ORDER BY order_date DESC, order_id DESC
         ) AS rn
  FROM orders
) AS ranked
WHERE rn = 1;
```

```anim
{
  "type": "table",
  "title": "ROW_NUMBER per customer, newest first",
  "columns": ["customer_id", "order_id", "order_date", "rn"],
  "frames": [
    { "rows": [["1", "101", "03-02", ""], ["1", "103", "03-05", ""], ["2", "102", "03-02", ""], ["2", "106", "03-10", ""], ["3", "104", "03-07", ""], ["4", "105", "03-09", ""]], "caption": "PARTITION BY customer_id splits the six orders into four groups." },
    { "rows": [["1", "103", "03-05", "1"], ["1", "101", "03-02", "2"], ["2", "106", "03-10", ""], ["2", "102", "03-02", ""], ["3", "104", "03-07", ""], ["4", "105", "03-09", ""]], "highlightRows": [0], "caption": "Within customer 1, newest first: 103 gets 1, 101 gets 2." },
    { "rows": [["1", "103", "03-05", "1"], ["1", "101", "03-02", "2"], ["2", "106", "03-10", "1"], ["2", "102", "03-02", "2"], ["3", "104", "03-07", "1"], ["4", "105", "03-09", "1"]], "highlightRows": [0, 2, 4, 5], "caption": "Numbering restarts in each partition. Rows with rn = 1 are the latest." },
    { "rows": [["1", "103", "03-05", "1"], ["2", "106", "03-10", "1"], ["3", "104", "03-07", "1"], ["4", "105", "03-09", "1"]], "caption": "The outer WHERE rn = 1 keeps one order per customer." }
  ]
}
```

Notice that the numbering restarts at 1 for every customer, and that every row is still there until the outer query filters. The `order_id DESC` tiebreaker makes the result deterministic if two orders share a date.

Why the wrapper query? Window functions are computed after `WHERE`, `GROUP BY` and `HAVING`, just before `ORDER BY`. So you cannot filter on `rn` in the same query's `WHERE`; you filter one level out. A CTE works just as well as the derived table.

The same pattern gives **top N per group**: `PARTITION BY category ORDER BY price DESC` and `WHERE rn <= 2` returns the rug and lamp for home, and the kettle and mug for kitchen.

### ROW_NUMBER, RANK and DENSE_RANK

The three ranking functions differ only on ties. Orders 101 and 102 share 2 March:

| order_id | order_date | ROW_NUMBER | RANK | DENSE_RANK |
|---|---|---|---|---|
| 101 | 2026-03-02 | 1 | 1 | 1 |
| 102 | 2026-03-02 | 2 | 1 | 1 |
| 103 | 2026-03-05 | 3 | 3 | 2 |
| 104 | 2026-03-07 | 4 | 4 | 3 |

(Ordered by `order_date` only; rows 105 and 106 continue the pattern.) `ROW_NUMBER` always gives distinct numbers and breaks ties arbitrarily unless you add a tiebreaker. `RANK` gives ties the same number and skips the next ones, like a sports table. `DENSE_RANK` gives ties the same number without gaps.

### Aggregates as windows: totals, shares and running sums

Any aggregate can be a window function:

- `SUM(revenue) OVER ()` is the grand total on every row, so `100 * revenue / SUM(revenue) OVER ()` is each row's share.
- `SUM(revenue) OVER (ORDER BY day)` is a running total.
- `LAG(revenue) OVER (ORDER BY day)` is the previous row's value, and `LEAD` the next row's. The first row's `LAG` is `NULL`.

> [!WARNING]
> With `ORDER BY` and no explicit frame, the default frame is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`. "Current row" then includes every row that ties on the sort key. Running `SUM(shipping_fee) OVER (ORDER BY order_date)` gives orders 101 and 102 both 10.00, because they share a date. If you want a strict row-by-row total, order by a unique key and write `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`.

Support: PostgreSQL has window functions since 8.4, SQLite since 3.25, and MySQL since 8.0.

## Recursive CTEs

`WITH RECURSIVE` lets a CTE refer to itself. It has two parts joined by `UNION ALL`: an **anchor** query that produces the starting rows, and a **recursive** query that produces new rows from the rows of the previous round. It stops when a round produces no rows.

```sql
WITH RECURSIVE chain AS (
  SELECT customer_id, name, 0 AS depth
  FROM customers
  WHERE customer_id = 1                          -- anchor: Asha
  UNION ALL
  SELECT c.customer_id, c.name, ch.depth + 1
  FROM customers AS c
  JOIN chain AS ch ON c.referred_by = ch.customer_id   -- step
)
SELECT name, depth FROM chain ORDER BY depth, name;
```

```anim
{
  "type": "table",
  "title": "Walking Asha's referral tree",
  "columns": ["round", "new rows", "depth"],
  "frames": [
    { "rows": [["anchor", "Asha", "0"]], "caption": "The anchor returns Asha at depth 0." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"]], "highlightRows": [1], "caption": "Round 1 finds customers referred by Asha: Ben and Dina." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"], ["2", "Chen", "2"]], "highlightRows": [2], "caption": "Round 2 finds customers referred by Ben or Dina: Chen." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"], ["2", "Chen", "2"], ["3", "none", "-"]], "highlight": [[3, 1]], "caption": "Round 3 finds nobody referred by Chen, so recursion stops." }
  ]
}
```

Notice that each round only looks at the rows the previous round added, not the whole result so far. That is what makes the recursion terminate on a tree.

Two safety rules. If the data can contain a cycle (A referred B, B referred A), `UNION ALL` loops forever; add a depth limit such as `WHERE ch.depth < 20`. `UNION` instead of `UNION ALL` discards rows already produced, which also stops a cycle, but only if the rows carry no ever-changing column such as `depth`. And recursion is for walking hierarchies and generating sequences, not for loops you could write as a join.

The second common use is a **series**. PostgreSQL has `generate_series`, but a recursive CTE works everywhere:

```sql
WITH RECURSIVE days AS (
  SELECT DATE '2026-03-02' AS day
  UNION ALL
  SELECT day + 1 FROM days WHERE day < DATE '2026-03-10'
)
SELECT day FROM days;
```

In SQLite, dates are text, so the step is `SELECT date(day, '+1 day') FROM days WHERE day < '2026-03-10'` with the anchor `SELECT '2026-03-02'`. In MySQL, use `day + INTERVAL 1 DAY`.

## Worked example

The dashboard needs daily revenue from 2 to 10 March, with zero for days without sales, a running total and the change from the previous day. Cancelled orders do not count.

**Step 1: generate every day.** The `days` CTE above gives 9 rows, 2 March to 10 March.

**Step 2: compute revenue for days that had sales.** Group non-cancelled order lines by date:

```sql
daily AS (
  SELECT o.order_date, SUM(oi.quantity * oi.unit_price) AS revenue
  FROM orders AS o
  JOIN order_items AS oi ON oi.order_id = o.order_id
  WHERE o.status <> 'cancelled'
  GROUP BY o.order_date
)
```

This gives four rows: 2 March 91.00 (orders 101 and 102: 46 + 45), 5 March 32.00, 7 March 128.00, and 10 March 75.00. Order 105 on 9 March is cancelled, so 9 March has no row.

**Step 3: fill the gaps with a LEFT JOIN** from `days` to `daily`, and `COALESCE` the missing revenue to 0.

**Step 4: add the window columns.** Each day appears once, so the default frame's tie behaviour does not matter here.

```sql
WITH RECURSIVE days AS (
  SELECT DATE '2026-03-02' AS day
  UNION ALL
  SELECT day + 1 FROM days WHERE day < DATE '2026-03-10'
),
daily AS (
  SELECT o.order_date, SUM(oi.quantity * oi.unit_price) AS revenue
  FROM orders AS o
  JOIN order_items AS oi ON oi.order_id = o.order_id
  WHERE o.status <> 'cancelled'
  GROUP BY o.order_date
),
filled AS (
  SELECT d.day, COALESCE(r.revenue, 0) AS revenue
  FROM days AS d
  LEFT JOIN daily AS r ON r.order_date = d.day
)
SELECT day, revenue,
       SUM(revenue) OVER (ORDER BY day)            AS running_total,
       revenue - LAG(revenue) OVER (ORDER BY day)  AS change
FROM filled
ORDER BY day;
```

`WITH RECURSIVE` applies to the whole `WITH` list, so the non-recursive CTEs can sit beside the recursive one.

**Result.**

| day | revenue | running_total | change |
|---|---|---|---|
| 2026-03-02 | 91.00 | 91.00 | NULL |
| 2026-03-03 | 0 | 91.00 | -91.00 |
| 2026-03-04 | 0 | 91.00 | 0 |
| 2026-03-05 | 32.00 | 123.00 | 32.00 |
| 2026-03-06 | 0 | 123.00 | -32.00 |
| 2026-03-07 | 128.00 | 251.00 | 128.00 |
| 2026-03-08 | 0 | 251.00 | -128.00 |
| 2026-03-09 | 0 | 251.00 | 0 |
| 2026-03-10 | 75.00 | 326.00 | 75.00 |

**Step 5: check.** The final running total, 326.00, equals the non-cancelled goods total from lesson 3 (416.00 minus order 105's 90.00). The chart now has a point for every day, and the whole thing is one query with one round trip.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Correlated subquery | Reads like the question | May run per outer row on some plans | Small outer sets, or the planner turns it into a join |
| Derived table | Self-contained, works everywhere | Hard to read when nested; cannot be reused | One short intermediate step |
| CTE | Named, reusable steps; easy to test one at a time | Can change the plan (materialisation) | Any query with more than two steps |
| Window function | Per-row results without losing rows; one pass | Must wrap to filter; frame defaults surprise people | Ranks, top-N per group, running totals, previous-row comparisons |
| `GROUP BY` plus join back | Works without window support | Breaks on ties; more joins | Very old engines only |
| Recursive CTE | Hierarchies and series in SQL | Can loop forever on cycles; harder to optimise | Trees of unknown depth, gap filling |

Failure modes:

- **`NOT IN` with a nullable subquery** returns no rows. Use `NOT EXISTS`.
- **A scalar subquery that returns two rows** fails at run time, perhaps only after the data changes. Make sure it is keyed by a unique column or aggregated.
- **Ties in window ordering** make `ROW_NUMBER` pick arbitrarily and make the default frame include peers. Add a unique tiebreaker.
- **Runaway recursion** on cyclic data. Add a depth limit or use `UNION`.

## Common mistakes

- **Using `NOT IN (subquery)` on a nullable column:** a single `NULL` makes the result empty. Use `NOT EXISTS`.
- **Filtering a window result in the same `WHERE`:** window functions run after `WHERE`. Wrap the query in a CTE or derived table and filter outside.
- **Using `ROW_NUMBER` without a unique sort:** the "latest" row changes between runs when dates tie. Add the primary key as the last sort key.
- **Relying on the default window frame for running totals:** tied rows share one value. Use `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` with a unique order.
- **Nesting derived tables three deep:** the query becomes unreadable and the same logic gets copied. Use a CTE per step, each with a clear grain.
- **Writing a recursive CTE without a stop condition:** cyclic data runs until a limit or timeout. Add a depth column and a maximum.

## In an interview

Window functions are a favourite: "latest order per customer", "top 3 products per category", "running total", "month-over-month change". `NOT IN` versus `NOT EXISTS` is a common follow-up, and recursive CTEs appear with org charts or category trees.

A strong answer uses `ROW_NUMBER` (or `RANK` if ties should all be kept) in a CTE and filters outside, states the tiebreaker, explains why window functions keep rows when `GROUP BY` does not, and mentions the `NULL` trap with `NOT IN`.

Likely follow-ups:

- **"ROW_NUMBER, RANK or DENSE_RANK for top 3?"** `ROW_NUMBER` for exactly 3 rows; `RANK` to include everyone tied at third, which may return more than 3; `DENSE_RANK` for the top 3 distinct values.
- **"Why can't you put the window function in WHERE?"** Window functions are evaluated after `WHERE`, `GROUP BY` and `HAVING`. Filter in an outer query.
- **"Is a CTE slower than a subquery?"** It depends on the engine and version. PostgreSQL 12 and later inline simple CTEs; you can force materialisation. Check the plan.

## Practice

1. Write a query that returns, for each category, the most expensive product, and keeps all products if two tie for the top price.

> [!TIP]
> **Answer:** `WITH ranked AS (SELECT name, category, price, RANK() OVER (PARTITION BY category ORDER BY price DESC) AS r FROM products) SELECT name, category, price FROM ranked WHERE r = 1;` On the shop data this returns the rug (home) and the kettle (kitchen). `RANK` keeps ties; `ROW_NUMBER` would drop one arbitrarily.

2. `SELECT name FROM products WHERE product_id NOT IN (SELECT product_id FROM order_items)` returns the clock. Is it safe? When would it break?

> [!TIP]
> **Answer:** It works today because `order_items.product_id` is declared `NOT NULL`. If that column ever allowed `NULL` and one row had it, the query would return no rows. `NOT EXISTS (SELECT 1 FROM order_items AS oi WHERE oi.product_id = p.product_id)` is safe either way.

3. Compute each order's share of its customer's total shipping, for all six orders.

> [!TIP]
> **Answer:** `SELECT order_id, customer_id, shipping_fee, shipping_fee / NULLIF(SUM(shipping_fee) OVER (PARTITION BY customer_id), 0) AS share FROM orders;` Asha's orders 101 and 103 get 1.0 and 0.0 (fees 5 and 0), Ben's 102 and 106 get 0.5 each, and single-order customers get 1.0. `NULLIF` avoids dividing by zero for a customer whose fees are all 0. In SQLite, a `numeric` column holding 5.00 is stored as the integer 5, so integer division gives 0 for Ben; write `shipping_fee * 1.0 / ...` there.

## Recap

- A subquery is a query used as a value, a list or a table; a correlated one refers to the outer row.
- `NOT IN` with a `NULL` in the list is never true; use `NOT EXISTS` for anti-joins.
- CTEs name each step of a query; state each step's grain to avoid fan-out.
- PostgreSQL 12 and later inline simple CTEs; `MATERIALIZED` and `NOT MATERIALIZED` override.
- Window functions add per-row results computed over a partition without collapsing rows.
- `ROW_NUMBER`, `RANK` and `DENSE_RANK` differ only on ties; filter them in an outer query.
- With `ORDER BY` and no frame, running totals include tied peers; use a `ROWS` frame and a unique order.
- Recursive CTEs walk hierarchies and generate series; guard against cycles.

## Further reading

- [PostgreSQL: WITH Queries](https://www.postgresql.org/docs/current/queries-with.html): CTEs, recursion, cycle detection and materialisation.
- [PostgreSQL: Window Functions tutorial](https://www.postgresql.org/docs/current/tutorial-window.html): partitions, ordering and frames with short examples.
- [PostgreSQL: Subquery Expressions](https://www.postgresql.org/docs/current/functions-subquery.html): the exact `NULL` rules for `IN`, `NOT IN` and `EXISTS`.
- [SQLite: Window Functions](https://www.sqlite.org/windowfunctions.html): SQLite's support and its frame defaults, which match the standard.
- [SQLite: The WITH Clause](https://www.sqlite.org/lang_with.html): recursive CTEs with worked examples, including tree walks.
- [CMU 15-445/645 Database Systems](https://15445.courses.cs.cmu.edu/): optional lectures on how engines execute subqueries and window functions.
