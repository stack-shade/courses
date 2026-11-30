---
title: "Multi-region architecture"
subtitle: "Lesson 26 · Design at scale and practice"
---

<!-- layout: title -->
# Multi-region architecture
Serve the world and survive losing a region

???
This lesson is about running one system in several cloud regions at once. We will look at why you would do it, what it costs, and how to keep data correct when copies live thousands of kilometres apart.

---

<!-- layout: numbers -->
# One region has two limits
- **~157 ms** minimum round trip, east coast US to Sydney, in fibre
- **5 calls** in sequence cost about a second of pure waiting
- **0 zones** survive a region-wide fault

???
Our store runs in one region with three zones. Physics alone puts a Sydney shopper about 157 milliseconds away per round trip, and real paths are slower. And zones do not help when the whole region has a problem, such as a bad control-plane deploy.

---

<!-- layout: diagram -->
# The mental model: branch offices and a ledger
```mermaid
flowchart TD
  U["Users"] --> R["Global routing"]
  R --> A["Region A"]
  R --> B["Region B"]
  A --> DA["Data owned by A"]
  B --> DB["Data owned by B"]
  DA -.-> DB
```
Routing picks a region. Data ownership decides who may write.

???
Think of regions as branch offices. The routing layer decides which branch a customer walks into. The real question is the ledger: who owns each record, and how do the other branches learn about changes.

---

<!-- layout: bullets -->
# Two numbers frame every decision
- **RTO**: how long you may be down after a region fails
- **RPO**: how much recent data you may lose, in time
- Async replication: RPO equals replication lag at failure time
- Sync replication: RPO zero, every write pays a cross-region round trip

???
Before choosing anything, get the recovery time objective and the recovery point objective from the business. They decide which pattern you can afford. Remember the key link: with async replication, your real RPO is whatever the lag is at the moment of failure.

---

<!-- layout: bullets -->
# The ladder of patterns
- **Backup and restore**: hours to recover, cheapest
- **Pilot light**: data replicated, no servers running
- **Warm standby**: data plus a small fleet
- **Active-passive**: full idle fleet, one writer
- **Active-active**: every region serves live traffic

???
Each rung costs more and recovers faster. Most teams do not need the top rung for everything. Pick the lowest rung that meets your RTO and RPO for each part of the system.

---

<!-- layout: compare -->
# Active-passive vs active-active
## Active-passive
- One writer, no conflicts
- Little code change
- Idle standby capacity
- Failover is rare, so it rots
## Active-active
- Local latency everywhere
- Failover is a routine traffic shift
- Needs ownership or conflict handling
- More routing logic

???
Active-passive is simple but gives no latency benefit and its failover path is exercised rarely. Active-active is faster for users and practises failover every day, but forces you to decide who may write each record.

---

<!-- layout: numbers -->
# Headroom for losing one of N regions
- **2 regions**: run at most 50% at peak
- **3 regions**: run at most 67% at peak
- **4 regions**: run at most 75% at peak

???
If a region fails, the survivors absorb its load. With N regions, each can run at most N minus one over N of its capacity. That is why three regions is often cheaper insurance than two.

---

<!-- layout: anim -->
# Why 70% each is not safe with two regions

```anim
{
  "type": "bars",
  "title": "Losing one of two regions",
  "unit": "% of capacity",
  "max": 140,
  "frames": [
    { "bars": [{ "label": "Region A", "value": 70 }, { "label": "Region B", "value": 70 }], "caption": "Two regions each run at 70% at peak." },
    { "bars": [{ "label": "Region A", "value": 140 }, { "label": "Region B", "value": 0 }], "highlight": ["Region A"], "caption": "Region B fails; the survivor needs 140%." },
    { "bars": [{ "label": "Region A", "value": 50 }, { "label": "Region B", "value": 50 }], "caption": "Cap each region at 50%." },
    { "bars": [{ "label": "Region A", "value": 100 }, { "label": "Region B", "value": 0 }], "highlight": ["Region A"], "caption": "The survivor now lands at exactly 100%." }
  ]
}
```

The survivor carries the sum of both peaks.

???
Start with two regions at seventy percent each, which looks comfortable. When region B fails, all of its load lands on region A, which now needs one hundred and forty percent and falls over too. Capping each region at fifty percent means the survivor lands at exactly one hundred percent. The cap has to exist before the failure, not during it.

---

<!-- layout: section -->
# Where data lives
Classify first, then choose replication per class

???
Routing is the easy half. The data layer decides whether multi-region works or quietly corrupts records.

---

<!-- layout: bullets -->
# Four classes of data
- **Reference**: catalogue, config. Replicate everywhere async
- **User-owned**: cart, profile. One home region writes
- **Contended**: stock, balances. Single writer or consensus
- **Regulated**: must stay in a jurisdiction by law

???
Never pick one strategy for all data. Reference data tolerates a few seconds of staleness. User-owned data gets a home region. Contended data with invariants needs a single writer or a quorum. Regulated data goes where the law says.

---

<!-- layout: diagram -->
# Home region: forward writes to the owner
```mermaid
sequenceDiagram
  participant C as Client
  participant E as EU region
  participant H as US home region
  C->>E: PUT cart item
  E->>H: Forward write
  H-->>E: 200 OK
  E-->>C: 200 OK
```
Only travellers pay the cross-region hop.

???
A request lands in the nearest region. If the user's home is elsewhere, the write is forwarded to the owner. Because only one region writes each record, there are no conflicts, and only users away from home pay the extra round trip.

---

<!-- layout: bullets -->
# Resolving conflicts
- **Last writer wins**: simple, silently drops a write
- **Version vectors**: detect concurrency, app merges both
- **CRDTs**: merge-safe counters, sets and maps
- **Avoid it**: single writer or quorum for invariants

???
If two regions write the same record at once you have a conflict. Last writer wins is fine only for loss-tolerant data. CRDTs converge automatically but cannot enforce invariants like no overselling. For money and stock, avoid the conflict altogether.

---

<!-- layout: compare -->
# Routing users to a region
## DNS-based
- Cheap and simple
- Failover limited by TTL and caching
- Client subnet improves location
## Anycast
- One IP, network picks nearest site
- Fast failover, no client caches
- Used by global load balancers

???
DNS routing works but clients cache answers, sometimes beyond the TTL, so failover takes at least a minute. Anycast advertises one address from many places, so the network moves traffic within seconds. Mobile apps can also choose endpoints themselves.

---

<!-- layout: bullets -->
# Failing over safely
- Health signal must match user experience, use synthetic transactions
- Automate traffic shifts, guard database promotion
- **Fence** old primaries with an epoch number
- Treat failback as a separate risky operation

???
A region that answers health checks but cannot write is not healthy, so probe real flows. Split brain is the big danger: two primaries writing. Fencing gives the new primary a higher epoch and storage rejects the old one. And failing back needs explicit reconciliation of unreplicated writes.

---

<!-- layout: anim -->
# Failure drill: losing North America

```anim
{
  "type": "graph",
  "title": "NA region fails",
  "nodes": [
    { "id": "lb", "label": "Anycast edge", "col": 0, "row": 2 },
    { "id": "na", "label": "NA region", "col": 2, "row": 0 },
    { "id": "eu", "label": "EU region", "col": 2, "row": 2 },
    { "id": "ap", "label": "APAC region", "col": 2, "row": 4 }
  ],
  "edges": [
    { "from": "lb", "to": "na" },
    { "from": "lb", "to": "eu" },
    { "from": "lb", "to": "ap" }
  ],
  "frames": [
    { "active": ["lb", "na", "eu", "ap"], "edges": [["lb", "na"], ["lb", "eu"], ["lb", "ap"]], "status": { "na": "15,000 req/s", "eu": "9,000 req/s", "ap": "6,000 req/s" }, "caption": "Normal routing: each continent uses its own region." },
    { "active": ["lb", "na"], "edges": [["lb", "na"]], "status": { "na": "unhealthy" }, "caption": "Three failed probes mark NA unhealthy after 30 s." },
    { "active": ["lb", "eu", "ap"], "edges": [["lb", "eu"], ["lb", "ap"]], "muted": ["na"], "status": { "eu": "19,000 req/s", "ap": "11,000 req/s" }, "caption": "Anycast moves NA traffic to EU and APAC at once." },
    { "active": ["eu", "ap"], "muted": ["na"], "status": { "eu": "2 of 3", "ap": "2 of 3" }, "caption": "Orders continue on a two-of-three quorum." }
  ]
}
```

Detection takes 30 s; anycast moves traffic without waiting for DNS caches.

???
Normally each region serves its own continent. The edge marks North America unhealthy after three failed synthetic checkouts ten seconds apart. Anycast shifts its traffic straight away, so Europe rises to nineteen thousand and Asia-Pacific to eleven thousand requests per second. Orders keep committing because the two surviving regions still form a majority.

---

<!-- layout: numbers -->
# Worked example: a three-region store
- **30,000 req/s** global peak, 3% writes
- **~450 cart writes/s** at risk per second of lag in NA
- **70-90 ms** quorum commit for orders, illustrative
- **~30 s** to detect loss with three failed probes

???
Carts use home regions with async replicas, so one second of lag puts about 450 writes at risk, inside the five-second RPO. Orders and stock use a quorum across three regions, adding roughly 70 to 90 milliseconds to checkout only. Detection takes about thirty seconds, well inside a fifteen-minute RTO.

---

<!-- layout: bullets -->
# Failure modes to plan for
- **Split brain** after a partition: fencing and quorum promotion
- **Cascading failover**: size each region for worst case
- **Lag spike** silently breaks RPO: alert on lag
- **Hidden single-region dependency**: auth, DNS, secrets

???
These are the ways multi-region designs fail in practice. Notice that most are planning failures, not technology failures. Inventory every dependency on the request path, including the boring ones.

---

<!-- layout: quiz -->
# Which data needs a single writer or quorum?
- Product catalogue descriptions
- Last-seen timestamps
- Seat inventory for a concert (correct)
- Feature flag values

???
Seat inventory has an invariant: never sell a seat twice. Concurrent writes in two regions could break it, so it needs one owner or a quorum. The others tolerate staleness or a lost update.

---

<!-- layout: recap -->
# Recap
- Know whether you solve latency, regional failure, or both
- Set RTO and RPO before picking a pattern
- Classify data and replicate each class differently
- Prefer single-writer ownership; use CRDTs or merges elsewhere
- Size regions for one-region loss and fence old primaries
- Practise failover until it is boring

???
Multi-region is a set of choices per data class, not one switch. Start from targets, avoid conflicts where you can, and practise the failure so it works when it matters. Next lesson looks at architecture styles and how system boundaries shape blast radius.
