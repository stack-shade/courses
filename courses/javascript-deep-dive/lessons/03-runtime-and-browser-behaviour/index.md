---
title: "Runtime and Browser Behaviour: Events, Modules, Memory, and Tools"
slug: "03-runtime-and-browser-behaviour"
number: 3
module: "runtime-and-browser-behaviour"
summary: "Trace DOM events, understand how modules run in browser hosts, recognize memory-retention patterns, and use developer tools to investigate behaviour and performance."
objectives:
  - "Trace an event through capture, target, and bubbling phases."
  - "Explain how JavaScript modules and browser host APIs interact."
  - "Identify common causes of retained objects and avoid relying on garbage-collection timing."
  - "Use browser developer tools to investigate runtime behaviour and performance."
  - "Choose practical cleanup and measurement strategies."
prerequisites: []
estimatedMinutes: 20
status: "draft"
sources:
  - title: "DOM Standard — Events"
    url: "https://dom.spec.whatwg.org/#events"
  - title: "MDN — JavaScript modules"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules"
  - title: "MDN — Memory management"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Memory_management"
  - title: "Chrome DevTools — Fix memory problems"
    url: "https://developer.chrome.com/docs/devtools/memory-problems/"
  - title: "Chrome DevTools — Performance"
    url: "https://developer.chrome.com/docs/devtools/performance/"
---


## Why this matters

A settings panel looks correct until one click saves twice. A page works during testing, then slows down after it has been open for hours. A script runs locally but fails when loaded as a module. These problems are often not syntax errors: they arise from how the browser delivers events, loads modules, retains objects, and schedules work.

Knowing the browser runtime gives you a way to explain what you observe. Instead of adding another handler or guessing at a performance fix, you can inspect the event path, identify which references keep an object alive, or record the work happening around a slow interaction.

This lesson focuses on four connected skills: tracing DOM events, understanding the division between JavaScript and browser APIs, reasoning about memory, and debugging with evidence. The examples assume a modern browser with standard DOM and ES module support. Tool names and some details vary between browsers.

## Mental model

JavaScript code runs inside a host environment. In a browser, the JavaScript engine evaluates the language, while the browser provides facilities such as the DOM, timers, networking, and event delivery. A callback that responds to a click is JavaScript, but the browser decides when that click event is dispatched.

Think of the browser as coordinating work rather than as one uninterrupted JavaScript program. A user action can cause an event; the browser dispatches it; your listeners run; then the browser can proceed with other work, such as updating the display. A long-running listener delays work that needs the main thread. The exact scheduling details depend on the kind of work, so use a performance trace rather than assuming every callback has the same path.

For events, ask three questions: where did the event originate, which listeners are on its path, and what phase is currently running? For memory, ask which reachable reference still points to the object. For debugging, gather evidence before changing code.

```mermaid
flowchart TD
    W["Window"] -->|capture| D["Document"]
    D -->|capture| R["Ancestor element"]
    R -->|capture| T["Event target"]
    T -->|target listeners| T
    T -->|bubble, if enabled| R
    R -->|bubble| D
    D -->|bubble| W
```

Not every event bubbles, and an event can be stopped before it reaches later listeners. This picture is a useful default path, not a promise that every event follows every arrow.

## The DOM and event propagation

When an event is dispatched, the browser determines a path through the relevant DOM tree. During **capture**, listeners registered with `capture: true` can run as the event travels toward its target. At the target, target listeners run. During **bubbling**, if the event bubbles, listeners can run as it travels back through ancestors.

`event.target` identifies the event’s target as exposed at the current point in dispatch. `event.currentTarget` identifies the object whose listener is running. These are not interchangeable: a listener on a container can receive an event whose target is a nested button, while its current target is the container.

This difference makes **event delegation** useful. A component can listen on a stable ancestor and decide which descendant action was activated. Delegation can reduce per-item listener setup, but the listener must check that the target corresponds to an action inside the component. It also depends on event behaviour: for example, `focus` and `blur` do not bubble, while `focusin` and `focusout` do.

`stopPropagation()` prevents an event from continuing along its path; it does not prevent other listeners on the same object from running. `stopImmediatePropagation()` also prevents later listeners on that object. `preventDefault()` is different: it requests that the browser skip a cancelable default action. It does not stop propagation, and it has no effect on a non-cancelable event.

Shadow DOM adds an important edge case. Event retargeting can make `event.target` appear to be a shadow host rather than an internal node. When appropriate, `event.composedPath()` can help inspect the path visible to the listener. Do not assume that every internal detail is exposed across a component boundary.

## Modules and the JavaScript runtime

An ES module defines a file-level unit of code with explicit imports and exports. Its top-level declarations belong to the module, not to the global scope. Modules use strict mode, and imports are static declarations: the runtime resolves the module graph before evaluating the dependent code. Imported bindings are live bindings, so an export can reflect later changes made by its exporting module.

The browser and Node.js can both run ES modules, but their hosts differ. A browser provides `document` and other web APIs; Node.js provides its own APIs. A value available in one host is not automatically available in the other. Node.js also supports CommonJS, which uses a different module system. Be clear about which system a project uses.

For a small Node.js demonstration, save these files in the same directory:

```js
// greeting.mjs
export const greeting = "Hello from a module";
```

```js
// main.mjs
import { greeting } from "./greeting.mjs";
console.log(greeting);
```

Run `node main.mjs`. Expected output:

```text
Hello from a module
```

In a browser, module scripts use `type="module"` on a script element. Module loading involves fetching a dependency graph, so development should use a local server rather than assuming that opening a file directly will behave like a deployed site. Check the browser console and network tools if a module fails to load; a path or loading-policy problem is different from an exception during evaluation.

```mermaid
flowchart LR
    F["Module entry point"] --> G["Import dependency graph"]
    G --> E["JavaScript engine evaluates modules"]
    H["Browser host APIs: DOM, events, network"] --> E
    E --> C["Callbacks registered with the host"]
    C -->|later browser work| E
```

The engine evaluates JavaScript; the host supplies APIs and coordinates many external events. That distinction helps explain why browser APIs cannot be used unchanged in a server runtime, and why a callback registered now may run later.

## Memory, garbage collection and leaks

JavaScript engines reclaim memory when objects are no longer reachable from roots such as active execution, global state, or other retained objects. The exact collection strategy and timing are implementation details. A cycle of objects can still be collected if nothing reachable points to it; a single path from a long-lived root can keep a much larger structure alive.

A leak, in practical terms, is memory that remains reachable longer than the application needs it. Common sources include a global array that grows without bound, a timer that keeps a callback alive, a subscription that is never removed, or a long-lived closure that retains a detached DOM subtree. Removing a node from the document does not by itself prove that the node can be collected.

Be precise about event listeners: a listener on a detached element is not automatically a leak if neither the element nor its listener is reachable from elsewhere. The risk arises when a long-lived object, such as a global manager, retains the element or callback. When a component is disposed, cancel timers, unsubscribe from external sources, and remove listeners where needed. `AbortController` can group listeners that were registered with its signal so they can be removed together.

`WeakMap` can be appropriate for metadata whose lifetime should follow an object key, but it is not a general leak cure. It does not make other strong references disappear, and it is not designed for enumeration. Do not depend on a garbage collector running at a particular time or on a finalizer running promptly.

```json
{
  "type": "stackshade.animation",
  "name": "Event propagation",
  "frames": [
    { "label": "Capture", "focus": ["ancestor"], "caption": "Capture listeners run on the way toward the target." },
    { "label": "Target", "focus": ["target"], "caption": "Listeners on the target handle the event." },
    { "label": "Bubble", "focus": ["ancestor"], "caption": "If the event bubbles, ancestor listeners can run." }
  ]
}
```

## Debugging and performance patterns

Start with a reproducible action: for example, open the panel, click Save once, and observe whether one request or two occurs. Then inspect the relevant evidence. The Elements panel helps identify the actual DOM structure; the Console shows exceptions and logs; the Network panel helps distinguish a failed module request from a JavaScript error. Use breakpoints or event-listener inspection to find which callbacks run and in what order.

For performance, record an interaction with the browser’s Performance tools. Look for where time is spent: JavaScript, rendering work, or other activity. A recording can reveal an expensive listener or repeated work, but it does not automatically explain the product-level cause. Reproduce the same action and compare traces after a focused change. Avoid optimizing from a single impression or from a measurement made under different conditions.

A pattern to investigate is alternating DOM writes and layout-dependent reads. A write can invalidate layout information; a later read that requires current layout may cause the browser to do extra work. Where appropriate, group reads and writes rather than repeatedly interleaving them. Do not blindly move all work into `requestAnimationFrame`: it is useful for coordinating visual updates, but it is not a universal solution for expensive computation or network work.

Heap snapshots and allocation tools can help compare what remains after repeated actions. Take comparable snapshots, repeat the same scenario, and inspect retained objects and their retaining paths. A console log, debugger, or inspected object can itself keep a value available during investigation, so verify suspicious retention without leaving inspection references in place.

```mermaid
flowchart TD
    A["Reproduce one interaction"] --> B["Record or inspect runtime"]
    B --> C{"What evidence appears?"}
    C -->|Repeated listener| D["Trace registration and cleanup"]
    C -->|Retained objects| E["Inspect heap retaining paths"]
    C -->|Slow rendering or script| F["Locate the costly work"]
    D --> G["Make one focused change"]
    E --> G
    F --> G
    G --> H["Repeat the same scenario and compare"]
```

## Worked example

The following browser-console example creates a small component, attaches listeners at different points, and dispatches a bubbling click from a nested label. It demonstrates the difference between `target` and `currentTarget`, then cleans up the listeners and DOM node.

```js
const root = document.createElement("div");
const button = document.createElement("button");
const label = document.createElement("span");

label.textContent = "Save";
button.append(label);
root.append(button);
document.body.append(root);

const controller = new AbortController();

root.addEventListener("click", event => {
  console.log("root capture:", event.target.tagName, event.currentTarget.tagName);
}, { capture: true, signal: controller.signal });

button.addEventListener("click", event => {
  console.log("button:", event.target.tagName, event.currentTarget.tagName);
}, { signal: controller.signal });

root.addEventListener("click", event => {
  console.log("root bubble:", event.target.tagName, event.currentTarget.tagName);
}, { signal: controller.signal });

root.addEventListener("click", event => {
  const matched = event.target.closest("button");
  if (matched && root.contains(matched)) {
    console.log("delegated:", matched.textContent);
  }
}, { signal: controller.signal });

label.dispatchEvent(new MouseEvent("click", { bubbles: true }));

controller.abort();
root.remove();
```

Expected output:

```text
root capture: SPAN DIV
button: SPAN BUTTON
root bubble: SPAN DIV
delegated: Save
```

Read the result in order:

1. The event starts at `label`, so its target is the `SPAN`.
2. The root capture listener runs on the way toward the target. Its current target is the root `DIV`.
3. The event reaches the button. Its listener sees the same target but has the `BUTTON` as its current target.
4. The event bubbles to the root. The root listener runs, then the delegated listener finds the enclosing button and handles the action.
5. The controller aborts the registered listeners, and the root is removed.

The example assumes the target is an `Element`, which is true for this dispatched event. Production code that accepts events from varied sources should validate the target before calling element methods such as `closest`. Also, `dispatchEvent()` creates a programmatic event; it is useful for testing listener logic, but it does not reproduce every effect of a real user action or browser default behaviour.

## Trade-offs and failure modes

Delegation is most useful when many similar descendants share a stable ancestor. It avoids attaching a listener to every item, but it adds target matching and can make handlers harder to follow if unrelated actions share the same container. Direct listeners can be clearer for a small, fixed set of controls. Choose based on the component’s structure, not on a rule that one approach is always faster.

Propagation control can prevent a parent component from seeing an event, but using it to patch unclear ownership can create fragile interactions. Prefer explicit event boundaries and targeted handlers. Similarly, cleanup code is part of component design: a component that subscribes to outside services should define how it unsubscribes.

Performance trade-offs need measurements. Batching DOM work can help avoid repeated rendering costs, but complicated batching can make code less clear or display stale state. A heap snapshot can reveal retention, but it is a point-in-time debugging tool, not a guarantee about when collection will occur. Test the actual user flow and keep the fix proportional to the evidence.

## Common mistakes

- Treating `target` and `currentTarget` as synonyms. The first describes the event target; the second identifies the current listener’s object.
- Assuming every event bubbles. Check the event’s behaviour and select an appropriate listener strategy.
- Assuming `preventDefault()` stops other listeners. It concerns a cancelable default action, not propagation.
- Removing a DOM node and assuming all references to it are gone. Search for retaining paths and long-lived callbacks.
- Using `WeakMap` as a universal cleanup mechanism. It cannot remove unrelated strong references.
- Blaming a module evaluation error when the request itself failed. Inspect loading and runtime evidence separately.
- Optimizing without a repeatable baseline. Record the same interaction before and after a change.

## In an interview

**How would you explain event delegation?** A listener on an ancestor handles events from matching descendants. The handler checks the event target, identifies the relevant control, and confirms it belongs to the component. It relies on an event that reaches that ancestor.

**What is the difference between `stopPropagation()` and `preventDefault()`?** The first affects travel along the event path; the second requests cancellation of a cancelable default action. Neither is a substitute for the other.

**How would you investigate a suspected memory leak?** Reproduce the same lifecycle repeatedly, compare heap snapshots, inspect retaining paths, and check timers, subscriptions, listeners, globals, and closures. Then verify that a focused cleanup change removes the unwanted retention.

A strong answer states assumptions, describes how to test them, and avoids claiming that garbage collection happens immediately.

## Practice

1. Modify the worked example to add a second button. Make the delegated listener distinguish the two actions without relying on their position in the DOM.
2. Add a listener with `{ capture: true }` on the button. Predict its position in the output, then run the code and check.
3. Create a component that subscribes to an external event source. Write a disposal function that removes the subscription, and explain what reference would otherwise keep its callback alive.
4. Record a repeatable interaction in DevTools. Note whether the time is spent in JavaScript or rendering work, make one change, and compare a second recording.

For each exercise, note any assumptions about bubbling, target type, or which objects remain reachable.

## Recap

The browser host dispatches events and provides APIs; the JavaScript engine evaluates your code. Event phases explain why a listener runs and why `target` can differ from `currentTarget`. Modules define explicit code boundaries, while browser and server hosts provide different APIs. Garbage collection follows reachability, not whether a node looks visible or whether a timer has elapsed. Finally, browser tools turn questions about behaviour, memory, and performance into evidence you can test.

## Further reading

- [DOM Standard: Events](https://dom.spec.whatwg.org/#events) describes event dispatch and propagation.
- [MDN: JavaScript modules](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules) explains module syntax and loading.
- [MDN: Memory management](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Memory_management) introduces reachability and garbage collection.
- [Chrome DevTools: Fix memory problems](https://developer.chrome.com/docs/devtools/memory-problems/) covers heap investigation.
- [Chrome DevTools: Performance](https://developer.chrome.com/docs/devtools/performance/) explains recording and inspecting runtime performance.
