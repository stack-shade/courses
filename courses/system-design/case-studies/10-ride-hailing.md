---
title: "Ride Hailing"
slug: 10-ride-hailing
order: 10
summary: "Design the real-time core of a ride-hailing platform: ingesting driver locations, finding nearby drivers with geospatial cells, dispatching each ride to exactly one driver, and tracking the trip."
level: advanced
estimatedMinutes: 75
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 08-caching, 12-replication-and-partitioning, 15-partial-failure-timeouts-and-retries, 16-consistency-models]
tags: [geospatial, h3, geohash, matching, real-time, websockets, state-machine]
lastReviewed: 2026-11-29
---

## Problem

A rider opens the app, sees cars moving on a map, enters a destination, gets a price and an ETA, and taps "Request". Within a few seconds one nearby driver must receive and accept the offer, and from then on both phones track each other until drop-off. The platform runs in hundreds of cities with millions of drivers.

The hard parts are not the screens. They are (1) a firehose of location updates that is mostly write-heavy and short-lived, (2) answering "which available drivers are within 2 km of this point" thousands of times per second, (3) guaranteeing that a driver is never assigned two rides and a ride never gets two drivers, despite retries and network partitions, and (4) keeping all of this working city by city when parts of the system fail.

## Requirements

### Functional

1. Drivers go online/offline and stream their location every 4 seconds while online.
2. Riders see nearby available cars on a map (approximate positions are fine).
3. Riders get a fare quote and pickup ETA for a pickup and drop-off.
4. Riders request a ride; the system offers it to one driver at a time (or a small batch), and the first acceptance wins.
5. Both parties see live trip state: `requested`, `driver_assigned`, `driver_arriving`, `in_progress`, `completed`, `cancelled`.
6. Dynamic pricing (surge) per area when demand exceeds supply.
7. Trip history and receipts; payment is charged at completion (handled by a payments service, see [Payments and ledger](12-payments-and-ledger.md)).

### Non-functional

1. Location update ingestion: p99 under 200 ms; tolerate dropping a small fraction of updates.
2. Nearby-driver query: p99 under 100 ms.
3. Dispatch: a driver offer within 3 seconds of a request in 95% of cases where supply exists.
4. Correctness: no double assignment of a driver or a ride. This is a hard invariant.
5. Availability: 99.99% for the request-and-dispatch path per city; a failure in one city must not affect others.
6. Location data is personal data; retain precise traces only as long as policy allows.

## Assumptions and estimates

1. 10 million completed trips per day worldwide.
2. 1 million drivers online at the global peak; 500,000 online on average.
3. Drivers send a location update every 4 seconds while online, about 100 bytes on the wire (driver id, lat, lng, heading, speed, accuracy, timestamp).
4. At peak 2 million riders have the app open on the map screen, refreshing nearby cars every 5 seconds.
5. Each requested ride generates on average 5 quote requests before it (riders change destination or vehicle type), and 1.3 requests per completed trip (some get cancelled or retried).
6. Peak ride request rate is 5x the daily average (rush hour in the largest timezone band plus events).
7. A trip record with its state history and fare breakdown is about 2 KB.
8. A stored location point (compressed columnar) costs about 50 bytes.
9. Replication factor 3.

**Location writes**

- Peak = `1,000,000 drivers ÷ 4 s = 250,000 updates/s`. Average = `500,000 ÷ 4 = 125,000 updates/s`.
- Peak ingress = `250,000 × 100 B = 25 MB/s` (200 Mbit/s), spread over hundreds of cities.

**Nearby-car reads**

- Peak = `2,000,000 riders ÷ 5 s = 400,000 reads/s`. This is higher than writes, but each read can be served from per-cell aggregates that change every few seconds, so it is cacheable.

**Ride requests and quotes**

- Requests per day = `10,000,000 × 1.3 = 13,000,000`. Average = `13,000,000 ÷ 86,400 ≈ 150/s`; peak ≈ `750/s`.
- Quotes: `5 × 13,000,000 = 65,000,000/day ≈ 752/s` average, ≈ `3,760/s` peak.
- Low numbers in absolute terms, but each request fans out into geo queries, ETA computations and several driver offers.

**Storage**

- Trips: `10,000,000 × 2 KB = 20 GB/day`. Over 5 years: `20 GB × 365 × 5 = 36.5 TB`; with 3x replication `109.5 TB`.
- Location history: `125,000 points/s × 86,400 s = 10.8 billion points/day`; `10.8 × 10^9 × 50 B = 540 GB/day`. Hot retention of 90 days: `48.6 TB`, replicated `145.8 TB`. Older traces are downsampled to trip polylines (about 5 KB per trip) and moved to object storage.
- Live state (driver positions in memory): `1,000,000 × ~200 B = 200 MB`. Tiny; the challenge is write rate, not size.

**Push bandwidth** for trip tracking: about 1 million trips in progress at peak, each pushing the driver location to the rider every 2-4 seconds at about 150 bytes: `1,000,000 ÷ 3 s × 150 B ≈ 50 MB/s` egress.

## API

Mobile clients keep a persistent connection (WebSocket or HTTP/2 stream) to an edge gateway for pushes; commands use HTTPS. See [API design](../lessons/05-api-design.md).

**Driver location stream** (batched; the client may send up to 3 points per message if it was briefly offline):

```json
// driver -> gateway over WebSocket
{"type": "loc", "driverId": "d_51ab", "seq": 88213,
 "points": [{"lat": 12.97194, "lng": 77.59369, "hdg": 270, "spd": 8.3, "acc": 6, "ts": 1764410102}]}
```

**Nearby cars** (positions are snapped and slightly delayed for privacy):

```http
GET /v1/nearby?lat=12.9719&lng=77.5937&product=economy
200 OK
{"cars": [{"lat": 12.9731, "lng": 77.5921, "hdg": 260}, {"lat": 12.9702, "lng": 77.5960, "hdg": 90}],
 "etaSeconds": 240, "surge": 1.2}
```

**Quote**:

```http
POST /v1/quotes
{"pickup": {"lat": 12.9719, "lng": 77.5937}, "dropoff": {"lat": 12.9352, "lng": 77.6245}, "product": "economy"}

201 Created
{"quoteId": "q_7f3e", "fare": {"amount": 31250, "currency": "INR", "exponent": 2},
 "surge": 1.2, "pickupEtaSeconds": 240, "expiresAt": "2026-11-29T10:17:00Z"}
```

**Request ride** (idempotent, so a retry after a timeout does not create a second ride):

```http
POST /v1/rides
Idempotency-Key: 3f6d1e2a-9c1b-4f7e-a6b0-2d1f4c8e9a10
{"quoteId": "q_7f3e", "paymentMethodId": "pm_22c"}

202 Accepted
{"rideId": "r_90d1", "state": "requested"}
```

**Driver offer and response**:

```json
// gateway -> driver
{"type": "offer", "offerId": "o_1a", "rideId": "r_90d1", "pickup": {...}, "expiresInMs": 12000}
```

```http
POST /v1/offers/o_1a/accept
200 OK  {"rideId": "r_90d1", "state": "driver_assigned"}
409 Conflict  {"error": "offer_expired"}
```

**Trip state** updates are pushed to both apps as `{"type": "ride", "rideId": "r_90d1", "state": "driver_arriving", "version": 4}`. The `version` lets clients discard out-of-order pushes.

## Data model

| Store | Key / schema | Access pattern |
|---|---|---|
| Driver live state (in-memory, per city) | key `driver_id`; `cell_id UINT64, lat, lng, heading, status ENUM(offline, available, offered, on_trip), product_types, updated_at, version` | 250k writes/s, read by dispatch |
| Cell index (in-memory, per city) | key `h3_cell (res 9)`; value: set of available `driver_id` | Add/remove on cell change; k-ring lookup |
| `rides` (relational, sharded by `city_id`) | `ride_id UUID PK, city_id INT, rider_id, driver_id NULL, state VARCHAR, version INT, quote_id, pickup GEOGRAPHY, dropoff GEOGRAPHY, created_at, updated_at` | Point reads/writes by `ride_id`; conditional updates on `version` |
| `ride_events` | `ride_id, seq INT, type, payload JSONB, ts` PK `(ride_id, seq)` | Append; audit and replay |
| `offers` | `offer_id PK, ride_id, driver_id, state ENUM(pending, accepted, declined, expired), expires_at` | Created and resolved by dispatch |
| `idempotency_keys` | `(rider_id, key) PK, ride_id, created_at` TTL 24 h | Lookup on ride creation |
| `location_history` (columnar, time-partitioned) | `driver_id, ts, lat, lng, speed, ride_id NULL` partitioned by day and city | Batch analytics, disputes, ETA model training |
| `surge_by_cell` | key `h3_cell (res 7)`; `multiplier FLOAT, computed_at` | Read on every quote; recomputed every 60 s |

Partitioning by **city** (or metro region) is the key decision: drivers and riders interact only within a city, so the live state for one city fits on a small group of nodes, and a city is a natural failure domain. See [Replication and partitioning](../lessons/12-replication-and-partitioning.md).

## High-level design

```mermaid
flowchart TB
  RA[Rider app] <--> EG[Edge gateway: WebSocket + HTTPS]
  DA[Driver app] <--> EG
  EG --> LOC[Location service]
  EG --> RIDE[Ride service]
  EG --> QUOTE[Quote service]
  subgraph City cell: one per metro
    LOC --> DS[(Driver live state + H3 cell index)]
    DISP[Dispatch service] --> DS
    SURGE[Surge job] --> SC[(Surge by cell)]
  end
  RIDE --> DB[(Rides DB, sharded by city)]
  RIDE -->|ride.requested| BUS[(Event log)]
  BUS --> DISP
  DISP -->|offer| EG
  QUOTE --> SC
  QUOTE --> ETA[ETA / routing service]
  LOC -->|sampled points| BUS
  BUS --> HIST[(Location history)]
  BUS --> SURGE
  RIDE -->|ride.completed| PAY[Payments service]
```

Notice that everything inside the city box is soft state that can be rebuilt from the next few seconds of location updates, while the durable ride record lives outside it.

The edge gateway terminates long-lived connections and routes by `city_id`, which the client includes after its first location fix. Location service updates the in-memory driver state and the cell index, and samples one point in every few to the event log for history. Ride service owns the ride state machine and is the only writer of the `rides` table. Dispatch consumes `ride.requested`, searches the cell index, ranks candidates by ETA and sends offers.

The critical path is request-to-assignment:

```mermaid
sequenceDiagram
  participant R as Rider app
  participant RS as Ride service
  participant D as Dispatch (city)
  participant S as Driver state
  participant DR as Driver app
  R->>RS: POST /v1/rides (Idempotency-Key)
  RS->>RS: insert ride state=requested, version=1
  RS-->>R: 202 rideId
  RS->>D: ride.requested
  D->>S: k-ring(pickup cell, k=2) available drivers
  S-->>D: 14 candidates
  D->>D: rank by road ETA, pick best
  D->>S: CAS driver d_51ab available->offered (version 77)
  S-->>D: ok
  D->>DR: offer o_1a (expires 12 s)
  DR->>D: accept o_1a
  D->>RS: assign(ride r_90d1, driver d_51ab, expected version=1)
  RS->>RS: UPDATE rides SET driver_id, state=driver_assigned, version=2 WHERE version=1
  RS-->>D: ok
  D->>S: driver offered->on_trip
  RS-->>R: push state=driver_assigned
  RS-->>DR: push confirmed
```

Notice that two compare-and-set steps guard the invariant: one on the driver (so the driver is offered only one ride) and one on the ride (so the ride gets only one driver).

## Deep dives

### 1. Geospatial cells: geohash, S2 and H3

A naive "find drivers within 2 km" query computes distance to every online driver in the city: 50,000 drivers × 750 requests/s is 37.5 million distance computations per second, plus the index must change 250,000 times per second. A tree index (R-tree, quad tree) helps queries but handles constant moves poorly. The standard trick is to **bucket the earth into cells** with a stable id, keep a map from cell id to the drivers currently in it, and answer radius queries by looking up a small set of neighboring cells.

Three common cell systems:

- **Geohash** interleaves latitude and longitude bits and encodes them in base 32. Precision 6 is roughly 1.2 km × 0.6 km; precision 7 is roughly 153 m × 153 m. It is simple and string-prefix friendly (cells sharing a prefix are nested), but cells are rectangles whose size varies with latitude, and two points across a cell boundary can have very different prefixes, so you must always query the 8 neighbors.
- **S2** projects the sphere onto the six faces of a cube and orders cells along a Hilbert curve, giving 30 levels of square-ish cells with a 64-bit id. Level 13 cells are roughly 1 km² . Its strength is *region covering*: approximate any polygon (a city boundary, an airport) with a set of cells, which is handy for geofences.
- **H3** tiles the sphere with hexagons (plus 12 pentagons) at 16 resolutions. Resolution 9 hexagons average about 0.1 km², resolution 8 about 0.74 km², resolution 7 about 5.2 km². Every hexagon has 6 neighbors at equal center distance, which makes "rings" around a point uniform and makes it natural for aggregations like supply/demand heatmaps.

We use **H3 resolution 9** for the driver index and **resolution 7** for surge pricing. When a location update arrives, the service computes the cell id (a few microseconds). If the cell changed since the driver's last update, it removes the driver from the old cell set and adds them to the new one; otherwise it only updates the position. Since a car moving at 40 km/h crosses a 0.1 km² hexagon (edge about 174 m) in roughly 15-30 seconds, only one in every 4-8 updates touches the index. A query for pickup point P computes `k_ring(cell(P), k)`: k=1 gives 7 cells (about 0.7 km²), k=2 gives 19 cells, k=3 gives 37 cells. Dispatch starts with k=2 and expands until it has at least 10 candidates or hits a radius cap.

Cell distance is only a filter. Two drivers 500 m away straight-line may be 2 minutes and 12 minutes away by road (one-way streets, rivers, highways). So the shortlist is ranked by **road ETA** from a routing service, which uses a precomputed road graph with live traffic speeds. ETA calls are the expensive part, which is why we shortlist first.

**Where the index lives.** One city's driver state is a few tens of MB, so it fits in memory on a single primary node with one or two replicas. Writes from 250,000 updates/s globally spread across about 300 city shards gives under 1,000 updates/s for most cities and maybe 20,000/s for the largest, which one process handles. Large metros can be split into sub-regions with overlapping borders. Replicas receive the same update stream; on primary failure a replica takes over, and anything lost is refreshed by the next 4-second update. This is a deliberate choice of availability over durability for soft state (see [Consistency models](../lessons/16-consistency-models.md)).

### 2. Dispatch and the no-double-assignment invariant

**Greedy versus batched matching.** The simplest dispatcher handles each request as it arrives and offers it to the nearest available driver. This is locally optimal but globally poor: it may send the only driver near the airport to a rider who had two other drivers 3 minutes away. Batched matching collects requests for a short window (1-2 seconds), builds a cost matrix of ETA between every open request and every candidate driver, and solves an assignment problem (Hungarian algorithm or a min-cost flow approximation) to minimize total pickup time. With 1-2 second windows the extra latency is invisible to riders, and total wait time drops. We start greedy and add batching per city once ETA data is good.

**Offers and timeouts.** A driver has 12 seconds to accept. If they decline or the timer expires, dispatch moves to the next candidate. Offering to several drivers simultaneously speeds things up but makes drivers race and wastes their attention, so we offer sequentially, or to at most 2 drivers in low-supply areas with clear "first to accept" semantics.

**Preventing double assignment.** Retries and network partitions make naive code unsafe: a dispatch node can time out waiting for an acceptance that actually arrived, or two dispatch nodes can both believe they own a ride after a failover. The protections:

1. **Single owner per city.** Each city's dispatch runs as one active leader elected through a coordination service with a lease; the lease carries a monotonically increasing **fencing token** (epoch). Every write dispatch makes includes the token, and stores reject writes with an older token. See [Consensus and coordination](../lessons/17-consensus-and-coordination.md).
2. **Driver CAS.** Before offering, dispatch performs `status: available -> offered` on the driver record conditioned on the record version. A failed CAS means another ride got there first; pick the next candidate.
3. **Ride CAS.** On acceptance, the ride service runs `UPDATE rides SET driver_id = ?, state = 'driver_assigned', version = version + 1 WHERE ride_id = ? AND state = 'requested' AND version = ?`. If zero rows change, the ride was cancelled or assigned already; the driver gets a polite "ride no longer available" and is released back to `available`.
4. **Offer expiry is server-side.** The driver's accept for an expired offer returns `409`. The client clock does not decide.
5. **Reaper.** A background job finds drivers stuck in `offered` for more than 30 seconds without a live offer and resets them. This covers crashes between steps.

Note that the ride table is the source of truth for assignment, and driver live state is a fast cache of it; when they disagree after a crash, the reaper reconciles from the ride table.

### 3. Trip state machine and surge pricing

The ride state machine is small but must be strict:

```mermaid
stateDiagram-v2
  [*] --> requested
  requested --> driver_assigned: driver accepts
  requested --> cancelled: rider cancels / no driver in 5 min
  driver_assigned --> driver_arriving: driver starts navigation
  driver_arriving --> in_progress: driver taps start (within 200 m of pickup)
  driver_assigned --> requested: driver cancels (re-dispatch)
  driver_arriving --> cancelled: rider cancels (fee may apply)
  in_progress --> completed: driver ends trip
  completed --> [*]
  cancelled --> [*]
```

Notice that a driver cancellation sends the ride back to `requested` instead of ending it, so the rider is re-dispatched without having to request again.

Every transition is a conditional update on `version` plus an appended `ride_events` row in the same transaction. A transactional outbox then publishes the event to the log for notifications, payments and analytics, so the database and downstream consumers cannot diverge (see [Distributed data patterns](../lessons/18-distributed-data-patterns.md)).

**Surge.** Every 60 seconds, a stream job counts open requests and available drivers per H3 resolution-7 cell over the last 5 minutes, smooths the ratio with neighboring cells so prices do not jump block to block, and maps it to a multiplier with caps (for example 1.0 to 3.0, with regulatory caps in some cities). The quote service reads the multiplier from `surge_by_cell` and locks it into the quote, which is valid for 2 minutes. The price the rider accepted is the price charged (plus distance/time adjustments if the route changes), which avoids disputes.

## Alternatives considered

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Spatial index | H3 cells in memory | PostGIS with GiST index | PostGIS is excellent for queries but 20,000 position updates/s per large city would churn the index and WAL; soft in-memory state is cheaper and rebuilt in seconds |
| Cell system | H3 | Geohash / S2 | Uniform hex neighbors simplify rings and surge smoothing; S2 is better for polygon coverings, so geofences can still use it |
| Matching | Greedy first, batched later | Global optimization every request | Batching gives most of the benefit with 1-2 s delay; global optimization is costly and fragile |
| Client transport | WebSocket push | Polling every 2 s | Polling 1 million trips every 2 s is 500,000 req/s of mostly unchanged data |
| Partitioning | By city | By driver id hash | Geo queries must see all drivers in an area; hashing scatters them |
| Location durability | Soft state, sampled history | Persist every update synchronously | 250,000 durable writes/s for data that is stale in 4 s is wasted cost |

## Bottlenecks and failure modes

- **Hot cities and events.** A stadium emptying creates thousands of requests in a few cells. Batched matching, queueing riders in a pickup zone, and surge help; capacity for the largest city shards is sized for 3x normal peak.
- **Dispatch leader failover.** The new leader rebuilds pending rides from the rides table (state `requested`) and live driver state from the next round of updates; offers in flight may expire and be re-sent. Expect a 5-10 second blip, not lost rides.
- **Gateway connection storms.** If a gateway region restarts, a million phones reconnect at once. Clients use jittered exponential backoff ([Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md)) and gateways admit connections at a controlled rate.
- **GPS noise.** Urban canyons produce jumps of hundreds of meters. Filter updates with implausible speed, snap to roads (map matching) for trip distance, and use accuracy fields to weight points.
- **ETA service outage.** Degrade to straight-line distance with a city speed factor; matching quality drops but rides still dispatch.
- **Split brain in a city.** Fencing tokens ensure a stale leader's writes are rejected even if it has not noticed it lost the lease.

## Security and abuse

- **Location privacy.** Riders see cars snapped and delayed, never driver identities, until assignment. Precise traces are access-controlled, encrypted at rest and deleted or coarsened after the retention period. Internal access to a specific person's trips is logged and audited.
- **GPS spoofing.** Drivers may fake location to appear near airports or inflate trip distance. Detect impossible speeds, compare with cell-tower and Wi-Fi hints, check device integrity attestations, and review trips whose GPS distance is far above the routed distance.
- **Account fraud.** Stolen payment methods, fake rider accounts colluding with drivers for incentives, and ride-sharing of accounts. Risk scoring at request time, payment pre-authorization, device fingerprinting.
- **Safety features.** Trip sharing with trusted contacts, emergency button that streams location to a safety team, and anomaly detection for unexpected long stops or route deviations.
- **API abuse.** Competitors scraping nearby-car counts to estimate supply; rate limit `/nearby` per account and add positional noise. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs** per city:

- Dispatch latency: 95% of rides with available supply get a first offer within 3 s.
- Request path availability: 99.99% of `POST /v1/rides` return a non-5xx response.
- Location freshness: 99% of available drivers in the index have a position younger than 15 s.
- Invariant: zero confirmed double assignments (monitored, any occurrence pages).

**Key metrics**: location updates/s and ingest lag per city; index size and cell churn; dispatch time to first offer; acceptance rate and offers per assigned ride; unfulfilled request rate; ETA prediction error (predicted versus actual pickup); push delivery latency; WebSocket connection counts per gateway.

**Alerts**: unfulfilled rate above a city baseline by 2x for 10 minutes; median location age above 10 s; dispatch leader changes more than twice in 10 minutes; any double-assignment detection; push delivery p99 above 2 s. See [Observability](../lessons/20-observability.md).

**Cost drivers**: the always-on connection gateways (memory per connection, typically tens of KB), routing/ETA compute (the most CPU-intensive part, because each request triggers many ETA calls), location history storage (about 145 TB hot) and cross-zone data transfer for replication. A cheap win is lowering the update rate for stationary drivers (every 15 s when speed is near zero).

## Evolution

**At 10x (100 million trips per day, 10 million drivers online):** location ingest reaches 2.5 million updates/s. Shard large metros into sub-city cells with ownership handoff for drivers crossing borders. Push ETA computation closer to dispatch with cached travel-time matrices between H3 cells, refreshed every few minutes. Run each region as an independent deployment ("cells" of the platform) so a bad deploy affects a few cities, and see [Multi-region architecture](../lessons/22-multi-region-architecture.md).

**At 100x:** the platform becomes a general real-time marketplace (rides, deliveries, freight) sharing the location and matching layers. Matching moves to continuous optimization with forecasting: reposition idle drivers toward predicted demand, pool riders with similar routes, and plan multi-stop trips. The core invariants and the CAS-plus-fencing approach stay the same; what changes is the sophistication of the ranking and the number of independent city cells.

## Interview-style questions

1. Why not store driver locations in a relational database with a spatial index?

<details><summary>Answer</summary>

Locations change every 4 seconds and are useless after a few more, so durability buys little while every update would cost an index modification and a WAL write. At 20,000 updates/s for a large city that is a lot of write amplification. An in-memory cell index handles updates in microseconds, is small (tens of MB per city), and can be rebuilt from the update stream within seconds after a failure. A relational store is still the right place for the durable ride record.
</details>

2. A dispatch node sends an offer, the driver accepts, but the node crashes before recording the assignment. What happens?

<details><summary>Answer</summary>

The ride row is still `requested`, and the driver is stuck in `offered`. The new dispatch leader (with a higher fencing token) reloads requested rides and re-dispatches. The driver's late acceptance hits the new leader or ride service, finds the offer unknown or expired and gets `409`. The reaper resets the driver to `available`, so they can receive the new offer. No double assignment happens because assignment is a conditional update on the ride's version.
</details>

3. Compare geohash and H3 for "drivers within 1 km".

<details><summary>Answer</summary>

Both bucket points into cells and query a neighborhood. Geohash cells are rectangles whose shape varies with latitude, and you must query the cell plus 8 neighbors, whose corner cells are farther away than edge cells. H3 hexagons have 6 equidistant neighbors, so k-rings approximate circles better and neighbor math is uniform. Geohash is simpler and prefix-friendly for databases; H3 is better for uniform aggregation like surge heatmaps.
</details>

4. How would you reduce average rider wait time without adding drivers?

<details><summary>Answer</summary>

Batch requests for 1-2 seconds and solve a global assignment over the batch instead of greedy nearest-driver; rank by road ETA, not straight-line distance; let drivers about to complete a trip near the pickup receive the next ride; and reposition idle drivers toward forecast demand with heatmaps or incentives.
</details>

5. Why does each ride state update include a version number?

<details><summary>Answer</summary>

It turns each transition into a compare-and-set, so concurrent actors (rider cancelling, driver accepting, a retrying dispatch node) cannot both succeed. Only the update that sees the expected version wins; the other gets zero rows changed and must re-read the state. Clients also use the version to ignore out-of-order push messages.
</details>

## Further reading

- [H3 documentation](https://h3geo.org/docs/) - the official reference for the hexagonal grid, resolutions and k-ring operations.
- [H3: Uber's Hexagonal Hierarchical Spatial Index](https://www.uber.com/blog/h3/) - the first-party engineering post explaining why hexagons were chosen.
- [S2 Geometry library](https://s2geometry.io/) - official documentation of the cube-face Hilbert-curve cell system and region coverings.
- [Geohash (original description by Gustavo Niemeyer)](http://geohash.org/) - the site of the encoding's author.
- [How to do distributed locking (Martin Kleppmann)](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html) - why leases need fencing tokens, directly relevant to dispatch ownership.
- Course lessons: [Consensus and coordination](../lessons/17-consensus-and-coordination.md), [Consistency models](../lessons/16-consistency-models.md), [Distributed data patterns](../lessons/18-distributed-data-patterns.md).
