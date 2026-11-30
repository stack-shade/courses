---
title: "Partitioning and sharding"
subtitle: "Split the data so each machine does a fraction"
---

<!-- layout: title -->
# Partitioning and sharding
Split the data so each machine stores and writes a fraction.

???
Replication copies data. Partitioning splits it. In this lesson we choose a partition key, map keys to machines so that growth is cheap, and handle the two classic problems: hot keys and queries that cross shards.

---

<!-- layout: numbers -->
# When one machine is not enough
- **12 TB** of messages, **4 TB** disk per node
- **60,000 writes/s** needed, **15,000** per node max
- **8 shards:** 1.5 TB and 7,500 writes/s each

???
These numbers are illustrative. Read replicas cannot fix this, because every replica applies every write. Splitting the data across eight machines brings storage and write rate per machine well within limits.

---

<!-- layout: diagram -->
# The mental model

```mermaid
flowchart LR
    C["Request with key"] --> R["Router"]
    R --> M["Partition map"]
    R --> S1["Shard 1"]
    R --> S2["Shard 2"]
    R --> S3["Shard 3"]
```

A rule picks the partition; a map says where it lives.

???
Think of a library with several buildings. The partition key and scheme are the rule for which building holds a book. The partition map says where each partition lives now, and the router consults it. The goal is one shard per request and even load.

---

<!-- layout: bullets -->
# Choosing the partition key
- Hot queries must include it
- High cardinality, evenly used values
- Data that changes together shares it
- Chat: `conversation_id`, SaaS: `tenant_id`
- Avoid timestamps, statuses and countries

???
The partition key decides which queries are cheap. Any query without it asks every shard. Pick it from the access-pattern table, check it spreads load, and keep records that must change atomically together.

---

<!-- layout: compare -->
# Range versus hash
## Range
- Contiguous key ranges per partition
- Range scans are cheap
- Monotonic keys hit the last range
## Hash
- Hash the key, then partition
- Even spread for any key
- Range queries scatter to all shards

???
Range partitioning keeps keys sorted, which is great for scans, but timestamps or sequence IDs send every new write to one partition. Hash partitioning spreads everything evenly but loses cheap range scans. A common hybrid hashes a prefix and sorts by a suffix, like conversation then time.

---

<!-- layout: statement -->
# hash(key) % N moves N/(N+1) of your data when N grows
Going from 4 to 5 nodes moves 80% of keys.

???
A key stays put only when its hash gives the same remainder for both node counts. For four and five nodes that is four values in every twenty, so eighty percent of keys move, including keys shuffled pointlessly between old nodes.

---

<!-- layout: diagram -->
# Consistent hashing

```mermaid
flowchart LR
    K1["key 0.12"] --> NA["Node A 0.25"]
    NA --> K2["key 0.40"]
    K2 --> NB["Node B 0.50"]
    NB --> K3["key 0.61"]
    K3 --> NC["Node C 0.75"]
    NC -.->|"wraps"| K1
```

A key belongs to the next node clockwise.

???
Nodes and keys share one circular hash space. Each key belongs to the first node after it. Add a node and only the keys between it and its predecessor change owner. With N nodes, about one over N plus one of the keys move, all to the new node.

---

<!-- layout: bullets -->
# Virtual nodes
- One position per node: very uneven arcs
- 256 positions per node: load averages out
- Spread between nodes is roughly **1/√k**
- A joining node takes a slice from everyone
- Bigger machines get more positions

???
With a single position per node, arc sizes are random and one node can own double its share. Many virtual positions per node average that out: about ten percent spread with a hundred, about six with two hundred fifty six. They also spread the work of a node joining across all existing nodes.

---

<!-- layout: numbers -->
# Adding a fifth node: 100 GB, 100 M keys
- **80 GB** moved with `hash % N`
- **20 GB** moved with a ring and vnodes
- **5 GB** sent by each existing node
- **400 s** at a throttled 50 MB/s

???
Here is the worked calculation. Modulo moves eighty million keys. Consistent hashing with virtual nodes moves twenty million, all onto the new node, about five gigabytes from each old node. Throttled to fifty megabytes per second, that takes under seven minutes, and eighty percent of keys never move.

---

<!-- layout: bullets -->
# Rebalancing safely
- Copy, stream changes, cut over the map
- Throttle moves to protect live traffic
- Keep big moves under human control
- Store the partition map in a consistent service
- Shards reject keys they no longer own

???
Moving a partition is a copy followed by a cut-over. Throttle it, because it competes with users. Be wary of automatic moves during overload. And make sure stale routers get corrected, by having shards reject requests for partitions they no longer own.

---

<!-- layout: numbers -->
# A hot key
- **60,000 increments/s** on one like counter
- **40,000 req/s** capacity per node
- **16 sub-keys:** 3,750/s each

???
Consistent hashing cannot fix one key that is hotter than a node. Split it: write to a random one of sixteen sub-keys, which hash to different nodes. Reads sum the sixteen, so cache the total for about a second. The count can be a second stale, which is fine for likes and not for balances.

---

<!-- layout: compare -->
# Secondary indexes on shards
## Local index
- Each shard indexes its own rows
- Cheap local writes
- Index queries hit every shard
## Global index
- Index partitioned by the indexed field
- Index queries hit one partition
- Writes cross shards, index can lag

???
Queries by anything except the partition key need a secondary index. A local index keeps writes cheap and pushes the cost to fan-out reads. A global index makes reads cheap and pushes the cost to cross-shard, usually asynchronous, writes.

---

<!-- layout: numbers -->
# Fan-out inherits the tail
- **100 shards**, each p99 of **10 ms**
- **63%** of requests hit at least one slow shard
- **1 − 0.99^100** is the arithmetic

???
A scatter-gather query waits for the slowest shard. With a hundred shards, almost two in three requests see at least one shard's p99. Avoid fan-out on hot paths, use deadlines and partial results, or hedge to a replica.

---

<!-- layout: quiz -->
# A celebrity key exceeds one node's capacity. What helps?
- Add more nodes to the ring
- Switch from hash to range partitioning
- Split writes across sub-keys and cache the summed read (correct)
- Increase the number of virtual nodes

???
More nodes and more virtual nodes spread many keys, but every request for one key still goes to one owner. Splitting the key into sub-keys spreads its writes over several nodes. For a read-hot key, caching or replicating it is the equivalent fix.

---

<!-- layout: recap -->
# Recap
- Partition when data or writes exceed one machine
- The partition key decides which queries hit one shard
- Range is good for scans; hash is good for spread
- Consistent hashing moves about 1/(N+1) of keys
- Split write-hot keys; cache read-hot keys
- Fan-out pays the slowest shard's latency

???
That completes the data module. You can now model data, protect it with transactions, store it efficiently, replicate it and split it. The module checkpoint ties all five together in one design exercise.
