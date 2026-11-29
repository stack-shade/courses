---
title: "Capacity estimation for a URL shortener"
slug: 01-capacity-estimation
order: 1
stage: A
summary: "Estimate QPS, storage, cache, bandwidth and key length for a URL shortener by hand, then check every number with a small Python calculator."
level: beginner
estimatedMinutes: 45
status: draft
prerequisites: [03-back-of-the-envelope-estimation]
tools: [paper, python3]
lastReviewed: 2026-11-29
---

## Goal

You will turn a product prompt into numbers you can defend. By the end you will have:

- Average and peak read and write QPS for a URL shortener.
- Storage for five years, with and without replication.
- A first cache size and outbound bandwidth figure.
- The shortest Base62 code length that never runs out during the retention period.
- A habit: write the assumption next to every number, with units.

This lab practises the method from [Back-of-the-envelope estimation](../lessons/03-back-of-the-envelope-estimation.md). The same numbers feed the [foundation project](../projects/foundation-url-shortener/README.md) and the [URL shortener case study](../case-studies/01-url-shortener.md).

## Setup

- A sheet of paper or a plain text file. Do Part 1 by hand before you run any code.
- Python 3.10 or newer (`python3 --version`). The script uses only the standard library.
- Reference constants:
  - `1 day = 86,400 s` (round to `10^5 s` for mental math, then correct).
  - `1 year = 365 days`.
  - Decimal units: `1 KB = 10^3 B`, `1 GB = 10^9 B`, `1 TB = 10^12 B`.

The prompt: *"Design a URL shortener. Users create 100 million short links per day. Each link is read 100 times on average. Keep links for 5 years."*

## Steps

### Part 1: by hand (20 minutes)

Write each line as `quantity = formula = result (unit)`.

1. **Write the assumptions first.** Copy this table and do not change it until Part 3.

   | Assumption | Value | Why |
   |---|---|---|
   | New links per day | 100,000,000 | Given in the prompt |
   | Reads per write | 100 | Given; link traffic is read-heavy |
   | Peak-to-average ratio | 3 | Daily traffic curve plus a margin for spikes |
   | Bytes per stored record | 500 B | Long URL (~200 B) + code + owner + timestamps + index overhead |
   | Retention | 5 years | Given |
   | Replication factor | 3 | Three copies for durability |
   | Redirect response size | 500 B | 301 status line + headers |
   | Cache the hottest | 20% of one day's links | Popularity is skewed (lab 04 tests this) |

2. **Write QPS.** `100,000,000 / 86,400 s`. Mental math: `10^8 / 10^5 = 1,000`. The exact answer is about 15% higher, because 86,400 is smaller than 100,000.
3. **Read QPS.** Multiply write QPS by 100.
4. **Peak QPS.** Multiply both averages by 3. Peak is what you size servers for. Average is what you pay for over a month.
5. **Record count.** `10^8 links/day × 365 days × 5 years`.
6. **Raw storage.** Record count × 500 B. Convert to TB.
7. **Replicated storage.** Raw × 3.
8. **Cache size.** `10^8 × 0.20 × 500 B`.
9. **Egress bandwidth.** Read QPS × 500 B × 8 bits. Convert to Gbit/s.
10. **Code length.** Find the smallest `k` with `62^k ≥ record count`. Use `62^6 ≈ 5.7 × 10^10` and `62^7 ≈ 3.5 × 10^12`.

### Part 2: check with code (10 minutes)

Save this as `capacity.py` and run `python3 capacity.py`.

```python
"""Capacity calculator for a URL shortener (Lab 01)."""
from dataclasses import dataclass

SECONDS_PER_DAY = 86_400
DAYS_PER_YEAR = 365


@dataclass
class Assumptions:
    new_urls_per_day: int = 100_000_000      # writes/day
    read_write_ratio: int = 100              # reads per write
    peak_factor: float = 3.0                 # peak QPS / average QPS
    bytes_per_record: int = 500              # long URL + code + metadata + index overhead
    retention_years: int = 5
    replication_factor: int = 3
    cache_fraction_of_daily_reads: float = 0.20   # cache the hottest 20% of a day's distinct URLs
    response_bytes: int = 500                # 301 response with headers
    code_alphabet: int = 62                  # [0-9a-zA-Z]


def human_bytes(n: float) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if n < 1000:
            return f"{n:,.2f} {unit}"
        n /= 1000
    return f"{n:,.2f} EB"


def code_length_needed(total_codes: int, alphabet: int) -> int:
    length = 1
    while alphabet ** length < total_codes:
        length += 1
    return length


def estimate(a: Assumptions) -> None:
    writes_per_s = a.new_urls_per_day / SECONDS_PER_DAY
    reads_per_day = a.new_urls_per_day * a.read_write_ratio
    reads_per_s = reads_per_day / SECONDS_PER_DAY
    total_records = a.new_urls_per_day * DAYS_PER_YEAR * a.retention_years
    raw_storage = total_records * a.bytes_per_record
    replicated = raw_storage * a.replication_factor
    # Cache sizing: 20% of the distinct URLs read in a day (assume reads hit ~ the day's new URLs worth of distinct keys).
    cache_bytes = a.new_urls_per_day * a.cache_fraction_of_daily_reads * a.bytes_per_record
    egress_bps = reads_per_s * a.response_bytes * 8
    ingress_bps = writes_per_s * a.bytes_per_record * 8
    code_len = code_length_needed(total_records, a.code_alphabet)

    rows = [
        ("Write QPS (avg)", f"{writes_per_s:,.0f} req/s"),
        ("Write QPS (peak)", f"{writes_per_s * a.peak_factor:,.0f} req/s"),
        ("Read QPS (avg)", f"{reads_per_s:,.0f} req/s"),
        ("Read QPS (peak)", f"{reads_per_s * a.peak_factor:,.0f} req/s"),
        ("Records over retention", f"{total_records:,}"),
        ("Raw storage", human_bytes(raw_storage)),
        (f"Storage x{a.replication_factor} replicas", human_bytes(replicated)),
        ("Cache (hot 20% of a day)", human_bytes(cache_bytes)),
        ("Ingress bandwidth (avg)", f"{ingress_bps / 1e6:,.1f} Mbit/s"),
        ("Egress bandwidth (avg)", f"{egress_bps / 1e9:,.2f} Gbit/s"),
        ("Base62 code length", f"{code_len} chars ({a.code_alphabet}^{code_len} = {a.code_alphabet ** code_len:,} codes)"),
    ]
    width = max(len(r[0]) for r in rows)
    for name, value in rows:
        print(f"{name:<{width}}  {value}")


if __name__ == "__main__":
    estimate(Assumptions())
```

Compare each line to your Part 1 answer. If any number differs by more than 20%, find the step where you dropped a factor of 10 or a unit.

### Part 3: change one assumption at a time (15 minutes)

Edit the `Assumptions` defaults or call `estimate(Assumptions(...))` with overrides. Run each scenario and note which outputs move.

1. Reads per write = 1,000 (a viral product).
2. Bytes per record = 2,000 (you store click analytics in the same row).
3. Retention = 10 years.
4. Peak factor = 10 (a marketing push sends one burst of traffic).

## Expected results

Part 2 prints exactly this. The script has no randomness, so the output does not change between runs.

```text
Write QPS (avg)           1,157 req/s
Write QPS (peak)          3,472 req/s
Read QPS (avg)            115,741 req/s
Read QPS (peak)           347,222 req/s
Records over retention    182,500,000,000
Raw storage               91.25 TB
Storage x3 replicas       273.75 TB
Cache (hot 20% of a day)  10.00 GB
Ingress bandwidth (avg)   4.6 Mbit/s
Egress bandwidth (avg)    0.46 Gbit/s
Base62 code length        7 chars (62^7 = 3,521,614,606,208 codes)
```

Your hand estimates are good if they fall in these ranges:

| Quantity | Acceptable hand estimate |
|---|---|
| Write QPS (avg) | 1,000 to 1,200 req/s |
| Read QPS (peak) | 300,000 to 350,000 req/s |
| Raw storage, 5 years | 90 to 100 TB |
| Cache | 10 GB |
| Code length | 7 characters |

Part 3 effects:

- 1,000 reads per write: read QPS rises to about 1.16 million req/s on average. Egress rises to about 4.6 Gbit/s. Storage does not change.
- 2,000 B records: storage becomes 365 TB raw and 1,095 TB replicated. The cache becomes 40 GB.
- 10 years: storage doubles. Code length stays 7, because `62^7 ≈ 3.5 × 10^12` is still larger than `3.65 × 10^11` records.
- Peak factor 10: peak read QPS is about 1.16 million req/s. Average QPS, storage and monthly cost do not change.

## Break it

Try each of these and explain what goes wrong:

1. Set `code_alphabet = 10` (digits only). The code length jumps to 12 characters. Short links stop being short.
2. Divide by `3,600` instead of `86,400` in `writes_per_s`. Every QPS number is 24 times too high. This is the most common estimation bug, so learn what the wrong answer looks like.
3. Change `human_bytes` to divide by 1,024. Raw storage shows about 83 TB. Neither number is wrong, but you must say which unit you use. This course uses decimal units.
4. Set `replication_factor = 1` and argue for it. What do you lose? Think about disk failure and maintenance windows.

## Reflection

- Which single assumption has the largest effect on cost? Which one has the largest effect on server count?
- Read QPS is about 100 times write QPS. What does that suggest about where to put effort: the write path or the read path?
- 10 GB of cache fits in one server's memory. Does that mean you need only one cache server? Think about availability and network bandwidth per node.
- Peak egress is about 1.4 Gbit/s. One modern server NIC handles 10 to 25 Gbit/s. Is bandwidth a bottleneck here?

## Solution notes

- `100,000,000 / 86,400 = 1,157.4 req/s`. The mental shortcut `10^8 / 10^5 = 1,000` is within 14%. That is close enough for a first pass. State that you rounded.
- Records: `10^8 × 365 × 5 = 1.825 × 10^11`. At 500 B each that is `9.125 × 10^13 B = 91.25 TB`. With three replicas it is 273.75 TB, before compression and before indexes larger than the 500 B allowance.
- Code length: `62^6 = 56,800,235,584 ≈ 5.7 × 10^10`. That is less than `1.8 × 10^11`, so 6 characters runs out in under two years. `62^7 ≈ 3.5 × 10^12` gives about 19 times headroom.
- Cache: 10 GB holds the hottest 20 million links. Lab 04 shows why a small hot set can serve most reads when popularity is skewed.
- Egress: `115,741 req/s × 500 B × 8 = 463 Mbit/s` on average and about 1.4 Gbit/s at peak. The read path is CPU- and lookup-bound, not bandwidth-bound.
- The main lesson: the numbers decide the design. Peak read QPS of about 350,000 req/s tells you that reads must be served from memory (cache or CDN), not from disk on every request. Storage of about 270 TB tells you that the data does not fit on one machine. You will need partitioning ([Replication and partitioning](../lessons/12-replication-and-partitioning.md)).
