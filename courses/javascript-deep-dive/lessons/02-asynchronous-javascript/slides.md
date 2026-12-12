<!-- layout: title -->
# Asynchronous JavaScript
## The event loop, promises, and async/await

**Lesson 2 · JavaScript Deep Dive**

- Trace what runs now and what runs later
- Handle promise outcomes and overlapping work

???
Asynchronous work separates starting an operation from receiving its result. This lesson builds a practical model for tracing that work and managing it safely.

---

<!-- layout: statement -->
# Why asynchronous behavior matters

- A search for **cat** starts, then a search for **caterpillar** starts.
- If the first request finishes last, stale results could replace newer ones.
- Reliable interfaces depend on knowing what runs now, what is scheduled, and what can run next.

**Trace with three questions:**
1. What is on the call stack?
2. What has been scheduled?
3. What work is eligible to run next?

???
Starting an asynchronous operation and receiving its result are separate events, so their timing can affect the interface. The call stack, scheduled work, and host scheduling rules give us a useful way to reason about that timing.

---

<!-- layout: statement -->
# JavaScript and the host cooperate

```mermaid
flowchart LR
    A[JavaScript call stack] -->|starts asynchronous work| B[Browser or other host]
    B -->|callback becomes ready| C[Scheduled work]
    C -->|event loop selects work| A
    A -->|stack becomes empty| D[Host may process more work]


- Synchronous JavaScript runs to completion on the current stack.
- The host provides facilities such as timers, network requests, and user input.
- The event loop does not interrupt a running JavaScript callback.

???
The host and JavaScript engine cooperate: the host tracks work and makes callbacks eligible to run later. A timer delay is not an exact execution time, because the callback must wait until JavaScript can run it.
```

---

<!-- layout: statement -->
# Tasks, microtasks, and rendering

```javascript
console.log('A');
setTimeout(() => console.log('timer'), 0);
Promise.resolve().then(() => console.log('promise'));
console.log('B');


**Output**
text
A
B
promise
timer


- Synchronous statements run first; promise reactions are microtasks.
- After a task, the browser drains pending microtasks before later work.
- Rendering is host-controlled; a long microtask chain can delay it.

???
A timer callback is a task, while a promise reaction is a microtask. In browsers, microtasks drain at a checkpoint before the host proceeds to later work, but the browser is not required to paint after every task.
```

---

<!-- layout: statement -->
# Promise chains pass values and errors

- A promise settles once: it fulfills with a value or rejects with a reason.
- Each `.then()` returns a **new promise**.
- A handler that returns a value fulfills the next promise; one that throws rejects it.
- Returning a promise makes the next promise adopt its outcome.

```javascript
Promise.resolve(4)
  .then(value => value * 2)
  .then(value => { throw new Error('Too large'); })
  .catch(error => `Handled: ${error.message}`)
  .then(console.log);


**Result:** `Handled: Too large`

???
Promise handlers run later as reactions, even when the promise is already settled. A catch handles rejection in its chain, and its returned value fulfills the next promise unless the catch itself throws or returns a rejected promise.
```

---

<!-- layout: statement -->
# async/await and concurrency

| Pattern | Use it when | What to remember |
| --- | --- | --- |
| Sequential `await` | Later work depends on earlier work | Each operation starts after the previous result is available. |
| `Promise.all()` | Operations are independent and one failure should reject the group | Other operations are not automatically canceled. |
| `Promise.allSettled()` | You need every outcome | Inspect each fulfillment or rejection. |

- An `async` function always returns a promise.
- `await` pauses that function’s continuation, not the JavaScript thread.
- A rejected awaited promise behaves like a thrown error and can be caught with `try`/`catch`.

???
Async and await make promise-based flows read in a sequential style without blocking all JavaScript. Choose concurrency based on dependencies and whether one failure or every outcome matters.

---

<!-- layout: statement -->
# Worked example: trace the order

```bash
node <<'NODE'
console.log('script start');
setTimeout(() => console.log('timer'), 0);
Promise.resolve().then(() => console.log('promise reaction'));
(async () => {
  console.log('async before await');
  await Promise.resolve();
  console.log('async after await');
})();
console.log('script end');
NODE


**Output**
text
script start
async before await
script end
promise reaction
async after await
timer


???
The async function runs synchronously until it reaches `await`, then schedules its continuation and returns a promise. Once the script ends, promise reactions run at the microtask checkpoint before the timer task.
```

---

<!-- layout: statement -->
# Cancellation and stale results

- Keep an `AbortController` for the current request; abort it before starting another.
- Pass its `signal` to a signal-aware API such as `fetch`.
- Handle `AbortError` separately; propagate other errors to a caller that can respond.
- Check that a result is still current before updating the UI when correctness requires it.

**Remember:** cancellation is cooperative. It cannot undo completed work or stop an operation that ignores the signal.

???
AbortController asks a signal-aware operation to stop, but cancellation is not a general way to forcibly stop any promise. A latest-request check adds protection against an older result updating the interface if timing races.

---

<!-- layout: statement -->
# Trade-offs, pitfalls, and practice

**Avoid these assumptions**
- `setTimeout(fn, 0)` means the callback runs immediately.
- `await` blocks the JavaScript thread, or `Promise.all()` cancels remaining work.
- `fetch()` rejects for every HTTP error; check `response.ok` when needed.
- Browser and Node.js scheduling rules are identical.

**Practise**
- Predict the order of synchronous logs, `queueMicrotask()`, and a timer.
- Make a promise handler throw; recover in `.catch()` and trace the next value.
- Compare aborting a search request with using a request counter.

???
Promises compose completion and errors, but they do not make CPU-heavy JavaScript run in parallel. Practise by tracing queues explicitly and choosing a recovery or cancellation strategy that matches the problem.

---

<!-- layout: recap -->
# Recap

- Synchronous JavaScript runs on the call stack; the host schedules work for later.
- Promise reactions are microtasks; timer callbacks are tasks.
- Promise chains pass values and rejections through newly returned promises.
- `async`/`await` works with promises without blocking the thread.
- Choose concurrency deliberately, handle rejections, and treat cancellation as cooperative.

**Next:** use browser tools to inspect and debug asynchronous behavior.

???
When predicting output, list synchronous work first, then microtasks, then later tasks according to the runtime. Handle promise outcomes deliberately, and verify that results are still relevant before using them.
