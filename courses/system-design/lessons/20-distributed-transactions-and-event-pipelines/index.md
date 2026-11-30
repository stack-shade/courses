---
title: "Distributed transactions and event pipelines"
slug: "20-distributed-transactions-and-event-pipelines"
number: 20
module: "distributed-systems"
summary: "Two-phase commit, sagas, the outbox pattern, change data capture, and stream versus batch processing."
objectives:
  - "Compare two-phase commit with sagas"
  - "Publish events reliably with an outbox and CDC"
  - "Choose stream or batch processing for a data pipeline"
prerequisites: ["07-transactions-and-isolation", "14-asynchronous-messaging", "19-consensus-and-coordination"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Sagas (Garcia-Molina and Salem, SIGMOD 1987)"
    url: "https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf"
  - title: "Consensus on Transaction Commit (Gray and Lamport, 2006)"
    url: "https://www.microsoft.com/en-us/research/publication/consensus-on-transaction-commit/"
  - title: "Debezium documentation: Outbox Event Router"
    url: "https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html"
  - title: "KIP-98: Exactly Once Delivery and Transactional Messaging (Apache Kafka)"
    url: "https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging"
  - title: "The Dataflow Model (Akidau et al., VLDB 2015)"
    url: "https://www.vldb.org/pvldb/vol8/p1792-Akidau.pdf"
  - title: "Apache Flink documentation: Timely Stream Processing"
    url: "https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/"
---

## Why this matters

An order service saves a new order in its database and then publishes an `OrderPlaced` event so that the inventory, payment and email services can react. The code is two lines:

```python
# pseudocode: the dual-write bug
db.insert(order)            # 1. commit to the database
broker.publish(order_event)  # 2. publish to the message broker
```

At 500 orders per second, a process crash, deploy or broker hiccup between line 1 and line 2 is not rare. Suppose it happens to 1 in 100,000 orders (illustrative). That is about 430 orders a day that exist in the database but never reach payment or shipping. Swap the lines and you get the opposite: events for orders that were never saved, so customers get charged for nothing.

This is the **dual-write problem**: updating two systems that do not share a transaction. It is the everyday face of a bigger question. Once data lives in several services, each with its own database, how do you make a business operation that spans them either complete or cleanly undo, and how do you move the resulting events reliably into everything downstream?

## Mental model

Think of a business process as a chain of **local transactions**, each atomic within one service's database, connected by **durable messages**. The design question is how the chain behaves when a link fails.

```mermaid
flowchart LR
    API[Order API] --> TX["Local transaction: order row + outbox row"]
    TX --> DB[(Order DB)]
    DB -->|"CDC reads the log"| R[Relay]
    R --> LOG[(Event log)]
    LOG --> INV[Inventory]
    LOG --> PAY[Payment]
    LOG --> AN["Analytics stream"]
```

Notice there is no step where one process writes to two systems at once. The order and the event are committed together in one database. Everything after that is reading a log and retrying until done, which is safe as long as every consumer is idempotent. Atomic commit across services is the alternative that tries to make all databases commit as one; most designs between services avoid it, for reasons the next section makes concrete.

## Two-phase commit and its blocking problem

**Two-phase commit** (2PC) makes several participants (databases, or shards of one database) commit or abort a transaction together. A **coordinator** runs it:

1. **Prepare.** The coordinator asks every participant to prepare. Each participant makes the transaction's changes durable but not visible, keeps its locks, and votes **yes** (promising it can commit no matter what) or **no**.
2. **Commit or abort.** If all voted yes, the coordinator durably logs "commit" and tells everyone to commit. If any voted no or timed out, it logs "abort" and tells everyone to abort.

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant P1 as Payments DB
    participant P2 as Inventory DB
    C->>P1: prepare
    C->>P2: prepare
    P1-->>C: yes, locks held
    P2-->>C: yes, locks held
    Note over C: logs COMMIT, then crashes
    Note over P1,P2: in doubt, cannot commit or abort alone
    C->>P1: commit, after recovery
    C->>P2: commit, after recovery
```

### The blocking problem

After voting yes, a participant has given up the right to decide alone. If the coordinator crashes after collecting the votes but before the participant hears the decision, the participant is **in doubt**: it cannot abort (the coordinator may have decided commit and told someone else) and cannot commit (the coordinator may have decided abort). It must wait, **holding its locks**, until the coordinator recovers. Asking other participants helps only if one of them already heard the decision.

Put numbers on it. Suppose the inventory row for a popular item is locked by an in-doubt transaction and the coordinator takes 3 minutes to restart. Every other order for that item, say 50 per second, blocks behind the lock: 9,000 stuck requests, all timing out. That is 2PC's core weakness: **one node's failure blocks others**, and the protocol has no way around it.

Other costs:

- **Latency.** Two round trips plus durable log writes on the coordinator and every participant, with locks held throughout.
- **Availability.** Every participant must be up to commit. With 3 participants each 99.9% available, the chance that all are up is 0.999³ ≈ 99.7%.
- **Heterogeneity.** All participants must speak the same protocol (for example XA), which most message brokers and external APIs do not.

Three-phase commit tries to remove blocking but relies on bounded network delay, so it is not safe under partitions. The robust fix is to make the coordinator itself fault-tolerant: Gray and Lamport's **Paxos Commit** replicates the commit decision with consensus, so the decision survives a coordinator crash. This is roughly what distributed SQL databases do internally: 2PC across shards, where each shard and the transaction record are replicated by a consensus group (lesson 19). Inside one such database, 2PC works well. Across independently owned services, it is usually the wrong tool.

## Sagas: compensations instead of rollback

Garcia-Molina and Salem (1987) proposed the **saga**: a long-running transaction split into a sequence of local transactions T1, T2, ..., Tn, each with a **compensating transaction** C1, C2, ..., Cn-1 that semantically undoes it. The guarantee is that either all of T1 ... Tn run, or T1 ... Tj run followed by Cj ... C1.

Compensation is not rollback. A refund is not "the charge never happened": the customer sees both entries on their statement. An email cannot be unsent; its compensation is a follow-up email. Design compensations as business actions.

### Ordering steps

A useful way to order steps:

1. **Compensatable steps** first: they can be undone (create a pending order, reserve stock).
2. The **pivot**: the point of no return (capture payment). If it succeeds, the saga must complete.
3. **Retriable steps** last: they cannot fail for business reasons, only transiently, so they are retried until they succeed (send confirmation, request shipment).

```mermaid
stateDiagram-v2
    [*] --> OrderPending
    OrderPending --> StockReserved: reserve stock
    StockReserved --> PaymentCaptured: capture payment (pivot)
    StockReserved --> StockReleased: payment declined
    StockReleased --> OrderCancelled: cancel order
    PaymentCaptured --> OrderConfirmed: confirm, retry until done
    OrderConfirmed --> [*]
    OrderCancelled --> [*]
```

### Orchestration or choreography

| Style | How it works | Good for | Watch out for |
|---|---|---|---|
| Orchestration | A saga orchestrator stores the saga's state and tells each service what to do next | Many steps, clear ownership, easy to see where a saga is stuck | The orchestrator becomes a central component to operate |
| Choreography | Each service reacts to the previous service's events | 2 or 3 steps, loose coupling | The flow is spread across services and hard to trace |

### Sagas give up isolation

A saga's intermediate states are visible. Between "stock reserved" and "payment captured", another request can see the reserved stock. Between "payment captured" and a compensation, a report can count revenue that will be refunded. Countermeasures:

- **Semantic locks:** mark records as pending (`status = PENDING`) so other operations treat them carefully.
- **Commutative updates:** prefer "decrement by 1" over "set to 9", so interleaved sagas do not overwrite each other.

Every step and every compensation must be **idempotent**, because messages are delivered at least once and the orchestrator retries.

## The transactional outbox and change data capture

### The outbox

Back to the dual write. The **transactional outbox** fixes it by writing the event into the *same database*, in the *same transaction*, as the business change:

```sql
BEGIN;
INSERT INTO orders (id, customer_id, total, status)
  VALUES ('o-981', 'c-17', 42.00, 'PENDING');
INSERT INTO outbox (id, aggregate_id, type, payload, created_at)
  VALUES ('e-5531', 'o-981', 'OrderPlaced', '{"total": 42.00}', now());
COMMIT;
```

Either both rows commit or neither does. A separate **relay** then reads new outbox rows and publishes them to the broker. If the relay crashes after publishing but before recording progress, it publishes the same event again. So the outbox gives **at-least-once** delivery, and consumers must deduplicate by event ID.

```anim
{
  "type": "graph",
  "title": "Outbox relay delivers at least once",
  "nodes": [
    {"id": "api", "label": "Order API", "col": 0, "row": 1},
    {"id": "db", "label": "Order DB", "col": 1, "row": 1},
    {"id": "relay", "label": "Relay", "col": 2, "row": 1},
    {"id": "broker", "label": "Broker", "col": 3, "row": 1},
    {"id": "cons", "label": "Consumer", "col": 4, "row": 1}
  ],
  "edges": [
    {"from": "api", "to": "db", "label": "one transaction"},
    {"from": "db", "to": "relay", "label": "read outbox"},
    {"from": "relay", "to": "broker", "label": "publish"},
    {"from": "broker", "to": "cons", "label": "deliver"}
  ],
  "frames": [
    {"active": ["api", "db"], "edges": [["api", "db"]], "status": {"db": "order+outbox"}, "caption": "The order row and the outbox row commit in one transaction."},
    {"active": ["db", "relay"], "edges": [["db", "relay"]], "status": {"db": "order+outbox", "relay": "e-5531"}, "caption": "The relay reads the new outbox row, event e-5531."},
    {"active": ["relay", "broker"], "edges": [["relay", "broker"]], "status": {"db": "order+outbox", "broker": "e-5531"}, "caption": "It publishes the event to the broker."},
    {"muted": ["relay"], "status": {"db": "order+outbox", "relay": "crashed", "broker": "e-5531"}, "caption": "The relay crashes before recording its progress."},
    {"active": ["relay", "broker"], "edges": [["relay", "broker"]], "status": {"db": "order+outbox", "broker": "e-5531 twice"}, "caption": "After restart it publishes the same event again."},
    {"active": ["broker", "cons"], "edges": [["broker", "cons"]], "status": {"db": "order+outbox", "broker": "e-5531 twice", "cons": "applied once"}, "caption": "The consumer skips the repeat because e-5531 is already recorded."}
  ]
}
```

Notice that the duplicate is harmless only because the consumer, not the relay, deduplicates by event ID.

### Two ways to relay

| Relay | How | Pros | Cons |
|---|---|---|---|
| Polling | Query `outbox` for unpublished rows every N ms, publish, mark published | Simple, works with any database | Adds query load; latency at least the poll interval; ordering needs care |
| Change data capture (CDC) | Tail the database's replication log (for example a write-ahead log or binlog) and turn outbox inserts into messages | Low latency, no polling load, preserves commit order | Needs log access and a CDC connector to operate |

**Change data capture** reads the database's own change log, the same stream replicas use. Tools such as Debezium provide an outbox router that turns inserts into an outbox table into messages keyed by aggregate ID. Keying by aggregate (here the order ID) keeps all events for one order in one partition, so they stay in order.

CDC on ordinary tables also works, but it exposes your internal schema; the outbox gives a deliberate, versioned event contract.

### The consumer side

A consumer records each processed event ID in its own database, **in the same transaction** as the effect (often called an inbox or processed-events table). A redelivered event hits the unique key and is skipped. This is the same idea as the idempotency key in lesson 16.

## Exactly-once, honestly

Across an unreliable network, a message cannot be **delivered** exactly once: the sender cannot tell a lost message from a lost acknowledgement, so it must either resend (risking duplicates) or not (risking loss). What systems achieve is **effectively-once processing**: messages may be delivered more than once, but each one's **effect** is applied once.

Two ways to get there:

1. **At-least-once delivery plus idempotent processing.** Deduplicate by event ID, use upserts keyed by a natural ID, or make the operation naturally idempotent.
2. **Atomic commit of output and progress.** Commit the result and the input position together. Kafka's transactions (KIP-98) let a producer write output messages and the consumer's offsets atomically, so a consume-transform-produce job inside Kafka either fully happens or not. Stream processors such as Flink take consistent checkpoints of operator state plus input positions, and can use two-phase-commit sinks to publish output only when a checkpoint completes.

The boundary matters. Kafka's exactly-once covers reads and writes within Kafka. Sending an email or calling a payment API from inside the job is an external side effect that a replay will repeat, so it still needs an idempotency key. When a product claims "exactly-once", ask: exactly-once **for which effects, between which boundaries?**

## Stream versus batch processing

Events land in a log. What reads them?

**Batch processing** runs over a bounded data set, for example "all of yesterday's orders", on a schedule. **Stream processing** runs continuously over an unbounded data set and updates results as events arrive.

| Aspect | Batch | Stream |
|---|---|---|
| Input | Bounded, complete by the time the job runs | Unbounded, never complete |
| Latency | Minutes to hours | Milliseconds to seconds |
| Correctness | Simple: all data is present | Must handle late and out-of-order data |
| Reprocessing | Rerun the job | Replay the log from an offset |
| Operations | Scheduled jobs, easy to reason about | Always-on service with state and checkpoints |
| Typical use | Billing, reconciliation, training data, reports | Fraud checks, live dashboards, alerting, feeds |

### Event time, windows and watermarks

Streams need two notions of time. **Event time** is when something happened (the order was placed at 12:00:50 on the phone). **Processing time** is when the system sees it (the phone was offline and the event arrives at 12:03:10). Aggregate by event time if you want results that do not depend on network delays.

To aggregate an infinite stream you divide it into **windows**:

- **Tumbling:** fixed size, no overlap. Orders per minute: [12:00, 12:01), [12:01, 12:02).
- **Hopping (sliding):** fixed size, overlapping. A 5-minute window every 1 minute, for moving averages.
- **Session:** per key, closes after a gap of inactivity, for example 30 minutes without a click.

But when is the 12:00 window complete? Events can arrive late forever. A **watermark** is the processor's assertion: "I believe I have seen all events with event time below W." When the watermark passes a window's end, the window fires. A common heuristic is the **bounded out-of-orderness** watermark: W = (largest event time seen) − (allowed delay).

The Dataflow model paper (Akidau and colleagues, 2015) frames this as a trade-off among **completeness, latency and cost**: wait longer for stragglers and results are more complete but later. Events that arrive behind the watermark are **late**; you can drop them, send them to a side output, or allow a lateness period during which the window's result is updated and re-emitted.

A short trace with 1-minute tumbling windows and a 30-second allowed delay:

| Arrives (processing time) | Event time | Max event time seen | Watermark | Effect |
|---|---|---|---|---|
| 12:00:52 | 12:00:50 | 12:00:50 | 12:00:20 | Added to [12:00, 12:01) |
| 12:01:15 | 12:01:10 | 12:01:10 | 12:00:40 | Added to [12:01, 12:02) |
| 12:01:33 | 12:01:31 | 12:01:31 | 12:01:01 | Watermark passed 12:01: window [12:00, 12:01) fires |
| 12:01:40 | 12:00:58 | 12:01:31 | 12:01:01 | Late for [12:00, 12:01): update if within allowed lateness, else side output |

Notice that the window did not fire at 12:01:00 on the wall clock. It fired when the data showed time had moved past 12:01 plus the allowed delay.

## Worked example

A marketplace's checkout spans 3 services: Orders, Inventory and Payments, each with its own database. Peak load: 500 checkouts per second. Payment decline rate: 4% (illustrative).

**Step 1: why not 2PC?** The payment provider is an external API with no XA support, and Inventory is a different team's service. 2PC would hold stock locks across a payment call that takes up to 2 s, and a coordinator crash would block hot items. Choose an orchestrated saga.

**Step 2: define steps and compensations.**

| Step | Service | Action | Compensation |
|---|---|---|---|
| T1 | Orders | Create order, status PENDING | Mark order CANCELLED |
| T2 | Inventory | Reserve 1 unit (decrement available, add reservation) | Release reservation |
| T3 (pivot) | Payments | Capture payment, idempotency key = order ID | None needed after this point |
| T4 (retriable) | Orders | Mark order CONFIRMED, emit `OrderConfirmed` | Retried until done |

**Step 3: decline path.** At 4%, 500 × 0.04 = 20 sagas per second run C2 (release stock) and C1 (cancel order). Reserved stock is held for the duration of the payment call, about 2 s, so at any moment roughly 500 × 2 = 1,000 units are reserved but not sold (Little's law). For a flash sale with 1,000 units of one item, that is the entire stock; show those units as "reserved" rather than "sold out", and set a reservation expiry (for example 10 minutes) as a safety net if the orchestrator itself fails.

```anim
{
  "type": "sequence",
  "title": "A declined payment unwinds the saga",
  "participants": ["Orchestrator", "Orders", "Inventory", "Payments"],
  "messages": [
    {"from": "Orchestrator", "to": "Orders", "label": "T1 create order, PENDING", "caption": "T1: Orders creates the order with status PENDING."},
    {"from": "Orchestrator", "to": "Inventory", "label": "T2 reserve 1 unit", "caption": "T2: Inventory reserves one unit for the order."},
    {"from": "Orchestrator", "to": "Payments", "label": "T3 capture, key = order ID", "caption": "T3, the pivot: capture payment with the order ID as idempotency key."},
    {"from": "Payments", "to": "Orchestrator", "label": "declined", "caption": "The payment is definitely declined, as for 4% of checkouts."},
    {"from": "Orchestrator", "to": "Inventory", "label": "C2 release reservation", "caption": "Compensations run in reverse: C2 releases the reserved unit."},
    {"from": "Orchestrator", "to": "Orders", "label": "C1 mark CANCELLED", "caption": "C1 marks the order CANCELLED, and the saga ends cleanly."}
  ]
}
```

Notice that the compensations run in reverse order: C2 releases the stock before C1 cancels the order.

**Step 4: reliable messaging.** Every step's state change writes an outbox row in the same transaction. Each checkout generates about 4 events (OrderPlaced, StockReserved, PaymentCaptured, OrderConfirmed), so 2,000 outbox rows per second across the 3 databases. Use CDC so no service polls its database 10 times a second. Key events by order ID so each order's events stay in order. Each consumer stores processed event IDs with its effect, so redeliveries are skipped.

**Step 5: the payment call.** If the orchestrator times out on T3, it does not know if the capture happened (lesson 16). It retries with the same idempotency key, so the provider returns the original result instead of charging again. Only after a definite decline does it compensate.

**Step 6: downstream pipelines.**
- Fraud scoring needs a decision within 200 ms of `OrderPlaced`: a stream processor keyed by customer, with a 10-minute hopping window of order counts.
- Live sales dashboard: 1-minute tumbling windows on event time, 30-second bounded out-of-orderness watermark, late events within 5 minutes update the window.
- Finance reconciliation: a nightly batch job over the full day's `PaymentCaptured` events and the provider's settlement file. Batch fits: it needs completeness, not speed, and it is easy to rerun.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Two-phase commit | Atomic across participants; isolation via locks | Blocking on coordinator failure; locks held across round trips; all participants must support it | Shards inside one database system with a replicated coordinator |
| Saga (orchestrated) | No distributed locks; works with external APIs; visible state | No isolation; compensations to design and test | Multi-service business flows with several steps |
| Saga (choreographed) | Loose coupling, no central component | Flow hard to trace and change | Two or three steps owned by one team |
| Outbox with polling | Simple, any database | Poll load and latency | Low volume, no CDC infrastructure |
| Outbox with CDC | Low latency, ordered, no poll load | Connector to run, log access | Medium to high volume |
| Stream processing | Seconds-fresh results | State, checkpoints, late data handling | Fraud, alerting, live metrics |
| Batch processing | Complete data, simple reruns | Hours of latency | Billing, reconciliation, reports |

Failure modes:

- **Compensation fails.** A refund call errors. Compensations must be retried until they succeed and alert a human after a limit; never silently drop one.
- **Stuck saga.** The orchestrator crashes mid-saga. Persist saga state and resume it on restart; add timeouts that trigger compensation.
- **Poison event.** One malformed event blocks a partition forever. Route it to a dead-letter queue after N attempts.
- **Watermark too aggressive.** Many events arrive late and are dropped, so counts are low. Measure lateness and tune the allowed delay.

## Common mistakes

- **Dual writes to a database and a broker:** a crash between them loses or invents events. Use a transactional outbox.
- **Treating compensation as rollback:** compensations are new business actions that others may observe. Design them with the business, and make them idempotent.
- **Using 2PC across services you do not control:** one participant's outage blocks the others, and most APIs cannot participate. Use a saga.
- **Believing "exactly-once" covers external side effects:** replays repeat emails and API calls. Add idempotency keys at every boundary.
- **Aggregating by processing time:** results change with network delays and backlogs. Use event time with watermarks.
- **Streaming everything:** an always-on stream job for a daily report adds state, checkpoints and on-call work. Use batch when hours of latency are fine.

## In an interview

This topic surfaces in any design with more than one service touching a business operation: checkout, booking, money transfer, ride completion. Interviewers ask "What if payment fails after inventory is reserved?" or "How do other services find out about the new order?". A strong answer avoids cross-service 2PC, lays out a saga with explicit compensations and a pivot, uses an outbox with CDC for events, makes every consumer idempotent, and separates the real-time path (stream) from the reconciliation path (batch).

Likely follow-ups:

- **"Why not just use a distributed transaction?"** 2PC blocks if the coordinator fails after participants vote yes, holds locks across slow calls, and needs every participant to support the protocol. Within one database's shards with a replicated coordinator it is fine; across services it rarely is.
- **"Does Kafka give you exactly-once?"** Within Kafka, transactions make consume-transform-produce atomic. Effects outside Kafka still need idempotency. End-to-end it is effectively-once, not exactly-once delivery.
- **"What is a watermark?"** The processor's estimate that all events before time W have arrived; when it passes a window's end, the window emits. Later events are late and handled by policy.

## Practice

1. A booking saga has steps: hold seat (compensatable), charge card (pivot), issue ticket (retriable). The charge succeeds, then ticket issuance fails 3 times with a timeout. What should happen?

> [!TIP]
> **Answer:** Keep retrying ticket issuance with backoff and an idempotency key. After the pivot the saga must complete forward, not compensate. If retries exceed a limit, alert an operator; do not refund automatically unless the business has decided that is the policy.

2. With 1-minute tumbling windows and a bounded out-of-orderness watermark of 20 seconds, the largest event time seen is 09:15:25. Has window [09:14, 09:15) fired? An event with time 09:14:59 arrives now. Is it late?

> [!TIP]
> **Answer:** The watermark is 09:15:25 − 20 s = 09:15:05, which is past 09:15:00, so the window has fired. The event at 09:14:59 belongs to that window and is behind the watermark, so it is late: update the window if within allowed lateness, otherwise send it to a side output or drop it.

## Recap

- Writing to a database and a broker separately loses or invents events; the transactional outbox commits both in one local transaction.
- CDC tails the database log to publish outbox rows with low latency and in commit order; delivery is at-least-once.
- 2PC is atomic but blocks: after voting yes, a participant must wait for the coordinator, holding locks.
- Sagas chain local transactions with compensations; order steps as compensatable, pivot, retriable; they give up isolation.
- Exactly-once delivery is impossible over a lossy network; effectively-once processing comes from idempotency or atomic commit of output and progress.
- Batch suits complete, rerunnable work; streams suit fresh results and need event time, windows and watermarks.

## Further reading

- [Sagas (Garcia-Molina and Salem, 1987)](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf): the original idea of long-lived transactions with compensations.
- [Consensus on Transaction Commit (Gray and Lamport)](https://www.microsoft.com/en-us/research/publication/consensus-on-transaction-commit/): why 2PC blocks and how Paxos Commit removes the single coordinator.
- [Debezium Outbox Event Router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html): a concrete CDC-based outbox implementation and its table layout.
- [KIP-98: Exactly Once Delivery and Transactional Messaging](https://cwiki.apache.org/confluence/display/KAFKA/KIP-98+-+Exactly+Once+Delivery+and+Transactional+Messaging): what Kafka's idempotent producer and transactions guarantee, and where they stop.
- [The Dataflow Model (Akidau et al., 2015)](https://www.vldb.org/pvldb/vol8/p1792-Akidau.pdf): event time, windows, watermarks and triggers as a unified model for batch and stream.
- [Apache Flink: Timely Stream Processing](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/): a practical explanation of event time and watermarks in one stream processor.
