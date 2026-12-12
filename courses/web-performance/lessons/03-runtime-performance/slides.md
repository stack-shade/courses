<!-- layout: title -->
# Runtime Performance
## Diagnose rendering, layout, and long tasks
**Web Performance Optimization · Module 3 · Intermediate**

Trace a user-visible symptom, test a focused change, and report what the evidence establishes.

???
Runtime performance problems can come from JavaScript, rendering work, or both. We’ll practice investigating the work that delays users instead of optimizing based on a guess.

---

<!-- layout: statement -->
# From change to visible update

```mermaid
flowchart LR
  A[Input or script change] --> B[JavaScript]
  B --> C[Style calculation]
  C --> D[Layout]
  D --> E[Paint]
  E --> F[Composite and display]
  B -. can trigger .-> C
  D -. later reads can require .-> B


The browser can skip, combine, or schedule stages differently; use this as a model for investigation, not a mandatory sequence.

???
A script change may lead to style calculation, layout, paint, and a displayed update. Browsers can skip or combine work, so use the model to frame questions rather than assume every stage happens every time.
```

---

<!-- layout: statement -->
# What can make an interaction slow?

- **JavaScript:** event handlers and other main-thread work can delay the response.
- **Style and layout:** changes can invalidate calculated styles or element geometry.
- **Layout thrashing:** alternating DOM or style writes with geometry reads can cause repeated layout work.
- **Long task:** a main-thread task lasting more than **50 ms** may block input or delay rendering.
- **INP:** describes how quickly interactions are reflected in a subsequent visual update.

???
A geometry read after a change may require the browser to calculate layout before it can return a value. Repeatedly alternating writes and reads can repeat that work, but a long-task duration alone does not diagnose its cause.

---

<!-- layout: statement -->
# Use each signal for the question it answers

| Evidence | Helps answer | Does not prove alone |
|---|---|---|
| Performance trace | What tasks and rendering events occurred in this run? | That every user experiences the same sequence or duration |
| Long-task entries | Did a supported browser report a task over 50 ms? | Which source line caused it or how a user experienced it |
| Field INP data | How responsive were interactions across measured visits? | Which function or rendering stage needs a code change |

Start with the user-visible symptom, then reproduce the same route and interaction while recording a trace.

???
A trace provides evidence about one recorded run, and conditions such as device, browser, viewport, and background activity can affect it. Use field data to understand production responsiveness, not as a replacement for investigating a specific trace.

---

<!-- layout: statement -->
# Observe long tasks when supported

```javascript
if (
  'PerformanceObserver' in window &&
  PerformanceObserver.supportedEntryTypes?.includes('longtask')
) {
  const observer = new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) {
      console.log('Long task:', entry.startTime, entry.duration);
    }
  });

  observer.observe({ type: 'longtask', buffered: true });
  // Call observer.disconnect() when observation is no longer needed.
} else {
  console.log('Long-task entries are not supported in this browser.');
}


Run in a browser context; treat entries as a supplementary signal.

???
Feature-detect the API because support varies, and disconnect the observer when you no longer need it. Entries report timing but not the root cause, so inspect a trace and relevant code to investigate the work.
```

---

<!-- layout: statement -->
# Make the comparison repeatable

1. **Define the scenario:** route, interaction, data size, and visible completion point.
2. **Record a baseline:** capture a trace and note the relevant metric and conditions.
3. **Change one thing:** make a focused change tied to a specific hypothesis.
4. **Repeat the same scenario:** keep browser, device, viewport, data, and method consistent.
5. **Compare repeated runs:** consider the spread of results, not only one number.

Keep cache conditions consistent unless cache behavior is what you are testing.

???
A before-and-after comparison is useful only when its scenario and conditions are clear enough to repeat. If results vary, repeat the runs and document the variation rather than selecting only the fastest result.

---

<!-- layout: statement -->
# Worked example: group writes before reads

Run in the browser console on a page where temporary content is acceptable.

```javascript
const itemCount = 300;
const root = document.createElement('div');
root.style.cssText = 'position:fixed;left:-10000px;top:0';
document.body.append(root);

function makeCard(index) {
  const card = document.createElement('div');
  card.textContent = `Card ${index}`;
  card.style.cssText = 'padding:4px;border:1px solid #ccc';
  return card;
}

function interleaved() {
  let total = 0;
  for (let i = 0; i < itemCount; i += 1) {
    const card = makeCard(i);
    root.append(card);
    total += card.getBoundingClientRect().height;
  }
  return total;
}

function batched() {
  const fragment = document.createDocumentFragment();
  for (let i = 0; i < itemCount; i += 1) fragment.append(makeCard(i));
  root.append(fragment);
  let total = 0;
  for (const card of root.children) total += card.getBoundingClientRect().height;
  return total;
}

function measure(label, render) {
  root.replaceChildren();
  const start = performance.now();
  const height = render();
  console.log(label, performance.now() - start, 'ms; checksum:', height);
}

measure('interleaved', interleaved);
measure('batched', batched);
root.remove();


???
The interleaved version alternates insertion and geometry reads, while the batched version groups insertions before reading geometry. The timings depend on browser and system conditions; this example demonstrates a pattern, not a guaranteed application speedup.
```

---

<!-- layout: statement -->
# Interpret the result in context

**If repeated layout appears between updates**
- Hypothesis: writes are invalidating layout before each geometry read.
- Try grouping required writes, then performing necessary reads.

**If another kind of work dominates**
- Investigate the scripting, style, layout, or paint work visible in the trace.
- A change to read/write ordering may not address the bottleneck.

Confirm the result in the real route and check the user-facing interaction as well as trace events.

???
The console example does not reproduce an application’s components, styles, or event handling. Validate the hypothesis in the real interaction, and check visual correctness, focus behavior, and accessibility alongside timing.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

- Batching can reduce repeated work, but a large batch can still create substantial JavaScript and rendering work at once.
- For genuinely large lists, consider whether all items must be in the DOM or whether work can be split without harming the task.
- An off-screen experiment may miss costs from visible styling, event handling, images, fonts, and surrounding layout.
- Don’t optimize before profiling, time the wrong work, or treat a long task as a diagnosis.
- Don’t compare different conditions or report only the best run; don’t accept a faster result that breaks correctness.

???
A synthetic experiment can help isolate a hypothesis, but confirm it in the application where users experience the interaction. If the trace changes without improving the interaction, check whether the changed work was actually delaying the visible update.

---

<!-- layout: statement -->
# Report it so someone else can verify

Include:
- Build or commit, browser and device, viewport, route, and test data.
- Interaction steps, cache and throttling conditions, and what was timed.
- Links to traces or clearly labelled screenshots when available.
- **Observation:** what the trace shows. **Hypothesis:** what change may address it.
- The change, before-and-after evidence, and limitations or uncertainty.

**Practise:** profile a list filter or panel interaction; repeat the same scenario after one focused change, preserve both traces, and check empty and small-list cases.

???
A useful report separates observations from interpretations and gives enough detail for another developer to repeat the test. For field web-vital evaluation, state which users or page types are included and the aggregate used.

---

<!-- layout: recap -->
# Symptom → trace → hypothesis → repeat → report

- Inspect JavaScript and rendering work; use long-task entries as a supplementary signal.
- Make one evidence-based change and compare the same scenario under recorded conditions.
- Report the result and the limits of what the evidence establishes.

???
Start from the user-visible problem rather than a guess about the code. Preserve the scenario, evidence, and limitations so others can assess the result and repeat the investigation.
