---
title: "Build a production-style URL shortener"
slug: "url-shortener-build"
level: "foundation"
afterLesson: "10-partitioning-and-sharding"
summary: "Build, measure and harden a small URL shortener: an API, a durable store, a cache, unique short codes, and a load test that proves your estimates."
estimatedHours: 12
status: "review"
---

## Brief

You are building the link service for a mid-sized product. Marketing creates short links, and millions of people click them. Reads outnumber writes by about 100 to 1 (an assumption to verify), redirects must be fast, and a short code must never point to the wrong URL.

The goal is not to clone a commercial product. It is to practise the whole loop from the first two modules on a system small enough to finish: write requirements, estimate, choose a data model and store, build it, measure it, and explain what would change at 10× the load.

Read first: the [URL shortener case study](../../case-studies/01-url-shortener/index.md), [API design](../../lessons/05-api-design/index.md), [Data modeling and database choice](../../lessons/06-data-modeling-and-database-choice/index.md) and [Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md).

## Requirements

Functional:

- `POST /links` creates a short link for a long URL and returns the code. An optional custom alias must be rejected if it is taken.
- `GET /{code}` redirects to the long URL. Unknown codes return 404. Expired links return 410.
- Links can have an expiry time. A link owner can disable a link.
- Creating a link is idempotent: a retried request with the same `Idempotency-Key` header returns the same code, not a second link.

Non-functional (targets for your own machine, state them in your write-up):

- Redirect p99 under 20 ms at your measured peak on one laptop-class machine, with the cache warm.
- No two live links share a code, even with concurrent creates.
- A restart loses no acknowledged link.
- Validate input: only `http` and `https` URLs, maximum length 2,048 characters, and a basic rate limit on creation per client.

Constraints:

- Any language and framework. Use a real database (PostgreSQL, MySQL or SQLite in WAL mode are all fine) and a real cache (Redis, Memcached, or an in-process LRU with a clear note on its limits).
- Everything starts with one command (`docker compose up` or a script).

## Milestones

1. **Requirements and estimates (2 h).** One page: functional and non-functional requirements, a read and write QPS estimate, storage for 5 years, and the cache size. Use [Lab 01](../../labs/01-estimation-calculator/README.md) and show the arithmetic.
2. **Code generation and data model (2 h).** Choose a code scheme (counter plus base62, random with collision check, or pre-allocated ranges) and justify it in an ADR. Define the table, its primary key and its indexes.
3. **API and persistence (3 h).** Implement create, redirect, expiry and disable, with idempotency keys and validation. Write tests for the uniqueness and idempotency rules, including a concurrent-create test.
4. **Cache and load test (3 h).** Add a read-through cache for redirects with a TTL and negative caching for unknown codes. Load test with a Zipf-like key distribution (any tool: k6, wrk, Locust, or a script). Report throughput, p50, p99 and cache hit ratio with and without the cache.
5. **Scale-out write-up (2 h).** Describe how the design changes at 10× and 100×: sharding key, cache tier, code generation across nodes, and the first bottleneck you would hit. Back each claim with your measurements or your estimate.

## Deliverables

- A repository with the service, tests and a one-command start.
- `DESIGN.md` (2–4 pages): requirements, estimates, data model, API, a diagram, and the scale-out section.
- At least two ADRs: code generation, and database choice or cache strategy.
- `RESULTS.md`: load-test setup (machine, tool, key distribution, duration), a results table, and two sentences on what the numbers mean.
- A 5-minute recorded or written walkthrough of one design trade-off you made.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Requirements and estimates | 15% | Measurable targets; arithmetic shown; assumptions named and checked against the load test | Targets present; some arithmetic | Vague goals; no numbers |
| Correctness | 25% | Uniqueness and idempotency proven by concurrent tests; correct status codes; expiry works | Main paths tested; edge cases partly covered | Duplicate codes possible or no tests |
| Data model and code generation | 15% | Scheme justified in an ADR with collision and enumeration risks discussed | Reasonable scheme, thin justification | Scheme unexplained or unsafe |
| Performance evidence | 20% | Load test with skewed keys; p50/p99 and hit ratio with and without cache; results explained | Load test with averages only | No measurement |
| Scale-out reasoning | 15% | Concrete sharding key, cache tier and bottleneck at 10× and 100×, tied to numbers | Generic scaling discussion | Missing |
| Communication | 10% | Clear diagram, short docs, a reader can run it in 5 minutes | Docs complete but long or unclear | Hard to run or follow |

## Stretch goals

- Click analytics through an asynchronous queue, so redirects never wait for analytics writes. Measure the redirect p99 before and after.
- Abuse controls: a blocklist check on create, and a way to disable a code fast across all cache nodes.
- Run two service instances behind a load balancer and show that idempotency still holds.
- Replace the single database with two shards and a routing function, and measure key movement when you add a third ([Lab 04](../../labs/04-consistent-hashing/README.md)).

## Hints

- A sequential counter in base62 gives short codes but makes them guessable. If links can be private, add randomness or use a keyed permutation of the counter.
- Enforce uniqueness in the database with a unique constraint. Application-level "check then insert" has a race under concurrency.
- Redirect status matters: 301 lets browsers cache the redirect, which saves load but means you cannot count every click or change the target. Many link services use 302 or 307 for that reason. Say which you chose and why.
- Cache misses for codes that do not exist are an easy attack: cache the "not found" result for a short time.
- Run the load test from a different process than the server, warm the cache first, and run each configuration at least three times.
