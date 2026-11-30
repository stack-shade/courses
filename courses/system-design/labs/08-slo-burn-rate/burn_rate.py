#!/usr/bin/env python3
"""Multi-window, multi-burn-rate SLO alerts over 30 days of synthetic traffic.

Generates per-minute request and error counts for a 30-day window, injects one
incident, then evaluates alert rules minute by minute:

  page-fast  burn(1h)  > 14.4  and burn(5m)  > 14.4   (2% of budget in 1 hour)
  page-slow  burn(6h)  > 6     and burn(30m) > 6      (5% of budget in 6 hours)
  ticket     burn(3d)  > 1     and burn(6h)  > 1      (10% of budget in 3 days)
  naive      error ratio over the last 5m above the SLO threshold (burn > 1)

burn(w) = error ratio over window w / (1 - SLO). A burn rate of 1 spends the
whole 30-day budget in exactly 30 days. Thresholds follow the Google SRE
Workbook, "Alerting on SLOs". With --single-window the short windows are
dropped, so you can see why they exist.

Deterministic: same flags and --seed give the same output.

Usage:
  python3 burn_rate.py                       # every incident type, every rule
  python3 burn_rate.py --incident fast
  python3 burn_rate.py --single-window
  python3 burn_rate.py --slo 0.99
"""
from __future__ import annotations

import argparse
import math
import random

MIN_PER_DAY = 1440
DAYS = 30
N = DAYS * MIN_PER_DAY
INCIDENT_START = 10 * MIN_PER_DAY + 9 * 60  # day 10, 09:00

# name: (error ratio during the incident, duration in minutes, description)
INCIDENTS = {
    "none":  (0.0, 0, "baseline only (0.02% errors)"),
    "blip":  (0.10, 4, "10% errors for 4 minutes (a bad pod, quickly replaced)"),
    "fast":  (0.10, 30, "10% errors for 30 minutes (a broken deploy)"),
    "slow":  (0.008, 12 * 60, "0.8% errors for 12 hours (one bad dependency)"),
    "creep": (0.003, 3 * MIN_PER_DAY, "0.3% errors for 3 days (a slow leak)"),
}

RULES = {
    # name: [(long window min, short window min, burn threshold)]
    "page-fast": (60, 5, 14.4),
    "page-slow": (360, 30, 6.0),
    "ticket": (3 * MIN_PER_DAY, 360, 1.0),
    "naive": (5, None, 1.0),
}


def poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def generate(incident: str, seed: int):
    rng = random.Random(seed)
    ratio, dur, _ = INCIDENTS[incident]
    reqs, errs = [], []
    for m in range(N):
        # daily traffic cycle: 600 to 1,400 requests per minute (illustrative)
        rpm = 1000 + 400 * math.sin(2 * math.pi * (m % MIN_PER_DAY) / MIN_PER_DAY - math.pi / 2)
        r = poisson(rng, rpm)
        base = 0.0002
        p = ratio if INCIDENT_START <= m < INCIDENT_START + dur else base
        reqs.append(r)
        errs.append(poisson(rng, r * p))
    return reqs, errs


def prefix(xs):
    out = [0]
    for x in xs:
        out.append(out[-1] + x)
    return out


def evaluate(reqs, errs, slo: float, single_window: bool):
    pr, pe = prefix(reqs), prefix(errs)
    budget = 1 - slo
    total_budget_errors = budget * pr[-1]

    def burn(m: int, w: int) -> float:
        lo = max(0, m + 1 - w)
        r = pr[m + 1] - pr[lo]
        return 0.0 if r == 0 else (pe[m + 1] - pe[lo]) / r / budget

    firing = {}
    for name, (long_w, short_w, thr) in RULES.items():
        f = []
        for m in range(N):
            ok = burn(m, long_w) > thr
            if ok and short_w and not single_window:
                ok = burn(m, short_w) > thr
            f.append(ok)
        firing[name] = f
    return firing, pe, total_budget_errors


def episodes(f):
    eps, start = [], None
    for m, on in enumerate(f + [False]):
        if on and start is None:
            start = m
        elif not on and start is not None:
            eps.append((start, m))  # [start, end)
            start = None
    return eps


def fmt_min(m: float | None) -> str:
    if m is None:
        return "-"
    if m < 120:
        return f"{m:.0f} min"
    if m < 2 * MIN_PER_DAY:
        return f"{m / 60:.1f} h"
    return f"{m / MIN_PER_DAY:.1f} d"


def report(incident: str, args) -> None:
    reqs, errs = generate(incident, args.seed)
    firing, pe, budget_errs = evaluate(reqs, errs, args.slo, args.single_window)
    ratio, dur, desc = INCIDENTS[incident]
    end = INCIDENT_START + dur
    inc_errors = pe[end] - pe[INCIDENT_START]
    month_used = pe[-1] / budget_errs
    print(f"incident={incident}: {desc}")
    if dur:
        print(f"  incident spent {inc_errors / budget_errs:.1%} of the 30-day budget; "
              f"whole month spent {month_used:.1%}")
    else:
        print(f"  whole month spent {month_used:.1%} of the 30-day budget")
    print(f"  {'rule':<10} {'alerts':>6} {'false':>6} {'detected after':>15} {'budget spent then':>18} {'fires after end':>16}")
    for name, f in firing.items():
        eps = episodes(f)
        related = [e for e in eps if dur and e[0] < end + 60 and e[1] > INCIDENT_START]
        false = len(eps) - len(related)
        if related:
            first = max(related[0][0], INCIDENT_START)  # already firing at the start counts as 0
            detect = first - INCIDENT_START
            spent = (pe[first + 1] - pe[INCIDENT_START]) / budget_errs
            after = max(0, related[-1][1] - end)
            print(f"  {name:<10} {len(eps):>6} {false:>6} {fmt_min(detect):>15} {spent:>17.1%} {fmt_min(after):>16}")
        else:
            print(f"  {name:<10} {len(eps):>6} {false:>6} {'not detected' if dur else '-':>15} {'-':>18} {'-':>16}")
    print()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--incident", choices=list(INCIDENTS) + ["all"], default="all")
    ap.add_argument("--slo", type=float, default=0.999, help="availability SLO over 30 days, e.g. 0.999")
    ap.add_argument("--single-window", action="store_true", help="drop the short windows from every rule")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    print(f"SLO={args.slo:.3%} over 30 days, error budget={1 - args.slo:.3%} of requests, "
          f"single-window={args.single_window}")
    print("incident starts day 10 at 09:00; 'false' = alerts not overlapping the incident (+1 h)")
    print()
    names = list(INCIDENTS) if args.incident == "all" else [args.incident]
    for name in names:
        report(name, args)


if __name__ == "__main__":
    main()
