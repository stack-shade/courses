---
title: "Quorums and replication lag"
slug: "06-quorum-replication"
number: 6
afterLesson: "09-replication"
summary: "Measure how often a read returns stale data for different N, R and W, and what failures, sloppy quorums and read repair do to that number."
estimatedMinutes: 40
status: "review"
---

## Goal

In a leaderless store, every key lives on N replicas. A write waits for W of them to confirm. A read asks R of them and keeps the newest answer. The rule people quote is "if R + W > N, reads see the latest write". In this lab you measure that rule instead of trusting it. You will:

- measure the stale-read rate and the latency cost of each (R, W) pair for N = 3 and N = 5;
- see that stale reads stop exactly when R + W > N, and what each extra replica in a quorum costs in latency;
- see why a down replica makes some quorums unavailable;
- see how a sloppy quorum keeps writes available but breaks the overlap guarantee;
- see what read repair does, and why it cannot help when R = 1.

This lab goes with [Replication](../../lessons/09-replication/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/system-design/labs/06-quorum-replication
python3 quorum_sim.py --help
```

The model in `quorum_sim.py` (all numbers are illustrative):

- A client writes a new version of one key. Each of the N replicas applies it after 1 ms plus a random lag with a mean of 10 ms (`--lag-ms`).
- The write is acknowledged when W replicas have applied it.
- About 5 ms later on average (`--read-after-ms`), a client reads from R randomly chosen replicas and keeps the newest version. A read is **stale** if none of the R replicas had the new version yet. The client then reads twice more, a few ms apart.
- Each run is 20,000 trials. Same flags and `--seed` give the same output.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Replica A
    participant B as Replica B
    participant D as Replica C
    C->>A: write v2
    C->>B: write v2
    C->>D: write v2
    A-->>C: ack
    B-->>C: ack (W=2 reached)
    C->>B: read (R=2)
    C->>D: read
    D-->>C: v1 (still lagging)
    B-->>C: v2 (newest wins)
```

With W = 2 and R = 2 on 3 replicas, any read set shares at least one replica with any write set. Here replica B is in both, so the read returns v2 even though replica C still holds v1.

## Steps

1. **Sweep R and W for N = 3.**

   ```bash
   python3 quorum_sim.py
   ```

   ```text
   N=3  lag mean=10 ms  read gap mean=5 ms  failed replicas=0  sloppy=False  read repair=False  trials=20000

    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
   ----------------------------------------------------------------------------------------------
    1  1     no      3.3ms     16.2ms     5.1ms          44.92%           34.62%             0.0%
    1  2     no      7.9ms     29.2ms     5.1ms          22.50%           17.08%             0.0%
    1  3    yes     16.8ms     56.9ms     5.1ms           0.00%            0.00%             0.0%
    2  1     no      3.3ms     16.3ms     5.8ms          16.71%           10.51%             0.0%
    2  2    yes      8.0ms     29.3ms     5.8ms           0.00%            0.00%             0.0%
    2  3    yes     16.8ms     58.6ms     5.8ms           0.00%            0.00%             0.0%
    3  1    yes      3.3ms     16.1ms     6.2ms           0.00%            0.00%             0.0%
    3  2    yes      7.9ms     29.8ms     6.2ms           0.00%            0.00%             0.0%
    3  3    yes     16.7ms     58.3ms     6.3ms           0.00%            0.00%             0.0%
   ```

   Every row with R + W > N has zero stale reads. Every row without it has some: 45% of first reads at R = 1, W = 1. Notice where the cost lands. Raising W makes writes slower, because the write waits for the W-th fastest replica (p99 goes from 16 ms to 57 ms). Raising R makes reads slightly slower, because the read waits for the R-th fastest reply. R = 2, W = 2 is the balanced choice. R = 1, W = 3 suits read-heavy keys but every write waits for the slowest replica.

2. **Try N = 5.**

   ```bash
   python3 quorum_sim.py --n 5
   ```

   ```text
    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
    1  1     no      2.4ms     10.1ms     5.1ms          53.45%           41.14%             0.0%
    1  3     no      7.9ms     23.6ms     5.1ms          27.06%           20.38%             0.0%
    3  1     no      2.4ms     10.2ms     6.2ms          16.63%            8.86%             0.0%
    3  3    yes      8.0ms     23.3ms     6.2ms           0.00%            0.00%             0.0%
    5  1    yes      2.4ms     10.1ms     6.7ms           0.00%            0.00%             0.0%
   ```

   R = 3, W = 3 on 5 replicas is consistent and tolerates 2 failed replicas for both reads and writes. With N = 3, R = W = 2 tolerates only 1.

3. **Make replication slower.**

   ```bash
   python3 quorum_sim.py --lag-ms 50
   ```

   ```text
    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
    1  1     no     12.4ms     76.8ms     5.1ms          61.23%           57.44%             0.0%
    2  1     no     12.6ms     77.6ms     5.8ms          27.99%           24.86%             0.0%
    2  2    yes     35.9ms    142.3ms     5.8ms           0.00%            0.00%             0.0%
   ```

   Lag does not change whether R + W > N is consistent. It changes how stale the non-overlapping configurations are (45% to 61% at R = W = 1), and how long quorum writes take. Staleness in an eventually consistent setup depends on the lag; correctness of a strict quorum does not.

## Break it

1. **Take one replica down during writes.**

   ```bash
   python3 quorum_sim.py --fail-replica 1
   ```

   ```text
    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
    1  1     no      4.4ms     24.1ms     5.1ms          55.52%           50.52%             0.0%
    1  3    yes          -          -         -               -                -           100.0%
    2  1     no      4.5ms     23.9ms     5.8ms          21.86%           16.96%             0.0%
    2  2    yes     13.2ms     53.2ms     5.8ms           0.00%            0.00%             0.0%
    3  3    yes          -          -         -               -                -           100.0%
   ```

   Any configuration with W = 3 rejects every write: there are only 2 replicas left. R = 2, W = 2 keeps working and stays consistent. The replica that missed the write stays stale until anti-entropy repairs it, so stale rates rise for the weak configurations (45% to 56% at R = W = 1).

2. **Accept writes anyway with a sloppy quorum.**

   ```bash
   python3 quorum_sim.py --fail-replica 1 --sloppy
   ```

   ```text
    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
    1  3    yes     16.9ms     58.6ms     5.1ms          33.68%           33.38%             0.0%
    2  2    yes     13.2ms     53.2ms     5.8ms           0.00%            0.00%             0.0%
    2  3    yes     16.9ms     58.7ms     5.8ms           0.00%            0.00%             0.0%
   ```

   W = 3 writes now succeed, because a stand-in node outside the key's home replicas accepts the missing copy (hinted handoff). But the reader only asks home replicas. R = 1, W = 3 claims R + W > N and still returns stale data 34% of the time. A sloppy quorum counts acknowledgements, not overlap. Push it further with `--fail-replica 2 --sloppy` and R = 2, W = 2 becomes about 33% stale.

3. **Turn on read repair.**

   ```bash
   python3 quorum_sim.py --r 2 --w 1 --reads 5
   python3 quorum_sim.py --r 2 --w 1 --reads 5 --read-repair
   ```

   ```text
    R  W  R+W>N  write p50  write p99  read p99  stale 1st read  stale all reads  writes rejected
    2  1     no      3.3ms     16.2ms     5.8ms          16.67%            7.14%             0.0%

   with --read-repair:
    2  1     no      3.3ms     16.2ms     5.8ms          16.67%            4.04%             0.0%
   ```

   Read repair does nothing for the first read. It cuts later stale reads from 7.1% to 4.0%, because every read that saw both versions pushes the new one to the stale replica it contacted. Run `python3 quorum_sim.py --read-repair` and compare the R = 1 rows: they do not change. A read that contacts one replica cannot see that it is behind.

## Questions

1. Why is R + W > N enough to guarantee that a read overlaps the latest acknowledged write, and what is the smallest overlap?
2. You run N = 3 and need writes to keep working with one replica down. Which (R, W) pairs qualify, and which of them are also consistent?
3. Why does a sloppy quorum with R + W > N still return stale data?
4. Why can read repair not help an R = 1 configuration?
5. Name two things the simulation leaves out that can produce stale or conflicting reads in a real leaderless store even with R + W > N.

## Solution notes

1. A write set has W replicas and a read set has R replicas, both drawn from the same N. If R + W > N they cannot be disjoint, by the pigeonhole principle. The smallest overlap is R + W − N replicas. With N = 3, R = W = 2 the overlap is at least 1 replica, which is enough because the reader keeps the newest version it sees.
2. With one replica down only 2 can acknowledge, so W must be 1 or 2. Pairs: (1,1), (1,2), (2,1), (2,2), (3,1), (3,2). Consistent ones need R + W > 3: (2,2), (3,1) and (3,2). But reads also need R live replicas, so (3,1) and (3,2) fail reads while the replica is down. Only R = 2, W = 2 keeps both reads and writes working and consistent. That is why it is the common default for N = 3.
3. The overlap argument assumes the W acknowledgements come from the key's home replicas. A sloppy quorum lets stand-in nodes acknowledge. Readers do not ask the stand-ins, so the read set can miss every replica that holds the new version. The write becomes visible only after hinted handoff copies it home. The Dynamo paper describes this trade: higher write availability, weaker read guarantees.
4. Read repair works by comparing versions from several replicas. With one reply there is nothing to compare, so the reader cannot know the replica is stale. Anti-entropy (background Merkle-tree comparison) is what repairs keys that are never read with R > 1.
5. Examples: concurrent writes to the same key from two clients, which need version vectors or last-write-wins to resolve and can lose data under last-write-wins; clock skew when versions are timestamps; a write that reached fewer than W replicas and was reported as failed but still sits on one replica, which later reads may return; and a replica that is restored from an old backup or loses recent writes on restart.

Further reading:

- [Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): the original description of N, R, W quorums, sloppy quorums, hinted handoff and read repair.
