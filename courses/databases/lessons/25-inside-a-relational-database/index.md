---
title: "Inside a relational database"
slug: "25-inside-a-relational-database"
number: 25
module: "internals"
summary: "A tour of PostgreSQL: the process model and shared buffers, the heap and its forks, TOAST, the visibility and free space maps, vacuum and bloat, and the catalogs and statistics views."
objectives:
  - "Trace a query through an engine's processes and memory"
  - "Explain vacuum, bloat and what stops vacuum from cleaning"
  - "Read the system catalogs and statistics views to diagnose a table"
prerequisites: ["19-mvcc", "21-pages-buffers-and-storage-layout"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Database Physical Storage"
    url: "https://www.postgresql.org/docs/current/storage.html"
  - title: "PostgreSQL documentation: TOAST"
    url: "https://www.postgresql.org/docs/current/storage-toast.html"
  - title: "PostgreSQL documentation: Routine Vacuuming"
    url: "https://www.postgresql.org/docs/current/routine-vacuuming.html"
  - title: "PostgreSQL documentation: The Cumulative Statistics System"
    url: "https://www.postgresql.org/docs/current/monitoring-stats.html"
  - title: "PostgreSQL documentation: pg_class"
    url: "https://www.postgresql.org/docs/current/catalog-pg-class.html"
  - title: "PostgreSQL documentation: Visibility Map"
    url: "https://www.postgresql.org/docs/current/storage-vm.html"
---

## Why this matters

An `orders` table holds a steady 50 million rows. It took about 9.5 GB on disk in January. By March it takes 30 GB, and queries that scanned it in 20 seconds now take a minute. Nobody added rows. Each order is updated a few times as it moves from "paid" to "shipped" to "delivered", about 2,000 updates per second at peak.

The cause is in how PostgreSQL stores updates. Lesson 19 showed that MVCC never overwrites a row: an update writes a new version and leaves the old one for transactions that might still see it. Those old versions, **dead tuples**, take space until a process called **vacuum** removes them. In this scenario, a reporting tool had left a transaction open for hours, which stopped vacuum from removing anything newer than that transaction's snapshot. The table filled with dead tuples. This is **bloat**.

You cannot fix this without knowing the engine's parts: which processes run, where tables live on disk, what vacuum does and what blocks it, and which catalog views tell you. This lesson is a tour of one real engine, PostgreSQL, from connection to file. The same ideas, with different names, appear in every MVCC row store.

## Mental model

Think of PostgreSQL as a small office. A receptionist, the **postmaster**, answers each new client and hands them a dedicated clerk, a **backend process**. All clerks share one big filing table in the middle, **shared memory**, where the pages they are working on sit. A few staff never talk to clients: one writes changed pages back to the cabinets, one makes sure the log is safe, one tidies up dead rows.

```mermaid
flowchart LR
    C["Clients"] --> PM["Postmaster"]
    PM -->|"forks one per connection"| B["Backend processes"]
    B --> SM["Shared memory: shared buffers, WAL buffers, locks"]
    BG["Background writer, checkpointer"] --> SM
    AV["Autovacuum workers"] --> SM
    WW["WAL writer"] --> SM
    SM --> DF[("Data files")]
    SM --> WAL[("WAL files")]
```

Notice that each client connection is a whole operating system process, and that every process meets the others only through shared memory and the files on disk.

## Processes and memory

### One process per connection

When a client connects, the postmaster starts (forks) a new backend process for it. That backend parses, plans and runs every query on that connection until it disconnects. This design isolates sessions well: a crash in one backend cannot corrupt another's private memory, though the postmaster then resets all sessions to protect shared memory.

The cost is that each connection is a process with its own memory, typically several megabytes even when idle. A few hundred connections are fine; tens of thousands are not. That is why applications put a connection pooler in front of PostgreSQL (lesson 15).

Alongside the backends run background processes. The exact list depends on the version and settings.

| Process | What it does |
|---|---|
| Postmaster | Listens for connections, forks backends, restarts things after a crash |
| Backend | Runs one client's queries |
| Background writer | Writes some dirty buffers ahead of need, so backends find clean ones |
| Checkpointer | Runs checkpoints: flushes all dirty buffers, then records a redo point |
| WAL writer | Flushes WAL buffers to disk regularly |
| Autovacuum launcher and workers | Pick tables that need vacuum or analyze and process them |
| WAL sender | Streams WAL to replicas (lesson 26) |

### Shared and private memory

**Shared memory** holds what every process needs:

- **Shared buffers**, the buffer pool from lesson 21, sized by `shared_buffers` (128 MB by default). It uses clock sweep for eviction.
- **WAL buffers**, where log records collect before they are flushed.
- Lock tables and transaction status data.

**Private memory** belongs to one backend. The setting to know is `work_mem` (4 MB by default): the memory each sort or hash operation may use before spilling to temporary files on disk. Hash operations may use `hash_mem_multiplier` times as much, 2.0 by default since PostgreSQL 15. A complex query can run several such operations at once, and each connection can run one query, so total use can be many times `work_mem`. `maintenance_work_mem` (64 MB by default) plays the same role for `VACUUM`, `CREATE INDEX` and similar maintenance.

### A query's path

```mermaid
sequenceDiagram
    participant C as Client
    participant B as Backend
    participant SB as Shared buffers
    participant D as Disk
    C->>B: SELECT ... WHERE id = 42
    B->>B: parse, rewrite, plan
    B->>SB: need index pages, then heap page
    SB->>D: read on miss
    D-->>SB: 8 KB page
    SB-->>B: pinned buffer
    B->>B: check row visibility
    B-->>C: one row
```

Notice the visibility check. Finding the row on a page is not enough; the backend must check the row version's transaction IDs against its snapshot, as lesson 19 described, before returning it.

## The heap on disk

### Files and forks

Each table and index is a **relation**. On disk, a relation lives under the data directory as a set of files named by its **relfilenode** number. Each file grows in segments of at most 1 GB by default, so a 30 GB table is about 30 files called `16384`, `16384.1`, `16384.2` and so on.

A relation also has **forks**, separate files with suffixes:

```mermaid
flowchart TD
    R["Relation 16384"] --> M["Main fork: 16384, 16384.1, ...: the heap pages"]
    R --> F["16384_fsm: free space map"]
    R --> V["16384_vm: visibility map"]
    R --> T["Separate TOAST table for large values"]
```

You can ask PostgreSQL where a table's file lives with `SELECT pg_relation_filepath('orders');`, and how big it is with `pg_relation_size` (main fork only) or `pg_total_relation_size` (including indexes and TOAST).

The **main fork** holds the heap: slotted 8 KB pages of tuples (lesson 21), with no order. Each tuple header stores `xmin` and `xmax`, the transactions that created and deleted that version.

### TOAST: values too large for a page

A tuple must fit in one 8 KB page. To store a 50 KB JSON document or a long text, PostgreSQL uses **TOAST** (The Oversized-Attribute Storage Technique).

When a row is larger than a threshold, normally about 2 KB, PostgreSQL first tries to compress its large values. If the row is still too big, it moves values **out of line** into the table's TOAST table, split into chunks of just under 2 KB each, and leaves a small pointer in the main row. Reading the value fetches and joins the chunks.

Things worth knowing:

- Each column has a storage strategy. The default for most variable-length types, `EXTENDED`, allows both compression and out-of-line storage. `EXTERNAL` allows out-of-line but no compression, which makes substring access on large text faster.
- Compression uses `pglz` by default; PostgreSQL 14 and later can use `lz4` instead (`default_toast_compression`).
- A single value can be up to 1 GB.
- An `UPDATE` that does not change a toasted column does not rewrite that column's chunks, so updating a status field next to a large document is cheap.
- `SELECT *` on a table with large toasted columns fetches all those chunks. Selecting only the columns you need avoids that work.

### Visibility map

The **visibility map** (the `_vm` fork) stores two bits per heap page:

- **all-visible:** every tuple on the page is visible to all current and future transactions, so no dead or uncommitted versions.
- **all-frozen:** every tuple is frozen (see below), so vacuum never needs to visit the page for wraparound protection.

Vacuum sets these bits, and any change to the page clears them. Two features rely on it. **Index-only scans** can skip the heap visit for rows on all-visible pages, because no visibility check is needed. **Vacuum** skips all-visible pages, so a mostly static table is cheap to vacuum. At two bits per 8 KB page, the map for a 30 GB table is under 1 MB.

### Free space map

The **free space map** (the `_fsm` fork) records roughly how much free space each heap page has, stored in a small tree so a backend can quickly find a page with room for a new tuple. Vacuum updates it after cleaning a page. Without it, inserts would either scan for space or always append to the end of the table.

## Vacuum and bloat

### What vacuum does

An `UPDATE` in PostgreSQL writes a new tuple version and sets `xmax` on the old one. A `DELETE` only sets `xmax`. Once no running transaction could still see an old version, it is dead. `VACUUM` (plain vacuum, which autovacuum runs):

1. Scans heap pages that are not marked all-visible.
2. Removes dead tuples and their index entries, freeing their space inside the page.
3. Updates the free space map and sets visibility map bits where it can.
4. **Freezes** old tuples, marking them as visible to everyone, so their transaction IDs can be forgotten.
5. Can truncate completely empty pages at the end of the file.

Plain vacuum runs alongside normal reads and writes. It does **not** give space back to the operating system, except for empty pages at the very end. Freed space is reused by later inserts and updates in the same table. `VACUUM FULL` rewrites the whole table into a new compact file and returns the space, but it holds an `ACCESS EXCLUSIVE` lock the whole time, blocking all reads and writes.

```anim
{
  "type": "table",
  "title": "One heap page before and after vacuum",
  "columns": ["Slot", "Row", "xmin", "xmax", "State"],
  "frames": [
    { "rows": [["1", "order 7 paid", "100", "-", "live"], ["2", "order 8 paid", "101", "-", "live"]], "caption": "Two live rows on a page, created by transactions 100 and 101." },
    { "rows": [["1", "order 7 paid", "100", "205", "old version"], ["2", "order 8 paid", "101", "-", "live"], ["3", "order 7 shipped", "205", "-", "live"]], "highlightRows": [0, 2], "caption": "Transaction 205 updates order 7: a new version in slot 3, slot 1 gets xmax 205." },
    { "rows": [["1", "order 7 paid", "100", "205", "dead"], ["2", "order 8 paid", "101", "-", "live"], ["3", "order 7 shipped", "205", "-", "live"]], "highlight": [[0, 4]], "caption": "Once no snapshot older than 205 remains, slot 1 is dead but still uses space." },
    { "rows": [["1", "(free)", "-", "-", "reusable"], ["2", "order 8 paid", "101", "-", "live"], ["3", "order 7 shipped", "205", "-", "live"]], "highlight": [[0, 1], [0, 4]], "caption": "Vacuum removes the dead tuple; the free space map records room on this page." }
  ]
}
```

Notice the third step. The old version becomes removable only when no running transaction is old enough to need it. That condition is what an open transaction breaks.

### Autovacuum and when it runs

Autovacuum processes a table when its dead tuples exceed:

```text
autovacuum_vacuum_threshold + autovacuum_vacuum_scale_factor × reltuples
default: 50 + 0.2 × reltuples
```

For a 50-million-row table, that is 50 + 10,000,000 ≈ 10 million dead tuples, a fifth of the table, before autovacuum starts. On large, busy tables, people commonly lower the scale factor for that table alone:

```sql
ALTER TABLE orders SET (autovacuum_vacuum_scale_factor = 0.01);
```

Now the trigger is about 500,000 dead tuples. A similar formula, with a scale factor of 0.1 by default, decides when autovacuum runs `ANALYZE` to refresh planner statistics.

### What stops vacuum: the xmin horizon

Vacuum can only remove versions that are dead to **every** snapshot. The oldest snapshot still in use, across the whole server, sets the **xmin horizon**. Anything deleted after that point must stay. Things that hold the horizon back:

- A long-running query or a session left **idle in transaction**.
- A replica with `hot_standby_feedback` on, running long queries.
- An abandoned replication slot or prepared transaction.

While the horizon is stuck, vacuum runs, finds dead tuples, and cannot remove them. Bloat grows across every table with updates, not just the one the old transaction touched.

### HOT updates reduce the work

If an update changes no indexed column and the new version fits on the **same page**, PostgreSQL does a **heap-only tuple (HOT)** update. No index entries are added; the old version points to the new one within the page, and the page can be pruned without a full vacuum. Leaving free space on each page with a lower table `fillfactor`, for example 90, makes HOT updates more likely on update-heavy tables. `n_tup_hot_upd` in `pg_stat_user_tables` shows how many updates were HOT.

### Freezing and wraparound

Transaction IDs are 32-bit counters, so they wrap around after about 4 billion transactions, and comparisons only work for IDs within about 2 billion of each other. Vacuum freezes old tuples so their IDs no longer matter. If freezing falls far behind, autovacuum starts an aggressive anti-wraparound vacuum when a table's oldest unfrozen ID passes `autovacuum_freeze_max_age` (200 million by default). If even that cannot keep up, PostgreSQL eventually refuses new transaction IDs to protect data. Keeping vacuum healthy prevents this.

## Catalogs and statistics views

PostgreSQL describes itself in ordinary tables you can query.

**System catalogs** (in `pg_catalog`) hold definitions. `pg_class` has one row per relation: tables, indexes, sequences, views, TOAST tables. Useful columns:

- `relname`, `relkind` (`r` table, `i` index, `t` TOAST table, and others);
- `relpages` and `reltuples`: size estimates in pages and rows, updated by vacuum and analyze, used by the planner;
- `relfilenode`: the file name on disk;
- `reltoastrelid`: the table's TOAST table, if any.

**Statistics views** hold activity counters:

- `pg_stat_user_tables`: per table, `seq_scan`, `idx_scan`, `n_live_tup`, `n_dead_tup`, `n_tup_upd`, `n_tup_hot_upd`, `last_autovacuum`, `autovacuum_count`.
- `pg_statio_user_tables`: `heap_blks_read` (buffer misses) and `heap_blks_hit` (buffer hits) per table.
- `pg_stat_activity`: one row per process, with `state`, `query`, `xact_start` and `backend_xmin`.

```anim
{
  "type": "terminal",
  "title": "Finding dead tuples and their cause (output simplified)",
  "frames": [
    { "lines": ["app=> SELECT relname, n_live_tup, n_dead_tup, last_autovacuum", "app->   FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 2;"], "caption": "Ask which tables have the most dead tuples." },
    { "lines": ["app=> SELECT relname, n_live_tup, n_dead_tup, last_autovacuum", "app->   FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 2;", " relname | n_live_tup | n_dead_tup |   last_autovacuum", "---------+------------+------------+---------------------", " orders  |   50000000 |   21600000 | 2026-03-02 06:02:11", " users   |    2000000 |       1200 | 2026-03-02 08:40:05"], "caption": "orders has 21.6 million dead tuples although autovacuum ran." },
    { "lines": ["app=> SELECT pid, now() - xact_start AS age, state", "app->   FROM pg_stat_activity WHERE xact_start IS NOT NULL", "app->   ORDER BY age DESC LIMIT 1;", "  pid  |   age    |        state", "-------+----------+---------------------", " 48211 | 03:00:12 | idle in transaction"], "caption": "A session has held a transaction open for three hours." },
    { "lines": ["app=> SELECT pg_terminate_backend(48211);", " pg_terminate_backend", "----------------------", " t", "app=> VACUUM (VERBOSE) orders;"], "caption": "Ending that session releases the horizon, and vacuum can remove the dead tuples." }
  ]
}
```

Notice that autovacuum had run. The problem was not that vacuum was off, but that it was not allowed to remove anything. `pg_stat_activity` showed why.

## Worked example

Diagnose and fix the bloated `orders` table from the opening. Assumptions (illustrative):

- 50 million live rows, about 188 bytes each on disk including tuple header and slot, so about 9.5 GB when compact (as in lesson 24: about 43 rows per 8 KB page, 1.16 million pages).
- 2,000 updates per second at peak, none of them HOT, because `status` is indexed.
- Default autovacuum settings. A reporting session opened a transaction 3 hours ago and went idle.

**Step 1: dead tuples produced.** Each update leaves one dead version. 2,000 × 3 hours × 3,600 s = 21.6 million dead tuples, all newer than the stuck horizon, so none can be removed.

**Step 2: extra space.** 21.6 million × 188 bytes ≈ 4 GB of dead versions, plus 21.6 million new index entries in each index on the table. Repeated over several such incidents, without enough reuse in between, the table drifts towards the 30 GB seen in March.

**Step 3: check the autovacuum trigger.** 50 + 0.2 × 50,000,000 ≈ 10 million dead tuples. At 2,000 per second, that is 5,000 s, about 83 minutes, between autovacuum runs even when nothing blocks it, so each run faces 10 million dead tuples at once.

**Step 4: find the blocker.** `pg_stat_activity` shows a session `idle in transaction` for 3 hours. Terminate it, and set `idle_in_transaction_session_timeout` (for example 5 minutes) so it cannot happen silently again.

**Step 5: tune the table.**

- `autovacuum_vacuum_scale_factor = 0.01` makes the trigger about 500,000 dead tuples: about every 250 s at peak.
- Drop the index on `status` if few queries use it (check `idx_scan` in `pg_stat_user_indexes`), or accept non-HOT updates. With no indexed column changing and `fillfactor = 90`, most updates could become HOT.

**Step 6: reclaim space already lost.** Plain vacuum makes the roughly 20 GB of extra space reusable but does not shrink the file. To shrink it, `VACUUM FULL` would lock the table for the whole rewrite, which is unacceptable for a live order table. Options are a maintenance window, or an online rebuilding tool such as the `pg_repack` extension. If the table will refill that space within weeks, leaving it may be fine.

**Result.** With the idle session gone, a 5-minute idle-in-transaction timeout, and a 1% scale factor, dead tuples peak around 500,000, about 0.1 GB, instead of tens of millions.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Default autovacuum | No tuning, fine for small tables | Large tables wait for 20% dead tuples | Tables under a few million rows |
| Lower per-table scale factor | Smaller, more frequent vacuums | More vacuum I/O overall | Large tables with steady updates |
| Lower fillfactor (for example 90) | More HOT updates, less index churn | About 10% larger table | Update-heavy tables with unindexed changing columns |
| `VACUUM FULL` | Returns space to the OS | Exclusive lock for the whole rewrite | Maintenance window, or table is small |
| Online rebuild (`pg_repack`) | Shrinks without a long lock | Extension, extra disk during rebuild | Big bloated table that must stay online |
| Idle-in-transaction timeout | Stops forgotten sessions holding the horizon | Kills careless clients' sessions | Almost always |

Failure modes to plan for:

- **Stuck xmin horizon.** Long transactions, idle sessions, replicas with `hot_standby_feedback` or stale replication slots stop cleanup everywhere.
- **Autovacuum too slow.** Its default cost limits throttle I/O; on fast storage and big tables it may never catch up. Raise its cost limit or worker count.
- **Wraparound pressure.** If freezing falls behind, aggressive vacuums start, and in the worst case the server stops assigning transaction IDs.
- **Connection storms.** Thousands of connections mean thousands of processes and memory pressure. Use a pooler.

## Common mistakes

- **Disabling autovacuum because it "uses I/O":** dead tuples then pile up, the table bloats and wraparound protection is lost. Tune it per table instead.
- **Leaving sessions idle in transaction:** one forgotten `BEGIN` holds back cleanup for the whole server. Commit promptly and set `idle_in_transaction_session_timeout`.
- **Running `VACUUM FULL` on a live table:** it blocks all reads and writes until done. Use plain vacuum, a maintenance window or an online rebuild.
- **Expecting plain vacuum to shrink files:** it makes space reusable inside the table, not free on disk. Judge success by `n_dead_tup`, not by file size.
- **Setting `work_mem` very high globally:** each sort and hash in every connection may use it. Raise it per session or per query for heavy reports.
- **Indexing frequently updated columns without need:** it prevents HOT updates and adds index churn. Check index usage before keeping such an index.

## In an interview

This comes up as "how does PostgreSQL handle updates?", "what is vacuum?" or "our table keeps growing, why?"

A strong answer covers: one backend process per connection plus background processes sharing shared buffers; heap files of unordered 8 KB pages with forks for the free space map and visibility map; TOAST for large values; MVCC updates that leave dead tuples; vacuum to remove them, freeze old IDs and maintain the maps; the xmin horizon as the thing that blocks vacuum; and `pg_stat_user_tables` and `pg_stat_activity` as the diagnostic tools.

Likely follow-ups:

- **"Why doesn't vacuum shrink the table?"** Plain vacuum frees space inside pages for reuse and only truncates empty pages at the end. Shrinking needs a rewrite: `VACUUM FULL` or an online tool.
- **"What is a HOT update?"** An update that changes no indexed column and fits on the same page, so no new index entries are needed and the old version can be pruned cheaply.
- **"How do index-only scans avoid the heap?"** They check the visibility map; on all-visible pages no row-version check is needed, so the heap page is skipped.

## Practice

1. A table has 8 million rows and default autovacuum settings. How many dead tuples trigger autovacuum? What if you set its scale factor to 0.02?

> [!TIP]
> **Answer:** Default: 50 + 0.2 × 8,000,000 = 1,600,050. With 0.02: 50 + 160,000 = 160,050.

2. `n_dead_tup` on a busy table keeps climbing even though `last_autovacuum` updates every few minutes. What is the most likely cause, and where do you look?

> [!TIP]
> **Answer:** Something holds back the xmin horizon, so vacuum runs but cannot remove recent dead tuples. Look in `pg_stat_activity` for old `xact_start` or `backend_xmin`, especially `idle in transaction` sessions, then check replication slots and replicas with `hot_standby_feedback`.

3. A table stores a 40 KB JSON document per row and an integer `views` counter that is updated often. Does each counter update rewrite the JSON?

> [!TIP]
> **Answer:** No. The JSON is stored out of line in the TOAST table, and an update that does not change it keeps pointing at the same chunks. Only the main row, with its small TOAST pointer, gets a new version.

## Recap

- PostgreSQL forks one backend process per connection; background processes write buffers, run checkpoints, flush WAL and vacuum.
- Shared buffers and WAL buffers live in shared memory; `work_mem` is private, per sort or hash.
- Each relation is a set of 1 GB segment files plus forks: the free space map and the visibility map.
- TOAST compresses large values and moves them out of line in chunks, so rows fit in 8 KB pages.
- Updates leave dead tuples; vacuum removes them, freezes old IDs and maintains the maps, but cannot pass the xmin horizon.
- `pg_class`, `pg_stat_user_tables` and `pg_stat_activity` show size, dead tuples, vacuum history and what is blocking cleanup.

## Further reading

- [PostgreSQL: Database Physical Storage](https://www.postgresql.org/docs/current/storage.html): files, forks, the free space map, the visibility map and page layout.
- [PostgreSQL: TOAST](https://www.postgresql.org/docs/current/storage-toast.html): thresholds, storage strategies and compression for large values.
- [PostgreSQL: Routine Vacuuming](https://www.postgresql.org/docs/current/routine-vacuuming.html): vacuum, autovacuum, freezing and wraparound.
- [PostgreSQL: The Cumulative Statistics System](https://www.postgresql.org/docs/current/monitoring-stats.html): `pg_stat_user_tables`, `pg_stat_activity` and related views.
- [PostgreSQL: pg_class](https://www.postgresql.org/docs/current/catalog-pg-class.html): the catalog of tables, indexes and other relations.
