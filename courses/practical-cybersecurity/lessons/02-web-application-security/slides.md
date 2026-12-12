<!-- layout: title -->
# Web Application Security
## Safer Inputs, Access, and Sessions

**Lesson 2 · Practical Cybersecurity for Developers**

Treat browser values as untrusted, then apply the right protection at each boundary.

???
This lesson connects four practical controls: safe database operations, server-side authorization, contextual output encoding, and session protections. The examples are intended for your own code or an authorised local lab.

---

<!-- layout: statement -->
# A request is a set of claims

```mermaid
flowchart LR
    B[Browser request with untrusted values] --> V[Validate shape and limits]
    V --> I[Authenticate identity]
    I --> A[Authorize action on resource]
    A --> Q[Use safe database operation]
    Q --> R[Apply business rules]
    R --> E[Encode for output context]
    E --> B
    A -->|Denied or unknown| D[Deny without sensitive data]


- Authentication: who is making the request?
- Authorization: may that identity perform this action on this resource?
- Validation, parameterization, and output encoding solve different problems.

???
A browser-supplied ID or role is a claim, not proof of identity or permission. Keep validation, authorization, database handling, and output encoding distinct because each protects a different boundary.
```

---

<!-- layout: statement -->
# Keep input out of query syntax

- Use parameterized queries for values, so data stays separate from SQL structure.
- For dynamic identifiers or clauses, map choices to fixed, developer-written fragments.
- Validate business rules and set sensible size limits; filtering punctuation is not a substitute.
- Avoid logging passwords, session tokens, or other secrets.

```sql
SELECT id, title FROM documents WHERE title = ?


???
Parameterization prevents a submitted value from being interpreted as part of the query structure. Ordinary query parameters represent values, so a dynamic sort column should come from a small, fixed allow-list instead.
```

---

<!-- layout: statement -->
# Check access on every protected request

For each operation, decide:

1. Which authenticated identity is acting?
2. Which action is requested?
3. Which resource is affected?
4. Does the policy permit that identity to perform that action on that resource?

- Enforce the decision server-side for reads, updates, exports, and deletes.
- Hiding a button is presentation, not authorization.
- Deny when permission is absent or cannot be established; do not reveal protected data.

???
Being signed in does not mean a person may access every record. Test the policy on each relevant request, including denied, missing-resource, and changed-permission cases.

---

<!-- layout: statement -->
# Encode output for its destination

- Untrusted content can become executable when a browser interprets it as page markup.
- Prefer templates that escape by default and avoid raw-HTML insertion shortcuts.
- HTML text, attributes, JavaScript, CSS, and URL components require different handling.
- For permitted rich text, use a maintained sanitizer configured for the allowed markup.
- Content Security Policy is an additional layer, not a replacement for safe rendering.

???
Validation does not make a value safe for every output context. Encode where the value is rendered, using the framework’s contextual protections; sanitization is for allowing a carefully defined subset of markup.

---

<!-- layout: statement -->
# Protect state changes and sessions

- Require a session-bound CSRF token on state-changing requests; reject missing or incorrect tokens.
- Verify authorization too: a valid CSRF token does not grant permission.
- `Secure`: send the cookie only over secure connections.
- `HttpOnly`: prevent JavaScript from reading the cookie; it does not by itself prevent CSRF.
- `SameSite`: influence cross-site cookie sending; useful defense in depth, not a universal replacement.
- Rotate session IDs when authentication or privilege changes; expire and invalidate sessions appropriately.

???
Browsers may attach credentials automatically, which is why a state-changing request needs evidence that it came through an expected application flow. Protect the session lifecycle as well as the cookie, and test the application’s legitimate browser flows.

---

<!-- layout: statement -->
# Worked example: four separate controls

Save as `lesson_demo.py`, then run `python3 lesson_demo.py`.

```python
import html
import hmac
import secrets
import sqlite3

db = sqlite3.connect(':memory:')
db.execute('CREATE TABLE documents (id INTEGER, owner_id INTEGER, title TEXT)')
db.execute('INSERT INTO documents VALUES (?, ?, ?)', (41, 7, 'Budget'))
db.commit()

def search_title(value):
    return db.execute(
        'SELECT id, title FROM documents WHERE title = ?', (value,)
    ).fetchall()

def can_read(user_id, document_id):
    row = db.execute(
        'SELECT owner_id FROM documents WHERE id = ?', (document_id,)
    ).fetchone()
    return row is not None and row[0] == user_id

def csrf_matches(expected, submitted):
    return (isinstance(expected, str) and isinstance(submitted, str)
            and hmac.compare_digest(expected, submitted))

session_token = secrets.token_urlsafe(32)
print('search:', search_title('Budget'))
print('other user can read:', can_read(8, 41))
print('escaped text:', html.escape('<notes>', quote=True))
print('valid token:', csrf_matches(session_token, session_token))
print('wrong token:', csrf_matches(session_token, 'wrong'))


This is a local logic exercise, not a production web application. A real application must connect these checks to trusted authentication state, its session system, routes, and database rules.

???
The search and ownership lookups bind values as parameters, while the access check denies a different user. The output escape is for HTML text, and the token comparison illustrates verification only; a real application must bind the token to the authenticated session and still check authorization.
```

---

<!-- layout: statement -->
# Trade-offs and common failure modes

| Control | Common mistake | Safer approach |
|---|---|---|
| SQL | Concatenate input or rely on character filters | Bind values; allow-list dynamic query structure |
| Authorization | Check sign-in once or hide a button | Enforce identity, action, and resource policy server-side |
| Rendering | Reuse generic escaping in every context | Use context-aware output encoding |
| CSRF and cookies | Assume `HttpOnly` or `SameSite` solves everything | Verify a CSRF signal and set cookie attributes for the application |

???
Controls can add maintenance work: authorization rules may drift, query structure may need allow-listing, and cookie settings may affect integrations. Use shared policy mechanisms carefully and test the actual flows rather than broadly weakening protections.

---

<!-- layout: statement -->
# Practise in an authorised local environment

Choose a feature that reads or changes a user-owned record:

- Trace each client-controlled value to its query, policy decision, business rule, or rendered output.
- Replace SQL value concatenation with parameters; map dynamic sort choices to fixed fragments.
- Test an allowed owner and a different authenticated user, including missing or deleted records.
- Render harmless angle-bracket text and confirm it appears as text in the intended context.
- Verify a state-changing form rejects a missing or incorrect session-bound CSRF token.
- Document the policy assumptions, test results, and regression tests for denied cases.

???
Keep testing within your own application or an authorised training lab. Consider edge cases such as records moved between teams and users whose roles change, and ensure denial responses do not reveal protected information.

---

<!-- layout: recap -->
# Four boundaries to protect

- **Database:** parameterize values; allow-list dynamic query structure.
- **Access:** authorize every protected action against its resource.
- **Output:** encode untrusted values for their destination context.
- **Browser session:** verify CSRF defenses, choose appropriate cookie attributes, and protect session lifecycle.

**Test both permitted and denied paths—and document the result.**

???
Treat browser input as untrusted, but do not confuse the controls that protect its different uses. Apply these practices in authorised environments and keep regression tests for both successful and denied requests.
