---
theme: default
title: "Asynchronous processing"
info: "StackShade · System Design · Lesson 11"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/11-asynchronous-processing.md
---

# Asynchronous processing

Lesson 11 · Building blocks

Do now what must happen now. Queue the rest.

<!-- Say: Today we take slow and unreliable work off the request path with queues and logs, and learn how to survive duplicates, poison messages and lag. -->

---

# The slow signup

- Write user row (must happen now)
- Email, 3 thumbnails, search index, analytics (can happen soon)
- 1.8 s on a good day; fails when the email provider times out

<!-- Say: The account was created, but the user saw an error because a third-party email call timed out. Only the first step needed to be synchronous. -->

---

# Mental model: the order rail

<v-clicks>

- Waiters clip tickets and walk away
- Cooks take tickets when free
- Rush hour: the rail gets longer, waiters keep moving
- Dropped ticket: someone must notice

</v-clicks>

<!-- Say: The rail is the broker. It decouples who asks for work from who does it, absorbs bursts, and survives a cook going home sick. -->

---

# Queue vs log

| | Queue | Log |
|---|---|---|
| After ack | Deleted | Retained |
| Replay | No | Yes |
| Order | Best-effort | Per partition |
| Parallelism | Add consumers | Capped by partitions |

<!-- Say: A queue is a to-do list. A log is a ledger. Pick a queue for task distribution with per-item retries; pick a log for events with many subscribers and replay. -->

---

# Consumer groups

```mermaid
flowchart LR
  P[Producers] --> T[(Topic<br/>4 partitions)]
  T --> E1[Email 1]
  T --> E2[Email 2]
  T --> TH[Thumbnails]
  T --> S[Search]
```

Each group sees every message; members split it

<!-- Say: Email workers share the email group's work. Thumbnails and search are separate groups that read the same log independently, so adding one never slows another. -->

---

# Delivery semantics

<v-clicks>

- **At-most-once**: ack, then process. Crash = lost
- **At-least-once**: process, then ack. Crash = duplicate
- **Effectively-once**: at-least-once + idempotent effect

</v-clicks>

<!-- Say: True exactly-once end to end across independent systems is not on offer. Assume at-least-once and design consumers so duplicates do not matter. -->

---

# Idempotent consumers

- Natural: `SET status = shipped`
- Dedup table: insert message ID with unique constraint, same transaction
- Idempotency key on external APIs
- Conditional write on version

<!-- Say: Pick at least one of these for every consumer that has side effects. The dedup table is the most general; idempotency keys protect calls to payment and email providers. -->

---

# Visibility timeout

- Received message hidden for N seconds (SQS default 30 s)
- Deleted in time: done
- Crash or too slow: reappears for another worker
- Set above p99 or extend while working

<!-- Say: If your p99 is 45 seconds and the timeout is 30, slow messages get processed twice in parallel. -->

---

# Retries and DLQ

```mermaid
sequenceDiagram
  participant Q as Queue
  participant W as Worker
  participant D as DLQ
  Q->>W: attempt 1
  W--xQ: fail
  Q->>W: attempts 2..5 (backoff)
  W--xQ: fail
  Q->>D: after 5 receives
```

Alert on DLQ depth · fix · redrive

<!-- Say: Poison messages fail every time. Without a cap they loop forever, and in a log they block their partition. A dead-letter queue parks them for a human. -->

---

# Ordering

- Order holds **within a partition**
- Key by the entity that needs order: `order_id`
- Breakers: retry queues, multi-threaded consumers, producer retries
- Fallback: version numbers, drop stale events

<!-- Say: Global order means one consumer. Per-key order through partitioning gives you parallelism and the ordering you actually need. -->

---

# Sizing workers

20 concurrent × 80 ms → **250 msg/s per worker**

6,000 msg/s ÷ 250 = 24 → **30 with headroom**

**48 partitions** to grow without repartitioning

<!-- Say: Little's Law again. Partitions cap parallelism per group, so pick a partition count above your future worker count. Repartitioning reshuffles keys and breaks per-key order. -->

---

# Lag math

10 workers = 2,500 msg/s vs 6,000 in

20 min burst → **4.2 M backlog**

Drain at 2,000 msg/s spare → **35 min**

<!-- Say: Lag shrinks only at the rate of spare capacity. A breaking news alert delivered half an hour late is worthless; provision, autoscale on lag age, or expire stale messages. -->

---

# Lag age, not lag count

- 100,000 messages: 10 s or 1 day?
- Age of oldest message = how late users are
- SLO-friendly: "95% processed within 30 s"

<!-- Say: Count depends on throughput. Age is what the user feels, so alert on age. -->

---

# Failure modes

- Dual-write gap: DB then publish, crash between (→ outbox, Lesson 18)
- Silent DLQ
- Retry amplification during outages
- Hot partition from a celebrity key

<!-- Say: The dual-write gap is the big one. We fix it properly in Stage C with the transactional outbox. -->

---

# Recap

- Broker decouples producers and consumers
- Queue = tasks; log = retained, replayable events
- Assume at-least-once; make consumers idempotent
- Timeouts, bounded retries, DLQ, lag age

<!-- Say: Async buys speed and isolation. Idempotency and observability are the price, and they are not optional. -->

---

# Next

**Lesson 12: Replication and partitioning**

Practise: Lab 06 queue workers and retries

<!-- Say: Partitions showed up today for queues. Next lesson applies the same idea to databases, along with replication and its lag. -->
