---
title: "Video Streaming"
slug: 08-video-streaming
order: 8
summary: "Design a video-on-demand platform that ingests uploads, transcodes them into an adaptive bitrate ladder, packages HLS and DASH, and delivers tens of terabits per second through a CDN with fast start and few rebuffers."
level: advanced
estimatedMinutes: 85
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 09-traffic-management-and-load-balancing, 11-asynchronous-processing, 13-search-media-and-object-storage]
tags: [video, transcoding, adaptive-bitrate, hls, dash, cdn]
lastReviewed: 2026-11-29
---

## Problem

A creator uploads a 10-minute 1080p video from a phone. Within minutes it should be playable worldwide: on a smart TV on fibre, on a phone on a congested train, and on a laptop on hotel Wi-Fi. Each viewer expects the video to start within about 2 seconds, never pause to buffer, and look as sharp as their connection allows.

Video turns the usual proportions of system design upside down. The metadata (titles, view counts) is tiny. The bytes are enormous: one hour of 1080p video at 5 Mbit/s is 2.25 GB, and millions of people watch at once. The two hard problems are **the processing pipeline**, which turns one upload into dozens of files encoded at different qualities, and **delivery**, which moves tens of terabits per second to viewers through content delivery networks while the player adapts quality to each viewer's bandwidth second by second. This case study covers video on demand (VOD). Live streaming reuses most of it with tighter latency budgets.

## Requirements

### Functional requirements

1. Creators upload videos up to 4 hours and 256 GB, resumably.
2. The platform transcodes each upload into multiple resolutions and bitrates and makes it playable on web, iOS, Android and TVs.
3. Viewers play videos with adaptive bitrate (ABR) streaming, seek, and choose quality manually.
4. Thumbnails, captions (WebVTT), and multiple audio tracks.
5. Video metadata: title, description, visibility (public, unlisted, private), view counts.
6. Watch progress ("continue watching") across devices.

### Non-functional requirements

1. Upload to first playable rendition: p95 under 5 minutes for a 10-minute video; full ladder within 30 minutes.
2. Playback start time (time to first frame) p90 under 2 seconds on broadband.
3. Rebuffering ratio (stall time ÷ watch time) under 0.5%.
4. Playback availability 99.99%; upload availability 99.9%.
5. No loss of uploaded originals.

### Out of scope

Recommendations, comments, monetisation and ad insertion, live streaming specifics, and DRM licence server internals (touched on in security).

## Assumptions and estimates

### Numbered assumptions

1. 200 million daily active viewers, each watching 60 minutes per day on average.
2. Peak concurrency is 2.5 times average concurrency (evening prime time).
3. Average delivered bitrate is 3 Mbit/s across all devices and networks.
4. 100,000 uploads per day, averaging 10 minutes, with source files at 20 Mbit/s on average.
5. The encoding ladder for a 1080p source (H.264): 240p at 0.3, 360p at 0.6, 480p at 1.2, 720p at 2.5, 1080p at 5 Mbit/s, total 9.6 Mbit/s. A second codec (AV1) for capable devices uses about 60% of the H.264 bitrate at similar quality. Audio is small (128 kbit/s) and ignored in the totals.
6. Segments are 4 seconds long.
7. Object storage uses erasure coding with 1.5x physical overhead.
8. Encoding cost: the full H.264 ladder takes 4 CPU core-minutes per minute of video; the AV1 ladder takes 20 core-minutes per minute of video.
9. Each viewer starts 10 videos per day.
10. CDN cache hit ratio for segments is 98%.

### Viewing and egress

- Watch seconds per day: `200,000,000 × 3,600 s = 7.2 × 10^11 s`.
- Average concurrent viewers: `7.2 × 10^11 ÷ 86,400 = 8,333,333`.
- Peak concurrent viewers: `8,333,333 × 2.5 ≈ 20,800,000`.
- Average egress: `8,333,333 × 3 Mbit/s = 25 Tbit/s`.
- Peak egress: `20,800,000 × 3 Mbit/s ≈ 62.5 Tbit/s`.
- Bytes delivered per day: `25 × 10^12 bit/s × 86,400 s ÷ 8 = 2.7 × 10^17 bytes = 270 PB/day`.
- Origin egress at 98% CDN hit ratio: `62.5 Tbit/s × 0.02 = 1.25 Tbit/s` at peak.

### Request rates

- Playback starts: `200,000,000 × 10 = 2,000,000,000 per day`; `23,148/s` average, `57,870/s` at 2.5x peak. Each start fetches metadata, a manifest and a playback token.
- Segment requests at peak: each viewer fetches one 4-second video segment every 4 seconds: `20,800,000 ÷ 4 = 5,200,000 segment requests/s`, plus audio segments. Only the CDN can serve this.

### Uploads and storage

- Source per video: `600 s × 20 Mbit/s = 12,000 Mbit = 1.5 GB`.
- Source per day: `100,000 × 1.5 GB = 150 TB/day`; ingress `150 × 10^12 × 8 ÷ 86,400 ≈ 13.9 Gbit/s` average.
- Encoded H.264 ladder per video: `600 s × 9.6 Mbit/s = 5,760 Mbit = 720 MB`.
- Encoded AV1 ladder: `720 MB × 0.6 = 432 MB`. Total encoded: `1,152 MB` per video.
- Encoded per day: `100,000 × 1.152 GB = 115.2 TB/day`.
- Per year: `(150 + 115.2) TB × 365 = 96.8 PB` logical; `96.8 × 1.5 = 145.2 PB` physical.
- Over 5 years: about `726 PB` physical. Originals are 57% of it, which is why they go to an archive tier.

### Transcoding compute

- Video minutes per day: `100,000 × 10 = 1,000,000 minutes`.
- Core-minutes: `1,000,000 × (4 + 20) = 24,000,000 core-minutes/day = 400,000 core-hours/day`.
- Continuous cores: `400,000 ÷ 24 ≈ 16,667 cores`, roughly double that to absorb upload peaks and meet the 30-minute target.

## API

### Upload

```http
POST /v1/uploads
Authorization: Bearer <creator token>
Content-Type: application/json

{"fileName": "trip.mp4", "sizeBytes": 1500000000, "contentType": "video/mp4",
 "title": "Ladakh trip", "visibility": "public"}
```

```http
HTTP/1.1 201 Created

{"videoId": "v_9Hq2LmX", "uploadId": "up_771",
 "partSizeBytes": 16777216, "partCount": 90,
 "partUrlsEndpoint": "/v1/uploads/up_771/parts"}
```

The client requests signed URLs for parts, uploads parts in parallel directly to object storage, then completes:

```http
POST /v1/uploads/up_771/parts      {"partNumbers": [1, 2, 3, 4]}
→ 200 {"urls": {"1": "https://upload.example/...sig...", "2": "..."}}

PUT <signed part URL>             (16 MB of bytes) → 200 ETag: "a1b2..."

POST /v1/uploads/up_771/complete   {"parts": [{"n": 1, "etag": "a1b2..."}, ...]}
→ 202 {"videoId": "v_9Hq2LmX", "status": "processing"}
```

### Processing status

```http
GET /v1/videos/v_9Hq2LmX
→ 200 {"videoId": "v_9Hq2LmX", "status": "partially_ready",
       "renditions": [{"codec": "h264", "height": 360, "ready": true}, {"codec": "h264", "height": 1080, "ready": false}],
       "durationS": 600, "thumbnails": ["https://img.example/v_9Hq2LmX/t0.jpg"]}
```

### Playback

```http
GET /v1/videos/v_9Hq2LmX/playback?device=web&codecs=avc1,av01
→ 200 {
  "manifests": {
    "hls":  "https://cdn.example/v/v_9Hq2LmX/master.m3u8?token=eyJ...",
    "dash": "https://cdn.example/v/v_9Hq2LmX/manifest.mpd?token=eyJ..."
  },
  "captions": [{"lang": "en", "url": "https://cdn.example/v/v_9Hq2LmX/en.vtt"}],
  "resumeAtS": 132
}
```

A trimmed HLS master playlist (RFC 8216):

```text
#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=700000,RESOLUTION=640x360,CODECS="avc1.4d401e,mp4a.40.2"
h264_360/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2800000,RESOLUTION=1280x720,CODECS="avc1.4d401f,mp4a.40.2"
h264_720/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5500000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"
h264_1080/index.m3u8
```

Watch progress (sent every 10 seconds and on pause):

```http
POST /v1/me/progress   {"videoId": "v_9Hq2LmX", "positionS": 245, "sessionId": "s_31"}
→ 204
```

## Data model

| Store | Key | Fields | Access pattern |
| --- | --- | --- | --- |
| `videos` (sharded SQL) | `video_id` | owner_id, title, description, visibility, status, duration_s, created_at | Point read on playback (cached); owner listing via index |
| `renditions` | `(video_id, codec, height)` | bitrate, storage prefix, segment count, ready_at | Build manifests; processing status |
| `jobs` (workflow store) | `(video_id, job_id)` | task type, state, attempts, worker, output location | Pipeline orchestration and retries |
| `uploads` | `upload_id` | video_id, parts received, state, expires_at | Resume and complete uploads |
| `view_counts` (sharded counters + stream) | `video_id` | count by day | Batched increments from playback events |
| `progress` (wide-column) | partition `user_id`, cluster `video_id` | position_s, updated_at | Upsert every 10 s; read on playback |
| Object store: originals | `orig/{video_id}` | Source file | Write once; read by transcoders; archive tier after 30 days |
| Object store: segments | `v/{video_id}/{codec}_{height}/{n}.m4s` | CMAF fMP4 segments, init segments, playlists | CDN origin |

Progress updates are the biggest write stream outside the media path: `8,333,333 concurrent viewers ÷ 10 s = 833,333 writes/s` average. Write them to a wide-column store with last-write-wins per `(user, video)`, or buffer in the client and send fewer updates; the data is low value per write and idempotent.

## High-level design

```mermaid
flowchart LR
    CR[Creator app] -->|multipart upload| OBJ[(Object store<br/>originals)]
    CR --> API[Upload / metadata API]
    API --> VDB[(Video metadata DB)]
    API --> WF[Workflow orchestrator]
    WF --> PROBE[Probe + split<br/>into chunks at keyframes]
    PROBE --> TQ[[Transcode task queue]]
    TQ --> ENC[Encoder fleet<br/>H.264, AV1 per chunk per rung]
    ENC --> STITCH[Assemble + package<br/>CMAF, HLS + DASH manifests]
    STITCH --> SEG[(Object store<br/>segments + manifests)]
    WF --> THUMB[Thumbnails, captions, checks]
    SEG --> SHIELD[Origin shield]
    SHIELD --> CDN[CDN edges / ISP-embedded caches]
    CDN --> PL[Players with ABR]
    PL --> PAPI[Playback API<br/>tokens, manifests URL]
    PAPI --> VDB
    PL -. QoE beacons .-> QOE[[QoE event stream]]
```

Notice that the upload path and the playback path share only the object store and the metadata database, and that every viewer byte flows through the CDN tier, never directly from the origin.

### Critical path: starting playback

```mermaid
sequenceDiagram
    participant P as Player
    participant A as Playback API
    participant E as CDN edge
    participant S as Origin shield
    participant O as Segment store
    P->>A: GET /playback?device=web&codecs=avc1,av01
    A->>A: check visibility, region rights, issue signed token
    A-->>P: manifest URLs + token + resume position
    P->>E: GET master.m3u8
    E-->>P: master playlist (cached)
    P->>P: pick starting rung from bandwidth estimate (e.g. 720p)
    P->>E: GET h264_720/index.m3u8 and init segment
    E-->>P: media playlist, init
    P->>E: GET segment 33 (resume at 132 s ÷ 4 s)
    alt edge hit
        E-->>P: segment
    else edge miss
        E->>S: GET segment 33
        S->>O: GET (on shield miss)
        O-->>S: bytes
        S-->>E: bytes
        E-->>P: segment
    end
    P->>P: start rendering after about 1 segment buffered, then build buffer and adapt
```

Notice that startup is a chain of four or five dependent fetches, so each must be a cache hit at the edge to reach the 2-second target.

## Deep dives

### Deep dive 1: the transcoding pipeline

**Why transcode at all?** Source files arrive in many codecs and containers, at bitrates too high for most viewers, often with variable frame rates and odd keyframe placement. Players need a consistent set of renditions with aligned keyframes, so they can switch quality at segment boundaries.

**Split, encode in parallel, stitch.** Encoding a 4-hour video sequentially on one machine takes hours. Instead:

1. **Probe** the source (codec, resolution, duration, frame rate, audio tracks) and reject broken files early.
2. **Split** into chunks of, say, 30 to 60 seconds at keyframes (or decode and split precisely).
3. **Encode** each `(chunk, rung, codec)` as an independent task. A 10-minute video with 20 chunks, 5 rungs and 2 codecs is 200 tasks. Workers pull tasks from a queue ([Asynchronous processing](../lessons/11-asynchronous-processing.md)).
4. **Assemble** encoded chunks per rung and **package** them into 4-second CMAF segments with HLS and DASH manifests.
5. **Validate** output (duration matches, no corrupt frames, audio/video sync) before marking a rendition ready.

**Ordering for fast availability.** Schedule the 360p and 720p H.264 rungs first with high priority, so the video becomes playable in minutes; schedule 1080p next and AV1 last, because AV1 costs 5x the compute and only benefits capable devices. The status `partially_ready` lets the player start with what exists.

**Orchestration.** The pipeline is a DAG with retries, timeouts and partial completion. A workflow engine stores task state durably, so a crashed worker's task is retried elsewhere and a crashed orchestrator resumes from the stored state. Tasks are idempotent: outputs are written to deterministic paths (`tmp/{video}/{rung}/{chunk}`), so a retry overwrites rather than duplicates.

**Compute economics.** 16,667 continuous cores is significant. Levers: spot or preemptible instances for encoding (tasks are short and retryable, so preemption only wastes one chunk of work), hardware encoders (GPUs or dedicated video ASICs, much higher throughput per watt at some quality cost), and **encoding popular videos better**. Most uploads get few views; encoding every upload in AV1 wastes compute. Encode AV1 only after a video crosses a view threshold, when the bandwidth saving at 60% of the H.264 bitrate pays back the 20 core-minutes per minute.

### Deep dive 2: the bitrate ladder and adaptive streaming (HLS and DASH)

**The ladder.** Each rung is a resolution and bitrate pair. A fixed ladder for all videos is simple but wasteful: a static slideshow looks perfect at 1080p and 1.5 Mbit/s, while a fast sports clip needs 6 Mbit/s. **Per-title encoding** (and its finer form, per-shot encoding) analyses the content and chooses rungs along its own quality-versus-bitrate curve, measured with a perceptual metric such as VMAF. Netflix published how this saves bandwidth for the same perceived quality. The cost is extra analysis encodes per title, worth it for videos with many views.

**Segments and manifests.** HLS (RFC 8216) and MPEG-DASH both split each rendition into short segments and describe them in a manifest: an `.m3u8` master playlist plus media playlists for HLS, an `.mpd` XML document for DASH. Using **CMAF** (fragmented MP4) segments, one set of media files serves both protocols; only the manifests differ, halving storage and CDN cache footprint compared with storing MPEG-TS for HLS and fMP4 for DASH separately.

**Segment duration trade-off:**

| Segment length | Startup | Switch agility | Request rate (at 20.8M viewers) | Compression efficiency |
| --- | --- | --- | --- | --- |
| 2 s | Faster | High | 10.4 M/s | Lower (more keyframes) |
| 4 s (chosen) | Good | Good | 5.2 M/s | Good |
| 6 to 10 s | Slower | Low | 2 to 3.5 M/s | Higher |

Keyframes must be aligned across rungs at segment boundaries, so the player can switch rung between any two segments.

**Adaptive bitrate in the player.** The server does not choose quality; the player does. After each segment, it estimates throughput (segment bytes ÷ download time, smoothed) and checks its buffer level, then chooses the next segment's rung:

- **Throughput-based**: pick the highest rung whose bitrate is below, say, 80% of estimated throughput. Reacts quickly but oscillates on noisy networks.
- **Buffer-based** (for example the BOLA algorithm): choose based on how many seconds are buffered; a full buffer allows higher quality, a draining buffer forces lower. More stable, but slow to ramp up at start.
- **Hybrid**: throughput estimate at startup, buffer-based in steady state. Most production players (hls.js, dash.js, ExoPlayer, AVPlayer) use some hybrid with heuristics.

Worked example: a viewer on a train has 4 Mbit/s throughput and a 12-second buffer, currently on 720p (2.5 Mbit/s). Throughput drops to 1.5 Mbit/s. Downloading the next 4-second 720p segment now takes `4 s × 2.5 ÷ 1.5 = 6.7 s`, so the buffer drains by 2.7 seconds per segment. A buffer-based rule switches down to 480p (1.2 Mbit/s), where a 4-second segment takes `4 × 1.2 ÷ 1.5 = 3.2 s`, so the buffer grows again. With 12 seconds buffered, the player can afford a couple of segments before reacting, which is exactly why a buffer cushions throughput noise.

**Fast start.** Start at a modest rung (or one chosen from the last session's throughput), fetch the first segment early, prefetch the manifest during the thumbnail display, and keep manifests and the first segments of popular videos hot in the CDN.

### Deep dive 3: delivery through CDNs

At 62.5 Tbit/s peak, delivery is the system. No origin serves this; the design is a cache hierarchy:

1. **Edge caches** close to viewers, including caches placed inside ISP networks (Netflix's Open Connect and similar programmes from other large video services). ISP-embedded caches cut transit costs and latency for both parties.
2. **Origin shield**: a regional mid-tier that all edges in a region fill from, so each segment is fetched from origin about once per region rather than once per edge.
3. **Origin**: the segment object store, behind the shield.

**Popularity is skewed.** A small fraction of titles accounts for most watch time. Those titles are cached everywhere. The long tail (millions of rarely watched videos) cannot be cached everywhere; it is served from shields or origin with higher latency, which is acceptable because these videos have few concurrent viewers. For a subscription catalogue with predictable demand, **proactive fill** pushes tomorrow's popular titles to edge appliances overnight during off-peak hours.

**Cache keys and tokens.** Segment URLs must be cacheable across viewers: put the authorization token in a query parameter or cookie that the CDN validates but strips from the cache key, so every viewer's request for segment 33 hits the same cached object.

**Steering.** DNS or HTTP-based request routing picks an edge per viewer based on proximity, load and health ([Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md)). Large platforms use more than one CDN and switch between them based on real-time quality data from players (multi-CDN steering), which also protects against a single CDN's outage.

**Origin load check.** `1.25 Tbit/s` from origin at 98% hit ratio is still a lot. Raising the hit ratio by 1 point (to 99%) halves origin egress to 0.625 Tbit/s. Hit ratio is the most valuable metric in the delivery tier.

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Delivery protocol | HLS + DASH over CMAF | Progressive MP4 download | No adaptation; wastes bandwidth when viewers stop early |
| Delivery protocol | HTTP segment streaming | Custom UDP streaming protocol | HTTP works through every CDN and cache; UDP-based protocols suit low-latency live use |
| Ladder | Per-title for popular videos, fixed for the rest | Per-title for everything | Analysis cost is wasted on videos with few views |
| Codecs | H.264 for all, AV1 for popular | H.264 only | Bandwidth is the largest cost; AV1 saves about 40% at similar quality where supported |
| Encoding | Chunked parallel encoding | Whole-file encoding per rung | Hours of latency for long videos |
| Delivery | Multi-tier CDN + ISP caches | Single CDN | Cost and single-provider risk at 60 Tbit/s |
| Segment length | 4 s | 2 s | Doubles request rate for modest startup gains in VOD |

## Bottlenecks and failure modes

- **Transcoding backlog** after an upload spike. Prioritise low rungs so videos become playable; autoscale encoders on queue age; use spot capacity.
- **Poison uploads.** Malformed files crash encoders repeatedly. Cap retries, quarantine the file, and report a clear error to the creator.
- **Viral video on a cold cache.** A new video gets millions of views in an hour. The shield collapses concurrent misses (request coalescing) so origin sees one request per segment per shield. Pre-warm caches for scheduled premieres.
- **CDN outage or degradation.** Multi-CDN steering moves traffic using player QoE signals; players retry segments on an alternate CDN host listed in the manifest.
- **Manifest errors.** A bad manifest breaks every viewer of a video instantly. Validate manifests in the pipeline and keep manifests' cache TTL short enough to fix mistakes, while segments, which are immutable, get long TTLs.
- **ABR oscillation** on unstable networks degrades experience more than a steady lower quality. Tune switch-up thresholds conservatively.
- **Progress write storms.** 833,000 writes per second; degrade by dropping intermediate updates, keeping only pause and exit events.

## Security and abuse

1. **Signed URLs or tokens** on manifests and segments, with short expiry and binding to the video, so links cannot be shared indefinitely ([Security fundamentals](../lessons/14-security-fundamentals.md)).
2. **DRM** for premium content: Widevine, FairPlay and PlayReady through Common Encryption (CENC), so one encrypted CMAF file works with multiple DRM systems. Licence servers check entitlement before issuing keys.
3. **Geo-restrictions** for licensed content, enforced at the playback API and the CDN.
4. **Upload abuse.** Malware disguised as video (files are parsed by decoders, which have had vulnerabilities, so run them in sandboxed workers), copyright infringement (content fingerprinting against reference files), and illegal content (hash matching plus human review).
5. **Hotlinking and bandwidth theft.** Token validation at the edge blocks other sites from embedding segments.
6. **View count fraud.** Count views from validated playback sessions with minimum watch time, and filter bot patterns before counts become public.

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Playback start success | 99.9% of attempts reach first frame |
| Time to first frame p90 | under 2 s |
| Rebuffering ratio | under 0.5% of watch time |
| Upload to first playable p95 (10-minute video) | under 5 min |
| Original durability | 0 lost originals |

### Metrics and alerts

Quality of experience (QoE) comes from player beacons, aggregated by CDN, ISP, region, device and app version:

- Video start failures, time to first frame, rebuffering ratio, average delivered bitrate, rung switches per minute, exits before video start.
- CDN hit ratio per tier, origin egress, segment error rates per CDN.
- Pipeline: queue age per priority, task failure rate, time to first playable, encoder utilisation, spot preemptions.
- Alerts: start failure above 0.5% for 5 minutes in any major ISP or region; rebuffering ratio doubling; origin egress above planned capacity; queue age for high-priority tasks above 2 minutes.

Server-side health can look perfect while viewers suffer on one ISP, which is why player-side QoE metrics are the primary SLIs here ([Observability](../lessons/20-observability.md)).

### Cost drivers

1. **Delivery bandwidth**: 270 PB per day. At any realistic per-GB CDN price this dominates every other line, which is why large platforms build ISP-embedded caches and invest in codecs. A 40% bitrate saving from AV1 on the most-watched content is worth far more than its encoding cost.
2. **Storage**: about 145 PB physical per year. Move originals to archive storage after processing, delete unpopular high rungs or re-encode them on demand, and drop AV1 renditions for videos whose views have stopped.
3. **Transcoding compute**: about 400,000 core-hours per day; spot instances and hardware encoders cut it substantially.
4. **Origin egress** to CDNs, minimised by shield tiers and high hit ratios.

## Evolution

**At 10x viewing (about 600 Tbit/s peak).** ISP-embedded caches become the main delivery tier, filled proactively off-peak. Per-shot encoding and newer codecs pay for themselves. Player-driven multi-CDN steering becomes standard. The control plane (playback API) is replicated in every region.

**At 10x uploads (1 million uploads per day).** Encoding moves to a mix of hardware encoders for the initial fast rungs and software encoders for high-quality re-encodes of popular content. A popularity model decides which videos get expensive encodes. Storage tiering is automated by view history.

**Live streaming as an extension.** Live uses the same ladder and CDN, but segments are produced in real time and latency matters: low-latency HLS and DASH use partial segments of a few hundred milliseconds, and the pipeline becomes a set of always-on encoders per stream rather than a batch DAG.

## Interview-style questions

1. Estimate the peak egress for 200 million daily viewers watching an hour a day at 3 Mbit/s.
<details><summary>Answer</summary>

Watch seconds per day are `200M × 3,600 = 7.2 × 10^11`. Dividing by 86,400 gives about 8.3 million average concurrent viewers. At 2.5x peak that is about 20.8 million, and `20.8M × 3 Mbit/s ≈ 62.5 Tbit/s`. Only a multi-tier CDN with high hit ratios can deliver that.

</details>

2. Why split a video into chunks for encoding, and why align keyframes across rungs?
<details><summary>Answer</summary>

Chunking turns one long sequential job into many independent tasks that run in parallel, cutting latency from hours to minutes and making retries cheap. Aligned keyframes at segment boundaries mean every rung has a segment starting at the same timestamp, so the player can switch between rungs at any boundary without glitches.

</details>

3. Who decides the video quality in adaptive streaming, and on what basis?
<details><summary>Answer</summary>

The player. After each segment it estimates throughput and checks its buffer, then picks the rung for the next segment: throughput-based rules pick the highest bitrate below a fraction of measured throughput, buffer-based rules (such as BOLA) pick by buffer level. Production players combine both. The server only publishes the ladder in the manifest.

</details>

4. How would you reduce the delivery bill by a third?
<details><summary>Answer</summary>

Use more efficient codecs (AV1 at about 60% of H.264 bitrate) for the most-watched titles, which carry most of the bytes; use per-title encoding so simple content uses lower bitrates; raise cache hit ratios and deploy ISP-embedded caches to cut transit; and cap the top rung on small screens where higher resolution adds no visible quality.

</details>

5. A new video goes viral within minutes of upload. What could go wrong and how do you protect the system?
<details><summary>Answer</summary>

Only low rungs may be ready, so viewers get lower quality until high rungs finish; prioritise the remaining rungs for that video. Caches are cold, so millions of first requests could stampede the origin; shields with request coalescing ensure each segment is fetched from origin once per region. The playback API and metadata reads for that video become hot keys; cache them in memory with short TTLs.

</details>

## Further reading

- [RFC 8216: HTTP Live Streaming](https://www.rfc-editor.org/rfc/rfc8216) — the HLS protocol, playlists and segment rules.
- [Apple HLS authoring specification for Apple devices](https://developer.apple.com/documentation/http-live-streaming/hls-authoring-specification-for-apple-devices) — practical ladder, segment and keyframe requirements.
- [DASH Industry Forum guidelines](https://dashif.org/guidelines/) — interoperability guidelines for MPEG-DASH, CMAF and DRM.
- [Per-Title Encode Optimization (Netflix Technology Blog)](https://netflixtechblog.com/per-title-encode-optimization-7e99442b62a2) — why one ladder does not fit all content.
- [Netflix Open Connect](https://openconnect.netflix.com/) — ISP-embedded caching for video delivery.
- [BOLA: Near-Optimal Bitrate Adaptation for Online Videos (arXiv)](https://arxiv.org/abs/1601.06748) — the buffer-based ABR algorithm used in dash.js.
- [VMAF (Netflix, GitHub)](https://github.com/Netflix/vmaf) — the perceptual quality metric used to build ladders.
- Course lessons: [Search, media and object storage](../lessons/13-search-media-and-object-storage.md), [Traffic management and load balancing](../lessons/09-traffic-management-and-load-balancing.md), [Observability](../lessons/20-observability.md).
