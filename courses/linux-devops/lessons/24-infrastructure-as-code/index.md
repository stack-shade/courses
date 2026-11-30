---
title: "Infrastructure as code"
slug: "24-infrastructure-as-code"
number: 24
module: "automation"
summary: "Declarative infrastructure with Terraform and OpenTofu: state, plan and apply, modules, remote state with locking, and drift."
objectives:
  - "Describe infrastructure as declarative code with providers, resources, variables and outputs"
  - "Explain state, plan and apply, and read a plan before applying it"
  - "Share state safely with a locked remote backend, reuse code with modules, and detect and fix drift"
prerequisites: ["22-continuous-integration"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Terraform documentation (HashiCorp)"
    url: "https://developer.hashicorp.com/terraform/docs"
  - title: "Terraform language: State"
    url: "https://developer.hashicorp.com/terraform/language/state"
  - title: "Terraform language: Modules"
    url: "https://developer.hashicorp.com/terraform/language/modules"
  - title: "Terraform CLI: terraform plan"
    url: "https://developer.hashicorp.com/terraform/cli/commands/plan"
  - title: "OpenTofu documentation"
    url: "https://opentofu.org/docs/"
---

## Why this matters

A small company runs its shop on a cloud account. Over two years, four engineers created about 60 resources by clicking in the web console: networks, servers, a database, storage buckets, firewall rules, DNS records. Nobody wrote down every setting.

Then a customer asks for their data to stay in Europe. The team needs the same setup in a second region. It takes two engineers nine working days, and the copy still differs from the original in ways nobody can list. Two months later a security review asks "who opened port 5432 to the internet, and when?" Nobody knows. The console shows the current settings, not their history.

**Infrastructure as code** (IaC) means describing infrastructure in text files that live in Git, then letting a tool create and change the real resources to match. The second region becomes a copy of a folder with a different variable. The firewall question becomes `git log`. Changes go through pull requests and CI, like application code.

This lesson uses Terraform and its open-source fork OpenTofu as the worked example. They share the same language, HCL, and the same model. Other tools, such as Pulumi or a cloud provider's own template service, apply the same ideas with different syntax.

## Mental model

Think of a thermostat. You set the temperature you want. The thermostat reads the room, compares, and turns the heating on or off to close the gap. You never say "heat for 10 minutes"; you say "21 degrees".

Declarative IaC works the same way. You write the **desired state**. The tool reads the **actual state** of your cloud, compares the two, and produces a **plan**: the list of changes that would close the gap. You review the plan, then **apply** it.

```mermaid
flowchart LR
    CODE["code: desired state"] --> PLAN["plan"]
    STATE["state file: what the tool manages"] --> PLAN
    REAL["cloud API: actual state"] --> PLAN
    PLAN --> REVIEW{"human reviews plan"}
    REVIEW -->|"approve"| APPLY["apply"]
    APPLY --> REAL
    APPLY --> STATE
```

Notice the three inputs to the plan. The code says what you want. The cloud API says what exists. The **state file** links them: it records which real resource (for example bucket `shop-assets` with its ID) belongs to which block in your code. Without state, the tool could not tell whether a bucket in your account is one it should manage, one someone else made, or one it created last week.

Running the same code twice gives no changes the second time. That property, **idempotency**, is what lets you apply often and safely.

## Writing infrastructure in HCL

Terraform and OpenTofu configurations are `.tf` files in one directory, called the **root module**. The main building blocks are:

- **Provider:** a plugin that talks to one API, such as a cloud, a DNS service or a Kubernetes cluster.
- **Resource:** one thing to manage, such as a bucket or a firewall rule. It has a type and a local name.
- **Variable:** an input, so the same code works for staging and production.
- **Output:** a value to print or pass to other code, such as an ID or an address.
- **Data source:** a read-only lookup of something that exists but that this code does not manage.

Here is a small, complete configuration for a storage bucket and a firewall group that allows HTTPS:

```hcl
terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type    = string
  default = "eu-west-1"
}

variable "env" {
  type = string
}

variable "vpc_id" {
  type = string
}

resource "aws_s3_bucket" "assets" {
  bucket = "shop-assets-${var.env}"

  tags = {
    env = var.env
  }
}

resource "aws_security_group" "web" {
  name   = "web-${var.env}"
  vpc_id = var.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

output "bucket_name" {
  value = aws_s3_bucket.assets.bucket
}
```

Read the reference `aws_security_group.web.id` in the ingress rule. It tells the tool two things: the value to use, and an ordering. The rule depends on the group, so the group is created first. You never write the order by hand; the tool builds a dependency graph from references and creates independent resources in parallel.

The `version = "~> 6.0"` constraint allows any 6.x provider but not 7.0. Pin provider major versions so that an upgrade is a deliberate change. `terraform init` downloads the providers and records their exact versions and checksums in `.terraform.lock.hcl`, which you commit.

> [!NOTE]
> The AWS provider is used because it is common. The same structure works with any provider. Resource names and arguments come from each provider's documentation, and they change between major versions, so check the docs for the version you pin.

### Declarative versus imperative

A shell script that calls `aws s3 mb` is **imperative**: it lists steps. Run it twice and the second run fails because the bucket exists. A declarative file lists the end result, and the tool works out the steps. Change `from_port` from 443 to 8443 and the plan shows one update, not "delete and recreate everything".

| | Imperative scripts | Declarative IaC |
|---|---|---|
| You write | Steps to run | The end state |
| Running twice | Often fails or duplicates | No changes the second time |
| Preview before change | Only by reading the script | A plan |
| Knows what it created | No | Yes, via state |
| Deleting a resource | Write a delete step | Remove the block |

## State, plan and apply

### State

After the first apply, the tool writes a **state file** (`terraform.tfstate` by default). For each resource address in your code, such as `aws_s3_bucket.assets`, it records the real ID and the last known attributes.

Facts about state you need to know:

- **It is the source of truth for ownership.** If you delete the state, the tool forgets it manages those resources. The next plan will try to create them again, and fail or duplicate.
- **It can contain secrets in plain text.** A generated database password, for example, is stored in state. Treat the state file like a secret: encrypt it at rest and restrict who can read it. OpenTofu also supports client-side state encryption.
- **Never edit it by hand.** Use `terraform state list`, `terraform state show`, and `moved` or `import` blocks in code to change what it tracks.
- **Never commit it to Git.** That leaks secrets and makes concurrent changes unsafe. Use a remote backend, covered below.

### Plan

`terraform plan` refreshes state from the real world, compares it with your code and prints the difference. Each resource gets a symbol:

| Symbol | Meaning |
|---|---|
| `+` | create |
| `~` | update in place |
| `-` | destroy |
| `-/+` | destroy and then create a replacement |
| `+/-` | create a replacement, then destroy the old one |
| `<=` | read a data source |

Replacement deserves the most attention. Some arguments cannot be changed on a live resource. Renaming a bucket is one: the provider must delete the old bucket and create a new one. The plan marks the argument with `# forces replacement`.

```anim
{
  "type": "terminal",
  "title": "Reading a Terraform plan (output simplified)",
  "frames": [
    { "lines": ["$ terraform plan -out=tfplan"], "caption": "Ask for a plan and save it to a file so apply runs exactly this plan." },
    { "lines": ["$ terraform plan -out=tfplan", "aws_security_group.web: Refreshing state... [id=sg-0a1b2c3d]", "aws_s3_bucket.assets: Refreshing state... [id=shop-assets]"], "caption": "Terraform refreshes each resource it tracks from the cloud API." },
    { "lines": ["Terraform will perform the following actions:", "", "  # aws_vpc_security_group_ingress_rule.https will be created", "  + resource \"aws_vpc_security_group_ingress_rule\" \"https\" {", "      + from_port = 443", "      + to_port   = 443", "    }"], "caption": "A plus sign means a new resource: the HTTPS ingress rule." },
    { "lines": ["  # aws_security_group.web will be updated in-place", "  ~ resource \"aws_security_group\" \"web\" {", "      ~ tags = {", "          + \"team\" = \"shop\"", "        }", "    }"], "caption": "A tilde means an in-place update: a tag is added and nothing is recreated." },
    { "lines": ["  # aws_s3_bucket.assets must be replaced", "-/+ resource \"aws_s3_bucket\" \"assets\" {", "      ~ bucket = \"shop-assets\" -> \"shop-assets-prod\" # forces replacement", "      ~ id     = \"shop-assets\" -> (known after apply)", "    }"], "caption": "Danger: renaming the bucket destroys the old one and creates a new one." },
    { "lines": ["Plan: 2 to add, 1 to change, 1 to destroy.", "", "Saved the plan to: tfplan", "", "To perform exactly these actions, run the following command to apply:", "    terraform apply \"tfplan\""], "caption": "The summary counts the replacement as one add and one destroy." }
  ]
}
```

Notice the summary line. "1 to destroy" on a change you thought was a rename is the signal to stop. The plan is the review artifact: read it in the pull request, not just the code diff.

### Apply

`terraform apply tfplan` executes the saved plan and nothing else. If the state changed since the plan was made, for example because another apply ran in between, the saved plan is stale and the apply refuses it. Without a saved plan, `terraform apply` makes a fresh plan and asks for confirmation.

Applies are not transactions. If the 5th of 8 changes fails, the first 4 stay applied, the state records them, and the next plan shows what remains. You fix the cause and apply again.

To protect resources that must never be destroyed by accident, use a lifecycle rule:

```hcl
resource "aws_s3_bucket" "assets" {
  bucket = "shop-assets-${var.env}"

  lifecycle {
    prevent_destroy = true
  }
}
```

With `prevent_destroy`, any plan that would destroy this resource, including a replacement, fails with an error instead.

### Plan and apply in CI

Put IaC through the same gate as application code (lesson 21). A common flow: the pull request runs `fmt -check`, `validate` and `plan`, and posts the plan for review. After merge, a protected job applies exactly that reviewed plan, or a fresh plan with approval.

```mermaid
sequenceDiagram
    participant Dev as Engineer
    participant CI as CI pipeline
    participant S as Remote state
    participant API as Cloud API
    Dev->>CI: open pull request
    CI->>S: read state, take lock
    CI->>API: refresh and plan
    CI-->>Dev: post plan as comment
    Dev->>CI: approve and merge
    CI->>S: take lock
    CI->>API: apply plan
    CI->>S: write new state, release lock
```

Notice that only CI applies. Engineers review plans but do not run `apply` from laptops against production. That keeps one path for changes and one audit trail.

## Modules and remote state

### Modules

A **module** is a folder of `.tf` files with inputs (variables) and outputs. Every configuration is a module; the one you run commands in is the root module. You call other modules to reuse code:

```hcl
module "web_staging" {
  source = "./modules/web"

  env           = "staging"
  vpc_id        = "vpc-0aaa1111bbbb2222c"
  instance_type = "t3.small"
}

module "web_prod" {
  source = "./modules/web"

  env           = "prod"
  vpc_id        = "vpc-0ddd3333eeee4444f"
  instance_type = "t3.large"
}
```

Both environments now share one definition. A fix in `modules/web` reaches both, through a reviewed plan for each.

```mermaid
flowchart TD
    ROOT["root module: prod"] --> NET["module: network"]
    ROOT --> WEB["module: web"]
    ROOT --> DB["module: database"]
    WEB --> SG["security group"]
    WEB --> LB["load balancer"]
    DB --> RDS["database instance"]
    NET --> VPC["VPC and subnets"]
```

Notice that the root module mostly wires modules together and passes values between them, such as subnet IDs from network into web. Good modules have a small number of inputs, sensible defaults and clear outputs.

Module tips:

- Pin versions for shared modules. A registry module takes `version = "~> 2.1"`; a Git source takes `?ref=v2.1.0`.
- Do not wrap a single resource in a module just to rename it. Modules earn their keep when they bundle several resources that always go together.
- Keep each environment in its own root module with its own state. A mistake in staging then cannot touch production state.

### Remote state with locking

A state file on one laptop fails as soon as two people work on the same infrastructure. Two problems appear:

1. **Sharing.** Everyone needs the latest state, or plans are computed against stale data.
2. **Concurrency.** If two applies run at once, both read the same state, both write, and the second write discards the first one's record. Resources become orphans the tool no longer knows about.

A **remote backend** stores state in a shared location, such as an object storage bucket or a managed service, and **locks** it during operations. Only one plan or apply that writes state can hold the lock.

```hcl
terraform {
  backend "s3" {
    bucket       = "example-tfstate-prod"
    key          = "shop/prod/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

Here `use_lockfile` tells the S3 backend to create a lock file next to the state object. This native S3 locking arrived in Terraform 1.10 and OpenTofu 1.10; older setups used a DynamoDB table for the lock, which the documentation now marks as deprecated. Other backends, such as Google Cloud Storage, lock natively. Check the backend documentation for your tool and version. Enable versioning on the state bucket so you can recover an earlier state.

```anim
{
  "type": "sequence",
  "title": "Two engineers, one locked state",
  "participants": ["Ana", "State backend", "Ben"],
  "messages": [
    { "from": "Ana", "to": "State backend", "label": "acquire lock", "caption": "Ana starts an apply and asks for the state lock." },
    { "from": "State backend", "to": "Ana", "label": "lock granted, state v41", "caption": "The backend grants the lock and returns state version 41." },
    { "from": "Ben", "to": "State backend", "label": "acquire lock", "caption": "Ben starts a plan a minute later." },
    { "from": "State backend", "to": "Ben", "label": "Error acquiring the state lock", "caption": "Ben is refused and told who holds the lock." },
    { "from": "Ana", "to": "State backend", "label": "write state v42, release", "caption": "Ana's apply finishes, writes version 42 and releases the lock." },
    { "from": "Ben", "to": "State backend", "label": "acquire lock (retry)", "caption": "Ben retries." },
    { "from": "State backend", "to": "Ben", "label": "lock granted, state v42", "caption": "Ben now plans against Ana's changes, not stale state." }
  ]
}
```

Notice that without the lock, Ben would have planned against version 41 and could have overwritten Ana's record. If a run crashes and leaves a lock behind, `terraform force-unlock LOCK_ID` removes it, but only after you are sure no run is still active.

## Drift

**Drift** is any difference between what the code says and what really exists, caused by changes made outside the tool. Someone opens a port in the console during an incident. An autoscaler changes a count. A provider adds a default tag.

```mermaid
stateDiagram-v2
    [*] --> InSync
    InSync --> Drifted: change made outside the tool
    Drifted --> Detected: scheduled plan shows a diff
    Detected --> InSync: revert by applying the code
    Detected --> InSync: update the code to match, then apply
    Detected --> InSync: ignore the attribute on purpose
```

Notice that detection is a separate step. Drift is silent until someone runs a plan.

### Detecting drift

Run a plan on a schedule, for example every night in CI, with `-detailed-exitcode`. The exit code is 0 for no changes, 1 for an error and 2 when changes are present. Exit code 2 on unchanged code means drift; alert on it.

```bash
terraform plan -detailed-exitcode -lock=false -input=false
echo "exit code: $?"   # 0 = in sync, 1 = error, 2 = drift or pending changes
```

`-lock=false` is acceptable here only because this plan is read-only and never saved or applied. `terraform plan -refresh-only` shows only what changed in the real world, without proposing changes to match your code. That is useful for understanding drift before deciding what to do.

### Fixing drift

You have three choices, and the right one depends on whether the outside change was correct:

- **Revert it.** The change was a mistake. Apply the code and the tool puts the resource back.
- **Adopt it.** The change was right, for example an incident fix. Update the code to match, get it reviewed, and apply. The plan should then show no changes.
- **Ignore it on purpose.** Something else owns that attribute, such as an autoscaler setting a count. Add `lifecycle { ignore_changes = [desired_capacity] }` and document why.

For resources that exist but were never in code, use an `import` block (Terraform 1.5 and later, and OpenTofu) to bring them under management, then write the matching resource block until the plan is clean. To rename or move a resource in code without destroying it, use a `moved` block:

```hcl
moved {
  from = aws_s3_bucket.assets
  to   = module.storage.aws_s3_bucket.assets
}

import {
  to = aws_s3_bucket.logs
  id = "shop-logs-prod"
}
```

The best drift fix is prevention: limit console write access in production, and make the pipeline the normal way to change anything.

## Terraform and OpenTofu

In 2023 HashiCorp changed Terraform's licence from the open-source MPL 2.0 to the Business Source License. A group of companies and community members forked the last open-source version as **OpenTofu**, now hosted by the Linux Foundation. OpenTofu's command is `tofu` (`tofu init`, `tofu plan`, `tofu apply`), and it reads the same HCL.

For the ideas in this lesson the two are interchangeable. Their features have started to diverge in newer releases; for example, OpenTofu added client-side state encryption. Check the docs of the tool and version you use before relying on a newer feature, and do not switch tools on a live state without reading the migration guide.

## Worked example

The shop from the opening has its production infrastructure in Terraform, with state in an S3 backend with locking and a nightly drift check. Two tasks arrive the same week.

**Task 1: a nightly drift alert.** The 02:00 plan exits with code 2. The `-refresh-only` output shows that the tags on `aws_security_group.web` changed: someone edited them in the console. That part is easy. The team adopts the new tag in code, and the next nightly plan is clean.

The same week, the cloud provider's security scanner reports a rule on that group allowing port 5432 from `0.0.0.0/0`. The drift check never mentioned it. The rule was created in the console as a separate rule resource, so it is not in state, and Terraform only compares what it manages.

This is the first lesson of the example: drift detection only covers managed resources. The team keeps the scanner for anything open to the internet, and brings the rule under management:

1. Add an `import` block with the rule's ID and a matching resource block.
2. Run a plan. It shows `1 to import, 0 to add, 0 to change, 0 to destroy` once the block matches reality.
3. In the same pull request, change `cidr_ipv4` from `0.0.0.0/0` to the app subnet, `10.0.1.0/24`. The plan now shows one in-place update.
4. Review, merge, apply. The security question "who opened 5432?" now has an answer for the future: Git history.

**Task 2: a rename that would delete data.** An engineer renames the bucket from `shop-assets` to `shop-assets-prod` for consistency. The pull request plan shows `Plan: 2 to add, 1 to change, 1 to destroy`, with `# forces replacement` on the bucket. The bucket holds 380 GB of product images (illustrative).

The reviewer stops it. Three options:

- Keep the old name. The cheapest answer; consistency is not worth a migration.
- Create the new bucket as a separate resource, copy the objects, switch the app's config, then remove the old one in a later change.
- If only the code name should change, not the real bucket name, use a `moved` block. That changes the address in state, not the cloud resource.

They keep the real name and add `prevent_destroy = true` to the bucket. Had the plan been applied, the destroy step would have failed anyway, because S3 refuses to delete a non-empty bucket unless `force_destroy` is set. But they do not want safety to depend on that.

**Task 3: a concurrent apply.** During the import, a second engineer's merge triggers another apply job. That job hits `Error acquiring the state lock` and the CI job waits and retries per its settings, then applies against the new state. No state is lost.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Console clicks | Fast for one-off experiments | No history, no review, no reproducibility | Learning or throwaway sandboxes |
| Declarative IaC | Review, history, repeatable environments | Learning curve; state to protect | Anything shared or long-lived |
| One big root module | Simple to start | Slow plans; wide blast radius; lock contention | Small projects |
| Split root modules per env or layer | Smaller blast radius, faster plans | Wiring outputs between states | Growing teams and multiple environments |
| Shared modules | One fix reaches every environment | A bad change also reaches every environment | Repeated patterns, with version pins |
| Nightly drift detection | Finds outside changes early | Alert noise if ownership is unclear | Production accounts |

Failure modes to plan for:

- **Lost or corrupted state.** The tool forgets what it owns. Use a versioned remote backend and back it up.
- **Leaked state.** Secrets in state become readable. Encrypt, restrict access, and avoid generating secrets inside IaC when a secret store can do it (lesson 25).
- **Unreviewed replacement.** A small argument change destroys a database. Read the plan summary, use `prevent_destroy`, and require review on plans.
- **Stale lock.** A crashed job leaves the lock held. Confirm nothing is running, then `force-unlock`.
- **Provider upgrade surprises.** A new major version changes defaults or resource shapes. Pin versions and upgrade in a dedicated pull request.

## Common mistakes

- **Committing the state file to Git:** it leaks secrets and breaks with two users. Use a locked, encrypted remote backend.
- **Applying from laptops:** changes skip review, and two people can race. Apply only from CI with a lock and an approval.
- **Reviewing the code diff but not the plan:** a one-word change can force replacement. Post the plan in the pull request and read the summary line.
- **Fixing production in the console and forgetting:** the next apply silently reverts the fix. Update the code in the same incident, or import the change.
- **One state for all environments:** a staging mistake can touch production. Use separate root modules and states.
- **Unpinned providers and modules:** a new major version arrives on a random Tuesday. Pin with `~>` and commit the lock file.

## In an interview

You might hear "How do you manage infrastructure for several environments?" or "Two engineers ran apply at the same time. What happens?"

A strong answer describes declarative code in Git, a plan reviewed in a pull request, and apply from CI only. It explains state as the mapping between code and real resources, stored remotely with locking, versioning and encryption. It uses modules for repeated patterns and separate state per environment. It covers drift: scheduled plans with `-detailed-exitcode`, and a policy for reverting, adopting or ignoring outside changes.

Likely follow-ups:

- **"What is in the state file and why protect it?"** Resource addresses, real IDs and attributes, including sensitive values in plain text. Losing it breaks ownership; leaking it leaks secrets.
- **"How do you rename a resource without recreating it?"** A `moved` block, which changes the state address without touching the real resource.
- **"Terraform or OpenTofu?"** Same language and model; choose by licence, support and needed features, and pin the version either way.

## Practice

1. A plan prints `Plan: 1 to add, 0 to change, 1 to destroy.` for a change you expected to be an in-place update of a database. What has happened, and what do you do?

> [!TIP]
> **Answer:** An argument you changed forces replacement, so the database would be destroyed and recreated, losing data. Find the attribute marked `# forces replacement`, then either revert that change, find an in-place way to achieve the goal, or plan a migration to a new resource. Add `prevent_destroy` to the database.

2. Your nightly job runs `terraform plan -detailed-exitcode` on main and gets exit code 2. Nobody has merged anything since the last apply. What does it mean, and what are your options?

> [!TIP]
> **Answer:** Exit code 2 means the plan has changes, and with unchanged code that means drift: something changed outside the tool. Run `plan -refresh-only` to see what. Then revert it by applying the code, adopt it by updating the code, or add `ignore_changes` if another system owns that attribute.

3. Two CI jobs apply to the same state with a local backend on each runner. What goes wrong, and what fixes it?

> [!TIP]
> **Answer:** Each runner has its own state copy, so each thinks it alone manages the resources. They may create duplicates, and later runs lose track of what exists. Use one remote backend with locking so both jobs share state and only one writes at a time.

## Recap

- IaC describes desired state in code; the tool plans the changes to reach it and applies them.
- State maps each resource address to a real resource; protect it, never edit it by hand, never commit it.
- Always read the plan, especially `-/+` replacements and the summary line, before apply.
- Store state remotely with locking, versioning and encryption; apply only from CI.
- Modules bundle related resources for reuse; pin their versions and keep one state per environment.
- Drift is change made outside the tool; detect it with scheduled plans and revert, adopt or ignore it deliberately.
- Terraform and OpenTofu share HCL and the same model; check version-specific features in their docs.

## Further reading

- [Terraform documentation](https://developer.hashicorp.com/terraform/docs): language, CLI and backend references.
- [Terraform language: State](https://developer.hashicorp.com/terraform/language/state): purpose of state, remote state, locking and sensitive data.
- [Terraform language: Modules](https://developer.hashicorp.com/terraform/language/modules): writing, calling and versioning modules.
- [terraform plan command](https://developer.hashicorp.com/terraform/cli/commands/plan): plan options including `-detailed-exitcode`, `-refresh-only` and `-out`.
- [OpenTofu documentation](https://opentofu.org/docs/): the open-source fork's language and CLI reference, including state encryption.
