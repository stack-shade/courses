<!-- layout: title -->
# Building a Service
## Routes, middleware, pagination, and uploads

**Goal:** Trace a request from input validation to a predictable response.

???
This lesson follows a request through a small Express service. We will separate HTTP handling from application rules, define bounded list and upload contracts, and see how longer work can move to a job workflow.

---

<!-- layout: statement -->
# A request has a path

```mermaid
flowchart LR
    C[Client] --> M[Request ID and parsing middleware]
    M --> R[Route match]
    R --> H[Controller]
    H --> S[Service]
    S --> H
    H --> C
    M -. error .-> E[Error handler]
    H -. error .-> E
    S -. error .-> E
    E --> C


**Shared concerns → route → HTTP handling → application rules → response**

???
Middleware handles concerns shared across routes, such as request IDs and JSON parsing. A route matches the method and path, and the controller handles HTTP-specific details. The service applies application rules, while errors take a consistent path back to the client.
```

---

<!-- layout: statement -->
# Give each layer a clear job

| Layer | Owns | Example |
| --- | --- | --- |
| Route | Method, path, handler connection | `GET /items` |
| Controller | HTTP inputs, status, headers, response | Parse query; send JSON |
| Service | Application rules and results | Filter and sort items |

**Keep HTTP request objects out of services.**

???
The route declares which method and path lead to a handler. The controller translates URL and body values into application inputs and shapes the HTTP response. A service can work with ordinary values without depending on Express, which makes its rules easier to test directly.

---

<!-- layout: statement -->
# Middleware order shapes the request

- Assign a request ID and parse JSON before handlers need those values.
- Register routes before the not-found handler.
- Register the error handler after code that can fail.
- Pass asynchronous errors to the error handler.

**One error path → consistent status and JSON shape**

???
Middleware can change the request or response, end the response, or pass control onward. Order matters: a controller cannot read parsed JSON if parsing has not run. Keep internal exception details out of server-error responses, and log diagnostics on the server side.

---

<!-- layout: statement -->
# Make list inputs a contract

| Parameter | Accepted value | Default |
| --- | --- | --- |
| `status` | `active` or `archived` | None |
| `sort` | `title` or `createdAt` | `createdAt` |
| `direction` | `asc` or `desc` | `desc` |
| `limit` | Integer 1–100 | `20` |
| `offset` | Non-negative integer | `0` |

**Reject invalid inputs with `400 Bad Request`.**

???
Validate query values before using them in list logic. For example, `limit=2abc` is not an integer under this contract, and an unsupported sort field should be rejected rather than used directly. The example also rejects unknown query parameters so the accepted URL contract stays explicit.

---

<!-- layout: statement -->
# Bound pages; define ordering

- Offset pagination: `limit` sets page size; `offset` skips matching records.
- Return `hasMore` and `nextOffset` to describe the next page.
- Allowlist sort fields and directions; add an ID tie-breaker for deterministic ordering.
- Offset pagination can become slow or unstable on large, changing collections.

**Cursor pagination is an alternative with its own ordering and cursor contract.**

???
Unbounded list responses can be costly, so the service caps the page size. The example reports whether another page exists instead of making clients infer it from the number of returned records. A stable tie-breaker helps when records share the same primary sort value, while cursor pagination may suit some larger or frequently changing collections.

---

<!-- layout: statement -->
# Treat uploads as a separate boundary

- Files commonly arrive as `multipart/form-data`, not JSON.
- Example: Multer memory storage, one file, maximum **5 MB**.
- A filename and content type supplied by the client are claims, not proof.
- Production storage needs explicit content, naming, access, and inspection decisions.

**Memory storage buffers file bytes in the application process.**

???
JSON body parsing does not parse multipart uploads, so the route needs a multipart parser and explicit limits. Memory storage is useful for this small demonstration but is not a general production storage strategy. Consider concurrent memory use and decide how to inspect, name, store, and control access to files.

---

<!-- layout: statement -->
# Return quickly; report job status

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant Queue as Background work
    participant Store as Job status
    Client->>API: multipart upload
    API->>API: enforce request limits
    API->>Store: record queued job
    API->>Queue: schedule processing
    API-->>Client: 202 Accepted and job ID
    Queue->>Store: record completed or failed
    Client->>API: GET /jobs/:jobId
    API->>Store: read job status
    API-->>Client: job status


**`202 Accepted` means accepted for processing—not completed.**

???
A job resource gives the client a documented way to check progress after the upload request returns. The example uses `setImmediate` only to demonstrate the flow. It is not a durable queue, and its in-memory job state can disappear if the process stops.
```

---

<!-- layout: statement -->
# Try the worked example

After saving the lesson's service as `app.js` and starting it with `node app.js`:

```bash
curl -s 'http://127.0.0.1:3000/items?status=active&sort=title&direction=asc&limit=1&offset=0'

printf 'demo' > /tmp/note.bin
curl -s -F file=@/tmp/note.bin http://127.0.0.1:3000/items/i-1/file


The list response includes `hasMore` and `nextOffset`. The upload response includes a generated job ID; check it with `GET /jobs/<jobId>`.

???
The list request combines a filter, allowlisted sort, direction, limit, and offset. The multipart field name `file` must match the route's `upload.single('file')` configuration. The returned job may already be complete when checked, but `202 Accepted` does not promise that processing has finished.
```

---

<!-- layout: recap -->
# Recap: make boundaries predictable

- Separate routing, HTTP handling, and application rules.
- Order middleware and centralize consistent errors.
- Validate and bound list and upload inputs.
- Use a job resource for longer work; do not mistake an in-process callback for durable processing.

**Practise:** change a query contract, test invalid inputs, and trace each failure to its response.

???
A predictable service makes accepted inputs, responses, and failure behavior clear. Avoid arbitrary sort fields, unbounded lists or uploads, and exposing internal server errors. Practise by changing one contract at a time and testing both successful requests and rejected inputs.
