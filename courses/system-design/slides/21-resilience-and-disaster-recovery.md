---
theme: default
title: "Resilience and Disaster Recovery"
info: "StackShade · System Design · Lesson 21"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/21-resilience-and-disaster-recovery.md
---

# Resilience and Disaster Recovery

Lesson 21 · Stage C · Distributed systems and resilience

<!-- Say: Two kinds of bad day: overload you must survive, and disasters you must recover from. Today covers both. -->

---

# Accept everything, serve nothing

<v-clicks>

- Normal: 8,000 rps. Breaking news: 30,000 rps
- Latency 80 ms to 12 s, clients retry
- Servers work on requests whose callers left
- Goodput falls to almost zero

</v-clicks>

<!-- Say: Rejecting seventy percent quickly would have served eight thousand real readers per second. Accepting everything served almost none. -->

---

# And the dropped table

<v-clicks>

- Migration runs against production: `subscriptions` gone
- Nightly backups, never restored
- Restore took **9 h**; newest backup **20 h** old

</v-clicks>

<!-- Say: The backup existed, but nobody knew how long a restore took or how much data it would lose. RPO and RTO were never measured. -->

---

# Bulkheads

Isolate pools, tenants or cells so one failure floods one compartment.

<v-click>

Little's law: `concurrency = rate × latency`

400 rps × 50 ms = **20** in flight; pool of 40 for 2x headroom.

</v-click>

<!-- Say: Separate pools per dependency, separate fleets per tier, or full cells per customer slice. A slow dependency then fills only its own pool. -->

---

# Backpressure and shedding

<v-clicks>

- **Bound every queue**
- Signal producers: `429`/`503` + `Retry-After`, flow control
- Shed **early**, before expensive work
- Shed on overload signals: in-flight, queue wait, latency
- **Prioritise**: keep checkout, drop prefetch

</v-clicks>

<!-- Say: Also drop requests that already waited past their deadline. Any answer to them is wasted. -->

---

# Overload path

```mermaid
flowchart LR
  C[Clients] --> LB[Token bucket]
  LB --> AD{Over limit?}
  AD -->|low priority| SH[503]
  AD -->|ok| APP[App]
  APP --> P1[Payments pool]
  APP --> P2[Recs pool]
  P2 -.-> DG[Hide widget]
```

<!-- Say: Rejection happens before work is spent. Recommendations can fill only its own pool, and when it does, the page degrades instead of failing. -->

---

# Graceful degradation

- Cached prices with a staleness note
- Hide recommendations
- Lower video bitrate
- Accept orders, confirm asynchronously

Decide in advance. Flag it. Test it.

<!-- Say: A degraded mode that has never run is a hope, not a plan. -->

---

# Chaos experiments

<v-clicks>

1. Steady state: an SLI
2. Hypothesis: "lose one cache node, SLI holds"
3. Inject a realistic fault
4. Small blast radius, clear abort condition
5. Learn, fix, automate

</v-clicks>

<!-- Say: Chaos engineering is science, not vandalism. Start in staging, then production with a small blast radius while people are watching. -->

---

# Backups: 3-2-1 (+1)

- **3** copies, **2** media, **1** off-site
- Plus **1** immutable copy in a separate account
- Replication is **not** a backup
- PITR: base backup + archived WAL

<!-- Say: Replication faithfully copies your mistakes in milliseconds. Point-in-time recovery lets you restore to the second before the bad migration. -->

---

# Restore testing

Restore regularly into an isolated environment.

<v-clicks>

- Check integrity: counts, checksums, app queries
- **Measure the time** taken
- That number is your real RTO

</v-clicks>

<!-- Say: The only proof a backup works is a restore. Automate it monthly at least. -->

---

# RPO and RTO

- **RPO:** how much data you may lose, in time
- **RTO:** how long until you serve again

Set them with the business, per data type.

<!-- Say: Messages, presence and accounts can each have different targets. Presence may tolerate total loss; accounts may not. -->

---

# DR strategies

| Strategy | RPO | RTO | Cost |
|---|---|---|---|
| Backup and restore | hours | hours to a day | $ |
| Pilot light | minutes | tens of min | $$ |
| Warm standby | seconds | minutes | $$$ |
| Active-active | near 0 | near 0 | $$$$ |

<!-- Say: Each step buys lower RPO and RTO by keeping more of the stack running in the recovery site all the time. -->

---

# Worked example: 2 TB database

<v-clicks>

- WAL archiving: RPO **1-2 min**
- Download 2 TB at 500 MB/s: **67 min**
- WAL replay: **33 min**; checks and switch: **15 min**
- Total **115 min** vs RTO 120: too tight, back up twice daily
- Pilot light: RTO about **16 min**, but cannot undo a `DROP`

</v-clicks>

<!-- Say: You need both: a replica for region loss, and point-in-time recovery for corruption. Restore-test both. -->

---

# Recap

- Bulkheads sized with Little's law
- Bounded queues, backpressure, early prioritised shedding
- Degraded modes planned and tested
- Chaos as hypothesis-driven experiments
- 3-2-1 plus immutable; PITR; tested restores
- DR strategy chosen from RPO and RTO

<!-- Say: Resilience is decided before the bad day, not during it. -->

---

# Next

**Lesson 22: Multi-region architecture**

Practise now: Lab 11, Failure-injection drill

<!-- Say: Next we take active-active seriously: physics, replication topologies, failover and the cost of running in several regions. -->
