---
title: "How containers work"
slug: "16-how-containers-work"
number: 16
module: "containers"
summary: "A container is an ordinary Linux process that namespaces, cgroups and a layered filesystem make look like its own machine."
objectives:
  - "Explain how the seven common namespaces and cgroups v2 isolate and limit a process"
  - "Explain OCI images, layers and how overlayfs builds a container filesystem"
  - "Compare containers with virtual machines and choose between them"
prerequisites: ["05-processes-and-signals", "08-filesystems-disks-and-storage"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "namespaces(7), Linux manual page"
    url: "https://man7.org/linux/man-pages/man7/namespaces.7.html"
  - title: "cgroups(7), Linux manual page"
    url: "https://man7.org/linux/man-pages/man7/cgroups.7.html"
  - title: "Control Group v2 (Linux kernel documentation)"
    url: "https://docs.kernel.org/admin-guide/cgroup-v2.html"
  - title: "Overlay filesystem (Linux kernel documentation)"
    url: "https://docs.kernel.org/filesystems/overlayfs.html"
  - title: "Open Container Initiative specifications"
    url: "https://opencontainers.org/"
  - title: "Docker docs: Storage drivers"
    url: "https://docs.docker.com/engine/storage/drivers/"
---

## Why this matters

You run three apps on one 8 GiB server: a web app, a background worker and a PostgreSQL database. One Friday the worker starts leaking memory. It grows by about 50 MiB a minute. Two hours later it holds 6 GiB, the machine runs out of memory, and the kernel's out-of-memory (OOM) killer picks a victim. It picks the process with the highest badness score, which is often the big database, not the leaky worker. Your site goes down because of a bug in a job that sends emails.

The same week, a teammate upgrades the system Python for the web app, and the worker breaks because it needed the older version. Two apps, one filesystem, one set of libraries.

Containers fix both problems with plain kernel features. Each app gets its own view of the filesystem, so library versions stop colliding. Each app gets a memory limit, so the worker is killed at, say, 1 GiB, and the database never notices. Nothing here is magic: a container is a normal Linux process with some extra settings. Once you see those settings, container behaviour that looks strange (exit code 137, files that vanish, "permission denied" as root) becomes easy to explain.

## Mental model

Think of a container as a process wearing three things:

1. **Blinkers** (namespaces) that control what it can *see*: which processes, which network interfaces, which mounts, which hostname.
2. **A budget** (cgroups) that controls how much it can *use*: memory, CPU time, number of processes, disk I/O.
3. **A costume** (a root filesystem built from image layers) that controls what files it *has*.

```mermaid
flowchart LR
    I["Image layers (read-only)"] --> FS["Root filesystem (overlayfs)"]
    FS --> P["Process"]
    NS["Namespaces: what it sees"] --> P
    CG["cgroups: what it may use"] --> P
    P --> K["Shared host kernel"]
```

Notice the last box. Every container on the host talks to the same kernel through the same system calls. There is no second operating system inside. That single fact explains why containers start in milliseconds, why they are light, and why their isolation is weaker than a virtual machine's.

A **container runtime** is the program that puts these three things on a process. The Open Container Initiative (OCI) runtime specification describes the settings in a `config.json` file, and a low-level runtime such as runc reads that file, creates the namespaces and cgroup, switches the root filesystem, drops privileges and starts your program. Higher-level tools such as Docker, containerd or Podman pull images, prepare that bundle and call the low-level runtime for you.

## Namespaces: what a process can see

A **namespace** wraps one kind of global system resource so that processes inside it see their own copy. The `namespaces(7)` manual page lists eight types. Containers routinely use seven of them.

| Namespace | Isolates | What the container sees |
|---|---|---|
| PID | Process IDs | Its first process is PID 1; it cannot see host processes |
| Network (net) | Interfaces, routes, ports, firewall rules | Its own `eth0`, its own `localhost`, its own port 80 |
| Mount (mnt) | The mount table | Its own `/`, built from the image |
| UTS | Hostname and NIS domain name | Its own hostname, often the container ID |
| IPC | System V IPC and POSIX message queues | Shared memory segments only from its own group |
| User | User and group IDs, capabilities | UID 0 inside can map to an unprivileged UID outside |
| Cgroup | The view of the cgroup tree | Its own cgroup appears as the root |

The eighth type, the **time** namespace (added in Linux 5.6), lets a group of processes see different boot-time and monotonic clocks. Ordinary containers rarely use it; it exists mainly for checkpoint and restore.

Every process belongs to exactly one namespace of each type. You can see them as files under `/proc/<pid>/ns/`:

```bash
ls -l /proc/self/ns
# simplified output
# cgroup -> 'cgroup:[4026531835]'
# ipc    -> 'ipc:[4026531839]'
# mnt    -> 'mnt:[4026531841]'
# net    -> 'net:[4026531840]'
# pid    -> 'pid:[4026531836]'
# user   -> 'user:[4026531837]'
# uts    -> 'uts:[4026531838]'
```

Two processes in the same namespace show the same number. Three system calls do the work: `clone()` creates a process in new namespaces, `unshare()` moves the calling process into new ones, and `setns()` joins an existing one. `docker exec` is essentially `setns()` into a running container's namespaces followed by starting a new process.

### A PID namespace by hand

You do not need Docker to make a namespace. The `unshare` command from util-linux does it directly.

```anim
{
  "type": "terminal",
  "title": "A new PID namespace with unshare",
  "frames": [
    { "lines": ["$ ps -e | wc -l", "214"], "caption": "On the host, ps sees about 214 processes." },
    { "lines": ["$ ps -e | wc -l", "214", "$ sudo unshare --pid --fork --mount-proc bash"], "caption": "Start bash in a new PID namespace with its own /proc." },
    { "lines": ["$ ps -e | wc -l", "214", "$ sudo unshare --pid --fork --mount-proc bash", "# ps -e", "    PID TTY          TIME CMD", "      1 pts/0    00:00:00 bash", "      8 pts/0    00:00:00 ps"], "caption": "Inside, bash is PID 1 and only two processes are visible (output simplified)." },
    { "lines": ["# echo $$", "1", "# exit", "$ ps -e | wc -l", "214"], "caption": "Exit and the host view is unchanged; the namespace disappears with its last process." }
  ]
}
```

Notice two flags. `--fork` is needed because the caller of `unshare()` stays in its old PID namespace; only its children enter the new one. `--mount-proc` mounts a fresh `/proc`, because `ps` reads `/proc`, and the old one still shows host processes. That second detail shows why namespaces are combined: a PID namespace without a mount namespace leaks information through `/proc`.

Being PID 1 has a consequence you met in the processes lesson. PID 1 in a namespace does not get default signal handlers. If your app is PID 1 and does not install a `SIGTERM` handler, `docker stop` sends `SIGTERM`, nothing happens, and after a grace period (10 seconds by default in Docker) the runtime sends `SIGKILL`. That is why small init programs such as tini exist, and why `docker run --init` is an option.

### The user namespace and "root" in a container

Without a user namespace, root inside a container is UID 0 on the host, restricted only by dropped capabilities, seccomp filters and the other namespaces. With a user namespace, the runtime writes a mapping to `/proc/<pid>/uid_map`, for example "inside UID 0 is outside UID 100000, for 65,536 IDs". The process has full capabilities *inside* its namespace, but on the host it is an ordinary user. Rootless container setups in Podman and Docker rely on this. Docker's default rootful mode does not enable user namespace remapping unless you configure it, which is one reason the next lesson tells you to run as a non-root user.

## cgroups v2: what a process can use

Namespaces limit what a process sees. They do not stop it from using all the memory or all the CPU. That is the job of **control groups (cgroups)**: a kernel feature that groups processes and applies resource limits and accounting to the group.

Modern distributions use **cgroups v2**, which has a single unified hierarchy mounted at `/sys/fs/cgroup`. Each directory is a cgroup. You move a process into it by writing its PID to the `cgroup.procs` file, and you set limits by writing to controller files in that directory. A parent enables controllers for its children through `cgroup.subtree_control`.

```mermaid
flowchart TD
    R["/sys/fs/cgroup (root)"] --> S["system.slice"]
    R --> U["user.slice"]
    S --> D1["docker-a1b2.scope (web)"]
    S --> D2["docker-c3d4.scope (worker)"]
    D2 --> F1["memory.max = 1G"]
    D2 --> F2["cpu.max = 50000 100000"]
    D2 --> F3["pids.max = 200"]
```

Notice that limits live on directories, not processes. Every process in the worker's cgroup, including any it forks, shares one budget. The exact path depends on your init system and runtime settings; on a systemd host with Docker's systemd cgroup driver it is usually under `system.slice` as shown.

The controller files you will meet most:

- **`memory.max`**: a hard limit in bytes. When the group cannot reclaim memory below it, the kernel runs the OOM killer inside that group only. `memory.events` counts these `oom_kill` events.
- **`memory.high`**: a soft limit. Above it, the kernel throttles the group and reclaims memory aggressively, but does not kill.
- **`memory.current`**: current usage, including page cache charged to the group.
- **`cpu.max`**: two numbers, quota and period, in microseconds. `50000 100000` means 50 ms of CPU time per 100 ms period, which is half of one CPU. `max 100000` means no limit.
- **`cpu.weight`**: a relative share from 1 to 10,000, default 100, used only when CPUs are contended.
- **`pids.max`**: the most processes and threads the group may hold. It stops a fork bomb.
- **`io.max`**: per-device read and write limits in bytes or operations per second.

Docker's flags map straight onto these files. `docker run --memory 1g` writes `1073741824` to `memory.max`. `--cpus 0.5` writes `50000 100000` to `cpu.max`. `--pids-limit 200` writes `pids.max`. You can check it yourself:

```bash
docker run -d --name worker --memory 1g --cpus 0.5 --pids-limit 200 nginx:1.30
cid=$(docker inspect -f '{{.Id}}' worker)
cat /sys/fs/cgroup/system.slice/docker-$cid.scope/memory.max   # 1073741824
cat /sys/fs/cgroup/system.slice/docker-$cid.scope/cpu.max      # 50000 100000
```

When a container is OOM killed, the main process receives `SIGKILL`, and Docker reports exit code 137, which is 128 + 9. `docker inspect -f '{{.State.OOMKilled}}' worker` prints `true`. A CPU limit never kills anything: the group is simply throttled when it uses its quota, which shows up as higher latency and as growing `nr_throttled` counts in `cpu.stat`.

> [!WARNING]
> A process inside a container still sees the host's total memory and CPU count in `/proc/meminfo` and `nproc` unless the runtime or a tool like LXCFS changes that. Runtimes that size heaps or thread pools from those numbers, such as older JVMs, can plan for 64 GiB inside a 1 GiB limit and get OOM killed. Configure them from the cgroup limit or explicitly.

## Images, layers and overlayfs

A container needs a root filesystem. Copying a full Linux userland for every container would be slow and wasteful, so images are built from **layers** that are shared and never modified.

### What an OCI image is

The OCI image specification defines an image as a few content-addressed pieces:

- **Layers**: tar archives (usually gzip-compressed) that each hold a set of file changes: added files, changed files and deletion markers.
- **A config**: a JSON document with the default command, entrypoint, environment, working directory, user, and the ordered list of layer digests that form the root filesystem.
- **A manifest**: a JSON document that points to the config and the layers by **digest**, a hash such as `sha256:3f5a...` of the exact bytes.
- **An image index** (optional): a list of manifests, one per platform, such as `linux/amd64` and `linux/arm64`.

Because everything is referenced by the hash of its content, two images that start `FROM` the same base share those layer files byte for byte. A registry stores each layer once, and your host downloads and stores it once. Lesson 20 uses the same digests to pin and sign images.

### Stacking layers with overlayfs

On the host, Docker's default storage driver, `overlay2`, unpacks each layer into its own directory and combines them with the kernel's **overlay filesystem**. Overlayfs merges several read-only "lower" directories and one writable "upper" directory into a single view.

```mermaid
flowchart TD
    M["merged: what the container sees as /"] --> UP["upperdir: writable, per container"]
    UP --> L3["lower: app layer"]
    L3 --> L2["lower: dependencies layer"]
    L2 --> L1["lower: base OS layer"]
```

Notice that the upper directory belongs to one container, while the lower directories can be shared by hundreds. The rules are simple:

- **Read**: the kernel looks from top to bottom and returns the first match.
- **Write to a new file**: it is created in the upper directory.
- **Write to an existing lower file**: the kernel first copies the *whole* file up into the upper directory (**copy-up**), then modifies the copy.
- **Delete a lower file**: the kernel creates a **whiteout** in the upper directory that hides it. The lower file still exists and still takes space in the image.

```anim
{
  "type": "table",
  "title": "Overlayfs lookups, copy-up and whiteouts",
  "columns": ["File", "Lower layers", "Upper (container)", "Merged view"],
  "frames": [
    { "rows": [["/etc/app.conf", "v1", "-", "v1"], ["/data/big.db", "200 MB", "-", "200 MB"], ["/tmp/cache", "exists", "-", "exists"]], "caption": "At start the upper layer is empty; every read comes from the lower layers." },
    { "rows": [["/etc/app.conf", "v1", "v2", "v2"], ["/data/big.db", "200 MB", "-", "200 MB"], ["/tmp/cache", "exists", "-", "exists"]], "highlight": [[0, 2], [0, 3]], "caption": "Editing app.conf copies it up; the merged view shows the new copy." },
    { "rows": [["/etc/app.conf", "v1", "v2", "v2"], ["/data/big.db", "200 MB", "200 MB copy", "200 MB"], ["/tmp/cache", "exists", "-", "exists"]], "highlight": [[1, 2]], "caption": "Appending one byte to big.db copies all 200 MB up first." },
    { "rows": [["/etc/app.conf", "v1", "v2", "v2"], ["/data/big.db", "200 MB", "200 MB copy", "200 MB"], ["/tmp/cache", "exists", "whiteout", "gone"]], "highlight": [[2, 2], [2, 3]], "caption": "Deleting cache adds a whiteout; the lower file still uses space." }
  ]
}
```

Notice the second and third rows. Copy-up is per file, so a tiny write to a big file costs a big copy, and deleting a file never shrinks the image. Both facts shape how you write Dockerfiles and where you keep data. Databases and logs belong in volumes, which bypass overlayfs entirely (lesson 18).

When the container is removed, its upper directory is deleted. That is why data written inside a container without a volume disappears with `docker rm`.

### From image to running process

```mermaid
sequenceDiagram
    participant CLI as docker CLI
    participant D as dockerd and containerd
    participant R as runc
    participant K as Kernel
    CLI->>D: run image
    D->>D: pull missing layers by digest
    D->>K: mount overlay (lower layers + new upper)
    D->>R: bundle with config.json
    R->>K: create namespaces and cgroup
    R->>K: pivot_root into merged dir, drop capabilities
    R->>K: exec the entrypoint
```

Notice that the runtime's job ends at `exec`. After that, your app is a normal process the kernel schedules like any other; `ps` on the host shows it with a host PID.

## Containers versus virtual machines

A **virtual machine (VM)** runs a full guest kernel on virtual hardware provided by a hypervisor. A container shares the host kernel. Everything else follows from that.

| Property | Container | Virtual machine |
|---|---|---|
| Kernel | Shared with the host | Its own guest kernel |
| Start time | A process start, usually well under a second | A kernel boot, usually seconds |
| Overhead | Close to a normal process | Guest OS memory plus hypervisor cost |
| Isolation boundary | Kernel namespaces, cgroups, seccomp, capabilities | Hardware virtualization |
| Runs a different OS kernel | No (a Linux container needs a Linux kernel) | Yes |
| Kernel bug impact | A kernel exploit can reach the host and all containers | Usually contained to the guest |

The start-time and overhead rows describe typical cases, not guarantees. The important row is the isolation boundary. The Linux kernel exposes hundreds of system calls, and a container can reach the parts its seccomp profile allows. A VM's guest reaches the host only through a much smaller virtual hardware interface. For code you trust, containers are a good boundary. For running untrusted code from strangers, teams add a stronger layer: a sandboxed runtime such as gVisor, or a lightweight VM per container such as Kata Containers or Firecracker.

Note also that Docker Desktop on macOS and Windows runs a small Linux VM, and your containers run inside it. That is why bind-mounted files can be slower there than on a Linux host.

## Worked example

You are moving the three apps from the opening onto one 8 GiB host as containers. Assumptions (illustrative): the web app and the worker share a Python base image whose layers total 130 MB, the web app adds 40 MB of code and packages, the worker adds 25 MB, and PostgreSQL uses its own 150 MB image.

**Step 1: disk use for images.** If each container had a private copy of everything, the Python apps would use (130 + 40) + (130 + 25) = 325 MB. With shared layers the base is stored once: 130 + 40 + 25 = 195 MB. Now run 4 web replicas. Without sharing that would be 4 × 170 + 155 = 835 MB. With sharing it is still 195 MB of image data plus a small upper directory per container. The database adds its 150 MB once.

**Step 2: set memory budgets.** Leave about 1 GiB for the host OS and Docker itself, which leaves 7 GiB.

- PostgreSQL: `--memory 3g`. Its buffers and page cache need room.
- Web app: 4 replicas × `--memory 512m` = 2 GiB.
- Worker: `--memory 1g`, with `--memory-reservation 768m` as a soft target.
- Total limits: 3 + 2 + 1 = 6 GiB, leaving 1 GiB of slack inside the 7 GiB.

**Step 3: replay the leak.** The worker grows at 50 MiB a minute from about 300 MiB. It reaches the 1 GiB `memory.max` after (1,024 − 300) / 50 ≈ 14.5 minutes. The kernel kills a process *inside the worker's cgroup*. The worker exits with code 137, `OOMKilled` is `true`, and a restart policy (lesson 19) brings it back. PostgreSQL and the web replicas keep running because their cgroups are untouched.

**Step 4: set CPU so one app cannot starve another.** The host has 4 CPUs. Give each web replica `--cpus 0.5` (2 CPUs total), the worker `--cpus 1`, and leave PostgreSQL without a hard quota but with a higher `cpu.weight` so it wins when CPUs are busy. A hard quota on the database would add latency during bursts even when the CPUs are idle.

**Step 5: avoid copy-up surprises.** The worker writes a SQLite cache file that grows to 300 MB. Inside the container's writable layer, every write lands in the upper directory on the host's root disk, and the file vanishes on `docker rm`. Put `/var/lib/worker` on a named volume instead. Likewise, PostgreSQL's data directory goes on a volume, not in the overlay.

**Step 6: verify.** For each container, read `memory.max`, `cpu.max` and `pids.max` from its cgroup directory and compare them with your plan. Then load-test the worker until it is killed and confirm with `docker inspect` that only it restarted.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Plain processes on the host | Simplest; no extra tooling | Library conflicts; no resource isolation | One app per server, or a tiny tool |
| Containers (rootful) | Fast start, shared layers, per-app limits | Shared kernel; root in the container is root on the host unless remapped | Trusted apps from your own team |
| Rootless containers or user namespaces | Container root is unprivileged on the host | Some networking and storage features are limited | Developer machines and multi-user hosts |
| Sandboxed runtime or microVM per container | Much stronger isolation | More overhead and some compatibility gaps | Untrusted or multi-tenant code |
| Full virtual machines | Separate kernels; different OSes | Slower start, more memory per workload | Strong tenant boundaries or non-Linux workloads |

Failure modes to plan for:

- **OOM kills that look like crashes.** Exit code 137 with `OOMKilled: true` means the cgroup limit was hit, not a bug in signal handling. Check `memory.events` and raise the limit or fix the leak.
- **CPU throttling.** A tight `cpu.max` causes latency spikes even when the host is idle. Watch `nr_throttled` in `cpu.stat`.
- **Disk filling from writable layers.** Logs or caches written inside the container grow the upper directory on the host's root disk until it is full.
- **Kernel feature mismatch.** An image that expects a newer kernel feature fails on an older host, because the kernel is not part of the image.

## Common mistakes

- **Thinking a container is a small VM:** it shares the host kernel, so a kernel exploit is a host exploit. Treat containers as a process boundary and add a sandbox or VM for untrusted code.
- **Running without memory limits:** one leaking container can still trigger the host OOM killer and take down neighbours. Set `--memory` on every long-running container.
- **Writing data into the container filesystem:** it is lost on `docker rm` and pays copy-up costs. Use volumes for anything you want to keep.
- **Deleting files in a later layer to save space:** a whiteout hides the file but the earlier layer still ships it. Remove files in the same step that created them, or use a multi-stage build (lesson 17).
- **Ignoring PID 1 signal handling:** an app that ignores `SIGTERM` as PID 1 gets killed after the grace period, losing in-flight work. Handle `SIGTERM` or run with `--init`.
- **Sizing runtimes from host totals:** a process that reads host memory or CPU count overcommits inside a limit. Configure heap and worker counts from the container limit.

## In an interview

This comes up as "What is a container, really?" or "How is Docker different from a VM?" A strong answer says a container is a Linux process with namespaces for isolation of what it sees, cgroups for limits on what it uses, and a layered root filesystem from an image, all running on the host's kernel. It names a few namespaces with what they isolate, explains `memory.max` and the OOM kill, and describes overlayfs layers, copy-up and whiteouts.

Likely follow-ups:

- **"Why is a container's exit code 137?"** The process got `SIGKILL` (128 + 9), most often from the OOM killer when the cgroup hit `memory.max`. Check `OOMKilled` in `docker inspect`.
- **"Can you run a Windows or a different-kernel app in a Linux container?"** No. Containers share the host kernel. Docker Desktop on other OSes runs a Linux VM under the hood.
- **"Is root inside a container dangerous?"** Without a user namespace it is UID 0 on the host with fewer capabilities. A breakout or a bad mount gives host root. Run as non-root and consider rootless mode.

## Practice

1. A container started with `--cpus 1.5` is busy. What does its `cpu.max` file contain, and how much CPU time can it use in one second?

> [!TIP]
> **Answer:** `150000 100000`: 150 ms of CPU time per 100 ms period. Over one second that is 10 periods × 150 ms = 1.5 seconds of CPU time, spread across at least two CPUs.

2. An image has three layers. Layer 1 adds a 400 MB data file, layer 2 deletes it, layer 3 adds 20 MB of code. How large is the image to download, and what does a container see?

> [!TIP]
> **Answer:** About 420 MB plus the base, because layer 1 still ships the file and layer 2 only adds a whiteout. The container does not see the data file. To avoid the cost, never add it, or add and delete it in the same layer, or build in a separate stage.

3. Your container runs fine with `docker run`, but `ps aux` inside it shows only two processes while the host shows hundreds. Which namespaces explain this, and why do you need both?

> [!TIP]
> **Answer:** The PID namespace gives the container its own process numbering, and the mount namespace with a fresh `/proc` makes `ps` read that namespace's process list. A PID namespace with the host's `/proc` would still show host processes.

## Recap

- A container is a normal Linux process with namespaces, cgroups and its own root filesystem, running on the shared host kernel.
- Namespaces (PID, net, mnt, UTS, IPC, user, cgroup, plus time) control what a process can see.
- cgroups v2 is one hierarchy under `/sys/fs/cgroup`; files such as `memory.max`, `cpu.max` and `pids.max` control what a group can use.
- Hitting `memory.max` triggers an OOM kill inside that group only; Docker reports exit code 137.
- An OCI image is a manifest pointing by digest to a config and a stack of tar layers.
- Overlayfs merges read-only lower layers with a writable upper layer; writes copy whole files up, and deletes leave whiteouts.
- VMs isolate with a separate kernel; containers isolate with kernel features, so add a sandbox or VM for untrusted code.

## Further reading

- [namespaces(7)](https://man7.org/linux/man-pages/man7/namespaces.7.html): the list of namespace types, the `/proc/<pid>/ns` files and the system calls that manage them.
- [cgroups(7)](https://man7.org/linux/man-pages/man7/cgroups.7.html): how cgroups v1 and v2 differ, and how processes are placed in groups.
- [Control Group v2](https://docs.kernel.org/admin-guide/cgroup-v2.html): the kernel's reference for `memory.max`, `cpu.max`, `pids.max` and the other interface files.
- [Overlay filesystem](https://docs.kernel.org/filesystems/overlayfs.html): lower and upper directories, copy-up and whiteouts from the kernel documentation.
- [Open Container Initiative](https://opencontainers.org/): the image, runtime and distribution specifications that Docker, containerd and Podman follow.
- [Docker docs: Storage drivers](https://docs.docker.com/engine/storage/drivers/): how Docker stacks image layers and the container's writable layer.
