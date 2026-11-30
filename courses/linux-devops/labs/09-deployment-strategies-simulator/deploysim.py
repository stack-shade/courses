#!/usr/bin/env python3
"""deploysim.py: roll out a bad release four ways and count the damage.

A service runs on 10 instances and serves 1,000 requests a minute. Version 2
has a bug: a share of its requests fail (20% by default), but its health
checks pass, so the platform happily keeps rolling it out. Monitoring raises
an alarm when the overall error rate stays above a threshold, and the
deployment is rolled back.

Strategies (all numbers are illustrative defaults, change them with flags):
  recreate    stop all v1, start all v2 (1 minute of downtime each way)
  rolling     replace 1 instance every 2 minutes; rollback at the same pace
  bluegreen   start 10 v2 instances beside v1 (5 min), switch all traffic,
              switch back in 1 minute on an alarm
  canary      5% of traffic for 10 min, then 25% for 10 min, then 100%;
              an automated check compares canary and stable error rates
              (it needs at least 100 canary requests before it decides)

The simulation steps one minute at a time and draws each request at random
from a fixed seed, so runs are repeatable.
"""
import argparse
import math
import random
import sys


class Params:
    def __init__(self, a):
        self.instances = a.instances
        self.rpm = a.rpm
        self.err_new = a.error_rate
        self.err_old = a.base_error_rate
        self.threshold = a.threshold
        self.alert_minutes = a.alert_minutes
        self.minutes = a.minutes
        self.canary_min_requests = a.canary_min_requests
        self.seed = a.seed


# ---------------------------------------------------------------- strategies
# Each strategy is a small state machine. Every minute the simulator calls
# plan(t) to learn (share of traffic on v2, share of requests that fail
# because nothing is serving), then reports whether an alarm is active.

class Recreate:
    name = "recreate"
    extra_capacity = "0"

    def __init__(self, p):
        self.p, self.phase, self.t_phase = p, "down-up", 0

    def plan(self, t):
        if self.phase == "down-up":          # minute 0: everything restarts
            self.phase, self.t_phase = "new", t + 1
            return 0.0, 1.0
        if self.phase == "new":
            return 1.0, 0.0
        if self.phase == "down-back":
            self.phase = "old"
            return 0.0, 1.0
        return 0.0, 0.0

    def alarm(self, t):
        if self.phase == "new":
            self.phase = "down-back"
            return True
        return False



class Rolling:
    name = "rolling"
    extra_capacity = "0"

    def __init__(self, p, every=2):
        self.p, self.every, self.new, self.back, self.next_t = p, every, 0, False, 0

    def plan(self, t):
        if t >= self.next_t:
            if self.back and self.new > 0:
                self.new -= 1
            elif not self.back and self.new < self.p.instances:
                self.new += 1
            self.next_t = t + self.every
        return self.new / self.p.instances, 0.0

    def alarm(self, t):
        if not self.back:
            self.back = True
            self.next_t = t + 1
            return True
        return False



class BlueGreen:
    name = "bluegreen"
    extra_capacity = "100%"

    def __init__(self, p, warmup=5):
        self.p, self.warmup, self.live, self.back = p, warmup, False, False

    def plan(self, t):
        if not self.back and t >= self.warmup:
            self.live = True
        return (1.0 if self.live else 0.0), 0.0

    def alarm(self, t):
        if self.live and not self.back:
            self.back, self.live = True, False
            return True
        return False



class Canary:
    name = "canary"
    extra_capacity = "1 instance"
    stages = [(0, 0.05), (10, 0.25), (20, 1.0)]

    def __init__(self, p):
        self.p, self.aborted, self.share = p, False, 0.0
        self.bad_minutes = 0
        self.creq = self.cfail = self.breq = self.bfail = 0

    def plan(self, t):
        if self.aborted:
            self.share = 0.0
        else:
            for start, share in self.stages:
                if t >= start:
                    self.share = share
        return self.share, 0.0

    def observe(self, cr, cf, br, bf):
        """Automated canary analysis over all traffic since the canary started.

        Abort when the canary's error rate is higher than the stable version's
        by more than max(0.5 points, 3 standard errors), two minutes in a row.
        """
        if self.aborted or self.share >= 1.0:
            return False
        self.creq += cr
        self.cfail += cf
        self.breq += br
        self.bfail += bf
        if self.creq < self.p.canary_min_requests or self.breq == 0:
            return False
        base = max(self.bfail / self.breq, 0.001)
        margin = max(0.005, 3 * math.sqrt(base * (1 - base) / self.creq))
        if self.cfail / self.creq > base + margin:
            self.bad_minutes += 1
        else:
            self.bad_minutes = 0
        return self.bad_minutes >= 2

    def alarm(self, t):
        if not self.aborted:
            self.aborted = True
            return True
        return False



STRATEGIES = {"recreate": Recreate, "rolling": Rolling, "bluegreen": BlueGreen, "canary": Canary}


# ---------------------------------------------------------------- simulation

def simulate(cls, p: Params):
    rng = random.Random(p.seed)
    s = cls(p)
    fails_release = fails_total = 0
    over = 0
    detected = restored = full_at = None
    timeline_share, timeline_err = [], []
    peak = 0.0
    for t in range(p.minutes):
        share, down = s.plan(t)
        if full_at is None and share >= 1 and down == 0:
            full_at = t
        cr = cf = br = bf = 0
        failed = 0
        for _ in range(p.rpm):
            if rng.random() < down:
                failed += 1
                fails_release += 1
                continue
            if rng.random() < share:
                cr += 1
                if rng.random() < p.err_new:
                    cf += 1
                    fails_release += 1
            else:
                br += 1
                if rng.random() < p.err_old:
                    bf += 1
        failed += cf + bf
        fails_total += failed
        err = failed / p.rpm
        peak = max(peak, err)
        timeline_share.append(share if down < 1 else -1)
        timeline_err.append(err)

        # Alarm 1: overall error rate above threshold for N minutes in a row.
        over = over + 1 if err > p.threshold else 0
        fire = over >= p.alert_minutes
        # Alarm 2 (canary only): automated canary analysis.
        if isinstance(s, Canary) and s.observe(cr, cf, br, bf):
            fire = True
        if fire and detected is None and s.alarm(t):
            detected = t + 1          # the alarm is raised at the end of minute t
        if detected is not None and restored is None and share == 0 and down == 0:
            restored = t
    return {"name": s.name, "fails_release": fails_release, "fails_total": fails_total,
            "detected": detected, "restored": restored, "peak": peak, "full_at": full_at,
            "extra": s.extra_capacity, "share": timeline_share, "err": timeline_err}


def bar_share(x: float) -> str:
    if x < 0:
        return "X"            # outage minute
    if x == 0:
        return "."
    if x >= 1:
        return "#"
    return str(min(9, int(x * 10)) or 1)


def bar_err(x: float, threshold: float) -> str:
    if x >= 0.5:
        return "X"
    if x > threshold:
        return "!"
    if x > threshold / 4:
        return "-"
    return "."


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="\n".join(__doc__.splitlines()[2:]))
    ap.add_argument("--strategies", default="recreate,rolling,bluegreen,canary")
    ap.add_argument("--error-rate", type=float, default=0.20,
                    help="share of v2 requests that fail (default 0.20; 0 = a good release)")
    ap.add_argument("--base-error-rate", type=float, default=0.002,
                    help="normal error rate of v1 (default 0.002)")
    ap.add_argument("--threshold", type=float, default=0.02, help="alarm error rate (default 0.02)")
    ap.add_argument("--alert-minutes", type=int, default=2,
                    help="minutes above threshold before the alarm fires (default 2)")
    ap.add_argument("--rpm", type=int, default=1000, help="requests per minute (default 1000)")
    ap.add_argument("--instances", type=int, default=10)
    ap.add_argument("--canary-min-requests", type=int, default=100,
                    help="canary requests needed before the canary check decides (default 100)")
    ap.add_argument("--minutes", type=int, default=36, help="minutes to simulate (default 36)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    p = Params(a)
    names = [n for n in a.strategies.split(",") if n]
    for n in names:
        if n not in STRATEGIES:
            ap.error(f"unknown strategy {n!r}; choose from {', '.join(STRATEGIES)}")

    kind = "good release" if p.err_new == 0 else f"bad release: {p.err_new:.0%} of v2 requests fail"
    print(f"{kind}; health checks pass either way")
    print(f"traffic {p.rpm:,} req/min on {p.instances} instances; "
          f"alarm: error rate > {p.threshold:.1%} for {p.alert_minutes} min; seed {p.seed}\n")

    results = [simulate(STRATEGIES[n], p) for n in names]

    def m(x):
        return "never" if x is None else f"min {x}"

    print(f"{'strategy':<10} {'failed by release':>17} {'detected':>9} {'v2 gone':>8} "
          f"{'100% v2':>8} {'peak err':>9} {'extra capacity':>15}")
    print("-" * 82)
    for r in results:
        print(f"{r['name']:<10} {r['fails_release']:>17,} {m(r['detected']):>9} {m(r['restored']):>8} "
              f"{m(r['full_at']):>8} {r['peak']:>9.1%} {r['extra']:>15}")

    print("\ntimeline, one character per minute")
    print("  v2 traffic: . none  1-9 tenths  # all  X outage")
    print(f"  error rate: . low  - rising  ! above {p.threshold:.0%}  X above 50%")
    ruler = "".join(str(i // 10) if i % 10 == 0 else " " for i in range(p.minutes))
    print(f"  {'minute':<22}{ruler}")
    for r in results:
        print(f"  {r['name'] + ' v2 traffic':<22}{''.join(bar_share(x) for x in r['share'])}")
        print(f"  {r['name'] + ' error rate':<22}{''.join(bar_err(x, p.threshold) for x in r['err'])}")
    print("\n(all numbers are from a simple model with illustrative defaults)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
