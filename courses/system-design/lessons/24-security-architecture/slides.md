---
title: "Security architecture"
subtitle: "Identity, authorisation, encryption, tenancy and threat modelling"
---

<!-- layout: title -->
# Security architecture
Who is calling, what may they do, and what could go wrong

???
This lesson is about the security decisions you make while designing, not after a breach. We cover login with OAuth and OpenID Connect, tokens, authorisation, service identity, encryption, secrets, multi-tenancy and threat modelling with STRIDE.

---

<!-- layout: numbers -->
# Two bugs, no clever attacker
- **365 days** lifetime of a leaked bearer token
- **30 people** could read the log that held it
- **2,000 tenants** exposed by one missing ownership check

???
Here is an illustrative invoicing app. One token lived a year and leaked into logs. Separately, an endpoint checked login but not ownership, so counting invoice ids read every tenant's data. Both are design decisions, which means design can prevent them.

---

<!-- layout: diagram -->
# Every hop answers: who, and may they?
```mermaid
flowchart LR
  U["User"] -->|"TLS + token"| G["Gateway"]
  G -->|"mTLS + token"| S["Service"]
  S -->|"mTLS"| D[("Database")]
  S --> P["Policy check"]
  S --> K["KMS"]
```
User identity rides in a token; workload identity rides in a certificate.

???
This is the mental model. Each arrow carries two identities: the user in a token and the calling workload in a certificate. The gateway checks, and the service checks again. Being inside the network grants nothing. That is defence in depth and zero trust in one picture.

---

<!-- layout: compare -->
# Authentication versus authorisation
## Authentication
- Answers **who is this?**
- OIDC login produces an identity
- Done once per session, verified per request
## Authorisation
- Answers **may they do this to this object?**
- Needs action, resource and tenant
- Must run where the object is loaded

???
Keep these two apart. A perfectly authenticated user can still be forbidden from a particular invoice. Many breaches come from checking only the first question.

---

<!-- layout: bullets -->
# Current OAuth rules (RFC 9700)
- Use **authorisation code + PKCE** whenever a user is involved
- Do not use the **implicit grant**
- Never use the **password grant**
- Register and match **exact redirect URIs**
- Machines use **client credentials**; TVs and CLIs use **device flow**

???
RFC 9700, the OAuth security best current practice, was published in January 2025. It requires PKCE for public clients and recommends it for confidential ones, so treat it as always on. The implicit and password grants are out. Machine-to-machine calls use client credentials, and devices without browsers use the device grant.

---

<!-- layout: diagram -->
# Authorisation code with PKCE
```mermaid
sequenceDiagram
  participant C as Client
  participant A as Auth server
  participant R as API
  C->>A: /authorize with code_challenge
  A->>C: code via redirect
  C->>A: /token with code + code_verifier
  A->>C: access, ID, refresh tokens
  C->>R: call with access token
```
A stolen code is useless without the verifier.

???
The client invents a random verifier and sends only its SHA-256 hash at the start. The code comes back through the browser, where it might leak. To redeem it, the client must present the original verifier, which never travelled through the browser. Use the S256 method, never plain.

---

<!-- layout: anim -->
# A stolen code fails without the verifier

```anim
{
  "type": "sequence",
  "title": "PKCE stops a stolen code",
  "participants": ["Client", "Auth server", "Thief"],
  "messages": [
    { "from": "Client", "to": "Auth server", "label": "/authorize with code_challenge", "caption": "The client sends only the hash of its secret verifier." },
    { "from": "Auth server", "to": "Client", "label": "code via redirect", "caption": "The code returns through the browser, where it can leak." },
    { "from": "Thief", "to": "Auth server", "label": "/token with stolen code", "caption": "A thief who copied the code tries to redeem it." },
    { "from": "Auth server", "to": "Thief", "label": "rejected", "caption": "Without the verifier the token call fails." },
    { "from": "Client", "to": "Auth server", "label": "/token with code + verifier", "caption": "The real client presents the verifier." },
    { "from": "Auth server", "to": "Client", "label": "access, ID, refresh tokens", "caption": "The hash matches the challenge, so tokens are issued." }
  ]
}
```

What leaks through the browser is useless on its own.

???
The client starts by sending only the SHA-256 hash of a random verifier. The code then comes back through the browser, and suppose a leaky log hands it to a thief. The thief's token request fails, because it cannot show the verifier. The real client presents the verifier, the server checks the hash, and the tokens are issued.

---

<!-- layout: compare -->
# Three tokens, three audiences
## ID token
- For the **client**, not APIs
- Signed JWT, read at login
- `aud` is the client id
## Access and refresh tokens
- Access: for **one API**, 5 to 15 minutes
- Refresh: for the auth server, rotated on use
- Reuse of an old refresh token revokes the family

???
The ID token tells the client who logged in. It is not a key for APIs, because its audience is the client. Access tokens are for one API and should be short. Refresh tokens rotate, and if an old one shows up again, someone has a copy, so revoke the whole family.

---

<!-- layout: bullets -->
# Validate every JWT fully
- Signature against an **algorithm allow-list**; never `alg: none`
- `iss` is your authorisation server
- `aud` is **this** API
- `exp` and `nbf` with about 60 seconds of skew
- Required scopes for this endpoint

???
JWTs are fast because the API validates them locally. That only helps if the API checks everything. The audience check is the one most often forgotten, and without it a token for a low-value API works on a high-value one.

---

<!-- layout: compare -->
# Bearer versus sender-constrained
## Bearer token
- Whoever holds it can use it
- Like cash
- Leak equals access until expiry
## Sender-constrained
- **DPoP**: signed proof per request
- **mTLS-bound**: tied to client certificate
- Stolen token fails without the key

???
A bearer token is cash: whoever has it spends it. DPoP, RFC 9449, and certificate-bound tokens, RFC 8705, tie the token to a key the client holds. A copied token is then worthless. Use them for mobile apps and high-value APIs.

---

<!-- layout: statement -->
# In browsers, keep tokens out of JavaScript
A backend for frontend holds tokens and gives the browser an HttpOnly, Secure, SameSite cookie.

???
Tokens in local storage are readable by any script on the page, so one cross-site scripting bug leaks them all. The BFF pattern runs OAuth on the server and gives the browser only a session cookie. Cookies bring CSRF risk, which SameSite plus a CSRF token handles.

---

<!-- layout: anim -->
# Only the service knows the owner

```anim
{
  "type": "graph",
  "title": "A cross-tenant read meets layered checks",
  "nodes": [
    { "id": "u", "label": "Tenant 41 user", "col": 0, "row": 1 },
    { "id": "g", "label": "Gateway", "col": 2, "row": 1 },
    { "id": "s", "label": "Invoice service", "col": 4, "row": 1 },
    { "id": "d", "label": "Pooled DB", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "u", "to": "g", "label": "GET invoice 8812" },
    { "from": "g", "to": "s" },
    { "from": "s", "to": "d" }
  ],
  "frames": [
    { "active": ["u", "g"], "edges": [["u", "g"]], "caption": "A tenant 41 user asks for tenant 77's invoice 8812." },
    { "active": ["g"], "status": { "g": "scope ok" }, "caption": "The gateway checks the token and scope, and passes it on." },
    { "active": ["s", "d"], "edges": [["g", "s"], ["s", "d"]], "status": { "g": "scope ok", "s": "denied" }, "caption": "The service loads the invoice, sees tenant 77 and denies the read." },
    { "active": ["d"], "status": { "g": "scope ok", "s": "denied", "d": "RLS backstop" }, "caption": "Row-level security would still filter the row if the check were missing." }
  ]
}
```

Gateway checks scopes; the service checks objects; deny by default.

???
Most systems mix roles, attributes and relationships, but placement matters more than the model. The gateway can only check that the token is valid and carries the invoices read scope. The invoice service is the one place that loads the object, so it sees that invoice 8812 belongs to tenant 77 and denies the read. Row-level security in the database is the backstop if someone forgets that check.

---

<!-- layout: diagram -->
# Service identity with mTLS
```mermaid
flowchart LR
  W1["Invoice service"] -->|"attest"| AG["Identity agent"]
  AG -->|"1-hour cert"| W1
  W2["Payment service"] -->|"attest"| AG
  AG -->|"1-hour cert"| W2
  W1 <-->|"mTLS"| W2
```
SPIFFE IDs name workloads; short-lived certificates renew automatically.

???
IP addresses are not identity. With SPIFFE, each workload gets an ID and a certificate that lives about an hour, issued after the agent verifies the workload. Both sides check certificates, and the payment service allows only the invoice service to call charge.

---

<!-- layout: diagram -->
# Envelope encryption
```mermaid
flowchart LR
  D["Plaintext"] -->|"AES-GCM with DEK"| C["Ciphertext"]
  DEK["DEK"] -->|"wrap"| KMS["KMS holds KEK"]
  KMS --> WD["Wrapped DEK"]
  C --> ST[("Storage")]
  WD --> ST
```
Rotate the KEK by re-wrapping small keys, not re-encrypting terabytes.

???
The data key encrypts data locally. The KMS only wraps and unwraps that small key, so bulk data never leaves the app. Every unwrap is logged and permission-checked. Per-tenant keys let you crypto-shred a tenant by deleting one key. In transit, use TLS 1.3 everywhere for forward secrecy.

---

<!-- layout: bullets -->
# Secrets that leak less
- Never in code, images or Git history
- Fetch at runtime, authorised by **workload identity**
- Prefer **dynamic credentials** that expire in an hour
- Rotate with two valid values during the switch
- Keep out of logs, crash reports and env dumps

???
Secrets in Git live forever. A secrets manager hands them out at runtime based on workload identity. Dynamic credentials are best, because a leak expires on its own. Rotation should be routine and tested.

---

<!-- layout: compare -->
# Tenant isolation: silo or pool
## Silo
- Own database or stack per tenant
- Strongest isolation, highest cost
- For regulated or very large tenants
## Pool
- Shared tables keyed by `tenant_id`
- Cheapest; isolation depends on every query
- Backstop with **RLS** and tenant-prefixed keys

???
Bridge models sit in between, sharing compute but separating schemas. In a pool, take the tenant from the token, put it in every key, and add row-level security as a backstop. Remember that PostgreSQL table owners bypass RLS unless forced. Add per-tenant rate limits against noisy neighbours.

---

<!-- layout: bullets -->
# STRIDE at trust boundaries
- **Spoofing**: replayed cookie or token; validate `aud`, bind tokens
- **Tampering**: CSRF payment; SameSite plus CSRF token
- **Repudiation**: denied refund; append-only audit log
- **Information disclosure**: leaked backup; per-tenant envelope keys
- **Denial of service**: one tenant floods exports; per-tenant limits
- **Elevation**: cross-tenant read; object checks plus RLS

???
Walk each element that crosses a trust boundary and ask the six STRIDE questions. Record the threat and mitigation in a table. Rank by likelihood times impact. In our example the cross-tenant read comes first because it needs only a login and a loop.

---

<!-- layout: numbers -->
# Short tokens are cheap
- **10 minutes** access token lifetime
- **10,000 users** active in the peak hour
- **17 per second** refresh calls to the auth server

???
Ten-minute tokens mean six refreshes per active user per hour. With ten thousand active users that is sixty thousand per hour, about seventeen per second. Any authorisation server handles that easily, so there is no performance excuse for year-long tokens.

---

<!-- layout: quiz -->
# An API accepts the ID token as its credential. What breaks?
- Nothing, ID tokens are signed JWTs
- The API has no audience check, so tokens for other apps work (correct)
- ID tokens cannot carry user ids
- ID tokens are opaque and need introspection

???
The ID token's audience is the client, not the API. So the API cannot tell whether the token was meant for it, and a token issued to some other app would pass. APIs should accept access tokens whose audience is that API.

---

<!-- layout: recap -->
# Recap
- Authorisation code + PKCE for users; no implicit or password grant
- Short, audience-checked access tokens; rotate refresh tokens
- Object checks in the service; mTLS between services
- TLS 1.3, envelope encryption, secrets manager with dynamic credentials
- Tenant id everywhere, RLS backstop; STRIDE at every boundary

???
Those are the decisions to make before launch. Next, we look at deployment and how to change a running system safely.
