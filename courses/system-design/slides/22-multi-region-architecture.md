---
theme: default
title: "Multi-Region Architecture"
info: "StackShade · System Design · Lesson 22"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/22-multi-region-architecture.md
---

# Multi-Region Architecture

Lesson 22 · Stage C · Distributed systems and resilience

<!-- Say: Multi-region is one of the most expensive decisions in system design. Today we learn when it is worth it and how to do it without fooling ourselves. -->

---

# Three pressures in one quarter

<v-clicks>

- German customer: messages must stay in the EU
- Indian users: every send is **about 200 ms** to Virginia
- Region-wide incident: 4 hours, quarterly budget gone

</v-clicks>

<!-- Say: Residency wants data pinned. Latency wants data close. Availability wants an independent copy. Each pushes the design differently. -->

---

# Name your reason

- Region-level availability
- Latency for global users
- Data residency
- Blast radius

<v-click>

Not a reason: bad deploys. Multi-region does not stop those if you deploy everywhere at once.

</v-click>

<!-- Say: Many products are fine with one region, several zones, a CDN and a tested DR plan. -->

---

# Physics sets the floor

`RTT_min = 2 × distance ÷ 200 km/ms`

| Route | Min RTT | Typical |
|---|---|---|
| NY to London | 56 ms | 70-80 ms |
| Frankfurt to Mumbai | 66 ms | 110-130 ms |
| Virginia to Mumbai | 130 ms | 180-220 ms |

<!-- Say: Light in fibre goes about 200 kilometres per millisecond. Real cables are longer than great circles, so expect 1.3 to 2 times the minimum. -->

---

# Active-passive

<v-clicks>

- One primary region takes writes
- Secondary holds async replica, warm or pilot-light capacity
- No write conflicts
- RPO = replication lag on failover

</v-clicks>

<!-- Say: This is warm standby or pilot light at region scale. Simple to reason about because there is a single writer. -->

---

# Active-active: three shapes

<v-clicks>

1. **Read-local, write-global:** far writes pay RTT
2. **Home region per tenant:** one writer per partition
3. **Multi-writer:** consensus or conflict resolution

</v-clicks>

<!-- Say: These go from simplest to hardest. The home-region model is the sweet spot for many SaaS and chat products. -->

---

# Home-region active-active

```mermaid
flowchart LR
  GR[Global router] --> US[us-east]
  GR --> EU[eu-central]
  US --> USDB[("US partitions: primary")]
  EU --> EUDB[("EU partitions: primary")]
  USDB -.->|async| EU
  EUDB -.->|async| US
```

<!-- Say: Each region is primary only for its own tenants. One writer per partition means no conflicts in normal operation, and residency falls out naturally. -->

---

# Replication topologies

- Single leader, cross-region followers
- Leader per partition (home region)
- Multi-leader: ring, star or all-to-all
- Consensus across 3-5 regions: every write pays quorum RTT

<!-- Say: Virginia, Ohio, Oregon gives a quorum RTT of 10 to 15 ms. Virginia, London, Mumbai gives 70 to 80 or more. Do the math before you choose. -->

---

# Failover

<v-clicks>

1. Detect: outside health checks, about 30 s
2. Decide: often a human for regions
3. **Fence** the old primary
4. Promote; accept the RPO
5. Shift traffic: DNS TTL, anycast, global LB

</v-clicks>

<!-- Say: Fencing is the step people skip, and skipping it causes split-brain when the failed region comes back. -->

---

# Failback is harder

- Resync the old region from the new primary
- Find and reconcile stranded writes
- Plan the switch back for low traffic
- Rehearse both directions

<!-- Say: Failover can be rushed. Failback must be careful, or you lose data a second time. -->

---

# Conflicts and residency

<v-clicks>

- Avoid conflicts with home regions
- LWW for presence; CRDTs for counters and documents
- Money and inventory: single owner or consensus
- Residency: pin tenant region, keep data out of global logs, caches, backups

</v-clicks>

<!-- Say: Residency leaks usually happen in the side channels, not the main database. Get legal review for the real requirements. -->

---

# Routing and cost

- GeoDNS: simple, bounded by TTLs
- Anycast and global load balancers: fast failover
- Cost: capacity sized for failover, cross-region transfer (about $0.02/GB typical), duplicated services, complexity

<!-- Say: The largest cost is usually people and complexity, not bandwidth. -->

---

# Worked example: global chat

<v-clicks>

- 3 home regions; Indian send latency **200 ms to about 35 ms**
- Replication: 20 MB/s peak, **about 20.7 TB/month, about $415**
- Losing us-east: eu-central carries **80%** of peak
- RPO about 1.5 s; RTO about **5-9 min**

</v-clicks>

<!-- Say: Each region must be sized to absorb a neighbour. Presence is not replicated at all; clients rebuild it on reconnect. -->

---

# Recap

- Go multi-region for a reason you can name
- `RTT_min = 2 × d ÷ 200 km/ms`
- Home-region active-active: local latency, residency, no conflicts
- Failover needs fencing; failback needs reconciliation
- Size for failover; deploy region by region

<!-- Say: That closes Stage C. You can now reason about failure, consistency, coordination, reliability and geography together. -->

---

# Next

**Checkpoint 03**, then **Lesson 23: Scoping open-ended problems**

Project: Advanced multi-region chat

<!-- Say: Take the checkpoint to test Stage C, build the multi-region chat project, then start Stage D where we put everything together in full architectures. -->
