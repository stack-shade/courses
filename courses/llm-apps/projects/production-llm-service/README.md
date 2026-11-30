---
title: "Ship a production LLM service"
slug: "production-llm-service"
level: "capstone"
afterLesson: "30-shipping-an-llm-feature"
summary: "Ship a deployed LLM feature with a gateway, guardrails, tracing, cost limits, an eval suite in CI, online evals and a written launch review."
estimatedHours: 24
status: "review"
---

## Brief

The capstone asks one question: could real users depend on what you built? A demo answers a question once, on your laptop, while you watch. A production service answers thousands of questions from strangers, some of whom try to break it, while you sleep. It has to stay within a budget, recover when a provider fails, refuse what it should refuse, and tell you when quality slips.

In this project you take one LLM feature all the way to production. You deploy it as a service that anyone with the link can use. Around the model you build the parts that make it safe to leave running: a gateway, guardrails, tracing, cost limits, an eval suite that runs in CI on every change, online evals on live traffic, and a launch review document that a skeptical reviewer would sign off.

Choose the feature:

- **Extend an earlier project.** Turn the CLI assistant, the RAG documentation assistant or the tool-using agent into a hosted service. This is the recommended path, because your eval sets already exist.
- **Build a new feature of similar size.** For example: a support reply drafter over a public FAQ, a meeting notes summariser, or a natural-language search over a public dataset. It must take free-text input from users, which is what makes guardrails necessary.

You may use any provider's API or a local runtime. You may also mix them: a hosted model as primary with a self-hosted model as fallback, or the other way round. All prices in this project are hypothetical; set your own in configuration.

Read first: [Streaming and UX](../../lessons/21-streaming-and-ux/index.md), [Caching, rate limits and fallbacks](../../lessons/22-caching-rate-limits-and-fallbacks/index.md), [Prompt injection and security](../../lessons/23-prompt-injection-and-security/index.md), [Guardrails, safety and privacy](../../lessons/24-guardrails-safety-and-privacy/index.md), [Observability and feedback](../../lessons/25-observability-and-feedback/index.md) and [Shipping an LLM feature](../../lessons/30-shipping-an-llm-feature/index.md). The [LLM gateway case study](../../case-studies/12-llm-gateway/index.md) shows a full gateway design.

### Architecture

Every request passes through the same chain. Each box is a component you own, behind an interface, so you can change a provider, a guardrail or a tracing backend without touching the rest.

```mermaid
flowchart LR
    U["User"] --> API["API and auth"]
    API --> IG["Input guardrails"]
    IG --> APP["Feature logic"]
    APP --> GW["Model gateway"]
    GW --> P1["Primary model"]
    GW --> P2["Fallback model"]
    GW --> BUD["Budget and rate limits"]
    APP --> OG["Output guardrails"]
    OG --> U
    API --> TR["Tracing and metrics"]
    TR --> OE["Online evals"]
```

The release path is just as important as the request path:

```mermaid
flowchart LR
    PR["Change: code, prompt or model"] --> CI["CI: tests and eval suite"]
    CI -->|"pass"| ST["Staging deploy"]
    CI -->|"fail"| X["Blocked"]
    ST --> CA["Canary to a share of users"]
    CA --> FULL["Full rollout"]
    CA -->|"metrics regress"| RB["Rollback"]
```

## Requirements

Deployed service:

- An HTTP API and a minimal web UI, deployed on any host: a container platform, a virtual machine or a serverless platform. It must be reachable at a public URL for the review. Responses stream to the browser.
- Authentication (accounts, magic links or per-reviewer API keys) so that every request belongs to a user. No anonymous access to the model.
- Configuration and secrets come from the environment or a secret store, never from the repository. A health check endpoint reports whether the primary and fallback models are reachable.
- One-command deploy and one-command rollback to the previous version. Prompts and model settings are versioned with the code.

Gateway and reliability:

- All model calls go through one gateway module: timeouts, retries only for safe errors with backoff and jitter, a fallback model when the primary fails or times out, and a circuit breaker so a failing provider is skipped for a while.
- At least one cache: prompt caching where your provider supports it, an exact-match response cache, or both. Report the hit rate.
- When both models fail, the user sees a clear message, not a blank screen or a stack trace.

Guardrails:

- **Input:** maximum input length, a check for prompt injection (rules, a classifier or a model grader), and personal data detection with redaction before text is logged.
- **Output:** schema or format validation where the output is structured, a policy check for content your feature must never produce, and a check that citations or tool results are real where they apply.
- Every guardrail decision (pass, block, redact) is recorded in the trace with the rule that fired. Measure the false positive rate of each blocking guardrail on at least 30 legitimate inputs.

Tracing and monitoring:

- One trace per request, with spans for guardrails, retrieval or tools if any, every model call (model, prompt version, input and output tokens, latency, time to first token, cost, fallback used) and the response. Use OpenTelemetry or any tracing tool. Redact personal data before export.
- A dashboard (any tool) with: requests, error rate, p50 and p95 latency, time to first token, cost per request and per day, cache hit rate, guardrail block rate and online eval score.
- At least 3 alerts with written thresholds, for example: error rate above 5% for 10 minutes, daily spend above 80% of budget, online eval score below the launch baseline.

Cost limits:

- Per-user limits: requests per minute and tokens or cost per day. Over the limit, the API returns HTTP 429 with a clear message.
- A global daily budget and a hard monthly cap. At 80% of the daily budget an alert fires; at 100% the service degrades in a planned way (for example, it switches to the smaller model or turns off the feature) rather than failing at random.
- A kill switch that turns the LLM feature off without a deploy.
- A written cost model: expected requests per day, tokens per request and monthly cost under your hypothetical prices, for example $0.40 per million input tokens and $1.60 per million output tokens for a small, fast model (hypothetical). Compare it with the measured cost per request from your traces.

Evals:

- **Eval suite in CI.** At least 60 cases across three sets: quality (the feature does its job), safety (injection, harmful requests and personal data cases the guardrails must catch) and regression (every bug you fixed). CI runs the suite on every change to code, prompts or model settings, and blocks the merge when a score drops below its threshold or a case tagged `critical` fails. Put the CI configuration in the repository.
- **Online evals.** Automatically grade a sample of live traffic (for example, 5% of requests, with personal data redacted) with code checks and a model grader. Show the score on the dashboard. Collect user feedback (thumbs up or down with an optional comment).
- **Feedback loop.** Turn at least 5 real failures from online evals or feedback into new CI eval cases before the final review.

Launch review document:

- A written launch review of 4 to 8 pages that a reviewer reads before approving the launch. Use these headings:
  1. Feature, users and what success looks like, with measurable targets.
  2. Architecture and data flow, with a diagram and trust boundaries.
  3. Eval results: offline scores, thresholds, and how they were chosen.
  4. Safety and security: threat model, guardrails, red-team results and false positive rates.
  5. Privacy: what personal data is collected, logged and retained, and for how long.
  6. Reliability: SLOs, fallback behaviour, load test results and known limits.
  7. Cost: cost model, measured cost per request, budgets and what happens when they are hit.
  8. Rollout plan: stages, success metrics for each stage, and rollback triggers.
  9. Risks and open questions, with owners.
- A sign-off section where a reviewer records approve, approve with conditions or reject, and the reasons.

## Milestones

1. **Scope and design (2 h).** Pick the feature. Write the first draft of launch review sections 1 and 2: users, targets, architecture and trust boundaries. Write the cost model.
2. **Service skeleton and deploy (4 h).** Build the API, auth, streaming UI and health check. Deploy it to a public URL with one-command deploy and rollback. Move all secrets to the environment.
3. **Gateway and cost limits (4 h).** Route model calls through the gateway with timeouts, retries, fallback, circuit breaker and cache. Add per-user rate limits, daily and monthly budgets, the degrade path and the kill switch. Test each limit by hitting it on purpose.
4. **Guardrails (4 h).** Add input and output guardrails and personal data redaction. Build the safety eval set and measure block rates and false positive rates.
5. **Tracing, dashboard and alerts (3 h).** Instrument every step, build the dashboard and set the 3 alerts. Trigger each alert once in staging to prove it works.
6. **Eval suite in CI and online evals (4 h).** Assemble the 60 or more cases, wire them into CI with thresholds, and show one change blocked by the gate. Turn on online evals and feedback collection, and convert 5 real failures into CI cases.
7. **Launch review (3 h).** Run a small load test and record latency, error rate and cost. Finish the launch review document. Hold a 30-minute review with one or two reviewers, record their questions and decision, and fix what they find.

## Deliverables

- The public URL of the deployed service and reviewer credentials, kept live until grading finishes.
- The repository: service code, gateway, guardrails, eval suite, CI configuration, deploy and rollback scripts, and a README that explains how to run it locally and how to switch model provider or runtime.
- A CI run that shows the eval gate blocking a bad change, and one that shows it passing a good one.
- Screenshots or an export of the dashboard and alert definitions, and three example traces: a normal request, a request blocked by a guardrail and a request served by the fallback model.
- The launch review document with the reviewer's sign-off and your changes after the review.
- A 5-minute demo video or a live demo that shows normal use, a blocked injection attempt, a budget limit being hit and a fallback.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Deployed service | 10% | Public, authenticated, streaming; one-command deploy and rollback; secrets outside the repo | Deployed, but deploy or rollback is manual | Runs only locally |
| Gateway and reliability | 10% | Timeouts, safe retries, fallback, circuit breaker and cache all shown working | Fallback or retries missing | Direct provider calls with no error handling |
| Guardrails and security | 15% | Input and output guardrails with measured block and false positive rates; redaction before logging; threat model matches controls | Guardrails present but not measured | No guardrails, or personal data in logs |
| Tracing and monitoring | 15% | Full traces with cost and tokens per span; dashboard; 3 alerts each proven to fire | Traces or dashboard partial; alerts untested | No tracing |
| Cost limits | 10% | Per-user and global limits, planned degrade path, kill switch; cost model checked against measured cost | Limits exist but degrade path or kill switch missing | No limits |
| Eval suite in CI | 20% | 60 or more cases over quality, safety and regression; CI blocks a real regression; thresholds justified | Suite runs in CI but does not block, or covers only quality | Evals run by hand or missing |
| Online evals and feedback loop | 10% | Sampled live grading on the dashboard; feedback collected; 5 real failures turned into CI cases | Online evals or feedback, not both | Neither |
| Launch review | 10% | All nine sections with real numbers; review held; decision and follow-up changes recorded | Document complete but no review held | Missing or generic |

## Stretch goals

- Add a canary rollout: send a share of traffic to a new prompt or model version, compare online eval scores and latency, and promote or roll back based on written rules.
- Run a red-team session with someone who did not build the service, and turn every successful attack into a CI safety case.
- Serve the fallback model yourself with a local or self-hosted runtime and compare its cost per request at your measured traffic with the hosted primary.
- Add data retention jobs that delete traces and logs older than the period your launch review promises.

## Hints

- Deploy on the first day, even if it only returns "hello". Every later milestone is easier when the deploy path already works.
- Set the budget limits low while you build. A bug in a retry loop should cost you a few cents, not your monthly budget.
- Choose CI thresholds from your own score variance. Run the suite 3 times on an unchanged system, see how much the score moves, and set the gate just outside that range.
- Redact before you log, not after. Once personal data reaches a log or a trace backend, removing it is much harder.
- Write the launch review as you go. Most of its numbers come from milestones 3 to 6, and writing them down while they are fresh takes minutes; reconstructing them later takes hours.
- A reviewer will ask "what happens when the provider is down?" and "what happens when someone pastes a hostile document?" Have a trace ready for each.
