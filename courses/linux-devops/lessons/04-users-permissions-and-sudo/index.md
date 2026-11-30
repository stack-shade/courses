---
title: "Users, permissions and sudo"
slug: "04-users-permissions-and-sudo"
number: 4
module: "command-line"
summary: "Users and groups, owners and permission bits, special bits, umask, sudo and least privilege."
objectives:
  - "Read and change permission bits in symbolic and octal form"
  - "Explain users, groups, service accounts and root"
  - "Predict file modes from the umask"
  - "Grant limited privilege with sudo instead of sharing root"
prerequisites: ["02-the-shell-and-files"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "credentials(7): process identifiers (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/credentials.7.html"
  - title: "inode(7): file mode and permission bits (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/inode.7.html"
  - title: "chmod(1) (man7.org)"
    url: "https://man7.org/linux/man-pages/man1/chmod.1.html"
  - title: "umask(2) (man7.org)"
    url: "https://man7.org/linux/man-pages/man2/umask.2.html"
  - title: "GNU Coreutils manual: file permissions"
    url: "https://www.gnu.org/software/coreutils/manual/coreutils.html"
  - title: "sudoers manual (sudo project)"
    url: "https://www.sudo.ws/docs/man/sudoers.man/"
---

## Why this matters

A deploy fails. The app cannot write uploads to `/var/www/app/uploads` and logs `Permission denied`. Someone on the team "fixes" it:

```bash
sudo chmod -R 777 /var/www
```

The error goes away. So does every protection on that tree. Now any process on the machine, under any user, can rewrite the app's code, its config with the database password, and its uploaded files. If an attacker gets code execution in *any* service on the box, even a minor one, they can plant a backdoor in your app's source and wait for the next restart.

The real fix took one line and changed 1 directory instead of thousands of files: give the app's user write access to `uploads` and nothing else.

Permissions are how Linux decides who may read, change and run each file. They are the first and cheapest layer of defence on a server. Getting them right means a bug in one service stays in that service. Getting them wrong means one mistake becomes a breach.

## Mental model

Every running process carries an identity: a **user ID (UID)** and one or more **group IDs (GIDs)**. Every file carries an **owner**, a **group** and a **mode**: three sets of read, write and execute bits, for the owner, the group and everyone else. When a process touches a file, the kernel picks *one* set of bits to check.

```mermaid
flowchart TD
    S["Process asks to open a file"] --> R{"Process UID is 0 (root)?"}
    R -->|"yes"| OK["Allowed (mostly)"]
    R -->|"no"| O{"UID equals file owner?"}
    O -->|"yes"| UB["Check owner bits only"]
    O -->|"no"| G{"File group in process groups?"}
    G -->|"yes"| GB["Check group bits only"]
    G -->|"no"| OB["Check other bits only"]
```

Notice that the kernel stops at the first class that matches. If you own a file with mode `---rwxrwx`, you are denied, even though the group and everyone else have full access. The bits are not added together.

Two consequences follow. First, you control access by choosing the *owner* and *group* of a file as much as by the bits. Second, root skips most of these checks, which is why running everything as root removes the protection entirely.

## Users, groups and root

### Where identities live

Users and groups are just numbers to the kernel. Names are mapped to numbers in plain text files:

- `/etc/passwd`: one line per user: name, UID, primary GID, home directory and login shell.
- `/etc/group`: one line per group with its GID and members.
- `/etc/shadow`: password hashes, readable only by root.

```bash
grep -E '^(root|daemon|nobody):' /etc/passwd
```

```text
root:x:0:0:root:/root:/bin/bash
daemon:x:2:2:daemon:/sbin:/sbin/nologin
nobody:x:65534:65534:Kernel Overflow User:/:/sbin/nologin
```

The `x` in the second field means the password hash is in `/etc/shadow`. On Debian and Ubuntu, `daemon`'s shell is `/usr/sbin/nologin`; on Fedora and RHEL it is `/sbin/nologin`. The output above is from a Red Hat family system. `id` shows the identity of the current process:

```text
$ id
uid=1000(dev) gid=1000(dev) groups=1000(dev),10(wheel)
```

### Kinds of users

- **root** (UID 0) is the superuser. The kernel bypasses most permission checks for it.
- **Human users** usually start at UID 1000.
- **System or service users** have low UIDs (typically below 1000), no password and a `nologin` shell. Packages create them, for example `www-data` (Debian/Ubuntu Nginx and Apache) or `nginx` (Fedora/RHEL Nginx). Each service runs as its own user so a compromise is contained.

### Managing users and groups

The low-level tools exist on both families. Debian and Ubuntu also have a friendlier `adduser` script; on Fedora and RHEL, `adduser` is just another name for `useradd`.

```bash
sudo useradd --system --home-dir /var/lib/orders --shell /usr/sbin/nologin orders  # service account
sudo useradd -m -s /bin/bash alice      # human user with a home directory
sudo passwd alice                       # set her password
sudo groupadd deploy                    # new group
sudo usermod -aG deploy alice           # ADD alice to deploy, keep other groups
```

> [!WARNING]
> `usermod -G deploy alice` without `-a` *replaces* all of alice's supplementary groups with just `deploy`. If that removes her from the admin group, she may lose sudo. Always use `-aG`.

Group changes apply to new login sessions. Alice must log out and back in (or run `newgrp deploy`) before her shell has the new group.

## Permission bits

### Reading a mode

`ls -l` shows the mode as ten characters:

```text
-rwxr-x---  1 orders deploy  2048 Nov 30 10:00 run.sh
drwxrwsr-x  2 root   deploy  4096 Nov 30 10:00 releases
```

The first character is the type: `-` file, `d` directory, `l` symlink. The next nine are three triplets for **user (owner)**, **group** and **other**. Each triplet is `r` read, `w` write, `x` execute, or `-` for off.

Each bit has a value: `r` = 4, `w` = 2, `x` = 1. Add them per triplet to get the **octal** form. Here is `chmod 750` being decoded:

```anim
{
  "type": "table",
  "title": "Decode mode 750",
  "columns": ["class", "r (4)", "w (2)", "x (1)", "sum"],
  "frames": [
    { "rows": [["user", "-", "-", "-", "?"], ["group", "-", "-", "-", "?"], ["other", "-", "-", "-", "?"]], "caption": "Three classes, three bits each, all off." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "-", "-", "-", "?"], ["other", "-", "-", "-", "?"]], "highlightRows": [0], "caption": "7 = 4 + 2 + 1: the owner can read, write and execute." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "r", "-", "x", "5"], ["other", "-", "-", "-", "?"]], "highlightRows": [1], "caption": "5 = 4 + 1: the group can read and execute, not write." },
    { "rows": [["user", "r", "w", "x", "7"], ["group", "r", "-", "x", "5"], ["other", "-", "-", "-", "0"]], "highlightRows": [2], "caption": "0: everyone else gets nothing. The result is rwxr-x---." }
  ]
}
```

Notice that each digit is independent. `750` is a common mode for a program directory: the owner manages it, the team can use it, and nobody else can even look.

Common modes worth recognising:

| Octal | Symbolic | Typical use |
|---|---|---|
| `644` | `rw-r--r--` | Normal files: config, HTML |
| `600` | `rw-------` | Secrets: private keys, `.env` files |
| `755` | `rwxr-xr-x` | Programs and public directories |
| `750` | `rwxr-x---` | App directories shared with one group |
| `700` | `rwx------` | Private directories such as `~/.ssh` |
| `640` | `rw-r-----` | Config with secrets that a service group reads |

### Files versus directories

The same letters mean different things on a directory, and this trips people up:

| Bit | On a file | On a directory |
|---|---|---|
| `r` | Read the contents | List the names inside (`ls`) |
| `w` | Change the contents | Create, delete and rename entries inside |
| `x` | Run it as a program | Enter it (`cd`) and access files inside by name |

Two surprises follow. Deleting a file needs `w` on the *directory*, not on the file, so you can delete a read-only file from a directory you can write to. And a directory with `r` but no `x` lets you list names but not open anything:

```text
$ chmod 644 dx
$ ls dx
inside
$ cd dx
bash: cd: dx: Permission denied
```

To reach `/var/www/app/uploads/a.jpg`, a process needs `x` on *every* directory on the path: `/`, `/var`, `/var/www`, `/var/www/app` and `uploads`. A single missing `x` anywhere along the path is the most common cause of a confusing `Permission denied`. `namei -l /var/www/app/uploads/a.jpg` prints the owner and mode of every component so you can spot it.

### Changing modes and owners

```bash
chmod 640 app.env              # octal: set all bits at once
chmod u+x deploy.sh            # symbolic: add execute for the owner
chmod g-w,o= shared.txt        # remove group write, clear all other bits
chown orders:deploy app.env    # change owner and group (needs root)
chgrp deploy releases          # change only the group
```

Symbolic mode changes only what you name. Octal sets every bit, so `chmod 640` is predictable and easy to review in scripts.

> [!WARNING]
> `chmod -R` and `chown -R` change every file under a path, and there is no undo. A wrong path, such as `/` or `/etc`, can make a system unbootable or break sudo. Run `find <path> | head` first to check what you are about to change. For trees, use `chmod -R u=rwX,g=rX,o= dir`: capital `X` adds execute only on directories and on files that are already executable, so data files do not become programs.

### Special bits

Three more bits sit in front of the usual nine, as a fourth leading octal digit:

- **setuid (4000)** on a program makes it run as the file's *owner*, not the caller. `/usr/bin/passwd` is `4755` (`-rwsr-xr-x`) and owned by root, so an ordinary user can update `/etc/shadow` through it. Every setuid-root program is a target for attackers, so keep the list short. Linux ignores setuid on scripts.
- **setgid (2000)** on a directory makes new files inside inherit the directory's group instead of the creator's primary group. That is how a shared team directory stays usable: `chmod 2775 /srv/releases`.
- **sticky (1000)** on a directory lets users delete only their own files, even if the directory is world-writable. `/tmp` is `1777` (`drwxrwxrwt`) for exactly this reason.

```bash
stat -c '%a %A %n' /tmp /usr/bin/passwd /etc/shadow
```

```text
1777 drwxrwxrwt /tmp
4755 -rwsr-xr-x /usr/bin/passwd
0 ---------- /etc/shadow
```

`/etc/shadow` has no bits at all on Red Hat family systems; only root, which bypasses the check, can read it. Debian and Ubuntu use `640` with group `shadow` instead.

## umask: the default permissions

When a program creates a file, it asks for a mode, usually `666` for files and `777` for directories. The process's **umask** then *removes* bits. The final mode is the requested mode with every umask bit turned off.

```mermaid
flowchart LR
    A["Program requests 666"] --> M["Remove bits set in umask 022"]
    M --> F["File created as 644"]
    B["mkdir requests 777"] --> M2["Remove bits set in umask 022"]
    M2 --> D["Directory created as 755"]
```

Notice that the umask only ever takes bits away. That is why new files are never executable by default: the program did not request `x` in the first place.

| umask | New file | New directory | Typical where |
|---|---|---|---|
| `022` | `644` | `755` | Common system default; root on most distributions |
| `002` | `664` | `775` | Regular users on distributions that give each user a private group, such as Fedora and RHEL |
| `027` | `640` | `750` | Hardened servers; no access for others |
| `077` | `600` | `700` | Secrets; private by default |

`umask` prints the current value and `umask -S` the symbolic form. A real session on a Rocky Linux machine:

```text
$ umask
0002
$ touch f1; mkdir d1; ls -ld f1 d1
drwxrwxr-x 2 dev dev 4096 Nov 30 18:14 d1
-rw-rw-r-- 1 dev dev    0 Nov 30 18:14 f1
$ (umask 077; touch f2; mkdir d2; ls -ld f2 d2)
drwx------ 2 dev dev 4096 Nov 30 18:14 d2
-rw------- 1 dev dev    0 Nov 30 18:14 f2
```

The parentheses run the commands in a subshell, so the stricter umask does not leak into your session. For a service, set it in its systemd unit with `UMask=0027` so files it writes are not world-readable.

## sudo and least privilege

### Why not just log in as root

Logging in as root means every command, typo and script runs with no checks, and every action in the logs is just "root". **sudo** fixes both: you work as yourself and raise privilege for one command at a time. Each use is logged with your name, and access can be limited to specific commands.

```bash
sudo systemctl restart nginx    # one command as root
sudo -u postgres psql           # run as another user
sudo -l                         # what am I allowed to run?
sudo -i                         # root login shell: use sparingly
```

What happens when you type `sudo systemctl restart nginx`:

```mermaid
flowchart LR
    U["alice runs sudo cmd"] --> P{"Policy in sudoers allows alice to run cmd?"}
    P -->|"no"| D["Refused and logged"]
    P -->|"yes"| A{"Password needed?"}
    A -->|"yes"| PW["Ask for alice's own password"]
    A -->|"no, NOPASSWD"| L["Log: alice ran cmd as root"]
    PW --> L
    L --> R["Run cmd as root"]
```

Notice two things. sudo asks for *your* password, not root's, so root can have no password at all. And the log records the real person, which is what you need when you review what changed during an incident. sudo itself can do this because it is a setuid-root program.

### Who may use sudo

The policy lives in `/etc/sudoers` and in drop-in files under `/etc/sudoers.d/`. The default policy grants full sudo to one admin group, and that group differs by family:

```bash
# Debian / Ubuntu: the sudo group
sudo usermod -aG sudo alice

# Fedora / RHEL: the wheel group
sudo usermod -aG wheel alice
```

Least privilege means granting only what a job needs. A CI deploy user needs to restart one service, not to be root:

```text
# /etc/sudoers.d/deploy  (edit with: sudo visudo -f /etc/sudoers.d/deploy)
deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart orders.service
```

Read it as: user `deploy`, on all hosts, may run as `root`, without a password, exactly this command with exactly these arguments. Arguments matter: with a command listed this way, `sudo systemctl stop orders.service` is refused.

> [!IMPORTANT]
> Always edit sudoers files with `visudo`. It checks the syntax before saving. A syntax error in a sudoers file can stop sudo from working for everyone, and if root has no password you may be locked out of administration. Also note that sudo ignores files in `/etc/sudoers.d/` whose names contain a dot or end in `~`, so `deploy.conf` would be silently skipped.

Some commands are as good as root no matter how you list them. Allowing `sudo vim`, `sudo less` or `sudo bash` lets the user open a root shell from inside them. Allowing `sudo chown` or `sudo cp` with free arguments lets them overwrite `/etc/sudoers` itself. Grant exact commands with fixed arguments, or a small wrapper script owned by root that is not writable by the user.

## Worked example

You deploy an orders API to `/srv/orders`. Requirements:

- The app runs as service user `orders` and must not be able to change its own code.
- It writes uploads to `/srv/orders/uploads`.
- It reads a secrets file `/srv/orders/app.env`.
- Two engineers in group `deploy` ship new releases into `/srv/orders/releases`.
- Nobody else on the machine can read any of it.

```anim
{
  "type": "terminal",
  "title": "Set up ownership and modes for an app",
  "frames": [
    { "lines": ["$ sudo useradd --system --shell /usr/sbin/nologin orders", "$ sudo groupadd deploy", "$ sudo usermod -aG deploy alice"], "caption": "Create the service user, the team group, and add alice with -aG." },
    { "lines": ["$ sudo install -d -o root -g orders -m 0750 /srv/orders", "$ sudo setfacl -m g:deploy:rx /srv/orders"], "caption": "Top directory: the app's group and the deploy team may enter; others may not." },
    { "lines": ["$ sudo install -d -o root -g deploy -m 2775 /srv/orders/releases", "$ sudo install -d -o orders -g orders -m 0700 /srv/orders/uploads"], "caption": "releases is setgid and team-writable; uploads belongs only to the app." },
    { "lines": ["$ sudo install -o root -g orders -m 0640 app.env /srv/orders/app.env"], "caption": "The secrets file is owned by root and readable by the app's group only." },
    { "lines": ["$ ls -l /srv/orders", "-rw-r----- 1 root   orders  211 Nov 30 10:00 app.env", "drwxrwsr-x 2 root   deploy 4096 Nov 30 10:00 releases", "drwx------ 2 orders orders 4096 Nov 30 10:00 uploads"], "caption": "Each path has exactly the access it needs. (Simplified listing.)" }
  ]
}
```

Notice that the app owns only the one directory it must write to. Everything else is owned by root, so a bug in the app cannot rewrite its own code or secrets.

Step by step:

1. **Identities.** `orders` is a system user with no login shell. `deploy` is the team group, and `-aG` adds alice without dropping her other groups. `install -d` creates a directory and sets owner, group and mode in one command, which is tidier in scripts than `mkdir` plus `chown` plus `chmod`.
2. **Top directory: `0750 root:orders`, plus one ACL.** The app needs `x` on `/srv/orders` to reach anything inside, and it gets that through the group class. The engineers also need to pass through to reach `releases`, but a file has only one group. A **POSIX ACL** adds one more entry: `setfacl -m g:deploy:rx` gives group `deploy` read and execute on this directory only. `ls -l` then shows a `+` after the mode, and `getfacl /srv/orders` lists the entries.
3. **Releases: `2775 root:deploy`.** Team members can create and change files. The setgid bit makes every new release belong to group `deploy`, whoever creates it. The app reads and runs the code through the "other" bits `r-x`. Other users on the machine also match "other" here, but they never get this far, because the top directory blocks them. The parent directory protects the child.
4. **Uploads: `0700 orders:orders`.** Only the app can read or write uploads.
5. **Secrets: `0640 root:orders`.** Root can edit it, the app can read it through its group, and nobody else can see it. The app cannot change it. Engineers in `deploy` cannot read it either, which is usually what you want.
6. **Restart without root.** A sudoers drop-in lets `deploy` members run only one command:

```text
%deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart orders.service
```

The `%` prefix means a group. The lesson of step 2 and step 3 is that you must reason about every directory on the path, not just the leaf. Three classes per file are usually enough; when they are not, one ACL entry is better than opening the "other" bits.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Owner, group and mode bits | Simple, fast, everywhere, easy to audit with `ls -l` | Only three classes per file | Almost always, as the base layer |
| POSIX ACLs (`setfacl`) | Extra named users and groups per file | Harder to see (`ls -l` shows only a `+`); easy to forget | One more principal needs access and groups do not fit |
| setgid shared directory | Team files keep one group automatically | Members also need a permissive umask such as `002` | Several people write to one tree |
| Full sudo for admins | Simple, logged per user | One stolen account is root | Small teams of trusted administrators |
| Command-limited sudo | Least privilege for automation | Must be written carefully; some commands escalate | CI users, on-call helpers, service operations |
| Mandatory access control (SELinux, AppArmor) | Confines even root-run services | Learning curve; denials look like permission bugs | Internet-facing servers, regulated environments |

Failure modes to plan for:

- **`chmod -R 777`.** Removes all isolation and makes code and secrets writable by everyone. Fix the owner or group of the one path that needs it.
- **Missing `x` on a parent directory.** The file's mode looks right but access fails. Check the whole path with `namei -l`.
- **SELinux denial that looks like a permission error.** On Fedora and RHEL, a correctly permissioned file can still be blocked by its SELinux label. Check `sudo ausearch -m avc -ts recent` or the journal before loosening modes.
- **Broken sudoers.** A syntax error disables sudo. Always use `visudo`, and keep a second root session open while changing it.

## Common mistakes

- **`chmod 777` to make an error go away:** it hides the real problem and lets any process rewrite the file. Find which user needs access and change owner or group instead.
- **`usermod -G` without `-a`:** it replaces the user's groups and can remove admin rights. Use `usermod -aG`.
- **Running services as root:** any bug becomes full control of the machine. Create a system user per service and give it only the directories it writes.
- **Secrets with mode `644`:** every user and service on the machine can read the database password. Use `600` or `640` with a dedicated group.
- **Editing `/etc/sudoers` with a normal editor:** one typo can disable sudo. Use `visudo` or `visudo -f /etc/sudoers.d/<name>`.
- **Forgetting directory `x`:** files look readable but are not reachable. Give `x` on every directory on the path.
- **Granting `sudo` on editors or shells:** the user can escape to a root shell. Grant fixed commands only.

## In an interview

DevOps and SRE interviews ask "what does `chmod 755` mean?", "what is the sticky bit?", "how do you give a CI user permission to restart one service?" or "a service gets permission denied writing a file; how do you debug it?" Backend interviews ask why a service should not run as root and where secrets files should live.

A strong answer decodes octal modes quickly, explains that the kernel checks exactly one class (owner, then group, then other), knows the directory meaning of `r`, `w` and `x`, and uses least privilege: a system user per service, root-owned code, a narrow writable directory, `640` secrets, and command-limited sudo edited with `visudo`. Mentioning `namei -l` for path debugging and SELinux or AppArmor as a second layer stands out.

Likely follow-ups:

- **"Why can a user change their password if `/etc/shadow` is root-only?"** `passwd` is setuid root, so it runs as root and updates the file on the user's behalf, after checking that they may only change their own entry.
- **"Can you delete a file you have no write permission on?"** Yes, if you have write and execute permission on the directory, because deleting edits the directory, not the file. The sticky bit on `/tmp` blocks this for other users' files.
- **"What is the difference between `sudo su -` and `sudo -i`?"** Both give a root login shell. `sudo -i` does it directly through sudo's policy and logging; `sudo su -` runs a second program to do the same. Prefer single `sudo` commands over either.

## Practice

1. A file has mode `-rw-r-----`, owner `alice` and group `dev`. Can `bob`, who is in group `dev`, read it? Can he write it? Can `carol`, in no shared group, read it?

> [!TIP]
> **Answer:** Bob matches the group class, so the group bits `r--` apply: he can read but not write. Carol falls into "other", which has `---`, so she cannot read it.

2. Your umask is `027`. What modes do a new file and a new directory get?

> [!TIP]
> **Answer:** Files request `666`; removing `027` gives `640` (`rw-r-----`). Directories request `777`; removing `027` gives `750` (`rwxr-x---`).

3. Write a sudoers line that lets members of group `oncall` reload, but not restart or stop, `nginx.service`, without a password.

> [!TIP]
> **Answer:** `%oncall ALL=(root) NOPASSWD: /usr/bin/systemctl reload nginx.service`, in a file such as `/etc/sudoers.d/oncall` created with `sudo visudo -f /etc/sudoers.d/oncall`. Check the path to `systemctl` with `command -v systemctl`.

## Recap

- Every process has a UID and GIDs; every file has an owner, a group and a mode.
- The kernel checks exactly one class: owner, else group, else other. Bits are not combined.
- `r` = 4, `w` = 2, `x` = 1; `640` and `750` are the workhorse modes for apps.
- On a directory, `w` controls creating and deleting entries, and `x` controls access by name.
- setuid runs a program as its owner, setgid directories share a group, and sticky protects shared directories.
- The umask removes bits from what programs request: `022` gives `644` and `755`.
- Use sudo with your own account, limit automation to exact commands, and edit sudoers only with `visudo`.

## Further reading

- [credentials(7)](https://man7.org/linux/man-pages/man7/credentials.7.html): real, effective and saved user and group IDs and how they change.
- [inode(7)](https://man7.org/linux/man-pages/man7/inode.7.html): the file mode bits, including setuid, setgid and sticky.
- [chmod(1)](https://man7.org/linux/man-pages/man1/chmod.1.html): symbolic and octal modes, including capital `X`.
- [umask(2)](https://man7.org/linux/man-pages/man2/umask.2.html): exactly how the umask is applied when files are created.
- [GNU Coreutils manual](https://www.gnu.org/software/coreutils/manual/coreutils.html): the "File permissions" chapter, with every mode syntax explained.
- [sudoers manual](https://www.sudo.ws/docs/man/sudoers.man/): the policy file format, command matching and the `sudoers.d` rules.
