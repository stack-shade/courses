---
title: "Security, operations and migrations"
slug: 27-security-operations-and-migrations
order: 27
stage: D
module: architecture-mastery
summary: "Add a threat model, a deployment strategy, zero-downtime schema and data migrations, and runbooks to a design so it is safe to run and safe to change."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [26-designing-apis-schemas-and-data-flows]
objectives:
  - "Design a STRIDE threat model section for a design document with mitigations tied to components"
  - "Compare rolling, blue/green, canary and feature-flag releases and choose one for a given change"
  - "Design an expand/contract schema migration that never breaks running code"
  - "Calculate backfill duration and throttling limits from row counts and safe write rates"
  - "Explain how dual writes, shadow reads and verification de-risk a data migration, and write a runbook for it"
tags: [security, threat-modeling, deployment, migrations, operations, runbooks]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../templates/adr.md
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/16-multi-tenant-saas.md
slides: ../slides/27-security-operations-and-migrations.md
video: null
lastReviewed: 2026-11-29
---

# Security, operations and migrations

## Why this matters

Tabby, the group expense-splitting app from lessons 25 and 26, has been live for a year. It now holds about 365 million expense rows, serves about 1,400 requests per second at peak, and has a product request that touches every layer: **multi-currency groups**. A group on a trip across Japan and Korea wants to log some expenses in JPY and some in KRW, and see balances per currency.

Today the currency lives on the `groups` row. The change needs a new column on a 365-million-row table, a new balances table keyed by currency, and new API fields for mobile apps that some users will not update for months. Downtime is not an option. Meanwhile the security team wants a threat model, and the on-call engineer asks: "When the migration misbehaves at 2 a.m., what exactly do I do?"

This lesson covers the design-doc sections that make an architecture operable: threats, deployment, migrations and runbooks.

## Mental model

Think of renovating a busy railway station without closing it. You build the new platform beside the old one (expand), divert a few trains to test it (canary), move everyone across (switch), and only then demolish the old one (contract). Each step can be reversed until the last. A posted sign tells staff what to do when a signal fails (runbook), and a guard asks how someone could get in where they should not (threat model).

Precisely:

- A **threat model** lists the system's assets, trust boundaries and entry points, enumerates threats per element (STRIDE is a common checklist: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege), and records a mitigation, owner and residual risk for each.
- A **deployment strategy** controls how a new version reaches traffic: rolling, blue/green, canary, or feature flags (compared below).
- An **expand/contract migration** (also called parallel change) changes a schema in backward-compatible steps: add new structure, write to both, backfill, switch reads, stop writing the old, remove the old. At every step, both the previous and the next version of the code work.
- A **backfill** is a batch job that fills new structures from existing data, throttled so it does not harm live traffic.
- A **runbook** is a written, tested procedure for a specific operational task or alert, with clear steps, checks and a rollback.

## How it works

### Threat model as a design-doc section

A useful threat model is short and attached to the architecture diagram. Draw trust boundaries first (internet to gateway, API to database, notifier to push providers), then walk STRIDE across each element.

| STRIDE | Tabby example | Mitigation | Residual risk |
|---|---|---|---|
| Spoofing | Stolen session token used to add fake expenses | Short-lived access tokens (15 min), refresh token rotation, device binding | Medium: phished users |
| Tampering | Client sends shares that do not sum to the amount | Server computes and validates shares; `CHECK` constraints; zero-sum invariant job | Low |
| Repudiation | "I never added that 300 EUR expense" | Append-only expenses with `created_by`, revisions, request ID in audit log | Low |
| Information disclosure | IDOR: `GET /groups/{id}/expenses` for a group the user is not in | Authorization check on every group-scoped route via middleware; tests that call every route as a non-member | Medium until tests are complete |
| Denial of service | Script creates 1 million groups | Per-user rate limits (for example 30 writes/min), group cap per user, WAF at edge | Medium |
| Elevation of privilege | Member edits group role to admin via mass assignment | Explicit allow-list of writable fields; role changes only by admins | Low |

Also list data classes: payment handles and emails are personal data, encrypted at rest and excluded from logs. Review the model whenever a trust boundary changes, for example when adding an exchange-rate provider.

### Choosing a deployment strategy

| Strategy | How it works | Extra capacity | Rollback speed | Best for | Weakness |
|---|---|---|---|---|---|
| Rolling | Replace 10-25% of instances per step | About one batch | Minutes (roll forward or back) | Routine stateless releases | Two versions serve traffic at once; slow to detect subtle errors |
| Blue/green | Full green environment, flip router | 100% during switch | Seconds (flip back) | Releases that need a clean cutover, infrastructure changes | Doubles cost during switch; database is shared, so schema must be compatible with both |
| Canary | 1-5% of traffic to new version, compare SLIs, then widen | Small | Seconds (route 0%) | Risky code paths at high traffic | Needs enough traffic and good metrics to detect problems |
| Feature flag | Code deployed off, enabled per user, group or percent | None | Seconds (toggle) | Behaviour changes, gradual product rollouts | Flag debt; combinations untested; flags must be removed |

These combine. Tabby deploys code with a canary, and enables multi-currency behaviour with a flag per group, starting with internal staff groups.

```mermaid
flowchart LR
  B[Build and test] --> C1[Canary 5% for 30 min]
  C1 --> G{Error rate and p99 within SLO vs baseline?}
  G -- yes --> C2[25% for 30 min] --> C3[100% rolling]
  G -- no --> RB[Route 0% to new version, page owner]
  C3 --> F[Flag: staff groups -> 1% groups -> 10% -> 100%]
```

Notice that deployment (code reaching servers) and release (behaviour reaching users) are separate steps with separate rollback switches.

The canary must be big enough to detect a problem. At 1,400 requests/s peak, a 5% canary serves 70 requests/s, or 126,000 requests in 30 minutes: about 126 errors at a 0.1% baseline against 630 at 0.5%, which is unmistakable. At 3 a.m. (140 requests/s) it sees 12,600 requests, and about 13 baseline errors against 25 at 0.2% is hard to separate from noise. At low traffic, run canaries longer or larger.

### Expand/contract: changing a schema with no downtime

Adding a `NOT NULL` `currency` column together with new code fails: during a rolling deploy, old code still inserts rows without it, and a table rewrite can lock writes. Expand/contract avoids both.

```mermaid
flowchart TD
  E1[1. Expand: add nullable column expenses.currency] --> E2[2. Deploy code v2: write currency on every new expense]
  E2 --> E3[3. Backfill old rows from groups.currency, throttled]
  E3 --> E4[4. Verify: zero rows with NULL currency; add NOT NULL via validated constraint]
  E4 --> E5[5. Deploy code v3: read expenses.currency, ignore groups.currency]
  E5 --> E6[6. Contract: stop writing groups.currency, later drop it]
```

Notice that steps 1 to 5 can each be rolled back by redeploying the previous code, and only step 6 is a one-way door, taken after weeks of evidence.

Rules that keep each step safe:

- Add columns as nullable. Add constraints as "not validated" first, then validate separately, avoiding a long write lock.
- Build indexes concurrently (online) rather than with a blocking build.
- Keep old mobile clients working: the API still accepts requests without a `currency` field and fills it from the group's default.

### Backfills

A backfill must be **idempotent** (reruns change nothing), **resumable** (it checkpoints the last key processed) and **throttled** (it slows down when replica lag or load rises).

```sql
-- One batch; the job loops, saving the last key between batches
UPDATE expenses e
SET    currency = g.currency
FROM   groups g
WHERE  e.group_id = g.group_id
  AND  e.currency IS NULL
  AND  (e.group_id, e.expense_id, e.revision) > (:last_group, :last_expense, :last_rev)
  AND  (e.group_id, e.expense_id, e.revision) <= (:batch_end_group, :batch_end_expense, :batch_end_rev);
```

The `currency IS NULL` condition makes reruns harmless, and the key range keeps each transaction short.

### Data migration with dual writes, shadow reads and verification

The new `balances_v2 (group_id, user_id, currency, net_minor)` table replaces `balances`. Changing where a source of truth lives is riskier than adding a column, so it gets more steps:

1. **Dual write** both tables in the expense transaction, so new writes cannot diverge. (For a different database, feed the new store from the outbox instead.)
2. **Backfill** `balances_v2` per group by recomputing from `expense_shares` and settlements, under a per-group lock so it does not race with live writes.
3. **Shadow read.** On a sample of `GET balances` requests, read both tables and compare. Serve the old result. Emit a metric `balances_mismatch_total` and log the group ID on any mismatch.
4. **Verify in bulk.** A job checks every group: sum over currencies in `balances_v2` equals the old single-currency balance for groups with one currency, and per-currency zero-sum holds.
5. **Switch reads** behind a flag, group by group, with the old table still being written so you can switch back.
6. **Stop dual writing** after a quiet period (for example 14 days with zero mismatches), then archive and drop `balances`.

### Runbooks

Every new alert and risky operation gets a runbook naming the trigger, impact, ordered actions and expected results, written for a tired engineer who did not build the system.

```markdown
### Runbook: backfill causing replica lag
Trigger: alert `replica_lag_seconds > 5 for 3 min` while job `currency-backfill` is running.
Impact: feeds and group lists may show stale data; balances unaffected (primary-routed for writers).
1. Check dashboard "Backfill": current rows/s and last checkpoint.
2. Pause the job: `backfill ctl pause currency-backfill`. Lag should fall below 1 s within 5 min.
3. If lag does not fall, the job is not the cause: follow runbook "Replica lag (general)".
4. Resume at half rate: `backfill ctl resume currency-backfill --rate 1000`.
5. Record the event in the migration log with times and rates.
Rollback: none needed; the job is idempotent and resumable.
```

## Worked example

**Backfill duration for `expenses.currency`.**

- Rows: 365 million.
- Safe write rate: load tests on a staging copy showed replica lag stays under 1 s at 2,000 updated rows/s added to peak traffic, and at 8,000 rows/s during the overnight trough (6 hours a day).
- Batch size: 2,000 rows per transaction, keeping each transaction under about 200 ms.

Daytime (18 h at 2,000 rows/s): 2,000 x 18 x 3,600 = 129.6 million rows/day.
Night (6 h at 8,000 rows/s): 8,000 x 6 x 3,600 = 172.8 million rows/day.
Total: about 302 million rows/day, so the backfill takes 365 / 302 = about **1.2 days**. At a flat 2,000 rows/s it would take 365,000,000 / 2,000 = 182,500 s, about **50.7 hours**. The adaptive rate saves over a day.

**Extra storage and WAL.** In Postgres-style storage an update writes a new row version, so the backfill generates about 365 million x 300 bytes = **110 GB** of write-ahead log and dead tuples, about 1.1 MB/s over 1.2 days. Plan disk headroom and let vacuum reclaim it.

**Balances backfill.** About 500,000 groups with an average of 5 members gives 2.5 million `balances_v2` rows. Recomputing each group reads its shares; with an average of 3 shares per expense, there are 365 million x 3 / 500,000 = about 2,190 share rows per group, so a recompute reads about 2,190 rows and writes about 5. At 200 groups/s the job finishes in 500,000 / 200 = 2,500 s, about **42 minutes**, reading about 438,000 rows/s from a replica-friendly index scan. If that read rate is too high, run it at 50 groups/s for about 2.8 hours.

**Canary budget.** Tabby's SLO allows 0.1% failed requests over 30 days. At an average of 280 requests/s (lesson 24), a 30-day month has about 726 million requests, so the error budget is about 726,000 failed requests. A canary at 5% of 1,400 requests/s that fails completely for 10 minutes before automatic rollback costs 70 x 600 = 42,000 failed requests, about 5.8% of the monthly budget. That is an acceptable worst case; a full blue/green flip that failed at peak for the same 10 minutes would cost 1,400 x 600 = 840,000, more than the entire monthly budget.

## Trade-offs and failure modes

| Approach | Strength | Failure mode | Guardrail |
|---|---|---|---|
| Big-bang migration with downtime | Simple, one step | Hours of outage; rollback is a restore | Only for small tables or tolerable maintenance windows |
| Expand/contract | No downtime, reversible until contract | Takes weeks; leftover columns and dual-write code | Track each migration in a log with an owner and a contract date |
| Dual write across two databases | Moves data between stores | Writes diverge when one side fails | Outbox-fed second store plus continuous verification, not two independent writes |
| Shadow reads | Real-traffic verification | Doubles read load on the sampled requests | Sample 1-10%, compare off the request path |
| Canary | Limits blast radius | Too little traffic to detect regressions | Size by expected errors, extend at low traffic |
| Feature flags | Instant behaviour rollback | Flag debt and untested combinations | Expiry date per flag, removal ticket created at launch |

Failure modes worth naming in the design doc:

- **Backfill races live writes.** A backfill that computes a value from stale data and overwrites a fresh value. Guard with `WHERE new_col IS NULL` or a per-entity lock.
- **The irreversible step taken too early.** Dropping the old column before all readers moved, including analytics jobs and old mobile app versions.
- **Untested rollback.** A rollback never run is a hope, not a plan. Rehearse it in staging.

## Common mistakes

- Writing a threat model as a generic checklist instead of attaching threats to specific components and trust boundaries.
- Treating "deploy" and "release" as the same event, so the only way to turn off a bad feature is a full redeploy.
- Combining a schema change and the code that depends on it in one deploy.
- Calling a migration done when reads switched, and leaving dual-write code and old columns in place forever.
- Runbooks that say "investigate the issue" instead of naming commands, dashboards and expected results.

## Try it

Plan the next Tabby change: **splitting `expenses.description` into a searchable `title` and a free-text `notes` field**, where existing descriptions become titles.

1. Write the six expand/contract steps for this change, and mark which step is the one-way door.
2. Compute the backfill time for 400 million rows at a safe 3,000 rows/s, and again with 6 hours a night at 10,000 rows/s.
3. Choose a deployment strategy for the code and a flag strategy for the new UI. Justify both with numbers from your canary sizing.
4. Add one STRIDE row: what new threat appears if notes are rendered as rich text in the web app? (Think about stored cross-site scripting.)
5. Write a runbook for "backfill job stuck: checkpoint not advancing for 15 minutes".

Check your backfill numbers: 400,000,000 / 3,000 = 133,333 s, about 37 hours flat. With the night boost, a day processes 3,000 x 18 x 3,600 + 10,000 x 6 x 3,600 = 194.4 + 216 = 410.4 million rows, so the backfill finishes in about 0.97 days, roughly 23.4 hours.

## Knowledge check

1. During a rolling deploy, why does adding `currency TEXT NOT NULL` without a default to `expenses` break the system, and how does expand/contract avoid it?

<details><summary>Answer</summary>
For a while, old instances that do not know about the column still insert expenses without a currency, and the `NOT NULL` constraint rejects those inserts, causing errors. On some databases, adding the column with a backfilled value also rewrites the whole table under a lock. Expand/contract adds the column as nullable first, deploys code that writes it, backfills old rows, verifies, and only then adds the constraint (validated separately) once no writer omits the column.
</details>

2. You must ship a risky change to the balance calculation. Compare blue/green and canary for this change, using error budget reasoning.

<details><summary>Answer</summary>
Blue/green switches 100% of traffic at once. If the change is wrong, every request fails or, worse, every balance is miscalculated until you flip back, so the error budget impact (and data impact) is the whole traffic for the detection time. A canary exposes 1-5%, so the same detection time costs 20-100 times less budget, and metric comparison against the baseline can trigger automatic rollback. For a correctness-critical change, add a feature flag and shadow comparison so new calculations can be checked against old ones before they affect any user.
</details>

3. A backfill must update 120 million rows. Live load allows 1,500 rows/s safely. How long will it take, and what three properties must the job have?

<details><summary>Answer</summary>
120,000,000 / 1,500 = 80,000 s, about 22.2 hours. The job must be idempotent (reruns change nothing, for example `WHERE new_col IS NULL`), resumable (it stores a checkpoint such as the last key processed), and throttled (it slows or pauses when replica lag or database load exceeds a threshold).
</details>

4. Why does the balances migration use shadow reads before switching reads to `balances_v2`, and what metric would make you stop?

<details><summary>Answer</summary>
Dual writes and a backfill should make the tables agree, but bugs in the new calculation, the backfill, or edge cases (rounding, settlements, revisions) would otherwise surface only after users see wrong balances. Shadow reads compare both on real traffic while still serving the old answer. Any non-zero `balances_mismatch_total` (or a failed zero-sum invariant in the bulk verifier) should stop the rollout until the cause is understood.
</details>

5. Give one STRIDE threat for Tabby's group-scoped endpoints, a concrete mitigation, and a way to verify the mitigation works.

<details><summary>Answer</summary>
Information disclosure through insecure direct object references: a user changes the group ID in `GET /v1/groups/{groupId}/expenses` to read another group's history. Mitigation: a single authorization middleware that checks membership in `group_members` for every group-scoped route, with deny by default. Verification: an automated test suite that calls every group-scoped route as a non-member and asserts `403` or `404`, run in CI so new routes cannot skip the check.
</details>

## Summary

- Attach a STRIDE threat model to the architecture's trust boundaries, with a mitigation, owner and residual risk per threat.
- Separate deployment from release: canary or rolling for code, feature flags for behaviour, each with its own rollback.
- Size canaries by expected error counts, not by habit; low traffic needs longer or larger canaries.
- Change schemas with expand/contract so both old and new code work at every step; only the final drop is a one-way door.
- Make backfills idempotent, resumable and throttled, and verify data migrations with dual writes, shadow reads and bulk checks before switching.
- Write runbooks with triggers, exact steps, expected results and rollback, and rehearse them.

## Further reading

- [Microsoft, "Threat Modeling" and the STRIDE model](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats) — the primary description of STRIDE categories and how to apply them per element.
- [Martin Fowler, "BlueGreenDeployment"](https://martinfowler.com/bliki/BlueGreenDeployment.html) — the short original description of blue/green releases.
- [Danilo Sato, "ParallelChange" (martinfowler.com)](https://martinfowler.com/bliki/ParallelChange.html) — the expand, migrate, contract pattern in its own words.
- [Google, *Site Reliability Engineering Workbook*, "Canarying Releases"](https://sre.google/workbook/canarying-releases/) — how to size and evaluate canaries against SLOs.
- [Stripe Engineering, "Online migrations at scale"](https://stripe.com/blog/online-migrations) — a production account of dual writing, backfilling and switching reads for a large data migration.

## Next

Continue with [Architecture reviews and ADRs](28-architecture-reviews-and-adrs.md), where you package Tabby's threat model, rollout and migration plan into a design doc and defend it in review. For a money-moving migration with stricter correctness needs, read the [payments and ledger case study](../case-studies/12-payments-and-ledger.md), and add a rollout and migration section to your [capstone](../projects/capstone/README.md).
