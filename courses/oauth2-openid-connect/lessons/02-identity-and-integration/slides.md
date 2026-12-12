<!-- layout: title -->
# OpenID Connect, ID Tokens, and Safe Provider Integration

**OAuth 2.0 & OpenID Connect · Module 2**  
Distinguish identity from API access—and validate every sign-in before creating a session.

**By the end:** explain ID-token validation, describe refresh tokens and discovery, and review an integration for common security failures.

???
A successful redirect and token exchange do not, on their own, establish a safe login. This lesson follows the checks that connect a user’s authentication to your application’s own session. Keep identity, API access, and local session management distinct throughout the flow.

---

<!-- layout: statement -->
# One flow, three questions

| Question | What answers it? |
|---|---|
| Who authenticated? | The user authenticates with the OpenID Provider (OP). |
| What can the app access? | An access token grants access to a resource server according to its scopes. |
| What does the client know about sign-in? | An ID token describes the authentication event and subject; the client validates it. |

**OAuth 2.0** is an authorization framework. **OpenID Connect (OIDC)** adds an identity layer; an OIDC request includes the `openid` scope.

???
An access token and an ID token have different audiences and jobs. The access token is for a resource server, while the ID token is intended for the client that requested sign-in. A token’s format or arrival through a redirect is not proof that it is trustworthy.

---

<!-- layout: statement -->
# Validate the ID token before login

An ID token is a signed JWT with claims about a subject and authentication event. Validate it with a maintained OIDC library configured for the expected issuer and client ID.

- Verify the signature using keys associated with the trusted issuer; enforce the configured algorithm policy.
- Check exact `iss`, client inclusion in `aud`, and `exp`; apply applicable OIDC rules such as `azp`.
- If the request sent a `nonce`, require the token’s nonce to match the saved value.
- Identify the provider account by **(`iss`, `sub`)**—not by email alone.

**Decoding a JWT is not validation.** If using UserInfo, check that its `sub` matches the ID token’s `sub`.

???
The client must validate both the token and the sign-in context before it creates a local session. A matching email is not a durable substitute for the issuer-subject pair, and account linking should be explicit. Never use an ID token as an API access credential or assume an access token proves a user’s identity.

---

<!-- layout: statement -->
# Sign-in: browser carries the flow, backend validates

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser
    participant C as Client backend
    participant OP as OpenID Provider
    participant R as API resource
    U->>B: Start sign-in
    B->>C: Request login
    C->>B: Redirect with state, nonce, PKCE challenge
    B->>OP: Authorization request with openid scope
    OP->>U: Authenticate and request consent as needed
    OP->>B: Redirect with authorization code and state
    B->>C: Callback
    C->>OP: Exchange code with PKCE verifier
    OP->>C: ID token and access token
    C->>C: Validate ID token and create local session
    C->>R: Access token when calling the API


```
???
The browser moves the user between the client and provider, but should not be the trusted store for long-lived credentials. In a typical server-side app, the backend handles the callback and code exchange, validates the ID token, and creates its own session. The access token goes to its intended resource server when the app needs to call an API.

---

<!-- layout: statement -->
# Three controls, three jobs

- **`state`** correlates the callback with the browser session that started the request and helps prevent request forgery.
- **`nonce`** binds an ID token to its authentication request; compare it with the saved request value.
- **PKCE** binds code redemption to the client’s verifier: send an `S256` challenge at authorization and the verifier at the token endpoint.

Generate unpredictable values per attempt, bind them to the initiating session, and expire or consume them after use. Use an exact registered redirect URI; a client secret does not replace PKCE.

???
These mechanisms are related but not interchangeable. State checks callback correlation, nonce checks the ID token’s request binding, and PKCE protects code redemption. Reject missing, mismatched, stale, or reused state, and fail closed when a check fails.

---

<!-- layout: statement -->
# Trust the provider; protect its credentials

**Discovery metadata**
- Fetch the provider’s documented discovery URL over HTTPS.
- Check that metadata `issuer` matches the issuer configured by the application.
- Use its authorization endpoint, token endpoint, and `jwks_uri` only for that trusted issuer.
- Let a maintained library handle key selection and safe refresh during key rotation.

**Refresh tokens**
- They are credentials that can obtain new access tokens—not harmless session identifiers.
- Issuance, lifetime, rotation, and revocation behavior vary by provider.
- Restrict access, protect stored values, avoid logging them, and safely replace rotated tokens.

???
Discovery helps keep endpoints and signing keys current, but it is not permission to trust an arbitrary URL from a user or token claim. Pin the expected issuer and treat an issuer change as a configuration change for review. Request and retain refresh tokens only when the product needs continued access.

---

<!-- layout: statement -->
# Worked example: backend authorization-code sign-in

1. Generate per-attempt `state`, `nonce`, and PKCE verifier; store them with the initiating session and send the `S256` challenge.
2. On callback, match and consume state; handle provider errors and reject callbacks without an active attempt.
3. Exchange the code at the trusted token endpoint using the same redirect URI and saved verifier; authenticate the client as registered.
4. Validate the ID token’s signature and claims, including issuer, audience, expiry, and sent nonce; then map (`iss`, `sub`).
5. Create or rotate the app’s session only after validation. Keep tokens server-side unless a reviewed architecture requires otherwise.

???
The saved sign-in attempt ties the callback and token exchange to the request that began in the browser. Consume the attempt so it cannot be replayed, and do not retry a failed exchange with a different verifier or redirect URI. A validation failure must not create a partially authenticated application session.

---

<!-- layout: statement -->
# PKCE S256: verify the derivation

```python
import base64
import hashlib

# Reproducible test input from the PKCE specification; generate a fresh
# unpredictable verifier for every production authorization attempt.
verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'
challenge = base64.urlsafe_b64encode(
    hashlib.sha256(verifier.encode('ascii')).digest()
).rstrip(b'=').decode('ascii')

assert len(verifier) >= 43
print(f'verifier_length={len(verifier)}')
print(f'challenge_length={len(challenge)}')
print('method=S256')


Run with `python3`.

```
???
This reproducible input demonstrates the S256 transformation without being a production credential. The derived challenge is sent in the authorization request, while the verifier is sent only during code exchange. Production code should generate a fresh, unpredictable verifier for each attempt.

---

<!-- layout: statement -->
# Trade-offs and failure modes

| Choice or failure | Review it this way |
|---|---|
| Backend-for-frontend (BFF) | Keeps provider tokens server-side, but requires secure session and token storage. |
| Browser-only client | Follow current browser-client guidance and review token exposure and renewal carefully. |
| Refresh-token rotation | Store replacements securely and atomically; handle concurrent refresh attempts safely. |
| Provider outage or key rotation | Return a recoverable error; never switch to an untrusted endpoint or accept an unverified token. |

**Common mistakes:** treating an access token as an ID token; trusting decoded JWT claims; using email as the account key; reusing state, nonce, or verifier; logging secrets; creating a session before validation.

???
The architecture changes where credentials and session state must be protected, not the need to validate identity. Refresh-token rotation can fail if concurrent requests overwrite a newer credential or reuse an invalidated one. Keep errors recoverable for users while keeping tokens and internal details out of logs and error messages.

---

<!-- layout: recap -->
# Recap and practise

- **OAuth access** is for a resource; **OIDC identity** is conveyed by a validated ID token for the client.
- Validate signature, issuer, audience, expiry, nonce when sent, and applicable OIDC rules before login; map accounts by (`iss`, `sub`).
- Trust discovery only for the configured issuer. Treat refresh tokens as sensitive, provider-dependent credentials.
- Combine exact redirect handling, state, nonce, PKCE, safe token storage, and a separate application session.

**Practise:** draw where state, nonce, challenge, verifier, code, and tokens travel—and identify what must never be logged. Review official provider metadata against your configured issuer. Explain why a wrong nonce or a refresh-token race must not result in a successful login or unsafe credential replacement.

???
A safe integration is a chain of checks, not a successful token exchange alone. Use the practice prompts to trace values through the flow and review the provider’s actual configuration rather than relying on assumptions. When validation fails, fail closed and let the user restart the sign-in flow safely.
