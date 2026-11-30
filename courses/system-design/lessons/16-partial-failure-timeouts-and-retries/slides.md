---
title: "Partial failure, timeouts and retries"
subtitle: "Module 4: Distributed systems"
---

<!-- layout: title -->
# Partial failure, timeouts and retries
How to call a service that might be slow, dead, or already done.

???
In this lesson we look at what changes when a function call crosses a network. We will set timeouts from budgets, retry without causing a storm, make repeats harmless, and contain a sick dependency.

---

<!-- layout: numbers -->
# One slow dependency, one dead service
- **8 s** per payment call during a database stall
- **100 req/s** payment-bound traffic
- **800 threads** needed by Little's law
- **200 threads** available, so everything stalls

???
Nothing crashed here. The payment calls just got slow. With no timeout, the checkout service needs eight hundred threads and has two hundred, so within seconds it stops answering every request, even ones that never touch payments.

---

<!-- layout: diagram -->
# Three outcomes, not two
```mermaid
flowchart LR
    C[Caller] -->|"request lost?"| S[Server]
    S -->|"crashed mid-work?"| D[(Effect)]
    S -->|"reply lost?"| C
    C -.-> Q{"Dead, slow or done?"}
```
Every failure looks the same to the caller: silence.

???
A remote call can succeed, fail, or end in unknown. The caller cannot tell a lost request from a lost reply. That unknown state is why every remote call needs a timeout, a retry policy, and a way to make repeats harmless.

---

<!-- layout: section -->
# Timeouts
Decide how long silence is allowed to last.

???
The first decision is how long to wait. Too long and slow calls eat your resources. Too short and you fail healthy calls and trigger extra retries.

---

<!-- layout: bullets -->
# Set timeouts from a latency budget
- Start from the user target, for example **1,000 ms p99**
- Give each hop a slice and keep a reserve
- Per-attempt timeout near the dependency's **p99.9 plus margin**
- Never exceed the time left in the request

???
Work backwards from what the user is promised. Measure each dependency and set its timeout near a high percentile, so only about one healthy call in a thousand times out. Then cap that by whatever budget is left.

---

<!-- layout: code -->
# Propagate a deadline, not a fixed timeout
```text
# edge sets an absolute deadline and passes it down
attempt_timeout = min(dependency_timeout,
                      deadline - now - local_work)
if attempt_timeout < typical_latency:
    fail fast    # nobody is waiting for the answer
```

???
A fixed per-hop timeout keeps working after the caller has given up. A deadline travels with the request, and each hop computes how much time is really left. If there is not enough, it fails fast, which is the cheapest load shedding you can do.

---

<!-- layout: section -->
# Retries
Absorb transient faults without amplifying them.

???
Many faults are brief, so one retry often succeeds. But retries arrive exactly when the dependency is weakest, so they need limits.

---

<!-- layout: numbers -->
# Retries multiply across layers
- **3 × 3 × 3 × 3 = 81** attempts at the bottom per click
- **1,000 clicks/s** becomes **81,000 attempts/s**
- **1.1⁴ ≈ 1.46×** with a 10% retry budget per layer

???
If each of four layers makes three attempts, the failing database sees the product: eighty-one attempts per user action. A retry budget, where retries must stay under ten percent of requests, caps each layer at one point one times load. Better still, retry at one layer only.

---

<!-- layout: anim -->
# Watch the attempts multiply

```anim
{
  "type": "bars",
  "title": "Attempts reaching each hop",
  "unit": "attempts",
  "max": 81,
  "frames": [
    { "bars": [{ "label": "Gateway", "value": 3 }], "caption": "The app makes 3 attempts." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }], "caption": "The gateway triples them: 9." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }, { "label": "Payment service", "value": 27 }], "caption": "Checkout triples again: 27." },
    { "bars": [{ "label": "Gateway", "value": 3 }, { "label": "Checkout", "value": 9 }, { "label": "Payment service", "value": 27 }, { "label": "Payment DB", "value": 81 }], "highlight": ["Payment DB"], "caption": "The database sees 81 per click." }
  ]
}
```

Each layer multiplies the load of the layer above.

???
The app makes three attempts at the gateway. The gateway retries each of those three times, so nine reach checkout. Checkout does the same, so twenty-seven reach the payment service. The database at the bottom sees eighty-one attempts for a single click.

---

<!-- layout: code -->
# Exponential backoff with full jitter
```text
ceiling = min(cap, base × 2^n)   # n = 0 for first retry
sleep   = random_uniform(0, ceiling)

# base 100 ms, cap 10 s
# n=0: [0, 100]  n=1: [0, 200]  n=2: [0, 400] ms
```

???
Backoff grows the wait after each failure. Full jitter picks a random point between zero and that ceiling, so clients that failed together do not retry together. In Brooker's simulation, full jitter did far less total work than backoff without jitter.

---

<!-- layout: anim -->
# Backoff doubles the wait

```anim
{
  "type": "array",
  "title": "Backoff waits in ms, base 100 ms",
  "frames": [
    { "values": ["100", "-", "-", "-", "-"], "pointers": { "n": 0 }, "highlight": [0], "caption": "First retry waits 100 ms." },
    { "values": ["100", "200", "400", "-", "-"], "pointers": { "n": 2 }, "highlight": [2], "caption": "By n = 2 the wait is 400 ms." },
    { "values": ["100", "200", "400", "800", "1600"], "pointers": { "n": 4 }, "done": [0, 1, 2, 3, 4], "caption": "By n = 4 it is 1,600 ms." }
  ]
}
```

Full jitter then picks a random sleep below each ceiling.

???
The first retry waits the base of one hundred milliseconds. Each later retry doubles the wait, so the third retry waits four hundred. By the fifth retry the wait is one point six seconds, and it keeps doubling until the ten second cap. Without jitter every client follows this exact schedule, which is why we randomise it.

---

<!-- layout: bullets -->
# What to retry
- Connection refused before sending: **yes**
- 503 or 429 with `Retry-After`: **yes, after the delay**
- Timeout: **only if idempotent**
- 400, 403, 404, 409, 422: **never**

???
Retry failures that are likely transient and where the request clearly did not take effect. A timeout is unknown, so retry it only if the operation is idempotent. Client errors will fail the same way every time.

---

<!-- layout: diagram -->
# Idempotency keys make repeats harmless
```mermaid
sequenceDiagram
    participant C as Client
    participant S as API
    C->>S: POST /charges key=K1
    S--xC: reply lost
    C->>S: retry key=K1
    S-->>C: stored result, no second charge
```
Store the key in the same transaction as the effect.

???
The client creates one key per user intent and reuses it on every retry. The server inserts the key with a unique constraint in the same transaction as the charge. A repeat finds the key and returns the stored response instead of charging again.

---

<!-- layout: section -->
# Containing failure
Stop one sick dependency from taking everything down.

???
Timeouts and retries handle single calls. Now we protect the caller when a dependency stays unhealthy for seconds or minutes.

---

<!-- layout: diagram -->
# Circuit breaker states
```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failure rate over threshold
    Open --> HalfOpen: cool-down elapsed
    HalfOpen --> Closed: trials succeed
    HalfOpen --> Open: a trial fails
```

???
Closed passes calls and counts failures over a window with a minimum call count. Open fails fast, often with a fallback, so the dependency can recover. Half-open lets a few trial calls through to decide whether to close again.

---

<!-- layout: compare -->
# Timeout versus bulkhead
## Timeout
- Bounds **how long** a call holds a thread
- 100 req/s × 0.5 s = 50 threads
- Still shares one pool
## Bulkhead
- Bounds **how many** threads a dependency gets
- Payment capped at 40 of 200
- Other features keep working

???
These two answer different questions. The timeout limits duration, the bulkhead limits concurrency. Together they guarantee one slow dependency can only consume its own slice, and you reject quickly when that slice is full.

---

<!-- layout: bullets -->
# Hedged requests for tail latency
- Fan-out to 100 servers: **63%** of requests hit a 1% tail
- After p95 delay, send a second copy elsewhere
- Use the first reply, cancel the other
- Only for idempotent reads with spare capacity

???
One minus zero point nine nine to the hundredth is about sixty-three percent, so fan-out turns rare slowness into the common case. Hedging at the ninety-fifth percentile adds at most about five percent load. Never hedge writes, and never hedge when the slowness is overload.

---

<!-- layout: numbers -->
# Worked example: the fix
- **54,000 → 2,200** database attempts per second
- **350 ms** per-attempt timeout from a p99.9 of 300 ms
- **80** bulkhead slots per instance for one dependency

???
In the food delivery example, removing retries from all layers but one, adding a retry budget, deriving timeouts from the deadline, and adding a bulkhead turned a retry storm into a contained failure. The rest of the app kept working.

---

<!-- layout: quiz -->
# Four layers each make 3 attempts. How many reach a dead database?
- 12
- 27
- 81 (correct)
- 3

???
Attempts multiply, they do not add. Three times three times three times three is eighty-one. That is why you retry at one layer and use a budget.

---

<!-- layout: recap -->
# Recap
- Remote calls can succeed, fail, or end **unknown**
- Timeouts come from latency budgets; propagate **deadlines**
- Retry at one layer, cap attempts, use a **retry budget**
- Full jitter: `random(0, min(cap, base × 2^n))`
- Idempotency keys stored atomically with the effect
- Breakers and bulkheads contain a sick dependency

???
That is the toolkit for partial failure. Next lesson we look at time itself, and why you cannot use wall clocks to decide what happened first.
