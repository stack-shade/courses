<!-- layout: title -->
# Inspect and Debug with Chrome DevTools
## A repeatable workflow for layout, JavaScript, network, and storage issues

**Beginner · Frontend Engineering**

???
Start with what the browser actually rendered or requested, not what we expect the code to do. We’ll investigate one symptom at a time and verify each fix by repeating the original action.

---

<!-- layout: statement -->
# Debugging is a loop

```mermaid
flowchart LR
  A[Observe a symptom] --> B[Locate browser evidence]
  B --> C[Form a hypothesis]
  C --> D[Test one change]
  D --> E[Retest the original symptom]
  E -->|Still present| B
  E -->|Resolved| F[Record cause and fix]


**Keep observation separate from explanation.** “The card is 32 pixels wider than its container” is evidence; “padding caused it” is a hypothesis to test.

???
DevTools exposes different parts of the same investigation: rendered DOM and styles, JavaScript execution, network communication, and browser storage. Use the symptom to choose where to start. Retesting the original symptom is what tells you whether the fix worked.
```

---

<!-- layout: statement -->
# Elements: find the winning styles

- Select the actual element with the picker or Elements tree; compare its box with its parent.
- **Styles** shows matched declarations and overrides. **Computed** shows the resolved value that won.
- Check the box model: content, padding, border, and margin. With `content-box`, padding and border add to declared width; with `border-box`, they are included.
- Example: a 320px parent, `width: 100%`, 16px padding on each side, and `content-box` gives an outside width of **352px**.
- Try one temporary style change, then persist the confirmed fix in the project and reload.

???
Use the Computed pane to confirm the actual value, then use Styles to find which declaration produced it. Check the parent’s dimensions and layout too, since Flexbox, Grid, or overflow can affect the result. A live DevTools edit is an experiment, not a persistent project fix.

---

<!-- layout: statement -->
# Console and Sources: inspect runtime behavior

- In Console, inspect values or run a focused expression in the page context; `$0` refers to the selected element.
- In Sources, set a breakpoint beside a relevant line and repeat the action that triggers it.
- While paused, inspect the call stack and local values; step to find where a value first becomes wrong.
- Use a conditional breakpoint when code runs repeatedly; choose a safe condition that does not change program state.
- If authored files are unavailable, check for source maps; be prepared to inspect generated code.

???
A useful question is, “What value did this function receive when it produced the wrong result?” Pause where that value is available and inspect it before reading unrelated code. Source maps can connect generated code to authored files, but they may be missing or unavailable.

---

<!-- layout: statement -->
# Network and Application: follow data and state

- Reproduce the issue with Network open; inspect the request URL, method, status, headers, payload, response, and initiator.
- A **200** status does not guarantee useful data. Read the response and compare it with what the application expects.
- Use timing as evidence, not as a broad performance conclusion; note relevant cache and network conditions.
- In Application, inspect the relevant origin and storage type: local storage, session storage, cookies, or IndexedDB.
- Record useful state before editing or clearing it; these stores are not interchangeable.

???
Network helps connect a page action to the request and response, while the initiator can point toward the code that started it. If data is missing, inspect both the response and the client code that consumes it. Application storage can explain missing settings or session state, but changing it changes the page’s state.

---

<!-- layout: statement -->
# Worked example: clipped card, empty list

**Card clipped in a 320px content area**
1. Select `.product-card`; check computed width, padding, `box-sizing`, and parent dimensions.
2. With `width: 100%`, 16px side padding, and `content-box`, the outside width is 352px.
3. Test `box-sizing: border-box`; also check parent layout and overflow before choosing a project fix.

**Products do not render**
1. Find `/api/products` in Network and inspect its status and response body.
2. A 404 suggests a missing route or wrong path; a 200 with an empty array points to a different issue.
3. If the response is correct, trace how the application handles it.

???
These are two symptoms, so investigate them separately and use evidence from the relevant panel. The width calculation only applies if the observed computed values match the example. A request status alone cannot tell you whether the response contains the data the page needs.

---

<!-- layout: statement -->
# Runnable request example

Save as `server.cjs`, then run `node server.cjs` with Node.js and port 3000 available:

```javascript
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


In the Console at `http://localhost:3000`, run `fetch("/api/products").then(async r => ({ status: r.status, body: await r.json() })).then(console.log)`. Expect status **404** and `{ error: "route not found" }` in the response.

???
This server intentionally returns a 404 for the products route so you can compare Console output with Network evidence. The example assumes Node.js is installed and port 3000 is free. If the server does not start, resolve that local issue before interpreting the browser result.
```

---

<!-- layout: statement -->
# Trace the failure, then verify the fix

1. **Reproduce:** open the relevant panel and repeat the action that fails.
2. **Inspect:** if the request is sent, check its response; if it is not, use a breakpoint to check whether the triggering event or condition ran.
3. **Pause:** inspect values near response handling and follow the data into rendering code.
4. **Fix and repeat:** update the project, reload, and repeat the same action.

**Confirm the original symptoms:** the card fits, the request returns the expected data, and the page renders it.

???
A breakpoint near response handling can reveal whether the response is wrong or whether the client fails to use it. If the request never appears, move earlier in the execution path and check the trigger. Confirm the result without relying only on a temporary style edit or a successful Console request.

---

<!-- layout: statement -->
# Trade-offs, mistakes, and practice

- Change **one thing at a time**; changing several styles at once makes cause and effect unclear.
- Don’t stop at a visible CSS rule or a 200 response: check the winning computed value and response body.
- Don’t clear all storage before inspecting it; capture relevant state and conditions first.
- Breakpoints can affect timing; after inspecting, confirm the behavior without a pause.
- Practise on an overflow, a missing request, a breakpoint in your own code, and a stored setting.
- Keep a note of **symptom → evidence → hypothesis → test → result**.

???
DevTools shows live browser state, which can differ across attempts because of cache, server conditions, or temporary edits. Start with a narrow question to avoid collecting unrelated evidence. Use the practice note format so another person can follow your reasoning.

---

<!-- layout: recap -->
# A repeatable DevTools workflow

- **Elements:** connect the rendered result to the DOM, computed values, and winning CSS rules.
- **Console and Sources:** inspect runtime values, call stacks, breakpoints, and source maps.
- **Network and Application:** inspect requests and responses, then check relevant browser storage.
- Make a focused change, persist the confirmed fix, and **repeat the original steps**.

**Observe → inspect → hypothesize → test → retest.**

???
Choose the panel that matches the symptom, then follow evidence across panels only when needed. Keep assumptions visible and change one thing at a time. A fix is verified when the original action no longer produces the original problem.
