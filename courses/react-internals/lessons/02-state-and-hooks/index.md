---
title: "State and Hooks: Queues, Identity, and Effects"
slug: "02-state-and-hooks"
number: 2
module: "state-and-hooks"
summary: "Understand how React queues state updates, keeps hooks associated with component renders, and runs effects with cleanup."
objectives:
  - "Explain how state snapshots, updater functions, and batching determine the next state."
  - "Describe why hooks must be called in a stable order and how dependency arrays are compared."
  - "Trace effect setup and cleanup, including how stale closures can arise."
  - "Use state queues and effects to build a predictable component."
prerequisites: []
estimatedMinutes: 20
status: "draft"
sources:
  - title: "Queueing a Series of State Updates"
    url: "https://react.dev/learn/queueing-a-series-of-state-updates"
  - title: "State as a Snapshot"
    url: "https://react.dev/learn/state-as-a-snapshot"
  - title: "Rules of Hooks"
    url: "https://react.dev/reference/rules/rules-of-hooks"
  - title: "useEffect"
    url: "https://react.dev/reference/react/useEffect"
  - title: "useState"
    url: "https://react.dev/reference/react/useState"
---


## Why this matters

A counter shows `0`. You click a button that calls `setCount(count + 1)` three times, expecting `3`. It shows `1`. Then you add an interval that increments the counter, but it keeps setting the value to `1`. Why do those updates behave differently, and when does React run the interval’s cleanup?

These are not arbitrary quirks. React state belongs to a particular render, updates are queued, and effects synchronize with systems outside React. Knowing these rules helps you debug apparently skipped updates, stale values, unnecessary effect runs, and timers that keep running after a component is no longer visible.

This lesson follows one update from an event through React’s state queue, then looks at how hook calls and effect dependencies shape later renders. The goal is not to memorize implementation details. It is to reason from the component’s observable rules.

## Mental model

A render is a calculation that receives props and reads the state snapshot for that render. Calling a state setter requests another render; it does not change the variables in the currently executing function. React can collect updates, calculate the next state, render with it, and commit the result to the DOM.

Hooks participate in this process by being called in a consistent order each time a component renders. An effect is different from render: it runs after React has committed the relevant render, and its cleanup stops or undoes the synchronization started by an earlier setup.

```mermaid
flowchart LR
  A[Render reads state snapshot] --> B[Event calls setters]
  B --> C[React queues updates]
  C --> D[React calculates next state]
  D --> E[Render with new snapshot]
  E --> F[Commit DOM changes]
  F --> G[Effect setup or cleanup]
```

Keep three questions separate: what value did this render capture, what updates are queued, and what external work must be synchronized after commit? Most state-and-effect bugs come from mixing those answers.

## State queues and batching

Suppose a component renders with `count` equal to `0`. Every event handler created during that render closes over that render’s `count`. Within the handler, `count` remains `0` even after a setter is called. A setter queues work for a later render; it does not mutate the current snapshot.

This explains why three direct replacements based on the same snapshot do not add three:

```js
setCount(count + 1);
setCount(count + 1);
setCount(count + 1);
```

Each expression calculates `1`, so the queue contains three requests to set the state to `1`. The resulting state is `1`, not `3`.

When the next value depends on the previous value, pass an updater function instead:

```js
setCount(current => current + 1);
setCount(current => current + 1);
setCount(current => current + 1);
```

React applies these updater functions in order to the pending state: `0` becomes `1`, then `2`, then `3`. An updater should be pure: it calculates and returns a value without performing side effects.

React batches state updates so it can process related changes together rather than committing after every setter call. For example, multiple setters in one click handler can result in one render. Do not infer that setters run immediately or that every setter corresponds to a separate render. The precise batching circumstances depend on the React setup; reason from the queue and documented behavior rather than relying on a render count as application logic.

```mermaid
flowchart TD
  A[Start: count is 0] --> B{Queued update}
  B -->|setCount count + 1| C[Replace with 1]
  C --> D[Next replacement also says 1]
  B -->|setCount current => current + 1| E[Apply updater to 0]
  E --> F[Apply updater to 1]
  F --> G[Apply updater to 2]
  D --> H[Next state is 1]
  G --> I[Next state is 3]
```

A useful rule is: use a direct value when you already have the complete next value; use an updater when the next value must be calculated from pending state. If several updates must compose, updater functions make that relationship explicit. State objects and arrays follow the same principle: create and queue a new value rather than mutating the existing state object.

## Hook identity and dependency arrays

React expects hooks to be called at the top level of a function component or custom hook, in the same order on every render. A conditional call is unsafe:

```js
if (enabled) {
  useEffect(() => {
    // ...
  }, []);
}
```

If `enabled` changes, React would encounter a different sequence of hook calls. Instead, call the hook unconditionally and put the condition inside its callback or in the component’s rendered logic. The Rules of Hooks also prohibit calling hooks from ordinary functions or event handlers.

It is useful to think of a component’s hook calls as ordered positions, not as variables discovered by name. The same first `useState` call on each render corresponds to the same state, provided React continues to treat the component as the same component in the same place in the tree. Changing component type or changing a key can cause React to treat it as a different component and reset its state. That is sometimes desirable, but it is not a general-purpose state update.

```mermaid
flowchart LR
  A[Render 1: useState] --> B[Render 1: useEffect]
  C[Render 2: useState] --> D[Render 2: useEffect]
  E[Conditional hook call] --> F[Order can shift]
  F --> G[Hook state no longer matches intended call]
```

An effect dependency array tells React which reactive values used by its setup must be considered when deciding whether to re-run the effect. React compares each dependency with its previous value using `Object.is`. When a dependency changes, React runs the old cleanup, if provided, and then runs setup for the new render. With an empty array, the effect has no listed reactive dependencies; it does not mean “run after every render.” Without a dependency array, the effect is considered after every committed render.

| Dependency form | When React runs setup |
| --- | --- |
| No dependency array | After every commit |
| `[]` | After the initial commit, subject to development checks |
| `[a, b]` | After the initial commit and when a listed value changes |

Dependencies are not a manual performance wish list. If an effect reads a reactive value from the component, include it as a dependency. If that causes unwanted re-synchronization, reconsider the effect’s design or move non-reactive work out of it. Objects and functions created during rendering have a new identity on each render, so using them as dependencies can trigger repeated synchronization. Prefer simpler values or restructure the code before reaching for memoization.

## Effects, cleanup, and stale closures

Use an effect to synchronize a committed component with something outside React, such as a subscription, timer, browser API, or network connection. Do not use an effect just to calculate a value that can be derived during render. For example, if `fullName` is simply `firstName + " " + lastName`, calculate it directly instead of storing it in state and updating it in an effect.

An effect’s setup function closes over values from the render that created it. If a callback created by that setup later reads a captured state value, it may see an old snapshot. That is a stale closure. The fix depends on the task: include the changing value as a dependency so the effect re-synchronizes, or use a functional state updater if the callback only needs to derive the next state from the current pending state.

Cleanup belongs to the same synchronization cycle as setup. When dependencies change, React runs cleanup for the previous effect before starting the replacement setup. When the component is removed, React runs cleanup for its active effect. Cleanup should undo or stop the work that setup started: clear a timer, unsubscribe, or disconnect a resource. It should not be treated as a general event handler.

In development, Strict Mode can run an additional setup-and-cleanup cycle to help reveal effects that are not safe to repeat. Make setup and cleanup symmetrical. Do not use a ref merely to suppress this check; fix the missing cleanup or unintended side effect.

```mermaid
sequenceDiagram
  participant R as React
  participant E as Effect
  participant X as External system
  R->>E: Commit with running = true
  E->>X: Start timer
  R->>E: Commit with running = false
  E->>X: Cleanup: clear old timer
  E->>X: No timer started
  R->>E: Component unmounts
  E->>X: Cleanup active synchronization
```

## Worked example

This component has three state updates that compose, plus a timer whose lifetime follows `running`. The interval uses a functional updater so each tick works from the latest queued state instead of the `seconds` value captured when the effect started.

```jsx
import { useEffect, useState } from "react";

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

  function reset() {
    setRunning(false);
    setSeconds(0);
  }

  return (
    <main>
      <p>Seconds: {seconds}</p>
      <button onClick={addThree}>Add 3</button>
      <button onClick={() => setRunning(value => !value)}>
        {running ? "Pause" : "Start"}
      </button>
      <button onClick={reset}>Reset</button>
    </main>
  );
}
```

Step through the behavior:

1. On the initial render, `seconds` is `0` and `running` is `false`. The effect runs after commit, sees `false`, and starts no timer.
2. Clicking **Add 3** queues three updater functions. They are applied in order, so the next state is `3`. The next render displays `Seconds: 3`.
3. Clicking **Start** queues the running-state update. After the resulting commit, the effect sees `running` as `true` and starts an interval. The effect captures this render’s `running` value, but the timer does not need to read `seconds`.
4. Each timer callback queues an updater for `seconds`. If two callbacks have run, the displayed value advances by two. The callback does not rely on a possibly old `seconds` variable.
5. Clicking **Pause** changes `running`. React commits the update, runs cleanup for the previous effect, and clears that timer. The new effect sees `false` and starts no replacement timer.
6. Clicking **Reset** requests both state changes. When the component renders with `running` false, the effect cleanup stops any active timer and the display returns to `0`.

To try it, put the component in `src/App.jsx` in an existing Vite React project, then run:

```sh
npm run dev
```

Open the local URL printed by Vite. The initial page shows `Seconds: 0`. Click **Add 3** and it shows `Seconds: 3`. Click **Start** and, after two interval callbacks, it shows `Seconds: 5`. Click **Pause**; later timer callbacks should not keep advancing the display. Exact timing depends on when the browser runs each callback, so use the sequence of changes—not wall-clock precision—as the expected result.

```json
{
  "type": "stackshade-animation",
  "title": "Three queued updater functions",
  "frames": [
    { "label": "Snapshot", "detail": "The current count is 0." },
    { "label": "First updater", "detail": "current is 0; return 1." },
    { "label": "Second updater", "detail": "current is 1; return 2." },
    { "label": "Third updater", "detail": "current is 2; return 3." }
  ]
}
```

## Trade-offs and failure modes

Batching avoids committing every related state change separately, but it means code must not use a setter as if it synchronously changed the current render’s variables. If a later calculation needs the result, calculate it from the current event data or express the update as an updater. Do not add effects just to observe state changes that could be handled directly by the event that caused them.

An effect is appropriate when an external system must match the committed UI. It also creates a lifecycle to manage. An unnecessary effect can cause an extra render, repeated network or subscription work, or confusing ordering. Before adding one, ask whether the value can be derived during render, or whether the operation belongs in an event handler instead.

Dependencies are correctness information. Omitting one can leave an effect using an outdated value; including an unstable object can cause repeated setup and cleanup. These are different problems, so do not “fix” both by suppressing a dependency warning. Determine which values the synchronization actually needs, then make the effect’s inputs and lifetime clear.

A timer callback is not guaranteed to fire at an exact wall-clock interval. Browser scheduling can delay it, and clearing the timer prevents future scheduled callbacks but cannot undo work that already ran. For a visual clock that must display elapsed time accurately, track a time origin and calculate elapsed time rather than assuming each callback represents exactly one second.

## Common mistakes

- **Expecting a setter to mutate the current variable.** The variable belongs to the render that created the handler. Read the next value in the next render.
- **Repeating a direct replacement when updates should compose.** Use updater functions when each update depends on pending state.
- **Calling a hook conditionally.** Keep hook calls in stable order and put conditions inside the hook’s logic.
- **Treating an empty dependency array as a universal “once” switch.** Effects still follow React’s lifecycle, including development checks, and should declare the reactive values they use.
- **Leaving out a dependency to prevent re-runs.** This can make the effect use stale values. Restructure the synchronization instead.
- **Forgetting cleanup.** A timer or subscription can outlive the state or component that started it.
- **Using an effect to derive display data.** Calculate values from props and state during render unless external synchronization is genuinely needed.

## In an interview

A concise explanation is: “Each render sees a state snapshot. Setters queue updates; direct values replace state, while updater functions calculate from the pending state in order. React may batch related updates. Hooks must be called in the same order so their state and effect positions stay consistent. Effects synchronize after commit, and when dependencies change React cleans up the previous synchronization before starting the next.”

If asked why an effect has a stale value, identify the render whose closure the callback captured. Then explain whether the correct fix is to add the changing value as a dependency or to use an updater function. Mention that a dependency array describes reactive inputs; it is not simply a switch for controlling frequency.

## Practice

1. Change `addThree` to call `setSeconds(seconds + 1)` three times. Starting at zero, predict the result and explain which render’s `seconds` each expression reads.
2. Remove `running` from the effect dependencies. Describe what happens when the timer is started, and why the effect no longer responds correctly to later renders.
3. Add a “Set to 10” button. Use a direct replacement for this complete value. Then add a button that increases the current value by ten using an updater.
4. Add a subscription in an effect. Identify exactly what setup starts and what cleanup must undo. Test the component with Strict Mode enabled and check that setup and cleanup remain symmetrical.

## Recap

State setters queue work; they do not rewrite the current render’s snapshot. Direct values replace state, while updater functions compose changes using pending state. Hooks need a stable call order. Dependency arrays describe reactive values used by effects, and React compares those dependencies with `Object.is`. Effects synchronize with external systems after commit; cleanup ends the previous synchronization when it is replaced or when the component is removed. Use these rules to explain the UI you see rather than relying on guessed render counts.

## Further reading

- [Queueing a Series of State Updates](https://react.dev/learn/queueing-a-series-of-state-updates) — React’s explanation of queued replacements and updater functions.
- [State as a Snapshot](https://react.dev/learn/state-as-a-snapshot) — why a setter does not change values in the current render.
- [Rules of Hooks](https://react.dev/reference/rules/rules-of-hooks) — the supported places and order for hook calls.
- [useState](https://react.dev/reference/react/useState) — state setters, updater functions, and batching notes.
- [useEffect](https://react.dev/reference/react/useEffect) — dependencies, setup, cleanup, and effect timing.
