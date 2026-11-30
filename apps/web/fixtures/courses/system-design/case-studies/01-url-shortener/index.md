---
title: "Design a URL shortener"
slug: "01-url-shortener"
number: 1
level: "beginner"
summary: "Short codes, redirects at scale and analytics."
afterLesson: "05-api-design"
estimatedMinutes: 60
status: "review"
sources:
  - title: "RFC 9110"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
---

## The problem

Turn long links into short ones and redirect fast.

## Requirements

- Create a short link.
- Redirect in under **50 ms** p99.

## Estimates

**100 M** new links per month, **10:1** read to write.

## API

```http
POST /links
GET /{code}
```

## Data model

| Field | Type |
|---|---|
| code | string |
| url | string |

## High-level design

```mermaid
flowchart LR
  C["Client"] --> API["API"]
  API --> KV[("KV store")]
```

## Deep dives

### Code generation

Base62 of a counter.

```mermaid
sequenceDiagram
  C->>API: POST /links
  API-->>C: 201 code
```

## Bottlenecks and failure modes

Hot links. Cache them.

## Trade-offs and alternatives

Hash vs counter.

## Evolution

At 10× add a cache; at 100× shard by code.

## Interview walkthrough

Five minutes of requirements, then estimates.

## Further reading

- [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110) — HTTP semantics, including redirects.
