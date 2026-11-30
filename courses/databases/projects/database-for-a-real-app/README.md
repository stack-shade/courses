---
title: "Design and operate the database for a real app"
slug: "database-for-a-real-app"
level: "capstone"
afterLesson: "30-operations-and-choosing-a-database"
summary: "Design, tune, replicate, back up, monitor and document the database for a production-style app, and prove each claim with a drill: a timed point-in-time restore, a failover and alerts that fire."
estimatedHours: 20
status: "review"
---

## Brief

The capstone asks one question: could you be the person responsible for this app's database on the day it launches? That means more than a good schema. It means you know which queries matter and have indexed them, you can survive losing the main server, you can undo a destructive mistake made at 14:03 yesterday, you will hear about trouble before users do, and you have written all of it down so someone else can take over.

Choose one app, or propose your own of similar size:

- **Event ticketing.** Venues, events, seat maps, holds that expire after 10 minutes, orders, payments and refunds. Seats must never be sold twice.
- **A multi-tenant project tracker.** Organisations, members with roles, projects, tasks with comments and attachments metadata, an activity feed, and per-organisation data isolation.
- **Food delivery orders.** Restaurants, menus with changing prices, carts, orders moving through states, couriers and delivery tracking points.

You do not need to build the app's user interface. You need the database, a migration history, a workload generator that behaves like the app, and the operations around them.

Read first: [Schema migrations](../../lessons/10-schema-migrations/index.md), [Index design](../../lessons/12-index-design/index.md), [Isolation levels and anomalies](../../lessons/17-isolation-levels-and-anomalies/index.md), [Write-ahead logging and recovery](../../lessons/20-write-ahead-logging-and-recovery/index.md), [Replication and high availability](../../lessons/26-replication-and-high-availability/index.md) and [Operations and choosing a database](../../lessons/30-operations-and-choosing-a-database/index.md). The [inventory case study](../../case-studies/04-inventory-without-overselling/index.md) helps with the ticketing option and the [multi-tenant case study](../../case-studies/02-multi-tenant-saas-database/index.md) with the project tracker.

### Setup options

This project needs **PostgreSQL** (version 14 or newer), because it covers streaming replication, WAL archiving and point-in-time recovery. You will run at least two PostgreSQL servers, so Docker is the easiest route.

| Option | How | Notes |
|---|---|---|
| Docker Compose (recommended) | A `compose.yaml` with a `primary` service and a `replica` service from the `postgres:16` image, a shared network, and named volumes for each data directory and for the WAL archive | One command starts everything; you can kill a container to simulate a server failure. |
| Two local clusters from a package | Install PostgreSQL (Debian or Ubuntu: `sudo apt install postgresql`; macOS: `brew install postgresql@16`), then create a second cluster with `initdb` in another directory on another port | Closer to a real server; more manual steps. |
| Single server with a documented HA plan | One PostgreSQL server only | Allowed if your machine cannot run two servers. You then write a full HA plan (see Requirements) and still do the backup and restore drill. Maximum mark for the replication criterion is "Adequate". |

Backup tools such as pgBackRest, Barman or WAL-G are allowed. So is doing it by hand with `pg_basebackup` and an `archive_command`, which teaches more. Either way, link the official docs for each command you rely on.

## Requirements

Your submission must include all six of the following. Each one has a drill or measurement that proves it works.

**1. Schema with migrations.**

- The full schema is created from an empty database by versioned migrations and one command, as in the [schema project](../schema-and-migrations/README.md).
- Business rules are enforced in the schema with constraints. The rule most likely to be broken under concurrency (no double-sold seat, no task in a deleted project, no order total that disagrees with its lines) has a test that runs 50 concurrent sessions against it and shows zero violations.
- At least one migration in the history is a zero-downtime change made with expand-and-contract while the workload runs.

**2. Indexes justified with plans.**

- A workload generator replays the app's main reads and writes with a stated mix and skewed data. The largest table holds at least 5,000,000 rows.
- Every index beyond primary keys has an entry in an index register: the query it serves, `EXPLAIN (ANALYZE, BUFFERS)` output before and after, median latency before and after, its size, and the write slowdown it causes.
- No index exists without a query that uses it. Show `pg_stat_user_indexes.idx_scan` after a workload run.

**3. Replication, or a documented HA plan.**

- With replication: a streaming replica built from a base backup, with `pg_stat_replication` showing it connected. Measure replication lag (in bytes and in seconds) at idle and under the full workload.
- A failover drill: under load, stop the primary, promote the replica (for example with `pg_promote()` or `pg_ctl promote`), point the workload at the new primary, and measure the seconds during which writes failed. Then rebuild the old primary as a replica of the new one.
- State whether replication is synchronous or asynchronous, and what that means for data loss on failover.
- With a documented HA plan instead: the target topology, how failover is detected and triggered, how clients find the new primary, how you prevent two primaries (fencing), the expected data loss and downtime, and the drill you would run.

**4. Backups with a tested point-in-time recovery.**

- Set targets first: a recovery point objective (RPO, how much data you may lose) and a recovery time objective (RTO, how long a restore may take). For example, RPO 5 minutes and RTO 30 minutes; choose your own and justify them.
- Continuous WAL archiving to a separate volume or directory, plus base backups on a schedule.
- **The PITR drill.** While the workload runs: insert a marker row and note the time, wait at least two minutes, then do something destructive (drop a table, or run an `UPDATE` without a `WHERE`). Restore a new server from the base backup and archived WAL to a target time just before the mistake. Prove the marker row exists and the damage does not. Record the restore time from start to "accepting queries" and compare it with your RTO; record the data lost and compare it with your RPO.
- A logical backup (`pg_dump`) of at least one table, restored into a scratch database, as a second recovery path.
- A written restore runbook that someone else could follow, step by step.

**5. Monitoring.**

- A dashboard (for example Prometheus with a PostgreSQL exporter and Grafana, or a script that queries the statistics views on a timer and writes a table you can chart) with at least these signals: transactions per second, active and idle-in-transaction connections against the limit, the longest-running transaction, cache hit ratio, replication lag, WAL archive failures (`pg_stat_archiver`), dead tuples per large table, deadlocks, and disk use.
- At least five alerts, each with a threshold, a reason for that threshold and a one-paragraph runbook entry.
- **Alert drill.** Trigger at least three of your alerts on purpose (break the archive command, leave a transaction open, stop the replica) and record how long each alert took to fire.

**6. A design document.**

- A design document of 6 to 10 pages plus appendices that covers: context and goals, requirements and targets (SLOs for the two most important operations, RPO and RTO), data model, the index register summary, concurrency choices (isolation levels and locking for the risky operations), replication or HA, backup and recovery, monitoring and alerting, capacity for the next 12 months, security (roles with least privilege, no application access as a superuser, secrets handling), alternatives considered, and open risks.
- At least four architecture decision records, for example: primary key strategy, isolation level for the risky transaction, sync or async replication, and backup tooling.

## Milestones

1. **Requirements and targets (2 h).** Write the goals, the SLOs, the RPO and RTO, and the access patterns with expected rates. This becomes section 1 of the design document.
2. **Schema, migrations and the concurrency test (4 h).** Build the schema, the migration runner, the seed and workload generator, and the 50-session concurrency test.
3. **Indexes and tuning (3 h).** Run the workload, rank queries with `pg_stat_statements`, add or remove indexes, and fill the index register.
4. **Replication and failover (3 h).** Build the replica, measure lag, run the failover drill, rebuild the old primary. Or write the HA plan if you use a single server.
5. **Backups and the PITR drill (3 h).** Set up archiving and base backups, run the drill twice (the second time following only your runbook), and do the logical restore.
6. **Monitoring and the alert drill (2.5 h).** Build the dashboard, define the alerts, trigger three of them.
7. **Design document and review (2.5 h).** Finish the document and ADRs. Ask a peer to review it for 30 minutes, record their questions, and revise.

## Deliverables

- A repository with the compose file or setup scripts, migrations, workload generator, concurrency test, monitoring config, backup scripts and the restore runbook.
- `DESIGN.md`: the design document described above, with diagrams.
- `adr/`: at least four ADRs.
- `DRILLS.md`: for each drill (concurrency, failover, PITR, logical restore, alerts), the date, the steps taken, the timings, the result, and anything that surprised you.
- `indexes.md`: the index register, with plans in an `evidence/` folder.
- Screenshots or exported data from the dashboard during the workload and during the failover drill.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Schema and migrations | 15% | Empty to current in one command; constraints enforce the rules; 50-session concurrency test shows 0 violations; one zero-downtime migration done under load | Clean schema and migrations; concurrency untested | Hand-run SQL or rules only in app code |
| Indexes and performance | 15% | Every index in the register with before and after plans, median latency, size and write cost; unused indexes removed; SLOs met under the workload | Main indexes justified; some evidence missing | Indexes with no evidence |
| Replication or HA | 15% | Replica running; lag measured idle and under load; failover drill with measured write downtime in seconds; old primary rebuilt; data-loss trade-off of sync versus async stated | HA plan only, complete with fencing and client redirection; or replica without a drill | No plan, or a plan that allows two primaries |
| Backups and PITR | 20% | PITR drill done twice, second time from the runbook alone; marker row present and damage absent; measured restore time within RTO and data loss within RPO; logical restore also tested | Backups exist and one restore worked, not timed | Backups never restored |
| Monitoring and alerts | 15% | All listed signals on a dashboard; five alerts with thresholds and runbooks; three alerts triggered with time-to-fire recorded | Dashboard present, alerts untested | No monitoring |
| Design document and ADRs | 20% | Every section present; claims backed by drill results; alternatives and open risks honest; review questions recorded and answered | Complete but thin on evidence | Missing sections or no document |

## Stretch goals

- Add a connection pooler and show the failover drill's write downtime with and without it.
- Run a major-version upgrade in a rehearsal environment (with `pg_upgrade` or logical replication) and record the downtime.
- Encrypt backups and the WAL archive, and restore from them in the drill.
- Add a delayed replica (`recovery_min_apply_delay`) and show it as a faster path to recover from a destructive mistake than a full PITR.
- Move one reporting query to the replica and show how your app handles replication lag for read-your-own-writes.

## Hints

- A backup you have not restored is a hope, not a backup. Schedule the PITR drill early, because the first attempt usually fails on a detail: a missing WAL file, a wrong path in `restore_command`, or a permission problem.
- On PostgreSQL 12 and newer, recovery is configured in `postgresql.conf` (or `postgresql.auto.conf`) plus a `recovery.signal` file in the data directory, not in a `recovery.conf` file. Check the "Continuous Archiving and Point-in-Time Recovery" chapter of the docs for your exact version.
- `pg_basebackup -R` writes the settings a replica needs to connect to its primary. It saves a step when you build the replica.
- Use a clock you trust for the PITR target. Note the server time with `SELECT now();` just before the mistake, not your laptop's clock.
- Watch the archive. If `archive_command` keeps failing, WAL files pile up on the primary until the disk fills. That is why archive failures belong on your alert list.
- An idle-in-transaction session holds back cleanup of old row versions and can hold locks. Set `idle_in_transaction_session_timeout` for the application role and alert on long transactions.
- Keep the design document honest about what you did not test. "Failover was drilled once on one laptop" is a useful sentence; a reader can judge it.
