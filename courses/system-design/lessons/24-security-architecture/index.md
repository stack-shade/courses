---
title: "Security architecture"
slug: "24-security-architecture"
number: 24
module: "production"
summary: "Authentication, authorisation, OAuth and OIDC, secrets, encryption, multi-tenancy and threat modelling."
objectives:
  - "Design authentication and authorisation for a service"
  - "Protect data in transit and at rest and manage secrets"
  - "Threat-model a design with STRIDE"
prerequisites: ["05-api-design", "04-how-a-request-travels"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "RFC 9700: Best Current Practice for OAuth 2.0 Security"
    url: "https://www.rfc-editor.org/rfc/rfc9700"
  - title: "RFC 7636: Proof Key for Code Exchange (PKCE)"
    url: "https://www.rfc-editor.org/rfc/rfc7636"
  - title: "RFC 6749: The OAuth 2.0 Authorization Framework"
    url: "https://www.rfc-editor.org/rfc/rfc6749"
  - title: "OpenID Connect Core 1.0"
    url: "https://openid.net/specs/openid-connect-core-1_0.html"
  - title: "RFC 9449: OAuth 2.0 Demonstrating Proof of Possession (DPoP)"
    url: "https://www.rfc-editor.org/rfc/rfc9449"
  - title: "RFC 8705: OAuth 2.0 Mutual-TLS Client Authentication and Certificate-Bound Access Tokens"
    url: "https://www.rfc-editor.org/rfc/rfc8705"
  - title: "RFC 8628: OAuth 2.0 Device Authorization Grant"
    url: "https://www.rfc-editor.org/rfc/rfc8628"
  - title: "RFC 7662: OAuth 2.0 Token Introspection"
    url: "https://www.rfc-editor.org/rfc/rfc7662"
  - title: "RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3"
    url: "https://www.rfc-editor.org/rfc/rfc8446"
  - title: "SPIFFE overview"
    url: "https://spiffe.io/docs/latest/spiffe-about/overview/"
  - title: "OWASP API Security Project"
    url: "https://owasp.org/www-project-api-security/"
  - title: "PostgreSQL documentation: Row Security Policies"
    url: "https://www.postgresql.org/docs/current/ddl-rowsecurity.html"
  - title: "Microsoft: Threats in the Threat Modeling Tool (STRIDE)"
    url: "https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats"
---

## Why this matters

Picture a business invoicing app with 2,000 customer companies (tenants) and 40,000 users. A mobile build shipped with an access token that lived 365 days and worked from any machine. A debug log printed it, and the logs went to a tool that 30 contractors could read. One leaked token, valid for a year, readable by 30 people. Had it lived 10 minutes and been bound to a key held only by the phone, the same leak would have been close to worthless.

A second, quieter bug: `GET /invoices/{id}` checks that the caller is logged in, but not that the invoice belongs to the caller's tenant. Ids are sequential integers, so any user can read every tenant's invoices by counting upwards. The OWASP API Security Top 10 lists this, broken object level authorisation, first.

Neither bug needs a clever attacker. Both are design decisions: token lifetime and binding, where authorisation runs, and where the tenant boundary is enforced. Security architecture makes those decisions on purpose, before launch.

## Mental model

Think of security as **a chain of questions every request must answer at every hop**, with each answer verified, never assumed:

1. **Who is calling?** Authentication of the user and of the workload carrying the request.
2. **May they do this to this object?** Authorisation of action, resource and tenant.
3. **Can anyone read or change it on the way?** Encryption in transit.
4. **Can anyone read it where it rests?** Encryption at rest and key management.
5. **What would an attacker try here?** Threat modelling.

```mermaid
flowchart LR
  U["User + device"] -->|"TLS + token"| G["Gateway"]
  G -->|"mTLS + token"| S["Service"]
  S -->|"mTLS"| D[("Database")]
  S --> P["Policy check"]
  S --> K["KMS"]
  V["Secrets store"] --> S
```

Notice that identity rides on every arrow twice: the user in a token, the workload in a certificate. The gateway checks, and the service checks again. That is **defence in depth**. It is also the core of **zero trust**: being inside the network grants nothing; every call proves who it is.

## Authentication with OAuth 2.0 and OpenID Connect

**Authentication** (authn) answers "who is this?" **Authorisation** (authz) answers "may they do this?" A perfectly authenticated user can still be unauthorised for a specific invoice, so keep the two separate in code.

**OAuth 2.0** ([RFC 6749](https://www.rfc-editor.org/rfc/rfc6749)) is a framework for delegated authorisation: an app (the **client**) gets an **access token** from an **authorisation server** so it can call an API (the **resource server**). OAuth alone does not tell the client who the user is. **OpenID Connect** (OIDC) adds an **ID token**, a signed JSON Web Token (JWT) saying who logged in and when.

### The flow to use: authorisation code with PKCE

The OAuth 2.0 Security Best Current Practice ([RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), January 2025) sets the rules:

- Use the **authorisation code grant** whenever a user is involved.
- Add **PKCE** ([RFC 7636](https://www.rfc-editor.org/rfc/rfc7636)). RFC 9700 requires it for public clients (mobile and single-page apps) and recommends it for confidential (server-side) clients. The OAuth 2.1 draft makes it mandatory. Treat it as always on.
- Do not use the **implicit grant** (tokens in the URL fragment): RFC 9700 says it should not be used.
- Do not use the **password grant** (the app collects the user's password): RFC 9700 says it must not be used.
- Register **exact redirect URIs** and match them exactly.

The authorisation code passes through the browser, where a malicious app or leaky log could grab it. PKCE (say "pixie") makes a stolen code useless: the client sends only the hash of a random secret and must show the secret to redeem the code.

```mermaid
sequenceDiagram
  participant B as Browser
  participant C as Client app
  participant A as Auth server
  participant R as API
  C->>C: make code_verifier, hash to code_challenge
  C->>B: redirect to /authorize with code_challenge, state
  B->>A: user logs in and consents
  A->>B: redirect to client with code, state
  B->>C: code, state
  C->>A: POST /token with code + code_verifier
  A->>A: check SHA-256 of verifier equals challenge
  A->>C: access token, ID token, refresh token
  C->>R: API call with access token
```

What to notice: the `code_verifier` is a random string of 43 to 128 characters; the `code_challenge` is its base64url-encoded SHA-256 hash, sent with `code_challenge_method=S256` (never `plain`). The `state` value (or OIDC `nonce`) ties the response to this login, so an attacker cannot inject their own code into your session. A thief who copies the code from the redirect lacks the verifier, so the `/token` call fails.


```anim
{
  "type": "sequence",
  "title": "PKCE stops a stolen code",
  "participants": ["Client app", "Browser", "Auth server", "Thief"],
  "messages": [
    { "from": "Client app", "to": "Browser", "label": "redirect with code_challenge", "caption": "The client sends only the SHA-256 hash of its random verifier." },
    { "from": "Browser", "to": "Auth server", "label": "user logs in and consents", "caption": "The user logs in at the authorisation server." },
    { "from": "Auth server", "to": "Browser", "label": "redirect with code, state", "caption": "The code comes back through the browser, where it can leak." },
    { "from": "Browser", "to": "Thief", "label": "code copied from a log", "caption": "A leaky log or malicious app copies the code." },
    { "from": "Thief", "to": "Auth server", "label": "POST /token with code only", "caption": "The thief tries to redeem the code without the verifier." },
    { "from": "Auth server", "to": "Thief", "label": "rejected", "caption": "No verifier, so the /token call fails." },
    { "from": "Client app", "to": "Auth server", "label": "POST /token, code + verifier", "caption": "The real client presents the verifier that never crossed the browser." },
    { "from": "Auth server", "to": "Client app", "label": "access, ID, refresh tokens", "caption": "The verifier's hash matches the challenge, so tokens are issued." }
  ]
}
```

Notice that the verifier never passes through the browser, so the only thing that can leak is useless on its own.

### Other grants

- **Client credentials**: a machine calls an API as itself, such as a nightly billing job. Authenticate it with a private key or mTLS ([RFC 8705](https://www.rfc-editor.org/rfc/rfc8705)) rather than a shared secret where possible.
- **Device authorisation** ([RFC 8628](https://www.rfc-editor.org/rfc/rfc8628)): for TVs and CLIs. The device shows a short code, the user approves on a phone, the device polls for tokens.

## Tokens, sessions and where they live

Three token types do three jobs. Mixing them up causes real bugs.

| Token | Audience | Typical form | Lifetime (illustrative) | Used for |
|---|---|---|---|---|
| ID token | The client app | Signed JWT | Read once at login | Telling the client who logged in |
| Access token | One API | Opaque string or signed JWT | 5 to 15 minutes | Calling that API |
| Refresh token | The auth server | Opaque string | Hours to weeks, rotated | Getting new access tokens |

**Opaque or JWT access tokens.** An opaque token is a random string; the API asks the authorisation server what it means ([introspection, RFC 7662](https://www.rfc-editor.org/rfc/rfc7662)). Revocation is instant, but each call or cache miss costs a round trip. A JWT carries signed claims that the API verifies locally in microseconds. The catch: a JWT stays valid until it expires, even after you revoke the session. Short lifetimes fix that: with 10-minute tokens, the worst case after revocation is 10 minutes.

An API validating a JWT must check, every time: the signature against an **allow-list of algorithms** (never `alg: none`); `iss`, the expected issuer; `aud`, that the token was issued **for this API**, so a token minted for a low-value API cannot be replayed against a high-value one; `exp` and `nbf`, with about 60 seconds of clock-skew allowance; and the scopes this endpoint needs.

> [!IMPORTANT]
> The ID token is for the client, not for APIs. Its `aud` is the client's id. An API that accepts ID tokens has no audience protection.

**Refresh token rotation.** Each use returns a new refresh token and invalidates the old one. If an old one ever reappears, someone holds a copy, so the server revokes the whole token family.

**Bearer versus sender-constrained.** A plain token is a **bearer token**: whoever holds it can spend it, like cash. A **sender-constrained** token is bound to a key, like a cheque needing a signature. **DPoP** ([RFC 9449](https://www.rfc-editor.org/rfc/rfc9449)) has the client sign a small proof per request with a private key whose thumbprint is recorded in the token. **mTLS-bound tokens** (RFC 8705) record the hash of the client's TLS certificate, so the token only works on a connection made with that certificate. Either way, a stolen token alone fails.

**Browser apps and the BFF.** Tokens kept in browser JavaScript (`localStorage`) are readable by any script on the page, so one cross-site scripting bug leaks them all. The IETF browser-apps draft recommends a **backend for frontend** (BFF) for most web apps: a small server-side component runs the OAuth flow as a confidential client, keeps tokens server-side, and gives the browser only a session cookie marked `HttpOnly`, `Secure` and `SameSite`. Cookies bring cross-site request forgery (CSRF) risk, which `SameSite` plus a CSRF token or custom-header check covers.

## Authorisation: deciding who may do what

Authentication produced an identity with claims. Authorisation turns that into yes or no for one action on one object.

| Model | Rule looks like | Good for | Weak spot |
|---|---|---|---|
| RBAC (role-based) | "Admins may delete invoices" | Small, stable permission sets | Role explosion as exceptions grow |
| ABAC (attribute-based) | "Allow if user.tenant == invoice.tenant" | Tenant, region, time, risk context | Policies hard to reason about and test |
| ReBAC (relationship-based) | "Allow if user edits a folder containing the doc" | Sharing and hierarchies | Needs a relationship store; checks fan out |

Real systems combine them: roles for coarse permissions, a tenant attribute check, relationships for sharing.

Where should the check run?

- **Gateway**: coarse checks only, such as "valid token with `invoices:read` scope". It cannot know whether invoice 8812 belongs to tenant 41.
- **Service**: the only place with the object, so the only place that can prevent broken object level authorisation.
- **Central policy engine**: one place to write, test and audit rules. It sits on the hot path, so run it as a local library or sidecar with cached policy, not a remote call per request.

A good default: the gateway authenticates and checks scopes; each service enforces object and tenant rules; policies live in version control with tests; anything without a rule is denied.


```anim
{
  "type": "graph",
  "title": "A cross-tenant read meets layered checks",
  "nodes": [
    { "id": "u", "label": "Tenant 41 user", "col": 0, "row": 1 },
    { "id": "g", "label": "Gateway", "col": 2, "row": 1 },
    { "id": "s", "label": "Invoice service", "col": 4, "row": 1 },
    { "id": "d", "label": "Pooled DB with RLS", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "u", "to": "g", "label": "GET /invoices/8812" },
    { "from": "g", "to": "s" },
    { "from": "s", "to": "d", "label": "load invoice" }
  ],
  "frames": [
    { "active": ["u", "g"], "edges": [["u", "g"]], "caption": "A tenant 41 user asks for invoice 8812, which belongs to tenant 77." },
    { "active": ["g"], "status": { "g": "scope ok" }, "caption": "The gateway sees a valid token with invoices:read and cannot know the owner." },
    { "active": ["s", "d"], "edges": [["g", "s"], ["s", "d"]], "status": { "g": "scope ok" }, "caption": "The service loads the invoice, the only place the owner is known." },
    { "active": ["s"], "status": { "g": "scope ok", "s": "denied" }, "caption": "Tenant 77 does not match the token's tenant 41, so the read is denied." },
    { "active": ["d"], "status": { "g": "scope ok", "s": "denied", "d": "backstop" }, "caption": "If that check were missing, row-level security would still filter by tenant." }
  ]
}
```

Notice that the gateway passes the request honestly; only the service and the database know whose invoice it is.

## Workload identity, encryption and secrets

### mTLS between services

Network location is not identity: IPs get reused and networks get breached. **Mutual TLS** (mTLS) makes both sides present certificates, so the payment service knows the caller really is the invoice service. The hard part is issuing and rotating certificates for thousands of short-lived workloads. **SPIFFE** standardises this: each workload gets an ID such as `spiffe://example.org/billing/invoice-api` and a short-lived certificate (an SVID), issued by an agent after it verifies the workload's node and service account. Certificates that live about an hour and renew automatically shrink the value of a stolen certificate and remove manual rotation.

```mermaid
flowchart LR
  W1["Invoice service"] -->|"attest"| AG["Identity agent"]
  AG -->|"1-hour cert"| W1
  W2["Payment service"] -->|"attest"| AG
  AG -->|"1-hour cert"| W2
  W1 <-->|"mTLS, both certs checked"| W2
  W2 --> AZ["Allow-list: invoice may call /charge"]
```

The payment service now authorises by workload: only `invoice-api` may call `/charge`. Forward the user's token too (or exchange it for a narrower one), so the downstream service knows both who calls and on whose behalf.

### Encryption in transit and at rest

Use **TLS 1.3** ([RFC 8446](https://www.rfc-editor.org/rfc/rfc8446)) on every hop, internal ones included. TLS 1.3 removed static RSA key exchange, so every connection has forward secrecy: a key stolen later cannot decrypt traffic recorded earlier. Its full handshake takes one round trip instead of TLS 1.2's two.

Disk encryption stops stolen drives, not database queries. For sensitive fields, use **envelope encryption**:

1. A **key management service** (KMS) holds a **key-encryption key** (KEK) that never leaves it.
2. The app generates a **data-encryption key** (DEK) per object or tenant, encrypts data locally (for example AES-256-GCM), and asks the KMS to wrap the DEK.
3. It stores the wrapped DEK beside the ciphertext and discards the plaintext DEK.
4. To read, it asks the KMS to unwrap the DEK, then decrypts locally.

```mermaid
flowchart LR
  D["Plaintext invoice"] -->|"AES-GCM with DEK"| C["Ciphertext"]
  DEK["DEK"] -->|"wrap"| KMS["KMS holds KEK"]
  KMS --> WD["Wrapped DEK"]
  C --> ST[("Storage")]
  WD --> ST
```

Bulk data never reaches the KMS. Rotating the KEK re-wraps small DEKs instead of re-encrypting terabytes, and every unwrap is a logged, permission-checked call. Per-tenant DEKs enable **crypto-shredding**: delete the key and that tenant's data is unreadable everywhere, backups included.

### Secrets

A secret is anything that grants access: passwords, API keys, signing keys.

- **Never in code or images.** Git history keeps them forever. Scan commits.
- **Fetch at runtime** from a secrets manager, authorised by workload identity.
- **Prefer dynamic credentials**, such as a database user created per instance and valid for 1 hour. Leaks then expire on their own.
- **Rotate** static secrets on a schedule, accepting two valid values during the switch so rotation needs no downtime.
- **Keep secrets out of logs and dumps.** Debug pages and crash reporters print environment variables; mounted files or API fetches leak less.

## Multi-tenancy and isolation

The question for a SaaS system is where the wall between tenants sits.

| Model | What is shared | Isolation | Cost per tenant | Choose when |
|---|---|---|---|---|
| Silo | Nothing: own database, often own stack | Strongest; blast radius of one | Highest | Regulated or very large tenants |
| Pool | Everything; rows keyed by `tenant_id` | Logical; depends on every query | Lowest | Many small self-serve tenants |
| Bridge | Shared compute, separate schemas or databases | Medium | Medium | Mixed customer base |

In a pool, one forgotten `WHERE tenant_id = ?` leaks data. Make isolation structural:

- **Tenant id in every key**: primary keys, cache keys, storage prefixes, message headers. `invoice:8812` collides across tenants; `t41:invoice:8812` does not.
- **Tenant from the token**, never from the URL or body.
- **Row-level security** as a backstop. In PostgreSQL, a policy `USING (tenant_id = current_setting('app.tenant_id')::uuid)` filters every query. Superusers and, by default, the table owner bypass it, so connect as a separate role or use `FORCE ROW LEVEL SECURITY`.
- **Per-tenant encryption keys** for sensitive data.
- **Noisy-neighbour limits**: per-tenant rate limits, quotas and fair queues, so one tenant's import cannot starve the rest.

## Worked example

Threat-model a small design with **STRIDE**, Microsoft's six threat categories: **S**poofing, **T**ampering, **R**epudiation, **I**nformation disclosure, **D**enial of service and **E**levation of privilege. Each breaks a property: authenticity, integrity, non-repudiation, confidentiality, availability and authorisation.

**The system**: the invoicing SaaS from the opening. 2,000 tenants, 40,000 users, 1,500 requests per second at peak (illustrative). Browser to BFF, BFF to API gateway, gateway to invoice service. The invoice service uses a pooled PostgreSQL database, stores PDFs in object storage and calls a payment service.

```mermaid
flowchart LR
  B["Browser"] -->|"cookie"| BFF["BFF"]
  BFF -->|"access token"| GW["API gateway"]
  GW --> INV["Invoice service"]
  INV --> DB[("Pooled DB")]
  INV --> OBJ[("PDF storage")]
  INV -->|"mTLS"| PAY["Payment service"]
  IDP["Auth server"] --> BFF
```

**Step 1: mark trust boundaries.** Browser to BFF crosses the internet. BFF to gateway enters the private network. Invoice to payment crosses a team and money boundary. Threats cluster where data crosses boundaries.

**Step 2: walk each element with the six letters** and record the ones that apply.

| Element | Threat | Example | Mitigation |
|---|---|---|---|
| Browser to BFF | Spoofing | Stolen session cookie replayed | `HttpOnly`, `Secure`, `SameSite` cookie; idle timeout; re-auth for payment changes |
| Browser to BFF | Tampering | CSRF approves a payment | `SameSite=Strict` on sensitive routes plus CSRF token |
| BFF to gateway | Spoofing | Token for another API replayed | Validate `iss`, `aud`, `exp`, algorithm allow-list |
| Invoice service | Elevation of privilege | Tenant 41 user reads tenant 77 invoice | Tenant from token; object check; RLS; random ids |
| Invoice service | Repudiation | Admin denies issuing a refund | Append-only audit log: user, tenant, action, time, request id |
| Pooled DB | Information disclosure | Leaked backup exposes bank details | Field-level envelope encryption, per-tenant DEKs |
| PDF storage | Information disclosure | Guessable PDF URLs | Private bucket; 5-minute signed URLs; tenant prefix |
| Invoice to payment | Spoofing | Compromised pod calls `/charge` | mTLS with SPIFFE IDs; allow-list `invoice-api` only |
| Gateway | Denial of service | One tenant floods bulk export | Per-tenant limit, for example 50 requests per second; queued exports |

**Step 3: rank.** Score likelihood times impact. The cross-tenant read needs only a login and a loop, and its impact is a breach across 2,000 tenants: fix first. The rogue `/charge` call needs a prior breach, so it is less likely, but it loses money directly: second.

**Step 4: check the cost of a mitigation.** Suppose 10-minute access tokens with rotating refresh tokens. An active user refreshes 6 times per hour. If 25% of 40,000 users are active in the peak hour, that is 10,000 × 6 = 60,000 refreshes per hour, about 17 per second. That is trivial for an authorisation server, so there is no performance reason to accept year-long tokens.

**Step 5: repeat on change.** A new payment webhook is a new boundary: verify its signature and timestamp.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| JWT access tokens | Local validation, no call per request | Hard to revoke before expiry | Most APIs, with short lifetimes |
| Opaque tokens + introspection | Instant revocation | Network call or cache per request | High-risk APIs |
| BFF with session cookie | Tokens never in browser JavaScript | Extra component; CSRF to handle | Most browser apps |
| DPoP or mTLS-bound tokens | Stolen token useless without key | Client key management | Mobile, high-value and server-to-server APIs |
| Central policy engine | One place to write and audit rules | Another critical dependency | Many services sharing rules |
| Pool tenancy + RLS | Cheapest to run | Isolation relies on discipline and backstops | Many small tenants |
| Silo tenancy | Strongest isolation, per-tenant restore | Cost and sprawl | Regulated or very large tenants |

Failure modes to plan for:

- **Authorisation server outage**: no logins or refreshes. Existing JWTs work until expiry. Run it highly available and cache its public keys (JWKS) in APIs.
- **Signing key rotation breaks validation**: publish the new key before using it.
- **Certificate renewal stops**: short-lived certs then fail fast and everywhere. Alert on remaining certificate lifetime.
- **KMS throttling**: every decrypt needs an unwrap. Cache unwrapped DEKs in memory briefly.
- **RLS silently bypassed** because the app connects as table owner. Test cross-tenant reads in CI.

## Common mistakes

- **Using the implicit or password grant**: tokens leak in URLs and apps see passwords. Use authorisation code with PKCE for every user-facing client.
- **Sending ID tokens to APIs**: the API cannot tell the token was meant for it. Send access tokens with the API's own `aud`.
- **Checking login but not ownership**: any user can read any record by guessing ids. Check tenant and ownership on every object access in the service.
- **Long-lived bearer tokens**: one leak lasts months. Use short access tokens, rotating refresh tokens and sender-constraining.
- **Trusting the internal network**: one breached pod gets full access. Use mTLS with workload identity and per-service allow-lists.
- **Secrets in logs and environment dumps**: crash reporters print them. Fetch from a secrets manager, prefer dynamic credentials, scrub logs.
- **Keys without tenant id**: two tenants' invoice 8812 collide in a cache. Prefix every key with the tenant.

## In an interview

Security arrives as a follow-up: "How do users log in?" or "How do you stop tenant A seeing tenant B?" A strong answer separates authn from authz and names current practice: OIDC with code plus PKCE, short audience-checked access tokens, a BFF, object and tenant checks with RLS backstop, mTLS between services, envelope encryption, a secrets manager, and a STRIDE pass over the riskiest boundary.

Likely follow-ups:

- **"How do you revoke a JWT?"** You cannot un-sign it. Keep it to 5 to 15 minutes, revoke the refresh token, and for emergencies check a small deny-list of token ids at the gateway until they expire.
- **"Why PKCE if the server has a client secret?"** PKCE also blocks authorisation code injection. RFC 9700 recommends it for confidential clients too.
- **"Silo or pool?"** Pool by default for cost, with tenant id everywhere and RLS; silo for tenants whose size or contract justifies it, with a path to move between them.

## Practice

1. A mobile team wants a 90-day bearer access token on the device "so users never log in again". Propose a better design.

> [!TIP]
> **Answer:** Authorisation code with PKCE. Issue 10-minute access tokens and a refresh token that rotates on each use, with a 90-day absolute limit and reuse detection that revokes the family. Bind tokens to a device key with DPoP so a copied token fails elsewhere. Users still never see a login prompt.

2. Your pooled PostgreSQL database uses RLS keyed on `app.tenant_id`, yet tenant 41 can read tenant 77's rows. Give two likely causes.

> [!TIP]
> **Answer:** The app connects as a superuser or the table owner, which bypasses RLS unless `FORCE ROW LEVEL SECURITY` is set. Or a pooled connection still carries `app.tenant_id` from a previous request; set it per transaction with `SET LOCAL` from the token's tenant claim.

3. Rotating the master key for 40 TB of encrypted invoices is estimated at a week of re-encryption. How does envelope encryption change that?

> [!TIP]
> **Answer:** The KEK only wraps DEKs. With one DEK per tenant, rotation is 2,000 small re-wrap calls to the KMS, done in minutes. The 40 TB of ciphertext is untouched.

## Recap

- Authentication says who; authorisation says whether this identity may do this action to this object. Check both on every hop.
- For users, use OIDC with authorisation code and PKCE; never the implicit or password grants (RFC 9700).
- ID tokens are for clients; access tokens are for one API. Validate signature, `iss`, `aud` and `exp`, keep access tokens short, rotate refresh tokens.
- Sender-constrained tokens (DPoP, mTLS-bound) make stolen tokens useless; a BFF keeps tokens out of the browser.
- Services prove identity with mTLS and short-lived workload certificates such as SPIFFE SVIDs.
- Use TLS 1.3 in transit, envelope encryption with a KMS at rest, and a secrets manager with short-lived credentials.
- Make tenant isolation structural: tenant from the token, in every key, RLS as backstop, per-tenant keys and limits.
- Threat-model with STRIDE at trust boundaries, rank by likelihood and impact, and repeat when the design changes.

## Further reading

- [RFC 9700: Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700): the current rules on grants, PKCE, redirect URIs and refresh tokens.
- [RFC 7636: Proof Key for Code Exchange](https://www.rfc-editor.org/rfc/rfc7636): a short spec for PKCE and the attack it stops.
- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html): defines the ID token and how clients must validate it.
- [RFC 9449: DPoP](https://www.rfc-editor.org/rfc/rfc9449): binding tokens to a client key at the application layer.
- [SPIFFE overview](https://spiffe.io/docs/latest/spiffe-about/overview/): the standard model for workload identity and short-lived service certificates.
- [OWASP API Security Project](https://owasp.org/www-project-api-security/): the API Top 10, led by broken object level authorisation.
