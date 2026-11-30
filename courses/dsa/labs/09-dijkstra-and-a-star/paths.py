#!/usr/bin/env python3
"""Dijkstra and A* on a weighted grid: compare path cost and how many cells each one expands.

Entering a cell costs its digit (1-9). '#' is a wall.
Map legend:  * path   . expanded (settled) but not on the path   S start   G goal

Run `python3 paths.py --help` for the flags. Standard library only.
"""
import argparse
import heapq
import math
import random

DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))


def make_grid(rows, cols, rng, walls=0.18, cheap=0.5):
    """Digits 1-9 with a bias towards cheap cells, plus random walls."""
    g = []
    for r in range(rows):
        row = []
        for c in range(cols):
            x = rng.random()
            if x < walls:
                row.append("#")
            elif x < walls + (1 - walls) * cheap:
                row.append("1")
            else:
                row.append(str(rng.randint(2, 9)))
        g.append(row)
    return g


def neighbours(g, cell):
    r, c = cell
    for dr, dc in DIRS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < len(g) and 0 <= nc < len(g[0]) and g[nr][nc] != "#":
            yield (nr, nc), int(g[nr][nc])


def heuristic(kind, weight=1.0):
    """Return h(cell, goal). Admissible kinds never overestimate the remaining cost (min step cost is 1)."""
    if kind == "zero":
        return lambda a, b: 0
    if kind == "manhattan":
        return lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1])
    if kind == "euclid":
        return lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
    if kind == "inflated":
        return lambda a, b: weight * (abs(a[0] - b[0]) + abs(a[1] - b[1]))
    raise ValueError(kind)


def search(g, start, goal, h=None):
    """A* with a closed set. With h = None (or h = 0) this is exactly Dijkstra."""
    h = h or (lambda a, b: 0)
    dist = {start: 0}
    prev = {start: None}
    heap = [(h(start, goal), 0, start)]
    settled = []
    closed = set()
    pushes = 1
    while heap:
        f, d, cell = heapq.heappop(heap)
        if cell in closed:
            continue                       # stale entry: a cheaper copy was already settled
        closed.add(cell)
        settled.append(cell)
        if cell == goal:
            break
        for nb, w in neighbours(g, cell):
            nd = d + w
            if nd < dist.get(nb, float("inf")):
                dist[nb] = nd
                prev[nb] = cell
                heapq.heappush(heap, (nd + h(nb, goal), nd, nb))
                pushes += 1
    if goal not in closed:
        return None, None, settled, pushes
    path = []
    cur = goal
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return dist[goal], path[::-1], settled, pushes


def bellman_ford(g, start):
    """Brute force: relax every edge until nothing changes. O(V * E)."""
    cells = [(r, c) for r in range(len(g)) for c in range(len(g[0])) if g[r][c] != "#"]
    dist = {c: float("inf") for c in cells}
    dist[start] = 0
    for _ in range(len(cells)):
        changed = False
        for u in cells:
            if dist[u] == float("inf"):
                continue
            for v, w in neighbours(g, u):
                if dist[u] + w < dist[v]:
                    dist[v] = dist[u] + w
                    changed = True
        if not changed:
            break
    return dist


def path_cost(g, path):
    return sum(int(g[r][c]) for r, c in path[1:])


def self_test(rng):
    for trial in range(120):
        g = make_grid(rng.randint(2, 12), rng.randint(2, 12), rng, walls=0.25)
        free = [(r, c) for r in range(len(g)) for c in range(len(g[0])) if g[r][c] != "#"]
        if len(free) < 2:
            continue
        s, t = rng.sample(free, 2)
        want = bellman_ford(g, s)[t]
        for kind in ("zero", "manhattan", "euclid"):
            cost, path, _, _ = search(g, s, t, heuristic(kind))
            if want == float("inf"):
                assert cost is None
            else:
                assert cost == want == path_cost(g, path), (kind, cost, want)
        cost, path, _, _ = search(g, s, t, heuristic("inflated", 3))
        if want != float("inf"):
            assert path_cost(g, path) == cost >= want
    print("self-test passed: 120 random grids; Dijkstra and A* (manhattan, euclid) costs equal "
          "Bellman-Ford; inflated A* paths are valid and never cheaper")


def render(g, start, goal, settled, path):
    out = [row[:] for row in g]
    for r, c in settled:
        out[r][c] = "."
    for r, c in path or []:
        out[r][c] = "*"
    out[start[0]][start[1]] = "S"
    out[goal[0]][goal[1]] = "G"
    return ["".join(row) for row in out]


def show_maps(g, start, goal, results):
    maps = [render(g, start, goal, settled, path) for _, (_, path, settled, _) in results]
    names = [name for name, _ in results]
    w = len(g[0]) + 4
    print("".join(n.ljust(w) for n in ["grid"] + names))
    for i in range(len(g)):
        print("".join(["".join(g[i]).ljust(w)] + [m[i].ljust(w) for m in maps]).rstrip())


def table(results, total):
    hdr = "{:<22} {:>10} {:>10} {:>14} {:>10}"
    print(hdr.format("search", "path cost", "path len", "cells settled", "pushes"))
    print(hdr.format("-" * 22, "-" * 10, "-" * 10, "-" * 14, "-" * 10))
    base = None
    for name, (cost, path, settled, pushes) in results:
        base = base or len(settled)
        print(hdr.format(name, cost if cost is not None else "none",
                         len(path) - 1 if path else "-",
                         "{:,} ({:.0%})".format(len(settled), len(settled) / total), "{:,}".format(pushes)))


def negative_demo():
    """Dijkstra settles a node for good the first time it pops it. A negative edge breaks that."""
    edges = {"S": [("A", 2), ("B", 5)], "A": [("T", 3)], "B": [("A", -4)], "T": []}
    print("Graph: S->A 2, S->B 5, B->A -4, A->T 3.  True cheapest S->T: S->B->A->T = 5 - 4 + 3 = 4")
    dist = {"S": 0}
    heap = [(0, "S")]
    done = []
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.append(u)
        for v, w in edges[u]:
            if v in done:
                print("  settled {} at {}; edge {}->{} ({}) would give {}, but {} is already final".format(
                    u, d, u, v, w, d + w, v))
                continue
            if d + w < dist.get(v, float("inf")):
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    print("  settle order: {}".format(" ".join(done)))
    print("  Dijkstra says dist(T) = {}   (wrong: the answer is 4)".format(dist["T"]))
    # Bellman-Ford on the same graph
    bf = {n: float("inf") for n in edges}
    bf["S"] = 0
    for _ in range(len(edges) - 1):
        for u in edges:
            for v, w in edges[u]:
                bf[v] = min(bf[v], bf[u] + w)
    print("  Bellman-Ford says dist(T) = {}".format(bf["T"]))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=8)
    p.add_argument("--rows", type=int, default=15)
    p.add_argument("--cols", type=int, default=30)
    p.add_argument("--cheap", type=float, default=0.85,
                   help="share of open cells that cost 1 (the rest cost 2-9)")
    p.add_argument("--walls", type=float, default=0.15, help="share of cells that are walls")
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--no-draw", action="store_true", help="print only the table")
    p.add_argument("--heuristic", choices=["manhattan", "euclid", "zero", "inflated"],
                   default="manhattan", help="A* heuristic")
    p.add_argument("--weight", type=float, default=3.0,
                   help="Break it: multiplier for --heuristic inflated (>1 overestimates)")
    p.add_argument("--negative", action="store_true",
                   help="Break it: run Dijkstra on a tiny graph with a negative edge")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return
    if args.negative:
        negative_demo()
        return

    g = make_grid(args.rows, args.cols, rng, walls=args.walls, cheap=args.cheap)
    start, goal = (args.rows // 2, 0), (args.rows // 2, args.cols - 1)
    g[start[0]][start[1]] = "1"
    g[goal[0]][goal[1]] = "1"
    total = sum(1 for row in g for x in row if x != "#")
    print("grid {}x{}, {} open cells, seed {}. Entering a cell costs its digit.".format(
        args.rows, args.cols, total, args.seed))
    label = args.heuristic if args.heuristic != "inflated" else "inflated x{:g}".format(args.weight)
    results = [
        ("Dijkstra", search(g, start, goal)),
        ("A* " + label, search(g, start, goal, heuristic(args.heuristic, args.weight))),
    ]
    if not args.no_draw:
        print()
        show_maps(g, start, goal, results)
    print()
    table(results, total)
    c0, c1 = results[0][1][0], results[1][1][0]
    if c0 is not None and c1 is not None and c1 > c0:
        print("\nA* returned a path {} more expensive than optimal ({:.0%} worse).".format(c1 - c0, (c1 - c0) / c0))


if __name__ == "__main__":
    main()
