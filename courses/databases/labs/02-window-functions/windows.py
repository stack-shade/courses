#!/usr/bin/env python3
"""Lab 02: window functions in practice.

Generates a month of sales and a day of click events in an in-memory SQLite
database, then computes rankings, top-N per group, running totals, streaks
(gaps and islands) and sessions with window functions.
"""
import argparse
import datetime as dt
import random
import sqlite3

REPS = [("Asha", "north"), ("Ben", "north"), ("Chen", "north"), ("Dara", "north"),
        ("Eli", "south"), ("Farah", "south"), ("Gus", "south"), ("Hana", "south")]


def build(seed):
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE sales (id INTEGER PRIMARY KEY, rep TEXT, region TEXT,
                            day TEXT, amount INTEGER);
        CREATE TABLE clicks (user_id INTEGER, minute INTEGER);  -- minutes since 00:00
    """)
    start = dt.date(2025, 3, 1)
    for d in range(31):
        day = (start + dt.timedelta(days=d)).isoformat()
        for rep, region in REPS:
            if rng.random() < 0.45:                       # rep closes 1-2 deals today
                for _ in range(rng.randint(1, 2)):
                    amount = rng.randint(2, 40) * 50       # $100 .. $2,000
                    db.execute("INSERT INTO sales (rep, region, day, amount) VALUES (?,?,?,?)",
                               (rep, region, day, amount))
    for user in (1, 2, 3):
        t = rng.randint(6 * 60, 9 * 60)
        for _ in range(rng.randint(8, 12)):
            db.execute("INSERT INTO clicks VALUES (?, ?)", (user, t))
            # mostly short gaps, sometimes a long break that starts a new session
            t += rng.randint(1, 8) if rng.random() < 0.8 else rng.randint(35, 120)
    db.commit()
    return db


def table(db, title, sql, show_sql=True, fmt=None):
    cur = db.execute(sql)
    headers = [d[0] for d in cur.description]
    rows = cur.fetchall()
    fmt = fmt or {}
    cells = [[fmt[h](v) if h in fmt and v is not None else ("NULL" if v is None else str(v))
              for h, v in zip(headers, r)] for r in rows]
    widths = [max([len(h)] + [len(c[i]) for c in cells]) for i, h in enumerate(headers)]
    print("== " + title)
    if show_sql:
        print("\n".join("   " + l for l in sql.strip().splitlines()))
        print()
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for c, r in zip(cells, rows):
        print("  ".join(x.rjust(w) if isinstance(v, (int, float)) else x.ljust(w)
                        for x, w, v in zip(c, widths, r)))
    print("({} row{})\n".format(len(rows), "" if len(rows) == 1 else "s"))


def money(v):
    return "{:,.0f}".format(v)


def hhmm(v):
    return "{:02d}:{:02d}".format(int(v) // 60, int(v) % 60)


def step1(db):
    table(db, "Step 1: ROW_NUMBER, RANK and DENSE_RANK on tied deal counts (first two weeks)", """
SELECT region, rep, COUNT(*) AS deals,
       ROW_NUMBER() OVER w AS row_num,
       RANK()       OVER w AS rnk,
       DENSE_RANK() OVER w AS dense
FROM sales
WHERE day <= '2025-03-14'
GROUP BY region, rep
WINDOW w AS (PARTITION BY region ORDER BY COUNT(*) DESC)
ORDER BY region, deals DESC, rep;""")


def step2(db):
    table(db, "Step 2: top 2 deals per region (filter on the window result outside)", """
SELECT region, rep, day, amount
FROM (
    SELECT region, rep, day, amount,
           ROW_NUMBER() OVER (PARTITION BY region ORDER BY amount DESC, id) AS rn
    FROM sales
)
WHERE rn <= 2
ORDER BY region, rn;""", fmt={"amount": money})


def step3(db):
    table(db, "Step 3: running total and 7-day moving average of daily revenue", """
WITH daily AS (
    SELECT day, SUM(amount) AS revenue FROM sales GROUP BY day
)
SELECT day, revenue,
       SUM(revenue) OVER (ORDER BY day ROWS UNBOUNDED PRECEDING)          AS running,
       ROUND(AVG(revenue) OVER (ORDER BY day ROWS 6 PRECEDING), 0)       AS avg_7d,
       revenue - LAG(revenue) OVER (ORDER BY day)                         AS vs_prev
FROM daily
ORDER BY day
LIMIT 10;""", fmt={"revenue": money, "running": money, "avg_7d": money, "vs_prev": money})


def step4(db):
    table(db, "Step 4: longest streak of consecutive selling days per rep (gaps and islands)", """
WITH days AS (
    SELECT DISTINCT rep, day FROM sales
), grouped AS (
    SELECT rep, day,
           julianday(day) - ROW_NUMBER() OVER (PARTITION BY rep ORDER BY day) AS island
    FROM days
), streaks AS (
    SELECT rep, MIN(day) AS first_day, MAX(day) AS last_day, COUNT(*) AS days
    FROM grouped GROUP BY rep, island
)
SELECT rep, first_day, last_day, days
FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY rep ORDER BY days DESC, first_day) AS rn
      FROM streaks)
WHERE rn = 1
ORDER BY days DESC, rep;""")


def step5(db):
    table(db, "Step 5: split clicks into sessions (new session after 30 idle minutes)", """
WITH flagged AS (
    SELECT user_id, minute,
           CASE WHEN minute - LAG(minute) OVER (PARTITION BY user_id ORDER BY minute) <= 30
                THEN 0 ELSE 1 END AS new_session
    FROM clicks
), numbered AS (
    SELECT user_id, minute,
           SUM(new_session) OVER (PARTITION BY user_id ORDER BY minute
                                  ROWS UNBOUNDED PRECEDING) AS session
    FROM flagged
)
SELECT user_id, session, COUNT(*) AS clicks,
       MIN(minute) AS started, MAX(minute) AS ended, MAX(minute) - MIN(minute) AS minutes
FROM numbered
GROUP BY user_id, session
ORDER BY user_id, session;""", fmt={"started": hhmm, "ended": hhmm})


def break_frame(db):
    print("Break: ORDER BY a column with ties and keep the default frame.\n"
          "The default frame is RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW,\n"
          "so rows with the same ORDER BY value (peers) share one running total.\n")
    table(db, "Running total of the 8 smallest deals, ordered by amount", """
SELECT id, amount,
       SUM(amount) OVER (ORDER BY amount)                          AS range_default,
       SUM(amount) OVER (ORDER BY amount ROWS UNBOUNDED PRECEDING) AS rows_frame,
       SUM(amount) OVER (ORDER BY amount, id ROWS UNBOUNDED PRECEDING) AS rows_with_tiebreak
FROM sales
ORDER BY amount, id
LIMIT 8;""")


def break_where(db):
    sql = """
SELECT region, rep, amount,
       ROW_NUMBER() OVER (PARTITION BY region ORDER BY amount DESC) AS rn
FROM sales
WHERE rn <= 2;"""
    print("== Break: filter on a window function in WHERE")
    print("\n".join("   " + l for l in sql.strip().splitlines()))
    print()
    try:
        db.execute(sql).fetchall()
        print("(no error: this SQLite version accepted it)")
    except sqlite3.Error as exc:
        print("sqlite3.{}: {}".format(type(exc).__name__, exc))
    print("\nWHERE runs before window functions are computed, so 'rn' does not exist yet.\n"
          "Wrap the query in a subquery or CTE and filter outside (step 2).\n")


def break_partition(db):
    table(db, "Break: forget PARTITION BY (ranks across both regions)", """
SELECT region, rep, COUNT(*) AS deals,
       RANK() OVER (ORDER BY COUNT(*) DESC) AS rnk_global,
       RANK() OVER (PARTITION BY region ORDER BY COUNT(*) DESC) AS rnk_region
FROM sales
GROUP BY region, rep
ORDER BY rnk_global, rep;""")


STEPS = {1: step1, 2: step2, 3: step3, 4: step4, 5: step5}
BREAKS = {"frame": break_frame, "where": break_where, "no-partition": break_partition}


def main():
    ap = argparse.ArgumentParser(description="Window functions on sales and click data.")
    ap.add_argument("--step", type=int, choices=sorted(STEPS), help="run one step (default: all)")
    ap.add_argument("--break", dest="brk", choices=sorted(BREAKS), help="run a failure-mode experiment")
    ap.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    ap.add_argument("--clicks", type=int, metavar="USER", help="print raw clicks for one user and exit")
    args = ap.parse_args()
    db = build(args.seed)
    if args.clicks:
        table(db, "Raw clicks for user {}".format(args.clicks),
              "SELECT user_id, minute AS at, minute - LAG(minute) OVER (ORDER BY minute) AS gap_min "
              "FROM clicks WHERE user_id = {} ORDER BY minute".format(int(args.clicks)),
              show_sql=False, fmt={"at": hhmm})
        return
    if args.brk:
        BREAKS[args.brk](db)
        return
    for n, fn in STEPS.items():
        if args.step in (None, n):
            fn(db)


if __name__ == "__main__":
    main()
