---
title: "Cloud fundamentals and cost"
subtitle: "Module 6: Operating in production"
---

<!-- layout: title -->
# Cloud fundamentals and cost
Linux machines behind an API, with a meter on everything.

???
In this last lesson we look at the platform under most production systems. We map cloud services to the Linux ideas from this course, lock them down with least privilege, and learn to read and cut the bill. All prices here are hypothetical.

---

<!-- layout: numbers -->
# Two surprises in one month
- **$8,000** bill against **$3,000** expected
- Dev servers, egress, NAT and old snapshots made the gap
- **1** leaked admin key, dozens of machines started by an attacker

???
The team priced production servers and nothing else. The rest of the bill came from meters they did not think about. The same month, an administrator key leaked from a repository and was abused within hours.

---

<!-- layout: diagram -->
# Every cloud service maps to something you know
```mermaid
flowchart LR
    VM["Virtual machine"] --> A["Linux host"]
    BS["Block volume"] --> B["Disk you mount"]
    OS["Object storage"] --> C["HTTP PUT and GET"]
    SG["Security group"] --> D["Stateful firewall"]
```
The cloud adds an API, a meter and someone else's data centre.

???
A VM is a Linux host on a hypervisor. A block volume is a disk you format and mount, object storage is files reached over HTTP by key, and a security group is a stateful firewall. Your debugging skills from earlier lessons still apply.

---

<!-- layout: diagram -->
# Regions, zones and subnets
```mermaid
flowchart TD
    R[Region] --> Z1["Zone A"]
    R --> Z2["Zone B"]
    Z1 --> P1["Public: load balancer"]
    Z1 --> Q1["Private: app VMs"]
    Z2 --> P2["Public: load balancer"]
    Z2 --> Q2["Private: app VMs"]
```
Only the load balancer is public; apps reach out through NAT.

???
A region holds several availability zones, separate data centres that fail independently. Spread production across at least two. Keep app machines in private subnets with no public IP, and give them outbound access through a NAT gateway.

---

<!-- layout: compare -->
# Block storage versus object storage
## Block
- A disk for one VM, in one zone
- Format, mount, edit in place
- Billed by size, even when idle
## Object
- Buckets of objects over HTTP
- No appends, renames or locks
- Cheap per GB, per-request fees

???
Block storage behaves like the disks from lesson eight. Object storage is not a filesystem; it is a huge, durable key to file store reached with HTTP. Use it for backups, logs, images and static sites, not for things that need in-place edits.

---

<!-- layout: section -->
# Identity and access
Every API call is made by someone, and allowed or denied.

???
IAM is the cloud's version of users, groups and sudo, but for the whole account. Getting it right matters more than any firewall rule.

---

<!-- layout: diagram -->
# Default deny, explicit deny wins
```mermaid
flowchart TD
    A["API call"] --> D{"Explicit deny?"}
    D -->|yes| X[Denied]
    D -->|no| AL{"Matching allow?"}
    AL -->|no| X
    AL -->|yes| OK[Allowed]
```

???
Anything not explicitly allowed is refused, and a matching deny always wins. Real providers add layers such as organisation guardrails, but each layer can only narrow access. So the job is to write allows that are as narrow as possible.

---

<!-- layout: code -->
# A least-privilege policy (AWS-style example)
```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject", "s3:PutObject"],
    "Resource": "arn:aws:s3:::shop-invoices/*"
  }]
}
```

???
This lets an invoice service read and write objects in one bucket. It cannot delete, list other buckets, start machines or change permissions. If the service is compromised, that is all the attacker gets.

---

<!-- layout: bullets -->
# IAM practices that matter most
- Start from nothing; add only needed **actions**
- **Short-lived credentials** through roles, not stored keys
- Federation for CI and workload identity for pods
- MFA and single sign-on for humans
- Separate production; **audit-log** every call

???
The leaked key in our story fails three of these. A CI job using federation has no key to leak, a narrow deploy role cannot start machines, and an alert on activity in an unused region would have fired within minutes.

---

<!-- layout: section -->
# Cost
A bill is a sum of meters.

???
Now the money. Most surprises come from a handful of meters: compute hours, data leaving the network, gateways, and resources nobody is using.

---

<!-- layout: anim -->
# One VM, four ways to pay

```anim
{
  "type": "table",
  "title": "Hypothetical prices, 730 hours a month",
  "columns": ["model", "$/hour", "$/month"],
  "frames": [
    { "rows": [["on-demand 24/7", "0.20", "146.00"]], "caption": "On-demand, always on: $146." },
    { "rows": [["on-demand 24/7", "0.20", "146.00"], ["1-year commit", "0.13", "94.90"]], "highlight": [[1, 2]], "caption": "A 1-year commitment: 35% less." },
    { "rows": [["on-demand 24/7", "0.20", "146.00"], ["1-year commit", "0.13", "94.90"], ["spot 24/7", "0.06", "43.80"]], "highlight": [[2, 2]], "caption": "Spot: cheapest, but can be reclaimed." },
    { "rows": [["on-demand 24/7", "0.20", "146.00"], ["1-year commit", "0.13", "94.90"], ["spot 24/7", "0.06", "43.80"], ["on-demand 50 h/wk", "0.20", "43.40"]], "highlight": [[3, 2]], "caption": "Switching a dev VM off at night saves as much." }
  ]
}
```

The cheapest machine is the one that is off.

???
On demand all month costs one hundred and forty six dollars at our hypothetical rate. A one year commitment cuts that by about a third, and spot cuts it by about seventy percent but can be taken back. Running a dev machine only fifty of a week's one hundred and sixty eight hours saves just as much as spot.

---

<!-- layout: compare -->
# Reserved versus spot
## Reserved or committed
- 1 or 3 years of committed use
- Paid even if unused
- For the steady base load
## Spot or preemptible
- Spare capacity, deep discount
- Reclaimed with **30 s to 2 min** warning
- For restartable batch, CI, workers

???
Commit only to the floor you are sure to run all year. Use spot for work that can stop and resume. Never put a single stateful service such as a primary database on spot.

---

<!-- layout: numbers -->
# Egress and idle resources
- **20 TB** out × **$0.09/GB** = **$1,800** a month (hypothetical)
- **168 h** a week paid for **50 h** of dev use
- **16 TB** of forgotten snapshots, billed every month

???
Data coming in is usually free, but data going out is billed per gigabyte, and often costs more than the servers. Idle dev environments, unattached disks and old snapshots keep the meter running for nothing. Tags, budgets and alerts make these visible.

---

<!-- layout: anim -->
# Cutting the bill line by line

```anim
{
  "type": "bars",
  "title": "Monthly bill (hypothetical prices)",
  "unit": "$/month",
  "max": 1900,
  "frames": [
    { "bars": [{ "label": "Prod VMs", "value": 1752 }, { "label": "Dev VMs", "value": 1460 }, { "label": "Batch VMs", "value": 1168 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "caption": "Start: $7,975 a month." },
    { "bars": [{ "label": "Prod VMs", "value": 1752 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "highlight": ["Dev VMs", "Batch VMs"], "caption": "Schedule dev; run batch on spot, only when busy." },
    { "bars": [{ "label": "Prod VMs", "value": 1139 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 135 }, { "label": "Idle storage", "value": 100 }], "highlight": ["Prod VMs", "NAT", "Idle storage"], "caption": "Commit for prod; skip the NAT; delete idle storage." },
    { "bars": [{ "label": "Prod VMs", "value": 1139 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1080 }, { "label": "NAT", "value": 135 }, { "label": "Idle storage", "value": 100 }], "highlight": ["Egress"], "caption": "Compress and cache: about $2,977 in total." }
  ]
}
```

About 63% less, with no change users can see.

???
We start at about eight thousand dollars. Scheduling dev and moving batch to spot removes most of two lines. A commitment for production, private endpoints instead of the NAT and deleting idle storage take out more, and compression and caching cut egress by forty percent, leaving about three thousand dollars.

---

<!-- layout: quiz -->
# Which workload suits spot capacity best?
- The primary database
- A nightly batch job that checkpoints and can restart (correct)
- The only load balancer
- A single VM running the payment service

???
Spot can be reclaimed with seconds to minutes of warning. Work that checkpoints and restarts loses little. A primary database or a single critical server would fail at the worst moment.

---

<!-- layout: recap -->
# Recap
- Cloud services map to **Linux** ideas you already know
- Spread across **zones**; apps in **private** subnets
- IAM: **default deny**, least privilege, short-lived credentials
- Buy compute wisely: on-demand, **committed**, **spot**, or off
- Watch **egress**, NAT and **idle** resources; tag and budget

???
That completes the module and the course. You can now take an app from a shell prompt to a monitored, secured, cost-aware production system. The capstone project puts it all together.
