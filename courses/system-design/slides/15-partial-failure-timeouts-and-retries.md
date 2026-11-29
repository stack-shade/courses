---
theme: default
title: "Partial Failure, Timeouts and Retries"
info: "StackShade · System Design · Lesson 15"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/15-partial-failure-timeouts-and-retries.md
---

# Partial Failure, Timeouts and Retries

Lesson 15 · Stage C · Distributed systems and resilience

<!-- Say: Welcome to Stage C. Everything from here on assumes the network can lose, delay or duplicate your messages. We start with the most basic question: what do you do when a call does not come back? -->

---

# One slow disk, whole storefront down

<v-clicks>

- Payment calls: 40 ms normally, 1 in 20 now takes 8 s
- Checkout has no timeout, so 200 threads block
- Health checks fail, load balancer drains checkout
- Home page calls checkout, so the home page fails too

</v-clicks>

<!-- Say: Nothing crashed in this story. One machine got slow and the caller had no rules for waiting. That is what partial failure looks like in practice. -->

---

# The third outcome

A local call returns or throws. A remote call can also go **silent**.

<v-clicks>

- Request lost
- Server crashed before the work
- Server crashed after the work
- Server is slow
- Response lost

</v-clicks>

From the caller, all five look identical.

<!-- Say: A timeout is a guess, not a detection. When it fires you do not know whether the work happened. Every pattern today follows from that. -->

---

# Fallacies of distributed computing

- The network is reliable
- Latency is zero
- Bandwidth is infinite
- The network is secure
- Topology does not change
- There is one administrator
- Transport cost is zero
- The network is homogeneous

<!-- Say: These are the eight assumptions attributed to Peter Deutsch and colleagues at Sun. Timeouts exist because of the first two. Keep this list in mind when you review a design. -->

---

# Choosing a timeout

<v-clicks>

1. Measure p50, p99, p99.9 under normal load
2. Pick an acceptable false-timeout rate (p99.9 means about 0.1%)
3. Add headroom for new TLS connections and DNS
4. Check it fits the caller's end-to-end deadline

</v-clicks>

Example: p99.9 = 260 ms, plus 30 ms headroom, gives a **300 ms** timeout.

<!-- Say: Too long and you exhaust threads. Too short and you fail good requests and multiply load with retries. Also set a separate, short connect timeout. -->

---

# Exponential backoff

`wait = min(cap, base × 2^attempt)`

base 100 ms, cap 5 s:

| Attempt | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| Wait (ms) | 100 | 200 | 400 | 800 | 1,600 | 3,200 | 5,000 |

<!-- Say: Backoff gives a struggling server time. But if a thousand clients failed together, they all wait the same amount and collide again. That is why we need jitter. -->

---

# Jitter: three flavours

| Variant | Sleep |
|---|---|
| Full | `random(0, min(cap, base × 2^n))` |
| Equal | `t/2 + random(0, t/2)` |
| Decorrelated | `min(cap, random(base, prev × 3))` |

Full jitter is the usual default: least total server work.

<!-- Say: All three break synchronisation. Full jitter spreads retries the widest. Equal jitter guarantees at least half the wait. Decorrelated grows from the previous sleep rather than the attempt count. Lab 08 lets you measure the difference. -->

---

# Retry storms multiply

```mermaid
flowchart LR
  U[User request] --> G["Gateway x3"]
  G --> S["Service x3"]
  S --> D["DB client x3"]
  D --> DB[("Database: up to 27 calls")]
```

3 attempts per layer, 3 layers: `3^3 = 27` calls per user request.

<!-- Say: Notice that the amplification lands on the component that is already failing. That keeps it failing after the original cause is gone, which is a metastable failure. -->

---

# Containing retries

<v-clicks>

- **Retry at one layer**, inner layers fail fast
- **Retry budget**: retries at most 10% of recent requests
- **Retry only transient errors**: timeouts, resets, `429`, `503`
- Honour `Retry-After`

</v-clicks>

2,000 rps with a 10% budget: worst case 2,200 rps, not 6,000.

<!-- Say: A budget is the single most effective guard. In normal times it is never used. During an outage it caps extra load at ten percent. -->

---

# Circuit breaker

```mermaid
stateDiagram-v2
  [*] --> Closed
  Closed --> Open: failure rate over threshold
  Open --> HalfOpen: cool-down expires
  HalfOpen --> Closed: probes succeed
  HalfOpen --> Open: probe fails
```

<!-- Say: Closed passes calls through and counts failures. Open fails fast and serves a fallback. Half-open lets a few probes test recovery. The point is to stop waiting on something that is clearly sick. -->

---

# Deadlines, not just timeouts

<v-clicks>

- Timeout: "I will wait 300 ms for this call"
- Deadline: "the user request ends at 12:00:00.800"
- Each hop subtracts its own time and forwards what is left
- Downstream stops work the caller already abandoned

</v-clicks>

<!-- Say: gRPC carries deadlines in metadata for you. Without propagation, inner services keep computing answers nobody will read. -->

---

# Idempotency makes retries safe

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: POST /charges key=K1
  S--xC: response lost
  C->>S: retry key=K1
  S-->>C: stored result, no second charge
```

Store `key → result` atomically with the side effect. Keep keys longer than the retry window.

<!-- Say: The client creates one key per logical operation and sends it on every attempt. Reject a repeated key that comes with different parameters. -->

---

# Worked example

Page budget 800 ms, inventory 200 ms, render 100 ms: **500 ms** for recommendations.

<v-clicks>

- Timeout 300 ms; first attempt fails at 300 ms
- Jittered wait 60 ms
- Retry gets the remaining `500 − 360 = 140 ms`
- p99 = 120 ms, so most healthy retries still fit

</v-clicks>

<!-- Say: The retry timeout comes from the remaining deadline, not a fixed number. That is the difference between a design that respects the user's time and one that does not. -->

---

# Recap

- No response is ambiguous: never treat a timeout as "it did not happen"
- Timeouts from percentiles, checked against the deadline
- Backoff + full jitter + retry budget, at one layer
- Circuit breakers fail fast and protect the dependency
- Propagate deadlines; make state changes idempotent

<!-- Say: If you remember one sentence: retries are a load multiplier, so budget them and make them safe. -->

---

# Next

**Lesson 16: Consistency models**

Practise now: Lab 08, Retries, backoff and jitter

<!-- Say: Next we ask a different question. When several replicas hold the same data, what exactly can a reader expect to see? -->
