<!-- layout: title -->
# Identity and sessions
## Building a safe login flow

Authentication, browser sessions, CSRF defenses, and authorization

???
This lesson follows a browser login from password verification to a protected action. The central idea is that recognizing a user and deciding what they may do are separate responsibilities.

---

<!-- layout: statement -->
# Two questions, two decisions

**Authentication:** Who is making this request?

**Authorization:** May this identity perform this action on this resource?

A valid login does not mean a user may view every invoice.

???
Authentication establishes an identity, such as a user account resolved by the server. Authorization checks whether that identity may perform the specific requested action on the specific resource.

---

<!-- layout: statement -->
# From credentials to a recognized request

```mermaid
flowchart LR
    B[Browser] -->|POST credentials over HTTPS| A[Application]
    A -->|verify password hash| A
    A -->|create fresh session ID| S[Session store]
    S -->|map ID to user| A
    A -->|Set-Cookie: session ID| B
    B -->|later request with cookie| A
    A -->|resolve session ID| S
    A -->|authorize action| R[Resource]


The cookie carries a reference to server-side session state.

???
The server verifies the password and creates a fresh random session identifier after successful login. On later requests, the browser sends the cookie and the server resolves it before making an authorization decision.
```

---

<!-- layout: statement -->
# Store passwords to resist guessing

- Use a maintained password-hashing library: **Argon2id**, **bcrypt**, or **scrypt**.
- Never store plaintext passwords or use a fast general-purpose hash such as SHA-256.
- Salts are not secret; a pepper is optional and requires separate secret management.
- Return a generic login failure and apply sensible throttling.

???
Password hashing makes offline guessing more expensive if a password database is exposed, but it does not prevent phishing or credential stuffing. Use a maintained library and tune its parameters for the deployment rather than inventing a hashing scheme.

---

<!-- layout: statement -->
# Protect browser sessions and state changes

- Treat a session ID as a **bearer credential**: possession may allow acting as the user.
- Use a new unpredictable ID at login; support expiry and server-side logout invalidation.
- Cookie baseline: `Secure`, `HttpOnly`, and an appropriate `SameSite` policy.
- For state-changing requests, validate a session-tied CSRF token; never change state with `GET`.

`SameSite` and `Origin` checks can add protection; do not assume they replace CSRF defenses.

???
Secure limits cookie transmission to HTTPS, while HttpOnly prevents JavaScript from reading the cookie. Neither stops a browser from attaching a cookie to a forged cross-site request, so state-changing actions need CSRF defenses.

---

<!-- layout: statement -->
# Authorize every protected operation

1. Resolve identity from the verified session—not a user ID supplied by the client.
2. Check permission for the requested action.
3. Check ownership or policy for the specific resource.
4. Allow only when the server-side policy permits it.

Hiding a button is a usability choice, not an access-control check.

???
A logged-in user may be allowed to view their own invoice but not another user's invoice. Enforce that rule on the server for every protected operation, including requests sent directly without using the interface.

---

<!-- layout: statement -->
# Worked example: hash, verify, create session

Install the library:

```bash
python -m pip install argon2-cffi


python
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
import secrets

hasher = PasswordHasher()
users, sessions = {}, {}

def register(user_id, password):
    users[user_id] = {'password_hash': hasher.hash(password)}

def login(user_id, password):
    user = users.get(user_id)
    if user is None:
        return None
    try:
        hasher.verify(user['password_hash'], password)
    except VerificationError:
        return None
    sid = secrets.token_urlsafe(32)
    sessions[sid] = {'user_id': user_id}
    return sid

register('user-42', 'correct horse battery staple')
sid = login('user-42', 'correct horse battery staple')
print(sid is not None, sessions[sid]['user_id'])


???
The example uses Argon2id through a library and generates an opaque session identifier with Python's secrets module. Its in-memory dictionaries are for demonstration only; a production application needs an appropriate shared store, expiry, and logout invalidation.
```

---

<!-- layout: statement -->
# Sessions and signed tokens have different costs

| Design | Useful property | Important consideration |
|---|---|---|
| Server-side session with cookie | Central expiry and revocation | Needs a session store and CSRF defenses |
| Self-contained signed token | Can validate without a session lookup | Revocation and key rotation need planning |

A signed JWT is generally readable, not encrypted. A valid signature does not authorize access to a particular record.

???
A server-side session makes central revocation practical when requests check the session store. A self-contained token can avoid that lookup, but the application must deliberately handle revocation and key rotation.

---

<!-- layout: statement -->
# Common mistakes and practice

**Avoid:** fast password hashes, session IDs in URLs, assuming `HttpOnly` prevents CSRF, trusting frontend checks, and forgetting server-side logout invalidation.

**Practise:** draw the path from password submission to an authorized resource read; add logout and verify the old session no longer resolves.

For an email change, identify the authentication, authorization, CSRF, and reauthentication checks.

???
These mistakes often arise from treating login as one complete security decision. Practise tracing identity, session handling, and resource policy separately, and decide which checks the server must enforce.

---

<!-- layout: recap -->
# Recap: identity is not permission

- Authentication verifies who is making a request; authorization decides what they may do.
- Hash passwords with a dedicated library and treat session IDs as bearer credentials.
- Protect cookies, rotate sessions at login, and support expiry and revocation.
- Defend state-changing browser requests against CSRF and check resource permissions on the server.

???
A safe login flow connects password verification, session management, CSRF defenses, and authorization without confusing their roles. For every protected operation, resolve the identity securely and enforce the action and resource policy on the server.
