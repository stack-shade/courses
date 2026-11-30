---
title: "Design an e-commerce database schema"
subtitle: "Frozen prices, real variants, no overselling"
---

<!-- layout: title -->
# Design an e-commerce database schema
Products, variants, carts, orders, payments and stock

???
In this case study we design the database for an online clothing store. It sounds like a beginner exercise, and the table list is short. The interesting part is three questions a careless schema gets wrong: what the customer paid, what they bought, and whether it was in stock.

---

<!-- layout: bullets -->
# Three questions the schema must answer
- **What did they pay?** Prices change; orders must not
- **What did they buy?** A size and colour, not "a T-shirt"
- **Was it in stock?** Two buyers, one item left
- **Did they click twice?** One click, one order
- Enforce these in the database, not in hope

???
Each of these questions maps to a design decision. Frozen prices lead to snapshot columns on order items. Variants lead to a separate variants table. Stock leads to a conditional update. Double clicks lead to an idempotency key with a unique constraint.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **200,000** variants, about 40 MB of catalog
- **7.3 M** orders a year, about 15 GB with indexes
- **1,800** read queries per second at peak
- **50** checkouts per second in a burst

???
These numbers are illustrative for a mid-sized store. The catalog fits in memory many times over, and seven years of orders stay under a hundred gigabytes. The conclusion is that one PostgreSQL primary is enough. This is a correctness problem, not a scale problem.

---

<!-- layout: diagram -->
# The table map
```mermaid
flowchart LR
    V[product_variants] --> P[products]
    INV[inventory] --> V
    CI[cart_items] --> V
    OI[order_items] --> V
    OI --> O[orders]
    PAY[payments] --> O
    EV[order_events] --> O
```
Stock, carts and order lines all point at variants.

???
Arrows go from child to parent. The key thing to see is that inventory, cart items and order items reference variants, not products. The variant is what you price, count and ship. The product is only what the customer browses.

---

<!-- layout: compare -->
# Where do attributes live?
## Real columns
- `sku`, `price_cents`, `status`
- Constrained and typed
- Joined and filtered often
## A jsonb column
- Material, size, colour options
- Flexible per category
- Validate shape in the app

???
We mix two approaches. Anything the database must enforce or join on becomes a real column with a type and constraints. Descriptive attributes that vary by category go in jsonb, which can be indexed with GIN if filtering matters. We avoid the entity-attribute-value pattern, because every value becomes text and every filter needs another join.

---

<!-- layout: statement -->
# An order is a document frozen at checkout
Copy price, name and address into the order. Never join back to the catalog for totals.

???
If order items stored only a variant ID, changing a price would change every past order's total, and refunds would go out at the wrong amount. So order items copy the SKU, the product name and the unit price, and orders copy the shipping address as JSON. This is deliberate denormalization: drift is the requirement here.

---

<!-- layout: code -->
# Money and totals the database checks
```sql
CREATE TABLE order_items (
  order_id         bigint NOT NULL REFERENCES orders (id),
  line_no          smallint NOT NULL,
  variant_id       bigint NOT NULL REFERENCES product_variants (id),
  sku              text NOT NULL,
  product_name     text NOT NULL,
  unit_price_cents bigint NOT NULL CHECK (unit_price_cents >= 0),
  quantity         integer NOT NULL CHECK (quantity > 0),
  line_total_cents bigint NOT NULL,
  PRIMARY KEY (order_id, line_no),
  CHECK (line_total_cents = unit_price_cents * quantity)
);
```

???
Money is stored as integer cents with a currency code on the order, never as a float. The check constraint means the database rejects a line whose total does not match its price times quantity. The orders table has a similar check that the total equals subtotal plus shipping plus tax minus discount.

---

<!-- layout: diagram -->
# Checkout in one transaction
```mermaid
sequenceDiagram
    participant A as Store API
    participant D as PostgreSQL
    A->>D: BEGIN
    A->>D: reserve stock, sorted by variant
    A->>D: INSERT order with idempotency key
    A->>D: INSERT order_items from cart
    A->>D: mark cart converted
    A->>D: COMMIT
```
If any step fails, everything rolls back.

???
Checkout reserves stock first, so an out-of-stock line stops the transaction before any order exists. Then one statement writes the order and copies the lines with current prices. Finally the cart is marked converted. All of it commits together or not at all.

---

<!-- layout: code -->
# Reserve stock with one conditional update
```sql
UPDATE inventory
SET reserved = reserved + $2, updated_at = now()
WHERE variant_id = $1
  AND on_hand - reserved >= $2;
-- 0 rows updated: out of stock, ROLLBACK
```

???
The check and the change are one statement on one row. If two checkouts race, the second waits for the first's row lock, then PostgreSQL re-evaluates the WHERE clause against the committed row. A check constraint that reserved never exceeds on hand is a second safety net.

---

<!-- layout: anim -->
# Two buyers, two shirts left
```anim
{
  "type": "table",
  "title": "Two checkouts race for the last two shirts",
  "columns": ["step", "available", "result"],
  "frames": [
    { "rows": [["start", "2", "-"]], "caption": "Two shirts are available." },
    { "rows": [["start", "2", "-"], ["A reserves 2", "0", "1 row, locked"]], "highlight": [[1, 2]], "caption": "A updates the row and holds its lock." },
    { "rows": [["start", "2", "-"], ["A reserves 2", "0", "1 row, locked"], ["B wants 1", "0", "waiting"]], "highlight": [[2, 2]], "caption": "B waits for A's lock." },
    { "rows": [["start", "2", "-"], ["A commits", "0", "order placed"], ["B rechecks", "0", "0 rows"]], "highlightRows": [2], "caption": "A commits; B re-checks, updates nothing and rolls back." }
  ]
}
```

???
Step through the race. A takes the row lock and reserves both shirts. B arrives and waits. When A commits, B re-evaluates the condition, finds zero available, updates no rows, and the API returns out of stock. Nobody sees a negative number.

---

<!-- layout: bullets -->
# Stopping double orders
- Client creates an **idempotency key** when checkout loads
- `orders.idempotency_key` is **UNIQUE**
- A retry hits error `23505` and rolls back
- Its stock reservation rolls back too
- API returns the existing order for that key

???
Double clicks and retried requests are normal. The unique key turns the second attempt into a constraint violation, which rolls back the whole second transaction, including its stock reservation. The API catches the error, finds the order that already exists and returns it as if this request had created it.

---

<!-- layout: diagram -->
# Order states
```mermaid
stateDiagram-v2
    [*] --> pending_payment
    pending_payment --> paid
    pending_payment --> cancelled
    paid --> shipped
    paid --> refunded
    shipped --> delivered
    delivered --> refunded
```
Every move is a guarded UPDATE plus an event row.

???
The state machine forbids nonsense like refunding an unpaid order. Each transition is an update with a WHERE clause on the current status, plus an insert into order events in the same transaction. Because of the guard, a payment webhook delivered twice updates zero rows the second time.

---

<!-- layout: bullets -->
# What breaks first
- **Hot stock rows** queue on one lock in a flash sale
- **Payment calls inside transactions** hold locks for hundreds of ms
- **Stale pending orders** keep stock reserved
- **Missing FK indexes** make deletes scan whole tables
- **Replica lag** hides a just-placed order

???
None of these is about raw size. Hot rows and long transactions are about locks. Stale pending orders need a cleanup job and an alert on the oldest one. Read-your-writes after checkout means reading recent orders from the primary.

---

<!-- layout: quiz -->
# A price rises from $20 to $25. What happens to last week's order?
- Its total rises to $25 because it joins the catalog
- It still says $20 because the price was copied at checkout (correct)
- It is recalculated from price history at read time
- It is marked invalid until an admin reviews it

???
The order item stores its own unit price, copied when the order was placed. Nothing in the catalog can change it afterwards. Price history exists for analytics, not for invoices.

---

<!-- layout: recap -->
# Recap
- Sell, price and count **variants**, not products
- Store money as **integer cents** with `CHECK`ed totals
- **Freeze** prices and addresses into the order
- Reserve stock with a **conditional UPDATE** in sorted order
- Unique **idempotency key** stops duplicate orders
- Index every foreign key you join or delete by

???
The schema is small, but each choice protects an invariant. Variants are the unit of sale. Orders are frozen documents. Stock is reserved with a single conditional statement inside one checkout transaction, and the idempotency key makes retries safe. Next, we look at what changes when many customers share one database.
