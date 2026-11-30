---
title: "Migrate a billion-row table without downtime"
subtitle: "Expand, backfill, verify, cut over, contract"
---

<!-- layout: title -->
# Migrate a billion-row table without downtime
Integer to bigint, unpartitioned to partitioned, while it serves traffic

???
A chat product's messages table has 1.2 billion rows and an integer primary key that will overflow in about four months. We will change the key type and the storage layout with only seconds of blocked writes. Every step except the last can be undone.

---

<!-- layout: numbers -->
# The situation (illustrative)
- **1.62 B** ids used of **2,147,483,647**
- **132 days** of runway at 4 M inserts per day
- **1.1 TB** heap, **60 GB** of indexes
- **12,000/s** reads at peak

???
The integer key stops at about 2.15 billion. At four million messages a day we have about 132 days. The table is large and hot, so whatever we do must not block reads or flood the replicas.

---

<!-- layout: statement -->
# ALTER COLUMN TYPE rewrites everything under a full lock
About an hour of blocked reads and writes, then a terabyte of WAL to the replicas.

???
Changing integer to bigint changes the on-disk format. PostgreSQL rewrites the table and its indexes while holding an access exclusive lock, which blocks even reads. For a chat product, that is an outage.

---

<!-- layout: diagram -->
# Expand and contract
```mermaid
stateDiagram-v2
    [*] --> Expand
    Expand --> Backfill
    Backfill --> Verify
    Verify --> Backfill: mismatch
    Verify --> Cutover: all match
    Cutover --> Observe
    Observe --> Rollback: problems
    Observe --> Contract: two clean weeks
```
Only Contract is a one-way door, and it comes last.

???
We add the new table beside the old one, keep it in sync, copy history, prove the copy, and only then switch. Verification can send ranges back, and observation can send the whole system back. Dropping the old table is the only irreversible step.

---

<!-- layout: code -->
# The new table
```sql
CREATE TABLE messages_new (
  id              bigint      NOT NULL,
  conversation_id bigint      NOT NULL,
  sender_id       bigint      NOT NULL,
  body            text        NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  edited_at       timestamptz,
  deleted         boolean     NOT NULL DEFAULT false,
  PRIMARY KEY (id)
) PARTITION BY RANGE (id);
-- partitions of 100 M ids each
```

???
We partition by id range, not by created_at. A primary key on a partitioned table must include the partition key, so this keeps the key as plain id. Ids are sequential, so old partitions are still roughly old data and can be dropped for retention.

---

<!-- layout: compare -->
# How to keep the copy current
## Trigger in the database
- Same transaction as the user's write
- No application change
- Extra work per write
## Alternatives
- App dual writes: not atomic across stores
- Logical replication: for a new cluster too
- Both need sequence handling at cutover

???
We chose an after-row trigger because it runs inside the writer's transaction, so the two tables can never disagree about a committed change. Application dual writes spread migration code everywhere. Logical replication is the right tool when the data also moves to new hardware or a new major version.

---

<!-- layout: code -->
# One backfill batch
```sql
INSERT INTO messages_new
  (id, conversation_id, sender_id, body, created_at, edited_at, deleted)
SELECT id, conversation_id, sender_id, body, created_at, edited_at, deleted
FROM messages
WHERE id >= $1 AND id < $2
ORDER BY id
FOR SHARE
ON CONFLICT (id) DO NOTHING;
```

???
FOR SHARE makes the batch wait for in-flight writers and read the newest version, and skip rows deleted meanwhile. DO NOTHING means the backfill never overwrites a copy the trigger already made. Together they make the race between backfill and live writes safe.

---

<!-- layout: anim -->
# Throttled, resumable backfill
```anim
{
  "type": "array",
  "title": "Backfill cursor across id ranges (100 M each)",
  "frames": [
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 0 }, "highlight": [0], "caption": "Start at id 0. The trigger already syncs new writes." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 3 }, "done": [0, 1, 2], "highlight": [3], "muted": [4, 5, 6, 7], "caption": "Replica lag passes 5 s. The worker pauses on range 3." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "pointers": { "next": 6 }, "done": [0, 1, 2, 3, 4, 5], "highlight": [6], "caption": "Lag recovers. The worker resumes from the saved cursor." },
    { "values": ["0", "1", "2", "3", "4", "5", "6", "7"], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "All ranges copied. Verification starts." }
  ]
}
```

???
The worker copies five thousand rows per batch and saves its cursor after each one. When replica lag, read latency or WAL rate passes a limit, it pauses. Pausing costs time, not correctness, because the trigger keeps copied rows current.

---

<!-- layout: numbers -->
# Backfill budget (illustrative)
- **~1.5 TB** of WAL to copy 1.2 B rows
- **25 MB/s** WAL budget the replicas can absorb
- **~17 hours** of copying, **2 to 3 days** with pauses
- **240,000** batches of 5,000 rows

???
The WAL rate, not the row count, sets the schedule, because replicas must replay everything. At twenty-five megabytes per second, copying takes about seventeen hours. With automatic pauses at peak, plan for two to three days.

---

<!-- layout: bullets -->
# Verify by content, not by count
- Chunks of 10,000 ids: 162,000 chunks
- Count plus MD5 of ordered row text, both tables
- One REPEATABLE READ snapshot, on a replica
- Mismatch: delete range, recopy, check again
- Gate: every chunk matched before cutover

???
Matching counts would miss a trigger bug that copied a wrong column. We hash the content of every chunk in both tables within one snapshot. Because the trigger keeps both tables in the same transaction, a consistent snapshot must match exactly.

---

<!-- layout: diagram -->
# Cutover in about a second
```mermaid
sequenceDiagram
    participant Op as Operator
    participant DB as Primary
    participant App as App
    Op->>DB: BEGIN, lock_timeout 2s
    Op->>DB: LOCK both tables
    App->>DB: writes queue briefly
    Op->>DB: swap names, sequence AS bigint
    Op->>DB: add reverse sync, COMMIT
    DB-->>App: queued writes hit new table
```

???
The cutover transaction only changes the catalogue, so it takes about a second. The lock timeout matters most: if a long transaction blocks the lock, the attempt fails after two seconds instead of stalling all traffic. The reverse trigger keeps the old table exact so we can swap back.

---

<!-- layout: bullets -->
# Traps at cutover
- Foreign keys follow the table, not the name
- Recreate views, grants and policies on the new table
- Reverse sync fails once ids pass the integer limit
- Contract before that deadline, with an alert
- Rehearse cutover and rollback on a full-size copy

???
A rename does not move dependent objects, so inventory them from the catalogue. The reverse trigger writes into an integer column, so it has a hard deadline. Rehearsing on a full-size copy also catches query plans that change on the partitioned table.

---

<!-- layout: quiz -->
# Why does the backfill use ON CONFLICT DO NOTHING rather than DO UPDATE?
- DO UPDATE is not allowed on partitioned tables
- So a stale backfill read never overwrites a newer trigger copy (correct)
- DO NOTHING writes less WAL for new rows
- It makes the trigger unnecessary

???
The trigger's copy is always at least as new as anything the backfill read. If the backfill updated on conflict, a slow batch could replace a fresh edit with an old version. DO UPDATE works fine on partitioned tables; it is just the wrong semantics here.

---

<!-- layout: recap -->
# Recap
- Never rewrite a hot table under a long lock
- Expand with a trigger that syncs in the same transaction
- Backfill in small, throttled, resumable batches
- Prove equality with per-chunk checksums
- Cut over by rename with lock_timeout; keep rollback until contract

???
We changed the key type and the layout of a billion-row table with seconds of impact. The pattern is expand, backfill, verify, cut over, observe and contract. The same steps work for most large schema changes, and for moving data between clusters with logical replication.
