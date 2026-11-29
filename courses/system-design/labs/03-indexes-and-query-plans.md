---
title: "Indexes and query plans"
slug: 03-indexes-and-query-plans
order: 3
stage: A
summary: "Load one million rows into SQLite, time real queries, read EXPLAIN QUERY PLAN before and after adding indexes, and see why composite index column order matters."
level: beginner
estimatedMinutes: 50
status: draft
prerequisites: [06-data-models-and-transactions, 07-storage-engine-internals]
tools: [python3, sqlite3]
lastReviewed: 2026-11-29
---

## Goal

You will measure what an index actually buys you, and what it costs:

- Watch a full table scan turn into an index search, and measure the speed-up.
- Read `EXPLAIN QUERY PLAN` output: `SCAN`, `SEARCH ... USING INDEX`, `COVERING INDEX` and `USE TEMP B-TREE FOR ORDER BY`.
- Show that a composite index helps only when the query uses its leftmost columns.
- See why an index on a low-selectivity column helps much less.

Background: [Data models and transactions](../lessons/06-data-models-and-transactions.md) and [Storage engine internals](../lessons/07-storage-engine-internals.md).

## Setup

- Python 3.10+ with the built-in `sqlite3` module. No server is needed.
- About 70 MB of free disk for `lab03.db`.
- Optional: the `sqlite3` command-line shell for step 6.

The table models an online shop's `orders`: 1,000,000 rows, 50,000 customers (about 20 orders each), 5 statuses and one year of timestamps.

## Steps

1. Save the script below as `indexes.py`.
2. Run `python3 indexes.py`. It takes 10 to 30 seconds. Most of that time is the initial insert.
3. Read the output one step at a time. For each query, note the plan line and the time per query.
4. Answer before you look at the output: in step 4 of the script, the only index is `(status, created_at, customer_id)`. Can Q1 (`WHERE customer_id = ?`) use it? Why or why not?
5. Change Q2 to `ORDER BY created_at ASC`. Does the composite index still avoid the temp B-tree? (SQLite can walk an index backwards or forwards.)
6. Optional, with the shell: `sqlite3 lab03.db`, then `.eqp on` and run your own queries. Try `WHERE customer_id > 49000`, `WHERE total_cents * 2 > 1000` and `WHERE status IN ('paid','shipped')`.
7. Delete `lab03.db` when you are done.

```python
"""Indexes and query plans with SQLite (Lab 03)."""
import random
import sqlite3
import time

DB_PATH = "lab03.db"
ROWS = 1_000_000
random.seed(42)

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.executescript("""
DROP TABLE IF EXISTS orders;
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    status      TEXT    NOT NULL,
    created_at  INTEGER NOT NULL,   -- unix seconds
    total_cents INTEGER NOT NULL
);
""")

STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled"]
start = time.perf_counter()
batch = []
for i in range(1, ROWS + 1):
    batch.append((
        i,
        random.randint(1, 50_000),                 # 50k customers, ~20 orders each
        random.choice(STATUSES),
        1_700_000_000 + random.randint(0, 31_536_000),  # one year of timestamps
        random.randint(100, 50_000),
    ))
    if len(batch) == 50_000:
        cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", batch)
        batch.clear()
conn.commit()
print(f"Inserted {ROWS:,} rows in {time.perf_counter() - start:.1f} s")


def timed(label, sql, params=(), repeat=20):
    plan = cur.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()
    t0 = time.perf_counter()
    for _ in range(repeat):
        rows = cur.execute(sql, params).fetchall()
    ms = (time.perf_counter() - t0) / repeat * 1000
    print(f"\n[{label}] {ms:8.2f} ms/query, {len(rows)} rows")
    for row in plan:
        print("   plan:", row[-1])


Q1 = "SELECT id, total_cents FROM orders WHERE customer_id = ?"
Q2 = ("SELECT id, created_at FROM orders WHERE customer_id = ? AND status = ? "
      "ORDER BY created_at DESC LIMIT 10")
Q3 = "SELECT count(*) FROM orders WHERE status = ?"

print("\n=== Step 1: no secondary indexes ===")
timed("Q1 by customer", Q1, (4242,), repeat=5)
timed("Q2 customer+status sorted", Q2, (4242, "paid"), repeat=5)

print("\n=== Step 2: single-column index on customer_id ===")
t0 = time.perf_counter()
cur.execute("CREATE INDEX idx_customer ON orders(customer_id)")
print(f"Index built in {time.perf_counter() - t0:.2f} s")
timed("Q1 by customer", Q1, (4242,))
timed("Q2 customer+status sorted", Q2, (4242, "paid"))

print("\n=== Step 3: composite index (customer_id, status, created_at) ===")
cur.execute("CREATE INDEX idx_cust_status_created ON orders(customer_id, status, created_at)")
timed("Q2 customer+status sorted", Q2, (4242, "paid"))

print("\n=== Step 4: wrong column order (status, created_at, customer_id) ===")
cur.execute("DROP INDEX idx_cust_status_created")
cur.execute("DROP INDEX idx_customer")
cur.execute("CREATE INDEX idx_wrong_order ON orders(status, created_at, customer_id)")
timed("Q1 by customer", Q1, (4242,), repeat=5)
timed("Q2 customer+status sorted", Q2, (4242, "paid"), repeat=5)

print("\n=== Step 5: low-selectivity column ===")
timed("Q3 count by status", Q3, ("paid",), repeat=5)

conn.close()
```

## Expected results

Times depend on your machine. Ratios and plans should match. Representative output from a laptop-class machine:

```text
Inserted 1,000,000 rows in 6.1 s

=== Step 1: no secondary indexes ===

[Q1 by customer]    77.90 ms/query, 16 rows
   plan: SCAN TABLE orders

[Q2 customer+status sorted]    90.58 ms/query, 2 rows
   plan: SCAN TABLE orders
   plan: USE TEMP B-TREE FOR ORDER BY

=== Step 2: single-column index on customer_id ===
Index built in 0.59 s

[Q1 by customer]     0.04 ms/query, 16 rows
   plan: SEARCH TABLE orders USING INDEX idx_customer (customer_id=?)

[Q2 customer+status sorted]     0.02 ms/query, 2 rows
   plan: SEARCH TABLE orders USING INDEX idx_customer (customer_id=?)
   plan: USE TEMP B-TREE FOR ORDER BY

=== Step 3: composite index (customer_id, status, created_at) ===

[Q2 customer+status sorted]     0.01 ms/query, 2 rows
   plan: SEARCH TABLE orders USING COVERING INDEX idx_cust_status_created (customer_id=? AND status=?)

=== Step 4: wrong column order (status, created_at, customer_id) ===

[Q1 by customer]   101.13 ms/query, 16 rows
   plan: SCAN TABLE orders

[Q2 customer+status sorted]    24.55 ms/query, 2 rows
   plan: SEARCH TABLE orders USING COVERING INDEX idx_wrong_order (status=?)

=== Step 5: low-selectivity column ===

[Q3 count by status]    17.61 ms/query, 1 rows
   plan: SEARCH TABLE orders USING COVERING INDEX idx_wrong_order (status=?)
```

How to read it:

- **Step 1** (no index): `SCAN TABLE orders` (newer SQLite prints `SCAN orders`). Each query reads all 1,000,000 rows: 50 to 200 ms. Q2 also needs `USE TEMP B-TREE FOR ORDER BY`, because it sorts the matching rows after it finds them.
- **Step 2** (`idx_customer`): `SEARCH ... USING INDEX idx_customer (customer_id=?)`. Q1 drops to well under 1 ms. That is a 1,000 to 10,000 times speed-up. The index has about 20 entries per customer, so SQLite reads about 20 index entries plus 20 table rows instead of 1,000,000 rows. Q2 still sorts in a temp B-tree, but only about 20 rows.
- **Step 3** (`customer_id, status, created_at`): `USING COVERING INDEX`. Every column Q2 needs (`id` is the rowid, plus `customer_id`, `status`, `created_at`) is in the index, so SQLite never reads the table. The rows are already ordered by `created_at` inside each `(customer_id, status)` group, so the temp B-tree disappears.
- **Step 4** (wrong order): Q1 is back to `SCAN`. `customer_id` is the third column, so the index is sorted by `status` first, and there is no way to jump to one customer. Q2 can seek only on `status=?`. That matches about 200,000 rows (20%), so it is 10 to 50 ms: much slower than step 3, but faster than a full scan.
- **Step 5**: `count(*) WHERE status = ?` uses the index but still touches about 200,000 entries. An index on a low-selectivity column narrows the work by only 5 times.
- Index build time: 1 to 3 s for 1,000,000 rows. Each extra index also slows every insert and update, and it uses disk. Each index here adds roughly 10 to 20 MB to `lab03.db`. SQLite does not shrink the file when you drop an index unless you run `VACUUM`.

## Break it

1. **Defeat the index with a function.** Add `timed("Q1 wrapped", "SELECT id FROM orders WHERE customer_id + 0 = ?", (4242,), repeat=5)` after step 2. The plan becomes a scan again: `SCAN TABLE orders USING COVERING INDEX idx_customer`. SQLite reads every index entry instead of seeking to one, because a sorted index on `customer_id` cannot seek on `customer_id + 0`. The same happens with `lower(email)` or `date(created_at)` unless you create an expression index.
2. **Leading wildcard.** Add a `TEXT` column and query `LIKE '%abc'`. A B-tree cannot seek on an unknown prefix.
3. **Insert cost.** Time inserting another 100,000 rows with zero, one and three indexes. Write throughput falls as you add indexes, because each insert updates every B-tree.
4. **Stale statistics.** Run `ANALYZE;` and then check whether any plan changes. SQLite's planner uses `sqlite_stat1` to choose between indexes when more than one could apply.

## Reflection

- A composite index `(a, b, c)` can serve which of these filters: `a`, `a,b`, `b`, `a,c`, `b,c`? Which can it also sort for?
- When is a full scan the right plan, even when an index exists?
- Your `orders` table receives 5,000 writes/s and serves 20 different query shapes. How do you decide which indexes to keep?
- How does this relate to the index you would need for the URL shortener's `code -> long_url` lookup from lab 01?

## Solution notes

- B-tree indexes are sorted by their columns from left to right. `(a, b, c)` can seek on `a`, on `a,b` and on `a,b,c`, and can range-scan on the last column it uses. For `a,c` it can seek on `a`, then filter `c` while it reads. It cannot seek on `b` or `b,c`. It can return rows in `ORDER BY b` order only after an equality filter on `a`.
- A covering index removes the second lookup into the table. On a disk-based store, that saves one random read per matching row, often the largest cost.
- Full scans win when the query matches a large fraction of rows, roughly more than 5 to 20%, depending on the engine. Sequential reads are cheap, and jumping between an index and the table for every row is not.
- Choose indexes from the read queries you actually serve. Weight each query by its frequency and latency target, then subtract the write and storage cost. Drop indexes that no query uses (most databases expose usage statistics).
- For the URL shortener, `code` is the primary key or has a unique index. Every redirect is a single-row seek. That is why one database node can serve tens of thousands of reads per second before you add a cache ([Caching](../lessons/08-caching.md)).
