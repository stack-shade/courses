---
title: "Pastebin"
slug: 02-pastebin
order: 2
summary: "Design a text-sharing service that separates small metadata from larger content blobs, expires data on schedule, and serves pastes cheaply through a CDN without becoming a malware host."
level: beginner
estimatedMinutes: 60
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 05-api-design, 08-caching, 13-search-media-and-object-storage]
tags: [pastebin, object-storage, expiration, cdn, blobs]
lastReviewed: 2026-11-29
---

## Problem

A developer wants to share a 400-line stack trace in a chat channel that truncates long messages. A student wants to send a code snippet to a teaching assistant. An on-call engineer wants a link to a config file that disappears after one hour. A pastebin takes a block of text, stores it, and returns a URL anyone with the link can open.

It resembles the [URL shortener](01-url-shortener.md): a short key maps to a value. The difference is the value. A URL is 200 bytes; a paste averages 10 KB and can reach megabytes. That changes where data lives, how it is cached, how it expires, and how the service gets abused. The central design move here is to **split small, frequently queried metadata from large, immutable content**, a pattern that recurs in file storage, media and logs ([Search, media and object storage](../lessons/13-search-media-and-object-storage.md)).

## Requirements

### Functional requirements

1. **Create.** Upload text (up to 10 MB) with optional title, syntax language, expiry and visibility (`public`, `unlisted`, `private`). Return a URL.
2. **Read.** `GET /{key}` renders the paste with syntax highlighting; `GET /raw/{key}` returns plain text.
3. **Expiry.** Options: 10 minutes, 1 hour, 1 day, 1 week, 1 month, never. Also **burn after reading**: the paste is deleted after its first successful read.
4. **Accounts (optional).** Signed-in users can list and delete their pastes. Anonymous creation is allowed with tighter limits.
5. **Private pastes** are visible only to the owner.

### Non-functional requirements

1. Read p99 latency under 200 ms for pastes up to 100 KB.
2. Read availability of 99.95%; creation 99.9%.
3. Durability: no loss of unexpired pastes (target 11 nines, as object stores advertise).
4. Expired pastes must become unreadable within 1 minute of expiry, and physically deleted within 24 hours.
5. Burn-after-reading must be served to at most one reader, even under concurrent requests.

### Out of scope

Editing pastes in place, comments, full-text search across public pastes (see [Search, media and object storage](../lessons/13-search-media-and-object-storage.md) for indexing).

## Assumptions and estimates

Decimal units throughout.

### Numbered assumptions

1. 5 million new pastes per day.
2. Read to write ratio of 10:1 (pastes are shared with a few people, not millions).
3. Peak traffic is 4 times average.
4. Average paste content is 10 KB; 99th percentile is 500 KB; maximum is 10 MB.
5. Metadata per paste is 300 bytes including index overhead.
6. Expiry mix: 50% of pastes expire within 1 month, 50% are "never". Plan storage for the never-expire half over 5 years and ignore short-lived pastes, which reach a steady state of at most one month of data.
7. Metadata is stored with 3 replicas. Content goes to an object store whose durability (via replication or erasure coding) is included in its price.
8. Compression (gzip or zstd) shrinks text roughly 3:1; we store compressed and report both numbers.

### Request rates

- Average write QPS: `5,000,000 ÷ 86,400 s = 57.9 writes/s`.
- Peak write QPS: `57.9 × 4 = 231 writes/s`.
- Average read QPS: `57.9 × 10 = 579 reads/s`.
- Peak read QPS: `579 × 4 = 2,315 reads/s`.

### Storage

Never-expiring pastes:

- Per day: `2,500,000 pastes × 10 KB = 25 GB/day` uncompressed.
- Over 5 years: `25 GB × 365 × 5 = 45,625 GB ≈ 45.6 TB` uncompressed, `≈ 15.2 TB` compressed at 3:1.

Short-lived pastes (steady state, at most one month resident):

- `2,500,000 × 10 KB × 30 days = 750 GB` uncompressed, `250 GB` compressed.

Content total after 5 years: about `15.2 TB + 0.25 TB ≈ 15.5 TB` compressed in the object store.

Metadata for never-expiring pastes:

- `2,500,000 × 365 × 5 = 4.56 × 10^9 rows`.
- `4.56 × 10^9 × 300 bytes = 1.37 TB`, and `1.37 TB × 3 replicas = 4.1 TB`.

### Bandwidth

- Read egress average: `579 × 10 KB = 5.79 MB/s ≈ 46 Mbit/s`.
- Read egress peak: `2,315 × 10 KB = 23.2 MB/s ≈ 185 Mbit/s` (less if served compressed).
- Write ingress peak: `231 × 10 KB = 2.3 MB/s ≈ 18.5 Mbit/s`.

The 1% of pastes at 500 KB or more dominate tail latency and bandwidth, so the read path should stream content rather than buffer it.

### Key space

Use 8 random base62 characters (`62^8 ≈ 2.18 × 10^14`). With 4.56 billion long-lived pastes, the space is `0.002%` full. The extra character, compared with the URL shortener, makes unlisted pastes harder to guess, since "unlisted" is the only protection those pastes have.

## API

### Create

```http
POST /v1/pastes
Content-Type: application/json
Authorization: Bearer <token>          (optional)
Idempotency-Key: 0b7e1c2d-9f3a-4e8b-a1d2-55c6e7f80a91

{
  "content": "Traceback (most recent call last):\n  File \"app.py\", line 12 ...",
  "title": "worker crash 29 Nov",
  "language": "python",
  "visibility": "unlisted",
  "expiresIn": "1d",
  "burnAfterReading": false
}
```

```http
HTTP/1.1 201 Created

{
  "key": "Qm7xT2bK",
  "url": "https://paste.example/Qm7xT2bK",
  "rawUrl": "https://paste.example/raw/Qm7xT2bK",
  "deleteToken": "dt_5f9c0e7a2b",
  "expiresAt": "2026-11-30T10:20:00Z",
  "sizeBytes": 9812
}
```

`deleteToken` lets anonymous creators delete their paste later. Errors: `413 Payload Too Large` above 10 MB, `422` when the content scanner rejects it, `429` when over quota.

For content above 1 MB, the client uses a two-step upload so the API servers do not proxy large bodies:

```http
POST /v1/pastes/uploads     {"sizeBytes": 4200000, "language": "text"}
→ 200 {"key": "Hd82LpQe", "uploadUrl": "https://blob.example/...signed...", "expiresIn": 900}

PUT <uploadUrl>              (body: raw bytes, directly to object storage)

POST /v1/pastes/Hd82LpQe/complete
→ 201 {...same shape as above...}
```

### Read

```http
GET /raw/Qm7xT2bK
→ 200
Content-Type: text/plain; charset=utf-8
Cache-Control: public, max-age=86400, immutable
X-Content-Type-Options: nosniff
```

`GET /Qm7xT2bK` returns an HTML page that loads the raw content and highlights it in the browser. Missing keys return `404`; expired keys return `410`.

### Delete

```http
DELETE /v1/pastes/Qm7xT2bK
X-Delete-Token: dt_5f9c0e7a2b
→ 204
```

## Data model

### `paste_meta` (metadata store, partitioned by `key`)

| Column | Type | Notes |
| --- | --- | --- |
| `key` | `CHAR(8)` primary key | Random base62 |
| `owner_id` | `BIGINT NULL` | Null for anonymous |
| `title` | `VARCHAR(200)` | |
| `language` | `VARCHAR(32)` | Highlighting hint only |
| `visibility` | `SMALLINT` | public, unlisted, private |
| `blob_ref` | `VARCHAR(128)` | Object store key, e.g. `p/2026/11/29/Qm7xT2bK.zst`; null if inline |
| `inline_content` | `BLOB NULL` | Compressed content when under 4 KB |
| `size_bytes` | `INT` | Uncompressed size |
| `sha256` | `BINARY(32)` | Integrity and abuse matching |
| `created_at` | `TIMESTAMP` | |
| `expires_at` | `TIMESTAMP NULL` | Null means never |
| `burn_after_read` | `BOOLEAN` | |
| `state` | `SMALLINT` | active, consumed, deleted, blocked |
| `delete_token_hash` | `BINARY(32)` | Hash, never the token itself |

Access patterns:

1. Point read by `key` (every view).
2. Insert by `key` with uniqueness check.
3. List by `owner_id` ordered by `created_at` (secondary index).
4. Find rows where `expires_at < now()` for physical deletion (handled by store TTL or a time-bucketed index, see deep dive 2).

### Object store layout

Content objects are immutable. The key is `p/{yyyy}/{mm}/{dd}/{key}.zst`, which keeps date prefixes for lifecycle rules and analytics. A paste is never updated in place, so no object is overwritten, which makes CDN caching and consistency simple.

## High-level design

```mermaid
flowchart LR
    C[Client] --> CDN[CDN<br/>caches public raw content]
    CDN --> LB[Load balancer]
    LB --> API[Paste API<br/>stateless]
    API --> MC[(Metadata cache)]
    API --> MD[(Metadata DB<br/>sharded by key)]
    API --> OS[(Object store<br/>compressed content)]
    API --> SCAN[Content scanner<br/>malware, secrets, abuse]
    C -. large upload via signed URL .-> OS
    EXP[Expiry sweeper] --> MD
    EXP --> OS
    MD -. TTL / change events .-> EXP
```

Notice that large uploads bypass the API servers entirely and that the expiry sweeper is the only component that deletes content, which keeps deletion logic in one place.

### Critical path: reading a paste

```mermaid
sequenceDiagram
    participant U as Client
    participant E as CDN
    participant A as Paste API
    participant M as Metadata cache/DB
    participant O as Object store
    U->>E: GET /raw/Qm7xT2bK
    alt CDN hit (public, unexpired)
        E-->>U: 200 content
    else CDN miss
        E->>A: GET /raw/Qm7xT2bK
        A->>M: get meta(Qm7xT2bK)
        M-->>A: meta (state, expires_at, blob_ref)
        A->>A: check state, expiry, visibility
        alt inline content
            A-->>E: 200 content
        else blob
            A->>O: GET p/2026/11/29/Qm7xT2bK.zst
            O-->>A: stream bytes
            A-->>E: 200 stream, Cache-Control max-age = min(1 day, time to expiry)
        end
        E-->>U: 200
    end
```

Notice that the CDN TTL is capped by the paste's remaining lifetime, so a cached copy cannot outlive its expiry.

## Deep dives

### Deep dive 1: metadata and content in different stores

Why not store content in the database row? At 15.5 TB of content and 4.1 TB of replicated metadata, putting both in the database multiplies its size by roughly 4 and makes every backup, replica rebuild and shard move 4 times slower. Databases charge for IOPS and RAM; text that is written once and read a few times does not need either. Object stores (S3, GCS, Azure Blob) cost a fraction per gigabyte, scale request throughput per prefix automatically, and handle durability.

The cost of the split is two round trips on a read (metadata, then content) and a two-phase write that can leave orphans. The design handles each:

- **Inline small pastes.** About 40% of pastes compress to under 4 KB. Store those inline in `inline_content`. Reads for them are one database lookup, usually a cache hit.
- **Write order.** For blob pastes, upload the object first, then insert metadata with `state = active`. If the insert fails, the object is an orphan with no metadata. A daily job lists objects older than 24 hours without a matching row and deletes them. The reverse order (metadata first) would create rows pointing at missing objects, which readers would see as errors.
- **Integrity.** Store the SHA-256 of the uncompressed content. The reader can verify it, and identical abusive content can be blocked by hash.

### Deep dive 2: expiration that is correct and cheap

Two separate guarantees are needed: **logical expiry** (no one can read it after `expires_at`) and **physical deletion** (bytes are gone within 24 hours, which matters for privacy and cost).

**Logical expiry is checked on every read.** The API compares `expires_at` with the current time before returning content. This makes correctness independent of any background job. Caches respect it by capping TTL: the metadata cache entry TTL and the CDN `max-age` are both `min(default, expires_at - now)`. A paste expiring in 10 minutes gets `max-age=600` at most. If clocks across API servers differ by a few seconds, a paste might be readable a few seconds late, which the 1-minute requirement tolerates.

**Physical deletion has three options:**

| Option | How | Pros | Cons |
| --- | --- | --- | --- |
| Store-native TTL | DynamoDB TTL, Cassandra TTL, Redis `EXPIRE` | No code; scales with the store | Deletion timing is best-effort (DynamoDB documents deletion within a few days); still need to delete blobs |
| Object lifecycle rules | Prefix by expiry bucket, e.g. `exp/2026-11-30/...`, rule deletes after N days | Cheap, no listing | Requires knowing expiry at write time; rules are coarse (days) |
| Sweeper over time-bucketed index | Table `expiry_index(bucket_hour, key)`; a job reads the past hour's bucket and deletes metadata and blobs | Precise, auditable | You own the job and its failure modes |

The design uses a sweeper with an hourly bucket index, because it handles both stores in one place and its lag is measurable. Each hour bucket for 2.5 million short-lived pastes per day holds about `2,500,000 ÷ 24 = 104,000` keys, which one worker deletes in a few minutes at a few hundred deletes per second. The sweeper is idempotent: deleting an already-deleted object or row is a no-op, so retries are safe ([Asynchronous processing](../lessons/11-asynchronous-processing.md)). As defence in depth, object lifecycle rules delete anything under the short-lived prefix older than 32 days.

**Burn after reading** needs an atomic state transition, not a delete-after-send. Two concurrent readers must not both see the content. Use a conditional update:

```sql
UPDATE paste_meta
SET state = 'consumed'
WHERE key = 'Qm7xT2bK' AND state = 'active' AND burn_after_read = true;
-- rows affected = 1 -> this request wins and streams the content
-- rows affected = 0 -> return 404
```

Burn pastes are never cached by the CDN (`Cache-Control: no-store`) and never placed in the metadata cache. The content is deleted by the sweeper shortly after. A subtle issue: link-preview bots in chat apps fetch URLs automatically and would "burn" the paste before the human opens it. The fix is a confirmation page: `GET /{key}` shows "this paste will be destroyed, click to view", and only the `POST /{key}/reveal` that follows consumes it. Bots do not submit forms.

### Deep dive 3: caching, CDN and private pastes

Paste content is immutable, which is the best case for caching ([Caching](../lessons/08-caching.md)). Public and unlisted raw content can be cached at the CDN with `Cache-Control: public, max-age=<capped>, immutable`. Deletion or abuse takedown issues a CDN purge by URL; because takedowns are rare (hundreds per day), purge API quotas are not a concern.

What is the expected CDN hit ratio? Most pastes are read about 10 times by a handful of people in different places, so many reads miss at a given edge. A CDN with a regional shield tier improves this: misses at the edge go to a shield in the same region, which collapses repeats. Expect a modest 50 to 70% hit ratio overall, much higher for the rare paste that goes viral on a forum. Even at 50%, peak origin reads drop from 2,315 to about 1,160 per second.

Private pastes must not be cached publicly. They are served with `Cache-Control: private, no-store` after checking the owner's session. Unlisted pastes are a trade-off: they are protected only by the secrecy of the key, so caching them at the CDN is safe only if the CDN cache key includes the full path (it does) and the CDN does not expose listings (it does not). Search engines must not index them: send `X-Robots-Tag: noindex` on all non-public pastes.

Syntax highlighting is done in the browser with a client-side library. Server-side highlighting would cost CPU per read and produce HTML that cannot be cached as cheaply as raw text, while the browser has idle CPU.

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Content storage | Object store + inline under 4 KB | All in database | Database cost and operational weight grow 4x for data that needs no indexing |
| Content storage | Object store | Distributed file system (HDFS, Ceph FS) | More to operate; object store gives HTTP access and lifecycle rules |
| Key generation | 8 random base62 characters | Counter ranges | Unlisted pastes rely on unguessable keys, so sequential IDs are unsafe without permutation |
| Expiry | Read-time check + hourly sweeper | Store-native TTL only | Native TTL timing is best-effort and does not delete blobs |
| Upload path | Direct-to-object-store signed URL above 1 MB | Proxy through API | Proxying wastes API bandwidth and memory on large bodies |
| Highlighting | Client side | Server side | Client CPU is free; raw text caches better |

## Bottlenecks and failure modes

- **Object store latency spikes.** First-byte latency from object stores is typically tens of milliseconds but can spike. Inline storage for small pastes and the CDN shield hide most of it. Set a timeout (for example 2 s) and return `503` with `Retry-After` rather than holding connections.
- **Metadata hot partition.** A paste posted on a large forum receives thousands of reads per second for one key. The metadata cache and CDN absorb it; request coalescing prevents a stampede on cache expiry.
- **Orphaned blobs.** Created by failed metadata inserts. The daily orphan sweep bounds the waste to about one day of failures.
- **Sweeper falls behind.** Logical expiry is still enforced on read, so this is a cost and privacy issue, not a correctness issue. Alert when the oldest unprocessed bucket is older than 2 hours.
- **Large paste memory pressure.** Buffering a 10 MB paste per request across 100 concurrent requests is 1 GB of RAM. Stream from object store to client and cap concurrent large reads per server.
- **Region outage.** Metadata replicated across zones; the object store is regional with cross-region replication for never-expire pastes if the business requires regional disaster recovery ([Resilience and disaster recovery](../lessons/21-resilience-and-disaster-recovery.md)).

## Security and abuse

Pastebins are used to host stolen credentials, malware payloads fetched by scripts, and command-and-control configs. Abuse controls are core features. See [Security fundamentals](../lessons/14-security-fundamentals.md).

1. **Never render user content as HTML on the main origin.** Serve raw content as `text/plain; charset=utf-8` with `X-Content-Type-Options: nosniff`, and serve it from a separate domain (for example `pasteusercontent.example`) so that any rendering bug cannot read cookies on the main site. The highlighted view inserts text with safe DOM APIs, not `innerHTML`.
2. **Content Security Policy** on the HTML viewer that blocks inline scripts.
3. **Scanning on create.** Match against known-malware hashes, detect leaked secrets (cloud keys, private keys) with pattern matchers, and flag mass credential dumps. Leaked-secret matches can be reported to the issuing provider through their secret-scanning partner programmes.
4. **Rate limits.** Anonymous: for example 10 pastes per hour per IP and 1 MB per paste. Accounts: higher limits. See [Rate limiter](03-rate-limiter.md).
5. **Raw endpoint abuse.** Malware often fetches `/raw/{key}` from scripts. Monitor raw fetches with non-browser user agents at high rates and block hashes once confirmed.
6. **End-to-end encrypted mode.** The client encrypts content with a random key and puts the key in the URL fragment (`#k=...`). Browsers do not send the fragment to the server (RFC 3986 defines it as client-side), so the server stores only ciphertext. This defeats server-side scanning, so it is a policy decision: offer it to signed-in users with stricter quotas.
7. **Delete tokens** are random 128-bit values, stored as hashes, compared in constant time.

## Operations and cost

### SLOs and metrics

| SLI | SLO |
| --- | --- |
| Read availability | 99.95% per 30 days |
| Read latency p99 (pastes up to 100 KB, origin) | under 200 ms |
| Creation availability | 99.9% |
| Expiry correctness | 0 reads served after `expires_at + 60 s` (checked by sampling logs) |
| Deletion lag | 99% of expired pastes physically deleted within 24 h |

Metrics: read and write QPS, CDN hit ratio, object store first-byte latency, metadata cache hit ratio, sweeper backlog age, orphan count per day, scanner rejection rate, takedowns per day.

Alerts: read error rate above 0.1% for 5 minutes; sweeper backlog older than 2 hours; scanner unavailable (creation fails closed for anonymous users, fails open with later re-scan for trusted accounts).

### Cost drivers

1. **Object storage** at about 15.5 TB compressed after 5 years is modest. Moving pastes older than 90 days to an infrequent-access tier cuts per-GB cost roughly in half, at a higher per-request price; good for long-tail pastes.
2. **Egress** of about 185 Mbit/s at peak; CDN egress pricing dominates the bill and is reduced by compression (serve `Content-Encoding: gzip` or `zstd` where supported).
3. **Requests to the object store** (priced per thousand GETs and PUTs). Inline small pastes avoid about 40% of them.
4. **Scanning compute**, which grows with paste volume and is the main reason to cap anonymous paste size.

## Evolution

**At 10x (50 million pastes per day, about 23,000 peak reads per second).** Long-lived content grows to about 152 TB compressed over 5 years; metadata to 41 TB replicated. Shard the metadata database further (the random key partitions evenly). Run several sweeper workers, each owning a subset of hour buckets. The scanner becomes a queue-backed fleet so creation returns quickly and blocks content asynchronously within seconds.

**At 100x (500 million pastes per day).** At this volume many pastes are machine-generated (CI logs, bot output). Offer a separate tier with shorter default retention, and deduplicate identical content by hash: store one object per `sha256` with a reference count, so the thousandth copy of the same log costs only a metadata row. Reference counting needs care: increment on create and decrement in the sweeper, and delete the blob only when the count reaches zero, done in a transaction or with an append-only reference log. Serve reads from multiple regions with a regional cache and cross-region replicated object storage ([Multi-region architecture](../lessons/22-multi-region-architecture.md)).

## Interview-style questions

1. Why store paste content in an object store instead of the database, and when would you break that rule?
<details><summary>Answer</summary>

Content is large, immutable and rarely queried by anything other than its key, so database RAM, IOPS and replication are wasted on it. Object stores are cheaper per GB, scale throughput automatically, and provide durability. Break the rule for small pastes (under about 4 KB compressed): storing them inline saves a second round trip and a per-request object store charge.

</details>

2. How do you make sure a paste set to expire in 10 minutes is not served after 10 minutes, even if it is cached?
<details><summary>Answer</summary>

Check `expires_at` on every origin read, and cap every cache TTL (metadata cache, CDN `max-age`) at the remaining lifetime. Physical deletion can lag; correctness does not depend on it.

</details>

3. Two people open a burn-after-reading paste at the same moment. What happens?
<details><summary>Answer</summary>

Both requests run a conditional update from `active` to `consumed`. The database applies one; its request sees one affected row and streams the content. The other sees zero rows and gets `404`. The paste is never cached, so no cache can serve a second copy.

</details>

4. Why upload large pastes directly to the object store with a signed URL?
<details><summary>Answer</summary>

It keeps large request bodies off the API fleet, which would otherwise spend memory and bandwidth proxying bytes. The signed URL is scoped to one object key, one HTTP method and a short lifetime, so it grants no other access. The client calls a `complete` endpoint afterwards so the service can verify size and hash and create the metadata row.

</details>

5. What is the security risk of rendering pastes on the same domain as the login page?
<details><summary>Answer</summary>

If any rendering path interprets content as HTML (a content-type sniffing bug, a highlighting library using `innerHTML`), attacker-supplied script runs with the site's origin and can read session cookies or act as the user. Serving raw content as `text/plain` with `nosniff` from a separate cookieless domain contains the damage.

</details>

## Further reading

- [Amazon S3: managing the lifecycle of objects](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html) — how prefix-based expiration and storage-class transitions work.
- [Amazon S3: uploading objects with presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/PresignedUrlUploadObject.html) — the direct-upload pattern used for large pastes.
- [Amazon DynamoDB: Time to Live](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html) — native TTL semantics and why deletion timing is best-effort.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) — `max-age`, `no-store`, `private` and how shared caches apply them.
- [RFC 8246: HTTP Immutable Responses](https://www.rfc-editor.org/rfc/rfc8246) — the `immutable` cache directive.
- [RFC 3986: URI Generic Syntax, section 3.5 (Fragment)](https://www.rfc-editor.org/rfc/rfc3986#section-3.5) — why fragment-held keys never reach the server.
- [OWASP Cross Site Scripting Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) — safe rendering of untrusted content.
- [PrivateBin](https://github.com/PrivateBin/PrivateBin) — an open-source pastebin that implements client-side encryption with keys in the fragment.
