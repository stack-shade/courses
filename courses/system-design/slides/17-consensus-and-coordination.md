---
theme: default
title: "Consensus and Coordination"
info: "StackShade · System Design · Lesson 17"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/17-consensus-and-coordination.md
---

# Consensus and Coordination

Lesson 17 · Stage C · Distributed systems and resilience

<!-- Say: Today we learn how a group of machines agrees on one answer, and how to stop an old leader from doing damage after it has been replaced. -->

---

# Split-brain: billed twice

<v-clicks>

- Two scheduler instances, one database row with `active_until`
- Active instance pauses 40 s in GC
- Standby sees expired row and takes over
- Original wakes up, still thinks it leads
- Customers billed twice

</v-clicks>

<!-- Say: Two nodes both believed they were leader. We need agreement on who leads, and a way for the rest of the system to reject a stale leader. -->

---

# What consensus guarantees

- **Agreement:** all non-faulty nodes decide the same value
- **Validity:** the value was proposed by someone
- **Termination:** non-faulty nodes eventually decide

Repeat it over a log: a **replicated state machine**.

<!-- Say: Leader election, locks, shard assignment and membership changes all reduce to consensus. -->

---

# FLP in one line

In a fully asynchronous network, with one possible crash, no deterministic algorithm **guarantees** termination.

<v-click>

Raft and Paxos: **safety always**, liveness when the network is calm enough. Timeouts drive progress.

</v-click>

<!-- Say: You cannot tell a crashed node from a slow one. Practical protocols never compromise agreement; they only risk stalling. -->

---

# Raft roles and terms

```mermaid
stateDiagram-v2
  [*] --> Follower
  Follower --> Candidate: election timeout
  Candidate --> Leader: majority votes
  Candidate --> Follower: higher term seen
  Leader --> Follower: higher term seen
```

<!-- Say: Each term has at most one leader. A higher term in any message forces a step down. That is how a stale leader learns it is stale. -->

---

# Leader election

<v-clicks>

- No heartbeat for a randomised timeout (e.g. 150-300 ms)
- Increment term, vote for self, send `RequestVote`
- One vote per term per server
- Vote only if candidate's log is **at least as up to date**
- Majority wins

</v-clicks>

<!-- Say: Randomised timeouts make split votes rare. The up-to-date rule is what guarantees a new leader has every committed entry. -->

---

# Log replication and commit

```mermaid
sequenceDiagram
  participant L as Leader t7
  participant F1 as Follower 1
  participant F2 as Follower 2
  L->>F1: AppendEntries 42
  L->>F2: AppendEntries 42
  F1-->>L: ok
  Note over L: majority, commitIndex 42
```

<!-- Say: The leader commits once a majority, including itself, stores the entry from its current term. It does not wait for the slowest follower. -->

---

# Raft safety in three rules

<v-clicks>

- **Log matching:** same index and term means identical prefix
- **Commit:** current-term entry on a majority
- **Leader completeness:** any new leader holds all committed entries

</v-clicks>

<!-- Say: Majorities always overlap. A committed entry is on a majority, a winner needs a majority of votes, so one voter has the entry and rejects a candidate missing it. -->

---

# Quorum sizes

| Voters | Majority | Tolerates |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

Use 3 or 5. Even sizes add cost, not tolerance.

<!-- Say: Failures tolerated is floor of n minus one over two. Bigger clusters make every write wait for more acknowledgements. -->

---

# Leases need fencing

```mermaid
sequenceDiagram
  participant A as Scheduler A
  participant B as Scheduler B
  participant DB as Billing DB
  Note over A: token 33, then long pause
  B->>DB: write, token 34
  A->>DB: write, token 33
  DB-->>A: rejected
```

<!-- Say: The lock service hands out strictly increasing tokens. The resource rejects anything lower than the highest it has seen. Safety lives in the resource, not in the holder's clock. -->

---

# Clocks

<v-clicks>

- **Physical:** NTP skew of milliseconds or more; can jump backwards
- **Lamport:** `max(local, received) + 1`; a before b implies L(a) < L(b), not the reverse
- **Hybrid logical:** wall time plus counter; causal and human-readable

</v-clicks>

<!-- Say: Never order events across machines by wall clock alone. Lamport gives causal order, HLC keeps it close to real time. Spanner instead waits out clock uncertainty with TrueTime. -->

---

# Coordination services

etcd (Raft) and ZooKeeper (ZAB) give you:

- Leases or sessions tied to liveness
- Watches on keys
- Compare-and-swap for locks and elections
- Monotonic revisions as fencing tokens

Small, critical metadata only.

<!-- Say: Do not use them as a general database. Every write goes through consensus and data sits in memory. -->

---

# Worked example: 5-node etcd

<v-clicks>

- 3 zones, 2 + 2 + 1: survives any one zone
- Follower ack: 0.75 + 2 fsync + 0.75 = **3.5 ms** commit
- Election timeout about 1 s: **1-2 s** write gap on leader loss
- 7 nodes in 3 zones: more latency, little extra safety

</v-clicks>

<!-- Say: The leader needs the second fastest follower. Failover time is dominated by the election timeout, not the election itself. -->

---

# Recap

- Consensus = agreement despite failures; FLP limits liveness, not safety
- Raft: terms, randomised elections, majority commit, up-to-date vote rule
- 3 or 5 voters; majorities overlap
- Leases plus **fencing tokens** prevent split-brain damage
- Logical clocks for order; physical clocks only as hints

<!-- Say: If you build leader election yourself, fencing is the part people forget. Do not forget it. -->

---

# Next

**Lesson 18: Distributed data patterns**

Case study: Distributed job scheduler

<!-- Say: Next we move up a level, to keeping data consistent across services with outbox, CDC, sagas and idempotent consumers. -->
