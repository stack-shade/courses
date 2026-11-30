---
title: "What a database does"
subtitle: "Module 1: SQL foundations"
---

<!-- layout: title -->
# What a database does
Why your data should not live in CSV files.

???
In this lesson we look at what a database gives you that plain files cannot. We will cover durability, concurrency, queries and integrity, then look inside an engine and at the families of databases.

---

<!-- layout: numbers -->
# A shop on CSV files
- **300 MB** orders file after two years
- **0.6 s** to scan it once at 500 MB/s
- **50/s** history page views at peak
- **30 s** of disk reading needed per second

???
These numbers are illustrative. Two million orders at a hundred and fifty bytes each is three hundred megabytes. Without an index, every lookup scans the whole file, and fifty lookups a second would need thirty seconds of reading every second. That cannot work.

---

<!-- layout: bullets -->
# What else goes wrong
- **Lost writes:** two workers overwrite each other's stock change
- **Torn writes:** a power cut leaves a half-written file
- **Bad data:** negative quantities and orders for missing customers
- **Every fix** is code you must write and test yourself

???
Speed is only one problem. Concurrent writers lose updates, crashes tear files, and nothing stops invalid values. You can fix each in application code, but a database is that code already written and tested.

---

<!-- layout: diagram -->
# The database is a gatekeeper
```mermaid
flowchart LR
    A[App] -->|SQL| L[Database server]
    B[Another app] -->|SQL| L
    L --> W[Log first]
    W --> D[(Data files)]
    L -->|rows| A
```
Apps never touch the data files directly.

???
Think of a librarian who owns the shelves. You hand over a request, and the librarian finds the books, prevents two people taking the last copy, logs every loan and refuses requests that break the rules. Because every access goes through one path, the database can give guarantees.

---

<!-- layout: section -->
# Four guarantees
Durability, concurrency, queries, integrity.

???
Let us take the four guarantees one at a time. Each one fixes one of the failures we just saw.

---

<!-- layout: bullets -->
# Durability through the write-ahead log
- Append the change to a **sequential log**
- Flush the log to disk with `fsync`
- Only then report **committed**
- After a crash, **replay the log**

???
The database writes a small log record and flushes it before saying commit succeeded. Data pages can be written later. If the machine dies, the log is replayed on restart, so every committed change comes back. Appending to one log file is much cheaper than rewriting scattered pages.

---

<!-- layout: anim -->
# The lost update

```anim
{
  "type": "sequence",
  "title": "Two workers update the same CSV file",
  "participants": ["Worker A", "products.csv", "Worker B"],
  "messages": [
    { "from": "Worker A", "to": "products.csv", "label": "read stock = 3", "caption": "Worker A reads the rug's stock: 3." },
    { "from": "Worker B", "to": "products.csv", "label": "read stock = 3", "caption": "Worker B reads it too, before A writes." },
    { "from": "Worker A", "to": "products.csv", "label": "write stock = 2", "caption": "A sells one and writes 2." },
    { "from": "Worker B", "to": "products.csv", "label": "write stock = 2", "caption": "B also writes 2, erasing A's change." }
  ]
}
```

Two sales, one decrement.

???
Worker A reads the stock as three. Worker B reads it as three too, before A has written. A writes two, then B writes two. Two rugs were sold but the stock only went down by one. Transactions, or a single UPDATE that subtracts in place, prevent this.

---

<!-- layout: compare -->
# Files versus a database
## Plain files
- Full scan for every question
- Lost updates under concurrency
- Torn files after a crash
- Any value accepted
## Database
- Planner uses an index
- Transactions isolate writers
- WAL replay after a crash
- Constraints reject bad rows

???
Here is the whole comparison on one slide. Each row on the left is a failure you would otherwise fix by hand. Each row on the right is a feature the database gives every program that uses it.

---

<!-- layout: code -->
# Say what, not how
```sql
SELECT order_id, order_date
FROM orders
WHERE customer_id = 2
ORDER BY order_date DESC;
```

???
This query says what we want, not how to find it. If an index on customer ID exists, the planner uses it. If we add the index next year, this query text does not change. Codd called this data independence in his 1970 paper.

---

<!-- layout: section -->
# Inside the engine
From SQL text to rows.

???
Now let us follow a query through the parts of a database system. You will see the same parts again in later modules.

---

<!-- layout: anim -->
# A SELECT travels through the engine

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
    { "active": ["app", "parse"], "edges": [["app", "parse"]], "caption": "SQL text becomes a syntax tree." },
    { "active": ["plan", "cat"], "edges": [["parse", "plan"], ["plan", "cat"]], "caption": "The planner costs plans using catalog statistics." },
    { "active": ["exec", "buf"], "edges": [["plan", "exec"], ["exec", "buf"]], "caption": "The executor runs the plan and asks for pages." },
    { "active": ["buf", "disk"], "edges": [["buf", "disk"]], "status": { "buf": "miss" }, "caption": "A cache miss reads the page from disk." },
    { "active": ["exec", "app"], "edges": [["exec", "app"]], "caption": "Rows stream back to the app." }
  ]
}
```

???
The parser turns text into a tree. The planner looks up statistics in the catalog and picks the cheapest plan. The executor runs it, asking the buffer pool for pages, and the buffer pool reads from disk only on a miss. Finally rows stream back to the app.

---

<!-- layout: bullets -->
# The parts and their jobs
- **Parser and analyzer:** syntax, names, types
- **Planner:** chooses indexes, join order, algorithms
- **Executor:** runs scans, joins, sorts, aggregates
- **Buffer pool:** caches 8 KB pages in memory
- **Transaction manager and WAL:** isolation and durability

???
The top half decides what to do, the bottom half moves pages. Eight kilobytes is PostgreSQL's default page size. Later modules open each of these boxes in turn.

---

<!-- layout: compare -->
# Client-server or embedded
## Client-server
- Separate server process, network clients
- Users, permissions, replication
- PostgreSQL, MySQL
## Embedded
- A library in your process, one file
- No server to run
- SQLite, included with Python

???
PostgreSQL runs as a server and starts a backend process for each connection. SQLite is a library and the whole database is one file. This course uses PostgreSQL syntax by default and SQLite for the labs because it needs no setup.

---

<!-- layout: bullets -->
# Families of databases
- **Relational:** tables and joins, the default
- **Columnar:** scan and sum billions of rows
- **Key-value and document:** fetch one thing by key
- **Graph:** follow many hops of relationships
- **Search and vector:** relevance and similarity

???
Each family is built around a data shape and an access pattern. Pick by access pattern, not by data size or reputation. Most applications start relational, and many relational systems now add JSON, search and vector features too.

---

<!-- layout: statement -->
# Start relational unless one access pattern clearly says otherwise
A specialised store can cost you joins and transactions you need.

???
This is the rule of thumb for the whole course. Choose a specialised store when one pattern dominates and you have measured the relational option falling short.

---

<!-- layout: quiz -->
# Why does a database write the log before the data pages?
- Log files are easier for humans to read
- Small sequential appends are cheap to flush on every commit (correct)
- Data pages cannot be written while queries run
- The log replaces the data files entirely

???
Appending a small record to one sequential file is cheap, so the database can flush it on every commit. Data pages are scattered and large, so they are written later in batches. After a crash, the log is enough to redo any committed change.

---

<!-- layout: recap -->
# Recap
- A database is a **gatekeeper** for all reads and writes
- **WAL** gives durability; **transactions** stop lost updates
- **Declarative SQL** lets the planner pick indexes
- **Constraints** reject bad data for every program
- Choose a family by **access pattern**

???
That is what a database does. Next lesson we meet the relational model properly, with tables, keys and NULL, and write our first SELECT queries against the shop.
