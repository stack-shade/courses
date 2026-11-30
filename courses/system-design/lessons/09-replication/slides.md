---
title: "Replication"
subtitle: "A second copy of the truth, always a little late"
---

<!-- layout: title -->
# Replication
A second copy of the truth, always a little late.

???
Replication buys read capacity, fault tolerance and geographic reach. It also means more than one copy of the data, and those copies disagree for a while after every write. This lesson is about living with that safely.

---

<!-- layout: numbers -->
# One bad week with async replicas
- **400 ms** lag: a user's new address disappears
- **1.5 s** lag at failover
- **3,000 writes** lost at 2,000 writes/s

???
These three incidents are illustrative but typical. A reload hit a lagging replica. Two refreshes hit replicas with different lag. And a failover promoted a replica that was a second and a half behind, losing every write it had not received.

---

<!-- layout: diagram -->
# The mental model

```mermaid
flowchart LR
    C["Writes"] --> L["Leader"]
    L --> LOG["Ordered log"]
    LOG --> F1["Follower 1"]
    LOG --> F2["Follower 2"]
```

Followers replay the same log, in the same order, later.

???
The leader decides the order of every change. Followers replay that log and pass through the same states, just behind. Being behind is the normal state, not an error.

---

<!-- layout: bullets -->
# Two questions define any scheme
- **Who accepts writes?** One leader, several, or any replica
- **When is a write acknowledged?** Leader only, some followers, or a quorum
- Every guarantee and anomaly follows from these answers

???
Single-leader, multi-leader and leaderless answer the first question. Asynchronous, synchronous and quorum acknowledgement answer the second. If you can state both for a design, you can predict how it fails.

---

<!-- layout: diagram -->
# Synchronous versus asynchronous

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader
    participant S as Sync follower
    C->>L: COMMIT
    L->>S: ship log record
    S-->>L: flushed
    L-->>C: committed
```

The commit exists on two machines before the client hears "ok".

???
With a synchronous follower, the leader waits for it to flush before answering. That costs one round trip per commit but means an acknowledged commit survives losing the leader. With asynchronous followers, the client hears ok immediately and the followers catch up later.

---

<!-- layout: compare -->
# Choosing the acknowledgement mode
## Asynchronous
- No added latency
- Failover loses write rate × lag
- Good for cross-region copies
## Quorum-synchronous
- One in-region round trip per commit
- No loss of acknowledged commits on one failure
- Keeps writing if one follower is down

???
Asynchronous replication is free in latency but has a data-loss window. Quorum-synchronous, for example any one of two followers, removes that window for a single failure without making one slow follower stall every write. Most systems run synchronous replication inside a region and asynchronous across regions.

---

<!-- layout: diagram -->
# Read-your-writes

```mermaid
sequenceDiagram
    participant U as User
    participant L as Leader
    participant F as Follower
    U->>L: update address
    L-->>U: ok, position 9120
    U->>F: read address
    F-->>U: old address
```

???
The user writes to the leader, then reads from a follower that has not applied the change yet. Their own change seems to be missing. This is the most visible lag anomaly, and users report it as data loss.

---

<!-- layout: bullets -->
# Fixing lag anomalies per session
- **Read-your-writes:** read own data from leader, or use a position token
- **Monotonic reads:** pin each user to one follower
- **Consistent prefix:** keep related writes in one partition
- Position token: read only where replay ≥ last write

???
These are session guarantees, cheaper than making every read globally fresh. The most precise tool is a position token: the write returns its log position, and the next read goes to a follower that has replayed past it, or waits briefly, or falls back to the leader.

---

<!-- layout: anim -->
# A position token in action

```anim
{
  "type": "sequence",
  "title": "Read-your-writes with a token",
  "participants": ["User", "Leader", "Follower"],
  "messages": [
    { "from": "User", "to": "Leader", "label": "update address", "caption": "The user writes to the leader." },
    { "from": "Leader", "to": "User", "label": "ok, LSN 9120", "caption": "The reply carries the commit position." },
    { "from": "User", "to": "Follower", "label": "read, token 9120", "caption": "The read sends the token to a follower." },
    { "from": "Follower", "to": "Follower", "label": "wait until replayed 9120", "caption": "The follower waits until it has replayed that far." },
    { "from": "Follower", "to": "User", "label": "new address", "caption": "The user sees their own change." }
  ]
}
```

???
The leader returns the commit position, LSN 9120, with the write. The client sends that token with its next read. A follower that has only replayed up to 9100 waits a moment until it passes 9120, then answers. The user always sees their own change, and the read still stays off the leader.

---

<!-- layout: bullets -->
# Multi-leader replication
- One leader per region: local, fast writes
- Concurrent edits to one record conflict
- Last write wins silently drops a write
- CRDTs or merge functions resolve some conflicts
- Most common fix: give each record a home leader

???
Multi-leader keeps each region writable on its own. The price is conflicts. Last write wins is simple but loses data, and clock skew can make it lose the newer write. In practice teams avoid conflicts by routing all writes for a record to one home region.

---

<!-- layout: diagram -->
# Leaderless quorums

```mermaid
flowchart LR
    C["Coordinator"] -->|"write v2"| R1["Replica 1: v2"]
    C -->|"write v2"| R2["Replica 2: v2"]
    C -.->|"lost"| R3["Replica 3: v1"]
    Q["Read R = 2"] --> R2
    Q --> R3
```

N = 3, W = 2, R = 2: every read overlaps the latest write.

???
The write succeeded on two of three replicas. The read asks two replicas, and because two plus two is more than three, at least one of them has the new value. The coordinator returns the newest version and repairs the stale replica.

---

<!-- layout: numbers -->
# Quorum arithmetic
- **N = 3, W = 2, R = 2:** survives 1 failure for reads and writes
- **N = 5, W = 3, R = 3:** survives 2 failures
- **W + R > N:** overlap is likely, not linearizable

???
Choose W and R so their sum exceeds N, and so each survives the failures you plan for. But sloppy quorums, partially failed writes and last-write-wins conflicts mean quorum reads are usually latest, not guaranteed latest.

---

<!-- layout: anim -->
# Quorums overlap

```anim
{
  "type": "array",
  "title": "N = 3, W = 2, R = 2",
  "frames": [
    { "values": ["v1", "v1", "v1"], "caption": "Three replicas hold v1." },
    { "values": ["v2", "v2", "v1"], "highlight": [0, 1], "caption": "The write of v2 lands on two replicas: W = 2 is met." },
    { "values": ["v2", "v2", "v1"], "pointers": { "read": 1, "read 2": 2 }, "highlight": [1, 2], "caption": "A read asks two replicas and gets v2 and v1." },
    { "values": ["v2", "v2", "v2"], "done": [0, 1, 2], "caption": "It returns the newer v2 and repairs replica 3." }
  ]
}
```

W + R = 4 > N = 3, so every read meets the latest write.

???
Start with three replicas holding v1. A write of v2 is acknowledged once two replicas have it, even though the third missed it. A read asks two replicas, and because two plus two is more than three, at least one of them has v2. The coordinator returns v2 and writes it back to the stale replica, which is read repair.

---

<!-- layout: diagram -->
# Failover

```mermaid
stateDiagram-v2
    [*] --> Healthy
    Healthy --> Suspected: heartbeats missed
    Suspected --> Electing: timeout
    Electing --> Promoted: most up-to-date follower
    Promoted --> Fencing: block old leader
    Fencing --> Healthy: clients repointed
```

???
Failover is a sequence of risky steps. Detection needs a timeout that is neither too eager nor too slow. Promotion must pick the follower with the most log. And the old leader must be fenced so it cannot keep accepting writes, which would be split brain.

---

<!-- layout: bullets -->
# Worked example: a payments ledger
- 3 zones: leader plus followers, **ANY 1** synchronous
- Adds about **1.5 to 2 ms** per commit
- Cross-region follower stays async, stated RPO
- Position tokens for "show my latest payment"
- Leader lease and fencing for failover

???
Async lag of two hundred milliseconds at four thousand writes per second could lose eight hundred payments, so in-region replication is quorum-synchronous. A cross-region synchronous follower would break the latency target, so it is async with a stated recovery point. Reads after a payment use position tokens.

---

<!-- layout: quiz -->
# Async follower, 2,000 writes/s, 500 ms lag. Failover loses about?
- 4 writes
- 1,000 writes (correct)
- 2,000 writes
- Nothing, followers always catch up

???
Lost writes are roughly the write rate times the lag: two thousand per second times half a second is about a thousand. The promoted follower never received them, so they are gone unless the old leader's disk can be recovered.

---

<!-- layout: recap -->
# Recap
- Followers replay the leader's log, always a little behind
- Async loses write rate × lag on failover
- Quorum-sync in region, async across regions
- Fix lag anomalies per session with tokens or stickiness
- W + R > N means likely overlap, not linearizability
- Fence the old leader before trusting the new one

???
Next lesson splits data across machines instead of copying it: partitioning and sharding, consistent hashing, and what to do about hot keys.
