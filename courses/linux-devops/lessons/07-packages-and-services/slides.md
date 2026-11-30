---
title: "Packages and services"
subtitle: "Module 2: How Linux runs your code"
---

<!-- layout: title -->
# Packages and services
Install software on purpose, run it with systemd, read it with journalctl.

???
In this lesson we install and pin packages on both Linux families. Then we turn an app into a systemd service with real directives, and read its logs from the journal.

---

<!-- layout: bullets -->
# An app in tmux is not a service
- Crash at 03:10: down until someone wakes up
- Reboot: nothing starts it again
- Unplanned upgrade: a library jumps a major version
- No logs: print output went to a dead terminal

???
This is a very common story. Each of these four problems has a standard fix that every mainstream Linux server already has: a package manager for files, and systemd for processes and logs.

---

<!-- layout: diagram -->
# Two managers, two jobs
```mermaid
flowchart LR
    R["Repository"] -->|"apt or dnf"| F["Files"]
    F --> U["Unit file"]
    U --> S["systemd"]
    S --> P["Process"]
    P --> J["journald"]
```
Packages own files. systemd owns running processes.

???
Installing a package does not keep anything running, and a unit file does not install anything. When something breaks, ask both questions separately: are the right files there, and what does systemd say about the process?

---

<!-- layout: compare -->
# Same jobs, two families
## Debian / Ubuntu
- `sudo apt install nginx`
- `apt-cache policy nginx`
- `dpkg -S /usr/sbin/nginx`
- `sudo apt-mark hold nginx`
## Fedora / RHEL
- `sudo dnf install nginx`
- `dnf --showduplicates list nginx`
- `rpm -qf /usr/sbin/nginx`
- `sudo dnf versionlock add nginx`

???
The commands differ but the jobs are the same: install, list available versions, find which package owns a file, and hold a version. On RHEL 8 and 9 versionlock needs the python3-dnf-plugin-versionlock package; with DNF 5 it is built in.

---

<!-- layout: statement -->
# A held package does not get security fixes either
Write down why it is pinned and when to revisit it.

???
Pinning gives you predictable versions across a fleet. The price is that the package stops moving, including for security patches. Treat every hold as a ticket with a date on it.

---

<!-- layout: section -->
# systemd units
Start at boot, restart on crash, keep the logs.

???
systemd runs as PID 1 and manages units described by small INI files. Your own units and overrides go in slash etc slash systemd slash system.

---

<!-- layout: diagram -->
# Wants= and After= are different settings
```mermaid
flowchart LR
    A["app.service"] -->|"Wants=: start it too"| D["postgresql.service"]
    A -->|"After=: wait for it"| D
```
Set both, or you get parallel starts or no start at all.

???
Wants and Requires decide which units start together. After decides the order. With only Wants, both start in parallel and your app may connect before the database listens. With only After, the database is not started at all unless something else starts it.

---

<!-- layout: code -->
# A real service unit
```ini
[Unit]
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=60
StartLimitBurst=5
[Service]
Type=exec
User=orders
EnvironmentFile=/etc/orders/orders.env
ExecStart=/opt/orders/bin/orders-server --listen 127.0.0.1:8000
Restart=on-failure
RestartSec=2s
ProtectSystem=strict
StateDirectory=orders
```

???
This is a trimmed version of the unit in the article. It runs as its own user, loads secrets from an env file, restarts after failures with a two second pause, and gives up after five starts in sixty seconds. ProtectSystem strict makes the filesystem read-only except the state directory.

---

<!-- layout: numbers -->
# Defaults worth knowing
- **100 ms** default `RestartSec=`
- **5 starts in 10 s** default start limit
- **90 s** default `TimeoutStopSec=` before SIGKILL
- **10%** of the filesystem, capped at **4 GiB**, for the journal

???
These are systemd's documented defaults. A crash-looping service with default settings burns through its five starts in about half a second. On stop, systemd sends SIGTERM and waits ninety seconds before SIGKILL, so handle SIGTERM in your app.

---

<!-- layout: anim -->
# The restart loop and the start limit

```anim
{
  "type": "graph",
  "title": "Restart=on-failure with a start limit",
  "nodes": [
    { "id": "act", "label": "active (running)", "col": 1, "row": 0 },
    { "id": "crash", "label": "process exits 1", "col": 3, "row": 0 },
    { "id": "wait", "label": "auto-restart wait", "col": 3, "row": 2 },
    { "id": "start", "label": "start job", "col": 1, "row": 2 },
    { "id": "fail", "label": "failed", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "start", "to": "act" },
    { "from": "act", "to": "crash" },
    { "from": "crash", "to": "wait", "label": "on-failure" },
    { "from": "wait", "to": "start", "label": "after 2 s" },
    { "from": "wait", "to": "fail", "label": "limit hit" }
  ],
  "frames": [
    { "active": ["start", "act"], "edges": [["start", "act"]], "status": { "act": "start 1" }, "caption": "Start 1 of 5 allowed in 60 s." },
    { "active": ["act", "crash"], "edges": [["act", "crash"]], "caption": "The app exits with status 1." },
    { "active": ["crash", "wait"], "edges": [["crash", "wait"]], "status": { "wait": "2 s" }, "caption": "A restart is scheduled after RestartSec." },
    { "active": ["wait", "fail"], "edges": [["wait", "fail"]], "status": { "fail": "limit hit" }, "caption": "After the fifth start, the next is refused: start-limit-hit." }
  ]
}
```

???
systemd starts the service. The app exits with status one. Because Restart is on-failure, systemd waits two seconds and starts it again. After the fifth start inside sixty seconds, the next start is refused and the unit is marked failed, which is a state monitoring can alert on.

---

<!-- layout: bullets -->
# Sandboxing in four lines
- `User=orders`: not root
- `ProtectSystem=strict`: filesystem read-only
- `StateDirectory=orders`: one writable directory
- `PrivateTmp=yes`, `NoNewPrivileges=yes`, `ProtectHome=yes`

???
These directives cost nothing and limit the damage a bug can do. Check a unit with systemd-analyze verify, and on newer systemd, systemd-analyze security, which scores how exposed it is.

---

<!-- layout: section -->
# The journal
Print to stdout; journald keeps it.

???
journald captures the output of every service, plus kernel and syslog messages. Each line carries structured fields like the unit name, PID and priority, so filters never depend on parsing text.

---

<!-- layout: code -->
# journalctl every day
```bash
journalctl -u orders -f                 # follow live
journalctl -u orders -n 50              # last 50 lines
journalctl -b -1                        # previous boot
journalctl -p err -b                    # errors this boot
journalctl -u nginx -u orders --since "10 min ago"
journalctl -k                           # kernel messages
journalctl --disk-usage
```

???
These cover most debugging. Combining two units interleaves their lines by time, which is often the fastest way to see cause and effect. The previous boot only exists if the journal is persistent.

---

<!-- layout: anim -->
# Diagnosing a service that will not stay up

```anim
{
  "type": "terminal",
  "title": "Diagnosing a service that will not stay up",
  "frames": [
    { "lines": ["$ systemctl status orders --no-pager", "× orders.service - Orders API", "     Active: failed (Result: start-limit-hit)"], "caption": "Status: failed, start-limit-hit (simplified output)." },
    { "lines": ["$ journalctl -u orders -n 4 --no-pager", "orders-server[4121]: error: DATABASE_URL is not set", "systemd[1]: orders.service: Main process exited, code=exited, status=1/FAILURE", "systemd[1]: orders.service: Start request repeated too quickly.", "systemd[1]: orders.service: Failed with result 'start-limit-hit'."], "caption": "The app's own error comes first, then systemd's decisions." },
    { "lines": ["$ sudoedit /etc/orders/orders.env", "$ sudo systemctl reset-failed orders", "$ sudo systemctl start orders", "$ journalctl -u orders -n 1 --no-pager", "orders-server[4377]: listening on 127.0.0.1:8000"], "caption": "Fix the config, reset, start, confirm." }
  ]
}
```

Status tells you what systemd decided; the journal tells you why.

???
Status shows the unit failed because it hit the start limit. The journal shows the real cause: the app's own error about a missing setting, followed by systemd's restart decisions. Fix the env file, reset the failed state, start it, and confirm it is listening.

---

<!-- layout: bullets -->
# Make the journal survive reboots
- Run `journalctl --list-boots`
- Only one boot on a rebooted host: logs are volatile
- Fix: create `/var/log/journal`, restart journald
- Or set `Storage=persistent` in `journald.conf`

???
The default storage mode depends on how your systemd was built. With auto, logs persist only if the directory exists. On a server, you want the logs from the boot that crashed, so make sure storage is persistent.

---

<!-- layout: quiz -->
# A unit has `Requires=redis.service` but no `After=`. What happens at boot?
- The app always waits for Redis
- Redis is not started
- Both start in parallel, so the app may connect too early (correct)
- systemd refuses to load the unit

???
Requires pulls Redis into the transaction but does not order it. Without After, both start at once and the app sometimes connects before Redis listens. Add After, and make the app retry its first connection.

---

<!-- layout: recap -->
# Recap
- apt and dnf install signed packages; pin with hold or versionlock
- Units in `/etc/systemd/system/`, then `daemon-reload`
- `Wants=` plus `After=` for dependencies
- `Restart=on-failure`, a start limit, a user and sandboxing
- `journalctl -u`, `-f`, `-b`, `-p`; persistent storage

???
That is how software gets onto a Linux server and how it stays running. Next lesson we go one layer down, to disks, partitions, filesystems and mounts, and what to do when a disk fills up.
