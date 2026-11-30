---
title: "Normalization and denormalization"
slug: "07-normalization-and-denormalization"
number: 7
module: "schema-design"
summary: "Use functional dependencies to find redundancy, decompose a table step by step from 1NF to 3NF and BCNF, and denormalize on purpose with a plan to keep the copies in sync."
objectives:
  - "Spot update, insert and delete anomalies and trace them to functional dependencies"
  - "Normalize a table to third normal form and BCNF with a lossless decomposition"
  - "Denormalize deliberately with a written plan to keep copies in sync"
prerequisites: ["06-data-modeling"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "A Relational Model of Data for Large Shared Data Banks (Codd, CACM 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "Database System Concepts (Silberschatz, Korth and Sudarshan), companion site"
    url: "https://db-book.com/"
  - title: "PostgreSQL documentation: Materialized Views"
    url: "https://www.postgresql.org/docs/current/rules-materializedviews.html"
  - title: "PostgreSQL documentation: REFRESH MATERIALIZED VIEW"
    url: "https://www.postgresql.org/docs/current/sql-refreshmaterializedview.html"
  - title: "PostgreSQL documentation: Trigger Functions (PL/pgSQL)"
    url: "https://www.postgresql.org/docs/current/plpgsql-trigger.html"
---

## Why this matters

An online shop exports its orders into a single wide table because "joins are slow". Each row is one product on one order, and it carries everything: order date, customer name, customer city, product name and price.

The table has 3 million rows. One customer, Asha, has placed 220 orders with an average of 3 lines each, so her name and city appear on about 660 rows.

Asha moves from Pune to Mumbai. Support runs:

```sql
UPDATE order_flat SET customer_city = 'Mumbai'
WHERE customer_id = 7 AND order_date > '2026-01-01';
```

The `WHERE` clause was meant to be about something else, and only 410 of the 660 rows change. Now the table says Asha lives in two cities. Every report that groups by city counts her twice. Nothing failed, no constraint fired, and nobody noticed for a month.

That is an **update anomaly**: the same fact stored in many places, changed in some of them. The wide table also has two siblings:

- **Insert anomaly:** you cannot record a new product until someone orders it, because every row needs an order.
- **Delete anomaly:** delete the only order for the webcam, and you lose the fact that the webcam costs 52.00.

**Normalization** is a method for finding which facts are stored more than once and splitting the table so each fact lives in exactly one row. It is based on **functional dependencies**, which you can reason about on paper and test against real data with a `GROUP BY` query.

## Mental model

Think of every table as a set of facts, and of each fact as a sentence: "customer 7 lives in Pune", "order 1001 was placed on 2 May". A table is well designed when each sentence is written down once.

A **functional dependency** is the grammar of those sentences. `customer_id → customer_city` says: if you know the customer, you know the city. If that column pair lives in a table whose key is something else, the same sentence gets copied onto every row that mentions the customer.

```mermaid
flowchart LR
    K["Key: order_id, product_id"] --> Q["qty, unit_price"]
    O["order_id"] --> D["order_date"]
    O --> C["customer_id"]
    C --> N["customer_name, city"]
    P["product_id"] --> PN["product_name"]
```

Notice that only one arrow leaves the full key. The others leave a part of the key (`order_id`, `product_id`) or a non-key column (`customer_id`). Each of those arrows marks a fact that gets repeated, and each one will become its own table.

## Functional dependencies and keys

### What a dependency says

Write `X → Y` ("X determines Y") when any two rows that agree on the columns in X must also agree on the columns in Y. It is a rule about the business, not about the current data. Today's data can only disprove a dependency, never prove it.

For the shop:

| Dependency | Business rule |
|---|---|
| `order_id → order_date, customer_id` | An order is placed once, by one customer |
| `customer_id → customer_name, customer_city` | A customer has one name and one current city |
| `product_id → product_name` | A product has one name |
| `order_id, product_id → qty, unit_price` | Each line has its own quantity and price paid |

Notice that `unit_price` depends on the order line, not on the product. The price paid on 2 May is a fact about that sale. The product's current list price is a different fact, and it belongs on the product.

You can test a suspected dependency against existing data. This query returns every customer that breaks `customer_id → customer_city`:

```sql
SELECT customer_id
FROM order_flat
GROUP BY customer_id
HAVING count(DISTINCT customer_city) > 1;
```

After Asha's half-finished update it returns customer 7. This works unchanged in SQLite and MySQL too.

### Keys in dependency terms

A **superkey** is any set of columns that determines every other column. A **candidate key** is a minimal superkey: remove any column and it stops being a key. In `order_flat` the candidate key is `(order_id, product_id)`, assuming each product appears at most once per order.

A column that belongs to any candidate key is called **prime**. Non-prime columns are the ones normalization worries about.

Two more ideas you need:

- A **partial dependency** is one where a non-prime column depends on only part of a candidate key, such as `order_id → order_date`.
- A **transitive dependency** is one where a non-prime column depends on the key only through another non-prime column, such as `order_id → customer_id → customer_city`.

## The normal forms, one step at a time

Edgar Codd introduced the relational model and first normal form in 1970, then second and third normal forms in 1971. Boyce-Codd normal form followed in 1974. Each form removes one kind of dependency problem.

### First normal form (1NF)

A table is in **1NF** when every column holds a single value, and there are no repeating groups such as `item1`, `item2`, `item3` or a comma-separated list. The weekend ticketing app in lesson 06 broke 1NF with its `attendees` string.

`order_flat` is already in 1NF: one product per row, one value per cell. It is still full of redundancy, which is why 1NF alone is not enough.

### Second normal form (2NF)

A table is in **2NF** when it is in 1NF and no non-prime column has a partial dependency on a candidate key.

`order_date` and `customer_id` depend on `order_id` alone, which is half of the key. So does everything that hangs off `customer_id`. `product_name` depends on `product_id` alone. All of these are partial dependencies.

The fix is to move each partial dependency into a table keyed by the part it depends on:

- `order (order_id, order_date, customer_id, customer_name, customer_city)`
- `product (product_id, product_name)`
- `order_line (order_id, product_id, qty, unit_price)`

A table whose key is a single column cannot have a partial dependency, so it is automatically in 2NF if it is in 1NF.

### Third normal form (3NF)

A table is in **3NF** when it is in 2NF and no non-prime column depends transitively on a key. The precise version: for every non-trivial dependency `X → A`, either X is a superkey or A is prime.

The new `order` table still breaks this. Its key is `order_id`, but `customer_name` and `customer_city` depend on `customer_id`, which is not a key of `order`. Asha's city would still be copied onto each of her 220 orders.

Split again:

- `customer (customer_id, customer_name, customer_city)`
- `order (order_id, order_date, customer_id)`

```anim
{
  "type": "table",
  "title": "Splitting order_flat into 3NF",
  "columns": ["Table", "Columns", "Key", "Form"],
  "frames": [
    { "rows": [["order_flat", "order, date, customer, name, city, product, pname, qty, price", "order_id, product_id", "1NF"]], "highlight": [[0, 3]], "caption": "Start with one wide table in 1NF, keyed by order and product." },
    { "rows": [["order_flat", "order, date, customer, name, city, product, pname, qty, price", "order_id, product_id", "1NF"], ["product", "product_id, product_name", "product_id", "3NF"]], "highlight": [[1, 0]], "caption": "product_id determines the name, a partial dependency, so product moves out." },
    { "rows": [["order", "order_id, date, customer_id, name, city", "order_id", "2NF"], ["product", "product_id, product_name", "product_id", "3NF"], ["order_line", "order_id, product_id, qty, unit_price", "order_id, product_id", "3NF"]], "highlight": [[0, 0], [2, 0]], "caption": "order_id alone determines date and customer, so order moves out too." },
    { "rows": [["order", "order_id, date, customer_id", "order_id", "3NF"], ["customer", "customer_id, name, city", "customer_id", "3NF"], ["product", "product_id, product_name", "product_id", "3NF"], ["order_line", "order_id, product_id, qty, unit_price", "order_id, product_id", "3NF"]], "highlight": [[1, 0]], "caption": "customer_id determines name and city transitively, so customer gets its own table." },
    { "rows": [["order", "order_id, date, customer_id", "order_id", "3NF"], ["customer", "customer_id, name, city", "customer_id", "3NF"], ["product", "product_id, product_name", "product_id", "3NF"], ["order_line", "order_id, product_id, qty, unit_price", "order_id, product_id", "3NF"]], "highlightRows": [0, 1, 2, 3], "caption": "Four tables, each fact stored once; Asha's city now lives in one row." }
  ]
}
```

Notice that each split followed exactly one arrow from the mental model diagram. The decomposition is not guesswork: find a dependency whose left side is not a key, and give it its own table.

### Lossless decomposition

Splitting is only safe if joining the pieces gives back exactly the original rows, no more and no fewer. This property is called a **lossless join**. The rule that guarantees it, known as Heath's theorem: when you split a table into two, the columns they share must be a key of at least one of the two pieces.

Each split above shares one column that is the key of the new table (`product_id`, `order_id`, `customer_id`), so each split is lossless. You can check it on real data. Both of these queries return zero rows for the shop data:

```sql
SELECT * FROM order_flat
EXCEPT
SELECT o.order_id, o.order_date, c.customer_id, c.name, c.city,
       p.product_id, p.name, l.unit_price, l.qty
FROM order_line l
JOIN "order"  o USING (order_id)
JOIN customer c USING (customer_id)
JOIN product  p USING (product_id);
-- and the same query with the two halves swapped
```

`order` is a reserved word, so it needs double quotes in PostgreSQL and SQLite, and backticks in MySQL. Many teams name the table `orders` to avoid this.

### Boyce-Codd normal form (BCNF)

3NF has a loophole: it allows `X → A` when A is prime, even if X is not a key. **BCNF** closes it: for every non-trivial dependency `X → Y`, X must be a superkey. No exceptions.

The loophole only matters when a table has overlapping candidate keys, so most 3NF tables are already in BCNF. The classic case looks like this. A tutoring centre has these rules:

- Each tutor teaches exactly one subject: `tutor → subject`.
- A student has one tutor per subject: `student, subject → tutor`.

In `tutoring (student, subject, tutor)` the candidate keys are `(student, subject)` and `(student, tutor)`. Every column is prime, so the table is in 3NF. But `tutor → subject` has a left side that is not a superkey, so it is not in BCNF. The symptom: if tutor Mei switches from maths to physics, you must update every row for every one of her students.

The BCNF decomposition is `tutor (tutor, subject)` and `student_tutor (student, tutor)`. It is lossless, because the shared column `tutor` is the key of `tutor`. But it loses something: the rule "one tutor per subject per student" now spans two tables, and no key or unique constraint can enforce it. Sam can be given both Mei and Raj, who both teach maths.

```mermaid
flowchart TD
    T3["tutoring: student, subject, tutor"] -->|"3NF, not BCNF"| Q{"Split?"}
    Q -->|"yes"| B1["tutor: tutor, subject"]
    Q -->|"yes"| B2["student_tutor: student, tutor"]
    Q -->|"no"| K["Keep 3NF table, accept redundancy"]
    B1 --> L["Lossless, but loses a constraint"]
    B2 --> L
    K --> P["Keeps the constraint as a primary key"]
```

Notice the fork. BCNF removes all dependency-based redundancy but cannot always preserve every dependency as a constraint. 3NF can always preserve them. That is why textbooks treat 3NF as the usual target and BCNF as the goal when it does not cost a constraint.

### Beyond BCNF

Fourth and fifth normal forms deal with **multivalued** and **join dependencies**: for example a table `(employee, skill, language)` where skills and languages are independent lists, so every skill is paired with every language. The fix is again to split into `(employee, skill)` and `(employee, language)`. If you model entities and relationships carefully as in lesson 06, such tables rarely appear.

## Denormalization on purpose

A normalized schema stores each fact once, which makes writes safe and simple. Reads sometimes pay for it with joins and aggregates. **Denormalization** is the decision to store a derived or copied value so that a read becomes cheaper.

Denormalization is not "not having normalized". It starts from a normalized design, adds a specific copy for a specific query, and comes with a plan to keep the copy correct.

### Common deliberate copies

| Copy | Example | Read it saves |
|---|---|---|
| Counter cache | `event.tickets_sold` | `count(*)` over millions of tickets on every page view |
| Copied attribute | `order_line.product_name` at sale time | A join, and it preserves history |
| Summary table | Daily revenue per store | Scanning a day's order lines for each report |
| Materialized view | Revenue per customer | Re-running a heavy aggregate |
| Document snapshot | Order as JSON for the receipt page | Five joins on a hot page |

Some of these are not really denormalization. A copied `product_name` on an order line records what the customer saw at the time, which is a fact about the sale. If the product is renamed later, the old order must not change. Ask "is this the same fact, or a different fact at a different time?" before you call it redundant.

### Ways to keep copies in sync

Each copy needs exactly one of these mechanisms, chosen up front:

```mermaid
flowchart LR
    W["Write to source"] --> T1["Same transaction"]
    W --> T2["Trigger"]
    W --> T3["Outbox or change stream"]
    S["Schedule"] --> T4["Refresh materialized view"]
    S --> T5["Reconciliation job"]
    T1 --> C["Copy"]
    T2 --> C
    T3 --> C
    T4 --> C
    T5 --> C
```

Notice that the left side splits into two families: copies updated as part of the write, which are always fresh, and copies rebuilt on a schedule, which are stale by up to one interval.

- **Same transaction in application code.** `INSERT` the ticket and `UPDATE event SET tickets_sold = tickets_sold + 1` in one transaction. Always consistent, but every write path must remember to do it.
- **Trigger.** The database does the same update for every write path, including ad-hoc SQL. The cost is hidden work on every write and a hot row: every ticket sale for one event updates the same `event` row, so concurrent sales queue on its row lock.
- **Asynchronous via an outbox or change stream.** The write records an event; a worker updates the copy later. Scales well, but the copy is eventually consistent and can lag by seconds.
- **Materialized view.** In PostgreSQL, `CREATE MATERIALIZED VIEW` stores a query's result, and `REFRESH MATERIALIZED VIEW` recomputes it. With a unique index on the view, `REFRESH ... CONCURRENTLY` lets readers keep reading during the refresh. It recomputes the whole query each time; PostgreSQL has no built-in incremental refresh.
- **Reconciliation job.** Whatever the main mechanism, a nightly job that recomputes the copy and reports differences catches the bugs the other mechanisms miss.

```sql
CREATE MATERIALIZED VIEW customer_revenue AS
SELECT o.customer_id, sum(l.unit_price * l.qty) AS revenue
FROM "order" o
JOIN order_line l USING (order_id)
GROUP BY o.customer_id;

CREATE UNIQUE INDEX ON customer_revenue (customer_id);
REFRESH MATERIALIZED VIEW CONCURRENTLY customer_revenue;
```

SQLite and MySQL have no materialized views. The equivalent is an ordinary summary table that a scheduled job or triggers keep up to date.

## Worked example

A ticketing app shows "312 of 500 sold" on every event page. Here is the decision, step by step, with illustrative numbers.

**Step 1: measure the normalized read.** The page runs `SELECT count(*) FROM ticket WHERE event_id = $1`. With an index on `ticket (event_id)` and a popular event of 50,000 tickets, the count reads about 50,000 index entries. Event pages get 2,000 views per second at peak. That is 100 million index entries read per second for one number.

**Step 2: list the copy and its source.** Copy: `event.tickets_sold`. Source of truth: the rows in `ticket`. Allowed staleness: product says the number may lag by a few seconds, but the checkout must never oversell.

**Step 3: pick the sync mechanism.** Checkout correctness uses the source of truth (count or a quota check inside the purchase transaction), so the page counter can be eventual. But a hot event sells 200 tickets per second during a launch. A trigger that updates one `event` row 200 times per second serializes those purchases on the row lock. Instead:

- Purchases insert into `ticket` only.
- A worker reads new tickets every 2 seconds and runs one `UPDATE event SET tickets_sold = tickets_sold + n` per event.
- At 200 sales per second, that is 1 update per event every 2 seconds instead of 200 per second.

**Step 4: add reconciliation.** Nightly, recompute `count(*)` per event and compare with `tickets_sold`. Log and fix any difference. Without this step, a worker bug can leave the counter wrong forever.

**Step 5: write it down.** Next to the column, record the source, mechanism, allowed staleness and owner, for example as a column comment: `COMMENT ON COLUMN event.tickets_sold IS 'Copy of count(ticket); worker every 2 s; nightly reconcile'`.

```anim
{
  "type": "bars",
  "title": "Rows touched per second for the sold counter",
  "unit": "rows/s",
  "frames": [
    { "bars": [{ "label": "count(*) reads", "value": 100000000 }], "caption": "Counting on every view reads about 100 million index entries per second." },
    { "bars": [{ "label": "count(*) reads", "value": 100000000 }, { "label": "Cached reads", "value": 2000 }], "highlight": ["Cached reads"], "caption": "Reading a stored counter touches one row per view: 2,000 per second." },
    { "bars": [{ "label": "Cached reads", "value": 2000 }, { "label": "Trigger updates", "value": 200 }, { "label": "Batched updates", "value": 0.5 }], "highlight": ["Batched updates"], "caption": "Batching drops writes to the hot event row from 200 to 0.5 per second." }
  ]
}
```

Notice the two costs moving in opposite directions. The copy removes almost all the read work. Batching keeps the write side from turning one hot row into a queue.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| 3NF | Every fact once, all dependencies enforceable | More joins | The default for transactional data |
| BCNF | No dependency-based redundancy at all | May lose a constraint across tables | Overlapping keys cause real update pain |
| Copy kept in the same transaction | Always consistent | Every write path must do it | Few write paths, low write contention |
| Copy kept by trigger | Consistent for all writers | Hidden write cost, hot-row locking | Many write paths, moderate write rate |
| Copy kept asynchronously | Cheap writes, scales | Stale for seconds, needs a worker | High write rate, staleness acceptable |
| Materialized view | One statement to define, easy to rebuild | Full recompute per refresh | Heavy aggregates that can lag minutes |

Failure modes:

- **Silent drift.** A copy updated by application code goes wrong when someone adds a new write path, such as an admin bulk import, that forgets the update. Reconciliation is the only reliable detector.
- **Hot rows.** Counters updated per write turn one row into a lock queue. Batch the updates, or keep several counter rows per entity and sum them on read.
- **Over-normalizing values.** Splitting `country_name` into a lookup table is fine. Splitting a timestamp into date and time tables is not normalization; it only adds joins.

## Common mistakes

- **Treating normalization as a checklist of forms:** reciting 1NF to 3NF without naming the dependency each split removes. Write the dependencies first; the tables follow from them.
- **Calling every copy redundant:** the price on an order line is a historical fact, not a duplicate of the product price. Overwriting it from the product table corrupts past orders.
- **Denormalizing before measuring:** a join on indexed keys over a few thousand rows is cheap. Add a copy only when a measured query is too slow and a simpler index does not fix it.
- **Adding a copy without a sync plan:** if nobody can say what updates `tickets_sold`, it will be wrong within a month. Record the source, mechanism, staleness and a reconciliation job.
- **Updating counters with a trigger on a hot entity:** 200 inserts per second for one event serialize on one row lock. Batch or shard the counter.
- **Splitting for BCNF without noticing the lost constraint:** after the split, nothing stops a student getting two tutors for one subject. Keep the 3NF table or add a check in the write path.

## In an interview

Normalization usually comes up in two ways: "what is wrong with this table?" and "would you denormalize here?" Interviewers want to see that you reason from dependencies and from measured read and write patterns, not from slogans.

A strong answer names the anomaly, states the dependency that causes it, proposes the split, and checks that the split is lossless. For denormalization it names the query being sped up, the source of truth, the sync mechanism, the allowed staleness and how drift is detected.

Likely follow-ups:

- **"What is the difference between 3NF and BCNF?"** 3NF allows `X → A` when A is part of a candidate key; BCNF does not. They differ only with overlapping candidate keys, and BCNF may lose a dependency you could otherwise enforce with a key.
- **"Is a JSON column a 1NF violation?"** Only if you query or constrain the inside of it as if it were several values. A JSON document treated as one opaque value is fine; a JSON list of foreign keys is a repeating group.
- **"How do you keep a denormalized counter correct under heavy writes?"** Update it asynchronously in batches, or split it into several sub-counters, and run a reconciliation job that recomputes it from the source.

## Practice

1. A table `enrolment (student_id, course_id, student_email, course_title, grade)` has key `(student_id, course_id)`. Name each partial dependency and give the 3NF decomposition.

> [!TIP]
> **Answer:** `student_id → student_email` and `course_id → course_title` are partial dependencies on the composite key. Decompose into `student (student_id, student_email)`, `course (course_id, course_title)` and `enrolment (student_id, course_id, grade)`. Each split shares a column that is the key of the new table, so it is lossless.

2. `shipment (shipment_id, warehouse_id, warehouse_city, carrier)` has key `shipment_id`. Which normal form does it violate, and why?

> [!TIP]
> **Answer:** It is in 2NF, because the key is a single column. It violates 3NF, because `shipment_id → warehouse_id → warehouse_city` is transitive: `warehouse_city` depends on a non-key column. Move `warehouse_city` into `warehouse (warehouse_id, warehouse_city)`.

3. A dashboard shows total revenue per store for the current month and may lag by 10 minutes. Order lines are inserted at 300 per second. Choose a sync mechanism for a `store_month_revenue` copy.

> [!TIP]
> **Answer:** A scheduled rebuild fits: a materialized view refreshed every 10 minutes (PostgreSQL), or a summary table updated by a job that adds the last 10 minutes of lines. A trigger would add work to 300 inserts per second and contend on one row per store. Add a nightly reconciliation that recomputes the month from order lines.

## Recap

- Redundancy causes update, insert and delete anomalies; functional dependencies show exactly where it comes from.
- `X → Y` means rows that agree on X agree on Y. It is a business rule; data can only disprove it.
- 1NF: single values. 2NF: no partial dependencies. 3NF: no transitive dependencies. BCNF: every determinant is a superkey.
- Split along one dependency at a time, and keep each split lossless by sharing a key.
- BCNF can cost an enforceable constraint; 3NF never does.
- Denormalize from a normalized design, for a measured query, with a named sync mechanism and a reconciliation job.

## Further reading

- [A Relational Model of Data for Large Shared Data Banks (Codd, 1970)](https://dl.acm.org/doi/10.1145/362384.362685): the paper that started the relational model and introduced normalization.
- [Database System Concepts companion site](https://db-book.com/): the textbook's relational design chapter covers functional dependencies, closures, BCNF and 3NF decomposition algorithms.
- [PostgreSQL documentation: Materialized Views](https://www.postgresql.org/docs/current/rules-materializedviews.html): how materialized views store results and when to refresh them.
- [PostgreSQL documentation: REFRESH MATERIALIZED VIEW](https://www.postgresql.org/docs/current/sql-refreshmaterializedview.html): the `CONCURRENTLY` option and its unique-index requirement.
- [PostgreSQL documentation: Trigger Functions](https://www.postgresql.org/docs/current/plpgsql-trigger.html): writing triggers that maintain derived values.
