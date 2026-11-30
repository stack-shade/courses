---
title: "Design a distributed key-value store"
slug: "03-distributed-key-value-store"
number: 3
level: "intermediate"
summary: "Build a horizontally scalable, highly available key-value store with consistent hashing, quorum replication, conflict handling and an LSM storage engine."
afterLesson: "10-partitioning-and-sharding"
estimatedMinutes: 60
status: "review"
sources:
  - title: "DeCandia et al., Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "Apache Cassandra documentation: Dynamo-style architecture"
    url: "https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html"
  - title: "Chang et al., Bigtable: A Distributed Storage System for Structured Data (OSDI 2006)"
    url: "https://static.googleusercontent.com/media/research.google.com/en//archive/bigtable-osdi06.pdf"
  - title: "Ongaro and Ousterhout, In Search of an Understandable Consensus Algorithm (Raft)"
    url: "https://raft.github.io/raft.pdf"
  - title: "RocksDB wiki"
    url: "https://github.com/facebook/rocksdb/wiki"
---

## The problem

A product team stores shopping carts, user sessions and feature-flag overrides. Each is a small blob looked up by a single key. They started with one relational database. Now the data is 2 TB, the table sees 250,000 operations per second at peak, and the database primary is the bottleneck: vertical scaling has run out, and a primary failover takes the cart offline for a minute during the busiest hour of the year.

They do not need joins or multi-row transactions for this data. They need:

- `get(key)` and `put(key, value)`, fast, at any scale.
- Writes that keep working when a machine or a whole availability zone (AZ) fails.
- The ability to add machines and have data spread onto them automatically.

This is a **distributed key-value store**. Designing one forces you to combine almost everything in the data and distributed-systems modules: [Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md), [Replication](../../lessons/09-replication/index.md), [Storage engines and indexes](../../lessons/08-storage-engines-and-indexes/index.md), [Consistency models and CAP](../../lessons/18-consistency-models-and-cap/index.md), and [Time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md).

The design here follows the leaderless, Dynamo-style family described in the 2007 Dynamo paper and used, with variations, by Cassandra and similar systems. In the trade-offs section we compare it with the leader-per-shard, consensus-based family (Raft groups per range), because choosing between them is the most important decision in this design.

## Requirements

### Functional requirements

- `GET key` returns the latest value (subject to the consistency level chosen).
- `PUT key value` creates or replaces a value. Optional TTL.
- `DELETE key`.
- Conditional put: "write only if the version I read is still current" (compare-and-set), for clients that need it.
- Keys up to 256 bytes; values up to 1 MB, typically about 1 KB.

### Non-functional requirements

| Attribute | Target |
|---|---|
| Latency | p99 under 10 ms for reads and writes within a region |
| Availability | 99.99% for writes; keep accepting writes when one AZ is down |
| Durability | No acknowledged write lost if any single node or AZ fails |
| Scale | Linear growth by adding nodes; no downtime to add or remove them |
| Consistency | Tunable per request: fast eventual reads, or quorum reads that see acknowledged quorum writes |

### What we will not build

- Range scans across keys and secondary indexes. (Hash partitioning makes these expensive; we discuss range partitioning as an alternative.)
- Multi-key transactions.
- Cross-region replication in the first version (it appears in Evolution).

The riskiest requirement is **"keep accepting writes during failures" together with "do not lose acknowledged writes"**. Those two push us toward replication with quorums, and the CAP trade-off becomes concrete: during a partition, we choose availability for writes, and we must have a plan for conflicting versions.

## Estimates

Illustrative assumptions:

- 2 billion keys, average value 1 KB, average key 50 bytes.
- Peak 200,000 reads/s and 50,000 writes/s.
- Replication factor N = 3, one replica per AZ.

**Raw and replicated data**

- 2 × 10^9 × ~1.05 KB ≈ **2.1 TB** raw.
- × 3 replicas ≈ **6.3 TB**.

**Disk per node**

- An LSM storage engine has space amplification from obsolete versions waiting for compaction. Budget 1.3×: 6.3 × 1.3 ≈ **8.2 TB**.
- Keep disks at most 50% full, so compaction and node rebuilds have room: 8.2 / 0.5 ≈ **16.4 TB** of raw disk.
- With 2 TB of NVMe per node, that is 9 nodes for capacity. We choose **12 nodes, 4 per AZ**, for throughput and so that losing one node shifts only a small share of load.

**Throughput per node**

- Writes: 50,000/s × 3 replicas = 150,000 replica writes/s; / 12 nodes = **12,500 writes/s per node**.
- Reads at quorum (R = 2): 200,000 × 2 = 400,000 replica reads/s; / 12 = **33,000 reads/s per node**. Many will be served from memory caches.
- These are comfortable numbers for NVMe-backed nodes, which is why we have headroom to lose an AZ: losing 4 of 12 nodes raises per-node load by 50%.

**Network**

- Client write ingress: 50,000 × 1 KB = 50 MB/s. Replication fan-out: × 3 = **150 MB/s** inside the cluster, plus compaction and repair traffic. A 10 Gb/s NIC (about 1.25 GB/s) per node is plenty.

**Memory**

- Each node holds 6.3 TB / 12 ≈ 525 GB of data, about 500 M key versions.
- Bloom filters at 10 bits per key: 500 M × 10 bits ≈ **625 MB per node**, which gives roughly a 1% false-positive rate. They must stay in memory.
- The rest of RAM is block cache and memtables.

## API

The store exposes a small API. We show it as HTTP+JSON for readability; a production system would usually use a binary protocol or gRPC.

```http
GET /v1/kv/cart:8812?consistency=quorum HTTP/1.1
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "key": "cart:8812",
  "value": "eyJpdGVtcyI6WyJza3UtMTEiXX0=",
  "version": "1795947300125-n07-000183"
}
```

```http
PUT /v1/kv/cart:8812?consistency=quorum HTTP/1.1
If-Match: "1795947300125-n07-000183"
Content-Type: application/json

{ "value": "eyJpdGVtcyI6WyJza3UtMTEiLCJza3UtNDIiXX0=", "ttl_seconds": 2592000 }
```

```http
HTTP/1.1 200 OK

{ "version": "1795947311402-n02-000019" }
```

| Parameter or status | Meaning |
|---|---|
| `consistency=one` | Return after 1 replica responds: fastest, may be stale |
| `consistency=quorum` | Return after 2 of 3 replicas respond: read and write quorums overlap |
| `consistency=all` | Wait for all 3; fails if any replica is down |
| `If-Match` | Conditional write; `412 Precondition Failed` if the version changed |
| `404 Not Found` | No live value (never written, deleted, or expired) |
| `503 Service Unavailable` | Not enough replicas reachable for the requested consistency |

The `version` is opaque to clients. Internally it is a hybrid timestamp plus node ID plus a counter, which makes versions unique and roughly time ordered. A note on honesty: in a leaderless store, `If-Match` is only safe if conditional writes go through a coordination step (Cassandra uses Paxos for its "lightweight transactions"). We discuss this in the deep dives.

## Data model

There are three kinds of data: user records on disk, cluster metadata, and in-memory structures.

**Record format** in the storage engine:

| Field | Size | Notes |
|---|---|---|
| key | up to 256 B | sort key within an SSTable |
| version | 16 B | hybrid timestamp, node ID, counter |
| flags | 1 B | live value or **tombstone** (a delete marker) |
| expires_at | 8 B | optional TTL |
| value | up to 1 MB | opaque bytes |

Deletes write a tombstone rather than removing data, because a replica that missed the delete would otherwise "resurrect" the old value during repair. Tombstones are purged only after a grace period long enough for repair to have run everywhere (Cassandra's `gc_grace_seconds` defaults to 10 days).

**Cluster metadata** (the ring): which node owns which token ranges.

| Token range (start, end] | Replicas (preference list) |
|---|---|
| (0, 1.4 × 10^18] | n03 (AZ-a), n07 (AZ-b), n10 (AZ-c) |
| (1.4 × 10^18, 2.9 × 10^18] | n05 (AZ-b), n11 (AZ-c), n01 (AZ-a) |
| ... | ... |

Every node keeps a copy of this table, learned through gossip. Clients can cache it too, so they send requests straight to a replica.

## High-level design

```mermaid
flowchart LR
  CL["Client library"] --> CO["Coordinator node"]
  CO --> R1["Replica AZ-a"]
  CO --> R2["Replica AZ-b"]
  CO --> R3["Replica AZ-c"]
  R1 --- G["Gossip: membership and ring"]
  R2 --- G
  R3 --- G
  R1 --> E1["Storage engine: WAL, memtable, SSTables"]
  AE["Anti-entropy repair"] --> R2
  AE --> R3
```

Every node is identical; there is no special leader for the cluster. For each request:

1. The client hashes the key to a token and picks a **coordinator**, ideally one of the key's replicas.
2. The coordinator looks up the **preference list**: the N = 3 nodes that own the token, chosen in different AZs.
3. It sends the operation to all three and waits for W (writes) or R (reads) responses.
4. Background processes repair divergence: **hinted handoff** for short outages, **read repair** when a read sees stale replicas, and **anti-entropy** with Merkle trees for everything else.

```anim
{
  "type": "graph",
  "title": "A quorum write with N = 3 and W = 2",
  "nodes": [
    {
      "id": "cl",
      "label": "Client",
      "col": 0,
      "row": 2
    },
    {
      "id": "co",
      "label": "Coordinator",
      "col": 2,
      "row": 2
    },
    {
      "id": "a",
      "label": "Replica AZ-a",
      "col": 4,
      "row": 0
    },
    {
      "id": "b",
      "label": "Replica AZ-b",
      "col": 4,
      "row": 2
    },
    {
      "id": "c",
      "label": "Replica AZ-c",
      "col": 4,
      "row": 4
    }
  ],
  "edges": [
    {
      "from": "cl",
      "to": "co",
      "label": "PUT"
    },
    {
      "from": "co",
      "to": "a"
    },
    {
      "from": "co",
      "to": "b"
    },
    {
      "from": "co",
      "to": "c"
    },
    {
      "from": "co",
      "to": "cl",
      "label": "200 OK"
    }
  ],
  "frames": [
    {
      "active": [
        "cl",
        "co"
      ],
      "edges": [
        [
          "cl",
          "co"
        ]
      ],
      "caption": "The client hashes the key and sends the PUT to a coordinator."
    },
    {
      "active": [
        "co",
        "a",
        "b",
        "c"
      ],
      "edges": [
        [
          "co",
          "a"
        ],
        [
          "co",
          "b"
        ],
        [
          "co",
          "c"
        ]
      ],
      "caption": "The coordinator sends the write to the three replicas on the preference list."
    },
    {
      "active": [
        "co",
        "a",
        "b"
      ],
      "edges": [
        [
          "co",
          "a"
        ],
        [
          "co",
          "b"
        ]
      ],
      "status": {
        "a": "ack",
        "b": "ack",
        "c": "slow"
      },
      "caption": "Two replicas acknowledge; the replica in AZ-c is slow."
    },
    {
      "active": [
        "cl",
        "co"
      ],
      "edges": [
        [
          "co",
          "cl"
        ]
      ],
      "status": {
        "a": "ack",
        "b": "ack",
        "c": "slow"
      },
      "caption": "W = 2 is met, so the client gets 200 OK without waiting."
    },
    {
      "active": [
        "c"
      ],
      "edges": [],
      "status": {
        "a": "v2",
        "b": "v2",
        "c": "repaired"
      },
      "caption": "Hinted handoff, read repair or anti-entropy later bring AZ-c up to date."
    }
  ]
}
```

Notice that the client waits for the second-fastest replica, not the slowest, and the lagging replica is fixed in the background.

Membership and failure detection use **gossip**: every second, each node exchanges state with a few random peers, so news of a join or failure reaches all 12 nodes within a few rounds. Cassandra uses a phi accrual failure detector, which turns heartbeat timing into a suspicion level instead of a binary "dead or alive".

## Deep dives

### Partitioning with consistent hashing and virtual nodes

We hash each key (for example with Murmur3 or a similar fast hash) into a 64-bit token space arranged as a ring. Each node owns several **virtual nodes** (tokens) on the ring and stores keys whose tokens fall in the ranges ending at its tokens. Replicas are the next distinct nodes clockwise, skipping nodes in an AZ already used.

```mermaid
flowchart LR
  K["key cart:8812"] --> H["hash to token 2.1e18"]
  H --> T["Ring lookup: next token clockwise"]
  T --> P1["Primary: n05 in AZ-b"]
  P1 --> P2["Next distinct AZ: n11 in AZ-c"]
  P2 --> P3["Next distinct AZ: n01 in AZ-a"]
```

Why virtual nodes? With one token per node, a new node takes load from exactly one neighbour, and ranges are uneven. With many tokens per node, each node's share is the sum of many small ranges, so load evens out, and a new node takes a little from every existing node. Cassandra 4.0 lowered its default from 256 to 16 tokens per node, combined with a token allocation algorithm that keeps balance good with fewer tokens; fewer tokens make repair and streaming cheaper.

**Rebalancing cost**, worked: going from 12 to 13 nodes, the new node takes about 1/13 ≈ 7.7% of the data. That is 6.3 TB × 0.077 ≈ **485 GB** streamed from existing nodes. Throttled to 200 MB/s so client latency is not hurt, that takes about 485,000 MB / 200 MB/s ≈ **40 minutes** (illustrative). The [consistent hashing lab](../../labs/04-consistent-hashing/README.md) lets you measure the movement yourself.

Compare with naive `hash(key) mod N`: changing N from 12 to 13 moves about 12/13 ≈ 92% of keys. That is why nobody uses modulo placement for a store that grows.

```anim
{
  "type": "bars",
  "title": "Keys moved when growing from 12 to 13 nodes",
  "unit": "% of keys",
  "max": 100,
  "frames": [
    {
      "bars": [
        {
          "label": "hash mod N",
          "value": 0
        },
        {
          "label": "consistent hash",
          "value": 0
        }
      ],
      "caption": "Start with 12 nodes holding 6.3 TB of replicated data."
    },
    {
      "bars": [
        {
          "label": "hash mod N",
          "value": 92
        },
        {
          "label": "consistent hash",
          "value": 0
        }
      ],
      "highlight": [
        "hash mod N"
      ],
      "caption": "With modulo placement, adding node 13 moves about 92% of keys."
    },
    {
      "bars": [
        {
          "label": "hash mod N",
          "value": 92
        },
        {
          "label": "consistent hash",
          "value": 7.7
        }
      ],
      "highlight": [
        "consistent hash"
      ],
      "caption": "With consistent hashing the new node takes only 7.7%, about 485 GB."
    }
  ]
}
```

Notice that consistent hashing moves only the share the new node owns, which turns a full reshuffle into about 40 minutes of throttled streaming.

### Replication and quorums

With N = 3, the client picks R and W per request. The rule from [Replication](../../lessons/09-replication/index.md): if **R + W > N**, every read quorum overlaps every write quorum in at least one replica, so a quorum read sees the latest quorum-acknowledged write (assuming no concurrent writes and no sloppy quorum).

| Setting | R | W | Read latency | Write latency | Tolerates for writes | Overlap |
|---|---|---|---|---|---|---|
| Fast and loose | 1 | 1 | fastest replica | fastest replica | 2 nodes down | No |
| Balanced (default) | 2 | 2 | 2nd fastest | 2nd fastest | 1 node down | Yes |
| Read-heavy | 1 | 3 | fastest | slowest | 0 nodes down | Yes |

Quorums also cut tail latency: waiting for the 2 fastest of 3 replicas hides one slow replica entirely.

```mermaid
sequenceDiagram
  participant C as Client
  participant CO as Coordinator
  participant A as Replica A
  participant B as Replica B
  participant D as Replica C
  C->>CO: PUT cart:8812, W=2
  CO->>CO: Assign version v2
  par Replicate
    CO->>A: write v2
    CO->>B: write v2
    CO->>D: write v2
  end
  A-->>CO: ack
  B-->>CO: ack
  CO-->>C: 200 OK, version v2
  Note over D: Slow or down, later fixed by hint or repair
  C->>CO: GET cart:8812, R=2
  CO->>A: read
  CO->>D: read
  A-->>CO: v2
  D-->>CO: v1
  CO-->>C: v2
  CO->>D: Read repair, write v2
```

Read the second half carefully: the coordinator got v2 and v1, returned the newer one, and then fixed the stale replica. That is **read repair**.

**Sloppy quorum and hinted handoff.** If replica C is down during a write, a strict quorum still succeeds with A and B. If two replicas are down, a strict quorum fails. A **sloppy quorum** instead writes to the next healthy node on the ring, which stores the data with a **hint** ("this belongs to C") and hands it back when C returns. This raises write availability, but it breaks the R + W > N guarantee: a quorum read might not touch the node holding the hint. Dynamo used sloppy quorums; Cassandra uses hints only as a repair aid and does not count them toward the consistency level. Be explicit about which one you mean.

**Anti-entropy.** Hints expire (Cassandra's default hint window is 3 hours), and read repair only fixes keys that get read. For everything else, replicas periodically compare **Merkle trees**: each replica hashes its key range into a tree; comparing roots finds whether anything differs, and walking down finds which sub-ranges, so only differing data is streamed.

### Versions and conflicts

With leaderless writes, two clients can write the same key at the same time through different coordinators. Replicas can then hold different values with no single "latest". We have three options.

| Strategy | How it decides | Gains | Costs |
|---|---|---|---|
| Last-write-wins (LWW) by timestamp | Highest timestamp wins | Simple, no client involvement | Concurrent writes are silently lost; clock skew can make an older write win |
| Vector clocks with siblings | Track causality per key; return all concurrent versions to the client to merge | No silent loss | Clients must merge; versions grow; harder API |
| CRDTs | Data types with merge rules that always converge (counters, sets, maps) | Automatic, lossless merges | Only works for data that fits a CRDT type |

The Dynamo paper's shopping cart used vector clocks and client-side merges, which is why deleted items could occasionally reappear: merging two carts by union resurrects an item removed in only one branch.

We choose **LWW with hybrid logical clock timestamps** as the default, plus a **conditional write path** for keys that need safety:

- HLC timestamps stay close to wall-clock time but never go backwards on a node and always exceed timestamps the node has seen from others ([Time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md)). This limits, but does not remove, skew problems.
- For a compare-and-set, the coordinator runs a consensus round (Paxos or Raft) among the key's replicas so only one conditional writer wins. This costs extra round trips (Cassandra's lightweight transactions take several), so it is opt-in.

Be honest in an interview: **LWW loses data under concurrent writes**. If that is unacceptable for a data type, use a CRDT or the conditional path.

### The storage engine: an LSM tree

Each node runs a log-structured merge tree, in the style of Bigtable's tablet servers and engines like RocksDB ([Storage engines and indexes](../../lessons/08-storage-engines-and-indexes/index.md)).

```mermaid
flowchart TD
  W["Write"] --> WAL["Append to write-ahead log"]
  WAL --> MT["Insert into memtable"]
  MT -->|"memtable full, about 64 MB"| FL["Flush to immutable SSTable"]
  FL --> L0["Level 0 SSTables"]
  L0 -->|"compaction"| L1["Level 1 and beyond, sorted and merged"]
  RD["Read"] --> MT
  RD --> BF["Bloom filter per SSTable"]
  BF --> L0
  BF --> L1
```

The write path is all sequential I/O: append to the log (and `fsync` per group of writes, so several writes share one flush), then update an in-memory sorted map. That is why LSM engines handle 12,500 writes/s per node comfortably.

The read path checks the memtable, then SSTables from newest to oldest. **Bloom filters** let a read skip SSTables that definitely do not contain the key, so most reads touch one or two files. **Compaction** merges SSTables, drops overwritten versions and expired tombstones, and keeps read cost bounded. Its cost is write amplification: the same byte may be rewritten many times as it moves down levels. Leveled compaction favours reads and space; size-tiered compaction favours write throughput. For our read-heavy, small-value workload, leveled compaction is the better default.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| One node down | Its ranges have 2 of 3 replicas; quorum operations still succeed | Hints for the outage; replace or restart; rebuild with streaming if the disk is lost |
| One AZ down | Every range loses exactly one replica | Placement guarantees one replica per AZ; capacity planned for +50% load |
| Hot key | One key gets 50,000 reads/s; its 3 replicas saturate | Client-side or proxy caching; read at `one` from any replica; split the value if it is a large collection |
| Large partition | A value or collection grows to hundreds of MB | Enforce the 1 MB value limit; model big collections as many keys |
| Tombstone build-up | Reads scan thousands of tombstones and slow down | Avoid delete-heavy queue-like patterns; tune compaction; alert on tombstones per read |
| Clock skew | LWW picks an older write | HLC timestamps; NTP monitoring; conditional writes for critical keys |
| Compaction falling behind | SSTable count rises, reads slow, disk fills | Keep disks under 50%; throttle writes when backlog grows |
| Zombie data | A replica offline longer than the tombstone grace period returns and resurrects deleted data | Never bring back a node offline longer than `gc_grace`; rebuild it instead |

The last row is subtle and worth explaining in an interview: it shows you understand why tombstones exist and why their lifetime matters.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Leaderless with quorums (our choice) | Writes survive node and AZ loss; no election pauses; low tail latency | Conflicts, repair machinery, weaker guarantees | High write volume, availability over strict consistency |
| Raft group per range | Linearizable keys, conditional writes, range scans | Election pauses, leader hot spots, majority needed | Correctness-critical data, transactions |
| Single primary with replicas | Simple, strong, familiar | Vertical write ceiling; failover downtime | Under a few TB and a few tens of thousands of writes/s |
| Hash partitioning | Even load, no hot ranges from sequential keys | No efficient range scans | Point lookups |
| Range partitioning | Efficient scans, easy splits | Sequential keys create a hot range | Time-ordered or prefix queries |
| Leveled compaction | Lower read and space amplification | More write amplification | Read-heavy workloads |
| Size-tiered compaction | Lower write amplification | More space and read amplification | Write-heavy workloads |

### The other family: a consensus group per range

Systems such as Spanner, CockroachDB and TiKV take a different path. Keys are split into **ranges** (for example 64 to 512 MB each). Each range is a Raft group of 3 replicas with one leader. All writes for that range go through its leader and are committed when a majority has them in the log ([Consensus and coordination](../../lessons/19-consensus-and-coordination/index.md)).

| Property | Leaderless (our design) | Raft per range |
|---|---|---|
| Consistency | Tunable, eventual by default | Linearizable per key |
| Conflicts | LWW or siblings | None: the log orders writes |
| Write availability during failures | Any W replicas, even with sloppy quorum | Needs a majority and a leader; leader election takes about one election timeout |
| Latency | One round trip to W fastest replicas | Leader to majority; reads usually go to leader or use leases |
| Range scans | Expensive with hash partitioning | Natural with range partitioning |
| Operational complexity | Repair processes, tombstones | Range splits and merges, leader balancing |

If the product team needs compare-and-set on every cart update, or range scans, the Raft-per-range design is the better fit. For high-volume writes that must never block and can tolerate LWW, the leaderless design wins. Many teams today choose the consensus design by default and reach for leaderless only when write availability dominates.

## Evolution

**At 10× (20 B keys, 2.5 M operations/s).**

- About 120 nodes. Gossip and the ring still work at this size, but repair becomes a scheduled, continuous job rather than an occasional one.
- Add a cache tier in front for the hottest keys ([Caching](../../lessons/13-caching/index.md)), because hot keys, not total volume, become the first limit.
- Tier cold data: keep recent SSTables on NVMe and move old levels to cheaper disks or object storage, if the engine supports it.

**At 100× (200 B keys, multiple regions).**

- Run several independent clusters (**cells**) behind a routing layer, instead of one giant ring. A bad config push or a gossip storm then affects one cell, not everyone ([Architecture styles](../../lessons/27-architecture-styles/index.md)).
- Replicate across regions asynchronously with local quorums (`LOCAL_QUORUM` in Cassandra terms), so a write waits only for replicas in its own region. Cross-region conflicts use the same LWW or CRDT rules ([Multi-region architecture](../../lessons/26-multi-region-architecture/index.md)).
- Revisit the consistency choice per data type: some data may move to a consensus-based store where conflicts are unacceptable.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Value sizes, read/write mix, consistency needs, scans or point lookups, failure tolerance (node or AZ), single region? |
| 5–10 | Estimate | 2.1 TB raw, 6.3 TB replicated, 16 TB of disk, 12 nodes; 12,500 writes/s and 33,000 reads/s per node |
| 10–14 | API | get, put, delete, consistency parameter, version, conditional put, 503 when quorum is unreachable |
| 14–18 | Data | Record with version and tombstone; ring metadata; why tombstones exist |
| 18–24 | High level | Coordinator, preference list, gossip, repair processes |
| 24–40 | Deep dives | Consistent hashing with the rebalancing math; quorum sequence with read repair; LWW versus vector clocks; LSM read and write path; leaderless versus Raft |
| 40–45 | Wrap-up | Hot keys, tombstones, zombie data; cells and multi-region at 100× |

Likely follow-ups:

- **"With R = W = 2, can a client still read stale data?"** Yes, in edge cases: concurrent writes resolved by LWW, sloppy quorums, or a read racing a write that has reached only one replica. R + W > N gives overlap, not linearizability.
- **"How do you detect that a node is dead?"** Gossip heartbeats plus a phi accrual detector, with a suspicion threshold. A suspected node is routed around but not removed from the ring until an operator or an automated policy decides, because removal triggers expensive streaming.
- **"How would you add a node?"** It picks tokens, announces itself via gossip, streams its ranges from current owners while they keep serving, and only then starts serving reads.

## Further reading

- [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): the original paper behind consistent hashing with virtual nodes, sloppy quorums, hinted handoff and vector clocks in a production store.
- [Apache Cassandra: Dynamo-style architecture](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html): how one widely used system adapted the Dynamo ideas, including tokens, replication strategies and consistency levels.
- [Bigtable (OSDI 2006)](https://static.googleusercontent.com/media/research.google.com/en//archive/bigtable-osdi06.pdf): the memtable, SSTable and compaction design that most LSM engines descend from, with range partitioning into tablets.
- [Raft paper](https://raft.github.io/raft.pdf): the consensus algorithm used by most "group per range" stores; read it to understand the alternative family.
- [RocksDB wiki](https://github.com/facebook/rocksdb/wiki): practical detail on LSM compaction styles, Bloom filters and write amplification.
