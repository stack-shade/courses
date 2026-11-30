---
title: "Keyset versus offset pagination"
slug: "04-keyset-pagination"
number: 4
afterLesson: "14-query-optimization-patterns"
summary: "Measure how offset pagination slows down with depth and how keyset pagination stays flat."
estimatedMinutes: 30
status: "review"
---

## Goal

`LIMIT 20 OFFSET 400000` looks cheap: it returns 20 rows. But the database cannot jump to row 400,000. It reads 400,020 rows in order and throws the first 400,000 away. Keyset pagination (also called cursor or seek pagination) remembers where the last page ended and asks for "the next 20 after this key", which an index can answer directly.

In this lab you measure both on a 500,000-row feed in SQLite. Then you break keyset pagination with a non-unique cursor, break offset pagination with new data arriving between pages, and remove the index that keyset depends on.

It follows [Query optimization patterns](../../lessons/14-query-optimization-patterns/index.md).

```mermaid
flowchart LR
    subgraph OFF["OFFSET 40"]
        A1["read 1-20, discard"] --> A2["read 21-40, discard"] --> A3["read 41-60, return"]
    end
    subgraph KEY["keyset after row 40"]
        B1["seek to key of row 40"] --> B2["read 41-60, return"]
    end
```

OFFSET work grows with the page number. Keyset work stays the same, because the seek costs one index descent no matter how deep the page is.

## Setup

You need Python 3.10 or newer.

```bash
cd courses/databases/labs/04-keyset-pagination
python3 paginate.py --help
python3 paginate.py --plans
```

The table is `posts(id, created_at, author_id, title)` with an index on `(created_at, id)`. `created_at` is a Unix timestamp in seconds, and on average 3 posts share each second, so `created_at` alone is not unique. The feed is ordered newest first: `ORDER BY created_at DESC, id DESC`.

The two queries are:

```sql
-- offset
SELECT id, created_at, title FROM posts
ORDER BY created_at DESC, id DESC
LIMIT 20 OFFSET :offset;

-- keyset: :c_at and :c_id come from the last row of the previous page
SELECT id, created_at, title FROM posts
WHERE (created_at, id) < (:c_at, :c_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

The `(a, b) < (x, y)` form is a row-value comparison. It means `a < x OR (a = x AND b < y)`. SQLite supports it from version 3.15, and so do PostgreSQL and MySQL.

The script reports two measures per page. **ms** is the median of 5 runs, and it varies by machine. **steps** counts SQLite virtual-machine instructions using the `sqlite3` progress handler, in units of 100. It does not depend on machine speed, so it is the cleaner measure of work.

`--plans` prints the plans:

```text
OFFSET  SCAN TABLE posts USING INDEX idx_posts_feed
KEYSET  SEARCH TABLE posts USING INDEX idx_posts_feed (created_at<?)
```

`SCAN ... USING INDEX` reads the index from the newest end. `SEARCH` seeks into it. SQLite 3.26 shows only `created_at` in the seek condition and checks `id` on the rows it reads. Newer versions may print this differently.

## Steps

1. **Compare the two methods at increasing depth.**

   ```bash
   python3 paginate.py
   ```

   Expected output (real run, times vary):

   ```text
   Built posts table: 500,000 rows in 2.0 s, page size 20

     page   offset  offset ms  offset steps  keyset ms  keyset steps
   ------  -------  ---------  ------------  ---------  ------------
        1        0      0.031           200      0.033           300
       10      180      0.037           800      0.031           300
      100    1,980      0.100         6,100      0.031           200
    1,000   19,980      0.723        60,100      0.032           300
    5,000   99,980      2.244       300,200      0.020           300
   10,000  199,980      4.336       600,200      0.019           200
   20,000  399,980      8.735     1,200,200      0.018           300
   25,000  499,980     11.184     1,500,100      0.018           200

   Every page was checked: offset and keyset returned the same 20 rows.
   ```

   Read the steps column. OFFSET costs about 3 VM steps per skipped row: 60,100 at offset 19,980, and 1,500,100 at offset 499,980. That is linear growth. Keyset stays at 200 to 300 steps on every page. The last page is about 600× cheaper with keyset.

2. **Work out what a user would feel.** Take the 11 ms for the last page and multiply. A crawler reading all 25,000 pages with OFFSET does about 25,000 × 5.6 ms (the average page) ≈ 140 seconds of database work. With keyset it is about 25,000 × 0.03 ms ≈ 0.75 seconds. In memory the gap is CPU only. On a table that does not fit in cache, every skipped row can also cost a disk read.

3. **Check that the answers match.** The script asserts that every keyset page equals the OFFSET page at the same position, so the speed-up does not change results on a table that is not changing. Break 2 shows what happens when it is changing.

## Break it

1. **A cursor that is not unique.** Use `WHERE created_at < :c_at` and drop `id` from the cursor.

   ```bash
   python3 paginate.py --break ties
   ```

   ```text
   == Break: cursor on created_at alone (not unique)
   20,000 posts share 2,000 distinct timestamps (about 10 per second).

             cursor  rows seen  unique  missing
   ----------------  ---------  ------  -------
         created_at     16,008  16,008    3,992
   (created_at, id)     20,000  20,000        0
   ```

   A reader walks the whole feed. When a page ends in the middle of a second, the next page asks for "strictly older than this second" and skips the rest of that second's posts. Here 20% of posts are never shown, and no error appears. Using `<=` instead would repeat rows. The cursor must be unique, so add the primary key as a tie-breaker in both `ORDER BY` and `WHERE`.

2. **New rows arrive while someone pages.** Between page requests, 2 to 6 new posts are inserted at the top of the feed.

   ```bash
   python3 paginate.py --break moving-data
   ```

   ```text
   == Break: new posts arrive while a reader pages through the feed
   A reader fetches 10 pages of 20; 2-6 new posts arrive before each next page.

   method  rows shown  unique  duplicates
   ------  ----------  ------  ----------
   OFFSET         200     173          27
   keyset         200     200           0
   ```

   Each new post pushes every older post one position down. OFFSET counts positions, so the reader sees the bottom of the last page again at the top of the next. Deletes cause the opposite: rows are skipped. Keyset counts from a key, so inserts above the cursor do not affect it.

3. **Keyset without its index.**

   ```bash
   python3 paginate.py --break no-index
   ```

   ```text
   == Break: keyset pagination without an index on (created_at, id)
   OFFSET  SCAN TABLE posts | USE TEMP B-TREE FOR ORDER BY
   KEYSET  SCAN TABLE posts | USE TEMP B-TREE FOR ORDER BY

     page   offset  offset ms  offset steps  keyset ms  keyset steps
   ------  -------  ---------  ------------  ---------  ------------
        1        0      9.064     1,400,900     11.388     2,200,900
      100    1,980     15.920     1,442,700     11.447     2,189,100
   10,000  199,980    272.983     2,000,200      6.197     1,000,300
   ```

   This run uses 200,000 rows. Without the index, both queries scan the whole table and sort it on every page, so even page 1 costs millions of steps. Keyset only cuts the number of rows that reach the sort. Keyset pagination is fast because of the index that matches its `ORDER BY`, not because of the `WHERE` clause on its own.

## Questions

1. Why does OFFSET cost about 3 VM steps per skipped row and not 1?
2. Your API returns a cursor to the client. What should it contain, and why should you encode it instead of exposing raw column values?
3. How do you show "page 37 of 2,500" with keyset pagination? Should you?
4. The feed is now ordered by `score DESC` where scores change all the time. Does keyset pagination still guarantee no duplicates? What would you do?
5. Change the cursor in break 1 to `created_at <= :c_at`. Predict the result before you try it. If you do try it, add a guard to `walk` that stops after 2,000 pages.

## Solution notes

1. For every skipped row the VM still advances the index cursor, checks the loop condition and decrements the offset counter. Each is at least one instruction. The exact count is an implementation detail; the linear growth is what matters.
2. The last row's sort key and tie-breaker, here `(created_at, id)`, and the direction. Encode it (for example base64 of a small JSON object, optionally signed) so clients treat it as opaque. Then you can change the sort columns later without breaking clients, and clients cannot craft cursors that cause expensive queries.
3. Page numbers need a count, and `COUNT(*)` over a large filtered set is itself a full scan. Many feeds show "next" and "previous" only, or an approximate count. If you must jump to page 37, OFFSET is acceptable for shallow pages; cap the maximum offset.
4. No. If a row's score changes from below the cursor to above it, the reader misses it, and the reverse shows it twice. Options: paginate over a snapshot (store the ranked id list for the session), or accept the anomaly for a feed where it does not matter.
5. `<=` includes the cursor row itself and every other row with the same timestamp, so each page starts with rows already shown: duplicates instead of gaps. Worse, the walk never ends. On the last page, the cursor is the oldest timestamp, and `created_at <= oldest` always matches those same rows again. The same infinite loop happens anywhere 20 or more rows share one timestamp.
