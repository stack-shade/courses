---
theme: default
title: "Back-of-the-envelope estimation"
info: "StackShade · System Design · Lesson 03"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/03-back-of-the-envelope-estimation.md
---

# Back-of-the-envelope estimation

The right order of magnitude, in five minutes

StackShade · System Design · Lesson 03

<!-- Say: Estimation does not give exact numbers. It gives the right order of magnitude fast, so you can rule out designs that are far too small or far too large. -->

---

# Five minutes ends an hour of argument

2M daily users × 0.5 comments × 300 B

<v-clicks>

- `1,000,000 × 300 B = 300 MB/day`
- ≈ 110 GB/year before replication
- ≈ 12 writes/s

</v-clicks>

One database. Not a 12-node cluster.

<!-- Say: Being within a factor of two or three is fine. Being off by a hundred is a design error. -->

---

# The pipeline

```mermaid
flowchart LR
    A[Assumptions] --> B[Requests/day]
    B --> C[Avg QPS]
    C --> D[Peak QPS]
    B --> F[Storage]
    D --> G[Bandwidth]
    D --> H[Servers]
    F --> I{Sanity check}
    G --> I
    H --> I
    I -->|fails| A
```

<!-- Say: Every number flows from a few assumptions at the top. When a sanity check fails, fix the assumption, not the result. -->

---

# QPS

```
requests/day = DAU × actions per user
average QPS  = requests/day ÷ 86,400
peak QPS     = average × peak factor (2-3x, more for events)
```

Shortcut: **1 million/day ≈ 12 QPS**

<!-- Say: A day is eighty-six thousand four hundred seconds. Round to ten to the five for mental math, which underestimates QPS by about fourteen percent. Always design for peak. -->

---

# Read/write ratio

- 100:1 read-heavy → caches, read replicas
- Write-heavy (metrics) → append-optimized storage, batching, partitions

Often the single most important early number.

<!-- Say: Before anything else, separate reads from writes. The ratio points you toward the right building blocks. -->

---

# Storage

```
raw       = writes/day × bytes/record × retention days
indexes   = raw × (1 + index overhead)   (20-100%)
stored    = indexes × replication factor (often 3)
```

Keep blobs separate from metadata.

<!-- Say: Size records from their fields. Then add indexes and replication. A two megabyte photo and its three hundred byte row belong in different stores. -->

---

# Bandwidth and growth

- `egress = read QPS × response size`; **× 8 for bits**
- 10 Gbit/s NIC = 1.25 GB/s
- 5%/month: `1.05^12 ≈ 1.80x` per year
- 10%/month: `1.10^12 ≈ 3.14x` per year

<!-- Say: Links are rated in bits, storage in bytes. Mixing them is the most common estimation bug. Growth compounds quickly. -->

---

# Powers of two and ten

| 2^n | ≈ 10^m | Unit |
|---|---|---|
| 2^10 = 1,024 | 10^3 | KiB / KB |
| 2^20 | 10^6 | MiB / MB |
| 2^30 | 10^9 | GiB / GB |
| 2^40 | 10^12 | TiB / TB |

Day ≈ 10^5 s · Month ≈ 2.6 × 10^6 s · Year ≈ 3.15 × 10^7 s

<!-- Say: We use decimal units unless stated. The binary gap is about two percent at kilobytes and ten percent at terabytes. -->

---

# Latency ratios to remember

| Operation | Order |
|---|---|
| Main memory reference | ~100 ns |
| NVMe random read | ~20-100 µs |
| Same-DC round trip | ~500 µs |
| HDD seek | ~2-10 ms |
| US ↔ Europe round trip | ~80-150 ms |

Fiber: ~1 ms RTT per 100 km.

<!-- Say: These come from Jeff Dean's numbers and Colin Scott's updated version. Memorize the ratios, not the digits. And no software beats the speed of light in fiber. -->

---

# Worked example: rates

URL shortener: 500,000 links/day, 100M redirects/day, peak 3x

<v-clicks>

- Writes: `500,000 ÷ 86,400 ≈ 5.79/s` → peak 17.4/s
- Reads: `100,000,000 ÷ 86,400 ≈ 1,157/s` → peak 3,472/s
- Ratio 200:1

</v-clicks>

<!-- Say: Writes are trivial. Reads are strongly dominant. That points straight at caching. -->

---

# Worked example: storage

5 years: `500,000 × 365 × 5 = 912,500,000 links`

| Step | Result |
|---|---|
| × 250 B | 228.1 GB |
| + 30% indexes | 296.6 GB |
| × 3 replicas | ≈ 0.9 TB |

<!-- Say: Under a terabyte across five years, including replicas. No sharding needed for size. -->

---

# Find the dominant term

Raw click events at 100 B each:

- `10^8 × 100 B = 10 GB/day`
- `3.65 TB/year`, ≈ 11 TB with 3 replicas

> 10x the link table every year → aggregate per hour, or move to object storage

<!-- Say: Always find the term that dwarfs the rest. Here it is click logs, not links. That one observation changes the design. -->

---

# Bandwidth, cache, code space

- Peak egress: `3,472 × 500 B ≈ 13.9 Mbit/s` (tiny)
- Hot cache: `2,000,000 × 250 B = 500 MB` (fits in RAM)
- `62^7 ≈ 3.5 × 10^12` codes; 5 years uses 0.026%
- Servers at 1,000 req/s each: 4 + 1 spare

<!-- Say: Bandwidth is not a constraint. The cache fits on one node. Collisions are rare. And the server count is an assumption we must benchmark. -->

---

# Sanity checks

<v-clicks>

- Units on every number; bits vs bytes
- Divide back per user
- Fits a NIC? Fits in RAM? Fits one disk?
- Compare with known systems
- Which term dominates?

</v-clicks>

<!-- Say: If one user generates forty gigabytes of metadata a day, something upstream is wrong. Go fix the assumption. -->

---

# Common mistakes

- Bits vs bytes, MB vs MiB
- DAU vs MAU confusion
- No peak, no replication, no indexes
- Launch day only, no retention or growth
- Six significant figures
- "One server does N QPS" as fact

<!-- Say: Two or three significant figures are enough. And replace per-server capacity assumptions with your own benchmarks. -->

---

# Recap

- Explicit assumptions → simple arithmetic → sanity checks
- `QPS = requests/day ÷ 86,400`; design for peak
- Storage × retention × indexes × replicas
- Bandwidth × 8; latency ratios; ~1 ms per 100 km
- Find the dominant term

<!-- Say: With this, you can size any design in minutes. -->

---

# Next: Internet fundamentals

Where round trips come from.

[Lesson 04 →](../lessons/04-internet-fundamentals.md) · [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md)

<!-- Say: Practice in lab one. Then in lesson four we follow a request through DNS, TCP, TLS and HTTP and count every round trip. -->
