---
title: "Retries, jitter and idempotent consumers"
slug: "05-retries-and-idempotency"
number: 5
afterLesson: "16-partial-failure-timeouts-and-retries"
summary: "Simulate a 3-second outage and watch retry policy decide whether the server recovers, then count double charges with and without idempotency keys."
estimatedMinutes: 45
status: "review"
---

## Goal

Retries are the most common way to handle a failed call, and also a common way to turn a short outage into a long one. In this lab you measure both sides. You will:

- compare four client retry policies (none, immediate, exponential backoff, backoff with full jitter) against the same outage;
- see a **metastable failure**: the server is healthy again, but retries keep it overloaded;
- see why jitter matters when clients are synchronised, and why backoff alone does not save an open-loop system;
- add a **retry budget** and watch amplification drop to about 1.0x;
- count double charges when a payment consumer receives duplicate messages, with no deduplication, with a racy check-then-act, and with an atomic idempotency-key insert.

This lab goes with [Partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/system-design/labs/05-retries-and-idempotency
python3 retry_storm.py --help
```

The model in `retry_storm.py` (all numbers are illustrative):

- 1 tick stands for 100 ms. The run lasts 600 ticks (60 s).
- The server has **100 work units per tick**. Serving a request costs 1 unit. Rejecting one costs **0.5 units** (it still parses, authenticates and logs the request). So when offered load passes 2x capacity, the server serves nothing at all.
- 1,000 clients send about **85 new requests per tick** (85% load). By default each client has one request in flight at a time (a closed loop).
- The server is fully down for ticks 100 to 129 (3 s).
- A request gets up to 6 attempts. Backoff starts at 2 ticks, doubles each attempt, and is capped at 64 ticks. Full jitter picks a random delay between 1 tick and that ceiling.

```mermaid
flowchart LR
    C["1,000 clients"] -->|"new + retries"| S["Server: 100 units/tick"]
    S -->|"success"| C
    S -->|"reject (costs 0.5 unit)"| P["Retry policy"]
    P -->|"wait, then retry"| C
    P -->|"out of attempts or budget"| G["Give up: user sees error"]
```

The cost of rejection is what makes the storm self-sustaining. Retries add load, extra load causes more rejections, and every rejection still burns capacity.

## Steps

1. **Compare retry policies against one outage.**

   ```bash
   python3 retry_storm.py
   ```

   ```text
   capacity=100/tick  new load=85/tick (85%)  outage=ticks 100-129  max_attempts=6  budget=None

   strategy    new reqs  attempts  amplif.  success  peak load  peak after  errors after  recovered after
   ------------------------------------------------------------------------------------------------------
   none           45202     45202    1.00x   95.1%       1.0x        1.0x             0          0 ticks
   immediate      35069    171909    4.90x   21.5%       4.1x        3.7x         25856            never
   backoff        43025     46698    1.09x  100.0%       1.9x        1.2x            12          5 ticks
   jitter         43259     47581    1.10x   99.7%       2.0x        1.1x             4          1 ticks
   ```

   How to read the columns:

   - `amplif.` is attempts divided by new requests. It is the extra load your retries create.
   - `success` is the share of new requests that eventually succeeded.
   - `peak after` is the highest load, as a multiple of capacity, after the server came back.
   - `errors after` counts requests that gave up after the outage ended. Users saw errors from a healthy server.
   - `recovered after` is how long after the outage ended the load stayed at or below capacity for 10 ticks in a row.

   With immediate retries the outage never ends. Load sits near 3.7x capacity, above the 2x collapse point, so almost nothing succeeds and each failure creates more retries. That is a metastable failure: the trigger (the outage) is gone, but the system stays down. With no retries, 4.9% of requests fail during the outage and the server is fine the moment it returns. Backoff keeps nearly all of those requests and still recovers within about half a second.

2. **Synchronise the clients.** A reconnect after a network blip, a cron job or a deploy can make every client send at the same moment. `--herd` makes every idle client fire at the instant the outage starts.

   ```bash
   python3 retry_storm.py --herd
   ```

   ```text
   strategy    new reqs  attempts  amplif.  success  peak load  peak after  errors after  recovered after
   ------------------------------------------------------------------------------------------------------
   none           46091     46091    1.00x   93.2%      10.0x        1.1x            22          0 ticks
   immediate      35701    175653    4.92x   21.1%      10.0x        3.7x         25854            never
   backoff        41421     46441    1.12x   97.6%      10.0x       10.0x          1000          1 ticks
   jitter         43421     48751    1.12x   99.2%      10.0x        1.1x             0          0 ticks
   ```

   Plain backoff keeps the herd in lock-step. All 1,000 clients wait 2, 4, 8, 16 and 32 ticks together, so they return as one 10x spike after the server is healthy. The server serves nothing that tick, and every one of those 1,000 requests runs out of attempts. Full jitter spreads the same herd out: zero errors after the outage.

3. **See the herd in a timeline.**

   ```bash
   python3 retry_storm.py --herd --strategy backoff --timeline
   python3 retry_storm.py --herd --strategy jitter --timeline
   ```

   ```text
   timeline for 'backoff' (sum over 10 ticks; served/offered as % of capacity)
   ticks         new  offered  served  bar (# = served, . = rejected, 1 char = 50% capacity)
    90-99       735     74%    74%   #
   100-109     1000    300%     0%   ...... DOWN
   110-119        0    100%     0%   .. DOWN
   120-129        0      0%     0%    DOWN
   130-139        0    100%     0%   ..
   140-149        0      0%     0%
   150-159        0      0%     0%
   160-169      420    142%    42%   #..
   170-179      748     75%    75%   #

   timeline for 'jitter' (sum over 10 ticks; served/offered as % of capacity)
   100-109     1000    370%     0%   ....... DOWN
   110-119       18    108%     0%   .. DOWN
   120-129      101     88%     0%   .. DOWN
   130-139      287     72%    72%   #
   140-149      555     83%    83%   ##
   150-159      740     80%    80%   ##
   ```

   With plain backoff the herd arrives as one block at ticks 130 to 139 and is rejected in full. Then the clients go quiet until they give up and start over. With jitter the retries arrive spread out and the server serves them as soon as it is back.

4. **Count double charges from duplicate deliveries.** The broker delivers at least once: 2% of deliveries are followed by a redelivery, and 30% of redeliveries overlap the first delivery in time.

   ```bash
   python3 idempotent_consumer.py
   ```

   ```text
   messages=100000  dup_rate=2%  concurrent duplicates=30%

   mode            deliveries  charges  deduped  double-charged  extra charges  overcharged
   ----------------------------------------------------------------------------------------
   none                102071   102071        0            2029           2071   210,520.31
   check-then-act      102071   100621     1450             619            621    63,284.66
   atomic              102071   100000     2071               0              0         0.00
   ```

   Without deduplication, 2,029 customers are charged twice (amounts are random, 5.00 to 200.00, illustrative). Check-then-act removes most duplicates but not the concurrent ones: both consumers read the key table before either writes to it. The atomic version inserts the key under a unique constraint *before* charging, so exactly one delivery wins. In a real system the key insert and the business write must be in the same transaction, or the downstream call must itself accept the idempotency key.

## Break it

1. **Open loop: backoff alone stops working.** Real servers often face users who keep arriving whatever happens to earlier requests. `--open-loop` removes the one-request-per-client limit.

   ```bash
   python3 retry_storm.py --open-loop
   python3 retry_storm.py --open-loop --budget 0.1
   ```

   ```text
   strategy    new reqs  attempts  amplif.  success  peak load  peak after  errors after  recovered after
   none           50747     50747    1.00x   94.7%       1.1x        1.1x           156          0 ticks
   immediate      50747    261063    5.14x   16.7%       5.7x        5.7x         39766            never
   backoff        50747    252614    4.98x   16.7%       5.8x        5.8x         37103            never
   jitter         50747    256704    5.06x   16.7%       5.6x        5.6x         39226            never

   with --budget 0.1:
   immediate      50747     51615    1.02x   94.8%       1.6x        1.5x           111          0 ticks
   backoff        50747     51742    1.02x   94.8%       1.8x        1.5x           124          0 ticks
   jitter         50747     51396    1.01x   95.0%       1.5x        1.2x             0          0 ticks
   ```

   Backoff delays a retry, but in an open loop it does not reduce how many retries happen. Every request still makes up to 6 attempts, so steady-state load is about 5x and the server never recovers. A retry budget caps retries at 10% of new requests. Amplification falls to 1.02x and every policy recovers at once.

2. **Make rejection cheap.** If the server can shed load almost for free (for example at a load balancer or with an early admission check), the collapse point moves far out.

   ```bash
   python3 retry_storm.py --reject-cost 0.1
   ```

   ```text
   immediate      44601     53007    1.19x   96.6%       4.1x        3.2x            93          6 ticks
   ```

   Immediate retries now recover in 6 ticks instead of never. Cheap rejection and fast load shedding are as important as client behaviour.

3. **Raise the duplicate rate.**

   ```bash
   python3 idempotent_consumer.py --dup-rate 0.10
   python3 idempotent_consumer.py --concurrent 0.0
   ```

   ```text
   dup_rate=10%:
   none                111070   111070        0           10012          11070 1,124,862.81
   check-then-act      111070   103317     7753            3203           3317   336,931.89
   atomic              111070   100000    11070               0              0         0.00

   concurrent duplicates=0%:
   check-then-act      102071   100000     2071               0              0         0.00
   ```

   The atomic version is correct at any duplicate rate. Check-then-act looks correct in a test where duplicates never overlap, which is exactly why the bug reaches production.

## Questions

1. Why does immediate retry cause a failure that outlives the outage, when no retry does not?
2. In step 2, plain backoff and jitter have the same amplification (1.12x). Why does only one of them produce 1,000 errors after recovery?
3. Why does backoff fail in the open-loop run but work in the closed-loop run?
4. A retry budget of 10% lost some requests during the outage that full retries would have saved. When is that the right trade?
5. Your consumer calls an external payment provider over HTTP. Where must the idempotency key live so that a crash between "provider charged" and "we recorded it" does not double charge?

## Solution notes

1. With no retries, offered load stays at 85% of capacity, so the server serves everyone as soon as it is back. With immediate retries, each failed request returns 5 more times. Load reaches about 3.7x capacity. Past 2x, rejections alone use the whole capacity budget, so the success rate stays near zero and the retries never drain. The system has two stable states, and the outage pushed it into the bad one.
2. Amplification counts total attempts, not when they arrive. Plain backoff keeps a synchronised cohort synchronised: 1,000 clients that failed at tick 100 retry at the same ticks. Their final retry lands on a healthy server as a single 10x spike, which is above the 2x collapse point, so all of them fail. Jitter gives each client a different delay, so the same retries arrive as a load the server can absorb. This is the effect the AWS Builders' Library describes for backoff with jitter.
3. In a closed loop, a client that is waiting does not send new work, so backoff lowers the arrival rate. In an open loop, new users keep arriving at 85 per tick and each one still makes all 6 attempts. Load is the arrival rate times attempts per request, and backoff does not change attempts per request. You need something that limits the number of retries: a retry budget, a circuit breaker, or fewer attempts.
4. A budget trades a little availability during short blips for protection against storms. Choose it whenever the caller is a service with many clients (almost always). Keep the budget per client and per downstream dependency. Retry only at one layer of the stack, because retries at three layers multiply (5 x 5 x 5 attempts).
5. Send the key to the provider (most payment APIs accept an idempotency-key header) and persist it before you call. On restart, retry with the same key: the provider returns the original result instead of charging again. If the provider did not support keys, you would need a status lookup before retrying.

Further reading:

- [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/): AWS Builders' Library article on jitter, retry budgets and retrying at one layer only.
