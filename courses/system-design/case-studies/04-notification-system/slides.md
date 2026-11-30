---
title: "Design a notification system"
subtitle: "Case study 4: reliable, prioritised, preference-aware delivery"
---

<!-- layout: title -->
# Design a notification system
Push, email, SMS and in-app: reliable, prioritised and respectful of users

???
Forty teams sending notifications forty different ways leads to spam, late one-time passwords and ignored opt-outs. In this case study we design one platform that every team calls. It is mostly a lesson in doing asynchronous work reliably.

---

<!-- layout: bullets -->
# What goes wrong without a platform
- OTP arrives 4 minutes late, stuck behind a campaign
- SMS outage times out payment requests
- 37 pushes in an hour, user uninstalls
- One team forgets the marketing opt-out

???
Each of these is a design bug, not bad luck. Shared queues cause head-of-line blocking. Synchronous provider calls couple our availability to theirs. Missing caps annoy users, and scattered preference checks break the law. A single platform fixes all four in one place.

---

<!-- layout: bullets -->
# Requirements
- Send to a **user**; the platform picks channels and devices
- Templates, localisation, categories and per-channel preferences
- Quiet hours, frequency caps, scheduled sends and campaigns
- OTP p95 under **5 s**; campaigns of 20 M in 30 min
- Never silently drop; duplicates rare

???
Callers name a user and a category, not a device. Everything about whether, when and where to deliver belongs to the platform. The tension to name early: never dropping and never duplicating conflict over unreliable networks, so we aim for at-least-once with deduplication.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **500 M/day**, about 29,000/s at peak
- **11,100/s** extra during a 20 M campaign
- **5 M SMS/day** at a hypothetical $0.008 is $40,000/day
- **500 GB/day** of notification log

???
Fifty million daily users at ten notifications each gives five hundred million a day. A campaign adds about eleven thousand per second. The SMS line is the eye-opener: even one percent of traffic is expensive, so SMS should be the channel of last resort.

---

<!-- layout: code -->
# An asynchronous send API
```http
POST /v1/notifications
Idempotency-Key: order-77341-shipped

{ "recipient": { "user_id": "u_51023" },
  "category": "orders",
  "template": "order_shipped",
  "data": { "order_id": "77341" },
  "priority": "normal" }

202 Accepted
{ "notification_id": "ntf_01JDX4Q8R6", "status": "accepted" }
```

???
The API stores the request and returns 202 quickly; delivery happens later. The idempotency key means a retried call returns the same notification instead of sending twice. Priority and category drive everything downstream: queues, caps, quiet hours and preferences.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  S["Services"] --> API["API plus outbox"]
  API --> IN["Intake log"]
  IN --> OR["Orchestrator"]
  OR --> Q["Priority queues"]
  Q --> W["Channel workers"]
  W --> P["Providers"]
  P --> WH["Webhooks"]
```
Each hop is a durable handoff.

???
The API writes the notification and an outbox row in one transaction. A relay publishes to an intake log partitioned by user. The orchestrator applies preferences, caps and dedup, renders templates, and puts deliveries on queues split by channel and priority. Workers call providers, and webhooks bring status back.

---

<!-- layout: diagram -->
# Delivery state machine
```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Suppressed
  Pending --> Scheduled
  Pending --> Sending
  Sending --> Sent
  Sending --> Retrying
  Retrying --> Failed
  Sent --> Delivered
```
Counts per state show where work is stuck.

???
Every delivery moves through explicit states. Suppressed means a preference, cap or dedup rule stopped it. Scheduled covers quiet hours and send-at times. Retrying loops back to sending with backoff until attempts run out. A dashboard of these counts per channel is the best debugging tool this system has.

---

<!-- layout: bullets -->
# Never drop, rarely duplicate
- **Outbox**: row and event commit together
- **Deterministic IDs**: notification plus channel plus device
- **Idempotent upserts** when a message is processed twice
- **Collapse IDs** so devices replace, not stack, duplicates
- No auto-retry of ambiguous OTP SMS

???
Every hop can fail after doing work but before recording it, so every hop must tolerate replays. The last hop, to an external provider, is genuinely ambiguous on a timeout. Collapse identifiers make duplicate pushes harmless, and for OTP SMS we prefer at-most-once because the user can simply request a new code.

---

<!-- layout: diagram -->
# The ambiguous provider call
```mermaid
sequenceDiagram
  participant W as Worker
  participant DB as Delivery store
  participant P as Provider
  W->>DB: Mark Sending
  W->>P: Send, collapse id = delivery id
  P--xW: Timeout
  W->>P: Retry with same collapse id
  P-->>W: 200 with message id
  W->>DB: Mark Sent
```

???
The first attempt times out, so the worker cannot know whether it was delivered. It retries with backoff and jitter, reusing the same collapse identifier, so the device shows one notification. Later, if the provider says a token is gone, with a 410 from APNs or UNREGISTERED from FCM, we mark the device invalid.

---

<!-- layout: compare -->
# Isolation by priority
## One shared queue
- OTP waits behind 20 M campaign sends
- Provider outage stalls everything
## Queues per channel and priority
- Dedicated worker pools as bulkheads
- Token bucket per provider, split by priority
- Circuit breaker and secondary SMS provider

???
Head-of-line blocking is the root cause of the late OTP. Separate queues and worker pools stop bulk work from consuming critical capacity. A shared token bucket keeps us inside each provider's limits, with a reserved share for critical traffic. Circuit breakers stop retries from piling onto a failing provider.

---

<!-- layout: anim -->
# Why the OTP was late

```anim
{
  "type": "array",
  "title": "Head-of-line blocking in one shared queue",
  "frames": [
    {
      "values": [
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "OTP"
      ],
      "pointers": {
        "head": 0
      },
      "highlight": [
        6
      ],
      "caption": "One shared push queue: a login OTP lands behind campaign sends."
    },
    {
      "values": [
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "OTP"
      ],
      "pointers": {
        "head": 3
      },
      "done": [
        0,
        1,
        2
      ],
      "highlight": [
        6
      ],
      "caption": "Workers drain in order, so the OTP waits for every bulk send ahead of it."
    },
    {
      "values": [
        "OTP",
        "|",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk"
      ],
      "pointers": {
        "critical": 0,
        "bulk": 2
      },
      "muted": [
        1
      ],
      "highlight": [
        0
      ],
      "caption": "Split the queues: push.critical gets its own reserved worker pool."
    },
    {
      "values": [
        "OTP",
        "|",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk",
        "bulk"
      ],
      "pointers": {
        "critical": 0,
        "bulk": 4
      },
      "muted": [
        1
      ],
      "done": [
        0,
        2,
        3
      ],
      "caption": "The OTP sends at once while the bulk backlog drains on its own."
    }
  ]
}
```

One queue means critical work waits behind bulk work.

???
Here is the late-OTP bug step by step. In one shared queue the OTP sits behind campaign sends, and workers drain strictly in order. Splitting queues by priority gives the OTP its own reserved workers. It goes out immediately while the bulk backlog drains separately.

---

<!-- layout: bullets -->
# Campaign fan-out
- Resolve the segment to user IDs in pages
- **Chunks of 1,000** users: 20,000 chunks for 20 M
- Checkpoint each chunk; restart only unfinished ones
- Key each send by `campaign_id + user_id`
- Throttle to **11,100/s**, through the same orchestrator

???
A campaign is one request that becomes twenty million deliveries, so we split it into resumable chunks. Deterministic keys make replayed chunks safe. Throttling to the target window protects providers and our own servers. And because campaigns use the same orchestrator, opt-outs and caps always apply.

---

<!-- layout: bullets -->
# Respecting the user
- **Preferences** cached, invalidated on change; legal opt-outs written through
- **One-click unsubscribe** for bulk email (RFC 8058)
- **Quiet hours** in local time, with a few minutes of spread
- **Caps** per user per category, excess folded into digests

???
These checks run on every send, so they live in memory caches. Unsubscribes must take effect before the next bulk send. Quiet hours release notifications in the morning with some random spread, so a whole time zone is not hit at once. Caps and digests turn noise into one useful summary.

---

<!-- layout: bullets -->
# Failure modes and growth
- **Poison message**: dead-letter it, never block the partition
- **Stale tokens**: act on 410 and `UNREGISTERED` at once
- **Watch**: age of oldest message per queue, not length
- **10×**: digests and CDC-fed caches; **100×**: regions and cells

???
A bad template must not stall every user on its partition, so failed messages go to a dead-letter queue. Dead tokens waste capacity and harm provider reputation. The most useful metric is the age of the oldest message, per queue and priority. At larger scale, digests cut volume, and regional cells limit blast radius.

---

<!-- layout: quiz -->
# Why use a transactional outbox in the send API?
- It makes provider calls exactly-once
- It stops a crash from losing or inventing events (correct)
- It removes the need for idempotent consumers
- It guarantees ordering across channels

???
The outbox commits the notification row and the event together, so a crash cannot leave one without the other. It does not make external calls exactly-once, and the relay can still publish twice, so consumers must stay idempotent. Ordering comes from partitioning the intake log by user, not from the outbox.

---

<!-- layout: recap -->
# Recap
- Async API with idempotency keys returns 202
- Outbox, log, orchestrator, priority queues, workers, webhooks
- At-least-once everywhere, idempotent everywhere, collapse IDs at the edge
- Separate pools and provider token buckets protect critical sends
- Preferences, quiet hours and caps belong to the platform

???
A notification platform is a chain of durable handoffs with an honest admission at the end: external delivery can be duplicated, so we make duplicates rare and harmless. Isolation by priority keeps one-time passwords fast, and centralised preferences keep users and regulators happy.
