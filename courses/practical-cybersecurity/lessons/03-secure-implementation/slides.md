<!-- layout: title -->
# Secure implementation
## Make the safe path the easy path

**Practical Cybersecurity for Developers · Module 3**

- Passwords, secrets and dependencies
- HTTPS, response headers and file uploads

???
Secure implementation turns security decisions into normal engineering decisions. We will look at controls for common trust boundaries and how to test them in an authorised environment.

---

<!-- layout: statement -->
# Start with the trust boundaries

```mermaid
flowchart LR
  User[User and browser] -->|credentials and uploads| App[Application]
  App -->|verify password| Auth[Authentication store]
  App -->|read configuration| Config[Runtime configuration]
  Build[Build and dependency process] -->|reviewed packages| App
  App -->|isolated files| Files[File storage]
  App -->|response| Browser[Browser]


**At each boundary ask:** What is trusted? What is checked? What happens when a check fails?

**Sequence:** Reduce exposure → validate → constrain → observe

???
Data crosses boundaries from users, browsers, networks, build systems and packages. Reduce exposure, validate inputs, constrain possible damage, and observe failures without logging sensitive values.
```

---

<!-- layout: statement -->
# Passwords: store a verifier, not a secret

- Use a maintained, adaptive password-hashing library; OWASP recommends **Argon2id** for new systems where available.
- Store the encoded salted hash and its verification parameters—not plaintext or reversible ciphertext.
- Verify with the library’s verification function; salts mean equal passwords need not produce identical hashes.
- Tune resource cost for your service; consider rehashing when policy changes.
- Add rate limits and generic sign-in errors; consider MFA where risk warrants it.

???
A fast general-purpose hash such as SHA-256 makes offline guessing cheap if password records are exposed. Password hashing protects stored verifiers, but it does not protect a password entered on a compromised device or sent over an untrusted connection.

---

<!-- layout: statement -->
# Secrets and dependencies have lifecycles

| Area | Safer implementation | Remember |
|---|---|---|
| Secrets | Use a managed store or protected runtime configuration | Scope access; separate environments; plan rotation and revocation |
| Exposure | Keep credentials out of code, images, screenshots and logs | Deleting a committed secret does not erase repository history or copies |
| Dependencies | Keep and review a lockfile; remove unused packages | Audit findings inform review; they do not prove safety |

**If a secret is exposed:** revoke or rotate it, check relevant access records, and find how it entered the system.

???
Secrets need to be created, delivered, used, rotated and revoked deliberately. Dependencies also need maintenance: review package changes and audit results as part of a broader process, not as a guarantee.

---

<!-- layout: statement -->
# HTTPS and browser-facing policy

- **HTTPS/TLS** protects confidentiality and integrity in transit and authenticates the server according to certificate validation.
- It does not fix insecure application logic or protect data after the application receives it.
- Consider **CSP**, `X-Content-Type-Options`, CSP `frame-ancestors`, and **HSTS**.
- Test a tailored CSP—report-only mode can help before enforcement.
- Set session-cookie attributes deliberately: `Secure`, `HttpOnly`, and `SameSite`.

???
Confirm that production traffic, redirects, proxy settings and cookie configuration agree about secure requests. Enable HSTS only after checking HTTPS deployment and subdomain requirements; it is not a substitute for serving HTTPS correctly.

---

<!-- layout: statement -->
# Treat every upload as untrusted

1. **Limit:** enforce request and file-size limits on the server.
2. **Inspect:** allowlist expected formats and parse content with a maintained library.
3. **Isolate:** generate an opaque storage name; keep files outside the web root and prevent execution.
4. **Serve deliberately:** check access, choose a content type and download policy, and plan cleanup.

A filename, extension, browser content type, and claimed size are client-controlled. A signature check can reject obvious mismatches, but does not prove a complete, valid file.

???
For image workflows, decode with a suitable library and consider re-encoding to a controlled format. Account for parser resource use, quotas, interrupted requests and access control for private files.

---

<!-- layout: statement -->
# Worked example: verify a password

In an isolated lab environment, install the library:

```bash
python -m pip install argon2-cffi


Then run this Python snippet:

python
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

hasher = PasswordHasher()
stored_hash = hasher.hash('lab-only example password')
print(hasher.verify(stored_hash, 'lab-only example password'))

try:
    hasher.verify(stored_hash, 'wrong password')
except VerifyMismatchError:
    print('wrong password rejected')


This demonstrates password verification, not a complete authentication endpoint.

???
The library creates an encoded salted hash and verifies a candidate against it. In a real project, record and review the dependency through the normal dependency and lockfile workflow.
```

---

<!-- layout: statement -->
# Choose controls with their trade-offs in mind

| Control | Benefit | Trade-off or failure mode |
|---|---|---|
| Slow password hashing | Raises the cost of offline guessing | Excessive cost can strain sign-in capacity; tune and monitor |
| Managed secrets | Reduces accidental exposure in code | Access and rotation still need ownership |
| CSP | Restricts browser resource execution | Too broad may be weak; too strict may break features |
| Upload allowlist and parser | Rejects many unexpected files | Parsers also need limits and updates |
| Dependency audit | Surfaces known advisories | Does not find every flaw or prove a package trustworthy |

???
Security decisions balance usability, compatibility and operating cost. Record the reason for a control, its assumptions and how you will revisit it.

---

<!-- layout: statement -->
# Mistakes to avoid · practice to do

**Avoid:** fast hashes for passwords · assuming deleted secrets are safe · trusting extensions or browser content types · storing uploads in the public web root · copying untested header policies · treating audits as a complete review · logging credentials or file contents.

**Practise in your own local or authorised staging environment:**
- Test correct and incorrect password verification.
- Test valid, mismatched, truncated and oversized uploads.
- Inspect your response headers and review a dependency audit finding.
- Use a deliberately fake lab token to practise documenting exposure and remediation.

???
Test normal and failure paths without sending test files or credentials to systems you do not own. Document decisions and limits so another developer can maintain the controls.

---

<!-- layout: recap -->
# Make security part of the implementation

- Store passwords with a maintained password-hashing library.
- Keep secrets out of code; plan rotation and revocation.
- Review dependencies and use HTTPS with application-appropriate headers.
- Constrain, parse, isolate and deliberately serve uploaded files.
- Test failure paths and document assumptions in an authorised environment.

???
Secure implementation is a chain of decisions at trust boundaries, not a single library or checklist. Make unsafe states harder to reach, and keep the remaining assumptions visible and testable.
