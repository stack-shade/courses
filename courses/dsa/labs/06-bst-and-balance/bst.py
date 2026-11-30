#!/usr/bin/env python3
"""A plain binary search tree and an AVL tree: insert keys in different orders and measure height.

Run `python3 bst.py --help` for the flags. Standard library only.
"""
import argparse
import math
import random
import sys
import time


class Node:
    __slots__ = ("key", "left", "right", "h")

    def __init__(self, key):
        self.key = key
        self.left = None
        self.right = None
        self.h = 1


# ---------------------------------------------------------------------------
# Plain BST (iterative, so a tall tree cannot hit the recursion limit)
# ---------------------------------------------------------------------------

class BST:
    def __init__(self):
        self.root = None
        self.size = 0
        self.steps = 0  # nodes visited by insert and search

    def insert(self, key):
        if self.root is None:
            self.root = Node(key)
            self.size = 1
            return
        cur = self.root
        while True:
            self.steps += 1
            if key == cur.key:
                return
            nxt = cur.left if key < cur.key else cur.right
            if nxt is None:
                if key < cur.key:
                    cur.left = Node(key)
                else:
                    cur.right = Node(key)
                self.size += 1
                return
            cur = nxt

    def contains(self, key):
        cur = self.root
        while cur:
            self.steps += 1
            if key == cur.key:
                return True
            cur = cur.left if key < cur.key else cur.right
        return False


# ---------------------------------------------------------------------------
# AVL tree: after each insert, heights of the two subtrees differ by at most 1
# ---------------------------------------------------------------------------

def h(n):
    return n.h if n else 0


def fix(n):
    n.h = 1 + max(h(n.left), h(n.right))


def rot_right(y):
    x = y.left
    y.left = x.right
    x.right = y
    fix(y)
    fix(x)
    return x


def rot_left(x):
    y = x.right
    x.right = y.left
    y.left = x
    fix(x)
    fix(y)
    return y


class AVL:
    def __init__(self, rebalance=True):
        self.root = None
        self.size = 0
        self.steps = 0
        self.rotations = 0
        self.rebalance = rebalance

    def insert(self, key):
        self.root = self._insert(self.root, key)

    def _insert(self, n, key):
        if n is None:
            self.size += 1
            return Node(key)
        self.steps += 1
        if key < n.key:
            n.left = self._insert(n.left, key)
        elif key > n.key:
            n.right = self._insert(n.right, key)
        else:
            return n
        fix(n)
        if not self.rebalance:
            return n
        bal = h(n.left) - h(n.right)
        if bal > 1:
            if key > n.left.key:          # left-right case
                n.left = rot_left(n.left)
                self.rotations += 1
            self.rotations += 1
            return rot_right(n)
        if bal < -1:
            if key < n.right.key:         # right-left case
                n.right = rot_right(n.right)
                self.rotations += 1
            self.rotations += 1
            return rot_left(n)
        return n

    def contains(self, key):
        cur = self.root
        while cur:
            self.steps += 1
            if key == cur.key:
                return True
            cur = cur.left if key < cur.key else cur.right
        return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def height(root):
    """Height in nodes (empty tree = 0, one node = 1), computed without recursion."""
    best = 0
    stack = [(root, 1)] if root else []
    while stack:
        n, d = stack.pop()
        best = max(best, d)
        if n.left:
            stack.append((n.left, d + 1))
        if n.right:
            stack.append((n.right, d + 1))
    return best


def inorder(root):
    out, stack, cur = [], [], root
    while stack or cur:
        while cur:
            stack.append(cur)
            cur = cur.left
        cur = stack.pop()
        out.append(cur.key)
        cur = cur.right
    return out


def avl_ok(n):
    """Return the height if every node is balanced and stores its true height, else -1."""
    if n is None:
        return 0
    lh, rh = avl_ok(n.left), avl_ok(n.right)
    if lh < 0 or rh < 0 or abs(lh - rh) > 1 or n.h != 1 + max(lh, rh):
        return -1
    return n.h


def keys_in_order(order, n, rng):
    keys = list(range(1, n + 1))
    if order == "random":
        rng.shuffle(keys)
    elif order == "reversed":
        keys.reverse()
    elif order == "zigzag":   # 1, n, 2, n-1, ...
        out = []
        lo, hi = 1, n
        while lo <= hi:
            out.append(lo)
            if lo != hi:
                out.append(hi)
            lo += 1
            hi -= 1
        keys = out
    elif order == "nearly-sorted":   # sorted, then swap 5% of random pairs
        for _ in range(max(1, n // 20)):
            i, j = rng.randrange(n), rng.randrange(n)
            keys[i], keys[j] = keys[j], keys[i]
    return keys


def draw(root):
    """Sideways tree: right subtree on top, root at the left margin."""
    lines = []

    def walk(n, prefix, is_right):
        if n is None:
            return
        walk(n.right, prefix + ("      " if is_right else "|     "), True)
        lines.append(prefix + ("/-- " if is_right else "\\-- ") + str(n.key))
        walk(n.left, prefix + ("|     " if is_right else "      "), False)

    if root:
        walk(root.right, "", True)
        lines.append(str(root.key))
        walk(root.left, "", False)
    return "\n".join(lines)


def self_test(rng):
    for trial in range(300):
        n = rng.randint(0, 120)
        keys = [rng.randint(0, 80) for _ in range(n)]
        b, a = BST(), AVL()
        for k in keys:
            b.insert(k)
            a.insert(k)
        want = sorted(set(keys))
        assert inorder(b.root) == want and inorder(a.root) == want
        assert b.size == a.size == len(want)
        assert avl_ok(a.root) >= 0
        for q in range(-1, 82):
            assert b.contains(q) == a.contains(q) == (q in set(keys))
        if want:
            assert height(a.root) <= 1.45 * math.log2(len(want) + 2)
    print("self-test passed: 300 random key sets; in-order walks match sorted(set(keys)), "
          "search matches a Python set, AVL balance and height bound hold")


def height_table(orders, sizes, rng, rebalance=True):
    crashed = False
    print("Height in nodes (perfectly balanced = ceil(log2(n+1))). Built from the same keys.")
    hdr = "{:<14} {:>7} {:>8} {:>8} {:>9} {:>11}"
    print(hdr.format("order", "n", "BST", "AVL", "minimum", "rotations"))
    print(hdr.format("-" * 14, "-" * 7, "-" * 8, "-" * 8, "-" * 9, "-" * 11))
    for order in orders:
        for n in sizes:
            keys = keys_in_order(order, n, rng)
            b, a = BST(), AVL(rebalance=rebalance)
            for k in keys:
                b.insert(k)
            try:
                for k in keys:
                    a.insert(k)          # recursive insert: depth = tree height
                avl_h = "{:,}".format(height(a.root))
            except RecursionError:
                avl_h = "CRASH"
                crashed = True
            print(hdr.format(order, "{:,}".format(n), "{:,}".format(height(b.root)), avl_h,
                             math.ceil(math.log2(n + 1)), "{:,}".format(a.rotations)))
        print()
    if crashed:
        print("CRASH = RecursionError: the recursive AVL insert went deeper than Python's "
              "recursion limit ({}).".format(sys.getrecursionlimit()))


def search_cost(n, rng):
    keys = keys_in_order("sorted", n, rng)
    b, a = BST(), AVL()
    t0 = time.perf_counter()
    for k in keys:
        b.insert(k)
    tb = time.perf_counter() - t0
    t0 = time.perf_counter()
    for k in keys:
        a.insert(k)
    ta = time.perf_counter() - t0
    b.steps = a.steps = 0
    queries = [rng.randint(1, n) for _ in range(1000)]
    for q in queries:
        b.contains(q)
        a.contains(q)
    print("Sorted inserts, n = {:,} (times are machine-dependent):".format(n))
    print("{:<6} {:>14} {:>22}".format("tree", "build time", "avg nodes per search"))
    print("{:<6} {:>11.1f} ms {:>22.1f}".format("BST", tb * 1e3, b.steps / len(queries)))
    print("{:<6} {:>11.1f} ms {:>22.1f}".format("AVL", ta * 1e3, a.steps / len(queries)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--draw", type=int, metavar="N", help="draw both trees for keys 1..N")
    p.add_argument("--order", choices=["sorted", "random", "reversed", "zigzag", "nearly-sorted"],
                   action="append", help="insertion order; repeat for several")
    p.add_argument("--sizes", default="100,1000,4000", help="comma-separated n values")
    p.add_argument("--no-rebalance", action="store_true",
                   help="Break it: turn off AVL rotations (the AVL column becomes a plain BST)")
    p.add_argument("--search-cost", type=int, metavar="N", help="compare build time and search cost")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng)
        return
    if args.draw:
        for order in args.order or ["sorted", "random"]:
            keys = keys_in_order(order, args.draw, rng)
            b, a = BST(), AVL(rebalance=not args.no_rebalance)
            for k in keys:
                b.insert(k)
                a.insert(k)
            print("order={}  keys={}".format(order, keys))
            print("\nplain BST (height {}):".format(height(b.root)))
            print(draw(b.root))
            print("\nAVL (height {}, {} rotations):".format(height(a.root), a.rotations))
            print(draw(a.root))
            print()
        return
    if args.search_cost:
        search_cost(args.search_cost, rng)
        return
    sizes = [int(s) for s in args.sizes.split(",")]
    height_table(args.order or ["random", "sorted"], sizes, rng, rebalance=not args.no_rebalance)


if __name__ == "__main__":
    main()
