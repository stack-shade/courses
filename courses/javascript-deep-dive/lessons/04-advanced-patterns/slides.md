<!-- layout: title -->
# Advanced JavaScript Patterns
## Iterators · binding · events · scheduling

JavaScript Deep Dive · Lesson 4

???
This lesson connects four practical design questions: how values are consumed, how functions receive a receiver, how listeners respond to events, and how asynchronous work is started. The goal is to use small patterns deliberately and understand their limits.

---

<!-- layout: statement -->
# One mental model, four responsibilities

Ask who supplies the next value, the receiver, the side effect, and the start time.

```mermaid
flowchart LR
    Source[Iterable or task list] --> Consumer[Consumer or scheduler]
    Consumer -->|next value or start task| Work[Function or async operation]
    Work -->|value or promise| Consumer
    Producer[Event producer] -->|emit| Listeners[Registered listeners]
    CallSite[Call expression] -->|sets receiver for ordinary call| Function[Function body]


**A scheduler coordinates promises; it does not create another JavaScript thread.**

???
An iterator’s consumer asks for values by calling `next()`. An ordinary function’s call expression supplies its receiver, while an event producer and its listeners divide responsibility for side effects. A scheduler decides when tasks begin, and promises report their outcomes later.
```

---

<!-- layout: statement -->
# Iterators, generators, and symbols

- An **iterator** has `next()` and returns `{ value, done }`.
- An **iterable** supplies an iterator through `Symbol.iterator`.
- A generator function creates an iterator; each `next()` runs until the next `yield`.
- `for...of`, spread, and destructuring consume iterables.

```javascript
function* countTo(limit) {
  for (let n = 1; n <= limit; n++) yield n;
}

console.log(countTo(3).next()); // { value: 1, done: false }
console.log([...countTo(3)]);   // [1, 2, 3]


Symbols are unique keys, not security boundaries. Reflection can inspect symbol properties; asynchronous iteration uses `Symbol.asyncIterator` and `for await...of`.

???
Generators are pull-based: calling the generator creates an iterator, and the consumer controls when its body advances. Spread keeps requesting values until the iterator is done, so collecting an unbounded iterator will not finish. Symbols provide protocol keys such as `Symbol.iterator`, but they do not hide properties from reflection.
```

---

<!-- layout: statement -->
# The `this` value follows the call

| Call form | Receiver for an ordinary function |
|---|---|
| `account.describe()` | `account` |
| `fn.call(account)` | Explicitly supplied `account` |
| `fn.bind(account)` | Preset on the returned function |
| Arrow function | Captured from surrounding scope |

```javascript
const account = { owner: 'Mina', describe() { return this.owner; } };
const detached = account.describe;
account.describe();        // 'Mina'
detached.call(account);    // 'Mina'


In strict code, a detached ordinary call has `this === undefined`. A callback such as `setTimeout(account.describe, 0)` does not retain the member-call receiver.

???
For an ordinary function, look at how it is called rather than where it was written. `call`, `apply`, and `bind` offer explicit receiver choices; `bind` returns a new function. An arrow captures `this` lexically, which helps in callbacks but usually makes it unsuitable as a method that needs a dynamic object receiver.
```

---

<!-- layout: statement -->
# Events and functional boundaries

- An emitter can map event keys to listener sets; a `Map` can use symbols as keys.
- Return an unsubscribe function so listener lifetime is explicit.
- Dispatching a snapshot means changes to subscriptions affect later emits.
- Decide what happens when a listener throws; do not silently assume an error policy.

```javascript
const pipe = (...fns) => value =>
  fns.reduce((current, fn) => fn(current), value);

const normalize = text => text.trim();
const uppercase = text => text.toUpperCase();
pipe(normalize, uppercase)('  ready  '); // 'READY'


Transform data with small functions; keep visible effects, such as updating the page or sending a request, at the boundary.

???
The emitter pattern separates announcing an event from responding to it. Returning cleanup from `on` makes subscription ownership visible, and iterating a snapshot gives dispatch a defined behavior when listeners change subscriptions. Pure transformations are easier to inspect, while effects remain explicit at the edge of the pipeline.
```

---

<!-- layout: statement -->
# Worked example: a small task pool

Save as `scheduler.mjs` and run with `node scheduler.mjs`.

```javascript
async function runPool(tasks, limit) {
  if (!Array.isArray(tasks)) throw new TypeError('tasks must be an array');
  if (!Number.isInteger(limit) || limit < 1) {
    throw new RangeError('limit must be a positive integer');
  }

  const results = new Array(tasks.length);
  let nextIndex = 0;

  async function worker() {
    while (true) {
      const index = nextIndex++;
      if (index >= tasks.length) return;
      if (typeof tasks[index] !== 'function') {
        throw new TypeError(`task at index ${index} must be a function`);
      }
      results[index] = await tasks[index]();
    }
  }

  const count = Math.min(limit, tasks.length);
  await Promise.all(Array.from({ length: count }, () => worker()));
  return results;
}

const tasks = ['A', 'B', 'C'].map(label => async () => {
  console.log(`start ${label}`);
  return label;
});
runPool(tasks, 2).then(results => console.log('results', JSON.stringify(results)));


???
Each worker claims an index before awaiting its task, then stores the outcome at that same index. The number of workers is capped by the requested limit and the number of tasks. This runnable example uses immediately resolved tasks for a repeatable demonstration; real asynchronous completion timing can vary.
```

---

<!-- layout: statement -->
# Trace the workers

1. Three tasks and a limit of two create two workers.
2. Worker 1 claims A; worker 2 claims B.
3. Each reaches `await`, allowing its continuation to resume later.
4. A worker that finishes can claim C; results are stored by input index.

**Example output**

text
start A
start B
start C
results ["A","B","C"]


???
The increment and task selection are synchronous, with no `await` between them, so a worker claims its task before yielding control. Once workers await, other work can proceed while those promises are pending. Storing results by index preserves input order even when asynchronous tasks finish in a different order.

---

<!-- layout: statement -->
# What the patterns do—and do not—guarantee

| Pattern | Provides | Does not provide by itself |
|---|---|---|
| Worker pool | Cap on in-flight tasks; input-order results | Rate limiting, retries, cancellation, or preemption |
| `Promise.all` | A promise that fulfills when all inputs fulfill | Cancellation of sibling tasks after rejection |
| Minimal emitter | Registration, dispatch, unsubscribe | Async-listener policy or automatic error handling |
| Generator | Lazy, pull-based iteration | Automatic stopping of an endless source |

A task that never settles occupies a worker. A synchronous task that blocks cannot be interrupted by this scheduler.

???
A concurrency limit controls how many tasks are in flight, not how many start per second. If one task rejects, `Promise.all` rejects, but already-started sibling tasks are not cancelled. Production code needs explicit policies for failures, timeouts, retries, and cancellation.

---

<!-- layout: statement -->
# Mistakes to catch; practice to try

**Watch for:** detached methods losing their receiver · treating an iterator as an iterable · assuming `yield` pushes values · calling concurrency parallelism · assuming rejection cancels siblings.

**Practise:**

- Build a `range` iterable with `Symbol.iterator` and a generator.
- Repair a detached method with both `bind` and an arrow wrapper; identify which fixes the receiver.
- Add `once` to an emitter and define what happens if its listener throws.
- Add a delayed or rejecting task to the pool; observe which tasks may already have started.

???
Use these exercises to check the boundaries, not just the syntax. For the range, decide what an empty range does when the start is greater than the end. For the pool, observe the rejection behavior and write down whether your design should continue other work or add cancellation.

---

<!-- layout: recap -->
# Recap: make the contracts explicit

- **Iteration:** consumers pull values; generators make stateful iterators concise.
- **Binding:** ordinary functions get `this` from the call; arrows capture it lexically.
- **Events:** define subscription lifetime, dispatch behavior, and error policy.
- **Scheduling:** workers can cap in-flight tasks and preserve result order, but not supply cancellation or rate limiting automatically.

???
The common thread is clear ownership: who requests values, supplies a receiver, handles an event, or starts work. Use these patterns with an explicit contract for edge cases and failures. That makes the code easier to reason about, test, and extend.
