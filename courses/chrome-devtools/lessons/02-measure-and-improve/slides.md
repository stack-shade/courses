<!-- layout: title -->
# Measure and improve
## Performance traces and memory leaks

Investigate slow interactions and growing memory with evidence—not guesses.

???
This lesson is about connecting browser measurements to a user-visible symptom. You will practise recording a focused trace, comparing heap snapshots, and checking whether a change actually helped.

---

<!-- layout: statement -->
# A repeatable debugging loop

```mermaid
flowchart LR
    A[Reproduce the issue] --> B[Choose a measurement]
    B --> C[Inspect evidence]
    C --> D[Form a cause]
    D --> E[Make one change]
    E --> F[Repeat the same check]
    F -->|Still a problem| C
    F -->|Improved| G[Document the result]


Keep the page state, action, viewport, and test data consistent when comparing runs.

???
A trace or snapshot is evidence from one particular run, not a verdict. Reproduce the same action, inspect what the browser recorded, and form a cause that fits the evidence. Change one thing at a time and repeat the check under comparable conditions.
```

---

<!-- layout: statement -->
# Record a focused performance trace

1. Open **Performance** and start recording just before the slow action.
2. Perform the action once, then stop the recording.
3. Select the delay and inspect the relevant tracks and events.
4. Use **Call Tree** or **Bottom-up** to investigate work in the selected range.

A short recording is usually easier to interpret than a long session.

???
Start close to the interaction so unrelated activity does not obscure the evidence. The Main track can show JavaScript, style calculation, layout, and painting work; network activity can help reveal waiting. Track names and available details can vary by Chrome version and recording options.

---

<!-- layout: statement -->
# Connect trace evidence to a cause

| Evidence | Investigate next |
| --- | --- |
| Long JavaScript block on Main | Inspect the function, callers, and repeated work. |
| Gap while a request is pending | Inspect the request, response size, and when the response is needed. |
| Repeated style or layout activity | Check for alternating DOM reads and writes or too many updates. |
| Work continues after the interaction | Check timers, rendering, and tasks that could be deferred or removed. |

Long tasks exceed 50 ms, but shorter work can still contribute to a poor experience.

???
A task on the Main thread can delay input handling and rendering, but a long task is not automatically the cause of a particular symptom. Match its timing and call stack to the action you are investigating. Also consider sequences of smaller tasks, layout work, or waiting on a resource.

---

<!-- layout: statement -->
# Snapshots show retained objects

- A heap snapshot captures objects that are reachable at that moment.
- Compare snapshots before and after a known number of repeatable actions.
- Inspect suspicious objects and follow their **retaining path**.
- A large snapshot alone does not prove a leak; growth may be temporary or useful.

A global array can keep detached DOM nodes reachable after they leave the document.

???
A snapshot helps answer which objects remain reachable and what references keep them alive. It is not a live history of every allocation, and the snapshot alone cannot tell you whether an object is unwanted. Check the retaining path in application code before calling something a leak.

---

<!-- layout: statement -->
# Worked example: find blocking work

Record in **Performance**, then run this in the Console:

```javascript
window.runSlowTask = () => {
  const start = performance.now();
  while (performance.now() - start < 120) {
    // Deliberately occupy the main thread for this demonstration.
  }
  console.log("slow-work complete");
};

window.runSlowTask();


Find the run in the trace and inspect the JavaScript work on **Main**.

???
This deliberately blocking loop is a diagnostic demonstration for a test page, not a pattern for application code. The recorded duration can vary by machine and browser. The useful finding is that synchronous work occupies the Main thread and prevents it from handling other tasks while it runs.
```

---

<!-- layout: statement -->
# Worked example: find retained nodes

Take a baseline heap snapshot, then run:

```javascript
window.leakedNodes = [];
for (let i = 0; i < 1000; i += 1) {
  const node = document.createElement("div");
  node.textContent = `item ${i}`;
  window.leakedNodes.push(node);
}
console.log(window.leakedNodes.length); // 1000


Compare snapshots and inspect the retaining path. Then clear the reference:

js
window.leakedNodes.length = 0;


???
These nodes are detached from the document but remain reachable through the global array. Compare the baseline and follow the references that retain the nodes. Clearing the array removes this reference, but collection may not happen immediately and other references could still keep objects alive.
```

---

<!-- layout: statement -->
# Debug a slow or broken page

- Describe one observable symptom and the exact action that reproduces it.
- Choose a measurement that tests a plausible cause:
  - **Performance** for delayed interactions, loading, or visible stalls.
  - **Memory** for suspected retention or growth across repeated actions.
  - **Network** when the page appears to wait on a request.
- Check Console errors and failed requests when the page is broken.
- Repeat the same steps after a change and compare the symptom and evidence.

???
“The page is slow” is too broad; “results appear only after the browser responds again when I select a filter” gives you a testable action. If a trace is noisy, reload to a known state and record one interaction. A shorter function or smaller snapshot is not enough if the original user-visible problem remains.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

**Measurements have limits**
- Recording and snapshot tools add overhead and can affect timing or memory.
- Background tabs, extensions, device load, cache, and network conditions affect results.
- Caches may use memory intentionally; reducing memory can make repeated work slower.

**Avoid these conclusions**
- “Every long task caused the delay.” Match timing and call stack to the interaction.
- “A large heap is a leak.” Look for unintended retention and repeatable growth.
- “One run proves the fix.” Repeat the test and record its conditions.

???
Treat a recording as a diagnostic tool, not a universal benchmark. If a result is inconsistent or close, repeat it and state the conditions rather than claiming a precise improvement. Consider whether a memory or responsiveness change affects functionality or another user outcome.

---

<!-- layout: statement -->
# Practise: one interaction, one check

1. Choose a page you can safely reload and identify one slow interaction.
2. Write down the starting state and exact action; record and inspect the relevant interval.
3. Make one change if you control the code, then repeat the same interaction.
4. For memory, open and close a dialog several times; compare snapshots and inspect retaining paths.

Do not remove references blindly: the application may still need them.

???
Keep the test small enough to repeat and note one plausible cause supported by the evidence. For memory practice, ask whether retained references are intentional and check the lifecycle after closing the dialog. The goal is to connect a measurement to the original symptom and verify the result.

---

<!-- layout: recap -->
# Measure, explain, verify

- **Performance traces** show what work happened over time.
- **Heap snapshots** show reachable objects and their retaining references.
- Reproduce a specific symptom, inspect evidence in context, and change one cause at a time.
- Repeat the same check under stated, comparable conditions.

???
Choose the tool that fits the question: Performance for work and delays over time, Memory for retained objects, and Network for request waiting. Neither a trace nor a snapshot proves the complete user impact by itself. Connect the evidence to the symptom and verify the change with a repeatable check.
