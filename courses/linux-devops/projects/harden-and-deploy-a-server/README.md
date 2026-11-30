---
title: "Harden and deploy a server"
slug: "harden-and-deploy-a-server"
level: "foundation"
afterLesson: "15-deploying-to-a-server"
summary: "Deploy an app to a fresh Linux server with SSH keys, a firewall, a service unit, Nginx, TLS and a runbook, then prove it with a health check, a restore drill and a rollback test."
estimatedHours: 10
status: "review"
---

## Brief

You have a small web app that runs on your laptop and a fresh Linux machine with nothing on it. Your job is to turn that machine into a server you would trust with real users: only key-based SSH, only the ports it needs, the app running as a service under its own user, Nginx in front with TLS, logs you can read, a nightly backup and a deploy you can undo in under a minute.

The point is not to memorise commands. It is to finish one complete, boring, repeatable deployment and write it down so that someone else could rebuild the server from your notes alone.

**Where it runs.** Use any of these. You do not need to spend money.

| Option | Cost | Notes |
|---|---|---|
| A local VM with Multipass | Free | `multipass launch 24.04 --name web --cpus 2 --memory 2G --disk 10G` gives an Ubuntu VM on Linux, macOS or Windows. |
| A local VM with Vagrant and VirtualBox or libvirt | Free | Good if you want the VM itself defined in a file you can commit. |
| A spare laptop or a Raspberry Pi on your home network | Free (hardware you own) | Treat it as a remote machine: work over SSH only. |
| A small cloud VPS | Hypothetical $5–10 per month | Only option that gives you a public IP for a real Let's Encrypt certificate. Delete it when you finish. |

All prices on this page are hypothetical. Check your provider's current pricing and free tier before you create anything, and set a billing alert.

Pick a 1–2 vCPU, 1–2 GB RAM machine running a current Ubuntu LTS or Debian stable release. Use any app you like: a small Flask, FastAPI, Express or Go service with a `/healthz` endpoint and one table in PostgreSQL or SQLite is ideal.

Read first: [Deploying to a server](../../lessons/15-deploying-to-a-server/index.md), [SSH and remote access](../../lessons/11-ssh-and-remote-access/index.md), [Firewalls and server hardening](../../lessons/14-firewalls-and-hardening/index.md), [Reverse proxies and Nginx](../../lessons/13-reverse-proxies-and-nginx/index.md) and the case study [Deploy a web app on a single server](../../case-studies/01-single-server-web-app/index.md).

## Requirements

Access and hardening:

- Log in only with an SSH key. Password login and direct root login over SSH are disabled, and `sshd -t` passes before every reload.
- A named admin user with `sudo`, and a separate system user (no login shell, no sudo) that runs the app.
- A host firewall that allows only SSH, HTTP and HTTPS inbound. Every other port is closed, including the app's own port, which listens on `127.0.0.1` only.
- Automatic security updates are on, and you know how to check when they last ran.
- Brute-force protection on SSH, such as fail2ban, or a written reason why you chose not to add it.

The app:

- Runs as a systemd service that starts on boot, restarts on failure and logs to the journal.
- At least three systemd sandboxing options set (for example `NoNewPrivileges=`, `ProtectSystem=`, `PrivateTmp=`), with the score from `systemd-analyze security <unit>` recorded before and after.
- Config and secrets live in an environment file readable only by root and the app user, never in the repository.
- Exposes `GET /healthz` that returns 200 only when the app can reach its database.

The front door:

- Nginx terminates TLS and proxies to the app. HTTP redirects to HTTPS.
- TLS certificate: Let's Encrypt with automatic renewal if you have a public IP and a domain. On a local VM, use a local CA such as mkcert, or a self-signed certificate, and say so in the README.
- Access and error logs rotate, and you can show the last 20 errors with one command.

Operations:

- Each release lives in its own directory (for example `/srv/app/releases/<timestamp>`), and a `current` symlink points to the live one. Deploys and rollbacks switch the symlink and restart the service.
- A nightly backup of the database to a second location (a second disk, another VM, or your laptop over `rsync`), kept for at least 7 days.
- A `RUNBOOK.md` that covers: how to deploy, how to roll back, how to restore the database, how to rotate the TLS certificate, and where the logs are.

## Milestones

1. **Machine and access (1.5 h).** Create the VM. Add your key, create the admin user, disable password and root login, and test from a second terminal before you close the first one. Turn on the firewall with only SSH open. Write down the exact steps as you go: they become the first section of the runbook.
2. **App as a service (2 h).** Create the app user and the release directory layout. Copy the first release, write the environment file with mode `0640`, and write the systemd unit. Check `systemctl status`, `journalctl -u <unit> -n 50`, and that the app port is bound to `127.0.0.1` only (`ss -tlnp`). Add sandboxing options and record the `systemd-analyze security` score before and after.
3. **Nginx and TLS (2 h).** Configure Nginx as a reverse proxy with an HTTP-to-HTTPS redirect. Obtain a certificate. Open ports 80 and 443 in the firewall. Run `curl -fsS https://<host>/healthz` from your laptop and from the server itself. If you use Let's Encrypt, run a renewal dry run.
4. **Backups and the restore drill (2 h).** Write a backup script that dumps the database, compresses it, copies it off the machine and deletes copies older than 7 days. Schedule it with a systemd timer or cron. Then run the restore drill described in the rubric and time it.
5. **Deploy, rollback and runbook (2.5 h).** Write `deploy.sh` that uploads a new release, switches the symlink, restarts the service and runs the health check. If the health check fails, it switches back automatically. Ship a deliberately broken release (for example, one that exits on start) and run the rollback test. Finish `RUNBOOK.md`, then ask a friend, or yourself a day later, to follow it on a fresh VM.

## Deliverables

- A repository with the app, `deploy.sh`, the backup script, the systemd unit, the Nginx site file, and an `sshd_config` drop-in. No secrets committed.
- `RUNBOOK.md` with the five procedures listed in the requirements.
- `VERIFY.md` with the evidence for each check in the rubric: the commands you ran and their output (trimmed), and the measured times.
- A short `HARDENING.md` that lists each hardening step, what attack or mistake it prevents, and one thing you chose not to do and why.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| SSH and access | 15% | Keys only, no root login, named admin and app users; `sshd -t` run before reload; tested from a second session | Keys work but password login or root login still possible | Password SSH open |
| Firewall and exposure | 15% | Only 22, 80, 443 reachable; an external port scan (for example `nmap` from your laptop) matches the firewall rules; app port bound to `127.0.0.1` | Firewall on but an extra port open | No firewall, or app port reachable from outside |
| Service and sandboxing | 15% | Unit restarts on failure and starts on boot (proved by `sudo reboot`); sandboxing score improved and recorded | Unit works; no sandboxing | App started by hand or in `tmux` |
| Health check | 10% | `curl -fsS https://<host>/healthz` returns 200; stopping the database makes it fail within 10 seconds; Nginx and TLS verified with `curl -v` | Health endpoint returns 200 but does not check the database | No health check |
| Restore drill | 15% | Drop the table or delete the database, restore from last night's off-machine backup, health check passes; time to restore measured and under 15 minutes (illustrative target); data loss window stated | Backup exists and restores, but not timed or not off-machine | Backup never restored |
| Rollback test | 15% | Broken release deployed; automatic or one-command rollback brings `/healthz` back to 200; time from bad deploy to healthy measured and under 60 seconds (illustrative target) | Rollback works by hand in several steps | No rollback path |
| Runbook and documentation | 15% | Someone else rebuilt the server from `RUNBOOK.md` alone, and you fixed the gaps they found | Runbook complete but untested | Missing or partial |

## Stretch goals

- Describe the VM itself in code: a Vagrantfile or a cloud-init file that installs packages and creates the users, so a rebuild needs one command.
- Ship logs to a second machine with journald remote or rsyslog, and show they survive deleting the first VM.
- Add a second app instance on another port and let Nginx balance between them, then deploy with zero failed requests while a load generator runs.
- Add an uptime check from outside the machine (a cron job on your laptop is fine) that tells you when `/healthz` fails twice in a row.

## Hints

- Keep one SSH session open while you change `sshd_config`. If the new config locks you out, you can still fix it from the open session.
- Enable the firewall only after you have allowed SSH. On a cloud VPS, the provider's web console is your last way in, so find it before you need it.
- `journalctl -u <unit> -f` in one terminal while you run `systemctl restart <unit>` in another shows startup errors as they happen.
- A health check that always returns 200 only proves the process is alive. Make it touch the database with a cheap query such as `SELECT 1`.
- A backup you have never restored is a guess. The restore drill is where most people find that the dump was empty, the path was wrong, or the copy never left the machine.
- Time the drills with a stopwatch and write the numbers down. "It felt quick" is not evidence.
