---
title: "Reliability, SLOs and error budgets"
subtitle: "Decide how reliable to be, then spend the rest on speed"
---

<!-- layout: title -->
# Reliability, SLOs and error budgets
Decide how reliable to be, then spend the rest on speed

???
This lesson is about turning "it must always work" into numbers a team can act on. We will define SLIs, SLOs and SLAs, do the availability math for real architectures, and use error budgets to decide when to ship. By the end you can tell whether a design can even reach its target.

---

<!-- layout: statement -->
# "Always up" is not a target
No real system with a network, a database and a vendor reaches 100%.

???
Teams that promise one hundred percent freeze every release out of fear, and still miss. The useful question is how much failure users will tolerate. Once you answer that, everything else in this lesson follows.

---

<!-- layout: numbers -->
# What each target allows per 30 days
- **43.2 min** at 99.9%
- **21.6 min** at 99.95%
- **4.32 min** at 99.99%
- **26 s** at 99.999%

???
A thirty-day month is forty-three thousand two hundred minutes. At three nines you get forty-three minutes of trouble. At four nines you get just over four minutes, which one slow database failover can use up. Memorise these three numbers; they come up in every design review.

---

<!-- layout: diagram -->
# The chain from users to budget
```mermaid
flowchart LR
  U["User journey"] --> SLI["SLI"]
  SLI --> SLO["SLO target"]
  SLO --> EB["Error budget"]
  SLO --> SLA["SLA: looser contract"]
```
Start from the journey, never from the dashboard.

???
Here is the whole idea in one picture. The user journey defines what you measure. The target sits on that measurement, and the budget falls out of the target. The SLA is a looser external promise hanging off the side.

---

<!-- layout: bullets -->
# SLI: good events over valid events
- Availability: non-5xx responses at the load balancer
- Latency: share of requests under **800 ms**, not the average
- Freshness and correctness for pipelines and data
- Exclude invalid traffic like malformed requests and health checks
- Measure as close to the user as you can

???
An SLI is a ratio, so it always lands between zero and one hundred percent. Latency SLIs use a threshold because averages hide the slow tail. Decide upfront what counts as valid, or a flood of bad client requests will break your SLO for you.

---

<!-- layout: compare -->
# SLO versus SLA
## SLO (internal)
- Target plus window, e.g. **99.95%** over 30 days
- Drives engineering decisions
- Tightened as you learn
## SLA (external)
- Contract with credits or penalties
- Looser, e.g. **99.9%**
- The gap is your warning margin

???
The SLO is the number your team steers by. The SLA is what you owe customers money for missing. Keep the SLA looser so you see trouble and react before it costs you. Internal platforms often have SLOs and no SLA at all.

---

<!-- layout: section -->
# Availability math
Can the design reach the target at all?

???
Before you commit to a target, multiply the architecture. Two formulas cover almost everything. Both assume independent failures, which is the part to question.

---

<!-- layout: diagram -->
# Serial components multiply
```mermaid
flowchart LR
  LB["LB 99.99%"] --> APP["App 99.95%"]
  APP --> DB["DB 99.95%"]
  APP --> PAY["Payments 99.9%"]
```
Total 99.79%, about 90.7 bad minutes per 30 days.

???
Every arrow is a hard dependency, so the availabilities multiply. Point nine nine nine nine times point nine nine nine five twice times point nine nine nine gives ninety-nine point seven nine percent. No single part is below three nines, yet the chain is. A chain is always worse than its weakest link.

---

<!-- layout: code -->
# Redundancy: one minus all failing
```text
A_total = 1 - (1 - A)^n

two replicas at 99.5%:
1 - 0.005^2 = 0.999975   (99.9975%)

two providers at 99.9%:
1 - 0.001^2 = 0.999999   (99.9999%)
```

???
With redundancy the system fails only when every copy fails at once. Two mediocre replicas beat one excellent one on paper. The words "on paper" are doing a lot of work, as the next slide shows.

---

<!-- layout: bullets -->
# Why the parallel formula lies
- **Correlated failures**: same zone, config or release breaks both
- **Failover time**: 60 s, four times a month, is 4 minutes
- **Capacity**: survivors must carry the full load
- The failover router is a new serial component

???
The formula assumes independent failures and instant failover. A bad deploy pushed to both replicas makes it meaningless. Failover takes time, and at four nines a few failovers use the whole budget. Treat the formula as an upper bound.

---

<!-- layout: statement -->
# Make dependencies soft before adding nines
A failure that the page survives does not spend its budget.

???
If recommendations fail and the product page still renders, recommendations are a soft dependency. Timeouts, fallbacks and caches move a component out of the serial product. That is often cheaper than making the dependency more reliable.

---

<!-- layout: section -->
# Error budgets
A shared number for the ship-or-wait argument

???
Now we turn the target into a decision tool. The budget is one minus the SLO, counted in requests or minutes.

---

<!-- layout: diagram -->
# A policy as states
```mermaid
stateDiagram-v2
  [*] --> Healthy
  Healthy --> Caution: "over 50% spent"
  Caution --> Frozen: "100% spent"
  Frozen --> Caution: "budget positive"
  Caution --> Healthy: "window recovers"
```
Agree on the thresholds before the bad month.

???
An error budget policy says what happens at each level of spend. Healthy means ship at normal pace. Caution means smaller rollout steps. Frozen means only fixes and security patches ship until the rolling window recovers. The key is that the measurement moves you between states, not a meeting.

---

<!-- layout: numbers -->
# Worked example: checkout
- **2,000,000** checkouts per 30 days
- **2,000** failures allowed at 99.9%
- **99.94%** after adding a second payment provider and DB standby
- **1,400** failures from one bad config push, 70% of budget

???
The original chain gave ninety-nine point seven nine percent, which cannot meet the target. A second payment provider and a database standby bring it to about ninety-nine point nine four percent, with seventeen minutes of headroom. Then one config push spends seventy percent of the budget, so the policy moves the team into caution and requires a postmortem.

---

<!-- layout: anim -->
# Fix the weakest link first

```anim
{
  "type": "bars",
  "title": "Expected bad minutes per 30 days",
  "unit": "min",
  "frames": [
    { "bars": [{ "label": "Budget", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }], "highlight": ["Serial chain"], "caption": "The serial chain expects 90.7 bad minutes against a 43.2-minute budget." },
    { "bars": [{ "label": "Budget", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }, { "label": "+2nd payment", "value": 47.5 }], "highlight": ["+2nd payment"], "caption": "A second payment provider gets it to 47.5 minutes." },
    { "bars": [{ "label": "Budget", "value": 43.2 }, { "label": "Serial chain", "value": 90.7 }, { "label": "+2nd payment", "value": 47.5 }, { "label": "+DB standby", "value": 26.0 }], "highlight": ["+DB standby"], "caption": "A database standby gets it to 26.0 minutes, under budget." }
  ]
}
```

Each step removes the weakest link in the chain.

???
The original chain expects about ninety-one bad minutes a month, more than double the budget. A second payment provider brings that down to forty-seven and a half minutes, which is still over. Adding a database standby in another zone gets us to twenty-six minutes. That leaves about seventeen minutes of headroom, assuming independent failures.

---

<!-- layout: anim -->
# One bad push and the policy reacts

```anim
{
  "type": "table",
  "title": "Spending the 2,000-request budget",
  "columns": ["Failed", "Spent", "State"],
  "frames": [
    { "rows": [["0", "0%", "Healthy"]], "caption": "The window starts with 2,000 failures allowed." },
    { "rows": [["0", "0%", "Healthy"], ["1,400", "70%", "Caution"]], "highlightRows": [1], "caption": "A config push fails 1,400 checkouts: 70% spent." },
    { "rows": [["0", "0%", "Healthy"], ["1,400", "70%", "Caution"], ["2,000", "100%", "Frozen"]], "highlightRows": [2], "caption": "600 more failures empty the budget and freeze releases." }
  ]
}
```

The thresholds were agreed before the incident.

???
We start the window with two thousand failed checkouts to spend. A bad config push fails fourteen hundred of them, which is seventy percent and past the fifty percent caution line. Rollouts now go to one percent of traffic first, and the incident gets a postmortem. Six hundred more failures would empty the budget and freeze feature releases.

---

<!-- layout: quiz -->
# Two independent 99.9% replicas share one zone. What is realistic?
- 99.9999%, because the formula says so
- Close to single-zone availability, because a zone outage hits both (correct)
- 99.8%, because redundancy halves availability
- Exactly 99.9%, always

???
The formula only holds for independent failures. Two replicas in one zone fail together during a zone outage, so you get roughly the single-zone number. Real redundancy needs independent failure domains.

---

<!-- layout: recap -->
# Recap
- SLI is good over valid events, measured near users
- 99.9, 99.95, 99.99 give 43.2, 21.6, 4.32 minutes per 30 days
- Serial availabilities multiply; chains are worse than any link
- Redundancy helps only with independence, fast failover and spare capacity
- A written error budget policy decides when to ship

???
Keep these five points. Measure what users feel, translate targets into minutes, multiply the chain before promising anything, and be honest about redundancy. Then let the error budget, not opinions, decide release pace. Next lesson we build the alerts that tell you the budget is burning.
