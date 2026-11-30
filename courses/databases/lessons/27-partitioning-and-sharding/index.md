---
title: "Partitioning and sharding"
slug: "27-partitioning-and-sharding"
number: 27
module: "scaling"
summary: "Split big tables into partitions on one server, or into shards across servers, with a shard key that avoids hot spots and a plan for resharding."
objectives:
  - "Partition a large table by range, list or hash, and drop old data instantly"
  - "Choose a shard key that spreads load and keeps common queries on one shard"
  - "Plan a resharding with consistent hashing or a directory of logical shards"
prerequisites: ["26-replication-and-high-availability", "12-index-design"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Table Partitioning"
    url: "https://www.postgresql.org/docs/current/ddl-partitioning.html"
  - title: "Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)"
    url: "https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf"
  - title: "Bigtable: A Distributed Storage System for Structured Data (OSDI 2006)"
    url: "https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/"
  - title: "Spanner: Google's Globally-Distributed Database (OSDI 2012)"
    url: "https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett"
---

## Why this matters

An analytics product stores click events in one PostgreSQL table. It has 2 billion rows and 1.6 TB, and it grows by 8 million rows a day. The product keeps 13 months of events.

Every night a job runs `DELETE FROM events WHERE created_at < now() - interval '13 months'`. It deletes about 8 million rows. It takes 40 minutes, writes gigabytes of WAL that the replicas must replay, and leaves dead rows that vacuum must clean up. Indexes on the table are so large that they no longer fit in memory, so inserts get slower every month.

A year later the problem changes shape. Writes reach 40,000 per second at peak, and the data heads towards 6 TB. One machine, even a large one, cannot keep up with the writes, and replicas do not help, because every replica must apply every write too.

Two techniques solve these two problems:

- **Partitioning** splits one big table into smaller tables on the *same* server. Dropping a month becomes dropping one small table, which takes milliseconds.
- **Sharding** splits the data across *different* servers, so each server handles only part of the writes and stores only part of the data.

Both depend on one decision: which column decides where a row goes.

## Mental model

Think of a filing cabinet. Partitioning adds drawers to one cabinet: "January", "February", and so on. You can pull out a whole drawer and throw it away. Sharding buys more cabinets and puts them in different rooms. Now you need a rule, posted on the wall, that says which room holds which customer's files.

```mermaid
flowchart LR
    App[Application] --> RT{"Router: key to shard"}
    RT -->|"keys A to H"| S1[(Shard 1)]
    RT -->|"keys I to Q"| S2[(Shard 2)]
    RT -->|"keys R to Z"| S3[(Shard 3)]
    S1 --> P1["partitions by month"]
    S2 --> P2["partitions by month"]
```

Notice the two levels. The router picks a server using the **shard key**. Inside each server, the table can be partitioned again, often by time, so that old data is easy to drop. The two levels solve different problems and use different keys.

The router can live in the application (a library), in a proxy in front of the databases, or inside the database itself, as in distributed SQL systems. In every case it needs a function from key to location, and that function must change when you add servers. That change, **resharding**, is the hard part.

## Partitioning inside one server

PostgreSQL supports **declarative partitioning**. You create a parent table that holds no rows itself, and attach child tables, called partitions, each holding one slice of the key space.

### Range, list and hash

There are three ways to slice:

```sql
-- Range: each partition holds an interval of the key
CREATE TABLE events (
  event_id   bigint      NOT NULL,
  tenant_id  bigint      NOT NULL,
  created_at timestamptz NOT NULL,
  payload    jsonb,
  PRIMARY KEY (event_id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE events_2026_11 PARTITION OF events
  FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');

-- List: each partition holds named values
CREATE TABLE customers (id bigint, region text NOT NULL)
  PARTITION BY LIST (region);
CREATE TABLE customers_eu PARTITION OF customers FOR VALUES IN ('eu', 'uk');

-- Hash: rows spread by hash(key) modulo a fixed count
CREATE TABLE sessions (user_id bigint NOT NULL, data jsonb)
  PARTITION BY HASH (user_id);
CREATE TABLE sessions_p0 PARTITION OF sessions
  FOR VALUES WITH (MODULUS 4, REMAINDER 0);
```

Range bounds include the lower value and exclude the upper one, so `'2026-12-01'` belongs to the next month. A `DEFAULT` partition can catch rows that match no other partition.

| Method | Good for | Watch out for |
|---|---|---|
| Range | Time-series, retention, archives | The newest partition takes all the inserts |
| List | Regions, tenants by tier, status values | Uneven sizes if one value dominates |
| Hash | Spreading rows evenly when no natural range exists | No range pruning; changing the count rewrites data |

### Pruning, and the rules that come with it

When a query filters on the partition key, the planner skips partitions that cannot match. This is **partition pruning**. A query for the last 7 days touches one or two monthly partitions instead of thirteen.

```mermaid
flowchart TD
    Q["WHERE created_at >= '2026-11-20'"] --> PL[Planner]
    PL -->|"scan"| N["events_2026_11"]
    PL -.->|"pruned"| O["events_2026_10"]
    PL -.->|"pruned"| O2["events_2026_09"]
    PL -.->|"pruned"| O3["older partitions"]
```

Notice that pruning only works because the filter uses `created_at`. A query that filters only on `tenant_id` must look in every partition, and with many partitions that can be slower than one big table.

Partitioning brings rules you must design around:

- **Unique constraints must include the partition key.** That is why the primary key above is `(event_id, created_at)` and not `event_id` alone. Each partition enforces uniqueness only for its own rows.
- **Indexes are per partition.** An index created on the parent is created on every partition. Each one is smaller, which helps it stay in memory.
- **Too many partitions hurt.** Planning time grows with the number of partitions the planner must consider. Hundreds are usually fine; tens of thousands usually are not.

### Retention without DELETE

This is often the biggest win. Instead of deleting 8 million rows each night, you drop one partition each month:

```sql
ALTER TABLE events DETACH PARTITION events_2025_10;
DROP TABLE events_2025_10;   -- or archive it first
```

Dropping a table removes its files. There are no dead rows to vacuum, and the WAL record is tiny. A job also creates next month's partition ahead of time, so inserts never fail for lack of one.

## Sharding across servers

Partitioning does not add CPU, memory or disk. When one server cannot handle the writes or hold the data, you shard.

### Choosing a shard key

The **shard key** decides which shard holds a row. A good shard key has three properties:

1. **High cardinality.** There are many more distinct values than shards, so load can spread. Sharding by country gives you about 200 values, and one country may hold half your users.
2. **Even load.** Writes and reads spread across values. No single value is much busier than the rest.
3. **Locality for common queries.** The queries you run most often include the key, so they hit one shard.

The third property usually decides the key. In a multi-tenant business app, almost every query is "within this tenant", so `tenant_id` is the natural key. In a chat app, most reads are "messages in this conversation", so `conversation_id` fits.

Then decide how the key maps to a shard. **Range sharding** gives each shard a contiguous range of keys, which keeps range scans on one shard. **Hash sharding** applies a hash function first, which spreads neighbouring keys apart.

```anim
{
  "type": "array",
  "title": "Hash sharding: shard = hash(user_id) mod 4",
  "frames": [
    { "values": ["u101", "u102", "u103", "u104", "u105", "u106", "u107", "u108"], "caption": "Eight new users arrive with consecutive IDs." },
    { "values": ["u101:2", "u102:0", "u103:3", "u104:1", "u105:2", "u106:3", "u107:0", "u108:1"], "highlight": [0, 4], "caption": "Hash each ID (illustrative values). u101 and u105 both land on shard 2." },
    { "values": ["u101:2", "u102:0", "u103:3", "u104:1", "u105:2", "u106:3", "u107:0", "u108:1"], "highlight": [1, 6], "done": [0, 4], "caption": "u102 and u107 land on shard 0, though their IDs are far apart." },
    { "values": ["u101:2", "u102:0", "u103:3", "u104:1", "u105:2", "u106:3", "u107:0", "u108:1"], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "Each shard gets two users. Consecutive IDs are spread, not bunched." }
  ]
}
```

Notice that consecutive IDs end up on different shards. That spreads inserts evenly, but a query for "users 101 to 108" must now visit all four shards.

### Hot spots

A **hot spot** is a shard that gets far more load than the others. Two patterns cause most of them:

- **Monotonic keys with range sharding.** If the key is a timestamp or an auto-increment ID, every new row has the largest key, so every insert goes to the last shard. The other shards sit idle for writes. Hash the key, or prefix it with something that spreads, such as a tenant ID.
- **Celebrity keys.** One key is far busier than the rest: a huge tenant, a famous account, a viral product. Hashing does not help, because one key always maps to one shard. Options are to give that key its own shard, to split it with a sub-key (for example `tenant_id` plus `project_id`), or to cache its reads.

### Cross-shard queries and transactions

Any query that does not include the shard key must ask every shard. This is **scatter-gather**: send the query to all N shards, wait for all of them, and merge the results. It costs N times the work, and the response time is the *slowest* shard's time. If each shard is slow 1% of the time, a query that waits for 20 shards is slow about 1 − 0.99²⁰ ≈ 18% of the time.

Common ways to reduce it:

- **Denormalise by access pattern.** Store a second copy of the data keyed differently, for example orders by customer and orders by seller.
- **Global secondary indexes.** A separate table maps the secondary value to the shard key, for example email to user ID. It must be updated with the main row, often asynchronously.
- **Move analytics elsewhere.** Ship changes to a warehouse (lesson 24) instead of scanning all shards.

Transactions that touch two shards need a distributed commit protocol, such as two-phase commit, or they give up atomicity. Some distributed SQL systems do this for you. Spanner, for example, splits data into key ranges, replicates each range with Paxos, and uses two-phase commit across ranges with tightly bounded clock uncertainty to order transactions. That works, but each cross-shard commit costs extra round trips. The cheapest cross-shard transaction is the one your shard key makes unnecessary.

## Resharding

Sooner or later a shard fills up, and you need more of them. How much data moves depends on the mapping function.

### Why hash mod N breaks

The simplest rule is `shard = hash(key) mod N`. Change N from 4 to 5 and almost every key gets a new shard. A key stays only if `hash mod 4` equals `hash mod 5`, which is true for 4 out of every 20 hash values. So about **80% of the data moves**, when only 20% needed to, to fill the new shard.

### Consistent hashing

**Consistent hashing** places both servers and keys on a ring of hash values. Each key belongs to the first server clockwise from it. Adding a server takes over only the keys between it and its neighbour, so about 1/N of the data moves. The Dynamo paper uses this, with each physical node owning many **virtual nodes** spread around the ring, so that load evens out and a new node takes a little from everyone.

This runnable sketch compares the two:

```python
import bisect
import hashlib


def h(key: str) -> int:
    """Stable 64-bit hash of a string key."""
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big")


class Ring:
    def __init__(self, nodes: list[str], vnodes: int = 100):
        self.points = sorted((h(f"{n}#{i}"), n) for n in nodes for i in range(vnodes))
        self.hashes = [p for p, _ in self.points]

    def owner(self, key: str) -> str:
        i = bisect.bisect(self.hashes, h(key)) % len(self.points)
        return self.points[i][1]


keys = [f"user:{i}" for i in range(100_000)]
moved_mod = sum(h(k) % 4 != h(k) % 5 for k in keys)
old, new = Ring(["a", "b", "c", "d"]), Ring(["a", "b", "c", "d", "e"])
moved_ring = sum(old.owner(k) != new.owner(k) for k in keys)
print(f"hash mod N, 4 -> 5 nodes: {moved_mod / len(keys):.1%} of keys move")
print(f"consistent hashing, 4 -> 5 nodes: {moved_ring / len(keys):.1%} of keys move")
# hash mod N, 4 -> 5 nodes: 79.9% of keys move
# consistent hashing, 4 -> 5 nodes: 17.5% of keys move
```

The ideal is 20%. With 100 virtual nodes per server the result lands near it; more virtual nodes bring it closer.

### Logical shards and a directory

Many production systems take a simpler route. Create a fixed, large number of **logical shards** up front, for example 1,024, and use `hash(key) mod 1024`, which never changes. Then keep a small **directory** that maps each logical shard to a physical server. Resharding means moving some logical shards to a new server and updating the directory. Nothing is rehashed.

A directory can also map individual keys, such as one huge tenant, to a dedicated server. The cost is that the directory itself must be highly available and cached, because every request consults it.

Range-based systems split instead of rehashing. Bigtable divides each table into **tablets**, contiguous row ranges that split as they grow and move between servers, and Spanner does the same with its key ranges. This keeps range scans cheap and makes resharding automatic, but needs care with monotonic keys.

```anim
{
  "type": "bars",
  "title": "Data per server while adding a fifth server",
  "unit": "GB",
  "max": 260,
  "frames": [
    { "bars": [{ "label": "S1", "value": 250 }, { "label": "S2", "value": 250 }, { "label": "S3", "value": 250 }, { "label": "S4", "value": 250 }], "caption": "Four servers hold 250 GB each, 1,000 GB in total (illustrative)." },
    { "bars": [{ "label": "S1", "value": 250 }, { "label": "S2", "value": 250 }, { "label": "S3", "value": 250 }, { "label": "S4", "value": 250 }, { "label": "S5", "value": 0 }], "highlight": ["S5"], "caption": "A new empty server S5 joins the directory." },
    { "bars": [{ "label": "S1", "value": 225 }, { "label": "S2", "value": 225 }, { "label": "S3", "value": 225 }, { "label": "S4", "value": 225 }, { "label": "S5", "value": 100 }], "highlight": ["S5"], "caption": "Logical shards move one at a time; S5 has 100 GB so far." },
    { "bars": [{ "label": "S1", "value": 200 }, { "label": "S2", "value": 200 }, { "label": "S3", "value": 200 }, { "label": "S4", "value": 200 }, { "label": "S5", "value": 200 }], "caption": "Done: 200 GB moved, 20% of the data. Hash mod N would move about 800 GB." }
  ]
}
```

Notice that each old server gives up only 50 GB, and the move happens in small pieces, so you can throttle it and pause it.

### Moving a shard while serving traffic

Moving one logical shard usually follows the same steps:

1. **Copy** a snapshot of the shard's rows to the target server.
2. **Stream** changes made since the snapshot, for example with logical replication or change data capture, until the target is a few seconds behind.
3. **Verify** row counts and checksums.
4. **Cut over.** Briefly block writes for that logical shard, let the target catch up fully, flip the directory entry, and unblock.
5. **Clean up** the old copy after a safety period.

```mermaid
sequenceDiagram
    participant R as Router
    participant D as Directory
    participant S as Old server
    participant T as New server
    S->>T: copy snapshot of logical shard 417
    S->>T: stream changes since snapshot
    R->>D: freeze writes for shard 417
    S->>T: final changes, verify checksums
    D->>D: shard 417 now on new server
    R->>T: resume writes for shard 417
```

Notice that the router pauses writes only for the one logical shard being moved, and only after the target has almost caught up.

The write freeze in step 4 affects one logical shard, so with 1,024 of them each freeze touches about 0.1% of keys for a second or two.

## Worked example

A project-management SaaS has outgrown one PostgreSQL primary. Assumptions (illustrative):

- 20,000 tenants, 6 TB of data, growing 2× per year.
- 25,000 writes per second at peak. One server handles about 8,000 writes/s at a safe level and holds about 1.5 TB comfortably.
- 99% of queries filter by `tenant_id`. The largest tenant generates 4% of all traffic.

**Step 1: choose the key.** `tenant_id`: high cardinality (20,000 values), and nearly every query includes it, so almost every query hits one shard. Cross-tenant reports move to the warehouse.

**Step 2: count shards.** Writes need 25,000 / 8,000 ≈ 3.1, so at least 4 servers. Storage needs 6 TB / 1.5 TB = 4 servers, and doubling next year means 8. Start with **8 physical shards**, each about 0.75 TB and 3,100 writes/s.

**Step 3: plan for resharding now.** Use 1,024 logical shards: `logical = hash(tenant_id) mod 1024`, with a directory mapping 128 logical shards to each server.

**Step 4: check for hot spots.** The largest tenant is 4% of traffic: 1,000 writes/s. Each server averages 12.5% of traffic, so the tenant fits, but its logical shard is much busier than the others. Put a ceiling in the runbook: if any tenant reaches 25% of one server's capacity (2,000 writes/s), the directory moves it to its own server.

**Step 5: inside each shard, partition by time.** The activity log table is range-partitioned by month, so retention is a `DROP TABLE`.

**Step 6: a year later, go from 8 to 10 servers.** Move 1,024 × 2 / 10 ≈ 205 logical shards, about 20% of the data. With 12 TB total that is about 2.4 TB. At a throttled 100 MB/s of copy traffic, it takes about 24,000 s, roughly 7 hours, spread over a few nights, with a one-second write freeze per logical shard.

| Step | Decision | Number |
|---|---|---|
| Shard key | `tenant_id` | 99% of queries hit one shard |
| Physical shards | 8 | ~3,100 writes/s and 0.75 TB each |
| Logical shards | 1,024 in a directory | 128 per server |
| Hot tenant ceiling | Own server above 2,000 writes/s | Largest today: 1,000 writes/s |
| Reshard 8 to 10 | Move 205 logical shards | ~2.4 TB, ~7 hours throttled |

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Range partitioning by time | Instant retention, pruning on recent data | Newest partition is the insert hot spot | Time-series, logs, events |
| Hash partitioning | Even spread on one server | No range pruning | Large tables with no natural range |
| Range sharding | Range scans stay on one shard; easy splits | Hot spots on monotonic keys | Keys with even, non-monotonic spread |
| Hash sharding (mod N) | Simple, even spread | ~80% of data moves on resharding | Fixed shard count forever (rare) |
| Consistent hashing | ~1/N data moves when adding nodes | Uneven without virtual nodes | Peer-to-peer stores, caches |
| Logical shards + directory | Controlled, piecewise moves; pin hot keys | Directory must be available and cached | Most application-level sharding |

Failure modes:

- **Celebrity tenant.** One key outgrows a shard. Detect early, then isolate or sub-shard it.
- **Scatter-gather creep.** New features add queries without the shard key, and the p99 rises with every shard you add. Review queries for the key.
- **Directory outage.** If every request reads the directory and it is down, everything is down. Cache it in each router with a version number.
- **Lost writes during cut-over.** Flipping the directory before the target has caught up drops writes. Freeze, drain, verify, then flip.

## Common mistakes

- **Sharding too early:** sharding adds routing, cross-shard queries and harder operations. Use a bigger machine, read replicas, partitioning and query fixes first.
- **Picking a shard key that common queries do not include:** every request becomes scatter-gather. Choose the key from the most frequent access path.
- **Using a timestamp or auto-increment ID as a range shard key:** all inserts hit the newest shard. Hash it or prefix it.
- **Using `hash mod N` on physical servers:** adding one server moves most data. Use logical shards or consistent hashing.
- **Forgetting the partition key in unique constraints:** PostgreSQL rejects a primary key that does not include it. Design the key with the partition column from the start.
- **Creating partitions on demand at insert time:** inserts fail at midnight on the first of the month. Create partitions ahead of time.

## In an interview

Sharding comes up when the numbers exceed one machine: "You have 10 TB and 100,000 writes per second. What now?"

A strong answer first checks that one machine really is not enough. It then picks a shard key from the main access pattern and checks it for cardinality, even load and hot keys. It explains the mapping (logical shards with a directory, or consistent hashing), how cross-shard queries are handled, and how data moves when you add shards.

Likely follow-ups:

- **"What if one customer is huge?"** Give it its own shard through the directory, or split it with a compound key, and cache its hot reads.
- **"How do you query by email when sharded by user ID?"** A lookup table from email to user ID, itself sharded by email, or scatter-gather if the query is rare.
- **"How do you add a shard without downtime?"** Move logical shards one at a time: copy, stream changes, verify, freeze briefly, flip the directory.

## Practice

1. A table is hash-sharded with `hash(key) mod 6`. You go to 8 shards. Roughly what fraction of keys keep their shard?

> [!TIP]
> **Answer:** A key stays when `hash mod 6` equals `hash mod 8`. Over the 24 values in one cycle of the least common multiple, that happens for 0 to 5, so 6 of 24 = 25% stay and 75% move. With a directory of logical shards, only the 25% of data needed to fill the two new servers would move.

2. A ride-sharing app shards trips by `trip_id` using range sharding, with trip IDs from an auto-incrementing sequence. Writes are overloading one shard. Why, and what would you change?

> [!TIP]
> **Answer:** New trips always have the largest ID, so every insert lands in the last range. Hash the trip ID, or shard by something that spreads and matches the queries, such as a city or rider ID, then sort by time within it.

3. A monthly-partitioned table holds 24 months. A dashboard query filters only on `customer_id` and has become slower since partitioning. Why?

> [!TIP]
> **Answer:** Without a `created_at` filter the planner cannot prune, so it scans an index in each of 24 partitions instead of one. Add a time range to the query if the dashboard allows it, or keep a separate summary table keyed by customer.

## Recap

- Partitioning splits a table on one server; sharding spreads data across servers.
- Range, list and hash partitioning each fit different data. Range by time makes retention a `DROP TABLE`.
- Unique constraints on a partitioned table must include the partition key, and pruning needs the key in the query.
- A good shard key has high cardinality, even load, and appears in the most common queries.
- Monotonic keys and celebrity keys cause hot spots.
- Queries without the shard key scatter to every shard and wait for the slowest.
- `hash mod N` moves most data when N changes. Logical shards with a directory, or consistent hashing, move about 1/N.

## Further reading

- [PostgreSQL: Table Partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html): range, list and hash partitioning, pruning and the limitations.
- [Dynamo (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf): consistent hashing with virtual nodes and how partitions are assigned.
- [Bigtable (OSDI 2006)](https://research.google/pubs/bigtable-a-distributed-storage-system-for-structured-data/): range partitioning into tablets that split and move.
- [Spanner (OSDI 2012)](https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett): sharded, replicated key ranges with distributed transactions.
