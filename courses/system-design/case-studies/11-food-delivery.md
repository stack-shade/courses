---
title: "Food Delivery"
slug: 11-food-delivery
order: 11
summary: "Design a three-sided food delivery marketplace: menu browsing, order placement with payment, an explicit order state machine across restaurant and courier, and dispatch timed to food readiness."
level: advanced
estimatedMinutes: 75
status: draft
prerequisites: [06-data-models-and-transactions, 08-caching, 11-asynchronous-processing, 15-partial-failure-timeouts-and-retries, 18-distributed-data-patterns]
tags: [marketplace, state-machine, saga, dispatch, eta, outbox]
lastReviewed: 2026-11-29
---

## Problem

A food delivery platform connects three parties: customers who browse menus and order, restaurants that accept and prepare orders, and couriers who pick up and deliver. An order passes through many hands in about 35 minutes, involves a payment, and can fail at almost any step: the restaurant is out of an item, the restaurant tablet is offline, no courier is nearby, the courier gets a flat tyre.

Compared with [Ride hailing](10-ride-hailing.md), the dispatch problem is different in one important way: the "pickup" is not ready immediately. The food has a preparation time, so sending a courier too early wastes courier time and makes them wait at the counter, while sending too late lets food go cold. The other centerpiece is a durable, explicit **order state machine** that coordinates three apps and several internal services without losing or duplicating an order.

## Requirements

### Functional

1. Customers browse restaurants near their address, filtered by cuisine, rating, delivery time and open status.
2. Customers view a menu with items, modifiers (size, extras) and prices; build a cart; see delivery fee and ETA.
3. Customers place an order and pay; the card is authorized at placement and captured at delivery.
4. Restaurants receive orders on a tablet, accept or reject them, update preparation time and mark them ready.
5. The system assigns a courier, who picks up and delivers; the customer tracks the courier live.
6. Customers and restaurants can cancel within rules; partial refunds for missing items.
7. Ratings and support tickets after delivery.

### Non-functional

1. Order placement: p99 under 1 s, and never lose an order whose payment was authorized.
2. Order state changes visible to all parties within 2 s.
3. Browsing: p99 under 300 ms; menu data can be up to 1 minute stale, but prices charged must match prices shown.
4. Availability: 99.95% for ordering at lunch and dinner peaks.
5. Every state transition is auditable for support and refunds.

## Assumptions and estimates

1. 5 million orders per day in one large country.
2. 25% of daily orders happen in the busiest single hour (dinner peak).
3. 50 million app sessions per day, each with about 20 browse API calls (lists, menus, search).
4. Browse traffic at peak hour is 4x its daily average rate.
5. 300,000 couriers online at peak, sending location every 5 seconds.
6. 400,000 active restaurants, each with a menu averaging 150 items; a full menu document is about 60 KB.
7. Each order produces about 12 state events; the order record plus items and events is about 5 KB.
8. Average basket value 450 INR; card, wallet and UPI payment methods.
9. Replication factor 3; retention of order data 3 years in hot storage.

**Orders**

- Average = `5,000,000 ÷ 86,400 ≈ 58 orders/s`.
- Peak hour = `5,000,000 × 0.25 ÷ 3,600 ≈ 347 orders/s`. Order writes are modest; the fan-out (payments, notifications, dispatch, events) multiplies them by about 12: `347 × 12 ≈ 4,200 events/s` at peak.

**Browsing**

- Calls per day = `50,000,000 × 20 = 1,000,000,000`. Average = `1 × 10^9 ÷ 86,400 ≈ 11,574 requests/s`; peak ≈ `46,296 requests/s`. This is the dominant read load, so it must be heavily cached.

**Courier locations**

- Peak = `300,000 ÷ 5 s = 60,000 updates/s`, about 100 bytes each: `6 MB/s`.

**Storage**

- Orders: `5,000,000 × 5 KB = 25 GB/day`. Three years: `25 GB × 365 × 3 = 27.4 TB`; with replication `82.1 TB`.
- Menus: `400,000 × 60 KB = 24 GB` per version; tiny, cacheable, and keeps a version history for price disputes (say 10 versions average: `240 GB`).
- Courier traces: `60,000 × 0.5 (average/peak) × 86,400 × 50 B ≈ 130 GB/day`; 60 days hot `7.8 TB`, replicated `23.3 TB`.

**Bandwidth**

- Browse egress at peak: assume 8 KB average JSON response (lists and partial menus, compressed): `46,296 × 8 KB ≈ 370 MB/s ≈ 3 Gbit/s`, most of it from CDN or cache. Images are served from a CDN separately and dominate total bytes.

## API

Customer-facing endpoints (see [API design](../lessons/05-api-design.md)):

```http
GET /v1/restaurants?lat=19.0760&lng=72.8777&cuisine=biryani&sort=eta&cursor=eyJvIjoyMH0
200 OK
{"items": [{"id": "rs_812", "name": "Spice Route", "etaMinutes": [28, 38], "deliveryFee": 2900,
            "rating": 4.4, "isOpen": true, "menuVersion": 57}],
 "nextCursor": "eyJvIjo0MH0"}
```

```http
GET /v1/restaurants/rs_812/menu?version=57
200 OK
Cache-Control: public, max-age=60
ETag: "rs_812-v57"
{"version": 57, "sections": [{"name": "Biryani", "items": [{"id": "it_1", "name": "Chicken Biryani",
  "price": 32000, "modifiers": [{"group": "Size", "options": [{"id": "m_l", "name": "Large", "price": 8000}]}],
  "available": true}]}]}
```

Placing an order references the menu version so the server can validate prices exactly as displayed:

```http
POST /v1/orders
Idempotency-Key: 6c4c2f1e-0f3b-4a52-9a8a-1b2c3d4e5f60
{"restaurantId": "rs_812", "menuVersion": 57,
 "items": [{"itemId": "it_1", "qty": 2, "modifiers": ["m_l"]}],
 "deliveryAddressId": "ad_19", "paymentMethodId": "pm_4", "tip": 3000,
 "expectedTotal": 85900}

201 Created
{"orderId": "or_5521", "state": "placed", "total": 85900, "currency": "INR",
 "etaWindow": ["2026-11-29T20:31:00+05:30", "2026-11-29T20:41:00+05:30"]}
```

If prices changed between display and order, the server returns `409 Conflict` with the new total so the app can confirm with the user. Amounts are in minor units (paise) to avoid floating-point rounding.

Restaurant tablet:

```http
POST /v1/merchant/orders/or_5521/accept
{"prepMinutes": 15}
200 OK {"state": "accepted", "readyAt": "2026-11-29T20:22:00+05:30"}

POST /v1/merchant/orders/or_5521/ready
200 OK {"state": "ready_for_pickup"}
```

Courier app:

```http
POST /v1/courier/tasks/tk_77/accept      -> 200 {"orderId": "or_5521", "pickupBy": "..."}
POST /v1/courier/tasks/tk_77/picked-up    -> 200 {"state": "picked_up"}
POST /v1/courier/tasks/tk_77/delivered    {"proof": {"type": "otp", "value": "4821"}} -> 200
```

Live updates for all three apps arrive over a push channel as `{"orderId": "or_5521", "state": "courier_assigned", "version": 5}`.

## Data model

| Store | Key / schema | Access pattern |
|---|---|---|
| `orders` (relational, sharded by `order_id`) | `order_id UUID PK, customer_id, restaurant_id, courier_id NULL, state VARCHAR(32), version INT, menu_version INT, subtotal BIGINT, fees BIGINT, tip BIGINT, total BIGINT, currency CHAR(3), placed_at, ready_at NULL, delivered_at NULL` | Point read/update by id; conditional updates on version |
| `order_items` | `order_id, line_no, item_id, name_snapshot, unit_price BIGINT, qty INT, modifiers JSONB` PK `(order_id, line_no)` | Written once at placement |
| `order_events` | `order_id, seq INT, from_state, to_state, actor ENUM(customer, merchant, courier, system), reason, ts` PK `(order_id, seq)` | Append; support timeline |
| `outbox` | `id BIGSERIAL PK, aggregate_id, event_type, payload JSONB, created_at, published_at NULL` | Inserted in the same transaction as the state change; relayed to the event log |
| Secondary indexes | `(restaurant_id, state, placed_at)` and `(customer_id, placed_at DESC)` | Merchant active orders; customer history |
| `menus` (document store) | key `(restaurant_id, version)`; full menu JSON | Read via cache by version; new version on every edit |
| `restaurant_status` (cache + DB) | `restaurant_id, is_open, busy_level, avg_prep_minutes, tablet_last_seen` | Read on every list; updated by merchant and by heartbeat |
| `courier_state` (in-memory per zone) | `courier_id, zone_id, h3_cell, status, current_tasks[], updated_at, version` | 60k writes/s; read by dispatch |
| `dispatch_tasks` | `task_id PK, order_id, courier_id NULL, state, pickup_eta, offered_at, expires_at` | Dispatch-owned |

Prices are **snapshotted into `order_items`** at placement. A menu edit later never changes what an existing order costs, and refunds are computed from the snapshot. This is a common source of bugs when teams join to the live menu instead.

## High-level design

```mermaid
flowchart TB
  CA[Customer app] --> GW[API gateway]
  MA[Merchant tablet] --> GW
  CO[Courier app] --> GW
  GW --> BR[Browse service]
  BR --> SRCH[(Search index: restaurants by geo + cuisine)]
  BR --> MC[(Menu cache)]
  GW --> ORD[Order service]
  ORD --> ODB[(Orders DB + outbox)]
  ORD --> PAY[Payments service]
  ODB -->|outbox relay| BUS[(Event log)]
  BUS --> DISP[Dispatch service]
  BUS --> NOTIF[Notification / push]
  BUS --> ETA[ETA + prep-time models]
  DISP --> CS[(Courier state by zone)]
  CO -->|locations| LOC[Location ingest] --> CS
  DISP -->|assign / reassign| ORD
  NOTIF --> CA & MA & CO
```

Notice that only the order service writes order state; dispatch, payments and merchants request transitions through it, which keeps one authority for the state machine.

Browsing is a read-optimized path: a search index (geo filter plus text) returns candidate restaurants, the browse service joins live open/busy status from a cache, and menus come from a versioned cache backed by a CDN. Ordering is a write path that must be correct; it uses a relational store with transactions and a transactional outbox (see [Distributed data patterns](../lessons/18-distributed-data-patterns.md)).

The critical path is placing an order:

```mermaid
sequenceDiagram
  participant C as Customer app
  participant O as Order service
  participant P as Payments
  participant DB as Orders DB
  participant B as Event log
  participant M as Merchant tablet
  C->>O: POST /v1/orders (Idempotency-Key, menuVersion 57)
  O->>O: check idempotency key, load menu v57, price cart
  O->>P: authorize 859.00 INR (800 food + 29 fee + 30 tip) (idempotency = orderId)
  P-->>O: authorized auth_93
  O->>DB: BEGIN; insert order state=placed, items, event, outbox row; COMMIT
  O-->>C: 201 orderId, state=placed
  DB-->>B: outbox relay publishes order.placed
  B-->>M: push new order (sound + screen)
  M->>O: accept, prepMinutes=15
  O->>DB: CAS placed->accepted, outbox order.accepted
  DB-->>B: order.accepted
  Note over B: dispatch plans courier to arrive near readyAt
```

Notice that authorization happens before the order row exists, so if the database write fails the order service must void the authorization; the idempotency key makes the client's retry safe either way.

## Deep dives

### 1. The order state machine

An explicit state machine prevents the most common class of marketplace bugs: actions performed in the wrong state, such as a courier marking an order picked up after the customer cancelled, or a refund issued twice.

```mermaid
stateDiagram-v2
  [*] --> placed
  placed --> accepted: merchant accepts
  placed --> rejected: merchant rejects / no response in 5 min
  accepted --> preparing: prep started
  preparing --> ready_for_pickup: merchant marks ready
  accepted --> courier_assigned: dispatch assigns (may happen before ready)
  preparing --> courier_assigned
  ready_for_pickup --> courier_assigned
  courier_assigned --> picked_up: courier confirms pickup
  picked_up --> delivered: proof of delivery
  placed --> cancelled: customer cancels (free)
  accepted --> cancelled: customer or support cancels (fee rules)
  rejected --> [*]
  delivered --> [*]
  cancelled --> [*]
```

Notice that courier assignment is orthogonal to preparation; in practice we model it as a separate sub-state (`courier: none | assigned | at_restaurant`) on the order rather than multiplying states.

Implementation rules:

1. **One transition table in code**, mapping `(current_state, command, actor) -> next_state` plus side effects. Unknown combinations are rejected with `409`.
2. **Conditional update**: `UPDATE orders SET state = 'picked_up', version = version + 1 WHERE order_id = ? AND state = 'courier_assigned' AND version = ?`. Zero rows means a concurrent change won; re-read and decide.
3. **Same-transaction outbox**: the state change, the `order_events` row and the `outbox` row commit together. A relay publishes outbox rows to the event log and marks them published. Consumers may see an event twice (relay crash after publish, before marking), so every consumer is idempotent by `(order_id, seq)`.
4. **Timers as events**: "merchant did not respond in 5 minutes" is a durable timer (a scheduled job, see [Distributed job scheduler](15-distributed-job-scheduler.md)) that issues a `timeout` command. The command is ignored if the order has already moved on, because the transition table rejects it.

**The payment saga.** Order placement and delivery span several services, so we cannot use one database transaction. Instead each step has a compensating action (see [Asynchronous processing](../lessons/11-asynchronous-processing.md)):

| Step | Action | Compensation |
|---|---|---|
| Place | Authorize card for total | Void authorization |
| Merchant rejects or times out | (none) | Void authorization, notify customer |
| Customer cancels after accept | Capture cancellation fee only | Void remainder |
| Delivered | Capture final amount (may be lower after item adjustments) | Refund (partial or full) |
| Missing item reported | (none) | Partial refund from item snapshot |

Authorization holds expire after a few days depending on card network rules, so capture must happen promptly; a nightly job alerts on any delivered order without a capture.

### 2. Dispatch timed to food readiness

The goal is for the courier to arrive at the restaurant just as the food becomes ready. Define:

- `ready_at` = acceptance time + predicted preparation time (from the merchant's estimate, corrected by a model of that restaurant's historical accuracy and current load).
- `travel_to_restaurant(c)` = road ETA from courier `c` to the restaurant.
- Ideal dispatch moment for courier c: `ready_at - travel_to_restaurant(c)`.

Dispatch therefore does not assign immediately on `order.accepted`. It puts the order into a **planning pool** for its zone. Every 10-20 seconds, a zone planner takes all unassigned orders whose ideal dispatch moment is near, and all available or soon-available couriers (including couriers finishing a delivery nearby), and solves an assignment that minimizes a cost combining:

- courier wait at restaurant (wasted courier time),
- food wait after ready (food quality),
- predicted delivery lateness versus the promised window,
- courier travel distance.

**Batching (stacking)**: two orders from the same restaurant, or nearby restaurants, going in a similar direction, can be assigned to one courier if the second customer's delay is under a threshold (for example 8 minutes). This raises courier utilization, the main unit-economics lever, at a small cost to delivery time.

**Offers and reassignment**: the courier gets an offer with 30 seconds to accept. Decline or timeout returns the order to the pool with higher priority. If an assigned courier stops moving or goes offline for more than 2 minutes before pickup, dispatch reassigns and the order service records `courier_unassigned` then `courier_assigned` with the new courier. Each assignment carries a task id and the order's version, so a stale "picked up" from the previous courier is rejected.

**Zones.** Dispatch is partitioned by delivery zone (a city split into areas of a few km). Each zone has one planner leader with a lease, like the city dispatch owner in ride hailing, so there is a single decision maker for a set of couriers and orders.

### 3. ETAs, restaurant capacity and graceful overload

The ETA promised at checkout is the sum of several predictions:

`ETA = merchant_accept_delay + prep_time + max(0, courier_arrival - ready) + handoff_time + travel_to_customer + dropoff_time`

Each term is predicted by a model trained on historical `order_events` timestamps and courier traces. The customer sees a window (for example 28-38 minutes) rather than a point, because the error of a sum of predictions is large.

Restaurant overload is a real failure mode: a viral promotion sends 200 orders to a kitchen that handles 30 per hour. Protections:

- **Busy signal**: the merchant can set "busy" (adds prep time) or pause ordering; the browse service hides paused restaurants within 60 seconds.
- **Automatic throttling**: the platform tracks open orders per restaurant; above a configurable threshold it increases displayed ETA and eventually marks the restaurant temporarily unavailable.
- **Tablet heartbeat**: if the tablet has not sent a heartbeat for 3 minutes, the restaurant is hidden and new orders are not sent, which prevents orders to a closed kitchen.

Courier supply overload (rain, festivals) is handled by expanding delivery fee and showing longer ETAs, shrinking delivery radius per restaurant, and, as a last resort, limiting order intake per zone so the platform does not promise what it cannot deliver. Throttling intake is better than accepting orders that will arrive cold.

## Alternatives considered

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Order coordination | Order service owns state, saga with compensations | Distributed transaction (two-phase commit) across order, payment, dispatch | 2PC blocks on any participant failure and external payment providers do not support it |
| Event publication | Transactional outbox | Write DB then publish to log in application code | Dual writes lose or duplicate events on crash |
| Orchestration | Order service as orchestrator | Choreography (each service reacts to others' events) | With many steps and compensations, an explicit orchestrator is easier to reason about and debug |
| Dispatch timing | Planning pool with ready-time targeting | Assign nearest courier at acceptance | Immediate assignment wastes courier time waiting for food |
| Menu reads | Versioned immutable documents + CDN | Query relational menu tables per request | Menus are read 1,000x more than written; versions make caching trivially correct |
| Payment | Authorize at placement, capture at delivery | Charge at placement | Final amount changes with substitutions and missing items; capture-later avoids refunds |

## Bottlenecks and failure modes

- **Dinner spike**: 347 orders/s with 12x fan-out; event log partitions and consumers must be sized for peak, and the browse cache must hold menus for all open restaurants.
- **Payment provider latency**: authorization is on the critical path. Set a timeout (3 s), retry once with the same idempotency key, and if the outcome is unknown, record the order as `payment_pending` and resolve asynchronously rather than charging twice. See [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).
- **Outbox relay lag**: if the relay stalls, merchants do not see new orders. Monitor outbox age; alert when the oldest unpublished row is older than 10 seconds.
- **Merchant tablet offline**: orders time out and are rejected automatically, with an immediate void and an apology credit; an IVR phone call to the restaurant is a common fallback.
- **Zone planner failure**: a standby takes the lease within seconds; it rebuilds the pool from orders in `accepted` or `ready_for_pickup` without a courier.
- **Hot restaurant**: a single restaurant's order list query is fine; the risk is the kitchen, handled by throttling above.

## Security and abuse

- **Refund abuse**: customers claiming missing items repeatedly. Track claim rate per customer, require photos above thresholds, and use the item snapshot to cap refunds at the item price.
- **Courier fraud**: marking delivered without delivering. Require proof of delivery (OTP for high-value orders, photo, or geofence check within 100 m of the address).
- **Promotion abuse**: new-user coupons farmed with fake accounts. Device fingerprinting, phone verification, payment-instrument uniqueness.
- **Merchant fraud**: fake orders to collect platform-funded discounts; anomaly detection on order patterns between the same customers and merchants.
- **Data protection**: delivery addresses and phone numbers are personal data. Couriers get a masked phone number (call bridging) and see the address only after pickup; access is removed after delivery. Payment card data never touches the order service; it holds only tokenized payment method ids. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs**:

- 99.95% of `POST /v1/orders` succeed (excluding payment declines) within 1 s at peak.
- 99% of state changes delivered to all parties within 2 s.
- 90% of orders delivered within their promised window (a product SLO owned jointly with operations).
- Zero orders with an authorized payment and no order record after 10 minutes (reconciled hourly).

**Key metrics**: orders/minute by zone; acceptance latency by merchant; prep-time prediction error; courier wait at restaurant; food wait after ready; assignment latency; reassignment rate; on-time rate; cancellation rate by reason; outbox lag; payment authorization success rate and latency.

**Alerts**: order success rate drops 2 percentage points below the same hour last week; outbox lag above 10 s; zone unassigned orders older than 10 minutes above a threshold; authorization success below 95%; a merchant with more than 5 consecutive timeouts. See [Observability](../lessons/20-observability.md).

**Cost drivers**: courier payments dominate the business but not the infrastructure. On the infrastructure side: browse traffic (cache and CDN), image CDN egress, ETA and dispatch compute, the event log, and support tooling. Courier utilization (deliveries per courier-hour) is the most important metric for unit economics and is directly affected by dispatch quality.

## Evolution

**At 10x (50 million orders/day across many countries):** run regional deployments per country for data residency and blast-radius control; shard orders by region and then by order id; move dispatch to per-zone services with continuous optimization; add grocery and retail with different prep characteristics (picking time instead of cooking time) and partial-fulfillment states.

**At 100x:** the platform becomes general logistics. The order state machine becomes a configurable workflow engine (different verticals have different states), dispatch plans multi-stop routes across verticals, and demand forecasting drives courier scheduling hours ahead. The fundamentals stay: one owner per order's state, transactional outbox, idempotent consumers, sagas with compensation, and dispatch partitioned by geography.

## Interview-style questions

1. Why snapshot item prices into the order instead of referencing the menu?

<details><summary>Answer</summary>

Menus change frequently (prices, availability, item names). The amount charged and any later refund must reflect what the customer saw and accepted. Snapshotting at placement makes the order self-contained and immutable with respect to menu edits, and lets support explain charges years later. Referencing the live menu silently changes historical orders.
</details>

2. The order service authorizes the card, then crashes before writing the order. What happens?

<details><summary>Answer</summary>

The client times out and retries with the same idempotency key. The order service sees no committed order for that key and repeats the flow; because the authorization call used the order id (or idempotency key) as its idempotency key with the payment provider, the provider returns the existing authorization instead of creating a second one. If the client never retries, a reconciliation job finds authorizations without orders and voids them.
</details>

3. Why not assign the nearest courier as soon as the restaurant accepts?

<details><summary>Answer</summary>

Food may not be ready for 15-25 minutes. An early courier waits at the restaurant, which wastes paid courier time and reduces the number of deliveries the fleet can do. Planning around predicted ready time, with a pool and periodic optimization, keeps couriers productive and lets the planner batch compatible orders.
</details>

4. How do you guarantee every consumer sees every order event exactly once?

<details><summary>Answer</summary>

You do not get exactly-once delivery across a network; you get at-least-once delivery plus idempotent processing. The outbox relay may publish an event twice, so each event carries `(order_id, seq)`, and consumers record the highest processed sequence per order (or use a dedupe table) and skip duplicates. The combined effect is exactly-once processing.
</details>

5. It starts raining heavily and courier supply drops 40%. What should the system do?

<details><summary>Answer</summary>

Increase displayed ETAs and delivery fees so expectations match reality, increase courier incentives to raise supply, shrink delivery radius so trips are shorter, increase batching thresholds, and if needed throttle order intake per zone. Accepting orders that cannot be delivered in time produces cancellations and refunds, which is worse than temporary unavailability.
</details>

## Further reading

- [Pattern: Transactional outbox (microservices.io, Chris Richardson)](https://microservices.io/patterns/data/transactional-outbox.html) - concise reference for the outbox pattern used for order events.
- [Pattern: Saga (microservices.io)](https://microservices.io/patterns/data/saga.html) - orchestration and choreography sagas with compensating transactions.
- [Sagas (Garcia-Molina and Salem, 1987)](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf) - the original paper defining long-lived transactions with compensations.
- [Stripe: Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method) - official documentation of authorize-then-capture flows and hold expiry.
- [H3 documentation](https://h3geo.org/docs/) - cell indexing usable for courier zones and supply heatmaps.
- Course lessons: [Data models and transactions](../lessons/06-data-models-and-transactions.md), [Asynchronous processing](../lessons/11-asynchronous-processing.md), [Distributed data patterns](../lessons/18-distributed-data-patterns.md).
