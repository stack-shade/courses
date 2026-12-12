<!-- layout: title -->
# The OAuth Model
## Roles, tokens, and safe sign-in

OAuth 2.0 & OpenID Connect · Lesson 1

**Goal:** Request limited access safely—and know when you need OIDC for sign-in.

???
Start with a practical question: how can an app access a user’s selected photos without asking for their provider password? OAuth provides a way to request delegated access. We’ll also see why OAuth alone is not a standard for signing a user into your app.

---

<!-- layout: statement -->
# Lesson slide 2
## The four roles

- **Resource owner:** the person who can grant access to their photos.
- **Client:** your photo-import app, which requests delegated access.
- **Authorisation server:** authenticates the user and handles authorisation.
- **Resource server:** hosts the photo API and checks access tokens.

The browser carries the user between the client and the authorisation server; it is not the client.

???
Keep the responsibilities distinct, even when one provider operates both servers. The client is your application, while the browser carries the user through redirects. The user can approve access without sharing their provider password with your app.

---

<!-- layout: statement -->
# Lesson slide 3
## Two tokens, different jobs

| | Access token | OIDC ID token |
|---|---|---|
| Answers | Can this client access a protected resource under this token’s rules? | What authentication information does the provider assert about the user? |
| Intended for | Resource server | Client |
| Key caution | Not standardised proof of user identity | Validate it for your client before trusting it |

- OAuth handles delegated access; OIDC adds an identity layer using the `openid` scope.
- Scopes describe requested access; their meaning is provider-specific. Ask for the narrowest documented scopes your feature needs.

???
An access token is a credential for a resource server, not a standardised login assertion. An ID token is intended for the client and carries OIDC authentication claims. Do not assume an access token is a JWT or infer identity from undocumented token contents. A requested scope does not prove access was granted, and an API can still reject a token.

---

<!-- layout: statement -->
# Lesson slide 4
## Authorisation code with PKCE

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser
    participant C as Client
    participant A as Authorisation server
    participant R as Resource server
    U->>C: Start authorisation
    C->>C: Create state, verifier, and challenge
    C->>B: Redirect with state and challenge
    B->>A: Authorisation request
    A-->>B: Redirect with code and state
    B->>C: Callback
    C->>C: Check returned state
    C->>A: Exchange code with verifier
    A-->>C: Tokens
    C->>R: API request with access token
    R-->>C: Protected data or error


- The code is short-lived and exchanged at the token endpoint; it is not the access token.
- PKCE binds the exchange to a per-transaction verifier. For `S256`, derive the challenge using SHA-256 and URL-safe Base64 without padding.

???
In the usual web-server pattern, the browser carries the code in a redirect and the client exchanges it with the token endpoint over a back-channel request. PKCE uses a fresh random verifier and a derived challenge to make an intercepted code insufficient on its own. It does not replace state checks, secure redirect configuration, or any required client authentication.
```

---

<!-- layout: statement -->
# Lesson slide 5
## State, redirects, and consent

- **State:** generate an unpredictable value per transaction, bind it to the user’s session, and compare it on callback. Missing or mismatched state? Stop.
- **Redirect URI:** register the URIs you need and check them strictly. Don’t accept an arbitrary callback destination or rely on an open redirect.
- **Consent:** a provider may show a prompt, reuse a prior grant, or return an error if the user denies access. Handle each outcome.
- **OIDC nonce:** bind an ID token to an authentication request; it has a different purpose from state.

???
State correlates the callback to the transaction the client started and helps defend against cross-site request forgery risks. PKCE and state address different parts of the flow, so keep both checks. Consent screens are not guaranteed to appear, and a denied request is an expected outcome to handle clearly.

---

<!-- layout: statement -->
# Lesson slide 6
## Worked example: connect a photo provider

1. Register the client and exact callback URI; keep any required client secret on the server.
2. On **Connect photos**, create and store fresh state and a PKCE verifier; derive the `S256` challenge.
3. Redirect with `response_type=code`, client ID, registered URI, a narrow provider scope such as `photos.read`, state, and PKCE parameters.
4. On callback, check state and handle denial or errors before exchanging any code.
5. Exchange the code over HTTPS with the original URI and verifier; authenticate a confidential client if required.
6. Use the access token as the provider documents. If app sign-in is also needed, use OIDC, validate the ID token, then create your app session.

???
Treat names such as `photos.read` as illustrative: scope names, endpoints, and token response details depend on the provider. Only proceed with the code exchange after validating the callback state. API access and signing the user into your own app are separate tasks, even if one flow supports both.

---

<!-- layout: statement -->
# Lesson slide 7
## Try the PKCE `S256` calculation

This runnable Python example uses a fixed RFC test vector for repeatable output. **Never reuse this verifier in an application.**

```python
import base64
import hashlib

def s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode('ascii')).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')

verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'
expected = 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
challenge = s256_challenge(verifier)

print('S256 challenge:', challenge)
print('Matches RFC test vector:', challenge == expected)


text
$ python3 pkce_demo.py
S256 challenge: E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM
Matches RFC test vector: True


???
The code uses only Python’s standard library and shows the URL-safe Base64 encoding without trailing padding. In production, generate a fresh verifier with a cryptographically secure random source for every transaction. A correct challenge alone does not make a flow safe; the client must still check state and validate the rest of the response.
```

---

<!-- layout: statement -->
# Lesson slide 8
## Trade-offs and failure modes

**Authorisation code with PKCE**
- A strong general-purpose choice for interactive web, native, and browser-based integrations.
- Adds transaction state and a token exchange, while separating browser redirects from token delivery.

**Plan for failures and credentials**
- A code can expire or be reused; the token endpoint or API can reject a request.
- Client secrets belong only in confidential server environments; they don’t replace PKCE.
- Refresh tokens, if issued, need careful storage and provider-specific expiry or rotation handling.
- Fail closed when a response cannot be verified; avoid logging credentials or sensitive provider details.

???
PKCE reduces the value of an intercepted authorisation code, but it is not a complete security solution. A confidential client secret may authenticate the client where required, while a public client cannot keep an embedded secret confidential. Providers differ on refresh tokens and renewal rules, so follow their documentation rather than assuming a universal lifetime.

---

<!-- layout: statement -->
# Lesson slide 9
## Avoid these mistakes—and practise

**Avoid:** treating an access token as login proof; requesting every scope; embedding a client secret in frontend code; skipping state because PKCE is enabled; accepting loosely matched redirects; or putting bearer tokens in URLs.

**Practise:**
1. Choose the narrow provider scope for reading one calendar and identify how you’d check the resulting API access.
2. Draw the code flow and mark which values pass through the browser versus the token endpoint.
3. Explain why a callback with the wrong state must stop, even if its code looks valid.
4. Explain what OIDC adds when an app needs sign-in.

???
These exercises test decisions you’ll make during an integration, not memorisation of provider-specific names. For the flow diagram, distinguish the browser-delivered callback from the client’s token exchange. For sign-in, explain why an access token is not a substitute for a validated OIDC ID token.

---

<!-- layout: recap -->
# Lesson slide 10
## Remember the purpose of each value

- **OAuth:** delegated access without collecting the user’s provider password.
- **Authorisation code:** short-lived value exchanged for tokens.
- **PKCE:** binds that exchange to a fresh verifier.
- **State:** correlates the callback to the original transaction.
- **Scopes:** provider-defined requested permissions—ask only for what the feature needs.
- **OIDC ID token:** authentication claims for the client; validate before trusting.

**Verify every response before trusting it.**

???
OAuth access tokens and OIDC ID tokens have different audiences and purposes. Use PKCE, validate state, constrain redirect URIs, and request narrow scopes. When you cannot verify a response, stop the flow rather than trying to make a best-effort login.
