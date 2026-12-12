<!-- layout: title -->
# HTTP in Practice
## Methods, responses, and API contracts

**In this lesson:** read HTTP exchanges, choose methods and status codes, understand caching, and check an API against its contract.

???
HTTP is a message exchange between a client and a server. We will use the request, response, and API contract together to reason about what an operation should do. By the end, you should be able to inspect an exchange without guessing.

---

<!-- layout: statement -->
# One exchange, two messages

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: Method + path + headers + optional body
    Note over S: Check request and perform operation
    S-->>C: Status + headers + optional body
    Note over C: Interpret status, headers, and body


JSON is one possible body format—not the HTTP protocol itself.

???
A request has a method and target, headers, and sometimes a body. A response has a status code, headers, and sometimes a body. Check all of those parts because a valid body alone does not tell you whether the exchange followed the contract.
```

---

<!-- layout: statement -->
# Choose a method by intent

| Method | Typical intent | Key property |
|---|---|---|
| `GET` | Read a resource | Safe: not intended to change state |
| `POST` | Submit data or create something | Repeating it can have additional effects |
| `PUT` | Create or replace state at a known target | Idempotent intended effect |
| `PATCH` | Apply a partial change | Behavior depends on the contract |
| `DELETE` | Remove a resource | Idempotent intended effect |

**Idempotent** means repeating a request has the same intended effect—not necessarily the same response.

???
Select the method based on the operation and the API contract, not the URL shape or client language. Safe means the client is not asking to change server state. Idempotency concerns the intended effect, so repeated requests can still receive different status codes or bodies.

---

<!-- layout: statement -->
# Read the outcome before the body

- `2xx`: success; use the specific documented result.
- `200 OK`: commonly returns a representation.
- `201 Created`: resource created; `Location` can identify it.
- `204 No Content`: success with no response content.
- `4xx`: usually a request or resource problem; examples include `400`, `401`, `403`, and `404`.
- `5xx`: the server failed to fulfill an apparently valid request.

Follow the contract: not every success returns JSON.

???
Start by checking the status, then consult the contract for what that status means for this operation. A `204` has no content, while a `201` can identify a new resource with a `Location` header. Handle documented errors rather than treating all non-success responses as the same case.

---

<!-- layout: statement -->
# Headers and cache revalidation

```mermaid
sequenceDiagram
    participant C as Client cache
    participant S as Server
    C->>S: GET /tasks/7
    S-->>C: 200 + ETag + task JSON
    Note over C: Store only if caching rules allow
    C->>S: GET /tasks/7 + If-None-Match
    alt Representation unchanged
        S-->>C: 304, no body
        Note over C: Reuse stored representation
    else Representation changed
        S-->>C: 200 + current task JSON
    end


- `Content-Type` describes the body being sent; `Accept` describes response formats the client can handle.
- `no-store`: do not store. `no-cache`: validate a stored response before reuse.
- `ETag` is a validator; `If-None-Match` sends it back for revalidation.

???
A client can send an `ETag` validator with `If-None-Match` to ask whether its stored representation is still current. If unchanged, the server can return `304 Not Modified` without a body, and the client reuses its stored representation. Caching is governed by directives and the contract; an `ETag` alone does not mean a response can always be reused.
```

---

<!-- layout: statement -->
# Test the API contract

For each operation, find its:

- Method and path, plus required headers and parameters
- Request body shape and constraints
- Possible status codes, response body, and relevant headers

Then compare the actual exchange with the documented outcome: **status → headers → body**.

???
A contract may be written in prose, a table, or OpenAPI. Check both successful and documented error cases because valid JSON can still violate the contract by using the wrong status, omitting a required field, or sending the wrong content type. Record mismatches instead of assuming undocumented behavior is correct.

---

<!-- layout: statement -->
# Try the local example

With the lesson's example server running at `127.0.0.1:8000`, run:

```bash
curl -sS -i http://127.0.0.1:8000/tasks/7

curl -sS -i \
  -H 'If-None-Match: "task-7-v1"' \
  http://127.0.0.1:8000/tasks/7

curl -sS -i \
  -H 'Content-Type: application/json' \
  -d '{"title":"Write tests"}' \
  http://127.0.0.1:8000/tasks


Expect `200` for the read, `304` with no body when unchanged, and `201` plus a `Location` header for creation.

???
These commands assume the local server from the lesson is already running. The first request reads a task, the second sends its validator, and the third submits a JSON body to create a task. Inspect the status and headers as well as the body to compare each result with the documented operation.
```

---

<!-- layout: statement -->
# Interpret results—and retry carefully

**Creation example:** `POST /tasks` with a non-empty string `title` returns `201`, a task body, and `Location`; a blank title returns `400` with an error body.

**Trade-offs to remember:**
- Caching can reduce transfers, but stale data and sensitive responses need careful cache rules.
- A failed `GET` is usually safer to retry than a `POST` whose response was lost.
- A server may have completed a `POST` before the connection failed; check retry guidance and documented idempotency mechanisms.

???
Valid JSON is not necessarily a valid API request: a blank title is valid JSON but violates this example's input rule. A lost response does not prove that a creation request failed, so repeating a `POST` may create an additional resource. Follow the API's retry guidance rather than assuming a method name guarantees safe repetition.

---

<!-- layout: statement -->
# Common mistakes to catch

- Parsing every `2xx` body as JSON—even when the response is `204`.
- Confusing request `Content-Type` with response `Accept`.
- Using `POST` for every operation instead of matching the method to intent and contract.
- Treating `no-cache` as `no-store`.
- Expecting a `304` response to contain updated JSON.
- Checking only the body and skipping status, headers, and error cases.

???
These mistakes often make a working exchange look broken—or hide a real contract mismatch. Check whether a body exists before parsing it, and use each header according to its role. When debugging, inspect the method and target, then status and headers, then the body.

---

<!-- layout: statement -->
# Practise with the example API

1. Request `/tasks/9`: predict the status and body.
2. Submit `{"title":""}` to `POST /tasks`: compare the error with the contract.
3. For `GET /tasks/7`, record its status, content type, cache directive, and validator.
4. Explain why an unchanged conditional request can return `304` without JSON.
5. If a `POST` response is lost, decide what contract guidance you need before retrying.

???
For each case, record the request and the relevant response status, headers, and body. Include both valid and invalid inputs, and compare what you observe with the documented behavior. If results differ, check the request first, then investigate whether the implementation or contract explains the mismatch.

---

<!-- layout: recap -->
# Recap: reason from request to response

- Match the method to the intended operation and follow the contract.
- Check status and headers before interpreting or parsing a body.
- Respect cache directives; use validators and `304` responses correctly.
- Test success, error, and relevant boundary cases—not just one example.

**Next step:** use these checks on an API you already work with.

???
HTTP exchanges combine methods, targets, headers, statuses, and sometimes bodies. Method semantics help you reason about an operation, while the API contract defines the exact expected behavior. When testing or debugging, compare the full exchange and treat unexpected results as something to investigate.
