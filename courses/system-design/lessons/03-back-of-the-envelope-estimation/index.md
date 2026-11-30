---
title: "Back-of-the-envelope estimation"
slug: "03-back-of-the-envelope-estimation"
number: 3
module: "foundations"
summary: "Estimate QPS, peak load, storage, bandwidth and memory fast enough to guide a design."
objectives:
  - "Use powers of two and latency numbers from memory"
  - "Convert daily active users into average and peak QPS"
  - "Estimate storage, bandwidth and cache size with stated assumptions"
prerequisites: ["02-requirements-and-quality-attributes"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Peter Norvig: Teach Yourself Programming in Ten Years (approximate timing table)"
    url: "https://norvig.com/21-days.html#answers"
  - title: "Jeff Dean: Designs, Lessons and Advice from Building Large Distributed Systems (LADIS 2009 keynote)"
    url: "https://www.cs.cornell.edu/projects/ladis2009/talks/dean-keynote-ladis2009.pdf"
  - title: "Colin Scott: Latency Numbers Every Programmer Should Know (interactive, by year)"
    url: "https://colin-scott.github.io/personal_website/research/interactive_latency.html"
  - title: "NIST: Prefixes for binary multiples"
    url: "https://physics.nist.gov/cuu/Units/binary.html"
  - title: "Google SRE Book: Introduction (demand forecasting and capacity planning)"
    url: "https://sre.google/sre-book/introduction/"
---

## Why this matters

A team wants to record every click so analysts can query it later. The first proposal is one relational table on one machine. Spend two minutes on arithmetic first. The product has **5 million daily active users (DAU)**, each generating about **200 click events per day** of about **200 bytes** each.

That is 5 × 10^6 × 200 = **10^9 events per day**. A day has 86,400 seconds, so the average is about **11,600 writes per second**. The busiest hour might run at three times that: about **35,000 writes per second**. Storage grows by 10^9 × 200 bytes = **200 GB per day**, or about **73 TB per year** before replication and indexes.

None of these numbers is precise. All are good enough to kill the single-table plan and point toward an append-only log, batch loading and columnar storage. That is the job of a back-of-the-envelope estimate: not to predict the future, but to show which designs are impossible and which component deserves attention.

## Mental model

Think of an estimate as a **chain of unit conversions**. Start from stated assumptions about users and behaviour. Each step applies one factor. The result is compared with a known capacity: one server, disk, network link or memory node.

```mermaid
flowchart LR
  A["Assumptions: DAU, actions per user, object sizes"] --> B["Requests per day"]
  B --> C["Average QPS"]
  C --> D["Peak QPS"]
  B --> E["Bytes per day"]
  E --> F["Storage per year"]
  D --> G["Bandwidth"]
  D --> H["Servers"]
  F --> I["Hot set and cache size"]
  G --> J["Design decision"]
  H --> J
  I --> J
```

Notice that every arrow is one multiplication or division you can say out loud, so a reviewer who disagrees can point at the exact assumption to change. Notice too that the chain ends in a decision. If an estimate does not change what you build, stop estimating.

Two rules hold it together. **Write the assumption next to the number**: "2,000 QPS, assuming 10 M DAU and 20 reads each per day" can be checked. **Compare with a capacity**: 35,000 writes per second is trivial for a distributed log and painful for one heavily indexed relational primary.

## The numbers to carry in your head

Memorise sizes and speeds as orders of magnitude, not digits.

### Powers of two and data sizes

2^10 = 1,024 is close to 10^3, so each step of 10 in the exponent is roughly a factor of a thousand.

| Power | Exact value | Approx. decimal | Name | Unit (binary / decimal) |
|---|---|---|---|---|
| 2^10 | 1,024 | 10^3, a thousand | Kilo | KiB / KB |
| 2^20 | 1,048,576 | 10^6, a million | Mega | MiB / MB |
| 2^30 | 1,073,741,824 | 10^9, a billion | Giga | GiB / GB |
| 2^40 | about 1.1 × 10^12 | 10^12, a trillion | Tera | TiB / TB |
| 2^50 | about 1.13 × 10^15 | 10^15, a quadrillion | Peta | PiB / PB |

A gibibyte (GiB, 2^30 bytes) is about 7% larger than a gigabyte (GB, 10^9 bytes); see the NIST page on binary prefixes. Ignore the difference in estimates.

Also know **2^16 = 65,536** (16-bit values, TCP ports), **2^32 ≈ 4.3 billion** (32-bit integers, IPv4 addresses; if an ID could pass 4 billion, use 64 bits) and **2^64 ≈ 1.8 × 10^19** (a 64-bit counter will not run out). Typical sizes, all illustrative: a metadata row is 100 bytes to 1 KB, a compressed photo a few hundred KB to a few MB.

### Latency numbers

This table updates the classic "numbers every programmer should know", popularised by Jeff Dean and Peter Norvig, to rough 2026 server hardware. Colin Scott's interactive page shows how they shifted by year.

> [!IMPORTANT]
> These are **order-of-magnitude** figures. Real values depend on the CPU, memory, drive model, network and load. Use them to compare options ("memory is about a thousand times faster than an SSD read"), never as performance guarantees. Measure your own hardware before you size anything that matters.

| Operation | Rough time | Compared with a memory reference |
|---|---|---|
| L1 cache reference | ~1 ns | 100× faster |
| Branch mispredict | ~3 ns | |
| L2 cache reference | ~4 ns | 25× faster |
| Uncontended mutex lock/unlock | ~20 ns | |
| Main memory reference | ~100 ns | 1× (baseline) |
| Compress 1 KB with a fast compressor (Snappy, LZ4 class) | ~1–2 µs | |
| Read 1 MB sequentially from memory, one core | ~50 µs | |
| Random 4 KB read from an NVMe SSD | ~20–100 µs | ~200–1,000× slower |
| Read 1 MB sequentially from an NVMe SSD | ~200 µs | |
| Round trip within one data centre or availability zone | ~0.1–0.5 ms | ~1,000–5,000× slower |
| Round trip between zones in one region | ~0.5–2 ms | |
| Read 1 MB sequentially from a spinning disk | ~5 ms | |
| Spinning disk seek | ~5–10 ms | ~100,000× slower |
| Round trip between regions on one continent | ~10–40 ms | |
| Round trip across an ocean (for example US East to Western Europe) | ~70–150 ms | ~1,000,000× slower |

Sources: Norvig's table and Dean's 2009 keynote, adjusted for NVMe drives and modern data-centre networks. These are estimates, not measurements. The pattern matters more than any row: each tier costs one to three orders of magnitude more than the one above.

```mermaid
flowchart LR
  A["CPU caches: ~1 ns"] --> B["Main memory: ~100 ns"]
  B --> C["NVMe SSD: ~20-100 us"]
  C --> D["Same zone network: ~0.1-0.5 ms"]
  D --> E["Spinning disk seek: ~5-10 ms"]
  E --> F["Cross-ocean network: ~100 ms"]
```

Read the diagram left to right as "getting more expensive". Three consequences show up in almost every design:

- **Caches work because memory is about a thousand times faster than an SSD read or a network hop.** Lesson 13 builds on this gap.
- **Sequential beats random.** 1 MB read sequentially from an SSD costs about as much as a few random 4 KB reads. Storage engines (lesson 8) exploit this.
- **Distance cannot be optimised away.** Light in fibre covers about 200,000 km per second, so each 100 km adds about 1 ms of round trip. A user 7,000 km from your only region pays at least 70 ms per round trip. Lesson 4 turns this into a latency budget.

### Time conversions

| Quantity | Exact | Use in your head |
|---|---|---|
| Seconds per day | 86,400 | ~10^5 (results come out about 14% low) |
| Seconds per year | ~31.5 million | ~3 × 10^7 |
| 1 million requests per day | ~11.6 per second | ~12 QPS |
| 1 billion requests per day | ~11,600 per second | ~12,000 QPS |

The key shortcut: **1 million per day is about 12 per second.**

## From users to requests per second

Start from people: product teams know users and behaviour better than QPS.

```mermaid
flowchart TD
  A["Daily active users"] --> B["x actions per user per day"]
  B --> C["Requests per day"]
  C --> D["/ 86,400 seconds"]
  D --> E["Average QPS"]
  E --> F["x peak factor (2-3, more for events)"]
  F --> G["Peak QPS: size for this"]
  E --> H["Split into reads and writes"]
```

Follow the main path to a sizing number. The side branch matters too: reads and writes land on different components, so each gets its own chain.

### Average QPS

Average QPS = DAU × actions per user per day ÷ 86,400.

For 10 million DAU who each load a feed 20 times per day: 10^7 × 20 = 2 × 10^8 requests per day. Dividing by 10^5 gives 2,000 QPS. Dividing by 86,400 gives 2,315 QPS. Either is fine if you remember the shortcut comes out about 14% low.

```anim
{
  "type": "terminal",
  "title": "Average QPS for 10 million users, two ways",
  "frames": [
    { "lines": ["$ python3 -c \"print(10**7 * 20)\"", "200000000"], "caption": "Ten million users times 20 feed loads is 2 × 10^8 requests a day." },
    { "lines": ["$ python3 -c \"print(10**7 * 20)\"", "200000000", "$ python3 -c \"print(2 * 10**8 / 86400)\"", "2314.814814814815"], "caption": "Dividing by 86,400 seconds gives about 2,315 QPS." },
    { "lines": ["$ python3 -c \"print(10**7 * 20)\"", "200000000", "$ python3 -c \"print(2 * 10**8 / 86400)\"", "2314.814814814815", "$ python3 -c \"print(2 * 10**8 / 10**5)\"", "2000.0"], "caption": "The 10^5 shortcut gives 2,000 QPS, about 14% low." }
  ]
}
```

Notice that both answers lead to the same design, which is why the 10^5 shortcut is safe for rough work.

### Peak QPS

Traffic follows a daily curve because users sleep and wake at similar local times. A service whose users sit in one or two time zones often peaks at **2 to 3 times** its daily average; a global audience gives a flatter curve. Launches, sales and viral posts can push short spikes to **10 times** the average or more.

These are illustrative rules of thumb. If you have traffic graphs, read the peak from them; if not, state the factor and why. Then **size for the peak**. A system that handles the average and falls over every evening is not working.

### Reads versus writes

Split reads from writes early. Reads can be served from caches and replicas. Writes must reach the system of record and its replicas.

| System shape | Read:write ratio (illustrative) | What it suggests |
|---|---|---|
| Social feed, catalogue, news site | 100:1 or more | Caches, read replicas, CDN |
| Chat, collaborative editing | roughly 1:1 to 10:1 | Write path and fan-out matter |
| Metrics, logs, click tracking | 1:100 or more (mostly writes) | Append-only logs, batching, compression |

The ratio shows where the risk lives. The opening click tracker is almost all writes, so a cache would not help.

## Storage, bandwidth and memory

### Storage

Storage per day = new objects per day × bytes per object.

Then multiply out the time you keep the data and the copies you keep:

Total storage = bytes per day × days retained × replication factor × overhead.

- **Replication factor**: plan for 3. Erasure-coded object stores use less raw space, but 3 is a safe default.
- **Overhead**: indexes, free space and compaction headroom; 1.3 to 2× is a reasonable illustrative allowance for databases.
- **Growth**: at 50% user growth per year, next year's daily volume is 1.5× today's. Plan one or two years ahead.

Estimate large binary objects and small metadata separately. They end up in different systems, and one is often a thousand times larger.

### Bandwidth

Bandwidth = QPS × bytes per request (or response).

Compute ingress (uploads, writes) and egress (reads) separately. Network links are sold in bits per second, so **multiply bytes by 8**.

Example: 5,000 QPS × 200 KB = 10^9 bytes per second = 1 GB/s = 8 Gbit/s. That is a strong hint to put static content behind a CDN.

### Memory and cache size

Reads concentrate on a small fraction of the data. The **80/20 rule** is a rough heuristic: about 20% of items receive about 80% of reads. Cache that hot 20% and most reads come from memory.

Cache size ≈ hot items × bytes per item × overhead.

Choose "hot items" as 20% of items read per day (the interview shortcut), everything created in the last N days (feeds, timelines) or, best, the working set measured from access logs.

Add 1.5 to 2× overhead for keys, pointers and allocator waste, then compare with a node's memory. A 30 GB hot set fits on one 64 GB node; you add replicas for availability, not capacity. A 3 TB hot set must be partitioned across many nodes.

## From load to machines

### Servers

Servers needed = peak QPS ÷ QPS one server sustains at a safe utilisation.

The denominator is the weak link. A server returning cached JSON might handle tens of thousands of requests per second; one rendering images might handle tens. In a design discussion, state an illustrative figure and say a load test must confirm it.

Then add redundancy. A common rule: survive losing one availability zone at peak, so with three zones the other two must carry the full peak.

### Concurrency with Little's Law

Little's Law connects throughput, latency and concurrency:

In-flight requests = arrival rate × average time in the system.

At 4,000 QPS and 50 ms average latency, the system holds 4,000 × 0.05 = **200 requests in flight**. That sizes worker threads, connections and pool slots. It also makes a latency regression a capacity problem: at 100 ms, concurrency doubles to 400 and pools sized for 200 start queueing.

```anim
{
  "type": "bars",
  "title": "Little's Law at 4,000 QPS",
  "unit": "requests in flight",
  "frames": [
    { "bars": [{ "label": "pool size", "value": 200 }, { "label": "at 50 ms", "value": 200 }], "caption": "4,000 QPS × 0.05 s keeps 200 requests in flight, filling a 200-slot pool." },
    { "bars": [{ "label": "pool size", "value": 200 }, { "label": "at 50 ms", "value": 200 }, { "label": "at 100 ms", "value": 400 }], "highlight": ["at 100 ms"], "caption": "At 100 ms the same traffic needs 400 slots, so 200 requests queue." }
  ]
}
```

Notice that the traffic did not change at all; only latency doubled, and the pool ran out.

### Sanity checks

- **Compare with a real system.** If a modest internal tool "needs" 500 servers, an assumption is wrong.
- **Check the units.** Bits versus bytes and per-day versus per-second cause most errors.
- **Try 10× the input.** If the design only survives your exact number, it is fragile.
- **Recompute with 86,400.** If 10^5 and 86,400 lead to different decisions, you are too close to a limit for a rough estimate.

Lab 01, "Build an estimation calculator" (labs/01-estimation-calculator), turns this chain into a Python script you can vary.

## Worked example

A photo-sharing app plans its first big launch. All assumptions are illustrative.

- **10 million DAU.**
- Each user loads the feed **20 times per day**. Each feed page shows **10 posts**, each with a **100 KB thumbnail**.
- **1 in 10 users posts one photo per day**: 1 million posts per day.
- Each photo is **2 MB**; each post has **1 KB** of metadata.
- Peak factor **3**. Replication factor **3**.

**Step 1: read traffic.** 10^7 × 20 = 2 × 10^8 feed loads per day. 2 × 10^8 ÷ 86,400 ≈ **2,315 QPS average**. Peak ≈ 3 × 2,315 ≈ **7,000 QPS**.

**Step 2: write traffic.** 10^6 posts ÷ 86,400 ≈ **11.6 writes per second average**, **about 35 per second** at peak. Read:write ratio ≈ **200:1**: read-heavy.

**Step 3: storage.**

- Photos: 10^6 × 2 MB = **2 TB per day**. Per year: 2 TB × 365 = 730 TB. With 3 copies: **about 2.2 PB per year**.
- Thumbnails: 10^6 × 100 KB = 100 GB per day, small next to originals.
- Metadata: 10^6 × 1 KB = **1 GB per day**, 365 GB per year, about **1.1 TB per year** with 3 replicas, before indexes.

Photos are about 2,000 times larger than metadata, so they belong in object storage; metadata fits a conventional replicated database.

**Step 4: bandwidth.**

- Ingress: 2 TB per day ÷ 86,400 ≈ 23 MB/s ≈ **185 Mbit/s average**, about 0.56 Gbit/s at peak.
- Egress for feed thumbnails: each feed load returns 10 × 100 KB = 1 MB. Average: 2,315 × 1 MB ≈ 2.3 GB/s ≈ **18.5 Gbit/s**. Peak: about 7 GB/s ≈ **56 Gbit/s**. Full-size photo views would add more.

Egress is 100× ingress, so thumbnails need a CDN.

**Step 5: cache.** Each feed load reads 10 metadata records: 7,000 × 10 = **70,000 record reads per second** at peak. Take the hot set as posts from the last 7 days: 7 × 10^6 × 1 KB = **7 GB**, about 14 GB with 2× overhead. One cache node holds it. At a 95% hit ratio the database sees 5% of 70,000 = **3,500 reads per second**, which a primary with a couple of read replicas can absorb. Seven days of thumbnails would be 700 GB, so they live at the CDN.

**Step 6: application servers.** Assume, illustratively, one API server sustains 1,000 feed QPS at safe utilisation (a load test must confirm it). Peak needs 7 servers. To survive losing one of three zones, two zones must hold 7, so each zone needs 4 (3.5 rounded up): **12 servers**. With one zone down, 8 servers carry 875 QPS each. At 100 ms average latency, Little's Law gives 7,000 × 0.1 = 700 requests in flight, about 88 per surviving server.

**Step 7: decisions.** Photos go to object storage, thumbnails behind a CDN, metadata into one replicated database with a small cache cluster, and about 12 stateless API servers across 3 zones. Writes at 35 per second do not need sharding yet. A few minutes of arithmetic made all five calls.

```anim
{
  "type": "table",
  "title": "The photo app estimate, step by step",
  "columns": ["quantity", "calculation", "result"],
  "frames": [
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"]], "highlight": [[0, 2]], "caption": "Ten million users loading the feed 20 times gives 2 × 10^8 loads a day." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"]], "highlight": [[1, 2]], "caption": "Divide by 86,400 seconds: about 2,315 QPS on average." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"], ["peak QPS", "2,315 × 3", "≈ 7,000"]], "highlight": [[2, 2]], "caption": "A peak factor of 3 gives about 7,000 QPS to size for." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"], ["peak QPS", "2,315 × 3", "≈ 7,000"], ["photo storage/year", "2 TB × 365 × 3", "≈ 2.2 PB"]], "highlight": [[3, 2]], "caption": "Two TB of photos a day, kept a year in 3 copies, is about 2.2 PB." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"], ["peak QPS", "2,315 × 3", "≈ 7,000"], ["photo storage/year", "2 TB × 365 × 3", "≈ 2.2 PB"], ["peak thumbnail egress", "7,000 × 1 MB × 8", "≈ 56 Gbit/s"]], "highlight": [[4, 2]], "caption": "Each feed load returns 1 MB of thumbnails, so peak egress is about 56 Gbit/s." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"], ["peak QPS", "2,315 × 3", "≈ 7,000"], ["photo storage/year", "2 TB × 365 × 3", "≈ 2.2 PB"], ["peak thumbnail egress", "7,000 × 1 MB × 8", "≈ 56 Gbit/s"], ["cache hot set", "7 × 10^6 × 1 KB × 2", "≈ 14 GB"]], "highlight": [[5, 2]], "caption": "Seven days of 1 KB metadata with 2× overhead fits in about 14 GB." },
    { "rows": [["feed loads/day", "10^7 × 20", "2 × 10^8"], ["average QPS", "2 × 10^8 ÷ 86,400", "≈ 2,315"], ["peak QPS", "2,315 × 3", "≈ 7,000"], ["photo storage/year", "2 TB × 365 × 3", "≈ 2.2 PB"], ["peak thumbnail egress", "7,000 × 1 MB × 8", "≈ 56 Gbit/s"], ["cache hot set", "7 × 10^6 × 1 KB × 2", "≈ 14 GB"], ["API servers", "4 per zone × 3 zones", "12"]], "highlight": [[6, 2]], "caption": "Two zones must carry 7 servers' load, so 3 zones of 4 make 12." }
  ]
}
```

Notice that each row reuses a result from an earlier row, so one wrong assumption shows up in every line after it.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Rough single-pass estimate (powers of ten) | Fast, easy to explain, good enough to rule designs in or out | Can be 2–3× off; hides component detail | Early design, interviews, comparing options |
| Detailed per-component model (spreadsheet or script) | Captures read/write split, growth, replication, cost | Takes longer; false precision if inputs are guesses | Budget approval, capacity planning for launch |
| Load test and measurement | Real per-server capacity and latency | Needs a working system and realistic traffic | Before launch and before big scaling steps |
| Size for peak plus headroom | Survives normal peaks and a zone loss | Idle capacity off-peak | User-facing request paths |

Failure modes:

- **Wrong peak factor.** A launch or a push notification to every user can spike far above 3×. Ask about the worst minute, not only the worst hour.
- **Aggregate fits, one key does not.** The cache fits, but one viral post takes a large share of reads. Hot keys are a partitioning problem (lesson 10).
- **Forgotten multipliers.** Replication, indexes, backups and growth each multiply storage; missing two can understate it 5× or more.
- **Invented per-server capacity.** Fleet size is only as good as that number. Treat it as a hypothesis until measured.
- **Averages hide tails.** A fleet sized on average latency can still breach a p99 target.

## Common mistakes

- **Chasing precision:** 2,314.81 QPS implies certainty you do not have. Round to one or two significant figures.
- **Hiding assumptions:** a number without inputs cannot be checked. Write each assumption down first.
- **Sizing for the average:** the system fails at its busiest hour. Apply a stated peak factor.
- **One storage number for media and metadata:** it hides that they need different systems. Estimate them separately.
- **Estimating everything:** numbers that change no decision waste time. Stop once you know which components are under pressure.
- **Bits versus bytes:** a factor-of-8 error on every bandwidth figure. Label units on every line.
- **Treating the latency table as a spec:** it is an order-of-magnitude guide. Compare options with it, then measure.

## In an interview

Estimation comes right after requirements, prompted by "How much traffic should we plan for?" or "Will this fit on one machine?", or raised by you. A strong answer states assumptions out loud and asks the interviewer to adjust them, rounds with powers of ten, covers traffic (peak, reads and writes), storage (retention, replication), bandwidth and memory, and ends each number with a consequence: "so metadata fits one database, but photos need object storage and a CDN." Spend about five minutes.

Likely follow-ups:

- **"What if traffic is 10 times higher?"** Rerun the chain and name the first component that breaks, often the write path or egress.
- **"How did you pick the peak factor?"** From the daily curve, the audience's time zones and expected events; offer a higher factor if spikes are likely.
- **"How do you know a server handles 1,000 QPS?"** You do not. It is an assumption a load test replaces; explain what each request does and why the figure is plausible.

## Practice

**Exercise 1.** A chat service has 50 million DAU. Each user sends 40 messages per day, each about 100 bytes stored. Messages are kept for 5 years with 3 replicas. Estimate average and peak write QPS (peak factor 3) and total storage.

> [!TIP]
> **Answer:** 5 × 10^7 × 40 = 2 × 10^9 messages per day ÷ 86,400 ≈ 23,000 writes per second; peak ≈ 70,000. Storage: 2 × 10^9 × 100 B = 200 GB per day; × 365 × 5 = 365 TB; × 3 replicas ≈ 1.1 PB before indexes. The write rate is the first design pressure.

**Exercise 2.** A product catalogue holds 20 million products at about 5 KB each. Reads follow an 80/20 pattern. How much cache memory do you need, and how many nodes?

> [!TIP]
> **Answer:** 2 × 10^7 × 5 KB = 100 GB total; hot 20% = 20 GB; with 1.5× overhead about 30 GB. One 64 GB node holds it. Run 2 or 3 nodes for availability, not capacity.

**Exercise 3.** A service handles 4,000 QPS at peak with an average latency of 50 ms. Each server runs 64 worker threads, and you want threads at most 60% busy. How many servers do you need?

> [!TIP]
> **Answer:** In flight = 4,000 × 0.05 s = 200. Usable threads per server = 64 × 0.6 ≈ 38. Servers = 200 ÷ 38 ≈ 5.2, so 6. At 100 ms latency, in-flight doubles to 400 and you need about 11 servers.

## Recap

- An estimate is a chain of unit conversions from stated assumptions to a decision.
- Carry powers of two (2^10 ≈ 10^3 to 2^50 ≈ 10^15) and the latency ladder as orders of magnitude.
- 86,400 seconds per day ≈ 10^5; 1 million requests per day ≈ 12 QPS.
- Size for peak QPS with a stated peak factor; split reads from writes.
- Storage = bytes per day × retention × replicas × overhead; estimate media and metadata separately.
- Bandwidth = QPS × bytes; multiply by 8 for bits per second.
- Compare the hot set (80/20 or recent data) with one node's memory.
- Little's Law (in-flight = rate × latency) links QPS, latency and pool sizes.

## Further reading

- [Peter Norvig: Teach Yourself Programming in Ten Years](https://norvig.com/21-days.html#answers): the original short table of approximate timings.
- [Jeff Dean: Designs, Lessons and Advice from Building Large Distributed Systems](https://www.cs.cornell.edu/projects/ladis2009/talks/dean-keynote-ladis2009.pdf): the keynote that popularised "numbers everyone should know".
- [Colin Scott: Latency Numbers Every Programmer Should Know](https://colin-scott.github.io/personal_website/research/interactive_latency.html): the numbers by year; later values are extrapolated estimates.
- [NIST: Prefixes for binary multiples](https://physics.nist.gov/cuu/Units/binary.html): KiB versus KB, defined.
- [Google SRE Book: Introduction](https://sre.google/sre-book/introduction/): its capacity planning section ties growth, launches and load tests to capacity.
