---
title: "Deploying to a server"
slug: "15-deploying-to-a-server"
number: 15
module: "servers"
summary: "An end-to-end deployment: a hardened server, an app user, releases with an atomic switch, a systemd unit, Nginx with TLS, logs, updates and rollback."
objectives:
  - "Deploy an app to a fresh server"
  - "Roll out an update and roll it back"
  - "Document a repeatable deployment"
prerequisites: ["11-ssh-and-remote-access", "12-dns-http-and-tls", "13-reverse-proxies-and-nginx", "14-firewalls-and-hardening"]
estimatedMinutes: 40
status: "review"
sources:
  - title: "systemd.service(5)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html"
  - title: "systemd.exec(5): sandboxing options"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html"
  - title: "nginx: ngx_http_proxy_module"
    url: "https://nginx.org/en/docs/http/ngx_http_proxy_module.html"
  - title: "Let's Encrypt: Getting Started"
    url: "https://letsencrypt.org/getting-started/"
  - title: "OpenSSH manual pages"
    url: "https://www.openssh.org/manual.html"
  - title: "The Twelve-Factor App: Config"
    url: "https://12factor.net/config"
---

## Why this matters

A small team runs a notes app. Deploys work like this: someone SSHs in as root, runs `git pull` in `/var/www/notes`, restarts the app in a `tmux` window, and checks the site in a browser. It mostly works. Then one Friday a dependency upgrade fails halfway through `pip install`. The code on disk is half new and half old, the app will not start, and the only person who knows the steps is on a train. The site is down for 90 minutes while someone figures out how to get back to the old version.

Nothing in that story needed new technology. Each piece already appeared in this module: SSH keys, DNS, TLS, a reverse proxy, a firewall. What was missing was putting them together in a fixed order, with two properties every deploy should have:

1. **A deploy is atomic.** Users see either the old version or the new one, never a mix.
2. **A rollback is one command and takes seconds,** because the old version is still on disk.

This lesson walks through a complete deployment of a small Python web app to a fresh Ubuntu or Debian server, then shows how to update it, roll it back, and write it down so anyone on the team can repeat it.

## Mental model

Think of the server as layers you build bottom up, then a **release** you swap in and out on top. The base layers change rarely: the OS, users, firewall, Nginx and the systemd unit. The release changes on every deploy. Because the layers are separate, a deploy only touches the top one.

```mermaid
flowchart TD
    I[Internet] -->|"80, 443"| FW[nftables firewall]
    FW --> NG["Nginx: TLS, static files"]
    NG -->|"127.0.0.1:8000"| SV["systemd unit: notes.service"]
    SV --> CUR["/srv/notes/current symlink"]
    CUR --> R2["releases/v1.4.1"]
    R2 --> SH["shared/ uploads"]
    SV --> ENV["/etc/notes/notes.env secrets"]
```

Notice the symlink. The systemd unit always starts `/srv/notes/current`. A deploy builds a complete new release directory next to the old ones, then changes where `current` points. Switching back is the same operation with an older target. Secrets and user uploads live outside the release directories, so they survive every switch.

## Preparing the server

These steps run once per server. They apply the earlier lessons in order. Do them in this order, because each one assumes the one before it.

```mermaid
flowchart LR
    D[DNS record] --> A[Admin user + key]
    A --> S[Harden SSH]
    S --> F[Firewall]
    F --> U[Auto updates]
    U --> P[Packages + users]
    P --> SV[Unit file]
    SV --> R[First release]
    R --> T[Nginx + TLS]
```

Notice where DNS sits: first, because it needs time to propagate and because the certificate step at the end depends on it. TLS comes last, after the app is already healthy on loopback, so each step can be tested on its own.

### Step 1: DNS and first login

Create an `A` record (and `AAAA` if the server has IPv6) for `notes.example.com` pointing at the server, with a TTL of 300 seconds while you set up. Log in with the access the provider gave you, then create a personal admin account with your SSH key and `sudo` rights:

```bash
sudo adduser ana
sudo usermod -aG sudo ana
sudo mkdir -p /home/ana/.ssh
sudo cp ~/.ssh/authorized_keys /home/ana/.ssh/authorized_keys
sudo chown -R ana:ana /home/ana/.ssh
sudo chmod 700 /home/ana/.ssh
sudo chmod 600 /home/ana/.ssh/authorized_keys
```

The `sudo` group is the Debian and Ubuntu name; RHEL-family systems use `wheel`. The `cp` line assumes the provider put your key in the current account's `authorized_keys`. Test a login as `ana` in a new terminal before going further.

### Step 2: SSH, firewall and updates

Apply the SSH drop-in from lesson 11 with `AllowUsers ana deploy`, then `sudo sshd -t` and a reload. Apply the nftables ruleset from lesson 14 with the rollback timer, allowing 22 from your admin addresses plus 80 and 443 from anywhere. Install and enable `unattended-upgrades`. At this point the server is closed except for SSH and the web ports, and it patches itself.

### Step 3: packages and users

```bash
sudo apt update
sudo apt install -y nginx python3-venv git certbot
sudo useradd --system --home-dir /srv/notes --shell /usr/sbin/nologin notes
sudo adduser --disabled-password --gecos "" deploy
```

Two accounts, two jobs. **`notes`** is a system user that runs the app. It has no shell and no password, and it cannot write its own code. **`deploy`** is the account that installs releases. It owns the code but never runs it. If an attacker finds a bug in the app, they get the powers of `notes`, which cannot modify the code that runs, cannot read other users' homes and cannot log in.

### Step 4: directories and secrets

```bash
sudo mkdir -p /srv/notes/releases /srv/notes/shared /etc/notes
sudo chown deploy:deploy /srv/notes /srv/notes/releases
sudo chown notes:notes /srv/notes/shared
sudo install -m 640 -o root -g notes /dev/null /etc/notes/notes.env
sudoedit /etc/notes/notes.env
```

The environment file holds configuration that differs between environments and secrets that must never be in git:

```text
DATABASE_URL=postgresql://notes@127.0.0.1/notes
SECRET_KEY=replace-with-a-long-random-value
UPLOAD_DIR=/srv/notes/shared/uploads
```

Mode `640` with group `notes` means root can write it, the app can read it, and nobody else can see it. Keeping config in the environment, not in code, is the approach the Twelve-Factor App guide describes.

| Path | Owner | Mode | Contents | Changes on deploy? |
|---|---|---|---|---|
| `/srv/notes/releases/<id>/` | deploy | 755 | Code and its virtualenv | New directory each time |
| `/srv/notes/current` | deploy | symlink | Points at one release | Repointed |
| `/srv/notes/shared/` | notes | 750 | Uploads, app-written data | Never |
| `/etc/notes/notes.env` | root:notes | 640 | Config and secrets | Rarely, by hand |
| `/etc/systemd/system/notes.service` | root | 644 | How to run the app | Rarely |

## The service and the proxy

### The systemd unit

The unit file tells systemd how to run the app, as which user, with what limits, and what to do when it crashes:

```ini
# /etc/systemd/system/notes.service
[Unit]
Description=Notes web app
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=notes
Group=notes
WorkingDirectory=/srv/notes/current
EnvironmentFile=/etc/notes/notes.env
ExecStart=/srv/notes/current/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 app:app
Restart=on-failure
RestartSec=2
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/srv/notes/shared

[Install]
WantedBy=multi-user.target
```

The important lines:

- `User=notes` runs the app as the unprivileged user.
- `--bind 127.0.0.1:8000` keeps the app off the public network. Only Nginx talks to it. Gunicorn is one Python app server; any server that listens on a local port fits the same pattern.
- `Restart=on-failure` with `RestartSec=2` restarts a crashed app after 2 seconds.
- `ProtectSystem=strict` mounts the whole file system read-only for this service, and `ReadWritePaths` opens only the shared directory. `ProtectHome=true` hides `/home`. `PrivateTmp=true` gives the app its own `/tmp`. `NoNewPrivileges=true` stops it from gaining privileges through setuid programs. If the app is compromised, these limit what the attacker can touch.

systemd resolves the `current` symlink when the service **starts**. A running app keeps using the release it started from, so after repointing `current` you must restart the service. That is a feature: the switch is exactly the restart, not some random moment.

Load it with `sudo systemctl daemon-reload` and `sudo systemctl enable notes`. Do not start it yet; there is no release.

### The deploy user's one privilege

The deploy user needs to restart the app and nothing else. A sudoers drop-in grants exactly that:

```text
deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart notes
```

Save it with `sudo visudo -f /etc/sudoers.d/deploy`, which checks the syntax before saving. A broken sudoers file can lock everyone out of `sudo`.

### Nginx and TLS

Start with a plain HTTP site, because certbot's HTTP-01 challenge needs port 80 to answer before a certificate exists. Then issue the certificate and switch to the full config from lesson 13, reduced to one backend:

```nginx
# /etc/nginx/conf.d/notes.conf
server {
    listen 80;
    listen [::]:80;
    server_name notes.example.com;

    location /.well-known/acme-challenge/ {
        root /var/www/acme;
    }

    location / {
        return 301 https://notes.example.com$request_uri;
    }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name notes.example.com;

    ssl_certificate     /etc/letsencrypt/live/notes.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/notes.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;

    location /static/ {
        root /srv/notes/current;
        expires 7d;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

The certificate command is the one from lesson 12: `sudo certbot certonly --webroot -w /var/www/acme -d notes.example.com --deploy-hook "systemctl reload nginx"`. Run `sudo nginx -t` and reload. Static files are served straight from the current release, so they switch with it.

## Releases, updates and rollback

### The deploy script

A deploy is a sequence that must run the same way every time, so it belongs in a script, not in someone's memory. This one runs on the server as `deploy`:

```bash
#!/usr/bin/env bash
# deploy.sh: build a release from a git tag, switch to it, roll back if unhealthy.
# Usage: deploy.sh v1.4.1   (run on the server as the deploy user)
set -euo pipefail

APP=notes
BASE=/srv/$APP
REPO=git@git.example.com:team/notes.git
TAG=${1:?usage: deploy.sh <git-tag>}
RELEASE=$BASE/releases/$(date +%Y%m%d-%H%M%S)-$TAG
HEALTH_URL=http://127.0.0.1:8000/healthz
KEEP=5

previous=$(readlink -f "$BASE/current" || true)

switch_to() {
    ln -sfn "$1" "$BASE/current.tmp"
    mv -T "$BASE/current.tmp" "$BASE/current"
    sudo systemctl restart "$APP"
}

echo "==> building $TAG in $RELEASE"
git clone --quiet --depth 1 --branch "$TAG" "$REPO" "$RELEASE"
python3 -m venv "$RELEASE/venv"
"$RELEASE/venv/bin/pip" install --quiet -r "$RELEASE/requirements.txt"

echo "==> switching to $RELEASE"
switch_to "$RELEASE"

for i in $(seq 1 10); do
    if curl -fsS --max-time 2 "$HEALTH_URL" > /dev/null; then
        echo "==> healthy after $i check(s)"
        ls -1dt "$BASE"/releases/* | tail -n +$((KEEP + 1)) | xargs -r rm -rf
        exit 0
    fi
    sleep 2
done

echo "==> unhealthy, rolling back to ${previous:-nothing}" >&2
if [[ -n "$previous" && -d "$previous" ]]; then
    switch_to "$previous"
fi
exit 1
```

What each part guarantees:

- `set -euo pipefail` stops the script at the first failed command. If `pip install` fails, the script exits **before** switching, and users never see the broken release.
- The release is built in a fresh directory named by time and tag. Nothing the running app uses is touched during the build.
- `ln -sfn` to a temporary name, then `mv -T`, makes the switch atomic. A plain `ln -sfn` onto `current` removes the old link and creates a new one, leaving a tiny window with no link at all. `mv -T` uses a single `rename` system call, which replaces the link in one step.
- The health check polls `/healthz` up to 10 times, 2 seconds apart. If the new release never answers, the script switches back and exits with an error.
- Only the 5 newest releases are kept, so disk use stays bounded while recent rollbacks stay one command away.

The repository URL uses SSH. Give the server a **read-only deploy key** for that one repository, as in lesson 11, rather than a personal key.

```mermaid
flowchart TD
    A[Clone tag into new release dir] --> B[Create venv, install deps]
    B -->|fails| X[Exit: current untouched]
    B --> C[Repoint current atomically]
    C --> D[Restart service]
    D --> E{"/healthz OK within 20 s?"}
    E -->|yes| F[Prune old releases]
    E -->|no| G[Repoint to previous, restart]
```

Notice that there are two safety points. A failed build never reaches users. A release that builds but fails at runtime is reverted automatically within about 20 seconds.

### Rolling back by hand

Sometimes the new release passes its health check but has a bug users find later. Because old releases are still on disk, a manual rollback is a repoint and a restart:

```bash
ls -1t /srv/notes/releases
ln -sfn /srv/notes/releases/20261128-101500-v1.4.0 /srv/notes/current.tmp
mv -T /srv/notes/current.tmp /srv/notes/current
sudo systemctl restart notes
```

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

Notice that nothing is rebuilt during a rollback. The old release, with its exact dependencies, is already on disk.

The one thing a symlink cannot roll back is the **database**. If v1.4.1 ran a migration that dropped a column v1.4.0 needs, switching code back will not help. The rule that keeps rollback possible is to make schema changes backward compatible: add new columns in one release, start using them in the next, and remove old ones only after no running release needs them.

### Logs

The service's output goes to the systemd journal:

```bash
journalctl -u notes -f                 # follow the app log
journalctl -u notes --since "10 min ago"
systemctl status notes                 # state, PID, last lines of log
sudo tail -f /var/log/nginx/error.log  # proxy-side errors such as 502
```

When the deploy script reports "unhealthy", these are the first two places to look: `journalctl -u notes` for a startup error in the app, and the Nginx error log for connection failures.

## Worked example

You deploy the notes app for the first time on a fresh server at `203.0.113.10`, then ship an update the next day. The preparation steps above are done: DNS points at the server, SSH is hardened, the firewall is on, users and directories exist, the unit is enabled, and Nginx serves port 80.

**First deploy.** As `deploy`, run the script with the first tag:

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

Notice the order: the app is healthy on loopback before TLS is added, so if the HTTPS check fails, you know the problem is in Nginx or the certificate, not the app.

Total time on a prepared server, illustrative: about 1 to 2 minutes, most of it `pip install`.

**Update.** The next day, `./deploy.sh v1.4.1`. The build takes about a minute while users keep using v1.4.0. The switch and restart take about 2 seconds. During those seconds, requests that arrive while gunicorn restarts get `502` from Nginx. For this small app that is acceptable; the trade-off table below shows how to remove it.

**Bad update.** v1.4.2 has a typo in a config import. The build succeeds, the service starts, gunicorn's workers fail to load the app, and `/healthz` never answers. After 10 checks, about 20 seconds, the script prints "unhealthy, rolling back" and switches to v1.4.1. Users saw errors for about 20 seconds instead of 90 minutes. `journalctl -u notes --since "5 min ago"` shows the import error, and the fix ships as v1.4.3.

**Write it down.** The team adds a `DEPLOY.md` to the repository with: the one-time server setup commands in order, the deploy command, the manual rollback command, where logs live, and who has access. The test of the document is simple: someone who has never deployed follows it on a new test server, and it works without asking anyone.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Restart in place (this lesson) | Simple, one instance | A few seconds of 502s per deploy | Small apps, low traffic |
| Two instances behind an `upstream`, restart one at a time | No downtime | Double memory, more config | Any app where seconds of errors matter |
| Build on the server | Nothing extra to run | Build tools on prod; slow if builds are heavy | Small apps, one server |
| Build once in CI, ship an artifact | Same bytes everywhere, faster deploys | A CI pipeline and artifact store | More than one server or environment |
| Manual setup with a runbook | Easy to start | Drift between servers over time | One or two servers |
| Configuration management (later in this course) | Repeatable servers from code | Learning a tool | Anything you will rebuild |

Failure modes to expect:

- **Half-built release goes live.** Caused by building in place, as `git pull` does. Build in a new directory and switch only after success.
- **Rollback breaks on the database.** A migration was not backward compatible. Use expand-then-contract schema changes.
- **Secrets in the repository.** Anyone with read access has production credentials. Keep them in `/etc/notes/notes.env` or a secret store.
- **Disk fills with releases.** No pruning. Keep the newest few.
- **Service runs old code after a deploy.** `current` moved but the service was never restarted. The switch must include the restart.
- **Works for one person only.** The steps live in a shell history. Write the runbook and test it on a fresh server.

## Common mistakes

- **Deploying with `git pull` in the live directory:** a failure halfway leaves mixed code running. Build each release in its own directory.
- **Running the app as root or as the deploy user:** an app bug can rewrite the code or the system. Run as a dedicated system user that cannot write its code.
- **Binding the app to `0.0.0.0`:** users can bypass Nginx, TLS and your headers. Bind to `127.0.0.1`.
- **Skipping the health check:** the script reports success while the app crash-loops. Poll a real endpoint and roll back automatically.
- **Using `ln -sfn` directly on the live link:** there is a moment with no link. Create a temporary link and `mv -T` it into place.
- **Deleting old releases right away:** rollback then means a full rebuild under pressure. Keep a few.

## In an interview

This shows up as "Walk me through deploying a web app to a Linux server" or "How do you roll back a bad deploy?"

A strong answer goes layer by layer: DNS, hardened SSH, a default-drop firewall, a dedicated app user, a systemd unit with restart and sandboxing, a reverse proxy with TLS and automatic renewal, and logs in the journal. For releases, it describes immutable release directories, an atomic switch, a health check with automatic rollback, backward-compatible migrations and a written runbook. It also says what it would change at larger scale: build once in CI, run at least two instances, and manage servers with code.

Likely follow-ups:

- **"How do you get zero downtime?"** Run two instances behind the proxy and restart them one at a time, waiting for each to pass its health check.
- **"Where do secrets live?"** Outside the code: an environment file readable only by the app user, or a secret manager. Never in git.
- **"What if the deploy also changed the database?"** Make schema changes backward compatible so the previous release can still run against the new schema.

## Practice

1. The deploy script's `pip install` fails halfway because a package mirror is down. What do users see, and why?

> [!TIP]
> **Answer:** Nothing changes for them. `set -e` stops the script before `switch_to`, so `current` still points at the old release and the service was never restarted. The half-built directory is unused and can be deleted.

2. A teammate replaces the two-line switch with `ln -sfn "$RELEASE" "$BASE/current"`. What is the risk, and how small is it?

> [!TIP]
> **Answer:** `ln -sfn` removes the old link and then creates the new one, so for a tiny moment `current` does not exist. A process that resolves the path in that moment fails, for example a service restart triggered at that instant. The window is very short, but `ln` to a temporary name plus `mv -T` removes it entirely at no cost.

3. Your health check polls 10 times with 2 seconds between attempts. A release takes 25 seconds to warm up before `/healthz` answers. What happens, and what are two fixes?

> [!TIP]
> **Answer:** The script gives up after about 20 seconds plus request time and rolls back a healthy release. Either raise the number of attempts (for example 20 attempts for about 40 seconds), or make `/healthz` answer as soon as the app can serve requests and move slow warm-up work out of the startup path.

## Recap

- Build the server bottom up: DNS, SSH, firewall, updates, users, unit, proxy, TLS.
- Run the app as a system user that cannot write its code, bound to `127.0.0.1`.
- Each release gets its own directory; `current` is a symlink switched with `mv -T`.
- systemd resolves `current` at start, so the switch is the restart.
- A health check with automatic rollback turns a bad deploy into seconds of errors.
- Keep secrets in a `640` env file, migrations backward compatible, and a tested runbook in the repo.

## Further reading

- [systemd.service(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html): `Type=`, `ExecStart=` and `Restart=` in detail.
- [systemd.exec(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html): `User=`, `EnvironmentFile=` and sandboxing options like `ProtectSystem=`.
- [nginx: ngx_http_proxy_module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html): the proxy directives used in the site config.
- [Let's Encrypt: Getting Started](https://letsencrypt.org/getting-started/): choosing an ACME client and automating renewal.
- [OpenSSH manual pages](https://www.openssh.org/manual.html): deploy keys, `authorized_keys` options and server settings.
- [The Twelve-Factor App: Config](https://12factor.net/config): why configuration belongs in the environment, not in code.
