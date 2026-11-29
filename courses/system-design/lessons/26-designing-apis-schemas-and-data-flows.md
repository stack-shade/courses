---
title: "Designing APIs, schemas and data flows"
slug: 26-designing-apis-schemas-and-data-flows
order: 26
stage: D
module: architecture-mastery
summary: "Turn a requirements brief into an API contract, a schema driven by access patterns, and explicit synchronous and asynchronous data flows with clear consistency boundaries."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [25-comparing-architectures]
objectives:
  - "Design an API contract from user journeys, including idempotency, pagination and error semantics"
  - "Design a schema from an access-pattern table and justify each index"
  - "Explain which work belongs on the synchronous request path and which belongs on asynchronous paths"
  - "Diagnose where a design's consistency boundary sits and what users see across it"
  - "Calculate the row writes, storage and read load that one user action generates"
tags: [apis, schema, data-modeling, data-flow, consistency]
related:
  - ../projects/capstone/README.md
  - ../templates/design-doc.md
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/13-ticket-booking.md
  - ../case-studies/04-notification-service.md
slides: ../slides/26-designing-apis-schemas-and-data-flows.md
video: null
lastReviewed: 2026-11-29
---

# Designing APIs, schemas and data flows

## Why this matters

In lesson 25 the Tabby team chose candidate A: a modular monolith on a relational database, with append-only expenses and an outbox for asynchronous work. The decision record is approved. Now someone has to write the code, and the mobile team wants an API contract by Friday so they can start building screens.

This is where many designs fall apart. The box diagram never said what a request looks like, what happens when a phone retries on a flaky connection, or whether the balance shown right after adding an expense includes it. Each gap becomes a production bug: duplicate expenses from retries, balances that "jump back" after a read hits a lagging replica, or a notification for a rolled-back expense.

The skill in this lesson is translation: journeys into a contract, the contract's queries into a schema, and each request's work into "before the response" or "after". Along the way you draw a line around the data that must be consistent together. That line, the consistency boundary, is the most important line in the design.

## Mental model

Picture a restaurant. The menu is the API: a stable promise of what you can order. The kitchen layout is the schema: ingredients sit where the common dishes need them. Cooking happens while you wait; washing up happens after you leave. One table's order is handled as a unit, never half-served. That table is the consistency boundary.

Precisely:

- An **API contract** defines resources, operations, request and response shapes, error semantics, idempotency and pagination rules. It is a promise to clients that outlives any implementation.
- An **access pattern** is a specific query the system must serve, with its frequency, latency target and consistency need. Schemas and indexes are derived from access patterns, not the other way around.
- The **synchronous path** is the work done before responding. It should contain only what the user needs to see to trust that the action happened.
- An **asynchronous path** is work triggered by a durable record of the action (an outbox row, an event) and done later, with retries.
- A **consistency boundary** is the set of data that one transaction updates atomically. Inside it, invariants hold at every commit. Across it, data converges eventually and the product must tolerate the gap.

## How it works

### From journeys to operations

Start from the brief's journeys (lesson 23), not from tables:

1. Create a group and invite friends.
2. Add an expense: who paid, how much, split how.
3. See who owes whom in a group, simplified to the fewest payments.
4. Record a settlement ("Ben paid Ana 30 EUR").
5. Browse a group's expense history.
6. See "across all my groups, I owe 45 EUR and am owed 80 EUR".

Each journey becomes one or two operations. Resist exposing tables directly; expose the nouns users think in.

| Journey | Operation | Notes |
|---|---|---|
| 1 | `POST /v1/groups`, `POST /v1/groups/{groupId}/members` | Invite by link token |
| 2 | `POST /v1/groups/{groupId}/expenses` | Requires `Idempotency-Key` header |
| 2 (edit) | `POST /v1/groups/{groupId}/expenses/{expenseId}/revisions` | Append-only: an edit is a new revision |
| 3 | `GET /v1/groups/{groupId}/balances` | Returns net balances and suggested payments |
| 4 | `POST /v1/groups/{groupId}/settlements` | Requires `Idempotency-Key` |
| 5 | `GET /v1/groups/{groupId}/expenses?cursor=...&limit=50` | Cursor pagination, newest first |
| 6 | `GET /v1/me/summary` | Cross-group totals, may lag a few seconds |

### Contract details that prevent bugs

A request to add an expense:

```http
POST /v1/groups/g_7Hq2/expenses
Idempotency-Key: 3f1c9a52-6a0e-4c1b-9a77-2b8f0d9e41aa
Content-Type: application/json

{
  "description": "Dinner at the harbour",
  "currency": "EUR",
  "amountMinor": 12000,
  "paidBy": "u_ana",
  "split": { "type": "equal", "members": ["u_ana", "u_ben", "u_cy", "u_dev"] },
  "occurredAt": "2026-11-28T20:15:00Z"
}
```

Response `201 Created`:

```json
{
  "expense": { "id": "e_91kd", "revision": 1, "amountMinor": 12000, "currency": "EUR" },
  "shares": [
    { "userId": "u_ana", "owedMinor": 3000 },
    { "userId": "u_ben", "owedMinor": 3000 },
    { "userId": "u_cy",  "owedMinor": 3000 },
    { "userId": "u_dev", "owedMinor": 3000 }
  ],
  "groupVersion": 418,
  "balances": [
    { "userId": "u_ana", "netMinor": 9000 },
    { "userId": "u_ben", "netMinor": -3000 },
    { "userId": "u_cy",  "netMinor": -3000 },
    { "userId": "u_dev", "netMinor": -3000 }
  ]
}
```

Decisions embedded in that contract:

- **Money is an integer in minor units** (`12000` = 120.00 EUR). Floating point cannot represent 0.10 exactly, and rounding drift in a money app is a correctness bug. When a split does not divide evenly (100.00 EUR over 3 people), the server assigns the leftover cent deterministically, for example to the payer, and returns the exact shares so clients never compute them.
- **Idempotency key.** If the phone loses the response and retries, the server finds the stored key and returns the original response instead of creating a second expense. Keys are stored with the response for 24 hours.
- **`groupVersion`** is a counter that increases with every committed change in the group. Clients send `If-Match: 418` on edits to detect concurrent changes (optimistic concurrency) and get `409 Conflict` with the current version if someone else edited first.
- **Balances in the write response** give the user read-your-writes without depending on replica freshness.
- **Errors** use one shape, for example `{"error": {"code": "member_not_in_group", "message": "...", "field": "split.members[2]"}}`, with `400` for validation, `403` for a user who is not a member, `404` for an unknown group, `409` for version conflicts and `422` when the split does not add up.

### From access patterns to schema

List every query with its rate and need before drawing tables. Rates come from the lesson 24 model.

| # | Access pattern | Peak rate | Latency target (p99) | Consistency |
|---|---|---|---|---|
| AP1 | Insert expense with shares and balance changes | 77/s | 150 ms | Atomic within group |
| AP2 | Get balances for a group | 600/s | 80 ms | Read-your-writes for the writer |
| AP3 | List group expenses, newest first, paginated | 300/s | 100 ms | A few seconds stale is fine |
| AP4 | List my groups | 200/s | 80 ms | A few seconds stale is fine |
| AP5 | My cross-group summary | 100/s | 100 ms | Up to 10 s stale is fine |
| AP6 | Look up idempotency key | 100/s | 20 ms | Strong |

Schema (Postgres-style, simplified):

```sql
CREATE TABLE groups (
  group_id     TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  currency     CHAR(3) NOT NULL,
  version      BIGINT NOT NULL DEFAULT 0,
  created_at   TIMESTAMPTZ NOT NULL
);

CREATE TABLE group_members (
  group_id  TEXT REFERENCES groups,
  user_id   TEXT NOT NULL,
  role      TEXT NOT NULL,
  joined_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (group_id, user_id)
);
CREATE INDEX group_members_by_user ON group_members (user_id, group_id);   -- AP4

CREATE TABLE expenses (                      -- append-only
  group_id     TEXT NOT NULL,
  expense_id   TEXT NOT NULL,
  revision     INT  NOT NULL,
  amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
  paid_by      TEXT NOT NULL,
  description  TEXT,
  occurred_at  TIMESTAMPTZ NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL,
  is_current   BOOLEAN NOT NULL,
  PRIMARY KEY (group_id, expense_id, revision)
);
CREATE INDEX expenses_feed ON expenses (group_id, created_at DESC)
  WHERE is_current;                                                          -- AP3

CREATE TABLE expense_shares (
  group_id    TEXT NOT NULL,
  expense_id  TEXT NOT NULL,
  revision    INT  NOT NULL,
  user_id     TEXT NOT NULL,
  owed_minor  BIGINT NOT NULL,
  PRIMARY KEY (group_id, expense_id, revision, user_id)
);

CREATE TABLE balances (                      -- derived, updated in the same transaction
  group_id   TEXT NOT NULL,
  user_id    TEXT NOT NULL,
  net_minor  BIGINT NOT NULL,
  PRIMARY KEY (group_id, user_id)                                             -- AP2
);

CREATE TABLE outbox (
  id          BIGSERIAL PRIMARY KEY,
  group_id    TEXT NOT NULL,
  event_type  TEXT NOT NULL,
  payload     JSONB NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL
);
```

Every index names the access pattern it serves. Every primary key starts with `group_id`, so if data is ever sharded by group (a one-way door from lesson 25), hot queries stay within one shard. `balances` is a denormalised projection that can be recomputed from shares, and it carries an invariant: per group, the sum of `net_minor` is zero.

### The write path (synchronous)

```mermaid
sequenceDiagram
  participant App as Mobile app
  participant API as Tabby API
  participant DB as Postgres primary
  participant Relay as Outbox relay
  participant Q as Queue
  App->>API: POST /expenses (Idempotency-Key)
  API->>DB: lookup idempotency key
  alt key exists
    DB-->>API: stored response
    API-->>App: 201 (replayed)
  else new request
    API->>DB: BEGIN
    API->>DB: SELECT ... FROM groups FOR UPDATE (version check)
    API->>DB: INSERT expense, 4 shares
    API->>DB: UPDATE balances (4 rows, ordered by user_id)
    API->>DB: UPDATE groups SET version = version + 1
    API->>DB: INSERT outbox row, INSERT idempotency key + response
    API->>DB: COMMIT
    API-->>App: 201 with shares, balances, groupVersion
  end
  Relay->>DB: poll new outbox rows
  Relay->>Q: publish ExpenseAdded
```

Notice that the response is sent after the commit but before any asynchronous work, and that the outbox row commits in the same transaction as the expense, so an event exists if and only if the expense exists.

Locking the group row serialises writes within a group, acceptable because groups are small (a cap of 50 members). Updating balance rows in `user_id` order avoids deadlocks.

### The read paths and asynchronous paths

```mermaid
flowchart LR
  subgraph Sync[Synchronous reads]
    R1[GET balances] --> P[(Primary if user wrote in last 5 s, else replica)]
    R2[GET expenses feed] --> RR[(Read replica)]
    R3[GET my groups] --> RR
  end
  subgraph Async[Asynchronous consumers of ExpenseAdded]
    Q[[Queue]] --> N[Notifier: push to group members]
    Q --> S[Summary updater: user_totals table]
    Q --> F[Search indexer: expense descriptions]
  end
  S --> UT[(user_totals)]
  R4[GET me/summary] --> UT
```

Notice that each asynchronous consumer owns its own derived data and can fall behind or be replayed without affecting the correctness of group balances.

Rules for deciding the path:

- **Synchronous** if the user must see it to trust the action (the expense exists, balances changed) or if a failure must reject the request (validation, permission, version conflict).
- **Asynchronous** if it is a side effect for other people (notifications), a derived view outside the consistency boundary (cross-group totals, search), or slow and retryable (sending a monthly email summary).

### The consistency boundary

Tabby's consistency boundary is **one group**. Within a group, every commit leaves expenses, shares, balances and the group version consistent, and the zero-sum invariant holds. Across groups, nothing is atomic: `GET /v1/me/summary` reads `user_totals`, which the summary updater maintains from events and may lag by a few seconds. The product accepts that gap and shows "updated just now" text. Choosing the group as the boundary is what makes sharding by `group_id` possible later; a feature that needs atomic changes across groups (for example, moving an expense between groups) would cross the boundary and must be designed as two steps with compensation, not one transaction.

## Worked example

How much work does one "add expense" request create? Assume a 4-way equal split.

**Row writes per expense:** 1 expense + 4 shares + 4 balance updates + 1 group version update + 1 outbox row + 1 idempotency row = **12 row writes** in one transaction.

**Peak database write load from expenses:** 77 expenses/s x 12 = **924 row writes/s**. Add settlements (about 20/s at peak, each 1 settlement + 2 balances + 1 version + 1 outbox + 1 idempotency = 6 writes) for 120 writes/s, and other writes (comments, membership) at about 100 writes/s with about 3 row writes each, 300 writes/s. Total about **1,350 row writes/s** at peak, comfortably within what a single well-provisioned relational primary handles when transactions are short and indexed.

**Storage per expense:** expense row about 250 bytes, 4 shares x 80 bytes = 320 bytes, outbox row about 400 bytes (deleted after 7 days), idempotency row about 600 bytes (deleted after 24 hours). Durable data per expense is about 570 bytes; with index overhead of roughly 1x, about **1.1 KB**.

**Daily and yearly growth:** average expense rate of about 15/s (40 million/month in lesson 24) gives 15 x 86,400 = 1,296,000, about **1.3 million expenses/day**. 1.3 million x 1.1 KB = **1.4 GB/day**, about **520 GB/year** before replication. The outbox, retained 7 days, holds at most about 1.3 million x 7 x 400 bytes = 3.6 GB.

**Balance read path:** a group has at most 50 members, so `GET balances` reads at most 50 rows from one index range and computes suggested payments in memory. The greedy settle-up algorithm (match the largest debtor with the largest creditor, repeat) sorts at most 50 values, which takes microseconds. Computing it on read is cheaper than storing and invalidating it.

**Replica routing:** after a write, a short-lived marker (a signed `lastWriteAt` cookie) routes that user's balance reads to the primary for 5 seconds. If 10% of 600 balance reads/s come from recent writers, the primary takes about 60 reads/s and replicas 540/s.

## Trade-offs and failure modes

| Choice | Benefit | Cost or failure mode | When to choose differently |
|---|---|---|---|
| Balances updated synchronously in the expense transaction | Read-your-writes, invariant checked at every commit | Longer transactions; serialised writes per group | Huge groups (thousands of writers): move to per-member ledger rows and compute balances from aggregates |
| Balances computed on read from shares | No derived data to drift | Read cost grows with history size | Very low read traffic or small histories |
| Outbox plus relay | No lost or phantom events | Extra table, relay to operate, at-least-once delivery means consumers must be idempotent | Very simple systems may call the queue after commit and accept rare loss |
| Cursor pagination | Stable pages while new expenses arrive | Cannot jump to page 37 | Small, static lists can use offsets |
| Group as consistency boundary | Shardable, small transactions | Cross-group features need sagas | If most operations span groups, the boundary is wrong; redraw it |
| Return balances in write response | Avoids stale replica reads | Larger response; ties write handler to read model | Write-heavy APIs where clients never read immediately |

Failure modes to plan for:

- **Retry storms creating duplicates.** Prevented by idempotency keys scoped per user and endpoint; the stored response must be written in the same transaction as the expense, otherwise a crash between commit and storing the key reopens the hole.
- **Relay falls behind.** Notifications arrive late but balances remain correct. Alert on outbox age (oldest unpublished row older than 60 s).
- **Consumer processes an event twice.** At-least-once delivery means it will happen. Consumers record processed event IDs or make updates idempotent (`user_totals` updates keyed by event ID).
- **Replica lag spikes to minutes.** Expose lag as a metric; above a threshold, route feeds to the primary or show a "syncing" hint.

## Common mistakes

- Designing tables first and deriving the API from them, which leaks storage details into a contract you cannot change.
- Storing money as floating point, or letting clients compute shares and rounding.
- Adding indexes "just in case" instead of naming the access pattern each one serves; every index slows writes.
- Putting notifications or search indexing on the synchronous path, so a slow push provider makes adding an expense slow or fail.
- Publishing events directly to a queue after commit without an outbox, so a crash between the two loses events.
- Leaving the consistency boundary implicit until a feature needs a cross-shard transaction.

## Try it

Extend Tabby with **recurring expenses** ("rent, 1,800 EUR, split three ways, on the 1st of every month").

1. Write the API operations, including how a user pauses or edits a recurring rule.
2. Add rows to the access-pattern table, with rates. Assume 5% of groups have one recurring rule and the course's 2 million monthly users are in about 500,000 groups.
3. Design the table for rules and the index the scheduler needs to find rules due now.
4. Decide what runs synchronously and what runs asynchronously. Who creates the monthly expense, and how do you make sure a scheduler retry on the 1st does not create rent twice? (Hint: derive a deterministic idempotency key from rule ID and period, like `rule_42:2026-12`.)
5. Draw the write path as a sequence diagram. Compare your answer with the [distributed job scheduler case study](../case-studies/15-distributed-job-scheduler.md).

## Knowledge check

1. Why does Tabby return updated balances in the response to `POST /expenses` instead of letting the app call `GET /balances` immediately?

<details><summary>Answer</summary>
Reads may go to a replica that has not yet applied the write, so an immediate `GET` could show balances without the new expense, which looks like data loss. Returning balances read inside the committing transaction gives the writer read-your-writes without depending on replica freshness. Routing that user's reads to the primary for a few seconds covers follow-up screens.
</details>

2. A phone sends `POST /expenses`, the server commits, and the response is lost. The phone retries with the same `Idempotency-Key`. Walk through what happens, and say what would go wrong if the key were stored in a separate transaction after the commit.

<details><summary>Answer</summary>
The server looks up the key, finds the stored response from the first attempt, and returns it without creating a new expense. If the key were stored after the commit in a separate step, a crash between the two would leave the expense committed but no key recorded, so the retry would create a duplicate expense and double the debt. Writing the key and response in the same transaction makes "expense exists" and "key exists" atomic.
</details>

3. Which of these belong on the synchronous path for adding an expense: (a) validating that all split members belong to the group, (b) sending push notifications, (c) updating each member's cross-group totals, (d) updating group balances? Explain.

<details><summary>Answer</summary>
(a) and (d) are synchronous. Validation must reject bad requests before anything commits, and group balances are inside the consistency boundary and part of what the user needs to trust the action. (b) and (c) are asynchronous: notifications are side effects for other people and depend on external providers, and cross-group totals are outside the group boundary and can lag a few seconds. Both are driven from the outbox event.
</details>

4. A product manager asks for "move an expense from one group to another" as a single atomic action. Why is this harder than it looks in Tabby's design, and what would you propose?

<details><summary>Answer</summary>
The consistency boundary is one group, and every key starts with `group_id`, so if data is sharded by group the two groups may live on different shards with no shared transaction. Proposal: model it as two steps, a reversing revision in the source group and a new expense in the target group, coordinated by a small saga with an idempotent move ID and a compensation step (restore the source) if the target insert fails. The UI shows the move as pending until both steps complete. Alternatively, question whether the feature is worth crossing the boundary at all; "delete and re-add" may satisfy the need.
</details>

## Summary

- Start from user journeys and design the API as a long-lived contract: resource nouns, idempotency, pagination, versioning and one error shape.
- Write an access-pattern table with rates, latency and consistency needs, then derive tables and name the pattern behind every index.
- Keep the synchronous path to what the user must see and what must reject the request; push side effects to asynchronous consumers via an outbox.
- Draw the consistency boundary explicitly; choose it so that hot transactions stay inside one partition.
- Quantify one action end to end: row writes, bytes stored and read fan-out, so capacity estimates rest on the real write path.

## Further reading

- [Roy Fielding, "Architectural Styles and the Design of Network-based Software Architectures", chapter 5](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm) — the primary definition of REST's constraints, useful for knowing which ones you are actually relying on.
- [Google API Improvement Proposals (AIP)](https://google.aip.dev/) — a public, detailed set of API design rules on resources, pagination (AIP-158), errors and long-running operations.
- [RFC 9110, HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) — the authoritative meaning of methods, status codes and conditional requests such as `If-Match`.
- [Amazon DynamoDB Developer Guide, "Best practices for designing and architecting with DynamoDB"](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/best-practices.html) — a clear treatment of access-pattern-first modelling that transfers to relational design.
- [Stripe API reference, "Idempotent requests"](https://docs.stripe.com/api/idempotent_requests) — a production description of idempotency keys for money-moving APIs.
- [Martin Kleppmann, *Designing Data-Intensive Applications*](https://dataintensive.net/) — chapters 2, 7 and 11 on data models, transactions and derived data.

## Next

Continue with [Security, operations and migrations](27-security-operations-and-migrations.md), where Tabby's design gets a threat model, a deployment plan and a zero-downtime migration. Compare this lesson's write path with the [ticket booking case study](../case-studies/13-ticket-booking.md) and apply it to your [capstone](../projects/capstone/README.md) design doc.
