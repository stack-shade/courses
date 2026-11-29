---
title: "Queue workers, retries and dead letters"
slug: 06-queue-workers-and-retries
order: 6
stage: B
summary: "Build a thread-based job queue with failing handlers, bounded retries with backoff, a dead-letter queue and idempotency keys, then prove that duplicates do not double-charge."
level: intermediate
estimatedMinutes: 50
status: draft
prerequisites: [11-asynchronous-processing]
tools: [python3]
lastReviewed: 2026-11-29
---

## Goal

You will build the moving parts of [Asynchronous processing](../lessons/11-asynchronous-processing.md) in about 150 lines:

- A work queue consumed by several worker threads.
- Transient failures (timeouts) and permanent failures (poison messages).
- Bounded retries with exponential backoff.
- A dead-letter queue (DLQ) for jobs that exhaust their retries.
- Idempotency keys, so at-least-once delivery does not cause double side effects.

The side effect is "charge a customer". Charging twice is the bug you must prevent.

## Setup

- Python 3.10+, standard library only. Runtime is under 2 seconds.

Parameters at the top of the script:

| Name | Default | Meaning |
|---|---|---|
| `NUM_JOBS` | 200 | Distinct orders to charge |
| `DUPLICATE_RATE` | 0.10 | Fraction of orders published twice, as a broker with at-least-once delivery would |
| `TRANSIENT_FAIL_RATE` | 0.20 | Chance that one attempt fails with a timeout |
| `POISON_RATE` | 0.02 | Fraction of orders whose payload always fails |
| `MAX_ATTEMPTS` | 4 | Attempts before a job goes to the DLQ |
| `USE_IDEMPOTENCY` | True | Check the idempotency key before charging |

## Steps

1. Save the script as `queue_workers.py` and run `python3 queue_workers.py`.
2. Check the invariant: `double charges` must be `0`, and `charged total` must equal `expected total` minus the amounts of any good jobs that ended in the DLQ.
3. Set `USE_IDEMPOTENCY = False` and run again. Count the double charges.
4. Set `TRANSIENT_FAIL_RATE = 0.6`. How many good jobs now reach the DLQ? Raise `MAX_ATTEMPTS` to 8 and compare.
5. Write a `replay_dlq()` function that puts DLQ jobs back on the work queue after you "fix" the poison payloads (set `job.poison = False`, `job.attempts = 0`). Run it and confirm that nothing is charged twice.
6. Move the failure *after* the side effect: in `handle`, call `ledger.charge(job)` first, then raise `TimeoutError` 20% of the time. With idempotency on, does the retry double-charge? With it off?

```python
"""Queue workers, retries, dead-letter queue and idempotency (Lab 06)."""
import queue
import random
import threading
import time
from dataclasses import dataclass, field

random.seed(3)

NUM_JOBS = 200
DUPLICATE_RATE = 0.10       # 10% of jobs are published twice (at-least-once delivery)
TRANSIENT_FAIL_RATE = 0.20  # each attempt fails 20% of the time
POISON_RATE = 0.02          # 2% of jobs always fail (bad payload)
MAX_ATTEMPTS = 4
NUM_WORKERS = 4
USE_IDEMPOTENCY = True      # flip to False in "Break it"


@dataclass
class Job:
    idempotency_key: str
    amount_cents: int
    poison: bool = False
    attempts: int = 0
    errors: list = field(default_factory=list)


class Ledger:
    """The side effect we must not duplicate: charging a customer."""
    def __init__(self):
        self.lock = threading.Lock()
        self.charges = []                 # list of (key, amount)
        self.processed_keys = set()       # idempotency store

    def charge(self, job):
        with self.lock:
            if USE_IDEMPOTENCY and job.idempotency_key in self.processed_keys:
                return "duplicate-skipped"
            # Record key and effect in the same critical section (same transaction in a real DB).
            self.processed_keys.add(job.idempotency_key)
            self.charges.append((job.idempotency_key, job.amount_cents))
            return "charged"


work_q: "queue.Queue[Job | None]" = queue.Queue()
dlq: "queue.Queue[Job]" = queue.Queue()
ledger = Ledger()
stats = {"attempts": 0, "retries": 0, "duplicates_skipped": 0, "succeeded": 0}
stats_lock = threading.Lock()


def handle(job):
    """Simulated handler: may fail before the side effect."""
    time.sleep(0.001)
    if job.poison:
        raise ValueError("malformed payload")
    if random.random() < TRANSIENT_FAIL_RATE:
        raise TimeoutError("downstream timeout")
    return ledger.charge(job)


def worker():
    while True:
        job = work_q.get()
        if job is None:
            work_q.task_done()
            return
        job.attempts += 1
        with stats_lock:
            stats["attempts"] += 1
        try:
            result = handle(job)
            with stats_lock:
                if result == "duplicate-skipped":
                    stats["duplicates_skipped"] += 1
                else:
                    stats["succeeded"] += 1
        except Exception as exc:          # noqa: BLE001 - a worker must not die
            job.errors.append(f"{type(exc).__name__}: {exc}")
            if job.attempts >= MAX_ATTEMPTS:
                dlq.put(job)
            else:
                with stats_lock:
                    stats["retries"] += 1
                backoff = 0.002 * 2 ** (job.attempts - 1)   # 2, 4, 8 ms
                threading.Timer(backoff, work_q.put, args=(job,)).start()
        finally:
            work_q.task_done()


def main():
    expected_total = 0
    published = 0
    good_keys = set()
    for i in range(NUM_JOBS):
        key = f"order-{i:04d}"
        amount = random.randint(100, 10_000)
        poison = random.random() < POISON_RATE
        if not poison:
            expected_total += amount
            good_keys.add(key)
        copies = 2 if random.random() < DUPLICATE_RATE else 1
        for _ in range(copies):            # each copy is an independent delivery
            work_q.put(Job(key, amount, poison))
            published += 1

    threads = [threading.Thread(target=worker) for _ in range(NUM_WORKERS)]
    for t in threads:
        t.start()

    # Wait until the queue is empty AND no retry timers are pending.
    while True:
        work_q.join()
        time.sleep(0.05)
        if work_q.unfinished_tasks == 0 and threading.active_count() == 1 + NUM_WORKERS:
            break
    for _ in threads:
        work_q.put(None)
    for t in threads:
        t.join()

    charged_total = sum(a for _, a in ledger.charges)
    keys = [k for k, _ in ledger.charges]
    double_charged = len(keys) - len(set(keys))
    print(f"idempotency enabled : {USE_IDEMPOTENCY}")
    print(f"messages published  : {published} ({published - NUM_JOBS} duplicates)")
    print(f"handler attempts    : {stats['attempts']}")
    print(f"retries scheduled   : {stats['retries']}")
    print(f"succeeded           : {stats['succeeded']}")
    print(f"duplicates skipped  : {stats['duplicates_skipped']}")
    print(f"dead-lettered       : {dlq.qsize()}")
    print(f"double charges      : {double_charged}")
    print(f"expected total      : {expected_total:,} cents")
    print(f"charged total       : {charged_total:,} cents")
    print(f"good jobs never charged: {len(good_keys - set(keys))}")
    while not dlq.empty():
        job = dlq.get()
        reason = "poison" if job.poison else "retries exhausted"
        print(f"  DLQ {job.idempotency_key} after {job.attempts} attempts ({reason}): {job.errors[-1]}")


if __name__ == "__main__":
    main()
```

## Expected results

Worker threads share one random generator, so counts change a little between runs. A typical run with the defaults:

```text
idempotency enabled : True
messages published  : 222 (22 duplicates)
handler attempts    : 304
retries scheduled   : 82
succeeded           : 197
duplicates skipped  : 22
dead-lettered       : 3
double charges      : 0
expected total      : 980,945 cents
charged total       : 980,945 cents
good jobs never charged: 0
  DLQ order-0029 after 4 attempts (poison): ValueError: malformed payload
  DLQ order-0097 after 4 attempts (poison): ValueError: malformed payload
  DLQ order-0148 after 4 attempts (poison): ValueError: malformed payload
```

Ranges to check against:

- `messages published`: always `222 (22 duplicates)` (it is decided before the threads start).
- `handler attempts`: about 300. Each attempt fails with probability 0.2, so the expected number of attempts per message is about `1 / 0.8 = 1.25`, plus 4 for each poison message.
- `dead-lettered`: 3 to 6. Usually 3 poison messages plus 0 to 2 good messages that failed 4 times in a row (`0.2^4 = 0.16%` per message).
- `double charges`: `0` with idempotency on. With it off: about 20 to 22, one for each duplicate delivery that succeeded. The charged total is about 9% too high.
- `good jobs never charged`: 0 or 1. Each one is a lost charge sitting in the DLQ. That is why a DLQ needs an owner, an alert and a replay tool.

Step 6 with idempotency **off**: about 80 to 100 extra charges. They come from duplicate deliveries and from retries after a charge that had already succeeded before the worker reported failure. With idempotency **on**: 0 double charges.

## Break it

1. **Check-then-act race.** Split `Ledger.charge` into two critical sections: first check `processed_keys` under the lock, release it, call `time.sleep(0.001)` to widen the gap, then record the key and the charge under the lock again. Increase `DUPLICATE_RATE` to 0.5 and `NUM_WORKERS` to 16. About 50 to 70 double charges come back, because two workers both pass the check before either one records the key. A real system needs a unique constraint or one transaction that does both.
2. **Retry without backoff.** Replace `threading.Timer(backoff, ...)` with an immediate `work_q.put(job)`. With a real downstream service under load, instant retries add load at the worst moment (lab 08 measures this).
3. **Unbounded retries.** Set `MAX_ATTEMPTS = 10**9`. The poison messages circulate for ever and the program never ends. That is a poison-message loop.
4. **Crash between effect and ack.** Imagine the process dies after `ledger.charge` and before the broker records the acknowledgement. The broker redelivers. Without idempotency the customer pays twice. With it, the second delivery is skipped. This is why "exactly once" in practice means at-least-once delivery plus idempotent processing.

## Reflection

- Which errors should be retried and which should go straight to the DLQ? Classify: timeout, HTTP 429, HTTP 400, `ValueError` from parsing, database deadlock.
- Where does the idempotency store live in production, and how long must it keep keys?
- The DLQ grows by 50 messages per hour after a bad deploy. What should the on-call engineer do, in order?
- How does ordering interact with retries? If job A fails and is retried after job B for the same customer, does that matter for charges? For "change email address" events?

## Solution notes

- Retry transient errors: timeouts, 429 and 503 (honour `Retry-After`), deadlocks and connection resets. Do not retry permanent errors such as 400, validation errors and parsing errors: send them to the DLQ at once with the error attached. Retrying them wastes capacity and delays the alert.
- Store the idempotency key in the same database transaction as the side effect, with a unique constraint, such as `INSERT INTO charges (idempotency_key, ...)` that fails on a duplicate. Keep keys at least as long as the longest possible redelivery window, including manual DLQ replays: often days to weeks.
- DLQ runbook: (1) stop the bleeding by rolling back the deploy; (2) inspect a sample of DLQ messages and their errors; (3) fix the cause; (4) replay in small batches with monitoring; (5) confirm that the DLQ drains and that no duplicates appear. Alert on DLQ depth and age, not only on its existence.
- Ordering: retries reorder messages. Charges with distinct keys commute, so order does not matter. "Set email" events do not commute: an old event replayed late overwrites a newer value. Fix it with per-entity sequence numbers (ignore older versions) or per-key ordered partitions ([Replication and partitioning](../lessons/12-replication-and-partitioning.md)).
- The script's shutdown logic waits until the queue is empty and no retry timers are pending. Real brokers solve the same problem with visibility timeouts and explicit acknowledgements.
