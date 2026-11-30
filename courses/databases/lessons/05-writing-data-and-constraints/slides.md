---
title: "Writing data and constraints"
subtitle: "Module 1: SQL foundations"
---

<!-- layout: title -->
# Writing data and constraints
Change data safely and let the schema say no.

???
In this lesson we write data: inserts, updates, deletes and upserts. Then we look at the constraints that stop those writes from making the data wrong, and what happens when one fails.

---

<!-- layout: bullets -->
# One bad week at the shop
- **Double-click signup:** two accounts for one email
- **UPDATE without WHERE:** all 5 products repriced
- **Last rug sold twice:** both checkouts saw stock 1
- Each is fixed in the **schema and the statement**

???
These incidents are illustrative but common. None of them needs exotic tools. A unique constraint, a habit around updates, and a conditional update with a check constraint fix all three.

---

<!-- layout: diagram -->
# Guards at the door
```mermaid
flowchart TD
    S["INSERT / UPDATE / DELETE"] --> N{"NOT NULL, CHECK"}
    N -->|pass| U{"PK, UNIQUE"}
    U -->|pass| F{"FOREIGN KEY"}
    F -->|pass| W[Rows written]
    N -->|fail| E["Whole statement undone"]
    U -->|fail| E
    F -->|fail| E
```

???
Every write walks past the same guards, whoever sends it: the app, a script or a person in a console. If any guard says no, the entire statement is undone. A thousand-row insert with one bad row stores nothing.

---

<!-- layout: section -->
# Writing rows
INSERT, UPDATE, DELETE and RETURNING.

???
First the statements themselves, and the habits that make them safe. Then we move on to races and constraints.

---

<!-- layout: code -->
# INSERT, the safe way
```sql
INSERT INTO customers (customer_id, name, email, city)
VALUES (7, 'Gus',  'gus@example.com',  NULL),
       (8, 'Hana', 'hana@example.com', 'Pune');

INSERT INTO order_items (order_id, product_id,
                         quantity, unit_price)
SELECT 107, product_id, 1, price
FROM products WHERE product_id = 5
RETURNING order_id, product_id, unit_price;
```

???
Always name the columns, so adding a column later does not break the insert. A multi-row VALUES list is one atomic statement and one round trip. INSERT SELECT copies the current price, so the order keeps what the customer paid. RETURNING hands back the new rows without a second query.

---

<!-- layout: compare -->
# Product differences
## PostgreSQL
- `RETURNING` on all three statements
- `GENERATED ALWAYS AS IDENTITY`
- `UPDATE ... FROM`
## SQLite and MySQL
- SQLite 3.35+ has `RETURNING`; MySQL does not
- `INTEGER PRIMARY KEY` / `AUTO_INCREMENT`
- SQLite 3.33+ `UPDATE FROM`; MySQL `UPDATE ... JOIN`

???
The ideas are the same everywhere but the spelling differs. Generated keys in all three products have gaps, because a failed or rolled-back insert still consumes a value. Never use them as a gap-free invoice number.

---

<!-- layout: bullets -->
# UPDATE and DELETE habits
- Run the `WHERE` as a **SELECT** first
- `BEGIN`, change, check the **row count**, then commit
- Key app updates by **primary key** with parameters
- No `WHERE` means **every row**

???
An update or delete changes every matching row, and with no WHERE that is the whole table. Testing the condition as a select, working inside a transaction and checking the count catches mistakes before they are committed.

---

<!-- layout: code -->
# Decide inside the write
```sql
UPDATE products
SET stock = stock - 1
WHERE product_id = 4 AND stock >= 1
RETURNING stock;
-- 1 row: sold
-- 0 rows: sold out, tell the customer
```

???
The oversell bug was a read in the app, a decision in the app and a write. Putting the condition in the UPDATE makes the database check the row's current value while it holds the row lock. The app must treat zero rows as sold out.

---

<!-- layout: anim -->
# Two checkouts, one rug

```anim
{
  "type": "table",
  "title": "Two checkouts for the last rug",
  "columns": ["step", "checkout A", "checkout B", "stock"],
  "frames": [
    { "rows": [["0", "", "", "1"]], "caption": "One rug left." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE: locks row", "", "1"]], "caption": "A's conditional UPDATE finds stock 1 and locks the row." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE: locks row", "", "1"], ["2", "", "UPDATE: waits", "1"]], "caption": "B's UPDATE waits for the lock." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE: locks row", "", "1"], ["2", "", "UPDATE: waits", "1"], ["3", "COMMIT", "", "0"], ["4", "", "re-check: 0 rows", "0"]], "highlight": [[4, 2]], "caption": "A commits; B re-checks against 0 and updates nothing." }
  ]
}
```

???
A's update finds one rug and locks the row. B runs the same update and waits. When A commits, stock is zero, and B re-checks the condition against the new value and matches nothing. In PostgreSQL's default isolation level this is exactly what happens; module four explains why.

---

<!-- layout: section -->
# Upserts
Insert or update, with no gap between.

???
Next, the double signup. This is a check-then-act race, and only the database can close it.

---

<!-- layout: anim -->
# Check-then-insert races

```anim
{
  "type": "sequence",
  "title": "Check-then-insert lets duplicates in",
  "participants": ["Request 1", "Database", "Request 2"],
  "messages": [
    { "from": "Request 1", "to": "Database", "label": "SELECT email: none", "caption": "Request 1 finds no account." },
    { "from": "Request 2", "to": "Database", "label": "SELECT email: none", "caption": "Request 2 also finds none." },
    { "from": "Request 1", "to": "Database", "label": "INSERT Farah", "caption": "Request 1 inserts." },
    { "from": "Request 2", "to": "Database", "label": "INSERT Farah", "caption": "Request 2 inserts a duplicate, or fails with UNIQUE." }
  ]
}
```

???
Both requests check before either inserts, so both see nothing. Without a unique constraint the second insert creates a duplicate. With one, it fails with error 23505. An upsert says what to do on that conflict in a single statement.

---

<!-- layout: code -->
# ON CONFLICT
```sql
INSERT INTO customers (customer_id, name, email)
VALUES (6, 'Farah', 'farah@example.com')
ON CONFLICT (email) DO NOTHING;

INSERT INTO order_items (order_id, product_id,
                         quantity, unit_price)
VALUES (103, 2, 1, 8.00)
ON CONFLICT (order_id, product_id)
DO UPDATE SET quantity = order_items.quantity
                         + EXCLUDED.quantity;
```

???
The conflict target must match a unique constraint. EXCLUDED is the row you tried to insert, so the second statement adds one mug to the four already on order 103. SQLite 3.24 and later use the same syntax. MySQL uses ON DUPLICATE KEY UPDATE, and PostgreSQL 15 also supports the standard MERGE.

---

<!-- layout: section -->
# Constraints
Rules the data cannot break.

???
Now the guards themselves. We look at what each one checks, and at the surprises around NULL.

---

<!-- layout: bullets -->
# The constraint catalogue
- `NOT NULL`: value required (23502)
- `CHECK`: false is rejected, **unknown passes** (23514)
- `UNIQUE`: no repeats, **many NULLs allowed** (23505)
- `PRIMARY KEY`: unique and not null, one per table
- `FOREIGN KEY`: referenced row must exist (23503)

???
The numbers are PostgreSQL SQLSTATE codes; branch on them in application code rather than on message text. Remember the two NULL surprises: a check passes when its condition is unknown, and a unique column can hold many NULLs.

---

<!-- layout: diagram -->
# What ON DELETE does
```mermaid
flowchart LR
    D["DELETE customer"] --> A{"ON DELETE"}
    A -->|"NO ACTION / RESTRICT"| X["Error"]
    A -->|CASCADE| C["Delete dependants"]
    A -->|"SET NULL"| N["Null the link"]
```
Use RESTRICT for business records.

???
The default refuses the delete while rows still point at the parent. CASCADE deletes dependants, which suits reviews of a product but would erase a customer's order history. SET NULL suits optional links such as a referrer.

---

<!-- layout: bullets -->
# When a constraint fails
- The **whole statement** is undone, every row
- PostgreSQL: the **transaction is aborted** until `ROLLBACK`
- Use a `SAVEPOINT` to recover and continue
- SQLite and MySQL undo just the statement
- SQLite: `PRAGMA foreign_keys = ON` per connection

???
In PostgreSQL, after any error inside a transaction, every later statement is refused until you roll back. SQLite and MySQL undo only the failed statement. And remember that SQLite ignores foreign keys unless you turn them on for each connection.

---

<!-- layout: quiz -->
# CHECK (discount BETWEEN 1 AND 50). Which insert succeeds?
- `discount = 0`
- `discount = 51`
- `discount = NULL` (correct)
- `discount = -5`

???
NULL BETWEEN one AND fifty is unknown, not false, and a check constraint only rejects false. So the NULL row is stored. Add NOT NULL if a discount is required.

---

<!-- layout: recap -->
# Recap
- Name columns; use **RETURNING** to skip a round trip
- Test `WHERE`, use transactions, **check row counts**
- Decide inside the write: `WHERE stock >= n`
- **UNIQUE plus ON CONFLICT** beats check-then-insert
- Constraints guard every writer; **CHECK passes on NULL**

???
That completes the SQL foundations module. Next module turns to schema design: how to turn requirements into tables that stay correct, fast and easy to change.
