---
title: "Failure-injection drill"
slug: 11-failure-injection-drill
order: 11
stage: C
summary: "Run a small HTTP service and a resilient client in one script, inject latency, errors and an outage, observe timeouts, retries, a circuit breaker and a fallback, then write a mini postmortem."
level: advanced
estimatedMinutes: 75
status: draft
prerequisites: [15-partial-failure-timeouts-and-retries, 20-observability, 21-resilience-and-disaster-recovery]
tools: [python3, curl]
lastReviewed: 2026-11-29
---

## Goal

You will run a game-day drill on a system small enough to read in one sitting:

- A `pricing` service built on `http.server`, with a fault-injection endpoint.
- A client that uses a timeout, bounded retries with full jitter, a circuit breaker and a cached fallback.
- Six drill phases: baseline, added latency, partial errors, latency beyond the timeout, total outage and recovery.
- A comparison run *without* the breaker, to measure what the breaker saves.
- A mini postmortem written from your own measurements.

Background: [Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md), [Observability](../lessons/20-observability.md) and [Resilience and disaster recovery](../lessons/21-resilience-and-disaster-recovery.md).

## Setup

- Python 3.10+, standard library only. The drill takes about 20 to 25 seconds.
- Port 8099 on `127.0.0.1` must be free. Change `PORT` if it is not.
- Optional: `curl` to poke the service by hand.

Client settings:

| Setting | Value | Why |
|---|---|---|
| Timeout | 300 ms | Normal p99 is far below this. A slower response is treated as a failure. |
| Attempts | 3 | One try plus two retries, with full-jitter backoff of 0 to 50 ms, then 0 to 100 ms |
| Breaker | Opens when at least 80% of the last 50 attempts failed | Ignores scattered errors and trips on sustained failure |
| Cooldown | 1 s | After that, one probe request is allowed (half-open) |
| Fallback | Last known price | Stale but useful. The page still renders. |

Eight client threads each send a request, then wait 20 ms, in a loop.

## Steps

1. Save the script as `drill.py`. Read `CircuitBreaker` and `get_price` before you run anything. Predict each phase's `ok` percentage and its `server_hits` compared with `calls`.
2. Run `python3 drill.py`. Write down the output: it is the evidence for your postmortem.
3. Explain the `breaker transitions` line. How many half-open probes failed before the breaker closed?
4. Compare phase 4 with 4b, and phase 5 with 5b. Fill in this table:

   | | Client p50 | Server hits per call | User sees |
   |---|---|---|---|
   | +800 ms with breaker | | | |
   | +800 ms without breaker | | | |
   | Outage with breaker | | | |
   | Outage without breaker | | | |

5. Optional, by hand: start only the server. Comment out everything after `time.sleep(0.2)` in `__main__` and replace it with `time.sleep(600)`. Then, from another terminal:

   ```bash
   curl -s localhost:8099/price
   curl -s -X POST localhost:8099/admin/faults -d '{"latency_ms": 500}'
   curl -s -m 0.3 -w '\n%{http_code} %{time_total}\n' localhost:8099/price
   ```

6. Write the mini postmortem below for phase 4 (latency beyond the timeout), using your numbers.

```python
"""Failure-injection drill (Lab 11).

Starts a small HTTP "pricing" service on 127.0.0.1:8099 in a background thread,
then drives it with a client that uses timeouts, retries with jittered backoff,
a circuit breaker and a cached fallback. Faults are injected through
POST /admin/faults. Run:  python3 drill.py
"""
import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 8099
BASE = f"http://{HOST}:{PORT}"

# ---------------------------------------------------------------- service
FAULTS = {"latency_ms": 0, "error_rate": 0.0}
SERVER_HITS = {"count": 0}
hits_lock = threading.Lock()


class PricingHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):          # keep the console quiet
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass                            # client timed out and hung up

    def do_GET(self):
        if not self.path.startswith("/price"):
            return self._send(404, {"error": "not found"})
        with hits_lock:
            SERVER_HITS["count"] += 1
        if FAULTS["latency_ms"]:
            time.sleep(FAULTS["latency_ms"] / 1000)
        if random.random() < FAULTS["error_rate"]:
            return self._send(503, {"error": "injected failure"})
        self._send(200, {"item": "sku-1", "price_cents": 1999})

    def do_POST(self):
        if self.path != "/admin/faults":
            return self._send(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length", 0))
        FAULTS.update(json.loads(self.rfile.read(length) or b"{}"))
        self._send(200, FAULTS)


# ---------------------------------------------------------------- client
class CircuitOpen(Exception):
    pass


class CircuitBreaker:
    """Opens when >= `failure_ratio` of the last `window` attempts failed.

    While open, calls fail fast. After `cooldown_s` one probe is allowed
    (half-open): success closes the breaker, failure re-opens it.
    """

    def __init__(self, window=50, failure_ratio=0.8, cooldown_s=1.0):
        self.window, self.failure_ratio, self.cooldown_s = window, failure_ratio, cooldown_s
        self.state, self.opened_at = "closed", 0.0
        self.outcomes = deque(maxlen=window)       # True = failure
        self.transitions = []
        self.lock = threading.Lock()

    def _move(self, new):
        if new != self.state:
            self.transitions.append(f"{self.state}->{new}")
            self.state = new

    def before_call(self):
        with self.lock:
            if self.state == "open":
                if time.monotonic() - self.opened_at >= self.cooldown_s:
                    self._move("half-open")          # let one probe through
                else:
                    raise CircuitOpen()
            elif self.state == "half-open":
                raise CircuitOpen()                  # a probe is already in flight

    def on_success(self):
        with self.lock:
            self.outcomes.append(False)
            if self.state == "half-open":
                self.outcomes.clear()
                self._move("closed")

    def on_failure(self):
        with self.lock:
            self.outcomes.append(True)
            full = len(self.outcomes) == self.window
            too_many = full and sum(self.outcomes) >= self.failure_ratio * self.window
            if self.state == "half-open" or (self.state == "closed" and too_many):
                self._move("open")
                self.opened_at = time.monotonic()


breaker = CircuitBreaker()
TIMEOUT_S = 0.3
MAX_ATTEMPTS = 3
LAST_GOOD = {"price_cents": 1999}       # stale-but-useful fallback


def fetch_once():
    with urllib.request.urlopen(f"{BASE}/price?item=sku-1", timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read())


def get_price(use_breaker=True, use_retries=True):
    """Returns (outcome, value). outcome is ok | fallback."""
    attempts = MAX_ATTEMPTS if use_retries else 1
    for attempt in range(attempts):
        try:
            if use_breaker:
                breaker.before_call()
            value = fetch_once()
            if use_breaker:
                breaker.on_success()
            return "ok", value
        except CircuitOpen:
            break                                    # fail fast, do not retry
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if use_breaker:
                breaker.on_failure()
            if attempt + 1 < attempts:
                time.sleep(random.uniform(0, 0.05 * 2 ** attempt))   # full jitter
    return "fallback", LAST_GOOD


def set_faults(**faults):
    req = urllib.request.Request(f"{BASE}/admin/faults", data=json.dumps(faults).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=2).read()


def run_phase(name, seconds, concurrency=8, **kwargs):
    results, lat = {"ok": 0, "fallback": 0}, []
    lock = threading.Lock()
    hits_before = SERVER_HITS["count"]
    stop = time.monotonic() + seconds

    def loop():
        while time.monotonic() < stop:
            t0 = time.perf_counter()
            outcome, _ = get_price(**kwargs)
            dt = (time.perf_counter() - t0) * 1000
            with lock:
                results[outcome] += 1
                lat.append(dt)
            time.sleep(0.02)                         # ~50 req/s per user, think time

    threads = [threading.Thread(target=loop) for _ in range(concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    lat.sort()
    total = results["ok"] + results["fallback"]
    hits = SERVER_HITS["count"] - hits_before
    p = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))]
    print(f"{name:<26} calls={total:>4} ok={results['ok'] / total:>6.1%} "
          f"fallback={results['fallback'] / total:>6.1%} p50={p(0.5):>6.1f}ms p99={p(0.99):>6.1f}ms "
          f"server_hits={hits:>4} breaker={breaker.state}")


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), PricingHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.2)

    print(f"timeout={TIMEOUT_S * 1000:.0f}ms attempts={MAX_ATTEMPTS} breaker opens at "
          f"{breaker.failure_ratio:.0%} of last {breaker.window} attempts, cooldown={breaker.cooldown_s}s\n")
    set_faults(latency_ms=0, error_rate=0.0)
    run_phase("1 baseline", 2)
    set_faults(latency_ms=150, error_rate=0.0)
    run_phase("2 +150ms latency", 2)
    set_faults(latency_ms=0, error_rate=0.5)
    run_phase("3 50% errors", 2)
    set_faults(latency_ms=800, error_rate=0.0)
    run_phase("4 +800ms (> timeout)", 3)
    set_faults(latency_ms=0, error_rate=1.0)
    run_phase("5 total outage", 2)
    set_faults(latency_ms=0, error_rate=0.0)
    run_phase("6 recovery", 3)
    print(f"\nbreaker transitions: {', '.join(breaker.transitions)}")

    print("\n--- Same faults without the breaker (timeouts + retries only) ---")
    set_faults(latency_ms=800, error_rate=0.0)
    run_phase("4b +800ms, no breaker", 3, use_breaker=False)
    set_faults(latency_ms=0, error_rate=1.0)
    run_phase("5b outage, no breaker", 2, use_breaker=False)
    set_faults(latency_ms=0, error_rate=0.0)
    server.shutdown()
```

### Mini postmortem template

Write about one page. Keep it blameless: describe systems and decisions, not people.

```markdown
# Postmortem: pricing latency above client timeout (drill)

**Date / duration:** <phase start> to <phase end> (<seconds>)
**Impact:** <% of price lookups served from fallback>, <estimated users affected>, prices up to <staleness> old
**Detection:** <how would we have noticed? which metric, which alert, how fast?>

## Timeline
- T+0s   fault injected: +800 ms latency on /price
- T+?s   breaker opened (evidence: transitions line)
- ...
- T+?s   fault removed; breaker closed after <n> probes

## What went well
## What went wrong
## Where we got lucky
## Action items
| Action | Type (prevent/detect/mitigate) | Owner | Due |
```

## Expected results

Thread timing makes every run a little different. A representative run:

```text
timeout=300ms attempts=3 breaker opens at 80% of last 50 attempts, cooldown=1.0s

1 baseline                 calls= 416 ok=100.0% fallback=  0.0% p50=   9.4ms p99=  68.6ms server_hits= 416 breaker=closed
2 +150ms latency           calls=  90 ok=100.0% fallback=  0.0% p50= 160.3ms p99= 205.4ms server_hits=  90 breaker=closed
3 50% errors               calls= 206 ok= 88.3% fallback= 11.7% p50=  28.6ms p99= 353.5ms server_hits= 340 breaker=closed
4 +800ms (> timeout)       calls= 782 ok=  0.0% fallback=100.0% p50=   0.0ms p99= 951.9ms server_hits=  25 breaker=open
5 total outage             calls= 772 ok=  0.0% fallback=100.0% p50=   0.0ms p99=   0.3ms server_hits=   2 breaker=open
6 recovery                 calls= 782 ok= 83.8% fallback= 16.2% p50=   1.7ms p99=  93.0ms server_hits= 655 breaker=closed

breaker transitions: closed->open, open->half-open, half-open->open, open->half-open, half-open->open, open->half-open, half-open->open, open->half-open, half-open->closed

--- Same faults without the breaker (timeouts + retries only) ---
4b +800ms, no breaker      calls=  28 ok=  0.0% fallback=100.0% p50= 983.6ms p99=1038.5ms server_hits=  84 breaker=closed
5b outage, no breaker      calls= 164 ok=  0.0% fallback=100.0% p50=  77.5ms p99= 337.8ms server_hits= 490 breaker=closed
```

Ranges to check against:

- **1 baseline**: 100% ok, p50 1 to 15 ms, `server_hits` equal to `calls`.
- **2 +150 ms**: 100% ok, p50 about 160 to 175 ms. The latency is under the timeout, so it simply passes through to the user. No retries, no breaker activity.
- **3 50% errors**: about 85 to 90% ok. Three attempts succeed with probability `1 - 0.5^3 = 87.5%`. `server_hits` is about 1.6 to 1.8 times `calls`. Retries hide the errors from users but nearly double the load on a struggling service. The breaker stays closed, because the failure ratio (about 50%) is below its 80% threshold.
- **4 +800 ms**: 0% ok, 100% fallback. The first calls each wait 3 × 300 ms (p99 about 1 s). Within about 50 failed attempts the breaker opens, and from then on calls fail fast (p50 about 0 ms). `server_hits` falls to a few dozen.
- **5 total outage**: the breaker is already open. `server_hits` is 1 to 3 (only the half-open probes).
- **6 recovery**: 60 to 85% ok. The first second or so is still fallback, until the next probe succeeds. Then the breaker closes and traffic returns to normal.
- **4b without breaker**: every call takes about 1 s (three 300 ms timeouts plus backoff), and `server_hits` is about 3 times `calls`. Users wait a second for a fallback they could have had at once.
- **5b without breaker**: every call makes 3 attempts. `server_hits` is about 3 times `calls`, all of them wasted.

## Break it

1. **Retry without a timeout.** Set `TIMEOUT_S = None`. In phase 4, each call now waits the full 800 ms, and the threads pile up. In a real server, this exhausts the thread or connection pool, and callers further up start timing out: a cascading failure.
2. **Breaker too sensitive.** Set `failure_ratio=0.3`. Phase 3 (50% errors) now trips the breaker. Users get stale prices although retries would have succeeded 87.5% of the time. Tune breakers against real error patterns.
3. **No fallback.** Make `get_price` raise when it would return the fallback. Count how many page renders would fail in each phase. A breaker without a fallback turns slow failures into fast failures. That helps the system, but users still see errors.
4. **Retry non-idempotent calls.** Imagine `/price` is `POST /orders`. Which phases would create duplicate orders? (Phase 4: the server finishes its 800 ms of work after the client gave up, and then the client retries.) Lab 06 shows the fix.

## Reflection

- Which phase would a dashboard of "error rate only" miss entirely? What metric would catch it?
- The breaker saved server load in phases 4 and 5. What did it cost in phase 6?
- Choose the client timeout for a dependency whose p99 is 120 ms and p99.9 is 400 ms, inside a page with a 1 s budget and three dependency calls in sequence.
- Which of these protections belong in a shared client library, and which in each service?

## Solution notes

- Phase 2 shows the blind spot: no errors, but user latency more than tripled. Track latency SLIs (p50, p99) per dependency, not only error rates, and alert on latency burn as well ([SLOs and reliability engineering](../lessons/19-slos-and-reliability-engineering.md)).
- The breaker's cost is recovery lag. After the dependency heals, users keep getting fallbacks until a probe succeeds: up to one cooldown, plus extra cooldowns for each failed probe. Shorter cooldowns recover faster but probe a sick service more often.
- Timeout choice: three sequential calls in 1 s leave about 300 ms each with some slack. A 250 to 300 ms timeout sits above p99 (120 ms), so false timeouts stay well under 1%. It is below p99.9 (400 ms), so about 0.1% of calls time out and can retry once if the budget allows. Pass the remaining deadline downstream so that inner calls do not outlive the request.
- Shared library: timeouts, retry with jitter and budgets, breakers, deadline propagation and metrics. That gives consistent behaviour and one place to fix bugs. Per service: fallback logic (only the service knows what "good enough" means) and the timeout values (they depend on each dependency's latency profile).
- A good drill postmortem includes the evidence (the output), names what the system did automatically, and ends with 2 to 4 concrete actions. Example: add a latency SLO alert for pricing, page on breaker state "open" lasting more than 1 minute, and show price staleness in the UI when the fallback is used.
