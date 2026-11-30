---
title: "Design backups and disaster recovery"
subtitle: "Case study 8: RPO and RTO you can prove"
---

<!-- layout: title -->
# Design backups and disaster recovery
Recovery targets you can check with arithmetic and prove with drills

???
A marketplace has one region, a 500 gigabyte database, 20 terabytes of uploads and a nightly dump nobody has restored. In this case study we set recovery targets per data set, meet them with numbers, test them with drills and survive the loss of a region.

---

<!-- layout: bullets -->
# Three disasters, three different failures
- **Bad migration**: the replica copies the damage in a second
- **Stolen admin keys**: same-account backups get deleted too
- **Region outage**: every copy lives in the failed region
- A replica is not a backup; a same-region backup is not DR

???
Each scenario defeats a different part of the current setup. Replicas protect against dead servers, not bad writes. Backups in the same account do not survive someone holding that account's keys. And nothing in one region survives losing that region.

---

<!-- layout: compare -->
# RPO and RTO
## Recovery point objective
- How much data you may lose, in time
- Bad write: 5 min; region loss: 1 min
- Set by copy frequency and replication lag
## Recovery time objective
- How long you may be down
- Bad write: 1 h; region loss: 30 min
- Set by restore speed and standby capacity

???
Every recovery requirement is these two numbers, per data set and per threat. The business sets them, because tighter targets cost more. The cache gets no backup at all, because it can be rebuilt.

---

<!-- layout: numbers -->
# Restore time, the RTO arithmetic
- **10 min** provision a host from code
- **33 min** restore 500 GB at 250 MB/s
- **8 min** replay 50 GB of WAL at 100 MB/s
- **66 min** total with verify and switch: over the 1-hour target

???
Each phase has a rate you can measure. Add verification and switching the application, and the total is sixty-six minutes, six over target. The same arithmetic shows a restore can never meet a thirty-minute region-loss target at this size, so region loss needs a database already running elsewhere.

---

<!-- layout: diagram -->
# The 3-2-1 rule, mapped
```mermaid
flowchart LR
  P["Copy 1: live primary"] --> R1[("Copy 2: repo, region A")]
  P --> R2[("Copy 3: repo, region B, locked")]
  K["Cipher keys"] --> KE["Escrow outside both"]
```
Three copies, two storage systems, one off-site and immutable.

???
The live database plus two backup repositories make three copies. They sit in different storage systems, accounts and regions. The region B copy is locked against deletion. The synchronous standby does not count, because it shares every bad write. And keys need their own off-site copy, or the backups are useless.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  APP["App, region A"] --> PG["Primary"]
  PG --> SB["Sync standby, zone 2"]
  PG --> RB["Async replica, region B"]
  PG --> REPO[("Locked repo, region B")]
  RB --> APPB["Small app, region B"]
  DNS["DNS health checks"] --> APP
```
Zone failure, bad writes and region loss each have their own path.

???
The synchronous standby handles zone and server failure with zero data loss. Point-in-time restore from a repository handles bad writes and ransomware. The asynchronous replica and a small app stack in region B handle region loss.

---

<!-- layout: code -->
# Archiving to two regions
```ini
# postgresql.conf
archive_mode = on
archive_command = 'pgbackrest --stanza=main archive-push %p'
archive_timeout = 60

# pgbackrest.conf (excerpt)
repo1-s3-bucket=example-pg-backups-region-a
repo2-s3-bucket=example-pg-backups-region-b
repo1-retention-full=4
repo2-retention-full=4
archive-async=y
```

???
Every WAL segment goes to both repositories. The archive timeout forces a segment switch at least every sixty seconds, which bounds the region-loss RPO to about a minute when relying on archives alone. Cipher passphrases come from environment variables, not this file.

---

<!-- layout: anim -->
# Point-in-time restore
```anim
{
  "type": "terminal",
  "title": "Restore to 09:13:59",
  "frames": [
    { "lines": ["$ sudo -u postgres pgbackrest --stanza=main info", "    full backup: 20261129-030002F", "    diff backup: 20261129-030002F_20261130-030004D"], "caption": "Simplified output: a full and this morning's differential exist." },
    { "lines": ["$ sudo -u postgres pgbackrest --stanza=main --delta --type=time \\", "    \"--target=2026-11-30 09:13:59+00\" --target-action=promote restore", "INFO: restore command begin"], "caption": "Restore to one second before the bad migration, on a new host." },
    { "lines": ["$ sudo systemctl start postgresql", "$ sudo -u postgres psql -c \"SELECT max(created_at) FROM orders\"", " 2026-11-30 09:13:58+00"], "caption": "WAL replays to the target; the newest order confirms the time." }
  ]
}
```

???
First check which backups exist. Then restore to a new host, targeting one second before the migration, and let PostgreSQL promote when it reaches that time. Finally verify the target time itself, because a restore that stopped early would also look successful.

---

<!-- layout: statement -->
# A backup you have not restored is a hope
Only restore drills turn RPO and RTO into measured numbers.

???
The old nightly dump had never been restored, so nobody knew if it worked. A monthly automated drill restores the latest backup to a scratch host, runs checks, publishes its duration and tears everything down. An alert fires when the drill is overdue or slower than the target.

---

<!-- layout: anim -->
# What the drills found
```anim
{
  "type": "bars",
  "title": "Restore drill timings",
  "unit": "minutes",
  "frames": [
    { "bars": [{ "label": "Provision", "value": 10 }, { "label": "Restore files", "value": 33 }, { "label": "WAL replay", "value": 8 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "caption": "First drill: 66 minutes, over target." },
    { "bars": [{ "label": "Provision", "value": 10 }, { "label": "Restore files", "value": 17 }, { "label": "WAL replay", "value": 8 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "highlight": ["Restore files"], "caption": "More parallelism and faster disks: 50 minutes." },
    { "bars": [{ "label": "Provision", "value": 3 }, { "label": "Restore files", "value": 17 }, { "label": "WAL replay", "value": 4 }, { "label": "Verify", "value": 10 }, { "label": "Switch app", "value": 5 }], "highlight": ["Provision", "WAL replay"], "caption": "Pre-built image, twice-daily diffs: about 39 minutes." }
  ]
}
```

???
The first drill measured sixty-six minutes. Doubling restore parallelism and disk throughput halved the file restore. A pre-built machine image and more frequent differentials cut provisioning and replay. These tuning numbers are illustrative; your own drill measures yours.

---

<!-- layout: diagram -->
# Region failover, step by step
```mermaid
sequenceDiagram
  participant IL as Incident lead
  participant A as Region A
  participant B as Replica B
  participant D as DNS
  IL->>A: Fence: block writes
  IL->>B: pg_promote()
  IL->>B: Scale app to prod size
  IL->>D: Point records to B
```

???
A human declares the disaster, because a network partition looks the same as a region outage. Fence region A first so it cannot accept writes if it returns. Then promote the replica, scale the app and move DNS.

---

<!-- layout: numbers -->
# Warm standby RTO
- **10 min** detect and decide
- **3 min** fence and promote
- **10 min** scale the app, including new nodes
- **≈ 29 min** total with DNS and smoke tests: just inside 30

???
The largest items are human decision time and node scale-up. Pre-scaling region B cuts the second but costs money every day. A clear rule for who declares a disaster cuts the first. Data loss is the replication lag at the moment of failure, normally under a second.

---

<!-- layout: bullets -->
# Failure modes
- **Archive stalls**: WAL fills the disk and the database stops
- **Lost keys**: encrypted backups become random bytes
- **Replication lag** quietly widens the region-loss RPO
- **Region B quotas** block scale-up during failover
- **Unlisted dependencies**: allow-listed IPs, CI only in region A

???
Most of these are invisible until a drill or game day. Alert on archive failures and WAL directory size, not only backup age. Keep keys in escrow outside both regions, and request region B quotas in advance.

---

<!-- layout: quiz -->
# Why does the sync standby not count as one of the 3-2-1 copies?
- It is in the same zone as the primary
- It replicates every bad write and deletion immediately (correct)
- Standbys cannot be promoted
- It uses a different storage format

???
The standby is in another zone and can be promoted, which is exactly why it is great for availability. But it applies every change at once, including the bad migration. Only copies that can go back in time, or that an attacker cannot delete, count as backups.

---

<!-- layout: recap -->
# Recap
- Set RPO and RTO per data set and per threat
- Do the arithmetic: restore rate, WAL replay, decision time
- 3-2-1 with a separate account and an object-locked off-site copy
- Monthly automated restore drills publish measured RTO
- Warm standby for region loss; humans declare, fence, then promote

???
Start every disaster recovery design with the two numbers, then prove you meet them with arithmetic. Make one copy impossible to delete. Test restores continuously, and rehearse region failover twice a year. In an interview, the drills are what make your answer believable.
