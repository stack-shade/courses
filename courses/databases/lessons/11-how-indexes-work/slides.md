---
title: "How indexes work"
subtitle: "Module 3: Indexes and query performance"
---

<!-- layout: title -->
# How indexes work
Find one row among millions in a handful of page reads.

???
This lesson opens the performance module. We look at what an index really is, how a B-tree finds a row, and what every index costs you on writes. Examples use PostgreSQL, with notes on SQLite and MySQL.

---

<!-- layout: numbers -->
# One customer, ten million orders
- **10 million** rows in `orders`
- **100,000 pages** of 8 kB, about 800 MB
- **40 rows** wanted for one customer
- **~44 pages** with an index instead of 100,000

???
Without an index, the database reads every page to find forty rows. With an index it reads about four index pages and about forty table pages. The numbers are illustrative, but this two-thousand-fold gap is why indexes exist.

---

<!-- layout: statement -->
# An index is a sorted copy of some columns, with pointers back to the rows
Like the index at the back of a textbook.

???
Hold on to this sentence. Because it is sorted, you can jump to a key. Because it has pointers, you still have to visit the table. Because it is a copy, every write has to update it.

---

<!-- layout: bullets -->
# Count cost in pages, not rows
- Databases read whole **pages**: 8 kB in PostgreSQL, 16 kB in InnoDB
- PostgreSQL tables are an unordered **heap** of pages
- Each row has a **TID**: page number plus slot
- An index stores `(key, TID)` pairs

???
One eighty-byte row costs a full page read. So the honest unit of query cost is pages. In PostgreSQL the index points at a heap page and slot, and a lookup ends with a visit to that page.

---

<!-- layout: compare -->
# Where the row lives
## PostgreSQL
- Table is a heap
- Index entry points at a TID
- Lookup: index walk, then one heap page
## InnoDB and SQLite
- Table is a B-tree on the primary key
- Secondary index stores the primary key
- Lookup: index walk, then a second tree walk

???
Engines differ in where the full row lives. In InnoDB and SQLite the row sits in the leaf of the primary key tree, so a secondary index lookup walks two trees. In exchange, a primary key lookup finds the whole row in one walk.

---

<!-- layout: diagram -->
# The shape of a B-tree
```mermaid
flowchart TD
    Root["Root: 20000 | 40000"] --> A["Internal: under 20000"]
    Root --> B["Internal: 20000 to 39999"]
    Root --> C["Internal: 40000 and up"]
    B --> L1["Leaf: 26000 to 32999"]
    B --> L2["Leaf: 33000 to 39999"]
    L1 --> L2
```
Upper pages hold separators. Leaves hold sorted keys and pointers.

???
Internal pages only say which child covers which key range. All real entries sit in the leaves, and the leaves link to their neighbours. Every leaf is at the same depth, so every lookup reads the same number of pages.

---

<!-- layout: numbers -->
# Fan-out keeps trees short
- **~300** entries per 8 kB page (illustrative)
- **3 levels** hold 27 million keys
- **4 levels** hold 8.1 billion keys
- **+1 read** going from 10 million to 1 billion rows

???
A bigint index entry is about twenty bytes, so a page holds a few hundred. With three hundred children per page, height grows very slowly. Ten million rows need three levels, and a billion rows need only four.

---

<!-- layout: anim -->
# Walking down the tree

```anim
{
  "type": "graph",
  "title": "Descent for customer_id = 48213",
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
    { "from": "l1", "to": "heap", "label": "TID" }
  ],
  "frames": [
    { "active": ["root"], "status": { "root": "read 1" }, "caption": "Read the root: 48213 is at least 40000, go right." },
    { "active": ["i2"], "edges": [["root", "i2"]], "status": { "i2": "read 2" }, "caption": "Read the internal page: below 49000, go left." },
    { "active": ["l1"], "edges": [["i2", "l1"]], "status": { "l1": "read 3" }, "caption": "Read the leaf and find the TID." },
    { "active": ["heap"], "edges": [["l1", "heap"]], "status": { "heap": "read 4" }, "caption": "Fetch the heap page: four reads in total." }
  ]
}
```

???
First we read the root and compare against its separators. Then one internal page, then the leaf, where a binary search finds the key and its TID. Last, we fetch the heap page. Four page reads, and the first two are almost always cached.

---

<!-- layout: anim -->
# Range scans walk the leaves

```anim
{
  "type": "array",
  "title": "Range scan for one day",
  "frames": [
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03"], "pointers": { "start": 2 }, "highlight": [2], "caption": "Descend once to the first 06-01 entry." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03"], "pointers": { "scan": 4 }, "done": [2, 3], "highlight": [4], "muted": [0, 1], "caption": "Walk right through adjacent matches." },
    { "values": ["05-30", "05-31", "06-01", "06-01", "06-01", "06-02", "06-03"], "pointers": { "stop": 5 }, "done": [2, 3, 4], "muted": [0, 1, 5, 6], "caption": "Stop at 06-02: three matches, one descent." }
  ]
}
```

???
A range scan descends once to the start of the range. Then it walks right along the sorted leaf, following links to the next leaf if needed. It stops at the first key past the range. The same trick serves ORDER BY with LIMIT without any sort.

---

<!-- layout: bullets -->
# What a B-tree can answer
- `=`, `<`, `>`, `BETWEEN`, `IN`, `IS NULL`
- `ORDER BY col LIMIT n` without a sort
- `LIKE 'abc%'` sometimes, depending on collation
- Not `LIKE '%abc'`, not `lower(col)`, not `col + 1`

???
A B-tree helps when the condition marks out a contiguous stretch of the sorted keys. Suffix matches and expressions on the column break that. We call a condition that can use the index sargable, and lesson fourteen is about keeping conditions that way.

---

<!-- layout: compare -->
# Index scan or sequential scan?
## 40 matching rows
- ~4 index pages + 40 random heap pages
- Under 200 cost units
- Index wins by far
## 200,000 matching rows (2%)
- Up to 200,000 random heap pages
- About 800,000 cost units
- Sequential scan of 100,000 pages wins

???
PostgreSQL by default treats a random page read as four times a sequential one. That is why the planner ignores your index when many rows match. In between, it can use a bitmap scan, which reads each heap page once in page order.

---

<!-- layout: diagram -->
# One insert, many writes
```mermaid
flowchart LR
    W["INSERT one row"] --> H["Heap page"]
    W --> I1["Primary key index"]
    W --> I2["customer_id index"]
    W --> I3["created_at index"]
    H --> WAL["WAL"]
    I2 --> WAL
```
Every index is updated in the same transaction.

???
An index is a copy, so every insert must add an entry to every index. Each of those is a descent, a leaf write, sometimes a page split, and more WAL. Read-heavy tables can afford many indexes; write-heavy tables cannot.

---

<!-- layout: bullets -->
# The hidden costs
- Every index slows every **INSERT**
- Indexing an updated column can block **HOT** updates
- Indexes take disk and **buffer cache**
- Plain `CREATE INDEX` blocks writes; use **CONCURRENTLY**

???
In PostgreSQL, an update that changes no indexed column can often skip the indexes entirely. Add an index on that column and you lose that. Big indexes also push other data out of memory. And building an index on a busy table needs the concurrent form.

---

<!-- layout: code -->
# See it in SQLite
```python
query = "SELECT * FROM orders WHERE customer_id = 42"
plan(query)   # SCAN TABLE orders
con.execute("CREATE INDEX orders_customer_id_idx"
            " ON orders (customer_id)")
plan(query)   # SEARCH TABLE orders USING INDEX
              #   orders_customer_id_idx (customer_id=?)
plan("SELECT * FROM orders"
     " WHERE customer_id + 0 = 42")   # SCAN TABLE orders
```

???
This is from the lesson's runnable script. Before the index, SQLite scans the whole table. After it, the plan says SEARCH using the index. Adding plus zero to the column hides it from the index, and we are back to a full scan.

---

<!-- layout: numbers -->
# Worked example: the customer page
- **100,000 → ~44** pages per query
- **3 levels**: 1 root, ~112 internal, ~33,334 leaves
- **2 indexes** now updated per insert instead of 1

???
Adding one index on customer ID cuts the page reads from a hundred thousand to about forty-four. The index is three levels deep. The price is one extra index update per insert, which at three hundred inserts a second is easily worth it.

---

<!-- layout: quiz -->
# A query matches 30% of a large table. What will PostgreSQL most likely do?
- Use the index, because indexes are always faster
- Use a sequential scan, because random heap reads would cost more (correct)
- Refuse to run without a covering index
- Rebuild the index first

???
With thirty percent of rows matching, following the index means a random heap read for most rows. A sequential scan reads each page once, in order, and is far cheaper. The planner chooses it on cost.

---

<!-- layout: recap -->
# Recap
- An index is a **sorted copy** with pointers back to rows
- High fan-out: **3 to 4 levels** even for billions of rows
- Lookup = descent + one table page per match
- Helps **selective, sargable** conditions and ordered reads
- Every index costs **writes, WAL, space and cache**

???
That is the core model of an index. Next lesson we design indexes on purpose: which columns go first in a composite index, and when covering, partial and expression indexes pay off.
