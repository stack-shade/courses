---
title: "Operations and choosing a database"
subtitle: "Module 6: Scaling and beyond SQL"
---

<!-- layout: title -->
# Operations and choosing a database
Backups that restore, monitoring that warns, and choices you can defend.

???
This is the last lesson of the course. We cover how to back up a database so you can restore it to any moment, how to prove the backups work, how to upgrade and monitor safely, and how to choose a database with a written rationale.

---

<!-- layout: numbers -->
# One bad Tuesday
- **1.2 million** rows deleted in **4 s** by a missing WHERE
- **2.5 days** of data lost restoring Sunday's dump
- **23 days** old: the newest dump that actually worked

???
The delete replicated to every replica within milliseconds. The nightly dump would lose two and a half days, and then the team found the dump job had been failing silently for three weeks. None of this needed new technology, only better habits.

---

<!-- layout: diagram -->
# A photograph plus a diary
```mermaid
flowchart LR
    BB["Base backup"] --> RS["Restore files"]
    WA["Archived WAL"] --> RP["Replay WAL"]
    RS --> RP
    RP -->|"stop at target"| DB[("Database at 14:31")]
```
Base backup plus archived WAL equals any point in time.

???
The base backup is a full copy at one moment. The archived write-ahead log is every change since. Restore the copy, replay the log, and stop at the moment you choose. That is point-in-time recovery, the same mechanism as crash recovery, started from an older copy.

---

<!-- layout: compare -->
# Logical versus physical backups
## Logical: `pg_dump`
- Rows and schema, one database
- Portable across versions
- Single-table restore
- Slow restore, no PITR
## Physical: `pg_basebackup`
- Data files, whole cluster
- Same major version only
- Fast copy restore
- PITR with WAL archiving

???
Logical dumps are portable and flexible but must re-insert every row and rebuild every index. Physical backups restore at copy speed and, with archived WAL, reach any moment. Most production setups use physical backups as the main protection and logical dumps on the side.

---

<!-- layout: code -->
# Archiving and recovery settings
```ini
# primary
archive_mode = on
archive_command = 'test ! -f /mnt/archive/%f && cp %p /mnt/archive/%f'

# recovery server, plus a recovery.signal file
restore_command = 'cp /mnt/archive/%f %p'
recovery_target_time = '2026-11-24 14:31:00+00'
```

???
The primary copies each completed WAL segment to the archive and must never overwrite a file. To recover, restore a base backup on a new server, tell it how to fetch WAL and where to stop, and start it. This is the simple pattern from the docs; production setups use a backup tool.

---

<!-- layout: anim -->
# Recovering from the bad delete

```anim
{
  "type": "table",
  "title": "Point-in-time recovery",
  "columns": ["Time", "Event", "Recovery action"],
  "frames": [
    { "rows": [["Sun 02:00", "Base backup", "-"], ["Sun to Tue", "WAL archived", "-"]], "caption": "A base backup and every WAL segment since." },
    { "rows": [["Sun 02:00", "Base backup", "-"], ["Sun to Tue", "WAL archived", "-"], ["Tue 14:32", "Bad DELETE", "-"]], "highlightRows": [2], "caption": "At 14:32 the bad delete commits." },
    { "rows": [["Sun 02:00", "Base backup", "Restore files"], ["Sun to Tue", "WAL archived", "Replay WAL"], ["Tue 14:32", "Bad DELETE", "-"]], "highlight": [[0, 2], [1, 2]], "caption": "Restore files and replay WAL on a new server." },
    { "rows": [["Sun 02:00", "Base backup", "Restore files"], ["Sun to Tue", "WAL archived", "Replay WAL"], ["Tue 14:31", "Target", "Stop, check, promote"], ["Tue 14:32", "Bad DELETE", "Never replayed"]], "highlightRows": [2], "caption": "Replay stops at 14:31; the delete never applies." }
  ]
}
```

???
Sunday's base backup and the archived WAL are the inputs. At fourteen thirty-two the delete commits. On a new server we restore the files and replay the WAL, stopping at fourteen thirty-one, so the delete is never applied. Good writes after fourteen thirty-one must be copied back from the damaged server, which is why we never restore over it.

---

<!-- layout: statement -->
# A backup you have never restored is a hope
Automate weekly restore drills and measure real RTO and RPO.

???
Backup jobs fail silently. Disks fill, credentials expire, a WAL segment goes missing, or the restore simply takes longer than the target. Only an actual restore tells you, so schedule one every week and record how long it took and how old the data was.

---

<!-- layout: bullets -->
# What a restore drill checks
- Server reaches the target time with no missing WAL
- Key table row counts match production
- Application queries return sensible results
- Restore duration is inside the RTO
- A failure pages someone

???
The drill restores to a scratch server, runs these checks, records the numbers and destroys the server. Keep at least one backup copy in a different location and account, encrypted, so one mistake cannot delete both the database and its backups.

---

<!-- layout: anim -->
# Choosing a base backup schedule

```anim
{
  "type": "bars",
  "title": "Worst-case restore time, 500 GB database",
  "unit": "minutes",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "Weekly: copy", "value": 42 }, { "label": "Weekly: replay", "value": 47 }], "caption": "Weekly: 42 minutes to copy, up to 47 to replay." },
    { "bars": [{ "label": "Weekly: total", "value": 89 }], "highlight": ["Weekly: total"], "caption": "89 minutes misses the 60-minute RTO." },
    { "bars": [{ "label": "Weekly: total", "value": 89 }, { "label": "Daily: total", "value": 49 }], "highlight": ["Daily: total"], "caption": "Daily backups cut replay to 7 minutes: 49 total." }
  ]
}
```

???
Restore time is copy time plus replay time. Copying five hundred gigabytes takes about forty-two minutes regardless of schedule. With weekly base backups, replaying up to a week of WAL adds forty-seven minutes and misses the one-hour target. Daily base backups cut replay to seven minutes.

---

<!-- layout: bullets -->
# Major-version upgrade paths
- **Dump and restore**: simple, downtime grows with size
- **`pg_upgrade --link`**: minutes, rollback is your backup
- **Logical replication**: seconds of downtime, more setup
- Always rehearse on a restored copy first

???
Minor releases are a binary swap and a restart. Major versions change internal formats, so you pick one of three paths. Whichever you pick, read the release notes, rehearse on a copy, take a fresh backup, and follow the post-upgrade steps such as refreshing planner statistics.

---

<!-- layout: bullets -->
# Monitoring signals
- Query latency and top queries
- Connections, long and **idle-in-transaction** sessions
- Replication lag and **slot retention**
- Disk space, WAL growth, **archive failures**
- **Transaction ID age** and autovacuum

???
Beyond the four golden signals, databases have their own early warnings. Long transactions block vacuum, slots and failed archiving fill disks, and transaction ID age climbs toward wraparound protection. Each of these gives you hours or days of warning if you watch it.

---

<!-- layout: compare -->
# Page or ticket?
## Page now
- Error rate above target
- Latency above target
- Primary unreachable
## Ticket for daytime
- Disk at 80%
- Slot retaining 20 GB
- Restore drill failed

???
Page on symptoms users feel right now. Send tickets for causes that are building slowly, because they give you time to fix them calmly. Paging on everything trains people to ignore pages.

---

<!-- layout: diagram -->
# Choosing a database
```mermaid
flowchart TD
    A["Access patterns and rates"] --> B["Size and growth"]
    B --> C{"Fits one server plus replicas?"}
    C -->|"yes"| D["Relational default"]
    C -->|"no"| E["Shard, NoSQL or distributed SQL"]
    D --> F["Add derived stores for search, vectors, metrics"]
```
Add stores for measured reasons, and write the reasons down.

???
Start from access patterns and size. If the data fits one relational server with replicas, that is the default, because it brings transactions, constraints, ad hoc queries and mature tooling. Move beyond it only when the numbers or the query shapes demand it, and add specialised stores as derived copies.

---

<!-- layout: bullets -->
# The decision record
- Context: access patterns, size, consistency, RPO and RTO
- Options considered, with costs
- Decision and the reasons
- Who runs it, and how it is backed up
- What would make us revisit

???
Write the choice down in a short record. When someone asks a year later why you did not use another database, the record answers. And if the conditions it lists have changed, it tells you it is time to revisit.

---

<!-- layout: quiz -->
# A table was dropped an hour ago. What do you do first?
- Fail over to a replica
- Restore last night's dump over production
- Restore a base backup to a new server and replay WAL to just before the drop (correct)
- Run VACUUM to recover the rows

???
Replicas already dropped the table too, and restoring over production destroys the good writes made since. Point-in-time recovery to a new server lets you check the result, then copy the table back or switch over.

---

<!-- layout: recap -->
# Recap
- Base backup plus archived WAL gives PITR
- RTO is copy time plus replay time; measure it
- Automate restore drills; keep copies elsewhere
- Rehearse major upgrades on a copy
- Page on symptoms; ticket on slow causes
- Default to relational; record every choice

???
That completes the course. You can now model data, write and tune queries, keep it correct under concurrency, explain the engine underneath, and replicate, shard, operate and choose databases with numbers to back each decision.
