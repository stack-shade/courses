---
theme: default
title: "API design"
info: "StackShade · System Design · Lesson 05"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/05-api-design.md
---

# API design

Resources, errors, pagination, safe retries and contracts

StackShade · System Design · Lesson 05

<!-- Say: An API is the boundary from lesson one made concrete. Once others depend on it, it is slow and expensive to change, so the first decisions stick. -->

---

# The double charge

<v-clicks>

- App sends `POST /orders`
- Server commits the order
- Phone enters a tunnel; response lost
- Library retries → new order, second charge

</v-clicks>

An API contract problem, not a database bug.

<!-- Say: The contract never said how to retry safely. By the end of this lesson you will fix this with an idempotency key. -->

---

# Model nouns, not verbs

| Operation | Endpoint |
|---|---|
| Create | `POST /v1/links` |
| Read | `GET /v1/links/{code}` |
| List | `GET /v1/links?limit=50` |
| Replace / change | `PUT` / `PATCH /v1/links/{code}` |
| Delete | `DELETE /v1/links/{code}` |
| Sub-resource | `GET /v1/links/{code}/stats` |

<!-- Say: Resources identified by URLs, manipulated by a uniform set of methods. Avoid endpoints like createLink or getLinks. -->

---

# Safe and idempotent

- **Safe:** no state change requested: `GET`, `HEAD`, `OPTIONS`
- **Idempotent:** N times = once: safe methods + `PUT`, `DELETE`
- `POST`: neither · `PATCH`: not guaranteed

Clients and proxies may auto-retry idempotent requests.

<!-- Say: These definitions come from RFC 9110. They are what make automatic retries safe or unsafe. -->

---

# Status codes decide the next move

| Range | Meaning | Client action |
|---|---|---|
| 2xx | Success (201 + `Location`, 202 async) | Use result |
| 4xx | Client must change something | Fix, don't blindly retry |
| 429 | Rate limited | Wait `Retry-After` |
| 5xx | Server failed | Retry with backoff |

Never `200` with `{"error": ...}`.

<!-- Say: The four-hundred versus five-hundred split is the single most important convention. A five hundred for a validation error makes clients retry hopeless requests. -->

---

# Problem details (RFC 9457)

```json
{
  "type": "https://api.sho.rt/errors/alias-taken",
  "title": "Alias already in use",
  "status": 409,
  "detail": "The alias 'launch' belongs to another link."
}
```

Clients switch on `type`; humans read `detail`.

<!-- Say: A standard error body means generic tooling works and nobody parses free text. -->

---

# Offset vs cursor pagination

```mermaid
flowchart LR
    O["Offset: OFFSET 49,950 LIMIT 50"] --> OS[Skip 49,950 entries]
    K["Cursor: after last created_at, id"] --> KS[Index seek, read 51]
```

- Offset: jump to page N, but cost grows with depth; inserts shift pages
- Cursor: constant cost, stable; no random access

<!-- Say: Offset counts from the start every time. A cursor encodes where you stopped, so the next query seeks straight there. -->

---

# Pagination: the numbers

User with 50,000 links, 50 per page = 1,000 pages

<v-clicks>

- Offset, all pages: `50 × 500,500 = 25,025,000` entries touched
- Cursor, all pages: `1,000 × 51 = 51,000`
- ≈ **491x** less work

</v-clicks>

<!-- Say: Offset pagination does about five hundred times the work for a full walk. Use cursors for feeds and large lists. -->

---

# Idempotency keys

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant S as Store
    C->>A: POST /links, Idempotency-Key K
    A->>S: insert K as in-progress (unique)
    A->>S: create link + save response (one txn)
    A-->>C: 201
    C->>A: retry with K
    A->>S: lookup K
    S-->>A: stored 201
    A-->>C: same 201, no second create
```

<!-- Say: The client generates one key per logical operation. The server stores the result and replays it on retries. Store the record in the same transaction as the effect. -->

---

# Idempotency edge cases

- Same key, still in progress → `409`, retry later
- Same key, different body → `422`, client bug
- Retention: 24 h
- Sizing: `500,000 × 200 B = 100 MB`

<!-- Say: Reusing a key for a different body is a client bug. Rejecting it is safer than returning the first result. -->

---

# Rate limits, versions, concurrency

- `429` + `Retry-After`; quota headers (`RateLimit-Policy`, `RateLimit`)
- Additive changes are safe; renames and removals need a new version
- `/v1/` path is most common; publish deprecation dates
- `ETag` + `If-Match` → `412` prevents lost updates

<!-- Say: Tell clients when to come back. Make breaking changes only in new versions. And use ETags to stop two editors silently overwriting each other. -->

---

# REST vs gRPC vs GraphQL

| | REST | gRPC | GraphQL |
|---|---|---|---|
| Model | Resources | Typed functions | Client-chosen fields |
| Encoding | JSON | Protobuf | JSON |
| HTTP caching | Excellent | None | Hard |
| Browser | Native | Needs proxy | Native |
| Best for | Public APIs | Internal services | Varied clients |

<!-- Say: A common pattern is REST at the edge and gRPC inside. GraphQL helps many different clients, but watch for N plus one queries and expensive queries. -->

---

# Contracts first

- OpenAPI 3.1 for REST; `.proto` for gRPC; schema for GraphQL
- Generate docs, SDKs, mocks and contract tests
- Review the spec before writing code

<!-- Say: A contract-first workflow catches design mistakes while they are cheap to fix. -->

---

# Worked example: create

```http
POST /v1/links
Idempotency-Key: 3b1f6a2e-...
{"url": "https://example.com/very/long/path"}

HTTP/1.1 201 Created
Location: /v1/links/aZ3kQ9x
```

Retries: timeout 2 s, backoff 0.5/1/2 s → worst case 11.5 s, at most one create.

<!-- Say: Four attempts at two seconds each plus three point five seconds of backoff. The idempotency key guarantees the server creates the link at most once. -->

---

# Common mistakes

- Verbs in URLs
- `200` with an error body; `500` for validation
- Deep offset pagination
- `POST` retries without keys
- Breaking changes without a version
- Rate limits with no retry hint

<!-- Say: Each one is cheap to avoid at design time and expensive to fix after clients depend on it. -->

---

# Recap

- Resources + method semantics
- 4xx fix it, 5xx retry it; RFC 9457 errors
- Cursor pagination for large lists
- Idempotency keys in the same transaction
- Version breaking changes; contract first

<!-- Say: That is a solid API toolkit. You will use it in the foundation project. -->

---

# Next: Data models and transactions

[Lesson 06 →](../lessons/06-data-models-and-transactions.md) · [Foundation project](../projects/foundation-url-shortener/README.md)

<!-- Say: Next we decide what sits behind these endpoints: data models, normalization and transaction isolation. -->
