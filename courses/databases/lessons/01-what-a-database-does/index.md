---
title: "What a database does"
slug: "01-what-a-database-does"
number: 1
module: "sql"
summary: "Durability, concurrency, queries and integrity: what you get from a database that files cannot give you."
objectives:
  - "Explain what a database adds over plain files"
  - "Describe the parts of a database system and how a query moves through them"
  - "Name the main families of databases and what each is good at"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Architectural Fundamentals"
    url: "https://www.postgresql.org/docs/current/tutorial-arch.html"
  - title: "PostgreSQL documentation: Write-Ahead Logging (WAL)"
    url: "https://www.postgresql.org/docs/current/wal-intro.html"
  - title: "SQLite: Appropriate Uses For SQLite"
    url: "https://www.sqlite.org/whentouse.html"
  - title: "SQLite: Atomic Commit In SQLite"
    url: "https://www.sqlite.org/atomiccommit.html"
  - title: "E. F. Codd, A Relational Model of Data for Large Shared Data Banks (CACM, 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "CMU 15-445/645 Database Systems (course page)"
    url: "https://15445.courses.cs.cmu.edu/"
---

## Why this matters

Picture a small online shop that starts with three CSV files: `customers.csv`, `products.csv` and `orders.csv`. The web app appends a line to `orders.csv` for each sale. It works on day one.

Then the shop grows. Here is what goes wrong, with illustrative numbers:

- **Lost writes.** Two web workers handle checkouts at the same moment. Each reads the stock count for the rug (3), subtracts one, and writes the file back. Both write 2. You sold two rugs and recorded one sale's worth of stock change. Nothing crashed and nothing logged an error.
- **Torn writes.** The power fails while a worker is rewriting `products.csv`. On restart the file is half old and half new, or cut off mid-line. There is no "last good version" unless you built one.
- **Slow questions.** After two years the orders file holds 2,000,000 lines of about 150 bytes each: 300 MB. "Show Ben's orders" has to read all 300 MB, because nothing tells the app where Ben's lines are. At an assumed 500 MB/s read speed that is 0.6 s per lookup. Fifty customers checking their order history each second would need 30 s of reading per second.
- **Bad data.** A bug writes `quantity = -3`. Another writes an order for customer 9,412, who does not exist. The file accepts both.

Each of these can be fixed in application code: file locks, temporary files and renames, hand-built index files, validation everywhere. A database is that code, written once, tested for decades, and shared by every program that touches the data.

## Mental model

Think of a database as a **librarian who owns the shelves**. You never walk into the stacks yourself. You hand the librarian a request slip ("all orders for customer 2, newest first"). The librarian decides how to find the books, makes sure two people do not take the last copy at once, writes every loan in a ledger before handing anything over, and refuses slips that break the library's rules.

```mermaid
flowchart LR
    A[Your app] -->|"SQL request"| L[Database server]
    B[Another app] -->|"SQL request"| L
    L --> R{"Rules OK?"}
    R -->|yes| W[Write the log first]
    W --> D[(Data files)]
    R -->|no| E[Error back to the app]
    L -->|"result rows"| A
```

Notice that apps never touch the data files directly. Every read and write goes through one gatekeeper. That single path is what makes the four guarantees below possible: the gatekeeper can order concurrent writers, log changes before applying them, pick a fast way to answer, and check every rule.

In 1970 Edgar Codd described a further benefit he called **data independence**: programs should describe *what* data they want, not *how* it is stored. If the storage layout changes (a new index, a different file format), the programs keep working. SQL, the language most databases speak, is built on that idea.

## The four things files do not give you

### Durability: a commit survives a crash

**Durability** means that once the database says "committed", the change survives a process crash, an operating system crash or a power cut.

Most databases do this with a **write-ahead log (WAL)**. Before changing a data page, the database appends a description of the change to a sequential log file, then asks the operating system to flush that log to stable storage with a call such as `fsync`. Only then does it report success. If the machine dies, the database replays the log on restart and redoes any committed change that had not reached the data files yet.

Why log first, instead of writing the data directly? Two reasons. Appending to one file is sequential and cheap, while the data pages for one transaction may be scattered across many files. And a log record is small, so the database can flush it on every commit without rewriting whole pages. PostgreSQL works this way. SQLite uses a rollback journal by default and offers a WAL mode as an option. Lesson 20 covers the details.

### Concurrency: many users, one consistent answer

The lost-write story above is called a **lost update**: two read-modify-write cycles interleave and one overwrites the other.

```anim
{
  "type": "sequence",
  "title": "Two workers update the same CSV file",
  "participants": ["Worker A", "products.csv", "Worker B"],
  "messages": [
    { "from": "Worker A", "to": "products.csv", "label": "read rug stock = 3", "caption": "Worker A reads the rug's stock: 3." },
    { "from": "Worker B", "to": "products.csv", "label": "read rug stock = 3", "caption": "Worker B reads the same line before A writes." },
    { "from": "Worker A", "to": "products.csv", "label": "write stock = 2", "caption": "Worker A sells one rug and writes 2." },
    { "from": "Worker B", "to": "products.csv", "label": "write stock = 2", "caption": "Worker B also writes 2, erasing A's change." },
    { "from": "products.csv", "to": "products.csv", "label": "stock = 2, but 2 rugs sold", "caption": "Two sales, one decrement: the file now overstates stock by one." }
  ]
}
```

Notice that each worker did the right thing on its own. The bug only exists in the interleaving, which is why it is rare in testing and common in production.

A database groups work into **transactions**: units that either happen completely or not at all, and that are isolated from each other. With a transaction, or with a single statement such as `UPDATE products SET stock = stock - 1 WHERE product_id = 4`, the database makes the second writer wait for, or build on, the first. Module 4 covers how: locks, isolation levels and multi-version concurrency control.

### Queries: say what you want, not how to get it

With files, every question is a loop you write. With a database you write a **declarative** query:

```sql
SELECT order_id, order_date
FROM orders
WHERE customer_id = 2
ORDER BY order_date DESC;
```

The database's **query planner** decides how to run it. If an **index** on `orders(customer_id)` exists, it jumps to customer 2's rows in a few page reads instead of scanning 300 MB. If you add the index next year, this query does not change. That is data independence in practice. Module 3 covers indexes and plans.

### Integrity: rules the data cannot break

A database lets you declare rules once, next to the data:

- `quantity integer NOT NULL CHECK (quantity > 0)` rejects `-3`.
- `customer_id integer REFERENCES customers (customer_id)` rejects an order for a customer who does not exist.
- `email text UNIQUE` rejects a second account with the same address.

Every program that writes to the table, including the one written in a hurry next year, is held to these rules. Lesson 5 covers constraints in depth.

| Problem | With plain files | With a database |
|---|---|---|
| Crash mid-write | Torn or half-written file | WAL replay restores every committed change |
| Two writers at once | Lost updates unless you add locking | Transactions and isolation |
| Find one customer's orders | Read the whole file | Planner uses an index, a few page reads |
| Invalid values | Accepted silently | Rejected by constraints with an error |
| Who may read what | File permissions only | Per-table and per-row privileges |

## Inside a database system

A relational database is a stack of components. Names differ between products, but the shape is similar. Here is the path of the `SELECT` above in a client-server database such as PostgreSQL:

```mermaid
flowchart TD
    C[Client connection] --> P[Parser]
    P --> AN["Analyzer and rewriter"]
    AN --> PL["Planner / optimizer"]
    PL --> EX[Executor]
    EX --> AM["Access methods: table and index scans"]
    AM --> BP[Buffer pool in memory]
    BP --> DF[(Data files)]
    EX --> TM["Transaction and lock manager"]
    TM --> WAL[(Write-ahead log)]
```

Notice the split between the top half, which decides *what* to do, and the bottom half, which moves pages between disk and memory.

- **Parser.** Turns SQL text into a syntax tree. A typo fails here.
- **Analyzer and rewriter.** Looks up table and column names in the **system catalog** (the database's own tables that describe your tables) and expands views. A misspelled column fails here.
- **Planner or optimizer.** Considers different ways to run the query (which index, which join order, which join algorithm) and estimates the cost of each using statistics about the data. It picks the cheapest plan.
- **Executor.** Runs the plan, pulling rows through a tree of operators such as scans, joins, sorts and aggregates.
- **Access methods.** Know how to read a table (a heap of rows) or an index (usually a B-tree).
- **Buffer pool.** A cache of fixed-size **pages** in memory. PostgreSQL's default page size is 8 KB. Reads hit the cache when they can; changed pages are written back later.
- **Transaction and lock manager, and the WAL.** Track which transaction can see and change what, and log every change before it is applied.

```anim
{
  "type": "graph",
  "title": "A SELECT travels through the engine",
  "nodes": [
    { "id": "app", "label": "App", "col": 0, "row": 2 },
    { "id": "parse", "label": "Parser", "col": 1, "row": 2 },
    { "id": "plan", "label": "Planner", "col": 2, "row": 2 },
    { "id": "exec", "label": "Executor", "col": 3, "row": 2 },
    { "id": "buf", "label": "Buffer pool", "col": 4, "row": 2 },
    { "id": "disk", "label": "Data files", "col": 5, "row": 2 },
    { "id": "cat", "label": "Catalog", "col": 2, "row": 0 }
  ],
  "edges": [
    { "from": "app", "to": "parse", "label": "SQL" },
    { "from": "parse", "to": "plan", "label": "tree" },
    { "from": "plan", "to": "cat", "label": "stats" },
    { "from": "plan", "to": "exec", "label": "plan" },
    { "from": "exec", "to": "buf", "label": "pages" },
    { "from": "buf", "to": "disk", "label": "miss" },
    { "from": "exec", "to": "app", "label": "rows" }
  ],
  "frames": [
    { "active": ["app", "parse"], "edges": [["app", "parse"]], "caption": "The app sends SQL text; the parser builds a syntax tree." },
    { "active": ["plan", "cat"], "edges": [["parse", "plan"], ["plan", "cat"]], "caption": "The planner reads catalog statistics to cost each possible plan." },
    { "active": ["plan", "exec"], "edges": [["plan", "exec"]], "status": { "plan": "index scan" }, "caption": "It picks the cheapest plan, here an index scan, and hands it on." },
    { "active": ["exec", "buf"], "edges": [["exec", "buf"]], "status": { "buf": "hit" }, "caption": "The executor asks for pages; most are already cached in memory." },
    { "active": ["buf", "disk"], "edges": [["buf", "disk"]], "status": { "buf": "miss" }, "caption": "A missing page is read from disk into the buffer pool." },
    { "active": ["exec", "app"], "edges": [["exec", "app"]], "status": { "app": "3 rows" }, "caption": "Result rows stream back to the app." }
  ]
}
```

Notice that the app only ever sees SQL in and rows out. Everything between is the database's business, which is why the same query can get faster after you add an index.

### Client-server or embedded

There are two common ways to run a relational database:

- **Client-server.** The database runs as its own server process, and apps connect over a network socket. PostgreSQL and MySQL work this way. PostgreSQL starts a separate backend process for each client connection. Many apps on many machines can share one server, and the server enforces users and permissions.
- **Embedded.** The database is a library inside your process, and the whole database is one file. SQLite works this way, and it ships with Python as the `sqlite3` module. There is no server to run, so it suits phones, desktop apps, tests and small sites. The SQLite documentation is clear that it does not aim to serve many concurrent writers across a network.

This course uses **PostgreSQL syntax by default** and notes where SQLite or MySQL differ. The labs use SQLite because it needs no setup.

## Families of databases

"Database" covers more than relational systems. Each family is built around a data shape and an access pattern. Module 6 compares them properly; here is the map.

| Family | Data shape | Good at | Examples of the category |
|---|---|---|---|
| Relational (OLTP) | Tables of rows, joined by keys | Many small reads and writes with strong guarantees | PostgreSQL, MySQL, SQLite |
| Analytical (columnar) | Tables stored column by column | Scanning and summing billions of rows | DuckDB, ClickHouse |
| Key-value | A key maps to an opaque value | Very fast lookups by exact key | Redis, DynamoDB |
| Document | Nested JSON-like documents | Data read and written as one object | MongoDB, Couchbase |
| Wide-column | Rows with many sparse columns, partitioned by key | High write volume spread over many machines | Cassandra, HBase |
| Graph | Nodes and edges | Following many hops of relationships | Neo4j |
| Time-series | Timestamped measurements | Appends and time-range rollups | TimescaleDB, InfluxDB |
| Search | Inverted index over text | Full-text relevance search | Elasticsearch, OpenSearch |
| Vector | Embedding vectors | Nearest-neighbour similarity search | pgvector, Qdrant |

```mermaid
flowchart TD
    Q{"What is the main access pattern?"} -->|"many small transactions, joins"| R[Relational OLTP]
    Q -->|"scan and aggregate huge tables"| C[Columnar analytics]
    Q -->|"get and put by one key"| K[Key-value]
    Q -->|"whole nested objects"| D[Document]
    Q -->|"multi-hop relationships"| G[Graph]
    Q -->|"text relevance or similarity"| S[Search or vector]
```

Notice that the question is about *access patterns*, not data size. A relational database is the default choice for most applications because it handles a wide range of patterns well, and many relational systems now add JSON, full-text search and vector features too. Choose something else when one pattern dominates and the relational option measurably cannot keep up.

## The shop we will use all module

Every lesson in this module uses the same small shop. Four tables, a handful of rows, small enough to check every answer by hand.

```mermaid
flowchart LR
    CU["customers"] -->|"places 0..many"| O["orders"]
    O -->|"has 1..many"| OI["order_items"]
    P["products"] -->|"appears in 0..many"| OI
    CU -->|"referred_by"| CU
```

Notice that `order_items` sits between orders and products. One order has many items, and one product appears in many orders. The `referred_by` arrow says a customer can point at the customer who referred them.

**customers**

| customer_id | name | email | city | referred_by |
|---|---|---|---|---|
| 1 | Asha | asha@example.com | Pune | NULL |
| 2 | Ben | ben@example.com | Leeds | 1 |
| 3 | Chen | chen@example.com | NULL | 2 |
| 4 | Dina | dina@example.com | Pune | 1 |
| 5 | Eli | eli@example.com | Leeds | NULL |

**products**

| product_id | name | category | price |
|---|---|---|---|
| 1 | Kettle | kitchen | 30.00 |
| 2 | Mug | kitchen | 8.00 |
| 3 | Lamp | home | 45.00 |
| 4 | Rug | home | 120.00 |
| 5 | Clock | home | 25.00 |

**orders**

| order_id | customer_id | order_date | status | shipping_fee |
|---|---|---|---|---|
| 101 | 1 | 2026-03-02 | shipped | 5.00 |
| 102 | 2 | 2026-03-02 | shipped | 5.00 |
| 103 | 1 | 2026-03-05 | pending | 0.00 |
| 104 | 3 | 2026-03-07 | shipped | 10.00 |
| 105 | 4 | 2026-03-09 | cancelled | 5.00 |
| 106 | 2 | 2026-03-10 | shipped | 5.00 |

**order_items** (`unit_price` is the price paid, copied at the time of sale)

| order_id | product_id | quantity | unit_price |
|---|---|---|---|
| 101 | 1 | 1 | 30.00 |
| 101 | 2 | 2 | 8.00 |
| 102 | 3 | 1 | 45.00 |
| 103 | 2 | 4 | 8.00 |
| 104 | 4 | 1 | 120.00 |
| 104 | 2 | 1 | 8.00 |
| 105 | 3 | 2 | 45.00 |
| 106 | 1 | 1 | 30.00 |
| 106 | 3 | 1 | 45.00 |

A few rows are there on purpose. Chen has no city (`NULL`). Eli has no orders. The clock has never sold. Order 105 was cancelled. Each of these will catch a careless query later.

## Worked example

The shop owner asks: "Should we move from CSV files to a database now, or wait?" Work it through with the shop's expected numbers (illustrative).

**Assumptions.** 2,000,000 historical orders at 150 bytes per line, so `orders.csv` is 300 MB. Peak traffic is 20 checkouts per second and 50 order-history page views per second. The server's disk reads about 500 MB/s sequentially.

**Step 1: order history reads.** Without an index, each history page view scans the file: 300 MB / 500 MB/s = 0.6 s. At 50 views per second, that is 50 × 0.6 = 30 s of disk time needed per second of wall time. The file approach cannot keep up, even with perfect caching of nothing else.

With a database and a B-tree index on `orders(customer_id)`: a B-tree with 8 KB pages holds a few hundred keys per page. With a fan-out of about 300, three levels address 300³ = 27,000,000 entries, more than enough for 2,000,000 orders. A lookup reads about 3 index pages plus the pages holding that customer's rows, a handful of 8 KB reads, most of them already cached. Lesson 11 makes this precise.

**Step 2: concurrent checkouts.** At 20 checkouts per second, and assuming each read-modify-write of the stock file takes 50 ms, there are on average 20 × 0.05 = 1 write in flight at any moment. Two overlapping writes on the same popular product are frequent, not rare. With files you need a lock around every write, which serialises all checkouts. A database can lock just the one product row being changed, so checkouts for different products run in parallel.

**Step 3: crash safety.** Each checkout writes an order, its items and a stock change. With files that is three files; a crash between them leaves an order with no items or stock that was never decremented. In a database, the three writes go in one transaction. After a crash, either all three are there or none are.

**Step 4: data rules.** Add `CHECK (quantity > 0)`, a foreign key from `orders.customer_id` to `customers`, and `UNIQUE (email)`. The bad rows from the opening section now fail at write time with a clear error, instead of surfacing months later in a report.

**Decision.** Move now. For a single web server and modest traffic, an embedded database such as SQLite would already fix steps 1, 3 and 4. Because the shop runs several web workers on more than one machine and expects to grow, a client-server database such as PostgreSQL fits better.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Plain files (CSV, JSON) | No setup, easy to inspect, easy to ship | No concurrency control, no crash safety, full scans | Read-only data, one writer, small size, or export formats |
| Embedded database (SQLite) | Transactions, SQL, indexes, one file, no server | One writer at a time; not built for many networked clients | Apps, devices, tests, small or read-heavy sites |
| Client-server relational (PostgreSQL, MySQL) | Many concurrent clients, users and permissions, replication | A server to run, tune, back up and upgrade | Most multi-user applications |
| Specialised store (key-value, columnar, search) | Much faster for one access pattern | Weaker joins or transactions; another system to run | One pattern dominates and you measured the relational option falling short |

Failure modes to know from day one:

- **"Committed" is only as durable as the storage.** If a disk or virtual machine acknowledges writes it has not persisted, or if durability settings are relaxed for speed, a crash can still lose recent commits. Know your settings.
- **One database is one failure domain.** A single server can die. Durability protects against crashes, not against losing the disk. You still need backups and, later, replication (lessons 26 and 30).
- **Constraints only protect what you declare.** A rule that lives only in application code is not enforced for the next script that writes to the table.

## Common mistakes

- **Treating the database as a dumb file store:** fetching whole tables and filtering in the app wastes I/O and network. Push filters, joins and sums into SQL so the planner can use indexes.
- **Keeping rules only in application code:** another service or a manual fix will bypass them. Declare `NOT NULL`, `UNIQUE`, `CHECK` and foreign keys in the schema too.
- **Read-modify-write in the app without a transaction:** two requests interleave and lose an update. Use a single `UPDATE ... SET x = x - 1` statement, or a transaction with the right isolation or locking.
- **Choosing a specialised database for its reputation:** a store picked for scale you do not have often costs you joins and transactions you do need. Start relational unless an access pattern clearly says otherwise.
- **Assuming an embedded database is a toy:** SQLite is a full transactional SQL engine. The limit is concurrent writers and network access, not correctness.

## In an interview

This comes up as a warm-up ("Why not just store it in files?") or inside a design question ("Which database would you use here, and why?").

A strong answer names the four guarantees (durability, concurrency control, declarative queries with indexes, integrity constraints) and ties each to a concrete failure that files would suffer. It sketches the engine path from parser to planner to executor to buffer pool, and mentions the write-ahead log. For a choice of database, it starts from access patterns and consistency needs, not brand names.

Likely follow-ups:

- **"What does commit actually guarantee?"** The change is recorded in the log and flushed to stable storage, so it survives a crash. It does not protect against losing the disk; that needs backups or replicas.
- **"Why write a log instead of writing the data pages directly?"** Log appends are sequential and small, so flushing them on every commit is cheap. Data pages can be written later in batches, and the log is enough to redo them after a crash.
- **"When would you not use a relational database?"** When one access pattern dominates and a specialised store serves it much better: exact-key lookups at very high rates, full-text search, or scanning billions of rows for analytics.

## Practice

1. The shop's `orders.csv` grows to 6,000,000 lines of 150 bytes. With a 500 MB/s disk and no index, how long does one "show my orders" lookup take, and how many lookups per second can one disk serve?

> [!TIP]
> **Answer:** 6,000,000 × 150 bytes = 900 MB. 900 / 500 = 1.8 s per lookup, so one disk serves about 1 / 1.8 ≈ 0.55 lookups per second. An index turns this into a few page reads.

2. A worker writes an order row, then its items, then decrements stock, as three separate file writes. List the states the data can be left in if the process crashes at different points. What does a transaction change?

> [!TIP]
> **Answer:** Crash after the order only: an order with no items. After the items: a complete order whose stock was never decremented. During any write: a torn line. In a transaction, all three changes commit together or not at all, and the WAL lets the database recover to exactly the committed state.

3. For each workload, name a database family to start with and one reason: (a) a shopping cart keyed by session ID read on every page, (b) a monthly report summing 3 billion sales rows, (c) "find products similar to this description".

> [!TIP]
> **Answer:** (a) Key-value: every access is a get or put by one key. (b) Columnar analytics: it reads only the columns summed and compresses them well. (c) Search or vector: text relevance needs an inverted index, and semantic similarity needs nearest-neighbour search over embeddings. A relational database with the right extensions can also serve (a) and (c) at modest scale.

## Recap

- A database is a gatekeeper: every read and write goes through it, so it can order, log and check them.
- **Durability:** the write-ahead log is flushed before commit returns, and replayed after a crash.
- **Concurrency:** transactions stop interleaved read-modify-write cycles from losing updates.
- **Queries:** you say what you want; the planner picks how, using indexes and statistics.
- **Integrity:** constraints reject bad data for every program that writes.
- An engine has a parser, analyzer, planner, executor, access methods, buffer pool, transaction manager and WAL.
- Families differ by data shape and access pattern; relational is the default for most applications.
- This course uses PostgreSQL syntax by default, SQLite for labs, and one small shop dataset.

## Further reading

- [PostgreSQL: Architectural Fundamentals](https://www.postgresql.org/docs/current/tutorial-arch.html): the client-server process model in one page.
- [PostgreSQL: Write-Ahead Logging](https://www.postgresql.org/docs/current/wal-intro.html): why logging before writing data gives durability at low cost.
- [SQLite: Appropriate Uses For SQLite](https://www.sqlite.org/whentouse.html): where an embedded database fits and where a client-server one fits better.
- [SQLite: Atomic Commit](https://www.sqlite.org/atomiccommit.html): a detailed walk through how a commit survives a power cut.
- [Codd, A Relational Model of Data for Large Shared Data Banks (1970)](https://dl.acm.org/doi/10.1145/362384.362685): the paper that introduced relations and data independence.
- [CMU 15-445/645 Database Systems](https://15445.courses.cs.cmu.edu/): optional university lectures on how database engines are built.
