---
title: "Design a video streaming platform"
subtitle: "Upload, transcode, segment, deliver"
---

<!-- layout: title -->
# Design a video streaming platform
Upload, transcode, segment and deliver video to millions of viewers

???
In this case study we design an on-demand video platform end to end. We will follow the 45-minute design review method: clarify, estimate, API, data, high-level design, deep dives and wrap-up. The theme to watch for is that the bytes dominate every decision.

---

<!-- layout: bullets -->
# Scope we agree on
- Resumable uploads up to **50 GB**
- Transcode into a **bitrate ladder** of renditions
- Adaptive playback on web, mobile and TV
- Resume position across devices
- Out of scope: live, recommendations, comments, search

???
First we pin scope, because "design a video site" is far too big for one session. We keep uploads, processing and playback, and we explicitly drop live streaming and recommendations. Saying what is out of scope is part of a strong answer.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **50.6 PB/day** egress at 50 M viewers, 45 min, 3 Mbit/s
- **3.9 M** peak concurrent viewers, about **11.7 Tbit/s**
- **975,000** segment requests per second with 4 s segments
- **250 TB/day** of new originals plus renditions

???
These are assumptions, so say them out loud. Fifty million viewers watching forty-five minutes at three megabits per second is about fifty petabytes a day. At peak that is almost a million segment requests every second, which no origin can serve. That single number tells us the CDN is the real system.

---

<!-- layout: numbers -->
# The CDN bill drives design
- **$0.005/GB** hypothetical committed CDN price
- **$7.6 M/month** delivery cost in our model
- **$0.0068** per viewing hour
- **20%** lower bitrate saves about **$1.5 M/month**

???
Put a price on the bytes early. With a hypothetical half a cent per gigabyte, delivery costs about seven and a half million dollars a month. Cost per viewing hour is the metric finance understands, and every encoding choice later maps back to it.

---

<!-- layout: compare -->
# Control plane versus data plane
## Control plane (our API)
- Create upload session
- Return signed part URLs
- Return signed manifest URL
- Status, progress, events
## Data plane (storage and CDN)
- Parts go straight to object storage
- Segments come from CDN edges
- API never proxies video bytes
- Edge verifies signed tokens

???
The API design splits small JSON calls from large byte transfers. Our servers hand out signed URLs, and then bytes move directly between clients, object storage and the CDN. That is how a few hundred API servers support millions of viewers.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
    C["Creator"] --> OS["Object storage"]
    C --> API["API"]
    API --> Q["Job queue"]
    Q --> W["Transcode and package"]
    W --> OS
    V["Viewer"] --> CDN["CDN edges"]
    CDN --> SH["Origin shield"]
    SH --> OS
```
Two paths that only meet at object storage.

???
Notice the two paths. Creators push bytes into object storage, and processing happens asynchronously behind a queue. Viewers fetch everything from the CDN, which misses to a shield and then to storage. The API is not in the per-segment path.

---

<!-- layout: bullets -->
# Deep dive: resumable upload
- Split into **16 MB parts**, 3 to 4 in parallel
- Per-part checksum; retry only the failed part
- `GET /uploads/{id}` lists received parts for resume
- `Idempotency-Key` stops duplicate videos on retry
- Lifecycle rule aborts abandoned multipart uploads

???
A big upload over mobile will fail, so we split it into parts that retry independently. After a crash, the client asks which parts arrived and sends only the rest. An idempotency key on the create call makes retries safe, and a lifecycle rule cleans up abandoned parts.

---

<!-- layout: diagram -->
# Deep dive: transcoding DAG
```mermaid
flowchart TD
    P["Probe"] --> S["Split at keyframes"]
    S --> E1["Encode chunk 1"]
    S --> E2["Encode chunk 2"]
    S --> EN["Encode chunk N"]
    E1 --> J["Join and verify"]
    E2 --> J
    EN --> J
    J --> PK["Package and publish"]
```
Idempotent tasks, leased by workers, deterministic output keys.

???
We split the source at keyframes and encode chunks in parallel, so a two-hour film finishes in minutes. Each task writes to a deterministic key, so running it twice is harmless. Workers hold leases rather than locks, so a dead worker's task is simply picked up again.

---

<!-- layout: numbers -->
# The bitrate ladder
- **5.0 Mbit/s** at 1080p for TVs and desktops
- **1.5 Mbit/s** at 480p for average mobile
- **0.2 Mbit/s** at 144p as a last resort
- **10.9 Mbit/s** total across six rungs

???
The ladder gives the player options. Six rungs from 1080p down to 144p sum to about eleven megabits per second, which drives our storage estimate. Per-title ladders tune these rungs to each video, because easy content needs far fewer bits.

---

<!-- layout: anim -->
# Adaptive bitrate in action
```anim
{
  "type": "array",
  "title": "Rung chosen for each 4-second segment",
  "frames": [
    {
      "values": [
        "360p",
        "?",
        "?",
        "?",
        "?",
        "?",
        "?",
        "?"
      ],
      "pointers": {
        "now": 0
      },
      "highlight": [
        0
      ],
      "caption": "Start on a low rung, 360p at 0.8 Mbit/s, so the first segment arrives fast."
    },
    {
      "values": [
        "360p",
        "720p",
        "?",
        "?",
        "?",
        "?",
        "?",
        "?"
      ],
      "pointers": {
        "now": 1
      },
      "highlight": [
        1
      ],
      "caption": "Measured throughput is high, so the next segment climbs to 720p at 3.0 Mbit/s."
    },
    {
      "values": [
        "360p",
        "720p",
        "1080p",
        "1080p",
        "?",
        "?",
        "?",
        "?"
      ],
      "pointers": {
        "now": 3
      },
      "highlight": [
        2,
        3
      ],
      "caption": "Throughput stays above 5 Mbit/s, so the player settles on 1080p."
    },
    {
      "values": [
        "360p",
        "720p",
        "1080p",
        "1080p",
        "480p",
        "?",
        "?",
        "?"
      ],
      "pointers": {
        "now": 4
      },
      "highlight": [
        4
      ],
      "caption": "Bandwidth drops, so the next segment switches down to 480p at 1.5 Mbit/s."
    },
    {
      "values": [
        "360p",
        "720p",
        "1080p",
        "1080p",
        "480p",
        "720p",
        "720p",
        "720p"
      ],
      "pointers": {
        "now": 7
      },
      "done": [
        0,
        1,
        2,
        3,
        4,
        5,
        6,
        7
      ],
      "caption": "Every switch happens cleanly at a segment boundary because keyframes are aligned."
    }
  ]
}
```
Illustrative: each cell is one 4-second segment.

???
All the intelligence lives in the player. It starts low for a fast start, measures throughput on each segment and picks the next rung from the ladder. When bandwidth drops it steps down instead of stalling. Switches are clean only because every rung places keyframes at the same timestamps.

---

<!-- layout: compare -->
# Segment length trade-off
## 2 second segments
- Faster start and adaptation
- Needed for low-latency live
- Twice the requests of 4 s
## 4 to 6 second segments
- Good balance for on-demand
- Fewer requests, better compression
- Slower reaction to bandwidth drops

???
Segments are a few seconds of video described by an HLS or DASH manifest. Shorter segments react faster but double the request rate, which matters at a million requests per second. For on-demand we pick about four seconds with keyframes every two seconds.

---

<!-- layout: statement -->
# Store one set of CMAF segments, publish two manifests
HLS and DASH players then share the same cached objects.

???
Historically platforms stored segments twice, once per format. With CMAF fragmented MP4, both HLS and DASH manifests point to the same segments. That halves segment storage and raises the CDN hit ratio.

---

<!-- layout: numbers -->
# Hit ratio math
- **95%** byte hit ratio leaves **2.53 PB/day** for origin
- **99%** hit ratio leaves **0.51 PB/day**, 5× less
- **1 year** TTL on immutable segments
- **1** upstream fetch per segment with request collapsing

???
Small changes in hit ratio make big changes at origin. Going from ninety-five to ninety-nine percent cuts origin traffic five times. Immutable segments with long TTLs, a shield tier and request collapsing are how we get there.

---

<!-- layout: bullets -->
# Failure modes to name
- Poison input: cap attempts, dead-letter, mark `failed`
- Viral spike: shield, collapsing, pre-positioning
- CDN outage: multi-CDN steering, alternate base URLs
- Silent bitrate bug: alert on bytes per viewing hour
- Transcode backlog: autoscale on queue depth

???
A strong wrap-up names concrete failures and their fixes. The most expensive failure is a quiet one, like a ladder bug that doubles bitrate. That is why we alert on delivered bytes per viewing hour, not only on errors.

---

<!-- layout: quiz -->
# Why encode AV1 only for popular videos?
- AV1 cannot be cached by CDNs
- Encoding cost is paid once, egress savings scale with views (correct)
- AV1 segments must be longer than H.264 segments
- AV1 removes the need for a bitrate ladder

???
The encode is a one-time cost, while the bitrate saving is collected on every view. A video watched ten thousand hours saves tens of dollars of egress, which covers the extra compute. A video almost nobody watches never repays it.

---

<!-- layout: recap -->
# Recap
- The CDN is the system; price bytes early
- Signed URLs keep the API out of the byte path
- Chunked, idempotent, leased transcoding tasks
- Aligned keyframes and CMAF segments for HLS and DASH
- Hit ratio and bitrate efficiency are the cost levers
- At 10×: multi-CDN, ISP caches, broader AV1

???
To recap: estimate egress first, because it shapes everything. Keep control and data planes separate, make processing idempotent, and package once for both formats. Then spend your optimisation effort on bitrate and hit ratio, because those move the bill.
