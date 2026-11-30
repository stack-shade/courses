#!/usr/bin/env python3
"""logmetrics.py: turn an access log into metrics, then into alerts.

It generates two hours of synthetic access-log lines for a service that
handles about 600 requests a minute, writes them to a temporary file, and
parses that file back the way a log pipeline would. The log hides three
kinds of trouble (all illustrative):

  minutes 25-39   a latency regression: 3% of requests take 2-3 s extra
  minutes 70-84   a real incident: 6% of requests fail with 5xx
  minutes 12, 47, 95, 108   one-minute blips of about 8% errors (restarts)

Subcommands:
  sample    print the first log lines
  metrics   request rate, error rate, mean and p50/p95/p99 latency per window
  alerts    evaluate alert rules on the per-minute series and count pages

Standard library only. The temporary file is deleted on exit.
"""
import argparse
import math
import os
import random
import sys
import tempfile

MINUTES = 120
INCIDENT = range(70, 85)
LATENCY_REGRESSION = range(25, 40)
BLIPS = {12, 47, 95, 108}
PATHS = ["/api/items", "/api/items/42", "/api/cart", "/api/search", "/healthz"]


# ---------------------------------------------------------------- log generation

def write_log(path: str, seed: int, rpm: int) -> int:
    rng = random.Random(seed)
    n = 0
    with open(path, "w") as f:
        for minute in range(MINUTES):
            count = max(1, int(rng.gauss(rpm, rpm * 0.05)))
            err_p = 0.003
            if minute in INCIDENT:
                err_p = 0.06
            elif minute in BLIPS:
                err_p = 0.08
            for _ in range(count):
                sec = rng.uniform(0, 60)
                hh, mm = divmod(minute, 60)
                latency = rng.lognormvariate(math.log(0.045), 0.5)
                if minute in LATENCY_REGRESSION and rng.random() < 0.03:
                    latency += rng.uniform(2.0, 3.0)
                status = 200
                if rng.random() < err_p:
                    status = rng.choice([500, 502, 503])
                    latency = rng.uniform(0.001, 0.02) if status != 500 else latency
                elif rng.random() < 0.02:
                    status = 404
                f.write(f"2026-11-02T{10 + hh:02d}:{mm:02d}:{sec:06.3f}Z GET "
                        f"{rng.choice(PATHS)} {status} {latency:.4f}\n")
                n += 1
    return n


# ---------------------------------------------------------------- parsing

def parse_log(path: str):
    """Return per-minute buckets: list of (requests, errors, [latencies])."""
    buckets = [[0, 0, []] for _ in range(MINUTES)]
    with open(path) as f:
        for line in f:
            ts, _method, _path, status, latency = line.split()
            minute = (int(ts[11:13]) - 10) * 60 + int(ts[14:16])
            b = buckets[minute]
            b[0] += 1
            if status.startswith("5"):          # 4xx is the client's fault, not ours
                b[1] += 1
            b[2].append(float(latency))
    return buckets


def percentile(sorted_values, p: float) -> float:
    """Nearest-rank percentile of an already sorted list."""
    if not sorted_values:
        return float("nan")
    k = max(1, math.ceil(p / 100 * len(sorted_values)))
    return sorted_values[k - 1]


def window_stats(buckets, start: int, end: int):
    req = sum(b[0] for b in buckets[start:end])
    err = sum(b[1] for b in buckets[start:end])
    lat = sorted(x for b in buckets[start:end] for x in b[2])
    mean = sum(lat) / len(lat) if lat else float("nan")
    return {"req": req, "err_rate": err / req if req else 0.0, "mean": mean,
            "p50": percentile(lat, 50), "p95": percentile(lat, 95), "p99": percentile(lat, 99)}


# ---------------------------------------------------------------- commands

def cmd_sample(path, args, buckets):
    with open(path) as f:
        for _ in range(args.lines):
            print(f.readline().rstrip())


def cmd_metrics(path, args, buckets):
    w = args.window
    print(f"{'minutes':<9}{'req/s':>7}{'5xx %':>8}{'mean ms':>9}{'p50 ms':>8}{'p95 ms':>8}"
          f"{'p99 ms':>8}   what happened")
    print("-" * 80)
    for start in range(0, MINUTES, w):
        end = min(start + w, MINUTES)
        s = window_stats(buckets, start, end)
        mins = set(range(start, end))
        notes = []
        if mins & set(LATENCY_REGRESSION):
            notes.append("latency regression")
        if mins & set(INCIDENT):
            notes.append("INCIDENT")
        if mins & BLIPS:
            notes.append("blip")
        label = f"{start:>3}" + (f"-{end - 1:<5}" if end - start > 1 else " " * 6)
        print(f"{label}{s['req'] / (60 * (end - start)):>7.1f}{100 * s['err_rate']:>8.2f}"
              f"{1000 * s['mean']:>9.0f}{1000 * s['p50']:>8.0f}{1000 * s['p95']:>8.0f}"
              f"{1000 * s['p99']:>8.0f}   {', '.join(notes)}".rstrip())


def episodes(flags):
    """Turn a per-minute list of booleans into [(start, end)] firing episodes."""
    out, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i - 1))
            start = None
    return out


def sustained(cond, minutes: int):
    """True at minute i if cond held for the last `minutes` minutes."""
    out, run = [], 0
    for c in cond:
        run = run + 1 if c else 0
        out.append(run >= minutes)
    return out


def rolling_rate(buckets, minute: int, window: int) -> float:
    lo = max(0, minute - window + 1)
    req = sum(b[0] for b in buckets[lo:minute + 1])
    err = sum(b[1] for b in buckets[lo:minute + 1])
    return err / req if req else 0.0


def cmd_alerts(path, args, buckets):
    per_min = [window_stats(buckets, m, m + 1) for m in range(MINUTES)]
    err = [s["err_rate"] for s in per_min]
    thr, slo_budget = args.threshold, 1 - args.slo
    burn = args.burn

    rules = [
        (f"5xx > {thr:.0%} in any minute", "errors",
         [e > thr for e in err]),
        (f"5xx > {thr:.0%} for {args.for_minutes} min", "errors",
         sustained([e > thr for e in err], args.for_minutes)),
        (f"burn rate > {burn:g}x over 5m and 15m", "errors",
         [rolling_rate(buckets, m, 5) > burn * slo_budget and
          rolling_rate(buckets, m, 15) > burn * slo_budget for m in range(MINUTES)]),
        (f"mean latency > {args.latency_ms} ms for 5 min", "latency",
         sustained([s["mean"] * 1000 > args.latency_ms for s in per_min], 5)),
        (f"p99 latency > {args.latency_ms} ms for 5 min", "latency",
         sustained([s["p99"] * 1000 > args.latency_ms for s in per_min], 5)),
    ]

    print(f"SLO {args.slo:.1%} of requests succeed -> error budget {slo_budget:.1%}; "
          f"burn rate {burn:g}x = {burn * slo_budget:.1%} errors\n")
    print(f"{'rule':<36}{'pages':>6}{'real problem caught':>21}{'delay':>7}{'false pages':>13}")
    print("-" * 83)
    for name, kind, flags in rules:
        eps = episodes(flags)
        target = INCIDENT if kind == "errors" else LATENCY_REGRESSION
        hits = [e for e in eps if e[0] <= target[-1] and e[1] >= target[0]]
        false = len(eps) - len(hits)
        caught = "yes" if hits else "NO"
        delay = f"{hits[0][0] - target[0]} min" if hits else "-"
        label = "incident" if kind == "errors" else "slow tail"
        print(f"{name:<36}{len(eps):>6}{caught + ' (' + label + ')':>21}{delay:>7}{false:>13}")

    if args.timeline:
        print("\nper-minute 5xx rate, 0-119 (. <1%  - 1-2%  + 2-5%  # >5%)  and where each rule fires (^):")
        def mark(e):
            return "." if e < 0.01 else "-" if e < 0.02 else "+" if e < 0.05 else "#"
        print(f"  {'5xx rate':<12}" + "".join(mark(e) for e in err))
        for i, (name, kind, flags) in enumerate(rules[:3], 1):
            print(f"  {'rule ' + str(i):<12}" + "".join("^" if f else " " for f in flags).rstrip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="\n".join(__doc__.splitlines()[2:]))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rpm", type=int, default=600, help="requests per minute (default 600)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sample", help="print the first log lines")
    p.add_argument("--lines", type=int, default=5)
    p.set_defaults(func=cmd_sample)
    p = sub.add_parser("metrics", help="metrics per window")
    p.add_argument("--window", type=int, default=5, help="window size in minutes (default 5)")
    p.set_defaults(func=cmd_metrics)
    p = sub.add_parser("alerts", help="evaluate alert rules")
    p.add_argument("--threshold", type=float, default=0.02, help="5xx rate threshold (default 0.02)")
    p.add_argument("--for", dest="for_minutes", type=int, default=5,
                   help="minutes the threshold must hold (default 5)")
    p.add_argument("--slo", type=float, default=0.995, help="availability SLO (default 0.995)")
    p.add_argument("--burn", type=float, default=4.0, help="burn-rate multiple to page on (default 4)")
    p.add_argument("--latency-ms", type=int, default=500, help="latency threshold (default 500)")
    p.add_argument("--timeline", action="store_true", help="also print a per-minute timeline")
    p.set_defaults(func=cmd_alerts)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="logmetrics-") as work:
        path = os.path.join(work, "access.log")
        n = write_log(path, args.seed, args.rpm)
        size = os.path.getsize(path)
        print(f"generated {n:,} log lines ({size / 1e6:.1f} MB) in {path}\n")
        buckets = parse_log(path) if args.cmd != "sample" else None
        args.func(path, args, buckets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
