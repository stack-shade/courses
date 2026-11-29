---
title: "Replication and partitioning"
slug: 12-replication-and-partitioning
order: 12
stage: B
module: building-blocks
summary: "Scale a database past one machine by copying data across replicas and splitting it across partitions, and predict the lag, hotspots and rebalancing costs that follow."
level: intermediate
estimatedMinutes: 60
status: draft
prerequisites: [06-data-models-and-transactions, 07-storage-engine-internals, 11-asynchronous-processing]
objectives:
  - "Compare leader-follower, multi-leader and leaderless replication by write path, conflicts and failover"
  - "Explain synchronous versus asynchronous replication, replication lag and read-your-writes"
  - "Compare range and hash partitioning and calculate key movement under consistent hashing"
  - "Diagnose hot partitions and choose a mitigation"
  - "Design secondary indexes across partitions and explain local versus global index trade-offs"
tags: [databases, replication, sharding, partitioning, consistency]
related:
  - ../labs/07-consistent-hashing.md
  - ../case-studies/05-news-feed.md
  - ../case-studies/06-chat-and-presence.md
  - ../case-studies/01-url-shortener.md
slides: ../slides/12-replication-and-partitioning.md
video: null
lastReviewed: 2026-11-29
---

# Replication and partitioning

## Why this matters

A messaging app stores every message in one PostgreSQL server. At 2 TB of data and 30,000 reads per second, three problems arrive together. Reads overload the CPU. The disk is filling up. And when the server's power supply fails one night, the whole app is down for 40 minutes while someone restores from backup.

Each problem has a different fix. **Replication**, keeping copies of the same data on several machines, gives you more read capacity and survival when a machine dies. **Partitioning** (also called sharding), splitting the data so each machine holds a subset, gives you more storage and write capacity than any one machine has. Real systems combine both: each partition is replicated.

Both introduce new ways to be wrong. A user posts a message and refreshes, and it is not there because the read hit a lagging replica. One celebrity's partition melts while the others idle. Adding a fifth shard requires moving 40% of the data. This lesson explains the mechanisms so you can predict these effects before they happen.

## Mental model

Think of a library with one popular reference book. **Replication** is buying several copies and putting them on different shelves: more people can read at once, and losing one copy is fine. But if the publisher issues a correction, someone has to update every copy, and for a while some copies are out of date. **Partitioning** is splitting an encyclopedia into volumes A-F, G-M, N-S, T-Z: no shelf has to hold the whole thing, but if everyone is researching "Mozart", the G-M shelf is crowded.

Precisely:

- **Replication** keeps a copy of the same data on multiple nodes (replicas). The **replication topology** decides which nodes accept writes and how changes flow between them.
- **Partitioning** assigns each record to exactly one partition by a **partition key**, and assigns partitions to nodes. The **partitioning scheme** decides which key goes to which partition.

## How it works

### Leader-follower replication

One node, the **leader** (primary), accepts all writes. It records changes in a replication log (for example PostgreSQL's WAL or MySQL's binlog) and streams them to **followers** (replicas), which apply them in the same order. Reads can go to the leader or followers.

```mermaid
flowchart LR
  C[App] -->|writes| L[(Leader)]
  C -->|reads| F1[(Follower 1)]
  C -->|reads| F2[(Follower 2)]
  L -->|replication log| F1
  L -->|replication log| F2
```

Notice that every write flows through one node, so leader-follower scales reads but not writes.

This is the most common setup because there are no write conflicts: there is only one place to write. Its weak point is **failover**: when the leader dies, a follower must be promoted, clients redirected, and the old leader prevented from accepting writes if it comes back (otherwise you get two leaders, called split-brain; Lesson 17 covers fencing).

### Synchronous versus asynchronous replication

- **Synchronous:** the leader waits for a follower to confirm it has the write before acknowledging the client. No acknowledged write is lost on failover, but write latency includes a network round trip, and if that follower is down, writes stall.
- **Asynchronous:** the leader acknowledges immediately and ships changes in the background. Writes are fast and unaffected by slow followers, but if the leader dies, its last few unshipped writes are lost.
- **Semi-synchronous:** wait for at least one of several followers. This is a common compromise: one up-to-date copy without depending on any specific follower.

### Replication lag and read-your-writes

With asynchronous followers, a follower can be behind the leader by milliseconds normally and by seconds or minutes under load or after a network blip. That causes anomalies:

- **Read-your-writes violation.** A user edits their profile, the page reloads from a follower that has not applied the edit, and the old profile appears.
- **Monotonic reads violation.** Two refreshes hit two different followers, and a comment appears, then disappears.

Fixes, in order of effort:

1. Read the user's own data from the leader (for example, profile reads by the owner).
2. Read from the leader for a short window after a write (for example 10 s), tracked in the session.
3. Track the log position of the user's last write and only read from followers that have reached it.
4. Pin each user to one follower for monotonic reads.

Lesson 16 formalizes these as consistency models.

### Multi-leader replication

Several nodes accept writes, typically one leader per datacenter, and replicate to each other asynchronously. Writes are local and fast in every region, and each region survives the others going offline. The cost is **write conflicts**: two regions update the same row concurrently. Resolutions include last-write-wins by timestamp (simple, silently drops data), merging (for example CRDTs for counters and sets), or application-level resolution. Use multi-leader when you need multi-region writes or offline clients (collaborative editors and mobile apps with offline sync are multi-leader systems), and keep conflicting writes rare by design.

### Leaderless replication

Any replica accepts writes. The client (or a coordinator) sends each write to all `N` replicas and waits for `W` acknowledgements; reads query `R` replicas and take the newest version. If `W + R > N`, every read set overlaps every write set in at least one replica. With `N = 3, W = 2, R = 2`, the system tolerates one replica being down for both reads and writes. Amazon's Dynamo paper introduced this design; Cassandra and Riak follow it. Stale replicas are repaired by **read repair** (fix on read) and **anti-entropy** (background comparison, often with Merkle trees). Lesson 16 and [Lab 09](../labs/09-quorum-simulation.md) explore quorums further.

### Range partitioning

Assign contiguous key ranges to partitions: users `a-f` to partition 1, `g-m` to partition 2, and so on. Range scans (`all events for device 17 between 09:00 and 10:00`) touch one or few partitions, which is great for time series and ordered data. The danger is skew: if the key is a timestamp, all of today's writes go to the last partition. Systems such as HBase, Bigtable and CockroachDB split ranges automatically when they grow too large or too hot.

### Hash partitioning

Hash the key and assign by hash value. This spreads keys evenly regardless of their natural order, but range queries over the key must ask every partition. A naive scheme, `partition = hash(key) mod N`, has a fatal flaw: when `N` changes from 4 to 5, about 80% of keys move (a key stays only if `hash mod 4 == hash mod 5`).

### Consistent hashing

Place both nodes and keys on a ring of hash values (for example 0 to 2^32 − 1). Each key belongs to the first node clockwise from its hash. Adding a node takes over only the keys between it and its predecessor, about `1/N` of keys; removing a node hands its keys to its successor. To smooth out uneven arcs, each physical node owns many **virtual nodes** (for example 100-256 points on the ring), which also lets bigger machines own more points.

```mermaid
flowchart LR
  K1((key: user:17<br/>hash 0x1A)) --> A[Node A owns 0x00-0x3F]
  K2((key: user:42<br/>hash 0x77)) --> B[Node B owns 0x40-0x9F]
  K3((key: user:99<br/>hash 0xC2)) --> C[Node C owns 0xA0-0xFF]
  D[New node D at 0x60] -.takes 0x40-0x60 from B.-> B
```

Notice that adding D moves only the keys in one arc, all of which came from B; keys on A and C stay put.

An alternative used by many databases is a **fixed number of partitions**, far more than nodes (for example 1,024 partitions on 8 nodes). Keys map to partitions by hash and never change; rebalancing moves whole partitions between nodes. Kafka, Elasticsearch, Couchbase and Riak use variations of this.

### Hot partitions

Even perfect hashing cannot spread load for **one** hot key: every request for a celebrity's profile hashes to the same partition. Mitigations:

- Cache the hot key in front of the database (Lesson 08).
- **Salt** the key: write to `celebrity_id#0` to `#9` across 10 partitions, and read all ten and merge. Reads become 10× more expensive for that key, so apply it only to known-hot keys.
- Split hot ranges (range-partitioned stores do this automatically).
- Choose a different partition key: partition by `(user_id, day)` instead of `user_id` for unbounded per-user time series.

### Rebalancing

Moving data between nodes is expensive: it uses network, disk and CPU on nodes that are already busy, and it must not lose writes made during the move. Rebalance in small steps, throttle the copy rate, and prefer controlled, operator-approved moves over automatic ones that can fire during an incident. Automatic rebalancing triggered by a node that is merely slow can cascade, because the extra load slows other nodes.

### Secondary indexes across partitions

If messages are partitioned by `conversation_id`, how do you find all messages by `sender_id`?

- **Local (document-partitioned) index.** Each partition indexes its own records. Writes update one partition. Reads by `sender_id` must query every partition and merge (scatter-gather), so read latency is set by the slowest partition.
- **Global (term-partitioned) index.** The index itself is partitioned by `sender_id`, so a read hits one index partition. Writes now update the data partition and a different index partition, usually asynchronously, so the index can lag.

## Worked example

The messaging app plans for 18 months out:

- 50,000,000,000 messages stored, average 400 bytes including indexes, so 50 × 10^9 × 400 B = 20 TB.
- Peak 60,000 reads/s and 12,000 writes/s.
- One node: 2 TB usable disk, about 10,000 reads/s and 4,000 writes/s.

**Step 1: partitions for storage.** 20 TB / 2 TB = 10 nodes' worth. Keep each node at most 50% full for growth and compaction headroom: 20 partitions' worth of primaries.

**Step 2: partitions for writes.** 12,000 / 4,000 = 3. Storage dominates, so 20 primaries are plenty for writes.

**Step 3: replication for reads and durability.** Use replication factor 3 (1 leader, 2 followers) per partition. Each replica can serve reads: 20 partitions × 3 replicas × 10,000 reads/s = 600,000 reads/s of capacity, far above 60,000. Total storage: 20 TB × 3 = 60 TB on 60 nodes (or fewer, larger nodes holding several partitions each).

**Step 4: partition key.** Partition by `conversation_id` with hashing: loading a conversation touches one partition, and conversations spread evenly. A single huge group chat of 500,000 members is a hot partition risk; cache its recent messages and consider splitting its history by `(conversation_id, month)`.

**Step 5: growth.** With `hash mod N`, going from 20 to 24 partitions keeps a key in place only if `hash mod 20 == hash mod 24`, which holds for 20 out of every 120 hash values. So about 83% of the 20 TB moves. Instead, use 1,024 fixed partitions spread over 20 nodes (about 51 each). Adding 4 nodes means moving about 1,024 × 4/24 ≈ 171 partitions, roughly 17% of the data, without changing any key's partition. That is about 3.3 TB per copy, or about 10 TB with replication factor 3. At a throttled 200 MB/s total, that is 10 × 10^12 B / 2 × 10^8 B/s = 50,000 s, about 14 hours, which is why rebalancing is planned and throttled rather than triggered casually.

**Step 6: replication lag budget.** Followers normally lag about 50 ms. A user who sends a message and then sees their conversation load from a follower may not see it. Route the sender's reads of that conversation to the leader for 5 s after a write; everyone else reads followers.

## Trade-offs and failure modes

| Topology | Write path | Conflicts | Failover | Typical use |
|---|---|---|---|---|
| Leader-follower | One leader | None | Promote follower; risk of split-brain | Most OLTP databases |
| Multi-leader | Leader per region | Yes, must resolve | Each region independent | Multi-region writes, offline clients |
| Leaderless | Any N replicas, quorum W | Versioning needed | No failover step | High availability key-value stores |

| Partitioning | Range queries | Even spread | Hotspot risk |
|---|---|---|---|
| Range | Efficient | Depends on key | Sequential keys (timestamps) |
| Hash mod N | Scatter-gather | Even | Massive movement on resize |
| Consistent hash / fixed partitions | Scatter-gather | Even | Single hot keys |

Failure modes:

- **Data loss on async failover.** Promoted follower is missing the leader's last writes; if the old leader returns and its extra writes are discarded, IDs already given out may be reused.
- **Split-brain.** Two nodes both believe they are leader and accept conflicting writes.
- **Lag spike under load.** A large batch update makes followers fall minutes behind; read-after-write anomalies appear everywhere.
- **Cross-partition transactions.** A transfer between two users on different shards needs distributed transactions or a saga (Lesson 18).
- **Rebalancing storm.** Moving data during peak load overloads the cluster further.

## Common mistakes

- Sharding before exhausting simpler options: indexes, caching, read replicas, a bigger machine.
- Using `hash(key) mod N` for anything that will be resized.
- Choosing a partition key that does not match the main access pattern, making common queries scatter-gather.
- Partitioning by timestamp alone, sending all writes to one partition.
- Sending every read to followers, including a user's read of something they just wrote.
- Treating replicas as backups; a bad `DELETE` replicates instantly.
- Assuming last-write-wins is harmless; it silently discards concurrent updates.

## Try it

Run [Lab 07: consistent hashing](../labs/07-consistent-hashing.md). It builds a ring in Python, maps 100,000 keys onto 4 nodes, then adds a fifth node and counts how many keys move. Compare with `hash mod N`, then add virtual nodes and measure how the load spread changes.

Paper exercise: with `N = 5` replicas, which `(W, R)` pairs guarantee overlap? (Any with `W + R > 5`, such as `W = 3, R = 3` or `W = 5, R = 1`.) What does each choice optimize for?

## Knowledge check

1. A user updates their display name and immediately sees the old one. The write went to the leader and the read to a follower. Name two fixes.

<details><summary>Answer</summary>

This is a read-your-writes violation caused by replication lag. Fixes: read the user's own profile from the leader; read from the leader for a short window after the user writes; or record the write's log position and read only from a follower that has caught up to it.
</details>

2. Why does `hash(key) mod N` partitioning cause trouble when scaling from 4 to 5 nodes, and what does consistent hashing change?

<details><summary>Answer</summary>

A key stays on the same node only if `hash mod 4` equals `hash mod 5`, which is true for about 20% of keys, so about 80% move. With consistent hashing, a new node takes over only the arc of the ring before it, about `1/5` of keys, and all moved keys come from its neighbour(s).
</details>

3. In a leaderless store with `N = 3`, what do `W = 1, R = 1` and `W = 2, R = 2` give you?

<details><summary>Answer</summary>

`W = 1, R = 1` is fastest and most available, but `W + R = 2 ≤ 3`, so a read may miss the latest write entirely. `W = 2, R = 2` gives `W + R = 4 > 3`, so every read overlaps the latest successful write in at least one replica, while still tolerating one replica down.
</details>

4. Messages are partitioned by `conversation_id`. You need "all messages sent by user X". Compare a local and a global secondary index.

<details><summary>Answer</summary>

A local index lives on each data partition, so writes are cheap and consistent, but the query must scatter to every partition and gather results, so latency follows the slowest partition. A global index is partitioned by `sender_id`, so the query hits one index partition, but every write must also update a remote index partition, usually asynchronously, so results can lag.
</details>

5. A shard holding a celebrity's posts receives 40% of all reads. What can you do?

<details><summary>Answer</summary>

Cache the hot data in front of the database; add read replicas for that shard; salt the key across several partitions and merge on read; or split the hot key's data by a finer key (for example by time bucket). Re-hashing does not help, because all requests for one key still go to one partition.
</details>

## Summary

- Replication copies data for read scale and fault tolerance; partitioning splits data for storage and write scale. Real systems do both.
- Leader-follower avoids conflicts but needs safe failover; multi-leader and leaderless trade conflict handling for availability and locality.
- Asynchronous replication is fast but lags and can lose acknowledged writes on failover; fix read-your-writes by routing recent writers to the leader.
- Range partitioning supports scans but risks sequential hotspots; hash partitioning spreads evenly; consistent hashing or fixed partition counts keep resizing cheap.
- Hot keys, rebalancing cost and cross-partition queries are the operational realities; secondary indexes are either local (scatter reads) or global (async writes).

## Further reading

- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapters 5 "Replication" and 6 "Partitioning" — the standard reference for this lesson's material.
- [DeCandia et al., "Dynamo: Amazon's Highly Available Key-value Store" (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — leaderless replication, quorums, consistent hashing with virtual nodes.
- [Karger et al., "Consistent Hashing and Random Trees" (STOC 1997)](https://dl.acm.org/doi/10.1145/258533.258660) — the original consistent hashing paper.
- [Chang et al., "Bigtable: A Distributed Storage System for Structured Data" (OSDI 2006)](https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/) — range partitioning with automatic tablet splitting.
- [PostgreSQL documentation: high availability, load balancing and replication](https://www.postgresql.org/docs/current/high-availability.html) — synchronous, asynchronous and hot standby in a real system.
- [Apache Cassandra documentation: dynamo-style architecture](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html) — tunable consistency, read repair and token rings in practice.

## Next

Continue with [Lesson 13: Search, media and object storage](../lessons/13-search-media-and-object-storage.md). Practise in [Lab 07: consistent hashing](../labs/07-consistent-hashing.md), and see partitioning choices in the [chat and presence case study](../case-studies/06-chat-and-presence.md).
