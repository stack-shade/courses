---
title: "Window functions in practice"
slug: "02-window-functions"
number: 2
afterLesson: "04-subqueries-ctes-and-window-functions"
summary: "Compute rankings, running totals, gaps and sessions with window functions in SQLite."
estimatedMinutes: 30
status: "review"
---

## Goal

A window function computes a value for each row from a group of related rows, without collapsing them the way `GROUP BY` does. That one idea covers a lot of everyday reporting: league tables, "top 3 per category", running totals, change since yesterday, streaks and user sessions. In this lab you write each of these in SQLite against generated sales and click data. Then you hit the three mistakes people make most often:

- a running total that jumps on ties because of the default window frame;
- filtering on a window function in `WHERE`;
- forgetting `PARTITION BY`, so a "per group" ranking becomes global.

It follows [Subqueries, CTEs and window functions](../../lessons/04-subqueries-ctes-and-window-functions/index.md).

```mermaid
flowchart LR
    A["FROM and WHERE"] --> B["GROUP BY and HAVING"]
    B --> C["window functions"]
    C --> D["SELECT list"]
    D --> E["ORDER BY and LIMIT"]
```

Window functions run after grouping and before the final `ORDER BY`. That order explains two things in this lab: you can rank groups by `COUNT(*)` (step 1), and you cannot filter on a window result in `WHERE` (break 2).

## Setup

You need Python 3.10 or newer. Window functions need SQLite 3.25 or newer, which every supported Python release bundles. Check yours:

```bash
cd courses/databases/labs/02-window-functions
python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
python3 windows.py --help
```

The script builds two tables in memory with a fixed seed (`--seed 42`):

- `sales(id, rep, region, day, amount)`: 168 deals by 8 reps in 2 regions during March 2025. Amounts are whole dollars in steps of $50.
- `clicks(user_id, minute)`: click times for 3 users on one day, stored as minutes since midnight.

Each step prints its SQL first and then the result. The expected outputs below leave out the SQL echo.

## Steps

1. **Three ranking functions.** Rank reps inside each region by the number of deals in the first two weeks.

   ```bash
   python3 windows.py --step 1
   ```

   Expected output (real run):

   ```text
   region  rep    deals  row_num  rnk  dense
   ------  -----  -----  -------  ---  -----
   north   Ben       13        1    1      1
   north   Chen      11        2    2      2
   north   Dara      11        3    2      2
   north   Asha       7        4    4      3
   south   Gus       10        1    1      1
   south   Hana      10        2    1      1
   south   Eli        7        3    3      2
   south   Farah      5        4    4      3
   (8 rows)
   ```

   Chen and Dara tie on 11. `ROW_NUMBER` still gives them 2 and 3, and which one gets 2 is not defined unless you add a tie-breaker. `RANK` gives both 2 and skips 3, like a sports table. `DENSE_RANK` gives both 2 and continues with 3. The window is named once with `WINDOW w AS (...)` and reused three times.

2. **Top N per group.** Find the two largest deals in each region.

   ```bash
   python3 windows.py --step 2
   ```

   ```text
   region  rep    day         amount
   ------  -----  ----------  ------
   north   Ben    2025-03-02   1,950
   north   Asha   2025-03-16   1,950
   south   Hana   2025-03-02   2,000
   south   Farah  2025-03-18   2,000
   (4 rows)
   ```

   The inner query numbers deals inside each region. The outer query keeps `rn <= 2`. The window orders by `amount DESC, id`, so ties are broken the same way on every run.

3. **Running total, moving average and change.** Aggregate to one row per day first, then apply windows over days.

   ```bash
   python3 windows.py --step 3
   ```

   ```text
   day         revenue  running  avg_7d  vs_prev
   ----------  -------  -------  ------  -------
   2025-03-01    5,500    5,500   5,500  NULL
   2025-03-02    9,300   14,800   7,400    3,800
   2025-03-03    3,350   18,150   6,050   -5,950
   2025-03-04    4,600   22,750   5,688    1,250
   2025-03-05    4,600   27,350   5,470        0
   2025-03-06    5,800   33,150   5,525    1,200
   2025-03-07    6,500   39,650   5,664      700
   2025-03-08    3,750   43,400   5,414   -2,750
   2025-03-09    2,350   45,750   4,421   -1,400
   2025-03-10    7,250   53,000   4,979    4,900
   (10 rows)
   ```

   `ROWS 6 PRECEDING` means "this row and the 6 before it". For the first 6 days there are fewer rows, so `avg_7d` averages what exists: on 2 March it is (5,500 + 9,300) / 2 = 7,400. `LAG` reads the previous row and returns `NULL` for the first one. This assumes a row for every day. If a day had no sales, `ROWS 6 PRECEDING` would silently span 8 calendar days.

4. **Gaps and islands.** Find each rep's longest run of consecutive selling days.

   ```bash
   python3 windows.py --step 4
   ```

   ```text
   rep    first_day   last_day    days
   -----  ----------  ----------  ----
   Asha   2025-03-19  2025-03-23     5
   Chen   2025-03-05  2025-03-09     5
   Dara   2025-03-16  2025-03-20     5
   Ben    2025-03-20  2025-03-23     4
   Eli    2025-03-01  2025-03-04     4
   Farah  2025-03-15  2025-03-18     4
   Gus    2025-03-10  2025-03-13     4
   Hana   2025-03-10  2025-03-13     4
   (8 rows)
   ```

   The trick: within one rep, number the selling days 1, 2, 3, ... and subtract that number from the date. Consecutive days move together, so they share the same difference (the island key). A gap changes the difference. Then `GROUP BY` the key and keep the longest island per rep.

5. **Sessions.** Start a new session when a user is idle for more than 30 minutes.

   ```bash
   python3 windows.py --step 5
   python3 windows.py --clicks 3
   ```

   ```text
   user_id  session  clicks  started  ended  minutes
   -------  -------  ------  -------  -----  -------
         1        1      12    06:32  07:27       55
         2        1       8    06:57  07:18       21
         3        1       1    08:35  08:35        0
         3        2       2    09:24  09:27        3
         3        3       6    10:15  10:40       25
         3        4       1    12:31  12:31        0
         3        5       2    14:18  14:24        6
   (7 rows)
   ```

   `LAG` gives the gap to the previous click. A `CASE` turns gaps over 30 minutes (and the first click) into a 1. A running `SUM` of those 1s numbers the sessions. `--clicks 3` prints user 3's raw clicks with the gap column, so you can check the four breaks: 49, 48, 111 and 107 minutes.

## Break it

1. **Ties under the default frame.** Compute a running total ordered by `amount`, which has many ties.

   ```bash
   python3 windows.py --break frame
   ```

   ```text
   id   amount  range_default  rows_frame  rows_with_tiebreak
   ---  ------  -------------  ----------  ------------------
    86     100            300         100                 100
   126     100            300         200                 200
   162     100            300         300                 300
     5     150            450         450                 450
     4     200           1050         650                 650
    16     200           1050         850                 850
   106     200           1050        1050                1050
    23     250           2550        1300                1300
   (8 rows)
   ```

   With `ORDER BY` and no frame clause, the SQL standard default is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`. `RANGE` includes all peers, meaning rows with the same `amount`. So the three $100 deals all show 300, and the jump to 2,550 at $250 includes every $250 deal. `ROWS` counts physical rows instead. Even then, the order among peers is not guaranteed, which is why the last column adds `id` as a tie-breaker.

2. **Filter on a window result in `WHERE`.**

   ```bash
   python3 windows.py --break where
   ```

   ```text
   sqlite3.OperationalError: misuse of aliased window function rn
   ```

   `WHERE` runs before window functions exist. The error text depends on the SQLite version and differs between databases, but every engine rejects this query. Step 2 shows the fix: compute the window in a subquery or CTE and filter outside it.

3. **No `PARTITION BY`.**

   ```bash
   python3 windows.py --break no-partition
   ```

   ```text
   region  rep    deals  rnk_global  rnk_region
   ------  -----  -----  ----------  ----------
   south   Hana      28           1           1
   north   Dara      26           2           1
   north   Ben       24           3           2
   south   Farah     20           4           2
   north   Chen      19           5           3
   south   Gus       18           6           3
   south   Eli       17           7           4
   north   Asha      16           8           4
   (8 rows)
   ```

   Without `PARTITION BY`, the whole result is one window, so Dara is "number 2" even though she leads her region. Nothing errors. You only catch this by checking that each group has a rank 1.

## Questions

1. In step 1, add `rep` to the window's `ORDER BY`. Which column changes and which do not?
2. Change step 2 to "top 2 deals per region, including ties for second place". Which ranking function do you need?
3. Step 3 assumes a row for every day. How would you make the 7-day average correct when some days have no sales?
4. In step 4, why does the island trick need `DISTINCT rep, day` first?
5. Change the session timeout in step 5 to 60 minutes. How many sessions does user 3 have now?

## Solution notes

1. All three columns become 1, 2, 3, 4. `row_num` is now stable (Chen 2, Dara 3 on every run). `RANK` and `DENSE_RANK` also lose their ties, because rows are peers only when every expression in the window's `ORDER BY` is equal. Add a tie-breaker to `ROW_NUMBER` windows, but not to `RANK` windows whose whole point is to show ties.
2. `RANK()` with `WHERE rnk <= 2`, or `DENSE_RANK()` if you want "the two highest amounts, with everyone who has them". `ROW_NUMBER` always returns exactly two rows per region.
3. Generate a calendar of all days (a recursive CTE from 1 to 31 March), `LEFT JOIN` the daily totals with `COALESCE(revenue, 0)`, then apply the window. Some databases also support `RANGE BETWEEN INTERVAL '6 days' PRECEDING AND CURRENT ROW` on dates. SQLite supports numeric `RANGE` offsets only from version 3.28, so check the docs for your version.
4. A rep can close two deals on one day. Without `DISTINCT`, that day gets two row numbers, the difference changes in the middle of a streak, and the island splits.
5. Three. The 49 and 48 minute gaps no longer start a session, so 08:35 to 10:40 becomes one session. The 111 and 107 minute gaps still split.
