---
title: "The OAuth Model: Roles, Tokens, and Safe Sign-In"
slug: "01-oauth-model"
number: 1
module: "oauth-model"
summary: "Understand OAuth roles, scopes, authorization codes, PKCE, state, redirects, and how OpenID Connect adds sign-in."
objectives:
  - "Identify the roles in an OAuth authorization flow."
  - "Explain the difference between access tokens and OpenID Connect ID tokens."
  - "Describe authorization code with PKCE and the protections it provides."
  - "Use scopes, state, redirect URIs, and consent with the right expectations."
prerequisites: []
estimatedMinutes: 25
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

Your photo app lets people import pictures from a cloud photo provider. You need permission to read the album they choose, but you must not ask them for their provider password or gain access to unrelated account data. How can your app ask for limited access, receive it safely, and make sure the response belongs to the sign-in attempt the user started?

OAuth 2.0 provides a framework for delegated authorisation: a user can grant a client limited access to a resource, without handing the client their password. It defines the roles and message flows involved, but it is not, by itself, a standard for proving a person’s identity to your app. OpenID Connect (OIDC) adds that identity layer.

These distinctions matter in everyday integration work. If you treat an access token as proof of a login, request broad scopes “just in case,” or accept a callback without checking it matches the original request, you can build an integration that behaves incorrectly or exposes user data. The goal is not to memorise every protocol detail. It is to understand what each value means, what it does not mean, and which checks belong in your application.

## Mental model

Think of OAuth as a permissioned exchange coordinated by an authorisation server. The user interacts with that server to approve access. Your client receives a credential that the resource server can use to decide whether to fulfil a request.

| Role | What it does | Example in the photo app |
|---|---|---|
| Resource owner | Can grant access to a protected resource | The person who owns the photos |
| Client | Requests delegated access | Your photo-import app |
| Authorisation server | Authenticates the user and handles authorisation | The photo provider’s consent and token service |
| Resource server | Hosts protected data and checks access tokens | The provider’s photo API |

One organisation may operate both the authorisation server and resource server, but they have different responsibilities. The client is your application; it is not the user’s browser. The browser, or another user agent, carries the user between the client and the authorisation server.

```mermaid
flowchart LR
    U[Resource owner] -->|approves access| AS[Authorisation server]
    C[Client app] -->|requests authorisation| AS
    AS -->|issues access token| C
    C -->|presents token| RS[Resource server]
    RS -->|protected data| C
```

An access token is a credential for accessing a resource under the token’s rules. It may be opaque or have a readable structure; OAuth does not require one particular token format. A client should treat it as sensitive and use it as directed by the provider. A token’s existence does not mean every API request will succeed: the resource server may reject it because it is expired, has insufficient scope, or is otherwise invalid.

Scopes are labels in an authorisation request that describe the access being requested. Their exact meaning is set by the provider and its API. A scope request is not proof that access was granted, and a granted scope is not a substitute for checking the outcome of an API call. Request the narrowest documented scopes that support the feature the user chose.

## Roles, tokens and scopes

OAuth defines multiple grant types, but the common sign-in integration for a web application uses the authorisation code grant. The client sends the user to the authorisation server; after authorisation, the server sends an authorisation code to the client’s registered redirect URI. The client exchanges that code at the token endpoint for tokens.

The code is not the access token. It is a short-lived, one-time credential intended for exchange at the token endpoint. In the usual web-server pattern, the browser carries the code in a redirect, while the client sends the code to the token endpoint over a back-channel HTTP request. This separation reduces the chance that access tokens are exposed in the browser’s address bar or navigation history.

OAuth and OIDC answer different questions:

- **OAuth:** Can this client access a protected resource with the permission represented by this token?
- **OIDC:** What authentication information does the provider assert about the user who authenticated?

OIDC builds on OAuth. A client requests OIDC by including the `openid` scope. The resulting ID token carries authentication claims for the client. An ID token is intended for the client, not as a general-purpose credential for calling an API. Conversely, an access token is intended for a resource server; its presence alone is not a standardised statement of the user’s identity. Do not assume access tokens are JWTs or try to infer identity from undocumented token contents.

## Authorisation code and PKCE

A client must be registered with the authorisation server. Registration provides values such as a client identifier and one or more permitted redirect URIs. A server-side web application can keep a client secret confidential. A native app or browser-based app cannot reliably keep a secret embedded in software delivered to a user, so a shared secret in those clients must not be treated as proof that the caller is the genuine app.

Proof Key for Code Exchange (PKCE, pronounced “pixie”) adds a per-request secret to the code flow. The client generates a random `code_verifier` and sends a derived `code_challenge` with the authorisation request. When exchanging the code, the client sends the original verifier. The authorisation server checks that it matches the challenge. Someone who captures the redirect code but lacks the verifier cannot complete the exchange.

For the `S256` method, the challenge is the URL-safe Base64 encoding, without trailing padding, of the SHA-256 digest of the verifier. Use a cryptographically secure random generator for real verifiers. Do not invent a predictable verifier or reuse one across transactions.

```mermaid
sequenceDiagram
    participant B as Browser
    participant C as Client
    participant A as Authorisation server
    participant R as Resource server
    B->>C: Start authorisation
    C->>B: Redirect with state and code_challenge
    B->>A: Authorisation request
    A->>B: Redirect with code and state
    B->>C: Callback
    C->>A: Exchange code with code_verifier
    A->>C: Tokens
    C->>R: API request with access token
    R->>C: Protected resource or error
```

PKCE does not replace client authentication where the provider requires it, nor does it replace state validation, secure redirect configuration, or token validation. It addresses a specific risk: interception of an authorisation code without the corresponding verifier.

## State, redirects and consent

The `state` parameter lets the client associate a callback with the authorisation request it initiated. Generate an unpredictable value for each transaction, store it in a place the client can check when the callback arrives, and compare the returned value before accepting the response. For a web app, that usually means binding the transaction to the user’s browser session. A mismatch or missing value should stop the flow rather than trigger a best-effort login.

State is not a token for the API and is not a replacement for PKCE. It helps defend the client’s request/response correlation and cross-site request forgery risks. Keep any data you need for the transaction server-side where practical; do not put secrets or sensitive user information into a value that may travel through the browser. OIDC clients also use a `nonce` to bind an ID token to an authentication request and detect certain replay scenarios. State and nonce serve related but distinct purposes.

The redirect URI is where the authorisation server sends the browser after the user acts. Register the URIs your app actually needs and compare them strictly according to the provider’s rules. A loosely matched URI or an open redirect on your own domain can give an attacker a way to send a response somewhere unintended. Do not accept an arbitrary callback destination supplied by a request parameter.

Consent is the user-facing step where the provider may ask the user to approve requested access. Whether a consent screen appears can depend on provider policy, user settings, prior grants, or other conditions; your integration should not assume it always appears. A user can deny access, and a provider can return an error instead of a code. Handle that outcome clearly. A consent decision also does not make your application’s scope request appropriate: ask only for permission needed by the feature.

```mermaid
flowchart TD
    A[Create transaction] --> B[Store state and PKCE verifier]
    B --> C[Redirect to registered URI at provider]
    C --> D{Callback received}
    D -->|state matches; code present| E[Exchange code with verifier]
    D -->|state mismatch, denial, or error| F[Stop and report outcome]
    E --> G[Validate response and establish app session]
```

## Worked example

Suppose a server-side web app lets a user connect a photo provider and import one selected album. Assume the provider documents an authorisation endpoint, a token endpoint, a photo API, and a read-only scope such as `photos.read`. The exact endpoint URLs, scope names, token formats, and response fields are provider-specific; the names below are illustrative, not provider defaults.

1. **Register the client.** Register the client with the provider, including the exact callback URI, such as `https://app.example.test/oauth/callback`. Store the client identifier in the app’s configuration. Store a client secret only in the server environment if the provider issues one and requires it. Never embed that secret in browser-delivered JavaScript.

2. **Start a transaction.** When the user chooses “Connect photos,” generate a cryptographically random state value and PKCE verifier. Save them with the user’s session or an equivalent short-lived server-side transaction record. Calculate the `S256` challenge from the verifier. If this is also a sign-in flow using OIDC, generate and store a nonce as well.

3. **Redirect the browser.** Send the browser to the provider’s authorisation endpoint with parameters like `response_type=code`, the registered `client_id` and `redirect_uri`, the requested scope, the generated `state`, `code_challenge`, and `code_challenge_method=S256`. The scope might be `photos.read`; for OIDC it would include `openid` and any documented identity scopes needed. The provider may display a consent screen, may reuse a prior grant, or may return an error.

4. **Handle the callback.** The provider redirects the browser to the registered callback. The client checks that the returned state matches the transaction it stored. If the user denied access, the provider may return an error parameter instead of a code; handle this as an expected outcome. If state is missing or mismatched, stop and do not exchange a code from that callback.

5. **Exchange the code.** Send the code, the original redirect URI, the client identifier, and the saved PKCE verifier to the token endpoint over HTTPS. A confidential client also authenticates as required by the provider. Do not assume a particular token response or lifetime unless the provider documents it. If the exchange fails, show a recoverable error and do not treat the user as connected.

6. **Use the access token.** Make the documented API request using the access token in the method the provider specifies—commonly an HTTP `Authorization: Bearer` header. Request only the selected album if the API supports that restriction. Handle API errors such as expired or insufficiently scoped access. Do not put bearer tokens in URLs, where they can leak through logs, browser history, or referrer data.

7. **Establish app sign-in separately.** If your goal includes signing the user into your app, use OIDC and validate its ID token according to the provider’s discovery metadata and OIDC requirements. Check such items as signature, issuer, audience, expiration, and the nonce you sent. Then create your own application session. Do not accept an unvalidated ID token or use an access token as a shortcut for this step.

Here is a small runnable Python example of the PKCE calculation. It uses the fixed verifier from the RFC 7636 test vector so the output is repeatable. **Do not use this fixed verifier in an application.** In production, generate a fresh verifier with a cryptographically secure random source for every transaction.

```python
import base64
import hashlib

def s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
expected = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
challenge = s256_challenge(verifier)

print("S256 challenge:", challenge)
print("Matches RFC test vector:", challenge == expected)
```

Save it as `pkce_demo.py`, then run:

```text
$ python3 pkce_demo.py
S256 challenge: E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM
Matches RFC test vector: True
```

The calculation is only one part of the flow. A correct challenge does not make a callback safe if the client fails to check state, uses an untrusted redirect, or accepts an invalid token.

## Trade-offs and failure modes

Authorisation code with PKCE is a strong general-purpose choice for interactive web, native, and browser-based integrations. Its steps add state to manage and require a token exchange, but they separate browser redirects from token delivery and protect the code exchange against interception. Use the flow and client authentication method the provider supports; do not choose a legacy grant merely because an old example uses it.

A confidential client’s secret can authenticate the client to a token endpoint, but it does not replace PKCE. A public client cannot keep a shared secret confidential. A refresh token, if issued, can extend access beyond the initial access token, so it needs careful storage and handling. Providers vary in whether they issue refresh tokens and what rotation or expiry rules apply. Read and implement those rules rather than assuming a universal lifetime or renewal behaviour.

Flows can fail at several stages: the user denies consent, the callback state does not match, the code expires or has already been used, the token endpoint rejects the exchange, or the API rejects the token. Handle these as different outcomes where useful, but avoid exposing credentials or detailed sensitive provider responses in logs. If the client cannot verify a response, fail closed and let the user start a new transaction.

## Common mistakes

- Calling an access token a “login token” and using it as proof of identity.
- Sending a provider password to your app instead of redirecting the user to the provider.
- Assuming scopes are standard across providers, or requesting every available scope.
- Treating a client secret embedded in a mobile app or frontend bundle as confidential.
- Skipping state checks because PKCE is enabled, or reusing state and verifier values.
- Accepting callback URLs through a wildcard or user-controlled redirect parameter.
- Putting access tokens or other credentials in query strings.
- Decoding a token and trusting its claims without the validation required for its purpose.
- Assuming that consent is always displayed, or that a successful callback guarantees API access.

## In an interview

**What is the difference between an authorisation code and an access token?** The code is a short-lived value exchanged at the token endpoint. The access token is used, under its rules, to request protected resources.

**What does PKCE protect?** It binds a code exchange to the client instance that created the verifier, reducing the value of an intercepted authorisation code.

**Does OAuth authenticate a user to my app?** OAuth describes delegated access. For standardised authentication claims, use OIDC and validate the ID token for your client.

**Why check state if PKCE exists?** They address different parts of the flow. State correlates a callback to the client’s original transaction; PKCE protects the code exchange.

## Practice

1. Your app needs to read one calendar. Write down the provider-specific scope you would request, and identify where you would verify what access was actually granted.
2. Draw the authorisation code flow for a browser-based app. Mark which values pass through the browser and which are sent to the token endpoint.
3. A callback contains a valid-looking code but the wrong state. What should the client do, and why?
4. A teammate proposes using an access token as the user’s stable account identifier. Explain why this is unsafe and what OIDC adds.

## Recap

OAuth lets a client request limited access to a protected resource without collecting the user’s password. The authorisation code grant separates the browser-delivered code from the token exchange; PKCE binds that exchange to a per-transaction verifier. State correlates the callback, redirect URIs constrain where it can go, and scopes express requested permissions. OAuth access tokens and OIDC ID tokens have different audiences and purposes. Validate every response before trusting it.

## Further reading

- [RFC 6749: The OAuth 2.0 Authorization Framework](https://www.rfc-editor.org/rfc/rfc6749)
- [RFC 7636: Proof Key for Code Exchange by OAuth Public Clients](https://www.rfc-editor.org/rfc/rfc7636)
- [RFC 9700: Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700)
- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html)
- [RFC 8252: OAuth 2.0 for Native Apps](https://www.rfc-editor.org/rfc/rfc8252)

**Animation 1 — Code exchange with PKCE**

```json
{
  "frames": [
    {"label": "Client creates verifier and challenge", "durationMs": 900},
    {"label": "Browser carries the authorisation request and code", "durationMs": 900},
    {"label": "Client exchanges the code with the verifier", "durationMs": 900}
  ]
}
```

**Animation 2 — State check on callback**

```json
{
  "frames": [
    {"label": "Store state with the pending transaction", "durationMs": 900},
    {"label": "Receive callback and compare returned state", "durationMs": 900},
    {"label": "Continue only when the transaction matches", "durationMs": 900}
  ]
}
```
