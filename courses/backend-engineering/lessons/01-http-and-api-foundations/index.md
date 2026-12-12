---
title: "HTTP and API Foundations: From Request to Contract"
slug: "01-http-and-api-foundations"
number: 1
module: "http-and-api-foundations"
summary: "Follow an HTTP request through a backend, model resources and methods, validate JSON, and return predictable status codes and errors."
objectives:
  - "Trace the main stages between an HTTP client and a backend response."
  - "Choose resource-oriented paths, HTTP methods, and status codes."
  - "Define and validate a small JSON request contract."
  - "Return consistent errors for malformed, invalid, and unsupported requests."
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

A frontend developer sends a request to save a book. The server replies with `500 Internal Server Error`, even though the title field is blank. The frontend cannot tell whether the problem is a network failure, invalid input, a missing route, or a server bug. It can only display a vague message and hope the user tries again.

This is a contract problem as much as a code problem. A useful API makes its routes, accepted data, and possible responses understandable to both clients and server developers. When those pieces are predictable, clients can handle success and failure deliberately, and backend teams can diagnose problems more efficiently.

In this lesson, we will build a small books API. Its rules will be explicit: which paths exist, which methods they accept, what a valid JSON body looks like, and how the API reports errors. The example is intentionally small; the same reasoning applies to larger services.

## Mental model

An HTTP exchange has a request and a response. A request has a method, a target path, headers, and sometimes a body. A response has a status code, headers, and sometimes a body. HTTP defines the meaning of these parts; your application defines the API contract carried inside them.

A browser or other client may resolve a hostname, connect over a network, and establish TLS before sending an HTTPS request. A proxy or load balancer may sit between the client and your application. Those details depend on the deployment, but the application still needs to interpret the request and produce an appropriate response.

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Optional proxy
    participant A as Application
    C->>C: Resolve host and establish connection
    C->>P: Send HTTP request, if proxy is present
    P->>A: Forward request
    A->>A: Match route, validate, perform work
    A-->>P: Return HTTP response
    P-->>C: Forward response
```

The diagram is a simplified path, not a guarantee that every deployment uses a proxy or performs a fresh DNS lookup for every request. The important application-level sequence is: receive, route, validate, act, respond.

## How an HTTP request travels

The request target identifies where the client wants to go. For example:

```http
POST /v1/books HTTP/1.1
Host: localhost:3000
Content-Type: application/json

{"title":"Kindred","author":"Octavia E. Butler"}
```

The method is `POST`, the path is `/v1/books`, and the `Content-Type` header tells the server what kind of body the client is sending. The blank line separates headers from the body. Here the body is JSON text.

A backend commonly processes a request in stages. It parses the HTTP message, selects a route, checks request headers and body, runs application logic, and writes a response. Frameworks may call some of these stages middleware, handlers, or controllers. Regardless of the names, validation should happen before code relies on client-provided values.

The server does not receive a trusted JavaScript object merely because the client intends to send JSON. It receives bytes. The application must decide whether the body is present, whether the declared media type is supported, whether the bytes parse as JSON, and whether the resulting value has the shape the route requires.

This sequence is useful when debugging. If a route is never reached, investigate the path, method, or earlier network layer. If it is reached but rejects the request, inspect the headers and body. If it accepts the request but fails during processing, investigate application logic and dependencies. Clear responses help separate these cases.

```json
{
  "type": "stackshade-animation",
  "frames": [
    {"title": "Client", "text": "Builds a request with a method, path, headers, and optional body."},
    {"title": "Route", "text": "The application matches the method and path."},
    {"title": "Validation", "text": "The application checks the body before using it."},
    {"title": "Response", "text": "The application returns a status, headers, and optional body."}
  ]
}
```

## Resources, methods, and status codes

A resource is a thing or collection that the API exposes, such as books, users, or orders. Resource-oriented paths use nouns to identify those things. A collection path might be `/v1/books`; one item might be `/v1/books/42`. The path identifies a target, while the method describes what the client wants to do with it.

| Intent | Example request | Typical response |
|---|---|---|
| Read a collection | `GET /v1/books` | `200 OK` with a JSON collection |
| Read one item | `GET /v1/books/42` | `200 OK`, or `404 Not Found` |
| Create an item | `POST /v1/books` | `201 Created` with the created item |
| Replace an item | `PUT /v1/books/42` | Often `200 OK` or `204 No Content` |
| Partially update an item | `PATCH /v1/books/42` | Often `200 OK` or `204 No Content` |
| Delete an item | `DELETE /v1/books/42` | Often `204 No Content` |

These are design patterns, not a complete set of rules for every API. Choose behavior deliberately and document it. In particular, `PUT` and `PATCH` are not interchangeable: they express different update intents. A `204 No Content` response has no response body, so a client should not try to parse it as JSON.

Status codes communicate the broad result. A `2xx` status indicates success; a `4xx` status indicates a problem with the request or its target; a `5xx` status indicates a server-side failure. Choose the most specific code that fits the contract. For example, a valid request to create a resource can return `201`, a missing resource can return `404`, and a validly formatted JSON object with unacceptable field values can return `422`.

```mermaid
flowchart LR
    Books["/v1/books"] -->|GET| Collection["Read collection"]
    Books -->|POST| Create["Create book"]
    Books -->|GET with item ID| Item["Read one book"]
    Books -->|Unsupported method| MethodError["405 Method Not Allowed"]
    Collection --> Success["200 OK"]
    Create --> Created["201 Created"]
    Item --> Missing["404 Not Found if absent"]
```

The method is part of the route contract. If a path exists but does not accept the supplied method, `405 Method Not Allowed` is more informative than pretending the path does not exist. The response should include an `Allow` header listing the methods supported for that resource. If the path itself is unknown, return `404 Not Found`.

## JSON contracts and validation

A JSON contract describes the data a route accepts and returns. For example, this API accepts a book object with two fields:

```json
{
  "title": "Kindred",
  "author": "Octavia E. Butler"
}
```

The contract should answer practical questions. Are both fields required? Must they be strings? Are empty strings allowed? Are additional fields accepted or rejected? What does the response look like after creation? Clients need stable answers so they can build forms and handle results without guessing.

Validation has layers. First, check that the request uses a supported media type, such as `application/json`. Next, parse the body as JSON; malformed JSON is not the same as a valid JSON object with invalid values. Then check the contract: the top-level value must have the expected shape, required fields must be present, and field values must meet the rules. Reject unexpected fields if that is your documented policy; otherwise, make clear how they are treated.

Keep validation near the boundary, before business logic uses the data. This prevents code from assuming that `title.trim()` is safe when a client could send a number, array, or `null`. Validation also gives clients actionable feedback. A message such as “title must be a non-empty string” is more useful than an unhandled exception.

JSON itself defines syntax and data values, not your application’s schema. A JSON body can be perfectly valid JSON and still violate your API’s contract. Treat parsing and semantic validation as separate steps, and test both.

## Predictable error responses

An error response is part of the API contract. If one route returns `{ "message": "bad input" }`, another returns a string, and a third returns an HTML error page, clients need special cases for failures that should be easy to handle consistently.

For this lesson, errors use an envelope with a stable `error` object containing `code`, `message`, and `details`. `details` is an array, even when there are no field-specific details. The `code` is a machine-readable value for client logic; `message` is a readable explanation. Do not put stack traces, secrets, or internal implementation details in public error messages.

```mermaid
flowchart TD
    Request["Incoming request"] --> Route{"Known path and method?"}
    Route -->|No path| NotFound["404: not_found"]
    Route -->|Wrong method| Method["405: method_not_allowed"]
    Route -->|Correct route| Media{"Supported media type?"}
    Media -->|No| Unsupported["415: unsupported_media_type"]
    Media -->|Yes| Parse{"Valid JSON?"}
    Parse -->|No| BadJSON["400: invalid_json"]
    Parse -->|Yes| Contract{"Matches route contract?"}
    Contract -->|No| Invalid["422: validation_error"]
    Contract -->|Yes| Work["Run application logic"]
```

A malformed JSON body is a request parsing problem, so this example uses `400 Bad Request`. A body larger than the example’s explicit limit gets `413 Content Too Large`. A body with an unsupported media type gets `415 Unsupported Media Type`. A syntactically valid body that fails the book contract gets `422 Unprocessable Content`. The exact error codes and messages are application choices; consistency and documentation matter.

RFC 9457 defines a standard format called Problem Details for HTTP APIs. An API can choose that format, or a documented custom envelope such as the one below. Avoid claiming to follow a standard unless the response actually follows it. Whatever format you choose, keep status codes meaningful and make error bodies safe to expose.

```json
{
  "type": "stackshade-animation",
  "frames": [
    {"title": "Parse", "text": "Malformed JSON receives a 400 response."},
    {"title": "Validate", "text": "Valid JSON with invalid fields receives a 422 response."},
    {"title": "Explain", "text": "A stable error envelope gives clients a code and details."}
  ]
}
```

## Worked example

This runnable Node.js server uses only built-in modules. It keeps books in memory, accepts JSON book creation, and supports reading the collection or one book. Its explicit assumptions are that IDs are simple incrementing strings, the request body limit is 16 KiB, and book titles and authors must be non-empty strings of at most 120 JavaScript string code units. Restarting the process clears the data; this is a learning example, not persistent storage.

Save the following as `server.js`:

```js
const http = require("node:http");

const books = new Map();
let nextId = 1;

function send(res, status, body, headers = {}) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "content-length": Buffer.byteLength(payload),
    ...headers
  });
  res.end(payload);
}

function sendError(res, status, code, message, details = [], headers = {}) {
  return send(res, status, {
    error: { code, message, details }
  }, headers);
}

function makeError(status, code, message) {
  const error = new Error(message);
  error.status = status;
  error.code = code;
  return error;
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    let tooLarge = false;
    const chunks = [];

    req.on("data", chunk => {
      size += chunk.length;
      if (size > 16 * 1024) {
        tooLarge = true;
        chunks.length = 0;
      } else if (!tooLarge) {
        chunks.push(chunk);
      }
    });

    req.on("end", () => {
      if (tooLarge) {
        return reject(makeError(413, "payload_too_large", "Request body exceeds 16 KiB."));
      }
      if (chunks.length === 0) {
        return reject(makeError(400, "invalid_json", "Request body must contain JSON."));
      }
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch {
        reject(makeError(400, "invalid_json", "Request body is not valid JSON."));
      }
    });

    req.on("error", reject);
  });
}

const server = http.createServer(async (req, res) => {
  try {
    const path = new URL(req.url, "http://localhost").pathname;

    if (path === "/v1/books") {
      if (req.method === "GET") {
        return send(res, 200, { data: [...books.values()] });
      }
      if (req.method !== "POST") {
        return sendError(res, 405, "method_not_allowed", "Use GET or POST for this route.", [], {
          allow: "GET, POST"
        });
      }

      const mediaType = (req.headers["content-type"] || "")
        .split(";")[0].trim().toLowerCase();
      if (mediaType !== "application/json") {
        return sendError(res, 415, "unsupported_media_type", "Send Content-Type: application/json.");
      }

      const input = await readJson(req);
      if (!input || typeof input !== "object" || Array.isArray(input)) {
        return sendError(res, 422, "validation_error", "Body must be a JSON object.", [
          { field: "body", message: "Expected an object." }
        ]);
      }

      const issues = [];
      for (const key of Object.keys(input)) {
        if (!["title", "author"].includes(key)) {
          issues.push({ field: key, message: "Unknown field." });
        }
      }

      for (const field of ["title", "author"]) {
        const value = input[field];
        if (typeof value !== "string" || value.trim().length === 0) {
          issues.push({ field, message: "Must be a non-empty string." });
        } else if (value.length > 120) {
          issues.push({ field, message: "Must be at most 120 code units." });
        }
      }

      if (issues.length > 0) {
        return sendError(res, 422, "validation_error", "Book fields are invalid.", issues);
      }

      const book = {
        id: String(nextId++),
        title: input.title.trim(),
        author: input.author.trim()
      };
      books.set(book.id, book);
      return send(res, 201, book, { location: `/v1/books/${book.id}` });
    }

    const match = path.match(/^\\/v1\\/books\\/([^/]+)$/);
    if (match) {
      if (req.method !== "GET") {
        return sendError(res, 405, "method_not_allowed", "Use GET for this route.", [], {
          allow: "GET"
        });
      }
      const book = books.get(match[1]);
      if (!book) {
        return sendError(res, 404, "not_found", "Book was not found.");
      }
      return send(res, 200, book);
    }

    return sendError(res, 404, "not_found", "Route was not found.");
  } catch (error) {
    if (error.status) {
      return sendError(res, error.status, error.code, error.message);
    }
    console.error(error);
    return sendError(res, 500, "internal_error", "An unexpected server error occurred.");
  }
});

server.listen(3000, "127.0.0.1", () => {
  console.log("Books API listening at http://127.0.0.1:3000");
});
```

Start the server in one terminal:

```sh
node server.js
```

Expected output:

```text
Books API listening at http://127.0.0.1:3000
```

In another terminal, create a book:

```sh
curl -s -X POST http://127.0.0.1:3000/v1/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"Kindred","author":"Octavia E. Butler"}'
```

Expected response body:

```json
{"id":"1","title":"Kindred","author":"Octavia E. Butler"}
```

The HTTP status is `201 Created`, and the response includes a `Location` header for `/v1/books/1`. Inspect headers with `curl -i`:

```sh
curl -i http://127.0.0.1:3000/v1/books/1
```

The successful response has status `200` and a JSON body containing the book. Requesting `/v1/books/999` returns `404` with this body:

```json

```
## Trade-offs and failure modes

A simple solution is often easier to understand and test; a more flexible solution may add setup and operational cost. Choose the smallest design that meets the requirements. Check invalid inputs, missing data, repeated operations, timeouts, partial failures, and dependency changes. Make the expected behaviour explicit before implementation.

## Common mistakes

- Applying how an http request travels without checking its assumptions.
- Testing only the happy path.
- Adding abstraction before a real requirement needs it.
- Leaving errors difficult to inspect or recover from.

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain how an http request travels and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply how an http request travels with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110)
- [HTTP Problem Details, RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)
- [OWASP REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
