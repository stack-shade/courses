---
title: "Registries and image security"
subtitle: "Module 4: Containers"
---

<!-- layout: title -->
# Registries and image security
Know exactly what you run, who built it, and what it can do.

???
In this lesson we follow an image from CI to production. We will name images by digest, scan them for known vulnerabilities, sign and verify them, and shrink what an attacker could use if something still gets through.

---

<!-- layout: bullets -->
# Three ways the wrong bytes run
- A tag moves and servers silently differ
- A stolen push token replaces `shop/api:1.4.2`
- A base image ships dozens of known CVEs
- Each needs a different control

???
Tags can change under you, a stolen credential can replace an image, and full distribution bases come with many packages that scanners flag. Digests, signatures, scanning and a minimal runtime each address one of these.

---

<!-- layout: diagram -->
# The supply chain
```mermaid
flowchart LR
    B["CI build"] --> S["Scan and SBOM"]
    S --> G["Sign digest"]
    G --> R["Registry"]
    R --> V["Verify"]
    V --> X["Run least privilege"]
```
Every control after the build refers to the digest.

???
A scan result, a signature and a deploy approval only mean something if they all describe the same bytes. That is why the digest, not the tag, is the thread through the whole chain.

---

<!-- layout: compare -->
# Tag versus digest
## Tag `:1.4.2`
- A movable pointer to a manifest
- Anyone with push rights can move it
- For humans and release names
## Digest `@sha256:...`
- Hash of the manifest's bytes
- Different bytes, different digest
- For deploys, scans and signatures

???
A tag is a name the registry maps to a manifest, and it can be repointed. A digest is a content address. Because the manifest lists every layer by digest, pinning it pins every byte of the image.

---

<!-- layout: anim -->
# Tags move; pins do not

```anim
{
  "type": "table",
  "title": "postgres:16 versus your pin",
  "columns": ["Day", "Event", "Tag points to", "Your pin"],
  "frames": [
    { "rows": [["1", "Pin the image", "aa11", "aa11"]], "caption": "On day 1 they match." },
    { "rows": [["1", "Pin the image", "aa11", "aa11"], ["20", "Patch release", "bb22", "aa11"]], "highlight": [[1, 2]], "caption": "A patch release moves the tag; the pin holds." },
    { "rows": [["1", "Pin the image", "aa11", "aa11"], ["20", "Patch release", "bb22", "aa11"], ["35", "Bad push", "cc33", "aa11"]], "highlight": [[2, 2]], "caption": "A malicious push moves it again." },
    { "rows": [["1", "Pin the image", "aa11", "aa11"], ["20", "Patch release", "bb22", "aa11"], ["35", "Bad push", "cc33", "aa11"], ["36", "Reviewed bump", "cc33", "bb22"]], "highlight": [[3, 3]], "caption": "You bump the pin on purpose, to the reviewed release." }
  ]
}
```

Pins change only when you change them.

???
On day one the tag and the pin agree. A patch release moves the tag, and a malicious push moves it again, but the pin still names the original bytes. Then you bump the pin deliberately, after review. The cost is that you must keep bumping pins, so automate the pull requests.

---

<!-- layout: code -->
# Find and use a digest
```bash
docker buildx imagetools inspect postgres:16
# Digest: sha256:<index digest>

# in compose.yaml
#   image: postgres:16@sha256:<index digest>
```

???
Image tools inspect prints the digest of the multi-platform index. Pin that index digest, so each architecture still gets its own manifest. When a reference has both a tag and a digest, Docker uses the digest; the tag is a hint for humans.

---

<!-- layout: section -->
# Scanning
Find known vulnerabilities, then rebuild.

???
Next we look inside the image. Scanners list the packages and match them against databases of known vulnerabilities.

---

<!-- layout: code -->
# A scan gate in CI
```bash
# Trivy: fail on fixable HIGH or CRITICAL findings
trivy image --severity HIGH,CRITICAL --ignore-unfixed \
  --exit-code 1 ghcr.io/example/shop-api:1.4.2

# Grype: the same idea
grype ghcr.io/example/shop-api:1.4.2 --fail-on high
```

???
Trivy and Grype are open-source examples. Gate on findings you can actually fix, at high and critical severity, so the gate stays meaningful. Keep an SBOM per digest as well, so you can ask which running images contain a given library.

---

<!-- layout: diagram -->
# Triage a finding
```mermaid
flowchart TD
    F["Finding"] --> Q{"Fix available?"}
    Q -->|"no"| T["Track with review date"]
    Q -->|"yes"| B{"In base image?"}
    B -->|"yes"| P["Rebuild on patched base"]
    B -->|"no"| D["Bump the dependency"]
```
Every fix ends in a rebuild and a new digest.

???
If there is no fix, track it with a review date and consider reachability. If the fix is in the base image, rebuild with the patched base. Otherwise bump the dependency. You never patch a running container; you replace the image.

---

<!-- layout: section -->
# Signing
Prove who built the bytes.

???
A digest proves which bytes you have. It does not prove who made them. An attacker with push rights can publish an image with its own perfectly valid digest.

---

<!-- layout: anim -->
# Keyless signing with Sigstore

```anim
{
  "type": "sequence",
  "title": "cosign in a CI job",
  "participants": ["CI job", "OIDC provider", "Fulcio", "Rekor", "Registry"],
  "messages": [
    { "from": "CI job", "to": "OIDC provider", "label": "identity token", "caption": "CI gets a token naming its workflow." },
    { "from": "CI job", "to": "Fulcio", "label": "token + ephemeral key", "caption": "cosign sends a throwaway public key and the token." },
    { "from": "Fulcio", "to": "CI job", "label": "short-lived certificate", "caption": "Fulcio binds the key to the workflow identity." },
    { "from": "CI job", "to": "Rekor", "label": "log signature", "caption": "The signing event goes into the transparency log." },
    { "from": "CI job", "to": "Registry", "label": "signature by digest", "caption": "The signature is stored next to the image." }
  ]
}
```

No private key outlives the job.

???
The CI job gets an identity token from its OIDC provider. Cosign creates a throwaway key pair, and Fulcio issues a short-lived certificate tying that key to the workflow identity. The signature is logged in Rekor and stored in the registry next to the image. The private key is then discarded.

---

<!-- layout: code -->
# Sign and verify the digest
```bash
cosign sign --yes ghcr.io/example/shop-api@sha256:9f2c...

cosign verify ghcr.io/example/shop-api@sha256:9f2c... \
  --certificate-identity "https://github.com/example/shop/.github/workflows/release.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
```

???
Always sign and verify the digest, never a tag. The verify step must pin the expected workflow identity and issuer, because anyone can obtain a valid Sigstore signature for their own identity. Put this check in the deploy script or an admission controller.

---

<!-- layout: bullets -->
# Shrink the runtime
- Small base and a **non-root** `USER`
- `--cap-drop ALL`, add back only what is needed
- `--security-opt no-new-privileges:true`
- `--read-only` with `--tmpfs /tmp`
- Never `--privileged`, never mount the Docker socket

???
These controls limit what an attacker can do after an exploit. A non-root user with no capabilities and a read-only filesystem has very little to work with. The Docker socket is equivalent to root on the host, so it never belongs in an app container.

---

<!-- layout: numbers -->
# Worked example: a CVE response
- **2 → 0** critical findings after a slim, patched base
- **138 → 31** total findings (illustrative)
- **1** signed digest verified before deploy

???
The nightly scan flagged the running digest. We rebuilt on a pinned, patched slim base, re-scanned, signed the new digest in CI, verified it in the deploy script, and hardened the runtime. These counts are illustrative, but the shape of the improvement is typical.

---

<!-- layout: quiz -->
# Why sign images if digests are already hashes?
- Digests can collide often
- A digest proves which bytes, not who built them (correct)
- Signatures make images smaller
- Registries reject unsigned images by default

???
Anyone with push access can publish their own image with a valid digest. A signature from your CI identity, verified at deploy, proves the bytes came from your build. Registries do not reject unsigned images by default; you enforce it.

---

<!-- layout: recap -->
# Recap
- Tags move; **digests** name exact bytes
- Pin digests and **automate** bumps
- **Scan** in CI and on a schedule; fix by rebuilding
- **Sign** digests in CI; verify identity and issuer
- Run small, non-root, read-only, capabilities dropped

???
That completes the containers module. Next module we automate all of this with continuous integration, delivery and infrastructure as code.
