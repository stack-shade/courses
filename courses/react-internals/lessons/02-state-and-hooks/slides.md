<!-- layout: title -->
# State and Hooks
## Queues, identity, and effects

React state belongs to a render, updates are queued, and effects synchronize committed UI with external systems.

**By the end:** trace state updates, explain hook order and dependencies, and reason about effect setup and cleanup.

???
We will follow an update from an event through React’s state queue and into a later render. Then we will connect hook order and effect dependencies to the lifetime of external work. The goal is to explain behavior from the component’s rules rather than guess at render counts.

---

<!-- layout: statement -->
# One update, several stages

```mermaid
flowchart LR
  A[Render reads state snapshot] --> B[Event calls setters]
  B --> C[React queues updates]
  C --> D[React calculates next state]
  D --> E[Render with new snapshot]
  E --> F[Commit DOM changes]
  F --> G[Effect setup or cleanup]


**Keep separate:** the value captured by this render, the updates in the queue, and the external work that must match the committed UI.

```
???
A handler reads the snapshot from the render that created it, even after it calls a setter. React processes queued updates to calculate state for a later render. Effects run after commit, so they are a separate stage from rendering.

---

<!-- layout: statement -->
# Replacements vs. updater functions

| Handler starts with `count = 0` | Queue result |
| --- | --- |
| `setCount(count + 1)` three times | Three replacements with `1` → next state is `1` |
| `setCount(current => current + 1)` three times | Apply to `0`, then `1`, then `2` → next state is `3` |

**Rule of thumb:** use a direct value when you know the complete next value; use an updater when the next value depends on pending state.

???
Calling a setter does not change the `count` variable in the currently running handler. Each direct expression uses the same captured snapshot, so each replacement requests the same value. Updater functions compose in queue order and should be pure calculations.

---

<!-- layout: statement -->
# Batching is not synchronous mutation

- React can batch related updates and commit them together.
- Several setters do not imply several renders.
- Do not read a setter call as an immediate change to the current variable.
- For objects and arrays, queue a new value instead of mutating existing state.

???
Batching lets React process related updates together, but it does not turn setters into synchronous assignments. Use the next render to read the updated state. When updates must compose, express that relationship with updater functions rather than relying on render counts.

---

<!-- layout: statement -->
# Hook identity and dependencies

**Stable hook order:** call hooks at the top level of a component or custom hook, in the same order on every render. Put conditions inside the hook logic, not around the hook call.

**Dependency arrays:** React compares listed values with their previous values using `Object.is`.

| Form | Setup runs |
| --- | --- |
| No array | After every commit |
| `[]` | After initial commit, subject to development checks |
| `[a, b]` | After initial commit and when a listed value changes |

???
Hook calls work as ordered positions across renders, not as state variables matched by name. A conditional hook can shift that order and make state or effects correspond to the wrong call. Dependencies describe reactive values used by the effect; they are not a manual frequency setting.

---

<!-- layout: statement -->
# Effects have a synchronization lifecycle

```mermaid
sequenceDiagram
  participant R as React
  participant E as Effect
  participant X as External system
  R->>E: Commit with running true
  E->>X: Start timer
  R->>E: Commit with running false
  E->>X: Cleanup previous timer
  E->>E: Setup sees false; starts no timer
  R->>E: Component unmounts
  E->>X: Cleanup active synchronization


Use effects for external systems such as timers, subscriptions, browser APIs, or connections—not to derive values that can be calculated during render.

```
???
An effect’s setup captures values from the render that created it. When dependencies change, React runs the previous cleanup before the replacement setup; when the component is removed, React cleans up the active effect. Cleanup should undo or stop the work that setup started.

---

<!-- layout: statement -->
# Worked example: a timer that can pause

```jsx
import { useEffect, useState } from 'react';

export default function App() {
  const [seconds, setSeconds] = useState(0);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!running) return;
    const timerId = window.setInterval(() => {
      setSeconds(current => current + 1);
    }, 1000);
    return () => window.clearInterval(timerId);
  }, [running]);

  function addThree() {
    setSeconds(current => current + 1);
    setSeconds(current => current + 1);
    setSeconds(current => current + 1);
  }

  return (
    <main>
      <p>Seconds: {seconds}</p>
      <button onClick={addThree}>Add 3</button>
      <button onClick={() => setRunning(value => !value)}>
        {running ? 'Pause' : 'Start'}
      </button>
      <button onClick={() => { setRunning(false); setSeconds(0); }}>Reset</button>
    </main>
  );
}


Run in an existing Vite React project with `npm run dev`.

```
???
The three updater functions make Add 3 advance the value by three. The timer uses an updater so each tick builds on the latest pending state instead of a captured `seconds` value. Changing `running` triggers cleanup of the old timer before React considers the next effect setup.

---

<!-- layout: statement -->
# Trade-offs and failure modes

| Symptom | Reasoning and response |
| --- | --- |
| A timer reads an old value | Its callback may hold a stale closure; add the changing dependency or use an updater if deriving the next state. |
| An effect repeats unexpectedly | Check whether a dependency is an object or function recreated during render; reconsider the effect’s design. |
| A timer or subscription outlives its purpose | Make cleanup stop or undo the work started by setup. |
| A derived value needs an effect | Calculate it during render when it can be derived from props and state. |

In development, Strict Mode may add a setup-and-cleanup cycle to reveal effects that are not safe to repeat. Keep setup and cleanup symmetrical.

???
Omitting a dependency and including an unstable dependency are different problems, so suppressing a warning does not solve either one. First identify the reactive values the synchronization needs, then make its inputs and lifetime clear. Timer callbacks can be delayed, so do not treat each callback as an exact measure of elapsed time.

---

<!-- layout: statement -->
# Practise tracing the behavior

1. Replace the three updater calls in `addThree` with `setSeconds(seconds + 1)`. Predict the result from zero.
2. Remove `running` from the effect dependencies. Explain why later changes to `running` are not handled as intended.
3. Add a direct **Set to 10** action and an updater-based **Add 10** action.
4. Add a subscription. Name what setup starts and what cleanup must undo; test with Strict Mode enabled.

???
For each exercise, name the render snapshot, the queued update, and the effect lifecycle involved. If a callback sees an old value, identify which render created its closure. If an effect is involved, state exactly what its cleanup stops or undoes.

---

<!-- layout: recap -->
# Recap: reason from the rules

- Setters queue updates; they do not rewrite the current render’s snapshot.
- Direct values replace state; updater functions compose from pending state.
- Hooks need a stable call order; dependencies describe reactive effect inputs.
- Effects synchronize after commit, and cleanup ends the previous synchronization.

**Interview summary:** snapshot → queue → next render → commit → effect setup or cleanup.

???
When an update seems skipped, check whether repeated replacements used the same snapshot or whether updates needed to compose. When an effect behaves unexpectedly, inspect its captured values, dependencies, setup, and cleanup. These rules explain the UI without relying on guessed render counts.
