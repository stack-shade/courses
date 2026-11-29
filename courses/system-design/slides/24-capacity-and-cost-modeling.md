---
theme: default
title: "Capacity and cost modeling"
info: "StackShade · System Design · Lesson 24"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/24-capacity-and-cost-modeling.md
---

# Capacity and cost modeling

From peak QPS to a monthly bill you can defend

<!-- Say: Lesson 23 gave us a brief for the expense-splitting app. Today we answer two questions from the product lead: how many servers for 2 million users, and what do receipt photos do to the bill. -->

---

# Two questions, one model

<v-clicks>

- "How many servers for 2 million users?" is **capacity**
- "What if we ship receipt photos?" is **cost**
- Small features can become the biggest invoice line
- The key output: which assumption hurts most if wrong

</v-clicks>

<!-- Say: Photos are stored forever and downloaded many times. That is why a feature that looks small on screen can dominate the bill. -->

---

# The restaurant picture

- Diners at the busiest hour: **peak QPS**
- Diners per cook before food goes cold: **per-instance throughput at SLO**
- Cooks never 100% busy: **target utilization**
- Spare cooks for sick days: **failure headroom**

<!-- Say: A capacity model is a chain of explicit, unit-checked formulas from demand to resources. A cost model multiplies those resources by prices. -->

---

# The modelling chain

```mermaid
flowchart TD
    D[Demand assumptions] --> Q[Peak QPS]
    Q --> C[Instances]
    C --> H[Failure headroom]
    D --> S[Provisioned storage]
    D --> E[Egress]
    H --> M[Cost table]
    S --> M
    E --> M
    M --> X[Sensitivity]
```

<!-- Say: Every cost line traces back to a demand assumption. That is what makes sensitivity analysis possible. -->

---

# Demand to peak QPS

- `600,000 DAU × 40 req/day = 24 M req/day`
- `24 M ÷ 86,400 s ≈ 278 req/s` average
- Peak factor 5×: **≈ 1,400 req/s**

Split reads, writes and uploads; a blended QPS hides the expensive part.

<!-- Say: Size for peak, never average. And keep traffic classes separate, because an upload costs far more than a balance read. -->

---

# QPS to instances

<v-clicks>

1. Load test: 300 req/s per instance at p99 < 300 ms
2. Target 60% utilization: 180 req/s effective
3. `ceil(1,400 ÷ 180) = 8` instances
4. Survive 1 of 3 zones: `8 × 3 ÷ 2 = 12`

</v-clicks>

<!-- Say: Only a load test is evidence for per-instance throughput. Then leave utilization headroom and plan for losing a whole zone. -->

---

# Why not 95% busy?

M/M/1 queue: time in system = `service time ÷ (1 − utilization)`

| Utilization | Multiplier |
|---|---|
| 50% | 2× |
| 60% | 2.5× |
| 90% | 10× |
| 95% | 20× |

<!-- Say: Latency is non-linear in utilization. The last ten percent of efficiency costs you the latency SLO and all your room for retries and failover. -->

---

# Little's Law for pools

`concurrency = arrival rate × time in system`

- `1,400 req/s × 0.08 s = 112` in flight
- DB held 20 ms each: `1,400 × 0.02 = 28` busy connections

<!-- Say: Little's Law tells you how big thread pools and connection pools need to be, and whether the database connection limit is your real bottleneck. -->

---

# Rows to provisioned storage

<v-clicks>

- 40 GB/month raw, +50% indexes = 60 GB/month
- 24 months: 1,440 GB per copy
- 70% disk fill: ≈ 2,060 GB per instance
- 3 copies: **6,180 GB**, plus 1,730 GB backups

</v-clicks>

<!-- Say: Indexes, replicas, backups and disk headroom turn 1.4 terabytes of data into nearly 8 terabytes of storage you pay for. -->

---

# Egress: the invisible line

- API: `720 M req × 5 KB = 3.6 TB/month`
- Photos: `10 M × (3 × 300 KB + 10 × 30 KB) = 12 TB/month`

Not on the diagram. Definitely on the bill.

<!-- Say: Egress is bytes leaving your network. Cross-zone and cross-region traffic can also be billed, which matters for chatty services. -->

---

# Monthly cost (hypothetical H$)

| Group | H$/month | Share |
|---|---|---|
| Compute | 2,336 | 30% |
| Databases | 3,298 | 43% |
| Photo storage + CDN | 1,400 | 18% |
| Queue, logs, LB, API egress | 648 | 9% |
| **Total** | **7,682** | |

≈ **H$0.0038 per MAU**

<!-- Say: These prices are made-up teaching units, not vendor quotes. The database is the largest line, and photos are almost a fifth of the bill for a feature that was deferred in the brief. -->

---

# Sensitivity analysis

| Assumption | Pessimistic | Change |
|---|---|---|
| No photo compression | 1,500 KB | **+61%** |
| Attach rate | 60% | +25% |
| Peak factor | 10× | +23% |
| DAU/MAU | 40% | +14% |
| Log bytes | 3 KB | +9% |

<!-- Say: Change one assumption at a time. The biggest lever is not the database or instance type, it is enforcing compression on upload. That becomes a requirement. -->

---

# Failure modes

- Modelling averages
- Trusting theoretical throughput
- Hidden multipliers: indexes, replicas, backups
- Invisible egress
- Never revisiting the model against real bills

<!-- Say: Each of these has burned real teams. The cure is peak sizing, load tests, explicit multipliers, egress rows and a monthly comparison with the invoice. -->

---

# Recap

- Demand, peak QPS per class, instances, storage, egress, cost
- Measured throughput × target utilization × zone factor
- Storage multipliers can exceed 5×
- Report cost per user and a sensitivity table
- Label prices as hypothetical or cite with a date

<!-- Say: The total is the least interesting output. The sensitivity table tells you what to measure next. -->

---

# Next: Comparing architectures

Turn cost, capacity and risk into weighted criteria for choosing a design.

[Lesson 25 →](../lessons/25-comparing-architectures.md)

<!-- Say: Before next time, rebuild the cost table in a spreadsheet with every assumption in its own cell, and try the seven-year retention scenario from the lesson. -->
