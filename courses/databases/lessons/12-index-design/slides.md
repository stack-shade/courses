---
title: "Index design"
subtitle: "Module 3: Indexes and query performance"
---

<!-- layout: title -->
# Index design
Same columns, different order, a thousand times less work.

???
Last lesson we saw how one index works. Now we design indexes for real queries: composite column order, covering indexes, partial and expression indexes, and cleaning up the ones you do not need.

---

<!-- layout: numbers -->
# Two indexes, same two columns
- **~4,200 pages** with `(created_at, customer_id)`
- **~4 pages** with `(customer_id, created_at)`
- **10 million** orders over two years (illustrative)

???
The query wants one customer's orders from the last ninety days. With the date first, the database scans ninety days of entries for every customer. With the customer first, it jumps straight to one customer's recent orders. Same size, same columns, a thousand-fold difference.

---

<!-- layout: statement -->
# A composite index is a phone book
Sorted by last name, then first name. Finding every "Ana" means reading it all.

???
That analogy holds the whole rule. A composite index is sorted by its first column, then by the second within each first value. Only conditions on a leftmost prefix give you one contiguous range.

---

<!-- layout: diagram -->
# Design from the query
```mermaid
flowchart LR
    Q["Query shape"] --> E["Equality columns first"]
    E --> R["Then one range or sort column"]
    R --> C["INCLUDE output columns"]
    C --> P["Partial WHERE for subsets"]
```
Every index is built for a query shape.

???
List what the query filters by equality, by range, how it sorts and what it returns. Then build the key in that order, cover the outputs, and shrink the index to the rows that matter if you can.

---

<!-- layout: bullets -->
# Leftmost prefix on (a, b, c)
- `a = 1`: one tight range
- `a = 1 AND b = 2 AND c > 5`: still one tight range
- `b = 2`: scattered under every `a`
- `a > 1 AND b = 2`: range on `a`, `b` checked entry by entry

???
The first three columns behave like nested sorting. Once a column has a range condition, later columns are no longer contiguous, so they can only be used as filters. Some engines can skip scan, but only when the leading column has very few values.

---

<!-- layout: anim -->
# Equality first: one tight range

```anim
{
  "type": "array",
  "title": "Index on (customer_id, created_at)",
  "frames": [
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02"], "caption": "Sorted by customer, then by month." },
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02"], "pointers": { "start": 4 }, "highlight": [4], "muted": [0, 1, 2, 3], "caption": "Descend straight to customer 42, month 06." },
    { "values": ["41:03", "41:07", "42:01", "42:04", "42:06", "42:07", "42:09", "43:02"], "pointers": { "stop": 7 }, "done": [4, 5, 6], "muted": [0, 1, 2, 3, 7], "caption": "Read three adjacent matches and stop." }
  ]
}
```

???
Entries are shown as customer colon month. With the customer first, one descent lands exactly on customer forty-two in June. The three matches are adjacent, and the scan stops at customer forty-three.

---

<!-- layout: anim -->
# Range first: read and throw away

```anim
{
  "type": "array",
  "title": "Index on (created_at, customer_id)",
  "frames": [
    { "values": ["01:42", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "caption": "Sorted by month first: customers are interleaved." },
    { "values": ["01:42", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "pointers": { "scan": 5 }, "done": [3], "highlight": [4, 5], "muted": [0, 1, 2], "caption": "Other customers' entries are read and discarded." },
    { "values": ["01:42", "03:41", "04:42", "06:42", "06:43", "07:41", "07:42", "09:42"], "done": [3, 6, 7], "muted": [0, 1, 2, 4, 5], "caption": "Every entry in the range is read; only three match." }
  ]
}
```

???
Now the month comes first. The descent lands at the start of June, but then the scan must read every entry from every customer until the end of the range. On a real table that is over a million entries to find three.

---

<!-- layout: code -->
# Cover the query with INCLUDE
```sql
CREATE INDEX orders_cust_status_created_idx
    ON orders (customer_id, status, created_at)
    INCLUDE (id, total_cents);

-- serves, with no sort and no heap reads:
SELECT id, created_at, total_cents FROM orders
WHERE customer_id = $1 AND status = 'paid'
  AND created_at >= now() - interval '90 days'
ORDER BY created_at DESC LIMIT 20;
```

???
Two equality columns, then the range and sort column. INCLUDE adds the returned columns to the leaf entries only, outside the sort order. PostgreSQL eleven and later support it. The result is an index-only scan with no sort step.

---

<!-- layout: diagram -->
# Index-only scans check visibility
```mermaid
flowchart TD
    E["Index entry matches"] --> V{"Heap page all-visible?"}
    V -->|yes| R["Return from index"]
    V -->|no| H["Read heap page"]
    H --> R
```
Watch `Heap Fetches` in EXPLAIN ANALYZE.

???
PostgreSQL indexes do not store row visibility. The visibility map, maintained by vacuum, says which pages are safe to skip. On a hot, constantly changing table, an index-only scan may still read most heap pages.

---

<!-- layout: compare -->
# Partial versus expression indexes
## Partial
- Index only rows matching a `WHERE`
- 0.5% pending orders: about 200× smaller
- Query must state the predicate literally
## Expression
- Index `lower(email)`, not `email`
- Makes the expression sargable
- Query must use the same expression

???
A partial index shrinks the index to the rows you actually query, and the planner must prove at plan time that your query implies the index condition. An expression index stores a computed value, and the query has to match it exactly. MySQL lacks partial indexes; SQLite has both.

---

<!-- layout: code -->
# A partial index for a work queue
```sql
CREATE INDEX orders_pending_created_idx
    ON orders (created_at)
    WHERE status = 'pending';

SELECT id FROM orders
WHERE status = 'pending'      -- literal, not $1
ORDER BY created_at
LIMIT 100;
```

???
Only the fifty thousand pending orders are indexed, so the index stays in memory, and writes to other orders never touch it. Write the status as a literal. With a parameter, a generic plan cannot prove the match and will not use the index.

---

<!-- layout: compare -->
# Covering across engines
## PostgreSQL
- `INCLUDE (...)` since version 11
- Plan shows `Index Only Scan`
- Visibility map still matters
## MySQL and SQLite
- Add columns to the key
- InnoDB secondaries carry the primary key
- `Using index` or `COVERING INDEX`

???
Every engine can cover a query, but the syntax and the plan label differ. In InnoDB the primary key columns come for free in every secondary index. SQLite reports a covering index directly in its query plan.

---

<!-- layout: bullets -->
# Remove what you do not need
- Find zero-scan indexes in `pg_stat_user_indexes`
- Keep **UNIQUE** and primary key indexes
- Check **every replica** and a full business cycle
- Drop redundant prefixes like `(a)` next to `(a, b)`
- Use `DROP INDEX CONCURRENTLY`

???
Indexes pile up as features ship. Usage counters are per server and reset with statistics, so look across all servers and a long enough window. Then drop without blocking writes.

---

<!-- layout: anim -->
# Pages read for the account query

```anim
{
  "type": "bars",
  "title": "Pages read by index design",
  "unit": "pages",
  "frames": [
    { "bars": [{ "label": "No index", "value": 100000 }], "caption": "A sequential scan reads all 100,000 pages." },
    { "bars": [{ "label": "No index", "value": 100000 }, { "label": "created_at first", "value": 4200 }], "caption": "Range-first reads about 4,200 pages." },
    { "bars": [{ "label": "No index", "value": 100000 }, { "label": "created_at first", "value": 4200 }, { "label": "customer_id only", "value": 44 }, { "label": "Covering", "value": 4 }], "highlight": ["Covering"], "caption": "customer_id alone: about 44. Covering: about 4." }
  ]
}
```

???
A full scan reads a hundred thousand pages. The range-first index reads about forty-two hundred. An index on customer ID alone reads about forty-four, because it fetches every order of that customer. The equality-first covering index reads about four and never touches the table.

---

<!-- layout: quiz -->
# Index on (a, b). Which query gets one tight range scan?
- `WHERE b = 5`
- `WHERE a > 3 AND b = 5`
- `WHERE a = 3 AND b > 5` (correct)
- `WHERE a + 0 = 3`

???
Equality on the first column and a range on the second is the ideal shape. A condition only on b is scattered. A range on a leaves b as a filter. And a plus zero hides the column from the index entirely.

---

<!-- layout: recap -->
# Recap
- Only a **leftmost prefix** gives a contiguous range
- **Equality first**, then one range or sort column
- **INCLUDE** covers outputs; watch heap fetches
- **Partial** for small subsets, **expression** for computed lookups
- Drop unused and redundant indexes, **concurrently**

???
Design each index from a query shape, then check the plan. Next lesson we learn to read those plans properly, and see how the planner uses statistics to choose between them.
