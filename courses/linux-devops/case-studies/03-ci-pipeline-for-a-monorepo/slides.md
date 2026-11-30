---
title: "Design a CI pipeline for a monorepo"
subtitle: "Case study 3: test what changed, keep main green"
---

<!-- layout: title -->
# Design a CI pipeline for a monorepo
Under ten minutes, only what changed, and no flaky test blocking 45 people

???
One repository holds a Go API, a TypeScript front end, a Python worker, two libraries and shared schemas. Every pull request runs everything, takes thirty-eight minutes and fails one time in four for no reason. We will redesign the pipeline step by step.

---

<!-- layout: bullets -->
# What hurts today
- A CSS change waits **38 minutes** for unrelated tests
- About **1 run in 4** fails spuriously
- Two green PRs break `main` together
- The CI bill tripled in a year

???
These four symptoms map to four parts of the design: affected-only testing, flake quarantine, a merge queue and caching. Keep them in mind as the requirements behind every later slide.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **215 runs/day**: 135 PR runs plus 80 queue and main runs
- **54 → 23** runner minutes per run with affected-only
- **About $2,000 → $870/month** at hypothetical $0.008/min
- **26%** of full runs hit a flake: 1 − 0.99^30

???
The weighted average comes from sixty percent of pull requests touching one service. The flake number is the striking one: thirty tests that each flake one percent of the time fail a quarter of all full runs. Fewer tests per run helps, but flakes need their own policy.

---

<!-- layout: bullets -->
# Contracts that hide languages
- Every package: `make lint`, `make test`, `make build`
- Tests write JUnit XML to `out/junit.xml`
- `ci/packages.json` lists each package's internal deps
- Branch protection requires one check: **`ci-ok`**

???
If every package honours the same targets, the pipeline does not care about languages. The single required check matters because a check for a skipped package never reports, and the pull request would wait forever.

---

<!-- layout: anim -->
# Which packages a change affects
```anim
{
  "type": "graph",
  "title": "Which packages a change affects",
  "nodes": [
    { "id": "proto", "label": "proto", "col": 0, "row": 0 },
    { "id": "auth", "label": "libs/auth", "col": 0, "row": 2 },
    { "id": "ui", "label": "libs/ui", "col": 0, "row": 4 },
    { "id": "wrk", "label": "services/worker", "col": 3, "row": 0 },
    { "id": "api", "label": "services/api", "col": 3, "row": 2 },
    { "id": "web", "label": "services/web", "col": 3, "row": 4 }
  ],
  "edges": [
    { "from": "proto", "to": "api" },
    { "from": "proto", "to": "web" },
    { "from": "proto", "to": "wrk" },
    { "from": "auth", "to": "api" },
    { "from": "ui", "to": "web" }
  ],
  "frames": [
    { "active": [], "caption": "Six packages; arrows mean is used by." },
    { "active": ["auth", "api"], "edges": [["auth", "api"]], "status": { "auth": "changed", "api": "affected" }, "muted": ["proto", "ui", "web", "wrk"], "caption": "Edit libs/auth: only services/api is affected." },
    { "active": ["proto", "api", "web", "wrk"], "edges": [["proto", "api"], ["proto", "web"], ["proto", "wrk"]], "status": { "proto": "changed" }, "muted": ["auth", "ui"], "caption": "Edit proto: all three services, but neither library." }
  ]
}
```

???
First the graph on its own. Then a change to the auth library: follow the edges and only the API needs testing. Then a change to a shared schema: all three services, but the two libraries still skip. The e2e suite depends on every service, so it runs in both cases.

---

<!-- layout: code -->
# The planner, core loop
```python
affected = {name for name in pkgs for p in changed if p.startswith(name + "/")}
grew = True
while grew:  # add every package that depends on an affected one
    new = {n for n, meta in pkgs.items() if affected & set(meta["deps"])}
    grew = not new <= affected
    affected |= new
```

???
Map each changed file to its package, then keep adding dependents until nothing new appears. Changes to CI files or the root Makefile select everything. For pull requests, diff against HEAD caret one, the base side of the merge commit.

---

<!-- layout: diagram -->
# Pipeline shape
```mermaid
flowchart LR
    PR[PR] --> PLAN[plan]
    PLAN --> T1["test: pkg A"]
    PLAN --> T2["test: pkg B"]
    T1 --> OK[ci-ok]
    T2 --> OK
    OK --> MQ[merge queue]
    MQ --> MAIN[main full build]
```
One required check, whatever ran.

???
The plan job outputs a JSON matrix. Test jobs run in parallel with warm caches. ci-ok always runs and fails only if a needed job failed or was cancelled, so docs-only changes pass.

---

<!-- layout: code -->
# The aggregator job
```yaml
ci-ok:
  if: always()
  needs: [plan, test]
  runs-on: ubuntu-latest
  steps:
    - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')
      run: exit 1
    - run: echo "All required jobs passed or were skipped."
```

???
A skipped job reports skipped, which is neither failure nor cancelled. So this job passes for a docs-only pull request and fails if any package failed. Branch protection points only at this job.

---

<!-- layout: anim -->
# Attack the critical path
```anim
{
  "type": "bars",
  "title": "Wall-clock time for a PR touching services/web",
  "unit": "min",
  "frames": [
    { "bars": [{ "label": "Before", "value": 38 }], "caption": "Everything runs: 38 minutes." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }], "caption": "Only web and e2e run; e2e dominates." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }, { "label": "+ e2e shards", "value": 9 }], "highlight": ["+ e2e shards"], "caption": "Four timing-balanced e2e shards." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }, { "label": "+ e2e shards", "value": 9 }, { "label": "+ warm caches", "value": 7 }], "highlight": ["+ warm caches"], "caption": "Warm caches save two more minutes. Illustrative." }
  ]
}
```

???
Affected-only testing cuts the run to seventeen minutes, and now the end-to-end suite is the longest job. Sharding it four ways by measured duration gives nine. Lockfile-keyed caches written from main give seven. Each step attacks the longest remaining job.

---

<!-- layout: compare -->
# Cache keys
## Good: lockfile hash
- `linux-go-api-<hash of go.sum>`
- Shared by every branch
- Changes only when deps change
## Bad: branch name
- One entry per branch
- Fills the size limit in days
- Evicts the useful entries

???
The hosted cache has a per-repository size limit and evicts least-recently-used entries. Keying on the lockfile keeps one entry per dependency set. Let main write the caches and pull requests read them.

---

<!-- layout: diagram -->
# Merge queue keeps main green
```mermaid
sequenceDiagram
    participant Dev
    participant MQ as Merge queue
    participant CI
    Dev->>MQ: Add approved PR
    MQ->>CI: merge_group on main plus PR
    CI-->>MQ: ci-ok passed
    MQ->>Dev: Merged to main
```
Each change is tested on top of the real main.

???
Two pull requests can each pass alone and break main together. The queue tests each change on main plus everything ahead of it. The workflow must list merge_group as a trigger, or the queue waits forever.

---

<!-- layout: bullets -->
# Flaky test policy
- Retry a failed **test** once, never the whole job
- Pass on retry is recorded as a **flake**
- Over **1%** flake rate: quarantine with owner and expiry
- Quarantined tests still run, non-blocking
- Fixed or deleted within **14 days**

???
Blanket job retries hide real race bugs and double cost. Recording flakes gives you data per test. Quarantine without an expiry date is just slow deletion, so every entry has an owner and a deadline.

---

<!-- layout: bullets -->
# Failure modes to name
- Manifest misses an edge: tests skipped, bug lands
- Required check on a skippable job: PRs hang
- No `merge_group` trigger: queue stalls
- Secrets reachable from fork PR code
- No `timeout-minutes`: hung tests hold runners

???
The first one is the quiet risk of affected-only testing. The safety net is a full build on every merge to main, plus a check that compares the manifest with real imports. Keep tests free of secrets so fork pull requests are safe.

---

<!-- layout: quiz -->
# A docs-only PR waits forever for a required check. Most likely cause?
- The cache key is wrong
- A per-package test job is required but was skipped (correct)
- fail-fast is set to false
- The merge queue is disabled

???
A skipped job never reports a status, so branch protection keeps waiting. Requiring a single aggregator job that runs with if always fixes it. The other options affect speed or merging, not missing checks.

---

<!-- layout: recap -->
# Recap
- Measure p50 and p90 first; attack the critical path
- Plan affected packages from a dependency manifest
- One required `ci-ok` check that always reports
- Lockfile cache keys; main writes, PRs read
- Merge queue tests changes against real `main`
- Flakes: record, quarantine with owner, fix or delete

???
The design trades a little certainty for a lot of speed, and then buys certainty back with full main builds and a merge queue. At ten times the size, a build tool with a file-level graph and remote cache replaces the planner script.
