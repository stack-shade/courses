---
title: "Normalization and denormalization"
subtitle: "Module 2: Schema design"
---

<!-- layout: title -->
# Normalization and denormalization
Store each fact once, then copy it on purpose when a read needs it.

???
In this lesson we use functional dependencies to find redundancy and split a wide table into third normal form and BCNF. Then we flip it around and add copies deliberately, with a plan to keep them correct.

---

<!-- layout: numbers -->
# One customer, two cities
- **3 million** rows in a wide order table
- **660** rows carry Asha's city
- **410** rows changed by a careless update
- **0** constraints that noticed

???
Asha moved from Pune to Mumbai, and an update with the wrong filter changed only some of her rows. Now reports count her in two cities. Nothing failed and nothing warned. That is an update anomaly, and it comes from storing one fact in many rows.

---

<!-- layout: bullets -->
# Three anomalies from one design
- **Update:** change a fact in some copies, not all
- **Insert:** cannot add a product until someone orders it
- **Delete:** remove the last order, lose the product price
- All three come from one fact stored per row

???
The wide table has three related problems. You can update a fact inconsistently, you cannot store a fact without an unrelated row, and you lose facts when you delete unrelated rows. Normalization fixes all three by giving each fact its own row.

---

<!-- layout: section -->
# Functional dependencies
The grammar of the facts in a table.

???
Before we split anything we need a precise way to say which column determines which. That tool is the functional dependency.

---

<!-- layout: diagram -->
# Which arrows leave the key?
```mermaid
flowchart LR
    K["order_id, product_id"] --> Q["qty, unit_price"]
    O["order_id"] --> D["order_date, customer_id"]
    C["customer_id"] --> N["name, city"]
    P["product_id"] --> PN["product_name"]
```
Every arrow that does not start at the full key repeats a fact.

???
X determines Y means any two rows that agree on X agree on Y. Only quantity and unit price depend on the whole key. Order date depends on half the key, the customer's city depends on a non-key column, and the product name depends on the other half. Each of those arrows will become its own table.

---

<!-- layout: code -->
# Test a dependency against real data
```sql
-- customers that break customer_id -> customer_city
SELECT customer_id
FROM order_flat
GROUP BY customer_id
HAVING count(DISTINCT customer_city) > 1;
```

???
A dependency is a business rule, so data can never prove it. Data can disprove it, though. This query lists every customer with more than one city, and after Asha's half update it returns customer seven. It runs the same in PostgreSQL, SQLite and MySQL.

---

<!-- layout: bullets -->
# The normal forms in one line each
- **1NF:** one value per cell, no repeating groups
- **2NF:** nothing depends on part of a key
- **3NF:** nothing depends on a non-key column
- **BCNF:** every determinant is a superkey

???
Each form removes one kind of problem. First normal form removes lists in cells. Second removes partial dependencies on a composite key. Third removes transitive dependencies. BCNF removes the last loophole, where a non-key column determines part of a key.

---

<!-- layout: anim -->
# Splitting the wide table

```anim
{
  "type": "table",
  "title": "order_flat to 3NF",
  "columns": ["Table", "Key", "Form"],
  "frames": [
    { "rows": [["order_flat", "order_id, product_id", "1NF"]], "highlight": [[0, 2]], "caption": "One wide table in 1NF." },
    { "rows": [["order", "order_id", "2NF"], ["product", "product_id", "3NF"], ["order_line", "order_id, product_id", "3NF"]], "highlight": [[0, 0], [1, 0]], "caption": "Partial dependencies move order and product out." },
    { "rows": [["order", "order_id", "3NF"], ["customer", "customer_id", "3NF"], ["product", "product_id", "3NF"], ["order_line", "order_id, product_id", "3NF"]], "highlight": [[1, 0]], "caption": "The transitive dependency moves customer out." }
  ]
}
```

Each split follows exactly one arrow.

???
We start with the wide table. Product name depends only on product ID, and order date only on order ID, so those move into their own tables. The order table still carries the customer's name and city through customer ID, so customer gets its own table too. Now Asha's city lives in one row.

---

<!-- layout: statement -->
# A split is safe only if the join gives back the same rows
Share a column that is the key of one piece, and the decomposition is lossless.

???
This is Heath's theorem in practice. Every split we made shares a column that is the primary key of the new table. You can check it on real data with EXCEPT in both directions, and both queries should return zero rows.

---

<!-- layout: compare -->
# 3NF versus BCNF: the tutoring case
## Keep 3NF
- `tutoring (student, subject, tutor)`
- Key `(student, subject)` enforces one tutor per subject
- Tutor's subject repeated per student
## Split to BCNF
- `tutor (tutor, subject)`
- `student_tutor (student, tutor)`
- No redundancy, but the rule spans two tables

???
Each tutor teaches one subject, and each student has one tutor per subject. The single table is in third normal form but not BCNF, because tutor determines subject. Splitting removes the redundancy but loses the ability to enforce one tutor per subject with a key. That trade is why 3NF is the usual target.

---

<!-- layout: section -->
# Denormalization
Copy a fact on purpose, with a plan.

???
A normalized design makes writes safe. Sometimes a read becomes too expensive, and a deliberate copy is the right answer.

---

<!-- layout: bullets -->
# Is it really a copy?
- `event.tickets_sold` copies `count(ticket)`: **a copy**
- `order_line.unit_price` at sale time: **a different fact**
- Overwriting historical facts corrupts old orders
- Ask: same fact, or a fact at a different time?

???
Some columns look redundant but record history. The price a customer paid on the second of May is a fact about that sale. If you overwrite it from the product table, past orders change. Only true copies need a sync plan.

---

<!-- layout: diagram -->
# Five ways to keep a copy in sync
```mermaid
flowchart LR
    W["Write"] --> T1["Same transaction"]
    W --> T2["Trigger"]
    W --> T3["Async worker"]
    S["Schedule"] --> T4["Refresh view"]
    S --> T5["Reconcile"]
```
Write-time copies are fresh; scheduled copies lag by one interval.

???
You can update the copy in the same transaction, in a trigger, or asynchronously from an outbox or change stream. Or you rebuild it on a schedule, for example with a PostgreSQL materialized view. Whatever you choose, add a reconciliation job that recomputes the copy and reports drift.

---

<!-- layout: anim -->
# The sold counter, measured

```anim
{
  "type": "bars",
  "title": "Rows touched per second",
  "unit": "rows/s",
  "frames": [
    { "bars": [{ "label": "count(*) reads", "value": 100000000 }], "caption": "Counting on each view: about 100 million entries per second." },
    { "bars": [{ "label": "Cached reads", "value": 2000 }, { "label": "Trigger updates", "value": 200 }], "caption": "A stored counter reads one row per view, but a trigger writes 200 times per second." },
    { "bars": [{ "label": "Cached reads", "value": 2000 }, { "label": "Trigger updates", "value": 200 }, { "label": "Batched updates", "value": 0.5 }], "highlight": ["Batched updates"], "caption": "Batching every 2 s cuts hot-row writes to 0.5 per second." }
  ]
}
```

Numbers are illustrative.

???
Two thousand page views per second, each counting fifty thousand tickets, reads a hundred million index entries per second. A stored counter reads one row per view. But a trigger would update the same event row two hundred times per second during a launch, and those updates queue on one row lock. A worker that batches every two seconds writes once every two seconds instead.

---

<!-- layout: code -->
# A materialized view in PostgreSQL
```sql
CREATE MATERIALIZED VIEW customer_revenue AS
SELECT o.customer_id, sum(l.unit_price * l.qty) AS revenue
FROM "order" o JOIN order_line l USING (order_id)
GROUP BY o.customer_id;

CREATE UNIQUE INDEX ON customer_revenue (customer_id);
REFRESH MATERIALIZED VIEW CONCURRENTLY customer_revenue;
```

???
A materialized view stores the result of a query. Refreshing with CONCURRENTLY lets readers keep using the old data during the rebuild, and it requires a unique index on the view. Each refresh recomputes the whole query. SQLite and MySQL have no materialized views, so you use a summary table there.

---

<!-- layout: quiz -->
# A table with a single-column key cannot violate which form?
- 1NF
- 2NF (correct)
- 3NF
- BCNF

???
A partial dependency needs a composite key to be partial of. With a single-column key there is no part to depend on, so a 1NF table with that key is automatically in 2NF. It can still break 3NF through a transitive dependency.

---

<!-- layout: recap -->
# Recap
- Anomalies come from one fact stored in many rows
- Dependencies show where; split along one at a time
- 1NF, 2NF, 3NF, BCNF each remove one problem
- Keep splits **lossless**; BCNF may cost a constraint
- Denormalize for a measured query, with a **sync plan** and reconciliation

???
Normalize from dependencies, not from a checklist, and copy data only when a measured read needs it. Next lesson we choose column types and keys, including time zones, money and UUIDs.
