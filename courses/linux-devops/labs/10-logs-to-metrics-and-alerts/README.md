---
title: "Logs to metrics and alerts"
slug: "10-logs-to-metrics-and-alerts"
number: 10
afterLesson: "28-monitoring-logging-and-alerting"
summary: "Turn two hours of access logs into request rate, error rate and latency percentiles, see the mean hide a slow tail, then tune alert rules until they catch the real incident without paging for every blip."
estimatedMinutes: 30
status: "review"
---

## Goal

Logs tell you what happened to each request. Metrics tell you how the service is doing. Alerts decide when to wake someone up. In this lab you build all three from one log file. You will:

- turn 72,000 log lines into per-window request rate, 5xx error rate, mean latency and p50, p95 and p99 latency;
- see a latency regression that the mean barely shows and p99 makes obvious;
- compare five alert rules on the same data: how many pages each sends, whether it catches the real incident, and how quickly;
- break the rules: too sensitive, too slow, and a threshold set inside normal behaviour.

The log is synthetic and every number in it is **illustrative**. It covers two hours of a service handling about 600 requests a minute, with three planted problems:

| Minutes | What happens |
|---|---|
| 25 to 39 | latency regression: 3% of requests take 2 to 3 seconds longer |
| 70 to 84 | the real incident: about 6% of requests fail with 5xx |
| 12, 47, 95, 108 | one-minute blips of about 8% errors, like a restart during a deploy |

The script writes the log to a temporary file, parses it back like a log pipeline would, and deletes it on exit.

This lab goes with [Monitoring, logging and alerting](../../lessons/28-monitoring-logging-and-alerting/index.md).

## Setup

Python 3.10 or newer.

```bash
cd courses/linux-devops/labs/10-logs-to-metrics-and-alerts
python3 logmetrics.py --help
```

Global options such as `--seed` go *before* the subcommand: `python3 logmetrics.py --seed 2 alerts`.

## Steps

1. **Look at the raw log.**

   ```bash
   python3 logmetrics.py sample
   ```

   ```text
   generated 72,030 log lines (3.7 MB) in /tmp/logmetrics-dnx87y5h/access.log

   2026-11-02T10:00:45.826Z GET /api/items/42 200 0.0297
   2026-11-02T10:00:05.632Z GET /api/items/42 502 0.0061
   2026-11-02T10:00:35.469Z GET /api/items 200 0.0273
   2026-11-02T10:00:56.349Z GET /api/items/42 200 0.0395
   2026-11-02T10:00:45.822Z GET /api/search 200 0.1045
   ```

   Each line is one request: timestamp, method, path, status, and latency in seconds. Lines are not in time order within a minute, as with logs merged from several servers. The parser only needs the minute, so the order inside a minute does not matter.

2. **Turn the log into metrics.**

   ```bash
   python3 logmetrics.py metrics
   ```

   ```text
   minutes    req/s   5xx %  mean ms  p50 ms  p95 ms  p99 ms   what happened
   --------------------------------------------------------------------------------
     0-4       10.3    0.42       50      45     103     139
     5-9        9.9    0.57       50      45      98     137
    10-14      10.4    1.56       51      45     102     138   blip
   ...
    25-29       9.9    0.27      123      45     118    2776   latency regression
    30-34      10.0    0.30      115      46     115    2806   latency regression
    35-39       9.6    0.59      141      46     132    2811   latency regression
   ...
    70-74       9.9    5.73       49      44      99     142   INCIDENT
    75-79      10.2    6.09       50      44     106     150   INCIDENT
    80-84       9.9    5.80       50      44     102     138   INCIDENT
   ...
   ```

   These are the "golden signals" for a request-serving service: traffic (`req/s`), errors (`5xx %`) and latency (`p50` to `p99`). The error rate counts only 5xx, because a 404 is usually the client's mistake, not an outage. A percentile answers "how slow is the slowest x%?": p99 = 2,776 ms means 1 request in 100 took at least 2.8 seconds. The script uses the nearest-rank method on the raw latencies in each window.

3. **Compare mean and p99 during the regression.** Look at minutes 25 to 39 again. The mean went from about 50 ms to 115 to 140 ms. That looks mild. p99 went from about 140 ms to 2,800 ms: a 20-fold jump. Three in every 100 users waited almost 3 seconds, and the mean spread their pain across everyone else. p50 did not move at all. Run per-minute windows to see it start:

   ```bash
   python3 logmetrics.py metrics --window 1
   ```

   ```text
    24         10.2    0.16       51      45     105     143
    25         10.2    0.16      146      45     137    2780   latency regression
    26          9.9    0.34      113      42     115    2686   latency regression
   ```

4. **Evaluate alert rules.**

   ```bash
   python3 logmetrics.py alerts --timeline
   ```

   ```text
   SLO 99.5% of requests succeed -> error budget 0.5%; burn rate 4x = 2.0% errors

   rule                                 pages  real problem caught  delay  false pages
   -----------------------------------------------------------------------------------
   5xx > 2% in any minute                   5       yes (incident)  0 min            4
   5xx > 2% for 5 min                       1       yes (incident)  4 min            0
   burn rate > 4x over 5m and 15m           1       yes (incident)  4 min            0
   mean latency > 500 ms for 5 min          0       NO (slow tail)      -            0
   p99 latency > 500 ms for 5 min           1      yes (slow tail)  4 min            0

   per-minute 5xx rate, 0-119 (. <1%  - 1-2%  + 2-5%  # >5%)  and where each rule fires (^):
     5xx rate    ............#..................................#......................##+#####+####+#..........#............#.......-...
     rule 1                  ^                                  ^                      ^^^^^^^^^^^^^^^          ^            ^
     rule 2                                                                                ^^^^^^^^^^^
     rule 3                                                                                ^^^^^^^^^^^^^^
   ```

   A "page" is one firing episode: the rule turns on, stays on, then turns off. `delay` is how many minutes after the problem started the rule first fired.

   - **Rule 1** catches the incident at once, but also pages for all 4 blips. Four out of five pages were for nothing that needed a human. People learn to ignore an alert like that.
   - **Rule 2** waits until the condition has held for 5 minutes (like the `for:` clause in Prometheus alerting rules). One page, the right one, 4 minutes late.
   - **Rule 3** is tied to an SLO. With a 99.5% availability target, the error budget is 0.5% of requests. A **burn rate** of 4x means errors are using the budget 4 times faster than the SLO allows (2% errors). The rule needs both a 5-minute and a 15-minute window to be above that. The short window makes it stop soon after recovery. The long window ignores one-minute blips.
   - **Rules 4 and 5** watch latency. The mean never crosses 500 ms, so rule 4 misses the regression completely. p99 catches it in 4 minutes.

   The burn-rate windows here are scaled down to fit a 2-hour log. Production rules for a 30-day SLO usually use windows from 5 minutes to several hours. See the further reading.

## Break it

1. **Make the error rule too sensitive.**

   ```bash
   python3 logmetrics.py alerts --threshold 0.01 --for 1
   ```

   ```text
   rule                                 pages  real problem caught  delay  false pages
   -----------------------------------------------------------------------------------
   5xx > 1% in any minute                   6       yes (incident)  0 min            5
   5xx > 1% for 1 min                       6       yes (incident)  0 min            5
   ...
   ```

   Six pages in two hours, five of them false. On a real rota that is a page every 20 minutes, most of them for restarts that fixed themselves. The SLO-based rule (not shown) is unchanged, because it does not use these flags.

2. **Make it too slow.**

   ```bash
   python3 logmetrics.py alerts --for 20
   ```

   ```text
   5xx > 2% for 20 min                      0        NO (incident)      -            0
   ```

   The incident lasted 15 minutes, so a rule that needs 20 bad minutes in a row never fires. Users saw 6% errors for a quarter of an hour and nobody was paged. Long `for:` durations trade missed incidents for quiet nights. Pick the duration from how long users can tolerate the problem, not from how often the alert annoys you.

3. **Set a threshold inside normal behaviour.**

   ```bash
   python3 logmetrics.py alerts --latency-ms 140
   ```

   ```text
   mean latency > 140 ms for 5 min          0       NO (slow tail)      -            0
   p99 latency > 140 ms for 5 min           4      yes (slow tail)  2 min            3
   ```

   Normal p99 is about 135 to 150 ms, so a 140 ms threshold sits right in the noise. The rule fires and clears at random: 3 of its 4 pages are false. Look at the normal range of a metric over days (step 2) before choosing a threshold, and leave clear room above it.

## Questions

1. Why does the error rate in this lab count only 5xx responses and not 404s?
2. During minutes 25 to 39, p50 did not change and the mean rose by about 2.5 times. Why did p99 rise by about 20 times?
3. Rule 2 is quieter than rule 1 but 4 minutes slower. How would you decide whether that delay is acceptable?
4. Why does the burn-rate rule need *two* windows? What goes wrong with only the 15-minute window? With only the 5-minute window?
5. Run `python3 logmetrics.py metrics --window 15`. Why does p99 for minutes 15 to 29 look much better than for minutes 30 to 44, when the regression covers both?

## Solution notes

1. A 5xx means the server failed. A 4xx usually means the client asked for something wrong (a missing page, bad input, no permission). Counting 4xx would make the error rate move with client behaviour, such as a crawler requesting old URLs, rather than with service health. Watch 4xx separately: a sudden jump can still mean a broken release, for example a renamed route.
2. Only 3% of requests got slower, by 2 to 3 seconds. The median request is not one of them, so p50 is unchanged. The mean adds 3% × about 2.5 s ≈ 75 ms to a 50 ms baseline, so it rises to roughly 125 ms. p99 looks at the slowest 1% of requests, and all of those are now in the slow 3%, so it jumps to the slow requests' latency: about 2.8 s.
3. Compare it with the SLO and the error budget. At 6% errors, 4 extra minutes cost about 4 × 600 × 6% ≈ 144 failed requests. With a 0.5% budget on 600 requests a minute, the 2-hour budget is about 360 failed requests. So a 4-minute delay uses a large share of it. If that is too much, page faster on high error rates (a second rule with a higher threshold and a short window) rather than paging on every blip.
4. The long window makes the rule ignore short blips: one bad minute barely moves a 15-minute average. The short window makes the rule stop firing soon after the problem ends, and also requires that the problem is still happening now. With only the 15-minute window, the alert keeps firing for many minutes after recovery. With only the 5-minute window, a single 8% blip pushes the 5-minute rate above 2%, and you are back to rule 1's false pages.
5. The window 15 to 29 contains only 5 minutes of the regression (25 to 29) and 10 normal minutes. Slow requests are then about 1% of the window, right at the p99 boundary, so p99 lands partly inside the normal range. Wide windows smooth out short problems, and percentiles of wide windows hide problems that affect only part of the window. This is also why you cannot average percentiles from short windows to get the percentile of a long one. Keep raw data or histograms instead.

Further reading:

- [Google SRE book: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): the four golden signals and why tail latency matters.
- [Google SRE Workbook: Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/): burn rates and multiwindow alerts, with production window sizes.
- [Prometheus docs: Alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/): the `for` clause.
- [Prometheus docs: Histograms and summaries](https://prometheus.io/docs/practices/histograms/): how percentiles are computed from metrics, and why you cannot average them.
