---
title: "Design a ticket booking system"
subtitle: "Waiting rooms, seat holds and no overselling"
---

<!-- layout: title -->
# Design a ticket booking system
Sell 50,000 seats to 2 million people without overselling

???
This case study designs a ticketing system for a hot on-sale. Millions of people arrive at the same second for a small, fixed inventory. We follow the 45-minute review method and focus on admission control and concurrency-safe SQL.

---

<!-- layout: bullets -->
# Scope and invariant
- Reserved seats and general admission
- Hold seats for **8 minutes** while paying
- Fair virtual waiting room for hot on-sales
- Out of scope: resale, dynamic pricing, gate scanning
- Invariant: **never sell a seat twice**

???
We keep browsing, holds, checkout and the waiting room. The invariant is no overselling, enforced by the database. Seat map freshness is a softer goal, because a stale map only causes a failed hold, not an oversell.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **2,000,000** visitors for **50,000** seats
- **~2 M req/s** if everyone polls with no queue
- **~16/s** admissions for a 30-minute sell-out
- **~50** hold transactions/s after the waiting room

???
Without a queue, two million people polling once a second is two million requests per second at one event's inventory. If we admit about sixteen shoppers per second, we sell out in thirty minutes and the database sees about fifty holds per second. The waiting room changes the problem's size completely.

---

<!-- layout: statement -->
# You cannot shard your way out of 50,000 hot rows
So control who reaches them, and keep every transaction tiny.

???
All demand lands on one event's seats in one database. Sharding helps across events but not within one hot event. The design therefore limits admission and makes every operation on inventory short and safe.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
    U["Shoppers"] --> CDN["CDN edge"]
    CDN --> WR["Waiting room"]
    CDN --> GW["Gateway: token check"]
    GW --> BK["Booking service"]
    BK --> DB[("Inventory DB")]
    BK --> PAY["Payment service"]
    DB --> SNAP["Availability snapshots"]
    SNAP --> CDN
```
Only admitted shoppers with valid tokens reach the booking service.

???
Everything hits the CDN first: static pages, queue status and seat-map snapshots. The waiting room issues admission tokens, and the gateway rejects requests without one. The booking service is the only writer to inventory, and snapshots keep reads off the primary.

---

<!-- layout: bullets -->
# The waiting room
- Lobby before on-sale, **shuffled randomly** at start
- Queue number in a signed token
- Client computes position from CDN-cached watermark
- Controller admits to a target of active shoppers
- Pauses or announces sold out honestly

???
Randomising the lobby removes the incentive to refresh or flood the start time with bots. The client compares its number with a watermark cached at the CDN, so millions of polls cost the origin almost nothing. The admission controller is a feedback loop on active sessions and database health.

---

<!-- layout: anim -->
# From queue to a held seat
```anim
{
  "type": "graph",
  "title": "From queue to a held seat",
  "nodes": [
    {
      "id": "u",
      "label": "Shopper",
      "col": 0,
      "row": 1
    },
    {
      "id": "cdn",
      "label": "CDN edge",
      "col": 1,
      "row": 1
    },
    {
      "id": "wr",
      "label": "Waiting room",
      "col": 2,
      "row": 0
    },
    {
      "id": "gw",
      "label": "Gateway",
      "col": 2,
      "row": 2
    },
    {
      "id": "bk",
      "label": "Booking",
      "col": 3,
      "row": 2
    },
    {
      "id": "db",
      "label": "Inventory DB",
      "col": 4,
      "row": 2
    }
  ],
  "edges": [
    {
      "from": "u",
      "to": "cdn"
    },
    {
      "from": "cdn",
      "to": "wr",
      "label": "join"
    },
    {
      "from": "cdn",
      "to": "gw",
      "label": "token"
    },
    {
      "from": "gw",
      "to": "bk"
    },
    {
      "from": "bk",
      "to": "db",
      "label": "hold"
    }
  ],
  "frames": [
    {
      "active": [
        "u",
        "cdn"
      ],
      "edges": [
        [
          "u",
          "cdn"
        ]
      ],
      "status": {
        "cdn": "6,700/s"
      },
      "caption": "About 6,700 visitors per second arrive at the CDN edge."
    },
    {
      "active": [
        "cdn",
        "wr"
      ],
      "edges": [
        [
          "cdn",
          "wr"
        ]
      ],
      "status": {
        "wr": "queued"
      },
      "caption": "Each gets a signed queue number and polls a cached status file."
    },
    {
      "active": [
        "wr"
      ],
      "status": {
        "wr": "16/s admit"
      },
      "caption": "The controller admits about 16 shoppers per second with access tokens."
    },
    {
      "active": [
        "cdn",
        "gw",
        "bk"
      ],
      "edges": [
        [
          "cdn",
          "gw"
        ],
        [
          "gw",
          "bk"
        ]
      ],
      "caption": "Only requests with a valid token pass the gateway to booking."
    },
    {
      "active": [
        "bk",
        "db"
      ],
      "edges": [
        [
          "bk",
          "db"
        ]
      ],
      "status": {
        "db": "50 holds/s"
      },
      "caption": "The inventory primary sees about 50 hold transactions per second."
    }
  ]
}
```

???
Follow one shopper through the system. The edge absorbs the arrival spike and the queue polling. The admission controller lets about sixteen shoppers per second through with access tokens. By the time a request reaches the inventory database, the load is about fifty holds per second.

---

<!-- layout: code -->
# Taking a hold, all or nothing
```sql
SELECT seat_id FROM seats
 WHERE event_id = $1 AND seat_id = ANY($2)
 ORDER BY seat_id
   FOR UPDATE NOWAIT;
UPDATE seats
   SET status = 'held', hold_id = $3,
       hold_expires_at = now() + interval '8 minutes'
 WHERE event_id = $1 AND seat_id = ANY($2)
   AND (status = 'available'
        OR (status = 'held' AND hold_expires_at < now()));
-- rows updated <> seats requested: ROLLBACK, 409
```

???
First we lock the requested rows in sorted order, which prevents deadlocks between overlapping requests. NOWAIT fails fast if another shopper is mid-transaction on the same seat. Then we take every seat that is free or whose hold expired, and roll back unless we got them all.

---

<!-- layout: statement -->
# An expired hold is simply an available seat
Lazy expiry in the SQL means a dead sweeper can never cause an oversell.

???
We do not rely on a background job to release holds for correctness. The hold query itself treats an expired hold as free. The sweeper only tidies up the seat map, and if it stops, nothing is sold twice.

---

<!-- layout: compare -->
# NOWAIT versus SKIP LOCKED
## `FOR UPDATE NOWAIT`
- Shopper picked specific seats
- Fail in milliseconds if contested
- Return 409 with nearby alternatives
## `FOR UPDATE SKIP LOCKED`
- Shopper wants "best 2 in tier 1"
- Allocators skip each other's rows
- Spreads demand off the same seats

???
Two locking modes for two shopper intents. When someone picked exact seats, fail fast and suggest alternatives. When someone wants best available, let the server allocate and skip rows other transactions are touching, so shoppers stop colliding on the front row.

---

<!-- layout: diagram -->
# Checkout: authorise, confirm, capture
```mermaid
sequenceDiagram
    participant S as Shopper
    participant B as Booking
    participant DB as Inventory DB
    participant P as Payments
    S->>B: checkout hold, Idempotency-Key
    B->>DB: extend hold once, payment_pending
    B->>P: authorise
    B->>DB: confirm if still held, insert tickets
    B->>P: capture, or void if confirm failed
```
Never hold a lock while waiting on the payment provider.

???
We extend the hold once so payment latency does not lose the seats. We authorise the card, then confirm seats in a short transaction that only succeeds if the hold is still ours. Only then do we capture; if confirmation failed, we void and the buyer is never charged.

---

<!-- layout: bullets -->
# Three layers against overselling
- Row locks serialise competing holds on a seat
- Conditional update sells only our unexpired hold
- `UNIQUE (event_id, seat_id)` on tickets
- Authorise before confirm; capture after
- Idempotency keys on hold and checkout

???
Defence in depth. Locks and conditional updates handle normal races. The unique constraint on tickets catches application bugs. And the payment ordering ensures nobody pays for seats they did not get.

---

<!-- layout: numbers -->
# General admission hot row
- **1** counter row serialises every GA purchase
- **~5 ms** lock time caps it near **200 updates/s**
- **20** buckets of 500 tickets raise it to **~4,000/s**
- **`available >= n`** in the WHERE prevents overselling

???
General admission is a counter, and a single counter row is a single lock. At five milliseconds per transaction, that is about two hundred purchases per second. Splitting it into buckets multiplies throughput, at the cost of a slightly fuzzy sold-out edge.

---

<!-- layout: compare -->
# Holds in DB versus Redis
## Database holds
- One source of truth
- Strong guarantees, simple recovery
- Enough for thousands of holds/s
## Redis `SET NX PX` holds
- Very fast, automatic TTL
- Failover can lose acknowledged holds
- DB must still decide at confirm

???
Redis holds are attractive but replication is asynchronous, so a failover can hand the same seat to two shoppers. That is tolerable only if the database remains the authority at confirmation. At fifty holds per second, the database alone is simpler and stronger.

---

<!-- layout: quiz -->
# The hold sweeper has been down for an hour. What breaks?
- Seats get double sold
- Expired holds block seats forever
- Only the seat map is less accurate (correct)
- The waiting room stops admitting

???
Correctness lives in the hold SQL, which treats expired holds as available. So nothing is oversold and no seat is stuck. The seat map may show some seats as taken until snapshots apply the same expiry rule.

---

<!-- layout: recap -->
# Recap
- Waiting room turns 2 M req/s into ~50 writes/s
- Sorted `FOR UPDATE NOWAIT` for all-or-nothing holds
- Lazy TTL expiry inside the SQL
- Authorise, confirm, then capture; void on failure
- Bucket hot GA counters; unique constraint as backstop
- The waiting room is also the circuit breaker

???
To recap: control admission first, because it sets the size of everything downstream. Keep inventory transactions short, ordered and conditional. And when anything downstream is unhealthy, stop admitting, because a queue is kinder than errors.
