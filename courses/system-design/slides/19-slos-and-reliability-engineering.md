---
theme: default
title: "SLOs and Reliability Engineering"
info: "StackShade · System Design · Lesson 19"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/19-slos-and-reliability-engineering.md
---

# SLOs and Reliability Engineering

Lesson 19 · Stage C · Distributed systems and resilience

<!-- Say: Today we define reliability from the user's side, put a number on acceptable failure, and turn that number into alerts that matter. -->

---

# Green dashboard, angry users

<v-clicks>

- Health check pings `/healthz` every minute: always green
- 4% of mobile uploads time out at the edge: invisible
- Pager fires nightly when CPU passes 80%: never hurts anyone

</v-clicks>

<!-- Say: Wrong things measured, wrong things alerted on. SLOs fix both at once. -->

---

# SLI, SLO, SLA

| Term | Meaning | Example |
|---|---|---|
| SLI | good ÷ valid events | successful uploads ÷ all uploads |
| SLO | target over a window | 99.5% over rolling 28 days |
| SLA | contract with penalties | 99% or credits |

SLO stricter than SLA.

<!-- Say: The SLI is a ratio. The SLO is the target. The SLA is what you owe someone if you miss. Keep a margin between SLO and SLA. -->

---

# Choosing SLIs

- **Request-driven:** availability, latency under threshold
- **Pipelines:** freshness, correctness, coverage
- **Storage:** durability, read and write availability

Measure close to users. Use "fraction under X ms", not averages.

<!-- Say: Exclude client errors from valid events. Decide deliberately whether 429s count against you. -->

---

# What each nine buys (30 days)

| SLO | Budget |
|---|---|
| 99% | 432 min |
| 99.5% | 216 min |
| 99.9% | 43.2 min |
| 99.95% | 21.6 min |
| 99.99% | 4.32 min |

Three serial dependencies at 99.9%: at best `0.999^3 ≈ 99.7%`.

<!-- Say: Each nine costs much more than the last. And you cannot be more reliable than your serial dependencies without redundancy or degradation. -->

---

# Error budget policy

<v-clicks>

- Budget left: ship at normal pace
- Budget gone: pause launches, work on reliability
- Risky work is paid from the budget
- Agreed in advance by product and engineering

</v-clicks>

<!-- Say: The budget turns reliability arguments into a rule both sides signed up to. -->

---

# Burn rate

`burn rate = error ratio ÷ (1 − SLO)`

`budget used = burn × alert window ÷ SLO window`

<v-click>

99.9% SLO, 0.5% errors: burn **5**, 30-day budget gone in **6 days**.

</v-click>

<!-- Say: Burn rate one means you spend exactly the budget over the window. Anything above one is a countdown. -->

---

# Multi-window, multi-burn-rate

```mermaid
flowchart LR
  E[Error ratio] --> A{"1h and 5m over 14.4"}
  E --> B{"6h and 30m over 6"}
  E --> C{"3d and 6h over 1"}
  A --> P1[Page]
  B --> P2[Page]
  C --> T[Ticket]
```

<!-- Say: Both windows must be over threshold. The long window proves real spend. The short window proves it is still happening, so the alert clears fast after a fix. -->

---

# Where 14.4 comes from

30-day window = 720 h

<v-clicks>

- 2% of budget in 1 h: `0.02 × 720 ÷ 1 = 14.4`
- 5% in 6 h: `0.05 × 720 ÷ 6 = 6`
- 10% in 72 h: `0.10 × 720 ÷ 72 = 1`

</v-clicks>

<!-- Say: These are not magic numbers. Pick how much budget loss is worth a page, and the threshold follows. -->

---

# Worked example

50 M uploads per 30 days, SLO 99.5%: budget **250,000** failures.

<v-clicks>

- Bad deploy, 6% errors for 45 min: burn 12, **1.25%** of budget, no page
- Full outage: burn 200, page after **about 4.3 min**
- Unfixed full outage empties the budget in **3.6 h**

</v-clicks>

<!-- Say: The 45-minute partial failure did not page, and that is by design: it cost about one percent of the month. Catch that with canary checks at deploy time, not a twitchier pager. -->

---

# Toil

Manual, repetitive, automatable, tactical, no enduring value, grows with scale.

<v-click>

Cap it at about **50%** of SRE time. Measure it.

</v-click>

<!-- Say: If toil grows linearly with traffic, your team will drown. Engineering time removes toil permanently. -->

---

# Incident roles

<v-clicks>

- **Incident commander:** owns priorities, does not debug
- **Operations lead:** the only hands on production
- **Communications lead:** regular updates
- **Scribe:** timeline and follow-ups

</v-clicks>

Mitigate first. Root cause later.

<!-- Say: Declare early. A cancelled incident is cheap; a late one is expensive. -->

---

# Blameless postmortems

- Impact, timeline, contributing factors
- What went well, what went badly, where we got lucky
- Action items with owners and dates
- Ask "how did the system allow this?", not "who did it?"

<!-- Say: Blame makes people hide information. Blamelessness surfaces it, and that is how the system gets safer. -->

---

# Recap

- SLIs: good over valid, measured near users
- SLO stricter than SLA; budget = `1 − SLO`
- Burn rate tells you how fast you are spending
- Page on 14.4x and 6x with short-window confirmation
- Named incident roles, blameless postmortems

<!-- Say: Reliability is a product decision with a number on it. -->

---

# Next

**Lesson 20: Observability**

Practise now: Lab 10, SLO and error budgets

<!-- Say: Next we collect the signals that SLIs are built from: logs, metrics and traces. -->
