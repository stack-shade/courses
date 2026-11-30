---
title: "Firewalls and server hardening"
slug: "14-firewalls-and-hardening"
number: 14
module: "servers"
summary: "Packet filtering with nftables, ufw and firewalld as front-ends, automatic security updates, fail2ban and a practical hardening checklist."
objectives:
  - "Allow only the ports a server needs"
  - "Keep a server patched automatically"
  - "Apply a practical hardening checklist"
prerequisites: ["10-linux-networking", "11-ssh-and-remote-access"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "nftables wiki"
    url: "https://wiki.nftables.org/"
  - title: "nft(8) manual page"
    url: "https://www.netfilter.org/projects/nftables/manpage.html"
  - title: "firewalld documentation"
    url: "https://firewalld.org/documentation/"
  - title: "Ubuntu Server documentation: automatic updates"
    url: "https://ubuntu.com/server/docs/how-to/software/automatic-updates/"
  - title: "Debian wiki: UnattendedUpgrades"
    url: "https://wiki.debian.org/UnattendedUpgrades"
  - title: "Fail2ban project"
    url: "https://github.com/fail2ban/fail2ban"
---

## Why this matters

You set up a server for a small app. To make debugging easy during setup, you let the database listen on all interfaces. The app works, you move on. Three weeks later, `ss -tlnp` shows what you forgot:

```text
LISTEN 0 128   0.0.0.0:22     0.0.0.0:*  users:(("sshd",pid=611,fd=3))
LISTEN 0 511   0.0.0.0:80     0.0.0.0:*  users:(("nginx",pid=902,fd=6))
LISTEN 0 511   0.0.0.0:443    0.0.0.0:*  users:(("nginx",pid=902,fd=7))
LISTEN 0 244   0.0.0.0:5432   0.0.0.0:*  users:(("postgres",pid=733,fd=7))
LISTEN 0 511   0.0.0.0:6379   0.0.0.0:*  users:(("redis-server",pid=701,fd=6))
```

Five listening services, and only three should face the internet. A database or cache reachable from anywhere is one weak password or one unpatched bug away from a breach. Scanners that sweep the internet look for exactly these ports.

Two things went wrong. Nothing filtered incoming packets, so every listening socket was public. And nothing would have patched those services if a vulnerability came out next week. This lesson fixes both: a firewall that allows only what you name, automatic security updates, a tool that blocks repeat offenders, and a short checklist you can apply to any new server.

## Mental model

A host firewall is a bouncer with a guest list at each door of the kernel. Every packet that arrives is checked against an ordered list of rules. The first rule that gives a verdict, **accept** or **drop**, decides. If no rule matches, the chain's **policy** decides. A good server firewall has a policy of drop on incoming traffic and a short guest list.

```mermaid
flowchart LR
    P[Packet arrives] --> PR[prerouting]
    PR --> R{"For this host?"}
    R -->|yes| IN[input chain]
    IN --> APP[Local process]
    R -->|no| FW[forward chain]
    FW --> PO[postrouting]
    APP --> OUT[output chain]
    OUT --> PO
```

Notice the hooks. The Linux kernel's packet filtering framework, **netfilter**, offers fixed points where rules can run. Packets for a local service go through `input`. Packets the host routes for others, such as containers or VPN clients, go through `forward`. Packets the host sends go through `output`. A plain web server cares mostly about `input`.

The second key idea is **connection tracking**. The kernel remembers each connection. A reply to a connection your server started, or a later packet in a connection you already accepted, is marked `established`. One rule that accepts `established` packets means you only write rules for **new** connections.

## nftables: the rules themselves

### Tables, chains and rules

**nftables** is the current Linux tool for writing netfilter rules. It replaced the older iptables tools, and on many current distributions the `iptables` command is itself a compatibility layer that writes nftables rules. The structure is:

- A **table** groups chains. The `inet` family covers IPv4 and IPv6 in one table.
- A **chain** attaches to a hook, with a type, a priority and a policy.
- A **rule** is a match plus a verdict, such as `tcp dport 22 accept`.
- A **set** is a named list of addresses or ports that rules can match against.

Here is a complete ruleset for a web server. It is written to `/etc/nftables.conf`, which the `nftables` systemd service loads at boot on Debian and Ubuntu. RHEL-family systems keep it under `/etc/sysconfig/` instead.

```text
#!/usr/sbin/nft -f
# /etc/nftables.conf
flush ruleset

table inet filter {
    set admin_v4 {
        type ipv4_addr
        flags interval
        elements = { 198.51.100.20, 203.0.113.0/24 }
    }

    chain input {
        type filter hook input priority filter; policy drop;

        ct state established,related accept
        ct state invalid drop
        iif "lo" accept

        meta l4proto icmp accept
        meta l4proto ipv6-icmp accept

        tcp dport 22 ip saddr @admin_v4 accept
        tcp dport { 80, 443 } accept

        limit rate 5/minute log prefix "nft drop: "
    }

    chain forward {
        type filter hook forward priority filter; policy drop;
    }

    chain output {
        type filter hook output priority filter; policy accept;
    }
}
```

Read the input chain top to bottom:

1. Accept packets in connections already accepted. This one rule handles all reply traffic.
2. Drop packets that conntrack cannot place in any valid connection.
3. Accept everything on the loopback interface, so local services can talk to each other.
4. Accept ICMP and ICMPv6. IPv6 needs ICMPv6 to work at all, for neighbour discovery and path MTU discovery, and ping is useful for debugging.
5. Accept SSH only from the admin set: one office address and one network.
6. Accept HTTP and HTTPS from anyone.
7. Log up to 5 dropped packets per minute, so you can see what is being refused without flooding the log.

Anything left falls to `policy drop`. Postgres on 5432 and Redis on 6379 are now unreachable from outside, even though they still listen on `0.0.0.0`.

```anim
{
  "type": "graph",
  "title": "Three packets through the input chain",
  "nodes": [
    { "id": "pkt", "label": "Packet", "col": 0, "row": 2 },
    { "id": "ct", "label": "established?", "col": 1, "row": 2 },
    { "id": "ssh", "label": "22 from admin?", "col": 2, "row": 2 },
    { "id": "web", "label": "80 or 443?", "col": 3, "row": 2 },
    { "id": "pol", "label": "policy drop", "col": 4, "row": 2 },
    { "id": "acc", "label": "accept", "col": 3, "row": 0 }
  ],
  "edges": [
    { "from": "pkt", "to": "ct" },
    { "from": "ct", "to": "ssh", "label": "no" },
    { "from": "ssh", "to": "web", "label": "no" },
    { "from": "web", "to": "pol", "label": "no" },
    { "from": "ct", "to": "acc", "label": "yes" },
    { "from": "ssh", "to": "acc", "label": "yes" },
    { "from": "web", "to": "acc", "label": "yes" }
  ],
  "frames": [
    { "active": ["pkt", "ct"], "edges": [["pkt", "ct"]], "status": { "pkt": "SYN to 443" }, "caption": "A new connection to port 443 is not established yet." },
    { "active": ["ssh", "web", "acc"], "edges": [["ct", "ssh"], ["ssh", "web"], ["web", "acc"]], "status": { "acc": "443 in" }, "caption": "It skips the SSH rule and matches the web rule: accepted." },
    { "active": ["pkt", "ct", "acc"], "edges": [["pkt", "ct"], ["ct", "acc"]], "status": { "pkt": "next packet" }, "caption": "Later packets in that connection match established and skip the rest." },
    { "active": ["pkt", "ct", "ssh", "web", "pol"], "edges": [["pkt", "ct"], ["ct", "ssh"], ["ssh", "web"], ["web", "pol"]], "status": { "pkt": "SYN to 5432", "pol": "dropped" }, "caption": "A new connection to Postgres matches nothing and hits the drop policy." }
  ]
}
```

Notice that the first rule does most of the work. Once a connection is accepted, every later packet stops at `established`, so the order of the remaining rules mainly affects new connections.

### Applying rules without locking yourself out

A firewall mistake on a remote server can cut your SSH session. Follow these steps in order:

1. Copy the current, working ruleset aside: `sudo nft list ruleset > /root/nft-good.conf`.
2. Check the new file without applying it: `sudo nft -c -f /etc/nftables.conf`.
3. Schedule an automatic rollback in 2 minutes: `sudo systemd-run --on-active=120 --unit=fw-revert /usr/sbin/nft -f /root/nft-good.conf`. The saved file has no `flush ruleset` line, so add one at its top first, or the old rules are appended to the new ones.
4. Apply: `sudo nft -f /etc/nftables.conf`.
5. Open a **new** SSH session. If it works, cancel the rollback: `sudo systemctl stop fw-revert.timer`.
6. Enable the service so the rules load at boot: `sudo systemctl enable nftables`.

If step 5 fails, wait two minutes and the old rules come back. Many cloud providers also offer a serial console, which bypasses the network entirely.

> [!WARNING]
> `flush ruleset` removes **all** nftables rules on the host, including rules that other software added, such as a container engine or firewalld. On a host running containers, manage your rules in your own table and do not flush the whole ruleset.

## Front-ends: ufw and firewalld

Writing nftables directly gives full control. Most distributions also ship a friendlier front-end that writes the rules for you. Use one tool per host, not two, because they will overwrite or conflict with each other.

```mermaid
flowchart TD
    U["ufw commands"] --> IPT["iptables-nft layer"]
    F["firewall-cmd"] --> FD[firewalld daemon]
    N["nft -f ruleset"] --> K
    IPT --> K["nftables in the kernel"]
    FD --> K
    K --> H[netfilter hooks]
```

Notice that every path ends in the same kernel tables. The front-ends are only different ways to write rules, so `sudo nft list ruleset` shows what is really in force, whichever tool wrote it. When a front-end and the rules disagree, trust the ruleset.

### ufw

**ufw** ("uncomplicated firewall") is the default front-end on Ubuntu. It thinks in allow and deny rules per port:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from 198.51.100.20 to any port 22 proto tcp
sudo ufw allow 80,443/tcp
sudo ufw enable
sudo ufw status verbose
```

`ufw limit 22/tcp` is a built-in rate limit: it denies an address that opens 6 or more connections within 30 seconds. ufw drives the `iptables` tools underneath, which on current Ubuntu releases write nftables rules through the compatibility layer.

### firewalld

**firewalld** is the default on Fedora and RHEL-family systems. It groups rules into **zones**, each a trust level attached to interfaces or source addresses, and it names common ports as **services**:

```bash
sudo firewall-cmd --get-active-zones
sudo firewall-cmd --permanent --zone=public --add-service=http
sudo firewall-cmd --permanent --zone=public --add-service=https
sudo firewall-cmd --reload
sudo firewall-cmd --zone=public --list-all
```

firewalld has two configurations: **runtime**, which is live now, and **permanent**, which survives a reload or reboot. A command without `--permanent` changes only runtime, so it vanishes on the next reload. That is handy for testing and a trap if you forget. Recent firewalld versions use nftables as their backend.

| Tool | Model | Default on | Strength | Watch out for |
|---|---|---|---|---|
| nftables (`nft`) | Tables, chains, rules, sets | Available everywhere | Full control, sets, one file | Easy to lock yourself out |
| ufw | Allow/deny per port | Ubuntu | Very short commands | Limited for complex rules |
| firewalld | Zones and services | Fedora, RHEL family | Runtime vs permanent, zones per interface | Forgetting `--permanent` |

> [!IMPORTANT]
> Container engines add their own rules. Docker, for example, inserts rules for published ports that are evaluated before ufw's rules, so a port published with `-p 5432:5432` can be reachable even when ufw denies it. Publish to `127.0.0.1:5432:5432` when only the host needs it, and read the engine's packet filtering docs.

## Patching, fail2ban and the hardening checklist

### Automatic security updates

A firewall reduces what is reachable. Patching fixes holes in what remains reachable, such as Nginx and OpenSSH. Security fixes for a distribution's packages arrive continuously, and a server that waits for someone to run `apt upgrade` is exposed in the meantime.

On Debian and Ubuntu, the **unattended-upgrades** package installs updates from the security archive on a schedule:

```bash
sudo apt install unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
```

That writes `/etc/apt/apt.conf.d/20auto-upgrades`:

```text
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
```

The value `"1"` means every day. Which origins are allowed, and whether to reboot, live in `/etc/apt/apt.conf.d/50unattended-upgrades`. By default only the security origin is enabled, and automatic reboot is off. A kernel or core library update does not take effect until a reboot, and Debian and Ubuntu create `/var/run/reboot-required` when one is needed. Either schedule reboots, for example `Unattended-Upgrade::Automatic-Reboot "true";` with a fixed `Automatic-Reboot-Time`, or monitor that file and reboot in a maintenance window.

On Fedora and RHEL-family systems, the equivalent is **dnf-automatic**. Set `apply_updates = yes` and an `upgrade_type` of `security` in its config file, then enable its timer with `sudo systemctl enable --now dnf-automatic.timer`. Option names differ between dnf versions, so check the man page on your release.

Run `sudo unattended-upgrade --dry-run --debug` once to see what would be installed. Updates can occasionally break things, so on servers you care about, pair automatic updates with monitoring and a way to roll back.

### fail2ban

Even with keys only, an SSH server logs thousands of failed attempts from scanners. **fail2ban** watches logs for patterns, counts failures per source address, and bans an address through the firewall once it crosses a threshold.

```text
# /etc/fail2ban/jail.local
[DEFAULT]
bantime  = 1h
findtime = 10m
maxretry = 5
ignoreip = 127.0.0.1/8 ::1 198.51.100.20
banaction = nftables-multiport

[sshd]
enabled = true
backend = systemd
```

Read it as: if one address fails 5 times within 10 minutes, ban it for 1 hour. `ignoreip` keeps your own office address from ever being banned. `backend = systemd` reads the journal instead of a log file, which matters on distributions where sshd does not write `/var/log/auth.log`. The `nftables-multiport` action adds banned addresses to an nftables set.

```mermaid
stateDiagram-v2
    [*] --> Watching
    Watching --> Counting: failed login seen
    Counting --> Watching: findtime passes
    Counting --> Banned: maxretry reached
    Banned --> Watching: bantime expires
```

Notice what fail2ban does and does not do. It makes password guessing slow and keeps logs readable. It does not make a weak password safe, and with keys-only SSH it is mostly noise reduction. Check its state with `sudo fail2ban-client status sshd`. It works for any service that logs failures, such as Nginx authentication errors, if you enable a jail for it.

### A hardening checklist

Hardening means removing every capability an attacker could use that the server does not need. A practical baseline for a single web server:

| Area | Action | Why |
|---|---|---|
| Access | Keys only, no root login, `AllowUsers` (lesson 11) | Removes password guessing |
| Network | Default-drop firewall, only 22 (restricted), 80, 443 | Hides internal services |
| Binding | Databases and caches listen on `127.0.0.1` | Defence in depth if the firewall fails |
| Patching | unattended-upgrades or dnf-automatic, plus reboots | Closes known holes |
| Services | `systemctl list-unit-files --state=enabled`; disable what you do not use | Less code running, less to patch |
| Accounts | One account per person; apps run as their own system users | Limits damage, keeps audit trail |
| Monitoring | Alerts on disk, failed units and `reboot-required` | You notice before users do |
| Backups | Automated and restore-tested | Recovery when everything else fails |

## Worked example

You inherit the server from the opening: SSH, Nginx, Postgres and Redis all listening on `0.0.0.0`, no firewall, no automatic updates. The app runs on the same host. Your office IP is `198.51.100.20`.

**Step 1: see what is exposed.** From your laptop, not the server:

```bash
nc -zv -w 3 203.0.113.10 5432
nc -zv -w 3 203.0.113.10 6379
```

Both connect. That confirms the problem from the outside.

**Step 2: fix the binding.** Set Postgres `listen_addresses = 'localhost'` and Redis `bind 127.0.0.1 -::1`, then restart both. Now `ss -tlnp` shows them on `127.0.0.1` only. This is defence in depth: even with no firewall, they are no longer public.

**Step 3: write the firewall.** Use the `/etc/nftables.conf` above with `admin_v4` holding `198.51.100.20`. Apply it with the rollback timer:

```anim
{
  "type": "terminal",
  "title": "Apply a firewall with a safety net",
  "frames": [
    { "lines": ["$ sudo nft list ruleset > /root/nft-good.conf", "$ sudo nft -c -f /etc/nftables.conf"], "caption": "Save the working rules and check the new file; no output means valid." },
    { "lines": ["$ sudo nft list ruleset > /root/nft-good.conf", "$ sudo nft -c -f /etc/nftables.conf", "$ sudo systemd-run --on-active=120 --unit=fw-revert /usr/sbin/nft -f /root/nft-good.conf", "Running timer as unit: fw-revert.timer", "Will run service as unit: fw-revert.service"], "caption": "Schedule a rollback in two minutes in case you lose access." },
    { "lines": ["$ sudo nft -f /etc/nftables.conf", "$ ssh deploy@203.0.113.10 true && echo ok", "ok"], "caption": "Apply the rules, then prove a brand-new SSH session still works." },
    { "lines": ["$ sudo systemctl stop fw-revert.timer", "$ sudo systemctl enable nftables", "$ nc -zv -w 3 203.0.113.10 6379", "nc: connect to 203.0.113.10 port 6379 (tcp) timed out"], "caption": "Cancel the rollback, load at boot, and confirm Redis is unreachable (output simplified)." }
  ]
}
```

Notice the timeout on the last line. A dropped packet gets no reply, so the client waits. A closed port without a firewall would answer "connection refused" at once.

**Step 4: patch automatically.** Install unattended-upgrades and enable it. Turn on automatic reboot at 04:00, because this single server has no redundancy anyway and a short nightly reboot is better than an unpatched kernel for weeks. On a server behind a load balancer you would reboot one host at a time instead.

**Step 5: add fail2ban.** Use the `jail.local` above with your office IP in `ignoreip`. After a day, `fail2ban-client status sshd` shows banned addresses. Note that with SSH restricted to `admin_v4` in the firewall, outsiders never reach sshd, so the jail is a second layer for the day someone widens that rule.

**Step 6: verify from outside.** From a machine that is not in the admin set, only ports 80 and 443 answer. The attack surface went from 5 public services to 2, plus SSH from 2 known sources.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Raw nftables | Full control, sets, one reviewable file | More to learn; easy lockout | You manage rules as code |
| ufw or firewalld | Short commands, distribution defaults | Less flexible; must not mix with raw rules | Single servers, quick setup |
| SSH allowed from anywhere | Works from any network | Constant scanning traffic | Keys-only and fail2ban in place |
| SSH from an admin set or VPN only | Port invisible to scanners | Lockout if your IP changes | Fixed office IPs or a VPN |
| Automatic reboots | Kernel fixes applied quickly | Short planned downtime | Single servers or rolling reboots |

Failure modes to expect:

- **Locked out after applying rules.** SSH was not allowed, or your IP changed. Use the rollback timer and a provider console.
- **IPv6 left open or broken.** An `ip` table filters only IPv4, so IPv6 stays open. Or ICMPv6 is dropped and IPv6 breaks. Use the `inet` family and allow ICMPv6.
- **Rules gone after reboot.** You applied with `nft -f` but never enabled the service, or used firewalld without `--permanent`.
- **Container ports bypass the firewall.** Published ports get their own rules ahead of yours. Bind them to `127.0.0.1` or filter in the forwarding path the engine documents.
- **Updates installed but not active.** The kernel was patched but the server has not rebooted for months. Watch `reboot-required`.

## Common mistakes

- **Enabling a default-deny policy before allowing SSH:** your session dies with the next packet. Add the SSH rule first and use a rollback timer.
- **Relying on the firewall alone:** one bad rule exposes everything. Also bind internal services to `127.0.0.1`.
- **Filtering only IPv4:** the IPv6 address stays wide open. Use an `inet` table so one ruleset covers both.
- **Running ufw and hand-written nftables together:** each overwrites or conflicts with the other. Pick one tool per host.
- **Turning on automatic updates and never rebooting:** kernel fixes sit on disk unused. Schedule reboots or alert on `reboot-required`.
- **Treating fail2ban as protection for weak passwords:** a slow attacker from many addresses still gets through. Use keys; treat fail2ban as noise reduction.

## In an interview

Expect "How would you secure a new Linux server?" or "A database was found exposed to the internet. What do you do?"

A strong answer gives layers in order: default-drop firewall with a short allow list, services bound to localhost, keys-only SSH restricted by source or VPN, automatic security updates with a reboot plan, fail2ban or rate limits, least privilege for app users, and monitoring and tested backups. It mentions IPv6 and the lockout risk.

Likely follow-ups:

- **"Why accept established connections first?"** It lets replies and the rest of accepted connections through with one cheap rule, so you only write rules for new connections.
- **"Drop or reject?"** Drop gives scanners no answer and costs them time. Reject gives legitimate clients a fast, clear error. Many servers drop on the public interface.
- **"How do you patch without downtime?"** Run at least two servers behind a load balancer and reboot them one at a time after updates.

## Practice

1. Your input chain has `policy drop` and only the rules `tcp dport 22 accept` and `tcp dport { 80, 443 } accept`. The server cannot install packages: `apt update` times out. Why, and what one rule fixes it?

> [!TIP]
> **Answer:** The server's outgoing requests leave fine, but the replies arrive on the input chain as packets to random high ports, and nothing accepts them. Add `ct state established,related accept` at the top of the input chain.

2. A teammate runs `sudo firewall-cmd --add-service=https`, tests it, and it works. After the next reboot HTTPS is blocked. What happened?

> [!TIP]
> **Answer:** The change was runtime only. Without `--permanent` it is lost on reload or reboot. Run it again with `--permanent` and `--reload`, or use `--runtime-to-permanent`.

3. With `maxretry = 5`, `findtime = 10m` and `bantime = 1h`, an address fails 3 logins at 10:00 and 3 more at 10:12. Is it banned?

> [!TIP]
> **Answer:** No. At 10:12 the failures from 10:00 are more than 10 minutes old, so only 3 failures fall inside the window, below the 5 needed.

## Recap

- Netfilter runs rules at hooks; a web server mostly needs the `input` chain.
- Default-drop policy, accept `established,related` first, then a short allow list.
- Use an `inet` table and allow ICMPv6, or IPv6 is either open or broken.
- ufw and firewalld are front-ends; use one tool per host and remember `--permanent`.
- Apply firewall changes with `nft -c`, a rollback timer and a fresh SSH session.
- Automatic security updates need a reboot plan; fail2ban reduces noise but does not replace keys.

## Further reading

- [nftables wiki](https://wiki.nftables.org/): tables, chains, sets and example rulesets from the project.
- [nft(8) manual page](https://www.netfilter.org/projects/nftables/manpage.html): the full rule syntax and the `-c` check mode.
- [firewalld documentation](https://firewalld.org/documentation/): zones, services, and runtime versus permanent configuration.
- [Ubuntu Server: automatic updates](https://ubuntu.com/server/docs/how-to/software/automatic-updates/): configuring unattended-upgrades on Ubuntu.
- [Debian wiki: UnattendedUpgrades](https://wiki.debian.org/UnattendedUpgrades): origins, reboots and testing with a dry run.
- [Fail2ban project](https://github.com/fail2ban/fail2ban): jails, filters, actions and the nftables integration.
