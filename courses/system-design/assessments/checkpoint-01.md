---
title: "Checkpoint 1: Foundations"
slug: checkpoint-01
order: 1
stage: A
summary: "Test whether you can turn a prompt into requirements and estimates, reason about the network path, design a clean API and choose a data model and index."
status: draft
covers:
  - 01-what-is-system-design
  - 02-requirements-and-quality-attributes
  - 03-back-of-the-envelope-estimation
  - 04-internet-fundamentals
  - 05-api-design
  - 06-data-models-and-transactions
  - 07-storage-engine-internals
lastReviewed: 2026-11-29
---

# Checkpoint 1: Foundations

## How to use this checkpoint

This checkpoint covers Stage A, lessons 01 to 07. Take it after you finish [lesson 07](../lessons/07-storage-engine-internals.md) and the foundation project.

- Set aside about 60 minutes. Do the multiple-choice and short-answer parts closed-book. Use a calculator for estimates.
- Write your answer down before you open a `<details>` block. You learn more from checking a committed answer than from reading one.
- For the design exercise, use paper or a whiteboard tool and give yourself 25 minutes. Then compare your answer with the model outline and score it with the rubric.
- Use decimal units (1 GB = 10^9 bytes) and 86,400 seconds per day unless a question says otherwise.
- If you score below the pass mark in one area, the explanation for each answer names the lesson to revisit.

## Multiple choice

Choose one answer for each question.

**1.** A service handles 50 million requests per day. Traffic at the daily peak is about 3 times the average. What is the approximate peak load?

- A. About 580 requests per second
- B. About 1,700 requests per second
- C. About 5,800 requests per second
- D. About 35,000 requests per second

<details><summary>Answer</summary>

**B.** Average QPS = 50,000,000 ÷ 86,400 s ≈ 579 requests/s. Peak = 579 × 3 ≈ 1,736 requests/s. Option A is the average, not the peak. Options C and D come from dividing by the wrong number of seconds. See [lesson 03](../lessons/03-back-of-the-envelope-estimation.md).

</details>

**2.** Which statement is a non-functional requirement?

- A. Users can upload a profile photo.
- B. An admin can suspend a user account.
- C. 99% of profile page loads complete in under 300 ms.
- D. Users can follow other users.

<details><summary>Answer</summary>

**C.** It describes a quality of the system (latency at a percentile), not a behaviour. A, B and D describe what the system does, so they are functional requirements. Good non-functional requirements are measurable, like this one: a percentile, a threshold and a unit. See [lesson 02](../lessons/02-requirements-and-quality-attributes.md).

</details>

**3.** You draw a box around "the checkout service" and list what crosses its boundary. What is the main reason to do this early in a design?

- A. It decides which programming language to use.
- B. It makes interfaces, dependencies and ownership explicit, so you can reason about each part on its own.
- C. It guarantees the service will scale horizontally.
- D. It removes the need for a database.

<details><summary>Answer</summary>

**B.** A boundary turns a tangle of features into parts with explicit inputs, outputs and owners. That lets you estimate, test and change each part independently. A boundary says nothing about language, scaling or storage choices by itself. See [lesson 01](../lessons/01-what-is-system-design.md).

</details>

**4.** A team changes the IP address behind `api.example.com`. Some clients still reach the old address for an hour. What is the most likely cause?

- A. TCP keeps the old IP in its congestion window.
- B. Resolvers and clients cached the old DNS record until its TTL expired.
- C. TLS certificates pin the old IP address.
- D. HTTP/2 multiplexing forces clients to reuse the old address forever.

<details><summary>Answer</summary>

**B.** DNS answers are cached by recursive resolvers, operating systems and sometimes applications for up to the record's TTL. With a 3,600 s TTL, a change can take an hour to reach everyone. The standard practice is to lower the TTL well before a planned change. Certificates bind names, not IPs. An already open connection may stay on the old IP, but not "forever". See [lesson 04](../lessons/04-internet-fundamentals.md).

</details>

**5.** Which transport does HTTP/3 run on?

- A. TCP with TLS 1.2
- B. QUIC, which runs over UDP and integrates TLS 1.3
- C. Raw IP without a transport layer
- D. SCTP

<details><summary>Answer</summary>

**B.** HTTP/3 maps HTTP semantics onto QUIC (RFC 9000, RFC 9114). QUIC runs over UDP, builds TLS 1.3 into its handshake and gives each stream independent loss recovery. That removes TCP's head-of-line blocking across streams. See [lesson 04](../lessons/04-internet-fundamentals.md).

</details>

**6.** A mobile client sends `POST /payments`. The response times out, and the client retries. How do you stop the customer from being charged twice?

- A. Change the method to `GET` so it is safe.
- B. Require an `Idempotency-Key` header. The server stores the key with the result and returns the stored result for a repeated key.
- C. Tell the client never to retry.
- D. Return HTTP 500 on every second request.

<details><summary>Answer</summary>

**B.** `POST` is not idempotent by default. An idempotency key lets the server detect a retry of the same logical operation and replay the first outcome instead of performing it again. The key needs a retention window (for example 24 hours) and must be scoped per client. A is wrong because `GET` must not have side effects. C is unrealistic: networks fail and clients must retry. See [lesson 05](../lessons/05-api-design.md).

</details>

**7.** A feed endpoint uses `?offset=100000&limit=20`. Pages get slower the deeper users scroll, and items are skipped when new posts arrive. What is the better design?

- A. Raise the limit to 1,000.
- B. Cursor (keyset) pagination: return an opaque cursor encoding the last seen sort key, and query `WHERE (created_at, id) < (cursor values) ORDER BY created_at DESC, id DESC LIMIT 20`.
- C. Cache every offset in the CDN.
- D. Sort the results randomly.

<details><summary>Answer</summary>

**B.** With offset pagination the database still walks past 100,000 rows before returning 20, and inserts shift every later offset. A keyset cursor seeks straight to the position through an index, so cost stays roughly constant. It is also stable when new rows arrive at the top. The tie-breaker `id` makes the order total. See [lesson 05](../lessons/05-api-design.md).

</details>

**8.** Two doctors are on call. Each runs "if at least two doctors are on call, take myself off call" in its own transaction at the same moment. Both succeed, and nobody is on call. Which anomaly is this, and which isolation level prevents it?

- A. Dirty read; prevented by Read Committed.
- B. Write skew; prevented by Serializable.
- C. Lost update; prevented by Read Uncommitted.
- D. Phantom read; prevented by turning off indexes.

<details><summary>Answer</summary>

**B.** Each transaction reads the same snapshot, sees two doctors and updates a different row. No row is written twice, so snapshot isolation (often called Repeatable Read) does not catch it. Serializable isolation, or an explicit lock such as `SELECT ... FOR UPDATE` on the rows read, prevents it. See [lesson 06](../lessons/06-data-models-and-transactions.md).

</details>

**9.** A metrics service ingests 200,000 small writes per second and reads mostly recent data. Which storage engine design usually fits best?

- A. A B-tree that updates pages in place on every write
- B. An LSM tree: writes go to a write-ahead log and an in-memory table, which are flushed as sorted immutable files and compacted in the background
- C. A single unindexed text file
- D. An in-memory hash map with no persistence

<details><summary>Answer</summary>

**B.** LSM trees turn random writes into sequential appends and batch flushes, which gives high write throughput. The costs are read amplification (several files may be checked, mitigated by Bloom filters) and compaction work. B-trees are strong for read-heavy and range workloads but do more random I/O per write. D loses data on a crash. See [lesson 07](../lessons/07-storage-engine-internals.md).

</details>

**10.** A table has a composite index on `(customer_id, created_at)`. Which query can use the index efficiently for both filtering and ordering?

- A. `WHERE created_at > '2026-01-01'`
- B. `WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 10`
- C. `WHERE LOWER(customer_id::text) = '42'`
- D. `ORDER BY created_at` with no filter

<details><summary>Answer</summary>

**B.** A composite index is sorted by its first column, then by the second inside each first-column value. An equality filter on the leading column followed by an order on the second column is a direct range scan. A and D skip the leading column, so the index cannot seek. C wraps the column in a function, which defeats a plain index. See [lesson 07](../lessons/07-storage-engine-internals.md).

</details>

## Short answer

Answer each in 3 to 6 sentences. Show your working for numeric questions.

**1.** A link service expects 100 million new links per month. Each stored record is about 500 bytes including indexes. You keep data for 5 years and store 3 replicas. Estimate the total storage.

<details><summary>Answer</summary>

Records = 100,000,000 links/month × 12 months × 5 years = 6 × 10^9 records. Logical size = 6 × 10^9 × 500 B = 3 × 10^12 B = 3 TB. With 3 replicas, physical storage = 9 TB. A good answer also adds headroom (for example 30% to 50% free space for compaction and growth), so plan for about 12 to 14 TB. It also states that the write rate is 100,000,000 ÷ (30 × 86,400 s) ≈ 39 writes/s on average, which is small. The point is to show units at every step and to separate logical size from physical size. See [lesson 03](../lessons/03-back-of-the-envelope-estimation.md).

</details>

**2.** A client is 50 ms round-trip time (RTT) from a server. Estimate the time to the first response byte for a brand-new HTTPS request over TCP with TLS 1.3, and over HTTP/3. Ignore DNS and server processing time.

<details><summary>Answer</summary>

TCP needs 1 RTT for its handshake. TLS 1.3 needs 1 more RTT for a full handshake. The HTTP request and response take 1 more RTT. Total ≈ 3 RTT = 150 ms. QUIC combines the transport and TLS 1.3 handshake into 1 RTT, then the request takes 1 RTT, so ≈ 2 RTT = 100 ms. With session resumption and 0-RTT data, QUIC can send the request in the first flight (about 1 RTT = 50 ms), at the cost of replay risk for non-idempotent requests. This is why connection reuse and edge termination (CDNs) matter so much for latency. See [lesson 04](../lessons/04-internet-fundamentals.md).

</details>

**3.** Explain when you would denormalize a relational schema, and what it costs you.

<details><summary>Answer</summary>

Denormalize when a hot read path needs data from several tables and the joins are too slow or too costly at your read volume. Examples are storing `author_name` on a post, or keeping a `comment_count` counter. The cost is that the same fact now lives in several places. Every write must update all copies, often in one transaction or through an asynchronous process, or readers will see stale or inconsistent values. Start normalized, measure the slow query, and denormalize the specific field with a clear owner and update path. See [lesson 06](../lessons/06-data-models-and-transactions.md).

</details>

**4.** Your API must tell clients they are sending requests too fast. Which status code and headers would you return, and how should a well-behaved client react?

<details><summary>Answer</summary>

Return `429 Too Many Requests` with a `Retry-After` header (seconds or an HTTP date). Optionally include rate-limit headers that say the limit, the remaining quota and the reset time. The body should follow your standard error format, for example `{"error": {"code": "rate_limited", "message": "..."}}`. A well-behaved client waits at least `Retry-After`, then retries with exponential backoff and jitter. It must not retry immediately in a tight loop. Do not use 503 for this, because 503 means the server is unavailable, not that this client is over quota. See [lesson 05](../lessons/05-api-design.md).

</details>

**5.** What does a write-ahead log (WAL) guarantee, and what does `fsync` have to do with it?

<details><summary>Answer</summary>

A WAL records each change in an append-only log before the change is applied to the main data structures. After a crash, the database replays the log to recover committed changes and discards incomplete ones, so committed transactions are durable. The guarantee holds only if the log record actually reaches stable storage before the commit is acknowledged. `fsync` (or an equivalent flush) forces the operating system to write its buffered data to disk. Many databases group commits so one `fsync` covers several transactions, which trades a little latency for throughput. See [lesson 07](../lessons/07-storage-engine-internals.md).

</details>

## Design exercise

**Prompt: an event RSVP service.** Organisers create events. Guests open a public link and RSVP "yes", "no" or "maybe" with a name and email. Organisers see the guest list and counts. Plan for 2 million events created per month, an average of 40 RSVPs per event, and an event page that is viewed 20 times per RSVP. Popular events can receive 5,000 RSVPs in the first 10 minutes after a link is shared.

Produce, in 25 minutes:

1. Three functional and three non-functional requirements, each NFR measurable.
2. Estimates: average and peak write QPS, average read QPS and 3-year storage.
3. An API with 3 to 5 endpoints, including pagination and idempotency where needed.
4. A relational data model with keys, constraints and the indexes your queries need.
5. One sentence on which consistency guarantee the guest count needs and why.

<details><summary>Answer</summary>

**Model outline.**

*Requirements.* Functional: create and edit an event; RSVP or change an RSVP from a public link; list guests and counts for the organiser. Non-functional: event page p99 under 300 ms; RSVP writes 99.9% successful per month; a guest cannot create two RSVPs for one event (one per email); organiser data visible only to the organiser.

*Estimates.* RSVPs = 2,000,000 × 40 = 80,000,000 per month ≈ 80,000,000 ÷ 2,592,000 s ≈ 31 writes/s average. Burst on one popular event: 5,000 ÷ 600 s ≈ 8.3 writes/s, on a single event row, so the concern is contention on one key, not total volume. Global peak with 3× factor ≈ 93 writes/s. Page views = 80,000,000 × 20 = 1.6 × 10^9 per month ≈ 617 reads/s average, about 1,850 reads/s peak at 3×. Storage: 80,000,000 RSVPs × about 300 B ≈ 24 GB/month; 3 years ≈ 864 GB, plus events (72 million × about 1 KB ≈ 72 GB). About 1 TB logical, 3 TB with 3 replicas.

*API.*
- `POST /events` with `Idempotency-Key` returns `201` and the event with a public `slug`.
- `GET /events/{slug}` returns public details and counts (cacheable for a few seconds).
- `PUT /events/{slug}/rsvps/{email_hash}` with `{status, name}`: `PUT` is naturally idempotent and makes "change my RSVP" an overwrite.
- `GET /events/{id}/rsvps?cursor=...&limit=50` for the organiser only, keyset paginated.

*Data model.* `events(id PK, slug UNIQUE, organiser_id FK, title, starts_at, created_at)`; `rsvps(event_id FK, email_normalized, name, status CHECK IN ('yes','no','maybe'), updated_at, PRIMARY KEY (event_id, email_normalized))`. The composite primary key enforces one RSVP per email and serves the guest list query. Add an index on `events(organiser_id, created_at)` for the organiser dashboard. Counts can be computed with `GROUP BY status` at this scale, or kept in an `event_counts` row updated in the same transaction if the hot event becomes a problem.

*Consistency.* A guest must see their own RSVP after submitting (read-your-writes). The public count can be a few seconds stale, which allows caching the event page.

**Rubric (15 points).**

| Criterion | Points | Full marks look like |
|---|---|---|
| Requirements | 3 | Functional and non-functional separated; every NFR has a number and unit |
| Estimates | 4 | Correct order of magnitude for QPS and storage; units shown; notices the single-event hot spot |
| API | 3 | Correct methods and status codes; idempotency on creation; cursor pagination |
| Data model | 4 | Keys and uniqueness constraint enforce the rules; indexes match the listed queries |
| Consistency statement | 1 | Names a specific guarantee and justifies it from user impact |

</details>

## Scoring guide

| Part | Questions | Points each | Total |
|---|---|---|---|
| Multiple choice | 10 | 1 | 10 |
| Short answer | 5 | 3 | 15 |
| Design exercise | 1 | 15 | 15 |
| **Total** | | | **40** |

Short answers: 3 points for a correct, complete answer with units or a clear mechanism; 2 for correct but missing a key step; 1 for partially correct; 0 otherwise.

- **34 to 40:** ready for Stage B. Start [lesson 08](../lessons/08-caching.md).
- **26 to 33:** pass. Re-read the lessons behind any question you missed before moving on.
- **Below 26:** revisit [lesson 03](../lessons/03-back-of-the-envelope-estimation.md) and [lesson 06](../lessons/06-data-models-and-transactions.md) first, redo the foundation project, then retake this checkpoint.

A low design-exercise score with good multiple-choice results usually means you know the facts but have not practised combining them. Do one more case study end to end before retaking.
