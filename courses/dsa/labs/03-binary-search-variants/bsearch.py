#!/usr/bin/env python3
"""Binary search variants, fuzzed against a linear scan and the bisect module.

  lower_bound(xs, t)  first index i with xs[i] >= t   (bisect_left)
  upper_bound(xs, t)  first index i with xs[i] >  t   (bisect_right)
  min_capacity(w, d)  search on the answer: smallest ship capacity that moves
                      all package weights w, in order, within d days

Run `python3 bsearch.py --help` for the flags. Standard library only.
"""
import argparse
import bisect
import math
import random

BUGS = ("none", "hi-len-minus-1", "lo-equals-mid", "le-instead-of-lt")


class Probe:
    """Counts loop iterations and stops runaway loops."""

    def __init__(self, limit=10_000):
        self.count = 0
        self.limit = limit

    def tick(self):
        self.count += 1
        if self.count > self.limit:
            raise RuntimeError("no progress after {} iterations (infinite loop)".format(self.limit))


def lower_bound(xs, t, probe=None, bug="none"):
    """Half-open range [lo, hi). Invariant: xs[:lo] < t and xs[hi:] >= t."""
    probe = probe or Probe()
    lo = 0
    hi = len(xs) - 1 if bug == "hi-len-minus-1" else len(xs)
    while lo < hi:
        probe.tick()
        mid = (lo + hi) // 2
        if (xs[mid] <= t) if bug == "le-instead-of-lt" else (xs[mid] < t):
            lo = mid if bug == "lo-equals-mid" else mid + 1
        else:
            hi = mid
    return lo


def upper_bound(xs, t, probe=None):
    """Invariant: xs[:lo] <= t and xs[hi:] > t."""
    probe = probe or Probe()
    lo, hi = 0, len(xs)
    while lo < hi:
        probe.tick()
        mid = (lo + hi) // 2
        if xs[mid] <= t:
            lo = mid + 1
        else:
            hi = mid
    return lo


def lower_linear(xs, t):
    for i, x in enumerate(xs):
        if x >= t:
            return i
    return len(xs)


def upper_linear(xs, t):
    for i, x in enumerate(xs):
        if x > t:
            return i
    return len(xs)


# ---------------------------------------------------------------------------
# Search on the answer
# ---------------------------------------------------------------------------

def days_needed(weights, cap):
    days, load = 1, 0
    for w in weights:
        if load + w > cap:
            days += 1
            load = 0
        load += w
    return days


def min_capacity(weights, d, probe=None, lo_override=None):
    """Smallest cap with days_needed(cap) <= d. The predicate is monotone in cap."""
    probe = probe or Probe()
    lo = max(weights) if lo_override is None else lo_override  # below this one package cannot fit
    hi = sum(weights)                                           # one day always works
    while lo < hi:
        probe.tick()
        mid = (lo + hi) // 2
        if days_needed(weights, mid) <= d:
            hi = mid
        else:
            lo = mid + 1
    return lo


def min_capacity_linear(weights, d):
    cap = max(weights)
    while days_needed(weights, cap) > d:
        cap += 1
    return cap


# ---------------------------------------------------------------------------

def fuzz(rng, trials, bug="none", verbose=True):
    fails = []
    for _ in range(trials):
        n = rng.randint(0, 12)
        xs = sorted(rng.randint(0, 9) for _ in range(n))
        t = rng.randint(-1, 10)
        try:
            got = lower_bound(xs, t, Probe(200), bug=bug)
        except RuntimeError as e:
            got = "loop"
            fails.append((xs, t, got, lower_linear(xs, t)))
            continue
        want = lower_linear(xs, t)
        if got != want:
            fails.append((xs, t, got, want))
        if bug == "none":
            assert got == bisect.bisect_left(xs, t) == want
            u = upper_bound(xs, t)
            assert u == upper_linear(xs, t) == bisect.bisect_right(xs, t)
    return fails


def self_test(rng, trials):
    fails = fuzz(rng, trials)
    assert not fails, fails[:3]
    for _ in range(300):
        w = [rng.randint(1, 30) for _ in range(rng.randint(1, 15))]
        d = rng.randint(1, len(w))
        assert min_capacity(w, d) == min_capacity_linear(w, d), (w, d)
    print("self-test passed: {:,} lower/upper bound cases vs linear scan and bisect, "
          "300 capacity cases vs linear search".format(trials))


def show_probes(rng):
    print("Loop iterations for lower_bound on sorted lists (target not present, worst case).")
    print("{:>12}  {:>10}  {:>14}  {:>16}".format("n", "binary", "ceil(log2 n+1)", "linear scan"))
    print("{:>12}  {:>10}  {:>14}  {:>16}".format("-" * 12, "-" * 10, "-" * 14, "-" * 16))
    for n in (10, 100, 1_000, 10_000, 100_000, 1_000_000):
        xs = list(range(0, 2 * n, 2))     # even numbers
        worst = 0
        for t in (-1, 2 * n + 1, n | 1, 1, 2 * n - 1):  # odd targets: never present
            pr = Probe(10 ** 7)
            lower_bound(xs, t, pr)
            worst = max(worst, pr.count)
        print("{:>12,}  {:>10}  {:>14}  {:>16,}".format(n, worst, math.ceil(math.log2(n + 1)), n))


def trace(xs, t):
    print("\nTrace: lower_bound({}, {})".format(xs, t))
    print("   lo  hi  mid  xs[mid]  decision         range")
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        go_right = xs[mid] < t
        cells = "".join("[" if i == lo else " " for i in range(len(xs) + 1))
        row = []
        for i, x in enumerate(xs):
            mark = "^" if i == mid else " "
            row.append("{:>2}{}".format(x, mark) if lo <= i < hi else " ..")
        decision = "xs[mid] < t: lo=mid+1" if go_right else "xs[mid] >= t: hi=mid "
        print("  {:>3} {:>3} {:>4} {:>8}  {}  {}".format(lo, hi, mid, xs[mid], decision, "".join(row)))
        if go_right:
            lo = mid + 1
        else:
            hi = mid
    print("  answer: index {} (bisect_left says {})".format(lo, bisect.bisect_left(xs, t)))


def capacity_table(rng):
    weights = [rng.randint(1, 50) for _ in range(40)]
    print("\nSearch on the answer: 40 packages, weights 1..50 (seeded), total {} kg, max {} kg".format(
        sum(weights), max(weights)))
    print("{:>6}  {:>10}  {:>11}  {:>16}".format("days", "min cap", "bin probes", "linear tries"))
    print("{:>6}  {:>10}  {:>11}  {:>16}".format("-" * 6, "-" * 10, "-" * 11, "-" * 16))
    for d in (1, 2, 5, 10, 20, 40):
        pr = Probe()
        cap = min_capacity(weights, d, pr)
        lin = min_capacity_linear(weights, d)
        assert cap == lin
        print("{:>6}  {:>10}  {:>11}  {:>16,}".format(d, cap, pr.count, lin - max(weights) + 1))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=3)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--trials", type=int, default=20_000, help="fuzz cases")
    p.add_argument("--bug", choices=BUGS, default="none",
                   help="Break it: fuzz a lower_bound with one classic mistake")
    p.add_argument("--bad-low", type=int, default=None,
                   help="Break it: start the capacity search at this low value instead of max(weights)")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng, args.trials)
        return

    if args.bug != "none":
        fails = fuzz(rng, args.trials, bug=args.bug)
        print("bug '{}': {:,} of {:,} fuzz cases fail".format(args.bug, len(fails), args.trials))
        if fails:
            uniq = sorted({(tuple(f[0]), f[1]): f for f in fails}.values(),
                          key=lambda f: (len(f[0]), f[0], f[1]))
            print("\nsmallest distinct failing cases:")
            print("  {:<32} {:>4} {:>8} {:>8}".format("xs", "t", "got", "want"))
            for xs, t, got, want in uniq[:5]:
                print("  {:<32} {:>4} {:>8} {:>8}".format(str(xs), t, str(got), want))
        return

    if args.bad_low is not None:
        weights = [rng.randint(1, 50) for _ in range(40)]
        print("weights max {} kg. Starting the search at lo = {} instead.".format(max(weights), args.bad_low))
        print("{:>6}  {:>12}  {:>12}  {}".format("days", "binary", "correct", "ok"))
        for d in (1, 5, 10, 20, 40):
            got = min_capacity(weights, d, lo_override=args.bad_low)
            want = min_capacity_linear(weights, d)
            print("{:>6}  {:>12}  {:>12}  {}".format(d, got, want, "yes" if got == want else "NO"))
        return

    show_probes(rng)
    trace([1, 3, 3, 3, 5, 8, 9, 12], 3)
    trace([1, 3, 3, 3, 5, 8, 9, 12], 4)
    capacity_table(rng)


if __name__ == "__main__":
    main()
