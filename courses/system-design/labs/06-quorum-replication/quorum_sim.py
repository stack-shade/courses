#!/usr/bin/env python3
"""Leaderless quorum replication: measure stale reads for different N, R, W.

Model (per trial, all times in ms, illustrative):
  - A client writes a new version of one key. The coordinator sends it to all
    N home replicas. Replica i applies it after 1 ms + Exp(mean = --lag-ms).
  - The write is acknowledged when W replicas have applied it.
  - Some time later (Exp(mean = --read-after-ms) after the ack) a client reads
    the key from R randomly chosen home replicas and keeps the newest version
    among the replies. The read is stale if none of the R replicas has the
    new version yet.
  - Each client then reads two more times, a few ms apart. With --read-repair
    the reader pushes the newest version it saw to the stale replicas it
    contacted.
  - --fail-replica K takes K home replicas down for the write. They miss it
    and come back before the reads. With --sloppy, a write that cannot reach W
    home replicas is accepted by stand-in nodes (hinted handoff) that readers
    do not ask.

Usage:
  python3 quorum_sim.py                       # table of common (R, W) for N=3
  python3 quorum_sim.py --n 5 --r 2 --w 2     # one configuration
  python3 quorum_sim.py --lag-ms 50           # slower replication
  python3 quorum_sim.py --fail-replica 1 --sloppy
  python3 quorum_sim.py --read-repair
"""
from __future__ import annotations

import argparse
import random


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(p * len(s)))]


def trial(rng: random.Random, n: int, r: int, w: int, args):
    down = set(rng.sample(range(n), args.fail_replica)) if args.fail_replica else set()
    up = [i for i in range(n) if i not in down]
    apply_at = {i: 1.0 + rng.expovariate(1 / args.lag_ms) for i in up}
    for i in down:
        apply_at[i] = float("inf")  # missed the write; repaired only by later anti-entropy
    acks = sorted(apply_at[i] for i in up)
    if len(acks) >= w:
        ack_time = acks[w - 1]
        failed = False
    elif args.sloppy:
        # stand-in nodes take the missing acks; readers never ask them
        stand_ins = sorted(1.0 + rng.expovariate(1 / args.lag_ms) for _ in range(w - len(acks)))
        ack_time = max(acks + stand_ins)
        failed = False
    else:
        return None  # write rejected: not enough replicas
    t = ack_time + rng.expovariate(1 / args.read_after_ms)
    stale = []
    read_lat = []
    for k in range(args.reads):
        if k:
            t += rng.uniform(1, 5)
        chosen = rng.sample(range(n), r)
        # each reply takes 0.5 ms + Exp(mean 1 ms); the read waits for R replies
        replies = sorted(0.5 + rng.expovariate(1.0) for _ in chosen)
        read_lat.append(replies[-1])
        fresh = [i for i in chosen if apply_at[i] <= t]
        stale.append(not fresh)
        if args.read_repair and fresh:
            for i in chosen:
                if apply_at[i] > t:
                    apply_at[i] = t  # repaired with the newest version seen
    return ack_time, read_lat, stale, failed


def run(n, r, w, args):
    rng = random.Random(f"{args.seed}-{n}-{r}-{w}")
    write_lat, read_lat, stale_first, stale_all, rejected = [], [], 0, 0, 0
    reads_total = 0
    for _ in range(args.trials):
        res = trial(rng, n, r, w, args)
        if res is None:
            rejected += 1
            continue
        ack, rl, stale, _ = res
        write_lat.append(ack)
        read_lat.extend(rl)
        stale_first += stale[0]
        stale_all += sum(stale)
        reads_total += len(stale)
    ok = args.trials - rejected
    return {
        "write_p50": pct(write_lat, 0.5) if write_lat else float("nan"),
        "write_p99": pct(write_lat, 0.99) if write_lat else float("nan"),
        "read_p99": pct(read_lat, 0.99) if read_lat else float("nan"),
        "stale_first": stale_first / ok if ok else float("nan"),
        "stale_all": stale_all / reads_total if reads_total else float("nan"),
        "rejected": rejected / args.trials,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=3, help="replicas per key")
    ap.add_argument("--r", type=int, help="read quorum (omit with --w to print a table)")
    ap.add_argument("--w", type=int, help="write quorum")
    ap.add_argument("--lag-ms", type=float, default=10.0, help="mean replication lag per replica, ms")
    ap.add_argument("--read-after-ms", type=float, default=5.0, help="mean gap between write ack and first read, ms")
    ap.add_argument("--reads", type=int, default=3, help="reads per trial")
    ap.add_argument("--read-repair", action="store_true", help="reads fix stale replicas they contacted")
    ap.add_argument("--fail-replica", type=int, default=0, help="home replicas down during the write")
    ap.add_argument("--sloppy", action="store_true", help="accept writes on stand-in nodes when home replicas are down")
    ap.add_argument("--trials", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    n = args.n
    if args.r and args.w:
        configs = [(args.r, args.w)]
    else:
        configs = sorted({(r, w) for r in (1, (n // 2) + 1, n) for w in (1, (n // 2) + 1, n)})
    print(f"N={n}  lag mean={args.lag_ms:g} ms  read gap mean={args.read_after_ms:g} ms  "
          f"failed replicas={args.fail_replica}  sloppy={args.sloppy}  read repair={args.read_repair}  trials={args.trials}")
    print()
    header = (f"{'R':>2} {'W':>2} {'R+W>N':>6} {'write p50':>10} {'write p99':>10} {'read p99':>9} "
              f"{'stale 1st read':>15} {'stale all reads':>16} {'writes rejected':>16}")
    print(header)
    print("-" * len(header))
    for r, w in configs:
        m = run(n, r, w, args)
        if m["rejected"] >= 1.0:
            print(f"{r:>2} {w:>2} {'yes' if r + w > n else 'no':>6} {'-':>10} {'-':>10} {'-':>9} "
                  f"{'-':>15} {'-':>16} {m['rejected']:>16.1%}")
            continue
        print(f"{r:>2} {w:>2} {'yes' if r + w > n else 'no':>6} {m['write_p50']:>8.1f}ms {m['write_p99']:>8.1f}ms "
              f"{m['read_p99']:>7.1f}ms {m['stale_first']:>15.2%} {m['stale_all']:>16.2%} {m['rejected']:>16.1%}")


if __name__ == "__main__":
    main()
