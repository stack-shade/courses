---
title: "Design multi-environment infrastructure"
slug: "05-multi-environment-infrastructure"
number: 5
level: "advanced"
summary: "Build development, staging and production from the same infrastructure code, with separate state, secrets, accounts and permissions, and a pipeline that promotes one tested change at a time."
afterLesson: "25-configuration-and-secrets"
estimatedMinutes: 45
status: "review"
sources:
  - title: "OpenTofu documentation"
    url: "https://opentofu.org/docs/"
  - title: "Terraform documentation: Backend configuration"
    url: "https://developer.hashicorp.com/terraform/language/backend"
  - title: "Terraform documentation: Modules"
    url: "https://developer.hashicorp.com/terraform/language/modules"
  - title: "GitHub Docs: About security hardening with OpenID Connect"
    url: "https://docs.github.com/en/actions/concepts/security/openid-connect"
  - title: "The Twelve-Factor App: Config"
    url: "https://12factor.net/config"
---

## The problem

A team of 25 engineers runs a web product on a public cloud. It started with one environment, built by hand in the console. Then someone cloned it for testing, also by hand. Today there are three environments: development, staging and production. Nobody can say exactly how they differ.

The symptoms are familiar:

- A change works in staging and fails in production, because production has a security group rule that staging never had.
- An engineer runs an infrastructure command against what they think is staging. Their terminal still holds production credentials, and they resize the production database during business hours.
- The database password lives in a variables file in Git. It has been copied into three wikis.
- A new region for a large customer is estimated at six weeks, because nobody trusts that the environment can be rebuilt from code.

The goal of this case study is to design a setup where **all environments come from the same code**, differ only in a small, reviewed set of inputs, keep **separate state, secrets and permissions**, and change through **one pipeline** that promotes a tested change from development to production.

This builds on [Infrastructure as code](../../lessons/24-infrastructure-as-code/index.md) and [Configuration and secrets](../../lessons/25-configuration-and-secrets/index.md). The examples use OpenTofu syntax, which is also valid Terraform for everything shown here, and one public cloud provider as an example. Every major cloud has an equivalent for each piece.

## Requirements

### Functional requirements

- Define development, staging and production from one set of reusable modules.
- Keep each environment's differences in one small, reviewable file: sizes, counts, domain names and feature flags.
- Show a plan of every change on the pull request, before anyone approves it.
- Apply changes only from a pipeline, never from a laptop, for staging and production.
- Promote the same module version through environments in order.
- Detect drift: changes made outside code, for example in the console during an incident.
- Create a new environment, such as a second production region, in days rather than weeks.

### Non-functional requirements

- **Isolation:** a mistake in development cannot touch production resources, state or secrets.
- **Least privilege:** humans have read-only access to production by default. Only the pipeline can write.
- **Auditability:** every production change maps to a commit, a pull request, an approver and a pipeline run.
- **Secrets:** no secret values in Git. State files are encrypted and access-controlled because they may still contain secrets.
- **Speed:** a plan for one component finishes in under 2 minutes, so reviews stay fast.
- **Recoverability:** a lost or corrupted state file can be restored from a previous version.

### Clarifying questions worth asking

- How many environments, and do we expect short-lived preview environments per pull request?
- Do environments need to be identical in shape, or can development be smaller and cheaper?
- Who is allowed to approve production changes? Is there a compliance rule such as two-person review?
- Is there a break-glass path for incidents, and how is it audited?

## Estimates

All figures are illustrative, for a mid-sized product. Prices are hypothetical.

**Resources under management.** Production has about 600 managed resources: networks, subnets, route tables, load balancers, a managed database cluster, caches, queues, buckets, DNS records, IAM roles and policies, and a Kubernetes cluster with node groups. Staging mirrors the shape at about 550 resources. Development is smaller, about 350 resources, because it skips multi-zone replicas. Total: about 1,500 resources.

**State size.** A state file stores every attribute of every resource. At an average of 3 KB per resource, 600 resources make a production state of about 1.8 MB if it is one file. Size is not the real problem. **Plan time** is. A plan refreshes every resource by calling the cloud API. At about 10 parallel calls and roughly 150 ms per call, 600 resources need about 600 / 10 × 0.15 s = 9 s of API time in the best case. In practice, rate limits, retries and slow resource types push a 600-resource plan to several minutes. Splitting production into 6 components of about 100 resources each brings each plan back under a minute.

**Change rate.** About 40 infrastructure pull requests per week across all environments. Each one runs a plan per affected component per environment: 40 × 2 components × 3 environments = 240 plans per week, or roughly 50 per working day.

**Hosts.** Production runs 30 application nodes across 3 zones, staging runs 9, development runs 4. Staging is deliberately a scaled-down copy with the same topology: 3 zones, same network layout, same IAM model, fewer and smaller nodes.

**Cost (hypothetical).** If production compute, database and network cost about 18,000 per month, a staging copy at full size would add another 18,000. Scaling staging to one third of the node count and one database size smaller cuts it to about 5,000. Development at about 2,500 per month, plus shutting it down on nights and weekends (about 65% of the hours in a week), brings it to about 900. The shape stays equal. Only the size changes.

**Retention.** State backends keep every version of the state file. At about 50 applies per day and 2 MB per version, a year of versions is about 50 × 2 MB × 250 days = 25 GB. That is cheap to keep. Keep at least 90 days of versions, and longer if audit rules ask for it. Plan artifacts and pipeline logs are kept 90 days.

| Quantity | Development | Staging | Production |
|---|---|---|---|
| Managed resources | ~350 | ~550 | ~600 |
| Components (state files) | 6 | 6 | 6 |
| Application nodes | 4 | 9 | 30 |
| Monthly cost (hypothetical) | ~900 | ~5,000 | ~18,000 |
| Who can apply | Engineers and pipeline | Pipeline only | Pipeline only, after approval |

## API

Infrastructure has no HTTP API of its own here. Its "API" is the set of interfaces people and machines use to change it. There are four.

### Module interface

A module is a function: inputs go in, resources come out, outputs come back. The module's variables and outputs are its public contract. Treat a breaking change to them like a breaking change to a library: bump the major version.

```hcl
# modules/service/variables.tf
variable "environment" {
  type        = string
  description = "Environment name."
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "The environment must be dev, staging or prod."
  }
}

variable "instance_count" {
  type        = number
  description = "Number of application nodes."
  validation {
    condition     = var.instance_count >= 1 && var.instance_count <= 100
    error_message = "The instance_count must be between 1 and 100."
  }
}

variable "db_instance_class" {
  type        = string
  description = "Database instance size."
}

output "service_url" {
  value       = "https://${aws_route53_record.service.fqdn}"
  description = "Public URL of the service."
}
```

Validation rules catch a whole class of mistakes during plan, before any API call. A typo such as `environment = "prd"` fails with a clear message instead of creating a fourth, accidental environment.

### Environment interface

Each environment is a small root module that calls the shared modules at a pinned version, with its own inputs. The pinned `ref` is the key idea: production runs exactly the module version that staging already ran.

```hcl
# live/prod/app/main.tf
module "service" {
  source = "git::https://git.example.com/platform/infra-modules.git//service?ref=v1.4.0"

  environment       = "prod"
  instance_count    = 30
  db_instance_class = "db.r6g.xlarge"
}
```

### CLI contract

The pipeline uses a fixed sequence of commands. Exit codes are part of the contract.

| Step | Command | Meaning of the result |
|---|---|---|
| Initialise | `tofu init -input=false` | Downloads providers and modules, configures the backend |
| Check | `tofu fmt -check` and `tofu validate` | Fails on formatting or invalid configuration |
| Plan | `tofu plan -input=false -out=plan.bin -detailed-exitcode` | Exit 0: no changes. Exit 1: error. Exit 2: changes present |
| Show | `tofu show -json plan.bin` | Machine-readable plan for policy checks and the PR comment |
| Apply | `tofu apply -input=false plan.bin` | Applies exactly the saved plan, nothing else |

`-detailed-exitcode` is what makes drift detection and "nothing to do" fast paths possible. Applying a **saved plan file** is what makes the review meaningful: the reviewer approved a specific set of changes, and the pipeline applies that set or fails. If the state changed after the plan was made, OpenTofu and Terraform refuse to apply the stale plan.

### Pipeline contract

The pipeline exposes three entry points: a plan on every pull request, an apply on merge for development and staging, and an apply with a manual approval for production. Inputs are a commit SHA and a component path. Outputs are a plan artifact, a JSON plan, a PR comment and an apply log. The pipeline obtains cloud credentials with short-lived OpenID Connect (OIDC) tokens, not stored keys.

## Data model

Four kinds of data matter, and each has a different owner, lifetime and sensitivity.

| Data | Where it lives | Who writes it | Sensitivity | Retention |
|---|---|---|---|---|
| Code: modules and environment roots | Git | Engineers, via pull requests | Low | Forever |
| Inputs: per-environment values | Git, `*.tfvars` or root module | Engineers, via pull requests | Low (no secrets) | Forever |
| State | Object storage bucket per environment, versioned and encrypted | Pipeline only (prod, staging) | High: may contain secrets | 90+ days of versions |
| Lock | Lock object next to the state | Pipeline during plan and apply | Low | Seconds to minutes |
| Plan artifacts | CI artifact store | Pipeline | High: may contain secrets | 90 days |
| Secrets | A secrets manager, per environment | Security team and services | Critical | Rotated, versioned |
| Audit logs | Cloud audit log and CI logs | Cloud provider and CI | Medium | 1 year |

The repository layout ties code to state. Each folder under `live/` is one component in one environment, with its own backend key, so each has its own state file and lock.

```text
infra-modules/                 # separate repo, tagged releases
  network/  database/  cluster/  service/
infra-live/
  dev/      network/ database/ cluster/ app/
  staging/  network/ database/ cluster/ app/
  prod/     network/ database/ cluster/ app/
```

```mermaid
flowchart LR
  M["infra-modules v1.4.0"] --> D["live/dev/app"]
  M --> S["live/staging/app"]
  M --> P["live/prod/app"]
  D --> SD[("dev state bucket")]
  S --> SS[("staging state bucket")]
  P --> SP[("prod state bucket")]
  D --> AD["dev account"]
  S --> AS["staging account"]
  P --> AP["prod account"]
```

Notice that the only shared thing is the module code at a pinned tag. State, accounts and buckets are separate per environment. A bad command in development cannot reach the production state, because the development role has no permission on the production bucket at all.

### The backend block

Each component declares its backend. With Terraform 1.10 and later, and OpenTofu 1.10 and later, the S3 backend can lock with a lock file in the bucket itself, so a separate lock table is no longer needed.

```hcl
# live/prod/app/backend.tf
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    bucket       = "example-tfstate-prod"
    key          = "app/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

Backend blocks cannot use variables. That is a feature here: the production bucket name is written in the production folder and nowhere else.

## High-level design

The design has four layers: an account per environment, a state bucket per environment, a module repository with tagged releases, and a pipeline that is the only writer to staging and production.

```mermaid
flowchart TD
  DEV["Engineer"] --> PR["Pull request in infra-live"]
  PR --> CI["Pipeline runner"]
  CI --> OIDC["Cloud identity: OIDC trust"]
  OIDC --> RD["dev deployer role"]
  OIDC --> RS["staging deployer role"]
  OIDC --> RP["prod deployer role"]
  RP --> AP["prod account resources"]
  CI --> ST[("state buckets")]
  CI --> SM["secrets manager"]
```

The flow for one change:

1. An engineer opens a pull request that bumps `ref=v1.4.0` to `ref=v1.5.0` in `live/dev/app`.
2. The pipeline detects which component folders changed and runs a plan for each.
3. The plan output is posted as a PR comment. A policy check reads the JSON plan.
4. A reviewer approves. On merge, the pipeline applies the saved plan to development.
5. A second PR makes the same bump in staging, then a third in production. Production waits for a manual approval in the pipeline.

The sequence below shows the production apply. Notice that no long-lived cloud key exists anywhere. The runner proves its identity with a signed token, and the cloud trusts that token only for a specific repository and branch.

```mermaid
sequenceDiagram
  participant E as Engineer
  participant G as Git host
  participant R as Pipeline runner
  participant I as Cloud identity
  participant S as State bucket
  participant C as Cloud APIs
  E->>G: Merge PR to main
  G->>R: Start prod job, wait for approval
  E->>R: Approve deployment
  R->>I: Exchange OIDC token for role
  I-->>R: Credentials valid 1 hour
  R->>S: Acquire lock, read state
  R->>C: Apply saved plan
  C-->>R: Resources updated
  R->>S: Write new state, release lock
```

## Deep dives

### Separating state: directories, workspaces or both

There are three common ways to keep environments apart in infrastructure code.

**Workspaces.** One root module, one backend, and `tofu workspace select prod` switches between state files stored under different keys. It is quick to start. The weakness is that all environments share one backend, one set of credentials and one folder of code. The current workspace is invisible state on a laptop. Running `apply` in the wrong workspace is exactly the incident from the problem statement. Workspaces work well for short-lived copies of one environment, such as per-branch previews, but they are a weak boundary between development and production.

**Directory per environment.** Each environment has its own folder with its own backend block. The folder you are in tells you the environment. Credentials, bucket and account all differ. The cost is some repetition: each folder repeats the module call. Keep that repetition small by putting all logic in modules, so each environment folder holds only a module call and inputs.

**Component split.** Within an environment, split state by component and by rate of change: network, database, cluster and app. The network changes a few times a year. The app layer changes weekly. Separate state files make plans faster and limit the blast radius: an app change cannot plan a network deletion, because the network is not in that state.

Components need values from each other. The app needs the subnet IDs from the network component. Two common options:

- Read the other component's state with a `terraform_remote_state` data source. It is simple but couples you to the other state's whole content and requires read access to that bucket.
- Publish the few values that matter to a parameter store at the end of the network apply, and read them with a data source. This is a narrower contract.

| Approach | Gains | Costs | Choose when |
|---|---|---|---|
| Workspaces | Least code, fast to create copies | Weak isolation, hidden current workspace | Preview environments, identical copies |
| Directory per environment | Clear, separate backends and credentials | Some repeated module calls | Long-lived dev, staging, prod |
| Component split | Faster plans, smaller blast radius | Cross-component outputs to manage | More than about 200 resources per environment |

The design here uses directory per environment plus component split.

### Credentials and permissions per environment

Separate state is only as strong as the permissions around it. The strongest common boundary is a **separate cloud account per environment** (a "project" or "subscription" in other clouds). Billing, quotas, IAM and audit logs then separate by default.

Inside each account, define three roles:

- **Deployer role**, assumable only by the pipeline through OIDC, with permission to manage resources and read and write that environment's state bucket.
- **Read-only role** for engineers, for debugging. In production this is the default human access.
- **Break-glass role**, with write access, that requires a second approval or a time-limited grant, sends an alert when used and is reviewed after each incident.

The provider block assumes the deployer role for the right account. The account ID is an input, so the same module code works everywhere.

```hcl
provider "aws" {
  region = var.region

  assume_role {
    role_arn     = "arn:aws:iam::${var.account_id}:role/infra-deployer"
    session_name = "infra-pipeline"
  }

  default_tags {
    tags = {
      environment = var.environment
      managed_by  = "opentofu"
    }
  }
}
```

The OIDC trust policy on the production role should accept tokens only from the infrastructure repository, only for the `main` branch or a protected deployment environment. A token from a feature branch or a fork gets nothing. The details of the subject claim format are in the Git host's OIDC documentation; check the exact claim names for your host.

The `default_tags` block puts an `environment` tag on every resource. That makes cost reports per environment free, and lets you write guard policies such as "deny deleting resources tagged `environment=prod` unless the caller is the deployer role".

### Secrets: never in Git, and careful in state

[Configuration and secrets](../../lessons/25-configuration-and-secrets/index.md) separated configuration, which can live in Git, from secrets, which cannot. Infrastructure code adds a subtle trap: **state files store resource attributes in plain JSON**. If the code creates a database with a password argument, that password ends up in state, even if the input came from a secrets manager.

Four rules keep secrets out of trouble:

1. **Let the platform generate secrets.** Many managed databases can create and store the master password in the secrets manager themselves. The code then only holds a reference, not the value.
2. **Pass references, not values, to applications.** The infrastructure code creates the secret entry and grants the service role read access to it. The application reads the secret at start-up. The value never passes through the pipeline.
3. **Use ephemeral or write-only features where available.** Recent Terraform and OpenTofu releases add ways to pass values that are not stored in state or plan files. Support depends on the tool version and on each provider resource, so check the documentation for your exact versions before relying on it.
4. **Treat state and plan files as secret.** Encrypt state buckets with a customer-managed key, block public access, restrict reads to the deployer role and a small admin group, and keep plan artifacts in the CI store with the same care. OpenTofu also supports client-side encryption of state and plan files, configured in an `encryption` block, which protects the files even from someone who can read the bucket.

Each environment has its **own** secrets manager entries in its own account. Development never holds a copy of a production secret. When development needs realistic data, it gets a generated or anonymised dataset, not production credentials.

### Promotion, drift and the change lifecycle

A change moves through environments in a fixed order. The unit that moves is a **module version**, not a copy of files.

```anim
{
  "type": "graph",
  "title": "Promoting module v1.5.0 through three environments",
  "nodes": [
    { "id": "m", "label": "Module v1.5.0", "col": 0, "row": 1 },
    { "id": "d", "label": "dev", "col": 2, "row": 0 },
    { "id": "s", "label": "staging", "col": 2, "row": 1 },
    { "id": "p", "label": "prod", "col": 2, "row": 2 },
    { "id": "t", "label": "Smoke tests", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "m", "to": "d", "label": "bump ref" },
    { "from": "m", "to": "s", "label": "bump ref" },
    { "from": "m", "to": "p", "label": "bump ref" },
    { "from": "d", "to": "t" },
    { "from": "s", "to": "t" },
    { "from": "p", "to": "t" }
  ],
  "frames": [
    { "active": ["m"], "status": { "m": "tagged" }, "caption": "The module repo tags v1.5.0 after its own tests pass." },
    { "active": ["m", "d"], "edges": [["m", "d"]], "status": { "d": "applied" }, "caption": "A PR bumps dev to v1.5.0. The pipeline plans and applies it." },
    { "active": ["d", "t"], "edges": [["d", "t"]], "status": { "t": "pass" }, "caption": "Smoke tests pass in dev." },
    { "active": ["m", "s"], "edges": [["m", "s"]], "status": { "s": "applied" }, "caption": "The same version goes to staging, with the same plan review." },
    { "active": ["s", "t"], "edges": [["s", "t"]], "status": { "t": "pass" }, "caption": "Staging tests pass, so prod is now eligible." },
    { "active": ["m", "p"], "edges": [["m", "p"]], "status": { "p": "approved" }, "caption": "Prod waits for a human approval, then applies the saved plan." }
  ]
}
```

What to notice: production never runs code that has not already run, in the same version, in two other environments. The only thing that differs between the three applies is the input values.

A resource in production moves through a small set of states. Drift is the state where reality and code disagree.

```mermaid
stateDiagram-v2
  [*] --> InCode: PR merged
  InCode --> Applied: pipeline apply
  Applied --> Drifted: console change
  Drifted --> Applied: re-apply code
  Drifted --> InCode: codify the change
  Applied --> Removed: deleted from code
  Removed --> [*]
```

**Drift detection** is a scheduled pipeline job, for example every night, that runs `plan -detailed-exitcode` for every component in every environment. Exit code 2 means reality differs from code. The job opens a ticket or posts to the team channel with the plan diff. Then a human decides: if the console change was a good emergency fix, write it into code. If it was a mistake, re-apply code to revert it.

```anim
{
  "type": "terminal",
  "title": "Nightly drift check finds a console change",
  "frames": [
    { "lines": ["$ cd live/prod/app", "$ tofu plan -input=false -detailed-exitcode -lock=false"], "caption": "The drift job plans the prod app component without taking the lock." },
    { "lines": ["$ cd live/prod/app", "$ tofu plan -input=false -detailed-exitcode -lock=false", "  # aws_security_group.app will be updated in-place", "  ~ resource \"aws_security_group\" \"app\" {", "      ~ ingress = [", "          - { cidr_blocks = [\"0.0.0.0/0\"], from_port = 22, to_port = 22 },"], "caption": "Simplified output: someone added an SSH rule by hand to a group the code manages." },
    { "lines": ["$ cd live/prod/app", "$ tofu plan -input=false -detailed-exitcode -lock=false", "  ...", "Plan: 0 to add, 1 to change, 0 to destroy.", "$ echo $?", "2"], "caption": "Exit code 2 means changes are present, so the job alerts the team." }
  ]
}
```

Notice that the job reads the exit code, not the text. Here the drift is an SSH rule added by hand to a security group during an incident. The code manages that group and its full list of rules, so plan sees the extra rule and proposes to remove it. Applying the code would close the port, which is the right outcome unless the team decides the rule should stay.

Drift detection has a blind spot. It catches changes to resources the code already manages. It does not see brand-new resources created by hand, because they are not in any state file. For those, use the cloud's own configuration rules or a periodic inventory scan of each account, and alert on any resource without the `managed_by` tag.

## Bottlenecks and failure modes

- **Lock contention.** Two pipeline runs on the same component wait for each other. Serialise applies per component in the pipeline with a concurrency group, so they queue instead of failing.
- **Stale lock after a crashed job.** A runner dies mid-apply and leaves the lock. `tofu force-unlock <LOCK_ID>` clears it, but only after confirming no apply is still running. Make this a documented runbook step, never a reflex.
- **Partial apply.** An apply fails halfway. State records what was created, so a re-run continues from there. Never edit state by hand to "fix" this; re-plan and re-apply.
- **Corrupted or deleted state.** Restore the previous object version from the versioned bucket. This is why versioning and deletion protection on state buckets are requirements, not options.
- **Provider or tool upgrades.** A new provider major version can change defaults. Pin versions with `~>` constraints, commit the dependency lock file `.terraform.lock.hcl`, and upgrade through dev and staging like any other change.
- **Plan is slow.** Large components hit cloud API rate limits. Split by component, and avoid giant `for_each` loops over hundreds of items in one state.
- **Environment skew.** Staging has drifted in shape because someone added a production-only resource with `count = var.environment == "prod" ? 1 : 0`. Each such condition is a place where staging stops testing production. Keep a short, reviewed list of them.
- **Secret leak through plan output.** A plan prints a sensitive value in a PR comment. Mark inputs and outputs `sensitive = true`, and post only a summary of the plan to the PR.

## Trade-offs and alternatives

| Decision | Option chosen | Alternative | Why this choice |
|---|---|---|---|
| Isolation | Account per environment | One account, separation by naming and tags | IAM mistakes cannot cross accounts |
| State layout | Directory per environment and component | Workspaces | Visible, separate backends and credentials |
| Module source | Git tags in a separate repo | Same repo, relative paths | Promotion by version; prod pins a tested tag |
| Apply path | Pipeline only, saved plan | Engineers apply from laptops | Audit trail, consistent tooling, no long-lived keys |
| Credentials | OIDC federation | Stored access keys in CI secrets | Nothing to rotate or leak |
| Secrets | Secrets manager, references in code | Encrypted values in Git | One source of truth per environment, rotation without commits |
| Repetition | Small root modules per environment | A wrapper tool that generates roots | Fewer tools to learn; wrapper is worth it past about 10 environments |

Two alternatives deserve a fair hearing:

- **A single repository with relative module paths** (`source = "../../modules/service"`). It is simpler, and every change to a module is immediately visible in every environment's plan. The cost is that you cannot hold production on an older module version while testing a new one. Promotion then depends on discipline, not on the version pin. Small teams with one or two environments often start here, and that is reasonable.
- **A wrapper tool** that generates backend blocks and passes common inputs, such as Terragrunt. It removes repetition across many environments and regions. It adds a tool to learn and to upgrade. It earns its place when you have many environments, regions or accounts.

## Evolution

**At 10×** (30 environments: per-region production, several staging copies, preview environments per pull request):

- Generate environment roots from a template or adopt a wrapper tool. Hand-written folders stop scaling.
- Preview environments use workspaces or generated roots with a time-to-live. A nightly job destroys previews older than 3 days to control cost.
- Add policy as code: a policy engine reads the JSON plan and blocks, for example, public buckets or untagged resources, before review.
- Introduce a platform team that owns the module repository and its release process, with a changelog and semantic versioning.

**At 100×** (hundreds of accounts across business units):

- Accounts are created by code too, through an account factory that applies a baseline: logging, guard rules, network attachment and the deployer roles.
- Organisation-wide guard rules deny dangerous actions everywhere, regardless of what any single pipeline allows.
- A dedicated infrastructure orchestration service, run by the platform team, schedules plans and applies, queues them per component and shows drift across the estate.
- Module consumers move from raw modules to higher-level "products", such as "a service with a database", with fewer inputs and stronger defaults.

## Interview walkthrough

This is a DevOps or SRE design interview. The interviewer wants to see that you treat infrastructure as software with a release process, and that you think about blast radius and credentials first.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | How many environments and regions? Must staging match prod in shape? Compliance rules for approvals? Previews per PR? |
| 5–10 | Estimate | ~600 resources per prod environment; plan time is the bottleneck, so split into ~6 components; 50 plans a day; hypothetical cost per environment |
| 10–15 | Interfaces | Module variables and outputs with validation; environment root pinning a module tag; CLI contract with saved plans and exit codes |
| 15–20 | Data | State per environment and component; lock; versioned, encrypted buckets; plan artifacts are sensitive; secrets in a manager |
| 20–28 | High level | Account per environment; OIDC from pipeline to deployer roles; the apply sequence diagram |
| 28–40 | Deep dives | Directories versus workspaces; least privilege and break-glass; secrets in state; promotion by version and drift detection |
| 40–45 | Wrap-up | Lock and partial-apply failures; skew between staging and prod; what changes at 10× and 100× |

Likely follow-ups:

- **"An engineer needs to fix production at 3 a.m. and the pipeline is down. What now?"** Use the break-glass role, which is time-limited and alerts when assumed. Make the change, then write it into code the next day. The nightly drift job confirms code and reality match again.
- **"How do you test a module change before it reaches any environment?"** Run `validate` and a plan against a throwaway sandbox account in the module repository's own pipeline. OpenTofu and Terraform both have a native test framework for modules (`tofu test`, `terraform test`) that can plan or apply into a sandbox and assert on results.
- **"Why not one big state for production?"** Plans get slow, every change risks every resource, and a single lock serialises unrelated work. Splitting by component and change rate fixes all three.

## Further reading

- [OpenTofu documentation](https://opentofu.org/docs/): language reference, backends, state encryption and the `tofu test` framework.
- [Terraform documentation: Backend configuration](https://developer.hashicorp.com/terraform/language/backend): how backends store and lock state, including the S3 backend options.
- [Terraform documentation: Modules](https://developer.hashicorp.com/terraform/language/modules): module sources, versions and the public interface of variables and outputs.
- [GitHub Docs: Security hardening with OpenID Connect](https://docs.github.com/en/actions/concepts/security/openid-connect): how pipelines get short-lived cloud credentials without stored keys.
- [The Twelve-Factor App: Config](https://12factor.net/config): the classic argument for keeping config out of code and separate per deploy.
