---
title: "Containerize a multi-service app"
slug: "containerized-app-with-compose"
level: "intermediate"
afterLesson: "20-registries-and-image-security"
summary: "Package a web app, a database and a background worker into small, secure images run with Compose, with health checks, persistent data, a restore drill and a pinned-digest rollback."
estimatedHours: 12
status: "review"
---

## Brief

A small product has three moving parts: a web API, a PostgreSQL database and a worker that processes jobs from a queue (Redis, or a jobs table in the database). Today each developer installs everything by hand and "works on my machine" is a weekly event. Your job is to make the whole stack start with one command, on any machine with a container engine, in a way that is also fit to run on a single small server.

"Fit to run" means more than "it starts". The images are small and run as non-root. Services start in the right order because they wait for health, not for a sleep. Data survives `docker compose down`. You can restore the database from a backup, and you can roll back to the previous image by digest.

**Where it runs.** Everything in this project runs on your own laptop or VM.

| Option | Cost | Notes |
|---|---|---|
| Docker Engine with the Compose plugin on Linux | Free | The reference setup. |
| Docker Desktop, Rancher Desktop or Colima on macOS or Windows | Free for personal use (check each product's licence terms) | Same Compose file works. |
| Podman with `podman compose` | Free | Rootless by default. Some Compose features differ; note any you hit. |
| The VM from the previous project, or a small VPS | Free locally, or hypothetical $5–10 per month | Use it for milestone 5. |
| A registry | Free: a local `registry:2` container, or a free tier of a hosted registry | You need a registry to push, pull and pin digests. |

All prices are hypothetical. Check current pricing and licence terms before you sign up for anything.

Read first: [Writing Dockerfiles](../../lessons/17-writing-dockerfiles/index.md), [Container networking and storage](../../lessons/18-container-networking-and-storage/index.md), [Multi-service apps with Compose](../../lessons/19-multi-service-apps-with-compose/index.md), [Registries and image security](../../lessons/20-registries-and-image-security/index.md) and the case study [Containerize a legacy app](../../case-studies/02-containerize-a-legacy-app/index.md).

## Requirements

Images:

- One Dockerfile for the API and worker (two targets or two commands from the same image is fine).
- Multi-stage build: build tools and compilers are not in the final image.
- Runs as a non-root user with a fixed UID. The root filesystem is read-only at run time, with explicit writable mounts only where needed.
- A `.dockerignore` that keeps `.git`, local env files and test data out of the build context.
- Base images pinned by digest, not only by tag.
- Final image size recorded, and under 200 MB for an interpreted language or under 50 MB for a compiled one (illustrative targets: state yours).
- A vulnerability scan (for example Trivy or Grype) with zero unaddressed critical findings. Each finding you accept has a written reason.

The stack:

- A `compose.yaml` with `api`, `worker`, `db` and optional `queue` services, plus a one-shot `migrate` service that runs schema migrations before the API starts.
- Every long-running service has a `healthcheck`. `depends_on` uses `condition: service_healthy` (or `service_completed_successfully` for `migrate`), not sleeps.
- Two networks: a `frontend` network for the API's published port, and an internal `backend` network that the database and queue use only. The database publishes no port to the host.
- A named volume for database data.
- Config through environment variables. Secrets through Compose `secrets` or files mounted read-only, not baked into images and not committed.
- Resource limits on every service (memory at minimum) and a restart policy.
- Logs go to stdout and stderr, so `docker compose logs` shows them.

Operations:

- `make up` (or a script) builds, starts and waits until everything is healthy, for example with `docker compose up --wait`.
- A backup command that dumps the database to a file on the host, and a restore command that loads it.
- A release command that tags the image with the git commit, pushes it to a registry and records its digest. The production Compose override references images by digest.

## Milestones

1. **First image (2 h).** Write the Dockerfile for the API. Get it running with `docker run`. Record image size and build time. Then make it multi-stage, add the non-root user and `.dockerignore`, and record the new size and the rebuild time after changing one source file.
2. **Compose stack (3 h).** Add the database, the worker, the queue and the `migrate` service. Add health checks and health-based start order. Prove start order works: run `docker compose up` ten times from a clean state with no failed starts.
3. **Networks, secrets and limits (2 h).** Split the networks, remove the database port from the host, move secrets out of environment variables into secret files, and add memory limits. From the host, prove the database is unreachable; from the `api` container, prove it is reachable.
4. **Data safety (2 h).** Add backup and restore commands. Run the restore drill from the rubric. Then run `docker compose down` (without `-v`) and `up`, and show data is still there.
5. **Registry, scan and rollback (3 h).** Push two versions (`v1`, `v2`) to a registry and record both digests. Scan both. Deploy `v2` by digest on a second machine or VM using only the Compose files and the registry. Run the rollback test.

## Deliverables

- A repository with the Dockerfile, `.dockerignore`, `compose.yaml`, a production override (for example `compose.prod.yaml`), the backup and restore scripts and a `Makefile` or script with `up`, `down`, `backup`, `restore`, `release` and `rollback` targets.
- `IMAGES.md`: a table of image size and rebuild time before and after each optimisation, and the scan results with any accepted findings.
- `VERIFY.md` with the evidence for every rubric check: commands, trimmed output and measured times.
- A short `RUNBOOK.md`: start, stop, read logs, back up, restore, release, roll back.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Image quality | 20% | Multi-stage, non-root, read-only root filesystem, digest-pinned base; size and rebuild time measured before and after | Multi-stage and non-root, but not measured | Single stage, runs as root |
| Image security | 10% | Scan clean of critical findings or each one justified; no secrets in any layer (checked with `docker history` or a layer inspection tool) | Scan run, findings not addressed | No scan |
| Compose design | 20% | Health-based start order; separate networks; no database port on the host; secrets as files; limits on every service | Works, but uses sleeps or exposes the database | Services start by luck |
| Health check | 10% | `docker compose ps` shows every service healthy; stopping `db` turns `api` unhealthy within 30 seconds and it recovers on its own when `db` returns | Health checks exist but only test that the process runs | No health checks |
| Restore drill | 15% | Run `docker compose down -v` to destroy the volume, bring the stack up, restore from the latest backup and show the data back; time measured (illustrative target under 10 minutes) | Restore works but not after full volume loss | Backup never restored |
| Rollback test | 15% | With `v2` live, switch to the recorded `v1` digest with one command; health checks pass; time measured (illustrative target under 2 minutes); explains why a digest is safer than a tag | Rollback works by retagging | No rollback path |
| Documentation | 10% | A new developer starts the stack from the README in under 10 minutes, and the runbook covers every operation | Docs complete but hard to follow | Missing |

## Stretch goals

- Run the whole stack rootless (rootless Docker or Podman) and list what changed.
- Add a reverse proxy container (Nginx or Caddy) in front of the API with TLS, and keep the API off the host network entirely.
- Sign the image (for example with cosign) and refuse to deploy an unsigned digest.
- Generate an SBOM for each release and diff the `v1` and `v2` SBOMs.
- Add a development override with source bind mounts and live reload, and keep it out of production.

## Hints

- Order Dockerfile instructions from least to most often changed. Copy the dependency manifest and install dependencies before you copy the source code, or every code change reinstalls everything.
- A health check runs inside the container. If your final image has no `curl`, use a tiny check built into the app, or a one-line script in your language.
- `depends_on` without a condition only waits for the container to start, not for the database to accept connections.
- `docker compose down -v` deletes named volumes. That is exactly what the restore drill needs, and exactly what you must never run by accident in production. Put a warning in the runbook.
- A tag such as `v2` or `latest` can be moved to point to a different image. A digest (`@sha256:...`) cannot. Record digests at release time so rollback does not depend on tags.
- Database containers often run their init scripts only when the data directory is empty. If your init script "does nothing", check whether the volume already exists.
