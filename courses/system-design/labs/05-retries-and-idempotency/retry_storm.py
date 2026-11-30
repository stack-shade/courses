#!/usr/bin/env python3
"""Retry storm simulator: how client retry policy decides whether a server recovers.

A server with a fixed capacity per tick receives new requests from many clients.
For a few ticks the server is down (every attempt fails). Failed attempts are
retried according to a strategy. Rejecting an attempt is not free: it costs a
fraction of the work of serving one, so a flood of retries can keep the server
saturated after the outage is over (a metastable failure).

Deterministic: same flags and --seed give the same output. No real sleeping.

Usage:
  python3 retry_storm.py                         # compare all strategies
  python3 retry_storm.py --strategy jitter --timeline
  python3 retry_storm.py --max-attempts 5        # break it: more retries
  python3 retry_storm.py --budget 0.1            # retry budget: retries <= 10% of new requests
  python3 retry_storm.py --outage-ticks 100      # longer outage
"""
from __future__ import annotations

import argparse
import random
from dataclasses import dataclass, field

STRATEGIES = ["none", "immediate", "backoff", "jitter"]


@dataclass
class Result:
    strategy: str
    new_requests: int = 0
    attempts: int = 0
    succeeded: int = 0
    gave_up: int = 0
    peak_offered: int = 0
    peak_after: int = 0
    failed_after: int = 0
    recovery_ticks: int | None = None
    timeline: list = field(default_factory=list)


def served_count(offered: int, capacity: int, reject_cost: float) -> int:
    """How many attempts succeed this tick.

    Serving costs 1 unit, rejecting costs reject_cost units. The server has
    `capacity` units per tick. If offered <= capacity, everyone is served.
    Otherwise solve S + reject_cost * (offered - S) = capacity for S.
    """
    if offered <= capacity:
        return offered
    s = (capacity - reject_cost * offered) / (1.0 - reject_cost)
    return max(0, int(s))


def simulate(args, strategy: str, budget: float | None) -> Result:
    arrivals = random.Random(args.seed)        # drives new work, same for every strategy
    rng = random.Random(args.seed * 7919 + 1)  # drives jitter and which attempts win
    res = Result(strategy)
    tokens = 0.0
    outage_start = args.warmup
    outage_end = args.warmup + args.outage_ticks
    calm_streak = 0
    # Closed loop: each client has at most one request in flight. After a success
    # or a give-up it "thinks" before sending the next one. Open loop: new requests
    # arrive at a fixed rate no matter what happens to earlier ones.
    think_mean = args.clients / args.rate
    next_new = [arrivals.expovariate(1 / think_mean) for _ in range(args.clients)]
    retry_at: dict[int, list[tuple[int, int]]] = {}  # tick -> [(client, attempt number)]
    for t in range(args.ticks):
        batch: list[tuple[int, int]] = []
        if args.open_loop:
            p = args.rate / args.clients
            batch = [(-1, 1) for _ in range(args.clients) if arrivals.random() < p]
        else:
            for c in range(args.clients):
                if args.herd and t == outage_start and next_new[c] is not None:
                    next_new[c] = t  # every idle client fires at once (reconnect herd)
                if next_new[c] is not None and next_new[c] <= t:
                    next_new[c] = None
                    batch.append((c, 1))
        new = len(batch)
        res.new_requests += new
        if budget is not None:
            tokens = min(tokens + budget * new, 100.0)
        batch += retry_at.pop(t, [])
        offered = len(batch)
        res.attempts += offered
        res.peak_offered = max(res.peak_offered, offered)

        down = outage_start <= t < outage_end
        ok = 0 if down else served_count(offered, args.capacity, args.reject_cost)
        rng.shuffle(batch)
        res.succeeded += ok
        for c, _ in batch[:ok]:
            if c >= 0:
                next_new[c] = t + 1 + arrivals.expovariate(1 / think_mean)

        for c, attempt in batch[ok:]:
            give_up = strategy == "none" or attempt >= args.max_attempts
            if not give_up and budget is not None:
                if tokens < 1.0:
                    give_up = True
                else:
                    tokens -= 1.0
            if give_up:
                res.gave_up += 1
                if t >= outage_end:
                    res.failed_after += 1
                if c >= 0:
                    next_new[c] = t + 1 + arrivals.expovariate(1 / think_mean)
                continue
            if strategy == "immediate":
                delay = 1
            else:
                ceiling = min(args.max_backoff, args.base_backoff * 2 ** (attempt - 1))
                delay = ceiling if strategy == "backoff" else rng.randint(1, ceiling)
            retry_at.setdefault(t + delay, []).append((c, attempt + 1))

        if t >= outage_end:
            res.peak_after = max(res.peak_after, offered)
        res.timeline.append((t, new, offered, ok, down))
        if t >= outage_end and res.recovery_ticks is None:
            calm_streak = calm_streak + 1 if offered <= args.capacity else 0
            if calm_streak >= 10:
                res.recovery_ticks = t - outage_end - 9
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", choices=STRATEGIES + ["all"], default="all")
    ap.add_argument("--clients", type=int, default=1000, help="number of clients")
    ap.add_argument("--rate", type=float, default=85, help="mean new requests per tick (all clients)")
    ap.add_argument("--capacity", type=int, default=100, help="work units the server has per tick")
    ap.add_argument("--reject-cost", type=float, default=0.5, help="cost of rejecting one attempt, as a fraction of serving it")
    ap.add_argument("--ticks", type=int, default=600, help="simulated ticks (1 tick = 100 ms, illustrative)")
    ap.add_argument("--warmup", type=int, default=100, help="tick at which the outage starts")
    ap.add_argument("--outage-ticks", type=int, default=30, help="how long the server is fully down")
    ap.add_argument("--max-attempts", type=int, default=6, help="total attempts per request, including the first")
    ap.add_argument("--base-backoff", type=int, default=2, help="first backoff in ticks")
    ap.add_argument("--max-backoff", type=int, default=64, help="backoff cap in ticks")
    ap.add_argument("--budget", type=float, default=None, help="retry budget: retries allowed per new request (e.g. 0.1)")
    ap.add_argument("--herd", action="store_true", help="every idle client sends at the moment the outage starts (synchronised clients)")
    ap.add_argument("--open-loop", action="store_true", help="new requests keep arriving at --rate even while clients wait (no per-client limit)")
    ap.add_argument("--timeline", action="store_true", help="print offered/served per 10 ticks around the outage")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    strategies = STRATEGIES if args.strategy == "all" else [args.strategy]
    load = args.rate / args.capacity
    print(f"capacity={args.capacity}/tick  new load={args.rate:.0f}/tick ({load:.0%})  "
          f"outage=ticks {args.warmup}-{args.warmup + args.outage_ticks - 1}  "
          f"max_attempts={args.max_attempts}  budget={args.budget}")
    print()
    header = (f"{'strategy':<10} {'new reqs':>9} {'attempts':>9} {'amplif.':>8} {'success':>8} "
              f"{'peak load':>10} {'peak after':>11} {'errors after':>13} {'recovered after':>16}")
    print(header)
    print("-" * len(header))
    results = []
    for s in strategies:
        r = simulate(args, s, args.budget)
        results.append(r)
        rec = "never" if r.recovery_ticks is None else f"{r.recovery_ticks} ticks"
        print(f"{s:<10} {r.new_requests:>9} {r.attempts:>9} {r.attempts / r.new_requests:>7.2f}x "
              f"{r.succeeded / r.new_requests:>7.1%} {r.peak_offered / args.capacity:>9.1f}x "
              f"{r.peak_after / args.capacity:>10.1f}x {r.failed_after:>13} {rec:>16}")

    if args.timeline:
        for r in results:
            print()
            print(f"timeline for '{r.strategy}' (sum over 10 ticks; served/offered as % of capacity)")
            print(f"{'ticks':<10} {'new':>6} {'offered':>8} {'served':>7}  bar (# = served, . = rejected, 1 char = 50% capacity)")
            start = max(0, args.warmup - 20)
            end = min(args.ticks, args.warmup + args.outage_ticks + 120)
            for b in range(start, end, 10):
                chunk = r.timeline[b:b + 10]
                new = sum(c[1] for c in chunk)
                off = sum(c[2] for c in chunk)
                ok = sum(c[3] for c in chunk)
                cap = args.capacity * len(chunk)
                down = any(c[4] for c in chunk)
                bar = "#" * round(ok / cap * 2) + "." * round((off - ok) / cap * 2)
                tag = " DOWN" if down else ""
                print(f"{b:>4}-{b + 9:<5} {new:>6} {off / cap:>7.0%} {ok / cap:>6.0%}   {bar[:40]}{tag}")


if __name__ == "__main__":
    main()
