---
title: "The relational model and SQL basics"
subtitle: "Module 1: SQL foundations"
---

<!-- layout: title -->
# The relational model and SQL basics
Tables, keys, NULL and the SELECT statement.

???
In this lesson we learn what a relation and a key are, why NULL behaves strangely, and the order in which SQL evaluates a query. All queries use the PostgreSQL dialect, with notes where SQLite and MySQL differ.

---

<!-- layout: code -->
# Where did Chen go?
```sql
SELECT name, city FROM customers
WHERE city <> 'Pune';
-- Ben, Eli

SELECT name, city FROM customers
WHERE city = 'Pune';
-- Asha, Dina
```

???
The shop has five customers, but these two queries together return only four. Chen has no city recorded. By the end of this lesson you will know exactly why Chen is in neither answer.

---

<!-- layout: diagram -->
# A query is an assembly line
```mermaid
flowchart LR
    F[FROM] --> W[WHERE]
    W --> G["GROUP BY / HAVING"]
    G --> S[SELECT]
    S --> D[DISTINCT]
    D --> O[ORDER BY]
    O --> L[LIMIT]
```
You write SELECT first, but it runs late.

???
Rows enter from the tables in FROM, and each station filters or reshapes them. This is the logical order, which defines the answer. The physical plan can differ as long as the answer is the same.

---

<!-- layout: section -->
# Relations and keys
What a table really is.

???
First, the model underneath SQL, from Codd's 1970 paper. It explains why rows have no order and why keys matter.

---

<!-- layout: bullets -->
# A relation is a set of rows
- Every row has the same **typed columns**
- Rows have **no order** unless you sort
- Rows are found by **values**, not position
- A **primary key** identifies exactly one row
- A **foreign key** points at another table's key

???
Because a relation is a set, there is no first row and no third row. You identify rows by their key values. In the shop, orders dot customer ID is a foreign key that must match a real customer.

---

<!-- layout: diagram -->
# The shop's keys
```mermaid
flowchart LR
    O["orders.customer_id"] --> C["customers PK"]
    I["order_items.order_id"] --> OR["orders PK"]
    I2["order_items.product_id"] --> P["products PK"]
    R["customers.referred_by"] --> C
```
The database checks every arrow on every write.

???
Every foreign key arrow ends at a primary key. Order items has a two-column primary key, order ID plus product ID. Referred by is a foreign key from customers back to customers.

---

<!-- layout: section -->
# NULL
Not a value, a missing value.

???
Now the part that causes the most bugs in real SQL: NULL and three-valued logic. Watch what it does to a simple filter.

---

<!-- layout: bullets -->
# Three-valued logic
- `NULL = 'Pune'` is **unknown**
- `NULL = NULL` is **unknown**
- `WHERE` keeps only **true** rows
- Test with `IS NULL`, never `= NULL`
- `COALESCE(city, 'unknown')` fills a blank

???
Any ordinary comparison with NULL is unknown, not true or false. WHERE treats unknown like false, so the row is dropped silently. That is exactly what happened to Chen.

---

<!-- layout: anim -->
# WHERE city <> 'Pune', row by row

```anim
{
  "type": "table",
  "title": "WHERE city <> 'Pune' row by row",
  "columns": ["name", "city", "test", "kept?"],
  "frames": [
    { "rows": [["Asha", "Pune", "", ""], ["Ben", "Leeds", "", ""], ["Chen", "NULL", "", ""], ["Dina", "Pune", "", ""], ["Eli", "Leeds", "", ""]], "caption": "All 5 customers enter." },
    { "rows": [["Asha", "Pune", "false", "no"], ["Ben", "Leeds", "true", "yes"], ["Chen", "NULL", "unknown", "no"], ["Dina", "Pune", "", ""], ["Eli", "Leeds", "", ""]], "highlight": [[2, 2]], "caption": "Chen's test is unknown, so Chen is dropped." },
    { "rows": [["Asha", "Pune", "false", "no"], ["Ben", "Leeds", "true", "yes"], ["Chen", "NULL", "unknown", "no"], ["Dina", "Pune", "false", "no"], ["Eli", "Leeds", "true", "yes"]], "highlightRows": [1, 4], "caption": "Only Ben and Eli are true." }
  ]
}
```

???
All five customers enter from FROM. Asha is in Pune, so her test is false. Chen has no city, so the test is unknown, and WHERE drops the row. Only Ben and Eli pass. To keep Chen, add OR city IS NULL.

---

<!-- layout: compare -->
# NULL in sorting
## PostgreSQL
- NULL sorts **last** ascending
- First when descending
- `NULLS FIRST` / `NULLS LAST`
## SQLite and MySQL
- NULL sorts **first** ascending
- SQLite 3.30+ has `NULLS LAST`
- MySQL has no `NULLS` clause

???
NULL has to go somewhere in a sort, and products disagree. If the position matters to users, say it explicitly. In MySQL you can sort on an expression such as city IS NULL first.

---

<!-- layout: section -->
# Writing SELECT
Filter, compute, sort, page.

???
Now we write real queries against the shop. Along the way we meet the rules that catch people most often.

---

<!-- layout: code -->
# AND binds tighter than OR
```sql
SELECT order_id, status FROM orders
WHERE status <> 'cancelled'
  AND customer_id = 1 OR customer_id = 4;
-- 101, 103, and 105 (cancelled!)

-- fix
WHERE status <> 'cancelled'
  AND customer_id IN (1, 4)
```

???
SQL reads the first condition as the first two tests joined by AND, then OR customer four. So customer four's cancelled order slips in. Whenever you mix AND and OR, add parentheses or use IN.

---

<!-- layout: bullets -->
# Aliases and the logical order
- `WHERE price_with_tax > 50` fails in **PostgreSQL** and MySQL
- `WHERE` runs **before** `SELECT` makes the alias
- `ORDER BY price_with_tax` works: it runs **after**
- **SQLite** accepts the alias in `WHERE` as an extension

???
This is the logical order paying off. Repeat the expression in WHERE, or wrap the query in a subquery. Watch out for tests that pass on SQLite and fail on PostgreSQL.

---

<!-- layout: anim -->
# One query, step by step

```anim
{
  "type": "table",
  "title": "Non-cancelled orders with shipping, 2 to 7 March",
  "columns": ["order_id", "date", "status", "fee"],
  "frames": [
    { "rows": [["101", "03-02", "shipped", "5"], ["102", "03-02", "shipped", "5"], ["103", "03-05", "pending", "0"], ["104", "03-07", "shipped", "10"], ["105", "03-09", "cancelled", "5"], ["106", "03-10", "shipped", "5"]], "caption": "FROM: all 6 orders." },
    { "rows": [["101", "03-02", "shipped", "5"], ["102", "03-02", "shipped", "5"], ["104", "03-07", "shipped", "10"]], "caption": "WHERE keeps 3 rows." },
    { "rows": [["104", "03-07", "shipped", "10"], ["102", "03-02", "shipped", "5"], ["101", "03-02", "shipped", "5"]], "caption": "ORDER BY date DESC, order_id DESC." },
    { "rows": [["104", "03-07", "shipped", "10"], ["102", "03-02", "shipped", "5"]], "highlightRows": [0, 1], "caption": "LIMIT 2: page 1." }
  ]
}
```

???
All six orders enter. WHERE removes order 103 for having no fee, 105 for being cancelled and 106 for being after the seventh. The sort puts 104 first and uses order ID to break the tie on the second. LIMIT acts last, so page one really is the newest two.

---

<!-- layout: bullets -->
# Paging rules
- **Sort before you limit**, always
- Make the sort **unique**: add the primary key last
- `LIMIT 2 OFFSET 2` reads and discards 2 rows
- Use **half-open ranges** for timestamps

???
Without a unique sort, the same row can show up on two pages. OFFSET still reads the skipped rows, which gets slow on deep pages; lesson 14 fixes that. For timestamps, BETWEEN stops at midnight, so use greater-or-equal start and less-than next day.

---

<!-- layout: quiz -->
# How many rows does WHERE city = city return for the 5 customers?
- 5
- 4 (correct)
- 0
- 1

???
For four customers, city equals itself and the test is true. For Chen, NULL equals NULL is unknown, so the row is dropped. The answer is four.

---

<!-- layout: recap -->
# Recap
- Tables are **sets**: no order without `ORDER BY`
- **Primary keys** identify rows; **foreign keys** link tables
- `NULL` comparisons are **unknown**; use `IS NULL`
- Logical order: FROM, WHERE, ..., SELECT, ORDER BY, LIMIT
- Parenthesise `AND`/`OR`; page with a **unique sort**

???
That is the relational model and single-table SQL. Next lesson we join tables together and aggregate them, and meet the classic bug where a join quietly double counts.
