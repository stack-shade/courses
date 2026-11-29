---
title: "Notification Service"
slug: 04-notification-service
order: 4
summary: "Design a multi-channel notification platform (push, email, SMS, in-app) that respects user preferences, survives provider outages, avoids duplicates, and delivers campaign bursts without starving urgent messages."
level: intermediate
estimatedMinutes: 70
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 05-api-design, 11-asynchronous-processing, 15-partial-failure-timeouts-and-retries]
tags: [notifications, queues, idempotency, push, email, sms]
lastReviewed: 2026-11-29
---

## Problem

A food delivery app sends "your rider is 2 minutes away" as a push notification. A bank sends a one-time passcode by SMS. A social app sends a weekly digest email and a red badge in the app. Marketing wants to send a promotion to 50 million users at 6 pm. Each product team used to integrate directly with Apple, Google, an email provider and an SMS gateway, each with its own retries, templates and bugs. Users got the same message three times, or at 3 am, or after they had unsubscribed.

A central notification service accepts a request such as "notify user 42 that order 981 is arriving", decides which channels to use based on the user's preferences and devices, renders the content in their language, sends it through external providers, and records what happened. The hard parts are **asynchronous delivery at bursty volume**, **at-least-once semantics without visible duplicates**, **isolating urgent traffic from bulk traffic**, and **depending on external providers that fail and throttle**. The [Asynchronous processing](../lessons/11-asynchronous-processing.md) lesson supplies most of the building blocks; this case study composes them.

## Requirements

### Functional requirements

1. Producers (internal services) submit notifications for one user, a list of users, or a segment.
2. Channels: mobile push (APNs for iOS, FCM for Android), web push, email, SMS, and an in-app inbox.
3. Per-user preferences per category (for example `marketing`, `orders`, `security`) and per channel, plus quiet hours in the user's time zone.
4. Templates with variables and localisation; producers send data, not final text.
5. Priorities: `critical` (OTP, security alerts), `high` (transactional), `normal`, `bulk` (marketing).
6. Scheduling ("send at 9 am local time") and per-user frequency caps (for example at most 3 marketing pushes per day).
7. Delivery status per notification and channel: accepted, sent to provider, delivered (where the provider reports it), opened, failed.
8. In-app inbox: list, mark read, unread count.

### Non-functional requirements

1. Critical notifications: p99 from API accept to provider hand-off under 2 seconds, even during a bulk campaign.
2. Transactional notifications: p99 under 10 seconds.
3. Bulk campaigns: 50 million recipients within 30 minutes.
4. No notification silently lost after the API returns `202`. Duplicates are minimised and never more than one per channel under normal operation.
5. Availability of the ingestion API: 99.95%.

### Out of scope

Building an email server (MTA) or SMS carrier connections; the service uses third-party providers. Campaign authoring UI and audience analytics.

## Assumptions and estimates

### Numbered assumptions

1. 200 million registered users, 60 million daily active.
2. 1 billion notification deliveries per day across channels: push 70%, in-app 20%, email 9%, SMS 1%.
3. A bulk campaign targets up to 50 million users and must finish within 30 minutes; up to 4 large campaigns per day.
4. Each user has 1.5 push-capable devices on average.
5. A delivery log record is 500 bytes; an in-app inbox item is 1 KB.
6. Delivery logs are kept hot for 30 days and archived compressed (5:1) for 1 year. Inbox items are kept 90 days.
7. Data stores keep 3 replicas.
8. SMS costs about $0.008 per message on average across destinations (real prices vary widely by country); email about $0.0001 per message at volume; push is free from Apple and Google.

### Throughput

- Average deliveries: `1,000,000,000 ÷ 86,400 s = 11,574 deliveries/s`.
- Campaign burst: `50,000,000 users ÷ 1,800 s = 27,778 users/s`. With 1.5 devices and some users also getting an inbox item, assume 1.8 deliveries per user: `27,778 × 1.8 = 50,000 deliveries/s` on top of baseline.
- Design peak: `11,574 × 2 (daily peak) + 50,000 ≈ 73,000 deliveries/s`. Round to 75,000 per second.
- Per channel at design peak: push `75,000 × 0.7 = 52,500/s`, in-app `15,000/s`, email `6,750/s`, SMS `750/s`.

### Storage

- Delivery logs per day: `1 × 10^9 × 500 bytes = 500 GB/day`.
- Hot 30 days: `500 GB × 30 = 15 TB`, and `15 TB × 3 = 45 TB` replicated.
- Archive 1 year: `500 GB × 365 ÷ 5 = 36.5 TB` in object storage.
- Inbox: `200,000,000 in-app deliveries/day × 1 KB × 90 days = 18 TB`, and `54 TB` replicated.
- Device tokens: `200 million users × 1.5 devices × 300 bytes = 90 GB`. Preferences: `200 million × 500 bytes = 100 GB`. Both easily cacheable.

### Bandwidth to providers

- Push payloads are at most 4 KB (both APNs and FCM cap payloads at about 4 KB); average 1 KB. At 52,500 per second that is about `52.5 MB/s ≈ 420 Mbit/s` outbound.
- Emails average 50 KB with HTML: `6,750 × 50 KB = 337.5 MB/s ≈ 2.7 Gbit/s` at campaign peak. Email is the bandwidth-heavy channel.

### Money

- SMS: `1 × 10^9 × 1% = 10,000,000 SMS/day × $0.008 = $80,000/day`, about $2.4 million per month. SMS is the dominant cost and the reason SMS should be reserved for messages that need it.
- Email: `90,000,000 × $0.0001 = $9,000/day`.

## API

### Submit a notification

```http
POST /v1/notifications
Authorization: Bearer <service token>
Idempotency-Key: order-981-arriving
Content-Type: application/json

{
  "recipient": {"userId": "u_42"},
  "category": "orders",
  "priority": "high",
  "template": "order_arriving",
  "data": {"orderId": "981", "riderName": "Asha", "etaMinutes": 2},
  "channels": ["push", "inapp"],
  "ttlSeconds": 600,
  "collapseKey": "order-981-status"
}
```

```http
HTTP/1.1 202 Accepted

{"notificationId": "n_01JDZ8Q4W3K2", "status": "accepted"}
```

`ttlSeconds` tells the system to drop the message if it cannot be delivered in time (an ETA push 20 minutes late is worse than none). `collapseKey` lets newer messages replace older ones on the device and in the queue. A repeated request with the same `Idempotency-Key` within 24 hours returns the same `notificationId` without sending again.

### Campaigns

```http
POST /v1/campaigns
{
  "segmentId": "seg_lapsed_30d",
  "category": "marketing",
  "priority": "bulk",
  "template": "winter_sale",
  "sendAt": {"localTime": "18:00", "timezoneMode": "recipient"},
  "throttlePerSecond": 30000
}
→ 202 {"campaignId": "c_8812", "estimatedRecipients": 48211934}
```

### Status, inbox and preferences

```http
GET /v1/notifications/n_01JDZ8Q4W3K2
→ {"notificationId": "...", "deliveries": [
     {"channel": "push", "deviceId": "d_1", "status": "delivered_to_provider", "at": "2026-11-29T18:00:01Z"},
     {"channel": "inapp", "status": "stored", "at": "2026-11-29T18:00:00Z"}]}

GET  /v1/users/u_42/inbox?cursor=...&limit=20
POST /v1/users/u_42/inbox/read      {"ids": ["i_77", "i_78"]}
GET  /v1/users/u_42/preferences
PUT  /v1/users/u_42/preferences     {"marketing": {"push": false, "email": true}, "quietHours": {"start": "22:00", "end": "08:00", "tz": "Asia/Kolkata"}}
POST /v1/devices                     {"userId": "u_42", "platform": "ios", "token": "<apns token>", "appVersion": "8.4.1"}
```

## Data model

| Store | Key | Fields | Access pattern |
| --- | --- | --- | --- |
| `notifications` (wide-column or sharded SQL) | `notification_id` | producer, user_id, category, priority, template, data JSON, created_at, idempotency_key | Insert once; read for status |
| `idempotency` (KV with TTL) | `(producer, idempotency_key)` | notification_id | Conditional put; TTL 24 h |
| `deliveries` | partition `notification_id`, cluster `(channel, device_id)` | status, provider_message_id, attempts, last_error, timestamps | Upsert per state change; read by notification |
| `deliveries_by_user` | partition `user_id`, cluster `created_at DESC` | notification_id, channel, status | Support tools: "what did we send this user" |
| `devices` | partition `user_id`, cluster `device_id` | platform, token, app_version, last_seen, valid | Read all devices for a user; invalidate a token |
| `preferences` | `user_id` | per-category/channel opt-ins, quiet hours, locale, time zone | Point read on every delivery (cached) |
| `frequency_counters` (Redis) | `fc:{user_id}:{category}:{yyyymmdd}` | integer, TTL 2 days | Increment and compare |
| `inbox` | partition `user_id`, cluster `created_at DESC, item_id` | title, body, deep link, read flag | Paginate newest first; unread count kept as a counter |
| `templates` (SQL) | `(template_id, version, locale)` | subject, body, channel variants | Read-mostly, cached in workers |

Delivery state changes are frequent writes keyed by ID, a natural fit for a wide-column store such as Cassandra or DynamoDB. Templates and campaign definitions are small and relational.

## High-level design

```mermaid
flowchart LR
    P[Producer services] --> API[Ingestion API<br/>validate, idempotency]
    CAMP[Campaign scheduler] --> SEG[Segment expander]
    SEG --> Q0
    API --> Q0[[Accepted topic<br/>by priority]]
    Q0 --> ROUTER[Router<br/>preferences, quiet hours,<br/>frequency caps, devices]
    ROUTER --> QP[[push-critical / push-bulk]]
    ROUTER --> QE[[email-high / email-bulk]]
    ROUTER --> QS[[sms-critical]]
    ROUTER --> QI[[inapp]]
    QP --> WP[Push workers] --> APNS[APNs / FCM / Web Push]
    QE --> WE[Email workers] --> ESP[Email providers A/B]
    QS --> WS[SMS workers] --> SMS[SMS providers A/B]
    QI --> WI[Inbox writer] --> INBOX[(Inbox store)]
    WP & WE & WS --> DLOG[(Delivery log)]
    APNS & ESP & SMS -. callbacks / feedback .-> FB[Feedback ingester] --> DLOG
    FB --> DEV[(Devices)]
```

Notice that each channel and priority has its own queue and worker pool, so a 50-million-user marketing campaign can fill `push-bulk` while `push-critical` stays empty and fast.

### Critical path: a transactional push

```mermaid
sequenceDiagram
    participant S as Order service
    participant A as Ingestion API
    participant K as Accepted topic
    participant R as Router
    participant Q as push-high queue
    participant W as Push worker
    participant X as APNs / FCM
    S->>A: POST /v1/notifications (Idempotency-Key)
    A->>A: conditional put idempotency key
    A->>K: append event (acks from replicas)
    A-->>S: 202 notificationId
    K->>R: consume
    R->>R: load prefs + devices (cache), check quiet hours, caps
    R->>Q: one message per device (delivery_id = notif + device)
    Q->>W: consume
    W->>W: check delivery_id not already sent
    W->>X: send (HTTP/2), apns-collapse-id / collapse_key, expiration
    X-->>W: 200 (or 410 / UNREGISTERED)
    W->>W: record status, mark delivery_id sent
    W-->>Q: ack
```

Notice that the API returns only after the event is durably in the topic, which is what makes "no loss after 202" true; everything after that point can retry.

## Deep dives

### Deep dive 1: at-least-once delivery without visible duplicates

Queues such as Kafka, SQS and RabbitMQ give **at-least-once** delivery: a worker can crash after sending to the provider but before acknowledging the message, and the message is redelivered. Exactly-once delivery to an external provider over a network is not achievable in general, because the worker cannot know whether a timed-out request reached the provider. The design aims for **effectively once** by deduplicating at every boundary:

1. **Producer to API.** The `Idempotency-Key` is stored with a conditional put. A producer retrying after a timeout gets the same `notificationId`.
2. **Router fan-out.** Each per-channel message has a deterministic `delivery_id = hash(notification_id, channel, device_id)`. If the router is redelivered the same notification, it emits the same delivery IDs.
3. **Worker to provider.** Before sending, the worker checks a dedup record (`SET delivery_id NX` with a 24-hour TTL in Redis, or a conditional write on the `deliveries` row from `queued` to `sending`). After a success it writes `sent`. On redelivery, a `sent` record means ack and skip. A `sending` record older than the provider timeout means the outcome is unknown.
4. **Unknown outcomes.** For push, resending is mostly harmless because the same collapse ID replaces the earlier notification on the device. Many email and SMS APIs accept a client reference or idempotency key; use it where offered. Otherwise choose per category: for OTPs, resend (a duplicate code is better than none); for marketing, do not.

This is the same idempotent-consumer pattern described in [Asynchronous processing](../lessons/11-asynchronous-processing.md) and the retry discipline from [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).

### Deep dive 2: priorities, campaigns and back-pressure

A single shared queue fails the latency requirement: if 50 million marketing messages are ahead of an OTP, the OTP waits 30 minutes. The design uses **separate queues per channel and priority with dedicated consumer capacity**:

- `critical` queues have reserved workers and are never shared with bulk. They are tiny (OTP volume is perhaps 100 per second) and over-provisioned.
- `high` and `normal` share a pool, weighted so `high` is drained first.
- `bulk` gets whatever capacity remains, up to the campaign's `throttlePerSecond`.

**Campaign expansion.** A segment of 48 million users is not one message. The segment expander pages through the segment in chunks of 1,000 users and publishes chunk messages. Routers turn chunks into per-device deliveries. Expansion is resumable: progress is checkpointed per chunk, so a crash restarts from the last checkpoint instead of resending everything. For "6 pm in the recipient's time zone", the expander buckets users by time zone and schedules each bucket separately, which also spreads load across the day.

**Provider throttling.** Providers enforce their own limits (an email provider may allow a few thousand messages per second per account; carriers throttle SMS per sender number). Workers use a token bucket per provider account ([Rate limiter](03-rate-limiter.md)). When a provider returns `429` or slows down, workers back off with jitter, the queue grows, and the system absorbs the backlog. That is the point of the queue: it converts a burst the provider cannot take into a longer flat line it can.

**TTL and collapse.** Messages carry an expiry. A worker that dequeues an ETA push after its `ttlSeconds` drops it and records `expired`. Collapse keys mean that if three "order status" updates for the same order are queued, only the newest needs sending; the router can keep a small "latest version per collapse key" map and skip superseded messages.

### Deep dive 3: preferences, quiet hours, frequency caps and provider failover

The router makes per-recipient decisions in a fixed order, cheapest checks first:

1. **Hard suppression.** Global unsubscribes, email bounces, SMS opt-outs (`STOP` replies), and legal holds. These lists are authoritative and checked even for `critical` except where law permits (security alerts).
2. **Category and channel preferences.** `marketing.push = false` drops the push delivery.
3. **Quiet hours.** For non-critical messages in quiet hours, either delay to the end of quiet hours (scheduled re-enqueue) or drop if the TTL would expire.
4. **Frequency caps.** `INCR fc:{user}:{category}:{day}`; if the result exceeds the cap, drop and record `capped`. Increment only when the delivery is actually queued, to avoid counting suppressed sends.
5. **Channel fallback.** If the user has no valid push token, a transactional message may fall back to email or SMS, according to the template's fallback chain.

Preferences and devices are read on every delivery: 75,000 reads per second at peak. They are cached in the router with short TTLs (60 seconds) and invalidated by change events, so a user who turns off marketing sees the change within a minute ([Caching](../lessons/08-caching.md)).

**Provider failover.** Email and SMS each use two providers. Workers track per-provider error rates and latency; a circuit breaker opens when errors exceed a threshold, and traffic moves to the secondary. Failover for SMS has a subtlety: sender IDs and numbers are registered per provider and country, so the secondary must be pre-provisioned. For push there is no alternative provider (only APNs reaches iOS devices), so the answer to an APNs outage is to queue with TTLs and drop what expires.

**Token hygiene.** APNs returns `410 Unregistered` and FCM returns `UNREGISTERED` for tokens that are no longer valid (app uninstalled). The feedback ingester marks those tokens invalid. Without this, a growing fraction of sends go to dead tokens; providers may throttle senders who keep doing so.

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Ingestion | Async, `202` after durable append | Synchronous send in request | Provider latency and outages would leak into producers |
| Queue topology | Per channel and priority | One shared queue with priority field | Head-of-line blocking; brokers rarely support true priority at scale |
| Broker | Kafka for accepted topic, per-channel queues on Kafka or SQS | RabbitMQ throughout | Either works; Kafka chosen for replay of the accepted topic during incident recovery |
| Dedup | Delivery ID with conditional state change | Rely on queue exactly-once features | Broker exactly-once does not extend to external providers |
| Campaign fan-out | Chunked, checkpointed expansion | Load all recipients into the queue at once | Huge enqueue spike and no resumability |
| Delivery log store | Wide-column, TTL 30 days | Relational | 1 billion rows per day of write-heavy, key-addressed data |
| Providers | Two per channel where possible | Single provider | Single provider outage stops a channel |

## Bottlenecks and failure modes

- **Provider outage.** Queues grow. Critical traffic fails over; bulk waits. Alert on queue age, not only depth: 1 million messages is fine if they are 5 seconds old.
- **Poison messages.** A template that fails to render for one locale crashes workers repeatedly. After N attempts, move the message to a dead-letter queue and alert; never block the partition.
- **Router cache stampede** when preferences cache restarts during a campaign. Warm caches before campaigns and use request coalescing.
- **Hot users.** A user who follows 10,000 accounts on a social app generates thousands of notifications per hour. Aggregate into digests ("Asha and 37 others liked your post") with a per-user aggregation window.
- **Campaign runaway.** A bug targets all 200 million users instead of a 1 million segment. Require approval for campaigns above a size threshold, show the recipient count before sending, and provide a kill switch that drops queued messages for a campaign ID.
- **Duplicate storms after failover.** If the dedup store is lost, redelivered messages are resent. Keep the dedup state in a replicated store and prefer collapse keys for push.
- **Time zone bugs.** Daylight saving transitions cause "9 am" to happen twice or never. Use the IANA time zone database and test transition days.

## Security and abuse

1. **Authenticated producers.** Only internal services with scoped credentials can call the API; each producer is allowed specific categories and templates. A compromised low-trust service must not be able to send security alerts.
2. **Template injection.** Data values are escaped for the channel (HTML escaping in email, length limits in SMS). Templates are reviewed and versioned; producers cannot send raw HTML.
3. **Phishing risk.** Links in notifications use the company's own domains, signed with expiry. SMS OTPs include the domain-bound format that lets phones autofill only on the right app or site.
4. **SMS pumping fraud.** Attackers trigger OTP sends to premium-rate numbers they control and share the revenue. Defences: rate limits per phone number, prefix and IP; country allowlists; anomaly alerts on SMS spend per hour; CAPTCHA before OTP for unauthenticated flows.
5. **Email authentication.** Publish SPF, DKIM and DMARC for sending domains; large mailbox providers require them for bulk senders, along with one-click unsubscribe (RFC 8058).
6. **Privacy.** Push payloads pass through Apple and Google; do not include sensitive content in them. Send a generic alert and let the app fetch details. Web Push payloads are encrypted end to end (RFC 8291).
7. **Device token theft.** Tokens alone cannot send pushes (sending requires the app's provider credentials), but leaked provider credentials can. Store APNs keys and FCM service account credentials in a secrets manager and rotate them ([Security fundamentals](../lessons/14-security-fundamentals.md)).

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Ingestion API availability | 99.95% |
| Critical: accept to provider hand-off p99 | under 2 s |
| Transactional: accept to provider hand-off p99 | under 10 s |
| Campaign completion | 99% of campaigns finish within 1.2x their planned window |
| Loss | 0 accepted notifications without a terminal status after 24 h |

### Metrics and alerts

- Queue depth and **oldest message age** per queue (alert when `critical` age exceeds 2 s or `high` exceeds 10 s).
- Provider latency, error rate and throttling responses, per provider and channel; circuit-breaker state.
- Outcome mix per channel: sent, failed, suppressed, capped, expired, invalid token. A sudden rise in `invalid token` suggests a token registration bug in a new app version.
- Duplicate detector hits (redeliveries caught) per minute.
- Email bounce and complaint rates (mailbox providers penalise senders whose complaint rates rise), SMS spend per hour, opt-out rate per campaign.
- A reconciliation job that finds notifications without a terminal status after 24 hours.

### Cost drivers

1. **SMS** at about $80,000 per day dominates. Moving OTPs to push or authenticator apps where possible, and using SMS only as a fallback, saves the most money.
2. **Email provider fees and egress** (about 2.7 Gbit/s at campaign peak).
3. **Storage** of delivery logs (45 TB hot) and inboxes (54 TB). Shorter hot retention or storing only terminal states reduces it.
4. **Compute** for routers and workers, which scale with campaign peaks; autoscale on queue age and keep a warm floor for critical queues.

## Evolution

**At 10x (10 billion deliveries per day).** Campaign peaks reach 500,000 deliveries per second. Partition queues by user ID hash to spread load and keep per-user ordering. Provider account limits become binding, so negotiate dedicated capacity or add providers. Delivery logs at 5 TB per day push toward storing only final states in the hot store and sending intermediate events to the analytics pipeline.

**At 100x or multi-region.** Run ingestion and routing in several regions, with users homed to a region for preferences and inbox data ([Multi-region architecture](../lessons/22-multi-region-architecture.md)). Machine-learned send-time optimisation and channel selection replace static rules: choose the channel and hour each user is most likely to engage with, under global frequency caps. The platform becomes a product with its own tenancy model for internal teams, quotas per producer, and self-serve templates.

## Interview-style questions

1. Why does the ingestion API return `202 Accepted` instead of waiting for the provider?
<details><summary>Answer</summary>

Provider latency (hundreds of milliseconds to seconds) and outages would otherwise become the producer's problem, and producers would retry, multiplying load. Returning `202` after a durable append to a replicated topic gives the producer a guarantee (the notification will be processed) while the system absorbs bursts and outages with queues and retries.

</details>

2. A worker sends an SMS, then crashes before acknowledging the queue message. What happens and how do you limit the damage?
<details><summary>Answer</summary>

The queue redelivers the message to another worker. If the first worker had recorded `sent` before crashing, the second sees it and skips. If it crashed between the provider call and the state write, the state is `sending` and the outcome is unknown. For OTPs, resend; for marketing, mark as unknown and do not resend. Use provider-side idempotency references where offered to make the resend safe.

</details>

3. How do you stop a 50-million-user marketing campaign from delaying password reset emails?
<details><summary>Answer</summary>

Separate queues and worker pools per priority, with reserved capacity for critical traffic, and a throttle on the campaign itself. The provider account can also be split: transactional email on a separate sending account or IP pool so bulk reputation and throttling do not affect it.

</details>

4. A user says they got the same push three times. Where would you look?
<details><summary>Answer</summary>

Check the delivery records for that notification: one delivery ID per device or several? Several notification IDs means the producer sent three requests without an idempotency key, or with different keys. One notification with multiple sends of the same delivery ID means dedup failed (dedup store eviction, TTL too short, or the unknown-outcome path resent). Several devices registered for the same physical phone (stale tokens after reinstall) is another common cause; collapse IDs and token cleanup fix it.

</details>

5. Estimate the daily SMS cost and propose two ways to cut it.
<details><summary>Answer</summary>

1% of 1 billion is 10 million SMS per day; at $0.008 each that is $80,000 per day. Cut it by preferring push or in-app for users with active app sessions and falling back to SMS only on delivery failure, and by moving OTP to authenticator or passkey flows. Also block SMS pumping fraud, which can inflate spend sharply.

</details>

## Further reading

- [Apple: Sending notification requests to APNs](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns) — headers such as `apns-collapse-id`, `apns-expiration` and priority, and error responses.
- [Firebase Cloud Messaging documentation](https://firebase.google.com/docs/cloud-messaging) — message types, TTL, collapse keys and token management.
- [RFC 8030: Generic Event Delivery Using HTTP Push](https://www.rfc-editor.org/rfc/rfc8030) — the Web Push protocol.
- [RFC 8291: Message Encryption for Web Push](https://www.rfc-editor.org/rfc/rfc8291) — end-to-end encryption of Web Push payloads.
- [RFC 8058: Signaling One-Click Functionality for List Email Headers](https://www.rfc-editor.org/rfc/rfc8058) — the one-click unsubscribe standard.
- [Google: Email sender guidelines](https://support.google.com/mail/answer/81126) — authentication and complaint-rate requirements for bulk senders.
- [Apache Kafka documentation: delivery semantics](https://kafka.apache.org/documentation/#semantics) — what at-least-once and exactly-once mean inside a broker.
- Course lessons: [Asynchronous processing](../lessons/11-asynchronous-processing.md), [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).
