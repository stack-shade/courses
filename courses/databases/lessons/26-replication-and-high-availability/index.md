---
title: "Replication and high availability"
slug: "26-replication-and-high-availability"
number: 26
module: "scaling"
summary: "Physical and logical replication, synchronous versus asynchronous commit, replication lag, read-your-writes, and failover without split brain."
objectives:
  - "Explain physical (streaming) and logical replication and when to use each"
  - "Handle replication lag in an application with read-your-writes strategies"
  - "Plan failover with fencing so that two primaries never accept writes"
prerequisites: ["20-write-ahead-logging-and-recovery", "25-inside-a-relational-database"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: High Availability, Load Balancing, and Replication"
    url: "https://www.postgresql.org/docs/current/high-availability.html"
  - title: "PostgreSQL documentation: Logical Replication"
    url: "https://www.postgresql.org/docs/current/logical-replication.html"
  - title: "PostgreSQL documentation: Write Ahead Log settings (synchronous_commit)"
    url: "https://www.postgresql.org/docs/current/runtime-config-wal.html"
  - title: "Patroni documentation"
    url: "https://patroni.readthedocs.io/"
  - title: "Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
---

## Why this matters

A team runs its whole product on one PostgreSQL server. It handles 2,000 writes per second and 9,000 reads per second at peak, and the CPU sits at 85%. Two problems are waiting.

The first is availability. One night the server's storage controller fails. Restoring last night's backup and replaying the archived log takes about four hours (illustrative, but restores of a few hundred gigabytes often take hours). For four hours, nobody can log in, buy anything or save anything.

The second is capacity. Reads grow about 5% a month, and most of them could be served from a copy.

Both problems have the same first answer: keep extra copies of the database on other machines, and keep them up to date. That is **replication**. A copy lets you fail over in seconds instead of restoring for hours, and it lets you spread reads across machines.

Replication also brings new bugs. A user saves a profile and reloads, but sees the old one, because the reload went to a copy 300 ms behind. A network blip makes two servers both act as primary. This lesson covers how replication works, what it costs, and how to avoid those bugs.

## Mental model

Think of the primary's **write-ahead log** (WAL) as a ledger. Every change to the database is written to the ledger first. A replica is a second clerk who receives a copy of the ledger, line by line, and applies each line to its own books.

```mermaid
flowchart LR
    App[Application] -->|"writes"| P[(Primary)]
    P -->|"WAL stream"| R1[(Replica 1)]
    P -->|"WAL stream"| R2[(Replica 2)]
    App -->|"reads"| R1
    App -->|"reads"| R2
    P --> A["WAL archive"]
```

Notice three things. Only the primary accepts writes. Replicas are always somewhat *behind*. And the archive is a separate copy of the ledger for backups and point-in-time recovery (lesson 30).

Every question in this lesson is a question about that ledger:

1. **What is in the ledger?** Raw page changes (physical replication) or row changes (logical replication).
2. **When does the primary say "committed"?** Before or after a replica has the line (asynchronous or synchronous commit).
3. **How far behind is the clerk?** Replication lag, and what your application does about it.
4. **Who is the primary?** Failover, and how you stop two clerks from both writing new lines.

## Physical and logical replication

### Physical (streaming) replication

In PostgreSQL, **streaming replication** sends the WAL records themselves to the standby. The WAL describes changes to disk pages: "in block 812 of this file, at this offset, write these bytes". The standby runs the same crash-recovery code that you met in lesson 20, but it never stops recovering. It replays each record as it arrives.

The result is a byte-for-byte copy of the whole server, which PostgreSQL calls a cluster: every database, every table, every index. With `hot_standby` enabled, the standby accepts read-only queries while it replays.

Setting one up looks like this, in outline:

1. Take a base backup of the primary with `pg_basebackup`. This copies the data directory.
2. Start the standby with connection settings that point at the primary and a `standby.signal` file, which tells the server to stay in recovery.
3. The standby connects and asks for WAL from the point where the backup ended. The primary streams new WAL as it is written.

Because the copy is physical, the standby must run the same major version on a compatible platform. You cannot replicate one table or write anything on the standby.

### Logical replication

**Logical replication** sends row changes instead of page changes: "insert this row into `orders`", "update the row with primary key 42 in `users`". The primary decodes its WAL into these changes. This requires `wal_level = logical`.

In PostgreSQL you declare what to send with a **publication** on the source and receive it with a **subscription** on the target:

```sql
-- On the source database
CREATE PUBLICATION orders_pub FOR TABLE orders, order_items;

-- On the target database (the tables must already exist there)
CREATE SUBSCRIPTION orders_sub
  CONNECTION 'host=source.internal dbname=shop user=replicator'
  PUBLICATION orders_pub;
```

By default the subscription first copies the existing rows, then streams changes from that point on. The target is a normal, writable database. It can have extra tables, different indexes, and even a newer major version. That is why logical replication is a common tool for upgrades with little downtime, and for feeding a reporting database with only the tables it needs.

It has costs. The schema is not replicated, so you apply schema changes on both sides yourself. Before PostgreSQL 19, sequence values are not replicated. From 19, `ALTER SUBSCRIPTION ... REFRESH SEQUENCES` copies them on demand. To replicate `UPDATE` and `DELETE`, each table needs a **replica identity**, normally its primary key, so the target can find the row to change. And because it applies row by row, a very write-heavy source can produce more lag than physical replication would.

| Question | Physical (streaming) | Logical |
|---|---|---|
| What is sent | WAL page changes | Decoded row changes |
| Scope | Whole server, all databases | Chosen tables |
| Target writable | No, read-only | Yes |
| Across major versions | No | Yes |
| Schema changes | Replicated automatically | You apply them on both sides |
| Typical use | High availability, read replicas | Upgrades, partial copies, data feeds |

### Replication slots

A primary keeps WAL only for a while, then recycles it. If a replica falls far behind, the WAL it needs may be gone, and the replica must be rebuilt from a new base backup.

A **replication slot** fixes this. It records how far a consumer has read, and the primary keeps all WAL after that point. The danger: if a replica dies and nobody drops its slot, the primary keeps WAL until its disk fills. Monitor slot lag, and in PostgreSQL 13 and later consider `max_slot_wal_keep_size` to cap how much WAL a slot may hold.

## Synchronous and asynchronous commit

The second question is when the primary tells the client "committed".

With **asynchronous replication**, the primary commits once its own WAL is flushed to its own disk. It sends the WAL to replicas afterwards. Commits are fast, but if the primary dies, any transactions that had not yet reached a replica are lost when you fail over.

With **synchronous replication**, the primary waits for at least one replica to confirm before it reports the commit.

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Primary
    participant S as Sync standby
    C->>P: COMMIT
    P->>P: flush WAL to local disk
    P->>S: send WAL
    S->>S: flush WAL to its disk
    S-->>P: flushed up to this position
    P-->>C: COMMIT ok
```

Notice that the client waits for one full network round trip to the standby plus the standby's disk flush. Within one data centre that may add under a millisecond. Across regions 70 ms apart, every commit gets at least 70 ms slower (illustrative; measure your own).

In PostgreSQL, `synchronous_standby_names` chooses which standbys count, for example `ANY 1 (s1, s2)` to wait for whichever of two answers first. The `synchronous_commit` setting chooses how far the wait goes:

| `synchronous_commit` | Commit waits until | Lose data if |
|---|---|---|
| `off` | Nothing; local WAL flush happens shortly after | The primary crashes in the next instant |
| `local` | Local WAL flush only | The primary is lost before WAL reaches a standby |
| `remote_write` | Standby has written WAL to its operating system | Primary and standby's OS both crash |
| `on` (default) | Standby has flushed WAL to disk | Primary and standby disks are both lost |
| `remote_apply` | Standby has replayed WAL, so queries there see it | Same as `on`, plus reads on that standby are fresh |

The last three rows apply only when synchronous standbys are configured. Without them, `on` behaves like `local`.

You can set `synchronous_commit` per transaction. A payments write can wait for a standby while a page-view counter does not.

> [!WARNING]
> In PostgreSQL, if the synchronous standbys are unreachable, commits on the primary wait. They do not quietly fall back to asynchronous. Always configure at least one more candidate standby than you require, for example two candidates for `ANY 1`, or use an HA manager that adjusts the setting for you.

## Replication lag and read-your-writes

**Replication lag** is how far a replica is behind the primary. You can measure it in bytes of WAL or in time. On a PostgreSQL primary, the `pg_stat_replication` view shows each standby's positions and the `write_lag`, `flush_lag` and `replay_lag` columns.

Lag is usually milliseconds. It grows when the replica cannot keep up or a batch job writes gigabytes at once. Even with synchronous commit at `on`, the standby has *stored* the change but may not have *replayed* it yet, so reads there can still be stale.

Here is the classic bug.

```anim
{
  "type": "sequence",
  "title": "A stale read from a lagging replica",
  "participants": ["App", "Primary", "Replica"],
  "messages": [
    { "from": "App", "to": "Primary", "label": "UPDATE name = 'Ada'", "caption": "The user saves a new display name. The write goes to the primary." },
    { "from": "Primary", "to": "App", "label": "COMMIT ok", "caption": "The primary commits and replies at once: asynchronous replication." },
    { "from": "App", "to": "Replica", "label": "SELECT name", "caption": "The page reloads and the read is routed to a replica." },
    { "from": "Replica", "to": "App", "label": "name = 'Ana' (old)", "caption": "The replica has not replayed the change yet, so it returns the old name." },
    { "from": "Primary", "to": "Replica", "label": "WAL: name = 'Ada'", "caption": "About 300 ms later the WAL arrives and the replica catches up." }
  ]
}
```

Notice that nothing failed. The anomaly lives in the gap between the commit and the replay.

### Strategies

You do not need every read to be fresh. You need each user to see *their own* writes. That guarantee is called **read-your-writes**. Ways to get it, from simplest to most precise:

1. **Read from the primary after a write.** For a short window after a user writes, for example 5 s, route that user's reads to the primary. Simple, but the window is a guess, and a lag spike longer than the window breaks it.
2. **Read from the primary for "own data" pages.** A user's settings page always reads from the primary. Other users' profiles read from replicas.
3. **Track the log position.** After a write, record the primary's WAL position (its **log sequence number**, or LSN) in the user's session. Before reading from a replica, check that the replica has replayed at least that far. If not, wait briefly or use the primary.
4. **Synchronous apply.** Use `remote_apply` so the commit returns only after the standby has replayed it. This makes every write slower, and it covers only the standbys you wait for.

Strategy 3 looks like this in PostgreSQL:

```sql
-- On the primary, right after the user's transaction commits
SELECT pg_current_wal_lsn();          -- for example 0/3A0016F8, stored in the session

-- On the replica, before serving that user's read
SELECT pg_last_wal_replay_lsn() >= '0/3A0016F8'::pg_lsn AS fresh_enough;
```

```mermaid
flowchart TD
    R["Read request with session LSN"] --> Q{"Replica replayed past LSN?"}
    Q -->|"yes"| RR["Serve from replica"]
    Q -->|"no"| W{"Caught up within 50 ms?"}
    W -->|"yes"| RR
    W -->|"no"| PR["Serve from primary"]
```

Notice that the fallback always exists. The primary can answer any read, so the worst case is extra load on the primary, never a wrong answer.

A related guarantee is **monotonic reads**: a user never sees time go backwards, which can happen when two reads hit two replicas with different lag. Pinning a session to one replica, or the LSN check, prevents it.

### Long queries on a replica

If the primary vacuums away row versions that a long replica query still needs, PostgreSQL delays replay or cancels the query (`max_standby_streaming_delay`, 30 s by default). Give long reports their own replica.

## Failover, split brain and fencing

**Failover** makes a replica the new primary when the old one fails. The steps are always the same:

1. **Detect** that the primary is down. Usually this means several missed health checks over a few seconds.
2. **Choose** the most up-to-date replica, the one that has received the most WAL.
3. **Promote** it, for example with `pg_promote()` or `pg_ctl promote` in PostgreSQL. It leaves recovery and starts accepting writes.
4. **Repoint** the other replicas and the application at the new primary, through DNS, a virtual IP, a proxy or a service-discovery record.
5. **Deal with the old primary** so it can never accept writes again until it has rejoined as a replica.

PostgreSQL provides the promotion step but no automatic failover. An **HA manager** does the rest. Patroni is one example: each database node runs a Patroni agent, and the agents use a consensus-backed store such as etcd, Consul or ZooKeeper to hold a **leader lock** with a time-to-live.

```mermaid
stateDiagram-v2
    [*] --> Replica
    Replica --> Candidate: leader lock expired
    Candidate --> Primary: won the lock and promoted
    Candidate --> Replica: another node won
    Primary --> Demoted: cannot renew lock
    Demoted --> Replica: rewound and rejoined
```

Notice the `Primary --> Demoted` edge. A primary that cannot reach the consensus store to renew its lock must stop accepting writes on its own, because it can no longer prove it is still the leader.

### Split brain

**Split brain** is when two nodes both act as primary. Picture a network partition: the old primary is healthy but cut off from the HA manager. The manager promotes a replica. Clients on one side of the partition keep writing to the old primary, and clients on the other side write to the new one. When the partition heals, you have two diverging histories. One of them must be thrown away or merged by hand.

Three things prevent it:

- **A single source of truth for leadership.** The leader lock lives in a store that uses a consensus protocol and a majority quorum, so only one side of a partition can grant it.
- **Self-demotion.** A primary that loses its lock stops writing before the lock's time-to-live runs out. A hardware or software **watchdog** can reboot the node if the agent itself hangs.
- **Fencing.** Actively cut the old primary off: power it down through a management interface (often called STONITH, "shoot the other node in the head"), revoke its storage access, or remove it from the proxy's routing. Fencing does not trust the old node to behave.

### What you lose in a failover

With asynchronous replication, the new primary is missing whatever the old primary had committed but not yet sent. The amount is roughly your write rate times your lag. This is the **recovery point objective** (RPO): how much recent data you can afford to lose. The time to detect, promote and repoint is the **recovery time objective** (RTO): how long you can afford to be down.

The old primary may also hold those extra transactions. Before it can rejoin as a replica, its history must be rewound to the point where the two diverged. PostgreSQL ships `pg_rewind` for this. The transactions that were rewound are gone unless you extract them first.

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
    { "active": ["app", "px", "p", "r"], "edges": [["app", "px"], ["px", "p"], ["p", "r"]], "status": { "p": "primary", "r": "replica" }, "caption": "Node A is primary and streams WAL to node B." },
    { "active": ["p", "dcs"], "edges": [["p", "dcs"]], "status": { "p": "primary", "dcs": "lock: A" }, "caption": "Node A renews the leader lock every few seconds." },
    { "active": ["dcs"], "muted": ["p"], "status": { "p": "down", "dcs": "lock expired" }, "caption": "Node A fails. Its lock expires after the time-to-live." },
    { "active": ["r", "dcs"], "edges": [["r", "dcs"]], "status": { "r": "promoting", "dcs": "lock: B" }, "caption": "Node B takes the lock and promotes itself." },
    { "active": ["app", "px", "r"], "edges": [["app", "px"], ["px", "r"]], "muted": ["p"], "status": { "r": "primary", "p": "fenced" }, "caption": "The proxy routes writes to B. A stays fenced until it rejoins as a replica." }
  ]
}
```

Notice that node B becomes primary only after it holds the lock, and the proxy follows the lock.

## Worked example

An online learning platform runs PostgreSQL in one cloud region with three availability zones. Assumptions (illustrative):

- 1,500 write transactions per second at peak, average WAL of 2 KB per transaction.
- 12,000 read queries per second at peak. One server can handle about 6,000 reads per second at a safe CPU level.
- Business targets: RPO of zero for enrolments and payments, RTO under 60 s.
- Round trip between zones: about 1 ms.

**Step 1: count the WAL.** 1,500 × 2 KB = 3 MB/s of WAL, or about 260 GB per day. Each replica needs that bandwidth, which is small. The archive needs 260 GB per day of retention before compression.

**Step 2: size for reads.** 12,000 reads/s at 6,000 per server needs 2 servers of read capacity. Add one for headroom and failure, giving a primary plus 2 replicas, with some reads still on the primary. Put each node in a different zone.

**Step 3: choose the commit mode.** An RPO of zero means a committed transaction must exist on a second machine. Configure `synchronous_standby_names = 'ANY 1 (b, c)'` and `synchronous_commit = on`. Each commit waits for the faster of the two replicas, adding roughly the 1 ms round trip plus a disk flush. Because there are two candidates, one replica can be down for maintenance without blocking commits.

Compare the asynchronous alternative. With a typical lag of 200 ms, a failover could lose about 1,500 × 0.2 = **300 transactions**, or 7,500 during a 5 s lag spike.

**Step 4: set up failover.** Use an HA manager with a three-member consensus store, one member per zone. Suppose the leader lock has a 30 s time-to-live and the agents check every 10 s. Worst case: the primary dies just after renewing, so the lock expires after about 30 s, a replica notices within up to 10 s, promotion takes a few seconds, and the proxy updates within a few more. That is roughly 45 s, inside the 60 s RTO. A shorter time-to-live would fail over faster but would also trigger failovers on brief network blips.

**Step 5: handle reads.** The course pages and catalogue read from replicas, where a second of staleness is harmless. After a student enrols, the app stores the commit LSN in the session. The "My courses" page checks the replica's replay LSN and falls back to the primary if the replica has not caught up.

**Step 6: fence.** The old primary, if it is alive but isolated, cannot renew its lock and demotes itself. A watchdog reboots it if the agent hangs. The proxy routes only to the node that holds the lock.

| Decision | Choice | Effect |
|---|---|---|
| Topology | Primary plus 2 replicas, 3 zones | Survives one zone failure |
| Commit | `ANY 1 (b, c)`, `on` | RPO zero, about 1 ms extra per commit |
| Failover | HA manager, 30 s lock TTL | RTO about 45 s worst case |
| Reads | Replicas, LSN check for own data | 12,000 reads/s served, no stale own writes |

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Async streaming replica | Fast commits, simple, read scaling | Failover can lose recent commits | Some data loss in a rare failover is acceptable |
| Sync replica (`on`) | No committed data lost if one node dies | Every commit waits a round trip; blocks if standbys are gone | Payments, orders, anything with RPO zero |
| `remote_apply` | Fresh reads on the sync standby | Slowest commits | You must read your writes from a specific standby |
| Logical replication | Table-level, cross-version, writable target | Manual schema changes, more lag on heavy writes | Upgrades, partial feeds, consolidating data |
| Read from replicas | Scales reads cheaply | Stale reads unless handled | Read-heavy workloads with tolerant pages |
| Automatic failover | RTO in seconds to a minute | Risk of false failovers and split brain if fencing is weak | You need high availability and have a quorum store |

Failure modes to plan for:

- **Lag spikes.** A bulk update writes 50 GB of WAL and replicas fall minutes behind. Throttle batch jobs and alert on lag.
- **Blocked commits.** All synchronous standbys are down, so every write waits. Keep spare candidates.
- **Split brain.** Two primaries accept writes after a partition. Use a quorum-backed lock, self-demotion and fencing.
- **Divergence after failover.** The old primary rejoins without being rewound. Always rewind or rebuild it.

## Common mistakes

- **Treating replicas as backups:** a `DROP TABLE` replicates to every replica in milliseconds. Keep separate backups with point-in-time recovery.
- **Sending all reads to replicas without a plan for lag:** users see their own changes vanish. Use read-your-writes for a user's own data.
- **Requiring one specific synchronous standby:** when that one machine reboots, all commits hang. Use `ANY 1` over two or more candidates.
- **Failover by script without fencing:** a script that promotes a replica when a ping fails will one day promote during a partition. Use a quorum-based HA manager and make the old primary unable to write.
- **Forgetting abandoned replication slots:** retained WAL grows until the disk is full. Monitor slots and cap them.
- **Expecting logical replication to copy schema changes:** a new column on the source breaks the subscription. Apply schema changes to the target first.

## In an interview

It comes up in any design with a database: "What if the database dies?" or "How do you scale reads?"

A strong answer names the topology, the commit mode and its RPO, how failover is detected and fenced and its RTO, and how the app handles lag. It notes that replicas are not backups.

Likely follow-ups:

- **"How would you avoid losing writes on failover?"** Synchronous replication to at least one of several standbys, so a commit exists on two machines. It costs one round trip per commit.
- **"A user updates something and does not see it. Why?"** The read went to a lagging replica. Route that user's reads to the primary briefly, or compare the replica's replay position with the write's LSN.
- **"How do you prevent two primaries?"** Leadership comes from a quorum-backed lock with a time-to-live. A primary that cannot renew demotes itself, and the old node is fenced.

## Practice

1. A primary commits 4,000 transactions per second. Replication is asynchronous and lag averages 150 ms but reaches 2 s during nightly batch jobs. How many committed transactions could a failover lose at each lag?

> [!TIP]
> **Answer:** 4,000 × 0.15 = 600 transactions at average lag, and 4,000 × 2 = 8,000 during a batch job. If either number is unacceptable, use synchronous commit for the important transactions, and throttle the batch job.

2. You configure `synchronous_standby_names = 'FIRST 1 (s1)'` with one standby. That standby is rebooted for patching. What happens, and how do you fix the design?

> [!TIP]
> **Answer:** Every commit on the primary waits until s1 comes back, so writes stall during the reboot. List at least two candidates, for example `ANY 1 (s1, s2)`, so either one can confirm.

3. A shop routes all reads to replicas. Customers complain that their cart sometimes looks empty right after adding an item. Give two fixes and the cost of each.

> [!TIP]
> **Answer:** Read the cart from the primary, which adds load to the primary but is always fresh. Or store the commit LSN in the session and read from a replica only once it has replayed that far, falling back to the primary; this is more code but keeps most reads on replicas.

## Recap

- Replication ships the primary's log to other machines so you can fail over quickly and scale reads.
- Physical streaming replication copies the whole server, read-only, same major version. Logical replication copies chosen tables as row changes and can cross versions.
- Asynchronous commit is fast but can lose recent commits on failover. Synchronous commit waits for a standby, so use several candidates.
- Replicas lag. Give users read-your-writes with primary reads or LSN checks.
- Failover needs detection, a quorum-backed leader lock, promotion, repointing and fencing.
- Split brain happens when an old primary keeps writing. Self-demotion and fencing prevent it.
- Replicas are not backups. A bad delete replicates too.

## Further reading

- [PostgreSQL: High Availability, Load Balancing, and Replication](https://www.postgresql.org/docs/current/high-availability.html): streaming replication, synchronous standbys, hot standby and failover.
- [PostgreSQL: Logical Replication](https://www.postgresql.org/docs/current/logical-replication.html): publications, subscriptions, replica identity and the restrictions list.
- [PostgreSQL: Write Ahead Log settings](https://www.postgresql.org/docs/current/runtime-config-wal.html): the exact meaning of each `synchronous_commit` value.
- [Patroni documentation](https://patroni.readthedocs.io/): one HA manager's design, with leader locks in a consensus store.
- [Dynamo (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): a leaderless alternative that replicates with quorums and accepts divergence.
