---
theme: default
title: "Security fundamentals"
info: "StackShade · System Design · Lesson 14"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/14-security-fundamentals.md
---

# Security fundamentals

Lesson 14 · Building blocks

The right check at every boundary

<!-- Say: Security in system design is mostly about putting the right check at the right boundary, every time. Today: threat modeling, authN and authZ, tokens, OAuth, TLS, encryption, secrets and rate limiting. -->

---

# One year, four incidents

- `/workouts/1043` → `1044` shows a stranger's GPS trace
- 2 M leaked passwords → 30,000 accounts taken
- DB password in a public gist
- JWT library accepts `"alg": "none"`

<!-- Say: None of these need advanced skill. They are design gaps: a missing ownership check, no login limits, secrets in code, and trusting the token to say how it was signed. -->

---

# Mental model: the office building

<v-clicks>

- Front desk checks ID → **authentication**
- Door readers → **authorization**
- Key cabinet → **secrets management**
- Guard watching someone try 500 doors → **rate limiting**
- Badges expire; leavers revoked now

</v-clicks>

<!-- Say: Keep the two words apart. Authentication says who you are. Authorization says what you may do, and it has to be decided at every door. -->

---

# STRIDE

| Threat | Example | Mitigation |
|---|---|---|
| Spoofing | Credential stuffing | MFA, limits |
| Tampering | Edited JWT claim | Pinned signature check |
| Repudiation | "I didn't delete it" | Audit log |
| Info disclosure | Other user's workout | Object-level authZ |
| DoS | Flood exports | Quotas, timeouts |
| Elevation | User calls admin API | Deny by default |

<!-- Say: Walk every element and every boundary of your data-flow diagram through these six letters. -->

---

# Trust boundaries

```mermaid
flowchart LR
  B[Browser] -- HTTPS --> E[CDN + WAF + limiter]
  E --> LB[LB, TLS]
  LB --> API
  API -- mTLS --> DB[(DB)]
  API -.-> V[Secrets manager]
```

Every crossing: authenticate, authorize, validate, log

<!-- Say: Draw the boundaries first. Each arrow that crosses one is where an attacker can inject, impersonate or flood. -->

---

# Sessions vs JWT

| | Session cookie | JWT |
|---|---|---|
| Lookup | Per request | None |
| Revocation | Instant | Wait for `exp` |
| Fits | Browser apps | Service to service |

Cookies: `Secure; HttpOnly; SameSite=Lax`

<!-- Say: A common hybrid is a session cookie for the browser and short-lived JWTs between internal services. -->

---

# JWT pitfalls

<v-clicks>

- Pin the algorithm; reject `none`
- Check `exp`, `iss`, `aud`
- Signed is not encrypted: anyone can read it
- Access tokens 5-15 min + revocable refresh token

</v-clicks>

<!-- Say: RFC 8725 lists these. The alg none bug happens when the library lets the token choose how it is verified. -->

---

# OAuth 2.0 + PKCE

```mermaid
sequenceDiagram
  participant C as Client
  participant AS as Auth server
  C->>AS: /authorize + SHA256(verifier)
  AS-->>C: code (via redirect)
  C->>AS: /token code + verifier
  AS-->>C: access token (+ ID token)
```

<!-- Say: The client keeps a random verifier and sends only its hash. An attacker who steals the code from the redirect cannot redeem it without the verifier. Implicit flow is deprecated. -->

---

# OIDC and scopes

- OAuth = delegated **authorization**
- OIDC adds an **ID token**: who the user is
- `state` / `nonce` stop CSRF and replay
- Exact redirect URI matching
- Machine-to-machine: client credentials

<!-- Say: Sign in with Google is OpenID Connect. OAuth on its own tells you what a client may access, not who the user is. -->

---

# TLS and mTLS

- TLS 1.2+ only, HSTS, automated renewal (ACME)
- **mTLS**: both sides present certificates
- Short-lived workload certificates via mesh / SPIFFE

<!-- Say: Expired certificates still cause outages, so automate renewal. Inside the network, mTLS means a compromised box cannot just call the payments service. -->

---

# Encryption at rest

- Storage-level: stops stolen disks and backups
- Not stolen credentials or SQL injection
- Field-level for national IDs, payment data
- **Envelope encryption**: data keys wrapped by KMS key
- Passwords: Argon2id / scrypt / bcrypt, never SHA-256

<!-- Say: The database decrypts transparently for anyone who can log in, so at-rest encryption is necessary but not enough for the most sensitive fields. -->

---

# Secrets management

- Never in code, images or client apps
- Secrets manager + workload identity
- Short-lived dynamic credentials
- Least privilege, rotation runbook

<!-- Say: The gist leak is fixed by never having a long-lived password to paste in the first place. -->

---

# Rate limiting

**Token bucket**: capacity B, refill r/s

- Key by what the attacker must spend: account, IP, API key
- `429` + `Retry-After`
- Shared counter for distributed limits

<!-- Say: The rate limiter case study builds one end to end. The hard part is choosing the key. -->

---

# Credential stuffing math

- 2 M pairs · 1.5% valid → 30,000 accounts
- 10,000 IPs × 10/min ≈ **1,667 attempts/s**: per-IP fails
- Challenges → 5/s → **4.6 days** to finish
- 60% MFA → at most 12,000 even then

<!-- Say: Wide botnets defeat per-IP limits. Global failure detection, friction, breached-password checks and MFA work together. -->

---

# OWASP top risks

1. **Broken access control** (IDOR)
2. Cryptographic failures
3. Injection
4. Insecure design … SSRF

Authorize every object, on the server, from the session identity

<!-- Say: Broken access control tops both the web and API lists. Hidden buttons are not access control. -->

---

# Recap

- STRIDE on a data-flow diagram
- AuthN ≠ authZ; check ownership every request
- PKCE, pinned JWTs, short lifetimes
- TLS, mTLS, envelope encryption, secrets manager
- Layered abuse controls

<!-- Say: That completes Stage B. You now have the building blocks; next we see how they fail. -->

---

# Next

**Checkpoint 02**, then **Lesson 15: Partial failure, timeouts and retries**

<!-- Say: Take the checkpoint to consolidate Stage B. Then Stage C begins with partial failure: what happens when calls between these building blocks are slow or lost. -->
