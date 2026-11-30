#!/usr/bin/env python3
"""Cache hit ratio and stampede simulator.

Simulates read traffic with Zipf-distributed keys hitting an LRU cache with a
TTL in front of a database. Time is simulated (no real sleeping), so a
60-second run finishes in about a second.

Usage:
    python3 cache_sim.py                         # one run with defaults
    python3 cache_sim.py --sweep                 # hit ratio vs cache size and skew
    python3 cache_sim.py --protection none       # Break it: stampede on hot keys
    python3 cache_sim.py --warm-start --ttl-jitter 0 --protection none
    python3 cache_sim.py --protection early      # probabilistic early refresh

Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import bisect
import itertools
import math
import random
from collections import OrderedDict


def zipf_cum_weights(n: int, s: float) -> list[float]:
    """Cumulative weights for P(rank k) proportional to 1 / k**s."""
    return list(itertools.accumulate(1.0 / (k ** s) for k in range(1, n + 1)))


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, int(math.ceil(p / 100 * len(sorted_values))) - 1)
    return sorted_values[max(0, idx)]


def simulate(keys: int = 100_000, zipf: float = 1.0, capacity: int = 10_000,
             ttl_s: float = 10.0, ttl_jitter: float = 0.1, rate: float = 2_000,
             duration_s: float = 60.0, db_ms: float = 100.0, db_capacity: int = 100,
             protection: str = "coalesce", beta: float = 1.0, warm_start: bool = False,
             seed: int = 1) -> dict:
    """Run one simulation and return its metrics.

    protection:
      none      every miss sends its own query to the database
      coalesce  one in-flight query per key; other misses wait for it (single-flight)
      early     coalesce, plus probabilistic early refresh before expiry (XFetch)
    The database slows down when overloaded: latency = db_ms * max(1, inflight / db_capacity).
    """
    rng = random.Random(seed)
    cum = zipf_cum_weights(keys, zipf)
    total = cum[-1]
    cache: OrderedDict[int, float] = OrderedDict()  # key -> expires_at (seconds)
    inflight: dict[int, float] = {}                   # key -> time the load completes
    pending: list[tuple[float, int]] = []             # sorted (finish_time, key)
    db_queries = 0
    db_per_second: dict[int, int] = {}
    peak_inflight = 0
    hits = misses = coalesced = duplicates = 0
    loading: dict[int, int] = {}                     # key -> queries currently running for it
    latencies: list[float] = []

    def expiry(now: float) -> float:
        return now + ttl_s * (1 + rng.uniform(-ttl_jitter, ttl_jitter))

    def put(key: int, now: float) -> None:
        cache[key] = expiry(now)
        cache.move_to_end(key)
        while len(cache) > capacity:
            cache.popitem(last=False)

    if warm_start:
        # Fill the cache with the hottest keys at t=0, as a deploy or cache flush refill might.
        for k in range(min(capacity, keys), 0, -1):
            put(k, 0.0)

    def start_query(key: int, now: float) -> float:
        nonlocal db_queries, peak_inflight, duplicates
        db_queries += 1
        if loading.get(key, 0) > 0:
            duplicates += 1  # a query for this key is already running: wasted work
        loading[key] = loading.get(key, 0) + 1
        sec = int(now)
        db_per_second[sec] = db_per_second.get(sec, 0) + 1
        load = len(pending) + 1
        peak_inflight = max(peak_inflight, load)
        latency = db_ms / 1000 * max(1.0, load / db_capacity)
        done = now + latency
        bisect.insort(pending, (done, key))
        return done

    now = 0.0
    while True:
        now += rng.expovariate(rate)
        if now >= duration_s:
            break
        # Complete database loads that have finished by now.
        while pending and pending[0][0] <= now:
            done, key = pending.pop(0)
            loading[key] -= 1
            if inflight.get(key) == done:
                del inflight[key]
            put(key, done)
        key = bisect.bisect_left(cum, rng.random() * total) + 1
        exp = cache.get(key)
        if exp is not None and exp > now:
            hits += 1
            cache.move_to_end(key)
            latencies.append(1.0)
            if protection == "early" and key not in inflight:
                # XFetch: refresh early with probability that rises as expiry nears.
                delta = db_ms / 1000
                if now - delta * beta * math.log(rng.random()) >= exp:
                    inflight[key] = start_query(key, now)
            continue
        misses += 1
        if protection in ("coalesce", "early") and key in inflight:
            coalesced += 1
            latencies.append((inflight[key] - now) * 1000 + 1)
            continue
        done = start_query(key, now)
        if protection in ("coalesce", "early"):
            inflight[key] = done
        latencies.append((done - now) * 1000 + 1)

    latencies.sort()
    n = hits + misses
    return {
        "requests": n,
        "hit_ratio": hits / n if n else 0.0,
        "db_queries": db_queries,
        "coalesced": coalesced,
        "duplicates": duplicates,
        "db_peak_per_s": max(db_per_second.values()) if db_per_second else 0,
        "peak_inflight": peak_inflight,
        "p50_ms": percentile(latencies, 50),
        "p99_ms": percentile(latencies, 99),
        "p999_ms": percentile(latencies, 99.9),
        "db_per_second": db_per_second,
    }


def print_run(r: dict) -> None:
    print(f"{'requests':<22}{r['requests']:>12,}")
    print(f"{'hit ratio':<22}{r['hit_ratio']:>12.1%}")
    print(f"{'db queries':<22}{r['db_queries']:>12,}")
    print(f"{'duplicate db queries':<22}{r['duplicates']:>12,}")
    print(f"{'coalesced misses':<22}{r['coalesced']:>12,}")
    print(f"{'db peak queries/s':<22}{r['db_peak_per_s']:>12,}")
    print(f"{'db peak in flight':<22}{r['peak_inflight']:>12,}")
    print(f"{'latency p50 (ms)':<22}{r['p50_ms']:>12.1f}")
    print(f"{'latency p99 (ms)':<22}{r['p99_ms']:>12.1f}")
    print(f"{'latency p99.9 (ms)':<22}{r['p999_ms']:>12.1f}")


def sweep(base: dict) -> None:
    sizes = [0.001, 0.01, 0.05, 0.10, 0.20, 0.50]
    skews = [0.6, 0.8, 1.0, 1.2]
    print("Hit ratio by cache size (rows, % of keys) and Zipf skew s (columns)")
    print(f"{'cache size':>12}" + "".join(f"{'s=' + str(s):>9}" for s in skews))
    for frac in sizes:
        cap = max(1, int(base["keys"] * frac))
        row = []
        for s in skews:
            r = simulate(**{**base, "capacity": cap, "zipf": s, "duration_s": 20})
            row.append(f"{r['hit_ratio']:>9.1%}")
        print(f"{frac:>11.1%} " + "".join(row))


def main() -> None:
    p = argparse.ArgumentParser(description="LRU + TTL cache under Zipf traffic, with stampede control")
    p.add_argument("--keys", type=int, default=100_000, help="distinct keys in the catalog")
    p.add_argument("--zipf", type=float, default=1.0, help="Zipf skew s (higher = hotter head)")
    p.add_argument("--capacity", type=int, default=10_000, help="cache capacity in entries")
    p.add_argument("--ttl", type=float, default=10.0, help="TTL in seconds")
    p.add_argument("--ttl-jitter", type=float, default=0.1, help="TTL randomization, fraction (0.1 = +/-10%%)")
    p.add_argument("--rate", type=float, default=2_000, help="requests per second")
    p.add_argument("--duration", type=float, default=60.0, help="simulated seconds")
    p.add_argument("--db-ms", type=float, default=100.0, help="database query latency when not overloaded")
    p.add_argument("--db-capacity", type=int, default=100, help="concurrent queries before the DB slows down")
    p.add_argument("--protection", choices=["none", "coalesce", "early"], default="coalesce")
    p.add_argument("--beta", type=float, default=1.0, help="XFetch eagerness for --protection early")
    p.add_argument("--warm-start", action="store_true", help="prefill the cache at t=0 (synchronized expiry)")
    p.add_argument("--timeline", action="store_true", help="print DB queries per second")
    p.add_argument("--sweep", action="store_true", help="hit ratio table over cache size and skew")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()

    base = dict(keys=a.keys, zipf=a.zipf, capacity=a.capacity, ttl_s=a.ttl, ttl_jitter=a.ttl_jitter,
                rate=a.rate, duration_s=a.duration, db_ms=a.db_ms, db_capacity=a.db_capacity,
                protection=a.protection, beta=a.beta, warm_start=a.warm_start, seed=a.seed)
    if a.sweep:
        sweep(base)
        return
    print(f"keys={a.keys:,} zipf={a.zipf} capacity={a.capacity:,} ttl={a.ttl}s jitter=+/-{a.ttl_jitter:.0%} "
          f"rate={a.rate:,.0f}/s protection={a.protection} warm_start={a.warm_start}\n")
    r = simulate(**base)
    print_run(r)
    if a.timeline:
        print("\nsecond  db queries")
        for sec in range(int(a.duration)):
            q = r["db_per_second"].get(sec, 0)
            print(f"{sec:>6}  {q:>10,}  {'#' * min(60, q // 20)}")


if __name__ == "__main__":
    main()
