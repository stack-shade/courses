---
title: "Subqueries, CTEs and window functions"
subtitle: "Module 1: SQL foundations"
---

<!-- layout: title -->
# Subqueries, CTEs and window functions
Structure big queries, rank rows and walk trees.

???
In this lesson we learn to break a long query into named steps, to compute ranks and running totals without losing rows, and to walk hierarchies with recursive queries. Queries use PostgreSQL, with notes for SQLite and MySQL.

---

<!-- layout: numbers -->
# One query per customer is slow
- **50,000** customers on the dashboard
- **0.5 ms** per round trip (assumed)
- **25 s** in round trips alone
- **1 query** with a window function instead

???
Fetching each customer's latest order in a loop means one query per customer. At half a millisecond each, fifty thousand customers cost twenty-five seconds before any real work. A window function does the same job in a single query.

---

<!-- layout: diagram -->
# GROUP BY collapses, a window keeps rows
```mermaid
flowchart LR
    R["6 order rows"] --> G["GROUP BY customer"]
    G --> G2["4 rows"]
    R --> W["PARTITION BY customer"]
    W --> W2["6 rows, each ranked"]
```
A window adds a column; it does not fold rows.

???
GROUP BY turns each group into a single row and loses the details, like which order was the latest. A window function keeps every row and adds a value computed from its group. That is the core idea of this lesson.

---

<!-- layout: section -->
# Subqueries
A query where a value or table is expected.

???
We start with subqueries: scalar values, lists for IN and EXISTS, and derived tables. Then we look at the NULL trap that catches almost everyone.

---

<!-- layout: bullets -->
# Kinds of subquery
- **Scalar:** one value, e.g. the average price
- **IN / EXISTS:** a list, or "any rows?"
- **Derived table:** a whole table in `FROM`
- **Correlated:** refers to the outer row
- Scalar returning 2 rows: **run-time error**

???
A scalar subquery must return at most one row, or PostgreSQL raises an error. A correlated subquery logically runs once per outer row. Planners often rewrite it as a join, but check the plan on big tables.

---

<!-- layout: code -->
# The NOT IN trap
```sql
-- who has referred nobody?
SELECT name FROM customers
WHERE customer_id NOT IN
  (SELECT referred_by FROM customers);
-- 0 rows: the list contains NULL

SELECT name FROM customers AS c
WHERE NOT EXISTS (SELECT 1 FROM customers AS r
                  WHERE r.referred_by = c.customer_id);
-- Chen, Dina, Eli
```

???
NOT IN means not equal to every item in the list. Not equal to NULL is unknown, so no row can ever pass. NOT EXISTS only asks whether a matching row exists, so it gives the right three customers.

---

<!-- layout: section -->
# CTEs
Name each step.

???
Common table expressions, the WITH clause, let you write a long query as a short pipeline of named steps. Each step becomes a small table you can read and test on its own.

---

<!-- layout: diagram -->
# A query as a pipeline
```mermaid
flowchart LR
    OI[order_items] --> G["order_goods"]
    G --> S["customer_spend"]
    O[orders] --> S
    S --> F["above average"]
```
Each step has one clear grain.

???
Order goods is one row per order, customer spend is one row per customer, and the final step compares each customer with the average. Because customer spend is named, it can be used twice. Stating each step's grain is the best defence against fan-out.

---

<!-- layout: bullets -->
# Do CTEs change the plan?
- PostgreSQL before 12: always **materialised**
- From 12: simple CTEs are **inlined**
- Override with `MATERIALIZED` / `NOT MATERIALIZED`
- SQLite 3.8.3+ and MySQL 8.0+ support `WITH`

???
A CTE is mainly for readability, but it can affect performance. Older PostgreSQL versions computed every CTE once and could not push filters into it. Current versions inline simple ones, and you can force either behaviour.

---

<!-- layout: section -->
# Window functions
Per-row answers over related rows.

???
Now the most useful tool in this lesson. A window function looks at a group of related rows for each row, and keeps every row.

---

<!-- layout: anim -->
# Latest order per customer

```anim
{
  "type": "table",
  "title": "ROW_NUMBER per customer, newest first",
  "columns": ["customer", "order", "date", "rn"],
  "frames": [
    { "rows": [["1", "101", "03-02", ""], ["1", "103", "03-05", ""], ["2", "102", "03-02", ""], ["2", "106", "03-10", ""], ["3", "104", "03-07", ""], ["4", "105", "03-09", ""]], "caption": "Four partitions, one per customer." },
    { "rows": [["1", "103", "03-05", "1"], ["1", "101", "03-02", "2"], ["2", "106", "03-10", "1"], ["2", "102", "03-02", "2"], ["3", "104", "03-07", "1"], ["4", "105", "03-09", "1"]], "highlightRows": [0, 2, 4, 5], "caption": "Numbering restarts in each partition, newest first." },
    { "rows": [["1", "103", "03-05", "1"], ["2", "106", "03-10", "1"], ["3", "104", "03-07", "1"], ["4", "105", "03-09", "1"]], "caption": "An outer WHERE rn = 1 keeps the latest." }
  ]
}
```

???
PARTITION BY customer splits the orders into four groups. Inside each group, rows are numbered newest first, and the numbering restarts for each customer. An outer query keeps rows numbered one. We need the outer query because window functions run after WHERE.

---

<!-- layout: compare -->
# ROW_NUMBER, RANK, DENSE_RANK
## On a tie
- `ROW_NUMBER`: 1, 2, 3
- `RANK`: 1, 1, 3
- `DENSE_RANK`: 1, 1, 2
## Use for
- Exactly N rows per group
- Keep everyone tied, sports style
- Top N distinct values

???
Orders one oh one and one oh two share a date. ROW_NUMBER gives them different numbers, arbitrarily unless you add a tiebreaker. RANK gives them both one and skips two. DENSE_RANK gives them both one and continues at two.

---

<!-- layout: code -->
# Totals, shares, running sums
```sql
SELECT day, revenue,
  100 * revenue / SUM(revenue) OVER ()  AS pct,
  SUM(revenue) OVER (ORDER BY day)      AS running,
  revenue - LAG(revenue) OVER (ORDER BY day)
                                        AS change
FROM filled;
```

???
An empty OVER puts the grand total on every row, so you can compute shares. Adding ORDER BY gives a running total. LAG reads the previous row. Beware: with ORDER BY and no frame, tied rows share one running value, so use a ROWS frame and a unique order when that matters.

---

<!-- layout: anim -->
# A recursive CTE, round by round

```anim
{
  "type": "table",
  "title": "Walking Asha's referral tree",
  "columns": ["round", "new rows", "depth"],
  "frames": [
    { "rows": [["anchor", "Asha", "0"]], "caption": "The anchor returns Asha." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"]], "highlightRows": [1], "caption": "Round 1: referred by Asha." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"], ["2", "Chen", "2"]], "highlightRows": [2], "caption": "Round 2: referred by Ben or Dina." },
    { "rows": [["anchor", "Asha", "0"], ["1", "Ben, Dina", "1"], ["2", "Chen", "2"], ["3", "none", "-"]], "caption": "Round 3 adds nothing, so it stops." }
  ]
}
```

???
The anchor query returns Asha. Each round joins customers to only the rows the previous round added. Round one finds Ben and Dina, round two finds Chen, and round three finds nobody, so recursion stops. On cyclic data, add a depth limit.

---

<!-- layout: numbers -->
# Worked example: daily revenue
- **9 days** generated by a recursive CTE
- **4 days** with sales after excluding order 105
- **326.00** final running total
- **1 query**, one round trip

???
We generate every day from the second to the tenth of March, left join the daily sums, and fill gaps with zero. Then a running total and LAG add the cumulative and day-over-day columns. The final total matches lesson three's non-cancelled goods total, which is a useful check.

---

<!-- layout: quiz -->
# Which query safely finds customers who referred nobody?
- `WHERE customer_id NOT IN (SELECT referred_by FROM customers)`
- `WHERE NOT EXISTS (SELECT 1 FROM customers r WHERE r.referred_by = c.customer_id)` (correct)
- `WHERE customer_id <> ALL (SELECT referred_by FROM customers)`
- `WHERE referred_by IS NULL`

???
The NOT IN and not-equal-ALL versions both fail when the list contains NULL. Referred by IS NULL finds people who were not referred, which is a different question. NOT EXISTS is the safe anti-join.

---

<!-- layout: recap -->
# Recap
- Use **NOT EXISTS**, not `NOT IN`, for anti-joins
- **CTEs** name steps; state each step's grain
- **Window functions** keep rows; filter them outside
- Add a **unique tiebreaker** to window ordering
- **Recursive CTEs** walk trees and fill gaps

???
That is the reading side of SQL complete. Next lesson we write data: inserts, updates, deletes and upserts, and the constraints that keep it correct.
