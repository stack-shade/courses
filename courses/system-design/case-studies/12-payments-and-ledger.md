---
title: "Payments and Ledger"
slug: 12-payments-and-ledger
order: 12
summary: "Design a payments platform that charges customers through external processors, records every money movement in a double-entry ledger, survives retries with idempotency keys, and proves correctness through daily reconciliation."
level: advanced
estimatedMinutes: 80
status: draft
prerequisites: [05-api-design, 06-data-models-and-transactions, 14-security-fundamentals, 15-partial-failure-timeouts-and-retries, 16-consistency-models]
tags: [payments, ledger, double-entry, idempotency, reconciliation, pci]
lastReviewed: 2026-11-29
---

## Problem

A marketplace collects money from buyers, keeps a platform fee, and pays sellers a few days later. Cards and other methods are processed by external payment service providers (PSPs). The platform must know, at every moment and for every cent, where money is: authorized but not captured, captured but not yet settled by the PSP, owed to a seller, paid out, refunded or disputed.

Most of the system is ordinary request handling. What makes payments a distinctive design problem is that **mistakes are money**: a duplicate charge, a lost refund or a balance that drifts by one paisa per thousand transactions becomes a customer complaint, a regulatory finding or a real loss. The three tools that keep the system honest are a **double-entry ledger**, **idempotency keys** on every mutating call, and **reconciliation** against external records.

## Requirements

### Functional

1. Create a payment for an order: authorize, then capture (immediately or later), with partial capture allowed.
2. Refund fully or partially; handle chargebacks (disputes) initiated by card networks.
3. Maintain balances for buyer, seller, platform-fee and PSP-clearing accounts in multiple currencies.
4. Pay out seller balances on a schedule (daily, T+2) to bank accounts.
5. Receive asynchronous PSP notifications (webhooks) and settlement reports.
6. Provide an auditable history: every balance is explainable by the entries that produced it.

### Non-functional

1. Correctness over availability: never double-charge, never lose a recorded movement, ledger always balances.
2. Payment create p99 under 2 s end to end (dominated by PSP latency); internal ledger write p99 under 50 ms.
3. Availability 99.99% for payment creation; a PSP outage should fail over to another PSP where possible.
4. Durability: zero acknowledged ledger writes lost (synchronous replication).
5. Records retained 7 years; append-only, with corrections made by new entries, never edits.
6. Compliance: PCI DSS scope minimized; card numbers never stored outside a tokenization vault.

## Assumptions and estimates

1. 10 million payments per day.
2. Peak rate during a sale event is 10x the daily average.
3. Each payment produces on average 5 ledger postings over its life (capture, fee split, settlement, payout share; refunds add more).
4. Each payment also involves about 3 other mutating API calls (capture, refund, metadata update), each needing an idempotency record.
5. A payment row with attempts is about 1 KB; a posting row with index overhead is about 200 bytes; an idempotency record (key, fingerprint, stored response) is about 500 bytes.
6. Idempotency records are kept for 7 days.
7. 3 PSPs integrated; 60% of volume on the primary.
8. Replication factor 3, synchronous to at least one replica in another zone.

**Throughput**

- Payments average = `10,000,000 ÷ 86,400 ≈ 116/s`; peak = `1,157/s`.
- Postings per day = `10,000,000 × 5 = 50,000,000`; average ≈ `579/s`; peak ≈ `5,787/s`.
- Mutating calls per day = `10,000,000 × (1 + 3) = 40,000,000`; average ≈ `463/s`.

**Storage over 7 years**

- Payments: `10,000,000 × 1 KB = 10 GB/day`; `10 GB × 365 × 7 = 25,550 GB ≈ 25.6 TB`; with replication `76.7 TB`.
- Postings: `50,000,000 × 200 B = 10 GB/day`; same `25.6 TB`, replicated `76.7 TB`.
- Idempotency: `40,000,000 × 500 B = 20 GB/day`; 7-day window `140 GB`, replicated `420 GB`.
- Total about **154 TB** replicated over 7 years. Old partitions (older than 13 months) move to cheaper storage but stay queryable for audits.

**Bandwidth** is negligible: `1,157 req/s × 2 KB ≈ 2.3 MB/s` at peak. Payments are a correctness problem, not a throughput problem, until you reach the hot-account limits discussed below.

## API

Every mutating endpoint requires an `Idempotency-Key` header (see [API design](../lessons/05-api-design.md)). Amounts are integers in minor units with an explicit currency.

```http
POST /v1/payments
Idempotency-Key: 9b1d2f6a-7c3e-4b8d-9e1f-0a2b3c4d5e6f
Authorization: Bearer <service token>
{"orderId": "or_5521", "amount": 85900, "currency": "INR",
 "paymentMethod": "pmtok_4f1a", "captureMethod": "manual",
 "sellerId": "sl_812", "platformFee": 12885}

201 Created
{"paymentId": "pay_7Q2", "state": "authorized", "amount": 85900, "currency": "INR",
 "psp": "psp_a", "pspReference": "ch_3Nx91", "createdAt": "2026-11-29T14:02:11Z"}
```

Replaying the same request with the same key returns the same `201` body with header `Idempotent-Replayed: true`. Reusing the key with a different body returns `422 Unprocessable Content` (`idempotency_key_reused`). A replay while the first request is still running returns `409 Conflict` with `Retry-After: 1`.

```http
POST /v1/payments/pay_7Q2/capture
Idempotency-Key: 2a7e...
{"amount": 82900}
200 OK {"paymentId": "pay_7Q2", "state": "captured", "capturedAmount": 82900}

POST /v1/refunds
Idempotency-Key: 5c11...
{"paymentId": "pay_7Q2", "amount": 30000, "reason": "missing_item"}
201 Created {"refundId": "rf_19", "state": "pending"}
```

```http
GET /v1/accounts/acct_seller_sl_812/balance?currency=INR
200 OK
{"accountId": "acct_seller_sl_812", "currency": "INR",
 "posted": 1240050, "pending": 82900, "asOfEntryId": 991827364}
```

PSP webhooks arrive at a separate endpoint, are verified by signature, stored raw, and processed asynchronously:

```http
POST /v1/psp/psp_a/webhooks
Signature: t=1764424931,v1=5f2b...
{"id": "evt_88", "type": "charge.captured", "data": {"reference": "ch_3Nx91", "amount": 82900}}
200 OK
```

## Data model

All amounts are `BIGINT` minor units; currency is `CHAR(3)` ISO 4217. Never use floating point for money.

| Table | Schema | Access pattern |
|---|---|---|
| `payments` | `payment_id PK, order_id, buyer_id, seller_id, amount, currency, state, captured_amount, refunded_amount, psp, psp_reference UNIQUE, version INT, created_at, updated_at` | Point read/update by id; lookup by `psp_reference` from webhooks |
| `payment_attempts` | `attempt_id PK, payment_id, psp, request_id, outcome ENUM(success, declined, error, unknown), raw_response_ref, ts` | Append; one row per PSP call |
| `idempotency_keys` | `(client_id, key) PK, request_hash BYTEA, state ENUM(in_progress, completed), response_code INT, response_body BYTEA, resource_id, locked_until, created_at` | Insert-or-get at request start; update at end; TTL 7 days |
| `ledger_accounts` | `account_id PK, type ENUM(asset, liability, revenue, expense), owner_ref, currency, normal_balance ENUM(debit, credit)` | Rarely written |
| `journal_entries` | `entry_id BIGINT PK (monotonic), event_type, source_ref (payment/refund id), effective_at, created_at` UNIQUE `(event_type, source_ref)` | Append-only |
| `postings` | `entry_id, line_no, account_id, direction ENUM(debit, credit), amount BIGINT > 0, currency` PK `(entry_id, line_no)`; index `(account_id, entry_id)` | Append-only; scan by account for statements |
| `account_balances` | `account_id, currency, posted BIGINT, pending BIGINT, last_entry_id, version` | Updated in the same transaction as postings (or asynchronously for hot accounts) |
| `psp_events` | `psp, event_id PK, payload JSONB, received_at, processed_at` | Dedupe webhooks by `event_id` |
| `settlement_lines` | `psp, report_date, psp_reference, gross, fee, net, currency` | Loaded daily from PSP reports |
| `recon_breaks` | `break_id, type, refs, amount_diff, status, owner, opened_at` | Created by reconciliation; worked by finance ops |

The `UNIQUE (event_type, source_ref)` constraint on `journal_entries` is a second idempotency layer: even if business logic runs twice, the ledger refuses to record "capture of pay_7Q2" twice.

## High-level design

```mermaid
flowchart LR
  ORD[Order service] -->|POST /v1/payments| API[Payments API]
  API --> IDEM[(Idempotency store)]
  API --> PS[Payment orchestrator]
  PS --> VAULT[Token vault - PCI zone]
  PS --> ROUTER[PSP router]
  ROUTER --> PA[PSP A]
  ROUTER --> PB[PSP B]
  PS --> PDB[(Payments DB)]
  PS -->|post entry| LED[Ledger service]
  LED --> LDB[(Ledger DB: journal, postings, balances)]
  PA & PB -->|webhooks| WH[Webhook receiver] --> PS
  PA & PB -->|daily settlement files| REC[Reconciliation jobs]
  BANK[Bank statements] --> REC
  LDB --> REC
  REC --> BRK[(Recon breaks)]
  LED --> PAYOUT[Payout scheduler] --> BANK
```

Notice that the ledger is a separate service with its own database that only accepts balanced journal entries; payment logic can change without being able to corrupt balances.

The payment orchestrator owns the payment state machine (`created -> authorized -> captured -> partially_refunded/refunded`, with `failed` and `unknown` branches). It talks to PSPs through a router that picks a PSP by method, currency, cost and health. Card details live only in a token vault inside a small PCI-scoped zone; the rest of the platform handles opaque tokens.

The critical path is create-and-authorize with an idempotency key:

```mermaid
sequenceDiagram
  participant C as Caller
  participant A as Payments API
  participant I as Idempotency store
  participant O as Orchestrator
  participant P as PSP
  participant L as Ledger
  C->>A: POST /v1/payments (key K, body B)
  A->>I: INSERT (client, K, hash(B), in_progress) ON CONFLICT DO NOTHING
  alt key already completed with same hash
    I-->>A: stored response
    A-->>C: 201 (replayed)
  else new key
    A->>O: create payment pay_7Q2 state=created
    O->>P: authorize(amount, token, psp idempotency = pay_7Q2)
    alt PSP responds
      P-->>O: approved ch_3Nx91
      O->>O: state=authorized (CAS on version)
    else timeout
      O->>O: state=unknown, schedule status check
    end
    O->>L: (on capture later) entry: capture pay_7Q2
    A->>I: UPDATE K state=completed, response
    A-->>C: 201 authorized (or 202 pending if unknown)
  end
```

Notice that the PSP call itself carries an idempotency reference derived from the payment id, so even our own retries after a timeout cannot create a second charge at the provider.

## Deep dives

### 1. The double-entry ledger

In double-entry bookkeeping, every movement is a **journal entry** made of two or more **postings**, and for each currency the sum of debits equals the sum of credits. Money is never created or destroyed inside the ledger; it only moves between accounts. This gives a built-in checksum: if the ledger does not balance, there is a bug.

Account types follow accounting convention. From the platform's point of view:

- `psp_clearing_psp_a` (asset): money the PSP owes us after capture, before settlement.
- `bank_operating` (asset): cash in our bank account.
- `seller_payable_sl_812` (liability): money we owe the seller.
- `platform_fee_revenue` (revenue).
- `psp_fees_expense` (expense).

A capture of 829.00 INR with a 15% platform fee (124.35 INR) becomes one entry:

| Account | Debit | Credit |
|---|---|---|
| `psp_clearing_psp_a` | 82,900 | |
| `seller_payable_sl_812` | | 70,465 |
| `platform_fee_revenue` | | 12,435 |
| **Total** | **82,900** | **82,900** |

When the PSP settles two days later, net of its 2% fee (1,658):

| Account | Debit | Credit |
|---|---|---|
| `bank_operating` | 81,242 | |
| `psp_fees_expense` | 1,658 | |
| `psp_clearing_psp_a` | | 82,900 |

A refund of 300.00 INR reverses proportionally with a new entry; it never edits the capture entry. **Corrections are always new entries**, which is what makes the ledger an audit trail. The clearing account should return to zero for every payment once settled; a non-zero residual on a settled payment is exactly what reconciliation looks for.

**Write path.** The ledger service accepts `PostEntry(event_type, source_ref, postings[])`, validates that postings balance per currency and that every amount is positive, then in one database transaction inserts the entry and postings and updates `account_balances` for each account with a conditional update on version. Rounding is explicit: when splitting amounts, compute all shares but one with integer arithmetic and assign the remainder to a designated account so the entry still balances to the paisa.

**Hot accounts.** `platform_fee_revenue` is touched by every payment. At 5,787 postings/s peak, row-level locking on its balance serializes all payments. Options:

1. **Sub-account sharding**: split it into 64 sub-accounts (`platform_fee_revenue#17`) chosen by hash of payment id; report the sum. Contention drops 64x.
2. **Asynchronous balance**: for accounts that do not need a real-time balance check (revenue, expense), insert postings only and compute balances by a stream aggregator. Seller payables and buyer wallets, which gate payouts or spending, keep synchronous balances.
3. **Batching**: accumulate fee postings for 1 second and write one aggregated entry per batch. This loses per-payment granularity on that account, so it is usually combined with detailed sub-ledgers.

Purpose-built ledger databases make different trade-offs (for example, fixed-size transfer records processed in large batches for very high throughput), but the invariants are the same.

### 2. Idempotency keys and unknown outcomes

Networks fail in the worst place: after the server did the work and before the client got the answer. The client cannot tell "not done" from "done but reply lost", so it must be able to retry safely. The rules:

1. **The client generates the key** (a UUID v4) per logical operation and reuses it on every retry of that operation. A new operation gets a new key.
2. **First write wins**: the server inserts `(client_id, key, request_hash, in_progress)` with a unique constraint at the very start. If the insert conflicts, the server reads the existing row:
   - same hash and `completed`: return the stored response (replay);
   - same hash and `in_progress`: return `409` and let the client retry later (or wait briefly);
   - different hash: return `422`, because the client reused a key for a different request, a client bug.
3. **Record the response** atomically with the business effect where possible (same database transaction), so that "done but key not marked" cannot happen. When the effect is an external call (the PSP), you cannot share a transaction, which leads to rule 4.
4. **Propagate idempotency downstream**: pass a deterministic reference (the payment id or attempt id) to the PSP as its idempotency key. A retried authorize then returns the original result from the PSP instead of a second charge.
5. **Recover stuck keys**: an `in_progress` row older than its `locked_until` (for example 60 s) means the worker died. A recovery process looks up the payment's real status with the PSP and completes or fails it, then finalizes the key.

**Unknown outcomes.** When the PSP times out, the payment moves to `unknown`, not `failed`. Marking it failed and letting the buyer retry with a new payment could charge them twice if the first one actually succeeded. A status-check job queries the PSP by our reference with backoff (1 s, 5 s, 30 s, 2 min), and the webhook may also resolve it. The caller receives `202 Accepted` with state `pending` and is notified when the state becomes final. See [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).

**Webhooks are also at-least-once.** PSPs resend notifications until they get `2xx`, sometimes out of order. Store the raw event keyed by PSP event id (dedupe), acknowledge quickly, and process by applying state transitions that are valid only from the current state (a `charge.captured` for a payment already `refunded` is recorded but does not move it backwards).

### 3. Reconciliation

Internal correctness checks are necessary but not sufficient: our ledger can be internally balanced and still disagree with reality. Reconciliation compares independent records of the same money.

**Three-way reconciliation, daily:**

1. **Ledger vs PSP transaction report**: every capture, refund and chargeback in the PSP's daily report must match one ledger entry by `psp_reference`, amount and currency, and vice versa.
2. **PSP settlement vs bank statement**: the net amount the PSP says it paid out on a date must match a deposit line in our bank statement.
3. **Clearing account residuals**: for every payment the PSP has settled, its contribution to `psp_clearing_*` must net to zero.

The matching job loads both sides into a staging table keyed by reference, performs a full outer join, and classifies each row:

| Category | Meaning | Typical cause | Action |
|---|---|---|---|
| Matched | Same reference, amount, currency | Normal | None |
| Missing internally | PSP has it, ledger does not | Lost webhook, crash before posting | Fetch status, post entry, investigate root cause |
| Missing at PSP | Ledger has it, PSP does not | Timing (posted near midnight), or a phantom capture | Re-check next day; escalate if persists 2 days |
| Amount mismatch | Both exist, amounts differ | Currency conversion, partial capture bug | Finance review, correcting entry |
| Duplicate | One side has two | Retry bug | Refund or correcting entry, incident |

Timing differences are the most common category, so matching uses a tolerance window (a transaction can land in the next day's report). Breaks become tickets in `recon_breaks` with owners and ageing; the key operational metric is the number and value of breaks older than 3 days. Payouts to sellers are gated: a seller with unresolved breaks above a threshold is held for review.

Reconciliation also runs **internally**, continuously: the sum of all postings per currency must be zero; `account_balances` must equal the sum of that account's postings (checked by a nightly job per account, and spot-checked hourly). Any failure pages immediately because it means the ledger write path has a bug.

## Alternatives considered

| Decision | Chosen | Alternative | Trade-off |
|---|---|---|---|
| Balance storage | Append-only postings + materialized balances | Single mutable balance column per account | Mutable balances are fast but cannot explain themselves; audits require full history |
| Ledger store | Relational database with serializable transactions per entry | Purpose-built ledger DB / event-sourced log | A relational DB is well understood and enough at 6k postings/s; specialized engines win at 100k+/s |
| Duplicate protection | Idempotency keys + unique constraints + PSP idempotency | Client-side "disable the button" only | UI protection does not cover network retries or service-to-service calls |
| Coordination with PSP | Orchestrator with state machine and status checks | Distributed transaction with PSP | PSPs do not participate in 2PC; asynchronous resolution is the only option |
| PSP strategy | Multiple PSPs behind a router | Single PSP | Multi-PSP adds reconciliation complexity but removes a single point of failure and lowers fees |
| Consistency | Strong (synchronous replication) | Eventual with conflict resolution | Money movements cannot be merged after the fact the way likes or carts can |

## Bottlenecks and failure modes

- **PSP outage or latency spike**: circuit breaker per PSP; route new payments to a secondary when the error rate exceeds 5% for 1 minute. Payments already in flight with the failed PSP stay `unknown` until resolved there; never re-send them to a different PSP.
- **Hot accounts**: described above; watch lock wait time on balance rows.
- **Database primary failover**: synchronous replication means no acknowledged entry is lost; in-flight transactions abort and callers retry with the same idempotency keys. See [Consistency models](../lessons/16-consistency-models.md).
- **Clock and day boundaries**: settlement dates are in the PSP's timezone; store `effective_at` explicitly, never infer the accounting day from server time.
- **Currency conversion**: FX rates are captured at the time of the movement and stored on the entry; never recompute historical amounts with today's rate.
- **Backfills and corrections**: run through the same `PostEntry` API with special event types, never by direct SQL updates.

## Security and abuse

- **PCI DSS scope**: raw card numbers go from the client directly to the vault or PSP (hosted fields, client-side tokenization). The vault is isolated in its own network segment, with tightly controlled access; everything else sees tokens. This shrinks the audited scope from the whole platform to one small service.
- **Fraud**: risk scoring before authorization (velocity per card, device, IP, mismatched billing country), 3-D Secure step-up for risky payments, and chargeback monitoring per seller. Card testing attacks (many small authorizations with stolen numbers) are detected by velocity limits and blocked at the gateway.
- **Insider risk**: ledger entries are append-only; manual adjustments need two-person approval and are logged; database users for the ledger cannot `UPDATE` or `DELETE` postings.
- **Webhook spoofing**: verify signatures and timestamps (reject events older than 5 minutes) and fetch authoritative status from the PSP API for state-changing events.
- **Payout fraud**: changing a seller's bank account triggers a cooling-off period and re-verification before the next payout. See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs**:

- 99.99% of payment creations return a definitive or pending response (non-5xx) within 5 s.
- 99.9% of `unknown` payments resolved within 15 minutes.
- 100% of PSP transactions matched or ticketed within 24 hours of report arrival.
- Ledger invariant checks: zero failures (any failure pages).

**Key metrics**: authorization approval rate by PSP, method and country (a drop often means a PSP or issuer problem, not ours); PSP latency p50/p99; payments in `unknown` state and their age; idempotency replay rate and `422` rate (client bugs); ledger write latency and balance lock waits; reconciliation break count and value by age; payout success rate. See [Observability](../lessons/20-observability.md).

**Alerts**: approval rate drops more than 3 percentage points versus the same hour last week; `unknown` count above 100 or any older than 1 hour; ledger imbalance detected; reconciliation report missing by its expected time; breaks older than 3 days exceed a value threshold.

**Cost drivers**: PSP fees (1.5-3% of volume) dwarf infrastructure cost, so smart routing to cheaper PSPs and higher approval rates are the main financial levers. Infrastructure costs are dominated by the strongly consistent, synchronously replicated databases and 7-year retention (about 154 TB). Finance operations staff time spent on breaks is a real cost, so reducing break rate pays back quickly.

## Evolution

**At 10x (100 million payments per day, about 58k postings/s at peak):** shard the ledger by account group (sellers by hash, platform accounts by sub-account) while keeping each journal entry within one shard where possible; entries that span shards (seller payable on shard 3 and fee revenue on shard 0) use a two-step pattern with a per-shard suspense account, keeping each shard balanced. Move to a specialized ledger engine or batch-oriented posting. Add regional deployments for data residency.

**At 100x:** the platform becomes a payments provider itself, with direct card network connections, issuing, and real-time payment rails. The ledger becomes core infrastructure used by many products, with strict API contracts, per-product sub-ledgers and real-time reconciliation streams instead of daily files. The principles do not change: balanced entries, append-only history, idempotent operations and independent verification.

## Interview-style questions

1. Why must every journal entry balance, and what does it buy you operationally?

<details><summary>Answer</summary>

Balancing means debits equal credits per currency for every entry, so money only moves between accounts and is never created or destroyed by a bug. Operationally it gives a cheap, global invariant: the sum of all postings per currency must be zero. A non-zero sum immediately signals a defect in the write path, long before a customer notices, and every balance remains explainable by its entries.
</details>

2. A client sends `POST /v1/payments`, times out, and retries with a new idempotency key. What can go wrong and how do you defend?

<details><summary>Answer</summary>

The server treats the retry as a new payment, so the buyer can be charged twice. Defenses: SDKs generate the key once per logical operation and reuse it on retries; the server enforces a business-level uniqueness check (one active payment per `order_id` unless explicitly allowed); and the PSP call uses a deterministic idempotency reference. Reconciliation and duplicate detection catch whatever slips through, followed by an automatic refund.
</details>

3. The PSP times out on authorization. Should you mark the payment failed?

<details><summary>Answer</summary>

No. The authorization may have succeeded. Mark it `unknown`, return a pending response, and resolve by querying the PSP by your reference and by processing webhooks. Marking it failed invites a retry that may produce a second charge. Only mark it failed when the PSP definitively reports failure or reports no record after a safe window.
</details>

4. How do you handle a single account that every transaction touches?

<details><summary>Answer</summary>

Split it into N sub-accounts chosen by hash and sum them for reporting; or stop maintaining its balance synchronously and aggregate postings asynchronously, since nothing gates on that balance in real time; or batch postings into periodic aggregate entries. Keep synchronous balances only where a balance check gates an action, such as payouts or wallet spending.
</details>

5. Reconciliation shows a PSP capture that the ledger does not have. Walk through the response.

<details><summary>Answer</summary>

Look up the payment by PSP reference. If our payment is `unknown` or `authorized`, a webhook or status update was lost; fetch the authoritative status from the PSP, apply the transition and post the entry through the normal API. If no payment exists, it may be a capture made outside our system (a manual capture in the PSP dashboard) or a bug; open an incident, post a correcting entry to a suspense account and investigate. Either way, fix the root cause so the break category shrinks.
</details>

## Further reading

- [Stripe API: Idempotent requests](https://docs.stripe.com/api/idempotent_requests) - official semantics for keys, replay and parameter mismatch.
- [Designing robust and predictable APIs with idempotency (Stripe engineering blog)](https://stripe.com/blog/idempotency) - first-party explanation of retries, keys and exponential backoff.
- [The Idempotency-Key HTTP Header Field (IETF draft)](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/) - the standards-track specification of the header.
- [PCI Security Standards Council: PCI DSS](https://www.pcisecuritystandards.org/standards/pci-dss/) - the primary source for card data security requirements and scoping.
- [TigerBeetle documentation](https://docs.tigerbeetle.com/) - first-party docs of a purpose-built double-entry ledger database, useful for contrasting design choices.
- [Accounting for developers (Modern Treasury)](https://www.moderntreasury.com/journal/accounting-for-developers-part-i) - a first-party introduction to debits, credits and account types for engineers.
- Course lessons: [Data models and transactions](../lessons/06-data-models-and-transactions.md), [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md), [Security fundamentals](../lessons/14-security-fundamentals.md).
