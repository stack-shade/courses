---
title: "SLOs and Reliability Engineering"
slug: 19-slos-and-reliability-engineering
order: 19
stage: C
module: distributed-systems
summary: "Define SLIs and SLOs that reflect user experience, turn them into error budgets and burn-rate alerts, and run incidents and blameless postmortems."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [15-partial-failure-timeouts-and-retries]
objectives:
  - "Explain the difference between an SLI, an SLO and an SLA"
  - "Choose SLIs for request-driven, pipeline and storage systems"
  - "Calculate error budgets and burn rates for a given SLO and window"
  - "Design multi-window, multi-burn-rate alerts that page only on real budget threats"
  - "Describe incident roles and the structure of a blameless postmortem"
tags: [sre, slo, sli, sla, error-budget, burn-rate, incident-management, postmortem]
related:
  - ../labs/10-slo-and-error-budgets.md
  - ../labs/11-failure-injection-drill.md
  - ../case-studies/14-metrics-and-log-ingestion.md
  - ../projects/advanced-multi-region-chat/README.md
slides: ../slides/19-slos-and-reliability-engineering.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A team runs a photo-sharing API. Their dashboard shows CPU, memory and a green "UP" badge from a health check that pings `/healthz` once a minute. Users complain that uploads fail "all the time" on mobile. The team looks at the dashboard: everything is green. It turns out 4% of upload requests fail with timeouts at the edge for users on slow networks, which the health check never sees. Meanwhile the same team gets paged at 3 a.m. whenever CPU crosses 80%, which happens nightly during a batch job and has never hurt a user.

They are measuring the wrong things and alerting on the wrong things. Service level objectives fix both problems at once: they define reliability from the user's point of view, they give a number that says how much unreliability is acceptable, and they turn that number into alerts that fire only when users are actually being hurt fast enough to matter.

## Mental model

Think of a phone data plan. You get 10 GB per month. You can spend it slowly or burn through it in a weekend; what matters is whether you will run out before the month ends. An **error budget** is a data plan for failure: the SLO says how many bad events you may have in a window, and the **burn rate** says how fast you are spending them.

Precisely:

- A **service level indicator (SLI)** is a measured ratio of good events to valid events, for example `successful upload requests ÷ all upload requests`, or `requests served under 300 ms ÷ all requests`.
- A **service level objective (SLO)** is a target for an SLI over a window: "99.5% of upload requests succeed, measured over a rolling 28 days".
- A **service level agreement (SLA)** is a contract with consequences, usually money back, if a level is missed. SLAs should be looser than internal SLOs, so you get warned before you owe anyone anything.
- The **error budget** is `1 − SLO` of the valid events in the window.

## How it works

### Choosing SLIs

Start from what users experience, at a point as close to them as you can measure (load balancer logs, client telemetry), not from server internals. The Google SRE workbook groups useful SLIs by system type:

| System type | Typical SLIs |
|---|---|
| Request-driven (APIs, web) | Availability (non-5xx ratio), latency (fraction under a threshold), quality (fraction not degraded) |
| Pipeline (batch, streaming) | Freshness (fraction of data updated within N minutes), correctness, coverage |
| Storage | Durability, availability of reads and writes, latency |

Prefer latency SLIs expressed as "fraction of requests faster than X" over averages, because averages hide the tail. Typically you set two thresholds, for example 90% under 100 ms and 99% under 500 ms.

Define *valid* events carefully. Exclude requests that failed because of the client (`400`, `401`), and decide whether `429` rate-limit responses count against you (if the limit protects the system from abuse, usually not; if it reflects your own capacity shortfall, yes).

### Setting SLOs

Do not aim for 100%. Each extra nine costs far more than the last, and users cannot tell the difference beyond the reliability of their own network and device. Choose the target from history and user expectations: if users were happy at last quarter's 99.7%, an SLO of 99.5% gives room to ship. Here is what common targets allow over 30 days (43,200 minutes):

| SLO | Error budget (fraction) | Downtime-equivalent per 30 days |
|---|---|---|
| 99% | 1% | 432 min (7.2 h) |
| 99.5% | 0.5% | 216 min (3.6 h) |
| 99.9% | 0.1% | 43.2 min |
| 99.95% | 0.05% | 21.6 min |
| 99.99% | 0.01% | 4.32 min |

Dependencies constrain you. If a request needs three services in series, each at 99.9%, the best you can promise is about `0.999^3 ≈ 99.7%` unless you add redundancy or graceful degradation.

### Error budgets as a policy

An error budget turns reliability from an argument into a rule. A typical **error budget policy**: while budget remains, the team ships features at its normal pace; if the budget for the window is exhausted, feature launches pause and the team works on reliability until the SLI recovers. Planned risky work (migrations, chaos experiments) is also paid for from the budget. The point is a shared, pre-agreed decision rule between product and engineering.

### Burn rate

**Burn rate** is how fast you spend budget relative to the rate that would exactly use it up by the end of the window:

`burn rate = observed error ratio ÷ (1 − SLO)`

At burn rate 1, the budget lasts exactly the window. At burn rate 10, a 30-day budget is gone in 3 days. The fraction of the whole budget consumed in an alert window of length `w` at burn rate `b` is `b × w ÷ window`.

### Multi-window, multi-burn-rate alerts

A naive alert ("page if error ratio over 0.1% for 5 minutes" on a 99.9% SLO) pages on every short blip that barely touches the budget. A very slow alert misses fast outages. The SRE workbook recommends combining several burn rates, each checked over a **long window** (to measure significant spend) and a **short window** (to confirm it is still happening, so the alert clears quickly once fixed).

```mermaid
flowchart TB
  E["Error ratio stream"] --> F1{"1 h burn over 14.4 AND 5 min burn over 14.4?"}
  E --> F2{"6 h burn over 6 AND 30 min burn over 6?"}
  E --> F3{"3 d burn over 1 AND 6 h burn over 1?"}
  F1 -->|yes| P1[Page: 2% of budget gone in 1 h]
  F2 -->|yes| P2[Page: 5% of budget gone in 6 h]
  F3 -->|yes| T1[Ticket: 10% of budget gone in 3 d]
```

Notice that each rule needs both windows to be over threshold, so a short spike that has already stopped does not page, and a slow leak still raises a ticket.

For a 30-day window (720 hours) the thresholds come from simple arithmetic: spending 2% of budget in 1 hour means `b × 1 ÷ 720 = 0.02`, so `b = 14.4`. Spending 5% in 6 hours gives `b = 0.05 × 720 ÷ 6 = 6`. Spending 10% in 3 days (72 h) gives `b = 0.10 × 720 ÷ 72 = 1`.

### Toil

**Toil** is operational work that is manual, repetitive, automatable, tactical, without enduring value, and grows linearly with service size: restarting stuck jobs by hand, approving routine quota requests, copying certificates. Google's SRE book recommends capping toil at about 50% of an SRE's time so the rest goes to engineering that removes toil. Track it: if toil grows with traffic, the team's capacity will not.

### Incident management

When an SLO is threatened badly enough to page, a structured response beats heroics. Roles (adapted from the incident command system):

- **Incident commander (IC):** owns the incident, sets priorities, assigns roles, decides when to escalate and when it is over. Does not debug.
- **Operations lead:** the only person (or small group) changing production, so changes are coordinated.
- **Communications lead:** posts regular status updates to stakeholders and status pages, for example every 30 minutes.
- **Scribe or planning lead:** keeps the timeline of observations, decisions and actions, and tracks follow-ups.

Priorities in order: stop the bleeding (mitigate, often by rolling back or failing over), restore service, then find root cause. Declare incidents early; a cancelled incident costs little.

### Blameless postmortems

After a significant incident, write a postmortem: summary, impact (users affected, duration, budget consumed), timeline, contributing factors, what went well, what went badly, where we got lucky, and action items with owners and due dates. **Blameless** means focusing on how the system and process allowed the failure, assuming people acted reasonably with the information they had. Blame drives people to hide information; blamelessness surfaces it. A good postmortem asks "why was it possible for one command to delete production?" rather than "who ran the command?".

## Worked example

The photo API serves 50 million upload requests per 30-day window. SLO: 99.5% of valid upload requests succeed within 10 s.

**Budget.** `50,000,000 × 0.005 = 250,000` failed requests allowed per 30 days. Average traffic is `50,000,000 ÷ 2,592,000 s ≈ 19.3 rps`.

**Incident.** A bad deploy makes 6% of uploads fail for 45 minutes.
- Burn rate: `0.06 ÷ 0.005 = 12`.
- Requests in 45 min at average traffic: `19.3 × 2,700 ≈ 52,100`. Failures: `52,100 × 0.06 ≈ 3,130`.
- Budget consumed: `3,130 ÷ 250,000 ≈ 1.25%`. Check with the formula: `12 × 0.75 h ÷ 720 h = 1.25%`.

**Would it page?** The fast rule needs 1-hour burn over 14.4. After 45 minutes at burn 12 (and 15 minutes of normal traffic at, say, burn 0.2 if we look at the last hour), the 1-hour burn is about `(12 × 45 + 0.2 × 15) ÷ 60 ≈ 9.05`. Below 14.4: no fast page. The 6-hour rule needs 6-hour burn over 6: `(12 × 0.75 + 0.2 × 5.25) ÷ 6 ≈ 1.68`. No page either. Is that acceptable? The incident cost 1.25% of the monthly budget; the alerting policy says that alone is not worth waking someone. If it were not caught by deploy checks, the 3-day rule would raise a ticket only if the burn persisted. A team that wants to catch this should add a deploy-time canary check, not a more sensitive page.

**A real outage.** All uploads fail (error ratio 100%): burn rate `1 ÷ 0.005 = 200`. The 1-hour window exceeds 14.4 after about `14.4 ÷ 200 × 60 min ≈ 4.3 min` of the outage, and the 5-minute window crossed 14.4 within the first minute. The page fires about 4.3 minutes in, when `200 × (4.32/60) ÷ 720 = 2%` of the budget is gone, exactly the 2% that the rule was designed around. Without a fix, the whole budget is gone in `720 h ÷ 200 = 3.6 h`.

## Trade-offs and failure modes

| Choice | Benefit | Risk |
|---|---|---|
| Tight SLO (99.99%) | High user trust | Very small budget, slow feature delivery, expensive redundancy |
| Loose SLO (99%) | Fast iteration | Users may leave before the SLO is breached |
| Server-side SLI | Easy to measure | Misses failures at the edge, DNS, client |
| Client-side SLI | Closest to experience | Noisy; includes users' own network failures |
| Rolling window | Smooth, always current | Old incidents linger for the full window |
| Calendar window | Matches business reporting | Budget "resets" encourage end-of-month risk |
| Burn-rate alerts | Few, meaningful pages | Low-traffic services produce noisy ratios; need minimum request counts |

Failure modes: SLOs nobody reads, error budget policies nobody enforces, and SLIs that measure a health check instead of real requests. For low-traffic services, a single failure can be a 5% error ratio; add a minimum event count to alerts or use synthetic traffic.

## Common mistakes

- Setting the SLO equal to the SLA, leaving no warning margin.
- Using average latency as an SLI.
- Alerting on causes (CPU, memory, queue depth) instead of symptoms tied to the SLO.
- Aiming for 100% and treating every failure as an emergency.
- Counting client errors (`4xx`) as service failures, or excluding everything inconvenient so the SLI is always green.
- Writing postmortems with "human error" as the root cause and "be more careful" as the action item.
- Having no named incident commander, so five people change production at once.

## Try it

Do [Lab 10: SLO and error budgets](../labs/10-slo-and-error-budgets.md). It generates a synthetic month of request logs with Python and has you compute the SLI, remaining budget and multi-window burn-rate alerts, then tune thresholds.

Thought experiment: for the [metrics and log ingestion case study](../case-studies/14-metrics-and-log-ingestion.md), write two pipeline SLIs (freshness and completeness) with exact good/valid definitions.

## Knowledge check

1. What is the difference between an SLO and an SLA, and which should be stricter?

<details><summary>Answer</summary>

An SLO is an internal target for an SLI over a window. An SLA is a contract with external consequences, such as refunds. The SLO should be stricter so the team gets warning, and spends budget, before the SLA is breached.

</details>

2. An SLO is 99.9% over 30 days. How many minutes of total outage does the budget allow?

<details><summary>Answer</summary>

`43,200 min × 0.001 = 43.2 min`.

</details>

3. The error ratio is 0.5% against a 99.9% SLO. What is the burn rate and how long until a 30-day budget is exhausted?

<details><summary>Answer</summary>

Burn rate `0.005 ÷ 0.001 = 5`. The budget lasts `30 days ÷ 5 = 6 days` at that rate.

</details>

4. Why do multi-window alerts require both a long and a short window to exceed the threshold?

<details><summary>Answer</summary>

The long window shows that a meaningful share of budget has been spent; the short window confirms the problem is still happening. Together they avoid paging on spikes that already ended and let alerts clear quickly after a fix.

</details>

5. Name the four common incident roles and what the incident commander should not do.

<details><summary>Answer</summary>

Incident commander, operations lead, communications lead and scribe (planning). The incident commander coordinates and decides but should not be the person debugging or changing production.

</details>

6. Give an example of toil and one way to reduce it.

<details><summary>Answer</summary>

Manually restarting a stuck consumer every night. Reduce it by fixing the cause (the leak that makes it stuck) or automating detection and restart with a bounded retry, and tracking the toil hours before and after.

</details>

## Summary

- SLIs measure good events over valid events from the user's point of view; SLOs set targets; SLAs add contracts.
- Error budget = `1 − SLO`; a budget policy decides what happens when it runs out.
- Burn rate = error ratio ÷ (1 − SLO); budget consumed = burn × window length ÷ SLO window.
- Page on fast burns (14.4× over 1 h, 6× over 6 h) confirmed by short windows; ticket on slow burns.
- Run incidents with named roles: mitigate first, root cause later.
- Blameless postmortems fix systems, not people, and track action items to completion.

## Further reading

- [Google SRE book, chapter 4: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) — the primary definitions of SLI, SLO and SLA.
- [Google SRE workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/) — derivation of multi-window, multi-burn-rate alerting.
- [Google SRE workbook: Implementing SLOs](https://sre.google/workbook/implementing-slos/) — choosing SLIs per system type and writing error budget policies.
- [Google SRE book, chapter 5: Eliminating Toil](https://sre.google/sre-book/eliminating-toil/) — the definition of toil and the 50% guideline.
- [Google SRE book, chapter 14: Managing Incidents](https://sre.google/sre-book/managing-incidents/) — incident roles and a worked incident.
- [Google SRE book, chapter 15: Postmortem Culture](https://sre.google/sre-book/postmortem-culture/) — blameless postmortems in practice.

## Next

Continue with [Observability](../lessons/20-observability.md), which covers how to collect the signals SLIs are built from. Practise budget math in [Lab 10: SLO and error budgets](../labs/10-slo-and-error-budgets.md).
