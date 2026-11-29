---
title: "Retries, backoff and jitter"
slug: 08-retries-backoff-and-jitter
order: 8
stage: C
summary: "Simulate a thousand clients retrying against a server that is recovering from an outage, and measure how immediate retries, exponential backoff and full jitter change load, recovery time and success."
level: advanced
estimatedMinutes: 45
status: draft
prerequisites: [15-partial-failure-timeouts-and-retries]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will reproduce a retry storm and fix it:

- See how immediate retries multiply load by orders of magnitude during an outage and keep the server overloaded after it recovers.
- See why exponential backoff *without* jitter still fails: clients stay synchronized and arrive in waves.
- Measure how full jitter spreads retries so the server can drain the backlog.

Background: [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).

## Setup

- Python 3.10+, standard library only. Runtime is under 2 seconds.

The model (read the docstring at the top of the script):

- 1,000 clients each send one request in the first 100 ms.
- The server is down for the first 2 s. Every request fails.
- After that it can do 20 requests of useful work per 10 ms tick (2,000 req/s).
- **Congestion collapse**: in a tick with `n > 20` arrivals, each request succeeds with probability `(20 / n)^2`, so goodput is `400 / n` per tick. An overloaded server does *less* useful work, not the same amount. It spends effort on parsing, queueing and timing out work it then abandons.
- Clients retry until they succeed or until 30 s have passed.
- Policies: `no backoff` (retry on the next tick), `exponential` (`min(4 s, 50 ms × 2^attempt)`), and `full jitter` (a uniform random delay between 0 and that exponential value).

## Steps

1. Save the script as `backoff.py` and run `python3 backoff.py`.
2. Read the summary table. For each policy, note total calls (load on the server), how many clients succeeded, and when the last one finished.
3. Read the histograms. In the `exponential` one, find the waves and explain why each wave is about 1,000 requests.
4. Add an `equal_jitter` policy: `d = min(CAP_MS, BASE_MS * 2 ** attempt)`, then return `d / 2 + rng.uniform(0, d / 2)`. Compare it with full jitter.
5. Add a retry budget: a client may retry only while total retries are below 10% of total first attempts in the last second. (Keep a global counter in `simulate`.) How does it change `no backoff`?
6. Change `OUTAGE_MS` to 10,000. Which policies still finish before the 30 s horizon?

```python
"""Retries, exponential backoff and jitter against a recovering server (Lab 08).

Time advances in 10 ms ticks. The server is down for the first 2 s. After that
it can do CAPACITY requests of useful work per tick. When more requests arrive
than it can handle, it wastes effort on work it later abandons, so goodput falls
to CAPACITY**2 / arrivals (congestion collapse). Each request in an overloaded
tick succeeds with probability (CAPACITY / arrivals) ** 2.
"""
import math
import random
from collections import defaultdict

CLIENTS = 1_000
TICK_MS = 10
OUTAGE_MS = 2_000
CAPACITY = 20                  # 20 per tick = 2,000 req/s
BASE_MS = 50
CAP_MS = 4_000
HORIZON_MS = 30_000            # clients give up after 30 s
HIST_BUCKET_MS = 500
HIST_UNTIL_MS = 10_000


def no_backoff(attempt, rng):
    return 0                                         # retry on the next tick


def exponential(attempt, rng):
    return min(CAP_MS, BASE_MS * 2 ** attempt)


def full_jitter(attempt, rng):
    return rng.uniform(0, min(CAP_MS, BASE_MS * 2 ** attempt))


def simulate(policy, seed=11):
    rng = random.Random(seed)
    schedule = defaultdict(list)                     # tick -> [(client, attempt)]
    for c in range(CLIENTS):                         # first requests within 100 ms
        schedule[int(rng.uniform(0, 100) // TICK_MS)].append((c, 0))
    calls = 0
    done_ms = []
    hist = defaultdict(int)
    peak_rps = 0
    for tick in range(HORIZON_MS // TICK_MS):
        batch = schedule.pop(tick, [])
        if not batch:
            continue
        n = len(batch)
        calls += n
        hist[tick * TICK_MS // HIST_BUCKET_MS] += n
        peak_rps = max(peak_rps, n * 1000 // TICK_MS)
        if tick * TICK_MS < OUTAGE_MS:
            p = 0.0
        else:
            p = 1.0 if n <= CAPACITY else (CAPACITY / n) ** 2
        for client, attempt in batch:
            if rng.random() < p:
                done_ms.append(tick * TICK_MS)
            else:
                delay_ticks = max(1, math.ceil(policy(attempt, rng) / TICK_MS))
                schedule[tick + delay_ticks].append((client, attempt + 1))
    done_ms.sort()
    p50 = done_ms[len(done_ms) // 2] / 1000 if done_ms else float("nan")
    last = done_ms[-1] / 1000 if done_ms else float("nan")
    return calls, len(done_ms), p50, last, peak_rps, hist


def histogram(hist):
    top = max(hist.values())
    scale = max(1, math.ceil(top / 50))
    lines = [f"  (# = {scale:,} requests)"]
    for b in range(HIST_UNTIL_MS // HIST_BUCKET_MS):
        n = hist.get(b, 0)
        lines.append(f"  {b * HIST_BUCKET_MS / 1000:5.1f}s {n:8,} {'#' * math.ceil(n / scale)}")
    return "\n".join(lines)


if __name__ == "__main__":
    policies = [("no backoff", no_backoff), ("exponential", exponential), ("full jitter", full_jitter)]
    print(f"{CLIENTS:,} clients, outage {OUTAGE_MS / 1000:.0f} s, capacity "
          f"{CAPACITY * 1000 // TICK_MS:,} req/s, clients give up at {HORIZON_MS / 1000:.0f} s\n")
    print(f"{'policy':<12} {'calls':>9} {'succeeded':>10} {'p50 done':>9} {'last done':>10} {'peak req/s':>11}")
    hists = {}
    for name, policy in policies:
        calls, ok, p50, last, peak, hist = simulate(policy)
        hists[name] = hist
        print(f"{name:<12} {calls:>9,} {ok:>10,} {p50:>8.2f}s {last:>9.2f}s {peak:>11,}")
    for name, _ in policies:
        print(f"\nRequests per {HIST_BUCKET_MS} ms window: {name}")
        print(histogram(hists[name]))
```

## Expected results

The simulation is seeded, so you should see this output exactly:

```text
1,000 clients, outage 2 s, capacity 2,000 req/s, clients give up at 30 s

policy           calls  succeeded  p50 done  last done  peak req/s
no backoff   1,049,324      1,000    11.59s     14.90s     100,000
exponential     12,091        357    14.44s     26.44s      20,600
full jitter      7,872      1,000     2.95s      5.87s      27,100

Requests per 500 ms window: no backoff
  (# = 1,000 requests)
    0.0s   45,415 ##############################################
    0.5s   50,000 ##################################################
    1.0s   50,000 ##################################################
    1.5s   50,000 ##################################################
    2.0s   49,574 ##################################################
    2.5s   48,576 #################################################
    3.0s   47,697 ################################################
    3.5s   46,734 ###############################################
    4.0s   45,629 ##############################################
    4.5s   44,492 #############################################
    5.0s   43,142 ############################################
    5.5s   42,006 ###########################################
    6.0s   41,022 ##########################################
    6.5s   40,015 #########################################
    7.0s   38,674 #######################################
    7.5s   37,281 ######################################
    8.0s   35,819 ####################################
    8.5s   34,426 ###################################
    9.0s   33,051 ##################################
    9.5s   31,303 ################################

Requests per 500 ms window: exponential
  (# = 80 requests)
    0.0s    4,000 ##################################################
    0.5s    1,000 #############
    1.0s        0
    1.5s    1,000 #############
    2.0s        0
    2.5s        0
    3.0s    1,000 #############
    3.5s        0
    4.0s        0
    4.5s        0
    5.0s        0
    5.5s        0
    6.0s      966 #############
    6.5s        0
    7.0s        0
    7.5s        0
    8.0s        0
    8.5s        0
    9.0s        0
    9.5s        0

Requests per 500 ms window: full jitter
  (# = 96 requests)
    0.0s    4,784 ##################################################
    0.5s    1,057 ############
    1.0s      623 #######
    1.5s      408 #####
    2.0s      336 ####
    2.5s      175 ##
    3.0s      158 ##
    3.5s      128 ##
    4.0s      106 ##
    4.5s       70 #
    5.0s       21 #
    5.5s        6 #
    6.0s        0
    6.5s        0
    7.0s        0
    7.5s        0
    8.0s        0
    8.5s        0
    9.0s        0
    9.5s        0
```

What to notice:

- **No backoff**: about 1 million calls for 1,000 useful requests, a 1,000 times amplification. Peak load is 100,000 req/s against a server that can do 2,000. After recovery, goodput is only `400 / 1,000 ≈ 0.4` requests per tick, so the backlog drains slowly. The last client finishes after about 15 s, although the outage lasted 2 s.
- **Exponential without jitter**: far fewer calls (about 12,000), but only about a third of clients succeed within 30 s. All clients started within 100 ms and use the same delays, so they retry together. Each wave is roughly 1,000 requests landing in the same few ticks, and each tick collapses. The histogram shows spikes at about 0.0 s, 0.5 s, 1.5 s, 3.0 s and 6.0 s, with silence in between. The server sits idle between the waves.
- **Full jitter**: all 1,000 clients succeed. Median completion is about 3 s, the last one finishes before 6 s, and there are about 7,900 calls in total. The histogram decays smoothly, because retries spread across the whole backoff window.
- Equal jitter (step 4) does about as well as full jitter in this model: about 7,060 calls, median 2.5 s, last success 5.8 s. Its guaranteed minimum delay avoids the very short retries that full jitter sometimes picks. Both work. The big win is having *any* randomness.

## Break it

1. **Lower the cap.** Set `CAP_MS = 200`. The delay stops growing after a few attempts. Full jitter now behaves almost like a fixed 0 to 200 ms random delay. Does the server still recover?
2. **Remove the collapse.** Change the overload rule to `p = CAPACITY / n` (goodput stays at 20 per tick). The difference between policies shrinks a lot. Collapse is what turns retries from wasteful into dangerous.
3. **Synchronize the start.** Make all 1,000 first requests arrive at `t = 0` exactly. Even full jitter now starts with a large spike. Real triggers for this: cron jobs at the top of the hour, a mobile app push notification, or a cache flush.
4. **Layered retries.** Imagine three layers (client, API gateway, service), each retrying 3 times. A failure at the bottom causes up to `3 × 3 × 3 = 27` attempts. Model it by multiplying each "fail" into three scheduled retries.

## Reflection

- Why does exponential backoff alone not prevent synchronized retries? What does jitter break?
- What other mechanisms keep a recovering server alive, besides client backoff? Think about the server side.
- Where should retries happen in a deep call chain, and where should they be disabled?
- A payment API returns `503` with `Retry-After: 5`. How should a well-behaved client combine that header with its own backoff?

## Solution notes

- Backoff spaces out attempts *per client*. Without randomness, clients that failed together stay in step for ever, and each retry wave hits the server at once. Jitter breaks that correlation. Full jitter spreads attempt `k` uniformly over `[0, base × 2^k]`, so the arrival rate falls as the window grows.
- Server-side protection: load shedding (reject early and cheaply, before doing expensive work), concurrency limits, queue length limits with a deadline, `429`/`503` with `Retry-After`, and circuit breakers in callers (lab 11). Admission control keeps goodput near capacity instead of letting it collapse.
- Retry in one layer only, usually the one closest to the user that knows the request is idempotent. Inner layers should fail fast and pass errors up. Use retry budgets (for example "retries at most 10% of requests") so that retries cannot multiply load during an outage.
- `Retry-After`: wait at least that long, and add jitter on top, so that all clients told "5 s" do not return in the same tick.
- Every retry must be safe to repeat. Pair retries with idempotency keys (lab 06) for any request with side effects.
