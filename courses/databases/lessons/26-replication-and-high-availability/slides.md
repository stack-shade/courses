---
title: "Replication and high availability"
subtitle: "Module 6: Scaling and beyond SQL"
---

<!-- layout: title -->
# Replication and high availability
Copies that keep up, fail over cleanly and never become two primaries.

???
In this lesson we keep extra copies of a database on other machines. We look at what gets copied, when a commit counts as safe, why copies lag, and how to fail over without ending up with two primaries.

---

<!-- layout: numbers -->
# One server, two problems
- **4 hours** to restore from backup after a hardware failure
- **9,000 reads/s** at peak on a server at 85% CPU
- **5%** read growth every month

???
With one server, a hardware failure means a restore that can take hours. And most of the load is reads that a copy could serve. Replication answers both problems, and brings a few new bugs with it.

---

<!-- layout: diagram -->
# The primary's log is a ledger
```mermaid
flowchart LR
    App -->|"writes"| P[(Primary)]
    P -->|"WAL"| R1[(Replica 1)]
    P -->|"WAL"| R2[(Replica 2)]
    App -->|"reads"| R1
    P --> A["WAL archive"]
```
Replicas replay the primary's write-ahead log, always a little behind.

???
Only the primary accepts writes. It writes every change to its write-ahead log, and replicas receive and replay that log. The archive is a separate copy of the log used for backups. Every question today is about this ledger.

---

<!-- layout: compare -->
# Physical versus logical replication
## Physical (streaming)
- Ships WAL page changes
- Whole server, read-only copy
- Same major version only
- Best for HA and read replicas
## Logical
- Ships decoded row changes
- Chosen tables, writable target
- Can cross major versions
- Schema changes applied by hand

???
Physical replication copies the server byte for byte, which is simple and complete but rigid. Logical replication sends row changes for chosen tables through publications and subscriptions. It can feed a newer version, which makes it the usual tool for low-downtime upgrades.

---

<!-- layout: code -->
# Logical replication in PostgreSQL
```sql
-- source (wal_level = logical)
CREATE PUBLICATION orders_pub
  FOR TABLE orders, order_items;

-- target: tables must already exist
CREATE SUBSCRIPTION orders_sub
  CONNECTION 'host=source.internal dbname=shop'
  PUBLICATION orders_pub;
```

???
The source publishes a set of tables. The target subscribes, copies the existing rows, then streams changes. The schema is not copied, so you create the tables yourself and apply later schema changes on both sides.

---

<!-- layout: section -->
# When is a commit safe?
Asynchronous or synchronous replication.

???
The next question is when the primary tells the client that a transaction is committed. The answer decides what you lose in a failover.

---

<!-- layout: diagram -->
# Synchronous commit waits for a standby
```mermaid
sequenceDiagram
    participant C as Client
    participant P as Primary
    participant S as Standby
    C->>P: COMMIT
    P->>S: WAL
    S-->>P: flushed
    P-->>C: COMMIT ok
```
One extra round trip per commit, but the data is on two machines.

???
With synchronous replication the primary waits for a standby to confirm before it answers. Within one data centre that costs about a millisecond. Across regions it costs the full round trip, so every commit gets slower.

---

<!-- layout: bullets -->
# `synchronous_commit` levels
- `local`: only the primary's disk
- `remote_write`: standby's OS has the WAL
- `on`: standby flushed WAL to disk
- `remote_apply`: standby replayed it, reads there are fresh
- Use **`ANY 1 (s1, s2)`** so one standby can be down

???
Each level waits a little further down the standby's pipeline. The default, on, waits for the standby's disk flush. Remote apply waits until queries on the standby can see the change. Always list more candidates than you need, because if no synchronous standby answers, commits wait.

---

<!-- layout: section -->
# Replication lag
Replicas are always somewhat behind.

???
Even a healthy replica is milliseconds behind, and under a batch job it can be minutes behind. That gap produces a very common bug.

---

<!-- layout: anim -->
# A stale read

```anim
{
  "type": "sequence",
  "title": "A stale read from a lagging replica",
  "participants": ["App", "Primary", "Replica"],
  "messages": [
    { "from": "App", "to": "Primary", "label": "UPDATE name = 'Ada'", "caption": "The user saves a new name on the primary." },
    { "from": "Primary", "to": "App", "label": "COMMIT ok", "caption": "The primary commits and replies at once." },
    { "from": "App", "to": "Replica", "label": "SELECT name", "caption": "The reload is routed to a replica." },
    { "from": "Replica", "to": "App", "label": "name = 'Ana' (old)", "caption": "The replica has not replayed the change yet." },
    { "from": "Primary", "to": "Replica", "label": "WAL: name = 'Ada'", "caption": "About 300 ms later the replica catches up." }
  ]
}
```

???
The user saves a name, and the primary commits immediately. The page reloads and the read goes to a replica, which has not replayed the change yet, so it returns the old name. A moment later the replica catches up. Nothing failed, yet the user saw their change vanish.

---

<!-- layout: bullets -->
# Read-your-writes strategies
- Read from the primary for a few seconds after a write
- Always read a user's **own data** from the primary
- Store the commit **LSN**; use a replica only once it has replayed past it
- `remote_apply` for fresh reads on a sync standby

???
You do not need every read to be fresh, only each user's own writes. The simplest fix routes recent writers to the primary. The most precise fix compares the replica's replay position with the log position of the user's last write, and falls back to the primary.

---

<!-- layout: code -->
# The LSN check
```sql
-- primary, right after the user's commit
SELECT pg_current_wal_lsn();   -- store in session

-- replica, before serving that user's read
SELECT pg_last_wal_replay_lsn()
       >= '0/3A0016F8'::pg_lsn AS fresh_enough;
-- false: wait briefly or read from the primary
```

???
After the commit, record the primary's current WAL position in the session. On the replica, compare its replay position with that value. If it has not caught up, wait a few milliseconds or send the read to the primary. The worst case is extra primary load, never a wrong answer.

---

<!-- layout: section -->
# Failover
Make a replica the primary, and only one.

???
Now the hard part. We want to replace a failed primary quickly, without ever having two nodes accept writes.

---

<!-- layout: anim -->
# Failover with a leader lock

```anim
{
  "type": "graph",
  "title": "Failover with a leader lock",
  "nodes": [
    { "id": "app", "label": "App", "col": 0, "row": 1 },
    { "id": "px", "label": "Proxy", "col": 1, "row": 1 },
    { "id": "p", "label": "Node A", "col": 3, "row": 0 },
    { "id": "r", "label": "Node B", "col": 3, "row": 2 },
    { "id": "dcs", "label": "Lock store", "col": 5, "row": 1 }
  ],
  "edges": [
    { "from": "app", "to": "px" },
    { "from": "px", "to": "p", "label": "writes" },
    { "from": "px", "to": "r", "label": "writes" },
    { "from": "p", "to": "r", "label": "WAL" },
    { "from": "p", "to": "dcs", "label": "renew" },
    { "from": "r", "to": "dcs", "label": "acquire" }
  ],
  "frames": [
    { "active": ["app", "px", "p", "r"], "edges": [["app", "px"], ["px", "p"], ["p", "r"]], "status": { "p": "primary", "r": "replica" }, "caption": "Node A is primary and streams WAL to B." },
    { "active": ["p", "dcs"], "edges": [["p", "dcs"]], "status": { "dcs": "lock: A" }, "caption": "A renews the leader lock every few seconds." },
    { "active": ["dcs"], "muted": ["p"], "status": { "p": "down", "dcs": "lock expired" }, "caption": "A fails and its lock expires." },
    { "active": ["r", "dcs"], "edges": [["r", "dcs"]], "status": { "r": "promoting", "dcs": "lock: B" }, "caption": "B takes the lock and promotes itself." },
    { "active": ["app", "px", "r"], "edges": [["app", "px"], ["px", "r"]], "muted": ["p"], "status": { "r": "primary", "p": "fenced" }, "caption": "The proxy follows the lock; A stays fenced." }
  ]
}
```

???
Node A holds a leader lock in a consensus-backed store and renews it regularly. When A fails, the lock expires after its time-to-live. Node B takes the lock and promotes itself, and the proxy routes writes to whoever holds the lock. A is fenced until it rejoins as a replica.

---

<!-- layout: bullets -->
# Preventing split brain
- Leadership comes from a **quorum-backed lock** with a TTL
- A primary that cannot renew **demotes itself**
- A **watchdog** reboots a hung node
- **Fence** the old primary: power, storage or routing
- Rewind the old primary before it rejoins

???
Split brain is two primaries accepting writes, usually after a network partition. A majority-based store can grant the lock to only one side. The old primary stops writing when it cannot renew, and fencing removes it even if it misbehaves. Before it rejoins, its diverged history must be rewound.

---

<!-- layout: numbers -->
# Worked example: the numbers
- **1,500 tx/s** at 2 KB of WAL is **3 MB/s**
- **300** transactions lost in an async failover at 200 ms lag
- **~1 ms** extra per commit with `ANY 1 (b, c)`
- **~45 s** worst-case failover with a 30 s lock TTL

???
For the learning platform, the WAL stream is small. Asynchronous replication would risk about three hundred lost transactions per failover, so the team chose synchronous commit to either of two standbys, at about a millisecond per commit. Failover takes under a minute, inside the target.

---

<!-- layout: quiz -->
# Why are replicas not backups?
- They lag behind the primary
- A `DROP TABLE` replicates to them within milliseconds (correct)
- They cannot be read
- They use a different file format

???
Replication copies mistakes as faithfully as it copies good writes. A dropped table disappears from every replica almost at once. You still need backups with point-in-time recovery.

---

<!-- layout: recap -->
# Recap
- Physical copies the whole server; logical copies chosen tables
- Async is fast but can lose commits; sync waits a round trip
- Replicas lag: give users **read-your-writes**
- Failover needs a quorum lock, promotion, repointing and **fencing**
- Replicas are not backups

???
Replication gives you fast failover and read scaling, at the price of lag and the risk of split brain. Next lesson we split data across machines instead of copying it: partitioning and sharding.
