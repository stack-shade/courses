#!/usr/bin/env python3
"""Five sorts with comparison and write counters, raced on four kinds of input.

Sorts: insertion, selection, merge, quick, heap.
Inputs: random, sorted, reversed, few-unique.

Run `python3 sorts.py --help` for the flags. Standard library only.
"""
import argparse
import random
import sys
import time


class Counter:
    __slots__ = ("cmp", "writes")

    def __init__(self):
        self.cmp = 0
        self.writes = 0


def insertion_sort(a, c, **_):
    for i in range(1, len(a)):
        x = a[i]
        j = i - 1
        while j >= 0:
            c.cmp += 1
            if a[j] > x:
                a[j + 1] = a[j]
                c.writes += 1
                j -= 1
            else:
                break
        a[j + 1] = x
        c.writes += 1


def selection_sort(a, c, **_):
    n = len(a)
    for i in range(n - 1):
        m = i
        for j in range(i + 1, n):
            c.cmp += 1
            if a[j] < a[m]:
                m = j
        if m != i:
            a[i], a[m] = a[m], a[i]
            c.writes += 2


def merge_sort(a, c, **_):
    buf = a[:]

    def rec(lo, hi):
        if hi - lo <= 1:
            return
        mid = (lo + hi) // 2
        rec(lo, mid)
        rec(mid, hi)
        buf[lo:hi] = a[lo:hi]
        i, j, k = lo, mid, lo
        while i < mid and j < hi:
            c.cmp += 1
            if buf[i] <= buf[j]:      # <= keeps equal keys in order: stable
                a[k] = buf[i]
                i += 1
            else:
                a[k] = buf[j]
                j += 1
            k += 1
            c.writes += 1
        while i < mid:
            a[k] = buf[i]
            i += 1
            k += 1
            c.writes += 1
        while j < hi:
            a[k] = buf[j]
            j += 1
            k += 1
            c.writes += 1

    rec(0, len(a))


def quick_sort(a, c, pivot="random", partition="three-way", rng=None, **_):
    rng = rng or random.Random(0)
    # explicit stack instead of recursion, so a bad pivot cannot hit Python's recursion limit
    stack = [(0, len(a) - 1)]
    while stack:
        lo, hi = stack.pop()
        if lo >= hi:
            continue
        if pivot == "last":
            p = hi
        elif pivot == "random":
            p = rng.randint(lo, hi)
        else:  # median of three
            mid = (lo + hi) // 2
            trio = sorted([(a[lo], lo), (a[mid], mid), (a[hi], hi)])
            c.cmp += 3
            p = trio[1][1]
        a[p], a[hi] = a[hi], a[p]
        c.writes += 2
        pv = a[hi]
        if partition == "lomuto":
            i = lo
            for j in range(lo, hi):
                c.cmp += 1
                if a[j] < pv:
                    a[i], a[j] = a[j], a[i]
                    c.writes += 2
                    i += 1
            a[i], a[hi] = a[hi], a[i]
            c.writes += 2
            left, right = (lo, i - 1), (i + 1, hi)
        else:  # three-way: < pv, == pv, > pv
            lt, i, gt = lo, lo, hi
            while i <= gt:
                c.cmp += 1
                if a[i] < pv:
                    a[lt], a[i] = a[i], a[lt]
                    c.writes += 2
                    lt += 1
                    i += 1
                elif a[i] > pv:
                    c.cmp += 1
                    a[i], a[gt] = a[gt], a[i]
                    c.writes += 2
                    gt -= 1
                else:
                    c.cmp += 1
                    i += 1
            left, right = (lo, lt - 1), (gt + 1, hi)
        stack.append(left)
        stack.append(right)


def heap_sort(a, c, **_):
    n = len(a)

    def sift(i, size):
        while True:
            l = 2 * i + 1
            if l >= size:
                return
            big = l
            if l + 1 < size:
                c.cmp += 1
                if a[l + 1] > a[l]:
                    big = l + 1
            c.cmp += 1
            if a[big] <= a[i]:
                return
            a[i], a[big] = a[big], a[i]
            c.writes += 2
            i = big

    for i in range(n // 2 - 1, -1, -1):
        sift(i, n)
    for end in range(n - 1, 0, -1):
        a[0], a[end] = a[end], a[0]
        c.writes += 2
        sift(0, end)


SORTS = {
    "insertion": insertion_sort,
    "selection": selection_sort,
    "merge": merge_sort,
    "quick": quick_sort,
    "heap": heap_sort,
}


def make_data(kind, n, rng):
    if kind == "random":
        return [rng.randint(0, 10 * n) for _ in range(n)]
    if kind == "sorted":
        return list(range(n))
    if kind == "reversed":
        return list(range(n, 0, -1))
    if kind == "few-unique":
        return [rng.randint(0, 4) for _ in range(n)]
    if kind == "all-equal":
        return [7] * n
    raise ValueError(kind)


def self_test(rng):
    for trial in range(400):
        n = rng.randint(0, 60)
        data = [rng.randint(0, rng.choice([3, 50, 1000])) for _ in range(n)]
        for name, fn in SORTS.items():
            for opts in ([{}] if name != "quick" else
                         [{"pivot": p, "partition": q} for p in ("last", "random", "median3")
                          for q in ("lomuto", "three-way")]):
                a = data[:]
                fn(a, Counter(), rng=random.Random(trial), **opts)
                assert a == sorted(data), (name, opts, data)
    # stability: sort (key, original index) pairs by key only
    for name in ("insertion", "merge"):
        pairs = [(rng.randint(0, 3), i) for i in range(50)]
        keys = [Key(k, i) for k, i in pairs]
        SORTS[name](keys, Counter())
        assert [(k.k, k.i) for k in keys] == sorted(pairs, key=lambda p: p[0])
    print("self-test passed: 5 sorts (6 quicksort variants) on 400 random lists match sorted(); "
          "insertion and merge are stable")


class Key:
    """Compares by k only, so equal keys can be told apart by i."""
    __slots__ = ("k", "i")

    def __init__(self, k, i):
        self.k, self.i = k, i

    def __lt__(self, o):
        return self.k < o.k

    def __gt__(self, o):
        return self.k > o.k

    def __le__(self, o):
        return self.k <= o.k


def stability_demo():
    pairs = [(2, "a"), (1, "b"), (2, "c"), (1, "d"), (2, "e"), (1, "f")]
    print("Stability: sort records by number only. Letters show the original order.")
    print("  input       " + " ".join("{}{}".format(k, t) for k, t in pairs))
    for name in ("insertion", "selection", "merge", "heap"):
        keys = [Key(k, t) for k, t in pairs]
        SORTS[name](keys, Counter())
        out = " ".join("{}{}".format(x.k, x.i) for x in keys)
        ones = [x.i for x in keys if x.k == 1]
        stable = ones == ["b", "d", "f"] and [x.i for x in keys if x.k == 2] == ["a", "c", "e"]
        print("  {:<11} {}   {}".format(name, out, "stable" if stable else "NOT stable"))


def race(n, kinds, sorts, rng, quick_opts):
    print("n = {:,}. Comparisons and writes are exact for this seed; times are machine-dependent.\n".format(n))
    hdr = "{:<11} {:<11} {:>13} {:>13} {:>10}"
    print(hdr.format("data", "sort", "comparisons", "writes", "time"))
    print(hdr.format("-" * 11, "-" * 11, "-" * 13, "-" * 13, "-" * 10))
    for kind in kinds:
        base = make_data(kind, n, rng)
        for name in sorts:
            a = base[:]
            c = Counter()
            t0 = time.perf_counter()
            SORTS[name](a, c, rng=random.Random(1), **(quick_opts if name == "quick" else {}))
            dt = time.perf_counter() - t0
            assert a == sorted(base)
            label = name if name != "quick" else "quick*"
            print(hdr.format(kind, label, "{:,}".format(c.cmp), "{:,}".format(c.writes),
                             "{:.1f} ms".format(dt * 1e3)))
        print()
    print("* quick = pivot {pivot}, partition {partition}".format(**quick_opts))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=11)
    p.add_argument("--n", type=int, default=1000)
    p.add_argument("--data", choices=["random", "sorted", "reversed", "few-unique", "all-equal"],
                   action="append", help="input kind; repeat the flag for several (default: four kinds)")
    p.add_argument("--sorts", default="insertion,selection,merge,quick,heap",
                   help="comma-separated list of sorts to race")
    p.add_argument("--pivot", choices=["random", "last", "median3"], default="random",
                   help="Break it: quicksort pivot rule")
    p.add_argument("--partition", choices=["three-way", "lomuto"], default="three-way",
                   help="Break it: quicksort partition scheme")
    p.add_argument("--stability", action="store_true", help="show which sorts are stable")
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return
    if args.stability:
        stability_demo()
        return
    kinds = args.data or ["random", "sorted", "reversed", "few-unique"]
    sorts = [s.strip() for s in args.sorts.split(",")]
    for s in sorts:
        if s not in SORTS:
            p.error("unknown sort {!r}".format(s))
    race(args.n, kinds, sorts, rng, {"pivot": args.pivot, "partition": args.partition})


if __name__ == "__main__":
    main()
