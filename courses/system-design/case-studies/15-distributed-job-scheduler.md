---
title: "Distributed Job Scheduler"
slug: 15-distributed-job-scheduler
order: 15
summary: "Design a multi-tenant scheduler that fires 10 million cron schedules and 100 million delayed jobs per day on time, shards ownership with leases, and gives exactly-once-ish execution through fencing and idempotency."
level: advanced
estimatedMinutes: 75
status: draft
prerequisites: [11-asynchronous-processing, 12-replication-and-partitioning, 15-partial-failure-timeouts-and-retries, 17-consensus-and-coordination]
tags: [scheduling, cron, leases, fencing, idempotency, sharding, timing-wheel]
lastReviewed: 2026-11-29
---

## Problem

Every product eventually needs "run this later" and "run this every day at 09:00": sending reminder emails, expiring holds, generating monthly invoices, retrying failed webhooks, refreshing caches, rotating keys. Teams start with a cron line on one server. Then the server dies on the night invoices should run, or two copies of the server both run the job, or the job takes longer than its interval and piles up.

This case study designs a shared, multi-tenant **job scheduler** service. It stores job definitions, decides when each one is due, hands executions to workers, and tracks their outcome. The hard parts are: firing millions of jobs on time when many of them want the same second (top of the hour), making sure each scheduled occurrence runs **once** even though machines fail and networks retry, and spreading ownership of schedules across nodes without a single point of failure.

## Requirements

### Functional

1. Create, update, pause, resume and delete recurring jobs defined by a cron expression and an IANA timezone.
2. Create one-off delayed jobs with a `runAt` timestamp (seconds to a year in the future).
3. A job's target is a queue topic (workers pull) or an HTTPS endpoint (the scheduler pushes).
4. Per-job policies: concurrency (`allow`, `forbid`, `replace`), misfire handling (`skip`, `run_once`, `catch_up` with a limit), retries with backoff, timeout, and an optional jitter window.
5. Execution history with status, attempts, durations and output summary.
6. Per-tenant quotas on jobs and on dispatch rate.

### Non-functional

1. Timeliness: 99% of executions dispatched within 2 s of their scheduled time; 99.9% within 10 s.
2. Each scheduled occurrence is dispatched at least once and recorded as completed at most once; side effects are idempotent so the visible effect is exactly once.
3. Availability 99.99% for dispatching; the API for managing jobs can be slightly lower (99.9%).
4. Durability: an accepted job definition or delayed job is never lost.
5. Horizontal scalability: adding scheduler nodes increases capacity without manual re-partitioning.

## Assumptions and estimates

1. 10 million recurring job definitions; on average each fires once per hour.
2. 100 million one-off delayed jobs created per day, with an average delay of 6 hours.
3. 30% of hourly recurring jobs are scheduled at minute 0 (people like round times).
4. An execution runs for 30 seconds on average on a worker.
5. Workers heartbeat every 10 seconds while running.
6. A job definition is about 1 KB; a pending delayed job about 500 bytes; an execution record about 500 bytes.
7. Execution history retained 30 days; replication factor 3.

**Fire rate**

- Recurring fires per day = `10,000,000 × 24 = 240,000,000`.
- Total fires = `240,000,000 + 100,000,000 = 340,000,000/day`; average = `340,000,000 ÷ 86,400 ≈ 3,935 fires/s`.
- Top-of-hour spike: `10,000,000 × 0.30 = 3,000,000` jobs due at `HH:00:00`. Dispatched in 1 second, that is 3,000,000 fires/s, 760x the average. Spread across the first 60 seconds via jitter windows, it is `3,000,000 ÷ 60 = 50,000 fires/s`. This single number drives the architecture.

**Concurrency (Little's law)**

- Running executions on average = `3,935/s × 30 s ≈ 118,000`. After the hourly spike, up to about `3,000,000 × 30 s ÷ 60 s = 1,500,000` concurrently if worker capacity allows; in practice tenant worker pools queue them.
- Heartbeats = `118,000 ÷ 10 s ≈ 11,800 writes/s` average.

**Storage**

- Definitions: `10,000,000 × 1 KB = 10 GB`.
- Pending delayed jobs: `100,000,000/day × 0.25 day = 25,000,000` pending at any time; `25,000,000 × 500 B = 12.5 GB`.
- Execution history: `340,000,000 × 500 B = 170 GB/day`; 30 days `5.1 TB`; replicated `15.3 TB`.
- The live scheduling state (definitions plus pending) is only about 22.5 GB, small enough to index entirely, but the write rate (creates, fires, heartbeats, completions) is roughly `3,935 × 3 + 11,800 ≈ 23,600 writes/s` average and far more at the top of the hour.

**Bandwidth**: dispatch messages of 1 KB at the spike: `50,000 × 1 KB = 50 MB/s`; modest.

## API

See [API design](../lessons/05-api-design.md). All creates accept an `Idempotency-Key`.

```http
POST /v1/jobs
Idempotency-Key: 41f0c7c2-2d8a-4a8e-9a1b-7c6d5e4f3a2b
Authorization: Bearer <tenant token>
{"name": "daily-invoices", "schedule": "0 9 * * *", "timezone": "Asia/Kolkata",
 "target": {"type": "queue", "topic": "billing.invoices"},
 "payload": {"run": "generate"},
 "concurrencyPolicy": "forbid", "misfirePolicy": "run_once",
 "retry": {"maxAttempts": 5, "backoff": "exponential", "initialSeconds": 30},
 "timeoutSeconds": 1800, "jitterSeconds": 0}

201 Created
{"jobId": "job_8KQ", "nextFireAt": "2026-11-30T03:30:00Z", "state": "active"}
```

```http
POST /v1/tasks
Idempotency-Key: expire-hold-hd_4471
{"runAt": "2026-11-29T10:08:00Z", "target": {"type": "http", "url": "https://tickets.internal/holds/hd_4471/expire", "method": "POST"},
 "payload": {}, "retry": {"maxAttempts": 3}}

201 Created {"taskId": "tsk_2zP", "runAt": "2026-11-29T10:08:00Z"}
```

```http
POST /v1/jobs/job_8KQ:pause                     -> 200 {"state": "paused"}
GET  /v1/jobs/job_8KQ/executions?limit=20       -> 200 {"items": [{"executionId": "ex_91", "scheduledFor": "...", "state": "succeeded", "attempts": 1, "durationMs": 48211}]}
```

Workers pulling from a queue target receive a dispatch message and manage their execution lease:

```json
{"executionId": "ex_91", "jobId": "job_8KQ", "scheduledFor": "2026-11-30T03:30:00Z",
 "attempt": 1, "fencingToken": 1, "idempotencyKey": "job_8KQ:2026-11-30T03:30:00Z",
 "leaseExpiresAt": "2026-11-30T03:31:00Z", "payload": {"run": "generate"}}
```

```http
POST /v1/executions/ex_91/heartbeat
{"fencingToken": 1}
200 OK {"leaseExpiresAt": "2026-11-30T03:31:10Z"}
409 Conflict {"error": "lease_lost", "currentFencingToken": 2}

POST /v1/executions/ex_91/complete
{"fencingToken": 1, "status": "succeeded", "summary": {"invoices": 18234}}
200 OK
```

For HTTP targets the scheduler sends `POST` with headers `Idempotency-Key: job_8KQ:2026-11-30T03:30:00Z` and `X-Attempt: 1` and treats `2xx` as success.

## Data model

| Table | Schema | Access pattern |
|---|---|---|
| `jobs` | `job_id PK, tenant_id, shard INT, schedule VARCHAR, timezone VARCHAR, target JSONB, payload JSONB, policies JSONB, state ENUM(active, paused, deleted), next_fire_at TIMESTAMPTZ, version INT` | CRUD by id; `shard = hash(job_id) mod 1024` |
| `due_index` | `(shard INT, due_at TIMESTAMPTZ, item_id) PK`, `item_type ENUM(job, task)` | Range scan per shard: `due_at <= now() + 60 s` |
| `tasks` | `task_id PK, tenant_id, shard, run_at, target, payload, retry, state ENUM(pending, dispatched, done, cancelled)` | Created once, dispatched once |
| `executions` | `execution_id PK, item_id, scheduled_for TIMESTAMPTZ, attempt INT, fencing_token BIGINT, state ENUM(pending, running, succeeded, failed, timed_out, cancelled), worker_id, lease_expires_at, started_at, finished_at` UNIQUE `(item_id, scheduled_for)` | Create on dispatch; heartbeat updates; lease sweeps by `(state, lease_expires_at)` |
| `shard_leases` (coordination store) | key `/scheduler/shards/{n}` -> `{owner, epoch}` with TTL lease | Acquired and renewed by scheduler nodes |
| `tenant_limits` | `tenant_id, max_jobs, max_dispatch_per_s, max_concurrent` | Cached by dispatchers |

`UNIQUE (item_id, scheduled_for)` is the core deduplication guarantee: however many scheduler nodes think they should fire `job_8KQ` at 03:30, only one execution row can exist for that occurrence. Retries of the same occurrence increment `attempt` on that row rather than creating new rows.

## High-level design

```mermaid
flowchart LR
  CL[Tenant services] -->|jobs / tasks API| API[Scheduler API]
  API --> DB[(Jobs, tasks, due_index, executions)]
  COORD[(Coordination store: shard leases)] <--> S1[Scheduler node 1: shards 0-341]
  COORD <--> S2[Scheduler node 2: shards 342-683]
  COORD <--> S3[Scheduler node 3: shards 684-1023]
  S1 & S2 & S3 -->|scan due window| DB
  S1 & S2 & S3 -->|timing wheel fires| DSP[Dispatcher: per-tenant rate limits]
  DSP -->|queue targets| Q[(Message queues per topic)]
  DSP -->|http targets| HTTPW[HTTP push workers]
  Q --> W[Tenant workers]
  W -->|heartbeat / complete with fencing token| EXE[Execution service]
  EXE --> DB
  REAP[Lease reaper] --> DB
  REAP -->|re-dispatch expired leases| DSP
```

Notice that ownership of each shard is exclusive and time-bounded (a lease), so adding a node is just a matter of leases being rebalanced, and losing a node means its shards are picked up by others after the lease expires.

Each scheduler node owns a set of the 1,024 shards. For each shard it repeatedly loads items due in the next 60 seconds from `due_index` into an in-memory **timing wheel**, and when an item's time arrives, it creates the execution row (deduplicated by the unique constraint), computes and writes the job's next fire time, and hands the execution to the dispatcher. The dispatcher applies per-tenant rate limits and sends to the target. Workers report progress to the execution service using the fencing token they were given.

The critical path is firing one occurrence:

```mermaid
sequenceDiagram
  participant S as Scheduler (owns shard 17, epoch 42)
  participant DB as Database
  participant D as Dispatcher
  participant Q as Queue
  participant W as Worker
  S->>DB: SELECT due_index WHERE shard=17 AND due_at <= now()+60s
  S->>S: load into timing wheel
  Note over S: 03:30:00 tick
  S->>DB: BEGIN; INSERT executions (job_8KQ, 03:30, attempt 1, token 1) ON CONFLICT DO NOTHING; UPDATE jobs SET next_fire_at=next day WHERE version=v AND shard owner epoch=42; move due_index row; COMMIT
  DB-->>S: inserted
  S->>D: dispatch ex_91
  D->>Q: publish (tenant rate limit ok)
  Q->>W: deliver ex_91
  W->>DB: claim: state pending->running, lease 60 s (token 1)
  loop every 10 s
    W->>DB: heartbeat (token 1) extends lease
  end
  W->>DB: complete succeeded (token 1)
```

Notice that the execution row is created and the next fire time is advanced in the same transaction, so a crash either does both or neither, and a retry after a crash is deduplicated by the unique constraint.

## Deep dives

### 1. Finding due work: sharding, timing wheels and the top-of-the-hour spike

**Why not scan everything?** A query like `SELECT * FROM jobs WHERE next_fire_at <= now()` across 10 million rows every second is wasteful and creates a single hot index. Instead the `due_index` is partitioned into 1,024 shards by `hash(job_id)`. Each shard holds on average about `35,000,000 ÷ 1,024 ≈ 34,000` future items (10 million jobs plus 25 million pending tasks), and each scan reads only the next minute of one shard.

**Two-level timing.** A coarse database scan every 10-20 seconds loads the next 60 seconds of due items per shard into memory. A **hierarchical timing wheel** (an array of slots, one per second or per 100 ms, each holding a list of items) fires them precisely without a priority-queue operation per item: inserting is `O(1)` and each tick processes one slot. Items created with a due time inside the already-loaded window (a task due in 5 seconds) are inserted directly into the wheel by the API node via a notification to the shard owner, otherwise they would wait until the next scan.

**Next fire computation.** For a cron job, the next fire time is computed in the job's timezone, then converted to UTC. Daylight saving time creates two edge cases: in spring a local time like 02:30 does not exist (most schedulers run it at the next valid instant or skip it; we follow a documented rule: run at the next valid instant), and in autumn 01:30 occurs twice (run once, at the first occurrence). Using IANA timezone names rather than fixed offsets is required for this to work. Storing `next_fire_at` in UTC makes the due index timezone-agnostic.

**The spike.** Three million jobs at `HH:00:00` cannot all be dispatched in one second without massive over-provisioning, and most do not need to be. Strategies, used together:

1. **Jitter windows**: a job declares `jitterSeconds` (for example 300). The scheduler assigns a deterministic offset `hash(job_id) mod jitterSeconds`, so the job fires at the same offset every hour (predictable for owners) and the load is spread. We encourage jitter by default for new jobs.
2. **Pre-materialization**: execution rows for the next minute can be created ahead of time (state `pending`, not yet dispatched) during the quiet seconds before the hour, so the spike only performs dispatch, not inserts.
3. **Dispatch rate limits per tenant**: a tenant with 500,000 jobs at the top of the hour gets them dispatched at its contracted rate, with the delay visible in metrics, rather than flooding its own workers and our queue.
4. **Priorities**: latency-sensitive jobs (hold expiry, reminders with a deadline) carry a higher priority class than batch jobs (report generation), and the dispatcher drains higher classes first.

**Shard count.** 1,024 shards over, say, 20 scheduler nodes gives about 51 shards per node. A fixed, large shard count (instead of one shard per node) means rebalancing only moves shard ownership, never data, and each shard is small enough to load in milliseconds. See [Replication and partitioning](../lessons/12-replication-and-partitioning.md).

### 2. Leases and fencing tokens

Two kinds of exclusive ownership exist, and both use **leases**: a right that expires automatically unless renewed.

**Shard leases.** Each scheduler node acquires leases on shards in a coordination store such as etcd or ZooKeeper (see [Consensus and coordination](../lessons/17-consensus-and-coordination.md)). A lease has a TTL (say 10 seconds) and is renewed every 3 seconds. When a node dies, its leases expire and other nodes acquire the shards. Each acquisition increments an **epoch** for that shard.

Leases alone are not enough. A node can pause (a long garbage collection, a VM migration, a network partition) for longer than its lease, then wake up still believing it owns the shard, while another node has already taken over. Both would fire the same jobs. This is why every write the scheduler makes to a shard's data includes the epoch, and the database rejects writes from an older epoch. In practice the shard's current epoch is stored in a row that every scheduler transaction reads and checks (`... WHERE shard = 17 AND epoch = 42`), or the coordination store's revision number is passed along and compared. The epoch is the **fencing token**: the paused node's writes fail, and it discovers it has lost ownership.

Even without the epoch check, the `UNIQUE (item_id, scheduled_for)` constraint prevents duplicate executions for the same occurrence. Fencing adds protection for the other writes, such as advancing `next_fire_at` incorrectly or double-dispatching an execution that already exists.

**Execution leases.** When a worker claims an execution, it gets a lease (say 60 seconds) and a fencing token equal to the execution's current `fencing_token`. Heartbeats every 10 seconds extend the lease. If heartbeats stop (worker crashed, network partition), the **lease reaper** finds `running` executions with `lease_expires_at < now()`, increments `attempt` and `fencing_token`, and re-dispatches. If the original worker was merely slow and later calls `complete` with the old token, the execution service rejects it with `409`, because the token is stale. The new attempt is now the only one that can record a result.

**Choosing lease durations** is a trade-off: short leases mean faster recovery from crashes but more false expirations during GC pauses or brief network trouble (leading to duplicate attempts); long leases mean fewer duplicates but slower recovery. Timeouts of 3-6 heartbeat intervals are common. See [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).

### 3. Exactly-once-ish execution

True exactly-once execution of arbitrary side effects is impossible across a network: a worker can complete the side effect (send an email) and crash before reporting success, and the scheduler cannot tell that apart from crashing before the side effect. What we can provide is:

- **At-least-once dispatch**: every occurrence is dispatched until an attempt reports a terminal result or retries are exhausted.
- **At-most-once recording**: the unique occurrence row and fencing tokens ensure exactly one terminal result is recorded.
- **Idempotency keys for side effects**: every dispatch carries `idempotencyKey = item_id + ":" + scheduled_for`, which is stable across attempts. Targets use it to deduplicate their side effects: the invoice generator writes invoices with `UNIQUE (customer_id, billing_period)`, the email service records the key and skips duplicates, a payment call passes it to the provider.

Together these give **effectively-once** results: duplicates may run, but their effects collapse into one. This is the same pattern used in [Payments and ledger](12-payments-and-ledger.md) and [Food delivery](11-food-delivery.md).

**Concurrency policy** handles a different overlap: the *next* occurrence starting while the previous one is still running.

- `allow`: run both (fine for independent work).
- `forbid`: skip the new occurrence and record it as `skipped` (common for jobs that must not overlap, like a sync job).
- `replace`: cancel the running one (signal the worker via the lease service: heartbeats return `cancel`) and start the new one.

**Misfire policy** handles occurrences missed while the job was paused, the tenant was over quota, or the scheduler was degraded:

- `skip`: drop missed occurrences and continue from the next future one.
- `run_once`: run a single catch-up execution now, then continue.
- `catch_up` with a limit (for example at most 24): run each missed occurrence in order, useful for jobs that process a specific time window (hourly aggregation for 14:00-15:00), since the occurrence timestamp tells the job which window to process.

Passing `scheduledFor` to the job, rather than letting it use "now", is what makes catch-up and retries correct: an hourly job retried at 15:07 still processes 14:00-15:00.

## Alternatives considered

| Decision | Chosen | Alternative | Trade-off |
|---|---|---|---|
| Due-work discovery | Sharded due index + timing wheel | Delayed messages in a queue (per-message delay) | Queue delays are simple for one-off tasks but usually capped (minutes to days) and do not handle cron, pause or edits |
| Due-work discovery | Same | Redis sorted set per shard (`ZRANGEBYSCORE`) | Very fast, but durability and consistency depend on Redis persistence and replication; good as a cache of the next window |
| Ownership | Shard leases + fencing epochs | Single leader for everything | One leader is simplest but limits throughput and makes failover a global pause |
| Ownership | Same | Database row claiming with `FOR UPDATE SKIP LOCKED` | Works well up to a few thousand fires/s on one database; contention and polling grow with scale |
| Execution semantics | At-least-once + idempotency keys | Two-phase commit with targets | Targets (HTTP endpoints, email providers) cannot participate in 2PC |
| Workflow features | Single-step jobs | Durable workflow engine (multi-step, state persisted per step) | Workflow engines solve long multi-step processes; for "run X at time T" they are heavier than needed |

## Bottlenecks and failure modes

- **Top-of-the-hour spike**: covered above; monitor dispatch delay at `:00` explicitly, since averages hide it.
- **Database hot spots**: execution inserts and heartbeats concentrate on recent rows. Partition `executions` by time (daily) and by shard; batch heartbeats per worker process.
- **Coordination store outage**: nodes cannot renew leases. Safe behavior is to stop firing once a lease expires (availability loss) rather than continue (correctness loss). Keep the coordination cluster small, dedicated and multi-zone.
- **Lease flapping**: GC pauses or overloaded nodes lose leases repeatedly, causing shard ping-pong. Add hysteresis (a node that just lost a shard waits before reacquiring it) and alert on lease churn.
- **Poison jobs**: a job that crashes its worker every attempt. Max attempts, exponential backoff, then move to a dead-letter state with an alert to the owning tenant ([Asynchronous processing](../lessons/11-asynchronous-processing.md)).
- **Clock skew**: scheduler nodes use synchronized clocks (NTP); a node whose clock is off by more than a threshold stops acquiring leases. Due times are compared against database time in the claim transaction to limit the effect of a skewed node.
- **Slow HTTP targets**: a target that hangs ties up push workers. Per-target timeouts and concurrency limits, and circuit breakers per target host.

## Security and abuse

- **Tenant isolation**: jobs, executions and payloads are scoped by tenant; API tokens are scoped to a tenant and to permissions (`jobs:write`, `executions:read`).
- **SSRF through HTTP targets**: a tenant could point an HTTP job at internal metadata endpoints or other tenants' services. Allowlist target domains per tenant, resolve and block private or link-local address ranges at connect time (not only at creation), and send requests from an egress proxy with its own network policy.
- **Payload secrets**: tenants put credentials in payloads. Encourage references to a secret manager instead; encrypt payloads at rest; redact them from logs and execution history UIs.
- **Request authenticity**: HTTP targets need to know the request came from the scheduler. Sign requests (HMAC over body and timestamp, or mutual TLS) and include a timestamp to block replays.
- **Resource abuse**: limits on number of jobs, minimum interval (for example no more than once per minute for cron), dispatch rate and concurrent executions per tenant. A tenant creating 1 million jobs at `* * * * *` is the scheduler's version of a noisy neighbor ([Multi-tenant SaaS](16-multi-tenant-saas.md)). See [Security fundamentals](../lessons/14-security-fundamentals.md).

## Operations and cost

**SLOs**:

- Timeliness: 99% of executions dispatched within 2 s of `scheduledFor` (plus declared jitter), 99.9% within 10 s, measured per minute including the top of the hour.
- Correctness: zero occurrences with two terminal results recorded; zero accepted jobs lost.
- API availability: 99.9% of management calls succeed.

**Key metrics**: dispatch delay histogram (`dispatched_at - scheduled_for`) by priority and tenant; due items per shard for the next minute (predicts spikes); shard lease ownership and churn; scan duration; execution states over time; lease expirations and re-dispatches; retries and dead letters per tenant; heartbeat rate; database write latency; queue depth per target topic.

**Alerts**: p99 dispatch delay above 10 s for 3 minutes; any shard without an owner for more than 30 s; lease churn above a threshold; re-dispatch rate (expired leases) doubling (workers dying or GC problems); database write latency p99 above 50 ms; dead-letter growth for a tenant (notify the tenant, not only our on-call). See [Observability](../lessons/20-observability.md).

**Cost drivers**: the database (write-heavy: execution inserts, heartbeats, next-fire updates), the coordination cluster (small but must be highly available), dispatch and push workers, and execution history storage (15 TB). The biggest levers are heartbeat frequency (halving it halves 11,800 writes/s), history retention, and jitter adoption, which lets the fleet be sized for 50,000 fires/s instead of millions.

## Evolution

**At 10x (100 million recurring jobs, 1 billion delayed jobs per day):** move the due index to a horizontally scalable store (a distributed SQL or wide-column database keyed by `(shard, due_at)`), increase shards to 16,384, and deploy schedulers as independent cells per region and tenant group. Pre-materialize the next 5 minutes of executions to flatten spikes. Offer tenants a pull-based "claim batch" API to cut per-execution overhead.

**At 100x:** the scheduler becomes the timer layer of a durable workflow platform: steps, timers and retries are all scheduled events, and many teams no longer call it directly. Regions run independent schedulers with tenant homing, and cross-region failover moves shard ownership only after the old region's leases are provably expired. The principles stay: shard ownership through leases, fencing on every write, unique occurrence records, and idempotent side effects.

## Interview-style questions

1. Why is a lease not enough to guarantee only one scheduler fires a shard's jobs?

<details><summary>Answer</summary>

A lease holder can be paused (GC, VM migration, network partition) past its lease expiry without knowing it. Meanwhile another node acquires the lease and starts firing. When the first node resumes, it still acts as the owner. A fencing token (an epoch that increases with each acquisition) attached to every write lets the storage layer reject writes from the stale owner. Combined with the unique constraint on occurrences, duplicates are prevented even during such overlaps.
</details>

2. A worker sends an email, then crashes before calling `complete`. What happens and how do you avoid a duplicate email?

<details><summary>Answer</summary>

The worker's heartbeats stop, the lease expires, and the reaper re-dispatches the execution with a higher fencing token. The second attempt would send the email again. To avoid a duplicate, the email service deduplicates on the stable idempotency key (`job_id:scheduled_for`) and returns the original result for a repeat. The scheduler guarantees at-least-once dispatch; idempotent targets turn it into an effectively-once result.
</details>

3. How do you handle 3 million jobs all scheduled for `0 * * * *`?

<details><summary>Answer</summary>

Encourage or default to a jitter window with a deterministic per-job offset so load is spread over a minute or more; pre-materialize execution rows before the hour; apply per-tenant dispatch rate limits; prioritize latency-sensitive jobs; and measure dispatch delay specifically at the top of the hour. Sizing for 50,000 fires/s instead of 3 million/s is a large cost difference.
</details>

4. A daily job is scheduled for 02:30 in a timezone that switches to daylight saving time at 02:00. What should happen?

<details><summary>Answer</summary>

02:30 does not exist that day. The scheduler needs a documented rule, commonly running at the next valid instant (03:00) or skipping that day. The opposite transition makes a local time occur twice; the rule there is typically to run once at the first occurrence. Storing the IANA timezone with the job and computing the next fire time in that zone, then converting to UTC, makes these rules implementable.
</details>

5. Why pass `scheduledFor` to the job instead of letting it use the current time?

<details><summary>Answer</summary>

Because retries, catch-up runs and delayed dispatch all execute later than the scheduled time. An hourly aggregation retried at 15:07 must still process 14:00-15:00, and a catch-up run for yesterday's missed job must process yesterday's data. Using `scheduledFor` makes the job deterministic for its occurrence and gives a natural idempotency key.
</details>

## Further reading

- [Google SRE book: Distributed Periodic Scheduling with Cron](https://sre.google/sre-book/distributed-periodic-scheduling/) - first-party account of building a reliable distributed cron with Paxos-backed state.
- [How to do distributed locking (Martin Kleppmann)](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html) - why leases need fencing tokens.
- [The Chubby lock service for loosely-coupled distributed systems](https://research.google/pubs/the-chubby-lock-service-for-loosely-coupled-distributed-systems/) - the primary paper on coarse-grained locks, leases and sequencers.
- [etcd API: leases](https://etcd.io/docs/v3.5/learning/api/#lease-api) - official documentation of TTL leases and revisions used for shard ownership.
- [Kubernetes CronJob](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) - official docs for concurrency policy, starting deadlines and timezone handling.
- [Hashed and hierarchical timing wheels (Varghese and Lauck)](https://dl.acm.org/doi/10.1145/41457.37504) - the original paper on efficient timer data structures.
- Course lessons: [Consensus and coordination](../lessons/17-consensus-and-coordination.md), [Asynchronous processing](../lessons/11-asynchronous-processing.md), [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md).
