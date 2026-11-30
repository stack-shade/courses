---
title: "Design a notification system"
slug: "04-notification-system"
number: 4
level: "intermediate"
summary: "Deliver push, email, SMS and in-app notifications reliably at scale, with preferences, priorities, deduplication and provider failure handling."
afterLesson: "14-asynchronous-messaging"
estimatedMinutes: 60
status: "review"
sources:
  - title: "Apple Developer: Sending notification requests to APNs"
    url: "https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns"
  - title: "Firebase Cloud Messaging documentation"
    url: "https://firebase.google.com/docs/cloud-messaging"
  - title: "RFC 8030: Generic Event Delivery Using HTTP Push (Web Push)"
    url: "https://www.rfc-editor.org/rfc/rfc8030"
  - title: "RFC 8058: Signaling One-Click Functionality for List Email Headers"
    url: "https://www.rfc-editor.org/rfc/rfc8058"
  - title: "microservices.io: Transactional outbox pattern"
    url: "https://microservices.io/patterns/data/transactional-outbox.html"
  - title: "AWS Builders' Library: Timeouts, retries, and backoff with jitter"
    url: "https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/"
---

## The problem

A consumer app has grown from one team to forty. Each team sends notifications its own way: the payments team calls an SMS provider directly from its request handler, the social team sends a push for every like, and marketing blasts emails from a separate tool. The results are predictable:

- A user gets 37 push notifications in an hour and uninstalls the app.
- A one-time password (OTP) arrives 4 minutes late because it sat in the same queue as a marketing campaign to 20 million people.
- When the SMS provider had a 10-minute outage, payment requests timed out, because the SMS call was inside the payment request.
- Users who turned off marketing email still get it from one team that forgot to check the setting.

The company wants one **notification platform**: every team calls one API; the platform decides whether, when, where and how to deliver; and it handles retries, provider failures and user preferences in one place.

This is fundamentally a design about **asynchronous work done reliably**. It applies [Asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) (queues, at-least-once delivery, dead-letter queues), [Partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md) (idempotency, backoff), and [Distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md) (the outbox pattern). We follow the method from [The design review framework](../../lessons/29-the-design-review-framework/index.md).

## Requirements

### Functional requirements

- Internal services send a notification to a **user**, not to a device or address. The platform resolves the user to channels.
- Channels: mobile push (iOS and Android), web push, email, SMS, and an **in-app inbox**.
- **Templates** with variables and localisation, owned by the sending team.
- **Preferences**: per user, per category (for example `security`, `orders`, `social`, `marketing`), per channel. Legal opt-outs must be honoured.
- **Quiet hours** in the user's time zone for non-urgent categories.
- **Frequency caps**: for example, at most 3 `social` pushes per user per hour.
- **Scheduled** sends (`send_at`) and **campaigns** (one request, millions of recipients).
- **Delivery tracking**: accepted, sent to provider, delivered (where the provider reports it), opened, failed.

### Non-functional requirements

| Attribute | Target |
|---|---|
| Latency for critical notifications (OTP, security) | p95 under 5 s from API call to provider handoff |
| Campaign throughput | 20 M recipients in under 30 minutes |
| Reliability | An accepted notification is never silently dropped |
| Duplicates | Rare; never more than one copy for critical categories in normal operation |
| Isolation | Campaigns and provider outages must not delay critical notifications |
| Availability of the send API | 99.95% |

"Never dropped" and "no duplicates" pull against each other. Over unreliable networks, exactly-once delivery to an external provider is not achievable; we aim for **at-least-once processing with deduplication**, which makes duplicates rare and visible.

### Clarifying questions worth asking

- Is the platform the source of truth for preferences, or does another service own them? We assume the platform owns them.
- Do we need delivery receipts from the device? Push providers report acceptance, not always display. We track what providers tell us.
- Which channels are paid per message? SMS, mostly, which changes the design: SMS should be the channel of last resort.

## Estimates

Illustrative assumptions:

- 50 M daily active users.
- On average 10 notifications per user per day, after preferences and caps.
- Peak is 5× average; a campaign can add 20 M recipients on top.
- Channel mix: 70% push, 20% in-app only, 9% email, 1% SMS.

**Throughput**

- 50 M × 10 = **500 M notifications/day**.
- 500 M / 86,400 s ≈ **5,800/s** average; peak ≈ **29,000/s**.
- Campaign: 20 M / 1,800 s ≈ **11,100/s**, on top of the peak if they coincide. Design for about **40,000/s** into the platform.

**Per channel at peak (non-campaign)**

| Channel | Share | Peak per second |
|---|---|---|
| Push | 70% | ≈ 20,300 |
| In-app | 20% | ≈ 5,800 |
| Email | 9% | ≈ 2,600 |
| SMS | 1% | ≈ 290 |

**SMS cost**, worked with a hypothetical price: 1% of 500 M is 5 M SMS/day. At a hypothetical $0.008 each, that is **$40,000/day**, or about $1.2 M/month. This one line justifies aggressive channel selection: send SMS only when the category requires it and no cheaper channel will do.

**Storage**

- Notification log: about 1 KB per notification including rendered content and metadata: 500 M × 1 KB = **500 GB/day**. Keep 30 days hot (15 TB), then move to object storage for 1 year for audits.
- Delivery attempts: about 200 B each, ~1.2 attempts per delivery: about 120 GB/day.
- In-app inbox: users read only recent items; keep the last 200 per user or 90 days.
- Device tokens: 50 M users × 2 devices × 300 B ≈ **30 GB**. Fits in memory in a cache cluster.
- Preferences: 50 M × ~200 B ≈ **10 GB**, also cacheable.

**Workers**, worked for push: if one provider call takes 50 ms and a worker holds 200 concurrent HTTP/2 streams, one worker instance sends about 200 / 0.05 = 4,000 pushes/s. Peak push of 20,300/s plus a campaign needs about 8 instances; run 12 for headroom and zone failure.

## API

The send API is **asynchronous**: it validates, stores and returns `202 Accepted` quickly. Delivery happens later. See [API design](../../lessons/05-api-design/index.md) for the idempotency pattern.

```http
POST /v1/notifications HTTP/1.1
Authorization: Bearer <service token for orders-service>
Idempotency-Key: order-77341-shipped
Content-Type: application/json

{
  "recipient": { "user_id": "u_51023" },
  "category": "orders",
  "template": "order_shipped",
  "data": { "order_id": "77341", "carrier": "Parcel Co", "eta": "2026-12-03" },
  "priority": "normal",
  "channels": ["push", "in_app", "email"],
  "send_at": null
}
```

```http
HTTP/1.1 202 Accepted
Content-Type: application/json

{ "notification_id": "ntf_01JDX4Q8R6", "status": "accepted" }
```

| Field | Meaning |
|---|---|
| `Idempotency-Key` | Same key from the same sender within 7 days returns the original `notification_id` and sends nothing new |
| `category` | Drives preferences, quiet hours, caps and default channels |
| `priority` | `critical` (OTP, security), `normal`, or `bulk`; selects queues |
| `channels` | Optional allow-list; the platform still filters by preference |
| `send_at` | Optional schedule in UTC |

Other endpoints:

```http
GET  /v1/notifications/{id}                         -> status per channel
POST /v1/campaigns                                  -> { segment_id, template, category, send_window }
GET  /v1/users/{user_id}/inbox?cursor=...&limit=20  -> in-app items, newest first
POST /v1/users/{user_id}/inbox/{id}:read            -> mark read
PUT  /v1/users/{user_id}/preferences                -> { category, channel, enabled } list
POST /v1/devices                                    -> register { user_id, platform, token, app_version }
POST /v1/providers/{provider}/webhooks              -> delivery receipts, bounces, complaints
```

## Data model

```sql
CREATE TABLE notifications (
  id               TEXT PRIMARY KEY,            -- time-sortable ID
  sender           TEXT NOT NULL,               -- calling service
  idempotency_key  TEXT NOT NULL,
  user_id          TEXT NOT NULL,
  category         TEXT NOT NULL,
  priority         TEXT NOT NULL,
  template         TEXT NOT NULL,
  data             JSONB NOT NULL,
  send_at          TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (sender, idempotency_key)
);

CREATE TABLE deliveries (
  id                   TEXT PRIMARY KEY,         -- notification id + channel + device
  notification_id      TEXT NOT NULL,
  channel              TEXT NOT NULL,            -- push, email, sms, in_app, web_push
  destination          TEXT NOT NULL,            -- device id, email, phone (encrypted)
  status               TEXT NOT NULL,            -- see state diagram
  attempts             INT  NOT NULL DEFAULT 0,
  provider_message_id  TEXT,
  last_error           TEXT,
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE preferences (
  user_id   TEXT NOT NULL,
  category  TEXT NOT NULL,
  channel   TEXT NOT NULL,
  enabled   BOOLEAN NOT NULL,
  PRIMARY KEY (user_id, category, channel)
);

CREATE TABLE devices (
  device_id    TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL,
  platform     TEXT NOT NULL,                  -- ios, android, web
  token        TEXT NOT NULL,
  last_seen_at TIMESTAMPTZ NOT NULL,
  invalid_at   TIMESTAMPTZ                     -- set when the provider rejects the token
);
CREATE INDEX devices_user ON devices (user_id) WHERE invalid_at IS NULL;
```

At 500 M rows a day, `notifications` and `deliveries` outgrow one relational node quickly. In practice they live in a partitioned store keyed by `user_id` (for the inbox and per-user history) with time-based retention, such as a wide-column store or a relational database partitioned by day and sharded by user ([Data modeling and choosing a database](../../lessons/06-data-modeling-and-database-choice/index.md), [Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md)). Preferences and devices are small and read on every send, so they sit behind a cache.

Each delivery moves through a small state machine:

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Suppressed: preference, cap or dedup
  Pending --> Scheduled: quiet hours or send_at
  Scheduled --> Pending: time reached
  Pending --> Sending
  Sending --> Sent: provider accepted
  Sending --> Retrying: timeout or 5xx or 429
  Retrying --> Sending: after backoff
  Retrying --> Failed: attempts exhausted
  Sending --> Failed: permanent error
  Sent --> Delivered: provider receipt
  Failed --> [*]
  Delivered --> [*]
```

Making states explicit gives us observability for free: a dashboard of counts per state per channel shows exactly where notifications are stuck.

## High-level design

```mermaid
flowchart LR
  S["Calling services"] --> API["Notification API"]
  API --> DB[("Notifications and outbox")]
  DB --> RELAY["Outbox relay"]
  RELAY --> IN["Intake log"]
  IN --> ORCH["Orchestrator: prefs, caps, dedup, render"]
  ORCH --> SCH["Scheduler"]
  SCH --> ORCH
  ORCH --> CQ["Per channel and priority queues"]
  CQ --> WK["Channel workers"]
  WK --> PR["Providers: push, email, SMS"]
  PR --> WH["Webhook receiver"]
  WH --> DB
```

The flow, step by step:

1. **API** validates the request, inserts the notification row and an outbox row in one transaction (or returns the existing row for a repeated idempotency key), and returns `202`.
2. The **outbox relay** publishes new rows to the **intake log**, partitioned by `user_id` so one user's notifications are processed in order by one consumer.
3. The **orchestrator** loads preferences and devices (from cache), applies opt-outs, frequency caps and dedup, picks channels, renders templates per locale, and writes one **delivery** per channel and device.
4. Deliveries outside quiet hours go to **per channel, per priority queues**. Others go to the **scheduler**, which releases them later.
5. **Channel workers** call providers with timeouts, retries and per-provider rate limits.
6. Providers call back with receipts, bounces and complaints. The **webhook receiver** updates delivery status, marks bad tokens invalid, and feeds unsubscribes into preferences.

The **in-app** channel is special: the "provider" is our own inbox store. The worker writes the inbox row and, if the user is online, pushes a signal over an existing real-time connection.

```anim
{
  "type": "graph",
  "title": "One push notification, end to end",
  "nodes": [
    {
      "id": "s",
      "label": "Calling service",
      "col": 0,
      "row": 1
    },
    {
      "id": "api",
      "label": "Notification API",
      "col": 1,
      "row": 1
    },
    {
      "id": "db",
      "label": "Notifications DB",
      "col": 1,
      "row": 3
    },
    {
      "id": "relay",
      "label": "Outbox relay",
      "col": 2,
      "row": 3
    },
    {
      "id": "log",
      "label": "Intake log",
      "col": 3,
      "row": 3
    },
    {
      "id": "orch",
      "label": "Orchestrator",
      "col": 3,
      "row": 1
    },
    {
      "id": "q",
      "label": "push.normal queue",
      "col": 4,
      "row": 1
    },
    {
      "id": "w",
      "label": "Push worker",
      "col": 5,
      "row": 1
    },
    {
      "id": "p",
      "label": "Push provider",
      "col": 5,
      "row": 3
    },
    {
      "id": "wh",
      "label": "Webhook receiver",
      "col": 4,
      "row": 3
    }
  ],
  "edges": [
    {
      "from": "s",
      "to": "api"
    },
    {
      "from": "api",
      "to": "db",
      "label": "1 transaction"
    },
    {
      "from": "db",
      "to": "relay"
    },
    {
      "from": "relay",
      "to": "log"
    },
    {
      "from": "log",
      "to": "orch"
    },
    {
      "from": "orch",
      "to": "q"
    },
    {
      "from": "q",
      "to": "w"
    },
    {
      "from": "w",
      "to": "p"
    },
    {
      "from": "p",
      "to": "wh",
      "label": "receipt"
    },
    {
      "from": "wh",
      "to": "db"
    }
  ],
  "frames": [
    {
      "active": [
        "s",
        "api"
      ],
      "edges": [
        [
          "s",
          "api"
        ]
      ],
      "caption": "A service calls the API with an idempotency key."
    },
    {
      "active": [
        "api",
        "db"
      ],
      "edges": [
        [
          "api",
          "db"
        ]
      ],
      "status": {
        "api": "202"
      },
      "caption": "Notification and outbox rows commit together, and the API returns 202."
    },
    {
      "active": [
        "db",
        "relay",
        "log"
      ],
      "edges": [
        [
          "db",
          "relay"
        ],
        [
          "relay",
          "log"
        ]
      ],
      "caption": "The relay publishes the outbox row to the intake log, keyed by user_id."
    },
    {
      "active": [
        "log",
        "orch"
      ],
      "edges": [
        [
          "log",
          "orch"
        ]
      ],
      "status": {
        "orch": "prefs ok"
      },
      "caption": "The orchestrator applies preferences, caps and dedup, then renders the template."
    },
    {
      "active": [
        "orch",
        "q"
      ],
      "edges": [
        [
          "orch",
          "q"
        ]
      ],
      "caption": "The push delivery joins its per channel, per priority queue."
    },
    {
      "active": [
        "q",
        "w",
        "p"
      ],
      "edges": [
        [
          "q",
          "w"
        ],
        [
          "w",
          "p"
        ]
      ],
      "status": {
        "p": "sent"
      },
      "caption": "A push worker calls the provider with a timeout and retries."
    },
    {
      "active": [
        "p",
        "wh",
        "db"
      ],
      "edges": [
        [
          "p",
          "wh"
        ],
        [
          "wh",
          "db"
        ]
      ],
      "status": {
        "db": "delivered"
      },
      "caption": "The provider receipt arrives by webhook and updates the delivery status."
    }
  ]
}
```

Notice that the caller is done at step 2: everything after the commit is asynchronous, so a slow provider never slows the calling service.

## Deep dives

### Never drop, rarely duplicate

Every hop in the pipeline can fail after doing its work but before recording it. The defence is the same at each hop: **durable handoff, at-least-once delivery, idempotent processing**.

- **API to pipeline.** Writing the notification row and then publishing to a queue as two separate steps can lose the message (crash in between) or publish a message for a row that rolled back. The **transactional outbox** fixes this: both rows commit together; a relay publishes the outbox rows and marks them done. The relay may publish twice after a crash, so downstream must be idempotent.
- **Orchestrator.** Delivery IDs are deterministic: `notification_id + channel + device_id`. Re-processing the same intake message upserts the same deliveries instead of creating new ones.
- **Worker to provider.** This is the hard edge. The worker calls the provider, the provider accepts, and the network drops the response. Did it send? The worker cannot know. It retries, and the user may get two pushes.

To narrow that window:

- Record `Sending` with the attempt number **before** the call, and `Sent` with the provider's message ID **after**.
- On retry of a delivery already in `Sending`, use provider features that collapse duplicates on the device where available. APNs supports an `apns-collapse-id` header, and FCM supports a collapse key; both make a newer notification with the same key replace an older one on the device rather than stacking (behaviour depends on platform and app state). For email, some providers accept an idempotency key on the send request.
- For `critical` categories, prefer **at-most-once on the final hop** for SMS (do not auto-retry an ambiguous timeout on an OTP; the user can request a new code), because a duplicate SMS costs money and confuses users.

```mermaid
sequenceDiagram
  participant W as Push worker
  participant DB as Delivery store
  participant P as Push provider
  participant WH as Webhook receiver
  W->>DB: Mark delivery Sending, attempt 1
  W->>P: Send with collapse id = delivery id
  P--xW: Timeout, response lost
  W->>DB: Mark Retrying, next attempt in 2 s with jitter
  W->>P: Send again with same collapse id
  P-->>W: 200 with provider message id
  W->>DB: Mark Sent, store provider message id
  P->>WH: 410 style token invalid on a later send
  WH->>DB: Mark device invalid_at, stop using token
```

Read it as a story: the first attempt is ambiguous, so the worker retries with the same collapse ID; the device shows one notification. Later, a provider reports the token is no longer valid, and we stop sending to it. APNs reports a token that is no longer active with HTTP status 410, and FCM returns an `UNREGISTERED` error; both mean "delete this token". Sending to dead tokens wastes capacity and can harm your standing with the provider.

Retries use **exponential backoff with full jitter**: wait a random time between 0 and `min(cap, base × 2^attempt)`. Retry only on retryable errors (timeouts, 5xx, 429 honouring `Retry-After`). After the last attempt, move the delivery to a **dead-letter queue** with the error, so operators can inspect and replay it.

### Priority and isolation

The late-OTP story in the problem statement is a **head-of-line blocking** bug: critical work waited behind bulk work in one queue. Fix it structurally.

| Queue | Example content | Workers | Rate limit to provider |
|---|---|---|---|
| `push.critical` | Login alerts, security | Dedicated pool, always reserved | Highest share |
| `push.normal` | Order updates, messages | Shared pool | Normal |
| `push.bulk` | Campaigns, digests | Separate pool, can be paused | Capped share |
| `sms.critical` | OTP | Dedicated pool | Within SMS provider limits |
| `email.normal`, `email.bulk` | Receipts, newsletters | Separate pools | Per sending domain |

Three rules make the isolation real:

1. **Separate worker pools** per priority (bulkheads), so a backlog in `bulk` cannot consume `critical` workers.
2. **Per-provider token buckets** shared by all workers for that provider, split by priority. If the SMS provider allows 1,000 messages/s on our account, reserve 300/s for critical. This is the same token bucket as in the [rate limiter case study](../02-rate-limiter/index.md).
3. **Circuit breakers per provider.** When a provider returns errors above a threshold, stop sending to it for a short period instead of letting retries pile up, and fail over to a secondary provider for channels where one exists (common for SMS and email, not possible for APNs or FCM, which are the only routes to their devices).

### Campaign fan-out

A campaign is one API call that becomes 20 M notifications. Doing it inside one request or one consumer would take hours and fail halfway.

```mermaid
flowchart TD
  C["Campaign request"] --> SEG["Segment query: user ids"]
  SEG --> CH["Split into chunks of 1000 users"]
  CH --> CQ["Chunk queue"]
  CQ --> FW["Fan-out workers"]
  FW --> CP["Checkpoint per chunk"]
  FW --> IN["Intake log, bulk priority"]
  IN --> ORCH["Orchestrator, same path as single sends"]
```

- The segment is resolved to user IDs in pages (for example 1,000 per chunk: 20,000 chunks for 20 M users).
- Each chunk is a message. Fan-out workers process chunks in parallel and record a **checkpoint**, so a crash restarts only unfinished chunks.
- Each recipient gets a deterministic idempotency key, `campaign_id + user_id`, so a replayed chunk does not double-send.
- Campaign throughput is **throttled** to the target window (20 M in 30 minutes is about 11,100/s), not "as fast as possible", which protects providers and our own downstream services such as the web servers that receive the click-through traffic.
- Campaign sends go through the **same orchestrator**, so preferences, caps and quiet hours apply. Campaigns are where a missed opt-out check causes legal trouble.

```anim
{
  "type": "bars",
  "title": "Peak push load against worker capacity",
  "unit": "pushes/s",
  "frames": [
    {
      "bars": [
        {
          "label": "Normal peak",
          "value": 20300
        }
      ],
      "caption": "Normal peak push is about 20,300 per second."
    },
    {
      "bars": [
        {
          "label": "Normal peak",
          "value": 20300
        },
        {
          "label": "Plus campaign",
          "value": 31400
        }
      ],
      "highlight": [
        "Plus campaign"
      ],
      "caption": "A throttled campaign adds about 11,100 per second, for 31,400 in total."
    },
    {
      "bars": [
        {
          "label": "Normal peak",
          "value": 20300
        },
        {
          "label": "Plus campaign",
          "value": 31400
        },
        {
          "label": "8 workers",
          "value": 32000
        }
      ],
      "highlight": [
        "8 workers"
      ],
      "caption": "At 4,000 pushes per second each, 8 workers only just cover it."
    },
    {
      "bars": [
        {
          "label": "Normal peak",
          "value": 20300
        },
        {
          "label": "Plus campaign",
          "value": 31400
        },
        {
          "label": "8 workers",
          "value": 32000
        },
        {
          "label": "12 workers",
          "value": 48000
        }
      ],
      "highlight": [
        "12 workers"
      ],
      "caption": "Running 12 workers leaves headroom for retries and a lost zone."
    }
  ]
}
```

Notice that throttling the campaign to its 30-minute window is what keeps the combined load inside a 12-worker fleet.

### Preferences, quiet hours, caps and dedup

These checks run for every notification, so they must be fast and correct.

- **Preferences** are read from a cache in front of the preferences table (cache hit ratio is high because the data is small and changes rarely). On a change, the write path updates the table and deletes the cache entry. Legal opt-outs (for example a one-click unsubscribe from an email, using the `List-Unsubscribe-Post` header from RFC 8058) are written through immediately and confirmed before the next bulk send. Large mailbox providers have required one-click unsubscribe for bulk senders since 2024, so treat it as mandatory for marketing email.
- **Quiet hours** need the user's time zone. If a `normal` notification arrives at 23:30 local time and quiet hours are 22:00 to 08:00, the orchestrator sets the delivery to `Scheduled` for 08:00 local plus a random spread of a few minutes, so a whole time zone does not wake to a synchronized burst. `critical` bypasses quiet hours.
- **Frequency caps** use per-user counters with a TTL (for example `cap:u_51023:social:2026113010` incremented per send, limit 3 per hour). When the cap is hit, lower-value notifications are suppressed or folded into a digest.
- **Content dedup**: some senders emit the same event twice. A short-lived key such as `hash(user_id, template, key fields)` with a 10-minute TTL catches near-duplicates that have different idempotency keys.

## Bottlenecks and failure modes

| Failure | Effect | Mitigation |
|---|---|---|
| Push provider outage | Push deliveries pile up in `Retrying` | Circuit breaker; bounded retries; backlog drains on recovery; in-app copy still delivered |
| SMS provider outage | OTPs fail | Secondary SMS provider with automatic failover; offer email or authenticator app fallback |
| Campaign and peak coincide | Queue lag grows | Bulk queues have capped worker pools and can be paused; critical pools untouched |
| Orchestrator cache miss storm | Preferences DB overload | Request coalescing; warm caches on deploy; DB read replicas |
| Poison message | A bad template crashes a consumer repeatedly | Catch render errors per message; send to dead-letter queue after N failures; do not block the partition |
| Hot user | A user with 5,000 followers triggers a burst | Frequency caps and digests, applied before rendering |
| Stale device tokens | Wasted sends, provider penalties | Act on 410 and `UNREGISTERED` immediately; expire tokens unseen for months |
| Duplicate sends after relay restart | User sees two copies | Deterministic delivery IDs; idempotent upserts; collapse IDs |
| Webhook flood | Receipts for 20 M emails arrive at once | Webhook receiver only enqueues; status updates are batched |

Monitor the pipeline with **age of oldest message per queue** (lag in seconds is more useful than queue length) and **end-to-end latency per priority**: time from API accept to provider `Sent`. Alert on the critical path SLO burn rate ([Observability](../../lessons/22-observability/index.md), [Reliability, SLOs and error budgets](../../lessons/21-reliability-slos-and-error-budgets/index.md)).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Replicated log (partitioned by user) for intake | Per-user ordering, replay, high throughput | Partition-level head-of-line blocking; consumer group management | High volume, need replay and ordering |
| Message queue with per-message acks for channel delivery | Per-message retries, visibility timeouts, DLQs | No replay of history; weaker ordering | Independent delivery tasks with retries |
| Outbox plus relay | No lost or phantom messages | Extra table and relay process | The API writes to a database first (our case) |
| Direct publish from the API | Simpler | Lost messages on crash between write and publish | Losing an occasional notification is fine |
| Render at orchestrator | Consistent content, auditable | Larger messages in queues | Most cases |
| Render at worker | Smaller messages, late binding | Harder to audit what was sent | Very large campaigns with heavy templates |
| Build the platform | Control, cost at scale, unified preferences | A team to run it | Many teams and channels |
| Buy a notification service | Fast to start | Per-message fees, less control | Early stage, few channels |

We use **both** messaging styles, each where it fits: a log for intake, where ordering and replay matter, and queues with per-message acknowledgement for channel delivery, where each message retries independently. [Asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) compares these in depth.

## Evolution

**At 10× (5 B notifications/day, about 300,000/s at peak).**

- Partition the delivery store and intake log further; scale workers horizontally (they are stateless).
- Move preference and cap checks fully into memory caches with change-data-capture from the source tables.
- Introduce **digests** as a first-class feature: many low-value events per user become one summary, which cuts volume and improves user experience at the same time.
- Negotiate higher provider limits and spread email across several sending domains and IP pools.

**At 100× (global, many regions).**

- Run the pipeline per region, with users homed to a region. Preferences replicate globally; deliveries stay regional ([Multi-region architecture](../../lessons/26-multi-region-architecture/index.md)).
- Split into **cells** by user ID range so a bad template or poison message affects a fraction of users ([Architecture styles](../../lessons/27-architecture-styles/index.md)).
- Add ranking: decide not just whether a notification is allowed, but whether it is worth sending now, based on predicted engagement. That is a product decision with a big systems footprint.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Channels; who sends; preferences and legal opt-outs; priorities; campaign size; latency for OTP; duplicates tolerance |
| 5–10 | Estimate | 500 M/day, 29,000/s peak, 11,100/s campaign; channel split; SMS cost; 500 GB/day of logs |
| 10–14 | API | Async `POST /v1/notifications` with idempotency key, returning 202; campaigns; preferences; device registration; webhooks |
| 14–19 | Data | Notifications, deliveries with a state machine, preferences, devices; partition by user |
| 19–26 | High level | Outbox, intake log, orchestrator, scheduler, per-priority queues, workers, providers, webhooks |
| 26–40 | Deep dives | Never-drop chain and the ambiguous provider call; priority isolation and provider rate limits; campaign fan-out with checkpoints |
| 40–45 | Wrap-up | Failure table highlights; metrics (oldest message age); 10× digests, 100× regions and cells |

Likely follow-ups:

- **"Can you guarantee exactly-once delivery?"** No, not to an external provider over a network. We guarantee at-least-once processing, make every internal step idempotent, and use collapse IDs and provider idempotency features to make duplicates rare and harmless.
- **"How do you keep notifications for one user in order?"** Partition the intake log by `user_id`. Ordering across channels is not guaranteed and usually not needed; within the in-app inbox, sort by creation time.
- **"What if a user changes preferences while a campaign is running?"** The orchestrator reads preferences at send time, not at campaign creation. The cache entry is deleted on update, so the next chunk sees the change.

## Further reading

- [Apple: Sending notification requests to APNs](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns): request headers such as `apns-collapse-id` and `apns-priority`, and the meaning of response codes including 410.
- [Firebase Cloud Messaging documentation](https://firebase.google.com/docs/cloud-messaging): message types, collapse keys, and error codes such as `UNREGISTERED`.
- [RFC 8030: Web Push](https://www.rfc-editor.org/rfc/rfc8030): how browsers receive push messages through a push service, including TTL and urgency.
- [RFC 8058](https://www.rfc-editor.org/rfc/rfc8058): the one-click unsubscribe header for bulk email.
- [Transactional outbox pattern](https://microservices.io/patterns/data/transactional-outbox.html): a clear description of publishing events reliably from a database write.
- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/): a first-party explanation of why jitter matters for retry storms.
