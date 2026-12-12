---
title: "Measure Before Changing"
slug: "01-measure-before-changing"
number: 1
module: "measure-before-changing"
summary: "Build a repeatable baseline, understand user-centered performance measures, and read a network waterfall before choosing an optimization."
objectives:
  - "Explain why performance budgets should reflect user experience and product needs."
  - "Distinguish Core Web Vitals field results from laboratory diagnostics."
  - "Read a network waterfall to identify likely loading and rendering bottlenecks."
  - "Record a reproducible baseline and use it to test a performance hypothesis."
prerequisites: []
estimatedMinutes: 25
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

A shopper opens a product page on a phone. The header appears, then the main image arrives late; just as they begin to tap the size selector, a promotional panel pushes the page down. The team has several theories: the JavaScript bundle is too large, the image is too heavy, or the server is slow. Someone proposes removing a dependency immediately.

That proposal might help, but it might also miss the cause. If the image is discovered late, shrinking unrelated JavaScript may not improve when the main content appears. If the page shifts because an element has no reserved space, compressing images will not prevent the shift.

Performance work is most effective when it starts with evidence. A repeatable baseline tells you what users experience, which resources compete for time, and whether a change actually helped. It also prevents a familiar trap: making a page faster in a local test while making it harder to use, less reliable, or no better for real users.

This lesson sets up that baseline. You will connect user experience to performance budgets, distinguish field metrics from lab diagnostics, and use a network waterfall to form a testable explanation before changing code.

## Mental model

Treat performance investigation as a loop:

1. Define the user journey and the question you need to answer.
2. Measure under documented conditions.
3. Find evidence that supports or weakens a hypothesis.
4. Change one relevant thing at a time.
5. Measure again under comparable conditions.

A measurement is not just a number. It has context: the route, build, browser, device conditions, cache state, network conditions, and whether it came from a real user or a lab run. Record that context alongside the result. Without it, a comparison may reflect a different test rather than a better page.

```mermaid
flowchart LR
    A[User journey and question] --> B[Record test conditions]
    B --> C[Collect field and lab evidence]
    C --> D[Form a hypothesis]
    D --> E[Change one relevant thing]
    E --> F[Repeat comparable measurements]
    F --> G{Evidence of improvement?}
    G -- Yes --> H[Keep and monitor]
    G -- No --> D
```

There are two useful evidence sources. **Field data** describes experiences from real users and devices. **Lab data** comes from a controlled, repeatable test environment. Field data answers, “What are users experiencing?” Lab data helps answer, “What might be causing this, and did my change affect it?” Neither replaces the other.

For example, field results can reveal that a route is slow for a group of users, but they do not give you a request-by-request waterfall for each visit. A lab trace gives detailed diagnostics, but its device, network, and scripted interactions may not represent your audience. Use each for the question it can answer.

## Performance budgets and user experience

A **performance budget** is a limit or guardrail that helps a team preserve an acceptable experience. It can cover user-facing metrics, transferred asset sizes, request counts, or work on the main thread. The right budget depends on the product, audience, and journey. Do not copy a bundle-size target without understanding the page it is meant to protect.

Start with the user journey. A reading page, a checkout flow, and an interactive editor have different performance risks. Decide which moments matter: seeing the primary content, being able to respond to an interaction, or keeping the layout stable while content loads. Then choose measures that reflect those moments and supporting budgets that help the team act before the experience degrades.

Budgets work best when they are based on evidence and reviewed as the product changes. Establish what the current production experience looks like, agree on a meaningful service goal, and choose guardrails that can be checked in development or continuous integration. A budget that is too strict can block useful product work; one that is too loose will not catch regressions. Treat it as an explicit team decision, not a universal constant.

A byte budget, for example, can help constrain an image or JavaScript change. But bytes do not translate directly into user experience: delivery conditions, caching, parsing, and execution also matter. Pair asset budgets with user-facing measures and inspect the page when they disagree. A small resource can still delay critical rendering if it is discovered late; a larger cached asset may not be transferred on a repeat visit.

## Core Web Vitals concepts

Core Web Vitals are user-centered measures of loading, responsiveness, and visual stability. The current set is Largest Contentful Paint (LCP), Interaction to Next Paint (INP), and Cumulative Layout Shift (CLS). The “good” thresholds below are published guidance, assessed at the 75th percentile of page visits; they are not promises that every user will see the same result.

| Metric | Experience it represents | Good threshold |
|---|---|---:|
| LCP | When the largest visible content element has rendered | 2.5 seconds or less |
| INP | How quickly the page responds across user interactions | 200 milliseconds or less |
| CLS | The amount of unexpected visual movement | 0.1 or less |

The space between good and poor results is commonly described as “needs improvement”; the published poor thresholds are above 4 seconds for LCP, above 500 milliseconds for INP, and above 0.25 for CLS. Consult the current guidance when setting goals, since definitions and assessment practices can evolve.

LCP is about a visible content element, often a prominent image or text block. It is not simply the time the page’s `load` event fires. INP considers the responsiveness of interactions during a visit; it is not the same as measuring the first click in a short lab script. CLS captures unexpected movement, not all movement: a user-initiated expansion is different from content appearing late and displacing existing content.

Field results and lab results need different interpretations. Real-user monitoring (RUM) can collect field measurements from your own visitors; Chrome UX Report (CrUX) is a public dataset based on eligible Chrome experiences. Field data varies with user devices, routes, and conditions. A lab run, including one from Lighthouse, can help investigate a particular build, but its scripted interaction cannot represent every user’s INP. Treat lab metrics and diagnostics as clues, not as substitutes for field responsiveness data.

```mermaid
flowchart TD
    A[Performance question] --> B{Which evidence is needed?}
    B -->|What do users experience?| C[Field data: RUM or CrUX]
    B -->|What may be causing it?| D[Lab run and browser trace]
    C --> E[Segment by route and experience]
    D --> F[Inspect metrics, requests, and main thread]
    E --> G[Compare evidence]
    F --> G
    G --> H[Choose a testable hypothesis]
```

## Network waterfall and critical rendering path

A network waterfall shows when browser requests start and finish, how long they take, and how they relate to one another. It helps answer questions such as: Did the browser discover the main image early? Is a script delaying rendering? Are requests waiting on an earlier resource? In Chrome DevTools, open the Network panel, reload the page, and inspect the request timeline and details. The exact display and available controls can vary by browser version.

The critical rendering path is the sequence of work the browser needs to produce visible content. It includes receiving HTML, parsing it, discovering resources, fetching and processing CSS, and laying out and painting content. JavaScript can affect that path: depending on how it is loaded and used, it may block parsing, change the DOM, or consume main-thread time. CSS is render-blocking when the browser needs its styles to render the page. The browser may discover resources through more than one mechanism, so do not infer the whole story from a single request.

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant P as Parser and renderer
    B->>S: Request document
    S-->>B: HTML response
    B->>P: Parse HTML and discover resources
    P->>S: Request CSS and critical assets
    S-->>P: CSS and assets arrive
    P->>P: Calculate styles, layout, and paint
    P->>S: Request later-discovered resources
```

In a waterfall, timing and dependency matter more than a single long bar. A stylesheet may need to arrive before the browser can paint styled content. A script may download quickly but still use substantial main-thread time. A large image can be a likely LCP resource, but its transfer size alone does not tell you when it became discoverable or whether it was prioritized. Inspect request initiators, resource types, timing, and the page’s visible state together.

Be precise about test conditions. A warm cache can hide transfers that occur on a first visit. Disabling cache can help inspect a cold-load path, but that setting is not a general representation of every user visit. Write down whether you tested a cold or warm cache, and keep it consistent for comparisons. Likewise, use the same route, build, viewport, and chosen throttling conditions when checking whether a change helped.

The critical rendering path diagram below is a simplified model, not a promise that every browser fetches resources in one fixed order. Preloads, cache hits, module loading, and browser scheduling can alter the observed sequence. The waterfall is where you check what happened in your page.

```mermaid
flowchart LR
    A[HTML arrives] --> B[HTML parsing]
    B --> C[Discover stylesheet]
    C --> D[Fetch and process CSS]
    B --> E[Discover scripts and images]
    D --> F[Style and layout]
    E --> F
    F --> G[Paint visible content]
    G --> H[Later work and interactions]
```

```json
{
  "type": "stackshade-animation",
  "version": 1,
  "title": "From question to evidence",
  "frames": [
    {
      "caption": "A user reports that the product page feels slow.",
      "state": { "focus": "user-journey", "evidence": "not-collected" }
    },
    {
      "caption": "A lab run and field data reveal different parts of the experience.",
      "state": { "focus": "compare-evidence", "evidence": "field-and-lab" }
    },
    {
      "caption": "A testable hypothesis guides the next change.",
      "state": { "focus": "hypothesis", "evidence": "documented" }
    }
  ]
}
```

## Worked example

Suppose a team is investigating the product page from the opening scenario. The following observations are from a **hypothetical** investigation: they illustrate the method, not measured results for a real website. The team avoids assigning performance numbers until it has gathered its own evidence.

**Step 1: State the user problem.** The question is not “How do we make the bundle smaller?” It is: “What is delaying the primary content and causing the page to move during the first visit?” The route is the product page, and the relevant journey includes seeing the product and selecting a size.

**Step 2: Record the conditions.** Write down the deployed build, URL, browser, viewport, cache state, and lab network and device settings. Use the same conditions for later comparisons. If the team has field data, note its time period and whether it covers this route. If field data is unavailable or too sparse, say so rather than treating a single lab run as representative.

**Step 3: Collect field and lab evidence.** Check RUM or available CrUX data for LCP, INP, and CLS, considering the route and audience where possible. Then inspect the page in DevTools and run a lab report against the same deployed build. A command-line Lighthouse run can create a local JSON report:

```sh
mkdir -p reports
npx --yes lighthouse https://web.dev/ --output=json --output-path=./reports/web-dev-baseline.json
```

This requires Node.js and a working environment in which Lighthouse can run a browser. On success, the report is written to `reports/web-dev-baseline.json`; report values depend on the run and environment. Use your own staging URL for a production investigation, and keep the command and environment consistent for the comparison.

For a quick navigation-timing check, run this in the page’s DevTools console:

```js
const nav = performance.getEntriesByType("navigation")[0];

console.table(
  nav
    ? {
        responseStartMs: nav.responseStart,
        domContentLoadedEndMs: nav.domContentLoadedEventEnd,
        loadEventEndMs: nav.loadEventEnd,
      }
    : { message: "No navigation timing entry is available." },
);
```

The expected output is a console table with the listed timing fields, or the message if no navigation entry is available. The timing values are relative to that navigation and will vary by page and run. These entries help diagnose navigation timing; they do not directly measure Core Web Vitals.

**Step 4: Inspect the waterfall and trace.** In this hypothetical capture, the main product image is a CSS background, and its request begins after the relevant stylesheet arrives. The team also sees a script execute before the page becomes responsive and a promotional panel appear without reserved space. These are observations to verify against the page and its trace, not proof that any one resource caused the whole user experience.

**Step 5: Write a hypothesis for each symptom.** For the late image, test whether its discovery and loading path is delaying the visible main content. For responsiveness, inspect the main-thread trace and identify what the script is doing at that time. For movement, check whether the panel’s space is reserved before it appears. Each hypothesis points to a different potential change; one broad “optimize JavaScript” task would blur them together.

**Step 6: Change and compare.** Choose one change linked to one hypothesis, then repeat the same measurement conditions. Compare the relevant evidence, not just a single overall score. If the image change improves loading but the layout still shifts, keep those findings separate. Save the report, test conditions, and observations so another developer can reproduce the comparison.

```json
{
  "type": "stackshade-animation",
  "version": 1,
  "title": "Read the product-page evidence",
  "frames": [
    {
      "caption": "The image request starts after its stylesheet is available.",
      "state": { "focus": "image-discovery", "hypothesis": "late-discovery" }
    },
    {
      "caption": "A main-thread task overlaps with the period of poor responsiveness.",
      "state": { "focus": "main-thread", "hypothesis": "inspect-script-work" }
    },
    {
      "caption": "The promotional panel appears without reserved space.",
      "state": { "focus": "layout", "hypothesis": "unexpected-shift" }
    }
  ]
}
```

## Trade-offs and failure modes

A controlled lab test makes comparisons easier, but a page can behave differently on slower devices, different networks, or with real user input. Field data reflects real variation, but it may be sparse, delayed, or difficult to attribute to a specific code change. Use lab tests to investigate and field measurements to check whether the experience improves for users.

Do not cherry-pick the best run. Repeated runs can vary because of network conditions, background activity, server response, and browser scheduling. Use the same run procedure before and after, keep the results, and compare a consistent summary of repeated observations. For field metrics, pay attention to the percentile used for assessment and to whether a change affects a particular group.

A target can also distort product decisions. Meeting a Core Web Vitals threshold does not prove that every important interaction is fast or that the page is usable. Conversely, a lab score can change while the user-facing experience barely does. Look at the metric, the interaction, and the page behavior together.

## Common mistakes

- **Changing code before capturing a baseline.** You lose the ability to tell whether the change helped.
- **Treating a lab score as field truth.** A scripted run cannot reproduce every device, visit, or interaction.
- **Comparing unlike runs.** A different build, route, cache state, or test setup makes the result ambiguous.
- **Blaming the largest resource by size alone.** Discovery order, priority, parsing, and execution matter too.
- **Optimizing only one metric.** Faster loading does not automatically prevent layout shifts or improve interactions.
- **Reading `load` as “the page is ready.”** The event does not describe every user-visible or interactive moment.
- **Using one universal budget.** Budgets should follow the product, audience, and journey they protect.

## In an interview

If asked how you would investigate a slow page, begin with the user journey and the symptom. Explain that you would capture field data where available and run a controlled lab test for diagnostics. State the conditions you would hold constant, such as route, build, browser, viewport, cache state, and test settings.

Then describe how you would use the waterfall and performance trace to form a specific hypothesis about discovery, loading, rendering, or main-thread work. Make clear that you would change one relevant thing at a time and compare the same evidence before and after. This answer shows that you can reason from observed behavior instead of choosing a fashionable optimization first.

## Practice

Choose a route in an application you can access. Describe one user-visible performance problem as a question you could investigate. Record the route, build, browser, viewport, cache state, and other lab conditions you choose.

Collect a lab report and inspect the route’s waterfall. Identify the primary visible content, the resources associated with it, and any long main-thread work or unexpected layout movement. If field data is available, note what it can and cannot tell you about the same route.

Write one hypothesis that links an observation to a possible cause. Include what evidence would support the hypothesis and what would weaken it. Do not change the page yet. Save the baseline and conditions so you can make a comparable measurement after a later change.

## Recap

Measure before changing: connect the investigation to a real user journey, record test conditions, and preserve a baseline. Use field data to understand user experiences and lab tools to investigate causes. Read waterfalls as evidence about timing and dependencies, not as a list of resources to shrink. A good next step is a testable hypothesis, followed by a comparable measurement.

## Further reading

- [Web Vitals](https://web.dev/articles/vitals) — definitions and guidance for user-centered metrics.
- [Largest Contentful Paint (LCP)](https://web.dev/articles/lcp) — what LCP measures and how it is assessed.
- [Interaction to Next Paint (INP)](https://web.dev/articles/inp) — responsiveness concepts and measurement guidance.
- [Analyze network performance in Chrome DevTools](https://developer.chrome.com/docs/devtools/network/) — use the Network panel to inspect requests.
- [Critical rendering path](https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/Critical_rendering_path) — an overview of the browser work involved in rendering a page.
