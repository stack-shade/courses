---
title: "Consensus and coordination"
subtitle: "Module 4: Distributed systems"
---

<!-- layout: title -->
# Consensus and coordination
Raft, leader election, leases and fencing tokens.

???
This lesson is about getting machines to agree on one answer, such as who the leader is, when any of them can pause or vanish. We will walk through Raft, then make locks safe with fencing tokens.

---

<!-- layout: numbers -->
# A lock that let two jobs run
- **30 s** lock expiry in a cache
- **40 s** garbage-collection pause on the holder
- **2** billing jobs charging the same customers

???
The holder paused longer than its lock lasted. Another instance took the lock. When the first woke up, it had no idea time had passed and kept charging. Any lock that relies on timing alone can fail this way.

---

<!-- layout: diagram -->
# Replicated state machine
```mermaid
flowchart LR
    C[Client] --> L[Leader]
    L --> F1[Follower]
    L --> F2[Follower]
    L --> SM["Apply committed log in order"]
```
Same commands, same order, same state on every node.

???
Consensus algorithms agree on the entry at each position of a log. Every node applies committed entries in order to a deterministic state machine. That is how several machines act like one reliable one.

---

<!-- layout: numbers -->
# Majorities overlap
- **3 nodes** tolerate **1** failure
- **4 nodes** still tolerate only **1**
- **5 nodes** tolerate **2**
- **2f + 1** nodes tolerate **f**

???
Any two majorities share at least one node, so two conflicting decisions cannot both win. Even sizes buy nothing: four nodes need three acknowledgements but still survive only one failure.

---

<!-- layout: statement -->
# Safety always, liveness when timing behaves
FLP: no deterministic algorithm guarantees termination in a fully asynchronous network.

???
Practical consensus never decides two different things, no matter how the network behaves. It only makes progress when messages arrive in reasonable time so that timeouts work. Raft is built exactly this way.

---

<!-- layout: diagram -->
# Raft roles and terms
```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: election timeout
    Candidate --> Leader: majority of votes
    Candidate --> Follower: higher term seen
    Leader --> Follower: higher term seen
```

???
Terms are numbered and each has at most one leader. Every message carries a term; seeing a higher term makes a node step down. A follower that misses heartbeats becomes a candidate and asks for votes.

---

<!-- layout: anim -->
# A Raft election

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
    {"active": ["s1", "s3"], "edges": [["s1", "s3"]], "status": {"s1": "leader t1"}, "caption": "S1 leads term 1 and sends heartbeats."},
    {"active": ["s3"], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "candidate t2", "s4": "follower", "s5": "follower"}, "caption": "S1 crashes; S3 times out first and becomes a candidate in term 2."},
    {"active": ["s3", "s2", "s4", "s5"], "edges": [["s3", "s2"], ["s3", "s4"], ["s3", "s5"]], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "candidate t2", "s4": "follower", "s5": "follower"}, "caption": "S3 sends RequestVote to every other node."},
    {"active": ["s3", "s2", "s4"], "edges": [["s3", "s2"], ["s3", "s4"]], "muted": ["s1"], "status": {"s1": "crashed", "s2": "votes S3", "s3": "candidate t2", "s4": "votes S3", "s5": "follower"}, "caption": "S2 and S4 grant their votes: with its own, S3 has 3 of 5."},
    {"active": ["s3"], "muted": ["s1"], "status": {"s1": "crashed", "s2": "follower", "s3": "leader t2", "s4": "follower", "s5": "follower"}, "caption": "A majority makes S3 leader of term 2, and it starts heartbeats."}
  ]
}
```

Randomised timeouts let one candidate start first and win cleanly.

???
S1 leads and sends heartbeats, until it crashes. S3's randomised timeout fires first, so it moves to term two, votes for itself and asks the others for votes. S2 and S4 grant them because S3's log is at least as up-to-date as theirs. Three of five is a majority, so S3 becomes leader.

---

<!-- layout: diagram -->
# Log replication
```mermaid
sequenceDiagram
    participant L as Leader
    participant F1 as Follower 1
    participant F2 as Follower 2
    L->>F1: AppendEntries prev=(6, t3), entry 7
    L->>F2: AppendEntries prev=(6, t3), entry 7
    F1-->>L: ok
    Note over L: 2 of 3 have entry 7, commit
```

???
Each append carries the index and term of the previous entry. A follower accepts only if it has that entry, otherwise the leader backs up and retries. The leader commits once a majority, counting itself, has the entry.

---

<!-- layout: statement -->
# Log Matching: same index and same term means identical logs up to there
Enforced by the prevLogIndex and prevLogTerm check on every append.

???
A leader creates at most one entry per index in its term, and each append is checked against the one before it. So agreement at one position implies agreement on the whole prefix.

---

<!-- layout: bullets -->
# The commit rule
- Commit when on a majority **and** from the current term
- Earlier entries commit together with it
- Old-term entries on a majority can still be overwritten
- This plus the vote rule gives Leader Completeness

???
This is the subtle part, shown in the Raft paper's Figure 8. A node whose last entry has a newer term can still win an election and overwrite an old-term entry that sits on a majority. Committing a current-term entry first closes that door.

---

<!-- layout: compare -->
# Linearizable reads from Raft
## ReadIndex
- Confirm leadership with a majority heartbeat
- Wait until commit index is applied
- No disk write, one round trip
## Leader lease
- Answer locally until lease expires
- No round trip
- Safe only with bounded clock drift

???
A deposed leader that answers from local state can return stale data. ReadIndex checks leadership first. A lease read skips that, but relies on clocks, which the last lesson taught us to distrust.

---

<!-- layout: section -->
# Leases and fencing tokens
Making locks safe when the holder does not know it lost.

???
Now back to the billing job. Leases solve the dead holder problem but not the paused holder problem. Fencing does.

---

<!-- layout: diagram -->
# Fencing tokens
```mermaid
sequenceDiagram
    participant C1 as Client 1
    participant C2 as Client 2
    participant DB as Storage
    Note over C1: token 33, then long pause
    C2->>DB: write, token 34
    DB-->>C2: ok
    C1->>DB: write, token 33
    DB-->>C1: rejected, 33 below 34
```

???
Each lock grant returns a number that only goes up. The storage remembers the highest token it accepted and rejects anything lower. The paused client cannot know it lost the lock, but the storage can.

---

<!-- layout: bullets -->
# The Redlock debate
- Kleppmann: no fencing tokens, relies on timing assumptions
- Sanfilippo: timing assumptions are reasonable in practice
- Lesson: if the lock protects **correctness**, the resource must check it
- Efficiency-only locks can be simpler

???
Read both sides. Whatever you conclude about Redlock, the durable principle is that safety must be enforced where the data lives, with a token check or conditional write.

---

<!-- layout: compare -->
# etcd versus ZooKeeper
## etcd
- Raft, flat keys with revisions
- Leases with TTL, watches
- Linearizable reads by default
## ZooKeeper
- Zab, tree of znodes
- Sessions and ephemeral nodes, watches
- Reads may be stale; `sync` first

???
Both give linearizable writes, liveness tracking and change notifications. Use them for leader election, locks, membership and small critical config, never as a general database.

---

<!-- layout: numbers -->
# Worked example: one active scheduler
- **4–5 ms** per write on 5 nodes across 3 zones
- **1–2 s** etcd write pause after leader crash
- **10 s** lease TTL, renewed every 3 s
- **9,640 → 9,812** fencing token after takeover

???
The cluster survives a full zone loss. If the scheduler dies, a standby takes over within ten seconds with a higher token, and any write from the old instance is rejected by the database.

---

<!-- layout: anim -->
# The takeover, message by message

```anim
{
  "type": "sequence",
  "title": "Fencing the old scheduler",
  "participants": ["Old scheduler", "etcd", "New scheduler", "Jobs DB"],
  "messages": [
    {"from": "Old scheduler", "to": "Old scheduler", "label": "40 s pause, token 9,640", "caption": "The scheduler with token 9,640 pauses."},
    {"from": "New scheduler", "to": "etcd", "label": "create key after lease expiry", "caption": "After the 10 s lease expires, a standby takes the key."},
    {"from": "etcd", "to": "New scheduler", "label": "revision 9,812", "caption": "Its token is the higher revision, 9,812."},
    {"from": "Old scheduler", "to": "Jobs DB", "label": "UPDATE ... fence = 9640", "caption": "The old scheduler wakes and writes."},
    {"from": "Jobs DB", "to": "Old scheduler", "label": "0 rows updated", "caption": "Its stale token updates zero rows."}
  ]
}
```

The database enforces the lock, not the scheduler.

???
The active scheduler pauses while holding token nine thousand six hundred and forty. Its lease expires after ten seconds, and a standby creates the key at revision nine thousand eight hundred and twelve. When the old scheduler wakes and writes, the conditional update matches zero rows, so it exits.

---

<!-- layout: bullets -->
# Do you need consensus?
- Yes: one leader, uniqueness, compare-and-set, membership
- No: idempotent work, mergeable counters and sets
- No: one database already enforces the invariant
- Never implement it yourself

???
Consensus costs a majority round trip and stops on the minority side. Only pay that when two nodes acting at once would break an invariant, and then use a proven service.

---

<!-- layout: quiz -->
# A 5-node cluster splits 3 and 2. What happens?
- Both sides elect leaders and accept writes
- The 3-node side elects a leader and commits; the 2-node side stops (correct)
- The whole cluster stops
- The 2-node side keeps the old leader and commits

???
Only the side with a majority can elect a leader and commit. The old leader on the small side cannot reach three nodes, so its writes never commit, and it steps down when it sees the higher term.

---

<!-- layout: recap -->
# Recap
- Majorities of 2f + 1 tolerate f failures
- Raft: terms, randomised elections, up-to-date vote check
- Log Matching via prevLogIndex and prevLogTerm
- Commit current-term entries on a majority
- Leases expire; fencing tokens make expiry safe

???
Consensus gives you one answer that survives failures, at the cost of majority latency. Next lesson we go beyond one group and coordinate work across services with transactions, sagas and event pipelines.
