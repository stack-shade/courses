---
title: "Security fundamentals"
slug: 14-security-fundamentals
order: 14
stage: B
module: building-blocks
summary: "Threat-model a system with STRIDE and design its authentication, authorization, encryption, secrets handling and abuse controls."
level: intermediate
estimatedMinutes: 60
status: draft
prerequisites: [04-internet-fundamentals, 05-api-design, 09-traffic-management-and-load-balancing]
objectives:
  - "Apply STRIDE to a data-flow diagram and list concrete threats and mitigations"
  - "Explain the difference between authentication and authorization and compare sessions with tokens"
  - "Describe the OAuth 2.0 authorization code flow with PKCE and the role of OpenID Connect"
  - "Design encryption in transit and at rest, including mTLS between services and secrets management"
  - "Calculate and design rate limits that slow credential stuffing and abuse"
tags: [security, authentication, authorization, oauth, encryption]
related:
  - ../case-studies/03-rate-limiter.md
  - ../case-studies/16-multi-tenant-saas.md
  - ../case-studies/12-payments-and-ledger.md
  - ../projects/intermediate-notification-platform/README.md
slides: ../slides/14-security-fundamentals.md
video: null
lastReviewed: 2026-11-29
---

# Security fundamentals

## Why this matters

A small fitness app lets users log workouts and share them with friends. In its first year, four things happen. A user discovers that changing `/api/workouts/1043` to `/api/workouts/1044` shows a stranger's workout, including the GPS trace of their home. An attacker takes 2 million leaked email-password pairs from another site and tries them against the login endpoint; 1.5% work, so about 30,000 accounts are taken over. An engineer pastes a database password into a public GitHub gist while debugging. And a JWT library accepts tokens with `"alg": "none"`, so anyone can mint an admin token.

None of these attacks need advanced skill. They exploit design gaps: a missing authorization check, no rate limit on login, secrets living in code, and trust in a token's own claim about how it was signed. Security in system design is mostly about putting the right check at the right boundary, every time, and assuming that anything crossing a boundary may be hostile.

## Mental model

Think of an office building. The **front desk** checks your ID and gives you a badge: that is **authentication**, proving who you are. Each door has a reader that decides whether your badge opens it: that is **authorization**, deciding what you may do. The building has **walls** (network boundaries), **cameras** (logs and audit trails), a **key cabinet** (secrets management) and a **guard who notices someone trying 500 doors** (rate limiting and abuse detection). Badges **expire** at the end of the day (token lifetimes). And when an employee leaves, you need a way to **cancel their badge** right now (revocation).

Precisely:

- **Authentication (authN)** verifies an identity claim: a password, a passkey, a certificate, or a token issued by a trusted identity provider.
- **Authorization (authZ)** decides whether an authenticated principal may perform an action on a resource, by role (RBAC), attributes (ABAC) or relationships (ReBAC, such as "is a friend of the owner").
- A **trust boundary** is any point where data or control passes between parties with different levels of trust: browser to API, API to database, your service to a third party.

## How it works

### Threat modeling with STRIDE

Threat modeling asks four questions: what are we building, what can go wrong, what will we do about it, and did we do a good job? Draw the data flow, mark the trust boundaries, then walk through each element with **STRIDE**, a mnemonic from Microsoft:

| Threat | Violates | Example in the fitness app | Mitigation |
|---|---|---|---|
| **S**poofing | Authentication | Credential stuffing on login | MFA, passkeys, rate limits, breached-password checks |
| **T**ampering | Integrity | Editing a JWT's `role` claim | Signed tokens with a fixed algorithm, server-side checks |
| **R**epudiation | Non-repudiation | "I never deleted that team" | Append-only audit logs with actor and time |
| **I**nformation disclosure | Confidentiality | Reading another user's workout by ID | Object-level authorization on every request |
| **D**enial of service | Availability | Flooding the export endpoint | Rate limits, quotas, timeouts, queueing |
| **E**levation of privilege | Authorization | A normal user calling admin APIs | Deny by default, role checks in the service, not the UI |

```mermaid
flowchart LR
  subgraph Internet["Untrusted: internet"]
    B[Browser / mobile app]
  end
  subgraph Edge["Edge boundary"]
    WAF[CDN + WAF + rate limiter]
    LB[Load balancer, TLS termination]
  end
  subgraph Internal["Internal network (mTLS)"]
    API[API service]
    Auth[Auth service / IdP]
    DB[(Database, encrypted at rest)]
    V[Secrets manager]
  end
  B -- HTTPS --> WAF --> LB --> API
  API -- verify token --> Auth
  API -- least-privilege creds --> DB
  API -. fetch short-lived secrets .-> V
```

Notice that every arrow crossing a boundary is a place to authenticate, authorize, validate input and log.

### Sessions versus tokens

**Server-side sessions.** After login, the server stores a session record (user ID, expiry) and sends an opaque random ID in a cookie. Every request looks up the session (around 1 ms in Redis). Revocation is instant: delete the record. Set cookies with `Secure`, `HttpOnly` (JavaScript cannot read them) and `SameSite=Lax` or `Strict` (limits cross-site request forgery).

**Self-contained tokens (JWT).** The server signs a JSON payload of claims (`sub`, `exp`, `scope`) and the client sends it as `Authorization: Bearer ...`. Any service with the public key can verify it without a database lookup, which suits many services and many regions. The costs and pitfalls:

- **Revocation is hard.** A stolen token is valid until `exp`. Keep access tokens short (5-15 minutes) and pair them with a refresh token that is stored server-side and can be revoked.
- **Algorithm confusion.** Never let the token's `alg` header pick the verification algorithm. Pin the expected algorithm and key; reject `none`. RFC 8725 lists these best practices.
- **Validate every claim that matters:** signature, `exp`, `nbf`, `iss` and `aud`. A token issued for service A must not be accepted by service B.
- **JWTs are signed, not encrypted.** Anyone can base64-decode the payload; never put secrets or sensitive personal data in it.
- **Storage in the browser.** Tokens in `localStorage` are readable by any injected script; `HttpOnly` cookies are safer against XSS.

A common hybrid for web apps: a server-side session cookie for the browser, and short-lived JWTs between internal services.

### OAuth 2.0 and OpenID Connect

**OAuth 2.0** (RFC 6749) is a framework for **delegated authorization**: a user lets an application (the client) access their resources on another service without giving it their password. **OpenID Connect (OIDC)** is an identity layer on top that adds an **ID token**, a signed JWT that tells the client who the user is. "Sign in with Google" is OIDC.

For browser and mobile apps, use the **authorization code flow with PKCE** (Proof Key for Code Exchange, RFC 7636). The implicit flow, which returned tokens in the URL, is deprecated by the OAuth 2.0 Security Best Current Practice (RFC 9700).

```mermaid
sequenceDiagram
  participant U as User's browser
  participant C as Client app
  participant AS as Authorization server
  participant RS as Resource API
  C->>C: create code_verifier (random), code_challenge = SHA256(verifier)
  C->>U: redirect to AS /authorize?code_challenge=...&state=...
  U->>AS: login + consent
  AS->>U: redirect back with ?code=...&state=...
  U->>C: code
  C->>AS: POST /token code + code_verifier
  AS->>AS: check SHA256(verifier) == challenge
  AS-->>C: access token (+ refresh token, + ID token with OIDC)
  C->>RS: API call with Bearer access token
```

Notice that an attacker who intercepts the authorization code cannot redeem it, because only the real client knows the `code_verifier`.

Key details: the `state` parameter (or OIDC `nonce`) ties the response to the request and prevents CSRF on the redirect; redirect URIs must be registered and matched exactly; access tokens carry **scopes** that limit what the client may do. For service-to-service calls with no user, use the **client credentials** grant.

### TLS and mTLS

**TLS** (TLS 1.3 is RFC 8446) gives a connection confidentiality, integrity and server authentication: the client checks that the server's certificate chains to a trusted authority and matches the hostname. Use TLS 1.2 or 1.3 only, enable HSTS so browsers never fall back to HTTP, and automate certificate renewal (ACME, RFC 8555, as used by Let's Encrypt). Expired certificates remain a common cause of outages.

**Mutual TLS (mTLS)** adds client authentication: both sides present certificates. Between internal services, mTLS means a compromised machine on the network cannot simply call the payments service; it needs a valid workload certificate. Service meshes automate issuing short-lived workload certificates (SPIFFE IDs are one standard for naming them).

### Encryption at rest and keys

**At rest** means stored data: database files, backups, object storage, logs. Disk or storage-level encryption protects against stolen disks and misplaced backups, and is usually one setting. It does not protect against an attacker who has database credentials, because the database decrypts transparently. For highly sensitive fields (national IDs, payment data), add **application-level or field-level encryption**, so a database dump alone is useless.

Use **envelope encryption**: each object or record is encrypted with a data key; data keys are encrypted with a key-encryption key held in a key management service (KMS) or HSM that never releases it. Rotating the master key means re-wrapping small data keys, not re-encrypting terabytes. Store passwords only as slow, salted hashes (Argon2id, scrypt or bcrypt), never encrypted and never with a fast hash like SHA-256.

### Secrets management

Secrets are database passwords, API keys, signing keys and certificates. Rules:

- Never in source code, container images or client apps; scan repositories for leaks.
- Store in a secrets manager (HashiCorp Vault, cloud secret managers), fetched at runtime with an identity the platform gives the workload, not with another secret.
- Prefer **short-lived, dynamically issued** credentials (a database login valid for 1 hour) over static ones.
- Least privilege: the reporting job gets read-only access to two tables, not the admin account.
- Rotate regularly and have a tested runbook for emergency rotation after a leak.

### Rate limiting and abuse prevention

Rate limits enforce fairness and slow attacks. Common algorithms:

- **Token bucket:** a bucket of capacity `B` refills at `r` tokens/s; each request takes one. Allows bursts up to `B` with a long-run rate `r`.
- **Fixed window:** count per minute; simple but allows 2× bursts at window edges.
- **Sliding window:** smooths the edge effect using weighted counts from the previous window.

Key the limit by what the attacker must spend: per account for login attempts, per IP and per IP range for anonymous traffic, per API key for partners. Return `429 Too Many Requests` with `Retry-After`. Distributed limits need a shared counter (often Redis) or approximate local limits. The [rate limiter case study](../case-studies/03-rate-limiter.md) designs one in full. Beyond rate limits: CAPTCHAs or proof-of-work after suspicious signals, checking passwords against breach corpora, device fingerprinting, and anomaly detection on sign-up and payment flows.

### OWASP top risks

The OWASP Top 10 (2021 edition) ranks the most critical web application risks. The top of the list is **Broken Access Control**, which includes the workout ID bug above (often called IDOR, insecure direct object reference). Others include cryptographic failures, injection (SQL, command, and cross-site scripting), insecure design, security misconfiguration, vulnerable components, authentication failures, integrity failures (unsigned updates, insecure deserialization), logging and monitoring failures, and server-side request forgery (SSRF). For APIs specifically, the OWASP API Security Top 10 puts broken object-level authorization first. The design lesson: **authorize every object access on the server, using the authenticated identity, not an ID the client supplied.**

## Worked example

The fitness app's login endpoint is under credential-stuffing attack.

**Assumptions:** the attacker has 2,000,000 leaked credential pairs, a botnet of 10,000 IP addresses, and 1.5% of pairs are valid on this site. Legitimate traffic is about 50 logins/s at peak.

**Step 1: no limits.** If the endpoint accepts 1,000 attempts/s, the attacker tests all 2,000,000 pairs in 2,000 s (about 33 minutes) and takes over 2,000,000 × 0.015 = 30,000 accounts.

**Step 2: per-IP limit.** Limit to 10 attempts per IP per minute. 10,000 IPs × 10 / 60 s ≈ 1,667 attempts/s: no protection at all, because the botnet is wide.

**Step 3: per-account limit.** Credential stuffing tries each account once or twice, so a per-account limit (5 failures per 15 minutes) barely slows it either. Per-account limits stop brute-forcing one account, not stuffing.

**Step 4: global and behavioural controls.** Legitimate failures run about 10% of 50/s, so 5 failures/s. Alert and add friction (CAPTCHA, proof-of-work) when global failures exceed 10× normal, 50/s. Require a challenge for logins from IPs or devices never seen for that account. Check each submitted password against a breached-password list at sign-up and login, and force a reset on match. With challenges cutting the attacker's effective rate to, say, 5 attempts/s, testing 2,000,000 pairs takes 400,000 s (about 4.6 days), giving the team time to respond.

**Step 5: remove the payoff.** MFA or passkeys mean a correct password alone is not enough. If 60% of users enable passkeys or MFA, compromised accounts fall from 30,000 to at most 12,000 even if the attack completes, and to far fewer with the rate controls above.

## Trade-offs and failure modes

| Choice | Strength | Weakness |
|---|---|---|
| Server-side sessions | Instant revocation, small cookie | Lookup per request, shared store needed |
| JWT access tokens | No lookup, works across services | Hard to revoke, easy to misconfigure |
| Short token lifetime | Limits stolen-token window | More refresh traffic |
| mTLS everywhere | Strong service identity | Certificate issuance and rotation to run |
| Storage-level encryption | Free, transparent | Useless against credential theft |
| Field-level encryption | Protects sensitive data in dumps | Harder querying and key management |

Failure modes:

- **Authorization in the UI only.** Hidden buttons are not access control; the API must check.
- **Confused deputy and SSRF.** A service that fetches user-supplied URLs can be pointed at internal metadata endpoints and leak cloud credentials.
- **Overlong token lifetimes.** A 30-day bearer token stolen from a log file.
- **Logging secrets.** Authorization headers and tokens written to logs.
- **Rate limiter fails open** under load, exactly when an attack is happening; or fails closed and locks out every user.

## Common mistakes

- Checking that the user is logged in but not that they own the object.
- Trusting the JWT `alg` header or skipping `aud` and `exp` validation.
- Using the implicit OAuth flow or skipping PKCE in mobile and single-page apps.
- Storing passwords with SHA-256 or reversible encryption.
- Secrets in environment files committed to the repository.
- Per-IP limits as the only defence against distributed attacks.
- Treating "encrypted at rest" as sufficient for highly sensitive fields.

## Try it

Threat-model the [intermediate notification platform project](../projects/intermediate-notification-platform/README.md). Draw its data flow (API, queue, workers, third-party email and push providers, database), mark each trust boundary, and fill a STRIDE table with at least one threat and mitigation per letter. Pay special attention to who may send a notification to whom and how provider API keys are stored.

Then decode a JWT by hand with Python: split the token on `.`, base64url-decode the first two parts (add `=` padding), and print the header and claims. Note that you could read everything without any key, which is why JWTs must not carry secrets.

## Knowledge check

1. A user can view another user's invoice by changing the ID in the URL. Which OWASP category is this, and what is the fix?

<details><summary>Answer</summary>

Broken access control (an insecure direct object reference, or broken object-level authorization in the API Top 10). The fix is a server-side authorization check on every request that the authenticated user is permitted to access that specific invoice, for example `WHERE id = ? AND tenant_id = ?` using the identity from the session, not from the request. Random IDs make guessing harder but are not a fix.
</details>

2. Why is PKCE needed in the authorization code flow for mobile and single-page apps?

<details><summary>Answer</summary>

These clients cannot keep a client secret, and the authorization code travels through redirects where other apps or scripts may intercept it. PKCE has the client create a random verifier and send only its hash at the start; the token endpoint requires the original verifier, so an intercepted code is useless to an attacker.
</details>

3. List four checks a service must perform when it accepts a JWT.

<details><summary>Answer</summary>

Verify the signature with the expected algorithm and key (never trust the header's `alg`, reject `none`); check `exp` (and `nbf`) for validity time; check `iss` is the trusted issuer; check `aud` names this service. Then apply authorization on the claims, such as scopes or roles.
</details>

4. What does storage-level encryption at rest protect against, and what does it not?

<details><summary>Answer</summary>

It protects against stolen or improperly disposed disks, snapshots and backups read outside the system. It does not protect against anyone who can query the database through its normal interface, such as an attacker with leaked application credentials or SQL injection, because the database decrypts transparently. Field-level encryption and least-privilege credentials address those.
</details>

5. A botnet of 50,000 IPs is credential stuffing your login. Why do per-IP limits of 5 per minute fail, and what works better?

<details><summary>Answer</summary>

50,000 × 5 / 60 s ≈ 4,167 attempts/s, still enough to test millions of credentials in hours. Better: global failure-rate detection with added friction (CAPTCHA, proof-of-work), challenges for unknown devices, breached-password checks, and MFA or passkeys so a correct password alone is not enough.
</details>

6. What is envelope encryption and why does it make key rotation practical?

<details><summary>Answer</summary>

Data is encrypted with per-object data keys, and those data keys are encrypted with a master key held in a KMS or HSM. Rotating the master key requires re-encrypting only the small data keys, not all the data, and the master key never leaves the KMS.
</details>

## Summary

- Threat-model with a data-flow diagram, trust boundaries and STRIDE, then put checks at every boundary.
- Authentication proves identity; authorization must run on the server for every object, every request.
- Sessions revoke instantly; JWTs avoid lookups but need short lifetimes, pinned algorithms and full claim validation.
- Use OAuth 2.0 authorization code with PKCE (plus OIDC for identity); TLS everywhere, mTLS between services, envelope encryption, slow password hashes.
- Keep secrets in a manager with short-lived credentials and least privilege, and layer rate limits, friction and MFA against abuse.

## Further reading

- [OWASP Top 10 (2021)](https://owasp.org/Top10/) and [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/) — the ranked risks with prevention guidance.
- [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/) — concise guidance on authentication, session management, password storage and authorization.
- [RFC 6749: The OAuth 2.0 Authorization Framework](https://www.rfc-editor.org/rfc/rfc6749), [RFC 7636: PKCE](https://www.rfc-editor.org/rfc/rfc7636) and [RFC 9700: OAuth 2.0 Security Best Current Practice](https://www.rfc-editor.org/rfc/rfc9700) — the protocol and how to deploy it safely.
- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html) — ID tokens, nonce and the identity layer.
- [RFC 8725: JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725) — algorithm pinning and claim validation.
- [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446) — the handshake and security properties of modern TLS.
- [NIST SP 800-63B: Digital Identity Guidelines, Authentication](https://pages.nist.gov/800-63-3/sp800-63b.html) — evidence-based password, MFA and throttling rules.
- Adam Shostack, *Threat Modeling: Designing for Security* (Wiley, 2014) — the practical guide to STRIDE and the four-question frame.

## Next

You have finished Stage B. Test yourself with [Checkpoint 02](../assessments/checkpoint-02.md), then continue with [Lesson 15: Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md). See abuse controls designed in full in the [rate limiter case study](../case-studies/03-rate-limiter.md).
