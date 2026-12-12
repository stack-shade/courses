---
title: "Inspect and Debug with Chrome DevTools"
slug: "01-inspect-and-debug"
number: 1
module: "inspect-and-debug"
summary: "Build a repeatable workflow for investigating layout, JavaScript, network, and storage problems with Chrome DevTools."
objectives:
  - "Inspect DOM elements and trace the CSS rules that determine their layout."
  - "Use the Console, breakpoints, and source maps to investigate JavaScript behavior."
  - "Trace requests and inspect browser storage when data or configuration is missing."
  - "Verify a fix by retesting the original symptom."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "Chrome DevTools Documentation"
    url: "https://developer.chrome.com/docs/devtools/"
  - title: "Chrome DevTools Performance"
    url: "https://developer.chrome.com/docs/devtools/performance/"
  - title: "Chrome DevTools Network"
    url: "https://developer.chrome.com/docs/devtools/network/"
---


## Why this matters

A product card is cut off on a small screen. The page looks wrong, but the cause is not obvious: the card might be wider than its container, a parent might be clipping overflow, or a script might have added a class that changes the layout. At the same time, the card list is empty. Is the API unavailable, is the request sent to the wrong address, or is the response being ignored?

DevTools helps turn these guesses into questions you can test. You can inspect the actual element and its applied styles, pause JavaScript while it runs, and examine the request and response the browser received. The key is to investigate one symptom at a time and use evidence from the page rather than relying on what you expect the code to do.

This lesson introduces a practical workflow across the Elements, Console, Sources, Network, and Application panels. Panel names and exact controls can change between Chrome versions, but the underlying questions stay useful:

- Which element is wrong, and which styles apply to it?
- What code ran, and what values did it use?
- What request did the browser send, and what came back?
- Is relevant state stored in the browser?

The goal is not to memorize every DevTools feature. It is to make each investigation smaller, observable, and repeatable.

## Mental model

Think of debugging as a loop: observe a symptom, locate the relevant browser evidence, form a testable hypothesis, change one thing, then check whether the symptom changes. DevTools exposes different parts of this loop. Elements shows the rendered document and styles; Sources helps investigate execution; Network records communication; Application shows browser-managed storage.

```mermaid
flowchart LR
  A[Observe a symptom] --> B[Locate browser evidence]
  B --> C[Form a hypothesis]
  C --> D[Test one change]
  D --> E[Retest the original symptom]
  E -->|Still present| B
  E -->|Resolved| F[Record the cause and fix]
```

Treat the browser as the authority on what it rendered and requested. Source code is essential context, but it does not always tell you what reached the browser: styles can be overridden, scripts can run conditionally, and network responses can fail. Also separate observation from explanation. “The card is 32 pixels wider than the container” is an observation; “a padding rule caused it” is a hypothesis to test.

## Elements: inspect styles and layout

Open DevTools and select an element using the element picker, or locate it in the Elements tree. Selecting an element lets you compare its place in the document with its appearance on the page. Hovering an element in the tree highlights its rendered region, which helps distinguish the element’s box from a nearby parent or child.

The Styles pane shows matched CSS declarations and indicates when a declaration is overridden. The Computed pane shows the resolved values for CSS properties. Use Styles to investigate where a value came from; use Computed to check the value that won. If a rule is crossed out, do not assume it is irrelevant everywhere: inspect the winning declaration and the selector context. A more specific selector, a later rule, or an important declaration may explain the result.

For layout, start with the box model: content, padding, border, and margin. With the default `content-box` sizing model, a declared width describes the content box; padding and border add to the outside size. With `border-box`, the declared width includes padding and border. Check the actual `box-sizing`, width, and parent dimensions before calculating. Flexbox and Grid introduce additional rules for sizing and alignment, so use the layout controls and overlays when the element participates in one of those layouts.

A quick way to understand an unfamiliar page is to make a temporary edit in Styles. If changing a value fixes the symptom, you have a useful lead—not yet a verified source-code fix. DevTools edits are generally a live experiment; persist the confirmed change in the project, then reload and test again.

| Symptom | First evidence to inspect | Useful next question |
|---|---|---|
| Element is too wide | Computed width and box model | Is padding included in the declared width? |
| Element is in the wrong place | Parent layout and alignment properties | Is the parent using Grid, Flexbox, or positioning? |
| A CSS edit seems ignored | Matched and overridden rules | Which declaration currently wins? |
| Element appears only sometimes | DOM state and class changes | Does JavaScript add or remove a class? |

## Console, breakpoints, and source maps

The Console is both an output area and a place to run JavaScript in the context of the inspected page. Use it to inspect a value, call a function, or try a small change. The selected element is available as `$0` in the Console, which can make a quick DOM check easier. Console experiments are useful for diagnosis, but they are not a replacement for a test or a code change committed to your project.

A breakpoint pauses execution at a chosen point so you can inspect the current call stack, local variables, and surrounding code. In Sources, open the relevant file and click beside a line number to set a line breakpoint. Reload or repeat the action that triggers the code. When execution pauses, step through the nearby statements and inspect the values that determine the branch or output. If the code runs many times, a conditional breakpoint can pause only when a condition is true. Choose a condition that is safe to evaluate and avoid changing program state while testing it.

A useful debugging question is: “What value did this function receive when it produced the wrong result?” Set the breakpoint where that value is available, then inspect it at runtime. This is often faster than reading a long function from top to bottom.

Production code may be bundled or minified. A source map can connect generated code to authored source files when the build provides a usable map and the browser can access it. If DevTools shows authored files, set breakpoints there when possible. If it does not, inspect the generated file and check whether source maps are available and correctly referenced. Do not assume every deployment includes source maps, or that the displayed authored source exactly matches your current local files.

```mermaid
flowchart TD
  A[Trigger the behavior] --> B[Pause at a relevant breakpoint]
  B --> C[Inspect call stack and values]
  C --> D{Is the value already wrong?}
  D -->|Yes| E[Move upstream to its source]
  D -->|No| F[Step forward to the first wrong result]
  E --> B
  F --> G[Change code and repeat the trigger]
```

## Network requests and storage

The Network panel records browser requests. Reproduce the problem with the panel open, then select the relevant request. Check its URL, method, status, request headers, payload, response, and initiator. The initiator can help connect a request to the code or page action that caused it. A request with a successful HTTP status can still contain unexpected data; a failed request may point to a wrong route, unavailable server, or rejected request. Read the response and compare it with what the application expects instead of relying on the status alone.

The timing view can help show which parts of a request took time, but avoid jumping from one recording to a broad performance conclusion. Network conditions, cache state, server load, and whether the request was reproduced can all affect what you observe. Record the conditions that matter to your investigation. If you change cache-related settings in DevTools, remember to restore them when you finish.

The Application panel helps inspect browser-managed data such as local storage, session storage, cookies, and IndexedDB. These stores have different lifetimes and uses. For example, a missing value in local storage may explain why a setting is absent, while a cookie may be relevant to a request’s session. Inspect the relevant origin and storage type; do not treat all browser storage as interchangeable. Deleting or editing stored data changes the state of the page, so capture what you need before clearing it.

```mermaid
sequenceDiagram
  participant U as User action
  participant P as Page JavaScript
  participant N as Network panel
  participant S as Server
  U->>P: Trigger data loading
  P->>N: Send request
  N->>S: Request URL and method
  S-->>N: Status and response
  N-->>P: Response available to page
  P-->>U: Render result or error state
```

## Worked example

Assume a product page has two symptoms: the card is clipped in a 320-pixel-wide content area, and the product list is empty. The application already contains a `.product-card` element. Its computed CSS reports `width: 100%`, `padding: 16px`, and `box-sizing: content-box`; there is no border. The page requests `/api/products`.

**1. Confirm the layout evidence.** Select the card in Elements. Check the computed width, padding, box-sizing, and the parent’s width. Under the stated assumptions, the card’s outside width is 320 + 16 + 16 = 352 pixels. That explains why it can exceed a 320-pixel parent. If the actual computed values differ, recalculate from those values rather than assuming this explanation applies.

In the Styles pane, try `box-sizing: border-box` on the card. If its outside width now fits, the experiment supports the hypothesis. In the project, decide whether to apply that rule to this component or use a project-wide box-sizing convention. Check other components before making a broad change. Also inspect the parent’s overflow and layout: clipping could have a second cause even after the width is corrected.

**2. Inspect the request, not just the empty list.** With Network open, reload or repeat the action that loads products. Filter to Fetch/XHR if that makes the request easier to find. Select `/api/products`, then check the request URL, status, and response body. If the status is 404, a likely issue is that the route is absent or the request path is wrong. If it returns 200 with an empty array, the route may be working while its data is empty. If the response is an error object, compare it with the shape the rendering code expects.

For a repeatable local example, run this Node.js server in a terminal:

```js
const http = require("node:http");

http.createServer((req, res) => {
  if (req.url === "/api/products") {
    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: "route not found" }));
    return;
  }

  res.writeHead(200, { "Content-Type": "text/plain" });
  res.end("DevTools practice server");
}).listen(3000, () => {
  console.log("Listening at http://localhost:3000");
});
```

Save it as `server.cjs` and run `node server.cjs`. Open `http://localhost:3000` in Chrome. In the Console, run:

```js
fetch("/api/products")
  .then(async response => ({
    status: response.status,
    body: await response.json()
  }))
  .then(console.log);
```

Expected Console output is an object with `status: 404` and `body: { error: "route not found" }`. Network should show the request and its 404 response. This example assumes Node.js is installed and port 3000 is available; if the server cannot start, resolve that local issue before interpreting the browser result. The 404 is intentional, not a browser failure.

**3. Trace the application’s handling.** In your real page, find the code that starts the request. Set a breakpoint near the response handling or error branch, then trigger the load again. When paused, inspect the response status and the values passed to the rendering code. If the response is correct but the page remains empty, follow the data into the code that updates the DOM. If the request is never sent, move the breakpoint earlier and check whether the triggering event or condition ran.

**4. Verify the fix from the original symptoms.** Correct the route or response handling in the project, and apply the confirmed layout fix. Reload the page and repeat the same action. Check that the card fits, that the request now has the expected response, and that the page renders the returned data. A temporary DevTools edit or a successful Console request alone does not prove the application is fixed.

## Trade-offs and failure modes

DevTools is powerful because it shows live browser state, but that state can be temporary or different from the state of another user. A local stylesheet edit may disappear on reload. A request may succeed on a later attempt because the server recovered, or appear different because cached data was used. Capture the steps, relevant values, and conditions before changing state.

Start with a narrow question. Inspecting every panel at once creates noise; selecting the wrong element or request can lead to a confident but unrelated explanation. Use the symptom to choose a starting point, then follow evidence across panels only when needed. Layout and JavaScript can interact, so an element’s unexpected class or inline style may be the bridge between those investigations.

Breakpoints pause the page and can change timing. That may affect code that depends on timers, animations, or rapid user actions. Use them to inspect state, then confirm the behavior without a pause. Similarly, a response shown in Network may not explain how the application handles it; inspect both the response and the code that consumes it.

```mermaid
flowchart LR
  A[Choose one symptom] --> B{Where is the evidence?}
  B -->|Rendered position or style| C[Elements]
  B -->|Unexpected value or branch| D[Console or Sources]
  B -->|Missing or wrong data| E[Network]
  B -->|Missing setting or session| F[Application]
  C --> G[Write down evidence]
  D --> G
  E --> G
  F --> G
  G --> H[Test a focused change]
  H --> I[Repeat original steps]
```

## Common mistakes

- **Changing several styles at once.** You lose track of which change affected the result. Test one focused change, then keep or discard it.
- **Reading only the Styles pane.** A visible rule may be overridden. Check the computed value and identify the declaration that wins.
- **Assuming a 200 response means the data is right.** Inspect the response body and compare it with the application’s expected shape.
- **Clearing all storage immediately.** This can remove evidence or useful state. Inspect the relevant store first and clear only when the test calls for it.
- **Debugging minified code without checking source maps.** Look for authored sources when available, but be ready to inspect generated code if maps are missing.
- **Treating a breakpoint as a complete fix.** A pause explains execution at one moment. Retest the flow after making a persistent code change.

## In an interview

A clear debugging answer describes a method, not a guess. For example: “I would reproduce the clipping, select the card in Elements, compare its computed width and box model with the parent, then test a single CSS change. For the empty list, I would inspect the request URL, status, and response before tracing the response-handling code with a breakpoint.”

Explain what evidence would distinguish your hypotheses. A 404 suggests a route or path problem; a 200 with an empty collection suggests a different issue; a correct response with no rendering shifts attention to the client code. Mention assumptions, such as whether the issue reproduces locally and whether the response is expected to contain data. This shows that you can debug systematically without overstating what one observation proves.

## Practice

1. Choose a page with a misaligned or overflowing element. Select it in Elements and record its computed width, padding, box-sizing, and parent layout. Make one temporary change. What evidence would make you keep or reject that change?
2. Use the local Node server from the worked example. Find the request in Network, then compare its status and response body with the Console output. Change the server route to return a successful JSON response and observe what changes. Restart the server after editing it.
3. In a small JavaScript function in your own project, set a breakpoint where a value is passed into a conditional. Trigger the function and inspect the value. If authored files are not visible, check whether the build provides source maps.
4. Find a setting your page stores in the browser. Identify its storage type and origin in Application. Note the value, then test the UI both with and without it while avoiding changes to unrelated data.

A good practice note includes the observed symptom, the evidence, the hypothesis, the test, and the result. That format makes it easier for someone else to reproduce your reasoning.

## Recap

Use Elements to connect the rendered result to the DOM and winning CSS rules. Use the Console for focused runtime checks, Sources for breakpoints and execution state, Network for request and response evidence, and Application for browser storage. Keep assumptions visible, change one thing at a time, and verify the fix by repeating the action that originally failed.

## Further reading

- [Chrome DevTools: Elements panel](https://developer.chrome.com/docs/devtools/elements/) — inspect DOM nodes, styles, and layout.
- [Chrome DevTools: Console overview](https://developer.chrome.com/docs/devtools/console/) — evaluate expressions and inspect messages.
- [Chrome DevTools: Sources panel](https://developer.chrome.com/docs/devtools/sources/) — debug JavaScript with breakpoints and source maps.
- [Chrome DevTools: Network panel](https://developer.chrome.com/docs/devtools/network/) — inspect requests, responses, and timing.
- [Chrome DevTools: Storage](https://developer.chrome.com/docs/devtools/storage/) — inspect browser storage.

```json
{
  "frames": [
    { "title": "Observe", "durationMs": 700 },
    { "title": "Inspect the selected element", "durationMs": 900 },
    { "title": "Test one style change", "durationMs": 900 }
  ]
}
```

```json
{
  "frames": [
    { "title": "Trigger the request", "durationMs": 700 },
    { "title": "Inspect status and response", "durationMs": 900 },
    { "title": "Trace response handling", "durationMs": 900 },
    { "title": "Repeat after the fix", "durationMs": 900 }
  ]
}
```
