---
title: "Design inventory that never oversells"
subtitle: "Conditional updates, locks, reservations and idempotency"
---

<!-- layout: title -->
# Design inventory that never oversells
1,000 pairs, 200,000 shoppers, zero oversells

???
A shop releases a thousand pairs of sneakers to two hundred thousand waiting shoppers. Last time it sold eleven hundred and forty, and charged some customers twice. We will fix both problems with four database techniques, and see what each one costs under contention.

---

<!-- layout: numbers -->
# Release-day estimates (illustrative)
- **5,000** attempts per second on **one** row
- **~1 ms** lock hold per successful reservation
- **~1,000** successful reservations per second per row
- **299,000** attempts that must fail fast

???
All of the load lands on one inventory row. If each successful transaction holds the lock for about a millisecond, mostly waiting for the commit to reach disk, one row serves about a thousand reservations a second. The units sell out in about a second of lock time, and every attempt after that must be nearly free.

---

<!-- layout: diagram -->
# The race that oversold
```mermaid
sequenceDiagram
    participant A as Shopper A
    participant DB as Database
    participant B as Shopper B
    A->>DB: SELECT stock, gets 1
    B->>DB: SELECT stock, gets 1
    A->>DB: UPDATE stock = stock - 1
    B->>DB: UPDATE stock = stock - 1
    Note over A,B: stock is -1, two orders
```
Each statement is fine. The gap between read and write is the bug.

???
Both shoppers read one pair left, both decide to buy, and both write. Under read committed, nothing makes the read and the write atomic together. If the app writes a computed value instead, both write zero, and the counter silently loses an update while two orders exist.

---

<!-- layout: code -->
# Fix 1: check and change in one statement
```sql
UPDATE inventory
SET reserved = reserved + 1, updated_at = now()
WHERE sku_id = 42 AND warehouse_id = 1
  AND on_hand - reserved >= 1;
-- 1 row: reserved.  0 rows: not enough stock.

-- and the invariant, in the table definition:
CHECK (reserved <= on_hand)
```

???
The application only looks at how many rows were updated. The decision happens at the moment of the write, under the row lock. The check constraint is a second line of defence: even a buggy code path cannot store an oversold row.

---

<!-- layout: anim -->
# What happens under the lock
```anim
{
  "type": "sequence",
  "title": "Two shoppers, one pair",
  "participants": ["Shopper A", "Database", "Shopper B"],
  "messages": [
    { "from": "Shopper A", "to": "Database", "label": "UPDATE ... WHERE free >= 1", "caption": "A checks and reserves in one statement." },
    { "from": "Database", "to": "Shopper A", "label": "1 row, lock held", "caption": "The row is A's until A commits." },
    { "from": "Shopper B", "to": "Database", "label": "UPDATE ... WHERE free >= 1", "caption": "B tries the same row and waits." },
    { "from": "Shopper A", "to": "Database", "label": "COMMIT", "caption": "A commits; free stock is now 0." },
    { "from": "Database", "to": "Shopper B", "label": "re-check: 0 rows", "caption": "B's condition is re-evaluated on the new row and fails." }
  ]
}
```

???
Step through it. A takes the row lock. B waits. When A commits, PostgreSQL re-reads the committed row for B and evaluates its WHERE clause again. Free stock is zero, so B updates nothing. After sell-out, new attempts do not even wait, because a row that fails the condition is not locked.

---

<!-- layout: compare -->
# Fix 2: when logic does not fit in WHERE
## Conditional UPDATE
- One statement, shortest lock
- Locks only rows it changes
- Highest hot-row throughput
## SELECT ... FOR UPDATE
- Read, decide in app, then write
- Locks every row read
- Use for warehouse choice

???
Choosing the nearest warehouse that can fill a line needs all warehouses' stock at once, and it must not change while the app decides. Select for update gives you that, at the cost of holding locks across round trips. Use NOWAIT on release day for an instant try-again, and always lock in a consistent order.

---

<!-- layout: bullets -->
# Locks, deadlocks and errors
- Sort lines by `(sku_id, warehouse_id)` before locking
- `NOWAIT` fails fast with error **55P03**
- `SKIP LOCKED` suits queues, never stock decisions
- Deadlock: aborted after `deadlock_timeout`, error **40P01**
- SERIALIZABLE works, but aborts with **40001** under contention

???
Consistent lock order prevents most deadlocks. PostgreSQL detects the rest after one second by default and aborts one transaction, which the app retries. Serializable isolation would also prevent oversells, but on a single hot row most transactions would abort and retry exactly when load is highest.

---

<!-- layout: statement -->
# Hold stock for minutes, locks for milliseconds
A reservation row is the promise; the row lock is only the moment of decision.

???
Payment can take a minute or two. You cannot hold a row lock that long. So the reserve transaction takes the lock for milliseconds, increments reserved, and writes a reservation with an expiry time. The promise lives in data, not in a lock.

---

<!-- layout: diagram -->
# Reservation lifecycle
```mermaid
stateDiagram-v2
    [*] --> active
    active --> confirmed: paid in time
    active --> released: failed or cancelled
    active --> expired: sweeper
    confirmed --> [*]
    released --> [*]
    expired --> [*]
```
Every exit is a guarded update from active, so stock moves exactly once.

???
A reservation can only leave the active state once. Confirm requires active and not yet expired, and moves stock from reserved to sold. Release and expire give the stock back. Because each is guarded by status, a second attempt updates zero rows.

---

<!-- layout: bullets -->
# The expiry sweeper
- Partial index on `expires_at` **WHERE status = 'active'**
- Batches of 500 with `FOR UPDATE SKIP LOCKED`
- Status change, ledger rows and counters in **one statement**
- Confirm versus expire: first lock wins
- Loser of that race **voids the payment**

???
The partial index keeps the overdue search cheap. Skip locked lets several sweepers run and avoids rows a confirm is changing. If a payment succeeds just as the hold expires, whichever transaction locks the reservation first wins. If expiry wins, the API must void or refund the payment.

---

<!-- layout: code -->
# Fix 3: idempotency keys in the same transaction
```sql
BEGIN;
INSERT INTO idempotency_keys (customer_id, key, request_hash, response)
VALUES ($1, $2, $3, '{}')
ON CONFLICT (customer_id, key) DO NOTHING;
-- 0 rows: seen before. ROLLBACK and replay stored response.
-- 1 row: reserve stock, create reservation, log movements
UPDATE idempotency_keys SET response = $4
WHERE customer_id = $1 AND key = $2;
COMMIT;
```

???
The client generates one key per Buy press and sends it on every retry. Because the key and the reservation commit together, there is no state where one exists without the other. A concurrent duplicate waits on the primary key, then sees the conflict and replays the stored answer.

---

<!-- layout: bullets -->
# Idempotency rules
- Scope keys to the caller: `(customer_id, key)`
- Same key, different body: **reject**
- Store failures too: retry of "sold out" stays sold out
- Delete keys after **24 hours**
- Pass a key to the payment provider as well

???
Scoping stops one customer interfering with another's keys. A changed body under the same key is a client bug. Storing failures keeps answers stable. And the payment call needs its own key, derived from the reservation, so a retried confirm cannot charge twice.

---

<!-- layout: bullets -->
# When one row is not enough
- **Bucket** stock: 10 rows of 100 units
- `lock_timeout` of about 200 ms on reserve
- Waiting room admits buyers at a safe rate
- In-memory counter only as a **pre-filter**
- Nightly reconcile counters against the ledger

???
Splitting stock across buckets multiplies hot-row throughput, at the cost of checking several buckets before saying sold out. A lock timeout turns long queues into quick try-again responses. An in-memory counter can absorb spikes, but the database's conditional update and constraint remain the source of truth.

---

<!-- layout: quiz -->
# Payment succeeds just after the reservation expired. What should happen?
- Confirm anyway, because the customer paid
- Confirm updates 0 rows; void or refund the payment (correct)
- Increase on_hand to make room for the order
- Retry confirm until it succeeds

???
The guard requires an active, unexpired reservation, so confirm changes nothing. The stock may already belong to someone else. The API voids or refunds the payment, using the provider's idempotency key so that happens once, and tells the customer.

---

<!-- layout: recap -->
# Recap
- Read-then-write oversells; **check and change in one statement**
- `CHECK (reserved <= on_hand)` enforces the invariant
- `FOR UPDATE` for multi-row decisions, in sorted order
- **Reservations** hold stock during payment; a sweeper expires them
- **Idempotency keys** in the same transaction stop duplicates
- Hot rows: buckets, timeouts and a waiting room

???
The four techniques work together. The conditional update makes each decision atomic, explicit locks handle decisions that need more context, reservations stretch a promise over a slow payment, and idempotency keys make retries harmless. The database constraint guards the invariant whatever the application does.
