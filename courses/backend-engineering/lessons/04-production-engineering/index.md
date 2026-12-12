---
title: "Production Engineering: Compatibility, Observability, and Safe Releases"
slug: "04-production-engineering"
number: 4
module: "production-engineering"
summary: "Make a REST API safer to change and easier to operate with compatibility rules, observability, integration tests, and a measured release process."
objectives:
  - "Choose a versioning strategy and identify breaking API changes."
  - "Use logs, metrics, and traces to investigate production requests."
  - "Test an API through its HTTP contract, not only its internal functions."
  - "Plan a release with health checks, rollout checks, and a rollback path."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "HTTP Semantics, RFC 9110"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "HTTP Problem Details, RFC 9457"
    url: "https://www.rfc-editor.org/rfc/rfc9457"
  - title: "OWASP REST Security Cheat Sheet"
    url: "https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html"
---


## Why this matters

A mobile app has been using `GET /v1/widgets` for months. The backend team changes a response field from `name` to `displayName` because the new name is clearer. Their own tests pass, and the updated frontend works. But an older app still expects `name`. Its users now see blank labels, and the team has no reliable way to tell which clients are affected.

This is a production engineering problem, not just a coding problem. A deployed API is a contract with clients the team may not control. Changes must preserve that contract or make the change deliberately visible. When something does go wrong, engineers also need evidence: which route failed, when it failed, and how one request moved through the service.

This lesson builds a practical approach around four activities: manage compatibility, observe requests, test the public HTTP interface, and release changes with a way to detect and reverse trouble. The example is intentionally small. The same habits apply to a service with many routes, a database, and multiple deployment stages.

## Mental model

Treat production readiness as a loop, not a final checklist:

1. **Define the contract.** Describe routes, inputs, outputs, errors, and compatibility expectations.
2. **Verify the contract.** Test requests and responses at the HTTP boundary.
3. **Observe real behavior.** Record useful events and measurements without exposing sensitive data.
4. **Change and release carefully.** Make compatible changes where possible; isolate incompatible changes and monitor the rollout.

A unit test can prove a function transforms one value into another. It cannot, by itself, prove that the server returns the right status code, JSON shape, and headers. An integration test exercises more of that public path. Production telemetry then shows what happened with real traffic, which test data cannot fully reproduce.

```mermaid
flowchart LR
    C[Define API contract] --> T[Test HTTP behavior]
    T --> R[Release a change]
    R --> O[Observe real requests]
    O --> C
```

The loop is useful because each stage informs the next. If logs show clients still using an old field, that is evidence for a slower retirement. If a contract test fails after a code change, the team can stop before release. Neither tests nor telemetry make an API automatically safe: they make assumptions visible and failures easier to detect.

## Versioning without breaking clients

Versioning communicates that a client may need to adapt to a changed contract. A common beginner-friendly scheme places a major version in the path, such as `/v1/widgets` and `/v2/widgets`. Other designs use a versioned media type or a request header. There is no single versioning mechanism mandated for every REST API. Choose one, document it, and apply it consistently.

A version label does not make every change safe. Compatibility depends on what existing clients rely on. Removing a field, changing its meaning or type, requiring a formerly optional input, or changing an error into a success can break a client. Adding a response field is often compatible, but not guaranteed: a client that rejects unknown fields may fail. Treat compatibility as a property to verify against actual consumers and documented rules, not as a slogan.

Prefer additive evolution when it meets the need. For example, add `displayName` while continuing to return `name`; document which field is preferred and set a retirement plan before removing the old field. If two client groups truly need incompatible contracts, expose a new version and give consumers a migration path. A new version also creates operational work: both versions may need tests, documentation, monitoring, and support for some period.

```mermaid
flowchart TD
    N[Propose contract change] --> B{Breaks documented client contract?}
    B -- No --> A[Add or clarify behavior]
    B -- Yes --> V[Create a migration or new API version]
    A --> T[Test old and new client expectations]
    V --> T
    T --> D[Document, release, and monitor]
```

Before removing an old version, find out whether it is still used. Route-level counts can show traffic, but counts alone may not identify a client safely. Use an authenticated client identity or a deliberate client-version signal if you need that distinction; do not infer it from arbitrary user-agent strings. Publish the retirement date and migration instructions, and consider the needs of clients that cannot update immediately.

```json
{
  "type": "stackshade-animation",
  "frames": [
    {
      "title": "Existing contract",
      "text": "A client requests /v1/widgets and reads the name field."
    },
    {
      "title": "Additive change",
      "text": "The server returns both name and displayName while clients migrate."
    },
    {
      "title": "Retirement decision",
      "text": "Remove name only after the documented compatibility and usage checks."
    }
  ]
}
```

## Observe requests with logs, metrics, and traces

These tools answer related but different questions:

| Signal | Best first question | Useful attributes | Common risk |
|---|---|---|---|
| Logs | What happened in this event? | Request ID, route, status, error category | Recording secrets or personal data |
| Metrics | How often, how many, or how long? | Route template, method, status class | Creating a separate series for every user or URL |
| Traces | Where did this request spend time across services? | Trace and span context, service name | Assuming a trace exists for every request |

A structured log is a record with fields, rather than a sentence that must be parsed later. A request ID lets support staff connect a response to a server-side event. A metric can show whether errors are increasing across a service. A distributed trace can connect work across services when trace context is propagated. OpenTelemetry provides APIs and conventions for producing and exporting telemetry; it does not decide which data your organization should retain or which backend to use.

Keep metric labels low-cardinality. A route template such as `/v1/widgets/:id` is usually safer than using each full URL as a label. A user ID or request ID in a metric label can create an unbounded number of time series. Put per-request identifiers in logs or traces instead, and apply access controls and retention rules to those systems too.

Do not log passwords, access tokens, full payment details, or request bodies by default. Even an error message may contain user input. Decide what is allowed, minimize collection, and sanitize values that may contain newlines or other misleading content. A request ID is correlation data, not authorization: knowing it must not grant access to a resource.

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant Metrics
    participant LogStore
    Client->>API: Request with trace context
    API->>Metrics: Increment route and status counter
    API->>LogStore: Write structured request event
    API-->>Client: Response with request ID
```

## Verify the HTTP contract

Integration tests should exercise the service through the interface clients use. Send an HTTP request to a running test server and assert the status, headers, and response body. This catches errors that isolated function tests may miss, such as incorrect route matching or a response that is valid JSON but has the wrong shape.

Contract tests need clear ownership. A service-level integration test checks the service’s published behavior. A consumer-driven contract test records expectations from a particular consumer and verifies that the provider still satisfies them. Neither replaces all other tests. Unit tests remain useful for business rules, while integration tests verify the assembled HTTP behavior. Include representative success and failure cases, and make the expected behavior explicit.

Keep test data independent and predictable. Tests should not rely on a shared production database or on execution order. If testing pagination, include empty results, boundaries, and invalid cursors. If testing authorization, verify both allowed and denied requests. For this lesson’s read-only example, tests check a collection response, a missing resource, and an unsupported method. They do not prove database correctness, load capacity, or authentication behavior.

## Ship changes as an operational process

A release is more than merging code. Before deploying, check that the change has an owner, configuration is available, tests pass, and the team knows how to recognize failure. In a production service, secrets belong in an appropriate secrets system, not source code or a sample command. Database changes need special care: a migration that removes a column may break an older application instance still running during a rolling deployment.

Separate health checks by purpose. A liveness check should help determine whether a process can continue running; a readiness check should indicate whether it should receive traffic. Their exact behavior depends on the platform and service design. Do not report a dependency failure as a liveness failure without considering whether restarting the process will help; repeated restarts can make an outage worse.

Use a rollout strategy your platform supports, such as a canary or staged deployment, and inspect relevant error rates and latency as traffic shifts. Define a rollback or mitigation before release. A rollback is not always a simple code reversal: data migrations and external side effects may not be reversible. In those cases, plan a forward fix or a compatible transition.

```mermaid
flowchart LR
    CI[Tests and contract checks] --> Stage[Deploy to staging]
    Stage --> Check[Verify health and API behavior]
    Check --> Rollout[Release to a portion of traffic]
    Rollout --> Monitor[Inspect errors, latency, and logs]
    Monitor -->|Healthy| Complete[Continue rollout]
    Monitor -->|Degraded| Stop[Pause, mitigate, or roll back]
```

## Worked example

Assumptions: this is a teaching service using Node.js 20 or newer, one process, in-memory sample data, and read-only routes. It is not a production storage or authentication design. Run the example locally; do not expose it publicly. The process keeps metrics in memory, so restarting it resets the counters.

Create `app.js`:

```js
const http = require('node:http');
const { randomUUID } = require('node:crypto');

function createServer() {
  const widgets = new Map([
    ['w-1', { id: 'w-1', name: 'Desk lamp' }]
  ]);
  const counts = new Map();

  function record(method, route, status) {
    const key = `${method}|${route}|${status}`;
    counts.set(key, (counts.get(key) || 0) + 1);
  }

  function metricsText() {
    const lines = ['# TYPE http_requests_total counter'];
    for (const [key, value] of counts) {
      const [method, route, status] = key.split('|');
      lines.push(
        `http_requests_total{method="${method}",route="${route}",status="${status}"} ${value}`
      );
    }
    return `${lines.join('\n')}\n`;
  }

  return http.createServer((req, res) => {
    const requestId = randomUUID();
    const url = new URL(req.url, 'http://localhost');
    let route = 'unmatched';

    function respond(status, body, contentType = 'application/json; charset=utf-8') {
      if (url.pathname !== '/metrics') record(req.method, route, status);
      res.writeHead(status, {
        'content-type': contentType,
        'x-request-id': requestId
      });
      res.end(contentType.startsWith('application/json')
        ? JSON.stringify(body)
        : body);
      console.log(JSON.stringify({
        event: 'http.request',
        requestId,
        method: req.method,
        route,
        status
      }));
    }

    if (url.pathname === '/metrics' && req.method === 'GET') {
      route = '/metrics';
      return respond(200, metricsText(), 'text/plain; charset=utf-8');
    }

    if (url.pathname === '/v1/widgets') {
      route = '/v1/widgets';
      if (req.method !== 'GET') {
        res.setHeader('allow', 'GET');
        return respond(405, { error: { code: 'method_not_allowed' } });
      }
      return respond(200, { data: [...widgets.values()] });
    }

    const match = url.pathname.match(/^\\/v1\\/widgets\\/([^/]+)$/);
    if (match) {
      route = '/v1/widgets/:id';
      if (req.method !== 'GET') {
        res.setHeader('allow', 'GET');
        return respond(405, { error: { code: 'method_not_allowed' } });
      }
      const widget = widgets.get(match[1]);
      if (!widget) {
        return respond(404, { error: { code: 'not_found' } });
      }
      return respond(200, { data: widget });
    }

    return respond(404, { error: { code: 'not_found' } });
  });
}

if (require.main === module) {
  const server = createServer();
  server.listen(3000, '127.0.0.1', () => {
    console.log('Listening on http://127.0.0.1:3000');
  });
}

module.exports = { createServer };
```

The route label is a template for an item route, not the item’s ID. That keeps metrics bounded as the number of widgets grows. The server generates a request ID for each response and writes one JSON log event. The example deliberately avoids logging query parameters, headers, or request bodies.

Start the server in one terminal and call it from another:

```sh
node app.js
curl -s http://127.0.0.1:3000/v1/widgets
```

Expected response:

```json
{"data":[{"id":"w-1","name":"Desk lamp"}]}
```

Now request the metrics endpoint:

```sh
curl -s http://127.0.0.1:3000/metrics
```

After the collection request, the output includes:

```text
# TYPE http_requests_total counter
http_requests_total{method="GET",route="/v1/widgets",status="200"} 1
```

The counter changes when matching requests are made. A scrape endpoint does not itself provide durable storage, dashboards, alerts, or distributed tracing. Those require deployment-specific instrumentation and infrastructure.

Create `app.test.js`:

```js
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { createServer } = require('./app');

let server;
let base;

before(async () => {
  server = createServer();
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve, reject) => {
    server.close(error => error ? reject(error) : resolve());
  });
});

test('returns the v1 collection and a request ID', async () => {
  const response = await fetch(`${base}/v1/widgets`);
  assert.equal(response.status, 200);
  assert.ok(response.headers.get('x-request-id'));
  assert.deepEqual(await response.json(), {
    data: [{ id: 'w-1', name: 'Desk lamp' }]
  });
});

test('returns a consistent not-found error', async () => {
  const response = await fetch(`${base}/v1/widgets/missing`);
  assert.equal(response.status, 404);
  assert.deepEqual(await response.json(), {
    error: { code: 'not_found' }
  });
});

test('rejects unsupported methods', async () => {
  const response = await fetch(`${base}/v1/widgets`, { method: 'POST' });
  assert.equal(response.status, 405);
  assert.equal(response.headers.get('allow'), 'GET');
});
```

Run the tests with:

```sh
node --test
```

Expected result: three tests pass and zero fail. Exact reporter formatting can vary by Node version. These tests verify observable HTTP behavior, including the `Allow` header on a method error. They do not test every malformed URL, network interruption, or process shutdown case. A production implementation should define those behaviors, apply request limits, and use storage and monitoring appropriate to its deployment.

## Trade-offs and failure modes

Versioning in a URL is easy to see and route, but can multiply code paths while old versions remain active. Header-based versions keep URLs stable but are less visible in browser address bars and can be missed by clients or caches if cache keys are configured incorrectly. Pick based on client needs and infrastructure; document how intermediaries handle the chosen representation.

More telemetry is not always better. High-cardinality labels increase metric storage demands, while overly sparse logs make incidents hard to investigate. Sampling traces can control volume, but a sampled trace may not include a particular request. Establish what is captured, where it is stored, who can access it, and how long it is retained.

A green test suite is evidence, not proof of correctness. Staging may differ from production in traffic, data, permissions, or dependencies. A health endpoint can also return success while a critical user flow is broken. Pair automated checks with observations tied to user impact, and have a plan for pausing a rollout.

```json
{
  "type": "stackshade-animation",
  "frames": [
    {
      "title": "Test",
      "text": "A contract test sends an HTTP request and checks the public response."
    },
    {
      "title": "Release",
      "text": "A staged rollout exposes the change to a limited portion of traffic."
    },
    {
      "title": "Observe",
      "text": "Metrics and request logs help the team decide whether to continue or pause."
    }
  ]
}
```

## Common mistakes

- **Calling every additive change safe.** Check how real clients parse responses, including strict schema validation and exhaustive enum handling.
- **Creating a new version for every edit.** Version only when the contract needs an explicit incompatible path; otherwise use a documented compatible evolution.
- **Using full URLs as metric labels.** Dynamic IDs can create a distinct series per resource. Use bounded route templates.
- **Logging everything to simplify debugging.** This can expose secrets and personal information. Log selected fields and review them.
- **Testing only handler functions.** Add HTTP-level tests for status, headers, serialization, and error shape.
- **Treating health checks as complete monitoring.** They answer limited questions. Observe actual route outcomes and user-facing behavior too.
- **Releasing without a recovery plan.** Decide in advance how to stop traffic, roll back, or apply a forward fix.

## In an interview

If asked how you would safely change an API response, begin by asking what clients depend on and how compatibility is defined. Explain which changes are breaking, then propose an additive migration or a new version if the contracts are incompatible. Include how you would identify old-version usage and communicate retirement.

If asked how you would investigate elevated errors, describe a path from aggregate metrics to a route and status, then to structured logs using a request ID. If multiple services are involved, explain how trace context can connect work across them. Mention privacy and cardinality constraints. Finally, explain how integration tests and a staged rollout reduce risk, while acknowledging they cannot guarantee production behavior.

## Practice

1. Change the example to return both `name` and `displayName`. Add a test that confirms both are present. Write down how you would decide when `name` can be removed.
2. Add a test for an unsupported method on `/v1/widgets/w-1`. Confirm the response includes `Allow: GET`.
3. Add a request counter for unmatched routes without using the raw path as a metric label.
4. Sketch a rollout plan for a new `/v2/widgets` response. Include tests, documentation, a way to observe adoption, and a retirement decision.
5. Identify three fields that should not be written to the example’s request log, and explain how you would investigate a failed request without them.

## Recap

Production engineering connects API design to operation. Define compatibility rules before changing a contract. Use structured logs, bounded metrics, and traces for different investigative needs. Test the HTTP interface as clients experience it. Release in stages where possible, watch signals tied to user impact, and prepare a recovery path. These practices make failures easier to find and changes safer to deliver; they do not remove the need to understand your service’s clients and deployment environment.

## Further reading

- [Google AIP-180: Backwards compatibility](https://google.aip.dev/180) — compatibility guidance for API design.
- [Google AIP-185: API versioning](https://google.aip.dev/185) — one documented approach to API version identifiers.
- [OpenTelemetry documentation](https://opentelemetry.io/docs/) — concepts and tools for telemetry instrumentation.
- [Node.js test runner](https://nodejs.org/api/test.html) — test runner options and behavior.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) — authoritative definitions for HTTP methods and status codes.
