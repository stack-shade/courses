---
title: "Partitioning and sharding"
slug: "10-partitioning-and-sharding"
number: 10
module: "data"
summary: "Range and hash partitioning, consistent hashing, rebalancing, hot keys and cross-shard queries."
objectives:
  - "Choose a partition key from access patterns"
  - "Explain consistent hashing and virtual nodes"
  - "Plan for hot keys, rebalancing and cross-shard operations"
prerequisites: ["06-data-modeling-and-database-choice", "09-replication"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Consistent Hashing and Random Trees (Karger et al., STOC 1997)"
    url: "https://dl.acm.org/doi/10.1145/258533.258660"
  - title: "A Fast, Minimal Memory, Consistent Hash Algorithm (Lamping and Veach, 2014)"
    url: "https://arxiv.org/abs/1406.2294"
  - title: "Dynamo: Amazon's Highly Available Key-value Store (DeCandia et al., SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "Amazon DynamoDB developer guide: Designing partition keys to distribute your workload"
    url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html"
  - title: "The Tail at Scale (Dean and Barroso, CACM 2013)"
    url: "https://research.google/pubs/the-tail-at-scale/"
---

## Why this matters

A messaging service stores 12 TB of messages and takes 60,000 message writes per second at peak. Its database primary has 4 TB of fast disk and, in load tests, saturates at about 15,000 writes per second. Read replicas (lesson 09) do not help: every replica must apply every write, so replicas multiply read capacity but not write capacity or storage per node.

The only way forward is to **split the data**, so each machine stores and writes a fraction of it. With 8 machines, each holds about 1.5 TB and takes about 7,500 writes per second, both comfortably within limits. This is **partitioning**, also called **sharding** (the terms are used interchangeably; "shard" usually means a partition placed on its own database server).

Splitting is full of traps. The wrong key sends most traffic to one machine. `hash(key) % N` moves almost all data when a ninth machine joins. Even a good split can be melted by one celebrity conversation, and a query touching every shard is as slow as the slowest. This lesson covers choosing the key, mapping keys to machines so growth is cheap, and handling hot keys and cross-shard work.

## Mental model

Think of a library that outgrew one building. You need a rule for which building holds a given book, and a front desk that knows the rule and sends visitors to the right place.

```mermaid
flowchart LR
    C["Client request with key"] --> R["Router"]
    R --> M["Partition map"]
    R --> S1["Shard 1"]
    R --> S2["Shard 2"]
    R --> S3["Shard 3"]
    R --> S4["Shard 4"]
```

The **partition key** is the attribute the rule uses (for example `conversation_id`). The **partitioning scheme** maps a key to a partition: by range or by hash. The **partition map** records which machine holds which partition, and the **router** (a library in the client, a proxy tier, or any node that forwards requests) consults it.

The goal of every choice in this lesson is the same: each request should touch **one** partition, and load should be **spread evenly** across partitions, even as data grows and machines are added.

## Choosing the partition key

The partition key decides which queries are cheap. A query that includes the partition key goes to one shard. A query that does not must ask every shard.

A good key has three properties:

1. **The hot queries include it.** For a chat app, "load the latest messages in conversation C" includes `conversation_id`. Partitioning by `conversation_id` keeps each conversation on one shard.
2. **It has high cardinality and spreads load.** Millions of distinct conversations spread well. Partitioning by `country` gives you a few huge, uneven partitions.
3. **Related data that changes together shares it.** If an operation must update several records atomically, keeping them on one shard avoids a cross-shard transaction (lesson 20).

| Workload | Good partition key | Why | Bad choice and why |
|---|---|---|---|
| Chat messages | `conversation_id` | Reads and writes are per conversation | `message_id`: loading a conversation scatters across all shards |
| Multi-tenant SaaS | `tenant_id` | Almost every query is within one tenant | `created_at`: all new writes hit one range |
| Orders | `customer_id` | "My orders" and checkout touch one customer | `status`: a handful of values, huge skew |
| IoT telemetry | `(device_id, day)` | Spreads writes; one device's day is one range read | `device_id` alone: a chatty device's partition grows forever |

The last row shows a **compound key**: a partition part plus a sort part, or a bucket added to the key, to stop a single partition growing without bound.

## Range versus hash partitioning

### Range partitioning

Assign contiguous key ranges to partitions: `a` to `f` on partition 1, `g` to `m` on partition 2, and so on. Keys within a partition stay sorted, so range scans are efficient: "all events for device 42 between 10:00 and 11:00" reads one contiguous run.

The danger is **monotonic keys**. If the key is a timestamp or an auto-increment ID, every new write lands in the last range, and one partition takes 100% of writes while the others idle. Range-partitioned systems typically split ranges automatically when they grow, but splitting cannot fix a key that always targets the newest range.

### Hash partitioning

Hash the key and partition by the hash: keys that are adjacent in value scatter across partitions. That spreads monotonic keys and uneven key distributions evenly. The cost is that range queries on the key now hit every partition.

A common hybrid is the compound key from the table above: hash the first part to pick the partition, and keep the rows inside it sorted by the second part. `(conversation_id, sent_at)` hashes conversations across shards and keeps each conversation's messages in time order.

| Scheme | Even spread | Range scans on the key | Hot spot risk | Rebalancing |
|---|---|---|---|---|
| Range | Depends on key distribution | Efficient | Monotonic keys hit the last range | Split and move ranges |
| Hash | Even for any key distribution | Scatter to all partitions | Only from individual hot keys | Depends on how hashes map to nodes |
| Hash on prefix, sort on suffix | Even across prefixes | Efficient within one prefix | Hot prefixes | Depends on hash mapping |

## From keys to machines: modulo, consistent hashing and fixed partitions

### Why `hash(key) % N` breaks

The obvious mapping is `node = hash(key) % N`. It spreads load perfectly, until N changes. When N goes from 4 to 5, a key stays put only if `h % 4 == h % 5`. For uniformly distributed hashes that is true for 4 of every 20 hash values, so **80% of keys move**. In general, going from N to N + 1 nodes moves N / (N + 1) of the data. At 12 TB, adding one machine would mean copying about 10 TB across the network.

```anim
{
  "type": "table",
  "title": "Five sample keys when N goes from 4 to 5",
  "columns": ["Key hash", "hash % 4", "hash % 5", "Moves?"],
  "frames": [
    { "rows": [["21", "1", "-", "-"], ["6", "2", "-", "-"], ["15", "3", "-", "-"], ["13", "1", "-", "-"], ["28", "0", "-", "-"]], "caption": "With 4 nodes, each key lives on node hash % 4." },
    { "rows": [["21", "1", "1", "no"], ["6", "2", "-", "-"], ["15", "3", "-", "-"], ["13", "1", "-", "-"], ["28", "0", "-", "-"]], "highlight": [[0, 3]], "caption": "Key 21: 21 % 5 is 1, the same node, so it stays." },
    { "rows": [["21", "1", "1", "no"], ["6", "2", "1", "yes"], ["15", "3", "0", "yes"], ["13", "1", "-", "-"], ["28", "0", "-", "-"]], "highlight": [[1, 3], [2, 3]], "caption": "Keys 6 and 15 land on different nodes and must move." },
    { "rows": [["21", "1", "1", "no"], ["6", "2", "1", "yes"], ["15", "3", "0", "yes"], ["13", "1", "3", "yes"], ["28", "0", "3", "yes"]], "highlight": [[3, 3], [4, 3]], "caption": "Keys 13 and 28 move too: 4 of 5 keys, the 80% average." }
  ]
}
```

Notice that keys move between the old nodes as well, not only onto the new one, which is wasted copying.

### Consistent hashing

Consistent hashing (Karger and colleagues, 1997) places both nodes and keys on the same circular hash space, a ring. Each key belongs to the first node found walking clockwise from the key's position.

```mermaid
flowchart LR
    K1["key hash 0.12"] --> NA["Node A at 0.25"]
    NA --> K2["key hash 0.40"]
    K2 --> NB["Node B at 0.50"]
    NB --> K3["key hash 0.61"]
    K3 --> NC["Node C at 0.75"]
    NC --> K4["key hash 0.90"]
    K4 --> ND["Node D at 1.00"]
    ND -.->|"ring wraps to 0"| K1
```

Read the diagram left to right as one trip around the ring: each key is owned by the next node after it. Now add node E at 0.62. Only the keys between B (0.50) and E (0.62) change owner, from C to E. Every other key stays. With N nodes evenly placed, adding one moves only about 1 / (N + 1) of the keys, and they all move to the new node.

```anim
{
  "type": "array",
  "title": "Adding node E at 0.62 to the ring",
  "frames": [
    { "values": ["k 0.12", "A 0.25", "k 0.40", "B 0.50", "k 0.61", "C 0.75", "k 0.90", "D 1.00"], "caption": "Keys and nodes laid out by ring position, from 0 up to 1." },
    { "values": ["k 0.12", "A 0.25", "k 0.40", "B 0.50", "k 0.61", "C 0.75", "k 0.90", "D 1.00"], "pointers": { "key": 0, "owner": 1 }, "highlight": [0, 1], "caption": "Each key belongs to the next node clockwise: 0.12 goes to A." },
    { "values": ["k 0.12", "A 0.25", "k 0.40", "B 0.50", "k 0.61", "C 0.75", "k 0.90", "D 1.00"], "pointers": { "key": 4, "owner": 5 }, "highlight": [4, 5], "caption": "Key 0.61 belongs to C at 0.75." },
    { "values": ["k 0.12", "A 0.25", "k 0.40", "B 0.50", "k 0.61", "E 0.62", "C 0.75", "k 0.90", "D 1.00"], "pointers": { "key": 4, "owner": 5 }, "highlight": [4, 5], "caption": "Node E joins at 0.62, so key 0.61 now belongs to E." },
    { "values": ["k 0.12", "A 0.25", "k 0.40", "B 0.50", "k 0.61", "E 0.62", "C 0.75", "k 0.90", "D 1.00"], "done": [0, 2, 7], "highlight": [4], "caption": "Every other key keeps its owner; only the arc 0.50 to 0.62 moved." }
  ]
}
```

Notice that the new node only takes keys from the arc just before it, and only from one neighbour, C.

### Virtual nodes

With one position per node, the arcs between nodes are random and very uneven: one node can own twice its fair share. And when a node joins, it takes load from only one neighbour.

The fix is **virtual nodes** (vnodes): give each physical node many positions on the ring, for example 256. Each node's load is then the sum of 256 small arcs, which averages out. As a rule of thumb from the statistics of random arcs, the spread of load between nodes (standard deviation relative to the mean) is roughly 1 / √k for k vnodes per node: about 100% with 1, 10% with 100, and about 6% with 256. A joining node takes a small slice from every existing node, and vnodes let you give a bigger machine more positions.

### Fixed partitions and jump hash

Another common design hashes keys into a **fixed, large number of partitions** (say 1,024) that never changes, and assigns whole partitions to nodes in a partition map. Adding a node moves some whole partitions to it: minimal movement under operator control, at the cost of choosing the partition count up front.

Jump consistent hash (Lamping and Veach, 2014) maps a key to one of N numbered buckets with no ring and no memory, moving only 1 / (N + 1) of keys when a bucket is added. Buckets can only be added or removed at the end, so it suits numbered shards better than caches with arbitrary membership.

## Rebalancing, routing and cross-shard work

### Rebalancing

Moving a partition means copying a snapshot, streaming changes made meanwhile, briefly pausing writes, then switching the partition map. Three rules keep it safe:

- **Throttle.** Moves compete with live traffic for disk and network.
- **Keep a human in the loop for big moves.** Automatic rebalancing triggered by a slow node can add load to an already overloaded node.
- **Make the map authoritative.** Store it, versioned, in a strongly consistent coordination service (lesson 19).

### Routing

Requests reach the right shard through a smart client that caches the map, a routing proxy tier, or any node forwarding to the owner (as in Dynamo-style stores). Stale maps are caught by shards rejecting requests for partitions they no longer own.

### Secondary indexes

A query by something other than the partition key, such as "find messages by user U across all conversations", has two designs:

- **Local index** (each shard indexes its own data): writes are cheap and local, but a query by the indexed field must ask every shard.
- **Global index** (the index is itself partitioned by the indexed field): a query goes to one index partition, but each write must also update an index partition that may live on another shard, usually asynchronously, so the index can lag.

### Cross-shard queries and the tail

A query that must ask every shard (scatter-gather) is only as fast as the slowest shard.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Router
    participant S1 as Shard 1
    participant S2 as Shard 2
    participant S3 as Shard 100
    C->>R: search all shards
    R->>S1: query
    R->>S2: query
    R->>S3: query
    S1-->>R: 8 ms
    S2-->>R: 9 ms
    S3-->>R: 140 ms (slow tail)
    R-->>C: merged result after 140 ms
```

If each shard answers within 10 ms 99% of the time, a request that waits for 100 shards sees at least one slow shard with probability 1 − 0.99^100 ≈ 63%. The p99 of a single shard becomes roughly the median of the fan-out request. This is the core point of "The Tail at Scale". Mitigations: avoid fan-out on hot paths by choosing the partition key well, return partial results with a deadline, or send a hedged duplicate request to a replica when a shard is slow.

Cross-shard writes that must be atomic need distributed transactions or sagas (lesson 20). The best fix is a partition key that keeps them on one shard.

## Worked example

**Scenario.** A key-value store of user session and profile data: 100 million keys, 1 KB each, about 100 GB in total, on 4 nodes holding 25 GB each. Each node can serve about 40,000 requests per second and normally runs at about 15,000. The team must add a fifth node, and separately, handle a viral post. Numbers are illustrative.

### Part 1: how much data moves?

**With `hash(key) % N`, 4 to 5 nodes.** A key stays only when `h % 4 == h % 5`. Over any 20 consecutive hash values (the least common multiple of 4 and 5), that holds for the 4 values 0, 1, 2 and 3 modulo 20, so 4 / 20 = 20% stay and 80% move.

- Keys moved: 0.8 × 100 M = 80 M.
- Data moved: 0.8 × 100 GB = 80 GB, including keys shuffled between the 4 existing nodes, which had no reason to move.
- Until the move finishes, 80% of keys are on the wrong node, so a cache would see its hit rate collapse cluster-wide.

**With consistent hashing and vnodes.** The new node should end up with 1/5 of the keys.

- Keys moved: 100 M / 5 = 20 M, all onto the new node.
- Data moved: 20 GB, taken roughly evenly from the 4 existing nodes, about 5 GB from each.
- At 50 MB/s into the new node: 20,000 MB / 50 MB/s = 400 s, under 7 minutes. Each old node streams only about 12.5 MB/s, a light extra load.
- After the move each node holds about 20 GB, and 80% of keys never moved.

**With one token per node and no vnodes**, the new node takes its whole share from the single neighbour after it on the ring. That neighbour streams all 20 GB alone, and because single-token arcs are uneven, the new node may get far more or far less than 20%.

| Scheme | Keys moved | Data moved | Who sends it |
|---|---|---|---|
| `hash % N` | 80 M (80%) | 80 GB | Every node, to every node |
| Ring, 1 token per node | About 20 M, very uneven | About 20 GB | One neighbour |
| Ring, 256 vnodes per node | About 20 M (20%) | About 20 GB | All 4 nodes, about 5 GB each |
| 1,024 fixed partitions | About 205 partitions (20%) | About 20 GB | Whichever nodes the operator picks |

### Part 2: a hot key

A post goes viral. Its like counter `likes:post:777` receives 60,000 increments per second. Every request for that key goes to one node, whose total capacity is about 40,000 requests per second. Consistent hashing cannot help: the problem is one key, not an uneven spread of keys.

**Mitigation: split the hot key.**

1. Detect it: each node samples request keys and reports the top keys per second; `likes:post:777` shows up at 60,000/s.
2. Split writes across 16 sub-keys: `likes:post:777#0` to `likes:post:777#15`. Each increment picks a random suffix. Each sub-key hashes to a different position on the ring, so the 16 land on different nodes (with 5 nodes, roughly 3 per node).
3. Each sub-key now takes 60,000 / 16 = 3,750 increments per second, and each node about 12,000 per second from this post. Added to its normal 15,000, that is about 27,000, within the 40,000 capacity.
4. Reads sum the 16 sub-keys. That turns one read into 16, so cache the summed total for 1 s. If the post is read 200,000 times per second, the cache absorbs nearly all of it and the store sees about 16 sub-key reads per second per cache instance.
5. Only split keys that are detected as hot, and merge them back when traffic drops; splitting every counter makes every read 16 times more expensive.

```anim
{
  "type": "bars",
  "title": "Load on the busiest node during the viral post",
  "unit": "requests/s",
  "frames": [
    { "bars": [{ "label": "Capacity", "value": 40000 }, { "label": "Normal node", "value": 15000 }], "caption": "Each node can serve about 40,000 requests/s and normally runs at 15,000." },
    { "bars": [{ "label": "Capacity", "value": 40000 }, { "label": "Normal node", "value": 15000 }, { "label": "Hot key's node", "value": 75000 }], "highlight": ["Hot key's node"], "caption": "60,000 increments/s on one key push its node to about 75,000." },
    { "bars": [{ "label": "Capacity", "value": 40000 }, { "label": "Normal node", "value": 15000 }, { "label": "Hot key's node", "value": 75000 }, { "label": "Each, 16 subkeys", "value": 27000 }], "highlight": ["Each, 16 subkeys"], "caption": "Split into 16 sub-keys, each node adds about 12,000: 27,000 in total." }
  ]
}
```

Notice that adding nodes would not have moved the 75,000 bar at all; only splitting the key spreads it.

The trade-off is stated plainly: the displayed like count can be up to about a second stale, and the code has to know which keys are split. For a like counter that is fine. For an account balance it would not be; there you would serialise on one shard and shorten the transaction instead (lesson 07).

For a **read-hot** key, such as a celebrity's profile, the fix is different: replicate it more widely, for example with a short-lived cache in each application instance or extra read replicas for that partition, rather than splitting writes.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Range partitioning | Efficient range scans, natural splits | Hot spots with monotonic keys, uneven ranges | Queries scan ordered keys and the key is not monotonic |
| Hash partitioning | Even spread for any key distribution | Range queries scatter to all shards | Access is mostly by exact key |
| Consistent hashing with vnodes | About 1/(N+1) of data moves per added node, spread evenly | Ring metadata, slightly more complex routing | Membership changes often, as in caches and Dynamo-style stores |
| Fixed number of partitions | Minimal, operator-controlled moves; simple map | Partition count chosen up front | Sharded databases with planned growth |
| Local secondary index | Cheap local writes | Index queries hit every shard | Index queries are rare or always include the partition key |
| Global secondary index | Index queries hit one partition | Cross-shard index writes, usually lagging | Index queries are frequent and can tolerate slight lag |
| Splitting a hot key | Spreads one key's writes over many nodes | Reads fan in, values can be briefly stale | One key's write rate exceeds one node's capacity |

Failure modes:

- **Monotonic key hot spot:** range-partitioned timestamps send all writes to one partition.
- **Celebrity key:** one key exceeds one node; adding nodes does nothing.
- **Rebalancing storm:** automatic moves during overload add load to the busiest nodes.
- **Stale routing:** an old partition map sends writes to a node that no longer owns them.
- **Cross-shard invariants:** "username is globally unique" breaks without a global index or coordination.

## Common mistakes

- **Sharding too early:** you take on routing, cross-shard queries and rebalancing before you need them. Exhaust vertical scaling, replicas and caching first, and shard when estimates say a single primary will not fit.
- **Choosing a key that hot queries do not include:** every common request becomes scatter-gather. Pick the key from the access-pattern table (lesson 06).
- **Using `hash % N` for a cluster that grows:** adding a node moves most of the data. Use consistent hashing or a fixed partition count.
- **Ignoring hot keys:** a perfect hash spread still has celebrity keys. Measure top keys and have a split or cache strategy ready.
- **Assuming secondary indexes are free:** a global index adds cross-shard writes, a local one adds fan-out reads. Decide which, per index.

## In an interview

Partitioning comes up whenever the numbers exceed one machine ("how do you store 50 TB?"). A strong answer:

1. Shows from estimates why one machine is not enough (storage, write rate, or both).
2. Picks a partition key from the hot access patterns and checks for skew.
3. Chooses hash or range and explains the effect on range queries.
4. Explains how keys map to nodes so that adding a node moves little data (consistent hashing with vnodes, or fixed partitions).
5. Names the hot-key and cross-shard cases and how they are handled.

Likely follow-ups:

- **"One key gets 100 times the traffic. What do you do?"** Split writes across sub-keys and sum on read with a short cache, or replicate and cache it for reads, depending on whether it is write-hot or read-hot.
- **"How do you query by a field that is not the partition key?"** A local index with scatter-gather if rare, or a global index (accepting lag) if frequent.

## Practice

1. A cache cluster grows from 9 to 10 nodes. What fraction of keys moves under `hash % N`, and under consistent hashing with vnodes?

> [!TIP]
> **Answer:** Under `hash % N`, a key stays with probability 1 / (N + 1) = 1/10, so 90% move and most cache entries become misses at once. Under consistent hashing, about 1/10 of keys move, all to the new node, and 90% of the cache stays warm.

2. A telemetry system partitions by `device_id` with hash partitioning. One factory gateway device sends 40,000 points per second; a partition handles 10,000 writes per second. Propose a key change.

> [!TIP]
> **Answer:** Add a bucket to the key: `(device_id, bucket)` with bucket = a random number from 0 to 7, giving 8 sub-partitions at about 5,000 writes per second each. Reads for that device query all 8 buckets and merge by time. Apply it to known heavy devices only, or use a smaller bucket count for everyone if reads can afford the fan-out.

## Recap

- Partition when one machine cannot hold the data or take the writes; replicas do not add write capacity.
- The partition key decides which queries hit one shard; choose it from the hot access patterns.
- Range partitioning keeps scans cheap but suffers with monotonic keys; hash partitioning spreads load but scatters range queries.
- `hash % N` moves N/(N+1) of the data when a node is added; consistent hashing moves about 1/(N+1).
- Virtual nodes even out load (spread roughly 1/√k) and spread a joining node's intake across all nodes.
- Hot keys need their own fix: split write-hot keys, cache or replicate read-hot keys.
- Scatter-gather inherits the slowest shard's latency; avoid fan-out on hot paths.

## Further reading

- [Consistent Hashing and Random Trees](https://dl.acm.org/doi/10.1145/258533.258660): the original consistent hashing paper, written for distributed web caches.
- [A Fast, Minimal Memory, Consistent Hash Algorithm](https://arxiv.org/abs/1406.2294): jump consistent hash, a five-line alternative to rings for numbered shards.
- [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): a production ring with virtual nodes and the partitioning strategies the authors compared.
- [DynamoDB: Designing partition keys](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html): first-party guidance on key cardinality and write sharding with suffixes.
- [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/): why fan-out amplifies tail latency, and hedged requests as a fix.
