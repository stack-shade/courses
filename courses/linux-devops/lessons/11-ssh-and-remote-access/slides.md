---
title: "SSH and remote access"
subtitle: "Module 3: Networking and servers"
---

<!-- layout: title -->
# SSH and remote access
Keys, config, agents, tunnels and a hardened daemon.

???
This lesson is about the tool you will use every day to reach servers. We cover how SSH proves identity in both directions, how to set up keys and config, why agent forwarding is risky, how tunnels work, and how to harden the server without locking yourself out.

---

<!-- layout: numbers -->
# Passwords versus keys
- **26⁸ ≈ 2 × 10¹¹** random 8-letter lowercase passwords
- **~128 bits** security level of an Ed25519 key
- **Minutes** before scanners find a new public port 22

???
Any public server sees login attempts from automated scanners soon after it boots. A random eight-letter password has about two hundred billion values, and real passwords are far weaker than random. An Ed25519 key is designed for about one hundred and twenty-eight bits of security, so guessing is not a realistic attack.

---

<!-- layout: diagram -->
# Two introductions, in order
```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: key exchange
    S->>C: host key + signature
    Note over C: check known_hosts
    C->>S: public key + signature
    Note over S: check authorized_keys
```
Private keys never cross the network.

???
First the two sides agree on encryption. Then the server proves who it is with its host key, which your client checks against known_hosts. Then you prove who you are with a signature, which the server checks against authorized_keys. Every SSH problem is one of these steps failing.

---

<!-- layout: section -->
# Keys
Generate, protect and install a key pair.

???
Let's start with your own key. It replaces passwords for every server you log in to.

---

<!-- layout: anim -->
# Create and install a key

```anim
{
  "type": "terminal",
  "title": "Create a key and install it on a server",
  "frames": [
    { "lines": ["$ ssh-keygen -t ed25519 -a 100 -C \"ana@laptop\""], "caption": "Generate an Ed25519 key pair with a comment." },
    { "lines": ["$ ssh-keygen -t ed25519 -a 100 -C \"ana@laptop\"", "Generating public/private ed25519 key pair.", "Enter passphrase (empty for no passphrase):", "Your identification has been saved in /home/ana/.ssh/id_ed25519", "Your public key has been saved in /home/ana/.ssh/id_ed25519.pub"], "caption": "The private and public halves land in ~/.ssh (output simplified)." },
    { "lines": ["$ ssh-copy-id -i ~/.ssh/id_ed25519.pub deploy@203.0.113.10", "deploy@203.0.113.10's password:", "Number of key(s) added: 1"], "caption": "ssh-copy-id appends the public key to the server's authorized_keys." },
    { "lines": ["$ ssh deploy@203.0.113.10", "Enter passphrase for key '/home/ana/.ssh/id_ed25519':", "deploy@web1:~$"], "caption": "The next login uses the key; only the local passphrase is asked." }
  ]
}
```

The password is typed once, to install the key.

???
We generate an Ed25519 key with a hundred rounds of passphrase protection and a comment. The key pair lands in the ssh folder. ssh-copy-id uses your password one last time to append the public key to authorized_keys. From then on the server only ever sees a signature, and your passphrase stays on your laptop.

---

<!-- layout: bullets -->
# Protect the key and the server side
- Always set a **passphrase**; the agent caches it per session
- `~/.ssh` is `700`, `authorized_keys` is `600`
- `StrictModes` ignores keys in writable files
- `restrict` and `command=` limit automation keys
- Verify a new **host key fingerprint** before typing yes

???
A key without a passphrase is a password written in a file. On the server, wrong permissions make sshd silently ignore your key, so check those first when a key fails. Automation keys should be restricted to one command. And on the first connection, compare the host key fingerprint with the one from your provider's console.

---

<!-- layout: section -->
# Client config
Turn long commands into short names.

???
Now let's stop typing flags. The client config file gives every server a short name and the right settings.

---

<!-- layout: code -->
# ~/.ssh/config
```text
Host bastion
    HostName 203.0.113.5
    User ana
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes

Host web1 web2
    HostName %h.internal.example.com
    User deploy
    ProxyJump bastion

Host *
    ServerAliveInterval 30
```

???
Each Host block applies to matching names. For every option, the first value found wins, so specific blocks go first and Host star goes last. IdentitiesOnly stops the client from offering every key in the agent. ProxyJump reaches web1 and web2 through the bastion.

---

<!-- layout: compare -->
# Reaching an inner host
## ProxyJump
- Bastion only relays a TCP stream
- All signing stays on your laptop
- End-to-end session to the inner host
## Agent forwarding
- Puts an agent socket on the remote host
- Root there can use it while you are connected
- Avoid unless you fully trust the host

???
Both get you from a bastion to an inner server. With ProxyJump the bastion is a dumb pipe. With agent forwarding, anyone with root on that host can borrow your agent and log in as you elsewhere for as long as you stay connected. Prefer ProxyJump.

---

<!-- layout: section -->
# Tunnels
Carry any TCP connection through SSH.

???
SSH can carry more than a shell. Port forwarding lets you reach services that have no public port at all.

---

<!-- layout: anim -->
# A local forward to a private database

```anim
{
  "type": "graph",
  "title": "A local port forward to a private database",
  "nodes": [
    { "id": "app", "label": "psql on laptop", "col": 0, "row": 1 },
    { "id": "lp", "label": "laptop :5433", "col": 1, "row": 1 },
    { "id": "sshd", "label": "sshd on db1", "col": 3, "row": 1 },
    { "id": "pg", "label": "Postgres :5432", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "app", "to": "lp", "label": "TCP" },
    { "from": "lp", "to": "sshd", "label": "SSH channel" },
    { "from": "sshd", "to": "pg", "label": "TCP" }
  ],
  "frames": [
    { "active": ["lp"], "status": { "lp": "listening" }, "caption": "ssh -L opens port 5433 on the laptop." },
    { "active": ["app", "lp"], "edges": [["app", "lp"]], "caption": "psql connects to localhost:5433." },
    { "active": ["lp", "sshd"], "edges": [["lp", "sshd"]], "caption": "The bytes travel inside the encrypted SSH connection." },
    { "active": ["sshd", "pg"], "edges": [["sshd", "pg"]], "status": { "pg": "connected" }, "caption": "sshd opens a fresh TCP connection to localhost:5432 on db1." }
  ]
}
```

`ssh -N -L 5433:localhost:5432 deploy@db1`

???
The command opens port fifty-four thirty-three on the laptop. When psql connects to it, the bytes travel inside the SSH connection. The SSH daemon on db1 then opens a new connection to port fifty-four thirty-two on its own localhost. Postgres sees a local connection, so SSH access to a host means access to everything listening there.

---

<!-- layout: bullets -->
# Three kinds of forwarding
- `-L`: listen locally, connect from the server side
- `-R`: listen on the server, connect from your side
- `-D`: local SOCKS proxy, target chosen per connection
- `-N`: forward only, run no remote command
- `GatewayPorts` controls who can reach an `-R` port

???
Local forwarding is the common one, for databases and dashboards. Remote forwarding goes the other way, for example to show a local dev server. Dynamic forwarding gives you a SOCKS proxy for browsing an internal network. By default, remote forwards bind to loopback on the server only.

---

<!-- layout: section -->
# Hardening sshd
Keys only, named users, tested before you leave.

???
Finally, the server side. A few lines close most of the attack surface, and a strict order of steps keeps you from locking yourself out.

---

<!-- layout: code -->
# /etc/ssh/sshd_config.d/00-hardening.conf
```text
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthenticationMethods publickey
MaxAuthTries 3
LoginGraceTime 30
AllowUsers deploy ana
AllowAgentForwarding no
```

???
No root logins, no passwords, no keyboard-interactive prompts, keys only. Three tries per connection and thirty seconds to log in. Only two named accounts may log in at all. The file name starts with zero zero so it sorts first, because sshd uses the first value it finds.

---

<!-- layout: statement -->
# Never close your last working session
Test with `sshd -t`, reload, then log in from a new terminal.

???
This is the one rule that saves you a trip to the serial console. sshd -t parses the config without touching the daemon. Reload keeps your current session alive. Only after a fresh login works do you close the old one.

---

<!-- layout: quiz -->
# Your config has Host * with User root first, then Host web1 with User deploy. Who logs in?
- deploy, because the more specific block wins
- root, because the first value found wins (correct)
- Neither; the client reports a conflict

???
The client reads top to bottom and keeps the first value it finds for each option. Host star matches first, so User root sticks. Move the general block to the end of the file.

---

<!-- layout: recap -->
# Recap
- Server proves identity with a **host key**, you with a **user key**
- Ed25519 keys with a passphrase, held by the agent
- First value wins in both `ssh_config` and `sshd_config`
- `ProxyJump` over agent forwarding
- `-L`, `-R`, `-D` tunnel TCP through SSH
- No root, no passwords, `sshd -t`, keep a session open

???
That is SSH from both sides. Next lesson we look at the protocols a web server speaks: DNS to find it, TLS to secure it, and HTTP to talk to it.
