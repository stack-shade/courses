---
title: "Design a payment system"
slug: "11-payment-system"
number: 11
level: "advanced"
summary: "Charge buyers through external payment providers without double charges or lost money, using idempotency keys, a payment state machine, a double-entry ledger, webhooks and reconciliation."
afterLesson: "20-distributed-transactions-and-event-pipelines"
estimatedMinutes: 65
status: "review"
sources:
  - title: "Idempotent requests (Stripe API reference)"
    url: "https://docs.stripe.com/api/idempotent_requests"
  - title: "Designing robust and predictable APIs with idempotency (Stripe blog)"
    url: "https://stripe.com/blog/idempotency"
  - title: "Implementing Stripe-like idempotency keys in Postgres (Brandur Leach)"
    url: "https://brandur.org/idempotency-keys"
  - title: "The Idempotency-Key HTTP header field (IETF draft)"
    url: "https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/"
  - title: "Receive events in your webhook endpoint (Stripe docs)"
    url: "https://docs.stripe.com/webhooks"
  - title: "Books: an immutable double-entry accounting database service (Square engineering blog)"
    url: "https://developer.squareup.com/blog/books-an-immutable-double-entry-accounting-database-service/"
---

## The problem

A buyer clicks "Pay $100" on a marketplace. Our server sends an authorisation request to a payment provider. The request times out after 10 seconds. Did the card get charged?

We do not know. The provider may have charged the card and the response got lost, or the request never arrived. If we retry blindly, we may charge the buyer twice. If we give up, we may have taken $100 and shipped nothing. And this is the easy case: the same uncertainty exists between every pair of systems that touch the money, including our own services, our database, the provider's webhooks and the bank's settlement files.

A payment system is mostly a machine for **turning uncertainty into certainty, without ever creating or destroying money by accident**. Throughput is modest compared with the other case studies; correctness is everything. This case study builds on [transactions and isolation](../../lessons/07-transactions-and-isolation/index.md), [partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md) and especially [distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md).

## Requirements

Scope: the payment platform inside a marketplace. Buyers pay with cards through one or more external payment providers (which talk to card networks and banks). The marketplace keeps a fee and pays sellers later. We do not build a card network or a bank.

### Functional

- Create a payment for an order, authorise it, capture it (immediately or later), void an uncaptured authorisation, refund fully or partially.
- Handle provider-side extra steps such as 3-D Secure authentication.
- Receive asynchronous status updates from providers through webhooks.
- Record every movement of money in a ledger, and pay sellers their balance on a schedule.
- Reconcile our records daily against provider settlement reports and bank statements.

**Out of scope:** fraud scoring (we leave a hook), currency conversion, tax, dispute evidence workflows, seller onboarding and identity checks.

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| No double charge | zero tolerance | A retry must never create a second charge. |
| No lost money | every cent traceable in the ledger | Auditors and regulators require it. |
| Consistency | ledger always balances | A non-balancing entry is a bug by definition. |
| Availability | 99.95% for payment creation | Downtime is directly lost revenue. |
| Latency | our overhead under 200 ms p99 on top of the provider | Providers already take 0.3 to 2 s. |
| Auditability | immutable history, retained 7+ years | Corrections are new entries, never edits. |
| Security | card numbers never touch our servers | Keeps PCI DSS scope small. |

The security row shapes the architecture: card details are collected by the provider's hosted fields or SDK in the browser, which return a **token**. Our systems only see tokens, never card numbers.

## Estimates

Illustrative assumptions:

- 10 million payments per day, average $40. That is $400 million per day of payment volume.
- Average rate: 10 M ÷ 86,400 ≈ **116 payments/s**. Flash sales reach 10× average, about **1,200 payments/s**.
- Each payment makes about 2 provider calls (authorise and capture) and receives about 2 webhooks: roughly 230 webhooks/s average.
- Ledger: about 3 journal entries per payment over its life (capture, settlement, payout share) with 2 to 3 lines each, so about 8 lines per payment: 80 M lines/day, ≈ 925 lines/s average and ≈ 9,000 lines/s at peak.
- Storage: 80 M lines × about 200 bytes ≈ 16 GB/day of ledger lines; over 7 years about 16 × 365 × 7 ≈ **41 TB**, plus payments, events and idempotency records.

These rates fit on a well-provisioned relational database with partitioning by time or merchant. **The scale problem here is not throughput; it is the cost of being wrong.** If 0.01% of volume were mishandled, that would be $40,000 per day. That is why we choose strongly consistent, transactional storage for money and accept the throughput ceiling that comes with it.

## API

```http
POST /v1/payments
Idempotency-Key: 9b2c6d1e-6a51-4f0e-8a65-2f0f3e1c7a10
Content-Type: application/json

{ "orderId": "ord_7781", "amount": { "value": 10000, "currency": "USD" },
  "paymentMethodToken": "pm_tok_abc", "capture": "automatic" }

201 Created
{ "paymentId": "pay_5512", "status": "captured", "amount": { "value": 10000, "currency": "USD" } }
```

- **Money is an integer in minor units plus an ISO 4217 currency code.** 10000 USD means $100.00. Never use floating point. Some currencies have zero minor units (JPY) and some three (KWD), so the currency table, not the code, decides the scale.
- `POST /v1/payments/{id}/capture` (optional amount for partial capture), `POST /v1/payments/{id}/void`, `POST /v1/payments/{id}/refunds`. Every mutating call takes an `Idempotency-Key`.
- `GET /v1/payments/{id}`: current state and history.
- `POST /v1/provider-webhooks/{provider}`: receives signed provider events. Not a public client API.

The response may be `202 Accepted` with `status: "processing"` when the provider outcome is not yet known. Clients must handle that state, and our system must resolve it. Telling a client "failed" when the true state is "unknown" is how double charges happen: the client retries with a new order.

## Data model

All money data lives in a relational database with serialisable or carefully reasoned transactions (see [transactions and isolation](../../lessons/07-transactions-and-isolation/index.md)).

| Table | Key | Purpose |
|---|---|---|
| `idempotency_keys` | `(merchant_id, key)` | request fingerprint, status, stored response, lock expiry |
| `payments` | `payment_id` | order, amount, currency, state, provider, version |
| `payment_attempts` | `attempt_id` | each provider call: provider idempotency key, request, response, outcome |
| `provider_events` | `(provider, event_id)` | raw webhooks, deduplicated |
| `outbox` | `event_id` | events to publish, written in the same transaction as state changes |
| `accounts` | `account_id` | ledger accounts: owner, type, currency |
| `journal_entries` | `entry_id` | one business event; unique reference to its cause |
| `ledger_lines` | `(entry_id, line_no)` | signed amounts per account; each entry sums to zero |

The payment state machine:

```mermaid
stateDiagram-v2
    [*] --> Created
    Created --> Authorizing: send to provider
    Authorizing --> RequiresAction: 3DS challenge
    RequiresAction --> Authorizing: buyer completes
    Authorizing --> Authorized: approved
    Authorizing --> Declined: declined
    Authorizing --> Unknown: timeout or 5xx
    Unknown --> Authorized: status query or webhook
    Unknown --> Declined: status query or webhook
    Authorized --> Captured: capture succeeds
    Authorized --> Voided: void or auth expiry
    Captured --> Refunded: refunds reach full amount
```

Two details make this machine safe:

1. **Unknown is a real state.** A timeout is not a failure. The payment sits in `Unknown` until we learn the truth from a status query or a webhook. A background resolver sweeps `Unknown` payments every minute.
2. **Every transition is a compare-and-set.** `UPDATE payments SET state='captured', version=version+1 WHERE payment_id=$1 AND state='authorized' AND version=$2`. If zero rows change, someone else (a webhook, a retry, the resolver) got there first, and we re-read rather than overwrite.

## High-level design

```mermaid
flowchart LR
    C["Checkout client"] --> API["Payments API"]
    API --> PS["Payment service"]
    PS --> PDB[("Payments DB with outbox")]
    PS --> AD["Provider adapter"]
    AD --> PR["External provider"]
    PR -->|"signed webhooks"| WH["Webhook receiver"]
    WH --> PDB
    PDB --> RL["Outbox relay"]
    RL --> EV["Event log"]
    EV --> LS["Ledger service"]
    LS --> LDB[("Ledger DB")]
    REC["Reconciliation"] --> LDB
```

Notice where the boundaries are. The payment service owns payment state and is the only writer to the payments DB (apart from the webhook receiver storing raw events). It never writes to the ledger directly in the same request; instead it writes an outbox row in the same transaction as the state change, and a relay publishes it. The ledger service consumes events and writes balanced journal entries. Reconciliation compares the ledger with external reports. Each arrow that crosses a boundary is at-least-once, so every receiver is idempotent.

Why not write the ledger in the same database transaction as the payment? At small scale you can, and it is simpler. We separate them because the ledger has different scaling, retention and access-control needs, and because the outbox gives the same guarantee: the ledger entry will eventually exist if and only if the state change committed.

```anim
{
  "type": "graph",
  "title": "A payment and its ledger entry",
  "nodes": [
    {
      "id": "c",
      "label": "Client",
      "col": 0,
      "row": 1
    },
    {
      "id": "api",
      "label": "Payments API",
      "col": 1,
      "row": 1
    },
    {
      "id": "ps",
      "label": "Payment service",
      "col": 2,
      "row": 1
    },
    {
      "id": "pr",
      "label": "Provider",
      "col": 3,
      "row": 0
    },
    {
      "id": "db",
      "label": "Payments DB",
      "col": 2,
      "row": 3
    },
    {
      "id": "rl",
      "label": "Outbox relay",
      "col": 3,
      "row": 3
    },
    {
      "id": "ev",
      "label": "Event log",
      "col": 4,
      "row": 3
    },
    {
      "id": "ls",
      "label": "Ledger service",
      "col": 5,
      "row": 3
    }
  ],
  "edges": [
    {
      "from": "c",
      "to": "api"
    },
    {
      "from": "api",
      "to": "ps"
    },
    {
      "from": "ps",
      "to": "pr",
      "label": "authorise"
    },
    {
      "from": "ps",
      "to": "db",
      "label": "state + outbox"
    },
    {
      "from": "db",
      "to": "rl"
    },
    {
      "from": "rl",
      "to": "ev",
      "label": "publish"
    },
    {
      "from": "ev",
      "to": "ls",
      "label": "post entry"
    }
  ],
  "frames": [
    {
      "active": [
        "c",
        "api",
        "ps"
      ],
      "edges": [
        [
          "c",
          "api"
        ],
        [
          "api",
          "ps"
        ]
      ],
      "caption": "A payment arrives with an idempotency key; peak is about 1,200 per second."
    },
    {
      "active": [
        "ps",
        "pr"
      ],
      "edges": [
        [
          "ps",
          "pr"
        ]
      ],
      "status": {
        "pr": "approved"
      },
      "caption": "The payment service calls the provider with a per-attempt provider key."
    },
    {
      "active": [
        "ps",
        "db"
      ],
      "edges": [
        [
          "ps",
          "db"
        ]
      ],
      "status": {
        "db": "1 commit"
      },
      "caption": "State change and outbox row commit in one local transaction."
    },
    {
      "active": [
        "db",
        "rl",
        "ev"
      ],
      "edges": [
        [
          "db",
          "rl"
        ],
        [
          "rl",
          "ev"
        ]
      ],
      "caption": "The relay publishes the outbox row, possibly twice."
    },
    {
      "active": [
        "ev",
        "ls"
      ],
      "edges": [
        [
          "ev",
          "ls"
        ]
      ],
      "status": {
        "ls": "balanced"
      },
      "caption": "The ledger posts a balanced entry once, deduplicated by source event ID."
    }
  ]
}
```

Notice that the payment service never writes the ledger directly; every hop after the commit is at-least-once and deduplicated by its receiver.

## Deep dives

### Deep dive 1: idempotency keys end to end

The client generates a unique key (a UUID) per logical operation, such as "pay for order 7781", and sends it with every retry of that operation. The server promises: **the same key always produces the same result, and the side effect happens at most once.**

The key table:

```sql
CREATE TABLE idempotency_keys (
  merchant_id   bigint      NOT NULL,
  key           text        NOT NULL,
  request_hash  bytea       NOT NULL,
  status        text        NOT NULL,  -- 'in_progress' or 'completed'
  recovery_point text       NOT NULL DEFAULT 'started',
  response_code int,
  response_body jsonb,
  locked_until  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (merchant_id, key)
);
```

Claiming a key is a single atomic insert:

```sql
INSERT INTO idempotency_keys (merchant_id, key, request_hash, status, locked_until)
VALUES ($1, $2, $3, 'in_progress', now() + interval '30 seconds')
ON CONFLICT (merchant_id, key) DO NOTHING
RETURNING key;
```

If a row comes back, this request owns the key and proceeds. If not, read the existing row and decide:

| Existing row | Response |
|---|---|
| `request_hash` differs | `422`: the key was reused for a different request; a client bug |
| `completed` | replay the stored `response_code` and `response_body` exactly |
| `in_progress`, lock not expired | `409 Conflict`: another attempt is running; retry later |
| `in_progress`, lock expired | take over the lock with a conditional update and resume from `recovery_point` |

The last row is the subtle one. The server that owned the key may have crashed halfway. The request is therefore broken into **atomic phases**, each a local transaction that also advances `recovery_point`: for example `started` → `payment_created` → `provider_called` → `finished`. A resumed request skips completed phases. Brandur Leach's write-up on implementing this in Postgres describes the pattern in detail.

**The foreign call in the middle.** The provider call cannot be inside our database transaction. So we make it idempotent too: each attempt has a deterministic provider-side idempotency key such as `pay_5512-auth-1`, stored in `payment_attempts` **before** we call. If we crash after calling, the resumed request calls again with the same provider key, and the provider returns the original result instead of charging again. Most payment provider APIs support idempotency keys for exactly this reason.

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Payment service
    participant DB as Payments DB
    participant PR as Provider
    C->>P: POST /payments, key K
    P->>DB: claim K, create payment, attempt key pay_5512-auth-1
    P->>PR: authorize with provider key pay_5512-auth-1
    PR--xP: response lost, timeout
    P->>DB: state Unknown
    P-->>C: 202 processing
    C->>P: retry POST /payments, key K
    P->>DB: K in progress, lock expired, resume
    P->>PR: authorize with same provider key
    PR-->>P: approved, original result replayed
    P->>DB: state Authorized, outbox event, K completed
    P-->>C: 201 authorized
```

Read the sequence carefully: the client's retry and the provider's replay cooperate. Neither layer alone prevents a double charge. Keys expire after a retention window (Stripe documents 24 hours for its API, checked November 2026); after that a reused key is treated as new, so clients must not retry indefinitely.

### Deep dive 2: the double-entry ledger

A balance column that services increment and decrement cannot answer "why is this balance $312.40?" and silently drifts when a bug updates it twice. Accounting solved this centuries ago with **double-entry bookkeeping**: every movement of money is recorded as an entry with at least two lines, and the lines sum to zero. Money is never created or destroyed, only moved between accounts.

We use a signed convention: debits are positive, credits are negative, and every journal entry sums to zero per currency.

Worked example (illustrative fees): a $100.00 purchase, a 10% marketplace fee, and a $3.20 provider fee.

| Entry | Account | Amount (cents) |
|---|---|---|
| 1. Capture | `provider_receivable` | +10,000 |
| | `seller_payable:s_31` | −9,000 |
| | `platform_revenue` | −1,000 |
| 2. Settlement from provider | `bank_cash` | +9,680 |
| | `provider_fee_expense` | +320 |
| | `provider_receivable` | −10,000 |
| 3. Payout to seller | `seller_payable:s_31` | +9,000 |
| | `bank_cash` | −9,000 |

Check each entry: 10,000 − 9,000 − 1,000 = 0; 9,680 + 320 − 10,000 = 0; 9,000 − 9,000 = 0. After all three, `provider_receivable` is back to zero, which means "the provider paid us everything it owed for this payment". A receivable that stays non-zero for days is a reconciliation signal on its own.

The schema enforces balance in the database, not just in application code:

```sql
CREATE TABLE ledger_lines (
  entry_id     bigint  NOT NULL REFERENCES journal_entries (entry_id),
  line_no      smallint NOT NULL,
  account_id   bigint  NOT NULL REFERENCES accounts (account_id),
  amount_minor bigint  NOT NULL CHECK (amount_minor <> 0),
  currency     char(3) NOT NULL,
  PRIMARY KEY (entry_id, line_no)
);

CREATE FUNCTION check_entry_balanced() RETURNS trigger AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM ledger_lines WHERE entry_id = NEW.entry_id
             GROUP BY currency HAVING sum(amount_minor) <> 0) THEN
    RAISE EXCEPTION 'journal entry % does not balance', NEW.entry_id;
  END IF;
  RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER entry_balanced
  AFTER INSERT ON ledger_lines
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION check_entry_balanced();
```

The trigger is deferred, so it runs at commit after all lines of the entry exist. An unbalanced entry fails the whole transaction.

**Rules that keep a ledger trustworthy:**

- **Append-only.** Never `UPDATE` or `DELETE` a line. A mistake is fixed by a reversing entry plus a correct entry, so history shows both.
- **Idempotent posting.** `journal_entries` has a unique `source_event_id`. The ledger service inserts with `ON CONFLICT DO NOTHING`, so a redelivered event cannot post twice.
- **Balances are derived.** A balance is the sum of lines. For speed, keep a balance table updated in the same transaction as the lines, and periodically verify it against the sum.
- **Hot accounts.** `platform_revenue` receives a line from every payment. Updating its balance row 1,200 times per second serialises on one row lock. Fixes: do not maintain a live balance for accounts that never need a real-time check, or split the account into N sub-accounts (for example `platform_revenue:07`) chosen at random and summed when read.

```anim
{
  "type": "bars",
  "title": "Row updates per second on the platform revenue balance",
  "unit": "updates/s per row",
  "frames": [
    {
      "bars": [
        {
          "label": "1 balance row",
          "value": 1200
        }
      ],
      "highlight": [
        "1 balance row"
      ],
      "caption": "At the 1,200 payments/s peak, one balance row takes 1,200 updates per second."
    },
    {
      "bars": [
        {
          "label": "sub-account 00",
          "value": 150
        },
        {
          "label": "sub-account 01",
          "value": 150
        },
        {
          "label": "sub-account 02",
          "value": 150
        },
        {
          "label": "sub-account 03",
          "value": 150
        },
        {
          "label": "sub-account 04",
          "value": 150
        },
        {
          "label": "sub-account 05",
          "value": 150
        },
        {
          "label": "sub-account 06",
          "value": 150
        },
        {
          "label": "sub-account 07",
          "value": 150
        }
      ],
      "caption": "Split into 8 random sub-accounts, each row takes about 150 updates per second."
    }
  ]
}
```

Notice that the total is unchanged; splitting only spreads the lock, and reading the balance now means summing 8 rows (8 is an illustrative choice).

### Deep dive 3: provider webhooks

Providers tell us about events asynchronously: an authorisation that completed after 3-D Secure, a capture, a refund, a dispute. Webhooks are delivered **at least once**, possibly **out of order**, possibly **never** (if our endpoint was down beyond the provider's retry window), and anyone on the internet can send a forged one.

The receiver does as little as possible, safely:

1. **Verify the signature** using the provider's shared secret (typically an HMAC over the timestamp and raw body) and reject timestamps outside a few minutes to prevent replays.
2. **Store the raw event** with `INSERT INTO provider_events (provider, event_id, payload, received_at) ... ON CONFLICT (provider, event_id) DO NOTHING`. Duplicates disappear here.
3. **Return 2xx quickly.** Slow processing makes the provider time out and redeliver, which creates more duplicates.
4. **Process asynchronously.** A worker applies each event to the payment state machine using the compare-and-set transitions.

**Out-of-order events.** A `charge.captured` event may arrive before `charge.authorized`. Two strategies, both valid:

- Apply only valid transitions and, if an event is "ahead" of our state, fetch the current object from the provider's API and move to that state. The webhook becomes a hint that something changed; the provider's API is the source of truth.
- Ignore events whose sequence or timestamp is older than what we have already applied.

**Missing events.** Never rely on webhooks alone. The resolver that sweeps `Unknown` payments also sweeps any payment that has sat in a non-terminal state longer than expected and queries the provider directly.

### Deep dive 4: exactly-once effects and reconciliation

"Exactly-once delivery" between distributed components is not achievable in general: a sender cannot tell a lost message from a lost acknowledgement. What we can build is **exactly-once effect**: at-least-once delivery plus idempotent processing (see [distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md)).

Our pipeline does this at every hop:

| Hop | Delivery | Deduplication |
|---|---|---|
| Client to API | client retries | `idempotency_keys` |
| Payment service to provider | our retries | provider idempotency key per attempt |
| Provider to webhook receiver | provider retries | unique `(provider, event_id)` |
| State change to event log | transactional outbox, relay retries | unique `event_id` |
| Event log to ledger | consumer redelivery | unique `source_event_id` on journal entries |
| Ledger to seller payout | scheduler retries | payout ID used as bank transfer reference and idempotency key |

The transactional outbox is the hinge: the payment state change and its outbox row commit in one local transaction, so there is never a state change without an event or an event without a state change. A relay reads unsent rows and publishes them, possibly twice, which the consumers tolerate.

**Reconciliation** is the safety net under all of it. Every day, the provider publishes a settlement report listing each transaction, its gross amount, fee and net, grouped into settlement batches. The bank statement shows each batch arriving as a single deposit. We match three ways:

```mermaid
flowchart LR
    PAY["Our payments"] --> M1["Match by provider reference"]
    SR["Provider settlement report"] --> M1
    M1 --> M2["Match batch net to ledger receivable"]
    M2 --> M3["Match batch to bank deposit"]
    BANK["Bank statement"] --> M3
    M3 --> OK["Matched"]
    M1 --> BR["Breaks queue"]
    M2 --> BR
    M3 --> BR
```

Breaks fall into a few categories: a transaction in our records but not the provider's (often a timing cut-off; it appears in tomorrow's file), in the provider's but not ours (the dangerous one: money moved that we did not record, often a missed webhook), amount mismatches (fees, partial captures, currency rounding), and status mismatches (we say captured, they say refunded). Illustratively, if 99.98% of 10 M transactions match automatically, 2,000 breaks remain per day. Most resolve on the next file; rules resolve known patterns; the rest go to an operations queue, and every resolution is posted as a ledger correction entry, never an edit.

## Bottlenecks and failure modes

| Failure | Danger | Mitigation |
|---|---|---|
| Provider timeout | double charge on blind retry | `Unknown` state, same provider idempotency key, resolver |
| Client double-click or retry | duplicate payment | client idempotency key per order |
| Crash between phases | half-finished request | atomic phases with recovery points; lock expiry takeover |
| Webhook endpoint down | missed state changes | provider retries plus active polling of non-terminal payments |
| Forged webhook | fake "paid" status | signature verification, timestamp tolerance, fetch object from provider API |
| Hot ledger account | lock contention at peak | sub-accounts or no live balance |
| Provider outage | all payments fail | second provider with routing; but never move an `Unknown` payment to another provider |
| Authorisation expires before capture | capture fails days later | capture within the network's authorisation window; track and alert |
| Ledger consumer lag | stale balances, late payouts | monitor lag; payouts read only fully posted periods |

The provider-outage row hides a trap. Failing over to a second provider is good for new payments. Failing over a payment whose outcome at the first provider is unknown can charge the buyer twice, once at each provider. Resolve first, then retry elsewhere.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Ledger in the same DB transaction as payments | simplest; no outbox | couples scaling and retention; one large database | early stage, single team |
| Separate ledger via outbox | independent scaling, clear ownership | eventual consistency between payment and ledger, more moving parts | multiple products post to one ledger |
| Live balance rows | fast balance checks | hot rows, drift risk | wallets that must not go negative |
| Derived balances only | no contention, no drift | slower reads | revenue and expense accounts |
| Synchronous capture | simple flow | capture failures block checkout | digital goods |
| Delayed capture | capture only what ships; partial captures | authorisation expiry, more states | physical goods, marketplaces |
| One provider | simple integration | single point of failure, no price leverage | small volume |
| Multiple providers with routing | resilience, cost and approval-rate optimisation | more adapters, reconciliation per provider | large volume or many countries |

Two-phase commit across our database and the provider is not an option: the provider does not participate in our transactions. That is why the design uses idempotency, state machines and reconciliation instead, which is the saga-style approach from the [distributed transactions lesson](../../lessons/20-distributed-transactions-and-event-pipelines/index.md).

## Evolution

**At 10× (12,000 payments/s peak).** Shard the payments database by `merchant_id`, which keeps a payment, its attempts and its idempotency keys on one shard. Shard the ledger by account owner, and design accounts so most journal entries touch a single shard: give each shard its own platform revenue and receivable sub-accounts, and settle between shards with periodic internal transfer entries. Add provider routing by cost, approval rate and health. Reconciliation becomes a distributed batch job partitioned by provider and day.

**At 100×.** Payments go multi-region, with each merchant homed in one region so its money data has a single writer; cross-region failover is a planned, fenced promotion rather than active-active writes (see [multi-region architecture](../../lessons/26-multi-region-architecture/index.md)). Purpose-built ledger databases designed for very high rates of balanced transfers become worth evaluating. Continuous reconciliation replaces the daily batch as providers offer streaming reports.

What does not change: integer money, idempotency at every hop, compare-and-set state transitions, append-only balanced entries, and reconciliation as the final check.

## Interview walkthrough

| Time | Step | What to say and draw |
|---|---|---|
| 0 to 5 min | Clarify | Marketplace payments through external providers; authorise, capture, refund, payouts. Card data tokenised by the provider. Correctness over throughput. |
| 5 to 10 min | Estimate | 116 payments/s average, 1,200 peak; about 9,000 ledger lines/s peak; 41 TB over 7 years. Conclude: one relational cluster, the risk is correctness. |
| 10 to 15 min | API | `POST /payments` with `Idempotency-Key`; integer minor units; `processing` as a valid response. |
| 15 to 20 min | Data | Payment state machine with `Unknown`; idempotency table; ledger tables. |
| 20 to 28 min | High-level | Payment service, provider adapter, webhook receiver, outbox, ledger, reconciliation. |
| 28 to 40 min | Deep dives | Timeout sequence with both idempotency keys; double-entry worked example; webhooks; exactly-once effects per hop. |
| 40 to 45 min | Wrap-up | Reconciliation breaks, provider failover trap, sharding by merchant at 10×. |

Likely follow-up questions:

- **"What if the client never retries after a timeout?"** The resolver queries the provider for `Unknown` payments and settles them; the order service learns the outcome from the event log and notifies the buyer.
- **"Can a refund exceed the captured amount?"** Not if the refund transaction checks the sum of existing refunds under a row lock on the payment, and the ledger rejects an entry that would push `seller_payable` below policy limits.
- **"Why not floats with rounding?"** Binary floating point cannot represent most decimal fractions exactly, so sums drift by fractions of a cent; integer minor units add exactly.

## Further reading

- [Stripe API: idempotent requests](https://docs.stripe.com/api/idempotent_requests): how a major provider defines key semantics and retention.
- [Designing robust and predictable APIs with idempotency](https://stripe.com/blog/idempotency): why retries plus keys are the foundation of safe payment APIs.
- [Implementing Stripe-like idempotency keys in Postgres](https://brandur.org/idempotency-keys): atomic phases and recovery points, with SQL.
- [The Idempotency-Key HTTP header field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/): the IETF draft standardising the header and its error responses.
- [Stripe webhooks](https://docs.stripe.com/webhooks): signature verification, retries and out-of-order delivery from a provider's view.
- [Books: an immutable double-entry accounting database service](https://developer.squareup.com/blog/books-an-immutable-double-entry-accounting-database-service/): one company's account of building an append-only double-entry ledger.
