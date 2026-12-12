---
title: "Asynchronous JavaScript: The Event Loop, Promises, and async/await"
slug: "02-asynchronous-javascript"
number: 2
module: "asynchronous-javascript"
summary: "Trace asynchronous work through the call stack, event loop, task queues, microtasks, promises, and async functions."
objectives:
  - "Explain how synchronous JavaScript, host APIs, and the event loop work together."
  - "Predict the order of synchronous code, promise reactions, and timer callbacks in common cases."
  - "Chain promises and reason about fulfillment, rejection, and error propagation."
  - "Use async/await, cancellation signals, and concurrency patterns safely."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "ECMAScript Language Specification"
    url: "https://tc39.es/ecma262/"
  - title: "MDN JavaScript Guide"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide"
  - title: "MDN JavaScript execution model"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Execution_model"
---


## Why this matters

A search box sends a request each time someone types. The person enters “cat,” then quickly changes it to “caterpillar.” If the first request takes longer, its response may arrive last and replace the newer results. The screen shows “cat” results even though the input says “caterpillar.”

That is not necessarily a bug in the server or the framework. It is a consequence of asynchronous work: starting operations and receiving their results are separate events. To build reliable interfaces, you need to understand what JavaScript runs now, what it schedules for later, and how to manage overlapping work.

This model also helps with interviews and debugging. You can trace why a promise handler runs before a timer, why an `await` does not block the whole page, or why catching an error in one place does not catch every rejection.

## Mental model

JavaScript executes one piece of synchronous JavaScript at a time on an execution thread. The **call stack** tracks the functions currently running. A function call adds work to the stack; returning removes it. While the current synchronous work is running, another callback does not interrupt it.

The browser or another **host environment** provides facilities such as timers, network requests, and user input. JavaScript asks the host to perform or track work, then continues. When that work is ready, the host schedules a callback for JavaScript to run later. The host and the JavaScript engine cooperate; “the event loop” is not a second JavaScript thread that can interrupt the stack.

```mermaid
flowchart LR
    A[JavaScript call stack] -->|starts asynchronous work| B[Browser or other host]
    B -->|makes callback ready| C[Scheduled work]
    C -->|event loop selects work| A
    A -->|returns to empty| D[Host may process more work]
```

A useful trace has three questions:

1. **What is on the stack now?** Ordinary statements and function calls run to completion.
2. **What has been scheduled?** A timer callback, event callback, or promise reaction may be waiting.
3. **What can run next?** The host’s rules determine when a scheduled callback is eligible. In browsers, task selection, microtask checkpoints, and rendering are governed by the HTML event-loop model.

This is a model for predicting behavior, not a promise that every browser paints at an exact point. Rendering opportunities depend on the host and its current work.

## Call stack, host work, and the event loop

Calling `setTimeout(callback, 0)` does not run `callback` immediately. It asks the host to schedule a timer callback. Once the timer is ready, its callback still has to wait until JavaScript can run it. The delay is not an exact execution time: the current stack, other scheduled work, and host scheduling can postpone it.

A browser also schedules callbacks for events such as clicks and network activity. These callbacks run as JavaScript jobs when selected by the host. Long synchronous work therefore delays other JavaScript work and can make an interface unresponsive. Splitting work into smaller pieces can help responsiveness, but it does not make a single long function run in parallel.

The details differ across environments. Browsers follow the HTML event-loop model. Node.js has its own event-loop phases and additional mechanisms, such as `process.nextTick`. Do not use a browser scheduling rule to infer every Node.js ordering, or vice versa. For the examples in this lesson, assume a browser or a standard Node.js script unless stated otherwise.

## Tasks, microtasks, and rendering

A **task** is a unit of scheduled work, such as a timer callback or many event callbacks. A **microtask** is a higher-priority kind of scheduled work used for promise reactions and, in browsers, APIs such as `queueMicrotask`. After JavaScript finishes a task, the host performs a microtask checkpoint: it runs pending microtasks until the queue is empty. A microtask can add another microtask, which may run in that same checkpoint.

| Kind of work | Common examples | Practical rule |
| --- | --- | --- |
| Synchronous work | Statements and function calls | Runs on the current stack before scheduled callbacks. |
| Task | Timer or event callback | Runs when the host selects it and JavaScript can execute it. |
| Microtask | Promise `.then()` callback or `queueMicrotask()` | Runs at a microtask checkpoint, before the host proceeds to later work such as a rendering opportunity. |

A browser can render between tasks when it has a rendering opportunity, but it is not required to paint after every task. A large microtask chain can delay other work, including rendering, because the checkpoint drains microtasks before the host continues. Use microtasks for short follow-up work, not as a way to yield to the browser.

```mermaid
flowchart TD
    A[Run synchronous script or task] --> B[Finish current JavaScript stack]
    B --> C{Microtasks waiting?}
    C -->|Yes| D[Run one microtask]
    D --> C
    C -->|No| E[Host may render or select later work]
    E --> A
```

Here is a small browser-console example:

```js
console.log("A");
setTimeout(() => console.log("timer"), 0);
Promise.resolve().then(() => console.log("promise"));
console.log("B");
```

Expected output:

```text
A
B
promise
timer
```

The synchronous statements log first. The resolved promise schedules a reaction as a microtask. The timer callback is a task and cannot run until the current JavaScript has finished and the microtask checkpoint has been handled. This predicts the shown ordering; it does **not** say that the timer runs after an exact number of milliseconds.

## Promises: chaining and error propagation

A promise represents the eventual outcome of an operation. It begins pending, then becomes fulfilled with a value or rejected with a reason. Once settled, it does not change state. The function passed to `new Promise(...)` runs synchronously; handlers registered with `.then()`, `.catch()`, or `.finally()` run later as promise reactions.

Each call to `.then()` returns a **new promise**. Its result depends on the handler: returning a value fulfills the next promise with that value; throwing rejects it; returning another promise makes the next promise adopt that promise’s eventual outcome. This is why a chain can pass values forward and why errors can travel down the chain.

```mermaid
flowchart LR
    A[Promise settles] --> B[then handler]
    B -->|returns a value| C[Next promise fulfills]
    B -->|throws an error| D[Next promise rejects]
    B -->|returns a promise| E[Next promise adopts its outcome]
    D --> F[catch handler]
```

For example:

```js
Promise.resolve(4)
  .then((value) => value * 2)
  .then((value) => {
    if (value > 5) throw new Error("Too large");
    return value;
  })
  .catch((error) => `Handled: ${error.message}`)
  .then(console.log);
```

The final output is `Handled: Too large`. The second handler throws, so the promise returned by that `.then()` rejects. The `.catch()` handles that rejection and returns a string, so the final `.then()` receives a fulfilled value. If a handler throws inside `.catch()`, the chain rejects again. A rejection is not automatically handled just because some unrelated code has a `try`/`catch`.

`.catch(onRejected)` is equivalent to `.then(undefined, onRejected)`. `.finally()` is useful for cleanup that should happen after either outcome. It normally preserves the original fulfillment value or rejection, unless its callback throws or returns a rejected promise.

## Async/await, cancellation, and concurrency

An `async` function always returns a promise. Within it, `await` pauses that function’s continuation until the awaited value settles; it does **not** block the JavaScript thread. The value of a fulfilled promise becomes the result of the `await` expression. A rejection behaves like a thrown error at that point, so ordinary `try`/`catch` can handle it.

```mermaid
sequenceDiagram
    participant S as Synchronous code
    participant A as Async function
    participant P as Promise
    S->>A: Call async function
    A->>S: Run until await
    A->>P: Register continuation
    A->>S: Return a promise
    P-->>A: Settle later
    A->>A: Continue after await
```

These styles express similar flows:

```js
function loadName() {
  return fetch("/api/name")
    .then((response) => response.json())
    .then((data) => data.name);
}

async function loadNameWithAwait() {
  const response = await fetch("/api/name");
  const data = await response.json();
  return data.name;
}
```

The URL assumes an application has a matching endpoint. In either version, check `response.ok` if non-success HTTP statuses should be treated as errors: `fetch()` does not reject just because a server returns a status such as 404. Also, code that calls `loadNameWithAwait()` still receives a promise and must await it, return it, or handle its rejection.

Concurrency is a separate choice from syntax. Sequential awaits wait for one operation before starting the next:

```js
const first = await loadFirst();
const second = await loadSecond(first);
```

If two independent operations can proceed together, start both and await them as a group:

```js
const [profile, settings] = await Promise.all([
  loadProfile(),
  loadSettings()
]);
```

`Promise.all()` rejects as soon as one input rejects, but it does not cancel the other operations. Use `Promise.allSettled()` when you need to inspect every outcome, including failures.

Cancellation is also not automatic. A promise cannot generally be forcibly stopped. APIs that support `AbortSignal`, such as `fetch`, can respond to a cancellation request. For the search-box problem, keep an `AbortController` for the current request and abort it before starting another:

```js
let currentController;

async function search(query) {
  currentController?.abort();
  const controller = new AbortController();
  currentController = controller;

  try {
    const response = await fetch(
      `/api/search?q=${encodeURIComponent(query)}`,
      { signal: controller.signal }
    );
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (error) {
    if (error.name === "AbortError") return;
    throw error;
  }
}
```

This assumes the page has a same-origin `/api/search` endpoint that returns JSON. The caller still needs to handle errors from `search()`. Cancellation is cooperative: it asks a signal-aware operation to stop; it cannot undo work already completed or cancel an arbitrary promise that ignores the signal. If correctness requires that an older response never update the UI, also check that the response belongs to the latest query before displaying it.

## Worked example

Trace this complete program. It uses only standard JavaScript and a timer, so it can run in a modern Node.js installation.

```sh
node <<'NODE'
console.log("1: script start");

setTimeout(() => {
  console.log("6: timer task");
}, 0);

Promise.resolve("ready")
  .then((value) => {
    console.log("3: first reaction");
    return value;
  })
  .then((value) => {
    console.log(`5: second reaction (${value})`);
  });

async function showStatus() {
  console.log("2: async before await");
  await Promise.resolve();
  console.log("4: async after await");
}

showStatus();
console.log("script end");
NODE
```

Expected output:

```text
1: script start
2: async before await
script end
3: first reaction
4: async after await
5: second reaction (ready)
6: timer task
```

Trace it in order:

1. The first log runs immediately on the current stack.
2. The timer is registered with the host. Its callback is not running yet.
3. The first `.then()` reaction is queued because its promise is already fulfilled. The second handler waits for the promise returned by the first handler.
4. `showStatus()` runs synchronously until `await`. It logs `2`, then schedules its continuation as a promise reaction and returns a promise to its caller.
5. `script end` runs before any queued reaction. The current script is now finished.
6. At the microtask checkpoint, the first promise reaction logs `3` and fulfills the next promise. The async continuation was already waiting, so it logs `4`. The fulfillment then queues the second chain reaction, which logs `5`.
7. After the microtasks drain, the host can run the timer task, which logs `6`.

The important detail is not that every asynchronous callback follows this exact pattern. It is that synchronous work completes first, promise reactions run at the microtask checkpoint, and the timer callback waits for host scheduling.

A compact visual trace:

```json
{
  "animation": "script-to-microtasks",
  "frames": [
    {"step": 1, "active": ["script"], "caption": "Synchronous statements run on the stack."},
    {"step": 2, "active": ["promise-reaction", "async-continuation"], "caption": "The script ends; microtasks are pending."},
    {"step": 3, "active": ["microtasks"], "caption": "Promise reactions drain before the timer task."},
    {"step": 4, "active": ["timer-task"], "caption": "The host runs the timer callback later."}
  ]
}
```

## Trade-offs and failure modes

Promises make completion and errors composable, but they do not make work parallel by themselves. JavaScript callbacks still run one at a time on the relevant execution thread. A network request may overlap another request because the host handles waiting, but a CPU-heavy loop still blocks that thread.

Choose a concurrency strategy based on dependencies and failure needs:

- Use sequential `await` when later work depends on earlier results.
- Use `Promise.all()` for independent work when one failure should reject the group.
- Use `Promise.allSettled()` when each result must be reported, whether fulfilled or rejected.
- Add cancellation or a “latest request” check when outdated results must not affect the interface.

A thrown error inside an `async` function becomes a rejection of the promise it returns. If the caller ignores that promise, the failure may be reported as an unhandled rejection. Conversely, catching every error and returning a default value can hide failures that the caller needs to know about. Catch errors where you can recover, add context, or make a useful user-facing decision.

## Common mistakes

- **Assuming `setTimeout(fn, 0)` means “run now.”** It schedules a callback; it does not bypass the current stack or microtasks.
- **Treating `await` as a thread block.** It pauses one async function’s continuation, not all JavaScript execution.
- **Forgetting to return from a promise handler.** Without a return, the next handler receives `undefined` unless the handler throws.
- **Assuming `Promise.all()` cancels remaining work.** It rejects early, but other operations continue unless they support cancellation and you request it.
- **Assuming `fetch()` rejects for every HTTP error.** Check `response.ok` when non-success statuses should become errors.
- **Mixing runtime scheduling rules.** Browser tasks and Node.js phases are related concepts, not identical ordering contracts.
- **Starting async work without handling its result.** Await, return, or attach an appropriate rejection handler to promises that can fail.

## In an interview

When asked to predict output, write down synchronous statements first. Then list scheduled microtasks in the order they become runnable. Only after the current microtask checkpoint should you consider a timer or other task. Be explicit about the runtime: browser, Node.js CommonJS, and Node.js ES modules can expose different scheduling details.

When asked why `await` is useful, explain that it gives promise-based code a sequential reading style while preserving asynchronous behavior. Then mention its limits: the surrounding function returns a promise, errors become rejections, and sequential awaits can be unnecessarily serial when operations are independent.

When asked how to prevent stale search results, propose aborting an earlier signal-aware request and checking that a result is still current before updating the view. The check is useful even with cancellation because cancellation is cooperative and timing can race.

## Practice

1. Predict this output in a browser script, then run it in a browser console:

   ```js
   console.log("start");
   queueMicrotask(() => console.log("microtask"));
   setTimeout(() => console.log("timer"), 0);
   console.log("end");
   ```

   Explain which lines run on the current stack and which run later.

2. Change the worked example so the first `.then()` throws. Add a `.catch()` that logs the error and returns `"recovered"`. What does the final handler receive?

3. Write an `async` function that starts two independent operations with `Promise.all()`. Then make one operation reject. Explain what happens to the other operation and how you would collect both outcomes instead.

4. For a search interface, describe one approach using `AbortController` and one approach using a request counter. State what each approach guarantees and what it does not.

## Recap

JavaScript runs synchronous code on a call stack; the host schedules asynchronous callbacks for later. In browsers, promise reactions are microtasks and run at microtask checkpoints before later tasks, though rendering is host-controlled. Promise chains pass values or rejections through newly returned promises. `async`/`await` is syntax for working with promises, not a way to block the thread. Use concurrency deliberately, handle rejections, and remember that cancellation works only when the operation supports it.

## Further reading

- [MDN: JavaScript execution model](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Event_loop)
- [WHATWG HTML Standard: Event loops](https://html.spec.whatwg.org/multipage/webappapis.html#event-loops)
- [MDN: Using promises](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Using_promises)
- [MDN: async function](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/async_function)
- [MDN: AbortController](https://developer.mozilla.org/en-US/docs/Web/API/AbortController)
