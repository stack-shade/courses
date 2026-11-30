---
title: "SSH and remote access"
slug: "11-ssh-and-remote-access"
number: 11
module: "servers"
summary: "Ed25519 key pairs, host keys, the agent, ssh_config and sshd_config, port forwarding and a hardened SSH daemon."
objectives:
  - "Log in with keys instead of passwords"
  - "Use SSH config, agents and tunnels"
  - "Harden an SSH server"
prerequisites: ["10-linux-networking"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "OpenSSH manual pages"
    url: "https://www.openssh.org/manual.html"
  - title: "ssh_config(5)"
    url: "https://man.openbsd.org/ssh_config"
  - title: "sshd_config(5)"
    url: "https://man.openbsd.org/sshd_config"
  - title: "ssh-agent(1)"
    url: "https://man.openbsd.org/ssh-agent"
  - title: "RFC 4253: The Secure Shell (SSH) Transport Layer Protocol"
    url: "https://www.rfc-editor.org/rfc/rfc4253"
  - title: "RFC 8709: Ed25519 and Ed448 Public Key Algorithms for SSH"
    url: "https://www.rfc-editor.org/rfc/rfc8709"
---

## Why this matters

You rent a fresh server. The provider emails you an IP address and a root password. You log in, and within the first hour the authentication log already shows failed logins for `root`, `admin` and `ubuntu` from addresses you have never seen. Automated scanners sweep the whole IPv4 space looking for port 22, so any public server gets this traffic.

Now look at what protects you. A random 8-character lowercase password has 26⁸, about 2 × 10¹¹, possible values. That sounds large, but people do not pick random passwords, and guessing tools start with the common ones. An Ed25519 key, by contrast, is designed for roughly 128 bits of security: about 3 × 10³⁸ operations to break. No scanner will ever guess it.

Keys also fix the daily friction. With a short config file, `ssh web1` replaces `ssh -i ~/.ssh/work_key -p 2222 deploy@203.0.113.10`. With a tunnel, you can reach a database that has no public port at all.

This lesson covers how SSH proves who is who, how to set up keys and client config, why agent forwarding is riskier than it looks, how tunnels work, and how to harden the server side without locking yourself out.

## Mental model

An SSH connection is two introductions, in a fixed order. First the **server** proves its identity to you. Then **you** prove your identity to the server. Both proofs use public-key signatures, and both happen inside an encrypted channel that the two sides set up first.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: TCP connect to port 22
    S->>C: version, algorithms
    C->>S: key exchange
    S->>C: host key + signature
    Note over C: check known_hosts
    C->>S: user name + public key + signature
    Note over S: check authorized_keys
    S->>C: access granted, shell opens
```

Notice the two lookups. Your client checks the server's host key against `~/.ssh/known_hosts`. The server checks your public key against `~/.ssh/authorized_keys` in the target account. Each side keeps a list of the other side's public keys. Private keys never cross the network. A signature over data unique to this session proves that the signer holds the private key, and it cannot be replayed into a different session.

Hold on to this picture. Every SSH problem you debug is one of these steps failing: the TCP connect, the host key check, or the user authentication.

## Keys and authentication

### Generating a key pair

A key pair is two files. The private key stays on your laptop. The public key can be copied anywhere. Generate one with `ssh-keygen`:

```bash
ssh-keygen -t ed25519 -a 100 -C "ana@laptop"
```

- `-t ed25519` picks the Ed25519 signature algorithm. Its keys are short (the public key is 68 characters of base64), fast to verify, and well supported by OpenSSH since version 6.5.
- `-a 100` sets 100 rounds of the key derivation function that protects the private key file with your passphrase. More rounds make offline guessing of the passphrase slower.
- `-C` adds a comment so you can tell keys apart in `authorized_keys`.

Set a passphrase. Without one, anyone who copies the file (a stolen laptop, a leaked backup) can use the key immediately. The agent, covered below, means you type the passphrase once per session rather than on every connection.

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

Notice that the password is typed only once, to install the key. After that, the server never sees a secret from you, only a signature.

### Installing the public key

`ssh-copy-id` does three things you can also do by hand: create `~/.ssh` in the target account, append your public key line to `~/.ssh/authorized_keys`, and fix permissions. The permissions matter. With the default `StrictModes yes`, the server refuses keys if the home directory, `~/.ssh` or `authorized_keys` can be written by other users. Use `700` for the directory and `600` for the file.

Each line in `authorized_keys` can carry options in front of the key. Two useful ones:

```text
from="198.51.100.0/24",no-port-forwarding ssh-ed25519 AAAAC3Nza...  ci@build
command="/usr/local/bin/backup-receive",restrict ssh-ed25519 AAAAC3Nza...  backup@nas
```

The first key works only from one network and cannot open tunnels. The second key can run exactly one command, and `restrict` turns off forwarding, terminal allocation and similar features. Restricted keys are the right tool for automation.

### Host keys and the first connection

The first time you connect, your client has no record of the server's host key, so it shows a fingerprint and asks you to confirm. This is called **trust on first use**. If you type `yes` without checking, a machine in the middle could have presented its own key. The safe habit is to compare the fingerprint against one you got another way, for example from the provider's console where you can run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.

After that first time, the key is stored in `known_hosts`. If it ever changes, the client prints a loud warning and refuses to connect. That warning means either the server was rebuilt or someone is intercepting the connection. Find out which before you remove the old entry with `ssh-keygen -R host`.

## Client configuration

### The ssh_config file

Typing flags gets old fast. The client reads `~/.ssh/config` first, then the system-wide `/etc/ssh/ssh_config`. Entries are grouped under `Host` patterns:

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
    AddKeysToAgent yes
```

The rule that trips people up: **for each option, the first value found wins.** The client walks the file top to bottom, and once an option is set, later matches cannot change it. So put specific `Host` blocks first and the `Host *` defaults last.

A few directives you will use often:

| Directive | What it does | Typical value |
|---|---|---|
| `HostName` | Real address to connect to | `203.0.113.5` or a DNS name |
| `User` | Remote account name | `deploy` |
| `Port` | Remote port | `22` |
| `IdentityFile` | Which private key to offer | `~/.ssh/id_ed25519` |
| `IdentitiesOnly` | Offer only the listed key, not every agent key | `yes` |
| `ProxyJump` | Connect through another SSH host first | `bastion` |
| `ServerAliveInterval` | Send a keepalive every N seconds | `30` |
| `ForwardAgent` | Expose your agent on the remote host | `no` (the default) |

`IdentitiesOnly yes` deserves a note. Without it, the client offers every key in your agent, one by one. A server with `MaxAuthTries 3` may disconnect you after three wrong keys, before your right one is tried.

### Jump hosts

Many networks expose one **bastion** (or jump host) to the internet and keep everything else private. `ProxyJump` makes the client open an SSH connection to the bastion, ask it to forward a TCP stream to the inner host, and then run a second, end-to-end encrypted SSH session through that stream.

```mermaid
flowchart LR
    L[Laptop] -->|"SSH session 1"| B[Bastion]
    B -->|"TCP stream only"| W[web1]
    L -.->|"SSH session 2, end to end"| W
```

Notice that the bastion only relays bytes. It never sees the inner session's keys or contents, and your private key stays on the laptop. The command-line form is `ssh -J bastion deploy@web1`.

## The agent and forwarding risks

### What the agent does

`ssh-agent` is a small process that holds your decrypted private keys in memory. You unlock a key once with `ssh-add`, and the client asks the agent to sign each authentication challenge. The agent never hands out the key itself, only signatures.

Two useful options when adding keys:

- `ssh-add -t 1h` removes the key from the agent after one hour.
- `ssh-add -c` asks for confirmation on your screen before each use.

### Why agent forwarding is risky

`ForwardAgent yes` (or `ssh -A`) creates a socket on the remote host that tunnels back to your local agent. Programs on the remote host can then ask your agent for signatures, so you can hop from `web1` to `web2` without copying keys.

The catch is who else can use that socket. The socket is a file on the remote host, protected by file permissions. Anyone with root on that host, or anyone who has taken over your account there, can point `SSH_AUTH_SOCK` at it and authenticate **as you** to any server your keys open, for as long as your session stays connected. They cannot copy the key, but while you are logged in they do not need to.

So the rule is simple: never forward your agent to a host you do not fully trust, and prefer `ProxyJump` for reaching inner hosts. `ProxyJump` keeps all signing on your laptop. If you must forward, use a dedicated key added with `-c` so each use pops up a prompt.

## Tunnels

SSH can carry TCP connections other than the shell. This is **port forwarding**, often called tunnelling.

### Local forwarding

`-L` opens a port on your machine and sends anything that connects to it through the SSH connection. The SSH server then opens a connection to the target you named.

```bash
ssh -N -L 5433:localhost:5432 deploy@db1
```

Read it as "local port 5433 goes to `localhost:5432` **as seen from db1**." The `-N` flag means "do not run a remote command, just forward." Now `psql -h localhost -p 5433` on your laptop talks to the database on `db1`, even though port 5432 is closed to the internet. The target name is resolved on the server side, so `localhost` there means `db1` itself.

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

Notice that Postgres sees a connection from `localhost` on its own machine. Database rules that only trust local connections will allow it, so treat SSH access to a host as access to everything listening there.

### Remote and dynamic forwarding

- `-R 8080:localhost:3000` is the reverse. It opens port 8080 **on the server** and sends connections back to port 3000 on your machine. It is handy for showing a local dev server to a colleague. By default the server binds that port to loopback only. Exposing it on public interfaces needs `GatewayPorts` in `sshd_config`.
- `-D 1080` starts a SOCKS proxy on your machine. Applications configured to use it send each connection through the server, which then connects onward. It is a quick way to browse an internal admin page.

| Flag | Listens on | Connects to | Typical use |
|---|---|---|---|
| `-L` | Your machine | A target reached from the server | Private database, internal dashboard |
| `-R` | The server | A target reached from your machine | Demo a local app |
| `-D` | Your machine | Any target, chosen per connection | Browse an internal network |

The server can turn each of these off. `AllowTcpForwarding no` blocks `-L`, `-R` and `-D`, though a user with a shell can still run their own forwarders, so this is a speed bump rather than a wall.

## Hardening the SSH server

### The settings that matter

The server reads `/etc/ssh/sshd_config`. Many distributions start that file with `Include /etc/ssh/sshd_config.d/*.conf`. Like the client, the server uses the **first** value it finds for most keywords. So a drop-in file is the cleanest place for your settings, and its name should sort before any other drop-in that sets the same keys, for example `00-hardening.conf`:

```text
# /etc/ssh/sshd_config.d/00-hardening.conf
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
MaxAuthTries 3
LoginGraceTime 30
AllowUsers deploy ana
X11Forwarding no
AllowAgentForwarding no
```

What each line buys you:

- `PermitRootLogin no`: nobody logs in as root directly. You log in as yourself and use `sudo`, so actions are tied to a person.
- `PasswordAuthentication no` and `KbdInteractiveAuthentication no`: no password prompts of any kind. Older releases call the second one `ChallengeResponseAuthentication`.
- `AuthenticationMethods publickey`: only key-based logins succeed.
- `MaxAuthTries 3` and `LoginGraceTime 30`: limit attempts per connection and the time allowed to log in, in seconds.
- `AllowUsers`: only these accounts can log in over SSH, even if other accounts have keys.
- `AllowAgentForwarding no`: the server will not accept forwarded agents, which protects users who forward by habit.

Changing the port from 22 to something else cuts log noise from scanners, but it is not a security control. Keys are.

### Apply changes without locking yourself out

The order of steps matters here, so follow it exactly:

1. Confirm key login works for your non-root user in a separate terminal.
2. Write the drop-in file.
3. Run `sudo sshd -t`. It parses the config and reports errors without touching the running daemon.
4. Reload the service: `sudo systemctl reload ssh` on Debian and Ubuntu, `sudo systemctl reload sshd` on RHEL and Fedora.
5. Keep your existing session open. Open a **new** terminal and log in again.
6. Only close the old session once the new login works.

```mermaid
flowchart TD
    A["Key login works?"] -->|no| F[Fix keys first]
    A -->|yes| B[Write drop-in file]
    B --> C{"sshd -t passes?"}
    C -->|no| B
    C -->|yes| D[Reload service]
    D --> E{"New login works?"}
    E -->|no| R[Revert from old session]
    E -->|yes| G[Close old session]
```

Reload keeps existing sessions alive, so your open session is your rescue rope. On some recent Ubuntu releases, sshd is started by a systemd socket unit, and changes to `Port` or `ListenAddress` go through that socket unit instead. Check your distribution's release notes before changing the port.

`sshd -T` prints the effective configuration after all includes and defaults. Use it to confirm the values you think you set:

```bash
sudo sshd -T | grep -Ei 'passwordauth|permitrootlogin|kbdinteractive'
```

## Worked example

You join a team with three servers: a bastion at `203.0.113.5`, an app server `web1` and a database server `db1`. Only the bastion has a public SSH port. You need a shell on `web1` and, once a week, a SQL client on your laptop pointed at Postgres on `db1`. Today people share one key and forward their agents through the bastion.

**Step 1: one key per person.** Generate your own key with a passphrase:

```bash
ssh-keygen -t ed25519 -a 100 -C "ana@laptop"
```

An admin adds your public key to `authorized_keys` for your account on all three hosts. Shared keys go away, because a shared key cannot be revoked for one person and the logs cannot say who logged in.

**Step 2: client config.** Put this in `~/.ssh/config`:

```text
Host bastion
    HostName 203.0.113.5
    User ana
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes

Host web1 db1
    HostName %h.internal
    User ana
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ProxyJump bastion
```

Now `ssh web1` makes two hops. The client connects to the bastion, asks it for a TCP stream to `web1.internal:22`, and runs a second SSH session through it. Your key signs both logins from your laptop. Agent forwarding is no longer needed, so the bastion's `sshd_config` can set `AllowAgentForwarding no`.

**Step 3: the database tunnel.**

```bash
ssh -N -L 5433:localhost:5432 db1
```

Your laptop now listens on port 5433. A SQL client pointed at `localhost:5433` reaches Postgres on `db1`. The path is laptop, bastion, `db1`, and only port 22 on the bastion is public.

**Step 4: harden every host.** Each server gets the drop-in file from the previous section with `AllowUsers` set to the team's accounts. The admin runs `sshd -t`, reloads, and tests a fresh login before closing the old session.

**Step 5: count the attack surface.** Before: 3 hosts each with port 22 open, password login enabled, and one shared key on every laptop. After: 1 public port, keys only, 1 key per person, and no forwarded agents. Revoking a leaver means deleting one line from `authorized_keys` on 3 hosts, which a config management tool can do in one run.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Keys with passphrase + agent | Strong auth, one unlock per session | Key files to back up and rotate | Default for every person |
| Passwords | Nothing to distribute | Guessable, phishable, constant brute-force traffic | Only on a private console, never on a public port |
| `ProxyJump` | Signing stays on your laptop | Needs SSH access to the bastion | Reaching private hosts |
| Agent forwarding | Hop between hosts without copying keys | Root on the remote host can use your agent while you are connected | Rarely; only to hosts you fully trust |
| SSH certificates (CA-signed keys) | Central expiry and revocation, no per-host key lists | A CA to run and protect | Dozens of hosts or people |

Failure modes to expect:

- **Lockout after a config change.** You disabled passwords before your key worked, or `AllowUsers` misses your name. Prevention: `sshd -t`, keep a session open, test a new login. Recovery: the provider's serial or web console.
- **Host key warning after a rebuild.** The server got new host keys. Verify through the console, then remove the old line with `ssh-keygen -R`.
- **"Too many authentication failures".** The client offered several agent keys and hit `MaxAuthTries`. Set `IdentitiesOnly yes` with the right `IdentityFile`.
- **Silent permission refusal.** `authorized_keys` is group-writable, so `StrictModes` ignores it. The server log (`journalctl -u ssh` or `-u sshd`) says why.
- **Idle disconnects.** A NAT or firewall drops quiet connections. `ServerAliveInterval 30` keeps them alive.

## Common mistakes

- **Accepting a new host key without checking:** this skips the only protection against a machine in the middle. Compare the fingerprint with one from the provider's console.
- **Keys without a passphrase on a laptop:** a stolen disk or backup gives instant access. Use a passphrase and let the agent cache it.
- **`ForwardAgent yes` under `Host *`:** every server you touch can use your keys while you are connected. Remove it and use `ProxyJump`.
- **Editing `sshd_config` and restarting without testing:** one typo stops the daemon from starting. Run `sshd -t` first and reload instead of restart.
- **Putting `Host *` first in `ssh_config`:** its values win over every later block because the first value found is used. Put general defaults last.
- **Sharing one deploy key across people:** you cannot revoke one person or tell who logged in. Give each person and each automation its own key.

## In an interview

SSH questions show up in DevOps and SRE interviews as "How do you give a team access to servers?" or "How would you reach a database in a private subnet?"

A strong answer covers: per-person Ed25519 keys with passphrases; disabling password and root login; a bastion with `ProxyJump` rather than agent forwarding; `sshd -t` and a kept-open session when changing config; and, at scale, short-lived SSH certificates from a central CA so access expires on its own.

Likely follow-ups:

- **"What is the host key for?"** It lets the client verify the server. Without it, an attacker in the path could pose as the server and capture whatever you type.
- **"Why is agent forwarding risky if the key never leaves my laptop?"** Root on the remote host can use the forwarded socket to request signatures while you are connected, so they can log in as you elsewhere.
- **"How do you revoke a leaver's access?"** Remove their key from every `authorized_keys`, ideally through config management. With SSH certificates, stop issuing new ones and let the current one expire.

## Practice

1. Your `~/.ssh/config` starts with `Host *` setting `User root`, followed by `Host web1` setting `User deploy`. Which user does `ssh web1` log in as, and how do you fix it?

> [!TIP]
> **Answer:** `root`. The client uses the first value it finds for each option, and `Host *` matches first. Move the `Host *` block to the end of the file.

2. You run `ssh -N -L 8080:10.0.0.7:80 ana@bastion`. Which machine opens the connection to `10.0.0.7`, and what does a browser at `http://localhost:8080` on your laptop reach?

> [!TIP]
> **Answer:** The bastion's SSH daemon opens the connection to `10.0.0.7:80`. The browser reaches the web server on `10.0.0.7` through the encrypted SSH connection, even if your laptop cannot route to `10.0.0.0/8` directly.

3. A teammate wants to set `PasswordAuthentication no` on a server they reach only by password today. List the safe order of steps.

> [!TIP]
> **Answer:** Generate a key, install it with `ssh-copy-id`, and confirm a key login works in a new terminal. Then write the setting, run `sudo sshd -t`, reload the service, and test a fresh login while the old session stays open.

## Recap

- An SSH login is two proofs: the server signs with its host key, then you sign with your user key.
- Use Ed25519 keys with a passphrase; install public keys in `authorized_keys` with `700` and `600` permissions.
- In `ssh_config` and `sshd_config`, the first value found wins, so specific blocks go first.
- Prefer `ProxyJump` over agent forwarding; root on a remote host can use a forwarded agent.
- `-L`, `-R` and `-D` carry TCP connections through SSH; the far end opens the final connection.
- Harden with no root login, no passwords, `AllowUsers` and `MaxAuthTries`; test with `sshd -t` and a second session.

## Further reading

- [OpenSSH manual pages](https://www.openssh.org/manual.html): the index of every OpenSSH tool and config file.
- [ssh_config(5)](https://man.openbsd.org/ssh_config): every client directive, including `ProxyJump` and the first-match rule.
- [sshd_config(5)](https://man.openbsd.org/sshd_config): every server directive and its default.
- [ssh-agent(1)](https://man.openbsd.org/ssh-agent): how the agent holds keys and how forwarding exposes its socket.
- [RFC 4253: SSH Transport Layer Protocol](https://www.rfc-editor.org/rfc/rfc4253): key exchange and host key verification in detail.
- [RFC 8709: Ed25519 and Ed448 for SSH](https://www.rfc-editor.org/rfc/rfc8709): how Ed25519 keys and signatures are encoded in SSH.
