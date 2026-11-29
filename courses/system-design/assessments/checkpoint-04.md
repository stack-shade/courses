---
title: "Checkpoint 4: Architecture mastery"
slug: checkpoint-04
order: 4
stage: D
summary: "Test whether you can scope an open prompt, size and cost a system, compare candidate architectures, design contracts and data flows, plan safe change and defend decisions in a review."
status: draft
covers:
  - 23-scoping-open-ended-problems
  - 24-capacity-and-cost-modeling
  - 25-comparing-architectures
  - 26-designing-apis-schemas-and-data-flows
  - 27-security-operations-and-migrations
  - 28-architecture-reviews-and-adrs
lastReviewed: 2026-11-29
---

# Checkpoint 4: Architecture mastery

## How to use this checkpoint

This checkpoint covers Stage D, lessons 23 to 28. Take it after [lesson 28](../lessons/28-architecture-reviews-and-adrs.md) and before you submit the [capstone](../projects/capstone/README.md).

- Set aside about 90 minutes. The design exercise is longer than in earlier checkpoints because Stage D is about combining skills.
- Do the multiple-choice and short-answer parts closed-book, with a calculator.
- All prices in this checkpoint are **hypothetical teaching prices**, not quotes from any vendor. Use them as given.
- Commit to an answer before you open a `<details>` block.
- Give the design exercise 45 minutes and treat it as a rehearsal for the capstone design document.

## Multiple choice

**1.** An interviewer says, "Design a ride-sharing app." What should you do in the first five minutes?

- A. Draw the microservices you would build.
- B. Ask clarifying questions about users, core journeys, scale, regions and which features are in scope, then write down the agreed requirements and success metrics.
- C. Pick a database and explain why it is the best one.
- D. Start estimating storage for every possible feature.

<details><summary>Answer</summary>

**B.** An open prompt hides many products. "Ride-sharing" could mean matching only, or matching plus payments, ratings, surge pricing and driver onboarding. Scoping first lets you spend the remaining time deeply on what matters, and the written brief becomes the yardstick for every later decision. A, C and D commit to solutions before you know the problem. See [lesson 23](../lessons/23-scoping-open-ended-problems.md).

</details>

**2.** Which item belongs in an "out of scope" list for a first version of a food-ordering design?

- A. Customers can place an order.
- B. Restaurants can accept or reject an order.
- C. Loyalty points and referral rewards.
- D. Orders must not be charged twice.

<details><summary>Answer</summary>

**C.** Loyalty features are real but not needed to prove the core journey (browse, order, pay, fulfil). Naming them as out of scope stops them from creeping in and tells reviewers you considered them. A and B are core journeys. D is a correctness requirement that can never be out of scope for payments. See [lesson 23](../lessons/23-scoping-open-ended-problems.md).

</details>

**3.** Peak load is 12,000 requests/s. Load tests show one instance handles 800 requests/s before latency degrades. You target 60% utilization. How many instances do you need before adding failure headroom?

- A. 15
- B. 20
- C. 25
- D. 40

<details><summary>Answer</summary>

**C.** Usable throughput per instance = 800 × 0.6 = 480 requests/s. Instances = 12,000 ÷ 480 = 25. A ignores the utilization target. The next step is headroom for failure: if the 25 instances must survive the loss of one of 3 availability zones, the remaining 2 zones must carry 25 instances' worth, so you need 13 per zone, 39 in total. See [lesson 24](../lessons/24-capacity-and-cost-modeling.md).

</details>

**4.** A cost model shows compute at $18,000/month, storage at $4,000/month and egress at $31,000/month (hypothetical prices). Traffic is forecast to double. Which action will a sensitivity analysis most likely point to first?

- A. Buying faster disks
- B. Reducing bytes sent per request or moving delivery behind a cache or CDN, because egress dominates and scales with traffic
- C. Rewriting the service in a faster language
- D. Deleting old logs

<details><summary>Answer</summary>

**B.** Egress is 31,000 ÷ 53,000 ≈ 58% of the bill and grows linearly with traffic. A 10% change in bytes per request moves the bill by about $3,100/month, more than a 10% change in any other line. Sensitivity analysis means varying each input and seeing which one moves the total most. Spend effort where the model is most sensitive. See [lesson 24](../lessons/24-capacity-and-cost-modeling.md).

</details>

**5.** A decision matrix has weights cost 0.40, operational simplicity 0.35 and latency 0.25. Design X scores 4, 3 and 5. Design Y scores 5, 4 and 3 (scale 1 to 5). Which design scores higher?

- A. X, 3.90 against 4.15
- B. Y, 4.15 against 3.90
- C. They tie at 4.00.
- D. X, because it has the best latency score.

<details><summary>Answer</summary>

**B.** X = 0.40 × 4 + 0.35 × 3 + 0.25 × 5 = 1.60 + 1.05 + 1.25 = 3.90. Y = 0.40 × 5 + 0.35 × 4 + 0.25 × 3 = 2.00 + 1.40 + 0.75 = 4.15. The useful follow-up is a robustness check: how much would the latency weight have to rise before X wins? Also check any must-have constraint, such as a latency SLO, as a pass/fail gate before scoring. A weighted score never rescues a design that fails a hard requirement. See [lesson 25](../lessons/25-comparing-architectures.md).

</details>

**6.** Which decision is the clearest one-way door?

- A. Changing a cache TTL from 60 s to 300 s
- B. Choosing the public identifier format that external partners will store in their own databases
- C. Switching a feature flag on for 5% of users
- D. Changing the number of worker processes per instance

<details><summary>Answer</summary>

**B.** Once partners persist your IDs, changing the format requires a coordinated migration with parties you do not control, so it is very costly to reverse. A, C and D are two-way doors: cheap to try and cheap to undo, so decide them quickly and measure. Spend review time in proportion to irreversibility. See [lesson 25](../lessons/25-comparing-architectures.md).

</details>

**7.** You are designing a table in a key-value or wide-column store. What should drive the choice of partition key and sort key?

- A. The shape of the entities in your class diagram
- B. The list of access patterns: which queries run, how often and with which filters and orderings
- C. Alphabetical order of attribute names
- D. Whichever field is unique

<details><summary>Answer</summary>

**B.** These stores serve efficient queries only along their keys. You list access patterns first, for example "get a user's orders, newest first, 20 at a time", then choose keys so each hot pattern is a single-partition range read: partition key `user_id`, sort key `created_at#order_id`. A unique field that does not match any query, as in D, produces scans. Also check that the partition key spreads load evenly. See [lesson 26](../lessons/26-designing-apis-schemas-and-data-flows.md).

</details>

**8.** You must rename column `fullname` to `display_name` on a busy table with no downtime. Which order is correct for an expand/contract migration?

- A. Rename the column, then deploy code that uses the new name.
- B. Add `display_name`; deploy code that writes both; backfill old rows; switch reads to `display_name`; stop writing `fullname`; drop `fullname` later.
- C. Drop `fullname`, then add `display_name`.
- D. Deploy code that reads `display_name` first, then add the column.

<details><summary>Answer</summary>

**B.** Each step keeps old and new code versions working at the same time, which is what a rolling deploy needs. Each step can also be rolled back on its own until the final drop. A breaks every running instance of the old code the moment the rename lands. C loses data. D makes new code fail until the column exists. See [lesson 27](../lessons/27-security-operations-and-migrations.md).

</details>

**9.** What is the key difference between a canary release and a blue/green deployment?

- A. Canary releases do not need monitoring.
- B. A canary sends a small, growing share of real traffic to the new version and compares its metrics with the old version. Blue/green runs two full environments and switches all traffic at once, with instant switch-back.
- C. Blue/green is only for databases.
- D. They are the same thing.

<details><summary>Answer</summary>

**B.** A canary limits the blast radius of a bad release to the canary share (for example 1%, then 10%, then 50%) and relies on automated comparison of error rate and latency. Blue/green gives fast, complete rollback but exposes all users at once and doubles capacity during the switch. Feature flags add a third lever: deploy code dark and release behaviour separately. See [lesson 27](../lessons/27-security-operations-and-migrations.md).

</details>

**10.** Six months after an ADR chose a message queue, the team replaces it with a log-based stream. What should happen to the original ADR?

- A. Edit it to say "stream" so the record is current.
- B. Delete it.
- C. Leave its content unchanged, mark its status "Superseded by ADR-0019", and write ADR-0019 with the new context, decision and consequences.
- D. Nothing; ADRs are only for the first version of a system.

<details><summary>Answer</summary>

**C.** ADRs are an append-only log of decisions. Keeping the original shows what the team knew and why the first choice was reasonable at the time, which is exactly what a future reader needs. Editing or deleting it destroys that history. See [lesson 28](../lessons/28-architecture-reviews-and-adrs.md).

</details>

## Short answer

**1.** A service stores 4 TB of logical data. Indexes add 30%. The database keeps 3 replicas. Backups keep 7 daily snapshots, where the first is a full copy of the logical data plus indexes and each later one adds 5% of that size in changes. Data grows 10% per month, and you want 6 months of runway. Estimate total provisioned storage.

<details><summary>Answer</summary>

Data plus indexes = 4 TB × 1.3 = 5.2 TB. Replicated = 5.2 × 3 = 15.6 TB. Backups = 5.2 + 6 × 0.05 × 5.2 = 5.2 + 1.56 = 6.76 TB. Total today ≈ 15.6 + 6.76 = 22.36 TB. Growth over 6 months = 1.1^6 ≈ 1.77, so ≈ 22.36 × 1.77 ≈ 39.6 TB. A careful answer also keeps free space for compaction or vacuum (for example, never above 70% full), so it provisions about 39.6 ÷ 0.7 ≈ 57 TB, or plans to grow volumes on a schedule. The skill being tested is stacking each multiplier explicitly instead of guessing. See [lesson 24](../lessons/24-capacity-and-cost-modeling.md).

</details>

**2.** A download service serves 10 million downloads per month at 25 MB each. Hypothetical prices: origin egress to the internet $0.05/GB, CDN delivery $0.02/GB, origin-to-CDN transfer $0.05/GB. Compare the monthly egress cost of serving from origin directly against a CDN with a 90% hit ratio.

<details><summary>Answer</summary>

Volume = 10,000,000 × 25 MB = 250,000,000 MB = 250,000 GB (250 TB). Direct from origin: 250,000 GB × $0.05 = $12,500/month. With a CDN: all 250,000 GB are delivered by the CDN at $0.02 = $5,000, and the 10% misses are fetched from origin, 25,000 GB × $0.05 = $1,250. Total = $6,250/month, about half. Sensitivity: each 1-point change in hit ratio moves origin transfer by 2,500 GB, or $125/month. A good answer also notes the CDN's other benefits (latency, origin load) and that real price sheets have tiers and regional differences that the model would need. See [lesson 24](../lessons/24-capacity-and-cost-modeling.md).

</details>

**3.** What is "résumé-driven design", how do you spot it in a review and what question exposes it?

<details><summary>Answer</summary>

It is choosing a technology because it is new, fashionable or good for the engineer's career, rather than because the requirements need it. Signs: the design adds components (a service mesh, a stream processor, a graph database) whose stated benefit does not match any listed requirement; no simpler alternative was considered; the team has no operating experience with the tool. The exposing question is "Which requirement fails if we use the boring option we already run?" If nobody can name one with numbers, the simpler option wins. See [lesson 25](../lessons/25-comparing-architectures.md).

</details>

**4.** In an order system, placing an order must reserve stock and charge a card, while sending a confirmation email and updating search can happen later. Describe the sync and async paths and where the consistency boundary sits.

<details><summary>Answer</summary>

Synchronous path: the API validates the request, reserves stock and records the order with a payment intent in one transaction in the order service's database, calls the payment provider with an idempotency key, and returns `201` or a clear failure. That is the consistency boundary. Inside it, stock and order state must be strongly consistent, because overselling or double charging is a correctness bug. In the same transaction, the service writes an `OrderPlaced` event to an outbox. Asynchronous path: a relay publishes the event, and independent consumers send the email, update the search index and feed analytics, each idempotent and retryable. Outside the boundary, eventual consistency (seconds) is acceptable. The user-facing response does not wait for those consumers, so their failures cannot fail an order. See [lesson 26](../lessons/26-designing-apis-schemas-and-data-flows.md).

</details>

**5.** In a design review, a senior engineer says your cache will not reach the 95% hit ratio you assumed. You have no production data yet. How do you respond?

<details><summary>Answer</summary>

Treat it as a valid challenge to an assumption, not an attack. State the basis for 95% (for example, access logs from a similar feature showing that 5% of keys get 90% of reads). Then show the sensitivity: at 80% hit ratio, database load rises from 5% to 20% of reads, a 4× increase. Say whether the design still meets its SLO at that load and what it costs. If it does not, propose a cheap experiment, such as replaying a day of access logs through a simulated cache. Record the assumption and the decision in the design doc, and add a hit-ratio alert with a fallback plan. Defending with evidence means stating assumptions, quantifying the impact of being wrong and committing to a way to find out. See [lesson 28](../lessons/28-architecture-reviews-and-adrs.md).

</details>

## Design exercise

**Prompt: expense reporting for small companies.** A SaaS company wants an expense product. Employees photograph receipts and submit expenses; managers approve; finance exports approved expenses to accounting software monthly. The sales team says, "We will have 5,000 customer companies in year one, averaging 40 employees each."

In 45 minutes, write a short design document that contains:

1. **Scope.** Five clarifying questions you would ask, the assumptions you will use if unanswered, three in-scope journeys, two explicit out-of-scope items and two success metrics.
2. **Capacity and cost.** Peak request rate, receipt storage per year and a monthly cost table using these hypothetical prices: app instance $100/month (handles 200 requests/s at 60% target utilization), managed database $1,500/month, object storage $0.02/GB-month, egress $0.05/GB.
3. **Two candidate architectures** (for example a modular monolith and a set of services with an event bus) compared in a weighted decision matrix, with a recommendation.
4. **API and data model** for submitting and approving an expense, including the tenant boundary.
5. **Operations.** A threat model with three threats and mitigations, the deployment strategy and a migration plan for adding a `currency` column to existing expenses.
6. **One ADR** in context, decision and consequences format for the most important one-way door in your design.

<details><summary>Answer</summary>

**Model outline.**

*Scope.* Questions: Which countries and currencies? Is OCR of receipts required at launch? Which accounting systems must exports support? What approval chains exist (one manager, or multi-level)? What are the retention and audit requirements? Assumptions if unanswered: one country at launch with multi-currency planned; OCR is out of scope (manual entry); CSV export first; single-level approval; 7-year retention for receipts. In scope: submit expense with receipt; manager approves or rejects; finance exports approved expenses by month. Out of scope: corporate cards and card-feed import; reimbursement payouts. Success metrics: median time from submission to approval under 48 hours; month-end export completes without manual fixes for 99% of companies.

*Capacity.* Users = 5,000 × 40 = 200,000. Assume 10 expenses per employee per month: 2,000,000 expenses/month ≈ 0.77 submissions/s average. Assume 30 API requests per expense lifecycle (views, edits, approvals) plus 20 requests per user per working day of browsing: (2,000,000 × 30 + 200,000 × 20 × 22) ÷ (22 days × 8 h × 3,600 s) ≈ (60,000,000 + 88,000,000) ÷ 633,600 s ≈ 234 requests/s during business hours. Month-end peak at 3× ≈ 700 requests/s. Instances = 700 ÷ (200 × 0.6) ≈ 5.8, so 6, plus N+1 = 7, or 9 to survive the loss of one of 3 zones (3 per zone).

Receipts: 2,000,000 × 1 receipt × 1 MB (compressed photo) = 2 TB/month = 24 TB/year.

| Line item (hypothetical prices) | Quantity | Unit price | Monthly cost |
|---|---|---|---|
| App instances | 9 | $100 | $900 |
| Managed database (primary plus replica) | 2 | $1,500 | $3,000 |
| Receipt storage (end of year 1, average about 12 TB) | 12,000 GB-month | $0.02 | $240 |
| Egress (each receipt viewed about 3 times) | 6,000 GB | $0.05 | $300 |
| **Total** | | | **about $4,440** |

Sensitivity: the database dominates. Storage grows linearly and reaches 24 TB × $0.02 = $480/month by year end, then grows each year because of 7-year retention, so lifecycle rules to a colder tier matter by year 3.

*Candidates and matrix.*

| Criterion | Weight | Modular monolith | Services + event bus |
|---|---|---|---|
| Delivery speed with a team of 6 | 0.30 | 5 | 2 |
| Operational simplicity | 0.25 | 5 | 2 |
| Tenant isolation | 0.20 | 4 | 4 |
| Independent scaling | 0.15 | 3 | 5 |
| Cost | 0.10 | 5 | 3 |
| **Weighted score** | | **4.50** | **2.95** |

Monolith: 0.30 × 5 + 0.25 × 5 + 0.20 × 4 + 0.15 × 3 + 0.10 × 5 = 1.50 + 1.25 + 0.80 + 0.45 + 0.50 = 4.50. Services: 0.30 × 2 + 0.25 × 2 + 0.20 × 4 + 0.15 × 5 + 0.10 × 3 = 0.60 + 0.50 + 0.80 + 0.75 + 0.30 = 2.95. Recommend the modular monolith with clear module boundaries (expenses, approvals, exports, tenants) and an outbox, so a module can be extracted later. At 700 requests/s nothing needs independent scaling yet. The gap is large enough that reasonable changes to the weights do not flip the result.

*API and data model.*
- `POST /v1/expenses` with `Idempotency-Key`; body `{amount_minor, currency, merchant, spent_on, receipt_upload_id}`; returns `201` with `status: "submitted"`.
- `POST /v1/expenses/{id}/approval` with `{decision: "approved" | "rejected", comment}`; returns `200`, or `409` if already decided.
- `GET /v1/expenses?status=submitted&approver=me&cursor=...`.

Tables: `expenses(tenant_id, id, employee_id, amount_minor BIGINT, currency CHAR(3), status, approver_id, submitted_at, decided_at, receipt_key, PRIMARY KEY (tenant_id, id))`, index `(tenant_id, approver_id, status, submitted_at)`. Every query filters by `tenant_id`, taken from the authenticated token, never from the request body. Enforce this with row-level security or a mandatory repository filter. Money is stored in integer minor units.

*Operations.* Threats: (1) cross-tenant data access through a missing filter, mitigated by row-level security, tenant ID from the token and automated tests that try cross-tenant reads; (2) a forged receipt upload containing malware or a huge file, mitigated by pre-signed URLs limited by size and type and server-side validation; (3) an employee approving their own expense, mitigated by a server-side rule that the approver differs from the submitter and an audit log. Deployment: rolling or canary at 5%, then 25%, then 100%, with automated rollback on error-rate and p99 regressions; risky features behind flags per tenant. Migration for `currency`: add a nullable `currency` column (expand); deploy code that writes it on new expenses; backfill existing rows in batches of 10,000 with the tenant's default currency, throttled and resumable; verify no nulls remain; add `NOT NULL` with a default; switch all reads to the column. No contract step is needed because no old column is removed.

*ADR.* ADR-0001: Shared database with a `tenant_id` column for multi-tenancy. Context: 5,000 small tenants, a team of 6, a need for tenant isolation, and unknown future enterprise customers who may ask for dedicated storage. Decision: one shared schema with `tenant_id` on every table, row-level security and tenant-aware keys, so a tenant can later be moved to a dedicated database. Consequences: lowest cost and simplest operations; one noisy tenant can affect others (mitigated by per-tenant rate limits); isolation depends on the RLS policy and tests; moving a large tenant out later requires a data-copy migration. Status: Accepted.

**Rubric (25 points).**

| Criterion | Points | Full marks look like |
|---|---|---|
| Scope | 4 | Sharp questions, stated assumptions, explicit out-of-scope list, measurable success metrics |
| Capacity and cost | 5 | Every number has units; instance count uses utilization and failure headroom; cost table adds up; names the dominant cost |
| Comparison | 4 | Two real candidates, weights stated before scoring, totals computed correctly, recommendation tied to constraints |
| API and data model | 4 | Idempotent submit, conflict handling on approval, tenant ID from auth, indexes match queries, money in minor units |
| Operations | 5 | Three specific threats with mitigations; staged deployment with rollback triggers; correct expand-backfill-switch order |
| ADR | 3 | Real one-way door; context, decision and consequences include the downsides |

</details>

## Scoring guide

| Part | Questions | Points each | Total |
|---|---|---|---|
| Multiple choice | 10 | 1 | 10 |
| Short answer | 5 | 3 | 15 |
| Design exercise | 1 | 25 | 25 |
| **Total** | | | **50** |

Short answers: 3 points for correct numbers with units or a complete argument, 2 for correct but missing a step or consequence, 1 for a partly correct idea, 0 otherwise.

- **43 to 50:** ready for the capstone. Go to the [capstone brief](../projects/capstone/README.md).
- **33 to 42:** pass. Strengthen the weakest section of your design exercise before you write the capstone document.
- **Below 33:** revisit [lesson 24](../lessons/24-capacity-and-cost-modeling.md) for sizing and cost, and [lesson 27](../lessons/27-security-operations-and-migrations.md) for safe change, then retake.

Score the design exercise twice if you can: once yourself, and once by a peer who has not seen the model answer. The gap between the two scores is a useful measure of how clearly you communicated.
