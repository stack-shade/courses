---
title: "Build an estimation calculator"
slug: "01-estimation-calculator"
number: 1
afterLesson: "03-back-of-the-envelope-estimation"
summary: "Turn product assumptions into QPS, bandwidth, storage, cache size and server count, then find out which assumption moves the answer most."
estimatedMinutes: 30
status: "review"
---

## Goal

Estimation is a chain of multiplications. Each link is an assumption, and one wrong link can make the final number wrong by 10× or more. In this lab you run a small calculator that shows its arithmetic on every line. Then you change the inputs on purpose to learn three things:

- which quantities follow from which assumptions;
- how much each assumption moves the answer (the sensitivity table);
- which mistakes cause the biggest errors: ignoring peaks, ignoring replication, and caching the wrong thing.

It follows [Back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

```mermaid
flowchart LR
    A["DAU x actions"] --> B["Writes per day"]
    B --> C["Average QPS"]
    C --> D["Peak QPS"]
    D --> E["Server count"]
    B --> F["Storage per day"]
    F --> G["Total storage"]
    C --> H["Bandwidth"]
    C --> I["Cache size"]
```

Every output in the calculator comes from one path in this chain. When an answer looks wrong, walk back along its arrows.

## Setup

You need Python 3.10 or newer. The lab uses the standard library only, so there is nothing to install.

```bash
cd courses/system-design/labs/01-estimation-calculator
python3 --version
python3 estimate.py --help
```

The script is `estimate.py`. It has three presets: `url-shortener` (the default), `chat` and `photo-feed`. Every preset value is an illustrative assumption, not a measurement of a real product. Any flag overrides one preset value. Sizes use decimal units (1 KB = 1,000 bytes), and bandwidth is shown in bits per second because network links are sold that way.

## Steps

1. **Run the default estimate.** It models a URL shortener with 100 million daily active users, 0.1 new links per user per day, 100 reads per write and 500-byte records.

   ```bash
   python3 estimate.py
   ```

   Expected output (real run):

   ```text
   Preset: url-shortener (illustrative assumptions; override with flags)

   Quantity             Arithmetic                   Result
   -------------------  ---------------------------  --------------
   Writes per day       100,000,000 DAU x 0.1        10,000,000
   Average write QPS    writes/day / 86,400 s        116 /s
   Average read QPS     write QPS x 100              11,574 /s
   Peak total QPS       (reads + writes) x 3         35,069 /s
   Ingress bandwidth    write QPS x 500.0 B          463.0 kbit/s
   Egress bandwidth     read QPS x 500.0 B           46.3 Mbit/s
   New data per day     writes/day x 500.0 B         5.0 GB
   Total storage        day x 365 x 5 y x 3 copies   27.4 TB
   Cache for hot set    one day of reads x 20%       100.0 GB
   App servers at peak  peak / (2,000 x 50% usable)  36
   ```

   Check two lines by hand. 10,000,000 / 86,400 ≈ 116 writes per second. 5 GB per day × 365 × 5 years × 3 copies ≈ 27.4 TB. Notice what is small here: bandwidth (46 Mbit/s fits on one network card) and storage (27 TB fits on a few machines). The hard number is the 35,000 peak QPS of reads, so the design should center on read latency and caching.

2. **Change the shape of the workload.** A chat system has far more writes per user and a lower read ratio.

   ```bash
   python3 estimate.py --preset chat
   ```

   Expected output (abridged):

   ```text
   Average write QPS    writes/day / 86,400 s        23,148 /s
   Average read QPS     write QPS x 5                115,741 /s
   Peak total QPS       (reads + writes) x 4         555,556 /s
   Total storage        day x 365 x 2 y x 3 copies   876.0 TB
   App servers at peak  peak / (5,000 x 50% usable)  223
   ```

   The write rate is now 200× the shortener's. Writes cannot be cached away, so this design needs a write path that partitions well (see lessons 10 and 14).

3. **Try a media-heavy workload.** Photos are large, so the bottleneck moves.

   ```bash
   python3 estimate.py --preset photo-feed
   ```

   Expected output (abridged):

   ```text
   Ingress bandwidth    write QPS x 2.0 MB           1.9 Gbit/s
   Egress bandwidth     read QPS x 300.0 KB          13.9 Gbit/s
   New data per day     writes/day x 2.0 MB          20.0 TB
   Total storage        day x 365 x 10 y x 3 copies  219.0 PB
   Cache for hot set    one day of reads x 10%       15.0 TB
   App servers at peak  peak / (1,000 x 50% usable)  36
   ```

   The write count is the same as the shortener (10 million per day), and the server count is the same too. Storage and egress grew by roughly 8,000× and 300×. This design is about blob storage and a CDN, not about application servers.

4. **Find the input that matters most.** The sensitivity table doubles one input at a time and shows how much each output moves.

   ```bash
   python3 estimate.py --sensitivity
   ```

   Expected output (abridged):

   ```text
   Sensitivity: effect of doubling one input (x = multiple of baseline)
   Input doubled       peak QPS   egress  storage   cache  servers
   dau                    2.00x    2.00x    2.00x   2.00x    1.97x
   writes_per_user        2.00x    2.00x    2.00x   2.00x    1.97x
   read_write_ratio       1.99x    2.00x    1.00x   2.00x    1.94x
   object_bytes           1.00x    1.00x    2.00x   1.00x    1.00x
   response_bytes         1.00x    2.00x    1.00x   2.00x    1.00x
   retention_years        1.00x    1.00x    2.00x   1.00x    1.00x
   peak_factor            2.00x    1.00x    1.00x   1.00x    1.97x
   hot_fraction           1.00x    1.00x    1.00x   2.00x    1.00x
   ```

   Read the table by row. User count and actions per user move everything. The others move one or two outputs each. When you present an estimate, say which assumptions sit in the top rows, because those are the ones worth checking with real data.

## Break it

1. **Ignore the peak and the headroom.** Many first estimates divide average QPS by per-server capacity and stop there.

   ```bash
   python3 estimate.py --peak-factor 1 --headroom 0
   ```

   ```text
   App servers at peak  peak / (2,000 x 100% usable)  6
   ```

   Six servers instead of 36. That fleet runs at 100% utilization on an average day and falls over at the daily peak. Queueing theory says latency rises steeply as utilization nears 100%, which is why the default keeps 50% headroom.

2. **Forget replication and retention.** Storage is the product of four numbers, and people often drop two.

   ```bash
   python3 estimate.py --preset photo-feed --replication 1 --retention-years 1
   ```

   ```text
   Total storage        day x 365 x 1 y x 1 copies   7.3 PB
   ```

   The real requirement in step 3 was 219 PB, 30× larger. Storage cost, rebalancing time and backup plans all scale with the larger number.

3. **Make the cache assumption honest.** The default photo-feed estimate says 15 TB of cache, which is far more RAM than a small cache cluster holds. Try a smaller hot set.

   ```bash
   python3 estimate.py --preset photo-feed --hot-fraction 0.01
   ```

   ```text
   Cache for hot set    one day of reads x 1%        1.5 TB
   ```

   Even 1% is 1.5 TB. The lesson is not "pick a smaller number until it fits". It is that large media belongs in a CDN and blob storage, and the in-memory cache should hold metadata (a few hundred bytes per photo) instead.

## Questions

1. In step 1, which single number would you verify first with real traffic data, and why?
2. The chat preset needs 223 servers at peak. What would change if one server could handle 20,000 QPS instead of 5,000? What would not change?
3. Why does doubling `read_write_ratio` move peak QPS by 1.99× and not exactly 2×?
4. The default cache estimate takes 20% of one day's reads. When is that a bad approximation?
5. Add a flag for average object compression (for example 0.5). Which outputs should it change?

## Solution notes

1. The reads per write and the peak factor. Together they decide the peak read QPS, which drives the cache and server design. User counts are usually known from the product. Read ratios and peaks are guesses until measured.
2. Servers drop to 223 × 5,000 / 20,000 ≈ 56. Storage, bandwidth and cache size do not change. A faster server only fixes the compute line, which is why you should find the real bottleneck first.
3. Peak QPS is (reads + writes) × peak factor. Doubling the ratio doubles reads but not writes, so the total grows by slightly less than 2×.
4. When the access pattern is not skewed (most items read about equally), the hot 20% does not serve most reads, and the hit ratio is low. It also fails when items are large (photos, videos): the hot set may fit a CDN, not RAM. [Lab 02](../02-cache-hit-ratio/README.md) measures hit ratio against cache size directly.
5. Storage per day, total storage, ingress and egress (if responses are compressed too). It should not change QPS, server count or the number of cached items. It changes cache bytes only if the cache stores compressed values.

A good habit from this lab: write every estimate as a table with an arithmetic column, round the inputs, and name the two assumptions that dominate the result.
