---
theme: default
title: "Distributed Data Patterns"
info: "StackShade · System Design · Lesson 18"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/18-distributed-data-patterns.md
---

# Distributed Data Patterns

Lesson 18 · Stage C · Distributed systems and resilience

<!-- Say: Once data lives in several services, there is no single transaction to keep it in step. Today we learn the patterns teams use instead. -->

---

# The dual-write problem

<v-clicks>

- Save order, then publish event: broker down, **1,400 orders lost**
- Publish, then save: pod killed, **goods shipped for ghost orders**
- try/catch does not help: the process can die on any line

</v-clicks>

<!-- Say: Any ordering of two writes to systems that do not share a transaction has a crash window. The fix is to have one atomic write and propagate from it. -->

---

# The recipe

1. **One atomic local write**
2. **Reliable at-least-once propagation**
3. **Idempotent processing**

= effectively-once outcomes

<!-- Say: Keep this three-part recipe in your head. Every pattern today is one of these three parts. -->

---

# Transactional outbox

```mermaid
flowchart LR
  API[Order API] -->|one transaction| DB[("orders + outbox")]
  DB --> R[Relay]
  R --> K[[Broker]]
  K --> C[Consumers]
```

<!-- Say: The business row and the outbox row commit together. A relay publishes outbox rows and marks them. Everything to the right of the database is at-least-once. -->

---

# Change data capture

<v-clicks>

- Tail the database log: PostgreSQL WAL, MySQL binlog
- Preserves commit order, no polling
- Best: CDC on the **outbox** table
- Risky: CDC on internal tables leaks your schema
- Watch replication slot growth when the connector stalls

</v-clicks>

<!-- Say: Debezium is the common tool. CDC on an outbox gives you designed events with log-level reliability. -->

---

# Idempotent consumers

```sql
BEGIN;
INSERT INTO processed_messages (message_id)
VALUES ('evt-9f3a') ON CONFLICT DO NOTHING;
-- 0 rows? already done: commit and ack
UPDATE inventory SET reserved = reserved + 1
WHERE sku = 'A-17';
COMMIT;
```

<!-- Say: The dedup record and the side effect commit together, so a crash leaves neither. For external systems, pass the message ID as their idempotency key. -->

---

# Sagas

A business transaction = local steps `T1..Tn` + compensations `C1..Cn-1`.

<v-clicks>

- Failure at `Tk` runs `Ck-1 .. C1` in reverse
- Compensation is **semantic**: refund, not rollback
- Every compensation is retryable and idempotent

</v-clicks>

<!-- Say: You cannot unsend an email. The compensation is a follow-up email. A captured payment is compensated with a refund, which is a new ledger entry. -->

---

# Orchestrated saga

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant Pay as Payment
  participant Inv as Inventory
  participant Ship as Shipping
  O->>Pay: capture
  O->>Inv: reserve
  O->>Ship: book
  Ship-->>O: failed
  O->>Inv: release
  O->>Pay: refund
```

<!-- Say: Notice compensation runs in reverse. The orchestrator stores the saga state so it can resume after its own crash. -->

---

# Orchestration vs choreography

| | Orchestration | Choreography |
|---|---|---|
| Visibility | One place | Spread out |
| Fits | Many steps, timeouts | 2-4 simple steps |
| Risk | God service | Hidden cycles |

<!-- Say: If you cannot answer "where is order 42" quickly, you probably want an orchestrator. Also remember sagas have no isolation: use pending states as semantic locks. -->

---

# CQRS and event sourcing

<v-clicks>

- **CQRS:** separate write model from read models fed by events
- Read models are eventually consistent
- **Event sourcing:** events are the source of truth; state is a fold
- Gains: audit trail, rebuildable views
- Cost: event schema evolution forever

</v-clicks>

<!-- Say: Great for ledgers and order lifecycles. Overkill for a settings page. -->

---

# Why 2PC is avoided

```mermaid
sequenceDiagram
  participant Co as Coordinator
  participant P1 as Participant
  Co->>P1: prepare
  P1-->>Co: yes, locks held
  Note over Co: coordinator crashes
  Note over P1: in doubt, locks held
```

<!-- Say: After voting yes, a participant cannot decide alone. Coordinator failure blocks it with locks held. 2PC also couples every participant's availability. It is fine inside one database with a replicated coordinator, not between teams. -->

---

# Worked example: ticket on-sale

<v-clicks>

- 200,000 purchases in 600 s: **333 sagas/s**
- 6 events each: **2,000 events/s**, 2 MB/s of outbox
- Relay: 500 rows per 100 ms = 5,000/s, 2.5x headroom
- 3% declines: about 10 compensations/s
- 2PC with a 3 s card stall: about 1,000 seats locked

</v-clicks>

<!-- Say: Size the outbox, the relay and the dedup window. Seven days of dedup IDs at peak is about 73 gigabytes, much less on normal days. -->

---

# Recap

- Dual writes always have a crash window
- Outbox or CDC: one atomic write, at-least-once out
- Dedup in the same transaction as the effect
- Sagas with idempotent compensations
- CQRS and event sourcing when shapes or audit demand it
- Avoid 2PC across services

<!-- Say: Atomic local write, reliable propagation, idempotent processing. That is the whole lesson in one line. -->

---

# Next

**Lesson 19: SLOs and reliability engineering**

Case studies: Payments and ledger, Ticket booking

<!-- Say: Next we stop asking whether the system is correct and ask how reliable it needs to be, and how to measure that with SLOs and error budgets. -->
