---
title: "Building a Service: Routes, Middleware, Pagination, and Uploads"
slug: "02-building-the-service"
number: 2
module: "building-the-service"
summary: "Trace a request through a small API and build clear routes, reusable services, safe list queries, and an upload workflow."
objectives:
  - "Separate routing, controller, and service responsibilities."
  - "Order middleware and return consistent errors."
  - "Validate pagination, filtering, and sorting inputs."
  - "Accept a bounded file upload and hand work to a background task."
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

A frontend sends `GET /items?status=active&sort=title`, but the server ignores `status`, returns every record, and sorts by a field supplied directly by the caller. A second request uploads a large file; the process runs out of memory before the application can respond. These are not unusual edge cases. They are the result of unclear request boundaries.

A backend service needs more than routes that happen to return JSON. It needs a predictable path from request to response: inputs are checked, work is assigned to the right layer, failures are translated into useful errors, and expensive work does not hold a request open unnecessarily.

This lesson builds that path with Express. The example is intentionally small and in-memory, so you can run it locally and see the pieces clearly. The same responsibilities apply when the service uses a database, object storage, or a durable job queue.

## Mental model

Think of a request as passing through a sequence of gates. Middleware handles concerns shared across routes, such as request IDs or parsing JSON. A route matches the method and path. A controller translates HTTP details into application inputs and shapes the response. A service applies application rules and returns data or a result. Errors travel to one error handler, which gives the client a consistent response.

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
```

Keep each boundary useful, not ceremonial. A controller that only delegates to a service can still be valuable if it separates HTTP concerns from business rules. But avoid adding a layer that merely renames a function without clarifying ownership.

## Routing, controllers and service layers

A route declares which HTTP method and path lead to a handler. The method communicates the operation: `GET` reads, `POST` creates or initiates work, and other methods can represent replacement, partial updates, or deletion. Choose paths around resources, such as `/items` and `/jobs/:jobId`, rather than exposing internal function names.

The controller owns HTTP-specific work: reading path, query, and body values; choosing a status code; setting headers; and serializing the response. It should not contain database-specific query construction or unrelated business rules. A service should accept ordinary values, apply rules, and return a result without needing an Express request object.

For example, a list controller can parse `limit` and `offset`, call `listItems`, then return the result as JSON. The service can filter and sort a collection without knowing that those values came from a URL. That separation makes the service easier to test directly and keeps HTTP behavior visible at the edge.

A route contract includes more than its path. It should define accepted inputs, response shape, status codes, and error cases. If a route accepts `sort=title`, define what happens for `sort=unknown`: rejecting it is often clearer than silently choosing an unexpected ordering.

## Middleware and request lifecycle

Middleware is code that runs as a request moves through the application. In Express, middleware can read or change the request and response, end the response, or pass control onward. Ordering matters: JSON parsing must run before a controller reads `req.body`; a not-found handler must run after routes; and the error handler must be registered after code that can raise errors.

The diagram below shows one route through the application. A request that ends in middleware will not reach the controller. A request that calls `next(error)` takes the error path instead.

```mermaid
sequenceDiagram
    participant Client
    participant App as Express app
    participant MW as Middleware
    participant Route
    participant Controller
    participant Error as Error handler
    Client->>App: HTTP request
    App->>MW: assign request ID, parse body
    MW->>Route: continue
    Route->>Controller: matched handler
    Controller-->>Client: response
    Controller->>Error: error via next(error)
    Error-->>Client: consistent error response
```

Use middleware for cross-cutting work, not every piece of application logic. Authentication, request IDs, and request parsing are common examples. Validation can be middleware when it is reusable, but validation close to a controller can be easier to understand when it is specific to one endpoint.

Errors need a deliberate path. A single error handler can choose an HTTP status and a consistent JSON shape. Do not return internal exception details to clients for server errors; log diagnostic details in a controlled server-side system instead. Also ensure asynchronous work is handled: errors thrown later in a callback do not automatically behave like synchronous errors unless they are passed to the error handler.

## Pagination, filtering and sorting

List endpoints need a bounded contract. Without pagination, a caller can ask for an unbounded response. Without a sort allowlist, callers can request fields the application never intended to expose. Without validation, values such as `limit=2abc` can be interpreted inconsistently.

This example uses offset pagination. `limit` controls the page size and `offset` identifies how many matching records to skip. Filtering is optional; sorting is restricted to known fields and directions. The endpoint returns `hasMore` and `nextOffset`, so a client does not need to infer whether another page exists from the page length alone.

| Query parameter | Contract in this example | Invalid input |
| --- | --- | --- |
| `status` | `active` or `archived` | `400 Bad Request` |
| `sort` | `title` or `createdAt` | `400 Bad Request` |
| `direction` | `asc` or `desc` | `400 Bad Request` |
| `limit` | Integer from 1 through 100; default 20 | `400 Bad Request` |
| `offset` | Non-negative integer; default 0 | `400 Bad Request` |

Those defaults and bounds are choices made by this service, not universal Express defaults. A real API should document its own contract. When sorting, include a tie-breaker such as an ID so records with equal primary sort values have a deterministic order. Offset pagination can become slow or unstable for large, frequently changing collections. Cursor pagination is a possible alternative, but it needs a well-defined cursor and ordering.

## File uploads and background work

A file upload is not ordinary JSON. Browsers and clients commonly send files using `multipart/form-data`; JSON body parsing middleware does not parse that format. An upload route needs a multipart parser and explicit limits. The example uses Multer with memory storage and a chosen five-megabyte file-size limit. That means the file is held in the application process’s memory; it is suitable for a small demonstration, not a general production storage strategy.

Accepting a file is also not the same as trusting it. A client-provided filename and content type are claims, not proof of what the bytes contain. Production systems should define allowed content, inspect files where appropriate, use safe storage names, and consider malware scanning and access controls. Keep the limit and number of files explicit, and consider request timeouts and total memory use under concurrent uploads.

If processing takes longer than the client should wait, accept the upload, create a job, and return `202 Accepted` with a way to check progress. The response means processing has been accepted, not that it has completed. A background worker should report success or failure through a job resource or another documented mechanism.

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
```

A local `setImmediate` callback is not a durable queue. If the process stops, its in-memory job state disappears. A production system normally needs persistent job records and a worker or queue designed for retry, failure reporting, and deployment restarts.

## Worked example

Assumptions: Node.js 18 or newer is installed; the service listens only on local address `127.0.0.1`; and the seed data is temporary in-memory data. Create a directory, install the two packages, save the code below as `app.js`, then run `node app.js`.

```sh
mkdir stackshade-service
cd stackshade-service
npm init -y
npm install express multer
```

The code keeps the route handlers small. `parseListQuery` validates the URL contract, while `listItems` owns filtering and sorting. The upload route checks that the item exists before parsing the file, so a nonexistent item does not cause the service to buffer an upload first.

```js
const express = require('express');
const multer = require('multer');
const crypto = require('node:crypto');

const app = express();
const items = [
  { id: 'i-1', title: 'Keyboard', status: 'active', createdAt: '2025-01-02T00:00:00.000Z' },
  { id: 'i-2', title: 'Monitor', status: 'archived', createdAt: '2025-01-03T00:00:00.000Z' },
  { id: 'i-3', title: 'Mouse', status: 'active', createdAt: '2025-01-04T00:00:00.000Z' }
];
const jobs = new Map();
const statuses = new Set(['active', 'archived']);

function httpError(status, message) {
  return Object.assign(new Error(message), { status });
}

app.use((req, res, next) => {
  req.id = crypto.randomUUID();
  res.set('X-Request-Id', req.id);
  next();
});
app.use(express.json({ limit: '32kb' }));

function scalar(query, key, fallback) {
  const value = query[key];
  if (value === undefined) return fallback;
  if (typeof value !== 'string') throw httpError(400, `Invalid ${key}`);
  return value;
}

function integer(query, key, fallback, minimum, maximum = Infinity) {
  const value = scalar(query, key, String(fallback));
  if (!/^\d+$/.test(value)) throw httpError(400, `Invalid ${key}`);
  const number = Number(value);
  if (!Number.isSafeInteger(number) || number < minimum || number > maximum) {
    throw httpError(400, `Invalid ${key}`);
  }
  return number;
}

function parseListQuery(query) {
  const allowed = new Set(['status', 'sort', 'direction', 'limit', 'offset']);
  for (const key of Object.keys(query)) {
    if (!allowed.has(key)) throw httpError(400, `Unknown query parameter: ${key}`);
  }

  const status = scalar(query, 'status', undefined);
  const sort = scalar(query, 'sort', 'createdAt');
  const direction = scalar(query, 'direction', 'desc');
  if (status !== undefined && !statuses.has(status)) throw httpError(400, 'Invalid status');
  if (!['title', 'createdAt'].includes(sort)) throw httpError(400, 'Invalid sort');
  if (!['asc', 'desc'].includes(direction)) throw httpError(400, 'Invalid direction');

  return {
    status,
    sort,
    direction,
    limit: integer(query, 'limit', 20, 1, 100),
    offset: integer(query, 'offset', 0, 0)
  };
}

function listItems(options) {
  const matching = items
    .filter(item => !options.status || item.status === options.status)
    .sort((a, b) => {
      const primary = options.sort === 'title'
        ? a.title.localeCompare(b.title)
        : a.createdAt.localeCompare(b.createdAt);
      const tieBreak = a.id.localeCompare(b.id);
      return (primary || tieBreak) * (options.direction === 'asc' ? 1 : -1);
    });

  const data = matching.slice(options.offset, options.offset + options.limit);
  const hasMore = options.offset + data.length < matching.length;
  return {
    data,
    page: {
      limit: options.limit,
      offset: options.offset,
      hasMore,
      nextOffset: hasMore ? options.offset + data.length : null
    }
  };
}

app.get('/items', (req, res) => {
  res.json(listItems(parseListQuery(req.query)));
});

app.post('/items', (req, res) => {
  const title = req.body?.title;
  const status = req.body?.status ?? 'active';
  if (typeof title !== 'string' || !title.trim() || title.trim().length > 120) {
    throw httpError(400, 'title must be a non-empty string of at most 120 characters');
  }
  if (!statuses.has(status)) throw httpError(400, 'Invalid status');

  const item = {
    id: crypto.randomUUID(),
    title: title.trim(),
    status,
    createdAt: new Date().toISOString()
  };
  items.push(item);
  res.status(201).json({ data: item });
});

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 5 * 1024 * 1024, files: 1 }
});

function requireItem(req, res, next) {
  if (!items.some(item => item.id === req.params.id)) {
    return next(httpError(404, 'Item not found'));
  }
  next();
}

function enqueue(file) {
  const jobId = crypto.randomUUID();
  jobs.set(jobId, { id: jobId, status: 'queued' });

  setImmediate(() => {
    try {
      const sha256 = crypto.createHash('sha256').update(file.buffer).digest('hex');
      jobs.set(jobId, { id: jobId, status: 'completed', bytes: file.size, sha256 });
    } catch {
      jobs.set(jobId, { id: jobId, status: 'failed' });
    }
  });
  return jobId;
}

app.post('/items/:id/file', requireItem, upload.single('file'), (req, res) => {
  if (!req.file) throw httpError(400, 'A file field named file is required');
  const jobId = enqueue(req.file);
  res.location(`/jobs/${jobId}`).status(202).json({ jobId, status: 'queued' });
});

app.get('/jobs/:jobId', (req, res) => {
  const job = jobs.get(req.params.jobId);
  if (!job) throw httpError(404, 'Job not found');
  res.json({ data: job });
});

app.use((req, res, next) => next(httpError(404, 'Route not found')));

app.use((err, req, res, next) => {
  const status = err instanceof multer.MulterError && err.code === 'LIMIT_FILE_SIZE'
    ? 413
    : Number.isInteger(err.status) && err.status >= 400 && err.status < 600
      ? err.status
      : 500;
  res.status(status).json({
    error: {
      message: status >= 500 ? 'Internal server error' : err.message,
      requestId: req.id
    }
  });
});

app.listen(3000, '127.0.0.1', () => {
  console.log('Listening on http://127.0.0.1:3000');
});
```

The request-ID middleware runs before body parsing so even a malformed JSON request gets an ID. The error handler turns a Multer file-size error into `413`; other client errors use their assigned status. The example does not authenticate callers, store data durably, or verify file contents. Do not treat it as production-ready.

Run the service in one terminal. In another, request one active item, sorted alphabetically:

```sh
curl -s 'http://127.0.0.1:3000/items?status=active&sort=title&direction=asc&limit=1&offset=0'
```

Expected response:

```json
{"data":[{"id":"i-1","title":"Keyboard","status":"active","createdAt":"2025-01-02T00:00:00.000Z"}],"page":{"limit":1,"offset":0,"hasMore":true,"nextOffset":1}}
```

Now upload a small local file. The request uses the multipart field name `file`, which must match `upload.single('file')`.

```sh
printf 'demo' > /tmp/note.bin
curl -s -F file=@/tmp/note.bin http://127.0.0.1:3000/items/i-1/file
```

Expected shape (the job ID is generated for each request):

```json
{"jobId":"<generated-id>","status":"queued"}
```

Use the returned ID with `GET /jobs/<generated-id>`. The job may already be completed by the time you check. For a missing item, the upload route returns a `404` before buffering the file. For a missing multipart field, it returns `400`. These outcomes are part of the API contract, not implementation trivia.

The upload’s SHA-

## Trade-offs and failure modes

A simple solution is often easier to understand and test; a more flexible solution may add setup and operational cost. Choose the smallest design that meets the requirements. Check invalid inputs, missing data, repeated operations, timeouts, partial failures, and dependency changes. Make the expected behaviour explicit before implementation.

## Common mistakes

- Applying routing, controllers and service layers without checking its assumptions.
- Testing only the happy path.
- Adding abstraction before a real requirement needs it.
- Leaving errors difficult to inspect or recover from.

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain routing, controllers and service layers and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply routing, controllers and service layers with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110)
- [HTTP Problem Details, RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)
- [OWASP REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
