---
title: "Capacity and cost modelling"
subtitle: "Lesson 28 · Design at scale and practice"
---

<!-- layout: title -->
# Capacity and cost modelling
From estimates to fleet sizes and a monthly bill

???
Estimates only matter when they turn into decisions. In this lesson we convert load into servers and storage, then into a monthly bill, and then find the few changes that cut it the most. Every price you will see is illustrative.

---

<!-- layout: numbers -->
# Finance asks two questions
- **10M** daily active users
- **~17,400 req/s** at peak
- **1 TB/day** of new photos
- **$?** per month, and how many servers

???
Our photo app has solid estimates. Finance wants a server count and a monthly cost. The team guesses twenty thousand dollars, mostly servers. We will see why that guess is wrong in both size and shape.

---

<!-- layout: diagram -->
# A chain of named assumptions
```mermaid
flowchart LR
  U["Users"] --> L["Load"]
  L --> C["Per-unit capacity"]
  C --> H["Headroom"]
  H --> F["Fleet and storage"]
  F --> B["Monthly bill"]
```
Every arrow multiplies by one assumption you can challenge.

???
A cost model is a pipeline. Users become load, load divided by per-unit capacity becomes a fleet, headroom makes it safe, and unit prices turn it into a bill. Write each assumption down so anyone can change one and see the effect.

---

<!-- layout: numbers -->
# Why not run servers at 100%?
- **60%** utilisation: latency about 2.5× service time
- **80%** utilisation: about 5×
- **90%** utilisation: about 10×

???
In the simplest queue model, time in the system is service time divided by one minus utilisation. Real servers behave better, but the curve has the same shape. So we plan at a target utilisation, here 60 percent of the load-tested limit.

---

<!-- layout: bullets -->
# Three kinds of headroom
- **Target utilisation**: absorb normal bursts
- **Failure**: survive losing a zone, region or cell
- **Growth**: cover the lead time to get capacity
- Never merge them into one vague fudge factor

???
Keep headroom honest by separating its reasons. Target utilisation protects latency. Failure headroom keeps you up when a zone dies. Growth headroom covers the weeks it takes to raise quotas or buy reservations.

---

<!-- layout: diagram -->
# Sizing the API fleet
```mermaid
flowchart TD
  P["17,400 req/s peak"] --> T["600 req/s per server"]
  T --> N["29 servers"]
  N --> Z["x1.5 for zone loss"]
  Z --> R["45 servers, 15 per zone"]
```
Measured limit, target utilisation, failure headroom, round to zones.

???
One server holds a thousand requests per second in our load test, so it plans for six hundred. That gives twenty-nine servers. To survive losing one of three zones we need one and a half times that, rounded to forty-five, fifteen per zone.

---

<!-- layout: anim -->
# Fill in the fleet plan

```anim
{
  "type": "table",
  "title": "API fleet plan",
  "columns": ["Step", "Value"],
  "frames": [
    { "rows": [["Per server at 60%", "600 req/s"]], "caption": "A 1,000 req/s server plans for 600 at 60%." },
    { "rows": [["Per server at 60%", "600 req/s"], ["Servers for 17,400", "29"]], "highlight": [[1, 1]], "caption": "Peak load needs 29 servers." },
    { "rows": [["Per server at 60%", "600 req/s"], ["Servers for 17,400", "29"], ["Survive zone loss", "45"]], "highlight": [[2, 1]], "caption": "Times 1.5, rounded to zones: 45 servers." }
  ]
}
```

One assumption per row.

???
Each row of the plan applies one assumption. A thousand requests per second measured, at a sixty percent target, gives six hundred per server. The peak of 17,400 needs twenty-nine servers. Surviving a zone loss takes one and a half times that, rounded to forty-five.

---

<!-- layout: code -->
# Little's law sizes pools
```text
L = λ × W
in flight   = 17,400 req/s × 0.050 s = 870
db conns    = 17,400 req/s × 0.010 s = 174
```

???
Little's law says items in a system equal arrival rate times time spent. It sizes counted things: threads, in-flight requests, database connections. If each request holds a connection for ten milliseconds, about 174 connections are busy at peak.

---

<!-- layout: bullets -->
# Four families on every bill
- **Compute**: instance-hours, vCPU-seconds, invocations
- **Storage**: GB-month, accumulates every day
- **Data transfer**: GB out, cross-zone, cross-region
- **Managed services**: nodes, messages, GB ingested

???
Each family has its own billing unit, and the unit tells you what drives the cost. Storage is special because it accumulates. Data transfer follows bytes per response and cache hit ratio.

---

<!-- layout: numbers -->
# The month-12 bill, illustrative
- **$97,200** total per month
- **$60,000** CDN egress alone, 62%
- **~69%** all data transfer lines together
- **~8%** all compute

???
Running the model gives about ninety-seven thousand dollars a month. Data transfer is about sixty-nine percent of it. Compute, which the team expected to dominate, is about eight percent.

---

<!-- layout: statement -->
# Cost follows bytes, not CPUs
About one cent per daily active user per month

???
For media products, bytes moved to users dominate. Unit economics turn the total into something the business can compare with revenue: here about one cent per daily active user per month.

---

<!-- layout: bullets -->
# Biggest levers first
- Smaller images, 100 KB to 60 KB: save **~$24,600**
- Sample success logs to 10%: save **~$6,700**
- Tier photos older than 90 days: save **~$2,700**
- Commit to baseline compute: save **~$2,300**

???
Sort line items by cost and work from the top. Image size beats everything. Log sampling keeps all errors and a tenth of successes. Tiering and commitments add a few thousand more. Together, about 37 percent off, mostly without touching servers.

---

<!-- layout: anim -->
# Savings by lever

```anim
{
  "type": "bars",
  "title": "Monthly savings per lever",
  "unit": "USD per month",
  "max": 25000,
  "frames": [
    { "bars": [{ "label": "Smaller images", "value": 24600 }], "caption": "Smaller images save about $24,600." },
    { "bars": [{ "label": "Smaller images", "value": 24600 }, { "label": "Log sampling", "value": 6700 }], "caption": "Log sampling adds about $6,700." },
    { "bars": [{ "label": "Smaller images", "value": 24600 }, { "label": "Log sampling", "value": 6700 }, { "label": "Storage tiering", "value": 2700 }, { "label": "Commit compute", "value": 2300 }], "highlight": ["Smaller images"], "caption": "Tiering and commitments add $5,000; images dominate." }
  ]
}
```

One lever on bytes beats the other three combined.

???
Watch the bars grow in order of size. Smaller images alone save about twenty-four thousand six hundred dollars a month. Log sampling, tiering and a compute commitment together save less than that. The bill drops from about ninety-seven thousand to about sixty-one thousand dollars.

---

<!-- layout: bullets -->
# Replacing illustrative prices
- Name each line's billing unit
- Fix region and record the check date
- Read official pricing pages or calculators
- Apply tiers and the discounts you really have
- Add support, NAT, backups, inter-region traffic
- Calibrate every line against the first real bill

???
The structure of the model lasts; the prices do not. Swap each price for a dated, regional list price, apply volume tiers and real discounts, add the items calculators forget, and then compare line by line with the first invoice.

---

<!-- layout: compare -->
# Pricing models
## Commit or reserve
- Big discount on a stable floor
- Pay even if unused
- Commit to the floor, not the forecast
## Spot or preemptible
- Deepest discount
- Reclaimed at short notice
- Fits checkpointed queue workers

???
Commitments suit a baseline you are sure of. Spot capacity suits interruptible work like our image workers, which read from a queue and can retry. Keep list and discounted prices side by side so the commitment risk is visible.

---

<!-- layout: bullets -->
# Failure modes
- Sizing for average, not peak
- No failure headroom: a zone loss saturates the rest
- Quotas and connection limits below the plan
- A retry bug or debug logging spikes one line

???
Plans fail in predictable ways. Check quotas and limits as part of the plan, and set budget alerts per line item so a runaway bug shows up in a day, not at the end of the month.

---

<!-- layout: quiz -->
# 9,000 req/s, 750 per server, 60% target, survive 1 of 3 zones. Servers?
- 12
- 20
- 30 (correct)
- 45

???
Each server plans for 450 requests per second, so we need twenty. Surviving one of three zones multiplies by one and a half, giving thirty servers, ten per zone.

---

<!-- layout: recap -->
# Recap
- Write the model as named assumptions
- Plan at a target utilisation, plus failure and growth headroom
- Use Little's law for pools and concurrency
- Storage accumulates; model month 12, not month 1
- Find the dominant line and pull that lever first
- Replace illustrative prices with dated real ones

???
A model with named assumptions is one people trust and improve. Next lesson turns all of the course into a repeatable method for running a 45-minute design.
