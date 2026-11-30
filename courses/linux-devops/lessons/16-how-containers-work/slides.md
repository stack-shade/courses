---
title: "How containers work"
subtitle: "Module 4: Containers"
---

<!-- layout: title -->
# How containers work
A container is a process with blinkers, a budget and a costume.

???
In this lesson we open up a container and find an ordinary Linux process inside. We will look at namespaces, cgroups, image layers and overlayfs, and then compare containers with virtual machines.

---

<!-- layout: numbers -->
# One leak, three apps down
- **8 GiB** server shared by web, worker and database
- **50 MiB/min** memory leak in the worker
- **1 victim** chosen by the OOM killer: often the database

???
Here is the problem. Three apps share one machine with no limits. A leak in the email worker fills memory, and the kernel's OOM killer picks the biggest process, which is often the database. Containers give each app its own limit so the leak only kills the leaker.

---

<!-- layout: diagram -->
# The mental model
```mermaid
flowchart LR
    I["Image layers"] --> FS["Root filesystem"]
    FS --> P["Process"]
    NS["Namespaces: sees"] --> P
    CG["cgroups: uses"] --> P
    P --> K["Shared host kernel"]
```
No second operating system: every container uses the host kernel.

???
Namespaces decide what the process can see. Cgroups decide how much it can use. Image layers decide which files it has. All of it runs on the one shared kernel, which explains both the speed and the weaker isolation.

---

<!-- layout: section -->
# Namespaces
Control what a process can see.

???
First, the blinkers. A namespace gives a process its own copy of one kind of global resource.

---

<!-- layout: bullets -->
# Seven namespaces containers use
- **PID**: own process numbers; first process is PID 1
- **net**: own interfaces, routes and ports
- **mnt**: own mount table and root filesystem
- **UTS** and **IPC**: own hostname and IPC objects
- **user**: container UID 0 can map to an unprivileged host UID
- **cgroup**: own view of the cgroup tree

???
The namespaces manual page lists eight types; the eighth is time, which ordinary containers rarely use. Each process belongs to one namespace of each type, and you can see them under slash proc slash PID slash ns. Docker exec simply joins an existing set with setns.

---

<!-- layout: anim -->
# A PID namespace by hand

```anim
{
  "type": "terminal",
  "title": "unshare a PID namespace",
  "frames": [
    { "lines": ["$ ps -e | wc -l", "214"], "caption": "The host shows about 214 processes." },
    { "lines": ["$ ps -e | wc -l", "214", "$ sudo unshare --pid --fork --mount-proc bash", "# ps -e", "    PID TTY          TIME CMD", "      1 pts/0    00:00:00 bash", "      8 pts/0    00:00:00 ps"], "caption": "Inside, bash is PID 1 and sees two processes (simplified)." },
    { "lines": ["# exit", "$ ps -e | wc -l", "214"], "caption": "Exit, and the namespace is gone." }
  ]
}
```

No Docker needed: namespaces are a kernel feature.

???
On the host, ps sees a couple of hundred processes. We run unshare with a new PID namespace, fork, and a fresh proc mount. Inside, bash is PID 1 and only sees itself and ps. When we exit, the namespace vanishes with its last process.

---

<!-- layout: section -->
# cgroups v2
Control what a process can use.

???
Namespaces do not stop a process from eating all the memory. Control groups do.

---

<!-- layout: code -->
# Docker flags write cgroup files
```bash
docker run -d --name worker --memory 1g \
  --cpus 0.5 --pids-limit 200 nginx:1.30
cid=$(docker inspect -f '{{.Id}}' worker)
d=/sys/fs/cgroup/system.slice/docker-$cid.scope
cat $d/memory.max   # 1073741824
cat $d/cpu.max      # 50000 100000
cat $d/pids.max     # 200
```

???
Cgroups version two is one tree under slash sys slash fs slash cgroup. Each directory is a group, and limits are plain files. Memory max is a hard byte limit, cpu max is quota and period in microseconds, and pids max stops fork bombs. The exact path depends on your host; this one is typical for systemd.

---

<!-- layout: compare -->
# Memory limit versus CPU limit
## memory.max
- Hard ceiling in bytes
- Over it: OOM kill inside the group
- Exit code **137** = 128 + SIGKILL
## cpu.max
- Quota per period, e.g. `50000 100000`
- Over it: throttled until next period
- Never kills; shows as latency

???
These two fail very differently. Run out of memory and a process in the group is killed, so you see exit code one three seven and OOMKilled true. Run out of CPU quota and you are only paused until the next period, which shows up as latency spikes.

---

<!-- layout: section -->
# Images and overlayfs
Control which files a process has.

???
The last piece is the costume: the root filesystem built from image layers. It decides which files the process has, and it is shared between containers.

---

<!-- layout: bullets -->
# What an OCI image is
- **Layers**: tar archives of file changes
- **Config**: entrypoint, env, user, layer order
- **Manifest**: points to config and layers by **digest**
- **Index**: one manifest per platform, e.g. amd64, arm64
- Same digest means same bytes, stored once

???
The OCI image specification defines these parts. Everything is addressed by the SHA-256 hash of its bytes, so two images built on the same base share those layers in the registry and on your disk.

---

<!-- layout: diagram -->
# Overlayfs stacks the layers
```mermaid
flowchart TD
    M["merged: the container's /"] --> UP["upper: writable, per container"]
    UP --> L3["lower: app"]
    L3 --> L2["lower: dependencies"]
    L2 --> L1["lower: base OS"]
```
Lower layers are shared and read-only.

???
Reads search from the top down and return the first match. New files go into the upper directory. The upper directory belongs to one container and is deleted with it, while the lower layers can be shared by hundreds of containers.

---

<!-- layout: anim -->
# Copy-up and whiteouts

```anim
{
  "type": "table",
  "title": "Overlayfs writes and deletes",
  "columns": ["File", "Lower", "Upper", "Merged"],
  "frames": [
    { "rows": [["app.conf", "v1", "-", "v1"], ["big.db", "200 MB", "-", "200 MB"], ["cache", "exists", "-", "exists"]], "caption": "The upper layer starts empty." },
    { "rows": [["app.conf", "v1", "v2", "v2"], ["big.db", "200 MB", "200 MB copy", "200 MB"], ["cache", "exists", "-", "exists"]], "highlight": [[0, 2], [1, 2]], "caption": "Any write copies the whole file up first." },
    { "rows": [["app.conf", "v1", "v2", "v2"], ["big.db", "200 MB", "200 MB copy", "200 MB"], ["cache", "exists", "whiteout", "gone"]], "highlight": [[2, 2], [2, 3]], "caption": "A delete adds a whiteout; the lower file remains." }
  ]
}
```

Writes cost whole files; deletes never shrink an image.

???
First the upper layer is empty. Editing a config file copies it up, and appending one byte to a two hundred megabyte file copies all two hundred megabytes. Deleting a file only adds a whiteout that hides it, so the original still takes space in the image. Databases and logs belong in volumes.

---

<!-- layout: compare -->
# Container versus virtual machine
## Container
- Shares the host kernel
- Starts like a process
- Boundary: namespaces, cgroups, seccomp
## Virtual machine
- Own guest kernel
- Boots a kernel first
- Boundary: hardware virtualization

???
Everything follows from the kernel row. Containers are light and fast because there is no second kernel. They are also a weaker boundary, because a kernel exploit reaches the host. For untrusted code, add a sandboxed runtime or a micro VM per container.

---

<!-- layout: numbers -->
# Worked example: shared layers
- **325 MB** for two apps with private copies
- **195 MB** when the 130 MB base is shared
- **14.5 min** until the leaky worker hits its 1 GiB limit

???
Two Python apps share a one hundred thirty megabyte base, so it is stored once. With a one gigabyte limit, the worker leaking fifty megabytes a minute from three hundred megabytes is killed after about fourteen and a half minutes, and only the worker restarts. These numbers are illustrative.

---

<!-- layout: quiz -->
# A container exits with code 137 and OOMKilled is true. What happened?
- The app crashed with a segfault
- The container hit its `memory.max` and was killed (correct)
- The CPU quota ran out
- Docker stop timed out on a slow shutdown

???
One three seven is one twenty eight plus nine, which is SIGKILL. With OOMKilled true, the kernel killed it because the cgroup hit its memory limit. A CPU quota never kills; it only throttles.

---

<!-- layout: recap -->
# Recap
- A container is a host process on the **shared kernel**
- **Namespaces** control what it sees
- **cgroups v2** files control what it uses
- Images are digest-addressed **layers** plus a config
- **Overlayfs**: copy-up on write, whiteouts on delete
- Need a stronger boundary? Add a **sandbox or VM**

???
That is what a container really is. Next lesson we write Dockerfiles that produce small, cache-friendly images that run as a non-root user.
