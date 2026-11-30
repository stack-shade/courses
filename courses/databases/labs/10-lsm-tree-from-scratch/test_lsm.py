#!/usr/bin/env python3
"""Tests for lsm.py. Run: python3 -m unittest -v test_lsm.py"""
import random
import unittest

from lsm import Bloom, LSMTree, TOMBSTONE


class BloomFilter(unittest.TestCase):
    def test_no_false_negatives(self):
        b = Bloom(1000, 10)
        keys = ["key%d" % i for i in range(1000)]
        for k in keys:
            b.add(k)
        self.assertTrue(all(b.may_contain(k) for k in keys))

    def test_false_positive_rate_near_theory(self):
        b = Bloom(5000, 10)
        for i in range(5000):
            b.add("in%d" % i)
        fp = sum(b.may_contain("out%d" % i) for i in range(20000)) / 20000
        self.assertLess(fp, 0.02)          # theory for 10 bits per key, 7 hashes: about 0.8%


class AgainstADict(unittest.TestCase):
    def run_case(self, strategy, bloom_bits, ops=6000, keys=500, seed=7):
        rng = random.Random(seed)
        t, ref = LSMTree(memtable_entries=50, strategy=strategy, bloom_bits=bloom_bits), {}
        for i in range(ops):
            k = "k%04d" % rng.randrange(keys)
            if rng.random() < 0.15:
                t.delete(k)
                ref.pop(k, None)
            else:
                t.put(k, "v%d" % i)
                ref[k] = "v%d" % i
            if i % 997 == 0:                   # check mid-way, with data in the memtable too
                for k2 in rng.sample(range(keys), 50):
                    key = "k%04d" % k2
                    self.assertEqual(t.get(key), ref.get(key), (strategy, i, key))
        for k2 in range(keys):
            key = "k%04d" % k2
            self.assertEqual(t.get(key), ref.get(key), (strategy, key))
        self.assertIsNone(t.get("k0100x"))
        self.assertEqual(t.scan("k0100", "k0200"),
                         sorted((k, v) for k, v in ref.items() if "k0100" <= k < "k0200"))

    def test_strategies(self):
        for strategy in ("leveled", "tiered", "none"):
            for bits in (0, 10):
                with self.subTest(strategy=strategy, bloom_bits=bits):
                    self.run_case(strategy, bits)


class Structure(unittest.TestCase):
    def fill(self, strategy, ops=20000, keys=2000):
        rng = random.Random(3)
        t = LSMTree(memtable_entries=100, strategy=strategy)
        for _ in range(ops):
            t.put("k%05d" % rng.randrange(keys), "x" * 20)
        t.flush()
        return t

    def test_leveled_levels_do_not_overlap(self):
        t = self.fill("leveled")
        for lvl in t.levels[1:]:
            for a, b in zip(lvl, lvl[1:]):
                self.assertLess(a.max, b.min)

    def test_compaction_reduces_space_and_tables(self):
        none, leveled = self.fill("none"), self.fill("leveled")
        self.assertLess(len(leveled.tables()), len(none.tables()))
        self.assertLess(leveled.disk_bytes() / leveled.live_bytes(), none.disk_bytes() / none.live_bytes())
        self.assertGreater(leveled.disk_bytes_written, none.disk_bytes_written)

    def test_tombstones_dropped_at_the_bottom(self):
        t = LSMTree(memtable_entries=10, strategy="leveled")
        for i in range(200):
            t.put("k%03d" % i, "v")
        for i in range(200):
            t.delete("k%03d" % i)
        for i in range(2000):                  # unrelated writes push everything down
            t.put("z%04d" % i, "v")
        t.flush()
        bottom = [x for x in t.levels if x][-1]
        stored = [v for tbl in bottom for k, v in zip(tbl.keys, tbl.vals) if k.startswith("k")]
        self.assertNotIn(TOMBSTONE, stored)
        self.assertIsNone(t.get("k005"))


if __name__ == "__main__":
    unittest.main()
