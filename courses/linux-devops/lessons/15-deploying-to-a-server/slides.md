---
title: "Deploying to a server"
subtitle: "Module 3: Networking and servers"
---

<!-- layout: title -->
# Deploying to a server
From a fresh machine to a release you can roll back in seconds.

???
This lesson puts the whole module together. We prepare a fresh server, run an app as a service behind Nginx with TLS, and build a deploy that is atomic and can roll back in seconds. Then we write it down so anyone can repeat it.

---

<!-- layout: numbers -->
# The git pull deploy
- **1** half-finished `pip install` left mixed code live
- **90 min** of downtime to find the old version
- **1** person who knew the steps, on a train

???
Here is a deploy process many teams start with: log in as root, git pull, restart. It works until a build fails halfway. Then the code on disk is half old, half new, and only one person knows how to get back.

---

<!-- layout: bullets -->
# Two properties every deploy needs
- **Atomic:** users see old or new, never a mix
- **Reversible:** rollback is one command, in seconds
- **Repeatable:** written down, runs the same every time

???
Atomic means the switch happens in one step after everything is ready. Reversible means the old version is still on disk, so rollback does not rebuild anything. Repeatable means the steps live in a script and a runbook, not in someone's memory.

---

<!-- layout: diagram -->
# Layers, then a release on top
```mermaid
flowchart TD
    FW[Firewall] --> NG["Nginx: TLS"]
    NG --> SV["notes.service"]
    SV --> CUR["current symlink"]
    CUR --> R["releases/v1.4.1"]
    SV --> ENV["notes.env secrets"]
```
Deploys only touch the top layer.

???
The firewall, Nginx and the systemd unit change rarely. The service always runs whatever the current symlink points at. A deploy builds a new release directory and repoints the link. Secrets and uploads live outside the releases, so they survive every switch.

---

<!-- layout: section -->
# Preparing the server
Apply the module, in order.

???
These steps run once per server. Each one comes from an earlier lesson, and the order matters because each step assumes the one before.

---

<!-- layout: bullets -->
# One-time setup, in order
- DNS `A` record, TTL **300 s** during setup
- Personal admin user, then harden SSH
- nftables: 22 restricted, 80 and 443 open
- unattended-upgrades on
- Users `notes` (runs app) and `deploy` (installs it)
- `/etc/notes/notes.env`, mode **640**, group `notes`

???
DNS first so it has time to propagate. Then a personal admin account and the SSH hardening from lesson eleven, and the firewall and updates from lesson fourteen. Two accounts with separate jobs: one runs the app and cannot write its code, one installs code and never runs it. Secrets go in an environment file only the app can read.

---

<!-- layout: code -->
# The systemd unit
```ini
[Service]
User=notes
WorkingDirectory=/srv/notes/current
EnvironmentFile=/etc/notes/notes.env
ExecStart=/srv/notes/current/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 app:app
Restart=on-failure
RestartSec=2
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/srv/notes/shared
PrivateTmp=true
```

???
The app runs as notes, bound to loopback so only Nginx can reach it. It restarts two seconds after a crash. The sandboxing lines make the file system read-only except the shared directory, so a compromised app cannot rewrite code or system files. systemd resolves the current symlink at start, so the restart is the switch.

---

<!-- layout: statement -->
# Bind to 127.0.0.1, sudo for one command
`deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart notes`

???
The app never listens on a public interface, so TLS and the proxy cannot be bypassed. The deploy user gets exactly one privileged command, restarting the app. Edit that sudoers file with visudo so a syntax error cannot lock everyone out of sudo.

---

<!-- layout: section -->
# Releases
Build aside, switch atomically, check, roll back.

???
Now the part that runs on every deploy. The script builds a release next to the live one, switches only after the build succeeds, and checks health before declaring success.

---

<!-- layout: code -->
# The heart of deploy.sh
```bash
set -euo pipefail
git clone --depth 1 --branch "$TAG" "$REPO" "$RELEASE"
python3 -m venv "$RELEASE/venv"
"$RELEASE/venv/bin/pip" install -r "$RELEASE/requirements.txt"

ln -sfn "$RELEASE" "$BASE/current.tmp"
mv -T "$BASE/current.tmp" "$BASE/current"
sudo systemctl restart notes

curl -fsS "$HEALTH_URL"   # polled 10 times, else switch back
```

???
set e stops the script at the first failure, so a broken build never goes live. The release is built in its own directory. The link is created under a temporary name and moved into place, which is a single rename and therefore atomic. Then a health check decides whether to keep the release or switch back.

---

<!-- layout: anim -->
# Deploy and roll back with a symlink

```anim
{
  "type": "array",
  "title": "The current symlink across a deploy and a rollback",
  "frames": [
    { "values": ["v1.3.2", "v1.4.0", "-"], "pointers": { "current": 1 }, "highlight": [1], "caption": "current points at v1.4.0; v1.3.2 stays on disk." },
    { "values": ["v1.3.2", "v1.4.0", "v1.4.1"], "pointers": { "current": 1 }, "highlight": [2], "caption": "The script builds v1.4.1 in its own directory; users still get v1.4.0." },
    { "values": ["v1.3.2", "v1.4.0", "v1.4.1"], "pointers": { "current": 2 }, "done": [2], "caption": "One rename moves current to v1.4.1, then the service restarts." },
    { "values": ["v1.3.2", "v1.4.0", "v1.4.1"], "pointers": { "current": 1 }, "muted": [2], "highlight": [1], "caption": "A bug is found: repoint to v1.4.0 and restart, done in seconds." }
  ]
}
```

Rollback rebuilds nothing.

???
current starts on version one point four point zero. The new release is built beside it while users keep the old one. One rename moves the pointer, and a restart makes it live. When a bug turns up, the same two steps point back at the old release, which is still on disk with its exact dependencies.

---

<!-- layout: anim -->
# First deploy, then TLS

```anim
{
  "type": "terminal",
  "title": "First deploy, then TLS",
  "frames": [
    { "lines": ["$ ./deploy.sh v1.4.0", "==> building v1.4.0 in /srv/notes/releases/20261128-101500-v1.4.0"], "caption": "Clone the tag into a new release directory and build its venv." },
    { "lines": ["$ ./deploy.sh v1.4.0", "==> building v1.4.0 in /srv/notes/releases/20261128-101500-v1.4.0", "==> switching to /srv/notes/releases/20261128-101500-v1.4.0", "==> healthy after 2 check(s)"], "caption": "Point current at it, restart, and pass the health check." },
    { "lines": ["$ sudo certbot certonly --webroot -w /var/www/acme -d notes.example.com \\", "    --deploy-hook \"systemctl reload nginx\"", "Successfully received certificate."], "caption": "Issue the certificate over HTTP-01 (output simplified)." },
    { "lines": ["$ sudo nginx -t && sudo systemctl reload nginx", "nginx: configuration file /etc/nginx/nginx.conf test is successful", "$ curl -sI https://notes.example.com | head -1", "HTTP/2 200"], "caption": "Switch to the TLS config, reload, and check from outside: HTTP/2 200." }
  ]
}
```

???
The script builds the first release, switches to it and passes the health check on loopback. Only then do we issue the certificate over HTTP-01 with a reload hook. After switching Nginx to the TLS config and reloading, a request from outside returns HTTP/2 two hundred. Because the app was already healthy, any TLS failure must be in Nginx or the certificate.

---

<!-- layout: diagram -->
# Two safety points
```mermaid
flowchart TD
    B[Build release] -->|fails| X[Stop: current untouched]
    B --> C[Switch and restart]
    C --> E{"healthz OK in 20 s?"}
    E -->|yes| F[Keep, prune old]
    E -->|no| G[Switch back]
```

???
A failed build stops before the switch, so users never see it. A release that builds but fails at runtime is reverted automatically within about twenty seconds. In the worked example, that turned what had been a ninety-minute outage into twenty seconds of errors.

---

<!-- layout: compare -->
# Restart in place versus two instances
## Restart in place
- One instance, simple
- A few seconds of 502s per deploy
- Fine for small, low-traffic apps
## Two instances, one at a time
- Nginx upstream with two ports
- Restart one, wait for health, then the other
- No user-visible errors

???
Restarting a single instance means requests during those seconds get bad gateway from Nginx. Running two instances behind an upstream and restarting them in turn removes that gap at the cost of more memory and config. Choose based on whether seconds of errors matter.

---

<!-- layout: bullets -->
# What a symlink cannot roll back
- **Database schema** changes made by the new release
- Add columns first, use them in the next release
- Remove old columns only when no release needs them
- Data written by the new version stays written

???
Code rollback is instant, but the database moves forward. If a migration dropped a column the old release needs, switching back fails. Expand-then-contract migrations keep the previous release able to run against the new schema.

---

<!-- layout: quiz -->
# pip install fails halfway through a deploy. What do users see?
- A mix of old and new code
- A 502 until someone fixes it
- The old release, unchanged (correct)
- The new release without dependencies

???
set e stops the script before the switch. current still points at the old release, and the service was never restarted. That is the whole point of building aside.

---

<!-- layout: recap -->
# Recap
- Layers bottom up: DNS, SSH, firewall, updates, users, unit, proxy, TLS
- App as a system user on `127.0.0.1`, sandboxed by systemd
- Release directories, `current` switched with `mv -T`
- Health check with automatic rollback
- Backward-compatible migrations and a tested runbook

???
That completes the module: a server you can reach safely, that speaks HTTPS, that is closed and patched, and that you can deploy to and roll back from in seconds. Next module we package the app in a container and see how much of this setup moves into the image.
