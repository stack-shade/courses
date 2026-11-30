---
title: "Common modeling patterns"
slug: "09-common-modeling-patterns"
number: 9
module: "schema-design"
summary: "Reusable designs for hierarchies, polymorphic links, soft deletes, audit history and multi-tenancy, with the failure modes of each."
objectives:
  - "Model hierarchies with adjacency lists, closure tables or materialized paths"
  - "Replace polymorphic associations with designs that keep foreign keys"
  - "Keep history with audit tables and avoid the traps of soft delete"
  - "Choose a multi-tenancy layout and enforce isolation with row-level security"
prerequisites: ["06-data-modeling", "08-data-types-and-keys"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Row Security Policies"
    url: "https://www.postgresql.org/docs/current/ddl-rowsecurity.html"
  - title: "PostgreSQL documentation: WITH Queries (Common Table Expressions)"
    url: "https://www.postgresql.org/docs/current/queries-with.html"
  - title: "PostgreSQL documentation: ltree"
    url: "https://www.postgresql.org/docs/current/ltree.html"
  - title: "PostgreSQL documentation: Trigger Functions (PL/pgSQL)"
    url: "https://www.postgresql.org/docs/current/plpgsql-trigger.html"
  - title: "PostgreSQL documentation: Schemas"
    url: "https://www.postgresql.org/docs/current/ddl-schemas.html"
---

## Why this matters

A project-management SaaS has 3,000 customer companies (tenants) in one PostgreSQL database. In one sprint the team ships four features:

- Nested folders, up to 12 levels deep, with a breadcrumb on every page.
- Comments that can attach to a task, a document or a folder.
- "Delete" that can be undone for 30 days.
- A change history that compliance can query.

Each feature looks small. Each one has a well-known pattern, and each pattern has a well-known way to fail. Folders built with a naive parent pointer need 12 queries per breadcrumb. Comments with a `(commentable_type, commentable_id)` pair have no foreign key, and orphaned comments pile up. Soft-deleted users block new sign-ups with the same email. And one missing `WHERE tenant_id = ?` in a new report shows customer A's tasks to customer B.

That last one is the most expensive bug a multi-tenant system can have. This lesson walks through the standard pattern for each problem, shows the SQL in PostgreSQL, and names the trade-offs, so you can choose on purpose instead of rediscovering them in production.

## Mental model

Every pattern in this lesson answers one question: **what does the database enforce, and what is left to application code?** Patterns that keep enforcement in the database (foreign keys, unique constraints, policies) fail loudly. Patterns that move it into code fail silently, usually in the one query someone forgot.

```mermaid
flowchart TD
    P["Modeling problem"] --> H["Tree of rows"]
    P --> M["Link to one of several tables"]
    P --> D["Undo and history"]
    P --> T["Many customers in one system"]
    H --> H1["Adjacency, closure, path"]
    M --> M1["Exclusive arc or supertable"]
    D --> D1["Archive or audit table"]
    T --> T1["tenant_id plus RLS"]
```

Notice that every leaf is a design where the database still checks the rule. That is the bias of this lesson: when two designs are close, prefer the one the database can enforce.

Plain many-to-many relationships were covered in lesson 06: a junction table with two foreign keys. The patterns below build on it.

## Hierarchies

Categories, folders, org charts and threaded comments are trees: each row has at most one parent. There are three common ways to store them, and they trade write cost against read cost.

### Adjacency list

Each row stores its parent's key:

```sql
CREATE TABLE category (
  category_id bigint PRIMARY KEY,
  parent_id   bigint REFERENCES category (category_id),
  name        text NOT NULL
);
CREATE INDEX ON category (parent_id);
```

It is the simplest design, the foreign key keeps it consistent, and moving a subtree is a one-row update of `parent_id`. Reading a whole subtree, or all ancestors for a breadcrumb, needs a **recursive CTE** (lesson 04):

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

Recursive CTEs work in PostgreSQL, SQLite (3.8.3 and later) and MySQL (8.0 and later). Each level is one more join step, so a 12-level tree takes 12 iterations. For shallow trees with an index on `parent_id` that is fast enough; for deep, wide trees read on every page view it can become the hot spot.

### Closure table

A **closure table** stores every ancestor-descendant pair, including each node paired with itself at depth 0:

```sql
CREATE TABLE category_closure (
  ancestor_id   bigint NOT NULL REFERENCES category (category_id),
  descendant_id bigint NOT NULL REFERENCES category (category_id),
  depth         int    NOT NULL CHECK (depth >= 0),
  PRIMARY KEY (ancestor_id, descendant_id)
);
CREATE INDEX ON category_closure (descendant_id);
```

Subtree and ancestor queries become a single indexed lookup with no recursion:

```sql
-- the whole subtree under category 2
SELECT descendant_id FROM category_closure WHERE ancestor_id = 2;
-- the breadcrumb for category 3, root first
SELECT ancestor_id FROM category_closure
WHERE descendant_id = 3 ORDER BY depth DESC;
```

Inserting a new leaf copies the parent's ancestor rows, one level deeper:

```sql
INSERT INTO category_closure (ancestor_id, descendant_id, depth)
SELECT ancestor_id, 7, depth + 1 FROM category_closure WHERE descendant_id = 3
UNION ALL
SELECT 7, 7, 0;
```

```anim
{
  "type": "table",
  "title": "Closure rows added for new leaf 7 under Laptops (3)",
  "columns": ["ancestor_id", "descendant_id", "depth"],
  "frames": [
    { "rows": [["7", "7", "0"]], "highlight": [[0, 2]], "caption": "Every node is its own ancestor at depth 0." },
    { "rows": [["7", "7", "0"], ["3", "7", "1"]], "highlight": [[1, 0]], "caption": "Its parent, Laptops, is an ancestor at depth 1." },
    { "rows": [["7", "7", "0"], ["3", "7", "1"], ["2", "7", "2"]], "highlight": [[2, 0]], "caption": "Copying the parent's rows adds Computers at depth 2." },
    { "rows": [["7", "7", "0"], ["3", "7", "1"], ["2", "7", "2"], ["1", "7", "3"]], "highlightRows": [3], "caption": "And Electronics at depth 3: four rows for a leaf at depth 3." }
  ]
}
```

Notice that a node at depth d needs d + 1 closure rows. The table grows with the sum of all depths: a balanced tree of 100,000 nodes with an average depth of 6 needs about 700,000 rows. Moving a subtree is the expensive operation: you delete the pairs that link the subtree to its old ancestors and insert pairs to the new ones, which touches (subtree size) × (ancestor count) rows. Closure tables also handle nodes with several parents (a DAG), which the other two designs cannot.

### Materialized path

A **materialized path** stores the chain of ancestor IDs as a string, such as `/1/2/3/`:

```sql
CREATE TABLE category_mp (
  category_id bigint PRIMARY KEY,
  path        text NOT NULL,
  name        text NOT NULL
);
CREATE INDEX ON category_mp (path text_pattern_ops);

SELECT name FROM category_mp WHERE path LIKE '/1/2/%';   -- subtree of 2
```

A prefix `LIKE` with `text_pattern_ops` can use a B-tree index (the operator class matters when the database collation is not `C`). The trailing slash stops `/1/2/` from matching `/1/23/`. Ancestors come from splitting the path, with no extra query. Sorting by `path` gives a depth-first order, handy for rendering.

The costs: nothing checks that the path matches reality, because the database cannot put a foreign key on part of a string. Moving a subtree rewrites the path of every descendant. PostgreSQL's `ltree` extension provides a dedicated path type with operators like `@>` (is ancestor of) and GiST index support; it still has the same consistency and move costs.

| Design | Subtree read | Ancestors read | Insert leaf | Move subtree | Database enforces |
|---|---|---|---|---|---|
| Adjacency list | Recursive CTE | Recursive CTE | 1 row | 1 row | Parent exists |
| Closure table | 1 indexed lookup | 1 indexed lookup | depth + 1 rows | Subtree × ancestors rows | Pairs reference real nodes |
| Materialized path | Prefix `LIKE` | Parse the path | 1 row | Every descendant | Nothing about the path |

A practical default: start with an adjacency list, because it is always consistent. Add a closure table when recursive reads become a measured problem, maintained in the same transaction as the adjacency list so the `parent_id` column remains the source of truth.

## Polymorphic associations

A comment can belong to a task, a document or a folder. Many frameworks offer a **polymorphic association** for this:

```sql
-- the pattern to avoid
CREATE TABLE comment (
  comment_id       bigint PRIMARY KEY,
  commentable_type text   NOT NULL,   -- 'task', 'document', 'folder'
  commentable_id   bigint NOT NULL,   -- id in whichever table
  body             text   NOT NULL
);
```

It is compact, but it has three problems:

- **No foreign key.** A foreign key must point at one table. Nothing stops `commentable_id` from pointing at a deleted task or a task that never existed, and `ON DELETE CASCADE` cannot clean up.
- **Typos are data.** `'Task'` and `'task'` are different types as far as the database is concerned.
- **Awkward joins.** Listing comments with their parent's title needs a `CASE` or three `LEFT JOIN`s with conditions on `commentable_type`, which planners handle poorly.

Three alternatives keep foreign keys:

```mermaid
flowchart LR
    C1["comment"] -->|"task_id"| T[task]
    C1 -->|"document_id"| D[document]
    C1 -->|"folder_id"| F[folder]
    C2["comment"] -->|"item_id"| I["item supertable"]
    T -->|"item_id"| I
    D -->|"item_id"| I
```

Notice the two shapes. On the left, the comment has one nullable foreign key per parent type: an **exclusive arc**. On the right, every commentable table shares a parent row in an `item` supertable, and comments point at that.

**Exclusive arc.** One nullable foreign key per target, plus a check that exactly one is set:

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

`num_nonnulls` is a PostgreSQL function; in SQLite or MySQL, write the check as a sum of `CASE WHEN ... IS NOT NULL THEN 1 ELSE 0 END`. This design is ideal for 2 to 5 target types. Adding a type is a migration that adds a column and changes the check.

**Supertable.** Create `item (item_id)` and give `task`, `document` and `folder` an `item_id` that references it. Comments, tags and attachments reference `item`. It scales to many types and many features, at the cost of an extra insert per entity.

**Separate tables.** `task_comment`, `document_comment`, `folder_comment`, each with a normal foreign key. Simple and fast; the cost is duplicated code and a `UNION ALL` for "all comments by user X".

## Soft delete and audit history

### Soft delete and its pitfalls

**Soft delete** marks a row as deleted instead of removing it, usually with a `deleted_at timestamptz` column. It makes undo trivial. It also quietly breaks several things the database used to do for you:

- **Every query must filter.** Every `SELECT`, join and aggregate needs `WHERE deleted_at IS NULL`. One forgotten filter shows deleted data. Views or row-level security can apply the filter centrally.
- **Unique constraints break.** A deleted user still holds `alice@example.com`, so Alice cannot sign up again. Fix it with a partial unique index that only covers live rows:

```sql
CREATE UNIQUE INDEX account_email_live
  ON account (lower(email)) WHERE deleted_at IS NULL;
```

PostgreSQL and SQLite support partial indexes; MySQL does not, so MySQL designs often use a generated column that is `NULL` for deleted rows and put the unique index on that.
- **Foreign keys stop meaning "exists".** Tasks still reference a soft-deleted project. `ON DELETE CASCADE` never fires, because nothing was deleted. Each child table needs its own soft delete, applied by code or a trigger.
- **The table keeps growing.** Dead rows stay in indexes and caches. If 40% of rows are deleted, every index is bigger than it needs to be.
- **Erasure requests.** Privacy laws such as the GDPR can require real deletion of personal data. A row with `deleted_at` set has not been erased.

The alternative that avoids most of these: **delete for real, and move the row to an archive table** in the same transaction (or let the audit table below hold the old version). Live tables stay clean, constraints keep their meaning, and undo copies the row back.

### Audit tables

An **audit table** records every change to the rows you care about: what changed, the old and new values, who and when. A trigger writes it, so no code path can skip it:

```sql
CREATE TABLE audit_log (
  audit_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  table_name  text        NOT NULL,
  row_pk      text        NOT NULL,
  op          text        NOT NULL CHECK (op IN ('INSERT', 'UPDATE', 'DELETE')),
  old_row     jsonb,
  new_row     jsonb,
  changed_by  text        NOT NULL
              DEFAULT coalesce(current_setting('app.user_id', true), current_user),
  changed_at  timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION audit_price() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    INSERT INTO audit_log (table_name, row_pk, op, new_row)
    VALUES (TG_TABLE_NAME, NEW.product_id::text, TG_OP, to_jsonb(NEW));
  ELSIF TG_OP = 'UPDATE' THEN
    INSERT INTO audit_log (table_name, row_pk, op, old_row, new_row)
    VALUES (TG_TABLE_NAME, NEW.product_id::text, TG_OP, to_jsonb(OLD), to_jsonb(NEW));
  ELSE
    INSERT INTO audit_log (table_name, row_pk, op, old_row)
    VALUES (TG_TABLE_NAME, OLD.product_id::text, TG_OP, to_jsonb(OLD));
  END IF;
  RETURN NULL;  -- the result of an AFTER row trigger is ignored
END $$;

CREATE TRIGGER price_audit AFTER INSERT OR UPDATE OR DELETE ON price
FOR EACH ROW EXECUTE FUNCTION audit_price();
```

The application sets the acting user once per transaction with `SELECT set_config('app.user_id', 'user-42', true)`; the `true` makes the setting local to the transaction, which matters when connections are pooled. `EXECUTE FUNCTION` is the PostgreSQL 11+ spelling; older versions use `EXECUTE PROCEDURE`.

Things to decide up front:

- **Retention and size.** An audit row per change can outgrow the table it audits. Partition the audit table by month and drop or archive old partitions.
- **Write cost.** Every audited write becomes two writes. Audit the tables that matter, not every table.
- **Append-only.** Grant the application `INSERT` but not `UPDATE` or `DELETE` on `audit_log`, so the history cannot be quietly edited.
- **Query shape.** JSON snapshots are flexible but awkward to query. If people often ask "what was the price on 1 March?", a typed history table with `valid_from` and `valid_to` columns answers that directly.

## Multi-tenancy

A **tenant** is one customer organisation in a shared system. There are three standard layouts, and they trade isolation against cost and operational effort.

```mermaid
flowchart LR
    A["App"] --> S1["Shared tables, tenant_id"]
    A --> S2["Schema per tenant"]
    A --> S3["Database per tenant"]
    S1 --> I1["Isolation by policy"]
    S2 --> I2["Isolation by search_path"]
    S3 --> I3["Isolation by connection"]
```

Notice that isolation gets stronger from top to bottom, and so does the number of things you operate: one schema, thousands of schemas, or thousands of databases.

### Shared tables with tenant_id and row-level security

Every tenant-owned table has a `tenant_id` column, and every query filters on it. This is the cheapest layout and the easiest to operate: one schema, one migration, one connection pool. Its risk is the forgotten filter.

Two database features remove most of that risk.

**Composite keys that include `tenant_id`** stop a row in one tenant from referencing a row in another:

```sql
CREATE TABLE project (
  tenant_id  bigint NOT NULL,
  project_id bigint GENERATED ALWAYS AS IDENTITY,
  name       text   NOT NULL,
  PRIMARY KEY (tenant_id, project_id)
);
CREATE TABLE task (
  tenant_id  bigint NOT NULL,
  task_id    bigint GENERATED ALWAYS AS IDENTITY,
  project_id bigint NOT NULL,
  title      text   NOT NULL,
  PRIMARY KEY (tenant_id, task_id),
  FOREIGN KEY (tenant_id, project_id) REFERENCES project (tenant_id, project_id)
);
```

**Row-level security (RLS)** makes PostgreSQL add the tenant filter to every query on the table, for every role it applies to:

```sql
ALTER TABLE project ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON project
  USING      (tenant_id = nullif(current_setting('app.tenant_id', true), '')::bigint)
  WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::bigint);

-- per request, inside a transaction:
BEGIN;
SET LOCAL app.tenant_id = '1';
SELECT * FROM project;   -- only tenant 1's rows
COMMIT;
```

`USING` filters rows that are read, updated or deleted; `WITH CHECK` rejects inserted or updated rows that would belong to another tenant. If the setting is missing, `nullif(..., '')` turns it into `NULL`, the comparison is never true, and the query returns nothing instead of everything.

```anim
{
  "type": "graph",
  "title": "A request under row-level security",
  "nodes": [
    { "id": "u", "label": "Request", "col": 0, "row": 1 },
    { "id": "a", "label": "App", "col": 1, "row": 1 },
    { "id": "s", "label": "SET LOCAL", "col": 2, "row": 0 },
    { "id": "q", "label": "SELECT", "col": 2, "row": 2 },
    { "id": "p", "label": "Policy", "col": 3, "row": 1 },
    { "id": "t", "label": "project", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "u", "to": "a", "label": "tenant 1" },
    { "from": "a", "to": "s" },
    { "from": "a", "to": "q" },
    { "from": "q", "to": "p" },
    { "from": "p", "to": "t", "label": "tenant_id = 1" }
  ],
  "frames": [
    { "active": ["u", "a"], "edges": [["u", "a"]], "caption": "The app authenticates the request as tenant 1." },
    { "active": ["a", "s"], "edges": [["a", "s"]], "status": { "s": "tenant=1" }, "caption": "It sets app.tenant_id for this transaction only." },
    { "active": ["a", "q"], "edges": [["a", "q"]], "caption": "The query itself has no tenant filter, by mistake." },
    { "active": ["q", "p", "t"], "edges": [["q", "p"], ["p", "t"]], "status": { "t": "1 row" }, "caption": "The policy adds tenant_id = 1, so only tenant 1's rows return." }
  ]
}
```

Notice that the forgotten filter in step three did not leak anything. The policy is the safety net, and application filters remain useful for index use and clarity.

RLS details that cause real incidents:

- **Superusers and roles with `BYPASSRLS` always bypass policies.** The table owner also bypasses them unless you run `ALTER TABLE ... FORCE ROW LEVEL SECURITY`. Connect the application as a separate, non-owner role.
- **Use `SET LOCAL` or `set_config(..., true)` with connection pools.** A plain `SET` survives the transaction, and the next request on that pooled connection inherits the previous tenant.
- **Index for the policy.** Lead indexes with `tenant_id` so the added filter is cheap.

MySQL has no row-level security, so shared-table designs there rely on composite keys, views and careful query layers. SQLite is usually one database per user or tenant by nature.

### Schema per tenant

Each tenant gets a PostgreSQL schema (`tenant_0042.project`, `tenant_0043.project`) and the app sets `search_path` per request. Isolation is stronger, per-tenant backup and restore are easier, and a noisy tenant's data is physically separate. The costs grow with tenant count: every migration runs once per schema, so 3,000 tenants means 3,000 runs that can fail halfway; the system catalogs grow with every table times every tenant; and cross-tenant reporting needs a `UNION` over thousands of schemas.

### Database per tenant

Each tenant gets its own database, often on shared servers. This gives the strongest isolation, per-tenant encryption keys, data residency and easy deletion. It costs the most: a connection pool per database, migrations fanned out to every database, and monitoring for each. It fits a few hundred large customers better than 100,000 small ones.

A common path is hybrid: small tenants in shared tables with RLS, and the largest or most regulated tenants moved to their own database, using the same schema.

## Worked example

The project-management SaaS from the opening applies the patterns with illustrative numbers: 3,000 tenants, 40 million tasks, 1.5 million folders up to 12 levels deep, and 600 page views per second that show a folder breadcrumb.

**Step 1: tenancy.** 2,950 tenants are small; 50 enterprise tenants hold 60% of the data. Choose shared tables with `tenant_id` and RLS for all, with a documented path to a dedicated database for any tenant over 5 million tasks. Every primary key becomes `(tenant_id, id)` and every foreign key includes `tenant_id`.

**Step 2: folders.** Keep `parent_id` as the source of truth. A breadcrumb by recursive CTE costs up to 12 iterations, and at 600 views per second that is 7,200 iterations per second. Add a closure table: 1.5 million folders × an average depth of 5 ≈ 9 million closure rows, maintained in the same transaction as `parent_id`. The breadcrumb becomes one indexed read. Moving a subtree of 2,000 folders under a new parent whose chain to the root holds 4 folders inserts about 2,000 × 4 = 8,000 closure rows and deletes a similar number, which is acceptable for a rare action.

**Step 3: comments.** Comments attach to tasks, documents and folders: three types. Use an exclusive arc with three nullable foreign keys, each `(tenant_id, x_id)`, and the `num_nonnulls` check. Deleting a task now cascades to its comments.

**Step 4: undo for 30 days.** Instead of `deleted_at`, deletes move rows to `deleted_task` and `deleted_document` archive tables in the same transaction. A nightly job removes archive rows older than 30 days. The live tables keep plain unique constraints and real foreign keys.

**Step 5: history.** Audit `task` and `document` with the trigger pattern, partitioned by month, retained for 13 months. At an illustrative 300 writes per second, that is about 26 million audit rows per day, so monthly partitions of roughly 800 million rows can be dropped in one statement instead of deleted row by row.

**Step 6: test isolation.** An automated test connects as the application role, sets tenant A, and runs every report query; it fails if any row with tenant B's ID appears. Another test confirms the app role is not the table owner and lacks `BYPASSRLS`.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Adjacency list | Always consistent, cheap moves | Recursive reads | Shallow trees, frequent moves |
| Closure table | Fast subtree and ancestor reads, DAGs | Extra rows, costly moves | Deep trees read far more than moved |
| Materialized path | Simple prefix reads, natural ordering | No consistency check, costly moves | Read-mostly trees, often with ltree |
| Exclusive arc | Real foreign keys | One column per type | 2 to 5 target types |
| Soft delete column | Instant undo | Filters everywhere, broken uniqueness and cascades | Short-lived undo on a few tables |
| Archive table | Clean live tables | Extra copy on delete | Undo or retention with clean constraints |
| Shared tables with RLS | Cheapest, one migration | Noisy neighbours, policy discipline | Many small tenants |
| Schema per tenant | Stronger isolation, easy per-tenant restore | Migrations × tenants, catalog bloat | Hundreds to low thousands of tenants |
| Database per tenant | Strongest isolation, residency | Highest operational cost | Few large or regulated tenants |

Failure modes:

- **Pooled connection leaks a tenant.** A session-level `SET app.tenant_id` stays on the connection, and the next request sees the previous tenant's data. Always use transaction-local settings.
- **Closure table drift.** Code that updates `parent_id` but not the closure table leaves breadcrumbs wrong. Update both in one transaction, and run a check that rebuilds the closure from `parent_id` and compares.
- **Audit table outgrows the database.** Without partitions and retention, the audit log becomes the largest table and slows backups.

## Common mistakes

- **Polymorphic `(type, id)` columns:** no foreign key, so orphans and typos accumulate. Use an exclusive arc or a supertable.
- **Plain unique constraints with soft delete:** deleted rows block new ones with the same value. Use a partial unique index on live rows, or archive on delete.
- **Trusting `ON DELETE CASCADE` with soft delete:** nothing is deleted, so nothing cascades. Soft delete children explicitly, or delete for real into an archive.
- **Connecting the app as the table owner with RLS:** owners bypass policies unless `FORCE ROW LEVEL SECURITY` is set, so the policy silently does nothing. Use a separate non-owner role.
- **Foreign keys without `tenant_id`:** a task can reference another tenant's project. Include `tenant_id` in every key and foreign key.
- **Schema per tenant without migration tooling:** one failed migration leaves tenants on different schema versions. Track the version per schema and make migrations resumable.

## In an interview

These patterns appear inside larger designs: "comments on many object types", "folders", "how do you isolate customers?" Interviewers listen for named trade-offs and for what the database enforces.

A strong answer picks a hierarchy design from the read and move patterns, avoids polymorphic foreign keys, treats soft delete with care, and for multi-tenancy chooses a layout from tenant count and size, with RLS or equivalent as a safety net.

Likely follow-ups:

- **"How do you get all descendants of a node quickly?"** A closure table gives one indexed lookup. With an adjacency list, use a recursive CTE, which is fine for shallow trees.
- **"What breaks with soft delete?"** Every query needs a filter, unique constraints and cascades stop working, tables bloat, and real erasure still needs a hard delete.
- **"One tenant is 100 times bigger than the rest. What now?"** Move it to its own database or shard with the same schema, and route by tenant at the connection layer.

## Practice

1. A tree of 50,000 nodes has an average depth of 8. How many closure table rows does it need, roughly?

> [!TIP]
> **Answer:** Each node at depth d has d + 1 rows (itself plus d ancestors). With an average depth of 8, that is about 50,000 × 9 = 450,000 rows.

2. Users are soft-deleted with `deleted_at`. Write the PostgreSQL index that lets a new user take a deleted user's email.

> [!TIP]
> **Answer:** `CREATE UNIQUE INDEX user_email_live ON app_user (lower(email)) WHERE deleted_at IS NULL;` Only live rows take part in uniqueness, so deleted rows no longer block the address.

3. An app sets `SET app.tenant_id = '7'` at the start of each request, using a connection pool. Requests without a tenant (health checks) sometimes return data. Why, and what is the fix?

> [!TIP]
> **Answer:** A plain `SET` lasts for the session, so a pooled connection keeps tenant 7 for the next request. Use `SET LOCAL` or `set_config('app.tenant_id', '7', true)` inside the request's transaction, and write the policy so a missing setting matches no rows.

## Recap

- Prefer patterns the database can enforce: foreign keys, unique constraints and policies fail loudly.
- Trees: adjacency list for simplicity and cheap moves; closure table for fast reads; materialized path for simple prefix reads without consistency checks.
- Avoid `(type, id)` polymorphic links; use an exclusive arc with a `num_nonnulls` check, a supertable or separate tables.
- Soft delete breaks uniqueness, cascades and erasure; partial unique indexes help, and archive tables avoid most of it.
- Audit with triggers into an append-only, partitioned table, with the user passed as a transaction-local setting.
- Multi-tenancy: shared tables with `tenant_id`, composite keys and RLS for many small tenants; schema or database per tenant for stronger isolation at higher operating cost.

## Further reading

- [PostgreSQL documentation: Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html): `USING` and `WITH CHECK`, owner and `BYPASSRLS` behaviour, and `FORCE ROW LEVEL SECURITY`.
- [PostgreSQL documentation: WITH Queries](https://www.postgresql.org/docs/current/queries-with.html): recursive CTEs for adjacency-list hierarchies, including cycle handling.
- [PostgreSQL documentation: ltree](https://www.postgresql.org/docs/current/ltree.html): a materialized-path type with ancestor operators and index support.
- [PostgreSQL documentation: Trigger Functions](https://www.postgresql.org/docs/current/plpgsql-trigger.html): `TG_OP`, `OLD` and `NEW`, and an audit trigger example.
- [PostgreSQL documentation: Schemas](https://www.postgresql.org/docs/current/ddl-schemas.html): schemas and `search_path`, the basis of schema-per-tenant designs.
