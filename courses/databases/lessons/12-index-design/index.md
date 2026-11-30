---
title: "Index design"
slug: "12-index-design"
number: 12
module: "performance"
summary: "Order the columns of a composite index (equality first, then range), cover queries with INCLUDE, shrink indexes with partial and expression indexes, and remove the ones you do not need."
objectives:
  - "Order columns in a composite index: equality first, then range or sort"
  - "Use covering, partial and expression indexes, and explain index-only scans"
  - "Find and remove unused and duplicate indexes"
prerequisites: ["11-how-indexes-work"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Multicolumn Indexes"
    url: "https://www.postgresql.org/docs/current/indexes-multicolumn.html"
  - title: "PostgreSQL documentation: Index-Only Scans and Covering Indexes"
    url: "https://www.postgresql.org/docs/current/indexes-index-only-scans.html"
  - title: "PostgreSQL documentation: Partial Indexes"
    url: "https://www.postgresql.org/docs/current/indexes-partial.html"
  - title: "PostgreSQL documentation: Indexes on Expressions"
    url: "https://www.postgresql.org/docs/current/indexes-expressional.html"
  - title: "Use The Index, Luke (Markus Winand)"
    url: "https://use-the-index-luke.com/"
  - title: "SQLite: Partial Indexes"
    url: "https://www.sqlite.org/partialindex.html"
---

## Why this matters

Lesson 11 added an index on `orders (customer_id)`. The customer page got fast. Then the product team asked for a new view: "your paid orders from the last 90 days, newest first, 20 per page".

```sql
SELECT id, created_at, total_cents
FROM orders
WHERE customer_id = $1
  AND status = 'paid'
  AND created_at >= now() - interval '90 days'
ORDER BY created_at DESC
LIMIT 20;
```

A developer adds `CREATE INDEX ON orders (created_at, customer_id)`, sees the plan change, and ships it. Under load, the query takes 40 ms. Why? The index starts with `created_at`, so the database scans every index entry from the last 90 days, for *all* customers, and checks `customer_id` on each. With 10 million orders spread over two years, that is about 1.25 million entries, or roughly 4,200 leaf pages at 300 entries per page.

The same two columns in the other order, `(customer_id, created_at)`, let the database jump straight to one customer's recent orders: about 4 pages. Same columns, same size, a thousand times less work. These figures are illustrative, using the assumptions from lesson 11.

This lesson is about designing indexes on purpose: which columns, in what order, with what extra columns, over which rows. Examples use PostgreSQL syntax, with notes on SQLite and MySQL.

## Mental model

A composite index is a phone book. It is sorted by last name, then by first name within each last name. Finding "Smith, Ana" is fast. Finding every "Ana" is not, because the Anas are scattered through every last name.

```mermaid
flowchart LR
    Q["Query: equality, range, sort, output columns"] --> E["1. Equality columns first"]
    E --> R["2. Then one range or sort column"]
    R --> C["3. INCLUDE output columns to cover"]
    C --> P["4. Partial WHERE if a small subset"]
    P --> X["5. Expression if the query uses one"]
```

Notice that every step starts from the query, not the table. You design an index for a query shape: what it filters by equality, what it filters by range, how it sorts and what it returns. The five steps above are the checklist for the rest of this lesson.

## Composite indexes and column order

A **composite** (multicolumn) index sorts its entries by the first column, then by the second column within equal first values, and so on. An index on `(customer_id, created_at)` holds entries like `(48213, 2026-03-02)`, `(48213, 2026-05-19)`, `(48214, 2025-12-01)`.

### The leftmost prefix

Because of that sort order, the index can find a contiguous range only for conditions on a **leftmost prefix** of its columns:

| Index | Condition | Contiguous range? |
|---|---|---|
| `(a, b, c)` | `a = 1` | Yes |
| `(a, b, c)` | `a = 1 AND b = 2` | Yes |
| `(a, b, c)` | `a = 1 AND b = 2 AND c > 5` | Yes |
| `(a, b, c)` | `b = 2` | No, entries with `b = 2` sit under every `a` |
| `(a, b, c)` | `a = 1 AND c = 3` | Only on `a = 1`; `c = 3` is checked entry by entry |
| `(a, b, c)` | `a > 1 AND b = 2` | Only on `a > 1`; `b = 2` is checked entry by entry |

PostgreSQL can still use an index when only later columns are constrained, but it has to scan much more of the index. Some engines have a **skip scan** that jumps between distinct values of the leading column. SQLite and MySQL 8.0.13 and later have one, and PostgreSQL 18 added one for B-trees. It only pays off when the leading column has few distinct values. Do not design around it.

### Equality first, then range

The last two rows of the table are the key rule. Once the index hits a **range** condition on a column, the entries for later columns are no longer contiguous. So:

1. Put columns compared with `=` (or a short `IN` list) first.
2. Put **one** range column (`<`, `>`, `BETWEEN`) or the `ORDER BY` column next.
3. Anything after that can only be checked entry by entry inside the range.

Here is the difference for one customer's orders since June. Entries are shown as `customer:month`.

```anim
{
  "type": "array",
  "title": "Equality first: index on (customer_id, created_at)",
  "frames": [
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02", "43:06"], "caption": "Entries are sorted by customer, then by month within each customer." },
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02", "43:06"], "pointers": { "start": 4 }, "highlight": [4], "muted": [0, 1, 2, 3], "caption": "One descent lands on customer 42, month 06." },
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02", "43:06"], "pointers": { "stop": 7 }, "done": [4, 5, 6], "muted": [0, 1, 2, 3, 7, 8], "caption": "Read three adjacent entries and stop at customer 43." }
  ]
}
```

Notice that the matching entries are adjacent. The database reads only the entries it returns.

```anim
{
  "type": "array",
  "title": "Range first: index on (created_at, customer_id)",
  "frames": [
    { "values": ["01:42", "02:43", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "caption": "Entries are sorted by month first, so customers are interleaved." },
    { "values": ["01:42", "02:43", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "pointers": { "start": 4 }, "highlight": [4], "muted": [0, 1, 2, 3], "caption": "The descent lands on month 06, the start of the range." },
    { "values": ["01:42", "02:43", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "pointers": { "scan": 6 }, "done": [4], "highlight": [5, 6], "muted": [0, 1, 2, 3], "caption": "Entries for customers 43 and 41 are read and thrown away." },
    { "values": ["01:42", "02:43", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "done": [4, 7, 8], "muted": [0, 1, 2, 3, 5, 6], "caption": "Every entry to the end of the range is read; only three match." }
  ]
}
```

Notice that with the range column first, the scan reads every entry in the date range for every customer. On a real table with 250,000 customers, that is the 1.25 million entries from the opening example.

### Sorting with the index

A composite index can also remove a sort. With `(customer_id, created_at)`, entries for one customer are already in `created_at` order. So `WHERE customer_id = $1 ORDER BY created_at DESC LIMIT 20` reads the last 20 entries for that customer, backwards, and stops. No sort node, no reading of older orders.

This only works if every column before the sort column is fixed by equality. `WHERE customer_id IN (1, 2) ORDER BY created_at` gives two sorted runs, not one, so the database must merge or sort them.

## Covering indexes and index-only scans

Lesson 11 showed that each matching row can cost a table page read. If the index already holds every column the query needs, the database can skip the table. That is an **index-only scan**, and an index that makes one possible is a **covering index** for that query.

### INCLUDE columns

You could add the output columns to the index key: `(customer_id, created_at, total_cents)`. That works, but it puts `total_cents` into the sort order, and into the internal pages, for no reason. PostgreSQL 11 and later let you attach non-key columns instead:

```sql
CREATE INDEX orders_customer_created_idx
    ON orders (customer_id, created_at)
    INCLUDE (total_cents);
```

`INCLUDE` columns are stored only in leaf entries. They are not part of the sort order and cannot be searched on, but they can be returned. For a `UNIQUE` index, only the key columns are checked for uniqueness.

| Engine | How to cover a query | How the plan shows it |
|---|---|---|
| PostgreSQL 11+ | `INCLUDE (...)` or extra key columns | `Index Only Scan` |
| MySQL InnoDB | Add columns to the key; every secondary index also carries the primary key | `Using index` in the `Extra` column |
| SQLite | Add columns to the key | `USING COVERING INDEX` |

### The visibility map catch

PostgreSQL has one extra rule. Its indexes do not record whether a row version is visible to your transaction (lesson 19 explains why). To skip the heap, it checks the table's **visibility map**, which marks pages where every row is visible to everyone. Vacuum sets those bits, and any change to a page clears its bit.

So on a table with lots of recent writes, an "index-only" scan may still visit many heap pages. `EXPLAIN ANALYZE` reports this as `Heap Fetches`. If that number is close to the row count, the covering index is not saving much, and more frequent vacuuming of that table may help.

```mermaid
flowchart TD
    E["Index entry matches"] --> V{"Page all-visible in visibility map?"}
    V -->|yes| R["Return values from the index"]
    V -->|no| H["Read heap page to check visibility"]
    H --> R
```

Notice that the decision is per heap page, not per query. A table that is mostly old, rarely changed rows gets nearly all the benefit. A hot table that is updated constantly gets little.

## Partial and expression indexes

### Partial indexes

A **partial index** covers only the rows that match a `WHERE` clause. Suppose 0.5% of orders are `pending`, and a background worker repeatedly runs:

```sql
SELECT id FROM orders
WHERE status = 'pending'
ORDER BY created_at
LIMIT 100;
```

A full index on `(status, created_at)` holds 10 million entries. A partial index holds only the 50,000 pending ones:

```sql
CREATE INDEX orders_pending_created_idx
    ON orders (created_at)
    WHERE status = 'pending';
```

It is about 200 times smaller, so it stays in memory. Inserts and updates of non-pending rows do not touch it at all.

The catch is that the planner must **prove**, when it plans the query, that the query's `WHERE` implies the index's `WHERE`. `status = 'pending'` written as a literal works. `status = $1` in a prepared statement whose plan is made without knowing `$1` does not, because the planner cannot prove `$1` is `'pending'`. Write the literal condition in the query text when you rely on a partial index.

Partial indexes also enforce rules. `CREATE UNIQUE INDEX ON users (email) WHERE deleted_at IS NULL` lets a deleted user's email be reused while keeping live emails unique.

SQLite supports partial indexes with the same syntax. MySQL does not support them.

### Expression indexes

An **expression index** stores the result of an expression instead of a raw column. Logins usually compare emails without case:

```sql
CREATE UNIQUE INDEX users_email_lower_idx ON users (lower(email));

SELECT id FROM users WHERE lower(email) = lower($1);
```

The query must use the same expression as the index, written the same way. `WHERE email = $1` cannot use this index, and `WHERE lower(email) = ...` cannot use a plain index on `email`. In PostgreSQL the expression must be immutable: it must always give the same output for the same input. That is why you cannot index `created_at > now()`.

Expression indexes cost more on writes, because the expression is computed for every inserted or updated row. SQLite supports them for deterministic functions. MySQL 8.0.13 and later support them as functional key parts.

> [!TIP]
> Before adding an expression index, check whether you can rewrite the query instead. `WHERE date(created_at) = '2026-06-01'` becomes `WHERE created_at >= '2026-06-01' AND created_at < '2026-06-02'`, which uses a plain index on `created_at`. Lesson 14 covers more rewrites.

## Removing indexes you do not need

Indexes accumulate. Every feature adds one and nobody removes them. Two kinds are worth hunting:

- **Unused indexes.** PostgreSQL counts scans per index in `pg_stat_user_indexes.idx_scan`. An index with zero scans over a period that covers all your workloads (including month-end reports) is a candidate to drop.
- **Duplicate or redundant indexes.** An index on `(customer_id)` is mostly redundant next to `(customer_id, created_at)`, because the longer index serves the same lookups. The shorter one is smaller, so the gain from dropping it is write cost and space, at a small read cost.

```sql
SELECT relname AS table_name,
       indexrelname AS index_name,
       idx_scan,
       pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_stat_user_indexes
ORDER BY idx_scan ASC, pg_relation_size(indexrelid) DESC
LIMIT 20;
```

Before dropping, check three things. Unique and primary key indexes enforce constraints even if no query scans them. Statistics are per server, so check every replica that serves reads. And counters reset when statistics are reset, so know the window you are looking at. Drop with `DROP INDEX CONCURRENTLY` to avoid blocking writes.

```mermaid
flowchart TD
    S["Index with idx_scan = 0"] --> U{"Enforces UNIQUE or PK?"}
    U -->|yes| K["Keep"]
    U -->|no| R{"Used on any replica?"}
    R -->|yes| K
    R -->|no| W{"Window covers all jobs?"}
    W -->|no| M["Wait and measure longer"]
    W -->|yes| D["DROP INDEX CONCURRENTLY"]
```

Notice that the default answer is "keep" until each check passes. Dropping an index that a monthly report needs is a slow surprise on the first of the month.

## Worked example

The `orders` table has 10 million rows on 100,000 heap pages, 250,000 customers (about 40 orders each), two years of history, and these indexes: the primary key on `id`, `(customer_id)` from lesson 11, and `(created_at, customer_id)` from the opening. Statuses are 80% `paid`, 19.5% `shipped`, 0.5% `pending`. Index pages hold about 300 entries. All figures are illustrative.

**Query A**, the account view: paid orders for one customer in the last 90 days, newest first, 20 rows, returning `id, created_at, total_cents`.

**Step 1: classify the conditions.** Equality: `customer_id`, `status`. Range and sort: `created_at`. Output: `id`, `created_at`, `total_cents`.

**Step 2: order the key columns.** Equality columns first, then the range-and-sort column: `(customer_id, status, created_at)`. Both equality columns are fixed, so entries for one customer and status are in `created_at` order and the `ORDER BY ... DESC LIMIT 20` needs no sort.

**Step 3: cover the output.** `id` is needed too. In PostgreSQL, a secondary index does not carry the primary key, so include it with the total:

```sql
CREATE INDEX CONCURRENTLY orders_cust_status_created_idx
    ON orders (customer_id, status, created_at)
    INCLUDE (id, total_cents);
```

**Step 4: count pages.** A customer has about 40 orders over two years (10 million / 250,000), so about 5 in 90 days, of which about 4 are paid. Descent: 3 pages. Leaf: 1 page, as the few matching entries are adjacent. Heap: 0 pages if the visibility map is mostly set. Total: **about 4 pages**. With the old `(created_at, customer_id)` index it was about 4,200 leaf pages plus heap fetches.

```anim
{
  "type": "bars",
  "title": "Pages read for query A by index design",
  "unit": "pages",
  "frames": [
    { "bars": [{ "label": "No index", "value": 100000 }], "caption": "With no usable index, a sequential scan reads all 100,000 pages." },
    { "bars": [{ "label": "No index", "value": 100000 }, { "label": "created_at first", "value": 4200 }], "caption": "Range-first scans 90 days of entries for all customers: about 4,200 pages." },
    { "bars": [{ "label": "No index", "value": 100000 }, { "label": "created_at first", "value": 4200 }, { "label": "customer_id only", "value": 44 }], "caption": "The customer_id index fetches all 40 of the customer's rows: about 44 pages." },
    { "bars": [{ "label": "No index", "value": 100000 }, { "label": "created_at first", "value": 4200 }, { "label": "customer_id only", "value": 44 }, { "label": "Covering", "value": 4 }], "highlight": ["Covering"], "caption": "Equality first plus INCLUDE: about 4 pages and no heap reads." }
  ]
}
```

Notice that the biggest single gain is column order, and the last step from 44 to 4 pages comes from covering. The bars are so different that the axis hides the small ones; the captions carry the exact numbers.

**Step 5: the pending queue.** The worker's query filters on `status = 'pending'` and sorts by `created_at`. Add the partial index from earlier: 50,000 entries, about 170 leaf pages, versus about 33,000 for a full index on the same key.

**Step 6: clean up.** `(customer_id)` is now redundant, because the new index starts with `customer_id`. `(created_at, customer_id)` showed `idx_scan = 0` for 30 days, including a month-end. Drop both concurrently. Net result: the same number of indexes as before, and both queries are fast.

**Step 7: try the rules in SQLite.** The same ordering rule shows up in SQLite's plan.

```python
import random
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INT, status TEXT, created_at TEXT, total_cents INT)")
random.seed(1)
con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", [
    (i, random.randint(1, 50_000), random.choice(["paid", "shipped", "pending"]),
     f"2026-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}", 999)
    for i in range(1, 200_001)
])
q = "SELECT id FROM orders WHERE customer_id = 42 AND created_at >= '2026-06-01'"

def plan(sql):
    return [row[-1] for row in con.execute("EXPLAIN QUERY PLAN " + sql)]

con.execute("CREATE INDEX range_first ON orders (created_at, customer_id)")
print("range first:", plan(q))
con.execute("DROP INDEX range_first")
con.execute("CREATE INDEX eq_first ON orders (customer_id, created_at)")
print("equality first:", plan(q))
con.execute("CREATE INDEX pending_idx ON orders (created_at) WHERE status = 'pending'")
print("partial:", plan("SELECT id FROM orders WHERE status = 'pending' ORDER BY created_at LIMIT 100"))
```

Output with SQLite 3.26 (3.36 and later omit the word `TABLE`):

```text
range first: ['SEARCH TABLE orders USING COVERING INDEX range_first (created_at>?)']
equality first: ['SEARCH TABLE orders USING COVERING INDEX eq_first (customer_id=? AND created_at>?)']
partial: ['SCAN TABLE orders USING INDEX pending_idx']
```

The range-first plan can only use `created_at>?` to bound the scan. The equality-first plan uses both columns. The partial plan scans the small pending index in `created_at` order, so there is no sort step.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Composite index, equality then range | One tight range scan; can remove a sort | Only serves queries that fix its leading columns | A hot query filters on several columns |
| Covering index (`INCLUDE`) | Skips heap reads; index-only scans | Wider leaf entries, bigger index, more write work | Hot reads return a few small columns |
| Partial index | Much smaller; writes outside the subset skip it | Query must state the predicate literally | Queries target a small, stable subset |
| Expression index | Makes `lower(email)` and similar sargable | Expression computed on every write; queries must match it exactly | You cannot rewrite the query to use the bare column |
| Dropping redundant indexes | Faster writes, less space and cache | Risk of losing a rare query's plan | Stats show no scans over a full business cycle |

Failure modes:

- **Wrong column order shipped and "working".** The plan uses the index, so it looks fine, but it scans thousands of pages. Check `EXPLAIN (ANALYZE, BUFFERS)` (lesson 13) for pages read, not just the node name.
- **Index-only scans that are not.** High `Heap Fetches` on a write-heavy table erase the benefit of covering.
- **Partial index never chosen.** A parameterised predicate or a slightly different literal means the planner cannot prove the match.
- **Index sprawl.** Ten overlapping indexes on one table, each built for one query, slow every write.

## Common mistakes

- **Putting the range column first:** later columns can only be filtered entry by entry. Put equality columns first, then the range or sort column.
- **Ordering by "most selective column first" alone:** selectivity matters less than whether a column is used with `=` or with a range. Follow equality-then-range, then use selectivity to break ties.
- **Adding every output column to the key:** this bloats internal pages and the sort order. Use `INCLUDE` in PostgreSQL for columns you only return.
- **Expecting an expression index to serve the bare column:** an index on `lower(email)` does not help `WHERE email = $1`. Make queries use the exact indexed expression.
- **Dropping an index because one replica shows zero scans:** usage statistics are per server. Check every server and a full business cycle first.

## In an interview

Expect "design the indexes for this query" or "this query uses an index but is still slow, why?"

A strong answer classifies each condition as equality, range, sort or output; orders key columns as equality first, then one range or sort column; covers hot queries with `INCLUDE` or extra columns; uses partial indexes for small subsets; and mentions the write cost and the need to remove redundant indexes.

Likely follow-ups:

- **"Index on (a, b). Does it help WHERE b = 5?"** Usually not much. Entries with `b = 5` are scattered under every `a`. A skip scan can help if `a` has very few values; otherwise add an index that starts with `b`.
- **"Why might an index-only scan still read the table in PostgreSQL?"** Visibility is checked through the visibility map. Pages changed since the last vacuum need a heap visit.
- **"When is a partial index a bad idea?"** When queries use a parameter for the filtered column, or the subset is a large share of the table.

## Practice

1. A query runs `WHERE tenant_id = $1 AND created_at BETWEEN $2 AND $3 ORDER BY created_at`. Someone proposes an index on `(created_at, tenant_id)`. What would you build instead, and why?

> [!TIP]
> **Answer:** `(tenant_id, created_at)`. `tenant_id` is an equality condition, so it goes first; `created_at` is the range and the sort, so it goes second. The scan then reads only that tenant's entries in the date range, already sorted. With `created_at` first, it would read every tenant's entries in the range.

2. A `jobs` table has 50 million rows, of which about 2,000 are `status = 'queued'` at any moment. Workers run `WHERE status = 'queued' ORDER BY priority DESC, id LIMIT 10`. Design an index.

> [!TIP]
> **Answer:** A partial index: `CREATE INDEX ON jobs (priority DESC, id) WHERE status = 'queued'`. It holds about 2,000 entries, stays in memory and matches the sort exactly. A job drops out of it when its status changes. The query must state `status = 'queued'` literally.

3. In PostgreSQL, a covering index query shows `Index Only Scan` with `Heap Fetches: 9800` for 10,000 rows. What is happening, and what can you do?

> [!TIP]
> **Answer:** Most heap pages are not marked all-visible, so PostgreSQL reads them to check visibility. The table probably changes often or has not been vacuumed recently. Vacuuming that table more often (for example by lowering its autovacuum thresholds) sets more visibility bits.

## Recap

- A composite index is sorted by its first column, then the next; only a leftmost prefix gives a contiguous range.
- Put equality columns first, then one range or `ORDER BY` column. Later columns are filtered entry by entry.
- With equality on all leading columns, the index also provides the sort, so `ORDER BY ... LIMIT` reads only what it returns.
- A covering index lets the database skip the table. PostgreSQL uses `INCLUDE` and still checks the visibility map.
- Partial indexes cover a small subset and must match the query's predicate at plan time.
- Expression indexes make expressions like `lower(email)` sargable; the query must use the same expression.
- Find unused indexes with `pg_stat_user_indexes`, keep constraint indexes, and drop with `CONCURRENTLY`.

## Further reading

- [PostgreSQL: Multicolumn Indexes](https://www.postgresql.org/docs/current/indexes-multicolumn.html): how leading-column conditions bound the scan and how later columns are used.
- [PostgreSQL: Index-Only Scans and Covering Indexes](https://www.postgresql.org/docs/current/indexes-index-only-scans.html): `INCLUDE`, the visibility map and when index-only scans pay off.
- [PostgreSQL: Partial Indexes](https://www.postgresql.org/docs/current/indexes-partial.html): examples, and why parameterised predicates do not match.
- [PostgreSQL: Indexes on Expressions](https://www.postgresql.org/docs/current/indexes-expressional.html): expression indexes and their write cost.
- [Use The Index, Luke](https://use-the-index-luke.com/): concatenated indexes, the equality-before-range rule and index-only scans across databases.
- [SQLite: Partial Indexes](https://www.sqlite.org/partialindex.html): SQLite's rules for when a partial index can be used.
