---
title: "Consensus and coordination"
slug: "19-consensus-and-coordination"
number: 19
module: "distributed-systems"
summary: "Raft, leader election, leases, fencing tokens, and coordination services like etcd and ZooKeeper."
objectives:
  - "Explain how Raft elects a leader and replicates a log"
  - "Use leases and fencing tokens to make locks safe"
  - "Decide when a system needs consensus at all"
prerequisites: ["17-time-clocks-and-ordering", "18-consistency-models-and-cap"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "In Search of an Understandable Consensus Algorithm (Ongaro and Ousterhout, USENIX ATC 2014)"
    url: "https://raft.github.io/raft.pdf"
  - title: "The Raft Consensus Algorithm (project site and visualisation)"
    url: "https://raft.github.io/"
  - title: "How to do distributed locking (Kleppmann, 2016)"
    url: "https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html"
  - title: "Is Redlock safe? (Sanfilippo, 2016)"
    url: "http://antirez.com/news/101"
  - title: "ZooKeeper: Wait-free coordination for Internet-scale systems (Hunt et al., USENIX ATC 2010)"
    url: "https://www.usenix.org/legacy/event/atc10/tech/full_papers/Hunt.pdf"
  - title: "etcd documentation"
    url: "https://etcd.io/docs/"
---

## Why this matters

A billing system runs a nightly job that charges every subscriber. To avoid charging twice, two instances of the job compete for a lock: a key in a cache with a 30-second expiry. Whoever sets the key first runs the job and refreshes the key every 10 seconds.

One night instance 1 takes the lock, starts charging, and then pauses for 40 seconds in a long garbage-collection pause (or a VM migration, or a page fault storm on a swapping host). Its lock expires at 30 seconds. Instance 2 takes the lock and starts charging. At 40 seconds instance 1 wakes up. From its point of view no time has passed: it still "holds" the lock, so it carries on charging. For the next few minutes both instances charge the same customers.

The lock failed because it relied on timing, and timing in a distributed system is never guaranteed.

Two questions follow. How can machines agree on anything, such as who leads, when any of them can pause or vanish? That is **consensus**. And how can a lock be safe when its holder does not know it lost it? That is **fencing**.

## Mental model

The core trick of consensus is the **majority quorum**. In a cluster of 5, any decision needs 3 votes. Any two groups of 3 out of 5 share at least one member. So two conflicting decisions cannot both win: some node would have had to vote for both, and the protocol forbids that.

```mermaid
flowchart LR
    Client --> L[Leader]
    L --> F1[Follower 1]
    L --> F2[Follower 2]
    L --> F3[Follower 3]
    L --> F4[Follower 4]
    L --> SM["State machine: apply committed entries in order"]
```

Consensus algorithms such as Raft and Multi-Paxos are used to build a **replicated log**. Every node keeps a log of commands. Consensus makes all nodes agree on the same entry at each position. Each node feeds the committed entries, in order, into a deterministic **state machine** (a key-value map, a lock table, a configuration). Same commands in the same order give the same state everywhere. That is how a group of machines behaves like one reliable machine.

Notice what follows from majorities:

| Cluster size | Majority | Failures tolerated |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

A cluster of 2f + 1 nodes tolerates f failures. Even sizes buy nothing: 4 nodes tolerate the same single failure as 3, while needing one more acknowledgement per write.

One more fact to hold on to. The **FLP result** (Fischer, Lynch and Paterson, 1985) proves that in a purely asynchronous network, no deterministic algorithm can guarantee consensus will always terminate if even one node may crash. Practical algorithms respond by splitting the guarantee: **safety** (never decide two different things) holds always, regardless of timing; **liveness** (eventually decide) holds only when the network behaves well enough for timeouts to work. Raft is built this way.

## Raft: terms and leader election

Raft (Ongaro and Ousterhout, 2014) splits consensus into leader election, log replication and safety.

### Roles and terms

Each node is a **follower**, a **candidate** or a **leader**. Time is divided into **terms**, numbered 1, 2, 3, and so on. Each term starts with an election and has at most one leader. Terms act as a logical clock: every message carries the sender's term, and any node that sees a higher term than its own updates its term and becomes a follower. A message with a lower (stale) term is rejected.

```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: election timeout, no heartbeat
    Candidate --> Leader: votes from a majority
    Candidate --> Candidate: split vote, new timeout
    Candidate --> Follower: sees current leader or higher term
    Leader --> Follower: sees higher term
```

### Elections

The leader sends periodic heartbeats (empty AppendEntries messages). A follower that hears nothing for its **election timeout** assumes the leader is gone and:

1. Increments its term.
2. Becomes a candidate and votes for itself.
3. Sends RequestVote to every other node.

A node grants its vote if it has not already voted in this term and the candidate's log is **at least as up-to-date** as its own: the candidate's last entry has a higher term, or the same last term and an index at least as large. This **election restriction** matters for safety: a candidate missing committed entries cannot collect a majority, because a majority of nodes has those entries and will refuse.

A candidate with votes from a majority becomes leader and starts sending heartbeats. If the vote splits and nobody wins, candidates time out and try again with a higher term. Raft makes split votes rare by **randomising election timeouts**; the paper suggests choosing them from a range such as 150 to 300 ms, so one node usually times out first and wins before others start.

```anim
{
  "type": "graph",
  "title": "Raft elects a new leader",
  "nodes": [
    {"id": "s1", "label": "S1", "col": 0, "row": 0},
    {"id": "s2", "label": "S2", "col": 4, "row": 0},
    {"id": "s3", "label": "S3", "col": 2, "row": 2},
    {"id": "s4", "label": "S4", "col": 0, "row": 4},
    {"id": "s5", "label": "S5", "col": 4, "row": 4}
  ],
  "edges": [
    {"from": "s1", "to": "s3", "label": "heartbeat"},
    {"from": "s3", "to": "s2", "label": "RequestVote"},
    {"from": "s3", "to": "s4", "label": "RequestVote"},
    {"from": "s3", "to": "s5", "label": "RequestVote"}
  ],
  "frames": [
    {"active": ["s1", "s3"], "edges": [["s1", "s3"]], "status": {"s1": "leader t1", "s2": "follower", "s3": "follower", "s4": "follower", "s5": "follower"}, "caption": "S1 leads term 1 and sends heartbeats to the followers."},
    {"muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "follower", "s4": "follower", "s5": "follower"}, "caption": "S1 crashes, so the heartbeats stop."},
    {"active": ["s3"], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "candidate t2", "s4": "follower", "s5": "follower"}, "caption": "S3's randomised timeout fires first; it moves to term 2 and votes for itself."},
    {"active": ["s3", "s2", "s4", "s5"], "edges": [["s3", "s2"], ["s3", "s4"], ["s3", "s5"]], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "candidate t2", "s4": "follower", "s5": "follower"}, "caption": "S3 sends RequestVote to every other node."},
    {"active": ["s3", "s2", "s4"], "edges": [["s3", "s2"], ["s3", "s4"]], "muted": ["s1"], "status": {"s1": "crashed", "s2": "votes S3", "s3": "candidate t2", "s4": "votes S3", "s5": "follower"}, "caption": "S2 and S4 grant their votes: with its own, S3 has 3 of 5."},
    {"active": ["s3"], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "leader t2", "s4": "follower", "s5": "follower"}, "caption": "A majority makes S3 leader of term 2, and it starts heartbeats."}
  ]
}
```

Notice that S3 needs only 3 of 5 votes, so S1 and S5 play no part in the decision.

Raft's timing requirement is: broadcast time ≪ election timeout ≪ mean time between failures. Too short causes needless elections; too long slows failover. etcd, for example, defaults to a 100 ms heartbeat interval and a 1,000 ms election timeout, and its documentation explains how to tune both for higher-latency networks.

## Raft: log replication and the commit rule

### Appending entries

Clients send commands to the leader. The leader appends the command to its log with the current term, then sends AppendEntries to followers. Each AppendEntries carries the new entries plus the index and term of the entry just before them: `prevLogIndex` and `prevLogTerm`.

A follower accepts only if its own log has an entry at `prevLogIndex` with term `prevLogTerm`. If not, it rejects, and the leader retries with an earlier `prevLogIndex` until the logs match. The follower then deletes any conflicting entries after that point and appends the leader's. The leader's log always wins.

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader
    participant F1 as Follower 1
    participant F2 as Follower 2
    C->>L: set x=5
    L->>L: append at index 7, term 3
    L->>F1: AppendEntries prev=(6, term 3), entry 7
    L->>F2: AppendEntries prev=(6, term 3), entry 7
    F1-->>L: success
    L->>L: majority (L + F1) has 7, commit
    L-->>C: ok
    L->>F2: next heartbeat carries commitIndex=7
```

Notice that the leader answers once a majority, counting itself, has the entry on disk; it does not wait for the slowest follower.

### Log Matching

The consistency check gives Raft its **Log Matching property**: if two logs contain an entry with the same index and term, then those entries hold the same command, and the logs are identical in all entries up to that index. It holds because a leader creates at most one entry per index in its term, and every append is checked against the previous entry, so matching extends backwards by induction.

### The commit rule

An entry is **committed** once it is safe to apply to state machines: it will be in the log of every future leader. The rule is:

> A leader considers an entry committed when it is stored on a majority of nodes **and it is from the leader's current term**. Committing an entry also commits every entry before it.

Why the second condition? Entries from earlier terms can be on a majority and still be overwritten. A shortened version of the scenario in the Raft paper (its Figure 8), with five nodes S1 to S5:

1. Term 2: leader S1 writes entry A at index 2, copies it to S2 only, then crashes.
2. Term 3: S5 is elected (votes from S3, S4, S5, whose logs are no longer than its own), writes entry B at index 2, then crashes before copying it.
3. Term 4: S1 is elected again and copies A to S3. A is now on S1, S2, S3, a majority. **Suppose S1 treated A as committed** and then crashed.
4. Term 5: S5 can still win an election: its last entry has term 3, newer than term 2, so S2, S3 and S4 vote for it. It then overwrites index 2 with B on everyone. A, "committed", is gone.

With the real rule, S1 in term 4 does not count replicas of A. It must first get an entry of its own term 4, at index 3, onto a majority. Once that happens, a majority's last entry has term 4, so S5 (last term 3) can no longer win, and A at index 2 is committed indirectly as part of the prefix.

```anim
{
  "type": "table",
  "title": "Why old-term entries are not counted",
  "columns": ["Node", "Index 2", "Index 3"],
  "frames": [
    {"rows": [["S1", "A (t2)", "-"], ["S2", "A (t2)", "-"], ["S3", "-", "-"], ["S4", "-", "-"], ["S5", "-", "-"]], "highlight": [[0, 1], [1, 1]], "caption": "Term 2: leader S1 writes A at index 2, copies it to S2, then crashes."},
    {"rows": [["S1", "A (t2)", "-"], ["S2", "A (t2)", "-"], ["S3", "-", "-"], ["S4", "-", "-"], ["S5", "B (t3)", "-"]], "highlight": [[4, 1]], "caption": "Term 3: S5 wins with votes from S3, S4, S5, writes B, then crashes."},
    {"rows": [["S1", "A (t2)", "-"], ["S2", "A (t2)", "-"], ["S3", "A (t2)", "-"], ["S4", "-", "-"], ["S5", "B (t3)", "-"]], "highlight": [[2, 1]], "caption": "Term 4: S1 leads again and copies A to S3, a majority."},
    {"rows": [["S1", "A (t2)", "-"], ["S2", "A (t2)", "-"], ["S3", "A (t2)", "-"], ["S4", "-", "-"], ["S5", "B (t3)", "-"]], "highlight": [[0, 1], [1, 1], [2, 1]], "caption": "Counting A as committed is unsafe: S5's last term 3 could still win."},
    {"rows": [["S1", "A (t2)", "t4 entry"], ["S2", "A (t2)", "t4 entry"], ["S3", "A (t2)", "t4 entry"], ["S4", "-", "-"], ["S5", "B (t3)", "-"]], "highlight": [[0, 2], [1, 2], [2, 2]], "caption": "The real rule: S1 first puts a term 4 entry at index 3 on a majority."},
    {"rows": [["S1", "A (t2)", "t4 entry"], ["S2", "A (t2)", "t4 entry"], ["S3", "A (t2)", "t4 entry"], ["S4", "-", "-"], ["S5", "B (t3)", "-"]], "highlightRows": [0, 1, 2], "caption": "S5 can no longer win, so A commits as part of the prefix."}
  ]
}
```

Notice that A sits on a majority in step 3 yet is safe only after a term 4 entry joins it.

Together, the election restriction and the commit rule give **Leader Completeness**: every committed entry is present in the log of every later leader. From that follows **State Machine Safety**: no two nodes ever apply different commands at the same index.

### Reads

A leader that simply answers reads from its own state can serve stale data if it has been deposed and does not know yet (for example, it is on the minority side of a partition). Raft offers two fixes for linearizable reads:

- **ReadIndex:** the leader records its commit index, confirms it is still leader by getting heartbeat acknowledgements from a majority, waits until that index is applied, then answers. Costs one round of messages, no disk write.
- **Leader lease:** the leader assumes no other leader can exist until an election timeout has passed since its last successful majority heartbeat, and answers locally until then. Faster, but safe only if clock drift between nodes is bounded.

## Leases, locks and fencing tokens

### What a lease is

A **lease** is a lock with a timeout: "you hold this for 10 seconds unless you renew it". Leases solve the dead-holder problem. If the holder crashes, the lease expires and someone else can proceed. But as the opening story shows, a lease alone is not safe, because the holder cannot be sure its own lease is still valid. Between checking "I still hold the lease" and performing the write, it can pause for any length of time.

### Fencing tokens

Kleppmann's essay on distributed locking gives the fix. Every time the lock service grants the lock, it also returns a **fencing token**: a number that increases with every grant. The client sends the token with every write to the protected resource, and **the resource rejects any write with a token lower than the highest it has already seen**.

```mermaid
sequenceDiagram
    participant C1 as Client 1
    participant LS as Lock service
    participant C2 as Client 2
    participant DB as Storage
    C1->>LS: acquire
    LS-->>C1: granted, token 33
    Note over C1: long GC pause, lease expires
    C2->>LS: acquire
    LS-->>C2: granted, token 34
    C2->>DB: write with token 34
    DB-->>C2: ok, highest is now 34
    C1->>DB: write with token 33
    DB-->>C1: rejected, 33 below 34
```

Notice where safety lives: in the storage, not the client. The paused client cannot know it lost the lock, but the storage can tell. This only works if the resource checks the token, for example with a conditional write (`UPDATE ... WHERE fence_token < 34`) or a compare-and-set on a stored token.

Good token sources are values the coordination service already makes monotonic: in etcd, the revision at which the lock key was created; in ZooKeeper, the zxid or the sequence number of the lock's ephemeral sequential node.

### The Redlock debate

Kleppmann used Redlock, an algorithm for locks across several independent Redis nodes, as his example. He argued that it is unsuitable where correctness matters, for two reasons: it does not produce fencing tokens, and its safety depends on timing assumptions (bounded network delay, bounded process pauses, bounded clock drift) that real systems violate. Salvatore Sanfilippo, Redis's author, replied that the timing assumptions are reasonable in practice and that the algorithm can be used with care. Read both. The lesson that survives the debate: **if a lock protects correctness, the protected resource must enforce it**, with fencing tokens or an equivalent check. A lock used only for efficiency (to avoid doing the same work twice, where doing it twice is harmless) can be simpler.

## Coordination services and when you need consensus

### etcd and ZooKeeper

You should almost never implement consensus yourself. Use a **coordination service**:

| Feature | etcd | ZooKeeper |
|---|---|---|
| Consensus protocol | Raft | Zab (a primary-backup atomic broadcast protocol) |
| Data model | Flat key-value with revisions | Tree of znodes |
| Liveness of clients | Leases with TTL, keys attached to a lease | Sessions; ephemeral nodes vanish when the session ends |
| Change notification | Watches on keys or prefixes | Watches on znodes |
| Writes | Linearizable | Linearizable |
| Reads by default | Linearizable (serializable reads optional) | From the connected server, may be stale; `sync` first for fresher reads |

Typical uses: leader election, locks with fencing, service discovery and small, critical configuration. They are **not** general databases: every write goes through the leader and a majority, and they are designed for small data sets, not high-volume application traffic.

Leader election with etcd, in outline: each candidate creates a lease and tries to create the key `/election/scheduler` attached to it, only if the key does not exist (a transaction comparing create revision to 0). The winner keeps renewing its lease. Others watch the key. If the leader dies, its lease expires, the key is deleted, watchers try again. The creation revision is the fencing token.

### Do you need consensus?

Consensus is needed when nodes must agree on **one** answer and acting on two would break an invariant:

- Choosing a single leader for a partition, shard or job.
- Uniqueness: one owner of a username, one holder of a seat.
- Linearizable compare-and-set and atomic commit decisions.
- Cluster membership and configuration that everyone must read the same way.

It is not needed, and only adds latency and failure modes, when:

- The work is idempotent, so running it twice is harmless; a simple lease to save effort is enough.
- Updates commute, like counters or sets, and can be merged later (CRDTs).
- A single database already provides the guarantee, for example a unique index or a row lock.

## Worked example

A platform runs a scheduler that must have exactly one active instance. It uses a 5-node etcd cluster spread across 3 availability zones (2 + 2 + 1). Assumptions (illustrative): RTT within a zone 0.3 ms, across zones 1.5 ms; disk fsync 2 ms on the coordination nodes; etcd heartbeat 100 ms, election timeout 1,000 ms.

**Step 1: write latency.** A write needs the leader's fsync and an acknowledgement from 2 followers (3 of 5 with the leader). If the leader's zone partner is one of them, the slower of the 2 is cross-zone: about 1.5 ms RTT + 2 ms fsync, with the leader's own fsync in parallel. Expect roughly 4 to 5 ms per write. Lease renewals every few seconds from a handful of schedulers are a trivial load.

**Step 2: failure tolerance.** Losing any one zone removes at most 2 nodes; 3 remain, still a majority. Losing 3 nodes, for example one whole zone plus one other node, stops all writes. That is the safe outcome: no new leader can be elected without a majority.

**Step 3: etcd leader failover.** The etcd leader crashes. Followers notice after the election timeout, 1,000 ms (randomised upward a little). One election round takes a few ms. So writes are unavailable for roughly 1 to 2 s. Linearizable reads also pause; serializable reads keep working but may be stale.

**Step 4: scheduler leadership.** Each scheduler instance holds a lease with a TTL of 10 s, renewed every 3 s. If the active scheduler crashes, its key disappears within 10 s and a standby takes over, receiving a higher creation revision, say 9,812 instead of 9,640.

**Step 5: fencing the work.** The scheduler writes job state to a database table. Each write includes the token: `UPDATE jobs SET ..., fence = 9812 WHERE id = ? AND fence <= 9812`. The old scheduler, waking from a 40 s pause with token 9,640, has its writes rejected (zero rows updated) and exits when it sees that. The billing charge itself is protected by an idempotency key derived from the job run (lesson 16), so even an external side effect that slipped through before the takeover cannot be applied twice.

```anim
{
  "type": "sequence",
  "title": "A paused scheduler is fenced off",
  "participants": ["Old scheduler", "etcd", "New scheduler", "Jobs DB"],
  "messages": [
    {"from": "Old scheduler", "to": "Old scheduler", "label": "40 s pause, token 9,640", "caption": "The active scheduler, holding token 9,640, freezes in a 40 s pause."},
    {"from": "etcd", "to": "etcd", "label": "lease expires after 10 s", "caption": "Its lease is not renewed, so the key disappears within 10 s."},
    {"from": "New scheduler", "to": "etcd", "label": "create election key", "caption": "A standby creates the key."},
    {"from": "etcd", "to": "New scheduler", "label": "revision 9,812", "caption": "The creation revision, 9,812, becomes its fencing token."},
    {"from": "New scheduler", "to": "Jobs DB", "label": "UPDATE ... fence = 9812", "caption": "The new scheduler writes job state with token 9,812."},
    {"from": "Old scheduler", "to": "Jobs DB", "label": "UPDATE ... fence = 9640", "caption": "The old scheduler wakes and writes with its stale token."},
    {"from": "Jobs DB", "to": "Old scheduler", "label": "0 rows updated", "caption": "The condition fails, so zero rows change and the old instance exits."}
  ]
}
```

Notice that the database, not the paused scheduler, decides which writes count.

**Result.** At most 10 s without an active scheduler after a crash, never two schedulers able to change job state, and a coordination cluster that survives a full zone outage.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Consensus group (Raft via etcd, ZooKeeper) | Linearizable decisions, survives f of 2f+1 failures | Majority round trip plus fsync per write; minority side stops | Leader election, locks, config, membership |
| Lease without fencing | Easy, avoids most duplicate work | Unsafe under pauses, clock jumps, delays | Duplicate work is harmless (efficiency lock) |
| Lease with fencing tokens | Safe even when the holder is paused | Resource must check tokens | The lock protects correctness |
| No coordination (idempotency, CRDTs) | No coordination latency, always available | Only for commutative or repeatable work | The operations can be merged or repeated |

Failure modes:

- **Split brain.** Two leaders act at once, usually because leadership relied on timeouts or a non-majority decision. Use majority-based election plus fencing.
- **Election storms.** Election timeouts too close to network or disk latency cause repeated elections and no progress. Keep the timeout well above round trip plus fsync.
- **Slow disk on the leader.** Every write waits on fsync, so one slow disk slows the whole cluster. Use fast dedicated disks for coordination nodes.

## Common mistakes

- **Running consensus on an even number of nodes:** 4 nodes tolerate 1 failure like 3, with more write latency. Use 3 or 5, occasionally 7.
- **Trusting a lease without fencing for correctness:** a paused holder keeps writing after expiry. Pass a monotonic token and have the resource reject stale ones.
- **Reading from a Raft leader without a check:** a deposed leader serves stale data. Use ReadIndex or a lease read with bounded clock drift.
- **Implementing your own consensus:** the edge cases (the commit rule, membership changes, disk failures) take years to get right. Use etcd, ZooKeeper or a database that embeds a proven implementation.
- **Using consensus where it is not needed:** idempotent or commutative work pays majority latency for nothing. Ask whether two nodes acting at once would actually break an invariant.

## In an interview

Consensus appears whenever a design needs "exactly one": one leader per shard, one scheduler, one owner of a resource. A strong answer says the coordination comes from a consensus-backed service such as etcd or ZooKeeper, explains majorities (2f + 1 nodes tolerate f failures), describes how failover works and how long it takes, and adds fencing tokens wherever a lock protects correctness.

Likely follow-ups:

- **"What happens if the network partitions your 5-node cluster 3 and 2?"** The 3-node side can elect a leader and keep committing. The 2-node side cannot reach a majority, so it stops accepting writes, and a former leader there cannot commit anything.
- **"Why can't you commit an old-term entry once it's on a majority?"** A node with a newer-term last entry can still win an election and overwrite it. The leader only counts replicas for current-term entries; older ones are committed with them.
- **"Is a Redis lock with a TTL safe?"** For efficiency, often yes. For correctness, not without fencing: the holder can pause past the TTL. Add a fencing token checked by the resource.

## Practice

1. A 5-node Raft cluster has a leader in term 7. A partition separates the leader and one follower from the other 3 nodes. What happens on each side, and what happens when the partition heals?

> [!TIP]
> **Answer:** The old leader keeps sending AppendEntries but can only reach 1 follower, so it cannot commit new entries; clients see timeouts. The 3-node side times out, elects a leader in term 8, and commits normally. When the partition heals, the old leader sees term 8, steps down to follower, and its uncommitted term-7 entries are overwritten by the new leader's log.

2. A lock service issues tokens 101, 102, 103 in that order. The storage has accepted writes with token 102. A write arrives with token 101, then one with 103. What does the storage do?

> [!TIP]
> **Answer:** It rejects the write with 101 because it is below the highest seen (102), and accepts 103, updating the highest seen to 103.

## Recap

- Consensus makes nodes agree on one value per log position; majorities of 2f + 1 nodes tolerate f failures because any two majorities overlap.
- Safety always holds; liveness needs timing to behave (FLP).
- Raft: terms order leadership; randomised election timeouts; a vote only for candidates whose log is at least as up-to-date.
- Log Matching: same index and term means identical prefixes, enforced by the prevLogIndex/prevLogTerm check.
- Commit only current-term entries counted on a majority; earlier ones commit with them.
- Leases expire; fencing tokens make expiry safe by letting the resource reject stale holders.
- Use etcd or ZooKeeper for small, critical coordination, and skip consensus when work is idempotent or commutative.

## Further reading

- [In Search of an Understandable Consensus Algorithm (Raft paper)](https://raft.github.io/raft.pdf): elections, log replication, the commit rule and its Figure 8, membership changes, linearizable reads.
- [The Raft Consensus Algorithm site](https://raft.github.io/): an interactive visualisation and a list of implementations.
- [How to do distributed locking (Kleppmann)](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html): leases, process pauses and fencing tokens, with Redlock as the case study.
- [Is Redlock safe? (Sanfilippo)](http://antirez.com/news/101): the Redis author's reply; read it alongside Kleppmann's essay.
- [ZooKeeper (Hunt et al., 2010)](https://www.usenix.org/legacy/event/atc10/tech/full_papers/Hunt.pdf): the design of a coordination kernel and recipes for locks and leader election.
- [etcd documentation](https://etcd.io/docs/): leases, watches, transactions and tuning guidance for heartbeat and election timeouts.
