---
title: "SQL joins with SQLite"
slug: "01-sql-joins-with-sqlite"
number: 1
afterLesson: "03-joins-and-aggregation"
summary: "Load a small shop dataset into SQLite and answer questions with joins and aggregates, including a double-counting trap."
estimatedMinutes: 30
status: "review"
---

## Goal

Joins are where most wrong reports come from. The query runs, returns plausible numbers and nobody notices that a total is twice what it should be. In this lab you load a small shop database into SQLite and answer four questions with joins and aggregates. Then you break three of them on purpose:

- an aggregate that double counts because two one-to-many joins multiply rows (fan-out);
- a `LEFT JOIN` that silently turns into an inner join because of a `WHERE` filter;
- `COUNT(*)` that counts a customer with no orders as one order.

It follows [Joins and aggregation](../../lessons/03-joins-and-aggregation/index.md).

```mermaid
flowchart LR
    C["customers"] -->|"1 to many"| O["orders"]
    O -->|"1 to many"| I["order_items"]
    P["products"] -->|"1 to many"| I
    O -->|"1 to many"| Y["payments"]
```

Every arrow is one-to-many. Joining along one arrow is safe for sums on the "many" side. Joining along two arrows that leave the same table (`orders` to both `order_items` and `payments`) multiplies rows, and that is the trap in step 4.

## Setup

You need Python 3.10 or newer. SQLite ships with Python through the `sqlite3` module, so there is nothing to install.

```bash
cd courses/databases/labs/01-sql-joins-with-sqlite
python3 joins.py --help
python3 joins.py --counts
```

`--counts` prints the size of each table:

```text
customers      8 rows
products       6 rows
orders        14 rows
order_items   28 rows
payments      18 rows
```

The data is generated with a fixed seed (`--seed 42`), so your output matches the output below. Money is stored as integer cents and printed as dollars. Every paid order is paid in full, in one or two instalments. That is why there are 18 payments for 14 orders: some orders are cancelled and have no payment, and some have two.

The script prints each SQL statement above its result. Open `joins.py` next to the terminal and read the queries as you go.

## Steps

1. **Inner join.** Attach a customer name to each order.

   ```bash
   python3 joins.py --step 1
   ```

   Expected output (real run, SQL echo omitted):

   ```text
   order_id  name   status     ordered_on
   --------  -----  ---------  ----------
          1  Farah  cancelled  2025-03-24
          2  Asha   paid       2025-03-18
          3  Asha   paid       2025-03-17
          4  Ben    paid       2025-03-09
          5  Chen   paid       2025-03-25
          6  Chen   paid       2025-03-26
   (6 rows)
   ```

   Each order has exactly one customer, so the inner join returns exactly one row per order. A join along a many-to-one key never changes the row count of the many side.

2. **Left join.** Count orders per customer, including customers who never ordered.

   ```bash
   python3 joins.py --step 2
   ```

   ```text
   name   orders
   -----  ------
   Chen        4
   Dara        4
   Farah       3
   Asha        2
   Ben         1
   Eli         0
   Gus         0
   Hana        0
   (8 rows)
   ```

   All 8 customers appear. For Eli, Gus and Hana the left join produces one row with `NULL` in every `orders` column, and `COUNT(o.id)` skips `NULL`, so it returns 0. An inner join would return only 5 rows.

3. **Aggregate over three tables.** Revenue per product category for paid orders, keeping only categories above $100.

   ```bash
   python3 joins.py --step 3
   ```

   ```text
   category  orders  units  revenue
   --------  ------  -----  -------
   home           4      9   410.00
   kitchen        9     24   328.00
   (2 rows)
   ```

   `WHERE` filters rows before grouping (only paid orders). `HAVING` filters groups after grouping: `office` exists but earns less than $100, so it is dropped. The `orders` column uses `COUNT(DISTINCT o.id)`. Without `DISTINCT` it would count order lines, because an order with two kitchen products appears twice in the joined rows.

4. **Two sums from two child tables.** Item totals and payment totals per customer should match, because every paid order is paid in full.

   ```bash
   python3 joins.py --step 4
   ```

   ```text
   name   item_total  paid_total
   -----  ----------  ----------
   Asha       114.00      114.00
   Ben         24.00       24.00
   Chen       404.00      404.00
   Dara       263.00      263.00
   Farah       32.00       32.00
   (5 rows)

   items_grand  paid_grand
   -----------  ----------
        837.00      837.00
   (1 row)
   ```

   The query aggregates each child table to one row per order first (the `items` and `paid` CTEs), and only then joins. Each join is now one-to-one on `order_id`, so nothing multiplies. The check query computes both grand totals straight from the base tables: $837.00 each, the same as the per-customer column sums.

## Break it

1. **Fan-out double counting.** Join `order_items` and `payments` to `orders` in the same `FROM` and sum both.

   ```bash
   python3 joins.py --break fanout
   ```

   ```text
   name   item_total  paid_total
   -----  ----------  ----------
   Asha       120.00      330.00
   Ben         24.00       24.00
   Chen       784.00    1,102.00
   Dara       343.00      629.00
   Farah       40.00       32.00

   Customers whose totals are inflated by the fan-out:
     name    items wrong  items right   paid wrong   paid right
     Asha         120.00       114.00       330.00       114.00
     Chen         784.00       404.00     1,102.00       404.00
     Dara         343.00       263.00       629.00       263.00
     Farah         40.00        32.00        32.00        32.00
   ```

   An order with 3 items and 2 payments produces 3 × 2 = 6 joined rows. Each item is summed twice and each payment three times. Look at Farah: her item total is inflated but her payment total is right. One of her orders has one item and two payments, so only the item is repeated. The numbers look plausible, which is what makes this bug dangerous. Ben is right only by luck: his one order has one payment.

2. **A `WHERE` filter that undoes the left join.** Count paid orders per customer, filtering in `WHERE`.

   ```bash
   python3 joins.py --break left-where
   ```

   ```text
   name   paid_orders
   -----  -----------
   Asha             2
   Ben              1
   Chen             4
   Dara             3
   Farah            2
   (5 rows)
   ```

   Eli, Gus and Hana are gone. Their padded row has `o.status = NULL`, and `NULL = 'paid'` is not true, so `WHERE` drops it. The script then runs the fix: move the condition into `ON ... AND o.status = 'paid'`. The condition then decides which orders match, not which customers survive, and all 8 rows come back with zeros.

3. **`COUNT(*)` versus `COUNT(column)`.**

   ```bash
   python3 joins.py --break count-star
   ```

   ```text
   name  count_star  count_id
   ----  ----------  --------
   Eli            1         0
   Gus            1         0
   Hana           1         0
   Ben            1         1
   (4 rows)
   ```

   `COUNT(*)` counts rows, and the left join gives each customer without orders one padded row. `COUNT(o.id)` counts non-`NULL` values. Eli and Ben now look the same under `COUNT(*)`, but only Ben ordered anything.

## Questions

1. In step 3, what would `COUNT(o.id)` (without `DISTINCT`) return for `kitchen`, and why?
2. In the fan-out experiment, Chen's item total is inflated from $404 to $784. What does that tell you about how many payments his orders have?
3. Rewrite the fan-out query with correlated subqueries in `SELECT` instead of CTEs. Is it still correct? When would it be slow?
4. Add a third child table, `refunds`, with zero or one row per order. Does adding it to the fixed query with an inner join change the result? With a left join?
5. Try `python3 joins.py --seed 7`. Which steps change their numbers and which conclusions stay the same?

## Solution notes

1. It returns 11 instead of 9. It counts joined rows, which is one per order line in that category, and two paid orders contain both a kettle and a mug. `COUNT(DISTINCT ...)` is the fix for counts. There is no general `DISTINCT` fix for sums, because two different items can have the same amount.
2. Item totals are multiplied by the number of payments per order. $784 is more than $404 but less than $808, so some of Chen's orders have two payments and some have one.
3. `SELECT c.name, (SELECT SUM(...) FROM order_items ... WHERE o.customer_id = c.id), ...` is correct, because each subquery sums one table on its own. It can be slow on large tables: it runs once per customer unless the planner decorrelates it, and it needs indexes on the join keys.
4. With an inner join, orders without a refund disappear and both totals drop. With a left join and one row at most per order, the totals stay correct, because one-to-zero-or-one does not multiply rows. As soon as a second refund per order is possible, you are back to fan-out, so aggregate `refunds` per order first, like the other two.
5. Row counts, names and totals change. The patterns do not: the fixed query matches the grand totals, the fan-out query inflates customers with multi-item or multi-payment orders, and `WHERE` on the right-hand table still drops customers without matches.

The habit to take away: before you `SUM` across a join, ask "how many rows does one parent produce here?" If the answer is "it depends on two child tables", aggregate each child first.
