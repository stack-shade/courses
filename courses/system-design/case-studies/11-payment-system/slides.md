---
title: "Design a payment system"
subtitle: "Idempotency, ledgers, webhooks and reconciliation"
---

<!-- layout: title -->
# Design a payment system
Charge buyers once, record every cent, prove it every day

???
This case study designs the payment platform inside a marketplace. Throughput is modest, but the cost of being wrong is high. We follow the 45-minute review method and spend most of our time on correctness.

---

<!-- layout: statement -->
# A timeout is not a failure; it is an unknown
The whole design exists to turn unknowns into certainty safely.

???
Start with the core problem. Our call to the provider times out, and we do not know whether the card was charged. Retrying blindly can double charge, and giving up can lose money. Every mechanism in this design answers that uncertainty.

---

<!-- layout: bullets -->
# Scope and requirements
- Authorise, capture, void, refund; seller payouts
- External providers; card data stays tokenised
- **Zero** double charges; every cent in the ledger
- Ledger always balances; history is append-only
- Out of scope: fraud scoring, FX, tax, disputes

???
We build on top of payment providers, not card networks. Card numbers never touch our servers, which keeps compliance scope small. The non-functional requirements are about correctness and auditability more than speed.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **116/s** average payments, **1,200/s** at flash-sale peak
- **9,000** ledger lines/s at peak
- **41 TB** of ledger lines over 7 years
- **$40,000/day** at stake for a 0.01% error rate

???
Ten million payments a day is about a hundred per second, with ten times that at peak. That fits a well-run relational cluster. The last number is the real driver: small error rates on 400 million dollars a day are expensive.

---

<!-- layout: diagram -->
# Payment state machine
```mermaid
stateDiagram-v2
    [*] --> Authorizing
    Authorizing --> Authorized: approved
    Authorizing --> Declined: declined
    Authorizing --> Unknown: timeout
    Unknown --> Authorized: query or webhook
    Unknown --> Declined: query or webhook
    Authorized --> Captured: capture
    Captured --> Refunded: full refund
```
Every transition is a compare-and-set on state and version.

???
Unknown is a real state, not an error. A resolver sweeps unknown payments and asks the provider for the truth. Each transition only succeeds from the expected previous state, so a webhook and a retry cannot fight each other.

---

<!-- layout: code -->
# Claiming an idempotency key
```sql
INSERT INTO idempotency_keys
  (merchant_id, key, request_hash, status, locked_until)
VALUES ($1, $2, $3, 'in_progress', now() + interval '30 seconds')
ON CONFLICT (merchant_id, key) DO NOTHING
RETURNING key;
-- row returned: we own the key, run the request
-- no row: compare hash, replay result, 409, or take over expired lock
```

???
The client sends the same key on every retry of one operation. One atomic insert decides who owns it. A completed key replays its stored response, a different request body gets a 422, and an expired lock is taken over and resumed from its recovery point.

---

<!-- layout: diagram -->
# Two keys stop a double charge
```mermaid
sequenceDiagram
    participant C as Client
    participant P as Payment service
    participant PR as Provider
    C->>P: POST /payments, key K
    P->>PR: authorize, key pay_5512-auth-1
    PR--xP: timeout
    C->>P: retry, key K
    P->>PR: authorize, same provider key
    PR-->>P: original result replayed
```
Client key protects our API; provider key protects the charge.

???
The client retries with its key, and we resume the same request. We call the provider again with the same deterministic provider key, stored before the first call. The provider replays its original answer instead of charging twice.

---

<!-- layout: numbers -->
# Double-entry: a $100 sale
- **+10,000** provider receivable, debit
- **−9,000** seller payable, credit
- **−1,000** platform revenue, credit
- **0** sum of every journal entry, enforced at commit

???
Every movement of money is an entry whose lines sum to zero. Here the provider owes us one hundred dollars, we owe the seller ninety, and we earned ten. A deferred constraint trigger rejects any entry that does not balance.

---

<!-- layout: anim -->
# The $100 sale, entry by entry
```anim
{
  "type": "table",
  "title": "Posting a $100 sale to the ledger",
  "columns": [
    "entry",
    "account",
    "cents"
  ],
  "frames": [
    {
      "rows": [
        [
          "1 capture",
          "provider_receivable",
          "+10000"
        ],
        [
          "1 capture",
          "seller_payable",
          "-9000"
        ],
        [
          "1 capture",
          "platform_revenue",
          "-1000"
        ]
      ],
      "caption": "Capture: the provider owes 10,000 cents; the seller and platform are credited. Sum is zero."
    },
    {
      "rows": [
        [
          "1 capture",
          "provider_receivable",
          "+10000"
        ],
        [
          "1 capture",
          "seller_payable",
          "-9000"
        ],
        [
          "1 capture",
          "platform_revenue",
          "-1000"
        ],
        [
          "2 settle",
          "bank_cash",
          "+9680"
        ],
        [
          "2 settle",
          "provider_fee_expense",
          "+320"
        ],
        [
          "2 settle",
          "provider_receivable",
          "-10000"
        ]
      ],
      "highlight": [
        [
          5,
          2
        ]
      ],
      "caption": "Settlement: cash arrives net of a 320 cent fee. The receivable returns to zero."
    },
    {
      "rows": [
        [
          "1 capture",
          "provider_receivable",
          "+10000"
        ],
        [
          "1 capture",
          "seller_payable",
          "-9000"
        ],
        [
          "1 capture",
          "platform_revenue",
          "-1000"
        ],
        [
          "2 settle",
          "bank_cash",
          "+9680"
        ],
        [
          "2 settle",
          "provider_fee_expense",
          "+320"
        ],
        [
          "2 settle",
          "provider_receivable",
          "-10000"
        ],
        [
          "3 payout",
          "seller_payable",
          "+9000"
        ],
        [
          "3 payout",
          "bank_cash",
          "-9000"
        ]
      ],
      "highlightRows": [
        6,
        7
      ],
      "caption": "Payout: the seller is paid 9,000 cents. Every entry sums to zero."
    }
  ]
}
```
Three entries, eight lines, each entry sums to zero.

???
Watch the ledger fill in for one sale. Capture records what the provider owes us and what we owe the seller. Settlement turns the receivable into cash minus the provider fee, so the receivable goes back to zero. Payout clears what we owe the seller.

---

<!-- layout: bullets -->
# Ledger rules
- Append-only: fix mistakes with reversing entries
- Unique source event ID makes posting idempotent
- Balances are sums of lines, verified periodically
- Hot accounts: split into sub-accounts or skip live balance
- Integer minor units plus currency, never floats

???
A ledger is trustworthy because history never changes. Posting is idempotent through a unique source event ID. Accounts like platform revenue are touched by every payment, so we split them to avoid one hot row.

---

<!-- layout: bullets -->
# Webhooks, safely
- Verify HMAC signature and timestamp tolerance
- Insert raw event; unique `(provider, event_id)` drops duplicates
- Return 2xx fast, process asynchronously
- Out of order: fetch current object from provider API
- Never rely on webhooks alone; poll stuck payments

???
Webhooks arrive at least once, sometimes out of order, sometimes never, and can be forged. So we verify, store, acknowledge quickly and process later. When an event looks ahead of our state, we treat it as a hint and ask the provider's API.

---

<!-- layout: statement -->
# Exactly-once effect = at-least-once delivery + idempotent receivers
Apply it at every hop, not just one.

???
Exactly-once delivery is not achievable in general, because a lost message and a lost acknowledgement look the same. What we build is an exactly-once effect. The transactional outbox, unique event IDs and idempotency keys give us that at each boundary.

---

<!-- layout: diagram -->
# Three-way reconciliation
```mermaid
flowchart LR
    PAY["Our payments"] --> M1["Match transactions"]
    SR["Settlement report"] --> M1
    M1 --> M2["Match batch to ledger"]
    M2 --> M3["Match batch to bank deposit"]
    BANK["Bank statement"] --> M3
    M1 --> BR["Breaks queue"]
    M3 --> BR
```
Corrections are new ledger entries, never edits.

???
Every day we match our payments to the provider's settlement report, batches to ledger receivables, and batches to bank deposits. Most breaks are timing cut-offs that clear tomorrow. The dangerous kind is money the provider moved that we never recorded.

---

<!-- layout: bullets -->
# Failure modes to name
- Provider timeout: `Unknown`, same key, resolver
- Crash mid-request: atomic phases and recovery points
- Forged webhook: verify, then fetch from provider
- Provider outage: route **new** payments elsewhere only
- Auth expiry before capture: track and alert

???
The provider outage row has a trap. Moving new payments to a second provider is fine. Moving a payment whose outcome is unknown can charge the buyer at both providers, so we resolve first.

---

<!-- layout: quiz -->
# The provider call timed out. What should the API tell the client?
- Failed, so the client can retry with a new order
- Processing, and resolve the unknown outcome (correct)
- Succeeded, since most calls succeed
- Nothing until the provider answers, however long

???
Reporting failure invites a new order and a possible double charge. Reporting success may ship goods that were never paid for. The honest answer is processing, while the resolver and webhooks settle the true state.

---

<!-- layout: recap -->
# Recap
- Treat timeouts as `Unknown` and resolve them
- Idempotency keys at the API and at the provider
- Balanced, append-only double-entry ledger
- Verified, deduplicated, asynchronous webhooks
- Outbox plus idempotent consumers for exactly-once effects
- Daily three-way reconciliation as the safety net

???
To recap: a payment system is a machine for turning uncertainty into certainty. Idempotency, state machines and the outbox prevent double effects. The ledger and reconciliation prove, every day, that no money was created or lost.
