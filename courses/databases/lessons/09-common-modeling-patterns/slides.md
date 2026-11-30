---
title: "Common modeling patterns"
subtitle: "Module 2: Schema design"
---

<!-- layout: title -->
# Common modeling patterns
Trees, polymorphic links, soft deletes, audit history and multi-tenancy.

???
Almost every app needs these five patterns. For each one we look at the standard designs, the SQL in PostgreSQL, and the way each design fails in production.

---

<!-- layout: numbers -->
# One sprint, four small features
- **12** folder levels behind every breadcrumb
- **3** object types that take comments
- **30 days** of undo after delete
- **3,000** tenants sharing one database

???
Nested folders, comments on several object types, undoable delete and a change history look like small features. Each has a known pattern and a known failure. The worst one is a missing tenant filter that shows one customer's data to another.

---

<!-- layout: statement -->
# Prefer designs the database can enforce
Constraints and policies fail loudly; application conventions fail silently.

???
This is the bias for the whole lesson. When two designs are close, pick the one where a foreign key, a unique constraint or a policy still checks the rule. The silent failures are the ones that reach customers.

---

<!-- layout: section -->
# Hierarchies
Three ways to store a tree.

???
Categories, folders and org charts are trees. The three classic designs trade read cost against write and move cost.

---

<!-- layout: code -->
# Adjacency list plus a recursive CTE
```sql
WITH RECURSIVE subtree AS (
  SELECT category_id, name, 0 AS depth
  FROM category WHERE category_id = 2
  UNION ALL
  SELECT c.category_id, c.name, s.depth + 1
  FROM category c JOIN subtree s ON c.parent_id = s.category_id
)
SELECT * FROM subtree;
```

???
Each row stores its parent ID, and a foreign key keeps it consistent. Moving a subtree is a one-row update. Reading a subtree takes one recursion step per level, which is fine for shallow trees and can become a hot spot for deep ones read on every page.

---

<!-- layout: anim -->
# Closure rows for a new leaf

```anim
{
  "type": "table",
  "title": "Leaf 7 added under node 3",
  "columns": ["ancestor", "descendant", "depth"],
  "frames": [
    { "rows": [["7", "7", "0"]], "caption": "Every node is its own ancestor at depth 0." },
    { "rows": [["7", "7", "0"], ["3", "7", "1"]], "highlight": [[1, 0]], "caption": "The parent is an ancestor at depth 1." },
    { "rows": [["7", "7", "0"], ["3", "7", "1"], ["2", "7", "2"], ["1", "7", "3"]], "highlightRows": [2, 3], "caption": "Copying the parent's ancestors adds the rest, one level deeper." }
  ]
}
```

A node at depth d has d + 1 closure rows.

???
A closure table stores every ancestor and descendant pair. To add a leaf, you copy the parent's ancestor rows with depth plus one, and add the self row. Then any subtree or breadcrumb is one indexed lookup, at the cost of extra rows and expensive subtree moves.

---

<!-- layout: compare -->
# Closure table versus materialized path
## Closure table
- One indexed lookup for subtree or ancestors
- Foreign keys on every pair
- Moves touch subtree × ancestors rows
## Materialized path
- `path LIKE '/1/2/%'` with a prefix index
- Nothing checks the path is right
- Moves rewrite every descendant path

???
Both make reads fast. The closure table keeps foreign keys and handles nodes with several parents. The materialized path is simpler but the database cannot verify a string, so it can drift. A good default is an adjacency list as the source of truth, plus a closure table when reads demand it.

---

<!-- layout: section -->
# Polymorphic links
A comment on a task, a document or a folder.

???
Frameworks often offer a type column plus an ID column. Let us see why that is a trap and what to do instead.

---

<!-- layout: diagram -->
# Two shapes that keep foreign keys
```mermaid
flowchart LR
    C1["comment"] -->|"task_id"| T[task]
    C1 -->|"document_id"| D[document]
    C2["comment"] -->|"item_id"| I["item"]
    T -->|"item_id"| I
    D -->|"item_id"| I
```
Exclusive arc on the left, supertable on the right.

???
A type and ID pair cannot have a foreign key, so orphans and typos pile up and cascades cannot clean up. An exclusive arc gives each target its own nullable foreign key with a check that exactly one is set. A supertable gives every commentable entity a row in a shared item table that comments reference.

---

<!-- layout: code -->
# The exclusive arc
```sql
CREATE TABLE comment (
  comment_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  task_id     bigint REFERENCES task (task_id) ON DELETE CASCADE,
  document_id bigint REFERENCES document (document_id) ON DELETE CASCADE,
  folder_id   bigint REFERENCES folder (folder_id) ON DELETE CASCADE,
  body        text NOT NULL,
  CHECK (num_nonnulls(task_id, document_id, folder_id) = 1)
);
```

???
Each target gets a real foreign key, so deleting a task cascades to its comments. The check enforces that exactly one target is set. num_nonnulls is PostgreSQL; in SQLite or MySQL you sum CASE expressions instead.

---

<!-- layout: bullets -->
# What soft delete breaks
- Every query needs `WHERE deleted_at IS NULL`
- Unique constraints block reuse: fix with a **partial unique index**
- Cascades never fire; foreign keys stop meaning "exists"
- Tables bloat, and erasure laws still need real deletes

???
A deleted_at column makes undo easy and quietly disables things the database did for you. One forgotten filter shows deleted data. A deleted user blocks sign-up with the same email. Often the better design is to delete for real and copy the row to an archive table in the same transaction.

---

<!-- layout: bullets -->
# Audit tables done right
- An `AFTER` row trigger writes old and new rows as `jsonb`
- Pass the user with `set_config('app.user_id', ..., true)`
- Grant `INSERT` only: append-only history
- Partition by month; drop old partitions

???
A trigger means no code path can skip the audit. The acting user travels in a transaction-local setting so pooled connections do not mix users. Make the table append-only, and partition it so retention is a cheap partition drop instead of a huge delete.

---

<!-- layout: section -->
# Multi-tenancy
Many customers, one system.

???
Now the most expensive bug class: one tenant seeing another tenant's data. We compare three layouts and then look at row-level security.

---

<!-- layout: compare -->
# Shared tables versus separate schemas or databases
## Shared tables, tenant_id
- Cheapest; one migration, one pool
- Composite keys include `tenant_id`
- RLS as the safety net
## Schema or database per tenant
- Stronger isolation, easy per-tenant restore
- Migrations run once per tenant
- Higher cost per tenant

???
Shared tables suit many small tenants. Schema per tenant isolates better but turns every migration into thousands of runs. Database per tenant isolates best and costs the most, which suits a few large or regulated customers. Many systems mix them.

---

<!-- layout: anim -->
# Row-level security catches a missing filter

```anim
{
  "type": "graph",
  "title": "A request under RLS",
  "nodes": [
    { "id": "a", "label": "App", "col": 0, "row": 1 },
    { "id": "s", "label": "SET LOCAL", "col": 1, "row": 0 },
    { "id": "q", "label": "SELECT", "col": 1, "row": 2 },
    { "id": "p", "label": "Policy", "col": 2, "row": 1 },
    { "id": "t", "label": "project", "col": 3, "row": 1 }
  ],
  "edges": [
    { "from": "a", "to": "s" },
    { "from": "a", "to": "q" },
    { "from": "q", "to": "p" },
    { "from": "p", "to": "t", "label": "tenant_id = 1" }
  ],
  "frames": [
    { "active": ["a", "s"], "edges": [["a", "s"]], "status": { "s": "tenant=1" }, "caption": "The app sets the tenant for this transaction." },
    { "active": ["a", "q"], "edges": [["a", "q"]], "caption": "The query forgets its tenant filter." },
    { "active": ["q", "p", "t"], "edges": [["q", "p"], ["p", "t"]], "status": { "t": "1 row" }, "caption": "The policy adds the filter; nothing leaks." }
  ]
}
```

???
The app sets app dot tenant ID with SET LOCAL, so it ends with the transaction. The query forgets its WHERE clause, which happens in real code. PostgreSQL applies the policy anyway, so only tenant one's rows come back.

---

<!-- layout: bullets -->
# RLS details that cause incidents
- Superusers and `BYPASSRLS` roles skip policies
- Table owners skip them unless **FORCE ROW LEVEL SECURITY**
- Plain `SET` leaks across pooled requests: use `SET LOCAL`
- Missing setting should match **no** rows

???
Connect the application as a non-owner role without BYPASSRLS, or the policy does nothing. Use transaction-local settings, because a session setting stays on a pooled connection for the next request. And write the policy with nullif so an unset tenant returns nothing rather than an error or everything.

---

<!-- layout: quiz -->
# A deleted user blocks sign-up with the same email. Best PostgreSQL fix?
- Drop the unique constraint
- A unique index on `lower(email)` `WHERE deleted_at IS NULL` (correct)
- Append a random suffix to deleted emails
- Store emails in a separate table without constraints

???
A partial unique index enforces uniqueness only among live rows, so deleted rows no longer block the address. Dropping the constraint invites duplicates, and rewriting emails destroys data. MySQL lacks partial indexes, so there you use a generated column that is null for deleted rows.

---

<!-- layout: recap -->
# Recap
- Trees: adjacency list, closure table or materialized path
- Replace `(type, id)` links with an exclusive arc or supertable
- Soft delete breaks uniqueness and cascades; consider archive tables
- Audit with triggers into append-only, partitioned tables
- Tenancy: `tenant_id` in every key, RLS as the safety net

???
Each of these patterns keeps the database in charge of the rule. Next lesson we change a live schema safely with migrations, expand and contract, concurrent indexes and batched backfills.
