---
title: "Shard a growing database"
slug: "07-sharding-a-growing-database"
number: 7
level: "advanced"
summary: "Split an 18 TB order database that has outgrown its machine: analyse shard keys with hot-spot maths, choose fixed hash buckets with a directory, move buckets online with filtered logical replication and fencing, and handle the queries that cross shards."
afterLesson: "27-partitioning-and-sharding"
estimatedMinutes: 60
status: "review"
sources:
  - title: "PostgreSQL documentation: logical replication row filters"
    url: "https://www.postgresql.org/docs/current/logical-replication-row-filter.html"
  - title: "PostgreSQL documentation: CREATE PUBLICATION"
    url: "https://www.postgresql.org/docs/current/sql-createpublication.html"
  - title: "PostgreSQL documentation: CREATE SUBSCRIPTION"
    url: "https://www.postgresql.org/docs/current/sql-createsubscription.html"
  - title: "Consistent hashing and random trees (Karger et al., STOC 1997)"
    url: "https://dl.acm.org/doi/10.1145/258533.258660"
  - title: "Vitess documentation"
    url: "https://vitess.io/docs/"
  - title: "How Figma's databases team lived to tell the scale (Figma engineering blog)"
    url: "https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/"
---

## The problem

A food delivery marketplace keeps users, orders and order items in one PostgreSQL primary with four read replicas. The data has grown to 18 TB and adds about 1.4 TB per month. The primary already runs on the largest machine the team can buy. Four symptoms have appeared:

- **Writes.** At dinner peak, the primary takes about 35,000 row writes per second, and CPU sits near 80%. There is no bigger machine to move to.
- **Vacuum.** Autovacuum on the largest tables takes days per pass, so dead rows pile up and indexes bloat.
- **Recovery.** Restoring 18 TB from backup at an illustrative 500 MB/s takes 36,000 seconds: **10 hours**. The recovery time objective is one hour.
- **Change.** Every schema change on the biggest tables becomes a multi-day project (see [migrating a billion-row table](../06-large-table-migration/index.md)).

Read replicas solved read scaling long ago. They do nothing for writes, vacuum or restore time, because every replica holds all 18 TB and replays every write. The team needs to **shard**: split the data across many independent primaries, each holding a fraction of the rows and taking a fraction of the writes.

Sharding is easy to start and hard to undo. The decisions that matter are which column decides where a row lives (the **shard key**), how a key maps to a machine, how data moves when machines are added, and what happens to queries that need rows from more than one shard. This case study builds on [partitioning and sharding](../../lessons/27-partitioning-and-sharding/index.md) and [replication and high availability](../../lessons/26-replication-and-high-availability/index.md).

## Requirements

### Functional

- Create an order with its items for a user, atomically.
- Show a user's order history, newest first.
- Look up one order by id, from any service (courier app, support tools).
- Show a merchant the orders they received today.
- Log in by email; emails are unique across all users.
- Analytics and finance reporting continue from the warehouse (see [the analytics warehouse case study](../05-analytics-warehouse/index.md)).

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Write capacity | 10× today's peak without redesign | growth is about 50% per year |
| Restore time per shard | under 1 hour | recovery objective |
| Downtime while sharding or resharding | none; under 2 s of paused writes per moved unit | marketplace runs around the clock |
| User-facing latency | p99 unchanged for single-user queries | the common path must not pay for sharding |
| Balance | no shard above 1.3× the average load | the hottest shard sets the capacity |
| Correctness | no lost or duplicated orders during moves | money and food |

## Estimates

Illustrative numbers.

**Rows and growth.**

- 120 M registered users, 20 M active per day.
- 30 M orders per day, 3 items per order, about 4 status events per order.
- Per order on disk: order row about 250 bytes, items 3 × 120 bytes, events 4 × 100 bytes: about **1 KB of heap**. Indexes add about 60%, so about **1.6 KB per order**.
- 30 M × 1.6 KB ≈ **48 GB per day ≈ 1.4 TB per month**.

**Throughput.**

- 30 M orders ÷ 86,400 s ≈ 350 orders per second on average. Dinner peak is about 10× average: **3,500 orders per second**.
- About 10 row writes per order over its life: **35,000 row writes per second** at peak.
- About 150,000 queries per second at peak, mostly user-scoped reads.

**After sharding into 32 shards.**

- Storage: 18 TB ÷ 32 ≈ **560 GB per shard**, growing about 45 GB per month each.
- Writes: 35,000 ÷ 32 ≈ **1,100 row writes per second per shard** at peak.
- Restore: 560 GB ÷ 500 MB/s ≈ **19 minutes**, inside the 1-hour target.
- Each shard keeps a primary and a replica, so 64 database servers in total, each much smaller than today's.

**Buckets.** We will hash keys into 4,096 fixed buckets (explained below).

- 120 M users ÷ 4,096 ≈ 29,300 users per bucket.
- 18 TB ÷ 4,096 ≈ **4.4 GB per bucket**: small enough to move in a few minutes.
- 4,096 ÷ 32 = 128 buckets per shard.

**Control data.** The bucket map has 4,096 rows: a few hundred kilobytes, cached in every application process. The email lookup table has 120 M rows at about 80 bytes plus a primary key index: roughly 15 GB, which fits on one small database.

## API

The application reaches the shards through a small routing library. These are the queries it runs.

**Route a user.** In application code, with a fixed, documented hash function:

```text
bucket   = stable_hash64(user_id) mod 4096
shard_id = bucket_map[bucket].shard_id      -- cached, versioned
```

Use a hash with a published specification, such as xxHash64 or MurmurHash3, and a fixed seed. Never use a language's built-in hash for strings or objects: some runtimes seed it randomly per process, which would send the same user to different shards.

**Create an order.** One transaction on one shard. The order id embeds the bucket in its top 12 bits.

```sql
BEGIN;
INSERT INTO orders (bucket, order_id, user_id, merchant_id, status, total_cents)
VALUES ($1, ($1::bigint << 50) | nextval('order_seq'), $2, $3, 'placed', $4)
RETURNING order_id;
INSERT INTO order_items (bucket, order_id, line_no, product_id, quantity, price_cents)
VALUES ($1, $5, 1, $6, $7, $8), ($1, $5, 2, $9, $10, $11);  -- $5: order_id returned above
COMMIT;
```

**User history.** One shard, one index range scan.

```sql
SELECT order_id, status, total_cents, created_at
FROM orders
WHERE bucket = $1 AND user_id = $2
ORDER BY created_at DESC
LIMIT 20;
```

**Order by id.** The router computes `bucket = order_id >> 50`, finds the shard, and runs a primary key lookup on `(bucket, order_id)`. No directory lookup per order and no fan-out.

**Merchant's orders today.** A merchant's orders are spread over every shard, so this query goes to a separate read model, kept current by change data capture (see Deep dives).

**Log in by email.** First the control database, then one shard.

```sql
-- control database
SELECT user_id, bucket FROM email_lookup WHERE email = $1;
-- then the user's shard
SELECT user_id, name FROM users WHERE bucket = $2 AND user_id = $1;
```

**Move a bucket.** Covered in Deep dives; it uses `CREATE PUBLICATION ... WHERE`, `CREATE SUBSCRIPTION`, and versioned updates to the bucket map.

## Data model

There are two kinds of database: one small **control database** and 32 identical **shards**.

The control database holds the directory and global lookups:

```sql
CREATE TABLE shards (
  shard_id smallint PRIMARY KEY,
  dsn      text NOT NULL,
  state    text NOT NULL CHECK (state IN ('active', 'draining', 'retired'))
);

CREATE TABLE bucket_map (
  bucket   smallint PRIMARY KEY CHECK (bucket BETWEEN 0 AND 4095),
  shard_id smallint NOT NULL REFERENCES shards,
  state    text     NOT NULL DEFAULT 'serving' CHECK (state IN ('serving', 'frozen')),
  version  bigint   NOT NULL DEFAULT 1
);

CREATE TABLE bucket_moves (
  move_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  bucket      smallint NOT NULL REFERENCES bucket_map,
  from_shard  smallint NOT NULL REFERENCES shards,
  to_shard    smallint NOT NULL REFERENCES shards,
  phase       text NOT NULL CHECK (phase IN
                ('copying', 'catching_up', 'frozen', 'switched', 'cleaned', 'aborted')),
  started_at  timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CHECK (from_shard <> to_shard)
);
CREATE UNIQUE INDEX one_open_move_per_bucket
  ON bucket_moves (bucket) WHERE phase NOT IN ('cleaned', 'aborted');

CREATE TABLE email_lookup (
  email   text     PRIMARY KEY,
  user_id bigint   NOT NULL UNIQUE,
  bucket  smallint NOT NULL
);
```

Each shard has the same schema. Every sharded table carries a `bucket` column, and it leads every primary key:

```sql
CREATE TABLE users (
  bucket     smallint    NOT NULL CHECK (bucket BETWEEN 0 AND 4095),
  user_id    bigint      NOT NULL,
  email      text        NOT NULL,
  name       text        NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (bucket, user_id)
);

-- On shard 5. Every shard uses its own shard_id as START, so values never
-- collide across shards, even after buckets move. Allows up to 1,024 shards.
CREATE SEQUENCE order_seq START WITH 5 INCREMENT BY 1024;

CREATE TABLE orders (
  bucket      smallint    NOT NULL,
  order_id    bigint      NOT NULL,
  user_id     bigint      NOT NULL,
  merchant_id bigint      NOT NULL,
  status      text        NOT NULL,
  total_cents bigint      NOT NULL CHECK (total_cents >= 0),
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (bucket, order_id),
  FOREIGN KEY (bucket, user_id) REFERENCES users (bucket, user_id),
  CHECK (order_id >> 50 = bucket)
);
CREATE INDEX orders_by_user ON orders (bucket, user_id, created_at DESC);

CREATE TABLE order_items (
  bucket      smallint NOT NULL,
  order_id    bigint   NOT NULL,
  line_no     smallint NOT NULL,
  product_id  bigint   NOT NULL,
  quantity    integer  NOT NULL CHECK (quantity > 0),
  price_cents bigint   NOT NULL,
  PRIMARY KEY (bucket, order_id, line_no),
  FOREIGN KEY (bucket, order_id) REFERENCES orders (bucket, order_id)
);

-- Fencing: a shard accepts writes only for buckets it owns.
CREATE TABLE owned_buckets (bucket smallint PRIMARY KEY);

CREATE FUNCTION bucket_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM owned_buckets WHERE bucket = NEW.bucket) THEN
    RAISE EXCEPTION 'bucket % is not owned by this shard', NEW.bucket;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER users_bucket_guard BEFORE INSERT OR UPDATE ON users
  FOR EACH ROW EXECUTE FUNCTION bucket_guard();
CREATE TRIGGER orders_bucket_guard BEFORE INSERT OR UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION bucket_guard();
CREATE TRIGGER order_items_bucket_guard BEFORE INSERT OR UPDATE ON order_items
  FOR EACH ROW EXECUTE FUNCTION bucket_guard();
```

Why `bucket` leads every key:

- **Co-location.** A user, their orders and their items share a bucket, so they always live on the same shard. Foreign keys work, and order creation is a local transaction.
- **Cheap moves.** All rows of a bucket sit in one primary key range, so copying or deleting a bucket is an index range scan.
- **Replication filters.** PostgreSQL row filters on a publication may only use replica identity columns for updates and deletes to be published. Because `bucket` is part of every primary key, a filter on `bucket` is valid.

The order id layout: the top 12 bits hold the bucket (0 to 4,095), and the low 50 bits hold the sequence value. The largest id is 4,095 × 2^50 plus a 50-bit value, about 4.6 × 10^18, inside the signed 64-bit limit of about 9.2 × 10^18. Each shard can issue 2^50 ÷ 1,024 ≈ 1.1 trillion order ids.

## High-level design

```mermaid
flowchart LR
    APP["App servers"] --> RT["Routing library"]
    RT --> CTL[("Control DB")]
    RT --> S0[("Shard 0")]
    RT --> S1[("Shard 1")]
    RT --> SN[("Shard 31")]
    S0 --> CDC["CDC stream"]
    S1 --> CDC
    SN --> CDC
    CDC --> MRM[("Merchant read model")]
    CDC --> WH[("Warehouse")]
```

Every request starts in the routing library inside the application. It holds a cached copy of the bucket map with its version number, refreshed every few seconds and on any "not owned" error. User-scoped work goes straight to one shard. Merchant views read a separate read model fed by change data capture from all shards, and reporting reads the warehouse. No query on the hot path fans out to all 32 shards.

## Deep dives

### Shard key analysis and hot-spot maths

The shard key decides two things: **balance** (does each shard get a fair share of the load?) and **locality** (do common queries hit one shard?). Write down the top queries first, then score each candidate key against them.

| Candidate | User history | Order by id | Merchant view | Balance |
|---|---|---|---|---|
| `created_at` range | 1 shard if recent | needs a directory | 1 shard if recent | all writes on the newest shard |
| `merchant_id` hash | all shards | needs a directory | 1 shard | skewed by big merchants |
| `order_id` hash | all shards | 1 shard | all shards | even |
| `user_id` hash | 1 shard | 1 shard (bucket in id) | all shards | even unless one user is huge |

`user_id` wins on locality for the most frequent queries. Now check balance with numbers, because "hashing spreads load evenly" is only true when no single key value is large.

The measure is **max shard load ÷ average shard load**. With 32 shards, each shard should get 1/32 = 3.125% of writes.

- **`created_at` range.** Every new order lands on the shard that owns "now". That shard takes 100% of inserts: **32× the average**.
- **`merchant_id`.** Merchant sizes are skewed. Suppose the biggest merchant, a national chain, takes 4% of all orders. Its shard gets that 4% plus a normal share of the other 96%: 4% + 96% ÷ 32 = 7%. That is **7 ÷ 3.125 ≈ 2.2×** the average. Worse, adding shards does not help: at 128 shards, the same shard has 4% + 96% ÷ 128 = 4.75% against an average of 0.78%, about **6.1×**.
- **`user_id`.** The biggest user is a corporate catering account with 50,000 orders per day, 0.17% of the total. Its shard gets 0.17% + 99.83% ÷ 32 ≈ 3.29%: **1.05×**. The whale's own bucket is about 7× an average bucket, but the shard holds 128 buckets, so the extra is only 5% at shard level.
- **`order_id` hash.** Perfectly even (1.0×), but every user history query fans out to 32 shards.

```anim
{
  "type": "bars",
  "title": "Hottest shard as a multiple of average, 32 shards",
  "unit": "x average",
  "frames": [
    { "bars": [{ "label": "created_at", "value": 32 }], "caption": "Range on time: the newest shard takes every insert, 32 times average." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }], "highlight": ["merchant_id"], "caption": "Merchant: a 4% chain makes its shard 2.2 times average." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }, { "label": "user_id", "value": 1.05 }], "highlight": ["user_id"], "caption": "User: the biggest account adds only 5% to its shard." },
    { "bars": [{ "label": "created_at", "value": 32 }, { "label": "merchant_id", "value": 2.2 }, { "label": "user_id", "value": 1.05 }, { "label": "order_id", "value": 1 }], "highlight": ["order_id"], "caption": "Order id: perfectly even, but user history fans out to all shards." }
  ]
}
```

The chart makes the trade visible: `order_id` is the most even, but `user_id` is nearly as even and keeps the hottest queries on one shard. Our balance target is 1.3×, and `user_id` meets it with a wide margin.

Two follow-ups complete the analysis. First, **re-check the whale over time**: if one account grew to 5% of orders, its bucket would dominate a shard. The bucket map can then give that one bucket a shard of its own. Second, **count the cross-shard cost of the losing queries**: the merchant view is now all-shard, so it needs its own answer.

### Directory, hash, or both

How does a key find its shard? There are three classic answers.

**Hash modulo shard count.** `shard = hash(user_id) mod 32`. No lookup, no state. But when you go from 32 to 33 shards, the result changes for about 32/33 of all keys, about 97% of the data. Resharding means moving almost everything.

**Consistent hashing.** Shards own arcs of a hash ring; adding a shard moves only the keys on its new arc, about 1/33 of the data. It is the standard answer for caches. For databases it has two weaknesses: you cannot choose where a particular hot key goes, and keeping arcs balanced needs many virtual nodes per shard.

**A directory.** A table maps each key to a shard. It is completely flexible, but a per-user directory has 120 M rows, must be consulted on every request, and becomes its own scaling and availability problem.

The design combines the first and third: **hash into a fixed number of buckets, then map buckets through a small directory.**

```mermaid
flowchart LR
    U["user_id 9001"] --> H["stable hash"]
    H --> B["mod 4096 = bucket 17"]
    B --> M["bucket_map, cached"]
    M --> S["shard 5"]
    O["order_id"] --> X["top 12 bits = bucket 17"]
    X --> M
```

The hash step never changes, because the bucket count is fixed forever. Only the bucket-to-shard map changes, and it has 4,096 rows, so every process can cache all of it. Moving a bucket changes one row. Going from 32 to 64 shards moves exactly half of the buckets, the minimum possible, and you choose which ones.

Pick the bucket count once, large enough for the biggest cluster you can imagine: 4,096 buckets allow 4,096 shards with one bucket each, and 1,024 shards with four each. A bucket must also be small enough to move quickly. At 4.4 GB today, it is.

### Moving a bucket online

The same procedure handles the initial split and every later rebalance. For the initial split, the old monolith becomes "shard 0" and owns all 4,096 buckets. You add the `bucket` column with the expand-and-contract method from the previous case study, then move buckets out, 128 to each new shard.

A move uses PostgreSQL logical replication with a **row filter** (PostgreSQL 15 or later) so that only one bucket's rows travel.

```sql
-- On the source shard
CREATE PUBLICATION move_bucket_17
  FOR TABLE users WHERE (bucket = 17),
            orders WHERE (bucket = 17),
            order_items WHERE (bucket = 17);

-- On the target shard: copies existing rows, then streams changes
CREATE SUBSCRIPTION move_bucket_17
  CONNECTION 'host=source-shard dbname=orders user=mover'
  PUBLICATION move_bucket_17;
```

The target does not own bucket 17 yet, so its guard trigger would reject the rows. It does not, because logical replication apply workers run with `session_replication_role = replica`, and ordinary triggers do not fire in that mode. Application writes still go through the guard.

```mermaid
sequenceDiagram
    participant Mv as Mover
    participant Src as Source shard
    participant Dst as Target shard
    participant Ctl as Control DB
    Mv->>Src: CREATE PUBLICATION with bucket filter
    Mv->>Dst: CREATE SUBSCRIPTION, copy then stream
    Dst-->>Mv: caught up, lag under 1 s
    Mv->>Ctl: bucket 17 state frozen, version + 1
    Mv->>Src: remove 17 from owned_buckets
    Mv->>Src: wait for older transactions, read LSN
    Dst-->>Mv: applied past that LSN
    Mv->>Src: checksum bucket 17
    Mv->>Dst: checksum bucket 17
    Mv->>Dst: add 17 to owned_buckets
    Mv->>Ctl: bucket 17 on target, serving, version + 1
```

Walk through the write pause. It starts at "frozen" and ends at the last arrow. In between:

1. **Freeze.** Routers that see `frozen` hold writes for bucket 17 and retry every 100 ms. Reads continue from the source.
2. **Fence.** Removing 17 from `owned_buckets` on the source makes the guard reject any write from a router whose cached map is stale. This is what makes the move safe without trusting every cache to refresh in time.
3. **Drain.** Transactions that passed the guard before the fence may still commit. Wait until no transaction older than the fence is open (check `pg_stat_activity`), then read `pg_current_wal_lsn()`. Every write to bucket 17 is now before that position.
4. **Catch up.** Wait until the subscription's slot on the source reports a confirmed position past that LSN.
5. **Verify.** Compare row counts and a hash of ordered rows for the bucket on both sides, as in the migration case study. At 4.4 GB, this takes seconds when the bucket is warm in cache; for a cold bucket, verify before freezing and re-verify only the rows changed since.
6. **Switch.** The target adds 17 to `owned_buckets`, and the control database points bucket 17 at the target with a new version.

The mover records each step in `bucket_moves.phase`, so a crashed mover can resume or abort cleanly:

```mermaid
stateDiagram-v2
    [*] --> copying
    copying --> catching_up: initial copy done
    catching_up --> frozen: lag under 1 s
    frozen --> switched: caught up and verified
    frozen --> aborted: timeout, unfreeze source
    catching_up --> aborted: error
    switched --> cleaned: source rows deleted
    cleaned --> [*]
    aborted --> [*]
```

Notice that `aborted` is reachable from every phase before `switched`. Until the map points at the target, the source holds the complete bucket, so an abort only re-adds it to the source's `owned_buckets` and unfreezes it. Nothing is lost.

Steps 1 to 6 take about one to two seconds, inside the 2-second target. Afterwards, drop the subscription and publication, and delete bucket 17 from the source in batches. Until the delete, rollback is easy: put 17 back in the source's `owned_buckets`, point the map back, and drop the target's copy.

**How long does a rebalance take?** Doubling from 32 to 64 shards moves 2,048 buckets × 4.4 GB ≈ 9 TB. With four moves in parallel at an illustrative 100 MB/s each, that is 9 TB ÷ 400 MB/s ≈ 22,500 s, about **6 hours**, with each bucket paused for a second or two at its own switch.

### Cross-shard queries and global rules

Sharding by user makes four things harder. Each gets a specific answer rather than a general "scatter-gather everything".

**The merchant view.** A merchant's orders are on all 32 shards. Scatter-gather works, but its latency is the slowest of 32 responses. If each shard answers within its p99 99% of the time, the chance that at least one of 32 is slower than its p99 is 1 − 0.99^32 ≈ 28%. The fan-out query's typical latency becomes the shards' tail latency. Instead, a consumer reads the CDC stream from all shards and maintains `merchant_orders`, keyed by `(merchant_id, created_at)`, in a separate database. The view is a few seconds stale, which merchants accept, and it is one index range scan.

**Global uniqueness of email.** Each shard can only enforce uniqueness within itself. The control database's `email_lookup` table enforces it globally: sign-up inserts the email first (the primary key rejects duplicates), then creates the user on its shard. If the second step fails, a cleanup job removes lookup rows with no user after a timeout.

**Transactions across users.** A gift-card transfer between two users on different shards cannot be one local transaction. PostgreSQL does support two-phase commit (`PREPARE TRANSACTION`), but it is off by default, and a coordinator crash leaves prepared transactions holding locks until someone resolves them. Prefer a saga: debit on one shard with an outbox event, credit on the other through an idempotent consumer, and compensate on failure.

**Reporting.** Totals across all users go to the warehouse, fed by the same CDC stream. The shards never run cross-shard aggregates.

When scatter-gather is the right tool, for rare admin searches for example, make it explicit: a per-shard timeout, a limit pushed to each shard, a merge of the sorted results in the router, and a response that says when some shards did not answer.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Stale routing cache | write sent to the old shard | fence with `owned_buckets`; refresh map on error and retry |
| Move stalls during catch-up | bucket stays frozen too long | freeze only after lag is under 1 s; abort and unfreeze after 5 s |
| Hot bucket from a growing whale | one shard above balance target | move that bucket to a quieter shard, or a dedicated one |
| Control database down | no new logins; cached routing still works | replicate it; routers keep the last map |
| One shard down | 1/32 of users affected | per-shard failover; other shards unaffected |
| Schema change on 32 shards | shards briefly on different versions | backward-compatible migrations applied shard by shard |
| Sequence ranges | id collision after moves | `INCREMENT BY 1024` with per-shard `START` |
| Fan-out queries creep back | tail latency and load on every shard | review new queries for a bucket filter |

The "one shard down" row is a real improvement over the monolith. Before, a primary failure affected every user. Now it affects 3% of them, and a restore takes 19 minutes instead of 10 hours.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Bigger machine | no code change | there is no bigger machine | it still exists |
| Split by feature (separate databases per domain) | simple, clear ownership | the largest domain still outgrows a box | several unrelated hot domains |
| Hash mod N | no directory | resharding moves almost all data | shard count never changes |
| Fixed buckets plus directory (chosen) | cheap, controlled moves | a control database and a mover tool | growing data, long life |
| Per-key directory | full placement control | huge lookup table on every request | few very large tenants |
| Distributed SQL database | sharding and moves handled for you | new system, different performance profile | starting fresh or team lacks ops depth |
| Sharding middleware (for example Citus or Vitess) | routing and moves are built in | adopt its model and limits | you want this design without writing it |

The table's last two rows matter. The design in this case study is roughly what sharding middleware does internally. Building it yourself makes sense when you need tight control or have unusual constraints. Otherwise, evaluate an existing system first.

## Evolution

**At 10× (350,000 row writes per second at peak).** Go from 32 to 128 shards by moving buckets: each shard keeps 32 buckets. Moves run continuously in the background with a rate limit. The control database adds a replica and the routing cache gets a push channel so freezes propagate in milliseconds.

**At 100×.** 4,096 buckets still allow up to 4,096 shards, but at that size the single control database and the bucket count both deserve review. Some teams split by region at this point: each region has its own set of shards for its own users, and cross-region access is rare. Merchant read models and the warehouse become sharded systems of their own.

What does not change: the shard key follows the hottest queries, a fixed bucket layer separates hashing from placement, moves are copy, catch up, fence and switch, and anything that crosses shards gets its own deliberate path.

## Interview walkthrough

Frame this as a database design interview. The interviewer is looking for key selection with numbers, a resharding plan, and honesty about cross-shard costs.

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Why shard now? Writes, vacuum, 10-hour restore. What are the top five queries? |
| 5 to 10 min | Estimate | 18 TB, 35,000 writes/s peak; 32 shards gives 560 GB and 1,100 writes/s each, 19-minute restore. |
| 10 to 18 min | Shard key | Score candidates against the queries; hot-spot maths: 32×, 2.2×, 1.05×, 1.0×. Choose `user_id`. |
| 18 to 24 min | Data model | `bucket` leading every key; order id with embedded bucket; sequence per shard; guard trigger. |
| 24 to 30 min | Routing | Hash to 4,096 buckets, directory to shards; why not mod N or a per-user directory. |
| 30 to 40 min | Moving data | Filtered logical replication, freeze, fence, drain, catch up, verify, switch. Draw the sequence. |
| 40 to 45 min | Cross-shard | Merchant read model, email lookup, sagas, warehouse. 10× and 100×. |

Likely follow-up questions:

- **"What if a single user becomes 10% of the traffic?"** Their bucket can move to a dedicated shard. If one user outgrows a whole shard, that user needs a different key, such as `(user_id, order_month)`, which is a product-specific change.
- **"How do you stop a stale router writing to the old shard?"** The source removes the bucket from `owned_buckets` before the switch, and its guard trigger rejects the write; the router refreshes its map and retries.
- **"Why not consistent hashing?"** It moves little data too, but you cannot choose where a hot key goes, and balance needs many virtual nodes. Fixed buckets with a directory give both small moves and placement control.

## Further reading

- [PostgreSQL: logical replication row filters](https://www.postgresql.org/docs/current/logical-replication-row-filter.html): filter rules, including the replica identity restriction used here.
- [PostgreSQL: CREATE PUBLICATION](https://www.postgresql.org/docs/current/sql-createpublication.html): publication syntax and options.
- [PostgreSQL: CREATE SUBSCRIPTION](https://www.postgresql.org/docs/current/sql-createsubscription.html): initial copy, streaming and slot handling on the subscriber.
- [Consistent hashing and random trees](https://dl.acm.org/doi/10.1145/258533.258660): the original consistent hashing paper.
- [Vitess documentation](https://vitess.io/docs/): a sharding layer for MySQL with keyspace ids, resharding workflows and routing, close to the design here.
- [How Figma's databases team lived to tell the scale](https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/): a first-party account of horizontally sharding PostgreSQL in production.
