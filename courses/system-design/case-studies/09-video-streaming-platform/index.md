---
title: "Design a video streaming platform"
slug: "09-video-streaming-platform"
number: 9
level: "advanced"
summary: "Upload, transcode, package and deliver on-demand video to millions of concurrent viewers, and keep the CDN bill under control."
afterLesson: "15-blob-storage-search-and-specialized-stores"
estimatedMinutes: 60
status: "review"
sources:
  - title: "RFC 8216: HTTP Live Streaming"
    url: "https://www.rfc-editor.org/rfc/rfc8216"
  - title: "HLS authoring specification for Apple devices"
    url: "https://developer.apple.com/documentation/http-live-streaming/hls-authoring-specification-for-apple-devices"
  - title: "DASH Industry Forum guidelines"
    url: "https://dashif.org/guidelines/"
  - title: "Per-title encode optimization (Netflix Technology Blog)"
    url: "https://netflixtechblog.com/per-title-encode-optimization-7e99442b62a2"
  - title: "Uploading and copying objects using multipart upload (Amazon S3 docs)"
    url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html"
  - title: "tus resumable upload protocol"
    url: "https://tus.io/protocols/resumable-upload"
---

## The problem

A creator uploads a 12-minute, 4 GB video from a phone on a train. The connection drops twice. Twenty minutes later the video must play on a smart TV in 4K, on a laptop over hotel Wi-Fi, and on a phone with one bar of 4G, and it must start in under two seconds for all of them. Multiply that by hundreds of thousands of uploads a day and millions of simultaneous viewers, and you have the system we are designing.

Video is different from most systems in this course in one way that shapes every decision: **the bytes dominate**. The metadata (titles, owners, view counts) is a normal web application. The video bytes are thousands of times larger, they are written once and read millions of times, and the cost of moving them across the internet is usually the largest line in the budget. So this design review spends most of its time on three pipelines:

1. **Ingest**: get a large file from an unreliable client into durable storage.
2. **Processing**: turn one source file into many encoded, segmented renditions.
3. **Delivery**: serve those segments from caches close to viewers, cheaply.

This case study builds on [blob storage and media pipelines](../../lessons/15-blob-storage-search-and-specialized-stores/index.md), [caching](../../lessons/13-caching/index.md), [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) and [capacity and cost modelling](../../lessons/28-capacity-and-cost-modeling/index.md).

## Requirements

Start the review by pinning scope. "Design YouTube" is too big for 45 minutes, so agree on a slice.

### Functional

- Creators upload videos up to 4 hours and 50 GB. Uploads must resume after a network failure.
- The platform transcodes each upload into multiple resolutions and bitrates and makes it playable.
- Viewers play videos on web, mobile and TV with adaptive bitrate: quality adjusts to the network.
- Viewers can seek, and resume where they stopped on another device.
- Creators see processing status, and basic view counts.

**Out of scope** for this session: live streaming, recommendations, comments, search, monetisation, DRM licence servers (we mention where they plug in).

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Playback start | p95 under 2 s | Viewers abandon slow starts. |
| Rebuffering | under 1% of watch time | Stalls hurt more than lower quality. |
| Availability of playback | 99.95% | Playback is the product. |
| Upload durability | no acknowledged upload lost | Creators do not re-upload. |
| Time to playable | p50 under 5 min for a 10-minute video | Creators expect quick feedback. |
| Cost | delivery cost per viewing hour tracked and reduced | Egress dominates spend. |

Note the asymmetry. Playback needs high availability and low latency. Processing can be slow and retry freely, as long as it eventually finishes. That asymmetry lets us make processing asynchronous and keep it out of the playback path.

## Estimates

All numbers are illustrative assumptions for a large but not planet-scale platform. State them out loud in an interview; the method matters more than the values.

### Viewing and egress

- 50 million daily active viewers, 45 minutes of watching each per day.
- Average delivered bitrate 3 Mbit/s (a mix of phones at 1 Mbit/s and TVs at 8+ Mbit/s).

Daily watch time: 50 M × 45 min = 2.25 billion minutes = 135 billion seconds.

Daily egress: 135 × 10^9 s × 3 × 10^6 bit/s = 4.05 × 10^17 bits ≈ **50.6 PB per day**.

Average concurrent viewers: 2.25 B min ÷ 1,440 min/day ≈ 1.56 M. Assume an evening peak 2.5× the average: **≈ 3.9 M concurrent viewers**, and peak egress of 3.9 M × 3 Mbit/s ≈ **11.7 Tbit/s**.

Segment requests: with 4-second segments, each player fetches about one segment every 4 s, so peak load is 3.9 M ÷ 4 ≈ **975,000 segment requests per second**. No single origin serves that. A CDN does.

### Uploads, storage and compute

- 200,000 uploads per day, average 8 minutes, source bitrate around 10 Mbit/s.
- Source size: 10 Mbit/s × 480 s = 4.8 Gbit = 600 MB per video, so 200 K × 600 MB = **120 TB/day of originals**.
- Encoded ladder (next section) sums to about 10.9 Mbit/s per video across all renditions, so each minute of content costs 10.9 × 60 ÷ 8 ≈ 82 MB of renditions. 200 K × 8 min = 1.6 M minutes/day × 82 MB ≈ **131 TB/day of renditions**.
- Total new storage ≈ 250 TB/day, about 90 PB per year before tiering. Storage policy (deleting or cold-tiering originals and unpopular renditions) is a real design decision, not housekeeping.

Transcoding compute, illustratively: assume a full H.264 ladder costs about 6 CPU-core-seconds per second of content with a software encoder at a medium preset. Then 1.6 M min × 60 s × 6 = 576 M core-seconds per day ≈ 160,000 core-hours/day, or about **6,700 cores busy around the clock**. Newer codecs such as AV1 cost several times more compute per output second, which is why we will not encode everything in AV1.

### The CDN bill

Use a hypothetical committed-volume CDN price of $0.005 per GB (real contracts vary widely; list prices are often higher).

- 50.6 PB/day = 50.6 M GB/day × $0.005 = **≈ $253,000 per day ≈ $7.6 M per month**.
- A 20% reduction in average bitrate at equal perceived quality saves about $1.5 M per month.
- Cost per viewing hour: 3 Mbit/s × 3,600 s ÷ 8 = 1.35 GB per hour × $0.005 ≈ **$0.0068 per viewing hour**.

This last number is the one product and finance teams understand. Every encoding and caching choice later in this review can be translated back into it.

## API

The API separates the control plane (small JSON calls to our servers) from the data plane (large byte transfers that go directly to object storage or the CDN). Our application servers never proxy video bytes.

```http
POST /v1/uploads
Content-Type: application/json
Idempotency-Key: 7f9c...

{ "filename": "trip.mp4", "sizeBytes": 4294967296, "contentType": "video/mp4",
  "sha256": "e3b0...", "title": "Train trip" }

201 Created
{ "uploadId": "up_123", "videoId": "v_456", "partSizeBytes": 16777216,
  "parts": [ { "partNumber": 1, "url": "https://upload.example.net/...signed..." } ],
  "expiresAt": "2026-12-01T10:00:00Z" }
```

- `PUT <signed part url>`: the client uploads each 16 MB part directly to object storage and keeps the returned ETag.
- `GET /v1/uploads/{uploadId}`: lists parts already received, so a client can resume after a crash.
- `POST /v1/uploads/{uploadId}/complete` with the part list: assembles the object and enqueues processing. Returns `202 Accepted`.
- `GET /v1/videos/{videoId}`: metadata and status (`uploading`, `processing`, `ready`, `failed`, `blocked`).
- `GET /v1/videos/{videoId}/playback`: returns a short-lived signed manifest URL and the list of available codecs, chosen from the device's declared capabilities.
- `PUT /v1/me/progress/{videoId}` with `{ "positionSec": 312 }`: resume point, sent every 10 to 30 s and on pause.
- `POST /v1/events` (batched): playback quality beacons such as startup time, rebuffers and bitrate switches.

The signed playback URL lets the CDN authorise segment requests without calling our servers. The token encodes the video, an expiry and optionally a client IP range, and the CDN edge verifies its signature.

## Data model

| Store | Entity | Key | Notes |
|---|---|---|---|
| Relational DB | `videos` | `video_id` | owner, title, duration, status, created_at, source object key |
| Relational DB | `upload_sessions` | `upload_id` | video_id, object key, part size, expires_at, state |
| Relational DB | `renditions` | `(video_id, codec, height)` | bitrate, segment duration, playlist object key |
| Relational DB | `jobs` | `job_id` | video_id, stage, chunk index, state, attempts, lease_until |
| Object storage | source and segments | `src/{video_id}`, `vod/{video_id}/{codec}/{height}/{n}.m4s` | immutable once written |
| Wide-column store | `watch_progress` | `(user_id, video_id)` | last position, updated_at; high write rate |
| Stream + OLAP | playback events | time-partitioned | aggregates views and QoE metrics |

Two things to notice. First, segment objects are **immutable**: a segment is never rewritten in place. If we re-encode, we write a new version path and publish a new manifest. Immutability is what lets the CDN cache segments for a year with no invalidation. Second, `watch_progress` has a very different access pattern from `videos`: 3.9 M concurrent viewers writing every 20 s is about 195,000 writes/s of tiny rows keyed by user, so it belongs in a store built for high write throughput, partitioned by `user_id` (see [partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md)).

The video lifecycle is a state machine. Making it explicit prevents the classic bug where a retry of a finished job flips a ready video back to processing.

```mermaid
stateDiagram-v2
    [*] --> Uploading
    Uploading --> Uploaded: complete called
    Uploading --> Abandoned: session expired
    Uploaded --> Processing: job enqueued
    Processing --> Ready: all required renditions done
    Processing --> Failed: retries exhausted
    Processing --> Blocked: moderation rejects
    Ready --> Blocked: later takedown
    Failed --> Processing: manual retry
    Ready --> [*]
```

Each transition is a conditional update, for example `UPDATE videos SET status='ready' WHERE video_id=$1 AND status='processing'`. A duplicate or late message that finds the wrong current state changes nothing.

## High-level design

```mermaid
flowchart LR
    C["Creator app"] -->|"control calls"| API["API service"]
    C -->|"multipart PUT"| OS["Object storage"]
    API --> DB[("Metadata DB")]
    API --> Q["Job queue"]
    Q --> TC["Transcode workers"]
    TC --> OS
    TC --> PK["Packager"]
    PK --> OS
    V["Viewer player"] -->|"manifest and segments"| CDN["CDN edges"]
    CDN -->|"miss"| SH["Origin shield"]
    SH --> OS
    V -->|"playback URL"| API
```

Read the diagram as two separate paths that only meet at object storage. On the left, creators talk to the API for small control calls and push bytes straight to object storage. Processing is fully asynchronous behind a queue. On the right, viewers ask the API once for a signed playback URL, and then every byte comes from the CDN. The API is not in the per-segment path at all, which is how a few hundred API servers can support millions of concurrent viewers.

```anim
{
  "type": "sequence",
  "title": "Starting playback",
  "participants": [
    "Player",
    "API",
    "CDN edge",
    "Origin shield",
    "Object storage"
  ],
  "messages": [
    {
      "from": "Player",
      "to": "API",
      "label": "GET playback URL",
      "caption": "The player asks the API once for a signed playback URL."
    },
    {
      "from": "API",
      "to": "Player",
      "label": "signed manifest URL",
      "caption": "The API answers and then leaves the per-segment path."
    },
    {
      "from": "Player",
      "to": "CDN edge",
      "label": "GET manifest",
      "caption": "The player fetches the manifest from the nearest edge."
    },
    {
      "from": "Player",
      "to": "CDN edge",
      "label": "GET 4 s segment",
      "caption": "It then fetches one 4-second segment about every 4 seconds."
    },
    {
      "from": "CDN edge",
      "to": "Origin shield",
      "label": "miss: fetch segment",
      "caption": "On a miss, the edge asks the origin shield, not object storage."
    },
    {
      "from": "Origin shield",
      "to": "Object storage",
      "label": "read segment once",
      "caption": "The shield reads object storage once for every edge behind it."
    },
    {
      "from": "CDN edge",
      "to": "Player",
      "label": "segment, now cached",
      "caption": "The edge keeps the immutable segment for every later viewer."
    }
  ]
}
```

Notice that the API sees one request per playback, while the CDN takes every segment request, about 975,000 per second at peak.

The request flow for a single upload:

```mermaid
sequenceDiagram
    participant App as Creator app
    participant API as API service
    participant OS as Object storage
    participant Q as Job queue
    participant W as Workers
    App->>API: POST /uploads with Idempotency-Key
    API->>OS: create multipart upload
    API-->>App: uploadId and signed part URLs
    loop each 16 MB part
        App->>OS: PUT part with Content-MD5
        OS-->>App: ETag
    end
    App->>API: POST /uploads/id/complete
    API->>OS: complete multipart upload
    API->>Q: enqueue probe job for videoId
    API-->>App: 202 Accepted, status processing
    Q->>W: probe, split, encode, package
    W->>API: mark ready
```

## Deep dives

### Deep dive 1: resumable upload

A 4 GB upload over a mobile network will fail at some point. Restarting from zero is unacceptable, so the upload is split into independently retried parts.

- **Part size.** Object stores impose limits; for example, Amazon S3 multipart upload allows up to 10,000 parts, each 5 MiB to 5 GiB except the last (checked November 2026). With 16 MB parts, 10,000 parts covers 160 GB, comfortably above our 50 GB limit. Smaller parts lose less work per failure but cost more requests.
- **Parallelism.** The client uploads 3 to 4 parts concurrently. On a fast link this fills the pipe; on a slow link it barely matters.
- **Integrity.** Each part carries a checksum (`Content-MD5` or a SHA-256 header). The object store rejects a corrupted part, and the client retries just that part.
- **Resume.** After a crash the client calls `GET /v1/uploads/{id}`, gets the list of received parts, and uploads only the missing ones. The session expires after, say, 7 days, and a lifecycle rule aborts incomplete multipart uploads so orphaned parts do not accumulate storage cost.
- **Idempotent create.** The `Idempotency-Key` on `POST /uploads` means a retried create returns the same `uploadId` instead of making a second video.
- **Dedupe.** The client-provided whole-file hash lets us detect exact re-uploads. It is a hint for saving work, not a security check, since the client computes it.

If you cannot use an object store's native multipart API, the open tus protocol defines the same idea over plain HTTP: the client asks the server for the current offset and continues with a `PATCH` from there.

### Deep dive 2: the transcoding pipeline

The source file is useless for streaming: it may be 4K at 40 Mbit/s in a codec many devices cannot decode. We produce a **bitrate ladder**: the same content at several resolution and bitrate pairs, so the player can pick the best rung the network can sustain.

An illustrative H.264 ladder for 16:9 content:

| Rung | Resolution | Video bitrate | Typical client |
|---|---|---|---|
| 1 | 1920×1080 | 5.0 Mbit/s | TV, desktop on good broadband |
| 2 | 1280×720 | 3.0 Mbit/s | laptop, good phone network |
| 3 | 854×480 | 1.5 Mbit/s | average mobile |
| 4 | 640×360 | 0.8 Mbit/s | congested mobile |
| 5 | 426×240 | 0.4 Mbit/s | very poor network |
| 6 | 256×144 | 0.2 Mbit/s | last resort, keeps audio going |

The sum is 10.9 Mbit/s, the figure used in our storage estimate. Audio is encoded once or twice (for example AAC at 64 and 128 kbit/s) and shared by all video rungs.

**Fixed versus per-title ladders.** A fixed ladder wastes bits: a static slideshow looks perfect at 1080p and 1 Mbit/s, while a fast sports clip needs much more. A per-title (or per-shot) approach encodes trial points, measures quality with a perceptual metric such as VMAF, and picks the rungs on the quality-versus-bitrate curve for that specific content. Netflix's public write-up of per-title encoding describes this approach. It costs extra analysis compute but reduces bitrate for most content, and our cost math shows why that pays: bytes served millions of times are worth optimising once.

**Parallelise by chunk.** Encoding a 2-hour film on one machine takes hours. Instead the pipeline is a small DAG:

```mermaid
flowchart TD
    P["Probe: codec, duration, faults"] --> S["Split at keyframes into 60 s chunks"]
    S --> E1["Encode chunk 1, all rungs"]
    S --> E2["Encode chunk 2, all rungs"]
    S --> EN["Encode chunk N, all rungs"]
    E1 --> J["Join and verify"]
    E2 --> J
    EN --> J
    J --> PK["Package HLS and DASH"]
    PK --> QC["Quality check"]
    QC --> R["Publish manifest, mark ready"]
```

Notice three properties that make this robust.

1. **Every task is idempotent.** A task writes to a deterministic object key such as `work/{video_id}/{rung}/chunk-0007.mp4`. Running it twice produces the same object, so the queue can deliver at least once (see [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md)).
2. **Leases, not locks.** A worker claims a task by setting `lease_until = now() + 10 min` with a conditional update. If the worker dies, the lease expires and another worker picks the task up. Long encodes renew the lease periodically.
3. **Closed GOPs and aligned keyframes.** Each chunk must start with an independently decodable frame, and every rung must place keyframes at the same timestamps (for example every 2 s). That alignment is what lets the player switch rungs at segment boundaries without a glitch.

**Prioritise.** A short creator upload that people are waiting for should not queue behind a back-catalogue re-encode. Use separate queues or priority classes, and give the lowest rungs priority: publish the video as soon as 360p and 720p exist, then add higher rungs and newer codecs later.

**Codec strategy.** H.264 plays almost everywhere, so every video gets an H.264 ladder. HEVC and AV1 can cut bitrate substantially at equal quality but cost much more to encode and are not supported on every device. A common policy: encode AV1 only once a video crosses a view threshold, because the encoding cost is paid once while the egress saving is paid on every view. With our numbers, a video watched 10,000 hours at 3 Mbit/s moves 13.5 TB; a 30% saving is about 4 TB, worth $20 at $0.005/GB, which easily covers a few extra core-hours of encoding. A video watched for ten minutes in total does not.

### Deep dive 3: segmenting and packaging (HLS and DASH)

Players do not download one big file. Each rendition is cut into **segments** of a few seconds and described by a **manifest** (a playlist). The player downloads the manifest, measures throughput as it fetches segments, and chooses which rung to request next. This is adaptive bitrate streaming, and all the intelligence lives in the client.

There are two dominant formats:

- **HLS** (HTTP Live Streaming, RFC 8216): a multivariant playlist (`.m3u8`) lists the rungs; each rung has a media playlist listing its segments.
- **MPEG-DASH**: an XML manifest (MPD) describes adaptation sets and representations.

Historically HLS used MPEG-TS segments and DASH used fragmented MP4, so platforms stored everything twice. With **CMAF** (Common Media Application Format), both formats can reference the same fragmented MP4 segments. We store one set of segments and generate two small manifests, which halves segment storage and improves CDN hit ratio because both player types request the same objects.

A trimmed HLS multivariant playlist:

```text
#EXTM3U
#EXT-X-VERSION:7
#EXT-X-INDEPENDENT-SEGMENTS
#EXT-X-STREAM-INF:BANDWIDTH=5400000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"
h264/1080/playlist.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3300000,RESOLUTION=1280x720,CODECS="avc1.64001f,mp4a.40.2"
h264/720/playlist.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360,CODECS="avc1.4d401e,mp4a.40.2"
h264/360/playlist.m3u8
```

**Segment duration is a real trade-off.**

| Segment length | Gains | Costs |
|---|---|---|
| 2 s | fast start, fast adaptation, needed for low-latency live | 2× the requests of 4 s, slightly worse compression (more keyframes) |
| 4 to 6 s | good balance for on-demand; Apple's authoring spec recommends 6 s targets | slower reaction to bandwidth drops |
| 10 s | fewest requests | slow start, coarse seeking, big loss when a segment fails |

For on-demand video we choose about 4 s segments with 2 s keyframe intervals. At 3.9 M concurrent viewers, moving from 4 s to 2 s segments would double edge requests to almost 2 M/s for little viewer benefit.

**Startup time.** The player's first seconds decide the "start under 2 s" goal. Tactics: return the manifest URL inside the video page response to save a round trip, start on a low rung and climb, keep the first segment small, and make sure manifests and first segments of popular videos are already at the edge.

**Packaging on the fly.** Instead of storing manifests and segments for every format, some platforms store one mezzanine per rung and package segments on request at the origin (just-in-time packaging). It saves storage and makes adding formats easy, but adds origin compute and latency on cache misses. Because our CDN absorbs most traffic, either works; we start with static packaging because it is simpler to reason about.

DRM, when required, plugs in at packaging: segments are encrypted (CENC), and the player fetches a licence from a separate licence service. It does not change the delivery architecture.

### Deep dive 4: CDN delivery and cost math

Video popularity is extremely skewed: a small fraction of titles get most views, and a long tail of videos is watched rarely. That skew is why caching works so well here and also why it is never perfect.

```mermaid
flowchart LR
    V["Viewers"] --> E1["Edge PoP A"]
    V --> E2["Edge PoP B"]
    V --> E3["Edge PoP C"]
    E1 --> R1["Regional tier"]
    E2 --> R1
    E3 --> R1
    R1 --> SH["Origin shield"]
    SH --> OS["Object storage"]
```

A tiered cache means each segment is fetched from object storage once per shield, not once per edge. Without a shield, 300 edge locations missing on a newly popular video would each go to origin: 300 origin reads per segment instead of one.

**Hit ratio math.** At 50.6 PB/day of viewer egress:

| Edge hit ratio (by bytes) | Origin egress per day | Origin egress per second (avg) |
|---|---|---|
| 90% | 5.06 PB | ≈ 470 Gbit/s |
| 95% | 2.53 PB | ≈ 234 Gbit/s |
| 99% | 0.51 PB | ≈ 47 Gbit/s |

```anim
{
  "type": "bars",
  "title": "Origin egress as the edge hit ratio rises",
  "unit": "Gbit/s",
  "frames": [
    {
      "bars": [
        {
          "label": "90% hit",
          "value": 470
        }
      ],
      "caption": "At a 90% byte hit ratio, origin serves 5.06 PB per day, about 470 Gbit/s."
    },
    {
      "bars": [
        {
          "label": "90% hit",
          "value": 470
        },
        {
          "label": "95% hit",
          "value": 234
        }
      ],
      "caption": "At 95%, origin egress halves to about 234 Gbit/s."
    },
    {
      "bars": [
        {
          "label": "90% hit",
          "value": 470
        },
        {
          "label": "95% hit",
          "value": 234
        },
        {
          "label": "99% hit",
          "value": 47
        }
      ],
      "highlight": [
        "99% hit"
      ],
      "caption": "At 99%, origin egress falls to about 47 Gbit/s, a 5 times cut from 95%."
    }
  ]
}
```

Notice that a few points of hit ratio near the top remove most of the origin load, because only the misses reach origin.

Going from 95% to 99% cuts origin traffic 5×. Long-tail videos are the misses; tactics to push the ratio up:

- **Immutable segments with long TTLs** (`Cache-Control: public, max-age=31536000, immutable`). Manifests for on-demand video are also immutable per version.
- **Consistent cache keys.** Strip the signed token from the cache key so every viewer's request maps to the same object, while the edge still validates the token.
- **Request collapsing.** When 10,000 viewers request a new segment at once, the edge sends one request upstream and holds the rest.
- **Prefetch and pre-position.** For a scheduled premiere, push the first minutes of every rung to edges before release.
- **Embed caches in ISP networks.** At very large scale, platforms place their own cache appliances inside ISPs, which turns paid transit into local traffic. This is an evolution step, not a starting point.

**Cost levers, in order of impact.**

1. **Bitrate efficiency.** Per-title ladders and better codecs reduce every byte served. A 20% saving is $1.5 M per month in our model.
2. **Capping by screen.** A phone does not need 1080p at 5 Mbit/s. Capping the ladder by device screen size can cut mobile egress noticeably with no visible loss.
3. **Hit ratio.** Reduces origin egress and storage request cost, and improves startup time.
4. **Multi-CDN commit pricing.** Splitting traffic across CDNs with a steering layer improves negotiating power and resilience, at the cost of a steering system and more cache misses per CDN.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Upload part fails mid-transfer | client error on one PUT | retry the part with backoff; resume via part listing |
| Transcode worker dies mid-chunk | task stuck | lease expires; another worker retries; deterministic output keys |
| Poison input (corrupt file, odd codec) | the same task fails forever | cap attempts, move to a dead-letter queue, mark video `failed` with a reason |
| Thundering herd on a viral video | origin spike, slow starts | origin shield, request collapsing, pre-positioning |
| CDN regional outage | rebuffering in one geography | multi-CDN steering; player falls back to an alternate base URL from the manifest |
| Token signing key leak | hotlinking, stolen bandwidth | short token lifetimes, key rotation with overlap, per-path tokens |
| Progress write storm | progress store overload | client-side debounce, batch writes, drop updates under load (progress is best-effort) |
| Transcode backlog after a spike | time-to-playable grows | autoscale workers on queue depth; prioritise low rungs and short videos |

The most expensive failure is a slow one: a ladder bug that silently encodes at twice the intended bitrate doubles the CDN bill without anyone noticing. Monitor **delivered bytes per viewing hour** per rung and per device class, and alert on drift.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Fixed ladder | simple, predictable compute | wastes bits on easy content | early stage, small catalogue |
| Per-title ladder | 20%+ bitrate savings on many titles (content-dependent) | analysis compute, more complex pipeline | egress is a major cost |
| H.264 only | universal playback | highest bitrate per quality | small scale, device coverage matters most |
| Add AV1 for popular titles | big egress savings where it counts | expensive encodes, device fragmentation | high views per title |
| Static packaging | simple, cacheable, no origin compute | storage per format | default choice |
| Just-in-time packaging | one mezzanine, easy new formats | origin compute on every miss | many formats or DRM schemes |
| Single CDN | simple operations | vendor lock-in, single failure domain | under a few Tbit/s |
| Multi-CDN or own edge | price leverage, resilience | steering, monitoring, contracts or hardware | very large egress |

The biggest alternative to discuss is **whether to build the pipeline at all**. Managed video platforms handle upload, encoding and delivery for a per-minute price. Below a certain scale they are cheaper than a team. The design above is what you build when delivery cost per viewing hour, or control over quality, becomes a competitive concern.

## Evolution

**At 10× (about 39 M concurrent viewers, 117 Tbit/s peak).** Egress dominates everything. Move to multi-CDN with real-time steering based on player quality beacons. Start placing cache appliances inside large ISPs. Expand AV1 coverage as device support grows. Shard the metadata DB by `video_id`, and run origin storage in multiple regions with the shield tier per region. The transcoding fleet becomes a scheduler problem: use spare capacity and preemptible machines for back-catalogue work, since chunked idempotent tasks tolerate preemption.

**At 100×.** You are now a network operator. Own edge hardware in ISPs carries most traffic, and content placement becomes a nightly optimisation: predict tomorrow's demand per region and fill caches off-peak. Encoding becomes per-shot and per-device, because a 1% bitrate improvement is worth an engineering team. Live streaming, if added, reuses packaging and CDN but needs 1 to 2 s segments or partial segments, a different origin, and much tighter latency budgets.

What does not change: the separation of control plane and data plane, immutable segments, and idempotent processing tasks.

## Interview walkthrough

A 45-minute plan, following the [design review framework](../../lessons/29-the-design-review-framework/index.md).

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | On-demand only; upload, transcode, adaptive playback, resume. Ask about scale, devices, live, DRM. State playback availability over processing latency. |
| 5 to 10 min | Estimate | 50 M DAU × 45 min × 3 Mbit/s ≈ 50 PB/day; 3.9 M peak concurrent; ~1 M segment req/s; CDN cost per viewing hour. Conclude: "the CDN is the system". |
| 10 to 15 min | API | Control plane versus data plane. Upload session with signed part URLs; playback endpoint returns a signed manifest URL. |
| 15 to 20 min | Data | `videos` state machine, `jobs` with leases, immutable segment keys, separate high-write progress store. |
| 20 to 28 min | High-level | Draw the two paths meeting at object storage. Walk one upload and one playback end to end. |
| 28 to 40 min | Deep dives | Pick two the interviewer cares about: transcoding DAG and ladder, or HLS/DASH segments, or CDN tiering and cost. Use numbers. |
| 40 to 45 min | Wrap-up | Failure modes (poison files, viral spikes, CDN outage), the cost metric you would watch, and what changes at 10×. |

Likely follow-up questions:

- **"How does the player decide the bitrate?"** It measures download throughput and buffer level, and picks the highest rung it can sustain with headroom. Buffer-based algorithms avoid oscillation. The server only publishes the options.
- **"How do you make a video playable faster?"** Chunk-parallel encoding, encode the low rungs first, publish when the minimum ladder exists, prioritise short uploads.
- **"Why not stream from the API servers?"** Bytes would flow through expensive compute, you lose CDN caching, and each server would need tens of Gbit/s of bandwidth. Signed URLs let the CDN authorise without us.

## Further reading

- [RFC 8216: HTTP Live Streaming](https://www.rfc-editor.org/rfc/rfc8216): the HLS playlist and segment format, including how variant streams are described.
- [HLS authoring specification for Apple devices](https://developer.apple.com/documentation/http-live-streaming/hls-authoring-specification-for-apple-devices): concrete guidance on segment durations, keyframes and ladders.
- [DASH Industry Forum guidelines](https://dashif.org/guidelines/): interoperability guidelines for MPEG-DASH, including CMAF-based delivery.
- [Per-title encode optimization](https://netflixtechblog.com/per-title-encode-optimization-7e99442b62a2): one company's account of choosing ladder rungs per title using quality measurements.
- [Amazon S3 multipart upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html): part limits and the create, upload, complete flow used in our upload design.
- [tus resumable upload protocol](https://tus.io/protocols/resumable-upload): an open protocol for resumable uploads over HTTP when you control the server.
