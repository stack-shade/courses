#!/usr/bin/env python3
"""Union-find (disjoint set union) with and without its two optimisations.

Variants:
  naive    link one root under the other, no path compression
  rank     union by rank only
  compress path compression only
  both     union by rank + path compression

Run `python3 union_find.py --help` for the flags. Standard library only.
"""
import argparse
import random
import time
from collections import deque

VARIANTS = ("naive", "rank", "compress", "both")


class UnionFind:
    def __init__(self, n, by_rank=True, compress=True):
        self.parent = list(range(n))
        self.rank = [0] * n
        self.by_rank = by_rank
        self.compress = compress
        self.components = n
        self.steps = 0  # parent links followed by find

    def find(self, x):
        parent = self.parent
        root = x
        while parent[root] != root:
            root = parent[root]
            self.steps += 1
        if self.compress:
            while parent[x] != root:       # second pass: point every node on the path at the root
                parent[x], x = root, parent[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.by_rank:
            if self.rank[ra] < self.rank[rb]:
                ra, rb = rb, ra
            self.parent[rb] = ra           # shorter tree goes under taller tree
            if self.rank[ra] == self.rank[rb]:
                self.rank[ra] += 1
        else:
            self.parent[ra] = rb           # naive: always link a's root under b's root
        self.components -= 1
        return True

    def connected(self, a, b):
        return self.find(a) == self.find(b)

    def max_depth(self):
        """Longest path from any node to its root, without changing the forest."""
        parent = self.parent
        depth = [-1] * len(parent)
        for v in range(len(parent)):
            path = []
            x = v
            while depth[x] < 0 and parent[x] != x:
                path.append(x)
                x = parent[x]
            if depth[x] < 0:      # x is a root
                depth[x] = 0
            d = depth[x]
            for y in reversed(path):
                d += 1
                depth[y] = d
        return max(depth, default=0)


def make(variant, n):
    return UnionFind(n, by_rank=variant in ("rank", "both"), compress=variant in ("compress", "both"))


def bfs_components(n, edges):
    """Brute force: label every vertex with a component id by BFS."""
    adj = [[] for _ in range(n)]
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    comp = [-1] * n
    c = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        comp[s] = c
        q = deque([s])
        while q:
            u = q.popleft()
            for v in adj[u]:
                if comp[v] < 0:
                    comp[v] = c
                    q.append(v)
        c += 1
    return comp, c


def self_test(rng):
    for trial in range(300):
        n = rng.randint(1, 60)
        edges = [(rng.randrange(n), rng.randrange(n)) for _ in range(rng.randint(0, 2 * n))]
        comp, count = bfs_components(n, edges)
        for variant in VARIANTS:
            uf = make(variant, n)
            for a, b in edges:
                uf.union(a, b)
            assert uf.components == count, (variant, n, edges)
            for _ in range(50):
                a, b = rng.randrange(n), rng.randrange(n)
                assert uf.connected(a, b) == (comp[a] == comp[b])
    print("self-test passed: 4 variants on 300 random graphs; component counts and "
          "connected() match a BFS labelling")


# ---------------------------------------------------------------------------
# Workloads
# ---------------------------------------------------------------------------

def workload(kind, n, m, rng):
    """Return a list of ('u', a, b) and ('f', a, b) operations."""
    ops = []
    if kind == "random":
        for _ in range(m):
            ops.append(("u", rng.randrange(n), rng.randrange(n)))
        for _ in range(m):
            ops.append(("f", rng.randrange(n), rng.randrange(n)))
    elif kind == "chain":
        # union(i, i+1) in order: the naive rule builds one long path
        for i in range(n - 1):
            ops.append(("u", i, i + 1))
        for _ in range(m):
            ops.append(("f", rng.randrange(n), rng.randrange(n)))
    return ops


def run(variant, n, ops):
    uf = make(variant, n)
    t0 = time.perf_counter()
    yes = 0
    for op, a, b in ops:
        if op == "u":
            uf.union(a, b)
        else:
            yes += uf.connected(a, b)
    dt = time.perf_counter() - t0
    return uf, dt, yes


def race(kind, n, m, variants, rng):
    ops = workload(kind, n, m, rng)
    print("workload={}  n={:,}  operations={:,}  (steps are exact; times are machine-dependent)".format(
        kind, n, len(ops)))
    hdr = "{:<10} {:>14} {:>13} {:>11} {:>11} {:>11}"
    print(hdr.format("variant", "links followed", "per op", "max depth", "components", "time"))
    print(hdr.format("-" * 10, "-" * 14, "-" * 13, "-" * 11, "-" * 11, "-" * 11))
    answers = set()
    for v in variants:
        uf, dt, yes = run(v, n, ops)
        answers.add((uf.components, yes))
        print(hdr.format(v, "{:,}".format(uf.steps), "{:.2f}".format(uf.steps / len(ops)),
                         uf.max_depth(), "{:,}".format(uf.components), "{:.1f} ms".format(dt * 1e3)))
    print("all variants agree on components and connected() answers: {}".format(
        "yes" if len(answers) == 1 else "NO"))


def demo():
    print("Tiny trace: naive linking, unions (0,1) (1,2) (2,3) (3,4), then find(0)")
    uf = make("naive", 5)
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 4)]:
        uf.union(a, b)
        print("  union({},{})  parent = {}".format(a, b, uf.parent))
    print("  path from 0: 0 -> 1 -> 2 -> 3 -> 4  (depth {})".format(uf.max_depth()))
    uf.compress = True
    uf.find(0)
    print("  find(0) with path compression, parent = {}  (depth {})".format(uf.parent, uf.max_depth()))
    print()
    print("Same unions with union by rank:")
    uf = make("rank", 5)
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 4)]:
        uf.union(a, b)
        print("  union({},{})  parent = {}  rank = {}".format(a, b, uf.parent, uf.rank))
    print("  max depth {}".format(uf.max_depth()))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=13)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--demo", action="store_true", help="trace a 5-node example")
    p.add_argument("--n", type=int, default=20_000, help="number of elements")
    p.add_argument("--m", type=int, default=20_000, help="unions and finds in the random workload")
    p.add_argument("--workload", choices=["random", "chain"], default="random",
                   help="Break it: 'chain' feeds union(i, i+1) in order")
    p.add_argument("--variants", default="naive,rank,compress,both")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return
    if args.demo:
        demo()
        return
    variants = [v.strip() for v in args.variants.split(",")]
    for v in variants:
        if v not in VARIANTS:
            p.error("unknown variant {!r}".format(v))
    race(args.workload, args.n, args.m, variants, rng)


if __name__ == "__main__":
    main()
