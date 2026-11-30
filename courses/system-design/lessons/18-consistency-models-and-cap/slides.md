---
title: "Consistency models and CAP"
subtitle: "Module 4: Distributed systems"
---

<!-- layout: title -->
# Consistency models and CAP
Precise guarantees, without the myths.

???
Consistency is one of the most misused words in system design. Today we define the main models precisely, see what the CAP theorem actually proves, and learn to choose a guarantee per operation.

---

<!-- layout: bullets -->
# One store, three bugs
- Browse page shows seat 14C free after it sold
- Alice's new order is missing on refresh
- Alice buys again; nobody chose a guarantee per operation

???
Every replica worked as designed. The followers were just a hundred milliseconds behind. The real failure was that nobody decided which reads could be stale and which could not.

---

<!-- layout: diagram -->
# Models from strong to weak
```mermaid
flowchart TD
    L["Linearizable"] --> SQ["Sequential"]
    SQ --> CA["Causal"]
    CA --> SG["Read your writes, monotonic reads"]
    SG --> EV["Eventual"]
```
Stronger means fewer legal histories and more coordination.

???
A consistency model is a contract about which histories are allowed. Each model on the chain allows everything the one above it allows, and more. The top two keep one agreed order; from causal down, different observers may see concurrent operations differently.

---

<!-- layout: statement -->
# Linearizable: each operation takes effect at one instant between its start and its finish
So if X finishes before Y starts, X comes before Y.

???
That is the whole definition from Herlihy and Wing. The system behaves like a single copy of the data. The real-time part is what makes it expensive: no reader may ever see an older value than something that already finished.

---

<!-- layout: diagram -->
# Is this history linearizable?
```mermaid
sequenceDiagram
    participant A as Client A
    participant B as Client B
    participant C as Client C
    Note over A: write x=1, t=0 to 10
    Note over B: read x = 1, t=2 to 4
    Note over C: read x = 0, t=6 to 8
```
No. C started after B saw 1, so C must see 1.

???
B's read overlaps the write, so returning one is fine. But that pins the write before time four. C starts at six, after B finished, so C must also see one. Returning zero is the classic stale follower bug.

---

<!-- layout: bullets -->
# The weaker models
- **Sequential:** one total order, respects each client's order, ignores real time
- **Causal:** cause before effect for everyone; concurrent ops may differ
- **Eventual:** replicas converge once writes stop, nothing more

???
Sequential consistency keeps one order but lets it disagree with the wall clock. Causal keeps only the happens-before edges from the last lesson. Eventual only promises convergence, with no limit on how long it takes.

---

<!-- layout: bullets -->
# Session guarantees fix most user complaints
- **Read your writes:** I see my own updates
- **Monotonic reads:** refresh never goes back in time
- **Monotonic writes:** my writes apply in order
- Implement with version tokens or sticky routing

???
These four guarantees from Terry and colleagues are scoped to one client, so they are cheap. Alice's missing order is a read-your-writes violation. Carry the log position of the last write and only read from replicas that reached it.

---

<!-- layout: compare -->
# Linearizable versus serializable
## Linearizable
- Single objects
- Respects real time
- About recency of reads
## Serializable
- Multi-object transactions
- Some serial order, not necessarily real time
- About isolation

???
These are different properties. Strict serializability is the combination: transactions in a serial order that also respects real time. When you need both, ask for that by name.

---

<!-- layout: section -->
# What CAP actually says
Gilbert and Lynch, 2002.

???
Now the theorem everyone quotes. The proven version uses narrow definitions, and the narrowness is the point.

---

<!-- layout: bullets -->
# CAP's precise definitions
- **C** = linearizable single read/write register
- **A** = every request to a non-failing node gets a non-error response
- **P** = network may lose arbitrarily many messages
- Theorem: during a partition, you cannot have both C and A

???
Consistency here is linearizability, not ACID consistency. Availability means every non-failed node answers, with no time limit, so an error reply does not count. The proof is two groups that cannot talk: one accepts a write, the other must either answer stale or refuse.

---

<!-- layout: anim -->
# The proof in four steps

```anim
{
  "type": "graph",
  "title": "A partition forces a choice",
  "nodes": [
    {"id": "c1", "label": "Client 1", "col": 0, "row": 1},
    {"id": "g1", "label": "Group 1", "col": 1, "row": 1},
    {"id": "g2", "label": "Group 2", "col": 3, "row": 1},
    {"id": "c2", "label": "Client 2", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "c1", "to": "g1", "label": "write x=1"},
    {"from": "g1", "to": "g2", "label": "replicate"},
    {"from": "c2", "to": "g2", "label": "read x"}
  ],
  "frames": [
    {"active": ["c1", "g1"], "edges": [["c1", "g1"]], "status": {"g1": "x=1", "g2": "x=0"}, "caption": "Client 1 writes x = 1, and group 1 accepts it."},
    {"muted": ["c1"], "status": {"g1": "x=1", "g2": "x=0"}, "caption": "The partition loses every message, so group 2 never learns."},
    {"active": ["c2", "g2"], "edges": [["c2", "g2"]], "status": {"g1": "x=1", "g2": "x=0"}, "caption": "Client 2 reads x from group 2."},
    {"active": ["g2"], "status": {"g1": "x=1", "g2": "answers 0"}, "caption": "Answer x = 0: available, but not linearizable."},
    {"active": ["g2"], "status": {"g1": "x=1", "g2": "refuses"}, "caption": "Or refuse: linearizable, but not available."}
  ]
}
```

During a partition, group 2 must answer stale or refuse.

???
Client 1 writes x equals one, and group 1 accepts it. The partition loses every message, so group 2 still holds zero. When client 2 reads from group 2, it can answer zero and stay available, or refuse and stay linearizable. It cannot do both.

---

<!-- layout: bullets -->
# What CAP does not say
- Not "pick two of three": partitions are not optional
- Nothing about normal operation or latency
- Nothing about weaker models, which can stay available
- Most systems are neither CP nor AP; describe each operation

???
CA is not a real option, because the network decides when partitions happen. CAP is silent about everyday trade-offs. And a leader with async followers is neither linearizable nor available in CAP's sense, so the two-letter label tells you very little.

---

<!-- layout: numbers -->
# PACELC: else, latency or consistency
- **~1 ms** linearizable write across 3 zones
- **70+ ms** linearizable write across 3 regions
- **~1 ms** local read, possibly stale

???
Abadi's point is that even with no partition, consistency costs latency, because strong operations wait for other replicas. These round-trip numbers are illustrative, but the shape is real: a cross-region majority costs tens of milliseconds every time.

---

<!-- layout: bullets -->
# W + R > N is not linearizable
- A write in progress can be seen by one reader, missed by the next
- Failed writes are not rolled back
- Sloppy quorums break overlap
- Fix: readers write back the newest value to a majority

???
Quorum overlap is necessary, not sufficient. The ABD algorithm makes majority quorums linearizable by having reads write back what they saw, which costs an extra round trip.

---

<!-- layout: anim -->
# Overlap is not enough

```anim
{
  "type": "graph",
  "title": "W + R > N, write in progress",
  "nodes": [
    {"id": "w", "label": "Writer", "col": 0, "row": 2},
    {"id": "r1", "label": "Replica 1", "col": 2, "row": 1},
    {"id": "r2", "label": "Replica 2", "col": 2, "row": 2},
    {"id": "r3", "label": "Replica 3", "col": 2, "row": 3},
    {"id": "b", "label": "Reader B", "col": 4, "row": 1},
    {"id": "c", "label": "Reader C", "col": 4, "row": 3}
  ],
  "edges": [
    {"from": "w", "to": "r1", "label": "write"},
    {"from": "w", "to": "r2"},
    {"from": "w", "to": "r3"},
    {"from": "b", "to": "r1"},
    {"from": "b", "to": "r2"},
    {"from": "c", "to": "r2"},
    {"from": "c", "to": "r3"}
  ],
  "frames": [
    {"active": ["w", "r1"], "edges": [["w", "r1"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0"}, "caption": "The write has reached 1 of 3 replicas."},
    {"active": ["b", "r1", "r2"], "edges": [["b", "r1"], ["b", "r2"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1"}, "caption": "Reader B's quorum includes it and reads 1."},
    {"active": ["c", "r2", "r3"], "edges": [["c", "r2"], ["c", "r3"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1", "c": "reads 0"}, "caption": "Reader C starts later, misses it, and reads 0."},
    {"active": ["b", "c"], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1", "c": "stale"}, "caption": "C saw older data than B: not linearizable."}
  ]
}
```

Two quorum reads, in real-time order, return new then old.

???
A write has reached only one of three replicas. Reader B happens to include that replica and reads the new value. Reader C starts after B finished, picks the other two replicas, and reads the old value. That history is not linearizable, even though every read and write quorum overlaps.

---

<!-- layout: bullets -->
# Worked example: choose per operation
- Browse catalogue, 40,000 reads/s: **eventual + monotonic reads**
- My orders after checkout: **read your writes**
- Last units of stock: **linearizable**, or per-region allotments
- Comment replies: **causal**

???
Only the stock decrement, a few hundred writes per second, pays for cross-region coordination. Everything else stays local and available. The store is PC/EC for stock and PA/EL for browsing.

---

<!-- layout: quiz -->
# In CAP, a minority node that replies "error, try later" is...
- Available, because it responded
- Not available in the theorem's sense (correct)
- Partition tolerant, so it is fine
- Linearizable and available

???
Gilbert and Lynch require a non-error response from every non-failing node. An error reply keeps consistency but gives up CAP availability.

---

<!-- layout: recap -->
# Recap
- A model is a contract about legal histories
- Linearizable = one instant between start and finish, real time holds
- Session guarantees fix most user-visible anomalies cheaply
- CAP: only linearizability versus availability, only during partitions
- PACELC: otherwise, latency versus consistency
- Choose the weakest model that protects each invariant

???
Name the invariant, pick the weakest model that protects it, and know its latency and partition behaviour. Next lesson: consensus, the machinery behind the strongest guarantees.
