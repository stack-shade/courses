---
title: "Reliability, SLOs and error budgets"
slug: "21-reliability-slos-and-error-budgets"
number: 21
module: "production"
summary: "SLIs, SLOs, SLAs, availability math, redundancy and error budgets."
objectives:
  - "Write SLIs and SLOs for a user journey"
  - "Calculate availability of serial and redundant components"
  - "Use an error budget to make release decisions"
prerequisites: ["02-requirements-and-quality-attributes", "16-partial-failure-timeouts-and-retries"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Site Reliability Engineering, Chapter 4: Service Level Objectives"
    url: "https://sre.google/sre-book/service-level-objectives/"
  - title: "Site Reliability Engineering, Chapter 3: Embracing Risk"
    url: "https://sre.google/sre-book/embracing-risk/"
  - title: "The Site Reliability Workbook, Chapter 2: Implementing SLOs"
    url: "https://sre.google/workbook/implementing-slos/"
  - title: "The Site Reliability Workbook: Example Error Budget Policy"
    url: "https://sre.google/workbook/error-budget-policy/"
  - title: "The Calculus of Service Availability (ACM Queue)"
    url: "https://queue.acm.org/detail.cfm?id=3096459"
---

## Why this matters

A small online shop runs a checkout flow. The product team says "checkout must always work". The engineering team hears "100% availability" and freezes every release out of fear. Six weeks later, customers still complain, because checkout was "up" on every dashboard but took 9 seconds to respond during the evening peak.

Two things went wrong. Nobody agreed on what "working" means, or on how much failure is acceptable. "Always" is not a target. No system with a network, a database and a third-party payment provider reaches 100%.

Here is the arithmetic that makes the problem concrete. Assume a 30-day month, which is 43,200 minutes:

| Target | Allowed bad time per 30 days | Allowed bad time per year |
|---|---|---|
| 99% | 432 minutes (7.2 hours) | 87.6 hours |
| 99.5% | 216 minutes (3.6 hours) | 43.8 hours |
| 99.9% | 43.2 minutes | 8.76 hours |
| 99.95% | 21.6 minutes | 4.38 hours |
| 99.99% | 4.32 minutes | 52.6 minutes |
| 99.999% | 26 seconds | 5.26 minutes |

At 99.99% a single slow database failover that takes 5 minutes blows the whole month. At 99.9% you can absorb that failover and still ship. Picking the number is a business decision with engineering consequences, and this lesson teaches you to make it on purpose.

## Mental model

Think of reliability as a **budget you spend**, not a property you have.

You start each window (say 30 days) with a fixed allowance of failure: the **error budget**. Every failed or too-slow request spends a little of it. Outages spend a lot. Risky releases, experiments and migrations also spend it, because they sometimes break things. When the budget is healthy, you spend it on speed. When it runs out, you stop spending and invest in reliability until it recovers.

```mermaid
flowchart LR
  U["User journey"] --> SLI["SLI: good events / valid events"]
  SLI --> SLO["SLO: target, e.g. 99.9% over 30 days"]
  SLO --> EB["Error budget: 0.1% of events"]
  EB --> D{"Budget left?"}
  D -->|"Yes"| SHIP["Ship features, take risks"]
  D -->|"No"| FIX["Freeze risky changes, fix reliability"]
  SLO --> SLA["SLA: looser external promise with penalties"]
```

Notice the direction of the arrows. The user journey comes first. The measurement (SLI) is derived from it. The target (SLO) is set on the measurement. The budget falls out of the target automatically. The SLA, the contract with customers, hangs off the side and is deliberately looser than the SLO.

## SLIs, SLOs and SLAs

Three terms, often confused. Keep them apart.

### SLI: what you measure

A **service level indicator** is a measurement of how users experience the service. The most useful form is a ratio:

```text
SLI = good events / valid events
```

Every SLI then lands between 0% and 100%. Common types:

| SLI type | Good event means | Typical source |
|---|---|---|
| Availability | Request returned a non-5xx response | Load balancer logs |
| Latency | Request completed in under a threshold, e.g. 300 ms | Server or load balancer histograms |
| Freshness | Data read was updated less than N minutes ago | Pipeline timestamps |
| Correctness | Output matched the expected result | Probers, reconciliation jobs |
| Durability | Stored object can still be read | Background scrubbers |

"Valid events" matters. Exclude requests that the service should reject, such as malformed input that gets a 400, or health checks. Decide upfront whether a 429 (rate limited) counts as bad. If you return 429 because your own capacity is low, it is a failure from the user's view. If the client exceeded a fair quota, it is not.

Measure as close to the user as you can afford. An in-app metric misses requests that never reached the app. Load balancer logs catch more. Synthetic probes and client telemetry catch the most, but are noisier.

### Latency SLIs use thresholds, not averages

An average hides the slow tail. If 95 requests take 50 ms and 5 take 4 seconds, the mean is about 250 ms, which describes nobody. Write "proportion of requests faster than a threshold", for example 99% under 800 ms. It is a ratio, so the same budget math applies.

### SLO: the target

A **service level objective** is a target for an SLI over a window:

> 99.9% of valid checkout requests over a rolling 30 days return a non-5xx response in under 800 ms.

Four parts: the SLI, the threshold, the target percentage and the window. Leave any of them out and the SLO cannot be checked.

A **rolling** window (the last 30 days) matches how users remember pain. A **calendar** window resets on the 1st: handy for reports, but a bad day on the 31st vanishes a day later. Most teams alert on rolling windows.

How to pick the number:

1. Look at what you achieved over the last few months. Do not promise much more than that.
2. Ask what users notice. Users on mobile networks rarely tell 99.99% from 99.95% apart, because their own connection fails more often.
3. Check what the dependencies allow (next section).
4. Start a little loose and tighten later. Loosening an SLO after people relied on it is painful.

### SLA: the contract

A **service level agreement** is a promise to customers with a consequence, usually service credits. It should be looser than the internal SLO, so you see trouble and react before you owe money. For example: SLO 99.95% internally, SLA 99.9% in the contract. The gap is your safety margin.

Internal platforms rarely have an SLA, yet they need SLOs, because other teams build on them.

## Availability math

Before you commit to a target, check whether the architecture can reach it. Two rules cover most cases. Both assume that component failures are **independent**, which is the assumption most likely to be false. We return to that below.

### Serial components multiply

If a request must pass through every component, and any one failing fails the request, the components are in series. Availabilities multiply:

```text
A_total = A1 × A2 × ... × An
```

```mermaid
flowchart LR
  C["Client"] --> LB["Load balancer 99.99%"]
  LB --> APP["Checkout service 99.95%"]
  APP --> DB["Database 99.95%"]
  APP --> PAY["Payment provider 99.9%"]
```

Every arrow here is a hard dependency. The total is:

```text
0.9999 × 0.9995 × 0.9995 × 0.999 = 0.99790 (99.79%)
```

That is about 90.7 minutes of expected bad time per 30 days. Not one component was below 99.9%, yet the chain is. Serial chains are always worse than their weakest link.

Depth makes it worse: ten serial dependencies at 99.9% give 0.999^10 = 99.0%. Deep synchronous call graphs are hard to make reliable.

A useful rule of thumb from Google's "Calculus of Service Availability": each critical dependency should be roughly **an order of magnitude** more available than the service that depends on it, or the service must be designed to tolerate that dependency failing. A 99.9% service should not have hard dependencies at 99.9%.

### Parallel (redundant) components

If you have n replicas and the request succeeds as long as at least one works, the system fails only when all fail together:

```text
A_total = 1 − (1 − A)^n
```

Two independent replicas at 99.5% each:

```text
1 − (0.005)^2 = 1 − 0.000025 = 0.999975 (99.9975%)
```

Redundancy is powerful: two mediocre components beat one excellent one, *if* the assumptions hold.

```mermaid
flowchart LR
  APP["Checkout service"] --> R{"Router or failover"}
  R --> P1["Provider A 99.9%"]
  R --> P2["Provider B 99.9%"]
```

The diagram shows the catch: a new box appeared. Redundancy always needs something that detects failure and switches traffic. That router, health check or failover script is now in series with the redundant pair, and it has its own availability.

### Why the formulas lie

The parallel formula is optimistic for three reasons:

- **Correlated failures.** Two replicas in the same rack, zone, region, software version or config push fail together. A bad deploy rolled to both replicas makes `(1 − A)^n` meaningless. Real redundancy needs independent failure domains: different zones, staged rollouts, sometimes different vendors.
- **Failover time.** Detection plus switchover is not instant. If a database failover takes 60 seconds and happens four times a month, that is 4 minutes of bad time that the formula ignores. At 99.99%, that alone uses almost the whole budget.
- **Capacity.** Two replicas each running at 70% load cannot absorb each other's traffic. When one fails, the survivor overloads. Redundancy only counts if the survivors can carry the load (N+1 or N+2 provisioning).

Use the formulas to find dead ends fast, then reason about correlation and failover time explicitly.

### Soft dependencies do not multiply

If the recommendations widget fails and the product page still renders without it, recommendations are a **soft dependency**: their failures do not spend the page's budget. Turning hard dependencies into soft ones with timeouts, fallbacks and cached values is often cheaper than adding nines. Lesson 23 covers degradation.

## Error budgets and how to spend them

The error budget is simply `1 − SLO`, applied to your events or time.

- **Request-based:** 99.9% over 30 days with 2,000,000 valid checkout requests means 2,000 requests may fail.
- **Time-based:** 99.9% over 30 days means 43.2 bad minutes, where a "bad minute" is one in which the SLI fell below a threshold.

Request-based budgets match user impact: a 3 a.m. outage spends less than one at peak. Time-based budgets are easier to explain and suit low-traffic services, where a few failures swing a ratio wildly.

### The budget is a decision tool

The error budget turns the argument "is it safe to ship?" into a number. Product and operations agree on the SLO in advance. Then:

- Budget remaining: releases go ahead at normal pace. Teams may take on risky work such as migrations or experiments.
- Budget burning fast: slow down, add review, shrink rollout steps.
- Budget exhausted: stop non-urgent releases. Work goes to reliability fixes until the rolling window recovers.

This only works if the rules are written down and agreed before the bad month, not negotiated during it. That written agreement is the **error budget policy**.

```mermaid
stateDiagram-v2
  [*] --> Healthy
  Healthy --> Caution: "more than 50% spent"
  Caution --> Healthy: "window recovers"
  Caution --> Frozen: "100% spent"
  Frozen --> Caution: "budget positive again"
  Frozen --> Frozen: "only fixes and security patches ship"
```

The thresholds are an example. What matters is that the measured budget triggers transitions, not opinions in a meeting.

### What a policy contains

A short error budget policy names:

1. The SLOs it covers and where they are measured.
2. What happens at each threshold (caution, freeze).
3. Exceptions: security fixes, legal deadlines, and changes that improve reliability are usually allowed during a freeze.
4. A postmortem rule, for example "any single incident that spends more than 20% of the budget gets a written postmortem".
5. Who decides disputes, so arguments escalate to a named person instead of stalling.

### Too much budget left is also a signal

Spending 5% of the budget every quarter means the SLO is too loose or you are moving too slowly. Users who see 99.999% every month start to depend on it, and a later return to the promised 99.9% feels like an outage. Google's SRE book describes a service that took planned downtime for this reason, so consumers would not build on reliability nobody had promised.

## Worked example

**Scenario.** You own checkout for a mid-sized online shop. Numbers are illustrative.

- Traffic: 2,000,000 checkout attempts per 30 days, peaking at 40 requests per second in the evening.
- Business ask: "checkout should be at least as reliable as our payment provider's SLA of 99.9%."
- Architecture: the serial chain from the diagram above.

**Step 1: write the SLIs.**

- Availability SLI: proportion of valid checkout `POST` requests, measured at the load balancer, that return a non-5xx status. Valid excludes 4xx caused by bad input.
- Latency SLI: proportion of valid checkout requests that complete in under 800 ms, measured at the load balancer.

**Step 2: set SLOs.** Availability 99.9% over a rolling 30 days. Latency 99% under 800 ms over a rolling 30 days. History shows the latency SLI has sat at 99.3% for three months, so 99% is achievable without heroics.

**Step 3: compute the budget.** 0.1% of 2,000,000 = **2,000 failed checkouts** per 30 days. In time terms, about **43.2 minutes**.

**Step 4: check the architecture can meet it.** Serial chain:

```text
0.9999 × 0.9995 × 0.9995 × 0.999 = 0.99790  →  about 90.7 bad minutes per 30 days
```

The design cannot meet 99.9%, before a single bad deploy. The payment provider alone spends the whole budget, because its SLA equals our SLO.

**Step 5: add redundancy where it pays most.** Add a second payment provider with automatic failover. Assuming independent failures and ignoring failover time:

```text
payment pair = 1 − (0.001)^2 = 0.999999
total = 0.9999 × 0.9995 × 0.9995 × 0.999999 = 0.99890  →  about 47.5 minutes
```

Better, still over 43.2 minutes. Next weakest: the database at 99.95%. Add a synchronous standby in another zone with automatic failover, again assuming independence:

```text
database pair = 1 − (0.0005)^2 = 0.99999975
total = 0.9999 × 0.9995 × 0.99999975 × 0.999999 = 0.99940  →  about 26.0 minutes
```

Now the design has about 17 minutes of headroom under the 43.2-minute budget.

```anim
{
  "type": "bars",
  "title": "Expected bad minutes per 30 days",
  "unit": "min",
  "frames": [
    { "bars": [{ "label": "Budget (99.9%)", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }], "highlight": ["Serial chain"], "caption": "The serial chain expects 90.7 bad minutes, over the 43.2-minute budget." },
    { "bars": [{ "label": "Budget (99.9%)", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }, { "label": "+2nd payment", "value": 47.5 }], "highlight": ["+2nd payment"], "caption": "A second payment provider cuts it to 47.5 minutes, still over budget." },
    { "bars": [{ "label": "Budget (99.9%)", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }, { "label": "+2nd payment", "value": 47.5 }, { "label": "+DB standby", "value": 26.0 }], "highlight": ["+DB standby"], "caption": "A database standby brings it to 26.0 minutes, under budget." }
  ]
}
```

Notice that each fix targets the weakest remaining link, and only the second fix gets under the budget line.

**Step 6: be honest about the assumptions.** If each database failover causes 45 seconds of errors and happens twice a month, add 1.5 minutes. The payment failover router is a new serial component. The checkout service is now the weakest link, spending about 21.6 of the 26 minutes alone. Invest there next: zone-spread replicas and safer deploys.

**Step 7: use the budget.** In week two, a bad config push causes 1,400 failed checkouts before rollback. That is 70% of the 2,000-request budget with 16 days left in the rolling window. Under the policy:

- Above 50% spent: the team moves to the caution state. Rollouts go to 1% of traffic first and bake for an hour.
- The incident spent more than 20% in one go, so it gets a postmortem. The action item: validate config changes in a canary before global push.
- If another 600 checkouts fail, the budget is gone and feature releases freeze until the window rolls past the incident.

```anim
{
  "type": "table",
  "title": "Spending the 2,000-request budget",
  "columns": ["Event", "Failed so far", "Budget spent", "Policy state"],
  "frames": [
    { "rows": [["Window start", "0", "0%", "Healthy"]], "caption": "The window starts with all 2,000 failed checkouts available." },
    { "rows": [["Window start", "0", "0%", "Healthy"], ["Bad config push", "1,400", "70%", "Caution"]], "highlightRows": [1], "caption": "One config push spends 70%, past the 50% caution threshold." },
    { "rows": [["Window start", "0", "0%", "Healthy"], ["Bad config push", "1,400", "70%", "Caution"], ["600 more fail", "2,000", "100%", "Frozen"]], "highlightRows": [2], "caption": "Another 600 failures empty the budget and freeze feature releases." }
  ]
}
```

Notice that the measured spend, not a meeting, moves the team from one state to the next.

The policy did not need a meeting to decide any of this.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Tight SLO (99.99%) | Users rarely see failures | 4.3 min/month budget; needs multi-zone everything, fast automated failover, slow careful releases | Payments, auth, core platforms other services build on |
| Moderate SLO (99.9%) | Room for weekly releases and the occasional failover | Users see roughly 43 minutes of trouble a month in the worst case | Most user-facing products |
| Loose SLO (99%–99.5%) | Cheap, fast iteration | Visible failures; dependents need their own fallbacks | Internal tools, batch jobs, early-stage products |
| Request-based budget | Matches user impact; quiet hours count less | Noisy at low traffic | High, steady traffic |
| Time-based budget | Easy to explain and report | Treats a 3 a.m. blip like a peak outage | Low traffic, or contractual uptime reporting |
| Redundancy | Big availability gains per component | Cost, failover logic, capacity headroom, correlated failure risk | A hard dependency limits your SLO |
| Make a dependency soft | Removes it from the serial product | Needs fallbacks, caches and degraded UX | The feature can be missing for a while |

Failure modes to watch:

- **Measuring the wrong place.** An in-app SLI reads 100% while the load balancer returns 502s.
- **Correlated redundancy.** Replicas share a zone, config or release train. The formula promised six nines; you got the single-replica number.
- **SLOs nobody uses.** No decision changes when the budget burns. Without a policy, an SLO is decoration.
- **Too many SLOs.** Forty per service means none gets attention. Start with two or three per critical journey.

## Common mistakes

- **Promising 100%:** it is unreachable and freezes change. Pick a target below what users can tell apart from perfect.
- **Setting the SLA equal to the SLO:** you only learn about trouble once you owe credits. Keep the SLA looser than the SLO.
- **Copying another company's nines:** their users, dependencies and costs differ. Start from your own history and your users' tolerance.
- **Ignoring dependencies:** a 99.95% SLO over a 99.9% hard dependency is fiction. Multiply the chain before you commit.
- **Counting client errors as failures:** a flood of malformed requests then "breaks" your SLO. Define valid events and exclude rejections the user caused.
- **Writing the error budget policy during the incident:** the rules then bend to the loudest voice. Agree on thresholds and actions in advance.
- **Trusting the parallel formula blindly:** it assumes independence and instant failover. Add failover time and shared failure domains to the estimate.

## In an interview

Reliability comes up as "how available should this be?" or "what happens when X fails?". A weak answer says "five nines" and adds replicas everywhere.

A strong answer:

1. Names the critical user journey and writes an SLI for it, including where it is measured.
2. Picks an SLO and translates it into minutes or requests, for example "99.9% is about 43 minutes a month".
3. Multiplies the serial chain to show whether the design can meet it, and names the weakest link.
4. Adds redundancy or makes dependencies soft where it pays most, and states the independence assumption.
5. Mentions the error budget as the release-decision tool.

Likely follow-ups:

- *"Why not just aim for 99.999%?"* Each extra nine typically needs much more redundancy, automation and release caution, and 26 seconds a month leaves no room for a single human-driven failover. Most users cannot tell the difference from 99.99% because their own networks fail more often.
- *"Your two replicas are each 99.9%. Is the pair 99.9999%?"* Only if failures are independent and failover is instant. In the same zone or on the same release, they fail together. Add failover time and shared-cause failures.
- *"What do you do when the budget runs out?"* Follow the pre-agreed policy: freeze risky releases, prioritise the fixes from the postmortems, and resume when the rolling window recovers.

## Practice

1. A search API calls three services in series: an auth service at 99.99%, an index service at 99.9% and a ranking service at 99.95%. What is the expected availability, and how many bad minutes is that in a 30-day month?

> [!TIP]
> **Answer:** 0.9999 × 0.999 × 0.9995 ≈ 0.99840, so 99.84%. That is (1 − 0.99840) × 43,200 ≈ 69 bad minutes per 30 days. The index service is the weakest link and spends about 43 of those minutes on its own.

2. Your SLO is 99.95% over 30 days and you serve 10,000,000 valid requests in that window. A deploy causes 3,000 errors. What fraction of the budget did it spend?

> [!TIP]
> **Answer:** The budget is 0.05% of 10,000,000 = 5,000 requests. 3,000 / 5,000 = 60% of the budget, spent by one deploy. Under a typical policy that triggers a postmortem and the caution state.

3. You run a 99.9% service with one hard dependency at 99.9%. Give two ways to make the SLO reachable and the cost of each.

> [!TIP]
> **Answer:** (a) Add a redundant, independent instance of the dependency with failover: up to about 99.9999% for that link if failures are independent, at the cost of a second integration, failover logic and capacity. (b) Make the dependency soft with a cache or fallback, so its failures do not fail your requests: cheaper, but users may see stale or reduced results during its outages.

## Recap

- An SLI is good events over valid events, measured as close to users as you can afford.
- An SLO adds a threshold, a target and a window. An SLA is a looser contract with penalties.
- Error budget = 1 − SLO. At 99.9%, 99.95% and 99.99% over 30 days it is 43.2, 21.6 and 4.32 minutes.
- Serial availabilities multiply, so chains are worse than their weakest link.
- Redundancy uses 1 − (1 − A)^n, but only with independent failures, fast failover and spare capacity.
- Turning hard dependencies into soft ones is often cheaper than adding nines.
- A written error budget policy turns "should we ship?" into a measured decision.

## Further reading

- [Site Reliability Engineering, Chapter 4: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/): the original definitions of SLI, SLO and SLA, with guidance on choosing targets.
- [Site Reliability Engineering, Chapter 3: Embracing Risk](https://sre.google/sre-book/embracing-risk/): why 100% is the wrong target and how error budgets resolve the speed-versus-stability conflict.
- [The Site Reliability Workbook, Chapter 2: Implementing SLOs](https://sre.google/workbook/implementing-slos/): a hands-on walk through SLI specification, measurement points and windows.
- [The Site Reliability Workbook: Example Error Budget Policy](https://sre.google/workbook/error-budget-policy/): a real policy document you can adapt.
- [The Calculus of Service Availability (ACM Queue)](https://queue.acm.org/detail.cfm?id=3096459): the math of dependencies, including the order-of-magnitude rule and how to tolerate weaker dependencies.
