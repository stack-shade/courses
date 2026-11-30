---
title: "Consistency models and CAP"
slug: "18-consistency-models-and-cap"
number: 18
module: "distributed-systems"
summary: "Linearizability, sequential, causal and eventual consistency, CAP and PACELC, without the myths."
objectives:
  - "Define the main consistency models precisely"
  - "Explain what CAP does and does not say"
  - "Pick a consistency level per operation"
prerequisites: ["09-replication", "17-time-clocks-and-ordering"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Linearizability: A Correctness Condition for Concurrent Objects (Herlihy and Wing, 1990)"
    url: "https://cs.brown.edu/~mph/HerlihyW90/p463-herlihy.pdf"
  - title: "Brewer's Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services (Gilbert and Lynch, 2002)"
    url: "https://dl.acm.org/doi/10.1145/564585.564601"
  - title: "Consistency Tradeoffs in Modern Distributed Database System Design (Abadi, 2012)"
    url: "https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf"
  - title: "CAP Twelve Years Later: How the Rules Have Changed (Brewer, 2012)"
    url: "https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/"
  - title: "Consistency Models (Jepsen)"
    url: "https://jepsen.io/consistency"
  - title: "Please stop calling databases CP or AP (Kleppmann, 2015)"
    url: "https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html"
---

## Why this matters

A ticketing site sells seats for a concert. The seat inventory lives in a database with one leader and two followers, replicated asynchronously. To spread load, seat-availability reads go to followers, which usually lag the leader by about 100 ms (illustrative).

At 10:00:00 sales open and 50,000 people hit "Buy". Alice buys seat 14C; the leader commits it. 40 ms later, Bob's page reads from a follower that has not yet applied Alice's write, shows 14C as free, and Bob clicks it. The leader rejects Bob's purchase, which is correct, but Bob sees "seat unavailable" for a seat the page just told him was free. Meanwhile Alice refreshes her order page, the read goes to a different lagging follower, and her ticket is missing. She buys again.

Each replica is behaving as designed. The problem is that nobody decided, per operation, *which guarantees the reader needs*. "Is this seat free?" on a browse page can tolerate staleness. "Show me my order" must at least see my own writes. "Sell this seat" must be decided by a single authority with no stale view at all.

Those guarantees are **consistency models**. This lesson defines the main ones, then shows what CAP actually proves (much less than its reputation) and what PACELC adds.

## Mental model

A consistency model is a **contract about which histories are allowed**. A history is the list of operations clients issued, with when each started (invocation), when it finished (response), and what it returned. A model says which of those histories are legal. Stronger models allow fewer histories, which makes the system easier to reason about and more expensive to build.

```mermaid
flowchart TD
    SS["Strict serializable: transactions plus real time"] --> L["Linearizable: single objects, real time"]
    L --> SQ["Sequential: one order, per-client program order"]
    SQ --> CA["Causal: cause before effect, everywhere"]
    CA --> SG["Session guarantees: read your writes, monotonic reads"]
    SG --> EV["Eventual: replicas converge if writes stop"]
```

Read each arrow as "is stronger than". Anything allowed by a model higher up is also allowed by every model below it. Notice that the top three are about *one agreed order* of operations, while causal and below let different observers see concurrent operations in different orders. That boundary is exactly where availability during a partition becomes possible, as we will see. (Eventual consistency is really a liveness promise, "eventually converge", rather than a safety rule about orders, so the bottom of the chain is a simplification.)

## The consistency models, precisely

### Linearizability

Herlihy and Wing (1990) define **linearizability** for concurrent objects. A history is linearizable if you can assign each operation a single point in time, its **linearization point**, such that:

1. The point lies between the operation's invocation and its response.
2. Executing the operations one at a time in the order of those points gives results that match the object's ordinary sequential behaviour (a register returns the last value written).

Condition 1 is what makes it strong: it means **real-time order is respected**. If operation X finishes before operation Y starts (by real time, as an outside observer would see), then X must come before Y. In plain words, the system behaves as if there were one copy of the data and every operation took effect instantly at some moment while it was running.

Consider a register x, initially 0, and three clients. Times are in milliseconds.

```mermaid
sequenceDiagram
    participant A as Client A
    participant R as Register x
    participant B as Client B
    participant C as Client C
    A->>R: write x=1 (starts t=0)
    B->>R: read x (t=2 to t=4)
    R-->>B: 1
    C->>R: read x (t=6 to t=8)
    R-->>C: 0
    R-->>A: write ok (t=10)
```

Is this linearizable? The write runs from 0 to 10, so B's read returning 1 is fine: put the write's linearization point before t = 4. But then C's read, which starts at t = 6, after B's read *finished*, must also come after the write and must return 1. Returning 0 is illegal. Once any client has seen the new value, every operation that starts later must see it too. This is the classic stale-follower bug: B read from a replica that had the write, C read from one that did not.

Two clarifications that interviews often test:

- **Linearizability is about single objects** (one key, one register). It says nothing about multi-object transactions.
- **Serializability is a transaction isolation property** (lesson 7): transactions appear to run in some serial order, but that order need not respect real time. **Strict serializability** is both: a serial order of transactions that also respects real time.

### Sequential consistency

**Sequential consistency** (Lamport, 1979) keeps the "one global order" part but drops real time. There must exist a single total order of all operations that respects each client's own program order, and every client sees results consistent with it. The order can place an operation "before" something that, in real time, happened earlier. In the history above, a sequentially consistent system could order C's read before the write and B's read after it. Both reads are legal.

### Causal consistency

**Causal consistency** requires only that operations related by happens-before (lesson 17) are seen in that order by everyone. If Alice posts a question and Bob, having read it, posts an answer, no one may see the answer without the question. Concurrent operations, which neither saw, may be seen in different orders by different observers.

### Session guarantees

Terry and colleagues (1994) described four guarantees scoped to one client session. They are cheap and fix most user-visible anomalies:

| Guarantee | Promise | Fixes |
|---|---|---|
| Read your writes | A client sees its own earlier writes | Alice's missing order |
| Monotonic reads | A client never sees time go backwards | Refresh shows an older state than before |
| Monotonic writes | A client's writes apply in the order issued | Rename then delete applied in reverse |
| Writes follow reads | A write is ordered after the writes the client had read | A reply stored before the post it answers |

Common implementations: route a user's reads to the leader for a few seconds after they write, pin a session to one replica, or have the client carry the log position (a version token) of its last write and only read from replicas that have caught up to it.

```anim
{
  "type": "sequence",
  "title": "Reading from lagging followers",
  "participants": ["Alice", "Bob", "Leader", "Followers"],
  "messages": [
    {"from": "Alice", "to": "Leader", "label": "buy 14C", "caption": "Alice buys seat 14C and the leader commits it."},
    {"from": "Bob", "to": "Followers", "label": "is 14C free?", "caption": "40 ms later, Bob's page reads a follower about 100 ms behind."},
    {"from": "Followers", "to": "Bob", "label": "14C free", "caption": "The follower has not applied Alice's write, so 14C looks free."},
    {"from": "Bob", "to": "Leader", "label": "buy 14C", "caption": "Bob clicks the seat he was shown."},
    {"from": "Leader", "to": "Bob", "label": "seat unavailable", "caption": "The leader correctly rejects Bob's purchase."},
    {"from": "Alice", "to": "Followers", "label": "show my orders", "caption": "Alice refreshes, and the read hits another lagging follower."},
    {"from": "Followers", "to": "Alice", "label": "no ticket", "caption": "Her ticket is missing: a read-your-writes violation."}
  ]
}
```

Notice that every replica behaves as designed; both anomalies come from reads that skip the leader without a version token.

### Eventual consistency

**Eventual consistency** promises only that if writes stop, all replicas eventually converge to the same value. It says nothing about what you read in the meantime, and nothing about how long "eventually" is. On its own it is very weak; in practice systems pair it with a conflict-resolution rule (last write wins, version vectors with siblings, or CRDTs) and some session guarantees.

## What CAP actually says

Eric Brewer stated CAP as a conjecture in 2000. Seth Gilbert and Nancy Lynch proved a precise version in 2002. Their definitions are narrower than everyday usage:

- **Consistency** means **linearizability** of a single read/write object (they call it atomic consistency). Not "the replicas agree", and not transactional consistency from ACID.
- **Availability** means **every request received by a non-failing node must eventually get a non-error response**. Not "99.99% uptime", and not "most requests succeed". A node on the minority side of a split that answers "error, try later" is not available in this sense.
- **Partition** means the network may **lose arbitrarily many messages** between nodes.

The theorem: in an asynchronous network where messages can be lost, no system can implement a read/write register that is both linearizable and available in every execution.

The proof is short. Split the nodes into two groups that cannot communicate. A client writes x = 1 to group 1; to be available, group 1 must accept it. Another client then reads x from group 2; to be available, group 2 must answer, and it cannot know about the write. So it returns the old value, violating linearizability.

```mermaid
flowchart LR
    W["Client 1: write x=1"] --> G1["Group 1 accepts"]
    G1 -.-|"partition: all messages lost"| G2["Group 2"]
    R["Client 2: read x"] --> G2
    G2 --> D{"Answer or refuse?"}
    D -->|"answer x=0"| NA["Available, not linearizable"]
    D -->|"refuse or wait"| NC["Linearizable, not available"]
```

Notice what the choice really is: when a node cannot reach the others, it either answers (risking staleness) or does not (risking unavailability). That choice exists only during a partition.

### What CAP does not say

- **It is not "pick two of three".** Partitions are not optional in a real network. The real statement is: *during a partition*, choose between linearizability and availability for the affected operations. "CA" describes a system that gives up one of the two as soon as a partition happens, so it is not a third option.
- **It says nothing about the system when there is no partition**, which is most of the time.
- **It says nothing about latency.** Gilbert and Lynch's availability has no deadline; a reply after 10 minutes counts. In practice a slow answer is a failure, and that is where PACELC comes in.
- **It only covers linearizability.** Weaker models can be kept available during a partition. Research by Mahajan, Alvisi and Dahlin (2011) showed that a causal-style model is roughly the strongest that an always-available system can provide.
- **Most real systems are neither "CP" nor "AP" in the theorem's sense.** A single-leader database with asynchronous followers that serves reads from followers is not linearizable (stale reads), and nodes cut off from the leader cannot accept writes (not available). Kleppmann's essay argues for describing systems by the guarantees each operation provides instead of a two-letter label.
- **It is per operation, not per system.** One system can refuse writes during a partition while still serving stale reads, or offer a strong and a weak read mode.

## PACELC: the trade-off you pay every day

Daniel Abadi (2012) pointed out that the consistency trade-off that shapes most designs is not partition-time availability but everyday **latency**. His formulation, **PACELC**: if there is a **P**artition, choose **A**vailability or **C**onsistency; **E**lse, choose **L**atency or **C**onsistency.

Why does consistency cost latency even with a healthy network? To be linearizable, a write must reach enough replicas, and a read must be sure it is not stale, before answering. That means waiting for at least one round trip to other replicas, often across zones or regions.

| Setup (illustrative RTTs) | Linearizable write | Low-latency alternative |
|---|---|---|
| 3 replicas in one region, 3 zones, RTT 1 ms | About 1 ms + disk flush | Ack after local write: under 1 ms, risk losing it |
| 3 regions, RTT 70 ms between nearest pair | At least 70 ms to reach a majority | Ack locally, replicate async: a few ms, stale reads elsewhere |
| Linearizable read, leader in another region | 1 cross-region RTT, about 70 to 150 ms | Read local replica: about 1 ms, possibly stale |

Abadi classified Dynamo-style stores as PA/EL (available in partitions, low latency otherwise, giving up consistency in both) and fully consistent systems as PC/EC. Many databases let you choose per request, which makes PACELC a per-operation decision too.

## Quorums are not automatically linearizable

Leaderless stores with N replicas often promise that if W + R > N, a read sees the latest write, because any read quorum overlaps any write quorum. With N = 3, W = 2, R = 2, every pair of 2-node sets shares at least one node.

That overlap is necessary but **not sufficient for linearizability**:

- **A write in progress.** The write has reached 1 of 3 replicas. Reader B's quorum includes that replica and returns the new value; reader C, starting after B finished, picks the other two and returns the old one. Same violation as the diagram earlier.
- **Failed writes are not rolled back.** A write that reached 1 replica and then "failed" may still be read later.
- **Sloppy quorums and hinted handoff** let writes land on nodes outside the usual set, so overlap is not guaranteed.
- **Last write wins with wall clocks** can drop the truly later write (lesson 17).

```anim
{
  "type": "graph",
  "title": "N = 3, W = 2, R = 2 with a write in progress",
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
    {"status": {"r1": "x=0", "r2": "x=0", "r3": "x=0"}, "caption": "Three replicas hold x = 0; any two-node read overlaps any two-node write."},
    {"active": ["w", "r1"], "edges": [["w", "r1"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0"}, "caption": "The write has reached 1 of 3 replicas so far."},
    {"active": ["b", "r1", "r2"], "edges": [["b", "r1"], ["b", "r2"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1"}, "caption": "Reader B's quorum includes Replica 1 and returns the new value."},
    {"active": ["c", "r2", "r3"], "edges": [["c", "r2"], ["c", "r3"]], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1", "c": "reads 0"}, "caption": "Reader C starts after B finished, picks Replicas 2 and 3, and reads 0."},
    {"active": ["b", "c"], "status": {"r1": "x=1", "r2": "x=0", "r3": "x=0", "b": "reads 1", "c": "stale"}, "caption": "C sees an older value than B already saw: not linearizable."}
  ]
}
```

Notice that each read quorum overlaps every write quorum, yet C, starting later, reads an older value than B.

The ABD algorithm (Attiya, Bar-Noy and Dolev, 1995) shows how to get a linearizable register from majority quorums: a reader that sees different versions **writes the newest version back to a majority before returning**. That write-back costs an extra round trip. Without it, quorum reads give "usually fresh", not linearizable.

## Worked example

An online store runs in 3 regions (US, EU, Asia) with an inter-region RTT of 70 to 150 ms (illustrative). It has 4 operations. For each, decide the model needed, the mechanism, and the latency cost.

**1. Browse product catalogue and prices.** 40,000 reads per second.
- Staleness of a few seconds is harmless; a price change being seen 2 s late breaks nothing because checkout rechecks the price.
- Model: eventual, with monotonic reads (pin the session to a region so a refresh never goes backwards).
- Mechanism: read the local replica or cache.
- Cost: about 1 to 5 ms. Survives a partition: yes, serving possibly stale data.

**2. View "my orders" right after checkout.** 2,000 reads per second.
- A missing order causes duplicate purchases, as in the opening story.
- Model: read your writes.
- Mechanism: checkout returns the commit log position; the client sends it with the next read; the local replica serves the read only if it has applied that position, otherwise it waits up to 200 ms or forwards to the leader.
- Cost: usually local, about 5 ms; a fresh write occasionally costs one forward, about 100 ms.

**3. Decrement stock for the last 10 units of an item.** 300 writes per second at peak.
- Overselling is the costly bug. Two regions must not both sell the last unit.
- Model: linearizable (compare-and-set on the stock count), or partition stock so each unit has one owner.
- Mechanism: a single leader per item, or a consensus group across regions (lesson 19).
- Cost: if the leader is in the US and the buyer in Asia, at least one cross-region RTT, about 150 ms, plus a majority round trip if replicated by consensus. During a partition, the minority side refuses: PC.
- Cheaper alternative: give each region a fixed allotment, say 4 + 3 + 3 units, decremented locally. Selling stays local and available; rebalancing the allotment is the rare coordinated step.

**4. Product reviews and comments.**
- A reply shown without the comment it answers is confusing; two unrelated reviews in different orders is not.
- Model: causal.
- Mechanism: carry the dependency (the parent comment's version) with the reply, and hide a reply until its parent is visible locally.
- Cost: local latency; available during a partition.

**Result.** Only operation 3, 300 writes per second, pays for linearizability. The 40,000 reads per second in operation 1 never cross a region. The store is neither "CP" nor "AP": it is PC/EC for stock and PA/EL for browsing.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Linearizable | Behaves like one copy; easy to reason about | Coordination round trips; unavailable on the minority side of a partition | Uniqueness, locks, balances, last-unit inventory |
| Sequential | One global order without real-time cost | Rarely offered alone; stale reads possible | Mostly theoretical or inside multi-core memory models |
| Causal | Cause before effect; available in partitions | Tracking dependencies; concurrent updates may conflict | Comments, social feeds, collaborative apps |
| Read your writes and monotonic reads | Fixes most user-visible anomalies cheaply | Session routing or version tokens | Any user-facing read after a write |
| Eventual | Lowest latency, always available | Stale reads, conflicts need resolution | Caches, counters, catalogue, analytics |

Failure modes:

- **Stale read after failover.** An asynchronously replicated follower is promoted and lacks recent writes. Linearizability (and durability) breaks unless failover waits for a caught-up replica.
- **Split brain.** Two nodes both believe they are leader and accept conflicting writes. Prevented by majority-based election and fencing (lesson 19).
- **Read-your-writes broken by load balancing.** The next request goes to another replica. Use sticky sessions or version tokens.
- **Silent conflict loss.** Eventual consistency with last write wins drops concurrent updates. Use version vectors or CRDTs when every update matters.

## Common mistakes

- **Saying "we chose CP" or "we chose AP" for a whole system:** real systems mix guarantees per operation and often meet neither CAP definition. Describe the guarantee for each operation.
- **Treating CAP as "pick two of three":** partitions are not optional. The choice is what to do during a partition, and PACELC describes the rest of the time.
- **Confusing linearizability with serializability:** one is about single objects and real time, the other about transactions and isolation. Ask for strict serializability when you need both.
- **Assuming W + R > N means strongly consistent:** in-progress and failed writes, sloppy quorums and clock-based conflict resolution still allow stale or lost reads. Use read repair with write-back, or consensus.
- **Making everything strongly consistent "to be safe":** every operation pays cross-replica latency and loses availability in partitions. Reserve it for invariants that need it.
- **Ignoring session guarantees:** most user complaints ("my post disappeared") are read-your-writes violations, fixable without global coordination.

## In an interview

Consistency questions arrive as "What happens if two users buy the last item?", "What does the user see right after posting?", or "Is your design CP or AP?". A strong answer refuses the two-letter label and goes operation by operation: name the invariant, name the weakest model that protects it, name the mechanism and its latency, and say what happens during a partition.

Likely follow-ups:

- **"Define linearizability."** Every operation appears to take effect atomically at one point between its start and finish, and the results match a sequential execution in that order, so real-time order is respected.
- **"What does CAP actually prove?"** That during a network partition, a replicated read/write register cannot be both linearizable and have every non-failed node respond. Nothing about normal operation, latency or weaker models.
- **"How do you give read-your-writes in a geo-replicated system?"** Return a version token on write and require the serving replica to have reached it, or route the user's reads to the leader for a short window.

## Practice

1. Register x starts at 0. Client A writes x = 5 from t = 0 to t = 20. Client B reads 5 from t = 3 to t = 6. Client C reads 0 from t = 10 to t = 12. Client D reads 0 from t = 1 to t = 2. Which reads, if any, make the history non-linearizable?

> [!TIP]
> **Answer:** C's read. D's read overlaps the write and can be placed before it. B's read overlaps the write and can be placed after it, which forces the write's linearization point before t = 6. C starts at t = 10, after B finished, so it must come after the write and return 5. Returning 0 violates linearizability. The history is still sequentially consistent: order D, C, write, B.

2. A system has 5 replicas, W = 3, R = 3. A client's write reaches 2 replicas and the client then crashes. What can later readers see, and is the store linearizable?

> [!TIP]
> **Answer:** The write reached only 2 replicas, short of W = 3, so quorum overlap no longer holds. A read quorum that includes one of those 2 returns the new value; a read quorum made of the other 3 returns the old one. So one reader can see the new value and a later reader the old value, and the "failed" write may also surface at any time. That is not linearizable unless reads write the newest version back to a majority before returning.

3. Classify a payment ledger that requires a majority of 3 regions to acknowledge each write, and serves balance reads from the leader only, using PACELC.

> [!TIP]
> **Answer:** PC/EC. During a partition, regions that cannot reach a majority refuse writes (consistency over availability). Without a partition, every write still waits for a cross-region majority and reads go to the leader (consistency over latency).

## Recap

- A consistency model is a contract about which histories are legal; stronger means fewer histories and more coordination.
- Linearizability: each operation takes effect at one point between its invocation and response, so real-time order holds. It is about single objects.
- Sequential keeps one order without real time; causal keeps only cause-before-effect; eventual only promises convergence.
- Session guarantees (read your writes, monotonic reads) fix most user-visible anomalies cheaply.
- CAP (Gilbert and Lynch): during a partition, a register cannot be both linearizable and answer every request at every non-failed node. Nothing more.
- PACELC: without partitions, you still trade latency for consistency on every request.
- Quorum overlap alone is not linearizability; choose the model per operation.

## Further reading

- [Linearizability (Herlihy and Wing, 1990)](https://cs.brown.edu/~mph/HerlihyW90/p463-herlihy.pdf): the original definition, with histories and linearization points.
- [Brewer's Conjecture (Gilbert and Lynch, 2002)](https://dl.acm.org/doi/10.1145/564585.564601): the formal CAP proof and its exact definitions.
- [Consistency Tradeoffs in Modern Distributed Database System Design (Abadi, 2012)](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf): PACELC and why latency drives most consistency choices.
- [CAP Twelve Years Later (Brewer, 2012)](https://www.infoq.com/articles/cap-twelve-years-later-how-the-rules-have-changed/): Brewer's own correction of the "two of three" reading.
- [Consistency Models (Jepsen)](https://jepsen.io/consistency): a map of models and how they relate, with precise definitions.
- [Please stop calling databases CP or AP (Kleppmann)](https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html): why the labels mislead and what to say instead.
