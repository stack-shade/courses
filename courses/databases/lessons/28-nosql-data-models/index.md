---
title: "NoSQL data models"
slug: "28-nosql-data-models"
number: 28
module: "scaling"
summary: "Document, key-value, wide-column and graph models, shown by modelling one bookshop four ways, starting from its access patterns."
objectives:
  - "Model the same data as documents, key-value pairs, wide-column rows and a graph"
  - "Design a schema from a written list of access patterns"
  - "Explain what you give up without joins, and how to pay for it"
prerequisites: ["06-data-modeling", "07-normalization-and-denormalization", "27-partitioning-and-sharding"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "Bigtable: A Distributed Storage System for Structured Data (OSDI 2006)"
    url: "https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/"
  - title: "MongoDB manual: Data Modeling"
    url: "https://www.mongodb.com/docs/manual/data-modeling/"
  - title: "Apache Cassandra documentation"
    url: "https://cassandra.apache.org/doc/latest/"
  - title: "Neo4j Cypher manual"
    url: "https://neo4j.com/docs/cypher-manual/current/"
---

## Why this matters

An online bookshop runs on a relational database. Its busiest page, "Your orders", shows a customer's 20 most recent orders with their books. Rendering it joins four tables: customers, orders, order items and products. At 5,000 page views per second that is fine on one well-indexed server.

Then the business wants three things. It wants to run in three regions with each region able to take writes during a network split. It wants to store 50 TB of order history. And it wants a "customers who bought this also bought" panel computed live on every product page.

The team hears that "NoSQL scales" and starts copying tables into a document store one-to-one. Six months later they have the same four tables as four collections, every page does four round trips instead of one join, and the also-bought panel times out.

The mistake was not the choice of database. It was modelling the *data* instead of the *access patterns*. Relational design starts from entities and normalises; you can ask any question later. Most NoSQL models make you choose the questions first and shape the data so each question is one cheap lookup. This lesson models one dataset four ways to show what that means.

## Mental model

Think of each data model as a different shape of container, each one fast for some questions and slow or impossible for others.

```mermaid
flowchart LR
    AP["Access patterns"] --> D{"Main shape of each read?"}
    D -->|"one aggregate by ID"| DOC["Document"]
    D -->|"one value by exact key"| KV["Key-value"]
    D -->|"a sorted range within a partition"| WC["Wide-column"]
    D -->|"multi-hop relationships"| G["Graph"]
    D -->|"ad hoc questions, joins"| REL["Relational"]
```

Notice the starting point. You do not pick a model and then pour data in. You list how the application reads and writes, with rough rates, and the list points to a model. Often it points to relational, which is a fine answer.

Here is the bookshop's list. Every model below must serve it.

| ID | Access pattern | Rate (illustrative) |
|---|---|---|
| AP1 | List a customer's 20 most recent orders, newest first | 5,000 reads/s |
| AP2 | Get one order with all its line items | 2,000 reads/s |
| AP3 | Get a product by ID | 20,000 reads/s |
| AP4 | Customers who bought this product also bought | 3,000 reads/s |
| AP5 | Place an order with 1 to 10 items | 300 writes/s |

The relational design, for comparison, is four normalised tables:

```mermaid
flowchart LR
    C[customers] -->|"1 to many"| O[orders]
    O -->|"1 to many"| OI[order_items]
    P[products] -->|"1 to many"| OI
```

Notice that each fact lives in exactly one place. A book's title is stored once, in `products`. The cost is that most pages need joins, and joins are what get hard when the tables live on different machines.

## Document model

A **document** is a self-contained record, usually JSON or a binary form of it, that can nest objects and arrays. A document store saves and loads whole documents by ID and can index fields inside them.

### Model the aggregate

The key question is what to **embed** and what to **reference**. Embed data that is read together, owned by the parent and bounded in size. Reference data that is shared, large or grows without limit.

An order and its line items are read together (AP2), belong to the order, and are bounded (at most 10 items). So embed them:

```json
{
  "_id": "ord_9001",
  "customer_id": "cus_42",
  "placed_at": "2026-11-28T10:15:00Z",
  "status": "shipped",
  "total_cents": 4598,
  "items": [
    { "product_id": "bk_17", "title": "Tidewater", "price_cents": 1999, "qty": 1 },
    { "product_id": "bk_88", "title": "Salt Roads", "price_cents": 2599, "qty": 1 }
  ]
}
```

Notice two choices. The title and price are *copied* into the order. That is not a mistake: the order should show the price the customer paid, even if the price changes later. The customer is *referenced* by ID, because a customer has unbounded orders and you do not want one ever-growing customer document.

Now the access patterns:

- **AP2** is one read by `_id`. No join.
- **AP1** needs an index on `(customer_id, placed_at descending)`, then reads 20 documents in one query.
- **AP3** is one read of a product document.
- **AP5** is one document insert, which is atomic on its own.
- **AP4** is hard. It needs to go from a product to orders to customers to other orders. A document store can do it with several queries or an aggregation pipeline, but it is not what the model is good at.

### When to reference instead

Embedding is not always right. Suppose reviews were embedded in each product document. A popular book could collect 40,000 reviews, the document would grow to megabytes, and every new review would rewrite it, while AP3 only needs the product's title, price and average rating. So reviews go in their own collection, with a `product_id` field and an index on it, and the product keeps a small summary: the review count, the average rating and perhaps the three newest reviews.

A useful test is to ask three questions of each child. Is it always read with the parent? Is it owned by only this parent? Does it have a small upper bound? Three yeses mean embed. Any no means reference, perhaps with a small embedded summary.

Document stores fit data that naturally forms aggregates, such as orders, user profiles, content items and product catalogues with varied attributes. Schemas are flexible, which helps when products have different fields, but "schema-less" really means the schema lives in your code. Old documents keep their old shape until you migrate them.

## Key-value model

A **key-value store** is a giant dictionary. You `PUT` a value under a key and `GET` it back. The store does not look inside the value. That simplicity is why key-value stores can be very fast and very easy to partition: the key alone decides the shard. The Dynamo paper describes a store of this kind, built around get and put on a key, replicated across nodes with consistent hashing.

### Model the keys

Since the store cannot search values, every access pattern becomes a key you can compute:

```text
# pseudocode: key layout for the bookshop
order:ord_9001            -> the whole order, serialised (AP2)
product:bk_17             -> the product, serialised (AP3)
customer:cus_42:orders    -> list of the 20 newest order IDs (AP1)
alsobought:bk_17          -> top 10 related product IDs, precomputed (AP4)
```

- **AP2 and AP3** are single `GET`s, often under a millisecond.
- **AP1** is a `GET` of the ID list, then 20 more `GET`s, which many stores can batch into one call.
- **AP5** writes the order, then updates the customer's list. Those are two keys, so unless the store offers multi-key transactions, a crash between them leaves the list missing the order. You make the list repairable, for example by rebuilding it from orders.
- **AP4** is a precomputed value that a batch job rewrites nightly. It is fast to read but up to a day stale.

### Sort keys and single-table design

Many key-value stores add one feature that changes how you model: a two-part key. The first part, the **partition key**, picks the shard. The second, a **sort key**, orders items inside it, so you can read a range. With that, AP1 needs no separate list. Store each order under partition `CUSTOMER#cus_42` with sort key `ORDER#2026-11-28#ord_9001`, and "the 20 newest" becomes one range read in descending order.

Taken further, this becomes **single-table design**: several entity types share one table, and their keys are shaped so that each access pattern is one range read. It is efficient and hard to read, and changing an access pattern later often means rewriting keys. It is the same idea as the wide-column model below.

The pattern is clear: **you maintain every index yourself**. Each new question means a new key family and new code to keep it in sync. Key-value stores fit caches, sessions, shopping carts, feature flags and any data you always fetch by one known key.

## Wide-column model

A **wide-column** store, in the style of Bigtable and Cassandra, organises data into partitions. Each partition holds many rows sorted by a **clustering key**. The Bigtable paper describes its data model as a sparse, sorted map indexed by row key, column key and timestamp. In practice you get two operations that are cheap: find a partition by its key, and read a sorted slice of rows inside it.

### One table per query

The rule is to design one table for each query, with the partition key equal to what the query filters on and the clustering key equal to how it sorts. For AP1, in Cassandra's CQL:

```sql
CREATE TABLE orders_by_customer (
  customer_id text,
  placed_at   timestamp,
  order_id    text,
  status      text,
  total_cents int,
  PRIMARY KEY ((customer_id), placed_at, order_id)
) WITH CLUSTERING ORDER BY (placed_at DESC, order_id ASC);

SELECT * FROM orders_by_customer WHERE customer_id = 'cus_42' LIMIT 20;
```

```mermaid
flowchart LR
    Q["customer_id = cus_42"] --> PK["Partition cus_42"]
    PK --> R1["2026-11-28 ord_9001"]
    R1 --> R2["2026-10-02 ord_8410"]
    R2 --> R3["2026-07-19 ord_7002"]
    R3 --> R4["... older orders"]
```

Notice that the rows inside the partition are already stored newest first. Reading the first 20 is one sequential read from one replica set, regardless of how many customers exist.

AP2 gets its own table, `items_by_order`, partitioned by `order_id` with one row per line item. AP3 is a `products` table keyed by product ID. AP5 writes to both order tables. Cassandra offers logged batches to make sure that both writes eventually apply, but not isolation between them.

Wide-column stores fit high write rates, time-ordered data per entity, and very large datasets spread over many nodes. They sit on LSM trees (lesson 23), so writes are cheap appends. They punish queries you did not design for: filtering on a non-key column either is not allowed or scans everything.

> [!WARNING]
> Watch partition size. A business customer with 200,000 orders makes one partition of hundreds of megabytes, which is slow to read, repair and compact. Add a time bucket to the partition key, such as `((customer_id, year), placed_at, order_id)`, to cap it.

## Graph model

A **graph database** stores **nodes** (things) and **edges** (relationships), and both can have properties. Its strength is following relationships many hops deep. Each node keeps track of its own edges, so moving from a node to its neighbours does not need a join over a whole table.

### Model the relationships

The bookshop becomes `(Customer)-[:PLACED]->(Order)-[:CONTAINS]->(Product)`:

```mermaid
flowchart LR
    C1((Ana)) -->|"PLACED"| O1((Order 1))
    O1 -->|"CONTAINS"| B1((Tidewater))
    O1 -->|"CONTAINS"| B2((Salt Roads))
    C2((Ben)) -->|"PLACED"| O2((Order 2))
    O2 -->|"CONTAINS"| B1
    O2 -->|"CONTAINS"| B3((Night Ferry))
```

Notice that "also bought" is a path: from a book, back to orders that contain it, back to the customers who placed them, forward to their other orders and the books inside. In Cypher, a common graph query language:

```cypher
MATCH (p:Product {id: 'bk_17'})<-[:CONTAINS]-(:Order)<-[:PLACED]-(c:Customer),
      (c)-[:PLACED]->(:Order)-[:CONTAINS]->(other:Product)
WHERE other <> p
RETURN other.id AS product, count(DISTINCT c) AS buyers
ORDER BY buyers DESC
LIMIT 5;
```

The same query in SQL needs four joins, including a self-join of `orders` on `customer_id`. It works, but cost grows with each hop, and three- or four-hop questions get slow and hard to read.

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
    { "from": "o1", "to": "b1", "label": "CONTAINS" },
    { "from": "o2", "to": "b1", "label": "CONTAINS" },
    { "from": "ana", "to": "o1", "label": "PLACED" },
    { "from": "ben", "to": "o2", "label": "PLACED" },
    { "from": "ana", "to": "o3", "label": "PLACED" },
    { "from": "ben", "to": "o4", "label": "PLACED" },
    { "from": "o3", "to": "b2", "label": "CONTAINS" },
    { "from": "o4", "to": "b2", "label": "CONTAINS" },
    { "from": "o4", "to": "b3", "label": "CONTAINS" }
  ],
  "frames": [
    { "active": ["b1"], "caption": "Start at the book Tidewater." },
    { "active": ["b1", "o1", "o2"], "edges": [["o1", "b1"], ["o2", "b1"]], "caption": "Follow CONTAINS edges backwards to the two orders that include it." },
    { "active": ["o1", "o2", "ana", "ben"], "edges": [["ana", "o1"], ["ben", "o2"]], "caption": "Follow PLACED edges back to the buyers: Ana and Ben." },
    { "active": ["ana", "ben", "o3", "o4"], "edges": [["ana", "o3"], ["ben", "o4"]], "caption": "Follow each buyer's other orders." },
    { "active": ["o3", "o4", "b2", "b3"], "edges": [["o3", "b2"], ["o4", "b2"], ["o4", "b3"]], "status": { "b2": "2 buyers", "b3": "1 buyer" }, "caption": "Count distinct buyers per book: Salt Roads 2, Night Ferry 1." }
  ]
}
```

Notice that each step touches only the neighbours of the current nodes, not the whole orders table. The work depends on how many edges you follow, not on the size of the database. That is the graph model's advantage, and also its risk: a book bought by a million customers makes the second hop huge, so real queries cap the fan-out or sample it.

For AP1, AP2, AP3 and AP5 a graph database works but offers no advantage, and graph databases are generally harder to partition across many machines than the other three models. Graphs fit fraud rings, recommendations, access-control hierarchies, network topologies and knowledge graphs.

## Worked example

The bookshop decides. Assumptions (illustrative): 2 million customers, an average of 30 orders each, 3 items per order, about 1 KB per order row and 300 bytes per line item.

**Step 1: size the data.** 2,000,000 × 30 = 60 million orders. Orders: 60 M × 1 KB = 60 GB. Line items: 180 M × 300 B = 54 GB. About 114 GB in total, before indexes and replication. That fits one relational server comfortably. The 50 TB plan was for ten years of growth and logs, not for orders.

**Step 2: score each model against the access patterns.**

```anim
{
  "type": "table",
  "title": "How each model serves the bookshop",
  "columns": ["Pattern", "Document", "Key-value", "Wide-column", "Graph"],
  "frames": [
    { "rows": [["AP2 order + items", "1 read", "1 GET", "1 partition", "1 hop"]], "caption": "Fetching one order is easy in every model." },
    { "rows": [["AP2 order + items", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent orders", "index query", "list + 20 GETs", "1 slice", "1 hop"]], "highlight": [[1, 3]], "caption": "Recent orders is a single sorted slice in wide-column." },
    { "rows": [["AP2 order + items", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent orders", "index query", "list + 20 GETs", "1 slice", "1 hop"], ["AP4 also bought", "pipeline", "precomputed", "precomputed", "3-hop query"]], "highlight": [[2, 4]], "caption": "Also-bought is a live query only in the graph model." },
    { "rows": [["AP2 order + items", "1 read", "1 GET", "1 partition", "1 hop"], ["AP1 recent orders", "index query", "list + 20 GETs", "1 slice", "1 hop"], ["AP4 also bought", "pipeline", "precomputed", "precomputed", "3-hop query"], ["AP5 place order", "1 insert", "2 keys", "2 tables", "many edges"]], "highlight": [[3, 1]], "caption": "Placing an order is one atomic insert only in the document model." }
  ]
}
```

Notice that no column wins every row. Each model makes some patterns trivial and pushes others into precomputation.

**Step 3: decide.** The team keeps PostgreSQL as the source of truth, because the data fits, transactions matter for AP5, and analysts need ad hoc queries. It stores each order's items as a `jsonb` column next to normalised columns for fields it filters on, which gives the document model's single-read AP2 inside a relational database. For AP4 it runs a nightly job that writes the top 10 related books per product into a key-value cache, served at 3,000 reads/s with sub-millisecond reads. A live graph query would give fresher results, but nobody needs a recommendation that is accurate to the second.

**Step 4: write down the exit.** If order history ever outgrows one server, AP1 maps cleanly to a wide-column table partitioned by `(customer_id, year)`. Because the access patterns are written down, that migration is a known design, not a rewrite.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Relational | Ad hoc queries, joins, constraints, transactions | Harder to scale writes across machines | Default; complex or changing queries |
| Document | One read per aggregate, flexible fields | Cross-document queries and duplication | Data forms clear aggregates |
| Key-value | Fastest lookups, trivial partitioning | You build every index yourself | Always fetched by one known key |
| Wide-column | Huge write rates, sorted slices, scale-out | One table per query, no ad hoc filters | High-volume, per-entity time-ordered data |
| Graph | Multi-hop queries stay cheap | Harder to partition; little gain on simple lookups | Relationships are the main question |

What you give up without joins, and how you pay for it:

- **Duplication.** A book title copied into thousands of orders must be updated in all of them if it is truly mutable. Copy only values that are snapshots by nature, or accept a background job to fix copies.
- **New questions need new tables.** A new access pattern means a new table or index and a backfill.
- **Integrity checks move to code.** There are usually no foreign keys, so orphaned references are possible.
- **Joins move to the application.** Doing them in code with one query per row is the N+1 problem from lesson 14, now over the network.

## Common mistakes

- **Copying relational tables one-to-one into a NoSQL store:** you get joins in application code with none of the database's help. Start from access patterns instead.
- **Not writing down access patterns:** the model fits today's pages and breaks on the next feature. Keep a numbered list with rates, and review it with every new feature.
- **Embedding unbounded arrays:** a document holding every comment or every order grows until it hits size limits and every update rewrites it. Embed only bounded data.
- **Ignoring partition size in wide-column stores:** one huge customer makes one huge, slow partition. Add a time bucket to the partition key.
- **Using a graph database for simple lookups:** you pay for flexibility you do not use. Use it when multi-hop queries are central.
- **Treating "schema-less" as "no schema":** documents drift into several shapes that every reader must handle. Version your documents and validate on write.

## In an interview

The question is often "SQL or NoSQL for this system?" A weak answer picks by reputation. A strong answer lists the access patterns with rates, sizes the data, and shows which model makes the hot patterns single lookups. It names what is given up (joins, ad hoc queries, sometimes multi-item transactions) and how the design compensates (denormalised copies, precomputed views, a separate analytics store).

Likely follow-ups:

- **"How do you handle a new query you did not plan for?"** Add a new table or index keyed for it and backfill it from the source of truth, or answer it from an analytics copy.
- **"How do you keep denormalised copies in sync?"** Write them in the same transaction or batch when possible, otherwise update them asynchronously from a change stream and reconcile periodically.
- **"When would you pick a graph database?"** When the main questions are multi-hop paths, such as fraud rings or recommendations, and the graph fits the store's partitioning limits.

## Practice

1. A social app's main read is "the 50 newest posts by a user", at 40,000 reads/s, across 500 million posts. Design a wide-column table for it.

> [!TIP]
> **Answer:** Partition by user (plus a month bucket for heavy posters), cluster by post time descending: `PRIMARY KEY ((user_id, month), posted_at, post_id)` with `CLUSTERING ORDER BY (posted_at DESC, post_id ASC)`. Each read is one sorted slice of one partition, usually the current month.

2. A team stores each user document with an embedded array of every login event. After a year, some documents are several megabytes and updates are slow. What went wrong, and what is the fix?

> [!TIP]
> **Answer:** They embedded an unbounded, growing array, so every login rewrites a large document. Move login events to their own collection or a time-series store, referenced by user ID, and keep at most a small "last 5 logins" summary embedded.

3. In the bookshop's key-value design, a crash between writing `order:ord_9001` and appending to `customer:cus_42:orders` leaves the order missing from the list. Give two ways to deal with it.

> [!TIP]
> **Answer:** Use a store that supports multi-key transactions for these two keys, or make the list derived data: rebuild or repair it from the orders (for example, a periodic job that re-reads the customer's orders), and write the order first so the list is never ahead of the data.

## Recap

- Start from a numbered list of access patterns with rates, not from the entities.
- Document stores serve one aggregate per read; embed bounded, owned data and reference the rest.
- Key-value stores are the fastest lookups, but you maintain every index yourself.
- Wide-column stores serve sorted slices within a partition; design one table per query and cap partition size.
- Graph stores make multi-hop queries cheap and simple lookups no better.
- Without joins you pay with duplication, extra tables per question, and integrity checks in code.
- Relational is still a strong default when the data fits and the questions change.

## Further reading

- [Dynamo (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): a key-value store designed around get and put, availability and consistent hashing.
- [Bigtable (OSDI 2006)](https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/): the sorted, sparse map that defined the wide-column model.
- [MongoDB manual: Data Modeling](https://www.mongodb.com/docs/manual/data-modeling/): one document store's guidance on embedding versus referencing.
- [Apache Cassandra documentation](https://cassandra.apache.org/doc/latest/): partition keys, clustering columns and query-first table design.
- [Neo4j Cypher manual](https://neo4j.com/docs/cypher-manual/current/): pattern matching over nodes and relationships.
