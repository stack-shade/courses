#!/usr/bin/env python3
"""Lab 09: a B+tree from scratch.

Keys and values live in leaves; internal nodes hold separator keys and child
pointers; leaves are linked left to right for range scans. Every node is one
"page". The tree counts node reads, node writes and splits, so you can measure
height, read cost, fill factor, space amplification and write amplification.

Subcommands: walk, grow, scan, amplification. Run with --help for options.
"""
import argparse
import bisect
import math
import random
import time


class Node:
    __slots__ = ("leaf", "keys", "kids", "vals", "next", "id")

    def __init__(self, leaf, nid):
        self.leaf, self.id = leaf, nid
        self.keys = []
        self.kids = []      # internal: len(kids) == len(keys) + 1
        self.vals = []      # leaf: len(vals) == len(keys)
        self.next = None    # leaf: right sibling


class BPlusTree:
    """capacity = max keys per node (leaf) and max separator keys (internal).

    split="middle"    split a full node in half
    split="rightmost" when the rightmost leaf overflows because of an append,
                      leave it 90% full and start a new leaf (what engines do
                      for increasing keys); otherwise split in half
    """

    def __init__(self, capacity=4, split="middle"):
        if capacity < 3:
            raise ValueError("capacity must be at least 3")
        self.cap, self.split_policy = capacity, split
        self._ids = 0
        self.root = self._new(leaf=True)
        self.size = 0
        self.reads = self.writes = self.splits = 0
        self.dirty = set()          # node ids modified since the last flush
        self._op = set()
        self.events = []            # human-readable log for the walk demo
        self.log_events = False

    def _new(self, leaf):
        self._ids += 1
        return Node(leaf, self._ids)

    def _touch(self, node):
        self._op.add(node.id)       # pages changed by the current insert
        self.dirty.add(node.id)     # pages changed since the last flush

    # ------------------------------------------------------------------ search
    def _descend(self, key):
        """Return the path of nodes from the root to the leaf that holds key."""
        node, path = self.root, []
        while True:
            self.reads += 1
            path.append(node)
            if node.leaf:
                return path
            node = node.kids[bisect.bisect_right(node.keys, key)]

    def get(self, key, default=None):
        leaf = self._descend(key)[-1]
        i = bisect.bisect_left(leaf.keys, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            return leaf.vals[i]
        return default

    def __contains__(self, key):
        return self.get(key, _MISSING) is not _MISSING

    def range(self, lo, hi):
        """Yield (key, value) for lo <= key < hi, following leaf links."""
        leaf = self._descend(lo)[-1]
        i = bisect.bisect_left(leaf.keys, lo)
        while leaf is not None:
            while i < len(leaf.keys):
                if leaf.keys[i] >= hi:
                    return
                yield leaf.keys[i], leaf.vals[i]
                i += 1
            leaf, i = leaf.next, 0
            if leaf is not None:
                self.reads += 1

    # ------------------------------------------------------------------ insert
    def insert(self, key, value):
        """Insert or overwrite. Without a cache, every page it changes is written once."""
        self._op = set()
        try:
            self._insert(key, value)
        finally:
            self.writes += len(self._op)

    def _insert(self, key, value):
        path = self._descend(key)
        leaf = path[-1]
        i = bisect.bisect_left(leaf.keys, key)
        if i < len(leaf.keys) and leaf.keys[i] == key:
            leaf.vals[i] = value
            self._touch(leaf)
            return
        leaf.keys.insert(i, key)
        leaf.vals.insert(i, value)
        self.size += 1
        self._touch(leaf)
        appended = i == len(leaf.keys) - 1
        level = len(path) - 1
        node = leaf
        while len(node.keys) > self.cap:
            sep, right = self._split(node, appended and node.leaf)
            if level == 0:
                new_root = self._new(leaf=False)
                new_root.keys = [sep]
                new_root.kids = [node, right]
                self.root = new_root
                self._touch(new_root)
                self._event("root split: new root [{}], height is now {}".format(sep, self.height()))
                return
            parent = path[level - 1]
            j = bisect.bisect_right(parent.keys, sep)
            parent.keys.insert(j, sep)
            parent.kids.insert(j + 1, right)
            self._touch(parent)
            node, level = parent, level - 1

    def _split(self, node, appended):
        self.splits += 1
        right = self._new(node.leaf)
        n = len(node.keys)
        if node.leaf and self.split_policy == "rightmost" and appended and node.next is None:
            mid = max(1, min(n - 1, math.ceil(self.cap * 0.9)))
        else:
            mid = n // 2
        if node.leaf:
            right.keys, node.keys = node.keys[mid:], node.keys[:mid]
            right.vals, node.vals = node.vals[mid:], node.vals[:mid]
            right.next, node.next = node.next, right
            sep = right.keys[0]                      # copied up: it stays in the leaf
        else:
            sep = node.keys[mid]                     # moved up: it leaves this node
            right.keys, node.keys = node.keys[mid + 1:], node.keys[:mid]
            right.kids, node.kids = node.kids[mid + 1:], node.kids[:mid + 1]
        self._touch(node)
        self._touch(right)
        self._event("{} split: {} | {}  (separator {} goes up)".format(
            "leaf" if node.leaf else "internal", node.keys, right.keys, sep))
        return sep, right

    def _event(self, text):
        if self.log_events:
            self.events.append(text)

    # ----------------------------------------------------------------- stats
    def height(self):
        h, node = 1, self.root
        while not node.leaf:
            node, h = node.kids[0], h + 1
        return h

    def nodes(self):
        out, level = [], [self.root]
        while level:
            out.append(level)
            level = [k for n in level for k in n.kids] if not level[0].leaf else []
        return out

    def stats(self):
        levels = self.nodes()
        leaves = levels[-1]
        total = sum(len(l) for l in levels)
        fill = self.size / (len(leaves) * self.cap) if leaves else 0
        return dict(height=len(levels), nodes=total, leaves=len(leaves), fill=fill)

    def flush(self):
        """Write every dirty page once (a checkpoint). Returns pages written."""
        n = len(self.dirty)
        self.dirty.clear()
        return n

    def check(self):
        """Verify B+tree invariants. Raises AssertionError on the first violation."""
        levels = self.nodes()
        for depth, level in enumerate(levels):
            for n in level:
                assert n.keys == sorted(n.keys), "keys out of order in node %d" % n.id
                assert len(n.keys) <= self.cap, "node %d overfull" % n.id
                if n is not self.root:
                    assert len(n.keys) >= 1, "empty non-root node %d" % n.id
                if n.leaf:
                    assert depth == len(levels) - 1, "leaf at wrong depth"
                    assert len(n.vals) == len(n.keys)
                else:
                    assert len(n.kids) == len(n.keys) + 1
                    for i, kid in enumerate(n.kids):
                        if i > 0:
                            assert kid.keys[0] >= n.keys[i - 1], "child below its separator"
                        if i < len(n.keys):
                            assert kid.keys[-1] < n.keys[i], "child above its separator"
        chain, leaf = [], levels[-1][0]
        while leaf:
            chain.extend(leaf.keys)
            leaf = leaf.next
        assert chain == sorted(chain) and len(chain) == self.size, "leaf chain broken"


_MISSING = object()


# ------------------------------------------------------------------ output
def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).rjust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) for c, w in zip(r, widths)))


def draw(tree):
    for depth, level in enumerate(tree.nodes()):
        print("  level {}: {}".format(depth, "  ".join(str(n.keys) for n in level)))


def keys_for(order, n, rng):
    if order == "sequential":
        return list(range(n))
    if order == "reverse":
        return list(range(n, 0, -1))
    ks = list(range(n))
    rng.shuffle(ks)
    return ks


# --------------------------------------------------------------- subcommands
def cmd_walk(args):
    rng = random.Random(args.seed)
    t = BPlusTree(args.capacity, args.split)
    t.log_events = True
    ks = keys_for(args.order, args.n, rng) if args.order != "random" else rng.sample(range(10, 100), args.n)
    for k in ks:
        t.events.clear()
        t.insert(k, "v%d" % k)
        if t.events:
            print("insert {:>3}: {}".format(k, "; ".join(t.events)))
            draw(t)
        else:
            print("insert {:>3}: fits in its leaf".format(k))
    t.check()
    s = t.stats()
    print("\n{} keys, height {}, {} nodes, {} splits, leaf fill {:.0%}".format(
        t.size, s["height"], s["nodes"], t.splits, s["fill"]))


def cmd_grow(args):
    rng = random.Random(args.seed)
    rows = []
    for cap in args.capacities:
        t = BPlusTree(cap)
        ks = keys_for("random", args.n, rng)
        marks = {int(args.n * f) for f in (0.001, 0.01, 0.1, 1.0)}
        for i, k in enumerate(ks, 1):
            t.insert(k, None)
            if i in marks:
                probes = rng.sample(ks[:i], min(1000, i))
                t.reads = 0
                for p in probes:
                    t.get(p)
                s = t.stats()
                full = 1 + math.ceil(math.log(math.ceil(i / cap)) / math.log(cap + 1)) if i > cap else 1
                rows.append([cap, "{:,}".format(i), s["height"], "{:,}".format(s["nodes"]),
                             "{:.2f}".format(t.reads / len(probes)), full])
        t.check()
    print("Random inserts. 'reads/lookup' is measured over up to 1,000 random lookups.")
    print("'if 100% full' = 1 + ceil(log(keys / capacity) / log(capacity + 1)), the smallest possible height.\n")
    print_table(["capacity", "keys", "height", "nodes", "reads/lookup", "if 100% full"], rows)


def cmd_scan(args):
    rng = random.Random(args.seed)
    t = BPlusTree(args.capacity)
    for k in keys_for("random", args.n, rng):
        t.insert(k, None)
    s = t.stats()
    rows = []
    for width in (1, 10, 100, 1000, 10000):
        lo = rng.randrange(0, args.n - width)
        t.reads = 0
        got = sum(1 for _ in t.range(lo, lo + width))
        leaves = math.ceil(got / (args.capacity * s["fill"]))
        rows.append(["{:,}".format(width), "{:,}".format(got), t.reads, s["height"] - 1 + leaves])
    print("{:,} random keys, capacity {}, height {}, leaf fill {:.0%}\n".format(
        args.n, args.capacity, s["height"], s["fill"]))
    print_table(["range width", "rows", "node reads", "estimate (internal + leaves)"], rows)


def cmd_amp(args):
    rng = random.Random(args.seed)
    page = args.capacity * args.entry_bytes            # bytes per node
    rows = []
    for order in ("random", "sequential", "reverse"):
        for split in ("middle", "rightmost"):
            t = BPlusTree(args.capacity, split)
            t0 = time.perf_counter()
            flushed = 0
            for i, k in enumerate(keys_for(order, args.n, rng), 1):
                t.insert(k, None)
                if i % args.checkpoint == 0:
                    flushed += t.flush()
            flushed += t.flush()
            t.check()
            s = t.stats()
            user = args.n * args.entry_bytes
            rows.append([order, split, "{:.0%}".format(s["fill"]), "{:,}".format(s["nodes"]),
                         "{:.2f}".format(s["nodes"] * page / user),
                         "{:.1f}".format(t.writes * page / user),
                         "{:.2f}".format(flushed * page / user),
                         "{:.1f}".format(time.perf_counter() - t0)])
    print("{:,} inserts, capacity {} entries of {} bytes ({:,}-byte pages), checkpoint every {:,} inserts\n".format(
        args.n, args.capacity, args.entry_bytes, page, args.checkpoint))
    print_table(["insert order", "split", "leaf fill", "pages", "space amp", "write amp (no cache)",
                 "write amp (checkpoint)", "secs"], rows)


def main():
    ap = argparse.ArgumentParser(description="A B+tree with node read/write counters.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("walk", help="insert a few keys and draw every split")
    w.add_argument("--n", type=int, default=12)
    w.add_argument("--capacity", type=int, default=3)
    w.add_argument("--order", choices=["random", "sequential", "reverse"], default="random")
    w.add_argument("--split", choices=["middle", "rightmost"], default="middle")
    g = sub.add_parser("grow", help="height and lookup cost as the tree grows")
    g.add_argument("--n", type=int, default=200_000)
    g.add_argument("--capacities", type=int, nargs="+", default=[8, 64, 256])
    s = sub.add_parser("scan", help="node reads for range scans of different widths")
    s.add_argument("--n", type=int, default=200_000)
    s.add_argument("--capacity", type=int, default=64)
    a = sub.add_parser("amplification", help="fill, space and write amplification by insert order")
    a.add_argument("--n", type=int, default=100_000)
    a.add_argument("--capacity", type=int, default=64)
    a.add_argument("--entry-bytes", type=int, default=64, help="bytes per key plus value")
    a.add_argument("--checkpoint", type=int, default=10_000, help="inserts between dirty-page flushes")
    for p in (w, g, s, a):
        p.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    {"walk": cmd_walk, "grow": cmd_grow, "scan": cmd_scan, "amplification": cmd_amp}[args.cmd](args)


if __name__ == "__main__":
    main()
