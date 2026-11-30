---
title: "Users, permissions and sudo"
subtitle: "Module 1: The Linux command line"
---

<!-- layout: title -->
# Users, permissions and sudo
Who may read, change and run each file, and how to grant just enough.

???
This lesson covers the first layer of defence on any server. We look at users and groups, permission bits, the umask, special bits and sudo. The goal is least privilege: every process gets exactly the access it needs.

---

<!-- layout: code -->
# The fix that breaks everything
```bash
# App logs: Permission denied writing uploads
sudo chmod -R 777 /var/www     # the error goes away...

# ...and every process can now rewrite code and secrets.
# The real fix changes one directory:
sudo chown orders:orders /var/www/app/uploads
```

???
A permission error during a deploy tempts people to open everything. chmod 777 removes all isolation, so a bug in any service can now plant code in this app. The real fix gives the app's user access to the one directory it writes.

---

<!-- layout: diagram -->
# How the kernel checks access
```mermaid
flowchart TD
    S["Process opens file"] --> R{"UID 0?"}
    R -->|"yes"| OK["Allowed"]
    R -->|"no"| O{"Owner?"}
    O -->|"yes"| UB["Owner bits"]
    O -->|"no"| G{"In file's group?"}
    G -->|"yes"| GB["Group bits"]
    G -->|"no"| OB["Other bits"]
```
Exactly one class is checked. Bits do not add up.

???
Every process has a user ID and group IDs. The kernel picks the first matching class, owner, then group, then other, and checks only those bits. Root skips most checks, which is why services should not run as root.

---

<!-- layout: bullets -->
# Kinds of users
- **root**, UID 0: bypasses most permission checks
- **Humans**, usually UID 1000 and up
- **Service users**: no password, `nologin` shell
- Names map to numbers in `/etc/passwd` and `/etc/group`

???
To the kernel, users and groups are just numbers. Each service should run as its own system user, like www-data on Debian or nginx on Fedora. Then a compromised service is stuck with that user's access.

---

<!-- layout: code -->
# Managing users and groups
```bash
sudo useradd --system --shell /usr/sbin/nologin orders
sudo useradd -m -s /bin/bash alice
sudo groupadd deploy
sudo usermod -aG deploy alice    # -a: ADD, keep other groups
id alice
```

???
useradd exists on both families, and Debian also has a friendlier adduser script. The dash a in usermod is critical. Without it, usermod replaces all the user's groups and can remove their admin rights.

---

<!-- layout: anim -->
# Decode mode 750

```anim
{
  "type": "table",
  "title": "Decode mode 750",
  "columns": ["class", "r (4)", "w (2)", "x (1)", "sum"],
  "frames": [
    { "rows": [["user", "-", "-", "-", "?"], ["group", "-", "-", "-", "?"], ["other", "-", "-", "-", "?"]], "caption": "Three classes, three bits each." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "-", "-", "-", "?"], ["other", "-", "-", "-", "?"]], "highlightRows": [0], "caption": "7 = 4 + 2 + 1 for the owner." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "r", "-", "x", "5"], ["other", "-", "-", "-", "?"]], "highlightRows": [1], "caption": "5 = 4 + 1 for the group." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "r", "-", "x", "5"], ["other", "-", "-", "-", "0"]], "highlightRows": [2], "caption": "0 for everyone else: rwxr-x---." }
  ]
}
```

r = 4, w = 2, x = 1, one digit per class.

???
Read the mode one class at a time. The owner gets seven, which is four plus two plus one, so read, write and execute. The group gets five, read and execute. Everyone else gets zero, so the result is r w x, r dash x, dash dash dash.

---

<!-- layout: compare -->
# Same bits, different meaning
## On a file
- `r` read contents
- `w` change contents
- `x` run as a program
## On a directory
- `r` list names
- `w` create, delete, rename entries
- `x` enter and reach files by name

???
This is the table that explains most confusing errors. Deleting a file needs write on the directory, not the file. And you need execute on every directory along a path to reach a file at all.

---

<!-- layout: numbers -->
# Modes worth memorising
- **644** normal files and config
- **600** private keys and `.env` files
- **755** programs and public directories
- **750 / 640** app directories and secrets shared with one group

???
These cover nearly every case on a server. Use six hundred or six forty for anything secret. Use seven fifty and six forty when exactly one service group needs access.

---

<!-- layout: statement -->
# chmod -R has no undo
Preview the tree with find first, and use capital X for directories.

???
Recursive chmod and chown change every file under a path, and a wrong path can break the whole system. Run find on the path and read the list first. For trees, u equals r w capital X sets execute only on directories and existing programs.

---

<!-- layout: bullets -->
# Special bits
- **setuid 4000**: run as the file's owner, like `passwd`
- **setgid 2000** on a directory: new files inherit its group
- **sticky 1000**: delete only your own files, like `/tmp`
- Keep setuid-root programs to a minimum

???
passwd is setuid root, which is how ordinary users can update the shadow file. A setgid directory keeps a shared team tree in one group. The sticky bit on slash tmp stops users deleting each other's files.

---

<!-- layout: anim -->
# umask removes bits

```anim
{
  "type": "table",
  "title": "Requested mode minus umask",
  "columns": ["umask", "file (666)", "dir (777)"],
  "frames": [
    { "rows": [["022", "644", "755"]], "caption": "umask 022 removes write for group and other." },
    { "rows": [["022", "644", "755"], ["002", "664", "775"]], "highlight": [[1, 1], [1, 2]], "caption": "002 keeps group write, used with private user groups." },
    { "rows": [["022", "644", "755"], ["002", "664", "775"], ["027", "640", "750"]], "highlight": [[2, 1], [2, 2]], "caption": "027 removes everything for other: a hardened default." },
    { "rows": [["022", "644", "755"], ["002", "664", "775"], ["027", "640", "750"], ["077", "600", "700"]], "highlightRows": [3], "caption": "077 makes new files private to the owner." }
  ]
}
```

Files are never executable by default.

???
Programs usually request six six six for files and seven seven seven for directories. The umask switches bits off. Twenty-two gives six forty-four and seven fifty-five. Oh twenty-seven gives six forty and seven fifty, and oh seventy-seven makes everything private.

---

<!-- layout: compare -->
# Who gets sudo by default
## Debian, Ubuntu
- Group `sudo`
- `usermod -aG sudo alice`
## Fedora, RHEL
- Group `wheel`
- `usermod -aG wheel alice`

???
Both families grant full sudo to one admin group, but the group name differs. Scripts that add users to sudo must check the family first.

---

<!-- layout: code -->
# Least privilege with sudo
```text
# sudo visudo -f /etc/sudoers.d/deploy
%deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart orders.service

# Never grant these: each one escapes to a root shell
# alice ALL=(root) /usr/bin/vim, /usr/bin/less, /bin/bash
```

???
This line lets the deploy group restart exactly one service and nothing else, with arguments fixed. Always edit with visudo, which checks syntax before saving. Editors, pagers and shells can all spawn a root shell, so never grant them.

---

<!-- layout: diagram -->
# The app directory, by path
```mermaid
flowchart TD
    T["/srv/orders 0750 root:orders + ACL deploy"] --> R["releases 2775 root:deploy"]
    T --> U["uploads 0700 orders:orders"]
    T --> E["app.env 0640 root:orders"]
```
The parent directory protects every child.

???
The app owns only uploads. Code and secrets are owned by root. The top directory lets in the app's group and, through one ACL entry, the deploy team, and blocks everyone else before they reach the children.

---

<!-- layout: quiz -->
# You own a file with mode ---rwxrwx. Can you read it?
- Yes, group and other bits apply too
- No, the kernel checks only the owner bits for you (correct)
- Yes, owners can always read their files
- Only if you are in the file's group

???
The kernel picks the first matching class and checks only those bits. You are the owner, so the owner triplet applies, and it is empty. You could chmod it, though, because the owner may always change the mode.

---

<!-- layout: recap -->
# Recap
- One class is checked: owner, else group, else other
- `r` 4, `w` 2, `x` 1; directories need `x` to pass through
- umask removes bits: `022` gives `644` and `755`
- One system user per service; secrets `600` or `640`
- Command-limited sudo, edited with `visudo`

???
Choose the owner and group carefully, then set modes. Never fix a permission error with seven seven seven. Next lesson looks at the processes these users run, and how to inspect and control them with signals.
