---
title: "Distributed transactions and event pipelines"
subtitle: "Module 4: Distributed systems"
---

<!-- layout: title -->
# Distributed transactions and event pipelines
2PC, sagas, outbox, CDC, and stream versus batch.

???
When one business operation spans several services, each with its own database, we need a way to finish it or cleanly undo it, and a reliable way to tell everyone downstream. That is this lesson.

---

<!-- layout: code -->
# The dual-write bug
```python
# pseudocode
db.insert(order)             # 1. commit
broker.publish(order_event)  # 2. publish
# crash between 1 and 2: order exists, nobody hears
# swap the lines: event for an order never saved
```

???
Two systems, no shared transaction. At five hundred orders a second, even a one in a hundred thousand failure rate loses about four hundred and thirty orders a day, using that illustrative rate. Swapping the lines just flips the bug.

---

<!-- layout: diagram -->
# The shape of the fix
```mermaid
flowchart LR
    API[Order API] --> TX["Order row + outbox row"]
    TX --> DB[(Order DB)]
    DB -->|"CDC"| LOG[(Event log)]
    LOG --> INV[Inventory]
    LOG --> PAY[Payment]
```
Never write to two systems in one step.

???
Commit the business change and the event together in one local transaction. Then read the database's log and publish, retrying until done. Everything downstream is safe as long as consumers are idempotent.

---

<!-- layout: section -->
# Two-phase commit
Atomic, but it can block.

???
First, the classic answer: make all participants commit as one. It is atomic, and it has a failure mode you must know.

---

<!-- layout: diagram -->
# 2PC and the in-doubt participant
```mermaid
sequenceDiagram
    participant C as Coordinator
    participant P1 as Payments
    participant P2 as Inventory
    C->>P1: prepare
    C->>P2: prepare
    P1-->>C: yes, locks held
    P2-->>C: yes, locks held
    Note over C: crashes before sending decision
```

???
After voting yes, a participant cannot decide alone. If the coordinator crashes before sending the decision, the participant is in doubt and must hold its locks until the coordinator recovers. That is the blocking problem.

---

<!-- layout: numbers -->
# What blocking costs
- **3 min** coordinator restart
- **50 orders/s** waiting on one locked item
- **9,000** requests stuck behind one row
- **0.999³ ≈ 99.7%** chance all 3 participants are up

???
One node's failure blocks everyone else who needs those locks. And every participant must be up to commit. Paxos Commit fixes blocking by replicating the decision, which is roughly what distributed SQL databases do internally. Across services, avoid it.

---

<!-- layout: section -->
# Sagas
Local transactions plus compensations.

???
The alternative is to give up atomicity across services and plan for undo. Each step commits locally, and failures are handled by new actions that reverse earlier ones.

---

<!-- layout: diagram -->
# A checkout saga
```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Reserved: reserve stock
    Reserved --> Paid: capture payment, pivot
    Reserved --> Cancelled: declined, release stock
    Paid --> Confirmed: retry until done
```

???
Compensatable steps come first, then the pivot, the point of no return, then steps that are retried until they succeed. A decline after reservation triggers the compensations in reverse order.

---

<!-- layout: anim -->
# A decline, step by step

```anim
{
  "type": "sequence",
  "title": "Decline after reservation",
  "participants": ["Orchestrator", "Orders", "Inventory", "Payments"],
  "messages": [
    {"from": "Orchestrator", "to": "Orders", "label": "T1 create order, PENDING", "caption": "Create the order as PENDING."},
    {"from": "Orchestrator", "to": "Inventory", "label": "T2 reserve 1 unit", "caption": "Reserve one unit of stock."},
    {"from": "Orchestrator", "to": "Payments", "label": "T3 capture, key = order ID", "caption": "Try to capture payment: the pivot."},
    {"from": "Payments", "to": "Orchestrator", "label": "declined", "caption": "The payment is declined."},
    {"from": "Orchestrator", "to": "Inventory", "label": "C2 release reservation", "caption": "Compensate: release the stock."},
    {"from": "Orchestrator", "to": "Orders", "label": "C1 mark CANCELLED", "caption": "Compensate: cancel the order."}
  ]
}
```

Compensations undo completed steps in reverse order.

???
The orchestrator creates a pending order and reserves one unit of stock. Then it tries the pivot, capturing payment with the order ID as the idempotency key. When the payment is declined, it releases the stock first and cancels the order last, the reverse of how they were done.

---

<!-- layout: bullets -->
# Sagas: what to remember
- Compensation is a new business action, not a rollback
- Order: **compensatable → pivot → retriable**
- No isolation: use pending states and commutative updates
- Every step and compensation must be **idempotent**

???
A refund is visible on a statement; an email cannot be unsent. Intermediate states are visible to others, so mark records pending. Messages arrive at least once, so every step must tolerate repeats.

---

<!-- layout: compare -->
# Orchestration versus choreography
## Orchestration
- Orchestrator stores saga state
- Easy to see where a saga is stuck
- Best for many steps
## Choreography
- Services react to each other's events
- Loosely coupled
- Flow is hard to trace beyond 2–3 steps

???
For most real checkout or booking flows, an orchestrator is easier to operate and debug. Choreography suits short flows owned by one team.

---

<!-- layout: code -->
# Transactional outbox
```sql
BEGIN;
INSERT INTO orders (id, status)
  VALUES ('o-981', 'PENDING');
INSERT INTO outbox (id, aggregate_id, type, payload)
  VALUES ('e-5531', 'o-981', 'OrderPlaced', '{}');
COMMIT;
-- relay or CDC publishes outbox rows: at-least-once
```

???
Both rows commit or neither does. A relay, either polling or change data capture reading the write-ahead log, publishes the outbox rows keyed by aggregate ID so each order's events stay in order. Duplicates are possible, so consumers dedupe by event ID.

---

<!-- layout: anim -->
# Why consumers must dedupe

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
    {"active": ["api", "db"], "edges": [["api", "db"]], "status": {"db": "order+outbox"}, "caption": "Order and outbox rows commit together."},
    {"active": ["relay", "broker"], "edges": [["relay", "broker"]], "status": {"db": "order+outbox", "broker": "e-5531"}, "caption": "The relay publishes e-5531."},
    {"muted": ["relay"], "status": {"db": "order+outbox", "relay": "crashed", "broker": "e-5531"}, "caption": "The relay crashes before saving progress."},
    {"active": ["relay", "broker"], "edges": [["relay", "broker"]], "status": {"db": "order+outbox", "broker": "e-5531 twice"}, "caption": "On restart it publishes e-5531 again."},
    {"active": ["broker", "cons"], "edges": [["broker", "cons"]], "status": {"db": "order+outbox", "broker": "e-5531 twice", "cons": "applied once"}, "caption": "The consumer dedupes by event ID."}
  ]
}
```

The outbox gives at-least-once delivery, not exactly-once.

???
The order and its outbox row commit together, and the relay publishes the event. If the relay crashes before it records that progress, it publishes the same event again after restart. The consumer has already stored that event ID with its effect, so it skips the repeat.

---

<!-- layout: statement -->
# Exactly-once delivery is impossible; effectively-once processing is not
Deliver at least once, apply each effect once.

???
A sender cannot tell a lost message from a lost acknowledgement. So systems redeliver, and make the effect happen once using idempotency or by committing output and input position atomically, like Kafka transactions or Flink checkpoints. External side effects still need idempotency keys.

---

<!-- layout: compare -->
# Stream versus batch
## Batch
- Bounded input, complete data
- Minutes to hours of latency
- Rerun to fix: billing, reconciliation
## Stream
- Unbounded input, never complete
- Milliseconds to seconds
- Needs event time and watermarks: fraud, live metrics

???
Batch is simpler and correct by construction because all data is present. Streams give fresh results but must decide when a window is complete despite late and out-of-order events.

---

<!-- layout: bullets -->
# Windows and watermarks
- **Tumbling:** fixed, no overlap; **hopping:** fixed, overlapping; **session:** gap-based
- Watermark W: "all events before W have arrived"
- Bounded out-of-orderness: W = max event time − allowed delay
- Window fires when W passes its end; later events are **late**

???
Aggregate by event time, not processing time, so results do not depend on network delays. The watermark trades completeness against latency. Late events can update the result within an allowed lateness, or go to a side output.

---

<!-- layout: numbers -->
# Worked example: checkout at peak
- **500 checkouts/s**, **4%** declined: 20 compensations/s
- **~1,000 units** reserved in flight during 2 s payment calls
- **2,000 outbox rows/s** published by CDC

???
Little's law tells us how much stock is held by in-flight sagas, which matters in a flash sale. The orchestrator retries the payment with the order ID as idempotency key, and only compensates after a definite decline.

---

<!-- layout: quiz -->
# After the pivot step succeeds, a retriable step keeps timing out. What now?
- Run compensations in reverse
- Keep retrying with backoff and alert after a limit (correct)
- Abort with two-phase commit
- Drop the saga

???
Past the pivot, the saga must complete forward. Retriable steps are retried idempotently; if they keep failing, a human decides.

---

<!-- layout: recap -->
# Recap
- Dual writes lose or invent events; use a transactional outbox
- 2PC blocks when the coordinator fails after yes votes
- Sagas: compensatable, pivot, retriable; no isolation
- Effectively-once = at-least-once + idempotent effects
- Batch for completeness, stream for freshness with watermarks

???
That closes the distributed systems module. You now have the tools to reason about failure, time, consistency, agreement and multi-service workflows. Next module turns to running these systems in production.
