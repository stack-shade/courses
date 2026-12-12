---
title: "Tokens in Practice: Verify, Rotate, Revoke"
slug: "02-tokens-in-practice"
number: 2
module: "tokens-in-practice"
summary: "Learn how to validate JWTs, manage access and refresh tokens, and design logout and revocation that match your application’s security needs."
objectives:
  - "Explain the parts of a signed JWT and why decoding is not verification."
  - "Validate a token’s signature, algorithm, issuer, audience, and time claims."
  - "Describe how access and refresh tokens differ and how rotation works."
  - "Choose practical logout and revocation strategies."
  - "Recognize common token-handling and authorization mistakes."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "JWT, RFC 7519"
    url: "https://www.rfc-editor.org/rfc/rfc7519"
  - title: "OAuth 2.0 Bearer Token Usage, RFC 6750"
    url: "https://www.rfc-editor.org/rfc/rfc6750"
  - title: "OWASP Session Management Cheat Sheet"
    url: "https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html"
---


## Why this matters

Your API receives a request with a token that decodes to `{"sub":"user_42","role":"admin"}`. Should it show the admin dashboard? Not yet. The token may have been altered, may have been issued for another service, or may have expired. Reading its contents does not establish that it is authentic or usable.

Tokens are credentials: anyone who obtains a bearer token may be able to use it until it expires or your application rejects it. A secure implementation therefore needs to answer three separate questions:

1. Is this token valid for this API?
2. What actions may its subject perform now?
3. How can the application limit or end access if the token is stolen?

JWTs can make some checks convenient, but they do not answer all three questions by themselves. In particular, signing a token does not encrypt it, stop someone from replaying it, or automatically revoke it at logout. The design around the token matters as much as the token format.

This lesson focuses on signed JWTs used as access tokens, plus the refresh-token systems that can renew them. It assumes HTTPS is used in transit and that the application has a trusted identity issuer.

## Mental model

Think of a signed JWT as a signed note, not a sealed envelope. Its header and payload are commonly base64url-encoded and readable by anyone holding the token. A signature lets a verifier detect changes and establish that a trusted key signed the note. It does not hide the note’s contents.

A valid signature is only one check. The API must also decide whether the token is meant for this API, whether it is within its allowed time window, and whether the identity in it is allowed to perform the requested action. Authentication establishes who a request represents; authorization decides what that identity may do.

A common design separates two credentials:

- **Access token:** Sent to an API to authorize a request. It is usually short-lived.
- **Refresh token:** Presented to an authentication service to obtain a replacement access token. It is more sensitive and should be used only for that purpose.

The following diagram shows the basic request path. Verification is a gate, not a replacement for application-level authorization.

```mermaid
flowchart LR
    C[Client sends access token] --> V[API verifies signature and claims]
    V -->|valid| I[Identify subject]
    V -->|invalid| X[Reject request]
    I --> A[Check permission for this action]
    A -->|allowed| R[Return resource]
    A -->|not allowed| F[Reject action]
```

## JWT structure and verification

A compact signed JWT, usually a JWS, has three dot-separated parts:

`header.payload.signature`

The header typically identifies the signing algorithm and may include a key identifier. The payload contains claims: statements such as who the token represents, who issued it, and when it expires. The signature covers the encoded header and payload. Changing either part makes the original signature invalid.

Common claims include:

| Claim | Meaning | Verification question |
|---|---|---|
| `iss` | Issuer | Did a trusted issuer create this token? |
| `sub` | Subject | Which user or service does it represent? |
| `aud` | Audience | Is this token intended for this API? |
| `exp` | Expiration time | Is the token still within its validity period? |
| `nbf` | Not-before time | Is the token valid yet? |
| `iat` | Issued-at time | When was it issued? |

The claims are not automatically trustworthy just because they are present. A verifier should use a maintained JWT library and configure the expected algorithm, trusted key, issuer, and audience. It should require the claims that its policy needs. For an access token, a system might require `exp`, `iss`, `aud`, and `sub`; another system may have different requirements. Define them rather than assuming every token includes them.

Algorithm selection is a security decision. Do not let an untrusted token choose any algorithm your code happens to support. Configure an explicit allowlist, and use keys appropriate for that algorithm. With an HMAC algorithm such as HS256, every service that can verify the shared secret can also mint tokens. With an asymmetric algorithm, the issuer can keep the private signing key while API services verify with public keys. The right choice depends on the trust boundaries in your system.

A `kid` header can help select a key during rotation, but it is untrusted input until verification succeeds. Look it up only in a configured key set; do not treat arbitrary token-provided URLs or file paths as trusted key locations. Plan how to introduce new keys, stop signing with old keys, and retire old verification keys without accepting unknown ones.

```json
{
  "type": "stackshade-animation",
  "frames": [
    {
      "step": 1,
      "title": "Read",
      "description": "The API receives a compact token and parses its parts."
    },
    {
      "step": 2,
      "title": "Verify",
      "description": "The API checks the signature with a configured key and algorithm."
    },
    {
      "step": 3,
      "title": "Validate",
      "description": "The API checks issuer, audience, and required time claims."
    },
    {
      "step": 4,
      "title": "Authorize",
      "description": "The application checks whether the subject may perform this action."
    }
  ]
}
```

A successfully verified token is still a bearer credential: whoever possesses it can present it. Keep access tokens out of logs, error messages, analytics events, and URLs. Use HTTPS, and send tokens in the `Authorization: Bearer <token>` header when that fits the client and API design. Never assume that a signed payload is private.

## Access and refresh token lifecycle

An access token should carry only the information needed by its intended audience. Shorter lifetimes can limit the time a stolen token remains usable, but the correct expiry depends on the threat model and the user experience. There is no universal safe duration. An API must enforce expiration; putting an `exp` value in a token without checking it does not limit access.

A refresh token has a different job: it is presented to the authentication service, not used as general permission to call APIs. A common approach is to make refresh tokens opaque, random values and keep a server-side record for each active token. That record can associate the credential with a user, device or session, creation time, expiry, and status. Store a cryptographic hash of the token rather than its raw value where practical, so a database read alone does not hand out usable refresh credentials.

Rotation means that a successful refresh consumes the current refresh token and returns a new one. The server records the replacement and invalidates the old credential as one logical operation. If an old token appears again, the server may treat it as evidence of replay and revoke the associated token family or session. The exact response depends on the application’s risk and recovery requirements.

A rotation flow needs to handle concurrency. If two requests use the same refresh token at once, the server must not accidentally treat both as valid independent renewals. Use a transaction or equivalent atomic operation so only the intended transition succeeds. The client should normally serialize refresh requests. Also decide what happens if the server completes rotation but the response is lost: a blind retry looks like reuse. Systems that support retry recovery need a carefully designed, bounded mechanism rather than silently making old tokens reusable.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Auth service
    participant D as Token store
    C->>A: Refresh token R1
    A->>D: Check R1 is active
    D-->>A: Active
    A->>D: Consume R1 and create R2 atomically
    D-->>A: Rotation committed
    A-->>C: New access token and refresh token R2
    C->>A: Later, present R1 again
    A->>D: Check R1
    D-->>A: Already consumed
    A-->>C: Reject and apply reuse policy
```

For browser applications, token transport deserves special care. An `HttpOnly` cookie cannot be read by ordinary page JavaScript, which reduces one way that an XSS bug can steal it. But cookies are sent automatically, so cookie-based authentication needs a CSRF strategy appropriate to the application. `Secure` restricts cookie transmission to HTTPS, and `SameSite` can reduce some cross-site request risks; neither setting replaces an assessment of your actual request flows. Cookie path, domain, expiry, and clearing behavior must also match the application’s needs.

## Logout, rotation and revocation

Logout should end the user’s session in the system, not merely discard one value in the current page. A server-side session can be invalidated immediately because the server checks its session record. A self-contained access JWT, by contrast, can continue to pass signature and expiry checks until it expires unless the API performs an additional revocation check.

That trade-off leads to common strategies:

- Use short-lived access tokens and accept that a token already issued may work until expiry.
- Check a server-side session, token-family record, or revocation list on requests where immediate invalidation is required.
- Use a per-user or per-session version or timestamp check, understanding that it introduces a server-side dependency.
- Revoke refresh credentials at logout so they cannot mint further access tokens.

Each strategy has operational costs. For example, an API that checks a central revocation store needs that store to be available and must handle failures consistently. A local denylist needs a retention policy that covers the relevant token lifetime. Avoid promising “instant logout everywhere” if some services only validate a signed token offline.

For cookie-based tokens, logout should clear the cookie using compatible attributes, including the same path and domain scope used when setting it. Also revoke the corresponding server-side refresh or session record. Clearing a cookie in one browser does not invalidate a copy already stolen by someone else.

```mermaid
flowchart TD
    L[User requests logout] --> C[Clear browser credential]
    L --> R[Revoke refresh token or session record]
    R --> Q{Does API check revocation state?}
    Q -->|Yes| I[Reject revoked credentials]
    Q -->|No| E[Existing access token may work until expiry]
    I --> N[Require a new login]
    E --> N
```

Rotation and revocation are related but different. Rotation replaces a credential during continued use; revocation stops a credential or session from being accepted. A system can rotate refresh tokens but still allow an already-issued access token until expiry. Write down these guarantees for each credential type so logout behavior is not left to assumption.

## Worked example

This small Node.js example signs and verifies an HS256 JWT locally using the `jose` library. It demonstrates explicit algorithm, issuer, and audience checks. The same process uses one key for signing and verification, so it is suitable as a local learning example—not a recommendation to share an HMAC secret with many independent services.

Create a directory, install the dependency, and set the package to use ES modules:

```sh
mkdir jwt-demo
cd jwt-demo
npm init -y
npm pkg set type=module
npm install jose
```

Create `demo.mjs`:

```js
import { SignJWT, jwtVerify } from "jose";

const secretText = process.env.JWT_SECRET;
if (!secretText) {
  throw new Error("Set JWT_SECRET before running this example");
}

const secret = new TextEncoder().encode(secretText);
if (secret.length < 32) {
  throw new Error("Use a key with at least 32 bytes for this HS256 demo");
}

const issuer = "https://auth.example.test";
const audience = "orders-api";
const now = Math.floor(Date.now() / 1000);

const token = await new SignJWT({
  scope: "orders:read",
})
  .setProtectedHeader({ alg: "HS256", typ: "JWT" })
  .setIssuer(issuer)
  .setSubject("user_42")
  .setAudience(audience)
  .setIssuedAt(now)
  .setExpirationTime(now + 300)
  .sign(secret);

const { payload, protectedHeader } = await jwtVerify(token, secret, {
  algorithms: ["HS256"],
  issuer,
  audience,
});

console.log("verified: true");
console.log(`algorithm: ${protectedHeader.alg}`);
console.log(`subject: ${payload.sub}`);
console.log(`audience: ${payload.aud}`);
```

Run it with a fresh random secret:

```sh
JWT_SECRET="$(openssl rand -hex 32)" node demo.mjs
```

Expected output:

```text
verified: true
algorithm: HS256
subject: user_42
audience: orders-api
```

The expiry is set to five minutes after the current time in this demonstration; that value is illustrative, not a universal recommendation. The library validates the token against the configured key and options. The code does not implement refresh, revocation, user lookup, or authorization. A real API should also require the claims its policy depends on, validate that the subject refers to an active identity where necessary, and check the requested action against current permissions.

Do not send `JWT_SECRET` to a browser or commit it to source control. For a multi-service deployment, consider whether asymmetric signing better fits the trust boundary: the issuer holds the private key, while APIs that only need to verify tokens receive trusted public keys. Key storage, deployment, rotation, and failure behavior still need deliberate design.

## Trade-offs and failure modes

JWTs can let a service verify a token without querying a session store on every request. That is useful when independent services need to validate issued credentials, but it makes immediate revocation harder if those services do not consult shared state. JWTs also make larger headers than a short opaque identifier, and embedded claims can become stale before expiry.

Server-side sessions keep more state at the server but make it straightforward to end a session by invalidating its record. Refresh-token rotation can limit the usefulness of a stolen refresh token, but adds storage, concurrency, and recovery requirements. Neither approach is automatically safer in every application.

The right design depends on where requests are made, how quickly logout must take effect, which components may issue credentials, and what happens during outages. A design that depends on a revocation database must define what the API does when that database is unavailable. Failing open preserves availability but may accept revoked credentials; failing closed blocks requests. Make that choice explicit.

## Common mistakes

- **Decoding instead of verifying:** Parsing a JWT only reveals its readable contents. It does not prove who signed it.
- **Accepting an unexpected algorithm:** Configure allowed algorithms and trusted keys; do not rely on the token’s header alone.
- **Skipping audience or issuer checks:** A token valid for another service is not necessarily valid for this API.
- **Treating claims as current permissions:** A role in a token can become stale. Consider the sensitivity of the action and whether permissions need a fresh lookup.
- **Putting secrets in the payload:** A signed JWT is generally readable. Do not put passwords, private data, or signing keys in it.
- **Assuming logout revokes every token:** State precisely whether logout invalidates refresh credentials, access tokens, both, or neither immediately.
- **Ignoring refresh reuse and races:** Rotation without atomic state changes can allow confusing or unsafe concurrent outcomes.
- **Relying on cookie flags alone:** Cookie settings help, but do not replace CSRF analysis, XSS prevention, HTTPS, and correct server-side authorization.

## In an interview

**Why doesn’t a valid JWT signature prove the user is authorized?** The signature establishes that the configured issuer signed the token and that signed content was not altered. Authorization is a separate decision: the API must check the requested action, relevant permissions, and possibly current account state.

**How do you revoke a self-contained access token?** If a service only checks its signature and expiry, it generally cannot know that the token was revoked. Options include short expiry, a shared revocation or session check, or another server-side version check. Each changes the system’s state and availability trade-offs.

**Why rotate refresh tokens?** A one-time-use refresh credential can expose reuse of an older credential and limit its continued use. The server needs atomic state transitions, a defined reuse response, and a plan for concurrent requests and lost responses.

## Practice

1. Add an incorrect audience to the example’s verification options. Run it and note that verification should fail. Restore the expected audience.
2. Explain what the API would do if a user’s account were disabled while their access token remained unexpired. Decide whether that action requires a current server-side check.
3. Sketch a refresh-token record with fields for its session or family, expiry, and consumed or revoked state. Describe how two simultaneous refresh requests are handled.
4. For your own application, write one sentence describing what logout guarantees for access tokens and another for refresh tokens.

## Recap

A JWT is a signed, readable credential—not an encrypted session or automatic permission grant. Verify it with a configured algorithm and trusted key, then validate the issuer, audience, and required time and identity claims. Keep access and refresh-token responsibilities separate. Rotation can expose reuse, but requires atomic state and a policy for races. Logout and revocation depend on server-side design, so state exactly when each credential stops working.

## Further reading

- [RFC 7519: JSON Web Token (JWT)](https://www.rfc-editor.org/rfc/rfc7519) defines JWT structure and registered claims.
- [RFC 8725: JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725) describes security practices for JWT applications.
- [OWASP JSON Web Token Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_for_Java_Cheat_Sheet.html) discusses JWT-specific implementation risks and mitigations.
- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) covers session lifecycle, cookies, and expiration.
- [RFC 6750: Bearer Token Usage](https://www.rfc-editor.org/rfc/rfc6750) describes how OAuth bearer tokens are presented and protected.
