---
title: "Multi-Region Architecture"
slug: 22-multi-region-architecture
order: 22
stage: C
module: distributed-systems
summary: "Decide when multi-region is worth it, estimate cross-region latency from physics, choose active-passive or active-active with a fitting replication topology, and plan failover, failback, data residency, routing and cost."
level: advanced
estimatedMinutes: 65
status: draft
prerequisites: [16-consistency-models, 17-consensus-and-coordination, 21-resilience-and-disaster-recovery]
objectives:
  - "Explain the reasons for going multi-region and when a single region with multiple zones is enough"
  - "Calculate the minimum cross-region round-trip time from distance and the speed of light in fibre"
  - "Compare active-passive and active-active designs and their replication topologies"
  - "Design a failover and failback procedure that avoids split-brain and data loss surprises"
  - "Estimate the cost of cross-region replication and plan for data residency"
tags: [multi-region, latency, replication, failover, active-active, data-residency, global-routing, cost]
related:
  - ../projects/advanced-multi-region-chat/README.md
  - ../case-studies/06-chat-and-presence.md
  - ../case-studies/16-multi-tenant-saas.md
  - ../case-studies/12-payments-and-ledger.md
  - ../labs/09-quorum-simulation.md
slides: ../slides/22-multi-region-architecture.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A team-chat product runs in one cloud region in Virginia. It has three availability zones, good SLOs and happy customers in North America. Then three things happen in one quarter. A large customer in Germany signs a contract that requires their messages to be stored in the EU. Users in India complain that sending a message "feels laggy": every send is a round trip of about 200 ms to Virginia before the tick appears. And the cloud provider has a region-wide control-plane incident that makes new connections fail for four hours; the product's 99.95% SLO budget for the quarter is gone in an afternoon.

Each is a reason to run in more than one region, and each pushes the design differently: residency pins data to a place, latency wants data near every user, availability wants an independent copy. The skill is meeting the reasons you actually have without paying for the ones you do not, because multi-region is among the most expensive decisions in system design.

## Mental model

Think of a company with offices on several continents. Each customer's file lives in a home office and is mailed elsewhere only when needed; the price list is copied everywhere overnight; a few decisions must be agreed by all offices and are slow because letters cross oceans. If one office floods, another takes over its customers, but only with the files it has received so far.

Precisely: a **multi-region architecture** runs a system in two or more geographically separate cloud regions or data centres, each an independent failure domain with its own power, network and (ideally) control plane. Its design is defined by three choices: **which regions serve traffic** (active-passive or active-active), **how data moves between regions** (the replication topology and its synchronous or asynchronous nature), and **how traffic is routed** to regions, including during failure.

## How it works

### Why go multi-region, and why not

Valid reasons:

- **Availability beyond a single region.** Multiple zones in one region survive a data-centre failure, but not a region-wide outage, a regional control-plane bug, or a natural disaster that covers a metro area.
- **Latency for a global user base.** Physics, not engineering, sets a floor on cross-ocean round trips.
- **Data residency and sovereignty.** Laws or contracts may require some data to stay in a jurisdiction.
- **Scale and blast radius.** Splitting users across regions limits how many are affected by any one failure.

Reasons it may not be worth it: most outages come from bad deploys and configuration changes, which multi-region does not prevent if you deploy everywhere at once; multi-AZ already covers most infrastructure failures; and cost and complexity typically double or more. Many products do well with one multi-zone region, a CDN and a tested DR plan from the previous lesson.

### Latency: speed-of-light math

Light in optical fibre travels at about two thirds of its speed in vacuum, about 200,000 km/s, or **200 km per millisecond**. The minimum round-trip time is therefore:

`RTT_min = 2 × distance ÷ 200 km/ms`

Real paths are longer than great-circle distance (cables follow coastlines and routes) and add switching and queuing delay, so measured RTT is typically 1.3-2× the minimum.

| Route | Great-circle distance | Minimum RTT | Typical measured RTT |
|---|---|---|---|
| Virginia to Ohio | about 500 km | 5 ms | 10-15 ms |
| New York to London | about 5,570 km | 56 ms | 70-80 ms |
| Frankfurt to Mumbai | about 6,560 km | 66 ms | 110-130 ms |
| Virginia to Mumbai | about 13,000 km | 130 ms | 180-220 ms |
| California to Sydney | about 12,000 km | 120 ms | 140-160 ms |

These numbers set the cost of any operation that must wait for another region: a synchronous replication write, a cross-region consensus commit, or a lock. No amount of hardware can make New York to London faster than about 56 ms round trip.

### Active-passive

One region (primary) serves all writes, and often all reads; another (secondary) holds replicated data and minimal or warm capacity. This is the warm standby or pilot light pattern applied to regions. Replication is usually **asynchronous**, so the secondary lags by some seconds and failover can lose that window (RPO greater than zero). Simple to reason about: a single writer means no write conflicts.

### Active-active

Two or more regions serve production traffic at the same time. There are three main shapes, from simplest to hardest:

1. **Read-local, write-global:** every region serves reads from a local replica; all writes go to one primary region. Writes from far regions pay the cross-region RTT. Good for read-heavy products.
2. **Partitioned (home-region) active-active:** each user, tenant or entity has a **home region** that owns its writes. Regions are active for their own partitions. A German tenant's data lives and is written in Frankfurt; an Indian user's in Mumbai. Cross-region interactions (a US user messaging an EU channel) are routed to the owner's region. This avoids write conflicts and fits data residency naturally.
3. **Multi-writer active-active:** any region accepts writes to any data. Requires either synchronous cross-region consensus (paying the RTT per write) or asynchronous replication with conflict resolution (last-writer-wins, version vectors, CRDTs from lesson 16).

```mermaid
flowchart TB
  subgraph US["us-east (home of US tenants)"]
    USA[App] --> USDB[("Primary: US partitions")]
    USDB -.->|async replica| USR[("Replica: EU partitions")]
  end
  subgraph EU["eu-central (home of EU tenants)"]
    EUA[App] --> EUDB[("Primary: EU partitions")]
    EUDB -.->|async replica| EUR[("Replica: US partitions")]
  end
  USDB -.->|async| EUR
  EUDB -.->|async| USR
  GR[Global router: tenant to home region] --> USA
  GR --> EUA
```

Notice that each region is primary for its own partitions and only a replica for the other's, so there is exactly one writer per partition and no write conflicts in normal operation.

### Replication topologies

- **Single leader, cross-region followers:** one writer; followers in other regions for local reads and failover. Asynchronous to avoid paying RTT on every write.
- **Leader per partition (home region):** as in the diagram. Each partition behaves like single leader.
- **Multi-leader:** each region has a leader for all data; leaders replicate to each other asynchronously, in a ring, star or all-to-all topology. All-to-all is most robust; ring and star have single points where a broken link stalls replication. Conflicts must be resolved.
- **Consensus across regions:** a Raft or Paxos group with members in 3 or 5 regions (Spanner, CockroachDB, multi-region etcd). Strong consistency, survives a region loss, but every write waits for a quorum RTT. With replicas in Virginia, Ohio and Oregon, the quorum RTT is set by the nearer two, about 10-15 ms, which is acceptable; with Virginia, London and Mumbai, it is 70-80 ms or more.

### Failover and failback

**Failover** moves traffic and write ownership from a failed region to a healthy one. Steps:

1. **Detect:** health checks from several outside vantage points (for example 3 consecutive failures at 10 s intervals means about 30 s).
2. **Decide:** automatic for clear-cut failures; many teams keep a human decision for region-level failover, because a false failover is itself an outage and may lose data.
3. **Fence the old primary:** make it unable to accept writes, by revoking credentials, flipping a write-enable flag held in a coordination store, or using fencing tokens. This prevents split-brain when the "dead" region comes back.
4. **Promote** the replica in the target region and accept the RPO: any writes not yet replicated are, for now, lost or stranded.
5. **Shift traffic:** DNS change (bounded by TTL and client caching), anycast or global load balancer reconfiguration.

**Failback** returns to the original layout once the failed region is healthy. It is often harder than failover: the old region must be resynchronised from the new primary, stranded writes from the failure window must be found and reconciled (compare the old primary's log beyond the last replicated position with the new state), and the switch back should be a planned, low-traffic maintenance event. Practise both directions in game days.

### Conflict handling

Conflicts appear in multi-writer designs and in failover, when the old primary accepted writes that never replicated. Options: avoid them (home regions), resolve them automatically (LWW for presence and "last seen"; CRDTs for counters, sets and collaborative documents), or surface them to a human or application merge (sibling versions). For money and inventory, avoid conflicts by design: route those writes to a single owner region or to a cross-region consensus store.

### Data residency

Some regulations and customer contracts require certain personal data to be stored, or processed, within a jurisdiction, and many laws (such as the EU's GDPR) restrict transfers of personal data outside a region unless safeguards apply. Design for it explicitly: tag each record with a residency region, pin the tenant's home region at signup, keep regulated data out of global replicas, caches, logs, backups and analytics pipelines that leave the region, and keep only non-personal metadata (for example a tenant-to-region map) global. Residency is a strong reason for the partitioned home-region model. Get legal review for the actual requirements; this lesson is not legal advice.

### Global routing

- **GeoDNS / latency-based DNS** answers with the nearest healthy region. Simple, but failover is limited by DNS TTLs and resolvers that ignore them.
- **Anycast** advertises the same IP address from many locations, so the network routes each client to the nearest one. Used by CDNs and global load balancers; failover is a routing change, often seconds.
- **Global load balancers and edge proxies** terminate connections near the user and forward to the right region over the provider's backbone, which can also apply home-region routing using a tenant or user ID in a token or cookie.

### Cost

Multi-region costs show up in four places: duplicate capacity (a warm standby at 30-50% of primary; active-active at N times, with each region sized to absorb a failed peer's traffic), **cross-region data transfer** (major clouds typically charge on the order of $0.02 per GB between regions; check current pricing), duplicated managed services and licences, and engineering and operational complexity, which is often the largest cost.

## Worked example

The chat product has 30 million monthly users: 45% Americas, 35% Europe, 20% Asia. Peak load is 20,000 messages per second, average message with metadata 1 KB. SLO 99.95%. EU tenants require EU residency.

**Topology choice.** Home-region active-active in three regions: us-east, eu-central, ap-south. Each tenant has a home region; channel messages are written in the channel's home region.

**Latency for an Indian user in an India-homed workspace.** Client to ap-south: about 20-30 ms RTT. Write to the regional primary with synchronous replication to a second zone: about 2-3 ms. Total send latency about 35 ms, versus about 200 ms when everything lived in Virginia.

**Cross-region channel.** An Indian user posts in a US-homed channel: the edge forwards to us-east, adding about 200 ms RTT. Acceptable because it is the minority case; the client shows the message optimistically while it is confirmed.

**Replication for DR.** Each region asynchronously replicates its partitions to one other region (us-east to eu-central only for non-EU data; eu-central to a second EU region for EU tenants, to keep residency). Replication traffic at peak: `20,000 msg/s × 1 KB = 20 MB/s`. Average over the day is about 40% of peak, so `20 MB/s × 0.4 × 86,400 s ≈ 691 GB/day`, about 20.7 TB per month. At $0.02/GB: about `20,700 × $0.02 ≈ $415` per month. Small compared with compute. Fan-out of messages to clients in other regions (read traffic) is larger: if 10% of deliveries cross regions with 5 recipients each, that adds about `0.1 × 5 × 20.7 TB ≈ 10.4 TB` per month, about $207.

**Capacity for failure.** To survive losing one region, the remaining two must absorb its load. If us-east (45% of traffic) fails and its tenants fail over to eu-central (only non-EU tenants are allowed there), eu-central must carry 35% + 45% = 80% of peak. So each region is provisioned not at its share but at enough headroom to take over a neighbour: total provisioned capacity is roughly 1.7-2× a single-region design.

**Failover RPO and RTO.** Asynchronous replication lag p99 is 1.5 s. RPO ≈ 1.5 s of messages (at 45% of 20,000 msg/s ≈ 9,000 msg/s, about 13,500 messages potentially stranded at peak). RTO: detection 30 s + decision 2-5 min (human-approved) + fence and promote 1 min + traffic shift 1-2 min through anycast and the global load balancer: about 5-9 min. Each failover uses about 9 minutes of a quarterly 99.95% budget of about 65.7 minutes (`131,400 min × 0.0005`).

**Presence data** is not replicated; clients rebuild it on reconnect within a minute.

## Trade-offs and failure modes

| Design | Latency | RPO on region loss | Conflicts | Complexity and cost |
|---|---|---|---|---|
| Single region, multi-AZ | Far users pay full RTT | Backup interval or pilot light lag | None | Lowest |
| Active-passive (async) | Far users pay RTT | Replication lag (seconds) | Only after failover | Moderate |
| Read-local, write-global | Fast reads, slow far writes | Replication lag | None | Moderate |
| Home-region active-active | Fast for home users | Replication lag per partition | Rare, cross-partition only | High |
| Multi-writer async | Fast everywhere | Lag; conflicts possible | Frequent; needs resolution | Very high |
| Cross-region consensus | Every write pays quorum RTT | Zero for committed writes | None | High; latency-bound |

Failure modes: **correlated deploys** (a bad config pushed to all regions at once defeats the redundancy; deploy region by region with bake time); **hidden global dependencies** (a single global auth service, DNS provider or control plane in one region); **failover capacity shortfall** (the surviving region cannot scale fast enough because everyone else in the cloud is failing over too; pre-provision or reserve); **split-brain** when a partitioned region keeps accepting writes because it was not fenced; and **residency leaks** through logs, backups and analytics that copy data out of region.

## Common mistakes

- Going multi-region for availability while deploying to every region simultaneously.
- Synchronous cross-region replication on the user write path without doing the RTT math.
- Failover runbooks that have never been executed, or that depend on services in the failed region.
- Sizing each region for its own share only, so a failover overloads the survivor.
- Ignoring failback, then discovering stranded writes weeks later.
- Treating residency as only the primary database, while logs and backups leave the region.
- Long DNS TTLs on records you plan to fail over.

## Try it

Build the advanced project, [multi-region chat](../projects/advanced-multi-region-chat/README.md). Before writing code, produce a one-page design: home-region rules, the replication topology, a latency table for 5 user and channel location pairs using the RTT formula, a failover runbook with a fencing step, and a monthly cost estimate for cross-region traffic.

Quick exercise: compute the minimum RTT from your city to the three nearest cloud regions using map distances, then measure real RTT with `ping` and compare the ratio.

## Knowledge check

1. São Paulo to Frankfurt is about 9,800 km. What is the minimum RTT in fibre, and what would you expect in practice?

<details><summary>Answer</summary>

`2 × 9,800 ÷ 200 = 98 ms` minimum. Real paths are longer and add equipment delay, so expect roughly 130-200 ms.

</details>

2. Why does the home-region model fit data residency well?

<details><summary>Answer</summary>

Each tenant's data has one owning region where it is written and stored, so regulated data can be pinned to a jurisdiction by choosing the home region, and replicas can be restricted to regions in the same jurisdiction. Only non-personal routing metadata needs to be global.

</details>

3. During a region failover, why must you fence the old primary?

<details><summary>Answer</summary>

If the failed region recovers or was only partitioned, it might keep accepting writes while the new primary also accepts writes: split-brain with conflicting, divergent data. Fencing (revoking write permission or using tokens) guarantees only one writer.

</details>

4. Why is failback often harder than failover?

<details><summary>Answer</summary>

The old region must be resynchronised from the new primary, writes it accepted but never replicated before the failure must be found and reconciled, and the switch back must be planned to avoid a second outage. Failover can be rushed; failback must be careful.

</details>

5. A store uses consensus with replicas in Virginia, London and Mumbai. Estimate commit latency for a write led from Virginia.

<details><summary>Answer</summary>

The leader needs one other replica (majority of 3). The nearest is London at about 70-80 ms RTT, so commits take at least 70-80 ms plus disk and processing time. Moving the third replica to Ohio would cut it to about 10-15 ms but weaken region diversity.

</details>

6. Name two ways a multi-region design can still suffer a global outage.

<details><summary>Answer</summary>

A bad deploy or configuration pushed to all regions at once, and a hidden global dependency such as one authentication service, DNS provider or control plane located in a single region. Insufficient capacity in surviving regions is a third.

</details>

## Summary

- Go multi-region for a reason you can name: region-level availability, latency, residency or blast radius.
- Physics sets cross-region latency: `RTT_min = 2 × distance ÷ 200 km/ms`, and reality is 1.3-2× slower.
- Active-passive is simplest; home-region active-active gives local latency and residency without conflicts; multi-writer needs conflict resolution or consensus.
- Failover needs detection, a decision, fencing, promotion and traffic shift; failback needs reconciliation.
- Route with GeoDNS, anycast or global load balancers; keep TTLs short for failover records.
- Budget for duplicate capacity sized for failover, cross-region transfer and operational complexity.

## Further reading

- [AWS whitepaper: Disaster Recovery of Workloads on AWS](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html) — multi-site active-active and its relation to other DR strategies.
- [Corbett et al., Spanner: Google's Globally-Distributed Database (OSDI 2012)](https://research.google/pubs/spanner-googles-globally-distributed-database-2/) — cross-region consensus and TrueTime.
- [DeCandia et al., Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — multi-writer replication with conflict resolution.
- [AWS Builders' Library: Static stability using Availability Zones](https://aws.amazon.com/builders-library/static-stability-using-availability-zones/) — the static stability principle that also applies to regions.
- [Designing Data-Intensive Applications, chapter 5 (Kleppmann)](https://dataintensive.net/) — multi-leader replication topologies and conflict handling.
- [Jepsen: Consistency models](https://jepsen.io/consistency) — what each cross-region replication choice actually guarantees.

## Next

This completes Stage C. Test yourself with [Checkpoint 03](../assessments/checkpoint-03.md), build the [advanced multi-region chat project](../projects/advanced-multi-region-chat/README.md), then begin Stage D with [Scoping open-ended problems](../lessons/23-scoping-open-ended-problems.md).
