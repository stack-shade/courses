---
title: "Data models and transactions"
slug: 06-data-models-and-transactions
order: 6
stage: A
module: foundations
summary: "Choose a data model for a workload, decide what to normalize or denormalize, and pick a transaction isolation level that prevents the anomalies your product cannot tolerate."
level: beginner
estimatedMinutes: 55
status: draft
prerequisites: [05-api-design]
objectives:
  - "Compare relational, document, key-value, wide-column and graph data models by access pattern"
  - "Explain normalization and decide when denormalization is worth its update cost"
  - "Explain each ACID property and what mechanism provides it"
  - "Diagnose dirty reads, non-repeatable reads, phantoms, lost updates and write skew, and name the isolation level that prevents each"
  - "Choose a data model and isolation level for a concrete feature and justify the choice"
tags: [databases, data-modeling, transactions, acid, isolation]
related:
  - ../labs/03-indexes-and-query-plans.md
  - ../projects/foundation-url-shortener/README.md
  - ../case-studies/01-url-shortener.md
slides: ../slides/06-data-models-and-transactions.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

An event-ticketing startup stores seat inventory in a document database because "it scales." Each concert is one document with an array of seats. On a big on-sale day, two fans click the last front-row seat within the same 10 ms. Both requests read the document, both see the seat as free, both write it back as sold. The seat is sold twice. The team adds a check in application code, but the check runs outside any transaction, so the race remains.

Later, a reporting team wants "revenue per venue per month." The data is nested inside concert documents with venue names copied into each one, and three venues have been renamed. The query is slow and the totals are wrong.

Both failures came from decisions made in the first week: the data model (how data is shaped and related) and the transaction guarantees (what happens when operations run at the same time). They are among the hardest decisions to reverse, because every line of application code and every byte of stored data depends on them.

## Mental model

Think of a library. A **relational** model is a card catalog with separate drawers for books, authors and borrowers, cross-referenced by ID: nothing is duplicated, and you can answer almost any question by joining drawers. A **document** model is a folder per book, holding everything about that book, including a copy of the author's bio: one folder gives you the whole story, but if the author's bio changes you must update every folder. A **key-value** model is a coat check: hand over a ticket, get back exactly one item, and nothing else. A **graph** model is a wall of strings connecting people, books and places, built to answer "who is connected to whom."

A **transaction** is the librarian's promise that a multi-step action, such as "lend book, mark it out, record the borrower," either happens completely or not at all, and that two librarians working at once cannot lend the same copy twice.

Precisely: **a data model is the structure in which an application represents its data and the operations it can perform on it efficiently. A transaction is a group of reads and writes that the database executes as one unit, with guarantees described by ACID and by the chosen isolation level.**

## How it works

### Five data models

**Relational.** Data lives in tables of rows with a fixed schema. Relationships use foreign keys, and queries combine tables with joins in SQL. Strengths: flexible querying, strong integrity constraints, mature transactions. Examples: PostgreSQL, MySQL, SQLite.

**Document.** Data lives in self-contained, nested documents (often JSON-like). Related data that is read together is stored together, so one read fetches a whole aggregate. Schemas are flexible and enforced by the application or optional validators. Many-to-many relationships and cross-document queries are weaker. Examples: MongoDB, Couchbase, and JSON columns in relational databases.

**Key-value.** Each value is opaque and reached only through its key. Operations are `get`, `put`, `delete` and sometimes atomic counters or compare-and-set. It is the simplest model and the easiest to partition across many machines. Examples: Redis, DynamoDB (which also supports richer document-style items), etcd.

**Wide-column.** Rows are identified by a partition key and contain a sorted set of columns grouped by a clustering key. Designed for very high write rates and range scans within a partition. You design tables per query, not per entity. Examples: Apache Cassandra, ScyllaDB, Google Bigtable, HBase.

**Graph.** Data is nodes and edges, both with properties. Queries traverse relationships of arbitrary depth ("friends of friends who like jazz") without join explosions. Examples: Neo4j, Amazon Neptune; query languages include Cypher and Gremlin.

| Model | Unit of access | Joins | Schema | Scales writes by | Good fit |
|---|---|---|---|---|---|
| Relational | Row, set of rows | Native, flexible | Enforced | Bigger machine, then sharding | Orders, accounts, inventory, most business data |
| Document | Document (aggregate) | Limited | Flexible | Partitioning by document key | Product catalogs, user profiles, content |
| Key-value | One value by key | None | None | Partitioning by key | Sessions, caches, feature flags, URL mappings |
| Wide-column | Partition, sorted range | None | Per-table | Partitioning, write-optimized storage | Time series, event logs, messaging inboxes |
| Graph | Node and its edges | Traversals | Flexible | Harder to partition | Social graphs, fraud rings, recommendations |

Many real systems use more than one model: relational for orders, key-value for sessions, a search index for full-text queries. That is *polyglot persistence*, and its cost is keeping multiple stores consistent (lesson 18).

### Schema and normalization

A **schema** describes the shape of data. Relational databases enforce it on write ("schema-on-write"). Document stores often apply it only when the application reads ("schema-on-read"). Either way, a schema always exists; the question is who checks it.

**Normalization** removes duplication by storing each fact once and referencing it by ID. The normal forms formalize this:

- **1NF:** each column holds a single value; no repeating groups.
- **2NF:** every non-key column depends on the *whole* primary key.
- **3NF:** non-key columns depend only on the key, not on other non-key columns.

A normalized design for orders keeps `customers`, `products`, `orders` and `order_items` separate. Renaming a customer touches one row.

**Denormalization** copies data to make reads faster or simpler: store `customer_name` on each order, or embed the last 10 comments inside a post document. You trade write cost and consistency risk for read speed. Denormalize when a read path is hot and the copied data changes rarely, and always know who is responsible for updating the copies.

```mermaid
erDiagram
    USERS ||--o{ LINKS : owns
    LINKS ||--o{ CLICK_HOURLY : aggregates
    USERS {
        bigint id PK
        text email UK
        text display_name
    }
    LINKS {
        text code PK
        bigint owner_id FK
        text long_url
        timestamp created_at
        text status
    }
    CLICK_HOURLY {
        text code FK
        timestamp hour
        bigint clicks
    }
```

Notice that each fact lives in exactly one table, and click counts are pre-aggregated per hour rather than stored per click, which is the dominant-term decision from lesson 3.

### ACID

ACID names four guarantees a transaction can provide:

- **Atomicity:** all writes in the transaction take effect, or none do. If the process crashes halfway, the database rolls back the partial work. Mechanism: a write-ahead log or undo log (lesson 7).
- **Consistency:** the transaction moves the database from one valid state to another according to declared rules (constraints, foreign keys) and application invariants. This is partly the application's job; the "C" is about correctness, not replication.
- **Isolation:** concurrent transactions do not interfere in ways the chosen isolation level forbids. Mechanisms: locks, multi-version concurrency control (MVCC), or validation at commit.
- **Durability:** once committed, data survives crashes. Mechanism: flushing the log to stable storage before acknowledging the commit, plus replication.

Note that "consistency" in ACID is unrelated to "consistency" in the CAP theorem or in replication (lesson 16). The same word means different things in different contexts.

### Isolation levels and anomalies

Full isolation (**serializability**) means the result is as if transactions ran one at a time in some order. It is the easiest to reason about and the most expensive, so databases offer weaker levels that allow certain **anomalies**.

**Dirty read:** transaction T2 reads data that T1 has written but not committed. If T1 rolls back, T2 acted on data that never existed.

**Dirty write:** T2 overwrites data that T1 has written but not committed. Almost every database prevents this at every level.

**Non-repeatable read (read skew):** T1 reads a row, T2 updates and commits it, and T1 reads it again and sees a different value. A report that reads account A, then account B, might see a transfer half applied.

**Phantom read:** T1 runs a query with a condition (`WHERE status = 'open'`), T2 inserts a new row matching the condition and commits, and T1's repeated query returns an extra row.

**Lost update:** two transactions read the same value, both compute a new value from it, and both write. One write silently overwrites the other. A counter incremented by two clients from 10 ends at 11 instead of 12.

**Write skew:** two transactions read the same set of rows, check a condition, and each update *different* rows based on that check. Each transaction alone preserves the invariant; together they break it. Example: a team rule says at least one admin must remain. Two admins each check "are there 2 admins?", see yes, and each removes their own admin flag. Both commit. Zero admins remain.

```mermaid
sequenceDiagram
    participant A as Txn A (admin Ana)
    participant DB as Database
    participant B as Txn B (admin Ben)
    A->>DB: SELECT count(*) FROM members WHERE role='admin'
    DB-->>A: 2
    B->>DB: SELECT count(*) FROM members WHERE role='admin'
    DB-->>B: 2
    A->>DB: UPDATE members SET role='member' WHERE id=Ana
    B->>DB: UPDATE members SET role='member' WHERE id=Ben
    A->>DB: COMMIT (ok)
    B->>DB: COMMIT (ok under snapshot isolation)
    Note over DB: Invariant broken: 0 admins
```

Notice that the two transactions write different rows, so row-level conflict detection never fires; only serializable isolation (or an explicit lock on the rows read) catches this.

| Level | Dirty read | Non-repeatable read | Phantom | Lost update | Write skew |
|---|---|---|---|---|---|
| Read uncommitted | Possible | Possible | Possible | Possible | Possible |
| Read committed | Prevented | Possible | Possible | Possible | Possible |
| Snapshot isolation | Prevented | Prevented | Prevented for reads | Usually prevented | Possible |
| Serializable | Prevented | Prevented | Prevented | Prevented | Prevented |

Names differ across products, which causes real bugs:

- The ANSI SQL standard's *Repeatable Read* forbids non-repeatable reads but permits phantoms.
- **PostgreSQL's** default is Read Committed. Its *Repeatable Read* is snapshot isolation (stronger than ANSI: no phantoms for reads), and it detects concurrent updates to the same row. Its *Serializable* uses Serializable Snapshot Isolation (SSI), which also catches write skew by aborting one transaction.
- **MySQL InnoDB's** default is Repeatable Read, implemented with consistent snapshots for plain reads plus next-key locks for locking reads; plain read-modify-write can still lose updates unless you use `SELECT ... FOR UPDATE`.

Always read your database's documentation for exactly what each level guarantees.

### Fixing anomalies without full serializability

- **Atomic operations:** `UPDATE counters SET n = n + 1 WHERE id = 7` instead of read-then-write. Fixes lost updates.
- **Explicit locks:** `SELECT ... FOR UPDATE` locks the rows you read so a concurrent writer waits. Fixes lost updates and, if you lock the rows that the invariant depends on, write skew.
- **Compare-and-set / optimistic concurrency:** `UPDATE ... SET v = 8 WHERE id = 7 AND v = 7` and check the affected row count; the ETag pattern from lesson 5 is the HTTP version.
- **Constraints:** a unique index on `(event_id, seat_id)` in a `tickets` table makes double-selling impossible at the database level, which is the simplest fix for the opening scenario.
- **Serializable isolation:** correct for everything, at the cost of more aborts that the application must retry.

### Choosing a model

Work from access patterns, not from fashion:

1. List the queries each functional requirement needs, with their rates from your estimate.
2. Identify the invariants: what must never be true (oversold seats, negative balances, zero admins).
3. If you have multi-row invariants or ad hoc queries, start relational. It is the safest default for most business data.
4. If reads always fetch one self-contained aggregate by key and rarely join, a document or key-value model fits.
5. If writes are huge, append-mostly and read by partition and time range, consider wide-column.
6. If the core queries are multi-hop relationship traversals, consider graph.
7. Check the scale: from lesson 3, one well-indexed relational database handles thousands of writes per second and terabytes of data. Many systems never outgrow it.

## Worked example

**Choosing a model for the URL shortener.** Access patterns from lessons 3 and 5:

- `GET /{code}`: 1,157/s average, 3,472/s peak. Lookup by exact key.
- `POST /links`: 5.8/s average. Insert; must not reuse a code or alias.
- `GET /links?owner=me`: occasional; range by owner and creation time.
- Click aggregation: written by a background worker.

The hot path is a pure key lookup, which a key-value store handles well. But aliases must be unique, owners list their links, and data is under 1 TB. A relational table with `code` as primary key and a secondary index on `(owner_id, created_at)` covers every pattern, enforces uniqueness through the primary key, and the read path is offloaded by a cache anyway. Decision: **relational, normalized as in the diagram above**, with a cache in front. We note key-value as the migration target if write volume grows by 100x.

**Normalization vs denormalization, with numbers.** Suppose we copied the owner's `display_name` (average 20 bytes) onto every link to avoid a join on the stats page. Over 5 years, 912,500,000 links × 20 B ≈ 18.3 GB of extra raw data, or 54.8 GB with 3 replicas. Worse, a user with 50,000 links who changes their name triggers 50,000 row updates. The stats page is low-traffic, so the join costs little. Decision: do not denormalize.

**Isolation for a payment-style operation.** A user buys a premium plan with a prepaid balance of $30.00. Two purchase requests of $20.00 arrive 3 ms apart under Read Committed, each running `SELECT balance` then `UPDATE balance = balance_read - 20`. Both read $30.00 and both write $10.00. The user paid $20.00 once, received two plans, and $20.00 is lost: a lost update. Fixes, in order of preference:

1. Single atomic statement: `UPDATE wallets SET balance = balance - 2000 WHERE user_id = 42 AND balance >= 2000` (amounts in cents), then check that 1 row was updated. The second request updates 0 rows and fails cleanly.
2. `SELECT ... FOR UPDATE` on the wallet row so the second request waits for the first.
3. Serializable isolation, with application retry on serialization failure.

Cost check: at 5.8 creates/s the atomic update adds no measurable contention. Even at 1,000 purchases/s across many users, row locks contend only for the same user, which is rare.

## Trade-offs and failure modes

| Choice | Gain | Cost |
|---|---|---|
| Normalize | One source of truth, cheap updates, flexible queries | Joins on read; more queries for nested views |
| Denormalize | Fast single-read views | Update fan-out, risk of inconsistent copies |
| Relational | Constraints, transactions, ad hoc SQL | Sharding writes beyond one primary is effort (lesson 12) |
| Document | Aggregate reads in one fetch, flexible schema | Cross-document invariants and joins are weak |
| Key-value | Simplest, easiest to scale | Only key access; everything else is your problem |
| Read committed | High concurrency, few aborts | Lost updates and write skew unless you add locks or atomic ops |
| Serializable | No anomalies | More aborts and retries; lower throughput under contention |

Failure modes: choosing a document model and later needing many-to-many queries; denormalized copies drifting out of sync; relying on a default isolation level whose name sounds stronger than it is; long transactions holding locks and causing pile-ups; and serializable transactions aborting under load without application retry logic.

## Common mistakes

- Picking a database for its popularity instead of the access patterns.
- Assuming "Repeatable Read" means the same thing in every database.
- Doing read-modify-write in application code without an atomic update, lock or version check.
- Enforcing uniqueness in application code instead of with a unique constraint.
- Confusing ACID consistency with replication consistency.
- Denormalizing early without knowing which reads are hot.
- Storing money as floating point instead of integer cents or a decimal type.

## Try it

Use SQLite (installed on most systems) to see a constraint prevent a double booking:

```bash
sqlite3 tickets.db <<'SQL'
CREATE TABLE tickets (event_id INTEGER, seat TEXT, buyer TEXT,
                      PRIMARY KEY (event_id, seat));
INSERT INTO tickets VALUES (1, 'A1', 'fan-1');
INSERT INTO tickets VALUES (1, 'A1', 'fan-2');
SELECT * FROM tickets;
SQL
```

The second insert fails with `UNIQUE constraint failed: tickets.event_id, tickets.seat`, and only `fan-1` holds the seat. Then, on paper, write the admin-removal write-skew scenario as two transactions and add a `SELECT ... FOR UPDATE` on the admin rows: show why the second transaction now waits and then sees only one admin. [Lab 03: Indexes and query plans](../labs/03-indexes-and-query-plans.md) continues with SQLite.

## Knowledge check

1. A product catalog page always shows one product with its variants, images and specs, and products are rarely related to each other. Which data model fits, and what would make you reconsider?

<details><summary>Answer</summary>

A document model fits: each product is a self-contained aggregate read by key. Reconsider if you need many cross-product queries, many-to-many relationships (bundles, shared suppliers), or strong invariants across products such as shared inventory, which favor relational.

</details>

2. Two transactions each read a counter value of 10, add 1 and write 11. Name the anomaly and give two fixes.

<details><summary>Answer</summary>

Lost update. Fixes: an atomic `UPDATE ... SET n = n + 1`; `SELECT ... FOR UPDATE` to lock the row; compare-and-set with a version column; or serializable isolation with retries.

</details>

3. What is the difference between a non-repeatable read and a phantom read?

<details><summary>Answer</summary>

A non-repeatable read is when re-reading the *same row* returns a different value because another transaction updated it. A phantom is when re-running a *query with a condition* returns a different set of rows because another transaction inserted or deleted rows matching the condition.

</details>

4. Why does snapshot isolation fail to prevent write skew?

<details><summary>Answer</summary>

Snapshot isolation detects conflicts only when two transactions write the same row. In write skew, each transaction reads a shared set of rows but writes a different row, so no write-write conflict exists. Both commit, each based on a snapshot that the other invalidated. Serializable isolation (such as PostgreSQL's SSI) tracks read dependencies and aborts one of them.

</details>

5. Which ACID property is provided mainly by flushing the log to disk before acknowledging a commit, and which by rolling back partial work after a crash?

<details><summary>Answer</summary>

Durability comes from forcing the commit record to stable storage before acknowledging. Atomicity comes from using the log to undo (or not redo) incomplete transactions during recovery. The write-ahead log supports both, as lesson 7 shows.

</details>

## Summary

- Choose a data model from access patterns and invariants: relational by default, document for aggregates, key-value for key lookups, wide-column for huge partitioned writes, graph for traversals.
- Normalize to keep one source of truth; denormalize hot read paths deliberately, and own the update fan-out.
- ACID: atomicity and durability come from logging; isolation from locks or MVCC; consistency is partly your job.
- Anomalies: dirty read, non-repeatable read, phantom, lost update, write skew; weaker isolation allows more of them.
- Isolation level names differ across databases; read the docs and test.
- Fix anomalies with constraints, atomic updates, locks, version checks or serializable isolation.

## Further reading

- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapters 2 and 7: data models and a careful treatment of isolation anomalies.
- Hal Berenson et al., ["A Critique of ANSI SQL Isolation Levels", SIGMOD 1995](https://www.microsoft.com/en-us/research/publication/a-critique-of-ansi-sql-isolation-levels/): introduced snapshot isolation and showed the gaps in the ANSI definitions.
- E. F. Codd, ["A Relational Model of Data for Large Shared Data Banks", *CACM* 1970](https://dl.acm.org/doi/10.1145/362384.362685): the founding paper of the relational model.
- [PostgreSQL documentation: Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html): exact guarantees of each level, including SSI.
- [MySQL documentation: InnoDB Transaction Isolation Levels](https://dev.mysql.com/doc/refman/8.4/en/innodb-transaction-isolation-levels.html): how InnoDB implements each level.
- Michael J. Cahill, Uwe Röhm and Alan Fekete, ["Serializable Isolation for Snapshot Databases", SIGMOD 2008](https://dl.acm.org/doi/10.1145/1376616.1376690): the SSI algorithm behind PostgreSQL's serializable level.

## Next

Continue to [Lesson 07: Storage engine internals](../lessons/07-storage-engine-internals.md) to see how logs, B-trees and LSM-trees deliver these guarantees. Try the SQLite exercises in [Lab 03: Indexes and query plans](../labs/03-indexes-and-query-plans.md).
