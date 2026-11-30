---
title: "Firewalls and server hardening"
subtitle: "Module 3: Networking and servers"
---

<!-- layout: title -->
# Firewalls and server hardening
Allow only what you name, and keep it patched.

???
In this lesson we close every port a server does not need. We keep the software patched without anyone remembering to do it, slow down brute-force attempts, and finish with a checklist for any new server.

---

<!-- layout: numbers -->
# Five listeners, three should be public
- **22, 80, 443** SSH and the web: meant to be reachable
- **5432** Postgres on 0.0.0.0: reachable by anyone
- **6379** Redis on 0.0.0.0: reachable by anyone

???
This is the output of ss on a real-looking server with no firewall. Every listening socket on all interfaces is public. Scanners look for database and cache ports specifically, so this is one weak password or one unpatched bug away from a breach.

---

<!-- layout: diagram -->
# Netfilter hooks
```mermaid
flowchart LR
    P[Packet] --> R{"For this host?"}
    R -->|yes| IN[input]
    IN --> APP[Process]
    R -->|no| FW[forward]
    APP --> OUT[output]
```
A web server mostly cares about `input`.

???
The kernel runs filter rules at fixed hooks. Packets for local services pass the input hook. Packets the host routes for others, like containers, pass forward. Packets the host sends pass output. Connection tracking runs alongside and remembers every connection.

---

<!-- layout: section -->
# nftables
Tables, chains, rules and sets.

???
nftables is the current Linux tool for writing those rules. On many distributions even the iptables command now writes nftables rules underneath.

---

<!-- layout: code -->
# A default-drop input chain
```text
chain input {
    type filter hook input priority filter; policy drop;
    ct state established,related accept
    ct state invalid drop
    iif "lo" accept
    meta l4proto icmp accept
    meta l4proto ipv6-icmp accept
    tcp dport 22 ip saddr @admin_v4 accept
    tcp dport { 80, 443 } accept
}
```

???
The policy drops anything not accepted. The first rule lets established connections through, which handles every reply. Loopback and ICMP come next, and ICMPv6 is required for IPv6 to work. Then SSH only from an admin set, and the web ports from anyone.

---

<!-- layout: anim -->
# Three packets through the chain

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

???
A new connection to port four four three is not established, so it falls past the SSH rule and matches the web rule. Every later packet in that connection stops at the established rule. A new connection to Postgres matches nothing and falls to the drop policy, so the client just times out.

---

<!-- layout: anim -->
# Apply with a safety net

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

???
Save the working rules and check the new file with nft dash c. Schedule a transient timer that restores the old rules in two minutes. Apply, and open a brand-new SSH session to prove access. If it works, cancel the timer and enable the service so the rules survive a reboot.

---

<!-- layout: section -->
# Front-ends
ufw and firewalld write the rules for you.

???
Most distributions ship a friendlier tool on top of netfilter. Pick one per host and do not mix it with hand-written rules.

---

<!-- layout: compare -->
# ufw versus firewalld
## ufw (Ubuntu)
- `ufw default deny incoming`
- `ufw allow 80,443/tcp`
- `ufw limit 22/tcp` rate-limits SSH
## firewalld (Fedora, RHEL)
- Zones and named services
- `--add-service=https --permanent`
- Runtime changes vanish on reload

???
ufw thinks in ports and short allow or deny rules. firewalld thinks in zones with a trust level and named services. The firewalld trap is that commands without the permanent flag change only the live config and are lost on the next reload or reboot.

---

<!-- layout: statement -->
# Container engines can bypass your firewall
Publish internal ports to 127.0.0.1, not to all interfaces.

???
Docker, for example, inserts its own rules for published ports, and they are evaluated before ufw's. A database published with dash p on all interfaces can be reachable even though ufw denies the port. Bind published ports to localhost when only the host needs them.

---

<!-- layout: section -->
# Patching and fail2ban
Fix what stays reachable.

???
The firewall shrinks what is reachable. Now we keep what remains patched and slow down anyone guessing logins.

---

<!-- layout: code -->
# unattended-upgrades on Debian and Ubuntu
```text
// /etc/apt/apt.conf.d/20auto-upgrades
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";

// /etc/apt/apt.conf.d/50unattended-upgrades
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
```

???
The first file turns on a daily package list refresh and a daily unattended upgrade. By default only security updates are installed. Kernel fixes need a reboot, so either schedule one, as here, or alert on the reboot-required file. On Fedora and RHEL the equivalent is dnf-automatic with its timer.

---

<!-- layout: diagram -->
# How fail2ban decides
```mermaid
stateDiagram-v2
    [*] --> Watching
    Watching --> Counting: failure logged
    Counting --> Watching: findtime passes
    Counting --> Banned: maxretry reached
    Banned --> Watching: bantime expires
```
5 failures in 10 minutes, banned for 1 hour.

???
fail2ban reads logs or the journal, counts failures per address within a window, and bans the address through the firewall once it reaches the limit. Always put your own address in ignoreip. With keys-only SSH, it mostly cuts noise, and it never makes a weak password safe.

---

<!-- layout: bullets -->
# Hardening checklist
- Keys-only SSH, no root, **restricted source**
- Default-drop firewall, IPv4 and IPv6
- Internal services bound to `127.0.0.1`
- Automatic security updates **plus reboots**
- Disable unused services; one user per app
- Monitoring and **restore-tested** backups

???
Each line removes something an attacker could use or something that would let a problem go unnoticed. Binding services to localhost matters even with a firewall, because one wrong rule should not expose your database. Backups are on the list because when everything else fails, they are how you recover.

---

<!-- layout: quiz -->
# Policy drop, only ports 22, 80 and 443 allowed. apt update times out. Why?
- DNS is not installed
- Replies to outgoing connections are dropped on input (correct)
- The output chain blocks port 443
- apt needs port 21 open

???
The requests go out fine, but their replies come back to random high ports on the input chain, and nothing accepts them. One rule fixes it: accept established and related connections at the top of the input chain.

---

<!-- layout: recap -->
# Recap
- Default-drop `input`, accept **established** first
- `inet` table and ICMPv6 for working IPv6
- One front-end per host; firewalld needs `--permanent`
- `nft -c`, a rollback timer, a fresh SSH session
- Auto-updates need a reboot plan
- fail2ban cuts noise; keys do the real work

???
That is a small, closed, patched server. Next lesson we bring everything from this module together and deploy an app end to end, from a fresh server to a running service with TLS and a rollback plan.
