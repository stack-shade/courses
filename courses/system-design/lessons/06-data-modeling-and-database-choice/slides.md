---
title: "Data modeling and choosing a database"
subtitle: "Access patterns first, database second"
---

<!-- layout: title -->
# Data modeling and choosing a database
Access patterns first, database second.

???
In this lesson we look at how to store data so that the important reads and writes are cheap. We will compare five data models and then build a repeatable method for choosing one. By the end you should be able to justify a database choice with numbers, not popularity.

---

<!-- layout: numbers -->
# The project app, two years in
- **900 million** tasks, **3 billion** comments
- **15,000 loads/s** of the task board at peak
- **2.5 TB** of row data before indexes

???
Here is our running example: a project-management app that grew. These numbers are illustrative. At this size, the shape of the data model decides whether the board page is one read or two hundred, and whether a report is a query or an export job.

---

<!-- layout: statement -->
# A data model is a bet on how data will be read and written
Make the bet explicit by writing access patterns down first.

???
This is the one idea to keep. No model is wrong in general. Each model is wrong for some access pattern, so the first job is to list the patterns and their rates.

---

<!-- layout: diagram -->
# A first question list

```mermaid
flowchart LR
    A["Access patterns"] --> K{"Fetch by one key?"}
    K -->|yes| KV["Key-value"]
    K -->|no| D{"Self-contained tree?"}
    D -->|yes| DOC["Document"]
    D -->|no| R["Relational, unless scale or graph queries demand more"]
```

Relational is the default because it bets least on future queries.

???
Start from the access patterns and ask simple questions. If almost everything is a lookup by key, key-value fits. If the data is read as one self-contained tree, documents fit. Otherwise start relational and move only when a specific requirement pushes you to wide-column or graph.

---

<!-- layout: section -->
# The five models
Relational, document, key-value, wide-column, graph.

???
Let us walk through each model briefly. For each one, remember what it makes cheap and what it makes expensive.

---

<!-- layout: compare -->
# Relational versus document
## Relational
- Each fact stored once
- Joins resolve relationships at query time
- Constraints and transactions protect invariants
## Document
- Nested record read in one go
- Shared data gets copied
- Size limits and whole-document rewrites

???
Relational stores each fact once, so a rename is one update, and the database enforces constraints. Documents give locality: the board is one read. The price is duplication, so renaming a user means rewriting every document that embeds them, and very large documents become slow to update.

---

<!-- layout: bullets -->
# Embed or reference?
- **Embed** when the child is read with the parent
- **Embed** when the child is bounded in size
- **Embed** when the child is owned, not shared
- **Reference** anything with its own life, like users
- **Reference** children that grow without limit

???
This is the rule of thumb for document models. Labels on a task are owned and small, so embed them. Users are shared across many tasks, and tasks in a big project grow without limit, so reference those.

---

<!-- layout: bullets -->
# Key-value, wide-column, graph
- **Key-value:** get and put by exact key, scales almost linearly
- **Wide-column:** partition key plus sorted rows, huge write rates
- **Graph:** cheap multi-hop traversal over nodes and edges
- Key designs bake today's queries into storage

???
Key-value stores are lockers: fast if you know the number. Wide-column stores sort rows inside each partition, which suits feeds and time-ordered events. Graph stores make relationship queries natural. The shared catch for the first two is that every query must be designed into the keys up front.

---

<!-- layout: diagram -->
# The modeling loop

```mermaid
flowchart TD
    W["List access patterns"] --> R["Rank by rate and latency"]
    R --> M["Pick a model"]
    M --> C{"Rare patterns still work?"}
    C -->|no| H["Index, view, or second store"]
    C -->|yes| S["Pick a database"]
    H --> S
```

???
This loop is the method. Rank patterns by rate and latency target, pick a model for the top ones, then check the rare but awkward ones like renames and reports. If they break, add an index, a derived view, or a second store, and say which.

---

<!-- layout: compare -->
# Normalise, then denormalise on purpose
## Normalise
- One copy of each fact
- Nothing to keep in sync
- Joins on read
## Denormalise
- Copy data to where it is read
- Faster reads, extra writes
- Copies can drift

???
Start normalised. Denormalise only for a measured hot path, and state how the copies stay fresh. A great denormalisation is a field that never changes, like the workspace ID on a task, because it can never go stale.

---

<!-- layout: bullets -->
# Choosing the product
- Need multi-row transactions? Favour relational
- Peak write rate and size in three years
- Query shapes beyond lookup by key
- Consistency readers actually need
- Who operates it, and what the team runs well

???
Once the model is chosen, pick the product from written requirements. Transactions, size, write rate, query shapes and consistency come first. Operational skill is a fair tiebreaker. "We might need to scale" is not a requirement; a number is.

---

<!-- layout: anim -->
# One board load, three models

```anim
{
  "type": "bars",
  "title": "Reads needed to load one board of 200 tasks",
  "unit": "reads",
  "frames": [
    { "bars": [{ "label": "Document", "value": 1 }], "caption": "One project document holds the whole board: one read." },
    { "bars": [{ "label": "Document", "value": 1 }, { "label": "Relational", "value": 1 }], "caption": "Relational sends one query: an index range scan plus joins." },
    { "bars": [{ "label": "Document", "value": 1 }, { "label": "Relational", "value": 1 }, { "label": "Key-value", "value": 200 }], "highlight": ["Key-value"], "caption": "Key-value by task ID needs 200 separate lookups." }
  ]
}
```

The same page costs very different amounts in each model.

???
Here is the hottest access pattern, the board, priced in three models. A document per project makes it one read. The relational design is one query, an index range scan with joins to small cached tables. A key-value store keyed by task turns it into two hundred lookups, which is why the access pattern must come first.

---

<!-- layout: anim -->
# Sizing the data, row by row

```anim
{
  "type": "table",
  "title": "Size the project app",
  "columns": ["Data", "Size"],
  "frames": [
    { "rows": [["Tasks", "450 GB"]], "caption": "900 million tasks at 500 bytes each." },
    { "rows": [["Tasks", "450 GB"], ["Comments", "1.8 TB"]], "highlight": [[1, 1]], "caption": "3 billion comments at 600 bytes each." },
    { "rows": [["Tasks", "450 GB"], ["Comments", "1.8 TB"], ["Other", "under 50 GB"], ["Total rows", "about 2.3 TB"]], "highlightRows": [3], "caption": "Everything else is small; rows total about 2.3 TB." },
    { "rows": [["Tasks", "450 GB"], ["Comments", "1.8 TB"], ["Other", "under 50 GB"], ["Total rows", "about 2.3 TB"], ["With indexes", "3 to 4.5 TB"]], "highlightRows": [4], "caption": "Indexes add 30% to 100%." }
  ]
}
```

???
We size the data one line at a time. Tasks are 450 gigabytes and comments 1.8 terabytes, so comments dominate. Everything else is under 50 gigabytes, for about 2.3 terabytes of rows. Indexes push the plan to 3 to 4.5 terabytes.

---

<!-- layout: numbers -->
# Worked example: sizing
- **450 GB** tasks at 500 bytes each
- **1.8 TB** comments at 600 bytes each
- **19,000 reads/s** and **4,500 writes/s** at peak

???
Back to the project app. Tasks are about 450 gigabytes and comments about 1.8 terabytes, before indexes. Peak load is roughly nineteen thousand reads and forty-five hundred writes per second. These are illustrative estimates, but they are enough to test a design.

---

<!-- layout: bullets -->
# Worked example: decision
- Relational system of record, normalised
- Index `tasks(project_id, status)` for the board
- Copy immutable `workspace_id` onto tasks for reports
- Comments partitioned by month in the same database
- Revisit at **10 TB** or **20,000 writes/s** of comments

???
The board is one index range scan plus small lookups, spread over replicas and a cache. Renames stay cheap because nothing is duplicated. The report uses an immutable denormalised workspace ID. Comments are the growth driver, so we name the threshold at which they move to a wide-column store fed by change data capture.

---

<!-- layout: bullets -->
# Failure modes
- Embedded arrays grow until updates crawl
- Denormalised copies drift after a partial update
- One hot partition throttles while others idle
- Years of document shapes rot every reader
- Dual-written second stores miss writes

???
These are the problems to plan for. Cap embedded arrays. Run reconciliation for copies. Choose partition keys that spread load. Version document shapes. And feed secondary stores from the change log of the system of record, not from dual writes.

---

<!-- layout: quiz -->
# Orders embed the product price. The price changes. What now?
- Bug: update every order with the new price
- Fine: the order records the price at purchase (correct)
- Switch orders to a key-value store
- Move prices into a graph database

???
Take a moment. The order should record what the customer paid, so the embedded price is a historical fact, not a stale copy. Denormalisation is only a problem when the copy is meant to track the current value.

---

<!-- layout: recap -->
# Recap
- Write access patterns with rates before choosing anything
- Relational is the default; it bets least on future queries
- Embed owned, bounded children; reference shared entities
- Key-based stores scale but fix queries into keys
- Denormalise on purpose and say how copies stay fresh
- Choose the product from requirements, then operations

???
That is data modeling. Next lesson, we look at transactions and isolation: what happens when many users change the same data at the same time, and which bugs each isolation level prevents.
