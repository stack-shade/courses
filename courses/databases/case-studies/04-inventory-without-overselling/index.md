---
title: "Design inventory that never oversells"
slug: "04-inventory-without-overselling"
number: 4
level: "intermediate"
summary: "Sell 1,000 units to 200,000 shoppers without overselling, by comparing conditional updates, SELECT FOR UPDATE, reservations with expiry and idempotency keys, and knowing what each one costs under contention."
afterLesson: "18-locking-and-deadlocks"
estimatedMinutes: 45
status: "review"
sources:
  - title: "PostgreSQL documentation: transaction isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "PostgreSQL documentation: explicit locking and deadlocks"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "PostgreSQL documentation: the locking clause (FOR UPDATE, NOWAIT, SKIP LOCKED)"
    url: "https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE"
  - title: "PostgreSQL documentation: INSERT ... ON CONFLICT"
    url: "https://www.postgresql.org/docs/current/sql-insert.html"
  - title: "IETF draft: The Idempotency-Key HTTP Header Field"
    url: "https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/"
  - title: "Designing robust and predictable APIs with idempotency (Stripe engineering blog)"
    url: "https://stripe.com/blog/idempotency"
---

## The problem

A sportswear shop runs limited releases. At 10:00 on a Saturday it releases 1,000 pairs of a new sneaker. Around 200,000 people are waiting with the page open. In the first minute they click "Buy" about 300,000 times, counting double clicks and retries.

The shop's current code does this:

```python
# Pseudocode: the current, broken checkout
available = db.query("SELECT stock FROM products WHERE id = %s", product_id)
if available >= quantity:
    db.execute("UPDATE products SET stock = stock - %s WHERE id = %s", quantity, product_id)
    create_order(...)
```

At the last release it sold 1,140 pairs of 1,000. The extra 140 customers received apology emails and refunds, and some of them complained in public. The finance team also found a few customers charged twice for one pair.

You are asked to redesign inventory so that **the shop never sells more than it has**, even at 5,000 attempts per second on one product, and so that **a retry never creates a second purchase**. The same design must also handle an ordinary day: 100,000 SKUs in 3 warehouses, carts with several items, and payments that take a minute or two to complete.

This case study compares four techniques: a conditional `UPDATE`, `SELECT ... FOR UPDATE`, reservations with expiry and idempotency keys. They are not alternatives to pick one from. A good design uses all four, each for the job it does best.

## Requirements

### Functional

- Reserve stock for a cart (one or more SKUs) before payment.
- Hold a reservation for **10 minutes** while the customer pays. If they do not pay in time, release the stock.
- Confirm a reservation when payment succeeds; cancel it when payment fails or the customer leaves.
- Choose a warehouse per line when stock is spread across warehouses.
- Accept retries of any request without double-reserving or double-charging.
- Show approximate availability on product pages ("in stock", "only 3 left", "sold out").

### Non-functional

- **Invariant:** for every SKU and warehouse, reserved plus sold never exceeds what was received. No exceptions, including during failures.
- p99 under 200 ms for a reservation attempt on an ordinary day; during a release, a fast and honest "sold out" is better than a slow maybe.
- Every stock change is auditable: who, what, when and why.

## Estimates

All figures are illustrative assumptions.

**An ordinary day**

- 100,000 SKUs × 3 warehouses = **300,000 inventory rows** at about 70 bytes: **21 MB**. It all fits in memory.
- 50,000 orders a day with 2 lines each: **50,000 reservations** and **100,000 reservation lines** per day, about 11 MB.
- Every line produces about 3 stock movements (reserve, then confirm or release, and sometimes adjust): **300,000 movement rows** a day at 80 bytes ≈ **24 MB per day**, about 9 GB a year.
- Idempotency keys: about 60,000 a day including retries, at about 300 bytes with the stored response: **18 MB per day**, kept for 24 hours.
- Write load: 50,000 orders over a 12-hour active day is about 1.2 per second, with peaks around **20 reservations per second**.

**A release**

- 300,000 attempts in 60 seconds: **5,000 attempts per second**, all on one inventory row.
- Each successful reservation holds that row's lock until its transaction commits. If a short transaction holds the lock for about 1 ms, mostly waiting for the commit to reach disk, one row serves at most about **1,000 successful reservations per second**. That number depends on your storage; measure it.
- So 1,000 pairs sell out in roughly a second of lock time. Every attempt after that must fail fast and must not queue on the lock.

The conclusion: on an ordinary day, any correct technique is fast enough. On release day, the design must be correct under heavy contention on **one row**, and the cost of each failed attempt must be close to zero.

## API

The application exposes four operations. Each is one short database transaction.

| Operation | Request | Database work |
|---|---|---|
| `reserve` | customer, lines (SKU, quantity), idempotency key | record key; reserve stock per line; create reservation and lines; log movements |
| `confirm` | reservation ID, payment reference | guarded status change; move stock from reserved to sold |
| `release` | reservation ID | guarded status change; give stock back |
| `expire` | none (background job) | find overdue reservations in batches; release their stock |

Availability for product pages is a plain read, `SELECT on_hand - reserved FROM inventory WHERE sku_id = $1`, served from a replica or a cache. It is allowed to be a second or two old, because it is never used to decide a sale.

The core statements:

```sql
-- reserve, one line: succeed only if enough stock is free
UPDATE inventory
SET reserved = reserved + $3, updated_at = now()
WHERE sku_id = $1 AND warehouse_id = $2
  AND on_hand - reserved >= $3;

-- confirm: only an active, unexpired reservation can be confirmed
UPDATE reservations
SET status = 'confirmed', payment_ref = $2, updated_at = now()
WHERE id = $1 AND status = 'active' AND expires_at > now()
RETURNING id;
```

## Data model

```mermaid
flowchart LR
    W[warehouses] --- I[inventory]
    S[skus] --- I
    I --- RL[reservation_lines]
    R[reservations] --- RL
    I --- MV[inventory_movements]
    R --- MV
    K[idempotency_keys]
```

Notice that `inventory` holds counters, and the other tables explain them. `reservations` and their lines say who holds stock; `inventory_movements` records every change. `idempotency_keys` stands alone because it records requests, not stock.

The full DDL, tested on PostgreSQL 10:

```sql
CREATE TABLE warehouses (
  id   smallint PRIMARY KEY,
  code text NOT NULL UNIQUE
);

CREATE TABLE skus (
  id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code text NOT NULL UNIQUE,
  name text NOT NULL
);

CREATE TABLE inventory (
  sku_id       bigint   NOT NULL REFERENCES skus (id),
  warehouse_id smallint NOT NULL REFERENCES warehouses (id),
  on_hand      integer  NOT NULL CHECK (on_hand >= 0),
  reserved     integer  NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (sku_id, warehouse_id),
  CHECK (reserved <= on_hand)                -- the invariant, enforced
);

CREATE TABLE reservations (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer_id bigint NOT NULL,
  status      text NOT NULL DEFAULT 'active'
              CHECK (status IN ('active', 'confirmed', 'released', 'expired')),
  expires_at  timestamptz NOT NULL,
  payment_ref text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'confirmed' OR payment_ref IS NOT NULL)
);
CREATE INDEX reservations_active_expiry_idx
  ON reservations (expires_at) WHERE status = 'active';
CREATE INDEX reservations_customer_idx ON reservations (customer_id, created_at);

CREATE TABLE reservation_lines (
  reservation_id bigint   NOT NULL REFERENCES reservations (id),
  sku_id         bigint   NOT NULL,
  warehouse_id   smallint NOT NULL,
  quantity       integer  NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (reservation_id, sku_id, warehouse_id),
  FOREIGN KEY (sku_id, warehouse_id) REFERENCES inventory (sku_id, warehouse_id)
);
CREATE INDEX reservation_lines_inventory_idx ON reservation_lines (sku_id, warehouse_id);

CREATE TABLE idempotency_keys (
  customer_id  bigint NOT NULL,
  key          text   NOT NULL CHECK (length(key) BETWEEN 8 AND 100),
  request_hash text   NOT NULL,
  response     jsonb  NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (customer_id, key)
);
CREATE INDEX idempotency_keys_created_idx ON idempotency_keys (created_at);

CREATE TABLE inventory_movements (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sku_id         bigint   NOT NULL,
  warehouse_id   smallint NOT NULL,
  delta_on_hand  integer  NOT NULL DEFAULT 0,
  delta_reserved integer  NOT NULL DEFAULT 0,
  reason         text     NOT NULL
                 CHECK (reason IN ('receive', 'reserve', 'release', 'expire',
                                   'ship', 'adjust')),
  reservation_id bigint REFERENCES reservations (id),
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (sku_id, warehouse_id) REFERENCES inventory (sku_id, warehouse_id)
);
CREATE INDEX inventory_movements_sku_idx
  ON inventory_movements (sku_id, warehouse_id, created_at);
CREATE INDEX inventory_movements_reservation_idx
  ON inventory_movements (reservation_id);
```

The meaning of the two counters:

- `on_hand`: units physically available to sell, including ones reserved. It goes up on receipt and down when a confirmed sale is committed.
- `reserved`: units promised to active reservations. Free stock is `on_hand - reserved`.

`CHECK (reserved <= on_hand)` is the invariant in one line. Whatever bug the application has, the database refuses a row that oversells. The movement ledger lets you rebuild both counters from scratch and compare: if `sum(delta_reserved)` for a SKU does not equal its `reserved`, something wrote a counter without logging it.

## High-level design

```mermaid
flowchart LR
    C[Shoppers] --> API[Checkout API]
    API --> CACHE[(Availability cache)]
    API --> PG[(PostgreSQL primary)]
    API --> PAY[Payment provider]
    SW[Expiry sweeper] --> PG
    PG --> REP[(Replica)]
    REP --> CACHE
```

Notice that the cache only feeds product pages. Every decision about stock goes through the primary in a short transaction. The payment provider is called **between** transactions, never inside one, so no row lock is held while waiting on the network.

A purchase has three steps. First, `reserve`: one transaction, a few milliseconds. Second, the customer pays; the API talks to the provider with no database transaction open. Third, `confirm` or `release`: one more short transaction. If the customer never comes back, the sweeper expires the reservation.

## Deep dives

### The race, and the conditional update that closes it

Here is what went wrong at the last release. Two shoppers, A and B, try to buy the last pair.

```mermaid
sequenceDiagram
    participant A as Shopper A
    participant DB as Database
    participant B as Shopper B
    A->>DB: SELECT stock, gets 1
    B->>DB: SELECT stock, gets 1
    Note over A,B: both think one pair is left
    A->>DB: UPDATE stock = stock - 1
    DB-->>A: stock is now 0
    B->>DB: UPDATE stock = stock - 1
    DB-->>B: stock is now -1
    Note over A,B: two orders for one pair
```

Notice that each statement is correct on its own. The bug is the gap between the read and the write. B's decision was based on a value that A changed before B wrote. Under PostgreSQL's default READ COMMITTED level, nothing stops this: each statement sees the latest committed data, but two statements in a row are not atomic together.

There is a second version of the same bug. If the code computes the new value in the application and writes `SET stock = 0`, both transactions write 0. No negative number appears, but two orders exist for one pair, and the counter has silently lost an update. On a scaled-down test with 40 concurrent clients and 10 units, the read-then-write version recorded 40 reservations while the counter showed 1.

**The fix is to make the check and the change one statement:**

```sql
UPDATE inventory
SET reserved = reserved + 1, updated_at = now()
WHERE sku_id = 42 AND warehouse_id = 1
  AND on_hand - reserved >= 1;
```

The application looks only at the number of rows updated: 1 means reserved, 0 means not enough stock. Here is why it is safe. When A's update changes the row, A holds a row lock until it commits. B's update finds the row locked and waits. When A commits, PostgreSQL does not use the old row version B started with; it re-reads the newly committed version and evaluates B's `WHERE` clause again. Free stock is now 0, the condition is false, and B updates nothing. In the same scaled-down test, the conditional version reserved exactly 10 of 10 units.

```anim
{
  "type": "sequence",
  "title": "Two shoppers, one pair, one conditional UPDATE each",
  "participants": ["Shopper A", "Database", "Shopper B"],
  "messages": [
    { "from": "Shopper A", "to": "Database", "label": "UPDATE ... WHERE free >= 1", "caption": "A checks and reserves in one statement." },
    { "from": "Database", "to": "Shopper A", "label": "1 row, lock held", "caption": "The row is A's until A commits." },
    { "from": "Shopper B", "to": "Database", "label": "UPDATE ... WHERE free >= 1", "caption": "B tries the same row and has to wait." },
    { "from": "Shopper A", "to": "Database", "label": "COMMIT", "caption": "A commits; free stock is now 0." },
    { "from": "Database", "to": "Shopper B", "label": "re-check: 0 rows", "caption": "B's condition is re-evaluated on the new row and fails." },
    { "from": "Shopper B", "to": "Database", "label": "ROLLBACK", "caption": "B rolls back and sees sold out. No oversell." }
  ]
}
```

Notice that B never decides anything from a stale value. The database makes the decision at the moment of the write.

There is a second benefit on release day. Once free stock reaches 0, a new attempt reads the committed row, finds the condition false and updates nothing. A row that does not match the `WHERE` clause is not locked, so these failures do not queue behind each other. The 299,000 losing attempts cost one index lookup each.

For a cart with several lines, run one conditional update per line inside one transaction, **sorted by `(sku_id, warehouse_id)`**, and roll back if any returns 0 rows. Sorting gives every transaction the same lock order, so two carts that share SKUs wait for each other instead of deadlocking.

### When you need SELECT FOR UPDATE

The conditional update works when the decision fits in a `WHERE` clause. Sometimes it does not. Suppose the rule is: "ship from the warehouse nearest to the customer that can fill the whole line; if none can, split across warehouses, nearest first". That logic lives in the application and needs to see all warehouses' stock at once, without it changing underneath.

`SELECT ... FOR UPDATE` reads rows and locks them, as if they had been updated:

```sql
BEGIN;
SELECT warehouse_id, on_hand - reserved AS free
FROM inventory
WHERE sku_id = $1
ORDER BY warehouse_id
FOR UPDATE;
-- application chooses warehouses from the result, then for each choice:
UPDATE inventory SET reserved = reserved + $3, updated_at = now()
WHERE sku_id = $1 AND warehouse_id = $2;
COMMIT;
```

Until this transaction ends, no one else can lock or update those rows. The values the application read are guaranteed to be current when it writes.

The costs are real:

| | Conditional `UPDATE` | `SELECT ... FOR UPDATE` |
|---|---|---|
| Round trips while the lock is held | One statement, then commit | Read, application logic, writes, commit |
| Lock duration | Microseconds plus the commit | Includes network round trips and application time |
| Rows locked | Only rows that match and change | Every row read, even ones not changed |
| Deadlock risk | Only across several rows; fix with sorted order | Higher; lock order must be consistent everywhere |
| Throughput on one hot row | Highest | Lower, because each holder keeps the lock longer |

Two options change how a locked row is handled. `NOWAIT` makes the statement fail immediately with error 55P03 (`lock_not_available`) instead of waiting. That is useful on release day: an instant "try again" is better than a 3-second queue. `SKIP LOCKED` silently skips locked rows. That is ideal for work queues like the expiry sweeper below, and wrong for inventory decisions, because a skipped row is not the same as an empty one.

If two transactions do deadlock, PostgreSQL detects it after `deadlock_timeout` (1 second by default) and aborts one of them with error 40P01. The application must retry that transaction. Consistent lock ordering makes this rare; retry logic makes it harmless.

A third option is to run the naive read-then-write code at the SERIALIZABLE isolation level. PostgreSQL then detects the dangerous pattern and aborts one of the transactions with a serialization failure (40001), which the application retries. It is correct, and convenient for complex logic. Under heavy contention on one row, though, most transactions abort and retry, so throughput falls. For inventory counters, explicit locking is more predictable.

### Reservations with expiry

So far, stock is reserved and the order is complete. But payment takes time: card checks, 3-D Secure pages, a wallet app. You cannot hold a row lock for two minutes while that happens. Instead, the database records a **reservation**: a row that says "customer 7 holds 1 pair until 10:12". The lock is held for milliseconds; the promise lasts minutes.

```mermaid
stateDiagram-v2
    [*] --> active: reserve
    active --> confirmed: payment ok, before expiry
    active --> released: payment failed or cancelled
    active --> expired: sweeper, after expires_at
    confirmed --> [*]
    released --> [*]
    expired --> [*]
```

Notice that every transition leaves `active`. A reservation can end only once, so the stock it holds is given back or sold exactly once.

Each transition is a guarded update. Confirm, from the API section, only succeeds when `status = 'active' AND expires_at > now()`. In the same transaction, the stock moves from reserved to sold:

```sql
UPDATE inventory i
SET on_hand  = i.on_hand  - l.quantity,
    reserved = i.reserved - l.quantity,
    updated_at = now()
FROM reservation_lines l
WHERE l.reservation_id = $1
  AND i.sku_id = l.sku_id AND i.warehouse_id = l.warehouse_id;
```

The sweeper runs every few seconds and expires overdue reservations in batches:

```sql
WITH expired AS (
  SELECT id FROM reservations
  WHERE status = 'active' AND expires_at < now()
  ORDER BY expires_at
  LIMIT 500
  FOR UPDATE SKIP LOCKED
), marked AS (
  UPDATE reservations r
  SET status = 'expired', updated_at = now()
  FROM expired e
  WHERE r.id = e.id
  RETURNING r.id
), lines AS (
  SELECT l.reservation_id, l.sku_id, l.warehouse_id, l.quantity
  FROM reservation_lines l
  JOIN marked m ON m.id = l.reservation_id
), logged AS (
  INSERT INTO inventory_movements
    (sku_id, warehouse_id, delta_reserved, reason, reservation_id)
  SELECT sku_id, warehouse_id, -quantity, 'expire', reservation_id FROM lines
)
UPDATE inventory i
SET reserved = i.reserved - t.qty, updated_at = now()
FROM (SELECT sku_id, warehouse_id, sum(quantity) AS qty
      FROM lines GROUP BY sku_id, warehouse_id) t
WHERE i.sku_id = t.sku_id AND i.warehouse_id = t.warehouse_id;
```

Each piece has a reason. The partial index `reservations_active_expiry_idx` covers only active rows, so finding overdue ones stays cheap however many old reservations exist. `SKIP LOCKED` lets several sweeper processes run without blocking each other, and skips a reservation that a `confirm` is changing at that instant. The data-modifying CTEs make the status change, the ledger entries and the counter change one atomic statement.

**The race between confirm and expire** is the subtle part. A payment succeeds at 10:11:59.9 and the sweeper runs at 10:12:00.1. Both target the same reservation. The row lock on the reservation and the guard conditions decide: whichever transaction locks it first wins. If confirm wins, the sweeper skips the row or finds it no longer `active`. If the sweeper wins, confirm updates 0 rows. The API must then **void or refund the payment** and tell the customer the hold ran out. Design for this case; it happens every day at scale.

### Idempotency keys

The double charges came from retries. A phone on a weak network sends "reserve", the server reserves, the response is lost, and the phone sends it again. Without protection, the second request reserves a second pair.

An **idempotency key** is a unique value the client generates once per logical action, typically a random UUID created when the customer presses "Buy", and sends with every retry of that action. The server stores the key with the result. A repeat of the same key gets the stored result instead of a new action.

The key must be stored **in the same transaction** as the reservation. Otherwise a crash between the two leaves a reservation with no key, or a key with no reservation. The reserve transaction therefore starts by claiming the key:

```sql
BEGIN;
INSERT INTO idempotency_keys (customer_id, key, request_hash, response)
VALUES ($1, $2, $3, '{}')
ON CONFLICT (customer_id, key) DO NOTHING;
-- 0 rows inserted: this key was seen before.
--   ROLLBACK, then SELECT request_hash, response for the key.
--   Same hash: return the stored response. Different hash: reject the request.
-- 1 row inserted: run the conditional UPDATEs, create the reservation,
--   log movements, then store the outcome:
UPDATE idempotency_keys SET response = $4
WHERE customer_id = $1 AND key = $2;
COMMIT;
```

Concurrency is handled by the primary key. If two copies of the same request arrive at once, the second `INSERT` waits on the first transaction's uncommitted key. When the first commits, the second sees the conflict, inserts nothing, and replays the stored response. If the first rolls back, the second inserts the key and proceeds normally. On a scaled-down test, five simultaneous copies of one request created exactly one reservation, and all five clients received the same reservation ID.

A few rules make this work in practice:

- **Scope keys to the caller.** The primary key is `(customer_id, key)`, so one customer cannot replay or block another's key.
- **Check the request hash.** If a client reuses a key with a different body, such as a different quantity, that is a client bug. Return an error rather than the old answer.
- **Store failures as well as successes.** If the first attempt got "sold out", the retry should also get "sold out", not a fresh attempt that might succeed after someone else's hold expired. The client makes a new key for a genuinely new attempt.
- **Expire old keys.** Delete keys older than 24 hours in batches using `idempotency_keys_created_idx`. Clients must not retry after that window.
- **Cover the payment call too.** Pass an idempotency key to the payment provider, derived from the reservation ID. Many payment APIs accept one. Then a retried confirm cannot charge twice either.

## Bottlenecks and failure modes

- **One hot row.** At about 1,000 reservations per second per row (illustrative), a release with more successful buyers than that per second will queue. Split stock across several rows, for example 10 rows of 100 units with a `bucket` column in the key. Each attempt picks a random bucket and tries the others if it is empty. Throughput rises roughly with the number of buckets. The cost is that "sold out" now means "all buckets are empty", which takes up to 10 cheap checks.
- **Lock queues during a release.** Even with fast failures after sell-out, the first seconds have thousands of waiters. Set `lock_timeout` for the reserve transaction, for example 200 ms, so a waiter gives up and the shopper sees "busy, try again" rather than a spinning page. A waiting room in front of checkout, which admits shoppers at a controlled rate, is the stronger fix.
- **Sweeper stops.** Expired reservations keep stock reserved, and a release looks sold out when it is not. Monitor the age of the oldest active reservation past its `expires_at`. As a safety net, the conditional update can treat holds as free once expired, but that needs a sum over reservations and is slower; the counter plus a reliable sweeper is the simpler design.
- **Deadlocks between sweeper and reservers.** The sweeper's `UPDATE ... FROM` touches inventory rows in an order the planner chooses, which may differ from the reserve path's sorted order. PostgreSQL detects the deadlock and aborts one transaction. Make the sweeper retry, and keep its batches small.
- **Counter drift.** A bug or a manual fix changes `reserved` without a ledger row. Run a nightly reconciliation comparing counters with sums of `inventory_movements`, and with active reservation lines, and alert on any difference.
- **Long transactions.** Calling the payment provider inside a reserve or confirm transaction holds the inventory lock for hundreds of milliseconds and destroys release-day throughput. Keep the network outside transactions.

## Trade-offs and alternatives

| Technique | Prevents | Costs | Use it for |
|---|---|---|---|
| Conditional `UPDATE ... WHERE free >= n` | Oversell and lost updates on one row | Only expresses rules that fit in `WHERE` | Every stock decrement, by default |
| `SELECT ... FOR UPDATE` | Stale reads during multi-row decisions | Longer locks, deadlock risk, lower throughput | Warehouse choice, split shipments, complex rules |
| `NOWAIT` / `lock_timeout` | Long lock queues | More "try again" errors | Release-day reservation attempts |
| SERIALIZABLE isolation | Every anomaly, without explicit locks | Aborts and retries under contention | Complex logic with low contention |
| Reservations with expiry | Holding locks during payment | A sweeper, a confirm-versus-expire race | Any purchase with a slow step |
| Idempotency keys | Duplicate actions from retries | A table, a retention job, client discipline | Every non-read API call |
| Bucketed stock rows | Single-row throughput limit | More complex reads and "sold out" checks | Releases beyond one row's capacity |
| In-memory counter in front of the database | Database load from losing attempts | Two sources of truth to reconcile | Very large releases, as a pre-filter only |

The last row deserves a warning. Some teams decrement a counter in an in-memory store first and only send winners to the database. That can absorb huge spikes. It must remain a filter: the database's conditional update and `CHECK` constraint still decide. If the in-memory counter and the database disagree, the database wins.

## Evolution

**At 10× (500,000 orders a day, releases of 10,000 units to 2 million people).** Ordinary traffic is still small for one primary: about 200 reservations per second at peak. Releases now exceed one row's throughput, so hot SKUs get bucketed stock, and a waiting room admits shoppers at a rate the database can serve. The movement ledger grows to about 90 GB a year, so it is partitioned by month and old partitions are archived.

**At 100× (5 million orders a day, many regions).** Inventory becomes its own service with its own database, separate from orders and payments. That breaks the single transaction across reservation and order creation, and the reservation model is what makes the split safe: the order service asks inventory for a reservation with an idempotency key, then confirms or releases it, and the sweeper guarantees that abandoned holds come back. Inventory can then be sharded by SKU, because a reservation for one line touches only that SKU's rows. Multi-line carts across shards become several reservations, one per shard, each with its own key and expiry, so no distributed transaction is needed.

## Interview walkthrough

Framed as a backend design interview: "Design inventory for flash sales so we never oversell."

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Number of units and buyers, payment duration, multi-item carts, warehouses, per-customer limits. State the invariant: reserved never exceeds on hand. |
| 5 to 10 min | Estimate | 5,000 attempts per second on one row; about 1,000 successful reservations per second per row if a commit takes about 1 ms. Losing attempts must not lock. |
| 10 to 18 min | Race | Draw read-then-write as a sequence diagram. Fix it with a conditional `UPDATE` and the `CHECK` constraint. Explain the re-check after the lock wait. |
| 18 to 25 min | Schema | `inventory` with `on_hand` and `reserved`; reservations and lines; movement ledger; idempotency keys. |
| 25 to 35 min | Deep dives | `FOR UPDATE` for warehouse choice and its costs; reservation state machine; sweeper with `SKIP LOCKED`; confirm versus expire race. |
| 35 to 42 min | Retries | Idempotency key inserted in the same transaction; concurrent duplicates wait on the primary key; payment provider key. |
| 42 to 45 min | Scale | Bucketed stock, waiting room, `lock_timeout`; inventory as a service with per-shard reservations at 100×. |

Likely follow-up questions:

- **"Why not just use SERIALIZABLE?"** It is correct, and simpler to reason about for complex logic. On a single hot row, though, most concurrent transactions would abort with serialization failures and retry, wasting work exactly when load is highest. A conditional update makes the conflict a short wait instead of an abort.
- **"Payment succeeded but the reservation had already expired. Now what?"** Confirm updates 0 rows. The API voids or refunds the payment, using the payment provider's idempotency key so the refund also happens once, and tells the customer. Optionally try to reserve again first, if stock is free.
- **"How do you show 'only 3 left' without hammering the primary?"** Read `on_hand - reserved` from a replica or a short-lived cache. It is a hint and can be a second stale; the reservation itself is the only decision.

## Further reading

- [PostgreSQL documentation: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html): how READ COMMITTED re-evaluates a `WHERE` clause after waiting for a concurrent update, and how SERIALIZABLE reports failures.
- [PostgreSQL documentation: explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html): row-level locks, deadlock detection and advice on lock ordering.
- [PostgreSQL documentation: the locking clause](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE): `FOR UPDATE`, `NOWAIT` and `SKIP LOCKED`.
- [PostgreSQL documentation: INSERT](https://www.postgresql.org/docs/current/sql-insert.html): `ON CONFLICT` behaviour, used for idempotency keys.
- [IETF draft: The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/): a proposed standard for sending idempotency keys over HTTP.
- [Designing robust and predictable APIs with idempotency (Stripe engineering blog)](https://stripe.com/blog/idempotency): a first-party account of idempotency keys in a payments API.
