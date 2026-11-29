---
title: "Quorum simulation"
slug: 09-quorum-simulation
order: 9
stage: C
summary: "Simulate N replicas with configurable read and write quorums, random delays and failures, and count stale reads, unavailable requests and tail latency for each R/W choice."
level: advanced
estimatedMinutes: 50
status: draft
prerequisites: [12-replication-and-partitioning, 16-consistency-models]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will test the quorum rule from [Consistency models](../lessons/16-consistency-models.md) with numbers:

- When `R + W > N`, every read quorum overlaps every write quorum. A read should never miss an acknowledged write.
- When `R + W ≤ N`, reads can be stale. You will measure how often.
- Larger quorums cost availability and latency. You will measure that too.

## Setup

- Python 3.10+, standard library only. Runtime is about 5 seconds.

The model:

- One key, N replicas. A writer writes version `v` every 10 ms (5,000 writes).
- Each replica applies a write after an exponential delay (mean 5 ms), or misses it with probability 5%. There is no read repair or anti-entropy in this lab, so a missed write stays missed until a newer one arrives.
- The writer counts a write as **acknowledged** when W replicas have applied it and their acks have travelled back. A write fails if fewer than W ack within 50 ms. A failed write is **not rolled back** on the replicas that did apply it. That is how leaderless stores behave too.
- A reader queries all N replicas. Each one fails to answer with probability 5%. The reader uses the first R responses and returns the highest version among them. A read fails if fewer than R answer within 50 ms.
- A read is **stale** if it returns a version older than the newest write acknowledged before the read started.

## Steps

1. Save the script as `quorum.py` and run `python3 quorum.py`.
2. Before you read the output, mark each `(N, R, W)` row as "can be stale" or "never stale".
3. Compare `(3, 1, 3)` with `(3, 3, 1)`. Both satisfy `R + W > N`. Which one hurts writes and which one hurts reads?
4. Set `DROP_PROB = 0.0` and `READ_FAIL_PROB = 0.0`. Which rows still show stale reads, and why? (Delay alone causes them.)
5. Set `MEAN_DELAY_MS = 20.0`. What happens to failures with `TIMEOUT_MS = 50`?
6. Add read repair: after a read, any responding replica that returned an older version than the result gets the newer version applied at the response time. Rerun `(3, 1, 1)` and compare staleness.

```python
"""Quorum reads and writes with random delays and failures (Lab 09).

One key, N replicas. A writer sends version v to every replica every 10 ms.
Each replica applies the write after a random network delay, or drops it.
The write is acknowledged once W replicas have applied it. Readers query all
replicas and use the first R responses, returning the highest version seen.
A read is STALE if it returns a version older than the newest write that was
acknowledged before the read started.
"""
import bisect
import random

WRITES = 5_000
WRITE_EVERY_MS = 10.0
READS = 20_000
MEAN_DELAY_MS = 5.0          # one-way network + disk delay, exponential
DROP_PROB = 0.05             # a replica misses a write (no repair in this lab)
READ_FAIL_PROB = 0.05        # a replica fails to answer a read
TIMEOUT_MS = 50.0            # a request with no quorum by then fails


def run(n, r, w, seed=5):
    rng = random.Random(seed)
    # applied[i] = sorted list of (apply_time, version) for replica i
    applied = [[] for _ in range(n)]
    acked = []                               # (ack_time, version), versions increase
    write_fail = 0
    write_lat = []
    for v in range(1, WRITES + 1):
        t = v * WRITE_EVERY_MS
        times = []
        for i in range(n):
            if rng.random() < DROP_PROB:
                continue
            at = t + rng.expovariate(1 / MEAN_DELAY_MS)
            applied[i].append((at, v))
            times.append(at + rng.expovariate(1 / MEAN_DELAY_MS))   # ack travels back
        times.sort()
        if len(times) >= w and times[w - 1] - t <= TIMEOUT_MS:
            acked.append((times[w - 1], v))
            write_lat.append(times[w - 1] - t)
        else:
            write_fail += 1
    for lst in applied:
        lst.sort()
    # Highest version applied at time x on replica i (versions may apply out of order).
    prefix_max = []
    for lst in applied:
        best, pm = 0, []
        for _, ver in lst:
            best = max(best, ver)
            pm.append(best)
        prefix_max.append(([a for a, _ in lst], pm))
    acked.sort()
    ack_times = [a for a, _ in acked]
    ack_best = []
    best = 0
    for _, ver in acked:
        best = max(best, ver)
        ack_best.append(best)

    stale = read_fail = 0
    read_lat = []
    end = WRITES * WRITE_EVERY_MS
    for _ in range(READS):
        t = rng.uniform(100, end)
        k = bisect.bisect_right(ack_times, t)
        must_see = ack_best[k - 1] if k else 0
        responses = []
        for i in range(n):
            if rng.random() < READ_FAIL_PROB:
                continue
            arrive = t + rng.expovariate(1 / MEAN_DELAY_MS)     # request reaches replica
            times, pm = prefix_max[i]
            j = bisect.bisect_right(times, arrive)
            seen = pm[j - 1] if j else 0
            back = arrive + rng.expovariate(1 / MEAN_DELAY_MS)
            responses.append((back, seen))
        responses.sort()
        if len(responses) < r or responses[r - 1][0] - t > TIMEOUT_MS:
            read_fail += 1
            continue
        read_lat.append(responses[r - 1][0] - t)
        if max(s for _, s in responses[:r]) < must_see:
            stale += 1
    ok_reads = READS - read_fail
    read_lat.sort()
    write_lat.sort()
    p99 = lambda xs: xs[int(0.99 * (len(xs) - 1))] if xs else float("nan")
    return (stale / ok_reads if ok_reads else 0, read_fail / READS, write_fail / WRITES,
            p99(read_lat), p99(write_lat))


if __name__ == "__main__":
    print(f"drop prob {DROP_PROB:.0%}, read-fail prob {READ_FAIL_PROB:.0%}, mean delay {MEAN_DELAY_MS} ms each way\n")
    print(f"{'N':>2} {'R':>2} {'W':>2} {'R+W>N':>6} {'stale reads':>12} {'read fail':>10} "
          f"{'write fail':>11} {'read p99':>9} {'write p99':>10}")
    for n, r, w in [(3, 1, 1), (3, 1, 2), (3, 2, 1), (3, 2, 2), (3, 1, 3), (3, 3, 1),
                    (5, 1, 1), (5, 2, 2), (5, 3, 3), (5, 2, 4)]:
        stale, rf, wf, rp, wp = run(n, r, w)
        print(f"{n:>2} {r:>2} {w:>2} {str(r + w > n):>6} {stale:>12.2%} {rf:>10.2%} "
              f"{wf:>11.2%} {rp:>7.1f}ms {wp:>8.1f}ms")
```

## Expected results

The simulation is seeded, so the output should match exactly:

```text
drop prob 5%, read-fail prob 5%, mean delay 5.0 ms each way

 N  R  W  R+W>N  stale reads  read fail  write fail  read p99  write p99
 3  1  1  False       11.16%      0.02%       0.02%    15.9ms     15.8ms
 3  1  2  False        3.28%      0.02%       0.88%    15.9ms     26.5ms
 3  2  1  False        1.07%      0.78%       0.02%    26.6ms     15.8ms
 3  2  2   True        0.00%      0.78%       0.88%    26.6ms     26.5ms
 3  1  3   True        0.00%      0.02%      13.98%    15.9ms     38.6ms
 3  3  1   True        0.00%     14.32%       0.02%    39.1ms     15.8ms
 5  1  1  False       16.91%      0.00%       0.00%    10.6ms     10.8ms
 5  2  2  False        0.86%      0.00%       0.00%    15.4ms     15.6ms
 5  3  3   True        0.00%      0.11%       0.16%    22.0ms     21.5ms
 5  2  4   True        0.00%      0.00%       2.28%    15.4ms     31.9ms
```

What to notice:

- **Every `R + W > N` row has 0.00% stale reads.** The overlap guarantee holds even with drops, delays and failed replicas. It is a counting argument, not a probability.
- **`R + W ≤ N` rows are stale often**: about 11% for `(3, 1, 1)` and about 17% for `(5, 1, 1)`. More replicas with `R = W = 1` make it worse, because the one replica you read is less likely to be the one that applied the write.
- **`(5, 2, 2)` is stale less than 1% of the time, yet it gives no guarantee.** "Usually fresh" and "never stale" are different contracts.
- **The price of a big quorum.** With `W = N = 3`, a write fails if any one replica misses it: about 14% of writes fail. With `R = N = 3`, reads fail about 14% of the time. The p99 latency of a quorum is set by the R-th or W-th fastest replica, so larger quorums wait for slower replicas.
- **`(3, 2, 2)` and `(5, 3, 3)` are the usual balanced choices.** They give no stale reads and less than 1% failures, and each tolerates one (N = 3) or two (N = 5) slow or dead replicas.

## Break it

1. **Sloppy quorum.** Let a write count acks from a "fallback" replica outside the key's N (simulate it by adding an extra replica that receives writes but is never read). `R + W > N` no longer implies overlap, and stale reads appear even with `(3, 2, 2)`.
2. **Clock-based versions.** Replace the version counter with a timestamp from a writer clock that can be 20 ms behind. Have two writers interleave. "Highest version wins" now drops newer writes from the slow-clock writer. That is last-writer-wins data loss.
3. **Read your own write.** Have the reader issue its read 1 ms after sending a write, *before* that write is acknowledged. The script does not count this as stale, because the write was not acknowledged yet. A user would still see their change disappear. Session guarantees need more than quorums.
4. **Failed writes are visible.** With `(3, 1, 3)`, a write that "failed" was still applied on two replicas. A later read may return it. Find this in the code and explain why the client must treat a failed write as "unknown", not "did not happen".

## Reflection

- Explain the overlap argument for `R + W > N` in one sentence.
- Is `R + W > N` enough for linearizability? What can still go wrong with concurrent writers or with failed writes?
- You run N = 3 in one region. Which R/W would you pick for a shopping cart (always writable), and which for a user's password hash?
- How does a leader-based system (a single leader plus followers) avoid the problems in Break it steps 1 and 2?

## Solution notes

- Overlap: a write is on at least W replicas and a read asks R replicas. If `R + W > N`, the two sets must share at least one replica, and that replica has the acknowledged version (or a newer one).
- Quorums alone are not linearizable. A read concurrent with a write can see the new value while a later read sees the old one, if the write is still spreading. Failed writes can become visible later. Concurrent writes need a conflict rule (last-writer-wins by timestamp loses data; version vectors or CRDTs keep it). Stores add read repair, writing back before returning, or a consensus protocol to close these gaps ([Consensus and coordination](../lessons/17-consensus-and-coordination.md)).
- A shopping cart favours availability: `W = 1` (or a sloppy quorum with hinted handoff) and merging of concurrent versions. A password hash needs a single source of truth: a leader-based or consensus-backed store, or `R = W = 2` of 3 at least, and read-your-writes for the user who just changed it.
- A single leader orders all writes for a key, so there are no concurrent writers and no clock-based conflicts. Followers that lag can still serve stale reads, unless reads go to the leader or wait for a known log position.
