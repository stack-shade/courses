---
title: "API design"
slug: "05-api-design"
number: 5
module: "foundations"
summary: "Design clean, evolvable APIs: REST, gRPC, GraphQL and real-time; pagination, idempotency, versioning and errors."
objectives:
  - "Pick a request style that fits the client and the data"
  - "Design pagination, filtering and idempotent writes"
  - "Version and evolve an API without breaking clients"
prerequisites: ["04-how-a-request-travels"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "RFC 9110: HTTP Semantics"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "RFC 9457: Problem Details for HTTP APIs"
    url: "https://www.rfc-editor.org/rfc/rfc9457"
  - title: "RFC 8594: The Sunset HTTP Header Field"
    url: "https://www.rfc-editor.org/rfc/rfc8594"
  - title: "gRPC: Core concepts, architecture and lifecycle"
    url: "https://grpc.io/docs/what-is-grpc/core-concepts/"
  - title: "GraphQL specification"
    url: "https://spec.graphql.org/"
  - title: "Google AIP-158: Pagination"
    url: "https://google.aip.dev/158"
  - title: "Stripe API reference: Idempotent requests"
    url: "https://docs.stripe.com/api/idempotent_requests"
---

## Why this matters

A mobile app sends `POST /orders` to buy a pair of shoes. The server writes the order and charges the card. The response is on its way back when the phone switches from Wi-Fi to cellular, and the connection drops. The app never sees a reply. Did the order go through? The app cannot tell, so it does the obvious thing and retries.

Put numbers on it. Say the store takes 20 orders per second, and 1% of mobile requests time out after the server already did the work (illustrative; measure your own). Each retry creates a second order: 0.2 duplicates per second, or about 17,280 per day at that rate. Each is a double charge, a support ticket and a refund.

This is not a database or network bug. It is an API design problem: the API gave the client no safe way to say "do this once, even if I ask twice".

An API is the contract between your system and everyone who calls it. Contracts outlive the code behind them. You can rewrite a service in a weekend, but a field that installed apps depend on stays for years. This lesson is about contracts that are easy to use correctly, safe under retries, and possible to change without breaking anyone.

## Mental model

Think of an API as a **shop counter with a printed menu**. Clients see only the counter and the menu. The kitchen (services, databases, queues) is hidden and can change freely. The menu is a promise: remove a dish or change what "medium" means, and regulars get the wrong meal.

```mermaid
flowchart LR
  Web["Web app"] --> Contract
  Mobile["Mobile app"] --> Contract
  Partner["Partner system"] --> Contract
  Contract["API contract: resources, methods, errors"] --> Svc["Order service"]
  Svc --> DB[("Orders DB")]
  Svc --> Q["Event queue"]
```

Notice that the contract is the narrow waist between many clients and many implementation details. Keep it small, stable and explicit, and both sides can change independently. Every decision in this lesson is a clause in that contract.

Three questions guide every clause:

1. **What does the client need, and in what shape?** That picks the request style.
2. **What happens when things go wrong?** That shapes idempotency, errors and limits.
3. **How will this change next year?** That shapes naming, versioning and deprecation.

## Choosing a request style

There is no best style, only a best fit for a given client and data shape.

| Style | Transport and format | Best fit | Watch out for |
|---|---|---|---|
| REST over HTTP | HTTP/1.1, 2 or 3; usually JSON | Public and partner APIs, browsers, cacheable reads | Many round trips for nested screens |
| gRPC | HTTP/2; Protocol Buffers | Internal service-to-service calls, streaming | Browsers need a proxy (gRPC-Web); binary is harder to debug |
| GraphQL | Usually POST to one endpoint; JSON | Many screens needing different slices of a rich graph | Weak HTTP caching; expensive queries need cost limits |
| WebSocket | Upgraded HTTP connection, full duplex | Chat, collaborative editing: both sides push often | Stateful connections complicate balancing and deploys |
| Server-Sent Events (SSE) | Plain HTTP, `text/event-stream` | One-way push: live scores, progress, token streaming | Server to client only |
| Webhooks | Your server calls the client's endpoint | Telling another backend something happened | Needs retries, signatures and idempotent receivers |

### REST: resources and HTTP semantics

REST models the domain as **resources** named by URLs and changed with a small set of methods. Its strength is that HTTP already defines what those methods mean, so proxies, caches, libraries and engineers share the same expectations.

Model nouns, not verbs. `POST /orders/{id}/cancellation` evolves better than `POST /cancelOrder`: the sub-resource can gain fields later, such as a reason or a refund amount.

RFC 9110 defines two properties to design around:

- **Safe** methods (GET, HEAD, OPTIONS, TRACE) are read-only from the client's view. Crawlers and prefetchers call them freely, so a GET must never change state.
- **Idempotent** methods (the safe ones, plus PUT and DELETE) have the same effect on the server whether sent once or many times. Clients may retry them automatically after a connection failure.

| Method | Safe | Idempotent | Typical use |
|---|---|---|---|
| GET | Yes | Yes | Read a resource or a collection |
| PUT | No | Yes | Create or fully replace at a known URL |
| DELETE | No | Yes | Remove a resource |
| PATCH | No | Not by default | Partial update |
| POST | No | No | Create in a collection, or trigger an action |

Idempotency is about server state, not the response. A second `DELETE /orders/42` may return 404 instead of 204; the order is gone either way. POST is the dangerous one: we use it for "create" and "charge", and HTTP promises nothing about repeating it.

### gRPC and GraphQL

**gRPC** defines services and messages in a `.proto` file and generates typed clients and servers in many languages. It runs over HTTP/2, supports unary and streaming calls in both directions, and lets the client set a **deadline** the server can see. That makes it a strong default inside a backend, where you control both ends.

**GraphQL** exposes a typed schema and lets the client name exactly the fields it wants, across related objects, in one request. The cost moves to the server: one query can fan out into hundreds of database calls (the N+1 problem), so servers batch data loading and enforce depth or cost limits. Most queries are POSTs to one URL, so CDN caching needs extra work such as persisted queries.

### Real-time: push instead of poll

Polling every 5 seconds from 1 million clients is 200,000 requests per second, mostly answering "nothing new". Use **SSE** when only the server pushes; browsers reconnect automatically and resume with the `Last-Event-ID` header. Use **WebSocket** when both sides send often. Use **webhooks** when the receiver is another server, and sign each delivery.

```mermaid
flowchart TD
  Start["Who calls the API?"] --> Ext{"External or browser?"}
  Ext -->|"Yes"| Push{"Needs server push?"}
  Ext -->|"No, internal service"| GRPC["gRPC"]
  Push -->|"No"| Shape{"Many screens, varied shapes?"}
  Push -->|"One-way"| SSE["SSE"]
  Push -->|"Two-way"| WS["WebSocket"]
  Shape -->|"No"| REST["REST"]
  Shape -->|"Yes"| GQL["GraphQL"]
```

Notice this is a starting point, not a rule. Real systems mix styles: REST at the edge, gRPC inside, SSE for a progress bar.

## Collections: pagination, filtering and sorting

Any list endpoint will one day return a very long list. Decide how to page on day one; changing it later breaks clients.

### Offset pagination

`GET /orders?limit=50&offset=100000` is easy to build: the database runs `ORDER BY created_at DESC LIMIT 50 OFFSET 100000`. It has two problems.

- **Cost grows with depth.** Most databases must walk past all skipped rows. Page 1 touches 50 rows; the page at offset 100,000 touches 100,050 rows to return 50.

```anim
{
  "type": "bars",
  "title": "Rows touched to return one page of 50",
  "unit": "rows",
  "frames": [
    { "bars": [{ "label": "offset 0", "value": 50 }], "caption": "Page 1 reads the 50 rows it returns." },
    { "bars": [{ "label": "offset 0", "value": 50 }, { "label": "offset 100,000", "value": 100050 }], "highlight": ["offset 100,000"], "caption": "At offset 100,000 the database walks 100,050 rows to return 50." }
  ]
}
```

Notice that both pages return 50 rows, but the deep one costs about 2,000 times more.
- **Pages shift under concurrent writes.** If 3 new orders arrive while a user reads page 1, page 2 starts 3 rows earlier than expected and repeats 3 items. Deletes cause skipped items instead.

Offset is still fine for small, slowly changing lists where users jump to "page 7".

### Cursor pagination

A cursor records where the last page ended. The server returns an opaque `next_page_token`; the client sends it back to get the next page. Inside, the token encodes the sort key of the last item, for example `(created_at, id)`. The query becomes a range seek on an index:

```sql
-- page after the item with created_at = :ts and id = :id
SELECT id, status, total_cents, created_at
FROM orders
WHERE customer_id = :cid
  AND (created_at, id) < (:ts, :id)
ORDER BY created_at DESC, id DESC
LIMIT 51;  -- one extra row tells us whether another page exists
```

The `id` tie-breaker matters: two orders can share a timestamp, and without it the cursor could skip or repeat one. With an index on `(customer_id, created_at, id)`, every page costs about the same at any depth, and inserts at the top do not shift later pages.

```anim
{
  "type": "array",
  "title": "Offset versus cursor while new orders arrive (order IDs, newest first, page size 3)",
  "frames": [
    { "values": [9, 8, 7, 6, 5, 4, 3, 2, 1], "pointers": { "offset": 0 }, "highlight": [0, 1, 2], "caption": "Page 1 with offset 0 returns orders 9, 8 and 7." },
    { "values": [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1], "highlight": [0, 1, 2], "caption": "Three new orders, 12, 11 and 10, arrive at the top." },
    { "values": [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1], "pointers": { "offset": 3 }, "highlight": [3, 4, 5], "caption": "Offset 3 now returns 9, 8 and 7 again: three duplicates." },
    { "values": [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1], "pointers": { "after": 5 }, "muted": [0, 1, 2, 3, 4, 5], "done": [6, 7, 8], "caption": "A cursor asks for orders older than 7 and gets 6, 5 and 4." }
  ]
}
```

Notice that the cursor names a position in the data, so inserts above it cannot move it.

| Aspect | Offset | Cursor |
|---|---|---|
| Cost of a deep page | Grows with offset | Constant, an index seek |
| Stable under inserts and deletes | No: duplicates or gaps | Yes, for a stable sort key |
| Jump to page N | Yes | No, only next (and sometimes previous) |
| Total count | Often returned, can be expensive | Usually omitted or approximate |
| Client complexity | Trivial | Store and pass back a token |

Keep the token opaque (encoded, ideally signed). If clients can read it, they will construct it, and you lose the freedom to change it. Google's AIP-158 also recommends a server-enforced maximum page size.

### Filtering and sorting

Expose filters as query parameters: `GET /orders?status=shipped&created_after=2026-11-01T00:00:00Z&sort=-created_at`. Three rules:

1. **Only offer filters and sorts you have indexes for.** An unindexed filter on a 50-million-row table is a denial-of-service endpoint.
2. **Allow-list fields.** Reject unknown fields with a 400. A typo like `stauts=shipped` that silently returns everything is a nasty bug.
3. **Bind the cursor to the query.** A cursor issued for `sort=-created_at` cannot continue a `sort=total` listing.

## Idempotent writes

The fix for the double-charged shoes is an **idempotency key**: a unique value (usually a UUID) the client generates and sends with a non-idempotent request, typically in an `Idempotency-Key` header. A retry with the same key gets the stored result instead of a second execution. Several payment APIs work this way, and an IETF draft is standardising the header.

The server stores, per key:

- the **key** itself, scoped to the caller (two customers can pick the same UUID by accident, or on purpose);
- a **hash of the request** (method, path, body), to detect a key reused for a different request;
- the **state**: in progress or completed;
- the **response** (status code and body) once completed;
- an **expiry**, often 24 hours: long enough to cover any realistic retry, short enough to bound storage.

```mermaid
sequenceDiagram
  participant C as Client
  participant A as Order API
  participant K as Key store
  participant D as Orders DB
  C->>A: POST /orders, Idempotency-Key k1
  A->>K: insert k1 as in-progress
  A->>D: create order 9001
  A->>K: save 201 response for k1
  A--xC: response lost, connection drops
  C->>A: retry POST /orders, Idempotency-Key k1
  A->>K: look up k1
  K-->>A: completed, stored 201
  A-->>C: 201 Created, order 9001
```

Notice that the retry never touches the orders table. The client gets the same order ID it would have seen the first time, and the customer is charged once.

### The details that make it correct

- **Claim the key atomically.** Two retries can arrive at the same moment on different servers. Insert the key row with a unique constraint before doing any work. The loser of the race sees the row in the in-progress state and gets a 409 Conflict ("a request with this key is still being processed"), or waits briefly and then reads the result. Checking first and inserting later lets both through.

```anim
{
  "type": "table",
  "title": "The idempotency key store during a retry",
  "columns": ["key", "request hash", "state", "stored response"],
  "frames": [
    { "rows": [["k1", "a91f", "in progress", "-"]], "highlight": [[0, 2]], "caption": "The first POST claims k1 with an atomic insert before any work." },
    { "rows": [["k1", "a91f", "completed", "201, ord_9001"]], "highlight": [[0, 2], [0, 3]], "caption": "The order is created and the 201 response is stored with the key." },
    { "rows": [["k1", "a91f", "completed", "201, ord_9001"]], "highlightRows": [0], "caption": "The retry with k1 and hash a91f gets the stored 201; no new order." },
    { "rows": [["k1", "a91f", "completed", "201, ord_9001"]], "highlight": [[0, 1]], "caption": "A request reusing k1 with hash 7c2e is rejected with 422." }
  ]
}
```

Notice that a matching hash replays the stored result, and a different hash fails.
- **Reject mismatched reuse.** If the stored hash differs from the new request, the client has a bug. Return an error (the IETF draft suggests 422) instead of replaying an unrelated response.
- **Commit the key with the effect.** If the order and the key live in one database, write them in one transaction. If not, decide how a crash between them recovers: let the key expire, or have the retry check whether the order exists.
- **Store only deterministic results.** Store successes and validation failures. Do not store a 503 from a brief overload; the retry should be allowed to succeed.

The cost is modest. At 20 creates per second with a 24-hour expiry, the store holds about 20 × 86,400 = 1.73 million keys. At roughly 1 KB per stored response, that is under 2 GB.

## Errors, status codes and limits

Clients decide from errors whether to retry, fix input, re-authenticate or give up. Make that easy.

**Use status codes for the category.** 400 malformed input; 401 missing or invalid credentials; 403 valid but not allowed; 404 not found; 409 conflict with current state; 412 failed `If-Match` precondition; 422 well-formed but invalid; 429 too many requests; 500 server bug; 503 temporarily unable to serve. On success: 201 plus `Location` for a create, 202 for work accepted to run later, 204 for no body.

**Use a structured body for the detail.** RFC 9457 defines Problem Details, a standard JSON shape served as `application/problem+json`:

```json
{
  "type": "https://api.example.com/problems/insufficient-stock",
  "title": "Not enough stock",
  "status": 409,
  "detail": "Only 2 units of SKU 7731 are available; 3 were requested.",
  "instance": "/orders/req-5f2c",
  "sku": "7731",
  "available": 2
}
```

`type` is a stable identifier for code to switch on; `title` and `detail` are for humans. Extension members such as `available` save clients from parsing prose. Never put stack traces or SQL in error bodies.

**Signal limits explicitly.** Over quota, return 429 with a `Retry-After` header. Without it, clients guess, and guesses synchronise into retry storms. An IETF draft is standardising `RateLimit` quota headers. Lesson 12 builds the limiter itself.

## Versioning and evolution

Every API changes. The goal is to change it without breaking clients you cannot update, such as old app versions.

### Prefer additive change

- **Safe for the server to do:** add an optional request field, add a response field, add an endpoint, add a new enum value *only if* clients were told to tolerate unknown values.
- **Breaking:** remove or rename a field, change a type or unit (seconds to milliseconds), make an optional field required, change the meaning of a status code, tighten validation.
- **Required of clients:** ignore fields you do not recognise (the "tolerant reader" rule). Protocol Buffers bakes this in; with JSON, document it.

Pick types that will not need changing: integer `total_cents` instead of a float `total`, RFC 3339 UTC timestamps, string IDs.

### When you must break

Ship a new version alongside the old one: a path prefix (`/v2/orders`), a header, or a date-based version the client pins. Path prefixes are easiest to see in logs and route at a gateway. Version the whole API coarsely, not each endpoint, or clients face a matrix of combinations.

Then retire the old version on a published schedule. RFC 8594 defines the `Sunset` header: the date after which a resource is expected to stop responding. RFC 9745 adds a `Deprecation` header for the period before that. Send both, plus a migration-guide link, so client teams see the warning in their own logs.

```mermaid
stateDiagram-v2
  [*] --> Active
  Active --> Deprecated: v2 ships, Deprecation header sent
  Deprecated --> Sunset: date in Sunset header reached
  Sunset --> Removed: returns 410 Gone
  Removed --> [*]
```

Notice that between Deprecated and Sunset the old version still works. Use that window to watch old-version traffic and contact the remaining callers.

## Worked example

Design the order API for an online store. Assumptions (illustrative): 500,000 orders per day, peak 20 creates per second, 2 million orders per year per large business customer, clients are a web app, a mobile app and partner backends. Case study 01 (URL shortener), which follows this lesson, applies the same steps to a different domain.

**Step 1: pick the style.** External and browser clients with simple shapes: REST with JSON. Webhooks tell partners when an order ships. Internally, gRPC to inventory and payments.

**Step 2: name the resources.**

| Operation | Request | Success |
|---|---|---|
| Create order | `POST /v1/orders` with `Idempotency-Key` | 201, `Location: /v1/orders/{id}` |
| Read order | `GET /v1/orders/{id}` | 200 |
| List orders | `GET /v1/orders?status=&created_after=&page_size=&page_token=` | 200 |
| Cancel order | `POST /v1/orders/{id}/cancellation` with `Idempotency-Key` | 202, refund runs asynchronously |
| Change shipping address | `PATCH /v1/orders/{id}` with `If-Match` | 200, or 412 on a stale version |

**Step 3: make create idempotent.**

```http
POST /v1/orders HTTP/1.1
Host: api.example.com
Content-Type: application/json
Idempotency-Key: 3f6c2a9e-1b7d-4c55-9a0e-6d2f8b41c7aa

{"items": [{"sku": "7731", "quantity": 1}], "currency": "EUR"}
```

The server claims the key, creates the order and stores the 201 for 24 hours (about 1.73 million keys, under 2 GB). A retry within 24 hours returns the same order, so the 17,280 daily duplicates drop to zero.

**Step 4: page the list.** With 2 million orders, the last offset page would scan about 2 million rows. Use a cursor: default `page_size` 50, maximum 200, sorted by `(created_at DESC, id DESC)`, indexed on `(customer_id, created_at, id)`.

```json
{
  "orders": [
    {"id": "ord_9001", "status": "paid", "total_cents": 8999, "currency": "EUR", "created_at": "2026-11-28T10:15:02Z"}
  ],
  "next_page_token": "eyJ0IjoiMjAyNi0xMS0yOFQxMDoxNTowMloiLCJpIjoib3JkXzkwMDEifQ"
}
```

Reading all 2 million orders takes 2,000,000 / 200 = 10,000 requests, each an index seek of similar cost. A missing `next_page_token` means the last page.

**Step 5: define errors.** Out of stock: 409 with `type` `.../insufficient-stock`. Bad input: 400 or 422 with field errors. Key reused with a different body: 422. Retry while the first attempt runs: 409 with `Retry-After: 1`.

**Step 6: plan for change.** Amounts are integer cents plus currency. `status` is documented as an open set, so adding `partially_shipped` is not breaking. A breaking change ships as `/v2`, and `/v1` gains `Deprecation` and `Sunset` headers at least six months out (a policy choice, not a standard).

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| REST + JSON | Universal tooling, HTTP caching, easy to debug | Chatty for nested screens, loose typing unless you add a schema | Public, partner and browser APIs |
| gRPC | Typed contracts, compact messages, streaming, deadlines | Needs a proxy for browsers, harder ad-hoc debugging | Internal service calls you control on both ends |
| GraphQL | One round trip per screen, client-driven shape | Query cost control, weaker HTTP caching, server complexity | Many varied clients over a rich object graph |
| Offset pagination | Simple, random page access | Slow deep pages, duplicates or gaps under writes | Small, stable lists with page numbers |
| Cursor pagination | Constant cost, stable under writes | No jump to page N, opaque tokens to manage | Large or fast-changing collections, feeds |
| Idempotency keys | Safe retries for creates and charges | Key store, extra write per request, expiry policy | Any non-idempotent write with real-world side effects |
| Path versioning | Visible, easy to route and measure | Duplicate code paths while versions overlap | Rare, deliberate breaking changes |

Failure modes to plan for:

- **Retry storms.** Clients retry in lockstep and multiply load on a struggling server. `Retry-After` and client backoff with jitter (lesson 16) break the loop.
- **Unbounded queries.** No maximum page size, or no GraphQL cost limit, lets one caller exhaust the database.
- **Key-store outage.** Choose: reject writes (safe, unavailable) or accept them unprotected (available, may duplicate). For payments, reject.
- **Silent breaking change.** A field turns from string to number in a "minor" release and old apps crash on parse. Contract tests against recorded client requests catch it.
- **Webhook duplication.** Senders retry when receivers time out, so receivers see events twice. Include an event ID and deduplicate on it.

## Common mistakes

- **Using GET for actions:** prefetchers and crawlers will trigger them. Use POST for actions.
- **Retrying POST without a key:** a timeout does not mean the work failed, so blind retries duplicate side effects. Send an idempotency key.
- **Checking the key, then inserting it:** two concurrent retries both pass the check. Claim the key with an atomic insert under a unique constraint.
- **Offset pagination on huge or busy collections:** deep pages get slow and users see repeated items. Use a cursor on an indexed, unique sort key.
- **Returning 200 with `{"error": ...}` in the body:** proxies, monitors and client libraries all treat it as success. Use the right status code and an RFC 9457 body.
- **Renaming a field in place:** every client that reads the old name breaks at once. Add the new field, keep both during a deprecation window, then remove the old one.
- **Mirroring table names:** it locks your schema to your API. Design resources around what clients do.

## In an interview

API design comes up in almost every interview, right after requirements. Interviewers want a short list of endpoints mapped to the functional requirements, not a full spec.

A strong answer names the style and why it fits, lists 3 to 6 endpoints with key parameters, pages every list (cursor for large ones), makes side-effecting creates idempotent, and says how errors, limits and evolution work.

Likely follow-ups:

- **"The client times out on create. What happens?"** It retries with the same idempotency key. The server returns the stored response, so there is exactly one order.
- **"Why not offset pagination?"** Deep offsets scan every skipped row and pages shift under inserts. A cursor on `(created_at, id)` is an index seek and stays stable.
- **"Would you use GraphQL here?"** Only if many clients need very different slices of the same data. Otherwise REST is simpler to cache and operate.

## Practice

1. A news app's feed endpoint uses `?page=N` with 20 items per page. Users complain they see the same story twice while scrolling during breaking news. Explain why, and redesign the endpoint.

> [!TIP]
> **Answer:** New stories inserted at the top push existing ones down, so the next offset page starts earlier and repeats items. Switch to a cursor: `next_page_token` encodes the `(published_at, id)` of the last story, and the next query asks for stories strictly older than that pair.

2. Two identical `POST /payments` requests with the same idempotency key arrive 5 ms apart on two different API servers. The first is still calling the card network. What should the second one see, and what server-side mechanism guarantees it?

> [!TIP]
> **Answer:** The second request must not start a second charge. The first claimed the key with an atomic insert under a unique constraint, marked in progress. The second insert fails, so the server returns 409 Conflict with a short `Retry-After`, or waits and returns the stored result. Check-then-insert would let both through.

3. You need to rename the response field `amount` (a float in euros) to `amount_cents` (an integer). Mobile apps from the last two years are still in use. Plan the change.

> [!TIP]
> **Answer:** Return both `amount` and `amount_cents`. Ship app versions that read `amount_cents`, document `amount` as deprecated, and track which versions still use it. If old apps can never upgrade, keep `amount` in v1 and drop it only in v2, announced with `Deprecation` and `Sunset` headers.

## Recap

- An API is a contract. The code behind it can change freely; the contract changes slowly and on purpose.
- Pick the style from the clients: REST at the public edge, gRPC between services, GraphQL for many varied screens, SSE, WebSocket or webhooks for push.
- RFC 9110 makes GET safe and PUT and DELETE idempotent. POST is neither, so creates need idempotency keys.
- Idempotency keys need an atomic claim, a request hash, a stored response and an expiry.
- Use cursor pagination for large or changing lists. Sort on a unique key, and only offer filters you have indexes for.
- Signal errors with correct status codes and RFC 9457 Problem Details. Signal limits with 429 and `Retry-After`.
- Evolve by adding. When you must break, run versions side by side and retire the old one with `Deprecation` and `Sunset` headers.

## Further reading

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): the authoritative definitions of methods, safety, idempotency and status codes.
- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457): the standard JSON shape for machine-readable errors.
- [RFC 8594: The Sunset HTTP Header Field](https://www.rfc-editor.org/rfc/rfc8594): how to announce when an old endpoint will stop working.
- [Google AIP-158: Pagination](https://google.aip.dev/158): a clear, opinionated guide to page tokens and page sizes from one large API provider.
- [gRPC: Core concepts](https://grpc.io/docs/what-is-grpc/core-concepts/): the four call types, deadlines and cancellation.
- [Stripe API reference: Idempotent requests](https://docs.stripe.com/api/idempotent_requests): one payment provider's production design for idempotency keys, including key expiry and parameter checks.
