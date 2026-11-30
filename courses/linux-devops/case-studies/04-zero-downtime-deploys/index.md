---
title: "Design zero-downtime deploys"
slug: "04-zero-downtime-deploys"
number: 4
level: "intermediate"
summary: "Ship many times a day with health checks, connection draining, canary analysis, database migrations that do not lock and a rollback that takes under two minutes."
afterLesson: "23-continuous-delivery-and-deployment-strategies"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Nginx documentation: ngx_http_upstream_module"
    url: "https://nginx.org/en/docs/http/ngx_http_upstream_module.html"
  - title: "Nginx documentation: Controlling nginx (graceful reload)"
    url: "https://nginx.org/en/docs/control.html"
  - title: "PostgreSQL documentation: ALTER TABLE"
    url: "https://www.postgresql.org/docs/current/sql-altertable.html"
  - title: "PostgreSQL documentation: CREATE INDEX (building indexes concurrently)"
    url: "https://www.postgresql.org/docs/current/sql-createindex.html"
  - title: "PostgreSQL documentation: Explicit locking"
    url: "https://www.postgresql.org/docs/current/explicit-locking.html"
  - title: "GitHub Actions documentation: Using environments for deployment"
    url: "https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments"
---

## The problem

An online ordering API serves restaurants and their customers. It runs on six Linux VMs behind an Nginx load balancer, with one PostgreSQL primary and one replica. The team deploys once a day at 7 a.m., when traffic is lowest, because every deploy hurts:

- For about 40 seconds during each deploy, clients see `502 Bad Gateway` and connection resets.
- A schema change last quarter locked the `orders` table for several minutes, and every order request queued behind it. (This scenario is hypothetical, but the mechanism is common.)
- Rolling back means rebuilding the previous version, which takes 15 minutes.
- Because deploys are scary, changes pile up. Each deploy carries 30 commits, so when something breaks, nobody knows which commit did it.

The team wants to deploy 20 times a day, during peak hours, with no errors that users can see. That is not one technique. It is five working together: health checks that tell the truth, draining connections before stopping a process, releasing to a small slice of traffic first, database changes split into safe steps, and a rollback that does not rebuild anything.

This case study builds on [Continuous delivery and deployment strategies](../../lessons/23-continuous-delivery-and-deployment-strategies/index.md), [Reverse proxies and Nginx](../../lessons/13-reverse-proxies-and-nginx/index.md) and [Continuous integration](../../lessons/22-continuous-integration/index.md). The examples use systemd, Nginx and PostgreSQL on VMs so each mechanism is visible. Orchestrators such as Kubernetes implement the same ideas with readiness probes, `preStop` hooks and rolling updates.

## Requirements

### Functional requirements

- Deploy any commit that passed CI to production, from one pipeline.
- Release to a small share of traffic first, compare it with the current version, and continue or stop automatically.
- Apply database schema changes without blocking reads or writes for more than about 2 seconds.
- Roll back to the previous version with one command.

### Out of scope

- Multi-region failover. One region with six hosts.
- Building and testing artifacts. CI produces an immutable, versioned artifact; this design starts from that artifact. See the [monorepo CI case study](../03-ci-pipeline-for-a-monorepo/index.md).

### Non-functional requirements

| Requirement | Target |
|---|---|
| Errors caused by a healthy deploy | Zero requests failed by the deploy mechanism itself |
| Blast radius of a bad release | At most about 1% of requests for at most 10 minutes |
| Deploy duration | Under 15 minutes including the canary stage |
| Rollback | Under 2 minutes to fully on the previous version |
| Schema change lock time | Under 2 seconds per statement, or the statement aborts and retries |
| Frequency | Up to 20 deploys a day, any hour |
| Capacity during deploy | Never below 120% of current traffic |

Two rows are easy to confuse. "A healthy deploy causes no errors" is about mechanics: draining and health checks. "A bad release hurts at most 1% of requests" is about strategy: canaries and fast rollback. You need both.

## Estimates

All numbers are illustrative assumptions.

**Traffic.** Peak is 1,500 requests per second at dinner time. Median latency is 40 ms, p99 is 800 ms, and the longest legitimate request (a report export) takes up to 25 s.

**Capacity per host.** Load tests show one host handles 400 requests per second at 70% CPU. Peak needs 1,500 ÷ 400 = 3.75, so 4 hosts. We run 6. Taking one out leaves 5 × 400 = 2,000 requests per second, which is 133% of peak. Rolling one host at a time is safe; two at a time leaves 1,600, only 107% of peak, which breaks the 120% capacity rule.

**Why today's deploy fails 1,500 requests.** Each host carries 1,500 ÷ 6 = 250 requests per second. When the process is killed, two things go wrong:

1. Requests in flight are dropped. By Little's law, in-flight requests = arrival rate × time in system = 250 × 0.04 s = 10 requests at median latency, more with slow ones.
2. The load balancer keeps sending traffic to the dead port until its checks notice. With passive failure detection and a 6-second window, that is about 250 × 6 = 1,500 failed requests per host restart.

The second number dominates. Removing a host from rotation before stopping it, not after, is the most important fix in this design.

**Per-host deploy time.**

| Step | Seconds |
|---|---|
| Remove from load balancer and wait for in-flight work | 10 typical, up to 30 for exports |
| Stop old process | 1 |
| Start new process and warm up (connections, caches) | 8 |
| Pass readiness check 3 times, 2 s apart | 6 |
| Return to load balancer | 1 |
| Total | about 26 s, at most 46 s |

Six hosts one at a time is about 6 × 26 s ≈ 2.6 minutes. Add a 10-minute canary stage and the whole deploy takes about 13 minutes, inside the 15-minute target.

**Rollback time.** If the previous artifact is already on each host, rollback is the same 26 s per host without a canary stage: about 2.6 minutes for six hosts. That misses the 2-minute target, so rollback goes two hosts at a time. That briefly drops capacity to 107% of peak, which is acceptable for a short emergency action.

**Cost of alternatives (hypothetical prices).** Blue-green needs a second fleet of six VMs. At $0.10 per VM-hour, keeping green permanently costs 6 × $0.10 × 730 h ≈ $438 a month. Creating it only for each deploy, about 20 minutes each, costs 6 × $0.10 × (20 ÷ 60) × 20 deploys ≈ $4 a day, about $88 a month over 22 working days, but adds VM start time to every deploy.

## API

### Health endpoints on every app instance

| Endpoint | Returns 200 when | Used by |
|---|---|---|
| `GET /livez` | The process is running and its event loop responds | systemd watchdog or a local check; restart if failing |
| `GET /readyz` | The process has finished warming up, can reach the database, and is not draining | Load balancer and deploy script |
| `GET /version` | Always; body is `{"version":"3f9c2ab","schema":"0042"}` | Deploy script, to confirm what is actually running |

The difference between live and ready is the core of draining: a draining instance is alive (do not kill it) but not ready (send it no new work).

### Load balancer

Open-source Nginx detects failed servers passively, by watching real requests fail. Active health checks are a feature of the commercial edition and of other proxies and cloud load balancers. So in this design the deploy script controls membership explicitly, by rewriting the upstream file and reloading Nginx:

```nginx
# /etc/nginx/conf.d/upstream-app.conf  (generated by the deploy script)
upstream app {
    server 10.0.1.11:8080 max_fails=3 fail_timeout=10s;
    server 10.0.1.12:8080 max_fails=3 fail_timeout=10s;
    server 10.0.1.13:8080 down;          # draining for deploy
    server 10.0.1.14:8080 max_fails=3 fail_timeout=10s;
    server 10.0.1.15:8080 max_fails=3 fail_timeout=10s;
    server 10.0.1.16:8080 max_fails=3 fail_timeout=10s;
    keepalive 32;
}
```

```nginx
# /etc/nginx/conf.d/app.conf (excerpt)
location / {
    proxy_pass http://app;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_next_upstream error timeout http_502 http_503;
    proxy_next_upstream_tries 2;
}
```

`nginx -s reload` (or `systemctl reload nginx`) is graceful: Nginx starts new worker processes with the new configuration, and old workers stop accepting new connections but finish the requests they already have. Since version 1.9.13, Nginx does not pass a non-idempotent request such as `POST` to the next server after it has been sent upstream, unless you add `non_idempotent` to `proxy_next_upstream`. Keep it that way: retrying an order creation could place the order twice.

### Deploy commands

```bash
# Deploy a version with a 10-minute canary, then roll to all hosts
./rollout.sh --version 3f9c2ab --canary-minutes 10

# Roll back: deploy the previous version, two hosts at a time, no canary
./rollout.sh --version "$(cat /srv/deploy/previous)" --batch 2 --canary-minutes 0
```

The pipeline triggers the same script:

```yaml
# .github/workflows/deploy.yml
name: deploy

on:
  workflow_dispatch:
    inputs:
      version:
        description: "Commit SHA that passed CI"
        required: true

concurrency:
  group: deploy-production
  cancel-in-progress: false

permissions:
  contents: read

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: production
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v7
      - name: Apply expand-only migrations
        env:
          VERSION: ${{ inputs.version }}
        run: ./scripts/migrate.sh --phase expand "$VERSION"
      - name: Canary, then rolling deploy
        env:
          VERSION: ${{ inputs.version }}
        run: ./scripts/rollout.sh --version "$VERSION" --canary-minutes 10
```

`concurrency` with `cancel-in-progress: false` queues a second deploy instead of cancelling one half-way through, which would leave the fleet on mixed versions. The `production` environment can require approval and holds the deploy credentials, so other workflows cannot read them. The input reaches the shell through an environment variable rather than being pasted into the script text, which avoids script injection.

## Data model

| Data | Where | Shape |
|---|---|---|
| Artifact | Artifact store, copied to `/srv/app/releases/<sha>/` on each host | Immutable; named by commit SHA |
| Current and previous pointers | `/srv/app/current` symlink; `/srv/deploy/previous` file | One SHA each |
| Release record | `deploys` table in an operations database | `id, version, previous_version, started_at, finished_at, state, canary_verdict, actor` |
| Per-host state | Same database | `deploy_id, host, state, version_before, version_after, ready_at` |
| Schema version | `schema_migrations` table in the app database | `version, phase (expand or contract), applied_at` |
| Feature flags | `flags` table or a flag service | `name, enabled, percent, updated_by` |
| Upstream membership | Generated `upstream-app.conf` on the load balancer | One line per host |
| Deploy logs | Pipeline logs plus a structured event per step | `deploy_id, host, step, result, duration_ms` |

The release state machine makes every deploy resumable and auditable:

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Migrating: expand migrations
    Migrating --> Canary: canary host updated
    Canary --> Rolling: metrics within limits
    Canary --> RollingBack: metrics breach limits
    Rolling --> Done: all hosts ready
    Rolling --> RollingBack: host fails readiness
    RollingBack --> RolledBack
    Done --> [*]
    RolledBack --> [*]
```

The rule that makes rollback safe: **both the current and the previous version must run correctly against the current schema.** Every schema change is designed for that, as the migrations deep dive shows.

## High-level design

```mermaid
flowchart LR
    CI[CI: tested artifact] --> AS[(Artifact store)]
    PIPE[Deploy pipeline] --> MIG[Expand migrations]
    MIG --> DB[(PostgreSQL)]
    PIPE --> RO[rollout.sh]
    RO --> LB[Nginx load balancer]
    RO --> H1[Canary host]
    RO --> H2[Hosts 2 to 6]
    LB --> H1
    LB --> H2
    MON[Metrics] --> RO
```

The deploy pipeline does four things in order. It applies expand-only migrations, which old code tolerates. It updates one canary host and sends it a small share of traffic. It compares the canary's error rate and latency with the other hosts. If they match, it rolls the remaining hosts one at a time, draining each first; if not, it rolls the canary back and stops.

The load balancer never routes to a process that is starting or stopping. The database never sees a statement that holds a heavy lock for long. The artifact for both versions is on disk throughout.

## Deep dives

### Draining: stopping a process without dropping requests

The order of operations is the whole trick:

```mermaid
sequenceDiagram
    participant D as Deploy script
    participant LB as Nginx
    participant A as Old process
    participant N as New process
    D->>LB: Mark host down, reload
    Note over LB: Old workers finish, new workers skip host
    D->>D: Wait drain period (10 s, up to 30 s)
    D->>A: SIGTERM via systemctl stop
    A->>A: Stop accepting, finish in-flight, close idle keepalives
    A-->>D: Exit 0
    D->>N: systemctl start with new release
    D->>N: GET /readyz until 3 passes
    D->>LB: Mark host up, reload
```

Notice that traffic stops arriving before the process is asked to stop, and the host returns only after three readiness passes. The app must cooperate:

- On `SIGTERM`, flip `/readyz` to 503, stop accepting new connections, let in-flight requests finish, close idle keep-alive connections, then exit. Most application servers do this on `SIGTERM` by default; check yours.
- Set the stop timeout above the longest legitimate request. With 25 s exports, `TimeoutStopSec=35` in the systemd unit gives them room before `SIGKILL`.
- During warm-up, `/readyz` returns 503 until database pools are open and caches are primed. A host that is "up" but cold serves its first few seconds of traffic slowly, which shows as a p99 spike on every deploy.

If you use a cloud load balancer instead of Nginx, the same steps have different names: deregister the target, wait for the deregistration delay (connection draining), stop, start, wait for the target to pass health checks. On Kubernetes, a `preStop` hook that sleeps a few seconds covers the gap while endpoints update, and the readiness probe gates new pods.

Here is a rolling deploy as the operator sees it:

```anim
{
  "type": "terminal",
  "title": "Canary then rolling deploy",
  "frames": [
    { "lines": ["$ ./rollout.sh --version 3f9c2ab --canary-minutes 10"], "caption": "Start the deploy of commit 3f9c2ab." },
    { "lines": ["$ ./rollout.sh --version 3f9c2ab --canary-minutes 10", "[10.0.1.11] drain 10s  stop  start  ready 3/3  up  (27s)", "canary weight 1 of 96 for 10 min"], "caption": "The first host becomes the canary at about 1% of traffic. Output simplified." },
    { "lines": ["$ ./rollout.sh --version 3f9c2ab --canary-minutes 10", "[10.0.1.11] drain 10s  stop  start  ready 3/3  up  (27s)", "canary weight 1 of 96 for 10 min", "canary: 5xx 0.04% vs 0.05%  p99 790ms vs 810ms  PASS"], "caption": "Canary error rate and p99 match the baseline, so the rollout continues." },
    { "lines": ["[10.0.1.11] drain 10s  stop  start  ready 3/3  up  (27s)", "canary: 5xx 0.04% vs 0.05%  p99 790ms vs 810ms  PASS", "[10.0.1.12] drain 10s  stop  start  ready 3/3  up  (26s)", "[10.0.1.13] drain 10s  stop  start  ready 3/3  up  (26s)"], "caption": "Remaining hosts update one at a time; five stay in service." },
    { "lines": ["[10.0.1.12] drain 10s  stop  start  ready 3/3  up  (26s)", "[10.0.1.13] drain 10s  stop  start  ready 3/3  up  (26s)", "[10.0.1.14..16] done", "deploy 3f9c2ab complete in 12m41s; previous=77e0f1a"], "caption": "All six hosts run the new version; the previous SHA is recorded for rollback." }
  ]
}
```

Notice the line that records `previous=77e0f1a`. Rollback reads that pointer, so it never has to guess or rebuild.

### Canary releases with automatic analysis

Rolling deploys protect against mechanical errors. They do not protect against a bad release: by the time the third host is updated, half the traffic sees the bug. A canary stage limits exposure.

With Nginx's weighted round robin, giving the canary `weight=1` and the five others `weight=19` sends it 1 ÷ (1 + 5 × 19) = 1 ÷ 96 ≈ 1% of requests. At 1,500 requests per second, that is about 16 requests per second, or about 9,400 requests in 10 minutes. That is enough to see an error rate change from 0.05% to 1% with confidence, but not enough to detect a subtle 2% latency shift. Know what your canary can and cannot see.

The analysis compares the canary with the baseline hosts over the same period, not with yesterday. Both see the same traffic mix, so a dinner-time rise in latency affects both equally.

| Signal | Continue if | Stop if |
|---|---|---|
| 5xx rate | Canary ≤ baseline + 0.1 percentage points | Canary > baseline + 0.5 points for 2 minutes |
| p99 latency | Canary ≤ baseline × 1.2 | Canary > baseline × 1.5 for 2 minutes |
| Process restarts | 0 | Any |
| Business metric, e.g. orders placed per request | Within 5% of baseline | Below 80% of baseline |

Thresholds like these are starting points; tune them with real data. Include at least one business signal. A release that returns `200 OK` with an empty menu passes every technical check.

```anim
{
  "type": "bars",
  "title": "Requests failed by a release with a 30% error rate",
  "unit": "failed requests",
  "frames": [
    { "bars": [{ "label": "All at once", "value": 54000 }], "caption": "Deploy to all hosts: 30% of 1,500 req/s for 2 minutes before rollback." },
    { "bars": [{ "label": "All at once", "value": 54000 }, { "label": "Rolling", "value": 27000 }], "caption": "Rolling noticed halfway, then rolled back: still about half the damage." },
    { "bars": [{ "label": "All at once", "value": 54000 }, { "label": "Rolling", "value": 27000 }, { "label": "1% canary", "value": 600 }], "highlight": ["1% canary"], "caption": "A 1% canary stopped after 2 minutes hurts about 600 requests. Illustrative." }
  ]
}
```

Notice the scale: the canary turns an incident into a blip. The arithmetic for the canary bar is 16 requests per second × 30% × 120 s ≈ 580.

Feature flags complement canaries. The deploy ships code with the new behaviour switched off; a separate step turns it on for 1%, 10%, then 100% of users. Turning a flag off is faster than any rollback, and it separates "the binary is safe" from "the feature is safe".

### Database migrations that do not lock

Most deploy outages that are not crashes are locks. In PostgreSQL, many `ALTER TABLE` forms take an `ACCESS EXCLUSIVE` lock, which blocks every read and write on the table. Even a statement that finishes in milliseconds is dangerous: if it has to wait behind a long-running query, every new query on the table queues behind *it*. One slow report plus one quick `ALTER` can freeze the orders table.

Rules for every migration:

1. **Always set a lock timeout.** `SET lock_timeout = '2s';` makes the statement give up instead of building a queue. The migration tool retries a few times with a pause.
2. **Prefer operations that are metadata-only or use weak locks.**

| Change | Safe way in PostgreSQL | Why |
|---|---|---|
| Add a column | `ADD COLUMN note text` (nullable, or with a constant default) | Since version 11, a constant default does not rewrite the table |
| Add an index | `CREATE INDEX CONCURRENTLY idx ON orders (restaurant_id);` | Builds without blocking writes; cannot run inside a transaction; check for an invalid index if it fails |
| Make a column NOT NULL | `ADD CONSTRAINT c CHECK (col IS NOT NULL) NOT VALID;` then `VALIDATE CONSTRAINT c;` then `SET NOT NULL` | Validation takes a weaker lock that allows reads and writes; since version 12, `SET NOT NULL` can use the valid constraint and skip the full scan |
| Add a foreign key | `ADD CONSTRAINT ... NOT VALID;` then `VALIDATE CONSTRAINT` | Same pattern: short lock, then a scan that does not block writes |
| Backfill data | `UPDATE ... WHERE id BETWEEN $1 AND $2` in batches of about 5,000 rows | Short transactions; replica lag stays small |
| Change a column's type | Add a new column, dual-write, backfill, switch reads, drop old | A type change usually rewrites the table under an exclusive lock |

3. **Split breaking changes across deploys with expand and contract.** Renaming `orders.note` to `orders.customer_note` looks like one statement but breaks whichever version does not know the new name. Instead:

```mermaid
flowchart LR
    E1["Deploy 1: add customer_note"] --> E2["Deploy 2: write both, read old"]
    E2 --> B[Backfill in batches]
    B --> E3["Deploy 3: read new, write both"]
    E3 --> C1["Deploy 4: write new only"]
    C1 --> C2["Deploy 5: drop note"]
```

At every step, the running version and the previous version both work with the schema as it is. That is what makes rollback safe at any point. The drop at the end is the only irreversible step, and it happens days later, once nobody will roll back past deploy 4.

The pipeline enforces this split: the deploy job runs only `--phase expand` migrations before the rollout. Contract migrations (drops) are a separate, manually approved job that checks no host runs a version older than the one that stopped using the column.

### Rollback in under two minutes

A rollback that rebuilds is not a rollback. Three things make it fast:

- **Immutable artifacts already on the hosts.** Each host keeps the last five releases, as in the [single-server case study](../01-single-server-web-app/index.md). Rolling back is a symlink switch and a restart.
- **The same path as a deploy.** Rollback uses `rollout.sh` with the previous version, so it drains and health-checks exactly like a deploy. A special emergency path that is never exercised will fail when you need it.
- **Two hosts at a time, no canary.** Six hosts in batches of two is 3 batches × 26 s ≈ 78 s, inside the 2-minute target.

Rollback does not reverse migrations. Because only expand migrations run with a deploy, the old version already works with the new schema. Down-migrations are rarely tested and can destroy data; avoid relying on them.

Decide in advance who may roll back and when. A good default: anyone on call may roll back without asking if error rate or latency is worse than before the deploy. Rolling back a good deploy costs ten minutes; leaving a bad one costs users.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Process stopped before leaving rotation | Burst of 502s on every deploy | Drain first; readiness turns 503 on `SIGTERM` |
| Stop timeout shorter than longest request | Exports cut off mid-download | `TimeoutStopSec` above the longest request; or move exports to a background job |
| Cold start | p99 spike for 10 s after each host returns | Warm-up before readiness passes |
| Retry of non-idempotent request | Duplicate orders | Leave `non_idempotent` out of `proxy_next_upstream`; idempotency keys on order creation |
| Migration waits for a lock | All queries on the table queue; outage | `lock_timeout`; run migrations outside long reporting jobs; use a replica for reports |
| Breaking schema change | Old version errors during rollout or after rollback | Expand and contract; contract only after all hosts are past the change |
| Canary too small to see the problem | Bad release passes analysis | Know detection limits; add business metrics; extend the canary at quiet times |
| Two deploys at once | Fleet ends on mixed versions | Pipeline `concurrency` group; deploy lock in the release table |
| Capacity drops during deploy | Latency rises at peak | One host at a time; check capacity before starting; pause deploys if a host is already unhealthy |
| Load balancer reload fails | Membership change does not apply | `nginx -t` before reload; script checks `/version` through the load balancer |

The most dangerous row is the migration lock, because it is not limited to one host. A bad binary hurts the canary's 1%. A blocked `ALTER TABLE` hurts 100% of requests that touch the table, instantly.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Rolling with canary stage (this design) | No extra hosts; small blast radius; gradual | Mixed versions for minutes; rollback re-rolls hosts | Stateless services with spare capacity of at least one host |
| Blue-green | Instant switch and instant rollback; whole new fleet tested before traffic | Double capacity during deploy; database still shared, so migrations need the same care | Rollback speed matters most, or hosts cannot be updated in place |
| Canary with traffic split by header or user | Target internal users first | Routing logic in the proxy | Risky features, or when 1% random users is too many |
| Feature flags | Release decoupled from deploy; per-user rollout; instant off switch | Flag debt; combinations to test | Product changes with user-visible risk |
| Recreate (stop all, start all) | Simplest; never two versions at once | Downtime on every deploy | Batch jobs, internal tools, or incompatible versions that cannot overlap |

Blue-green and rolling handle the database the same way: there is one database, so both versions share it. No deploy strategy removes the need for expand and contract.

## Evolution

**At 10× (15,000 requests per second, about 60 hosts, 100 deploys a day).** One host at a time now takes 60 × 26 s = 26 minutes. Roll in batches of 10% of the fleet, keeping the 120% capacity rule. Replace the hand-written analysis with a progressive delivery controller that steps traffic through 1%, 5%, 25% and 100% with automated checks at each step. Hosts become immutable images in autoscaling groups, so a deploy creates new instances instead of updating old ones. Large tables need online schema change tools that copy a table in the background and swap it in.

**At 100×.** The service runs in several regions or cells, each a full copy of the stack. Deploys go to one cell first, bake, then fan out. A bad release is contained to one cell by design. Deploy pipelines become shared platform infrastructure with deploy freezes, automated rollback on alert, and an audit trail per change. Database changes are reviewed by a migration linter that rejects unsafe statements before they reach a pipeline.

What does not change: drain before stop, ready before traffic, expand before contract, and the previous version always one command away.

## Interview walkthrough

The prompt is usually "Design deploys so we can ship many times a day with no downtime." The interviewer is listening for the separation between mechanics (draining, health checks) and risk (canaries, rollback), and for whether you raise database migrations without being asked.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Fleet size and load balancer type; stateless or not; longest request; deploys per day; schema change frequency; rollback expectation |
| 5–10 | Estimate | Capacity with one host out; why killing a host fails about 1,500 requests; per-host deploy time; total deploy and rollback time |
| 10–15 | Interfaces | `/livez` versus `/readyz` versus `/version`; load balancer membership; deploy and rollback commands; pipeline concurrency |
| 15–20 | State | Artifacts by SHA; previous pointer; release state machine; schema version table |
| 20–25 | High level | Pipeline: expand migrations, canary, analysis, rolling; load balancer; metrics feed |
| 25–40 | Deep dives | Draining sequence; canary sizing and analysis; expand and contract with `lock_timeout` and `CONCURRENTLY` |
| 40–45 | Wrap-up | Rollback path; biggest risk is a locking migration; 10× changes |

Likely follow-ups:

- **"What about WebSockets or long-lived connections?"** Draining cannot wait for hours. Stop accepting new connections, send clients a reconnect message, and close existing ones in a spread over a minute or two so they do not all reconnect at once. Clients must handle reconnects anyway.
- **"How do you roll back a migration?"** You usually do not. Because only additive changes run with a deploy, the old code works with the new schema. You roll back the code and leave the schema. Destructive changes happen later, separately, when rollback past them is no longer needed.
- **"Blue-green or canary?"** Blue-green when rollback must be a single switch and you can afford double capacity briefly. Canary when you want to limit blast radius with less spare capacity. Many teams combine them: create green, send it 1% first, then switch.

## Further reading

- [Nginx upstream module](https://nginx.org/en/docs/http/ngx_http_upstream_module.html): `server` parameters such as `weight`, `max_fails`, `fail_timeout`, `down` and `keepalive`.
- [Controlling nginx](https://nginx.org/en/docs/control.html): how a reload replaces worker processes gracefully.
- [PostgreSQL ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html): which forms take which locks, `NOT VALID` and `VALIDATE CONSTRAINT`.
- [PostgreSQL CREATE INDEX](https://www.postgresql.org/docs/current/sql-createindex.html): building indexes concurrently and its caveats.
- [PostgreSQL explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html): lock modes and what conflicts with what.
- [GitHub Actions environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments): approvals, protection rules and environment secrets for deploy jobs.
