---
title: "Consensus and Coordination"
slug: 17-consensus-and-coordination
order: 17
stage: C
module: distributed-systems
summary: "Explain how Raft elects a leader and commits a replicated log, size quorums, and use leases, fencing tokens and logical clocks to coordinate safely."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [16-consistency-models]
objectives:
  - "Explain why consensus is needed and what the FLP result says about it"
  - "Explain Raft terms, leader election, log replication, the commit index and its safety rules"
  - "Calculate quorum sizes and fault tolerance for clusters of 3, 5 and 7 nodes"
  - "Design a lock or leader lease that stays safe under pauses using fencing tokens"
  - "Compare physical, Lamport and hybrid logical clocks"
tags: [consensus, raft, leader-election, leases, fencing, clocks, split-brain]
related:
  - ../labs/09-quorum-simulation.md
  - ../case-studies/15-distributed-job-scheduler.md
  - ../case-studies/13-ticket-booking.md
slides: ../slides/17-consensus-and-coordination.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A job scheduler runs nightly billing. Exactly one scheduler instance must be "active", otherwise customers are billed twice. The team runs two instances and lets each check a shared database row: "if `active_until` is in the past, take over". One night the active instance stalls for 40 seconds in a garbage-collection pause. The standby sees the expired row, takes over and starts billing. Then the original instance wakes up, still believing it is active, and finishes its half of the batch. Thousands of customers are charged twice.

This is **split-brain**: two nodes both believe they are the leader. Preventing it requires the nodes to agree on who leads, and requires the rest of the system to reject a leader that has been replaced. That agreement problem is called consensus, and the "reject the stale leader" trick is called fencing. Both are core tools of any distributed system that needs a single decision maker.

## Mental model

Think of a committee of five that keeps a numbered minute book. A chair proposes each new entry and it becomes official only when a majority has written it into their own copies. If the chair disappears, anyone can call an election for a new term; a member votes at most once per term and only for a candidate whose minute book is at least as complete as their own. Because any two majorities of five share at least one member, no two chairs can both get a majority in the same term, and no official entry can be lost.

Precisely: **consensus** is the problem of getting a set of processes to agree on a single value (or a sequence of values) such that: all non-faulty processes decide the same value (**agreement**), the decided value was proposed by some process (**validity**), and every non-faulty process eventually decides (**termination**). Running consensus repeatedly over a log gives a **replicated state machine**: every replica applies the same commands in the same order, so they reach the same state.

## How it works

### Why consensus, and the FLP intuition

Many problems reduce to consensus: choosing a leader, committing a transaction across shards, holding a lock, assigning a unique ID, changing cluster membership. Each needs one answer that everyone accepts even when some nodes fail.

Fischer, Lynch and Paterson proved in 1985 (the **FLP result**) that in a fully asynchronous system, where message delays have no upper bound, no deterministic algorithm can guarantee consensus terminates if even one process may crash. Intuitively, you can never distinguish a crashed node from a very slow one, so there is always some schedule of delays that keeps the algorithm undecided. Practical protocols such as Paxos and Raft get around this by never compromising **safety** (agreement) and relying on timeouts for **liveness**: they make progress whenever the network behaves reasonably for long enough, which it usually does.

### Raft in four parts

Raft (Ongaro and Ousterhout, 2014) was designed to be easier to understand than Paxos while giving the same guarantees. Each server is a **follower**, **candidate** or **leader**.

**Terms.** Time is divided into numbered terms. Each term begins with an election and has at most one leader. Every message carries the sender's term; a server that sees a higher term updates its own and steps down to follower. A message with a lower term is rejected. Terms act as a logical clock that exposes stale leaders.

**Leader election.** Followers expect periodic heartbeats from the leader. If a follower hears nothing for its **election timeout** (randomised, for example 150-300 ms), it increments its term, becomes a candidate, votes for itself and sends `RequestVote` to all others. A server grants at most one vote per term, and only if the candidate's log is at least as up to date as its own (compare last log term, then last log index). A candidate with votes from a majority becomes leader. Randomised timeouts make split votes rare.

```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: election timeout, no heartbeat
    Candidate --> Candidate: split vote, new term
    Candidate --> Leader: votes from majority
    Candidate --> Follower: sees current leader or higher term
    Leader --> Follower: sees higher term
```

Notice that every path back to follower is triggered by discovering a higher term, which is how an old leader learns it has been replaced.

**Log replication.** Clients send commands to the leader. The leader appends each command to its log as an entry tagged with the current term and sends `AppendEntries` to followers, including the index and term of the entry just before the new ones. A follower rejects the append if its own log does not match at that point, and the leader backs up until it finds the match, then overwrites the follower's conflicting suffix. This enforces the **log matching property**: if two logs have an entry with the same index and term, they are identical up to that point.

**Commit index and safety.** An entry is **committed** once the leader has stored it on a majority of servers, and only entries from the leader's *current* term are committed by counting replicas (older entries become committed indirectly when a current-term entry after them commits). The leader tracks the highest committed index and tells followers in later messages; each server applies committed entries to its state machine in order. Because votes require an up-to-date log and commits require a majority, any future leader must hold every committed entry (**leader completeness**). That is the core safety argument.

```mermaid
sequenceDiagram
    participant Cl as Client
    participant L as Leader (term 7)
    participant F1 as Follower 1
    participant F2 as Follower 2
    Cl->>L: SET x=5
    L->>L: append index 42, term 7
    L->>F1: AppendEntries(42)
    L->>F2: AppendEntries(42)
    F1-->>L: ok
    Note over L: 2 of 3 stored, commitIndex = 42
    L-->>Cl: success
    L->>F2: heartbeat, commitIndex 42
```

Notice that the leader replies to the client as soon as a majority (itself plus one follower) has the entry, without waiting for the slowest follower.

### Quorum sizes

A cluster of `n` voters needs a majority `floor(n/2) + 1` and tolerates `f = floor((n − 1)/2)` failures.

| Voters | Majority | Failures tolerated |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

Even sizes add cost without adding tolerance. Larger clusters also make every write wait for more acknowledgements, so 3 or 5 voters is normal; read-scaling is done with non-voting replicas.

### Leases and fencing tokens

A **lease** is a lock with an expiry: "node A is leader until 12:00:10". It lets a holder act without asking the group each time. But a lease alone cannot prevent the opening story: the holder can pause past its expiry and keep acting. Clocks can drift too.

A **fencing token** fixes this. Each time the lock service grants the lease, it returns a number that strictly increases (in Raft-based stores, the log index or revision of the grant works well). The holder sends the token with every write to the protected resource, and the resource rejects any write whose token is lower than the highest it has seen.

```mermaid
sequenceDiagram
    participant A as Scheduler A
    participant LS as Lock service
    participant B as Scheduler B
    participant DB as Billing DB
    A->>LS: acquire
    LS-->>A: lease, token 33
    Note over A: 40 s GC pause, lease expires
    B->>LS: acquire
    LS-->>B: lease, token 34
    B->>DB: write batch (token 34)
    DB-->>B: ok, max token = 34
    A->>DB: write batch (token 33)
    DB-->>A: rejected, 33 < 34
```

Notice that safety now lives in the resource that rejects token 33, not in A's belief about its own lease.

### Clocks: physical, Lamport and hybrid

**Physical clocks** (wall time, synchronised with NTP) drift and can jump backwards. NTP over the internet typically keeps skew within tens of milliseconds, sometimes worse. Never use wall-clock comparison alone to order events on different machines.

**Lamport clocks** (1978): each process keeps a counter, increments it on every event, attaches it to messages, and on receive sets `counter = max(local, received) + 1`. If event a happened-before b, then `L(a) < L(b)`. The converse does not hold: a smaller number does not prove causality. Ties are broken by node ID to get a total order.

**Hybrid logical clocks** (HLC, Kulkarni et al., 2014) combine a physical timestamp with a logical counter. They stay close to wall time (useful for humans and time-range queries) while still respecting causality like Lamport clocks. CockroachDB and others use HLC for transaction timestamps. Google Spanner takes a different route, TrueTime, which exposes clock uncertainty as an interval and waits it out on commit.

### What coordination services do

Systems like etcd (Raft) and ZooKeeper (ZAB, a Paxos-family protocol) expose consensus as a small, strongly consistent key-value store with:

- **Leases or sessions** tied to client liveness, so keys disappear when a client dies.
- **Watches** that notify clients when a key changes.
- **Compare-and-swap** or transactions, which give locks and leader election.
- **Revisions** that increase monotonically and make natural fencing tokens.

Use them for small, critical metadata: who leads, shard assignments, configuration, membership. Do not use them as a general database; they keep the whole dataset in memory and every write goes through consensus.

## Worked example

A 5-node etcd cluster spans 3 availability zones in one region: 2 + 2 + 1. Inter-zone round trip is 1.5 ms. Each node writes to its local disk with `fsync` in 2 ms.

**Fault tolerance.** Majority = 3, so the cluster tolerates 2 failed nodes. Losing the zone with 2 nodes leaves 3: still available. Losing a zone with 2 plus one more node leaves 2: unavailable for writes.

**Write latency.** The leader fsyncs its own entry (2 ms) while sending to followers in parallel. Each follower needs about 0.75 ms one way + 2 ms fsync + 0.75 ms back = 3.5 ms. The leader needs 2 followers to reach majority, so commit takes about `max(2 ms, 2nd fastest follower 3.5 ms) ≈ 3.5 ms`, plus client round trip. A write rate of 5,000 per second is reachable only with batching, because each fsync covers many entries.

**Failover time.** Heartbeats every 100 ms; election timeout randomised 1,000-2,000 ms (etcd's default election timeout is 1,000 ms). After the leader crashes, the first follower times out after 1.0-2.0 s, the election takes one round trip (about 1.5 ms) plus fsync of the vote. Expect roughly 1-2 s of write unavailability.

**Why not 7 nodes?** Majority becomes 4 and commit waits for the 3rd fastest follower. Tolerance rises from 2 to 3 failures, but across only 3 zones a zone loss still removes up to 3 nodes, so the extra tolerance buys little for the added latency and cost.

**Fencing in the scheduler.** The scheduler stores its leadership key in etcd with a 10 s lease and uses the key's creation revision as the token. Revisions observed: A gets 1,042; after A's pause, B gets 1,107. The billing table stores `max_token` per batch and uses `UPDATE ... WHERE max_token <= :token`. A's late write with 1,042 affects 0 rows. No double billing.

## Trade-offs and failure modes

| Mechanism | Gives you | Costs and risks |
|---|---|---|
| Raft or Paxos group | Linearizable decisions despite `f` failures | Majority round trip per write; unavailable without a majority |
| Lease | Cheap leadership without per-operation votes | Unsafe under pauses or clock drift unless fenced |
| Fencing token | Safety even when a stale leader acts | Every protected resource must check tokens |
| Lamport clock | Causality-respecting order | Cannot detect concurrency; not human time |
| Hybrid logical clock | Near-wall-time with causality | Depends on bounded clock skew to stay close to real time |
| Coordination service | Off-the-shelf locks, leader election, config | Another critical dependency; small data only |

Failure modes: a network partition that isolates the leader with a minority makes it unable to commit, and a new leader rises on the majority side; the old leader may keep serving stale reads unless reads also go through the log or a read-index check. Disk slowness on a quorum member stalls all writes. Running two clusters "for safety" with no shared quorum recreates split-brain.

## Common mistakes

- Implementing leader election with a database row and wall-clock expiry, and no fencing.
- Running an even number of voters, or 2 nodes "for high availability".
- Assuming a lease holder can trust its local clock to know when the lease ends.
- Serving reads from a Raft leader without confirming it is still leader (stale reads after a partition).
- Storing large or high-churn data in etcd or ZooKeeper.
- Treating Lamport timestamp order as proof that one event caused another.

## Try it

Thought experiment with paper: draw 5 servers. Leader S1 in term 3 has log entries 1-5; S2 and S3 have 1-5; S4 and S5 have 1-3. S1 crashes. Which servers can win the next election, and which entries are guaranteed to survive? (S2 or S3 can win; S4 and S5 cannot get votes from S2 or S3 because their logs are less up to date. Entries 1-5 survive because they are on a majority.)

Then visit the interactive visualisation at [raft.github.io](https://raft.github.io/) and kill the leader repeatedly. Watch terms increase and logs repair. For quorum behaviour under failures, extend [Lab 09: Quorum simulation](../labs/09-quorum-simulation.md) by requiring a majority for writes.

## Knowledge check

1. What does FLP say, and how does Raft live with it?

<details><summary>Answer</summary>

In a fully asynchronous system with even one possible crash, no deterministic algorithm guarantees consensus always terminates. Raft never sacrifices safety and uses randomised timeouts for liveness, so it makes progress whenever the network is stable enough for long enough.

</details>

2. Why does a Raft server refuse to vote for a candidate whose log is behind its own?

<details><summary>Answer</summary>

To guarantee leader completeness: a committed entry is on a majority, and any winning candidate needs votes from a majority, so at least one voter has the entry and will refuse a candidate missing it. The new leader therefore holds every committed entry.

</details>

3. How many failures do 4 and 5 voters tolerate, and why is 4 a poor choice?

<details><summary>Answer</summary>

Four voters (majority 3) tolerate 1 failure; five voters (majority 3) tolerate 2. Four voters cost more than three and add write latency without any extra tolerance.

</details>

4. A lock holder pauses for 30 s and its 10 s lease expires. Another client takes the lock. What stops the first client's late write from corrupting data?

<details><summary>Answer</summary>

A fencing token: each grant has a strictly increasing number, writes carry it, and the storage rejects any write with a token lower than the highest it has seen. The lease alone cannot prevent the late write.

</details>

5. Event a has Lamport timestamp 12 and event b has 15. Did a happen before b?

<details><summary>Answer</summary>

Not necessarily. Lamport clocks guarantee that if a happened before b then L(a) < L(b), but not the reverse. a and b may be concurrent. Detecting concurrency needs vector clocks.

</details>

6. When does a Raft leader consider an entry committed?

<details><summary>Answer</summary>

When an entry from its current term is stored on a majority of servers. Earlier entries before it are then committed too. The leader advances its commit index and followers learn it from later AppendEntries messages.

</details>

## Summary

- Consensus gives agreement on one value or log despite failures; leaders, locks and membership all reduce to it.
- FLP means no guaranteed termination under pure asynchrony; practical protocols keep safety always and liveness usually.
- Raft uses terms, randomised elections, log matching, majority commits and an up-to-date-log voting rule.
- Use 3 or 5 voters; a majority of `n` tolerates `floor((n − 1)/2)` failures.
- Leases need fencing tokens checked by the resource; clocks are for hints, not safety.
- Lamport and hybrid logical clocks order events causally; etcd and ZooKeeper package all of this as a small strongly consistent store.

## Further reading

- [Ongaro and Ousterhout, In Search of an Understandable Consensus Algorithm (Raft, USENIX ATC 2014)](https://raft.github.io/raft.pdf) — the primary source; figure 2 is the whole protocol on one page.
- [Fischer, Lynch and Paterson, Impossibility of Distributed Consensus with One Faulty Process (1985)](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf) — the FLP result.
- [Lamport, Time, Clocks, and the Ordering of Events in a Distributed System (1978)](https://lamport.azurewebsites.net/pubs/time-clocks.pdf) — happened-before and logical clocks.
- [Kulkarni et al., Logical Physical Clocks (HLC, 2014)](https://cse.buffalo.edu/tech-reports/2014-04.pdf) — hybrid logical clocks.
- [Hunt et al., ZooKeeper: Wait-free Coordination for Internet-scale Systems (2010)](https://www.usenix.org/legacy/event/atc10/tech/full_papers/Hunt.pdf) — design of a coordination service.
- [Kleppmann, How to do distributed locking (2016)](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html) — why leases need fencing tokens.
- [AWS Builders' Library: Leader election in distributed systems](https://aws.amazon.com/builders-library/leader-election-in-distributed-systems/) — practical leader election with leases.
- [etcd documentation](https://etcd.io/docs/) — leases, revisions and tuning of a production Raft store.

## Next

Continue with [Distributed data patterns](../lessons/18-distributed-data-patterns.md). See leader election and fencing applied in the [distributed job scheduler case study](../case-studies/15-distributed-job-scheduler.md), and revisit quorum behaviour in [Lab 09: Quorum simulation](../labs/09-quorum-simulation.md).
