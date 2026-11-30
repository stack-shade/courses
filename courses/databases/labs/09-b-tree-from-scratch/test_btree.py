#!/usr/bin/env python3
"""Tests for btree.py. Run: python3 -m unittest -v test_btree.py"""
import math
import random
import unittest

from btree import BPlusTree


class Basics(unittest.TestCase):
    def test_empty_tree(self):
        t = BPlusTree(4)
        self.assertIsNone(t.get(1))
        self.assertEqual(list(t.range(0, 10)), [])
        self.assertEqual(t.height(), 1)

    def test_overwrite_keeps_size(self):
        t = BPlusTree(4)
        t.insert(5, "a")
        t.insert(5, "b")
        self.assertEqual(t.get(5), "b")
        self.assertEqual(t.size, 1)

    def test_capacity_must_allow_a_split(self):
        with self.assertRaises(ValueError):
            BPlusTree(2)


class AgainstADict(unittest.TestCase):
    """Random inserts and lookups must agree with a plain dict, for every shape."""

    def run_case(self, capacity, order, split, n=3000, seed=1):
        rng = random.Random(seed)
        keys = list(range(n))
        if order == "random":
            rng.shuffle(keys)
        elif order == "reverse":
            keys.reverse()
        t, ref = BPlusTree(capacity, split), {}
        for k in keys:
            v = rng.random()
            t.insert(k, v)
            ref[k] = v
            if rng.random() < 0.1:                 # some overwrites
                k2 = rng.choice(keys)
                if k2 in ref:
                    t.insert(k2, -1)
                    ref[k2] = -1
        t.check()
        self.assertEqual(t.size, len(ref))
        for k in rng.sample(list(ref), 500):
            self.assertEqual(t.get(k), ref[k])
        for k in (-1, n, n + 10):
            self.assertNotIn(k, t)
        lo, hi = n // 3, n // 3 + 257
        self.assertEqual(list(t.range(lo, hi)), [(k, ref[k]) for k in range(lo, hi)])

    def test_shapes(self):
        for capacity in (3, 4, 5, 16, 64):
            for order in ("random", "sequential", "reverse"):
                for split in ("middle", "rightmost"):
                    with self.subTest(capacity=capacity, order=order, split=split):
                        self.run_case(capacity, order, split)


class Shape(unittest.TestCase):
    def test_lookup_reads_equal_height(self):
        t = BPlusTree(8)
        for k in random.Random(2).sample(range(10**6), 5000):
            t.insert(k, None)
        t.reads = 0
        t.get(123)
        self.assertEqual(t.reads, t.height())

    def test_height_is_logarithmic(self):
        n, cap = 20000, 16
        t = BPlusTree(cap)
        for k in random.Random(3).sample(range(10**7), n):
            t.insert(k, None)
        # every non-root node is at least about half full, so fan-out >= cap/2
        worst = 1 + math.ceil(math.log(n / (cap // 2)) / math.log(cap // 2 + 1))
        self.assertLessEqual(t.height(), worst)

    def test_sequential_fill(self):
        mid, right = BPlusTree(32, "middle"), BPlusTree(32, "rightmost")
        for k in range(10000):
            mid.insert(k, None)
            right.insert(k, None)
        self.assertAlmostEqual(mid.stats()["fill"], 0.5, delta=0.03)
        self.assertGreater(right.stats()["fill"], 0.85)

    def test_range_reads_follow_leaf_links(self):
        t = BPlusTree(10)
        for k in range(1000):
            t.insert(k, None)
        t.reads = 0
        rows = list(t.range(100, 400))
        self.assertEqual(len(rows), 300)
        # one descent plus one read per extra leaf; leaves hold 5 keys (sequential, middle split)
        self.assertLessEqual(t.reads, t.height() + math.ceil(300 / 5) + 1)


if __name__ == "__main__":
    unittest.main()
