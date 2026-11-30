---
title: "Design an e-commerce database schema"
slug: "01-e-commerce-schema"
number: 1
level: "beginner"
summary: "Model products, variants, carts, orders, payments and inventory so that prices stay as the customer saw them and stock never goes below zero."
afterLesson: "09-common-modeling-patterns"
estimatedMinutes: 45
status: "review"
sources:
  - title: "PostgreSQL documentation: constraints"
    url: "https://www.postgresql.org/docs/current/ddl-constraints.html"
  - title: "PostgreSQL documentation: numeric types"
    url: "https://www.postgresql.org/docs/current/datatype-numeric.html"
  - title: "PostgreSQL documentation: JSON types"
    url: "https://www.postgresql.org/docs/current/datatype-json.html"
  - title: "PostgreSQL documentation: partial indexes"
    url: "https://www.postgresql.org/docs/current/indexes-partial.html"
  - title: "PostgreSQL documentation: transaction isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
---

## The problem

A small clothing brand sells online. Today it runs on a hosted shop plugin, and it wants its own backend so it can add wholesale prices, more warehouses and its own checkout. You are asked to design the database.

At first this looks like a beginner exercise: products, customers, orders. The hard part hides in three questions that a careless schema gets wrong.

1. **What did the customer pay?** A T-shirt costs $20 today. Next week the price changes to $25. An order placed today must still say $20, forever, in the invoice, the refund and the tax report.
2. **What exactly did they buy?** "T-shirt" is not something you can ship. "T-shirt, blue, size M" is. The thing you price and count in stock is a variant, not a product.
3. **Is it in stock?** Two people check out the last blue M at the same moment. Exactly one of them should get it.

A schema that stores the price only on the product, has no variant table, or checks stock with a `SELECT` followed by an `UPDATE` will look fine in testing and fail in production. This case study builds a schema that gets all three right, using constraints in the database rather than hope in the application.

## Requirements

### Functional

- A catalog of products. Each product has one or more **variants** (size, colour) with their own SKU, price and stock.
- Products belong to one or more categories. Categories form a tree (Men > Tops > T-shirts).
- Customers have accounts, addresses and an order history. Guests can build a cart.
- A **cart** holds variants and quantities. It does not hold prices: the price is read when the customer checks out.
- **Checkout** turns a cart into an order. It reserves stock, freezes prices and records the shipping address as it was at the time.
- An order moves through states: pending payment, paid, shipped, delivered, cancelled, refunded. Every change is recorded.
- Payments come from an external payment provider. Its callbacks may arrive twice or out of order.

### Non-functional

- **Correctness first.** Never sell stock you do not have. Never change the price of a placed order. Never create two orders from one checkout click.
- Catalog reads are frequent and must be fast (p99 under 50 ms at the database). Writes are rare but must be safe.
- Order data is kept for at least 7 years for accounting. Assume this retention rule; check your own legal requirements.
- One region, one currency per order. Multiple currencies are possible later.

### Out of scope

Search ranking, recommendations, promotions engine details, shipping-rate calculation and the payment provider itself. We store the results of those systems, not their logic.

## Estimates

All numbers here are illustrative assumptions for a mid-sized store. The point is the method and the order of magnitude.

**Catalog**

- 50,000 products, about 4 variants each: **200,000 variants**.
- A product row with a description and attributes averages about 1 KB: 50,000 × 1 KB ≈ **50 MB**.
- A variant row is about 150 bytes: 200,000 × 150 B ≈ **30 MB**.
- Inventory is one row per variant, about 60 bytes: **12 MB**.

The whole catalog fits in memory many times over.

**Customers and orders**

- 2,000,000 customers at about 200 bytes: **400 MB**.
- 20,000 orders per day on average: 20,000 × 365 ≈ **7.3 million orders per year**.
- An order row, including a JSON copy of the shipping address, is about 300 bytes: 7.3 M × 300 B ≈ **2.2 GB per year**.
- 2.5 items per order: 18 M order items per year × 120 B ≈ **2.2 GB per year**.
- About 4 status events per order: 29 M rows × 80 B ≈ **2.3 GB per year**.
- Payments, about 1.1 per order: 8 M rows × 150 B ≈ **1.2 GB per year**.

That is about 8 GB of table data per year. Indexes typically add 30% to 100% on top; call it **12 to 16 GB per year**, or under 100 GB after 7 years. One database server holds this comfortably.

**Traffic**

- 1 million visits a day, 10 page views each: 10 M page views per day ≈ **116 per second** on average. Peaks during a sale might be 5×: about **600 page views per second**.
- About 3 catalog queries per page view: **1,800 read queries per second** at peak, most of which a cache can absorb.
- Add-to-cart: about 5% of page views, 500,000 per day ≈ **6 writes per second**, perhaps 30 per second at peak.
- Checkout: 20,000 per day is only 0.23 per second on average. A launch might squeeze a day's orders into an hour: 20,000 / 3,600 ≈ **6 checkouts per second**, with short bursts of **50 per second** on one popular item.

The conclusion matters more than the numbers. **This is not a scale problem.** A single PostgreSQL primary handles the load. The design effort goes into correctness: money, history and stock.

## API

The application talks to the database through a small set of queries and transactions. Listing them first keeps the schema honest: every index below exists because one of these needs it.

| # | Operation | Kind | Frequency |
|---|---|---|---|
| Q1 | Product page: product, its active variants, price and available stock | read | very high |
| Q2 | Category page: active products in a category, newest first, paginated | read | very high |
| Q3 | Add to cart or change quantity | write, single row upsert | medium |
| Q4 | View cart with current prices | read | medium |
| T1 | Checkout: reserve stock, create order and items, close cart | transaction | low, bursty |
| T2 | Payment callback: record payment, move order to paid | transaction | low |
| T3 | Ship: decrement on-hand stock and reserved stock, move order to shipped | transaction | low |
| Q5 | Order history for a customer, newest first | read | medium |
| T4 | Admin price change, with history | transaction | rare |

Here are the most important ones in SQL. Parameters are written `$1`, `$2` as in a prepared statement.

```sql
-- Q1: product page
SELECT p.id, p.name, p.description, v.id AS variant_id, v.sku, v.options,
       v.price_cents, v.currency, i.on_hand - i.reserved AS available
FROM products p
JOIN product_variants v ON v.product_id = p.id AND v.is_active
JOIN inventory i ON i.variant_id = v.id
WHERE p.slug = $1 AND p.status = 'active';

-- Q3: add to cart (insert, or add to the existing quantity)
INSERT INTO cart_items (cart_id, variant_id, quantity)
VALUES ($1, $2, $3)
ON CONFLICT (cart_id, variant_id)
DO UPDATE SET quantity = cart_items.quantity + EXCLUDED.quantity;

-- Q5: order history, keyset pagination
SELECT id, status, total_cents, currency, placed_at
FROM orders
WHERE customer_id = $1 AND (placed_at, id) < ($2, $3)
ORDER BY placed_at DESC, id DESC
LIMIT 20;
```

Q3 relies on the `cart_items` primary key `(cart_id, variant_id)` for `ON CONFLICT`. Q5 uses keyset pagination, so page 50 costs the same as page 1. The checkout transaction T1 gets its own deep dive below.

## Data model

Here is the shape before the DDL. Each box is a table; the arrows point from the child to the parent it references.

```mermaid
flowchart LR
    CAT[categories] --> CAT
    PC[product_categories] --> CAT
    PC --> P[products]
    V[product_variants] --> P
    INV[inventory] --> V
    CI[cart_items] --> V
    CI --> C[carts]
    OI[order_items] --> V
    OI --> O[orders]
    PAY[payments] --> O
    EV[order_events] --> O
```

Notice that `inventory`, `cart_items` and `order_items` all point at variants, not products. The variant is the unit you sell, price and count.

The full DDL for PostgreSQL follows. It was tested on PostgreSQL 10 and uses nothing newer, so it runs on any supported version.

```sql
CREATE TABLE customers (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email       text NOT NULL,
  full_name   text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
-- One account per email, ignoring case.
CREATE UNIQUE INDEX customers_email_key ON customers (lower(email));

CREATE TABLE addresses (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id  bigint NOT NULL REFERENCES customers (id) ON DELETE CASCADE,
  line1        text NOT NULL,
  line2        text,
  city         text NOT NULL,
  region       text,
  postal_code  text NOT NULL,
  country_code char(2) NOT NULL
);
CREATE INDEX addresses_customer_idx ON addresses (customer_id);

CREATE TABLE categories (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  parent_id  bigint REFERENCES categories (id),
  slug       text NOT NULL UNIQUE,
  name       text NOT NULL,
  CHECK (parent_id <> id)
);
CREATE INDEX categories_parent_idx ON categories (parent_id);

CREATE TABLE products (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  slug        text NOT NULL UNIQUE,
  name        text NOT NULL,
  description text NOT NULL DEFAULT '',
  status      text NOT NULL DEFAULT 'draft'
              CHECK (status IN ('draft', 'active', 'archived')),
  attributes  jsonb NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE product_categories (
  category_id bigint NOT NULL REFERENCES categories (id),
  product_id  bigint NOT NULL REFERENCES products (id) ON DELETE CASCADE,
  PRIMARY KEY (category_id, product_id)
);
CREATE INDEX product_categories_product_idx ON product_categories (product_id);

CREATE TABLE product_variants (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  product_id  bigint NOT NULL REFERENCES products (id),
  sku         text NOT NULL UNIQUE,
  options     jsonb NOT NULL DEFAULT '{}',   -- {"size": "M", "colour": "blue"}
  price_cents bigint NOT NULL CHECK (price_cents >= 0),
  currency    char(3) NOT NULL,              -- ISO 4217 code, e.g. 'USD'
  is_active   boolean NOT NULL DEFAULT true
);
CREATE INDEX product_variants_product_idx ON product_variants (product_id);

CREATE TABLE price_history (
  variant_id  bigint NOT NULL REFERENCES product_variants (id),
  valid_from  timestamptz NOT NULL,
  price_cents bigint NOT NULL CHECK (price_cents >= 0),
  currency    char(3) NOT NULL,
  changed_by  text NOT NULL,
  PRIMARY KEY (variant_id, valid_from)
);

CREATE TABLE inventory (
  variant_id bigint PRIMARY KEY REFERENCES product_variants (id),
  on_hand    integer NOT NULL CHECK (on_hand >= 0),
  reserved   integer NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (reserved <= on_hand)
);

CREATE TABLE carts (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id bigint REFERENCES customers (id),   -- NULL for a guest cart
  status      text NOT NULL DEFAULT 'open'
              CHECK (status IN ('open', 'converted', 'abandoned')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);
-- At most one open cart per signed-in customer.
CREATE UNIQUE INDEX carts_one_open_per_customer
  ON carts (customer_id) WHERE status = 'open';
-- Lets a cleanup job find stale open carts without scanning closed ones.
CREATE INDEX carts_open_updated_idx ON carts (updated_at) WHERE status = 'open';

CREATE TABLE cart_items (
  cart_id    bigint NOT NULL REFERENCES carts (id) ON DELETE CASCADE,
  variant_id bigint NOT NULL REFERENCES product_variants (id),
  quantity   integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
  added_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (cart_id, variant_id)
);

CREATE TABLE orders (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id      bigint NOT NULL REFERENCES customers (id),
  idempotency_key  text NOT NULL UNIQUE,
  status           text NOT NULL DEFAULT 'pending_payment'
                   CHECK (status IN ('pending_payment', 'paid', 'shipped',
                                     'delivered', 'cancelled', 'refunded')),
  currency         char(3) NOT NULL,
  subtotal_cents   bigint NOT NULL CHECK (subtotal_cents >= 0),
  shipping_cents   bigint NOT NULL DEFAULT 0 CHECK (shipping_cents >= 0),
  tax_cents        bigint NOT NULL DEFAULT 0 CHECK (tax_cents >= 0),
  discount_cents   bigint NOT NULL DEFAULT 0 CHECK (discount_cents >= 0),
  total_cents      bigint NOT NULL,
  shipping_address jsonb NOT NULL,   -- a copy, frozen at checkout
  placed_at        timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK (total_cents = subtotal_cents + shipping_cents + tax_cents - discount_cents),
  CHECK (total_cents >= 0)
);
CREATE INDEX orders_customer_placed_idx ON orders (customer_id, placed_at DESC, id DESC);
CREATE INDEX orders_open_status_idx ON orders (status, placed_at)
  WHERE status IN ('pending_payment', 'paid');

CREATE TABLE order_items (
  order_id         bigint NOT NULL REFERENCES orders (id),
  line_no          smallint NOT NULL CHECK (line_no > 0),
  variant_id       bigint NOT NULL REFERENCES product_variants (id),
  sku              text NOT NULL,     -- copied at checkout
  product_name     text NOT NULL,     -- copied at checkout
  unit_price_cents bigint NOT NULL CHECK (unit_price_cents >= 0),
  quantity         integer NOT NULL CHECK (quantity > 0),
  line_total_cents bigint NOT NULL,
  PRIMARY KEY (order_id, line_no),
  CHECK (line_total_cents = unit_price_cents * quantity)
);
CREATE INDEX order_items_variant_idx ON order_items (variant_id);

CREATE TABLE payments (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id     bigint NOT NULL REFERENCES orders (id),
  provider     text NOT NULL,
  provider_ref text NOT NULL,
  status       text NOT NULL
               CHECK (status IN ('authorized', 'captured', 'failed', 'refunded')),
  amount_cents bigint NOT NULL CHECK (amount_cents > 0),
  currency     char(3) NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (provider, provider_ref)
);
CREATE INDEX payments_order_idx ON payments (order_id);

CREATE TABLE order_events (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id    bigint NOT NULL REFERENCES orders (id),
  from_status text,
  to_status   text NOT NULL,
  actor       text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX order_events_order_idx ON order_events (order_id, created_at);
```

A few choices deserve a sentence each.

- **Money is `bigint` cents plus a currency code.** Floating-point types cannot represent 0.10 exactly, so sums drift. `numeric` would also be correct; integer cents are smaller and faster, and they force you to decide rounding explicitly. Currencies with three decimal places need a minor-unit table, which we leave out.
- **Every foreign key column that you filter or join on has an index.** PostgreSQL does not create indexes on referencing columns automatically. Without `payments_order_idx`, both "payments for order 123" and deleting an order would scan the whole payments table.
- **Status columns use `CHECK ... IN (...)`** rather than a PostgreSQL enum type. Adding a value is then a constraint change in a migration, and removing one is possible. A lookup table with a foreign key is a fine alternative.
- **`orders.total_cents` is checked against its parts.** The application computes it, and the database refuses an inconsistent row. This catches a whole class of rounding bugs at write time.
- **The unique `idempotency_key`** on orders stops a double click or a retried request from creating two orders. More on this in the checkout deep dive.

## High-level design

The database sits behind one backend service. Catalog reads are cached; anything that touches money or stock goes to the primary.

```mermaid
flowchart LR
    B[Browser] --> API[Store API]
    API --> CACHE[(Catalog cache)]
    API --> PG[(PostgreSQL primary)]
    PG --> R[(Read replica)]
    API --> R
    API --> PSP[Payment provider]
    PSP -->|"webhook"| API
    JOB[Cleanup jobs] --> PG
```

Notice which arrows touch the primary. Product and category pages can be served from the cache or the replica, where a value a second or two stale is fine. Stock in the cart is a hint. The checkout re-reads and reserves stock on the primary, so a stale "3 left" on a product page never leads to an oversell.

The cleanup jobs do two things: mark carts with no activity for 30 days as `abandoned`, and cancel orders that stayed in `pending_payment` too long, releasing their reserved stock.

## Deep dives

### Products, variants and attributes

The first modelling decision is where attributes live. A T-shirt has size and colour. A laptop has RAM and screen size. A book has an ISBN. You have three common options.

| Option | How it looks | Gains | Costs |
|---|---|---|---|
| One column per attribute | `products.size`, `products.ram_gb` | Types and constraints per column | Hundreds of mostly NULL columns; a migration for every new attribute |
| Entity-attribute-value (EAV) | `product_attributes(product_id, name, value)` | Any attribute without migrations | Every value is text; filtering on two attributes needs two joins; no per-attribute constraints |
| A `jsonb` column | `attributes jsonb` | Flexible, one row read, indexable with GIN | Weak typing; the application must validate shape |

This design uses a mix. Things the database must enforce or join on are real columns: `sku`, `price_cents`, `product_id`, `status`. Descriptive attributes that only drive display and filtering go into `jsonb`: `products.attributes` for things like material, and `product_variants.options` for the choices that make a variant distinct, such as `{"size": "M", "colour": "blue"}`.

If catalog filtering ("all blue items under $30") becomes important, add a GIN index on the `jsonb` column, or move filtering into a search engine. Do not reach for EAV unless attributes are truly user-defined and unbounded.

The second decision is the split between product and variant. A **product** is what a customer browses: one page, one description, one set of photos. A **variant** is what a warehouse stores and what an order line refers to. Price lives on the variant, because sizes can cost different amounts. Stock lives in `inventory`, keyed by variant, because stock changes far more often than catalog data and you do not want catalog edits and stock updates to fight over the same row.

### Prices and order snapshots

The price question is the most common mistake in e-commerce schemas. Suppose `order_items` stored only `variant_id` and `quantity`, and you computed the order total by joining to `product_variants.price_cents`. Change a price and every historical order changes its total. Refunds go out at the wrong amount. Last year's revenue report changes when you rerun it.

The fix is to treat an order as a **document frozen at checkout**. `order_items` copies `sku`, `product_name` and `unit_price_cents` from the catalog at the moment of purchase. `orders.shipping_address` copies the address as JSON. After that, nothing in the catalog or the address book can change what the order says.

This is deliberate denormalization. Normally you avoid copying data, because copies drift. Here drift is the requirement: the order must keep the old value when the catalog changes. The copy is not a cache of the current value; it is a historical fact.

You still keep `variant_id` on the order item, so you can answer "how many blue M T-shirts did we sell?" and link back to the current catalog entry.

Price changes themselves are recorded in `price_history`. An admin price change is one transaction:

```sql
BEGIN;
UPDATE product_variants SET price_cents = $2 WHERE id = $1;
INSERT INTO price_history (variant_id, valid_from, price_cents, currency, changed_by)
SELECT id, now(), price_cents, currency, $3 FROM product_variants WHERE id = $1;
COMMIT;
```

Inside a transaction, `now()` returns the transaction start time, so all rows written in it share one timestamp. The history table answers "what was the price on 3 March?" for analytics and disputes. The order items answer "what did this customer pay?" without consulting history at all.

### Checkout as one transaction

Checkout is where stock, money and duplicates meet. The rule is simple: **everything happens in one database transaction, or nothing does.** The order of steps matters.

```mermaid
sequenceDiagram
    participant U as Shopper
    participant A as Store API
    participant D as PostgreSQL
    U->>A: POST /checkout with key K
    A->>D: BEGIN
    A->>D: reserve stock per line, by variant_id
    D-->>A: 1 row updated per line
    A->>D: INSERT order with key K
    A->>D: INSERT order_items from cart
    A->>D: UPDATE cart to converted
    A->>D: COMMIT
    A-->>U: 201 order created
    Note over A,D: any step fails, ROLLBACK
```

Notice that stock is reserved before the order is written. If a line is out of stock, the transaction rolls back before any order exists.

**Step 1: reserve stock with a conditional update.** For each cart line, sorted by `variant_id`:

```sql
UPDATE inventory
SET reserved = reserved + $2, updated_at = now()
WHERE variant_id = $1 AND on_hand - reserved >= $2;
```

If the update reports 0 rows, there is not enough stock: roll back and tell the shopper which item ran out. The check and the change happen in one statement on one row, so two concurrent checkouts cannot both pass the check. Under PostgreSQL's default READ COMMITTED level, the second updater waits for the first to commit, then re-evaluates the `WHERE` clause against the new row version. The `CHECK (reserved <= on_hand)` constraint is a second line of defence if a bug ever skips the `WHERE`.

Sorting lines by `variant_id` matters when two carts share items. If cart A locks variant 7 then 9, and cart B locks 9 then 7, they can deadlock. With a fixed order, one simply waits for the other. Case study 4 compares this approach with `SELECT ... FOR UPDATE` and reservations with expiry in depth.

**Step 2: write the order and its items.** One statement creates the order from current prices; a second copies the lines. Writing them as a single statement with a data-modifying CTE keeps the prices consistent with each other:

```sql
WITH new_order AS (
  INSERT INTO orders (customer_id, idempotency_key, currency, subtotal_cents,
                      shipping_cents, tax_cents, total_cents, shipping_address)
  SELECT $1, $2, 'USD', sum(v.price_cents * ci.quantity), $4, $5,
         sum(v.price_cents * ci.quantity) + $4 + $5, $6
  FROM cart_items ci
  JOIN product_variants v ON v.id = ci.variant_id
  WHERE ci.cart_id = $3
  RETURNING id
)
INSERT INTO order_items (order_id, line_no, variant_id, sku, product_name,
                         unit_price_cents, quantity, line_total_cents)
SELECT o.id, row_number() OVER (ORDER BY ci.variant_id), v.id, v.sku, p.name,
       v.price_cents, ci.quantity, v.price_cents * ci.quantity
FROM new_order o
CROSS JOIN cart_items ci
JOIN product_variants v ON v.id = ci.variant_id
JOIN products p ON p.id = v.product_id
WHERE ci.cart_id = $3;
```

This example assumes a single currency and that tax and shipping (`$4`, `$5`) were computed earlier by other services. If the cart could be edited by another tab during checkout, lock the cart row first with `SELECT ... FROM carts WHERE id = $3 FOR UPDATE`.

**Step 3: close the cart** with `UPDATE carts SET status = 'converted' WHERE id = $3 AND status = 'open'`. If that updates 0 rows, another request already converted it.

**Duplicates.** The browser generates an idempotency key when the checkout page loads and sends it with the request. If the shopper double-clicks, or the network drops the response and the client retries, the second `INSERT INTO orders` violates the unique constraint on `idempotency_key`. The whole second transaction rolls back, including its stock reservation. The API catches the unique violation (SQLSTATE `23505`), looks up the existing order by key and returns it.

```anim
{
  "type": "table",
  "title": "Two checkouts race for the last two blue M shirts",
  "columns": ["step", "on_hand", "reserved", "available", "result"],
  "frames": [
    { "rows": [["start", "5", "3", "2", "-"]], "caption": "Five on the shelf, three already reserved, two available." },
    { "rows": [["start", "5", "3", "2", "-"], ["A wants 2", "5", "5", "0", "1 row, A waits on commit"]], "highlight": [[1, 4]], "caption": "Checkout A updates the row and holds its lock until commit." },
    { "rows": [["start", "5", "3", "2", "-"], ["A wants 2", "5", "5", "0", "1 row"], ["B wants 1", "5", "5", "0", "blocked"]], "highlight": [[2, 4]], "caption": "Checkout B tries the same row and waits for A's lock." },
    { "rows": [["start", "5", "3", "2", "-"], ["A commits", "5", "5", "0", "order placed"], ["B rechecks", "5", "5", "0", "0 rows"]], "highlight": [[2, 4]], "caption": "A commits. B re-evaluates 0 >= 1, which is false, so B updates nothing." },
    { "rows": [["start", "5", "3", "2", "-"], ["A commits", "5", "5", "0", "order placed"], ["B rolls back", "5", "5", "0", "out of stock"]], "highlightRows": [2], "caption": "B rolls back and shows out of stock. Nothing was oversold." }
  ]
}
```

Notice that B never sees a negative number. The row lock serialises the two updates, and the `WHERE` clause is checked again after A commits.

### Order states and payments

An order's `status` follows a small state machine. Writing it down stops impossible transitions such as "refunded" straight from "pending payment".

```mermaid
stateDiagram-v2
    [*] --> pending_payment
    pending_payment --> paid: payment captured
    pending_payment --> cancelled: timeout or user cancel
    paid --> shipped: label printed
    paid --> refunded: cancelled after payment
    shipped --> delivered: carrier confirms
    delivered --> refunded: return accepted
    cancelled --> [*]
    refunded --> [*]
    delivered --> [*]
```

Notice that only `pending_payment` can become `cancelled`. After payment, the way out is a refund, which is a money movement and must be recorded as one.

Each transition is a guarded update plus an event row in the same transaction:

```sql
BEGIN;
UPDATE orders SET status = 'paid', updated_at = now()
WHERE id = $1 AND status = 'pending_payment';
-- 0 rows: already paid or cancelled. Stop here.
INSERT INTO order_events (order_id, from_status, to_status, actor)
VALUES ($1, 'pending_payment', 'paid', 'payment-webhook');
COMMIT;
```

The `WHERE status = 'pending_payment'` guard makes the transition idempotent. Payment providers retry webhooks, sometimes out of order. A second "payment captured" callback finds the order already `paid`, updates 0 rows and does nothing. The `UNIQUE (provider, provider_ref)` constraint on `payments` stops the same provider transaction from being recorded twice; insert it with `ON CONFLICT (provider, provider_ref) DO NOTHING`.

`order_events` is an append-only audit trail. It answers "who cancelled this order and when?" without a separate logging system, and because it is written in the same transaction as the status change, the two can never disagree.

When an order is cancelled, its reserved stock is released in the same transaction: `UPDATE inventory SET reserved = reserved - $2 WHERE variant_id = $1` for each line. When it ships, both `on_hand` and `reserved` go down by the quantity.

## Bottlenecks and failure modes

- **Hot inventory rows.** All checkouts for one popular variant update the same `inventory` row and queue on its lock. At, say, 2 ms per checkout transaction, one row allows roughly 500 reservations per second before shoppers wait. That is plenty for this store. Case study 4 covers splitting hot stock across several rows when it is not.
- **Long checkout transactions.** If the API calls the payment provider inside the checkout transaction, row locks on inventory are held for the length of a network call, often hundreds of milliseconds. Keep external calls out of transactions. Reserve stock, commit, then talk to the provider.
- **Abandoned carts and pending orders.** Carts are cheap, but millions of them add up, and each pending order holds reserved stock. The cleanup jobs fix both. A job that falls behind shows up as stock that looks sold out but is not: monitor the age of the oldest `pending_payment` order.
- **Missing foreign key indexes.** Deleting a customer with `ON DELETE CASCADE` on addresses scans the whole addresses table if `addresses_customer_idx` is missing. This hurts silently as tables grow.
- **Replica lag after checkout.** A shopper places an order, and the order history page reads a replica that is 2 seconds behind. The new order is missing. Read your own recent writes from the primary, for example for a few seconds after a write.
- **Catalog cache staleness.** A price change takes up to the cache lifetime to appear. That is fine for display because checkout reads the price from the primary. But the shopper might see $20 and pay $25. Show the final price on the confirmation step, and decide whether a price increase between cart and checkout needs explicit consent.

## Trade-offs and alternatives

| Decision | Option chosen | Alternative | Choose the alternative when |
|---|---|---|---|
| Money type | `bigint` cents + currency | `numeric(12,2)` | You need many currencies with different decimals and prefer decimal maths in SQL |
| Attributes | Columns for enforced fields, `jsonb` for descriptive ones | EAV table | Merchants define arbitrary attributes and you need per-attribute rows |
| Status | `text` with `CHECK` | PostgreSQL `enum` or lookup table | You want a list of states that other tables reference, with metadata |
| Order prices | Copied into `order_items` | Join to `price_history` by time | Never for invoices; history is for analytics |
| Stock check | Conditional `UPDATE` | `SELECT ... FOR UPDATE` then `UPDATE` | The check needs logic that does not fit in one `WHERE` clause |
| Keys | `bigint` identity | UUIDs | IDs are generated by many writers or exposed publicly and must not be guessable |
| Address on order | JSON copy | Foreign key to `addresses` | Never for shipped orders; an address edit must not move a past parcel |

The biggest judgement call is the `jsonb` attributes column. It is flexible and keeps the product page to one row read. The cost is that the database no longer guarantees the shape. A product with `{"colour": "blue"}` and another with `{"color": "Blue"}` will both be accepted. You need validation in the application or a `CHECK` with `jsonb` operators for the keys that matter.

## Evolution

**At 10× (200,000 orders a day, 18,000 read QPS at peak).** The schema does not change. The database still fits on one primary: about 120 to 160 GB per year of new data. You add more read replicas and a longer cache lifetime for catalog pages. Orders older than two years are rarely read, so you might partition `orders`, `order_items` and `order_events` by month of `placed_at`, which makes archiving a partition drop instead of a giant `DELETE`. Flash sales on one item now need hot-row techniques from case study 4.

**At 100× (2 million orders a day).** Writes become the constraint. The typical next step is to split by function rather than by row: catalog data moves to its own database, read mostly through a search engine and cache; inventory becomes its own service with its own database; orders and payments stay together, because they need transactions with each other. Only after that would you shard orders, usually by `customer_id`, so a customer's order history stays on one shard. Notice that splitting inventory from orders breaks the single checkout transaction. You then need reservations with expiry and an idempotent hand-off between services, which is exactly what case study 4 builds.

## Interview walkthrough

Framed as a database design interview: "Design the schema for an online store."

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Variants? Multiple warehouses? Guests? Currencies? How long are orders kept? State the invariants: no oversell, frozen prices, no duplicate orders. |
| 5 to 10 min | Estimate | 200,000 variants, 7 M orders a year, about 15 GB a year with indexes, 50 checkouts per second at peak. Conclude: one primary; correctness is the challenge. |
| 10 to 15 min | Queries | List product page, category page, add to cart, checkout, payment callback, order history. Mark which ones need the primary. |
| 15 to 28 min | Schema | Draw the table diagram. Write DDL for `product_variants`, `inventory`, `orders`, `order_items`. Explain cents, `CHECK`s, the snapshot columns and FK indexes. |
| 28 to 38 min | Deep dive | Checkout transaction: conditional update, sorted lock order, idempotency key, rollback on any failure. Order state machine with guarded updates. |
| 38 to 45 min | Wrap-up | Hot rows, cleanup jobs, replica lag, partitioning orders by month at 10×, splitting inventory out at 100×. |

Likely follow-up questions:

- **"Why not compute the order total from the catalog?"** Because the catalog changes and the order must not. The order is a legal record of what was agreed at a point in time. Copying price and name into `order_items` is denormalization on purpose.
- **"Two people buy the last item at the same time. What happens?"** Both run the conditional `UPDATE`. One takes the row lock and commits. The other waits, re-checks `on_hand - reserved >= 1` against the committed row, finds it false and updates 0 rows. The API rolls back and returns out of stock.
- **"How would you support a second warehouse?"** Change `inventory`'s key to `(variant_id, warehouse_id)` and add a `warehouses` table. Checkout then picks a warehouse per line, and order items record which one. Available stock on the product page becomes a `SUM` across warehouses.

## Further reading

- [PostgreSQL documentation: constraints](https://www.postgresql.org/docs/current/ddl-constraints.html): `CHECK`, unique, foreign keys and what each one enforces.
- [PostgreSQL documentation: numeric types](https://www.postgresql.org/docs/current/datatype-numeric.html): why floating-point types are inexact and how `numeric` differs.
- [PostgreSQL documentation: JSON types](https://www.postgresql.org/docs/current/datatype-json.html): `jsonb` storage, operators and GIN indexing.
- [PostgreSQL documentation: partial indexes](https://www.postgresql.org/docs/current/indexes-partial.html): the technique behind "one open cart per customer".
- [PostgreSQL documentation: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html): how READ COMMITTED re-checks a row that another transaction updated.
