---
title: "How indexes work"
slug: "11-how-indexes-work"
number: 11
module: "performance"
summary: "What an index is, how a B-tree finds one row in a few page reads, how range scans work, and the write and space cost of every index."
objectives:
  - "Explain how a B-tree index finds rows, counted in page reads"
  - "Predict which queries an index helps and which it cannot"
  - "Weigh read gains against write and space costs"
prerequisites: ["02-relational-model-and-sql-basics", "08-data-types-and-keys"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Indexes"
    url: "https://www.postgresql.org/docs/current/indexes.html"
  - title: "PostgreSQL documentation: B-Tree Indexes"
    url: "https://www.postgresql.org/docs/current/btree.html"
  - title: "Use The Index, Luke (Markus Winand)"
    url: "https://use-the-index-luke.com/"
  - title: "SQLite: Query Planning"
    url: "https://www.sqlite.org/queryplanner.html"
  - title: "MySQL Reference Manual: How MySQL Uses Indexes"
    url: "https://dev.mysql.com/doc/refman/8.0/en/mysql-indexes.html"
---

## Why this matters

A shop has an `orders` table with 10 million rows. The customer page runs one query:

```sql
SELECT id, created_at, total_cents
FROM orders
WHERE customer_id = 48213
ORDER BY created_at DESC;
```

Without an index, the database has one option: read every row and keep the ones that match. Assume each row takes about 80 bytes on disk, so about 100 rows fit in one 8 kB page (8 kB is the PostgreSQL default page size). The table is then about 100,000 pages, roughly 800 MB. To return the 40 orders of one customer, the database reads all 800 MB.

Now put 200 such requests per second on the page. The database spends all its time scanning the same table again and again.

With an index on `customer_id`, the same query reads about 4 index pages and then about 40 table pages. That is roughly 44 pages instead of 100,000, a 2,000-fold cut in work. These numbers are illustrative, but the shape is real.

This lesson explains what an index is, how the most common kind (the B-tree) finds rows, and why every index you add makes writes slower. Examples use PostgreSQL syntax and terms unless a note says otherwise. Notes point out where SQLite and MySQL (with its default InnoDB engine) differ.

## Mental model

An index is a second, smaller copy of some columns, kept sorted, with a pointer back to each full row. Think of the index at the back of a textbook. You look up "B-tree", the index says "page 212", and you turn straight to page 212. You never read pages 1 to 211.

```mermaid
flowchart LR
    Q["WHERE customer_id = 48213"] --> R["Index root page"]
    R --> I["Internal page"]
    I --> L["Leaf page: 48213 -> row pointers"]
    L --> H1["Table page 5,120"]
    L --> H2["Table page 77,301"]
    L --> H3["Table page 91,004"]
```

Notice the two phases. First the database walks down a small sorted structure to the right leaf. Then it follows pointers into the table to fetch the full rows. The walk is cheap and almost constant. The second phase costs one page read per matching row in the worst case, because matching rows can sit anywhere in the table.

Three facts follow from this picture, and the rest of the module builds on them:

1. An index helps when the query can **start the walk** from a known key, so it needs a condition on the indexed column in a form the index understands.
2. An index helps most when **few rows match**, because each match may cost a table page.
3. An index is a **copy**. Every insert, delete and many updates must change the copy too.

## Tables, pages and pointers

Before looking at the B-tree, you need to know what it points at.

### The table is a heap of pages

Databases read and write in fixed-size **pages** (also called blocks). PostgreSQL uses 8 kB pages by default, InnoDB uses 16 kB and SQLite defaults to 4 kB (since version 3.12.0). A page is the unit of I/O: to read one 80-byte row, the database reads its whole page. So the honest way to count query cost is in pages, not rows.

In PostgreSQL, a table is stored as a **heap**: an unordered set of pages. New rows go wherever there is free space. Each row has an address called a **TID** (tuple identifier): a page number plus a slot number inside that page, such as `(5120, 7)`.

A PostgreSQL index stores `(key, TID)` pairs. Finding a row through an index means finding its TID in the index, then reading that heap page.

### Other engines store tables differently

| Engine | How the table is stored | What a secondary index stores | Cost of fetching a row via a secondary index |
|---|---|---|---|
| PostgreSQL | Heap of pages, unordered | Key plus TID (page, slot) | Index walk, then one heap page |
| MySQL InnoDB | B-tree ordered by primary key (clustered index) | Key plus primary key value | Index walk, then a second walk down the primary key tree |
| SQLite (rowid table) | B-tree ordered by `rowid` | Key plus `rowid` | Index walk, then a walk down the table B-tree |

The table shows why "an index lookup" is not the same amount of work everywhere. In InnoDB and SQLite, fetching the full row means a second tree walk. In exchange, a lookup by primary key in those engines finds the whole row in a single walk, because the row lives in the tree's leaf.

## B-tree lookups

Almost every relational database uses a **B-tree** as its default index. PostgreSQL's `CREATE INDEX` builds one unless you ask for another type. (Strictly, these are B+ trees: all keys live in the leaves, and upper levels only guide the search. Database documentation usually just says B-tree.)

### The shape of the tree

A B-tree has three kinds of pages:

- **Leaf pages** hold the index entries, sorted by key. Each entry is a key and a pointer to a row. Each leaf also links to its left and right neighbour.
- **Internal pages** hold separator keys and pointers to child pages. A separator says "keys below 30,000 are in this child, keys from 30,000 up are in the next".
- The **root page** is the single internal page at the top.

Every leaf is at the same depth. That is the "balanced" in balanced tree, and it means every lookup costs the same number of page reads.

```mermaid
flowchart TD
    Root["Root: 20000 | 40000"] --> A["Internal: 5000 | 12000"]
    Root --> B["Internal: 26000 | 33000"]
    Root --> C["Internal: 47000 | 55000"]
    B --> L1["Leaf: 26000 to 32999"]
    B --> L2["Leaf: 33000 to 39999"]
    L1 --> L2
```

Notice that the root only needs to know where each child's range starts. To find key 31,000 the database reads the root (31,000 is between 20,000 and 40,000, go to the middle child), then the internal page (31,000 is below 33,000, go left), then the leaf.

### Fan-out makes trees short

The number of children per internal page is the **fan-out**. It depends on page size and key size. A PostgreSQL index entry for a `bigint` key needs about 8 bytes of key, an 8-byte entry header and a 4-byte slot pointer, so about 20 bytes. An 8 kB page holds a few hundred such entries. We will use a fan-out of **300** as a round, illustrative number.

With fan-out 300:

| Levels | Leaf entries reachable (300 per leaf) |
|---|---|
| 1 (root is a leaf) | 300 |
| 2 | 300 × 300 = 90,000 |
| 3 | 300³ = 27 million |
| 4 | 300⁴ = 8.1 billion |

So an index on 10 million rows is 3 levels deep, and an index on 8 billion rows is only 4. Height grows with the logarithm of the row count, base fan-out. This is why B-tree lookups stay fast as tables grow. Going from 10 million to 1 billion rows adds one page read.

### Walking down

Here is a lookup for `customer_id = 48213` on a 3-level index, then the fetch of the row.

```anim
{
  "type": "graph",
  "title": "B-tree descent for customer_id = 48213",
  "nodes": [
    { "id": "root", "label": "Root", "col": 2, "row": 0 },
    { "id": "i1", "label": "Internal < 40000", "col": 0, "row": 1 },
    { "id": "i2", "label": "Internal 40000+", "col": 3, "row": 1 },
    { "id": "l1", "label": "Leaf 40000-48999", "col": 2, "row": 2 },
    { "id": "l2", "label": "Leaf 49000-57999", "col": 4, "row": 2 },
    { "id": "heap", "label": "Heap page 77301", "col": 2, "row": 4 }
  ],
  "edges": [
    { "from": "root", "to": "i1" },
    { "from": "root", "to": "i2" },
    { "from": "i2", "to": "l1" },
    { "from": "i2", "to": "l2" },
    { "from": "l1", "to": "l2", "label": "next" },
    { "from": "l1", "to": "heap", "label": "TID" }
  ],
  "frames": [
    { "active": ["root"], "status": { "root": "read 1" }, "caption": "Read the root page. 48213 is at least 40000, so go right." },
    { "active": ["root", "i2"], "edges": [["root", "i2"]], "status": { "i2": "read 2" }, "caption": "Read the internal page. 48213 is below 49000, so take the left child." },
    { "active": ["i2", "l1"], "edges": [["i2", "l1"]], "status": { "l1": "read 3" }, "caption": "Read the leaf. Binary search inside it finds 48213 and its TID." },
    { "active": ["l1", "heap"], "edges": [["l1", "heap"]], "status": { "heap": "read 4" }, "caption": "Follow the TID to the heap page holding the full row." },
    { "active": ["heap"], "muted": ["i1", "l2"], "status": { "heap": "done" }, "caption": "Four page reads in total, out of about 100,000 table pages." }
  ]
}
```

Notice that the work inside each page (a binary search over a few hundred keys) is CPU work on memory. The cost that matters is the number of pages read, and the descent always reads exactly one page per level.

In practice the root and internal pages of a busy index are almost always in memory, because every lookup touches them. A 3-level index on 10 million rows has 1 root page and roughly 112 internal pages (33,334 leaves divided by 300), about 0.9 MB. That fits in any buffer cache. So a cold lookup often costs only the leaf read and the heap read.

> [!NOTE]
> Lesson 22 covers how B-trees split and merge pages on insert and delete. Here we only need the read path.

## Range scans and what an index can do

A B-tree keeps keys sorted, and leaves link to their neighbours. That gives it a second ability beyond point lookups: reading a **range** of keys in order.

### How a range scan works

For `WHERE created_at >= '2026-06-01' AND created_at < '2026-06-02'` on an index over `created_at`, the database:

1. Descends the tree to the first key that is at least `2026-06-01`.
2. Reads entries left to right along the leaf, then follows the link to the next leaf.
3. Stops at the first key that is at least `2026-06-02`.

```anim
{
  "type": "array",
  "title": "Range scan over sorted leaf entries",
  "frames": [
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03", "06-04"], "pointers": { "start": 2 }, "highlight": [2], "caption": "The descent lands on the first entry at or after 06-01." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03", "06-04"], "pointers": { "scan": 3 }, "done": [2], "highlight": [3], "muted": [0, 1], "caption": "Read the next entry. It still matches, so keep it." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03", "06-04"], "pointers": { "scan": 4 }, "done": [2, 3], "highlight": [4], "muted": [0, 1], "caption": "Another match. Entries are adjacent, so no new descent is needed." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03", "06-04"], "pointers": { "stop": 5 }, "done": [2, 3, 4], "highlight": [5], "muted": [0, 1, 6, 7], "caption": "06-02 is past the end of the range, so the scan stops." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03", "06-04"], "done": [2, 3, 4], "muted": [0, 1, 5, 6, 7], "caption": "Three matches found with one descent and one sequential walk." }
  ]
}
```

Notice that the scan never looks at entries before the start or after the stop. Its cost is one descent plus the leaf pages that hold the matches. Matches are packed together in the index, even if the rows are scattered across the table.

### Which conditions can use a B-tree

A B-tree can answer a condition when the condition describes a contiguous stretch of the sorted keys. The PostgreSQL documentation lists the operators: `<`, `<=`, `=`, `>=`, `>`, plus `BETWEEN`, `IN`, `IS NULL` and `IS NOT NULL`, and `LIKE 'abc%'` with a constant prefix under some conditions (a `C` collation or a `text_pattern_ops` index).

| Query shape on an index over `col` | Uses the B-tree? | Why |
|---|---|---|
| `col = 42` | Yes | One point in the sort order |
| `col BETWEEN 10 AND 20` | Yes | One contiguous range |
| `col IN (3, 9, 27)` | Yes | A few point lookups |
| `ORDER BY col LIMIT 10` | Yes | Read the first 10 leaf entries in order, no sort |
| `col LIKE 'abc%'` | Sometimes | Prefix is a range, but collation rules apply |
| `col LIKE '%abc'` | No | Matches are not contiguous in sort order |
| `col + 1 = 43` or `lower(col) = 'x'` | No | The index stores `col`, not the expression |
| `col <> 42` | Rarely | Almost every row matches |

The `ORDER BY` row is easy to miss. Because the leaves are already sorted, a query that sorts by the indexed column and takes the first few rows can read just those rows. No sort step is needed. Lesson 14 uses this for fast pagination.

The "expression" row is the subject of **sargability** (from "search argument able"). A predicate is sargable when the database can turn it into a range on the index. Wrapping the column in a function or arithmetic usually breaks that. Lesson 14 covers rewrites, and lesson 12 shows expression indexes for when you cannot rewrite.

### When the database ignores your index

An index scan pays up to one random page read per matching row. A sequential scan pays one sequential read per table page, and sequential reads are cheaper. PostgreSQL's planner models this with two settings: `seq_page_cost` (default 1.0) and `random_page_cost` (default 4.0). So by default it treats a random page read as four times the cost of a sequential one.

Work it through for our table of 100,000 pages and 10 million rows:

- **40 matching rows:** about 4 index pages plus up to 40 random heap pages. Even at cost 4 per page, that is under 200 units against 100,000 for a full scan. The index wins easily.
- **2% of rows match (200,000 rows):** up to 200,000 random heap reads, cost about 800,000 units, against 100,000 for a sequential scan. The sequential scan wins.

The crossover is a small fraction of the table, often a few percent or less, depending on row width and how the matching rows are spread. PostgreSQL also has a middle option, the **bitmap scan**: collect all matching TIDs from the index first, sort them by page, then read each needed heap page once, in page order. Lesson 13 shows how to see which one the planner chose and why.

> [!TIP]
> An index on a column like `status` with three values rarely helps on its own. Each value matches a third of the table. Indexes earn their keep on **selective** conditions, ones that match a small fraction of rows.

## The cost of every index

An index is not free. It is a second data structure that must stay exactly in sync with the table, inside the same transaction.

### Writes

- **INSERT:** the row goes into the heap, and a new entry goes into *every* index on the table. Each index insert is a descent plus a leaf write, and sometimes a page split. A table with 6 indexes does about 7 structure updates per inserted row.
- **DELETE:** in PostgreSQL the row is marked dead and index entries are cleaned up later by vacuum. In InnoDB, the delete is marked in the indexes and purged later. Either way, the work is deferred, not avoided.
- **UPDATE:** if the update changes an indexed column, each index on that column needs a new entry. In PostgreSQL an update writes a new row version. If no indexed column changed and the new version fits on the same page, a **HOT** (heap-only tuple) update skips the index changes entirely. Adding an index on a frequently updated column can turn cheap HOT updates into expensive ones.

Each extra index page touched is also extra write-ahead log (WAL) volume, which flows to replicas and backups.

### Space and memory

An index on one `bigint` column over 10 million rows has about 33,000 leaf pages at our fan-out, roughly 260 MB. Wider keys mean bigger indexes. Every index competes with the table for buffer cache. An index that is too large to stay in memory turns cheap lookups back into disk reads.

### Building and maintaining

Creating an index reads the whole table and sorts it. In PostgreSQL, plain `CREATE INDEX` blocks writes to the table until it finishes. `CREATE INDEX CONCURRENTLY` allows writes during the build, at the cost of a slower build and some care if it fails (it can leave an invalid index you must drop). Lesson 10 covered running this as part of a migration.

```mermaid
flowchart LR
    W["INSERT one row"] --> H["Heap page"]
    W --> I1["Primary key index"]
    W --> I2["customer_id index"]
    W --> I3["created_at index"]
    W --> I4["status index"]
    H --> WAL["WAL record"]
    I1 --> WAL
    I2 --> WAL
    I3 --> WAL
    I4 --> WAL
```

Notice that one logical insert fans out into five physical structure changes and five sets of WAL records. Read-heavy tables can afford many indexes. Write-heavy tables, such as event logs, usually want very few.

## Worked example

You run the `orders` table from the start of the lesson: 10 million rows, about 100 rows per 8 kB page, so 100,000 heap pages. Each customer has about 40 orders. The table gets 300 inserts per second and has only a primary key index on `id`. Assume a fan-out of 300 per index page.

**Step 1: cost the customer query today.** There is no index on `customer_id`, so the only plan is a sequential scan. Pages read: **100,000**.

**Step 2: add an index and recount.**

```sql
CREATE INDEX CONCURRENTLY orders_customer_id_idx ON orders (customer_id);
```

- Leaf pages: 10,000,000 / 300 ≈ 33,334. Internal pages: 33,334 / 300 ≈ 112. Root: 1. Height: **3**.
- Descent: 3 page reads, and the root and internal pages are likely cached.
- The 40 entries for one customer sit next to each other, so they fit in 1 leaf page, or 2 if they straddle a boundary.
- Heap reads: up to **40**, one per order, because orders from one customer were inserted at different times and live on different pages.
- Total: about **44 pages**, and about 41 if the upper levels are cached.

**Step 3: check the sort.** The query also has `ORDER BY created_at DESC`. The index is sorted by `customer_id` only, so the database fetches 40 rows and sorts them in memory. Sorting 40 rows is trivial. Lesson 12 shows how a two-column index removes this sort.

**Step 4: price the write cost.** Each insert now updates 2 indexes instead of 1. At 300 inserts per second that is 300 extra index descents and leaf writes per second, plus their WAL. For this workload, that is a small price for cutting a 100,000-page read to about 44.

**Step 5: check a query the index does not help.**

```sql
SELECT count(*) FROM orders WHERE customer_id % 2 = 0;
```

The condition is an expression on the column and matches half the table. The index cannot turn it into a range, and even if it could, a sequential scan would be cheaper. Expect 100,000 pages either way.

**Step 6: test it.** You can see the same behaviour in SQLite, which ships with Python. This script builds a smaller table and prints SQLite's plan before and after adding the index.

```python
import random
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, created_at TEXT, total_cents INTEGER)")
random.seed(1)
con.executemany(
    "INSERT INTO orders VALUES (?, ?, ?, ?)",
    [(i, random.randint(1, 50_000), f"2026-{random.randint(1, 12):02d}-01", 999) for i in range(1, 200_001)],
)

def plan(sql):
    for row in con.execute("EXPLAIN QUERY PLAN " + sql):
        print("  ", row[-1])

query = "SELECT * FROM orders WHERE customer_id = 42"
print("before:"); plan(query)
con.execute("CREATE INDEX orders_customer_id_idx ON orders (customer_id)")
print("after:"); plan(query)
print("expression:"); plan("SELECT * FROM orders WHERE customer_id + 0 = 42")
```

Output with SQLite 3.26 (3.36 and later print `SCAN orders` without the word `TABLE`):

```text
before:
   SCAN TABLE orders
after:
   SEARCH TABLE orders USING INDEX orders_customer_id_idx (customer_id=?)
expression:
   SCAN TABLE orders
```

`SCAN` means read every row. `SEARCH ... USING INDEX` means descend the index. The last query shows the sargability trap: adding `+ 0` hides the column from the index.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| No index on a column | Fastest writes, no extra space | Every filter on it is a full scan | Column is never filtered, or the table is tiny |
| Single-column B-tree | Point and range lookups in a few page reads | One more structure per write, more space and cache | Selective filters or sorts on that column |
| Several single-column indexes | Each query shape has some help | Write cost grows per index; many go unused | Read-heavy tables with varied filters |
| Sequential scan on purpose | Cheap sequential I/O for large result sets | Reads everything | The query touches a large fraction of rows |

Failure modes to watch for:

- **Index bloat and cache pressure.** Indexes grow with dead entries and page splits. When the working set of indexes stops fitting in memory, lookups slow down for everyone.
- **Write slowdown after "just one more index".** Insert latency creeps up as indexes accumulate. The cost is easy to miss because no single index looks expensive.
- **Low-selectivity index that the planner ignores.** It costs writes and space and is never used. Lesson 12 shows how to find these.
- **A blocking build in production.** A plain `CREATE INDEX` on a big, busy table blocks writes for minutes. Use the concurrent form.

## Common mistakes

- **Indexing every column "just in case":** each index slows every write and takes cache space. Add indexes for real query shapes and check that they get used.
- **Expecting an index to speed up a query that reads most of the table:** the heap reads cost more than a sequential scan. Indexes help selective queries; for large reports, look at summary tables or a column store.
- **Wrapping the indexed column in a function or arithmetic:** `WHERE date(created_at) = ...` cannot use an index on `created_at`. Rewrite as a range on the bare column.
- **Counting cost in rows instead of pages:** 40 rows can cost 40 page reads if they are scattered, or 1 if they are together. Think in pages.

## In an interview

Indexes come up in almost every database or backend design question, often as "this query is slow, what do you do?" or "how would you look up users by email?"

A strong answer explains that a B-tree is a sorted, balanced tree of pages with high fan-out, so a lookup costs about one page read per level, usually 3 or 4. It separates the index walk from the table fetches, explains that the planner prefers a sequential scan when many rows match, and names the write and space cost of each index.

Likely follow-ups:

- **"Why is a B-tree better than a hash index for most columns?"** A B-tree supports ranges, prefix matches and ordered reads as well as equality. A hash index supports only equality.
- **"How many disk reads to find one row among a billion?"** With a fan-out of a few hundred, the tree is about 4 levels. Upper levels are cached, so a cold lookup is usually 1 or 2 reads plus the row fetch.
- **"Why not index every column?"** Each index adds work to every insert and many updates, adds WAL, and competes for memory. Unused indexes are pure cost.

## Practice

1. A table has 500 million rows. Index entries are about 25 bytes and a page holds 8 kB. Estimate the fan-out and the height of a B-tree on the key.

> [!TIP]
> **Answer:** 8,192 / 25 ≈ 327 entries per page, so call the fan-out about 300. 300³ = 27 million is too small and 300⁴ = 8.1 billion is enough, so the tree has 4 levels. A lookup reads 4 index pages, and the top 2 or 3 are usually cached.

2. A table has 50,000 pages and 5 million rows. A query matches 30,000 rows spread randomly. Using PostgreSQL's default costs (sequential page 1.0, random page 4.0), roughly compare an index scan with a sequential scan, ignoring CPU costs.

> [!TIP]
> **Answer:** Index scan: up to 30,000 random heap reads × 4 = about 120,000 units, plus a few index pages. Sequential scan: 50,000 × 1 = 50,000 units. The sequential scan is cheaper, so the planner should choose it, or a bitmap scan that reads each heap page once in order.

3. Which of these can use a B-tree index on `email`: `email = 'a@x.io'`, `email LIKE '%@x.io'`, `lower(email) = 'a@x.io'`, `email > 'm'`?

> [!TIP]
> **Answer:** `email = 'a@x.io'` and `email > 'm'` can. The suffix `LIKE` cannot, because matches are not contiguous in sort order. `lower(email)` cannot use an index on `email`; it needs an expression index on `lower(email)`.

## Recap

- An index is a sorted copy of some columns with pointers back to the rows. Count its cost in pages.
- A B-tree has a fan-out of hundreds, so 10 million rows need 3 levels and billions need 4.
- A lookup is a descent (one page per level, upper levels usually cached) plus one table page per matching row.
- Range scans descend once, then walk sorted leaves. They also serve `ORDER BY ... LIMIT` without a sort.
- Indexes help selective, sargable conditions. When many rows match, a sequential or bitmap scan is cheaper.
- Every index adds work to inserts and many updates, adds WAL, uses space and competes for cache.
- PostgreSQL stores tables as heaps; InnoDB and SQLite store rows in a primary key B-tree, so secondary lookups walk two trees.

## Further reading

- [PostgreSQL documentation: Indexes](https://www.postgresql.org/docs/current/indexes.html): index types, which operators each supports, and how indexes interact with `ORDER BY`.
- [PostgreSQL documentation: B-Tree Indexes](https://www.postgresql.org/docs/current/btree.html): the B-tree implementation, its operator classes and deduplication.
- [Use The Index, Luke](https://use-the-index-luke.com/): a free book on SQL indexing for developers, with examples across several databases.
- [SQLite: Query Planning](https://www.sqlite.org/queryplanner.html): a clear walk-through of how SQLite uses rowid tables and indexes.
- [MySQL Reference Manual: How MySQL Uses Indexes](https://dev.mysql.com/doc/refman/8.0/en/mysql-indexes.html): InnoDB clustered and secondary index behaviour.
