#!/usr/bin/env python3
"""Lab 04: keyset versus offset pagination.

Builds a feed of posts in an in-memory SQLite database and fetches pages of
20 at increasing depth with OFFSET and with a keyset cursor. For each page it
reports the median time and the number of SQLite virtual-machine steps, which
is a deterministic measure of work done.
"""
import argparse
import random
import sqlite3
import statistics
import time

PAGE = 20

OFFSET_SQL = """SELECT id, created_at, title FROM posts
ORDER BY created_at DESC, id DESC
LIMIT :page OFFSET :offset"""

KEYSET_SQL = """SELECT id, created_at, title FROM posts
WHERE (created_at, id) < (:c_at, :c_id)
ORDER BY created_at DESC, id DESC
LIMIT :page"""


def build(rows, seed, index=True, distinct_times=None):
    """Posts with second-resolution timestamps. Many posts share a timestamp."""
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE posts (id INTEGER PRIMARY KEY, created_at INTEGER NOT NULL, "
               "author_id INTEGER NOT NULL, title TEXT NOT NULL)")
    distinct_times = distinct_times or rows // 3
    t0 = 1_735_689_600  # 2025-01-01 00:00:00 UTC
    db.executemany("INSERT INTO posts VALUES (?, ?, ?, ?)",
                   ((i, t0 + rng.randrange(distinct_times), rng.randint(1, 5000), "post %d" % i)
                    for i in range(1, rows + 1)))
    if index:
        db.execute("CREATE INDEX idx_posts_feed ON posts(created_at, id)")
    db.commit()
    return db


class StepCounter:
    """Counts SQLite VM instructions via the progress handler (every N steps)."""

    def __init__(self, db, every=100):
        self.db, self.every, self.calls = db, every, 0

    def __enter__(self):
        self.calls = 0
        self.db.set_progress_handler(self._tick, self.every)
        return self

    def _tick(self):
        self.calls += 1
        return 0

    def __exit__(self, *exc):
        self.db.set_progress_handler(None, self.every)

    @property
    def steps(self):
        return self.calls * self.every


def measure(db, sql, params, repeat=5):
    times = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        rows = db.execute(sql, params).fetchall()
        times.append((time.perf_counter() - t0) * 1000)
    with StepCounter(db) as sc:
        db.execute(sql, params).fetchall()
    return statistics.median(times), sc.steps, rows


def cursor_at(db, offset):
    """The (created_at, id) of the last row on the page before `offset`."""
    if offset == 0:
        return {"c_at": 1 << 62, "c_id": 1 << 62}
    row = db.execute("SELECT created_at, id FROM posts ORDER BY created_at DESC, id DESC "
                     "LIMIT 1 OFFSET ?", (offset - 1,)).fetchone()
    return {"c_at": row[0], "c_id": row[1]}


def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).rjust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) for c, w in zip(r, widths)))


def compare(db, rows, pages):
    out = []
    for p in pages:
        offset = (p - 1) * PAGE
        if offset >= rows:
            break
        o_ms, o_steps, o_rows = measure(db, OFFSET_SQL, {"page": PAGE, "offset": offset})
        k_ms, k_steps, k_rows = measure(db, KEYSET_SQL, dict(cursor_at(db, offset), page=PAGE))
        assert o_rows == k_rows, "offset and keyset pages differ at page %d" % p
        out.append(["{:,}".format(p), "{:,}".format(offset), "{:.3f}".format(o_ms), "{:,}".format(o_steps),
                    "{:.3f}".format(k_ms), "{:,}".format(k_steps)])
    print_table(["page", "offset", "offset ms", "offset steps", "keyset ms", "keyset steps"], out)
    print("\nEvery page was checked: offset and keyset returned the same 20 rows.")


def show_plans(db):
    for name, sql, params in (("OFFSET", OFFSET_SQL, {"page": PAGE, "offset": 1000}),
                              ("KEYSET", KEYSET_SQL, {"page": PAGE, "c_at": 1, "c_id": 1})):
        plan = [r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql, params)]
        print("{:<7} {}".format(name, " | ".join(plan)))


def walk(db, sql_first, sql_next, cursor_of):
    """Read every page; return the list of ids in the order seen."""
    seen = []
    rows = db.execute(sql_first, {"page": PAGE}).fetchall()
    while rows:
        seen.extend(r[0] for r in rows)
        rows = db.execute(sql_next, dict(cursor_of(rows[-1]), page=PAGE)).fetchall()
    return seen


def break_ties(seed):
    db = build(20_000, seed, distinct_times=2_000)
    total = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    first = "SELECT id, created_at FROM posts ORDER BY created_at DESC, id DESC LIMIT :page"
    bad_next = ("SELECT id, created_at FROM posts WHERE created_at < :c_at "
                "ORDER BY created_at DESC, id DESC LIMIT :page")
    good_next = ("SELECT id, created_at FROM posts WHERE (created_at, id) < (:c_at, :c_id) "
                 "ORDER BY created_at DESC, id DESC LIMIT :page")
    bad = walk(db, first, bad_next, lambda r: {"c_at": r[1]})
    good = walk(db, first, good_next, lambda r: {"c_at": r[1], "c_id": r[0]})
    print("== Break: cursor on created_at alone (not unique)")
    print("{:,} posts share {:,} distinct timestamps (about 10 per second).\n".format(total, 2000))
    print_table(["cursor", "rows seen", "unique", "missing"], [
        ["created_at", "{:,}".format(len(bad)), "{:,}".format(len(set(bad))), "{:,}".format(total - len(set(bad)))],
        ["(created_at, id)", "{:,}".format(len(good)), "{:,}".format(len(set(good))), "{:,}".format(total - len(set(good)))],
    ])


def break_moving(seed):
    rng = random.Random(seed)
    db = build(10_000, seed)
    newest = db.execute("SELECT MAX(created_at), MAX(id) FROM posts").fetchone()
    now, next_id = newest[0] + 1, newest[1] + 1
    seen_off, seen_key = [], []
    cursor = cursor_at(db, 0)
    for page in range(10):
        seen_off += [r[0] for r in db.execute(OFFSET_SQL, {"page": PAGE, "offset": page * PAGE})]
        rows = db.execute(KEYSET_SQL, dict(cursor, page=PAGE)).fetchall()
        seen_key += [r[0] for r in rows]
        cursor = {"c_at": rows[-1][1], "c_id": rows[-1][0]}
        # between page requests, other users publish new posts at the top of the feed
        for _ in range(rng.randint(2, 6)):
            db.execute("INSERT INTO posts VALUES (?, ?, 1, 'new')", (next_id, now))
            next_id += 1
            now += 1
    print("== Break: new posts arrive while a reader pages through the feed")
    print("A reader fetches 10 pages of 20; 2-6 new posts arrive before each next page.\n")
    print_table(["method", "rows shown", "unique", "duplicates"], [
        ["OFFSET", len(seen_off), len(set(seen_off)), len(seen_off) - len(set(seen_off))],
        ["keyset", len(seen_key), len(set(seen_key)), len(seen_key) - len(set(seen_key))],
    ])


def break_noindex(rows, seed):
    db = build(rows, seed, index=False)
    print("== Break: keyset pagination without an index on (created_at, id)")
    show_plans(db)
    print()
    compare(db, rows, [1, 100, 10_000])


def main():
    ap = argparse.ArgumentParser(description="Compare OFFSET and keyset pagination in SQLite.")
    ap.add_argument("--rows", type=int, default=500_000, help="posts in the table (default 500,000)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--plans", action="store_true", help="print EXPLAIN QUERY PLAN for both queries and exit")
    ap.add_argument("--break", dest="brk", choices=["ties", "moving-data", "no-index"],
                    help="run a failure-mode experiment")
    args = ap.parse_args()
    if args.brk == "ties":
        return break_ties(args.seed)
    if args.brk == "moving-data":
        return break_moving(args.seed)
    if args.brk == "no-index":
        return break_noindex(min(args.rows, 200_000), args.seed)
    t0 = time.perf_counter()
    db = build(args.rows, args.seed)
    print("Built posts table: {:,} rows in {:.1f} s, page size {}\n".format(
        args.rows, time.perf_counter() - t0, PAGE))
    if args.plans:
        show_plans(db)
        return
    compare(db, args.rows, [1, 10, 100, 1_000, 5_000, 10_000, 20_000, 25_000])


if __name__ == "__main__":
    main()
