---
title: "Multi-region architecture"
slug: "26-multi-region-architecture"
number: 26
module: "design-practice"
summary: "Active-passive and active-active regions, data placement, global routing and conflict resolution."
objectives:
  - "Compare active-passive and active-active designs"
  - "Decide where data lives and how it replicates across regions"
  - "Route users globally and handle regional failure"
prerequisites: ["09-replication", "18-consistency-models-and-cap", "23-resilience-and-disaster-recovery"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "AWS Whitepaper: Disaster Recovery of Workloads on AWS"
    url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-workloads-on-aws.html"
  - title: "AWS Whitepaper: AWS Multi-Region Fundamentals"
    url: "https://docs.aws.amazon.com/whitepapers/latest/aws-multi-region-fundamentals/aws-multi-region-fundamentals.html"
  - title: "Spanner: Google's Globally-Distributed Database (OSDI 2012)"
    url: "https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett"
  - title: "Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "Shapiro et al.: Conflict-free Replicated Data Types"
    url: "https://inria.hal.science/inria-00609399"
  - title: "RFC 7871: Client Subnet in DNS Queries"
    url: "https://www.rfc-editor.org/rfc/rfc7871"
---

## Why this matters

Picture an online store that runs in one cloud region on the east coast of North America. It is well built: three availability zones, replicated database, autoscaling. Two problems remain.

The first is distance. A shopper in Sydney is roughly 15,700 km from that region in a straight line. Light in optical fibre travels at about 200,000 km/s, so even a perfect straight cable gives a round trip of about 157 ms. Real paths are longer, so expect something nearer 200 ms. A checkout page that makes five sequential calls to the backend spends about a second waiting on physics before any server does work.

The second is the region itself. Zones protect you from a failed data centre. They do not protect you from a regional event: a bad control-plane deploy, a regional network fault, or a dependency that every zone shares. If the business says "checkout must survive the loss of a region with at most 15 minutes of downtime and at most 1 minute of lost orders", a single region cannot meet that target no matter how good it is.

Multi-region architecture answers both problems, at a price: idle capacity or coordination latency, plus the hardest problem in distributed systems, two distant copies of the same data that can disagree. This lesson shows how to decide how much multi-region you need and how to build it.

## Mental model

Think of regions as branch offices of one company. Each branch can serve customers walking in. The hard question is the ledger. Either one head office owns the ledger and branches phone it for every change (slow, but one truth), or every branch keeps its own ledger and they reconcile at night (fast, but they can disagree). Most real designs mix the two: each customer has a home branch that owns their records, and every branch keeps a read-only copy of the catalogue.

```mermaid
flowchart TD
  U["Users worldwide"] --> R["Global routing"]
  R --> A["Region A"]
  R --> B["Region B"]
  A --> DA["Data owned by A"]
  B --> DB["Data owned by B"]
  DA -.->|"async copy"| DB
  DB -.->|"async copy"| DA
```

Notice the two layers. Routing decides which region a request goes to. Data decides which region may change a record and how others learn about the change. Every multi-region design answers those two questions, plus a plan for losing a region.

Two numbers frame every decision, and you met them in the resilience lesson:

- **RTO** (recovery time objective): how long the service may be down after a regional failure.
- **RPO** (recovery point objective): how much recent data you may lose, measured in time.

With asynchronous replication, your RPO is at least your replication lag. With synchronous replication across regions, your RPO can be zero, but every write waits for a cross-region round trip.

## Deployment patterns: from backup to active-active

The cloud disaster-recovery literature describes a ladder of patterns. Each rung costs more and recovers faster.

| Pattern | What runs in the second region | Typical RTO | Typical RPO | Relative cost |
|---|---|---|---|---|
| Backup and restore | Backups only | Hours | Hours (backup interval) | Lowest |
| Pilot light | Replicated data, no app servers | Tens of minutes | Seconds to minutes | Low |
| Warm standby | Data plus a small app fleet | Minutes | Seconds | Medium |
| Active-passive (hot standby) | Full fleet, not serving | Minutes, mostly detection | Seconds | High |
| Active-active | Full fleet, serving traffic | Seconds to minutes | Zero to seconds | Highest |

The RTO and RPO ranges are typical, not guarantees; they depend on automation and replication lag.

### Active-passive

One region (the primary) serves all traffic and owns all writes. The standby region receives replicated data and either runs a scaled-down fleet or a full one. On failure you promote the standby database, scale up the fleet if needed and move traffic.

Gains: one writer means no write conflicts, and the application barely changes. Costs: distant users still see high latency, standby capacity sits idle, and failover is rare, so it is easy to get wrong. A path that runs once a year is usually broken in a way nobody has noticed.

### Active-active

Every region serves live traffic and reads are local. Writes go to the record's single owner, or are accepted locally and replicated. Gains: low latency everywhere, and failover is "stop sending traffic to the bad region", a path exercised daily. Costs: either each record has one writing region, or you must resolve conflicting writes.

### Capacity for failover

Active-active is not free spare capacity. If two regions each run at 70% of their capacity and one fails, the survivor needs 140%. It falls over too. To survive the loss of one region out of N, each region must run at no more than (N − 1) / N of its capacity at peak:

| Regions | Max safe peak utilisation per region | Idle headroom |
|---|---|---|
| 2 | 50% | 50% |
| 3 | 67% | 33% |
| 4 | 75% | 25% |

```anim
{
  "type": "bars",
  "title": "Losing one of two regions",
  "unit": "% of capacity",
  "max": 140,
  "frames": [
    { "bars": [{ "label": "Region A", "value": 70 }, { "label": "Region B", "value": 70 }], "caption": "Two regions each run at 70% of capacity at peak." },
    { "bars": [{ "label": "Region A", "value": 140 }, { "label": "Region B", "value": 0 }], "highlight": ["Region A"], "caption": "Region B fails; the survivor needs 140% and falls over too." },
    { "bars": [{ "label": "Region A", "value": 50 }, { "label": "Region B", "value": 50 }], "caption": "Cap each region at 50%, the safe maximum for two regions." },
    { "bars": [{ "label": "Region A", "value": 100 }, { "label": "Region B", "value": 0 }], "highlight": ["Region A"], "caption": "Now the survivor absorbs the full load at exactly 100%." }
  ]
}
```

Notice that the survivor carries the sum of both peaks, so the cap must be set before the failure.

This is why many large systems prefer three or more regions: the insurance premium drops as N grows.

> [!IMPORTANT]
> Failover capacity must exist before the failure, or be obtainable without the failed region. Scaling up during a regional outage competes with every other customer doing the same thing. Designs that stay up without needing to create new resources during the event are called statically stable.

## Where data lives and how it moves

Routing is the easy part. Data decides whether multi-region is a success or a source of corruption.

### Classify the data first

Do not choose one replication strategy for everything. Sort data into classes:

1. **Reference data** (catalogue, configuration, feature flags): written rarely, read everywhere. Replicate everywhere asynchronously. Staleness of seconds is fine.
2. **User-owned data** (profile, cart, messages): mostly touched by one user, who is mostly in one place. Give each user a **home region** that owns writes. Other regions may hold read replicas.
3. **Shared contended data** (inventory counts, account balances, unique usernames): many users can change the same record. This needs a single writer or a consensus protocol. It is the class that forces hard trade-offs.
4. **Regulated data** (records under data-residency law): must stay in a jurisdiction. Placement is a legal requirement, not a performance choice.

### Single writer per record

The cleanest way to avoid conflicts is to let only one region write a given record at any moment. The home-region pattern does this per user: a request arriving elsewhere is forwarded to the home region, or routing sends the user home in the first place.

```mermaid
sequenceDiagram
  participant C as Client in EU
  participant E as EU region
  participant H as US region (home)
  C->>E: PUT /cart/items
  E->>E: Look up home region for user
  E->>H: Forward write
  H->>H: Commit locally
  H-->>E: 200 OK
  E-->>C: 200 OK
  H--)E: Async replicate cart row
```

The write pays one cross-region round trip only when the user is away from home. Moving a user's home (because they relocated) is an explicit migration: freeze writes for that user, copy, switch the owner pointer, unfreeze.

### Synchronous replication and consensus

For contended data that must never lose a write, commit through a consensus protocol (Raft or Paxos) with replicas in different regions. A write commits once a majority acknowledges it, so commit latency is at least the round trip to the nearest majority: with the two closest regions 70 ms apart, every write costs at least 70 ms. Systems such as the one in the Spanner paper place replicas so a quorum sits near the heaviest writers. You get zero RPO and no conflicts, and pay write latency on every write, not just during failures.

### Asynchronous replication and lag

Asynchronous replication commits locally and ships changes later, so remote copies trail by the replication lag. If lag is 1 s when the region dies, about the last second of writes is lost or stuck until it returns. Monitor lag as a first-class metric: your real RPO is the lag at the moment of failure, not on a quiet day.

## Conflicts and how to resolve them

If two regions accept writes to the same record concurrently, you have a conflict. There are four broad strategies.

- **Last writer wins (LWW).** Keep the write with the highest timestamp. Simple, but it silently discards the other write, and clock skew can make an older write "win". Acceptable for data where losing an update is harmless, such as "last seen" time.
- **Version vectors plus application merge.** Track causality per replica, detect true concurrency, and hand both versions to the application to merge. The Dynamo paper describes this for shopping carts: merging two carts by union means a deleted item can reappear, which the authors judged better than losing an added item.
- **CRDTs** (conflict-free replicated data types). Data structures designed so that merges are commutative, associative and idempotent: counters, sets, registers, maps. Replicas converge without coordination. They work well for counters, presence and collaborative edits. They do not enforce invariants like "stock never goes below zero".
- **Avoid the conflict.** Route all writes for a record to its owner, or use consensus. This is the only option when an invariant spans the record, such as a balance or a seat booking.

```mermaid
flowchart TD
  Q1{"Can a lost update be tolerated?"} -->|Yes| LWW["Last writer wins"]
  Q1 -->|No| Q2{"Is there a cross-record invariant?"}
  Q2 -->|Yes| ONE["Single writer or consensus"]
  Q2 -->|No| Q3{"Does a merge-friendly type fit?"}
  Q3 -->|Yes| CRDT["CRDT"]
  Q3 -->|No| APP["Version vectors and app merge"]
```

Read the tree from the top. The first question filters out cheap cases; the second catches the dangerous ones. Only data that is neither cheap nor invariant-bound needs custom merge logic.

## Global routing and regional failover

### How users reach a region

- **DNS-based routing.** A DNS service answers with the address of the closest or healthiest region, using latency tables or geography. It is simple and cheap. Its weakness is caching: resolvers and clients may hold an answer until the TTL expires and sometimes longer, so a failover with a 60 s TTL takes at least a minute for most users and longer for some. The client-subnet extension (RFC 7871) helps the DNS server see roughly where the user is, rather than where their resolver is.
- **Anycast.** Many sites advertise the same IP address and the internet's routing sends each packet to a nearby one. Global load balancers and CDNs commonly use this. Failover happens at the network level and is fast, and the address never changes, so client caching does not matter.
- **Client-side routing.** Apps you control can hold a list of region endpoints and pick one by measured latency.

### Detecting failure and deciding to fail over

Automated failover needs a health signal that reflects what users see. A region whose load balancer answers health checks but whose database is read-only is not healthy. Good signals are synthetic transactions (a fake checkout every few seconds) and error rates at the edge.

Then decide who pulls the lever. Fully automatic failover is fast but can flap or cause split brain: two regions both believing they are the primary writer. Many teams automate traffic shifting but require a human, or a quorum of independent observers in other regions, to promote a database. Use **fencing**: when the new primary takes over, it gets a higher epoch number, and storage rejects writes from older epochs, so a zombie primary cannot write.

```mermaid
stateDiagram-v2
  [*] --> Normal
  Normal --> Suspect: health checks fail
  Suspect --> Normal: recovers within window
  Suspect --> Draining: failure confirmed
  Draining --> FailedOver: traffic moved and new primary fenced
  FailedOver --> Recovering: old region healthy
  Recovering --> Normal: data reconciled and traffic rebalanced
```

Note the `Recovering` step. Failing back is a second risky operation: the old region holds writes that never replicated, and they must be reconciled or discarded on purpose, not by accident.

### Test it

A failover you have not practised is a hypothesis. Shift traffic between regions on a schedule, run game days that remove a whole region, and keep a runbook a tired on-call engineer can follow.

## Worked example

A store has customers in North America (50%), Europe (30%) and Asia-Pacific (20%). Peak global load is 30,000 req/s, of which 3% are writes. Requirements: p95 latency under 300 ms for browsing, survive a region loss with RTO 15 minutes, RPO under 5 s for carts and zero for orders and stock.

**Step 1: choose regions.** Three regions, one per continent. Peak per region at normal routing: 15,000, 9,000 and 6,000 req/s.

**Step 2: size for failover.** If NA fails, assume two thirds of its 15,000 req/s go to EU and one third to APAC: EU takes 19,000 req/s, APAC 11,000. If EU fails, most of its 9,000 goes to NA, which then needs about 21,000. The routing split is illustrative; the method is to compute each region's worst single-failure load and size for that, not one flat headroom percentage.

**Step 3: classify data.**

- Catalogue and prices: reference data, async replication to all regions, 1-2 s staleness acceptable.
- Carts: user-owned, home region per user, async replica in one other region. RPO is the lag. If NA writes 15,000 × 3% = 450 writes/s and lag is 1 s, a sudden loss puts about 450 cart writes at risk. That meets "RPO under 5 s".
- Orders and stock: zero RPO, cross-record invariant (do not oversell). Use a consensus-replicated database with one replica in each region. Commit latency is the round trip to the nearest other region, assume 70-90 ms for NA to EU (illustrative). Order writes are under 1% of traffic, so paying about 90 ms on checkout fits inside 300 ms.

**Step 4: routing.** Anycast global load balancer to the nearest healthy region. The edge reads a home-region claim from the session token and forwards cart writes to the home region.

**Step 5: failure drill.** NA disappears. The edge marks NA unhealthy after three failed synthetic checkouts at 10 s intervals (30 s). Traffic shifts immediately because anycast does not depend on DNS caches. Carts homed in NA are promoted to their replica region with an epoch bump; up to about 1 s of cart writes may be missing. Orders continue because EU and APAC still form a two-of-three quorum. Total RTO is detection plus promotion, a few minutes, inside the 15 minute target.

```anim
{
  "type": "graph",
  "title": "Failure drill: North America disappears",
  "nodes": [
    { "id": "u", "label": "Users", "col": 0, "row": 2 },
    { "id": "lb", "label": "Anycast edge", "col": 1, "row": 2 },
    { "id": "na", "label": "NA region", "col": 3, "row": 0 },
    { "id": "eu", "label": "EU region", "col": 3, "row": 2 },
    { "id": "ap", "label": "APAC region", "col": 3, "row": 4 },
    { "id": "q", "label": "Orders quorum", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "u", "to": "lb" },
    { "from": "lb", "to": "na" },
    { "from": "lb", "to": "eu" },
    { "from": "lb", "to": "ap" },
    { "from": "na", "to": "q" },
    { "from": "eu", "to": "q" },
    { "from": "ap", "to": "q" }
  ],
  "frames": [
    { "active": ["u", "lb", "na", "eu", "ap"], "edges": [["u", "lb"], ["lb", "na"], ["lb", "eu"], ["lb", "ap"]], "status": { "na": "15,000 req/s", "eu": "9,000 req/s", "ap": "6,000 req/s" }, "caption": "Normal routing sends each continent to its own region." },
    { "active": ["lb", "na"], "edges": [["lb", "na"]], "status": { "na": "unhealthy" }, "caption": "Three failed synthetic checkouts at 10 s intervals mark NA unhealthy after 30 s." },
    { "active": ["u", "lb", "eu", "ap"], "edges": [["u", "lb"], ["lb", "eu"], ["lb", "ap"]], "muted": ["na"], "status": { "eu": "19,000 req/s", "ap": "11,000 req/s" }, "caption": "Anycast shifts traffic at once; EU and APAC absorb the NA load." },
    { "active": ["eu", "ap"], "muted": ["na"], "status": { "eu": "epoch +1", "ap": "epoch +1" }, "caption": "NA carts are promoted on their replicas with an epoch bump; about 1 s may be lost." },
    { "active": ["eu", "ap", "q"], "edges": [["eu", "q"], ["ap", "q"]], "muted": ["na"], "status": { "q": "2 of 3" }, "caption": "Orders continue because EU and APAC still form a two-of-three quorum." }
  ]
}
```

Notice that traffic, carts and orders each recover through a different mechanism, and only orders paid for synchronous coordination.

Synchronous coordination is spent only on the small fraction of traffic that needs it.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Single region, multi-zone | Simplest, cheapest, no cross-region consistency | No protection from regional events, far users see high latency | RTO of hours is acceptable or users are in one area |
| Active-passive | One writer, small code change, regional DR | Idle capacity, rare and risky failover, no latency gain | You need regional DR but not global latency |
| Active-active with home regions | Local latency, conflict-free per record, frequent failover practice | Routing logic, user migration, cross-region forwarding | Data is mostly owned by one user or tenant |
| Active-active multi-writer (async) | Local writes everywhere | Conflicts, data loss under LWW, complex merge logic | Data is merge-friendly (counters, sets) or loss-tolerant |
| Consensus across regions | Zero RPO, strong consistency | Every write pays cross-region latency, quorum loss halts writes | Invariants must hold globally (money, stock, unique names) |

Failure modes to plan for:

- **Split brain.** Both regions accept writes as primary after a network partition. Prevent it with fencing tokens and quorum-based promotion.
- **Cascading failover.** The surviving region lacks capacity and falls over too. Size each region for its worst single-failure load.
- **Replication lag spike.** A bulk job floods the replication stream, lag grows to minutes, and RPO is silently violated. Alert on lag and throttle bulk writes.
- **Hidden single-region dependency.** The app is in three regions, but authentication, DNS management or a secrets store lives in one. Inventory every dependency on the request path.
- **Failback data loss.** Unreplicated writes in the recovered region are overwritten. Reconcile explicitly before rebalancing.

## Common mistakes

- **Going multi-region before needing it:** it multiplies cost and operational load. Write down the RTO, RPO and latency targets first, and check whether multi-zone meets them.
- **One replication strategy for all data:** forcing consensus on everything makes every write slow, and async everywhere oversells stock. Classify data and choose per class.
- **Trusting DNS TTLs for fast failover:** some clients cache far longer than the TTL. Use anycast or client-side endpoint lists when failover must take seconds.
- **Using last-writer-wins for important data:** it discards writes without telling anyone. Use single-writer ownership or merge logic for anything users would miss.
- **Never exercising failover:** the path decays. Shift traffic between regions regularly and run full region-loss game days.
- **Forgetting cross-region data transfer cost:** replication traffic between regions is usually billed per GB. Estimate it in the cost model before choosing a chatty design.

## In an interview

Multi-region usually comes up as a follow-up: "Your design is in one region. What if the region fails?" or "Users in Asia complain about latency." A strong answer does not jump to "make it active-active". It asks for RTO, RPO and where users are, then classifies data into reference, user-owned and contended, picks a replication strategy for each, states the latency cost of any synchronous path, sizes regions for failover, and describes routing and the failover procedure including fencing.

Likely follow-ups:

- **"How do you stop two regions from both selling the last ticket?"** Do not accept those writes in two places. Route all writes for that inventory record to a single owner, or commit through a quorum spanning regions, and accept the extra latency on that path.
- **"What is your RPO with async replication?"** It equals the replication lag at the moment of failure. State the expected lag, how you monitor it, and what you alert on.
- **"Why not two regions?"** Two regions means each runs at no more than 50% at peak, and a two-node quorum cannot survive losing one node. Three regions lower the headroom cost and allow majority quorums.

## Practice

1. A chat app runs active-active in two regions with async replication and last-writer-wins on message edits. Users report that edits sometimes revert. Explain the likely cause and propose a fix.

> [!TIP]
> **Answer:** Two edits to the same message happen in different regions within the replication window, or clocks are skewed, and LWW keeps the one with the later timestamp while discarding the other. Fix it by giving each conversation a home region that accepts all edits (single writer), or by storing edits as an append-only log of operations with a deterministic order. Also check clock synchronisation, because skew makes LWW pick the wrong winner.

2. You run four regions at 70% peak utilisation each. Can you survive the loss of one region? What utilisation target would you set?

> [!TIP]
> **Answer:** No. Losing one region moves its 70% onto three survivors, adding about 23.3 percentage points each, so they reach about 93%, which is too close to saturation for comfort and fails if routing is uneven. The theoretical maximum is (4 − 1) / 4 = 75%, so a practical target is around 65% to leave margin for uneven redistribution.

3. A global quorum database has replicas in three regions with pairwise round-trip times of 70 ms, 140 ms and 180 ms. What is the minimum commit latency for a write from each region, assuming the leader is local?

> [!TIP]
> **Answer:** A majority is two of three, so the leader needs one acknowledgement. It waits for the nearest other replica. Regions A and B are 70 ms apart, so writes from A or B take at least 70 ms. Region C's nearest peer is 140 ms away, so its writes take at least 140 ms. If C writes a lot, consider placing the leader for C's data elsewhere or adding a closer replica.

## Recap

- Multi-region solves two problems: latency for distant users and survival of regional failure. Know which one you are solving.
- Set RTO and RPO first. Async replication makes RPO equal to lag; synchronous replication makes every write pay cross-region latency.
- Patterns form a ladder: backup and restore, pilot light, warm standby, active-passive, active-active.
- Classify data into reference, user-owned, contended and regulated, and choose a placement and replication strategy per class.
- Avoid conflicts with single-writer ownership; resolve the rest with CRDTs or application merge, and use LWW only for loss-tolerant data.
- Size each region for its worst single-failure load; with N regions, peak utilisation must stay under (N − 1) / N.
- Route with anycast, DNS or client lists, and fail over with fencing so only one primary can write.
- Practise failover regularly, and treat failback as its own risky operation.

## Further reading

- [AWS Whitepaper: Disaster Recovery of Workloads on AWS](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-workloads-on-aws.html): clear definitions of backup and restore, pilot light, warm standby and active-active, with RTO and RPO trade-offs.
- [AWS Whitepaper: AWS Multi-Region Fundamentals](https://docs.aws.amazon.com/whitepapers/latest/aws-multi-region-fundamentals/aws-multi-region-fundamentals.html): when multi-region is worth it, and the hidden single-region dependencies to look for.
- [Spanner: Google's Globally-Distributed Database](https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett): how one system uses Paxos across regions and synchronised clocks to offer strong consistency globally.
- [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): the classic case for accepting writes everywhere and merging conflicts with version vectors.
- [Conflict-free Replicated Data Types](https://inria.hal.science/inria-00609399): the paper that defines CRDTs and the properties that make coordination-free merging safe.
- [RFC 7871: Client Subnet in DNS Queries](https://www.rfc-editor.org/rfc/rfc7871): how DNS-based global routing learns roughly where the user is.
