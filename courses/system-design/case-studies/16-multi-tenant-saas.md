---
title: "Multi-Tenant SaaS"
slug: 16-multi-tenant-saas
order: 16
summary: "Design a B2B SaaS platform that serves 50,000 organizations from shared infrastructure, choosing between silo, pool and bridge isolation, keeping tenant data strictly separate, and stopping noisy neighbours with per-tenant limits."
level: advanced
estimatedMinutes: 80
status: draft
prerequisites: [09-traffic-management-and-load-balancing, 12-replication-and-partitioning, 14-security-fundamentals, 19-slos-and-reliability-engineering, 22-multi-region-architecture]
tags: [multi-tenancy, isolation, noisy-neighbour, rate-limiting, cells, shuffle-sharding, rls]
lastReviewed: 2026-11-29
---

## Problem

A company sells a project-management and documents product to businesses. Each customer organization is a **tenant**: it has its own users, projects, permissions, billing plan and, for larger customers, contractual requirements about where data lives and how it is isolated. There are 50,000 tenants, from three-person startups on the free plan to a bank with 40,000 employees that wants a dedicated database and its own encryption keys.

Running one copy of the stack per tenant would be secure and simple to reason about, but 50,000 copies would be unaffordable and impossible to operate. Running everyone on one shared stack is cheap but means one tenant's bug, import job or traffic spike can degrade everyone, and one missing `WHERE tenant_id = ?` clause can leak data between companies. The design problem is choosing **where to share and where to isolate**, enforcing tenant boundaries in every layer, and keeping the shared parts fair.

## Requirements

### Functional

1. Tenant lifecycle: sign-up and provisioning within 30 seconds, plan changes, suspension, export and deletion.
2. Tenant-scoped data: users, projects, tasks, documents, comments, files, search.
3. Tiers: Free, Pro, Enterprise; Enterprise can buy a dedicated (siloed) deployment, data residency (EU, US, India) and customer-managed encryption keys.
4. Per-tenant configuration: SSO, feature flags, custom roles, API tokens.
5. Usage metering for billing (seats, storage, API calls) and per-tenant admin dashboards.
6. Move a tenant between shards, cells or regions without downtime visible to users.

### Non-functional

1. Zero cross-tenant data exposure. This outranks every other requirement.
2. Availability 99.9% for Free/Pro and 99.95% contractual for Enterprise.
3. p95 API latency under 300 ms for every tenant, including during another tenant's spike.
4. Blast radius: an outage of one shard or cell should affect at most a few percent of tenants.
5. Cost per tenant must decline as tenants are added; Free tenants must cost cents per month.

## Assumptions and estimates

1. 50,000 tenants: 40,000 Free, 9,500 Pro, 500 Enterprise (50 of which buy dedicated deployments).
2. 5 million registered users; 2 million daily active users.
3. Each active user makes 200 API requests per day (web app plus integrations).
4. Peak traffic is 3x the daily average (working hours across overlapping timezones).
5. Traffic is heavy-tailed: the top 1% of tenants (500) produce 50% of requests; the largest single tenant produces 5%.
6. Average tenant stores 500 MB of structured data and search index (files in object storage are counted separately); data grows 30% per year.
7. Average API response is 20 KB.
8. Replication factor 3 for databases.

**Request rate**

- Requests per day = `2,000,000 × 200 = 400,000,000`.
- Average = `400,000,000 ÷ 86,400 ≈ 4,630 requests/s`; peak = `13,889 requests/s`.
- Largest tenant at peak = `13,889 × 0.05 ≈ 694 requests/s`, more than the 40,000 Free tenants combined (they generate far less than 5% in total).
- Top 500 tenants at peak: `13,889 × 0.5 ≈ 6,944 requests/s`, an average of 14 requests/s each; the other 49,500 tenants average `6,944 ÷ 49,500 ≈ 0.14 requests/s` each.

**Storage**

- Today: `50,000 × 500 MB = 25 TB`.
- In 3 years at 30% growth: `25 TB × 1.3^3 = 25 × 2.197 ≈ 54.9 TB`; with 3x replication `164.8 TB`.
- If pooled into shards of about 2 TB primary data each, that is `54.9 ÷ 2 ≈ 28` shards in 3 years; we start with 16 and split as needed.

**Bandwidth**

- Peak egress = `13,889 × 20 KB ≈ 278 MB/s` (about 2.2 Gbit/s), plus file downloads via CDN.

**What silo-for-everyone would cost.** If each tenant had its own minimal database (say 15 USD/month for a small managed instance) and its own app container (10 USD/month), that is `50,000 × 25 = 1,250,000 USD/month` before any real load, for tenants of whom 80% pay nothing. Pooling is not optional for the long tail.

## API

The tenant is resolved from the request, never from a client-supplied body field. Two common ways: a subdomain (`acme.app.example.com`) for the web app, and the API token or OAuth token (which is bound to exactly one tenant) for integrations. See [API design](../lessons/05-api-design.md).

```http
GET /v1/projects?limit=50&cursor=eyJpZCI6IjIwMCJ9
Host: acme.app.example.com
Authorization: Bearer eyJhbGciOiJSUzI1NiJ9...   (claims: sub=u_19, tid=t_acme, scope=projects:read)

200 OK
RateLimit-Policy: "tenant";q=600;w=60
RateLimit: "tenant";r=412;t=17
{"items": [{"id": "pr_77", "name": "Q1 launch", "updatedAt": "2026-11-29T09:12:00Z"}],
 "nextCursor": "eyJpZCI6IjI1MCJ9"}
```

When a tenant exceeds its limit:

```http
429 Too Many Requests
Retry-After: 17
RateLimit: "tenant";r=0;t=17
{"error": "tenant_rate_limited", "limit": "600 requests per 60 s on plan pro", "docs": "https://docs.example.com/limits"}
```

Provisioning and control-plane endpoints (internal or partner-facing):

```http
POST /v1/tenants
Idempotency-Key: 8a6b...
{"name": "Acme Corp", "plan": "pro", "region": "eu", "adminEmail": "it@acme.example"}

201 Created
{"tenantId": "t_acme", "region": "eu", "cell": "eu-cell-3", "shard": "eu-cell-3-pg-07",
 "isolation": "pool", "status": "active", "url": "https://acme.app.example.com"}
```

```http
GET /v1/tenants/t_acme/usage?period=2026-11
200 OK {"seats": 412, "storageBytes": 18234000000, "apiCalls": 9182311, "jobMinutes": 1203}

POST /internal/v1/tenants/t_acme:migrate
{"targetShard": "eu-cell-3-pg-12", "mode": "online"}
202 Accepted {"migrationId": "mig_33", "state": "copying"}
```

## Data model

| Table / store | Schema | Access pattern |
|---|---|---|
| `tenants` (global control plane) | `tenant_id PK, name, plan, status ENUM(active, suspended, deleting), region, cell_id, shard_id, isolation ENUM(pool, bridge, silo), kms_key_ref, created_at` | Read on every request via a cached tenant directory |
| `tenant_limits` | `tenant_id PK, req_per_min INT, burst INT, max_concurrent_requests INT, job_weight INT, storage_quota_bytes BIGINT, seats INT` | Cached at gateways; refreshed every 60 s |
| `projects` (per shard) | `tenant_id UUID, project_id UUID, name, owner_id, created_at, updated_at` PK `(tenant_id, project_id)` | All queries lead with `tenant_id` |
| `tasks` (per shard) | `tenant_id, task_id, project_id, title, status, assignee_id, due_at, version` PK `(tenant_id, task_id)`; index `(tenant_id, project_id, status)` | List by project and status within a tenant |
| `documents` (per shard) | `tenant_id, doc_id, body_ref (object key), title, acl JSONB` PK `(tenant_id, doc_id)` | Body in object storage under prefix `tenants/{tenant_id}/` |
| Search index | one index per cell with `tenant_id` as a mandatory filter field and routing key | Every query filtered and routed by tenant |
| `usage_events` | stream: `tenant_id, metric, quantity, ts` | Aggregated hourly for billing |
| `tenant_audit_log` | `tenant_id, ts, actor, action, target, ip` | Append-only; exported to customer SIEMs |

Putting `tenant_id` first in every primary key does three things: all of one tenant's rows are physically close (fast tenant-scoped queries), a tenant can be moved by copying a key range, and it makes forgetting the tenant filter obvious in query plans. See [Data models and transactions](../lessons/06-data-models-and-transactions.md).

## High-level design

```mermaid
flowchart TB
  U[Users / integrations] --> EDGE[Global edge: DNS, TLS, WAF]
  EDGE --> ROUTER[Tenant router: resolve tenant -> region + cell]
  ROUTER --> DIR[(Tenant directory - cached)]
  subgraph Control plane
    CP[Provisioning, billing, plan limits, migrations] --> DIR
  end
  ROUTER --> C1
  ROUTER --> C2
  ROUTER --> SILO
  subgraph C1[Pooled cell eu-cell-3: ~2,000 tenants]
    GW1[Gateway: auth, per-tenant limits] --> APP1[App services]
    APP1 --> PG1[(Postgres shards 01-16, tenant_id-keyed, RLS)]
    APP1 --> JOB1[Job workers: fair queues]
    APP1 --> SRCH1[(Search)]
  end
  subgraph C2[Bridge cell eu-cell-9: Enterprise]
    GW2[Gateway] --> APP2[Shared app services]
    APP2 --> PG2[(Dedicated DB per tenant)]
  end
  subgraph SILO[Silo deployment: t_bank]
    GW3[Gateway] --> APP3[Dedicated app services]
    APP3 --> PG3[(Dedicated DB + customer KMS key)]
  end
```

Notice that the same application code runs in all three shapes; only the deployment topology and the tenant directory entry differ, which is what keeps 50 silos operable.

The control plane owns tenant metadata, plans, limits and placement. The data plane is a set of **cells**: self-contained copies of the stack (gateway, services, databases, queues, search) each serving a bounded set of tenants. A thin global router maps each request to its tenant's cell using the cached directory. A cell failing affects only its tenants, and a bad deploy is rolled out cell by cell. See [Multi-region architecture](../lessons/22-multi-region-architecture.md).

The critical path is a tenant-scoped request:

```mermaid
sequenceDiagram
  participant U as User (acme)
  participant R as Tenant router
  participant G as Cell gateway
  participant L as Limiter
  participant A as App service
  participant DB as Postgres shard 07
  U->>R: GET acme.app.example.com/v1/projects (token tid=t_acme)
  R->>R: directory lookup t_acme -> eu-cell-3
  R->>G: forward
  G->>G: verify token, check token.tid == subdomain tenant
  G->>L: take 1 token from bucket(t_acme), check concurrency(t_acme)
  L-->>G: allowed (412 left)
  G->>A: request + tenant context (t_acme, plan=pro)
  A->>DB: SET app.tenant_id = 't_acme'; SELECT ... FROM projects WHERE tenant_id = $1 ...
  DB->>DB: RLS policy also enforces tenant_id = current_setting('app.tenant_id')
  DB-->>A: rows
  A-->>U: 200 + RateLimit headers
```

Notice that the tenant is checked three times: the token's tenant must match the host, the application passes it explicitly, and the database enforces it again with row-level security.

## Deep dives

### 1. Isolation models: silo, pool and bridge

Isolation is a per-layer choice, not a single switch:

| Model | Compute | Data | Strengths | Weaknesses |
|---|---|---|---|---|
| **Silo** | Dedicated | Dedicated database (and often account/VPC) | Strongest isolation, per-tenant upgrades, simple compliance story, no noisy neighbours | Highest cost, many deployments to upgrade and monitor, idle capacity |
| **Pool** | Shared | Shared tables keyed by `tenant_id` | Cheapest, best utilization, one deployment, instant provisioning | Isolation enforced by code and policies, noisy neighbours, harder per-tenant restore |
| **Bridge** (hybrid) | Shared | Dedicated schema or database per tenant | Data separation (backup/restore/delete per tenant, per-tenant keys) at moderate cost | More databases to manage; schema migrations must run per tenant |

Our placement policy:

- **Free and Pro: pool.** About 49,500 tenants share pooled cells, each cell holding about 2,000 tenants on 16 Postgres shards (about 125 tenants per shard, but placement is by load and size, not count).
- **Enterprise: bridge** by default. Shared app tier in a dedicated Enterprise cell, a database per tenant (or per small group), customer-managed encryption keys available.
- **Enterprise dedicated: silo** for the 50 who pay for it, deployed from the same templates and upgraded by the same pipeline, one or two cell-versions behind at most.

The tenant directory records `isolation` for each tenant, so moving a tenant from pool to bridge (when a startup grows into an enterprise customer) is a migration, not a re-architecture. This is the key design property: **one codebase, many topologies**.

**Operating many silos** is the hidden cost. Fifty silos mean fifty databases to patch, fifty sets of alerts and fifty deploys. Make them cattle: identical infrastructure-as-code, a fleet-wide deploy orchestrator, and per-silo health in one dashboard. Without this, silos drift and become the least reliable part of the platform despite being the most expensive.

**Cells** cap blast radius. With pooled cells of about 2,000 tenants each, a cell outage affects `2,000 ÷ 50,000 = 4%` of tenants. Cells are also the unit of capacity: when a cell reaches its target (for example 70% database CPU at peak), new tenants are placed in a new cell. A cell has a known maximum size that has been load-tested, which removes the "we have never run this many tenants on one database" risk.

### 2. Enforcing tenant boundaries in a shared pool

Cross-tenant leaks almost always come from one of a small set of mistakes: a query without a tenant filter, a cache key without the tenant, a background job that loses tenant context, a search query without a tenant filter, or an object storage path built from user input. Defenses, layered:

1. **Tenant context from authentication only.** The gateway derives `tenant_id` from the verified token and host, attaches it to the request context, and propagates it in internal calls and job payloads. Application code never reads a tenant id from the request body.
2. **Data access layer requires tenant.** Repository functions take a `TenantContext` argument; there is no API to query `projects` without it. A static analysis rule or test fails the build for raw SQL on tenant tables without `tenant_id`.
3. **Database row-level security.** In PostgreSQL, enable RLS on every tenant table with a policy `USING (tenant_id = current_setting('app.tenant_id')::uuid)`, set `app.tenant_id` at the start of each transaction, and connect as a role that is subject to RLS (not the table owner, and without `BYPASSRLS`). A forgotten `WHERE` clause now returns zero rows instead of another tenant's data.
4. **Caches and search.** Cache keys are built by a helper that always prefixes `t:{tenant_id}:`. Search queries go through a client that injects a mandatory `tenant_id` filter and routes by tenant.
5. **Object storage.** Keys are `tenants/{tenant_id}/...`, built server-side; signed URLs are scoped to a single object and short-lived.
6. **Encryption per tenant.** Envelope encryption with a data key per tenant, wrapped by a key-management service key. Enterprise customers can supply their own key (BYOK); revoking it renders their data unreadable, which is a strong contractual guarantee and also a sharp operational edge (a revoked key is an outage for that tenant by design).
7. **Testing for leaks.** An automated suite creates two tenants, populates both, and exercises every API endpoint as tenant A trying to access tenant B's identifiers; any non-`404` response fails the build. Production canaries do the same continuously.

**Per-tenant restore and deletion** differ by model. In silo and bridge, restoring one tenant is restoring one database. In pool, restoring a single tenant from backup means restoring the shard to a side instance and copying that tenant's key range back, so build and rehearse that tool early. Deletion (contractual or under privacy law) in pool is a key-range delete plus purging search, caches, object prefixes, and finally crypto-shredding: deleting the tenant's data key makes any remaining backups of their data unreadable.

### 3. Noisy neighbours and per-tenant limits

In a pool, the largest tenant produces 694 requests/s at peak while a typical tenant produces 0.14. Without limits, one tenant's integration bug (a retry loop), a bulk import or a pathological report query can consume a shard's CPU and push everyone's latency past the SLO. Fairness needs controls at every shared resource:

**Request rate.** A token bucket per tenant at the cell gateway: capacity (burst) and refill rate set by plan (for example Free 60/min, Pro 600/min, Enterprise negotiated), with a separate bucket per API token so one integration cannot starve the tenant's own users. Buckets live in a shared in-memory store per cell with local caching; exact global precision is not needed (see [Rate limiter](03-rate-limiter.md)). Responses include standard `RateLimit` headers so clients can self-pace.

**Concurrency.** Rate limits do not stop a tenant whose requests are slow (expensive queries); 10 requests/s that each take 5 s occupy 50 workers. Limit **in-flight requests per tenant** per gateway (for example 20 for Pro), which bounds the share of worker threads and database connections any tenant can hold. This is often more protective than rate limits.

**Database.** Per-tenant statement timeouts (for example 5 s for interactive requests), query cost guards in the API (maximum page size, required filters on large lists), and per-tenant accounting of database time using query tags so the heaviest tenants are visible. Connection pools are partitioned so background jobs cannot exhaust connections needed by interactive traffic.

**Background jobs.** Imports, exports and reindexing are where single tenants generate enormous load. Job workers use **weighted fair queuing**: each tenant has its own logical queue, and workers pick the next job round-robin across tenants with weights by plan, so a tenant who enqueues 1 million jobs gets its fair share of workers rather than all of them. A tenant's queue length grows; others are unaffected. See [Asynchronous processing](../lessons/11-asynchronous-processing.md).

**Shuffle sharding** reduces the blast radius of a tenant that crashes the workers it reaches (a poison request). Instead of assigning every tenant to all 100 workers, assign each tenant a random combination of 5. A poison tenant takes down only its 5. Another tenant is fully affected only if all 5 of its workers are in that same set; there are `C(100, 5) = 75,287,520` possible combinations, so almost every other tenant keeps most of its workers. This is the same idea applied to cells and queue partitions.

**Moving hot tenants.** When a tenant outgrows its shard (sustained over 20% of shard CPU), move it: to a less loaded shard, or to bridge isolation. An online migration copies the tenant's key range with a snapshot plus change stream (logical replication filtered by `tenant_id`), catches up, briefly blocks writes for that tenant (seconds), flips the directory entry, and resumes. Because the router reads the directory, no client changes are needed. Rehearse it often; it is the platform's most important rebalancing tool.

## Alternatives considered

| Decision | Chosen | Alternative | Trade-off |
|---|---|---|---|
| Overall model | Tiered: pool for most, bridge and silo for Enterprise | Pool only | Pool-only is cheapest, but loses large customers who require dedicated data or keys |
| Overall model | Same | Silo only | Strongest isolation, but about 1.25 million USD/month of idle baseline and 50,000 deployments to operate |
| Pool data layout | Shared tables + `tenant_id` + RLS | Schema per tenant in shared databases | Schema-per-tenant gives easier per-tenant restore but tens of thousands of schemas strain catalogs, migrations and connection pooling |
| Scale unit | Cells with tenant directory | One large global pool sharded by tenant hash | A single pool has a larger blast radius and makes capacity limits unknown |
| Tenant placement | Directory lookup | Hash of tenant id to shard | Hashing cannot move one hot tenant without moving others; a directory allows targeted moves |
| Fairness | Rate + concurrency limits + fair queues | Autoscaling only | Autoscaling adds capacity but a single tenant can still saturate a shared database or queue |

## Bottlenecks and failure modes

- **Tenant directory**: on every request's path. Cache it in every router and gateway with a TTL and push invalidation; if the directory store is down, cached entries keep working and only provisioning and migrations stop.
- **Whale tenants**: one tenant growing to 10% of a cell's load. Detect from per-tenant usage metrics and migrate proactively before the cell's SLO is at risk.
- **Schema migrations**: in pool, one migration affects 2,000 tenants per cell at once; in bridge and silo, the same migration runs hundreds of times. Use backward-compatible, expand-and-contract migrations and roll them cell by cell. See [Security, operations and migrations](../lessons/27-security-operations-and-migrations.md).
- **Cross-tenant cache pollution**: a large tenant can evict everyone else's cache entries. Per-tenant cache quotas or separate cache pools for the largest tenants.
- **Free-tier abuse**: crypto-mining via automation features, spam via sharing features. Stricter limits and verification for free tenants, and automated suspension.
- **Global control plane outage**: existing tenants must keep working; only sign-ups, plan changes and migrations should be affected. Keep the control plane off the request path except through caches.

## Security and abuse

- **Cross-tenant access** is the primary threat. Defense in depth as described: tenant from authentication only, mandatory tenant in data access, RLS, tenant-scoped caches and storage keys, continuous leak testing. Treat any confirmed cross-tenant exposure as a severity-1 incident with customer notification obligations.
- **Identity**: per-tenant SSO (SAML/OIDC) and SCIM provisioning for Enterprise; tokens carry a single `tid` claim; support-staff access to a tenant requires a time-boxed, audited grant, ideally approved by the customer.
- **Encryption**: TLS everywhere, encryption at rest with per-tenant data keys, optional customer-managed keys, and crypto-shredding for deletion.
- **Data residency**: tenants are placed in their contracted region; the router never sends their requests elsewhere, and backups stay in-region. Global services (billing, analytics) receive only non-content metadata.
- **Audit**: every administrative action and data export is logged per tenant and exportable to the customer's SIEM.
- **Abuse from tenants**: SSRF via webhooks and integrations (egress proxy with allowlists), file uploads (malware scanning), and quota abuse. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs** are measured per tenant, not only globally, because a global 99.9% can hide one large customer at 95%:

- Availability: 99.9% (Free/Pro), 99.95% (Enterprise) of non-429 requests successful per tenant per month.
- Latency: p95 under 300 ms per tenant for interactive endpoints.
- Isolation: zero cross-tenant exposures; leak test suite passing in every deploy and every hour in production.
- Provisioning: 99% of new tenants active within 30 s.

**Key metrics**: per-tenant request rate, error rate, latency and 429 rate; per-tenant database time and job worker time; top 20 tenants by resource share per cell; cell utilization (CPU, connections, storage) against tested limits; tenant migration success and duration; cost per tenant per tier; SLO burn rate per Enterprise tenant. See [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md) and [Observability](../lessons/20-observability.md).

**Alerts**: any Enterprise tenant burning error budget at 10x rate; a single tenant above 25% of a shard's database time for 15 minutes; cell utilization above 75% of its tested maximum; a tenant's 429 rate spiking (often an integration bug worth contacting them about); leak-test failure (page immediately).

**Cost drivers**: database instances (the largest line, especially silos and bridges), compute for app tiers, search clusters, and object storage. **Cost per tenant** is the metric to track: pooled Free tenants should cost cents per month, a pooled Pro tenant a few dollars, while a silo might cost thousands per month and must be priced accordingly. Per-tenant metering (requests, database time, storage, job minutes) is what makes both pricing and capacity planning honest. See [Capacity and cost modeling](../lessons/24-capacity-and-cost-modeling.md).

## Evolution

**At 10x (500,000 tenants, 140,000 requests/s at peak):** many more cells per region, automated cell provisioning, and a placement service that bin-packs tenants across cells by measured load and continuously rebalances whales. Introduce per-tenant schema versioning so large customers can opt into changes on their own schedule. Search moves to per-cell clusters with tenant routing.

**At 100x:** the platform becomes a set of independent cells per region managed by a strong control plane, with automated tenant migration as a routine operation (moving hundreds of tenants a day), per-tenant SLOs reported to customers, and a marketplace of add-ons running in sandboxed per-tenant compute. The principles stay: one codebase across isolation models, tenant context from authentication, defense in depth at every data layer, and fair sharing enforced at each shared resource.

## Interview-style questions

1. When would you put a tenant in a silo instead of the pool?

<details><summary>Answer</summary>

When the tenant's requirements or size justify the cost: contractual or regulatory demands for dedicated infrastructure, customer-managed keys with strict separation, custom upgrade schedules, or a load large enough that the tenant would dominate a shared shard anyway. The tenant must pay a price that covers the dedicated baseline and the operational overhead. For the long tail of small tenants, silos would cost far more than they earn.
</details>

2. A developer forgets `WHERE tenant_id = ?` in a new query. What stops a leak?

<details><summary>Answer</summary>

Several layers: the data access layer requires a tenant context and code review or static analysis flags raw SQL; row-level security in the database filters rows to `current_setting('app.tenant_id')`, so the query returns only the current tenant's rows (or none); and the cross-tenant test suite, which tries to access tenant B's ids as tenant A on every endpoint, fails the build. Any one layer can fail; all of them failing together is unlikely.
</details>

3. Why are concurrency limits sometimes more important than rate limits?

<details><summary>Answer</summary>

Rate limits cap how many requests start per second, but cost depends on how long requests run. A tenant issuing expensive 5-second queries at a modest rate can hold most worker threads and database connections. Concurrency limits cap the share of in-flight resources any one tenant can hold, which directly bounds the impact on others.
</details>

4. Explain shuffle sharding and why it helps.

<details><summary>Answer</summary>

Each tenant is assigned a small random subset of resources (for example 5 of 100 workers) instead of all of them. A tenant that triggers failures (a poison request) can only take down its own subset. Another tenant is fully affected only if its whole subset overlaps; with `C(100, 5) ≈ 75 million` combinations, that is extremely unlikely, and most tenants keep most of their capacity. It turns a shared-fate system into a mostly-isolated one without dedicated resources.
</details>

5. How do you move a large tenant to its own database without downtime?

<details><summary>Answer</summary>

Snapshot the tenant's key range into the target database, stream ongoing changes for that tenant (logical replication filtered by `tenant_id` or change data capture), wait until lag is near zero, briefly pause writes for that tenant only (seconds), apply the final changes, update the tenant directory to point at the new database, and resume. Verify row counts and checksums before deleting the old copy. Because routing uses the directory, clients see at most a short pause.
</details>

## Further reading

- [AWS whitepaper: SaaS Tenant Isolation Strategies](https://docs.aws.amazon.com/whitepapers/latest/saas-tenant-isolation-strategies/saas-tenant-isolation-strategies.html) - primary source for the silo, pool and bridge vocabulary.
- [Microsoft Azure: Architect multitenant solutions](https://learn.microsoft.com/en-us/azure/architecture/guide/multitenant/overview) - official guidance on tenancy models, noisy neighbours and deployment stamps.
- [Amazon Builders' Library: Workload isolation using shuffle-sharding](https://aws.amazon.com/builders-library/workload-isolation-using-shuffle-sharding/) - first-party explanation of shuffle sharding with worked numbers.
- [PostgreSQL: Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) - official docs for RLS, including who bypasses it.
- [Slack's migration to a cellular architecture](https://slack.engineering/slacks-migration-to-a-cellular-architecture/) - first-party engineering account of cells and blast-radius reduction.
- [RateLimit header fields for HTTP (IETF draft)](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/) - the standards-track headers used to communicate per-tenant limits.
- Course lessons: [Security fundamentals](../lessons/14-security-fundamentals.md), [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md), [Multi-region architecture](../lessons/22-multi-region-architecture.md).
