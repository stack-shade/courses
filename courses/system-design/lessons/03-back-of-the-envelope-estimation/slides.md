---
title: "Back-of-the-envelope estimation"
subtitle: "System Design, lesson 3"
---

<!-- layout: title -->
# Back-of-the-envelope estimation
QPS, storage, bandwidth and memory in five minutes

???
In this lesson we learn to estimate load fast enough to guide a design. We will not aim for precision. We will aim for numbers that tell us which designs are impossible and which component needs attention.

---

<!-- layout: numbers -->
# One table, one machine?
- **5 million** daily active users
- **10^9 events/day** at 200 events per user
- **~35,000 writes/s** at a 3× peak
- **~73 TB/year** at 200 bytes per event

???
A team wants to store every click in one relational table on one machine. Two minutes of arithmetic gives a billion events a day, about thirty-five thousand writes per second at peak, and seventy-three terabytes a year before replication. That kills the plan before anyone writes code.

---

<!-- layout: statement -->
# An estimate exists to change a decision
If a number changes nothing you build, stop calculating.

???
Estimates are not predictions. They are rough enough to be wrong by two or three times and still useful. What matters is that every number ends in a consequence: this fits on one node, this needs a CDN, this needs sharding.

---

<!-- layout: diagram -->
# A chain of unit conversions
```mermaid
flowchart LR
  A["Assumptions"] --> B["Requests per day"]
  B --> C["Peak QPS"]
  B --> D["Bytes per day"]
  C --> E["Servers and bandwidth"]
  D --> F["Storage and cache"]
  E --> G["Decision"]
  F --> G
```
Every arrow is one multiplication or division you can say out loud.

???
Think of an estimate as a chain. You start from stated assumptions about users and behaviour, and each step applies one factor. Because each step is explicit, anyone who disagrees can point at the exact assumption to change.

---

<!-- layout: bullets -->
# Powers of two to carry
- **2^10 ≈ 10^3**: kilo, KiB
- **2^20 ≈ 10^6**: mega, MiB
- **2^30 ≈ 10^9**: giga, GiB
- **2^40 ≈ 10^12** tera; **2^50 ≈ 10^15** peta
- **2^32 ≈ 4.3 billion**: use 64-bit IDs beyond that

???
Because two to the ten is about a thousand, every ten steps of the exponent is roughly a factor of a thousand. A gibibyte is about seven percent bigger than a gigabyte, and for estimates we ignore that. Remember that thirty-two bits run out a little above four billion.

---

<!-- layout: numbers -->
# The latency ladder (order of magnitude)
- **~100 ns** main memory reference
- **~20–100 µs** random NVMe SSD read
- **~0.1–0.5 ms** round trip in one data centre
- **~70–150 ms** round trip across an ocean

???
These are order-of-magnitude figures for roughly 2026 server hardware, adapted from Jeff Dean's and Peter Norvig's classic tables. Real values depend on your hardware, so measure before you size anything that matters. The pattern is what to remember: each tier is one to three orders of magnitude slower than the one above.

---

<!-- layout: bullets -->
# What the ladder tells you
- Memory beats SSD and network by **~1,000×**: caches pay off
- **Sequential beats random**: storage engines are built on this
- Fibre adds **~1 ms per 100 km** of round trip
- Distance cannot be optimised away; move data closer instead

???
Three lessons fall out of the ladder. Caches work because memory is about a thousand times faster than the next tier. Sequential reads are far cheaper than random ones. And light in fibre gives you roughly one millisecond of round trip per hundred kilometres, which no code change can remove.

---

<!-- layout: numbers -->
# Time shortcuts
- **86,400 s/day ≈ 10^5** (results come out ~14% low)
- **1 million/day ≈ 12 QPS**
- **1 billion/day ≈ 12,000 QPS**
- **~3 × 10^7** seconds per year

???
These conversions do most of the work. Dividing by ten to the five is easy in your head, and it underestimates by about fourteen percent, which is fine for most decisions. The single most useful shortcut is that a million per day is about twelve per second.

---

<!-- layout: diagram -->
# From users to peak QPS
```mermaid
flowchart TD
  A["DAU"] --> B["x actions per user"]
  B --> C["/ 86,400 s"]
  C --> D["Average QPS"]
  D --> E["x peak factor"]
  E --> F["Peak QPS"]
```
Size for the peak, never the average.

???
Start from people, because product teams know users better than QPS. Multiply by actions per user, divide by seconds per day, then multiply by a peak factor. Two to three times is a common illustrative factor for an audience in a few time zones, and launches can spike to ten times or more.

---

<!-- layout: compare -->
# Reads and writes scale differently
## Read-heavy (100:1 or more)
- Feeds, catalogues, news
- Caches and read replicas help
- CDN for static content
## Write-heavy (mostly writes)
- Metrics, logs, click tracking
- Caches do not help
- Append-only logs and batching

???
Split traffic into reads and writes early, because they land on different components. Reads can be absorbed by caches and replicas. Writes must reach the system of record, so a write-heavy system needs a different design entirely.

---

<!-- layout: code -->
# The chain as code
```python
dau = 10_000_000
reads_per_user = 20
posts_per_day = 1_000_000
photo_bytes = 2_000_000
avg_read_qps = dau * reads_per_user / 86_400
peak_read_qps = avg_read_qps * 3
storage_per_year = posts_per_day * photo_bytes * 365 * 3
print(f"avg read QPS  {avg_read_qps:,.0f}")
print(f"peak read QPS {peak_read_qps:,.0f}")
print(f"storage/year  {storage_per_year / 1e15:.1f} PB")
```

???
Here is the whole chain for a photo app in ten lines of Python. It prints about two thousand three hundred average QPS, about seven thousand at peak, and two point two petabytes of photos per year with three copies. Lab one builds a fuller version of this calculator.

---

<!-- layout: bullets -->
# Storage, bandwidth, memory
- Storage = bytes/day × retention × **replicas** × overhead
- Estimate **media and metadata separately**
- Bandwidth = QPS × bytes, then **× 8** for bits
- Cache = hot set × item size × **1.5–2** overhead

???
Storage needs every multiplier: retention, replicas and overhead for indexes. Keep media and metadata apart, because they end up in different systems. For bandwidth, remember links are sold in bits, so multiply bytes by eight. For memory, estimate the hot set, often twenty percent of items or recent data, and add overhead.

---

<!-- layout: bullets -->
# From load to machines
- Servers = peak QPS ÷ **measured** per-server QPS
- Survive one zone loss: remaining zones carry the peak
- **Little's Law**: in flight = QPS × latency
- 4,000 QPS × 50 ms = **200** requests in flight

???
Fleet size depends on the per-server number, which must come from a load test, not a guess. Add enough servers to survive losing a zone. Little's Law tells you how many requests are in flight, which sizes thread pools and connection pools, and it shows why a latency regression is also a capacity problem.

---

<!-- layout: anim -->
# Latency is a capacity problem
```anim
{
  "type": "bars",
  "title": "Little's Law at 4,000 QPS",
  "unit": "requests in flight",
  "frames": [
    { "bars": [{ "label": "pool size", "value": 200 }, { "label": "at 50 ms", "value": 200 }], "caption": "At 50 ms, 200 requests are in flight." },
    { "bars": [{ "label": "pool size", "value": 200 }, { "label": "at 50 ms", "value": 200 }, { "label": "at 100 ms", "value": 400 }], "highlight": ["at 100 ms"], "caption": "At 100 ms, 400 are in flight and 200 queue." }
  ]
}
```
In flight = arrival rate × time in the system.

???
Little's Law says requests in flight equal the arrival rate times the time each one spends in the system. At four thousand requests per second and fifty milliseconds, that is two hundred, which fills a two-hundred-slot pool exactly. If latency doubles to one hundred milliseconds, you need four hundred slots. Nothing about the traffic changed, yet half the requests now wait in a queue.

---

<!-- layout: numbers -->
# Worked example: photo app
- **~7,000 QPS** peak feed reads
- **~2.2 PB/year** of photos with 3 copies
- **~56 Gbit/s** peak thumbnail egress
- **~7 GB** metadata hot set

???
For ten million users, the photo app peaks near seven thousand reads per second. Photos dominate storage and belong in object storage. Thumbnail egress near fifty-six gigabits per second means a CDN is required. The metadata hot set fits on one cache node, and writes at thirty-five per second need no sharding yet.

---

<!-- layout: anim -->
# Worked example: sizing the fleet
```anim
{
  "type": "table",
  "title": "From peak QPS to servers",
  "columns": ["step", "value"],
  "frames": [
    { "rows": [["peak QPS", "7,000"]], "highlight": [[0, 1]], "caption": "Start from the peak, not the average." },
    { "rows": [["peak QPS", "7,000"], ["per server (assumed)", "1,000"]], "highlight": [[1, 1]], "caption": "Assume 1,000 QPS per server until a load test confirms it." },
    { "rows": [["peak QPS", "7,000"], ["per server (assumed)", "1,000"], ["servers for peak", "7"]], "highlight": [[2, 1]], "caption": "Seven servers carry the peak." },
    { "rows": [["peak QPS", "7,000"], ["per server (assumed)", "1,000"], ["servers for peak", "7"], ["per zone (2 carry 7)", "4"]], "highlight": [[3, 1]], "caption": "Two surviving zones must hold 7, so each zone needs 4." },
    { "rows": [["peak QPS", "7,000"], ["per server (assumed)", "1,000"], ["servers for peak", "7"], ["per zone (2 carry 7)", "4"], ["total, 3 zones", "12"]], "highlight": [[4, 1]], "caption": "Three zones of 4 gives 12 servers." }
  ]
}
```
Size for the peak and for a lost zone.

???
Start from the peak of seven thousand requests per second. With an assumed thousand per server, seven servers carry it. To survive losing one of three zones, the other two must hold seven servers between them, so each zone gets four, three and a half rounded up. That is twelve servers, and with a zone down each survivor handles about eight hundred seventy-five requests per second.

---

<!-- layout: bullets -->
# Sanity checks before you trust it
- Compare with a real system you know
- Check units: **bits vs bytes**, per day vs per second
- Try **10×** the input; find what breaks first
- Recompute with 86,400 if you are near a limit

???
Before trusting an estimate, test it. If a small internal tool needs five hundred servers, an assumption is wrong. Most errors are unit errors. And if the decision flips when you use the exact divisor, you are too close to a limit for a rough estimate.

---

<!-- layout: quiz -->
# 2,000 QPS at 150 ms average latency: how many requests in flight?
- About 13
- About 150
- About 300 (correct)
- About 3,000

???
Apply Little's Law: two thousand per second times zero point one five seconds is three hundred. If you picked thirteen, you divided instead of multiplied. This number sizes your pools.

---

<!-- layout: recap -->
# Recap
- Estimates are unit-conversion chains that end in decisions
- Carry powers of two and the latency ladder as orders of magnitude
- 1 million/day ≈ 12 QPS; size for peak, split reads and writes
- Multiply storage by retention, replicas and overhead
- Little's Law links QPS, latency and concurrency

???
That is back-of-the-envelope estimation. State assumptions, round with powers of ten, size for the peak, and end every number with a design consequence. Next, we follow a single request across the network, hop by hop.
