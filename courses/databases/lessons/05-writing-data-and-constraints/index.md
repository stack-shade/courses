---
title: "Writing data and constraints"
slug: "05-writing-data-and-constraints"
number: 5
module: "sql"
summary: "INSERT, UPDATE, DELETE, upserts, RETURNING and constraints that protect data."
objectives:
  - "Insert, update, delete and upsert data safely, without check-then-act races"
  - "Enforce rules with NOT NULL, CHECK, UNIQUE, primary key and foreign key constraints"
  - "Explain what happens to a statement and a transaction when a constraint fails"
prerequisites: ["04-subqueries-ctes-and-window-functions"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Constraints"
    url: "https://www.postgresql.org/docs/current/ddl-constraints.html"
  - title: "PostgreSQL documentation: INSERT (including ON CONFLICT)"
    url: "https://www.postgresql.org/docs/current/sql-insert.html"
  - title: "PostgreSQL documentation: Returning Data from Modified Rows"
    url: "https://www.postgresql.org/docs/current/dml-returning.html"
  - title: "SQLite: UPSERT"
    url: "https://www.sqlite.org/lang_upsert.html"
  - title: "SQLite: Foreign Key Support"
    url: "https://www.sqlite.org/foreignkeys.html"
  - title: "E. F. Codd, A Relational Model of Data for Large Shared Data Banks (CACM, 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "CMU 15-445/645 Database Systems (course page)"
    url: "https://15445.courses.cs.cmu.edu/"
---

## Why this matters

Three small incidents from one week at the shop (illustrative):

- **Duplicate accounts.** A customer double-clicks "Sign up". Two requests arrive 40 ms apart. Each runs `SELECT ... WHERE email = 'farah@example.com'`, sees no row, and inserts one. The shop now has two Farahs, and her order history is split between them.
- **Everything repriced.** A developer meant to raise the mug's price by 10% and ran `UPDATE products SET price = price * 1.10;` in a console. There was no `WHERE`. All 5 products changed, and nobody noticed for a day.
- **Overselling.** The rug has 1 in stock. Two checkouts read "stock = 1", both decide there is enough, and both sell it.

None of these needs exotic tools. The first is fixed by a `UNIQUE` constraint and an upsert, the second by habits around `UPDATE` and transactions, and the third by a conditional update and a `CHECK` constraint. This lesson covers the statements that change data and the constraints that stop them from making it wrong. Queries use PostgreSQL syntax, with notes for SQLite and MySQL.

## Mental model

Think of each table as a room with **guards at the door**. Every `INSERT`, `UPDATE` and `DELETE` must walk past them. Each guard checks one rule. If any guard says no, the whole statement is turned away, and nothing it tried to change is kept.

```mermaid
flowchart TD
    S["INSERT, UPDATE or DELETE"] --> N{"NOT NULL and CHECK?"}
    N -->|fail| E["Error: whole statement undone"]
    N -->|pass| U{"PRIMARY KEY and UNIQUE?"}
    U -->|fail| E
    U -->|pass| F{"FOREIGN KEY targets exist?"}
    F -->|fail| E
    F -->|pass| W["Rows written"]
```

Notice two things. The guards apply to every writer: the web app, a batch script and a person in a console. And failure is all or nothing per statement: a 1,000-row insert with one bad row inserts zero rows.

The exact order in which a product checks its constraints is an implementation detail. What you can rely on is the outcome: either every row of the statement satisfies every constraint, or the statement fails.

## INSERT and RETURNING

### The forms of INSERT

```sql
-- one row, naming the columns
INSERT INTO customers (customer_id, name, email, city)
VALUES (6, 'Farah', 'farah@example.com', 'Leeds');

-- several rows in one statement
INSERT INTO customers (customer_id, name, email, city)
VALUES (7, 'Gus',  'gus@example.com',  NULL),
       (8, 'Hana', 'hana@example.com', 'Pune');

-- rows from a query
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT 107, product_id, 1, price
FROM products
WHERE product_id = 5;
```

Always name the columns. `INSERT INTO customers VALUES (...)` depends on the column order in the table, and breaks the day someone adds a column. Columns you leave out get their `DEFAULT`, or `NULL` if there is none.

A multi-row `VALUES` is one statement, so it is atomic and much faster than one statement per row: one round trip and one commit instead of many.

The `INSERT ... SELECT` above copies the product's current price into `unit_price`. That is deliberate. The order should keep the price the customer paid, even if the catalogue price changes tomorrow.

### Generated keys

Usually the database should pick the primary key. In PostgreSQL the standard way is an **identity column**:

```sql
CREATE TABLE reviews (
  review_id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id  integer NOT NULL REFERENCES products (product_id) ON DELETE CASCADE,
  customer_id integer NOT NULL REFERENCES customers (customer_id),
  rating      integer NOT NULL CHECK (rating BETWEEN 1 AND 5),
  body        text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (product_id, customer_id)
);
```

`GENERATED ALWAYS` rejects an explicit `review_id` unless you write `OVERRIDING SYSTEM VALUE`. Older PostgreSQL schemas use `serial`, which does a similar job. In SQLite, a column declared `INTEGER PRIMARY KEY` becomes an alias for the row ID and is filled in automatically. MySQL uses `AUTO_INCREMENT`.

Generated keys have **gaps**. A value taken by an insert that later fails or rolls back is not reused. In a test, a review insert that failed its `CHECK` consumed id 3, so the next successful insert got 4. Never use these ids as a gap-free count, such as invoice numbers that must be consecutive.

### RETURNING

`RETURNING` makes an `INSERT`, `UPDATE` or `DELETE` hand back the rows it changed, in the same round trip:

```sql
INSERT INTO reviews (product_id, customer_id, rating)
VALUES (5, 1, 4), (1, 2, 5)
RETURNING review_id, product_id, rating;
```

| review_id | product_id | rating |
|---|---|---|
| 1 | 5 | 4 |
| 2 | 1 | 5 |

Without it, the app would insert and then query again for the new ids, which costs a round trip and can race with other inserts. PostgreSQL supports `RETURNING` on all three statements. SQLite added it in version 3.35. MySQL does not have it; for a single auto-increment insert you call `LAST_INSERT_ID()` afterwards.

## UPDATE and DELETE

### Change rows by condition

```sql
UPDATE products
SET price = price * 1.10
WHERE category = 'kitchen'
RETURNING product_id, name, price;
```

| product_id | name | price |
|---|---|---|
| 1 | Kettle | 33.00 |
| 2 | Mug | 8.80 |

`DELETE FROM table WHERE ...` removes the matching rows. Both statements change **every row that matches**, and with no `WHERE` that means every row in the table. Three habits make them safe:

1. **Run the `WHERE` as a `SELECT` first.** `SELECT count(*) FROM products WHERE category = 'kitchen'` should say 2 before you update.
2. **Work in a transaction by hand.** `BEGIN; UPDATE ...;` then check the reported row count or the `RETURNING` output. `COMMIT` if right, `ROLLBACK` if not. In PostgreSQL even DDL can be rolled back this way.
3. **Key by primary key in application code.** `WHERE product_id = $1`, with parameters, not string building.

To update using another table, PostgreSQL has `UPDATE ... FROM`, and SQLite supports it from version 3.33. MySQL uses a multi-table form, `UPDATE a JOIN b ON ... SET ...`. A subquery in the `WHERE` works in all three:

```sql
UPDATE orders
SET status = 'shipped'
WHERE status = 'pending'
  AND customer_id IN (SELECT customer_id FROM customers WHERE city = 'Pune');
```

### Read-modify-write in one statement

The oversell bug from the opening is a read in the app, a decision in the app and a write back: three steps with a gap between them. Put the decision inside the `UPDATE`, and the database evaluates the condition against the row's current value while holding a lock on that row:

```sql
UPDATE products
SET stock = stock - 1
WHERE product_id = 4 AND stock >= 1
RETURNING stock;
```

If the rug has stock, one row comes back. If it does not, **zero rows** come back, and the app tells the customer it is sold out. Two concurrent checkouts cannot both succeed, because the second one waits for the first's row lock, then re-checks `stock >= 1` against the new value.

```anim
{
  "type": "table",
  "title": "Two checkouts for the last rug",
  "columns": ["step", "checkout A", "checkout B", "rug stock"],
  "frames": [
    { "rows": [["0", "", "", "1"]], "caption": "One rug is left in stock." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE ... WHERE stock >= 1", "", "1"]], "highlight": [[1, 1]], "caption": "A's conditional UPDATE finds stock 1 and locks the rug's row." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE ... WHERE stock >= 1", "", "1"], ["2", "", "same UPDATE: waits", "1"]], "highlight": [[2, 2]], "caption": "B runs the same UPDATE and waits for A's row lock." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE ... WHERE stock >= 1", "", "1"], ["2", "", "same UPDATE: waits", "1"], ["3", "COMMIT: 1 row", "", "0"]], "highlight": [[3, 3]], "caption": "A commits. Stock is now 0." },
    { "rows": [["0", "", "", "1"], ["1", "UPDATE ... WHERE stock >= 1", "", "1"], ["2", "", "same UPDATE: waits", "1"], ["3", "COMMIT: 1 row", "", "0"], ["4", "", "re-checks: 0 rows", "0"]], "highlight": [[4, 2]], "caption": "B re-checks against stock 0, matches nothing and reports sold out." }
  ]
}
```

Notice that B's answer is "0 rows updated", not an error. The app must check the row count. This behaviour is how PostgreSQL's default isolation level handles a concurrent update to the same row; module 4 explains it and the cases where you need stronger isolation.

As a second line of defence, add `CHECK (stock >= 0)`. If some other code path runs `SET stock = stock - 2` without the condition, the constraint rejects the negative result instead of storing it.

### DELETE and what depends on the row

Deleting a row that other rows reference is where foreign keys earn their keep. In the shop, `DELETE FROM customers WHERE customer_id = 1` fails, because orders and other customers' `referred_by` still point at Asha:

```text
ERROR:  update or delete on table "customers" violates foreign key constraint
        "customers_referred_by_fkey" on table "customers"
DETAIL:  Key (customer_id)=(1) is still referenced from table "customers".
```

That error is the database doing its job: it would rather refuse than leave orders pointing at nobody. What should happen instead is a design decision, covered in the constraints section. Many applications never delete business records at all, and mark them inactive instead (lesson 9 covers soft deletes).

## Upserts: insert or update without a race

The duplicate-signup bug is a **check-then-act race**. The `SELECT` and the `INSERT` are separate steps, and another request can slip in between.

```anim
{
  "type": "sequence",
  "title": "Check-then-insert lets duplicates in",
  "participants": ["Request 1", "Database", "Request 2"],
  "messages": [
    { "from": "Request 1", "to": "Database", "label": "SELECT email = farah@...", "caption": "Request 1 checks for the email and finds nothing." },
    { "from": "Request 2", "to": "Database", "label": "SELECT email = farah@...", "caption": "Request 2 checks 40 ms later; still nothing." },
    { "from": "Request 1", "to": "Database", "label": "INSERT Farah", "caption": "Request 1 inserts Farah." },
    { "from": "Request 2", "to": "Database", "label": "INSERT Farah", "caption": "Without UNIQUE, request 2 inserts a duplicate." },
    { "from": "Database", "to": "Request 2", "label": "UNIQUE: error 23505", "caption": "With UNIQUE (email), the second insert fails instead." }
  ]
}
```

Notice that only the database can close the gap, because only it sees both requests at the moment of the write. The `UNIQUE` constraint turns a silent duplicate into an error. An **upsert** goes further and says what to do on a conflict, in one atomic statement:

```sql
-- create the customer, or do nothing if the email exists
INSERT INTO customers (customer_id, name, email)
VALUES (6, 'Farah', 'farah@example.com')
ON CONFLICT (email) DO NOTHING;

-- add to an order line, or create it
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
VALUES (103, 2, 1, 8.00)
ON CONFLICT (order_id, product_id)
DO UPDATE SET quantity = order_items.quantity + EXCLUDED.quantity
RETURNING order_id, product_id, quantity;
```

The second statement returns quantity 5: order 103 already had 4 mugs, and `EXCLUDED` refers to the row you tried to insert. Rules to remember:

- The conflict target, `(email)` or `(order_id, product_id)`, must match a unique constraint or unique index. No unique constraint, no upsert.
- `DO UPDATE ... WHERE` lets you skip pointless updates, for example `WHERE products.price <> EXCLUDED.price`.
- With `DO NOTHING`, `RETURNING` returns no row when the conflict happens. Plan for that in the app.

| Product | Upsert syntax |
|---|---|
| PostgreSQL 9.5+ | `INSERT ... ON CONFLICT (cols) DO NOTHING / DO UPDATE SET ... = EXCLUDED.col` |
| SQLite 3.24+ | Same `ON CONFLICT` syntax, with `excluded.col` |
| MySQL | `INSERT ... ON DUPLICATE KEY UPDATE col = ...` (no conflict target; any unique key triggers it) |
| Standard SQL | `MERGE`, supported by PostgreSQL from version 15 |

## Constraints

### The catalogue

| Constraint | Rule | Shop example | Fails with (PostgreSQL SQLSTATE) |
|---|---|---|---|
| `NOT NULL` | A value is required | `products.price` | 23502 `not_null_violation` |
| `CHECK (expr)` | Row must not make `expr` false | `quantity > 0`, `stock >= 0` | 23514 `check_violation` |
| `UNIQUE` | No two rows share the value | `customers.email` | 23505 `unique_violation` |
| `PRIMARY KEY` | `UNIQUE` plus `NOT NULL`; one per table | `orders.order_id` | 23505 or 23502 |
| `FOREIGN KEY` | Value must exist in the referenced key | `orders.customer_id` | 23503 `foreign_key_violation` |
| `DEFAULT` | Value used when the column is omitted | `shipping_fee DEFAULT 0` | (not a check) |

Applications should branch on the SQLSTATE code, not on the message text. For example, a 23505 on `customers_email_key` becomes "an account with this email already exists".

Some details that surprise people:

- **`CHECK` passes on unknown.** `CHECK (price >= 0)` accepts a `NULL` price, because `NULL >= 0` is unknown, not false. Pair `CHECK` with `NOT NULL` when the value is required.
- **`UNIQUE` allows many `NULL`s.** Two customers with no phone number do not conflict, because `NULL` is not equal to `NULL`. PostgreSQL 15 added `UNIQUE NULLS NOT DISTINCT` for when you want at most one `NULL`.
- **Constraints check existing data when added.** `ALTER TABLE ... ADD CONSTRAINT` scans the table and fails if any row breaks the rule. On a big table that scan takes time; lesson 10 covers safe ways to add constraints to live tables.

### Foreign key actions

A foreign key also says what happens when the referenced row is deleted or its key changes:

```mermaid
flowchart LR
    D["DELETE customer 1"] --> A{"ON DELETE action"}
    A -->|"NO ACTION or RESTRICT"| X["Error: still referenced"]
    A -->|CASCADE| C["Delete the referencing rows too"]
    A -->|"SET NULL"| N["Set the referencing column to NULL"]
    A -->|"SET DEFAULT"| DF["Set it to its default"]
```

Notice that only one branch keeps everything intact: the error. The others change other tables' rows as a side effect.

- **`NO ACTION`** (the default) and **`RESTRICT`** refuse the delete. They differ only in timing: `NO ACTION` can be deferred to the end of the transaction.
- **`CASCADE`** deletes dependants too. It suits rows that have no meaning without their parent, such as a product's reviews (the `reviews` table above). It is dangerous on business records: cascading from customers to orders would erase sales history.
- **`SET NULL`** suits optional links. If a referrer were deleted, `referred_by` could become `NULL` rather than block the delete.

### When a constraint fails

A failed constraint aborts the **statement**. Every row it inserted, updated or deleted is undone, even in a multi-row insert. In the shop, inserting Farah and a second account for `ben@example.com` in one `VALUES` list inserts neither.

Inside an explicit transaction, PostgreSQL goes further: after any error, the **transaction** is marked failed, and every later statement returns `current transaction is aborted, commands ignored until end of transaction block` until you `ROLLBACK`. If you want to try something and carry on after a failure, use a savepoint: `SAVEPOINT s1;`, then `ROLLBACK TO SAVEPOINT s1;` on error. SQLite and MySQL (InnoDB), by contrast, undo just the failed statement after a constraint error and let the transaction continue. Either way, the safe pattern in application code is to roll back the whole transaction on an unexpected error and retry or report.

By default a constraint is checked at the end of each statement. PostgreSQL lets you declare unique, primary key and foreign key constraints `DEFERRABLE`, so they are checked at `COMMIT` instead. That helps when two rows must reference each other, or when swapping two unique values.

### Product differences that bite

- **SQLite foreign keys are off by default.** Each connection must run `PRAGMA foreign_keys = ON`, or foreign keys are parsed and ignored.
- **SQLite column types are hints.** A column declared `integer` can store the text `'abc'` unless the table is declared `STRICT` (SQLite 3.37 and later).
- **MySQL enforced `CHECK` only from version 8.0.16.** Earlier versions parsed `CHECK` clauses and ignored them.

## Worked example

Implement "place order" for the shop: Eli buys 2 lamps and 1 mug. The order must be all or nothing, must not oversell, and must record the prices paid.

**Setup.** Add stock tracking with a guard:

```sql
ALTER TABLE products
  ADD COLUMN stock integer NOT NULL DEFAULT 0 CHECK (stock >= 0);
```

Assume stock is now Kettle 10, Mug 50, Lamp 4, Rug 1, Clock 6.

**Step 1: start a transaction and create the order.**

```sql
BEGIN;
INSERT INTO orders (order_id, customer_id, order_date, status, shipping_fee)
VALUES (107, 5, '2026-03-11', 'pending', 5.00);
```

The foreign key confirms customer 5 exists. (In production `order_id` would be an identity column returned with `RETURNING`.)

**Step 2: insert the lines, copying current prices.**

```sql
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT 107, p.product_id, v.qty, p.price
FROM (VALUES (3, 2), (2, 1)) AS v (product_id, qty)
JOIN products AS p ON p.product_id = v.product_id
RETURNING product_id, quantity, unit_price;
```

| product_id | quantity | unit_price |
|---|---|---|
| 2 | 1 | 8.00 |
| 3 | 2 | 45.00 |

`CHECK (quantity > 0)` and the composite primary key guard these rows.

**Step 3: reserve stock with conditional updates**, one per line, checking each returns a row:

```sql
UPDATE products SET stock = stock - 2
WHERE product_id = 3 AND stock >= 2
RETURNING stock;   -- 2

UPDATE products SET stock = stock - 1
WHERE product_id = 2 AND stock >= 1
RETURNING stock;   -- 49
```

Both return one row, so there was enough stock.

**Step 4: commit.** `COMMIT;` makes the order, its lines and both stock changes visible together.

**Step 5: the failure path.** Ben then tries to buy 2 rugs, with 1 in stock. Steps 1 and 2 succeed inside a new transaction for order 108, but `UPDATE products SET stock = stock - 2 WHERE product_id = 4 AND stock >= 2` returns **0 rows**. The app runs `ROLLBACK`. Order 108 and its line vanish, and the rug's stock stays 1. If a bug had skipped the `stock >= 2` condition, the `CHECK (stock >= 0)` would have rejected the update with a 23514 error, the transaction would have been aborted, and the app would have rolled back anyway.

```mermaid
sequenceDiagram
    participant App
    participant DB as Database
    App->>DB: BEGIN
    App->>DB: INSERT order 108
    App->>DB: INSERT line: 2 rugs
    App->>DB: UPDATE rug stock WHERE stock >= 2
    DB-->>App: 0 rows
    App->>DB: ROLLBACK
    DB-->>App: order 108 and its line discarded
```

Notice that the app makes the decision from the row count, and the database makes it safe: nothing from the failed attempt is ever visible to other sessions.

**Result.** Every path leaves the data consistent: a complete order with stock reserved, or no trace of it. The rules live in the schema, so a future admin script that decrements stock is held to them too.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Constraints in the database | Enforced for every writer; race-free | Errors to map to user messages; checks on every write | Always, for rules that must never break |
| Checks only in application code | Friendly messages, flexible | Bypassed by other writers; racy | Never alone; use in addition, for user experience |
| Upsert (`ON CONFLICT`) | Atomic create-or-update in one round trip | Needs a unique constraint; easy to overwrite data unintentionally | Idempotent writes, counters, sync jobs |
| `ON DELETE CASCADE` | Dependants cleaned up automatically | One delete can remove many rows silently | Child rows meaningless without the parent |
| `ON DELETE RESTRICT` / `NO ACTION` | Nothing disappears by accident | Deletes need explicit cleanup first | Business records such as orders and payments |
| Conditional `UPDATE ... WHERE stock >= n` | No oversell, no extra locking code | App must check the row count | Counters and stock with simple limits |

Failure modes:

- **Missing `WHERE`.** An `UPDATE` or `DELETE` changes every row. Use transactions by hand and check row counts.
- **Check-then-act races.** Any "read, decide in the app, write" sequence can interleave. Move the decision into one statement or a constraint.
- **Silent no-op.** A conditional update or `DO NOTHING` upsert that matches nothing returns success with zero rows. Check the count.
- **Unenforced rules.** SQLite without `PRAGMA foreign_keys = ON`, or MySQL before 8.0.16 with `CHECK`, accepts data you thought was guarded.

## Common mistakes

- **Check-then-insert for uniqueness:** two requests both see "no row" and both insert. Add a `UNIQUE` constraint and use `ON CONFLICT`.
- **`INSERT` without a column list:** it breaks when a column is added or reordered. Always name the columns.
- **Running `UPDATE` or `DELETE` without testing the `WHERE`:** one typo changes the whole table. Run it as a `SELECT` first, inside `BEGIN`, and check the count.
- **Ignoring the affected-row count:** a conditional update that matched 0 rows looks like success. Treat 0 rows as "not done".
- **`ON DELETE CASCADE` on business data:** deleting a customer silently erases their orders. Use `RESTRICT` or soft deletes for records you must keep.
- **`CHECK` without `NOT NULL`:** `NULL` passes every `CHECK`. Add `NOT NULL` when the value is required.
- **Treating generated ids as gap-free:** failed and rolled-back inserts consume values. Use a separate, transactional counter if you need consecutive numbers.

## In an interview

This comes up in design questions ("How do you stop double sign-ups?", "How do you avoid overselling?") and in SQL screens ("Write an upsert"). Interviewers want to hear that correctness belongs in the database, not only in app code.

A strong answer puts a `UNIQUE` constraint on the natural identifier and uses `INSERT ... ON CONFLICT`, decrements stock with a conditional `UPDATE` and checks the row count, wraps multi-step writes in a transaction, and chooses foreign key actions deliberately. It mentions what happens on failure: the statement is undone, and in PostgreSQL the transaction must be rolled back.

Likely follow-ups:

- **"Why not check for the email in the app first?"** Two requests can both pass the check before either inserts. Only a unique constraint, enforced at write time, closes that gap.
- **"What does a failed constraint do to the rest of the transaction?"** In PostgreSQL, the transaction is aborted and must be rolled back, unless you used a savepoint. SQLite and MySQL undo just the failed statement.
- **"CASCADE or RESTRICT for orders when deleting a customer?"** `RESTRICT`. Orders are financial records; deleting a customer should be blocked or replaced by deactivating the account.

## Practice

1. Write an upsert that records a product view count per product per day in a table `product_views (product_id, day, views)` with primary key `(product_id, day)`, adding 1 each time.

> [!TIP]
> **Answer:** `INSERT INTO product_views (product_id, day, views) VALUES (3, DATE '2026-03-11', 1) ON CONFLICT (product_id, day) DO UPDATE SET views = product_views.views + 1;` The first view creates the row with 1; every later view increments it atomically, with no race between concurrent requests. The same statement works in SQLite 3.24 and later with `'2026-03-11'` as the date; in MySQL use `ON DUPLICATE KEY UPDATE views = views + 1`.

2. A batch job inserts 500 order lines in one multi-row `INSERT`. Line 312 has `quantity = 0`. How many lines are stored, and what should the job do?

> [!TIP]
> **Answer:** None. `CHECK (quantity > 0)` fails on line 312, and the whole statement is undone. The job should log the failing row (PostgreSQL's error detail shows it), fix or skip it, and resend. If partial loads are acceptable, it can validate rows before sending or load in smaller batches.

3. `CREATE TABLE coupons (code text UNIQUE, discount integer CHECK (discount BETWEEN 1 AND 50));` Which of these inserts succeed: `('SPRING', 10)`, `(NULL, 20)`, `(NULL, 30)`, `('SPRING', 15)`, `('BIG', NULL)`?

> [!TIP]
> **Answer:** `('SPRING', 10)` succeeds. Both `NULL` codes succeed, because `UNIQUE` treats `NULL`s as distinct. `('SPRING', 15)` fails with a unique violation. `('BIG', NULL)` succeeds, because `CHECK` passes when the expression is unknown. Add `NOT NULL` to both columns if those rows are not acceptable.

## Recap

- Name the columns in every `INSERT`; use multi-row `VALUES` and `INSERT ... SELECT` for bulk writes.
- `RETURNING` hands back changed rows in the same round trip (PostgreSQL, SQLite 3.35+; not MySQL).
- `UPDATE` and `DELETE` change every matching row: test the `WHERE`, use a transaction, check the count.
- Put the decision inside the write: `UPDATE ... WHERE stock >= n` prevents oversell.
- Use a `UNIQUE` constraint plus `INSERT ... ON CONFLICT` instead of check-then-insert.
- `NOT NULL`, `CHECK`, `UNIQUE`, primary and foreign keys guard every writer; `CHECK` passes on `NULL`.
- A failed constraint undoes the whole statement; in PostgreSQL the transaction must be rolled back.
- Choose foreign key actions on purpose: `RESTRICT` for business records, `CASCADE` for true dependants.

## Further reading

- [PostgreSQL: Constraints](https://www.postgresql.org/docs/current/ddl-constraints.html): every constraint type, `NULL` handling and foreign key actions.
- [PostgreSQL: INSERT](https://www.postgresql.org/docs/current/sql-insert.html): `ON CONFLICT`, conflict targets and `EXCLUDED` in full.
- [PostgreSQL: Returning Data from Modified Rows](https://www.postgresql.org/docs/current/dml-returning.html): `RETURNING` for `INSERT`, `UPDATE` and `DELETE`.
- [SQLite: UPSERT](https://www.sqlite.org/lang_upsert.html): SQLite's version of `ON CONFLICT` and how it differs.
- [SQLite: Foreign Key Support](https://www.sqlite.org/foreignkeys.html): why foreign keys are off by default and how to enable them.
- [CMU 15-445/645 Database Systems](https://15445.courses.cs.cmu.edu/): optional lectures on how engines enforce constraints and run updates.
