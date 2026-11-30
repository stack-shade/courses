---
title: "Deployment strategies simulator"
slug: "09-deployment-strategies-simulator"
number: 9
afterLesson: "23-continuous-delivery-and-deployment-strategies"
summary: "Roll out a bad release with recreate, rolling, blue-green and canary strategies in a minute-by-minute simulation, count how many requests each one fails, and see how bug size, traffic and alert speed change the winner."
estimatedMinutes: 30
status: "review"
---

## Goal

Every deployment strategy is a bet on how fast you will notice a bad release and how many users see it before you do. In this lab you simulate the same bad release four ways and measure that bet. You will:

- compare recreate, rolling, blue-green and canary deploys of a release that fails 20% of its requests while passing health checks;
- read when each one detects the problem, how long the bad version stays in service, and how many requests fail;
- deploy a *good* release and compare how long each strategy takes to finish;
- see the failure modes: a bug too small for the alarm, too little traffic for the canary check, and slow alerting.

The model is deliberately simple and every default is **illustrative**: 10 instances, 1,000 requests per minute, a normal error rate of 0.2%, and an alarm when the error rate stays above 2% for 2 minutes. Change any of them with flags.

This lab goes with [Continuous delivery and deployment strategies](../../lessons/23-continuous-delivery-and-deployment-strategies/index.md).

## Setup

Python 3.10 or newer.

```bash
cd courses/linux-devops/labs/09-deployment-strategies-simulator
python3 deploysim.py --help
```

How each strategy behaves in the model:

| Strategy | Rollout | Rollback | Extra capacity |
|---|---|---|---|
| `recreate` | stop all v1, start all v2: 1 minute of full outage | the same in reverse: another outage | none |
| `rolling` | replace 1 instance every 2 minutes | replace back at the same pace | none |
| `bluegreen` | start 10 v2 instances beside v1 (5 minutes, no traffic), then switch 100% | switch back within 1 minute | a full second fleet |
| `canary` | 5% of traffic for 10 minutes, 25% for 10 minutes, then 100% | route 0% to v2 within 1 minute | about one instance |

Two things can trigger a rollback. All strategies have the **overall alarm** (error rate above 2% for 2 minutes in a row). The canary also has an **automated canary check**: once the canary has served at least 100 requests, it compares the canary's error rate with the stable version's, and aborts when the canary is worse by more than half a percentage point *and* by more than 3 standard errors, two minutes in a row.

## Steps

1. **Deploy the bad release four ways.**

   ```bash
   python3 deploysim.py
   ```

   ```text
   bad release: 20% of v2 requests fail; health checks pass either way
   traffic 1,000 req/min on 10 instances; alarm: error rate > 2.0% for 2 min; seed 7

   strategy   failed by release  detected  v2 gone  100% v2  peak err  extra capacity
   ----------------------------------------------------------------------------------
   recreate               2,213     min 2    min 3    min 1    100.0%               0
   rolling                  145     min 4    min 6    never      4.7%               0
   bluegreen                414     min 7    min 7    min 5     22.7%            100%
   canary                    25     min 3    min 3    never      1.4%      1 instance
   ```

   Columns: `failed by release` counts requests that failed on v2 or during an outage. `detected` is the minute the rollback was triggered, counted from the start of the deploy. `v2 gone` is the first minute with no traffic on v2 again. `100% v2` is the first minute all traffic was on v2.

   The canary failed 25 requests, because only 5% of users ever saw v2. Rolling stayed small because the alarm fired while only 2 of 10 instances ran v2. Blue-green detected later (the 5-minute warm-up comes first) but then exposed *everyone*, so it failed more. It also rolled back instantly. Recreate is worst: two full outages plus a minute of errors in between.

2. **Read the timeline.** Under the table, each strategy gets two rows with one character per minute:

   ```text
   timeline, one character per minute
     v2 traffic: . none  1-9 tenths  # all  X outage
     error rate: . low  - rising  ! above 2%  X above 50%
     minute                0         1         2         3
     recreate v2 traffic   X#X.................................
     recreate error rate   X!X.................................
     rolling v2 traffic    112211..............................
     rolling error rate    !-!!!-..............................
     bluegreen v2 traffic  .....##.............................
     bluegreen error rate  ...-.!!.............................
     canary v2 traffic     111.................................
     canary error rate     ----................................
   ```

   The canary never pushed the overall error rate above 2% (`-`, not `!`). Its own check caught the bug. The overall alarm alone would have missed it at 5% traffic, because 5% of 20% is only 1%.

3. **Deploy a good release.**

   ```bash
   python3 deploysim.py --error-rate 0
   ```

   ```text
   good release; health checks pass either way
   ...
   strategy   failed by release  detected  v2 gone  100% v2  peak err  extra capacity
   ----------------------------------------------------------------------------------
   recreate               1,000     never    never    min 1    100.0%               0
   rolling                    0     never    never   min 18      0.5%               0
   bluegreen                  0     never    never    min 5      0.6%            100%
   canary                     0     never    never   min 20      0.6%      1 instance
   ```

   This is the cost side. The safest strategy for a bad release (canary) is the slowest for a good one: 20 minutes before everyone has the new version. Blue-green is fastest and safe to undo, but needs double capacity during the switch. Recreate costs a full minute of outage even when nothing is wrong.

4. **Change the model.** Try one change at a time and predict the result first:

   ```bash
   python3 deploysim.py --error-rate 0.5
   python3 deploysim.py --threshold 0.05
   python3 deploysim.py --strategies rolling,canary --seed 3
   ```

   A different `--seed` changes which requests fail, not the averages, so small differences between seeds are noise.

## Break it

1. **A bug too small for the alarm.** Make v2 fail 1% of requests instead of 20%.

   ```bash
   python3 deploysim.py --error-rate 0.01
   ```

   ```text
   strategy   failed by release  detected  v2 gone  100% v2  peak err  extra capacity
   ----------------------------------------------------------------------------------
   recreate               1,358     never    never    min 1    100.0%               0
   rolling                  248     never    never   min 18      1.4%               0
   bluegreen                290     never    never    min 5      1.6%            100%
   canary                     7     min 8    min 8    never      0.6%      1 instance
   ```

   With v2 everywhere, the error rate is about 1.2%, below the 2% threshold, so the overall alarm never fires. Recreate, rolling and blue-green all finish the rollout and keep failing about 10 extra requests a minute, forever. The canary check compares v2 against v1 directly, not against a fixed threshold, so it still catches the bug after 8 minutes. Relative comparisons catch regressions that absolute thresholds miss.

2. **Too little traffic for the canary.**

   ```bash
   python3 deploysim.py --rpm 100 --strategies rolling,canary
   ```

   ```text
   strategy   failed by release  detected  v2 gone  100% v2  peak err  extra capacity
   ----------------------------------------------------------------------------------
   rolling                   16     min 4    min 6    never      6.0%               0
   canary                    21    min 13   min 13    never      7.0%      1 instance
   ...
     canary v2 traffic     1111111111222.......................
   ```

   At 100 requests a minute, 5% is 5 requests a minute. The canary check needs 100 canary requests before it decides, so it waits until the 25% stage and loses to plain rolling. A canary is a statistical test. It needs enough traffic, or enough time, to tell a real regression from noise. For low-traffic services, run the canary stage longer or rely on synthetic tests.

3. **Slow alerting.** Require 10 bad minutes instead of 2 before the alarm fires.

   ```bash
   python3 deploysim.py --alert-minutes 10 --strategies rolling,bluegreen
   ```

   ```text
   strategy   failed by release  detected  v2 gone  100% v2  peak err  extra capacity
   ----------------------------------------------------------------------------------
   rolling                1,420    min 12   min 22    never     12.4%               0
   bluegreen              2,034    min 15   min 15    min 5     22.7%            100%
   ...
     rolling v2 traffic    1122334455665544332211..............
   ```

   Rolling reached 6 of 10 instances before the alarm, and rolling back at the same pace kept v2 in service for 10 more minutes. Every strategy's damage grows with detection time, but the strategies that cannot undo quickly suffer most. A fast rollback path matters as much as a careful rollout.

## Questions

1. Why did blue-green fail more requests than rolling in step 1, even though its rollback is the fastest?
2. In step 2, why did the overall alarm never fire for the canary?
3. Which strategy would you pick for a payment service with 50,000 requests a minute? For an internal tool with 20 requests a minute? Why?
4. Health checks passed for v2 in every run. What kind of check would have stopped the rolling deploy at the first instance?
5. In Break it 1, recreate, rolling and blue-green never detected a bug that fails 1% of requests. Name two ways to catch it.

## Solution notes

1. Blue-green sends 100% of traffic to v2 at once, so for the 2 minutes the alarm needs, every user is exposed: about 2 × 1,000 × 20% = 400 failures. Rolling exposed 10% to 20% of traffic during its detection window. Blue-green's advantage is the instant, clean rollback and a fully tested environment before the switch, not a small blast radius.
2. Overall error rate = share on v2 × v2 error rate + share on v1 × v1 error rate = 5% × 20% + 95% × 0.2% ≈ 1.2%. That is below 2%. The canary check compares the two versions directly, so the 20% vs 0.2% difference is obvious once there are enough requests.
3. Payment service: canary (or a canary followed by rolling), with automated analysis on error rate and latency. At 50,000 requests a minute, 1% canary traffic is 500 requests a minute, enough to decide in a few minutes while exposing very few users. Internal tool: rolling or blue-green. A canary there would wait a long time for enough traffic, and the blast radius is small anyway.
4. A check that exercises real behaviour, not just "is the process up". For example, a readiness check that calls the code path that fails, or a post-deploy smoke test that sends real requests to the new instance before it joins the load balancer. The rollout should stop when that check fails.
5. Compare versions instead of using fixed thresholds: a canary stage with automated analysis, or per-version error rates on a dashboard with an alert on the difference. Lower or per-endpoint thresholds help too, as do SLO burn-rate alerts that notice a sustained 1% error rate draining the error budget. Synthetic tests that hit the failing path would also catch it.

Further reading:

- [Kubernetes docs: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/): rolling updates, `maxSurge`, `maxUnavailable` and rollbacks.
- [Google SRE book: Release Engineering](https://sre.google/sre-book/release-engineering/) and the [SRE Workbook: Canarying Releases](https://sre.google/workbook/canarying-releases/): canary design and evaluation.
- [Martin Fowler: BlueGreenDeployment](https://martinfowler.com/bliki/BlueGreenDeployment.html): a widely cited description of blue-green deployment.
