---
title: "Infrastructure as code"
subtitle: "Module 5: CI/CD and infrastructure as code"
---

<!-- layout: title -->
# Infrastructure as code
Describe what should exist; let the tool make it so.

???
This lesson treats servers, networks and buckets like application code: written in files, reviewed in pull requests and applied by CI. We use Terraform and OpenTofu as the worked example, and cover state, plan and apply, modules, remote state with locking, and drift.

---

<!-- layout: numbers -->
# Life without IaC
- **60** resources created by clicking in a console
- **9 working days** for two engineers to copy them to a new region
- **0** record of who opened port 5432

???
Here is a shop whose infrastructure exists only in a web console. Copying it took weeks of engineer time and the copy still differs. And when security asks who opened the database port, there is no history to look at.

---

<!-- layout: diagram -->
# Desired state, actual state, plan
```mermaid
flowchart LR
    CODE["code"] --> PLAN["plan"]
    STATE["state file"] --> PLAN
    REAL["cloud API"] --> PLAN
    PLAN --> APPLY["apply"]
    APPLY --> REAL
    APPLY --> STATE
```
Like a thermostat: say the target, the tool closes the gap.

???
Your code is the desired state. The cloud API reports what exists. The state file links each block in your code to a real resource ID. The plan is the difference, and apply closes it. Running it again shows no changes.

---

<!-- layout: code -->
# A resource in HCL
```hcl
resource "aws_s3_bucket" "assets" {
  bucket = "shop-assets-${var.env}"
  tags = {
    env = var.env
  }
}

output "bucket_name" {
  value = aws_s3_bucket.assets.bucket
}
```

???
A resource has a type and a local name, and arguments from the provider's documentation. Variables like env let the same code serve staging and production. References between resources tell the tool both the value and the order to create things.

---

<!-- layout: compare -->
# Imperative versus declarative
## Imperative script
- Lists steps to run
- Second run fails or duplicates
- No preview
## Declarative IaC
- Lists the end state
- Second run: no changes
- Plan shows the diff first

???
A script that creates a bucket fails the second time because the bucket exists. A declarative file says the bucket should exist, so the second run does nothing. That idempotency is what makes frequent applies safe.

---

<!-- layout: bullets -->
# What you must know about state
- Maps each address, like `aws_s3_bucket.assets`, to a real ID
- Lose it and the tool forgets what it owns
- Contains **secrets in plain text**
- Never edit by hand; never commit to Git
- Change it with `moved` and `import` blocks

???
State is how the tool knows which real resources belong to which code. Treat it like a secret, because generated passwords land there. Use the state commands and code blocks to change it, never a text editor.

---

<!-- layout: anim -->
# Reading a plan

```anim
{
  "type": "terminal",
  "title": "terraform plan (output simplified)",
  "frames": [
    { "lines": ["$ terraform plan -out=tfplan"], "caption": "Make a plan and save it." },
    { "lines": ["$ terraform plan -out=tfplan", "  # aws_vpc_security_group_ingress_rule.https will be created", "  + resource \"aws_vpc_security_group_ingress_rule\" \"https\" {"], "caption": "Plus: a new resource." },
    { "lines": ["  # aws_security_group.web will be updated in-place", "  ~ resource \"aws_security_group\" \"web\" {", "      ~ tags = { + \"team\" = \"shop\" }"], "caption": "Tilde: an in-place update." },
    { "lines": ["  # aws_s3_bucket.assets must be replaced", "-/+ resource \"aws_s3_bucket\" \"assets\" {", "      ~ bucket = \"shop-assets\" -> \"shop-assets-prod\" # forces replacement"], "caption": "Replacement: the old bucket would be destroyed." },
    { "lines": ["Plan: 2 to add, 1 to change, 1 to destroy.", "", "Saved the plan to: tfplan"], "caption": "The summary counts the replacement as add plus destroy." }
  ]
}
```

???
Save the plan so apply runs exactly what you reviewed. A plus sign is a create and a tilde is an in-place update. The dangerous one is minus-slash-plus: renaming the bucket forces replacement. That shows up as one to destroy in the summary, which is your cue to stop.

---

<!-- layout: statement -->
# Review the plan, not just the code diff
A one-word change can destroy a database.

???
The code diff shows what you typed. The plan shows what will happen. Post the plan in the pull request, read the summary line, and protect critical resources with prevent_destroy.

---

<!-- layout: diagram -->
# Plan and apply through CI
```mermaid
sequenceDiagram
    participant Dev as Engineer
    participant CI as CI
    participant S as Remote state
    Dev->>CI: pull request
    CI->>S: lock, plan
    CI-->>Dev: plan comment
    Dev->>CI: merge
    CI->>S: lock, apply, write state
```
Only CI applies to production.

???
The pull request runs format, validate and plan, and posts the plan for review. After merge, a protected job applies. Engineers do not apply from laptops, so there is one path for change and one audit trail.

---

<!-- layout: section -->
# Sharing and reuse
Modules, remote state and locking.

???
One person with a local state file is fine for a demo. A team needs shared state that only one run can change at a time, and reusable modules so environments stay alike.

---

<!-- layout: code -->
# Remote backend with locking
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

???
State lives in a versioned, encrypted bucket that everyone and CI share. The lock file stops two runs writing at once. Older setups used a DynamoDB table for the lock; check the backend docs for your version.

---

<!-- layout: anim -->
# Why the lock matters

```anim
{
  "type": "sequence",
  "title": "Two engineers, one locked state",
  "participants": ["Ana", "Backend", "Ben"],
  "messages": [
    { "from": "Ana", "to": "Backend", "label": "acquire lock", "caption": "Ana starts an apply." },
    { "from": "Backend", "to": "Ana", "label": "granted, state v41", "caption": "She gets the lock and state 41." },
    { "from": "Ben", "to": "Backend", "label": "acquire lock", "caption": "Ben starts a plan." },
    { "from": "Backend", "to": "Ben", "label": "Error acquiring the state lock", "caption": "Ben is refused." },
    { "from": "Ana", "to": "Backend", "label": "write v42, release", "caption": "Ana writes state 42 and releases." },
    { "from": "Backend", "to": "Ben", "label": "granted, state v42", "caption": "Ben retries and sees Ana's changes." }
  ]
}
```

???
Ana takes the lock and gets state version forty-one. Ben is refused while she applies. When she writes version forty-two and releases, Ben retries and plans against current state. Without the lock, his write could have erased her record.

---

<!-- layout: bullets -->
# Modules
- A folder of `.tf` files with inputs and outputs
- Call it once per environment with different variables
- Pin versions: `version = "~> 2.1"` or `?ref=v2.1.0`
- One state per environment limits blast radius

???
Modules bundle resources that always go together, like a load balancer and its security group. Staging and production call the same module with different inputs. Separate states mean a staging mistake cannot touch production.

---

<!-- layout: diagram -->
# Drift
```mermaid
stateDiagram-v2
    [*] --> InSync
    InSync --> Drifted: console change
    Drifted --> Detected: nightly plan
    Detected --> InSync: revert, adopt or ignore
```
`plan -detailed-exitcode` returns 2 when there is a diff.

???
Drift is any change made outside the tool. It stays silent until a plan runs, so schedule one nightly and alert on exit code two. Then decide deliberately: revert it by applying, adopt it into code, or ignore that attribute because something else owns it.

---

<!-- layout: bullets -->
# Drift only covers what you manage
- A console-made rule is **not in state**, so plans never see it
- Bring it in with an `import` block
- Rename addresses safely with a `moved` block
- Limit console write access in production

???
In the worked example, a port 5432 rule open to the internet never appeared in the drift check, because Terraform did not manage it. A security scanner found it. The team imported it and tightened it in one reviewed pull request.

---

<!-- layout: compare -->
# Terraform and OpenTofu
## Terraform
- HashiCorp, Business Source License since 2023
- `terraform plan`, `terraform apply`
## OpenTofu
- Open-source fork, Linux Foundation
- `tofu plan`, `tofu apply`, same HCL
- Adds features such as state encryption

???
For everything in this lesson the two are interchangeable. Newer features have started to diverge, so check the docs for your tool and version. Do not switch tools on live state without reading the migration guide.

---

<!-- layout: quiz -->
# Unchanged code, nightly plan exits with code 2. What does it mean?
- The plan failed with an error
- Everything is in sync
- Someone changed managed infrastructure outside the tool (correct)
- The state lock is stuck

???
With detailed exit codes, zero means no changes, one means error and two means changes are present. If nobody merged code, the changes come from the real world: drift. Run a refresh-only plan to see what changed.

---

<!-- layout: recap -->
# Recap
- Code is desired state; **plan** shows the diff; **apply** closes it
- State maps code to real resources; protect it like a secret
- Read the plan summary; watch for `-/+` replacements
- Remote state with **locking**; apply only from CI
- Modules for reuse; scheduled plans catch **drift**

???
Infrastructure as code gives you review, history and repeatable environments. The cost is state that you must protect and plans that you must actually read. Next lesson we configure what runs on that infrastructure and handle its secrets.
