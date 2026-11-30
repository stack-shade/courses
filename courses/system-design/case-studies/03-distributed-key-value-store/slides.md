---
title: "Design a distributed key-value store"
subtitle: "Case study 3: partitioning, quorums, conflicts and LSM trees"
---

<!-- layout: title -->
# Design a distributed key-value store
Partitioning, quorums, conflicts and the storage engine underneath

???
This case study builds the kind of store that sits under carts, sessions and feature flags at scale. It pulls together partitioning, replication, consistency and storage engines. We will follow the leaderless Dynamo-style design, then compare it with the consensus-per-range family.

---

<!-- layout: bullets -->
# Requirements
- `get`, `put`, `delete`, optional TTL and conditional put
- Values up to **1 MB**, typically about 1 KB
- p99 under **10 ms** within a region
- Keep accepting writes when a node or an AZ fails
- Tunable consistency per request

???
The API is tiny, which lets us spend all our time on the distributed parts. The riskiest pair of requirements is keep writing during failures and never lose an acknowledged write. That pushes us toward replicated quorums, and it means we need a plan for conflicting versions.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **6.3 TB** replicated data: 2 B keys × 1 KB × 3
- **16 TB** of disk at 1.3× LSM overhead and 50% full
- **12 nodes**, 4 per AZ, 2 TB NVMe each
- **12,500 writes/s** and **33,000 reads/s** per node

???
Two billion one-kilobyte values give about two terabytes raw and six with three replicas. LSM engines keep old versions until compaction, and we keep disks half empty for compaction and rebuilds. Twelve nodes give us throughput headroom and survive losing a whole AZ, which raises per-node load by fifty percent.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  CL["Client"] --> CO["Coordinator"]
  CO --> A["Replica AZ-a"]
  CO --> B["Replica AZ-b"]
  CO --> C["Replica AZ-c"]
  A --- G["Gossip ring state"]
  B --- G
  C --- G
```
Every node is equal; any node can coordinate.

???
There is no cluster-wide leader. The client hashes the key and sends the request to a coordinator, which forwards it to the three replicas on the key's preference list, one per AZ. Nodes learn membership and ring ownership through gossip.

---

<!-- layout: anim -->
# A quorum write, step by step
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
W = 2 of N = 3: the slowest replica never blocks the client.

???
The client sends the write to a coordinator, which forwards it to all three replicas, one per AZ. Two replicas acknowledge, and that meets W equals two, so the client gets its answer. The slow replica in AZ-c catches up later through hinted handoff, read repair or anti-entropy.

---

<!-- layout: compare -->
# Placing keys
## hash mod N
- 12 to 13 nodes moves about **92%** of keys
- Uneven when node sizes differ
## Consistent hashing with vnodes
- 12 to 13 nodes moves about **7.7%**
- About 485 GB, roughly 40 min at 200 MB/s
- Many small ranges even out load

???
Modulo placement reshuffles almost everything when the node count changes. Consistent hashing only moves the share the new node takes over. Virtual nodes give each machine many small ranges, so load is balanced and a new node takes a little from everyone. Cassandra 4.0 defaults to sixteen tokens per node.

---

<!-- layout: compare -->
# Choosing R and W with N = 3
## R = 2, W = 2
- Read and write quorums overlap
- Survives one replica down
- Waits for the 2nd fastest replica
## R = 1, W = 1
- Fastest possible
- No overlap, reads may be stale
- Survives two replicas down for writes

???
The rule is R plus W greater than N. With two and two, every read touches at least one replica that saw the latest quorum write. A nice side effect is tail latency: waiting for two of three hides one slow replica. One and one is fast but gives up the overlap.

---

<!-- layout: diagram -->
# Quorum read with read repair
```mermaid
sequenceDiagram
  participant C as Client
  participant CO as Coordinator
  participant A as Replica A
  participant D as Replica C
  C->>CO: GET cart:8812, R=2
  CO->>A: read
  CO->>D: read
  A-->>CO: v2
  D-->>CO: v1
  CO-->>C: v2
  CO->>D: write v2
```

???
The coordinator gets two answers that disagree. It returns the newer version to the client and writes that version back to the stale replica. That is read repair. It only fixes keys that are read, which is why we also need hinted handoff and Merkle-tree anti-entropy.

---

<!-- layout: bullets -->
# Keeping replicas in sync
- **Hinted handoff**: a peer holds writes for a down node
- **Read repair**: fix stale replicas found during reads
- **Merkle trees**: compare range hashes, stream only differences
- **Sloppy quorum** raises availability but breaks R + W > N

???
These three mechanisms cover different time scales: hints for short outages, read repair for hot keys, and Merkle-tree anti-entropy for everything else. Be precise about sloppy quorums: counting a stand-in node toward the quorum improves write availability, but a later quorum read may miss the hinted write.

---

<!-- layout: compare -->
# Resolving concurrent writes
## Last write wins
- Highest timestamp kept, simple API
- Concurrent writes silently lost
- Clock skew can pick the older write
## Siblings or CRDTs
- Vector clocks keep concurrent versions
- Client or data type merges them
- No silent loss, harder to use

???
Leaderless stores must answer what happens when two coordinators accept writes to the same key at the same time. Last write wins is simple and lossy. Vector clocks and CRDTs keep every concurrent update and merge them. We default to last write wins with hybrid logical clocks, and add an opt-in consensus path for compare-and-set.

---

<!-- layout: diagram -->
# Inside a node: the LSM tree
```mermaid
flowchart LR
  W["Write"] --> WAL["WAL append"]
  WAL --> MT["Memtable"]
  MT --> SST["SSTables"]
  SST --> CMP["Compaction"]
  R["Read"] --> MT
  R --> BF["Bloom filters"]
  BF --> SST
```
Sequential writes; Bloom filters keep reads to one or two files.

???
Writes append to a log and go into a sorted in-memory table, which flushes to immutable files. Reads check memory first, then use Bloom filters to skip files that cannot hold the key. Compaction merges files and drops old versions, trading write amplification for bounded read cost.

---

<!-- layout: statement -->
# Deletes are writes
A tombstone stops a replica that missed the delete from resurrecting old data.

???
If we simply removed the data, anti-entropy would see the old value on a replica that missed the delete and copy it back. So a delete writes a tombstone, which lives for a grace period, ten days by default in Cassandra. A node offline longer than that must be rebuilt, not restarted.

---

<!-- layout: compare -->
# Leaderless versus Raft per range
## Leaderless quorums
- Writes never wait for an election
- Tunable, eventual by default
- Conflicts handled by LWW or merges
## Raft group per range
- Linearizable keys, easy compare-and-set
- Range scans with range partitioning
- Needs a majority and a live leader

???
This is the biggest decision in the design. Consensus-based stores give strong guarantees and natural range scans, at the cost of election pauses and leader hot spots. Leaderless stores keep writing through failures and tolerate slow replicas. Choose by what the data can tolerate, not by fashion.

---

<!-- layout: bullets -->
# Failure modes and growth
- **Hot key**: cache in front, read at `one`, split large values
- **Tombstone build-up**: avoid queue-like delete patterns
- **10×**: about 120 nodes, continuous repair, cache tier
- **100×**: independent cells, local quorums per region

???
Hot keys and tombstones are the failures that surprise teams most. At ten times the data, the same design holds but repair becomes a continuous job. At a hundred times, we split into independent cells to limit blast radius and replicate across regions asynchronously with local quorums.

---

<!-- layout: quiz -->
# With N = 3, R = 2, W = 2, which statement is true?
- Reads are always linearizable
- A quorum read overlaps any quorum write in at least one replica (correct)
- Writes fail if any single replica is down
- Sloppy quorums keep the overlap guarantee

???
Overlap is what R plus W greater than N buys you. It is not linearizability: concurrent writes and reads racing a partial write can still surprise you. Writes survive one replica down because they need only two. And sloppy quorums explicitly break the overlap, because the stand-in node is not on the normal read path.

---

<!-- layout: recap -->
# Recap
- Consistent hashing with vnodes moves only about 1/N of data
- N = 3 across AZs; R + W > N for overlapping quorums
- Hints, read repair and Merkle trees heal divergence
- LWW is simple but lossy; CRDTs or consensus avoid loss
- LSM engines make writes cheap; tombstones make deletes safe

???
A distributed key-value store is a stack of small, well-understood mechanisms. Partition with consistent hashing, replicate with quorums, heal with repair, and be honest about how conflicts are resolved. Next we build on asynchronous messaging and design a notification system.
