<!-- layout: title -->
# Improve the page
## Images, JavaScript, and delivery

**Web Performance Optimization · Module 2**

Measure first. Make one focused change. Validate the result.

???
This lesson is about connecting a performance symptom to the resource or work causing it. We will examine practical improvements and how to check that they help without creating new problems.

---

<!-- layout: statement -->
# Follow the work to the outcome

```mermaid
flowchart LR
  A[HTML response] --> B[Discover resources]
  B --> C[Transfer image and fonts]
  B --> D[Transfer JavaScript]
  C --> E[Decode and render]
  D --> F[Parse and execute]
  F --> G[Enable interactions]
  E --> H[Visible page]
  G --> I[Responsive page]


- The **critical path** determines when an important outcome is available.
- Network tools show requests; performance recordings show rendering and main-thread work.
- Field data can help check whether results hold for real users.

???
A resource can cost time during discovery, transfer, decoding, parsing, or execution. Start with evidence from the stage connected to the slow outcome, and treat one local run as diagnostic rather than universal.
```

---

<!-- layout: statement -->
# Images: match the asset to the page

- Choose format and dimensions for the content and rendered size.
- Offer responsive candidates when layouts need different image sizes.
- Check whether the LCP image is discoverable early in the initial document.
- Consider a preload or priority hint only when evidence supports it.
- Verify the selected candidate, request timing, and visual result.

???
A large original is not automatically the right choice for every viewport. For a late LCP image, investigate how the browser discovers it before adding a hint that might fetch the wrong candidate or compete for bandwidth.

---

<!-- layout: statement -->
# Fonts and resource hints

| Technique | Intended role | Check after changing |
|---|---|---|
| Font subset and format | Reduce font delivery cost while covering needed characters | Language coverage and layout shifts |
| `font-display` | Choose text behavior while a web font loads | Fallback visibility and later replacement |
| `preconnect` | Prepare a connection to a likely-needed origin | Whether that origin is important and used soon |
| `preload` | Request a specific critical resource earlier | Whether the intended request starts earlier |
| `prefetch` | Speculatively fetch a possible later-navigation resource | Whether it competes with current-page work |

???
Fonts affect both network cost and how text appears while loading, so check coverage and layout as well as timing. Resource hints are requests for browser behavior, not guarantees of faster rendering; verify their effect in a trace.

---

<!-- layout: statement -->
# Inspect resource timing in the browser

Run in DevTools Console after the page has loaded:

```javascript
const rows = performance.getEntriesByType('resource').map((entry) => ({
  resource: new URL(entry.name).pathname,
  type: entry.initiatorType,
  transferBytes: entry.transferSize,
  encodedBytes: entry.encodedBodySize,
  durationMs: Math.round(entry.duration),
}));

console.table(rows);


Use the Network panel and response headers to confirm what the browser received.

???
This snippet is a quick way to compare resource timing and size fields on the page you are investigating. Cross-origin timing restrictions can hide details, and a zero transfer size alone does not prove why a resource was served that way.
```

---

<!-- layout: statement -->
# Reduce JavaScript cost with intent

- Compressed transfer size is only part of the cost: parsing and execution use the main thread.
- Find code not needed for the initial useful view; remove unused dependencies where possible.
- Split around meaningful routes or user journeys, not into arbitrary tiny chunks.
- Defer a feature until the action that needs it:

```javascript
async function openHelpPanel() {
  const { renderHelpPanel } = await import('./help-panel.js');
  renderHelpPanel();
}


- Verify the built chunk and the feature’s first-use behavior; plan for request failure.

???
A dynamic import can keep a feature out of the initial work, assuming the build system emits a loadable chunk. It also adds a request when the feature is first used, so measure both the first view and that interaction.
```

---

<!-- layout: statement -->
# Cache and deliver safely

- **Fingerprint static assets:** content changes produce a new URL, making long-lived caching practical.
- **HTML:** use a shorter freshness period or revalidation so it can point to the current asset versions.
- **Personalized responses:** do not share-cache unless you have confirmed that doing so is safe.
- **CDN:** check cache keys, variations, misses, stale content, and deployment or rollback behavior.
- **Compression:** inspect real response headers and representations; configuration alone is not proof.

???
Caching and CDN behavior are part of release and privacy design, not just a performance header change. Check that reusable responses are safe to share and that updated HTML can lead clients to the correct asset versions.

---

<!-- layout: statement -->
# Worked example: investigate a slow product page

1. **Baseline:** record viewport, network setting, LCP element, request timing, and main-thread work.
2. **Inspect:** compare the hero candidate with rendered dimensions; review font requests and initial JavaScript.
3. **Change one thing:** for example, improve image discovery or defer a help panel that is not needed for the first view.
4. **Check delivery:** inspect headers and test repeat visits separately from cold visits.
5. **Compare:** repeat equivalent runs; record improvements and regressions, including first-use interaction behavior.

???
Repeat the baseline because a single trace may not be stable. Keep cold and repeat visits distinct, then check representative devices and field data where available before making a broad claim.

---

<!-- layout: statement -->
# Watch the trade-offs

| Change | Possible benefit | What could get worse? |
|---|---|---|
| Split JavaScript | Less initial work | A later interaction waits for a chunk request |
| Load a custom font | Intended typography | Extra bytes or layout changes on replacement |
| Preload an image | Earlier critical request | Bandwidth competition if the candidate is wrong |
| Extend cache freshness | Fewer repeat transfers | Stale or inconsistent release content |

**Avoid:** preloading everything, using one image size everywhere, splitting into tiny chunks, treating compressed JavaScript size as total cost, or comparing unlike runs.

???
Each technique can move cost to another stage or user journey. Measure the target outcome and nearby outcomes so an LCP improvement does not hide a slower interaction, more layout shift, or larger initial payload.

---

<!-- layout: recap -->
# Practise: diagnose, change, compare

- Record the LCP element, image candidate, font requests, initial JavaScript, and cache headers.
- Make **one** evidence-based change and repeat the same test conditions.
- Write down what improved, what stayed the same, what regressed, and what you would test next.

**Measure first · change one thing · validate with comparable evidence**

???
Use a page you can inspect and choose a bottleneck supported by evidence. Repeat the measurement under comparable conditions, then decide what additional test would increase your confidence in the result.
