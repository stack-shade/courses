#!/usr/bin/env python3
"""Time functions of known complexity on doubling inputs and read the growth ratio.

Run `python3 complexity.py --help` for the flags. Standard library only.
"""
import argparse
import bisect
import math
import random
import sys
import time


# ---------------------------------------------------------------------------
# Functions under test. Each takes a list of ints and returns something small.
# ---------------------------------------------------------------------------

def first_item(xs):
    """O(1): one index operation, whatever the size."""
    return xs[0]


def binary_search_last(xs):
    """O(log n): search a sorted list for its last value (xs must be sorted)."""
    target = xs[-1]
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def total(xs):
    """O(n): one pass with a Python-level loop."""
    s = 0
    for x in xs:
        s += x
    return s


def sort_copy(xs):
    """O(n log n): merge-based sort written in Python (no built-in sort)."""
    if len(xs) <= 1:
        return list(xs)
    mid = len(xs) // 2
    left, right = sort_copy(xs[:mid]), sort_copy(xs[mid:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    out.extend(left[i:])
    out.extend(right[j:])
    return out


def has_duplicate_pairs(xs):
    """O(n^2): compare every pair."""
    n = len(xs)
    for i in range(n):
        xi = xs[i]
        for j in range(i + 1, n):
            if xi == xs[j]:
                return True
    return False


def dedupe_with_set(xs):
    """O(n): keep first occurrences, membership test in a set."""
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def dedupe_with_list(xs):
    """Looks O(n) but is O(n^2): `x not in out` scans a list."""
    out = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


# name -> (function, expected class, exponent used for the ratio column, max n)
FUNCS = {
    "O(1) first_item": (first_item, "O(1)", 0.0, None),
    "O(log n) binary_search": (binary_search_last, "O(log n)", None, None),
    "O(n) total": (total, "O(n)", 1.0, None),
    "O(n log n) merge_sort": (sort_copy, "O(n log n)", None, None),
    "O(n^2) all_pairs": (has_duplicate_pairs, "O(n^2)", 2.0, 4000),
}


def make_input(n, rng):
    # distinct values so the all-pairs check never exits early (its worst case)
    xs = rng.sample(range(10 * n + 10), n)
    return xs


def time_call(fn, xs, repeats):
    """Best of `repeats` runs. The minimum is the least noisy estimate."""
    best = float("inf")
    loops = 1
    # make each sample at least ~2 ms long so the timer resolution does not dominate
    while True:
        t0 = time.perf_counter()
        for _ in range(loops):
            fn(xs)
        dt = time.perf_counter() - t0
        if dt >= 0.002 or loops >= 1 << 20:
            break
        loops *= 2
    best = dt / loops
    for _ in range(repeats - 1):
        t0 = time.perf_counter()
        for _ in range(loops):
            fn(xs)
        best = min(best, (time.perf_counter() - t0) / loops)
    return best


def time_call_once(fn, xs):
    t0 = time.perf_counter()
    fn(xs)
    return time.perf_counter() - t0


def expected_ratio(cls):
    return {"O(1)": "1.0", "O(log n)": "~1.1", "O(n)": "2.0",
            "O(n log n)": "~2.1", "O(n^2)": "4.0"}[cls]


def guess_class(ratio):
    if ratio < 1.3:
        return "O(1) or O(log n)"
    if ratio < 2.6:
        return "O(n) or O(n log n)"
    if ratio < 5.5:
        return "O(n^2)"
    return "O(n^3) or worse"


def fmt_time(t):
    if t < 1e-6:
        return "{:7.1f} ns".format(t * 1e9)
    if t < 1e-3:
        return "{:7.2f} us".format(t * 1e6)
    if t < 1:
        return "{:7.2f} ms".format(t * 1e3)
    return "{:7.2f} s ".format(t)


def run_table(name, fn, cls, sizes, repeats, rng, once=False, sort_input=False):
    print("\n{}   expected class {}, expected ratio per doubling {}".format(
        name, cls, expected_ratio(cls)))
    print("{:>9}  {:>11}  {:>7}  {}".format("n", "time", "ratio", "growth (bar = log scale)"))
    print("{:>9}  {:>11}  {:>7}  {}".format("-" * 9, "-" * 11, "-" * 7, "-" * 30))
    prev = None
    ratios = []
    rows = []
    for n in sizes:
        xs = make_input(n, rng)
        if sort_input:
            xs.sort()
        t = time_call_once(fn, xs) if once else time_call(fn, xs, repeats)
        ratio = t / prev if prev else None
        if ratio:
            ratios.append(ratio)
        rows.append((n, t, ratio))
        prev = t
    t_min = min(r[1] for r in rows)
    for n, t, ratio in rows:
        bar = "#" * max(1, int(round(4 * math.log2(t / t_min))) + 1)
        print("{:>9,}  {:>11}  {:>7}  {}".format(
            n, fmt_time(t), "{:.2f}".format(ratio) if ratio else "-", bar[:60]))
    if ratios:
        tail = ratios[-3:]
        med = sorted(tail)[len(tail) // 2]
        print("median ratio of last {} doublings: {:.2f}  ->  looks like {}".format(
            len(tail), med, guess_class(med)))


def self_test(rng):
    for trial in range(300):
        n = rng.randint(1, 60)
        xs = [rng.randint(-20, 20) for _ in range(n)]
        assert first_item(xs) == xs[0]
        assert total(xs) == sum(xs)
        assert sort_copy(xs) == sorted(xs)
        assert has_duplicate_pairs(xs) == (len(set(xs)) < len(xs))
        assert dedupe_with_set(xs) == list(dict.fromkeys(xs))
        assert dedupe_with_list(xs) == list(dict.fromkeys(xs))
        s = sorted(xs)
        assert binary_search_last(s) == bisect.bisect_left(s, s[-1])
    print("self-test passed: 300 random lists checked against sum, sorted, set, dict and bisect")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--start", type=int, default=1000, help="first input size")
    p.add_argument("--doublings", type=int, default=6, help="how many times to double n")
    p.add_argument("--repeats", type=int, default=5, help="take the best of this many samples")
    p.add_argument("--only", choices=["1", "logn", "n", "nlogn", "n2"], help="run one function")
    p.add_argument("--once", action="store_true",
                   help="Break it: time a single call, no repeats, no loop calibration")
    p.add_argument("--hidden-quadratic", action="store_true",
                   help="Break it: race dedupe with a set against dedupe with a list")
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return

    print("Timings are machine-dependent. Compare the ratio column, not the absolute times.")
    print("seed={}  repeats={}  python={}".format(
        args.seed, 1 if args.once else args.repeats, sys.version.split()[0]))

    sizes = [args.start * 2 ** k for k in range(args.doublings + 1)]

    if args.hidden_quadratic:
        qs = [s for s in sizes if s <= 16000]
        run_table("dedupe_with_set", dedupe_with_set, "O(n)", qs, args.repeats, rng, args.once)
        run_table("dedupe_with_list", dedupe_with_list, "O(n^2)", qs, args.repeats, rng, args.once)
        return

    key = {"1": "O(1) first_item", "logn": "O(log n) binary_search", "n": "O(n) total",
           "nlogn": "O(n log n) merge_sort", "n2": "O(n^2) all_pairs"}
    names = [key[args.only]] if args.only else list(FUNCS)
    for name in names:
        fn, cls, _, max_n = FUNCS[name]
        sz = sizes if max_n is None else [max_n >> k for k in range(3, -1, -1)]
        run_table(name, fn, cls, sz, args.repeats, rng, args.once,
                  sort_input=(fn is binary_search_last))


if __name__ == "__main__":
    main()
