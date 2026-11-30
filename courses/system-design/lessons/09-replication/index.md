---
title: "Replication"
slug: "09-replication"
number: 9
module: "data"
summary: "Leader-follower, multi-leader and leaderless replication, replication lag and the anomalies it causes."
objectives:
  - "Compare synchronous and asynchronous replication"
  - "Handle read-your-writes and monotonic-read problems"
  - "Reason about quorums and failover risks"
prerequisites: ["07-transactions-and-isolation", "08-storage-engines-and-indexes"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Dynamo: Amazon's Highly Available Key-value Store (DeCandia et al., SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "PostgreSQL documentation: High availability, load balancing, and replication"
    url: "https://www.postgresql.org/docs/current/high-availability.html"
  - title: "PostgreSQL documentation: Replication settings"
    url: "https://www.postgresql.org/docs/current/runtime-config-replication.html"
  - title: "MySQL reference manual: Semisynchronous replication"
    url: "https://dev.mysql.com/doc/refman/8.4/en/replication-semisync.html"
  - title: "Apache Cassandra documentation: Dynamo architecture"
    url: "https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html"
---

## Why this matters

An online shop runs one primary database and two read replicas. Reads go to the replicas, writes go to the primary, and the primary ships its changes to the replicas asynchronously. On a normal day the replicas are 20 to 50 ms behind. Then three things happen in one week (an illustrative but very common pattern):

1. A customer changes their delivery address, the page reloads, and the old address is still shown. The reload hit a replica 400 ms behind. The customer changes it again, then calls support.
2. A customer refreshes their order list twice. The first refresh shows a new order; the second, served by a different replica that is further behind, does not. The order seems to vanish.
3. The primary's host fails during a sale. The failover tool promotes a replica that was 1.5 s behind. At 2,000 writes per second, about 3,000 committed writes, including paid orders, never reached the new primary.

None of this is a database bug; each is documented asynchronous-replication behaviour. Replication buys read capacity, fault tolerance and geographic reach, at the price of a second copy of the truth that is always a little behind. This lesson covers the main designs, the anomalies lag causes, and how to choose guarantees per operation instead of hoping lag stays small.

## Mental model

Replication is a leader writing a diary and followers copying it. The leader decides the order of every change and records it in its log. Each follower replays the log in the same order, so it passes through exactly the same states, just later.

```mermaid
flowchart LR
    C["Client writes"] --> L["Leader"]
    L --> LOG["Ordered change log"]
    LOG --> F1["Follower 1"]
    LOG --> F2["Follower 2"]
    R1["Client reads"] --> F1
    R2["Client reads"] --> F2
```

Two questions describe any replication scheme:

- **Who accepts writes?** One leader, several leaders, or any replica (leaderless).
- **When is a write acknowledged?** After the leader alone has it (asynchronous), after some followers have it (synchronous or semi-synchronous), or after a quorum of replicas has it.

Every guarantee and anomaly below follows from those two answers. A follower being behind is the normal state, not an error.

## Leader-follower replication

### How changes flow

All writes go to one node, which ships either its physical log (the write-ahead log from lesson 08, replayed byte for byte) or a logical log of row changes. Physical replication is exact but ties followers to the same engine version. Logical replication allows different versions or table subsets, and underpins change data capture (lesson 20).

### Synchronous versus asynchronous

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Leader
    participant S as Sync follower
    participant A as Async follower
    C->>L: COMMIT
    L->>S: ship log record
    S-->>L: flushed
    L-->>C: committed
    L->>A: ship log record later
```

Notice the acknowledgement order. The client hears "committed" only after the synchronous follower confirms, so that commit exists on two machines. The asynchronous follower receives it whenever it can.

| Mode | Commit waits for | Data loss if leader dies | Latency cost | Availability cost |
|---|---|---|---|---|
| Asynchronous | Leader's own log flush | Whatever the followers had not received, often milliseconds to seconds of writes | None | None |
| Synchronous to one named follower | Leader and that follower | None for acknowledged commits | One round trip to that follower per commit | Writes stall if that follower is down |
| Quorum-synchronous, for example "any 1 of 2" | Leader and the fastest of several followers | None for acknowledged commits | Round trip to the fastest follower | Writes continue if one follower is down |
| Semi-synchronous (MySQL) | Leader and at least one follower's receipt of the change | Small window; falls back to async after a timeout | One round trip | Falls back to async rather than stalling |

PostgreSQL expresses this with `synchronous_standby_names` (for example `ANY 1 (replica_a, replica_b)`) and with `synchronous_commit`, which controls how far the follower must get before the commit returns: `remote_write` (received and written to the follower's OS), `on` (flushed to the follower's disk), or `remote_apply` (replayed, so it is visible to reads on that follower).

The latency cost depends on distance. Between availability zones in one region a round trip is typically around a millisecond; between continents it is tens to over a hundred milliseconds. That is why most systems run synchronous replication within a region and asynchronous replication across regions.

## Replication lag and the anomalies it causes

With asynchronous followers, a read from a follower can return data that is seconds old, or older under load, or when a follower is busy replaying a long transaction. Three anomalies appear most often. Each has a precise name and a standard fix.

### Read-your-writes

A user writes, then reads from a follower that has not yet applied the write, and their own change appears to be missing.

```mermaid
sequenceDiagram
    participant U as User
    participant L as Leader
    participant F as Follower
    U->>L: update address
    L-->>U: ok, commit position 9120
    L->>F: replicate (arrives later)
    U->>F: read address
    F-->>U: old address
```

Fixes, from simplest to most precise:

- **Read your own data from the leader.** For example, profile pages read from the leader when the viewer is the owner. Simple, but loads the leader.
- **Read from the leader for a short window after a write.** Remember the time of the user's last write (in a cookie or session) and route their reads to the leader for, say, 5 s. Cheap, but the window is a guess about lag.
- **Carry a position token.** The leader returns the commit position (in PostgreSQL, a WAL log sequence number, or LSN). The client sends it with the next read, and the read goes to a follower whose replayed position is at least that token, or waits briefly until it is. PostgreSQL exposes a follower's replayed position through `pg_last_wal_replay_lsn()`. This is exact and keeps reads on followers.

```anim
{
  "type": "sequence",
  "title": "Read-your-writes with a position token",
  "participants": ["User", "Leader", "Follower"],
  "messages": [
    { "from": "User", "to": "Leader", "label": "update address", "caption": "The write goes to the leader." },
    { "from": "Leader", "to": "User", "label": "ok, token LSN 9120", "caption": "The leader returns the commit position with the reply." },
    { "from": "User", "to": "Follower", "label": "read address, token 9120", "caption": "The next read carries the token to a follower." },
    { "from": "Follower", "to": "Follower", "label": "replayed 9100 < 9120: wait", "caption": "The follower has not replayed that far, so it waits briefly." },
    { "from": "Leader", "to": "Follower", "label": "log records up to 9120", "caption": "Replication delivers the missing log records." },
    { "from": "Follower", "to": "User", "label": "new address", "caption": "Replayed past 9120, the follower returns the user's own change." }
  ]
}
```

Notice that the read stays on the follower: the token turns a guess about lag into an exact check.

### Monotonic reads

A user reads twice, from two followers at different lags, and sees time go backwards: data present on the first read is gone on the second. This is the "vanishing order" in the opening story.

Fix: make each user's reads stick to one follower, for example by hashing the user ID to a follower, and fail over to another only when that follower is unhealthy. A position token also works: never serve a read from a position older than one the user has already seen.

### Consistent prefix

A reader sees an effect before its cause, for example a reply before the message it answers. In single-leader replication this cannot happen within one partition, because followers apply the log in order. It does appear when related data lives in different partitions that replicate independently (lesson 10). Fix: keep causally related writes in the same partition, or track causal dependencies explicitly (lesson 17).

| Anomaly | What the user sees | Standard fix |
|---|---|---|
| Read-your-writes violation | Their own change is missing | Read from leader for own data, or position token |
| Monotonic reads violation | Data appears, then disappears | Sticky follower per user, or position token |
| Consistent prefix violation | An answer before its question | Same partition for related writes, or causal tracking |

These are session guarantees: they promise something to one client about its own view, which is much cheaper than making every read globally up to date.

## Multi-leader and leaderless replication

### Multi-leader

In multi-leader replication, several nodes accept writes, typically one leader per region, and each forwards its changes to the others. Writes are fast and local in every region, and each region keeps working if the link between regions fails.

The price is **write conflicts**. If two regions change the same record concurrently, both changes are accepted locally, and the system discovers the conflict only when they exchange logs. Common resolutions:

- **Last write wins (LWW)** by timestamp. Simple, but it silently discards one write, and with clock skew the "last" one may be the earlier change.
- **Merge functions** in the application, for example a union of two shopping-cart edits.
- **CRDTs** (conflict-free replicated data types): counters, sets and maps designed so that concurrent updates always merge to the same result on every replica.
- **Conflict avoidance**: route all writes for a given record to one "home" leader, so concurrent writes to the same record cannot happen in normal operation. This is the most common choice in practice.

### Leaderless

In leaderless replication, popularised by the Dynamo paper, the client (or a coordinator node acting for it) sends each write to all N replicas of a key and each read to several replicas. Correctness comes from overlapping quorums.

```mermaid
flowchart LR
    C["Coordinator"] -->|"write v2"| R1["Replica 1: v2"]
    C -->|"write v2"| R2["Replica 2: v2"]
    C -.->|"write lost"| R3["Replica 3: v1"]
    Q["Read with R = 2"] --> R2
    Q --> R3
    Q -->|"newest wins, repair R3"| OUT["Return v2"]
```

With N = 3, a write is acknowledged when W = 2 replicas confirm it. A read asks R = 2 replicas. Because W + R = 4 > N = 3, every read set overlaps every write set in at least one replica, so the read sees v2 and returns it. Notice the repair: the coordinator writes v2 back to replica 3, which is called **read repair**. A background **anti-entropy** process compares replicas, typically with Merkle trees (hash trees over key ranges), to fix keys that are never read.

```anim
{
  "type": "array",
  "title": "N = 3, W = 2, R = 2 with one lost write",
  "frames": [
    { "values": ["v1", "v1", "v1"], "caption": "All three replicas of the key hold v1." },
    { "values": ["v2", "v2", "v1"], "highlight": [0, 1], "muted": [2], "caption": "The write of v2 reaches replicas 1 and 2; the copy to replica 3 is lost." },
    { "values": ["v2", "v2", "v1"], "done": [0, 1], "muted": [2], "caption": "Two confirmations meet W = 2, so the write is acknowledged." },
    { "values": ["v2", "v2", "v1"], "pointers": { "read": 1, "read 2": 2 }, "highlight": [1, 2], "caption": "A read asks R = 2 replicas: replica 2 says v2, replica 3 says v1." },
    { "values": ["v2", "v2", "v1"], "pointers": { "read": 1 }, "done": [1], "highlight": [2], "caption": "The sets overlap at replica 2, so the read returns the newer v2." },
    { "values": ["v2", "v2", "v2"], "done": [0, 1, 2], "caption": "Read repair writes v2 back to replica 3." }
  ]
}
```

Notice that the read touched the one stale replica and still answered correctly, because W + R = 4 > N = 3 forced an overlap.

| N, W, R | Reads see latest write? | Writes survive | Reads survive |
|---|---|---|---|
| 3, 2, 2 | Yes, W + R > N | 1 replica down | 1 replica down |
| 3, 3, 1 | Yes | No replica down | 2 replicas down |
| 3, 1, 1 | No, stale reads possible | 2 replicas down | 2 replicas down |
| 5, 3, 3 | Yes | 2 replicas down | 2 replicas down |

Quorums are weaker than they look. **Sloppy quorums** (with hinted handoff) let writes land on substitute nodes when the designated replicas are unreachable, so W + R > N no longer guarantees overlap. Concurrent writes still need conflict resolution, often LWW. A write that reached fewer than W replicas is reported as failed but not rolled back, so later reads may or may not see it. Quorum systems give "probably the latest value", not linearizability (lesson 18), unless the system adds more machinery.

## Failover

When a leader fails, a follower must be promoted. Each step has a known failure mode.

```mermaid
stateDiagram-v2
    [*] --> Healthy
    Healthy --> Suspected: heartbeats missed
    Suspected --> Healthy: heartbeats resume
    Suspected --> Electing: timeout expires
    Electing --> Promoted: most up-to-date follower chosen
    Promoted --> Fencing: old leader blocked from writing
    Fencing --> Healthy: clients and followers repointed
```

- **Detection.** Failure is declared when heartbeats stop for a timeout. Too short, and a slow network or a long pause triggers needless failovers; too long, and writes are down for the whole timeout. Values of 10 to 30 s are common.
- **Choosing the new leader.** Pick the follower with the most of the log. With asynchronous replication, whatever it did not receive is lost: lost writes ≈ write rate × lag at failure time. If those writes had side effects elsewhere (an email sent, a primary key handed out and cached), the system can end up inconsistent.
- **Split brain.** If the old leader is alive but was only cut off, two nodes may both accept writes. The defence is **fencing**: make sure the old leader cannot write once a new one exists, for example by revoking its storage access, cutting it off from clients, or by having every write carry an epoch number that the storage layer checks (lessons 19 and 23).
- **Rejoining.** The old leader may hold writes the new leader never saw. It must discard them and resync from the new leader before rejoining (PostgreSQL provides `pg_rewind` for this).

```anim
{
  "type": "bars",
  "title": "Acknowledged writes lost at failover",
  "unit": "writes",
  "frames": [
    { "bars": [{ "label": "Shop, async", "value": 3000 }], "highlight": ["Shop, async"], "caption": "The shop: 2,000 writes/s times 1.5 s of lag is about 3,000 lost writes." },
    { "bars": [{ "label": "Shop, async", "value": 3000 }, { "label": "Ledger, async", "value": 800 }], "highlight": ["Ledger, async"], "caption": "The ledger with async followers: 4,000/s times 200 ms is 800." },
    { "bars": [{ "label": "Shop, async", "value": 3000 }, { "label": "Ledger, async", "value": 800 }, { "label": "Ledger, quorum", "value": 0 }], "highlight": ["Ledger, quorum"], "caption": "With quorum-synchronous followers, a promoted follower has every acknowledged commit." }
  ]
}
```

Notice that the loss is write rate times lag, so only removing the lag from the commit path drives it to zero.

Consensus protocols such as Raft (lesson 19) solve election and fencing together, which is why many modern databases build replication on top of them.

## Worked example

**Scenario.** A payments ledger service on a relational database. Requirements: no acknowledged payment may be lost if one machine or one availability zone fails; p99 write latency under 30 ms; 4,000 writes/s at peak; 40,000 reads/s, of which "show my latest payment" right after paying is about 10%. Three availability zones in one region; a second region for disaster recovery. Numbers are illustrative.

**Step 1: what does asynchronous replication risk?** Suppose p99 replica lag is 200 ms. A failover at peak could lose up to 4,000 × 0.2 s = 800 acknowledged payments. That violates the requirement, so in-region replication must be synchronous.

**Step 2: which synchronous mode?** One leader in zone A, followers in zones B and C, with `synchronous_standby_names = 'ANY 1 (zone_b, zone_c)'` and `synchronous_commit = on`. Each commit waits for the faster of B and C to flush. With an inter-zone round trip of about 1 ms and a follower flush of about 0.5 ms (assumptions), each commit gains roughly 1.5 to 2 ms. Group commit keeps throughput up: if 20 commits share each flush, 4,000 commits/s needs only about 200 flush rounds per second. Writes keep flowing if one follower is down. If both are down, commits stall, which is the correct behaviour for a ledger.

**Step 3: cross-region.** A synchronous follower 70 ms away would add at least 70 ms per commit and break the 30 ms target, so the disaster-recovery region gets an asynchronous follower. The team states the consequence: a full-region loss could lose the last seconds of payments, so that is the recovery point objective (lesson 23), backed by cross-region lag monitoring.

**Step 4: reads.** 40,000 reads/s are spread across the in-region followers. The 10% "latest payment" reads (4,000/s) use a position token: the write returns its commit LSN, and the read waits until the follower has replayed past it. With in-region lag usually under 10 ms, most token reads are served immediately; a read that waits more than 50 ms falls back to the leader. That limits extra leader load to the rare slow cases instead of sending all 4,000 reads/s there.

**Step 5: failover.** A coordination service (lesson 19) holds a lease for the leader role. On leader failure, the lease expires after 10 s, the synchronous follower with the most log is promoted, and the old leader is fenced. Because every acknowledged commit was on at least one follower, the promoted node has it. Expected write unavailability during failover is roughly the detection timeout plus promotion, about 10 to 20 s.

**Step 6: would leaderless help?** A ledger needs a single order of debits per account and no conflict resolution on money. Leaderless replication with LWW could drop a debit. Leader-based replication is the right fit.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Single leader, async followers | Fast writes, simple, read scaling | Lag anomalies; lost writes on failover | Losing the last seconds on failover is acceptable |
| Single leader, quorum-sync followers | No acknowledged-write loss on one failure | Extra round trip per commit; stalls if quorum lost | Money, orders, anything that must not vanish |
| Multi-leader, one per region | Local writes everywhere, region independence | Conflicts, complex resolution, hard invariants | Users write mostly to their own data, region outages must not stop writes |
| Leaderless quorums | High write availability, no failover step | Stale reads possible, LWW data loss, repair machinery | High-volume key-value data that tolerates eventual consistency |
| Reads from followers | Scales reads cheaply | Stale reads unless session guarantees are added | Most reads tolerate small lag, or use tokens |

Failure modes:

- **Lag spikes:** a long query on a follower, a bulk load or a slow disk pushes lag from milliseconds to minutes.
- **Lost writes on async failover:** acknowledged writes the follower never received are gone.
- **Split brain:** two leaders accept writes after a partition, and data diverges.
- **Flapping failover:** a tight timeout triggers repeated failovers during a transient slowdown.
- **Silent LWW loss:** concurrent updates resolved by timestamp drop one write without any error.

## Common mistakes

- **Treating followers as up to date:** users see their own writes disappear. Add read-your-writes and monotonic-read guarantees where users notice.
- **Using async replication for data that must not be lost:** failover discards acknowledged writes. Use quorum-synchronous replication in-region for critical data.
- **Making a remote-region follower synchronous:** every commit pays the cross-region round trip. Keep synchronous replication within a region and accept a stated recovery point for regional loss.
- **Assuming W + R > N means strong consistency:** sloppy quorums, failed partial writes and LWW break that. Treat quorum reads as "usually latest" unless the store documents stronger guarantees.
- **Failover without fencing:** an old leader that comes back keeps writing. Fence by epoch, lease or storage revocation before promoting.

## In an interview

Replication appears as soon as you say "read replicas" or "high availability", followed by "what if the leader dies?" and "can users see stale data?". A strong answer:

1. States the topology (one leader, followers in other zones) and the acknowledgement mode, with its data-loss window.
2. Names the lag anomalies that matter for this product and the fix for each (position tokens, sticky reads).
3. Describes failover: detection timeout, choosing the most up-to-date follower, fencing.
4. Explains why cross-region replication is usually asynchronous, and what that means for regional disasters.

Likely follow-ups:

- **"How do you make sure a user sees their own post right after creating it?"** Return the commit position with the write and serve the next read from a follower that has replayed past it, or from the leader if none has.
- **"Why not make all replicas synchronous?"** Every commit would wait for the slowest replica, and any one replica failing would stop writes. Quorum-synchronous gets durability without that fragility.
- **"In a leaderless store with N = 3, W = 2, R = 2, can a read return stale data?"** Yes, with sloppy quorums, concurrent writes, or a partially failed write; overlap makes the latest value likely, not guaranteed.

## Practice

1. A primary handles 1,500 writes/s with two async followers whose p99 lag is 300 ms. How many acknowledged writes could a failover lose at p99 lag, and what change removes the risk?

> [!TIP]
> **Answer:** About 1,500 × 0.3 s = 450 writes. Make in-region replication quorum-synchronous (for example any 1 of the 2 followers must flush before commit returns) and promote only a follower that has every acknowledged commit. The cost is one in-region round trip per commit.

2. A social app shows a user's own comment, then a second refresh hides it, then a third shows it again. Name the anomaly and a fix that keeps reads on followers.

> [!TIP]
> **Answer:** A monotonic-reads violation, caused by refreshes hitting followers with different lag (and the first read also needed read-your-writes). Fix it by pinning each user's reads to one follower by hashing the user ID, or by carrying the highest position the user has seen and only reading from followers that have replayed past it.

3. A leaderless store uses N = 5. You need reads that always overlap the latest acknowledged write, and you need writes to survive two replica failures. Pick W and R.

> [!TIP]
> **Answer:** Writes surviving two failures needs W ≤ 3. Overlap needs W + R > 5, so with W = 3, R = 3. That also lets reads survive two failures. (W = 3, R = 3 still assumes strict quorums and no concurrent conflicting writes.)

## Recap

- Replication copies an ordered log from a leader (or among peers); followers are always somewhat behind.
- Asynchronous replication is fast but can lose acknowledged writes on failover: loss ≈ write rate × lag.
- Quorum-synchronous replication in-region removes that loss for one failure at the cost of one round trip per commit.
- Lag causes read-your-writes, monotonic-read and consistent-prefix anomalies; fix them per session with position tokens, sticky followers or partition choice.
- Multi-leader and leaderless designs trade conflicts and stale reads for write availability.
- W + R > N makes overlap likely, not linearizability.
- Failover needs careful detection, the most up-to-date follower, and fencing of the old leader.

## Further reading

- [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): the paper that introduced sloppy quorums, hinted handoff and anti-entropy in a production store.
- [PostgreSQL: High availability, load balancing, and replication](https://www.postgresql.org/docs/current/high-availability.html): the official overview of log shipping, streaming replication and failover.
- [PostgreSQL: Replication settings](https://www.postgresql.org/docs/current/runtime-config-replication.html): `synchronous_standby_names` and quorum syntax.
- [MySQL: Semisynchronous replication](https://dev.mysql.com/doc/refman/8.4/en/replication-semisync.html): how semi-sync acknowledges and when it falls back to async.
- [Apache Cassandra: Dynamo architecture](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html): tunable consistency levels and repair in a leaderless store.
