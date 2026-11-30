---
title: "Design ride-hailing dispatch"
slug: "10-ride-hailing-dispatch"
number: 10
level: "advanced"
summary: "Ingest a quarter of a million driver locations per second, find nearby drivers with a geospatial index, and assign each ride to exactly one driver."
afterLesson: "19-consensus-and-coordination"
estimatedMinutes: 60
status: "review"
sources:
  - title: "H3: hexagonal hierarchical geospatial indexing system (documentation)"
    url: "https://h3geo.org/docs/"
  - title: "H3: Uber's hexagonal hierarchical spatial index (Uber engineering blog)"
    url: "https://www.uber.com/blog/h3/"
  - title: "S2 Geometry library"
    url: "https://s2geometry.io/"
  - title: "Redis GEOSEARCH command"
    url: "https://redis.io/docs/latest/commands/geosearch/"
  - title: "How to do distributed locking (Martin Kleppmann)"
    url: "https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html"
---

## The problem

A rider taps "Request" outside a stadium as a concert ends. Within a few seconds the system must find drivers who are actually close by road, not just by straight-line distance, pick one, offer the ride, and make sure that driver is not simultaneously offered to the rider standing ten metres away. At the same moment, a million drivers across hundreds of cities are each sending a GPS fix every few seconds, and the positions the system holds are already slightly stale by the time it reads them.

Dispatch is a fascinating design problem because it combines three hard things in one loop:

1. **A write-heavy, constantly changing dataset.** Driver positions are mostly overwritten, not accumulated, and the data is only useful for seconds.
2. **A spatial query.** "Which available drivers are within 2 km of this point?" is not something a B-tree on `(lat, lng)` answers well.
3. **A coordination problem.** Each driver can take one trip and each trip needs one driver. Getting that wrong produces double bookings, which riders and drivers notice immediately.

This case study builds on [specialised stores, including geospatial indexes](../../lessons/15-blob-storage-search-and-specialized-stores/index.md), [partitioning](../../lessons/10-partitioning-and-sharding/index.md), [time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md) and [consensus and coordination](../../lessons/19-consensus-and-coordination/index.md).

## Requirements

### Functional

- Drivers go online and offline and stream their location while online.
- Riders see nearby available cars on a map before requesting.
- Riders request a ride from a pickup point; the system offers it to a suitable driver who can accept or decline.
- Once matched, the rider sees the driver approaching in near real time.
- Trips move through a lifecycle (requested, matched, arriving, in progress, completed or cancelled).

**Out of scope:** pricing and surge (we note where they plug in), payments, ratings, routing engine internals, fraud.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Match latency | p95 under 5 s from request to first offer | Riders give up quickly. |
| Location freshness | indexed position under 5 s old | Stale positions produce bad matches. |
| Correctness | a driver is never assigned two active trips | Double booking breaks trust. |
| Availability | dispatch keeps working if one zone fails | Revenue stops when dispatch stops. |
| Durability | trip records are durable; individual location fixes are not | A lost GPS fix is harmless; a lost trip is not. |

That last row is the key insight to state early: **location data and trip data have different durability needs**. Location fixes are high-volume, short-lived and individually disposable. Trip state is low-volume and must never be lost or duplicated. They should live in different stores with different guarantees.

## Estimates

Illustrative assumptions:

- 1 million drivers online at the global peak, across 400 cities. The largest city holds about 5% of them, 50,000 drivers.
- 10 million trips per day.
- Available drivers send a location every 4 s.

**Location writes.** 1 M ÷ 4 s = **250,000 updates per second** globally at peak. With about 100 bytes of payload each (ID, sequence number, latitude, longitude, heading, speed, accuracy, timestamp), that is 25 MB/s of payload, perhaps 50 MB/s with protocol overhead. Over a day, with an average of 500,000 drivers online: 500 K ÷ 4 × 86,400 ≈ 10.8 billion updates ≈ 1.1 TB/day of payload.

**Ride requests.** 10 M ÷ 86,400 s ≈ 116 per second on average. Assume peaks at 3× average: about **350 requests per second globally**, and roughly 20 to 40 per second in the busiest city. Each request triggers a candidate search and ETA calls for maybe 10 to 20 candidate drivers, so a few thousand ETA computations per second at peak.

**Map views.** This is the surprising read load. Suppose 2 million riders have the app open at peak, each refreshing "nearby cars" every 5 s: **400,000 reads per second**, more than the location write rate. Those reads tolerate a few seconds of staleness, which we will exploit.

**Memory for the live index.** 1 M drivers × about 100 bytes per in-memory record (position, state, cell ID, timestamps) ≈ 100 MB, plus index overhead. The whole world's live supply fits in memory on one machine. So the problem is **not storage size; it is update rate, query latency and coordination**. That conclusion shapes the design: an in-memory index, partitioned by geography for locality and blast radius rather than for capacity.

**Rider push.** At peak, suppose 300,000 trips are active. Pushing the driver's position to each rider every 4 s is 75,000 pushes per second over long-lived connections.

## API

Driver and rider apps hold a persistent, authenticated connection (for example WebSocket or a gRPC stream over TLS) for real-time messages, and use plain HTTPS for commands.

**Driver app**

```http
PUT /v1/drivers/me/status
{ "status": "available", "vehicleId": "veh_88" }
```

Location messages on the stream, batched when the network is poor:

```json
{ "driverId": "d_42", "seq": 18233, "ts": "2026-11-30T21:04:07.120Z",
  "lat": 51.50321, "lng": -0.11954, "headingDeg": 84, "speedMps": 6.2, "accuracyM": 8 }
```

- `POST /v1/offers/{offerId}/accept` and `POST /v1/offers/{offerId}/decline`.
- `POST /v1/trips/{tripId}/arrived`, `/start`, `/complete`.

**Rider app**

```http
POST /v1/rides
Idempotency-Key: 3b1f...
{ "pickup": { "lat": 51.5033, "lng": -0.1195 }, "dropoff": { "lat": 51.5155, "lng": -0.0922 },
  "product": "standard" }

202 Accepted
{ "tripId": "t_901", "state": "matching" }
```

- `GET /v1/nearby?lat=..&lng=..&product=standard`: approximate positions of nearby available cars.
- `GET /v1/trips/{tripId}` and `POST /v1/trips/{tripId}/cancel`.
- Stream events to the rider: `trip.matched`, `driver.location`, `trip.state_changed`.

The `seq` field matters: messages can arrive out of order after a reconnect, and the server must ignore a fix whose sequence number is older than the one it already holds. Client timestamps are useful but phone clocks drift; per-driver sequence numbers give a reliable order (see [time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md)).

## Data model

| Store | Entity | Key | Notes |
|---|---|---|---|
| In-memory index (per city shard) | live driver record | `driver_id` | lat, lng, cell, state, last_seq, last_seen |
| In-memory index | cell membership | `cell_id → set of driver_id` | only available drivers |
| Partitioned log | location stream | partition by city | retained 1 to 7 days; replayable |
| Relational DB | `drivers` | `driver_id` | city, vehicle, status, current_trip_id, version |
| Relational DB | `trips` | `trip_id` | rider, driver, state, pickup, dropoff, timestamps, version |
| Relational DB | `offers` | `offer_id` | trip_id, driver_id, expires_at, outcome |
| Object or columnar store | trip trail | `(trip_id, ts)` | GPS points during a trip, for fares and disputes |

The trip lifecycle is a state machine, and every transition is a conditional update on `trips.state` and `version`:

```mermaid
stateDiagram-v2
    [*] --> Requested
    Requested --> Matching: dispatch starts
    Matching --> Offered: driver selected
    Offered --> Matching: decline or timeout
    Offered --> Assigned: driver accepts
    Matching --> NoDrivers: search exhausted
    Assigned --> Arriving: driver en route
    Arriving --> InProgress: rider picked up
    InProgress --> Completed: dropoff
    Assigned --> Cancelled: rider or driver cancels
    Arriving --> Cancelled: rider or driver cancels
    Completed --> [*]
```

Notice the loop between Matching and Offered: a decline or a 15-second timeout sends the trip back to matching with that driver excluded. A trip can bounce several times on a busy night, so the matching step must be cheap to repeat.

## High-level design

```mermaid
flowchart LR
    DA["Driver app"] -->|"location stream"| GW["Connection gateway"]
    RA["Rider app"] --> GW
    GW --> LOG["Location log by city"]
    LOG --> IDX["Geo index shard per city"]
    LOG --> TRAIL["Trip trail store"]
    GW --> TS["Trip service"]
    TS --> DS["Dispatch service per city"]
    DS --> IDX
    DS --> ETA["ETA and routing"]
    TS --> DB[("Trips and drivers DB")]
    IDX --> NB["Nearby cache per cell"]
    NB --> GW
```

Follow two flows. **Location**: driver apps stream fixes to a gateway fleet that terminates connections, which appends them to a log partitioned by city. Each city's geo index shard consumes its partition and updates memory. A second consumer writes trail points for drivers on a trip. **Request**: the trip service creates the trip durably, then asks the dispatch service for that city to find and offer a driver. Dispatch reads the index, asks the ETA service for road-network times, and records the offer and assignment through conditional writes to the trips database. The nearby cache answers the 400,000 map reads per second from per-cell snapshots refreshed every 1 to 2 s, so they never touch the index directly.

```anim
{
  "type": "graph",
  "title": "One ride request, from tap to assignment",
  "nodes": [
    {
      "id": "r",
      "label": "Rider app",
      "col": 0,
      "row": 1
    },
    {
      "id": "g",
      "label": "Gateway",
      "col": 1,
      "row": 1
    },
    {
      "id": "t",
      "label": "Trip service",
      "col": 2,
      "row": 1
    },
    {
      "id": "db",
      "label": "Trips DB",
      "col": 2,
      "row": 3
    },
    {
      "id": "d",
      "label": "Dispatch",
      "col": 3,
      "row": 1
    },
    {
      "id": "i",
      "label": "Geo index",
      "col": 4,
      "row": 0
    },
    {
      "id": "e",
      "label": "ETA service",
      "col": 4,
      "row": 2
    },
    {
      "id": "dr",
      "label": "Driver app",
      "col": 5,
      "row": 1
    }
  ],
  "edges": [
    {
      "from": "r",
      "to": "g"
    },
    {
      "from": "g",
      "to": "t"
    },
    {
      "from": "t",
      "to": "db",
      "label": "insert"
    },
    {
      "from": "t",
      "to": "d",
      "label": "match"
    },
    {
      "from": "d",
      "to": "i",
      "label": "k-ring"
    },
    {
      "from": "d",
      "to": "e",
      "label": "ETAs"
    },
    {
      "from": "d",
      "to": "dr",
      "label": "offer"
    },
    {
      "from": "d",
      "to": "db",
      "label": "assign"
    }
  ],
  "frames": [
    {
      "active": [
        "r",
        "g",
        "t"
      ],
      "edges": [
        [
          "r",
          "g"
        ],
        [
          "g",
          "t"
        ]
      ],
      "caption": "A request arrives; peak is about 350 per second globally."
    },
    {
      "active": [
        "t",
        "db"
      ],
      "edges": [
        [
          "t",
          "db"
        ]
      ],
      "status": {
        "db": "requested"
      },
      "caption": "The trip service stores the trip durably before any matching starts."
    },
    {
      "active": [
        "t",
        "d",
        "i"
      ],
      "edges": [
        [
          "t",
          "d"
        ],
        [
          "d",
          "i"
        ]
      ],
      "status": {
        "i": "18 found"
      },
      "caption": "The city's dispatcher searches the in-memory index for nearby available drivers."
    },
    {
      "active": [
        "d",
        "e"
      ],
      "edges": [
        [
          "d",
          "e"
        ]
      ],
      "status": {
        "e": "top 10"
      },
      "caption": "Road ETAs rank the best 10 to 20 candidates."
    },
    {
      "active": [
        "d",
        "dr"
      ],
      "edges": [
        [
          "d",
          "dr"
        ]
      ],
      "status": {
        "dr": "15 s offer"
      },
      "caption": "The best driver gets an offer that expires in 15 seconds."
    },
    {
      "active": [
        "d",
        "db"
      ],
      "edges": [
        [
          "d",
          "db"
        ]
      ],
      "status": {
        "db": "assigned"
      },
      "caption": "On accept, a conditional write assigns driver and trip exactly once."
    }
  ]
}
```

Notice that only the last step writes the assignment, and it goes through the database, not the in-memory index.

Putting a log between the gateway and the index has two benefits. A restarted or new index replica rebuilds by replaying the last minute of the log, and adding a consumer (for example, supply-and-demand counts for surge pricing) needs no change to the gateway.

## Deep dives

### Deep dive 1: geospatial indexing (geohash, H3, S2)

The question "which drivers are within 2 km of point P?" needs an index that keeps nearby points near each other. All three common schemes **divide the earth into cells with IDs**, so a spatial query becomes "look up these few cell IDs", which any hash map or sorted key-value store can do.

**Geohash** interleaves the bits of latitude and longitude and encodes them in base 32. Longer strings mean smaller cells: 6 characters is about 1.2 km × 0.6 km at the equator, 7 characters about 153 m × 153 m. Nearby points usually share a prefix, so a prefix scan on a sorted store finds them. Redis's geo commands, for example, store a 52-bit geohash as a sorted-set score and answer radius searches with `GEOSEARCH`.

**H3** divides the earth into hexagons at 16 resolutions. Each finer resolution has cells about one seventh the area: resolution 7 averages about 5.2 km², resolution 8 about 0.74 km², resolution 9 about 0.105 km². Its main operation for dispatch is the **k-ring**: all cells within k steps of a cell. A k-ring contains 3k(k+1) + 1 cells, so k = 1 gives 7 cells and k = 2 gives 19.

**S2** projects the sphere onto the six faces of a cube and subdivides each face as a quadtree, numbering cells along a Hilbert curve. Each level quarters the cell area, down to level 30 at under a square centimetre. Cell IDs are 64-bit integers, and an arbitrary region can be "covered" by a small set of cells at mixed levels.

| Scheme | Gains | Costs | Choose when |
|---|---|---|---|
| Geohash | simple strings; prefix scans in any sorted store; built into common databases | cell shape distorts with latitude; neighbours across a boundary can have very different prefixes; Z-order jumps | quick radius search on existing infrastructure |
| H3 | all 6 neighbours are equidistant; k-rings are clean "rings of distance"; great for aggregation such as supply per cell | children only approximately tile the parent; 12 pentagons per resolution; no prefix-scan locality | dispatch candidate rings, surge and heatmaps |
| S2 | exact hierarchy; Hilbert curve gives good locality for range scans; precise region coverings | square cells have unequal neighbour distances (edge versus corner) | storage keyed by cell ranges, geofences, polygon queries |
| Quadtree or R-tree in memory | adapts to density; exact nearest-neighbour search | rebalancing under constant movement; custom code | single-node services with uneven density |

**The boundary problem.** A rider standing at the edge of a cell has drivers 50 m away in the neighbouring cell. Never query only the rider's own cell. With H3 you query the k-ring; with geohash you query the cell plus its 8 neighbours.

**Our choice.** We index available drivers by H3 resolution 9 cells (about 0.1 km² each). For a request, dispatch expands k-rings outward until it has enough candidates: k = 2 covers 19 cells, roughly 2 km²; k = 5 covers 91 cells, roughly 9.6 km². In a dense city centre k = 2 often yields dozens of drivers; at the airport edge it may take k = 8. Then it filters by state and product, keeps the 10 to 20 nearest by straight-line distance, and asks the ETA service for real driving times.

**Update cost.** A location update only touches cell membership when a driver crosses a cell boundary. At city speeds of 10 m/s and cells a few hundred metres across, most updates just overwrite the driver's coordinates in place; maybe one in ten moves the driver between cell sets.

### Deep dive 2: location ingestion and update rates

The update interval is a product decision with a cost curve.

| Interval | Updates/s for 1 M drivers | Position error at 15 m/s | Notes |
|---|---|---|---|
| 1 s | 1,000,000 | up to 15 m | smooth map, heavy battery and data use |
| 4 s | 250,000 | up to 60 m | good default for available drivers |
| 10 s | 100,000 | up to 150 m | acceptable while parked |

The position error column is how far a driver can move between fixes. Dispatch uses ETAs measured in minutes, so 60 m of staleness barely changes a match. We therefore make the interval **adaptive**: about 4 s while available and moving, 10 to 30 s when stationary, and 2 to 4 s during an active trip so the rider's map looks smooth and the trip trail is accurate enough for fares.

What the index shard does with each fix:

```mermaid
flowchart TD
    F["Fix arrives from log"] --> S{"seq newer than last_seq?"}
    S -->|"no"| X["Drop duplicate or stale fix"]
    S -->|"yes"| G{"Plausible after map matching?"}
    G -->|"no"| X
    G -->|"yes"| U["Overwrite lat, lng, last_seen"]
    U --> C{"Crossed into a new cell?"}
    C -->|"no"| D["Done"]
    C -->|"yes"| M["Move driver between cell sets"]
```

The common path is the cheapest one: an in-place overwrite of a few fields. Only boundary crossings touch the cell sets, and stale or implausible fixes are dropped before they can corrupt the index.

**Practical details that matter:**

- **Ordering.** Keep `last_seq` per driver and drop older fixes. This handles duplicates and reordering after reconnects without coordinated clocks.
- **Staleness.** If a driver's `last_seen` is older than, say, 15 s, remove them from the available set. A driver in a tunnel should not be offered rides.
- **Noise.** GPS can jump 100 m in a city canyon. Snap fixes to the road network (map matching) and reject physically impossible jumps.
- **Offline buffering.** During a trip, the app buffers fixes locally when offline and uploads them later. The live index ignores late fixes; the trip trail store accepts them, because fares need the full path.
- **Gateway stickiness.** Long-lived connections are pinned to gateway instances. Deploys must drain connections gradually, or a million drivers reconnect at once (see [load balancing](../../lessons/12-load-balancing-and-traffic-management/index.md)).

**Serving nearby-car reads.** The 400,000 map reads per second do not need exact data. Each index shard publishes, every 1 to 2 s, a compact snapshot per H3 resolution-8 cell: a list of approximate positions of available cars. Gateways cache these snapshots, and a rider's request reads the snapshot for their cell and its ring. The read load lands on a cache that serves precomputed bytes, and the index shard does a fixed amount of work per second regardless of how many riders are looking.

```anim
{
  "type": "bars",
  "title": "Peak load per second, by kind",
  "unit": "requests/s",
  "frames": [
    {
      "bars": [
        {
          "label": "Ride requests",
          "value": 350
        }
      ],
      "caption": "Ride requests are the business event, but only about 350 per second."
    },
    {
      "bars": [
        {
          "label": "Ride requests",
          "value": 350
        },
        {
          "label": "Rider pushes",
          "value": 75000
        }
      ],
      "caption": "Pushing driver positions to 300,000 active trips adds 75,000 per second."
    },
    {
      "bars": [
        {
          "label": "Ride requests",
          "value": 350
        },
        {
          "label": "Rider pushes",
          "value": 75000
        },
        {
          "label": "Location writes",
          "value": 250000
        }
      ],
      "highlight": [
        "Location writes"
      ],
      "caption": "One million drivers every 4 s send 250,000 location writes per second."
    },
    {
      "bars": [
        {
          "label": "Ride requests",
          "value": 350
        },
        {
          "label": "Rider pushes",
          "value": 75000
        },
        {
          "label": "Location writes",
          "value": 250000
        },
        {
          "label": "Map reads",
          "value": 400000
        }
      ],
      "highlight": [
        "Map reads"
      ],
      "caption": "Nearby-car map reads are the largest load at 400,000 per second."
    }
  ]
}
```

Notice that the two biggest loads tolerate seconds of staleness, which is why they go to a log and a snapshot cache rather than the trips database.

### Deep dive 3: matching

Matching has two parts: **candidate generation** (the k-ring search above) and **assignment** (which driver gets which rider).

**Straight-line distance is not enough.** A driver 300 m away across a river may be 12 minutes away by road. Candidate generation uses straight-line distance because it is cheap, and assignment uses ETAs from a routing engine with live traffic.

**Greedy versus batched assignment.** The simplest policy assigns each request, on arrival, to the candidate with the lowest ETA. It is fast but locally optimal. Consider two requests arriving 1 s apart near each other (illustrative ETAs in minutes):

| | Driver D1 | Driver D2 |
|---|---|---|
| Rider R1 | 2 | 4 |
| Rider R2 | 3 | 9 |

Greedy gives R1 the closest driver D1 (2 min), leaving R2 with D2 (9 min): total 11 minutes of pickup time. Assigning R1 to D2 and R2 to D1 gives 4 + 3 = **7 minutes**, and the worst rider waits 4 minutes instead of 9.

**Batched matching** collects requests for a short window (for example 2 s) per area, builds a cost matrix of ETAs between waiting riders and candidate drivers, and solves an assignment problem that minimises total cost. The Hungarian algorithm solves it exactly in O(n³); for large batches, min-cost flow or a greedy approximation with improvement passes is used. The cost function can include more than ETA: driver idle time, acceptance likelihood, or a penalty for very long pickups.

| Policy | Gains | Costs |
|---|---|---|
| Greedy on arrival | lowest latency, simplest | worse total pickup time in dense areas |
| Batched window | better global outcome, fairer worst case | adds up to the window length in latency; more compute |

We use batched matching with a 2 s window in dense cells and greedy elsewhere. A 2 s delay is invisible against a 5 s target and typical pickup times of several minutes.

**Offers and timeouts.** After assignment, dispatch sends an offer with a 15 s expiry. A decline or timeout returns the trip to matching with that driver excluded. A driver who times out repeatedly can be moved offline automatically, which protects riders from a driver who left the app open and walked away.

### Deep dive 4: exactly one driver per trip

This is the correctness core, and where [consensus and coordination](../../lessons/19-consensus-and-coordination/index.md) earns its place.

**Within one city shard,** dispatch runs as a single logical owner. A single-threaded event loop per city (or per region of a big city) processes requests and offers in order, so it never picks the same available driver for two riders in the same batch. That removes most races cheaply.

**But single ownership is an assumption that can break.** If the city owner pauses (a long garbage-collection pause, a network partition), the cluster may promote a new owner while the old one is still running. Now two dispatchers think they own the city. This is the classic split-brain scenario, and the fix has two layers:

1. **Leases with fencing tokens.** City ownership is a lease held in a consensus-backed coordination service (for example etcd or ZooKeeper). Each new lease comes with a monotonically increasing epoch number.
2. **The durable store enforces the invariant.** Assignment is a conditional write that cannot succeed twice, whatever the dispatchers believe:

```sql
-- Assign driver d_42 to trip t_901, only if both are still free.
BEGIN;
UPDATE drivers
   SET status = 'on_trip', current_trip_id = 't_901', version = version + 1
 WHERE driver_id = 'd_42' AND status = 'available' AND current_trip_id IS NULL;
-- application checks: exactly 1 row updated, otherwise ROLLBACK and re-match
UPDATE trips
   SET state = 'assigned', driver_id = 'd_42', dispatch_epoch = 17, version = version + 1
 WHERE trip_id = 't_901' AND state = 'offered';
-- application checks: exactly 1 row updated, otherwise ROLLBACK
COMMIT;
```

The conditional `WHERE` clauses make the transition idempotent and race-safe. A stale dispatcher's write simply updates zero rows. The `dispatch_epoch` column records which owner made the decision, which makes split-brain incidents visible in audits. Kleppmann's essay on distributed locking explains why the lock (lease) alone is not enough and the resource must check a fencing token or an equivalent condition.

The end-to-end flow for one request:

```mermaid
sequenceDiagram
    participant R as Rider app
    participant T as Trip service
    participant D as Dispatch city owner
    participant I as Geo index
    participant E as ETA service
    participant DB as Trips DB
    participant DR as Driver app
    R->>T: POST /rides with Idempotency-Key
    T->>DB: insert trip, state requested
    T->>D: match trip
    D->>I: k-ring search, available drivers
    I-->>D: 18 candidates
    D->>E: ETA matrix for top 10
    E-->>D: ETAs
    D->>DB: trip state offered to d_42
    D->>DR: offer, expires in 15 s
    DR->>D: accept
    D->>DB: conditional assign driver and trip
    D-->>R: trip matched, driver d_42
```

The `Idempotency-Key` on the request matters too: a rider who taps twice on a laggy network must get one trip, not two drivers heading to the same corner.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| City index shard crashes | no matches in that city | warm standby consuming the same log partition; rebuild by replaying the last 60 s |
| Hot city on a big night | one shard saturates | split the city into sub-regions by H3 parent cell, each with its own owner |
| Gateway deploy or crash | mass reconnect storm | connection draining, jittered client reconnect backoff |
| Clock skew on phones | out-of-order positions | per-driver sequence numbers; server receive time for staleness |
| ETA service slow | match latency breaches target | timeouts with fallback to straight-line estimates scaled by a city factor |
| Split-brain dispatcher | potential double assignment | leases with epochs, conditional writes in the trips DB |
| Location log lag | stale index | alert on consumer lag; index marks drivers stale after 15 s regardless |
| Driver ghosting (app open, driver absent) | repeated offer timeouts | auto-offline after N timeouts |

Notice what is **not** in the table: losing individual location updates. Because fixes are overwritten every few seconds, the system tolerates dropping some of them under load. Shedding location writes before shedding ride requests is a deliberate degradation policy.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| In-memory index per city | microsecond queries, simple | must rebuild on restart; city sizing | default for live supply |
| Geo database (for example PostGIS or Redis GEO) | less custom code; persistence | write amplification at 250 K updates/s; harder to tune | smaller fleets, early stage |
| Partition by city | locality, small blast radius | uneven sizes; cross-border trips | almost always the first cut |
| Partition by cell hash | even load | nearby cells on different shards; scatter-gather queries | not for dispatch, fine for analytics |
| Greedy matching | lowest latency | worse totals in dense areas | sparse areas, early stage |
| Batched matching | better global outcome | added latency, compute | dense urban areas |
| Strongly consistent assignment in DB | no double booking | one write path per city | always, for the assignment step |

The alternative worth discussing out loud is **putting locations in a database directly**. It works at small scale, but most of those writes are worthless seconds later, and a durable database pays for replication and disk writes on every one. Holding live positions in memory and only durably storing what matters (trips, offers, trip trails) matches cost to value.

## Evolution

**At 10× (10 M drivers online, 2.5 M updates/s).** A single city shard may no longer be enough for megacities, so split by H3 resolution-5 or resolution-6 parent cells with their own owners, and handle requests near a sub-region border by querying both neighbours. The gateway fleet becomes the largest component by machine count. Batched matching moves to per-sub-region solvers. The nearby-car snapshots become a fan-out problem best served from a CDN-like push tier.

**At 100×.** You are dispatching many kinds of work: rides, deliveries, pooled trips, scheduled trips. Matching becomes a marketplace optimisation with forecasts of supply and demand per cell, and drivers are repositioned proactively toward predicted demand. Multi-region deployment matters: a city's dispatch runs in the nearest region with a warm standby in another, and failover is a lease transfer with a new epoch (see [multi-region architecture](../../lessons/26-multi-region-architecture/index.md)).

What does not change: live positions in memory, disposable location fixes, and a single durable conditional write as the guard on assignment.

## Interview walkthrough

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Ride requests, live locations, nearby cars, matching, trip lifecycle. Exclude pricing and payments. Name the invariant: one driver, one active trip. |
| 5 to 10 min | Estimate | 1 M drivers ÷ 4 s = 250 K writes/s; 350 requests/s; 400 K map reads/s; index fits in ~100 MB. Conclude: memory-resident, partitioned by city. |
| 10 to 15 min | API | Location stream with sequence numbers; `POST /rides` with idempotency key; offers with accept and decline. |
| 15 to 20 min | Data | In-memory index versus durable trips DB; the trip state machine. |
| 20 to 28 min | High-level | Gateway, location log, index shards, dispatch per city, ETA service, nearby snapshots. |
| 28 to 40 min | Deep dives | Geohash versus H3 versus S2 with the boundary problem; greedy versus batched matching with the 2×2 example; split-brain and conditional assignment. |
| 40 to 45 min | Wrap-up | Degradation policy (drop fixes before requests), hot-city splitting, what changes at 10×. |

Likely follow-up questions:

- **"Why hexagons?"** Every neighbour is the same distance away, so k-rings approximate circles well and per-cell aggregates (supply, demand) compare fairly. Squares have corner neighbours farther than edge neighbours.
- **"What if a driver accepts after the offer expired?"** The accept is a conditional update on the offer and trip states. If the trip moved on, zero rows change and the app shows "offer expired".
- **"How do you test matching changes safely?"** Replay recorded request and location streams against the new algorithm offline, then run a city-level experiment comparing pickup times and cancellation rates.

## Further reading

- [H3 documentation](https://h3geo.org/docs/): resolutions, cell areas, k-rings and the reasons for choosing hexagons.
- [H3: Uber's hexagonal hierarchical spatial index](https://www.uber.com/blog/h3/): one company's explanation of why it built H3 for marketplace analysis.
- [S2 Geometry](https://s2geometry.io/): cube-face quadtree, Hilbert-curve cell IDs and region coverings.
- [Redis GEOSEARCH](https://redis.io/docs/latest/commands/geosearch/): a production radius search built on geohash-encoded sorted sets.
- [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html): why leases need fencing tokens, the reason our assignment uses conditional writes.
