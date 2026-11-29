---
title: "Load-balancing simulation"
slug: 05-load-balancing-simulation
order: 5
stage: B
summary: "Simulate round robin, random, least-connections and power-of-two-choices balancing across servers of different speeds, and compare p50 and p99 latency as load grows."
level: intermediate
estimatedMinutes: 45
status: draft
prerequisites: [09-traffic-management-and-load-balancing]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will see why the balancing algorithm matters most when servers are not identical:

- Compare four policies on the same request stream: round robin, random, least connections and power of two choices (P2C).
- Measure p50 and p99 latency at 30%, 50% and 80% of fleet capacity.
- Explain why "fair" policies that ignore server state overload the slowest server.

Background: [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md).

## Setup

- Python 3.10+, standard library only. Runtime is about 10 to 20 seconds.

Model used by the script:

- 10 servers. Each has one worker and a FIFO queue. Six run at full speed, three at half speed, and one at quarter speed. That is a typical mix after a partial hardware refresh, or with one noisy neighbour.
- Service time is exponential with a mean of 10 ms on a full-speed server, so a half-speed server takes 20 ms on average.
- Fleet capacity = `sum(speeds) / 10 ms = 7.75 / 0.010 s = 775 req/s`.
- Arrivals are Poisson. 200,000 requests per run.
- "Outstanding" means requests queued or running on a server. Least connections and P2C read it at the moment each request arrives.

## Steps

1. Save the script as `lb_sim.py` and run `python3 lb_sim.py`.
2. Before you look, predict the result: at 50% load, can round robin keep up? The quarter-speed server can do 25 req/s. Round robin sends it 10% of 388 req/s.
3. Compare the `share on 0.25x server` column across policies. Which policies adapt?
4. Set all `SPEEDS` to `1.0` and rerun. How much do the four policies differ when servers are identical?
5. Make the state stale: in `least_connections`, read `outstanding` only every 50th request and reuse the old value in between. Many load balancers see delayed state, and the effect is easy to observe.
6. Try `power_of_three` (sample 3, pick the least loaded) and compare it with P2C.

```python
"""Load-balancing simulation (Lab 05).

Ten single-worker FIFO servers with different speeds receive Poisson arrivals.
We compare four balancing policies on p50/p99 latency.
"""
import random
from collections import deque

SEED = 1
REQUESTS = 200_000
MEAN_SERVICE_MS = 10.0            # on a speed-1.0 server
SPEEDS = [1.0] * 6 + [0.5] * 3 + [0.25]   # 6 fast, 3 half-speed, 1 quarter-speed
CAPACITY_RPS = sum(SPEEDS) / (MEAN_SERVICE_MS / 1000)   # total requests/s the fleet can serve


class Server:
    def __init__(self, speed):
        self.speed = speed
        self.free_at = 0.0            # time the worker finishes its current backlog
        self.in_flight = deque()      # completion times of queued/running requests
        self.served = 0

    def outstanding(self, now):
        while self.in_flight and self.in_flight[0] <= now:
            self.in_flight.popleft()
        return len(self.in_flight)

    def submit(self, now, work_ms):
        start = max(now, self.free_at)
        done = start + work_ms / self.speed
        self.free_at = done
        self.in_flight.append(done)
        self.served += 1
        return done - now             # latency in ms


def round_robin():
    i = -1
    def pick(servers, now, rng):
        nonlocal i
        i = (i + 1) % len(servers)
        return servers[i]
    return pick


def random_choice():
    return lambda servers, now, rng: rng.choice(servers)


def least_connections():
    return lambda servers, now, rng: min(servers, key=lambda s: s.outstanding(now))


def power_of_two():
    def pick(servers, now, rng):
        a, b = rng.sample(servers, 2)
        return a if a.outstanding(now) <= b.outstanding(now) else b
    return pick


def percentile(sorted_values, p):
    idx = min(len(sorted_values) - 1, int(p / 100 * len(sorted_values)))
    return sorted_values[idx]


def simulate(policy_factory, utilization):
    rng = random.Random(SEED)
    servers = [Server(s) for s in SPEEDS]
    pick = policy_factory()
    arrival_rate_per_ms = utilization * CAPACITY_RPS / 1000
    now = 0.0
    latencies = []
    for _ in range(REQUESTS):
        now += rng.expovariate(arrival_rate_per_ms)
        work = rng.expovariate(1 / MEAN_SERVICE_MS)
        latencies.append(pick(servers, now, rng).submit(now, work))
    latencies.sort()
    slowest_share = servers[-1].served / REQUESTS
    return percentile(latencies, 50), percentile(latencies, 99), slowest_share


if __name__ == "__main__":
    policies = [("round robin", round_robin), ("random", random_choice),
                ("least connections", least_connections), ("power of two", power_of_two)]
    print(f"Fleet capacity: {CAPACITY_RPS:,.0f} req/s across {len(SPEEDS)} servers {SPEEDS}")
    for util in [0.3, 0.5, 0.8]:
        print(f"\n=== offered load = {util:.0%} of capacity ({util * CAPACITY_RPS:,.0f} req/s) ===")
        print(f"{'policy':<18} {'p50 ms':>9} {'p99 ms':>10} {'share on 0.25x server':>22}")
        for name, factory in policies:
            p50, p99, share = simulate(factory, util)
            print(f"{name:<18} {p50:>9.1f} {p99:>10,.1f} {share:>22.1%}")
```

## Expected results

The simulation is seeded and single-threaded, so the output is the same on every run with the same Python version:

```text
Fleet capacity: 775 req/s across 10 servers [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.25]

=== offered load = 30% of capacity (232 req/s) ===
policy                p50 ms     p99 ms  share on 0.25x server
round robin             10.9      781.4                  10.0%
random                  14.5    1,353.1                  10.0%
least connections        7.0       47.8                   0.1%
power of two             9.9      108.1                   6.6%

=== offered load = 50% of capacity (388 req/s) ===
policy                p50 ms     p99 ms  share on 0.25x server
round robin             14.4  260,946.2                  10.0%
random                  21.4  250,572.7                  10.0%
least connections        7.5       58.3                   1.0%
power of two            11.9      127.1                   5.4%

=== offered load = 80% of capacity (620 req/s) ===
policy                p50 ms     p99 ms  share on 0.25x server
round robin             29.2  435,335.6                  10.0%
random                  47.7  423,783.3                  10.0%
least connections       11.1       87.5                   2.9%
power of two            21.6      203.0                   3.9%
```

What to notice:

- **Round robin and random fall over at 50% load.** Each sends 10% of traffic to the quarter-speed server: 38.8 req/s against a capacity of 25 req/s. That queue grows without limit, so p99 is minutes, not milliseconds. The fleet is only half busy, yet 10% of users wait for ever. At 30% load (23.2 req/s, just under 25) the slow server stays stable but very busy, and p99 is still near one second.
- **Least connections adapts.** Slow servers keep requests longer, so their outstanding count is higher and they receive fewer new requests. The slow server gets 0.1% to 3% of traffic. p99 stays under 100 ms even at 80% load.
- **P2C gets most of the benefit with two probes.** It does not need a global view of all servers. Its p99 is about 2 times that of least connections here, and about 2,000 times better than round robin at 50% load.
- **Identical servers (step 4)** shrink the gap a lot. At 30% load, p99 is about 49 ms for round robin, 65 ms for random, 46 ms for least connections and 50 ms for P2C. At 80% load the gap comes back (about 134, 245, 60 and 79 ms), because service times vary and only the load-aware policies react to queues that build up by chance. The "share" column means little here: least connections breaks ties towards the lowest-numbered server, so the last server gets less traffic.

## Break it

1. **Stale state (step 5).** With least connections reading old counts, every request in a burst goes to the same "least loaded" server, which becomes the most loaded. This herd effect is why P2C with random sampling is popular in distributed load balancers: two random probes rarely choose the same victim.
2. **A failing server that answers fast.** Give one server speed `50.0` but make it return errors (pretend every request it serves fails). Least connections now sends it most of the traffic, because it always looks idle. Real balancers need health checks and outlier ejection, not just load signals.
3. **Overload the whole fleet.** Set utilization to `1.05`. No policy saves you. Queues grow everywhere, and the fix is admission control or load shedding, not a better algorithm.

## Reflection

- Why does round robin's p50 look acceptable while its p99 is terrible? What does this say about dashboards that show only averages?
- Least connections needs one balancer that sees every request. What happens when you run 20 balancer instances, each with its own counts?
- Weighted round robin (weights proportional to speed) would also fix this simulation. Why is it fragile in production?
- Which policy would you pick for long-lived WebSocket connections, where "connections" are not a good proxy for load?

## Solution notes

- A queue is stable only when its arrival rate is below its service rate. Policies that split traffic evenly fail as soon as any one server's share exceeds its capacity. The weakest server, not the average one, sets the fleet's maximum safe load.
- p50 measures the typical request, which lands on a fast server. p99 measures the unlucky 1%, and 10% of requests land on the slow server. Always chart percentiles: [Observability](../lessons/20-observability.md).
- Many balancer instances each see only their own share of in-flight requests. They can still make good choices with local least-requests or P2C, because the local count is correlated with server load. Exact global least connections needs shared state that is always stale.
- Static weights drift: a server's real speed changes with noisy neighbours, garbage collection, cache warmth and CPU throttling. Load-aware policies (P2C on latency or in-flight count, as in EWMA balancers) adapt automatically.
- For WebSockets, balance on a signal that tracks real cost: active sessions weighted by message rate, CPU or memory. Plan how to drain and rebalance long-lived connections during deploys.
