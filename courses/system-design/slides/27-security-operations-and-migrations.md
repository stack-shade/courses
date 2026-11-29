---
theme: default
title: "Security, operations and migrations"
info: "StackShade · System Design · Lesson 27"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/27-security-operations-and-migrations.md
---

# Security, operations and migrations

Safe to run, safe to change

<!-- Say: A good architecture is not finished until you can threat-model it, ship it, migrate it and operate it at 2 a.m. That is today's lesson. -->

---

# Tabby, one year later

- 365 M expense rows, 1,400 req/s peak
- Request: multi-currency groups
- New column, new balances table, new API fields
- No downtime allowed, old mobile apps live for months

<!-- Say: This one product request touches every layer. It is a perfect test of whether our design can change without stopping. -->

---

# Renovating a busy station

<v-clicks>

- Build the new platform beside the old: **expand**
- Divert a few trains: **canary**
- Move everyone across: **switch**
- Demolish the old platform last: **contract**
- Post a sign for staff: **runbook**

</v-clicks>

<!-- Say: Every step before demolition can be reversed. Keep that property and migrations stop being scary. -->

---

# STRIDE on Tabby

| Threat | Example | Mitigation |
|---|---|---|
| Spoofing | Stolen token | 15 min tokens, rotation |
| Tampering | Shares do not sum | Server computes, invariant job |
| Repudiation | "I never added that" | Append-only, audit log |
| Info disclosure | IDOR on group ID | Membership middleware + tests |
| DoS | 1 M fake groups | Rate limits, caps |
| Elevation | Mass-assign role | Field allow-list |

<!-- Say: Attach each threat to a component and a trust boundary, give it an owner and a residual risk. A generic checklist is not a threat model. -->

---

# Four ways to ship

| Strategy | Rollback | Extra capacity |
|---|---|---|
| Rolling | Minutes | One batch |
| Blue/green | Seconds | 100% during switch |
| Canary | Seconds | Small |
| Feature flag | Seconds | None |

<!-- Say: These are not rivals. Tabby uses a canary for code and a flag for behaviour. -->

---

# Deploy is not release

```mermaid
flowchart LR
  B[Build] --> C[Canary 5%] --> G{SLIs OK?}
  G -- yes --> R[Rolling 100%] --> F[Flag: staff, 1%, 10%, 100%]
  G -- no --> X[Route 0%, page owner]
```

<!-- Say: Code reaching servers and behaviour reaching users are separate steps, each with its own off switch. -->

---

# Size the canary

<v-clicks>

- Peak: 5% of 1,400 req/s = 70 req/s, 126,000 req in 30 min
- Baseline 0.1% = 126 errors; regression to 0.5% = 630
- 3 a.m.: 12,600 req, 13 vs 25 errors: hard to see
- Low traffic: run longer or larger

</v-clicks>

<!-- Say: A canary that cannot detect the regression is theatre. Count expected errors before you choose the percentage. -->

---

# Expand/contract

```mermaid
flowchart TD
  A[1. Add nullable column] --> B[2. Code writes it]
  B --> C[3. Backfill, throttled]
  C --> D[4. Verify, add NOT NULL]
  D --> E[5. Code reads new column]
  E --> F[6. Drop old: one-way door]
```

<!-- Say: At every step both the old and the new code work. Only step six cannot be undone, and we take it after weeks of evidence. -->

---

# Backfill rules

- **Idempotent**: `WHERE currency IS NULL`
- **Resumable**: checkpoint the last key
- **Throttled**: watch replica lag, pause on alert
- Short transactions: 2,000 rows per batch

<!-- Say: Assume the job will crash halfway. If restarting is safe and cheap, the crash is a non-event. -->

---

# Backfill math

<v-clicks>

- Day: 2,000 rows/s x 18 h = 129.6 M rows
- Night: 8,000 rows/s x 6 h = 172.8 M rows
- 365 M / 302.4 M per day = about 1.2 days
- Flat 2,000 rows/s: 50.7 hours
- About 110 GB of WAL: plan disk headroom

</v-clicks>

<!-- Say: Measure the safe rate on a staging copy, then use the overnight trough. Adaptive rates often save a full day. -->

---

# Moving a source of truth

<v-clicks>

1. Dual write `balances` and `balances_v2`
2. Backfill `balances_v2` per group
3. Shadow read: serve old, compare new
4. Bulk verify: zero-sum per currency
5. Switch reads behind a flag
6. Stop dual writes after 14 quiet days

</v-clicks>

<!-- Say: Any non-zero mismatch metric stops the rollout. Shadow reads let real traffic test the new table before any user sees it. -->

---

# A runbook that works at 2 a.m.

- Trigger: `replica_lag_seconds > 5 for 3 min`
- Impact: feeds stale, balances fine
- Step: `backfill ctl pause currency-backfill`
- Expect: lag under 1 s within 5 min
- Else: escalate to general replica-lag runbook

<!-- Say: Exact commands and expected results. "Investigate the issue" is not a step. -->

---

# Error budget view

- SLO 0.1% over 30 days at 280 req/s avg: about 726,000 failures allowed
- 10 min failed canary at 70 req/s: 42,000, about 5.8%
- 10 min failed blue/green flip at peak: 840,000, over 100%

<!-- Say: This is the quantitative case for canaries on risky changes. Blast radius maps directly to budget. -->

---

# Recap

- STRIDE per component and trust boundary
- Separate deploy from release
- Size canaries by expected errors
- Expand/contract; backfills idempotent, resumable, throttled
- Dual write, shadow read, verify, then switch
- Runbooks with exact steps, rehearsed

<!-- Say: These are the sections that make reviewers trust a design doc, because they show you have thought about the system on its worst day. -->

---

# Next lesson

**28 · Architecture reviews and ADRs**

Package Tabby's design, defend it with evidence, and record decisions.

<!-- Say: Next we pull everything from this module into a design doc and ADRs, and practise surviving an architecture review. -->
