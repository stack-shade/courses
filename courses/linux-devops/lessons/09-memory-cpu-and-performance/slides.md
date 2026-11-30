---
title: "Memory, CPU and performance"
subtitle: "Module 2: How Linux runs your code"
---

<!-- layout: title -->
# Memory, CPU and performance
Read the numbers the way the kernel means them.

???
In this lesson we read load average correctly and split CPU time into its parts. Then we cover the page cache and swap, read every column of free, and see how the OOM killer picks its victim.

---

<!-- layout: numbers -->
# Three misreadings
- **Load 12** on 4 CPUs, CPU only **8%** busy
- **210 MiB** free of 16 GiB, so someone restarts the database
- **04:12**: the database vanishes with no log

???
In the first case, more CPUs did not help, because the load was disk waits. In the second, low free memory was healthy page cache. In the third, the kernel's OOM killer picked the biggest process. This lesson fixes all three readings.

---

<!-- layout: diagram -->
# What load average counts on Linux
```mermaid
flowchart LR
    R["R: runnable"] --> L["Load average"]
    D["D: uninterruptible, usually disk"] --> L
    S["S: sleeping"] --> X["Not counted"]
```
Linux counts tasks waiting for disk, not only for CPU.

???
The kernel counts tasks that are running or waiting for a CPU, plus tasks in uninterruptible sleep, which is usually disk I/O. Other Unix systems count only runnable tasks. So on Linux a high load with idle CPUs means an I/O queue.

---

<!-- layout: anim -->
# The averages are damped, not windows

```anim
{
  "type": "bars",
  "title": "Load average during and after a burst of 8 busy tasks",
  "unit": "load",
  "max": 8,
  "frames": [
    { "bars": [{ "label": "1 min", "value": 0 }, { "label": "5 min", "value": 0 }, { "label": "15 min", "value": 0 }], "caption": "Idle: all three are 0." },
    { "bars": [{ "label": "1 min", "value": 5.06 }, { "label": "5 min", "value": 1.45 }, { "label": "15 min", "value": 0.52 }], "caption": "After 60 s of 8 tasks, the 1-minute value is 5.06." },
    { "bars": [{ "label": "1 min", "value": 7.95 }, { "label": "5 min", "value": 5.06 }, { "label": "15 min", "value": 2.27 }], "caption": "After 5 minutes, the 1-minute value is near 8." },
    { "bars": [{ "label": "1 min", "value": 2.92 }, { "label": "5 min", "value": 4.14 }, { "label": "15 min", "value": 2.12 }], "highlight": ["1 min"], "caption": "60 s after the burst, 1 minute is below 5 minutes." }
  ]
}
```

1-minute above 15-minute: rising. Below: falling.

???
The kernel blends the current count into each average every five seconds with an exponential decay. After a full minute of eight busy tasks, the one-minute value has only reached five. After the burst ends, it falls first. Compare the three to see the trend.

---

<!-- layout: bullets -->
# Where CPU time goes
- `us` your code, `sy` the kernel
- `wa` idle while I/O is pending, not disk busy
- `st` steal: the hypervisor ran someone else
- `hi` and `si`: interrupts, often network
- Measure disks with `iostat -x 1`

???
These categories appear in top, vmstat and mpstat. iowait is a kind of idle time, so do not read it as disk utilisation. High steal on a cloud VM means you are not getting the CPU you think you are paying for.

---

<!-- layout: code -->
# Pressure stall information
```text
$ cat /proc/pressure/io
some avg10=38.12 avg60=35.40 avg300=21.07 total=918273645
full avg10=29.55 avg60=27.18 avg300=15.66 total=702183374
```

???
PSI, available since kernel 4.20, separates CPU, memory and I/O pressure. Some is the share of time at least one task was stalled; full is the share when every non-idle task was. These values are illustrative. Some kernels, such as RHEL 8, need psi equals one on the kernel command line.

---

<!-- layout: section -->
# Memory
Free memory is wasted memory.

???
Now memory. The key ideas are virtual address spaces, the page cache that fills spare RAM, and the difference between memory that is cheap to reclaim and memory that is not.

---

<!-- layout: diagram -->
# What fills RAM
```mermaid
flowchart TD
    RAM["RAM"] --> A["Anonymous: heap, stacks"]
    RAM --> C["Page cache"]
    C --> CL["Clean: drop instantly"]
    C --> DI["Dirty: write back first"]
    A --> SW["Freed only by swap or kill"]
```
Cache is cheap to reclaim; anonymous memory is not.

???
The kernel uses spare RAM to cache file data. Clean cache can be dropped at once because a copy is on disk. Dirty cache needs a write first. Anonymous memory has no copy anywhere, so the only ways to free it are swapping it out or killing its owner.

---

<!-- layout: code -->
# Reading free
```text
$ free -m
               total        used        free      shared  buff/cache   available
Mem:           15843        3800         612         311       11431       11633
Swap:           4095          12        4083
```

???
This is an illustrative sixteen gibibyte server in the older procps format. Free is only six hundred mebibytes, but available is eleven point six gibibytes. Available is the kernel's estimate of what new work can use without swapping, and it is the number to watch.

---

<!-- layout: compare -->
# The used column changed
## procps-ng before 4.0.1
- used = total - free - buff/cache
- 15843 - 612 - 11431 = **3800**
- Columns add up to total
## procps-ng 4.0.1 and later
- used = total - available
- 15843 - 11633 = **4210**
- Debian 12, Ubuntu 24.04

???
The same machine prints different used values depending on the procps version. RHEL 8 and 9 use the older formula; Debian 12 and Ubuntu 24.04 use the newer one. This is why comparing used across distributions can mislead you. Available means the same in both.

---

<!-- layout: section -->
# Swap and the OOM killer
What happens when memory really runs out.

???
Swap parks idle anonymous pages on disk. When even that is not enough, the kernel kills a process.

---

<!-- layout: diagram -->
# The road to an OOM kill
```mermaid
flowchart LR
    N["Need a page"] --> RC["Drop clean cache"]
    RC --> WB["Write back dirty pages"]
    WB --> SW["Swap out anonymous pages"]
    SW --> K["OOM kill: highest oom_score"]
```
Killing is the last resort, so the host is slow first.

???
The kernel tries every cheaper option first. By the time it kills, the machine has usually been thrashing for a while. The victim gets SIGKILL and cannot log anything, so the evidence is in the kernel log.

---

<!-- layout: bullets -->
# Controlling the OOM killer
- Score: share of memory used, 0 to 1000
- `oom_score_adj` from **-1000** (exempt) to **+1000**
- `OOMScoreAdjust=` in a unit protects the database
- `MemoryMax=` kills inside one cgroup only
- Evidence: `journalctl -k`, `Result: oom-kill`, status **137**

???
The kernel scores each process by how much of the allowed memory it uses, then adds the adjustment. Protect the important process with a negative adjustment, and contain others with cgroup limits so a leak kills only its own service.

---

<!-- layout: anim -->
# Load 12, idle CPUs

```anim
{
  "type": "terminal",
  "title": "Load 12 on 4 CPUs, but the CPUs are idle",
  "frames": [
    { "lines": ["$ uptime", " 04:10:22 up 41 days,  3 users,  load average: 12.31, 11.86, 9.40", "$ nproc", "4"], "caption": "Load is three times the CPU count." },
    { "lines": ["$ vmstat 1 2", " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st", " 1 11      0 412300  80212 9812344    0    0 18240   112 2210 3120  5  2 52 41  0"], "caption": "1 runnable, 11 blocked, 41% iowait (header trimmed)." },
    { "lines": ["$ ps -eo stat,pid,comm | awk '$1 ~ /^D/'", "D     2311 tar", "D     2402 php-fpm", "D     2403 php-fpm"], "caption": "A backup and web workers in D state (list shortened)." },
    { "lines": ["$ iostat -x 1 2 | grep -E 'Device|nvme1n1'", "Device   r/s  r_await  %util", "nvme1n1  2410  182.40  100.00"], "caption": "The data disk is saturated (columns trimmed)." }
  ]
}
```

More CPUs could never fix this.

???
Load is three times the CPU count. vmstat shows one runnable task and eleven blocked, with forty-one percent iowait. ps shows the blocked tasks are a tar backup and web workers in D state. iostat shows the data disk at one hundred percent with reads taking a hundred and eighty milliseconds.

---

<!-- layout: bullets -->
# The fix, quick to lasting
- Now: `ionice -c3` the backup, if the scheduler honours it
- Or pause it: `kill -STOP`, later `kill -CONT`
- Lasting: `IOReadBandwidthMax=` in the backup's unit
- Leave caches alone; dropping them adds disk reads

???
Lowering the backup's I/O priority works only with a scheduler like BFQ; on NVMe with no scheduler it has no effect, so pausing the job is the blunt option. The lasting fix is a cgroup bandwidth limit, a quieter time, or backing up from a replica.

---

<!-- layout: quiz -->
# Load is 20 on 16 CPUs and CPU use is 30%. Most likely cause?
- The CPUs are too slow
- Too many threads per process
- Tasks in uninterruptible sleep, usually waiting on I/O (correct)
- The load average is broken

???
Linux load counts D-state tasks. With CPUs mostly idle, the extra load is tasks waiting on disk or a network filesystem. Check the b column in vmstat and D states in ps.

---

<!-- layout: recap -->
# Recap
- Load = R plus D tasks, damped; compare with `nproc`
- `vmstat` `r` and `b` split CPU queues from I/O queues
- Read `available`, not `free`; cache is healthy
- Steady `si` and `so` means thrashing
- OOM: SIGKILL by score; use `OOMScoreAdjust=` and `MemoryMax=`

???
That is how to read a Linux machine's CPU and memory. Next lesson we move to the network: interfaces, routes, sockets, DNS and debugging a connection that will not connect.
