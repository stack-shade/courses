---
title: "API design"
subtitle: "Lesson 5 · Foundations"
---

<!-- layout: title -->
# API design
Contracts that are easy to use, safe to retry and possible to change

???
This lesson is about the contract between your system and everyone who calls it. We will pick a request style, page through big lists, make writes safe to retry, report errors clearly, and change the API without breaking old clients.

---

<!-- layout: numbers -->
# The retry that charges twice
- **20 orders/s** at peak
- **1%** of mobile creates time out after the work is done (illustrative)
- **~17,280** duplicate orders per day if every timeout is retried

???
A phone loses its connection just as the order response comes back. The app cannot tell whether the order went through, so it retries. With the illustrative numbers here, that is about seventeen thousand duplicate orders a day. Nothing is broken in the database. The API simply gave the client no safe way to retry.

---

<!-- layout: diagram -->
# The API is the narrow waist
```mermaid
flowchart LR
  Web["Web app"] --> API["API contract"]
  Mobile["Mobile app"] --> API
  Partner["Partner"] --> API
  API --> Svc["Order service"]
  Svc --> DB[("Orders DB")]
```
Clients see the contract. Everything behind it can change.

???
Many clients sit on the left and many implementation details on the right. The contract in the middle is the only part both sides see. Keep it small, stable and explicit, and both sides can change independently.

---

<!-- layout: bullets -->
# Pick the style from the client
- **REST + JSON**: public, partner and browser APIs
- **gRPC**: typed internal calls, streaming, deadlines
- **GraphQL**: many screens needing different slices of rich data
- **SSE**: one-way server push over plain HTTP
- **WebSocket**: both sides push often
- **Webhooks**: notify another backend that something happened

???
There is no best style, only a best fit. Ask who calls the API and how data flows. Real systems mix them: REST at the edge, gRPC between services, SSE for a progress bar, webhooks for partners.

---

<!-- layout: compare -->
# Safe and idempotent, per RFC 9110
## Safe to retry
- `GET`, `HEAD`: read-only
- `PUT`: full replace at a known URL
- `DELETE`: gone is gone
## Not safe to retry
- `POST`: create or trigger an action
- `PATCH`: depends on the patch
- Needs an idempotency key

???
HTTP itself tells everyone which methods can be repeated. GET is safe, and PUT and DELETE are idempotent: sending them twice leaves the server in the same state. POST is neither, and POST is exactly what we use for creating orders and charging cards.

---

<!-- layout: section -->
# Collections
Pagination, filtering and sorting

???
Every list endpoint eventually returns a very long list. How you page through it is part of the contract, so decide on day one.

---

<!-- layout: compare -->
# Offset versus cursor
## Offset
- Skips rows: deep pages get slow
- Inserts cause repeats, deletes cause gaps
- Can jump to page N
## Cursor
- Index seek: constant cost per page
- Stable under inserts at the top
- Next page only, opaque token

???
Offset at one hundred thousand makes the database walk past one hundred thousand rows to return fifty. A cursor remembers where the last page ended and seeks straight there. Use offset only for small, stable lists where people want page numbers.

---

<!-- layout: anim -->
# Why offset pages repeat items
```anim
{
  "type": "array",
  "title": "Order IDs, newest first, page size 2",
  "frames": [
    { "values": [6, 5, 4, 3, 2, 1], "pointers": { "offset": 0 }, "highlight": [0, 1], "caption": "Page 1 returns orders 6 and 5." },
    { "values": [8, 7, 6, 5, 4, 3, 2, 1], "highlight": [0, 1], "caption": "Orders 8 and 7 arrive at the top." },
    { "values": [8, 7, 6, 5, 4, 3, 2, 1], "pointers": { "offset": 2 }, "highlight": [2, 3], "caption": "Offset 2 returns 6 and 5 again." },
    { "values": [8, 7, 6, 5, 4, 3, 2, 1], "pointers": { "after": 3 }, "done": [4, 5], "muted": [0, 1, 2, 3], "caption": "A cursor after order 5 returns 4 and 3." }
  ]
}
```
A cursor points at data, not at a row count.

???
The user reads page one and sees orders six and five. While they read, two new orders arrive at the top of the list. Page two at offset two now starts at order six again, so the user sees two duplicates. A cursor that says "older than order five" returns four and three, whatever was inserted above it.

---

<!-- layout: code -->
# A cursor is a range seek
```sql
SELECT id, status, created_at
FROM orders
WHERE customer_id = :cid
  AND (created_at, id) < (:ts, :id)
ORDER BY created_at DESC, id DESC
LIMIT 51;
```

???
The token encodes the created-at and ID of the last item on the previous page. The ID breaks ties when two orders share a timestamp. Fetching fifty-one rows for a page of fifty tells you whether another page exists.

---

<!-- layout: bullets -->
# Filters are promises
- Only offer filters and sorts **you have indexes for**
- Allow-list fields; reject unknown ones with `400`
- Bind each cursor to the query that issued it
- Enforce a **maximum page size** on the server

???
Every filter promises acceptable latency. An unindexed filter on a huge table is a denial-of-service endpoint. Rejecting unknown fields catches typos that would otherwise silently return everything.

---

<!-- layout: diagram -->
# Idempotency keys make retries safe
```mermaid
sequenceDiagram
  participant C as Client
  participant A as API
  participant K as Key store
  C->>A: POST /orders, key k1
  A->>K: claim k1, then create order
  A--xC: response lost
  C->>A: retry, key k1
  K-->>A: stored 201
  A-->>C: 201, same order
```
The retry never creates a second order.

???
The client generates a unique key and sends it with the create. The server remembers the result for that key. When the retry arrives, the server replays the stored response instead of doing the work again, so the customer is charged once.

---

<!-- layout: bullets -->
# Getting idempotency right
- **Atomic claim**: insert the key under a unique constraint
- Concurrent duplicate while running: `409` and `Retry-After`
- Same key, different body: reject, do not replay
- Store response with an **expiry**, often 24 hours
- Do not store transient `503`s

???
Two retries can land on two servers at the same moment, so check-then-insert lets both through. The atomic insert decides a single winner. A request hash catches client bugs that reuse a key for a different request.

---

<!-- layout: anim -->
# Inside the key store
```anim
{
  "type": "table",
  "title": "One key, one result",
  "columns": ["key", "hash", "state", "response"],
  "frames": [
    { "rows": [["k1", "a91f", "in progress", "-"]], "highlight": [[0, 2]], "caption": "The first POST claims k1 atomically." },
    { "rows": [["k1", "a91f", "completed", "201, ord_9001"]], "highlight": [[0, 3]], "caption": "The order is created and the response stored." },
    { "rows": [["k1", "a91f", "completed", "201, ord_9001"]], "highlightRows": [0], "caption": "A retry with k1 replays the stored 201." }
  ]
}
```
Claim first, then work, then store the result.

???
The first request inserts key k1 in the in-progress state before it does any work, so a concurrent retry cannot also start. When the order is created, the row moves to completed and stores the two hundred one response. A retry with the same key and the same request hash gets that stored response back, and no second order is created.

---

<!-- layout: numbers -->
# The key store is small
- **20 creates/s** × **86,400 s** = 1.73 million keys per day
- **~1 KB** per stored response
- **< 2 GB** to remove every duplicate order

???
People worry that idempotency is expensive. At this store's rate with a twenty-four hour expiry, it is under two gigabytes. That is a small price for never double-charging a customer.

---

<!-- layout: code -->
# Errors clients can act on
```json
{
  "type": "https://api.example.com/problems/insufficient-stock",
  "title": "Not enough stock",
  "status": 409,
  "detail": "Only 2 units of SKU 7731 are available.",
  "available": 2
}
```

???
Use the status code for the category and an RFC 9457 Problem Details body for the specifics. The type field is a stable identifier code can switch on. Extension fields like available save clients from parsing prose. For rate limits, return 429 with a Retry-After header.

---

<!-- layout: bullets -->
# Evolve by adding
- Safe: add optional fields, endpoints, response fields
- Breaking: remove, rename, change type or unit
- Clients **ignore unknown fields**
- Choose durable types: `total_cents`, UTC timestamps, string IDs

???
Most change can be backwards compatible if the server only adds and clients tolerate what they do not recognise. The breaking changes are removing, renaming, or changing what a field means. Pick types on day one that you will not need to change.

---

<!-- layout: diagram -->
# Retiring a version
```mermaid
stateDiagram-v2
  [*] --> Active
  Active --> Deprecated: v2 ships
  Deprecated --> Sunset: Sunset date reached
  Sunset --> Removed: 410 Gone
```
`Deprecation` (RFC 9745) and `Sunset` (RFC 8594) headers announce each step.

???
When you must break, ship a new version alongside the old one. Mark the old one deprecated, publish a sunset date, and watch its traffic. Only remove it when usage is near zero or the published date has passed.

---

<!-- layout: quiz -->
# A mobile client times out on POST /orders. What should it do?
- Give up and show an error
- Retry with a new idempotency key
- Retry with the same idempotency key (correct)
- Switch to GET to check, then POST again

???
Retrying with the same key is the only safe option. The server either finishes the original or replays the stored result. A new key would look like a brand new order, and check-then-post races with the original request.

---

<!-- layout: recap -->
# Recap
- An API is a contract; change it slowly and on purpose
- Pick the style from the client and data flow
- Cursor pagination for large or changing lists
- Idempotency keys: atomic claim, hash, stored response, expiry
- Status codes plus Problem Details; 429 with `Retry-After`
- Add, deprecate, then sunset

???
Those are the clauses of a good contract. Next comes case study one, a URL shortener, where you will apply exactly these steps to a new domain.
