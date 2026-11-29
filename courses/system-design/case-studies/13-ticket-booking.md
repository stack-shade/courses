---
title: "Ticket Booking"
slug: 13-ticket-booking
order: 13
summary: "Design an event ticketing system that sells reserved seats without ever overselling, holds seats with a time limit during checkout, and survives on-sale spikes of millions of fans with a virtual waiting room."
level: advanced
estimatedMinutes: 70
status: draft
prerequisites: [06-data-models-and-transactions, 08-caching, 09-traffic-management-and-load-balancing, 15-partial-failure-timeouts-and-retries, 16-consistency-models]
tags: [inventory, concurrency, ttl, waiting-room, oversell, rate-limiting]
lastReviewed: 2026-11-29
---

## Problem

A ticketing platform sells seats for concerts, sports and theatre. Most days are calm: a few orders per second spread across thousands of events. A few times a year a superstar tour goes on sale and two million people arrive within minutes for a 60,000-seat stadium. Everyone wants the same front sections, and every seat can be sold exactly once.

The design must answer three questions. How do we let a buyer **hold** seats while they pay, without locking those seats forever if they walk away? How do we make overselling **impossible** even under retries, races and partial failures? And how do we keep the system standing, and the sale fair, when demand is 30x supply and arrives all at once?

## Requirements

### Functional

1. Browse events and see a seat map with live availability (reserved seating) or ticket counts per tier (general admission).
2. Select specific seats or ask for "best available" in a section, up to 8 tickets per order.
3. Selected seats are held for the buyer for 8 minutes while they enter details and pay.
4. Completing payment converts the hold into tickets; abandoning or timing out releases the seats.
5. High-demand on-sales place buyers in a virtual waiting room and admit them in order at a controlled rate.
6. Per-buyer purchase limits per event (for example 4 tickets).
7. Issue tickets as signed, rotating QR codes; support transfer and resale later (out of scope here).

### Non-functional

1. Correctness: zero oversold seats. This is the one requirement that cannot bend.
2. Hold acquisition p99 under 300 ms for admitted users, even at peak.
3. Availability shown on the seat map may be a few seconds stale; the hold attempt is the authority.
4. The waiting room must absorb millions of concurrent users without the core booking path seeing more traffic than it can handle.
5. Fairness: arrival order roughly respected; bots should not dominate.

## Assumptions and estimates

1. 50 million monthly users; 1 million tickets sold on a normal day at 2.5 tickets per order, so 400,000 orders/day.
2. A normal event has 5,000 seats; 200,000 events are put on sale per year.
3. Mega on-sale: 60,000-seat stadium, average order 3 tickets, so about 20,000 orders sell it out.
4. 2 million users arrive in the first 10 minutes of the mega on-sale.
5. Without a waiting room, each waiting user refreshes about every 3 seconds.
6. In the waiting room, the client polls its position every 30 seconds.
7. An admitted user spends about 5 minutes from admission to completed payment; 60% of admitted users buy.
8. A seat map's static layout (geometry, labels) is about 2 MB and is the same for every user; live availability is one bit per seat.
9. Replication factor 3; data retained 5 years.

**Normal traffic**

- Orders: `400,000 ÷ 86,400 ≈ 4.6 orders/s`. Even with 20x browsing reads per order, normal load is under `100 requests/s` for booking and a few thousand per second for browsing. One modest relational cluster handles it.

**Mega on-sale without protection**

- `2,000,000 users ÷ 3 s ≈ 666,667 requests/s` of seat-map refreshes and hold attempts, all on one event's 60,000 rows. This is the scenario the architecture is designed to avoid.

**Mega on-sale with a waiting room**

- Waiting-room polls: `2,000,000 ÷ 30 s ≈ 66,667 requests/s`. These are cheap reads of a signed token and a counter, served from edge workers and an in-memory store.
- Target concurrency in checkout: 10,000 users. With 5 minutes per user, admission rate = `10,000 ÷ 5 min = 2,000 users/min ≈ 33 users/s`.
- Orders per minute = `2,000 × 0.6 = 1,200`; time to sell 20,000 orders = `20,000 ÷ 1,200 ≈ 16.7 minutes`.
- Hold attempts: assume 3 attempts per admitted user (some seats are taken by others): `33 × 3 ≈ 100 hold requests/s`, each touching about 3 seat rows: `300 seat updates/s` on one event. Comfortable for a single database primary if contention is managed.

**Storage over 5 years**

- Seat inventory: `200,000 events × 5,000 seats = 1,000,000,000 seat rows/year × 100 B = 100 GB/year`.
- Orders: `400,000 × 1 KB × 365 = 146 GB/year`. Tickets: `1,000,000 × 500 B × 365 = 182.5 GB/year`.
- Total `428.5 GB/year × 5 = 2.14 TB`; replicated `6.4 TB`. Ticketing is a contention problem, not a storage problem.

**Bandwidth**

- The 2 MB seat-map layout is served from a CDN once per user: `2,000,000 × 2 MB = 4 TB` over the on-sale, almost all from CDN edges.
- Live availability for 60,000 seats is a bitmap: `60,000 bits ÷ 8 = 7.5 KB` (about 2 KB compressed while mostly sold or mostly free). Pushed or polled every 5 s by 10,000 admitted users: `10,000 × 7.5 KB ÷ 5 s = 15 MB/s`.

## API

See [API design](../lessons/05-api-design.md) for conventions. During a queued on-sale every booking call must carry a valid admission token.

```http
GET /v1/events/ev_ts26/availability?section=FLOOR-A
X-Admission-Token: eyJhbGciOiJFZERTQSJ9...
200 OK
Cache-Control: max-age=2
{"eventId": "ev_ts26", "section": "FLOOR-A", "version": 81723,
 "encoding": "bitmap-base64", "seats": "/////w8AAP//..."}
```

```http
POST /v1/holds
Idempotency-Key: 0e8d7c2b-1f4a-4c9e-8b3d-5a6f7e8d9c0b
X-Admission-Token: eyJhbGciOiJFZERTQSJ9...
{"eventId": "ev_ts26", "seats": ["FLOOR-A:12:7", "FLOOR-A:12:8"]}

201 Created
{"holdId": "hd_4471", "seats": ["FLOOR-A:12:7", "FLOOR-A:12:8"],
 "expiresAt": "2026-11-29T10:08:00Z", "price": {"amount": 1500000, "currency": "INR"}}

409 Conflict
{"error": "seats_unavailable", "unavailable": ["FLOOR-A:12:8"],
 "suggestion": ["FLOOR-A:12:9", "FLOOR-A:12:10"]}
```

Best-available allocation lets the server choose and avoids buyers fighting over the same visible seats:

```http
POST /v1/holds
{"eventId": "ev_ts26", "section": "FLOOR-A", "quantity": 2, "mode": "best_available"}
201 Created {"holdId": "hd_4472", "seats": ["FLOOR-A:14:3", "FLOOR-A:14:4"], "expiresAt": "..."}
```

```http
POST /v1/holds/hd_4471/checkout
Idempotency-Key: 7d2f...
{"paymentMethod": "pmtok_9a", "buyer": {"email": "fan@example.com"}}
202 Accepted {"orderId": "od_8830", "state": "payment_pending", "holdExtendedUntil": "2026-11-29T10:18:00Z"}

GET /v1/orders/od_8830
200 OK {"orderId": "od_8830", "state": "confirmed", "tickets": ["tk_1", "tk_2"]}

DELETE /v1/holds/hd_4471      -> 204 (buyer releases seats)
```

Waiting room:

```http
POST /v1/queues/ev_ts26/join      -> 200 {"queueToken": "q.eyJ...", "position": 418233, "etaMinutes": 21}
GET  /v1/queues/ev_ts26/status    -> 200 {"position": 120004, "etaMinutes": 6}
                                  -> 200 {"admitted": true, "admissionToken": "eyJ...", "validForSeconds": 900}
```

## Data model

| Table | Schema | Access pattern |
|---|---|---|
| `events` | `event_id PK, venue_id, starts_at, on_sale_at, status, per_buyer_limit INT, queue_enabled BOOL` | Read-heavy, cached |
| `seats` (inventory, one row per seat per event) | `event_id, seat_id VARCHAR (section:row:number), price_tier, state ENUM(available, held, sold), hold_id NULL, version INT, updated_at` PK `(event_id, seat_id)` | Conditional updates by hold; range scan by `(event_id, section)` for maps |
| `holds` | `hold_id PK, event_id, buyer_id, seat_ids[], state ENUM(active, payment_pending, converted, released, expired), expires_at TIMESTAMPTZ, created_at` index `(state, expires_at)` | Created on hold; scanned by expiry sweeper |
| `orders` | `order_id PK, hold_id UNIQUE, buyer_id, event_id, total BIGINT, currency, state ENUM(payment_pending, confirmed, failed, refunded), payment_id` | One order per hold |
| `tickets` | `ticket_id PK, order_id, event_id, seat_id, owner_id, barcode_secret` UNIQUE `(event_id, seat_id)` | The final oversell guard |
| `buyer_event_counts` | `(event_id, buyer_id) PK, tickets_held_or_bought INT` | Enforce per-buyer limits |
| `ga_inventory` (general admission) | `event_id, tier, bucket INT, remaining INT CHECK (remaining >= 0)` PK `(event_id, tier, bucket)` | Decrement on hold |
| Waiting room (in-memory store) | `queue:{event}` sorted set of `(token_id, position)`; `admitted_through:{event}` integer | Join, status, admit |

`UNIQUE (event_id, seat_id)` on `tickets` is the last line of defense: even if every layer above has a bug, the database cannot store two tickets for one seat. Inventory is partitioned by `event_id`, which keeps one event's seats on one shard (see [Replication and partitioning](../lessons/12-replication-and-partitioning.md)).

## High-level design

```mermaid
flowchart LR
  B[Buyer browser / app] --> CDN[CDN: event pages, seat map layout]
  B --> EDGE[Edge workers: waiting room + token check]
  EDGE --> WR[(Queue store: positions, admitted counter)]
  ADM[Admission controller] --> WR
  EDGE -->|admitted only| GW[API gateway + rate limits]
  GW --> INV[Inventory / hold service]
  INV --> IDB[(Inventory DB, partitioned by event)]
  INV --> AV[(Availability cache: bitmaps per section)]
  GW --> CHK[Checkout service]
  CHK --> PAY[Payments]
  CHK --> IDB
  SW[Hold expiry sweeper] --> IDB
  IDB -->|changes| AV
  CHK -->|order.confirmed| TIX[Ticket issuer + notifications]
  ADM -->|reads health: checkout concurrency, DB latency| INV
```

Notice that the waiting room sits in front of the gateway at the edge, so millions of waiting users never reach the inventory service; only the admission controller decides how many enter.

The inventory database is the single source of truth for seat state. Availability bitmaps are a derived cache, updated from database changes within a second or two, and used only for display. The hold service is the only writer of `seats` and `holds`.

The critical path is hold then checkout:

```mermaid
sequenceDiagram
  participant B as Buyer
  participant H as Hold service
  participant DB as Inventory DB
  participant C as Checkout
  participant P as Payments
  B->>H: POST /v1/holds seats [12:7, 12:8] (admission token)
  H->>DB: BEGIN
  H->>DB: UPDATE seats SET state='held', hold_id=hd_4471, version=version+1 WHERE event_id=? AND seat_id IN (...) AND state='available'
  DB-->>H: 2 rows updated
  H->>DB: INSERT holds (hd_4471, expires_at=now+8 min); upsert buyer count (<= limit)
  H->>DB: COMMIT
  H-->>B: 201 hold, expiresAt
  B->>C: POST /v1/holds/hd_4471/checkout
  C->>DB: UPDATE holds SET state='payment_pending', expires_at=now+10 min WHERE hold_id=? AND state='active' AND expires_at > now()
  DB-->>C: 1 row
  C->>P: charge (idempotency = order id)
  P-->>C: captured
  C->>DB: BEGIN; seats held->sold; INSERT tickets (unique event,seat); hold converted; order confirmed; COMMIT
  C-->>B: order confirmed
```

Notice that if the `UPDATE` changes fewer rows than requested, the transaction rolls back and nothing is held, so a hold is all-or-nothing.

## Deep dives

### 1. Seat holds with a TTL

A hold is a time-limited claim. Three properties matter: it is **atomic** across all requested seats, it **expires** on its own if abandoned, and its expiry is **safe** with respect to an in-flight payment.

**Atomic acquisition.** The conditional `UPDATE ... WHERE state = 'available'` inside a transaction, followed by a check that the number of updated rows equals the number requested, acquires all seats or none. Under READ COMMITTED isolation in PostgreSQL, two concurrent transactions updating the same row serialize on the row lock; the second re-evaluates the `WHERE` clause after the first commits and finds `state = 'held'`, so it updates zero rows for that seat. No explicit `SELECT ... FOR UPDATE` is needed, though some teams add it to return a clear list of unavailable seats. To avoid deadlocks between buyers requesting overlapping seat sets, always lock seats in sorted `seat_id` order. See [Data models and transactions](../lessons/06-data-models-and-transactions.md).

**Expiry.** Each hold has `expires_at`. Two mechanisms work together:

1. **Lazy check**: any code that reads a hold treats `active` with `expires_at < now()` as expired. A hold attempt on seats whose hold has expired can reclaim them in the same conditional update (`WHERE state = 'available' OR (state = 'held' AND hold_id IN (expired holds))`), but this makes the SQL complex, so most designs rely on step 2.
2. **Sweeper**: a job runs every 5 seconds, selects `holds WHERE state = 'active' AND expires_at < now() LIMIT 500 FOR UPDATE SKIP LOCKED`, and in one transaction per hold sets the hold to `expired` and its seats back to `available` (conditioned on `hold_id` matching). `SKIP LOCKED` lets several sweeper instances run in parallel without blocking each other.

Seats therefore become available again within about 5 seconds of expiry.

**Expiry versus payment.** The dangerous race is a buyer who submits payment at 7:58 of an 8-minute hold while the payment provider takes 20 seconds. If the sweeper releases the seats at 8:00 and another buyer grabs them, the first buyer is charged for seats they will not get. The fix is a state change before payment: checkout moves the hold from `active` to `payment_pending` and extends `expires_at` by 10 minutes, conditioned on the hold still being active and unexpired. The sweeper only releases `active` holds; `payment_pending` holds are released only after the payment is confirmed failed or a much longer timeout passes with the payment status checked. In the rare case where payment succeeds after release, the confirm step fails on the `tickets` unique constraint or the seat-state check, and the buyer is refunded automatically. Payment idempotency (see [Payments and ledger](12-payments-and-ledger.md)) makes this safe to retry.

**Why not hold in Redis?** A common design acquires holds with `SET seat:{event}:{seat} {hold_id} NX PX 480000`. It is fast and expiry is built in. The problems: multi-seat holds need a script or transaction to be atomic, and an in-memory store with asynchronous replication can lose recent writes on failover, which would let two buyers hold the same seat. That is acceptable if the database still enforces the final `sold` transition and ticket uniqueness, so Redis can be a **fast pre-filter** in front of the database for very hot events, but the database remains the authority.

### 2. Making overselling impossible

Overselling prevention is layered so that no single bug can cause it:

1. **State machine with conditional updates**: a seat moves `available -> held -> sold` only via updates that check the current state and owning hold.
2. **All-or-nothing holds**: row-count check inside a transaction.
3. **Unique constraint on tickets**: `UNIQUE (event_id, seat_id)` rejects a second ticket even if the seat rows were somehow corrupted.
4. **Idempotent checkout**: a retried checkout with the same idempotency key returns the same order; `orders.hold_id UNIQUE` ensures one order per hold.
5. **Post-sale audit**: count `sold` seats and tickets per event; they must match and must not exceed capacity. Any mismatch pages.

**General admission is a counter problem.** A floor with 20,000 standing tickets has no seat ids, so inventory is a number. A single row `remaining = 20000` updated with `UPDATE ga_inventory SET remaining = remaining - 2 WHERE event_id = ? AND tier = 'GA' AND remaining >= 2` is correct but serializes every purchase on one row lock. At a few hundred updates per second it works; beyond that, split the counter into **buckets**: 32 rows of 625 tickets each. A hold picks a random bucket and decrements it; if that bucket cannot satisfy the request, it tries others. The `CHECK (remaining >= 0)` constraint guarantees no bucket goes negative, so the total can never be oversold, and contention drops by 32x. Near sell-out, buckets drain unevenly, so the service falls back to scanning all buckets.

**Per-buyer limits** are enforced in the same transaction as the hold, by upserting `buyer_event_counts` with a condition `tickets_held_or_bought + requested <= limit`. Releasing or expiring a hold decrements it. Because a person can create several accounts, limits are also applied by payment card fingerprint and device at checkout.

**Contention on hot sections.** At a mega on-sale, thousands of buyers stare at the same seat map and click the same front-row seats; most hold attempts fail with `409`, which feels bad and wastes capacity. Two mitigations: show availability that is at most 2-5 seconds stale and returns suggestions with every `409`, and promote **best-available** mode, where the server allocates the best free contiguous seats in the requested section. Server-side allocation can spread concurrent buyers across rows (for example, allocate from a randomly chosen row among the best few) so they do not collide.

### 3. The virtual waiting room

The waiting room converts an uncontrollable arrival spike into a controlled flow. It protects the booking system and makes the sale fairer.

**Joining.** Before on-sale time, users who arrive land in a pre-queue page served by the CDN. At on-sale time, every user in the pre-queue is assigned a **random position** (a lottery), so refreshing at exactly 10:00:00.000 gives no advantage, and people who arrive after on-sale time are appended in arrival order. The join response is a **signed queue token** containing `event_id`, `position`, `issued_at` and a device binding. Signing (for example with Ed25519) means edge workers can validate tokens without a database lookup.

**Admitting.** The admission controller increments `admitted_through:{event}` at a target rate, initially 33 users/s from the estimate above. Polling clients compare their position with `admitted_through`; when admitted, they exchange the queue token for a short-lived **admission token** (valid 15 minutes) that the API gateway requires on every booking call. Calls without a valid admission token are rejected at the edge.

**Adaptive rate.** The controller is a feedback loop on downstream health: if hold-service p99 latency rises above 300 ms or database CPU exceeds 70%, it slows admission; if checkout concurrency drops below target (people finishing quickly), it speeds up. This is classic admission control (see [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md)).

**Ending.** When inventory is exhausted (or nearly), the controller stops admitting and the waiting room tells remaining users the event is sold out, sparing millions of pointless polls. If many holds expire, released seats go back to admitted users first, then admission resumes for a small batch.

**Positions and ETAs** are displayed using the current admission rate, so they update as conditions change. Honest ETAs reduce refreshing and abandonment.

## Alternatives considered

| Decision | Chosen | Alternative | Trade-off |
|---|---|---|---|
| Hold store | Relational DB, conditional updates | Redis `SET NX PX` | Redis is faster and has native TTL, but async replication risks duplicate holds on failover; use as pre-filter only |
| Concurrency control | Optimistic conditional update + row locks | Pessimistic event-level lock | An event-wide lock serializes all buyers; row-level conditional updates allow parallelism |
| Hold expiry | Sweeper with `SKIP LOCKED` + lazy check | Database TTL or timer per hold | Per-hold timers are many and fragile; a sweeper is simple and observable |
| Spike protection | Waiting room with signed tokens | Autoscaling only | Inventory contention on one event cannot be fixed by more servers; admission control can |
| Queue fairness | Lottery for pre-queue, FIFO after | Pure FIFO by arrival | Pure FIFO rewards bots with lowest latency to the start time |
| GA inventory | Bucketed counters with `CHECK >= 0` | Single counter row | Single row is simplest but limits throughput to one lock holder at a time |

## Bottlenecks and failure modes

- **Single-event hot partition**: one event's seats live on one primary. Keep hold transactions short (no network calls inside them), use best-available to reduce conflicts, and cap admission so write rate stays within that primary's capacity.
- **Payment provider slow during on-sale**: holds stay in `payment_pending`, seats are tied up. Monitor; if the provider is failing, pause admission rather than letting holds pile up.
- **Sweeper stops**: abandoned holds never release and the event looks sold out while seats are actually free. Alert on the age of the oldest expired-but-active hold.
- **Availability cache lag**: users see seats as free that are not, producing more `409`s. Tolerable; the hold attempt is authoritative.
- **Queue store failure**: if positions are lost, the queue restarts badly. Replicate the store; because tokens are signed and carry their position, the edge can still validate them, and the controller only needs `admitted_through` to recover.
- **Retry storms**: clients retrying failed holds aggressively amplify contention. Return `Retry-After`, use jittered backoff ([Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md)), and rate-limit per admission token.

## Security and abuse

- **Bots and scalpers** are the main adversary. Defenses: device and behavioral signals at queue join, CAPTCHA or proof-of-work challenges for suspicious clients, verified-fan pre-registration that issues invitation codes, one queue token per verified account and payment card, and purchase limits across linked identities.
- **Token theft and replay**: admission tokens are short-lived, bound to the session or device, and single-use for holds above the limit. Rotating ticket QR codes (time-based) make screenshots useless for resale fraud.
- **Hold-squatting**: attackers can hold many seats and never pay, denying inventory to real fans. Per-account and per-device limits on concurrent holds, short TTLs, and requiring a verified payment method before holding at high-demand events.
- **Inventory scraping**: competitors and resellers poll availability. Rate-limit availability endpoints and require admission tokens during queued sales.
- **Payment fraud**: standard card fraud controls; refunds go back only to the original instrument. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs**:

- Zero oversold seats (absolute; any detection is a severity-1 incident).
- 99.9% of hold requests from admitted users complete within 300 ms.
- 99.95% availability of the booking path for admitted users during on-sales.
- Expired holds released within 30 seconds, 99% of the time.

**Key metrics**: admission rate and queue length per event; hold success versus `409` rate; hold latency; active and payment-pending holds; oldest expired active hold; checkout conversion; payment latency; seats available versus sold; bot-challenge rates; edge rejection counts.

**Alerts**: any ticket/seat count mismatch; hold p99 above 300 ms for 2 minutes during an on-sale (the controller should already be slowing admission); oldest expired hold older than 60 s; payment-pending holds growing for 5 minutes. A pre-sale runbook includes a load test against a cloned event, a rehearsal of pausing admission, and an on-call bridge staffed for the first hour. See [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md).

**Cost drivers**: CDN egress for seat maps and event pages, edge compute for the waiting room (millions of polls), and peak-sized database capacity for a few hours a year. Pre-scaling for scheduled on-sales and scaling back afterwards is far cheaper than running peak capacity all year. The waiting room itself is cheap: it trades expensive database capacity for inexpensive edge requests.

## Evolution

**At 10x (10 million tickets per day, several mega on-sales at once):** each mega event gets its own inventory partition, possibly its own database instance, scheduled in advance. The waiting room becomes multi-tenant across events with per-event admission controllers. Availability bitmaps move to push (server-sent events) over a fan-out tier to reduce polling.

**At 100x:** the platform supports dynamic pricing, resale marketplaces and global tours with regional inventory. Inventory per event stays single-writer (strong consistency within an event is non-negotiable), while everything around it (discovery, maps, queueing, notifications) is globally replicated and eventually consistent. The design principle scales: keep the strongly consistent core as small as possible and protect it with admission control.

## Interview-style questions

1. Two buyers click the same seat at the same millisecond. Walk through what happens.

<details><summary>Answer</summary>

Both send `POST /v1/holds`. Both transactions run `UPDATE seats ... WHERE state = 'available'`. The database row lock lets one proceed; it sets the seat to `held` and commits. The second waits for the lock, re-evaluates the condition, sees `held`, and updates zero rows. The hold service sees fewer rows than requested, rolls back, and returns `409` with suggestions. Exactly one buyer holds the seat.
</details>

2. Why not just set a hold TTL and let it expire, even during payment?

<details><summary>Answer</summary>

Because payment takes variable time. If the TTL expires mid-payment, the seat is released and may be sold to someone else while the first buyer's card is charged. Moving the hold to `payment_pending` with an extended expiry before calling the payment provider closes that race, and an automatic refund handles the rare remaining case where the confirmation still fails.
</details>

3. How does the waiting room help if you could just add more servers?

<details><summary>Answer</summary>

The bottleneck is contention on a small set of rows for one event, not CPU. More application servers would send more concurrent conflicting updates to the same database rows, increasing lock waits and failures. The waiting room limits concurrency to what the inventory partition can serve, makes order fair and visible, and absorbs waiting traffic at the cheap edge.
</details>

4. How do you sell 20,000 general admission tickets at high throughput without overselling?

<details><summary>Answer</summary>

Split the inventory into buckets (for example 32 rows) each with a `remaining` count and a `CHECK (remaining >= 0)` constraint. Each hold decrements a random bucket with a conditional update; if the bucket cannot satisfy it, try another. The sum of buckets can never go below zero, so no oversell, and contention drops by roughly the number of buckets. Near sell-out, scan all buckets.
</details>

5. What is the purpose of `UNIQUE (event_id, seat_id)` on tickets if the seat state machine already prevents double selling?

<details><summary>Answer</summary>

Defense in depth. A bug in hold logic, a manual data fix, a race in a new code path or a replay of a confirmation could otherwise produce two tickets for one seat. The unique constraint is enforced by the database regardless of application logic, so the worst outcome becomes a failed transaction and a refund instead of two people at the same seat.
</details>

## Further reading

- [PostgreSQL: Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) - official explanation of how concurrent updates re-check conditions under READ COMMITTED.
- [PostgreSQL: The locking clause (`FOR UPDATE`, `SKIP LOCKED`)](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE) - the primitive behind parallel hold sweepers.
- [Redis `SET` command](https://redis.io/docs/latest/commands/set/) - official docs for `NX` and `PX`, the basis of cache-side holds.
- [Cloudflare Waiting Room documentation](https://developers.cloudflare.com/waiting-room/) - first-party description of an edge-based virtual queue and its admission settings.
- [Virtual Waiting Room on AWS](https://aws.amazon.com/solutions/implementations/virtual-waiting-room-on-aws/) - a reference architecture with signed tokens and controlled admission.
- Course lessons: [Data models and transactions](../lessons/06-data-models-and-transactions.md), [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md), [Consistency models](../lessons/16-consistency-models.md).
