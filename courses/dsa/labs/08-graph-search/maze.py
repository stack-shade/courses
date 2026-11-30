#!/usr/bin/env python3
"""BFS and DFS on a text maze: print the explored cells and compare paths and visit counts.

Legend:  # wall   S start   G goal   * path   . explored but not on the path

Run `python3 maze.py --help` for the flags. Standard library only.
"""
import argparse
import random
import sys
from collections import deque

DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))  # right, down, left, up: the order neighbours are tried


# ---------------------------------------------------------------------------
# Mazes
# ---------------------------------------------------------------------------

def perfect_maze(rows, cols, rng):
    """Carve a maze with randomized DFS on a grid of cells. Exactly one path between any two cells."""
    R, C = 2 * rows + 1, 2 * cols + 1
    g = [["#"] * C for _ in range(R)]
    stack = [(0, 0)]
    seen = {(0, 0)}
    g[1][1] = " "
    while stack:
        r, c = stack[-1]
        options = [(dr, dc) for dr, dc in DIRS
                   if 0 <= r + dr < rows and 0 <= c + dc < cols and (r + dr, c + dc) not in seen]
        if not options:
            stack.pop()
            continue
        dr, dc = rng.choice(options)
        nr, nc = r + dr, c + dc
        g[2 * r + 1 + dr][2 * c + 1 + dc] = " "
        g[2 * nr + 1][2 * nc + 1] = " "
        seen.add((nr, nc))
        stack.append((nr, nc))
    return g


def braided_maze(rows, cols, rng, extra=0.15):
    """A perfect maze with some extra walls removed, so there are loops and several routes."""
    g = perfect_maze(rows, cols, rng)
    R, C = len(g), len(g[0])
    for r in range(1, R - 1):
        for c in range(1, C - 1):
            if g[r][c] == "#" and (r % 2) != (c % 2) and rng.random() < extra:
                g[r][c] = " "
    return g


def open_grid(rows, cols, rng, density=0.0):
    g = [[" "] * cols for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            if rng.random() < density:
                g[r][c] = "#"
    return g


# ---------------------------------------------------------------------------
# Searches. Each returns (path or None, order of visited cells, max frontier size, pushes)
# ---------------------------------------------------------------------------

def neighbours(g, cell):
    r, c = cell
    for dr, dc in DIRS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < len(g) and 0 <= nc < len(g[0]) and g[nr][nc] != "#":
            yield (nr, nc)


def rebuild(prev, goal):
    if goal not in prev:
        return None
    path = []
    cur = goal
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return path[::-1]


def bfs(g, start, goal, mark_on_pop=False):
    prev = {start: None}
    q = deque([start])
    order = []
    done = set()
    peak = pushes = 1
    while q:
        cell = q.popleft()
        if mark_on_pop:
            if cell in done:
                continue
            done.add(cell)
        order.append(cell)
        if cell == goal:
            break
        for nb in neighbours(g, cell):
            if mark_on_pop:
                if nb not in done:
                    prev.setdefault(nb, cell)
                    q.append(nb)
                    pushes += 1
            elif nb not in prev:          # mark when pushed: each cell enters the queue once
                prev[nb] = cell
                q.append(nb)
                pushes += 1
        peak = max(peak, len(q))
    return rebuild(prev, goal), order, peak, pushes


def dfs(g, start, goal):
    """Iterative DFS with an explicit stack."""
    prev = {start: None}
    stack = [start]
    order = []
    done = set()
    peak = pushes = 1
    while stack:
        cell = stack.pop()
        if cell in done:
            continue
        done.add(cell)
        order.append(cell)
        if cell == goal:
            break
        for nb in reversed(list(neighbours(g, cell))):  # reversed so DIRS order is tried first
            if nb not in done:
                prev[nb] = cell
                stack.append(nb)
                pushes += 1
        peak = max(peak, len(stack))
    return rebuild(prev, goal) if goal in done else None, order, peak, pushes


def dfs_recursive(g, start, goal):
    prev = {start: None}
    order = []

    def go(cell):
        order.append(cell)
        if cell == goal:
            return True
        for nb in neighbours(g, cell):
            if nb not in prev:
                prev[nb] = cell
                if go(nb):
                    return True
        return False

    found = go(start)
    return (rebuild(prev, goal) if found else None), order, None, None


# ---------------------------------------------------------------------------
# Brute force for the self-test: relax distances until nothing changes
# ---------------------------------------------------------------------------

def relax_distances(g, start):
    INF = float("inf")
    dist = {(r, c): INF for r in range(len(g)) for c in range(len(g[0])) if g[r][c] != "#"}
    dist[start] = 0
    changed = True
    while changed:
        changed = False
        for cell in dist:
            for nb in neighbours(g, cell):
                if dist[nb] + 1 < dist[cell]:
                    dist[cell] = dist[nb] + 1
                    changed = True
    return dist


def valid_path(g, path, start, goal):
    if not path or path[0] != start or path[-1] != goal:
        return False
    for a, b in zip(path, path[1:]):
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1 or g[b[0]][b[1]] == "#":
            return False
    return len(set(path)) == len(path)


def self_test(rng):
    for trial in range(150):
        kind = trial % 3
        if kind == 0:
            g = perfect_maze(rng.randint(1, 8), rng.randint(1, 8), rng)
        elif kind == 1:
            g = braided_maze(rng.randint(1, 8), rng.randint(1, 8), rng)
        else:
            g = open_grid(rng.randint(1, 12), rng.randint(1, 12), rng, density=0.3)
        free = [(r, c) for r in range(len(g)) for c in range(len(g[0])) if g[r][c] != "#"]
        if len(free) < 2:
            continue
        s, t = rng.sample(free, 2)
        dist = relax_distances(g, s)
        pb = bfs(g, s, t)[0]
        pb2 = bfs(g, s, t, mark_on_pop=True)[0]
        pd = dfs(g, s, t)[0]
        pr = dfs_recursive(g, s, t)[0]
        if dist[t] == float("inf"):
            assert pb is None and pb2 is None and pd is None and pr is None
        else:
            assert valid_path(g, pb, s, t) and len(pb) - 1 == dist[t]
            assert valid_path(g, pb2, s, t) and len(pb2) - 1 == dist[t]
            assert valid_path(g, pd, s, t) and len(pd) - 1 >= dist[t]
            assert valid_path(g, pr, s, t) and len(pr) - 1 >= dist[t]
    print("self-test passed: 150 random mazes and grids; BFS path lengths equal brute-force "
          "relaxed distances, DFS paths are valid and never shorter")


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def render(g, start, goal, order, path):
    out = [row[:] for row in g]
    for r, c in order:
        out[r][c] = "."
    for r, c in path or []:
        out[r][c] = "*"
    out[start[0]][start[1]] = "S"
    out[goal[0]][goal[1]] = "G"
    return ["".join(row) for row in out]


def side_by_side(left, right, titles, gap=4):
    w = max(len(s) for s in left)
    lines = [titles[0].ljust(w + gap) + titles[1]]
    for a, b in zip(left, right):
        lines.append(a.ljust(w + gap) + b)
    return "\n".join(lines)


def build(args, rng):
    if args.kind == "perfect":
        g = perfect_maze(args.rows, args.cols, rng)
    elif args.kind == "braided":
        g = braided_maze(args.rows, args.cols, rng)
    else:
        g = open_grid(args.rows, args.cols, rng, density=args.density)
    start = (1, 1) if args.kind != "open" else (0, 0)
    goal = (len(g) - 2, len(g[0]) - 2) if args.kind != "open" else (len(g) - 1, len(g[0]) - 1)
    g[start[0]][start[1]] = " "
    g[goal[0]][goal[1]] = " "
    return g, start, goal


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=21)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--kind", choices=["perfect", "braided", "open"], default="braided")
    p.add_argument("--rows", type=int, default=8, help="maze cells (grid rows for --kind open)")
    p.add_argument("--cols", type=int, default=16, help="maze cells (grid columns for --kind open)")
    p.add_argument("--density", type=float, default=0.0, help="wall density for --kind open")
    p.add_argument("--no-draw", action="store_true", help="print only the table")
    p.add_argument("--mark-on-pop", action="store_true",
                   help="Break it: BFS marks cells visited when popped, not when pushed")
    p.add_argument("--recursive", action="store_true",
                   help="Break it: use recursive DFS (hits the recursion limit on big grids)")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return

    g, start, goal = build(args, rng)
    free = sum(row.count(" ") for row in g)
    print("maze: kind={} size={}x{} open cells={} seed={}".format(
        args.kind, len(g), len(g[0]), free, args.seed))

    results = []
    pb = bfs(g, start, goal)
    results.append(("BFS", pb))
    if args.mark_on_pop:
        results.append(("BFS mark-on-pop", bfs(g, start, goal, mark_on_pop=True)))
    if args.recursive:
        try:
            results.append(("DFS recursive", dfs_recursive(g, start, goal)))
        except RecursionError:
            print("\nDFS recursive: RecursionError (Python's recursion limit is {:,} frames)".format(
                sys.getrecursionlimit()))
    pd = dfs(g, start, goal)
    results.append(("DFS", pd))

    if not args.no_draw:
        print()
        print(side_by_side(render(g, start, goal, pb[1], pb[0]),
                           render(g, start, goal, pd[1], pd[0]),
                           ("BFS", "DFS")))
    print()
    hdr = "{:<16} {:>12} {:>14} {:>14} {:>10}"
    print(hdr.format("search", "path length", "cells visited", "peak frontier", "pushes"))
    print(hdr.format("-" * 16, "-" * 12, "-" * 14, "-" * 14, "-" * 10))
    for name, (path, order, peak, pushes) in results:
        print(hdr.format(name, len(path) - 1 if path else "none", "{:,}".format(len(order)),
                         "{:,}".format(peak) if peak is not None else "-",
                         "{:,}".format(pushes) if pushes is not None else "-"))


if __name__ == "__main__":
    main()
