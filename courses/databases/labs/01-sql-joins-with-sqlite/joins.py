#!/usr/bin/env python3
"""Lab 01: SQL joins with SQLite.

Builds a small shop database in memory, then answers questions with joins
and aggregates. Run with no arguments to see every step, or pick one with
--step. Use --break to run the failure-mode experiments.
"""
import argparse
import random
import sqlite3

SCHEMA = """
CREATE TABLE customers (
    id      INTEGER PRIMARY KEY,
    name    TEXT NOT NULL,
    city    TEXT NOT NULL
);
CREATE TABLE products (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    category  TEXT NOT NULL,
    price     INTEGER NOT NULL          -- cents
);
CREATE TABLE orders (
    id           INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(id),
    status       TEXT NOT NULL,          -- 'paid' or 'cancelled'
    ordered_on   TEXT NOT NULL
);
CREATE TABLE order_items (
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL,
    PRIMARY KEY (order_id, product_id)
);
CREATE TABLE payments (
    id        INTEGER PRIMARY KEY,
    order_id  INTEGER NOT NULL REFERENCES orders(id),
    amount    INTEGER NOT NULL          -- cents
);
"""

CUSTOMERS = [
    ("Asha", "Pune"), ("Ben", "Leeds"), ("Chen", "Pune"), ("Dara", "Austin"),
    ("Eli", "Leeds"), ("Farah", "Austin"), ("Gus", "Pune"), ("Hana", "Leeds"),
]
PRODUCTS = [
    ("Kettle", "kitchen", 2500), ("Mug", "kitchen", 800),
    ("Lamp", "home", 4000), ("Rug", "home", 9000),
    ("Notebook", "office", 300), ("Pen set", "office", 1200),
]


def build(seed):
    """Create the shop database. Every order is fully paid, in 1 or 2 payments."""
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO customers (name, city) VALUES (?, ?)", CUSTOMERS)
    db.executemany("INSERT INTO products (name, category, price) VALUES (?, ?, ?)", PRODUCTS)
    prices = {i + 1: p[2] for i, p in enumerate(PRODUCTS)}
    # Customers 7 and 8 (Gus, Hana) never order, so the LEFT JOIN steps have
    # customers with no rows on the right. Others may also get none by chance.
    order_id = 0
    for _ in range(14):
        order_id += 1
        cust = rng.randint(1, 6)
        status = "cancelled" if rng.random() < 0.15 else "paid"
        day = "2025-03-{:02d}".format(rng.randint(1, 28))
        db.execute("INSERT INTO orders VALUES (?, ?, ?, ?)", (order_id, cust, status, day))
        total = 0
        for pid in rng.sample(sorted(prices), rng.randint(1, 3)):
            qty = rng.randint(1, 3)
            total += qty * prices[pid]
            db.execute("INSERT INTO order_items VALUES (?, ?, ?)", (order_id, pid, qty))
        if status == "paid":
            if rng.random() < 0.4:              # split into two instalments
                first = total // 2
                db.execute("INSERT INTO payments (order_id, amount) VALUES (?, ?)", (order_id, first))
                db.execute("INSERT INTO payments (order_id, amount) VALUES (?, ?)", (order_id, total - first))
            else:
                db.execute("INSERT INTO payments (order_id, amount) VALUES (?, ?)", (order_id, total))
    db.commit()
    return db


def show(db, title, sql, money_cols=()):
    """Run a query and print it as an aligned table."""
    cur = db.execute(sql)
    headers = [d[0] for d in cur.description]
    rows = cur.fetchall()
    cells = []
    for row in rows:
        out = []
        for h, v in zip(headers, row):
            if v is None:
                out.append("NULL")
            elif h in money_cols:
                out.append("{:,.2f}".format(v / 100))
            else:
                out.append(str(v))
        cells.append(out)
    widths = [max(len(h), *(len(r[i]) for r in cells)) if cells else len(h)
              for i, h in enumerate(headers)]
    print("== " + title)
    print("\n".join("   " + line for line in sql.strip().splitlines()))
    print()
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r, raw in zip(cells, rows):
        print("  ".join(c.rjust(w) if isinstance(v, (int, float)) else c.ljust(w)
                        for c, w, v in zip(r, widths, raw)))
    print("({} row{})\n".format(len(rows), "" if len(rows) == 1 else "s"))
    return rows


def step1(db):
    show(db, "Step 1: inner join (orders with customer names)", """
SELECT o.id AS order_id, c.name, o.status, o.ordered_on
FROM orders AS o
JOIN customers AS c ON c.id = o.customer_id
ORDER BY o.id
LIMIT 6;""")


def step2(db):
    show(db, "Step 2: left join keeps customers with no orders", """
SELECT c.name, COUNT(o.id) AS orders
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.id
GROUP BY c.id
ORDER BY orders DESC, c.name;""")


def step3(db):
    show(db, "Step 3: revenue by category (paid orders only), HAVING filters groups", """
SELECT p.category,
       COUNT(DISTINCT o.id)        AS orders,
       SUM(oi.quantity)            AS units,
       SUM(oi.quantity * p.price)  AS revenue
FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.id
JOIN products    AS p  ON p.id = oi.product_id
WHERE o.status = 'paid'
GROUP BY p.category
HAVING SUM(oi.quantity * p.price) > 10000
ORDER BY revenue DESC;""", money_cols=("revenue",))


FANOUT_SQL = """
SELECT c.name,
       SUM(oi.quantity * p.price) AS item_total,
       SUM(pay.amount)            AS paid_total
FROM customers AS c
JOIN orders      AS o   ON o.customer_id = c.id
JOIN order_items AS oi  ON oi.order_id = o.id
JOIN products    AS p   ON p.id = oi.product_id
JOIN payments    AS pay ON pay.order_id = o.id
WHERE o.status = 'paid'
GROUP BY c.id
ORDER BY c.name;"""

FIXED_SQL = """
WITH items AS (
    SELECT oi.order_id, SUM(oi.quantity * p.price) AS item_total
    FROM order_items AS oi JOIN products AS p ON p.id = oi.product_id
    GROUP BY oi.order_id
), paid AS (
    SELECT order_id, SUM(amount) AS paid_total
    FROM payments GROUP BY order_id
)
SELECT c.name,
       SUM(items.item_total) AS item_total,
       SUM(paid.paid_total)  AS paid_total
FROM customers AS c
JOIN orders AS o ON o.customer_id = c.id
JOIN items ON items.order_id = o.id
JOIN paid  ON paid.order_id  = o.id
WHERE o.status = 'paid'
GROUP BY c.id
ORDER BY c.name;"""


def step4(db):
    show(db, "Step 4: totals per customer, one join per side (correct)", FIXED_SQL,
         money_cols=("item_total", "paid_total"))
    show(db, "Step 4 check: grand totals straight from the base tables", """
SELECT (SELECT SUM(oi.quantity * p.price)
        FROM order_items oi JOIN products p ON p.id = oi.product_id
        JOIN orders o ON o.id = oi.order_id WHERE o.status = 'paid') AS items_grand,
       (SELECT SUM(amount) FROM payments)                          AS paid_grand;""",
         money_cols=("items_grand", "paid_grand"))


def break_fanout(db):
    show(db, "Break: join items AND payments in one query (fan-out)", FANOUT_SQL,
         money_cols=("item_total", "paid_total"))
    a = dict((r[0], (r[1], r[2])) for r in db.execute(FANOUT_SQL))
    b = dict((r[0], (r[1], r[2])) for r in db.execute(FIXED_SQL))
    print("Customers whose totals are inflated by the fan-out:")
    print("  {:<6} {:>12} {:>12} {:>12} {:>12}".format("name", "items wrong", "items right",
                                                      "paid wrong", "paid right"))
    for name in sorted(a):
        if a[name] != b[name]:
            print("  {:<6} {:>12,.2f} {:>12,.2f} {:>12,.2f} {:>12,.2f}".format(
                name, a[name][0] / 100, b[name][0] / 100, a[name][1] / 100, b[name][1] / 100))
    print()


def break_left_where(db):
    show(db, "Break: filter on the outer table in WHERE (left join becomes inner)", """
SELECT c.name, COUNT(o.id) AS paid_orders
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.id
WHERE o.status = 'paid'
GROUP BY c.id
ORDER BY c.name;""")
    show(db, "Fix: move the filter into the ON clause", """
SELECT c.name, COUNT(o.id) AS paid_orders
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.id AND o.status = 'paid'
GROUP BY c.id
ORDER BY c.name;""")


def break_count_star(db):
    show(db, "Break: COUNT(*) counts the NULL row a left join adds", """
SELECT c.name, COUNT(*) AS count_star, COUNT(o.id) AS count_id
FROM customers AS c
LEFT JOIN orders AS o ON o.customer_id = c.id
GROUP BY c.id
ORDER BY count_id, c.name
LIMIT 4;""")


STEPS = {1: step1, 2: step2, 3: step3, 4: step4}
BREAKS = {"fanout": break_fanout, "left-where": break_left_where, "count-star": break_count_star}


def main():
    ap = argparse.ArgumentParser(description="Joins and aggregates on a small shop database.")
    ap.add_argument("--step", type=int, choices=sorted(STEPS), help="run one step (default: all)")
    ap.add_argument("--break", dest="brk", choices=sorted(BREAKS), help="run a failure-mode experiment")
    ap.add_argument("--seed", type=int, default=42, help="random seed for the data (default 42)")
    ap.add_argument("--counts", action="store_true", help="print row counts per table and exit")
    args = ap.parse_args()
    db = build(args.seed)
    if args.counts:
        for t in ("customers", "products", "orders", "order_items", "payments"):
            print("{:<12} {:>3} rows".format(t, db.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]))
        return
    if args.brk:
        BREAKS[args.brk](db)
        return
    for n, fn in STEPS.items():
        if args.step in (None, n):
            fn(db)


if __name__ == "__main__":
    main()
