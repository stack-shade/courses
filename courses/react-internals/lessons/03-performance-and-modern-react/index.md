---
title: "Memoization, Suspense, and Server–Client Boundaries"
slug: "03-performance-and-modern-react"
number: 3
module: "performance-and-modern-react"
summary: "Learn when memoization helps, how Suspense coordinates loading UI, and where server and client components meet."
objectives:
  - "Explain what memo, useMemo, and useCallback can and cannot optimize."
  - "Describe how Suspense boundaries show loading UI for supported sources."
  - "Distinguish server components from client components and identify their boundary."
  - "Recognise common performance and architecture failure modes."
prerequisites: []
estimatedMinutes: 25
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

A product catalogue feels slow. Typing one character into its search box makes every product row render again. Clicking a product sometimes replaces the whole page with a spinner. Meanwhile, a teammate proposes moving the catalogue to the server, but the search box still needs to respond to keystrokes.

These symptoms involve three different decisions: whether to skip work, how to represent waiting, and where code runs. Treating them as one “make React faster” problem tends to produce unnecessary caches, confusing loading states, or a client/server split that cannot support the UI.

This lesson gives you a way to reason about each decision separately. The aim is not to prevent every render or make every component a server component. It is to choose an approach that preserves correct behaviour and makes the actual bottleneck easier to address.

## Mental model

React work is commonly described in two phases. During **render**, React calls components and determines what the UI should look like. During **commit**, React applies the necessary changes to the host environment, such as the DOM. A component render does not necessarily mean React changed the DOM: the resulting UI may be the same.

```mermaid
flowchart LR
  A[Update is scheduled] --> B[Render: calculate UI]
  B --> C{Can work finish?}
  C -->|No, needs supported resource| D[Show or retain Suspense UI]
  D --> B
  C -->|Yes| E[Commit necessary changes]
```

Memoization can reduce repeated calculation or component rendering during render. Suspense provides a way for a subtree to declare that it cannot yet finish rendering because a supported resource is not ready. Server and client components determine where parts of the component tree execute and which parts need client-side JavaScript.

These tools solve different problems. A cache is not a loading state, a loading boundary does not make expensive calculations cheap, and moving code to the server does not automatically make client interactions faster.

## Memoization: a performance hint, not a correctness tool

React offers three related APIs:

| API | What it can skip | What it compares or caches |
|---|---|---|
| `memo(Component)` | A component render when its props are unchanged | Props are compared individually using `Object.is` by default |
| `useMemo(fn, deps)` | Recalculating a value | Dependency values are compared using `Object.is` |
| `useCallback(fn, deps)` | Creating a new function value | Dependency values are compared using `Object.is` |

“Can skip” matters. `memo` is a performance optimization, not a promise that a component will never render. A memoized component can still render when its own state changes or when context it reads changes. A changed prop also makes it render. Likewise, code must remain correct if a `useMemo` cache is not reused.

A new object, array, or function created during each parent render has a new identity. Passing it to a memoized child can therefore defeat shallow prop comparison, even when its contents look the same. Conversely, stabilizing every value has a cost: more dependencies to maintain, more code to understand, and sometimes extra work to compare.

```mermaid
flowchart TD
  A[Parent renders] --> B{Child props compare equal?}
  B -->|Yes| C[Memo may reuse child result]
  B -->|No| D[Child renders]
  E[Child state or used context changes] --> D
```

Use memoization when you have evidence that repeated work matters or when stable identity is needed by a consumer. For example, a large filtering calculation may be worth caching if it is recalculated often and its inputs usually stay the same. A tiny calculation may be clearer without a cache. If React Compiler is enabled in a project, it may automatically memoize components and values; check the project’s configuration and guidance before adding manual memoization by habit.

Here is a compact animation of the decision:

```json
{
  "frames": [
    { "label": "Parent update", "highlight": ["parent"], "caption": "A parent renders again." },
    { "label": "Compare props", "highlight": ["props"], "caption": "React compares the memoized child's props." },
    { "label": "Reuse or render", "highlight": ["child"], "caption": "Equal props may let React skip this child render." }
  ]
}
```

## Suspense: loading UI for supported work

A `<Suspense>` boundary describes what React should show if a descendant suspends while rendering. Its `fallback` might be a small loading message, a skeleton, or a larger placeholder. The boundary is useful only when the work underneath uses a Suspense-enabled source.

`lazy(() => import(...))` is a built-in example: React can wait for the component’s code to load. Some frameworks and data libraries also integrate data loading with Suspense. By contrast, starting a fetch in an Effect and setting local state when it completes does not, by itself, make that fetch suspend. Check the integration’s documentation rather than assuming every asynchronous operation activates Suspense.

Choose the boundary’s size based on what can usefully appear together. A single boundary around a whole page can make unrelated content wait behind one slow part. Several boundaries can reveal independent regions separately, but too many can create a fragmented experience. A fallback is not guaranteed to be visibly painted: the resource might resolve quickly.

Suspense is also not an error boundary. A rejected lazy import or failed request needs an error-handling strategy as well as loading UI. During updates, React’s treatment of already-visible content can depend on how the update is scheduled and whether it is a transition. Test the interaction the user actually experiences instead of assuming a fallback always replaces the current screen.

```mermaid
sequenceDiagram
  participant R as React
  participant B as Suspense boundary
  participant L as Lazy component
  R->>L: Render component
  L-->>R: Code is not ready
  R->>B: Use fallback for this boundary
  L-->>R: Module becomes available
  R->>L: Retry rendering
  R->>B: Commit completed UI
```

A second short animation:

```json
{
  "frames": [
    { "label": "Attempt", "highlight": ["child"], "caption": "A child needs a supported resource." },
    { "label": "Wait", "highlight": ["fallback"], "caption": "The boundary can show its fallback." },
    { "label": "Retry", "highlight": ["child", "content"], "caption": "When ready, React can render the content." }
  ]
}
```

## Server and client component boundaries

Server Components and Client Components describe where components execute; they are not simply two visual styles. A Server Component can run as part of server rendering and can use server-side resources. It cannot use client-only features such as state, Effects, or browser APIs. A Client Component can use interaction features such as `useState` and event handlers.

In frameworks that support React Server Components, a file marked with `'use client'` establishes a client entry point. Its imported dependencies belong to the client module graph. You generally mark the boundary where client interactivity begins, rather than adding the directive to every file. Frameworks determine the exact setup, transport, and constraints, so follow the framework’s instructions.

A Client Component can still be rendered into initial HTML by a framework. “Client” does not mean “only appears after the browser loads.” It means the component participates in the client-side module graph and can support client interactions. This differs from the question of whether initial HTML is generated on a server.

```mermaid
flowchart LR
  A[Server page] --> B[Server-rendered catalogue data]
  A --> C[Client search control]
  C --> D[Browser state and event handlers]
  A --> E[Client module imports]
  E --> F[Client JavaScript bundle]
```

Props crossing a server/client boundary must satisfy the serialization and transport rules of the framework in use. Do not assume that a server-only object, database connection, or arbitrary function can be passed to a client component. Keep server-only work on the server, and pass the client component only the data it needs. Some frameworks support patterns where server-rendered content is passed through a client component as a slot or child; the details are framework-specific.

The boundary is an architectural choice as well as a performance choice. Moving a static data-heavy region to the server may reduce the client’s responsibilities, while the search input still needs to run on the client. It does not follow that every descendant should become a Client Component: a small interactive island can often receive the data it needs from a server-rendered parent.

## Worked example

The catalogue problem has three useful properties: the product data is stable, filtering depends on the search text, and selecting a product loads a separate details component. The example uses `useMemo` for the filtered list, `memo` for rows, and `Suspense` for the lazy component. These are choices to inspect, not mandatory patterns for every catalogue.

Assume a standard Vite React project. Create it with:

```sh
npm create vite@latest shade-demo -- --template react
cd shade-demo
npm install
```

Replace `src/App.jsx` with:

```jsx
import { lazy, memo, Suspense, useMemo, useState } from "react";

const products = [
  { id: "tea", name: "Green tea", price: 8 },
  { id: "coffee", name: "Coffee", price: 12 },
  { id: "cocoa", name: "Cocoa", price: 10 },
];

const ProductDetails = lazy(() => import("./ProductDetails.jsx"));

const ProductRow = memo(function ProductRow({ product, onSelect }) {
  return (
    <li>
      <button onClick={() => onSelect(product.id)}>
        {product.name} — ${product.price}
      </button>
    </li>
  );
});

export default function App() {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState(null);

  const visibleProducts = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return products.filter((product) =>
      product.name.toLowerCase().includes(normalizedQuery)
    );
  }, [query]);

  return (
    <main>
      <h1>Catalogue</h1>
      <label>
        Search products
        <input value={query} onChange={(event) => setQuery(event.target.value)} />
      </label>

      <ul>
        {visibleProducts.map((product) => (
          <ProductRow
            key={product.id}
            product={product}
            onSelect={setSelectedId}
          />
        ))}
      </ul>

      {selectedId && (
        <Suspense fallback={<p>Loading product details…</p>}>
          <ProductDetails id={selectedId} />
        </Suspense>
      )}
    </main>
  );
}
```

Create `src/ProductDetails.jsx`:

```jsx
const descriptions = {
  tea: "A mild, fragrant tea.",
  coffee: "A rich, roasted coffee.",
  cocoa: "A smooth cocoa drink.",
};

export default function ProductDetails({ id }) {
  return <p>Details: {descriptions[id] ?? "No description available."}</p>;
}
```

Run the development server:

```sh
npm run dev
```

Open the local URL printed by Vite. The expected page has a “Catalogue” heading, a search field, and three product buttons. Typing `tea` leaves the Green tea row. Selecting a product displays its details; while the lazy module is loading, React can use the boundary’s fallback. A fast local load may make that fallback too brief to notice.

Now examine why each optimization might help. The product array is declared outside the component, so its product objects retain their identities across renders. `setSelectedId` is the stable setter returned by `useState`. A row receiving the same product and setter can therefore be eligible for `memo` to skip rendering when the parent updates. Rows that disappear or receive different props still need the appropriate update.

The filtered array is derived from `products` and `query`. In this example the product list is fixed, so `query` is the only changing dependency. `useMemo` can reuse the filtered result when the query is unchanged. It is not required for correctness: removing `useMemo` should still show the same products. In a real component that receives `products` as a prop, include that prop in the dependency list. If its parent creates a new array every render, the calculation will run again because the array identity changes.

The lazy import separates the details module into a loadable unit in build systems that support this pattern. The boundary makes the waiting state explicit. It does not fetch product data, and the example’s local descriptions are immediately available once the module loads. In a real application, asynchronous data loading needs a supported Suspense integration or another explicit loading strategy.

## Trade-offs and failure modes

A useful optimization has a reason and a measurable or observable benefit. If profiling shows that a child repeatedly renders expensively while its inputs remain stable, `memo` may be worth testing. If the calculation is costly and its dependencies often remain unchanged, `useMemo` may help. If neither condition applies, the extra code can make the component harder to maintain without a meaningful gain.

| Choice | Potential benefit | Cost or limitation |
|---|---|---|
| `memo` | Skips some renders when props compare equal | Changed identity, state, or context can still cause rendering |
| `useMemo` | Reuses a calculated value for equal dependencies | Cache adds complexity; dependencies must be correct |
| Suspense boundary | Organises a loading state around supported work | Poor boundary size can block too much or fragment the UI |
| Client boundary | Enables browser interactions in a subtree | Adds client-side code and boundary constraints |

Suspense also has a user-experience trade-off. A fallback that hides too much can make a page feel less stable; a fallback that is too subtle may not explain why content is missing. Consider whether existing content should remain visible during an update, and test slow and failed loads. A loading state and an error state represent different outcomes.

Server/client boundaries bring data and security considerations. Keep secrets and server-only dependencies out of client modules. Pass only the data the browser needs, and avoid moving a broad subtree to the client merely because one control is interactive. Conversely, a server-rendered component cannot provide browser event handling by itself.

## Common mistakes

- **Memoizing by instinct.** First identify repeated work or a costly render. Then compare behaviour with and without the optimization.
- **Expecting `memo` to block all renders.** Component state, consumed context, and changed props still matter.
- **Omitting dependencies.** A cached calculation must reflect every reactive value it reads. Stale values are a correctness bug, not a performance technique.
- **Expecting any Promise to activate Suspense.** Effects and ordinary fetch calls do not become Suspense-aware automatically.
- **Treating Suspense as error handling.** Add a separate strategy for failures.
- **Using `'use client'` everywhere.** Put the boundary where client capabilities are needed, and check the framework’s rules.
- **Confusing server rendering with Server Components.** Initial HTML generation and component execution boundaries are related concepts, but they are not interchangeable.

## In an interview

A strong answer starts by separating the symptom from the tool. “I would profile first; if a costly child renders repeatedly with stable props, I would consider `memo` and check prop identity. I would use `useMemo` for a demonstrably expensive derived value, not as a correctness requirement.”

For Suspense, explain that a boundary provides a fallback when a descendant suspends through a supported integration. It does not make every asynchronous operation suspend and does not replace error handling. For Server and Client Components, describe where code executes and what capabilities it needs. Mention that framework details govern the boundary and that client components may still contribute to initial server-rendered HTML.

Interviewers often want the limits as much as the definitions. Explain what could still cause a render, what assumptions your optimization relies on, and how you would test the loading or interaction behaviour.

## Practice

1. Remove `memo` and `useMemo` from the example. Confirm that filtering and selection still work.
2. Change the product array to a prop. What should go in the filtering calculation’s dependency list?
3. Add a second Suspense boundary around a separate lazy panel. Decide whether it should load independently or wait with the product details.
4. Identify which files need client capabilities in a framework that supports Server Components. Check its documentation for permitted props across the boundary.

## Recap

Memoization can reduce repeated work, but it must not be needed for correctness. Suspense coordinates loading UI only for supported sources, and it is distinct from error handling. Server and Client Components divide execution and capabilities; use the smallest clear client boundary that supports the required interactions.

## Further reading

- [React `memo`](https://react.dev/reference/react/memo) and [`useMemo`](https://react.dev/reference/react/useMemo): comparison behaviour, dependencies, and optimization caveats.
- [React `Suspense`](https://react.dev/reference/react/Suspense): boundary behaviour and supported use cases.
- [Server Components](https://react.dev/reference/rsc/server-components) and [`'use client'`](https://react.dev/reference/rsc/use-client): component execution and client module boundaries.
