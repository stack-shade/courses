---
title: "Web Application Security: Safer Inputs, Access, and Sessions"
slug: "02-web-application-security"
number: 2
module: "web-application-security"
summary: "Learn practical ways to handle untrusted input, enforce access decisions, encode output, and protect browser sessions against common web application risks."
objectives:
  - "Use parameterized queries and context-aware validation to reduce injection risk."
  - "Check authorization on every request that accesses a protected resource."
  - "Encode untrusted output for its destination context to prevent cross-site scripting."
  - "Use CSRF defenses and appropriate cookie attributes to protect authenticated actions."
  - "Test and document security fixes in an authorised local environment."
prerequisites: []
estimatedMinutes: 45
status: "draft"
sources:
  - title: "OWASP Application Security Verification Standard"
    url: "https://owasp.org/www-project-application-security-verification-standard/"
  - title: "OWASP Web Security Testing Guide"
    url: "https://owasp.org/www-project-web-security-testing-guide/"
  - title: "OWASP Cheat Sheet Series"
    url: "https://cheatsheetseries.owasp.org/"
---


## Why this matters

A user reports that a private invoice appears when they change the number in a URL. Another user says a search term made the page display unexpected markup. Both reports may come from one underlying mistake: treating data from a browser as trustworthy.

Imagine a small application with a page at `/invoices/41`. The server checks that the requester is signed in, then loads invoice 41. But it never checks whether that requester is allowed to see invoice 41. The URL is not secret, and being signed in is not the same as being authorised. In a related search feature, the application puts a submitted term directly into a database query or HTML response. That can create injection or cross-site scripting (XSS) risk.

These issues are common because web applications constantly cross trust boundaries. Browsers send values users can alter; servers use those values to query databases, choose records, and generate pages. The core defensive habit is to decide what each value means, validate it where appropriate, and apply the right protection at every boundary.

This lesson uses small examples to make those decisions visible. The examples are for your own local code or an authorised lab, not for testing systems without permission.

## Mental model

Think of a request as a set of claims, not proof. A user ID, record ID, role name, search string, or hidden form value can be changed by the client. Authentication answers “who is making this request?” Authorization answers “may this identity perform this action on this object?” Input handling and output encoding answer different questions again: “is this value valid for its intended use?” and “can this value be safely displayed in this context?”

A useful flow is:

```mermaid
flowchart LR
    B[Browser request] -->|untrusted values| V[Validate shape and limits]
    V --> A[Authenticate and authorize]
    A --> Q[Use safe database operation]
    Q --> R[Apply business rules]
    R --> E[Encode for output context]
    E --> B
```

Validation does not make a string safe for every use. A string acceptable as a search term can still need encoding before it appears in HTML. Likewise, an encoded value is not automatically authorised to identify a private record. Keep these controls separate.

For each request, ask: what is the resource, what action is being requested, which identity is acting, and where does each client-controlled value go? Then test both permitted and denied cases. A secure design should fail closed: if the policy or resource lookup cannot be established, do not grant access.

```json
{
  "frames": [
    {"label": "Request", "description": "The browser sends a record ID and other client-controlled values."},
    {"label": "Decision", "description": "The server authenticates the identity and checks the requested action against the resource."},
    {"label": "Response", "description": "Only permitted data is processed and output is encoded for its destination."}
  ]
}
```

## Injection and unsafe input handling

Injection happens when data is interpreted as part of a command or query rather than as data. SQL injection is a well-known example: code builds a query by joining SQL syntax with a submitted value. If the value contains characters that alter the query structure, the database may interpret the result differently than intended.

Prefer parameterized queries. The SQL statement defines the operation; the database driver passes values separately. Do not “solve” this by deleting punctuation or trying to recognise every dangerous string. Such filters are brittle, and legitimate input may contain punctuation. Validate business requirements—such as a maximum length or an allowed date range—but use parameterization to keep values separate from query syntax.

Parameters generally represent values, not arbitrary SQL structure. For example, a sort-column name may not be usable as a normal query parameter. If users can choose a sort order, map a small set of approved names to fixed, developer-written query fragments. Never concatenate a raw client value into an identifier or clause.

```mermaid
flowchart TD
    I[Submitted value] --> P{Used as a value?}
    P -->|Yes| B[Bind as a query parameter]
    P -->|No: identifier or syntax| L[Select from a fixed allow-list]
    B --> D[Database]
    L --> D
```

Also set sensible limits on length, number of items, and request size. These limits support reliability and business rules; they do not replace safe query construction. Log enough context to investigate failures, but avoid recording passwords, session tokens, or other secrets.

## Broken access control

Access control is a server-side decision for each protected operation. A page may hide a button from a user, but that is only presentation. The server must still check permission when a request arrives, because clients can send requests without using the page as designed.

Use a policy that considers the authenticated identity, the action, and the target resource. For a personal document, ownership may be sufficient. In a team application, the rule may also consider membership, role, document state, and organization. Decide these rules explicitly instead of relying on the shape or difficulty of a record ID.

A common defensive pattern is to load the record within the permitted scope, or load it and then enforce a clear authorization check before returning data or making changes. Apply the check to reads, updates, exports, and deletes. Avoid checking only at the start of a workflow and assuming later requests remain authorised.

```mermaid
flowchart TD
    R[Request for object and action] --> I{Authenticated identity?}
    I -->|No| N[Deny or request sign-in]
    I -->|Yes| O[Load object and policy facts]
    O --> P{Policy permits this action?}
    P -->|No or unknown| D[Deny without sensitive data]
    P -->|Yes| X[Perform action and record outcome]
```

Use consistent denial behavior, while following the application’s product and privacy needs. For example, an application might avoid revealing whether another person’s record exists. The important rule is that a denial must not accidentally include protected data or perform part of a forbidden update.

## XSS and output encoding

XSS occurs when attacker-controlled content is treated as executable content in a page viewed by another user. A stored comment, profile name, or search term can become dangerous if inserted into an HTML response without the right protection. The browser interprets HTML, JavaScript, CSS, and URLs according to different rules, so “escape the string” is not one universal operation.

Prefer a templating system that escapes values by default, and avoid APIs that interpret strings as raw HTML unless there is a specific, carefully reviewed need. Encode at the point where data enters an output context. HTML text, HTML attributes, JavaScript, CSS, and URL components have different encoding requirements. A value safely encoded for HTML text may not be safe inside a script or URL.

If users are allowed to author formatted content, use a maintained HTML sanitization library configured for the allowed markup. Sanitization is different from output encoding: sanitization permits a defined subset of markup, while encoding displays markup as text. A Content Security Policy can add a useful layer, but it does not replace safe rendering.

## CSRF, cookies, and session safety

Cross-site request forgery (CSRF) is a risk when a browser automatically includes a user’s credentials with a request that causes a state change. A malicious site may try to make a signed-in browser submit an unwanted action. The server should require evidence that the action came through an expected application flow, not merely that a session cookie was present.

For state-changing requests, a common defense is a CSRF token associated with the user’s session. Generate it unpredictably, keep the expected value server-side or in an appropriately protected session, and verify the submitted value before changing state. A token should not be exposed in a URL. SameSite cookie settings can reduce some cross-site request scenarios, but should be treated as defense in depth rather than a universal replacement for a CSRF design. Applications using non-cookie authentication or unusual navigation flows may need different controls.

Session cookies should be sent only over HTTPS in production. `Secure` restricts transmission to secure connections; `HttpOnly` prevents JavaScript from reading the cookie; `SameSite` influences cross-site cookie sending. These attributes address different concerns. `HttpOnly`, for example, does not stop a browser from sending a cookie with a request, so it is not by itself a CSRF defense. Protect session lifecycle too: rotate session identifiers when authentication or privilege changes, expire sessions according to the application’s needs, and invalidate them on logout.

```mermaid
sequenceDiagram
    participant U as User browser
    participant A as Application
    U->>A: Request page with session cookie
    A-->>U: Form and session-bound CSRF token
    U->>A: State change with cookie and token
    A->>A: Verify session, token, and authorization
    A-->>U: Apply permitted change or deny
```

## Worked example

The following Python 3 example uses only the standard library. It demonstrates four separate controls: parameterized SQL, an ownership check, HTML output encoding, and a session-bound CSRF-token comparison. It is a small logic exercise, not a production web application. A real application must connect these checks to its authentication framework, session store, routing, and database transaction rules.

Save as `lesson_demo.py` and run `python3 lesson_demo.py`:

```python
import html
import hmac
import secrets
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE documents (id INTEGER, owner_id INTEGER, title TEXT)")
db.execute("INSERT INTO documents VALUES (41, 7, 'Budget')")
db.commit()

def search_title(value):
    return db.execute(
        "SELECT id, title FROM documents WHERE title = ?",
        (value,),
    ).fetchall()

def can_read_document(user_id, document_id):
    row = db.execute(
        "SELECT owner_id FROM documents WHERE id = ?",
        (document_id,),
    ).fetchone()
    return row is not None and row[0] == user_id

def csrf_matches(expected, submitted):
    return (
        isinstance(expected, str)
        and isinstance(submitted, str)
        and hmac.compare_digest(expected, submitted)
    )

probe = "x' OR 1=1 --"
untrusted_text = "<script>alert(1)</script>"
session_token = secrets.token_urlsafe(32)

print("parameterized search rows:", search_title(probe))
print("other user's document readable:", can_read_document(8, 41))
print("escaped output:", html.escape(untrusted_text, quote=True))
print("valid CSRF token:", csrf_matches(session_token, session_token))
print("wrong CSRF token:", csrf_matches(session_token, "wrong"))
```

Expected output:

```text
parameterized search rows: []
other user's document readable: False
escaped output: &lt;script&gt;alert(1)&lt;/script&gt;
valid CSRF token: True
wrong CSRF token: False
```

The search input is treated as one title value, not SQL syntax. The ownership function denies a different user; in a real system, the caller’s identity must come from trusted authentication state, not a submitted user ID. The HTML example is safe for display as HTML text, but do not assume its output is safe to place inside JavaScript, CSS, or a URL.

The token comparison only illustrates the verification step. A real application should generate a token using a cryptographically secure source, bind it to the authenticated session, send it through a protected form or request mechanism, and reject missing or incorrect tokens before the state change. Also check authorization for that state change. CSRF validation does not grant permission.

## Trade-offs and failure modes

Security controls add rules that developers must maintain. Parameterization is usually straightforward for values, but dynamic query structure requires a deliberate allow-list. An allow-list must be small and fixed; building it from user-supplied fragments defeats its purpose.

Authorization checks can be duplicated across routes and drift over time. Centralized policy helpers or framework authorization mechanisms can improve consistency, but only if every relevant operation uses them. Tests should include a user who is allowed, one who is not, and a missing or deleted resource.

Encoding choices depend on the output context. A generic escaping function is not a safe substitute for understanding where the value is inserted. Use framework-supported contextual escaping and avoid raw-output shortcuts. CSRF tokens also add complexity to APIs, asynchronous requests, and multi-tab workflows; choose a design that fits the application and test its actual request paths.

Cookie settings can affect legitimate flows, especially cross-site identity or payment integrations. Choose settings based on the application’s requirements, serve production sessions over HTTPS, and test supported browser flows. Do not loosen settings broadly just to make one integration work.

## Common mistakes

- Checking that a user is signed in but never checking whether they may access the requested object.
- Hiding a control in the interface and treating that as authorization.
- Concatenating values into SQL, then relying only on character filtering.
- Treating validation, SQL parameterization, sanitization, and output encoding as interchangeable.
- Encoding for HTML text and reusing the result in a different context.
- Assuming `HttpOnly` blocks CSRF or that SameSite settings solve every cross-site request risk.
- Accepting a missing CSRF token “temporarily” on a state-changing route.
- Trusting a user ID or role sent by the browser instead of deriving identity from the authenticated session.
- Returning detailed error messages that expose private records or internal implementation details.

## In an interview

**How do parameterized queries prevent SQL injection?** They keep values separate from the query structure, so a value is interpreted as data rather than SQL syntax. For dynamic identifiers, use a fixed allow-list because ordinary value parameters do not represent arbitrary query structure.

**What is the difference between authentication and authorization?** Authentication establishes an identity. Authorization decides whether that identity may perform a particular action on a particular resource. Authorization must be enforced server-side on each relevant operation.

**Why is output encoding context-specific?** Browsers parse HTML text, attributes, scripts, styles, and URLs differently. The correct encoding depends on where the value is inserted. Prefer contextual template escaping and avoid raw HTML insertion.

**Why are secure cookie attributes not a complete CSRF defense?** They reduce particular risks, but cookies may still accompany requests in permitted contexts. A CSRF defense should verify an application-specific signal and must be combined with authorization.

## Practice

In an authorised local application or training lab, choose one feature that reads or changes a user-owned record.

1. List its client-controlled inputs, such as a record ID, search string, or form value.
2. Trace each input to its use: query, authorization decision, business rule, or rendered output.
3. Replace any SQL string concatenation with parameterized values. If a query needs a dynamic sort key, map approved choices to fixed query fragments.
4. Add a server-side authorization check for the requested action and record. Test both the owner and a different authenticated user.
5. Render a harmless string containing angle brackets in a normal text location. Confirm it appears as text, not interpreted markup. Do not test on a public system.
6. For a state-changing form, check that a session-bound CSRF token is required and rejected when missing or incorrect.
7. Record the change, the assumptions behind the access policy, and the test results. Include a regression test for each denied case.

Edge cases to consider include deleted records, records moved between teams, a user whose role changes during a session, and requests that contain missing or malformed values. Decide whether each should be denied, and ensure error handling does not reveal protected information.

## Recap

Treat browser input as untrusted, but use the right control for each destination. Parameterize database values; authorize every protected action against the requested resource; encode output for its context; and defend state-changing requests against CSRF. Protect session cookies with appropriate attributes and protect the session lifecycle itself. Test both success and denial paths in an authorised environment.

## Further reading

- OWASP, [SQL Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html).
- OWASP, [Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
- OWASP, [Cross Site Scripting Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html).
- OWASP, [Cross-Site Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
- MDN, [Set-Cookie HTTP header](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Set-Cookie).
