---
title: "Design a ticket booking system"
slug: "12-ticket-booking"
number: 12
level: "advanced"
summary: "Sell 50,000 seats to 2 million people in minutes without overselling, using a virtual waiting room, seat holds with a TTL and concurrency-safe SQL."
afterLesson: "20-distributed-transactions-and-event-pipelines"
estimatedMinutes: 60
status: "review"
sources:
  - title: "PostgreSQL documentation: the locking clause (FOR UPDATE, NOWAIT, SKIP LOCKED)"
    url: "https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE"
  - title: "PostgreSQL documentation: transaction isolation"
    url: "https://www.postgresql.org/docs/current/transaction-iso.html"
  - title: "PostgreSQL documentation: explicit locking and deadlocks"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "Redis SET command (NX and PX options)"
    url: "https://redis.io/docs/latest/commands/set/"
  - title: "How to do distributed locking (Martin Kleppmann)"
    url: "https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html"
  - title: "Cloudflare Waiting Room documentation"
    url: "https://developers.cloudflare.com/waiting-room/"
---

## The problem

Tickets for a stadium tour go on sale at 10:00. The venue holds 50,000 seats. By 09:58, two million people have the page open, and at 10:00:00 most of them click at once. Every one of them wants the same few thousand good seats.

Two failures are unacceptable. **Overselling**: selling seat C-14 to two people, which means one of them is turned away at the gate. And **collapse**: the site falls over under the spike, nobody can buy anything, and the event makes the news for the wrong reasons. A third failure is merely bad: a shopper picks seats, types card details, and is told at the end that the seats are gone.

What makes this problem distinctive is the shape of the load. Most days, the system is quiet. Then a single event concentrates millions of users onto **one row set in one database**, a few hundred kilobytes of inventory. You cannot shard your way out of contention on the same 50,000 rows. The design has to control how many people reach the inventory, and make every operation on it short and safe.

This case study builds on [transactions and isolation](../../lessons/07-transactions-and-isolation/index.md), [caching](../../lessons/13-caching/index.md), [load balancing and traffic management](../../lessons/12-load-balancing-and-traffic-management/index.md) and [distributed transactions](../../lessons/20-distributed-transactions-and-event-pipelines/index.md). The payment step reuses the ideas from the [payment system case study](../11-payment-system/index.md).

## Requirements

### Functional

- Browse events and see a seat map with live availability.
- Select specific seats (reserved seating) or a quantity (general admission).
- Hold selected seats for a limited time while the shopper pays.
- Pay and receive tickets; release seats if the hold expires or the shopper abandons.
- For high-demand on-sales, place shoppers in a fair virtual waiting room.
- Enforce per-account ticket limits.

**Out of scope:** resale marketplace, dynamic pricing, venue map authoring, ticket transfer and gate scanning.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| No overselling | zero, enforced by the database | The defining correctness property. |
| Availability during on-sale | the site stays up for 2 M concurrent visitors | Collapse is worse than a queue. |
| Hold latency | p99 under 300 ms for a hold attempt | Fast feedback when a seat is taken. |
| Fairness | queue order not decided by refresh speed or bots | Trust in the platform. |
| Hold duration | 8 minutes, visible countdown | Long enough to pay, short enough to recycle seats. |
| Seat map freshness | within a few seconds | Stale maps cause failed holds, not oversells. |

Notice the split: overselling must be prevented by hard guarantees, while seat-map freshness only needs to be good enough. A stale map produces a failed hold attempt, which is annoying but correct. That lets us cache the map aggressively and keep strong consistency only where seats change hands.

## Estimates

Illustrative assumptions for one hot on-sale:

- 2,000,000 visitors arrive within about 5 minutes of the start: 2 M ÷ 300 s ≈ **6,700 arrivals per second**.
- If every visitor polled the seat map once per second with no queue: **≈ 2 M requests per second** against one event's inventory.
- 50,000 seats, average 2.5 tickets per order: about **20,000 orders** sell the event out.
- A shopper takes about 5 minutes from admission to payment. Assume 70% of admitted shoppers complete a purchase.

**Admission rate.** Suppose the business wants the event to sell out in roughly 30 minutes rather than 30 seconds, so the system stays calm and fair. 20,000 orders ÷ 30 min ≈ 667 orders per minute. At 70% conversion, admit about 950 shoppers per minute, roughly **16 per second**. Concurrent active shoppers ≈ 950/min × 5 min ≈ **4,750**.

**Load on inventory after the waiting room.**

- Seat map reads: 4,750 shoppers polling every 3 s ≈ 1,600 reads/s, served from a snapshot. The whole availability map is 50,000 seats × 2 bits ≈ **12.5 KB**.
- Hold attempts: about 16 admissions/s × perhaps 2 to 3 attempts each (some fail on contested seats) ≈ **50 hold transactions/s**.
- Confirmations: ≈ 11 orders/s.

**The waiting room turned a 2-million-request-per-second problem into a 50-write-per-second problem.** A single relational primary handles that comfortably. What remains hard is contention on specific popular seats, and the correctness of holds, expiry and payment.

**Waiting room load.** 2 M queued users polling their position every 20 s is 100,000 requests/s. We will make those requests nearly free, served from a CDN, so origin load does not grow with queue length.

Finally, honesty in the estimate: about 950 × 30 ≈ 28,500 people will be admitted before sell-out. Over 98% of the queue will not get tickets. The design must tell them quickly and clearly, rather than letting them wait for nothing.

## API

```text
POST /v1/queue/{eventId}/join
-> { "queueToken": "eyJ...", "number": 418223 }

GET  https://cdn.example.net/queue/{eventId}/status.json      (cached 2 s at the edge)
-> { "admittedThrough": 391500, "state": "admitting", "soldOut": false }

POST /v1/queue/{eventId}/admit        (with queueToken, once admittedThrough >= number)
-> { "accessToken": "eyJ...", "expiresAt": "2026-11-30T10:27:00Z" }

GET  /v1/events/{eventId}/availability            (with accessToken; cached snapshot)
POST /v1/events/{eventId}/holds                   (with accessToken, Idempotency-Key)
     { "seatIds": ["C-14", "C-15"] }
-> 201 { "holdId": "h_77", "expiresAt": "...", "seats": ["C-14", "C-15"] }
-> 409 { "error": "seats_unavailable", "unavailable": ["C-15"] }

DELETE /v1/holds/{holdId}
POST /v1/holds/{holdId}/checkout                   (Idempotency-Key, payment method token)
-> 201 { "orderId": "o_31", "state": "confirmed", "tickets": [...] }
```

Three design points:

- **The client computes its own queue position** from its `number` and the CDN-cached `admittedThrough`. Millions of status polls cost the origin almost nothing.
- **Tokens are signed and short-lived.** The queue token proves your place; the access token proves admission and is checked at the edge or gateway before any request reaches the booking service.
- **A hold is all-or-nothing** and returns which seats were lost, so the client can suggest alternatives immediately.

## Data model

```sql
CREATE TABLE seats (
  event_id        bigint      NOT NULL,
  seat_id         text        NOT NULL,   -- for example 'C-14'
  section         text        NOT NULL,
  price_tier      smallint    NOT NULL,
  status          text        NOT NULL DEFAULT 'available',  -- available | held | sold
  hold_id         uuid,
  hold_expires_at timestamptz,
  order_id        uuid,
  PRIMARY KEY (event_id, seat_id)
);

CREATE TABLE tickets (
  ticket_id uuid   PRIMARY KEY,
  order_id  uuid   NOT NULL,
  event_id  bigint NOT NULL,
  seat_id   text   NOT NULL,
  UNIQUE (event_id, seat_id)       -- the last line of defence against overselling
);
```

Other tables: `holds (hold_id, event_id, user_id, state, expires_at)`, `orders (order_id, user_id, event_id, hold_id, state, amount, payment_id)`, and for general admission `ga_inventory (event_id, section, bucket, available)`.

The seat lifecycle:

```mermaid
stateDiagram-v2
    [*] --> Available
    Available --> Held: hold succeeds
    Held --> Available: expiry or release
    Held --> PaymentPending: checkout starts
    PaymentPending --> Sold: payment authorised and seats confirmed
    PaymentPending --> Available: payment fails or times out
    Sold --> [*]
```

Notice that `Sold` is terminal in this design. Refunds create a new sellable seat record through an explicit operator action, never by flipping `Sold` back automatically.

## High-level design

```mermaid
flowchart LR
    U["Shoppers"] --> CDN["CDN and edge"]
    CDN --> WR["Waiting room service"]
    WR --> RQ[("Queue state")]
    CDN --> GW["Gateway checks access token"]
    GW --> BK["Booking service"]
    BK --> DB[("Inventory DB, primary per event shard")]
    BK --> PAY["Payment service"]
    DB --> SNAP["Availability snapshotter"]
    SNAP --> CDN
    SW["Hold expiry sweeper"] --> DB
```

Read the diagram from the left. Everything first hits the CDN edge, which serves static pages, the queue status file and the availability snapshot. The waiting room service hands out queue numbers and admission tokens. Only requests carrying a valid access token pass the gateway to the booking service, which is the only writer to the inventory database. A snapshotter publishes the availability bitmap every second, so seat-map reads never touch the primary. A sweeper tidies expired holds, although, as we will see, correctness does not depend on it.

```anim
{
  "type": "bars",
  "title": "Load that reaches each layer",
  "unit": "requests/s",
  "frames": [
    {
      "bars": [
        {
          "label": "No queue",
          "value": 2000000
        }
      ],
      "caption": "Without a waiting room, 2 million visitors polling each second hit inventory."
    },
    {
      "bars": [
        {
          "label": "No queue",
          "value": 2000000
        },
        {
          "label": "Queue polls",
          "value": 100000
        }
      ],
      "caption": "Queue status polls every 20 s are 100,000 per second, served by the CDN."
    },
    {
      "bars": [
        {
          "label": "No queue",
          "value": 2000000
        },
        {
          "label": "Queue polls",
          "value": 100000
        },
        {
          "label": "Seat map reads",
          "value": 1600
        }
      ],
      "caption": "4,750 admitted shoppers read about 1,600 snapshots per second."
    },
    {
      "bars": [
        {
          "label": "No queue",
          "value": 2000000
        },
        {
          "label": "Queue polls",
          "value": 100000
        },
        {
          "label": "Seat map reads",
          "value": 1600
        },
        {
          "label": "Hold writes",
          "value": 50
        },
        {
          "label": "Confirmations",
          "value": 11
        }
      ],
      "highlight": [
        "Hold writes",
        "Confirmations"
      ],
      "caption": "The primary sees about 50 holds and 11 confirmations per second."
    }
  ]
}
```

Notice that the bars for the database are too small to see: the edge and the waiting room absorb almost all of the load.

## Deep dives

### Deep dive 1: the virtual waiting room

The waiting room is admission control. Its job is to keep the number of active shoppers near a target (our 4,750) and to decide fairly who goes next.

```mermaid
flowchart TD
    A["Visitor arrives"] --> B{"Before on-sale?"}
    B -->|"yes"| L["Lobby"]
    B -->|"no"| Q["Append to queue"]
    L --> R["Random order at on-sale time"]
    R --> Q
    Q --> W["Wait, poll CDN status"]
    W --> AD["Admission controller advances watermark"]
    AD --> T["Access token issued"]
    T --> S["Shopping session, 8 min hold limit"]
```

**Fairness.** Everyone who arrives before the on-sale waits in a lobby, and at 10:00 the lobby is shuffled randomly. That removes the incentive to hammer refresh or to arrive with thousands of scripted browsers at 09:59:59.9. Arrivals after the start join the end of the queue in order.

**Queue numbers.** Each joiner gets a number from an atomic counter (for example `INCR` on an in-memory store, or a database sequence). The number goes into a signed queue token, so the client cannot forge a better position and the server does not need to look anything up to verify it.

**The admission controller** is a feedback loop that runs every few seconds:

```python
# Pseudocode: one tick of the admission controller for an event.
active = count_sessions_active_in_last(minutes=10)       # from access-token heartbeats
room = TARGET_ACTIVE - active                             # e.g. 4,750 - 4,600 = 150
if free_seats() == 0 and active_holds() == 0:
    publish_status(state="sold_out")                      # stop the queue honestly
elif free_seats() == 0:
    publish_status(state="paused")                        # holds may still expire
elif room > 0 and inventory_db_healthy():
    admitted_through = min(admitted_through + room, last_number_issued)
    publish_status(state="admitting", admitted_through=admitted_through)
```

The controller also watches database latency: if hold p99 rises, admit fewer. When everything is held or sold, it switches the queue to "paused" (seats may come back from expiring holds) or "sold out", so 2 million people stop waiting.

```anim
{
  "type": "array",
  "title": "The admission watermark moves through the queue",
  "caption": "Each cell is one minute of admissions, about 950 queue numbers.",
  "frames": [
    {
      "values": [
        "1-950",
        "951-1900",
        "1901-2850",
        "2851-3800",
        "3801-4750",
        "4751-5700",
        "5701-6650",
        "6651-7600"
      ],
      "pointers": {
        "admitted": 0
      },
      "highlight": [
        0
      ],
      "caption": "At 10:00 the lobby is shuffled and admission starts with the first numbers."
    },
    {
      "values": [
        "1-950",
        "951-1900",
        "1901-2850",
        "2851-3800",
        "3801-4750",
        "4751-5700",
        "5701-6650",
        "6651-7600"
      ],
      "pointers": {
        "admitted": 2
      },
      "done": [
        0,
        1
      ],
      "highlight": [
        2
      ],
      "caption": "At about 16 per second, the watermark passes 950 numbers each minute."
    },
    {
      "values": [
        "1-950",
        "951-1900",
        "1901-2850",
        "2851-3800",
        "3801-4750",
        "4751-5700",
        "5701-6650",
        "6651-7600"
      ],
      "pointers": {
        "admitted": 4
      },
      "done": [
        0,
        1,
        2,
        3
      ],
      "highlight": [
        4
      ],
      "caption": "After 5 minutes about 4,750 shoppers are active, the target."
    },
    {
      "values": [
        "1-950",
        "951-1900",
        "1901-2850",
        "2851-3800",
        "3801-4750",
        "4751-5700",
        "5701-6650",
        "6651-7600"
      ],
      "pointers": {
        "admitted": 5
      },
      "done": [
        0,
        1,
        2,
        3,
        4
      ],
      "muted": [
        0
      ],
      "highlight": [
        5
      ],
      "caption": "Early shoppers finish or time out, which frees room to admit the next block."
    }
  ]
}
```

Notice that the watermark advances only as fast as active sessions end, so the database sees a steady 16 admissions per second whatever the queue length.

**Bots.** Require a verified account to join, one queue slot per account, a CAPTCHA or proof-of-work at join, and purchase limits per account and per payment card. These raise the cost of automated buying; none of them is perfect, which is why limits are also enforced at checkout.

### Deep dive 2: seat holds with a TTL, in SQL

A hold reserves seats for 8 minutes without selling them. The rule: **a held seat whose `hold_expires_at` is in the past counts as available.** Expiry is evaluated lazily inside the same SQL that takes holds, so a crashed sweeper can delay the tidy-up of the seat map but can never cause a seat to be stuck or double sold.

Taking a hold on several seats, all or nothing:

```sql
BEGIN;  -- READ COMMITTED is enough here; see the explanation below

-- 1. Lock the requested rows in a fixed order (prevents deadlocks between
--    shoppers requesting overlapping seats). NOWAIT fails fast with
--    SQLSTATE 55P03 instead of queueing behind another shopper's transaction.
SELECT seat_id
  FROM seats
 WHERE event_id = $1 AND seat_id = ANY($2)
 ORDER BY seat_id
   FOR UPDATE NOWAIT;

-- 2. Take every seat that is free or whose hold has expired.
UPDATE seats
   SET status = 'held', hold_id = $3, hold_expires_at = now() + interval '8 minutes'
 WHERE event_id = $1
   AND seat_id = ANY($2)
   AND (status = 'available' OR (status = 'held' AND hold_expires_at < now()));

-- 3. Application: if rows updated <> cardinality($2), ROLLBACK and return 409.
INSERT INTO holds (hold_id, event_id, user_id, state, expires_at)
VALUES ($3, $1, $4, 'active', now() + interval '8 minutes');
COMMIT;
```

Why this is safe:

- **Row locks serialise competing holds on the same seat.** Two shoppers cannot both pass step 1 for seat C-14 at the same time. The second either gets error 55P03 immediately (with `NOWAIT`) or, without `NOWAIT`, waits and then sees the first shopper's committed `held` status. In PostgreSQL's READ COMMITTED mode, an `UPDATE` that waited on a locked row re-checks its `WHERE` clause against the newly committed version, so even the single `UPDATE` statement alone would not double-hold a seat.
- **Lock ordering prevents deadlocks.** Shopper A asks for C-14 and C-15, shopper B asks for C-15 and C-14. Without `ORDER BY`, each could lock one seat and wait for the other forever; PostgreSQL would detect the deadlock and abort one, after a delay. Sorting means both try C-14 first.
- **All or nothing.** Comparing the row count with the number requested and rolling back avoids partial holds that confuse shoppers.
- **Transactions are tiny.** No network calls happen inside them. Each holds locks for a few milliseconds, which keeps contention on hot seats short.

`NOWAIT` versus waiting is a UX choice: on a hot seat, failing in 2 ms with "C-15 was just taken, here are two nearby pairs" beats making the shopper wait behind someone else's transaction only to fail anyway.

**Best available.** Many shoppers do not want specific seats, just "the best 2 in price tier 1". Letting thousands pick from the same stale map makes them all collide on the same front-row seats. Server-side allocation spreads them out:

```sql
-- Pick 2 best free seats in tier 1, skipping rows another transaction is locking right now.
SELECT seat_id
  FROM seats
 WHERE event_id = $1 AND price_tier = 1
   AND (status = 'available' OR (status = 'held' AND hold_expires_at < now()))
 ORDER BY quality_rank
 LIMIT 2
   FOR UPDATE SKIP LOCKED;
```

`SKIP LOCKED` makes concurrent allocators pass over each other's in-flight rows instead of queueing on them. (A production version would also keep the pair adjacent, which needs a smarter query or an in-memory allocator per section; the locking idea is the same. The query assumes a `quality_rank` column on `seats`, omitted from the table above for brevity.)

### Deep dive 3: confirming a sale without overselling

Checkout crosses a system boundary: the payment provider. We must never hold a database lock while waiting on it, and we must handle a hold that expires mid-payment.

```mermaid
sequenceDiagram
    participant S as Shopper
    participant B as Booking service
    participant DB as Inventory DB
    participant P as Payment service
    S->>B: checkout hold h_77, Idempotency-Key
    B->>DB: hold active, extend once by 5 min, state payment_pending
    B->>P: authorise amount, idempotency key from order id
    P-->>B: authorised
    B->>DB: confirm seats where hold_id is h_77 and not expired, insert tickets
    alt confirm succeeded
        B->>P: capture
        B-->>S: 201 tickets
    else hold lost
        B->>P: void authorisation
        B-->>S: 409 seats no longer held
    end
```

The confirmation transaction:

```sql
BEGIN;
UPDATE seats
   SET status = 'sold', order_id = $2
 WHERE event_id = $1 AND hold_id = $3
   AND status = 'held' AND hold_expires_at > now();
-- Application: rows updated must equal the seats in the hold, else ROLLBACK and void payment.

INSERT INTO tickets (ticket_id, order_id, event_id, seat_id)
SELECT gen_random_uuid(), $2, event_id, seat_id
  FROM seats
 WHERE event_id = $1 AND order_id = $2;

UPDATE orders SET state = 'confirmed'
 WHERE order_id = $2 AND state = 'payment_authorized';
COMMIT;
```

The defence is layered:

1. The conditional `UPDATE` only sells seats still held by this hold and not expired.
2. `UNIQUE (event_id, seat_id)` on `tickets` makes a second ticket for the same seat impossible even if application logic has a bug.
3. **Authorise first, capture after confirming.** If confirmation fails, the buyer's card was only authorised, and we void it. The buyer is never charged for seats they did not get.

**Why extend the hold at checkout?** Without it, a shopper who starts paying at minute 7:50 loses the seats at 8:00 while the provider is still thinking. Extending once, to a bounded deadline, and marking the seats `payment_pending` covers normal payment latency without letting holds live forever. If the payment outcome is unknown (a provider timeout), the order stays pending while the payment system resolves it, as in the [payment case study](../11-payment-system/index.md); the seats stay reserved until the outcome is known or a hard deadline passes.

Every request in this flow carries an idempotency key, so a double-clicked "Pay" produces one order and one authorisation.

### Deep dive 4: hot rows, general admission and Redis

**General admission** has no seat IDs, just "10,000 standing tickets". The obvious design is one counter row:

```sql
UPDATE ga_inventory
   SET available = available - $3
 WHERE event_id = $1 AND section = $2 AND available >= $3
RETURNING available;
```

The `available >= $3` condition makes overselling impossible. But every purchase now locks the same row until its transaction commits. If a transaction holds that lock for about 5 ms (statement, commit, replication acknowledgement), the row supports at most about **200 updates per second**, regardless of how many cores the database has.

Fix it by **splitting the counter into buckets**: 20 rows of 500 tickets each. A hold picks a random bucket and tries the next one if it is empty. The ceiling rises to about 4,000 updates per second. The cost: "sold out" now means "all buckets at zero", and the last few tickets may need a sweep across buckets.

GA holds also need TTLs, but here lazy expiry does not work as neatly, because a counter has no per-ticket row to inspect. A GA hold is a row in `holds` with a quantity; a sweeper returns expired quantities to their buckets in a transaction that also marks the hold `expired`, so it cannot return the same quantity twice. If the sweeper stops, tickets stay unavailable longer than they should (lost sales), but nothing is oversold.

**Holds in Redis instead?** A common alternative keeps holds in an in-memory store: `SET hold:{event}:{seat} {holdId} NX PX 480000` takes a seat for 8 minutes only if nobody holds it, and a Lua script can take several seats atomically. It is fast and expiry is automatic. The costs: replication to replicas is asynchronous, so a failover can lose recently acknowledged holds, letting a second shopper hold a seat the first was promised. Kleppmann's analysis of distributed locks explains why time-based locks without fencing cannot guarantee exclusivity. That is acceptable only if the **database remains the authority at confirmation**: the conditional update and unique constraint still prevent overselling, and the Redis layer merely reduces database load. At our 50 holds per second, the database alone is simpler and stronger.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Thundering herd at 10:00 | origin collapse | lobby plus waiting room; static pages and status from CDN |
| Stale seat map | holds fail on taken seats | 1 s snapshots; fast 409 with alternatives; best-available allocation |
| Hot seats | lock waits and retries | `NOWAIT` fail-fast, `SKIP LOCKED` allocation, tiny transactions |
| GA counter row | 200 updates/s ceiling | bucketed counters |
| Deadlocks on multi-seat holds | aborted transactions | lock seats in sorted order |
| Hold expires mid-payment | paid but no seats | extend hold once at checkout; authorise then capture; void on failure |
| Sweeper down | seat map shows expired holds as taken | lazy expiry in SQL keeps correctness; alert on sweeper lag |
| Payment provider slow | holds pile up in `payment_pending` | hard deadline; admission controller slows when pending grows |
| Bots and scalpers | unfair queue, resale | lobby randomisation, account verification, per-account and per-card limits |
| Inventory primary fails | on-sale stops | synchronous standby in another zone; pause the queue during failover rather than admit into errors |

The last row reflects a general principle of this design: **the waiting room is also the circuit breaker**. When anything downstream is unhealthy, stop admitting. Shoppers waiting in a queue are far better off than shoppers admitted into errors.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Waiting room | protects inventory, fair, honest sold-out messaging | users wait; extra infrastructure | any on-sale where demand far exceeds supply |
| Open access with rate limits | no queue UX | refresh wars, unfair, risk of collapse | low-demand events |
| Pessimistic locking (`FOR UPDATE`) | simple, correct, fail-fast with `NOWAIT` | locks held per transaction | reserved seating, default choice |
| Optimistic (version column, retry) | no lock waits | high retry rate on hot seats | low contention inventory |
| Holds in DB | one source of truth, strong guarantees | DB load per hold | up to thousands of holds/s |
| Holds in Redis plus DB confirm | very high hold rate | weaker hold guarantee, two systems to reconcile | extreme hold rates, DB as final authority |
| Single GA counter | simplest | about 200 updates/s ceiling | small GA sections |
| Bucketed GA counters | many times the throughput | approximate "sold out" edge, sweep for last tickets | large GA sections |
| Lottery or ballot sale | no spike at all; fairest | delayed result; different product | extreme demand events |

The lottery deserves a mention in an interview. If demand is 40× supply, a registration window followed by a random draw removes the spike entirely. It is a product decision, but naming it shows you are solving the user's problem, not only the technical one.

## Evolution

**At 10× (many hot on-sales at once, or 500,000-seat festivals).** Shard inventory by `event_id`, so each event lives on one primary and different events do not contend. For a very large event, partition by section across shards and require a hold to stay within one section, so every hold remains a single-shard transaction. The waiting room becomes multi-tenant with an admission controller per event. Snapshotting moves to change-data capture from the inventory database.

**At 100× (global platform, many regions).** Each event is homed in the region closest to its venue, with a synchronous standby nearby; shoppers elsewhere tolerate the extra latency on writes, which are rare after the waiting room. The waiting room itself runs at the CDN edge, so queue joins and status polls never reach origin regions at all. Fraud and bot defence becomes a dedicated system with device and behaviour signals.

What does not change: admission control in front of a small inventory, short transactions with conditional updates, lazy hold expiry, and a unique constraint as the final guard.

## Interview walkthrough

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Reserved and GA seats, holds, payment, on-sale spikes. Invariant: never oversell. Ask about hold duration and fairness expectations. |
| 5 to 10 min | Estimate | 2 M visitors versus 50,000 seats; 20,000 orders; admit ~16/s for a 30-minute sell-out; ~50 holds/s. Conclude: the queue makes the database problem small. |
| 10 to 15 min | API | Queue join and token, CDN status file, holds with 409 and alternatives, checkout with idempotency key. |
| 15 to 20 min | Data | `seats` with status and hold expiry; `tickets` unique on `(event_id, seat_id)`; seat state machine. |
| 20 to 28 min | High-level | CDN, waiting room, gateway token check, booking service, inventory primary, snapshotter, sweeper. |
| 28 to 40 min | Deep dives | Hold SQL with lock ordering and `NOWAIT`; lazy expiry; checkout sequence with authorise, confirm, capture; GA hot row and buckets. |
| 40 to 45 min | Wrap-up | Waiting room as circuit breaker, bots, sharding by event and section at 10×, lottery as an alternative. |

Likely follow-up questions:

- **"Two users click the same seat at the same millisecond. Walk me through it."** Both transactions try to lock row C-14. One gets the lock and commits `held`. The other fails with 55P03 under `NOWAIT`, or waits and then its `UPDATE` re-checks the predicate, finds `held` and updates zero rows. Either way it returns 409.
- **"What if the hold sweeper is down for an hour?"** No correctness impact: the hold SQL treats expired holds as available. Only the seat map is less accurate until the snapshotter also applies the expiry rule.
- **"Why not SERIALIZABLE?"** It would also be correct, but it signals conflicts by aborting transactions with serialization failures that must be retried. Explicit row locks with fail-fast give clearer, cheaper behaviour for this specific contention pattern.

## Further reading

- [PostgreSQL: the locking clause](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE): exact semantics of `FOR UPDATE`, `NOWAIT` and `SKIP LOCKED` used in the hold queries.
- [PostgreSQL: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html): why an `UPDATE` in READ COMMITTED re-checks its condition after waiting on a row lock.
- [PostgreSQL: explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html): row locks and deadlock detection, the reason for sorted lock order.
- [Redis SET](https://redis.io/docs/latest/commands/set/): the `NX` and `PX` options behind TTL-based holds.
- [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html): why TTL locks alone cannot guarantee exclusivity, and why the database stays the authority.
- [Cloudflare Waiting Room documentation](https://developers.cloudflare.com/waiting-room/): one vendor's take on queue-based admission control, useful for seeing the knobs in practice.
