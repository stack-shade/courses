---
title: "Containerize a legacy app"
slug: "02-containerize-a-legacy-app"
number: 2
level: "intermediate"
summary: "Move an old app with local files, cron jobs and hard-coded config into containers without breaking it: inventory first, externalize config, keep state outside the image and cut over with a tested rollback."
afterLesson: "19-multi-service-apps-with-compose"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Compose Specification"
    url: "https://docs.docker.com/reference/compose-file/"
  - title: "Dockerfile reference"
    url: "https://docs.docker.com/reference/dockerfile/"
  - title: "Docker documentation: Multi-stage builds"
    url: "https://docs.docker.com/build/building/multi-stage/"
  - title: "Docker documentation: JSON File logging driver"
    url: "https://docs.docker.com/engine/logging/drivers/json-file/"
  - title: "The Twelve-Factor App"
    url: "https://12factor.net/"
  - title: "systemd.timer manual page"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html"
---

## The problem

A small company bills its 120 business customers through an internal invoicing app written in 2015. It runs on one virtual machine that someone set up by hand. The person who set it up left three years ago. The operating system is past its standard support window, the app's Python version no longer gets security fixes, and nobody dares to reboot the machine.

The team wants to move the app into containers so that they can rebuild it from code, run the same thing on a laptop and in production, and finally upgrade the operating system underneath. The catch is that the app was never designed for this:

- It writes generated PDF invoices into a `media/` folder inside its own code directory.
- It has three cron jobs. One of them generates invoices on the first day of each month. If it runs twice, customers get billed twice.
- The database password, the SMTP host and the file paths are written straight into `settings.py`.
- It sends email through a mail server listening on `localhost:25` on the same machine.
- It logs to `/var/log/invoicer/app.log`, rotated by a logrotate rule nobody remembers writing.

The job is not "write a Dockerfile". The job is to move a working system whose real behaviour is partly undocumented, without losing a file, missing an invoice run or sending one twice. This case study builds on [How containers work](../../lessons/16-how-containers-work/index.md), [Writing Dockerfiles](../../lessons/17-writing-dockerfiles/index.md), [Container networking and storage](../../lessons/18-container-networking-and-storage/index.md) and [Multi-service apps with Compose](../../lessons/19-multi-service-apps-with-compose/index.md).

## Requirements

### Functional requirements

- Run the web app, the database and the scheduled jobs as containers, defined in one Compose file kept in Git.
- Preserve every existing behaviour: same URLs, same generated PDFs, same emails, same job schedule.
- Keep every existing file: about 400,000 PDFs and uploads.
- Build the image in CI from a commit, so the same image runs in staging and production.

### Out of scope

- Rewriting the app. We change only what is needed to make it configurable and container-friendly.
- Multiple hosts or an orchestrator. Compose on one new VM is enough for this load. Kubernetes can come later if ever.
- Moving files to object storage. That is a good next step, but it changes app code paths, so it is a separate project.

### Non-functional requirements

| Requirement | Target |
|---|---|
| Cutover downtime | Under 30 minutes, announced in advance, outside billing day |
| Data loss at cutover | Zero files and zero rows |
| Scheduled jobs | Never run twice for the same period; never skipped |
| Rollback | Possible within the first hour after cutover |
| Image | Runs as non-root, rebuilds in under 5 minutes, no secrets inside |
| Parity | A staging copy produces byte-identical invoice totals for last month's data |

The scheduled-jobs row is the one that hurts if you get it wrong. Write it down before anything else.

## Estimates

All numbers are illustrative assumptions for a small internal app.

**Traffic.** 120 customers and about 30 internal staff. Roughly 20,000 HTTP requests a day, peaking at about 5 requests per second around month end. CPU will not be the constraint.

**Batch work.** On the first of the month the invoice job renders about 3,000 PDFs. At about 0.4 s each that is 3,000 × 0.4 s = 1,200 s, or 20 minutes. It must finish before staff start work.

**Storage.**

| Data | Size | Growth |
|---|---|---|
| PostgreSQL database | 6 GB | about 150 MB a month |
| PDFs and uploads | 40 GB in about 400,000 files | about 1 GB a month |
| App logs | about 30 MB a day | rotated, 14 days kept |
| Container image | about 250 MB per tag (illustrative) | 20 tags kept in the registry is 5 GB, less with shared layers |

**Cutover timing.**

- Copying 40 GB of files across the network at an effective 50 MB/s takes 40,000 MB ÷ 50 MB/s = 800 s, about 14 minutes. Too long for the window, so we pre-copy the bulk days ahead and copy only the changes at cutover. A day of changes is about 35 MB, which takes seconds plus the time to scan 400,000 files, around a minute.
- Dumping and restoring a 6 GB database: assume about 10 minutes end to end (illustrative; measure it on the staging run).
- Total window: about 15 minutes of copying plus checks, inside the 30-minute target.

**Build.** A clean image build that compiles Python wheels takes about 4 minutes; with the dependency layer cached, about 40 s. At 10 builds a day that is under 10 CI minutes a day.

**Cost (hypothetical prices).** The new VM with 4 vCPU and 8 GB costs $48 a month. The old VM ($40) runs in parallel for two weeks as the rollback target, then is deleted. Registry storage for 5 GB is under $1 a month.

## API

The interfaces here are the contract between the image and whoever runs it. Writing them down is what makes the app portable.

### The image contract

| Promise | Detail |
|---|---|
| Listens on | TCP port 8000 inside the container |
| Health | `GET /healthz` returns 200 when the process can serve; `GET /readyz` also checks the database |
| Config | Read from environment variables, listed below; nothing hard-coded |
| Secrets | Read from files named by `*_FILE` variables, mounted at `/run/secrets/` |
| Writable paths | Only `/data/media`; the rest of the filesystem may be read-only |
| Logs | One line per event to standard output; nothing written to `/var/log` |
| User | Runs as UID 10001, never root |
| Shutdown | On `SIGTERM`, stops accepting requests and exits within 20 s |
| Jobs | `python manage.py <job>` runs one job and exits with 0 on success |

### Environment variables

| Variable | Example | Old hard-coded value |
|---|---|---|
| `DB_HOST` | `db` | `localhost` |
| `DB_NAME`, `DB_USER` | `invoicer` | `invoicer` |
| `DB_PASSWORD_FILE` | `/run/secrets/db_password` | password in `settings.py` |
| `SECRET_KEY_FILE` | `/run/secrets/secret_key` | key in `settings.py` |
| `MEDIA_ROOT` | `/data/media` | `/var/www/invoicer/media` |
| `SMTP_HOST`, `SMTP_PORT` | `smtp.relay.example.com`, `587` | `localhost`, `25` |
| `APP_TIME_ZONE` | `Europe/London` | the server's local time |

### Operator commands

```bash
# Start or update the stack to a given image tag
APP_TAG=2026.11.30-3f9c2ab docker compose up -d

# Run migrations and one-off jobs with the same image and config
docker compose run --rm app python manage.py migrate
docker compose run --rm app python manage.py generate_invoices --period 2026-11

# Inspect
docker compose ps
docker compose logs --since 15m app
```

## Data model

Containerizing forces every piece of state to declare where it lives. In the old VM, all of these were mixed into one disk.

| Kind | Before (VM) | After (containers) | Backed up |
|---|---|---|---|
| Code and dependencies | `/var/www/invoicer` plus a virtualenv | The image, tagged with date and Git SHA, pinned by digest | Rebuilt from Git |
| Non-secret config | `settings.py` | `app.env` in Git, injected as environment | In Git |
| Secrets | `settings.py` | Files under `/srv/invoicer/secrets/`, mounted as Compose secrets | In a password manager |
| Database | Local PostgreSQL data directory | Named volume `pgdata` | Nightly `pg_dump` off-site |
| PDFs and uploads | `/var/www/invoicer/media` (inside the code!) | Host directory `/srv/invoicer/media`, bind-mounted at `/data/media` | Nightly sync off-site |
| Logs | `/var/log/invoicer/app.log` | stdout, captured by Docker's `json-file` driver with rotation | Not backed up |
| Schedules | `/etc/cron.d/invoicer` and a user crontab | systemd timers in Git | In Git |

The rule behind the table: **an image holds only code, and a container holds no state you cannot throw away.** Anything that must survive `docker compose down` lives in a volume or a bind mount outside the container's writable layer.

```mermaid
flowchart LR
    subgraph Image
        CODE[App code]
        DEPS[Python packages]
        LIBS[System libraries]
    end
    subgraph Host
        MEDIA["/srv/invoicer/media"]
        SEC["/srv/invoicer/secrets"]
        PGV[(pgdata volume)]
    end
    ENV[app.env] --> C[Running container]
    Image --> C
    MEDIA -->|"bind mount rw"| C
    SEC -->|"secret files ro"| C
```

Notice that the container is the only box with arrows coming in from everywhere. It is assembled at start time from a read-only image plus configuration and state supplied by the host. Delete it and nothing is lost.

## High-level design

Before:

```mermaid
flowchart LR
    U[Staff and customers] --> AP[Apache proxy on VM]
    AP --> APP[App process]
    APP --> PG[(Local PostgreSQL)]
    APP --> FS["media/ inside code dir"]
    APP --> MTA["Mail server on localhost:25"]
    CRON[cron] --> APP
```

After:

```mermaid
flowchart LR
    U[Staff and customers] --> PX[proxy container]
    PX --> APP[app container]
    APP --> DB[(db container)]
    APP --> MEDIA["/srv/invoicer/media"]
    APP --> SMTP[External SMTP relay]
    TMR[systemd timers on host] -->|"compose run"| JOB[job container]
    JOB --> DB
    JOB --> MEDIA
```

The main changes, and why each one exists:

- **The proxy** terminates TLS and serves media files directly from a read-only mount, as Apache did before.
- **The app** is the same code with configuration read from the environment.
- **The database** runs from an official PostgreSQL image with data in a named volume. Moving to a new major version happens here, through dump and restore, because a data directory cannot be reused across major versions.
- **Jobs** run as short-lived containers from the same image, started by systemd timers on the host. They share the app's config and secrets because Compose defines them once.
- **Mail** goes to an external SMTP relay. Inside a container, `localhost` is the container itself, so the old `localhost:25` setting would quietly fail.

Here is the Compose file:

```yaml
# /srv/invoicer/compose.yaml
name: invoicer

x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "5"

services:
  proxy:
    image: nginx:1.30-alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/invoicer.conf:/etc/nginx/conf.d/default.conf:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
      - /srv/invoicer/media:/srv/media:ro
    depends_on:
      app:
        condition: service_healthy
    restart: unless-stopped
    logging: *default-logging

  app:
    image: registry.example.com/invoicer:${APP_TAG:?set APP_TAG}
    env_file: ./app.env
    environment:
      DB_PASSWORD_FILE: /run/secrets/db_password
      SECRET_KEY_FILE: /run/secrets/secret_key
    secrets:
      - db_password
      - secret_key
    volumes:
      - /srv/invoicer/media:/data/media
    read_only: true
    tmpfs:
      - /tmp
    init: true
    stop_grace_period: 20s
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 20s
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped
    logging: *default-logging

  db:
    image: postgres:16
    environment:
      POSTGRES_USER: invoicer
      POSTGRES_DB: invoicer
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets:
      - db_password
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U invoicer -d invoicer"]
      interval: 5s
      timeout: 3s
      retries: 10
    restart: unless-stopped
    logging: *default-logging

secrets:
  db_password:
    file: ./secrets/db_password
  secret_key:
    file: ./secrets/secret_key

volumes:
  pgdata:
```

A few lines deserve a comment. There is no top-level `version:` key: the Compose Specification made it obsolete, and current Compose ignores it with a warning. `depends_on` with `condition: service_healthy` makes the app wait for the database health check instead of just the database container's start. `init: true` runs a tiny init process as PID 1, which forwards signals and reaps child processes; the app's worker processes are otherwise orphaned on shutdown. `read_only: true` with a `tmpfs` for `/tmp` proves the image contract: if the app tries to write anywhere except `/data/media`, it fails loudly in staging instead of silently filling the container layer in production.

The database has no `ports:` entry. Only containers on the project's default network can reach it, by the name `db`.

## Deep dives

### Inventory: find everything the app touches

Legacy systems break in migration because of things nobody wrote down. Before writing a Dockerfile, spend half a day listing what the running machine actually does. The tools are the ones from earlier lessons:

```anim
{
  "type": "terminal",
  "title": "Inventory the old VM",
  "frames": [
    { "lines": ["$ sudo ss -ltnp"], "caption": "Start with every listening socket." },
    { "lines": ["$ sudo ss -ltnp", "LISTEN 0 128 127.0.0.1:8000 0.0.0.0:* users:((\"gunicorn\",pid=912,fd=5))", "LISTEN 0 244 127.0.0.1:5432 0.0.0.0:* users:((\"postgres\",pid=640,fd=6))", "LISTEN 0 100 127.0.0.1:25 0.0.0.0:* users:((\"master\",pid=1201,fd=13))"], "caption": "App, database, and a local mail server nobody mentioned. Output trimmed." },
    { "lines": ["$ ls /etc/cron.d/ && sudo crontab -l -u www-data", "invoicer", "*/15 * * * * cd /var/www/invoicer && venv/bin/python manage.py send_queued_mail"], "caption": "One cron file plus a hidden per-user crontab." },
    { "lines": ["$ sudo find / -xdev -user www-data -newermt '1 day ago' -type f | head -3", "/var/www/invoicer/media/invoices/2026/11/INV-48213.pdf", "/var/www/invoicer/tmp/render-77d1.html", "/var/log/invoicer/app.log"], "caption": "Files written in the last day show every writable path." },
    { "lines": ["$ grep -nE 'PASSWORD|HOST|/var/' /var/www/invoicer/invoicer/settings.py", "41:    'PASSWORD': 'hunter2-prod',", "44:EMAIL_HOST = 'localhost'", "52:MEDIA_ROOT = '/var/www/invoicer/media'"], "caption": "Hard-coded secrets, hosts and paths that must become config." }
  ]
}
```

Notice that each command found something the requirements did not list: a mail server, a second crontab, a `tmp/` directory inside the code tree. Write each finding into a checklist with an owner and a decision. A good inventory covers:

- **Listening sockets and outbound connections** (`ss -tnp` while the app runs): what it serves and what it calls.
- **Scheduled work**: `/etc/cron.d/`, `/etc/crontab`, every user's crontab, systemd timers (`systemctl list-timers`).
- **Writable paths**: files changed recently, plus `lsof -p <pid>` for open files.
- **System packages the app needs**: libraries loaded by the process (`/proc/<pid>/maps`), fonts, command-line tools it shells out to.
- **Environment and locale**: time zone, `LANG`, ulimits. A container defaults to UTC and a minimal locale.

Change the old code first, on the old VM, so that every hard-coded value reads from the environment with the old value as the default:

```python
# settings.py: read config from the environment, defaulting to the old values
import os

def read_secret(name, default=None):
    path = os.environ.get(name + "_FILE")
    if path:
        with open(path) as f:
            return f.read().strip()
    return os.environ.get(name, default)

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": os.environ.get("DB_HOST", "localhost"),
    "NAME": os.environ.get("DB_NAME", "invoicer"),
    "USER": os.environ.get("DB_USER", "invoicer"),
    "PASSWORD": read_secret("DB_PASSWORD"),
}}
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", "/var/www/invoicer/media")
EMAIL_HOST = os.environ.get("SMTP_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("SMTP_PORT", "25"))
TIME_ZONE = os.environ.get("APP_TIME_ZONE", "Europe/London")
```

Deploy that to the old VM, with the password moved to an environment file. Nothing changes in behaviour, but the app is now configurable. This is the most valuable single step, because it is small, testable and reversible.

### Building the image

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libpq-dev \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r /tmp/requirements.txt

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends libpq5 libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --gid 10001 app \
 && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
WORKDIR /app
COPY . .
USER app
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "invoicer.wsgi"]
```

Design choices to defend:

- **The runtime version is a separate change.** The old VM ran an end-of-life Python. The team upgraded to Python 3.12 on a branch first, got the test suite green, and only then containerized. Changing the runtime and the packaging at the same time makes every failure ambiguous.
- **Multi-stage build.** Compilers and header files live only in the build stage. The final image keeps the runtime libraries (`libpq5`, the text-rendering libraries the PDF library needs, fonts). In this example that takes the image from about 1.1 GB to about 250 MB (illustrative).
- **Fonts are a dependency.** The PDF renderer uses whatever fonts are installed. A slim image has almost none, so invoices render with different glyph widths and line breaks. The parity test (below) catches this; installing the same font family as the old VM fixes it.
- **Exec-form `CMD`.** The JSON array form runs Gunicorn directly, so it receives `SIGTERM`. The shell form would wrap it in `/bin/sh -c`, which does not forward signals, and every stop would wait for the 20 s grace period and end in `SIGKILL`.
- **`.dockerignore`** excludes `media/`, `venv/`, `.git/` and `*.log`. Without it, the first build copies 40 GB of PDFs into the build context.

### Files, ownership and volumes

The 400,000 existing files are owned by `www-data`, which is UID 33 on Debian and Ubuntu. The container runs as UID 10001. A bind mount passes numeric IDs through unchanged, so the container user cannot write to the files. Uploads fail with `Permission denied`, but only on the write path, which the smoke test may not exercise.

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `chown -R 10001:10001 /srv/invoicer/media` once on the new host | Clean, explicit UID | A one-time pass over 400,000 files, a few minutes | You control the new host (this design) |
| Run the container as UID 33 | No file changes | Ties the image to one distribution's UID numbering | Short-term bridge only |
| Named volume with data copied in | Docker manages the path | Harder to inspect and back up from the host; still needs correct ownership | You never need host access to the files |
| Object storage | No shared disk; enables more hosts later | App code change; new failure modes | The next project, not this one |

We pre-copy with `rsync -a --numeric-ids` to the new host days ahead, then `chown` once. The final sync at cutover uses `rsync -a --numeric-ids --chown=10001:10001` so new files arrive with the right owner.

The proxy mounts the same directory read-only. Only the app and jobs may write.

### Scheduled jobs without double billing

The old cron entries ran in the server's local time zone. A container's default is UTC. If you move `0 1 1 * *` into a container unchanged, the monthly invoice run moves by an hour, or by two during summer time, and may now run on the last day of the previous month. That is the kind of bug that ships to every customer at once.

Options for running jobs:

| Option | Gains | Costs |
|---|---|---|
| Cron daemon inside the app container | Familiar | Every app replica runs every job; cron runs as PID 1 and loses environment variables |
| A dedicated scheduler container (a cron-compatible tool built for containers) | Lives in Compose | Must ensure exactly one instance; another component to learn |
| Host systemd timers that call `docker compose run --rm` (this design) | One instance by construction; explicit time zone; logs in journald; missed runs catch up | Schedule lives on the host, not in Compose |

Here is the monthly job as a timer and service pair:

```ini
# /etc/systemd/system/invoicer-monthly.timer
[Unit]
Description=Generate monthly invoices

[Timer]
OnCalendar=*-*-01 01:00:00 Europe/London
Persistent=true

[Install]
WantedBy=timers.target
```

```ini
# /etc/systemd/system/invoicer-monthly.service
[Unit]
Description=Generate monthly invoices
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
WorkingDirectory=/srv/invoicer
EnvironmentFile=/srv/invoicer/deploy.env
ExecStart=/usr/bin/docker compose run --rm app python manage.py generate_invoices --period last-month
```

The time zone is written into `OnCalendar`, so it no longer depends on the host's setting. `Persistent=true` runs a missed job after the host was down. systemd will not start a second copy of a oneshot service while the first is still running, so a slow run cannot overlap the next trigger. `deploy.env` holds `APP_TAG`, so jobs always use the same image as the app.

The timer prevents overlap, but it cannot prevent the worst case: **both the old VM and the new host running the job during the migration.** Two defences:

1. Make the job idempotent. Add a unique constraint on `(customer_id, period)` to the invoices table, so a second run inserts nothing. This also protects against a human re-running it by hand.
2. Disable the timers on the new host until cutover, and remove the old crontab as a scripted step of the cutover itself.

```mermaid
sequenceDiagram
    participant Op as Operator
    participant Old as Old VM
    participant New as New host
    participant DNS
    Op->>DNS: Lower TTL to 60 s (two days before)
    Op->>Old: Maintenance page on, stop app, remove crontab
    Op->>New: Final rsync of media, dump and restore database
    Op->>New: docker compose up -d, check readyz
    Op->>New: Smoke test, compare invoice totals
    Op->>DNS: Point name at new host
    Op->>New: Enable systemd timers
    Note over Old: Kept powered off but intact for 2 weeks
```

Read the order carefully. Cron moves last, after traffic has moved and the new host has passed its checks. At no moment can both machines run the monthly job.

## Bottlenecks and failure modes

| Failure | Symptom | Prevention or fix |
|---|---|---|
| App sends mail to `localhost:25` inside the container | No error page; emails silently queue or fail | Inventory finds the local mail server; `SMTP_HOST` points to a relay; staging test sends a real email |
| UID mismatch on bind mount | Uploads fail with `Permission denied`; reads work | `chown` once; `rsync --chown`; write test in the smoke checklist |
| Cron time zone shift | Monthly job runs at the wrong hour or on the wrong day | Time zone in `OnCalendar`; `APP_TIME_ZONE` in the app |
| Job runs on both hosts | Customers billed twice | Unique constraint on `(customer_id, period)`; scripted crontab removal |
| Missing fonts | Invoices render with different layout | Install fonts; parity test renders last month's invoices and compares totals and page counts |
| Container log growth | Disk fills over months | `json-file` with `max-size` and `max-file`, or the `local` driver |
| Shell-form `CMD` | Every stop waits 20 s, then kills mid-request | Exec form plus `init: true` |
| Secret file unreadable | App fails at start with a permission error | Compose bind-mounts secret files with host permissions; make them readable by the container UID, for example group-owned with mode 0440 |
| Database version jump | Subtle query or extension differences | Restore into staging first; run the full test suite against it |

The failure to fear most is the silent one. A crash is obvious. Mail that never leaves, or a job that runs an hour late, can go unnoticed for weeks. The fix is a smoke checklist that exercises every side effect at least once: send an email, upload a file, run each job by hand in staging.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Containers with Compose on a new VM (this design) | Rebuildable from Git, same image everywhere, OS upgrades become easy | Learning Docker; new failure modes like UID and signal handling | The app is stable but its host is a liability |
| Rebuild the VM by script without containers | Fewer new concepts | Dependencies still installed on the host; drift returns | The team has no container experience and little time |
| Lift and shift the VM image to a new host | Fastest | Copies every problem; still unpatched | Only as an emergency stopgap |
| Rewrite as a new service | Clean design | Months of work, new bugs, feature freeze | The old code cannot be maintained at all |
| Database in a container (this design) versus managed database | Container keeps everything in one file; managed service gives backups and failover | Container makes you own backups and upgrades | Small data, one host, with tested dumps |

There is a strong argument for putting the database in a managed service rather than a container, and it gets stronger as data grows. We keep it in a container here because the data is small, the backup and restore drill is proven, and it keeps the whole system in one Compose file the team can run on a laptop.

## Evolution

**At 10× (1,200 customers, about 30,000 invoices a month).** The monthly job now takes 30,000 × 0.4 s = 12,000 s, over 3 hours. Split it into a queue of per-customer tasks and run several worker containers in parallel; the unique constraint keeps it safe to retry. Move media to object storage so that more than one host can serve files. Move the database to a managed service with point-in-time recovery. Images are now built and scanned in CI and pinned by digest in the deploy file.

**At 100×.** The app runs as several replicas behind a load balancer on more than one host, which means Compose on one machine is no longer enough. Either several hosts with a simple deploy tool, or an orchestrator. Scheduled jobs become orchestrator jobs with a concurrency policy that forbids overlap. Logs and metrics go to a central system.

What carries forward unchanged: the image contract, configuration from the environment, state outside the image, and idempotent jobs. That is why getting them right now pays off.

## Interview walkthrough

The prompt usually sounds like: "We have an old app on a hand-built server. Move it into containers without breaking it." The interviewer is testing whether you look before you leap. Candidates who start with a Dockerfile usually miss the cron jobs and the local files.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | What the app does; what breaks the business if it goes wrong (double billing); downtime allowed; who knows the system |
| 5–12 | Inventory | Sockets, cron, writable paths, hard-coded config, local services like mail; how you would find each one |
| 12–16 | Estimates | Traffic is tiny; batch job length; 40 GB of files means pre-copy plus delta; cutover window |
| 16–22 | Contract and state | The image contract; env variables; table of state before and after |
| 22–30 | Design | Compose file shape: proxy, app, db, jobs via timers; external SMTP |
| 30–40 | Deep dives | Pick two: UID and bind mounts; jobs without double runs and time zones; signal handling; parity testing |
| 40–45 | Cutover and rollback | Sequence with the old crontab removed first and new timers enabled last; old VM kept two weeks; what changes at 10× |

Likely follow-ups:

- **"How do you know the new system behaves the same?"** Restore last month's data into staging, run the invoice job, and compare invoice count, totals and PDF page counts with what the old system produced. Exercise every side effect from the inventory once.
- **"How would you roll back an hour after cutover?"** Stop the new stack, dump the new database and restore it into the old VM's PostgreSQL, rsync new files back, point DNS back. After the first day, rolling forward with a fix is usually safer than moving data backward.
- **"Why not run cron inside the container?"** Each replica would run every job; the cron daemon would be PID 1 and would not pass the container environment to jobs by default. A single scheduler outside the replicas is simpler to reason about.

## Further reading

- [Compose Specification](https://docs.docker.com/reference/compose-file/): the reference for services, health checks, `depends_on` conditions, secrets and volumes.
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/): exec form versus shell form, `USER`, `COPY --from` and other instructions used here.
- [Multi-stage builds](https://docs.docker.com/build/building/multi-stage/): how to keep compilers out of the final image.
- [JSON File logging driver](https://docs.docker.com/engine/logging/drivers/json-file/): the default driver and its rotation options.
- [The Twelve-Factor App](https://12factor.net/): the reasoning behind config in the environment, logs as streams and disposable processes.
- [systemd.timer manual](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html): `OnCalendar`, time zones and `Persistent=`.
