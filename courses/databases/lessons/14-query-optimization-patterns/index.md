---
title: "Query optimization patterns"
slug: "14-query-optimization-patterns"
number: 14
module: "performance"
summary: "Fix N+1 queries with batching and joins, paginate with keysets instead of offsets, keep predicates sargable, and rewrite the other query shapes that waste work."
objectives:
  - "Spot and fix N+1 query patterns with joins or batched lookups"
  - "Paginate with keysets instead of offsets, and handle ties and direction"
  - "Rewrite predicates so indexes apply"
prerequisites: ["12-index-design", "13-query-planning-and-explain"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Use The Index, Luke: We need tool support for keyset pagination (no-offset)"
    url: "https://use-the-index-luke.com/no-offset"
  - title: "Use The Index, Luke (Markus Winand)"
    url: "https://use-the-index-luke.com/"
  - title: "PostgreSQL documentation: LIMIT and OFFSET"
    url: "https://www.postgresql.org/docs/current/queries-limit.html"
  - title: "PostgreSQL documentation: Row and Array Comparisons"
    url: "https://www.postgresql.org/docs/current/functions-comparisons.html"
  - title: "PostgreSQL documentation: Indexes"
    url: "https://www.postgresql.org/docs/current/indexes.html"
  - title: "SQLite: Row Values"
    url: "https://www.sqlite.org/rowvalue.html"
---

## Why this matters

An admin dashboard lists orders, 50 per page, with each order's customer name. It is fast in development, where the database has 300 orders and runs on the same laptop. In production it has three problems at once:

- **Each page runs 51 queries**: one for the orders, then one per order for its customer. With 0.5 ms of network round trip per query (an illustrative same-data-centre figure), that is over 25 ms of pure waiting before any query does real work.
- **Deep pages get slower and slower.** Page 1 takes 2 ms. Page 4,000 takes 400 ms (illustrative timings), because `OFFSET 199950` makes the database read and throw away 199,950 rows first.
- **The search box is slow.** It filters with `WHERE date(created_at) = $1`, which cannot use the index on `created_at`, so every search scans the table.

None of these is fixed by a bigger server or a new index type. Each is a **query shape** problem: the application asks for data in a way that forces wasted work. This lesson covers the three most common shapes, plus a handful of smaller rewrites. Examples use PostgreSQL, with notes on SQLite and MySQL.

## Mental model

Every query pays two bills: a fixed cost per **round trip** (network, parsing, planning, scheduling) and a variable cost per **row touched**. Optimization patterns cut one bill or the other.

```mermaid
flowchart LR
    Q["Slow page"] --> RT{"Many round trips?"}
    RT -->|yes| B["Batch: JOIN or WHERE id = ANY"]
    Q --> RW{"Rows read much more than rows returned?"}
    RW -->|"skipped by OFFSET"| K["Keyset pagination"]
    RW -->|"index not usable"| S["Sargable rewrite"]
    RW -->|"wide or unused columns"| C["Select fewer columns"]
```

Notice that both questions compare what the application needs with what the database does. 51 queries to show 50 rows, or 200,000 rows read to return 50, are both signs that the shape is wrong. `EXPLAIN ANALYZE` from lesson 13 tells you rows read per query. Your application's query log or tracing tells you queries per request.

## N+1 queries

### The pattern

An **N+1 query** pattern runs one query to load a list of N items, then one more query per item to load related data. It usually comes from code like this, often hidden inside an ORM's lazy loading (lesson 15):

```python
# pseudocode: the N+1 shape
orders = db.query("SELECT id, customer_id, total_cents FROM orders ORDER BY id DESC LIMIT 50")
for order in orders:
    order.customer = db.query("SELECT name FROM customers WHERE id = $1", order.customer_id)
```

Each extra query is fast on its own, perhaps 0.1 ms of database work. The cost is the round trips. Every query pays network latency both ways, plus driver, protocol and planning overhead, plus the time the application thread spends waiting.

```anim
{
  "type": "sequence",
  "title": "N+1 round trips for one page",
  "participants": ["App", "Database"],
  "messages": [
    { "from": "App", "to": "Database", "label": "SELECT 50 orders", "caption": "Query 1 loads the list of 50 orders." },
    { "from": "Database", "to": "App", "label": "50 rows", "caption": "The list comes back after one round trip." },
    { "from": "App", "to": "Database", "label": "SELECT customer 812", "caption": "Query 2 loads the first order's customer." },
    { "from": "Database", "to": "App", "label": "1 row", "caption": "Another full round trip for one row." },
    { "from": "App", "to": "Database", "label": "SELECT customer 77", "caption": "Query 3 does the same for the second order." },
    { "from": "Database", "to": "App", "label": "1 row", "caption": "This repeats 50 times: 51 round trips in total." },
    { "from": "App", "to": "Database", "label": "customers WHERE id = ANY", "caption": "The fix: one query for all 50 customer ids." },
    { "from": "Database", "to": "App", "label": "50 rows", "caption": "Two round trips instead of 51." }
  ]
}
```

Notice that each round trip carries one row. The database is idle most of the time, waiting for the next tiny question.

### The fixes

There are two standard fixes, and both turn N+1 queries into 1 or 2.

**Join** when you want the related data in the same rows:

```sql
SELECT o.id, o.total_cents, c.name
FROM orders o
JOIN customers c ON c.id = o.customer_id
ORDER BY o.id DESC
LIMIT 50;
```

**Batch** when the related data is one-to-many or you want separate result sets. Load the list, collect the ids, then fetch all related rows in one query:

```sql
-- PostgreSQL: pass an array as one parameter
SELECT id, name FROM customers WHERE id = ANY($1);   -- $1 = '{812,77,...}'
```

In SQLite and MySQL, use `WHERE id IN (?, ?, ?, ...)` with one placeholder per id. Keep batches to a few hundred or a few thousand ids, because very long lists are slow to parse and plan, and SQLite limits the number of parameters per statement.

The batch approach is often better than a join for one-to-many data. Joining 50 orders to their 4 items each repeats every order's columns 4 times in the result. Two queries, orders then items, send each row once.

| Approach | Round trips for 50 orders | Rows sent | Best for |
|---|---|---|---|
| N+1 | 51 | 100 | Never, past a handful of rows |
| Join | 1 | 50 (or 200 for items, with repeats) | One-to-one or many-to-one data |
| Batch with `ANY` / `IN` | 2 | 100 | One-to-many data, or separate loaders |

### Finding N+1 in practice

N+1 shows up as many identical queries with different parameters inside one request. Tools that find it include ORM query logging, tracing that shows spans per query, and PostgreSQL's `pg_stat_statements` extension, which reports how many times each normalised query ran. A query with a call count far above the request count is a likely suspect.

## Keyset pagination instead of OFFSET

### Why OFFSET gets slower with depth

`LIMIT 20 OFFSET 199980` means "produce rows in order, skip the first 199,980, return the next 20". The database cannot jump to row 199,981. It must produce and discard every skipped row, even with a perfect index. The PostgreSQL documentation states this directly: rows skipped by `OFFSET` still have to be computed inside the server.

So the cost of page *p* with page size *s* grows with *p × s*. On a large table, deep pages become as expensive as a scan.

There is also a correctness problem. If a new row is inserted at the top while a user reads page 1, every row shifts down by one. Page 2 then starts with the last row of page 1, which the user sees twice. A delete makes a row get skipped.

### Seek to a key instead

**Keyset pagination** (also called seek or cursor pagination) remembers the last row of the current page and asks for rows *after* it:

```sql
-- first page
SELECT id, created_at, total_cents
FROM orders
ORDER BY created_at DESC, id DESC
LIMIT 20;

-- next page: pass the last row's (created_at, id) from the previous page
SELECT id, created_at, total_cents
FROM orders
WHERE (created_at, id) < ($1, $2)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

With an index on `(created_at, id)`, the database descends straight to the cursor position and reads 20 entries. Every page costs the same, whether it is page 2 or page 20,000.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant D as Database
    C->>A: GET /orders
    A->>D: ORDER BY created_at DESC, id DESC LIMIT 20
    D-->>A: 20 rows
    A-->>C: rows and cursor of last row
    C->>A: GET /orders?cursor=abc
    A->>D: WHERE (created_at, id) < cursor values
    D-->>A: next 20 rows
```

Notice that the server keeps no state between pages. The cursor carries everything needed to resume, so any server can answer the next request.

Three details make keyset pagination correct:

1. **The sort key must be unique.** `created_at` alone has ties: two orders in the same microsecond. Add the primary key as a tie-breaker, and compare both columns.
2. **Use a row-value comparison.** `(created_at, id) < ($1, $2)` means "earlier `created_at`, or the same `created_at` and a smaller `id`". PostgreSQL and SQLite (3.15 and later) support this syntax and can use the index for it. MySQL accepts it too; check with `EXPLAIN` that it uses the index range.
3. **The index must match the sort.** `ORDER BY created_at DESC, id DESC` is served by an index on `(created_at, id)` read backwards. Mixed directions, such as `created_at DESC, id ASC`, need an index declared with those directions.

```anim
{
  "type": "bars",
  "title": "Rows the database reads per page of 20",
  "unit": "rows read",
  "frames": [
    { "bars": [{ "label": "OFFSET p1", "value": 20 }, { "label": "Keyset p1", "value": 20 }], "caption": "Page 1: both read 20 rows." },
    { "bars": [{ "label": "OFFSET p100", "value": 2000 }, { "label": "Keyset p100", "value": 20 }], "caption": "Page 100: OFFSET reads 2,000 rows to return 20." },
    { "bars": [{ "label": "OFFSET p1000", "value": 20000 }, { "label": "Keyset p1000", "value": 20 }], "caption": "Page 1,000: OFFSET reads 20,000 rows; keyset still reads 20." },
    { "bars": [{ "label": "OFFSET p10000", "value": 200000 }, { "label": "Keyset p10000", "value": 20 }], "highlight": ["OFFSET p10000"], "caption": "Page 10,000: OFFSET reads 200,000 rows. Keyset cost stays flat." }
  ]
}
```

Notice that the OFFSET bar grows in a straight line with the page number, while the keyset bar does not move. The cost of OFFSET is proportional to how deep you are.

### What you give up

Keyset pagination cannot jump to "page 537". It only goes next and previous (for previous, flip the comparison and the sort, then reverse the 20 rows in the application). That suits feeds, infinite scroll, APIs and batch jobs that walk a whole table. For a UI that really needs numbered pages, a common compromise is to cap the depth (for example, 100 pages) and offer filters to narrow the result instead.

Keyset is also the right way for background jobs to walk a big table: `WHERE id > $last_id ORDER BY id LIMIT 1000` processes the table in constant-cost chunks.

```mermaid
flowchart TD
    N{"Need to jump to page N?"} -->|yes| D{"Depth capped and small?"}
    D -->|yes| O["OFFSET is acceptable"]
    D -->|no| F["Add filters, cap depth"]
    N -->|no| K["Keyset: unique sort key, row-value WHERE, matching index"]
```

Notice that OFFSET survives only when depth is small. Everything else ends at keyset.

## Sargable predicates

A predicate is **sargable** when the database can turn it into a search on an index: a range on the bare indexed column. Lesson 11 introduced the idea. Most non-sargable predicates come from doing work on the column instead of on the constant.

| Non-sargable | Sargable rewrite | Why it works |
|---|---|---|
| `WHERE date(created_at) = '2026-06-01'` | `WHERE created_at >= '2026-06-01' AND created_at < '2026-06-02'` | A half-open range on the bare column |
| `WHERE created_at + interval '7 days' > now()` | `WHERE created_at > now() - interval '7 days'` | Move the arithmetic to the constant side |
| `WHERE extract(year FROM created_at) = 2026` | `WHERE created_at >= '2026-01-01' AND created_at < '2027-01-01'` | Same range idea |
| `WHERE lower(email) = $1` | Expression index on `lower(email)`, or a normalised column | The index must store what you compare |
| `WHERE coalesce(region, 'none') = 'eu'` | `WHERE region = 'eu'` | The `coalesce` changes nothing for non-NULL matches |
| `WHERE name LIKE '%son'` | A trigram or full-text index (lesson 29) | B-trees cannot search suffixes |

Two more traps are worth knowing:

- **Type mismatches.** In MySQL, comparing a string column with a number (`WHERE phone = 5551234` on a `VARCHAR` column) converts each stored value to a number, which cannot use the index on `phone`. Pass the value with the column's type. PostgreSQL rejects many such comparisons with an error rather than silently scanning.
- **`OR` across different columns.** `WHERE customer_id = $1 OR referrer_id = $1` cannot use one B-tree range. PostgreSQL can combine two indexes with a `BitmapOr`. In other engines, or when the plan is poor, rewrite as two queries joined with `UNION`.

> [!TIP]
> Use half-open ranges (`>=` start and `<` end) for dates and times. `BETWEEN '2026-06-01' AND '2026-06-01 23:59:59'` misses rows in the last fraction of a second, and it is easy to get wrong across time zones.

## Other rewrites worth knowing

- **Select only the columns you need.** `SELECT *` can turn an index-only scan into an index scan with heap reads, and it sends wide columns, such as JSON blobs, over the network for nothing.
- **Use `EXISTS` for "is there any".** `SELECT count(*) ... > 0` counts every match. `EXISTS (SELECT 1 ...)` stops at the first one.
- **Batch writes.** Inserting 10,000 rows one statement at a time costs 10,000 round trips and, with autocommit, 10,000 commits. Use a multi-row `INSERT ... VALUES (...), (...)`, or `COPY` in PostgreSQL, inside one transaction.
- **Pre-aggregate hot counts.** A dashboard that runs `count(*)` over 10 million rows every second is better served by a summary table or materialised view refreshed on a schedule.

## Worked example

Fix the admin dashboard from the opening. Assumptions, all illustrative: `orders` has 10 million rows on 100,000 heap pages; 0.5 ms network round trip; each small indexed query takes 0.1 ms in the database; 50 orders per page; indexes on `orders (id)` and `orders (customer_id)`.

**Step 1: measure.** Tracing shows 51 queries per page. `EXPLAIN ANALYZE` on the list query at page 4,000 shows a `Limit` over an `Index Scan Backward` on the primary key with `actual rows=200000`: 199,950 rows skipped.

**Step 2: remove the N+1.** Replace the per-order customer lookups with a join. Before: 51 round trips × (0.5 + 0.1) ms ≈ **30.6 ms**. After: 1 round trip, 0.5 ms plus about 0.3 ms of join work ≈ **0.8 ms**.

**Step 3: switch to keyset pagination.** The list sorts by newest first. `created_at` has ties, so sort on `(created_at, id)`, and create the matching index:

```sql
CREATE INDEX CONCURRENTLY orders_created_id_idx ON orders (created_at, id);
```

The API now returns a cursor, the last row's `created_at` and `id`, encoded as an opaque string. Rows read per page: 50 at any depth, instead of 200,000 at page 4,000.

**Step 4: fix the search box.** Rewrite `WHERE date(created_at) = $1` as `WHERE created_at >= $1 AND created_at < $1 + interval '1 day'`. The same `(created_at, id)` index serves it.

**Step 5: measure the result.** You can reproduce the pagination effect with SQLite. This script builds 500,000 rows, then times OFFSET and keyset at increasing depths, and checks that both return the same rows.

```python
import random
import sqlite3
import time

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, created_at TEXT, total_cents INT)")
random.seed(1)
con.executemany("INSERT INTO orders VALUES (?, ?, ?)", [
    (i, f"2026-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}", 999) for i in range(1, 500_001)
])
con.execute("CREATE INDEX orders_created_id_idx ON orders (created_at, id)")

def ms(sql, params, runs=20):
    start = time.perf_counter()
    for _ in range(runs):
        rows = con.execute(sql, params).fetchall()
    return (time.perf_counter() - start) / runs * 1000, rows

offset_sql = "SELECT id, created_at FROM orders ORDER BY created_at, id LIMIT 20 OFFSET ?"
keyset_sql = ("SELECT id, created_at FROM orders WHERE (created_at, id) > (?, ?) "
              "ORDER BY created_at, id LIMIT 20")

print(f"{'page':>6} {'offset ms':>10} {'keyset ms':>10}")
for page in (1, 100, 1_000, 10_000, 24_000):
    skip = (page - 1) * 20
    t_off, rows = ms(offset_sql, (skip,))
    # the keyset cursor is the last row of the previous page
    prev = con.execute(offset_sql, (skip - 20,)).fetchall()[-1] if skip else (0, "")
    t_key, rows2 = ms(keyset_sql, (prev[1], prev[0]))
    assert rows == rows2
    print(f"{page:>6} {t_off:>10.3f} {t_key:>10.3f}")
```

One run on one machine with SQLite 3.26 printed the following. Your times will differ, but the shape will not:

```text
  page  offset ms  keyset ms
     1      0.014      0.014
   100      0.025      0.038
  1000      0.151      0.051
 10000      1.446      0.023
 24000      3.389      0.058
```

OFFSET time grows roughly in proportion to depth, about 240 times from page 1 to page 24,000. Keyset stays flat within noise. The sizes here are small and in memory. On a 10-million-row table with cold pages the gap is far larger, because each skipped row can cost a page read.

**Result:** the dashboard page goes from 51 queries and up to about 430 ms at depth to 1 query and about 1 ms at any depth.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Join instead of N+1 | One round trip | Repeated parent columns for one-to-many | Many-to-one lookups such as order to customer |
| Batched `ANY` / `IN` lookup | Two round trips, no repeated data | Extra code to group results | One-to-many children, or loader libraries |
| Keyset pagination | Flat cost at any depth, stable under inserts | No jump to page N; needs a unique sort key and index | Feeds, APIs, exports, background jobs |
| OFFSET pagination | Simple, supports page numbers | Cost grows with depth; rows shift on inserts | Small result sets or capped depth |
| Sargable rewrite | Uses existing indexes | Query is slightly less obvious | Functions or arithmetic on an indexed column |

Failure modes:

- **N+1 inside N+1.** Orders, then items per order, then product per item: 1 + 50 + 200 queries. Loaders and eager loading must be applied at every level.
- **Huge batches.** An `IN` list with 100,000 ids is slow to parse and plan and can hit parameter limits. Chunk it.
- **Keyset on a non-unique key.** Paging on `created_at` alone skips or repeats rows that share a timestamp.
- **Cursor tampering.** A client-supplied cursor is user input. Validate it and never splice it into SQL text.

## Common mistakes

- **Fixing N+1 with a cache:** the round trips remain on every cache miss. Fix the query shape, then cache if you still need to.
- **Paginating with OFFSET over large tables:** deep pages read and discard every skipped row. Use keyset pagination with a unique sort key.
- **Using `date(col)` or `col + interval` in the WHERE clause:** this hides the column from its index. Move the work to the constant side and use half-open ranges.
- **`SELECT *` everywhere:** it defeats covering indexes and sends unused data. List the columns the caller needs.
- **Counting to check existence:** `count(*) > 0` reads every match. Use `EXISTS`.
- **Inserting rows one at a time in autocommit mode:** each row pays a round trip and a commit. Batch inserts inside one transaction, or use `COPY`.

## In an interview

These patterns come up as "this endpoint is slow" or "design pagination for an API with millions of items".

A strong answer measures first (queries per request, rows read versus rows returned), removes N+1 with joins or batched lookups, proposes keyset pagination with a unique composite sort key, a row-value comparison and a matching index, and keeps predicates sargable.

Likely follow-ups:

- **"How does the client get the next page with keyset pagination?"** The server returns an opaque cursor holding the last row's sort key values. The client sends it back, and the server decodes and validates it.
- **"What if users need to jump to page 50?"** Cap OFFSET depth, or precompute page boundaries, or steer users to filters. Explain the cost trade-off.
- **"Why is WHERE date(created_at) = ... slow?"** The index stores `created_at`, not `date(created_at)`. Rewrite as a range, or add an expression index if a rewrite is impossible.

## Practice

1. A page shows 20 blog posts, each with its author and its 3 most recent comments. The code loads posts, then the author per post, then comments per post. How many queries run per page, and what is the minimum?

> [!TIP]
> **Answer:** 1 + 20 + 20 = 41 queries. The minimum is about 3: posts joined to authors (or posts, then authors with `ANY`), then comments for all 20 post ids in one query, using a window function such as `row_number() OVER (PARTITION BY post_id ORDER BY created_at DESC)` to keep 3 per post.

2. An API sorts events by `occurred_at DESC` and paginates with `OFFSET`. Users report duplicate events across pages. Explain why, and write the keyset `WHERE` and `ORDER BY`.

> [!TIP]
> **Answer:** New events are inserted at the top while a user pages, so every row shifts down and the next page repeats the last rows. Use `WHERE (occurred_at, id) < ($1, $2) ORDER BY occurred_at DESC, id DESC LIMIT 50`, with an index on `(occurred_at, id)` and the last row's values as the cursor.

3. Rewrite `WHERE extract(month FROM created_at) = 6 AND extract(year FROM created_at) = 2026` so that an index on `created_at` can be used.

> [!TIP]
> **Answer:** `WHERE created_at >= '2026-06-01' AND created_at < '2026-07-01'`. It is a half-open range on the bare column, so the B-tree can descend to June 1 and stop at July 1.

## Recap

- Every query pays a fixed cost per round trip and a variable cost per row touched. Patterns cut one or the other.
- N+1 queries waste round trips. Fix them with a join for many-to-one data or a batched `ANY` / `IN` lookup for one-to-many.
- OFFSET reads and discards every skipped row, so deep pages get linearly slower and rows shift under inserts.
- Keyset pagination seeks past the last row seen. It needs a unique sort key, a row-value comparison and a matching index.
- Keep predicates sargable: move functions and arithmetic off the column, and use half-open ranges for time.
- Select only needed columns, use `EXISTS` for existence, and batch writes in one transaction.

## Further reading

- [Use The Index, Luke: no-offset](https://use-the-index-luke.com/no-offset): why OFFSET pagination degrades and how keyset pagination works across databases.
- [Use The Index, Luke](https://use-the-index-luke.com/): the chapters on the WHERE clause and on partial results cover sargability and pagination in depth.
- [PostgreSQL: LIMIT and OFFSET](https://www.postgresql.org/docs/current/queries-limit.html): the official note that skipped rows still have to be computed.
- [PostgreSQL: Row and Array Comparisons](https://www.postgresql.org/docs/current/functions-comparisons.html): row-constructor comparisons and `ANY` with arrays.
- [SQLite: Row Values](https://www.sqlite.org/rowvalue.html): row-value syntax in SQLite, including its use for scrolling through results.
