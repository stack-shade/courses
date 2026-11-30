---
title: "Deployment and safe evolution"
slug: "25-deployment-and-evolution"
number: 25
module: "production"
summary: "CI/CD, blue-green and canary releases, feature flags, and zero-downtime schema migrations."
objectives:
  - "Choose a rollout strategy and rollback plan"
  - "Use feature flags without creating debt"
  - "Run an expand-and-contract schema migration"
prerequisites: ["21-reliability-slos-and-error-budgets", "22-observability"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Google SRE Workbook: Canarying Releases"
    url: "https://sre.google/workbook/canarying-releases/"
  - title: "Google SRE Book: Release Engineering"
    url: "https://sre.google/sre-book/release-engineering/"
  - title: "Automated Canary Analysis at Netflix with Kayenta"
    url: "https://netflixtechblog.com/automated-canary-analysis-at-netflix-with-kayenta-3260bc7acc69"
  - title: "Feature Toggles (aka Feature Flags), Pete Hodgson on martinfowler.com"
    url: "https://martinfowler.com/articles/feature-toggles.html"
  - title: "ParallelChange, Danilo Sato on martinfowler.com"
    url: "https://martinfowler.com/bliki/ParallelChange.html"
  - title: "PostgreSQL documentation: ALTER TABLE"
    url: "https://www.postgresql.org/docs/current/sql-altertable.html"
  - title: "PostgreSQL documentation: CREATE INDEX"
    url: "https://www.postgresql.org/docs/current/sql-createindex.html"
---

## Why this matters

A checkout service handles 2,000 requests per second around the clock. Its SLO is 99.9% of requests succeed over 30 days. A 30-day month has 2,592,000 seconds, so the service sees about 5.18 billion requests a month, and the error budget allows about 5.18 million failures.

A release goes out with a bug that makes every request fail, and it takes 10 minutes to notice and roll back. The damage depends on how the release went out:

| How the bad release shipped | Traffic exposed | Failed requests in 10 min | Share of monthly budget |
|---|---|---|---|
| All servers at once | 100% | 2,000 × 600 = 1,200,000 | about 23% |
| Canary on 5% of servers | 5% | 100 × 600 = 60,000 | about 1.2% |
| Canary on 1% of servers | 1% | 20 × 600 = 12,000 | about 0.2% |

The code was equally broken in every row. Only the blast radius changed. Changes (binaries, config pushes, flag flips, schema migrations) are a leading cause of outages, a point the Google SRE Workbook makes in its canarying chapter. You cannot stop shipping, so you design the shipping process the same way you design the system.

## Mental model

Think of a release as a **ratchet with a safety catch**. Each click moves the change closer to everyone: build, tests, a few servers, all servers. A check must pass before each click. If a check fails, the catch releases and the change slides back to the last safe position. Nothing jumps from "merged" to "everyone" in one move.

```mermaid
flowchart LR
  A["Commit"] --> B["Build once"]
  B --> C["Tests"]
  C --> D["Artifact registry (immutable)"]
  D --> E["Staging"]
  E --> F["Canary 1% then 5%"]
  F --> G["25% then 50%"]
  G --> H["100%"]
  F -- "analysis fails" --> R["Roll back to previous artifact"]
  G -- "analysis fails" --> R
```

Notice that one artifact moves along the whole line, so production runs the exact bytes that passed the tests. Notice also that rollback arrows leave from production stages: only real traffic catches some bugs, so the rollout itself is a test with a limited audience.

## Pipelines and rollout strategies

### Build once, promote everywhere

Continuous integration (CI) means every change is merged often and verified automatically. Continuous delivery (CD) means every verified change is ready to deploy through a scripted, routine process. A typical pipeline:

1. **Build** one artifact, such as a container image, from a lockfile.
2. **Test** with unit, integration and API contract tests.
3. **Publish** to a registry under an immutable identifier, ideally the content digest (`sha256:...`), not a mutable tag like `latest`.
4. **Deploy to staging** and run smoke and end-to-end tests.
5. **Roll out progressively** to production with automated checks between stages.

The key rule is **build once, promote**. Rebuilding per environment can pull different dependency versions than the ones you tested. Per-environment settings (hosts, credentials) are injected at deploy time. This also makes rollback simple: the previous version is the previous digest, already in the registry and known to work.

> [!NOTE]
> Config changes are releases too. A bad timeout or routing rule can take a service down as fast as bad code. Give config the same review, versioning, staged rollout and fast revert.

### Four ways to replace a running version

| Strategy | How it works | Extra capacity | Rollback speed | Versions mixed? | Choose when |
|---|---|---|---|---|---|
| Rolling | Replace instances in batches, say 10% at a time | One batch | Minutes | Yes, during rollout | Default for stateless services |
| Blue-green | Build a full new fleet, switch the router to it | 2× during switch | Seconds | Briefly; both share the database | Clean cutover, capacity is affordable |
| Canary | Send a small share of traffic to the new version, compare, widen | Small | Seconds to minutes | Yes, for the whole rollout | User-facing services where small regressions matter |
| Shadow | Copy live requests to the new version, discard its responses | Up to 2× | Nothing to undo | New version not serving | Rewrites and load tests of read paths |

A plain **rolling** update stops only if health checks fail, and health checks rarely notice a 2% rise in errors. **Blue-green** gives the cleanest application rollback but does not roll back data written in a new format. **Canary** is a rolling update that pauses to ask "is the new version worse?" before each step. **Shadow** traffic is safe only for reads or sandboxed writes; a shadow copy that charges a card has a real side effect.

### Rollback or roll forward

When a release misbehaves you can **roll back** (redeploy the previous artifact) or **roll forward** (ship a fix). Roll back first: it is fast, rehearsed, and needs no diagnosis under pressure. Roll forward only when rollback is impossible, for example when the new version wrote data the old one cannot read. The migration pattern later in this lesson exists to keep rollback possible.

## Canary analysis

"Watch the dashboards for a while" misses small regressions and does not scale. Automated canary analysis turns the judgement into a repeatable test.

### Compare against a baseline, not the old fleet

Comparing the canary to the rest of production is biased. Canary instances are freshly started: cold caches, unwarmed JIT, new connection pools. The old fleet has been warm for days. A difference could mean "new process", not "new code".

The fix, described by Netflix and Google for their open-source Kayenta tool, is a **baseline**: a small group running the *old* version, started at the same time as the canary, of the same size, getting the same traffic share. Now the only systematic difference is the code.

```mermaid
flowchart LR
  LB["Load balancer"] --> P["Production, old, 90%"]
  LB --> B["Baseline, old, 5%"]
  LB --> C["Canary, new, 5%"]
  B --> M["Metrics store"]
  C --> M
  M --> J["Canary judge"]
  J -- "pass" --> W["Widen rollout"]
  J -- "fail" --> X["Roll back canary"]
```

The judge reads only baseline and canary metrics. Production keeps serving most users and stays out of the comparison.

### What to measure and how to decide

Pick metrics a user would feel, plus a few that predict trouble:

- **Error rate**: share of requests returning 5xx or failing a business check.
- **Latency** at p50 and p99. Regressions often appear only in the tail.
- **Saturation**: CPU, memory, garbage-collection pauses, connections.
- **Business signals**: checkouts per minute, successful logins.

Give each metric a direction and a tolerance, and leave out metrics the change is meant to move.

The judge collects samples from both groups over the bake time and asks, per metric, whether the canary is meaningfully worse. Kayenta's default judge uses a Mann-Whitney U test, which does not assume latency is normally distributed. It scores the share of metrics that pass, then promotes, rolls back, or asks a human. A simpler threshold rule also works. What matters is a same-age baseline, enough samples, and an automatic action.

### Step sizes and bake times

Small steps shrink blast radius. Long bake times collect data and let slow problems, like memory leaks, show up. A common shape, illustrative rather than standard:

| Stage | Traffic on new version | Bake time | Purpose |
|---|---|---|---|
| 1 | 1% | 15 min | Catch crashes and obvious errors |
| 2 | 5% | 30 min | Enough samples for comparison |
| 3 | 25% | 30 min | Catch load-dependent problems |
| 4 | 50% | 30 min | Last check before majority |
| 5 | 100% | Keep old version ready 24 h | Watch for slow leaks |

A low-traffic service may need hours per stage, or larger percentages. Avoid overlapping rollouts: two changes at once make the comparison meaningless.

## Feature flags

A deployment puts code on servers. A release turns behaviour on for users. Feature flags separate the two: you deploy with the new path off, then enable it for a percentage of users, a region, or internal accounts, without another deploy.

### Four kinds of flags

Pete Hodgson's article on feature toggles sorts flags by lifetime and how often they change. Each kind needs different hygiene.

| Flag type | Purpose | Typical lifetime | Who flips it | Example |
|---|---|---|---|---|
| Release | Hide unfinished or unproven code | Days to weeks | Shipping team | New checkout page |
| Ops (kill switch) | Turn off an expensive path under load | Months to permanent | On-call | Disable recommendations when the database is hot |
| Experiment | Split users into A/B cohorts | Length of experiment | Product and data teams | Two pricing layouts |
| Permission | Enable features per customer or plan | Permanent | Product tooling | Beta access, premium tier |

Release flags add a faster safety catch: turning one off takes seconds. Kill switches are the graceful degradation of lesson 23.

### Flag debt

Each flag doubles the code paths it guards. Ten independent flags allow 1,024 combinations, and nobody tests them all. Control the debt:

- Give every release flag an **owner and an expiry date** at creation, and fail a CI check or open a ticket when it expires.
- **Delete the flag and the dead branch** once the feature is stable at 100%. Removal is part of done.
- Evaluate flags **from a local cache with safe defaults**, so the flag service is never a single point of failure.
- **Log flag changes** like deploys. During an incident, "what changed?" includes flag flips.

> [!WARNING]
> A flag guards code, not data. If the new path writes data in a new format, turning the flag off does not convert that data back.

## Changing data and schemas safely

### N and N-1 run together

During a rollout, the old version (N-1) and new version (N) serve traffic at once, and a rollback brings N-1 back while N's writes remain. So every change to shared data (a database, queue, cache or API) needs:

- **Backward compatibility**: the new version reads data written by the old one.
- **Forward compatibility**: the old version reads, or safely ignores, data written by the new one.

Formats like Protocol Buffers help if you only add optional fields. A database schema needs compatibility built by hand.

### Expand and contract

**Expand and contract**, also called parallel change, splits a breaking change into non-breaking steps. **Expand**: add the new structure beside the old. **Migrate**: move writers, data and readers over. **Contract**: remove the old structure once nothing uses it. Each step deploys separately and can be reversed alone.

Take renaming `users.fullname` to `users.display_name` in PostgreSQL. The one-liner is:

```sql
ALTER TABLE users RENAME COLUMN fullname TO display_name;
```

The statement is fast; the code is the problem. Once it commits, every instance on the current version fails on `SELECT fullname`. Deploy code first and the new code fails on `display_name`. No ordering works with a rolling deploy. Here is the safe sequence.

```mermaid
stateDiagram-v2
  [*] --> Expand: add display_name, nullable
  Expand --> DualWrite: deploy R1, write both
  DualWrite --> Backfill: copy old rows in batches
  Backfill --> ReadNew: deploy R2, read new with fallback
  ReadNew --> StopOld: deploy R3, stop writing fullname
  StopOld --> Contract: drop fullname
  Contract --> [*]
```

Each arrow ships only after the previous state is stable everywhere.

**Step 1: expand.** Add the column as nullable with no default, which in PostgreSQL changes only the catalog. If `fullname` is `NOT NULL`, relax it now, because a later release stops writing it.

```sql
SET lock_timeout = '2s';
ALTER TABLE users ADD COLUMN display_name text;
ALTER TABLE users ALTER COLUMN fullname DROP NOT NULL;
```

Even a fast `ALTER TABLE` takes a brief `ACCESS EXCLUSIVE` lock. If a long transaction blocks it, the `ALTER` waits and every later query on the table queues behind it. `lock_timeout` makes the migration fail fast and retry instead of freezing the table.

**Step 2: deploy R1, which writes both columns.** Inserts and updates set both to the same value. Reads still use `fullname`. Rolling back to R0 is safe because R0 ignores the new column.

**Step 3: backfill in batches.** One giant `UPDATE` holds row locks on millions of rows, bloats the write-ahead log and lags replicas. Walk the primary key instead:

```sql
-- run repeatedly by a backfill job, advancing :start each time
UPDATE users
SET display_name = fullname
WHERE id >= :start AND id < :start + 5000
  AND display_name IS NULL;
```

`display_name IS NULL` makes the job idempotent, so re-running a batch or racing with R1's dual writes is harmless. Pause between batches and watch replica lag.

**Step 4: deploy R2, which reads the new column with a fallback.** R2 reads `COALESCE(display_name, fullname)` and still writes both. To enforce non-null without a long exclusive lock:

```sql
ALTER TABLE users ADD CONSTRAINT display_name_not_null
  CHECK (display_name IS NOT NULL) NOT VALID;
ALTER TABLE users VALIDATE CONSTRAINT display_name_not_null;
```

`NOT VALID` skips existing rows, so it is quick. `VALIDATE CONSTRAINT` scans under a weaker lock that allows reads and writes. A plain `SET NOT NULL` scans the table while holding `ACCESS EXCLUSIVE`, though from PostgreSQL 12 it can skip the scan if a valid check constraint already proves no nulls. If the column needs an index, use `CREATE INDEX CONCURRENTLY`: it does not block writes, cannot run inside a transaction block, and can leave an invalid index if it fails.

**Step 5: deploy R3, which stops writing `fullname`.** Ship this only once R2 runs everywhere and R1 is no longer a rollback target, because R1 reads `fullname`.

**Step 6: contract.** After a waiting period, often a release cycle or two, drop the column:

```sql
ALTER TABLE users DROP COLUMN fullname;
```

This is the only irreversible step. Take a backup and confirm in query logs that nothing reads `fullname`. ORMs that cache column lists must ignore the column one release earlier.

| Step | What ships | Reverse it by |
|---|---|---|
| 1. Expand | New nullable column | Drop the unused column |
| 2. Dual write (R1) | Code writes both | Redeploy R0 |
| 3. Backfill | Data job | Nothing; old column untouched |
| 4. Read new (R2) | Reads new with fallback | Redeploy R1 |
| 5. Stop old writes (R3) | Writes only new | Redeploy R2 |
| 6. Contract | Drop old column | Restore from backup |


```anim
{
  "type": "table",
  "title": "Renaming fullname to display_name, step by step",
  "columns": ["Step", "fullname", "display_name", "Reads use"],
  "frames": [
    { "rows": [["Start (R0)", "written", "-", "fullname"]], "caption": "Before the change, every version reads and writes fullname." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"]], "highlightRows": [1], "caption": "Expand adds display_name as a nullable column; no code uses it yet." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"], ["2. R1", "written", "written", "fullname"]], "highlightRows": [2], "caption": "R1 writes both columns but still reads fullname." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"], ["2. R1", "written", "written", "fullname"], ["3. Backfill", "written", "old rows copied", "fullname"]], "highlightRows": [3], "caption": "A batched job copies old rows into display_name." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"], ["2. R1", "written", "written", "fullname"], ["3. Backfill", "written", "old rows copied", "fullname"], ["4. R2", "written", "written", "new, with fallback"]], "highlightRows": [4], "caption": "R2 reads display_name with a fallback and still writes both." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"], ["2. R1", "written", "written", "fullname"], ["3. Backfill", "written", "old rows copied", "fullname"], ["4. R2", "written", "written", "new, with fallback"], ["5. R3", "not written", "written", "display_name"]], "highlightRows": [5], "caption": "R3 stops writing fullname once R1 is no longer a rollback target." },
    { "rows": [["Start (R0)", "written", "-", "fullname"], ["1. Expand", "written", "nullable, empty", "fullname"], ["2. R1", "written", "written", "fullname"], ["3. Backfill", "written", "old rows copied", "fullname"], ["4. R2", "written", "written", "new, with fallback"], ["5. R3", "not written", "written", "display_name"], ["6. Contract", "dropped", "written", "display_name"]], "highlightRows": [6], "caption": "Contract drops fullname, the only irreversible step." }
  ]
}
```

Notice that fullname is written until R3, so every earlier release stays a safe rollback target.

The same pattern handles splitting tables, changing types, or changing an API field. It costs more releases, but each is boring, which is the goal.

## Worked example

A marketplace order service runs 40 instances at 4,000 requests per second at peak, with an SLO of 99.9% success and 99% of requests under 300 ms over 30 days. Release 2.14 adopts a new pricing library and must rename `orders.amount` to `orders.total_cents`. Numbers are illustrative.

**Step 1: split the work.** The rename and the library are separate risks. Release 2.14 holds only the expand step and dual-write code. The library ships in 2.15 behind a release flag. Mixing them would make a failed canary impossible to attribute.

**Step 2: pick the rollout.** The service is user-facing and stateless, so: canary with a baseline. At 5%, canary and baseline each get 2 instances and about 200 requests per second.

**Step 3: check sample size.** Baseline error rate is about 0.1%. In 30 minutes each group serves 200 × 1,800 = 360,000 requests, so the baseline expects about 360 errors. A regression to 0.2% gives about 720. Noise on a count is roughly its square root (about 19 for 360), so that gap is unmistakable. Stage 1 at 1% sees only about 36 errors per group, enough to catch crashes, which is its job.

**Step 4: run it.** Stage 1 passes. At stage 2 the judge reports errors and p50 as pass, but p99 latency is 340 ms on the canary against 250 ms on the baseline for the whole 30 minutes. The score falls below threshold and the canary rolls back automatically. Exposure: 5% of traffic for 30 minutes, mostly slow rather than failed.


```anim
{
  "type": "graph",
  "title": "Canary for release 2.14 against a baseline",
  "nodes": [
    { "id": "lb", "label": "Load balancer", "col": 0, "row": 2 },
    { "id": "p", "label": "Production, old", "col": 2, "row": 0 },
    { "id": "b", "label": "Baseline, old", "col": 2, "row": 2 },
    { "id": "c", "label": "Canary, 2.14", "col": 2, "row": 4 },
    { "id": "j", "label": "Canary judge", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "lb", "to": "p" },
    { "from": "lb", "to": "b" },
    { "from": "lb", "to": "c" },
    { "from": "b", "to": "j", "label": "metrics" },
    { "from": "c", "to": "j", "label": "metrics" }
  ],
  "frames": [
    { "active": ["lb", "p"], "edges": [["lb", "p"]], "caption": "Before the rollout, all 40 instances run the old version." },
    { "active": ["lb", "b", "c"], "edges": [["lb", "b"], ["lb", "c"]], "status": { "b": "1%", "c": "1%" }, "caption": "Stage 1 sends 1% to each group and passes." },
    { "active": ["lb", "b", "c"], "edges": [["lb", "b"], ["lb", "c"]], "status": { "b": "5%", "c": "5%" }, "caption": "Stage 2: each group gets 2 instances and about 200 requests per second." },
    { "active": ["b", "c", "j"], "edges": [["b", "j"], ["c", "j"]], "status": { "b": "p99 250 ms", "c": "p99 340 ms" }, "caption": "Errors and p50 pass, but canary p99 is 340 ms against 250 ms." },
    { "active": ["j", "c"], "status": { "j": "fail", "c": "rolled back" }, "caption": "The score falls below threshold and the canary rolls back automatically." }
  ]
}
```

Notice that only 5% of traffic ever saw the slow version, and no human had to make the call.

**Step 5: diagnose.** Comparing traces (lesson 22) shows the dual-write code issues two `UPDATE` statements instead of one. Release 2.14.1 writes both columns in one statement and passes every stage.

**Step 6: finish the migration.** The backfill covers 30 million orders in batches of 5,000: 6,000 batches. At about 100 ms per batch including a pause, that is 600 seconds, about 10 minutes. Release 2.16 reads `total_cents` with a fallback. Release 2.17 stops writing `amount`. Two weeks later, with no reads of `amount` in query logs, the column is dropped.

The failed canary touched at most 360,000 requests out of about 10.4 billion a month at peak rate.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Rolling update | Cheap, built into orchestrators | No comparison; mixed versions | Low-risk changes to stateless services |
| Blue-green | Instant switch and switch-back | Double capacity; database not rolled back | Fast cutover and 2× is affordable |
| Canary with baseline | Small blast radius, measured decision | Slower; needs good metrics | User-facing services with enough traffic |
| Shadow traffic | Real load, no user impact | Up to 2× cost; unsafe for side effects | Rewrites and read-heavy paths |
| Feature flags | Release decoupled from deploy; instant off | Path explosion; flag debt | Risky features, gradual launches, kill switches |
| Expand and contract | Zero-downtime, reversible schema change | Several releases; temporary dual writes | Any schema change running code depends on |

Failure modes:

- **Blind canary.** A bug in a rare request type, or one that appears only at full load, can pass at 5%. Add business metrics and keep the later stages.
- **Shared-state contamination.** Canaries share databases, caches and queues, so a bad cache entry hits everyone. Version cache keys and message schemas.
- **Flag service outage.** Synchronous flag lookups on every request turn a flag outage into a product outage.
- **Migration lock pile-up.** An `ALTER TABLE` waiting for a lock blocks every later query on that table.

## Common mistakes

- **Rebuilding the artifact for production:** what you tested is not what you ship. Build once, publish by digest, promote the same artifact.
- **Comparing the canary to the whole fleet:** fresh processes look worse than warm ones regardless of code. Start a same-size baseline at the same time.
- **Bundling a schema change with a feature:** failures cannot be attributed and rollback may be impossible. Ship the expand step alone first.
- **Dropping a column in the release that stops using it:** instances on the old version fail at once. Wait until no running or rollback-target version references it.
- **Never removing release flags:** paths multiply and stale flags get flipped by accident. Set an owner and expiry, and delete the flag when done.
- **One giant backfill `UPDATE`:** it holds locks, bloats logs and lags replicas. Batch by primary key, keep it idempotent, throttle on replica lag.

## In an interview

Deployment appears as a follow-up to almost any design: "How would you roll this out?" or "How do you change this schema without downtime?"

A strong answer covers: an immutable artifact promoted through stages; a canary judged against a baseline with automatic rollback; rollback as the default; flags with a removal plan; and expand and contract, naming the steps.

Likely follow-ups:

- **"How do you know the canary is healthy?"** Compare it with a same-age baseline on errors, tail latency, saturation and a business metric, with enough samples, and automate the decision.
- **"Add a NOT NULL column to a 500-million-row table."** Add it nullable, dual-write, backfill in batches, then add `CHECK ... NOT VALID` and validate it, so no step holds an exclusive lock during a full scan.
- **"Blue-green or canary?"** Blue-green for fast atomic cutovers when double capacity is affordable; canary for a measured decision on a small slice. They combine: canary onto the green fleet, then shift the rest.

## Practice

1. A service gets 500 requests per second with a 0.2% baseline error rate. You want about 100 expected baseline errors per group before judging. At a 5% canary, how long is the bake time?

> [!TIP]
> **Answer:** Each group gets 5% of 500 = 25 requests per second. 100 errors at 0.2% needs 50,000 requests. 50,000 / 25 = 2,000 seconds, about 33 minutes. To go faster, use a 10% canary (about 17 minutes) or judge on latency, which samples every request.

2. Change `events.created_at` from `timestamp` to `timestamptz`. List the expand-and-contract steps.

> [!TIP]
> **Answer:** (1) Add nullable `created_at_tz timestamptz`. (2) Deploy code that writes both, converting with an explicit time zone. (3) Backfill in batches where `created_at_tz IS NULL`. (4) Deploy code that reads `created_at_tz` with a fallback. (5) Deploy code that stops writing `created_at`. (6) After a waiting period, drop `created_at`; any rename back is its own cycle.

## Recap

- Most outages start with a change, so design the release process as part of the system.
- Build one immutable artifact, publish it by digest, and promote it through every stage.
- Rolling, blue-green, canary and shadow trade capacity, speed and measurement.
- Judge canaries against a same-size, same-age baseline and roll back automatically.
- Prefer rollback, and keep it possible by keeping N and N-1 compatible.
- Give each release flag an owner, an expiry and a removal plan.
- Expand and contract: add, dual-write, backfill, read new, stop old, drop.
- Mind PostgreSQL locks: `lock_timeout`, `NOT VALID` constraints, `CREATE INDEX CONCURRENTLY`.

## Further reading

- [Google SRE Workbook: Canarying Releases](https://sre.google/workbook/canarying-releases/): how Google structures canaries, chooses metrics and relates them to error budgets.
- [Google SRE Book: Release Engineering](https://sre.google/sre-book/release-engineering/): hermetic builds, build-once artifacts and release automation.
- [Automated Canary Analysis at Netflix with Kayenta](https://netflixtechblog.com/automated-canary-analysis-at-netflix-with-kayenta-3260bc7acc69): one company's open-source canary judge and its baseline-versus-canary setup.
- [Feature Toggles (aka Feature Flags)](https://martinfowler.com/articles/feature-toggles.html): the four flag categories and how to manage each.
- [ParallelChange](https://martinfowler.com/bliki/ParallelChange.html): a short statement of the expand, migrate, contract pattern.
- [PostgreSQL: ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html): lock levels per subcommand, including `NOT VALID` and `VALIDATE CONSTRAINT`.
