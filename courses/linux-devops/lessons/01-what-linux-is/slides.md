---
title: "What Linux is"
subtitle: "Module 1: The Linux command line"
---

<!-- layout: title -->
# What Linux is
The kernel, distributions, the shell and where every file lives.

???
In this lesson we build a map of a Linux system. We separate the kernel from the distribution, place the shell in that picture, and walk the filesystem tree. With that map, most "it works on my machine" surprises become quick lookups.

---

<!-- layout: code -->
# A script that worked last week
```text
$ ./deploy.sh
./deploy.sh: line 3: apt-get: command not found
cp: cannot create regular file
  '/etc/nginx/sites-enabled/app': No such file or directory
```

???
Here is the problem. A deploy script written for Ubuntu runs on a Rocky Linux server. The package manager is different and the Nginx config layout is different. Nothing is broken; the script assumed one distribution.

---

<!-- layout: diagram -->
# The layers of a Linux system
```mermaid
flowchart TD
    A["Your app"] --> S["Shell and tools"]
    A --> L["glibc or musl"]
    S --> L
    L --> K["Kernel"]
    I["systemd PID 1"] --> K
    K --> H["Hardware or VM"]
```
Only the kernel runs in kernel space. Everything above it is user space.

???
This is the mental model for the whole lesson. Your app, the shell, the tools and even systemd are ordinary programs. Only the kernel talks to hardware, and every program reaches it through system calls.

---

<!-- layout: compare -->
# Kernel versus distribution
## The kernel
- Schedules processes on CPUs
- Manages memory and devices
- Runs filesystems and the network stack
- Same upstream code everywhere
## The distribution
- Chooses C library and init system
- Ships a package manager
- Sets config layouts and defaults
- Decides releases and support length

???
Strictly speaking, Linux is the kernel. A distribution like Ubuntu or Rocky Linux is the kernel plus a whole user space, chosen and maintained by one project. The deploy script failed because of distribution choices, not the kernel.

---

<!-- layout: section -->
# The kernel
The only door to the hardware is a system call.

???
Let us look at how a program actually gets anything done. It cannot touch the disk or the network directly. It has to ask the kernel.

---

<!-- layout: anim -->
# cat reads a file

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
    { "active": ["cat", "libc"], "edges": [["cat", "libc"]], "caption": "cat asks the C library to open the file." },
    { "active": ["libc", "k"], "edges": [["libc", "k"]], "status": { "k": "openat = 3" }, "caption": "openat enters the kernel and returns descriptor 3." },
    { "active": ["k", "disk"], "edges": [["k", "disk"]], "status": { "k": "read 517 B" }, "caption": "read(3) fetches the bytes." },
    { "active": ["k", "term"], "edges": [["k", "term"]], "status": { "k": "write(1)" }, "caption": "write(1) sends them to the terminal." },
    { "active": ["cat"], "status": { "cat": "exit 0" }, "caption": "cat closes the file and exits 0." }
  ]
}
```

You can watch this with `strace`.

???
First cat calls into the C library. The library makes the openat system call and the kernel hands back file descriptor three. Then read pulls the bytes in, and write on descriptor one sends them to the terminal. Finally cat closes the file and exits with status zero.

---

<!-- layout: bullets -->
# The kernel as files
- `/proc` has one directory per process
- `/proc/meminfo` and `/proc/loadavg` are generated on read
- `/sys` describes devices and kernel settings
- Tools like `ps` and `free` just read these

???
The kernel also exposes its state as files that do not exist on disk. When you read slash proc slash meminfo, the kernel writes the answer at that moment. Many familiar tools are thin wrappers around these files.

---

<!-- layout: section -->
# Distributions
Same kernel, different choices.

???
Now the layer that caused our deploy failure. Distributions differ in packaging, defaults and release cadence.

---

<!-- layout: compare -->
# Debian family versus Red Hat family
## Debian, Ubuntu
- `apt install nginx`
- `.deb` packages
- sudo group is `sudo`
- AppArmor by default
## Fedora, RHEL, Rocky, Alma
- `dnf install nginx`
- `.rpm` packages
- sudo group is `wheel`
- SELinux by default

???
These are the two families you will meet most on servers. The commands differ, but both use systemd, so systemctl and journalctl work the same. Alpine is a third family worth knowing, because it uses musl instead of glibc and appears in many container images.

---

<!-- layout: numbers -->
# How long a release is supported
- **5 years** standard support for Ubuntu LTS
- **About 10 years** for a RHEL major release
- **About 13 months** for each Fedora release
- **0 versions** in a rolling release like Arch

???
Release policy is a real engineering choice. Long-term releases give you fewer surprises and older software. Fast releases give you new features and more change. Always check each project's lifecycle page for exact dates.

---

<!-- layout: diagram -->
# From power-on to your prompt
```mermaid
flowchart LR
    F["Firmware"] --> B["GRUB"]
    B --> K["Kernel + initramfs"]
    K --> S["systemd PID 1"]
    S --> D["sshd"]
    D --> SH["Your shell"]
```
Every process descends from PID 1.

???
The firmware starts the bootloader, which loads the kernel and a small initramfs. The kernel starts exactly one user-space program, systemd, as process ID one. systemd starts sshd, and sshd starts your shell when you log in.

---

<!-- layout: bullets -->
# One tree from the root
- `/etc` holds configuration
- `/var/log` and `/var/lib` hold logs and state
- `/usr` holds packaged programs
- `/home` and `/root` hold home directories
- `/proc`, `/sys`, `/run` are generated or in memory

???
There are no drive letters on Linux. Everything hangs off one tree, and other disks are mounted into it. Learn these five rows and you can find almost anything on a server.

---

<!-- layout: anim -->
# Survey an unknown server

```anim
{
  "type": "terminal",
  "title": "Survey an unknown server",
  "frames": [
    { "lines": ["$ grep -E '^(ID|ID_LIKE)=' /etc/os-release", "ID=\"rocky\"", "ID_LIKE=\"rhel centos fedora\""], "caption": "A Red Hat family system, so use dnf." },
    { "lines": ["$ uname -r", "4.18.0-553.8.1.el8_10.x86_64"], "caption": "The distribution's 4.18 kernel build." },
    { "lines": ["$ ps -p 1 -o pid,comm", "    PID COMMAND", "      1 systemd"], "caption": "systemd is PID 1." },
    { "lines": ["$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/sda3        40G   38G  2.0G  95% /"], "caption": "The disk is 95% full: a lead. (Simplified.)" }
  ]
}
```

Read-only commands first.

???
Start with os-release to learn the family. Then uname for the kernel and ps for the init system. Finally df shows the root disk at ninety-five percent, which is our first hypothesis. Nothing has been changed yet.

---

<!-- layout: statement -->
# Look before you touch
On an unfamiliar server, every first command should be read-only.

???
This habit saves incidents. A quick fix on a machine you do not understand can turn a slow app into an outage. Five read-only commands give you the distribution, kernel, init system and a first lead.

---

<!-- layout: quiz -->
# A container on an Ubuntu host runs an Alpine image. Whose kernel does it use?
- Alpine's kernel, shipped in the image
- The host's kernel (correct)
- A kernel emulated by the container runtime
- No kernel; containers run in user space only

???
Containers share the host kernel. The image only brings user space: libraries, tools and files. That is why uname inside the container shows the host's kernel version.

---

<!-- layout: recap -->
# Recap
- The kernel owns hardware; programs ask through system calls
- A distribution adds user space, packages, defaults and releases
- systemd is PID 1 on nearly every current distribution
- Config in `/etc`, data in `/var`, programs in `/usr`
- Survey with `/etc/os-release`, `uname -r`, `ps -p 1`

???
The kernel does the work, the distribution decides the details, and the shell is just one program. Learn the filesystem tree and the survey commands. Next lesson, we use the shell to move around, manage files and connect commands with pipes.
