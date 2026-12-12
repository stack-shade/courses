<!-- layout: title -->
# Runtime and Browser Behaviour
## Events · Modules · Memory · Tools
JavaScript Deep Dive · Module 3 · ~20 minutes

???
Browser bugs often come from runtime behavior rather than syntax. We will trace events, understand host boundaries, reason about memory retention, and gather evidence with browser tools.

---

<!-- layout: statement -->
# The browser coordinates work
```mermaid
flowchart LR
    U[User action] --> H[Browser host dispatches event]
    H --> L[JavaScript listener runs]
    L --> R[Browser continues other work]
    R -->|later callback| L
    E[JavaScript engine evaluates code] --> L
    A[DOM, timers, network APIs] --> H

- The engine evaluates JavaScript; the browser host provides APIs and coordinates external work.
- A listener can delay work that needs the main thread.

???
Treat the browser as a coordinator, not as one uninterrupted JavaScript program. The host dispatches events and provides APIs, while the engine evaluates your code. Scheduling details vary by kind of work, so use a trace instead of assuming every callback follows the same path.
```

---

<!-- layout: statement -->
# Trace an event through the DOM
1. **Capture:** listeners can run on the path toward the target.
2. **Target:** listeners handle the event at its target.
3. **Bubble:** if enabled, the event can travel back through ancestors.

- `event.target`: the event target exposed during dispatch.
- `event.currentTarget`: the object whose listener is running.
- Not every event bubbles; Shadow DOM can retarget events.

???
A listener on a container can receive an event whose target is a nested button, while its current target is the container. That distinction explains both event delegation and many confusing logs. For events crossing Shadow DOM boundaries, `composedPath()` can help inspect the path visible to the listener.

---

<!-- layout: statement -->
# Delegation and propagation controls
| Pattern | What it does | Keep in mind |
|---|---|---|
| Event delegation | Handles matching descendants from a stable ancestor | Check the target and confirm it belongs to the component |
| `stopPropagation()` | Stops travel along the event path | Other listeners on the same object can still run |
| `stopImmediatePropagation()` | Also stops later listeners on that object | Use only when that stronger behavior is intended |
| `preventDefault()` | Requests cancellation of a cancelable default action | Does not stop propagation |

???
Delegation can reduce per-item listener setup, especially when many similar descendants share an ancestor. It relies on an event reaching that ancestor, so check event behavior before choosing this pattern. Keep propagation boundaries explicit rather than using propagation controls to patch unclear ownership.

---

<!-- layout: statement -->
# Modules run inside a host
- ES modules have file-level scope, strict mode, and explicit imports and exports.
- Static imports form a module graph; imported bindings are live.
- Browsers provide web APIs; Node.js provides its own APIs and also supports CommonJS.
- Browser modules use `<script type='module'>`; Node.js can run `.mjs` files.

???
The JavaScript engine evaluates module code, but the host determines which APIs are available. A browser `document` is not automatically available in Node.js. When a module fails, distinguish a loading problem—such as a failed request—from an exception during evaluation.

---

<!-- layout: statement -->
# Memory follows reachability
- Objects can be collected when they are no longer reachable from roots.
- A long-lived reference can retain a large object graph, even after a DOM node is removed.
- Common risks: growing globals, timers, subscriptions, and closures retaining detached nodes.
- Define cleanup: cancel timers, unsubscribe, and remove listeners when needed.
- `WeakMap` can suit object-associated metadata; it is not a universal leak cure.

???
A detached node is not automatically a leak, and a cycle can be collected if nothing reachable points to it. The practical question is which reference still keeps an object alive longer than needed. Do not rely on when garbage collection or finalizers run; use cleanup as part of component design.

---

<!-- layout: statement -->
# Investigate with evidence
- Reproduce one specific interaction and inspect the Elements, Console, and Network panels.
- Use breakpoints or listener inspection to find which callbacks run and in what order.
- Record the same interaction with Performance tools; locate script, rendering, or other costly work.
- Compare heap snapshots after repeating the same scenario; inspect retaining paths.
- Change one thing, then repeat the same test under comparable conditions.

???
Start with a repeatable action, such as opening a panel and clicking Save once. A performance recording or heap snapshot provides evidence, but it does not automatically explain the product-level cause. Console logs and inspected objects can themselves keep values available, so remove investigation references when checking suspected retention.

---

<!-- layout: statement -->
# Worked example: target vs current target
```javascript
(() => {
  const root = document.createElement('div');
  const button = document.createElement('button');
  const label = document.createElement('span');
  label.textContent = 'Save';
  button.append(label);
  root.append(button);
  document.body.append(root);

  const controller = new AbortController();
  root.addEventListener('click', event => {
    console.log('root capture:', event.target.tagName, event.currentTarget.tagName);
  }, { capture: true, signal: controller.signal });
  button.addEventListener('click', event => {
    console.log('button:', event.target.tagName, event.currentTarget.tagName);
  }, { signal: controller.signal });
  root.addEventListener('click', event => {
    console.log('root bubble:', event.target.tagName, event.currentTarget.tagName);
    const matched = event.target.closest('button');
    if (matched && root.contains(matched)) console.log('delegated:', matched.textContent);
  }, { signal: controller.signal });

  label.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  controller.abort();
  root.remove();
})();

Expected: `root capture: SPAN DIV` → `button: SPAN BUTTON` → `root bubble: SPAN DIV` → `delegated: Save`

???
The nested span is the event target throughout this dispatch, while each listener sees its own object as the current target. The root capture listener runs before the event reaches the button; the root bubble listener runs on the return path. The abort signal removes the registered listeners, and the example then removes the root node.
```

---

<!-- layout: statement -->
# Trade-offs, pitfalls, and practice
- Use delegation for shared descendant actions; direct listeners may be clearer for a few fixed controls.
- Avoid assuming every event bubbles or that removing a node removes every reference to it.
- Do not confuse `preventDefault()` with stopping propagation, or treat `WeakMap` as cleanup.
- Practise: add a second button and distinguish actions without relying on DOM position.
- Practise: record one interaction, make one focused change, and compare a second recording.

???
Delegation adds target matching and can become harder to follow when unrelated actions share a container. Batching DOM reads and writes may help when repeated layout work is the measured cost, but avoid complicated changes without evidence. For each exercise, state your assumptions about bubbling, target type, and object reachability.

---

<!-- layout: recap -->
# Explain it, inspect it, verify it
- **Events:** trace capture, target, and optional bubbling; distinguish target from current target.
- **Modules:** separate engine evaluation from host APIs and module loading.
- **Memory:** reason about reachability and clean up retained work.
- **Tools:** reproduce, record, inspect, change one thing, and compare.

???
The browser host dispatches events and provides APIs; the JavaScript engine evaluates your code. Reachability explains retention, while developer tools help turn questions about behavior and performance into evidence. Use the same reproducible scenario to verify a focused fix.
