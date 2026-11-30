---
title: "Design a CI pipeline for a monorepo"
slug: "03-ci-pipeline-for-a-monorepo"
number: 3
level: "intermediate"
summary: "Test and build only what changed, keep pull request feedback under ten minutes, keep the main branch green with a merge queue and stop flaky tests from blocking everyone."
afterLesson: "22-continuous-integration"
estimatedMinutes: 45
status: "review"
sources:
  - title: "GitHub Actions documentation: Workflow syntax"
    url: "https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax"
  - title: "GitHub Actions documentation: Events that trigger workflows"
    url: "https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows"
  - title: "GitHub Docs: Managing a merge queue"
    url: "https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue"
  - title: "GitHub Actions documentation: Caching dependencies"
    url: "https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching"
  - title: "GitHub Actions documentation: Security hardening"
    url: "https://docs.github.com/en/actions/reference/security/secure-use"
  - title: "Google Testing Blog: Flaky Tests at Google and How We Mitigate Them"
    url: "https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html"
---

## The problem

A company of 45 engineers keeps all its code in one Git repository. There is a Go API, a TypeScript web front end, a Python background worker, two shared libraries and a folder of schema files that all three services use. Every pull request runs every test for every part of the repository.

The results are familiar to anyone who has worked in a growing repository:

- A one-line change to a CSS file waits 38 minutes for Go and Python tests it cannot affect.
- About one run in four fails for no reason. People press "re-run" until it passes, and they stop trusting red builds.
- Two pull requests that each pass on their own break `main` when merged together, and everyone who pulls `main` that afternoon inherits the breakage.
- The CI bill has tripled in a year.

The goal is a pipeline that gives most pull requests an answer in under ten minutes, tests everything a change could affect and nothing it cannot, keeps `main` always green, and stops one flaky test from blocking 45 people. This builds on [Git workflows for teams](../../lessons/21-git-workflows-for-teams/index.md) and [Continuous integration](../../lessons/22-continuous-integration/index.md). The examples use GitHub Actions because it is widely used; the ideas apply to any CI system with jobs, caches and required checks.

## Requirements

### Functional requirements

- On every pull request, lint, test and build every package affected by the change, and only those.
- Treat shared code correctly: a change to a library tests every package that depends on it.
- Treat pipeline changes as global: a change to the CI configuration runs everything.
- Run a full build on `main` after every merge.
- Expose one required status check, so that branch protection works no matter which packages ran.
- Detect, track and quarantine flaky tests.

### Out of scope

- Deployment. Delivery is the subject of the [zero-downtime deploys case study](../04-zero-downtime-deploys/index.md). Here the output is a tested, versioned artifact.
- Choosing a build system. We use a small planner script so the mechanism is visible; dedicated monorepo build tools are an alternative discussed later.

### Non-functional requirements

| Requirement | Target |
|---|---|
| PR feedback time | p50 under 6 minutes, p90 under 10 minutes |
| `main` health | Red for less than 1% of the time |
| Spurious failure rate | Under 2% of runs fail for reasons unrelated to the change |
| Cost | Under half of today's runner minutes |
| Security | Pull requests from forks get no secrets and a read-only token |

The feedback target is a percentile, not an average, on purpose. Engineers remember the slow runs.

## Estimates

All numbers are illustrative assumptions. Measure your own pipeline before designing.

**Load.** 45 engineers push about 3 times a day each to open pull requests: 135 PR runs a day. Add 40 merges a day, each producing a merge-queue run and a `main` run: 80 more. That is about 215 pipeline runs a day, mostly in an 8-hour window, so roughly 27 runs an hour at peak.

**Current job durations (runner minutes, one runner each).**

| Job | Minutes |
|---|---|
| `services/api` lint and test | 12 |
| `services/web` lint, test and build | 14 |
| `services/worker` lint and test | 9 |
| `libs/auth` and `libs/ui` | 4 |
| End-to-end suite | 15 |
| Total | 54 runner minutes per run |

Today everything runs on every change: 215 × 54 = 11,610 runner minutes a day.

**After affected-only testing.** Assume from the repository's history that 60% of pull requests touch one service only, 30% touch a library or two services, and 10% touch shared schemas or CI config and run everything. A weighted average of 0.6 × 14 + 0.3 × 30 + 0.1 × 54 = 8.4 + 9 + 5.4 ≈ 23 runner minutes per run. 215 × 23 ≈ 4,950 runner minutes a day, a 57% cut.

**Cost (hypothetical prices).** At $0.008 per Linux runner minute, 11,610 minutes is about $93 a day, roughly $2,000 a month over 22 working days. After the change, about $40 a day, roughly $870 a month.

**Flaky tests compound.** Suppose 30 of the 4,000 tests each fail spuriously 1% of the time, independently. The chance that a full run sees no flaky failure is 0.99^30 ≈ 0.74. So 26% of full runs fail for no reason, which matches the "one in four" the team complains about. Running fewer tests per pull request helps, but the real fix is to stop flaky tests from blocking.

**Storage.** Dependency caches: Go modules about 400 MB, `node_modules` source about 600 MB, pip about 200 MB. The hosted cache has a per-repository size limit (10 GB by default on GitHub Actions at the time of writing) and evicts least-recently-used entries, so keys must not multiply per branch. Test reports and build artifacts: about 50 MB per run × 215 runs = about 11 GB a day, which is why artifacts get a 7-day retention instead of the default.

## API

A pipeline has an interface just like a service. If every package honours the same contract, the pipeline does not need to know what language a package is written in.

### The package contract

Every package directory contains a `Makefile` with three targets:

| Target | Must do | Must not do |
|---|---|---|
| `make lint` | Static checks; exit non-zero on findings | Change files |
| `make test` | Unit tests; write JUnit XML to `out/junit.xml` | Need network access except to the dependency cache |
| `make build` | Produce artifacts in `out/` | Read secrets |

Every package is listed in a manifest with its language and its dependencies inside the repository. The end-to-end suite is a package too, and it depends on every service, so any service change runs it:

```json
{
  "proto":           {"lang": "none",   "deps": []},
  "libs/auth":       {"lang": "go",     "deps": []},
  "libs/ui":         {"lang": "node",   "deps": []},
  "services/api":    {"lang": "go",     "deps": ["libs/auth", "proto"]},
  "services/web":    {"lang": "node",   "deps": ["libs/ui", "proto"]},
  "services/worker": {"lang": "python", "deps": ["proto"]},
  "e2e":             {"lang": "node",   "deps": ["services/api", "services/web", "services/worker"]}
}
```

A check in CI compares this manifest with the real imports, so a missing dependency edge fails the build instead of silently skipping tests.

### The status check contract

Branch protection requires exactly one check, `ci-ok`. Pull requests that skip packages still report it. This matters: if you require `test (services/api)` directly and a pull request does not touch the API, that check never reports and the pull request waits forever.

### Events

| Event | What runs |
|---|---|
| `pull_request` | Affected packages only |
| `merge_group` | Affected packages, tested against the latest `main` plus queued changes |
| `push` to `main` | Everything; also refreshes the caches that pull requests read |

## Data model

| Data | Where | Key or name | Retention |
|---|---|---|---|
| Package manifest | `ci/packages.json` in the repo | n/a | In Git |
| Quarantine list | `ci/quarantine.txt` in the repo, one test ID per line with an owner | n/a | In Git; every entry has an expiry date |
| Dependency caches | CI cache service | `<os>-<lang>-<package>-<hash of lockfile>` | Evicted after about a week unused or when the size limit is hit |
| Test reports | Artifacts | `junit-<package>-<run id>` | 7 days |
| Build outputs | Artifacts, then the registry for images | Image tag = Git commit SHA | Artifacts 7 days; images by registry policy |
| Flake records | A small table in a database or spreadsheet fed by a nightly job | `test_id` | 90 days |
| Job logs | CI system | Run ID | CI default |

The flake table is the piece most teams skip, and the one that makes flakiness fixable:

| Column | Example |
|---|---|
| `test_id` | `services/api::TestOrderRefund` |
| `runs_7d` | 412 |
| `flaky_fails_7d` | 9 (failed, then passed on retry with the same code) |
| `flake_rate` | 2.2% |
| `owner` | `team-payments` |
| `quarantined_until` | `2026-12-14` |

A cache key built from the lockfile hash is the key design choice. When `go.sum` changes, the key changes and a new cache is built; until then, every run on every branch hits the same entry. Keying on the branch name instead would multiply entries and hit the size limit within days.

## High-level design

```mermaid
flowchart LR
    PR[Pull request] --> PLAN[plan job]
    PLAN -->|"matrix of affected packages"| T1["test: libs/auth"]
    PLAN --> T2["test: services/api"]
    PLAN --> E2E["e2e shards 1 to 4"]
    T1 --> OK[ci-ok]
    T2 --> OK
    E2E --> OK
    OK --> MQ[Merge queue]
    MQ --> MAIN[main]
    MAIN --> FULL[Full build and caches]
```

The pipeline has three stages. A small `plan` job works out which packages a change affects. A matrix of test jobs runs those packages in parallel, one runner each, with warm dependency caches. A final `ci-ok` job summarises the results into the single required check. Merging goes through a merge queue, which tests each change on top of the latest `main` before it lands.

The repository's dependency graph is what makes "affected" computable:

```mermaid
flowchart TD
    PROTO[proto] --> API[services/api]
    PROTO --> WEB[services/web]
    PROTO --> WRK[services/worker]
    AUTH[libs/auth] --> API
    UI[libs/ui] --> WEB
```

Read the arrows as "is used by". A change flows downhill: touch `libs/auth` and only the API needs testing; touch `proto` and all three services do.

```anim
{
  "type": "graph",
  "title": "Which packages a change affects",
  "nodes": [
    { "id": "proto", "label": "proto", "col": 0, "row": 0 },
    { "id": "auth", "label": "libs/auth", "col": 0, "row": 2 },
    { "id": "ui", "label": "libs/ui", "col": 0, "row": 4 },
    { "id": "api", "label": "services/api", "col": 3, "row": 1 },
    { "id": "web", "label": "services/web", "col": 3, "row": 3 },
    { "id": "wrk", "label": "services/worker", "col": 3, "row": 0 }
  ],
  "edges": [
    { "from": "proto", "to": "api" },
    { "from": "proto", "to": "web" },
    { "from": "proto", "to": "wrk" },
    { "from": "auth", "to": "api" },
    { "from": "ui", "to": "web" }
  ],
  "frames": [
    { "active": [], "caption": "Six packages and the edges between them." },
    { "active": ["auth"], "status": { "auth": "changed" }, "caption": "A pull request edits libs/auth." },
    { "active": ["auth", "api"], "edges": [["auth", "api"]], "status": { "auth": "changed", "api": "affected" }, "muted": ["proto", "ui", "web", "wrk"], "caption": "Only services/api depends on it, plus the e2e suite that covers every service." },
    { "active": ["proto"], "status": { "proto": "changed" }, "caption": "A different pull request edits a shared schema." },
    { "active": ["proto", "api", "web", "wrk"], "edges": [["proto", "api"], ["proto", "web"], ["proto", "wrk"]], "status": { "proto": "changed" }, "muted": ["auth", "ui"], "caption": "All three services are affected, but the two libraries are not." }
  ]
}
```

Notice that affected sets are computed by following edges, not by guessing from folder names. The second pull request still skips both libraries.

## Deep dives

### Computing what changed

The planner reads the list of changed files, maps each to a package, then repeatedly adds every package that depends on an affected one until nothing new is added. Changes to CI files or the root `Makefile` select everything, because they can change how any package is built.

```python
# ci/plan.py: read changed paths on stdin, print the packages to test as a matrix
import json
import os
import sys

GLOBAL = (".github/", "ci/", "Makefile")   # changes here rebuild everything

with open("ci/packages.json") as f:
    pkgs = json.load(f)

changed = [line.strip() for line in sys.stdin if line.strip()]

if os.environ.get("ALL") == "1" or any(p.startswith(GLOBAL) for p in changed):
    affected = set(pkgs)
else:
    affected = {name for name in pkgs for p in changed if p.startswith(name + "/")}
    grew = True
    while grew:  # add every package that depends on an affected one
        new = {n for n, meta in pkgs.items() if affected & set(meta["deps"])}
        grew = not new <= affected
        affected |= new

matrix = [{"path": n, "lang": pkgs[n]["lang"]}
          for n in sorted(affected) if pkgs[n]["lang"] != "none"]
print("matrix=" + json.dumps(matrix))
```

Running it with `printf 'libs/auth/token.go\n' | python3 ci/plan.py` prints `matrix=[{"path": "e2e", "lang": "node"}, {"path": "libs/auth", "lang": "go"}, {"path": "services/api", "lang": "go"}]`. A change only to `docs/` prints an empty matrix.

The subtle part is choosing what to diff against. For a `pull_request` event, GitHub Actions checks out a merge commit of the pull request into the base branch, so `HEAD^1` is the base branch tip and `git diff HEAD^1 HEAD` is exactly the pull request's change. For a `merge_group` event, the payload carries the base commit. For pushes to `main` we skip the diff and run everything, which also keeps the caches warm.

Here is the workflow:

```yaml
# .github/workflows/ci.yml
name: ci

on:
  pull_request:
  merge_group:
  push:
    branches: [main]

permissions:
  contents: read

concurrency:
  group: ci-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  plan:
    runs-on: ubuntu-latest
    outputs:
      matrix: ${{ steps.plan.outputs.matrix }}
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
          filter: blob:none
      - id: plan
        env:
          EVENT: ${{ github.event_name }}
          MQ_BASE: ${{ github.event.merge_group.base_sha }}
        run: |
          case "$EVENT" in
            pull_request) base=$(git rev-parse HEAD^1) ;;
            merge_group)  base="$MQ_BASE" ;;
            *)            export ALL=1; base=HEAD ;;
          esac
          git diff --name-only "$base" HEAD | python3 ci/plan.py >> "$GITHUB_OUTPUT"

  test:
    needs: plan
    if: needs.plan.outputs.matrix != '[]'
    runs-on: ubuntu-latest
    timeout-minutes: 20
    strategy:
      fail-fast: false
      matrix:
        pkg: ${{ fromJSON(needs.plan.outputs.matrix) }}
    steps:
      - uses: actions/checkout@v7
      - if: matrix.pkg.lang == 'go'
        uses: actions/setup-go@v7
        with:
          go-version-file: ${{ matrix.pkg.path }}/go.mod
          cache-dependency-path: ${{ matrix.pkg.path }}/go.sum
      - if: matrix.pkg.lang == 'node'
        uses: actions/setup-node@v7
        with:
          node-version-file: .nvmrc
          cache: npm
          cache-dependency-path: ${{ matrix.pkg.path }}/package-lock.json
      - if: matrix.pkg.lang == 'python'
        uses: actions/setup-python@v7
        with:
          python-version-file: ${{ matrix.pkg.path }}/.python-version
          cache: pip
      - run: make -C "${{ matrix.pkg.path }}" lint test build
      - if: always()
        uses: actions/upload-artifact@v7
        with:
          name: junit-${{ strategy.job-index }}
          path: ${{ matrix.pkg.path }}/out/junit.xml
          retention-days: 7

  ci-ok:
    if: always()
    needs: [plan, test]
    runs-on: ubuntu-latest
    steps:
      - if: contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled')
        run: exit 1
      - run: echo "All required jobs passed or were skipped."
```

Things to point out in a review:

- `fail-fast: false` lets every package finish, so one failing package does not hide failures in others.
- `concurrency` cancels a pull request's older run when a new commit is pushed, which saves minutes, but never cancels runs on `main` or in the merge queue.
- `ci-ok` runs even when `test` is skipped. A skipped job's result is `skipped`, which is neither `failure` nor `cancelled`, so a docs-only pull request passes.
- The top-level `permissions` block gives the token read-only access. Jobs that need more ask for it explicitly.
- The action versions shown are the major versions current when this was written. In practice, pin each action to a full commit SHA and let a dependency bot propose updates.

### Keeping it under ten minutes

Affected-only testing fixes the average. The p90 is set by the slowest single job that still runs, and here that is the end-to-end suite at 15 minutes.

```anim
{
  "type": "bars",
  "title": "Wall-clock time for a pull request that touches services/web",
  "unit": "min",
  "frames": [
    { "bars": [{ "label": "Before", "value": 38 }], "caption": "Today everything runs, with limited parallelism: 38 minutes." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }], "caption": "Only the web job and e2e run, in parallel. The 15-minute e2e job now dominates." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }, { "label": "+ e2e shards", "value": 9 }], "highlight": ["+ e2e shards"], "caption": "Splitting e2e into 4 shards by timing brings it to about 5 minutes plus setup." },
    { "bars": [{ "label": "Before", "value": 38 }, { "label": "Affected only", "value": 17 }, { "label": "+ e2e shards", "value": 9 }, { "label": "+ warm caches", "value": 7 }], "highlight": ["+ warm caches"], "caption": "Warm dependency caches cut 2 minutes of installs. Illustrative numbers." }
  ]
}
```

Notice that each step attacks the current longest job, not the average. Optimising a job that is not on the critical path does not change wall-clock time.

The techniques, in the order to apply them:

1. **Parallel jobs per package.** Wall-clock time becomes the longest job, not the sum.
2. **Shard long suites by measured duration.** Split end-to-end tests into four shards balanced by last week's timings from the JUnit reports, not by file count. Fifteen minutes becomes about four per shard, plus a minute of setup each.
3. **Warm caches keyed on lockfiles.** `main` builds write the caches; pull requests read them. A cache miss costs minutes; a hit costs seconds.
4. **Fail early.** Lint and type checks take under a minute; run them before slow tests in the same job so a typo fails in 60 seconds, not 10 minutes.
5. **Right-size runners.** A test job that is CPU-bound may finish in half the time on a runner with twice the cores, for about twice the per-minute price. That is the same cost and a faster answer.

Set `timeout-minutes` on every job. A hung test should fail at 20 minutes, not consume the platform's default limit, which can be hours.

### Keeping main green with a merge queue

Two pull requests can each pass against yesterday's `main` and still break it together: one renames a function, the other adds a new call to the old name. Requiring branches to be up to date before merge fixes this but forces every author to rebase and re-run after every merge, which at 40 merges a day is a queue of frustrated people.

A merge queue automates that. When a pull request is approved and green, the author adds it to the queue. The queue creates a temporary branch containing `main` plus the queued changes ahead of it, and triggers the `merge_group` event on it. If `ci-ok` passes, the change lands. If it fails, the change is removed and the ones behind it are re-tested without it.

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant GH as Repository
    participant CI as CI runners
    participant MQ as Merge queue
    Dev->>GH: Push commit to PR branch
    GH->>CI: pull_request event
    CI->>CI: plan, then affected tests in parallel
    CI-->>GH: ci-ok passed
    Dev->>MQ: Add approved PR to queue
    MQ->>CI: merge_group event on main plus PR
    CI-->>MQ: ci-ok passed
    MQ->>GH: Fast-forward main
    GH->>CI: push to main, full build, refresh caches
```

Notice that a change is tested twice: once on its own for fast feedback, and once on top of the real `main` before it lands. The second run is what keeps `main` green. The workflow must list `merge_group` as a trigger, or the queue waits forever for a check that never starts.

### Flaky tests: detect, quarantine, fix

A flaky test is one that passes and fails on the same code. Retrying a whole job until it is green hides the problem and doubles cost. The policy is:

```mermaid
stateDiagram-v2
    [*] --> Healthy
    Healthy --> Suspect: fails, then passes on one retry
    Suspect --> Healthy: no flakes in 7 days
    Suspect --> Quarantined: flake rate over 1 percent
    Quarantined --> Healthy: owner fixes it
    Quarantined --> Deleted: not fixed in 14 days
```

1. **Retry failed tests once, inside the test runner, and record it.** Most test frameworks have a rerun option or plugin. A test that fails and then passes on the same commit is recorded as a flaky failure, not a pass. The JUnit report carries this.
2. **Feed the reports into the flake table** with a nightly job. Compute each test's flake rate over 7 days.
3. **Quarantine above a threshold.** A test with a flake rate over 1% goes into `ci/quarantine.txt` through an automatic pull request that names the owning team and an expiry date 14 days out. Quarantined tests still run, in a separate non-blocking job, so you keep collecting data.
4. **Fix or delete.** At expiry, the owner has fixed it, or the test is deleted. A quarantine with no end date is just a slower way of deleting tests while pretending not to.

Common causes worth naming in an interview: shared state between tests, dependence on wall-clock time or test order, real network calls, fixed sleeps instead of waiting for a condition, and port collisions when tests run in parallel. The Google Testing Blog post in Further reading describes the same pattern at a much larger scale.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Manifest misses a dependency edge | A change skips tests it should run; a break reaches `main` | Check the manifest against real imports in CI; full build on every `main` push catches it within minutes |
| Required check on a skipped job | PRs wait forever | Require only `ci-ok`, which always reports |
| Workflow lacks `merge_group` | Queue stalls | Add the trigger; test the queue on a dummy PR |
| Cache key includes branch name | Cache fills, evicts useful entries, hit rate collapses | Key on lockfile hash; write caches only from `main` |
| Runner queue at peak | Jobs wait for runners; feedback time jumps | Concurrency cancel for superseded PR runs; autoscaling self-hosted runners at 10× |
| Secrets in fork PRs | Leaked credentials | Tests need no secrets; never run untrusted PR code in a `pull_request_target` workflow with secrets |
| Secrets printed in logs | Credentials exposed to anyone who can read logs | Masking in the CI system plus never echoing secrets; prefer short-lived OIDC credentials for cloud access |
| Hung test | Runner held for hours | `timeout-minutes` on every job |
| Quarantine that never ends | Coverage silently shrinks | Expiry dates and an owner on every entry |

The quietest failure is the first one. Affected-only testing trades certainty for speed, and the manifest is where that trade can go wrong. The full build on `main` is the safety net: it turns "a skipped test let a bug through" from a mystery into a red build with a clear first bad commit.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Path-based planner script (this design) | Simple, visible, any language | Package-level precision only; manifest to maintain | A handful to a few dozen packages |
| Monorepo build tool with a file-level graph and remote cache (for example Bazel, Pants, Nx or Turborepo) | Precise affected sets; results reused across machines; very fast at scale | Steep learning curve; build files to maintain; migration effort | Hundreds of packages or very slow builds |
| Run everything always | Zero chance of skipping a needed test | Slow and expensive; scales badly | Small repositories with fast suites |
| Polyrepo instead of monorepo | Each repo has its own small pipeline | Cross-repo changes need coordinated releases; shared code versioning | Teams that rarely change shared code together |
| Merge queue | `main` always green without manual rebasing | Each change runs CI twice; slightly slower to land | More than about 10 merges a day |
| Required "up to date" branches | No new tooling | Rebase storms at high merge rates | Low merge rates |

The biggest decision is between a planner script and a real build tool. The script is a week of work and easy to understand. A build tool is a quarter-long migration that pays back when the repository and team are large. Start with the script and switch when the manifest becomes a source of bugs.

## Evolution

**At 10× (450 engineers, about 2,000 runs a day).** Package-level affected sets are now too coarse: one change to a widely used library tests half the repository. Move to a build tool with a file-level dependency graph and a shared remote cache, so a test that already passed on identical inputs on another machine is not re-run. Hosted runner queues and cost push toward autoscaling self-hosted runners on spot capacity. The merge queue batches several pull requests per run to keep throughput up, and bisects automatically when a batch fails. A small platform team owns CI as a product with its own feedback-time objective.

**At 100×.** Builds and tests run on a distributed execution service rather than one job per runner. Test selection becomes predictive: history tells you which tests are likely to fail for a given change, and the rest run after merge. Flake management is fully automated. At this size, CI is a large internal system with its own on-call rotation.

Throughout, the contracts stay the same: one required check, a package contract that hides languages, cache keys from lockfiles and a policy that flaky tests do not block.

## Interview walkthrough

The DevOps or SRE prompt is usually "Our monorepo CI takes 40 minutes and is flaky. Redesign it." The interviewer wants to see you measure first, then attack the critical path, and handle correctness (never skip a needed test) as carefully as speed.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Repo layout and languages; team size; merges per day; current p50 and p90; flake rate; cost concerns; fork PRs? |
| 5–10 | Estimate | Runs per day; runner minutes before and after; the flaky-test probability calculation |
| 10–15 | Contracts | Package `Makefile` targets; manifest with deps; one required `ci-ok` check; events |
| 15–20 | Data | Cache keys from lockfiles; artifacts with short retention; flake table |
| 20–27 | High level | Plan job, matrix of affected packages, `ci-ok`, merge queue, full build on `main` |
| 27–40 | Deep dives | Pick two: affected-set computation and diff base; critical path and sharding; merge queue; flake quarantine |
| 40–45 | Wrap-up | Biggest risk is a wrong manifest, caught by full `main` builds; what changes at 10× |

Likely follow-ups:

- **"How do you make sure skipping tests never lets a bug through?"** You cannot guarantee it with package-level selection. You bound the damage: manifest checked against real imports, global files trigger everything, every merge to `main` runs the full suite, and the merge queue tests against the real `main`.
- **"Why not just retry failing jobs automatically?"** It hides real race conditions, doubles cost on every genuine failure, and gives you no data. Retry individual tests once, record it as a flake, and quarantine with an owner.
- **"How do you keep secrets safe in CI?"** Tests need no secrets. Deploy jobs run only on `main` with environment protection. Use short-lived credentials from OIDC federation instead of stored cloud keys, and never run pull request code from forks in a context with secrets.

## Further reading

- [GitHub Actions workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax): matrices, `needs`, `if`, `concurrency` and `permissions`.
- [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows): `pull_request`, `merge_group` and what each one checks out.
- [Managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue): how the queue builds temporary branches and what checks it needs.
- [Caching dependencies](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching): cache keys, restore keys, scope and eviction.
- [Security hardening for GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use): token permissions, untrusted input and pinning actions.
- [Flaky Tests at Google and How We Mitigate Them](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html): a first-party account of flake rates and mitigation at scale.
