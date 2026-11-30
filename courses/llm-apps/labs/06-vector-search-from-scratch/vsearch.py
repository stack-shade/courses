#!/usr/bin/env python3
"""Vector search from scratch: exact cosine search, then an IVF index.

The data are synthetic "embeddings": N random vectors grouped around a
number of topic centres (like documents about a few subjects), normalised to
length 1. They are not real text embeddings, but they have the property that
matters for indexing: nearby vectors cluster.

1. Exact search: compare the query with every vector (cosine = dot product
   for unit vectors) and keep the top k. Always correct, cost grows with N.
2. IVF (inverted file) index: k-means splits the vectors into --nlist
   lists. A query is compared with the list centroids first, then only with
   the vectors in the --nprobe closest lists. Fewer comparisons, but a true
   neighbour in an unvisited list is missed.

Recall@k = share of the exact top k that the index also returned.

Usage:
  python3 vsearch.py                    # sweep nprobe on clustered data
  python3 vsearch.py --uniform          # data with no cluster structure
  python3 vsearch.py --nlist 200        # many small lists
  python3 vsearch.py --raw-dot          # skip normalisation: dot vs cosine
"""
from __future__ import annotations

import argparse
import math
import random
import time


def dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def normalise(v):
    n = math.sqrt(dot(v, v)) or 1.0
    return [x / n for x in v]


def make_data(n: int, dim: int, topics: int, uniform: bool, rng: random.Random):
    if uniform:
        return [[rng.gauss(0, 1) for _ in range(dim)] for _ in range(n)]
    centres = [[rng.gauss(0, 1) for _ in range(dim)] for _ in range(topics)]
    out = []
    for _ in range(n):
        c = rng.choice(centres)
        out.append([x + rng.gauss(0, 0.45) for x in c])
    return out


def top_k(query, vectors, ids, k: int):
    scored = sorted(((dot(query, vectors[i]), i) for i in ids), reverse=True)
    return [i for _, i in scored[:k]]


def kmeans(vectors, n_lists: int, iters: int, sample: int, rng: random.Random):
    """Spherical k-means on a sample; returns unit-length centroids."""
    data = rng.sample(vectors, min(sample, len(vectors)))
    cents = [list(v) for v in rng.sample(data, n_lists)]
    for _ in range(iters):
        sums = [[0.0] * len(cents[0]) for _ in cents]
        counts = [0] * len(cents)
        for v in data:
            j = max(range(len(cents)), key=lambda c: dot(v, cents[c]))
            counts[j] += 1
            s = sums[j]
            for d, x in enumerate(v):
                s[d] += x
        for j in range(len(cents)):
            if counts[j]:
                cents[j] = normalise(sums[j])
            else:
                cents[j] = list(rng.choice(data))  # re-seed an empty list
    return cents


def build_ivf(vectors, cents):
    lists = [[] for _ in cents]
    for i, v in enumerate(vectors):
        j = max(range(len(cents)), key=lambda c: dot(v, cents[c]))
        lists[j].append(i)
    return lists


def ivf_search(query, vectors, cents, lists, k: int, nprobe: int):
    order = sorted(range(len(cents)), key=lambda c: dot(query, cents[c]), reverse=True)
    cand = [i for c in order[:nprobe] for i in lists[c]]
    return top_k(query, vectors, cand, k), len(cents) + len(cand)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--n", type=int, default=5000, help="number of vectors (default 5000)")
    ap.add_argument("--dim", type=int, default=32, help="dimensions (default 32)")
    ap.add_argument("--topics", type=int, default=40, help="cluster centres in the data (default 40)")
    ap.add_argument("--uniform", action="store_true", help="no cluster structure in the data")
    ap.add_argument("--nlist", type=int, default=50, help="IVF lists (k-means clusters) (default 50)")
    ap.add_argument("--k", type=int, default=10, help="neighbours to return (default 10)")
    ap.add_argument("--queries", type=int, default=50, help="number of queries (default 50)")
    ap.add_argument("--raw-dot", action="store_true",
                    help="do not normalise; compare dot-product ranking with cosine ranking")
    ap.add_argument("--seed", type=int, default=0, help="random seed (default 0)")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    raw = make_data(args.n, args.dim, args.topics, args.uniform, rng)

    if args.raw_dot:
        # give vectors different lengths, as some embedding models do
        raw = [[x * rng.uniform(0.3, 3.0) for x in v] for v in raw]
        unit = [normalise(v) for v in raw]
        queries = [normalise(rng.choice(unit)) for _ in range(args.queries)]
        overlap = 0
        for q in queries:
            by_cos = set(top_k(q, unit, range(args.n), args.k))
            by_dot = set(top_k(q, raw, range(args.n), args.k))
            overlap += len(by_cos & by_dot)
        lengths = sorted(math.sqrt(dot(v, v)) for v in raw)
        print(f"n={args.n} dim={args.dim}  vector lengths from {lengths[0]:.1f} to {lengths[-1]:.1f}")
        print(f"top-{args.k} by raw dot product vs top-{args.k} by cosine: "
              f"{overlap / (args.k * args.queries):.0%} overlap")
        print("dot product rewards long vectors; cosine only looks at direction")
        return

    vectors = [normalise(v) for v in raw]
    # queries: perturbed copies of random stored vectors (like a paraphrase)
    queries = []
    for _ in range(args.queries):
        base = rng.choice(vectors)
        queries.append(normalise([x + rng.gauss(0, 0.1) for x in base]))

    t0 = time.perf_counter()
    truth = [top_k(q, vectors, range(args.n), args.k) for q in queries]
    exact_ms = (time.perf_counter() - t0) * 1000 / len(queries)

    t0 = time.perf_counter()
    cents = kmeans(vectors, args.nlist, iters=6, sample=2000, rng=rng)
    lists = build_ivf(vectors, cents)
    build_s = time.perf_counter() - t0
    sizes = sorted(len(l) for l in lists)

    print(f"n={args.n} dim={args.dim} data={'uniform' if args.uniform else f'{args.topics} topics'} "
          f"k={args.k} queries={args.queries}")
    print(f"IVF: nlist={args.nlist}, list sizes min/median/max = {sizes[0]}/{sizes[len(sizes) // 2]}/"
          f"{sizes[-1]}, build {build_s:.1f}s\n")
    print(f"{'method':<14} {'recall@' + str(args.k):>9} {'comparisons':>11} {'% of exact':>10} {'ms/query':>9}")
    print("-" * 57)
    print(f"{'exact':<14} {1.0:>9.3f} {args.n:>11,} {100:>9.0f}% {exact_ms:>9.2f}")
    for nprobe in [1, 2, 4, 8, 16, args.nlist]:
        if nprobe > args.nlist:
            continue
        hits = comps = 0
        t0 = time.perf_counter()
        for q, true in zip(queries, truth):
            got, c = ivf_search(q, vectors, cents, lists, args.k, nprobe)
            hits += len(set(got) & set(true))
            comps += c
        ms = (time.perf_counter() - t0) * 1000 / len(queries)
        comps /= len(queries)
        print(f"{'IVF nprobe=' + str(nprobe):<14} {hits / (args.k * len(queries)):>9.3f} "
              f"{comps:>11,.0f} {comps / args.n * 100:>9.0f}% {ms:>9.2f}")
    print("\ncomparisons = centroid checks + vectors scored, averaged per query")


if __name__ == "__main__":
    main()
