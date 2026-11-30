---
title: "Capacity and cost modelling"
slug: "28-capacity-and-cost-modeling"
number: 28
module: "design-practice"
summary: "Turn estimates into fleet sizes, storage plans and a monthly cost, and find the biggest cost levers."
objectives:
  - "Turn load estimates into a capacity plan with headroom"
  - "Build a simple monthly cost model"
  - "Find and reduce the largest cost drivers"
prerequisites: ["03-back-of-the-envelope-estimation", "11-scaling-the-application-tier", "15-blob-storage-search-and-specialized-stores"]
estimatedMinutes: 40
status: "review"
sources:
  - title: "AWS Well-Architected Framework: Cost Optimization Pillar"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/cost-optimization-pillar/welcome.html"
  - title: "FinOps Foundation: FinOps Framework"
    url: "https://www.finops.org/framework/"
  - title: "Google SRE Book: Introduction (demand forecasting and capacity planning)"
    url: "https://sre.google/sre-book/introduction/"
  - title: "John D. C. Little: A Proof for the Queuing Formula L = λW (Operations Research, 1961)"
    url: "https://pubsonline.informs.org/doi/10.1287/opre.9.3.383"
  - title: "AWS Pricing Calculator"
    url: "https://calculator.aws/"
  - title: "Google Cloud Pricing Calculator"
    url: "https://cloud.google.com/products/calculator"
---

## Why this matters

A team finishes a design for a photo-sharing app. Lesson 3 style estimates say 10 million daily active users, about 17,000 requests per second at peak, and 1 TB of new photos per day. The design review goes well. Then finance asks two questions: "How many servers is that?" and "What will it cost per month?"

The team guesses $20,000 a month, mostly servers. The first real bill is several times higher, and servers are a small slice of it. Most of the money goes to moving bytes to users, to logs nobody reads, and to storage that grows every single day.

Estimates are only useful when they turn into decisions: how many machines, how much disk, which line items dominate, and which design changes save the most. That is what capacity and cost modelling does. It is also where many design reviews are won or lost, because a design that is correct but unaffordable is not a design anyone will build.

> [!IMPORTANT]
> Every price in this lesson is **illustrative**, chosen to be round and plausible for teaching. Real prices differ by provider, region, volume, contract and date. The section "Replacing the illustrative prices" shows how to swap in real ones.

## Mental model

A capacity and cost model is a pipeline of conversions. Each stage takes the previous number and multiplies it by one assumption you can name and challenge.

```mermaid
flowchart LR
  U["Users and behaviour"] --> L["Load: req/s, GB/day"]
  L --> C["Capacity: per-unit limits"]
  C --> H["Headroom: target, failure, growth"]
  H --> F["Fleet and storage plan"]
  F --> P["Unit prices"]
  P --> B["Monthly bill by line item"]
```

Notice that every arrow is a multiplication by an assumption: requests per user, requests per server, target utilisation, zones that may fail, dollars per unit. If you write each assumption down, anyone can check the model, change one input and see the effect. If you do not, the model is a single number nobody trusts.

The second idea: **cost follows bytes and time more than it follows CPUs.** Compute is billed per hour, storage per GB per month (and it accumulates), and data transfer per GB moved. For content-heavy products, the byte-driven lines usually dominate.

## From load to fleet size

### Per-unit capacity comes from measurement

Start with what one unit can do. For a stateless API server this means: requests per second at which the latency target (say p99 under 200 ms) still holds. Get it from a load test of your real service, not from a vendor benchmark. In this lesson, assume one 4 vCPU server sustains **1,000 req/s** before p99 breaks the target (illustrative).

### Target utilisation: why not run at 100%

Servers do not degrade gracefully as they fill up. Queueing theory explains why. In the simplest single-server queue model (M/M/1), average time in the system is the service time divided by (1 − ρ), where ρ is utilisation:

| Utilisation ρ | Latency multiplier 1 / (1 − ρ) |
|---|---|
| 50% | 2× |
| 60% | 2.5× |
| 80% | 5× |
| 90% | 10× |
| 95% | 20× |

Real servers with many cores behave better than a single-server queue, but the shape holds: latency climbs steeply near saturation, and small bursts push you over. So pick a **target utilisation** below the measured limit, commonly 50-70% for latency-sensitive services. We use 60%, so one server plans for 600 req/s.

### Little's law for concurrency

**Little's law** says that the average number of requests in a system equals arrival rate times average time in the system: L = λ × W. It holds for any stable system regardless of distribution. It sizes things that are counted, not rated: threads, connections, in-flight requests.

At 17,400 req/s and 50 ms average latency, about 17,400 × 0.05 = 870 requests are in flight at any moment. If each one holds a database connection for 10 ms of that time, the database sees about 17,400 × 0.01 = 174 concurrent connections in use. That tells you the minimum pool sizes and whether the database's connection limit is a problem.

### Headroom: three different reasons

Headroom is not one fudge factor. Separate it:

1. **Target utilisation headroom**: keeps latency stable under normal bursts (the 60% above).
2. **Failure headroom**: the fleet must still meet peak when a zone, region or cell is lost. If you run in 3 zones and must survive losing one, the remaining 2 zones carry everything, so provision 3/2 = 1.5× the steady need.
3. **Growth headroom**: capacity takes time to obtain (procurement, quota increases, reserved capacity). Provision for the load you will have at the end of that lead time.

```mermaid
flowchart TD
  P["Peak load: 17,400 req/s"] --> T["Divide by 600 req/s per server"]
  T --> N["29 servers needed"]
  N --> Z["Times 1.5 to survive a zone loss"]
  Z --> R["45 servers, 15 per zone"]
```

Read it top to bottom: measured limit, then target utilisation, then failure headroom, then round up to a multiple of the zone count. Autoscaling can lower the average below this, but the peak plan sets the quotas and limits you must have available.

```anim
{
  "type": "table",
  "title": "Sizing the API fleet",
  "columns": ["Step", "Value"],
  "frames": [
    { "rows": [["Measured limit", "1,000 req/s"]], "highlight": [[0, 1]], "caption": "A load test shows one server holds 1,000 req/s at the latency target." },
    { "rows": [["Measured limit", "1,000 req/s"], ["At 60% target", "600 req/s"]], "highlight": [[1, 1]], "caption": "Planning at 60% utilisation leaves 600 req/s per server." },
    { "rows": [["Measured limit", "1,000 req/s"], ["At 60% target", "600 req/s"], ["Peak load", "17,400 req/s"], ["Servers needed", "29"]], "highlight": [[3, 1]], "caption": "Peak load divided by 600 req/s needs 29 servers." },
    { "rows": [["Measured limit", "1,000 req/s"], ["At 60% target", "600 req/s"], ["Peak load", "17,400 req/s"], ["Servers needed", "29"], ["Zone-loss factor", "x1.5"]], "highlight": [[4, 1]], "caption": "Surviving one of three zones multiplies the need by 1.5." },
    { "rows": [["Measured limit", "1,000 req/s"], ["At 60% target", "600 req/s"], ["Peak load", "17,400 req/s"], ["Servers needed", "29"], ["Zone-loss factor", "x1.5"], ["Fleet", "45, 15 per zone"]], "highlightRows": [5], "caption": "Round up to a multiple of three zones: 45 servers, 15 per zone." }
  ]
}
```

Notice that each row applies one named assumption, so a reviewer can challenge any single line.

### Storage plans

Storage needs a different calculation because it accumulates:

- **Raw growth**: items per day × bytes per item. 2 million photos × 500 KB (original plus resized variants) = 1 TB/day, about 30 TB/month.
- **Replication and overhead**: managed object stores include their redundancy in the price. Self-managed databases do not: multiply by replica count and add index and free-space overhead (often 1.5-2× the raw rows; measure yours).
- **Retention**: total stored after 12 months is 360 TB, and the storage bill in month 12 is twelve times the bill in month 1. Plan the curve, not the first month.
- **Tiering**: data older than N days moves to a cheaper, slower class through lifecycle rules.

## Building the monthly cost model

### The line items

Group the bill into four families. Each has a different billing unit.

| Family | Billing unit | Driven by |
|---|---|---|
| Compute | Instance-hour, vCPU-second, function invocation | Peak load, headroom, how much you autoscale |
| Storage | GB-month, plus requests per million | Total stored (cumulative), object count |
| Data transfer | GB moved out to the internet, between zones, between regions | Bytes per response, cache hit ratio, topology |
| Managed services | Node-hour, request, message, GB ingested | Size of managed databases, caches, queues, logging |

### The scenario

The photo app, with illustrative inputs:

- 10 million DAU, 50 API requests per user per day: 500 million requests/day, average 5,787 req/s, peak 3× ≈ 17,400 req/s.
- API responses average 5 KB compressed. Each request makes about 10 KB of internal calls to cache and database, two thirds of which cross zones.
- 2 million photo uploads/day, 500 KB stored per photo across 4 stored variants, 2 CPU-seconds of processing per photo.
- 1 billion image views/day at 100 KB each, served through a CDN with a 95% hit ratio.
- One 1 KB log line per API request.
- We price month 12, when 360 TB of photos are stored. One month = 730 hours = 30 days.

Before pricing anything, trace where bytes cross a billing boundary. Each dashed edge below is a separately billed transfer.

```mermaid
flowchart LR
  U["Users"] -.->|"CDN egress per GB"| CDN["CDN edge"]
  CDN -.->|"origin fill on misses"| OBJ["Object storage"]
  U -.->|"API egress per GB"| API["API servers, 3 zones"]
  API -.->|"cross-zone per GB"| DB["Database and cache"]
  OBJ --> W["Image workers"]
```

Notice that the largest flow, image views, never touches the API servers. That is why the server count says little about the bill.

### The model as code

The model fits in a short script. Writing it as code, not a spreadsheet, makes each assumption a named variable.

```python
# Illustrative cost model. Every price is hypothetical; replace with your provider's list prices.
import math

HOURS, DAYS = 730, 30          # hours and days per month
PRICE = {                      # unit -> illustrative USD price
    "vm_hour": 0.20, "spot_discount": 0.60, "db_hour": 1.50, "db_gb_month": 0.12,
    "cache_hour": 0.40, "obj_gb_month": 0.02, "put_per_m": 5.00, "get_per_m": 0.40,
    "cdn_gb": 0.02, "origin_fill_gb": 0.01, "internet_gb": 0.05, "cross_zone_gb": 0.02,
    "queue_per_m": 0.40, "log_gb": 0.50,
}
dau, req_per_user, peak_factor = 10e6, 50, 3
photos_day, photo_kb, variants = 2e6, 500, 4
views_day, view_kb, cdn_hit = 1e9, 100, 0.95
months_stored = 12

peak_rps = dau * req_per_user / 86_400 * peak_factor
api_vms = math.ceil(peak_rps / (1_000 * 0.60) * 3 / 2 / 3) * 3   # 60% target, survive 1 of 3 zones
worker_vms = math.ceil(photos_day * 2 / 86_400 / 4 * 1.5)         # 2 CPU-s per photo, 4 vCPU per VM
lines = {
    "api compute": api_vms * PRICE["vm_hour"] * HOURS,
    "worker compute (spot)": worker_vms * PRICE["vm_hour"] * (1 - PRICE["spot_discount"]) * HOURS,
    "database instances": 3 * PRICE["db_hour"] * HOURS,
    "database storage": 3 * 2_000 * PRICE["db_gb_month"],
    "cache nodes": 6 * PRICE["cache_hour"] * HOURS,
    "object storage": photos_day * photo_kb / 1e6 * DAYS * months_stored * PRICE["obj_gb_month"],
    "object PUTs": photos_day * variants * DAYS / 1e6 * PRICE["put_per_m"],
    "object GETs": views_day * (1 - cdn_hit) * DAYS / 1e6 * PRICE["get_per_m"],
    "CDN egress": views_day * view_kb / 1e6 * DAYS * PRICE["cdn_gb"],
    "CDN origin fill": views_day * view_kb / 1e6 * (1 - cdn_hit) * DAYS * PRICE["origin_fill_gb"],
    "API egress": dau * req_per_user * 5 / 1e6 * DAYS * PRICE["internet_gb"],
    "cross-zone traffic": dau * req_per_user * 10 / 1e6 * 2 / 3 * DAYS * PRICE["cross_zone_gb"],
    "queue messages": photos_day * 3 * DAYS / 1e6 * PRICE["queue_per_m"],
    "log ingestion": dau * req_per_user * 1 / 1e6 * DAYS * PRICE["log_gb"],
}
total = sum(lines.values())
print(f"peak {peak_rps:,.0f} req/s, {api_vms} API VMs, {worker_vms} worker VMs")
for name, usd in sorted(lines.items(), key=lambda kv: -kv[1]):
    print(f"{name:<24}{usd:>10,.0f}  {usd / total:>5.1%}")
print(f"{'total':<24}{total:>10,.0f}")
```

Running it with Python 3.10 prints 17,361 req/s peak, 45 API servers, 18 workers, and the table in the worked example below. Sizes use decimal units (1 GB = 10^6 KB), which is how cloud providers bill transfer and storage.

```anim
{
  "type": "terminal",
  "title": "Running the cost model",
  "frames": [
    { "lines": ["$ python3 cost_model.py"], "caption": "Run the script with Python 3.10." },
    { "lines": ["$ python3 cost_model.py", "peak 17,361 req/s, 45 API VMs, 18 worker VMs"], "caption": "First the fleet: 17,361 req/s peak, 45 API servers, 18 workers." },
    { "lines": ["$ python3 cost_model.py", "peak 17,361 req/s, 45 API VMs, 18 worker VMs", "CDN egress                  60,000  61.7%", "log ingestion                7,500   7.7%", "object storage               7,200   7.4%", "api compute                  6,570   6.8%"], "caption": "Then line items, largest first; CDN egress leads (output trimmed)." },
    { "lines": ["$ python3 cost_model.py", "peak 17,361 req/s, 45 API VMs, 18 worker VMs", "CDN egress                  60,000  61.7%", "log ingestion                7,500   7.7%", "object storage               7,200   7.4%", "api compute                  6,570   6.8%", "...", "total                       97,200"], "caption": "The month-12 total is $97,200 (middle lines trimmed)." }
  ]
}
```

Notice that API compute, the line the team guessed would dominate, is only fourth.

## Replacing the illustrative prices

The model's structure is durable; its prices are not. To make it real:

1. **List each line's billing unit.** Instance-hour, GB-month, GB transferred out, per million requests, per GB ingested. The unit tells you which pricing page to read.
2. **Fix the region and date.** Prices vary by region. Write "checked on YYYY-MM-DD, region X" next to each price, because prices change.
3. **Read the list price from the official pricing page or calculator** (the AWS, Google Cloud and Azure calculators all exist for this). Do not copy prices from blog posts.
4. **Apply tiers.** Data transfer and storage are often tiered: the first N TB cost more per GB than later ones. Compute your volume's blended rate rather than using the first tier.
5. **Apply the discounts you actually have.** Committed-use or reserved pricing, savings plans, negotiated CDN rates, spot or preemptible pricing. Keep list and discounted columns side by side so you can see the commitment risk.
6. **Add what calculators forget.** Support plans (often a percentage of the bill), taxes, inter-region replication traffic, NAT gateway processing, load balancer capacity units, backups and snapshots, and observability.
7. **Calibrate against a real bill.** After the first month, compare each line to the invoice or cost-explorer export. Fix the assumption that was wrong, not just the total.

> [!TIP]
> Do a sensitivity check: change each input by ±50% and see how much the total moves. The inputs that move it most are the ones to measure carefully and the ones to design around. In this model, image bytes per view and views per user dominate everything.

## Worked example

Running the model gives this monthly bill for month 12 (illustrative prices):

| Line item | Monthly USD | Share |
|---|---|---|
| CDN egress | 60,000 | 61.7% |
| Log ingestion | 7,500 | 7.7% |
| Object storage (360 TB) | 7,200 | 7.4% |
| API compute (45 servers) | 6,570 | 6.8% |
| API egress | 3,750 | 3.9% |
| Database instances (3) | 3,285 | 3.4% |
| Cross-zone traffic | 2,000 | 2.1% |
| Cache nodes (6) | 1,752 | 1.8% |
| CDN origin fill | 1,500 | 1.5% |
| Object PUTs | 1,200 | 1.2% |
| Worker compute (18, spot) | 1,051 | 1.1% |
| Database storage | 720 | 0.7% |
| Object GETs | 600 | 0.6% |
| Queue messages | 72 | 0.1% |
| **Total** | **97,200** | 100% |

**Step 1: read the shape.** Data transfer lines (CDN egress, API egress, cross-zone, origin fill) total $67,250, about 69%. All compute is about 8%. The team's "mostly servers" guess was wrong by an order of magnitude on what matters.

**Step 2: unit economics.** $97,200 / 10 million DAU ≈ $0.0097 per DAU per month, about one cent. Compare this to revenue per user. If ads earn 3 cents per DAU per month, infrastructure is about a third of revenue, which is a business problem worth design time.

**Step 3: pull the biggest levers first.**

- **Smaller images.** Serving modern formats (such as AVIF or WebP) at sizes matched to the device might cut average bytes per view from 100 KB to 60 KB (illustrative; measure on your images). CDN egress drops from $60,000 to $36,000, origin fill from $1,500 to $900. Saving: about $24,600.
- **Log sampling.** Keep all error logs (assume 1% of requests) and 10% of success logs: 0.01 + 0.99 × 0.10 = 10.9% of the volume. Log ingestion drops from $7,500 to about $820. Saving: about $6,700. Keep metrics for 100% of requests, so dashboards stay accurate.
- **Storage tiering.** Move photos older than 90 days to an infrequent-access class at an illustrative $0.01/GB-month. At month 12: 90 TB hot ($1,800) plus 270 TB cool ($2,700) = $4,500. Saving: $2,700, minus retrieval fees for old photos that do get viewed.
- **Commit to the baseline compute.** If a one-year commitment gives an illustrative 35% discount on the 45 API servers, saving is about $2,300. Commit only to the floor you are sure to use.

Total after these four: about $97,200 − 24,600 − 6,700 − 2,700 − 2,300 ≈ $60,900 per month, a 37% reduction, mostly without touching servers.

```anim
{
  "type": "bars",
  "title": "Monthly savings per lever",
  "unit": "USD per month",
  "max": 25000,
  "frames": [
    { "bars": [{ "label": "Smaller images", "value": 24600 }], "highlight": ["Smaller images"], "caption": "Smaller images save about $24,600 on CDN egress and origin fill." },
    { "bars": [{ "label": "Smaller images", "value": 24600 }, { "label": "Log sampling", "value": 6700 }], "highlight": ["Log sampling"], "caption": "Sampling success logs saves about $6,700." },
    { "bars": [{ "label": "Smaller images", "value": 24600 }, { "label": "Log sampling", "value": 6700 }, { "label": "Storage tiering", "value": 2700 }], "highlight": ["Storage tiering"], "caption": "Tiering photos older than 90 days saves $2,700." },
    { "bars": [{ "label": "Smaller images", "value": 24600 }, { "label": "Log sampling", "value": 6700 }, { "label": "Storage tiering", "value": 2700 }, { "label": "Commit compute", "value": 2300 }], "highlight": ["Commit compute"], "caption": "Committing baseline compute saves about $2,300; the bill falls to about $60,900." }
  ]
}
```

Notice that the one lever on bytes saves more than the other three combined.

**Step 4: model the trend.** Storage grows by about $600 per month at the hot price, every month, forever, unless a retention or tiering policy exists. Put the 12- and 24-month numbers in the design doc, not just month one.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| On-demand capacity | No commitment, flexible | Highest unit price | Load is new, unknown or shrinking |
| Committed or reserved capacity | Large unit discount | Pay even if unused, lock-in to size or family | A stable baseline you are confident in for the term |
| Spot or preemptible capacity | Deepest discount | Instances reclaimed at short notice | Interruptible batch or queue workers with checkpoints |
| Autoscaling to the curve | Pay for average, not peak | Scale-up lag, needs good signals and quotas | Daily cycles with predictable ramps |
| Aggressive caching or CDN | Less origin load and egress | Staleness, invalidation complexity | Read-heavy, cacheable content |
| Storage tiering | Lower GB-month cost | Retrieval fees, slower first byte | Access drops sharply with age |
| Log sampling | Large ingestion savings | Less detail for rare success-path bugs | High-volume, low-value success logs |

Failure modes:

- **Planning for average, not peak**: the fleet saturates at the daily peak. Size for peak plus failure headroom; let autoscaling recover the average.
- **Forgetting failure headroom**: a zone loss leaves two zones at 90% and latency explodes. Plan N+1 at the zone level.
- **Quotas and limits**: the plan says 45 servers, the account quota allows 32. Check quotas, connection limits and IP address space as part of the plan.
- **Runaway cost from a bug**: a retry loop or debug logging left on multiplies a line item overnight. Set budget alerts per line item and anomaly detection on daily spend.
- **Over-committing**: three-year commitments sized for a forecast that did not happen. Commit to the floor, not the forecast.

## Common mistakes

- **Treating compute as the whole bill:** for content-heavy apps, transfer and storage dominate. Model all four families before optimising any.
- **Using vendor benchmarks for per-server capacity:** your code, payloads and dependencies differ. Load-test your service and use the measured limit at your latency target.
- **Pricing only month one of storage:** storage accumulates, so month 12 can cost twelve times month 1. Model the curve and set retention or tiering policies.
- **Hard-coding prices without dates or regions:** the model silently goes stale. Record unit, region and check date for every price.
- **Ignoring cross-zone and inter-region transfer:** chatty services across zones pay per GB on every call. Measure internal bytes and prefer zone-local routing where safe.
- **Optimising a 1% line item first:** effort should follow the Pareto chart. Sort lines by cost and start at the top.

## In an interview

Interviewers rarely ask for a full bill, but they often ask "How many servers?" or "What dominates the cost?" A strong answer names the per-unit capacity assumption, applies a target utilisation and failure headroom, uses Little's law for connection pools, and identifies which family of cost dominates for this product (usually egress for media, storage for archives, compute for heavy processing). Then it names one or two design levers that change the dominant line.

Likely follow-ups:

- **"Why 60% utilisation and not 90%?"** Latency rises steeply as utilisation approaches 100%, and you need room for bursts and for losing a zone. The exact target comes from load tests and the latency objective.
- **"How would you halve the cost?"** Find the dominant line: here, image bytes. Smaller formats, right-sized variants and better CDN pricing beat any server optimisation.
- **"What if traffic doubles?"** Compute and transfer roughly double; storage keeps growing on its own curve. Check which quotas and limits break first.

## Practice

1. An API runs at 9,000 req/s peak. Load tests show one server holds 750 req/s at the latency target. You run in 3 zones and must survive losing one, at a 60% utilisation target. How many servers?

> [!TIP]
> **Answer:** Usable per server: 750 × 0.6 = 450 req/s. Needed: 9,000 / 450 = 20 servers. Zone-loss headroom: 20 × 3/2 = 30 servers, 10 per zone. If one zone fails, the other 20 servers each carry 450 req/s, exactly at target.

2. A service handles 4,000 req/s and each request holds a database connection for 25 ms. Roughly how many connections are in use at once? The database allows 200. Is that a problem?

> [!TIP]
> **Answer:** Little's law: 4,000 × 0.025 = 100 connections in use on average. That fits under 200 on average, but bursts and slow queries raise W, so peaks may approach the limit. Use a pooler, keep connection hold time short, and alert on pool saturation.

3. In the worked example, the team proposes moving API servers to a cheaper instance family to save 30% on compute. How much does that save, and what would you do first instead?

> [!TIP]
> **Answer:** 30% of $6,570 is about $1,970 per month, about 2% of the bill. Image size reduction saves about $24,600 and log sampling about $6,700, so start there. Do the compute change later if load tests confirm the cheaper family still meets the latency target.

## Recap

- A cost model is a chain of named assumptions: users, load, per-unit capacity, headroom, prices.
- Measure per-unit capacity by load test; plan at a target utilisation, commonly 50-70%.
- Separate headroom into target utilisation, failure (N+1 zones) and growth.
- Little's law (L = λ × W) sizes connection pools, threads and in-flight work.
- Group the bill into compute, storage, data transfer and managed services; storage accumulates.
- For media products, egress usually dominates; reduce bytes before shrinking servers.
- Replace illustrative prices with dated, regional list prices, then apply tiers, discounts and forgotten items.
- Sort lines by cost, pull the biggest levers first, and set budget alerts per line.

## Further reading

- [AWS Well-Architected Cost Optimization Pillar](https://docs.aws.amazon.com/wellarchitected/latest/cost-optimization-pillar/welcome.html): practices for expenditure awareness, pricing models and matching supply to demand.
- [FinOps Framework](https://www.finops.org/framework/): how organisations make cost a shared engineering and finance responsibility.
- [Google SRE Book: Introduction](https://sre.google/sre-book/introduction/): a short section on demand forecasting, capacity planning and provisioning as SRE responsibilities.
- [Little: A Proof for the Queuing Formula L = λW](https://pubsonline.informs.org/doi/10.1287/opre.9.3.383): the original proof of the law used here for concurrency sizing.
- [AWS Pricing Calculator](https://calculator.aws/) and [Google Cloud Pricing Calculator](https://cloud.google.com/products/calculator): official tools for replacing illustrative prices with real ones for a chosen region.
