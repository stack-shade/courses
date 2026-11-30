---
title: "Deploy a web app on a single server"
slug: "01-single-server-web-app"
number: 1
level: "beginner"
summary: "Take an app from a laptop to a hardened server with a service unit, a reverse proxy, TLS, logs, backups and updates, and know exactly where one box stops being enough."
afterLesson: "15-deploying-to-a-server"
estimatedMinutes: 45
status: "review"
sources:
  - title: "systemd.service manual page"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html"
  - title: "systemd.exec manual page (sandboxing options)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html"
  - title: "Nginx documentation: ngx_http_proxy_module"
    url: "https://nginx.org/en/docs/http/ngx_http_proxy_module.html"
  - title: "Certbot documentation"
    url: "https://eff-certbot.readthedocs.io/"
  - title: "Gunicorn documentation: deploying with systemd"
    url: "https://gunicorn.org/deploy/"
  - title: "PostgreSQL documentation: pg_dump"
    url: "https://www.postgresql.org/docs/current/app-pgdump.html"
---

## The problem

A two-person team has built a note-taking web app. It runs fine on a laptop with `python app.py`. Now 300 paying customers want to use it, and the team has one rented virtual machine, a domain name and a weekend.

The tempting move is to copy the code to the server, start it inside `tmux`, open port 8000 and go to bed. That works until one of these things happens, and each one happens in the first month:

- The server reboots for a kernel update, and the app does not come back.
- The app crashes at 2 a.m. on an unhandled exception and stays down until someone wakes up.
- A bot finds port 22 open with password login and starts guessing.
- The TLS certificate expires after 90 days because nobody renewed it.
- The disk fills with logs and the database refuses writes.
- Someone deploys a broken build and there is no quick way back.
- The disk dies and there is no backup.

This case study designs the boring, correct version: one server, run so that a reboot, a crash, a bad deploy or a lost disk is a short inconvenience instead of a lost business. It pulls together [SSH and remote access](../../lessons/11-ssh-and-remote-access/index.md), [DNS, HTTP and TLS](../../lessons/12-dns-http-and-tls/index.md), [Reverse proxies and Nginx](../../lessons/13-reverse-proxies-and-nginx/index.md), [Firewalls and server hardening](../../lessons/14-firewalls-and-hardening/index.md) and [Deploying to a server](../../lessons/15-deploying-to-a-server/index.md).

A single server is not a toy architecture. Many products run on one well-managed machine for years. The skill is knowing what it can carry, how it fails, and what you would change first when it is no longer enough.

## Requirements

### Functional requirements

- Serve the web app and its JSON API over HTTPS at `notes.example.com`.
- Redirect plain HTTP to HTTPS.
- Serve static files (CSS, JavaScript, images) without going through the app.
- Store data in PostgreSQL on the same machine.
- Let the team deploy a new version with one command, and roll back with one command.

### Out of scope

- High availability across machines. One server means a hardware failure is downtime. We will make recovery fast instead of making failure impossible.
- Containers and orchestration. Those come in later case studies. Here everything runs as plain Linux processes so you can see each moving part.

### Non-functional requirements

| Requirement | Target | Why this number |
|---|---|---|
| Availability | 99.5% per month (about 3.6 hours of downtime allowed) | Realistic for one machine with planned reboots |
| Recovery point (RPO) | At most 24 hours of data lost if the disk dies; 5 minutes is a stretch goal | Nightly dump is cheap; WAL archiving is the upgrade |
| Recovery time (RTO) | Under 2 hours to rebuild on a new server | A written runbook and scripted setup make this possible |
| Deploy | Under 2 minutes, at most a few seconds of slowed requests | Small team ships several times a week |
| Rollback | Under 30 seconds | Previous release stays on disk |
| Security | No password SSH, only ports 22, 80 and 443 reachable, patches applied within a day | Removes the most common attack paths |

Say the availability and recovery targets out loud in a review. They decide almost everything else. A team that needs 99.95% must not use one server, and nothing in this design changes that.

## Estimates

All numbers here are illustrative assumptions for a small product. Change them for your own case and redo the arithmetic.

**Traffic.** 300 customers, about 100 active on a busy day. Each active user makes about 400 requests a day (page loads, API calls, autosave every few seconds while typing).

- 100 users × 400 requests = 40,000 requests per day.
- Average: 40,000 ÷ 86,400 s ≈ 0.5 requests per second.
- Peak: assume most use happens in 4 working hours with a 5× burst factor. 40,000 ÷ 14,400 s × 5 ≈ 14 requests per second.

**App capacity.** Assume a median request takes 20 ms of app time and the slowest 1% take 200 ms. With 3 synchronous worker processes, one worker serves about 1 ÷ 0.02 = 50 requests per second at the median. Three workers give roughly 150 requests per second before queueing. Peak is about 14, so we have about 10× headroom. The server is not the bottleneck; mistakes are.

**Host size.** 2 vCPU and 4 GB of RAM:

| Process | Memory (illustrative) |
|---|---|
| 3 app workers at about 120 MB each | 360 MB |
| PostgreSQL shared buffers plus connections | about 1.2 GB |
| Nginx | about 20 MB |
| Operating system, journald, page cache | the rest, about 2.4 GB |

The page cache matters: the database reads mostly from memory as long as the hot data fits.

**Storage.** Each user stores about 2 MB of notes. 300 users × 2 MB = 600 MB of table data, about 1.5 GB with indexes and bloat. Logs: one access-log line is about 250 bytes, so 40,000 lines a day is 10 MB a day. With 14 days kept and compression, logs stay under 200 MB. An 80 GB disk is plenty, and we will still alert at 80% full.

**Backups.** A compressed custom-format dump of 1.5 GB of data might be around 300 MB (illustrative; compression varies). 30 daily copies is 9 GB in object storage.

**Cost (hypothetical prices).**

| Item | Hypothetical monthly price |
|---|---|
| VM with 2 vCPU, 4 GB, 80 GB disk | $24 |
| Object storage, 10 GB of backups | $0.25 |
| Domain name | about $1 |
| TLS certificate from a free ACME authority | $0 |
| Total | about $25 a month |

The point of this table is scale, not the exact figures: the whole system costs less than one hour of an engineer's time per month. Spend effort on reliability and recovery, not on shaving the bill.

## API

Infrastructure has interfaces too. Write them down, because they are what scripts, monitors and teammates depend on.

### Public endpoints

| Endpoint | Purpose | Who calls it |
|---|---|---|
| `GET /` and app pages | The product | Browsers |
| `/api/v1/...` | JSON API | The web front end |
| `/static/...` | CSS, JS, images, served by Nginx from disk | Browsers |
| `/.well-known/acme-challenge/...` | Proves domain control for certificate issue | The certificate authority |

### Health checks

Two endpoints, with different meanings:

- `GET /healthz` returns `200` with `{"status":"ok"}` if the process is up and can answer. It does not touch the database. Use it to ask "is the process alive?"
- `GET /readyz` returns `200` only if the app can also run `SELECT 1` against PostgreSQL within 500 ms; otherwise `503`. Use it after a deploy to ask "can this version serve real traffic?"

An external uptime checker calls `https://notes.example.com/readyz` every minute from outside the server. A check that runs on the same box cannot tell you that the box is gone.

### Operator commands

These commands are the deploy and operations contract. Anyone on the team should be able to run them from a runbook:

```bash
# Deploy a specific commit, then roll back to the previous release
./deploy.sh 3f9c2ab
./deploy.sh --rollback

# Service control
sudo systemctl status notes
sudo systemctl restart notes
sudo journalctl -u notes --since "15 min ago"

# Proxy control: always test before reload
sudo nginx -t && sudo systemctl reload nginx

# Certificate check (dry run against the staging authority)
sudo certbot renew --dry-run
```

## Data model

On a single server, "data" means more than database rows. Five kinds of state live on this machine, and each one needs a decision about where it lives, who owns it and whether it is backed up.

| Kind | Path | Owner | Backed up? | Rebuilt from |
|---|---|---|---|---|
| Config (non-secret) | `/etc/nginx/sites-available/notes`, `/etc/systemd/system/notes.service` | root | In Git | The infra repo |
| Secrets | `/etc/notes/notes.env` (mode 0640, group `notes`) | root | In a password manager or secret store | Manual re-entry, documented |
| Release artifacts | `/srv/notes/releases/<timestamp>-<sha>/` | `deploy` | No | Rebuild from Git tag |
| Current release pointer | `/srv/notes/current` (a symlink) | `deploy` | No | Deploy script |
| Database | `/var/lib/postgresql/` | `postgres` | Nightly dump to object storage | Restore from dump |
| User uploads | `/var/lib/notes/uploads/` | `notes` | Nightly sync to object storage | Restore from sync |
| Logs | journald for the app, `/var/log/nginx/` for the proxy | root | No, 14 days local | Not needed |
| TLS certificates | `/etc/letsencrypt/` | root | No | Re-issue in one command |

Two rules come out of this table. First, the app never writes inside its release directory, so releases are disposable. Second, everything that is not disposable (the database and uploads) is backed up off the machine, and everything that is disposable can be rebuilt from Git.

The secrets file is a plain `KEY=value` file that systemd reads:

```ini
# /etc/notes/notes.env  (owner root:notes, mode 0640)
DATABASE_URL=postgresql://notes@/notes?host=/var/run/postgresql
SECRET_KEY=replace-with-64-random-bytes-from-a-secret-store
UPLOAD_DIR=/var/lib/notes/uploads
```

The database connects over the local Unix socket with peer authentication, so the app's database user needs no password at all.

## High-level design

```mermaid
flowchart LR
    U[Browser] -->|"HTTPS 443"| FW[Firewall]
    FW --> NX[Nginx]
    NX -->|static files| ST["/srv/notes/current/static"]
    NX -->|"Unix socket"| APP["App workers (systemd)"]
    APP --> PG[(PostgreSQL)]
    APP --> UP["/var/lib/notes/uploads"]
    BK["Backup timer"] --> PG
    BK --> OBJ[(Object storage)]
    OPS[Operator] -->|"SSH keys only"| FW
```

Read it from left to right. Only the firewall faces the internet, and it lets through three ports. Nginx terminates TLS, serves static files itself and passes everything else to the app over a Unix socket that only local processes can reach. The app runs as an unprivileged `notes` user under systemd, which restarts it on crash and starts it on boot. PostgreSQL listens only on the local socket. A systemd timer dumps the database every night and ships the dump off the machine.

Notice what is missing: no port 8000 open to the world, no database port open to the world, no process started by hand.

The layers each have one job:

| Layer | Job | If it fails |
|---|---|---|
| Firewall | Drop everything except 22, 80, 443 | Fail closed: nothing reachable |
| Nginx | TLS, redirects, static files, buffering slow clients, request limits | All requests fail; restarted by systemd |
| systemd | Start on boot, restart on crash, sandbox the process, collect logs | Machine-level problem |
| App | Business logic | Nginx returns 502 until systemd restarts it |
| PostgreSQL | Durable data | `/readyz` returns 503; the app shows an error page |

## Deep dives

### Running the app as a service

The process supervisor is the single most important piece. It turns "a program someone started" into "a service the machine is responsible for".

We use socket activation: systemd owns the listening socket and passes it to the app. The socket stays open while the app restarts, so new connections wait in the kernel's listen queue for a second instead of getting "connection refused". This is how a single server deploys with only slowed requests rather than errors. The WSGI server in this example, Gunicorn, documents this setup; most application servers have an equivalent.

```ini
# /etc/systemd/system/notes.socket
[Unit]
Description=Notes app socket

[Socket]
ListenStream=/run/notes.sock
SocketUser=www-data
SocketMode=0600

[Install]
WantedBy=sockets.target
```

```ini
# /etc/systemd/system/notes.service
[Unit]
Description=Notes web app
Requires=notes.socket
After=network.target postgresql.service

[Service]
Type=notify
NotifyAccess=main
User=notes
Group=notes
WorkingDirectory=/srv/notes/current
EnvironmentFile=/etc/notes/notes.env
ExecStart=/srv/notes/current/venv/bin/gunicorn --workers 3 --timeout 30 app:app
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=20
Restart=on-failure
RestartSec=2

# Sandboxing: the process sees a read-only system
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
StateDirectory=notes

[Install]
WantedBy=multi-user.target
```

What each group of lines buys you:

- `Restart=on-failure` with `RestartSec=2` brings the app back after a crash in about two seconds. systemd also rate-limits restarts (by default, several failures within a short window put the unit in a failed state), so a crash loop does not spin forever. Pair that with an alert.
- `User=notes` means a bug in the app cannot write to `/etc` or read other users' files. Create the user with `useradd --system --no-create-home --shell /usr/sbin/nologin notes`.
- `ProtectSystem=strict` mounts the whole filesystem read-only for this process, except paths you list with `ReadWritePaths=`. `StateDirectory=notes` creates `/var/lib/notes` owned by the service user and keeps it writable, so no extra path is needed. A compromised process cannot drop a binary into `/usr/local/bin`.
- `TimeoutStopSec=20` gives in-flight requests time to finish on `SIGTERM` before systemd sends `SIGKILL`.

Enable both units once:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now notes.socket notes.service
```

You can check how exposed a unit is with `systemd-analyze security notes.service`, which scores each sandboxing option. Treat the score as a checklist, not a goal: some options break some apps.

### Nginx, TLS and the edge

Nginx does the work that the app should not: TLS, redirects, static files and protection from slow clients. A client on a bad mobile link that uploads 5 MB at 20 KB/s would hold one of our three app workers for over four minutes. Nginx buffers the whole request first and hands it to the app in milliseconds.

```nginx
# /etc/nginx/sites-available/notes
server {
    listen 80;
    listen [::]:80;
    server_name notes.example.com;

    location /.well-known/acme-challenge/ {
        root /var/www/acme;
    }
    location / {
        return 301 https://$host$request_uri;
    }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name notes.example.com;

    ssl_certificate     /etc/letsencrypt/live/notes.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/notes.example.com/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000" always;

    client_max_body_size 10m;

    location /static/ {
        alias /srv/notes/current/static/;
        expires 7d;
    }

    location / {
        proxy_pass http://unix:/run/notes.sock;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
    }
}
```

The `http2 on;` directive needs Nginx 1.25.1 or newer. On older versions, write `listen 443 ssl http2;` instead.

Certificates come from an ACME certificate authority. The HTTP challenge works like this:

```mermaid
sequenceDiagram
    participant C as Certbot on server
    participant CA as ACME authority
    participant N as Nginx port 80
    C->>CA: Request certificate for notes.example.com
    CA-->>C: Put token T at /.well-known/acme-challenge/
    C->>N: Write token file to /var/www/acme
    CA->>N: GET /.well-known/acme-challenge/T
    N-->>CA: 200 token T
    CA-->>C: Domain proven, here is the certificate
    C->>N: Deploy hook: systemctl reload nginx
```

The authority checks that whoever controls DNS for the name also controls the web server it points to. Notice that port 80 must stay open, and that the challenge location must be served before the HTTPS redirect. Get the first certificate with:

```bash
sudo mkdir -p /var/www/acme
sudo certbot certonly --webroot -w /var/www/acme -d notes.example.com \
  --deploy-hook "systemctl reload nginx"
```

Certbot packages install a systemd timer or cron job that runs renewal twice a day and renews certificates within 30 days of expiry. The deploy hook is saved with the certificate, so each renewal reloads Nginx. Verify the timer exists (`systemctl list-timers | grep certbot`) and run `certbot renew --dry-run` once. An external monitor that alerts when the certificate has fewer than 14 days left catches the case where renewal silently breaks.

### Releases, deploys and rollback

The deploy has to answer three questions: how does new code arrive, how does the switch happen, and how do we go back?

The whole flow, including the automatic rollback, looks like this:

```mermaid
flowchart TD
    A[Clone commit into new release dir] --> B[Install dependencies]
    B --> C[Run additive migrations]
    C --> D[Atomic symlink switch]
    D --> E[Restart service]
    E --> F{"readyz 200 within 15 s?"}
    F -->|yes| G[Keep last 5 releases]
    F -->|no| H[Switch back and restart]
    H --> I[Delete broken release, exit 1]
```

The old release keeps serving traffic through every step before the switch. Only the restart touches live requests.

Each deploy builds a new directory and never touches the running one:

```text
/srv/notes/
├── releases/
│   ├── 20261128-0912-a1b2c3d/
│   ├── 20261129-1405-77e0f1a/
│   └── 20261130-1020-3f9c2ab/   <- new
└── current -> releases/20261130-1020-3f9c2ab
```

The deploy script, run by a `deploy` user that owns `/srv/notes` and may only run `systemctl restart notes` through `sudo`:

```bash
#!/usr/bin/env bash
# deploy.sh: build a release, switch to it, verify, roll back on failure
set -euo pipefail

APP=/srv/notes
SHA="${1:?usage: deploy.sh <git-sha> | --rollback}"

switch_to() {
  ln -sfn "$1" "$APP/current.tmp"
  mv -T "$APP/current.tmp" "$APP/current"   # rename is atomic
  sudo systemctl restart notes
}

healthy() {
  for _ in $(seq 1 15); do
    curl -fsS --resolve notes.example.com:443:127.0.0.1 \
      https://notes.example.com/readyz >/dev/null && return 0
    sleep 1
  done
  return 1
}

if [[ "$SHA" == "--rollback" ]]; then
  cur=$(readlink -f "$APP/current")
  prev=$(ls -1d "$APP"/releases/*/ | sed 's:/$::' | sort | grep -x -B1 "$cur" | head -n 1)
  [[ "$prev" != "$cur" ]] || { echo "no older release" >&2; exit 1; }
  switch_to "$prev"
  healthy && echo "rolled back to $prev" && exit 0
  echo "rollback unhealthy" >&2; exit 1
fi

old=$(readlink -f "$APP/current")
new="$APP/releases/$(date +%Y%m%d-%H%M)-${SHA:0:7}"

git clone --quiet /srv/notes/repo.git "$new"
git -C "$new" checkout --quiet "$SHA"
python3 -m venv "$new/venv"
"$new/venv/bin/pip" install --quiet -r "$new/requirements.txt"
"$new/venv/bin/python" "$new/manage.py" migrate      # must be backward compatible

switch_to "$new"
if healthy; then
  echo "deployed $SHA"
  ls -1d "$APP"/releases/*/ | sort | head -n -5 | xargs -r rm -rf   # keep 5
else
  echo "new release unhealthy, rolling back" >&2
  switch_to "$old"
  rm -rf "$new"
  exit 1
fi
```

Points worth defending in a review:

- `ln -sfn` alone removes the old link and creates a new one, which leaves a tiny window where `current` does not exist. Creating a temporary link and renaming it over the old one with `mv -T` is atomic, because `rename(2)` replaces the target in one step.
- The health loop calls `/readyz` through the local Nginx, with `--resolve` pinning the name to `127.0.0.1`. It tests the same path users take, TLS included, without depending on DNS. It also avoids giving the `deploy` user access to the app socket, which only Nginx's `www-data` user may open.
- Rollback picks the release just before the current one, not the second newest. After a failed deploy those can differ.
- The migration runs before the switch, while the old code still serves traffic. That only works if the migration is backward compatible: adding a column or table is fine; renaming or dropping one is not. [Zero-downtime deploys](../04-zero-downtime-deploys/index.md) covers this in depth.
- Rollback does not undo migrations. That is another reason to keep migrations additive.

The `sudo` rule for the deploy user should allow exactly one command:

```text
# /etc/sudoers.d/deploy  (edit with: visudo -f /etc/sudoers.d/deploy)
deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart notes
```

Here is a healthy deploy followed by a rollback, as an operator sees it:

```anim
{
  "type": "terminal",
  "title": "Deploy, then roll back",
  "frames": [
    { "lines": ["$ ./deploy.sh 3f9c2ab"], "caption": "Start a deploy of commit 3f9c2ab." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "Operations to perform: Apply all migrations", "  Applying notes.0042_add_pinned... OK"], "caption": "Dependencies install and an additive migration runs. Output simplified." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "Operations to perform: Apply all migrations", "  Applying notes.0042_add_pinned... OK", "deployed 3f9c2ab"], "caption": "The symlink switches, the service restarts and readyz returns 200." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "deployed 3f9c2ab", "$ ./deploy.sh --rollback"], "caption": "A bug report arrives, so the operator rolls back." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "deployed 3f9c2ab", "$ ./deploy.sh --rollback", "rolled back to /srv/notes/releases/20261129-1405-77e0f1a"], "caption": "The previous release is live again in a few seconds." }
  ]
}
```

Notice that rollback does no building at all. It flips a pointer and restarts, which is why it takes seconds rather than minutes.

### Backups and restore

A backup you have never restored is a hope, not a backup. The plan has three parts.

**Nightly logical dump.** A systemd timer runs a script as the `postgres` user:

```ini
# /etc/systemd/system/notes-backup.timer
[Unit]
Description=Nightly notes backup

[Timer]
OnCalendar=*-*-* 03:15:00
RandomizedDelaySec=10m
Persistent=true

[Install]
WantedBy=timers.target
```

```ini
# /etc/systemd/system/notes-backup.service
[Unit]
Description=Dump notes database and sync uploads off-site

[Service]
Type=oneshot
User=postgres
ExecStart=/usr/local/bin/notes-backup.sh
```

The script runs `pg_dump --format=custom notes`, writes the file with a date in its name, and copies it plus the uploads directory to object storage with a tool such as rclone or the provider's CLI. `Persistent=true` means that if the server was off at 03:15, the backup runs at next boot. A dump of a live database is consistent, because `pg_dump` reads from a single snapshot.

**Off-site and versioned.** The object storage bucket keeps 30 daily dumps, and the server's credentials can write new objects but cannot delete old ones. If an attacker gets root on the server, they still cannot erase the history.

**A monthly restore drill.** Create a scratch VM, download last night's dump, run `pg_restore --create -d postgres dump.file`, start the app against it, and log in. Write down how long it took. That number is your real recovery time, and it is usually longer than the one you guessed.

The upgrade path for a tighter recovery point is continuous WAL archiving, which streams database changes off the machine and allows point-in-time recovery to within minutes. It costs more setup and more storage. Choose it when losing a day of data is no longer acceptable.

## Bottlenecks and failure modes

| Failure | What users see | Detection | Mitigation |
|---|---|---|---|
| App crash | A few 502s for about 2 s | journald, error-rate check | `Restart=on-failure`; fix the bug |
| Crash loop after deploy | 502s | `/readyz` fails in deploy script | Automatic rollback in `deploy.sh` |
| Server reboot | Downtime of 1 to 2 minutes | External uptime check | Units enabled for boot; schedule reboots at quiet hours |
| Disk full | Database refuses writes; app errors | Disk alert at 80% | journald `SystemMaxUse=1G`; logrotate for Nginx; clean old releases |
| Certificate expiry | Browsers block the site | Expiry monitor at 14 days | Renewal timer with deploy hook |
| Memory exhaustion | The kernel's OOM killer ends a process, often PostgreSQL | journald shows the kill | Fixed worker count; `MemoryMax=` on the app unit; size the VM |
| Disk or VM lost | Full outage | Uptime check | Rebuild from runbook and restore last dump: RTO about 2 h, RPO 24 h |
| Brute-force SSH | Nothing, if keys only | auth log | `PasswordAuthentication no`; optional fail2ban |
| Unpatched package | Possible compromise | Package audit | Automatic security updates (for example `unattended-upgrades` on Debian and Ubuntu) |

The biggest risk is the whole machine. Every other row has a recovery measured in seconds or minutes. The last-but-two row is measured in hours, and only if the restore drill has been practised. That asymmetry is the main argument for the evolution steps below.

A quiet failure is worth naming: **memory pressure from PostgreSQL and the app on one box**. If the app leaks memory, the kernel may pick PostgreSQL to kill because it is the largest process. Setting `MemoryMax=1G` on `notes.service` makes systemd's cgroup limit kill the leaking app instead, which systemd then restarts. You lose a few requests, not the database.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One VM, processes under systemd (this design) | Cheapest, simplest, every part visible, fast to debug | Hardware failure is downtime; vertical scaling only | Under a few hundred requests per second and 99.5% is acceptable |
| One VM running containers with Compose | Same image in dev and prod; dependencies sealed in the image | One more layer to learn; still one machine | The app has awkward system dependencies |
| Managed database plus one or two app VMs | Backups, failover and patching of the database handled for you | Higher monthly cost; network latency to the database | Data loss risk is the main worry |
| Platform as a service | No servers to patch; deploys built in | Less control; cost grows faster with usage | The team wants zero operations work |
| `tmux` or `nohup` instead of systemd | Nothing to configure | No restart, no boot start, no log management | Never in production |
| Reverse proxy with automatic certificates built in (for example Caddy) | Less TLS configuration | Different tool to learn; fewer examples in the team's runbooks | You want TLS with the fewest moving parts |

The decision that matters most is the database. Running PostgreSQL on the app box keeps latency low and cost tiny, but it puts your only copy of the data on the machine most likely to be changed by hand. Moving it to a managed service is usually the first upgrade worth paying for.

## Evolution

```mermaid
flowchart LR
    A["Stage 1: one VM, nightly dumps"] --> B["Stage 2: managed DB, 2 app VMs"]
    B --> C["Stage 3: load balancer, autoscaling group"]
    C --> D["Stage 4: containers on an orchestrator"]
```

**At 10× (3,000 customers, about 140 requests per second at peak).** Peak now reaches the capacity of three workers, so the first step is vertical: four vCPUs and more workers. The second step is to split the database out. A managed PostgreSQL instance with automated backups and a standby replica raises the recovery point to minutes and removes the riskiest process from the app box. Then run two app VMs behind a load balancer. Now deploys can drain one machine at a time, and a dead VM is no longer an outage. Uploads must move from the local disk to object storage, because two machines cannot share `/var/lib/notes`. Configuration management or a setup script becomes mandatory, since hand-built servers drift apart.

**At 100× (30,000 customers, about 1,400 requests per second).** App servers become a fleet in an autoscaling group built from one image, and deploys become rolling or canary releases driven by CI. Static assets move to a CDN. Logs and metrics leave the machines and go to a central system, because you can no longer SSH into each box to read `journalctl`. The database may need read replicas and connection pooling. At this point the [Kubernetes platform case study](../06-kubernetes-platform-for-a-small-team/index.md) becomes relevant, but only if the team is large enough to run it.

What does not change: the health endpoints, the release-and-switch idea, the backup-and-drill habit and least privilege. Those carry forward to every later stage.

## Interview walkthrough

The prompt in a DevOps or SRE interview is usually "We have an app that runs on a laptop. Get it into production on one server." The interviewer wants to see whether you think about failure and recovery, not whether you can recite Nginx directives.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Users and traffic; availability target; how much data loss is acceptable; who deploys and how often; budget; compliance needs |
| 5–10 | Estimate | About 14 requests per second at peak; 3 workers give 10× headroom; 2 vCPU, 4 GB; under 2 GB of data; logs 10 MB a day |
| 10–15 | Interfaces | `/healthz` versus `/readyz`; external uptime check; deploy and rollback commands; who has SSH |
| 15–20 | State | Table of config, secrets, releases, database, uploads, logs, certs: where each lives and how it is restored |
| 20–27 | High level | Firewall, Nginx with TLS, Unix socket, app under systemd, local PostgreSQL, backup timer, off-site storage |
| 27–40 | Deep dives | Pick two: systemd unit and sandboxing; release directories with atomic switch and rollback; backup with restore drill |
| 40–45 | Wrap-up | Biggest risk is the single machine; RTO and RPO honestly stated; first upgrade is a managed database |

Likely follow-up questions:

- **"How do you deploy without downtime on one server?"** Socket activation keeps the listening socket open across restarts, so new connections queue for a second or two instead of failing. In-flight requests get `TimeoutStopSec` to finish. It is close to zero downtime, not exactly zero. True zero needs a second instance.
- **"The disk just died. Walk me through recovery."** Provision a new VM, run the setup script or configuration playbook, restore the latest dump from object storage, sync uploads back, point DNS at the new IP (keep the TTL at 300 s so this is fast), issue a certificate. Last drill took 70 minutes (say your real number).
- **"How do you stop a compromised app from taking over the box?"** It runs as an unprivileged user with no shell, `ProtectSystem=strict`, `NoNewPrivileges`, only its state directory writable, and the database user owns only its own schema. Backups are write-only from the server.
- **"Why not just use a platform as a service?"** Often you should. This design is the right call when you need control over the system, want the lowest cost, or need to understand what a platform does for you.

## Further reading

- [systemd.service manual](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html): service types, restart policies and stop behaviour.
- [systemd.exec manual](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html): every sandboxing option used in the unit, with exact semantics.
- [Nginx proxy module documentation](https://nginx.org/en/docs/http/ngx_http_proxy_module.html): `proxy_pass` to Unix sockets, buffering and timeouts.
- [Certbot documentation](https://eff-certbot.readthedocs.io/): webroot challenges, renewal and deploy hooks.
- [Gunicorn deployment guide](https://gunicorn.org/deploy/): running behind Nginx and with systemd socket activation.
- [PostgreSQL pg_dump documentation](https://www.postgresql.org/docs/current/app-pgdump.html): dump formats and consistency guarantees.
