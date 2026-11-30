---
title: "Asynchronous messaging"
slug: "14-asynchronous-messaging"
number: 14
module: "building-blocks"
summary: "Queues and logs, pub/sub, delivery guarantees, ordering, backpressure and dead-letter queues."
objectives:
  - "Decide when work should be asynchronous"
  - "Compare a message queue with a replicated log"
  - "Design idempotent consumers with retries and a dead-letter queue"
prerequisites: ["10-partitioning-and-sharding", "11-scaling-the-application-tier"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Apache Kafka documentation: message delivery semantics"
    url: "https://kafka.apache.org/documentation/#semantics"
  - title: "Confluent: Exactly-once Semantics Are Possible: Here's How Kafka Does It"
    url: "https://www.confluent.io/blog/exactly-once-semantics-are-possible-heres-how-apache-kafka-does-it/"
  - title: "Kafka documentation: design"
    url: "https://kafka.apache.org/documentation/#design"
  - title: "Amazon SQS: dead-letter queues"
    url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html"
  - title: "Amazon SQS: exactly-once processing in FIFO queues"
    url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/FIFO-queues-exactly-once-processing.html"
  - title: "RabbitMQ: reliability guide"
    url: "https://www.rabbitmq.com/docs/reliability"
---

## Why this matters

A checkout endpoint does six things when a customer pays: charge the card, write the order, send a confirmation email, update the recommendation model, notify the warehouse, and record analytics. Done one after another inside the request, the user waits for all six. The email provider takes 400 ms on a good day and 10 s on a bad one. When it has an outage, checkout fails, even though the order and payment were fine. During a flash sale, orders arrive at 2,000 per second but the warehouse system accepts 300 per second, so requests pile up and time out.

Only two of those six steps (charge and write the order) need to finish before the user sees "Thank you". The other four can happen a few seconds later, as long as they happen reliably. A message broker lets the checkout service record "order 981 was placed" in a durable place and return. Other services pick up that message at their own pace. If the email provider is down, emails wait in a queue instead of breaking checkout. If orders arrive faster than the warehouse can accept them, the queue absorbs the spike.

That is the promise. The price is that you now reason about messages that arrive twice, arrive out of order, or never get processed because they are malformed. This lesson is about getting the promise without paying more than necessary.

## Mental model

A message broker is a post office between services. A producer drops a letter in the box and walks away. The post office keeps it safe until a consumer collects it. Producer and consumer never need to be available at the same moment.

There are two kinds of post office. A **queue** is like a parcel counter: each parcel goes to one collector, and once collected and signed for it is gone. A **log** is like a public noticeboard with numbered notices: notices are pinned in order and stay up for days, and each reader keeps their own bookmark of how far they have read. Many readers can read the same notices independently, and a reader can move their bookmark back to re-read.

```mermaid
flowchart LR
  P["Checkout service"] --> T["Topic: order-placed"]
  T --> G1["Email consumers"]
  T --> G2["Warehouse consumers"]
  T --> G3["Analytics consumers"]
  G1 --> DLQ["Dead-letter queue"]
  G2 --> W["Warehouse API"]
```

Notice that the producer knows only the topic, not who reads it. Adding a fourth consumer group, such as fraud scoring, needs no change to checkout. Each consumer group moves at its own speed, and a slow one does not slow the others.

## When to go asynchronous

Asynchronous messaging fits when:

- **The caller does not need the result to respond.** Emails, notifications, search indexing, analytics.
- **Load arrives in bursts the consumer cannot match.** The queue absorbs the burst, and consumers drain it at a steady rate (load levelling).
- **One event triggers work in many places.** Publish once; each subscriber reacts.
- **The work is slow or flaky.** Video transcoding, calls to third-party APIs with their own rate limits.

It does not fit when the user needs the answer now (a balance check, a search query), or when the extra moving parts outweigh the benefit (a simple app with one downstream). Asynchrony also changes the user experience: "your order is placed, confirmation is on its way" is a product decision, not just a technical one.

Async work needs a way to tell the user how it went: a status field the client can poll, a webhook, or a push notification.

## Queues and logs

### Message queues

In a classic message queue (RabbitMQ, Amazon SQS, ActiveMQ), the broker tracks each message individually. A consumer receives a message, processes it, and **acknowledges** (acks) it. The broker then deletes it. If the consumer crashes before acking, the broker redelivers the message to another consumer, either when the connection drops (RabbitMQ) or after a **visibility timeout** expires (SQS; 30 s by default).

Many consumers can read one queue, each receiving different messages (**competing consumers**). Adding consumers scales throughput almost linearly until the broker or downstream limits. Per-message acks also make retrying one bad message easy.

What a queue does not do well: once a message is acked it is gone, so a new service cannot replay history. And because messages are handed to many competing consumers, processing order is not guaranteed even if delivery order is.

### Replicated logs

A log (Apache Kafka, Amazon Kinesis, Apache Pulsar, Redpanda) stores messages as an append-only sequence, split into **partitions**. Each message in a partition gets an increasing **offset**. Messages stay for a retention period (for example 7 days) whether read or not. Each partition is replicated to several brokers for durability.

Consumers do not ack individual messages. A **consumer group** divides partitions among its members, and each member records the offset it has processed up to (it **commits** the offset). Within a group, each partition is read by exactly one member at a time. That is what gives per-partition ordering, and it also sets the maximum parallelism: a topic with 12 partitions can keep at most 12 consumers in one group busy.

Jay Kreps' essay "The Log" explains why this structure is so useful: an ordered, replayable record of events lets many systems derive their own state from the same source, and lets you rebuild a downstream store by replaying from the start.

| | Message queue | Replicated log |
|---|---|---|
| Unit of tracking | Each message, acked individually | Offset per partition per consumer group |
| After processing | Message deleted | Message kept until retention expires |
| Replay | No | Yes, move the offset back |
| Many independent readers | Needs a copy per reader (fan-out exchange or topic) | Built in: each group has its own offsets |
| Ordering | Usually none across competing consumers | Within a partition |
| Parallelism | Add consumers freely | Capped at partition count per group |
| Retrying one message | Easy: nack or let it time out | Hard: a stuck message blocks its partition |
| Typical use | Task queues, jobs, commands | Event streams, CDC, analytics, fan-out |

The line between them is blurring. Some queues add streams with offsets (RabbitMQ streams), and newer Kafka versions are adding queue-like "share groups" (KIP-932) where members share a partition's messages with per-message acknowledgement. Check your broker's current documentation before relying on either. The design question stays the same: do you need replay and ordered streams, or flexible per-message work distribution?

### Pub/sub

Publish/subscribe means one message reaches every interested subscriber. In a log, each consumer group is a subscriber. In a queue system, a topic or fan-out exchange copies each message into one queue per subscriber. Either way, subscribers are independent: the warehouse being slow does not delay emails.

## Delivery guarantees

Delivery guarantees describe what happens when something crashes between receiving a message and recording that it was handled. Be precise here: most confusion comes from mixing up **delivery** (how many times the broker hands a message out) with **processing** (how many times its effect happens).

### At-most-once

The consumer commits the offset (or acks) **before** processing. If it crashes during processing, the message is never seen again. Effects happen zero or one times. Acceptable for data you can afford to lose, such as some metrics.

### At-least-once

The consumer processes **first**, then commits or acks. If it crashes after processing but before the commit, the message is delivered again and processed twice. Effects happen one or more times. This is the default for most systems, and duplicates also arise from producer retries (a send that timed out but actually succeeded), consumer-group rebalances, and visibility timeouts expiring while a slow consumer is still working.

```mermaid
sequenceDiagram
  participant B as Broker
  participant C as Consumer
  participant DB as Database
  B->>C: message 42
  C->>DB: apply effect
  Note over C: Crash before commit
  B->>C: message 42 again
  C->>DB: apply effect again
```

The effect was applied twice. If the effect was "charge the card", that is a real bug.

### Exactly-once: what it really means

No broker can make an arbitrary external side effect, such as sending an email or calling a payment API, happen exactly once in the face of crashes. The consumer can always crash after the side effect and before recording that it happened. What systems offer instead is **effectively-once processing**: the message may be delivered more than once, but its effect is applied once. There are two ways to get it.

**1. Idempotent processing.** Make applying the same message twice have the same result as applying it once. This is the general solution and works with any broker.

**2. Atomic commit of effect and progress.** Record the effect and the consumer's progress in the same transaction, so both happen or neither does:

- Within Kafka, a consume-transform-produce application can use **transactions**: it writes output messages and commits its input offsets in one atomic transaction, and downstream consumers with `isolation.level=read_committed` see only committed output. This gives exactly-once processing for pipelines whose input and output are both Kafka topics. It does not cover writes to an external database or an email API.
- With an external database, store the consumer's offset (or processed message IDs) in the same database transaction as the effect. On restart, resume from the offset stored in the database.

Related features solve narrower problems. Kafka's **idempotent producer** gives each producer an ID and a sequence number per partition, so the broker discards duplicate sends caused by producer retries. It prevents duplicate writes into the log; it says nothing about consumers. **SQS FIFO queues** deduplicate messages with the same deduplication ID sent within a 5-minute interval. That too prevents duplicate enqueues, not duplicate processing after a consumer crash.

> [!IMPORTANT]
> Assume at-least-once delivery and design every consumer to be idempotent. Treat "exactly-once" features as tools that reduce duplicates in specific paths, not as a replacement for idempotency.

### Idempotent consumers in practice

- **Natural idempotency.** "Set order 981 status to SHIPPED" is idempotent; "add 1 to shipped count" is not. Prefer absolute writes (upserts) to increments.
- **Deduplication table.** Give every message a unique ID set by the producer. In the same database transaction as the effect, insert the ID into a `processed_messages` table with a unique constraint. A duplicate fails the insert, and the transaction rolls back without repeating the effect. Keep IDs at least as long as the redelivery window, often days.
- **Idempotency keys downstream.** For external calls (payments), pass the message ID as an idempotency key so the provider deduplicates. Lesson 16 covers this.
- **Version checks.** Apply an update only if its version is newer than the stored one. This also defends against reordering.

```anim
{
  "type": "sequence",
  "title": "A redelivery meets a deduplication table",
  "participants": ["Broker", "Consumer", "Database"],
  "messages": [
    { "from": "Broker", "to": "Consumer", "label": "message 42", "caption": "The consumer receives message 42." },
    { "from": "Consumer", "to": "Database", "label": "effect + insert id 42", "caption": "One transaction applies the effect and records ID 42." },
    { "from": "Database", "to": "Consumer", "label": "commit ok", "caption": "The effect and the ID commit together." },
    { "from": "Consumer", "to": "Consumer", "label": "crash before offset commit", "caption": "The consumer crashes before committing its offset." },
    { "from": "Broker", "to": "Consumer", "label": "message 42 again", "caption": "After restart the broker delivers message 42 again." },
    { "from": "Consumer", "to": "Database", "label": "effect + insert id 42", "caption": "The consumer tries the same transaction." },
    { "from": "Database", "to": "Consumer", "label": "unique violation, rollback", "caption": "The ID already exists, so the whole transaction rolls back." },
    { "from": "Consumer", "to": "Broker", "label": "commit offset 43", "caption": "The consumer skips the duplicate and commits past it." }
  ]
}
```

Notice that the message was delivered twice but its effect committed only once.

The **outbox pattern** solves the producer-side twin of this problem: writing to your database and publishing a message atomically. Write the event to an outbox table in the same transaction as the business change, and have a relay publish it. Lesson 20 covers it.

## Ordering

Ordering guarantees are narrower than people assume.

In a log, order is guaranteed **only within a partition**. The producer chooses the partition, usually by hashing the message key. All messages with the key `order-981` go to the same partition and are read in the order they were written. Messages with different keys in different partitions have no order relative to each other. So pick the key as the entity whose events must stay in order: order ID, account ID, device ID.

Several things quietly break per-partition order:

- **Changing the partition count.** Hash-mod placement changes, so new messages for a key may land on a different partition than its older ones. Old and new may then be processed out of order during the transition. Choose a partition count with growth room up front.
- **Producer retries with several requests in flight.** If batch 1 fails and is retried after batch 2 succeeds, order flips. Kafka's idempotent producer preserves order with up to 5 in-flight requests per connection; without it, you must limit in-flight requests to 1 for strict order.
- **Parallel processing inside a consumer.** Pulling 500 messages from a partition and handing them to a 32-thread pool destroys their order. Parallelise by key instead: hash each message's key to one of the threads.
- **Retry topics.** Moving a failed message to a retry topic lets later messages for the same key overtake it. If order matters per key, either block the partition until the message succeeds or also park later messages for that key.

In queues with competing consumers, assume no ordering at all unless the queue offers ordered groups (for example SQS FIFO message group IDs or RabbitMQ single active consumer). Those give order per group at the cost of parallelism per group.

Often the best answer is to need less ordering. Version numbers or timestamps on events let a consumer discard stale updates whatever order they arrive in.

## Backpressure, retries and dead letters

### Backpressure

A queue absorbs bursts, but only if consumers eventually catch up. Watch **consumer lag** (messages or time behind the head of the log) or **queue depth and age of oldest message**. Age is the better alert: "oldest message is 20 minutes old" maps directly to user impact.

When consumers fall behind, options include scaling consumers (up to the partition count for logs), slowing producers (bounded queues that block or reject), and shedding low-priority work. Autoscaling consumers on lag works well for queues; for logs, remember the partition cap.

Backpressure also applies downstream. If the warehouse API accepts 300 requests per second, running 100 consumers that each call it as fast as they can just turns queue lag into warehouse errors. Rate-limit the consumers to what the downstream accepts and let the queue hold the rest.

### Retries and the dead-letter queue

Failures come in two kinds. **Transient** failures (a timeout, a 503) usually succeed on retry. **Permanent** failures (malformed JSON, a reference to a deleted order) will fail forever. A message that fails forever is a **poison message**. In a queue it gets redelivered endlessly, wasting capacity. In a log it blocks its partition, because the consumer cannot commit past it.

The standard answer:

1. Retry transient failures a few times with exponential backoff (for example after 1 s, 5 s, 30 s).
2. After a maximum number of attempts, move the message to a **dead-letter queue** (DLQ) with the error and attempt count attached. SQS does this with a redrive policy and `maxReceiveCount`; RabbitMQ with a dead-letter exchange; with Kafka you write it to a DLQ topic yourself or through your framework.
3. Alert on DLQ depth. A DLQ nobody watches is a slow data-loss bug.
4. After fixing the cause, **redrive** messages back to the main queue. Because consumers are idempotent, redriving is safe.

```mermaid
stateDiagram-v2
  [*] --> Queued
  Queued --> Processing
  Processing --> Done: success
  Processing --> RetryWait: transient error
  RetryWait --> Queued: backoff elapsed
  Processing --> DeadLetter: attempts exhausted or permanent error
  DeadLetter --> Queued: redrive after fix
  Done --> [*]
```

## Worked example

An order-events pipeline. Assumptions (illustrative): peak 2,000 events per second; average event 1 KB; processing one event takes 25 ms (mostly a database write); 7-day retention; replication factor 3; events for the same order must be processed in order.

**Step 1: choose the broker type.** Several teams need the same events, some want replay, and per-order order matters. A replicated log fits. Key: order ID.

**Step 2: partitions.** Each consumer processes one partition's messages in order, one at a time: 1 / 0.025 s = 40 events/s per partition. Peak needs 2,000 / 40 = 50 partitions just to keep up. Add headroom for growth and for catching up after an outage, and avoid repartitioning later: choose **96 partitions**.

**Step 3: storage.** 2,000 events/s × 1 KB = 2 MB/s. Per day: 2 MB/s × 86,400 s = 172.8 GB. For 7 days: about 1.21 TB. With replication factor 3: about **3.6 TB** across the cluster, before compression. (This uses the peak rate for every second, so it is an upper bound.)

**Step 4: recovery time.** The database is down for 30 minutes at peak. Backlog: 2,000 × 1,800 s = 3.6 million events. With 96 consumers at 40 events/s, the group drains 3,840 events/s while 2,000 more arrive, a net 1,840 events/s. Catch-up takes 3.6 M / 1,840 ≈ 1,960 s, about **33 minutes**. With only 50 partitions, net drain would be 0 events/s at peak and the backlog would never shrink until traffic fell. Headroom is what makes recovery possible.

```anim
{
  "type": "bars",
  "title": "Draining a 3.6 million event backlog at peak",
  "unit": "million events",
  "max": 3.6,
  "frames": [
    { "bars": [{ "label": "96 partitions", "value": 3.6 }, { "label": "50 partitions", "value": 3.6 }], "caption": "The database returns with 3.6 million events waiting." },
    { "bars": [{ "label": "96 partitions", "value": 2.5 }, { "label": "50 partitions", "value": 3.6 }], "caption": "After 10 minutes, 96 partitions have cut it by 1.1 million." },
    { "bars": [{ "label": "96 partitions", "value": 1.39 }, { "label": "50 partitions", "value": 3.6 }], "caption": "After 20 minutes, 1.39 million remain; 50 partitions have not moved." },
    { "bars": [{ "label": "96 partitions", "value": 0.29 }, { "label": "50 partitions", "value": 3.6 }], "caption": "After 30 minutes, 0.29 million remain." },
    { "bars": [{ "label": "96 partitions", "value": 0 }, { "label": "50 partitions", "value": 3.6 }], "highlight": ["50 partitions"], "caption": "At about 33 minutes 96 partitions are caught up; 50 never catch up at peak." }
  ]
}
```

Notice that the 50-partition bar never moves: with no headroom, net drain at peak is zero.

**Step 5: idempotency.** The consumer writes the event's effect and inserts the event ID into `processed_events` in one transaction. Duplicates from rebalances or retries fail the unique constraint and are skipped. IDs are kept for 8 days, one more than retention.

**Step 6: failures.** Transient database errors: retry in place with backoff up to 5 times, blocking the partition briefly to keep per-order order. Permanent errors (schema violation): write to a DLQ topic with the error, then continue. Alert when the DLQ receives more than 10 messages in 5 minutes or lag exceeds 2 minutes.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Synchronous call | Simple, immediate result | Caller fails when callee fails | User needs the answer now |
| Message queue | Per-message acks, easy scaling, easy retries | No replay, weak ordering | Task and job distribution |
| Replicated log | Replay, many readers, per-key order | Partition cap on parallelism, poison messages block | Event streams, CDC, analytics |
| At-most-once | No duplicates, simple | Loses messages on crash | Loss-tolerant telemetry |
| At-least-once plus idempotency | No loss, correct effects | Dedupe storage and design effort | Almost everything |
| Transactional exactly-once in the log | No duplicates within log-to-log pipelines | Latency, complexity, limited scope | Stream processing inside the log |

Failure modes:

- **Duplicate side effects.** Rebalance or timeout redelivers a message whose effect already happened. Idempotent consumers.
- **Visibility timeout shorter than processing time.** A slow message is redelivered to a second consumer while the first is still working. Set the timeout above the worst-case processing time, or extend it while working.
- **Poison message blocks a partition.** Lag grows on one partition only. Cap retries and dead-letter it.
- **Hot partition.** One key (a giant tenant) dominates a partition; one consumer cannot keep up. Split hot keys with a suffix where order allows.
- **Unbounded backlog.** Producers outpace consumers for hours; retention expires unread messages. Alert on lag age, scale, or shed.
- **Rebalance storms.** Consumers that take too long between polls are kicked out of the group, causing a rebalance, which slows everyone further. Keep per-poll work bounded.

## Common mistakes

- Trusting "exactly-once" to cover external side effects: a crash after the side effect still causes a redelivery. Make consumers idempotent.
- Using non-idempotent operations like increments in consumers: duplicates corrupt counts. Use upserts, version checks or a dedupe table.
- Choosing too few partitions: parallelism is capped and there is no catch-up headroom. Size from per-partition throughput with 2× headroom.
- Processing a partition's messages in a parallel thread pool: ordering is lost silently. Parallelise by key.
- Retrying forever: a poison message burns capacity or blocks a partition. Cap attempts and use a DLQ.
- No alert on DLQ or lag: failures hide for days. Alert on oldest-message age and DLQ arrivals.

## In an interview

Queues appear in almost every design: notifications, feeds, uploads, payments. Interviewers want to know you understand what you gain and what new failure modes you take on.

A strong answer covers why the work is async, queue versus log and why, the partition key and the ordering it gives, the delivery guarantee you assume (at-least-once) and how the consumer stays idempotent, the retry and DLQ policy, and the metric you alert on.

Likely follow-ups:

- **"Can you guarantee exactly-once?"** For effects outside the broker, not by delivery alone. You get effectively-once by combining at-least-once delivery with idempotent processing, or by committing the effect and the offset in one transaction.
- **"How do you keep events for one user in order?"** Key by user ID so they share a partition, process each partition sequentially or by key, and use versions so stale events are ignored.
- **"What if consumers fall far behind?"** Scale consumers up to the partition count, slow or shed producers, and make sure retention outlasts the worst expected backlog.

## Practice

1. A topic has 24 partitions. Each event takes 50 ms to process sequentially. What is the maximum throughput of one consumer group, and what changes if you add a 25th consumer?

> [!TIP]
> **Answer:** Each partition handles 1 / 0.05 = 20 events/s, so 24 × 20 = 480 events/s. A 25th consumer gets no partition and sits idle. To go faster, add partitions (with care for key ordering) or process by key in parallel within a partition.

2. A consumer charges a card and then commits the offset. It crashes between the two. What happens, and how do you make it safe?

> [!TIP]
> **Answer:** The message is redelivered and the card is charged again. Pass the message ID as an idempotency key to the payment provider and record processed IDs, so a redelivery returns the earlier result without a second charge.

3. An SQS queue has a 30 s visibility timeout. Some messages take 45 s to process. What goes wrong?

> [!TIP]
> **Answer:** After 30 s the message becomes visible again and another consumer starts processing it while the first is still working, so it is processed twice. Raise the visibility timeout above the worst-case processing time or extend it during processing, and keep the consumer idempotent.

## Recap

- Go async when the caller does not need the result, load is bursty, or one event fans out.
- Queues track and delete each message; logs keep ordered partitions and per-group offsets, enabling replay.
- At-most-once commits before processing; at-least-once processes before committing and produces duplicates.
- "Exactly-once" in practice means effectively-once: idempotent processing or an atomic commit of effect and progress.
- Order holds only within a partition; key by the entity that needs order, and avoid repartitioning and parallel per-partition processing.
- Parallelism in a consumer group is capped by partition count; size for catch-up headroom.
- Cap retries, dead-letter poison messages, alert on DLQ and lag age, and redrive after fixes.

## Further reading

- [Kafka documentation: message delivery semantics](https://kafka.apache.org/documentation/#semantics): the official account of at-most-once, at-least-once and transactional processing.
- [Confluent: Exactly-once semantics in Kafka](https://www.confluent.io/blog/exactly-once-semantics-are-possible-heres-how-apache-kafka-does-it/): how the idempotent producer and transactions work, and their scope.
- [Kafka documentation: design](https://kafka.apache.org/documentation/#design): why Kafka is built as a partitioned, replicated append-only log, and what that buys consumers.
- [Amazon SQS dead-letter queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html): redrive policies and maxReceiveCount in a managed queue.
- [Amazon SQS FIFO exactly-once processing](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/FIFO-queues-exactly-once-processing.html): what deduplication IDs do and do not guarantee.
- [RabbitMQ reliability guide](https://www.rabbitmq.com/docs/reliability): acknowledgements, publisher confirms and redelivery in a classic broker.
