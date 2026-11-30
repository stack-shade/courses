---
title: "Registries and image security"
slug: "20-registries-and-image-security"
number: 20
module: "containers"
summary: "How registries store images, why digests beat tags, and how to scan, sign, verify and shrink what you ship."
objectives:
  - "Pin images by digest and explain how tags and digests differ"
  - "Scan images, triage findings and fix them by rebuilding"
  - "Publish and sign images, verify signatures before deploy, and reduce the runtime attack surface"
prerequisites: ["16-how-containers-work", "17-writing-dockerfiles"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "OCI Distribution Specification"
    url: "https://github.com/opencontainers/distribution-spec"
  - title: "OCI Image Format Specification"
    url: "https://github.com/opencontainers/image-spec"
  - title: "Sigstore documentation"
    url: "https://docs.sigstore.dev/"
  - title: "Docker docs: Image digests (docker image pull)"
    url: "https://docs.docker.com/reference/cli/docker/image/pull/"
  - title: "Trivy documentation"
    url: "https://trivy.dev/"
  - title: "Docker docs: Docker Engine security"
    url: "https://docs.docker.com/engine/security/"
---

## Why this matters

Your Compose file says `image: postgres:16`. On Monday a server pulls it and gets one set of bytes. Three weeks later a new server pulls the same tag and gets different bytes, because the maintainers published a patch release and moved the tag. Usually that is what you want. Sometimes it is not: the two servers now run different builds, a bug appears on only one of them, and nothing in your Git history explains why.

Now make it worse. An attacker steals a token that can push to your registry and pushes a modified `shop/api:1.4.2` with a cryptocurrency miner added. Every server that pulls that tag runs it. Nothing about the tag tells you the bytes changed.

Then there is what is inside the image. A typical image built on a full Linux distribution contains hundreds of packages, and vulnerability scanners regularly report dozens of known vulnerabilities (CVEs) in such images. Most are in packages your app never uses, but you cannot tell which without looking.

This lesson gives you four tools: **digests** to name exact bytes, **scanners** to find known vulnerabilities, **signatures** to prove who built an image, and a **minimal runtime** to limit the damage when something still goes wrong.

## Mental model

Think of an image's life as a supply chain. Each arrow is a place where the wrong bytes can slip in, and each control checks one arrow.

```mermaid
flowchart LR
    SRC["Source and lockfiles"] --> BUILD["CI build"]
    BUILD --> SCAN["Scan and SBOM"]
    SCAN --> SIGN["Sign the digest"]
    SIGN --> REG["Registry"]
    REG --> VERIFY["Verify signature and policy"]
    VERIFY --> RUN["Run with least privilege"]
```

Notice that every control after the build refers to the image by **digest**, not by tag. A scan result, a signature and a deploy approval only mean something if they all talk about the same bytes. Digests are the thread that ties the chain together.

## Registries, tags and digests

### How a registry stores images

A **registry** is an HTTP service that stores images. The OCI Distribution Specification defines its API, which registries such as Docker Hub, GitHub Container Registry, cloud provider registries and the self-hosted Harbor implement. Images are organised into **repositories** (for example `shop/api`), and each repository holds two kinds of object:

- **Blobs**: layers and configs, stored and fetched by digest.
- **Manifests**: the JSON documents from lesson 16 that list a config and layers by digest. A manifest can be fetched by digest or by tag.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Registry
    C->>R: GET /v2/shop/api/manifests/1.4.2
    R-->>C: manifest, digest sha256:9f2c...
    C->>R: GET /v2/shop/api/blobs/sha256:(config)
    C->>R: GET /v2/shop/api/blobs/sha256:(each missing layer)
    R-->>C: layer bytes, verified against their digests
```

Notice that only the first request uses the tag. Everything after it uses digests, and the client checks every downloaded blob against its digest. A push works in reverse: upload missing blobs, then `PUT` the manifest under a tag.

### Tags are pointers; digests are names

An image reference has this shape:

```text
[registry/]repository[:tag][@digest]
docker.io/library/postgres:16
ghcr.io/example/shop-api:1.4.2@sha256:9f2c...e41b
```

If you leave out the registry, Docker assumes `docker.io`; if you leave out both tag and digest, it assumes the tag `latest`. The two parts at the end behave very differently:

| Property | Tag (`:1.4.2`) | Digest (`@sha256:9f2c...`) |
|---|---|---|
| What it is | A name the registry maps to a manifest | The SHA-256 hash of the manifest's bytes |
| Can it change? | Yes: anyone with push rights can move it | No: different bytes give a different digest |
| Human-friendly? | Yes | No |
| Good for | Discovery, humans, release names | Deploys, scans, signatures, audits |

A digest is a content address. Because the manifest lists every layer by its own digest, pinning the manifest digest pins every byte of the image.

```anim
{
  "type": "table",
  "title": "What a tag and a digest point to over time",
  "columns": ["Day", "Event", "postgres:16 points to", "Your pinned digest"],
  "frames": [
    { "rows": [["1", "You pin the image", "sha256:aa11...", "sha256:aa11..."]], "caption": "On day 1 the tag and your pin name the same manifest." },
    { "rows": [["1", "You pin the image", "sha256:aa11...", "sha256:aa11..."], ["20", "Patch release pushed", "sha256:bb22...", "sha256:aa11..."]], "highlight": [[1, 2]], "caption": "A patch release moves the tag; your pinned digest still names the old bytes." },
    { "rows": [["1", "You pin the image", "sha256:aa11...", "sha256:aa11..."], ["20", "Patch release pushed", "sha256:bb22...", "sha256:aa11..."], ["35", "Bad push to the tag", "sha256:cc33...", "sha256:aa11..."]], "highlight": [[2, 2]], "caption": "A malicious push moves the tag again; anything pulling the tag gets it." },
    { "rows": [["1", "You pin the image", "sha256:aa11...", "sha256:aa11..."], ["20", "Patch release pushed", "sha256:bb22...", "sha256:aa11..."], ["35", "Bad push to the tag", "sha256:cc33...", "sha256:aa11..."], ["36", "You review and bump the pin", "sha256:cc33...", "sha256:bb22..."]], "highlight": [[3, 3]], "caption": "You update the pin on purpose, to the reviewed patch release." }
  ]
}
```

Notice that the pin changes only when you change it. That is both the benefit and the cost: you are protected from surprise changes, but you also stop receiving security fixes until you bump the pin. Pair digest pins with an automated dependency update tool that opens a pull request when the tag moves, so updates are reviewed rather than silent.

To find a digest:

```bash
docker buildx imagetools inspect postgres:16      # prints the index digest
docker pull postgres:16
docker image inspect --format '{{index .RepoDigests 0}}' postgres:16
```

Then reference it as `postgres:16@sha256:<digest>`. When both a tag and a digest are present, Docker resolves the digest; the tag is kept only as a hint for humans.

For multi-platform images, the tag points to an **image index** that lists one manifest per platform. Pin the index digest so `amd64` and `arm64` hosts each still get their own manifest from the same pinned index.

### Registry hygiene

- **Never deploy `latest`.** It is just a tag that moves on every push.
- **Treat release tags as immutable.** Some registries can enforce tag immutability per repository; turn it on for release repositories.
- **Limit who can push.** CI should push with short-lived credentials, for example tokens issued through OIDC federation, not a long-lived password stored in a variable. Humans rarely need push rights to release repositories.
- **Keep a retention policy.** Delete untagged manifests and old development tags, but keep everything a running deployment or a rollback might need.

## Scanning images

A **vulnerability scanner** lists the software in an image and matches each package and version against databases of known vulnerabilities. Open-source examples include Trivy and Grype. They read the OS package database (dpkg, apk, rpm) and language lockfiles or installed package metadata (pip, npm, Go modules and so on).

```bash
# Trivy: fail the CI job if any fixable HIGH or CRITICAL finding exists
trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 \
  ghcr.io/example/shop-api:1.4.2

# Grype: the same idea
grype ghcr.io/example/shop-api:1.4.2 --fail-on high
```

The list of packages is useful on its own. A **software bill of materials (SBOM)** records it in a standard format such as SPDX or CycloneDX. Tools such as Syft generate one, and BuildKit can attach one to the image at build time. With an SBOM stored per digest, the question "which of our running images contain library X version Y?" becomes a query instead of a scramble.

### Triage, then fix by rebuilding

A raw scan of a full-distribution image might report (illustrative) 140 findings: 3 critical, 11 high, the rest medium and low. Do not try to patch packages inside a running container. Work through them in order:

1. **Is a fix available?** Many findings have no fixed version yet. Track them, but they cannot block a release forever. `--ignore-unfixed` in Trivy hides them from the gate.
2. **Where does the package come from?** If it is in the base image, the fix is usually to rebuild with `--pull` to get the patched base, or bump the pinned base digest.
3. **Is it reachable?** A vulnerable `curl` in an image whose app never runs `curl` is lower risk than a vulnerable TLS library the app links. Record decisions with a reason and an expiry, for example in the scanner's ignore file or a VEX document, so they are reviewed again.
4. **Can you remove it?** The best fix for a package you do not use is not shipping it. A slim or distroless base often removes most findings at once.

```mermaid
flowchart TD
    F["Finding"] --> Q1{"Fix available?"}
    Q1 -->|"no"| T["Track, set review date"]
    Q1 -->|"yes"| Q2{"From base image?"}
    Q2 -->|"yes"| B["Rebuild with patched base"]
    Q2 -->|"no"| D["Bump the dependency"]
    B --> R["Re-scan the new digest"]
    D --> R
```

Notice that every path that fixes something ends in a rebuild and a new digest. Images are immutable; you never patch one, you replace it.

Scan twice: in CI before pushing, and on a schedule against images already deployed, because new CVEs are published against old software every day. An image that was clean at release can have critical findings a month later without any change to its bytes.

## Signing and verifying images

A digest proves *which* bytes you have. It does not prove *who* produced them. If an attacker can push to your registry, they can push their own image with its own valid digest. **Signing** closes that gap: the build system signs the digest, and deploys refuse images without a valid signature from an expected identity.

### Sigstore and keyless signing

**Sigstore** is an open-source project for signing software artifacts, and **cosign** is its tool for container images. You can sign with a key pair you manage (`cosign generate-key-pair`, then `cosign sign --key cosign.key`). Sigstore's main mode is **keyless** signing, which removes the long-lived private key:

- **Fulcio** is a certificate authority. It issues a short-lived signing certificate bound to an identity that an OpenID Connect (OIDC) provider vouches for, such as a CI workflow's identity.
- **Rekor** is a public, append-only transparency log. Each signing event is recorded there, so signatures can be audited, and a signature made with a short-lived certificate can still be checked after it expires.
- The signature itself is stored in the registry next to the image, referencing the image's digest.

```anim
{
  "type": "sequence",
  "title": "Keyless signing in a CI job",
  "participants": ["CI job", "OIDC provider", "Fulcio", "Rekor", "Registry"],
  "messages": [
    { "from": "CI job", "to": "Registry", "label": "push image, get digest", "caption": "CI pushes the image and records its digest." },
    { "from": "CI job", "to": "OIDC provider", "label": "request identity token", "caption": "CI asks its OIDC provider for a token naming this workflow." },
    { "from": "CI job", "to": "Fulcio", "label": "token + ephemeral public key", "caption": "cosign makes a throwaway key pair and sends the public key with the token." },
    { "from": "Fulcio", "to": "CI job", "label": "short-lived certificate", "caption": "Fulcio issues a certificate binding the key to the workflow identity." },
    { "from": "CI job", "to": "Rekor", "label": "record signature", "caption": "The signature over the digest is recorded in the transparency log." },
    { "from": "CI job", "to": "Registry", "label": "store signature by digest", "caption": "The signature is stored next to the image; the private key is discarded." }
  ]
}
```

Notice that no private key outlives the job. What makes the signature trustworthy is the identity in the certificate plus the public log entry.

In a CI job the commands are short:

```bash
cosign sign --yes ghcr.io/example/shop-api@sha256:9f2c...e41b

cosign verify ghcr.io/example/shop-api@sha256:9f2c...e41b \
  --certificate-identity "https://github.com/example/shop/.github/workflows/release.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
```

The verification is only as strong as its identity check. "Signed by anyone through Sigstore" proves almost nothing, since anyone can get a certificate for their own identity. Verify the exact workflow and issuer you expect. Sign the digest, never a tag, so the signature cannot be moved to other bytes.

### Enforcing verification

A signature nobody checks changes nothing. Put the check where images enter production:

- In a deploy script, run `cosign verify` on the digest and stop on failure.
- In Kubernetes, an admission controller (for example Sigstore's policy controller or Kyverno) can reject pods whose images lack a valid signature from your CI identity.

The same tooling can attach and verify **attestations**: signed statements about an image, such as its SBOM or its build provenance (which source commit and workflow produced it). The SLSA framework describes levels of build provenance if you want to go further.

## Shrinking the attack surface

Scanning and signing reduce the chance of running bad code. A minimal runtime limits what bad code can do once it runs. Apply these at build time and at run time:

| Control | How | What it removes |
|---|---|---|
| Small base | Slim, distroless or scratch base (lesson 17) | Shells, package managers and most scanner findings |
| Non-root user | `USER 10001` in the image, or `--user` | Root privileges inside the container |
| Drop capabilities | `--cap-drop ALL`, then add back only what is needed | Kernel privileges such as changing file ownership or raw network access |
| No privilege escalation | `--security-opt no-new-privileges:true` | setuid binaries gaining privileges |
| Read-only root filesystem | `--read-only` with `--tmpfs /tmp` | Attackers writing tools or changing app code |
| Resource limits | `--memory`, `--pids-limit` (lesson 16) | Resource exhaustion of the host |
| Never `--privileged` | Do not use it for app containers | Nearly all isolation at once |

> [!WARNING]
> Never mount `/var/run/docker.sock` into an application container. Access to the Docker API socket is equivalent to root on the host, because it can start a privileged container that mounts the host's filesystem.

## Worked example

On Tuesday, the nightly scan of deployed images flags the shop API. Assumptions (illustrative): the image `shop-api:1.4.2` is built on `python:3.12` (full), and the report shows 138 findings: 2 critical and 9 high, of which 1 critical and 6 high have fixes. One critical is in the base image's OpenSSL package; the other is in `curl`, which the app never calls.

**Step 1: identify exactly what is running.** Your deploy records, or `docker image inspect --format '{{index .RepoDigests 0}}'` on the server, show the digest `sha256:9f2c...`. You scan that digest, not the tag, because the tag may have moved since deploy.

**Step 2: triage.** The OpenSSL finding is fixable and in a library the app uses for TLS: fix now. The `curl` finding is fixable but the binary is unused: it will disappear when you change base. The unfixed findings get tracked with a review date.

**Step 3: rebuild on a smaller, patched base.** Switch the runtime stage to `python:3.12-slim` pinned at its current digest (which includes the patched OpenSSL), keep the multi-stage build from lesson 17, and rebuild. The re-scan shows (illustrative) 31 findings, 0 critical, 1 high with a fix that is not yet released. The gate (`--ignore-unfixed --severity HIGH,CRITICAL --exit-code 1`) passes.

**Step 4: sign and record.** CI pushes `shop-api:1.4.3`, gets digest `sha256:4b7e...`, signs that digest keylessly, and attaches the SBOM as an attestation.

**Step 5: deploy by digest with verification.** The deploy script runs `cosign verify` against the digest with the expected workflow identity and issuer, then sets `image: ghcr.io/example/shop-api:1.4.3@sha256:4b7e...` and runs `docker compose -f compose.yaml up -d`.

**Step 6: harden the runtime.** In the Compose file, the API service gains `read_only: true`, `tmpfs: [/tmp]`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]` and `user: "10001"`. A quick smoke test confirms the app does not try to write outside `/tmp`.

**Result:** the deployed image went from 2 critical findings to none, its exact bytes are pinned and verified, and even an exploit in the app now runs as UID 10001 with no capabilities and no writable code.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Deploy by tag | Simple; picks up fixes automatically | Silent changes; no audit trail of exact bytes | Local development only |
| Deploy by digest | Exact, auditable, rollback-safe | Must bump pins deliberately | All shared environments |
| Scan gate in CI | Stops known-bad images before release | Noise; unfixed findings can block releases | Every image you build |
| Scheduled re-scans | Catches new CVEs in old images | Alert fatigue without triage rules | Anything still running |
| Keyless signing | No long-lived key to leak; public audit log | Depends on OIDC identity setup and Sigstore services | CI systems with OIDC |
| Key-based signing | Works offline and air-gapped | You must protect and rotate the key | Air-gapped or regulated setups |
| Minimal runtime (distroless, read-only) | Far fewer findings; less for an attacker to use | Harder to debug inside the container | Production services |

Failure modes to plan for:

- **Pinned and forgotten.** Digest pins without an update process freeze known vulnerabilities in place. Automate update pull requests.
- **Gate fatigue.** A gate that fails on every unfixable low finding gets disabled. Gate on fixable high and critical findings, and review exceptions on a schedule.
- **Weak verification.** Checking only "has a signature" accepts an attacker's own signature. Check the identity and issuer.
- **Signing the tag.** A signature over a tag can be redirected to other bytes. Always sign and verify digests.
- **Credentials that can push anything.** A leaked long-lived CI token lets an attacker push. Use short-lived, narrowly scoped tokens.

## Common mistakes

- **Deploying `:latest`:** you cannot tell what is running or roll back reliably. Deploy versioned tags pinned to digests.
- **Patching inside a running container:** the fix vanishes on the next restart and the image still fails scans. Rebuild the image and redeploy.
- **Treating the scan count as the risk:** 140 findings in unused packages may matter less than one in your TLS library. Triage by fix availability, reachability and exposure.
- **Scanning only at build time:** new CVEs arrive daily. Re-scan deployed digests on a schedule.
- **Verifying signatures without pinning identity:** any Sigstore user can produce a valid signature. Verify the expected workflow identity and OIDC issuer.
- **Running with `--privileged` or the Docker socket mounted:** either one removes nearly all isolation. Grant specific capabilities or devices instead.

## In an interview

Expect "How do you secure your container supply chain?" or "What is the difference between a tag and a digest?" A strong answer walks the chain: build from pinned bases and lockfiles, produce an SBOM, scan with a gate on fixable high-severity findings, sign the digest from CI with a workload identity, verify identity and issuer at deploy or admission, deploy by digest, re-scan running images, and run with a minimal, non-root, read-only, capability-dropped runtime.

Likely follow-ups:

- **"If the digest is a hash, why do you also need signatures?"** The digest proves the bytes match the reference you hold. It does not prove who built them; an attacker with push access can publish a different image with its own valid digest.
- **"A critical CVE has no fix yet. Do you block the release?"** Usually not on its own. Assess reachability and exposure, add mitigations, track it with an expiry, and rebuild as soon as a fix lands.
- **"What does keyless mean if there is still a signature?"** There is still a key pair, but it is ephemeral. Trust comes from a short-lived certificate bound to an OIDC identity and a transparency log entry, so there is no long-lived private key to steal.

## Practice

1. Your Compose file uses `image: redis:7`. Rewrite it so every server runs identical bytes, and explain how you will still get security fixes.

> [!TIP]
> **Answer:** Use `image: redis:7@sha256:<index digest>`, found with `docker buildx imagetools inspect redis:7`. To get fixes, let an automated dependency update tool open a pull request when the `7` tag moves, and review, scan and merge it like any other change.

2. A scan shows 90 findings: 1 critical with a fix in the base image's libc, 4 high without fixes, and 85 medium or low. What do you do first, and what does the CI gate check?

> [!TIP]
> **Answer:** Rebuild with the patched base (pull or bump the base digest) and re-scan the new digest. Track the unfixed highs with a review date. Gate on fixable high and critical findings, for example `--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`, so unfixable items do not block every release.

3. A deploy script runs `cosign verify` without `--certificate-identity`. Why is that a problem?

> [!TIP]
> **Answer:** Without an identity and issuer constraint, any validly signed image passes, including one an attacker signed with their own identity. Pin both to your release workflow and your CI's OIDC issuer. (Current cosign versions require identity flags for keyless verification for exactly this reason.)

## Recap

- A registry stores blobs and manifests by digest; tags are movable names that point to manifests.
- Deploy by digest (`name:tag@sha256:...`) for exact, auditable bytes, and automate pin updates so fixes still arrive.
- Scanners such as Trivy or Grype match packages to known CVEs; gate on fixable high and critical findings and re-scan running images.
- Fix findings by rebuilding on a patched or smaller base, never by patching containers.
- Sign digests in CI with Sigstore's cosign; keyless signing uses short-lived Fulcio certificates and the Rekor transparency log.
- Verify signatures with an exact identity and issuer at deploy or admission.
- Run with a small base, a non-root user, dropped capabilities, no new privileges and a read-only root filesystem.

## Further reading

- [OCI Distribution Specification](https://github.com/opencontainers/distribution-spec): the registry HTTP API for pushing and pulling manifests and blobs.
- [OCI Image Format Specification](https://github.com/opencontainers/image-spec): manifests, image indexes and how digests are computed.
- [Sigstore documentation](https://docs.sigstore.dev/): cosign, Fulcio and Rekor, including keyless signing and verification.
- [Trivy documentation](https://trivy.dev/): scanning images, severity filters and ignoring unfixed findings.
- [Docker pull reference](https://docs.docker.com/reference/cli/docker/image/pull/): pulling by digest and how image references are resolved.
- [Docker Engine security](https://docs.docker.com/engine/security/): capabilities, seccomp, rootless mode and the daemon attack surface.
