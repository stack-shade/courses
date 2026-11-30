---
title: "Asynchronous messaging"
subtitle: "Queues, logs, and messages that arrive twice"
---

<!-- layout: title -->
# Asynchronous messaging
Queues, logs, delivery guarantees and dead letters.

???
This lesson moves work off the request path. We will compare queues and logs, be precise about delivery guarantees, and design consumers that stay correct when messages arrive twice or out of order.

---

<!-- layout: numbers -->
# Checkout does too much
- **6** steps in one request, only **2** needed to respond
- **10 s** email provider latency on a bad day
- **2,000 orders/s** into a warehouse that takes **300/s**

???
A checkout endpoint charges the card, writes the order, sends email, updates recommendations, notifies the warehouse and records analytics. The user only needs the first two. The rest can happen seconds later, reliably, without letting a slow email provider break checkout.

---

<!-- layout: statement -->
# A broker is a post office between services
Drop the letter and walk away. The reader collects it later.

???
A producer hands the message to the broker and returns. The consumer collects it whenever it is ready. Producer and consumer never need to be up at the same moment. That decoupling is the whole point.

---

<!-- layout: diagram -->
# One event, many independent readers
```mermaid
flowchart LR
  P["Checkout"] --> T["order-placed topic"]
  T --> E["Email group"]
  T --> W["Warehouse group"]
  T --> A["Analytics group"]
  E --> D["Dead-letter queue"]
```
Adding a reader needs no change to the producer.

???
Checkout publishes one event. Each consumer group reads at its own pace. If the warehouse is slow, email is not delayed. Adding fraud scoring next month means adding a group, not changing checkout.

---

<!-- layout: bullets -->
# When to go async
- Caller does not need the result to respond
- Bursts the consumer cannot match
- One event triggers work in many places
- Slow or flaky downstream work
- Not when the user needs the answer now

???
Async fits notifications, indexing, analytics and anything slow or bursty. It does not fit a balance check or a search. And it changes the product: the user sees "on its way", so you need a status they can check.

---

<!-- layout: compare -->
# Queue versus log
## Message queue
- Ack each message, then it is deleted
- Competing consumers, add freely
- Easy per-message retry
- No replay, weak ordering
## Replicated log
- Ordered partitions, offsets per group
- Messages kept for the retention period
- Replay by moving the offset
- Parallelism capped at partition count

???
A queue tracks each message and deletes it once acknowledged. It is great for distributing jobs. A log keeps messages in ordered partitions for days. Each group keeps a bookmark, so many readers and replays come for free. The cost is that one group can only use as many consumers as there are partitions.

---

<!-- layout: compare -->
# At-most-once versus at-least-once
## Commit, then process
- Crash during processing loses the message
- Zero or one effects
- Fine for loss-tolerant telemetry
## Process, then commit
- Crash before commit redelivers
- One or more effects
- The default almost everywhere

???
The difference is the order of two steps. Commit first and a crash loses the message. Process first and a crash repeats it. Most systems choose at-least-once, so duplicates are normal, not exceptional.

---

<!-- layout: diagram -->
# How duplicates happen
```mermaid
sequenceDiagram
  participant B as Broker
  participant C as Consumer
  participant DB as Database
  B->>C: message 42
  C->>DB: apply effect
  Note over C: crash before commit
  B->>C: message 42 again
  C->>DB: apply effect again
```

???
The consumer applied the effect, then crashed before recording progress. The broker correctly delivers again. Rebalances, producer retries and expired visibility timeouts cause the same thing. If the effect is a card charge, this is a real bug.

---

<!-- layout: statement -->
# Exactly-once delivery of external effects is not on offer
What you can build is effectively-once processing.

???
No broker can stop a consumer crashing after it sends an email and before it records that it did. What you can build is effectively-once: messages may be delivered more than once, but their effect happens once. There are two ways to get there.

---

<!-- layout: bullets -->
# Two routes to effectively-once
- **Idempotent processing**: a repeat has no extra effect
- **Atomic commit**: effect and offset in one transaction
- Kafka transactions cover log-to-log pipelines only
- Idempotent producers stop duplicate **writes**, not duplicate processing
- SQS FIFO dedupes sends within **5 minutes**

???
The general route is idempotent processing. The other route is committing the effect and the consumer's progress together. Kafka transactions do this when both input and output are Kafka topics. Idempotent producers and FIFO deduplication stop duplicate enqueues, which is useful but narrower.

---

<!-- layout: code -->
# An idempotent consumer
```sql
-- sketch: $1 event id, $2 order id, $3 event version
BEGIN;
INSERT INTO processed_events (event_id) VALUES ($1);
-- fails on duplicate: unique constraint, rollback
UPDATE orders SET status = 'SHIPPED'
 WHERE id = $2 AND version < $3;
COMMIT;
```

???
Record the event ID and apply the effect in one transaction. A duplicate fails the unique insert, so the whole transaction rolls back and nothing repeats. Prefer absolute writes with a version check over increments. The version check also discards stale, reordered events.

---

<!-- layout: anim -->
# A duplicate that does no harm
```anim
{
  "type": "sequence",
  "title": "Redelivery with a dedupe table",
  "participants": ["Broker", "Consumer", "Database"],
  "messages": [
    { "from": "Broker", "to": "Consumer", "label": "message 42", "caption": "Message 42 arrives." },
    { "from": "Consumer", "to": "Database", "label": "effect + insert id 42", "caption": "Effect and ID commit in one transaction." },
    { "from": "Consumer", "to": "Consumer", "label": "crash before offset commit", "caption": "The consumer crashes before committing the offset." },
    { "from": "Broker", "to": "Consumer", "label": "message 42 again", "caption": "The broker redelivers message 42." },
    { "from": "Database", "to": "Consumer", "label": "unique violation, rollback", "caption": "The repeat insert fails, so the effect is not applied twice." }
  ]
}
```

???
Message forty-two arrives and the consumer writes its effect and its ID in one transaction. Then the consumer crashes before it commits the offset, so the broker delivers forty-two again. This time the insert hits the unique constraint and the transaction rolls back. Delivery happened twice, but the effect happened once.

---

<!-- layout: bullets -->
# Ordering is per partition only
- Key by the entity that needs order
- Changing partition count remaps keys
- Retries with many in-flight batches can reorder
- Thread pools inside a consumer destroy order
- Retry topics let later messages overtake

???
A log orders messages within a partition, nowhere else. Choose the key so that everything needing order shares a partition. Then avoid the quiet ways order breaks: repartitioning, unsafe producer retries, parallel processing of one partition, and retry topics.

---

<!-- layout: diagram -->
# Retries and the dead-letter queue
```mermaid
stateDiagram-v2
  [*] --> Queued
  Queued --> Processing
  Processing --> Done: success
  Processing --> RetryWait: transient error
  RetryWait --> Queued: backoff elapsed
  Processing --> DeadLetter: attempts exhausted
  DeadLetter --> Queued: redrive after fix
```

???
Transient errors retry with backoff. After a capped number of attempts, or for a clearly permanent error, the message goes to a dead-letter queue with its error. Alert on that queue. After fixing the cause, redrive, which is safe because consumers are idempotent.

---

<!-- layout: bullets -->
# Backpressure
- Alert on **age of oldest message**, not just depth
- Scale consumers up to the partition cap
- Rate-limit consumers to what downstream accepts
- Make retention outlast the worst backlog

???
A queue only helps if consumers eventually catch up. Age of the oldest message maps straight to user impact. Scaling consumers helps until the partition cap. And do not turn queue lag into downstream errors by calling a slow API as fast as possible.

---

<!-- layout: numbers -->
# Worked example: order events
- **2,000 events/s** at 25 ms each needs **50** partitions
- **96** partitions chosen for headroom
- **3.6 TB** for 7 days at replication factor 3
- **33 min** to drain a 30-minute outage backlog

???
Each partition processes forty events a second, so peak needs fifty. With exactly fifty, a backlog never shrinks at peak. With ninety-six, the group drains about eighteen hundred extra events a second, clearing a thirty-minute outage in about thirty-three minutes. Storage is about three point six terabytes for a week.

---

<!-- layout: anim -->
# Headroom is what drains a backlog
```anim
{
  "type": "bars",
  "title": "Backlog after a 30-minute outage at peak",
  "unit": "million events",
  "max": 3.6,
  "frames": [
    { "bars": [{ "label": "96 partitions", "value": 3.6 }, { "label": "50 partitions", "value": 3.6 }], "caption": "3.6 million events are waiting." },
    { "bars": [{ "label": "96 partitions", "value": 1.39 }, { "label": "50 partitions", "value": 3.6 }], "caption": "After 20 minutes: 1.39 million left with 96." },
    { "bars": [{ "label": "96 partitions", "value": 0 }, { "label": "50 partitions", "value": 3.6 }], "highlight": ["50 partitions"], "caption": "About 33 minutes: 96 are done, 50 have not moved." }
  ]
}
```

???
A thirty-minute database outage at two thousand events per second leaves three point six million events waiting. Ninety-six partitions drain three thousand eight hundred and forty per second while two thousand arrive, a net eighteen hundred and forty. That clears the backlog in about thirty-three minutes. Fifty partitions drain exactly the arrival rate, so the backlog never shrinks at peak.

---

<!-- layout: quiz -->
# A topic has 12 partitions. What does a 13th consumer in the group do?
- Takes a share of every partition
- Sits idle until a partition is free (correct)
- Doubles throughput of the busiest partition
- Forces the topic to add a partition

???
Within one group, each partition goes to exactly one consumer. With twelve partitions, the thirteenth consumer has nothing to read. It is a useful standby, but it adds no throughput.

---

<!-- layout: recap -->
# Recap
- Go async for non-urgent, bursty or fan-out work
- Queues distribute jobs; logs keep ordered, replayable streams
- Assume at-least-once and build idempotent consumers
- Effectively-once = idempotency or atomic effect plus offset
- Order lives within a partition; choose the key with care
- Cap retries, dead-letter, alert on lag age

???
Asynchrony buys resilience and smoothing, at the cost of duplicates and weaker ordering. Make every consumer idempotent, pick the partition key for ordering, and handle poison messages before they block you. Next lesson covers stores built for files, search and other specialised data.
