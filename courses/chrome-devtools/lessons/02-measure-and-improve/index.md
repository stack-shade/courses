---
title: "Measure and Improve: Performance Traces and Memory Leaks"
slug: "02-measure-and-improve"
number: 2
module: "measure-and-improve"
summary: "Use Chrome DevTools performance traces and memory snapshots to investigate slow interactions, growing memory use, and broken pages."
objectives:
  - "Record a performance trace and locate work that delays an interaction."
  - "Use heap snapshots to find objects retained longer than intended."
  - "Change one cause at a time and verify the result with a repeatable check."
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

A product list takes several seconds to respond when a developer changes a filter. The page eventually updates, so a quick visual check suggests everything is fine. But customers may click again, see no immediate feedback, or abandon the task. Meanwhile, the page’s memory use rises each time they visit the list. These are two different symptoms, and neither is fixed reliably by guessing.

Chrome DevTools gives you evidence about what the browser was doing: a performance recording shows activity over time, while a heap snapshot shows objects that are still reachable. Those views help you distinguish causes such as expensive JavaScript, repeated rendering, network delay, or retained objects.

The goal is not to make every trace look empty or to chase a single “fast” number. It is to identify a user-visible problem, make the smallest useful change, and check whether that change helped under comparable conditions.

## Mental model

Treat debugging as a loop: reproduce, measure, explain, change, and measure again. A trace or snapshot is evidence, not a verdict. The browser records what happened during a particular run; your job is to connect that evidence to an action the user took.

```mermaid
flowchart LR
    A[Reproduce a user-visible issue] --> B[Choose a measurement]
    B --> C[Inspect evidence]
    C --> D[Form a cause]
    D --> E[Make one change]
    E --> F[Repeat the same check]
    F -->|Still a problem| C
    F -->|Improved| G[Document the result]
```

Performance and memory measurements answer different questions. A performance recording helps explain *when* the browser spent time and what work occupied it. A heap snapshot helps explain *which objects* were present and what references kept them reachable. A large snapshot is not automatically a leak, just as a long trace is not automatically a JavaScript problem.

For a useful comparison, keep the test as consistent as possible: use the same page state, interaction, viewport, and test data. Record what changed between runs. Background tabs, extensions, device load, cache state, and network conditions can all affect measurements, so do not treat one run as a universal benchmark.

## Read a performance trace

Open DevTools, select **Performance**, and record the interaction that feels slow. Start the recording just before the action, perform it once, then stop. A shorter recording is usually easier to interpret than a long session full of unrelated activity. The exact controls and track names can vary across Chrome versions.

The timeline helps you relate activity to the user’s experience. Look for the time range in which the page stopped responding or appeared unfinished. Expand relevant tracks and inspect individual events. The **Main** track can reveal JavaScript, style calculation, layout, and painting work. Network activity can help distinguish waiting for a response from work performed after a response arrives. Track availability and labels depend on the recording and browser version.

```mermaid
sequenceDiagram
    actor User
    participant Page
    participant Main as Main thread
    participant Paint as Rendering
    User->>Page: Changes a filter
    Page->>Main: Runs filter handler
    Note over Main: Long synchronous work blocks other tasks
    Main->>Paint: Update becomes available
    Paint-->>User: New results appear
```

A trace is a timeline, not a simple ranking of “bad” events. Select a useful range, then inspect the events inside it. Call Tree and Bottom-up views can help you find functions associated with time in the selected range. The call tree emphasizes call relationships; a bottom-up view groups time by the functions doing work. Neither view proves that a function is the root cause: confirm what the function does and whether it belongs to the slow interaction.

A task that occupies the main thread for a long time can delay input handling and rendering. The Long Tasks API uses a threshold of more than 50 ms, but that threshold is not a promise that all shorter work feels instant. A sequence of smaller tasks, layout work, or waiting on a resource can also contribute to a poor experience. Inspect the trace in context rather than relying on a single cutoff.

Use this short checklist:

| Evidence in the recording | What to investigate next |
| --- | --- |
| A long block of JavaScript on the Main track | Inspect the function and its callers; check for repeated or unnecessary work. |
| A gap while a request is pending | Inspect the request, response size, and when the page needs the response. |
| Repeated style or layout activity | Check whether code alternates DOM reads and writes or updates too many elements. |
| Work continues after the interaction appears complete | Check timers, rendering, and tasks that could be deferred or removed. |

Chrome can collect screenshots and other diagnostic details depending on recording options. Use those details to connect a timeline event to a visible state, but avoid assuming every option is enabled in every version. Keep the recording focused and repeat the same interaction after a change.

```json
{
  "type": "timeline",
  "frames": [
    {"label": "Start recording before the interaction", "focus": "baseline"},
    {"label": "Perform the slow action once", "focus": "main-thread-work"},
    {"label": "Select the delay and inspect its events", "focus": "evidence"}
  ]
}
```

## Use memory snapshots to find retained objects

A heap snapshot captures objects that are reachable at the time of the snapshot. It can help answer whether an object is retained and which references lead to it. It is not a live history of every allocation, and a snapshot alone cannot tell you whether an object is useful or unintended. Compare snapshots taken at meaningful points in a repeatable workflow.

A common leak pattern is a long-lived reference to data that should have been released. For example, a global array that keeps detached DOM nodes makes those nodes reachable even after they are removed from the document. The document no longer displays them, but JavaScript still holds them.

```mermaid
flowchart LR
    A[window.leakedNodes] --> B[Array]
    B --> C[Detached div]
    B --> D[Detached div]
    B --> E[More retained nodes]
    F[Document tree] -. no longer contains .-> C
    F -. no longer contains .-> D
```

To investigate a suspected leak, take a baseline snapshot, perform a known number of actions, and take another snapshot. Compare the snapshots and inspect objects that grew. When a suspicious object is selected, examine its retaining path: the chain of references explaining why it remains reachable. In the example above, a path through a global variable and array would be a strong lead.

Garbage collection complicates comparisons. Objects that are no longer reachable may not disappear until the browser collects them, and DevTools itself can affect timing and memory. Where the interface offers a way to request collection, use it consistently between comparisons; do not assume collection occurs at a precise time. Compare like with like, and verify the path in application code before calling it a leak.

For allocation patterns over time, Chrome’s Memory tools include recording options that can show when objects are allocated and whether they remain. Choose the tool that fits the question: snapshots are useful for retained objects; allocation recordings can help connect growth to an action. These tools add overhead, so use them to diagnose rather than as a substitute for measuring normal user experience.

```json
{
  "type": "reference-path",
  "frames": [
    {"label": "A global variable owns an array", "focus": "global-reference"},
    {"label": "The array still owns detached nodes", "focus": "retainers"},
    {"label": "Remove the unintended reference and compare", "focus": "verification"}
  ]
}
```

## Debug a slow or broken page

First describe the symptom precisely. “The page is slow” is too broad. “After selecting a filter, the results do not change until the browser responds again” points to a repeatable action and observable delay. “Memory rises after opening and closing the dialog several times” points toward a repeatable lifecycle.

Then choose a measurement that can test a plausible cause. Use the Performance panel for delayed interactions, loading, or visible stalls. Use Memory for suspected retention or growth across repeated actions. Use the Network panel when the page appears to wait on a request. A broken page can have multiple causes, so check console errors and failed requests as well as the timeline.

When the trace is noisy, reduce the test: reload to a known state, use a small data set, and record one interaction. If a local test environment supports it, compare runs under consistent throttling or device settings. Throttling is a simulation, not a guarantee of performance on a particular phone or network. State your conditions when sharing results.

After making a change, repeat the same steps. A fix that shortens a function but leaves the user-visible delay unchanged may not have addressed the limiting work. A lower heap size in one snapshot may reflect collection timing rather than a real fix. Verify both the technical evidence and the original symptom.

## Worked example

This example creates a short, intentional main-thread stall and a set of intentionally retained detached nodes. Use a test page, not a production workflow. The busy loop is only a diagnostic demonstration; real application work should not block the main thread this way.

1. Open a page in Chrome and open DevTools. In **Performance**, begin a recording.
2. In the Console, run:

```js
window.runSlowTask = () => {
  const start = performance.now();
  while (performance.now() - start < 120) {
    // Deliberately occupy the main thread for this demonstration.
  }
  console.log("slow-work complete");
};

window.runSlowTask();
```

Expected Console output:

```text
slow-work complete
```

Stop the recording. In the trace, find the period when you ran the function and inspect the Main track. You should see JavaScript work corresponding to the synchronous loop. Its recorded duration will vary by machine and browser; do not expect an exact value. The important finding is that synchronous work prevents the main thread from handling other tasks while it runs.

3. For a memory comparison, select the Memory panel. Take a baseline heap snapshot. Then run this in the Console:

```js
window.leakedNodes = [];

for (let i = 0; i < 1000; i += 1) {
  const node = document.createElement("div");
  node.textContent = `item ${i}`;
  window.leakedNodes.push(node);
}

console.log("retained nodes:", window.leakedNodes.length);
```

Expected Console output:

```text
retained nodes: 1000
```

The nodes were never added to the document, but the global array retains them. Take a second snapshot and compare it with the baseline. Search for the created nodes or inspect objects that increased, then follow their retaining path. Exact labels and display vary by Chrome version; focus on the reference chain, not a particular row name.

4. Test a cleanup. Run:

```js
window.leakedNodes.length = 0;
console.log("retained nodes:", window.leakedNodes.length);
```

Expected Console output:

```text
retained nodes: 0
```

Take another snapshot after allowing the page to settle, and compare again. Clearing the array removes this reference, but the browser may not immediately collect the nodes. Also, in a real application, other references could keep them alive. A proper fix must remove the unintended owner in the application’s actual lifecycle, then be checked with the same sequence of actions.

The exercise separates two kinds of evidence: the trace identifies blocking work during a time range, while the snapshots and retaining path identify references that keep objects alive. Neither measurement alone proves the complete user-facing impact. Combine it with the symptom you set out to investigate.

## Trade-offs and failure modes

Recording and snapshot tools add work and can change timing or memory use. A detailed recording may be useful for locating an event but misleading as a measure of normal user experience. Use a focused trace to diagnose, then validate with repeatable conditions appropriate to the question.

Memory size is also easy to misread. A high value can represent useful cached data; growth can be temporary; and a lower value after a snapshot can reflect collection timing. Look for a pattern across repeated actions and inspect retaining paths before changing code.

The fastest-looking fix is not always the safest. Removing a cache might reduce retained memory but make repeated interactions slower. Deferring work can improve responsiveness while delaying content the user needs. Before optimizing, state which outcome matters and check that your change does not break functionality.

Avoid conclusions from one run. Variability in device load, browser state, extensions, network, and data can affect results. If a result is close or inconsistent, repeat the test and record the conditions rather than claiming a precise improvement.

## Common mistakes

- **Recording too much:** A long trace can bury the event you need. Record one reproducible action.
- **Treating every long task as the cause:** A task may be unrelated to the user-visible delay. Match its timing and call stack to the interaction.
- **Calling every large object a leak:** Look for unintended retention and a repeatable growth pattern.
- **Comparing unlike snapshots:** Use the same page state and action count; account for collection timing.
- **Optimizing before measuring:** A code change can add complexity without improving the observed symptom.
- **Ignoring the user’s experience:** A trace is useful only when connected to what the page does and when it does it.

## In an interview

A clear debugging answer starts with the symptom and test. For example: “I would reproduce the filter delay, record one interaction in Performance, and inspect the Main track around the delay. If JavaScript occupies the main thread, I would inspect the responsible call path; if the trace shows waiting, I would investigate the request instead.”

For a suspected leak, explain that you would compare snapshots after a repeatable action and inspect retaining paths. Then describe how you would verify a fix with the same steps. This shows that you can distinguish evidence from assumptions and that you do not confuse a large heap with a leak.

## Practice

Choose a page you can safely reload and identify one slow interaction. Write down the starting state and exact action. Record it, find the relevant interval, and note one plausible cause supported by the trace. Make one change if you control the code, then repeat the same interaction and compare.

For memory practice, open and close a dialog several times. Compare snapshots before and after the repeated actions. If retained objects grow, inspect their retaining paths. Ask whether those references are intentional, and test the lifecycle after closing the dialog. Do not remove references blindly: the application may still need them.

## Recap

Performance traces show what work happened over time; heap snapshots show reachable objects and their retaining references. Reproduce a specific symptom, choose the measurement that fits, inspect evidence in context, and repeat the same test after a change. Treat browser measurements as observations under stated conditions, not universal guarantees.

## Further reading

- [Analyze runtime performance](https://developer.chrome.com/docs/devtools/performance/) — Chrome DevTools documentation.
- [Performance panel reference](https://developer.chrome.com/docs/devtools/performance/reference/) — tracks, recordings, and analysis views.
- [Fix memory problems](https://developer.chrome.com/docs/devtools/memory-problems/) — approaches to memory diagnosis.
- [Heap snapshots](https://developer.chrome.com/docs/devtools/memory-problems/heap-snapshots/) — comparing snapshots and inspecting retained objects.
