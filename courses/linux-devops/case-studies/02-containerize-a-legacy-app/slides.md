---
title: "Containerize a legacy app"
subtitle: "Case study 2: inventory first, Dockerfile second"
---

<!-- layout: title -->
# Containerize a legacy app
Move an old app into containers without losing a file or billing anyone twice

???
This case study moves a ten-year-old invoicing app from a hand-built server into containers. The hard part is not the Dockerfile. The hard part is everything the old machine does that nobody wrote down.

---

<!-- layout: bullets -->
# What the old server hides
- PDFs written into `media/` inside the code directory
- Three cron jobs, one bills customers monthly
- Passwords and hosts hard-coded in `settings.py`
- Mail sent through a server on `localhost:25`
- Logs in `/var/log`, rotated by a forgotten rule

???
Each of these breaks in a container in a different way. Local files vanish with the container. Cron runs in the wrong time zone. And localhost inside a container is the container itself, so mail quietly stops.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **5 req/s** at peak: traffic is not the problem
- **40 GB** in 400,000 files to move
- **20 min** monthly job: 3,000 PDFs at 0.4 s
- **Under 30 min** cutover window, pre-copy plus delta

???
Copying forty gigabytes at fifty megabytes per second takes about fourteen minutes, too long for the window. So we pre-copy days ahead and move only the changes at cutover. The database dump and restore takes about ten more minutes.

---

<!-- layout: anim -->
# Inventory the old VM
```anim
{
  "type": "terminal",
  "title": "Inventory the old VM",
  "frames": [
    { "lines": ["$ sudo ss -ltnp"], "caption": "List every listening socket." },
    { "lines": ["$ sudo ss -ltnp", "LISTEN 0 128 127.0.0.1:8000 0.0.0.0:* users:((\"gunicorn\",pid=912,fd=5))", "LISTEN 0 100 127.0.0.1:25 0.0.0.0:* users:((\"master\",pid=1201,fd=13))"], "caption": "A local mail server nobody mentioned. Output trimmed." },
    { "lines": ["$ sudo crontab -l -u www-data", "*/15 * * * * cd /var/www/invoicer && venv/bin/python manage.py send_queued_mail"], "caption": "A hidden per-user crontab." },
    { "lines": ["$ grep -nE 'PASSWORD|HOST' /var/www/invoicer/invoicer/settings.py", "41:    'PASSWORD': 'hunter2-prod',", "44:EMAIL_HOST = 'localhost'"], "caption": "Hard-coded values that must become config." }
  ]
}
```

???
First, sockets show the app, the database and a surprise mail server. Second, a per-user crontab that the cron.d file did not mention. Third, hard-coded secrets and hosts. Every finding goes into a checklist with an owner and a decision.

---

<!-- layout: bullets -->
# The image contract
- Listens on **8000**; `/healthz` and `/readyz`
- Config from environment; secrets from `*_FILE` paths
- Writes only to `/data/media`; root filesystem read-only
- Logs to stdout; runs as **UID 10001**
- Exits cleanly on `SIGTERM` within 20 s

???
This contract is what makes the app portable. Any runtime that honours it can run the image. We enforce the writable-path rule with read_only true in Compose, so a stray write fails in staging instead of hiding in production.

---

<!-- layout: code -->
# Step one: config with old defaults
```python
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": os.environ.get("DB_HOST", "localhost"),
    "PASSWORD": read_secret("DB_PASSWORD"),
}}
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", "/var/www/invoicer/media")
EMAIL_HOST = os.environ.get("SMTP_HOST", "localhost")
TIME_ZONE = os.environ.get("APP_TIME_ZONE", "Europe/London")
```

???
Deploy this to the old VM first. Behaviour does not change, because every default is the old value. But now the app is configurable, and that small reversible step makes the container move possible.

---

<!-- layout: diagram -->
# After: Compose on a new host
```mermaid
flowchart LR
    U[Users] --> PX[proxy]
    PX --> APP[app]
    APP --> DB[(db)]
    APP --> M["/srv/invoicer/media"]
    APP --> S[SMTP relay]
    T[systemd timers] -->|"compose run"| J[job]
    J --> DB
```
Jobs are short-lived containers from the same image.

???
The proxy terminates TLS and serves media read-only. The app reads config from the environment. The database runs from an official image with data in a named volume. Jobs start from host timers, so exactly one copy runs.

---

<!-- layout: code -->
# Compose: the app service
```yaml
app:
  image: registry.example.com/invoicer:${APP_TAG:?set APP_TAG}
  env_file: ./app.env
  secrets: [db_password, secret_key]
  volumes:
    - /srv/invoicer/media:/data/media
  read_only: true
  tmpfs: [/tmp]
  init: true
  depends_on:
    db:
      condition: service_healthy
```

???
No version key: the Compose Specification made it obsolete. The app waits for the database health check, not just its start. init true adds a tiny PID 1 that forwards signals and reaps child processes.

---

<!-- layout: compare -->
# Bind mount ownership
## The problem
- Old files owned by UID **33** (www-data)
- Container runs as UID **10001**
- Writes fail, reads still work
## The fix
- `chown -R 10001:10001` once on the new host
- Final sync with `rsync --chown=10001:10001`
- Smoke test includes an upload

???
Bind mounts pass numeric IDs straight through. The failure only shows on the write path, which a quick smoke test may never touch. Fix ownership once on the new host and make an upload part of the checklist.

---

<!-- layout: code -->
# Jobs: host timer, explicit time zone
```ini
[Timer]
OnCalendar=*-*-01 01:00:00 Europe/London
Persistent=true

[Service]
Type=oneshot
WorkingDirectory=/srv/invoicer
ExecStart=/usr/bin/docker compose run --rm app python manage.py generate_invoices --period last-month
```

???
Containers default to UTC, so a copied cron line would shift by an hour or two. Writing the time zone into OnCalendar removes that risk. systemd will not start a second copy while one runs, and Persistent catches runs missed during downtime.

---

<!-- layout: statement -->
# Make the billing job idempotent
A unique constraint on customer and period turns a second run into a no-op

???
Timers stop overlap on one host, but they cannot stop two hosts running the same job during migration. A unique constraint makes a second run insert nothing. It also protects against a person re-running the job by hand.

---

<!-- layout: diagram -->
# Cutover order
```mermaid
sequenceDiagram
    participant Op as Operator
    participant Old as Old VM
    participant New as New host
    Op->>Old: Stop app, remove crontab
    Op->>New: Final rsync, restore database
    Op->>New: compose up, smoke test
    Op->>New: Switch DNS, then enable timers
```
Scheduled jobs move last.

???
DNS TTL was lowered two days earlier, so the switch is quick. The old crontab goes first and the new timers come last. At no moment can both machines run the monthly job. The old VM stays intact for two weeks as a rollback target.

---

<!-- layout: bullets -->
# Silent failures to test for
- Mail to `localhost:25` goes nowhere
- Missing fonts change invoice layout
- Unbounded container logs fill the disk
- Shell-form `CMD` ignores `SIGTERM`
- Secret files unreadable by the container user

???
Crashes are easy to notice. These failures are quiet and can last weeks. The cure is a smoke checklist that exercises every side effect once: send an email, upload a file, render last month's invoices and compare totals.

---

<!-- layout: quiz -->
# Why move the old crontab before enabling the new timers?
- Timers cannot run while cron is installed
- So the monthly job can never run on both hosts (correct)
- Because Compose needs cron removed to start
- To free memory on the old VM

???
The danger is double billing. Removing the old schedule first and enabling the new one last guarantees only one machine can ever run the job. The idempotency constraint is the second line of defence.

---

<!-- layout: recap -->
# Recap
- Inventory sockets, schedules, writable paths and config first
- Make config come from the environment, on the old VM
- Images hold code; state lives in volumes and mounts
- Fix UIDs, signals, fonts and log rotation deliberately
- Jobs run once: host timers plus idempotent writes
- Cut over with jobs last and a two-week rollback target

???
A legacy migration succeeds when nothing surprising happens. That comes from looking before writing any Dockerfile. The contract and the state table you build here carry forward to any later platform.
