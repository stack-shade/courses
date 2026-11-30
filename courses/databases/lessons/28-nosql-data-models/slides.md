---
title: "NoSQL data models"
subtitle: "Module 6: Scaling and beyond SQL"
---

<!-- layout: title -->
# NoSQL data models
One bookshop, modelled four ways, starting from how it is read.

???
Today we take one dataset, an online bookshop, and model it as documents, key-value pairs, wide-column rows and a graph. The point is not which model is best. It is learning to start from access patterns.

---

<!-- layout: statement -->
# Model the access patterns, not the entities
Relational lets you ask anything later. Most NoSQL models make you choose the questions first.

???
A team that copies its four relational tables into four collections ends up doing joins in application code. The fix is to write down how the application reads and writes, with rates, and shape the data so each hot question is one cheap lookup.

---

<!-- layout: bullets -->
# The bookshop's access patterns
- **AP1** a customer's 20 newest orders: 5,000/s
- **AP2** one order with its items: 2,000/s
- **AP3** a product by ID: 20,000/s
- **AP4** also bought: 3,000/s
- **AP5** place an order: 300 writes/s

???
These rates are illustrative, but the list is the real design input. Every model we look at has to serve all five. Keep an eye on AP4, because it is the one that separates the models most.

---

<!-- layout: diagram -->
# Which shape does each read have?
```mermaid
flowchart LR
    AP["Access patterns"] --> D{"Main read shape?"}
    D -->|"aggregate by ID"| DOC["Document"]
    D -->|"value by exact key"| KV["Key-value"]
    D -->|"sorted slice"| WC["Wide-column"]
    D -->|"multi-hop"| G["Graph"]
    D -->|"ad hoc"| REL["Relational"]
```
Often the answer is still relational.

???
Look at the shape of the main reads. Whole aggregates point to documents, exact keys to key-value, sorted ranges inside a partition to wide-column, and paths through relationships to graphs. If the questions change often, relational remains a strong default.

---

<!-- layout: code -->
# Document: embed the order's items
```json
{
  "_id": "ord_9001",
  "customer_id": "cus_42",
  "placed_at": "2026-11-28T10:15:00Z",
  "items": [
    { "product_id": "bk_17", "title": "Tidewater",
      "price_cents": 1999, "qty": 1 }
  ]
}
```

???
Line items are read with the order, owned by it and bounded, so they are embedded. The title and price are copied on purpose, as a snapshot of what the customer paid. The customer is referenced by ID, because a customer's orders grow without limit.

---

<!-- layout: compare -->
# Embed or reference?
## Embed when
- Always read with the parent
- Owned by one parent
- Small upper bound
## Reference when
- Shared by many parents
- Grows without limit
- Read on its own

???
Ask three questions of each child. Is it always read with the parent, owned only by this parent, and bounded? Three yeses mean embed. Reviews on a popular book fail the bound test, so they get their own collection with a small summary on the product.

---

<!-- layout: code -->
# Key-value: every index is a key you maintain
```text
# pseudocode: key layout
order:ord_9001          -> whole order        (AP2)
product:bk_17           -> whole product      (AP3)
customer:cus_42:orders  -> 20 newest IDs      (AP1)
alsobought:bk_17        -> top 10, nightly    (AP4)
```

???
The store cannot look inside values, so each question becomes a key you can compute. Lookups are very fast and partitioning is trivial. But placing an order now touches two keys, and every new question means a new key family to keep in sync.

---

<!-- layout: code -->
# Wide-column: one table per query
```sql
CREATE TABLE orders_by_customer (
  customer_id text,
  placed_at   timestamp,
  order_id    text,
  total_cents int,
  PRIMARY KEY ((customer_id), placed_at, order_id)
) WITH CLUSTERING ORDER BY (placed_at DESC, order_id ASC);

SELECT * FROM orders_by_customer
WHERE customer_id = 'cus_42' LIMIT 20;
```

???
The partition key is what the query filters on, and the clustering key is how it sorts. Rows inside the partition are stored newest first, so AP1 is one sorted slice. Watch partition size: add a year bucket for customers with huge histories.

---

<!-- layout: diagram -->
# Graph: relationships are first-class
```mermaid
flowchart LR
    A((Ana)) -->|"PLACED"| O1((Order 1))
    O1 -->|"CONTAINS"| B1((Tidewater))
    B((Ben)) -->|"PLACED"| O2((Order 2))
    O2 -->|"CONTAINS"| B1
    O2 -->|"CONTAINS"| B3((Night Ferry))
```
Also-bought is a path through this graph.

???
Customers place orders and orders contain products. Going from a book to its buyers to their other books is a path. In SQL that path needs four joins, including a self-join, and gets harder with every extra hop.

---

<!-- layout: anim -->
# Walking the also-bought path

```anim
{
  "type": "graph",
  "title": "Customers who bought Tidewater also bought",
  "nodes": [
    { "id": "b1", "label": "Tidewater", "col": 0, "row": 2 },
    { "id": "o1", "label": "Order 1", "col": 1, "row": 1 },
    { "id": "o2", "label": "Order 2", "col": 1, "row": 3 },
    { "id": "ana", "label": "Ana", "col": 2, "row": 1 },
    { "id": "ben", "label": "Ben", "col": 2, "row": 3 },
    { "id": "o3", "label": "Order 3", "col": 3, "row": 1 },
    { "id": "o4", "label": "Order 4", "col": 3, "row": 3 },
    { "id": "b2", "label": "Salt Roads", "col": 5, "row": 1 },
    { "id": "b3", "label": "Night Ferry", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "o1", "to": "b1" },
    { "from": "o2", "to": "b1" },
    { "from": "ana", "to": "o1" },
    { "from": "ben", "to": "o2" },
    { "from": "ana", "to": "o3" },
    { "from": "ben", "to": "o4" },
    { "from": "o3", "to": "b2" },
    { "from": "o4", "to": "b2" },
    { "from": "o4", "to": "b3" }
  ],
  "frames": [
    { "active": ["b1"], "caption": "Start at Tidewater." },
    { "active": ["b1", "o1", "o2"], "edges": [["o1", "b1"], ["o2", "b1"]], "caption": "Back to the two orders that contain it." },
    { "active": ["ana", "ben"], "edges": [["ana", "o1"], ["ben", "o2"]], "caption": "Back to the buyers, Ana and Ben." },
    { "active": ["o3", "o4"], "edges": [["ana", "o3"], ["ben", "o4"]], "caption": "Forward to their other orders." },
    { "active": ["b2", "b3"], "edges": [["o3", "b2"], ["o4", "b2"], ["o4", "b3"]], "status": { "b2": "2 buyers", "b3": "1 buyer" }, "caption": "Salt Roads has 2 buyers, Night Ferry 1." }
  ]
}
```

???
Start at the book. Follow contains edges back to the orders, placed edges back to the buyers, then forward to their other orders and the books inside. Count distinct buyers per book. Each step touches only neighbours, so the work depends on edges followed, not on the size of the database.

---

<!-- layout: anim -->
# No model wins every pattern

```anim
{
  "type": "table",
  "title": "How each model serves the bookshop",
  "columns": ["Pattern", "Document", "Key-value", "Wide-column", "Graph"],
  "frames": [
    { "rows": [["AP2 order", "1 read", "1 GET", "1 partition", "1 hop"]], "caption": "One order is easy everywhere." },
    { "rows": [["AP2 order", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent", "index query", "list + 20 GETs", "1 slice", "1 hop"]], "highlight": [[1, 3]], "caption": "Recent orders is one slice in wide-column." },
    { "rows": [["AP2 order", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent", "index query", "list + 20 GETs", "1 slice", "1 hop"], ["AP4 also bought", "pipeline", "precomputed", "precomputed", "3-hop query"]], "highlight": [[2, 4]], "caption": "Also-bought is live only in the graph." },
    { "rows": [["AP2 order", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent", "index query", "list + 20 GETs", "1 slice", "1 hop"], ["AP4 also bought", "pipeline", "precomputed", "precomputed", "3-hop query"], ["AP5 place order", "1 insert", "2 keys", "2 tables", "many edges"]], "highlight": [[3, 1]], "caption": "Placing an order is one atomic insert in documents." }
  ]
}
```

???
Fetching one order is easy in every model. Recent orders is a single sorted slice in wide-column. Also-bought is a live query only in the graph; elsewhere it is precomputed. Placing an order is one atomic insert only in the document model. Every model pushes some pattern into extra work.

---

<!-- layout: numbers -->
# Worked example: size first
- **60 million** orders at 1 KB: **60 GB**
- **180 million** line items at 300 B: **54 GB**
- **~114 GB** total fits one relational server

???
Before switching models, size the data. The bookshop's orders fit comfortably on one server, so it keeps PostgreSQL with items in a jsonb column, and serves also-bought from a nightly precomputed key-value cache.

---

<!-- layout: bullets -->
# What you give up without joins
- **Duplication**: copies must be kept in sync
- **New questions** need new tables and backfills
- **Integrity** checks move into application code
- **Joins in code** risk N+1 round trips

???
Each model buys speed on its chosen patterns by giving up general queries. You pay with copies of data, extra tables, code that checks references, and sometimes many round trips. Plan for each of these explicitly.

---

<!-- layout: quiz -->
# A user document embeds every login event. What goes wrong?
- Nothing, documents are schema-less
- The array grows without bound and every login rewrites a big document (correct)
- Logins cannot be stored as JSON
- Document stores forbid arrays

???
Embedding works only for bounded data. An ever-growing array makes the document large and every update expensive. Move the events to their own collection or a time-series store and keep a small summary embedded.

---

<!-- layout: recap -->
# Recap
- Start from numbered access patterns with rates
- Documents: one aggregate per read; embed bounded data
- Key-value: fastest lookups, you maintain every index
- Wide-column: one table per query, cap partition size
- Graph: cheap multi-hop queries
- Relational is still a strong default

???
Every model is fast for the questions it was shaped for. Next lesson we look at specialised stores: search engines, time-series databases and vector databases.
