---
title: "Improve the Page: Images, JavaScript, and Delivery"
slug: "02-improve-the-page"
number: 2
module: "improve-the-page"
summary: "Use measurements to reduce image, font, JavaScript, and delivery costs without trading away correctness."
objectives:
  - "Choose image and font strategies based on their role in the page."
  - "Use resource hints selectively and verify their effect."
  - "Reduce JavaScript cost with targeted code splitting."
  - "Set caching and CDN policies that respect content changes and privacy."
  - "Compare before-and-after evidence under repeatable conditions."
prerequisites: []
estimatedMinutes: 30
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

A product page has a familiar problem: the main image appears late, the heading changes shape when a font arrives, and opening the menu briefly freezes the page. The team has already compressed its images and minified its JavaScript, but the page still feels slow.

Those observations point to different costs. The image may be too large for its rendered dimensions, the font may be delaying visible text, and the menu code may be included in the initial JavaScript even though most visitors do not open it. A CDN or cache policy could help delivery, but only if it is safe for the content being cached.

The goal is not to apply every optimization. It is to identify which resource or operation matters to the experience, change one thing at a time, and check whether the result improves. A smaller file is useful only when it reduces a user-visible cost without causing a new problem.

## Mental model

Think of a page as work scheduled across several stages: discovering resources, transferring bytes, decoding or parsing them, and using them to render or respond to interaction. Some work can happen in parallel; some waits on earlier work. The critical path is the sequence that determines when an important outcome becomes available.

For example, a browser cannot display an image before it has discovered and received an appropriate image candidate. A JavaScript file can consume network time, then parsing and execution time. A cached asset may avoid a transfer on a repeat visit, but cache behavior does not remove its initial cost.

```mermaid
flowchart LR
  A[HTML response] --> B[Discover critical resources]
  B --> C[Transfer image and fonts]
  B --> D[Transfer JavaScript]
  C --> E[Decode and render]
  D --> F[Parse and execute]
  F --> G[Enable interactions]
  E --> H[Visible page]
  G --> I[Responsive page]
```

Use evidence at the stage where the problem occurs. Network panels help identify transfer and request ordering. Performance recordings reveal main-thread work and rendering. Field data can show whether an improvement holds across real devices and networks. A single local run is useful for diagnosis, but it is not a universal result.

A practical loop is:

1. Record the page state, device and network conditions, and the metric or interaction being investigated.
2. Find the resource or task connected to that outcome.
3. Make one focused change.
4. Repeat the same measurement and check for regressions elsewhere.
5. Keep the change only when the evidence supports it.

## Images, fonts, and resource hints

Images often dominate a page’s transferred bytes. Choose a format and dimensions appropriate to the content: a photograph, a transparent illustration, and a small interface icon have different needs. Serve an image close to its rendered size, and offer multiple candidates when the layout can use different sizes. Responsive image selection lets the browser choose among candidates; it is not a reason to ship an unnecessarily large original to every viewport.

For a likely Largest Contentful Paint (LCP) image, check whether the browser can discover it early. If it is inserted late by JavaScript or hidden behind a CSS background, the browser may not discover it as soon as it could discover an image referenced in the initial document. Consider making the important resource discoverable earlier, and test any preload or priority hint against the actual layout. Preloading the wrong candidate wastes bandwidth and can compete with more important work.

Fonts also have a network and rendering cost. Subset fonts only when the subset covers the characters the product needs, including supported languages and user-generated text where relevant. Use modern font formats where your delivery requirements allow. `font-display` controls how text behaves while a web font loads; choose a value based on the acceptable balance between immediate fallback text and later font replacement. Check for layout shifts as well as load timing.

Resource hints can help when used for a known, important dependency:

- A **preconnect** asks the browser to establish connections to an origin ahead of a later request. Use it for a small number of origins the page is likely to need soon.
- A **preload** requests a specific resource early. It is most useful when that resource is critical and would otherwise be discovered late.
- A **prefetch** can request a resource that may be useful in a later navigation. It is speculative, so it should not compete with current-page work without a reason.

Hints are not guarantees of faster rendering. Unused or inaccurate hints consume connection or bandwidth resources. After adding one, verify that the intended request starts earlier and that it does not delay a more important request.

```mermaid
flowchart TD
  A[Initial document] --> B{Critical image discoverable?}
  B -->|Yes| C[Browser selects an image candidate]
  B -->|No| D[Find why discovery is delayed]
  D --> E[Change markup or loading strategy]
  C --> F[Transfer and decode]
  F --> G[Check LCP and visual result]
  E --> G
```

## JavaScript cost and code splitting

JavaScript has costs beyond its compressed transfer size. The browser may need to parse and compile it, execute it, and retain its resulting objects. On constrained devices, expensive main-thread work can delay both rendering and input response. Minification reduces representation size; it does not automatically remove unused features or make execution free.

Start with a bundle analysis and a performance recording. Ask which code is needed to show the first useful view, which is needed only after an action, and which is never reached on common journeys. Remove unused dependencies and avoid importing large libraries for small tasks. Check that tree-shaking works with the module formats and build configuration in use.

Code splitting creates separate chunks that can be loaded when needed. A route-level split can keep an infrequently visited route out of the initial route’s JavaScript. A dynamic import can also defer a feature until a user opens it. This can reduce initial work, but it introduces another request and may add a wait when the feature is first used. Split around meaningful user journeys, then test both initial rendering and the interaction that loads the chunk.

```js
// Example for a browser application using native dynamic imports.
async function openHelpPanel() {
  const { renderHelpPanel } = await import("./help-panel.js");
  renderHelpPanel();
}
```

This example assumes the build system supports dynamic imports and emits the imported module as a loadable chunk. Confirm the generated output rather than assuming a particular bundler behavior. Also consider failure handling: a chunk request can fail because of a network interruption or a deployment mismatch. A retry or a clear recovery message may be appropriate for an important interaction.

```mermaid
flowchart LR
  A[Initial entry] --> B[Core view code]
  A -. later request .-> C[Help panel chunk]
  B --> D[First view]
  E[User opens help] --> C
  C --> F[Help panel becomes available]
```

## Caching, CDN, and delivery

Caching avoids repeating work when a reusable response is still valid. A browser cache can serve an asset locally; a CDN can serve a response from a nearby point of presence. Neither changes the need to choose correct response headers, cache keys, and content versioning.

A common approach is to give fingerprinted static assets long-lived caching: when the file content changes, its URL changes too. HTML usually needs a shorter freshness policy or revalidation because it points to the current asset names. The right policy depends on the application’s release and rollback process. Never apply a long-lived public policy to personalized responses without confirming that it is safe.

A CDN can reduce the distance a response travels, but it can also introduce cache misses, stale content, or incorrect sharing between users if cache keys omit relevant variation. Decide which requests are public and reusable, which vary by request headers or cookies, and which must not be shared. Confirm that invalidation or versioned URLs work during deployment.

Compression can reduce transfer size for suitable text-based assets. Make sure the origin or CDN serves the intended representation and that response headers describe it correctly. Then inspect a real request: configuration files alone do not prove what a browser received.

| Resource | Useful starting question | Common policy direction |
|---|---|---|
| Fingerprinted static asset | Does its URL change when its content changes? | Long-lived caching can be appropriate |
| HTML entry point | Must it point to the latest release promptly? | Revalidate or use a shorter freshness period |
| Personalized response | Could another user receive this response? | Avoid shared caching unless explicitly safe |
| Font or image | Is it reused across routes and versions? | Cache based on URL versioning and deployment needs |

## Worked example

Assume a storefront has a slow product page. The team suspects the hero image, the font, and a large JavaScript bundle. The following steps keep the investigation focused.

**1. Establish a baseline.** In browser developer tools, record a page load with a consistent viewport and network setting. Note the LCP element, its request start, its transfer, and any main-thread tasks before the page becomes usable. Repeat the run; do not treat one trace as a stable benchmark. Also test a repeat visit separately, because its cache state differs from a cold visit.

**2. Inspect resource timing.** After the page has loaded, run this in the browser console:

```js
const rows = performance
  .getEntriesByType("resource")
  .filter((entry) => /\.(avif|webp|jpe?g|png|woff2?|js)(\?|$)/i
    .test(new URL(entry.name).pathname))
  .map((entry) => ({
    resource: new URL(entry.name).pathname,
    type: entry.initiatorType,
    transferBytes: entry.transferSize,
    encodedBytes: entry.encodedBodySize,
    durationMs: Math.round(entry.duration),
  }));

console.table(rows);
```

**Expected output:** a table with `resource`, `type`, `transferBytes`, `encodedBytes`, and `durationMs` columns for matching resources. The rows and values depend on the page and browser. Cross-origin timing restrictions can hide size details, and a zero transfer size is not by itself proof of a particular cache outcome. Use the Network panel and response headers to confirm.

**3. Investigate the image and font.** Compare the rendered hero dimensions with the selected image candidate. Check whether the page downloads a much larger candidate than the layout needs, whether an appropriate responsive candidate exists, and whether the request starts late. If the image is critical, make it discoverable early and test a carefully chosen hint only if discovery remains a bottleneck. For fonts, check the number of files and weights, character coverage, and whether text waits or shifts when the font arrives.

**4. Inspect JavaScript.** Identify what is in the initial bundle and which tasks run before the page responds. If the help panel is not needed to render the product view, move it behind the dynamic import shown earlier. Then verify the built output and record the panel’s first-use behavior. A smaller initial chunk is not a win if opening the panel now feels unacceptably delayed.

**5. Check delivery.** Inspect response headers for HTML, fingerprinted assets, images, and fonts. Confirm that versioned assets can be cached safely and that HTML can discover the current version. Test a repeat visit, then test a deployment or rollback path in a staging environment if available.

**6. Compare.** Repeat the original measurements under the same conditions. Compare the LCP element and its request timing, main-thread work, initial JavaScript transferred, and the panel interaction. Record both improvements and regressions. Do not claim a general speedup from a single local run; validate on representative devices and, where available, field data.

The following animation describes the image investigation as a sequence of frames:

```json
{
  "title": "Trace the hero image",
  "frames": [
    {
      "focus": "baseline",
      "caption": "Identify the LCP element and its request."
    },
    {
      "focus": "candidate",
      "caption": "Compare the selected image candidate with rendered dimensions."
    },
    {
      "focus": "discovery",
      "caption": "Check whether the browser discovers the image early."
    },
    {
      "focus": "validation",
      "caption": "Repeat the trace and compare the same page state."
    }
  ]
}
```

## Trade-offs and failure modes

Optimizing one stage can move the cost elsewhere. Splitting JavaScript may reduce initial work but add a request and delay to a later interaction. A custom font may improve the intended design but add bytes and alter line breaks when it replaces the fallback. A preload may help a critical image yet compete with another resource if the chosen image is not actually used.

Caching also requires a correctness trade-off. Long freshness can reduce repeat transfers, but stale HTML or assets can make a deployment inconsistent. A CDN can improve delivery for reusable content, but a careless cache key can serve the wrong variant. Treat cache behavior as part of release design, not as a header-only tweak.

Measure both the target and nearby outcomes. An LCP improvement is not enough if the page now shifts more, uses a larger initial JavaScript payload, or makes an important interaction slower. Test under the conditions your users experience, and document what the test does not cover.

## Common mistakes

- **Preloading every important-looking asset.** Too many early requests compete. Hint only resources with a clear role in the critical path.
- **Using one image size everywhere.** The largest available file is not automatically the best candidate for every layout.
- **Splitting into tiny chunks.** Excessive boundaries can create request overhead and make dependency relationships harder to manage.
- **Treating compressed size as total JavaScript cost.** Parsing, execution, and main-thread contention still matter.
- **Caching all responses alike.** Personalized content, HTML, and fingerprinted assets have different safety and freshness needs.
- **Comparing unlike runs.** A warm cache, different viewport, or changed test environment can make before-and-after evidence misleading.
- **Assuming a hint worked.** Verify request order and user-visible results in a trace.

## In an interview

Explain the diagnosis before naming the optimization. For example: “I would identify the LCP element, inspect when its request is discovered, and check whether the selected candidate matches the rendered size. Then I would change one variable and compare equivalent traces.”

For JavaScript, distinguish transfer size from parse and execution work, and explain why a split can trade initial cost for first-use latency. For caching, mention versioned asset URLs, HTML freshness, and the risk of sharing personalized responses. Strong answers include how you would verify the change and what regression you would watch for.

## Practice

Choose a page you can inspect. Record its LCP element, the main image candidate, font requests, initial JavaScript resources, and cache headers. Make one change from this lesson. Repeat the same test and write down:

- What evidence led you to make the change?
- Which measurement or interaction changed?
- What stayed the same, or got worse?
- What test would you run next to increase confidence?

The animation below shows a versioned-asset cache lifecycle:

```json
{
  "title": "Cache a versioned asset safely",
  "frames": [
    {
      "focus": "release-a",
      "caption": "HTML refers to a fingerprinted asset URL."
    },
    {
      "focus": "reuse",
      "caption": "A later request can reuse the same unchanged asset."
    },
    {
      "focus": "release-b",
      "caption": "Changed content receives a new asset URL."
    },
    {
      "focus": "html-refresh",
      "caption": "Updated HTML points clients to the new version."
    }
  ]
}
```

## Recap

Measure the bottleneck before choosing a technique. Match image candidates to layout needs, make critical resources discoverable, and use font behavior deliberately. Reduce JavaScript that is not needed for the initial experience, while checking the cost of deferred interactions. Cache versioned assets and reusable responses according to their safety and update requirements. Validate each change with comparable evidence.

## Further reading

- [Responsive images](https://developer.mozilla.org/en-US/docs/Web/HTML/Guides/Responsive_images) — MDN’s guide to image candidates and responsive selection.
- [The `font-display` descriptor](https://developer.mozilla.org/en-US/docs/Web/CSS/@font-face/font-display) — MDN reference for controlling web-font display behavior.
- [Reduce JavaScript payloads with code splitting](https://web.dev/articles/reduce-javascript-payloads-with-code-splitting) — practical guidance from web.dev.
- [HTTP caching](https://developer.mozilla.org/en-US/docs/Web/HTTP/Caching) — MDN’s overview of HTTP caching concepts and directives.
- [Preconnect to required origins](https://developer.chrome.com/docs/lighthouse/performance/uses-rel-preconnect) — Chrome documentation on evaluating preconnect use.
