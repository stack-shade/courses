---
title: "Load-balancing algorithms under load"
slug: "03-load-balancer-algorithms"
number: 3
afterLesson: "12-load-balancing-and-traffic-management"
summary: "Compare p50 and p99 latency for random, round robin, least connections and power-of-two-choices, then break them with slow servers, stale load data and heavy-tailed requests."
estimatedMinutes: 40
status: "review"
---

## Goal

Every load balancer spreads requests. The algorithm decides how badly a busy or slow server hurts your tail latency. In this lab you measure four algorithms on the same simulated traffic:

- **random**: pick any server;
- **round robin**: take servers in turn;
- **least connections** (`least-conn`): pick the server with the fewest requests in progress;
- **power of two choices** (`p2c`): pick two servers at random, send to the less loaded one.

You will see that spreading requests evenly by count is not the same as spreading load evenly, why p99 rises much faster than p50 as utilization grows, and why `p2c` is the safer default when load data is out of date.

It follows [Load balancing and traffic management](../../lessons/12-load-balancing-and-traffic-management/index.md).

```mermaid
flowchart LR
    C["Poisson arrivals"] --> LB{"Load balancer algorithm"}
    LB --> S1["Server 1 queue"]
    LB --> S2["Server 2 queue"]
    LB --> S3["... Server N queue"]
    M["Load view (live or stale)"] -.-> LB
```

## Setup

You need Python 3.10 or newer. The lab uses the standard library only, so there is nothing to install.

```bash
cd courses/system-design/labs/03-load-balancer-algorithms
python3 lb_sim.py --help
```

The model (illustrative defaults, change them with flags):

- 10 servers. Each processes one request at a time, first in first out. Mean service time is 10 ms, so one server handles about 100 requests per second.
- Requests arrive as a Poisson process. The rate is chosen so the fleet runs at the target utilization (default 70%).
- Service times are exponential by default. `--service heavy` switches to a lognormal distribution with the same mean but a long tail (a few requests are 20× to 100× the mean).
- Latency is queueing time plus service time. 200,000 requests per algorithm. A full run takes about 2 seconds.
- `busiest` is the share of requests the busiest server received. With 10 servers, 10% is perfectly even by count.

## Steps

1. **Compare the four algorithms at 70% utilization.**

   ```bash
   python3 lb_sim.py
   ```

   Expected output (real run):

   ```text
   servers=10 utilization=70% mean service=10.0 ms service=exp slow=0x3.0 stale=0.0 ms requests=200,000

   algorithm         mean     p50       p90       p99     p99.9  busiest   (latency in ms)
   random            32.4    22.7      74.4     146.3     226.3    10.1%
   round-robin       20.1    13.9      46.2      92.2     147.7    10.0%
   least-conn        11.5     8.1      26.6      52.3      76.4    10.1%
   p2c               16.8    12.6      37.3      68.4      96.6    10.1%
   ```

   Every algorithm sends almost exactly 10% of requests to each server. The p99 still differs by nearly 3×. Even count does not mean even load: random and round robin do not look at queues, so a server that just drew a few long requests keeps receiving its share anyway. Least connections looks at every queue. `p2c` looks at only two, and still recovers most of the gain.

2. **Sweep utilization.**

   ```bash
   python3 lb_sim.py --sweep
   ```

   Expected output (real run, 100,000 requests per cell):

   ```text
   p99 latency (ms) by utilization
   algorithm        50%     70%     80%     90%     95%
   random          87.7   143.9   212.7   379.3   612.1
   round-robin     60.1    90.8   131.3   254.7   456.1
   least-conn      46.2    51.9    58.2    77.1   133.1
   p2c             56.7    68.7    78.5   101.7   137.9
   ```

   Going from 50% to 95% utilization multiplies random's p99 by 7× and least connections' p99 by about 3×. This is queueing theory in a table: waiting time grows roughly like 1 / (1 − utilization), so the last 10% of utilization costs the most latency. A load-aware algorithm lets you run hotter for the same p99, which is real money at fleet scale.

## Break it

1. **Add slow servers.** Two of the ten servers are 3× slower (a noisy neighbor, an older machine type, or a garbage-collection storm).

   ```bash
   python3 lb_sim.py --slow-servers 2 --slow-factor 3
   ```

   Expected output (real run):

   ```text
   algorithm         mean     p50       p90       p99     p99.9  busiest  to slow   (latency in ms)
   random        26,487.9    24.7 132,072.0 251,305.1 265,483.1    10.1%    20.0%
   round-robin   27,302.6    15.6 135,926.6 259,170.1 273,158.7    10.0%    20.0%
   least-conn        14.1     8.9      31.6      85.3     163.6    11.4%     9.7%
   p2c               23.0    14.6      49.9     150.9     252.9    11.3%    10.3%
   ```

   Random and round robin still send 20% of traffic to the slow pair. Together those two servers can handle only about 11% of the offered load, but they are sent 20%, so their queues grow without bound for the whole run, and the p99 reaches minutes. The p50 still looks healthy, which is how this failure hides. Least connections and `p2c` notice the long queues and send the slow servers only about 10% of requests. Try `--utilization 0.4`: random and round robin still fail, because each slow server is still above 100% busy.

2. **Make the load data stale.** Real balancers often see load through delayed reports: health checks, metrics scraped every few seconds, or many balancer instances that each see only their own traffic. `--stale-ms` refreshes the load view only every N milliseconds.

   ```bash
   python3 lb_sim.py --stale-ms 50
   python3 lb_sim.py --stale-ms 200
   ```

   Expected output (least-conn and p2c rows):

   ```text
   stale 50 ms:   least-conn  p99   243.2    p2c  p99  104.3
   stale 200 ms:  least-conn  p99 1,208.5    p2c  p99  177.7
   ```

   With live data, least connections was the best algorithm. With data 200 ms old it is the worst by far, 8× worse than random's 146 ms. Every request in the refresh window sees the same "least loaded" server, so they all go there. This is the herd effect. `p2c` degrades gently because two random picks rarely agree, so the herd is broken up. Mitzenmacher's analysis of the power of two choices explains the gain, and his later paper "How Useful Is Old Information?" studies exactly this stale-data herd effect.

3. **Use heavy-tailed request sizes.**

   ```bash
   python3 lb_sim.py --service heavy
   ```

   Expected output (real run):

   ```text
   algorithm         mean     p50       p90       p99     p99.9  busiest   (latency in ms)
   random           117.8    34.8     327.6   1,032.8   1,727.3    10.1%
   round-robin       99.6    23.0     274.9     986.3   2,350.6    10.0%
   least-conn        15.0     4.4      34.7     168.6     482.7    10.3%
   p2c               30.7    10.0      74.1     303.7     823.8    10.2%
   ```

   Same mean request size, same utilization, and round robin's p99 is now 10× worse than in step 1. With a long tail, one huge request blocks everything queued behind it (head-of-line blocking). Round robin keeps feeding that queue. Load-aware algorithms route around it.

## Questions

1. In step 1 every algorithm sent 10% of requests to each server. Why did their p99 values differ so much?
2. From the sweep, if your p99 target is 100 ms, roughly what utilization can each algorithm sustain?
3. In Break it 1, why is the p50 for random almost normal while the p99 is in minutes?
4. Why does least connections fall apart with stale data while `p2c` does not?
5. A real least-connections balancer counts its own open connections, which are always current. When does it still behave like the stale case?

## Solution notes

1. Count is not load. Service times vary, so at any moment some queues are long and some are empty. Random and round robin ignore queue length and keep adding work to long queues. A load-aware choice sends work to short queues, which cuts the waiting time that dominates the tail.
2. Reading the table: random crosses 100 ms at roughly 55% utilization (87.7 ms at 50%, 143.9 ms at 70%), round robin at roughly 72%, `p2c` at about 90%, and least connections at about 92%. The exact numbers depend on the model, but the shape holds: load-aware routing buys utilization headroom.
3. Eight healthy servers serve 80% of requests normally, so the median request is fine. Only requests to the two overloaded servers wait, and their queues grow for the whole run. Averages and medians hide this; per-server latency and p99 reveal it. Outlier detection (ejecting slow hosts) is the usual operational fix.
4. Least connections is deterministic: with the same stale view, every decision in the window picks the same server. `p2c` randomizes which two servers are compared, so decisions in the same window spread across many servers. Each server can only be chosen when it is in the random pair, which caps how much traffic stale data can pile on it.
5. When many balancer instances share the same servers. Each instance sees only its own connections, so the true load on a server is invisible, and instances can all pick the same server at once. Long-lived connections (HTTP/2, gRPC, WebSockets) cause a related problem: one connection carries many requests, so connection count stops meaning load. Request-level balancing or `p2c` on a latency or in-flight-request signal works better there.

Sources behind this lab: Mitzenmacher, [The Power of Two Choices in Randomized Load Balancing (IEEE TPDS 2001)](https://www.eecs.harvard.edu/~michaelm/postscripts/tpds2001.pdf) for the two-choices result, and the [Envoy load balancer documentation](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers) for how a production proxy implements least request with two random choices.
