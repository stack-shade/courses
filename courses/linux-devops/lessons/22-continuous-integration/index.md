---
title: "Continuous integration"
slug: "22-continuous-integration"
number: 22
module: "automation"
summary: "Pipelines, jobs, caching, test stages, artifacts and keeping builds fast and secrets safe, with GitHub Actions as the worked example."
objectives:
  - "Build a CI pipeline that lints, tests and builds every change"
  - "Speed builds up with caching, parallel jobs and test splitting"
  - "Keep secrets out of logs and limit what a pipeline can do"
prerequisites: ["21-git-workflows-for-teams", "17-writing-dockerfiles"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "GitHub Actions documentation"
    url: "https://docs.github.com/en/actions"
  - title: "GitHub Docs: Workflow syntax for GitHub Actions"
    url: "https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax"
  - title: "GitHub Docs: Security hardening for GitHub Actions"
    url: "https://docs.github.com/en/actions/reference/security/secure-use"
  - title: "GitHub Docs: Caching dependencies to speed up workflows"
    url: "https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching"
  - title: "Continuous Integration (Martin Fowler)"
    url: "https://martinfowler.com/articles/continuousIntegration.html"
---

## Why this matters

A team of eight merges about 15 pull requests a day. Their test suite runs on one developer's laptop when that developer remembers. One Tuesday a change breaks the login page. Nobody notices for two days, because nobody ran the full suite. By Thursday, 30 more changes sit on top of the bug, and finding the bad commit takes half a day with `git bisect`.

Then they add a CI server, but the pipeline takes 32 minutes. Developers stop waiting for it. They merge on yellow, or they batch three changes into one pull request to save time. Both habits bring back the original problem.

**Continuous integration** (CI) means every change is merged into the shared branch often, and every change is built and tested automatically before and after it merges. The automation only works if it is fast enough that people wait for it and reliable enough that people trust it. This lesson builds such a pipeline, with GitHub Actions as the worked example. The ideas carry over to GitLab CI, Jenkins, CircleCI, Buildkite and others; only the file format changes.

## Mental model

Picture a factory line with inspection stations. A part (your commit) enters at one end. Each station checks one thing and either passes the part along or rejects it with a note. Cheap, fast checks come first, so most bad parts are rejected within a minute. Slow, expensive checks come last and only see parts that passed everything before them. At the end, the finished part is boxed and labelled (the build artifact) so later stages ship exactly that box.

```mermaid
flowchart LR
    E["event: push or pull request"] --> P["pipeline"]
    P --> J1["job: lint"]
    P --> J2["job: test"]
    P --> J3["job: build"]
    J3 --> J4["job: integration test"]
    J4 --> A["artifact: image tagged with commit SHA"]
```

Notice the vocabulary. An **event** starts a **pipeline** (GitHub calls it a workflow run). A pipeline has **jobs**. Each job runs on a **runner**, a fresh machine or container, and contains **steps** that run in order. Jobs run in parallel unless one declares that it **needs** another.

| Concept | GitHub Actions | GitLab CI | Jenkins (declarative) |
|---|---|---|---|
| Pipeline definition | `.github/workflows/*.yml` | `.gitlab-ci.yml` | `Jenkinsfile` |
| Unit of parallel work | job | job | stage or parallel branch |
| Ordered commands | steps | script lines | steps |
| Dependency between jobs | `needs:` | `needs:` or stages | stage order |
| Machine that runs it | runner | runner | agent |
| Reusable building block | action | include or component | shared library |
| Stored output | artifact | artifact | archived artifact |

The rest of the lesson uses GitHub's words, but every idea maps across this table.

## Anatomy of a workflow

A GitHub Actions workflow is a YAML file in `.github/workflows/`. Here is a complete pipeline for a Python web app that also builds a container image:

```yaml
name: ci

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
          cache: pip
      - run: pip install -r requirements-dev.txt
      - run: ruff check .

  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - run: pip install -r requirements-dev.txt
      - run: pytest -q

  build:
    needs: [lint, test]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: docker build -t app:${{ github.sha }} .
      - run: docker save app:${{ github.sha }} -o app.tar
      - uses: actions/upload-artifact@v7
        with:
          name: app-image
          path: app.tar
          retention-days: 7
```

Reading it top to bottom:

- **`on`** lists the events. This pipeline runs on every pull request and on every push to main, so a change is tested before it merges and again after.
- **`permissions`** sets what the automatic `GITHUB_TOKEN` may do. `contents: read` lets the job check out code and nothing else. Grant more only to the job that needs it.
- **`concurrency`** groups runs by branch. If you push again while a run is in progress, the old run is cancelled, because its result no longer matters.
- **`jobs`** defines `lint`, `test` and `build`. `lint` and `test` have no `needs`, so they start at the same time. `build` waits for both.
- **`strategy.matrix`** runs `test` once per Python version, as two parallel jobs.
- **`uses`** runs a published action at a version. `actions/checkout@v7` fetches the repository; `actions/setup-python@v7` installs Python and, with `cache: pip`, restores and saves the pip download cache keyed on your requirements files.
- **`run`** runs a shell command. A non-zero exit code fails the step, which fails the job.
- **`actions/upload-artifact@v7`** stores the built image tarball with the run so later jobs or a deploy workflow can download the exact bytes that were tested.

> [!NOTE]
> Action versions move. `@v7` is a major-version tag that the action's owner updates. Check each action's repository for its current major version, and see the security section below for pinning third-party actions to a full commit SHA.

## Stages and fast feedback

A pipeline is only useful if developers act on its result. That means two things: the most likely failures should show up first, and the whole run should finish while the developer still has the change in mind. A common target is under 10 minutes for the checks on a pull request.

Order the work by cost and by how often it fails:

1. **Static checks** (formatting, lint, type checks): seconds to a couple of minutes. They catch many trivial mistakes.
2. **Unit tests**: fast, isolated, no network. Usually the bulk of the tests.
3. **Build**: compile, bundle or build the container image.
4. **Integration tests**: start the built app with a real database in a container and test through its API.
5. **Slower checks**: end-to-end browser tests, security scans, performance tests. Some teams run these after merge or on a schedule rather than on every pull request.

```anim
{
  "type": "graph",
  "title": "Pipeline stages for one pull request",
  "nodes": [
    { "id": "ev", "label": "Pull request", "col": 0, "row": 2 },
    { "id": "lint", "label": "Lint", "col": 1, "row": 0 },
    { "id": "t1", "label": "Tests 3.11", "col": 1, "row": 2 },
    { "id": "t2", "label": "Tests 3.12", "col": 1, "row": 4 },
    { "id": "build", "label": "Build image", "col": 2, "row": 2 },
    { "id": "integ", "label": "Integration", "col": 3, "row": 2 },
    { "id": "art", "label": "Artifact", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "ev", "to": "lint" },
    { "from": "ev", "to": "t1" },
    { "from": "ev", "to": "t2" },
    { "from": "lint", "to": "build" },
    { "from": "t1", "to": "build" },
    { "from": "t2", "to": "build" },
    { "from": "build", "to": "integ" },
    { "from": "integ", "to": "art", "label": "upload" }
  ],
  "frames": [
    { "active": ["ev"], "caption": "Opening a pull request triggers the workflow." },
    { "active": ["lint", "t1", "t2"], "edges": [["ev", "lint"], ["ev", "t1"], ["ev", "t2"]], "status": { "lint": "running", "t1": "running", "t2": "running" }, "caption": "Lint and both test matrix jobs start at once on separate runners." },
    { "active": ["lint", "t1", "t2"], "status": { "lint": "passed", "t1": "passed", "t2": "failed" }, "caption": "One matrix job fails, so build never starts and the run is red." },
    { "active": ["lint", "t1", "t2"], "edges": [["ev", "lint"], ["ev", "t1"], ["ev", "t2"]], "status": { "lint": "passed", "t1": "passed", "t2": "passed" }, "caption": "After a fix commit, all three fast jobs pass." },
    { "active": ["build"], "edges": [["lint", "build"], ["t1", "build"], ["t2", "build"]], "status": { "build": "running" }, "caption": "Build starts only when every job it needs has passed." },
    { "active": ["integ"], "edges": [["build", "integ"]], "status": { "integ": "passed" }, "caption": "Integration tests run against the image that was just built." },
    { "active": ["art"], "edges": [["integ", "art"]], "status": { "art": "stored" }, "caption": "The tested image is stored as an artifact, tagged with the commit SHA." }
  ]
}
```

Notice two things. The three fast jobs run side by side, so the run takes as long as the slowest of them, not their sum. And the failure in one matrix job stopped everything downstream, so no runner time was spent building an image from broken code.

### Matrix builds

A **matrix** runs the same job over several combinations, such as two language versions times two operating systems, which is four jobs. Use it for what you actually support. A matrix of three versions on three operating systems is nine jobs per push; that cost is worth it for a library, and usually not for a service that runs on one known image.

By default, if one matrix job fails, GitHub cancels the others still running (`fail-fast` defaults to true). Set `fail-fast: false` under `strategy` when you want to see every combination's result.

### Build once, then promote

Build the deployable artifact once, in CI, and give it a name that cannot be reused: the commit SHA is ideal. Every later stage, from integration tests to production, uses that same artifact. If you rebuild for production, you ship bytes that no test ever saw. Lesson 23 builds on this rule.

## Making pipelines fast

Speed comes from four levers. Measure first: GitHub shows the duration of every job and step, so you can see where time goes before changing anything.

### 1. Cache dependencies

Downloading and installing the same packages on every run is pure waste. A **cache** saves a directory at the end of a job under a key and restores it at the start of the next. The key should change exactly when the contents should change, which usually means a hash of the lockfile:

```yaml
- uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: ${{ runner.os }}-pip-${{ hashFiles('**/requirements*.txt') }}
    restore-keys: |
      ${{ runner.os }}-pip-
```

```mermaid
flowchart TD
    S["job starts"] --> K{"exact key match?"}
    K -->|"yes"| HIT["restore cache, install is near instant"]
    K -->|"no"| P{"restore-keys prefix match?"}
    P -->|"yes"| PART["restore older cache, download the difference"]
    P -->|"no"| MISS["full install"]
    PART --> SAVE["save cache under the new key"]
    MISS --> SAVE
```

Notice that every path ends with a working install. The cache only changes how long it takes.

When the requirements files are unchanged, the key matches exactly and the cache is restored. When they change, `restore-keys` restores the most recent cache with the same prefix, and pip only downloads the difference. The `setup-*` actions for Python, Node.js, Go and Java can do this for you with their `cache` input, as in the workflow above.

Rules for caches:

- Cache things that can be rebuilt. A cache is an optimisation; a missing cache must only make the run slower, never wrong.
- Never cache secrets or build outputs that you will ship. Ship artifacts, which are tied to one run.
- GitHub limits total cache size per repository and evicts old entries; check the current limits in the docs.

### 2. Cache container layers

Container builds have their own cache. Lesson 17 explained layer caching: if the dependency layers have not changed, they are reused. On a fresh CI runner the local cache is empty, so you need to export it somewhere. Docker's Buildx supports cache backends, including one for the GitHub Actions cache (`type=gha`), through the `docker/build-push-action`. Ordering the Dockerfile so that dependency installation comes before copying source code matters even more in CI than on a laptop.

### 3. Run independent jobs in parallel

Jobs without `needs` run at the same time on separate runners. Split work that does not depend on each other: lint, unit tests and the image build often can all start together. The run's wall time becomes the length of the longest chain of `needs`, called the **critical path**.

### 4. Split slow test suites

If one test job takes 12 minutes, split it into shards. Run the same job with a matrix such as `shard: [1, 2, 3, 4]` and have the test runner pick one quarter of the tests per shard. Most test frameworks have a plugin or flag for this. Each shard pays setup cost again (checkout, restore cache, start services), so four shards of a 12-minute suite take about 3 minutes plus setup each, not exactly 3.

```anim
{
  "type": "bars",
  "title": "Pipeline wall time as each fix lands (illustrative)",
  "unit": "minutes",
  "max": 32,
  "frames": [
    { "bars": [{ "label": "Serial", "value": 32 }], "caption": "One serial job: install, lint, test, build, integration, 32 minutes." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }], "caption": "Caching packages cuts install from 6 minutes to 1." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }], "caption": "Reusing image layers cuts the build from 8 minutes to 3." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }, { "label": "Parallel jobs", "value": 13.5 }], "caption": "Parallel jobs make wall time equal the slowest chain: tests, 13.5 minutes." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }, { "label": "Parallel jobs", "value": 13.5 }, { "label": "4 test shards", "value": 7 }], "highlight": ["4 test shards"], "caption": "Four test shards leave build plus integration, 7 minutes, as the critical path." }
  ]
}
```

Notice that the last two steps did not reduce the work done. They spread it across runners. The total runner minutes stay close to the serial figure, which matters if you pay per minute.

## Artifacts, secrets and pipeline security

### Artifacts versus caches

An **artifact** is a file a run produces and keeps: a test report, a coverage file, a built binary or image. It belongs to one run and can be downloaded by later jobs in that run or by people. A cache is shared across runs and may be evicted at any time. Use artifacts for anything you need to trust; use caches only for speed.

For container images, the usual artifact is the image pushed to a registry with the commit SHA as its tag (lesson 20). The tarball in the example above is a simpler stand-in that needs no registry.

### Secrets

A pipeline that deploys needs credentials. GitHub Actions stores them as encrypted **secrets** at the repository, environment or organisation level, and exposes them only through the `secrets` context:

```yaml
- run: ./deploy.sh
  env:
    DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}
```

What the platform does for you, and what it does not:

- GitHub redacts the exact values of registered secrets from logs. It cannot redact a transformed value, such as the secret base64-encoded or split into parts. If your script derives a sensitive value, register it with the `::add-mask::` workflow command before printing anything.
- Workflows triggered by `pull_request` from a fork do not receive your repository secrets, and their `GITHUB_TOKEN` is read-only. This stops an outsider from opening a pull request that prints your secrets. Be very careful with the `pull_request_target` event, which runs with secrets in the context of the base repository; never check out and run the fork's code under it.
- Never echo secrets, never pass them as command-line arguments (other processes can see arguments), and prefer environment variables or files.

### Least privilege

- Set `permissions` at the top of the workflow to the minimum, as in the example, and widen it per job.
- For cloud deploys, prefer **OpenID Connect** (OIDC) over long-lived cloud keys. The job requests a short-lived token (`permissions: id-token: write`), and the cloud provider trusts tokens from your repository and branch. There is no static key to leak or rotate.
- Treat third-party actions as code you run with your secrets. Pin them to a full commit SHA rather than a movable tag, and review updates. Actions from your own organisation or the platform owner are lower risk, but the same reasoning applies.

```mermaid
sequenceDiagram
    participant J as CI job
    participant G as GitHub OIDC provider
    participant C as Cloud IAM
    J->>G: request ID token for this repo and branch
    G-->>J: signed token, expires in minutes
    J->>C: exchange token for cloud credentials
    C-->>J: short-lived credentials if the claims match the trust policy
    J->>C: deploy with short-lived credentials
```

Notice that no long-lived secret appears anywhere. The cloud trusts the identity of the workflow run, checked against claims such as the repository and branch, so a token from a fork or another repository is refused.

### Flaky tests

A **flaky test** passes and fails on the same code. One flaky test in a suite of 2,000 can turn 1 run in 20 red. People learn to click "re-run" and stop reading failures, which defeats CI. Track flaky tests, quarantine them into a separate non-blocking job with an owner and a deadline, and fix the cause: shared state, real time, ordering or network calls.

## Worked example

A team has the 32-minute pipeline from the opening. One serial job does everything. Illustrative timings from the job log:

| Step | Minutes |
|---|---|
| Checkout | 0.5 |
| Install dependencies | 6 |
| Lint | 2 |
| Unit tests | 12 |
| Build image | 8 |
| Integration tests | 3.5 |
| **Total** | **32** |

**Step 1: cache dependencies.** Using the setup action's cache, installs drop from 6 minutes to about 1 when the lockfile is unchanged. Total: 32 − 5 = **27 minutes**.

**Step 2: cache image layers.** Moving the dependency install above `COPY . .` in the Dockerfile and exporting the layer cache cuts the build from 8 to 3 minutes. Total: 27 − 5 = **22 minutes**.

**Step 3: split into parallel jobs.** Every job pays checkout (0.5) again, and the Python jobs also pay the cached install (1):

- `lint`: 0.5 + 1 + 2 = 3.5 minutes.
- `test`: 0.5 + 1 + 12 = 13.5 minutes.
- `build`: 0.5 + 3 = 3.5 minutes.
- `integration` needs `build`: 3.5 minutes, so the chain `build` then `integration` is 7 minutes.

The critical path is the longest chain: max(3.5, 13.5, 7) = **13.5 minutes**.

**Step 4: shard the unit tests 4 ways.** Each shard runs about 12 / 4 = 3 minutes of tests plus 1.5 minutes of setup, so 4.5 minutes. Now the chains are 3.5 (lint), 4.5 (each shard) and 7 (build then integration). Critical path: **7 minutes**.

**Step 5: check the cost.** Runner minutes per run are 3.5 (lint) + 4 × 4.5 (shards) + 3.5 (build) + 3.5 (integration) = 28.5, versus 22 serial with both caches. Wall time fell from 22 to 7 minutes, about 3×, for 30% more compute. For a team waiting on 15 pull requests a day, that is an easy trade.

**Step 6: guard the result.** They set `concurrency` with `cancel-in-progress` so superseded runs stop, make `lint`, all test shards and `integration` required status checks on main, and move a 15-minute browser test suite to a nightly scheduled workflow with alerts on failure.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Single serial job | Simple to read and debug | Slow; wall time is the sum of all steps | Tiny projects, first pipeline |
| Parallel jobs | Wall time is the critical path | Setup repeated per job, more runner minutes | Independent checks take minutes each |
| Test sharding | Splits the slowest job | More setup, uneven shards, harder logs | One test job dominates the critical path |
| Dependency cache | Removes repeated downloads | Stale or poisoned cache if keyed badly | Almost always |
| Wide matrix | Catches version-specific bugs | Multiplies jobs and cost | Libraries supporting many versions |
| Nightly slow suites | Fast pull requests | Bugs found up to a day later | Long end-to-end or performance tests |

Failure modes to plan for:

- **Red main ignored.** If main stays red for hours, every new pull request inherits failures. Revert the breaking change first.
- **Cache poisoning.** A cache saved from an untrusted run is restored into a trusted one. Platforms scope caches by branch to limit this; keep secrets and shipped outputs out of caches.
- **Works in CI only.** Tests depend on something the runner has and laptops do not, or the reverse. Run tests in the same container image locally and in CI.
- **Secret leak through a log.** A debug line prints an environment dump. Masking misses transformed values, so do not print environment variables in CI.

## Common mistakes

- **Running only after merge:** bugs reach main before anyone sees them. Run the pipeline on pull requests and make the key jobs required checks.
- **Rebuilding the artifact for each environment:** production gets bytes no test saw. Build once, tag by commit SHA, and promote that artifact.
- **Caching with a constant key:** the cache never updates and installs drift. Key on a hash of the lockfile.
- **Granting the default token write access everywhere:** a compromised step can push code or create releases. Set `permissions: contents: read` and widen per job.
- **Using long-lived cloud keys in secrets:** they leak and rarely get rotated. Use OIDC federation to get short-lived credentials.
- **Living with flaky tests:** people stop trusting red builds. Quarantine with an owner and fix the root cause.

## In an interview

You may hear "Design the CI for a team of 20" or "Our builds take 40 minutes; what would you do?"

A strong answer starts with measurement, then orders checks from cheap to expensive, uses parallel jobs and caching keyed on lockfiles, shards the slowest suite, and builds a single artifact tagged by commit SHA that later stages promote. It covers security: least-privilege tokens, OIDC instead of static keys, pinned third-party actions, no secrets for fork pull requests. It mentions flaky test handling.

Likely follow-ups:

- **"Parallel jobs use more compute. Is that worth it?"** Usually yes. Developer waiting time costs more than runner minutes, but measure both and cap the matrix to what you support.
- **"How do you stop a malicious pull request from stealing secrets?"** Fork pull requests get no secrets and a read-only token; avoid running fork code under `pull_request_target`; require approval for first-time contributors' workflows.
- **"What is the difference between a cache and an artifact?"** A cache is a best-effort speed-up shared across runs; an artifact is a kept output of one run that later stages can trust.

## Practice

1. A pipeline has jobs A (4 minutes), B (9 minutes) and C (3 minutes). C needs A. B has no dependencies. D (5 minutes) needs both B and C. What is the wall time, and what is the critical path?

> [!TIP]
> **Answer:** Chains: A then C then D = 4 + 3 + 5 = 12 minutes; B then D = 9 + 5 = 14 minutes. Wall time is 14 minutes and the critical path is B then D. Speeding up A or C will not help; split B.

2. Your cache key is `linux-npm-cache`. What goes wrong, and how do you fix it?

> [!TIP]
> **Answer:** The key never changes, so after the first save the cache is always an exact hit and is never updated. New dependencies are downloaded on every run and old ones linger. Use a key that includes a hash of the lockfile, such as `${{ runner.os }}-npm-${{ hashFiles('**/package-lock.json') }}`, with a prefix in `restore-keys`.

3. A step runs `echo "token is $(echo $API_TOKEN | base64)"` for debugging. The token is a registered secret. Is it safe?

> [!TIP]
> **Answer:** No. Log masking matches the exact secret value, not its base64 encoding, so the encoded token appears in the log and anyone with read access can decode it. Remove the line, and rotate the token because it has already been exposed.

## Recap

- CI builds and tests every change automatically, before and after merge, so problems surface within minutes.
- A pipeline is triggered by an event and made of jobs on runners; jobs contain ordered steps and run in parallel unless they declare `needs`.
- Order checks from cheap to expensive, and aim for pull request feedback in under about 10 minutes.
- Cache dependencies and image layers with keys based on lockfile hashes; caches are for speed, artifacts are for trust.
- Parallel jobs and test shards cut wall time to the critical path at the cost of repeated setup.
- Build the artifact once, tag it with the commit SHA, and promote it.
- Give tokens least privilege, use OIDC for cloud access, pin third-party actions and never print secrets.
- The same concepts apply in GitLab CI, Jenkins and other CI systems.

## Further reading

- [GitHub Actions documentation](https://docs.github.com/en/actions): the reference for workflows, runners, contexts and events.
- [Workflow syntax for GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax): every key used in this lesson, including `needs`, `strategy` and `concurrency`.
- [Security hardening for GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use): secrets, token permissions, third-party actions and OIDC.
- [Caching dependencies to speed up workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching): cache keys, restore keys and limits.
- [Continuous Integration (Martin Fowler)](https://martinfowler.com/articles/continuousIntegration.html): the practice behind the tooling, from a long-time advocate.
