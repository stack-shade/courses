---
title: "Writing Dockerfiles"
subtitle: "Module 4: Containers"
---

<!-- layout: title -->
# Writing Dockerfiles
Fast rebuilds, small images, no root.

???
In this lesson we take a five-line Dockerfile that works and make it good. We will order steps for the build cache, add a dockerignore file, split build from runtime with stages, and drop root.

---

<!-- layout: numbers -->
# The five-line Dockerfile
- **180 s** to rebuild after a one-line code change
- **1.1 GB** image, mostly compilers and docs
- **UID 0** for the running app

???
These numbers are illustrative, but the pattern is common. Every code change reinstalls all dependencies, the image ships a full toolchain, and the app runs as root. None of this needs new tools to fix.

---

<!-- layout: diagram -->
# Order steps by how often they change
```mermaid
flowchart TD
    F["FROM base"] --> D["OS packages: rarely"]
    D --> L["Lockfile and deps: weekly"]
    L --> C["Source code: every commit"]
    C --> M["USER and CMD"]
```
Change a step and every step above it rebuilds.

???
Think of the steps as a stack of plates. Change one and you remake everything on top of it. So the slowest, most stable steps go at the bottom and the code goes near the top.

---

<!-- layout: bullets -->
# How the cache decides
- `RUN`: key is the **command string**, not the outside world
- `COPY` and `ADD`: key is a **checksum of file contents**
- One miss rebuilds **every later step**
- BuildKit skips stages the target does not need

???
The builder never checks whether apt or PyPI changed for a RUN step; it only compares the command text. Copy steps compare file contents. The rule that hurts is the last one: a single miss cascades to everything after it.

---

<!-- layout: anim -->
# One edit, two orders

```anim
{
  "type": "array",
  "title": "Cache after editing app.py",
  "frames": [
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "done": [0, 1], "highlight": [2], "caption": "COPY . . sees the changed file: cache miss." },
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "done": [0, 1], "highlight": [2, 3, 4], "caption": "Every later step rebuilds, including the slow pip install." },
    { "values": ["FROM", "WORKDIR", "COPY reqs", "RUN pip install", "COPY . .", "CMD"], "done": [0, 1, 2, 3], "highlight": [4, 5], "caption": "Copy the lockfile first: only the last two steps rebuild." }
  ]
}
```

The fix adds no caching; it moves the slow step down.

???
With the copy-everything order, editing app dot py changes the checksum of the copy step. That miss cascades, so pip reinstalls everything. Copy only requirements dot txt first, install, then copy the code, and the same edit misses only the last two steps.

---

<!-- layout: code -->
# Cache mounts and one-step installs
```dockerfile
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt
```

???
Update, install and clean up in one step so the index is never stale and the lists never ship. A cache mount keeps pip's download cache on the builder between builds, without adding anything to the image.

---

<!-- layout: code -->
# Keep the context small
```text
# .dockerignore
.git
.venv
node_modules
__pycache__/
.env
*.pem
tests/
```

???
The build context is everything docker build sends to the builder. Without this file it includes the git history, local environments and maybe your secrets. Excluding them makes builds faster, stops unrelated files from busting the cache, and keeps secrets out of layers.

---

<!-- layout: section -->
# Multi-stage builds
Build with everything, ship almost nothing.

???
Building needs compilers and SDKs. Running needs far less. Multi-stage builds let you use both in one Dockerfile.

---

<!-- layout: diagram -->
# Build stage versus runtime stage
```mermaid
flowchart LR
    S["Source"] --> B["build: SDK, compilers"]
    B -->|"COPY --from=build"| R["runtime: small base"]
    B -.->|"discarded"| X["Toolchain and caches"]
    R --> I["Final image"]
```

???
Each FROM starts a stage. Only what you copy with copy from reaches the final image. The toolchain does not need cleaning up because it is simply never shipped.

---

<!-- layout: code -->
# A Go service in two stages
```dockerfile
# syntax=docker/dockerfile:1
FROM golang:1.22 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -o /out/server ./cmd/server

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/server /server
USER nonroot:nonroot
ENTRYPOINT ["/server"]
```

???
The build stage is the full Go toolchain. The runtime stage is a distroless base with no shell or package manager, plus one static binary. Notice the same cache trick: module files are copied and downloaded before the source.

---

<!-- layout: compare -->
# Exec form versus shell form
## Exec form
- `CMD ["gunicorn", "app:app"]`
- App is PID 1
- Receives SIGTERM, shuts down cleanly
## Shell form
- `CMD gunicorn app:app`
- `/bin/sh -c` is PID 1
- SIGTERM may never reach the app

???
In shell form the runtime starts a shell, and many shells do not forward signals. Docker stop then waits the whole grace period and kills the app with SIGKILL, dropping in-flight requests. Always use the JSON form.

---

<!-- layout: bullets -->
# Run as non-root
- Create a user: `useradd --system --uid 10001 app`
- Switch with a **numeric** `USER 10001`
- Keep code owned by root and read-only
- Listen on a high port such as 8000
- Put `USER` after steps that need root

???
A numeric user lets platforms such as Kubernetes verify the image is not root. Code copied without chown stays owned by root, so the app can read but not change it. Package installs need root, so switch users near the end of the final stage.

---

<!-- layout: anim -->
# The rebuild after the fix

```anim
{
  "type": "terminal",
  "title": "Rebuild after editing app.py",
  "frames": [
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => [internal] load build context  18.2kB"], "caption": "The context is kilobytes thanks to .dockerignore." },
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => [internal] load build context  18.2kB", " => CACHED [build 5/5] RUN --mount=type=cache,target=/root/.cache/pip pip ...", " => CACHED [stage-1 4/5] COPY --from=build /venv /venv"], "caption": "Dependencies are cached because the lockfile did not change." },
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => CACHED [stage-1 4/5] COPY --from=build /venv /venv", " => [stage-1 5/5] COPY . .", " => exporting to image"], "caption": "Only the code copy runs again (output simplified)." },
    { "lines": ["$ docker run --rm shop-api:1.4.1 id", "uid=10001(app) gid=999(app) groups=999(app)"], "caption": "The container runs as UID 10001." }
  ]
}
```

???
The context loads in kilobytes. Every step that depends only on the lockfile says cached. Only the copy of the code and the export run again, so the rebuild takes seconds. Finally, the id command confirms the process is not root.

---

<!-- layout: bullets -->
# Reproducible builds
- Pin the base: `python:3.12-slim@sha256:...`
- Use lockfiles with exact versions and hashes
- No `curl .../latest/install.sh` in `RUN`
- Rebuild with `--pull` on a schedule for fixes

???
The same inputs should give the same image. Pinning the base by digest stops silent changes, and lockfiles do the same for packages. But pinned is not frozen: rebuild deliberately and often so security fixes still arrive.

---

<!-- layout: numbers -->
# Worked example results
- **520 MB → 20 MB** build context
- **180 s → 5 s** rebuild after a code change
- **1.1 GB → ~200 MB** image size

???
These are illustrative numbers for the Flask example. The dockerignore file shrank the context, the reordering fixed the rebuild time, and the slim runtime stage with the toolchain left behind shrank the image. Measure your own with docker image ls and build timings.

---

<!-- layout: quiz -->
# You delete a 300 MB archive in the step after downloading it. The image is...
- 300 MB smaller
- Unchanged in size: the archive still ships in the earlier layer (correct)
- Smaller only on Alpine
- Corrupted

???
Layers are immutable. The delete in a later step only adds a whiteout, so the bytes still ship. Download and delete in the same step, or download in a build stage that you never ship.

---

<!-- layout: recap -->
# Recap
- Order steps from **stable to changing**
- A cache miss rebuilds **every later step**
- `.dockerignore` keeps context small and secrets out
- **Multi-stage** builds leave toolchains behind
- Exec-form `CMD`, numeric non-root `USER`
- Pin bases and use lockfiles

???
That is a Dockerfile you can be proud of. Next lesson we connect containers to each other and to the outside world, and give them storage that survives.
