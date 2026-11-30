#!/usr/bin/env python3
"""Tests for mvcc.py. Run: python3 -m unittest -v test_mvcc.py"""
import unittest

from mvcc import MVCCStore, SerializationError, WouldWait


def seeded(**rows):
    db = MVCCStore()
    t = db.begin()
    for k, v in rows.items():
        t.put(k, v)
    t.commit()
    return db


class Visibility(unittest.TestCase):
    def test_own_uncommitted_write_is_visible_only_to_me(self):
        db = seeded(a=1)
        w = db.begin()
        w.put("a", 2)
        r = db.begin()
        self.assertEqual(w.get("a"), 2)
        self.assertEqual(r.get("a"), 1)

    def test_aborted_write_is_never_visible(self):
        db = seeded(a=1)
        w = db.begin()
        w.put("a", 2)
        w.abort()
        self.assertEqual(db.begin().get("a"), 1)

    def test_aborted_delete_is_ignored(self):
        db = seeded(a=1)
        w = db.begin()
        w.delete("a")
        self.assertIsNone(w.get("a"))
        w.abort()
        self.assertEqual(db.begin().get("a"), 1)

    def test_committed_delete_hides_row(self):
        db = seeded(a=1)
        w = db.begin()
        w.delete("a")
        w.commit()
        self.assertIsNone(db.begin().get("a"))

    def test_repeatable_read_keeps_its_snapshot(self):
        db = seeded(a=1)
        r = db.begin("repeatable-read")
        self.assertEqual(r.get("a"), 1)
        w = db.begin()
        w.put("a", 2)
        w.commit()
        self.assertEqual(r.get("a"), 1)

    def test_read_committed_takes_a_new_snapshot_per_statement(self):
        db = seeded(a=1)
        r = db.begin("read-committed")
        self.assertEqual(r.get("a"), 1)
        w = db.begin()
        w.put("a", 2)
        w.commit()
        self.assertEqual(r.get("a"), 2)

    def test_txn_running_at_snapshot_stays_invisible_after_it_commits(self):
        db = seeded(a=1)
        w = db.begin()                     # lower xid than the reader
        w.put("a", 2)
        r = db.begin("repeatable-read")
        self.assertEqual(r.get("a"), 1)
        w.commit()
        self.assertEqual(r.get("a"), 1)    # needs the running list, not just xid < xmax

    def test_scan_sees_one_version_per_key(self):
        db = seeded(a=1, b=2)
        w = db.begin()
        w.put("a", 10)
        w.commit()
        self.assertEqual(db.begin().scan(), {"a": 10, "b": 2})


class WriteConflicts(unittest.TestCase):
    def test_concurrent_writer_must_wait(self):
        db = seeded(a=1)
        t1, t2 = db.begin(), db.begin()
        t1.put("a", 2)
        with self.assertRaises(WouldWait):
            t2.put("a", 3)

    def test_repeatable_read_first_updater_wins(self):
        db = seeded(a=1)
        t1, t2 = db.begin("repeatable-read"), db.begin("repeatable-read")
        t2.get("a")
        t1.put("a", 2)
        t1.commit()
        with self.assertRaises(SerializationError):
            t2.put("a", 3)

    def test_read_committed_updates_newest_version(self):
        db = seeded(a=1)
        t1, t2 = db.begin("read-committed"), db.begin("read-committed")
        t2.get("a")
        t1.put("a", 2)
        t1.commit()
        t2.put("a", t2.get("a") + 1)
        t2.commit()
        self.assertEqual(db.begin().get("a"), 3)


class Vacuum(unittest.TestCase):
    def test_vacuum_keeps_versions_an_open_snapshot_needs(self):
        db = seeded(a=1)
        r = db.begin("repeatable-read")
        r.get("a")
        for v in range(2, 6):
            w = db.begin()
            w.put("a", v)
            w.commit()
        removed, _ = db.vacuum()
        self.assertEqual(removed, 0)
        self.assertEqual(r.get("a"), 1)
        r.commit()
        removed, _ = db.vacuum()
        self.assertEqual(removed, 4)
        self.assertEqual(len(db.heap), 1)
        self.assertEqual(db.begin().get("a"), 5)

    def test_vacuum_removes_aborted_versions(self):
        db = seeded(a=1)
        w = db.begin()
        w.put("a", 2)
        w.abort()
        removed, _ = db.vacuum()
        self.assertEqual(removed, 1)
        self.assertEqual(db.begin().get("a"), 1)


if __name__ == "__main__":
    unittest.main()
