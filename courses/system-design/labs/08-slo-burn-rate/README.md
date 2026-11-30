---
title: "SLO burn-rate alerting"
slug: "08-slo-burn-rate"
number: 8
afterLesson: "21-reliability-slos-and-error-budgets"
summary: "Replay 30 days of synthetic traffic with injected incidents and compare multi-window burn-rate alerts against a naive error-rate alert."
estimatedMinutes: 40
status: "review"
---

## Goal

An alert should wake someone up when the error budget is in real danger, and stay quiet otherwise. A common first attempt, "page if the error rate is above the SLO for 5 minutes", fails both ways: it pages on noise and says nothing about how much budget is at risk. In this lab you replay a month of synthetic traffic and measure four alert rules. You will:

- compute burn rates over several windows from per-minute request and error counts;
- measure detection time, budget spent before the alert, false alerts and how long each alert keeps firing after the incident ends;
- see which rule catches which kind of incident (fast, slow, creeping, a short blip);
- remove the short windows and see why multi-window rules have them;
- set an SLO tighter than the service's normal error rate and watch alerting fall apart.

This lab goes with [Observability](../../lessons/22-observability/index.md). The SLO and error-budget ideas come from [Reliability, SLOs and error budgets](../../lessons/21-reliability-slos-and-error-budgets/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/system-design/labs/08-slo-burn-rate
python3 burn_rate.py --help
```

The data (all illustrative):

- 30 days, one row per minute. Traffic follows a daily cycle between 600 and 1,400 requests per minute.
- The normal error ratio is 0.02%. The SLO is 99.9%, so the error budget is 0.1% of requests over 30 days.
- One incident starts on day 10 at 09:00. Five scenarios: `none`, `blip` (10% errors for 4 minutes), `fast` (10% for 30 minutes), `slow` (0.8% for 12 hours) and `creep` (0.3% for 3 days).

**Burn rate** is how fast you spend budget compared with the sustainable pace: `burn = error ratio / (1 - SLO)`. A burn rate of 1 spends exactly the whole 30-day budget in 30 days. A burn rate of 14.4 spends 2% of it in one hour (14.4 x 1 h / 720 h = 2%).

The rules follow the Google SRE Workbook's recommended multi-window, multi-burn-rate setup:

| Rule | Long window | Short window | Burn threshold | Budget spent when the long window first trips |
|---|---|---|---|---|
| page-fast | 1 h | 5 min | 14.4 | 2% |
| page-slow | 6 h | 30 min | 6 | 5% |
| ticket | 3 days | 6 h | 1 | 10% |
| naive | 5 min | none | 1 | almost nothing |

A rule fires only when **both** windows are above the threshold. The long window decides whether enough budget is at stake. The short window makes the alert stop soon after the problem stops.

```mermaid
flowchart LR
    D["Per-minute requests and errors"] --> L["Burn over long window"]
    D --> S["Burn over short window"]
    L --> A{"Both above threshold?"}
    S --> A
    A -->|"yes"| P["Page or ticket"]
    A -->|"no"| Q["Stay quiet"]
```

## Steps

1. **Run every scenario.**

   ```bash
   python3 burn_rate.py
   ```

   ```text
   SLO=99.900% over 30 days, error budget=0.100% of requests, single-window=False
   incident starts day 10 at 09:00; 'false' = alerts not overlapping the incident (+1 h)

   incident=none: baseline only (0.02% errors)
     whole month spent 19.6% of the 30-day budget
     rule       alerts  false  detected after  budget spent then  fires after end
     page-fast       0      0               -                  -                -
     page-slow       0      0               -                  -                -
     ticket          0      0               -                  -                -
     naive          63     63               -                  -                -

   incident=blip: 10% errors for 4 minutes (a bad pod, quickly replaced)
     incident spent 1.2% of the 30-day budget; whole month spent 20.8%
     page-fast       0      0    not detected                  -                -
     page-slow       0      0    not detected                  -                -
     ticket          0      0    not detected                  -                -
     naive          62     61           0 min              0.3%            4 min

   incident=fast: 10% errors for 30 minutes (a broken deploy)
     incident spent 9.0% of the 30-day budget; whole month spent 28.7%
     page-fast       1      0           8 min              2.7%            4 min
     page-slow       1      0          16 min              5.1%           28 min
     ticket          1      0          26 min              8.1%            5.9 h
     naive          62     61           0 min              0.3%            4 min

   incident=slow: 0.8% errors for 12 hours (one bad dependency)
     incident spent 16.0% of the 30-day budget; whole month spent 35.4%
     page-fast       0      0    not detected                  -                -
     page-slow       1      0           4.1 h              6.5%            7 min
     ticket          1      0           5.3 h              8.3%            5.5 h
     naive          55     54           0 min              0.0%            4 min

   incident=creep: 0.3% errors for 3 days (a slow leak)
     incident spent 30.0% of the 30-day budget; whole month spent 47.7%
     page-fast       0      0    not detected                  -                -
     page-slow       0      0    not detected                  -                -
     ticket          1      0          20.7 h              8.6%            4.2 h
     naive          71     62           0 min              0.0%            2 min
   ```

   Columns: `alerts` counts separate firing episodes in the month. `false` counts episodes that do not overlap the incident. `detected after` is the time from incident start to the first firing minute. `budget spent then` is how much of the 30-day budget the incident had used at that moment. `fires after end` is how long the alert kept firing after errors returned to normal.

2. **Read the results rule by rule.**

   - The **naive** rule always detects first, but it pages about 60 times a month on random noise. With 1,000 requests per minute and a 0.02% baseline, a 5-minute window expects 1 error, and 6 errors in one window happen often enough by chance. Nobody can respond to 60 pages a month, so real pages get ignored.
   - **page-fast** catches the broken deploy in 8 minutes, when 2.7% of the budget is gone, and stops 4 minutes after the fix. It ignores the 4-minute blip, which cost 1.2% of the budget and needed no human.
   - **page-slow** catches the 12-hour degradation after 4.1 hours (6.5% spent). page-fast never fires for it: a 0.8% error ratio is a burn rate of 8, below 14.4.
   - **ticket** is the only rule that sees the 3-day creep, after 20.7 hours (8.6% spent). The creep eventually spent 30% of the budget, so it matters, but a ticket during working hours is the right response, not a 3 a.m. page.
   - No burn-rate rule fired a single false alert in any scenario.

3. **Look at one incident in isolation.**

   ```bash
   python3 burn_rate.py --incident fast
   ```

   The output is the `fast` block from step 1. Check the arithmetic: 10% errors is a burn rate of 100. page-fast needs the 1-hour average above 14.4, so it needs 14.4 / 100 x 60 min ≈ 8.6 minutes of incident inside the window. The simulation detected it after 8 minutes, at the point traffic and noise pushed the average over the line.

## Break it

1. **Drop the short windows.**

   ```bash
   python3 burn_rate.py --single-window
   ```

   ```text
   incident=fast: 10% errors for 30 minutes (a broken deploy)
     rule       alerts  false  detected after  budget spent then  fires after end
     page-fast       1      0           8 min              2.7%           51 min
     page-slow       1      0          16 min              5.1%            5.6 h
     ticket          1      0          26 min              8.1%            3.0 d
     naive          62     61           0 min              0.3%            4 min

   incident=slow: 0.8% errors for 12 hours (one bad dependency)
     page-slow       1      0           4.1 h              6.5%            2.0 h
     ticket          1      0           5.3 h              8.3%            2.7 d
   ```

   Detection times do not change, because the long window is what decides when to fire. But after the deploy is rolled back, page-fast keeps paging for 51 minutes instead of 4, page-slow for 5.6 hours instead of 28 minutes, and the ticket stays open for 3 days. The long window remembers the bad half hour until it slides out. The short window is what tells you "it is over".

2. **Set an SLO tighter than your normal error rate.**

   ```bash
   python3 burn_rate.py --slo 0.9999 --incident none
   python3 burn_rate.py --slo 0.9999 --incident blip
   ```

   ```text
   SLO=99.990% over 30 days, error budget=0.010% of requests, single-window=False
   incident=none: baseline only (0.02% errors)
     whole month spent 196.3% of the 30-day budget
     rule       alerts  false  detected after  budget spent then  fires after end
     ticket          2      2               -                  -                -
     naive        2730   2730               -                  -                -

   incident=blip: 10% errors for 4 minutes (a bad pod, quickly replaced)
     incident spent 11.8% of the 30-day budget; whole month spent 208.0%
     page-fast       1      0           0 min              2.8%            4 min
     page-slow       1      0           1 min              5.1%           29 min
     ticket          2      1           0 min              2.8%           19.6 d
   ```

   The service's normal 0.02% error rate is a burn rate of 2 against a 99.99% SLO. The month blows through its budget twice with no incident at all, the ticket stays open for most of the month, and the 4-minute blip now pages twice. An SLO must sit above what the system delivers on a normal day, or every alert built on it becomes noise.

3. **Loosen the SLO.**

   ```bash
   python3 burn_rate.py --slo 0.99 --incident fast
   ```

   ```text
   incident=fast: 10% errors for 30 minutes (a broken deploy)
     incident spent 0.9% of the 30-day budget; whole month spent 2.9%
     page-fast       0      0    not detected                  -                -
     page-slow       0      0    not detected                  -                -
     ticket          0      0    not detected                  -                -
   ```

   With a 99% SLO the same broken deploy is a burn rate of 10 and costs under 1% of the budget, so no rule pages. That is the design working as intended: the SLO says this much failure is acceptable. If it does not feel acceptable, the SLO is wrong, not the alert.

## Questions

1. Why is 14.4 the burn-rate threshold for the 1-hour page?
2. The naive rule detects every incident at 0 minutes. Why is it still the worst rule here?
3. What does the short window add to a rule, given that it does not change detection time?
4. Why is a ticket, not a page, the right response to the 3-day creep that spent 30% of the budget?
5. Your service gets 20 requests per minute at night. What happens to these rules, and what would you change?

## Solution notes

1. A 30-day window has 720 hours. Spending 2% of the budget in 1 hour means burning at 0.02 x 720 = 14.4 times the sustainable rate. The SRE Workbook picks 2% in 1 hour and 5% in 6 hours as levels where a human should act now; 10% over 3 days becomes a ticket.
2. Precision. It produced 61 to 63 false alerts per month in every scenario, about two a day. People stop trusting an alert like that, so the real page among them gets missed. It also cannot tell a 4-minute blip that cost 1.2% of the budget from a 12-hour degradation that cost 16%.
3. Fast reset. The long window keeps the incident's errors in its average for up to its full length after recovery: 1 hour, 6 hours or 3 days. Requiring the short window to agree makes the alert stop within minutes of recovery (4 min, 28 min and 5.9 h here, versus 51 min, 5.6 h and 3 days without it). That saves the on-call engineer from chasing an incident that is already over.
4. At a burn rate of 3 the budget lasts 10 days, so there is time to fix it during working hours. Paging for it would trade sleep for no benefit. The ticket fired after about 21 hours with under 9% spent, which is early enough.
5. With 20 requests per minute, one error in 5 minutes is a 1% error ratio, a burn rate of 10 against a 99.9% SLO. Short windows become very noisy and a single failed request can trip page-fast's short window. Options: alert on request counts instead (for example, require at least N errors); lengthen the windows at low traffic; generate synthetic traffic to raise the volume; or combine low-traffic services into one SLO. The SRE Workbook discusses these.

Further reading:

- [Alerting on SLOs (Google SRE Workbook)](https://sre.google/workbook/alerting-on-slos/): the source of the burn-rate thresholds and window pairs used here, with the trade-offs of each simpler alternative.
