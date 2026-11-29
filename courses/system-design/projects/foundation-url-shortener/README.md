---
title: "Foundation project: URL shortener"
slug: foundation-url-shortener
order: 1
stage: A
summary: "Scope, estimate, design and build a small but honest URL shortener with a documented API, a schema with the right indexes, and a design document you can defend."
level: beginner
estimatedHours: 10
status: draft
prerequisites:
  - 02-requirements-and-quality-attributes
  - 03-back-of-the-envelope-estimation
  - 04-internet-fundamentals
  - 05-api-design
  - 06-data-models-and-transactions
  - 07-storage-engine-internals
lastReviewed: 2026-11-29
---

## Brief

A marketing team wants short links for campaigns: `sho.rt/Ab3xK9q` redirects to a long landing-page URL. Today they paste raw URLs into emails and printed posters, and the URLs break when they are wrapped.

You will do what a junior engineer on a small team does on their first real system:

1. Turn the request into explicit requirements.
2. Estimate the load.
3. Design the API and the data model.
4. Build a working single-node version.
5. Write it all down so a reviewer can challenge it.

This project uses everything from Stage A. Reuse your numbers from [Lab 01: capacity estimation](../../labs/01-capacity-estimation.md) and your indexing results from [Lab 03: indexes and query plans](../../labs/03-indexes-and-query-plans.md). Compare your design with the [URL shortener case study](../../case-studies/01-url-shortener.md) only *after* you finish milestone 3.

## Requirements

### Functional

- **F1** Create a short link from a long URL: `POST /api/links` with body `{ "url": "...", "customAlias"?: "...", "expiresAt"?: "..." }`. It returns the code and the short URL.
- **F2** Redirect: `GET /{code}` returns `301` or `302` (choose one and justify it) with a `Location` header. Unknown codes return `404`. Expired codes return `410`.
- **F3** Custom aliases: 4 to 32 characters from `[A-Za-z0-9_-]`, unique, and a list of reserved words (`api`, `admin`, `login`, ...) is rejected.
- **F4** Link metadata: `GET /api/links/{code}` returns the target, creation time, expiry and total click count.
- **F5** Validation: accept only `http` and `https` URLs of at most 2,048 characters. Reject URLs that point at the shortener itself (redirect loops).

### Non-functional (state a number for each)

- **N1** Redirect latency: p99 under 50 ms server-side on your machine, at the load you test.
- **N2** Availability target for redirects, written as an SLO (for example 99.9% per month), even though you run one node. Explain what would break it.
- **N3** Durability: a created link is never lost after `201 Created` is returned.
- **N4** Scale assumptions: use the lab 01 numbers (100 million new links per day, 100:1 read/write) for the *design*. Your *build* only has to demonstrate the single-node slice.
- **N5** Abuse: rate-limit link creation per client (for example 10 per minute per IP) and explain how you would block malicious target URLs.

### Constraints

- Any language and framework. SQLite or PostgreSQL for storage.
- No managed URL-shortening service.
- Everything runs locally with one command (for example `make run` or `docker compose up`).

## Deliverables

1. **Design document** of 4 to 8 pages, based on the [design doc template](../../templates/design-doc.md). Include:
   - Requirements (F and N lists above, refined in your own words) and explicit non-goals.
   - Estimates with formulas and units: QPS (average and peak), storage for 5 years, cache size, bandwidth and code length.
   - API specification: endpoints, request and response examples, status codes and errors.
   - Data model: tables, keys, indexes and why each index exists.
   - Code generation strategy: compare at least two (counter plus Base62, random with collision check, hash of the URL) and choose one.
   - A Mermaid architecture diagram for the 100-million-links-per-day design, followed by one sentence on what to notice.
   - The scaling path: what you would change at 10 times and at 100 times the load.
2. **One ADR** using the [ADR template](../../templates/adr.md), for your code generation choice or for `301` versus `302`.
3. **Working service** in a repository with a README that covers setup, run and test commands.
4. **Tests**: unit tests for validation and code generation, and at least one end-to-end test that creates a link and follows the redirect.
5. **Load test result**: a short script (Python with threads, `wrk`, `hey` or `k6`) that drives redirects for 60 s. Report requests/s and p50, p95 and p99 latency in a table.
6. **Query plan evidence**: `EXPLAIN` output that shows the redirect lookup uses an index or primary-key search, not a scan.

## Milestones

| # | Milestone | Output | Suggested time |
|---|---|---|---|
| 1 | Scope | Requirements, non-goals, open questions answered with assumptions | 1 h |
| 2 | Estimate | Estimate table with formulas, checked against the lab 01 calculator | 1 h |
| 3 | Design | API spec, schema, code strategy, diagram, ADR | 2.5 h |
| 4 | Build | Create, redirect, metadata and validation endpoints with tests | 3.5 h |
| 5 | Measure | Load test, `EXPLAIN` output, one improvement and a re-measurement | 1.5 h |
| 6 | Review | Finished design doc, plus a 5-minute self-review against the rubric | 0.5 h |

Review your milestone 3 output with a peer if you can. Ask them to attack your estimates and your choice of code strategy.

## Evaluation rubric

Score each criterion from 0 to 4, then multiply by the weight. 100 points in total. 70 or more is a pass. 85 or more is strong.

| Criterion | Weight | 0-1 (missing / weak) | 2 (adequate) | 3-4 (strong) |
|---|---|---|---|---|
| Requirements and non-goals | 3 | Vague features, no numbers | F and N lists, some numbers | Every N has a number and a reason; non-goals are explicit; open questions are resolved with stated assumptions |
| Estimation | 4 | Missing units or factor-of-10 errors | Correct QPS and storage | QPS, peak, storage, cache, bandwidth and code length with formulas and units; sensitivity to one key assumption |
| API design | 3 | Endpoints only | Request, response and status codes | Errors, validation, idempotency of create, `301` versus `302` justified, versioning considered |
| Data model and indexes | 3 | Table list only | Keys and indexes | Each index tied to a query; `EXPLAIN` evidence; uniqueness for aliases enforced in the DB |
| Working implementation | 5 | Does not run | Core endpoints work | All of F1-F5 work, tests pass, one-command setup |
| Measurement | 3 | No numbers | A load test result | p50, p95 and p99 reported; one bottleneck found, fixed and re-measured |
| Scaling and failure reasoning | 2 | None | Mentions caching or sharding | A concrete 10 times and 100 times plan; names what fails first and how it degrades |
| Communication | 2 | Hard to follow | Clear doc | Diagram with a "what to notice" sentence, ADR with alternatives and consequences, concise writing |

Total = sum of (score × weight). The maximum is `4 × 25 = 100`.

## Stretch goals

- Add a read-through in-process LRU cache for redirects. Measure the hit ratio and the p99 before and after, as in [Lab 04](../../labs/04-cache-aside-experiment.md).
- Record clicks asynchronously: write click events to an in-memory queue and batch them into the database every second. Explain what you lose on a crash.
- Add an analytics endpoint with clicks per day for the last 30 days, and design its index.
- Implement link expiry cleanup as a background job that never blocks redirects.
- Put the service behind a reverse proxy such as nginx or Caddy and compare latency with and without keep-alive.

## Hints

- Choose `302` if you need accurate click counts or the ability to change the target, because browsers cache `301` responses aggressively. Choose `301` if you want the fewest repeat requests. Say which matters more to the marketing team.
- A counter plus Base62 gives short, collision-free codes, but they are guessable and reveal your volume. Shuffling the counter (multiply by a large odd number modulo `62^7`) or adding a random suffix hides that.
- Random codes need a uniqueness check. With a unique index, retry the insert when you get a conflict, instead of reading first: read-then-write races.
- The redirect path should do one indexed lookup and nothing else synchronously. Push click counting off the hot path.
- Keep the estimate table and the build separate. You *design* for 115,000 reads/s and *demonstrate* a slice on a laptop. Say clearly which is which.
- Validate URLs with a real parser, not a regular expression. Normalize scheme and host to lowercase before you check for loops.
