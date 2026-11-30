---
title: "Joins and aggregation"
slug: "03-joins-and-aggregation"
number: 3
module: "sql"
summary: "Inner and outer joins, GROUP BY, HAVING and the mistakes that double-count rows."
objectives:
  - "Choose the right join type, and put each condition in ON or WHERE on purpose"
  - "Aggregate with GROUP BY and HAVING, and handle NULL and empty groups"
  - "Spot and fix fan-out double counting"
prerequisites: ["02-relational-model-and-sql-basics"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Table Expressions (joins, GROUP BY, HAVING)"
    url: "https://www.postgresql.org/docs/current/queries-table-expressions.html"
  - title: "PostgreSQL documentation: Aggregate Functions"
    url: "https://www.postgresql.org/docs/current/functions-aggregate.html"
  - title: "SQLite: SELECT (join and aggregate processing)"
    url: "https://www.sqlite.org/lang_select.html"
  - title: "E. F. Codd, A Relational Model of Data for Large Shared Data Banks (CACM, 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "CMU 15-445/645 Database Systems (course page)"
    url: "https://15445.courses.cs.cmu.edu/"
---

## Why this matters

Finance asks the shop for two numbers: total shipping fees collected and total value of goods ordered. An analyst writes one query that joins `orders` to `order_items` and sums both:

```sql
SELECT SUM(o.shipping_fee)              AS shipping,
       SUM(oi.quantity * oi.unit_price) AS goods
FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.order_id;
```

| shipping | goods |
|---|---|
| 50.00 | 416.00 |

The goods figure is right. The shipping figure is wrong. The six orders charged 5 + 5 + 0 + 10 + 5 + 5 = **30.00** in shipping. The query reports 50.00, which overstates it by 67%.

There was no error and no warning. Orders 101, 104 and 106 each have two items, so the join produced two rows for each of them, and each of those rows carried the order's shipping fee. Summing counted those fees twice.

This is **fan-out double counting**, and it is one of the most common ways reports go wrong. To avoid it you need a clear picture of what a join produces, row by row, and what `GROUP BY` does with those rows. This lesson builds both. Queries use the PostgreSQL dialect, with notes where SQLite and MySQL differ.

## Mental model

Think of a query with joins and aggregates as two machines in a row.

The **join machine** makes pairs. For `A JOIN B ON condition`, picture every row of A placed next to every row of B, and keep only the pairs where the condition is true. Each kept pair becomes one wide row. An outer join also keeps rows that found no partner, filling the missing side with `NULL`.

The **grouping machine** sorts those wide rows into buckets by the `GROUP BY` columns, then folds each bucket into one row with aggregate functions such as `SUM` and `COUNT`.

```mermaid
flowchart LR
    A[orders rows] --> J["JOIN on a condition"]
    B[order_items rows] --> J
    J --> W["Wide rows: one per matching pair"]
    W --> F[WHERE filter]
    F --> G["GROUP BY: buckets"]
    G --> AG["Aggregate: one row per bucket"]
    AG --> H[HAVING filter]
```

Notice that aggregates run on the **wide rows**, not on the original tables. If the join turned one order into two rows, the aggregate sees that order twice. Every double-counting bug comes from forgetting this.

The real engine does not build the full cross product. It uses nested loops, hash joins or merge joins (lesson 13). But the answer is always the same as this simple picture, so the picture is what you reason with.

## Inner joins

### How rows combine

An **inner join** keeps only pairs that match. Here is each order next to its customer:

```sql
SELECT o.order_id, c.name, o.status
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
ORDER BY o.order_id;
```

`JOIN` on its own means `INNER JOIN`. `AS o` gives the table a short alias; you then prefix columns with it so the reader, and the database, know which table each column comes from.

```anim
{
  "type": "table",
  "title": "orders JOIN customers builds one row per match",
  "columns": ["order_id", "orders.customer_id", "customers.customer_id", "name"],
  "frames": [
    { "rows": [["101", "1", "", ""]], "caption": "Take order 101; its customer_id is 1." },
    { "rows": [["101", "1", "1", "Asha"]], "highlight": [[0, 2]], "caption": "Exactly one customer has id 1, so one joined row: Asha." },
    { "rows": [["101", "1", "1", "Asha"], ["102", "2", "2", "Ben"], ["103", "1", "1", "Asha"]], "highlightRows": [2], "caption": "Order 103 also matches Asha. A customer can appear many times." },
    { "rows": [["101", "1", "1", "Asha"], ["102", "2", "2", "Ben"], ["103", "1", "1", "Asha"], ["104", "3", "3", "Chen"], ["105", "4", "4", "Dina"], ["106", "2", "2", "Ben"]], "caption": "Six orders, six matches. Eli has no order, so Eli never appears." }
  ]
}
```

Notice two things. Asha and Ben each appear twice, once per order. And Eli is missing entirely, because an inner join drops rows with no match.

| order_id | name | status |
|---|---|---|
| 101 | Asha | shipped |
| 102 | Ben | shipped |
| 103 | Asha | pending |
| 104 | Chen | shipped |
| 105 | Dina | cancelled |
| 106 | Ben | shipped |

### Counting rows before you trust a join

Before you aggregate over a join, predict how many rows it returns. The rule comes from the keys:

- Joining a table to the **one** side of a relationship, along a foreign key, keeps the row count: each order has exactly one customer, so `orders JOIN customers` has 6 rows.
- Joining to the **many** side multiplies: each order has one or more items, so `orders JOIN order_items` has 9 rows, not 6.

Here is a three-table join that follows both kinds of arrow. It lists customer 1's order lines:

```sql
SELECT o.order_id, p.name, oi.quantity, oi.unit_price,
       oi.quantity * oi.unit_price AS line_total
FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.order_id
JOIN products AS p ON p.product_id = oi.product_id
WHERE o.customer_id = 1
ORDER BY o.order_id, p.name;
```

| order_id | name | quantity | unit_price | line_total |
|---|---|---|---|---|
| 101 | Kettle | 1 | 30.00 | 30.00 |
| 101 | Mug | 2 | 8.00 | 16.00 |
| 103 | Mug | 4 | 8.00 | 32.00 |

The **grain** of this result is "one row per order line". Always know the grain of a join's output. If you then sum a column that belongs to a coarser grain, such as an order's shipping fee, you will double count.

## Outer joins

### LEFT JOIN keeps unmatched rows

A **left outer join** (`LEFT JOIN`) keeps every row from the left table. Where there is no match on the right, the right-hand columns are `NULL`.

```sql
SELECT c.name, o.order_id
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
ORDER BY c.customer_id, o.order_id;
```

This returns 7 rows: Asha twice, Ben twice, Chen, Dina, and **Eli with a `NULL` order_id**.

That `NULL` gives you the **anti-join** pattern: "rows in A with no match in B".

```sql
-- customers who have never ordered: Eli
SELECT c.name
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.order_id IS NULL;
```

The same pattern on `products` and `order_items` finds the clock, the one product never sold. Lesson 4 shows `NOT EXISTS`, which says the same thing more directly.

### ON versus WHERE in an outer join

For an inner join, a condition in `ON` and the same condition in `WHERE` give the same answer. For an outer join they do not.

Goal: every customer, with their shipped orders if any.

```sql
-- Wrong: the WHERE removes the NULL rows the LEFT JOIN kept
SELECT c.name, o.order_id
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.customer_id
WHERE o.status = 'shipped';

-- Right: the condition is part of what counts as a match
SELECT c.name, o.order_id
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status = 'shipped';
```

| Query | Rows | Who is missing |
|---|---|---|
| Condition in `WHERE` | 4 (Asha 101, Ben 102, Ben 106, Chen 104) | Dina and Eli |
| Condition in `ON` | 6 (the 4 above plus Dina and Eli with `NULL`) | Nobody |

Why? In the first query, the join keeps Eli with `o.status = NULL`, then `WHERE` tests `NULL = 'shipped'`, which is unknown, and drops him. Dina's only order is cancelled, so she is dropped too. The `LEFT JOIN` has silently become an inner join. Rule: in a `LEFT JOIN`, conditions on the **right** table belong in `ON`; conditions on the **left** table belong in `WHERE`.

### The other join types

```mermaid
flowchart TD
    Q{"Which rows must survive?"} -->|"only matches"| I["INNER JOIN"]
    Q -->|"all left rows"| L["LEFT JOIN"]
    Q -->|"all right rows"| R["RIGHT JOIN: swap and use LEFT"]
    Q -->|"all rows from both"| F["FULL OUTER JOIN"]
    Q -->|"every pair"| X["CROSS JOIN"]
    Q -->|"left rows with no match"| AJ["Anti-join: LEFT JOIN ... IS NULL"]
```

Notice that the choice is about which unmatched rows you need to keep, not about performance.

- **RIGHT JOIN** is a `LEFT JOIN` with the tables swapped. Most teams write only `LEFT JOIN` so queries read the same way.
- **FULL OUTER JOIN** keeps unmatched rows from both sides. It is useful for reconciling two lists, such as orders against payments. PostgreSQL supports it. SQLite added `RIGHT` and `FULL` joins in version 3.39; older versions raise an error. MySQL has no `FULL OUTER JOIN`; you combine a `LEFT JOIN` and a `RIGHT JOIN` with `UNION`.
- **CROSS JOIN** returns every pair: 5 customers × 5 products = 25 rows. It is occasionally useful (a calendar of every day for every product), and usually a bug when it happens by accident.
- **Self-join.** A table joined to itself under two aliases. `customers AS c JOIN customers AS r ON r.customer_id = c.referred_by` pairs each customer with their referrer: Ben with Asha, Chen with Ben, Dina with Asha.

## Grouping and aggregates

### Buckets and folds

`GROUP BY` puts rows with equal values of the grouping columns into one bucket, and the `SELECT` list then has one row per bucket. Every column in `SELECT` must either be a grouping column or be inside an aggregate.

```sql
SELECT status,
       COUNT(*)          AS orders,
       SUM(shipping_fee) AS shipping
FROM orders
GROUP BY status
ORDER BY status;
```

```anim
{
  "type": "array",
  "title": "GROUP BY status puts orders into buckets",
  "frames": [
    { "values": ["101 shipped", "102 shipped", "103 pending", "104 shipped", "105 cancelled", "106 shipped"], "caption": "Six orders arrive from FROM, in no particular order." },
    { "values": ["101 shipped", "102 shipped", "104 shipped", "106 shipped", "103 pending", "105 cancelled"], "highlight": [0, 1, 2, 3], "caption": "Rows with status shipped go into one bucket: four orders." },
    { "values": ["101 shipped", "102 shipped", "104 shipped", "106 shipped", "103 pending", "105 cancelled"], "highlight": [4], "pointers": { "pending": 4, "cancelled": 5 }, "caption": "Pending and cancelled each get a bucket of one." },
    { "values": ["shipped: 4, 25.00", "pending: 1, 0.00", "cancelled: 1, 5.00"], "done": [0, 1, 2], "caption": "Each bucket folds to one row: COUNT and SUM of shipping." }
  ]
}
```

Notice that the output has one row per bucket, and the individual order IDs are gone. If you need them, they must be grouped or aggregated too.

| status | orders | shipping |
|---|---|---|
| cancelled | 1 | 5.00 |
| pending | 1 | 0.00 |
| shipped | 4 | 25.00 |

### The aggregate functions and NULL

| Function | Counts or uses | NULL inputs | On zero rows |
|---|---|---|---|
| `COUNT(*)` | Every row | Counted | 0 |
| `COUNT(col)` | Rows where `col` is not `NULL` | Skipped | 0 |
| `COUNT(DISTINCT col)` | Distinct non-`NULL` values | Skipped | 0 |
| `SUM(col)`, `AVG(col)` | Non-`NULL` values | Skipped | `NULL` |
| `MIN(col)`, `MAX(col)` | Non-`NULL` values | Skipped | `NULL` |

Two rows of that table cause most aggregate bugs:

- **`COUNT(*)` after a `LEFT JOIN` counts the unmatched row.** Grouping customers left-joined to orders, `COUNT(*)` gives Eli 1, because his row with `NULL` order columns is still a row. `COUNT(o.order_id)` gives Eli 0, which is what you meant.
- **`SUM` of nothing is `NULL`, not 0.** A customer with no orders has a `NULL` total. Wrap it: `COALESCE(SUM(...), 0)`.

For counts with a condition, PostgreSQL has the `FILTER` clause: `COUNT(*) FILTER (WHERE status = 'shipped')`. SQLite supports `FILTER` from version 3.30, and MySQL does not. The portable form is `SUM(CASE WHEN status = 'shipped' THEN 1 ELSE 0 END)`.

### The GROUP BY rule across products

PostgreSQL enforces the rule strictly, with one exception: if you group by a table's primary key, you may select that table's other columns, because they depend on the key. `GROUP BY c.customer_id` lets you select `c.name` and `c.city`. Grouping by `c.name` alone and selecting `c.city` fails with `column "c.city" must appear in the GROUP BY clause or be used in an aggregate function`.

MySQL enforces a similar rule when the `ONLY_FULL_GROUP_BY` SQL mode is on, which is the default from MySQL 5.7.5. SQLite does not enforce it: a "bare" column takes its value from some row in the group. That hides bugs, so write SQLite queries as if the PostgreSQL rule applied.

### HAVING filters groups

`WHERE` filters rows **before** grouping. `HAVING` filters groups **after** aggregating, so it can test an aggregate:

```sql
SELECT p.category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM products AS p
JOIN order_items AS oi ON oi.product_id = p.product_id
JOIN orders AS o ON o.order_id = oi.order_id
WHERE o.status <> 'cancelled'
GROUP BY p.category
HAVING SUM(oi.quantity * oi.unit_price) > 150;
```

This returns `home` with 210.00 and drops `kitchen` with 116.00. Put a condition in `WHERE` whenever it does not need an aggregate. It removes rows earlier, so less data is grouped, and the intent is clearer.

## Fan-out double counting

Back to the opening bug. The fix starts with grain. `orders` has one row per order. `order_items` has one row per order line. Joining them gives one row per order line, so any order-level column, such as `shipping_fee`, is repeated once per line.

```mermaid
flowchart LR
    O["order 101, fee 5.00"] --> R1["row: 101, Kettle, fee 5.00"]
    O --> R2["row: 101, Mug, fee 5.00"]
    R1 --> S["SUM(fee) = 10.00"]
    R2 --> S
```

Notice that the fee is copied onto every line of the order. The join is doing exactly what it should; the mistake is summing a value at the wrong grain.

```anim
{
  "type": "bars",
  "title": "Shipping per customer: true value versus after joining items",
  "unit": "currency units",
  "max": 25,
  "frames": [
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Ben true", "value": 10 }, { "label": "Chen true", "value": 10 }], "caption": "From orders alone, non-cancelled shipping is 5, 10 and 10." },
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Asha joined", "value": 10 }, { "label": "Ben true", "value": 10 }, { "label": "Chen true", "value": 10 }], "highlight": ["Asha joined"], "caption": "Order 101 has two items, so its 5.00 fee is counted twice: 10." },
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Asha joined", "value": 10 }, { "label": "Ben true", "value": 10 }, { "label": "Ben joined", "value": 15 }, { "label": "Chen true", "value": 10 }], "highlight": ["Ben joined"], "caption": "Order 106 has two items, so Ben's total grows from 10 to 15." },
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Asha joined", "value": 10 }, { "label": "Ben true", "value": 10 }, { "label": "Ben joined", "value": 15 }, { "label": "Chen true", "value": 10 }, { "label": "Chen joined", "value": 20 }], "highlight": ["Chen joined"], "caption": "Order 104 has two items, so Chen's 10.00 doubles to 20." }
  ]
}
```

Notice that the error is not a fixed percentage. It depends on how many items each order has, so it cannot be corrected afterwards with a factor.

### Three fixes, and one that only looks like a fix

1. **Aggregate before you join.** Reduce the many side to the grain you need first, then join. Each order's items become one row with a goods total, so the join is one-to-one:

   ```sql
   SELECT SUM(o.shipping_fee) AS shipping, SUM(t.goods) AS goods
   FROM orders AS o
   JOIN (
     SELECT order_id, SUM(quantity * unit_price) AS goods
     FROM order_items
     GROUP BY order_id
   ) AS t ON t.order_id = o.order_id;
   ```

   This returns 30.00 and 416.00, both correct.

2. **Aggregate each measure at its own grain in separate queries**, then combine the results. This is often the clearest option for a report with many measures.

3. **For counts, `COUNT(DISTINCT key)`.** `COUNT(DISTINCT o.order_id)` over the joined rows correctly gives 6 orders, where `COUNT(*)` gives 9.

The fix that only looks right is **`SUM(DISTINCT o.shipping_fee)`**. It removes repeated *values*, not repeated *orders*. Five orders charged 5.00, so the distinct values are 0, 5 and 10, and the sum is 15.00. Never use `DISTINCT` inside `SUM` to undo a fan-out.

## Worked example

The owner wants a customer report: for every customer, including those with no orders, show the number of non-cancelled orders, the goods value and the shipping collected.

**Step 1: decide the grain.** One row per customer. Measures come from two different grains: goods from order lines, shipping from orders.

**Step 2: try the obvious query and check it.**

```sql
SELECT c.name,
       COUNT(DISTINCT o.order_id)       AS orders,
       SUM(oi.quantity * oi.unit_price) AS goods,
       SUM(o.shipping_fee)              AS shipping
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id AND o.status <> 'cancelled'
LEFT JOIN order_items AS oi ON oi.order_id = o.order_id
GROUP BY c.customer_id, c.name
ORDER BY c.customer_id;
```

| name | orders | goods | shipping |
|---|---|---|---|
| Asha | 2 | 78.00 | 10.00 |
| Ben | 2 | 120.00 | 15.00 |
| Chen | 1 | 128.00 | 20.00 |
| Dina | 0 | NULL | NULL |
| Eli | 0 | NULL | NULL |

Check against the source. Asha's orders 101 and 103 charged 5.00 and 0.00 shipping: 5.00, not 10.00. The shipping column has fanned out. The `NULL`s for Dina and Eli also need fixing. The order count and goods are right, because they are at the order-line grain or deduplicated by key.

**Step 3: pre-aggregate the items to order grain.** Use a derived table (a subquery in `FROM`) that returns one row per non-cancelled order with its goods total. Lesson 4 rewrites this more readably as a CTE.

```sql
SELECT c.name,
       COUNT(lo.order_id)              AS orders,
       COALESCE(SUM(lo.goods), 0)        AS goods,
       COALESCE(SUM(lo.shipping_fee), 0) AS shipping
FROM customers AS c
LEFT JOIN (
  SELECT o.order_id, o.customer_id, o.shipping_fee, g.goods
  FROM orders AS o
  JOIN (
    SELECT order_id, SUM(quantity * unit_price) AS goods
    FROM order_items
    GROUP BY order_id
  ) AS g ON g.order_id = o.order_id
  WHERE o.status <> 'cancelled'
) AS lo ON lo.customer_id = c.customer_id
GROUP BY c.customer_id, c.name
ORDER BY goods DESC, c.name;
```

**Step 4: check the grain of each join.** The inner join of orders to `g` is one-to-one (one goods row per order). The left join of customers to `lo` is one-to-many at order grain, which is exactly the grain of `shipping_fee`. Nothing fans out.

**Result.**

| name | orders | goods | shipping |
|---|---|---|---|
| Chen | 1 | 128.00 | 10.00 |
| Ben | 2 | 120.00 | 10.00 |
| Asha | 2 | 78.00 | 5.00 |
| Dina | 0 | 0 | 0 |
| Eli | 0 | 0 | 0 |

**Step 5: reconcile totals.** Goods: 128 + 120 + 78 = 326.00, which matches the 416.00 total of all lines minus cancelled order 105's 90.00. Shipping: 10 + 10 + 5 = 25.00, which matches the shipped and pending orders' fees. A report that reconciles to a simple single-table total is far more likely to be right.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One big join, then aggregate | Short query | Fans out any measure from a coarser grain | All measures are at the finest grain in the join |
| Pre-aggregate, then join | Correct at every grain | Longer query; more subqueries | Measures come from tables at different grains |
| `COUNT(DISTINCT key)` | Correct counts across a fan-out | Extra sort or hash; does not fix sums | You only need counts of the coarser entity |
| `LEFT JOIN` | Keeps entities with no match | `NULL`s in measures; easy to undo with `WHERE` | Every left row must appear, such as all customers |
| `INNER JOIN` | Simple; no `NULL` padding | Silently drops unmatched rows | Every row must have a match, or you want only matches |

Failure modes:

- **Silent fan-out.** Sums inflate with no error. Defend by stating the grain, predicting row counts and reconciling totals against a single-table query.
- **Accidental inner join.** A `WHERE` condition on the right table of a `LEFT JOIN` removes the unmatched rows. Move it into `ON`.
- **Accidental cross join.** A missing or wrong join condition multiplies rows: 10,000 orders × 50,000 items is 500,000,000 rows. Check `EXPLAIN` or the row count when a query is unexpectedly slow.
- **Bare columns in SQLite.** A non-grouped column returns an arbitrary row's value and passes tests by luck.

## Common mistakes

- **Summing a parent column after joining a child table:** fees, budgets or targets get multiplied by the number of children. Aggregate the child to the parent's grain first.
- **Using `SUM(DISTINCT ...)` to undo a fan-out:** it removes equal values, not repeated rows, so two orders with the same fee lose one. Pre-aggregate instead.
- **`COUNT(*)` after a `LEFT JOIN`:** unmatched rows count as 1. Count a column from the right table, such as `COUNT(o.order_id)`.
- **Filtering the right table of a `LEFT JOIN` in `WHERE`:** the outer join becomes an inner join. Put that condition in `ON`.
- **Using `HAVING` for row conditions:** it works, but it filters after grouping. Put non-aggregate conditions in `WHERE`.
- **Reporting `NULL` as a total:** `SUM` over no rows is `NULL`. Use `COALESCE(SUM(x), 0)` when zero is the right answer.

## In an interview

Interviewers ask for "top customers by revenue", "customers with no orders" or "monthly totals", then look for three things: the right join type, correct handling of customers with zero rows, and awareness of fan-out.

A strong answer states the grain of the result before writing SQL, picks `LEFT JOIN` when entities with no activity must appear, keeps right-table conditions in `ON`, pre-aggregates child tables before joining when measures come from different grains, and checks the result against a simple total.

Likely follow-ups:

- **"What is the difference between WHERE and HAVING?"** `WHERE` filters rows before grouping and cannot use aggregates. `HAVING` filters groups after aggregation.
- **"Your revenue report is too high. What do you check first?"** Whether a join to a one-to-many table repeated a parent-level value. Compare the joined row count with the parent table's row count.
- **"How do you find customers with no orders?"** `LEFT JOIN orders ... WHERE o.order_id IS NULL`, or `NOT EXISTS` (lesson 4). Avoid `NOT IN` when the subquery column can be `NULL`.

## Practice

1. Write a query that lists every product with the number of units sold in non-cancelled orders, including products never sold (show 0). What does it return for the clock and the lamp?

> [!TIP]
> **Answer:** `SELECT p.name, COALESCE(SUM(oi.quantity), 0) AS units FROM products AS p LEFT JOIN (order_items AS oi JOIN orders AS o ON o.order_id = oi.order_id AND o.status <> 'cancelled') ON oi.product_id = p.product_id GROUP BY p.product_id, p.name ORDER BY p.product_id;` The clock has no rows, so it shows 0. The lamp sold 1 in order 102 and 1 in order 106, so 2; order 105's 2 lamps are cancelled. The parentheses make the cancelled filter part of the outer join's match, so the clock is not dropped.

2. A query joins `customers` to `orders` to `order_items` and returns `COUNT(*)` per customer. For Ben it says 3. How many orders does Ben have, and what should the query use?

> [!TIP]
> **Answer:** Ben has 2 orders (102 with one item and 106 with two). `COUNT(*)` counts order lines: 1 + 2 = 3. Use `COUNT(DISTINCT o.order_id)`.

3. Why does `SUM(DISTINCT o.shipping_fee)` over `orders JOIN order_items` return 15.00 instead of 30.00?

> [!TIP]
> **Answer:** `DISTINCT` keeps one copy of each distinct fee value. The fees are 5, 5, 0, 10, 5, 5, so the distinct values are 0, 5 and 10, summing to 15. It removes legitimate repeats from different orders as well as the fan-out copies.

## Recap

- A join pairs rows that match a condition; know the **grain** of its output before you aggregate.
- Joining to the many side of a relationship multiplies rows; parent-level measures then double count.
- `LEFT JOIN` keeps unmatched left rows; right-table conditions belong in `ON`, not `WHERE`.
- `GROUP BY` makes one row per bucket; every selected column is grouped or aggregated.
- `COUNT(*)` counts rows, `COUNT(col)` skips `NULL`; `SUM` of no rows is `NULL`.
- `WHERE` filters rows before grouping, `HAVING` filters groups after.
- Fix fan-out by pre-aggregating to the right grain, or `COUNT(DISTINCT key)` for counts, never `SUM(DISTINCT)`.
- Reconcile report totals with a simple single-table query.

## Further reading

- [PostgreSQL: Table Expressions](https://www.postgresql.org/docs/current/queries-table-expressions.html): joins, `GROUP BY` and `HAVING` defined precisely, with examples.
- [PostgreSQL: Aggregate Functions](https://www.postgresql.org/docs/current/functions-aggregate.html): every aggregate, its `NULL` handling and the `FILTER` clause.
- [SQLite: SELECT](https://www.sqlite.org/lang_select.html): SQLite's join types and its rules for bare columns in aggregate queries.
- [Codd, A Relational Model of Data for Large Shared Data Banks (1970)](https://dl.acm.org/doi/10.1145/362384.362685): the join and projection operators that SQL joins grew from.
- [CMU 15-445/645 Database Systems](https://15445.courses.cs.cmu.edu/): optional lectures on how join algorithms and aggregation run inside an engine.
