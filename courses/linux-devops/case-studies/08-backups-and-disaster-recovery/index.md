---
title: "Design backups and disaster recovery"
slug: "08-backups-and-disaster-recovery"
number: 8
level: "advanced"
summary: "Meet recovery point and recovery time targets with the 3-2-1 rule, immutable off-site copies, point-in-time database restores, automated restore drills and a warm standby for region failure."
afterLesson: "29-incident-response-and-troubleshooting"
estimatedMinutes: 45
status: "review"
sources:
  - title: "PostgreSQL documentation: Continuous archiving and point-in-time recovery"
    url: "https://www.postgresql.org/docs/current/continuous-archiving.html"
  - title: "pgBackRest user guide"
    url: "https://pgbackrest.org/user-guide.html"
  - title: "AWS whitepaper: Disaster recovery of workloads on AWS"
    url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-workloads-on-aws.html"
  - title: "Amazon S3 documentation: Object Lock"
    url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html"
  - title: "NIST SP 800-34 Rev. 1: Contingency Planning Guide for Federal Information Systems"
    url: "https://csrc.nist.gov/pubs/sp/800/34/r1/upd1/final"
  - title: "Google SRE Book: Data Integrity"
    url: "https://sre.google/sre-book/data-integrity/"
---

## The problem

An online marketplace runs in one cloud region. Its core is a PostgreSQL database of 500 GB holding orders, payments and accounts. Sellers upload product photos and invoices to an object storage bucket that holds 20 TB. The application runs on Kubernetes, deployed from Git. There is a nightly database dump to a bucket in the same account. Nobody has restored it in a year.

Three scenarios worry the leadership team, and each one breaks the current setup in a different way:

1. **A bad migration** runs at 09:14 and sets every order's status to `cancelled`. The streaming replica copies the damage within a second. The nightly dump is 9 hours old.
2. **Ransomware or a stolen admin credential** deletes the production bucket and the backup bucket, because both live in the same account under the same keys.
3. **The region has a major outage** lasting many hours. Every copy of everything is in that region.

A replica protects against a dead server. It does not protect against a bad write, because it faithfully copies the bad write. A backup in the same account does not protect against someone who holds that account's keys. A backup in the same region does not help when the region is gone.

The goal is a design that sets explicit recovery targets per data set, meets them with arithmetic you can check, proves them with regular restore drills, and survives the loss of a region.

This builds on [Incident response and troubleshooting](../../lessons/29-incident-response-and-troubleshooting/index.md), because a disaster recovery plan is an incident runbook written in advance. It also uses ideas from [Filesystems, disks and storage](../../lessons/08-filesystems-disks-and-storage/index.md).

## Requirements

### Two numbers per data set

Every recovery requirement comes down to two numbers:

- **Recovery point objective (RPO):** how much data, measured in time, you can afford to lose. An RPO of 5 minutes means that after recovery, at most the last 5 minutes of writes are gone.
- **Recovery time objective (RTO):** how long the service can be down, from the start of the incident until it serves users again.

They are set per data set, by the business, because they cost money. Tighter targets mean more copies, more standby capacity and more engineering time.

| Data set | Size | Threat | RPO | RTO |
|---|---|---|---|---|
| Orders database | 500 GB | Server or zone failure | 0 | 5 min |
| Orders database | 500 GB | Bad write or deletion | 5 min | 1 h |
| Orders database | 500 GB | Region loss | 1 min | 30 min |
| Uploads bucket | 20 TB | Deletion, ransomware | 15 min | 4 h for all; minutes per object |
| Cluster config | Small | Cluster loss | 0 (in Git) | 1 h |
| Secrets | Small | Store or region loss | 1 day | 30 min |
| Cache | 30 GB | Any | Not backed up | Rebuilt on demand |

### Functional requirements

- Restore the database to any second in the last 14 days (point-in-time recovery).
- Restore any deleted or overwritten upload from the last 35 days.
- Keep at least one copy of every backup that nobody, including an administrator, can delete before its retention period ends.
- Fail over the whole service to a second region with a documented, rehearsed runbook.
- Alert when any backup is late, failed or unverified.

### Non-functional requirements

- **3-2-1:** at least 3 copies of data, on 2 different storage systems, with 1 copy off-site. Here "off-site" means another region and another account.
- **Tested:** every backup type is restored automatically at least monthly, and the time is measured.
- **Encrypted:** backups are encrypted at rest. The keys are stored where a region loss or account compromise cannot take them too.
- **Cost-aware:** the standby region costs a fraction of production while idle.

### Clarifying questions worth asking

- Which data is critical, and which can be rebuilt? (The cache and search index can be rebuilt; orders cannot.)
- Is a few seconds of data loss on region failure acceptable, or does the business need zero? Zero across regions means synchronous cross-region writes, with a large latency cost on every write.
- Who declares a disaster? Failover should be a human decision with clear authority, not an automatic reflex.
- Are there legal retention rules, for example on invoices?

## Estimates

All figures are illustrative. Measure your own throughput. Prices are hypothetical.

### Database backup volume

- **Database size:** 500 GB, growing about 10 GB per month.
- **Write-ahead log (WAL) volume:** PostgreSQL writes every change to its WAL first. Assume 50 GB of WAL per day, about 0.6 MB/s on average.
- **Backup schedule:** a full backup weekly, a differential backup (everything changed since the last full) daily, and continuous WAL archiving.
- **Compression:** assume 3× for this data with zstd, so a full backup is about 170 GB in the repository. Differentials average about 20 GB. WAL compresses to about 17 GB per day.

Per repository, with 4 weeks of full backups kept:

- Fulls: 4 × 170 GB = 680 GB
- Differentials: about 24 × 20 GB = 480 GB
- WAL for 28 days: 28 × 17 GB ≈ 480 GB
- **Total ≈ 1.6 TB per repository.** Two repositories (one per region) hold about 3.2 TB.

### Restore time, the RTO arithmetic

Restoring from backup has five phases. Each has a rate you can measure.

| Phase | Assumption | Time |
|---|---|---|
| Provision a database host from code | Machine image and IaC ready | 10 min |
| Restore the latest full and differential | 500 GB at 250 MB/s restore throughput | 500,000 MB / 250 MB/s = 2,000 s ≈ 33 min |
| Replay WAL to the target time | Up to 24 h of WAL, 50 GB at 100 MB/s | 500 s ≈ 8 min |
| Verify: checks and smoke queries | Scripted | 10 min |
| Point the application at it | Config change and rollout | 5 min |
| **Total** | | **≈ 66 min** |

The target for a bad write is 1 hour. This plan misses it by 6 minutes. The arithmetic tells you where to spend money: faster restore throughput (more parallel processes, faster disks), or less WAL to replay (more frequent differentials). It also shows that **a restore from backup can never meet the 30-minute region-loss RTO** at this size. Region loss needs a database that is already running in the second region.

### RPO arithmetic

- **Bad write:** point-in-time recovery restores to 09:13:59, one second before the migration. The RPO for this threat is limited only by how quickly someone notices and how precisely they can name the moment. Writes after 09:14 that were good must be recovered separately (see the deep dive).
- **Region loss with WAL archiving only:** PostgreSQL archives a WAL segment when it fills (16 MB by default) or when `archive_timeout` forces a switch. At 0.6 MB/s a segment fills in about 27 s on average, and `archive_timeout = 60` caps the wait at 60 s even when traffic is quiet. Add a few seconds for the upload to the other region. Worst case is about **1 minute** of lost writes.
- **Region loss with a streaming replica in the other region:** data loss equals replication lag at the moment of failure, normally well under a second at this write rate, but it can grow during write bursts. Measure it and alert on it.

### Cost (hypothetical)

- Backup repositories: 3.2 TB at 0.02 per GB-month ≈ 64 per month.
- Uploads replica in the second region: 20 TB at 0.02 ≈ 400 per month, plus replication transfer of about 100 GB per day at 0.02 per GB ≈ 60 per month.
- Third copy of uploads in an archive storage class: 20 TB at 0.004 ≈ 80 per month.
- Warm standby: a database replica of the same size as the primary plus a small cluster with 3 nodes, about 30% of the production compute bill.

The standby compute dwarfs the storage. That is the usual shape of disaster recovery cost: copies of data are cheap, idle capacity is not.

## API

Disaster recovery has no request-response API. Its interfaces are commands, schedules, metrics and runbooks, and each one is a contract.

### Backup and restore commands

The database uses pgBackRest as an example of a PostgreSQL backup tool; WAL-G and Barman fill the same role. The commands the runbooks rely on:

| Purpose | Command |
|---|---|
| Create repositories for a new cluster | `pgbackrest --stanza=main stanza-create` |
| Check archiving end to end | `pgbackrest --stanza=main check` |
| Weekly full backup to repository 1 | `pgbackrest --stanza=main --type=full --repo=1 backup` |
| Daily differential to repository 2 | `pgbackrest --stanza=main --type=diff --repo=2 backup` |
| List backups and WAL range | `pgbackrest --stanza=main info` |
| Check repository integrity | `pgbackrest --stanza=main verify` |
| Point-in-time restore | `pgbackrest --stanza=main --delta --type=time "--target=2026-11-30 09:13:59+00" --target-action=promote restore` |

### Schedules

Backups run from systemd timers on the database host, which [Packages and services](../../lessons/07-packages-and-services/index.md) introduced. One unit runs a backup to each repository in turn:

```ini
# /etc/systemd/system/pgbackrest-diff.service
[Unit]
Description=pgBackRest differential backup to both repositories
After=postgresql.service

[Service]
Type=oneshot
User=postgres
ExecStart=/usr/bin/pgbackrest --stanza=main --type=diff --repo=1 backup
ExecStart=/usr/bin/pgbackrest --stanza=main --type=diff --repo=2 backup
ExecStartPost=/usr/local/bin/backup-metrics --type=diff
```

```ini
# /etc/systemd/system/pgbackrest-diff.timer
[Unit]
Description=Daily differential backup, Monday to Saturday

[Timer]
OnCalendar=Mon..Sat *-*-* 03:00:00 UTC
Persistent=true
RandomizedDelaySec=10m

[Install]
WantedBy=timers.target
```

A matching full-backup timer runs on Sundays. `Persistent=true` runs a missed backup at the next boot. The `backup-metrics` script is a small local helper that writes the finish time to a file read by the node exporter's textfile collector. `ExecStartPost` runs only if every `ExecStart` line succeeded, so a failed backup never updates the timestamp.

### The metrics contract

Each job publishes a gauge with the Unix time of its last success, for example `backup_last_success_timestamp_seconds{db="orders", type="diff", repo="2"}`. Restore drills publish `restore_drill_last_success_timestamp_seconds` and `restore_drill_duration_seconds`. These names are this design's own convention, not a standard. Alerts compare them with the current time:

```yaml
groups:
  - name: backups
    rules:
      - alert: DatabaseBackupLate
        expr: time() - backup_last_success_timestamp_seconds{db="orders"} > 26 * 3600
        for: 15m
        labels:
          severity: page
        annotations:
          summary: "No successful {{ $labels.type }} backup to repo {{ $labels.repo }} in 26 hours"
      - alert: RestoreDrillOverdue
        expr: time() - restore_drill_last_success_timestamp_seconds{db="orders"} > 35 * 86400
        labels:
          severity: ticket
        annotations:
          summary: "The orders restore drill has not passed in 35 days"
      - alert: RestoreDrillTooSlow
        expr: restore_drill_duration_seconds{db="orders"} > 3600
        labels:
          severity: ticket
        annotations:
          summary: "The last restore drill took longer than the 1-hour RTO"
```

The last alert is the important one. It turns the RTO from a promise into a measured number that raises a ticket when it drifts.

## Data model

| Artifact | What it is | Where it lives | Retention |
|---|---|---|---|
| Full and differential backups | Database files, compressed, encrypted, with a manifest of checksums | Repository 1 (region A, backup account) and repository 2 (region B, backup account) | 4 weekly fulls and their differentials |
| WAL archive | Every 16 MB WAL segment, in order | Both repositories | 28 days, so any second in the last 14 days is safely covered |
| Backup catalog | Backup labels, types, start and stop times, WAL ranges | Inside each repository | With the backups |
| Upload versions | Every version of every object, including deletions as markers | Live bucket (A), replica bucket (B, backup account), archive copy | Non-current versions 35 days; locked 35 days in B |
| Encryption keys | Repository cipher passphrase, storage keys | Secrets store in region B and an offline escrow copy | As long as any backup they protect |
| Runbooks | Step-by-step recovery procedures | Git, plus a printed or offline copy | Versioned |
| Drill records | Date, scenario, measured RPO and RTO, issues found | Ticket system and the metrics above | 2 years |

Two rows deserve emphasis. **Keys:** an encrypted backup without its key is random bytes. If the only copy of the key is in the region or account you lost, you have no backup. **Runbooks:** if the runbook is only in a wiki hosted in the failed region, nobody can read it during the disaster.

How the 3-2-1 rule maps onto this system:

```mermaid
flowchart LR
  P["Copy 1: live primary, region A"] --> R1[("Copy 2: repo 1, region A, backup account")]
  P --> R2[("Copy 3: repo 2, region B, backup account, locked")]
  U["Uploads bucket, region A"] --> UR[("Replica bucket, region B, locked")]
  U --> UA[("Archive class copy")]
  K["Keys"] --> KE["Escrow outside both regions"]
```

Notice what does not count as a copy. The synchronous standby in another zone of region A protects availability, but it shares every bad write with the primary. It is the fourth thing you have, not one of the three. Notice also that both backup repositories sit in a separate **backup account**. The production account can write new backups there, but has no permission to delete them.

The lifecycle of one backup:

```mermaid
stateDiagram-v2
  [*] --> Running: timer fires
  Running --> Failed: error
  Failed --> [*]: alert, retry
  Running --> Stored: checksums written
  Stored --> Verified: restore drill passes
  Verified --> Expired: retention ends
  Stored --> Expired: retention ends unverified
  Expired --> [*]: lock released, deleted
```

A backup that reaches `Expired` without ever passing through `Verified` is a warning sign. The drill schedule should make sure at least the most recent full backup in each repository is verified every month.

## High-level design

```mermaid
flowchart TD
  subgraph A["Region A: active"]
    APP["App cluster"] --> PG["Postgres primary"]
    PG --> SB["Sync standby, zone 2"]
    APP --> UB[("Uploads bucket")]
  end
  subgraph B["Region B: warm standby"]
    RB["Async replica"] --> APPB["Small app cluster"]
    UB2[("Replica bucket, locked")]
    REPO2[("Backup repo 2, locked")]
  end
  PG --> RB
  PG --> REPO2
  UB --> UB2
  DNS["DNS with health checks"] --> APP
  DNS -.-> APPB
```

Three layers handle three classes of failure:

- **Zone or server failure:** the synchronous standby in another zone of region A takes over. RPO 0, RTO a few minutes, usually handled by the database's high-availability manager or the managed service.
- **Bad write, deletion or ransomware:** point-in-time restore from a backup repository, or restore of earlier object versions. The locked copies in region B survive even a compromised production account.
- **Region failure:** the asynchronous replica in region B is promoted. A small application cluster in region B, kept in sync by the same GitOps setup, scales up. DNS moves traffic.

The database configuration that makes archiving and streaming work:

```ini
# postgresql.conf (excerpt)
wal_level = replica
archive_mode = on
archive_command = 'pgbackrest --stanza=main archive-push %p'
archive_timeout = 60
max_wal_senders = 10
```

And the pgBackRest configuration with two repositories, one per region:

```ini
# /etc/pgbackrest/pgbackrest.conf
[global]
repo1-type=s3
repo1-path=/pgbackrest
repo1-s3-bucket=example-pg-backups-region-a
repo1-s3-endpoint=s3.eu-west-1.amazonaws.com
repo1-s3-region=eu-west-1
repo1-s3-key-type=auto
repo1-retention-full=4
repo1-cipher-type=aes-256-cbc

repo2-type=s3
repo2-path=/pgbackrest
repo2-s3-bucket=example-pg-backups-region-b
repo2-s3-endpoint=s3.eu-central-1.amazonaws.com
repo2-s3-region=eu-central-1
repo2-s3-key-type=auto
repo2-retention-full=4
repo2-cipher-type=aes-256-cbc

archive-async=y
spool-path=/var/spool/pgbackrest
compress-type=zst
process-max=4
start-fast=y

[main]
pg1-path=/var/lib/postgresql/17/main
```

`repo1-s3-key-type=auto` takes credentials from the host's cloud role instead of a stored key. The cipher passphrases are not in the file. They come from environment variables (`PGBACKREST_REPO1_CIPHER_PASS` and `PGBACKREST_REPO2_CIPHER_PASS`) loaded from the secrets store when the service starts. With two repositories configured, `archive-push` sends every WAL segment to both.

## Deep dives

### Point-in-time recovery from a bad write

Back to the migration at 09:14 that cancelled every order. The replica and the standby already hold the damage. Here is the recovery, rehearsed in drills so that nobody improvises it under stress.

```mermaid
sequenceDiagram
  participant IC as Incident lead
  participant APP as App
  participant OLD as Damaged primary
  participant NEW as Restore host
  participant REPO as Backup repo
  IC->>APP: Maintenance mode, stop writes
  IC->>OLD: Keep running, read-only, for later diff
  IC->>NEW: Provision from IaC
  NEW->>REPO: Restore base backup and WAL
  REPO-->>NEW: Replay to 09:13:59
  NEW->>NEW: Promote, run checks
  IC->>APP: Point at restored database
  IC->>OLD: Extract good writes after 09:14
```

The key decisions:

1. **Stop writes first.** Every minute the application keeps writing to the damaged database adds data that must later be reconciled.
2. **Do not destroy the damaged database.** It holds the good writes made between 09:14 and the moment writes stopped, such as new orders that were not affected by the migration. After recovery, a script compares the two and replays those writes into the restored database. This step is why the RPO for this threat is "5 minutes" and not "zero": some reconciliation is manual.
3. **Restore to a new host,** not in place. If the restore fails or targets the wrong time, you can try again without losing anything.

```anim
{
  "type": "terminal",
  "title": "Restore to one second before the bad migration",
  "frames": [
    { "lines": ["$ sudo -u postgres pgbackrest --stanza=main info", "stanza: main", "    status: ok", "    db (current)", "        full backup: 20261129-030002F", "        diff backup: 20261129-030002F_20261130-030004D"], "caption": "Simplified output: the latest full and this morning's differential exist." },
    { "lines": ["$ sudo -u postgres pgbackrest --stanza=main --delta --type=time \\", "    \"--target=2026-11-30 09:13:59+00\" --target-action=promote restore", "INFO: restore command begin", "INFO: repo1: restore backup set 20261129-030002F_20261130-030004D"], "caption": "Simplified log: pgBackRest picks the newest backup that ends before the target time." },
    { "lines": ["$ sudo systemctl start postgresql", "$ sudo -u postgres psql -c \"SELECT count(*) FROM orders WHERE status = 'cancelled'\"", " count", "-------", "  1204", "(1 row)"], "caption": "PostgreSQL replays WAL to 09:13:59 and promotes. Cancelled orders are back to normal levels." },
    { "lines": ["$ sudo -u postgres psql -c \"SELECT max(created_at) FROM orders\"", "          max", "------------------------", " 2026-11-30 09:13:58+00", "(1 row)"], "caption": "The newest order is from 09:13:58, confirming the target time." }
  ]
}
```

Notice the last check. Verifying the target time is as important as verifying the data. A restore that silently stopped at 03:00 because WAL was missing would also "succeed", and would lose six hours of orders.

### Immutable, off-site copies and the 3-2-1 rule

The ransomware scenario defeats any backup that the attacker can delete. The defence has three parts.

**Separate account.** Backups live in a backup account. The production database host's role can write objects to the backup buckets but has no delete permission and no permission to change bucket settings. Very few people can log in to the backup account, and every login alerts.

**Object lock.** Object storage services offer write-once-read-many (WORM) retention. In "compliance" mode on Amazon S3, a locked object version cannot be deleted or overwritten by any user, including the account's root user, until its retention date passes. The bucket must be created with object lock and versioning enabled:

```hcl
resource "aws_s3_bucket" "pg_backups_b" {
  provider            = aws.region_b
  bucket              = "example-pg-backups-region-b"
  object_lock_enabled = true
}

resource "aws_s3_bucket_versioning" "pg_backups_b" {
  provider = aws.region_b
  bucket   = aws_s3_bucket.pg_backups_b.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_object_lock_configuration" "pg_backups_b" {
  provider = aws.region_b
  bucket   = aws_s3_bucket.pg_backups_b.id
  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = 35
    }
  }
}
```

The 35-day lock is longer than the 28-day WAL retention so that the oldest backup in the retention window is always protected. When the backup tool expires old backups, the delete only adds a delete marker on a versioned bucket; the locked versions remain until their retention passes, and a lifecycle rule then removes non-current versions. Test this interaction with your backup tool before relying on it, because each tool handles expiry differently. Compliance mode is unforgiving: a mistaken 10-year retention on a large bucket cannot be shortened. Start with governance mode, which privileged users can override, in a test bucket.

**The 3-2-1 count.** For the database: the live primary, repository 1 and repository 2 are three copies. The two repositories are separate from the production database's storage, sit in a backup account that production cannot delete from, and live in different regions. Repository 2 is off-site and locked. A strict reading of "two media" asks for two different technologies, and both repositories here are object storage from one provider. If your risk model includes the provider itself, add a copy at a second provider. Some teams extend the rule to "3-2-1-1-0": one copy offline or immutable, and zero errors in the last verification. That extension is a useful checklist, and this design meets it through the lock and the drills.

For uploads, versioning on the live bucket covers accidental overwrites and deletions within region A. Replication to the locked bucket in region B covers account compromise and region loss. The archive-class copy is the third copy. Check whether your provider's replication copies deletions. On Amazon S3, replicating delete markers is a per-rule setting. Keep it off for the locked bucket, so a mass deletion in region A does not hide the copies in region B.

### Restore drills: a backup you have not restored is a hope

The old system had a nightly dump that nobody had restored. A restore drill is an automated job that proves a backup works and measures how long it takes.

The monthly database drill:

1. Provision a scratch host in region B from the same IaC as production.
2. Restore the latest backup from repository 2, to a target time 1 hour ago, using the runbook commands exactly.
3. Start PostgreSQL and wait for promotion.
4. Run checks: `pg_amcheck` for index and table corruption, row counts for key tables compared with counts recorded by the production database at the target time, and the application's read-only smoke queries.
5. Publish `restore_drill_duration_seconds` and the success timestamp.
6. Destroy the host.

```anim
{
  "type": "bars",
  "title": "Restore drill timings, before and after tuning",
  "unit": "minutes",
  "frames": [
    { "bars": [{ "label": "Provision", "value": 10 }, { "label": "Restore files", "value": 33 }, { "label": "WAL replay", "value": 8 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "caption": "First drill: 66 minutes in total, over the 1-hour RTO." },
    { "bars": [{ "label": "Provision", "value": 10 }, { "label": "Restore files", "value": 17 }, { "label": "WAL replay", "value": 8 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "highlight": ["Restore files"], "caption": "Doubling process-max and disk throughput halves file restore: 50 minutes." },
    { "bars": [{ "label": "Provision", "value": 3 }, { "label": "Restore files", "value": 17 }, { "label": "WAL replay", "value": 4 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "highlight": ["Provision", "WAL replay"], "caption": "A pre-built image and twice-daily differentials: about 39 minutes." }
  ]
}
```

Notice that the drill is what found the 6-minute gap. Without it, the RTO in the requirements table would be a guess. The tuning numbers above are illustrative; your drill measures your own.

Drills come in sizes:

| Drill | Frequency | Scope | Who |
|---|---|---|---|
| Automated database restore | Monthly | One repository, latest backup, scratch host | Pipeline |
| Object restore | Monthly | 100 random objects from the locked bucket, checksums compared | Pipeline |
| Point-in-time recovery tabletop | Quarterly | Walk through the bad-write runbook with a new team member | On-call team |
| Region failover game day | Twice a year | Planned switchover to region B in production, then back | Whole team, announced |

### Region failover: warm standby

Disaster recovery strategies form a ladder, each step trading cost for faster recovery. The AWS disaster recovery whitepaper names four, and the same ideas apply on any cloud:

| Strategy | What runs in region B | Typical RTO | Typical RPO | Relative cost |
|---|---|---|---|---|
| Backup and restore | Nothing; only backups | Hours | Minutes to hours | Lowest |
| Pilot light | Data replicas only; app off | Tens of minutes to hours | Seconds to minutes | Low |
| Warm standby | Data replicas and a small, working app stack | Minutes | Seconds | Medium |
| Multi-site active/active | Full stack serving traffic | Near zero | Near zero to seconds | Highest |

The 30-minute RTO for region loss rules out backup and restore, as the arithmetic showed. Warm standby fits: a database replica that is already up to date, and an application cluster in region B that runs one replica of each service, kept current by the same GitOps controller that deploys region A.

```anim
{
  "type": "graph",
  "title": "Failing over to region B",
  "nodes": [
    { "id": "u", "label": "Users", "col": 0, "row": 2 },
    { "id": "d", "label": "DNS", "col": 1, "row": 2 },
    { "id": "aa", "label": "App A", "col": 3, "row": 0 },
    { "id": "pa", "label": "Primary A", "col": 5, "row": 0 },
    { "id": "ab", "label": "App B", "col": 3, "row": 4 },
    { "id": "pb", "label": "Replica B", "col": 5, "row": 4 }
  ],
  "edges": [
    { "from": "u", "to": "d" },
    { "from": "d", "to": "aa" },
    { "from": "d", "to": "ab" },
    { "from": "aa", "to": "pa" },
    { "from": "ab", "to": "pb" },
    { "from": "pa", "to": "pb", "label": "async WAL" }
  ],
  "frames": [
    { "active": ["u", "d", "aa", "pa"], "edges": [["u", "d"], ["d", "aa"], ["aa", "pa"], ["pa", "pb"]], "status": { "pb": "lag 0.4 s", "ab": "1 replica" }, "caption": "Normal: region A serves, region B replicates with sub-second lag." },
    { "active": ["u", "d"], "edges": [["u", "d"], ["d", "aa"]], "muted": ["aa", "pa"], "status": { "pa": "unreachable" }, "caption": "Region A fails. Health checks fail and the incident lead declares a disaster." },
    { "active": ["pb"], "muted": ["aa", "pa"], "status": { "pb": "promoted" }, "caption": "The replica in B is promoted to primary. Writes lost: the last moment of lag." },
    { "active": ["ab", "pb"], "edges": [["ab", "pb"]], "muted": ["aa", "pa"], "status": { "ab": "scale to 30", "pb": "primary" }, "caption": "App B scales from 1 replica per service to production size." },
    { "active": ["u", "d", "ab", "pb"], "edges": [["u", "d"], ["d", "ab"], ["ab", "pb"]], "muted": ["aa", "pa"], "status": { "d": "TTL 60 s" }, "caption": "DNS points to region B. Clients move within the record's TTL." }
  ]
}
```

The RTO arithmetic for this path:

| Step | Time |
|---|---|
| Detect: health checks and alerts | 3 min |
| Decide: incident lead confirms region loss, declares failover | 7 min |
| Fence region A: make sure it cannot accept writes if it returns | 2 min |
| Promote replica B (`SELECT pg_promote();`) | 1 min |
| Scale application in region B, including new nodes | 10 min |
| Switch DNS; TTL 60 s plus client caching | 3 min |
| Smoke tests | 3 min |
| **Total** | **≈ 29 min** |

It meets the 30-minute target, with no margin. The two largest items are human decision time and node scale-up. Pre-scaling region B's nodes would cut the second but cost money every day. A clear rule for who declares a disaster, written into the incident response process, cuts the first.

**Fencing** is the step teams forget. If region A comes back while region B is primary, the old primary may accept writes from clients that still have old DNS answers. Two primaries accepting writes is split-brain, and merging their data is painful. Fencing means making that impossible: the DNS change, a firewall rule or security group change that blocks client traffic to region A's database, and a runbook step that says "never restart the old primary as a primary". The old primary is rebuilt as a replica of region B once region A is healthy.

**Automatic or manual?** The design makes failover a human decision with a short, rehearsed runbook. Automatic cross-region failover sounds better but has a cost: a network partition between regions looks the same as a region outage, and an automatic system may promote region B while region A is still serving users, which causes split-brain. Within a region, automatic failover between zones is normal and safe because the standby is synchronous. Across regions, with an asynchronous replica, a human confirms.

**Failback** is a planned switchover, not a second disaster: rebuild region A's database as a replica of B, wait for it to catch up, then switch back during a quiet hour with writes paused for a minute. That planned switchover is also the twice-yearly game day.

## Bottlenecks and failure modes

- **WAL archiving stalls.** If `archive_command` keeps failing, for example because credentials expired, PostgreSQL keeps unarchived WAL on local disk until the disk fills and the database stops. Alert on archive failures and on WAL directory size, not only on backup age.
- **Backups succeed, restores fail.** Missing WAL segments, a lost cipher passphrase or an untested tool upgrade all produce backups that cannot be restored. Only drills find these.
- **Replication lag grows.** A write burst or a slow link lets the region B replica fall minutes behind, quietly widening the region-loss RPO. Alert when lag passes 30 seconds.
- **Keys in the wrong place.** The repository cipher passphrase stored only in region A's secrets store. Keep a copy in region B and an offline escrow.
- **Runbook rot.** The runbook names a command flag or host that no longer exists. Drills use the runbook verbatim, so rot shows up as a failed drill, not a failed recovery.
- **Region B quotas.** Scaling to production size in region B fails because the account's instance quota there is low. Request quotas in advance and test them in the game day.
- **Dependencies you did not list.** A third-party API allow-lists region A's egress IP addresses, or the CI system lives only in region A. The game day finds these. Keep a dependency list with a recovery note for each.
- **Correlated deletion.** Bucket replication faithfully replicates a mass deletion unless delete markers are excluded and the destination is locked.

## Trade-offs and alternatives

| Decision | Gains | Costs | Choose when |
|---|---|---|---|
| Physical backups with WAL archiving | Point-in-time recovery to the second, fast for large databases | Tool to learn; restores whole cluster | Databases over a few GB with tight RPO |
| Logical dumps (`pg_dump`) | Portable, per-table restores | Slow for large databases; RPO equals dump interval | Small databases, migrations, extra safety copy |
| Managed database snapshots | No tooling; provider handles it | Provider-specific restore behaviour; same account by default | Managed databases, plus a cross-account copy |
| Warm standby | Minutes of RTO | Idle compute, about 30% of production here | RTO under an hour for region loss |
| Pilot light | Cheaper idle cost | Longer RTO while the app stack starts | RTO of an hour or more |
| Active/active | Near-zero RTO | Multi-region data model and conflict handling | Revenue loss per minute justifies the complexity |
| Manual cross-region failover | Avoids split-brain on partitions | Human decision time in the RTO | Asynchronous replication across regions |

Managed databases offer automated backups, point-in-time restore and cross-region read replicas. They remove most of the tooling in this case study, but not the design: you still need RPO and RTO per data set, copies in a separate account, restore drills and a failover runbook.

## Evolution

**At 10×** (5 TB database, 200 TB of uploads):

- Restore from backup takes hours even with tuning: 5,000,000 MB at 500 MB/s is about 2.8 hours before WAL replay. Point-in-time recovery for bad writes moves to a **delayed replica** that applies WAL 1 hour behind the primary, so a bad write can be stopped before it applies and the replica promoted from just before it. Backups remain for longer history and ransomware.
- Shard the database by customer, so a restore or failover touches one shard at a time.
- Drills run weekly for at least one shard, chosen at random.

**At 100×** (many services, many teams, several regions):

- Disaster recovery becomes a platform service: each data store registers its tier, RPO and RTO, and the platform provides backups, drills and dashboards that show tier compliance.
- Critical services move towards active/active, with data partitioned by region or replicated with conflict handling.
- Regular region evacuation exercises, where traffic is drained from a healthy region on purpose, make failover routine rather than exceptional.

## Interview walkthrough

This is an SRE design interview. The interviewer is looking for explicit RPO and RTO per data set, arithmetic that justifies the design, and evidence that you test recovery instead of assuming it.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Data sets, sizes, which can be rebuilt; RPO and RTO per threat; who declares a disaster; legal retention |
| 5–12 | Estimate | 500 GB database, 50 GB WAL per day; restore time table summing to 66 min; WAL archive RPO about 1 min; hypothetical storage and standby costs |
| 12–16 | Interfaces | Backup and restore commands, timers, the backup-age and drill metrics and alerts |
| 16–20 | Data | Repositories, WAL archive, versions, keys and runbooks; the 3-2-1 mapping |
| 20–27 | High level | Three layers for three failure classes; the two-region diagram |
| 27–40 | Deep dives | Point-in-time restore sequence and reconciliation; object lock and separate account; drills with measured timings; warm standby failover with RTO table and fencing |
| 40–45 | Wrap-up | Archive stalls, lag, key loss, quotas, dependencies; delayed replica and active/active at scale |

Likely follow-ups:

- **"Isn't a replica enough?"** No. A replica protects against hardware and zone failure. It copies bad writes and deletions instantly, so it does nothing for corruption, bugs or attackers. You need both.
- **"How do you know your RTO is real?"** Monthly automated restore drills publish their duration as a metric, and an alert fires when it exceeds the target. Twice a year, a planned regional switchover tests the whole failover runbook in production.
- **"Can you get RPO zero across regions?"** Only with synchronous replication across regions, which adds a cross-region round trip, often tens of milliseconds, to every commit, and stops writes if the link fails. Most systems accept seconds of loss for region failure and keep RPO zero within a region.

## Further reading

- [PostgreSQL: Continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html): the mechanism behind WAL archiving, base backups and recovery targets.
- [pgBackRest user guide](https://pgbackrest.org/user-guide.html): repositories, retention, encryption, multiple repositories and restore options.
- [AWS whitepaper: Disaster recovery of workloads on AWS](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-workloads-on-aws.html): the four strategies from backup and restore to active/active, with RPO and RTO trade-offs.
- [Amazon S3: Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html): governance and compliance retention modes for write-once storage.
- [NIST SP 800-34 Rev. 1](https://csrc.nist.gov/pubs/sp/800/34/r1/upd1/final): contingency planning, including recovery objectives and testing.
- [Google SRE Book: Data Integrity](https://sre.google/sre-book/data-integrity/): why restores, not backups, are what matter, and how to test them at scale.
