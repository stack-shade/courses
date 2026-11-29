---
title: "API design"
slug: 05-api-design
order: 5
stage: A
module: foundations
summary: "Design an HTTP API with clear resources, correct status codes, cursor pagination, safe retries through idempotency keys, versioning and a machine-readable contract."
level: beginner
estimatedMinutes: 55
status: draft
prerequisites: [04-internet-fundamentals]
objectives:
  - "Design REST resources and choose HTTP methods using their safety and idempotency properties"
  - "Compare REST, gRPC and GraphQL for a given client and workload"
  - "Choose status codes and an error body format that let clients decide whether to retry"
  - "Compare offset and cursor pagination and calculate the cost of deep offsets"
  - "Design an idempotency-key scheme, rate-limit signaling and a versioning policy for a public API"
tags: [api, rest, grpc, graphql, idempotency, pagination]
related:
  - ../projects/foundation-url-shortener/README.md
  - ../case-studies/01-url-shortener.md
  - ../labs/02-tracing-a-web-request.md
slides: ../slides/05-api-design.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A mobile app calls `POST /orders` to buy concert tickets. The phone enters a tunnel just after the server commits the order, so the response never arrives. The app's networking library retries. The server sees a brand-new request and charges the card again. The customer gets two orders and a support ticket, and the company gets a refund cost and an angry review.

Nothing in that story is a database bug or a scaling problem. It is an API design problem: the contract between client and server did not say how to retry safely. An API is the boundary from lesson 1 made concrete. Once other teams or customers depend on it, changing it is slow and expensive, so the decisions you make now (resource shape, error semantics, pagination, retries, versioning) stay with the system for years.

## Mental model

Think of a restaurant's menu and ordering protocol. The menu lists what you can ask for (resources and operations). The waiter repeats your order back (a response that confirms state). If you are unsure your order was heard, you can say "same order as before, ticket number 42" instead of ordering again (an idempotency key). The kitchen says "we are out of that" (a client-visible error) differently from "the oven is broken, try again in ten minutes" (a server error with a retry hint). A new menu edition does not suddenly change what "the usual" means (versioning).

Precisely: **an API is a contract that defines the operations a component exposes, the shape of requests and responses, the error semantics, and the guarantees about retries, ordering and compatibility.** A good API makes correct use easy, makes failures distinguishable, and can evolve without breaking existing clients.

## How it works

### REST resource modeling

REST (Representational State Transfer), described in Roy Fielding's 2000 dissertation, models a system as **resources** identified by URLs, manipulated through a uniform set of methods, with representations (usually JSON) passed back and forth. In practice, "REST API" usually means *resource-oriented HTTP*.

Model nouns, not verbs:

| Operation | Endpoint |
|---|---|
| Create a short link | `POST /v1/links` |
| Read one link | `GET /v1/links/{code}` |
| List my links | `GET /v1/links?owner=me&limit=50` |
| Replace a link's settings | `PUT /v1/links/{code}` |
| Change one field | `PATCH /v1/links/{code}` |
| Delete a link | `DELETE /v1/links/{code}` |
| Clicks for a link | `GET /v1/links/{code}/stats` |

Sub-resources (`/links/{code}/stats`) express ownership. Actions that do not map cleanly to CRUD can become resources too: instead of `POST /links/{code}/disable`, create a `PATCH` that sets `"status": "disabled"`, or model a job as `POST /exports` that returns an export resource to poll.

### Method semantics: safe and idempotent

RFC 9110 defines two properties that matter for retries:

- **Safe:** the method does not request a state change. `GET`, `HEAD`, `OPTIONS`.
- **Idempotent:** sending the same request N times has the same intended effect on the server as sending it once. All safe methods, plus `PUT` and `DELETE`.

`POST` is neither safe nor idempotent. `PATCH` is not guaranteed to be idempotent (an "increment by 1" patch is not). Proxies, browsers and client libraries rely on these properties: they may automatically retry idempotent requests after a connection failure, but should not retry a `POST` without extra protection.

### Status codes and error semantics

Status codes tell the client *what kind* of outcome occurred, which determines what it should do next.

| Code | Meaning | Client action |
|---|---|---|
| 200 OK | Success with body | Use the result |
| 201 Created | Resource created; `Location` header points to it | Store the new ID |
| 202 Accepted | Accepted for async processing | Poll or wait for callback |
| 204 No Content | Success, no body | Done |
| 301 / 308 | Moved permanently (308 keeps the method) | Update stored URL |
| 302 / 307 | Temporary redirect (307 keeps the method) | Follow, do not update |
| 304 Not Modified | Cached copy still valid | Use cache |
| 400 Bad Request | Malformed request | Fix the request; do not retry as-is |
| 401 Unauthorized | Missing or invalid credentials | Authenticate |
| 403 Forbidden | Authenticated but not allowed | Do not retry |
| 404 Not Found | No such resource | Do not retry |
| 409 Conflict | Conflicts with current state (duplicate alias) | Resolve conflict |
| 412 Precondition Failed | `If-Match` ETag did not match | Re-read and retry |
| 422 Unprocessable Content | Well-formed but semantically invalid | Fix input |
| 429 Too Many Requests | Rate limited | Wait (`Retry-After`), then retry |
| 500 Internal Server Error | Server bug | Retry with backoff, maybe |
| 502 / 504 | Bad gateway / gateway timeout | Retry with backoff |
| 503 Service Unavailable | Overloaded or down | Retry after `Retry-After` |

The key split: **4xx means the client should change something; 5xx means the server failed and a retry may succeed.** Returning 200 with `{"error": ...}` in the body breaks this, because proxies, monitoring and client libraries treat it as success.

Give errors a consistent machine-readable body. RFC 9457 ("Problem Details for HTTP APIs") defines one:

```json
{
  "type": "https://api.sho.rt/errors/alias-taken",
  "title": "Alias already in use",
  "status": 409,
  "detail": "The alias 'launch' belongs to another link.",
  "instance": "/v1/links"
}
```

Clients switch on `type`, humans read `detail`, and nothing parses free text.

### Pagination: offset vs cursor

Lists must be paginated; returning 1 million rows in one response is a denial of service against yourself.

**Offset pagination:** `GET /links?limit=50&offset=5000`. Simple, supports jumping to page N. But the database typically still has to walk past the skipped rows (`OFFSET 5000` reads 5,050 rows to return 50), so cost grows linearly with page depth. And if rows are inserted or deleted while a client pages, items shift between pages: the client may see duplicates or miss items.

**Cursor (keyset) pagination:** `GET /links?limit=50&after=eyJjIjoiMjAyNi0xMS0yOVQxMDowMFoiLCJpZCI6OTg3fQ`. The cursor is an opaque, encoded position, such as the last item's `(created_at, id)`. The server runs `WHERE (created_at, id) < (:c, :id) ORDER BY created_at DESC, id DESC LIMIT 50`, which an index can answer by seeking directly to the position. Cost is constant regardless of depth, and inserts do not shift pages. The trade-off: no "jump to page 37," and the sort key must be unique (hence the `id` tiebreaker).

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant D as Database
    C->>A: GET /v1/links?limit=50
    A->>D: SELECT ... ORDER BY created_at DESC, id DESC LIMIT 51
    D-->>A: 51 rows
    A-->>C: 50 items + next_cursor (encodes last row's created_at, id)
    C->>A: GET /v1/links?limit=50&after=next_cursor
    A->>D: SELECT ... WHERE (created_at, id) before cursor ORDER BY ... LIMIT 51
    D-->>A: 51 rows (index seek, no skipping)
    A-->>C: 50 items + next_cursor
```

Notice that the API fetches one extra row to know whether a next page exists, and the second query seeks straight to its starting point instead of skipping rows.

### Idempotency keys

To make a `POST` safe to retry, the client generates a unique key (usually a random UUID) per *logical* operation and sends it in a header, for example `Idempotency-Key: 8e0f3c1a-...`. The IETF HTTP APIs working group has a draft standard for this header, and payment APIs such as Stripe have used the pattern for years.

Server algorithm:

1. Look up `(client_id, key)` in an idempotency store.
2. If absent, insert a record marked *in progress* (using a unique constraint so two concurrent requests cannot both insert), execute the operation, then store the status code and response body.
3. If present and complete, return the stored response without executing again.
4. If present and in progress, return `409 Conflict` (or wait), so the client retries later.
5. If present but the request body differs from the original, return `422`: the client reused a key for a different operation.
6. Expire records after a retention window, such as 24 hours.

The operation and the idempotency record should commit in the same database transaction where possible; otherwise a crash between them reopens the double-execution window. Lesson 18 extends this to idempotent message consumers.

### Rate-limit signaling

When you limit clients, tell them so they can back off instead of hammering you. Return `429 Too Many Requests` with a `Retry-After` header (seconds or an HTTP date, defined in RFC 9110). Many APIs also return quota headers on every response, commonly `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset`; an IETF draft standardizes this as `RateLimit-Policy` and `RateLimit` fields. Case study 03 designs the limiter itself.

### Versioning and compatibility

Change is inevitable; breaking clients is optional. **Backward-compatible** changes are safe: adding an optional field, adding an endpoint, adding an enum value *if clients were told to ignore unknown values*. **Breaking** changes require a new version: removing or renaming a field, changing a type, changing the meaning of a status code.

Versioning styles:

- **URI path:** `/v1/links`. Visible, easy to route and cache. Most common for public APIs.
- **Header or media type:** `Accept: application/vnd.shorty.v2+json`. Keeps URLs stable but is less visible.
- **Date-based:** clients pin an API version date; the server translates older shapes. Powerful but costly to maintain.

Whatever you choose, publish a deprecation policy (for example, 12 months' notice, a `Deprecation` and `Sunset` header on old endpoints) and tell clients to be *tolerant readers*: ignore unknown fields.

### Optimistic concurrency with ETags

Two admins edit the same link. Without protection, the last write silently wins. With ETags, `GET` returns `ETag: "v7"`; the client sends `PUT` with `If-Match: "v7"`; the server applies the write only if the current version is still `v7`, otherwise it returns `412 Precondition Failed`. This prevents lost updates without locks (lesson 6 explains the anomaly).

### RPC and gRPC

RPC (remote procedure call) models the API as functions: `CreateLink(request) returns (Link)`. **gRPC** is a popular RPC framework that defines services and messages in Protocol Buffers, generates client and server code, and runs over HTTP/2. Strengths: compact binary encoding, strict typed contracts, code generation in many languages, built-in deadlines and cancellation, and four call types (unary, server streaming, client streaming, bidirectional streaming). Weaknesses: browsers cannot call it directly without a proxy (gRPC-Web), payloads are not human-readable, and HTTP caching does not apply. gRPC is a strong default for service-to-service traffic inside one organization.

### GraphQL

GraphQL exposes a typed schema and lets the client send a query naming exactly the fields it needs, usually to a single endpoint. It shines when many different clients (web, iOS, Android) need different shapes of the same data and you want to avoid many round trips. Costs: HTTP caching by URL does not work for `POST` queries; a single query can be very expensive, so you need depth and cost limits; and naive resolvers cause the N+1 query problem, where fetching 50 items and their authors issues 51 database queries unless you batch.

| | REST | gRPC | GraphQL |
|---|---|---|---|
| Model | Resources + HTTP methods | Typed functions | Typed graph, client-chosen fields |
| Encoding | JSON (usually) | Protocol Buffers | JSON |
| HTTP caching | Excellent | None built in | Hard |
| Browser support | Native | Needs proxy | Native |
| Streaming | Limited (SSE, chunked) | Native, bidirectional | Subscriptions (extra transport) |
| Best for | Public APIs, CRUD, cacheable reads | Internal service-to-service | Many clients with varied data needs |

### Contracts with OpenAPI

An **OpenAPI** document (currently version 3.1) describes REST endpoints, parameters, request and response schemas, status codes and auth schemes in YAML or JSON. Treat it as the source of truth: generate documentation, client SDKs, server stubs, mock servers and contract tests from it. A contract-first workflow (write the spec, review it, then implement) catches design mistakes while they are cheap. gRPC's `.proto` files and GraphQL's schema play the same role for those styles.

## Worked example

Design the create endpoint and list endpoint for the URL shortener, with numbers.

**Create.**

```http
POST /v1/links HTTP/1.1
Host: api.sho.rt
Authorization: Bearer <token>
Idempotency-Key: 3b1f6a2e-4c1d-4f8e-9a77-0d5b2e9c1f40
Content-Type: application/json

{"url": "https://example.com/very/long/path", "alias": null}
```

Response:

```http
HTTP/1.1 201 Created
Location: /v1/links/aZ3kQ9x
RateLimit-Policy: "default";q=100;w=60
RateLimit: "default";r=99;t=60

{"code": "aZ3kQ9x", "url": "https://example.com/very/long/path", "created_at": "2026-11-29T10:00:00Z"}
```

**Idempotency store sizing.** From lesson 3, creates are 500,000 per day. With 24-hour retention, the store holds at most about 500,000 records. At about 200 bytes per record (key, client ID, request hash, status, response body of about 120 bytes, timestamps), that is `500,000 × 200 B = 100 MB`. Small enough for the main database or a cache with persistence.

**Retry behavior.** The client times out after 2 s and retries with the *same* key up to 3 times, with exponential backoff of 0.5 s, 1 s and 2 s (lesson 15 adds jitter). The worst case before giving up is `4 attempts × 2 s timeout + 0.5 + 1 + 2 = 11.5 s`, and the server executes the create at most once.

**List with pagination.** A heavy user owns 50,000 links and pages at 50 per page: `50,000 ÷ 50 = 1,000 pages`.

- Offset, last page: `OFFSET 49,950 LIMIT 50` makes the database step over 49,950 index entries before returning 50. Fetching all pages one by one touches `50 × (1 + 2 + ... + 1,000) = 50 × 500,500 = 25,025,000` entries in total, about 500 times the 50,000 rows that actually exist.
- Cursor: every page is an index seek plus 51 rows, so all pages together touch about `1,000 × 51 = 51,000` entries.

The cursor approach does roughly `25,025,000 ÷ 51,000 ≈ 491` times less work for a full scan, and its latency per page is flat.

**Errors.** Alias taken: `409` with a problem-details body. URL fails malware check: `422` with `type` ending `/unsafe-destination`. Over quota: `429` with `Retry-After: 30`. Database down: `503` with `Retry-After: 5`, which the client may retry safely because of the idempotency key.

## Trade-offs and failure modes

| Decision | Option A | Option B | Notes |
|---|---|---|---|
| Style | REST: cacheable, universal | gRPC: fast, typed, streaming | Many systems use REST at the edge, gRPC inside |
| Pagination | Offset: random access, simple | Cursor: stable and constant cost | Use cursor for feeds and large lists |
| Versioning | URI path: explicit | Header: clean URLs | Consistency matters more than the choice |
| Retry safety | Idempotency keys: precise | Natural keys (client-chosen IDs with `PUT`): simpler | `PUT /links/{client_id}` is idempotent by design |
| Error body | RFC 9457 problem details | Custom envelope | Standard helps generic tooling |

Failure modes: retry storms when clients retry 5xx without backoff; double execution when idempotency records are stored outside the transaction; silent breaking changes when a field's meaning changes without a version bump; unbounded list endpoints that time out as data grows; and GraphQL queries that fan out into thousands of database calls.

## Common mistakes

- Verbs in URLs (`/createLink`, `/getLinks`) instead of resources and methods.
- Returning `200 OK` with an error in the body.
- Using `500` for validation failures, which makes clients retry hopeless requests.
- Offset pagination on large, frequently changing lists.
- Retrying `POST` without an idempotency key.
- Exposing database IDs or internal field names that you will later want to change.
- Making a breaking change without a new version or deprecation window.
- Rate limiting without telling clients when to retry.

## Try it

1. Write an OpenAPI 3.1 snippet (YAML) for `POST /v1/links` and `GET /v1/links/{code}`, including the `201`, `404`, `409`, `422` and `429` responses with a problem-details schema.
2. Sketch, in pseudocode, the idempotency-key handler with a unique constraint on `(client_id, key)`. Walk through what happens when two identical requests arrive 5 ms apart.
3. With `curl -i`, call any public API you use and inspect its status codes, `Retry-After` or rate-limit headers, and pagination links. Note which conventions it follows.

You will use this design in the [foundation URL shortener project](../projects/foundation-url-shortener/README.md).

## Knowledge check

1. Which of `GET`, `PUT`, `DELETE`, `POST` and `PATCH` are idempotent by definition, and why does that matter for retries?

<details><summary>Answer</summary>

`GET`, `PUT` and `DELETE` are idempotent per RFC 9110; `POST` is not, and `PATCH` is not guaranteed to be. Clients and proxies may automatically retry idempotent requests after a failure because repeating them cannot change the outcome. Non-idempotent requests need extra protection, such as an idempotency key, before they can be retried safely.

</details>

2. A request fails validation because the email field is missing. Which status code should you return, and what goes wrong if you return 500?

<details><summary>Answer</summary>

Return `400 Bad Request` (or `422` if the request is well-formed but semantically invalid), with a problem-details body. A `500` tells clients the server failed, so they retry with backoff, wasting capacity and delaying the user, and it pollutes server error-rate alerts with client mistakes.

</details>

3. Why is cursor pagination stable when new items are inserted while a client pages, but offset pagination is not?

<details><summary>Answer</summary>

Offset counts positions from the start of the current result set. An insert at the top shifts every item down by one, so the next page repeats an item (or a delete skips one). A cursor encodes the last item's sort key, and the next query continues strictly after that key, regardless of what was inserted before it.

</details>

4. A client sends the same idempotency key twice with different request bodies. What should the server do and why?

<details><summary>Answer</summary>

Reject the second request, typically with `422` (or `400`), and do not execute it. The key identifies one logical operation; reusing it with different content is a client bug, and returning the stored response for the first body would mislead the client into thinking its new request succeeded.

</details>

5. When would you choose gRPC over REST for an API?

<details><summary>Answer</summary>

For internal service-to-service calls where you control both sides: you get compact binary encoding, generated typed clients, deadlines and streaming over HTTP/2. REST is usually better for public or browser-facing APIs, where native browser support, human readability and HTTP caching matter more.

</details>

## Summary

- Model resources as nouns and use HTTP methods by their safety and idempotency semantics.
- 4xx means the client must change something; 5xx means a retry may help; use a standard error body (RFC 9457).
- Prefer cursor pagination for large or changing lists; offset cost grows with depth.
- Idempotency keys make `POST` retries safe; store the result in the same transaction as the effect.
- Signal rate limits with `429` and `Retry-After`; version breaking changes and publish deprecation timelines.
- REST at the edge, gRPC inside, GraphQL for varied client shapes; write the contract (OpenAPI, `.proto`) first.

## Further reading

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): authoritative definitions of methods, safety, idempotency, status codes and `Retry-After`.
- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457): the standard error-body format.
- [IETF draft: The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/): the emerging standard for retry-safe POST.
- [IETF draft: RateLimit header fields for HTTP](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/): standardized quota signaling.
- Roy T. Fielding, ["Architectural Styles and the Design of Network-based Software Architectures" (2000), chapter 5](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm): the original definition of REST.
- [OpenAPI Specification 3.1](https://spec.openapis.org/oas/v3.1.0), [gRPC documentation](https://grpc.io/docs/) and [GraphQL specification](https://spec.graphql.org/): the primary contract formats for each style.

## Next

Continue to [Lesson 06: Data models and transactions](../lessons/06-data-models-and-transactions.md) to decide what sits behind these endpoints. Apply the API design in the [foundation URL shortener project](../projects/foundation-url-shortener/README.md).
