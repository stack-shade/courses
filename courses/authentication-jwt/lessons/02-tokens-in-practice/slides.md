<!-- layout: title -->
# Tokens in Practice
## Verify, Rotate, Revoke

Authentication establishes who a request represents. Authorization decides what that identity may do.

**Goal:** Validate tokens, manage their lifecycle, and set clear logout guarantees.

???
A token is a credential, not proof that every request should be allowed. This lesson follows the path from token verification to authorization and eventual revocation.

---

<!-- layout: statement -->
# A signed token is not a sealed envelope

A JWT payload is readable; its signature helps detect changes and identify a trusted signer.

A valid signature does **not** prove the token is intended for this API, still valid, or authorized for a particular action.

Anyone holding a bearer token may be able to present it. Use HTTPS and keep tokens out of logs, URLs, and analytics.

???
Think of a signed JWT as a signed note, not a private message. The API must still validate the token’s purpose and decide whether the requested action is permitted.

---

<!-- layout: statement -->
# Verification is a gate, not authorization

```mermaid
flowchart LR
  C[Client presents access token] --> V[API verifies signature and claims]
  V -->|invalid| X[Reject request]
  V -->|valid| I[Identify subject]
  I --> A[Check permission for this action]
  A -->|allowed| R[Return resource]
  A -->|not allowed| F[Reject action]


???
Verification establishes whether the credential passes the API’s checks. The application then makes a separate permission decision for the requested action.
```

---

<!-- layout: statement -->
# Validate the token for this API

- Compact signed JWT: `header.payload.signature`; decoding alone is not verification.
- Configure an allowed algorithm and trusted key; do not let the token choose freely.
- Check the policy’s required claims: `iss`, `aud`, `exp`, `sub`, and, when relevant, `nbf` or `iat`.
- Resolve `kid` only against a configured key set; plan key rotation.
- With HS256, every service holding the shared secret can also sign. Asymmetric signing can keep the private key at the issuer.

???
A maintained JWT library can perform cryptographic verification, but the application must supply the expected algorithm, key, issuer, and audience. Claims are inputs to validate, not automatically trustworthy facts.

---

<!-- layout: statement -->
# Access and refresh tokens have different jobs

| Access token | Refresh token |
|---|---|
| Presented to an API for a request | Presented to the authentication service for renewal |
| Usually short-lived; carries only needed claims | More sensitive; often opaque and random |
| May be verified without a session lookup | Commonly tracked server-side, ideally by a stored hash |

**Rotation:** consume the current refresh token and issue its replacement as one atomic transition. Treat reuse of an old token according to a defined policy.

???
A refresh token is not a general-purpose API credential. Rotation can expose replay, but only if the server reliably records which token was consumed and handles concurrent requests.

---

<!-- layout: statement -->
# Refresh rotation needs atomic state

```mermaid
sequenceDiagram
  participant C as Client
  participant A as Auth service
  participant D as Token store
  C->>A: Present refresh token R1
  A->>D: Check R1 and consume it; create R2 atomically
  D-->>A: Rotation committed
  A-->>C: Return access token and R2
  C->>A: Later present R1 again
  A->>D: Check R1 status
  D-->>A: Already consumed
  A-->>C: Reject and apply reuse policy


Serialize client refreshes where possible. Decide how to handle concurrent requests and a lost response; a blind retry can look like token reuse.

???
The server must prevent two simultaneous uses of R1 from creating independent valid renewals. Recovery from a lost response needs a deliberate, bounded design rather than silently making old tokens reusable.
```

---

<!-- layout: statement -->
# Worked example: verify with explicit expectations

Setup: `npm init -y && npm pkg set type=module && npm install jose`

Save as `demo.mjs`:

```javascript
import { SignJWT, jwtVerify } from 'jose';

const secretText = process.env.JWT_SECRET;
if (!secretText) throw new Error('Set JWT_SECRET');
const secret = new TextEncoder().encode(secretText);
const issuer = 'https://auth.example.test';
const audience = 'orders-api';
const now = Math.floor(Date.now() / 1000);

const token = await new SignJWT({ scope: 'orders:read' })
  .setProtectedHeader({ alg: 'HS256', typ: 'JWT' })
  .setIssuer(issuer).setSubject('user_42')
  .setAudience(audience).setIssuedAt(now)
  .setExpirationTime(now + 300).sign(secret);

const { payload } = await jwtVerify(token, secret, {
  algorithms: ['HS256'], issuer, audience,
});
console.log(`verified subject: ${payload.sub}`);


Run: `JWT_SECRET=$(openssl rand -hex 32) node demo.mjs`

???
This local demonstration signs and verifies with the same HS256 key, and explicitly checks algorithm, issuer, audience, and expiry. It does not implement refresh, revocation, user lookup, or authorization, and the secret must never be sent to a browser or committed to source control.
```

---

<!-- layout: statement -->
# Logout depends on server-side design

- A server-side session can be ended by invalidating its record.
- A self-contained access JWT may remain usable until expiry if APIs only check its signature and time claims.
- Revoke refresh credentials at logout; use a revocation, session, or version check when immediate access-token invalidation is required.
- A revocation-store dependency needs an explicit failure policy: fail open or fail closed.
- For cookie auth, clear the cookie with compatible scope and revoke its server-side record. `HttpOnly`, `Secure`, and `SameSite` help, but do not replace CSRF analysis.

???
Clearing a browser cookie does not invalidate a stolen copy. State exactly which credentials logout stops, and whether that happens immediately or only after expiry.

---

<!-- layout: statement -->
# Mistakes to avoid—and practice

**Avoid:** decoding instead of verifying; skipping issuer or audience checks; trusting token roles as current permissions; putting secrets in readable payloads; assuming logout revokes every token; ignoring refresh races.

**Practise:**
1. Change the example’s expected audience and confirm verification fails.
2. Decide whether disabling an account must affect an unexpired access token immediately.
3. Sketch refresh-token state and explain how simultaneous refreshes are handled.
4. Write one sentence stating what logout guarantees for access and refresh tokens.

???
These exercises connect validation rules to real application behavior. Pay particular attention to decisions that need current server-side state, such as account disablement or immediate revocation.

---

<!-- layout: recap -->
# Verify, authorize, then define the end of access

- A JWT is signed and readable—not encrypted or automatically authorized.
- Verify its signature using configured keys and algorithms; validate required issuer, audience, and time claims.
- Keep access and refresh responsibilities separate; rotate refresh tokens atomically and define a reuse policy.
- Logout and revocation guarantees depend on what the server checks.

**Takeaway:** document when each credential stops working, then test that behavior.

???
A sound token design combines cryptographic verification with application authorization and a deliberate lifecycle. Revisit the practice scenarios for your own API and make its logout guarantees explicit.
