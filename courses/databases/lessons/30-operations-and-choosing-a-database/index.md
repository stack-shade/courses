---
title: "Operations and choosing a database"
slug: "30-operations-and-choosing-a-database"
number: 30
module: "scaling"
summary: "Logical and physical backups, point-in-time recovery, restore drills, major-version upgrades, the signals worth monitoring, and a written framework for choosing a database."
objectives:
  - "Plan backups with point-in-time recovery and prove them with restore drills"
  - "Monitor the signals that predict database incidents"
  - "Choose a database with a written rationale based on access patterns, scale and team"
prerequisites: ["20-write-ahead-logging-and-recovery", "26-replication-and-high-availability"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PostgreSQL documentation: Continuous Archiving and Point-in-Time Recovery"
    url: "https://www.postgresql.org/docs/current/continuous-archiving.html"
  - title: "PostgreSQL documentation: SQL Dump"
    url: "https://www.postgresql.org/docs/current/backup-dump.html"
  - title: "PostgreSQL documentation: Upgrading a PostgreSQL Cluster"
    url: "https://www.postgresql.org/docs/current/upgrading.html"
  - title: "PostgreSQL documentation: The Cumulative Statistics System"
    url: "https://www.postgresql.org/docs/current/monitoring-stats.html"
  - title: "Google SRE book: Monitoring Distributed Systems"
    url: "https://sre.google/sre-book/monitoring-distributed-systems/"
  - title: "Spanner: Google's Globally-Distributed Database (OSDI 2012)"
    url: "https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett"
---

## Why this matters

It is Tuesday, 14:32. An engineer runs a cleanup script against what they think is the staging database. It is production. The script runs `DELETE FROM subscriptions WHERE plan = 'legacy'`, but a bug drops the condition, and 1.2 million rows disappear in four seconds.

Within milliseconds, both replicas delete the same rows. Replication did exactly its job.

The team's backup is a nightly `pg_dump`, last run on Sunday at 02:00. Restoring it brings back the subscriptions, but loses two and a half days of everything else: sign-ups, plan changes and payments. Then they discover that the dump job has been failing silently for three weeks, because the disk it writes to filled up. The newest usable dump is 23 days old.

None of this needed new technology. It needed three operational habits: backups that can restore to any moment, restores that are tested, and monitoring that notices when something quietly breaks. This lesson covers those habits, then ends the course with a method for choosing a database in the first place.

## Mental model

A database backup strategy is a photograph plus a diary. The photograph is a full copy of the data at one moment: a **base backup**. The diary is every change made since: the archived **write-ahead log**. To get the database as it was at any moment, restore the photograph and replay the diary up to that moment.

```mermaid
flowchart LR
    BB["Base backup: Sunday 02:00"] --> RS["Restore files"]
    WA["Archived WAL: Sunday to now"] --> RP["Replay WAL"]
    RS --> RP
    RP -->|"stop at target time"| DB[("Database as of Tuesday 14:31")]
```

Notice that the base backup alone gives only one point in time, and the WAL alone is useless without a starting point. Together they give **point-in-time recovery** (PITR). Lesson 20 showed the same mechanism for crash recovery. PITR just starts from an older copy and stops on purpose.

Two numbers frame every plan:

- **RPO** (recovery point objective): how much recent data you can lose. Continuous WAL archiving gets it down to seconds or minutes.
- **RTO** (recovery time objective): how long the restore can take. It depends on how much data you copy and how much WAL you replay.

## Backups: logical and physical

### Logical backups

A **logical backup** writes the data out as SQL statements or a portable archive. In PostgreSQL, `pg_dump` dumps one database from a consistent snapshot while the database keeps running. `pg_dumpall` dumps every database plus cluster-wide objects such as roles, and `pg_dumpall --globals-only` dumps just those.

```bash
# Custom-format dump of one database, compressed
pg_dump --format=custom --dbname=shop --file=shop.dump

# Restore into an empty database using 4 parallel jobs
createdb shop_restore
pg_restore --dbname=shop_restore --jobs=4 shop.dump
```

Logical dumps are portable across major versions and machine architectures, and you can restore a single table from them. Their weaknesses are speed and granularity. A restore must re-insert every row and rebuild every index, which can take hours for a large database. And a dump captures one moment only, so it cannot do point-in-time recovery.

### Physical backups

A **physical backup** copies the database's files. In PostgreSQL, `pg_basebackup` copies the whole cluster's data directory from a running server over a replication connection.

```bash
# Tar-format, compressed base backup, with the WAL needed to make it consistent
pg_basebackup --pgdata=/backups/base-2026-11-29 --format=tar --gzip \
  --wal-method=stream --progress
```

Restoring a physical backup is a file copy, so it runs at disk and network speed, with no index rebuilds. Combined with archived WAL, it supports PITR. The cost is rigidity: you restore the whole cluster, on the same major version, not one table. Backup tools built on this idea add scheduling, retention, compression, encryption and incremental backups, and PostgreSQL 17 added incremental base backups to `pg_basebackup` itself.

| Property | Logical (`pg_dump`) | Physical (`pg_basebackup` + WAL) |
|---|---|---|
| What is copied | Rows and schema as SQL or archive | Data files and WAL |
| Scope | One database, or chosen tables | Whole cluster |
| Restore speed | Slow: re-insert and reindex | Fast: copy files, replay WAL |
| Point-in-time recovery | No | Yes, with WAL archiving |
| Across major versions | Yes | No |
| Good for | Small databases, migrations, single-table recovery | Production recovery with low RPO and RTO |

Most production setups use physical backups with WAL archiving as the main protection and take occasional logical dumps for portability and single-table restores.

## Point-in-time recovery and restore testing

### Archiving

To archive WAL in PostgreSQL, you turn on archiving and tell the server how to copy each completed WAL segment somewhere safe:

```ini
# postgresql.conf (simplified example from the docs pattern; use a real backup tool in production)
wal_level = replica
archive_mode = on
archive_command = 'test ! -f /mnt/archive/%f && cp %p /mnt/archive/%f'
```

`%p` is the path of the WAL file to archive and `%f` is its file name. The command must return success only when the file is safely stored, and must refuse to overwrite an existing file. If it fails, PostgreSQL keeps the segment and retries, so a broken archive shows up as WAL piling up on the primary's disk. That is one of the signals to monitor.

WAL segments are 16 MB by default and are archived when full. On a quiet database a segment might take a long time to fill, so `archive_timeout` forces a switch after a set number of seconds, which bounds the RPO.

### Restoring to a moment

To recover to just before the bad delete:

1. Provision a new server. Do not overwrite the damaged one; you may need it.
2. Restore the most recent base backup taken *before* the target time.
3. Set `restore_command` (how to fetch archived WAL) and `recovery_target_time`, and create a `recovery.signal` file.
4. Start the server. It replays WAL from the archive and stops at the target.
5. Check the data. If it is right, promote the server. If not, choose another target and try again.

```ini
# postgresql.conf on the recovery server
restore_command = 'cp /mnt/archive/%f %p'
recovery_target_time = '2026-11-24 14:31:00+00'
```

```anim
{
  "type": "table",
  "title": "Point-in-time recovery for Tuesday's delete",
  "columns": ["Time", "Event", "Recovery action"],
  "frames": [
    { "rows": [["Sun 02:00", "Base backup taken", "-"]], "caption": "Sunday's base backup is the photograph." },
    { "rows": [["Sun 02:00", "Base backup taken", "-"], ["Sun to Tue", "WAL archived every few minutes", "-"]], "caption": "Every WAL segment since then is in the archive: the diary." },
    { "rows": [["Sun 02:00", "Base backup taken", "-"], ["Sun to Tue", "WAL archived every few minutes", "-"], ["Tue 14:32", "DELETE without WHERE", "-"]], "highlightRows": [2], "caption": "At 14:32 the bad delete commits and replicates everywhere." },
    { "rows": [["Sun 02:00", "Base backup taken", "Restore files"], ["Sun to Tue", "WAL archived every few minutes", "Replay WAL"], ["Tue 14:32", "DELETE without WHERE", "-"]], "highlight": [[0, 2], [1, 2]], "caption": "On a new server, restore Sunday's files and replay archived WAL." },
    { "rows": [["Sun 02:00", "Base backup taken", "Restore files"], ["Sun to Tue", "WAL archived every few minutes", "Replay WAL"], ["Tue 14:31", "Recovery target", "Stop, check, promote"], ["Tue 14:32", "DELETE without WHERE", "Never replayed"]], "highlightRows": [2], "caption": "Replay stops at 14:31. The delete is never applied." }
  ]
}
```

Notice that the recovered server is missing every change after 14:31, not only the delete. Good writes between 14:31 and the moment you stop the application must be recovered separately, for example by comparing the recovered table with the damaged database and copying the missing rows across. That is why you keep the damaged server.

### Test your restores

A backup you have never restored is a hope, not a backup. Backups fail silently in many ways: the job stops running, the disk fills, credentials expire, the archive is missing one WAL segment, or the backup works but takes 14 hours to restore when your RTO is 1 hour.

A **restore drill** is a scheduled, automated restore to a scratch server:

```mermaid
flowchart TD
    S["Scheduled drill, weekly"] --> R["Restore latest base backup to scratch server"]
    R --> W["Replay WAL to a recent target time"]
    W --> V{"Checks pass?"}
    V -->|"yes"| M["Record restore time and data age"]
    V -->|"no"| A["Page the on-call engineer"]
    M --> D["Destroy scratch server"]
```

Notice that the drill produces two numbers, how long the restore took and how old the newest data was. Those are your measured RTO and RPO. Compare them with the targets every week.

Checks worth automating:

- The restored server starts and reaches the target without missing WAL.
- Row counts of key tables are close to production's at that time.
- A few application queries return sensible results, such as the newest order's timestamp.
- The restore duration is inside the RTO with margin.

Also protect the backups themselves. Keep at least one copy in a different location and account from the database, so that one mistake or one compromised credential cannot delete both. Encrypt them, since a backup contains everything the database does.

## Major-version upgrades

Minor releases, such as 17.1 to 17.2, fix bugs and security issues without changing the on-disk format. You install the new binaries and restart, and you should apply them promptly.

Major versions change internal formats, so the data must be converted or copied. There are three general paths:

| Path | How it works | Downtime | Choose when |
|---|---|---|---|
| Dump and restore | `pg_dump` old, restore into new | Long: proportional to data size | Small databases, or a cleanup is wanted anyway |
| In-place upgrade (`pg_upgrade`) | Converts the cluster's catalog; with `--link` it reuses the data files | Minutes, mostly independent of size | Most single-server upgrades |
| Logical replication | New-version server subscribes to the old one, then you switch over | Seconds at the switch | Large, busy databases that cannot stop for long |

Whichever path you choose, the safe pattern is the same:

1. Read the release notes for every major version you are skipping. Look for removed features and changed defaults.
2. Rehearse the upgrade on a restored copy of production and time it.
3. Run the application's test suite against the upgraded copy.
4. Take a fresh backup immediately before the real upgrade.
5. Follow the post-upgrade steps in the docs and in the tool's output, such as refreshing planner statistics with `ANALYZE`. Some versions do not carry statistics across, and plans are poor until you do.
6. Keep a way back. With `pg_upgrade --link` the old cluster cannot be safely started once the new one has run, so the backup is your rollback.

## Monitoring signals

Monitoring is for two things: paging a human when users are affected now, and warning early about things that will hurt later. The Google SRE book's four golden signals, latency, traffic, errors and saturation, apply to databases too, plus a few that are specific to databases.

| Signal | Why it matters | Where to look (PostgreSQL) |
|---|---|---|
| Query latency and top queries | Slow queries are the most common user-facing symptom | `pg_stat_statements` |
| Connections in use | Hitting `max_connections` refuses new work | `pg_stat_activity` |
| Long-running and idle-in-transaction sessions | They hold locks and block vacuum | `pg_stat_activity` `xact_start`, `state` |
| Lock waits | Blocked sessions pile up | `pg_locks`, `wait_event` in `pg_stat_activity` |
| Replication lag and slot retention | Stale reads, data loss on failover, full disks | `pg_stat_replication`, `pg_replication_slots` |
| Disk space and WAL growth | A full disk stops the database | Operating system, WAL directory size |
| Archive failures | PITR silently stops working | `pg_stat_archiver` |
| Transaction ID age | Wraparound protection can force a shutdown | `age(datfrozenxid)` in `pg_database` |
| Dead tuples and autovacuum activity | Bloat slows everything (lesson 25) | `pg_stat_user_tables` |
| Backup and drill results | Untested backups fail when needed | Your backup tool and drill job |

Two queries you will use often:

```sql
-- Oldest open transactions: candidates for blocking and bloat
SELECT pid, now() - xact_start AS xact_age, state, left(query, 60) AS query
FROM pg_stat_activity
WHERE xact_start IS NOT NULL
ORDER BY xact_age DESC
LIMIT 5;

-- Queries using the most total time (needs the pg_stat_statements extension)
SELECT left(query, 60) AS query, calls, round(mean_exec_time::numeric, 1) AS mean_ms
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 10;
```

Page on symptoms users feel: error rate, latency above target, the primary unreachable. Send tickets for causes that give you hours or days: disk at 80%, replication slot retaining 50 GB, transaction ID age climbing, a failed restore drill. Paging on every cause trains people to ignore pages.

## Choosing a database

The course has covered relational databases in depth and several alternatives. Choosing between them is a decision you should be able to defend in writing.

```mermaid
flowchart TD
    A["Write access patterns with rates"] --> B["Size data and growth"]
    B --> C{"Fits one relational server with replicas?"}
    C -->|"yes"| D["Relational default"]
    C -->|"no"| E{"Main reads by one key or partition?"}
    E -->|"yes"| F["Shard relational, or key-value or wide-column"]
    E -->|"no"| G["Distributed SQL"]
    D --> H{"Special query type?"}
    H -->|"text, vectors, metrics"| I["Add a derived specialised store"]
```

Notice that the default is a relational database, and other stores are added for a measured reason. That is not loyalty to SQL. A relational database gives you transactions, constraints, ad hoc queries and mature operational tools, and many teams already know how to run one. You give those up only when the numbers or the query shapes demand it.

The questions to answer, in order:

1. **Access patterns.** What are the reads and writes, with rates and latency targets? Which ones are hot?
2. **Size and growth.** How much data now, and in two years? Does it fit on one machine with headroom?
3. **Consistency.** Which operations need transactions across rows? Which reads must be fresh?
4. **Availability and geography.** What RPO and RTO? One region or several? Must every region accept writes?
5. **Operations.** Who will run it at 3 a.m.? Is a managed service available? What do backups, upgrades and monitoring look like?
6. **Cost and lock-in.** What does it cost at today's and at 10× scale? How hard is it to leave?

Distributed SQL systems, in the line of Spanner, answer "too big for one server" without giving up SQL and transactions. They shard and replicate key ranges automatically and run distributed transactions. The cost is higher write latency, because commits need cross-replica agreement, and more complex operations or a managed-service bill.

Write the answer down as a short **decision record**: the context, the options considered, the decision, the reasons, and what would make you revisit it. Six months later, when someone asks "why didn't we use X?", the record answers, and if the conditions have changed it tells you so.

## Worked example

A subscription business runs a 500 GB PostgreSQL database that writes about 40 GB of WAL a day. Targets: RPO of 5 minutes, RTO of 1 hour. Assumptions are illustrative: restores copy at 200 MB/s and WAL replays at 100 MB/s.

**Step 1: archive WAL continuously,** with `archive_timeout = 60` so that even a quiet period archives at least once a minute. The RPO is now about a minute, well inside 5.

**Step 2: compare base backup schedules.** The restore time is the file copy plus the WAL replay since the base backup.

- Copy: 500 GB at 200 MB/s = 2,500 s, about 42 minutes, whichever schedule.
- Weekly base backup, worst case 7 days of WAL: 280 GB at 100 MB/s = 2,800 s, about 47 minutes. Total about **89 minutes**, which misses the 1-hour RTO.
- Daily base backup, worst case 1 day of WAL: 40 GB at 100 MB/s = 400 s, about 7 minutes. Total about **49 minutes**, inside the RTO with a little margin.

```anim
{
  "type": "bars",
  "title": "Worst-case restore time by base backup schedule",
  "unit": "minutes",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "Weekly: copy", "value": 42 }, { "label": "Weekly: replay", "value": 47 }], "caption": "Weekly base backups: 42 minutes to copy, up to 47 to replay." },
    { "bars": [{ "label": "Weekly: copy", "value": 42 }, { "label": "Weekly: replay", "value": 47 }, { "label": "Weekly: total", "value": 89 }], "highlight": ["Weekly: total"], "caption": "89 minutes in total misses the 60-minute RTO." },
    { "bars": [{ "label": "Weekly: total", "value": 89 }, { "label": "Daily: copy", "value": 42 }, { "label": "Daily: replay", "value": 7 }, { "label": "Daily: total", "value": 49 }], "highlight": ["Daily: total"], "caption": "Daily base backups cut replay to 7 minutes: 49 in total." }
  ]
}
```

Notice that the copy time does not change with the schedule. Only replay does. If the database doubles to 1 TB, the copy alone takes about 83 minutes, and the team will need faster restore storage, incremental backups, or a standby kept for fast recovery.

**Step 3: set retention.** Keep 14 daily base backups and all WAL since the oldest one. With compression assumed to halve the size (illustrative): 14 × 250 GB = 3.5 TB of base backups, plus 14 × 20 GB = 280 GB of WAL. Copy it to a second region under a separate account.

**Step 4: drill weekly.** Restore to a scratch server at a random recent target time, run the checks, and record restore duration and data age. Alert if either misses its target.

**Step 5: monitor.** Page on primary unavailability and error rate. Ticket on archive failures, disk above 80%, slot retention above 20 GB, and transaction ID age above a threshold well below the forced-shutdown limit.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Nightly logical dump only | Simple, portable, single-table restore | RPO up to 24 hours, slow restore | Small, non-critical databases |
| Physical backup + WAL archive | PITR, RPO in seconds to minutes, fast copy | Whole-cluster restore, same major version | Every production database |
| Frequent base backups | Shorter replay, lower RTO | More storage and backup load | RTO is tight |
| Delayed replica | Fast recovery from mistakes within the delay | An extra server; only covers the delay window | Mistakes are a bigger risk than hardware |
| `pg_upgrade --link` | Minutes of downtime | No easy rollback after start | Most upgrades, with a fresh backup |
| Logical replication upgrade | Seconds of downtime | Setup effort, manual schema and sequence handling | Large, always-busy databases |

Failure modes:

- **Silent backup failure.** The job stops and nobody notices. Alert on the age of the newest successful backup.
- **Gap in the WAL archive.** One missing segment stops replay at that point. Drill restores far enough to cross many segments.
- **Restore slower than RTO.** The database grew and nobody re-measured. Drills record duration every week.
- **Backups deleted with production.** Same account, same credentials. Keep a copy elsewhere with separate access.

## Common mistakes

- **Treating replicas as backups:** a bad delete replicates in milliseconds. Keep PITR backups as well.
- **Never testing restores:** you find out the backup is broken on the worst day. Automate weekly restore drills that measure RTO and RPO.
- **Restoring over the damaged database:** you lose the evidence and the good writes after the target time. Restore to a new server.
- **Paging on every metric:** people learn to ignore pages. Page on user-facing symptoms; ticket on slow-building causes.
- **Ignoring idle-in-transaction sessions:** they hold locks and stop vacuum from cleaning up. Alert on transaction age and set `idle_in_transaction_session_timeout`.
- **Choosing a database by reputation:** a new store adds operational load the team may not be able to carry. Write a decision record from access patterns and numbers.

## In an interview

Operations questions often come at the end of a design: "How do you back this up?", "What would you monitor?" or "Why this database?"

A strong answer states RPO and RTO targets, then shows physical backups with continuous WAL archiving, a base backup schedule computed from restore speed, off-site copies, and automated restore drills. For monitoring it separates paging symptoms from ticketed causes and names database-specific signals: replication lag, long transactions, disk and WAL growth, transaction ID age. For choice it starts from access patterns and scale, defaults to relational, and justifies every addition.

Likely follow-ups:

- **"Someone deleted a table an hour ago. What do you do?"** Stop the writes that make it worse, restore to a new server with PITR just before the delete, verify, then copy the lost rows back or switch over, depending on how much has changed since.
- **"How do you know your backups work?"** Weekly automated restores that check data and record restore time and data age, with alerts on failure.
- **"When would you not choose a relational database?"** When access patterns are simple key lookups at a scale beyond one server, when writes must be accepted in several regions during partitions, or when the core query is search, vectors or metrics.

## Practice

1. A 2 TB database copies at 400 MB/s during restore, replays WAL at 150 MB/s, and generates 90 GB of WAL a day. With weekly base backups, what is the worst-case restore time? Would daily base backups meet a 2-hour RTO?

> [!TIP]
> **Answer:** Copy: 2,000 GB / 0.4 GB/s = 5,000 s, about 83 minutes. Weekly worst case replays 630 GB / 0.15 GB/s = 4,200 s, 70 minutes, so about 153 minutes in total. Daily replays at most 90 GB: 600 s, 10 minutes, about 93 minutes in total, which meets a 2-hour RTO.

2. Your nightly `pg_dump` succeeds every night. List three ways the restore could still fail when you need it.

> [!TIP]
> **Answer:** Examples: the dump omits roles and other cluster-wide objects, so restored objects lack their owners and grants; the restore takes far longer than the RTO; the dump file is stored on the same server and is lost with it; it was never restored, so a corrupted or truncated file goes unnoticed; or 24 hours of data loss breaks the RPO.

3. A team wants to add a separate document database for user profiles, which are 4 GB in total and read by user ID. They already run PostgreSQL. What would you write in the decision record?

> [!TIP]
> **Answer:** The access pattern is a key lookup on 4 GB, which PostgreSQL serves easily, with `jsonb` for flexible fields. A second database adds backups, monitoring, upgrades and on-call load for no measured gain. Decide to keep profiles in PostgreSQL, and revisit if profile traffic or size grows beyond what one server and its replicas handle.

## Recap

- A base backup plus archived WAL gives point-in-time recovery to any moment since the backup.
- Logical dumps are portable and allow single-table restores; physical backups restore fast and support PITR.
- RPO comes from how often WAL is archived; RTO from copy time plus replay time.
- Restore to a new server, and keep the damaged one for the writes after the target.
- Test restores automatically and measure real RTO and RPO every week.
- Major upgrades use dump and restore, `pg_upgrade`, or logical replication; rehearse on a copy.
- Page on user-facing symptoms; ticket on slow-building causes such as disk, lag and transaction ID age.
- Default to a relational database and add others for measured reasons, written in a decision record.

## Further reading

- [PostgreSQL: Continuous Archiving and Point-in-Time Recovery](https://www.postgresql.org/docs/current/continuous-archiving.html): base backups, `archive_command`, recovery targets and timelines.
- [PostgreSQL: SQL Dump](https://www.postgresql.org/docs/current/backup-dump.html): `pg_dump`, `pg_dumpall` and restoring them.
- [PostgreSQL: Upgrading a PostgreSQL Cluster](https://www.postgresql.org/docs/current/upgrading.html): dump and restore, `pg_upgrade` and logical replication upgrade paths.
- [PostgreSQL: The Cumulative Statistics System](https://www.postgresql.org/docs/current/monitoring-stats.html): the views behind most database monitoring.
- [Google SRE book: Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): the four golden signals, and paging on symptoms rather than causes.
- [Spanner (OSDI 2012)](https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett): a distributed SQL design that keeps transactions at global scale.
