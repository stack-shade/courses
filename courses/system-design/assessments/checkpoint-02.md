---
title: "Checkpoint 2: Building blocks and scaling"
slug: checkpoint-02
order: 2
stage: B
summary: "Test whether you can choose and size caches, load balancers, queues, partitions, media pipelines and security controls for a growing system."
status: draft
covers:
  - 08-caching
  - 09-traffic-management-and-load-balancing
  - 10-application-architecture-and-concurrency
  - 11-asynchronous-processing
  - 12-replication-and-partitioning
  - 13-search-media-and-object-storage
  - 14-security-fundamentals
lastReviewed: 2026-11-29
---

# Checkpoint 2: Building blocks and scaling

## How to use this checkpoint

This checkpoint covers Stage B, lessons 08 to 14. Take it after [lesson 14](../lessons/14-security-fundamentals.md) and the intermediate project.

- Set aside about 60 minutes. Do the first two parts closed-book, with a calculator.
- Commit to an answer before you open each `<details>` block.
- Give the design exercise 25 minutes. Draw the diagram first, then write the reasoning. Score it with the rubric.
- Use decimal units and state units on every number you write.
- Each explanation names the lesson to revisit if you got it wrong.

## Multiple choice

**1.** A service uses cache-aside. A user updates their display name. Which write sequence keeps stale data in the cache for the shortest time with the least risk?

- A. Update the cache, then update the database.
- B. Update the database, then delete the cache key.
- C. Update the database and never touch the cache; wait for the TTL.
- D. Delete the cache key, then wait 10 minutes, then update the database.

<details><summary>Answer</summary>

**B.** The database is the source of truth, so write it first. Deleting (not overwriting) the key means the next read repopulates from the new value. A can leave the cache holding a value that the database never accepted if the database write fails. C leaves stale data for the full TTL. A small race remains in B (a slow reader can write an old value back after the delete), which a short TTL or delayed second delete bounds. See [lesson 08](../lessons/08-caching.md).

</details>

**2.** A cache has a 90% hit ratio. A hit takes 1 ms. A miss costs the 1 ms cache lookup plus a 20 ms database query. What is the average read latency?

- A. 1.0 ms
- B. 2.9 ms
- C. 3.0 ms
- D. 20.0 ms

<details><summary>Answer</summary>

**C.** Average = 0.9 × 1 ms + 0.1 × (1 ms + 20 ms) = 0.9 ms + 2.1 ms = 3.0 ms. B forgets that a miss still pays for the cache lookup. Raising the hit ratio to 99% gives 0.99 × 1 + 0.01 × 21 = 1.2 ms, which shows why the last few percent of hit ratio matter. See [lesson 08](../lessons/08-caching.md).

</details>

**3.** A popular product page key expires. Within 50 ms, 4,000 requests miss and all query the database, which falls over. Which mitigation directly addresses this?

- A. Increase the TTL to 1 year.
- B. Request coalescing (single-flight) or a lock so one request recomputes the value while others wait or serve the stale copy, plus jittered TTLs.
- C. Remove the cache.
- D. Add more application servers.

<details><summary>Answer</summary>

**B.** This is a cache stampede (thundering herd). Coalescing lets one miss reload the key. Serving stale-while-revalidate keeps latency low, and TTL jitter stops many keys from expiring at once. A trades the stampede for stale data and memory pressure. D makes it worse, because more servers send more concurrent misses. See [lesson 08](../lessons/08-caching.md).

</details>

**4.** You need to route `/api/*` to one pool and `/static/*` to another, and terminate TLS at the edge. Which load balancer type is required?

- A. Layer 4 (TCP/UDP)
- B. Layer 7 (HTTP-aware)
- C. DNS round robin only
- D. None; clients must choose the pool.

<details><summary>Answer</summary>

**B.** Path-based routing requires reading the HTTP request, which only an L7 proxy does. An L4 balancer forwards connections by IP and port without seeing paths. L7 costs more CPU per request but gives routing, header rewriting, retries and per-request metrics. See [lesson 09](../lessons/09-traffic-management-and-load-balancing.md).

</details>

**5.** Servers handle WebSocket connections that last hours. Some servers have 3 times more open connections than others under round robin. Which balancing policy helps most?

- A. Round robin with more servers
- B. Least connections (or least outstanding requests)
- C. Random with a fixed seed
- D. Sticky sessions based on client IP

<details><summary>Answer</summary>

**B.** Round robin balances new connections, not current load. With long-lived connections, servers that joined or restarted at different times end up uneven. Least connections sends each new connection to the server with the fewest open ones. D can make imbalance worse when many clients share a NAT address. See [lesson 09](../lessons/09-traffic-management-and-load-balancing.md).

</details>

**6.** Why are stateless application servers easier to scale horizontally?

- A. They do not need a database.
- B. Any instance can handle any request because session and user state live in a shared store or a signed token, so instances can be added, removed or replaced freely.
- C. They use less memory per request.
- D. They never crash.

<details><summary>Answer</summary>

**B.** When no request depends on memory in a particular instance, the load balancer can send traffic anywhere and the autoscaler can kill instances without losing user state. The state still exists, but it moves to a database, cache or token. See [lesson 10](../lessons/10-application-architecture-and-concurrency.md).

</details>

**7.** A queue provides at-least-once delivery. What must the consumer do to avoid sending a customer two identical emails?

- A. Nothing; at-least-once means exactly once.
- B. Make processing idempotent, for example by recording processed message IDs (or a business key) and skipping duplicates.
- C. Acknowledge the message before processing it.
- D. Turn off retries.

<details><summary>Answer</summary>

**B.** At-least-once means a message can be redelivered, for example when a worker crashes after sending but before acknowledging. A deduplication record or a naturally idempotent operation makes redelivery harmless. C turns the system into at-most-once and loses messages on crash. See [lesson 11](../lessons/11-asynchronous-processing.md).

</details>

**8.** A cluster uses consistent hashing with many virtual nodes. You grow it from 9 to 10 nodes. Roughly what fraction of keys move?

- A. About 10%
- B. About 50%
- C. About 90%
- D. 100%

<details><summary>Answer</summary>

**A.** With consistent hashing, the new node takes about 1/N of the key space, here 1/10, from its neighbours. With naive `hash(key) mod N`, changing N from 9 to 10 remaps about 90% of keys, which is why mod-N sharding makes resizing painful. See [lesson 12](../lessons/12-replication-and-partitioning.md).

</details>

**9.** A user edits their profile, refreshes, and sees the old version. Writes go to a leader and reads go to asynchronous replicas. Which fix gives read-your-writes consistency with the least cost?

- A. Make every replica synchronous.
- B. Route that user's reads to the leader for a short window after they write (or until replicas pass the write's log position).
- C. Disable replicas.
- D. Increase the cache TTL.

<details><summary>Answer</summary>

**B.** The anomaly comes from replication lag. Sending only the writer's recent reads to the leader, or to a replica that has applied at least that log position, fixes it for that user without slowing every write. A makes all writes wait for the slowest replica. C removes read scaling. See [lesson 12](../lessons/12-replication-and-partitioning.md).

</details>

**10.** A single-page app needs to let users sign in with an external identity provider. Which OAuth 2.0 flow is the current recommendation?

- A. Implicit flow, returning the access token in the URL fragment
- B. Authorization code flow with PKCE
- C. Resource owner password credentials flow
- D. Client credentials flow

<details><summary>Answer</summary>

**B.** The OAuth 2.0 Security Best Current Practice (RFC 9700) recommends authorization code with PKCE for public clients such as SPAs and mobile apps. The implicit flow exposes tokens in URLs and history. The password flow hands the user's password to the client. Client credentials is for machine-to-machine calls with no user. Add OpenID Connect when you need the user's identity, not just access. See [lesson 14](../lessons/14-security-fundamentals.md).

</details>

## Short answer

**1.** A service receives 2,000 requests/s at peak, and each request spends 50 ms in the service on average. How many requests are in flight at once? If each instance can run 32 requests concurrently and you want to stay at or below 70% of that, how many instances do you need?

<details><summary>Answer</summary>

Little's law: in-flight = arrival rate × time in system = 2,000 requests/s × 0.050 s = 100 requests. Usable concurrency per instance = 32 × 0.7 = 22.4. Instances = 100 ÷ 22.4 ≈ 4.5, so round up to 5. Add one for failure tolerance (N+1) to get 6. A strong answer notes that latency rises when a dependency slows down: if the time in system doubles to 100 ms, in-flight doubles to 200 and you need 9 instances plus spare. See [lesson 10](../lessons/10-application-architecture-and-concurrency.md).

</details>

**2.** A worker pool processes 500 messages/s. Each message takes 200 ms of worker time. How many concurrent workers do you need at 70% target utilization? What happens if the arrival rate exceeds capacity for an hour?

<details><summary>Answer</summary>

Busy workers needed = 500 messages/s × 0.2 s = 100. At 70% utilization, 100 ÷ 0.7 ≈ 143 workers. If arrivals exceed capacity, the queue grows by the difference each second. For example, 600 messages/s arriving against 500 messages/s of processing adds 100 × 3,600 = 360,000 messages of backlog in an hour, which takes 360,000 ÷ (capacity − arrival rate) seconds to drain once load falls. The queue absorbs the burst instead of dropping requests, but latency for queued work rises, so you alert on queue age and autoscale on it. See [lesson 11](../lessons/11-asynchronous-processing.md).

</details>

**3.** Explain what a dead-letter queue is and give one rule for operating it.

<details><summary>Answer</summary>

A dead-letter queue (DLQ) is where a message goes after it fails processing a set number of times, for example 5 attempts with backoff. It stops one bad message (a "poison pill") from blocking the queue or consuming retries forever. Operating rules: alert when the DLQ is non-empty or growing; keep the failure reason and attempt count with each message; and have a tested way to replay messages after a fix. A DLQ with no owner and no alert is a silent data-loss bin. See [lesson 11](../lessons/11-asynchronous-processing.md).

</details>

**4.** A video app lets users upload files up to 2 GB. Why should uploads go directly to object storage with a pre-signed URL rather than through your API servers?

<details><summary>Answer</summary>

Streaming 2 GB through an API server ties up a connection and memory for minutes, and the upload fails if that one instance restarts. The API server instead authenticates the user, then issues a pre-signed URL that is short-lived (for example 15 minutes) and limited to one object key, size and content type. The client uploads straight to object storage, ideally in multipart chunks that can resume. Storage emits an event when the upload completes, which starts the processing pipeline. Your servers then handle small control requests only, and object storage handles bandwidth and durability. See [lesson 13](../lessons/13-search-media-and-object-storage.md).

</details>

**5.** What is the difference between authentication and authorization? Give an example of a bug that confuses them.

<details><summary>Answer</summary>

Authentication establishes who the caller is (for example, a valid session or signed token for user 42). Authorization decides whether that caller may do this action on this resource. A classic bug is an insecure direct object reference: `GET /invoices/9001` checks that the user is logged in but not that invoice 9001 belongs to them, so any authenticated user can read any invoice. The fix is an ownership or policy check on every resource access, enforced on the server. See [lesson 14](../lessons/14-security-fundamentals.md).

</details>

## Design exercise

**Prompt: listing photos for a second-hand marketplace.** Sellers upload up to 10 photos per listing from a phone. Each original is about 4 MB. The system must produce three resized variants (thumbnail, medium and large) and strip location metadata. Buyers browse listings worldwide. Plan for 300,000 new listings per day with 6 photos each on average, and 50 million photo views per day.

In 25 minutes, produce:

1. A diagram of the upload, processing and delivery paths.
2. Estimates of daily upload volume, daily storage growth and peak processing rate.
3. Your choice of queue or stream for processing, with delivery semantics and retry plan.
4. A caching and CDN plan for views.
5. Three security or abuse controls.

<details><summary>Answer</summary>

**Model outline.**

*Paths.* Client asks the API for upload URLs. The API checks auth and quotas and returns pre-signed URLs for `originals/{listing}/{photo}`. The client uploads directly to object storage. A storage "object created" event goes onto a queue. Workers download the original, strip EXIF data, create 3 variants, write them to `variants/...` and mark the photo ready in the database. Buyers load variants through a CDN whose origin is the variants bucket.

```mermaid
flowchart LR
  C[Phone app] -->|1 request upload URL| API
  API -->|2 pre-signed URL| C
  C -->|3 PUT original| OS[(Object storage)]
  OS -->|4 object created| Q[[Queue]]
  Q --> W[Resize workers]
  W -->|5 variants| OS
  W -->|6 mark ready| DB[(Listings DB)]
  B[Buyer] --> CDN --> OS
```

The upload path never passes photo bytes through the API, and processing is decoupled by the queue.

*Estimates.* Photos = 300,000 × 6 = 1.8 million/day. Upload volume = 1.8 million × 4 MB = 7.2 TB/day. Variants add roughly 0.5 MB per photo in total ≈ 0.9 TB/day, so storage grows about 8.1 TB/day before replication (about 3 PB/year, which argues for moving originals to a colder tier after processing). Average processing = 1.8 million ÷ 86,400 s ≈ 21 photos/s; peak at 3× ≈ 63 photos/s. At 1 s of CPU per photo and 70% utilization, about 90 worker cores at peak.

*Queue.* A work queue with at-least-once delivery fits: each job is independent and ordering does not matter. Make the job idempotent: variant keys are deterministic, so reprocessing overwrites identical files. Retry up to 5 times with exponential backoff and jitter, then send to a DLQ with an alert.

*Views.* 50 million views/day ≈ 579/s average. Variants are immutable, so use content-addressed or versioned URLs with long cache lifetimes (`Cache-Control: public, max-age=31536000, immutable`). Expect a CDN hit ratio above 95%, so the origin sees under 30 requests/s.

*Security and abuse.* Pre-signed URLs limited by size, content type and a 15-minute expiry; server-side validation that the file really is an image (decode it, do not trust the extension); EXIF and GPS stripping before any public variant exists; per-user upload rate limits; optional content moderation before a listing goes live. Originals stay private.

**Rubric (15 points).**

| Criterion | Points | Full marks look like |
|---|---|---|
| Paths and diagram | 4 | Direct-to-storage upload, event-driven processing, CDN delivery; no bytes through API |
| Estimates | 3 | Upload TB/day, storage growth and peak photos/s with units; notices storage dominates cost |
| Queue design | 3 | At-least-once with idempotent jobs, bounded retries with backoff, DLQ with alert |
| Caching | 2 | Immutable versioned URLs, long TTLs, origin load estimate |
| Security | 3 | Three concrete, relevant controls including metadata stripping and upload limits |

</details>

## Scoring guide

| Part | Questions | Points each | Total |
|---|---|---|---|
| Multiple choice | 10 | 1 | 10 |
| Short answer | 5 | 3 | 15 |
| Design exercise | 1 | 15 | 15 |
| **Total** | | | **40** |

Short answers: 3 points for correct working and mechanism, 2 for a correct result with a gap in reasoning, 1 for a partly correct idea, 0 otherwise.

- **34 to 40:** ready for Stage C. Start [lesson 15](../lessons/15-partial-failure-timeouts-and-retries.md).
- **26 to 33:** pass. Review the lessons linked from your missed questions.
- **Below 26:** revisit [lesson 08](../lessons/08-caching.md), [lesson 11](../lessons/11-asynchronous-processing.md) and [lesson 12](../lessons/12-replication-and-partitioning.md), then retake.
