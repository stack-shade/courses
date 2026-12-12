<!-- layout: title -->
# Memoization, Suspense, and Server–Client Boundaries
## Performance and modern React

- Separate three questions: what work can be skipped, how waiting is shown, and where code runs.
- Aim for correct, understandable UI—not zero renders.

???
This lesson separates three decisions that are often conflated as making React faster. You will learn when each tool helps and what it cannot guarantee.

---

<!-- layout: statement -->
# One update, distinct concerns

```mermaid
flowchart LR
  A[Update scheduled] --> B[Render: calculate UI]
  B --> C{Can rendering finish?}
  C -->|Supported resource not ready| D[Suspense UI]
  D --> B
  C -->|Yes| E[Commit necessary host changes]
  B -. repeated work .-> F[Memoization may skip work]
  G[Server/client boundary] --> H[Where components execute]


- A render does not necessarily change the DOM.
- Memoization, Suspense, and server/client boundaries solve different problems.

???
Render calculates what the UI should look like, while commit applies necessary changes to the host environment. Memoization can reduce repeated render work, Suspense coordinates waiting for supported resources, and component boundaries describe where code runs.
```

---

<!-- layout: statement -->
# Three memoization APIs

| API | What it may skip or reuse | What it checks |
|---|---|---|
| `memo(Component)` | A component render | Props, compared individually with `Object.is` by default |
| `useMemo(fn, deps)` | A calculated value | Dependency values with `Object.is` |
| `useCallback(fn, deps)` | A function value | Dependency values with `Object.is` |

- These are performance optimizations, not correctness guarantees.
- State or context changes can still render a memoized component.
- New object, array, or function identities can defeat prop comparison.

???
Memoization is useful only when repeated work matters or a consumer needs stable identity. A cache may not be reused, so the UI must remain correct without it. Stabilizing every value adds code and dependency maintenance of its own.

---

<!-- layout: statement -->
# Catalogue example: cache derived filtering

```jsx
const visibleProducts = useMemo(() => {
  const normalizedQuery = query.trim().toLowerCase();
  return products.filter((product) =>
    product.name.toLowerCase().includes(normalizedQuery)
  );
}, [query]);

const ProductRow = memo(function ProductRow({ product, onSelect }) {
  return (
    <button onClick={() => onSelect(product.id)}>
      {product.name} — ${product.price}
    </button>
  );
});


- Here, `products` is declared outside the component and `query` is the changing filter input.
- If products become a prop, include that prop in the dependency list.
- Removing these optimizations should not change filtering or selection behavior.

???
The filtered list is derived from the product data and search text, so caching it is optional and must use the right dependencies. Stable product objects and the state setter can make rows eligible for memoization when their props stay the same. Eligibility is not a promise that React will never render them.
```

---

<!-- layout: statement -->
# Start the worked example

```bash
npm create vite@latest shade-demo -- --template react
cd shade-demo
npm install


- Add the lesson’s `App.jsx` and `ProductDetails.jsx` files to `src`.
- Start the development server with `npm run dev` and open the local URL Vite prints.
- Search for `tea`, then select a product to inspect its details.

???
These commands create the Vite React project used by the example. Add the two lesson files before starting the server; the page should show a search field and three products. A fast lazy-module load may make the fallback too brief to notice.
```

---

<!-- layout: statement -->
# Suspense coordinates supported waiting

- A `<Suspense>` boundary can show its `fallback` when a descendant suspends during rendering.
- `lazy(() => import(...))` is a built-in example; some frameworks and data libraries also support Suspense data loading.
- An ordinary fetch started in an Effect does not suspend by itself.
- Loading UI is not error handling: failures need a separate strategy.

???
Suspense is useful only when the work underneath uses a supported integration. Choose a boundary size that lets useful independent content appear without fragmenting the experience. Test slow and failed loads, and do not assume a fallback will always be visibly painted.

---

<!-- layout: statement -->
# Server and Client Components: a capability boundary

| Server Component | Client Component |
|---|---|
| Can run as part of server rendering and use server-side resources | Can use state, event handlers, and other client interaction features |
| Cannot use state, Effects, or browser APIs | Participates in the client module graph |
| Keep server-only work here | Mark a client entry point with `'use client'` in supporting frameworks |

- A Client Component may still contribute to initial server-rendered HTML.
- Keep the client boundary where interactivity begins; pass only permitted, necessary data across it.
- Frameworks define the exact setup and boundary rules.

???
Client does not mean that a component only appears after the browser loads; it describes its client-side capabilities and module graph. A small interactive search control can sit beside server-rendered catalogue data. Do not pass server-only objects or arbitrary functions across the boundary unless the framework explicitly supports that pattern.

---

<!-- layout: statement -->
# Trade-offs and common failure modes

- **Memoize by instinct:** profile or identify repeated costly work first.
- **Assume `memo` blocks every render:** changed props, component state, or consumed context can still cause rendering.
- **Omit dependencies:** stale cached values are a correctness bug.
- **Treat Suspense as universal async handling:** ordinary Effects do not activate it automatically, and it does not handle errors.
- **Use `'use client'` everywhere:** broad client boundaries add client-side code and constraints.
- **Confuse server rendering with Server Components:** initial HTML generation and component execution boundaries are related, not interchangeable.

???
Each tool has a cost as well as a potential benefit. A broad Suspense boundary can make unrelated content wait, while many small boundaries can fragment the experience. Keep secrets and server-only dependencies out of client modules, and verify the behavior you are optimizing.

---

<!-- layout: statement -->
# Practise the reasoning

1. Remove `memo` and `useMemo`; confirm filtering and selection still work.
2. Make products a prop; identify every value the filtering calculation reads and add its dependencies.
3. Add a separate lazy panel; decide whether it should load independently or alongside product details.
4. In a Server Components framework, identify which files need client capabilities and check its boundary rules.

**Interview habit:** explain what the optimization assumes, what can still render, and how you would test loading and interaction behavior.

???
These exercises test whether the design remains correct without its optimizations and whether dependencies match the values being read. For the lazy panel, consider what content users can usefully see while each region loads. In an interview, connect the tool to the observed symptom and describe how you would verify its effect.

---

<!-- layout: recap -->
# Recap: choose the tool for the problem

- **Memoization** may reduce repeated work; correctness must not depend on its cache.
- **Suspense** organizes loading UI for supported sources; it is not error handling.
- **Server/client boundaries** divide execution and capabilities; use the smallest clear client boundary that supports interaction.
- Profile, check assumptions, and test the experience users actually see.

???
The central lesson is to keep performance, loading, and execution boundaries as separate decisions. Use evidence to justify memoization, an appropriate boundary for supported waiting, and a deliberate server/client split. Correct behavior and a clear user experience remain the goal.
