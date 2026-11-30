#!/usr/bin/env python3
"""Lab 03: indexes and query plans.

Builds a 300,000-row orders table in an in-memory SQLite database, then adds
indexes one at a time. After each index it prints EXPLAIN QUERY PLAN and the
median time for three queries, so you can watch the plan and the time change
together. Use --break for the failure-mode experiments.
"""
import argparse
import random
import sqlite3
import statistics
import time

STATUSES = [("delivered", 0.80), ("shipped", 0.12), ("cancelled", 0.05), ("pending", 0.03)]

QUERIES = {
    "Q1 one customer": (
        "SELECT id, created_at, amount FROM orders WHERE customer_id = :cust"),
    "Q2 recent pending": (
        "SELECT id, customer_id, created_at FROM orders "
        "WHERE status = 'pending' AND created_at >= '2025-06-01' ORDER BY created_at"),
    "Q3 customer total": (
        "SELECT SUM(amount) FROM orders WHERE customer_id = :cust"),
}

STAGES = [
    ("no indexes", None),
    ("+ idx_customer", "CREATE INDEX idx_customer ON orders(customer_id)"),
    ("+ idx_status_created", "CREATE INDEX idx_status_created ON orders(status, created_at)"),
    ("+ idx_customer_amount", "CREATE INDEX idx_customer_amount ON orders(customer_id, amount)"),
]


def build(rows, seed):
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE orders (
        id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, status TEXT NOT NULL,
        created_at TEXT NOT NULL, amount INTEGER NOT NULL)""")
    names = [s for s, _ in STATUSES]
    weights = [w for _, w in STATUSES]
    base = 1704067200  # 2024-01-01 00:00:00 UTC
    span = 2 * 365 * 86400

    def gen():
        for i in range(1, rows + 1):
            ts = base + rng.randrange(span)
            yield (i, rng.randint(1, 20000), rng.choices(names, weights)[0],
                   time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)), rng.randint(100, 50000))
    db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", gen())
    db.commit()
    return db


def plan(db, sql, params=None):
    rows = db.execute("EXPLAIN QUERY PLAN " + sql, params or {}).fetchall()
    return [r[-1] for r in rows]


def timed(db, sql, params=None, repeat=5):
    times = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        db.execute(sql, params or {}).fetchall()
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times)


def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) if _numeric(c) else str(c).ljust(w)
                        for c, w in zip(r, widths)).rstrip())


def _numeric(value):
    try:
        float(str(value).rstrip("x"))
        return True
    except ValueError:
        return False


def run_stages(db, upto, verbose):
    params = {"cust": 4242}
    summary = []
    for n, (label, ddl) in enumerate(STAGES[:upto + 1]):
        if ddl:
            t0 = time.perf_counter()
            db.execute(ddl)
            build_ms = (time.perf_counter() - t0) * 1000
            label_full = "{} (built in {:.0f} ms)".format(label, build_ms)
        else:
            label_full = label
        row = [label]
        if verbose:
            print("== Stage {}: {}".format(n, label_full))
        for qname, sql in QUERIES.items():
            ms = timed(db, sql, params)
            row.append("{:.2f}".format(ms))
            if verbose:
                print("  {:<18} {:>8.2f} ms   {}".format(qname, ms, " | ".join(plan(db, sql, params))))
        if verbose:
            print()
        summary.append(row)
    print("Median time in ms (5 runs each):")
    print_table(["stage"] + list(QUERIES), summary)


def show_plans(db, title, cases, params=None):
    print("== " + title)
    rows = []
    for label, sql in cases:
        rows.append([label, "{:.2f}".format(timed(db, sql, params)), " | ".join(plan(db, sql, params))])
    print_table(["query", "ms", "plan"], rows)
    print()


def break_function(db):
    db.execute("CREATE INDEX idx_created ON orders(created_at)")
    show_plans(db, "Break: wrap the indexed column in a function", [
        ("substr(created_at,1,7)='2025-03'",
         "SELECT COUNT(*) FROM orders WHERE substr(created_at, 1, 7) = '2025-03'"),
        ("created_at range",
         "SELECT COUNT(*) FROM orders WHERE created_at >= '2025-03-01' AND created_at < '2025-04-01'"),
    ])
    a = db.execute("SELECT COUNT(*) FROM orders WHERE substr(created_at, 1, 7) = '2025-03'").fetchone()[0]
    b = db.execute("SELECT COUNT(*) FROM orders WHERE created_at >= '2025-03-01' "
                   "AND created_at < '2025-04-01'").fetchone()[0]
    print("Both return the same count: {:,} and {:,}".format(a, b))


def break_leading(db):
    db.execute("CREATE INDEX idx_status_created ON orders(status, created_at)")
    sql = "SELECT COUNT(*) FROM orders WHERE created_at >= '2025-12-25'"
    show_plans(db, "Break: filter on the second column of a composite index", [
        ("created_at only (before ANALYZE)", sql),
        ("status + created_at",
         "SELECT COUNT(*) FROM orders WHERE status = 'pending' AND created_at >= '2025-12-25'"),
    ])
    db.execute("ANALYZE")
    show_plans(db, "After ANALYZE (the planner now knows status has only 4 values)", [
        ("created_at only (after ANALYZE)", sql),
    ])


def break_selectivity(db):
    db.execute("CREATE INDEX idx_status ON orders(status)")
    cases = [
        ("status='pending' via index", "SELECT SUM(amount) FROM orders INDEXED BY idx_status WHERE status = 'pending'"),
        ("status='pending' full scan", "SELECT SUM(amount) FROM orders NOT INDEXED WHERE status = 'pending'"),
        ("status='delivered' via index", "SELECT SUM(amount) FROM orders INDEXED BY idx_status WHERE status = 'delivered'"),
        ("status='delivered' full scan", "SELECT SUM(amount) FROM orders NOT INDEXED WHERE status = 'delivered'"),
    ]
    show_plans(db, "Break: force an index on a value that matches 80% of rows", cases)


def break_writes(rows, seed):
    print("== Break: the write cost of each extra index ({:,} inserts per run)".format(rows))
    extra = ["CREATE INDEX i1 ON t(customer_id)", "CREATE INDEX i2 ON t(status, created_at)",
             "CREATE INDEX i3 ON t(created_at)", "CREATE INDEX i4 ON t(amount)",
             "CREATE INDEX i5 ON t(customer_id, amount)"]
    rng = random.Random(seed)
    data = [(rng.randint(1, 20000), rng.choice("abcd"), "2025-%02d-%02d" % (rng.randint(1, 12), rng.randint(1, 28)),
             rng.randint(100, 50000)) for _ in range(rows)]
    out = []
    base = None
    for k in (0, 1, 3, 5):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, customer_id INT, status TEXT, created_at TEXT, amount INT)")
        for ddl in extra[:k]:
            db.execute(ddl)
        t0 = time.perf_counter()
        db.executemany("INSERT INTO t (customer_id, status, created_at, amount) VALUES (?, ?, ?, ?)", data)
        db.commit()
        ms = (time.perf_counter() - t0) * 1000
        base = base or ms
        out.append([k, "{:.0f}".format(ms), "{:.1f}x".format(ms / base)])
        db.close()
    print_table(["secondary indexes", "insert ms", "vs none"], out)


def main():
    ap = argparse.ArgumentParser(description="Watch indexes change SQLite query plans and timings.")
    ap.add_argument("--rows", type=int, default=300_000, help="rows in the orders table (default 300,000)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--stage", type=int, choices=range(len(STAGES)), default=len(STAGES) - 1,
                    help="stop after this stage (0 = no indexes)")
    ap.add_argument("--quiet", action="store_true", help="print only the summary table")
    ap.add_argument("--break", dest="brk", choices=["function", "leading-column", "selectivity", "writes"],
                    help="run a failure-mode experiment")
    args = ap.parse_args()
    if args.brk == "writes":
        break_writes(min(args.rows, 100_000), args.seed)
        return
    t0 = time.perf_counter()
    db = build(args.rows, args.seed)
    print("Built orders table: {:,} rows in {:.1f} s (SQLite {})\n".format(
        args.rows, time.perf_counter() - t0, sqlite3.sqlite_version))
    if args.brk == "function":
        break_function(db)
    elif args.brk == "leading-column":
        break_leading(db)
    elif args.brk == "selectivity":
        break_selectivity(db)
    else:
        run_stages(db, args.stage, not args.quiet)


if __name__ == "__main__":
    main()
