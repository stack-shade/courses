---
title: "Consistency Models"
slug: 16-consistency-models
order: 16
stage: C
module: distributed-systems
summary: "Name the consistency guarantee a feature needs, state CAP and PACELC precisely, and calculate what quorum settings do and do not promise."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [12-replication-and-partitioning, 15-partial-failure-timeouts-and-retries]
objectives:
  - "Explain linearizability, sequential, causal, session and eventual consistency with one concrete anomaly each"
  - "State CAP and PACELC precisely and apply them to a real design choice"
  - "Calculate availability and overlap for quorum settings N, R and W"
  - "Diagnose replication-lag anomalies from user reports"
  - "Compare last-writer-wins, vector clocks and CRDTs for conflict resolution"
tags: [consistency, linearizability, cap, pacelc, quorum, crdt, vector-clocks]
related:
  - ../labs/09-quorum-simulation.md
  - ../case-studies/06-chat-and-presence.md
  - ../case-studies/13-ticket-booking.md
  - ../case-studies/07-file-storage-and-sync.md
slides: ../slides/16-consistency-models.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A user edits their display name from "Sam" to "Samira" and the profile page reloads showing "Sam". They refresh and see "Samira". They refresh again and see "Sam". Support tickets arrive saying the app is "broken". Nothing is broken in the usual sense: the write succeeded on the leader, and the reload happened to hit replicas at different points of replication lag.

Now the same company runs a concert ticket sale. Two users buy the last seat in row A within 20 ms of each other, on different replicas. Both get a confirmation. One of them arrives at the venue to find someone in their seat.

These two bugs need different fixes. The profile bug needs a cheap session guarantee called read-your-writes. The ticket bug needs something much stronger: a single agreed order on the "last seat" decision. Consistency models are the vocabulary for saying exactly which guarantee each feature needs, so you pay for strong consistency only where it matters.

## Mental model

Picture a shared whiteboard copied onto several notebooks carried by different people. Writing on the whiteboard is easy; keeping every notebook in step is not. A **consistency model** is a contract that tells a reader what they might see when they open any notebook: the latest note on the whiteboard, some older note, notes in a strange order, or notes that later disappear.

Precisely: a consistency model is a set of allowed histories. A history is the sequence of operations (each with a start time, an end time and a result) that clients observed. A system "provides" a model if every history it can produce is in that set. Stronger models allow fewer histories, so they are easier to program against and more expensive to implement.

## How it works

### The hierarchy

```mermaid
flowchart TB
  L["Linearizable: real-time single copy"] --> S["Sequential: one total order, per-client order kept"]
  S --> C["Causal: cause before effect, everywhere"]
  C --> RYW["Read-your-writes"]
  C --> MR["Monotonic reads"]
  C --> MW["Monotonic writes and writes-follow-reads"]
  RYW --> E["Eventual: replicas converge when writes stop"]
  MR --> E
  MW --> E
```

Notice that each arrow points to a weaker model: every linearizable history is also sequential and causal, but not the other way around.

**Linearizability** (Herlihy and Wing, 1990). Every operation appears to take effect atomically at some instant between its start and its end, and that order respects real time. If write `x=2` finishes before a read starts, the read must return 2 (or a later value). The system behaves as if there were one copy of the data. Needed for locks, leader election, unique usernames, and "last seat" decisions.

**Sequential consistency** (Lamport, 1979). All operations appear in a single total order that respects each client's own program order, but that order need not match real time. Client A may write, finish, and phone client B, and B may still read the old value, as long as everyone sees the writes in the same order.

**Causal consistency.** If operation X could have influenced Y (same client did X then Y, or Y read the result of X), then every replica shows X before Y. Concurrent operations may appear in different orders on different replicas. This is the strongest model that can stay available during a network partition, which makes it popular for collaborative and social apps: nobody sees a reply before the message it answers.

**Session guarantees** (Terry et al., Bayou, 1994) are narrow promises to one client:

- **Read-your-writes:** after you write, your own reads see that write or a later one.
- **Monotonic reads:** once you have seen a value, you never see an older one. This fixes the "Samira, Sam, Samira" flicker.
- **Monotonic writes** and **writes-follow-reads:** your writes apply in order, and a write you make after reading X is ordered after X.

**Eventual consistency.** If writes stop, all replicas eventually return the same value. It promises nothing about what you read in the meantime, and nothing about how long "eventually" is. On its own it is a liveness property, not a safety property.

### CAP, stated precisely

CAP is often quoted as "pick two of three", which is misleading. Gilbert and Lynch's 2002 proof states: in an asynchronous network where messages can be lost (a **partition**), no system can guarantee both **linearizability** (C) and **availability** (A), where availability means every request received by a non-failing node must eventually get a non-error response.

So CAP is only about the moment of a partition, and only about linearizability versus total availability. During a partition you choose: refuse or delay some requests (CP), or answer from local state and risk stale or conflicting data (AP). A system can be neither. Most real systems sit somewhere in between, for example "available on the majority side, unavailable on the minority side".

### PACELC

Abadi's PACELC adds the normal case: **if Partition, choose Availability or Consistency; Else, choose Latency or Consistency.** Even with a healthy network, a linearizable write must wait for coordination with other replicas, which costs at least one round trip. Dynamo-style stores are PA/EL (stay available, favour low latency). Spanner-style databases are PC/EC (pay latency for consistency in both cases).

### Quorums: N, R and W

In leaderless replication (the Dynamo paper's design, used by Cassandra and Riak), each key is stored on `N` replicas. A write is acknowledged once `W` replicas confirm. A read queries replicas and waits for `R` responses, returning the newest version among them.

If `R + W > N`, every read set overlaps every write set in at least one replica, so a read should see the latest acknowledged write.

```mermaid
flowchart LR
  subgraph N3["N = 3 replicas"]
    A[(A: v2)]
    B[(B: v2)]
    C[(C: v1)]
  end
  W["Write v2, W = 2"] --> A
  W --> B
  R["Read, R = 2"] --> B
  R --> C
```

Notice that the read touches C (stale) and B (fresh), and the overlap on B is what lets it return v2.

The limits of quorum overlap matter more than the formula:

- **Sloppy quorums and hinted handoff:** if the home replicas are down, some stores accept writes on other nodes. Then `R + W > N` no longer guarantees overlap with the home set.
- **Concurrent writes** produce siblings or rely on timestamps to pick a winner, which can silently drop a write.
- **A failed write is not rolled back.** If only 1 of the required 2 replicas accepted a write, the client sees failure, yet that value may later be read and spread.
- **Read during a write:** one reader may see the new value and a later reader the old one. Plain quorums are not linearizable; you need synchronous read repair before returning, and even then edge cases remain.

### Replication lag anomalies

With single-leader replication and asynchronous followers, typical lag is milliseconds but can reach seconds or minutes under load. The common symptoms and fixes:

| Symptom | Missing guarantee | Typical fix |
|---|---|---|
| "My edit vanished after save" | Read-your-writes | Read own profile from leader for 60 s after a write, or track the write's log position and wait for a replica that has it |
| "Values flicker between old and new" | Monotonic reads | Pin each user's reads to one replica (hash user ID) |
| "I saw a reply before the question" | Causal (consistent prefix) | Keep causally related writes in one partition, or carry version vectors |

### Conflict resolution

When two replicas accept different writes to the same key concurrently, someone must decide the result.

**Last-writer-wins (LWW).** Attach a timestamp and keep the highest. Simple, but clock skew decides the winner, and the losing write is discarded without any error. Acceptable for caches and presence ("last seen"), dangerous for carts and balances.

**Version vectors (vector clocks).** Each replica keeps a counter; a value carries a vector like `{A:2, B:1}`. If one vector is greater than or equal to the other in every entry, it supersedes it. If neither dominates (for example `{A:2, B:1}` versus `{A:1, B:2}`), the writes are **concurrent**, and the store keeps both as siblings for the application to merge. The Dynamo paper used this for shopping carts, merging siblings by union.

**CRDTs (conflict-free replicated data types).** Data types whose merge operation is commutative, associative and idempotent, so replicas that receive the same updates in any order converge to the same state without coordination. Examples: a grow-only counter that keeps one count per replica and sums them; an observed-remove set; sequence CRDTs used in collaborative text editors. CRDTs are the principled version of "merge siblings", but each type fixes its own semantics (for example, add-wins when an add and a remove race).

## Worked example

A key-value store uses `N = 3`. Each replica is independently available 99% of the time (`p = 0.99`). Network round trip within the region is 1 ms; replica response times vary.

**Availability of a quorum of 2.** Probability at least 2 of 3 are up:
`P = p^3 + 3 × p^2 × (1 − p) = 0.970299 + 3 × 0.9801 × 0.01 = 0.970299 + 0.029403 = 0.999702`, about 99.97%.

**Availability with W = 3.** All three must be up: `0.99^3 = 0.970299`, about 97.03%. Requiring every replica makes writes roughly 100 times more likely to fail (2.97% versus 0.03%).

**Availability with R = 1.** At least one up: `1 − 0.01^3 = 0.999999`.

**Comparing configurations:**

| Config | R + W > N? | Write availability | Read availability | Read latency waits for |
|---|---|---|---|---|
| R=2, W=2 | Yes (4 > 3) | 99.97% | 99.97% | 2nd fastest replica |
| R=1, W=3 | Yes (4 > 3) | 97.03% | 99.9999% | fastest replica |
| R=3, W=1 | Yes (4 > 3) | 99.9999% | 97.03% | slowest replica |
| R=1, W=1 | No (2 is not > 3) | 99.9999% | 99.9999% | fastest replica |

**Latency.** Suppose replica latencies for one read are 2 ms, 5 ms and 40 ms (one replica is in a GC pause). With R=1 the read returns in 2 ms, with R=2 in 5 ms, with R=3 in 40 ms. Quorum size directly selects which order statistic of replica latency you pay.

**Lag math for read-your-writes.** Replication lag to followers is p50 = 50 ms and p99 = 800 ms. A user reloads their profile about 300 ms after saving. Any follower still behind at 300 ms serves the old name, and in this distribution that is a few percent of reloads, enough to generate steady support tickets. Fix: for 2 s after a user's write (comfortably above lag p99), route that user's own profile reads to the leader. If a typical user saves once per 50 profile views and the next few views fall inside the 2 s window, the leader absorbs only a few percent of profile reads, while every other read stays on followers.

## Trade-offs and failure modes

| Model | Available during partition? | Normal-case cost | Good fit |
|---|---|---|---|
| Linearizable | No (minority side must refuse) | Coordination round trip per write, often per read | Locks, uniqueness, inventory decrement, leader election |
| Sequential | No | Similar to linearizable | Rarely chosen on its own in services |
| Causal | Yes | Metadata (dependencies, version vectors) | Comments, chat, collaborative editing |
| Session guarantees | Yes (with sticky routing) | Routing or position tracking | Profiles, settings, "my orders" pages |
| Eventual | Yes | Lowest | Counters, view counts, caches, presence |

Failure modes: LWW silently drops a write when clocks skew by more than the gap between writes; sticky routing for monotonic reads breaks when the pinned replica fails over; "strongly consistent" marketing often means linearizable within one partition only, not across keys.

## Common mistakes

- Saying "we chose AP" for a system that is unavailable during any partition anyway because of a single database leader.
- Treating `R + W > N` as linearizable. It is not, especially with sloppy quorums.
- Using wall-clock LWW for data where losing a write is unacceptable.
- Applying one consistency level to the whole product instead of per feature.
- Assuming eventual consistency means "consistent within a second". It promises no bound.
- Forgetting that caches are replicas too: a cache in front of a linearizable database is not linearizable.

## Try it

Do [Lab 09: Quorum simulation](../labs/09-quorum-simulation.md). It runs a small Python model of `N` replicas with random delays and failures, so you can try `R=1, W=1` and `R=2, W=2` and count how often a read returns a stale value.

Thought experiment: list five features of a chat app (message send, read receipts, typing indicators, unread count, group membership) and assign the weakest consistency model each can tolerate. Compare your answer with the [chat and presence case study](../case-studies/06-chat-and-presence.md).

## Knowledge check

1. Client A's write of `x=5` returns success at 10:00:00.100. Client B starts a read at 10:00:00.200 and gets `x=4`. Which models does this violate?

<details><summary>Answer</summary>

It violates linearizability, because the read started after the write completed in real time and still saw an older value. It can still be sequentially consistent (if all clients agree on an order where B's read comes before the write) and is allowed under eventual consistency.

</details>

2. State CAP precisely in one sentence.

<details><summary>Answer</summary>

When a network partition occurs, a system cannot guarantee both linearizability and availability (every request to a non-failing node gets a non-error response); it must give up one of them for the duration of the partition.

</details>

3. With `N = 5`, give two `(R, W)` pairs that guarantee overlap and say which favours writes.

<details><summary>Answer</summary>

For example `R=3, W=3` (balanced) and `R=4, W=2` (favours write availability and latency, since writes need only 2 acknowledgements but reads need 4). `R=2, W=4` favours reads. Any pair with `R + W > 5` overlaps.

</details>

4. Two version vectors are `{A:3, B:1}` and `{A:2, B:2}`. Which wins?

<details><summary>Answer</summary>

Neither. A is higher in the first, B is higher in the second, so the writes are concurrent. The store should keep both as siblings for the application or a CRDT merge to resolve.

</details>

5. Users report that their unread count sometimes goes up and then down by one on refresh. Which guarantee is missing and how would you add it cheaply?

<details><summary>Answer</summary>

Monotonic reads. Route each user's reads to the same replica (for example hash the user ID to a replica) or track the highest version the client has seen and refuse older replicas.

</details>

6. What does PACELC add to CAP?

<details><summary>Answer</summary>

It covers the no-partition case: even without a partition, a system trades latency against consistency, because stronger consistency requires coordination round trips on each operation.

</details>

## Summary

- Consistency models define which histories a reader may observe; stronger means fewer surprises and more coordination.
- Linearizability is the "single copy, real time" model; causal is the strongest that stays available under partitions.
- CAP is narrow: during a partition, choose linearizability or availability. PACELC adds latency versus consistency in normal operation.
- `R + W > N` gives overlap, not linearizability, and sloppy quorums break even overlap.
- Most lag bugs are fixed with session guarantees, not global strong consistency.
- Resolve conflicts deliberately: LWW loses data, version vectors expose concurrency, CRDTs merge by design.

## Further reading

- [Jepsen: Consistency models](https://jepsen.io/consistency) — a clickable map of models with precise definitions and links to papers.
- [DeCandia et al., Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — origin of N/R/W tuning, sloppy quorums, hinted handoff and vector-clock carts.
- [Gilbert and Lynch, Brewer's Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services (2002)](https://users.ece.cmu.edu/~adrian/731-sp04/readings/GL-cap.pdf) — the formal CAP statement and proof.
- [Abadi, Consistency Tradeoffs in Modern Distributed Database System Design (IEEE Computer, 2012)](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf) — the PACELC paper.
- [Herlihy and Wing, Linearizability: A Correctness Condition for Concurrent Objects (1990)](https://cs.brown.edu/~mph/HerlihyW90/p463-herlihy.pdf) — the original definition.
- [Terry et al., Session Guarantees for Weakly Consistent Replicated Data (1994)](https://www.cs.utexas.edu/users/dahlin/Classes/GradOS/papers/SessionGuaranteesPDIS.pdf) — read-your-writes and monotonic reads defined.
- [Shapiro et al., Conflict-free Replicated Data Types (2011)](https://inria.hal.science/hal-00932836/document) — the formal introduction to CRDTs.
- [Designing Data-Intensive Applications, chapters 5 and 9 (Kleppmann)](https://dataintensive.net/) — replication lag, quorums and linearizability explained with care.

## Next

Continue with [Consensus and coordination](../lessons/17-consensus-and-coordination.md), which shows how systems actually achieve linearizable decisions. Practise quorum math in [Lab 09: Quorum simulation](../labs/09-quorum-simulation.md), and see the "last seat" problem solved in the [ticket booking case study](../case-studies/13-ticket-booking.md).
