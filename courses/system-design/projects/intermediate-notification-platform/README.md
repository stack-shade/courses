---
title: "Intermediate project: notification platform"
slug: intermediate-notification-platform
order: 2
stage: B
summary: "Design and build a multi-channel notification platform with queues, workers, retries, idempotency, rate limits, user preferences and delivery tracking."
level: intermediate
estimatedHours: 20
status: draft
prerequisites:
  - 08-caching
  - 09-traffic-management-and-load-balancing
  - 10-application-architecture-and-concurrency
  - 11-asynchronous-processing
  - 12-replication-and-partitioning
  - 14-security-fundamentals
lastReviewed: 2026-11-29
---

## Brief

An e-commerce company sends notifications from a dozen services: order confirmations, shipping updates, password resets, price-drop alerts and weekly digests. Each team calls email and SMS providers directly. The results: duplicate messages, password resets that arrive 20 minutes late during sales, users who opted out still getting promotions, and no one able to answer "did this user receive the message?".

You will design and build one shared **notification platform**. It takes one API call from a product service and handles templating, user preferences, prioritization, rate limiting, delivery through pluggable channels, retries and status tracking.

This project combines Stage B: queues and workers ([Asynchronous processing](../../lessons/11-asynchronous-processing.md)), caching ([Caching](../../lessons/08-caching.md)), partitioning ([Replication and partitioning](../../lessons/12-replication-and-partitioning.md)) and security ([Security fundamentals](../../lessons/14-security-fundamentals.md)). [Lab 06](../../labs/06-queue-workers-and-retries.md) is a direct warm-up. Read the [notification service case study](../../case-studies/04-notification-service.md) after milestone 2.

### Alternative intermediate projects

If notifications do not interest you, pick one of these instead. Keep the same deliverables, milestones and rubric, and adapt the requirements. Tell your reviewer which one you chose.

- **Media upload pipeline**: resumable uploads to object storage, virus scan, thumbnail and transcode jobs on a queue, processing status, and a CDN for delivery. Focus on large objects, job idempotency and storage cost. See [Search, media and object storage](../../lessons/13-search-media-and-object-storage.md) and the [video streaming case study](../../case-studies/08-video-streaming.md).
- **Social feed**: posts, follows and a home timeline. Compare fan-out on write with fan-out on read, handle celebrity accounts, and cache timelines. See the [news feed case study](../../case-studies/05-news-feed.md).
- **Search service**: ingest documents through a queue, build an inverted index, serve ranked queries with filters and autocomplete, and keep the index fresh. See [Search, media and object storage](../../lessons/13-search-media-and-object-storage.md) and the [search autocomplete case study](../../case-studies/09-search-autocomplete.md).

## Requirements

### Functional

- **F1** Send API: `POST /v1/notifications` with `{ "userId", "type", "templateId", "data", "channels"?: ["email","sms","push","in_app"], "priority": "critical"|"normal"|"bulk", "idempotencyKey" }`. It returns `202 Accepted` with a `notificationId`.
- **F2** Idempotency: the same `idempotencyKey` from the same caller within 24 hours returns the original `notificationId` and does not send again.
- **F3** Preferences: users can opt out per channel and per notification type. Transactional types (password reset, security alert) ignore marketing opt-outs but still respect a hard channel block. Quiet hours delay `bulk` messages but never `critical` ones.
- **F4** Templates: versioned templates with variables. Rendering fails clearly when a variable is missing.
- **F5** Channels: at least two channel adapters behind a common interface (for example email and in-app). Use fake providers that you can configure to fail, slow down or rate-limit you.
- **F6** Status: `GET /v1/notifications/{id}` returns per-channel status (`queued`, `sent`, `delivered`, `failed`, `suppressed`) with timestamps and attempt counts.
- **F7** Bulk: one request can target a segment of up to 1 million users (`segmentId`). It fans out asynchronously without delaying critical messages.

### Non-functional

- **N1** Critical messages (password reset) reach the provider within 5 s at p99, even while a 1-million-user bulk campaign is running.
- **N2** At-least-once delivery to providers, with no user-visible duplicates in the normal case (dedupe before the provider call, and use provider idempotency keys where they exist).
- **N3** Throughput target: 2,000 notifications/s sustained in your design and estimates. Demonstrate at least 200/s locally.
- **N4** Per-user rate limits (for example at most 3 marketing messages per day) and per-provider rate limits (respect provider quotas and `429` responses).
- **N5** Failures: a provider outage of 10 minutes must not lose messages, must not block other channels, and must drain without a retry storm afterwards.
- **N6** Security and privacy: authenticate callers (API keys or mTLS with per-service scopes), do not log message bodies that contain personal data, and keep an audit trail of who sent what.

## Deliverables

1. **Design document** based on the [design doc template](../../templates/design-doc.md), 8 to 12 pages, with:
   - Estimates: messages per day by priority and channel, peak fan-out rate, queue depth during a bulk campaign, and storage for 90 days of status records.
   - A Mermaid component diagram and a sequence diagram for one critical message, each followed by a "what to notice" sentence.
   - Queue topology: how priorities stay isolated (separate queues, weighted consumers or partitions) and why.
   - Data model for notifications, attempts, preferences, templates and idempotency keys, with partition keys.
   - Failure-mode table: provider down, provider slow, worker crash mid-send, duplicate delivery, poison message, database failover.
2. **At least two ADRs** using the [ADR template](../../templates/adr.md). Suggested topics: queue technology, priority isolation, where dedupe happens.
3. **Working system**: API service, queue (a real broker such as Redis Streams, RabbitMQ or Kafka, or a database-backed queue), workers, two fake channel providers with fault injection, and a status store. It starts with one command.
4. **Tests**: idempotency, preference rules, retry and DLQ behaviour, and template rendering.
5. **Load and isolation test**: start a bulk campaign of at least 100,000 messages, then send 100 critical messages during it. Report the critical p50, p99 and maximum time to provider, plus overall throughput.
6. **Failure test**: make one fake provider fail for 2 minutes during load. Show queue depth, retries and the drain afterwards, as a chart or a table at 10-second intervals.
7. **Runbook** of one page: what to do when the DLQ grows, when a provider is down, and when a caller floods the API.

## Milestones

| # | Milestone | Output | Suggested time |
|---|---|---|---|
| 1 | Scope and estimate | Requirements, non-goals, estimate table | 2 h |
| 2 | Design | Diagrams, queue topology, data model, ADRs | 4 h |
| 3 | Core path | Send API with idempotency, a queue, one worker and one channel; status endpoint | 5 h |
| 4 | Policies | Preferences, quiet hours, rate limits, templates, second channel | 4 h |
| 5 | Resilience | Retries with jittered backoff, DLQ, provider fault injection, circuit breaker per provider | 3 h |
| 6 | Prove it | Isolation test, failure test, runbook, finished doc | 2 h |

## Evaluation rubric

Score each criterion from 0 to 4 and multiply by the weight. 100 points in total. 70 or more is a pass. 85 or more is strong.

| Criterion | Weight | 0-1 (missing / weak) | 2 (adequate) | 3-4 (strong) |
|---|---|---|---|---|
| Requirements and estimates | 3 | Few numbers | Volumes and throughput | Volumes by priority and channel, peak fan-out, queue depth, storage, each with a formula |
| Architecture and queue topology | 4 | Single queue, no isolation reasoning | Priority isolation exists | Isolation is justified and proven by the isolation test; back-pressure and consumer scaling explained |
| Delivery semantics | 4 | Duplicates or lost messages possible and not discussed | Idempotency key at the API | End-to-end argument covering API dedupe, worker dedupe before send, provider idempotency, crash windows named |
| Policies | 3 | Preferences ignored | Opt-outs work | Transactional and marketing rules, quiet hours, per-user and per-provider rate limits all tested |
| Resilience | 4 | Retries missing or immediate | Backoff and DLQ | Jittered backoff, retry budget or breaker per provider, failure test shows a clean drain with no storm |
| Implementation quality | 3 | Does not run | Core path works | One-command start, tests pass, clear module boundaries, channel adapter interface |
| Security and privacy | 2 | None | Caller authentication | Scoped auth, PII-safe logging, audit trail, abuse limits on the API |
| Operations | 2 | No metrics | Some metrics | Queue depth, age, attempts and per-channel success metrics; runbook usable by someone else |

Total = sum of (score × weight). The maximum is `4 × 25 = 100`.

## Stretch goals

- Add a transactional outbox: product services write the notification request into their own database in the same transaction as the business change, and a relay publishes it.
- Add digesting: merge more than 5 `normal` notifications for the same user within 10 minutes into one message.
- Track delivery and opens with provider webhooks. Verify webhook signatures and handle out-of-order and duplicate webhook events.
- Partition the status store by `userId` and show the query plan for "last 50 notifications for this user".
- Add a second region for the critical path only, and explain how you avoid sending a password reset twice during failover.

## Hints

- Separate *acceptance* (API writes a record and enqueues) from *delivery* (workers). The API should stay fast even when every provider is down.
- Put critical traffic on its own queue with its own workers. Weighted fair sharing of one queue still lets a 1-million-message backlog delay critical messages.
- Fan out bulk campaigns lazily: one job per segment page (for example 1,000 users), not 1 million jobs created up front.
- Dedupe has two layers. The API dedupes caller retries by `idempotencyKey`. Workers dedupe redeliveries with a per-(notification, channel) "sent" record written *before* the provider call, plus a provider idempotency key. Name the remaining crash window in your doc.
- Cache preferences and templates with short TTLs, and invalidate on change. They are read on every message and change rarely.
- Treat provider `429` as back-pressure, not as an error to retry immediately. Slow the consumer, honour `Retry-After` and add jitter ([Lab 08](../../labs/08-retries-backoff-and-jitter.md)).
