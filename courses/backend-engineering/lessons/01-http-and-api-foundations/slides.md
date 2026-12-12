<!-- layout: title -->
# HTTP and API Foundations
## From request to contract

Build a small books API by tracing a request, choosing resource paths and methods, validating JSON, and returning predictable responses.

**Lesson 1 · HTTP and API foundations · 35 min**

???
A backend API is a contract between the client and the server. This lesson follows that contract from the incoming request through validation to the response.

---

<!-- layout: statement -->
# The request–response mental model

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Optional proxy
    participant A as Application
    C->>C: Resolve host and establish connection
    C->>P: Send HTTP request when proxy is present
    P->>A: Forward request
    A->>A: Route, validate, perform work
    A-->>P: Return status, headers, optional body
    P-->>C: Forward response


**Application sequence:** receive → route → validate → act → respond

```
???
The network path can include connection setup and an optional proxy, depending on deployment. At the application level, focus on receiving the request, matching a route, validating input, doing the work, and returning a response.

---

<!-- layout: statement -->
# What arrives at the backend?

http
POST /v1/books HTTP/1.1
Host: localhost:3000
Content-Type: application/json

{"title":"Kindred","author":"Octavia E. Butler"}


- **Method:** `POST` · **Target:** `/v1/books`
- **Headers:** metadata such as the body’s media type
- **Body:** bytes that the application must parse and validate
- Typical stages: parse → match route → check request → run logic → write response

???
The client’s intention does not make the body a trusted application object; the server receives bytes. Check the route and headers, parse the body, and validate its shape before relying on any client-provided value.

---

<!-- layout: statement -->
# Resources, methods, and outcomes

| Intent | Example | Typical response |
|---|---|---|
| Read collection | `GET /v1/books` | `200 OK` |
| Read one book | `GET /v1/books/42` | `200 OK` or `404 Not Found` |
| Create a book | `POST /v1/books` | `201 Created` |
| Replace / partially update | `PUT` / `PATCH /v1/books/42` | Often `200` or `204` |
| Delete a book | `DELETE /v1/books/42` | Often `204 No Content` |

A path names the resource; the method expresses the requested action. `PUT` and `PATCH` represent different update intents.

???
Use nouns such as `/v1/books` and `/v1/books/42` to identify collections and individual resources. Choose and document the behavior for each method, including whether a successful response includes a body.

---

<!-- layout: statement -->
# Validate the JSON contract at the boundary

For `POST /v1/books`, require a JSON object with:

- `title`: non-empty string, at most 120 JavaScript string code units
- `author`: non-empty string, at most 120 JavaScript string code units
- No unexpected fields in this example

**Separate the checks:** supported media type → valid JSON syntax → valid contract

- Malformed JSON: `400 Bad Request`
- Valid JSON with invalid fields: `422 Unprocessable Content`
- Unsupported media type: `415 Unsupported Media Type`

???
Valid JSON syntax does not guarantee valid API data: a number or an empty string can be valid JSON and still violate the contract. Validate near the request boundary so application logic does not have to guess what values it received.

---

<!-- layout: statement -->
# Make errors predictable

Use the same documented shape for failures:


{
  "error": {
    "code": "validation_error",
    "message": "Book fields are invalid.",
    "details": [{ "field": "title", "message": "Must be a non-empty string." }]
  }
}


- `404`: unknown path or resource · `405`: path exists, method unsupported (`Allow` header)
- `413`: body exceeds the limit · `500`: unexpected server failure
- Keep public messages useful and safe; do not expose stack traces or secrets.

???
A stable machine-readable code helps clients handle failures, while a readable message and details help explain them. RFC 9457 is one standard error format; a custom envelope is also an option when it is documented and used consistently.

---

<!-- layout: statement -->
# Worked example: create a book

With the lesson’s Node.js server running on port `3000`, run:

```bash
curl -i -X POST http://127.0.0.1:3000/v1/books \
  -H 'Content-Type: application/json' \
  -d '{"title":"Kindred","author":"Octavia E. Butler"}'


Expect **`201 Created`**, a JSON book such as `{"id":"1","title":"Kindred","author":"Octavia E. Butler"}`, and `Location: /v1/books/1`.

The example uses in-memory data: restarting the process clears it. Its request body limit is 16 KiB.

```
???
The example accepts a book only after checking the media type, parsing JSON, and validating both fields. Try `GET /v1/books/1` to read the created item, or request an ID that does not exist to see a consistent `404` error.

---

<!-- layout: statement -->
# Common mistakes and design choices

| Avoid | Prefer |
|---|---|
| Treating malformed JSON and invalid fields as the same case | `400` for malformed JSON; `422` for contract violations |
| Returning `404` when the path exists but the method is unsupported | `405` plus an `Allow` header |
| Parsing a `204 No Content` response as JSON | Treat `204` as a response with no body |
| Returning unrelated error shapes or internal stack traces | A documented, consistent, safe error contract |

???
Status codes and response bodies work together to tell clients what happened. Decide deliberately whether successful operations return a representation or no body, and make the choice consistent with the route’s documented behavior.

---

<!-- layout: statement -->
# Practise: trace the failure

For each request, predict the status and error code before sending it:

1. Valid JSON, but `title` is an empty string.
2. A body that is not valid JSON.
3. A request to `/v1/books/999` when that book is absent.
4. `PATCH /v1/books` when the collection supports only `GET` and `POST`.

Then inspect the response body and headers. Ask: did the failure happen at routing, media-type checking, parsing, validation, or application work?

???
Use the response to locate the stage that rejected the request rather than treating every failure as a server bug. Compare the result with the API contract, including the error code, details, and any required headers.

---

<!-- layout: recap -->
# Recap: make the contract clear

- Trace the request: **receive → route → validate → act → respond**.
- Use resource paths, deliberate methods, and meaningful status codes.
- Define the JSON shape and validate it before business logic uses it.
- Keep errors consistent, useful, and safe to expose.

**Next:** practise implementing and testing these boundaries in a backend service.

???
A predictable API lets clients distinguish success, invalid input, missing resources, unsupported methods, and server failures. Keep the route, request schema, status codes, headers, and error format aligned as one contract.
