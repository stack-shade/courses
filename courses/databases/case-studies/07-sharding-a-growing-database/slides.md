---
title: "Shard a growing database"
subtitle: "Shard keys, buckets, online moves and cross-shard queries"
---

<!-- layout: title -->
# Shard a growing database
Split 18 TB across 32 primaries without stopping the marketplace

???
A food delivery marketplace has outgrown the largest database machine it can buy. We will choose a shard key with numbers, design routing that makes resharding cheap, and move data while serving traffic. Treat it as a database design interview.

---

<!-- layout: numbers -->
# Why shard now (illustrative)
- **18 TB** on one primary, growing **1.4 TB** per month
- **35,000** row writes per second at dinner peak
- **10 hours** to restore from backup, against a 1-hour target
- Replicas help reads only; every replica holds all 18 TB

???
Read replicas solved reads long ago. They cannot help with write volume, vacuum time or restore time, because each one holds everything and replays every write. Only splitting the data reduces those.

---

<!-- layout: numbers -->
# After sharding into 32
- **560 GB** per shard
- **1,100** row writes per second per shard at peak
- **19 minutes** to restore one shard
- **4,096** buckets of about **4.4 GB** each

???
Thirty-two shards bring every number inside its target with room to grow. The buckets are the unit we will move between shards. At four point four gigabytes, a bucket copies in minutes.

---

<!-- layout: compare -->
# Scoring shard keys against queries
## Locality
- `user_id`: history and order lookup on one shard
- `merchant_id`: merchant view on one shard
- `order_id`: lookup on one shard, history fans out
## Balance
- `created_at`: newest shard takes every insert
- `merchant_id`: skewed by big chains
- `user_id` and `order_id`: even

???
Write down the top queries first, then score each key for locality and balance. User id keeps the hottest queries on one shard. The next slide checks balance with numbers instead of trusting that hashing is always even.

---

<!-- layout: anim -->
# Hot-spot maths
```anim
{
  "type": "bars",
  "title": "Hottest shard as a multiple of average, 32 shards",
  "unit": "x average",
  "frames": [
    { "bars": [{ "label": "created_at", "value": 32 }], "caption": "Range on time: the newest shard takes every insert." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }], "highlight": ["merchant_id"], "caption": "A chain with 4% of orders makes its shard 2.2 times average." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }, { "label": "user_id", "value": 1.05 }], "highlight": ["user_id"], "caption": "The biggest user adds only 5% to its shard." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }, { "label": "user_id", "value": 1.05 }, { "label": "order_id", "value": 1 }], "highlight": ["order_id"], "caption": "Order id is perfectly even but scatters user history." }
  ]
}
```

???
Time ranges put every insert on one shard, thirty-two times the average. A merchant with four percent of orders makes its shard two point two times average, and that gets worse as shards are added. The largest user adds five percent to its shard. User id meets the 1.3 times target easily.

---

<!-- layout: diagram -->
# Hash to buckets, then a directory
```mermaid
flowchart LR
    U["user_id"] --> H["stable hash mod 4096"]
    O["order_id"] --> X["top 12 bits"]
    H --> B["bucket 17"]
    X --> B
    B --> M["bucket_map, cached"]
    M --> S["shard 5"]
```
The hash never changes; only the 4,096-row map does.

???
Hash modulo shard count would move almost all data when a shard is added. A per-user directory would be huge. Fixed buckets plus a tiny map give both: moves are small, and we choose where each bucket goes. Order ids carry their bucket in the top twelve bits, so lookups need no directory hop.

---

<!-- layout: code -->
# Bucket leads every key
```sql
CREATE TABLE orders (
  bucket      smallint NOT NULL,
  order_id    bigint   NOT NULL,
  user_id     bigint   NOT NULL,
  merchant_id bigint   NOT NULL,
  status      text     NOT NULL,
  total_cents bigint   NOT NULL,
  PRIMARY KEY (bucket, order_id),
  FOREIGN KEY (bucket, user_id) REFERENCES users (bucket, user_id),
  CHECK (order_id >> 50 = bucket)
);
```

???
A user's rows share a bucket, so foreign keys and transactions stay local. A bucket is one primary key range, which makes copying and deleting it cheap. And it lets a replication row filter on bucket publish updates and deletes, because bucket is part of the replica identity.

---

<!-- layout: diagram -->
# Moving one bucket
```mermaid
sequenceDiagram
    participant Mv as Mover
    participant Src as Source
    participant Dst as Target
    participant Ctl as Control DB
    Mv->>Dst: subscribe, bucket filter
    Mv->>Ctl: freeze bucket
    Mv->>Src: fence and drain
    Dst-->>Mv: caught up, verified
    Mv->>Ctl: map to target, unfreeze
```

???
The target subscribes to a publication filtered to one bucket, copies it and streams changes. We freeze writes for that bucket, fence the source so stale routers are rejected, and wait for the target to catch up. After verification, the map points at the target. The pause is about one to two seconds.

---

<!-- layout: bullets -->
# Fencing makes stale caches safe
- Each shard lists the buckets it owns
- A guard trigger rejects writes for other buckets
- Router refreshes its map on rejection and retries
- Replication apply workers bypass ordinary triggers
- Drain older transactions before reading the final LSN

???
We cannot guarantee every router sees the freeze instantly. The guard trigger turns a stale cache into a clean error and a retry, not a lost write. Logical replication workers run in replica mode, so the target's guard does not block the copy.

---

<!-- layout: numbers -->
# Rebalancing cost
- **2,048** buckets move when going from 32 to 64 shards
- **9 TB** of data copied
- **~6 hours** at four parallel moves of 100 MB/s
- **1 to 2 s** paused writes per bucket

???
Doubling the cluster moves exactly half the buckets, the minimum possible. Four parallel moves finish in about six hours. Each user only notices a pause of a second or two when their own bucket switches.

---

<!-- layout: bullets -->
# Queries that cross shards
- Merchant view: CDC into a merchant-keyed read model
- Fan-out to 32 shards makes p99 the normal case
- Email uniqueness: lookup table in the control database
- Cross-user money moves: saga, not two-phase commit
- Totals and reports: the warehouse

???
Each cross-shard need gets its own path. With 32 shards, a fan-out query sees a slower-than-p99 shard about 28 percent of the time. A read model keyed by merchant is a few seconds stale and answers with one index scan.

---

<!-- layout: quiz -->
# Why not hash user_id modulo the shard count?
- Hashing is too slow on every request
- It cannot keep a user's orders together
- Adding one shard remaps almost every key (correct)
- It needs a directory lookup per request

???
With modulo N, changing N changes the result for nearly all keys: going from 32 to 33 moves about 97 percent of the data. Fixed buckets keep the hash stable and move only the buckets you choose.

---

<!-- layout: recap -->
# Recap
- Choose the shard key from top queries, then check hot spots
- Fixed hash buckets plus a small cached directory
- Bucket in every key and in order ids
- Move online: copy, catch up, freeze, fence, verify, switch
- Give each cross-shard query its own deliberate path

???
We split eighteen terabytes into thirty-two shards keyed by user. Buckets make resharding cheap and controlled. Fencing keeps moves safe with stale caches. Merchant views, global uniqueness and reports each have their own answer instead of fanning out everywhere.
