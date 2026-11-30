---
title: "Joins and aggregation"
subtitle: "Module 1: SQL foundations"
---

<!-- layout: title -->
# Joins and aggregation
Combine tables, summarise them, and do not double count.

???
In this lesson we join the shop's tables and aggregate them. We will choose join types, use GROUP BY and HAVING, and fix the classic bug where a join quietly inflates a sum.

---

<!-- layout: numbers -->
# A report that is 67% wrong
- **30.00** shipping actually charged on 6 orders
- **50.00** reported after joining order items
- **3 orders** with two items each counted twice
- **0** errors or warnings

???
Finance asked for total shipping. The analyst joined orders to order items to get goods revenue in the same query. Three orders have two lines each, so their fees were counted twice. Nothing warned anyone.

---

<!-- layout: diagram -->
# Two machines in a row
```mermaid
flowchart LR
    A[orders] --> J[JOIN]
    B[order_items] --> J
    J --> W["Wide rows"]
    W --> G["GROUP BY buckets"]
    G --> AG["One row per bucket"]
```
Aggregates see the joined rows, not the original tables.

???
The join makes one wide row per matching pair. The grouping machine sorts those rows into buckets and folds each bucket. If the join turned one order into two rows, the sum sees that order twice.

---

<!-- layout: anim -->
# An inner join builds rows

```anim
{
  "type": "table",
  "title": "orders JOIN customers",
  "columns": ["order_id", "customer_id", "name"],
  "frames": [
    { "rows": [["101", "1", "Asha"]], "caption": "Order 101 matches customer 1, Asha." },
    { "rows": [["101", "1", "Asha"], ["102", "2", "Ben"], ["103", "1", "Asha"]], "highlightRows": [2], "caption": "Order 103 matches Asha too." },
    { "rows": [["101", "1", "Asha"], ["102", "2", "Ben"], ["103", "1", "Asha"], ["104", "3", "Chen"], ["105", "4", "Dina"], ["106", "2", "Ben"]], "caption": "Six orders, six rows. Eli never appears." }
  ]
}
```

???
Each order looks up its one customer, so the row count stays at six. Asha and Ben appear twice because they have two orders each. Eli has no orders, and an inner join drops rows without a match.

---

<!-- layout: bullets -->
# Know the grain
- **Grain:** what one output row represents
- Join to the **one** side: row count stays
- Join to the **many** side: rows multiply
- `orders JOIN order_items`: **9 rows**, not 6

???
Before aggregating a join, say out loud what one row means. Orders joined to customers is one row per order. Orders joined to order items is one row per order line, so any order-level number is now repeated.

---

<!-- layout: section -->
# Outer joins
Keep the rows that found no partner.

???
Inner joins drop unmatched rows. Often you need them, for example every customer including those with no orders. Outer joins keep them.

---

<!-- layout: code -->
# Anti-join: customers with no orders
```sql
SELECT c.name
FROM customers AS c
LEFT JOIN orders AS o
  ON o.customer_id = c.customer_id
WHERE o.order_id IS NULL;
-- Eli
```

???
A left join keeps every customer. Where there is no matching order, the order columns are NULL. Filtering on that NULL leaves only customers without orders, which here is Eli.

---

<!-- layout: compare -->
# ON versus WHERE in a LEFT JOIN
## In WHERE
- `WHERE o.status = 'shipped'`
- Unmatched rows test **NULL**: dropped
- **4 rows**; Dina and Eli vanish
## In ON
- `ON ... AND o.status = 'shipped'`
- Unmatched rows kept with NULL
- **6 rows**; every customer appears

???
Put a right-table condition in WHERE and the NULL rows fail it, so the left join quietly becomes an inner join. Put it in ON and it only decides what counts as a match. Rule of thumb: right-table conditions go in ON.

---

<!-- layout: bullets -->
# The other joins
- **RIGHT JOIN:** a left join with tables swapped
- **FULL OUTER JOIN:** both sides kept; SQLite 3.39+, not MySQL
- **CROSS JOIN:** every pair, 5 × 5 = 25 rows
- **Self-join:** customers to their referrer

???
Most teams write only left joins so queries read one way. Full outer join is handy for reconciling two lists. A cross join by accident is a common source of huge, slow results.

---

<!-- layout: section -->
# Grouping
Buckets, then one row per bucket.

???
Now the second machine. GROUP BY sorts rows into buckets and aggregates fold each bucket into one row.

---

<!-- layout: anim -->
# GROUP BY status

```anim
{
  "type": "array",
  "title": "Orders into status buckets",
  "frames": [
    { "values": ["101 shipped", "102 shipped", "103 pending", "104 shipped", "105 cancelled", "106 shipped"], "caption": "Six orders arrive." },
    { "values": ["101 shipped", "102 shipped", "104 shipped", "106 shipped", "103 pending", "105 cancelled"], "highlight": [0, 1, 2, 3], "caption": "Four go into the shipped bucket." },
    { "values": ["shipped: 4, 25.00", "pending: 1, 0.00", "cancelled: 1, 5.00"], "done": [0, 1, 2], "caption": "Each bucket folds to COUNT and SUM." }
  ]
}
```

???
Six orders arrive. The four shipped orders go into one bucket, and pending and cancelled get one each. Each bucket folds to a single row with a count and a sum of shipping. Individual order IDs are gone from the output.

---

<!-- layout: bullets -->
# Aggregates and NULL
- `COUNT(*)` counts rows, even all-NULL ones
- `COUNT(col)` skips NULL: use it after LEFT JOIN
- `SUM` of zero rows is **NULL**: wrap in `COALESCE`
- `HAVING` filters groups; `WHERE` filters rows

???
After a left join, COUNT star gives Eli one, because his padded row still exists. COUNT of the order ID gives zero, which is what you meant. Also remember that a sum over nothing is NULL, not zero.

---

<!-- layout: section -->
# Fan-out
When a join multiplies a number.

???
Back to the opening bug. Here is a picture of how it happens, customer by customer.

---

<!-- layout: anim -->
# Shipping per customer, true versus joined

```anim
{
  "type": "bars",
  "title": "Shipping after joining order items",
  "unit": "currency units",
  "max": 25,
  "frames": [
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Ben true", "value": 10 }, { "label": "Chen true", "value": 10 }], "caption": "True non-cancelled shipping: 5, 10, 10." },
    { "bars": [{ "label": "Asha true", "value": 5 }, { "label": "Asha joined", "value": 10 }, { "label": "Ben true", "value": 10 }, { "label": "Ben joined", "value": 15 }, { "label": "Chen true", "value": 10 }, { "label": "Chen joined", "value": 20 }], "highlight": ["Asha joined", "Ben joined", "Chen joined"], "caption": "Each two-item order counts its fee twice." }
  ]
}
```

???
On the left of each pair is the true shipping from the orders table. After joining items, Asha's order 101 counts twice, so 5 becomes 10. Ben goes from 10 to 15 and Chen from 10 to 20. The error depends on item counts, so no fixed factor can correct it.

---

<!-- layout: code -->
# Fix: aggregate before you join
```sql
SELECT SUM(o.shipping_fee) AS shipping,
       SUM(t.goods)        AS goods
FROM orders AS o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS goods
      FROM order_items
      GROUP BY order_id) AS t
  ON t.order_id = o.order_id;
-- 30.00, 416.00
```

???
Reduce order items to one row per order first. Now the join is one to one, and both sums are correct. For counts, COUNT DISTINCT of the order ID also works. Never use SUM DISTINCT: it removes equal values from different orders and returns fifteen here.

---

<!-- layout: quiz -->
# Ben has orders with 1 and 2 items. What does COUNT(*) over customers, orders and items give him?
- 1
- 2
- 3 (correct)
- 4

???
The join produces one row per order line, so Ben has one plus two, three rows. COUNT star counts rows, not orders. Use COUNT DISTINCT of the order ID to get two.

---

<!-- layout: recap -->
# Recap
- State the **grain** before you aggregate a join
- Right-table conditions in a `LEFT JOIN` go in **ON**
- `COUNT(col)` after outer joins; `COALESCE` empty sums
- `WHERE` before grouping, `HAVING` after
- Fix fan-out by **pre-aggregating**, never `SUM(DISTINCT)`

???
That is joins and aggregation. Next lesson we make long queries readable with subqueries and CTEs, and meet window functions, which aggregate without collapsing rows.
