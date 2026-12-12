<!-- layout: title -->
# How React Renders

From a state update to the screen

**React Internals & Rendering** · Lesson 1 · Intermediate

???
We’ll trace how an update becomes a new interface, and distinguish React’s render work from its commit work. We’ll also see how list identity affects whether local state stays with the right item.

---

<!-- layout: statement -->
# Lesson slide 2
## A useful mental model

1. **Trigger** — an event or another update source
2. **Render** — calculate the next UI description
3. **Reconcile and commit** — match the previous UI and apply necessary host changes

> Rendering calculates; committing applies.

???
This three-stage model helps explain what happens after a state update. It is a guide, not a promise that every setter call causes exactly one render, commit, or browser paint.

---

<!-- layout: statement -->
# Lesson slide 3
## From update to screen

```mermaid
flowchart LR
    A["Event or update trigger"] --> B["State update"]
    B --> C["Render: calculate next UI"]
    C --> D["Reconcile with previous UI"]
    D --> E["Commit necessary host changes"]
    E --> F["Browser can display the result"]


A render can happen without a visible DOM change.

???
React uses the update to calculate a new description of the interface, then determines what needs to change in the host environment. The browser’s display is not itself a React phase, and a render does not guarantee a visible change.
```

---

<!-- layout: statement -->
# Lesson slide 4
## Render is not commit

| Render | Commit |
|---|---|
| Calls relevant components | Applies necessary host changes, such as DOM updates |
| Calculates what the UI should be | Can attach or update refs |
| Keep it pure | Does not map one-to-one to renders |

**Browser paint is separate.**

???
Keep component rendering pure so React can safely do render work without accidentally repeating external actions. If the calculated UI is right but the page looks wrong, inspect identity, committed DOM, effects, and code outside React too.

---

<!-- layout: statement -->
# Lesson slide 5
## State updates are requests

- A setter schedules a value for a future render; it does not replace the current handler’s state snapshot.
- Use an updater when the next value depends on pending state: `setCount(current => current + 1)`.
- React can batch updates or avoid work; don’t infer DOM changes from setter calls or render logs.
- Use effects to synchronize with external systems, not just to derive values that can be calculated during render.

???
A handler continues to see the state snapshot from the render that created it, so logging the variable immediately after a setter does not show the future value. Updater functions make dependencies on previous state explicit, while render counts remain a poor proxy for visible work.

---

<!-- layout: statement -->
# Lesson slide 6
## Reconciliation and identity

React uses **position**, **component type**, and, in lists, **keys** to decide which component corresponds to the next UI.

- Same identity can preserve component state.
- A different identity can reset it.
- A key is for matching siblings; it is not passed as a component prop.

???
Reconciliation connects the next UI description with the previous one. In a list, stable keys help React follow an item when its position changes, which matters whenever the item owns local state.

---

<!-- layout: statement -->
# Lesson slide 7
## Worked example: drafts follow people

`src/App.jsx` — Vite React app

```jsx
import { useState } from 'react';

const initialPeople = [
  { id: 'ada', name: 'Ada' },
  { id: 'ben', name: 'Ben' },
];

function PersonRow({ person }) {
  const [draft, setDraft] = useState(person.name);
  return <li>{person.name}: <input value={draft} onChange={e => setDraft(e.target.value)} /></li>;
}

export default function App() {
  const [people, setPeople] = useState(initialPeople);
  return <main>
    <button onClick={() => setPeople(current => [...current].reverse())}>Reverse order</button>
    <ul>{people.map(person => <PersonRow key={person.id} person={person} />)}</ul>
  </main>;
}


???
Type a draft for Ada, then reverse the list. Because each row uses the person’s stable ID as its key, Ada’s row identity—and its local draft—stays with Ada. The updater reverses a copied array rather than mutating the existing state.
```

---

<!-- layout: statement -->
# Lesson slide 8
## Stable keys vs. position keys

| `key={person.id}` | `key={index}` |
|---|---|
| Identity follows the person through a reorder | Identity stays attached to the position |
| Draft can remain with the same person | Draft can appear beside a different person |
| ID should be stable and unique among siblings | Suitable only when list positions won’t shift in relevant ways |

Use a changed key intentionally when you want to reset local state.

???
A stable key lets React match each row with the same item after the order changes. With an index key, a row’s state can stay at position zero even when a different person moves into that position. Resetting state with a changed key is useful only when discarding that state is intended.

---

<!-- layout: statement -->
# Lesson slide 9
## Avoid these traps · Practise this

- Don’t expect a setter to change the current state snapshot immediately.
- Don’t mutate state arrays or objects; return a new value.
- Don’t use indexes for lists that reorder, insert, or remove items.
- Don’t put side effects in component render logic or treat render logs as DOM-change logs.
- Practise: add a person with a stable ID, reverse the list, then compare stable keys with index keys.

???
When adding a person, give the item an identity that is stable and unique among its siblings; avoid generating a new key on each render. For a deeper experiment, log from the handler and row, compare Strict Mode settings, and distinguish component logs from visible changes.

---

<!-- layout: recap -->
# Lesson slide 10
## Recap

**Trigger → render → reconcile → commit**

- State setters request future UI; the current handler sees its render’s snapshot.
- Rendering calculates; committing applies necessary host changes.
- Stable keys help preserve the right item identity and local state through list changes.
- Keep rendering pure, update state immutably, and measure user-visible behavior—not render counts.

???
A state update is not a direct instruction to change a particular DOM node; React calculates the next UI and commits necessary changes. When debugging a reordered list, check whether keys represent stable item identity, and remember that component calls and screen changes are different observations.
