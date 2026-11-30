---
title: "Data modeling and choosing a database"
slug: "06-data-modeling-and-database-choice"
number: 6
module: "data"
summary: "Relational, document, key-value, wide-column and graph models, and how access patterns drive the choice."
objectives:
  - "Model the same domain relationally and as documents"
  - "Match access patterns to a data model"
  - "Justify a database choice with requirements, not popularity"
prerequisites: ["02-requirements-and-quality-attributes", "03-back-of-the-envelope-estimation"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "A Relational Model of Data for Large Shared Data Banks (Codd, 1970)"
    url: "https://dl.acm.org/doi/10.1145/362384.362685"
  - title: "Bigtable: A Distributed Storage System for Structured Data (Chang et al., 2006)"
    url: "https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/"
  - title: "PostgreSQL documentation: JSON types"
    url: "https://www.postgresql.org/docs/current/datatype-json.html"
  - title: "MongoDB documentation: Data modeling"
    url: "https://www.mongodb.com/docs/manual/data-modeling/"
  - title: "Amazon DynamoDB developer guide: Best practices for designing and architecting"
    url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/best-practices.html"
---

## Why this matters

Picture a team building a project-management app. Users belong to workspaces, workspaces hold projects, projects hold tasks, and tasks collect comments, labels and assignees. In month one, any database works.

Two years later the illustrative numbers look like this:

- 4 million users across 300,000 workspaces.
- 900 million tasks and 3 billion comments, about 2.5 TB of row data.
- The task board page is loaded 15,000 times per second at peak, and each load needs one project, its 50 to 200 open tasks, and each task's assignee names and label colours.
- A reporting feature asks "how many overdue tasks per assignee, per workspace, this quarter?"

Now the month-one choice matters. One document per project makes the board a single read, but a project with 40,000 tasks becomes a 60 MB document rewritten whenever someone ticks a box. Twelve normalised tables make the report easy but put a five-way join on the hottest path. A key-value store keyed by task ID turns the board into 200 lookups and makes the report impossible without exporting everything.

Each choice is wrong for some access pattern. The core idea: **a data model is a bet on how the data will be read and written**. Make the bet explicit by writing access patterns down first, then choose the model and database that make the important ones cheap.

## Mental model

Think of a data model as the shelving in a warehouse. Relational is labelled bins with an index card for everything: any combination can be fetched, but an order means walking to several bins. Document is pre-packed boxes: the expected order is one grab, an unexpected one means opening many boxes. Key-value is a wall of lockers: instant if you know the number, useless if you do not.

```mermaid
flowchart LR
    AP["Access patterns"] --> Q1{"Mostly fetch by one key?"}
    Q1 -->|yes| KV["Key-value"]
    Q1 -->|no| Q2{"Data read as one self-contained tree?"}
    Q2 -->|yes| DOC["Document"]
    Q2 -->|no| Q3{"Huge write volume, queries by partition and range?"}
    Q3 -->|yes| WC["Wide-column"]
    Q3 -->|no| Q4{"Queries follow many-hop relationships?"}
    Q4 -->|yes| GR["Graph"]
    Q4 -->|no| REL["Relational"]
```

Notice where the flow ends when nothing special applies: relational. It is the default because it makes the fewest bets about future queries; every other model trades flexibility for speed or scale on one shape of access. Treat the diagram as a starting question list, not a rulebook.

## The five data models

### Relational

The relational model (Codd, 1970) stores data as tables of typed rows. Relationships are foreign keys resolved at query time with joins, and the physical layout is separate from the logical model: you describe what you want in SQL and the planner decides how to fetch it.

For the project app, a normalised schema looks like this:

```sql
CREATE TABLE workspaces (id bigint PRIMARY KEY, name text NOT NULL);
CREATE TABLE users      (id bigint PRIMARY KEY, name text NOT NULL);
CREATE TABLE projects   (id bigint PRIMARY KEY,
                         workspace_id bigint NOT NULL REFERENCES workspaces(id),
                         name text NOT NULL);
CREATE TABLE tasks      (id bigint PRIMARY KEY,
                         project_id bigint NOT NULL REFERENCES projects(id),
                         assignee_id bigint REFERENCES users(id),
                         title text NOT NULL,
                         status text NOT NULL,
                         due_date date);
CREATE TABLE comments   (id bigint PRIMARY KEY,
                         task_id bigint NOT NULL REFERENCES tasks(id),
                         author_id bigint NOT NULL REFERENCES users(id),
                         body text NOT NULL,
                         created_at timestamptz NOT NULL);
```

Each fact lives in one place, so renaming a user is one row update. Constraints (`NOT NULL`, `REFERENCES`, `UNIQUE`, `CHECK`) reject bad data, and transactions (lesson 07) commit several changes together.

The costs: multi-table reads pay for joins, schema changes need migrations, and scaling writes beyond one machine needs sharding (lesson 10), which most relational engines do not do for you. JSON columns let you keep a flexible attribute bag inside a strict schema.

### Document

A document database stores self-contained, nested records, usually JSON or a binary form of it. The same project as one document might be:

```json
{
  "_id": "proj_812",
  "workspaceId": "ws_17",
  "name": "Website relaunch",
  "tasks": [
    {
      "id": "task_1",
      "title": "Write copy",
      "status": "open",
      "assignee": { "id": "user_5", "name": "Asha" },
      "labels": [{ "name": "content", "colour": "#3366ff" }]
    }
  ]
}
```

The win is **locality**: the board is one read with no joins, and adding a field needs no migration.

The costs appear when the data is not really a tree. Asha's name is copied into every task she owns, so renaming her means rewriting all of them. Large documents are also costly: many stores rewrite the whole document on update, and some cap its size (MongoDB caps a document at 16 MB). A project with 40,000 embedded tasks breaks both.

The usual fix is a hybrid. **Embed when the child is read with the parent, bounded in size and not shared; reference otherwise.**

```mermaid
flowchart TD
    P["Project document"] --> E1["Embedded: project settings"]
    P --> T["Task documents, referenced by project ID"]
    T --> E2["Embedded: labels, checklist"]
    T --> U["User records, referenced by ID"]
```

Labels and checklists are small, owned and read with their task, so they are embedded. Tasks grow without bound and users are shared, so both are referenced.

### Key-value

A key-value store maps an opaque key to an opaque value; only get, put and delete by key are guaranteed fast. Knowing nothing about values, it can partition by key and scale almost linearly. Sessions, carts and idempotency records fit naturally.

Many managed key-value stores add a sort key, so you can fetch all items under partition `project#812` whose sort key starts with `task#`. **Single-table design** puts several entity types in one table with keys crafted so each access pattern is one query on one partition. It is fast, but access patterns are baked into the keys: a new question means a new index or a backfill.

### Wide-column

A wide-column store (the Bigtable family) groups rows by a partition key and sorts them within each partition by clustering columns. It is built for very high write rates and queries like "rows in partition P between X and Y". Partition comments by `task_id`, cluster by `created_at DESC`, and "latest 20 comments" is one sequential read. You usually model **one table per query**, duplicating data, because joins are limited.

### Graph

A graph database stores nodes and edges as first-class objects and makes traversal cheap. "Who is within three hops of this user?" or "which accounts share a device with a known fraud ring?" are natural graph queries. Relational databases can answer them with recursive queries, but cost grows fast with depth and fan-out. Graph stores are a poor default for simple high-volume lookups and are hard to partition, because a good split must cut few edges.

### The models side by side

| Model | Unit of storage | Fast queries | Weak at | Typical fit |
|---|---|---|---|---|
| Relational | Rows in typed tables | Joins, ad hoc filters, aggregates | Horizontal write scaling, deep hierarchies in one read | Business records, money, anything with invariants |
| Document | Nested JSON-like record | Fetch or update one aggregate | Many-to-many relations, cross-document constraints | Catalogues, content, user profiles |
| Key-value | Opaque value under a key | Get or put by exact key | Any query not by key | Sessions, caches, carts, idempotency keys |
| Wide-column | Rows sorted inside a partition | Range scan in one partition, huge write rates | Joins, ad hoc queries, cross-partition aggregates | Time-ordered events, feeds, telemetry |
| Graph | Nodes and edges | Multi-hop traversal | Bulk scans, simple high-volume lookups | Social graphs, fraud rings, dependency maps |

## From access patterns to a model

The method that works in interviews and in real design reviews is the same: write the access patterns as a table before you draw a single box.

### Step 1: list the operations with rates and shapes

For each operation, note what it reads or writes, how often, the latency target, and whether it must be consistent with other writes. A partial list for the project app (illustrative):

| # | Operation | Rate at peak | Latency target | Shape |
|---|---|---|---|---|
| A1 | Load board for project | 15,000/s | p99 < 150 ms | One project, 50 to 200 tasks, assignee names, labels |
| A2 | Update task status | 3,000/s | p99 < 100 ms | One task row |
| A3 | Add comment | 1,200/s | p99 < 200 ms | Append to one task |
| A4 | List comments on task | 4,000/s | p99 < 100 ms | Latest 20, newest first |
| A5 | Rename user | 5/s | Seconds is fine | One user, appears on many tasks |
| A6 | Overdue tasks per assignee per quarter | 20/min | Seconds | Aggregate across a workspace |

### Step 2: make the dominant patterns cheap and keep the awkward ones possible

A1, A2 and A4 dominate by volume. A5 and A6 are rare, but they break a model chosen only for A1: A5 punishes heavy denormalisation, A6 punishes a model with no ad hoc queries.

```mermaid
flowchart TD
    W["Write the access-pattern table"] --> D["Rank by rate and latency target"]
    D --> M["Pick a model for the top patterns"]
    M --> C{"Do the rare patterns still work?"}
    C -->|yes| S["Choose a concrete database"]
    C -->|no| H["Add an index, a derived view, or a second store"]
    H --> S
    S --> V["Validate with estimates: size, QPS per node"]
```

```anim
{
  "type": "table",
  "title": "Test the access patterns against three models",
  "columns": ["Pattern", "Relational", "Document per project", "Key-value by task"],
  "frames": [
    { "rows": [["A1 board", "-", "-", "-"], ["A2 status", "-", "-", "-"], ["A5 rename", "-", "-", "-"], ["A6 report", "-", "-", "-"]], "caption": "Score the dominant and the awkward patterns against each model." },
    { "rows": [["A1 board", "range scan + join", "1 read", "200 lookups"], ["A2 status", "-", "-", "-"], ["A5 rename", "-", "-", "-"], ["A6 report", "-", "-", "-"]], "highlight": [[0, 2]], "caption": "The board: documents win with one read; key-value needs 200 lookups." },
    { "rows": [["A1 board", "range scan + join", "1 read", "200 lookups"], ["A2 status", "1 row", "rewrite document", "1 put"], ["A5 rename", "-", "-", "-"], ["A6 report", "-", "-", "-"]], "highlight": [[1, 2]], "caption": "A status tick rewrites a whole project document, up to 60 MB." },
    { "rows": [["A1 board", "range scan + join", "1 read", "200 lookups"], ["A2 status", "1 row", "rewrite document", "1 put"], ["A5 rename", "1 row", "every copy", "every copy"], ["A6 report", "-", "-", "-"]], "highlight": [[2, 1]], "caption": "A rename is one row only where names are not copied." },
    { "rows": [["A1 board", "range scan + join", "1 read", "200 lookups"], ["A2 status", "1 row", "rewrite document", "1 put"], ["A5 rename", "1 row", "every copy", "every copy"], ["A6 report", "SQL aggregate", "scan documents", "export all"]], "highlightRows": [3], "caption": "Only the relational model answers the report with a query." }
  ]
}
```

Notice that no column wins every row: the model that makes A1 cheapest makes A2 and A5 expensive.

When a rare pattern does not fit, you have three honest options: an index in the same store, a derived view (a precomputed or materialised table), or a second store fed by change data capture (lesson 20). Each adds cost; say which you chose and why.

### Normalise, then denormalise on purpose

**Normalisation** stores each fact once, so nothing needs syncing. **Denormalisation** copies data to where it is read: faster reads, extra writes, and copies that can disagree. Start normalised and denormalise only a measured hot path, with a stated plan for freshness, for example "copy assignee names onto tasks and update them asynchronously after a rename; boards may show an old name for a few seconds".

### Schema-on-write versus schema-on-read

A relational database enforces the schema on write. A document store typically interprets it on read, which moves the schema into application code, where every reader must handle every historical shape. That suits genuinely varied data, like per-category product attributes, and is risky for core records.

## Choosing a concrete database

Picking the product is a separate decision, driven by requirements you can write down.

| Question | Why it matters |
|---|---|
| Do you need multi-row or multi-entity transactions? | Money movement, inventory and anything with invariants across rows wants ACID transactions (lesson 07). |
| What is the peak write rate and data size in 3 years? | Decides whether one primary with replicas is enough or you need built-in sharding. |
| What are the read patterns besides lookups by key? | Ad hoc filters and aggregates favour SQL; fixed patterns favour key-value or wide-column. |
| What consistency do readers need? | Some stores offer only eventually consistent reads on replicas or across regions (lessons 09 and 18). |
| Who operates it? | A managed service shifts patching, backups and failover to a provider; self-hosting needs people who know the engine. |
| What does the team already run well? | Operational experience prevents outages. It is a legitimate tiebreaker, not the first criterion. |

A mature relational database on a modern server goes a long way: one primary with replicas commonly handles thousands to tens of thousands of simple writes per second and terabytes of data, depending on hardware, row size and indexes. Measure before assuming you have outgrown it. "We might need to scale" is not a requirement; "200,000 events per second within a year" is.

**Polyglot persistence** (several stores) is normal at scale, but every extra store needs backups, monitoring, on-call knowledge and a sync pipeline. Add one when a requirement forces it, and name the system of record for each piece of data.

## Worked example

**Scenario.** Choose the storage for the project app at the scale in "Why this matters". All numbers are illustrative estimates.

**Step 1: size the data.**

- Tasks: 900 million rows at about 500 bytes each (title, status, IDs, dates, small description) is 450 GB.
- Comments: 3 billion rows at about 600 bytes is 1.8 TB.
- Users, workspaces, projects, labels: under 50 GB together.
- Total about 2.3 TB of rows, before indexes. Indexes typically add 30% to 100%, so plan for 3 to 4.5 TB.

```anim
{
  "type": "table",
  "title": "Size the project app step by step",
  "columns": ["Data", "Rows", "Bytes each", "Size"],
  "frames": [
    { "rows": [["Tasks", "900 M", "500", "450 GB"]], "highlight": [[0, 3]], "caption": "900 million tasks at 500 bytes is 450 GB." },
    { "rows": [["Tasks", "900 M", "500", "450 GB"], ["Comments", "3 B", "600", "1.8 TB"]], "highlight": [[1, 3]], "caption": "3 billion comments at 600 bytes is 1.8 TB, the biggest part." },
    { "rows": [["Tasks", "900 M", "500", "450 GB"], ["Comments", "3 B", "600", "1.8 TB"], ["Other", "-", "-", "under 50 GB"], ["Total rows", "-", "-", "about 2.3 TB"]], "highlightRows": [3], "caption": "Users, workspaces and projects add little; rows total about 2.3 TB." },
    { "rows": [["Tasks", "900 M", "500", "450 GB"], ["Comments", "3 B", "600", "1.8 TB"], ["Other", "-", "-", "under 50 GB"], ["Total rows", "-", "-", "about 2.3 TB"], ["With indexes", "-", "+30% to 100%", "3 to 4.5 TB"]], "highlightRows": [4], "caption": "Indexes add 30% to 100%, so plan for 3 to 4.5 TB." }
  ]
}
```

Notice that comments are almost 80% of the rows, which is why they drive the later decisions.

**Step 2: size the load.**

- Writes: A2 + A3 + small others is about 4,500 writes/s at peak.
- Reads: A1 is 15,000/s and A4 is 4,000/s, about 19,000 reads/s at peak.

**Step 3: check the hot read against a relational design.**

With an index on `tasks(project_id, status)`, A1 is one index range scan returning up to 200 rows, plus a join to the small, cached `users` and labels tables. A few milliseconds of database time per load is a reasonable estimate. At 15,000 loads/s that is too much for one machine, but it spreads across read replicas, and a board cache (lesson 13) absorbs most of it.

**Step 4: check writes.** 4,500 small writes/s is within reach of one well-provisioned relational primary. The growing 3 to 4.5 TB will eventually slow vacuum, backups and index maintenance, and that growth is driven by comments.

**Step 5: look at comments.** They are append-only and read as "latest 20 for a task": the textbook wide-column shape, also served well by a relational table partitioned by time. Keeping them in the same database avoids a second system for now.

**Step 6: handle the awkward patterns.**

- A5 (rename user): with a normalised schema it is one row update. No fan-out.
- A6 (overdue report): a SQL aggregate over a workspace's tasks with an index on `(workspace_id, due_date)` via a denormalised `workspace_id` on tasks. If it competes with live traffic, run it on a replica.

**Decision.** A relational database as the system of record, normalised, with two deliberate denormalisations: `workspace_id` copied onto tasks (it never changes after creation, so it cannot go stale) and a cached board view. Comments live in the same database in a table partitioned by creation month. The plan to revisit: when comments pass about 10 TB or 20,000 writes/s, move them to a wide-column store fed by change data capture, partitioned by `task_id` and clustered by `created_at`.

**What would change the answer?** Offline-first editing of whole projects would favour a document per project. Unbounded per-workspace custom fields would add a JSON column, not a new database.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Relational, normalised | Correctness, ad hoc queries, transactions, mature tooling | Joins on hot paths, schema migrations, manual sharding at extreme scale | The default for business data with relationships and invariants |
| Document, embedded | One-read aggregates, flexible fields | Duplicated data, document growth, weak cross-document constraints | Data is read and written as a self-contained tree with bounded children |
| Key-value or single-table | Predictable latency at any scale, simple partitioning | Every query designed up front, new questions need new indexes or backfills | Access patterns are few, known and stable |
| Wide-column | Very high write throughput, fast partition range scans | Query-first modelling, duplication across tables, limited joins | Time-ordered or append-heavy data at large volume |
| Graph | Natural multi-hop queries | Harder to scale and partition, niche skills | Relationships are the main thing you query |
| Polyglot (several stores) | Each workload gets the right tool | More systems to operate and keep in sync | A specific requirement cannot be met by the primary store |

Failure modes to plan for:

- **Unbounded document growth:** an embedded array grows until updates slow or hit a size limit.
- **Drifting copies:** a rename updates 99% of copies before a worker crashes, and nothing reconciles the rest.
- **Hot partition:** one key gets most traffic and throttles while the cluster idles (lesson 10).
- **Schema-on-read rot:** years of document shapes that every reader must handle; version and migrate them.
- **Second store out of sync:** dual writes miss some updates; feed secondary stores from the change log.

## Common mistakes

- **Choosing the database first:** you end up bending access patterns to the tool. Write the access-pattern table, then choose.
- **Picking NoSQL "for scale" with no numbers:** you give up joins and transactions for capacity you may never need. Estimate the data size and write rate for the next three years first.
- **Embedding shared entities in documents:** every change to a shared entity fans out to thousands of documents. Reference entities that have their own life.
- **Designing key-value keys for today's queries only:** the next feature needs a full backfill. List likely future queries and leave room with a secondary index or a derived view.
- **Treating schema-less as no schema:** the schema moves into every reader and drifts silently. Validate writes and version the document shape.

## In an interview

Data modeling comes up right after requirements: "how would you store this?" Interviewers want the choice tied to access patterns, not a product name. A strong answer:

1. Lists the three to five most important access patterns with rough rates.
2. Sketches the entities and their relationships (one-to-many, many-to-many).
3. Picks a model and says what it makes cheap and what it makes expensive.
4. Names one awkward pattern and how it will be served (index, derived view, second store).
5. States the system of record and how any copies stay in sync.

Likely follow-ups:

- **"Why not just use a NoSQL store?"** Because the workload has relationships and invariants that benefit from joins and transactions, and the estimated size fits a relational primary with replicas. Name the threshold at which you would revisit.
- **"How would you store user-defined custom fields?"** A JSON column (or a document store) for the variable part, with indexes on the few fields that are queried, and typed columns for everything core.

## Practice

1. A ride-sharing app stores trips. The hot read is "show this rider's last 20 trips, newest first" at 8,000/s. Trips are never updated after completion. A monthly finance job sums fares per city. Pick a model and a key design.

> [!TIP]
> **Answer:** The hot path is a range read in one partition: partition by `rider_id`, sort by `trip_completed_at` descending. That fits a wide-column or key-value store with a sort key, or a relational table with an index on `(rider_id, completed_at DESC)`. The finance job should not scan the operational store: export trips to an analytics store or run it on a replica. If trip volume fits one relational primary, the relational option is simpler because it also serves the finance query directly.

2. An online store embeds the full product (name, price, images) in every order document. A product's price changes. Is that a bug?

> [!TIP]
> **Answer:** No, and this is a case where embedding is correct. An order must record the price at purchase time, so the copy is a historical fact, not a stale cache. The name and image could also be snapshotted for the same reason. Denormalisation is only a problem when the copy is meant to track the current value.

## Recap

- A data model is a bet on how data will be read and written; write the access patterns down before choosing.
- Relational is the default because it bets least on future queries and gives constraints and transactions.
- Document models win on locality for self-contained aggregates; embed bounded, owned children and reference shared entities.
- Key-value and wide-column stores scale by partition key, but every query has to be designed into the keys.
- Graph stores are for questions that follow relationships many hops deep.
- Normalise first, denormalise on purpose, and say how copies stay fresh.
- Choose the product from transactions, size, write rate, query shape, consistency and operational skill, in that order.

## Further reading

- [A Relational Model of Data for Large Shared Data Banks](https://dl.acm.org/doi/10.1145/362384.362685): Codd's original paper; the argument for separating the logical model from storage still holds.
- [Bigtable: A Distributed Storage System for Structured Data](https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/): the paper behind the wide-column family; read the data model section.
- [PostgreSQL: JSON types](https://www.postgresql.org/docs/current/datatype-json.html): how a relational database stores and indexes flexible JSON alongside typed columns.
- [MongoDB: Data modeling](https://www.mongodb.com/docs/manual/data-modeling/): first-party guidance on embedding versus referencing in a document store.
- [Amazon DynamoDB: Best practices](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/best-practices.html): how access-pattern-first and single-table design work in a managed key-value store.
