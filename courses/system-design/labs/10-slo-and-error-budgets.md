---
title: "SLOs and error budgets"
slug: 10-slo-and-error-budgets
order: 10
stage: C
summary: "Generate 28 days of synthetic request data with injected incidents, then compute availability, error budget consumption, burn rates and multi-window burn-rate alerts."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [19-slos-and-reliability-engineering]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will turn raw request counts into the numbers an SRE team uses every week:

- Availability and latency SLIs over a 28-day window.
- The error budget in requests and in minutes, and how much of it is spent.
- The burn rate: how fast the budget is spent, compared with the rate that would use it up exactly at the end of the window.
- Multi-window, multi-burn-rate alerts. You will see which incidents page, which open a ticket, and how long detection takes.

Background: [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md).

## Setup

- Python 3.10+, standard library only.
- About 2 MB of disk for `requests.csv`.

The service is a checkout API with diurnal traffic of 600 to 1,800 requests per minute. The log has one row per minute: `minute_ts, requests, errors, slow`. `errors` counts failed requests (5xx and timeouts). `slow` counts successful requests that took 300 ms or longer.

Three incidents are injected. Do not read the generator's `INCIDENTS` list until step 4: find them from the data first.

The SLOs:

- **Availability**: 99.9% of requests succeed over a rolling 28 days.
- **Latency**: 99% of successful requests complete in under 300 ms.

## Steps

1. Save the generator as `gen_log.py` and run `python3 gen_log.py`. It takes 5 to 15 seconds and writes `requests.csv` (40,320 rows).

   ```python
   """Generate 28 days of per-minute request counts for a checkout API (Lab 10)."""
   import csv
   import math
   import random

   random.seed(2026)
   START = 1_793_491_200          # 2026-11-01 00:00:00 UTC
   MINUTES = 28 * 24 * 60

   # Injected incidents: (start_minute, duration_minutes, error_rate, slow_rate)
   INCIDENTS = [
       (8 * 1440 + 14 * 60, 45, 0.08, 0.10),       # Nov 09 14:00, bad deploy: 8% errors for 45 min
       (15 * 1440 + 3 * 60, 6, 1.00, 0.00),        # Nov 16 03:00, full outage for 6 min
       (20 * 1440 + 0, 2 * 1440, 0.004, 0.02),     # Nov 21-22, slow leak: 0.4% errors for 2 days
   ]

   with open("requests.csv", "w", newline="") as f:
       out = csv.writer(f)
       out.writerow(["minute_ts", "requests", "errors", "slow"])
       for m in range(MINUTES):
           hour = (m // 60) % 24
           # Diurnal traffic: 600-1,800 requests per minute, peak at 18:00 UTC.
           base = 1200 + 600 * math.sin((hour - 12) / 24 * 2 * math.pi)
           requests = max(1, int(random.gauss(base, base * 0.05)))
           err_rate, slow_rate = 0.0002, 0.004          # healthy: 0.02% errors, 0.4% slow
           for start, dur, e, s in INCIDENTS:
               if start <= m < start + dur:
                   err_rate, slow_rate = max(err_rate, e), max(slow_rate, s)
           errors = sum(1 for _ in range(requests) if random.random() < err_rate) \
               if err_rate < 1 else requests
           slow = sum(1 for _ in range(requests - errors) if random.random() < slow_rate)
           out.writerow([START + m * 60, requests, errors, slow])
   print(f"wrote requests.csv with {MINUTES:,} rows")
   ```

2. By hand, before running any analysis: 28 days is 40,320 minutes. What is the error budget in minutes of full outage at 99.9%? How many failed requests is that if the service handles about 48 million requests in 28 days?
3. Save the analysis as `slo.py` and run `python3 slo.py` in the same directory.

   ```python
   """Error budgets, burn rates and multi-window burn-rate alerts (Lab 10)."""
   import csv
   from datetime import datetime, timezone

   SLO = 0.999                    # 99.9% of requests succeed over 28 days
   LATENCY_SLO = 0.99             # 99% of successful requests are fast (< 300 ms)
   BUDGET = 1 - SLO

   # (name, long window min, short window min, burn-rate threshold, severity)
   ALERTS = [
       ("fast burn", 60, 5, 14.4, "page"),
       ("medium burn", 360, 30, 6.0, "page"),
       ("slow burn", 3 * 1440, 360, 1.0, "ticket"),
   ]

   rows = []
   with open("requests.csv") as f:
       for r in csv.DictReader(f):
           rows.append((int(r["minute_ts"]), int(r["requests"]), int(r["errors"]), int(r["slow"])))

   total = sum(r[1] for r in rows)
   errors = sum(r[2] for r in rows)
   slow = sum(r[3] for r in rows)
   good_fast = total - errors - slow

   allowed = total * BUDGET
   print("=== Availability SLO 99.9% over 28 days ===")
   print(f"requests          {total:>12,}")
   print(f"failed            {errors:>12,}  ({errors / total:.4%})")
   print(f"availability      {1 - errors / total:>12.4%}")
   print(f"error budget      {allowed:>12,.0f} failed requests allowed")
   print(f"budget consumed   {errors / allowed:>12.1%}")
   print(f"budget remaining  {1 - errors / allowed:>12.1%}")
   print(f"time-based budget {28 * 24 * 60 * BUDGET:>12.1f} minutes of full outage")

   print("\n=== Latency SLO: 99% of successful requests < 300 ms ===")
   ok = total - errors
   print(f"fast ratio        {good_fast / ok:>12.4%}  (budget consumed {slow / (ok * (1 - LATENCY_SLO)):.1%})")

   # Prefix sums make any window's error ratio O(1).
   pre_req, pre_err = [0], [0]
   for _, req, err, _ in rows:
       pre_req.append(pre_req[-1] + req)
       pre_err.append(pre_err[-1] + err)


   def burn_rate(end, window):
       start = max(0, end - window)
       req = pre_req[end] - pre_req[start]
       err = pre_err[end] - pre_err[start]
       return (err / req) / BUDGET if req else 0.0


   def ts(i):
       return datetime.fromtimestamp(rows[i][0], timezone.utc).strftime("%b %d %H:%M")


   print("\n=== Multi-window burn-rate alerts (evaluated every minute) ===")
   for name, long_w, short_w, threshold, severity in ALERTS:
       firing = False
       episodes = []
       for i in range(1, len(rows) + 1):
           fire = burn_rate(i, long_w) > threshold and burn_rate(i, short_w) > threshold
           if fire and not firing:
               episodes.append([i - 1, i - 1])
           if fire:
               episodes[-1][1] = i - 1
           firing = fire
       budget_to_fire = threshold * long_w / (28 * 1440)
       print(f"\n{name}: burn > {threshold} over {long_w} min AND {short_w} min -> {severity} "
             f"(fires after spending {budget_to_fire:.1%} of budget)")
       if not episodes:
           print("  never fired")
       for s, e in episodes:
           print(f"  fired {ts(s)} -> {ts(e)} UTC ({e - s + 1} min)")

   worst = max(range(60, len(rows) + 1), key=lambda i: burn_rate(i, 60))
   print(f"\nworst 1-hour burn rate: {burn_rate(worst, 60):.1f}x ending {ts(worst - 1)} UTC")
   ```

4. Match each alert episode to an incident. Now read `INCIDENTS` in the generator and check your answer.
5. For each incident, compute the detection delay: the time from incident start to the first alert. Which alert type caught the slow leak, and how long did it take?
6. Change `SLO` to `0.9995` and rerun. Is the SLO still met? Which alerts fire that did not fire before?
7. Add a fourth rule: a ticket when burn rate is above 3 over 1 day AND over 2 hours. Does it catch the slow leak sooner?

## Expected results

The generator is seeded, so the analysis output should match exactly:

```text
=== Availability SLO 99.9% over 28 days ===
requests            48,350,813
failed                  33,157  (0.0686%)
availability          99.9314%
error budget            48,351 failed requests allowed
budget consumed          68.6%
budget remaining         31.4%
time-based budget         40.3 minutes of full outage

=== Latency SLO: 99% of successful requests < 300 ms ===
fast ratio            99.4726%  (budget consumed 52.7%)

=== Multi-window burn-rate alerts (evaluated every minute) ===

fast burn: burn > 14.4 over 60 min AND 5 min -> page (fires after spending 2.1% of budget)
  fired Nov 09 14:09 -> Nov 09 14:48 UTC (40 min)
  fired Nov 16 03:00 -> Nov 16 03:09 UTC (10 min)

medium burn: burn > 6.0 over 360 min AND 30 min -> page (fires after spending 5.4% of budget)
  fired Nov 09 14:17 -> Nov 09 15:12 UTC (56 min)
  fired Nov 16 03:03 -> Nov 16 03:34 UTC (32 min)

slow burn: burn > 1.0 over 4320 min AND 360 min -> ticket (fires after spending 10.7% of budget)
  fired Nov 09 14:33 -> Nov 09 20:40 UTC (368 min)
  fired Nov 16 03:05 -> Nov 16 09:04 UTC (360 min)
  fired Nov 21 17:23 -> Nov 23 05:03 UTC (2141 min)

worst 1-hour burn rate: 100.3x ending Nov 16 03:59 UTC
```

Hand calculation (step 2):

- Budget fraction: `1 - 0.999 = 0.001`.
- In time: `40,320 min × 0.001 = 40.3 min` of total outage in 28 days.
- In requests: `48,350,813 × 0.001 ≈ 48,351` failed requests allowed.

What to notice:

- **The SLO is met, but only just.** 68.6% of the budget is spent and 31.4% remains. A team in this position would slow risky launches until the window rolls past the incidents.
- **Fast burn (14.4 over 1 h, confirmed over 5 min)** pages for both the 8% error spike on Nov 09 and the 6-minute outage on Nov 16, within about 0 to 10 minutes. A burn rate of 14.4 sustained for 1 hour spends `14.4 × 60 / 40,320 ≈ 2.1%` of the 28-day budget. The 5-minute short window makes the alert stop soon after recovery.
- **Medium burn (6 over 6 h, confirmed over 30 min)** fires a few minutes later for the same two incidents. It adds little here, but it catches incidents that are too slow for the 1-hour rule.
- **Slow burn (1 over 3 days, confirmed over 6 h)** is the only rule that sees the slow leak. 0.4% errors is a burn rate of 4, which never crosses 14.4 or 6. The ticket opens on Nov 21 at about 17:23, about 17 hours after the leak started at 00:00. Most of that delay is the 3-day window filling up. The leak alone spends about 30% of the budget.
- **Latency budget**: 52.7% of the latency budget is spent, mostly during the leak (2% slow) and the bad deploy (10% slow).
- **Worst 1-hour burn rate: about 100x**, during the outage. At that rate the whole 28-day budget would be gone in about 6.7 hours.

## Break it

1. **Alert on a single short window.** Change the fast-burn rule to use only the 5-minute window (`burn_rate(i, 5) > 14.4`). Count the episodes on healthy days. Single short windows page on noise and train people to ignore alerts.
2. **Average the ratios.** Compute availability as the mean of per-minute success ratios instead of `good / total`. Night minutes, which have less traffic, now count as much as peak minutes. How much does the result move?
3. **Exclude the outage.** Someone proposes to "exclude planned maintenance" and removes the Nov 16 outage from the log. Is that legitimate? What would you require before excluding anything?
4. **Calendar month vs rolling window.** Compute budget use for Nov 1 to 28 as a calendar period and for a rolling window ending Nov 28. They match here. Explain when they would differ, and what each one is good for.

## Reflection

- Why are burn-rate thresholds such as 14.4 and 6 tied to the window length and budget period, instead of being fixed error percentages?
- The slow leak cost about 30% of the budget before anyone was paged. Should it have paged? Argue both sides.
- What should happen to feature launches when the remaining budget drops below 25%? Who decides?
- Your service depends on a payment provider with a 99.95% SLA. Can your checkout SLO be 99.99%?

## Solution notes

- A burn rate of `b` sustained for time `t` spends `b × t / period` of the budget. The SRE Workbook's common pairs (14.4 over 1 h, 6 over 6 h, 1 over 3 days) correspond to spending 2%, 5% and 10% of a 30-day budget. Over 28 days the fractions are slightly higher, as the script prints. Thresholds tie urgency to *budget impact*, which is what users and the business care about.
- The slow leak: a burn rate of 4 for 48 hours spends `4 × 2,880 / 40,320 ≈ 29%` of the budget. A ticket is a reasonable response if someone works on tickets within hours. A page is reasonable if the leak could grow. Many teams add a "1 day / 2 hours at burn rate 3" rule to catch it sooner.
- Exclusions: exclude only what you agreed in advance in the SLO document, and only events that users did not experience as failures. A "planned" outage that users noticed is still unavailability.
- Dependencies: if every checkout calls the payment provider synchronously, your availability cannot exceed roughly the provider's. 99.95% gives a ceiling well below 99.99%. You need retries against a second provider, queueing payments for later, or a lower SLO.
- Average of ratios versus ratio of sums: the SLI is "fraction of good requests", so use `sum(good) / sum(total)`. Averaging per-minute ratios overweights quiet minutes.
