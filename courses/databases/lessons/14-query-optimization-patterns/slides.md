---
title: "Query optimization patterns"
subtitle: "Module 3: Indexes and query performance"
---

<!-- layout: title -->
# Query optimization patterns
Fix the query shape before you buy a bigger server.

???
This lesson covers the query shapes that waste the most work: N plus one queries, offset pagination and predicates that hide the index. Each has a standard rewrite. Examples use PostgreSQL, with notes on SQLite and MySQL.

---

<!-- layout: numbers -->
# One dashboard, three problems
- **51 queries** per page of 50 orders
- **199,950 rows** skipped to show page 4,000
- **Full scan** for every search, from `date(created_at)`

???
The dashboard was fast in development and slow in production. It runs one query per order for the customer name. Deep pages make the database skip almost two hundred thousand rows. And the search filter wraps the column in a function. Timings in this lesson are illustrative.

---

<!-- layout: diagram -->
# Two bills per query
```mermaid
flowchart LR
    Q["Slow page"] --> RT{"Many round trips?"}
    RT -->|yes| B["Join or batch"]
    Q --> RW{"Rows read much more than returned?"}
    RW -->|"OFFSET"| K["Keyset"]
    RW -->|"no index use"| S["Sargable rewrite"]
```
Compare what the app needs with what the database does.

???
Every query pays a fixed cost per round trip and a variable cost per row touched. Many round trips point to N plus one. Many more rows read than returned point to offset pagination or a predicate the index cannot use.

---

<!-- layout: anim -->
# N+1 round trips

```anim
{
  "type": "sequence",
  "title": "N+1 for one page",
  "participants": ["App", "Database"],
  "messages": [
    { "from": "App", "to": "Database", "label": "SELECT 50 orders", "caption": "One query loads the list." },
    { "from": "App", "to": "Database", "label": "SELECT customer 812", "caption": "Then one query for the first customer." },
    { "from": "App", "to": "Database", "label": "SELECT customer 77", "caption": "And one more for the next, 50 times." },
    { "from": "App", "to": "Database", "label": "customers WHERE id = ANY", "caption": "The fix: one query for all 50 ids." }
  ]
}
```

???
The list query is fine. The problem is the loop that follows it, one tiny query per row, each paying a full network round trip. The fix collects the fifty ids and fetches all customers in a single query.

---

<!-- layout: compare -->
# Two fixes for N+1
## Join
- One round trip
- Best for many-to-one, like order to customer
- Repeats parent columns for one-to-many
## Batch with ANY or IN
- Two round trips
- Best for one-to-many children
- Chunk very long id lists

???
A join puts related data in the same rows, which suits many-to-one lookups. A batched lookup with ANY in PostgreSQL, or an IN list elsewhere, sends each row once, which suits one-to-many data like order items.

---

<!-- layout: numbers -->
# What N+1 costs
- **51 × 0.6 ms ≈ 30.6 ms** with N+1
- **≈ 0.8 ms** with one join
- **0.5 ms** assumed network round trip

???
Each query does only a tenth of a millisecond of database work, but each also pays half a millisecond of round trip. Fifty-one of them cost about thirty milliseconds. A single join costs under one millisecond. These are illustrative numbers.

---

<!-- layout: bullets -->
# Why OFFSET gets slower
- `OFFSET n` must **produce and discard** n rows
- Cost grows with page number × page size
- Inserts shift rows: users see **duplicates**
- Deletes shift rows: users **miss** rows

???
The database cannot jump to row two hundred thousand. Even with a perfect index it walks past every skipped row. And because positions move as data changes, offset pages can repeat or skip rows.

---

<!-- layout: code -->
# Keyset pagination
```sql
-- next page: cursor = last row's (created_at, id)
SELECT id, created_at, total_cents
FROM orders
WHERE (created_at, id) < ($1, $2)
ORDER BY created_at DESC, id DESC
LIMIT 20;

-- index: (created_at, id)
```

???
Instead of counting rows to skip, remember where you stopped. The id breaks ties so the key is unique. The row-value comparison and a matching index let the database descend straight to the cursor and read twenty entries.

---

<!-- layout: anim -->
# Offset versus keyset as pages deepen

```anim
{
  "type": "bars",
  "title": "Rows read per page of 20",
  "unit": "rows read",
  "frames": [
    { "bars": [{ "label": "OFFSET p1", "value": 20 }, { "label": "Keyset p1", "value": 20 }], "caption": "Page 1: both read 20 rows." },
    { "bars": [{ "label": "OFFSET p100", "value": 2000 }, { "label": "Keyset p100", "value": 20 }], "caption": "Page 100: OFFSET reads 2,000." },
    { "bars": [{ "label": "OFFSET p1000", "value": 20000 }, { "label": "Keyset p1000", "value": 20 }], "caption": "Page 1,000: OFFSET reads 20,000." },
    { "bars": [{ "label": "OFFSET p10000", "value": 200000 }, { "label": "Keyset p10000", "value": 20 }], "highlight": ["OFFSET p10000"], "caption": "Page 10,000: 200,000 versus 20." }
  ]
}
```

???
On page one both methods read twenty rows. By page a hundred, offset reads two thousand. By page ten thousand it reads two hundred thousand rows to return twenty. Keyset reads twenty every time.

---

<!-- layout: code -->
# Measured in SQLite, 500,000 rows
```text
  page  offset ms  keyset ms
     1      0.014      0.014
  1000      0.151      0.051
 10000      1.446      0.023
 24000      3.389      0.058
```

???
This is one run of the lesson's script on one machine, so treat the exact times as illustrative. Offset time grows in proportion to depth. Keyset stays flat within noise. On a large table with cold pages the gap is much bigger.

---

<!-- layout: bullets -->
# Getting keyset right
- Sort key must be **unique**: add the primary key
- Use a **row-value** comparison: `(a, id) < ($1, $2)`
- Index must **match the sort** and its directions
- Return an **opaque cursor**; validate it as input

???
Ties on created at cause skipped or repeated rows, so add the id. The row-value form is supported in PostgreSQL, SQLite and MySQL, but check the plan. And remember the cursor comes from the client, so treat it like any other user input.

---

<!-- layout: compare -->
# Non-sargable and sargable
## Hides the index
- `date(created_at) = $1`
- `created_at + interval '7 days' > now()`
- `lower(email) = $1` with an index on `email`
## Uses the index
- `created_at >= $1 AND created_at < $1 + 1 day`
- `created_at > now() - interval '7 days'`
- Expression index on `lower(email)`

???
Most non-sargable predicates do work on the column instead of on the constant. Move the arithmetic to the other side and use half-open ranges. When you cannot rewrite, index the expression itself.

---

<!-- layout: bullets -->
# Smaller rewrites that add up
- List columns; `SELECT *` defeats covering indexes
- `EXISTS` instead of `count(*) > 0`
- Batch inserts in one transaction, or `COPY`
- Summary tables for hot dashboard counts

???
Selecting fewer columns keeps index-only scans possible. EXISTS stops at the first match. Batching writes removes thousands of round trips and commits. And a count over millions of rows every second belongs in a summary table.

---

<!-- layout: quiz -->
# An API pages by created_at alone with keyset. What goes wrong?
- Nothing; timestamps are always unique
- Rows that share a timestamp can be skipped or repeated (correct)
- Keyset cannot use an index on created_at
- Every page becomes a full scan

???
Two rows can share a timestamp. If the page boundary falls between them, a strict comparison skips the second one. Adding the primary key as a tie-breaker makes the sort key unique.

---

<!-- layout: recap -->
# Recap
- Cut **round trips**: join or batch instead of N+1
- Cut **rows read**: keyset instead of deep OFFSET
- Keyset needs a **unique key**, row values and a matching index
- Keep predicates **sargable**: work on the constant side
- Fewer columns, `EXISTS`, batched writes

???
Measure queries per request and rows read per query, then apply the matching fix. Next lesson moves out of the query and into the connection: pools, prepared statements and what your ORM is doing behind your back.
