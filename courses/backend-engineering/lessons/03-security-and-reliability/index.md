---
title: "Security and Reliability for REST APIs"
slug: "03-security-and-reliability"
number: 3
module: "security-and-reliability"
summary: "Protect API boundaries and make requests safer to retry by combining authentication, authorization, rate limits, validation, timeouts, and idempotency."
objectives:
  - "Distinguish authentication from authorization and apply both at resource boundaries."
  - "Explain rate limiting, timeouts, retries, and idempotency, including their edge cases."
  - "Validate requests, handle secrets carefully, and recognize common OWASP API risks."
  - "Build and run a small API endpoint with defensive request handling."
prerequisites: []
estimatedMinutes: 35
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

A customer taps **Create order** once. Their phone loses connectivity just after sending the request, so the app cannot tell whether the API created the order. It retries. If the API creates a second order, the customer may be charged twice. If it accepts requests without checking who owns the account, one customer may read another customer’s order. If a broken client retries thousands of times, it may overwhelm the service.

These are not separate problems. They meet at the API boundary, where a service must decide whether a request is authentic, permitted, well-formed, and safe to process again. Reliability is part of security: a service that fails unpredictably can cause duplicate work or expose data during recovery.

This lesson builds a practical model for protecting that boundary. It uses an in-memory Node.js example to make the ideas concrete. The example is for local learning, not production deployment.

## Mental model

Treat every incoming request as untrusted, even when it comes from your own frontend. The frontend can improve the user experience, but the backend must enforce the rules. A useful request path is:

```mermaid
flowchart TD
    A[Receive request] --> B[Authenticate caller]
    B -->|Invalid identity| X[401 response]
    B -->|Valid identity| C[Authorize action on resource]
    C -->|Not allowed| Y[403 response]
    C -->|Allowed| D[Apply rate and body limits]
    D --> E[Validate input]
    E -->|Invalid| Z[4xx response]
    E -->|Valid| F[Process safely and record outcome]
```

Each step answers a different question. Authentication asks “who is making this request?” Authorization asks “may this identity perform this action on this resource?” Validation asks “does the supplied data meet this endpoint’s contract?” Rate limits and timeouts constrain how much work a request can demand.

Errors should communicate the result without revealing secrets or internal details. HTTP status codes help clients distinguish failures: for example, `401` means valid authentication credentials were not supplied, while `403` means the server understood the identity but refuses the action. A `429` response indicates that the client has sent too many requests within the applicable policy. These codes do not replace a clear response body or consistent API contract.

## Authentication and authorization

Authentication establishes an identity. Common approaches include server-managed sessions and signed access tokens. Whatever the mechanism, the backend must verify credentials rather than trusting an identity or role sent in an ordinary request field. A client can change fields such as `userId` or `isAdmin`; those values are not proof.

Authorization applies permissions to an action and a resource. A user may be authenticated but still have no right to delete a particular project. Check access to the specific resource being requested, not just whether the caller has a broad role. This is especially important for object-level authorization: an endpoint such as `GET /orders/123` must verify that the caller may view order `123`.

| Situation | Typical response | What to check |
|---|---:|---|
| No valid credentials | `401` | Is there a valid identity? |
| Valid identity, insufficient permission | `403` | May this identity perform this action? |
| Resource is absent or intentionally concealed | Often `404` | Does the API’s disclosure policy permit revealing its existence? |

A `404` can be a deliberate choice when revealing a resource’s existence would disclose information. Apply that choice consistently; do not use it as a substitute for authorization. When returning `401`, follow the authentication scheme’s challenge requirements, such as an appropriate `WWW-Authenticate` header for bearer authentication.

In the example later, a local bearer token stands in for a verified identity. The code then checks a permission separately. Real token verification must validate the token’s integrity and relevant claims, such as issuer, audience, and expiry. Do not accept a decoded-but-unverified token as authenticated.

```json
{
  "frames": [
    {"label": "Verify credentials to establish identity", "durationMs": 700},
    {"label": "Check permission for this action and resource", "durationMs": 700},
    {"label": "Allow only when both checks pass", "durationMs": 700}
  ]
}
```

## Rate limiting and abuse prevention

A rate limit constrains request volume or cost over a defined interval. A policy might count requests per authenticated account, API key, IP address, or some combination. Choose the key based on the threat and the endpoint: an IP-only limit can unfairly group people behind shared networks, while an account-only limit may not slow unauthenticated traffic.

The example uses a fixed window: at most five authenticated requests per user in one minute. That is a teaching policy, not a recommended universal default. Fixed windows are simple but permit bursts on either side of a window boundary. Token-bucket and sliding-window approaches offer different burst and smoothing characteristics. Select and document a policy based on the service’s needs.

For `429 Too Many Requests`, a response may include `Retry-After` to tell a client when to try again. Clients should honor it when present. Rate limits should also be enforced in a shared store or gateway when a service runs across multiple instances; a per-process counter cannot enforce a global quota. Configure trusted proxy handling carefully before using forwarded IP headers, since clients may be able to supply untrusted values.

Limits should cover more than request count. Bound request body size, constrain expensive operations, and apply concurrency limits where appropriate. Different endpoints have different costs: a search request, a password-reset attempt, and a small health check may need distinct policies. Rate limiting is one layer of abuse prevention, not a substitute for authentication, authorization, monitoring, or capacity planning.

## Retries, timeouts, and idempotency

Networks fail ambiguously. A client may time out after the server commits a write but before the response arrives. The client cannot infer from the timeout that the write failed. Retrying a non-idempotent operation can therefore repeat its effect.

An operation is idempotent when repeating it has the same intended effect as performing it once. `GET` should not change server state; `PUT` is defined around replacing a resource representation, and `DELETE` is intended to leave the resource absent. Real implementations must still honor their API contract. `POST` often creates something new, so clients should not retry it blindly.

For a retryable `POST`, an API can support an idempotency key. The client sends a unique key for one logical operation. The server stores the result associated with that key and returns that result for a matching retry. Scope keys to an identity and operation, compare the request payload, and define a retention period. If the same key arrives with a different payload, reject it rather than silently replaying an unrelated result.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant S as Stored operation result
    C->>A: POST with key K and payload P
    A->>A: Validate identity, permission, and P
    A->>S: Look up (identity, endpoint, K)
    S-->>A: No result yet
    A->>S: Commit effect and result for K
    A-->>C: Return created result
    Note over C,A: Response is lost; client retries
    C->>A: POST with the same K and P
    A->>S: Look up K
    S-->>A: Existing result
    A-->>C: Return the original result
```

In production, the effect and idempotency record need a safe consistency boundary. If the database commits an order but the process crashes before recording the key, a retry can still create a duplicate. A database transaction, a unique constraint, or a carefully designed transactional outbox can help, depending on the architecture. In-memory storage, as used in the worked example, cannot provide this guarantee across restarts or multiple server instances.

Use timeouts to cap how long a caller waits for an operation. Distinguish connection, request, and overall deadlines where the client or service stack supports them. A timeout does not cancel work automatically in every system; ensure abandoned work is stopped where possible. Retries should be bounded, use backoff with jitter, and fit within an overall deadline. Retrying too quickly can amplify an outage. Retry only when the error is plausibly transient and the operation is safe to repeat, or protected by idempotency.

```json
{
  "frames": [
    {"label": "Send operation with a unique idempotency key", "durationMs": 700},
    {"label": "Timeout leaves the outcome uncertain", "durationMs": 700},
    {"label": "Retry using the same key", "durationMs": 700},
    {"label": "Return the stored result instead of repeating the effect", "durationMs": 700}
  ]
}
```

## Secrets, validation, and OWASP basics

A secret is a credential, private key, or other value that grants access. Do not commit secrets to source control, include them in frontend bundles, or write them to logs. Use a managed secret store or an appropriate deployment secret mechanism, restrict access, and plan rotation. Environment variables are convenient for a local demonstration, but they are not automatically safe: processes, diagnostic tools, or deployment configuration may expose them.

Validate data at the backend boundary. Check type, length, allowed values, and required fields before using input. Enforce body-size limits and reject unknown fields when that suits the contract. Validation prevents malformed data from reaching later code, but it does not establish permission. Use parameterized database queries rather than building query strings from input, and treat data from third-party services as untrusted too.

OWASP’s API risks include broken object-level authorization, broken authentication, security misconfiguration, and unrestricted resource consumption. Consider these risks per endpoint. For example, a syntactically valid `orderId` can still refer to an order the caller must not access. Avoid returning stack traces or credentials in errors. Keep security-relevant logs useful but minimize sensitive data; never log bearer tokens or full secrets.

A healthy request boundary makes the order of checks explicit:

```mermaid
flowchart LR
    A[Bound request size and time] --> B[Verify identity]
    B --> C[Check permission]
    C --> D[Validate fields]
    D --> E[Use parameterized operations]
    E --> F[Return minimal response and safe logs]
```

## Worked example

This small Node.js server accepts `POST /projects`. It demonstrates a bounded JSON body, a local bearer-token check, a permission check, a per-user fixed-window limit, and a basic idempotency record. It uses only Node’s built-in modules. The token is a local demo credential, not a production authentication system.

Save this as `server.js`:

```js
const http = require("node:http");
const { timingSafeEqual } = require("node:crypto");

const expectedToken = process.env.DEMO_TOKEN;
if (!expectedToken) throw new Error("Set DEMO_TOKEN before starting");

const principal = { id: "demo-user", scopes: ["projects:create"] };
const counts = new Map();
const idempotency = new Map();
const projects = [];

function send(res, status, body, headers = {}) {
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    ...headers
  });
  res.end(JSON.stringify(body));
}

function allowedToken(value) {
  const actual = Buffer.from(value);
  const expected = Buffer.from(expectedToken);
  return actual.length === expected.length &&
    timingSafeEqual(actual, expected);
}

function takeRateLimit(userId) {
  const now = Date.now();
  const windowMs = 60_000;
  const limit = 5;
  let entry = counts.get(userId);

  if (!entry || now - entry.start >= windowMs) {
    entry = { start: now, count: 0 };
  }
  if (entry.count >= limit) {
    counts.set(userId, entry);
    return Math.ceil((windowMs - (now - entry.start)) / 1000);
  }
  entry.count += 1;
  counts.set(userId, entry);
  return 0;
}

async function readJson(req) {
  const chunks = [];
  let size = 0;
  let tooLarge = false;

  for await (const chunk of req) {
    size += chunk.length;
    if (size > 16 * 1024) tooLarge = true;
    else if (!tooLarge) chunks.push(chunk);
  }
  if (tooLarge) throw Object.assign(new Error(), { status: 413 });

  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw Object.assign(new Error(), { status: 400 });
  }
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.method !== "POST" || req.url !== "/projects") {
      return send(res, 404, { error: "not_found" });
    }

```
## Trade-offs and failure modes

A simple solution is often easier to understand and test; a more flexible solution may add setup and operational cost. Choose the smallest design that meets the requirements. Check invalid inputs, missing data, repeated operations, timeouts, partial failures, and dependency changes. Make the expected behaviour explicit before implementation.

## Common mistakes

- Applying authentication versus authorization without checking its assumptions.
- Testing only the happy path.
- Adding abstraction before a real requirement needs it.
- Leaving errors difficult to inspect or recover from.

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain authentication versus authorization and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply authentication versus authorization with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110)
- [HTTP Problem Details, RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)
- [OWASP REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
