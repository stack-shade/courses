---
title: "Distributed Data Patterns"
slug: 18-distributed-data-patterns
order: 18
stage: C
module: distributed-systems
summary: "Keep data consistent across services with the transactional outbox, change data capture, sagas, CQRS, event sourcing and idempotent consumers, and explain why two-phase commit is usually avoided."
level: advanced
estimatedMinutes: 60
status: draft
prerequisites: [11-asynchronous-processing, 15-partial-failure-timeouts-and-retries, 17-consensus-and-coordination]
objectives:
  - "Explain the dual-write problem and why it cannot be fixed by ordering the writes"
  - "Design a transactional outbox or CDC pipeline with an idempotent consumer"
  - "Compare orchestrated and choreographed sagas and design compensations"
  - "Explain when CQRS and event sourcing are worth their cost"
  - "Diagnose why two-phase commit blocks and when it is still appropriate"
tags: [outbox, cdc, saga, cqrs, event-sourcing, idempotency, two-phase-commit]
related:
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/13-ticket-booking.md
  - ../case-studies/11-food-delivery.md
  - ../labs/11-failure-injection-drill.md
slides: ../slides/18-distributed-data-patterns.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

An order service saves a new order to its PostgreSQL database and then publishes an `OrderPlaced` event to a message broker so that payment, inventory and email services can react. One day the broker has a 90-second outage. The order rows are committed, but the publish calls fail. The order service logs an error and moves on. 1,400 customers have orders that will never be paid for, picked or emailed. A week later the opposite bug appears: a deploy kills a pod after it published the event but before the database commit finished. The warehouse ships goods for orders that do not exist.

Once data and responsibility are split across services, there is no single transaction to keep everything in step. This lesson covers the patterns that teams use instead: they make one local transaction the source of truth, move changes reliably from it, coordinate multi-step business processes with explicit compensation, and make every consumer safe to run twice.

## Mental model

Think of a restaurant. The waiter writes your order on a ticket and spikes it on the rail in the kitchen. The ticket is the record: if the waiter is called away, the order still exists, and cooks pick tickets off the rail at their own pace. If a dish cannot be made, nobody "rolls back" the evening; the waiter comes back and offers a substitute or a refund. That is the outbox (the rail), the consumer (the cook), and the saga with compensations (the substitute or refund).

Precisely: the **dual-write problem** occurs when one operation must update two systems that do not share a transaction, such as a database and a message broker. Any ordering of the two writes leaves a window where a crash makes them disagree. The patterns in this lesson replace the dual write with a **single atomic write** plus **reliable, at-least-once propagation** plus **idempotent processing**, which together give effectively-once outcomes.

## How it works

### The dual-write problem

Write database then publish: a crash between them loses the event. Publish then write database: a crash between them emits an event for something that never happened. Wrapping both in try/catch does not help, because the process can die at any instruction. Retrying the publish helps only while the process stays alive.

### Transactional outbox

Write the business row and an **outbox row** in the same local database transaction. A separate **relay** reads unpublished outbox rows, publishes them to the broker, and marks them published.

```mermaid
flowchart LR
  API[Order API] -->|"one transaction"| DB[("orders + outbox tables")]
  DB --> R[Outbox relay]
  R -->|publish| K[[Broker topic: orders]]
  K --> P[Payment consumer]
  K --> I[Inventory consumer]
  P --> D1[("processed_messages")]
  I --> D2[("processed_messages")]
```

Notice that the only atomic step is the database transaction; everything to its right is at-least-once and must tolerate duplicates.

Key details:

- The relay can crash after publishing but before marking the row, so it will publish again. Duplicates are normal; consumers must handle them.
- Order: publish in outbox insertion order per aggregate (for example per order ID), and use the aggregate ID as the partition key so a single consumer sees that order's events in sequence.
- Cleanup: delete or archive published rows on a schedule, or the table grows without bound.

### Change data capture

**Change data capture (CDC)** reads the database's own replication log (PostgreSQL's write-ahead log via logical decoding, MySQL's binlog) and turns committed changes into events. Tools such as Debezium do this. CDC can tail the outbox table (the cleanest option, since the outbox holds deliberately designed events) or the business tables directly (fast to adopt, but it leaks your internal schema to every consumer). CDC avoids polling load and preserves commit order, at the cost of operating a connector and handling schema changes in the log.

### Idempotent consumers and dedup tables

At-least-once delivery means every consumer will eventually see a duplicate. Two techniques make that harmless:

1. **Natural idempotency:** design the effect so repeating it changes nothing, for example `UPDATE orders SET status = 'PAID' WHERE id = 42 AND status = 'PENDING'`.
2. **Dedup table:** in the *same* transaction as the consumer's side effect, insert the message ID into a `processed_messages` table with a unique constraint. If the insert conflicts, the message was already handled; skip it and acknowledge.

```sql
BEGIN;
INSERT INTO processed_messages (message_id, processed_at)
VALUES ('evt-9f3a', now())
ON CONFLICT (message_id) DO NOTHING;
-- if 0 rows inserted: COMMIT and ack, already processed
UPDATE inventory SET reserved = reserved + 1 WHERE sku = 'A-17';
COMMIT;
```

The side effect and the dedup record commit together, so a crash in between leaves neither. If the side effect lives in an external system (an email provider, a card network), pass the message ID as that system's idempotency key instead.

### Sagas

A **saga** (Garcia-Molina and Salem, 1987) is a long-running business transaction split into local transactions `T1, T2, ..., Tn`, each with a **compensating action** `C1, ..., Cn-1` that semantically undoes it. If step `Tk` fails, the saga runs `Ck-1, ..., C1` in reverse. Compensations are not rollbacks: a sent email cannot be unsent, so the compensation is a follow-up email; a captured payment is compensated by a refund, which is a new ledger entry.

**Orchestration:** a central saga orchestrator (a state machine, often persisted in a database or a workflow engine like Temporal or AWS Step Functions) tells each service what to do and records progress.

**Choreography:** there is no coordinator; each service listens for events and emits its own (`OrderPlaced` leads to `PaymentCaptured`, which leads to `StockReserved`).

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant Pay as Payment
  participant Inv as Inventory
  participant Ship as Shipping
  O->>Pay: capture $59.00
  Pay-->>O: captured
  O->>Inv: reserve SKU A-17
  Inv-->>O: reserved
  O->>Ship: book courier
  Ship-->>O: failed, no courier
  O->>Inv: compensate: release A-17
  O->>Pay: compensate: refund $59.00
```

Notice that compensation runs in reverse order and each compensation is itself a normal, retryable, idempotent command.

| | Orchestration | Choreography |
|---|---|---|
| Flow visibility | One place shows the whole process | Spread across services' event handlers |
| Coupling | Services depend on orchestrator commands | Services depend on each other's events |
| Good for | Many steps, branching, timeouts, compensation | 2-4 steps, simple reactions |
| Risk | Orchestrator becomes a "god service" | Hidden cycles, hard to answer "where is order 42?" |

Sagas give up isolation: other transactions can see intermediate states (stock reserved, payment not yet captured). Design for it with semantic locks (a `PENDING` status that other flows respect), commutative updates, or re-reading values before committing.

### CQRS

**Command Query Responsibility Segregation** separates the write model (validates commands, enforces invariants, usually normalised) from one or more read models (denormalised views built for specific queries, often in a different store such as a search index or a cache). The read models are fed by events or CDC and are therefore eventually consistent with the write model. CQRS helps when read and write shapes differ greatly, for example a ledger that writes double-entry rows but serves "balance and last 20 transactions" pages millions of times per day.

### Event sourcing

**Event sourcing** stores the sequence of domain events (`Deposited 100`, `Withdrew 30`) as the source of truth instead of the current state. Current state is a fold over events, cached in snapshots. Benefits: a complete audit trail, the ability to rebuild new read models by replaying history, and natural fit with CQRS. Costs: event schema evolution forever (old events never change, so code must read every past version), replay time, and harder ad-hoc queries. It is a strong fit for ledgers and order lifecycles, and usually overkill for CRUD settings pages.

### Two-phase commit and why it is avoided

**Two-phase commit (2PC)** coordinates an atomic commit across participants. Phase 1: the coordinator asks every participant to *prepare*; each makes the change durable but holds locks and votes yes or no. Phase 2: if all vote yes, the coordinator says *commit*, otherwise *abort*.

The problem is the moment after a participant votes yes. It has promised to commit if told to, so it cannot decide alone. If the coordinator crashes then, the participant is **in doubt** and must hold its locks until the coordinator recovers. 2PC is a blocking protocol. It also adds at least two round trips per transaction, couples the availability of all participants (the transaction succeeds only if every one is up), and is poorly supported across message brokers and third-party APIs. It remains reasonable *inside* one database system whose coordinator is itself replicated with consensus (for example, distributed SQL databases commit across shards this way), but between independently owned services, sagas and outboxes are the norm.

## Worked example

A ticket platform sells 200,000 tickets in the first 10 minutes of a popular on-sale. Each purchase is a saga: reserve seat, capture payment, issue ticket, send email.

**Event volume.** 200,000 purchases ÷ 600 s ≈ 333 purchases per second. Each saga emits about 6 events (4 step results + 1 start + 1 completion), so about 2,000 events per second. Each outbox row is about 1 KB, so the outbox grows by about 2 MB per second, 1.2 GB over the 10 minutes. With hourly cleanup of published rows, the table stays under about 7.2 GB at this rate.

**Relay throughput.** A polling relay reads batches of 500 rows every 100 ms: up to 5,000 events per second, 2.5× headroom. Publish latency: up to 100 ms polling delay + about 5 ms broker write, so p99 end-to-end lag is about 110 ms, acceptable for a ticket purchase.

**Duplicates.** If the relay crashes once during the sale and re-publishes its last unmarked batch, up to 500 events are duplicated. The payment consumer's dedup table rejects them: its `processed_messages` table gains 2,000 rows per second; keeping 7 days of message IDs (each row about 60 bytes with index) is `2,000 × 86,400 × 7 × 60 B ≈ 72.6 GB` at sustained peak, much less on normal days. Seven days must exceed the broker's retention plus any replay window.

**Compensation rate.** Payment declines run at 3%. That is about 10 compensations per second (seat release), each idempotent. Seats released by compensation return to the pool within roughly one relay cycle plus consumer time, around 200 ms.

**2PC comparison.** If instead each purchase used 2PC across seat DB, payment and ticketing, a 3 s card-network stall would hold seat locks for 3 s on every in-flight purchase, about `333 × 3 = 1,000` seats locked at once, and a coordinator crash would leave them locked until recovery.

## Trade-offs and failure modes

| Pattern | Solves | Costs | Typical failure |
|---|---|---|---|
| Outbox (polling) | Dual write | Extra table, polling load, delay | Table bloat when cleanup stops |
| CDC | Dual write, ordering | Connector to run, log retention | Replication slot fills disk when connector stalls |
| Idempotent consumer | Duplicates | Dedup storage or careful effect design | Dedup window shorter than replay window |
| Orchestrated saga | Multi-service process | Orchestrator service and state | Compensation that is not idempotent |
| Choreographed saga | Simple flows | Hidden flow, tracing needed | Event cycles, lost "where is it?" visibility |
| CQRS | Divergent read and write shapes | Two models, eventual read consistency | Users see stale read model after a write |
| Event sourcing | Audit, rebuildable views | Schema evolution, replay cost | Unbounded replay times without snapshots |
| 2PC | Atomic cross-resource commit | Blocking, latency, coupled availability | In-doubt locks after coordinator failure |

## Common mistakes

- Publishing to the broker inside the database transaction and assuming that makes it atomic.
- Using CDC on internal tables and letting consumers depend on column names.
- Dedup tables written in a different transaction from the side effect.
- Compensations that assume the forward step fully happened (refunding a payment that was never captured).
- Choosing event sourcing for a simple CRUD domain because it sounds modern.
- Forgetting that a CQRS read model needs read-your-writes handling for the user who just wrote.
- Ignoring PostgreSQL replication slot growth when a CDC connector is down.

## Try it

Thought experiment, then code: in SQLite (Python standard library `sqlite3`), create `orders`, `outbox` and `processed_messages` tables. Write a function that inserts an order and its outbox row in one transaction, a relay loop that "publishes" by appending to a Python list and then marks rows, and a consumer that uses `INSERT OR IGNORE` into `processed_messages`. Kill the relay (raise an exception) between publish and mark, restart it, and confirm the consumer applies each order exactly once even though the list contains a duplicate.

Then apply the saga pattern to the [ticket booking case study](../case-studies/13-ticket-booking.md) and list each step's compensation. In [Lab 11: Failure-injection drill](../labs/11-failure-injection-drill.md), add a scenario where the broker is unavailable for 60 s.

## Knowledge check

1. Why can't you fix the dual-write problem by writing to the broker first and the database second?

<details><summary>Answer</summary>

A crash between the two writes then emits an event for a change that never committed. Either order leaves a window where the two systems disagree, because there is no shared transaction.

</details>

2. An outbox relay can publish the same event twice. Why, and where must that be handled?

<details><summary>Answer</summary>

The relay can crash after publishing but before marking the row as published, so on restart it publishes again. Consumers must be idempotent, either by natural design or with a dedup table updated in the same transaction as the side effect.

</details>

3. A saga has steps reserve seat, capture payment, issue ticket. Ticket issuance fails permanently. What runs, in what order?

<details><summary>Answer</summary>

Compensations in reverse: refund the payment, then release the seat. Each compensation must be idempotent and retryable, because it can fail or repeat too.

</details>

4. When would you prefer orchestration over choreography?

<details><summary>Answer</summary>

When the process has many steps, branches, timeouts or compensations, or when you need to answer "what state is order 42 in?" from one place. Choreography suits short flows of 2-4 simple reactions.

</details>

5. What makes 2PC a blocking protocol?

<details><summary>Answer</summary>

After a participant votes yes in the prepare phase, it may not commit or abort on its own. If the coordinator fails before sending the decision, the participant stays in doubt and holds its locks until the coordinator recovers.

</details>

6. What is the main long-term cost of event sourcing?

<details><summary>Answer</summary>

Event schema evolution: stored events are immutable, so code must understand every past event version forever. Replay time and the need for snapshots are also ongoing costs.

</details>

## Summary

- Writing to two systems without a shared transaction always has a crash window: the dual-write problem.
- The outbox (or CDC on an outbox) turns one atomic local write into reliable at-least-once events.
- At-least-once plus idempotent consumers (dedup table in the same transaction) gives effectively-once outcomes.
- Sagas split a business transaction into local steps with compensations; orchestrate complex flows, choreograph simple ones.
- CQRS and event sourcing are powerful for ledgers and lifecycles but cost real complexity.
- 2PC blocks on coordinator failure and couples availability; avoid it between independent services.

## Further reading

- [Garcia-Molina and Salem, Sagas (SIGMOD 1987)](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf) — the original saga paper and the idea of compensating transactions.
- [microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html) — concise pattern description with variants.
- [Debezium documentation](https://debezium.io/documentation/) — how log-based CDC works in practice, including the outbox event router.
- [Designing Data-Intensive Applications, chapters 9, 11 and 12 (Kleppmann)](https://dataintensive.net/) — 2PC, stream processing, CDC and event sourcing in depth.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — idempotency design for consumers and APIs.
- [Martin Fowler: CQRS](https://martinfowler.com/bliki/CQRS.html) and [Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html) — clear definitions and warnings about overuse.

## Next

Continue with [SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md). See these patterns under financial correctness in the [payments and ledger case study](../case-studies/12-payments-and-ledger.md), and as a reservation saga in the [ticket booking case study](../case-studies/13-ticket-booking.md).
