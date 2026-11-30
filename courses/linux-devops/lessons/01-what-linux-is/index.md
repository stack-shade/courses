---
title: "What Linux is"
slug: "01-what-linux-is"
number: 1
module: "command-line"
summary: "The kernel, distributions, the shell and the filesystem layout, and why most servers run Linux."
objectives:
  - "Explain the roles of the kernel, the distribution and the shell"
  - "Navigate the standard filesystem hierarchy and know where config, logs and data live"
  - "Identify an unknown server's distribution, kernel and init system in under a minute"
  - "Pick a distribution for a server or a laptop"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Linux Kernel documentation"
    url: "https://docs.kernel.org/"
  - title: "hier(7): description of the filesystem hierarchy (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/hier.7.html"
  - title: "file-hierarchy(7): systemd's file system hierarchy overview (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/file-hierarchy.7.html"
  - title: "os-release(5): operating system identification (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/os-release.5.html"
  - title: "syscalls(2): Linux system calls (man7.org)"
    url: "https://man7.org/linux/man-pages/man2/syscalls.2.html"
  - title: "Filesystem Hierarchy Standard 3.0 (Linux Foundation)"
    url: "https://refspecs.linuxfoundation.org/FHS_3.0/fhs/index.html"
---

## Why this matters

You inherit a deploy script. It is 40 lines long and it worked for the last person. You run it against a new server and it dies on line 3:

```text
./deploy.sh: line 3: apt-get: command not found
```

You fix that line and it dies on line 12, because it copies an Nginx config into `/etc/nginx/sites-enabled/`, and that directory does not exist on this machine. Then the log path it tails is empty, because this server keeps its logs in the systemd journal instead of a file.

Nothing here is broken. The script was written for Ubuntu and the new server runs Rocky Linux, a member of the Red Hat family. Both are "Linux". Both run the same kernel code. But they ship different package managers, different default config layouts and different conventions.

If you treat "Linux" as one thing, these surprises cost you an hour each. If you know which layer each difference lives in, you can find the answer in a minute. This lesson gives you that map: what the kernel does, what a distribution adds, where the shell fits, and where every kind of file lives on disk.

## Mental model

Think of a Linux system as a stack of layers. Each layer only talks to the one directly below it.

```mermaid
flowchart TD
    A["Your app (Python, Node, Go, Java)"] --> S["Shell and tools (bash, ls, grep)"]
    A --> L["System libraries (glibc or musl)"]
    S --> L
    L --> K["Kernel: processes, memory, files, network"]
    I["Init system (systemd, PID 1)"] --> K
    K --> H["Hardware or virtual machine"]
```

Notice where the line between "the kernel" and "everything else" falls. Your app, the shell, the tools and even the init system are ordinary programs running in **user space**. Only the kernel runs in **kernel space**, with full access to the hardware. Every time a program needs to open a file, send a packet or start another program, it asks the kernel through a **system call**.

That one picture explains most of the vocabulary:

- **Linux**, strictly, is the kernel: the program that manages CPU time, memory, files, devices and the network.
- A **distribution** (or "distro") is the kernel plus everything in the user-space layers, chosen, built, configured and updated by one project: Ubuntu, Debian, Fedora, Red Hat Enterprise Linux (RHEL), Rocky Linux, Alpine and so on.
- The **shell** is one user-space program among many. It reads the commands you type and asks the kernel to run them.

When the deploy script failed, the kernel was never the problem. The differences lived in the distribution layer.

## The kernel and system calls

### What the kernel owns

The kernel is the only program that can touch hardware directly. It owns five big jobs:

1. **Processes and scheduling.** It decides which program runs on which CPU core, for how long.
2. **Memory.** It gives each process its own virtual address space and maps it to physical RAM.
3. **Filesystems.** It turns "open `/etc/hostname`" into reads from a disk block, a network share or a value in memory.
4. **Devices.** Drivers for disks, network cards and GPUs live in the kernel or in kernel modules it loads.
5. **Networking.** The TCP/IP stack, routing and packet filtering run inside the kernel.

Linus Torvalds released the first version in 1991, and the kernel is still developed in the open under the GPLv2 licence. You can check which kernel a machine runs with `uname -r`:

```bash
uname -r
```

```text
4.18.0-553.8.1.el8_10.x86_64
```

That version string tells you a lot. `4.18.0` is the upstream kernel version the distribution started from. `-553.8.1.el8_10` is the distribution's own build number: Red Hat Enterprise Linux 8 and its rebuilds keep the 4.18 base for the life of the release and backport fixes into it. An Ubuntu machine shows a string like `6.8.0-45-generic`. The same upstream code, packaged in different ways.

### System calls: the only door into the kernel

A program cannot read a file by itself. It calls a library function such as `fopen()`, and the C library turns that into a system call such as `openat`. The CPU switches into kernel mode, the kernel checks permissions, does the work and returns a result. The `syscalls(2)` man page lists several hundred of them.

You can watch this happen with `strace`, which prints every system call a program makes. Here is `cat` reading one file (output trimmed to the interesting lines):

```bash
strace -e trace=openat,read,write,close cat /etc/os-release > /dev/null
```

```text
openat(AT_FDCWD, "/etc/os-release", O_RDONLY) = 3
read(3, "NAME=\"Rocky Linux\"\nVERSION=\"8.10"..., 131072) = 517
write(1, "NAME=\"Rocky Linux\"\nVERSION=\"8.10"..., 517) = 517
read(3, "", 131072)                     = 0
close(3)                                = 0
+++ exited with 0 +++
```

```anim
{
  "type": "graph",
  "title": "cat reads a file through system calls",
  "nodes": [
    { "id": "cat", "label": "cat", "col": 0, "row": 1 },
    { "id": "libc", "label": "glibc", "col": 1, "row": 1 },
    { "id": "k", "label": "Kernel", "col": 3, "row": 1 },
    { "id": "disk", "label": "Disk", "col": 5, "row": 0 },
    { "id": "term", "label": "Terminal", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "cat", "to": "libc" },
    { "from": "libc", "to": "k", "label": "syscall" },
    { "from": "k", "to": "disk", "label": "read blocks" },
    { "from": "k", "to": "term", "label": "write" }
  ],
  "frames": [
    { "active": ["cat", "libc"], "edges": [["cat", "libc"]], "caption": "cat asks the C library to open /etc/os-release." },
    { "active": ["libc", "k"], "edges": [["libc", "k"]], "status": { "k": "openat = 3" }, "caption": "openat enters the kernel, which checks permissions and returns file descriptor 3." },
    { "active": ["k", "disk"], "edges": [["k", "disk"]], "status": { "k": "read 517 B" }, "caption": "read(3) makes the kernel fetch the data from disk or the page cache." },
    { "active": ["k", "term"], "edges": [["k", "term"]], "status": { "k": "write(1)" }, "caption": "write(1) sends the bytes to standard output, here the terminal." },
    { "active": ["cat"], "status": { "cat": "exit 0" }, "caption": "close(3) frees the descriptor and cat exits with status 0." }
  ]
}
```

Notice that `cat` never touches the disk or the screen itself. Every interaction with the outside world is a request to the kernel, and the kernel can refuse it. That is where permissions, resource limits and container isolation are enforced.

### Virtual filesystems: the kernel as files

The kernel also exposes its own state as files. `/proc` holds one directory per process plus system-wide counters, and `/sys` describes devices and kernel settings. None of these "files" exist on disk. The kernel generates their contents when you read them.

```bash
cat /proc/version          # kernel build string
cat /proc/loadavg          # load averages and running process count
ls /sys/class/net          # network interfaces the kernel knows about
```

This is why so many Linux tools are thin wrappers. `ps` reads `/proc/<pid>/` directories. `free` reads `/proc/meminfo`. You will use this in lesson 5.

## Distributions: the same kernel, different choices

A distribution answers a long list of questions the kernel does not care about. Which C library? Which init system? Which package format? How often do releases come out, and how long are they patched? Where do config files go?

### The families you will meet

Most servers you touch come from a few families. Members of a family share a package format and most conventions.

| Family | Examples | Package tool | Package format | Typical use |
|---|---|---|---|---|
| Debian | Debian, Ubuntu | `apt` (`apt-get`) | `.deb` | Cloud VMs, laptops, many container base images |
| Red Hat | RHEL, Fedora, Rocky Linux, AlmaLinux, CentOS Stream | `dnf` (older: `yum`) | `.rpm` | Enterprise servers, regulated environments |
| Alpine | Alpine Linux | `apk` | `.apk` | Small container images |
| Arch | Arch Linux | `pacman` | `.pkg.tar.zst` | Desktops for people who like rolling releases |

The same task looks different in each family. Installing Nginx:

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install nginx

# Fedora / RHEL / Rocky / Alma
sudo dnf install nginx
```

Alpine is the odd one out in a deeper way. It uses **musl** instead of **glibc** as its C library, so a binary compiled against glibc may not run on it. That matters when you build container images (module 4).

### Release models

Distributions also differ in how they change over time:

- **Long-term support (LTS) releases** freeze major versions and backport security fixes for years. Ubuntu LTS releases come every two years with five years of standard support. RHEL major releases are supported for about ten years. Debian stable releases are supported for about three years, plus extra years through the Debian LTS project. Exact dates are on each project's lifecycle page.
- **Fast-moving releases** such as Fedora ship a new version roughly every six months with recent kernels and tools, and each version is supported for about 13 months.
- **Rolling releases** such as Arch have no versions. You update continuously.

For servers, the trade is simple. LTS gives you fewer surprises and older software. Fast and rolling releases give you new features and more change to absorb.

### What stays the same

Because they share a kernel, all of them run the same kinds of processes, use the same permission model, speak the same network protocols and, almost always, use **systemd** as the init system. Commands like `systemctl`, `journalctl`, `ip` and `ss` work the same on Ubuntu and on Rocky Linux. That common core is what the rest of this course teaches. Where a family differs, the lessons show both.

## From power-on to a shell prompt

### The boot sequence

It helps to know what runs before your first command.

```mermaid
flowchart LR
    F["Firmware (UEFI or BIOS)"] --> B["Bootloader (GRUB)"]
    B --> K["Kernel + initramfs"]
    K --> S["systemd (PID 1)"]
    S --> U["Services: sshd, nginx, your app"]
    U --> L["Login over SSH"]
    L --> SH["Your shell"]
```

Notice that the kernel starts exactly one user-space program, the **init system**, as process ID 1. On nearly every current distribution that is **systemd**. Every other process on the machine is a descendant of PID 1. When you SSH into a server, `sshd` (started by systemd) authenticates you and then starts your shell.

The **initramfs** is a small temporary filesystem the bootloader loads with the kernel. It contains just enough drivers and scripts to find and mount the real root filesystem, for example on an encrypted disk or a RAID array.

### The shell is just a program

The **shell** is the program that shows you a prompt, reads a line, and runs it. The most common one on servers is **bash**. Others include `zsh` (the default on macOS) and `dash` (which Debian and Ubuntu use as `/bin/sh` for scripts, because it starts faster).

```bash
echo "$SHELL"          # your login shell, from /etc/passwd
ps -p $$ -o pid,comm   # the shell you are actually running now
```

```text
/bin/bash
    PID COMMAND
 110821 bash
```

`$$` expands to the shell's own process ID. If you start `zsh` from bash, `$SHELL` still says bash, but `ps -p $$` tells the truth.

Some commands are **built into** the shell, and others are separate programs on disk. `type` tells you which:

```bash
type cd ls
```

```text
cd is a shell builtin
ls is /usr/bin/ls
```

`cd` must be a builtin. A separate program would change its own working directory and then exit, leaving your shell where it was.

## The filesystem hierarchy

### One tree, many mounts

Linux has no drive letters. There is a single tree that starts at `/`, the **root directory**. Other disks, partitions, network shares and virtual filesystems are **mounted** onto directories inside that tree. `/proc` is a mount. A second disk might be mounted at `/data`. The layout follows the **Filesystem Hierarchy Standard** (FHS), described on Linux in the `hier(7)` man page and refined by systemd's `file-hierarchy(7)`.

```mermaid
flowchart TD
    R["/"] --> ETC["/etc config"]
    R --> VAR["/var changing data"]
    R --> USR["/usr programs"]
    R --> HOME["/home users"]
    R --> PROC["/proc kernel view"]
    VAR --> LOG["/var/log"]
    VAR --> LIB["/var/lib app state"]
    USR --> BIN["/usr/bin"]
    USR --> LOC["/usr/local"]
```

Notice the split between `/usr`, which holds programs that only change when you install or upgrade packages, and `/var`, which holds data that changes while the system runs. That split is why `/var` is the directory that fills up.

### Where things live

| Path | Holds | Example |
|---|---|---|
| `/etc` | System-wide configuration, plain text | `/etc/ssh/sshd_config`, `/etc/os-release` |
| `/var/log` | Log files (if not only in the journal) | `/var/log/nginx/access.log` |
| `/var/lib` | Persistent state for services | `/var/lib/postgresql`, `/var/lib/docker` |
| `/usr/bin`, `/usr/sbin` | Programs installed by packages | `/usr/bin/ls`, `/usr/sbin/sshd` |
| `/usr/local` | Software you install by hand, outside the package manager | `/usr/local/bin/mytool` |
| `/opt` | Self-contained third-party bundles | `/opt/someapp/` |
| `/home` | Users' home directories | `/home/dev` |
| `/root` | The root user's home | `/root/.bashrc` |
| `/tmp` | Temporary files, may be cleared on reboot | `/tmp/build-123` |
| `/run` | Runtime state, in memory, cleared on boot | PID files, sockets |
| `/dev` | Device files | `/dev/sda`, `/dev/null` |
| `/proc`, `/sys` | Kernel-generated views of processes and devices | `/proc/meminfo` |
| `/boot` | Kernel and bootloader files | `vmlinuz-*`, `initramfs-*` |
| `/srv` | Data served by this machine (by convention) | `/srv/www` |

On most current distributions, `/bin`, `/sbin` and `/lib` are just symbolic links into `/usr`. This is called the **/usr merge**. You can see it with `ls -l /`:

```text
lrwxrwxrwx.    1 root root      7 Oct 11  2021 bin -> usr/bin
lrwxrwxrwx.    1 root root      7 Oct 11  2021 lib -> usr/lib
lrwxrwxrwx.    1 root root      8 Oct 11  2021 sbin -> usr/sbin
```

### Where families differ

The hierarchy is shared, but packages put their files in slightly different places. A few you will hit early:

| Thing | Debian / Ubuntu | Fedora / RHEL |
|---|---|---|
| Nginx site configs | `/etc/nginx/sites-available/` plus symlinks in `sites-enabled/` | `/etc/nginx/conf.d/*.conf` |
| Group allowed to use sudo | `sudo` | `wheel` |
| Default `/bin/sh` | `dash` | `bash` |
| Extra security layer | AppArmor | SELinux |
| Syslog file, when rsyslog is installed | `/var/log/syslog` | `/var/log/messages` |

The deploy script from the opening hit two of these rows.

## Worked example

You are handed SSH access to a server called `web1` and told "the app is slow". Before you change anything, you want five facts: which distribution, which kernel, which init system, how much disk and memory, and where the app's config and logs live. Here is a one-minute survey (output simplified and trimmed).

```anim
{
  "type": "terminal",
  "title": "Survey an unknown server",
  "frames": [
    { "lines": ["$ grep -E '^(ID|ID_LIKE|VERSION_ID)=' /etc/os-release", "ID=\"rocky\"", "ID_LIKE=\"rhel centos fedora\"", "VERSION_ID=\"8.10\""], "caption": "os-release says Rocky Linux 8.10, a Red Hat family system, so use dnf." },
    { "lines": ["$ uname -r", "4.18.0-553.8.1.el8_10.x86_64"], "caption": "The kernel is the distribution's 4.18 build with backported fixes." },
    { "lines": ["$ ps -p 1 -o pid,comm", "    PID COMMAND", "      1 systemd"], "caption": "PID 1 is systemd, so services are managed with systemctl." },
    { "lines": ["$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/sda3        40G   38G  2.0G  95% /"], "caption": "The root filesystem is 95% full. That is a strong lead. (Simplified.)" },
    { "lines": ["$ systemctl status myapp --no-pager | head -3", "* myapp.service - Orders API", "     Loaded: loaded (/etc/systemd/system/myapp.service; enabled)", "     Active: active (running) since Mon 2026-11-30 09:12:03 UTC"], "caption": "The unit file shows where the app is defined. (Simplified.)" }
  ]
}
```

Notice that every step reads state and changes nothing. That habit matters on a server you do not know yet.

Step by step:

1. **Distribution.** `/etc/os-release` is present on every systemd-era distribution. `ID_LIKE` tells you the family. Here it says `rhel`, so package commands use `dnf`, and the sudo group is `wheel`.
2. **Kernel.** `uname -r` gives `4.18.0-...el8_10`. You now know which kernel docs and known issues apply.
3. **Init system.** PID 1 is `systemd`. Services are units you inspect with `systemctl` and logs are in `journalctl`.
4. **Resources.** `df -h /` shows the root filesystem at 95% with 2.0 GB left of 40 GB. Many apps slow down or fail when they cannot write temp files or logs. Run `free -h` next for memory.
5. **App layout.** The unit file lives in `/etc/systemd/system/`, so it was installed by hand, not by a package (packaged units live in `/usr/lib/systemd/system/`). Its config is probably in `/etc/myapp/`, its state in `/var/lib/myapp/` and its logs in the journal: `journalctl -u myapp`.

Five commands, nothing modified, and you have a strong first hypothesis: the disk is nearly full. Lesson 2 shows how to find what is filling it.

## Trade-offs and failure modes

Choosing a distribution is mostly choosing a set of trade-offs.

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Ubuntu LTS | Huge community, many guides, recent-enough packages, five-year support | Some Ubuntu-specific tooling (for example snap packages) | General-purpose cloud servers and developer laptops |
| Debian stable | Very conservative, minimal defaults, community-run | Older package versions | Long-lived servers where change is a risk |
| RHEL or a rebuild (Rocky, Alma) | Ten-year lifecycle, SELinux by default, vendor certification | Older kernel base, subscription for RHEL itself | Enterprises and software certified only for RHEL |
| Fedora | Newest stable kernels and tools | About 13 months of support per release | Workstations, or testing what RHEL will get later |
| Alpine | Very small images, fast installs | musl instead of glibc can break prebuilt binaries | Container base images for static or musl-built apps |

Failure modes to plan for:

- **Script assumes one family.** `apt-get` or `/etc/nginx/sites-enabled` on a Red Hat system, or `dnf` on Ubuntu. Check `ID` and `ID_LIKE` in `/etc/os-release` at the top of scripts, or use a configuration management tool that abstracts it.
- **End of life.** An unsupported release gets no security fixes. Track the end-of-life date of every distribution you run.
- **Library mismatch.** A binary built on a new glibc may fail on an older one with a `GLIBC_2.xx not found` error. Build on the oldest system you need to support, or build static binaries.
- **Filling `/var`.** Logs and state grow while `/usr` does not. Monitor free space per mount, not just for `/`.

## Common mistakes

- **Saying "Linux" when you mean a distribution:** you search for the wrong fix and copy commands that do not exist on your system. Name the distribution and version, for example "Ubuntu 24.04" or "Rocky Linux 9".
- **Editing files in `/usr`:** the next package upgrade overwrites your change. Put config in `/etc` and hand-installed software in `/usr/local` or `/opt`.
- **Treating `/tmp` as storage:** many systems clear it at boot or after a set age. Put anything that must survive in `/var/lib/<app>` or a mounted data volume.
- **Assuming `/bin/sh` is bash:** on Debian and Ubuntu it is `dash`, so bash-only syntax in a `#!/bin/sh` script fails. Use `#!/usr/bin/env bash` or `#!/bin/bash` if you need bash features.
- **Running `uname -a` and stopping there:** the kernel version does not tell you the distribution. Read `/etc/os-release` as well.
- **Changing things before looking:** on an unfamiliar server, a "quick fix" can make the incident worse. Survey first with read-only commands.

## In an interview

This topic shows up as warm-up questions in DevOps, SRE and backend interviews: "What happens when you type a command?", "What is the difference between the kernel and a distribution?", "Where would you look for a service's config and logs?", or the classic "What happens when a Linux machine boots?"

A strong answer covers: the kernel as the only code in kernel space, programs reaching it through system calls; a distribution as the kernel plus a chosen user space, package manager, defaults and release policy; PID 1 as systemd and the parent of every service; and the main directories (`/etc`, `/var/log`, `/var/lib`, `/usr`, `/proc`), with a concrete example of each. Interviewers also like candidates who mention checking `/etc/os-release` and `uname -r` before acting.

Likely follow-ups:

- **"Why do containers on an Ubuntu host run an Alpine image fine?"** Containers share the host's kernel. The image only brings user space: libraries, tools and files. As long as the program's system calls exist in the host kernel, it runs.
- **"What is in `/proc`, and is it on disk?"** It is a virtual filesystem the kernel generates on read. It holds one directory per process and system counters such as `/proc/meminfo`. Nothing is stored on disk.
- **"Why is `cd` a builtin?"** A child process cannot change its parent's working directory. To change the shell's directory, the shell itself must run the code.

## Practice

1. A server's `/etc/os-release` contains `ID="ubuntu"` and `ID_LIKE=debian`, and `uname -r` prints `6.8.0-45-generic`. Which command installs a package, which group grants sudo, and where are Nginx site configs by default?

> [!TIP]
> **Answer:** It is a Debian-family system, so use `sudo apt install <package>`. Members of the `sudo` group can use sudo. Nginx site configs go in `/etc/nginx/sites-available/`, enabled by a symlink in `/etc/nginx/sites-enabled/`.

2. You want to install a tool that is not packaged for your distribution, plus a config file for it, and store its data so it survives reboots. Where does each go?

> [!TIP]
> **Answer:** The binary goes in `/usr/local/bin` (or the whole bundle in `/opt/<tool>`), the config in `/etc/<tool>/`, and its data in `/var/lib/<tool>/`. Nothing goes in `/usr/bin`, which belongs to the package manager, or `/tmp`, which may be cleared.

3. A teammate says "the container runs Alpine, so it uses Alpine's kernel". Is that right?

> [!TIP]
> **Answer:** No. A container uses the host's kernel. The Alpine image provides user space only: musl, BusyBox, apk and files. `uname -r` inside the container prints the host's kernel version.

## Recap

- The kernel manages processes, memory, files, devices and the network. Everything else is user space.
- Programs reach the kernel only through system calls, which is where permissions and isolation are enforced.
- A distribution is the kernel plus a chosen user space, package manager, defaults and release policy.
- The Debian family uses `apt` and `.deb`; the Red Hat family uses `dnf` and `.rpm`; both use systemd.
- PID 1 is the init system, almost always systemd, and every process descends from it.
- One tree from `/`: config in `/etc`, changing data in `/var`, packaged programs in `/usr`, kernel views in `/proc` and `/sys`.
- On an unknown server, read `/etc/os-release`, `uname -r` and `ps -p 1` before you change anything.

## Further reading

- [The Linux Kernel documentation](https://docs.kernel.org/): the official documentation, including the admin guide and the `/proc` reference.
- [hier(7)](https://man7.org/linux/man-pages/man7/hier.7.html): the classic description of each top-level directory.
- [file-hierarchy(7)](https://man7.org/linux/man-pages/man7/file-hierarchy.7.html): the systemd view of the hierarchy, including `/run` and the `/usr` merge.
- [os-release(5)](https://man7.org/linux/man-pages/man5/os-release.5.html): the fields in `/etc/os-release` and how scripts should read them.
- [syscalls(2)](https://man7.org/linux/man-pages/man2/syscalls.2.html): the list of Linux system calls and when each appeared.
- [Filesystem Hierarchy Standard 3.0](https://refspecs.linuxfoundation.org/FHS_3.0/fhs/index.html): the standard the hierarchy is based on.
