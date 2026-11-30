---
title: "Design multi-environment infrastructure"
subtitle: "Case study 5: same code, separate state, secrets and permissions"
---

<!-- layout: title -->
# Design multi-environment infrastructure
Development, staging and production from one codebase

???
Three environments built by hand drift apart until nobody knows how they differ. In this case study we design a setup where all of them come from the same infrastructure code. They differ only in a small set of reviewed inputs, and each has its own state, secrets and permissions.

---

<!-- layout: bullets -->
# The problem
- Works in staging, fails in prod: hidden differences
- Wrong terminal credentials resize the **prod** database
- Database password committed to Git, copied to wikis
- A new region takes six weeks because nobody trusts rebuilds

???
These are the symptoms of environments built by hand. Each one has a structural fix, not a "be more careful" fix. Keep these four in mind, because every design decision that follows answers one of them.

---

<!-- layout: bullets -->
# Requirements
- All environments from **one set of modules**
- Differences in one small, reviewed input file
- Plan on every PR; apply only from the pipeline
- Promote the same module version dev, staging, prod
- No secrets in Git; state encrypted; drift detected nightly

???
The functional side is about code reuse and a reviewable change flow. The non-functional side is isolation and least privilege: a mistake in development must not be able to reach production. Auditability ties each production change to a commit, an approver and a pipeline run.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **~600 resources** in production, ~1,500 across all environments
- **6 components** per environment keep plans under a minute
- **~50 plans** per working day across all environments
- **18,000 / 5,000 / 900** hypothetical monthly cost: prod, staging, dev

???
State size is small, about two megabytes. Plan time is the real bottleneck, because every plan refreshes every resource through rate-limited cloud APIs. Staging keeps production's shape at a third of the size, and development shuts down on nights and weekends.

---

<!-- layout: code -->
# The environment interface
```hcl
# live/prod/app/main.tf
module "service" {
  source = "git::https://git.example.com/platform/infra-modules.git//service?ref=v1.4.0"

  environment       = "prod"
  instance_count    = 30
  db_instance_class = "db.r6g.xlarge"
}
```

???
Each environment is a tiny root module. It calls the shared module at a pinned tag and passes its own inputs. The tag is what makes promotion real: production runs exactly the version staging already ran.

---

<!-- layout: code -->
# One backend per environment and component
```hcl
terraform {
  required_version = ">= 1.10"
  backend "s3" {
    bucket       = "example-tfstate-prod"
    key          = "app/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

???
Backend blocks cannot use variables, and that helps us. The production bucket name appears only in the production folder. Recent Terraform and OpenTofu versions can lock with a lock file in the bucket, so no separate lock table is needed.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  PR["Pull request"] --> CI["Pipeline"]
  CI --> OIDC["OIDC trust"]
  OIDC --> RD["dev role"]
  OIDC --> RS["staging role"]
  OIDC --> RP["prod role"]
  CI --> ST[("state buckets")]
```
One account, one state bucket and one deployer role per environment.

???
The pipeline is the only writer to staging and production. It gets short-lived credentials by exchanging a signed OIDC token for a role in the right account. No long-lived cloud key exists anywhere to leak or rotate.

---

<!-- layout: diagram -->
# A production apply
```mermaid
sequenceDiagram
  participant R as Runner
  participant I as Cloud identity
  participant S as State bucket
  participant C as Cloud APIs
  R->>I: OIDC token for prod role
  I-->>R: 1-hour credentials
  R->>S: Lock and read state
  R->>C: Apply saved plan
  R->>S: Write state, unlock
```

???
The apply runs only after a human approves it in the pipeline. The runner applies the saved plan file from the pull request, so what was reviewed is exactly what changes. If state moved since the plan was made, the tool refuses the stale plan.

---

<!-- layout: compare -->
# Workspaces versus directories
## Workspaces
- One backend, one set of credentials
- Current workspace is hidden laptop state
- Good for short-lived preview copies
## Directory per environment
- Own backend, account and role per folder
- The path tells you the environment
- Some repeated module calls, kept tiny

???
Workspaces are quick, but they are a weak boundary between development and production. Running apply in the wrong workspace is exactly the incident we started with. We use a directory per environment, then split each environment into components by rate of change.

---

<!-- layout: statement -->
# State files are secrets
Any value a resource stores ends up in state as plain JSON.

???
Even if a password comes from a secrets manager, the resource that uses it may record it in state. So let the platform generate secrets, pass references rather than values, encrypt and restrict state buckets, and treat plan artifacts with the same care.

---

<!-- layout: anim -->
# Promotion by module version
```anim
{
  "type": "graph",
  "title": "Promoting v1.5.0",
  "nodes": [
    { "id": "m", "label": "Module v1.5.0", "col": 0, "row": 1 },
    { "id": "d", "label": "dev", "col": 2, "row": 0 },
    { "id": "s", "label": "staging", "col": 2, "row": 1 },
    { "id": "p", "label": "prod", "col": 2, "row": 2 }
  ],
  "edges": [
    { "from": "m", "to": "d" },
    { "from": "m", "to": "s" },
    { "from": "m", "to": "p" }
  ],
  "frames": [
    { "active": ["m"], "status": { "m": "tagged" }, "caption": "The module repo tags v1.5.0 after its tests pass." },
    { "active": ["m", "d"], "edges": [["m", "d"]], "status": { "d": "applied" }, "caption": "Dev bumps its ref and applies." },
    { "active": ["m", "s"], "edges": [["m", "s"]], "status": { "s": "applied" }, "caption": "Staging gets the same version after dev tests pass." },
    { "active": ["m", "p"], "edges": [["m", "p"]], "status": { "p": "approved" }, "caption": "Prod applies after a human approval." }
  ]
}
```

???
The unit that moves is a module version, not a copy of files. First the module is tagged. Development bumps its reference and applies. Staging follows with the same version. Production goes last, after approval, so it never runs code that has not already run twice.

---

<!-- layout: anim -->
# Nightly drift detection
```anim
{
  "type": "terminal",
  "title": "Drift check on prod",
  "frames": [
    { "lines": ["$ tofu plan -input=false -detailed-exitcode -lock=false"], "caption": "The nightly job plans each component." },
    { "lines": ["$ tofu plan -input=false -detailed-exitcode -lock=false", "  # aws_security_group.app will be updated in-place", "Plan: 0 to add, 1 to change, 0 to destroy."], "caption": "Simplified output: a hand-added SSH rule shows as a change." },
    { "lines": ["$ tofu plan -input=false -detailed-exitcode -lock=false", "  # aws_security_group.app will be updated in-place", "Plan: 0 to add, 1 to change, 0 to destroy.", "$ echo $?", "2"], "caption": "Exit code 2 means drift, so the job alerts." }
  ]
}
```

???
The job runs a plan with the detailed exit code flag. Here someone added an SSH rule to a managed security group during an incident. Exit code two tells the job there is a difference, and a human decides whether to codify or revert it. Resources created entirely by hand are not in state, so catch those with account inventory scans.

---

<!-- layout: bullets -->
# Failure modes
- **Stale lock** after a crashed runner: `force-unlock` per runbook only
- **Partial apply**: re-plan and re-apply; never hand-edit state
- **Deleted state**: restore the previous bucket version
- **Provider upgrade**: pin versions, commit `.terraform.lock.hcl`
- **Skew**: every `prod`-only condition is untested in staging

???
Most failures here have a boring, documented answer. Versioned state buckets turn state loss into a restore. Pinned providers and a committed lock file make upgrades a normal promoted change. Keep the list of production-only resources short and reviewed.

---

<!-- layout: quiz -->
# Why apply a saved plan file instead of running apply directly?
- It is faster because it skips the refresh
- It applies exactly what the reviewer approved, or fails (correct)
- It avoids the need for a state lock
- It lets the pipeline skip OIDC

???
A plain apply computes a fresh plan, which may differ from the one the reviewer saw. A saved plan is applied as reviewed, and the tool refuses it if state has changed since. It still takes the lock and still needs credentials.

---

<!-- layout: recap -->
# Recap
- One module repo, tagged; each environment pins a version
- Account, state bucket and deployer role per environment
- Pipeline-only applies with OIDC and saved plans
- Secrets in a manager; state and plans treated as secret
- Nightly `-detailed-exitcode` plans catch drift

???
Same code, different inputs, separate everything else. That is the whole design in one line. In an interview, lead with blast radius and credentials, then show how a change is promoted and how drift is caught.
