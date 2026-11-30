---
title: "Image layer caching"
slug: "08-image-layer-cache"
number: 8
afterLesson: "17-writing-dockerfiles"
summary: "Simulate how an image builder computes a cache key for each Dockerfile step, watch one edited file invalidate every later layer, then reorder instructions and add a .dockerignore to cut rebuild time."
estimatedMinutes: 30
status: "review"
---

## Goal

Most slow container builds are not slow because the work is slow. They are slow because the builder threw away cached layers it could have reused. In this lab you run a small simulator that applies the same caching rule an image builder uses, so you can see exactly why a step is rebuilt. You will:

- build a sample app five times with edits in between and read which steps were `CACHED` and which were `BUILT`;
- see that one changed layer forces every layer after it to rebuild;
- reorder a Dockerfile so that a code edit no longer reinstalls dependencies;
- see why `.dockerignore` matters for cache hits, not only for image size;
- see the opposite problem: a cached layer that should have been rebuilt.

No container tool is needed and nothing is downloaded. The simulator writes a sample build context into a temporary directory, edits it between builds, and deletes it on exit. All step durations are **illustrative**: 40 s for installing dependencies, 25 s for OS packages, 12 s for tests and 1 s per `COPY`.

This lab goes with [Writing Dockerfiles](../../lessons/17-writing-dockerfiles/index.md).

## Setup

Python 3.10 or newer.

```bash
cd courses/linux-devops/labs/08-image-layer-cache
python3 layercache.py --help
cat Dockerfile.naive Dockerfile.ordered
```

The sample build context:

```text
requirements.txt      fastweb==1.4.0, httpclient==2.3.1
app.py
tests/test_app.py
README.md
.git/HEAD, .git/refs/heads/main
.dockerignore         .git, *.md, __pycache__
```

The rule the simulator uses, per instruction:

```text
key(step) = hash( key(previous step)
                + the instruction text
                + for COPY: the path and content hash of every file it copies )
```

If the builder has seen that key before, it reuses the layer. Because each key includes the previous key, a miss at step 3 changes the keys of steps 4, 5 and 6 too. This matches how BuildKit and the classic Docker builder decide, in simplified form: `RUN` steps are keyed only by their command text and parent, and `COPY` steps also by the contents of the copied files. The real builders also check file metadata such as permissions. See the further reading for the exact rules.

## Steps

1. **Build the naive Dockerfile with edits in between.**

   ```bash
   python3 layercache.py Dockerfile.naive
   ```

   ```text
   Dockerfile: Dockerfile.naive   .dockerignore: yes   (step seconds are illustrative)

   build 1: cold build (empty cache)   (context: 4 files)
     #1 FROM python:3.12-slim                          BUILT    0.0s
     #2 WORKDIR /app                                   BUILT    0.1s
     #3 COPY . .                                       BUILT    1.0s
     #4 RUN pip install --no-cache-dir -r requireme... BUILT   40.0s
     #5 RUN python -m pytest -q                        BUILT   12.0s
     #6 CMD ["python", "app.py"]                       BUILT    0.1s
     total  53.2 s   cache hits 0/6

   build 2: edit app.py   (context: 4 files)
     #1 FROM python:3.12-slim                          CACHED
     #2 WORKDIR /app                                   CACHED
     #3 COPY . .                                       BUILT    1.0s  changed: app.py
     #4 RUN pip install --no-cache-dir -r requireme... BUILT   40.0s  parent layer changed
     #5 RUN python -m pytest -q                        BUILT   12.0s  parent layer changed
     #6 CMD ["python", "app.py"]                       BUILT    0.1s  parent layer changed
     total  53.1 s   cache hits 2/6
   ...
   ```

   A one-line change to `app.py` changes the key of `COPY . .`. Every step after it gets a new parent, so `pip install` runs again even though `requirements.txt` did not change. In the naive file, every code edit costs a full 40-second dependency install. (`FROM` shows 0.0 s because the simulator assumes the base image is already on the machine.)

2. **Reorder: dependencies first, code last.**

   ```bash
   python3 layercache.py Dockerfile.ordered
   ```

   ```text
   build 2: edit app.py   (context: 4 files)
     #1 FROM python:3.12-slim                          CACHED
     #2 WORKDIR /app                                   CACHED
     #3 COPY requirements.txt .                        CACHED
     #4 RUN pip install --no-cache-dir -r requireme... CACHED
     #5 COPY . .                                       BUILT    1.0s  changed: app.py
     #6 RUN python -m pytest -q                        BUILT   12.0s  parent layer changed
     #7 CMD ["python", "app.py"]                       BUILT    0.1s  parent layer changed
     total  13.1 s   cache hits 4/7
   ...
   build 4: add a dependency   (context: 4 files)
     #1 FROM python:3.12-slim                          CACHED
     #2 WORKDIR /app                                   CACHED
     #3 COPY requirements.txt .                        BUILT    1.0s  changed: requirements.txt
     #4 RUN pip install --no-cache-dir -r requireme... BUILT   40.0s  parent layer changed
   ...
   ```

   Copying only `requirements.txt` before `pip install` means the install step depends only on that file. A code edit now rebuilds from step 5 on. Adding a dependency still reinstalls everything, which is correct.

3. **Compare totals.**

   ```bash
   python3 layercache.py --compare Dockerfile.naive Dockerfile.ordered
   ```

   ```text
   build                                     Dockerfile.naive  Dockerfile.ordered
   ------------------------------------------------------------------------------
   1. cold build (empty cache)                          53.2s               54.2s
   2. edit app.py                                       53.1s               13.1s
   3. edit README.md                                     0.0s                0.0s
   4. add a dependency                                  53.1s               54.1s
   5. git commit (only .git/ changes)                    0.0s                0.0s
   ------------------------------------------------------------------------------
   rebuilds after the first, total                     106.2s               67.2s

   (seconds are illustrative)
   ```

   The ordered file is 1 second slower on a cold build (one extra `COPY`) and much faster on the edit you make most often. Code changes far more often than dependencies, so over a day of commits the ordered file wins by a wide margin.

4. **Try your own sequence of edits.** The available edits are `app`, `readme`, `dep`, `commit`, `test` and `upstream`.

   ```bash
   python3 layercache.py --compare Dockerfile.naive Dockerfile.ordered --edits app,test,app,app,dep,app
   ```

   ```text
   build                                     Dockerfile.naive  Dockerfile.ordered
   ------------------------------------------------------------------------------
   1. cold build (empty cache)                          53.2s               54.2s
   2. edit app.py                                       53.1s               13.1s
   3. edit a test                                       53.1s               13.1s
   4. edit app.py                                       53.1s               13.1s
   5. edit app.py                                       53.1s               13.1s
   6. add a dependency                                  53.1s               54.1s
   7. edit app.py                                       53.1s               13.1s
   ------------------------------------------------------------------------------
   rebuilds after the first, total                     318.6s              119.6s
   ```

   Edit `Dockerfile.ordered` yourself, for example by moving `RUN python -m pytest -q` above `COPY . .`, and run it again to predict, then check, what changes.

## Break it

1. **Remove `.dockerignore`.**

   ```bash
   python3 layercache.py --compare Dockerfile.naive Dockerfile.ordered --no-dockerignore
   python3 layercache.py Dockerfile.ordered --no-dockerignore --edits readme,commit
   ```

   ```text
   3. edit README.md                                    53.1s               13.1s
   5. git commit (only .git/ changes)                   53.1s               13.1s
   ...
   build 3: git commit (only .git/ changes)   (context: 6 files)
     ...
     #5 COPY . .                                       BUILT    1.0s  changed: .git/refs/heads/main
     #6 RUN python -m pytest -q                        BUILT   12.0s  parent layer changed
   ```

   (Output shortened.) Without `.dockerignore`, `COPY . .` copies `.git/` and `README.md` into the image. Every commit changes a file in `.git/`, so every build misses the cache at `COPY . .`, even when no code changed. It also puts your Git history into the image. In CI this can turn every build into a slow one.

2. **Copy everything first.** This is step 1 seen as a failure: in `Dockerfile.naive`, `COPY . .` sits above `pip install`. Run `python3 layercache.py Dockerfile.naive --edits test` and note that editing a *test* reinstalls every dependency. The fix is always the same: copy only what a step needs, right before that step.

3. **A cache hit that should have been a miss.**

   ```bash
   python3 layercache.py Dockerfile.stale --edits app,upstream
   python3 layercache.py Dockerfile.stale --edits app,upstream --no-cache-last
   ```

   ```text
   build 3: upstream publishes a security fix (nothing local changes)   (context: 4 files)
     #1 FROM debian:bookworm-slim                      CACHED
     #2 RUN apt-get update && apt-get install -y --... CACHED
   ...
     total   0.0 s   cache hits 5/5

     note: every step was CACHED, so the image still contains the
     packages fetched in an earlier build, without the fix.
   ...
   build 3: upstream publishes a security fix (nothing local changes) with --no-cache   (context: 4 files)
     #1 FROM debian:bookworm-slim                      BUILT    0.0s  --no-cache
     #2 RUN apt-get update && apt-get install -y --... BUILT   25.0s  --no-cache
   ```

   A `RUN` step's key depends only on its command text and its parent. The builder cannot know that the package repository changed, so it happily reuses a layer built weeks ago. Rebuild images on a schedule with `--no-cache` (and `--pull`, so the base image is refreshed too), and pin versions where you need repeatable builds.

## Questions

1. Why does a change at step 3 force steps 4 to 6 to rebuild, even if their own instructions did not change?
2. In `Dockerfile.ordered`, which edit is still slow, and is that a problem?
3. A teammate adds `RUN echo "built at $(date)"` as the second line of a Dockerfile, hoping to record the build time. What happens to the cache?
4. Why does `.dockerignore` affect build speed and not only image size?
5. Your nightly build always hits the cache, so it takes 30 seconds. Why might that be a security problem, and what would you change?

## Solution notes

1. Each layer is a set of file changes on top of its parent. A step's result can depend on anything in the parent's filesystem, so its cache key includes the parent's key. Once a parent changes, the builder cannot prove the child would be the same, so it rebuilds it.
2. Adding or changing a dependency still reruns `pip install` (54 s). That is correct, because the dependencies changed. It is also rare compared with code edits. If it is still too slow, use a cache mount for the package manager's download cache (BuildKit's `RUN --mount=type=cache`), so the step reuses downloaded packages.
3. The instruction text is the same every time (`$(date)` is evaluated inside the build, not by the cache check), so the step is cached after the first build and records a stale date. If you made the text change each time (for example with a build argument set to the current time), it would bust the cache for every step after it on every build. Put build metadata in labels or build arguments near the *end* of the Dockerfile.
4. `COPY` keys include the content of every copied file. Files the image does not need, such as `.git/`, docs, local virtual environments and logs, change often. If they are in the context, they cause cache misses at every `COPY` that matches them. They also make the context bigger to send to the builder.
5. Cached `RUN` steps keep whatever packages were installed when the layer was first built, so security fixes published since then never reach the image. Run a scheduled build with `--pull --no-cache`, scan images for known vulnerabilities, and keep the base image's tag or digest up to date.

Further reading:

- [Docker docs: Build cache](https://docs.docker.com/build/cache/): how cache invalidation works for each instruction, and cache mounts.
- [Docker docs: .dockerignore files](https://docs.docker.com/build/concepts/context/#dockerignore-files): the build context and ignore syntax.
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/): `COPY`, `RUN` and `RUN --mount`.
