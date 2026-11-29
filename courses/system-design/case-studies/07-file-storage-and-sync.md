---
title: "File Storage and Sync"
slug: 07-file-storage-and-sync
order: 7
summary: "Design a Dropbox-style service that stores petabytes of user files, uploads only changed chunks, deduplicates content, syncs many devices through a change journal, and resolves conflicting edits without losing data."
level: advanced
estimatedMinutes: 80
status: draft
prerequisites: [06-data-models-and-transactions, 12-replication-and-partitioning, 13-search-media-and-object-storage, 16-consistency-models]
tags: [file-sync, chunking, deduplication, object-storage, conflicts]
lastReviewed: 2026-11-29
---

## Problem

A designer saves a 300 MB Photoshop file on a laptop. Two minutes later a colleague opens it on another laptop, and the designer's phone shows the new thumbnail. The designer then edits on a train with no connection and saves twice; on reconnect only the few changed megabytes upload. Meanwhile the colleague edited the same file. Nothing must be silently lost.

A sync service has two halves with very different properties. **Content** is large, immutable once written, and should be stored once no matter how many copies users keep. **Metadata** (the namespace of folders, file names, versions and the order of changes) is small, must be strongly consistent, and is where correctness lives. Clients sit in the middle: they watch local file systems, compute what changed, and reconcile with the server while offline edits pile up. This case study builds on [Search, media and object storage](../lessons/13-search-media-and-object-storage.md) for the blob layer and [Consistency models](../lessons/16-consistency-models.md) for conflict reasoning.

## Requirements

### Functional requirements

1. Upload, download, rename, move and delete files and folders; files up to 50 GB.
2. Automatic sync across a user's devices (desktop, mobile, web).
3. Resumable uploads and downloads over unreliable networks.
4. Only changed parts of a file are transferred on edit.
5. Version history: restore any version from the last 30 days; restore deleted files within 30 days.
6. Shared folders: several users see and edit the same folder.
7. Conflict handling: concurrent edits never lose data.

### Non-functional requirements

1. Durability: 99.999999999% (11 nines) annual object durability, as large object stores advertise; no acknowledged upload is ever lost.
2. Changes appear on other online devices within 10 seconds (p95) for small files.
3. Metadata operations p99 under 300 ms.
4. Availability of 99.95% for sync and upload; reads of existing files 99.99%.
5. Efficient bandwidth: re-uploading an unchanged file transfers almost nothing.

### Out of scope

Real-time collaborative editing inside documents (that is operational transformation or CRDT territory), full-text search inside files, and the desktop file-system integration details (virtual file systems, placeholders).

## Assumptions and estimates

### Numbered assumptions

1. 50 million registered users, 10 million daily active users.
2. Average stored data per user is 2 GB (most users store much less; a few store terabytes).
3. Deduplication (identical chunks across versions, copies and users) saves 25% of logical bytes.
4. Content is stored with erasure coding at 1.5x physical overhead (for example 6 data + 3 parity fragments), giving durability comparable to 3-way replication at half the overhead.
5. Each DAU changes 20 files per day; after chunk-level dedup, an average change uploads 1 MB of new chunks.
6. Each change is downloaded by 1.5 other devices on average.
7. Each user has 2,000 files and folders on average; one metadata entry (path, IDs, version, chunk list reference, timestamps) is 500 bytes. Metadata keeps 3 replicas.
8. Chunks are 4 MB (fixed-size baseline; see deep dive 1). A chunk index entry (32-byte SHA-256 hash, location, size, reference count) is 64 bytes.
9. Peak is 3 times average.
10. Each DAU has 2 devices online and connected for change notifications at peak.

### Storage

- Logical: `50,000,000 × 2 GB = 100 PB`.
- After dedup: `100 PB × 0.75 = 75 PB` unique.
- Physical with erasure coding: `75 PB × 1.5 = 112.5 PB`.
- Metadata: `50,000,000 × 2,000 = 1 × 10^11 entries`; `1 × 10^11 × 500 bytes = 50 TB`; with 3 replicas `150 TB`.
- Chunk index: `75 PB ÷ 4 MB = 75 × 10^15 ÷ 4 × 10^6 = 1.875 × 10^10 chunks`; `1.875 × 10^10 × 64 bytes = 1.2 TB`; with 3 replicas `3.6 TB`.

### Throughput

- File changes: `10,000,000 × 20 = 200,000,000 per day`; `200,000,000 ÷ 86,400 = 2,315 commits/s` average; `6,944/s` peak.
- Upload bytes: `200,000,000 × 1 MB = 200 TB/day`; `200 × 10^12 ÷ 86,400 = 2.31 GB/s ≈ 18.5 Gbit/s` average; `≈ 55.6 Gbit/s` peak.
- Download bytes: `200 TB × 1.5 = 300 TB/day ≈ 27.8 Gbit/s` average; `≈ 83 Gbit/s` peak.
- Chunk upload requests at 4 MB per chunk average fewer than 1 per change (most changes are small files), so assume about 1 chunk PUT per change: about 7,000 per second at peak, well within object store limits when keys are spread.

### Growth

Most uploaded bytes replace older versions, which expire after 30 days. If 20% of uploaded bytes are net new data, growth is `200 TB × 0.2 = 40 TB/day` logical, about `14.6 PB per year`, or `14.6 × 0.75 × 1.5 ≈ 16.4 PB` physical per year.

### Notification connections

`10,000,000 × 2 = 20,000,000` devices hold a long-poll or WebSocket connection at peak for change notifications.

## API

### Upload: commit protocol

Uploads are two-phase: first make sure every chunk exists on the server, then commit a new file version that references them. Chunks are content-addressed by SHA-256.

**Step 1: ask which chunks the server lacks.**

```http
POST /v1/files/commit
Authorization: Bearer <token>
Content-Type: application/json

{
  "namespaceId": "ns_u42",
  "path": "/Designs/poster.psd",
  "parentRev": "r_8812",
  "size": 314572800,
  "chunks": ["9f86d0...a08", "60303a...e3b", "fd61a0...c1d", "..."],
  "clientModified": "2026-11-29T11:02:10Z"
}
```

```http
HTTP/1.1 409 Conflict

{"error": "missing_chunks", "missing": ["fd61a0...c1d"]}
```

**Step 2: upload only the missing chunks** (each idempotent; the server verifies the hash):

```http
PUT /v1/chunks/fd61a0...c1d
Content-Type: application/octet-stream
Content-Length: 4194304

<4 MB of bytes>
→ 201 {"hash": "fd61a0...c1d", "stored": true}
```

**Step 3: retry the commit.**

```http
POST /v1/files/commit   (same body)
→ 200 {"rev": "r_8813", "path": "/Designs/poster.psd", "journalSeq": 5510231}
```

If another device committed first, `parentRev` no longer matches and the server returns:

```http
409 {"error": "conflict", "currentRev": "r_8814", "currentModifiedBy": "d_laptop_bob"}
```

The client then saves its version as a conflicted copy (deep dive 3).

### Sync

```http
GET /v1/changes?namespaceId=ns_u42&cursor=5510120&limit=1000
→ 200 {
  "entries": [
    {"seq": 5510231, "op": "upsert", "path": "/Designs/poster.psd", "rev": "r_8813", "size": 314572800, "chunks": ["9f86d0...a08", "..."]},
    {"seq": 5510232, "op": "delete", "path": "/Old/draft.txt"}
  ],
  "cursor": "5510232",
  "hasMore": false
}

GET /v1/changes/longpoll?cursor=5510232&timeout=60
→ 200 {"changes": true}        (returns early when something changes, else after 60 s with false)

GET /v1/chunks/fd61a0...c1d     → 200 bytes   (or a redirect to a signed object store / CDN URL)
```

### Other operations

```http
POST /v1/files/move          {"from": "/a.txt", "to": "/b/a.txt", "parentRev": "r_1"}
POST /v1/files/delete        {"path": "/b/a.txt", "parentRev": "r_2"}
GET  /v1/files/revisions?path=/Designs/poster.psd
POST /v1/files/restore       {"path": "/Designs/poster.psd", "rev": "r_8790"}
POST /v1/shares              {"path": "/Team", "members": ["u_88"], "role": "editor"}
```

## Data model

### Metadata (sharded relational database, partitioned by `namespace_id`)

A **namespace** is a user's root or a shared folder. All operations inside one namespace are on one shard, so transactions within a namespace are local.

| Table | Key | Columns | Access pattern |
| --- | --- | --- | --- |
| `namespaces` | `namespace_id` | owner, type (user/shared), quota_bytes, used_bytes | Point read |
| `files` | `(namespace_id, file_id)` | parent_id, name, is_dir, current_rev, size, deleted_at | Path resolution, listing a folder via index `(namespace_id, parent_id, name)` |
| `revisions` | `(namespace_id, file_id, rev)` | blocklist_id or inline chunk list, size, created_at, device_id, content_hash | Version history; restore |
| `journal` | `(namespace_id, seq)` | op, file_id, rev, path snapshot | Append on every commit; range read by cursor |
| `mounts` | `(user_id, namespace_id)` | mount path, role | Which namespaces a user syncs |
| `devices` | `(user_id, device_id)` | cursors per namespace, last_seen | Resume sync |

The journal sequence `seq` is assigned inside the same transaction that changes `files` and `revisions`, so the journal is an exact, ordered log of a namespace. That is the backbone of sync.

### Content (object store, plus chunk index)

| Store | Key | Value |
| --- | --- | --- |
| Object store | `chunks/{sha256}` | Chunk bytes, encrypted at rest |
| `chunk_index` (sharded KV by hash) | `sha256` | size, storage location, ref_count, created_at |
| `blocklists` | `blocklist_id` | Ordered list of chunk hashes for a revision (stored separately when large; a 50 GB file has 12,500 hashes, 400 KB) |

## High-level design

```mermaid
flowchart LR
    D1[Desktop client<br/>watcher, chunker, local DB] --> API[API gateway]
    D2[Mobile / web] --> API
    API --> META[Metadata service<br/>commit, journal, ACL]
    META --> MDB[(Metadata DB<br/>sharded by namespace)]
    API --> BLOCK[Block service<br/>chunk put/get, verify hash]
    BLOCK --> CIDX[(Chunk index)]
    BLOCK --> OBJ[(Object store<br/>erasure coded)]
    META -- journal append events --> NOTIFY[Notification service<br/>long-poll / WebSocket]
    NOTIFY <--> D1
    NOTIFY <--> D2
    OBJ --> CDN[CDN for downloads<br/>signed URLs]
    CDN --> D2
    GC[Garbage collector<br/>ref counts, version expiry] --> CIDX
    GC --> OBJ
```

Notice that the notification service carries only "something changed" signals; clients then pull the actual changes from the journal, which keeps notifications cheap and the journal the single source of truth.

### Critical path: editing a file on one device and syncing it to another

```mermaid
sequenceDiagram
    participant A as Device A
    participant M as Metadata service
    participant B as Block service
    participant O as Object store
    participant N as Notifier
    participant C as Device B
    A->>A: detect change, re-chunk, hash chunks
    A->>M: commit(path, parentRev r_8812, chunk hashes)
    M-->>A: 409 missing [h3]
    A->>B: PUT chunk h3
    B->>B: verify sha256(h3)
    B->>O: store chunks/h3
    B-->>A: 201
    A->>M: commit (retry)
    M->>M: txn: check parentRev, insert rev r_8813, update file, append journal seq 5510231, incr ref counts
    M-->>A: 200 rev r_8813
    M--)N: namespace ns_u42 changed
    N-->>C: long-poll returns changes=true
    C->>M: GET /changes?cursor=5510230
    M-->>C: upsert poster.psd r_8813 [h1, h2, h3, ...]
    C->>C: compare with local chunks, need only h3
    C->>B: GET chunk h3
    B-->>C: bytes (or signed CDN URL)
    C->>C: assemble file atomically, update cursor
```

Notice that both upload and download move only the chunk that changed, and that the commit is the single atomic point where the new version becomes visible.

## Deep dives

### Deep dive 1: chunking, fixed-size or content-defined

Splitting files into chunks enables resumable transfer (a failed upload resumes at the last chunk), parallelism (several chunks in flight), and deduplication (a chunk already on the server is not uploaded again).

**Fixed-size chunks** (for example 4 MB) are simple: chunk `i` covers bytes `[i × 4 MB, (i+1) × 4 MB)`. Editing bytes in place changes only the chunks containing them. But inserting one byte near the start of a file shifts every later byte, so every later chunk's hash changes and the whole tail re-uploads. Fine for media files and databases that are modified in place; poor for documents and archives where content is inserted.

**Content-defined chunking (CDC)** picks chunk boundaries based on content. A rolling hash (Rabin fingerprint, Gear hash in FastCDC) slides over the data; whenever the low `k` bits of the hash are zero, a boundary is placed. With `k = 20`, boundaries occur on average every `2^20 bytes ≈ 1 MB`, bounded by minimum and maximum sizes. An insertion changes the chunk where it happened (and possibly one neighbour); downstream boundaries reappear at the same content positions, so the rest dedups. The LBFS research file system introduced this idea for low-bandwidth sync.

| Aspect | Fixed-size 4 MB | Content-defined, about 1 MB average |
| --- | --- | --- |
| Insert near start of a 300 MB file | Re-upload about 300 MB | Re-upload about 1 to 2 MB |
| CPU cost | Hash only | Rolling hash + hash, still fast (hundreds of MB/s per core) |
| Chunk count for 75 PB | 18.75 billion | about 75 billion (4x more index entries) |
| Index size (64 bytes each) | 1.2 TB | about 4.8 TB |
| Simplicity | High | Moderate |

**Decision.** Use CDC with a 1 MB average for document-like files and fixed 4 MB chunks for large media and opaque formats (video, disk images), chosen by file type. Or use fixed 4 MB everywhere and accept the insert penalty; production sync engines have shipped successfully either way. The chunk index grows with the chunk count, so smaller average chunks trade metadata cost for bandwidth.

A further optimisation for very large files with small edits is a **binary delta** within a chunk (rsync-style), sending only the changed bytes. It saves bandwidth for in-place edits but complicates the server, which must reconstruct the chunk; many systems skip it.

### Deep dive 2: deduplication, integrity and garbage collection

**Content addressing.** A chunk's name is the SHA-256 of its bytes. Two identical chunks anywhere in the system have the same name, so the second upload is skipped. The block service always recomputes the hash on upload and rejects mismatches, so a buggy or malicious client cannot store bytes under the wrong name. Downloads can verify the hash end to end.

**Scope of dedup.** Global dedup (across all users) saves the most space but leaks information: if the server says "chunk already present" for a chunk the user just computed, the user learns that someone else stores that exact content. An attacker could test whether a specific confidential document exists in the system. Mitigations:

- Dedup only within a user or a shared namespace for the "skip upload" signal, while still deduplicating storage globally behind the scenes (the client always uploads; the server discards duplicates). This loses the bandwidth saving across users but keeps the storage saving.
- Or require proof of ownership: the client must upload the bytes once per user anyway.

This design uses per-namespace "missing chunks" responses and global storage dedup.

**Reference counting and garbage collection.** A chunk can be deleted only when no live revision references it. The commit transaction increments reference counts for chunks in the new revision; version expiry (after 30 days) decrements counts for chunks in expired revisions. Because the chunk index and metadata live on different shards, these updates cannot share one transaction. The safe pattern:

1. Count updates are idempotent and logged (each references `(revision_id, chunk)`), so replays do not double-count.
2. A chunk whose count reaches zero is not deleted immediately; it is marked with a timestamp and deleted after a grace period (for example 7 days). An upload that references the chunk during the grace period resurrects it.
3. A periodic **mark-and-sweep audit** walks live revisions and compares with the index, catching count drift from bugs. Deleting live data is the worst failure in this system, so the audit errs towards keeping chunks.

This is an instance of the [distributed data patterns](../lessons/18-distributed-data-patterns.md) problem of keeping two stores consistent without a distributed transaction.

**Durability.** Erasure coding with 6 data and 3 parity fragments across failure domains survives the loss of any 3 fragments at 1.5x overhead. Background scrubbing reads data and verifies checksums to detect bit rot before redundancy is exhausted.

### Deep dive 3: the sync protocol and conflict resolution

**Journal and cursors.** Each namespace has an ordered journal. A device's state is "I have applied everything up to `seq` N". Sync is then: wait for a notification (long poll or WebSocket), fetch `changes?cursor=N`, apply them in order, persist the new cursor. This is robust: a device offline for a week fetches a week of entries; if the journal has been compacted past its cursor, the server returns `reset` and the device does a full listing and reconciles.

**Client-side state.** The client keeps a local database of three trees: the **remote** tree (what the server last said), the **local** tree (what is on disk now), and the **synced** tree (the last state both agreed on). Comparing local against synced gives local changes to upload; comparing remote against synced gives server changes to download. A change on both sides of the same path is a conflict. Modelling these three trees explicitly, rather than ad hoc comparisons, is the main lesson of first-party write-ups about rewriting sync engines.

**Optimistic concurrency on commit.** Every commit carries `parentRev`. The metadata service accepts it only if `parentRev` equals the file's current revision; otherwise `409`. This is compare-and-set on a single row, inside a single-shard transaction ([Data models and transactions](../lessons/06-data-models-and-transactions.md)).

**Conflict policy.** When device A's commit fails with a conflict:

- **Edit vs edit.** Keep the server version at the original path. Save A's version as `poster (A's laptop's conflicted copy 2026-11-29).psd`. Both versions are preserved, and the user decides. Automatic merging is impossible for arbitrary binary files.
- **Edit vs delete.** The edit wins; the file is restored with the edited content. Losing an edit is worse than resurrecting a deleted file.
- **Move vs move** of the same folder to different places. Last committed wins (the journal order decides), and the other device applies the server's result.
- **Move a folder into its own descendant** (possible when two devices move folders concurrently). The server rejects the commit that would create a cycle.

Why not last-writer-wins by timestamp everywhere? Device clocks are unreliable, and LWW silently discards one user's work. Version vectors could detect concurrency without a server, but with a central metadata service that totally orders commits per namespace, `parentRev` comparison is enough ([Consistency models](../lessons/16-consistency-models.md)).

**Shared folders.** A shared folder is its own namespace, mounted into each member's tree. Its journal is shared; each member device keeps a cursor per mounted namespace. Moving a shared folder within one user's tree changes only that user's mount path, not the namespace.

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Metadata store | Sharded relational DB by namespace | Distributed NoSQL KV | Commit needs multi-row transactions (file, revision, journal) within a namespace |
| Content store | Object store with erasure coding | 3x replicated block servers | Half the physical overhead for similar durability; replication is simpler for small deployments |
| Chunking | CDC for documents, fixed for media | Whole-file upload | Whole-file upload re-sends 300 MB for a 1-byte change |
| Dedup scope | Global storage, per-namespace "skip upload" | Fully global with skip upload | Global skip-upload leaks existence of content |
| Change propagation | Notify + pull from journal | Push full changes to devices | Pull lets offline and slow devices catch up from one source of truth |
| Conflict policy | Conflicted copies | Last-writer-wins | LWW silently loses work |
| Upload protocol | Commit with missing-chunk negotiation | Upload chunks then commit blindly | Negotiation skips already-present chunks |

## Bottlenecks and failure modes

- **Huge namespaces.** A shared team folder with 50 million files and heavy write traffic sits on one shard. Split very large namespaces into sub-namespaces, or give them dedicated shards.
- **Journal hot spot.** A namespace receiving hundreds of commits per second (a build system writing into a synced folder) makes every member device fetch constantly. Rate-limit per namespace and batch notifications (at most one per device per second).
- **Notification fan-out** for a shared folder with 10,000 members. Notify only devices with that namespace mounted and online; they pull at their own pace.
- **Partial uploads.** Chunks uploaded but never committed. They have zero references and are collected after the grace period.
- **Clock-based bugs.** Never use client timestamps for ordering; use journal sequence numbers. Client modified times are display metadata only.
- **Reset storms.** If journal compaction is too aggressive, many returning devices need full relists at once. Keep the journal long enough (for example 90 days) for typical absences.
- **Metadata shard loss.** Synchronous replication within a region with automatic failover; acknowledged commits must survive a single node loss.

## Security and abuse

1. **Encryption.** TLS in transit; chunks encrypted at rest with keys held in a key management service. Per-namespace keys allow crypto-shredding: deleting a key makes its data unreadable. Client-side (zero-knowledge) encryption is possible but disables global dedup and server-side previews.
2. **Authorization.** Every chunk download is authorized by checking that the requesting user can read a revision referencing that chunk; knowing a hash must never be enough. Signed CDN URLs are short-lived and scoped to one chunk.
3. **Dedup side channels** (see deep dive 2).
4. **Malware and illegal content.** Shared links are scanned; hash-matching against known illegal content databases is common practice, within legal and privacy constraints.
5. **Ransomware recovery.** A ransomware infection on a laptop encrypts files, and sync faithfully uploads the encrypted versions. Version history makes recovery possible; offer "restore the whole namespace to time T" and detect mass-modification patterns.
6. **Shared link abuse.** Rate limits and bandwidth caps on public links stop the service becoming free hosting for piracy ([Rate limiter](03-rate-limiter.md)).
7. **Device trust.** Remote wipe and session revocation for lost devices ([Security fundamentals](../lessons/14-security-fundamentals.md)).

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Commit success rate | 99.95% |
| Metadata op latency p99 | under 300 ms |
| Change propagation p95 (small files, online devices) | under 10 s |
| Durability | 0 lost acknowledged revisions |
| Download availability | 99.99% |

### Metrics and alerts

- Commit rate, conflict rate (by type), `409 missing_chunks` ratio (shows dedup effectiveness).
- Bytes uploaded per committed change (a jump suggests a chunking regression in a client release).
- Journal lag: time from commit to notification delivery.
- Devices behind by more than 1 hour; reset count per day.
- Garbage collector: chunks pending deletion, audit mismatches (alert on any live-chunk-missing finding immediately).
- Object store error rates, scrub findings, erasure-coding repair backlog.

### Cost drivers

1. **Storage** at about 112.5 PB physical dominates. Levers: dedup ratio, erasure coding parameters, tiering cold data (files not read in a year) to cheaper media, and expiring old versions on schedule. Running your own storage instead of a public cloud object store becomes attractive at this scale; first-party accounts describe migrating exabytes off public cloud for cost reasons.
2. **Egress** at about 28 Gbit/s average downloads. CDN for popular shared links; peer-to-peer LAN sync between devices on the same network avoids egress entirely.
3. **Metadata database** at 150 TB replicated, sized for IOPS more than bytes.
4. **Notification connections** for 20 million devices.

## Evolution

**At 10x (500 million users or 10x data).** About 1.1 EB physical. Dedicated storage hardware with high-density disks, and storage nodes designed around erasure coding and repair bandwidth. Metadata shards in the thousands; namespace-to-shard mapping in a directory service with online shard splitting ([Replication and partitioning](../lessons/12-replication-and-partitioning.md)). Clients get smarter: on-demand files (placeholders downloaded on open) reduce download volume.

**At 100x or global.** Users and namespaces are homed in regions for data residency and latency; shared namespaces across regions pick one home and accept higher latency for remote members. Cold data moves to archival tiers with hours of retrieval latency, with transparent restore. The sync protocol stays the same, which is the payoff of a clean journal-and-cursor design.

## Interview-style questions

1. Why split files into chunks instead of uploading whole files?
<details><summary>Answer</summary>

Chunks make uploads resumable and parallel, let unchanged parts of a file be skipped on edit, and enable deduplication across versions and copies. A 1-byte change to a 300 MB file re-uploads one chunk (about 1 to 4 MB) instead of 300 MB.

</details>

2. When does content-defined chunking beat fixed-size chunking?
<details><summary>Answer</summary>

When data is inserted or deleted inside a file, which shifts later bytes. With fixed chunks every later chunk changes; with CDC, boundaries depend on content, so they realign after the edit and later chunks dedup. For files modified in place (databases, some media), fixed chunks are just as good and cheaper to index.

</details>

3. Two devices edit the same file offline and reconnect. What happens?
<details><summary>Answer</summary>

Both commit with the same `parentRev`. The first commit succeeds and gets a new revision. The second fails with `409 conflict` because `parentRev` is stale. That device saves its version as a conflicted copy next to the original, then syncs the server version. Both edits survive and the user reconciles.

</details>

4. How do you safely delete chunks when files are deleted, given dedup?
<details><summary>Answer</summary>

Track reference counts per chunk, updated idempotently when revisions are created and expired. When a count reaches zero, mark the chunk and delete it only after a grace period, during which a new reference resurrects it. Run a periodic mark-and-sweep audit that recomputes references from live revisions to catch drift. Never delete on a single code path's say-so.

</details>

5. Why do devices pull changes from a journal instead of receiving the changes in the notification?
<details><summary>Answer</summary>

The journal is a single ordered source of truth per namespace. A device that was offline, slow or missed a notification catches up by reading from its cursor, with no special recovery path. Notifications become tiny "something changed" signals that can be dropped or coalesced safely.

</details>

## Further reading

- [Rewriting the heart of our sync engine (Dropbox)](https://dropbox.tech/infrastructure/rewriting-the-heart-of-our-sync-engine) — first-party account of modelling sync as remote, local and synced trees.
- [Inside the Magic Pocket (Dropbox)](https://dropbox.tech/infrastructure/inside-the-magic-pocket) — design of an exabyte-scale content-addressed block store.
- [A Low-bandwidth Network File System (LBFS, SOSP 2001)](https://pdos.csail.mit.edu/papers/lbfs:sosp01/lbfs.pdf) — the original content-defined chunking for sync.
- [FastCDC (USENIX ATC 2016)](https://www.usenix.org/conference/atc16/technical-sessions/presentation/xia) — a fast, widely used content-defined chunking algorithm.
- [tus: resumable upload protocol](https://tus.io/protocols/resumable-upload) — an open protocol for resumable HTTP uploads.
- [Amazon S3 multipart upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) — how object stores accept large objects in parts.
- [Google Drive API: retrieve changes](https://developers.google.com/drive/api/guides/manage-changes) — a production change-feed API with page tokens, analogous to journal cursors.
- Course lessons: [Search, media and object storage](../lessons/13-search-media-and-object-storage.md), [Consistency models](../lessons/16-consistency-models.md), [Distributed data patterns](../lessons/18-distributed-data-patterns.md).
