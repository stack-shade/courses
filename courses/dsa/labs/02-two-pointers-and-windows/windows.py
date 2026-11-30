#!/usr/bin/env python3
"""Two pointers and sliding windows, each checked and raced against its brute force.

Problems:
  pair      sorted array, find a pair with a given sum
  partition three-way partition around a pivot (Dutch national flag)
  distinct  longest substring with no repeated character
  minsum    shortest subarray with sum >= target (positive numbers)

Run `python3 windows.py --help` for the flags. Standard library only.
"""
import argparse
import random
import string
import time


# ---------------------------------------------------------------------------
# Pair sum on a sorted array
# ---------------------------------------------------------------------------

def pair_two_pointers(xs, target, steps):
    lo, hi = 0, len(xs) - 1
    while lo < hi:
        steps[0] += 1
        s = xs[lo] + xs[hi]
        if s == target:
            return (lo, hi)
        if s < target:
            lo += 1
        else:
            hi -= 1
    return None


def pair_brute(xs, target, steps):
    n = len(xs)
    for i in range(n):
        for j in range(i + 1, n):
            steps[0] += 1
            if xs[i] + xs[j] == target:
                return (i, j)
    return None


# ---------------------------------------------------------------------------
# Three-way partition
# ---------------------------------------------------------------------------

def partition3(xs, pivot, steps):
    """Rearrange in place: < pivot, == pivot, > pivot. One pass, O(1) extra space."""
    lo, mid, hi = 0, 0, len(xs) - 1
    while mid <= hi:
        steps[0] += 1
        if xs[mid] < pivot:
            xs[lo], xs[mid] = xs[mid], xs[lo]
            lo += 1
            mid += 1
        elif xs[mid] > pivot:
            xs[mid], xs[hi] = xs[hi], xs[mid]
            hi -= 1
        else:
            mid += 1
    return xs


def is_partitioned(xs, pivot):
    state = 0  # 0: in "<" part, 1: in "==" part, 2: in ">" part
    for x in xs:
        k = 0 if x < pivot else (1 if x == pivot else 2)
        if k < state:
            return False
        state = k
    return True


# ---------------------------------------------------------------------------
# Longest substring without a repeated character
# ---------------------------------------------------------------------------

def distinct_window(s, steps, shrink_with_if=False):
    last = {}
    best = start = 0
    count = {}
    left = 0
    for right, ch in enumerate(s):
        count[ch] = count.get(ch, 0) + 1
        if shrink_with_if:
            # BUG on purpose: shrinks at most one step per character
            if count[ch] > 1:
                steps[0] += 1
                count[s[left]] -= 1
                left += 1
        else:
            while count[ch] > 1:
                steps[0] += 1
                count[s[left]] -= 1
                left += 1
        steps[0] += 1
        if right - left + 1 > best:
            best, start = right - left + 1, left
    return best, s[start:start + best]


def distinct_brute(s, steps):
    best = 0
    n = len(s)
    for i in range(n):
        seen = set()
        for j in range(i, n):
            steps[0] += 1
            if s[j] in seen:
                break
            seen.add(s[j])
            best = max(best, j - i + 1)
    return best


# ---------------------------------------------------------------------------
# Shortest subarray with sum >= target
# ---------------------------------------------------------------------------

def minsum_window(xs, target, steps):
    """Correct only when every value is positive."""
    best = None
    left = 0
    total = 0
    for right, x in enumerate(xs):
        total += x
        steps[0] += 1
        while total >= target and left <= right:
            steps[0] += 1
            length = right - left + 1
            if best is None or length < best:
                best = length
            total -= xs[left]
            left += 1
    return best


def minsum_brute(xs, target, steps):
    """Try every start and every end: O(n^2). Correct for any sign."""
    best = None
    n = len(xs)
    for i in range(n):
        total = 0
        for j in range(i, n):
            steps[0] += 1
            total += xs[j]
            if total >= target and (best is None or j - i + 1 < best):
                best = j - i + 1
    return best


# ---------------------------------------------------------------------------
# Inputs, tests and the race
# ---------------------------------------------------------------------------

def sorted_input(n, rng):
    return sorted(rng.randint(-5 * n, 5 * n) for _ in range(n))


def text_input(n, rng, alphabet=26):
    letters = string.ascii_lowercase[:alphabet]
    return "".join(rng.choice(letters) for _ in range(n))


def self_test(rng, trials):
    z = [0]
    for _ in range(trials):
        n = rng.randint(0, 40)
        xs = sorted(rng.randint(-30, 30) for _ in range(n))
        t = rng.randint(-60, 60)
        a = pair_two_pointers(xs, t, z)
        b = pair_brute(xs, t, z)
        assert (a is None) == (b is None), (xs, t)
        if a:
            assert a[0] < a[1] and xs[a[0]] + xs[a[1]] == t

        ys = [rng.randint(0, 6) for _ in range(n)]
        piv = rng.randint(0, 6)
        out = partition3(list(ys), piv, z)
        assert sorted(out) == sorted(ys) and is_partitioned(out, piv)

        s = text_input(n, rng, alphabet=rng.randint(1, 8))
        length, sub = distinct_window(s, z)
        assert length == distinct_brute(s, z) and len(set(sub)) == len(sub) == length

        ps = [rng.randint(1, 20) for _ in range(n)]
        tgt = rng.randint(1, 120)
        assert minsum_window(ps, tgt, z) == minsum_brute(ps, tgt, z)
    print("self-test passed: {} random cases per problem, each checked against brute force".format(trials))


def race(name, fast, slow, rng, n, make_args):
    args = make_args(n, rng)
    s1, s2 = [0], [0]
    t0 = time.perf_counter()
    r1 = fast(*args, s1)
    t1 = time.perf_counter()
    r2 = slow(*args, s2)
    t2 = time.perf_counter()
    return name, n, s1[0], s2[0], t1 - t0, t2 - t1, r1, r2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--n", type=int, default=3000, help="input size for the race")
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--trials", type=int, default=500, help="random cases per problem in --test")
    p.add_argument("--demo", action="store_true", help="trace each pattern on a tiny input")
    p.add_argument("--unsorted", action="store_true",
                   help="Break it: run two-pointer pair sum on unsorted arrays")
    p.add_argument("--negatives", action="store_true",
                   help="Break it: allow negative numbers in the min-length window")
    p.add_argument("--shrink-with-if", action="store_true",
                   help="Break it: shrink the distinct window with `if` instead of `while`")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng, args.trials)
        return

    if args.demo:
        demo()
        return

    if args.unsorted or args.negatives or args.shrink_with_if:
        break_it(args, rng)
        return

    n = args.n
    rows = []
    # worst case for pair sum: no pair exists (odd target, all values even)
    rows.append(race("pair sum (no pair)", pair_two_pointers, pair_brute, rng, n,
                     lambda n, r: ([2 * v for v in sorted_input(n, r)], 1)))
    rows.append(race("longest distinct", lambda s, st: distinct_window(s, st)[0],
                     distinct_brute, rng, n, lambda n, r: (text_input(n, r),)))
    rows.append(race("min window sum", minsum_window, minsum_brute, rng, n,
                     lambda n, r: ([r.randint(1, 100) for _ in range(n)], 50 * n // 10)))
    print("Race on n = {:,} (seed {}). Steps are exact; times are machine-dependent.\n".format(n, args.seed))
    hdr = "{:<20} {:>12} {:>12} {:>9} {:>10} {:>10} {:>8}"
    print(hdr.format("problem", "fast steps", "brute steps", "ratio", "fast", "brute", "agree"))
    print(hdr.format("-" * 20, "-" * 12, "-" * 12, "-" * 9, "-" * 10, "-" * 10, "-" * 8))
    for name, n_, a, b, ta, tb, r1, r2 in rows:
        agree = (r1 is None) == (r2 is None) if name.startswith("pair") else r1 == r2
        print("{:<20} {:>12,} {:>12,} {:>8.0f}x {:>8.2f}ms {:>8.1f}ms {:>8}".format(
            name, a, b, b / max(a, 1), ta * 1e3, tb * 1e3, "yes" if agree else "NO"))
    xs = [rng.randint(0, 2) for _ in range(n)]
    st = [0]
    partition3(xs, 1, st)
    print("\npartition3 on {:,} values in 0..2: {:,} steps (one per element), partitioned={}".format(
        n, st[0], is_partitioned(xs, 1)))


def demo():
    target = 14
    print("Pair sum, target {}, on a sorted array [1, 2, 3, 4, 6, 8, 9]:".format(target))
    xs = [1, 2, 3, 4, 6, 8, 9]
    lo, hi = 0, len(xs) - 1
    print("  {:>3} {:>3} {:>5}   move".format("lo", "hi", "sum"))
    while lo < hi:
        s = xs[lo] + xs[hi]
        move = "found" if s == target else ("lo += 1 (too small)" if s < target else "hi -= 1 (too big)")
        print("  {:>3} {:>3} {:>5}   {}".format(lo, hi, s, move))
        if s == target:
            break
        if s < target:
            lo += 1
        else:
            hi -= 1

    print("\nLongest substring without repeats in 'abcabcbb':")
    s = "abcabcbb"
    count, left, best = {}, 0, 0
    print("  right ch  window      best")
    for right, ch in enumerate(s):
        count[ch] = count.get(ch, 0) + 1
        while count[ch] > 1:
            count[s[left]] -= 1
            left += 1
        best = max(best, right - left + 1)
        bar = "." * left + "[" + s[left:right + 1] + "]" + "." * (len(s) - right - 1)
        print("  {:>5} {:>2}  {:<11} {:>4}".format(right, ch, bar, best))


def break_it(args, rng):
    trials = 2000
    if args.unsorted:
        wrong = 0
        for _ in range(trials):
            xs = [rng.randint(-50, 50) for _ in range(30)]
            t = rng.randint(-60, 60)
            a = pair_two_pointers(xs, t, [0])
            b = pair_brute(xs, t, [0])
            if (a is None) != (b is None):
                wrong += 1
        print("two-pointer pair sum on UNSORTED input: {:,} of {:,} answers wrong ({:.0%})".format(
            wrong, trials, wrong / trials))
        print("Every miss is 'no pair' when a pair exists: the pointer moves throw away good candidates.")
    if args.negatives:
        wrong = 0
        example = None
        for _ in range(trials):
            xs = [rng.randint(-20, 20) for _ in range(rng.randint(3, 12))]
            t = rng.randint(1, 40)
            a = minsum_window(xs, t, [0])
            b = minsum_brute(xs, t, [0])
            if a != b:
                wrong += 1
                if example is None or len(str(xs)) < len(str(example[0])):
                    example = (xs, t, a, b)
        print("min-length window with NEGATIVE numbers: {:,} of {:,} answers wrong ({:.0%})".format(
            wrong, trials, wrong / trials))
        if example:
            xs, t, a, b = example
            print("example: xs={} target={}  window says {}, brute force says {}".format(xs, t, a, b))
    if args.shrink_with_if:
        wrong = 0
        example = None
        for _ in range(trials):
            s = text_input(rng.randint(5, 14), rng, alphabet=4)
            a = distinct_window(s, [0], shrink_with_if=True)[0]
            b = distinct_brute(s, [0])
            if a != b:
                wrong += 1
                if example is None or len(s) < len(example[0]):
                    example = (s, a, b)
        print("distinct window shrinking with `if`: {:,} of {:,} answers wrong ({:.0%})".format(
            wrong, trials, wrong / trials))
        if example:
            print("example: s='{}'  window says {}, brute force says {}".format(*example))


if __name__ == "__main__":
    main()
