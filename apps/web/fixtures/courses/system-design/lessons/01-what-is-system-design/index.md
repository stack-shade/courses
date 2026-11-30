---
title: "What system design is and how to approach it"
slug: "01-what-is-system-design"
number: 1
module: "foundations"
summary: "The design loop: requirements, estimates, a first design, bottlenecks, trade-offs and iteration."
objectives:
  - "Explain what system design is and why trade-offs are its core skill"
  - "Use the design loop to structure any problem"
  - "Read a simple architecture diagram and name each component's job"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "Designing Data-Intensive Applications"
    url: "https://dataintensive.net/"
---

## Why this matters

A small shop serves **200 requests per second** at peak. A launch pushes that to **2,000 req/s**. Which part breaks first?

## Mental model

Design is a loop, not a line.

```mermaid
flowchart LR
  R["Requirements"] --> E["Estimates"]
  E --> D["First design"]
  D --> B["Bottlenecks"]
  B --> T["Trade-offs"]
  T --> R
```

> [!NOTE]
> The loop repeats until the riskiest requirement is covered.

## The parts of a design

### Components

| Component | Job |
|---|---|
| Load balancer | Spreads requests |
| App server | Runs business logic |
| Database | Stores state |

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  participant D as Database
  C->>S: GET /items
  S->>D: SELECT
  D-->>S: rows
  S-->>C: 200 OK
```

```python
# Estimate peak QPS from daily active users
dau = 1_000_000
requests_per_user = 20
avg_qps = dau * requests_per_user / 86_400
print(round(avg_qps * 3))
```

> [!WARNING]
> Averages hide peaks. Always size for the peak.

## Worked example

Assume 1 M DAU and 20 requests each: about **231 req/s** average, **~700 req/s** peak.

```mermaid
flowchart TD
  U["Users"] --> LB["Load balancer"]
  LB --> A1["App 1"]
  LB --> A2["App 2"]
  A1 --> DB[("Database")]
  A2 --> DB
```

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One server | Simple | Single point of failure | Prototype |
| Many servers | Availability | Coordination | Real traffic |

## Common mistakes

- Jumping to boxes: you design the wrong thing. Ask about requirements first.
- Ignoring peaks: the system falls over at launch. Multiply the average.

## In an interview

Expect a vague prompt. Ask clarifying questions first.

## Practice

1. Estimate peak QPS for 5 M DAU at 10 requests each.

> [!TIP]
> **Answer:** 5,000,000 × 10 / 86,400 ≈ 579 req/s average, about 1,700 req/s at a 3× peak.

2. Name the riskiest requirement for a payments API.

> [!TIP]
> **Answer:** Exactly-once charging. Everything else can degrade first.

## Recap

- Design is a loop.
- Size for the peak.
- Every choice is a trade-off.

## Further reading

- [Designing Data-Intensive Applications](https://dataintensive.net/) — the reference book on data systems.
