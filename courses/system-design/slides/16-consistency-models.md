---
theme: default
title: "Consistency Models"
info: "StackShade · System Design · Lesson 16"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/16-consistency-models.md
---

# Consistency Models

Lesson 16 · Stage C · Distributed systems and resilience

<!-- Say: Today we learn the vocabulary for what a reader is allowed to see when data lives on several replicas. Getting this vocabulary right lets you pay for strong consistency only where it matters. -->

---

# Two bugs, two different fixes

<v-clicks>

- Profile shows "Samira", then "Sam", then "Samira" on refresh
- Two buyers both get the last seat in row A

</v-clicks>

<v-click>

The first needs a cheap **session guarantee**. The second needs a **single agreed order**.

</v-click>

<!-- Say: Both are consistency bugs, but the cost of fixing them is wildly different. Naming the guarantee precisely is the design skill. -->

---

# What a consistency model is

A contract: the set of **histories** a client is allowed to observe.

- Stronger model: fewer allowed histories, easier to program, more coordination
- Weaker model: more surprises, cheaper and more available

<!-- Say: A history is just the list of operations with start time, end time and result. If every history the system can produce is allowed by the model, the system provides that model. -->

---

# The hierarchy

```mermaid
flowchart TB
  L[Linearizable] --> S[Sequential]
  S --> C[Causal]
  C --> SG["Session: RYW, monotonic reads"]
  SG --> E[Eventual]
```

<!-- Say: Each arrow points to something weaker. Every linearizable history is causal, but not the other way round. Causal is the strongest model that can stay available during a partition. -->

---

# Linearizable vs sequential

<v-clicks>

- **Linearizable:** each op takes effect at one instant between start and end, in real-time order. Looks like one copy.
- **Sequential:** one total order everyone agrees on, keeps each client's own order, may ignore real time.
- Write finishes, then a new read sees old value: allowed by sequential, forbidden by linearizable.

</v-clicks>

<!-- Say: Use linearizability for locks, uniqueness checks, leader election and the last seat. Those are decisions where two people must not both win. -->

---

# Causal and session guarantees

- **Causal:** cause before effect on every replica. No reply before its question.
- **Read-your-writes:** you see your own writes
- **Monotonic reads:** you never go back in time
- **Eventual:** replicas converge once writes stop. No time bound.

<!-- Say: Most user-facing lag bugs are fixed by session guarantees. Monotonic reads fixes the Samira flicker. Read-your-writes fixes "my edit vanished". -->

---

# CAP, precisely

During a **network partition**, a system cannot guarantee both:

- **C** = linearizability
- **A** = every request to a non-failing node gets a non-error response

<v-click>

Not "pick two of three". It is a choice you make *only while partitioned*.

</v-click>

<!-- Say: Gilbert and Lynch proved this in 2002. Many real systems are neither fully C nor fully A, for example available on the majority side only. -->

---

# PACELC

**P**artition: **A** or **C**. **E**lse: **L**atency or **C**onsistency.

| System style | Classification |
|---|---|
| Dynamo-style stores | PA / EL |
| Spanner-style databases | PC / EC |

<!-- Say: Even with a healthy network, strong consistency costs coordination round trips. PACELC makes that everyday cost visible. -->

---

# Quorums: N, R, W

```mermaid
flowchart LR
  W["Write v2, W=2"] --> A[("A: v2")]
  W --> B[("B: v2")]
  R["Read, R=2"] --> B
  R --> C[("C: v1")]
```

`R + W > N` means read and write sets overlap.

<!-- Say: The read touches the stale replica C and the fresh replica B, and returns the newer version. The overlap on B is what makes it work. -->

---

# Quorum math, N = 3, p = 0.99

| Config | Write avail. | Read avail. |
|---|---|---|
| R=2, W=2 | 99.97% | 99.97% |
| R=1, W=3 | 97.03% | 99.9999% |
| R=3, W=1 | 99.9999% | 97.03% |

Replica latencies 2, 5, 40 ms: R=1 gets 2 ms, R=2 gets 5 ms, R=3 gets 40 ms.

<!-- Say: Quorum of two: p cubed plus three p squared times one minus p, about 0.9997. Quorum size also picks which order statistic of latency you pay. -->

---

# Limits of quorums

<v-clicks>

- Sloppy quorums and hinted handoff break overlap
- Concurrent writes need a winner or siblings
- Failed writes are not rolled back
- Reads during a write can go new then old: **not linearizable**

</v-clicks>

<!-- Say: R plus W greater than N is a useful heuristic, not a proof of strong consistency. Lab 09 lets you watch stale reads happen. -->

---

# Replication lag anomalies

| Symptom | Missing | Fix |
|---|---|---|
| Edit vanished | Read-your-writes | Read from leader briefly after write |
| Values flicker | Monotonic reads | Pin user to one replica |
| Reply before question | Causal | Same partition or version vectors |

<!-- Say: These three cover most real tickets. None of them need global linearizability. -->

---

# Resolving conflicts

<v-clicks>

- **LWW:** highest timestamp wins; clock skew silently drops writes
- **Version vectors:** `{A:2,B:1}` vs `{A:1,B:2}` = concurrent, keep both
- **CRDTs:** merges are commutative, associative, idempotent, so replicas converge

</v-clicks>

<!-- Say: LWW is fine for presence and caches. Carts need siblings or a CRDT. Collaborative editors use sequence CRDTs. -->

---

# Recap

- Pick a model per feature, not per company
- Linearizable for decisions only one party may win
- CAP is about partitions; PACELC adds everyday latency
- `R + W > N` is overlap, not linearizability
- LWW loses data; version vectors and CRDTs do not

<!-- Say: The skill is matching guarantee to feature. Overpaying for consistency is as much a design error as underpaying. -->

---

# Next

**Lesson 17: Consensus and coordination**

Practise now: Lab 09, Quorum simulation

<!-- Say: Next we see how a group of machines actually agrees on one value, with Raft, leases and fencing tokens. -->
