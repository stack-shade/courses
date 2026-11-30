---
title: "Design a multi-tenant SaaS database"
slug: "02-multi-tenant-saas-database"
number: 2
level: "intermediate"
summary: "Store data for 5,000 customer organisations with strict isolation, per-tenant limits, safe migrations and a path from shared tables to dedicated databases for the largest tenants."
afterLesson: "10-schema-migrations"
estimatedMinutes: 45
status: "review"
sources:
  - title: "PostgreSQL documentation: row security policies"
    url: "https://www.postgresql.org/docs/current/ddl-rowsecurity.html"
  - title: "PostgreSQL documentation: CREATE POLICY"
    url: "https://www.postgresql.org/docs/current/sql-createpolicy.html"
  - title: "PostgreSQL documentation: configuration functions (set_config, current_setting)"
    url: "https://www.postgresql.org/docs/current/functions-admin.html"
  - title: "PostgreSQL documentation: logical replication"
    url: "https://www.postgresql.org/docs/current/logical-replication.html"
  - title: "Microsoft Learn: multi-tenant SaaS database tenancy patterns"
    url: "https://learn.microsoft.com/en-us/azure/azure-sql/database/saas-tenancy-app-design-patterns"
---

## The problem

A company sells a task-tracking app to businesses. Each business that signs up is a **tenant**: an organisation with its own members, projects, tasks and comments. Today there are 5,000 tenants. Most are small teams of 5 to 20 people. A handful are large companies with thousands of members, and the biggest one alone produces about 5% of all rows.

Every tenant expects three things, even if they never say them out loud:

1. **I never see anyone else's data**, and nobody sees mine. One leaked task title is a security incident.
2. **Another customer cannot slow me down.** When the largest tenant runs a huge export, a 5-person team should not notice.
3. **I get what my plan promises**, and no more: the free plan allows 3 projects, the team plan 50.

The business wants one more thing: cheap onboarding. A new free tenant must cost close to nothing, because most of them never pay.

Your job is to design the database layout: where each tenant's rows live, how isolation is enforced, how limits are checked, how the schema changes over time, and how the design grows when a single tenant outgrows its neighbours.

## Requirements

### Functional

- Tenants sign up, choose a plan and invite members. One person (an **account**) can belong to several tenants.
- Each tenant has projects; each project has tasks with a per-project number such as `WEB-142`; tasks have comments.
- Members list tasks on a board, filter by assignee and status, and open a task with its comments.
- Plans limit members, projects, storage and API calls per minute.
- A tenant can export all of its data and can be deleted completely on request.
- Operators can move a tenant from shared infrastructure to a dedicated database.

### Non-functional

- **Isolation:** a bug in one query must not be able to return another tenant's rows. Defence in depth, not one `WHERE` clause.
- **Fairness:** p99 board load under 200 ms at the database for every tenant, including during another tenant's heavy work.
- **Cost:** a new tenant adds a few rows, not a new database or new tables.
- **Operability:** one schema migration process for all tenants; no downtime for routine changes.

## Estimates

All figures are illustrative assumptions. Skew is the important feature, so the estimates track the median tenant and the largest one separately.

**Tenants and people**

- 5,000 tenants. Median 12 members; the largest has 20,000.
- 300,000 accounts in total, about 330,000 memberships.

**Rows and size**

- Tasks: the median tenant has 5,000; the mean is much higher because of the large tenants. Total **200 million tasks**.
- A task row with a short description averages about 500 bytes: 200 M × 500 B = **100 GB**.
- Comments: about 3 per task, so **600 million** at about 300 bytes: **180 GB**.
- Indexes: about 60% on top of table data, roughly **170 GB**.
- Total: about **450 GB** today, growing about 40% a year.
- The largest tenant: 5% of rows, so about **22 GB** including indexes.

**Traffic**

- About 30% of accounts are active on a weekday: 90,000 people.
- Each makes about 200 API requests a day: 18 M requests a day, about **210 per second** on average.
- Work happens in office hours across a few time zones, so peak is about 4× average: **850 requests per second**.
- About 5 queries per request: roughly **4,000 queries per second** at peak, about 10% of them writes.
- The largest tenant generates about 15% of traffic. One tenant's export can scan 22 GB.

The conclusion: the total fits on one large PostgreSQL server today, with replicas for reads. The risk is not size. It is **skew**: one tenant much bigger than the rest, sharing a buffer cache, I/O and connections with 4,999 small ones.

## API

The application runs these queries and transactions. Every one of them starts from a known tenant: the tenant is part of the URL (`/t/acme/...`) and the session proves the user is a member.

| # | Operation | Kind | Notes |
|---|---|---|---|
| Q1 | Board: tasks in a project by status, most recently updated first | read | hottest query |
| Q2 | Task detail with comments | read | 2 queries |
| Q3 | My open tasks across projects in this tenant | read | uses a partial index |
| T1 | Create task with the next per-project number | transaction | short row lock on the project |
| T2 | Invite member, checking the plan limit | transaction | conditional update on usage |
| T3 | Export tenant | long read | runs on a replica |
| T4 | Delete tenant | batched deletes | background job |

```sql
-- Q1: board columns for one project
SELECT id, number, title, status, assignee_id, updated_at
FROM tasks
WHERE tenant_id = $1 AND project_id = $2 AND status = $3
ORDER BY updated_at DESC
LIMIT 50;

-- T1: create a task with a gap-free number per project
BEGIN;
WITH n AS (
  UPDATE projects
  SET next_task_number = next_task_number + 1
  WHERE tenant_id = $1 AND id = $2
  RETURNING next_task_number - 1 AS num
)
INSERT INTO tasks (tenant_id, project_id, number, title, created_by)
SELECT $1, $2, num, $3, $4 FROM n
RETURNING id, number;
COMMIT;
```

T1 deserves a note. A sequence would be faster, but sequences are shared across all projects and leave gaps after rollbacks. Users expect `WEB-142` to follow `WEB-141`. Updating a counter on the project row gives gap-free numbers per project. The cost is that task creation in one project is serialised on that row, which is fine at a few writes per second per project.

## Data model

The model has two parts. The **control plane** knows about tenants: their plan, status and which database cluster holds their data. The **tenant data** holds everything a tenant creates, and every one of those tables starts with `tenant_id`.

```mermaid
flowchart LR
    PL[plans] --- T[tenants]
    T --- M[memberships]
    A[accounts] --- M
    T --- P[projects]
    P --- TK[tasks]
    M --- TK
    TK --- C[comments]
    T --- U[tenant_usage]
```

Notice that `memberships` sits between accounts and tenant data. Tasks reference a membership `(tenant_id, account_id)`, not an account, so a task can only be assigned to someone who belongs to the same tenant.

The full DDL, tested on PostgreSQL 10:

```sql
-- Control plane ------------------------------------------------------------
CREATE TABLE plans (
  id                text PRIMARY KEY,                  -- 'free', 'team', 'enterprise'
  max_members       integer NOT NULL CHECK (max_members > 0),
  max_projects      integer NOT NULL CHECK (max_projects > 0),
  max_storage_bytes bigint  NOT NULL CHECK (max_storage_bytes > 0),
  api_calls_per_min integer NOT NULL CHECK (api_calls_per_min > 0)
);

CREATE TABLE tenants (
  id             bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  slug           text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]{3,40}$'),
  name           text NOT NULL,
  plan_id        text NOT NULL REFERENCES plans (id),
  status         text NOT NULL DEFAULT 'active'
                 CHECK (status IN ('active', 'read_only', 'suspended', 'deleting')),
  cluster        text NOT NULL DEFAULT 'shared-01',   -- where this tenant's rows live
  schema_version integer NOT NULL DEFAULT 0,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX tenants_cluster_idx ON tenants (cluster);

CREATE TABLE accounts (
  id         bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  email      text NOT NULL,
  full_name  text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX accounts_email_key ON accounts (lower(email));

-- Tenant data: every table starts with tenant_id ---------------------------
CREATE TABLE memberships (
  tenant_id  bigint NOT NULL REFERENCES tenants (id),
  account_id bigint NOT NULL REFERENCES accounts (id),
  role       text NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'guest')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, account_id)
);
CREATE INDEX memberships_account_idx ON memberships (account_id);

CREATE TABLE projects (
  tenant_id        bigint NOT NULL REFERENCES tenants (id),
  id               bigint GENERATED BY DEFAULT AS IDENTITY,
  key              text NOT NULL CHECK (key ~ '^[A-Z]{2,10}$'),
  name             text NOT NULL,
  next_task_number integer NOT NULL DEFAULT 1,
  archived_at      timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, key)
);

CREATE TABLE tasks (
  tenant_id   bigint NOT NULL,
  id          bigint GENERATED BY DEFAULT AS IDENTITY,
  project_id  bigint NOT NULL,
  number      integer NOT NULL,
  title       text NOT NULL CHECK (length(title) BETWEEN 1 AND 500),
  description text NOT NULL DEFAULT '',
  status      text NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'doing', 'done')),
  assignee_id bigint,
  created_by  bigint NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, project_id, number),
  FOREIGN KEY (tenant_id, project_id) REFERENCES projects (tenant_id, id),
  FOREIGN KEY (tenant_id, assignee_id) REFERENCES memberships (tenant_id, account_id),
  FOREIGN KEY (tenant_id, created_by) REFERENCES memberships (tenant_id, account_id)
);
CREATE INDEX tasks_project_board_idx
  ON tasks (tenant_id, project_id, status, updated_at DESC);
CREATE INDEX tasks_assignee_open_idx
  ON tasks (tenant_id, assignee_id) WHERE status <> 'done';

CREATE TABLE comments (
  tenant_id  bigint NOT NULL,
  id         bigint GENERATED BY DEFAULT AS IDENTITY,
  task_id    bigint NOT NULL,
  author_id  bigint NOT NULL,
  body       text NOT NULL CHECK (length(body) <= 20000),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, task_id) REFERENCES tasks (tenant_id, id) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, author_id) REFERENCES memberships (tenant_id, account_id)
);
CREATE INDEX comments_task_idx ON comments (tenant_id, task_id, created_at);

CREATE TABLE tenant_usage (
  tenant_id     bigint PRIMARY KEY REFERENCES tenants (id),
  members       integer NOT NULL DEFAULT 0 CHECK (members >= 0),
  projects      integer NOT NULL DEFAULT 0 CHECK (projects >= 0),
  storage_bytes bigint  NOT NULL DEFAULT 0 CHECK (storage_bytes >= 0),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

-- Row-level security on every tenant-data table ----------------------------
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects    ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks       ENABLE ROW LEVEL SECURITY;
ALTER TABLE comments    ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE projects    FORCE ROW LEVEL SECURITY;
ALTER TABLE tasks       FORCE ROW LEVEL SECURITY;
ALTER TABLE comments    FORCE ROW LEVEL SECURITY;
ALTER TABLE tenant_usage FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON memberships
  USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON projects
  USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON tasks
  USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON comments
  USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON tenant_usage
  USING (tenant_id = current_setting('app.tenant_id')::bigint);

-- The application connects as this role: not a table owner, no BYPASSRLS.
CREATE ROLE app_user LOGIN;
GRANT SELECT, INSERT, UPDATE, DELETE
  ON memberships, projects, tasks, comments, tenant_usage TO app_user;
GRANT SELECT ON plans, tenants, accounts TO app_user;
```

Three design rules are visible in this DDL.

1. **`tenant_id` leads every primary key and every index.** All queries filter by tenant first, so this is the natural leading column. It also keeps one tenant's index entries next to each other, which makes per-tenant scans cheap. And it is what a later move to sharding needs: distributed PostgreSQL systems such as Citus generally require the distribution column in primary and unique keys.
2. **Foreign keys include `tenant_id`.** `FOREIGN KEY (tenant_id, project_id) REFERENCES projects (tenant_id, id)` makes it impossible to attach tenant 2's task to tenant 1's project. A plain `project_id` foreign key would accept it. This turns a whole class of application bugs into constraint errors.
3. **Identity columns are `BY DEFAULT`, not `ALWAYS`.** When a tenant moves to another database, its rows are copied with their existing IDs. `GENERATED ALWAYS` would reject explicit IDs unless every insert says `OVERRIDING SYSTEM VALUE`.

## High-level design

Requests reach a stateless API. It resolves the tenant from the URL, checks membership, looks up which cluster holds the tenant, and runs queries there with the tenant set for row-level security.

```mermaid
flowchart LR
    U[Users] --> API[API servers]
    API --> DIR[(Control plane DB)]
    API --> POOL[Connection pooler]
    POOL --> S1[(Shared cluster 01)]
    POOL --> D1[("Dedicated: big tenant")]
    S1 --> R1[(Replica for exports)]
    API --> RL[Rate limiter]
    JOB[Migration runner] --> S1
    JOB --> D1
```

Notice that the control plane is the only thing every request touches, so its tenant lookup is cached in the API for a short time (a few seconds). Exports and other long reads go to a replica, so a 22 GB scan does not fight with board queries for the primary's cache and I/O.

```anim
{
  "type": "graph",
  "title": "Routing one request to the right tenant data",
  "nodes": [
    { "id": "u", "label": "User", "col": 0, "row": 1 },
    { "id": "api", "label": "API", "col": 1, "row": 1 },
    { "id": "dir", "label": "Control plane", "col": 2, "row": 0 },
    { "id": "s1", "label": "Shared 01", "col": 3, "row": 1 },
    { "id": "d1", "label": "Dedicated", "col": 3, "row": 2 }
  ],
  "edges": [
    { "from": "u", "to": "api", "label": "/t/acme/tasks" },
    { "from": "api", "to": "dir", "label": "lookup" },
    { "from": "api", "to": "s1", "label": "query" },
    { "from": "api", "to": "d1", "label": "query" }
  ],
  "frames": [
    { "active": ["u", "api"], "edges": [["u", "api"]], "caption": "A member of tenant acme asks for the board." },
    { "active": ["api", "dir"], "edges": [["api", "dir"]], "status": { "dir": "shared-01" }, "caption": "The control plane says acme lives on shared cluster 01." },
    { "active": ["api", "s1"], "edges": [["api", "s1"]], "status": { "s1": "tenant=acme" }, "caption": "The API sets app.tenant_id and runs the board query there." },
    { "active": ["api", "d1"], "edges": [["api", "d1"]], "status": { "d1": "tenant=bigco" }, "muted": ["s1"], "caption": "A request for bigco goes to its dedicated database instead." }
  ]
}
```

Notice that the application code is the same for both clusters. Only the connection changes, which is what makes moving a tenant possible without rewriting queries.

## Deep dives

### Three layouts, and why we start shared

There are three common ways to place tenant data in a relational database.

```mermaid
flowchart TD
    Q{"Where do a tenant's rows live?"}
    Q --> A["Shared tables, tenant_id column"]
    Q --> B["Schema per tenant"]
    Q --> C["Database per tenant"]
    A --> A1["Cheapest, one migration"]
    B --> B1["Thousands of table copies"]
    C --> C1["Strongest isolation, highest cost"]
```

Notice that the options trade cost against isolation. Most real systems end up with a mix.

| Layout | Isolation | Cost per new tenant | Migrations | Cross-tenant reporting | Noisy neighbours |
|---|---|---|---|---|---|
| Shared tables with `tenant_id` | Logical: RLS and key design | A few rows | Once | Easy | Share everything |
| Schema per tenant | Namespace, plus permissions | A set of tables and indexes | Once per tenant | Needs a union over schemas | Share the server |
| Database per tenant | Separate database or server | A database, maybe a server | Once per database, tracked per tenant | Needs an external pipeline | Fully separable |

For 5,000 tenants, most of them small and many on the free plan, **shared tables** is the right starting point. A new tenant is one insert. A migration runs once. Board queries use the same indexes for everyone.

Schema-per-tenant looks like a middle ground, but it multiplies the catalog. With 10 tables and 20 indexes per tenant, 5,000 tenants means 150,000 relations. Each one is a file, an entry in the system catalogs and something for vacuum and backup tools to visit. PostgreSQL has no fixed limit here, but catalog lookups, `pg_dump` and migrations all get slower as the count grows. It is better suited to hundreds of tenants than to tens of thousands.

Database-per-tenant is the strongest option, and expensive if used for everyone. We use it only for tenants who need it: the very large ones, or enterprise customers who pay for dedicated infrastructure or data residency. The control plane's `cluster` column makes this a per-tenant choice rather than a global one.

### Enforcing isolation in depth

The first line of defence is every query saying `WHERE tenant_id = $1`. That works until one developer forgets it in one query. So we add two layers that do not depend on remembering.

**Layer 1: composite foreign keys.** These were shown in the DDL. They stop writes that mix tenants, such as a comment from tenant 2 on a task of tenant 1.

**Layer 2: row-level security (RLS).** PostgreSQL can attach a policy to a table that adds a condition to every query against it. With the policy above, `SELECT * FROM tasks` returns only rows where `tenant_id` matches the session setting `app.tenant_id`. Without a separate `WITH CHECK` clause, the `USING` expression also applies to inserted and updated rows, so a write for another tenant fails with "new row violates row-level security policy".

The application sets the tenant at the start of every transaction:

```sql
BEGIN;
SELECT set_config('app.tenant_id', $1, true);   -- true = local to this transaction
-- ... the request's queries ...
COMMIT;
```

Several details make or break this.

- **Use a transaction-local setting.** Most deployments put a connection pooler in front of PostgreSQL. In transaction pooling mode, the next transaction on the same server connection may belong to a different user and tenant. A session-level `SET app.tenant_id` would leak into it. `set_config(..., true)`, like `SET LOCAL`, ends with the transaction.
- **Use `set_config`, not `SET`.** `SET` does not accept bind parameters, which tempts people to build the statement with string concatenation. `set_config` is a normal function call and takes a parameter.
- **Fail closed.** If no tenant is set, `current_setting('app.tenant_id')` raises an error. If it was set earlier in the session and has since reset, it returns an empty string and the `::bigint` cast fails. Either way, the query errors instead of returning every tenant's rows. Test this explicitly.
- **The application role must not bypass RLS.** Superusers and roles with `BYPASSRLS` skip policies. Table owners skip them too unless the table has `FORCE ROW LEVEL SECURITY`. Migrations run as the owner; the application runs as `app_user`.
- **Indexes still matter.** RLS adds a predicate; it does not make a query fast. The policy's `tenant_id = ...` condition lines up with the leading index column, so the planner can use it.

RLS is a safety net, not the main access path. Keep the explicit `WHERE tenant_id = $1` in queries too: it documents intent and helps the planner.

### Limits and noisy neighbours

**Plan limits** are checked with the same conditional-update pattern used for stock. Inviting a member is one statement that increments the counter only if it is below the plan's limit:

```sql
UPDATE tenant_usage u
SET members = u.members + 1, updated_at = now()
FROM tenants t
JOIN plans p ON p.id = t.plan_id
WHERE u.tenant_id = $1
  AND t.id = u.tenant_id
  AND u.members < p.max_members
RETURNING u.members;
-- 0 rows: limit reached, roll back the invite
```

The counter row is locked while the transaction runs, so two simultaneous invites cannot both slip under the limit. Counting with `SELECT count(*) FROM memberships` first and inserting second would have that race. The counter must be decremented when a member leaves, in the same transaction.

**Noisy neighbours** are harder, because tenants share the server's CPU, memory, disk and connection slots. The defences are layered:

| Resource | What one tenant can do | Defence |
|---|---|---|
| Connections | Open many concurrent requests and fill the pool | Per-tenant concurrency limit in the API; pooler sized for the server, not for demand |
| Query time | Run an unbounded search | `SET LOCAL statement_timeout = '2s'` for interactive requests |
| Large scans | Export 22 GB | Run exports on a replica, in batches, with keyset pagination |
| API calls | Script thousands of calls a second | Rate limit by plan (`api_calls_per_min`) before the database |
| Cache | Push small tenants' pages out of shared buffers | Move the tenant to a dedicated cluster |

You also need to see which tenant is causing load. Database statistics views such as `pg_stat_statements` group by query text, not by tenant, because every tenant runs the same queries. Record per-tenant query time and row counts in the application's metrics, tagged with the tenant ID. Then "who is slowing down shared-01?" has an answer.

### Migrations and moving a tenant out

This case study comes after the lesson on schema migrations, and multi-tenancy changes how migrations work.

**On shared tables**, a migration runs once, but on a big table. Adding a nullable column is quick. Adding an index to 200 million tasks must use `CREATE INDEX CONCURRENTLY`, which does not block writes, cannot run inside a transaction block, and leaves an invalid index behind if it fails. Backfills run in batches by `(tenant_id, id)` range so each transaction stays short. The usual expand-and-contract steps apply: add the new column, write to both, backfill, switch reads, then drop the old one.

**On dedicated databases**, the same migration must run on each one. The `tenants.schema_version` column records which version each tenant's database is at. The migration runner applies migrations cluster by cluster and updates the version. The application must work with both the old and the new version during the rollout, which is exactly the backward-compatibility rule from expand and contract.

**Moving a tenant** from the shared cluster to its own database is the operation that makes the whole design flexible. The simplest safe version uses a short read-only window.

```mermaid
sequenceDiagram
    participant Op as Operator
    participant CP as Control plane
    participant S as Shared DB
    participant D as Dedicated DB
    Op->>D: create schema at same version
    Op->>CP: set tenant status read_only
    Op->>S: COPY rows WHERE tenant_id = 42
    S-->>D: load rows, keep IDs
    Op->>D: verify counts and checksums
    Op->>CP: set cluster dedicated, status active
    Op->>S: delete tenant 42 rows in batches
```

Notice the order. The tenant is read-only while its rows are copied, so nothing changes during the copy. The control plane switch is a single row update, and API servers pick it up when their cache expires. The old rows are deleted only after the new location is serving traffic.

How long is the read-only window? Copying 22 GB at an assumed 200 MB/s takes about 2 minutes, plus index builds on the new side. For many tenants that is acceptable during a scheduled window. For one that is not, keep the new database in sync before switching: PostgreSQL logical replication can publish only one tenant's rows using publication row filters, which require PostgreSQL 15 or later. The read-only window then shrinks to the time it takes the subscriber to catch up, typically seconds.

Two details trip people up. First, after copying, set each identity sequence on the new database past the largest copied ID, for example `SELECT setval(pg_get_serial_sequence('tasks', 'id'), (SELECT max(id) FROM tasks))`, or new inserts will collide with copied rows. Second, accounts are global but memberships are per tenant. The dedicated database needs copies of the `accounts` rows its members use, and changes to an account (a new email) must reach every database that holds a copy.

## Bottlenecks and failure modes

- **Forgotten tenant filter.** The classic multi-tenant data leak. RLS turns it into an empty result or an error, and composite foreign keys stop cross-tenant writes. Add a test that runs every query with the wrong tenant set and expects zero rows.
- **Leaked session setting.** A session-level `SET app.tenant_id` on a pooled connection serves the next request with the previous tenant's ID. Use transaction-local settings only and test with the pooler in front.
- **One huge tenant.** Its rows dominate the buffer cache and its queries dominate CPU. Board queries for small tenants slow down although nothing is wrong with them. The signal is per-tenant latency; the fix is moving the tenant to dedicated hardware.
- **Planner surprises from skew.** Column statistics cover the whole table. A query plan that is right for a 50-task tenant can be wrong for a 5-million-task tenant. Prepared statements make it worse, because PostgreSQL may switch to a generic plan after several executions. Check plans for the biggest tenants specifically.
- **Counter rows as hot spots.** `projects.next_task_number` and `tenant_usage` serialise writes per project and per tenant. A bulk import of 100,000 tasks into one project should reserve numbers in blocks: add 1,000 to the counter once and number the rows itself.
- **Tenant deletion.** Deleting 22 GB of rows in one statement creates a long transaction and lots of dead rows for vacuum. Delete in batches, child tables first, and for a dedicated tenant simply drop its database.
- **Control plane outage.** If every request needs the control plane and it is down, everything is down. Cache placements in each API server and make the control plane itself highly available.

## Trade-offs and alternatives

| Decision | Chosen | Alternative | Choose the alternative when |
|---|---|---|---|
| Default layout | Shared tables | Schema per tenant | A few hundred tenants who need per-tenant customisation of tables |
| Isolation | `WHERE` + RLS + composite FKs | Application filter only | Never as the only defence for customer data |
| Big tenants | Dedicated database | Bigger shared server | The skew is temporary or the tenant is not worth the operational cost |
| Keys | `(tenant_id, id)` composite | Global UUID primary key | Rows move between tenants, or IDs must be globally unique without coordination |
| Task numbers | Counter row per project | Sequence | Gaps are acceptable and write rate per project is very high |
| Moving tenants | Read-only copy window | Logical replication row filters (PostgreSQL 15+) | The tenant cannot accept minutes of read-only time |
| Per-tenant fairness | Limits in API and pooler | Separate pools per plan | Paid plans need guaranteed capacity |

The most important trade-off is the default layout. Shared tables are cheap and simple and need discipline: RLS, tenant-aware keys and per-tenant monitoring. Database-per-tenant is simple to reason about and expensive to operate at thousands of tenants. The hybrid in this design keeps the cheap default and pays for isolation only where a tenant needs it.

## Evolution

**At 10× (50,000 tenants, 4.5 TB, 40,000 QPS at peak).** One shared cluster is no longer enough. Add more shared clusters and spread tenants across them: `shared-01` to `shared-08`, with the control plane mapping each tenant to one. New tenants go to the least loaded cluster. This is sharding by tenant, done at the application level, and it works because no query crosses tenants. Cross-tenant reporting for the business moves to an analytics warehouse fed by change data capture. Dozens of tenants now have dedicated databases, so automated migration tracking per cluster becomes essential.

**At 100× (500,000 tenants, 45 TB).** Placement becomes a system of its own. Tenants are rebalanced between clusters automatically by size and load, using the same copy-and-switch process as a single move. You might adopt a distributed PostgreSQL extension that shards tables by `tenant_id` transparently, which the `(tenant_id, id)` keys already support. The largest tenants may now outgrow a single server themselves, and need sharding inside the tenant, typically by project. The good news is that the schema rules from day one (tenant first in every key, tenant in every foreign key) make each of these steps possible without rewriting the data model.

## Interview walkthrough

Framed as a backend design interview: "Design the database for a multi-tenant B2B SaaS app."

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | How many tenants, how skewed, plan limits, data residency or compliance needs, cross-tenant features? State the invariant: no tenant ever sees another's rows. |
| 5 to 10 min | Estimate | 5,000 tenants, 200 M tasks, 450 GB, 4,000 QPS; largest tenant 5% of data and 15% of traffic. Conclude: size is fine, skew is the risk. |
| 10 to 15 min | Layout | Compare shared, schema per tenant, database per tenant in a table. Choose shared by default with dedicated databases for outliers. |
| 15 to 25 min | Schema | `tenant_id` first in every key, composite foreign keys, RLS policy with `set_config(..., true)`, app role without bypass. Write the `tasks` DDL. |
| 25 to 35 min | Deep dive | Plan limits with a conditional update; noisy neighbour controls; per-tenant metrics. |
| 35 to 42 min | Growth | Moving a tenant: read-only copy, verify, switch the control plane, clean up. Migrations across clusters with schema versions. |
| 42 to 45 min | Wrap-up | 10×: many shared clusters with a placement map. 100×: automated rebalancing or a distributed extension. |

Likely follow-up questions:

- **"What if a developer forgets `WHERE tenant_id`?"** RLS adds the condition anyway, based on the transaction's `app.tenant_id`. If no tenant is set, the query errors. Composite foreign keys stop cross-tenant writes even if a policy is misconfigured.
- **"How do you run an admin report across all tenants?"** Not through the application role. Use a separate reporting role with `BYPASSRLS` on a replica, or better, a warehouse fed by change data capture. Keep that role away from request-serving code.
- **"A tenant wants its data in the EU only."** Give it a dedicated database in an EU region and set its `cluster` accordingly. The control plane also needs to avoid copying its data elsewhere, which includes backups, logs and the analytics pipeline.

## Further reading

- [PostgreSQL documentation: row security policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html): how policies apply, who bypasses them, and `FORCE ROW LEVEL SECURITY`.
- [PostgreSQL documentation: CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html): `USING` versus `WITH CHECK` and per-command policies.
- [PostgreSQL documentation: configuration functions](https://www.postgresql.org/docs/current/functions-admin.html): `set_config` and `current_setting`, including the transaction-local flag.
- [PostgreSQL documentation: logical replication](https://www.postgresql.org/docs/current/logical-replication.html): publications, subscriptions and row filters for moving one tenant.
- [Microsoft Learn: multi-tenant SaaS database tenancy patterns](https://learn.microsoft.com/en-us/azure/azure-sql/database/saas-tenancy-app-design-patterns): a vendor-neutral comparison of single-tenant, multi-tenant and hybrid layouts.
