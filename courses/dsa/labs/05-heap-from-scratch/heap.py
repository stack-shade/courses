#!/usr/bin/env python3
"""A binary min-heap from scratch, checked against heapq, then used for top-k and k-way merge.

Run `python3 heap.py --help` for the flags. Standard library only.
"""
import argparse
import heapq
import random
import time


class MinHeap:
    """Array-backed binary min-heap. Children of i are 2i+1 and 2i+2; parent is (i-1)//2."""

    def __init__(self, items=None, bug="none"):
        self.a = []
        self.swaps = 0
        self.bug = bug
        if items:
            self.a = list(items)
            self.heapify()

    def __len__(self):
        return len(self.a)

    def peek(self):
        return self.a[0]

    def push(self, x):
        self.a.append(x)
        self._sift_up(len(self.a) - 1)

    def pop(self):
        a = self.a
        last = a.pop()
        if not a:
            return last
        top = a[0]
        a[0] = last
        self._sift_down(0)
        return top

    def pushpop(self, x):
        """Push x, then pop the smallest. Faster than the two calls when x is large."""
        if self.a and self.a[0] < x:
            x, self.a[0] = self.a[0], x
            self._sift_down(0)
        return x

    def heapify(self):
        """Bottom-up: sift down every internal node, last one first. O(n) total."""
        for i in range(len(self.a) // 2 - 1, -1, -1):
            self._sift_down(i)

    def _sift_up(self, i):
        a = self.a
        while i > 0:
            parent = (i - 1) // 2
            if a[i] < a[parent]:
                a[i], a[parent] = a[parent], a[i]
                self.swaps += 1
                i = parent
            else:
                return

    def _sift_down(self, i):
        a = self.a
        n = len(a)
        while True:
            left = 2 * i + 1
            if left >= n:
                return
            small = left
            right = left + 1
            if self.bug != "left-child-only" and right < n and a[right] < a[left]:
                small = right
            if a[small] < a[i]:
                a[i], a[small] = a[small], a[i]
                self.swaps += 1
                i = small
            else:
                return

    def is_valid(self):
        a = self.a
        return all(a[(i - 1) // 2] <= a[i] for i in range(1, len(a)))


# ---------------------------------------------------------------------------
# Uses
# ---------------------------------------------------------------------------

def top_k_largest(stream, k, heap_kind="min"):
    """Keep the k largest seen so far in a size-k MIN-heap: the root is the weakest of them."""
    if heap_kind == "max":
        # BUG on purpose: a max-heap keeps evicting the best item instead of the weakest
        h = MinHeap()
        for x in stream:
            h.push(-x)
            if len(h) > k:
                h.pop()            # removes the LARGEST original value
        return sorted((-v for v in h.a), reverse=True)
    h = MinHeap()
    for x in stream:
        if len(h) < k:
            h.push(x)
        elif x > h.peek():
            h.pushpop(x)
    return sorted(h.a, reverse=True)


def k_way_merge(lists):
    """Merge k sorted lists. The heap holds one (value, list id, index) per list."""
    h = MinHeap()
    for li, xs in enumerate(lists):
        if xs:
            h.push((xs[0], li, 0))
    out = []
    while len(h):
        v, li, i = h.pop()
        out.append(v)
        if i + 1 < len(lists[li]):
            h.push((lists[li][i + 1], li, i + 1))
    return out


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def draw(a, width=64):
    """Print a small heap level by level, each value centred over its children."""
    lines = []
    level, start = 0, 0
    while start < len(a):
        count = 1 << level
        row = a[start:start + count]
        slot = width // count
        lines.append("".join(str(v).center(slot) for v in row).rstrip())
        start += count
        level += 1
    return "\n".join(lines)


# ---------------------------------------------------------------------------

def self_test(rng, ops):
    h = MinHeap()
    ref = []
    for _ in range(ops):
        r = rng.random()
        if r < 0.55 or not ref:
            x = rng.randint(-1000, 1000)
            h.push(x)
            heapq.heappush(ref, x)
        elif r < 0.9:
            assert h.pop() == heapq.heappop(ref)
        else:
            x = rng.randint(-1000, 1000)
            assert h.pushpop(x) == heapq.heappushpop(ref, x)
        assert len(h) == len(ref) and (not ref or h.peek() == ref[0])
    assert h.is_valid()
    for _ in range(200):
        xs = [rng.randint(0, 50) for _ in range(rng.randint(0, 80))]
        hh = MinHeap(xs)
        assert hh.is_valid()
        assert [hh.pop() for _ in range(len(xs))] == sorted(xs)
        k = rng.randint(1, 10)
        assert top_k_largest(xs, k) == heapq.nlargest(k, xs)
        lists = [sorted(rng.randint(0, 99) for _ in range(rng.randint(0, 9))) for _ in range(rng.randint(1, 6))]
        assert k_way_merge(lists) == list(heapq.merge(*lists)) == sorted(sum(lists, []))
    print("self-test passed: {:,} random push/pop/pushpop ops match heapq; heapify, top-k and "
          "k-way merge match heapq.nlargest, heapq.merge and sorted on 200 cases".format(ops))


def demo(rng):
    xs = [rng.randint(1, 99) for _ in range(15)]
    print("Input:", xs)
    h = MinHeap(xs)
    print("\nAfter heapify (array: {}):\n".format(h.a))
    print(draw(h.a))
    out = [h.pop() for _ in range(5)]
    print("\nPopped 5 times: {}  (each pop moves the last leaf to the root and sifts it down)".format(out))
    print("\nHeap now (array: {}):\n".format(h.a))
    print(draw(h.a))


def heapify_vs_push(rng):
    print("Building a heap: n pushes (sift up each) vs bottom-up heapify (sift down)")
    print("{:>10}  {:>14}  {:>14}  {:>8}".format("n", "push swaps", "heapify swaps", "ratio"))
    print("{:>10}  {:>14}  {:>14}  {:>8}".format("-" * 10, "-" * 14, "-" * 14, "-" * 8))
    for n in (1_000, 10_000, 100_000):
        xs = list(range(n, 0, -1))  # descending: worst case for sift-up
        a = MinHeap()
        for x in xs:
            a.push(x)
        b = MinHeap(xs)
        print("{:>10,}  {:>14,}  {:>14,}  {:>7.1f}x".format(n, a.swaps, b.swaps, a.swaps / b.swaps))


def topk_race(rng, n, k):
    stream = [rng.randint(0, 10 ** 9) for _ in range(n)]
    print("\nTop-{} of {:,} numbers (times are machine-dependent):".format(k, n))
    print("{:<26} {:>10}  {}".format("method", "time", "same answer as sorted()"))
    want = sorted(stream, reverse=True)[:k]
    rows = []
    t0 = time.perf_counter(); got = top_k_largest(stream, k); rows.append(("size-k min-heap (ours)", time.perf_counter() - t0, got))
    t0 = time.perf_counter(); got = heapq.nlargest(k, stream); rows.append(("heapq.nlargest", time.perf_counter() - t0, got))
    t0 = time.perf_counter(); got = sorted(stream, reverse=True)[:k]; rows.append(("sort everything", time.perf_counter() - t0, got))
    t0 = time.perf_counter(); h = MinHeap(); [h.push(-x) for x in stream]; got = [-h.pop() for _ in range(k)]
    rows.append(("full heap of n, pop k", time.perf_counter() - t0, got))
    for name, dt, got in rows:
        print("{:<26} {:>7.1f} ms  {}".format(name, dt * 1e3, "yes" if got == want else "NO"))
    print("memory: the size-k heap holds {} items; the full heap holds {:,}".format(k, n))


def merge_demo(rng):
    lists = [sorted(rng.randint(0, 99) for _ in range(5)) for _ in range(4)]
    print("\nk-way merge of 4 sorted lists:")
    for i, xs in enumerate(lists):
        print("  list {}: {}".format(i, xs))
    out = k_way_merge(lists)
    print("  merged: {}".format(out))
    print("  equals heapq.merge: {}".format(out == list(heapq.merge(*lists))))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=5)
    p.add_argument("--test", action="store_true", help="run the self-test and exit")
    p.add_argument("--ops", type=int, default=50_000, help="random operations in --test")
    p.add_argument("--n", type=int, default=200_000, help="stream length for the top-k race")
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--bug", choices=["none", "left-child-only"], default="none",
                   help="Break it: sift down always picks the left child")
    p.add_argument("--topk-heap", choices=["min", "max"], default="min",
                   help="Break it: keep the top k in a max-heap instead of a min-heap")
    args = p.parse_args(argv)
    rng = random.Random(args.seed)

    if args.test:
        self_test(rng, args.ops)
        return

    if args.bug != "none":
        bad = 0
        for t in range(1000):
            xs = [rng.randint(0, 99) for _ in range(rng.randint(2, 20))]
            h = MinHeap(xs, bug=args.bug)
            out = [h.pop() for _ in range(len(xs))]
            if out != sorted(xs):
                bad += 1
                if bad == 1:
                    first = (xs, out)
        print("bug '{}': {} of 1,000 heap sorts came out wrong".format(args.bug, bad))
        if bad:
            xs, out = first
            print("first failure\n  input:  {}\n  popped: {}\n  sorted: {}".format(xs, out, sorted(xs)))
        return

    if args.topk_heap == "max":
        stream = [rng.randint(0, 999) for _ in range(20)]
        print("stream:", stream)
        print("top-5 with a min-heap (correct):", top_k_largest(stream, 5))
        print("top-5 with a max-heap (bug):    ", top_k_largest(stream, 5, heap_kind="max"))
        print("heapq.nlargest(5):              ", heapq.nlargest(5, stream))
        return

    demo(rng)
    print()
    heapify_vs_push(rng)
    topk_race(rng, args.n, args.k)
    merge_demo(rng)


if __name__ == "__main__":
    main()
