---
theme: default
title: "Replication and partitioning"
info: "StackShade · System Design · Lesson 12"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/12-replication-and-partitioning.md
---

# Replication and partitioning

Lesson 12 · Building blocks

Copy the data. Split the data. Usually both.

<!-- Say: When one database server is not enough, we either copy the data to more machines, split it across more machines, or both. Each brings its own failure modes. -->

---

# One server, three problems

- 30,000 reads/s: CPU saturated
- 2 TB: disk filling
- Power supply dies: 40 min outage

<!-- Say: Reads and availability are solved by replication. Storage and write capacity are solved by partitioning. Different problems, different tools. -->

---

# Mental model: the library

<v-clicks>

- **Replication**: several copies of the popular book
- Corrections take time to reach every copy
- **Partitioning**: encyclopedia split into volumes A-F, G-M…
- Everyone researching Mozart crowds one shelf

</v-clicks>

<!-- Say: Copies give read capacity and survival, at the price of staleness. Volumes give space, at the price of hotspots. -->

---

# Leader-follower

```mermaid
flowchart LR
  C[App] -->|writes| L[(Leader)]
  C -->|reads| F1[(Follower)]
  C -->|reads| F2[(Follower)]
  L -->|log| F1
  L -->|log| F2
```

Scales reads, not writes. No conflicts.

<!-- Say: All writes go through one leader, which streams its log to followers. The hard part is failover: promoting a follower and making sure the old leader cannot keep writing. -->

---

# Sync vs async

| | Synchronous | Asynchronous |
|---|---|---|
| Write latency | + round trip | Low |
| Loss on failover | None | Last writes |
| Slow follower | Stalls writes | No effect |

Semi-sync: wait for **one of** several followers

<!-- Say: Most production setups are asynchronous or semi-synchronous. Know which you have, because it decides whether acknowledged writes can disappear on failover. -->

---

# Replication lag anomalies

- **Read-your-writes**: edit profile, see old one
- **Monotonic reads**: comment appears, then vanishes
- Fix: read own data from leader, or for N seconds after a write
- Fix: track log position; pin user to one follower

<!-- Say: Lag is usually milliseconds, but under load it can be minutes. Route a user's reads of what they just wrote to the leader. -->

---

# Multi-leader and leaderless

<v-clicks>

- **Multi-leader**: write locally per region; must resolve conflicts
- Last-write-wins silently drops data
- **Leaderless**: write to W of N, read R of N
- `W + R > N` → read overlaps latest write

</v-clicks>

<!-- Say: N equals 3 with W and R both 2 tolerates one replica down for reads and writes. That is the Dynamo design, used by Cassandra and Riak. -->

---

# Range vs hash partitioning

| | Range | Hash |
|---|---|---|
| Range scans | Efficient | Scatter-gather |
| Spread | Depends on key | Even |
| Hotspot | Sequential keys | Single hot keys |

<!-- Say: Partitioning by timestamp with ranges sends every new write to the last partition. Hashing spreads them out but makes range queries ask everyone. -->

---

# The mod N trap

`partition = hash(key) mod N`

4 → 5 nodes: **~80% of keys move**

20 → 24: **~83% move**

<!-- Say: A key stays only if both remainders match, which is rare. Never use mod N for anything you will resize. -->

---

# Consistent hashing

```mermaid
flowchart LR
  K1((hash 0x1A)) --> A[Node A 0x00-0x3F]
  K2((hash 0x77)) --> B[Node B 0x40-0x9F]
  K3((hash 0xC2)) --> C[Node C 0xA0-0xFF]
  D[New node D at 0x60] -.takes part of B.-> B
```

Add a node → only ~1/N of keys move

<!-- Say: Keys belong to the next node clockwise. A new node takes one arc from one neighbour. Virtual nodes smooth out the arcs. The alternative is a fixed large number of partitions moved whole between nodes. -->

---

# Hot partitions

One hot key → one partition, whatever the hash

- Cache in front
- Salt: `celeb#0` … `#9`, merge on read
- Split by finer key: `(user_id, day)`
- Replicas for the hot shard

<!-- Say: Hashing spreads keys, not load on a single key. Salting costs ten reads for that key, so apply it only to keys you know are hot. -->

---

# Rebalancing cost

1,024 fixed partitions, 20 → 24 nodes

~171 partitions move · ~10 TB with RF 3

At 200 MB/s → **~14 hours**

<!-- Say: Moving data competes with live traffic. Throttle it, do it in steps, and be wary of automatic rebalancing that fires during an incident. -->

---

# Secondary indexes

- **Local**: each partition indexes itself → cheap writes, scatter reads
- **Global**: index partitioned by term → one-partition reads, async writes

<!-- Say: Messages partitioned by conversation, queried by sender. Either every partition answers, or a separate index partition answers but may lag behind. -->

---

# Worked sizing

- 20 TB, nodes 2 TB at ≤50% full → 20 partitions
- 12,000 writes/s ÷ 4,000 → only 3 needed
- RF 3 → 600,000 reads/s capacity vs 60,000 needed

<!-- Say: Storage drove the partition count here, not writes. Always check which resource dominates before choosing the number. -->

---

# Recap

- Replication: reads + availability; watch lag and failover
- Partitioning: storage + writes; watch hotspots
- Avoid mod N; use consistent hashing or fixed partitions
- Local vs global index is a read vs write trade

<!-- Say: Copy for reads, split for size, and always ask what happens to a user who reads right after they write. -->

---

# Next

**Lesson 13: Search, media and object storage**

Practise: Lab 07 consistent hashing

<!-- Say: Next we look at data that does not fit in rows: search indexes, and large files in object storage served through CDNs. -->
