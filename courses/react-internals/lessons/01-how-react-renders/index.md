---
title: "How React Renders"
slug: "01-how-react-renders"
number: 1
module: "how-react-renders"
summary: "Trace a React state update from its trigger through rendering and reconciliation to the committed interface."
objectives:
  - "Describe how a state update can lead to a screen change."
  - "Distinguish React's render and commit phases."
  - "Explain how component type, position, and keys affect preserved state."
  - "Identify common causes of incorrect or wasteful rendering."
prerequisites: []
estimatedMinutes: 15
status: "draft"
sources:
  - title: "React Learn"
    url: "https://react.dev/learn"
  - title: "React Reference"
    url: "https://react.dev/reference/react"
  - title: "React Server Components"
    url: "https://react.dev/reference/rsc/server-components"
---


## Why this matters

You edit a name in a list, press **Reverse order**, and the names move—but the text you typed stays in the wrong row. The button works, the list looks plausible, and yet the interface has connected a piece of local state to the wrong person.

That kind of bug becomes easier to diagnose when you know what React considers the same component over time. A state update does not directly instruct the browser to change a particular element. React uses the update to calculate a new description of the interface, compares it with the previous one, and commits the necessary changes.

This lesson follows that path. You will see where rendering ends and committing begins, and why keys help React preserve the right state when a list changes.

## Mental model

Think in three broad stages:

1. **An update is triggered.** An event handler, a parent render, or another React mechanism leads React to consider new UI.
2. **React renders.** It calls relevant components to calculate the next description of the interface.
3. **React commits.** It applies the required changes to the host environment, such as the browser DOM.

This is a useful model, not a promise that each update produces exactly one component call, one DOM change, or one paint. React can batch updates, skip work in some cases, or render more than once. A render may not result in a commit if React determines nothing needs changing. The browser’s paint is also not a React phase.

A key distinction: **rendering calculates; committing applies**. Keep side effects out of rendering so React can safely perform render work without accidentally repeating an external action.

## From a state update to the screen

A state setter asks React to use a different state value for a future render. It does not change the state variable in the currently running function. That variable is a snapshot: the event handler continues to see the values from the render that created it.

For example:

```js
function handleClick() {
  setCount(count + 1);
  console.log(count); // The value from this render
}
```

The log does not prove the update failed. It reads the current handler’s snapshot, not a value synchronously replaced by the setter. If a new value depends on pending state, use an updater function:

```js
setCount(current => current + 1);
```

React can process updates according to its batching rules. Do not assume that each setter call means one render or one commit. When you need multiple updates based on previous state, updater functions make that dependency explicit.

```mermaid
flowchart TD
    A["An event or other update trigger"] --> B["React receives a state update"]
    B --> C["Render: calculate the next UI"]
    C --> D["Reconcile: compare with the previous UI"]
    D --> E["Commit: apply required host changes"]
    E --> F["The browser can display the committed result"]
```

The diagram shows the common path, not a fixed count of internal steps. In particular, a render can happen without a visible DOM change. During development, Strict Mode can also make some render-related functions run more than once to help reveal impure code.

## Render and commit

During **render**, React calls component functions and uses their results to determine what the interface should look like. Rendering should be pure: given the same props, state, and context, a component should return the same UI description without changing external systems.

During **commit**, React applies changes to the host environment. In a browser, that can mean updating, inserting, or removing DOM nodes. React does not need to rewrite every node just because a component rendered. It can keep host elements that remain appropriate and update only what needs to change.

| Phase | Main question | Good work here | Avoid here |
|---|---|---|---|
| Render | “What should the UI be?” | Calculate JSX from props and state | Mutating shared data or performing network requests |
| Commit | “What host changes are needed?” | Apply DOM changes and attach refs | Treating it as a guaranteed one-to-one match with renders |
| Browser display | “What becomes visible?” | Paint the current page when the browser does so | Assuming every render causes a paint |

Effects are related to this lifecycle but are not the render itself. `useEffect` is for synchronizing with external systems after a commit; it should not be used merely to derive a value that can be calculated during render. `useLayoutEffect` runs at a different point around browser display and is intended for cases that need layout work before paint. Choose effects for a real synchronization need, not as a general “after render” hook.

```mermaid
flowchart LR
    subgraph Render["Render phase"]
      R1["Call components"]
      R2["Calculate next UI"]
      R1 --> R2
    end
    subgraph Commit["Commit phase"]
      C1["Apply necessary DOM changes"]
      C2["Attach or update refs"]
      C1 --> C2
    end
    R2 --> C1
    C2 --> B["Browser display and relevant effects"]
```

The boundary matters when debugging. If the calculated JSX is wrong, inspect props, state, and render logic. If the JSX is right but the browser shows something unexpected, inspect identity, the committed DOM, effects, and any code outside React that may also be changing the page.

## Reconciliation and keys

Reconciliation is React’s process of deciding how a new UI description relates to the previous one. For a component, identity depends on where it appears in the rendered structure, its type, and—in lists—its key. When React treats a component as the same component, it can preserve its state. When it treats it as a different one, state is reset for that identity.

A key gives React a stable way to identify a list item among its siblings. A database ID is often a good choice if it is stable and unique in that list. A key is not a prop: `key={person.id}` helps React reconcile, but the component must receive `person` separately if it needs the ID as data.

Consider two people whose order changes:

```mermaid
flowchart LR
    subgraph Before["Before: Ada, then Ben"]
      A0["Position 0: Ada, key a"]
      B1["Position 1: Ben, key b"]
    end
    subgraph After["After: Ben, then Ada"]
      B0["Position 0: Ben, key b"]
      A1["Position 1: Ada, key a"]
    end
    A0 -. "identity follows key a" .-> A1
    B1 -. "identity follows key b" .-> B0
```

With stable keys, React can match each person’s component across the reorder. With an array index as the key, the identity instead stays attached to each position. If each row has local state, that state can then appear beside a different person after the order changes.

Keys need to be unique among siblings, not across the whole application. A key should also be stable for the item it represents. Generating a new random key every render makes React see a new identity each time and can reset local state. Changing a key intentionally is useful when you want to reset a component’s state, such as starting a fresh form for a different record.

## Worked example

This example keeps a draft in each row while allowing the list to reverse. Stable keys make the draft stay with the same person.

Create a React project with Vite, then replace `src/App.jsx` with the code below:

```sh
npm create vite@latest render-lab -- --template react
cd render-lab
npm install
npm run dev
```

```jsx
import { useState } from 'react';

const initialPeople = [
  { id: 'ada', name: 'Ada' },
  { id: 'ben', name: 'Ben' },
];

function PersonRow({ person }) {
  const [draft, setDraft] = useState(person.name);

  return (
    <li>
      <label>
        {person.name}'s draft:{' '}
        <input
          value={draft}
          onChange={event => setDraft(event.target.value)}
        />
      </label>
    </li>
  );
}

export default function App() {
  const [people, setPeople] = useState(initialPeople);

  return (
    <main>
      <button onClick={() => setPeople(current => [...current].reverse())}>
        Reverse order
      </button>
      <p>Order: {people.map(person => person.id).join(' → ')}</p>
      <ul>
        {people.map(person => (
          <PersonRow key={person.id} person={person} />
        ))}
      </ul>
    </main>
  );
}
```

In the browser, type a different draft for Ada and then press **Reverse order**. Ben appears first, Ada second, and the edited draft remains with Ada. The order text changes from `ada → ben` to `ben → ada`.

Follow the update step by step:

1. **The click triggers an update.** The handler calls `setPeople` with a function. The function receives the pending array and returns a reversed copy. It does not mutate the existing array.
2. **React renders from the next state.** `App` uses the new order to produce its list. Each `PersonRow` receives its person as a prop. The row’s `useState` value is not reinitialized just because its prop changed.
3. **React reconciles the list.** It matches rows by their stable keys. Ada’s row remains Ada’s row even though its position changed; the same is true for Ben’s.
4. **React commits necessary changes.** The browser DOM is updated to reflect the new order. The draft input value remains connected to the same row identity.

The critical line is `key={person.id}`. To observe the failure mode, change the map to use the index:

```jsx
{people.map((person, index) => (
  <PersonRow key={index} person={person} />
))}
```

Now the component at position zero keeps the state previously associated with position zero, even though that position receives a different person after reversal. If you edited Ada’s draft, that value can appear in Ben’s row. The input is controlled by `draft`, so React displays the row’s preserved state rather than resetting it to the new person’s name.

The update function uses `[...current].reverse()` instead of calling `current.reverse()`. Reversing the existing state array would mutate data that React or another part of the application may still rely on. The copied array makes the update explicit and predictable.

A compact animation of the same path:

```json
{
  "title": "From click to committed order",
  "frames": [
    { "label": "Event", "detail": "The user clicks Reverse order." },
    { "label": "Update", "detail": "The updater returns a reversed copy of the people array." },
    { "label": "Render", "detail": "App calculates rows in the new order." },
    { "label": "Commit", "detail": "React applies the necessary DOM changes." }
  ]
}
```

The example assumes the IDs are stable and unique among these siblings. If records can be deleted, inserted, or renamed, keep the identity separate from the displayed name. A name is not a reliable key if two people can share it or if it can change.

## Trade-offs and failure modes

Stable keys require a suitable identity. If the data has no persistent ID, a carefully assigned ID can work, but it must be created when the item is created—not regenerated during every render. Using an array index is reasonable only when the list is static and items will not be reordered, inserted, or removed in ways that change their positions.

State preservation is not always the desired outcome. If a form should be cleared when it switches to a different record, a key based on that record’s identity can make the reset explicit. That reset also discards the component’s local state, so it should be intentional.

Render counts are a weak measure of user-visible work. A render can calculate the same UI, and React may render without committing a change. Conversely, a small state update can require a visible change. Measure the behavior that matters, and use the React Profiler when investigating performance rather than inferring it from a log inside a component.

```json
{
  "title": "Identity during a reorder",
  "frames": [
    { "label": "Before", "detail": "Ada is at position zero with key ada." },
    { "label": "Reorder", "detail": "Ben moves to position zero; Ada moves to position one." },
    { "label": "Stable keys", "detail": "The ada key keeps Ada's row state with Ada." },
    { "label": "Index keys", "detail": "The position-zero state can now appear beside Ben." }
  ]
}
```

## Common mistakes

- **Expecting a setter to change a variable immediately.** State belongs to a render snapshot; schedule the update and reason from the next render.
- **Mutating state arrays or objects.** Return a new value so the update describes a change without altering the previous snapshot.
- **Using array indexes for a reorderable list.** Position is not the same as item identity.
- **Putting side effects in a component body.** Render work may be repeated; synchronize with external systems in an appropriate effect or event handler.
- **Treating a render log as a DOM-change log.** Component calls and committed DOM changes are different observations.
- **Assuming a key is available as a prop.** Pass the needed data explicitly as another prop.

## In an interview

A concise explanation is: “A state setter schedules an update; React renders components to calculate the next UI, reconciles it with the previous UI, and commits necessary host changes. A render is not the same as a DOM mutation. In a list, stable keys help React match item identity across changes, which affects whether component state is preserved.”

Then add a caveat: “The number of renders and commits is not guaranteed to match setter calls, because React can batch or avoid work. Render logic should stay pure.” This demonstrates both the useful model and its limits.

## Practice

1. Change the example to add a third person. Give that person a stable ID. What happens to the other drafts when you add the new row?
2. Replace the key with the person’s name. What assumption must be true for that to identify rows safely?
3. Make the row’s draft reset when its person changes. Which identity boundary would you change, and what state would be discarded?
4. In a separate experiment, log from the click handler and from `PersonRow`. Why should you avoid expecting a fixed number of component logs? Try the experiment with and without development Strict Mode, and distinguish logs from visible changes.

## Recap

A state update is a request for React to calculate UI from new state, not an immediate DOM instruction. Rendering calculates; committing applies necessary host changes. Reconciliation decides which previous components correspond to the next UI. Stable keys help preserve list-item identity and local state through reordering. Keep render logic pure, update state immutably, and treat render counts as an implementation detail rather than a measure of screen changes.

## Further reading

- [Render and Commit](https://react.dev/learn/render-and-commit) — React’s overview of the two phases.
- [State as a Snapshot](https://react.dev/learn/state-as-a-snapshot) — why a setter does not change the current handler’s state variable.
- [Queueing a Series of State Updates](https://react.dev/learn/queueing-a-series-of-state-updates) — how React processes state updates.
- [Preserving and Resetting State](https://react.dev/learn/preserving-and-resetting-state) — how position, type, and keys affect state identity.
- [Rendering Lists](https://react.dev/learn/rendering-lists) — how to supply keys for list items.
