# Design document: <System or change name>

A fill-in template for a production-style design document. Each section names the lesson that teaches it. Keep the document in version control, put the summary and the decisions requested first, and record each significant decision as an ADR using the [ADR template](adr.md). See [Lesson 28: Architecture reviews and ADRs](../lessons/28-architecture-reviews-and-adrs.md).

Delete the guidance in italics when you fill this in. Scale length to risk: a small internal change may need only sections 1-4, 7 and 12; a change to how money or personal data is stored needs all of them.

| Field | Value |
|---|---|
| Author(s) | |
| Reviewers | *One per concern: data, security, operations, consuming team* |
| Status | Draft / In review / Approved / Approved with conditions / Superseded |
| Created | YYYY-MM-DD |
| Last updated | YYYY-MM-DD |
| Review date | YYYY-MM-DD |
| Links | *Brief, tickets, prototype, dashboards* |

## 1. Summary and decisions requested

*Five sentences or fewer: what you are building, for whom, and why now. Then list the specific decisions you want reviewers to approve.*

Decisions requested:

1. 
2. 

## 2. Context and problem

*What hurts today, who is affected, and what happens if we do nothing. Use evidence (metrics, tickets, incidents). Lesson 23.*

## 3. Goals, non-goals and requirements

*Lesson 23 and lesson 02.*

### Users and critical journeys

| Actor | Journey | Trigger | Outcome |
|---|---|---|---|
| | | | |

### Scope

| In scope (v1) | Deferred (v2+) | Out of scope |
|---|---|---|
| | | |

### Quality targets

| Journey or component | Attribute | Target | Measurement window |
|---|---|---|---|
| | Latency | *e.g. p99 < 300 ms* | *e.g. 28 days* |
| | Availability | *e.g. 99.9%* | *e.g. calendar month* |
| | Durability / RPO / RTO | | |
| | Consistency | | |

### Constraints

*Deadline, team size, existing systems, budget, regulation, data residency.*

### Success metrics

| Metric | Type (product / engineering / guardrail) | Target | Owner |
|---|---|---|---|
| | | | |

### Assumptions

*Every assumption you made, numbered, so reviewers can challenge them.*

1. 

## 4. Estimates and cost

*Lesson 24 and lesson 03. Show formulas and units. Label prices as hypothetical or cite the price page and date.*

### Demand and peak load

| Assumption | Value | Source |
|---|---|---|
| | | |

- Average QPS = 
- Peak QPS = 

### Compute

- Measured per-instance throughput at SLO: 
- Target utilization: 
- Failure headroom (zones): 
- Instances = 

### Storage and egress

- Raw data per month: 
- Provisioned (indexes, replicas, backups, disk headroom): 
- Egress per month: 

### Monthly cost

| Line | Quantity | Unit price | Monthly |
|---|---|---|---|
| | | | |
| **Total** | | | |

Cost per user per month: 

### Sensitivity analysis

| Assumption | Base | Pessimistic | Change to cost or capacity |
|---|---|---|---|
| | | | |

## 5. Options considered

*Two or three serious candidates plus "do nothing". Lesson 25.*

### Option A: <name>

*Short description and diagram.*

### Option B: <name>

### Option C: <name>

### Decision matrix

| Criterion | Weight | Option A | Option B | Option C |
|---|---|---|---|---|
| | | | | |
| **Weighted total** | 100% | | | |

### Reversibility

*Which choices are one-way doors? What would it cost to reverse each?*

### Recommendation

*Which option and why, in two or three sentences. Link the ADR.*

## 6. Proposed design

*Lesson 26.*

### Architecture diagram

```mermaid
flowchart LR
    Client --> API
    API --> Store[(Primary store)]
```

*One sentence on what to notice in the diagram.*

### Components and responsibilities

| Component | Responsibility | Owner | Scales by |
|---|---|---|---|
| | | | |

### API contract

| Method and path | Purpose | Idempotency | Auth | Errors |
|---|---|---|---|---|
| | | | | |

### Data model and access patterns

| Entity or table | Key | Important indexes | Access patterns served |
|---|---|---|---|
| | | | |

### Write path and read path

*Sequence diagrams for the critical journeys. Mark synchronous and asynchronous steps.*

### Consistency boundaries

*Where transactions apply, what is eventually consistent, and how stale each read can be.*

## 7. Security and privacy

*Lesson 27 and lesson 14.*

### Data classification

| Data | Classification | Encryption at rest / in transit | Retention |
|---|---|---|---|
| | | | |

### Threat model

| Component or flow | STRIDE category | Threat | Mitigation | Residual risk |
|---|---|---|---|---|
| | | | | |

### Authentication, authorization and abuse

*Who can call what, how tenants are isolated, rate limits, audit logging.*

## 8. Reliability and observability

*Lessons 19-21.*

- SLIs and SLOs: 
- Key dashboards: 
- Alerts and who is paged: 
- Failure modes and mitigations:

| Failure | Detection | Impact | Mitigation |
|---|---|---|---|
| | | | |

- Backup, restore and disaster recovery (RPO / RTO): 

## 9. Rollout and migration

*Lesson 27.*

- Deployment strategy (rolling / blue-green / canary / feature flag): 
- Canary metrics and abort criteria: 
- Schema changes (expand / migrate / contract steps): 
- Backfill plan (rate, duration, verification): 
- Rollback plan: 

## 10. Operations

- Runbooks to write or update: 
- On-call impact: 
- Capacity review cadence: 

## 11. Risks and open questions

| Risk or question | Impact | Owner | Due | Resolution |
|---|---|---|---|---|
| | | | | |

## 12. Decision log

| ADR | Title | Status |
|---|---|---|
| ADR-NNNN | | |

## 13. Review record

| Date | Reviewers | Outcome | Conditions or actions |
|---|---|---|---|
| | | | |

## Appendices

*Load test results, benchmark details, cost model spreadsheet, prototype notes, glossary.*
