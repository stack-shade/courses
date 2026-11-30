---
title: "Partitioning and sharding"
subtitle: "Module 6: Scaling and beyond SQL"
---

<!-- layout: title -->
# Partitioning and sharding
Split a table into pieces, then spread the pieces across servers.

???
Replication copies all the data to every server. Today we split the data instead. First into partitions on one server, then into shards across many servers, and finally we look at how to add servers later without moving everything.

---

<!-- layout: numbers -->
# A table that outgrew its server
- **2 billion rows**, 1.6 TB in one table
- **40 minutes** for the nightly retention DELETE
- **40,000 writes/s** at peak, heading to 6 TB

???
The nightly delete is slow, floods the replicas with WAL and leaves bloat. Later, the write rate passes what one machine can handle. Replicas do not help with writes, because every replica applies every write too.

---

<!-- layout: diagram -->
# Two levels: shards, then partitions
```mermaid
flowchart LR
    App --> RT{"Router"}
    RT -->|"keys A to H"| S1[(Shard 1)]
    RT -->|"keys I to Z"| S2[(Shard 2)]
    S1 --> P1["monthly partitions"]
    S2 --> P2["monthly partitions"]
```
The shard key picks a server; the partition key picks a table inside it.

???
Think of partitions as drawers in one filing cabinet and shards as extra cabinets in other rooms. The router uses the shard key to pick a server. Inside each server, tables are often partitioned by time so old data is easy to drop.

---

<!-- layout: code -->
# Range partitioning in PostgreSQL
```sql
CREATE TABLE events (
  event_id   bigint      NOT NULL,
  created_at timestamptz NOT NULL,
  payload    jsonb,
  PRIMARY KEY (event_id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE events_2026_11 PARTITION OF events
  FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
```

???
The parent table holds no rows. Each partition holds one month, with the lower bound included and the upper bound excluded. Notice the primary key includes created at, because unique constraints on a partitioned table must include the partition key.

---

<!-- layout: compare -->
# Pruning and retention
## Pruning
- Filter on the partition key
- Planner skips non-matching partitions
- No key in the filter: scan them all
## Retention
- `DETACH` then `DROP TABLE`
- Milliseconds, no dead rows
- Create next month's partition early

???
Partitioning pays off when queries filter on the partition key, because the planner skips the rest. The biggest win is often retention. Dropping a month is a file removal, not millions of row deletes.

---

<!-- layout: section -->
# Sharding
When one server is not enough.

???
Partitioning does not add CPU, memory or disk. When the writes or the data outgrow one machine, you spread them across servers.

---

<!-- layout: bullets -->
# A good shard key
- **High cardinality**: far more values than shards
- **Even load**: no value much busier than others
- **Locality**: common queries include the key
- Multi-tenant app: `tenant_id`. Chat: `conversation_id`

???
Locality usually decides the key, because a query that includes the key hits one shard. Then check cardinality and load. Country, for example, has too few values, and one country may hold half your users.

---

<!-- layout: anim -->
# Hash sharding spreads keys

```anim
{
  "type": "array",
  "title": "shard = hash(user_id) mod 4",
  "frames": [
    { "values": ["u101", "u102", "u103", "u104", "u105", "u106", "u107", "u108"], "caption": "Eight users arrive with consecutive IDs." },
    { "values": ["u101:2", "u102:0", "u103:3", "u104:1", "u105:2", "u106:3", "u107:0", "u108:1"], "highlight": [0, 4], "caption": "Hash each ID (illustrative). u101 and u105 go to shard 2." },
    { "values": ["u101:2", "u102:0", "u103:3", "u104:1", "u105:2", "u106:3", "u107:0", "u108:1"], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "Two users per shard. Neighbours are spread apart." }
  ]
}
```

???
Consecutive IDs come in. After hashing, they land on different shards, two per shard. That spreads inserts evenly. The price is that a range query over these IDs must now visit every shard.

---

<!-- layout: bullets -->
# Hot spots
- **Monotonic keys** with range sharding: every insert hits the last shard
- Fix: hash the key, or prefix it with a spreading value
- **Celebrity keys**: one tenant or account far busier
- Fix: own shard, a sub-key, or caching

???
Timestamps and auto-increment IDs always produce the newest key, so range sharding sends all inserts to one place. A single huge key is different: hashing cannot split one key, so you isolate it or split it with a second column.

---

<!-- layout: numbers -->
# Cross-shard queries cost more
- **N×** the work for scatter-gather over N shards
- **18%** of queries slow at 20 shards if each is slow 1% of the time
- **0** cross-shard transactions is the cheapest number

???
A query without the shard key must ask every shard and wait for the slowest one. One minus zero point nine nine to the twentieth is about eighteen percent. Cross-shard transactions need two-phase commit or a distributed SQL system, so the best shard key makes them rare.

---

<!-- layout: section -->
# Resharding
Adding servers without moving everything.

???
Sooner or later you need more shards. How much data moves depends entirely on the mapping from key to server.

---

<!-- layout: compare -->
# Hash mod N versus consistent hashing
## Hash mod N
- Change N from 4 to 5
- A key stays only if both mods agree
- About **80%** of keys move
## Consistent hashing
- Servers and keys on a hash ring
- New server takes keys from neighbours
- About **20%** move (1/N)

???
With hash mod N, almost every key changes shard when N changes. Consistent hashing, used in the Dynamo paper with virtual nodes, moves only the share the new server needs. Our simulation measured seventy-nine point nine percent versus seventeen point five percent.

---

<!-- layout: anim -->
# Moving logical shards

```anim
{
  "type": "bars",
  "title": "Data per server while adding a fifth",
  "unit": "GB",
  "max": 260,
  "frames": [
    { "bars": [{ "label": "S1", "value": 250 }, { "label": "S2", "value": 250 }, { "label": "S3", "value": 250 }, { "label": "S4", "value": 250 }], "caption": "Four servers hold 250 GB each (illustrative)." },
    { "bars": [{ "label": "S1", "value": 250 }, { "label": "S2", "value": 250 }, { "label": "S3", "value": 250 }, { "label": "S4", "value": 250 }, { "label": "S5", "value": 0 }], "highlight": ["S5"], "caption": "An empty S5 joins the directory." },
    { "bars": [{ "label": "S1", "value": 225 }, { "label": "S2", "value": 225 }, { "label": "S3", "value": 225 }, { "label": "S4", "value": 225 }, { "label": "S5", "value": 100 }], "highlight": ["S5"], "caption": "Logical shards move one at a time." },
    { "bars": [{ "label": "S1", "value": 200 }, { "label": "S2", "value": 200 }, { "label": "S3", "value": 200 }, { "label": "S4", "value": 200 }, { "label": "S5", "value": 200 }], "caption": "200 GB moved: 20% of the data." }
  ]
}
```

???
Four servers hold two hundred fifty gigabytes each. A fifth joins the directory empty. Logical shards move to it one at a time, each server giving up fifty gigabytes. In total two hundred gigabytes move, where hash mod N would have moved about eight hundred.

---

<!-- layout: bullets -->
# Moving one logical shard live
- **Copy** a snapshot to the target
- **Stream** changes until it is seconds behind
- **Verify** counts and checksums
- **Freeze** writes briefly, catch up, flip the directory
- **Clean up** the old copy later

???
Use a fixed, large number of logical shards, such as one thousand twenty-four, mapped to servers through a directory. Moving one is a copy, a change stream, a check and a short freeze. Each freeze affects only a tiny slice of keys.

---

<!-- layout: numbers -->
# Worked example: a SaaS app
- **25,000 writes/s** and 6 TB: start with **8 shards**
- **1,024** logical shards, 128 per server
- **2,000 writes/s** ceiling before a tenant gets its own server
- **~2.4 TB** moved, about 7 hours, to go from 8 to 10

???
Sharding by tenant ID keeps ninety-nine percent of queries on one shard. Eight servers give room for a year of growth. The largest tenant is watched against a ceiling, and the next resharding moves about a fifth of the data at a throttled rate over a few nights.

---

<!-- layout: quiz -->
# Why is a timestamp a poor range shard key?
- Timestamps have low cardinality
- Every new row has the largest key, so all inserts hit one shard (correct)
- Timestamps cannot be hashed
- Range queries become impossible

???
Timestamps have plenty of distinct values. The problem is that they only go up, so with range sharding the newest shard takes every insert while the rest sit idle.

---

<!-- layout: recap -->
# Recap
- Partition on one server; shard across servers
- Range by time makes retention a `DROP TABLE`
- Shard key: cardinality, even load, query locality
- Watch monotonic and celebrity keys
- Logical shards plus a directory move about 1/N of data

???
Partitioning and sharding both turn on one choice of key. Next lesson we leave the relational model and look at document, key-value, wide-column and graph databases, starting from access patterns.
