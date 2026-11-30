---
title: "Writing Dockerfiles"
slug: "17-writing-dockerfiles"
number: 17
module: "containers"
summary: "Order instructions for the build cache, split build and runtime with multi-stage builds, keep the context small and run as a non-root user."
objectives:
  - "Write a cache-friendly Dockerfile and a matching .dockerignore"
  - "Shrink images with multi-stage builds"
  - "Run containers as a non-root user with correct signal handling"
prerequisites: ["16-how-containers-work"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Docker docs: Dockerfile reference"
    url: "https://docs.docker.com/reference/dockerfile/"
  - title: "Docker docs: Docker build cache"
    url: "https://docs.docker.com/build/cache/"
  - title: "Docker docs: Multi-stage builds"
    url: "https://docs.docker.com/build/building/multi-stage/"
  - title: "Docker docs: Building best practices"
    url: "https://docs.docker.com/build/building/best-practices/"
  - title: "OCI Image Format Specification"
    url: "https://github.com/opencontainers/image-spec"
---

## Why this matters

A team ships a Python API in a container. Their Dockerfile is five lines long and starts with `FROM python:3.12` and `COPY . .`. It works. It also has three costs nobody planned for:

- **Every build reinstalls every dependency.** Changing one line of code invalidates the step that runs `pip install`, so each build spends about 3 minutes downloading and compiling the same 80 packages. Twenty builds a day across a team of six is 6 hours of waiting a day (illustrative numbers).
- **The image is over 1 GB.** The full Python base image ships compilers, headers and documentation the app never uses at runtime. Every deploy pulls that across the network, and every extra package is something a vulnerability scanner can flag.
- **The app runs as root.** If an attacker gets code execution through the app, they are root inside the container, and without a user namespace that is UID 0 on the host.

None of this needs new tools. It needs a Dockerfile written with the build cache, the layer model from the last lesson and the runtime user in mind. A good Dockerfile for the same app rebuilds in seconds after a code change, is a fraction of the size, and runs as an unprivileged user.

## Mental model

A Dockerfile is a recipe that a builder executes top to bottom. Each instruction that changes the filesystem (`RUN`, `COPY`, `ADD`) produces a new layer. Other instructions (`ENV`, `WORKDIR`, `USER`, `CMD` and so on) change the image config. The builder caches the result of every step.

Picture the steps as a stack of plates. When you change one plate, every plate above it has to be remade. Plates below it are reused from the cache.

```mermaid
flowchart TD
    F["FROM base image"] --> D["Install OS packages (rarely changes)"]
    D --> L["Copy lockfile, install deps (changes weekly)"]
    L --> C["Copy source code (changes every commit)"]
    C --> M["Set USER, CMD (config only)"]
```

Notice the order: least likely to change at the bottom, most likely to change at the top. That single rule gives you most of the speed. The rest of this lesson adds two more rules: build in one stage and ship from another, and never run as root.

The builder used by current Docker releases is **BuildKit**. It runs independent stages in parallel, skips stages the final image does not need, and supports extra features such as cache mounts and secret mounts. A first line of `# syntax=docker/dockerfile:1` tells BuildKit to use the latest stable Dockerfile syntax.

## The instructions you need

The Dockerfile reference documents every instruction. These cover almost every real image:

| Instruction | What it does | Creates a layer? |
|---|---|---|
| `FROM image AS name` | Starts a stage from a base image | Uses the base's layers |
| `RUN cmd` | Runs a command at build time | Yes |
| `COPY src dest` | Copies files from the build context or another stage | Yes |
| `ADD src dest` | Like `COPY`, plus remote URLs and auto-extracting local tar files | Yes |
| `WORKDIR /path` | Sets the working directory, creating it if needed | Config (and the directory) |
| `ENV KEY=value` | Sets an environment variable for later steps and at runtime | Config |
| `ARG NAME=default` | A build-time variable, not set in the running container | No |
| `USER uid[:gid]` | Sets the user for later `RUN` steps and the running container | Config |
| `EXPOSE 8000` | Documents a port; it does not publish it | Config |
| `ENTRYPOINT [...]` | The fixed program to run | Config |
| `CMD [...]` | Default arguments, or the default command if no entrypoint | Config |
| `HEALTHCHECK CMD ...` | A command the runtime runs to test health | Config |

Prefer `COPY` to `ADD`. `ADD` fetches URLs and silently unpacks local archives, which makes builds harder to reason about.

### Exec form and PID 1

`CMD` and `ENTRYPOINT` have two forms:

```dockerfile
# exec form: the app is PID 1 and receives signals
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:app"]

# shell form: /bin/sh -c is PID 1; SIGTERM may never reach the app
CMD gunicorn --bind 0.0.0.0:8000 app:app
```

In shell form the runtime starts `/bin/sh -c "..."`. The shell becomes PID 1, and when `docker stop` sends `SIGTERM`, many shells do not forward it. The app keeps running until the grace period ends and gets `SIGKILL`, with no chance to finish in-flight requests. Use the exec form, a JSON array, for `CMD` and `ENTRYPOINT`.

### ARG, ENV and secrets

`ARG` values exist only during the build. `ENV` values are baked into the image config and visible to anyone who can pull the image. Neither is safe for secrets: build arguments can appear in the image history and provenance. For a token you need during the build, such as a private package registry credential, use a secret mount, which exposes a file only for one `RUN` step and never writes it to a layer:

```dockerfile
RUN --mount=type=secret,id=pip_conf,target=/etc/pip.conf \
    pip install -r requirements.txt
```

You pass it with `docker build --secret id=pip_conf,src=$HOME/.config/pip/pip.conf .`.

## The build cache

Before running a step, the builder checks whether it already has a layer for the same step on the same parent. The Docker build cache documentation describes the rules:

- For `RUN`, the cache key is the command string. The builder does not check whether the outside world changed. `RUN apt-get update` stays cached even when new packages are published.
- For `COPY` and `ADD`, the builder computes a checksum of the copied files' contents. Change one byte in a copied file and that step misses.
- Once one step misses, **every step after it is rebuilt**, even if its own inputs did not change.

The third rule is the one that hurts. Here is the five-line Dockerfile from the opening, and what happens when you edit one source file:

```anim
{
  "type": "array",
  "title": "Cache after a code change: copy-everything order",
  "frames": [
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "caption": "Five steps. You edit app.py and rebuild." },
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "done": [0, 1], "pointers": { "step": 1 }, "caption": "FROM and WORKDIR inputs are unchanged, so both are cache hits." },
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "done": [0, 1], "highlight": [2], "pointers": { "step": 2 }, "caption": "COPY . . includes app.py, so its checksum changes: cache miss." },
    { "values": ["FROM", "WORKDIR", "COPY . .", "RUN pip install", "CMD"], "done": [0, 1], "highlight": [2, 3, 4], "pointers": { "step": 3 }, "caption": "Every later step rebuilds, so pip reinstalls all packages for a one-line edit." },
    { "values": ["FROM", "WORKDIR", "COPY reqs", "RUN pip install", "COPY . .", "CMD"], "done": [0, 1, 2, 3], "highlight": [4, 5], "pointers": { "step": 4 }, "caption": "Copy the lockfile first: the same edit now misses only the last two steps." }
  ]
}
```

Notice that the fix does not add any caching. It moves the slow step *below* the step that changes most. The dependency install now depends only on `requirements.txt`, which changes far less often than the code.

### Cache mounts

Even when the dependency step must rerun, it does not need to download everything again. A **cache mount** keeps a directory between builds without putting it in a layer:

```dockerfile
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt
```

The pip download cache persists on the builder, so adding one package downloads one package. Because the cache lives outside the image, it adds nothing to the image size.

### OS packages in one step

For Debian-based images, update the package index, install and clean up in a single `RUN`:

```dockerfile
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
```

Putting `apt-get update` in its own step lets the cache keep a stale index forever, and later installs fail or fetch old versions. Deleting the package lists in a *later* step saves nothing, because, as you saw with overlayfs, a delete in a later layer only adds a whiteout.

### The build context and .dockerignore

`docker build .` sends the **build context**, the directory you name, to the builder. `COPY . .` copies from that context. Without a `.dockerignore`, the context includes `.git`, `node_modules`, virtual environments, test fixtures, local `.env` files and build output. That makes builds slower, invalidates the `COPY . .` cache whenever an unrelated file changes, and can copy secrets into the image.

```text
# .dockerignore
.git
.venv
__pycache__/
*.pyc
node_modules
.env
*.pem
tests/
Dockerfile
.dockerignore
```

The patterns work much like `.gitignore`, and a line starting with `!` re-includes a path. Treat `.dockerignore` as part of the Dockerfile and review it with the same care.

## Multi-stage builds

Building software needs compilers, headers, package managers and test tools. Running it needs far less. A **multi-stage build** uses several `FROM` lines in one Dockerfile. Earlier stages build; the final stage starts from a small base and copies in only the results with `COPY --from=<stage>`.

```mermaid
flowchart LR
    S["Source code"] --> B["Stage build: compilers, SDK"]
    B -->|"COPY --from=build"| R["Stage runtime: small base"]
    B -.->|"discarded"| X["Toolchain, caches, sources"]
    R --> I["Final image"]
```

Notice that nothing from the build stage reaches the final image unless you copy it. The toolchain does not need cleaning up; it simply is not shipped.

A compiled Go service shows the effect most clearly:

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

The build stage is the Go toolchain image, hundreds of megabytes. The final stage is a distroless base with no shell and no package manager, a few megabytes, plus one static binary. `CGO_ENABLED=0` produces a binary that does not need the C library, so it runs on a base that has none.

Interpreted languages benefit too. For Python, build a virtual environment in one stage, where you can install compilers for packages with C extensions, then copy only the environment into a slim runtime stage. The worked example does exactly this.

Two more features are useful. `docker build --target build .` stops at a named stage, which is handy for a test or debug image. And BuildKit only builds stages the target depends on, so a separate `test` stage costs nothing in a normal build.

## Running as non-root

By default a container runs as whatever user the image config sets, and most base images set root. The fix is to create an unprivileged user and switch to it with `USER`.

```dockerfile
RUN useradd --system --uid 10001 app
USER 10001
```

Details that matter:

- **Use a numeric UID.** Some platforms, such as Kubernetes with `runAsNonRoot`, can only verify that the user is not root when the image config uses a number. A name like `app` cannot be checked without reading `/etc/passwd`.
- **Keep code owned by root and not writable.** `COPY` creates files owned by root unless you pass `--chown`. That is good for code: the app user can read it but not modify it. Give the user write access only to the directories it needs, such as `/tmp` or a data volume.
- **Listen on a high port.** Bind to 8000 or 8080 inside the container and publish it as any port you like on the host (lesson 18). That avoids needing extra privileges for ports below 1024.
- **Place `USER` after steps that need root.** Package installs need root, so create the user and switch to it near the end of the final stage.

```mermaid
flowchart TD
    A["FROM slim base (root)"] --> B["RUN install OS packages (root)"]
    B --> C["RUN useradd --uid 10001"]
    C --> D["COPY app code (owned by root)"]
    D --> E["USER 10001"]
    E --> F["CMD runs as UID 10001"]
```

Notice that every privileged step happens before `USER`. Anything after `USER` runs, at build time and at runtime, as UID 10001.

### Reproducible builds

A build is **reproducible** when the same inputs always give the same image. Three habits get you most of the way:

- **Pin the base image** by digest, for example `FROM python:3.12-slim@sha256:<digest>`, so a rebuild next month does not silently use a new base. Lesson 20 explains digests. Update the pin on purpose, for example through an automated dependency update tool.
- **Use lockfiles** with exact versions and, where the package manager supports it, hashes: `requirements.txt` from pip-tools with `--require-hashes`, `package-lock.json`, `go.sum`.
- **Avoid network fetches of moving targets** such as `curl .../latest/install.sh` in a `RUN` step.

BuildKit can also normalise file timestamps from the `SOURCE_DATE_EPOCH` build argument; see the Docker build documentation for the current details.

## Worked example

You inherit the five-line Dockerfile from the opening for a Flask API served by gunicorn. Assumptions (illustrative, measure your own with `docker image ls` and build timings): the image is about 1.1 GB, a code-only change takes about 180 s to build, and `requirements.txt` has 40 packages, one of which compiles a C extension.

```dockerfile
FROM python:3.12
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD python -m gunicorn -b 0.0.0.0:8000 app:app
```

**Step 1: add a `.dockerignore`.** The repository has a 300 MB `.git` directory and a 200 MB local `.venv`. Excluding them shrinks the context from about 520 MB to about 20 MB, and edits to local files no longer bust the `COPY . .` cache.

**Step 2: reorder for the cache.** Copy `requirements.txt`, install, then copy the code. A code-only change now hits the cache for the install step. The build time for a code change falls from about 180 s to about 5 s.

**Step 3: split into two stages.** The build stage installs `build-essential` for the C extension and creates a virtual environment in `/venv`. The runtime stage starts from `python:3.12-slim`, which has the same Python layout, and copies only `/venv` and the code.

**Step 4: add a non-root user and exec form.** Create UID 10001 and switch to it. Use the JSON form of `CMD` so gunicorn is PID 1 and receives `SIGTERM`.

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential \
 && rm -rf /var/lib/apt/lists/*
RUN python -m venv /venv
ENV PATH=/venv/bin:$PATH
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

FROM python:3.12-slim
RUN useradd --system --uid 10001 app
WORKDIR /app
COPY --from=build /venv /venv
COPY . .
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:app"]
```

**Step 5: build and check.** The terminal below shows a rebuild after editing only `app.py`.

```anim
{
  "type": "terminal",
  "title": "Rebuild after a code-only change",
  "frames": [
    { "lines": ["$ docker build -t shop-api:1.4.1 ."], "caption": "Start a BuildKit build of the two-stage Dockerfile." },
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => [internal] load build definition from Dockerfile", " => [internal] load .dockerignore", " => [internal] load build context  18.2kB"], "caption": "Thanks to .dockerignore the context is kilobytes, not hundreds of megabytes." },
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => [internal] load build context  18.2kB", " => CACHED [build 2/5] RUN apt-get update && apt-get install ...", " => CACHED [build 5/5] RUN --mount=type=cache,target=/root/.cache/pip pip ...", " => CACHED [stage-1 4/5] COPY --from=build /venv /venv"], "caption": "The build stage is fully cached because requirements.txt did not change." },
    { "lines": ["$ docker build -t shop-api:1.4.1 .", "[+] Building 4.8s (15/15) FINISHED", " => CACHED [stage-1 4/5] COPY --from=build /venv /venv", " => [stage-1 5/5] COPY . .", " => exporting to image", " => => naming to docker.io/library/shop-api:1.4.1"], "caption": "Only COPY . . and the export run again (output simplified)." },
    { "lines": ["$ docker run --rm shop-api:1.4.1 id", "uid=10001(app) gid=999(app) groups=999(app)"], "caption": "The container runs as UID 10001, not root; the GID depends on the base image." }
  ]
}
```

Notice which lines say `CACHED`: everything up to the copy of the code. That is the payoff of steps 1 and 2.

**Result** (illustrative): the image falls from about 1.1 GB to roughly 200 MB, because the slim base drops compilers and docs and the build tools stay in the discarded stage. Code-only rebuilds take seconds. The process runs as UID 10001 and shuts down cleanly on `docker stop`.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Full distro base (e.g. `python:3.12`) | Every tool present; easy debugging | Large; more packages for scanners to flag | Build stages, or early prototypes |
| Slim base (e.g. `python:3.12-slim`) | Much smaller, still has a shell and apt | You add the few packages you need | Most interpreted-language runtimes |
| Alpine base | Very small | musl libc; some wheels and binaries behave differently | You have tested your stack on musl |
| Distroless or scratch | Tiny; no shell or package manager to abuse | Hard to debug inside; you must supply certs and timezone data if needed | Static binaries and well-understood runtimes |
| Single-stage build | Simple file | Ships toolchains and caches | Tiny images with no build step |
| Multi-stage build | Small runtime image; build tools discarded | Slightly longer Dockerfile | Almost always |

Failure modes to plan for:

- **Stale cached `RUN` steps.** A cached `apt-get install` or `curl` step never sees upstream changes. Rebuild with `--no-cache` or `--pull` on a schedule so security fixes land.
- **Secrets baked into layers.** A `COPY` of `.env` or an `ARG TOKEN` stays in the image forever, even if a later step deletes it. Use `.dockerignore` and secret mounts.
- **Missing runtime files in minimal bases.** A distroless or scratch image without CA certificates fails every TLS call; one without timezone data gets times wrong. Copy them in or pick a base that includes them.
- **Permission errors after switching user.** An app that writes to its code directory fails under `USER 10001`. Write to a volume or `/tmp` instead.

## Common mistakes

- **`COPY . .` before installing dependencies:** every code change reinstalls everything. Copy the lockfile, install, then copy the code.
- **No `.dockerignore`:** the context is huge, the cache busts on unrelated files and secrets leak into the image. Add one on day one.
- **Shell-form `CMD`:** a shell becomes PID 1 and may swallow `SIGTERM`, so shutdowns take the full grace period and drop requests. Use the JSON exec form.
- **Cleaning up in a separate `RUN`:** the files still ship in the earlier layer. Clean up in the same step or use a separate stage.
- **Running as root because it is the default:** a compromise gets root in the container. Add a numeric `USER`.
- **Using `latest` as the base:** builds change without any commit. Pin a version tag and, for reproducibility, a digest.

## In an interview

You may be shown a Dockerfile and asked "What would you change?" A strong answer reads it in order: is there a `.dockerignore`, are dependency files copied before source, are package installs and cleanup in one step, is there a separate build stage, is the base pinned, does it set a numeric non-root `USER`, and are `CMD` and `ENTRYPOINT` in exec form.

Likely follow-ups:

- **"Why does my image not shrink after I delete files?"** The delete is a whiteout in a new layer; the old layer still holds the bytes. Delete in the same `RUN` or use multi-stage.
- **"What is the difference between `CMD` and `ENTRYPOINT`?"** `ENTRYPOINT` is the program; `CMD` provides default arguments that `docker run image args` replaces. With no entrypoint, `CMD` is the whole command.
- **"How do you use a private registry token during a build without leaking it?"** A BuildKit secret mount, which exposes the file to one `RUN` step and never writes it to a layer.

## Practice

1. A Node.js Dockerfile runs `COPY . .` then `RUN npm ci`. Rewrite the order so code changes do not reinstall packages.

> [!TIP]
> **Answer:** `COPY package.json package-lock.json ./`, then `RUN npm ci`, then `COPY . .`. Add `node_modules` to `.dockerignore` so the local folder does not overwrite the installed one or bust the cache.

2. A Dockerfile has `RUN apt-get update` on one line and `RUN apt-get install -y curl` on the next. Six months later, a new package is added to the install line and the build fails with "unable to locate package". Why?

> [!TIP]
> **Answer:** The `apt-get update` step is still cached from six months ago, so the package index is stale. Combine update, install and cleanup in one `RUN` so any change to the install line also refreshes the index.

3. Your Go service image is 850 MB. Sketch the change that brings it to a few megabytes, and name one runtime file you might need to add.

> [!TIP]
> **Answer:** Build in a `golang` stage with `CGO_ENABLED=0`, then `COPY --from=build` only the binary into a distroless static or scratch stage and set a non-root `USER`. If the service makes TLS calls on scratch, copy in CA certificates; distroless static already includes them.

## Recap

- Order steps from least to most frequently changed: base, OS packages, lockfile and dependencies, then code.
- A cache miss rebuilds every later step; `COPY` keys on file contents and `RUN` on the command string.
- Add a `.dockerignore` to keep the context small, the cache stable and secrets out.
- Multi-stage builds keep compilers and caches out of the final image.
- Install and clean up in one `RUN`; later deletes do not shrink images.
- Use exec-form `CMD` and `ENTRYPOINT` so the app is PID 1 and receives `SIGTERM`.
- Switch to a numeric non-root `USER` near the end, and pin base images for reproducible builds.

## Further reading

- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/): every instruction, including exec and shell forms, `RUN --mount` and `.dockerignore` syntax.
- [Docker build cache](https://docs.docker.com/build/cache/): how cache keys are computed and how invalidation flows down the steps.
- [Multi-stage builds](https://docs.docker.com/build/building/multi-stage/): naming stages, `COPY --from` and building a specific target.
- [Building best practices](https://docs.docker.com/build/building/best-practices/): base image choice, package installs, `USER` and pinning.
- [OCI Image Format Specification](https://github.com/opencontainers/image-spec): what the builder actually produces: layers, config and manifest.
