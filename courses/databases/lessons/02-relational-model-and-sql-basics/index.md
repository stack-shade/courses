---
title: "The relational model and SQL basics"
slug: "02-relational-model-and-sql-basics"
number: 2
module: "sql"
summary: "Tables, rows, keys, NULL and the SELECT statement from FROM to ORDER BY."
objectives:
  - "Explain relations, primary and foreign keys, and NULL"
  - "Write filtered, sorted and paginated SELECT queries"
  - "Explain the logical order in which a query is evaluated"
prerequisites: ["01-what-a-database-does"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: SELECT"
    url: "https://www.postgresql.org/docs/current/sql-select.html"
  - title: "PostgreSQL documentation: Comparison Functions and Operators"
    url: "https://www.postgresql.org/docs/current/functions-comparison.html"
  - title: "SQLite: SELECT"
    url: "https://www.sqlite.org/lang_select.html"
  - title: "SQLite: NULL Handling in SQLite Versus Other Database Engines"
    url: "https://www.sqlite.org/nulls.html"
  - title: "E. F. Codd, A Relational Model of Data for Large Shared Data Banks (CACM, 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "CMU 15-445/645 Database Systems (course page)"
    url: "https://15445.courses.cs.cmu.edu/"
---

## Why this matters

The shop has 5 customers. A marketing script needs everyone outside Pune, so it runs:

```sql
SELECT name, city FROM customers WHERE city <> 'Pune';
```

It returns 2 rows: Ben and Eli. The script also counts the Pune customers (2) and adds them up: 2 + 2 = 4. One customer is missing. Chen has no city recorded, and Chen appears in neither answer.

Nothing errored. The query did exactly what SQL says it should. The bug is in the reader's model of SQL: `NULL` is not a value like `'Leeds'`, and a comparison with it is neither true nor false.

The same week, a developer writes `WHERE price_with_tax > 50` using an alias defined in the `SELECT` list, and PostgreSQL rejects it with `column "price_with_tax" does not exist`. Again, the rule makes sense once you know the order in which SQL evaluates a query.

This lesson builds those two models: what a relation and a key are, how `NULL` behaves, and the logical order of a `SELECT`. Every query in this course uses the PostgreSQL dialect unless a note says otherwise.

## Mental model

Think of a `SELECT` as an **assembly line**. Rows enter at one end from the tables in `FROM`. Each station does one job and passes a smaller or reshaped set of rows to the next. You write the stations in one order, but they run in another.

```mermaid
flowchart LR
    F[FROM] --> W[WHERE]
    W --> G[GROUP BY]
    G --> H[HAVING]
    H --> S[SELECT]
    S --> D[DISTINCT]
    D --> O[ORDER BY]
    O --> L["LIMIT / OFFSET"]
```

Notice that `SELECT` runs late: after filtering and grouping, but before sorting. That one fact explains two rules you will meet below. `WHERE` cannot see an alias made in `SELECT`, because `SELECT` has not run yet. `ORDER BY` can, because it runs afterwards.

This is the **logical** order: it defines what the answer must be. The database is free to run things in a different physical order (for example, use an index that already returns rows sorted) as long as the answer is the same.

## Relations, rows and keys

### What a relation is

Codd's 1970 paper defined a **relation** as a set of **tuples** (rows), where every tuple has a value for the same named **attributes** (columns), and each attribute draws its values from a **domain** (type). In SQL terms: a table has columns with types, and rows that fill those columns.

Two consequences of "set" matter in practice:

- **Rows have no order.** A table is not a list. If you do not write `ORDER BY`, the database may return rows in any order, and that order can change when the data, the plan or the version changes.
- **Rows have no position-based identity.** You find a row by its values, not by "the third row". That is why you need keys.

SQL tables relax the pure model in one way: a table without a key can hold two identical rows, and a query can return duplicates. `DISTINCT` removes them when you ask.

### Keys

A **key** is a set of columns whose values identify exactly one row.

- **Primary key.** The chosen identifier for a table. It is unique and never `NULL`. In the shop, `customers.customer_id` is the primary key, and `order_items` uses the pair `(order_id, product_id)`: an order lists each product at most once.
- **Candidate key.** Any other column set that is also unique. `customers.email` is one, declared with `UNIQUE`.
- **Foreign key.** A column that refers to a primary key (or unique key) in another table, or the same one. `orders.customer_id` refers to `customers.customer_id`, and `customers.referred_by` refers back to `customers.customer_id`.

```mermaid
flowchart LR
    O["orders.customer_id"] -->|"foreign key"| C["customers.customer_id (PK)"]
    I["order_items.order_id"] -->|"foreign key"| OR["orders.order_id (PK)"]
    I2["order_items.product_id"] -->|"foreign key"| P["products.product_id (PK)"]
    R["customers.referred_by"] -->|"foreign key"| C
```

Notice that every arrow points at a primary key. The database checks each arrow on every write: you cannot insert an order for customer 99 if no customer 99 exists. Lesson 5 shows those errors.

Here is the shop's table definition for `orders` in PostgreSQL:

```sql
CREATE TABLE orders (
  order_id     integer        PRIMARY KEY,
  customer_id  integer        NOT NULL REFERENCES customers (customer_id),
  order_date   date           NOT NULL,
  status       text           NOT NULL,
  shipping_fee numeric(10, 2) NOT NULL DEFAULT 0
);
```

`numeric(10, 2)` stores exact decimals, which is what you want for money. Lesson 8 covers types properly.

### The kinds of SQL statement

SQL is one language with several jobs. It helps to know which part you are using, because they behave differently inside transactions and need different permissions.

```mermaid
flowchart TD
    SQL[SQL statements] --> DDL["DDL: define structure"]
    SQL --> DML["DML: change rows"]
    SQL --> DQL["Queries: read rows"]
    SQL --> TCL["Transaction control"]
    SQL --> DCL["Access control"]
    DDL --> D1["CREATE, ALTER, DROP"]
    DML --> M1["INSERT, UPDATE, DELETE"]
    DQL --> Q1["SELECT"]
    TCL --> T1["BEGIN, COMMIT, ROLLBACK"]
    DCL --> C1["GRANT, REVOKE"]
```

Notice that `SELECT` gets a box of its own. This lesson and the next two are about it, because reading data is most of what applications do. Lesson 5 covers the DML statements that change rows, and module 4 covers transaction control. In PostgreSQL, DDL statements such as `CREATE TABLE` can run inside a transaction and be rolled back like any other change. MySQL commits implicitly before most DDL statements, so you cannot roll back a `CREATE TABLE` there.

> [!NOTE]
> SQLite accepts this statement too, but it treats declared types as hints ("type affinity") and does not enforce foreign keys unless you run `PRAGMA foreign_keys = ON` on each connection. Lesson 5 returns to this.

## NULL and three-valued logic

`NULL` means "no value here": unknown, missing or not applicable. It is not zero, not an empty string, and not equal to anything, including another `NULL`.

### Comparisons with NULL are unknown

Any ordinary comparison with `NULL` gives a third truth value, **unknown** (shown as `NULL`):

| Expression | Result |
|---|---|
| `'Leeds' = 'Pune'` | false |
| `NULL = 'Pune'` | unknown |
| `NULL <> 'Pune'` | unknown |
| `NULL = NULL` | unknown |
| `NULL IS NULL` | true |
| `unknown AND false` | false |
| `unknown OR true` | true |
| `NOT unknown` | unknown |

`WHERE` keeps a row only when the condition is **true**. Unknown is treated like false. That is why Chen fell through both queries in the opening example.

```anim
{
  "type": "table",
  "title": "WHERE city <> 'Pune' row by row",
  "columns": ["name", "city", "city <> 'Pune'", "kept?"],
  "frames": [
    { "rows": [["Asha", "Pune", "", ""], ["Ben", "Leeds", "", ""], ["Chen", "NULL", "", ""], ["Dina", "Pune", "", ""], ["Eli", "Leeds", "", ""]], "caption": "FROM produces all 5 customers." },
    { "rows": [["Asha", "Pune", "false", "no"], ["Ben", "Leeds", "true", "yes"], ["Chen", "NULL", "", ""], ["Dina", "Pune", "", ""], ["Eli", "Leeds", "", ""]], "highlightRows": [1], "caption": "Asha is in Pune, so false; Ben is in Leeds, so true." },
    { "rows": [["Asha", "Pune", "false", "no"], ["Ben", "Leeds", "true", "yes"], ["Chen", "NULL", "unknown", "no"], ["Dina", "Pune", "", ""], ["Eli", "Leeds", "", ""]], "highlight": [[2, 2]], "caption": "Chen's city is NULL, so the comparison is unknown, not true." },
    { "rows": [["Asha", "Pune", "false", "no"], ["Ben", "Leeds", "true", "yes"], ["Chen", "NULL", "unknown", "no"], ["Dina", "Pune", "false", "no"], ["Eli", "Leeds", "true", "yes"]], "highlightRows": [1, 4], "caption": "Only rows where the test is true survive: Ben and Eli." }
  ]
}
```

Notice that Chen is dropped without any error. To include unknown cities, say so explicitly:

```sql
SELECT name, city
FROM customers
WHERE city <> 'Pune' OR city IS NULL
ORDER BY name;
```

| name | city |
|---|---|
| Ben | Leeds |
| Chen | NULL |
| Eli | Leeds |

### Why SQL works this way

Three-valued logic looks odd, but it follows from what `NULL` means. If Chen's city is unknown, then "Chen's city is not Pune" is also unknown: Chen might live in Pune. Returning Chen would be a guess, and so would leaving Chen out. SQL chooses not to guess in the comparison, and `WHERE` then keeps only rows it is sure about.

The rule spreads. Arithmetic with `NULL` gives `NULL` (`NULL + 5` is `NULL`), most functions return `NULL` for a `NULL` input, and a `CHECK` constraint passes when its condition is unknown. Aggregates such as `SUM` and `AVG` skip `NULL` inputs, which lesson 3 shows. Codd's later work proposed even more kinds of missing value; SQL kept one, and you have to decide what it means for each column.

### Tools for NULL

- `IS NULL` and `IS NOT NULL` test for missing values. Never write `= NULL`; it is always unknown.
- `COALESCE(a, b, ...)` returns the first non-`NULL` argument. `COALESCE(city, 'unknown')` shows a label instead of a blank.
- `IS DISTINCT FROM` compares two values treating `NULL` like an ordinary value: `NULL IS DISTINCT FROM NULL` is false. PostgreSQL and SQLite 3.39 and later support it; MySQL spells the null-safe equality `<=>`.

### NULL in sorting

`NULL` has to go somewhere in a sort, and products disagree. PostgreSQL treats `NULL` as larger than every value, so it comes **last** in ascending order and first in descending. SQLite and MySQL put `NULL` **first** in ascending order. PostgreSQL, and SQLite from version 3.30, let you choose with `NULLS FIRST` or `NULLS LAST`. If the position of `NULL` matters to your users, write it down in the query.

## Writing SELECT queries

### Filtering with WHERE

`WHERE` takes a boolean expression. The common operators:

| Operator | Example | Note |
|---|---|---|
| `=`, `<>`, `<`, `<=`, `>`, `>=` | `price >= 30` | `!=` also works in all three products |
| `AND`, `OR`, `NOT` | `status = 'shipped' AND shipping_fee > 0` | `AND` binds tighter than `OR` |
| `IN (...)` | `city IN ('Pune', 'Leeds')` | Shorthand for several `=` joined by `OR` |
| `BETWEEN a AND b` | `price BETWEEN 25 AND 45` | Inclusive at both ends |
| `LIKE` | `name LIKE 'M%'` | `%` any run of characters, `_` one character |
| `IS NULL` | `city IS NULL` | The only reliable NULL test |

Text literals use **single quotes**: `'Pune'`. Double quotes are for identifiers such as a column named `"order"`. MySQL by default uses backticks for identifiers and lets double quotes mean strings; SQLite also falls back to treating an unknown double-quoted identifier as a string, which hides typos. Stick to single quotes for text everywhere.

Case sensitivity differs. In PostgreSQL, `=` and `LIKE` are case-sensitive, and `ILIKE` is the case-insensitive version. In SQLite, `LIKE` is case-insensitive for ASCII letters by default. In MySQL, comparisons follow the column's collation, and the default collations are case-insensitive. `WHERE name LIKE 'm%'` finds Mug in SQLite and MySQL, and nothing in PostgreSQL.

### AND binds tighter than OR

This query is meant to list customer 1's or customer 4's orders that were not cancelled:

```sql
SELECT order_id, status
FROM orders
WHERE status <> 'cancelled' AND customer_id = 1 OR customer_id = 4
ORDER BY order_id;
```

| order_id | status |
|---|---|
| 101 | shipped |
| 103 | pending |
| 105 | cancelled |

The cancelled order 105 slipped in, because SQL reads it as `(status <> 'cancelled' AND customer_id = 1) OR customer_id = 4`. Parentheses fix it: `WHERE status <> 'cancelled' AND customer_id IN (1, 4)`. Whenever a condition mixes `AND` and `OR`, add parentheses even if you think you know the precedence.

### Computed columns and aliases

`SELECT` can compute expressions and name them with `AS`:

```sql
SELECT name, price, price * 1.2 AS price_with_tax
FROM products
WHERE price * 1.2 > 50
ORDER BY price_with_tax DESC;
```

| name | price | price_with_tax |
|---|---|---|
| Rug | 120.00 | 144.000 |
| Lamp | 45.00 | 54.000 |

`WHERE` repeats the expression because, in the logical order, `WHERE` runs before `SELECT` has created the alias. PostgreSQL and MySQL reject `WHERE price_with_tax > 50`. SQLite accepts it as an extension, so a query that works in a SQLite test can fail in production on PostgreSQL. `ORDER BY` runs after `SELECT`, so it can use the alias everywhere.

### Sorting and paging

`ORDER BY` sorts by one or more expressions, each `ASC` (default) or `DESC`. Later keys break ties in earlier ones: `ORDER BY category, price DESC` sorts by category, then by price within a category.

`LIMIT n` keeps the first `n` rows, and `OFFSET k` skips `k` rows first. PostgreSQL, SQLite and MySQL all accept `LIMIT ... OFFSET ...`. The SQL standard spelling is `OFFSET k ROWS FETCH FIRST n ROWS ONLY`, which PostgreSQL also accepts.

Two rules keep paging correct:

1. **Always sort before limiting.** `LIMIT 10` without `ORDER BY` returns some 10 rows, not the first 10 of anything.
2. **Make the sort unique.** If two orders share a date, `ORDER BY order_date` can put them in either order, and the same row can appear on page 1 and page 2. Add a unique tiebreaker: `ORDER BY order_date DESC, order_id DESC`.

`OFFSET` still reads and throws away the skipped rows, so deep pages get slower. Lesson 14 replaces it with keyset pagination.

### DISTINCT

`SELECT DISTINCT city FROM customers` returns each distinct value once: Leeds, Pune and `NULL`. For `DISTINCT`, unlike `=`, two `NULL`s count as the same, so you get one `NULL` row, not two.

`DISTINCT` applies to the whole output row, not to the first column. `SELECT DISTINCT city, name FROM customers` returns all 5 rows, because every (city, name) pair is different. It also costs work: the database must sort or hash the rows to find duplicates. When a query returns duplicates you did not expect, ask why before reaching for `DISTINCT`. Unexpected duplicates usually mean a join matched more rows than you thought, and `DISTINCT` would hide the symptom while sums and counts elsewhere stay wrong. Lesson 3 shows exactly this bug.

## Worked example

The support team asks: "Show the non-cancelled orders placed between 2 and 7 March that paid shipping, newest first, two per page."

**Step 1: write the conditions.** Not cancelled: `status <> 'cancelled'`. Paid shipping: `shipping_fee > 0`. Date range: since `order_date` is a `date`, `order_date BETWEEN '2026-03-02' AND '2026-03-07'` includes both ends. All three must hold, so join them with `AND`. `status` is `NOT NULL` in this schema, so the `<>` test cannot silently drop rows.

**Step 2: choose a unique sort.** Newest first is `order_date DESC`. Orders 101 and 102 share 2 March, so add `order_id DESC` as a tiebreaker.

**Step 3: page.** Page 1 is `LIMIT 2`; page 2 is `LIMIT 2 OFFSET 2`.

```sql
SELECT order_id, order_date, shipping_fee
FROM orders
WHERE status <> 'cancelled'
  AND shipping_fee > 0
  AND order_date BETWEEN '2026-03-02' AND '2026-03-07'
ORDER BY order_date DESC, order_id DESC
LIMIT 2;
```

**Step 4: trace the logical order.**

```anim
{
  "type": "table",
  "title": "The query, one logical step at a time",
  "columns": ["order_id", "order_date", "status", "shipping_fee"],
  "frames": [
    { "rows": [["101", "03-02", "shipped", "5.00"], ["102", "03-02", "shipped", "5.00"], ["103", "03-05", "pending", "0.00"], ["104", "03-07", "shipped", "10.00"], ["105", "03-09", "cancelled", "5.00"], ["106", "03-10", "shipped", "5.00"]], "caption": "FROM orders: all 6 rows enter." },
    { "rows": [["101", "03-02", "shipped", "5.00"], ["102", "03-02", "shipped", "5.00"], ["103", "03-05", "pending", "0.00"], ["104", "03-07", "shipped", "10.00"], ["105", "03-09", "cancelled", "5.00"], ["106", "03-10", "shipped", "5.00"]], "highlight": [[2, 3], [4, 2], [5, 1]], "caption": "WHERE flags 103 (no fee), 105 (cancelled) and 106 (after 7 March)." },
    { "rows": [["101", "03-02", "shipped", "5.00"], ["102", "03-02", "shipped", "5.00"], ["104", "03-07", "shipped", "10.00"]], "caption": "Three rows pass the filter." },
    { "rows": [["104", "03-07", "shipped", "10.00"], ["102", "03-02", "shipped", "5.00"], ["101", "03-02", "shipped", "5.00"]], "highlight": [[1, 0], [2, 0]], "caption": "ORDER BY date DESC, then order_id DESC breaks the 2 March tie." },
    { "rows": [["104", "03-07", "shipped", "10.00"], ["102", "03-02", "shipped", "5.00"]], "highlightRows": [0, 1], "caption": "LIMIT 2 keeps page 1: orders 104 and 102." }
  ]
}
```

Notice that `LIMIT` acts last. Filtering and sorting happen on the full set first, so page 1 really is the newest two.

**Result.**

| order_id | order_date | shipping_fee |
|---|---|---|
| 104 | 2026-03-07 | 10.00 |
| 102 | 2026-03-02 | 5.00 |

Page 2 (`LIMIT 2 OFFSET 2`) returns only order 101.

> [!WARNING]
> If `order_date` were a timestamp instead of a date, `BETWEEN '2026-03-02' AND '2026-03-07'` would stop at midnight at the start of 7 March and miss that day's orders. For time ranges, use a half-open interval: `order_date >= '2026-03-02' AND order_date < '2026-03-08'`.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Allow `NULL` in a column | Can record "unknown" honestly | Every query must handle three-valued logic | The value can truly be missing, like an optional city |
| `NOT NULL` with a default | Simple two-valued comparisons | A fake value such as `''` or `0` can hide missing data | The value always exists, like an order date |
| `LIMIT ... OFFSET` paging | Simple, jump to any page | Slower on deep pages; rows shift if data changes | Small result sets, admin screens |
| Keyset paging (lesson 14) | Fast at any depth, stable | Cannot jump to page 40 directly | Feeds and APIs with large result sets |
| `DISTINCT` | Removes duplicate rows | Extra sort or hash; can hide a join bug | You really want unique values |

Failure modes to watch for:

- **Silent NULL drops.** Any `=`, `<>`, `<` or `IN` test against a nullable column quietly drops `NULL` rows. Totals that should add up do not.
- **Unstable order.** Results without `ORDER BY`, or with a non-unique sort, change order between runs, so paging repeats or skips rows.
- **Dialect drift.** A query tested on SQLite (alias in `WHERE`, case-insensitive `LIKE`) can behave differently on PostgreSQL. Test on the engine you run in production.

## Common mistakes

- **Writing `= NULL`:** it is always unknown, so the query returns nothing. Use `IS NULL`.
- **Assuming `<>` includes missing values:** `city <> 'Pune'` drops rows with no city. Add `OR city IS NULL` if you want them.
- **Mixing `AND` and `OR` without parentheses:** `AND` binds first and lets unwanted rows in. Parenthesise every mixed condition.
- **Paging without a unique `ORDER BY`:** rows repeat or vanish between pages. Sort by something unique, such as the primary key, as the last key.
- **Using a `SELECT` alias in `WHERE`:** PostgreSQL and MySQL reject it. Repeat the expression, or wrap the query in a subquery or CTE (lesson 4).
- **Using `BETWEEN` on timestamps:** the upper end is an instant, not a whole day. Use `>= start AND < next_day`.

## In an interview

SQL basics come up as a screen ("Write a query that...") or as a trap ("Why does this query return fewer rows than expected?"). The traps are almost always `NULL`, operator precedence or missing `ORDER BY`.

A strong answer writes the query cleanly, then states its assumptions: which columns are nullable, what the sort tiebreaker is, and what happens with ties and missing values. If asked how SQL runs, it gives the logical order (FROM, WHERE, GROUP BY, HAVING, SELECT, DISTINCT, ORDER BY, LIMIT) and notes that the physical plan can differ.

Likely follow-ups:

- **"Why can't WHERE use a SELECT alias?"** Logically, `WHERE` runs before `SELECT`, so the alias does not exist yet. `ORDER BY` runs after, so it can.
- **"What does `NULL = NULL` return?"** Unknown (`NULL`), not true. Use `IS NULL`, or `IS NOT DISTINCT FROM` to compare two nullable values.
- **"What is the difference between a primary key and a unique constraint?"** Both enforce uniqueness. A primary key also forbids `NULL` and there is one per table; a table can have several unique constraints, and they allow `NULL`.

## Practice

1. Write a query for products in the kitchen category, or priced over 100, that cost at least 10. Then predict its result on the shop data.

> [!TIP]
> **Answer:** `SELECT name, price FROM products WHERE (category = 'kitchen' OR price > 100) AND price >= 10 ORDER BY price;` returns Kettle (30.00) and Rug (120.00). The mug (8.00) fails the price test. Without the parentheses, `category = 'kitchen' OR (price > 100 AND price >= 10)` would let the mug back in.

2. How many rows does `SELECT name FROM customers WHERE city = city` return on the shop data, and why?

> [!TIP]
> **Answer:** 4. For Chen, `NULL = NULL` is unknown, so `WHERE` drops the row. Every other customer compares equal to themselves.

3. A page shows customers sorted by city, 2 per page, with `ORDER BY city LIMIT 2 OFFSET 0` and then `OFFSET 2`. What is wrong, and what differs between PostgreSQL and SQLite?

> [!TIP]
> **Answer:** The sort is not unique: Asha and Dina share Pune, and Ben and Eli share Leeds, so either can land on either page. Add `name` or `customer_id` as a tiebreaker. Also, PostgreSQL puts Chen's `NULL` city last in ascending order, while SQLite puts it first, so page 1 differs between the two. Add `NULLS LAST` or `NULLS FIRST` (SQLite 3.30 and later) to make it explicit.

## Recap

- A relation is a set of rows with the same typed columns. Rows have no order unless you sort.
- A primary key identifies one row and is never `NULL`; a foreign key points at another table's key.
- `NULL` means no value. Comparisons with it are unknown, and `WHERE` keeps only true.
- Use `IS NULL`, `COALESCE` and `IS DISTINCT FROM` to handle missing values on purpose.
- Logical order: FROM, WHERE, GROUP BY, HAVING, SELECT, DISTINCT, ORDER BY, LIMIT.
- `AND` binds tighter than `OR`; parenthesise mixed conditions.
- Page only after a unique `ORDER BY`, and use half-open ranges for timestamps.
- PostgreSQL is the default dialect here; SQLite and MySQL differ on aliases in `WHERE`, `LIKE` case and `NULL` sort order.

## Further reading

- [PostgreSQL: SELECT](https://www.postgresql.org/docs/current/sql-select.html): the reference page, including the processing order of each clause.
- [PostgreSQL: Comparison Functions and Operators](https://www.postgresql.org/docs/current/functions-comparison.html): `IS NULL`, `IS DISTINCT FROM` and `BETWEEN` precisely defined.
- [SQLite: SELECT](https://www.sqlite.org/lang_select.html): SQLite's syntax and the places it differs from other engines.
- [SQLite: NULL Handling](https://www.sqlite.org/nulls.html): a table comparing how different engines treat `NULL` in edge cases.
- [Codd, A Relational Model of Data for Large Shared Data Banks (1970)](https://dl.acm.org/doi/10.1145/362384.362685): where relations, keys and data independence come from.
- [CMU 15-445/645 Database Systems](https://15445.courses.cs.cmu.edu/): optional lectures on relational algebra and SQL.
