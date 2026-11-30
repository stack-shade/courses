---
title: "Design ride-hailing dispatch"
subtitle: "Geospatial indexing, location streams and matching"
---

<!-- layout: title -->
# Design ride-hailing dispatch
Find nearby drivers fast and assign each ride exactly once

???
This case study designs the dispatch core of a ride-hailing app. It combines a write-heavy stream of locations, a spatial query and a coordination problem in one loop. We follow the 45-minute review method from clarify to wrap-up.

---

<!-- layout: bullets -->
# Scope and invariant
- Drivers stream locations while online
- Riders see nearby cars, then request a ride
- Dispatch offers to one driver; accept or decline
- Out of scope: pricing, payments, ratings
- Invariant: **one driver, one active trip**

???
We keep live locations, nearby cars, matching and the trip lifecycle. Pricing and payments are out. The most important thing to say early is the invariant: a driver must never hold two active trips.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **250,000** location writes/s from 1 M drivers every 4 s
- **350** ride requests/s at global peak
- **400,000** nearby-car reads/s from open apps
- **~100 MB** holds every live driver in memory

???
One million drivers every four seconds is a quarter of a million writes per second. Ride requests are tiny by comparison. Map reads are the surprise, larger than the writes. And the whole live index fits in memory, so the challenge is rate and coordination, not size.

---

<!-- layout: statement -->
# Location fixes are disposable; trips are not
Keep them in different stores with different guarantees.

???
A GPS fix is useless seconds later and is overwritten anyway. A trip record must never be lost or duplicated. So positions live in memory fed by a log, and trips live in a durable database with conditional writes.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
    DA["Driver app"] --> GW["Gateway"]
    GW --> LOG["Location log by city"]
    LOG --> IDX["Geo index per city"]
    GW --> TS["Trip service"]
    TS --> DS["Dispatch per city"]
    DS --> IDX
    DS --> ETA["ETA service"]
    TS --> DB[("Trips DB")]
```
Locations flow through a log; assignments go to the durable DB.

???
Driver fixes go through a gateway into a log partitioned by city. Each city's index consumes its partition. Ride requests go to the trip service, which asks that city's dispatcher to search the index, get road ETAs and record the assignment durably.

---

<!-- layout: anim -->
# Matching one request
```anim
{
  "type": "sequence",
  "title": "Matching one ride request",
  "participants": [
    "Rider",
    "Trip service",
    "Dispatch",
    "Geo index",
    "Driver"
  ],
  "messages": [
    {
      "from": "Rider",
      "to": "Trip service",
      "label": "POST /rides + Idempotency-Key",
      "caption": "The rider requests a trip; the key makes a double tap safe."
    },
    {
      "from": "Trip service",
      "to": "Dispatch",
      "label": "match trip",
      "caption": "The trip is stored, then handed to the city's dispatcher."
    },
    {
      "from": "Dispatch",
      "to": "Geo index",
      "label": "k-ring search",
      "caption": "Dispatch searches rings of cells around the pickup point."
    },
    {
      "from": "Geo index",
      "to": "Dispatch",
      "label": "18 candidates",
      "caption": "The index returns nearby available drivers from memory."
    },
    {
      "from": "Dispatch",
      "to": "Driver",
      "label": "offer, expires in 15 s",
      "caption": "After ranking by road ETA, the best driver gets an offer."
    },
    {
      "from": "Driver",
      "to": "Dispatch",
      "label": "accept",
      "caption": "The driver accepts and dispatch writes the assignment conditionally."
    },
    {
      "from": "Dispatch",
      "to": "Rider",
      "label": "matched, driver d_42",
      "caption": "The rider sees the driver, well inside the 5 s target."
    }
  ]
}
```
The index is memory; the assignment is a durable write.

???
Follow one request end to end. The trip is stored first, so nothing is lost if dispatch restarts. Dispatch searches the in-memory geo index, ranks candidates by road ETA and sends a fifteen-second offer. Only the accepted offer becomes a conditional write in the trips database.

---

<!-- layout: compare -->
# Geohash versus H3
## Geohash
- Bit-interleaved lat and lng, base 32
- Prefix scans on any sorted store
- Cells distort with latitude
- Neighbours may have different prefixes
## H3
- Hexagons at 16 resolutions
- All six neighbours equidistant
- Clean k-rings: 7, 19, 37 cells
- Great for per-cell aggregates

???
Geohash is simple and works on existing sorted stores, but cells distort and boundaries are awkward. H3 hexagons have equidistant neighbours, so rings of cells approximate circles well. That makes H3 a natural fit for candidate search and supply-and-demand per cell.

---

<!-- layout: bullets -->
# Where S2 fits
- Cube faces subdivided as quadtrees
- Hilbert curve gives good range-scan locality
- Exact parent-child hierarchy, 64-bit cell IDs
- Precise coverings for geofences and polygons
- Square cells: corner neighbours are farther

???
S2 is the third common option. Its Hilbert curve keeps nearby cells close in key order, which is great for range scans in storage. It is strong for geofences and polygons. For ring-shaped candidate search, hexagons are usually more convenient.

---

<!-- layout: numbers -->
# Candidate search with H3 res 9
- **0.105 km²** average cell area
- **19 cells** in a k = 2 ring, about **2 km²**
- **91 cells** in a k = 5 ring, about **9.6 km²**
- **10 to 20** nearest candidates sent for road ETAs

???
We index available drivers by resolution nine cells. We expand rings outward until we have enough candidates, which is two rings downtown and maybe eight at the airport. Never query only the rider's own cell, because the nearest driver may be just across the boundary.

---

<!-- layout: compare -->
# Location update rate
## Faster, every 1 s
- Smooth rider map
- Error up to 15 m at 15 m/s
- 1 M writes/s and battery drain
## Adaptive, about 4 s
- Error up to 60 m, irrelevant to ETAs
- 250 K writes/s
- Slower when parked, faster on trip

???
The interval is a product decision with a cost curve. Sixty metres of staleness barely changes an ETA measured in minutes. So we send every four seconds when available, slower when parked, and faster during a trip for a smooth map and accurate fares.

---

<!-- layout: numbers -->
# Greedy versus batched matching
- **2 + 9 = 11 min** total pickup time with greedy
- **4 + 3 = 7 min** with batched assignment
- **9 to 4 min** worst rider wait improves
- **2 s** batch window, invisible against a 5 s target

???
Greedy gives the first rider the nearest driver and leaves the second rider stranded. Batching requests for two seconds and solving an assignment problem cuts total pickup time from eleven to seven minutes here. The cost is a small, bounded delay.

---

<!-- layout: code -->
# Assignment as a conditional write
```sql
UPDATE drivers
   SET status = 'on_trip', current_trip_id = 't_901'
 WHERE driver_id = 'd_42'
   AND status = 'available'
   AND current_trip_id IS NULL;
-- 0 rows updated: someone else won, re-match
UPDATE trips
   SET state = 'assigned', driver_id = 'd_42', dispatch_epoch = 17
 WHERE trip_id = 't_901' AND state = 'offered';
```

???
Even with one dispatcher per city, a paused owner and a new owner can both act. Leases with epochs reduce that risk, but the database is the final guard. Both updates run in one transaction, and if either touches zero rows we roll back and re-match.

---

<!-- layout: anim -->
# Split brain meets a conditional write
```anim
{
  "type": "table",
  "title": "A paused dispatcher wakes up",
  "columns": [
    "writer",
    "epoch",
    "trip",
    "rows updated",
    "d_42 status"
  ],
  "frames": [
    {
      "rows": [
        [
          "start",
          "-",
          "-",
          "-",
          "available"
        ]
      ],
      "caption": "Driver d_42 is available. Owner A pauses; owner B takes the lease."
    },
    {
      "rows": [
        [
          "start",
          "-",
          "-",
          "-",
          "available"
        ],
        [
          "owner B",
          "17",
          "t_901",
          "1",
          "on_trip"
        ]
      ],
      "highlightRows": [
        1
      ],
      "caption": "B assigns d_42 to t_901. The WHERE clause matched, so one row changed."
    },
    {
      "rows": [
        [
          "start",
          "-",
          "-",
          "-",
          "available"
        ],
        [
          "owner B",
          "17",
          "t_901",
          "1",
          "on_trip"
        ],
        [
          "owner A",
          "16",
          "t_877",
          "0",
          "on_trip"
        ]
      ],
      "highlight": [
        [
          2,
          3
        ]
      ],
      "caption": "Stale A tries d_42 for another trip. The driver is not available, so zero rows change."
    },
    {
      "rows": [
        [
          "start",
          "-",
          "-",
          "-",
          "available"
        ],
        [
          "owner B",
          "17",
          "t_901",
          "1",
          "on_trip"
        ],
        [
          "owner A",
          "16",
          "t_877",
          "0",
          "on_trip"
        ]
      ],
      "highlightRows": [
        2
      ],
      "caption": "A rolls back and re-matches t_877. Driver d_42 has exactly one trip."
    }
  ]
}
```

???
Here the lease failed us: two dispatchers both believe they own the city. Owner B assigns driver d_42 first, and its conditional update changes one row. When the paused owner A wakes up and tries the same driver, the WHERE clause matches nothing. Zero rows updated means roll back and re-match, so the database keeps the invariant.

---

<!-- layout: bullets -->
# Failure modes to name
- Index shard crash: warm standby, replay last 60 s
- Hot city: split by H3 parent cell
- Reconnect storm: drain connections, jittered backoff
- Phone clock skew: per-driver sequence numbers
- Overload: shed location fixes before ride requests

???
Name concrete failures and fixes. The interesting one is the degradation policy: under load we drop some location fixes, because the next one arrives in seconds. We never drop ride requests if we can avoid it.

---

<!-- layout: quiz -->
# A stale dispatcher sends an assignment. What stops a double booking?
- The driver app rejects the second offer
- The conditional update matches zero rows (correct)
- The location log orders the writes
- H3 cells are exclusive to one dispatcher

???
The conditional write is the guard. It only succeeds if the driver is still available and the trip is still in the offered state. A stale dispatcher's write changes nothing, and the epoch column shows who decided.

---

<!-- layout: recap -->
# Recap
- Live positions in memory, fed by a city-partitioned log
- H3 k-rings for candidates, road ETAs for ranking
- Adaptive update rates match cost to value
- Batched matching beats greedy in dense areas
- Leases plus conditional writes enforce one driver per trip

???
To recap: separate disposable location data from durable trip data. Use a cell index with rings to find candidates, and real road times to rank them. And enforce the core invariant in the database, not only in the dispatcher's memory.
