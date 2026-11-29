---
title: "Asynchronous processing"
slug: 11-asynchronous-processing
order: 11
stage: B
module: building-blocks
summary: "Move slow or unreliable work off the request path with queues and logs, and make consumers survive retries, duplicates, poison messages and lag."
level: intermediate
estimatedMinutes: 55
status: draft
prerequisites: [05-api-design, 10-application-architecture-and-concurrency]
objectives:
  - "Compare message queues and append-only logs by delivery, retention and replay"
  - "Explain at-most-once, at-least-once and effectively-once delivery and what each costs"
  - "Design an idempotent consumer with retries, visibility timeouts and a dead-letter queue"
  - "Calculate consumer count and partition count from throughput and processing time"
  - "Diagnose consumer lag and ordering problems"
tags: [messaging, queues, streams, reliability]
related:
  - ../labs/06-queue-workers-and-retries.md
  - ../projects/intermediate-notification-platform/README.md
  - ../case-studies/04-notification-service.md
  - ../case-studies/08-video-streaming.md
  - ../case-studies/15-distributed-job-scheduler.md
slides: ../slides/11-asynchronous-processing.md
video: null
lastReviewed: 2026-11-29
---

# Asynchronous processing

## Why this matters

A user signs up for a photo-sharing app. The signup handler writes the user row, sends a welcome email through a third-party provider, generates three thumbnail sizes of the profile photo, updates a search index and posts an event to analytics. On a good day it takes 1.8 s. On a bad day the email provider takes 30 s to time out and the signup fails even though the account was created. A Monday-morning marketing campaign brings 50 signups per second, thumbnail generation saturates every CPU, and the login page slows down too.

Only the first step, writing the user row, has to happen before the user sees "Welcome". Everything else can happen a few seconds later. **Asynchronous processing** splits work into "must do now" and "can do soon", puts the second kind into a durable buffer, and lets separate workers process it at their own pace. The request path becomes fast and predictable; the slow, flaky work gets retries and its own capacity.

The price is a new class of problems: messages delivered twice, delivered out of order, never processed, or processed hours late. This lesson is about getting the benefit without being surprised by the price.

## Mental model

Think of the order rail in a restaurant kitchen. Waiters clip tickets onto the rail and go back to their tables; they do not stand in the kitchen waiting for the food. Cooks take tickets off the rail when they are free. If dinner rush brings tickets faster than cooks can work, the rail gets longer, but the waiters keep moving. If a cook drops a ticket, someone has to notice, or the table never gets fed.

Precisely: **asynchronous processing decouples a producer, which records that work should happen, from a consumer, which performs it later, through a durable intermediary (a broker).** The broker absorbs bursts, survives consumer crashes, and lets producers and consumers scale and fail independently.

Two families of broker:

- A **message queue** (RabbitMQ, Amazon SQS, ActiveMQ) hands each message to one consumer and deletes it once acknowledged. It is a to-do list.
- A **log** or **stream** (Apache Kafka, Amazon Kinesis, Apache Pulsar, Redis Streams) appends messages to an ordered, retained sequence. Consumers track their own position (offset) and can re-read. It is a ledger.

## How it works

### Producers, consumers and consumer groups

```mermaid
flowchart LR
  P1[Signup API] -->|publish user.created| T[(Topic: user-events<br/>partitions 0..3)]
  P2[Profile API] --> T
  T --> G1A[Email worker 1]
  T --> G1B[Email worker 2]
  T --> G2A[Thumbnail worker]
  T --> G3A[Search indexer]
  subgraph G1["Group: email"]
    G1A
    G1B
  end
  subgraph G2["Group: thumbnails"]
    G2A
  end
  subgraph G3["Group: search"]
    G3A
  end
```

Notice that each consumer group receives every message, while consumers within a group split the messages between them.

A **consumer group** is a set of consumers that share the work of one subscription. In a log, partitions are assigned to group members: with 4 partitions and 2 email workers, each worker owns 2 partitions. Different groups read the same log independently, so adding a new use (search indexing) never slows the old ones (email). In a queue, the equivalent is a fan-out: publish once to an exchange or topic, deliver a copy into one queue per subscriber.

### Queue versus log

| | Queue | Log / stream |
|---|---|---|
| After consumption | Message deleted | Message retained (hours to forever) |
| Replay | No | Yes: reset the offset |
| Ordering | Usually best-effort (FIFO queues are slower) | Strict within a partition |
| Parallelism | Add consumers freely | Capped by partition count per group |
| Per-message ack and retry | Native | Offset-based; one stuck message blocks its partition |
| Best for | Task distribution, jobs, per-item retries | Event streams, many subscribers, replay, ordered processing |

### Delivery semantics

Networks and processes fail at the worst moment: after a consumer did the work but before it told the broker. What happens next defines the delivery guarantee.

- **At-most-once.** Acknowledge (or commit the offset) before processing. A crash mid-processing loses the message. Fine for metrics samples or log lines you can afford to drop.
- **At-least-once.** Process, then acknowledge. A crash after processing but before the ack means the message is delivered again. This is the default you should assume; it means **duplicates will happen**.
- **Exactly-once** in the strict sense is not achievable end to end across independent systems over an unreliable network. What systems offer is **effectively-once**: at-least-once delivery plus an idempotent or transactional effect, so duplicates do not change the result. Kafka's transactions give effectively-once for read-process-write loops that stay inside Kafka; once you call an email provider or charge a card, you need your own idempotency.

### Idempotent consumers

An operation is **idempotent** if doing it twice has the same effect as doing it once. Ways to make consumers idempotent:

- **Natural idempotency.** "Set status = shipped" is idempotent; "add 1 to count" is not.
- **Deduplication table.** Each message carries a unique ID. In the same database transaction as the side effect, insert the ID into a `processed_messages` table with a unique constraint. If the insert conflicts, skip.
- **Idempotency keys on external calls.** Many payment and email APIs accept an idempotency key; pass the message ID so the provider deduplicates.
- **Conditional writes.** Apply an update only if the stored version is older than the message's version.

### Visibility timeouts, retries and dead-letter queues

In SQS-style queues, a received message becomes **invisible** to other consumers for a visibility timeout (default 30 s in SQS). If the consumer deletes it in time, it is gone. If the consumer crashes or exceeds the timeout, the message reappears and another consumer gets it. Set the timeout comfortably above the p99 processing time, or extend it while working; otherwise slow messages get processed twice in parallel.

**Retries** handle transient failures, but must back off: retrying immediately hammers a struggling dependency. Use exponential backoff with jitter (Lesson 15) and a maximum attempt count.

A **poison message** fails every time: malformed payload, a bug, a deleted user. Without a limit it retries forever, and in a log it blocks its whole partition. A **dead-letter queue (DLQ)** catches messages that exceed the maximum attempts (for example 5). Alert on DLQ depth, inspect the messages, fix the bug, then **redrive** them back to the main queue.

```mermaid
sequenceDiagram
  participant Q as Main queue
  participant W as Worker
  participant D as DLQ
  Q->>W: deliver msg (attempt 1)
  W--xQ: fails, no ack
  Note over Q: visibility timeout expires
  Q->>W: deliver msg (attempt 2..5, with backoff)
  W--xQ: fails
  Q->>D: move after maxReceiveCount = 5
  Note over D: alert, inspect, fix, redrive
```

Notice that the worker never explicitly moves the message; the broker does, after counting failed receives.

### Ordering and partitions

Global ordering across a busy topic would force everything through one consumer. Logs instead guarantee order **within a partition**. Choose the partition key so that messages which must stay in order share it: all events for `order_id=812` go to the same partition and are processed in sequence. Events for different orders can run in parallel.

Ordering breaks easily: retries on a separate retry queue reorder messages; multiple threads inside one consumer reorder within a partition; a producer retry without idempotence can duplicate or swap two writes. If ordering matters, design for it explicitly, or carry a version number and let consumers discard stale events.

### Consumer lag

**Lag** is how far consumers are behind producers: in a log, the latest offset minus the committed offset per partition; in a queue, the number of visible messages and the age of the oldest one. Age is the more useful alarm, because "100,000 messages behind" means nothing without the processing rate. Lag grows when the arrival rate exceeds the processing rate, and it only shrinks at the rate of spare capacity.

## Worked example

A notification system sends push notifications. Assumptions:

- Peak publish rate: 6,000 messages/s, sustained for 20 minutes after a breaking news alert.
- Each send calls a push provider: average 80 ms, mostly waiting on the network.
- Each worker process handles 20 concurrent sends.
- Normal rate: 500 messages/s.

**Step 1: throughput per worker.** By Little's Law, a worker with 20 concurrent sends at 80 ms each processes 20 / 0.08 s = 250 messages/s.

**Step 2: workers for peak.** 6,000 / 250 = 24 workers. With 25% headroom for retries and slow sends, 30 workers.

**Step 3: partitions.** In a log, at most one consumer per partition per group, so we need at least 30 partitions. Choosing 48 leaves room to grow to 48 workers without repartitioning, which is disruptive because it changes the key-to-partition mapping.

**Step 4: what if we run only 10 workers?** Capacity is 10 × 250 = 2,500 messages/s. The backlog grows at 6,000 − 2,500 = 3,500 messages/s, so after 20 minutes (1,200 s) the lag is 4,200,000 messages. When the rate drops back to 500 messages/s, spare capacity is 2,000 messages/s, so draining takes 4,200,000 / 2,000 = 2,100 s, about 35 minutes. With FIFO processing, the last alert of the burst waits behind 4,200,000 messages; at 2,500 messages/s it goes out about 1,680 s (28 minutes) late, which is useless for breaking news. Either provision for peak, autoscale workers on lag age, or let notifications expire with a TTL so stale ones are dropped rather than sent.

**Step 5: duplicates.** The provider times out on 0.5% of sends but delivered the notification anyway. At 6,000 messages/s that is 30 messages/s retried, each a potential duplicate. Passing the message ID as the provider's idempotency key (or as a collapse key that the device deduplicates) prevents a user seeing the same alert twice.

## Trade-offs and failure modes

| Concern | Synchronous call | Queue | Log |
|---|---|---|---|
| User-visible latency | Includes all work | Only enqueue (~ms) | Only append (~ms) |
| Failure of downstream | Request fails | Work waits and retries | Work waits; partition may block |
| Burst handling | Must scale instantly | Buffer absorbs burst | Buffer absorbs burst |
| Read-your-own-result | Immediate | Eventually | Eventually |
| Operational cost | Lowest | Broker to run | Broker plus partition planning |

Failure modes:

- **Dual-write gap.** The handler writes the database, then publishes. A crash between the two loses the event; publish first and a crash loses the row. The transactional outbox (Lesson 18) fixes this.
- **Silent DLQ.** Messages pile up in the DLQ with no alert and customers never get their emails.
- **Retry amplification.** Five retries per message during a provider outage multiply outbound load by up to 6×.
- **Hot partition.** One celebrity's ID as partition key sends half the traffic to one consumer.
- **Unbounded backlog.** Lag grows for hours and processes stale work; consider TTLs and load shedding.

## Common mistakes

- Assuming exactly-once delivery and writing non-idempotent consumers.
- Acknowledging before processing "for speed" without accepting message loss.
- Visibility timeout shorter than processing time, causing parallel duplicate processing.
- No maximum retry count and no DLQ, so poison messages loop forever.
- Too few partitions, capping parallelism; or repartitioning casually and breaking per-key order.
- Alerting on lag count instead of lag age.
- Putting large payloads (images) in messages instead of a pointer to object storage.

## Try it

Run [Lab 06: queue workers and retries](../labs/06-queue-workers-and-retries.md). It builds a small SQLite-backed queue with Python workers, injects random failures, and adds a visibility timeout, retries with backoff and a dead-letter table. Make the consumer idempotent and verify that killing a worker mid-batch produces no duplicate side effects.

Paper exercise first: a consumer processes one message in 200 ms with 4 concurrent slots. What is its throughput? (20 messages/s.) If messages arrive at 50 messages/s, how many consumers do you need with 20% headroom? (3.)

## Knowledge check

1. What is the practical difference between a queue and a log for a new subscriber who joins a week later?

<details><summary>Answer</summary>

In a queue, messages already consumed by others were deleted, and the new subscriber only sees messages sent to its own queue from now on. In a log, messages are retained for the retention period, so the new consumer group can start from an older offset and replay the week's history.
</details>

2. Your consumer charges a card and then acknowledges the message. The process crashes after the charge but before the ack. What happens, and how do you prevent a double charge?

<details><summary>Answer</summary>

With at-least-once delivery, the message is redelivered and the charge would run again. Prevent it by passing a stable idempotency key (the message or order ID) to the payment provider, and/or recording the processed message ID in the same transaction as your own state change, skipping messages already recorded.
</details>

3. A topic has 12 partitions. You scale a consumer group from 12 to 20 consumers. What happens to throughput?

<details><summary>Answer</summary>

Nothing improves: each partition is assigned to at most one consumer in a group, so 8 consumers sit idle. To increase parallelism you must add partitions (which changes key-to-partition mapping) or increase concurrency inside each consumer while preserving per-key order.
</details>

4. Messages take up to 45 s to process at p99, and the visibility timeout is 30 s. What goes wrong?

<details><summary>Answer</summary>

Slow messages become visible again while still being processed, so a second consumer picks them up and both process the same message in parallel. Raise the timeout above the p99 (for example to 120 s) or have the worker extend visibility periodically while it works, and keep the consumer idempotent.
</details>

5. Producers publish 4,000 messages/s for 10 minutes; consumers handle 3,000 messages/s. Normal traffic afterwards is 1,000 messages/s. What is the peak lag and how long does it take to drain?

<details><summary>Answer</summary>

Backlog grows at 1,000 messages/s for 600 s, reaching 600,000 messages. Afterwards spare capacity is 3,000 − 1,000 = 2,000 messages/s, so it drains in 300 s (5 minutes).
</details>

6. Why should you alert on the age of the oldest message rather than queue length?

<details><summary>Answer</summary>

Queue length depends on throughput: 100,000 messages may be 10 seconds of work for a fast pipeline or a day for a slow one. Age directly measures how late work is, which is what users experience and what an SLO can be written against.
</details>

## Summary

- Asynchronous processing moves "can do soon" work behind a durable broker, making request paths fast and isolating slow or flaky dependencies.
- Queues distribute tasks and delete them on ack; logs retain ordered events, support many consumer groups and allow replay.
- Assume at-least-once delivery; get effectively-once by making consumers idempotent with dedup tables, idempotency keys or conditional writes.
- Visibility timeouts, bounded retries with backoff and dead-letter queues handle crashes and poison messages; alert on the DLQ.
- Ordering holds only within a partition; partition count caps parallelism; lag age is the metric that matters.

## Further reading

- [Apache Kafka documentation: design](https://kafka.apache.org/documentation/#design) — partitions, consumer groups, delivery semantics and idempotent producers from the source.
- [Amazon SQS Developer Guide: visibility timeout and dead-letter queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html) — precise semantics of a widely used queue.
- [RabbitMQ documentation: consumer acknowledgements and publisher confirms](https://www.rabbitmq.com/docs/confirms) — how acks map to delivery guarantees.
- [Kreps, Narkhede, Rao, "Kafka: a Distributed Messaging System for Log Processing" (NetDB 2011)](https://notes.stephenholiday.com/Kafka.pdf) — the original paper on the log-based design.
- [Jay Kreps, "The Log: What every software engineer should know about real-time data's unifying abstraction"](https://engineering.linkedin.com/distributed-systems/log-what-every-software-engineer-should-know-about-real-time-datas-unifying) — why the log is the core abstraction.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), chapter 11 "Stream Processing" — message brokers, logs and fault tolerance in depth.

## Next

Continue with [Lesson 12: Replication and partitioning](../lessons/12-replication-and-partitioning.md). Practise in [Lab 06: queue workers and retries](../labs/06-queue-workers-and-retries.md), then apply it in the [notification service case study](../case-studies/04-notification-service.md) and the [intermediate notification platform project](../projects/intermediate-notification-platform/README.md).
