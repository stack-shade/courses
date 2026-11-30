---
title: "Memory, CPU and performance"
slug: "09-memory-cpu-and-performance"
number: 9
module: "linux-internals"
summary: "What load average really counts on Linux, how CPU time splits, how virtual memory, the page cache and swap work, how to read free, and when the OOM killer strikes."
objectives:
  - "Read load average and CPU usage correctly, including uninterruptible sleep"
  - "Explain virtual memory, the page cache, swap and the columns of free"
  - "Find what is slowing a machine down, and why the OOM killer chose its victim"
prerequisites: ["05-processes-and-signals", "08-filesystems-disks-and-storage"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "proc_loadavg(5) (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/proc_loadavg.5.html"
  - title: "free(1) (man7.org)"
    url: "https://man7.org/linux/man-pages/man1/free.1.html"
  - title: "The /proc filesystem: oom_score_adj and meminfo (kernel.org)"
    url: "https://docs.kernel.org/filesystems/proc.html"
  - title: "Memory management concepts overview (kernel.org)"
    url: "https://docs.kernel.org/admin-guide/mm/concepts.html"
  - title: "PSI: Pressure Stall Information (kernel.org)"
    url: "https://docs.kernel.org/accounting/psi.html"
  - title: "Documentation for /proc/sys/vm (kernel.org)"
    url: "https://docs.kernel.org/admin-guide/sysctl/vm.html"
  - title: "Linux Load Averages: Solving the Mystery (Brendan Gregg)"
    url: "https://www.brendangregg.com/blog/2017-08-08/linux-load-averages.html"
---

## Why this matters

A web server with 4 vCPUs pages the on-call engineer: load average 12.3. The dashboard says CPU is only 8% busy. Someone decides the machine needs more CPUs and resizes it to 8 vCPUs. The load average stays at 12, and pages stay slow. (An illustrative scenario built from a very common pattern.)

The next morning, someone runs `free -h` on the database server, sees "free: 210Mi" out of 16 GiB, and restarts the database "to free memory". The restart makes things slower for an hour.

A week later the database process vanishes at 04:12. No crash log, no error from the app, just a gap. The kernel's **OOM killer** chose it.

All three come from reading the numbers the wrong way:

- On Linux, load average counts tasks waiting for disk I/O as well as tasks wanting CPU. A load of 12 with idle CPUs means something is stuck on I/O. More CPUs do not help.
- "Free" memory on Linux is supposed to be low. Unused RAM holds the **page cache**. The number that matters is **available**.
- When memory truly runs out, the kernel kills a process by a score. If you do not set that score, it usually picks your biggest process, which is often the database.

## Mental model

Think of the machine as a set of resources, each with a queue in front of it: CPUs, disks, memory. A task is either using a resource, waiting in a queue for one, or sleeping because it has nothing to do.

```mermaid
flowchart LR
    T["Task"] --> R["R: running or runnable"]
    T --> S["S: sleeping, waiting for an event"]
    T --> D["D: uninterruptible, usually disk I/O"]
    R --> L["Counted in load average"]
    D --> L
    S --> X["Not counted"]
```

Notice that load average on Linux counts two states, not one. A task waiting for the CPU and a task waiting for a disk read both add 1. Performance work is finding which queue is long, and why. The rest of this lesson gives you the instruments for each queue.

## Load average and CPU time

### What the three numbers are

`uptime`, `top` and `/proc/loadavg` all show the same three numbers:

```text
$ cat /proc/loadavg
2.37 4.22 3.53 2/7728 109958
```

The first three are the load averages over 1, 5 and 15 minutes. The fourth is the number of currently runnable scheduling entities (processes and threads) over the total that exist. The fifth is the most recently created PID. (Real output from a 64-CPU server.)

The kernel updates the averages every 5 seconds. Each update counts the tasks in state R (running or waiting for a CPU) plus state D (uninterruptible sleep), and blends that count into each average with an exponential decay. The "1-minute" average is not the mean of the last minute. It is a damped value in which the last minute has about 63% of the weight.

Linux has counted D-state tasks since 1993, when a kernel patch argued that load should reflect demand for the whole system, not only CPU. Other Unix systems count only runnable tasks, which is why advice written for them misleads on Linux.

```anim
{
  "type": "bars",
  "title": "Load average during and after a burst of 8 busy tasks",
  "unit": "load",
  "max": 8,
  "frames": [
    { "bars": [{ "label": "1 min", "value": 0 }, { "label": "5 min", "value": 0 }, { "label": "15 min", "value": 0 }], "caption": "An idle machine: all three averages are 0." },
    { "bars": [{ "label": "1 min", "value": 5.06 }, { "label": "5 min", "value": 1.45 }, { "label": "15 min", "value": 0.52 }], "caption": "After 60 s with 8 tasks runnable, the 1-minute value is only 5.06." },
    { "bars": [{ "label": "1 min", "value": 7.95 }, { "label": "5 min", "value": 5.06 }, { "label": "15 min", "value": 2.27 }], "caption": "After 5 minutes, the 1-minute value is near 8; the 15-minute lags far behind." },
    { "bars": [{ "label": "1 min", "value": 2.92 }, { "label": "5 min", "value": 4.14 }, { "label": "15 min", "value": 2.12 }], "highlight": ["1 min"], "caption": "60 s after the burst ends, the 1-minute value has fallen below the 5-minute one." }
  ]
}
```

Notice the order of the three numbers. When the 1-minute value is above the 15-minute one, load is rising; when it is below, load is falling. The values are computed from the continuous form of the kernel's formula, with an update every 5 s.

### What "high" means

Compare load with the number of CPUs (`nproc`). On a 4-CPU machine, a load of 4 with only R-state tasks means every CPU is busy and nobody waits. A load of 12 means about 8 tasks are waiting, for CPU or for disk. To tell which, look at CPU time and task states.

### Where CPU time goes

`top`, `vmstat` and `mpstat` split CPU time into the same categories:

| Field | Meaning | High value suggests |
|---|---|---|
| `us` | user code | your application is computing |
| `sy` | kernel code | many system calls, context switches, or network work |
| `ni` | user code at a lowered priority (positive nice) | batch jobs |
| `id` | idle | spare CPU |
| `wa` | idle while some I/O was outstanding | tasks waiting on storage |
| `hi` / `si` | hardware and software interrupts | heavy network or device traffic |
| `st` | steal: time the hypervisor gave to another VM | a noisy neighbour or an undersized cloud instance |

`wa` (iowait) is a kind of idle time. It says the CPU had nothing to run *and* I/O was pending. It does not measure how busy the disk is. Use `iostat -x 1` from the `sysstat` package (`sudo apt install sysstat` or `sudo dnf install sysstat`) for per-device utilisation and latency.

### Pressure stall information

Load average mixes CPU and I/O into one number. **PSI** (pressure stall information) separates them. Kernels from 4.20 expose `/proc/pressure/cpu`, `/proc/pressure/memory` and `/proc/pressure/io`:

```text
$ cat /proc/pressure/io
some avg10=38.12 avg60=35.40 avg300=21.07 total=918273645
full avg10=29.55 avg60=27.18 avg300=15.66 total=702183374
```

(Illustrative values.) `some` is the percentage of time in which at least one task was stalled on that resource; `full` is the percentage in which all non-idle tasks were stalled at once. Here, for 29.55% of the last 10 seconds, no task could make progress because of I/O. Some distribution kernels build PSI in but leave it off; RHEL 8, for example, needs `psi=1` on the kernel command line.

## Virtual memory and the page cache

### Every process has its own address space

Each process sees a private **virtual address space**. The kernel maps it, in pages of 4 KiB on x86-64, to physical RAM only when the process touches a page. Two numbers in `ps` and `top` follow from this:

- **VSZ** (virtual size): everything mapped, including memory reserved but never touched. Often huge and mostly meaningless.
- **RSS** (resident set size): pages actually in RAM now. Shared library pages are counted in the RSS of every process that maps them, so adding RSS across processes overcounts. `/proc/<pid>/smaps_rollup` reports **PSS** (proportional set size), which divides shared pages among their users.

Because pages are mapped lazily, `malloc` of 10 GiB usually succeeds on a 4 GiB machine. The kernel **overcommits**: it promises memory it does not have, betting most of it will never be touched. The policy is `vm.overcommit_memory`: 0 is the default heuristic, 1 always says yes, and 2 refuses allocations beyond a commit limit.

### The page cache

When a process reads a file, the kernel keeps the data in RAM in the **page cache**. The next read of the same data comes from RAM instead of disk. Writes go into the cache first, as **dirty** pages, and the kernel writes them back to disk a little later.

The kernel uses all otherwise-unused RAM for this cache, because empty RAM does nothing. When a process needs memory, clean cache pages are dropped instantly, since a copy is already on disk. So a server where "free" is near zero and the cache is large is healthy. A server where the cache has been squeezed to almost nothing is not: every file read now goes to disk.

```mermaid
flowchart TD
    RAM["Physical RAM"] --> A["Anonymous pages: heap and stacks"]
    RAM --> C["Page cache: file data"]
    RAM --> K["Kernel: slab, page tables"]
    RAM --> F["Free: truly unused"]
    C --> CL["Clean: drop at once"]
    C --> DI["Dirty: write back first"]
    A --> SW["Can only be freed by swapping out"]
```

Notice which memory is cheap to reclaim and which is not. Clean cache is free to drop; dirty cache costs a disk write; anonymous memory has no copy on disk, so the only way to free it is to write it to swap or kill its owner.

### Reading free

`free` reads `/proc/meminfo` and prints six columns. Here is an illustrative 16 GiB server, shown in the format of procps-ng 3.x (the version on RHEL 8 and 9):

```text
$ free -m
               total        used        free      shared  buff/cache   available
Mem:           15843        3800         612         311       11431       11633
Swap:           4095          12        4083
```

| Column | Source in /proc/meminfo | Meaning |
|---|---|---|
| total | MemTotal | RAM the kernel can use |
| used | see below | memory in use by processes and the kernel |
| free | MemFree | truly unused pages |
| shared | Shmem | mostly tmpfs and shared memory segments |
| buff/cache | Buffers + Cached + SReclaimable | page cache and reclaimable kernel caches |
| available | MemAvailable | the kernel's estimate of memory available for new work without swapping |

The `used` column changed meaning. In procps-ng before 4.0.1, it is `total - free - buff/cache`, so here 15843 − 612 − 11431 = 3800 MiB, and the first four columns add up. From 4.0.1 (for example Debian 12 and Ubuntu 24.04), it is `total - available`, which would print 4210 here, and the columns no longer sum to the total. Either way, **read `available`**: 11.6 GiB of this 16 GiB machine can be handed to applications. The 612 MiB "free" is not a problem.

## Swap and the OOM killer

### Swap

**Swap** is disk space for anonymous pages. When RAM is short, the kernel can write rarely used heap pages to swap and reuse the RAM, for example as page cache. `vm.swappiness` (default 60) tunes how readily the kernel swaps anonymous memory compared with dropping file cache.

A little swap use is fine. Constant swapping is not. In `vmstat 1`, the `si` and `so` columns show pages swapped in and out per second; steady non-zero values on both mean the working set does not fit in RAM. The system **thrashes**: tasks spend their time waiting for pages, often in D state, and load average climbs while CPUs sit idle.

### The OOM killer

When the kernel cannot satisfy an allocation even after dropping cache and swapping, it runs the **OOM killer** (out of memory).

```mermaid
flowchart TD
    N["Process touches a new page"] --> Q{"Free page?"}
    Q -->|yes| OK["Map it, continue"]
    Q -->|no| RC["Reclaim: drop clean cache, write dirty pages"]
    RC --> Q2{"Enough now?"}
    Q2 -->|yes| OK
    Q2 -->|no| SW["Swap out anonymous pages"]
    SW --> Q3{"Enough now?"}
    Q3 -->|yes| OK
    Q3 -->|no| K["OOM killer: SIGKILL the highest oom_score"]
```

Notice that killing is the last step, after the kernel has given up every cheaper option. By then the machine has usually been slow for a while.

The victim is the process with the highest **badness** score, roughly the share of allowed memory it uses (RSS, swap and page tables), from 0 to 1000. `/proc/<pid>/oom_score_adj`, from −1000 to +1000, is added to it, and `/proc/<pid>/oom_score` shows the result. −1000 exempts a process entirely. In a systemd unit, set `OOMScoreAdjust=` to protect a database or sacrifice a batch worker.

The kill is `SIGKILL`, so the process gets no chance to log anything. The evidence is in the kernel log, `journalctl -k`, as a line like this one (format from recent kernels, values illustrative):

```text
Out of memory: Killed process 4121 (postgres) total-vm:9876544kB, anon-rss:7340032kB, file-rss:0kB, shmem-rss:0kB, UID:26 pgtables:15000kB oom_score_adj:0
```

If the process ran under systemd, `systemctl status` shows `Result: oom-kill`. A parent that waits for it sees exit status 137 (128 + 9).

### Limits per service

Memory limits per cgroup, such as `MemoryMax=` in a systemd unit or a container memory limit, give each service its own OOM boundary. When a cgroup exceeds its limit, the kernel kills a process inside that cgroup only, and the log says `Memory cgroup out of memory`. That is usually what you want: a leaking worker dies instead of the database next to it.

Some distributions also run **systemd-oomd**, a user-space daemon that watches memory pressure (PSI) and kills a whole cgroup before the kernel's OOM killer would act. Fedora enables it by default, and so does Ubuntu Desktop. Check with `systemctl status systemd-oomd`.

## Worked example

Back to the 4-vCPU web server with load 12.3. Each step is one command and one decision.

**Step 1: compare load with CPUs.** `nproc` says 4. `uptime` says `load average: 12.31, 11.86, 9.40`. Load is about 3 times the CPU count and rising slowly.

**Step 2: CPU or something else?** `vmstat 1` separates runnable from blocked tasks.

```anim
{
  "type": "terminal",
  "title": "Load 12 on 4 CPUs, but the CPUs are idle",
  "frames": [
    { "lines": ["$ uptime", " 04:10:22 up 41 days,  3 users,  load average: 12.31, 11.86, 9.40", "$ nproc", "4"], "caption": "Load is three times the CPU count." },
    { "lines": ["$ vmstat 1 2", "procs -----------memory---------- ---swap-- -----io---- -system-- ------cpu-----", " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st", " 1 11      0 412300  80212 9812344    0    0 18240   112 2210 3120  5  2 52 41  0"], "caption": "1 runnable, 11 blocked, 41% iowait: an I/O queue, not a CPU queue." },
    { "lines": ["$ ps -eo stat,pid,comm | awk '$1 ~ /^D/'", "D     2311 tar", "D     2402 php-fpm", "D     2403 php-fpm", "D     2405 php-fpm"], "caption": "The blocked tasks are a backup and web workers, all in D state (list shortened)." },
    { "lines": ["$ iostat -x 1 2 | grep -E 'Device|nvme1n1'", "Device   r/s  r_await  %util", "nvme1n1  2410  182.40  100.00"], "caption": "The data disk is 100% busy with 182 ms per read (columns trimmed)." }
  ]
}
```

Notice the `b` column. Eleven tasks are blocked, and they are the bulk of the load. Adding CPUs could never help them.

**Step 3: who is using the disk?** `sudo pidstat -d 1` (sysstat) lists read and write rates per process. The nightly `tar` backup is reading at most of the disk's bandwidth, and the web workers' reads queue behind it.

**Step 4: fix it, from quick to lasting.**

- Now: lower the backup's I/O priority with `sudo ionice -c3 -p 2311` (idle class; it gets disk time only when nobody else wants it). I/O priorities only work if the disk's I/O scheduler honours them; BFQ does, while `none`, common on NVMe, ignores them. Check with `cat /sys/block/nvme1n1/queue/scheduler`. If priorities do not apply, pausing the job (`kill -STOP 2311`, later `kill -CONT 2311`) is the blunt alternative.
- Lasting: run the backup from a systemd unit with `IOReadBandwidthMax=`, which the cgroup v2 I/O controller enforces regardless of scheduler; move it to a quieter hour; or back up from a snapshot or replica.

**Step 5: check memory while you are there.** `free -m` shows `available` at 6.1 GiB of 16 GiB and `si`/`so` at 0 in `vmstat`. Memory is not the problem, so leave it alone. Dropping caches with `echo 3 > /proc/sys/vm/drop_caches` would only make the disk queue worse, because every cached read would go to disk.

**Result.** With the backup throttled, `vmstat` shows `b` falling to 0 or 1, and the 1-minute load drops below the CPU count within a few minutes. The 15-minute value takes much longer to follow, as the bars animation showed.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Swap enabled | Absorbs short spikes, parks idle pages | Thrashing hides real shortage and slows everything | General servers, with alerts on swap-in rate |
| No swap | Predictable latency; fails fast | OOM kills arrive sooner | Latency-critical services with strict memory limits |
| `MemoryMax=` per service | A leak kills only its own cgroup | Must size limits; too low causes needless kills | Several services share a host |
| `OOMScoreAdjust=` | Protects the most important process | The kernel kills something else instead | A database next to disposable workers |
| `vm.overcommit_memory=2` | Allocations fail cleanly instead of OOM kills later | Many programs reserve more than they use and will fail to start | Specialised hosts where predictability beats density |

Failure modes to plan for:

- **I/O stalls that look like CPU load.** A slow or saturated disk, or an unresponsive network filesystem, puts tasks in D state. They cannot even be killed until the I/O returns. Look at `b` in `vmstat` and `D` in `ps`.
- **Thrashing before OOM.** The machine becomes unusable for minutes before the OOM killer acts. Alert on memory PSI or swap-in rate, not only on free memory.
- **Silent OOM kills.** The victim cannot log. Alert on `oom-kill` results in systemd and on OOM lines in the kernel log.

## Common mistakes

- **Reading load average as CPU usage:** on Linux it includes tasks in uninterruptible sleep, usually waiting on disk. Check `vmstat`'s `r` and `b` columns before adding CPUs.
- **Panicking about low "free" memory:** the page cache uses spare RAM on purpose. Watch `available`, and swap-in activity.
- **Dropping caches to "fix" memory:** `drop_caches` throws away useful data and makes the next reads hit disk. It is a benchmarking tool, not a fix.
- **Adding RSS across processes to get total memory:** shared pages are counted many times. Use PSS or the cgroup's own memory accounting.
- **Treating iowait as a disk metric:** it is CPU idle time with I/O outstanding. Measure disks with `iostat -x`.
- **Leaving OOM victim choice to chance:** the kernel picks the largest process, often your database. Set `OOMScoreAdjust=` and per-service `MemoryMax=`.

## In an interview

Expect "load is high, what do you do?", "is this server out of memory?" given a `free` output, or "a process disappeared overnight; how do you find out why?"

A strong answer covers: load average as R plus D tasks compared with CPU count; `vmstat` to split runnable from blocked; CPU time categories including iowait and steal; `iostat` for disks; the page cache and the `available` column; swap and thrashing; and the OOM killer's scoring, its kernel log line, and how cgroup limits contain it.

Likely follow-ups:

- **"Load is 20 on 16 CPUs but CPU usage is 30%. Why?"** Several tasks are in uninterruptible sleep, usually waiting for disk or a network filesystem. Check `vmstat`'s `b` column and `ps` for `D` states.
- **"`free` shows 200 MB free on a 64 GB box. Is that a problem?"** Not by itself. Look at `available` and swap activity. Low free with a large cache is normal.
- **"How do you stop the OOM killer from killing the database?"** Give the database a negative `OOMScoreAdjust=`, put other services under `MemoryMax=` limits, and size the host so it does not run out in the first place.

## Practice

1. A machine has 8 CPUs. Its load average is `3.10, 7.90, 8.40`. Is the problem getting better or worse, and roughly how busy was the machine 15 minutes ago?

> [!TIP]
> **Answer:** Better. The 1-minute value is far below the 5- and 15-minute values, so load has fallen recently. Over the past 15 minutes it averaged about 8 R or D tasks, roughly the CPU count, if those tasks were all runnable.

2. Using the procps-ng 3.x `free -m` output in this lesson, what would a procps-ng 4.0.1 or later `used` column show, and why is it different?

> [!TIP]
> **Answer:** 15843 − 11633 = 4210 MiB. Newer procps defines used as total minus available, which also counts cache the kernel cannot reclaim, such as tmpfs contents in `shared`. Older procps subtracted free and buff/cache instead, giving 3800 MiB.

3. A service is killed and `journalctl -k` shows `Memory cgroup out of memory: Killed process 5120 (worker)`. Other services on the host were fine. What happened, and where do you look next?

> [!TIP]
> **Answer:** The service hit its own cgroup memory limit, such as `MemoryMax=` in its unit or a container limit, so the kernel killed a process inside that cgroup only. Check the unit's limit with `systemctl show worker -p MemoryMax`, and look at its memory growth before the kill to decide between a leak and an undersized limit.

## Recap

- Linux load average counts R (runnable) and D (uninterruptible) tasks, as 1-, 5- and 15-minute damped averages updated every 5 s.
- Compare load with `nproc`, then use `vmstat`'s `r` and `b` columns to tell a CPU queue from an I/O queue.
- iowait is idle time with I/O pending; measure disks with `iostat -x`, and use PSI where available.
- The page cache fills spare RAM on purpose. Read `available`, not `free`; `used` changed formula in procps-ng 4.0.1.
- Swap parks idle anonymous pages; constant `si` and `so` means thrashing.
- The OOM killer sends SIGKILL to the highest `oom_score`; tune it with `OOMScoreAdjust=` and contain it with `MemoryMax=`.

## Further reading

- [proc_loadavg(5)](https://man7.org/linux/man-pages/man5/proc_loadavg.5.html): the definition of each field in `/proc/loadavg`, including D-state tasks.
- [free(1)](https://man7.org/linux/man-pages/man1/free.1.html): what each column of `free` means and where it comes from.
- [The /proc filesystem](https://docs.kernel.org/filesystems/proc.html): `meminfo` fields, `oom_score` and `oom_score_adj`.
- [PSI: Pressure Stall Information](https://docs.kernel.org/accounting/psi.html): the `some` and `full` metrics for CPU, memory and I/O.
- [Documentation for /proc/sys/vm](https://docs.kernel.org/admin-guide/sysctl/vm.html): swappiness, overcommit and OOM-related settings.
- [Linux Load Averages: Solving the Mystery](https://www.brendangregg.com/blog/2017-08-08/linux-load-averages.html): the history of why Linux counts uninterruptible tasks.
