#!/usr/bin/env python3
"""Consistent hashing and rebalancing.

Places keys on nodes with four strategies and measures two things:
  1. balance: how evenly keys spread (max/mean load, coefficient of variation);
  2. movement: what fraction of keys change owner when a node joins or leaves.

Strategies:
  modulo       node = hash(key) % N
  ring         consistent hashing ring, one point per node
  ring-vnodes  consistent hashing ring, V virtual nodes per node
  rendezvous   highest random weight (HRW) hashing

Usage:
    python3 ring.py                          # compare all strategies, add one node
    python3 ring.py --change remove          # a node fails instead
    python3 ring.py --vnodes-sweep           # balance vs number of virtual nodes
    python3 ring.py --strategy ring --show-nodes   # Break it: per-node loads

Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import statistics

STRATEGIES = ["modulo", "ring", "ring-vnodes", "rendezvous"]


def h64(s: str) -> int:
    """Stable 64-bit hash (Python's built-in hash() is randomized per process)."""
    return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "big")


class Ring:
    def __init__(self, nodes: list[str], vnodes: int, weights: dict[str, float] | None = None):
        self.points: list[tuple[int, str]] = []
        for n in nodes:
            count = max(1, round(vnodes * (weights or {}).get(n, 1.0)))
            for v in range(count):
                self.points.append((h64(f"{n}#vn{v}"), n))
        self.points.sort()
        self.hashes = [p for p, _ in self.points]

    def owner(self, key_hash: int) -> str:
        i = bisect.bisect_right(self.hashes, key_hash) % len(self.points)
        return self.points[i][1]


def assign(strategy: str, nodes: list[str], key_hashes: list[tuple[str, int]], vnodes: int,
           weights: dict[str, float] | None = None) -> dict[str, str]:
    if strategy == "modulo":
        return {k: nodes[kh % len(nodes)] for k, kh in key_hashes}
    if strategy in ("ring", "ring-vnodes"):
        ring = Ring(nodes, 1 if strategy == "ring" else vnodes, weights)
        return {k: ring.owner(kh) for k, kh in key_hashes}
    if strategy == "rendezvous":
        return {k: max(nodes, key=lambda n: h64(f"{n}:{k}")) for k, _ in key_hashes}
    raise ValueError(strategy)


def loads(mapping: dict[str, str], nodes: list[str]) -> dict[str, int]:
    counts = {n: 0 for n in nodes}
    for n in mapping.values():
        counts[n] += 1
    return counts


def balance(counts: dict[str, int]) -> tuple[float, float]:
    vals = list(counts.values())
    mean = statistics.mean(vals)
    return max(vals) / mean, statistics.pstdev(vals) / mean


def main() -> None:
    p = argparse.ArgumentParser(description="Key movement and balance for hashing strategies")
    p.add_argument("--nodes", type=int, default=10)
    p.add_argument("--keys", type=int, default=100_000)
    p.add_argument("--vnodes", type=int, default=100, help="virtual nodes per node for ring-vnodes")
    p.add_argument("--change", choices=["add", "remove"], default="add", help="add a node or remove one")
    p.add_argument("--strategy", choices=STRATEGIES + ["all"], default="all")
    p.add_argument("--show-nodes", action="store_true", help="print per-node load before and after")
    p.add_argument("--vnodes-sweep", action="store_true", help="balance vs virtual node count")
    p.add_argument("--big-node", type=float, default=1.0,
                   help="give node-0 this many times the capacity (weighted vnodes)")
    a = p.parse_args()

    nodes = [f"node-{i}" for i in range(a.nodes)]
    key_hashes = [(f"key-{i}", h64(f"key-{i}")) for i in range(a.keys)]
    weights = {"node-0": a.big_node} if a.big_node != 1.0 else None

    if a.vnodes_sweep:
        print(f"Balance on a ring with {a.nodes} nodes and {a.keys:,} keys")
        print(f"{'vnodes/node':>12}{'max/mean':>10}{'CV':>8}{'moved on add':>14}")
        for v in [1, 2, 5, 10, 50, 100, 200, 500]:
            before = assign("ring-vnodes", nodes, key_hashes, v)
            after = assign("ring-vnodes", nodes + [f"node-{a.nodes}"], key_hashes, v)
            mx, cv = balance(loads(before, nodes))
            moved = sum(before[k] != after[k] for k in before) / a.keys
            print(f"{v:>12}{mx:>10.2f}{cv:>8.2f}{moved:>14.1%}")
        return

    if a.change == "add":
        after_nodes = nodes + [f"node-{a.nodes}"]
        ideal = 1 / (a.nodes + 1)
        what = f"add node-{a.nodes} ({a.nodes} -> {a.nodes + 1} nodes)"
    else:
        after_nodes = [n for n in nodes if n != "node-3"]
        ideal = 1 / a.nodes
        what = f"remove node-3 ({a.nodes} -> {a.nodes - 1} nodes)"

    print(f"{a.keys:,} keys, {what}, vnodes={a.vnodes}")
    print(f"Minimum possible movement: {ideal:.1%} of keys\n")
    print(f"{'strategy':<13}{'max/mean':>10}{'CV':>7}{'moved':>9}{'vs ideal':>10}{'max/mean after':>16}")
    strategies = STRATEGIES if a.strategy == "all" else [a.strategy]
    for s in strategies:
        before = assign(s, nodes, key_hashes, a.vnodes, weights)
        after = assign(s, after_nodes, key_hashes, a.vnodes, weights)
        mx, cv = balance(loads(before, nodes))
        mx_after, _ = balance(loads(after, after_nodes))
        moved = sum(before[k] != after[k] for k in before) / a.keys
        print(f"{s:<13}{mx:>10.2f}{cv:>7.2f}{moved:>9.1%}{moved / ideal:>9.1f}x{mx_after:>16.2f}")
        if a.show_nodes:
            lb, la = loads(before, nodes), loads(after, after_nodes)
            for n in sorted(set(nodes) | set(after_nodes), key=lambda x: int(x.split('-')[1])):
                b, c = lb.get(n, 0), la.get(n, 0)
                print(f"    {n:<9}{b:>8,} -> {c:>7,}  {'#' * (c * a.nodes * 25 // a.keys)}")


if __name__ == "__main__":
    main()
