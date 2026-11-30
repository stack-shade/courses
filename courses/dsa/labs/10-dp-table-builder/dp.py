#!/usr/bin/env python3
"""Fill, print and walk back three dynamic programming tables:
longest common subsequence, edit distance and 0/1 knapsack.

Run `python3 dp.py --help` for the flags. Standard library only.
"""
import argparse
import itertools
import random
import sys
import time


# ---------------------------------------------------------------------------
# Longest common subsequence
# ---------------------------------------------------------------------------

def lcs_table(a, b):
    """T[i][j] = LCS length of a[:i] and b[:j]."""
    T = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                T[i][j] = T[i - 1][j - 1] + 1
            else:
                T[i][j] = max(T[i - 1][j], T[i][j - 1])
    return T


def lcs_walk(T, a, b):
    """Walk back from the bottom-right corner. Returns the subsequence and the cells visited."""
    i, j = len(a), len(b)
    out, cells = [], []
    while i > 0 and j > 0:
        cells.append((i, j))
        if a[i - 1] == b[j - 1]:
            out.append(a[i - 1])
            i -= 1
            j -= 1
        elif T[i - 1][j] >= T[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return "".join(reversed(out)), cells


def lcs_brute(a, b):
    """Try every subsequence of the shorter string, longest first."""
    if len(a) > len(b):
        a, b = b, a
    for k in range(len(a), -1, -1):
        for idx in itertools.combinations(range(len(a)), k):
            s = "".join(a[i] for i in idx)
            if is_subsequence(s, b):
                return k
    return 0


def is_subsequence(s, t):
    it = iter(t)
    return all(ch in it for ch in s)


# ---------------------------------------------------------------------------
# Edit distance (insert, delete, replace, each cost 1)
# ---------------------------------------------------------------------------

def edit_table(a, b):
    T = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        T[i][0] = i
    for j in range(len(b) + 1):
        T[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            same = a[i - 1] == b[j - 1]
            T[i][j] = min(T[i - 1][j] + 1,                    # delete a[i-1]
                          T[i][j - 1] + 1,                    # insert b[j-1]
                          T[i - 1][j - 1] + (0 if same else 1))  # keep or replace
    return T


def edit_walk(T, a, b):
    i, j = len(a), len(b)
    ops, cells = [], []
    while i > 0 or j > 0:
        cells.append((i, j))
        if i > 0 and j > 0 and a[i - 1] == b[j - 1] and T[i][j] == T[i - 1][j - 1]:
            ops.append("keep {}".format(a[i - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and j > 0 and T[i][j] == T[i - 1][j - 1] + 1:
            ops.append("replace {} -> {}".format(a[i - 1], b[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and T[i][j] == T[i - 1][j] + 1:
            ops.append("delete {}".format(a[i - 1]))
            i -= 1
        else:
            ops.append("insert {}".format(b[j - 1]))
            j -= 1
    cells.append((0, 0))
    return list(reversed(ops)), cells


def edit_naive(a, b, calls):
    """Plain recursion, no memo: exponential."""
    calls[0] += 1
    if not a:
        return len(b)
    if not b:
        return len(a)
    if a[-1] == b[-1]:
        return edit_naive(a[:-1], b[:-1], calls)
    return 1 + min(edit_naive(a[:-1], b, calls), edit_naive(a, b[:-1], calls),
                   edit_naive(a[:-1], b[:-1], calls))


def edit_memo(a, b, calls):
    memo = {}

    def go(i, j):
        calls[0] += 1
        if (i, j) in memo:
            return memo[(i, j)]
        if i == 0 or j == 0:
            r = i + j
        elif a[i - 1] == b[j - 1]:
            r = go(i - 1, j - 1)
        else:
            r = 1 + min(go(i - 1, j), go(i, j - 1), go(i - 1, j - 1))
        memo[(i, j)] = r
        return r

    return go(len(a), len(b))


# ---------------------------------------------------------------------------
# 0/1 knapsack
# ---------------------------------------------------------------------------

def knap_table(items, cap):
    """T[i][c] = best value using the first i items with capacity c."""
    T = [[0] * (cap + 1) for _ in range(len(items) + 1)]
    for i in range(1, len(items) + 1):
        w, v = items[i - 1][1], items[i - 1][2]
        for c in range(cap + 1):
            T[i][c] = T[i - 1][c]
            if w <= c and T[i - 1][c - w] + v > T[i][c]:
                T[i][c] = T[i - 1][c - w] + v
    return T


def knap_walk(T, items, cap):
    chosen, c = [], cap
    for i in range(len(items), 0, -1):
        if T[i][c] != T[i - 1][c]:       # value changed, so item i-1 was taken
            chosen.append(items[i - 1])
            c -= items[i - 1][1]
    return list(reversed(chosen))


def knap_1d(items, cap, ascending=False):
    """Space-saving version with one row. Capacity must run DOWNWARDS for 0/1 knapsack."""
    best = [0] * (cap + 1)
    for _, w, v in items:
        rng = range(w, cap + 1) if ascending else range(cap, w - 1, -1)
        for c in rng:
            best[c] = max(best[c], best[c - w] + v)
    return best[cap]


def knap_brute(items, cap):
    best = 0
    for mask in range(1 << len(items)):
        w = v = 0
        for i, (_, wi, vi) in enumerate(items):
            if mask >> i & 1:
                w += wi
                v += vi
        if w <= cap:
            best = max(best, v)
    return best


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

def print_table(T, row_labels, col_labels, highlight=(), width=3, corner=""):
    hl = set(highlight)
    print(" " * 6 + "".join(str(c).rjust(width + 1) for c in col_labels))
    for i, row in enumerate(T):
        cells = []
        for j, x in enumerate(row):
            s = str(x)
            cells.append(("[" + s + "]").rjust(width + 1) if (i, j) in hl else (s + " ").rjust(width + 1))
        print(str(row_labels[i]).rjust(5) + " " + "".join(cells))


def show_lcs(a, b):
    T = lcs_table(a, b)
    sub, cells = lcs_walk(T, a, b)
    print("LCS of '{}' and '{}'.  T[i][j] = LCS length of a[:i], b[:j].  [x] = walk-back path".format(a, b))
    print_table(T, ["-"] + list(a), ["-"] + list(b), highlight=cells)
    print("LCS length {} : '{}'   (brute force over subsequences says {})\n".format(
        T[-1][-1], sub, lcs_brute(a, b) if min(len(a), len(b)) <= 14 else "skipped"))


def show_edit(a, b):
    T = edit_table(a, b)
    ops, cells = edit_walk(T, a, b)
    print("Edit distance '{}' -> '{}'.  T[i][j] = edits to turn a[:i] into b[:j]".format(a, b))
    print_table(T, ["-"] + list(a), ["-"] + list(b), highlight=cells)
    calls = [0]
    memo_answer = edit_memo(a, b, calls)
    print("distance {}   (memoised recursion says {})".format(T[-1][-1], memo_answer))
    print("edits: " + ", ".join(o for o in ops if not o.startswith("keep")))
    print()


def show_knap(items, cap):
    T = knap_table(items, cap)
    chosen = knap_walk(T, items, cap)
    print("0/1 knapsack, capacity {}.  T[i][c] = best value from the first i items within capacity c".format(cap))
    print("items: " + ", ".join("{}(w={},v={})".format(n, w, v) for n, w, v in items))
    labels = ["-"] + [n for n, _, _ in items]
    path, c = [], cap
    for i in range(len(items), -1, -1):
        path.append((i, c))
        if i and T[i][c] != T[i - 1][c]:
            c -= items[i - 1][1]
    print_table(T, labels, list(range(cap + 1)), highlight=path)
    print("best value {} with {} (weight {})   brute force over all {} subsets says {}\n".format(
        T[-1][-1], " + ".join(n for n, _, _ in chosen), sum(w for _, w, _ in chosen),
        2 ** len(items), knap_brute(items, cap)))


DEFAULT_ITEMS = [("A", 1, 1), ("B", 3, 4), ("C", 4, 5), ("D", 5, 7)]


def random_word(rng, n, alphabet="ACGT"):
    return "".join(rng.choice(alphabet) for _ in range(n))


def self_test(rng):
    for _ in range(300):
        a = random_word(rng, rng.randint(0, 8), "abc")
        b = random_word(rng, rng.randint(0, 8), "abc")
        T = lcs_table(a, b)
        sub, _ = lcs_walk(T, a, b)
        assert T[-1][-1] == lcs_brute(a, b) == len(sub)
        assert is_subsequence(sub, a) and is_subsequence(sub, b)
        E = edit_table(a, b)
        assert E[-1][-1] == edit_naive(a, b, [0]) == edit_memo(a, b, [0])
        ops, _ = edit_walk(E, a, b)
        assert sum(not o.startswith("keep") for o in ops) == E[-1][-1]
        assert apply_ops(a, ops) == b
        items = [("i%d" % k, rng.randint(1, 8), rng.randint(1, 20)) for k in range(rng.randint(0, 10))]
        cap = rng.randint(0, 20)
        K = knap_table(items, cap)
        chosen = knap_walk(K, items, cap)
        assert K[-1][-1] == knap_brute(items, cap) == knap_1d(items, cap) == sum(v for _, _, v in chosen)
        assert sum(w for _, w, _ in chosen) <= cap
    print("self-test passed: 300 random cases; LCS vs subsequence brute force, edit distance vs "
          "plain recursion, knapsack vs all subsets; every reconstruction is checked")


def apply_ops(a, ops):
    out, i = [], 0
    for op in ops:
        kind = op.split()[0]
        if kind == "keep":
            out.append(a[i]); i += 1
        elif kind == "replace":
            out.append(op.split()[-1]); i += 1
        elif kind == "delete":
            i += 1
        else:
            out.append(op.split()[-1])
    return "".join(out)


def parse_items(s):
    items = []
    for part in s.split(","):
        name, w, v = part.split(":")
        items.append((name, int(w), int(v)))
    return items


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=4)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--only", choices=["lcs", "edit", "knapsack"])
    p.add_argument("--a", default="ABCBDAB", help="first string")
    p.add_argument("--b", default="BDCABA", help="second string")
    p.add_argument("--items", default=None, help="knapsack items as name:weight:value,...")
    p.add_argument("--capacity", type=int, default=7)
    p.add_argument("--ascending", action="store_true",
                   help="Break it: 1-D knapsack with capacity looping upwards")
    p.add_argument("--no-memo", type=int, metavar="N",
                   help="Break it: time edit distance on random strings up to length N, with and without memo")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return
    items = parse_items(args.items) if args.items else DEFAULT_ITEMS

    if args.ascending:
        print("items: " + ", ".join("{}(w={},v={})".format(n, w, v) for n, w, v in items))
        print("{:>9} {:>16} {:>18} {:>12}".format("capacity", "2-D table", "1-D downwards", "1-D upwards"))
        for cap in range(0, args.capacity + 1):
            print("{:>9} {:>16} {:>18} {:>12}".format(
                cap, knap_table(items, cap)[-1][-1], knap_1d(items, cap), knap_1d(items, cap, ascending=True)))
        return

    if args.no_memo:
        print("Edit distance, worst case: the two strings share no letters (times are machine-dependent)")
        hdr = "{:>4} {:>14} {:>12} {:>14} {:>12} {:>9}"
        print(hdr.format("len", "naive calls", "naive time", "memo calls", "memo time", "same"))
        print(hdr.format("-" * 4, "-" * 14, "-" * 12, "-" * 14, "-" * 12, "-" * 9))
        for n in range(1, args.no_memo + 1):
            a, b = random_word(rng, n, "AC"), random_word(rng, n, "GT")
            c1, c2 = [0], [0]
            t0 = time.perf_counter(); r1 = edit_naive(a, b, c1); t1 = time.perf_counter()
            r2 = edit_memo(a, b, c2); t2 = time.perf_counter()
            print(hdr.format(n, "{:,}".format(c1[0]), "{:.1f} ms".format((t1 - t0) * 1e3),
                             "{:,}".format(c2[0]), "{:.2f} ms".format((t2 - t1) * 1e3), "yes" if r1 == r2 else "NO"))
        return

    if args.only in (None, "lcs"):
        show_lcs(args.a, args.b)
    if args.only in (None, "edit"):
        a, b = (args.a, args.b) if args.only == "edit" else ("SUNDAY", "SATURDAY")
        show_edit(a, b)
    if args.only in (None, "knapsack"):
        show_knap(items, args.capacity)


if __name__ == "__main__":
    main()
