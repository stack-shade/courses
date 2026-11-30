---
title: "Indexes and query plans"
slug: "03-indexes-and-query-plans"
number: 3
afterLesson: "13-query-planning-and-explain"
summary: "Time queries on a large SQLite table, read EXPLAIN QUERY PLAN and watch each index change the plan."
estimatedMinutes: 30
status: "review"
---

## Goal

You cannot tune a query by guessing. You read the plan, change one thing and read the plan again. In this lab you build a 300,000-row `orders` table in SQLite, run three queries and add indexes one at a time. After each index you see two things side by side: the plan from `EXPLAIN QUERY PLAN` and the median time. You will learn to:

- tell a full scan (`SCAN`) from an index lookup (`SEARCH`);
- design a composite index for "equality first, then range";
- recognise a covering index, which answers a query without touching the table;
- spot four ways an index fails to help: a function on the column, a missing leading column, a value that matches most rows, and the write cost.

It follows [Query planning and EXPLAIN](../../lessons/13-query-planning-and-explain/index.md).

```mermaid
flowchart LR
    Q["SQL text"] --> P["planner"]
    S["statistics from ANALYZE"] --> P
    I["available indexes"] --> P
    P --> E["chosen plan"]
    E --> R["rows"]
```

The planner picks a plan from the indexes that exist and what it knows about the data. You change its choice by changing the indexes, the statistics or the query text. This lab does all three.

## Setup

You need Python 3.10 or newer and nothing else.

```bash
cd courses/databases/labs/03-indexes-and-query-plans
python3 plans.py --help
```

The table has this shape. All data is generated with `--seed 42`.

| Column | Values |
| --- | --- |
| `id` | 1 to 300,000, the `INTEGER PRIMARY KEY` (SQLite's rowid) |
| `customer_id` | 1 to 20,000, uniform, so about 15 orders per customer |
| `status` | `delivered` 80%, `shipped` 12%, `cancelled` 5%, `pending` 3% |
| `created_at` | ISO text timestamps across 2024 and 2025 |
| `amount` | 100 to 50,000 cents |

The database lives in memory, so the times measure CPU work, not disk reads. On disk, a full scan of a table that does not fit in cache costs far more. Your times will differ from the ones below. The ratios between them are what matter.

The plan text depends on your SQLite version. Versions from 3.36 print `SCAN orders` where 3.26 (used for the output below) prints `SCAN TABLE orders`. The meaning is the same.

## Steps

1. **Start with no secondary indexes.**

   ```bash
   python3 plans.py --stage 0
   ```

   Expected output (real run):

   ```text
   Built orders table: 300,000 rows in 1.4 s (SQLite 3.26.0)

   == Stage 0: no indexes
     Q1 one customer       11.34 ms   SCAN TABLE orders
     Q2 recent pending     16.46 ms   SCAN TABLE orders | USE TEMP B-TREE FOR ORDER BY
     Q3 customer total     11.86 ms   SCAN TABLE orders
   ```

   Every query reads all 300,000 rows. Q2 also sorts its result in a temporary B-tree, because nothing stores the rows in `created_at` order.

2. **Add an index on `customer_id`.**

   ```bash
   python3 plans.py --stage 1
   ```

   ```text
   == Stage 1: + idx_customer (built in 107 ms)
     Q1 one customer        0.02 ms   SEARCH TABLE orders USING INDEX idx_customer (customer_id=?)
     Q2 recent pending     17.77 ms   SCAN TABLE orders | USE TEMP B-TREE FOR ORDER BY
     Q3 customer total      0.01 ms   SEARCH TABLE orders USING INDEX idx_customer (customer_id=?)
   ```

   Q1 and Q3 drop from about 11 ms to about 0.02 ms, roughly 500× faster. `SEARCH ... (customer_id=?)` means SQLite walks the index to the 15 or so matching entries and then fetches each row from the table by rowid. Q2 does not filter on `customer_id`, so its plan does not change.

3. **Add a composite index for Q2: equality column first, range column second.**

   ```bash
   python3 plans.py --stage 2
   ```

   ```text
   == Stage 2: + idx_status_created (built in 219 ms)
     Q2 recent pending      2.99 ms   SEARCH TABLE orders USING INDEX idx_status_created (status=? AND created_at>?)
   ```

   Inside the index, entries are sorted by `status` and then by `created_at`. All `pending` rows sit together, already in time order. SQLite jumps to `('pending', '2025-06-01')` and reads forward. The `USE TEMP B-TREE FOR ORDER BY` line is gone: the index order is the output order, so there is no sort. The remaining 3 ms is spent fetching the 2,609 matching rows from the table by rowid.

4. **Add a covering index for Q3.**

   ```bash
   python3 plans.py
   ```

   ```text
   == Stage 3: + idx_customer_amount (built in 138 ms)
     Q1 one customer        0.02 ms   SEARCH TABLE orders USING INDEX idx_customer_amount (customer_id=?)
     Q2 recent pending      2.90 ms   SEARCH TABLE orders USING INDEX idx_status_created (status=? AND created_at>?)
     Q3 customer total      0.00 ms   SEARCH TABLE orders USING COVERING INDEX idx_customer_amount (customer_id=?)

   Median time in ms (5 runs each):
   stage                  Q1 one customer  Q2 recent pending  Q3 customer total
   ---------------------  ---------------  -----------------  -----------------
   no indexes                       11.34              16.46              11.86
   + idx_customer                    0.02              17.77               0.01
   + idx_status_created              0.02               2.99               0.01
   + idx_customer_amount             0.02               2.90               0.00
   ```

   `COVERING INDEX` means every column Q3 needs (`customer_id` and `amount`) is in the index, so SQLite never reads the table. Notice that Q1 switched to the new index too. `idx_customer` is now redundant, because `(customer_id, amount)` serves every query that `(customer_id)` serves. In a real schema you would drop it.

## Break it

1. **Wrap the column in a function.** An index on `created_at` is sorted by `created_at`, not by `substr(created_at, 1, 7)`.

   ```bash
   python3 plans.py --break function
   ```

   ```text
   query                             ms     plan
   --------------------------------  -----  ---------------------------------------------------------------------------
   substr(created_at,1,7)='2025-03'  17.98  SCAN TABLE orders USING COVERING INDEX idx_created
   created_at range                   0.33  SEARCH TABLE orders USING COVERING INDEX idx_created (created_at>? AND created_at<?)

   Both return the same count: 12,819 and 12,819
   ```

   Both queries use the index, but the first one `SCAN`s all of it: SQLite reads every entry and computes `substr` on each, because the index is smaller than the table. The range version `SEARCH`es and reads only March. Same answer, about 50× faster. The rule: keep the indexed column bare on one side of the comparison, or build an expression index on exactly the expression you query.

2. **Skip the leading column.** Query `idx_status_created` by `created_at` alone.

   ```bash
   python3 plans.py --break leading-column
   ```

   ```text
   == Break: filter on the second column of a composite index
   query                             ms     plan
   --------------------------------  -----  -----------------------------------------------------------------
   created_at only (before ANALYZE)  12.45  SCAN TABLE orders USING COVERING INDEX idx_status_created
   status + created_at                0.00  SEARCH TABLE orders USING COVERING INDEX idx_status_created (status=? AND created_at>?)

   == After ANALYZE (the planner now knows status has only 4 values)
   query                            ms    plan
   -------------------------------  ----  ------------------------------------------------------------------------
   created_at only (after ANALYZE)  0.07  SEARCH TABLE orders USING COVERING INDEX idx_status_created (ANY(status) AND created_at>?)
   ```

   Without `status`, the `created_at` values are scattered across four sorted runs, so the plan scans the whole index. After `ANALYZE`, SQLite knows `status` has only 4 distinct values and uses a **skip-scan** (`ANY(status)`): it does four small range searches, one per status. Skip-scan is an SQLite (and some other engines') optimisation. It only pays off when the leading column has very few values. Do not design indexes that rely on it.

3. **Index a value that matches most rows.**

   ```bash
   python3 plans.py --break selectivity
   ```

   ```text
   query                         ms     plan
   ----------------------------  -----  -----------------------------------------------------
   status='pending' via index     3.07  SEARCH TABLE orders USING INDEX idx_status (status=?)
   status='pending' full scan    14.47  SCAN TABLE orders
   status='delivered' via index  28.73  SEARCH TABLE orders USING INDEX idx_status (status=?)
   status='delivered' full scan  20.52  SCAN TABLE orders
   ```

   `INDEXED BY` and `NOT INDEXED` are SQLite hints that force a choice. For `pending` (3% of rows) the index wins by about 5×. For `delivered` (80% of rows) the index loses. Each index entry costs a separate lookup into the table, and doing that 240,000 times is slower than reading the table once in order. On disk, with random reads, the gap is much larger. This is why planners use statistics, and why an index on a low-selectivity column rarely helps.

4. **Pay for every index on writes.**

   ```bash
   python3 plans.py --break writes
   ```

   ```text
   == Break: the write cost of each extra index (100,000 inserts per run)
   secondary indexes  insert ms  vs none
   -----------------  ---------  -------
   0                         75     1.0x
   1                        145     1.9x
   3                        347     4.6x
   5                        540     7.2x
   ```

   Each insert updates the table and every index. Five secondary indexes make the same 100,000 inserts about 7× slower here. Indexes on random values (like `customer_id` or `amount`) cost more than indexes on increasing values, because each insert lands on a different page.

## Questions

1. In step 3, why is `(status, created_at)` better than `(created_at, status)` for Q2?
2. Q1 needs `id, created_at, amount`. What index would make Q1 covering? Is it worth it for a query that already takes 0.02 ms?
3. In break 1, why did SQLite still use the index for the `substr` query instead of scanning the table?
4. Run `python3 plans.py --rows 30000 --quiet` and `python3 plans.py --rows 300000 --quiet`. How do full-scan times and index times scale with table size?
5. After step 4, which index would you drop, and which query plan would you check before dropping it?

## Solution notes

1. With `status` first, all matching rows form one contiguous range in the index: `pending` from 1 June onwards. With `created_at` first, rows after 1 June form a range, but `pending` rows are spread through it, so SQLite reads every recent row (87,336 rows, 29% of the table) and throws away 97% of them.
2. `(customer_id, created_at, amount)`. The rowid `id` is stored in every SQLite index entry anyway. It removes about 15 table lookups per call. Worth it only if Q1 runs thousands of times a second and the table lookups show up as disk reads. Otherwise it is one more index to maintain on every write.
3. The index holds `created_at` plus the rowid, which is all the `COUNT(*)` query needs, and it is much smaller than the table. Scanning a smaller structure is cheaper. That is still a full scan; it only reads fewer bytes.
4. Full-scan times grow roughly linearly with rows: about 0.9 ms at 30,000 rows and 11 ms at 300,000. Index lookup times barely move, because B-tree depth grows with the logarithm of the row count, and the number of matching rows per customer stays near 15 only if you also scale customers. With 30,000 rows there are about 1.5 orders per customer.
5. Drop `idx_customer`, because `idx_customer_amount` has the same leading column. Before dropping it, check Q1 and any other query that filters on `customer_id` alone (they should already show `idx_customer_amount`). Also check foreign key lookups that may use it.
