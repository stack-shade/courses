---
title: "Capacity and cost modeling"
slug: 24-capacity-and-cost-modeling
order: 24
stage: D
module: architecture-mastery
summary: "Size a system end to end, from peak QPS to instances, storage and egress, then build a monthly cost model and a sensitivity analysis that shows which assumptions matter."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 23-scoping-open-ended-problems]
objectives:
  - "Calculate instance counts from peak QPS, measured per-instance throughput, target utilization and failure headroom."
  - "Calculate provisioned storage including indexes, replication, backups and disk headroom."
  - "Design a spreadsheet-style monthly cost model split into compute, storage, egress and managed services."
  - "Diagnose which assumptions dominate cost using a one-at-a-time sensitivity analysis."
  - "Explain why capacity models must be validated with load tests and revisited as usage changes."
tags: [capacity-estimation, cost, finops, scaling, architecture]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../labs/01-capacity-estimation.md
  - ../case-studies/08-video-streaming.md
  - ../case-studies/14-metrics-and-log-ingestion.md
slides: ../slides/24-capacity-and-cost-modeling.md
video: null
lastReviewed: 2026-11-29
---

# Capacity and cost modeling

## Why this matters

The brief for Tabby, the expense-splitting app from lesson 23, is approved. Then the product lead asks two questions in the same message: "How many servers do we need for 2 million users?" and "What happens to the bill if we ship receipt photos?"

The first question is capacity. The second is cost, and it is the one that sinks projects. A feature that looks small on a screen (attach a photo) can quietly become the largest line on the invoice, because photos are stored forever and downloaded many times.

In lesson 3 you learned back-of-the-envelope estimation: users to QPS, storage per year, bandwidth. This lesson closes the loop. You will go from QPS to a number of machines you can justify, from rows to provisioned terabytes, and from all of that to a monthly cost table with a per-user figure. Then you will stress the model with a sensitivity analysis, because the most important output of a cost model is not the total. It is knowing which assumption, if wrong, would hurt most.

## Mental model

Think of a capacity model as a restaurant plan. You know how many diners arrive at the busiest hour (peak QPS). You know how many diners one cook can serve per hour without food going cold (per-instance throughput at your latency target). You do not schedule cooks to be 100% busy, because one slow order backs up the whole kitchen (target utilization). You also schedule spares in case a cook calls in sick (failure headroom). The grocery bill (cost) follows from all those choices, plus rent for the fridge (storage) and the delivery drivers (egress).

Precisely: **a capacity model is a chain of explicit, unit-checked formulas from demand assumptions to provisioned resources, and a cost model multiplies those resources by unit prices.** Every link in the chain is an assumption you can name, measure and change.

## How it works

```mermaid
flowchart TD
    D["Demand assumptions<br/>MAU, DAU, actions/user, peak factor"] --> Q["Peak QPS<br/>per endpoint class"]
    Q --> C["Compute<br/>QPS ÷ (per-instance max × utilization)"]
    C --> H["Failure headroom<br/>zone loss, deploy surge"]
    D --> S["Raw data per month<br/>rows, objects"]
    S --> P["Provisioned storage<br/>+ index + replicas + backups + disk headroom"]
    D --> E["Egress<br/>responses, media views"]
    H --> M["Cost model<br/>resource × unit price"]
    P --> M
    E --> M
    M --> X["Sensitivity analysis<br/>which assumption dominates?"]
```

Notice that every cost line traces back to a demand assumption, which is exactly why a sensitivity analysis can tell you which assumption to measure first.

### From demand to peak QPS

Start from the brief: daily active users (DAU), actions per user per day and a peak-to-average ratio. Split traffic into classes with different costs, such as cheap reads, expensive writes and media uploads, because one blended QPS hides the expensive part.

`average QPS = DAU × requests per user per day ÷ 86,400 s`

`peak QPS = average QPS × peak factor`

Peak factors of 2-10× are common for consumer apps; measure yours from existing traffic when you can.

### From QPS to instances

You need three numbers:

1. **Per-instance maximum throughput at your latency SLO,** measured by a load test that raises load until p99 crosses the target. If a request costs 12 ms of CPU and an instance has 4 vCPUs, the ceiling is `4 ÷ 0.012 s ≈ 333 req/s`; real systems land below that because of garbage collection, locks and I/O.
2. **Target utilization.** Queueing theory says latency rises sharply as utilization approaches 100%. For a simple M/M/1 queue the mean time in system is `service time ÷ (1 − utilization)`, so at 90% busy it is 10× the service time, and at 60% it is 2.5×. Many teams target 50-70% for latency-sensitive services.
3. **Failure headroom.** If you run across 3 availability zones and must survive losing one, the remaining 2 zones must carry the full peak. Multiply by `zones ÷ (zones − 1)`, so 1.5× for 3 zones. Add surge capacity for rolling deploys if instances are taken out of service during a deploy.

`instances = ceil(peak QPS ÷ (max per instance × target utilization)) × zone factor`, rounded up to a multiple of the zone count.

### Concurrency and connection pools

Little's Law links throughput and latency to work in flight: `concurrency = arrival rate × time in system`. At 1,400 req/s and 80 ms mean latency, about `1,400 × 0.08 = 112` requests are in flight. If each holds a database connection for 20 ms of that, you need about `1,400 × 0.02 = 28` busy connections at peak. This is how you size connection pools and check that the database's connection limit is not your real bottleneck.

### From rows to provisioned storage

Raw data size is only the start. Provisioned storage stacks several multipliers:

- **Indexes:** secondary indexes in relational databases commonly add 30-100% to table size.
- **Replication:** a primary with two replicas stores everything 3 times.
- **Backups:** snapshots and logs in cheaper storage, often 1-2× the dataset depending on retention.
- **Disk headroom:** keep disks below about 70-80% full so compaction, vacuum and sudden growth do not fill them.
- **Growth runway:** provision for the size you will reach before you can next resize safely.

Object storage services usually replicate internally, so you pay for 1× logical bytes, but you still pay for every copy you make yourself (thumbnails, transcodes, cross-region copies).

### Egress

Egress is bytes leaving your network: API responses, media downloads, cross-region replication. It is often priced per GB and is easy to forget because it is invisible on an architecture diagram. Compute it per traffic class: `requests × bytes per response`.

### The cost model

A cost model is a table: one row per resource, with quantity, unit, unit price and monthly total. Group rows into **compute**, **storage**, **egress** and **managed services** (queues, load balancers, observability). Divide by MAU to get **cost per user**, the number product and finance actually reason about.

## Worked example

Scenario: the expense app at the 24-month target of 2,000,000 MAU, with receipt photos launched at month 12. All prices below are **hypothetical, in made-up "H$" units, chosen for teaching**. They are not quotes from any vendor; replace them with your provider's current price list.

### Step 1: Demand

| Assumption | Value | Source |
|---|---|---|
| MAU | 2,000,000 | Brief |
| DAU | 600,000 (30% of MAU) | Assumed |
| API requests per DAU per day | 40 | Assumed from prototype telemetry |
| Peak factor | 5× | Assumed |
| Expenses per month | 40,000,000 | Brief |
| Photo attach rate | 25% of expenses | Product estimate |
| Photo size | 300 KB full + 30 KB thumbnail | Compressed on upload |
| Views per photo | 3 full, 10 thumbnail | Assumed |

### Step 2: Peak QPS and instances

- Requests per day: `600,000 × 40 = 24,000,000 req/day`.
- Average QPS: `24,000,000 ÷ 86,400 s ≈ 278 req/s`.
- Peak QPS: `278 × 5 ≈ 1,390 req/s`; round to 1,400 req/s.
- Load test result: 300 req/s per 4-vCPU instance before p99 exceeds 300 ms.
- Target utilization 60%, so effective capacity is `300 × 0.6 = 180 req/s` per instance.
- Base instances: `ceil(1,400 ÷ 180) = ceil(7.8) = 8`.
- Survive one of 3 zones: `8 × 3 ÷ 2 = 12` API instances (4 per zone).
- Background workers (balance recompute, thumbnails, settlement callbacks): 4 instances, sized from queue throughput.

### Step 3: Storage

- Ledger rows: `40,000,000 × 1 KB = 40 GB/month`.
- With indexes at +50%: `60 GB/month`.
- After 24 months: `24 × 60 GB = 1,440 GB` per copy.
- Disk headroom at 70% full: `1,440 ÷ 0.7 ≈ 2,060 GB` per database instance.
- Primary + 2 replicas: `3 × 2,060 GB = 6,180 GB` block storage.
- Backups at 1.2× dataset: `1,440 × 1.2 ≈ 1,730 GB` in backup storage.
- Photos: `40,000,000 × 25% = 10,000,000 photos/month × 330 KB = 3.3 TB/month`. After 12 months: `≈ 40 TB` in object storage.

### Step 4: Egress and messages

- API egress: `24,000,000 req/day × 30 days × 5 KB = 3.6 TB/month`.
- Photo egress via CDN: full `10,000,000 × 3 × 300 KB = 9 TB`, thumbnails `10,000,000 × 10 × 30 KB = 3 TB`, total `12 TB/month`.
- Queue messages: 3 events per expense plus 1 per photo: `120,000,000 + 10,000,000 = 130,000,000/month`.
- Logs: `720,000,000 requests/month × 1 KB = 720 GB/month` ingested.

### Step 5: Monthly cost table (hypothetical prices)

| Line | Quantity | Hypothetical unit price | Monthly (H$) |
|---|---|---|---|
| API instances (4 vCPU) | 12 × 730 h | H$0.20 / instance-hour | 1,752 |
| Worker instances | 4 × 730 h | H$0.20 / instance-hour | 584 |
| Managed DB instances | 3 × 730 h | H$1.20 / instance-hour | 2,628 |
| DB block storage | 6,180 GB | H$0.10 / GB-month | 618 |
| Backup storage | 1,730 GB | H$0.03 / GB-month | 52 |
| Object storage (photos) | 40,000 GB | H$0.02 / GB-month | 800 |
| CDN egress (photos) | 12,000 GB | H$0.05 / GB | 600 |
| API egress | 3,600 GB | H$0.05 / GB | 180 |
| Managed queue | 130 M messages | H$0.40 / million | 52 |
| Log ingestion | 720 GB | H$0.50 / GB | 360 |
| Load balancer | 3,600 GB + fixed | H$0.01 / GB + H$20 | 56 |
| **Total** | | | **7,682** |

Cost per MAU: `H$7,682 ÷ 2,000,000 ≈ H$0.0038` per user per month, well below the brief's target of H$0.02. Grouped: compute H$2,336 (30%), databases H$3,298 (43%), photo storage and delivery about H$1,400 (18%), everything else about H$650 (9%).

Two lessons jump out. First, the managed database is the largest single line, so its instance size deserves a load test of its own. Second, the photo feature adds roughly H$1,700 per month once its share of the workers is included, about 22% of the bill, for a feature that was "deferred" in the brief.

### Step 6: Sensitivity analysis

Change one assumption at a time to a pessimistic but plausible value and recompute:

| Assumption | Base | Pessimistic | Change to monthly cost |
|---|---|---|---|
| Photo size (no compression) | 300 KB | 1,500 KB | about +H$4,670 (+61%) |
| Photo attach rate | 25% | 60% | about +H$1,940 (+25%) |
| Peak factor | 5× | 10× | +H$1,752 (+23%): 24 API instances |
| DAU/MAU ratio | 30% | 40% | about +H$1,060 (+14%): 18 API instances, more logs and API egress |
| Log bytes per request | 1 KB | 3 KB | +H$720 (+9%) |

How the top row was computed: uncompressed photos are `1,530 KB` each with thumbnails, so 12 months stores `10,000,000 × 1,530 KB × 12 ≈ 184 TB`, costing H$3,672 instead of H$800; full-size egress becomes `10,000,000 × 3 × 1.5 MB = 45 TB`, so total CDN egress is 48 TB and H$2,400 instead of H$600.

The sensitivity table changes the conversation. The engineering decision that matters most for cost is not the database or the instance type. It is **enforcing image compression on upload**. The second is measuring the real attach rate in a small beta before committing to storage tiers.

## Trade-offs and failure modes

| Choice | Benefit | Cost or risk |
|---|---|---|
| Low target utilization (40-50%) | Low latency, absorbs bursts | Pays for idle capacity |
| High target utilization (80%+) | Cheaper | Latency cliffs; no room for retries or failover |
| Zone-loss headroom | Survives an AZ outage | 1.5× compute for 3 zones |
| Autoscaling instead of static headroom | Pays for capacity only when used | Scale-up lag; cold starts; needs a floor for zone loss |
| Reserved or committed capacity | Lower unit price | Locks in spend if usage drops |
| Aggressive retention cuts | Lower storage bills | Lost history, compliance risk |

Failure modes to watch:

- **Modelling averages.** Average QPS sizes a system that falls over every evening. Always size for peak, then check the burst you get from retries during an incident.
- **Theoretical throughput.** Per-instance numbers from a blog or a CPU calculation are optimistic. Only a load test against your code and data shape is evidence.
- **Hidden multipliers.** Forgetting indexes, replicas or backups can make storage 4-6× larger than the raw estimate.
- **Invisible egress.** Cross-zone and cross-region traffic is often billed; chatty microservices across zones can cost more than the compute running them.
- **The model never revisited.** A model is a snapshot. Compare it with real bills monthly and update the assumptions that drifted.

## Common mistakes

- Using one blended QPS instead of separate classes for reads, writes and uploads.
- Sizing to 100% utilization and calling it "efficient".
- Forgetting failure headroom, then discovering during the first zone outage that the remaining zones cannot carry peak.
- Counting raw rows as storage and ignoring indexes, replicas, backups and disk headroom.
- Quoting real vendor prices from memory in a design doc; prices change, so cite the price page and date, or label figures as hypothetical.
- Presenting a single total with no sensitivity analysis, so nobody knows which assumption to validate.

## Try it

Build the model in a spreadsheet or a 30-line Python script:

1. Put every assumption from Step 1 in its own cell or variable, with units in the label.
2. Write each formula from Steps 2-5 so it references those cells, not typed-in numbers.
3. Reproduce the H$7,682 total.
4. Add a column that recomputes the total for each pessimistic value in Step 6, changing one assumption at a time.
5. Add one new scenario: the product wants 7 years of photo retention. What is the object storage line after 7 years if uploads stay at 3.3 TB/month? (Hint: `84 months × 3.3 TB`.) What would moving photos older than 1 year to a hypothetical cold tier at H$0.004/GB-month save?

For a guided warm-up on the estimation half, do [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md). Then build the cost model section of your [capstone](../projects/capstone/README.md) the same way.

## Knowledge check

1. A service has a measured maximum of 400 req/s per instance at its latency SLO. Peak is 3,000 req/s, target utilization is 65%, and you run in 3 zones and must survive losing one. How many instances?

<details><summary>Answer</summary>

Effective capacity per instance is `400 × 0.65 = 260 req/s`. Base instances are `ceil(3,000 ÷ 260) = ceil(11.5) = 12`. To survive losing one of 3 zones, multiply by `3 ÷ 2`: `12 × 1.5 = 18` instances, 6 per zone. If any zone fails, 12 remain, which carries peak at the target utilization.
</details>

2. Why not run instances at 95% utilization to save money?

<details><summary>Answer</summary>

Queueing delay grows non-linearly as utilization approaches 100%. In a simple M/M/1 model the mean time in system is `service time ÷ (1 − utilization)`, so 95% busy means 20× the service time. There is also no spare capacity for bursts, retries during incidents, deploys or zone failover. You save on compute and pay in latency SLO violations and outages.
</details>

3. A table holds 500 GB of rows. Indexes add 60%, you run a primary and 2 replicas, and you keep disks at most 75% full. How much block storage do you provision?

<details><summary>Answer</summary>

Per copy: `500 × 1.6 = 800 GB`. With headroom: `800 ÷ 0.75 ≈ 1,067 GB` per instance. Three instances: `≈ 3,200 GB` (3.2 TB). The raw 500 GB has become more than 6× larger once multipliers are applied, before counting backups.
</details>

4. Using Little's Law, how many requests are in flight at 2,000 req/s with a mean latency of 150 ms? Why does that matter?

<details><summary>Answer</summary>

`2,000 req/s × 0.15 s = 300` requests in flight on average. It matters for sizing thread pools, connection pools and memory per instance. If each in-flight request holds a database connection, you need about 300 connections across the fleet, which may exceed the database's connection limit and require a pooler.
</details>

5. What is the purpose of a sensitivity analysis in a cost model, and what did it reveal in the worked example?

<details><summary>Answer</summary>

It shows which assumptions, if wrong, change the total the most, so you know what to measure or control first. In the example, image compression on upload was the dominant lever (about +61% if photos are uncompressed), ahead of attach rate and peak factor. This turned a cost question into a concrete engineering requirement.
</details>

## Summary

- Capacity models are explicit chains: demand, peak QPS per traffic class, instances, storage, egress.
- Instances come from measured per-instance throughput, a target utilization well below 100%, and failure headroom such as `zones ÷ (zones − 1)`.
- Provisioned storage includes indexes, replicas, backups and disk headroom; raw size can be under one fifth of the bill.
- A cost model multiplies resources by unit prices, groups them into compute, storage, egress and managed services, and reports cost per user.
- One-at-a-time sensitivity analysis finds the assumption that dominates cost; validate that one first.
- Label example prices as hypothetical and refresh models against real usage and bills.

## Further reading

- [John D. C. Little, "A Proof for the Queuing Formula: L = λW" (Operations Research, 1961)](https://pubsonline.informs.org/doi/10.1287/opre.9.3.383) — the original proof behind concurrency sizing.
- [Google SRE Book, "Software Engineering in SRE" and "Handling Overload" chapters](https://sre.google/sre-book/handling-overload/) — primary source on capacity planning, utilization and overload behaviour.
- [AWS Well-Architected Framework, Cost Optimization Pillar](https://docs.aws.amazon.com/wellarchitected/latest/cost-optimization-pillar/welcome.html) — vendor-neutral principles for cost modeling and review, despite the vendor name.
- [FinOps Foundation, FinOps Framework](https://www.finops.org/framework/) — how engineering, finance and product share cost-per-unit metrics.
- [Neil Gunther, *Guerrilla Capacity Planning*](https://link.springer.com/book/10.1007/978-3-540-31010-5) — practical capacity planning and the Universal Scalability Law for when throughput stops scaling linearly.

## Next

Continue to [Comparing architectures](25-comparing-architectures.md), where cost and capacity become weighted criteria for choosing between candidate designs. Practise the estimation steps in [Lab 01](../labs/01-capacity-estimation.md), and see a media-heavy cost profile in the [video streaming case study](../case-studies/08-video-streaming.md).
