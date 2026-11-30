---
title: "Cloud fundamentals and cost"
slug: "30-cloud-fundamentals-and-cost"
number: 30
module: "production"
summary: "The cloud is rented Linux machines, disks and networks behind an API: map each service to what you already know, lock it down with least-privilege identity, and keep the bill in check by watching egress, idle resources and how you buy capacity."
objectives:
  - "Map cloud compute, storage and networking services to the Linux concepts beneath them"
  - "Apply least-privilege identity and access with roles and short-lived credentials"
  - "Estimate a cloud bill and cut cost with commitments, spot capacity, scheduling and cleanup"
prerequisites: ["10-linux-networking", "24-infrastructure-as-code"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "NIST SP 800-145: The NIST Definition of Cloud Computing"
    url: "https://csrc.nist.gov/pubs/sp/800/145/final"
  - title: "AWS: Shared Responsibility Model"
    url: "https://aws.amazon.com/compliance/shared-responsibility-model/"
  - title: "AWS IAM User Guide: Security best practices in IAM"
    url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html"
  - title: "Google Cloud: IAM overview"
    url: "https://docs.cloud.google.com/iam/docs/overview"
  - title: "AWS Well-Architected Framework: Cost Optimization Pillar"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/framework/cost-optimization.html"
---

## Why this matters

A small company moves its app to a cloud provider. The first month's bill is about $8,000. The team expected $3,000, because they priced the production servers and nothing else. When they open the bill, the extra money is spread across lines they never thought about: development servers running all weekend, data transferred out to users, traffic through a network gateway, and disks and snapshots left over from experiments.

The same month, a developer pastes an access key into a public repository by mistake. The key belongs to a user with administrator rights, because that was the quickest way to make a deploy script work. Within hours someone has used it to start dozens of large machines in a region the company never uses.

Both problems come from treating the cloud as magic. It is not. It is Linux machines, disks and networks, like everything in this course, rented by the hour and controlled through an API. Once you see it that way, you can secure it with the same least-privilege thinking from lesson 4 and price it with arithmetic.

All prices in this lesson are **hypothetical**, chosen to make the arithmetic easy. Real prices vary by provider, region and month; check your provider's pricing pages.

## Mental model

NIST defines cloud computing by a few characteristics: on-demand self-service, broad network access, pooled resources, rapid elasticity, and **measured service**, meaning you pay for what you use. Put simply: **an API in front of someone else's data centre, with a meter on every resource.**

Every cloud service you meet maps to something you already know:

```mermaid
flowchart LR
    VM["Virtual machine"] --> L1["A Linux host on a hypervisor (lesson 1)"]
    BS["Block storage volume"] --> L2["A disk device you format and mount (lesson 8)"]
    OS["Object storage"] --> L3["HTTP PUT and GET of files by key (lesson 12)"]
    VPC["Virtual network and subnets"] --> L4["IP ranges, routes and interfaces (lesson 10)"]
    SG["Security group"] --> L5["A stateful firewall (lesson 14)"]
    LB["Managed load balancer"] --> L6["A reverse proxy (lesson 13)"]
```

Notice that nothing on the right is new. The cloud adds an API, a meter and someone else doing the physical work. Your debugging skills still apply: a slow VM is diagnosed with `vmstat` and `iostat` like any other Linux machine.

The meter is the part people forget. On your own hardware, an idle server costs nothing extra. In the cloud, every running machine, every allocated disk and every gigabyte leaving the network is billed, whether or not it is useful.

## The building blocks

### Regions and zones

A **region** is a geographic area with its own set of data centres, such as one city or metropolitan area. A region contains several **availability zones**: separate data centres with independent power, cooling and networking, connected by fast links. Zones fail independently, so spreading replicas across 2 or 3 zones survives the loss of one building. Regions fail independently too, but running in several regions is much more complex (the disaster recovery case study covers this).

```mermaid
flowchart TD
    R["Region"] --> Z1["Zone A"]
    R --> Z2["Zone B"]
    Z1 --> PUB1["Public subnet: load balancer"]
    Z1 --> PRI1["Private subnet: app VMs"]
    Z2 --> PUB2["Public subnet: load balancer"]
    Z2 --> PRI2["Private subnet: app VMs"]
    PRI1 --> NAT["NAT gateway: outbound only"]
    PRI2 --> NAT
```

Notice the split. Only the load balancer sits in a **public subnet** with a route to the internet. The app machines sit in **private subnets** with no public IP; they reach the internet for updates through a **NAT gateway**, which allows outbound connections only. This is the same idea as putting a reverse proxy in front of an app on one server, scaled out.

### Compute

| Service model | You manage | Provider manages | Example in this course |
|---|---|---|---|
| Virtual machines (IaaS) | OS, patches, runtime, app | Hardware, hypervisor, data centre | Lessons 7 to 15 on one server |
| Managed Kubernetes or containers | Images, manifests, often nodes | Control plane, sometimes nodes | Lessons 26 and 27 |
| Functions (serverless) | Code and its configuration | Everything that runs it | Short, event-driven jobs |
| Managed databases (PaaS) | Schema, queries, sizing | Install, patching, backups, failover | Replaces running your own database |

Moving down the table, you manage less and pay more per unit of work, but less of your time goes to operations. This is the **shared responsibility model**: the provider secures the infrastructure; you secure what you put on it. With a VM, OS patches are your job. With a managed database, they are not, but the database's access rules and data still are.

VMs come in **instance types**: fixed combinations of vCPUs and memory. A vCPU is usually one hardware thread, not one physical core. Pick the type from measurements (lesson 9), not guesses.

### Storage

| Type | What it looks like | Linux analogue | Good for | Watch out for |
|---|---|---|---|---|
| Block | A disk attached to one VM, usually in one zone | `/dev/nvme1n1` you format with ext4 or XFS | Databases, OS disks | Billed by size allocated, even when the VM is stopped |
| File | A shared network filesystem | An NFS mount | Shared files across VMs | Latency higher than block |
| Object | Files (objects) in buckets, reached over HTTP by key | No direct analogue; not POSIX | Backups, images, logs, static sites | No in-place edits or renames; per-request charges |

Object storage is the one to understand well. It is effectively unlimited, very durable, cheap per gigabyte, and reached with HTTP `PUT` and `GET`. It is not a filesystem: you cannot append to an object or lock it, and listing millions of keys is slow. Most providers offer cheaper **storage classes** for rarely read data, with retrieval fees and minimum durations. Lifecycle rules can move or delete objects automatically after a number of days.

### Networking

A **virtual network** (called a VPC on several providers) is your private IP range, split into subnets, with route tables you control. **Security groups** are stateful firewalls attached to machines or interfaces: allow inbound 443 to the load balancer, allow 8080 to the app only from the load balancer's group, allow nothing else. Lesson 14's rule, open only what is needed, applies directly.

## Identity and access: least privilege

On a single Linux server, permissions are users, groups and `sudo`. In the cloud, **identity and access management (IAM)** plays the same role for the whole account: every API call is made by some identity, and is allowed or denied by policies.

The pieces have similar names across providers:

- **Principal**: who is calling. A human user, a group, a **role** that can be assumed, or a **service account** used by software.
- **Policy**: a document listing which **actions** are allowed (or denied) on which **resources**, optionally under **conditions** such as source network or time.
- **Default deny**: anything not explicitly allowed is refused.

Here is an AWS-style policy, as one concrete example, that lets an invoice service read and write objects in one bucket and nothing else:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::shop-invoices/*"
    }
  ]
}
```

It cannot delete objects, list other buckets, start machines or change IAM. If the service is compromised, the attacker gets exactly that much.

```mermaid
flowchart TD
    A["API call: action on resource"] --> D{"Any explicit deny matches?"}
    D -->|yes| X[Denied]
    D -->|no| AL{"Any allow matches?"}
    AL -->|no| X
    AL -->|yes| OK[Allowed]
```

Notice that there is no path to "allowed" without a matching allow, and a matching deny always wins. This is the common evaluation shape; real providers add layers such as organisation-wide guardrails and resource policies, but each layer can only narrow access.

### Practices that matter most

1. **Grant the least privilege that works.** Start from nothing and add the specific actions a job needs. Providers offer tools that report which permissions a role actually used, so you can trim the rest.
2. **Prefer short-lived credentials.** Software should assume a role and get temporary credentials that expire in minutes or hours, not hold a long-lived access key. A VM, a Kubernetes pod (through workload identity) or a CI job (through OpenID Connect federation) can all get credentials this way with no secret stored anywhere.
3. **Protect humans.** Require multi-factor authentication. Log in through single sign-on. Lock away the account's root or owner credentials and use them almost never.
4. **Separate environments.** Put production in its own account or project, so a mistake in development cannot touch it, and permissions can differ.
5. **Log every API call** with the provider's audit log, and alert on unusual actions such as creating access keys or using a new region.

The leaked-key incident from the opening fails at points 1, 2 and 5. A CI job using federation would have had no key to leak. A deploy role limited to updating one service could not start machines. And an alert on activity in an unused region would have fired within minutes.

## Cost: where the money goes

A cloud bill is a sum of meters. A few of them cause most surprises.

### Paying for compute

Hypothetical prices for one VM with 4 vCPUs and 16 GiB of memory, running a full month of 730 hours:

```anim
{
  "type": "table",
  "title": "One VM, four ways to pay (hypothetical prices)",
  "columns": ["model", "$/hour", "hours", "$/month"],
  "frames": [
    { "rows": [["on-demand, 24/7", "0.20", "730", "146.00"]], "caption": "On-demand, always on: 0.20 × 730 = $146 a month." },
    { "rows": [["on-demand, 24/7", "0.20", "730", "146.00"], ["1-year commitment", "0.13", "730", "94.90"]], "highlight": [[1, 3]], "caption": "Commit to a year of use for a lower rate: $94.90, 35% less." },
    { "rows": [["on-demand, 24/7", "0.20", "730", "146.00"], ["1-year commitment", "0.13", "730", "94.90"], ["spot, 24/7", "0.06", "730", "43.80"]], "highlight": [[2, 3]], "caption": "Spot capacity is cheaper still, but can be taken back at short notice." },
    { "rows": [["on-demand, 24/7", "0.20", "730", "146.00"], ["1-year commitment", "0.13", "730", "94.90"], ["spot, 24/7", "0.06", "730", "43.80"], ["on-demand, 50 h/week", "0.20", "217", "43.40"]], "highlight": [[3, 3]], "caption": "Turning a dev VM off outside working hours saves as much as spot." }
  ]
}
```

Notice the last row. The cheapest machine is the one that is off. A week has 168 hours; a working week of 10 hours a day for 5 days is 50. A development server that runs only then costs 50 / 168 ≈ 30% of one that never stops.

The three purchase models:

- **On-demand**: pay by the second or hour, no commitment. Highest rate, full flexibility.
- **Reserved or committed use**: you commit to a level of usage for 1 or 3 years in return for a discount. Good for the steady base load you are sure to run. Unused commitment is still paid for.
- **Spot (also called preemptible)**: the provider's spare capacity at a large discount. The provider can reclaim it with a short warning, from about 30 seconds to 2 minutes depending on the provider. Good for work that can stop and resume: batch jobs, CI runners, stateless workers behind a queue, extra Kubernetes nodes. Bad for a single database.

### Egress: data leaving

Providers typically do not charge for data coming **in**, but do charge for data going **out** to the internet, per gigabyte. Many also charge for data between zones or regions, and for data processed by gateways such as NAT.

With a hypothetical $0.09 per GB, serving 20 TB a month costs 20,000 × $0.09 = $1,800. That is often more than the servers producing it. Ways to reduce it:

- Compress responses and set cache headers, so browsers and caches do not fetch the same bytes again.
- Serve large static files from a CDN, whose per-GB rates are often lower and which absorbs repeated downloads.
- Keep chatty services in the same zone where availability allows, and avoid sending data across regions by accident.
- Reach the provider's own services (object storage, container registry) through private endpoints instead of through a NAT gateway, where your provider offers them.

### Idle and forgotten resources

The meter keeps running on things nobody uses:

- **Unattached disks** left after a VM was deleted, billed by size.
- **Old snapshots** taken before every change and never cleaned up.
- **Idle load balancers and public IP addresses** from finished experiments.
- **Oversized machines**: a VM that averages 8% CPU could be half the size.
- **Development environments running 168 hours a week** for 50 hours of use.

The defence is visibility. **Tag** every resource with an owner and environment, so every cost line has a name next to it. Set **budgets with alerts** at, for example, 50%, 80% and 100% of the expected monthly spend. Create resources through infrastructure as code (lesson 24), so anything not in code is suspect. And review the bill monthly, sorted by largest change.

## Worked example

Back to the company with the surprise bill. Their monthly costs, with the hypothetical prices above ($0.20 per VM-hour on demand, $0.09 per GB egress, $0.045 per GB through NAT, $0.08 per GB-month for disks, $0.05 per GB-month for snapshots):

| Line | Calculation | $/month |
|---|---|---|
| Production VMs | 12 × $146 | 1,752 |
| Dev and staging VMs | 10 × $146, always on | 1,460 |
| Batch workers | 8 × $146, always on, busy 6 h a day | 1,168 |
| Internet egress | 20,000 GB × $0.09 | 1,800 |
| NAT processing | 15,000 GB × $0.045 | 675 |
| Idle storage | 4,000 GB unattached × $0.08 + 16,000 GB snapshots × $0.05 | 1,120 |
| **Total** | | **7,975** |

Now apply the ideas one at a time.

1. **Dev and staging on a schedule.** Run 50 h a week instead of 168: $1,460 × 50 / 168 ≈ **$435**.
2. **Batch workers on spot, only while working.** The jobs are restartable, so 8 VMs at $0.06 for 6 h × 30.4 days ≈ 182.5 h: 8 × 0.06 × 182.5 ≈ **$88**.
3. **Commit for production's steady base.** Production runs all 12 VMs all month, so a 1-year commitment fits: 12 × $94.90 ≈ **$1,139**.
4. **Delete idle storage.** Remove the unattached disks and keep 30 days of snapshots, 2,000 GB: 2,000 × $0.05 = **$100**.
5. **Route provider traffic around the NAT gateway.** 12 TB of the 15 TB was image pulls and object storage traffic, now through private endpoints (hypothetically free here; some providers charge for them): 3,000 × $0.045 = **$135**.
6. **Compress and cache.** Compression and cache headers cut egress by 40%: 12,000 × $0.09 = **$1,080**.

```anim
{
  "type": "bars",
  "title": "Monthly bill by line (hypothetical prices)",
  "unit": "$/month",
  "max": 1900,
  "frames": [
    { "bars": [{ "label": "Prod VMs", "value": 1752 }, { "label": "Dev VMs", "value": 1460 }, { "label": "Batch VMs", "value": 1168 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "caption": "The starting bill: $7,975, spread over six lines." },
    { "bars": [{ "label": "Prod VMs", "value": 1752 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 1168 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "highlight": ["Dev VMs"], "caption": "Dev and staging run 50 of 168 hours a week." },
    { "bars": [{ "label": "Prod VMs", "value": 1752 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "highlight": ["Batch VMs"], "caption": "Batch moves to spot and runs only 6 hours a day." },
    { "bars": [{ "label": "Prod VMs", "value": 1139 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 675 }, { "label": "Idle storage", "value": 1120 }], "highlight": ["Prod VMs"], "caption": "A 1-year commitment covers production's steady base." },
    { "bars": [{ "label": "Prod VMs", "value": 1139 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1800 }, { "label": "NAT", "value": 135 }, { "label": "Idle storage", "value": 100 }], "highlight": ["NAT", "Idle storage"], "caption": "Idle disks and snapshots go; provider traffic skips the NAT." },
    { "bars": [{ "label": "Prod VMs", "value": 1139 }, { "label": "Dev VMs", "value": 435 }, { "label": "Batch VMs", "value": 88 }, { "label": "Egress", "value": 1080 }, { "label": "NAT", "value": 135 }, { "label": "Idle storage", "value": 100 }], "highlight": ["Egress"], "caption": "Compression and caching cut egress by 40%: total about $2,977." }
  ]
}
```

Notice that egress is now the largest line. That is common once compute is tuned, and it is why architecture decisions (where data lives, what crosses zones and regions) are cost decisions.

The new total is 1,139 + 435 + 88 + 1,080 + 135 + 100 ≈ **$2,977**, about 63% less, with no change to what users see. The risks taken on: a 1-year commitment that must be used, batch jobs that must tolerate interruption, and dev environments that are off at night.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| On-demand | No commitment, full flexibility | Highest rate | New or spiky workloads you cannot predict |
| Reserved or committed use | Large discount on steady use | Paid even if unused; locks size or family for 1 to 3 years | A base load you are sure will run all year |
| Spot or preemptible | Deepest discount | Can be reclaimed with seconds to minutes of warning | Restartable batch, CI, stateless workers |
| Managed services | Less operations work; patching and backups done | Higher unit price; less control; lock-in | Small teams; undifferentiated work like databases |
| Self-managed on VMs | Lower unit price, full control | Your time for patching, backups, failover | Large scale, or needs a managed service cannot meet |
| Multi-zone | Survives a data centre failure | Cross-zone traffic charges; more instances | Anything production |

Failure modes:

- **Leaked long-lived keys with broad rights.** An attacker runs up a bill or steals data within hours. Use federation and roles, least privilege and alerts on new regions or new keys.
- **Public buckets by mistake.** Object storage set to public read exposes everything in it. Block public access at the account level and allow it only where intended.
- **Commitments for workloads that shrink.** A 3-year commitment for a service retired after 1 year is 2 years of paying for nothing. Commit only to the steady floor.
- **Spot for stateful work.** A database on spot loses its machine at the worst moment. Keep stateful services on on-demand or committed capacity.
- **Surprise bills.** No budget alerts, no tags, no owner. Set budgets and alerts on day one.

## Common mistakes

- **Using an admin user for automation:** a leaked key gives full control of the account. Give each job a role with only the actions it needs, and use short-lived credentials.
- **Pricing only the servers:** egress, NAT, storage and load balancers can match the compute bill. Estimate every meter before you build.
- **Leaving development running 24/7:** you pay for 168 hours to use 50. Schedule non-production environments off outside working hours.
- **Putting app servers in public subnets:** every machine becomes an internet target. Keep only load balancers public and route outbound through NAT.
- **Treating object storage as a filesystem:** appends, renames and locks do not work as expected, and per-request charges add up. Use block or file storage for those patterns.
- **No tags or budgets:** nobody owns a cost line, so nobody fixes it. Tag owner and environment on every resource and set budget alerts.

## In an interview

Expect "How would you design a secure network for a web app in the cloud?", "How do you give a service access to a storage bucket?", or "Our cloud bill doubled; where do you look?"

A strong answer covers: regions and zones and spreading across zones; public subnets only for load balancers, private subnets for apps, NAT for outbound; security groups allowing only needed ports from known sources; roles with least privilege and short-lived credentials rather than keys; audit logs; and for cost, the main meters (compute hours, egress, storage, idle resources), purchase models, scheduling, tagging and budgets.

Likely follow-ups:

- **"How does a pod get cloud credentials without a stored key?"** Workload identity: the pod's Kubernetes service account is mapped to a cloud role, and the pod exchanges a signed token for short-lived credentials.
- **"When would you not use spot?"** For stateful or latency-critical services that cannot tolerate sudden loss, such as a primary database, unless there is a fast, tested failover.
- **"Why might egress dominate a bill?"** Per-GB charges on large outbound volumes, cross-zone or cross-region traffic, and NAT processing; fix with caching, compression, CDNs, private endpoints and placement.

## Practice

1. With the hypothetical prices above, a team runs 6 staging VMs on demand all month. How much would they save by running them only 12 hours a day on weekdays (about 22 working days)?

> [!TIP]
> **Answer:** Always on: 6 × $146 = $876. Scheduled: 6 × $0.20 × 12 h × 22 days = $316.80. Saving: about $559 a month, roughly 64%.

2. A CI pipeline stores a cloud access key with administrator rights as a secret, to push images and update one service. List three changes that reduce the risk.

> [!TIP]
> **Answer:** Use OpenID Connect federation so the pipeline gets short-lived credentials and no key exists. Give the assumed role only the actions needed, such as pushing to one image repository and updating one service. Turn on audit logging with alerts for unusual actions, such as key creation or activity in unused regions.

3. A service in zone A reads 50 TB a month from a database replica in zone B. With a hypothetical cross-zone charge of $0.01 per GB in each direction, what does that traffic cost, and what could you change?

> [!TIP]
> **Answer:** 50,000 GB × $0.01 = $500 a month, counting only the direction the data flows. Read from a replica in the same zone when one is available, cache hot data locally, or reduce the data read per request. Keep the cross-zone design where it protects availability.

## Recap

- The cloud is Linux machines, disks and networks behind an API, with a meter on everything.
- Regions contain independent zones; spread production across zones. Keep apps in private subnets behind public load balancers.
- Block storage is a disk, object storage is HTTP by key, file storage is a network filesystem.
- IAM is default deny: grant least privilege to roles, use short-lived credentials and federation, protect humans with MFA, and log every call.
- Compute cost depends on how you buy it: on-demand, committed or spot, and on whether it is switched off when idle.
- Egress, NAT, idle disks, snapshots and forgotten load balancers are the usual surprises. Tag everything and set budget alerts.

## Further reading

- [NIST SP 800-145: The NIST Definition of Cloud Computing](https://csrc.nist.gov/pubs/sp/800/145/final): the short, standard definition of cloud characteristics and service models.
- [AWS: Shared Responsibility Model](https://aws.amazon.com/compliance/shared-responsibility-model/): one provider's statement of what it secures and what you secure.
- [AWS IAM User Guide: Security best practices in IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html): least privilege, temporary credentials, MFA and federation, as one example provider.
- [Google Cloud: IAM overview](https://docs.cloud.google.com/iam/docs/overview): principals, roles and policies in another provider's model.
- [AWS Well-Architected Framework: Cost Optimization Pillar](https://docs.aws.amazon.com/wellarchitected/latest/framework/cost-optimization.html): a structured approach to cost awareness, pricing models and cleanup.
