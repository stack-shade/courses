---
title: "Packages and services"
slug: "07-packages-and-services"
number: 7
module: "linux-internals"
summary: "Install and pin software with apt and dnf, run your app as a systemd service with real unit directives, and read its logs with journalctl."
objectives:
  - "Install, inspect and pin packages on Debian/Ubuntu and Fedora/RHEL"
  - "Write and manage a systemd service unit"
  - "Read service logs with journalctl"
prerequisites: ["05-processes-and-signals", "06-shell-scripting"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "systemd.service(5) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html"
  - title: "systemd.unit(5) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html"
  - title: "systemd.exec(5) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html"
  - title: "journalctl(1) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/journalctl.html"
  - title: "journald.conf(5) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html"
  - title: "apt_preferences(5) (Debian manpages)"
    url: "https://manpages.debian.org/stable/apt/apt_preferences.5.en.html"
---

## Why this matters

You have a small API. On your laptop you start it with `python app.py` in a terminal. On the server you do the same thing inside `tmux`, and it works for a week.

Then three things happen in one month (an illustrative but very common sequence):

- The process crashes at 03:10 on an unhandled exception. Nothing restarts it. The API is down for 5 hours until someone wakes up.
- The host reboots for a kernel update. The API does not come back, because nothing starts it at boot.
- Someone runs `apt upgrade` or `dnf upgrade` and a library your app depends on jumps a major version. The app starts but returns errors on one endpoint.

When you go to debug the crash, there are no logs. `print()` output went to a terminal that no longer exists.

Every one of these is solved by two tools that every mainstream Linux server already has. The **package manager** installs software with known versions and lets you hold them still. **systemd** starts your app at boot, restarts it when it dies, limits what it can touch, and sends everything it prints to the **journal**, where `journalctl` can search it. This lesson walks through both, with the commands for Debian/Ubuntu and Fedora/RHEL side by side.

## Mental model

Think of the machine as having two managers. The package manager owns the *files*: binaries, libraries and default config, each tracked back to a package with a version. systemd owns the *running processes*: it reads small text files called **units**, starts processes from them, watches them, and keeps their logs.

```mermaid
flowchart LR
    R["Package repository"] -->|"apt or dnf"| F["Files on disk"]
    F --> U["Unit file"]
    U -->|"systemctl start"| S["systemd, PID 1"]
    S --> P["Your process in its own cgroup"]
    P -->|"stdout and stderr"| J["journald"]
    J -->|"journalctl"| Y["You"]
```

Notice the split. Installing a package does not keep anything running, and writing a unit file does not install anything. When a service misbehaves, ask two separate questions: are the right files installed, and what does systemd say about the process?

## Package managers

### Two families

Debian and Ubuntu use `.deb` packages, the low-level tool `dpkg`, and the high-level tool `apt`. Fedora, RHEL and its rebuilds (Rocky Linux, AlmaLinux) use `.rpm` packages, the low-level tool `rpm`, and the high-level tool `dnf`. The high-level tool downloads repository metadata, resolves dependencies, checks signatures and calls the low-level tool to unpack files.

```mermaid
flowchart LR
    I["apt install or dnf install"] --> M["Read repository metadata"]
    M --> D["Resolve dependencies"]
    D --> G["Download and verify signatures"]
    G --> L["dpkg or rpm unpacks files"]
    L --> S["Scripts run, database records versions"]
```

Notice that the low-level tool is the one that records what is installed. That record is what lets you ask later which package owns a file and which version is on the machine.

| Task | Debian / Ubuntu | Fedora / RHEL |
|---|---|---|
| Refresh package lists | `sudo apt update` | automatic; force with `sudo dnf makecache` |
| Install | `sudo apt install nginx` | `sudo dnf install nginx` |
| Remove | `sudo apt remove nginx` | `sudo dnf remove nginx` |
| Upgrade everything | `sudo apt upgrade` | `sudo dnf upgrade` |
| Search | `apt search redis` | `dnf search redis` |
| Show versions available | `apt-cache policy nginx` | `dnf --showduplicates list nginx` |
| Which package owns a file | `dpkg -S /usr/sbin/nginx` | `rpm -qf /usr/sbin/nginx` |
| List a package's files | `dpkg -L nginx` | `rpm -ql nginx` |
| Hold a package at its version | `sudo apt-mark hold nginx` | `sudo dnf versionlock add nginx` |
| Undo a transaction | no built-in undo | `sudo dnf history undo <id>` |

`dnf versionlock` comes from a plugin on RHEL 8 and 9 (`sudo dnf install python3-dnf-plugin-versionlock`). On releases that ship DNF 5, such as recent Fedora, `versionlock` is a built-in command.

### Repositories and trust

A **repository** is a web server holding packages plus signed metadata. apt reads its list from `/etc/apt/sources.list` and `/etc/apt/sources.list.d/`. dnf reads `.repo` files in `/etc/yum.repos.d/`. Each repository has a signing key. The package manager refuses packages whose signatures do not match, which is what makes installing from the network safe. When a vendor tells you to add their repository, you are adding their key to the set of keys allowed to put root-owned files on your machine. Do that only for vendors you trust.

### Pinning versions

You pin for two reasons: so a routine upgrade does not move a dependency your app is sensitive to, and so every server in a fleet runs the same version.

- **Install a specific version.** `sudo apt install nginx=1.24.0-2ubuntu7` on Ubuntu, `sudo dnf install nginx-1.24.0` on Fedora. List the exact available strings first with the "show versions" commands above; they differ per release.
- **Hold it.** `apt-mark hold` and `dnf versionlock add` stop upgrades from moving the package until you release it with `apt-mark unhold` or `dnf versionlock delete`.
- **Prefer a repository.** apt's preferences files (`/etc/apt/preferences.d/`) give each repository or package a priority, which lets you take one package from a newer source and everything else from the main one.

Holding is a promise to come back. A held package does not get security fixes either. Write down why it is held and when to revisit it.

### What is not a package

Language packages from `pip`, `npm` or `gem` are not tracked by apt or dnf. Do not run `sudo pip install` into the system Python: it can overwrite files that dnf or apt own and break system tools. Recent Debian and Ubuntu releases refuse it outright and print an "externally managed environment" error. Put application dependencies in a virtual environment or a container image, owned by the app, not by the OS.

## systemd and units

### Units and where they live

systemd runs as PID 1. It manages **units**, each described by an INI-style file. The kinds you meet most:

- `.service`: a process to run.
- `.socket`: a socket systemd listens on and hands to a service.
- `.timer`: a schedule that starts a service, a modern alternative to cron.
- `.target`: a named group used as a synchronisation point, such as `multi-user.target` (a normal server boot) or `network-online.target`.

Unit files shipped by packages live in `/usr/lib/systemd/system/` (on Debian and Ubuntu, `/lib/systemd/system/` points to the same place on current releases). Your own units and overrides go in `/etc/systemd/system/`, which takes precedence. Never edit a packaged unit in place; the next package upgrade overwrites it. Run `sudo systemctl edit nginx` instead. It opens a **drop-in** file at `/etc/systemd/system/nginx.service.d/override.conf` that changes only the directives you set.

### Two kinds of dependency

The most misunderstood part of systemd is that "needs" and "runs after" are separate settings.

```mermaid
flowchart TD
    A["app.service"] -->|"Wants= or Requires="| D["postgresql.service"]
    A -->|"After="| D
    W["Wants= alone"] --> X["Both start in parallel"]
    O["After= alone"] --> Y["Ordering only if both are started"]
    B["Wants= plus After="] --> Z["Start D, wait for it, then start A"]
```

Notice that you almost always want both. `Wants=` (or the stricter `Requires=`) pulls the other unit into the transaction. `After=` orders the two. With only `Wants=`, systemd starts them at the same time and your app may try the database before it is listening.

`Requires=` also stops your unit if the dependency is explicitly stopped. `Wants=` does not, so it is the usual choice: your app should handle a database that is briefly down anyway.

### systemctl in one table

| Command | What it does |
|---|---|
| `systemctl start app` / `stop` / `restart` | change the running state now |
| `systemctl reload app` | ask the process to reread config (runs `ExecReload=`) |
| `systemctl enable --now app` | start at boot and start now |
| `systemctl status app` | state, main PID, memory, recent log lines |
| `systemctl cat app` | the unit file plus all drop-ins, as systemd sees them |
| `systemctl daemon-reload` | reread unit files after you edit them |
| `systemctl list-units --failed` | everything currently failed |
| `systemctl mask app` | make a unit impossible to start, even as a dependency |

`enable` and `start` are separate. `enable` creates a symlink from the target named in `[Install]`, so the unit starts at the next boot. `start` runs it now. `enable --now` does both.

## Writing a service unit

Here is a unit for an API that listens on port 8000. Every directive is real, and each one fixes a problem from the opening.

```ini
# /etc/systemd/system/orders.service
[Unit]
Description=Orders API
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
Type=exec
User=orders
Group=orders
WorkingDirectory=/opt/orders
EnvironmentFile=/etc/orders/orders.env
ExecStart=/opt/orders/bin/orders-server --listen 127.0.0.1:8000
Restart=on-failure
RestartSec=2s
TimeoutStopSec=20s
StateDirectory=orders
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
MemoryMax=512M

[Install]
WantedBy=multi-user.target
```

What each group does:

- **Startup type.** `Type=exec` tells systemd the service is "started" once the binary has been executed, so a typo in the path fails `systemctl start` instead of failing silently later. The default, `Type=simple`, counts the service as started right after `fork()`. Use `Type=notify` if your program tells systemd when it is ready, and `Type=oneshot` for scripts that run and exit. Avoid `Type=forking` for new programs: let the process stay in the foreground and log to stdout.
- **Identity.** `User=` and `Group=` run the process as an unprivileged account. Create it with `sudo useradd --system --no-create-home --shell /usr/sbin/nologin orders`, which works on both families.
- **Config.** `EnvironmentFile=` loads `KEY=value` lines. Keep it mode 0640 and owned by root, because it often holds secrets.
- **Restarts.** `Restart=on-failure` restarts the process after a non-zero exit, a crash signal, or a timeout, but not after a clean `systemctl stop`. `RestartSec=` waits between attempts; the default is 100 ms.
- **Giving up.** `StartLimitIntervalSec=` and `StartLimitBurst=` belong in `[Unit]`. With 5 starts allowed in 60 s, a service that crashes on startup is marked failed with the result `start-limit-hit` instead of looping forever. systemd's defaults are 5 starts in 10 s.
- **Stopping.** On stop, systemd sends `SIGTERM` to the processes in the unit's cgroup, waits `TimeoutStopSec=` (default 90 s), then sends `SIGKILL`. Handle SIGTERM in your app and finish in-flight requests within that window.
- **Sandboxing.** `ProtectSystem=strict` mounts the whole filesystem read-only for this service, except paths you allow. `StateDirectory=orders` creates `/var/lib/orders`, owned by the service user and writable. `ProtectHome=yes` hides `/home`, `PrivateTmp=yes` gives it a private `/tmp`, and `NoNewPrivileges=yes` stops setuid binaries from raising privileges.
- **Resources.** `MemoryMax=512M` is a cgroup limit. If the service goes over it, the kernel's OOM killer acts inside that cgroup only, not on the whole machine. Lesson 9 covers the OOM killer.
- **Boot.** `WantedBy=multi-user.target` is what `enable` links into.

After writing or changing the file: `sudo systemctl daemon-reload`, then `sudo systemctl enable --now orders`. Check it with `systemd-analyze verify /etc/systemd/system/orders.service`, which reports unknown directives and missing binaries. Newer systemd releases also have `systemd-analyze security orders`, which scores how much the unit is sandboxed.

### The restart loop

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
    { "active": ["start", "act"], "edges": [["start", "act"]], "status": { "act": "start 1" }, "caption": "systemd starts the service: start 1 of 5 allowed in 60 s." },
    { "active": ["act", "crash"], "edges": [["act", "crash"]], "caption": "The app exits with status 1 because a setting is missing." },
    { "active": ["crash", "wait"], "edges": [["crash", "wait"]], "status": { "wait": "2 s" }, "caption": "Restart=on-failure schedules a restart after RestartSec." },
    { "active": ["wait", "start", "act"], "edges": [["wait", "start"], ["start", "act"]], "status": { "act": "start 5" }, "caption": "The loop repeats until the fifth start inside the window." },
    { "active": ["wait", "fail"], "edges": [["wait", "fail"]], "status": { "fail": "limit hit" }, "caption": "The sixth start is refused; the unit is failed with start-limit-hit." }
  ]
}
```

Notice that the start limit is what turns an endless, log-filling loop into a clear failed state that monitoring can alert on. Recover with `sudo systemctl reset-failed orders` after fixing the cause, then start it again.

## Logs with journalctl

### What the journal stores

`systemd-journald` collects the stdout and stderr of every service, kernel messages and syslog messages. It stores them in binary files with structured fields attached by the system, such as `_SYSTEMD_UNIT`, `_PID`, `PRIORITY` and `_BOOT_ID`, so filters do not depend on parsing text. Your app does not need a log file or rotation: print to stdout and stderr and the journal keeps it.

Whether logs survive a reboot depends on `Storage=` in `/etc/systemd/journald.conf`. With `auto`, the default in many systemd releases still in service, logs persist only if `/var/log/journal/` exists; otherwise they live in `/run/log/journal/` in memory and vanish at reboot. Current upstream builds default to `persistent`, and distributions can choose either at build time, so check rather than assume. Run `journalctl --list-boots`: if it lists only one boot on a machine that has rebooted, create the directory (`sudo mkdir -p /var/log/journal`, then `sudo systemctl restart systemd-journald`). Disk use is capped by `SystemMaxUse=`, which defaults to 10% of the filesystem, capped at 4 GiB.

Reading other users' and system logs needs root or membership in a group that can read the journal: `systemd-journal` on any distribution, and per the journalctl manual also `adm` and `wheel`. Without that, `journalctl` shows only your own user's messages and prints a hint saying so.

### The commands you will use daily

| Goal | Command |
|---|---|
| One service's logs, newest at the bottom | `journalctl -u orders` |
| Follow live | `journalctl -u orders -f` |
| Jump to the end | `journalctl -u orders -e` |
| Last 50 lines | `journalctl -u orders -n 50` |
| Since this boot / previous boot | `journalctl -b` / `journalctl -b -1` |
| Time window | `journalctl --since "2026-11-30 03:00" --until "2026-11-30 03:30"` |
| Only errors and worse | `journalctl -p err -b` |
| Kernel messages (like `dmesg`) | `journalctl -k` |
| JSON for scripts | `journalctl -u orders -o json --since today` |
| Disk usage / trim old logs | `journalctl --disk-usage` / `sudo journalctl --vacuum-time=14d` |

Filters combine: `journalctl -u orders -u nginx --since "10 min ago" -p warning` shows warnings and worse from two services in the last 10 minutes, interleaved by time. That interleaving is often the fastest way to see cause and effect.

## Worked example

You deploy the `orders` unit above to a fresh Ubuntu server (the steps are identical on Fedora except the package commands). Then it does not stay up.

**Step 1: install runtime dependencies and pin the one that matters.**

```bash
sudo apt update
sudo apt install -y postgresql-client
sudo apt-mark hold postgresql-client
# Fedora/RHEL: sudo dnf install -y postgresql && sudo dnf versionlock add postgresql
```

**Step 2: create the user, place the files, enable the unit.**

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin orders
sudo install -d -o root -g orders -m 0750 /etc/orders
sudo install -o root -g orders -m 0640 orders.env /etc/orders/orders.env
sudo cp orders.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now orders
```

**Step 3: it fails. Read the status, then the journal.**

```anim
{
  "type": "terminal",
  "title": "Diagnosing a service that will not stay up",
  "frames": [
    { "lines": ["$ systemctl status orders --no-pager", "× orders.service - Orders API", "     Loaded: loaded (/etc/systemd/system/orders.service; enabled; preset: enabled)", "     Active: failed (Result: start-limit-hit) since Mon 2026-11-30 10:02:21 UTC"], "caption": "Status says failed, and the result is start-limit-hit (simplified output)." },
    { "lines": ["$ journalctl -u orders -n 6 --no-pager", "orders-server[4121]: error: DATABASE_URL is not set", "systemd[1]: orders.service: Main process exited, code=exited, status=1/FAILURE", "systemd[1]: orders.service: Failed with result 'exit-code'.", "systemd[1]: orders.service: Scheduled restart job, restart counter is at 5.", "systemd[1]: orders.service: Start request repeated too quickly.", "systemd[1]: orders.service: Failed with result 'start-limit-hit'."], "caption": "The journal shows the app's own error, then systemd's restart decisions." },
    { "lines": ["$ sudoedit /etc/orders/orders.env", "$ sudo systemctl reset-failed orders", "$ sudo systemctl start orders"], "caption": "Fix the env file, clear the failed state, start again." },
    { "lines": ["$ journalctl -u orders -n 2 --no-pager", "systemd[1]: Started orders.service - Orders API.", "orders-server[4377]: listening on 127.0.0.1:8000"], "caption": "The service starts and logs that it is listening." }
  ]
}
```

Notice the order of reading. `systemctl status` tells you *what* systemd decided. The journal shows *why*, starting with the app's own line before systemd's. The timestamps and host columns are trimmed here to fit; the real lines start with something like `Nov 30 10:02:19 web1`. The exact wording of systemd's messages varies a little between versions.

**Step 4: check the restart policy works.** Kill the process the way a crash would: `sudo systemctl kill --signal=SIGKILL orders`. Two seconds later `systemctl status orders` shows a new main PID and `journalctl -u orders -n 3` shows "Scheduled restart job". A clean `sudo systemctl stop orders` does not trigger a restart.

**Step 5: check it comes back after a reboot.** `systemctl is-enabled orders` prints `enabled`. After `sudo reboot`, `journalctl -u orders -b` shows it started in this boot.

```anim
{
  "type": "bars",
  "title": "Downtime per incident from the opening (illustrative)",
  "unit": "minutes",
  "frames": [
    { "bars": [{ "label": "Crash, tmux", "value": 300 }, { "label": "Reboot, tmux", "value": 45 }], "caption": "Without a service manager, a 03:10 crash waits 5 hours for a human." },
    { "bars": [{ "label": "Crash, tmux", "value": 300 }, { "label": "Reboot, tmux", "value": 45 }, { "label": "Crash, unit", "value": 0.03 }, { "label": "Reboot, unit", "value": 1 }], "highlight": ["Crash, unit", "Reboot, unit"], "caption": "With the unit, a crash costs RestartSec, 2 s, and a reboot about the boot time." }
  ]
}
```

Notice the scale. The improvement is not a few percent; it removes a human from the recovery path. The figures are illustrative, and a reboot's real cost depends on the hardware.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Distribution packages | Signed, security updates from the distribution | Versions can be old | System tools, runtimes you do not need bleeding-edge |
| Vendor repository | Newer versions, still updated by the package manager | You trust another signing key | You need a newer database or runtime |
| Pinning / holding | Predictable versions across a fleet | Misses security fixes until unpinned | A dependency has broken you before |
| systemd unit | Boot start, restarts, sandboxing, journal | Learning unit syntax | Any long-running process on a host |
| Containers (lessons 16 to 20) | App and its dependencies ship together | Image builds, registry, runtime | Many apps per host, or the same app on many hosts |

Failure modes to plan for:

- **Restart loops that hide the problem.** Without a start limit and alerts on failed units, a broken service restarts forever and fills the journal. Keep the start limit and alert on `systemctl list-units --failed`.
- **Logs lost at reboot.** Volatile journal storage means the evidence for a crash that caused a reboot is gone. Make the journal persistent on servers.
- **Drift between servers.** Unpinned `upgrade` on different days gives different versions. Pin what matters and upgrade on purpose.

## Common mistakes

- **Running the app in `tmux` or with `nohup`:** nothing restarts it and nothing starts it at boot. Write a unit.
- **Editing files in `/usr/lib/systemd/system/`:** the next package upgrade overwrites your change. Use `systemctl edit` or put your unit in `/etc/systemd/system/`.
- **Forgetting `daemon-reload`:** systemd keeps using the old unit and warns that the file changed on disk. Reload after every edit.
- **`After=` without `Wants=`, or the reverse:** you either do not start the dependency or do not wait for it. Use both.
- **Running services as root:** a bug in the app becomes root access. Set `User=` and sandboxing directives.
- **Logging only to a file the app rotates itself:** you lose the journal's filters and timestamps. Log to stdout and stderr.
- **`sudo pip install` into the system Python:** it can break tools the OS depends on. Use a virtual environment owned by the app.

## In an interview

You will be asked "how would you run this app on a Linux server?" or "a service keeps restarting; what do you check?"

A strong answer covers: a dedicated system user; a unit in `/etc/systemd/system/` with `Restart=on-failure`, a start limit, `After=` and `Wants=` for dependencies and sandboxing directives; `enable --now`; logs to stdout read with `journalctl -u`; persistent journal storage; and pinned versions for the packages that matter.

Likely follow-ups:

- **"What is the difference between `Requires=` and `After=`?"** `Requires=` (and `Wants=`) decide which units start together. `After=` decides the order. They are independent, so you usually set both.
- **"How does systemd stop a service?"** It sends SIGTERM to every process in the unit's cgroup, waits `TimeoutStopSec=` (90 s by default), then sends SIGKILL.
- **"How do you see logs from the boot before a crash?"** `journalctl -b -1`, which works only if the journal is persistent.

## Practice

1. A unit has `Requires=redis.service` but no `After=`. The app crashes at boot about half the time with "connection refused". Why, and what is the fix?

> [!TIP]
> **Answer:** `Requires=` pulls Redis into the boot transaction but does not order it, so both start in parallel and the app sometimes connects before Redis is listening. Add `After=redis.service`. Better still, make the app retry its first connection, since Redis being started does not always mean it is ready.

2. A service has the default `RestartSec=100ms` and the default start limit of 5 starts in 10 s, and it exits immediately on startup. Roughly how long until systemd gives up, and what result does it record?

> [!TIP]
> **Answer:** Five starts about 100 ms apart take roughly half a second (plus the time each start takes). The next start is refused, and the unit is marked failed with result `start-limit-hit`. Raise `RestartSec=` or the interval so a brief dependency outage does not exhaust the limit.

3. You need the error lines from `nginx` and your `orders` service around a 503 spike at 14:05 today. Write one command.

> [!TIP]
> **Answer:** `journalctl -u nginx -u orders --since "14:00" --until "14:10" -p err`. The journal interleaves both units by time, so you can see which one failed first.

## Recap

- apt/dpkg and dnf/rpm install signed packages with tracked versions; use `apt-mark hold` or `dnf versionlock` to pin, and revisit pins.
- systemd starts units at boot, restarts them, sandboxes them and captures their output.
- `Wants=`/`Requires=` decide what starts; `After=` decides the order. Use both.
- A good service unit sets `User=`, `Restart=on-failure`, a start limit, `TimeoutStopSec=` and sandboxing such as `ProtectSystem=strict`.
- Put your units and overrides in `/etc/systemd/system/` and run `daemon-reload` after edits.
- Read logs with `journalctl -u`, `-f`, `-b`, `--since` and `-p`, and make the journal persistent on servers.

## Further reading

- [systemd.service(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html): `Type=`, `Restart=`, `ExecStart=` and the stop sequence.
- [systemd.unit(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html): dependencies, ordering, start limits and unit file locations.
- [systemd.exec(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html): `User=`, environment and the sandboxing directives.
- [journalctl(1)](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html): every filter and output format, and who may read which logs.
- [journald.conf(5)](https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html): storage modes, size limits and rate limiting.
- [apt_preferences(5)](https://manpages.debian.org/stable/apt/apt_preferences.5.en.html): pinning priorities for Debian and Ubuntu repositories.
