---
title: "Partial failure, timeouts and retries"
slug: "16-partial-failure-timeouts-and-retries"
number: 16
module: "distributed-systems"
summary: "Timeouts, retries with backoff and jitter, idempotency, circuit breakers, bulkheads and hedged requests."
objectives:
  - "Set timeouts from latency budgets"
  - "Retry safely with backoff, jitter and idempotency keys"
  - "Contain failures with circuit breakers and bulkheads"
prerequisites: ["12-load-balancing-and-traffic-management", "14-asynchronous-messaging"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Timeouts, retries, and backoff with jitter (Amazon Builders' Library)"
    url: "https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/"
  - title: "Exponential Backoff And Jitter (AWS Architecture Blog)"
    url: "https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/"
  - title: "Google SRE book: Handling Overload"
    url: "https://sre.google/sre-book/handling-overload/"
  - title: "Google SRE book: Addressing Cascading Failures"
    url: "https://sre.google/sre-book/addressing-cascading-failures/"
  - title: "The Tail at Scale (Dean and Barroso, CACM 2013)"
    url: "https://research.google/pubs/the-tail-at-scale/"
  - title: "Designing robust and predictable APIs with idempotency (Stripe)"
    url: "https://stripe.com/blog/idempotency"
---

## Why this matters

A checkout service calls a payment service. On a normal day the payment call takes 40 ms at the median and 180 ms at the 99th percentile. One afternoon a database behind the payment service starts stalling, and calls take 8 seconds before they fail.

Nothing has crashed. But the checkout service has 200 worker threads, receives 100 payment-bound requests per second, and has no timeout on the payment call. Little's law (concurrency = arrival rate × time in system) says it now needs 100 req/s × 8 s = 800 threads to keep up. It has 200. Within two seconds every thread is waiting on payments, and the checkout service stops answering *everything*, including the product pages that never touch payments.

Then the retries start. The app, the API gateway and the checkout service each retry 3 times, so the struggling database sees up to 27 attempts per click.

This is **partial failure**: some parts work, some do not, and the working parts cannot easily tell which is which. On one machine, a call returns or the process dies. Across a network, a call can succeed, fail, or end in a third state: *you do not know*.

## Mental model

Think of every remote call as a letter sent through an unreliable post. You only see whether a reply comes back, and when.

```mermaid
flowchart LR
    C[Caller] -->|"1. request may be lost"| N1[Network]
    N1 --> S[Server]
    S -->|"2. may crash before or after doing the work"| D[(Side effect)]
    S -->|"3. reply may be lost or slow"| N2[Network]
    N2 --> C
    C -.->|"no reply yet"| Q{"Dead, slow, or done?"}
```

Notice that the caller sees the same thing in all three failure cases: silence. The request might never have arrived (safe to retry), the server might have crashed halfway (maybe safe), or the work might be done and only the reply lost (a retry would do it twice). In an asynchronous network, with no upper bound on message delay, a slow node and a dead node are indistinguishable from the outside.

So the caller needs three decisions for every remote call:

1. **How long to wait** before treating silence as failure (timeout).
2. **Whether and how to try again** without making things worse (retry policy, backoff, jitter, retry budget).
3. **How to make a repeat harmless** if the first attempt actually worked (idempotency).

## Timeouts from latency budgets

A timeout is the moment you give up waiting. Too long and slow dependencies eat your threads, connections and memory. Too short and you fail requests that would have succeeded, and you trigger retries that add load.

### Start from the user's budget

Work backwards from what the user is promised. Suppose the checkout API has a target of 1,000 ms at the 99th percentile, measured at the edge. That 1,000 ms is a **latency budget** that each hop spends a piece of.

```mermaid
flowchart LR
    U["User budget 1,000 ms"] --> G["Gateway 50 ms"]
    G --> CO["Checkout logic 100 ms"]
    CO --> P["Payment call 600 ms"]
    CO --> I["Inventory call 150 ms"]
    P --> R["Reserve 100 ms"]
```

Notice the reserve. Budgets that add up to exactly the target leave no room for one retry or a slow network hop. The numbers here are illustrative; yours come from measurements.

A practical rule for each dependency:

- Measure the dependency's latency distribution under normal load.
- Set the per-attempt timeout near a high percentile you can tolerate false failures at, for example p99.9 plus a small margin. If p99.9 is 450 ms, a 500 ms timeout means roughly 1 in 1,000 healthy calls times out, which a single retry can absorb.
- Never set the timeout larger than the budget remaining for the whole request.

### Propagate deadlines, not just timeouts

Fixed per-hop timeouts have a flaw. If the gateway has already spent 900 ms, the checkout service should not start a fresh 600 ms payment call. Nobody is waiting for the answer.

A **deadline** is an absolute time by which the whole request must finish. The edge sets it and each hop passes it downstream, usually as remaining time in a header or RPC metadata. gRPC supports this natively. Each service then computes:

```text
attempt_timeout = min(per_dependency_timeout, deadline - now - local_work_estimate)
```

If that number is below the dependency's typical latency, fail fast instead of calling. This is the cheapest load shedding there is.

## Retries, backoff and jitter

Many failures are transient, and one retry often succeeds. But retries are extra load that arrives when the dependency is weakest.

### Which failures to retry

| Outcome | Retry? | Why |
|---|---|---|
| Connection refused, reset before request sent | Yes | Request never reached the server |
| Timeout | Only if the operation is idempotent | The work may have happened |
| HTTP 503, 429 with `Retry-After` | Yes, after the stated delay | Server asked you to come back later |
| HTTP 400, 401, 403, 404, 409, 422 | No | The same request will fail the same way |
| gRPC `UNAVAILABLE` | Yes | Defined as usually transient |
| gRPC `DEADLINE_EXCEEDED` | Rarely | The overall budget is already spent |

### Retry amplification across layers

Retries multiply across layers. If a request passes through layers 1 to *n*, and layer *i* makes up to *aᵢ* attempts (1 original plus retries), then when the bottom dependency fails every time, it receives:

```text
attempts at the bottom = a1 × a2 × ... × an
```

Take a five-hop chain: mobile app, API gateway, checkout service, payment service, payment database. The four callers each make 3 attempts. The database sees 3 × 3 × 3 × 3 = **81 attempts per user click**. At a modest 1,000 clicks per second, that is 81,000 attempts per second aimed at a database that was already failing at 1,000. The Google SRE book warns about exactly this product.

```anim
{
  "type": "bars",
  "title": "Attempts reaching each hop for one click",
  "unit": "attempts",
  "max": 81,
  "frames": [
    { "bars": [{ "label": "Gateway", "value": 3 }], "caption": "The app makes 3 attempts at the gateway." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }], "caption": "The gateway tries 3 times per attempt, so 9 reach checkout." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }, { "label": "Payment service", "value": 27 }], "caption": "Checkout multiplies again: 27 attempts reach the payment service." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }, { "label": "Payment service", "value": 27 }, { "label": "Payment DB", "value": 81 }], "highlight": ["Payment DB"], "caption": "The failing database sees 81 attempts for one user click." }
  ]
}
```

Notice that the bar triples at every hop, so the deepest dependency takes the largest load.

Three fixes, usually combined:

1. **Retry at one layer only.** Pick the layer with the most context, often the one directly above the flaky dependency, and make every other layer pass the failure up.
2. **Cap attempts per request.** Two or three total attempts is typical; more rarely helps.
3. **Use a retry budget.** The SRE book describes a per-client budget where retries are allowed only while they are under 10% of requests. With a 10% budget, each layer adds at most 1.1× load, so four layers add at most 1.1⁴ ≈ 1.46×, instead of 81×. When the dependency is truly down, the budget runs out and retries stop on their own.

### Backoff

**Exponential backoff** waits longer after each failure:

```text
backoff(n) = min(cap, base × 2^n)        # n = 0 for the first retry
```

With `base` = 100 ms and `cap` = 10 s, the waits are 100, 200, 400, 800, 1,600 ms and so on, reaching the 10 s cap at the eighth retry.

```anim
{
  "type": "array",
  "title": "Backoff waits in ms, base 100 ms",
  "frames": [
    { "values": ["100", "-", "-", "-", "-"], "pointers": { "n": 0 }, "highlight": [0], "caption": "The first retry, n = 0, waits the base: 100 ms." },
    { "values": ["100", "200", "-", "-", "-"], "pointers": { "n": 1 }, "highlight": [1], "caption": "The second retry doubles the wait to 200 ms." },
    { "values": ["100", "200", "400", "-", "-"], "pointers": { "n": 2 }, "highlight": [2], "caption": "The third retry waits 400 ms." },
    { "values": ["100", "200", "400", "800", "-"], "pointers": { "n": 3 }, "highlight": [3], "caption": "The fourth retry waits 800 ms." },
    { "values": ["100", "200", "400", "800", "1600"], "pointers": { "n": 4 }, "done": [0, 1, 2, 3, 4], "caption": "The fifth waits 1,600 ms; doubling continues until the 10 s cap." }
  ]
}
```

Notice that every client computes the same waits, so clients that failed together still retry together.

### Jitter

Backoff alone is not enough. If 5,000 clients fail at the same moment, they all retry at 100 ms, then all at 300 ms, in synchronised spikes. **Jitter** adds randomness to spread them out.

Marc Brooker's analysis on the AWS Architecture Blog compares three variants. The one to remember is **full jitter**:

```text
sleep = random_uniform(0, min(cap, base × 2^n))
```

With base 100 ms, the third retry (n = 2) waits anywhere in [0, 400 ms], average 200 ms.

The other two variants:

```text
# equal jitter: keep half the backoff, randomise the other half
temp  = min(cap, base × 2^n)
sleep = temp / 2 + random_uniform(0, temp / 2)

# decorrelated jitter: depends on the previous sleep, not on n
sleep = min(cap, random_uniform(base, previous_sleep × 3))
```

In Brooker's simulation of clients contending for a shared resource, full jitter and decorrelated jitter both did far less total work than un-jittered backoff, and equal jitter did slightly worse than those two. Full jitter is simple and a good default.

```python
import random

def full_jitter_delays(base_s: float, cap_s: float, retries: int) -> list[float]:
    """Return the sleep before each retry, using full jitter."""
    return [random.uniform(0, min(cap_s, base_s * 2 ** n)) for n in range(retries)]

print(full_jitter_delays(0.1, 10.0, 4))  # e.g. [0.07, 0.15, 0.31, 0.62]
```

> [!WARNING]
> Backoff and jitter spread retries over time. They do not reduce the total number of retries. Only attempt caps, retry budgets and circuit breakers do that.

## Idempotency: making a repeat harmless

An operation is **idempotent** if doing it twice has the same effect as doing it once. RFC 9110 defines `GET`, `PUT` and `DELETE` as idempotent by intent; `POST` is not. "Set the shipping address to X" is idempotent. "Charge the card $40" is not.

A timeout on a non-idempotent call leaves you stuck: retry and maybe double-charge, or give up and maybe lose the order. The way out is an **idempotency key**:

1. The client generates a unique key (a UUID) for each logical operation, *once*, and reuses it on every retry.
2. The server, in the same database transaction as the side effect, inserts the key into a table with a unique constraint, together with the response it returns.
3. A repeat with the same key hits the constraint. The server returns the stored response instead of acting again.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Payment API
    participant DB as Database
    C->>S: POST /charges key=K1
    S->>DB: one transaction: insert key K1 and the charge
    S--xC: response lost
    C->>S: POST /charges key=K1 (retry)
    S->>DB: lookup key K1
    DB-->>S: found, stored response
    S-->>C: 201 same charge id
```

Notice that the key and the charge are written in one transaction. If they were written separately, a crash between them would either lose the key (allowing a double charge) or lose the charge (returning success for nothing).

Details that matter in practice:

- **Fingerprint the request.** Store a hash of the request body with the key. If the same key arrives with a different body, reject it (HTTP 422 or 409) rather than return the old result.
- **Handle concurrent duplicates.** Two retries can arrive at once. The unique constraint serialises them; the loser should wait or get a 409 "in progress", never run the side effect.
- **Choose a retention window.** Keys must outlive the longest retry window. Stripe documents that keys may be removed after at least 24 hours.
- **Propagate the key.** Each hop must send its own derived key downstream. Idempotency is only as strong as the weakest hop.

## Containing failure: circuit breakers, bulkheads, hedging

Timeouts and retries handle single calls. The next tools protect the *caller* when a dependency stays sick.

### Circuit breakers

A **circuit breaker** wraps calls to a dependency and tracks recent outcomes. When failures cross a threshold, it stops sending calls for a while and fails fast instead.

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failure rate over threshold
    Open --> HalfOpen: cool-down elapsed
    HalfOpen --> Closed: trial calls succeed
    HalfOpen --> Open: a trial call fails
```

- **Closed:** calls pass through. The breaker counts failures over a rolling window, for example "at least 20 calls in the last 10 s, and 50% or more failed".
- **Open:** calls fail immediately, often with a fallback (cached data, a default, a degraded page). This gives the dependency room to recover and frees the caller's threads.
- **Half-open:** after a cool-down, for example 30 s, a few trial calls go through. 

### Bulkheads

Like a ship's watertight compartments, a **bulkhead** gives each dependency its own bounded pool of threads, connections or concurrency slots, so one slow dependency can only exhaust its own pool.

Back to the opening scenario, with numbers. The checkout service has 200 threads. Payment calls now take 8 s and arrive at 100 req/s.

| Design | Threads payment can hold | Effect |
|---|---|---|
| One shared pool, no timeout | All 200 (needs 800) | Whole service stalls in about 2 s |
| Shared pool, 500 ms timeout | 100 req/s × 0.5 s = 50 | Service survives; payments fail |
| Bulkhead of 40 for payment, 500 ms timeout | At most 40 | Payments degrade; product pages unaffected |

The timeout bounds *how long* each call holds a thread; the bulkhead bounds *how many*. When the bulkhead is full, reject immediately rather than queue.

### Hedged requests

Some problems are **tail latency**, not failure: a few calls are very slow. Fan-out makes this worse. If one server takes over 1 s on 1% of calls, a request that waits for 100 such servers is slow with probability 1 − 0.99¹⁰⁰ ≈ 63%.

Dean and Barroso's "The Tail at Scale" describes **hedged requests**: send the request to one replica; if no reply comes within, say, the 95th-percentile latency, send a second copy to another replica, use whichever answers first, and cancel the other. Hedging at p95 adds at most about 5% extra requests, because only the slowest 5% get a second copy. The paper reports a benchmark in which hedging after 10 ms cut 99.9th-percentile latency from 1,800 ms to 74 ms while sending 2% more requests.

Hedge only idempotent reads, and only when the extra load is affordable. Hedging writes, or hedging when the slowness is overload, makes things worse.

## Worked example

A food delivery platform places orders. The path is: mobile app, API gateway, order service, restaurant service, restaurant database. Assumptions (illustrative):

- Peak traffic: 2,000 orders per second.
- User-facing target: p99 under 1,200 ms at the gateway.
- Restaurant service latency when healthy: p50 30 ms, p99 120 ms, p99.9 300 ms.
- Order service runs 20 instances, each with 300 worker threads.

**Step 1: the current, broken config.** Every layer retries 3 times with no backoff and a 5 s timeout. The restaurant database fails for 60 s.

- Attempts at the database per order: 3 (app) × 3 (gateway) × 3 (order service) = 27 (the restaurant service calls the database once). That is 2,000 × 27 = **54,000 attempts per second** against a failing database.
- Order service threads needed: each call to the restaurant service holds a thread up to 5 s. Even ignoring the app's retries, the gateway sends 2,000 × 3 = 6,000 calls/s across 20 instances, so 300 calls/s per instance. Each makes up to 3 attempts of 5 s each, so a thread is held for up to 15 s. 300 × 15 = 4,500 threads per instance needed, against 300 available. **The order service is exhausted within about a second.**

**Step 2: retry at one layer.** The gateway stops retrying, and the app stops retrying on 5xx. The app keeps a single retry on timeout for create-order, made safe in step 5; it rarely fires because the deadline in step 3 makes the server answer within about 1,100 ms. Only the order service retries the restaurant call: at most 2 attempts, and only while retries are under 10% of calls.

- Attempts at the database: at most 2,000 × 1.1 ≈ **2,200 per second** in steady state, and the budget stops retries entirely when the failure rate is high.

**Step 3: set timeouts from the budget.**

- Gateway sets a 1,100 ms deadline (100 ms reserve). Order service local work takes about 100 ms, leaving 1,000 ms downstream.
- Restaurant call per-attempt timeout: 350 ms (just above p99.9 of 300 ms). Two attempts plus a full-jitter wait of up to 100 ms fit in about 800 ms.
- Before the second attempt, check `deadline - now`. If under 350 ms, skip it.

**Step 4: add a bulkhead and breaker.**

- Per instance, peak restaurant calls are about 2,000 / 20 = 100 per second. At a 350 ms timeout, the worst case concurrency is 100 × 0.35 = 35 threads, or 70 if every call is retried. Give the restaurant client a bulkhead of 80 slots.
- Breaker: open when at least 50 calls in 10 s have a failure rate of 50% or more; cool-down 20 s; 5 trial calls in half-open.
- Fallback when open: a clear 503 with `Retry-After`.

**Step 5: make the create-order call idempotent.** The app generates an idempotency key when the user taps "Place order" and reuses it on every retry. The order service stores the key with the order in one transaction. Now the app *can* safely retry a timed-out create-order call, which is the retry users care about most.

**Result.** During the same 60 s database failure, the database sees roughly 2,000 to 2,200 attempts per second instead of 54,000, the order service uses at most 80 threads per instance for restaurant calls, and the rest of the app works.

```anim
{
  "type": "table",
  "title": "Fixing the order path step by step",
  "columns": ["Step", "Change", "DB attempts/s", "Threads per instance"],
  "frames": [
    { "rows": [["1", "3 tries per layer, 5 s timeout", "54,000", "4,500 needed"]], "highlight": [[0, 2], [0, 3]], "caption": "The broken config floods the database and needs 4,500 threads per instance." },
    { "rows": [["1", "3 tries per layer, 5 s timeout", "54,000", "4,500 needed"], ["2", "Retry at order service only", "2,200", "-"]], "highlight": [[1, 2]], "caption": "One retrying layer with a 10% budget caps database load near 2,200." },
    { "rows": [["1", "3 tries per layer, 5 s timeout", "54,000", "4,500 needed"], ["2", "Retry at order service only", "2,200", "-"], ["3", "350 ms timeout, 1,100 ms deadline", "2,200", "35 to 70"]], "highlight": [[2, 3]], "caption": "Short timeouts shrink worst-case concurrency to 35 threads, or 70 with retries." },
    { "rows": [["1", "3 tries per layer, 5 s timeout", "54,000", "4,500 needed"], ["2", "Retry at order service only", "2,200", "-"], ["3", "350 ms timeout, 1,100 ms deadline", "2,200", "35 to 70"], ["4", "Bulkhead and breaker", "2,200", "80 max"]], "highlightRows": [3], "caption": "A bulkhead of 80 slots caps restaurant calls; the rest of the app works." }
  ]
}
```

Notice that the retry change fixes database load, while the timeout and bulkhead fix thread use.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Short timeouts | Frees resources fast | More false failures and retries | Dependency latency is tight and well measured |
| Retries with full jitter | Absorbs transient faults | Extra load, needs idempotency | Faults are brief and the operation is idempotent |
| Retry budget | Bounds amplification automatically | Some transient failures surface to users | Any service with more than one retrying layer |
| Circuit breaker | Fails fast, lets dependency recover | Tuning; can open on a blip; needs fallback | A dependency can fail for seconds to minutes |
| Bulkhead | Isolates one slow dependency | Idle capacity reserved per pool | A service calls several dependencies of different criticality |
| Hedged requests | Cuts tail latency | Extra load; needs idempotent reads and cancellation | Fan-out reads with a long tail and spare capacity |

Failure modes to plan for:

- **Retry storms.** Many layers retrying multiply load on a dependency at its weakest point. Fix with single-layer retries and budgets.
- **Metastable failure.** The system is overloaded, retries keep it overloaded even after the original trigger is gone, and it does not recover until load is cut by hand. Retry budgets and load shedding are the defence.
- **Gray failure.** A dependency passes health checks but fails real requests, so the load balancer keeps sending traffic. Base health on real request outcomes, not only a ping endpoint.

## Common mistakes

- **No timeout, or the library default:** some clients wait forever, so one slow dependency holds threads until the process stalls. Set connect and request timeouts on every client explicitly.
- **Retrying at every layer:** attempts multiply, 3 per layer across 4 layers is 81. Retry at one layer and use a retry budget.
- **Backoff without jitter:** clients that failed together retry together in spikes. Use full jitter.
- **Retrying non-idempotent calls blindly:** a timed-out payment retried without a key can charge twice. Add idempotency keys stored in the same transaction as the effect.
- **Generating a new idempotency key on each retry:** the server sees each retry as a new operation, so the key does nothing. Generate the key once per user intent.

## In an interview

It comes up whenever one service calls another: "What if the payment provider is slow?" or "How do you avoid charging twice?"

A strong answer covers: timeouts derived from a latency budget and propagated as deadlines; retries only on idempotent or keyed operations, at one layer, with capped attempts, full jitter and a retry budget; idempotency keys stored atomically with the effect; and a circuit breaker plus bulkhead around each critical dependency, with a defined fallback.

Likely follow-ups:

- **"Why not just retry 5 times?"** Attempts multiply across layers and arrive when the dependency is weakest. More attempts rarely help after the second or third, and they can turn a brief fault into an outage.
- **"How do you choose the timeout value?"** From measured latency: a high percentile like p99.9 plus margin, capped by the remaining request deadline.
- **"A client times out on a payment. Did the payment happen?"** Unknown. The client retries with the same idempotency key; the server returns the original result if it happened, or performs it once if it did not.

## Practice

1. A request passes through 3 services before reaching a cache. Each of the 3 services makes up to 4 attempts. The cache is down. How many attempts does the cache see per request? What does it become if only the service nearest the cache retries, with a 10% retry budget?

> [!TIP]
> **Answer:** 4 × 4 × 4 = 64 attempts per request. With retries only at the last service and a 10% budget, the cache sees at most about 1.1 attempts per request in steady state, and once the budget is exhausted, close to 1.

2. Using full jitter with base 50 ms and cap 2 s, what range can the sleep before the fifth retry (n = 4) fall in, and what is its average? What about n = 7?

> [!TIP]
> **Answer:** For n = 4, the ceiling is min(2,000, 50 × 16) = 800 ms, so the sleep is uniform in [0, 800 ms] with an average of 400 ms. For n = 7, 50 × 128 = 6,400 ms exceeds the cap, so the range is [0, 2,000 ms] with an average of 1,000 ms.

## Recap

- Remote calls have three outcomes: success, failure and unknown. Design for unknown.
- Set timeouts from a latency budget, measure the dependency, and propagate an absolute deadline so no one works on abandoned requests.
- Attempts multiply across layers: a₁ × a₂ × … × aₙ. Retry at one layer, cap attempts, and use a retry budget.
- Use exponential backoff with full jitter: `sleep = random(0, min(cap, base × 2^n))`.
- Only retry idempotent operations; make the others idempotent with a key stored in the same transaction as the effect.
- Circuit breakers fail fast while a dependency recovers; bulkheads stop one dependency from eating all resources.
- Hedged requests cut tail latency for idempotent reads at the cost of a few percent extra load.

## Further reading

- [Timeouts, retries, and backoff with jitter (Amazon Builders' Library)](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/): how one large provider picks timeouts and limits retries in practice.
- [Exponential Backoff And Jitter (AWS Architecture Blog)](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/): the simulation that compares full, equal and decorrelated jitter.
- [Google SRE book: Handling Overload](https://sre.google/sre-book/handling-overload/): retry budgets, per-request retry limits and criticality-based load shedding.
- [Google SRE book: Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/): how retries, timeouts and queues turn a small fault into an outage.
- [The Tail at Scale (Dean and Barroso)](https://research.google/pubs/the-tail-at-scale/): why fan-out amplifies tail latency, and hedged and tied requests.
- [Designing robust and predictable APIs with idempotency (Stripe)](https://stripe.com/blog/idempotency): a first-party account of idempotency keys in a payments API.
