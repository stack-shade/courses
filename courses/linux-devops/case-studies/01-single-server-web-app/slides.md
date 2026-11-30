---
title: "Deploy a web app on a single server"
subtitle: "Case study 1: one box, run properly"
---

<!-- layout: title -->
# Deploy a web app on a single server
From a laptop to a hardened box with TLS, backups and one-command rollback

???
In this case study we take an app that runs on a laptop and put it on one rented server. The goal is not cleverness. The goal is that a reboot, a crash, a bad deploy or a dead disk becomes a short inconvenience instead of a disaster.

---

<!-- layout: bullets -->
# What goes wrong with "just run it"
- Reboot for a kernel patch: app never comes back
- Crash at 2 a.m.: down until someone wakes
- Password SSH: bots guess all night
- Certificate expires after 90 days
- Disk dies: no backup, no business

???
Every item on this list tends to happen in the first month. Each one maps to a part of the design: a supervisor, key-only SSH, automated renewal and off-site backups. Keep this list in mind as the requirements behind every later slide.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **14 req/s** at peak from 40,000 requests a day
- **150 req/s** capacity with 3 workers at 20 ms
- **2 vCPU, 4 GB** host with 10× headroom
- **About $25/month** total, hypothetical prices

???
One hundred active users making four hundred requests each gives forty thousand a day. With a five times burst in working hours, peak is about fourteen per second. Three workers handle roughly ten times that, so the machine is not the bottleneck. Mistakes are.

---

<!-- layout: bullets -->
# Targets we commit to
- **99.5%** monthly availability, about 3.6 hours allowed
- **RPO 24 h** with nightly dumps; WAL archiving is the upgrade
- **RTO under 2 h** from a written runbook
- Rollback in **under 30 seconds**
- Only ports **22, 80, 443** reachable

???
Say these numbers out loud. They decide the whole design. A team that needs ninety-nine point nine five percent must not use one server, and nothing on the following slides changes that.

---

<!-- layout: diagram -->
# The whole system
```mermaid
flowchart LR
    U[Browser] --> FW[Firewall]
    FW --> NX[Nginx TLS]
    NX -->|"Unix socket"| APP["App under systemd"]
    APP --> PG[(PostgreSQL)]
    BK[Backup timer] --> PG
    BK --> OBJ[(Object storage)]
```
Only the firewall faces the internet.

???
Nginx terminates TLS, serves static files and passes the rest over a Unix socket. The app runs as an unprivileged user under systemd. PostgreSQL listens only locally. A timer ships a dump off the machine every night.

---

<!-- layout: compare -->
# Health checks: two questions
## /healthz
- Is the process alive?
- Never touches the database
- Cheap enough to call often
## /readyz
- Can this version serve real traffic?
- Runs SELECT 1 within 500 ms
- Gates every deploy

???
Liveness and readiness answer different questions. If liveness checked the database, a database blip would make the supervisor restart a healthy app. The deploy script waits for readyz, and an external monitor calls it every minute from outside the box.

---

<!-- layout: code -->
# The service unit, core lines
```ini
[Service]
Type=notify
User=notes
EnvironmentFile=/etc/notes/notes.env
ExecStart=/srv/notes/current/venv/bin/gunicorn --workers 3 app:app
Restart=on-failure
RestartSec=2
TimeoutStopSec=20
NoNewPrivileges=true
ProtectSystem=strict
StateDirectory=notes
```

???
Restart on failure brings the app back in two seconds. The process runs as its own user with a read-only view of the system, except its state directory. TimeoutStopSec gives in-flight requests twenty seconds to finish before a hard kill.

---

<!-- layout: statement -->
# Socket activation turns a restart into a pause
systemd keeps the listening socket open, so new connections queue instead of failing

???
When the app restarts, the socket belongs to systemd, not the app. New connections wait in the kernel's listen queue for a second or two. That is how one server deploys with slowed requests rather than errors.

---

<!-- layout: code -->
# Nginx: TLS and proxy
```nginx
server {
    listen 443 ssl;
    http2 on;
    server_name notes.example.com;
    ssl_certificate     /etc/letsencrypt/live/notes.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/notes.example.com/privkey.pem;
    location /static/ { alias /srv/notes/current/static/; }
    location / {
        proxy_pass http://unix:/run/notes.sock;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

???
Nginx buffers slow clients so they cannot tie up the three app workers. Static files never reach the app. The http2 on directive needs Nginx 1.25.1 or newer; on older versions put http2 on the listen line instead.

---

<!-- layout: bullets -->
# Releases and an atomic switch
- Each deploy builds `releases/<time>-<sha>/` beside the live one
- Migrations must be **additive**: old code still runs
- Switch with `ln -s` to a temp name, then `mv -T`
- Restart, wait for `/readyz`, else switch back
- Keep the last 5 releases for instant rollback

???
The running release is never modified. The rename is atomic, unlike ln minus sfn, which briefly removes the link. Rollback flips the pointer back without rebuilding anything, which is why it takes seconds.

---

<!-- layout: anim -->
# Deploy, then roll back
```anim
{
  "type": "terminal",
  "title": "Deploy, then roll back",
  "frames": [
    { "lines": ["$ ./deploy.sh 3f9c2ab"], "caption": "Start a deploy of commit 3f9c2ab." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "  Applying notes.0042_add_pinned... OK"], "caption": "An additive migration runs while the old code serves. Output simplified." },
    { "lines": ["$ ./deploy.sh 3f9c2ab", "  Applying notes.0042_add_pinned... OK", "deployed 3f9c2ab"], "caption": "The link switches and readyz returns 200." },
    { "lines": ["$ ./deploy.sh --rollback", "rolled back to /srv/notes/releases/20261129-1405-77e0f1a"], "caption": "Rollback flips the pointer back in seconds." }
  ]
}
```

???
Step one starts the deploy. Step two shows the migration running while the old release still serves traffic. Step three is the switch and the health check passing. Step four is the rollback: no build, just a pointer change and a restart.

---

<!-- layout: bullets -->
# Backups you have actually restored
- Nightly `pg_dump --format=custom` from a systemd timer
- `Persistent=true` catches runs missed while powered off
- Off-site bucket: server can write, **cannot delete**
- Monthly drill: restore to a scratch VM, time it

???
A dump reads from one snapshot, so it is consistent. Write-only credentials mean an attacker with root still cannot erase history. The drill gives you your real recovery time, which is usually longer than the guess.

---

<!-- layout: bullets -->
# Failure modes ranked by recovery time
- App crash: **2 s**, systemd restarts it
- Bad deploy: **15 s**, automatic rollback
- Reboot: **1–2 min**, units start on boot
- Disk full: alert at **80%**, journald capped
- Machine lost: **about 2 h** from runbook and dump

???
Everything recovers in seconds or minutes except losing the machine. That asymmetry is the strongest argument for the next stage. Also cap the app's memory with MemoryMax so a leak kills the app, not PostgreSQL.

---

<!-- layout: bullets -->
# Evolution at 10× and 100×
- 10×: bigger VM, then a **managed database**
- 10×: two app VMs behind a load balancer
- 10×: uploads to object storage, not local disk
- 100×: image-based autoscaling fleet, CDN, central logs
- Kept forever: health checks, release switch, restore drills

???
The first thing worth paying for is a managed database, because it moves the only copy of the data off the box people change by hand. Two app servers make a dead VM a non-event. The habits from this design carry forward unchanged.

---

<!-- layout: quiz -->
# The server's disk dies. What limits how much data you lose?
- How fast you can provision a new VM
- The time since the last off-site backup (correct)
- The number of app workers
- The certificate renewal interval

???
Recovery point is set by backup frequency, not by how fast you rebuild. Provisioning speed affects recovery time instead. With nightly dumps, you can lose up to twenty-four hours, which is why WAL archiving is the upgrade.

---

<!-- layout: recap -->
# Recap
- State your availability, RPO and RTO first
- systemd supervises, sandboxes and logs the app
- Nginx owns TLS, static files and slow clients
- Releases switch atomically and roll back in seconds
- Backups live off the box and get restore drills
- The machine itself is the risk; a managed database is step one

???
One server, run properly, carries a real product. Every piece here has one job and a known failure mode. When you outgrow it, the habits move with you.
