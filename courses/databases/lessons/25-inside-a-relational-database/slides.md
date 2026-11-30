---
title: "Inside a relational database"
subtitle: "Module 5: Storage engines and internals"
---

<!-- layout: title -->
# Inside a relational database
A tour of PostgreSQL, from connection to file.

???
This lesson ties the module together by touring one real engine. We follow the processes, the memory, the files on disk, and the cleanup process that keeps tables from bloating.

---

<!-- layout: numbers -->
# A table that grew by itself (illustrative)
- **50 M** rows, unchanged all quarter
- **9.5 GB** in January, **30 GB** in March
- **2,000 updates/s** at peak
- **3 hours** one session sat idle in a transaction

???
The row count never changed, but the table tripled in size. Every update leaves an old row version behind, and a forgotten transaction stopped vacuum from removing any of them. By the end of this lesson you will be able to diagnose this from the catalogs.

---

<!-- layout: diagram -->
# Processes and shared memory
```mermaid
flowchart LR
    C["Clients"] --> PM["Postmaster"]
    PM -->|"fork"| B["Backends"]
    B --> SM["Shared buffers, WAL buffers, locks"]
    AV["Autovacuum"] --> SM
    BG["Checkpointer, bgwriter"] --> SM
    SM --> D[("Data and WAL files")]
```
One process per connection; they meet in shared memory.

???
The postmaster forks a backend process for each connection. Backends and background processes share the buffer pool and WAL buffers in shared memory. That is why a pooler matters: every connection is a whole process.

---

<!-- layout: compare -->
# Shared versus private memory
## Shared
- `shared_buffers`: **128 MB** default
- WAL buffers, lock tables
- Clock sweep eviction
## Per backend
- `work_mem`: **4 MB** per sort or hash
- `maintenance_work_mem`: **64 MB**
- Many operations can each use `work_mem`

???
Shared buffers are the buffer pool from lesson twenty-one. Work mem is private and applies to every sort and hash operation, so a complex query on many connections can use many multiples of it. Raise it per session for heavy reports, not globally.

---

<!-- layout: anim -->
# A query's path

```anim
{
  "type": "sequence",
  "title": "SELECT one order by id",
  "participants": ["Client", "Postmaster", "Backend", "Shared buffers", "Disk"],
  "messages": [
    { "from": "Client", "to": "Postmaster", "label": "connect", "caption": "The client connects to the postmaster." },
    { "from": "Postmaster", "to": "Backend", "label": "fork", "caption": "The postmaster starts a backend for this connection." },
    { "from": "Client", "to": "Backend", "label": "SELECT ... WHERE id = 42", "caption": "Queries go straight to the backend from now on." },
    { "from": "Backend", "to": "Backend", "label": "parse, rewrite, plan", "caption": "The backend parses the SQL and picks an index scan." },
    { "from": "Backend", "to": "Shared buffers", "label": "index and heap pages", "caption": "It asks shared buffers for the pages it needs." },
    { "from": "Shared buffers", "to": "Disk", "label": "read 8 KB on miss", "caption": "Pages that are not cached are read from disk." },
    { "from": "Backend", "to": "Client", "label": "visible row", "caption": "After a visibility check, the row is returned." }
  ]
}
```

???
The postmaster only handles the connection. The backend parses, plans and executes, fetching index and heap pages through shared buffers. Before returning a row, it checks the version's transaction IDs against its snapshot.

---

<!-- layout: section -->
# The heap on disk
Files, forks and large values.

???
Now the files that hold a table. Each one has a main data file and some smaller companion files.

---

<!-- layout: diagram -->
# A relation's files
```mermaid
flowchart TD
    R["Relation 16384"] --> M["Main fork: 1 GB segments"]
    R --> F["_fsm: free space map"]
    R --> V["_vm: visibility map"]
    R --> T["TOAST table"]
```
`pg_relation_filepath('orders')` shows where it lives.

???
The main fork holds unordered eight kilobyte heap pages, split into one gigabyte files. The free space map helps inserts find room. The visibility map records which pages are all visible or all frozen. Large values live in a separate TOAST table.

---

<!-- layout: bullets -->
# TOAST: values bigger than a page
- Rows over about **2 KB** get large values **compressed**
- Still too big: moved **out of line** in chunks
- `pglz` by default, `lz4` from PostgreSQL 14
- Up to **1 GB** per value
- Unchanged toasted values are **not rewritten** on update

???
A tuple must fit in a page, so large values are compressed and, if needed, moved to a side table in chunks. The main row keeps a small pointer. Updating a small column next to a large document does not copy the document.

---

<!-- layout: compare -->
# Two maps per table
## Visibility map
- **2 bits** per heap page
- All-visible and all-frozen
- Lets **index-only scans** skip the heap
- Lets vacuum **skip** clean pages
## Free space map
- Free space per heap page
- Stored as a small tree
- Lets inserts **find room** quickly
- Updated by vacuum

???
The visibility map is tiny, two bits per page, but it powers index-only scans and keeps vacuum cheap on static tables. The free space map tells inserts which pages have room, so freed space gets reused.

---

<!-- layout: section -->
# Vacuum and bloat
Cleaning up after MVCC.

???
Every update and delete leaves an old row version behind. Vacuum is the process that removes those versions.

---

<!-- layout: anim -->
# One page, before and after vacuum

```anim
{
  "type": "table",
  "title": "Heap page with an update",
  "columns": ["Slot", "Row", "xmax", "State"],
  "frames": [
    { "rows": [["1", "order 7 paid", "-", "live"], ["2", "order 8 paid", "-", "live"]], "caption": "Two live rows." },
    { "rows": [["1", "order 7 paid", "205", "old"], ["2", "order 8 paid", "-", "live"], ["3", "order 7 shipped", "-", "live"]], "highlightRows": [0, 2], "caption": "An update adds a new version." },
    { "rows": [["1", "order 7 paid", "205", "dead"], ["2", "order 8 paid", "-", "live"], ["3", "order 7 shipped", "-", "live"]], "highlight": [[0, 3]], "caption": "No snapshot needs it: dead." },
    { "rows": [["1", "(free)", "-", "reusable"], ["2", "order 8 paid", "-", "live"], ["3", "order 7 shipped", "-", "live"]], "highlight": [[0, 3]], "caption": "Vacuum frees the slot for reuse." }
  ]
}
```

???
The update writes a new version in slot three and marks slot one with the updating transaction. Once no snapshot is old enough to need slot one, it is dead. Vacuum removes it and records the free space, but the file does not shrink.

---

<!-- layout: code -->
# When autovacuum runs
```text
trigger = autovacuum_vacuum_threshold
        + autovacuum_vacuum_scale_factor × reltuples
default = 50 + 0.2 × 50,000,000 ≈ 10,000,000 dead tuples

ALTER TABLE orders SET (autovacuum_vacuum_scale_factor = 0.01);
-- now ≈ 500,000 dead tuples
```

???
By default autovacuum waits until a fifth of the table is dead. On a fifty million row table that is ten million dead tuples per run. Lowering the scale factor for big busy tables gives smaller, more frequent vacuums.

---

<!-- layout: statement -->
# Vacuum cannot pass the xmin horizon
One idle transaction blocks cleanup in every table.

???
Vacuum only removes versions that no snapshot could still see. The oldest open snapshot on the server sets that limit. A session idle in a transaction, a long query, a stale replication slot or a replica with hot standby feedback can all hold it back.

---

<!-- layout: anim -->
# Diagnosing it from the catalogs

```anim
{
  "type": "terminal",
  "title": "Dead tuples and their cause (output simplified)",
  "frames": [
    { "lines": ["app=> SELECT relname, n_dead_tup FROM pg_stat_user_tables", "app->   ORDER BY n_dead_tup DESC LIMIT 1;", " relname | n_dead_tup", "---------+------------", " orders  |   21600000"], "caption": "orders holds 21.6 million dead tuples." },
    { "lines": ["app=> SELECT pid, now() - xact_start AS age, state", "app->   FROM pg_stat_activity ORDER BY age DESC NULLS LAST LIMIT 1;", "  pid  |   age    |        state", "-------+----------+---------------------", " 48211 | 03:00:12 | idle in transaction"], "caption": "One session has been idle in a transaction for 3 hours." },
    { "lines": ["app=> SELECT pg_terminate_backend(48211);", " pg_terminate_backend", "----------------------", " t"], "caption": "Ending it lets vacuum remove the dead tuples." }
  ]
}
```

???
The statistics view shows which table has the dead tuples. The activity view shows the session holding the horizon. Terminate it, then set an idle in transaction timeout so it cannot happen silently again.

---

<!-- layout: bullets -->
# Fixes that last
- Set `idle_in_transaction_session_timeout`
- Lower the **scale factor** on big, busy tables
- Use **fillfactor 90** and avoid needless indexes for **HOT** updates
- Shrink files with a window or an **online rebuild**, not live `VACUUM FULL`

???
Prevent forgotten transactions with a timeout. Make vacuum run more often on large tables. HOT updates avoid index churn when no indexed column changes and the page has room. And remember that only a rewrite returns space to the operating system.

---

<!-- layout: quiz -->
# Why does plain VACUUM usually not shrink the table file?
- It only runs on indexes
- It frees space inside pages for reuse and only truncates empty pages at the end (correct)
- It waits for the next checkpoint
- It needs VACUUM FULL to start first

???
Plain vacuum marks dead space as reusable and records it in the free space map. Only fully empty pages at the end of the file are cut off. Returning space to the operating system needs a full rewrite.

---

<!-- layout: recap -->
# Recap
- One **backend process** per connection, sharing **shared buffers**
- Heap files in **1 GB segments**, plus **FSM** and **VM** forks
- **TOAST** moves large values out of line
- **Vacuum** removes dead tuples, but not past the **xmin horizon**
- Diagnose with `pg_class`, `pg_stat_user_tables`, `pg_stat_activity`

???
That completes the storage module. You can now follow a query from connection to page and back, and explain why tables bloat. The next module scales out: replication, partitioning and other data models.
