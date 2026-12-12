---
title: "HTTP in Practice: Methods, Responses, and API Contracts"
slug: "02-http-in-practice"
number: 2
module: "http-in-practice"
summary: "Learn to read HTTP exchanges, select methods and status codes, understand caching headers, and test an API against its contract."
objectives:
  - "Choose HTTP methods and status codes that match an operation."
  - "Read request and response headers, including content types and cache directives."
  - "Explain how a client can revalidate a cached response."
  - "Test an API request and compare its response with a documented contract."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "JSON Data Interchange Format, RFC 8259"
    url: "https://www.rfc-editor.org/rfc/rfc8259"
  - title: "HTTP Semantics, RFC 9110"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "MDN HTTP Overview"
    url: "https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview"
---


## Why this matters

A frontend developer submits a form to create a task. The server returns `200 OK`, but the task does not appear in the list. Another developer retries the same request and creates two tasks. A third sees a blank page because the client tries to parse an empty response as JSON.

These are not unusual edge cases. They are signs that the client and server do not agree about the HTTP exchange. The method says what kind of operation the client intends. The status code reports the result. Headers describe the representation and constraints around it. The body carries data, when a body is appropriate.

Knowing how those parts fit together helps you debug integrations without guessing. It also lets you test an API against its contract: the documented methods, paths, inputs, outputs, and error cases. You do not need to memorize every status code. You do need a reliable way to reason from the request to the response.

## Mental model

Think of HTTP as a message exchange with two participants: a client asks for something, and a server responds. A request has a method, a target (usually a path), headers, and sometimes a body. A response has a status code, headers, and sometimes a body. JSON is one possible body format; it is not the protocol itself.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: Method + path + headers + optional body
    Note over S: Check the request and perform the operation
    S-->>C: Status + headers + optional body
    Note over C: Interpret status, headers, and body
```

A header is metadata attached to a message. For example, `Content-Type` describes the format of a body, while `Accept` tells the server which response formats the client can handle. `Content-Type` and `Accept` are related, but they do different jobs.

An API contract makes these expectations explicit. It might be written in prose, a table, or an OpenAPI document. Treat it as a promise between client and server: requests should match its rules, and responses should match its documented outcomes. Real systems can have undocumented behavior, so test what is documented and report mismatches rather than silently assuming a behavior.

## Methods, status codes, and headers

Choose a method based on the operation, not on the shape of the URL or the programming language used by the client. The most common methods have defined semantics:

| Method | Typical intent | Important property |
|---|---|---|
| `GET` | Read a resource | Safe: it is not intended to change server state |
| `POST` | Submit data for processing or create something | Repeating it can have additional effects |
| `PUT` | Create or replace the state at a known target | Idempotent in its intended effect |
| `PATCH` | Apply a partial change | Exact behavior depends on the API contract |
| `DELETE` | Remove a resource | Idempotent in its intended effect |

“Safe” means the client does not request a state-changing action. “Idempotent” means repeating the same request has the same intended effect as making it once. That does not guarantee identical response codes or bodies on every attempt. For example, a service might return `204` after the first deletion and `404` after a later one, even though the resource remains deleted.

Status codes summarize the outcome. A `2xx` response indicates success; `4xx` usually indicates a problem with the request or requested resource; `5xx` indicates that the server failed to fulfill an apparently valid request. Choose a specific code from the contract rather than treating all success or error responses as interchangeable:

- `200 OK` commonly returns a representation for a successful read or operation.
- `201 Created` indicates that a resource was created. A `Location` header can identify it.
- `204 No Content` indicates success with no response content.
- `400 Bad Request` can report invalid request data.
- `401 Unauthorized` concerns authentication; `403 Forbidden` means the server refuses the request.
- `404 Not Found` says the target resource was not found.
- `500 Internal Server Error` is a server-side failure.

These are common uses, not a substitute for an API’s documented rules. For example, an API can document a different status for a particular operation. The client should handle the documented range of outcomes, including errors, rather than assuming every successful operation returns JSON.

Headers can clarify how to interpret those outcomes. A JSON request body is commonly sent with `Content-Type: application/json`. A client that expects JSON can send `Accept: application/json`. If the server receives a body in a format it does not support, or the client asks for a response format it cannot provide, the API may reject or negotiate the request according to its contract.

## Requests, responses, and caching

A response body is not guaranteed to exist. `204 No Content` has no content, and a `304 Not Modified` response is used during cache revalidation rather than to send a fresh representation. Code should check the status and response headers before trying to parse JSON.

Caching can reduce repeated transfers, but it follows explicit HTTP rules. A server can send `Cache-Control` to describe whether a response may be stored and how it can be reused. For example, `private, max-age=60` allows a private cache to reuse a fresh response for up to 60 seconds. `no-store` says not to store the response. `no-cache` does **not** mean “do not store”; it means a stored response must be validated before reuse.

A validator such as an `ETag` can identify a representation. A client that has a cached representation can later send `If-None-Match` with its validator. If the representation has not changed, the server can return `304 Not Modified`; the client can reuse its stored body. If it has changed, the server returns a current representation instead. A `304` response has no representation body. Do not assume every API supports validators or caching: check its headers and contract.

```mermaid
sequenceDiagram
    participant C as Client cache
    participant S as Server
    C->>S: GET /tasks/7
    S-->>C: 200 + ETag + task JSON
    Note over C: Store response if caching rules allow
    C->>S: GET /tasks/7 + If-None-Match
    alt Representation unchanged
        S-->>C: 304, no body
        Note over C: Reuse stored task JSON
    else Representation changed
        S-->>C: 200 + current task JSON
    end
```

An `ETag` is a validator, not a promise that the representation will remain unchanged. Caches also must respect directives and other rules; do not infer that a response is reusable merely because it has an `ETag`.

```json
{
  "type": "stackshade-animation",
  "version": 1,
  "frames": [
    {
      "label": "Request",
      "text": "The client sends GET with an If-None-Match validator.",
      "highlight": ["request", "If-None-Match"]
    },
    {
      "label": "Check",
      "text": "The server compares the validator with the current representation.",
      "highlight": ["server", "ETag"]
    },
    {
      "label": "Reuse",
      "text": "A 304 response has no body; the client reuses its stored representation.",
      "highlight": ["304", "client cache"]
    }
  ]
}
```

## Read and test an API contract

A useful API contract describes more than a URL. For each operation, look for the method and path, required headers, path and query parameters, request body shape, possible status codes, response body shape, and relevant headers. It should also describe important errors and constraints, such as whether a field is required or whether a value has a particular type.

A contract can be summarized like this:

| Operation | Request | Expected outcomes |
|---|---|---|
| Read task | `GET /tasks/{id}` | `200` with a task; `404` if missing |
| Create task | `POST /tasks` with a title | `201` with the created task and its location; `400` for invalid input |

To test a contract, make a request that follows it, then compare the actual response with the documented result. Check the status first, then the headers, then the body. A response can have valid JSON and still violate the contract: for example, it might return the wrong status, omit a required field, or label the body with the wrong content type.

```mermaid
flowchart TD
    A[Read documented operation] --> B[Build method, path, headers, and body]
    B --> C[Send request]
    C --> D{Status matches a documented outcome?}
    D -- No --> E[Record the mismatch]
    D -- Yes --> F{Headers and body match that outcome?}
    F -- No --> E
    F -- Yes --> G[Contract check passes for this case]
```

Testing one example checks only that example. Include valid input, invalid input, missing resources, and relevant boundary cases described by the contract. If the API uses OpenAPI, its document can describe paths, operations, schemas, and responses in a machine-readable form. It does not mean every implementation detail is automatically tested; tools and tests still need to compare actual behavior with the specification.

## Worked example

We will run a small local API and inspect its responses with `curl`. The API has two documented operations: `GET /tasks/7` returns a task, and `POST /tasks` creates one when the JSON body contains a non-empty string `title`. The example also returns an `ETag` for the read operation. It is for local learning, not production use.

Save this as `api.py`:

```python
from http.server import BaseHTTPRequestHandler, HTTPServer
import json

def send_json(handler, status, payload, extra_headers=None):
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    for name, value in (extra_headers or {}).items():
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(body)

class API(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path != "/tasks/7":
            send_json(self, 404, {"error": "Task not found"})
            return

        etag = '"task-7-v1"'
        cache_headers = {
            "ETag": etag,
            "Cache-Control": "private, max-age=60",
        }
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            for name, value in cache_headers.items():
                self.send_header(name, value)
            self.end_headers()
            return

        send_json(
            self, 200,
            {"id": 7, "title": "Review HTTP", "done": False},
            cache_headers,
        )

    def do_POST(self):
        if self.path != "/tasks":
            send_json(self, 404, {"error": "Route not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length))
        except (ValueError, TypeError):
            send_json(self, 400, {"error": "Expected a JSON object with a title"})
            return

        if not isinstance(data, dict) or not isinstance(data.get("title"), str):
            send_json(self, 400, {"error": "Expected a JSON object with a title"})
            return
        title = data["title"].strip()
        if not title:
            send_json(self, 400, {"error": "Title must not be empty"})
            return

        send_json(
            self, 201,
            {"id": 8, "title": title, "done": False},
            {"Location": "/tasks/8", "Cache-Control": "no-store"},
        )

HTTPServer(("127.0.0.1", 8000), API).serve_forever()
```

Run `python3 api.py` in one terminal. In another, request the task:

```sh
curl -sS http://127.0.0.1:8000/tasks/7
```

Expected body:

```json
{"id": 7, "title": "Review HTTP", "done": false}
```

The method is `GET`, the target is `/tasks/7`, and the response is `200`. The server labels the body as JSON, includes an `ETag`, and permits a private cache to treat it as fresh for 60 seconds. To inspect the status and content type without printing variable server and date headers, run:

```sh
curl -sS -o /dev/null -w 'status=%{http_code}\ncontent_type=%{content_type}\n' \
  http://127.0.0.1:8000/tasks/7
```

Expected output:

```text
status=200
content_type=application/json; charset=utf-8
```

Now test conditional revalidation. Include the validator returned by the server:

```sh
curl -sS -o /dev/null -w 'status=%{http_code}\nsize=%{size_download}\n' \
  -H 'If-None-Match: "task-7-v1"' \
  http://127.0.0.1:8000/tasks/7
```

Expected output:

```text
status=304
size=0
```

The zero-byte result is expected: the client would use its stored representation. This demonstration does not simulate a browser cache; it sends the validator directly.

Create a task by sending JSON. `-H` sets the request body’s media type, and `-d` supplies the body:

```sh
curl -sS -D /tmp/task-headers -o /tmp/task-body \
  -H 'Content-Type: application/json' \
  -d '{"title":"Write tests"}' \
  http://127.0.0.1:8000/tasks
grep -E '^(HTTP/|Content-Type:|Location:|Cache-Control:)' /tmp/task-headers
cat /tmp/task-body
```

Expected relevant output:

```text
HTTP/1.1 201 Created
Content-Type: application/json; charset=utf-8
Location: /tasks/8
Cache-Control: no-store
{"id": 8, "title": "Write tests", "done": false}
```

`curl -d` uses `POST` unless another method is selected. The contract’s creation operation is a `POST`, so the request matches it. The `201` response and `Location` header identify the creation outcome; `no-store` prevents storing this response under the example’s caching policy.

Finally, send invalid input:

```sh
curl -sS -w '\nstatus=%{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"title":"   "}' \
  http://127.0.0.1:8000/tasks
```

Expected output:

```text
{"error": "Title must not be empty"}
status=400
```

The example distinguishes a valid JSON document from a valid API request. The blank title is valid JSON, but it violates the API’s input rule. A real API might document different validation details or status codes, so follow its contract rather than copying this example’s choices.

## Trade-offs and failure modes

Caching can make repeated reads faster and reduce transferred data, but it can also expose stale information if the rules are misunderstood. A short freshness lifetime may be appropriate for data that changes often; longer reuse may be acceptable for stable data. These are design choices, not universal defaults. Sensitive responses need careful cache directives, and a client should not treat `private` as a substitute for access control.

Retries have similar trade-offs. Retrying a failed `GET` is usually safer than repeating a `POST` that may have succeeded even though its response was lost. The server might have created the resource before the network failed. A client should follow the API’s retry guidance and use idempotency mechanisms if the API documents them. Do not assume a method name alone guarantees that an application-level operation is safe to repeat.

Status handling must also account for an empty body, malformed JSON, and unexpected content types. A proxy, server, or network can produce an error response different from the success shape. A robust client checks the status and content type, handles the documented error format, and reports unexpected responses clearly.

## Common mistakes

- **Treating every `2xx` response as JSON.** A `204` has no content. Check the status before parsing a body.
- **Confusing request and response media types.** `Content-Type` describes the body being sent; `Accept` describes response formats the client can accept.
- **Using `POST` for every operation.** Use the method that matches the intended operation and contract.
- **Calling `no-cache` “do not store.”** It means a stored response needs validation before reuse. `no-store` is the directive for not storing.
- **Assuming a `304` contains updated JSON.** It does not; the client needs a matching stored response.
- **Reading only the body.** Status and headers can change how the body should be handled or whether one exists.
- **Treating an example response as the whole contract.** Test documented error cases and required fields, not just the happy path.

## In an interview

If asked how you would debug a frontend request that “doesn’t work,” describe a sequence: inspect the method and URL, compare headers and body with the contract, then examine the status and response headers before parsing the body. Ask whether the response is a success, an expected client error, or a server failure. Check whether the request could safely be retried and whether caching affects what the client sees.

If asked to choose a method for creating a resource, explain why `POST` is common, then mention the contract’s response, often `201 Created` with a `Location` header. If asked about `PUT`, distinguish replacement at a known target and its idempotent intended effect from `POST` processing. Good answers state assumptions: APIs can define particular behavior, and the contract is the source to verify.

## Practice

Use the local server from the worked example.

1. Request `/tasks/9`. What status and body do you expect? Why?
2. Send a `POST` request with `{"title":""}`. Compare its status and error body with the contract.
3. For `GET /tasks/7`, list the method, path, response status, content type, cache directive, and validator.
4. Explain why the second conditional request can return `304` without JSON.
5. Suppose a client receives `201` but cannot read the response body because the connection closes. Is it always safe to repeat the `POST`? What would you check in the API contract?

For each test, record the request and the complete relevant response: status, headers, and body. If your result differs from the expected behavior, check that the server is running, the path and method are correct, and the body is valid JSON. Then identify whether the discrepancy is in your request, the implementation, or the contract.

## Recap

HTTP requests pair a method and target with headers and sometimes a body. Responses pair a status with headers and sometimes a body. Use method semantics to reason about operations, but follow the API contract for exact behavior. Check `Content-Type`, status codes, and cache directives before interpreting or reusing a response. Test both successful and error cases, and treat unexpected behavior as a mismatch to investigate—not as an undocumented default.

## Further reading

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) — methods, status codes, and message fields.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) — cache directives and validation.
- [RFC 8259: JSON](https://www.rfc-editor.org/rfc/rfc8259) — JSON syntax and interoperability.
- [OpenAPI Specification 3.1.1](https
