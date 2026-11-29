---
theme: default
title: "Designing APIs, schemas and data flows"
info: "StackShade · System Design · Lesson 26"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/26-designing-apis-schemas-and-data-flows.md
---

# Designing APIs, schemas and data flows

From boxes to a contract, tables and paths

<!-- Say: Lesson 25 picked Tabby's architecture. Today we make it concrete enough that the mobile team can start building on Friday. -->

---

# Where designs fall apart

<v-clicks>

- Phone retries on a train: two expenses
- Read hits a lagging replica: balance "jumps back"
- Notification sent for a rolled-back expense
- All three are gaps between the box diagram and the code

</v-clicks>

<!-- Say: None of these are exotic. They are what happens when the API, schema and data flows are left implicit. -->

---

# Four definitions

- **API contract**: a long-lived promise to clients
- **Access pattern**: a query with rate, latency and consistency need
- **Sync path**: work done before the response
- **Consistency boundary**: data one transaction keeps correct together

<!-- Say: The restaurant picture: menu is the API, kitchen layout is the schema, cooking happens while you wait, washing up happens later, and one table's order is the consistency boundary. -->

---

# Journeys become operations

| Journey | Operation |
|---|---|
| Add expense | `POST /v1/groups/{id}/expenses` |
| Who owes whom | `GET /v1/groups/{id}/balances` |
| Settle up | `POST /v1/groups/{id}/settlements` |
| History | `GET .../expenses?cursor=&limit=50` |
| All my groups | `GET /v1/me/summary` |

<!-- Say: Expose the nouns users think in, not your tables. Edits are a new revision, because expenses are append-only from lesson 25. -->

---

# Contract details that prevent bugs

<v-clicks>

- Money as integer minor units: `12000` = 120.00 EUR
- Server computes shares and the leftover cent
- `Idempotency-Key` stored with the response
- `groupVersion` plus `If-Match` gives `409` on conflicts
- Balances returned in the write response

</v-clicks>

<!-- Say: Each bullet removes a class of bug. Floating-point money, duplicate retries, lost updates and stale reads all disappear at the contract level. -->

---

# Access patterns first

| AP | Query | Peak | p99 |
|---|---|---|---|
| 1 | Insert expense + balances | 77/s | 150 ms |
| 2 | Group balances | 600/s | 80 ms |
| 3 | Expense feed | 300/s | 100 ms |
| 4 | My groups | 200/s | 80 ms |
| 5 | Cross-group summary | 100/s | 100 ms |

<!-- Say: Write this table before drawing tables. Each index in the schema must point at one of these rows, or it should not exist. -->

---

# Schema shape

- Every primary key starts with `group_id`
- `expenses` append-only, `expense_shares` per member
- `balances (group_id, user_id, net_minor)` derived
- `outbox` row in the same transaction
- Invariant: per group, sum of `net_minor` = 0

<!-- Say: Leading with group_id keeps every hot query inside one future shard. The zero-sum invariant is our cheapest correctness check. -->

---

# The write path

```mermaid
sequenceDiagram
  participant App
  participant API
  participant DB as Postgres
  App->>API: POST /expenses (Idempotency-Key)
  API->>DB: BEGIN, lock group, check version
  API->>DB: insert expense + shares, update balances
  API->>DB: insert outbox + idempotency row, COMMIT
  API-->>App: 201 with balances, groupVersion
```

<!-- Say: Notice that the outbox row commits with the expense. An event exists if and only if the expense exists. -->

---

# Sync or async?

<v-clicks>

- **Sync**: validation, permission, version check, group balances
- **Async**: push notifications, cross-group totals, search index
- Rule: sync is what the user needs to trust the action

</v-clicks>

<!-- Say: A slow push provider must never make adding an expense slow. Side effects for other people go behind the outbox. -->

---

# Read and async paths

```mermaid
flowchart LR
  B[GET balances] --> P[(Primary if wrote in last 5 s)]
  F[GET feed] --> R[(Replica)]
  Q[[Queue]] --> N[Notifier]
  Q --> S[Summary updater] --> UT[(user_totals)]
```

<!-- Say: Each async consumer owns its derived data. It can lag or be replayed without touching group balances. -->

---

# The consistency boundary is one group

- Inside: expenses, shares, balances, version always agree
- Across groups: `user_totals` lags a few seconds
- Cross-group atomic features need a saga
- Boundary choice is what makes `group_id` sharding possible

<!-- Say: This is the most important line in the design. Draw it explicitly, and choose it so hot transactions never cross it. -->

---

# Worked numbers

<v-clicks>

- One 4-way expense: 12 row writes
- 77 expenses/s: 924 row writes/s
- Plus settlements and others: about 1,350 writes/s peak
- 1.1 KB per expense, 1.3 M/day: 1.4 GB/day, 520 GB/year

</v-clicks>

<!-- Say: Quantify one action end to end. Capacity estimates are only as good as your understanding of the real write path. -->

---

# Failure modes

- Retry storms: idempotency key in the same transaction
- Relay lag: alert when oldest outbox row is over 60 s
- Duplicate events: idempotent consumers keyed by event ID
- Replica lag spikes: metric plus fallback

<!-- Say: At-least-once delivery means duplicates will happen. Design consumers for it from day one. -->

---

# Recap

- Journeys, then contract, then access patterns, then schema
- Name the pattern behind every index
- Keep the sync path short; use an outbox for side effects
- Draw the consistency boundary explicitly
- Count the writes one action creates

<!-- Say: These five steps turn a box diagram into something the team can build without guessing. -->

---

# Next lesson

**27 · Security, operations and migrations**

Threat model, deployment strategy and a zero-downtime migration for Tabby.

<!-- Say: Next we make the design safe to run and safe to change: STRIDE, canaries, and the expand and contract migration pattern. -->
