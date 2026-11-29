---
title: "Back-of-the-envelope estimation"
slug: 03-back-of-the-envelope-estimation
order: 3
stage: A
module: foundations
summary: "Estimate QPS, peak load, storage, bandwidth and growth for a system in minutes, with stated assumptions and sanity checks."
level: beginner
estimatedMinutes: 50
status: draft
prerequisites: [02-requirements-and-quality-attributes]
objectives:
  - "Calculate average and peak QPS from daily active users and per-user activity"
  - "Calculate storage needs including replication and index overhead over a retention period"
  - "Calculate bandwidth for ingress and egress at average and peak load"
  - "Use powers of two and ten and order-of-magnitude latency numbers to check a design"
  - "Diagnose an estimate that fails a sanity check"
tags: [capacity-estimation, qps, storage, bandwidth, latency]
related:
  - ../labs/01-capacity-estimation.md
  - ../case-studies/01-url-shortener.md
  - ../projects/foundation-url-shortener/README.md
slides: ../slides/03-back-of-the-envelope-estimation.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A team plans a new comments feature. One engineer proposes a 12-node distributed database cluster "because comments are big data." Another says one PostgreSQL instance is plenty. They argue for an hour. A third engineer spends five minutes on a whiteboard: 2 million daily users, each posting 0.5 comments, 300 bytes per comment. That is `1,000,000 comments/day × 300 B = 300 MB/day`, about 110 GB per year before replication. The argument ends. One database server fits several years of this data, and the write rate is about 12 per second.

Estimation does not produce exact numbers. It produces the *right order of magnitude* quickly, so that you can rule out designs that are far too small or far too large. The difference between 10 requests per second and 10,000 requests per second is the difference between one process and a fleet behind load balancers. Being within a factor of 2 or 3 is usually good enough; being off by 100x is a design error.

## Mental model

Think of a caterer quoting a wedding. They do not know the exact appetite of each guest. They ask how many guests, assume about 400 g of food each, add 20% for big eaters, and check that the number fits their kitchen and van. Assumptions are explicit, arithmetic is simple, and the result is good enough to decide whether to buy a second oven.

**Back-of-the-envelope estimation is the practice of deriving approximate load, storage, bandwidth and resource numbers from a small set of explicit assumptions, using rounded arithmetic, and then checking those numbers against known physical and practical limits.** The output is a short table of numbers with units, plus the assumptions that produced them, so that anyone can change an assumption and recompute.

## How it works

### Step 1: users and activity

Start with users. Two common measures:

- **MAU (monthly active users):** distinct users who did something in a 30-day window.
- **DAU (daily active users):** distinct users in a day. The ratio `DAU ÷ MAU` measures how often people return; values of 0.1 to 0.5 are common for consumer apps, higher for messaging.

Then estimate actions per active user per day for each functional requirement: views, posts, searches, uploads. Different actions produce different request types, so keep them separate.

### Step 2: QPS, average and peak

```
requests/day   = DAU × actions per user per day
average QPS    = requests/day ÷ 86,400 s/day
peak QPS       = average QPS × peak factor
```

A day has `24 × 60 × 60 = 86,400 seconds`. For quick work, round it to `10^5` seconds; that underestimates QPS by about 14%, which you can correct later.

Traffic is not flat. People use apps in the evening in their own time zone, and events (a sports final, a sale) create spikes. A **peak factor** of 2 to 3 over the daily average is a common starting assumption for a single-region consumer product; spiky event-driven products can see 10x or more. Design capacity for the peak, plus headroom, not for the average.

### Step 3: read/write ratio

Separate reads from writes. Most user-facing systems are read-heavy: a post is written once and read many times. A ratio of 100:1 suggests caching and read replicas. A write-heavy system, such as metrics ingestion where every device reports every 10 seconds, suggests append-optimized storage, batching and partitioning (lessons 7, 11 and 12). The ratio is often the single most important number in an early design.

### Step 4: storage

```
raw bytes/day  = writes/day × bytes per record
raw total      = raw bytes/day × retention days
with indexes   = raw total × (1 + index overhead)
stored total   = with indexes × replication factor
```

Estimate each record's size from its fields: IDs (8 bytes for a 64-bit integer, 16 for a UUID), timestamps (8 bytes), short strings (their length in UTF-8 bytes), plus some per-row overhead. Indexes commonly add 20% to 100% on top of table data, depending on how many secondary indexes exist. Replication multiplies everything: 3 copies is a common default for durable stores. Backups and snapshots add more.

Keep blobs (images, video) separate from metadata. A 2 MB photo and its 300-byte metadata row belong in different stores and dominate different parts of the estimate.

### Step 5: bandwidth

```
egress bytes/s  = read QPS × response size
ingress bytes/s = write QPS × request size
bits/s          = bytes/s × 8
```

Network links are rated in bits per second, storage in bytes. Converting between them by multiplying or dividing by 8 is a frequent source of mistakes. A 10 Gbit/s network interface moves at most `10 × 10^9 ÷ 8 = 1.25 × 10^9 bytes/s`, that is 1.25 GB/s.

### Step 6: growth

Estimates for launch day are not enough; machines and contracts last years. Apply growth explicitly:

- **Linear:** storage accumulates every day even if traffic is flat.
- **Compound:** traffic grows by a percentage per period. At 5% per month, traffic after 12 months is `1.05^12 ≈ 1.80` times today's. At 10% per month it is `1.10^12 ≈ 3.14` times.

Plan capacity for the horizon you can afford to wait before redesigning, often 12 to 24 months.

### Powers of two and ten

| Power of 2 | Exact value | Approx. power of 10 | Name (binary / decimal) |
|---|---|---|---|
| 2^10 | 1,024 | 10^3 | KiB / KB |
| 2^20 | 1,048,576 | 10^6 | MiB / MB |
| 2^30 | 1,073,741,824 | 10^9 | GiB / GB |
| 2^40 | 1,099,511,627,776 | 10^12 | TiB / TB |
| 2^50 | ≈ 1.126 × 10^15 | 10^15 | PiB / PB |

This course uses decimal units (1 GB = 10^9 bytes) unless stated. The binary/decimal gap is 2.4% at KB and grows to about 10% at TB, which is rarely important for an estimate but matters when you buy disks.

Useful time constants:

| Period | Seconds | Rounded |
|---|---|---|
| 1 day | 86,400 | ≈ 10^5 |
| 30-day month | 2,592,000 | ≈ 2.6 × 10^6 |
| 365-day year | 31,536,000 | ≈ 3.15 × 10^7 |

A handy shortcut: **1 request per second sustained is about 86,400 per day, or about 2.6 million per month.** So "a million requests per day" is about 12 QPS on average.

### Latency numbers worth knowing

Latency numbers set physical limits on designs. The values below are orders of magnitude for typical modern server hardware, adapted from Jeff Dean's widely cited "numbers every programmer should know" and Colin Scott's year-by-year interactive update. Exact values vary by hardware generation; memorize the *ratios*, not the digits.

| Operation | Typical latency | Order of magnitude |
|---|---|---|
| L1 cache reference | ~1 ns | 10^0 ns |
| Main memory reference | ~100 ns | 10^2 ns |
| Read 1 MB sequentially from memory | ~3-10 µs | 10^4 ns |
| Random read from NVMe SSD | ~20-100 µs | 10^4-10^5 ns |
| Round trip within one data center | ~500 µs | 10^5-10^6 ns |
| Read 1 MB sequentially from SSD | ~50 µs - 1 ms | 10^5-10^6 ns |
| Disk (HDD) seek | ~2-10 ms | 10^7 ns |
| Round trip, US East to US West | ~60-80 ms | 10^8 ns |
| Round trip, US to Europe | ~80-150 ms | 10^8 ns |

Three lessons fall out of this table:

1. Memory is about 1,000 times faster than a network round trip within a data center, which is why caches help.
2. A cross-continent round trip costs about as much as hundreds of local database queries, which is why the number of round trips matters more than almost anything for user-facing latency (lesson 4).
3. Light in optical fiber travels at roughly 200,000 km/s, about 2/3 of its speed in vacuum. That sets a hard floor of about 1 ms of round-trip time per 100 km of fiber path. No software fixes physics; only moving data closer does.

### Rough capacity of one machine

You also need a feel for what one server can do. These are planning assumptions, not benchmarks; always replace them with measurements from your own stack:

- A stateless web service doing simple work: hundreds to a few thousand requests per second per CPU core-heavy instance.
- A single relational database on good hardware: thousands to tens of thousands of simple indexed queries per second.
- An in-memory key-value store: on the order of 100,000 simple operations per second per node.
- Server memory: commonly 64-512 GB; local NVMe: a few TB.

### Sanity checks

After every estimate, ask:

- **Units:** does every number carry a unit, and do bits and bytes stay separate?
- **Per-user check:** divide totals back by users. If each user generates 50 GB per day, an assumption is wrong.
- **Physical check:** does the bandwidth fit a network card? Does the hot data fit in memory? Does the write rate fit one disk?
- **Comparison check:** is the number in line with known systems of similar size?
- **Dominant term:** which number drives cost? Usually one term (photos, video, logs) dwarfs everything else; focus there.

```mermaid
flowchart TD
    A[Assumptions<br/>MAU, DAU, actions/user, sizes] --> B[Requests per day]
    B --> C[Average QPS<br/>÷ 86,400 s]
    C --> D[Peak QPS<br/>× peak factor]
    B --> E[Writes per day]
    E --> F[Storage<br/>× size × retention × index × replicas]
    D --> G[Bandwidth<br/>× response size × 8 bits]
    D --> H[Servers needed<br/>÷ per-server capacity + headroom]
    F --> I{Sanity checks<br/>per-user, physical, units}
    G --> I
    H --> I
    I -->|fails| A
```

Notice that every number flows from a small set of assumptions at the top, so a failed sanity check sends you back to fix an assumption rather than patching a result.

## Worked example

We estimate the URL shortener defined in lesson 2. Assumptions:

- 500,000 new links per day.
- Each link gets 200 redirects on average, spread so that daily redirects are about 100 million.
- Peak factor: 3x average.
- Retention: 5 years.
- Record: 7-byte code, 100-byte average long URL, 8-byte owner ID, three 8-byte timestamps and counters, plus row overhead. Round up to **250 bytes per link** including overhead.
- Index overhead: 30%. Replication factor: 3.
- Redirect response (HTTP 302 headers with `Location`): about 500 bytes. Request: about 300 bytes.

**Writes.** `500,000 ÷ 86,400 ≈ 5.79 writes/s` average. Peak: `5.79 × 3 ≈ 17.4 writes/s`. That is trivial for one database.

**Reads.** `100,000,000 ÷ 86,400 ≈ 1,157 redirects/s` average. Peak: `1,157 × 3 ≈ 3,472 redirects/s`. Read:write ratio = `100,000,000 ÷ 500,000 = 200:1`. The system is strongly read-heavy, which points at caching.

**Link count over 5 years.** `500,000 × 365 × 5 = 912,500,000 links`, about 9.1 × 10^8.

**Storage.**

| Step | Calculation | Result |
|---|---|---|
| Raw | 912,500,000 × 250 B | 228.1 GB |
| + indexes (30%) | 228.1 GB × 1.3 | 296.6 GB |
| × 3 replicas | 296.6 GB × 3 | 889.7 GB ≈ 0.9 TB |

Under 1 TB over five years, including replicas. One primary with two replicas holds it easily; sharding is not needed for size.

**Click events, if logged individually.** At 100 bytes each: `100,000,000 × 100 B = 10 GB/day`, `10 GB × 365 = 3.65 TB/year`, and `× 3 replicas ≈ 10.95 TB/year`. This is the dominant storage term, more than 10 times the link table each year. That justifies aggregating clicks (store counts per link per hour) or moving raw events to cheap object storage.

**Bandwidth.**

- Egress average: `1,157 × 500 B = 578,500 B/s ≈ 0.58 MB/s ≈ 4.6 Mbit/s`.
- Egress peak: `3,472 × 500 B = 1,736,000 B/s ≈ 1.74 MB/s ≈ 13.9 Mbit/s`.
- Ingress peak: `3,472 × 300 B ≈ 1.04 MB/s ≈ 8.3 Mbit/s`.

All tiny compared with a 1 Gbit/s link. Bandwidth is not a constraint here.

**Cache size.** Suppose 10 million distinct links are clicked on a given day and the hottest 20% receive most clicks. Caching those: `2,000,000 × 250 B = 500 MB`. That fits in memory on one cache node with room to spare.

**Code space.** Seven characters from `[a-zA-Z0-9]` give `62^7 = 3,521,614,606,208 ≈ 3.5 × 10^12` codes. Five years uses `9.1 × 10^8 ÷ 3.5 × 10^12 ≈ 0.026%` of the space, so random code collisions are rare and can be handled by a retry on insert.

**Servers.** Assume, pending measurement, that one application instance handles 1,000 redirects/s at the target latency. Peak needs `3,472 ÷ 1,000 ≈ 3.5`, so 4 instances, plus 1 spare for failure and deploys: **5 instances**. With 5% monthly growth, peak in 12 months is `3,472 × 1.80 ≈ 6,250 redirects/s` (6,235 before rounding), so 7 instances plus a spare.

**Sanity check.** Per creator: assume 2 million distinct creators per month making 7.5 links each, giving 15 million links per month, which matches `500,000 × 30`. Bandwidth fits easily; storage fits on one machine. The estimate passes.

## Trade-offs and failure modes

| Choice | Benefit | Risk |
|---|---|---|
| Round aggressively (86,400 ≈ 10^5) | Fast mental math | Errors compound across several rounding steps; correct at the end |
| Conservative (high) assumptions | Safety margin | Over-provisioning, higher cost, unnecessary complexity |
| Optimistic (low) assumptions | Simpler, cheaper design | Saturation and outages at launch spikes |
| Design for average load | Lowest cost | Fails at every daily peak |
| Design for extreme peak | Survives spikes | Idle capacity most of the day; consider autoscaling or queues instead |

Estimates fail when one hidden assumption is wrong by a large factor: a "small" record that actually stores a 50 KB JSON blob, a peak factor of 3 for a product that gets 50x on launch day, or a single celebrity whose post is read by 100 million people in an hour (hot keys, lesson 8). Write assumptions so that the riskiest ones can be measured early.

## Common mistakes

- Mixing bits and bytes, or MB and MiB, in one calculation.
- Using DAU when the requirement was stated in MAU, or vice versa.
- Forgetting peak factor, replication or indexes.
- Estimating only the launch day and ignoring retention and growth.
- Carrying six significant figures; two or three are enough.
- Not identifying the dominant term and spending time on numbers that do not matter.
- Treating "one server handles N QPS" as fact rather than an assumption to benchmark.
- Skipping the per-user sanity check.

## Try it

Estimate a photo-sharing app with 50 million MAU, a DAU/MAU ratio of 0.3, 0.2 uploads per DAU per day, 2 MB per photo stored in three sizes totaling 3 MB, and 30 photo views per DAU per day at 200 KB average per view.

1. Compute DAU, uploads per day, upload QPS (average and peak at 3x), and view QPS.
2. Compute photo storage per year with replication factor 3.
3. Compute peak egress in Gbit/s.
4. Identify the dominant cost term and propose one design response.

Check your work in [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md), which includes a small Python script that recomputes everything from editable assumptions.

<details><summary>Check your numbers</summary>

DAU = `50,000,000 × 0.3 = 15,000,000`. Uploads = `15,000,000 × 0.2 = 3,000,000/day`, `3,000,000 ÷ 86,400 ≈ 34.7/s`, peak ≈ `104/s`. Views = `15,000,000 × 30 = 450,000,000/day ≈ 5,208/s`, peak ≈ `15,625/s`. Storage = `3,000,000 × 3 MB × 365 ≈ 3.29 PB/year` raw, `≈ 9.86 PB/year` with 3 replicas. Peak egress = `15,625 × 200 KB = 3.125 GB/s = 25 Gbit/s`. Photo storage and egress dominate; respond with a CDN for egress and object storage with erasure coding or tiering for storage.

</details>

## Knowledge check

1. An app has 20 million DAU and each user makes 15 API calls per day. What are the average and peak QPS with a peak factor of 3?

<details><summary>Answer</summary>

Requests/day = `20,000,000 × 15 = 300,000,000`. Average = `300,000,000 ÷ 86,400 ≈ 3,472 QPS`. Peak = `3,472 × 3 ≈ 10,417 QPS`.

</details>

2. A service returns 4 KB responses at a peak of 25,000 requests/s. Does egress fit on one 1 Gbit/s link?

<details><summary>Answer</summary>

`25,000 × 4,000 B = 100,000,000 B/s = 100 MB/s = 800 Mbit/s`. It technically fits under 1 Gbit/s, but at 80% utilization with no headroom for spikes or protocol overhead. Plan for at least two links or a 10 Gbit/s interface.

</details>

3. Storing 1 KB per event at 10,000 events/s, with 3 replicas and 30-day retention, how much storage do you need?

<details><summary>Answer</summary>

Per day: `10,000 × 1,000 B × 86,400 = 8.64 × 10^11 B = 864 GB/day`. 30 days: `25.92 TB`. With 3 replicas: `77.76 TB`, before index overhead.

</details>

4. Why does a round trip between continents dominate a request that also does 20 local database queries?

<details><summary>Answer</summary>

A cross-continent round trip costs roughly 80-150 ms. A local indexed query within the data center costs on the order of 1 ms or less including its network hop, so 20 of them is roughly 10-20 ms. The single long-distance round trip is several times larger, and it is bounded by the speed of light in fiber, so software cannot shrink it.

</details>

5. An estimate says each user generates 40 GB of metadata per day. What should you do?

<details><summary>Answer</summary>

Treat it as a failed sanity check. Recheck the assumptions: probably a unit error (KB versus GB), a record size that includes a blob, or an activity rate far too high. Fix the assumption at the source and recompute, rather than adjusting the final number.

</details>

## Summary

- Estimation finds the right order of magnitude fast, from explicit assumptions.
- `average QPS = requests/day ÷ 86,400`; design for peak (2-3x or more) plus headroom.
- Storage = writes × size × retention × (1 + index overhead) × replication factor.
- Bandwidth: multiply bytes by 8 for bits; compare with link capacity.
- Memorize latency ratios: memory ≪ data-center round trip ≪ cross-continent round trip; fiber costs about 1 ms RTT per 100 km.
- Always sanity-check per user, against physical limits, and identify the dominant term.

## Further reading

- Jeff Dean, ["Designs, Lessons and Advice from Building Large Distributed Systems" (LADIS 2009 keynote slides)](https://www.cs.cornell.edu/projects/ladis2009/talks/dean-keynote-ladis2009.pdf): the original source of the "numbers everyone should know" table.
- Colin Scott, ["Latency Numbers Every Programmer Should Know" (interactive)](https://colin-scott.github.io/personal_website/research/interactive_latency.html): extrapolates the same table across hardware years.
- Jeffrey Dean and Luiz André Barroso, ["The Tail at Scale", *CACM* 2013](https://research.google/pubs/the-tail-at-scale/): why per-request variability matters when you multiply requests.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapter 1: describing load with parameters and percentiles.
- [NIST, "Prefixes for binary multiples"](https://physics.nist.gov/cuu/Units/binary.html): the authoritative definition of KiB, MiB and GiB versus KB, MB and GB.

## Next

Continue to [Lesson 04: Internet fundamentals](../lessons/04-internet-fundamentals.md) to see where round trips come from. Practice now in [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md), and compare with the estimates in the [URL shortener case study](../case-studies/01-url-shortener.md).
