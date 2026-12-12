<!-- layout: title -->
# Production Engineering
## Compatibility, observability, and safe releases

**Backend Engineering & REST APIs · Lesson 4**

Make APIs safer to change and easier to operate.

???
A deployed API is a contract with clients that may not be under your control. This lesson connects compatibility, testing, observability, and release practices into one operational approach.

---

<!-- layout: statement -->
# Production readiness is a loop

```mermaid
flowchart LR
    C[Define API contract] --> T[Test HTTP behavior]
    T --> R[Release a change]
    R --> O[Observe real requests]
    O --> C


- Each stage makes assumptions visible and informs the next.
- Tests reduce risk before release; telemetry helps investigate real traffic.

???
A unit test can verify a function, but it cannot alone prove the server returns the expected status, headers, and JSON shape. Tests and telemetry provide evidence, not a guarantee that every production condition has been covered.
```

---

<!-- layout: statement -->
# Evolve contracts deliberately

- Choose a versioning strategy, such as `/v1/widgets`, and document it.
- Potentially breaking: remove a field, change its meaning or type, or require formerly optional input.
- Prefer additive evolution when practical: return `name` and `displayName` during migration.
- Retire old behavior only after checking usage and publishing a migration plan.

???
Compatibility depends on what existing clients rely on, not just on whether a change looks additive. Some clients reject unknown fields, so verify changes against documented expectations and actual consumers.

---

<!-- layout: statement -->
# Three signals, different questions

| Signal | First question | Useful data | Watch out for |
|---|---|---|---|
| Logs | What happened? | Request ID, route, status, error category | Secrets or personal data |
| Metrics | How often or how long? | Route template, method, status class | High-cardinality labels |
| Traces | Where was time spent across services? | Trace context, service, span | Not every request may be sampled |

Use bounded route templates such as `/v1/widgets/:id`; keep per-request IDs in logs or traces.

???
Structured logs preserve fields for investigation, metrics reveal aggregate patterns, and traces connect work across services. Avoid logging secrets and avoid labels such as user IDs or request IDs that can create unbounded metric series.

---

<!-- layout: statement -->
# Test the HTTP contract

- Send requests to a running test server, as clients do.
- Assert status, headers, and response body—not only internal function results.
- Cover representative success and failure behavior.
- Keep test data independent and predictable.

**Example checks:** collection response · consistent `404` error · `405` with `Allow: GET`

???
Integration tests catch assembled HTTP behavior such as route matching, serialization, and headers. Unit tests still matter for business rules, but neither type proves database correctness, load capacity, or every production condition.

---

<!-- layout: statement -->
# Release with a recovery path

1. Check ownership, configuration, tests, and change-specific risks.
2. Deploy to staging and verify health and API behavior.
3. Roll out gradually where supported; inspect errors and latency.
4. Continue, pause, mitigate, or roll back based on observed impact.

**Liveness:** can the process continue?  **Readiness:** should it receive traffic?

???
A liveness failure should not automatically mean a dependency is unhealthy; restarting a process repeatedly may worsen an outage. Plan recovery before release because data migrations and external side effects may make a code rollback insufficient.

---

<!-- layout: statement -->
# Worked example: run and verify

Assumptions: the lesson’s local Node.js service uses in-memory sample data and listens on `127.0.0.1:3000`.

```bash
node app.js


In another terminal:

sh
curl -s http://127.0.0.1:3000/v1/widgets
curl -s http://127.0.0.1:3000/metrics
node --test


The example returns a request ID, logs a structured request event, and counts requests using bounded route labels. Its HTTP tests check response shape, status, and the `Allow` header.

???
Start the server in one terminal, then run the requests and test command in another. The in-memory metrics reset on restart; the example demonstrates useful patterns but is not a production storage, authentication, or monitoring design.
```

---

<!-- layout: statement -->
# Trade-offs and failure modes

| Choice or mistake | Risk | Better practice |
|---|---|---|
| New version for every edit | Unnecessary parallel contracts | Version when an incompatible path is needed |
| Full URLs as metric labels | Unbounded time series | Use route templates |
| Log everything | Exposes sensitive data | Minimize, sanitize, and control access |
| Trust a green test suite alone | Production may differ | Pair checks with rollout observations |
| Release without recovery planning | Slow or unsafe incident response | Decide how to pause, mitigate, or fix forward |

???
Versioning and telemetry both bring operational costs: old versions need support, and more telemetry needs storage and access controls. Choose based on client needs and service context, and make the costs visible before a change ships.

---

<!-- layout: statement -->
# Practise the production loop

- Add `displayName` while retaining `name`; test both fields and propose a retirement condition.
- Test an unsupported method on `/v1/widgets/w-1` and check `Allow: GET`.
- Count unmatched routes without using raw paths as metric labels.
- Plan a `/v2/widgets` rollout: tests, documentation, adoption signals, and retirement decision.

???
These exercises turn the lesson’s ideas into concrete checks and decisions. For the logging exercise, identify sensitive fields to exclude and explain how a request ID and route-level signals can still help investigate a failure.

---

<!-- layout: recap -->
# Make change safer to deliver

- Define compatibility expectations and evolve contracts deliberately.
- Use structured logs, bounded metrics, and traces for different needs.
- Test the public HTTP behavior clients experience.
- Roll out carefully, watch user-impact signals, and prepare recovery.

**Production engineering is a continuous loop—not a final checklist.**

???
Start with the client contract, verify it through HTTP tests, and observe what real requests do. A staged release and a recovery plan make change safer, while client needs and deployment conditions still require engineering judgment.
