#!/usr/bin/env python3
"""Load-balancing algorithms under load.

Discrete-event simulation of one load balancer in front of N servers. Each
server processes one request at a time in FIFO order (a simple queue model).
Compare p50/p99 latency for random, round robin, least connections and
power-of-two-choices, then break them with slow servers, stale load data and
heavy-tailed request sizes.

Usage:
    python3 lb_sim.py                          # all algorithms, 70% utilization
    python3 lb_sim.py --utilization 0.9
    python3 lb_sim.py --slow-servers 2 --slow-factor 3
    python3 lb_sim.py --stale-ms 200           # load data refreshed every 200 ms
    python3 lb_sim.py --service heavy          # heavy-tailed request sizes
    python3 lb_sim.py --sweep                  # p99 vs utilization

Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import math
import random
from collections import deque

ALGORITHMS = ["random", "round-robin", "least-conn", "p2c"]


def percentile(sorted_values: list[float], p: float) -> float:
    idx = min(len(sorted_values) - 1, max(0, math.ceil(p / 100 * len(sorted_values)) - 1))
    return sorted_values[idx]


def service_time(rng: random.Random, mean_ms: float, kind: str) -> float:
    if kind == "exp":
        return rng.expovariate(1 / mean_ms)
    # Heavy tail: lognormal with sigma 1.5, scaled so the mean stays mean_ms.
    sigma = 1.5
    mu = math.log(mean_ms) - sigma ** 2 / 2
    return rng.lognormvariate(mu, sigma)


def simulate(algo: str, servers: int = 10, utilization: float = 0.7, mean_ms: float = 10.0,
             requests: int = 200_000, slow_servers: int = 0, slow_factor: float = 3.0,
             stale_ms: float = 0.0, service: str = "exp", seed: int = 1) -> dict:
    rng = random.Random(seed)
    speed = [slow_factor if i < slow_servers else 1.0 for i in range(servers)]
    # Pick the arrival rate so the fleet (with its slow members) runs at the target utilization.
    capacity_per_ms = sum(1 / (mean_ms * s) for s in speed)
    rate_per_ms = utilization * capacity_per_ms
    free_at = [0.0] * servers                       # when each server's queue drains
    finishes: list[deque[float]] = [deque() for _ in range(servers)]
    snapshot = [0] * servers
    next_refresh = 0.0
    rr = 0
    t = 0.0
    lat: list[float] = []
    sent = [0] * servers

    def active(i: int, now: float) -> int:
        q = finishes[i]
        while q and q[0] <= now:
            q.popleft()
        return len(q)

    for _ in range(requests):
        t += rng.expovariate(rate_per_ms)
        if stale_ms > 0:
            if t >= next_refresh:
                snapshot = [active(i, t) for i in range(servers)]
                next_refresh = t + stale_ms
            view = snapshot
        else:
            view = None

        def load(i: int) -> int:
            return view[i] if view is not None else active(i, t)

        if algo == "random":
            s = rng.randrange(servers)
        elif algo == "round-robin":
            s = rr
            rr = (rr + 1) % servers
        elif algo == "least-conn":
            best = min(load(i) for i in range(servers))
            s = rng.choice([i for i in range(servers) if load(i) == best])
        elif algo == "p2c":
            a, b = rng.sample(range(servers), 2)
            s = a if load(a) <= load(b) else b
        else:
            raise ValueError(algo)

        work = service_time(rng, mean_ms, service) * speed[s]
        start = max(t, free_at[s])
        done = start + work
        free_at[s] = done
        finishes[s].append(done)
        sent[s] += 1
        lat.append(done - t)

    lat.sort()
    return {
        "p50": percentile(lat, 50), "p90": percentile(lat, 90), "p99": percentile(lat, 99),
        "p999": percentile(lat, 99.9), "max": lat[-1], "mean": sum(lat) / len(lat),
        "share_slow": sum(sent[:slow_servers]) / requests if slow_servers else 0.0,
        "max_share": max(sent) / requests,
    }


def table(results: dict[str, dict], slow_servers: int) -> None:
    head = f"{'algorithm':<12}{'mean':>10}{'p50':>8}{'p90':>10}{'p99':>10}{'p99.9':>10}"
    head += f"{'busiest':>9}" + (f"{'to slow':>9}" if slow_servers else "")
    print(head + "   (latency in ms)")
    for name, r in results.items():
        line = (f"{name:<12}{r['mean']:>10,.1f}{r['p50']:>8,.1f}{r['p90']:>10,.1f}{r['p99']:>10,.1f}"
                f"{r['p999']:>10,.1f}{r['max_share']:>9.1%}")
        if slow_servers:
            line += f"{r['share_slow']:>9.1%}"
        print(line)


def main() -> None:
    p = argparse.ArgumentParser(description="Compare load-balancing algorithms by tail latency")
    p.add_argument("--algo", choices=ALGORITHMS + ["all"], default="all")
    p.add_argument("--servers", type=int, default=10)
    p.add_argument("--utilization", type=float, default=0.7, help="offered load / fleet capacity (0-1)")
    p.add_argument("--mean-ms", type=float, default=10.0, help="mean service time on a normal server")
    p.add_argument("--requests", type=int, default=200_000)
    p.add_argument("--slow-servers", type=int, default=0, help="how many servers are slower")
    p.add_argument("--slow-factor", type=float, default=3.0, help="how much slower they are")
    p.add_argument("--stale-ms", type=float, default=0.0, help="refresh interval of load data (0 = live)")
    p.add_argument("--service", choices=["exp", "heavy"], default="exp", help="request size distribution")
    p.add_argument("--sweep", action="store_true", help="p99 per algorithm across utilization levels")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()

    common = dict(servers=a.servers, mean_ms=a.mean_ms, requests=a.requests, slow_servers=a.slow_servers,
                  slow_factor=a.slow_factor, stale_ms=a.stale_ms, service=a.service, seed=a.seed)
    algos = ALGORITHMS if a.algo == "all" else [a.algo]
    if a.sweep:
        levels = [0.5, 0.7, 0.8, 0.9, 0.95]
        print("p99 latency (ms) by utilization")
        print(f"{'algorithm':<12}" + "".join(f"{u:>8.0%}" for u in levels))
        for name in algos:
            row = [simulate(name, utilization=u, **{**common, "requests": 100_000})["p99"] for u in levels]
            print(f"{name:<12}" + "".join(f"{v:>8.1f}" for v in row))
        return
    print(f"servers={a.servers} utilization={a.utilization:.0%} mean service={a.mean_ms} ms "
          f"service={a.service} slow={a.slow_servers}x{a.slow_factor} stale={a.stale_ms} ms "
          f"requests={a.requests:,}\n")
    results = {name: simulate(name, utilization=a.utilization, **common) for name in algos}
    table(results, a.slow_servers)


if __name__ == "__main__":
    main()
