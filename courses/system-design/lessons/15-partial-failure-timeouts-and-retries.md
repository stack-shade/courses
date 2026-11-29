---
title: "Partial Failure, Timeouts and Retries"
slug: 15-partial-failure-timeouts-and-retries
order: 15
stage: C
module: distributed-systems
summary: "Choose timeouts from latency percentiles, retry safely with backoff, jitter and budgets, and stop cascading failure with circuit breakers and deadlines."
level: advanced
estimatedMinutes: 55
status: draft
prerequisites: [11-asynchronous-processing, 12-replication-and-partitioning]
objectives:
  - "Explain why partial failure makes a slow response indistinguishable from a lost one"
  - "Calculate a timeout from measured latency percentiles and a caller's deadline"
  - "Compare full, equal and decorrelated jitter and calculate retry amplification across layers"
  - "Design a retry policy with a retry budget, circuit breaker and deadline propagation"
  - "Diagnose a retry storm from its symptoms"
tags: [partial-failure, timeouts, retries, backoff, jitter, circuit-breaker, idempotency]
related:
  - ../labs/08-retries-backoff-and-jitter.md
  - ../labs/11-failure-injection-drill.md
  - ../case-studies/12-payments-and-ledger.md
  - ../case-studies/03-rate-limiter.md
slides: ../slides/15-partial-failure-timeouts-and-retries.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A checkout service calls a payment service. On a normal day the call takes 40 ms. One afternoon a storage node behind the payment service starts a long garbage-collection pause. Most payment calls still finish in 40 ms, but one in twenty now takes 8 seconds. The checkout service has no timeout, so its worker threads sit waiting. Within two minutes all 200 threads are blocked on slow payment calls. Checkout stops answering health checks, the load balancer marks it unhealthy, and the home page, which also calls checkout for the cart badge, starts timing out too. One slow disk took down the storefront.

Nothing in that story *crashed*. A single machine got slow, and the system had no rules for waiting, giving up, or trying again. In a single process a function call either returns or throws. Across a network there is a third outcome: you hear nothing. This lesson is about living with that third outcome.

## Mental model

Imagine you post a letter asking a friend to pay a bill for you. A week passes with no reply. You cannot tell which of these happened: the letter was lost, your friend is ill, your friend paid the bill and the reply was lost, or the reply is still in the post. If you send a second letter, the bill might get paid twice. That is the whole problem of remote calls in one picture.

Precisely: a **partial failure** is a failure of some components of a system while others keep working. In a distributed system, a caller that sends a request and receives no response within some time cannot distinguish between (a) the request never arrived, (b) the server crashed before or after doing the work, (c) the server is slow, and (d) the response was lost. A **timeout** is the caller's decision to stop waiting; it is a guess, not a detection. A **retry** is a new attempt that is only safe if the operation is **idempotent**: applying it twice has the same effect as applying it once.

The classic **fallacies of distributed computing** (attributed to L. Peter Deutsch and colleagues at Sun) list the assumptions that make code break here: the network is reliable, latency is zero, bandwidth is infinite, the network is secure, topology does not change, there is one administrator, transport cost is zero, and the network is homogeneous. Every pattern in this lesson exists because one of those assumptions is false.

## How it works

### The anatomy of a remote call

```mermaid
sequenceDiagram
    participant C as Checkout
    participant P as Payment
    participant DB as Ledger DB
    C->>P: charge(order 42, key K1)
    P->>DB: insert charge
    DB-->>P: ok
    P--xC: response lost
    Note over C: timeout fires after 300 ms
    C->>P: retry charge(order 42, key K1)
    P->>DB: lookup key K1
    DB-->>P: already charged
    P-->>C: 200 OK (same result)
```

Notice that the work succeeded on the first attempt, so the retry is only safe because the server recognises the idempotency key `K1` and returns the stored result instead of charging again.

### Choosing a timeout from percentiles

A timeout that is too long holds resources (threads, connections, memory) while users wait for an answer that will never be useful. A timeout that is too short fails requests that would have succeeded and multiplies load through retries. The practical method, described in the AWS Builders' Library, is:

1. Measure the downstream latency distribution under normal load: p50, p99, p99.9.
2. Pick an acceptable **false-timeout rate**, the fraction of good requests you are willing to cut off. Setting the timeout at p99.9 means about 0.1% of requests that would have succeeded are abandoned.
3. Add headroom for things the measurement missed, such as TLS handshakes on new connections and DNS lookups.
4. Check the timeout against the caller's own budget. A timeout longer than the time the user will wait is meaningless.

Separate the **connect timeout** (how long to wait for a TCP or TLS connection, usually short, tens to a few hundred milliseconds) from the **request timeout** (how long to wait for the full response).

### Retries and exponential backoff

Many failures are transient: a connection reset, a leader election in progress, a single overloaded host. Retrying hides them from the user. But retries add load exactly when the server is least able to handle it. **Exponential backoff** spaces attempts out: wait `base × 2^attempt`, capped at some maximum. With `base = 100 ms` and `cap = 5 s`, the waits are 100, 200, 400, 800, 1,600, 3,200, 5,000 ms.

### Jitter

Pure exponential backoff has a flaw. If 1,000 clients all failed at the same instant (because the server blipped), they all wait exactly 100 ms and all retry at the same instant, then all wait 200 ms and collide again. **Jitter** randomises the wait to spread them out. Three common variants, analysed in the AWS Architecture Blog post "Exponential Backoff and Jitter":

| Variant | Formula | Behaviour |
|---|---|---|
| Full jitter | `sleep = random(0, min(cap, base × 2^n))` | Widest spread, lowest total server work; some retries happen almost immediately |
| Equal jitter | `t = min(cap, base × 2^n); sleep = t/2 + random(0, t/2)` | Guarantees at least half the backoff; slightly more work than full jitter |
| Decorrelated jitter | `sleep = min(cap, random(base, prev_sleep × 3))` | Each wait depends on the previous one, not on the attempt count; spreads well and grows steadily |

Full jitter is the usual default because it minimises total calls to the server for a given contention level.

### Retry storms and amplification

Retries multiply across layers. Suppose a request passes through an API gateway, a service and a data client, and each layer makes up to 3 attempts. When the bottom dependency fails, one user request becomes up to `3 × 3 × 3 = 27` calls to it. With 4 attempts per layer it is `4^3 = 64`. This is a **retry storm**: the failing dependency receives many times its normal load, which keeps it failing long after the original cause is gone. Two rules contain it:

- **Retry at one layer only**, usually the one closest to the user or the one that owns the idempotency key. Inner layers fail fast.
- **Use a retry budget.** Instead of a fixed count per request, cap retries as a fraction of traffic per client, for example "retries may add at most 10% to requests sent in the last 10 seconds". In normal times the budget is never touched. In an outage, the extra load is capped at 1.1× instead of 3× or more.

### Circuit breakers

A **circuit breaker** wraps calls to a dependency and tracks recent failures. It has three states:

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failure rate over threshold in window
    Open --> HalfOpen: cool-down timer expires
    HalfOpen --> Closed: probe requests succeed
    HalfOpen --> Open: a probe fails
```

Notice that in the Open state calls fail immediately without touching the dependency, which gives it room to recover and frees the caller's threads.

- **Closed:** calls pass through; failures are counted in a sliding window (for example, open if more than 50% of at least 20 calls in the last 10 s failed).
- **Open:** calls fail fast, ideally returning a fallback (cached data, a default, a degraded page).
- **Half-open:** after a cool-down (for example 5 s), a small number of probe calls are allowed. Success closes the breaker; failure reopens it.

### Deadlines and propagation

A timeout is local: "I will wait 300 ms for this call". A **deadline** is end-to-end: "this whole user request must finish by 12:00:00.800". When a service receives a request with 500 ms left and spends 120 ms on its own work, it should pass a deadline of roughly 380 ms remaining to its downstream calls, minus a little for network time. gRPC does this natively with deadlines carried in request metadata. Without propagation, a downstream service keeps working on a request whose caller already gave up, wasting capacity on answers nobody will read.

### Idempotency

Retries are only safe for idempotent operations. Reads and `PUT`-style "set X to value" writes are naturally idempotent. "Charge $10" or "append message" are not. The standard fix is an **idempotency key**: the client generates a unique key per logical operation (a UUID), sends it with every attempt, and the server stores `key → result` atomically with the side effect. A repeat with the same key returns the stored result. Keep keys for longer than the maximum retry window (24 hours is common for payment APIs), and reject a repeat key that arrives with different parameters.

## Worked example

A product page service calls a recommendations service. Measured latency for recommendations under normal load: p50 = 25 ms, p99 = 120 ms, p99.9 = 260 ms. The product page must respond within 800 ms at p99 and makes two sequential downstream calls: inventory (budget 200 ms) then recommendations.

**Step 1: timeout.** Choose p99.9 plus headroom for new TLS connections (about 30 ms): `260 + 30 ≈ 300 ms`. Expected false timeouts: about 0.1% of good calls.

**Step 2: does it fit the deadline?** Page budget 800 ms − inventory 200 ms − own rendering 100 ms = 500 ms left for recommendations, including retries.

**Step 3: retry plan.** One attempt (300 ms) + backoff + one retry (300 ms) worst case. With full jitter on base 50 ms for attempt 1: wait is `random(0, 100 ms)`, average 50 ms. Worst case: `300 + 100 + 300 = 700 ms`, which exceeds 500 ms. So the retry must use the *remaining deadline* as its timeout: if the first attempt times out at 300 ms and the wait is 60 ms, the retry gets `500 − 360 = 140 ms`. At p99 = 120 ms, about 99% of healthy retries still succeed in that window.

**Step 4: retry budget.** Traffic is 2,000 requests per second (rps). Budget: retries ≤ 10% of requests, so at most 200 retries per second. If recommendations fails completely, it sees `2,000 + 200 = 2,200 rps`, a 1.1× increase, not 2×.

**Step 5: breaker.** Open if more than 50% of at least 20 calls fail in 10 s. When open, render the page without recommendations. At 2,000 rps, 20 calls arrive every 10 ms, so in a full outage the breaker trips as soon as the first batch of calls hits its 300 ms timeout, roughly 0.3 s after the outage starts. Every request after that skips the 300 ms wait.

**Step 6: availability effect.** If recommendations has a 1% transient failure rate with independent failures, one retry lowers the visible failure rate to roughly `0.01 × 0.01 = 0.0001` (0.01%). Independence is the key assumption; if failures are correlated (the whole service is down), retries do not help and only the breaker and fallback do.

## Trade-offs and failure modes

| Technique | Helps with | Costs or risks |
|---|---|---|
| Short timeout | Frees resources fast | False timeouts, more retries, abandoned work that still completes |
| Long timeout | Fewer false failures | Thread and connection exhaustion, slow user experience |
| Retries | Transient faults | Load amplification, duplicate side effects without idempotency |
| Backoff + jitter | Synchronised retries | Longer tail latency for the retried requests |
| Retry budget | Retry storms | Some retryable failures are surfaced to users during outages |
| Circuit breaker | Cascading failure | Tuning effort; can flap; can open on a few bad hosts behind one name |
| Deadline propagation | Wasted downstream work | Requires every hop to read and forward the deadline |
| Idempotency keys | Duplicate side effects | Storage for keys; key expiry window must exceed retry window |

Failure modes worth naming:

- **Metastable failure:** the system stays overloaded after the trigger is gone because retries and timeouts keep load above capacity. Only shedding load or cutting retries breaks the loop.
- **Timeouts that are too uniform:** if every layer uses 1 s, the outer layer gives up at the same moment the inner one does, so the inner retry is wasted. Outer timeouts must be longer than inner timeout plus retries, or better, driven by a propagated deadline.
- **Retrying non-retryable errors:** a `400 Bad Request` or an authorization error will fail every time. Retry only on timeouts, connection errors, `429`, `503` and similar transient signals, and honour `Retry-After` when present.

## Common mistakes

- Using the library default timeout, which is often infinite or 30-60 seconds.
- Retrying at every layer, which multiplies attempts exponentially with depth.
- Exponential backoff without jitter, which keeps clients synchronised.
- Retrying a `POST` that charges money or sends a message without an idempotency key.
- Treating a timeout as proof that the operation did not happen.
- Setting the circuit breaker per service name when only one host is bad, so a healthy fleet is cut off.
- Forgetting the connect timeout, so a black-holed IP address hangs for the operating system default (often over a minute).

## Try it

Do [Lab 08: Retries, backoff and jitter](../labs/08-retries-backoff-and-jitter.md). It simulates many clients against a flaky server in Python and lets you compare no jitter, full jitter and decorrelated jitter by counting total calls and completion time.

As a thought experiment first: a service has 3 layers, each retrying up to 2 times (3 attempts). The bottom database goes down for 30 seconds while receiving 5,000 rps of user traffic. How many calls per second does the database see? (Answer: up to `5,000 × 27 = 135,000` calls per second.) Now redesign so it sees at most 5,500.

## Knowledge check

1. A call times out after 300 ms. What can the caller conclude about whether the server performed the operation?

<details><summary>Answer</summary>

Nothing certain. The request may have been lost, the server may have crashed before or after the work, it may still be working, or the response may have been lost. That is why retries of state-changing operations need idempotency keys or a way to look up the outcome.

</details>

2. Downstream latency is p50 = 10 ms, p99 = 80 ms, p99.9 = 400 ms. You set the timeout to 100 ms. Roughly what fraction of successful calls will you cut off, and what does that imply?

<details><summary>Answer</summary>

Somewhere between 0.1% and 1%, since 100 ms lies between p99 and p99.9. Those calls become failures or retries, and if the server did the work, abandoned results. If that rate is too high, raise the timeout toward p99.9, or fix the long tail itself.

</details>

3. Why does full jitter usually beat plain exponential backoff when many clients fail at once?

<details><summary>Answer</summary>

Plain backoff keeps clients synchronised: they all retry at the same instants and collide again. Full jitter spreads each retry uniformly over `[0, backoff]`, so the arrivals become a smooth trickle the server can absorb. Total work and completion time both drop.

</details>

4. Three layers each make up to 4 attempts. What is the worst-case amplification at the bottom layer, and name two fixes.

<details><summary>Answer</summary>

`4 × 4 × 4 = 64` calls per user request. Fixes: retry at only one layer (others fail fast), and use a retry budget that caps retries at a small percentage of traffic. Deadline propagation also stops attempts once the user's time has run out.

</details>

5. Describe the three circuit breaker states and what happens to calls in each.

<details><summary>Answer</summary>

Closed: calls pass through and failures are counted. Open: calls fail immediately (ideally with a fallback) without reaching the dependency. Half-open: after a cool-down, a few probe calls are allowed; success closes the breaker, failure reopens it.

</details>

6. A client retries `POST /charges` with the same idempotency key but a different amount. What should the server do?

<details><summary>Answer</summary>

Reject it with a client error (for example `422` or `409`) rather than returning the stored result or charging the new amount. A key identifies one logical operation with fixed parameters; a mismatch signals a client bug.

</details>

## Summary

- Across a network, no response is ambiguous: lost, slow, crashed and succeeded-but-reply-lost look the same.
- Set timeouts from measured percentiles (often p99.9 plus headroom) and check them against the end-to-end deadline.
- Retry only transient errors, with exponential backoff, jitter (full jitter by default) and a retry budget, at one layer.
- Circuit breakers stop callers waiting on a sick dependency and give it room to recover.
- Propagate deadlines so downstream work stops when the user has given up.
- Make every retried state change idempotent with a client-generated key stored atomically with the effect.

## Further reading

- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) — primary source for choosing timeouts from percentiles and retrying at one layer.
- [AWS Architecture Blog: Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/) — the simulation that compares full, equal and decorrelated jitter.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — how to design idempotency tokens and handle parameter mismatches.
- [Google SRE book, chapter 22: Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/) — retry budgets, deadline propagation and overload loops.
- [Metastable Failures in Distributed Systems (Bronson et al., HotOS 2021)](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf) — why systems stay broken after the trigger is gone.
- [Designing Data-Intensive Applications, chapter 8 (Kleppmann)](https://dataintensive.net/) — clear treatment of unreliable networks and timeouts.

## Next

Continue with [Consistency models](../lessons/16-consistency-models.md). Practise this lesson in [Lab 08: Retries, backoff and jitter](../labs/08-retries-backoff-and-jitter.md), and see idempotency under real money in the [payments and ledger case study](../case-studies/12-payments-and-ledger.md).
