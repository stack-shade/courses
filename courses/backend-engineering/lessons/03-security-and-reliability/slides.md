<!-- layout: title -->
# Security and Reliability for REST APIs
## Protect the boundary. Make retries safer.

Backend Engineering & REST APIs · Lesson 3

???
A customer may retry after losing the response to a request that already succeeded. The API must protect resources and handle uncertain outcomes deliberately. We will connect identity checks, request limits, validation, timeouts, and idempotency.

---

<!-- layout: statement -->
# A defensive request path

```mermaid
flowchart TD
    A[Receive request] --> B{Credentials valid?}
    B -->|No| X[401 response]
    B -->|Yes| C{Allowed on this resource?}
    C -->|No| Y[403 or policy-based 404]
    C -->|Yes| D[Apply rate and body limits]
    D --> E[Validate input]
    E -->|Invalid| Z[4xx response]
    E -->|Valid| F[Process safely and record outcome]


Treat every request as untrusted, including requests from your own frontend.

???
Authentication establishes who is calling; authorization checks what that identity may do. Limits and validation constrain the work accepted at the boundary. Keep each check explicit, because passing one check does not imply passing the others.
```

---

<!-- layout: statement -->
# Authentication is not authorization

| Question | Check | Typical response |
|---|---|---:|
| Who is calling? | Verify credentials and establish identity | `401` if credentials are invalid or absent |
| May they do this here? | Check permission for this action and resource | `403` if access is refused |
| Should existence be disclosed? | Apply the API’s consistent concealment policy | Sometimes `404` |

- Do not trust a request field such as `userId` or `isAdmin` as proof.
- Check object-level access for the specific resource, not only a broad role.
- For bearer authentication, use the appropriate `WWW-Authenticate` challenge on `401` responses.

???
A valid identity can still lack permission to read or change a particular object. A `404` may conceal whether a resource exists, but that policy should be intentional and consistent. Real token verification must check integrity and relevant claims, not merely decode a token.

---

<!-- layout: statement -->
# Rate-limit the right work

- Set a policy by relevant key: account, API key, IP, or a combination.
- Consider endpoint cost, body size, and concurrency—not just request count.
- A fixed window is simple, but can allow bursts around window boundaries.
- Return `429 Too Many Requests`; include `Retry-After` when appropriate.
- Use a shared store or gateway for limits that must span service instances.

**Trade-off:** IP-only limits can group users on shared networks; account-only limits may not constrain unauthenticated traffic.

???
The example policy is five authenticated requests per user per minute, chosen to demonstrate a fixed window rather than as a universal default. A per-process counter cannot enforce a global quota across multiple instances. Configure trusted proxy handling carefully before relying on forwarded IP values.

---

<!-- layout: statement -->
# Make retries safe with idempotency

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant S as Stored result
    C->>A: POST with key K and payload P
    A->>A: Authenticate, authorize, and validate
    A->>S: Look up identity, operation, and K
    S-->>A: No result yet
    A->>S: Commit effect and result for K
    A-->>C: Return created result
    Note over C,A: Response is lost; outcome is uncertain
    C->>A: Retry with the same K and P
    A->>S: Look up K
    S-->>A: Existing result
    A-->>C: Return original result


Scope keys to an identity and operation. Reject reuse of a key with a different payload.

???
A client timeout does not prove that a write failed; the server may have committed it already. For a retryable `POST`, an idempotency key lets the server return the original result instead of repeating the effect. The effect and key record need a safe consistency boundary, such as a transaction or suitable unique constraint.
```

---

<!-- layout: statement -->
# Timeouts and retries need a policy

| Mechanism | Safer practice | Common mistake |
|---|---|---|
| Timeout | Bound how long a caller waits; stop abandoned work where possible | Assuming a timeout cancels server work |
| Retry | Retry only plausibly transient failures and bound attempts | Retrying every error immediately |
| Backoff | Add jitter and fit retries within an overall deadline | Amplifying an outage with synchronized retries |
| Write retry | Use an idempotent operation or the same idempotency key | Creating duplicate effects after an ambiguous response |

???
Distinguish connection, request, and overall deadlines where the system supports them. A retry policy should account for the time budget left, not just the number of attempts. `GET` should not change state, while a `POST` that creates something should not be retried blindly.

---

<!-- layout: statement -->
# Validate inputs and protect secrets

- Validate types, lengths, allowed values, and required fields at the backend boundary.
- Bound request bodies; reject unknown fields when that fits the endpoint contract.
- Use parameterized database queries; do not build query strings from input.
- Keep credentials out of source control, frontend bundles, and logs; restrict access and plan rotation.
- Avoid returning stack traces or secrets in errors; minimize sensitive data in security logs.

**OWASP API risks to watch:** broken object-level authorization, broken authentication, security misconfiguration, and unrestricted resource consumption.

???
Validation checks whether input meets the endpoint contract; it does not grant permission to act on a resource. Treat third-party data as untrusted too. Environment variables can help with local configuration, but they are not automatically safe from exposure.

---

<!-- layout: statement -->
# Worked example: a small Node.js boundary

The lesson’s local demo uses Node built-ins and demonstrates:

- A bearer-token check standing in for verified identity.
- A separate permission check for `projects:create`.
- A JSON body limit of 16 KiB and a fixed-window limit of five requests per user per minute.
- In-memory project and idempotency records.

**Not production-ready:** in-memory state is lost on restart and is not shared across instances. The demo token is not a production authentication system.

???
The example makes several boundary checks visible in a small server rather than hiding them in a framework. Its in-memory maps are useful for learning but cannot provide durable, distributed idempotency or global rate limits. Production token verification and storage need to match the service’s architecture and threat model.

---

<!-- layout: statement -->
# Run the local example

Save the worked example as `server.js`, then start it with a local demo credential:

```bash
DEMO_TOKEN=local-demo node server.js


Practise by sending a valid `POST /projects` request with a bearer token and an idempotency key. Replay the same logical request with the same key, then observe what changes when the key is reused with a different payload. Try an invalid credential and enough requests to reach the configured limit.

???
Keep the demo credential local and never reuse it as a real secret. Use the endpoint’s implemented request contract when constructing the JSON body. Record which checks reject each test and whether a retry returns the original result.
```

---

<!-- layout: recap -->
# Protect the boundary; make outcomes explicit

1. Authenticate the caller, then authorize the action on the specific resource.
2. Bound request cost, validate input, and keep secrets out of code and logs.
3. Use timeouts and bounded backoff; retry writes safely with idempotency.
4. Test both the happy path and ambiguous, unauthorized, invalid, and over-limit requests.

**Practise next:** add resource ownership checks and replace in-memory counters and idempotency records with shared, durable mechanisms.

???
Reliable APIs assume that clients, networks, and inputs can fail in ambiguous ways. A clear sequence of checks reduces both unauthorized access and accidental repeated work. Practise by testing the edge cases, not only the successful request.
