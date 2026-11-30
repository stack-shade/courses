---
title: "Deployment and safe evolution"
subtitle: "Ship often without breaking things"
---

<!-- layout: title -->
# Deployment and safe evolution
CI/CD, canaries, feature flags and zero-downtime migrations

???
This lesson is about the moment code meets users. Most outages begin with a change, so the release process deserves the same design care as the system itself. We will cover pipelines, rollout strategies, canary analysis, feature flags and schema migrations.

---

<!-- layout: numbers -->
# Same bug, different blast radius
- **1,200,000** failed requests if shipped to 100% for 10 minutes
- **60,000** failed requests on a 5% canary
- **23% vs 1.2%** of a 99.9% monthly error budget

???
Take a service at two thousand requests per second with a 99.9 percent SLO. A release that fails every request for ten minutes burns about a quarter of the month's budget if it went everywhere at once. The same bug on a five percent canary costs about one percent. The code is identical; only the rollout changed.

---

<!-- layout: diagram -->
# A release is a ratchet with a safety catch

```mermaid
flowchart LR
  A["Build once"] --> B["Tests"]
  B --> C["Registry (immutable)"]
  C --> D["Staging"]
  D --> E["Canary"]
  E --> F["100%"]
  E -- "fails" --> R["Roll back"]
```

Each click forward needs a passing check.

???
Picture a ratchet. Each stage moves the change closer to everyone, and each move needs a passing check. When a check fails, the catch releases and we slide back to the last safe artifact. Notice that the rollback arrow leaves from production, because real traffic is the final test.

---

<!-- layout: bullets -->
# Build once, promote everywhere
- Build one artifact from a lockfile
- Publish by **content digest**, not a mutable tag like `latest`
- Inject per-environment config at deploy time
- Rollback means redeploying the previous digest
- Config pushes are releases too

???
If you rebuild for each environment, production may get dependencies you never tested. So build once, publish by digest, and promote the exact same bytes. Rollback then becomes trivial: redeploy the previous digest. And remember that config changes break things just as fast as code.

---

<!-- layout: bullets -->
# Four ways to replace a version
- **Rolling**: batches of instances; cheap, but no comparison
- **Blue-green**: switch the router between fleets; 2× capacity
- **Canary**: small slice first, measure, then widen
- **Shadow**: copy traffic, discard responses; reads only

???
Rolling updates are the orchestrator default, but they only stop on failed health checks. Blue-green gives an instant switch-back but costs double capacity and does not roll back data. Canary adds measurement. Shadow traffic tests a new version with zero user impact, but only for operations without side effects.

---

<!-- layout: compare -->
# Rollback or roll forward?
## Roll back
- Fast and rehearsed
- No diagnosis needed under pressure
- The default first move
## Roll forward
- Ship a fix instead
- Only when rollback is impossible or riskier
- Example: new data the old version cannot read

???
When something goes wrong, roll back first. It is quick and does not require understanding the bug at three in the morning. Roll forward only when the old version cannot cope with what the new version already did. The rest of this lesson is about making sure rollback stays possible.

---

<!-- layout: section -->
# Canary analysis
Turning "looks fine" into a test

???
Watching dashboards misses small regressions. Let's make the canary decision repeatable and automatic.

---

<!-- layout: diagram -->
# Compare canary to a fresh baseline

```mermaid
flowchart LR
  LB["Load balancer"] --> P["Prod, old, 90%"]
  LB --> B["Baseline, old, 5%"]
  LB --> C["Canary, new, 5%"]
  B --> J["Canary judge"]
  C --> J
  J --> D["Promote or roll back"]
```

Same size, same start time, same traffic share.

???
Fresh instances have cold caches and unwarmed runtimes, so comparing them to a warm fleet is biased. The fix is a baseline: old code, started at the same moment as the canary, same size, same traffic. Now the only systematic difference is the code. This is the setup Netflix and Google describe for their Kayenta tool.

---

<!-- layout: anim -->
# The judge catches a tail regression

```anim
{
  "type": "graph",
  "title": "Canary for release 2.14",
  "nodes": [
    { "id": "lb", "label": "Load balancer", "col": 0, "row": 1 },
    { "id": "b", "label": "Baseline, old", "col": 2, "row": 0 },
    { "id": "c", "label": "Canary, new", "col": 2, "row": 2 },
    { "id": "j", "label": "Judge", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "lb", "to": "b" },
    { "from": "lb", "to": "c" },
    { "from": "b", "to": "j" },
    { "from": "c", "to": "j" }
  ],
  "frames": [
    { "active": ["lb", "b", "c"], "edges": [["lb", "b"], ["lb", "c"]], "status": { "b": "5%", "c": "5%" }, "caption": "Each group takes 5% of traffic for 30 minutes." },
    { "active": ["b", "c", "j"], "edges": [["b", "j"], ["c", "j"]], "status": { "b": "p99 250 ms", "c": "p99 340 ms" }, "caption": "Errors and p50 pass, but canary p99 is 340 ms." },
    { "active": ["j", "c"], "status": { "j": "fail", "c": "rolled back" }, "caption": "The score falls below threshold and the canary rolls back." }
  ]
}
```

Judge errors, p50, p99, saturation and business signals.

???
The judge compares the canary only with the same-age baseline, metric by metric: error rate, latency at p50 and p99, saturation and a business signal. Here errors and median latency pass, but p99 sits at three hundred forty milliseconds against two hundred fifty for the whole bake. The score falls below the threshold, so the canary rolls back with no human in the loop.

---

<!-- layout: numbers -->
# Is there enough data?
- **200 req/s** per group at a 5% canary
- **360,000** requests per group in 30 minutes
- **360 vs 720** errors at 0.1% vs 0.2%

???
Check the sample size before trusting a verdict. At five percent of four thousand requests per second, each group gets two hundred per second. Thirty minutes gives three hundred sixty thousand requests, and a doubling of the error rate shows up as hundreds of extra errors, far above the noise. At one percent for fifteen minutes you only catch crashes, which is fine for that stage.

---

<!-- layout: section -->
# Feature flags
Deploy is not release

???
Flags let us put code on servers without turning it on for users. That gives us a second, faster safety catch.

---

<!-- layout: bullets -->
# Four kinds of flags
- **Release**: hide unfinished code; days to weeks
- **Ops / kill switch**: shed expensive work; long-lived
- **Experiment**: A/B cohorts; length of the test
- **Permission**: per-customer features; permanent

???
Flags differ in how long they live and who flips them. Release flags should die within weeks. Kill switches are operational tools for on-call engineers. Experiment and permission flags belong to product. Each kind needs different hygiene.

---

<!-- layout: bullets -->
# Keep flag debt under control
- Every release flag gets an **owner and expiry**
- Delete the flag and dead branch when done
- Evaluate from a local cache with safe defaults
- Log flips like deploys
- A flag guards code, **not data**

???
Ten flags give over a thousand combinations, and nobody tests them all. So give each release flag an owner and an expiry, and treat removal as part of done. Never make the flag service a single point of failure. And remember: turning a flag off does not convert data the new path already wrote.

---

<!-- layout: statement -->
# During a rollout, N and N-1 share the same data
New code must read old data; old code must survive new data.

???
Rolling and canary deploys mean both versions run at once, often for an hour. A rollback brings the old version back while the new one's writes remain. So every change to shared data must be both backward and forward compatible. Schemas do not give you that for free.

---

<!-- layout: diagram -->
# Expand and contract: renaming a column

```mermaid
stateDiagram-v2
  [*] --> Expand: add display_name
  Expand --> DualWrite: write both
  DualWrite --> Backfill: batch copy
  Backfill --> ReadNew: read new, fall back
  ReadNew --> StopOld: stop writing fullname
  StopOld --> Contract: drop fullname
  Contract --> [*]
```

Each arrow is a separate, reversible deploy.

???
A direct rename breaks whichever version is running. Instead we expand by adding the new column, write to both, backfill old rows, switch reads with a fallback, stop writing the old column, and finally drop it. Every step can be rolled back on its own except the final drop, which comes last.

---

<!-- layout: anim -->
# Which column each release uses

```anim
{
  "type": "table",
  "title": "Renaming fullname to display_name",
  "columns": ["Release", "Writes", "Reads"],
  "frames": [
    { "rows": [["R1", "both", "fullname"]], "caption": "R1 writes both columns and still reads the old one." },
    { "rows": [["R1", "both", "fullname"], ["R2", "both", "new, fallback"]], "highlightRows": [1], "caption": "After the backfill, R2 reads the new column with a fallback." },
    { "rows": [["R1", "both", "fullname"], ["R2", "both", "new, fallback"], ["R3", "new only", "new"]], "highlightRows": [2], "caption": "R3 stops writing fullname; then the column can be dropped." }
  ]
}
```

Each release can roll back to the one before it.

???
Release one writes both columns but keeps reading the old one, so rolling back to the original code is safe. After the backfill, release two switches reads to the new column with a fallback, while still writing both. Release three stops writing the old column, and only ships once release one is no longer a rollback target.

---

<!-- layout: code -->
# The risky parts, done safely

```sql
SET lock_timeout = '2s';
ALTER TABLE users ADD COLUMN display_name text;

UPDATE users SET display_name = fullname
WHERE id >= :start AND id < :start + 5000
  AND display_name IS NULL;

ALTER TABLE users ADD CONSTRAINT display_name_not_null
  CHECK (display_name IS NOT NULL) NOT VALID;
ALTER TABLE users VALIDATE CONSTRAINT display_name_not_null;
```

???
The lock timeout stops a waiting ALTER from freezing the table behind it. The backfill walks the primary key in small batches and is idempotent thanks to the IS NULL condition. The NOT VALID constraint plus a separate VALIDATE avoids a full table scan under an exclusive lock. Indexes get built with CREATE INDEX CONCURRENTLY.

---

<!-- layout: quiz -->
# Why compare the canary to a fresh baseline?
- The baseline has more traffic, so results are faster
- Fresh and warm processes differ even with identical code (correct)
- The old fleet's metrics are not stored
- Baselines avoid the need for rollback

???
Canary instances start cold: empty caches, unwarmed runtimes, new connection pools. Comparing them to a fleet that has been warm for days mixes "new process" with "new code". A baseline of old code started at the same time removes that bias.

---

<!-- layout: quiz -->
# When is it safe to stop writing the old column?
- Right after the backfill job starts
- In the same release that adds the new column
- Once the read-new release runs everywhere and older versions are not rollback targets (correct)
- Only after the old column is dropped

???
The release that stops writing the old column must only ship once no running version, and no version you might roll back to, still reads it. Otherwise a rollback would read stale or missing values. That is why each step waits for the previous one to be stable everywhere.

---

<!-- layout: recap -->
# Recap
- Build once, publish by digest, promote the same artifact
- Canary against a same-age baseline, roll back automatically
- Prefer rollback, and design changes to keep it possible
- Flags separate deploy from release; give each an expiry
- Expand, dual-write, backfill, read new, stop old, drop

???
Releases are part of the system design. Promote one artifact, expose it gradually, judge it fairly, and keep rollback possible at every step. Flags and expand-and-contract migrations are the tools that make that true for features and data.
