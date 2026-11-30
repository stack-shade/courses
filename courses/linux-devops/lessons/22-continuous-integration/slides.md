---
title: "Continuous integration"
subtitle: "Module 5: CI/CD and infrastructure as code"
---

<!-- layout: title -->
# Continuous integration
Test every change automatically, fast enough that people wait for it.

???
In this lesson we build a CI pipeline that lints, tests and builds every change. We use GitHub Actions as the worked example, but every idea carries over to GitLab CI, Jenkins and the rest. Then we make it fast and keep its secrets safe.

---

<!-- layout: numbers -->
# Two ways CI fails a team
- **2 days** before anyone noticed a broken login page
- **30** changes stacked on top of the bug
- **32 minutes** per pipeline, so people stopped waiting

???
First the team had no automation, so a bug sat unnoticed for two days under thirty other changes. Then they added CI, but it took thirty-two minutes, so people merged without waiting. CI has to be both automatic and fast.

---

<!-- layout: diagram -->
# The vocabulary
```mermaid
flowchart LR
    E["event"] --> P["pipeline"]
    P --> J1["job: lint"]
    P --> J2["job: test"]
    J1 --> J3["job: build"]
    J2 --> J3
    J3 --> A["artifact"]
```
Jobs run in parallel unless one needs another.

???
An event such as a push starts a pipeline. The pipeline has jobs, each on its own runner, and each job has ordered steps. Jobs start together unless they declare that they need another job, and the final output is an artifact.

---

<!-- layout: compare -->
# Same ideas, different file
## GitHub Actions
- `.github/workflows/ci.yml`
- jobs, steps, `needs:`
- runners and actions
## Other CI systems
- GitLab: `.gitlab-ci.yml`, jobs, runners
- Jenkins: `Jenkinsfile`, stages, agents
- Same model: event, jobs, artifacts

???
Do not learn GitHub Actions as a product. Learn the model. GitLab, Jenkins, CircleCI and Buildkite all have events, parallel jobs, ordered steps, dependencies, caches and artifacts with slightly different names.

---

<!-- layout: code -->
# A workflow, trimmed
```yaml
on: { push: { branches: [main] }, pull_request: {} }
permissions: { contents: read }
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: pytest -q
```

???
This runs on every pull request and every push to main. The token can only read the repository. Checkout fetches the code, setup-python installs Python and restores the pip cache, and the run steps install and test. Any non-zero exit fails the job.

---

<!-- layout: bullets -->
# Order checks by cost
- **Lint and types:** seconds, catch trivial mistakes first
- **Unit tests:** the bulk of the suite, no network
- **Build:** the image, tagged with the commit SHA
- **Integration:** the built app against a real database
- **Slow suites:** nightly or after merge

???
Put the cheap checks first so most bad changes fail within a minute. Expensive checks only see changes that passed everything before them. A common target is under ten minutes of feedback on a pull request.

---

<!-- layout: anim -->
# Pipeline stages

```anim
{
  "type": "graph",
  "title": "Stages for one pull request",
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
    { "from": "integ", "to": "art" }
  ],
  "frames": [
    { "active": ["ev"], "caption": "A pull request triggers the workflow." },
    { "active": ["lint", "t1", "t2"], "edges": [["ev", "lint"], ["ev", "t1"], ["ev", "t2"]], "status": { "lint": "running", "t1": "running", "t2": "running" }, "caption": "Three fast jobs start in parallel." },
    { "active": ["build"], "edges": [["lint", "build"], ["t1", "build"], ["t2", "build"]], "status": { "build": "running" }, "caption": "Build waits until all three pass." },
    { "active": ["integ"], "edges": [["build", "integ"]], "status": { "integ": "passed" }, "caption": "Integration tests run on the new image." },
    { "active": ["art"], "edges": [["integ", "art"]], "status": { "art": "stored" }, "caption": "The tested image is kept as the artifact." }
  ]
}
```

???
The pull request starts lint and two test matrix jobs at the same moment. Build waits for all three, so a failure in any of them stops the run before wasting time on an image. Integration tests use the image just built, and that exact image is stored as the artifact.

---

<!-- layout: section -->
# Making it fast
Measure, then cache, parallelise and split.

???
Look at the step timings before changing anything. Then use four levers: cache dependencies, cache image layers, run independent jobs in parallel and shard slow tests.

---

<!-- layout: code -->
# Cache keyed on the lockfile
```yaml
- uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: ${{ runner.os }}-pip-${{ hashFiles('**/requirements*.txt') }}
    restore-keys: |
      ${{ runner.os }}-pip-
```

???
The key changes exactly when the requirements files change. If nothing changed, the cache is an exact hit. If something changed, restore-keys brings back the nearest older cache, and pip downloads only the difference. A missing cache must only make things slower, never wrong.

---

<!-- layout: anim -->
# From 32 to 7 minutes

```anim
{
  "type": "bars",
  "title": "Pipeline wall time (illustrative)",
  "unit": "minutes",
  "max": 32,
  "frames": [
    { "bars": [{ "label": "Serial", "value": 32 }], "caption": "One serial job takes 32 minutes." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }], "caption": "Two caches remove 10 minutes of repeated work." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }, { "label": "Parallel jobs", "value": 13.5 }], "caption": "Parallel jobs leave the test job as the critical path." },
    { "bars": [{ "label": "Serial", "value": 32 }, { "label": "Dep cache", "value": 27 }, { "label": "Layer cache", "value": 22 }, { "label": "Parallel jobs", "value": 13.5 }, { "label": "4 test shards", "value": 7 }], "highlight": ["4 test shards"], "caption": "Four shards bring wall time to 7 minutes." }
  ]
}
```

???
The caches remove work: installs drop from six minutes to one and the image build from eight to three. Parallel jobs and shards do not remove work, they spread it, so wall time becomes the longest chain. Runner minutes go from twenty-two to about twenty-eight and a half, which is a good trade for a three times faster answer.

---

<!-- layout: numbers -->
# The critical path decides wall time
- **3.5 min** lint job
- **4.5 min** each of 4 test shards
- **7 min** build then integration: the critical path

???
Once jobs run in parallel, only the longest chain of needs matters. Speeding up lint now changes nothing. To go faster you would have to shorten the build or the integration tests.

---

<!-- layout: section -->
# Artifacts, secrets and safety
Trust what you ship, and protect what the pipeline can reach.

???
A CI pipeline runs code from every pull request and may hold deploy credentials. That makes it a target, so we treat its permissions like production permissions.

---

<!-- layout: compare -->
# Cache versus artifact
## Cache
- Shared across runs, may be evicted
- Speeds up installs and builds
- Never holds secrets or shipped files
## Artifact
- Belongs to one run
- Test reports, binaries, images
- Built once, tagged by commit SHA, promoted

???
Caches are best-effort and shared, so never trust them for correctness. Artifacts are the kept output of one run. Build the deployable once, name it by the commit SHA, and ship exactly those bytes.

---

<!-- layout: bullets -->
# Keep secrets safe
- Read secrets via `${{ secrets.NAME }}` into env vars
- Logs mask exact values, **not** encoded or split values
- Fork pull requests get no secrets and a read-only token
- Set `permissions:` to the minimum per job
- Pin third-party actions to a full commit SHA

???
GitHub redacts registered secret values from logs, but a base64 copy slips through. Fork pull requests do not receive your secrets, which is why outsiders cannot print them. Least-privilege tokens and pinned actions limit what a compromised step can do.

---

<!-- layout: diagram -->
# OIDC instead of stored cloud keys
```mermaid
sequenceDiagram
    participant J as CI job
    participant G as OIDC provider
    participant C as Cloud IAM
    J->>G: request ID token
    G-->>J: signed token
    J->>C: exchange token
    C-->>J: short-lived credentials
```
No long-lived key to leak or rotate.

???
The job asks the CI platform for a signed identity token that names the repository and branch. The cloud checks those claims against a trust policy and returns credentials that expire in minutes. A fork or another repository gets refused.

---

<!-- layout: statement -->
# A flaky test teaches people to ignore red builds
Quarantine it with an owner and a deadline, then fix the cause.

???
One flaky test in two thousand can make one run in twenty fail. People start clicking re-run without reading. Move it to a non-blocking job, assign an owner, and fix the shared state, timing or network call behind it.

---

<!-- layout: quiz -->
# Jobs: A 4 min, B 9 min, C 3 min needs A, D 5 min needs B and C. Wall time?
- 21 minutes
- 12 minutes
- 14 minutes (correct)
- 9 minutes

???
The chains are A, C, D at twelve minutes and B, D at fourteen. Wall time is the longest chain, fourteen minutes. Adding everything up, twenty-one, would only be right if the jobs ran one after another.

---

<!-- layout: recap -->
# Recap
- Every change is built and tested before and after merge
- Cheap checks first; aim for under about **10 minutes**
- Cache on lockfile hashes; parallelise and shard to the critical path
- Build once, tag by **commit SHA**, promote
- Least-privilege tokens, OIDC, pinned actions, no printed secrets

???
CI is only useful when it is automatic, fast and trusted. The same structure works on any CI system. Next lesson we take the artifact this pipeline produces and deploy it safely.
