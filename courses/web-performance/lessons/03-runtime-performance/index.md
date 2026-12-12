---
title: "Runtime Performance: Diagnose Rendering, Layout, and Long Tasks"
slug: "03-runtime-performance"
number: 3
module: "runtime-performance"
summary: "Use browser tools and repeatable experiments to diagnose runtime slowdowns, verify changes, and write a useful performance report."
objectives:
  - "Explain how JavaScript, style calculation, layout, and paint contribute to runtime work."
  - "Use browser tooling and the Long Tasks API to investigate slow interactions."
  - "Compare a change with a controlled before-and-after measurement."
  - "Create a concise report that connects evidence to a proposed fix."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "web.dev Learn Performance"
    url: "https://web.dev/learn/performance/"
  - title: "Web Vitals"
    url: "https://web.dev/articles/vitals"
  - title: "Chrome DevTools Performance"
    url: "https://developer.chrome.com/docs/devtools/performance/"
---


## Why this matters

A product-list page has an “Add 300 items” control. The click handler creates each card, appends it to the page, and reads its size before creating the next one. On a developer’s laptop, the interaction seems acceptable. On a slower device, the page appears to freeze: the click is acknowledged late, scrolling stutters, and the next visual update is delayed.

The important question is not simply, “How can we make this code faster?” It is, “Which work is delaying the user, and what evidence would show that a change helped?” Runtime performance problems can come from JavaScript, style calculation, layout, painting, or interactions among them. A change that reduces JavaScript time might still leave layout or paint as the bottleneck.

This lesson focuses on how to investigate that work. You will learn to connect an observed symptom to a browser trace, make a small change, and compare the same scenario before and after. You will also learn what a useful performance report needs to include so another developer can assess or repeat the investigation.

## Mental model

A browser does not instantly turn a JavaScript update into pixels. Work may pass through several stages before a user sees a result. A simplified model is:

```mermaid
flowchart LR
  A[Input or script change] --> B[JavaScript]
  B --> C[Style calculation]
  C --> D[Layout]
  D --> E[Paint]
  E --> F[Composite and display]
  B -. may cause more work .-> C
  D -. may be repeated after another write .-> B
```

These stages are related, but a trace does not always show them as one neat, uninterrupted sequence. Browsers can skip work that is not needed, combine updates, and schedule work differently. Use the model to ask useful questions, not as a claim that every update must perform every stage.

Layout determines geometric information, such as an element’s position and size. A style or DOM change may invalidate that information. Reading a layout-dependent property after a change can require the browser to calculate layout before returning a value. If code repeatedly alternates changes and reads, it can cause repeated layout work. This pattern is often called layout thrashing.

A long task is a main-thread task that occupies more than 50 milliseconds. That definition is useful for spotting work that may block input or delay rendering, but it is not a complete diagnosis: the duration alone does not tell you which code caused the work or how a user experienced it. For user-facing responsiveness, Interaction to Next Paint (INP) describes how quickly interactions are reflected in a subsequent visual update. A lab trace helps explain a specific run; field measurements help establish what users experience across real visits.

The following animation summarizes the possible route from a change to a visible update:

```json
{
  "frames": [
    {"durationMs": 700, "caption": "A user action starts work"},
    {"durationMs": 700, "caption": "JavaScript changes the page"},
    {"durationMs": 700, "caption": "The browser may calculate style and layout"},
    {"durationMs": 700, "caption": "Paint and compositing produce the visible update"}
  ]
}
```

## Find the work that matters

Start with the user-visible symptom: a delayed response, a stutter during scrolling, or a page that stops updating while work runs. Then reproduce the symptom using the same route and interaction. In Chrome DevTools, record a Performance trace while performing that action. Inspect the main thread around the delay, and expand the relevant events to see whether scripting, style recalculation, layout, paint, or other work dominates.

A trace is evidence from one run, not a verdict about every user. CPU speed, browser version, screen size, extensions, cache state, and background activity can affect the result. Keep those conditions as consistent as practical. If the issue concerns production users, compare the lab investigation with field data rather than treating a local trace as a substitute for it.

| Evidence | What it can help answer | What it cannot prove alone |
|---|---|---|
| Main-thread trace | Which tasks and rendering events occur during a recorded interaction? | That the same sequence or duration occurs for every user |
| Long-task entries | Did a supported browser report a task longer than 50 ms? | Which source line caused the delay or whether the interaction felt slow |
| INP field data | How responsive were interactions across measured visits? | Which exact function or rendering stage needs a code change |

The Long Tasks API can provide supplementary evidence in supported browsers. Feature-detect it rather than assuming it exists:

```js
if (
  "PerformanceObserver" in window &&
  PerformanceObserver.supportedEntryTypes?.includes("longtask")
) {
  const observer = new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) {
      console.log("Long task:", entry.startTime, entry.duration);
    }
  });

  observer.observe({ type: "longtask", buffered: true });
  // Call observer.disconnect() when you no longer need to observe.
} else {
  console.log("Long-task entries are not supported in this browser.");
}
```

The callback reports entries; it does not identify a root cause by itself. Use a browser trace or other profiling tools to investigate the work around an entry. Support and the detail available can vary by browser, so keep this instrumentation optional.

## Measure regressions and verify improvements

A measurement is useful when its conditions are clear enough to repeat. Define the scenario before changing code: which page, which interaction, what data size, and what visible result count as completion? Then record a baseline. Make one focused change, repeat the same scenario, and compare the evidence. If other changes land at the same time, it becomes harder to attribute a result.

Treat performance measurements as noisy. Use the same browser and device when possible, keep the viewport and data consistent, and repeat runs rather than relying on one unusually fast or slow trace. Look at the distribution of results, not only a single number. Do not compare a warm-cache run with a cold-cache run unless cache behavior is the thing being tested. For field data, note which users or page types are included and use an appropriate aggregate such as the 75th percentile when evaluating a web vital.

A measurement workflow keeps these decisions visible:

```mermaid
flowchart TD
  A[Describe user-visible symptom] --> B[Define route and interaction]
  B --> C[Record baseline trace and metric]
  C --> D[Identify likely bottleneck]
  D --> E[Make one focused change]
  E --> F[Repeat the same scenario]
  F --> G{Evidence improved?}
  G -- Yes --> H[Document result and limits]
  G -- No --> I[Recheck diagnosis and conditions]
  I --> D
```

A performance regression is not automatically a code-quality regression. A trace may be slower because the test conditions changed, and a smaller function may still trigger more browser work. Preserve the scenario and measurement method alongside the result so a reviewer can judge whether the comparison is fair.

## Create a performance report

A report should let another person understand the symptom, repeat the test, and judge the proposed fix. Record the application build or commit, browser and device, viewport, route, test data, interaction steps, and whether cache or throttling conditions were used. Include links to traces or clearly labelled screenshots when available. Avoid reporting a duration without saying what was timed and how.

Keep observations separate from interpretations. “The trace contains repeated layout events after each card is appended” is an observation. “Batching DOM insertion should reduce repeated layout work” is a hypothesis. State what you changed and what evidence supports the conclusion. If a run was noisy, a browser lacked an API, or real-user data is unavailable, say so. A report that documents uncertainty is more useful than one that implies unsupported precision.

## Worked example

The example compares two ways to create and measure cards. The first alternates a DOM insertion with a geometry read. The second creates the cards in a detached fragment, appends them together, and then reads their geometry. Both calculate a height checksum so the example performs the same kind of size reads. The item count is a demonstration size, not a recommended production limit.

Run this code once in the browser console on a page where you are allowed to add temporary content:

```js
const itemCount = 300;
const root = document.createElement("div");
Object.assign(root.style, {
  position: "fixed",
  left: "-10000px",
  top: "0"
});
document.body.append(root);

function makeCard(index) {
  const card = document.createElement("div");
  card.textContent = `Card ${index}`;
  card.style.cssText = "padding: 4px; border: 1px solid #ccc";
  return card;
}

function interleaved() {
  let heightTotal = 0;

  for (let index = 0; index < itemCount; index += 1) {
    const card = makeCard(index);
    root.append(card);
    heightTotal += card.getBoundingClientRect().height;
  }

  return heightTotal;
}

function batched() {
  const fragment = document.createDocumentFragment();

  for (let index = 0; index < itemCount; index += 1) {
    fragment.append(makeCard(index));
  }

  root.append(fragment);

  let heightTotal = 0;
  for (const card of root.children) {
    heightTotal += card.getBoundingClientRect().height;
  }

  return heightTotal;
}

function measure(label, render) {
  root.replaceChildren();
  const start = performance.now();
  const heightTotal = render();
  const duration = performance.now() - start;

  console.log(
    `${label}: ${duration.toFixed(2)} ms; height checksum: ${heightTotal}`
  );
}

measure("interleaved", interleaved);
measure("batched", batched);
root.remove();
```

Expected output is two console lines: one labelled `interleaved` and one labelled `batched`, each with a duration and checksum. The values depend on the browser, machine, page styles, and current system load. Do not treat one run, or a particular ordering of the two durations, as proof that the change will help your application.

Follow these steps to use the example as an investigation rather than a microbenchmark:

1. **Define the real interaction.** In an application, reproduce the original “add items” action with the same list size and route. The console example demonstrates a pattern; it does not reproduce your application’s CSS, components, or event handling.
2. **Record a baseline trace.** Use DevTools Performance recording while performing the interaction. Inspect the main thread and note whether repeated layout work occurs between DOM updates. Save the trace with the build and test conditions.
3. **Form a specific hypothesis.** If writes and layout-dependent reads alternate, predict that grouping writes before reads will reduce repeated layout work. If the trace instead shows expensive JavaScript computation or painting, this change may not address the main cost.
4. **Make the focused change.** In the real component, collect the required elements, add them in a batch, and perform necessary geometry reads after the writes. Do not remove reads that the feature genuinely needs; change their ordering where possible.
5. **Repeat and compare.** Use the same route, data, interaction, device, and recording method. Check both the relevant trace events and the user-facing result. If the trace changes but the interaction does not improve, investigate whether the changed work was actually on the critical path.

The code’s geometry reads can force layout when preceding changes have invalidated layout, but the exact cost depends on browser behavior and page styling. A page may have additional constraints, such as CSS that makes each card’s size depend on other content. Validate the proposed fix in the actual component, and check visual correctness, focus behavior, and accessibility as well as timing.

## Trade-offs and failure modes

Batching can reduce repeated work, but it is not automatically the right fix. A large batch may still create a large amount of JavaScript and rendering work in one interaction. If the list is genuinely large, consider whether the interface needs all items in the DOM at once, whether work can be split without harming the interaction, or whether the view can render only the visible portion. Choose based on the user task and trace evidence.

A test can also be misleading. An off-screen test element does not capture every style or rendering cost of a visible component. A synthetic loop may emphasize a cost that is small in the real interaction, or miss costs from event handling, images, fonts, and surrounding layout. Use small experiments to isolate a hypothesis, then confirm it in the real route.

Finally, improving one lab trace does not guarantee a better field metric. Field results depend on the devices, network conditions, and interactions of actual users. Check that the metric reflects the affected experience, and report both the evidence and the boundary of what it establishes.

## Common mistakes

- **Optimizing before profiling.** A suspected bottleneck is a hypothesis. Record the interaction and inspect the trace before changing code.
- **Timing the wrong work.** A function’s elapsed time does not necessarily include the visual update the user is waiting for. Pair code-level timings with trace inspection and interaction metrics.
- **Comparing different conditions.** Different builds, data sizes, viewports, cache states, or devices can invalidate a before-and-after comparison.
- **Treating a long task as a diagnosis.** It signals blocking work; it does not identify its cause. Inspect the trace and relevant code.
- **Reporting only the best run.** Repeated runs and recorded conditions make results more credible than a single favorable measurement.
- **Ignoring correctness.** A faster update that skips content, shifts focus unexpectedly, or breaks the intended layout is not a successful optimization.

## In an interview

A strong answer to “How would you investigate a slow interaction?” begins with the user-visible symptom and a repeatable scenario. Explain that you would record a browser performance trace, inspect main-thread and rendering work, and use field data when the question concerns production responsiveness. Then describe a specific hypothesis and how you would verify it with the same conditions before and after the change.

If asked about layout thrashing, describe the read-write pattern: a DOM or style write can invalidate layout, and a following geometry read may require layout to be calculated. Explain that grouping writes and then reads can avoid repeated work, but say that you would confirm this in a trace and in the real component. Avoid promising a particular speedup without measurements.

## Practice

Choose an interaction in a small application, such as filtering a list or opening a panel.

1. Write down the route, interaction steps, data size, browser, and device you will use.
2. Record a baseline Performance trace and identify the work closest to the delay.
3. Write one hypothesis that names the suspected work and a change that could affect it.
4. Make one change and repeat the same scenario. Preserve both traces.
5. Write a short report containing the observed symptom, conditions, evidence, change, comparison, and limitations.

As an edge-case check, repeat the interaction with an empty list and with a small list. Confirm that the change preserves correct behavior at both sizes. Do not infer a universal improvement from those cases; they check correctness and may help reveal whether the proposed change only matters at larger sizes.

## Recap

Runtime performance investigation starts with a user-visible problem, not a guess about code. Use traces to distinguish JavaScript, style, layout, and paint work; use long-task entries as a supplementary signal; and interpret field responsiveness data in its own context. Make one evidence-based change, repeat the same scenario, and record conditions and limitations. A useful report connects the symptom, measurement, hypothesis, change, and result so others can verify the reasoning.

## Further reading

- [Chrome DevTools Performance panel](https://developer.chrome.com/docs/devtools/performance): recording and analyzing browser performance traces.
- [MDN: PerformanceObserver](https://developer.mozilla.org/en-US/docs/Web/API/PerformanceObserver): observing performance entries and checking support.
- [MDN: PerformanceLongTaskTiming](https://developer.mozilla.org/en-US/docs/Web/API/PerformanceLongTaskTiming): details about long-task timing entries.
- [web.dev: Optimize INP](https://web.dev/articles/optimize-inp): diagnosing and improving interaction responsiveness.
