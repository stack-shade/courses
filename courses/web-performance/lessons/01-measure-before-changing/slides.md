<!-- layout: title -->
# Measure Before Changing
## Build a baseline. Follow the evidence. Test one hypothesis.

**Web Performance Optimization · Module 1 · Lesson 1**

???
Start with a user-visible problem, not a fashionable optimization. The goal is to collect evidence that helps you choose and evaluate a relevant change.

---

<!-- layout: statement -->
# Lesson slide 2
## Start with the user journey

- Ask what feels slow, unresponsive, or visually unstable.
- Choose the moments that matter: primary content, interaction, or layout stability.
- Set performance budgets to protect those moments—not to meet a universal number.
- Pair asset guardrails with user-facing measures; bytes alone do not predict experience.

???
A reading page, checkout, and interactive editor have different performance risks. Budgets should reflect the product, audience, and journey, and should be reviewed as those needs change.

---

<!-- layout: statement -->
# Lesson slide 3
## Two kinds of evidence

| Field data | Lab data |
|---|---|
| What real users experience | What may be causing an issue |
| RUM or eligible Chrome UX Report data | Controlled runs, browser traces, and diagnostics |
| Reflects varied devices and conditions | Repeatable, but may not represent every user |

**Core Web Vitals: good guidance at the 75th percentile**

- **LCP:** ≤ 2.5 s · largest visible content renders
- **INP:** ≤ 200 ms · responsiveness across interactions
- **CLS:** ≤ 0.1 · unexpected visual movement

???
Field results and lab results answer different questions, so use them together when possible. A lab script cannot represent every user interaction, and its responsiveness result is not a substitute for field INP.

---

<!-- layout: statement -->
# Lesson slide 4
## A repeatable investigation loop

```mermaid
flowchart LR
    A[User journey and question] --> B[Record test conditions]
    B --> C[Collect field and lab evidence]
    C --> D[Inspect the waterfall and trace]
    D --> E[Form a testable hypothesis]
    E --> F[Change one relevant thing]
    F --> G[Repeat comparable measurements]
    G --> H{Evidence of improvement?}
    H -->|Yes| I[Keep and monitor]
    H -->|No| E


???
A measurement needs context: route, build, browser, viewport, cache state, and network or device settings. Comparing runs without that context can make a different test look like an improvement.
```

---

<!-- layout: statement -->
# Lesson slide 5
## Read the waterfall as a sequence

- Check when requests start and finish, what initiated them, and how they depend on one another.
- The browser parses HTML, discovers resources, processes CSS, then styles, lays out, and paints content.
- CSS can be render-blocking; JavaScript can affect parsing, change the DOM, or use main-thread time.
- A long bar or large file is a clue—not proof of the cause.

???
Look at request timing alongside the page’s visible state and a performance trace. A script can download quickly yet still use substantial main-thread time, and an image’s size alone does not reveal when the browser discovered it.

---

<!-- layout: statement -->
# Lesson slide 6
## Worked example: a late product image

**Hypothetical observations**

- The main image is a CSS background requested after its stylesheet.
- A script runs during a period when the page feels unresponsive.
- A promotional panel appears without reserved space.

**Separate the hypotheses:** image discovery may delay primary content; script work may affect responsiveness; missing space may cause a shift.

???
These observations suggest separate questions, not a single proven cause. Test one symptom at a time so the result can show which change affected which part of the experience.

---

<!-- layout: statement -->
# Lesson slide 7
## Capture a lab report

```bash
mkdir -p reports && npx --yes lighthouse https://web.dev/ --output=json --output-path=./reports/web-dev-baseline.json


Use your own staging URL for an investigation. Keep the build and run conditions consistent when you compare later results.

???
This command requires Node.js and an environment where Lighthouse can run a browser. The JSON report is written to the reports directory, and its values depend on the run and environment.
```

---

<!-- layout: statement -->
# Lesson slide 8
## Make comparisons you can trust

**Hold constant:** route · build · browser · viewport · cache state · test settings

**Remember:**

- Cold-cache and warm-cache visits can behave differently; label the state and compare like with like.
- Lab runs are controlled but do not represent every user; field data reflects real variation but may be sparse or delayed.
- Keep repeated results; do not cherry-pick the best run.
- A better score does not automatically mean every interaction or the overall experience improved.

???
Document the run procedure and compare a consistent summary of repeated observations. For field data, consider the assessment percentile and whether a change affects a particular group of users.

---

<!-- layout: statement -->
# Lesson slide 9
## Avoid these traps—and practise

- Changing code before saving a baseline.
- Treating a lab score as field truth, or the load event as page-ready.
- Blaming the largest resource by size alone.
- Optimizing one metric while ignoring other user-visible problems.

**Practice:** choose an accessible route, record its conditions, inspect its waterfall, and write one hypothesis with evidence that would support or weaken it. Save the baseline; do not change the page yet.

???
A useful hypothesis links an observation to a possible cause and names what evidence could disprove it. This makes the next change focused and the later comparison reproducible.

---

<!-- layout: recap -->
# Lesson slide 10
## Measure before changing

1. Start with a user journey and a question.
2. Record conditions and preserve a baseline.
3. Use field data for user experience and lab tools to investigate causes.
4. Read timing and dependencies; form a testable hypothesis.
5. Change one relevant thing and measure again under comparable conditions.

???
Performance work is a loop, not a one-time score chase. Keep the evidence with the test conditions so you can explain whether the experience improved and why.
