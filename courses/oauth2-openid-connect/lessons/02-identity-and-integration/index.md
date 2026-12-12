---
title: "OpenID Connect, ID Tokens, and Safe Provider Integration"
slug: "02-identity-and-integration"
number: 2
module: "identity-and-integration"
summary: "Distinguish OAuth access from OpenID Connect identity, understand ID and refresh tokens, and review provider metadata and sign-in integrations safely."
objectives:
  - "Explain what an OpenID Connect ID token proves and how to validate it."
  - "Describe refresh-token handling and provider discovery metadata."
  - "Review a sign-in integration for common security and configuration failures."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "OAuth 2.0, RFC 6749"
    url: "https://www.rfc-editor.org/rfc/rfc6749"
  - title: "Proof Key for Code Exchange, RFC 7636"
    url: "https://www.rfc-editor.org/rfc/rfc7636"
  - title: "OpenID Connect Core"
    url: "https://openid.net/specs/openid-connect-core-1_0.html"
---


## Why this matters

A user clicks **Sign in with Acme**. Your application receives an authorization code and exchanges it for tokens. The page appears to work, but the backend uses the access token as proof of the user’s identity, trusts an email address from an unverified JWT, and stores a refresh token in browser storage. A forged or misdirected response, token leak, or account mix-up can turn that convenient button into an account-takeover path.

OAuth 2.0 is an authorization framework: it lets a client obtain permission to access a resource. OpenID Connect (OIDC) builds an identity layer on top of OAuth 2.0. It defines how a client requests authentication and receives an ID token describing the authentication event and the user subject.

This distinction guides the integration. An access token is for a resource server; an ID token is for the client that requested sign-in. Neither token should be trusted just because it arrived over a redirect. The client must validate the response, its context, and the token’s claims before creating an application session.

## Mental model

Think of the flow as three separate questions:

1. **Who is acting?** The user authenticates with the OpenID Provider (OP).
2. **What may the application access?** The authorization server issues an access token for a resource server, according to the granted scopes.
3. **What does the client know about sign-in?** The OP issues an ID token for the client, which validates it and maps its subject to a local account.

The browser carries the user between the client and OP, but should not become the trusted place where the application keeps long-lived credentials. In a typical server-side web app, the backend creates the authorization request, handles the callback, exchanges the code, validates the ID token, and establishes its own session.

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
    B->>OP: Authorization request (openid scope)
    OP->>U: Authenticate and ask for consent as needed
    OP->>B: Redirect with authorization code and state
    B->>C: Callback
    C->>OP: Exchange code and PKCE verifier
    OP->>C: ID token and access token
    C->>C: Validate ID token; create local session
    C->>R: Access token when calling the API
```

An OIDC authorization request includes the `openid` scope. Without it, an OAuth request does not become OIDC merely because a provider happens to return a JWT. For sign-in, the Authorization Code flow is commonly used with PKCE. The client sends a challenge at the authorization endpoint and the corresponding verifier at the token endpoint. `state` correlates the callback to the initiating browser session and helps prevent request forgery. `nonce` binds an ID token to the authentication request. They address related but distinct checks; neither replaces PKCE.

## OpenID Connect and ID tokens

An ID token is a signed JWT containing claims about an authentication event and a subject. Common claims include:

| Claim | Meaning | Client’s check |
|---|---|---|
| `iss` | Issuer that created the token | Exact match to the configured issuer |
| `sub` | Subject identifier at that issuer | Use as the stable provider-side account key |
| `aud` | Intended audience or audiences | Must include this client’s registered client ID |
| `exp` | Expiration time | Token must not be expired |
| `iat` | Time the token was issued | Apply sensible validation policy |
| `nonce` | Request value, when sent | Must match the value saved for that sign-in |

A client also verifies the signature using keys associated with the trusted issuer, and restricts accepted signing algorithms to those supported by its configuration. If `aud` contains multiple values, OIDC’s `azp` rules also matter; follow the Core specification rather than treating a matching audience as the only check. If the request included `nonce`, compare it with the stored request value before accepting the token. Apply only a small, documented clock-skew allowance if needed.

A JWT’s three base64url-separated sections are **not** proof of validity. Decoding reveals data; it does not verify the signature, issuer, audience, expiry, or request binding. Use a maintained OIDC library that performs the relevant checks, and configure it with the expected issuer and client ID. Do not accept an algorithm merely because the token header names it.

Use `(iss, sub)` as the provider identity key. `sub` is scoped to an issuer: two providers can issue the same subject string for different people, and the same person can have different subjects at different providers. Email is a profile claim, not a durable identity key; it can change, may be absent, and needs appropriate verification before it is used for account linking.

The ID token is intended for the client. An access token is intended for a resource server and may be opaque. Do not send an ID token to an API as its access credential, or assume an access token can safely establish a local login. If you call the OIDC UserInfo endpoint, validate that its `sub` matches the ID token’s subject before combining the claims.

## Refresh tokens and provider metadata

An access token is usually shorter-lived than the authorization grant that produced it. A refresh token, when the provider issues one, can be exchanged at the token endpoint for another access token. It is a credential, not a harmless session identifier: anyone who steals it may be able to obtain new access tokens.

Providers differ. A refresh token may require a particular scope, consent, client type, or provider-specific setting; some do not issue one for a given flow. Its lifetime, rotation policy, and revocation behavior are not universal. Read the provider’s documentation and registration settings rather than assuming a fixed expiry or that every refresh request returns a replacement.

When a provider rotates refresh tokens, store the new token securely and replace the old one as an atomic operation. Concurrent refresh attempts can otherwise cause one request to overwrite a newer credential or reuse a token the provider has invalidated. In a backend application, restrict access to stored tokens, encrypt them at rest where appropriate, and avoid logging token values. On logout, end the local session and use provider revocation where supported and required by your product. Do not promise that local logout revokes a provider grant unless it actually does.

OIDC discovery and OAuth authorization-server metadata describe endpoints and capabilities. A provider’s metadata document can supply values such as `issuer`, `authorization_endpoint`, `token_endpoint`, and `jwks_uri`; optional fields describe supported response types, grants, scopes, and token-endpoint authentication methods. Use the provider’s documented discovery URL over HTTPS, check that the metadata issuer matches the issuer you configured, and use the discovered endpoints only for that trusted issuer. Do not accept arbitrary issuer URLs supplied by a user or fetch a URL from an unvalidated token claim.

The key set at `jwks_uri` can change as providers rotate signing keys. Use a library that handles key selection and refresh safely; avoid fetching keys on every request or trusting a token’s embedded key material. A previously unknown key ID (`kid`) can be a legitimate rotation signal, but should not become an unlimited outbound-fetch mechanism.

```mermaid
flowchart LR
    A[Configured issuer] -->|HTTPS discovery| B[Provider metadata]
    B --> C[Check metadata issuer]
    C --> D[Trusted authorization and token endpoints]
    C --> E[Trusted jwks_uri]
    E --> F[Validate ID-token signature and claims]
    F --> G[Create application session]
    X[User-supplied issuer or token URL] -. reject .-> C
```

## Secure integration review

Treat sign-in as a chain of linked checks, not a single successful token exchange.

- **Redirect URI:** Register an exact URI for each environment and use the same value in the authorization request and code exchange where required. Avoid wildcard matching and open redirects. A callback must not let an attacker choose where the browser is sent next.
- **Request correlation:** Generate unpredictable `state` and `nonce` values per attempt, bind them to the initiating browser session, and expire them after use. Reject missing, mismatched, reused, or stale state. A callback error response also needs to be tied to the request.
- **Code protection:** Use PKCE with `S256` for authorization-code clients. Keep the verifier server-side or otherwise protected until the exchange. A confidential web client also authenticates at the token endpoint according to its registration; a client secret does not replace PKCE.
- **Token validation:** Validate signature, issuer, audience, expiry, and nonce when supplied, plus applicable OIDC rules such as `azp`. Reject unexpected issuers, algorithms, or token types. Validate before making a local session.
- **Credential boundaries:** Keep client secrets and refresh tokens out of browser code, URLs, analytics, logs, and error reports. Use least-privilege scopes. Send access tokens only to their intended resource server over TLS.
- **Account mapping:** Identify a provider account by issuer and subject. Do not silently merge accounts just because an email string matches. Make linking an explicit, authenticated operation.
- **Session handling:** After validation, create an application session with its own lifecycle. Protect session cookies with appropriate `Secure`, `HttpOnly`, and `SameSite` settings for the app’s design. Re-authenticate for sensitive changes when your risk model requires it.

These checks depend on assumptions. The issuer and client registration must be selected by the application, not an untrusted request parameter. The browser may be interrupted, callbacks may arrive more than once, and provider keys or refresh tokens may rotate. Design for these cases and fail closed: a validation failure must not create a partially authenticated session.

## Worked example

Assume a server-side web app has a registered OIDC client, a fixed callback URI, and a provider whose discovery metadata has been checked against a configured issuer. The application uses Authorization Code with PKCE. The backend keeps the browser’s sign-in attempt in a short-lived session record.

1. **Start a request.** Generate random `state`, `nonce`, and a PKCE verifier. Derive the `S256` challenge from the verifier. Store the state, nonce, and verifier with the initiating session, then redirect the browser to the discovered authorization endpoint. Include the registered redirect URI, `response_type=code`, `scope=openid` (plus only needed API scopes), `state`, `nonce`, `code_challenge`, and `code_challenge_method=S256`.
2. **Receive the callback.** Check that the callback belongs to the expected route and browser session. Compare returned state to the saved value using a safe comparison, then consume the attempt so it cannot be replayed. Handle a provider error as an error, not as a successful login. Reject a missing code or a callback that does not match an active attempt.
3. **Exchange the code.** The backend sends the code, the same redirect URI, and the saved PKCE verifier to the discovered token endpoint. Authenticate the client there as required by its registration. A failed exchange ends the attempt; do not retry with a different verifier or redirect URI.
4. **Validate before login.** Use an OIDC library configured for the expected issuer and client ID. Validate the ID-token signature and claims, including `iss`, `aud`, and `exp`; validate the saved nonce if it was sent. Then map `(iss, sub)` to a local account. Treat a missing or untrusted claim as a failure, not a reason to guess the account from email.
5. **Create a local session.** Rotate or create the app’s own session identifier after successful authentication. Keep tokens server-side unless the architecture has a deliberate, reviewed reason to expose one. If the app needs to call an API, send the access token to that API; retain a refresh token only when needed and protect it as a secret.

The PKCE derivation is small enough to verify locally. This command uses the verifier from the PKCE specification as a reproducible test input; production code must generate a fresh, unpredictable verifier for each authorization attempt.

```sh
python3 - <<'PY'
import base64
import hashlib

verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
challenge = base64.urlsafe_b64encode(
    hashlib.sha256(verifier.encode("ascii")).digest()
).rstrip(b"=").decode("ascii")

assert len(verifier) >= 43
print(f"verifier_length={len(verifier)}")
print(f"challenge_length={len(challenge)}")
print("method=S256")
PY
```

Expected output:

```text
verifier_length=43
challenge_length=43
method=S256
```

The challenge itself is derived from the verifier and is safe to send in the authorization request. The verifier is sent only during the token exchange.

```mermaid
sequenceDiagram
    participant S as Sign-in session
    participant C as Client backend
    participant OP as Provider
    S->>C: Save state, nonce, verifier
    C->>OP: Redirect with state, nonce, challenge
    OP->>C: Callback with code and state
    C->>S: Match and consume state
    C->>OP: Code, redirect URI, verifier
    OP->>C: Tokens
    C->>C: Validate ID token, then create local session
```

## Trade-offs and failure modes

A backend-for-frontend (BFF) keeps OAuth tokens on the server and gives the browser an application session. This reduces direct exposure of provider tokens to browser scripts, but adds server-side session and token storage to secure. A browser-only client can avoid a backend session store, but must follow current browser-client guidance and carefully manage its token exposure and renewal strategy. Choose based on the app architecture and threat model, not convenience alone.

Refresh tokens can reduce repeated user interaction, but increase the impact of a credential leak. Request them only when the product needs continued access. Rotation improves detection of reuse only when the client safely handles replacement and concurrent requests. Provider-specific consent and revocation behavior can affect the user experience.

Discovery simplifies endpoint and key maintenance, but it is not permission to trust any URL. Pin the expected issuer, use TLS, and validate metadata identity. A changed issuer is a configuration change that deserves review. If metadata is temporarily unavailable, do not silently switch to an untrusted endpoint or accept unverified tokens; define availability behavior separately from identity validation.

A provider outage, invalid callback, expired code, or key rotation can interrupt sign-in. Give users a recoverable error and a way to restart the flow, while keeping internal details and secrets out of error messages. Do not create a session from partial results.

## Common mistakes

- Treating an access token as an ID token, or assuming every access token is a JWT.
- Decoding a JWT and trusting its claims without checking its signature and OIDC claims.
- Using email as the only account key or automatically linking accounts by matching email.
- Reusing a static `state`, `nonce`, or PKCE verifier across sign-in attempts.
- Treating `state`, `nonce`, and PKCE as interchangeable security controls.
- Assuming all providers issue refresh tokens or use the same rotation, expiry, and revocation rules.
- Trusting discovery metadata or keys from an issuer supplied by the browser.
- Logging authorization codes, access tokens, refresh tokens, or client secrets for debugging.
- Creating the application session before token validation has completed.

## In an interview

**Why does OIDC need an ID token if OAuth already returns an access token?** OAuth access tokens authorize access to a resource. OIDC defines authentication semantics and an ID token intended for the client. The client validates the ID token and uses its issuer-subject pair to identify the provider account.

**What does PKCE protect, and what does it not replace?** PKCE binds code redemption to the client that created the challenge, reducing the value of an intercepted authorization code. It does not replace callback correlation with state, ID-token validation, secure redirect URI registration, or confidential-client authentication where required.

**What do you check before accepting an ID token?** At minimum, verify its signature using keys for the trusted issuer, enforce the configured algorithm policy, check exact issuer, client audience, expiration, and the nonce if one was sent. Apply other OIDC rules for the response, including `azp` where applicable. Then map the subject only after validation.

## Practice

1. Draw a sign-in flow for a backend app. Mark where `state`, nonce, PKCE challenge, verifier, authorization code, access token, and ID token travel. Which values should never enter logs?
2. Review a provider’s official discovery metadata. Record its issuer, token endpoint, JWKS URI, and supported PKCE methods. Explain how your app confirms the metadata is for its configured issuer.
3. A callback has a valid-looking ID token but the wrong nonce. Should the app create a session? Explain which request the nonce was meant to bind.
4. Write a short checklist for refresh-token rotation, including what happens if two requests try to refresh at once.

## Recap

OAuth access and OIDC identity serve different purposes. The ID token is for the client and must be validated before login; use `(iss, sub)` rather than email as the provider identity. Discovery gives useful endpoints and key locations only after the issuer is trusted. Refresh tokens are sensitive, provider-dependent credentials. A safe integration combines exact redirect handling, state, nonce, PKCE, claim validation, careful storage, and a separate application session.

## Further reading

- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html) — ID-token claims, validation, UserInfo, and discovery.
- [RFC 9700: Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700.html) — current security guidance for OAuth deployments.
- [RFC 8414: OAuth 2.0 Authorization Server Metadata](https://www.rfc-editor.org/rfc/rfc8414.html) — authorization-server discovery metadata.
- [RFC 7636: Proof Key for Code Exchange (PKCE)](https://www.rfc-editor.org/rfc/rfc7636.html) — verifier and challenge construction.
- [RFC 6749: The OAuth 2.0 Authorization Framework](https://www.rfc-editor.org/rfc/rfc6749.html) — core roles, grants, and refresh-token behavior.
