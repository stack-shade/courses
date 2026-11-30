---
title: "Memory and the page cache"
slug: "05-memory-and-the-page-cache"
number: 5
afterLesson: "09-memory-cpu-and-performance"
summary: "Read /proc to tell free memory from available memory, watch virtual and resident memory diverge, and time a cold read against a warm read through the page cache, all without root."
estimatedMinutes: 30
status: "review"
---

## Goal

"The server has only 2% free memory" is one of the most common false alarms in operations. In this lab you read the kernel's own numbers and learn which ones matter. You will:

- read `/proc/meminfo` and see why `MemAvailable`, not `MemFree`, answers "how much memory can a new program get?";
- reserve memory and watch the virtual size (`VmSize`, `VSZ`) jump while the resident size (`VmRSS`, `RSS`) stays flat until the pages are touched;
- write a file, evict just that file from the page cache, and time a cold read against warm reads;
- see how a benchmark that forgets about the cache lies, and why files on tmpfs are different.

Everything runs as your normal user. The `cache` test writes one file inside a temporary directory and deletes it on exit. Dropping the cache for the whole machine needs root and changes system state, so this lab drops only its own file with `posix_fadvise`.

This lab goes with [Memory, CPU and performance](../../lessons/09-memory-cpu-and-performance/index.md).

## Setup

Linux with Python 3.10 or newer, and procps (`free`, `ps`). About 300 MiB of free RAM and 256 MiB of disk space in your temporary directory.

```bash
cd courses/linux-devops/labs/05-memory-and-the-page-cache
python3 memlab.py --help
```

> [!WARNING]
> This lab is Linux only. macOS has no `/proc`, so `memlab.py` exits with a message. Use a Linux VM, a container or WSL 2. (On macOS, `vm_stat` and Activity Monitor show similar ideas under different names.)

Your numbers will differ from the ones below. The sample output came from a busy shared server with 128 GiB of RAM.

## Steps

1. **Read the system's memory.**

   ```bash
   python3 memlab.py meminfo
   free -m
   ```

   ```text
   field                 value   meaning
   ------------------------------------------------------------------------------
   MemTotal       127841.8 MiB   all RAM the kernel can use
   MemFree         19107.6 MiB   RAM holding nothing at all
   MemAvailable    43719.9 MiB   estimate of RAM a new program can get without swapping
   Buffers          1141.5 MiB   cache of raw block device data (metadata)
   Cached          19952.4 MiB   page cache: file contents kept in RAM
   Dirty              25.0 MiB   cached pages changed but not yet written to disk
   Shmem            2871.4 MiB   shared memory and tmpfs files (also counted in Cached)
   AnonPages       70450.7 MiB   process memory not backed by a file (heaps, stacks)
   SwapTotal      131071.5 MiB   swap space configured
   SwapFree       107800.0 MiB   swap space unused

   free:       14.9% of RAM
   available:  34.2% of RAM  (free + most of the cache, which the kernel can drop)
                 total        used        free      shared  buff/cache   available
   Mem:         127841       80436       18816        2871       28588       43463
   Swap:        131071       23271      107800
   ```

   Linux uses spare RAM to cache file contents, because empty RAM does no work. When a program needs memory, the kernel drops clean cached pages and hands them over. So `MemFree` is usually small on a healthy machine. `MemAvailable` is the kernel's estimate of free memory plus the cache it could reclaim. That is the number to alert on. `free -m` shows the same data: its `available` column is `MemAvailable`.

2. **Reserve memory, then touch it.**

   ```bash
   python3 memlab.py rss
   ```

   ```text
   step                                      VmSize         VmRSS       RssAnon
   ----------------------------------------------------------------------------
   start                                  269.8 MiB      17.3 MiB       8.1 MiB
   after reserving 256 MiB                525.8 MiB      17.3 MiB       8.1 MiB
   after touching 256 MiB                 525.8 MiB     273.4 MiB     264.1 MiB
   after releasing it                     269.8 MiB      17.5 MiB       8.2 MiB

   VmSize = virtual address space reserved.  VmRSS = pages actually in RAM.
   ```

   Reserving 256 MiB (`mmap`) only creates address space. `VmSize` grows by 256 MiB but no RAM is used. Each page gets real memory the first time the program writes to it: a **page fault** makes the kernel find a free page and map it in. Writing one byte per 4 KiB page makes `VmRSS` and `RssAnon` grow by the full 256 MiB. You can see the same two numbers for any process with `ps -o pid,rss,vsz,comm -p <pid>` (in KiB).

3. **Time cold and warm reads.**

   ```bash
   python3 memlab.py cache
   ```

   ```text
   temp file: /tmp/memlab-pmuvo_34/data.bin  (filesystem: ext4, size: 256 MiB)
   Cached grew by   268.2 MiB while writing (other programs also change it, so expect noise)
   Cached fell by   248.7 MiB after posix_fadvise(DONTNEED) on our file

   read       seconds       MiB/s
   ------------------------------
   first        1.054         243
   second       0.218        1176
   third        0.189        1354
   ```

   Writing the file put all 256 MiB into the page cache. `fsync` wrote it to disk, so the cached pages are clean. `posix_fadvise(..., POSIX_FADV_DONTNEED)` asks the kernel to drop clean cached pages of this one file, which any user may do for a file they can open. The first read must then go to disk. The second and third reads are served from RAM.

   How large the gap is depends on the disk and on how busy the machine is. A fast NVMe drive with read-ahead may be only 2 to 5 times slower than the cache. A network-attached cloud disk can be 10 to 100 times slower. Run it two or three times and look at the pattern rather than one number.

4. **Watch the cache numbers while it runs.** In a second terminal, run this while step 3 runs again:

   ```bash
   grep -E '^(MemAvailable|Cached|Dirty|Writeback):' /proc/meminfo
   ```

   ```text
   MemAvailable:   44755512 kB
   Cached:         20502788 kB
   Dirty:            222108 kB
   Writeback:             0 kB
   ```

   During the write, `Dirty` rises: changed pages waiting for writeback. After `fsync` it falls back. `MemAvailable` barely moves, because clean cache counts as available.

## Break it

1. **Forget the cache in a benchmark.**

   ```bash
   python3 memlab.py cache --no-evict
   ```

   ```text
   skipping eviction (--no-evict): the file is still in the page cache

   read       seconds       MiB/s
   ------------------------------
   first        0.309         829
   second       0.359         712
   third        0.270         947
   ```

   The "first" read is now as fast as the others, because the file never left RAM after it was written. Many disk benchmarks and "it was fast on my laptop" tests measure the page cache, not the disk. A fair cold-read test drops the cache first, uses direct I/O, or uses a file much larger than RAM.

2. **Put the file on tmpfs.**

   ```bash
   python3 memlab.py cache --dir /dev/shm --mib 128
   ```

   ```text
   temp file: /dev/shm/memlab-b_88x3z_/data.bin  (filesystem: tmpfs, size: 128 MiB)
   note: this directory is in RAM (tmpfs), so there is no disk to read from
   Cached grew by   138.6 MiB while writing (other programs also change it, so expect noise)
   Cached fell by     0.0 MiB after posix_fadvise(DONTNEED) on our file
   ```

   tmpfs files live only in the page cache (counted as `Shmem`). The kernel cannot drop them, because there is no copy on disk. It can only move them to swap. So a large file in `/dev/shm`, or in `/tmp` on systems where `/tmp` is tmpfs, uses RAM that `MemAvailable` will not give back. Containers that write logs to a tmpfs mount hit their memory limit this way. The script still creates its own temporary directory inside `/dev/shm` and removes it on exit.

3. **Trust VSZ instead of RSS.**

   ```bash
   python3 memlab.py rss --touch-fraction 0.25
   ```

   ```text
   after reserving 256 MiB                525.8 MiB      15.3 MiB       6.1 MiB
   after touching 64 MiB                  525.8 MiB      79.3 MiB      70.0 MiB
   ```

   The process reserved 256 MiB but uses 64 MiB. Sizing servers or container limits by virtual size overestimates by the untouched part. Programs that reserve large arenas, such as language runtimes and databases, can show many gigabytes of `VSZ` while using little RAM. RSS has the opposite flaw: it counts shared library pages in every process that maps them, so adding up RSS across processes overestimates the total too.

## Questions

1. A dashboard shows a server at 97% "used" memory, and `free -m` shows `available` at 40%. Is the server short of memory?
2. Why does `VmRSS` stay flat after the 256 MiB `mmap` until the script writes to the pages?
3. Why did the script call `fsync` before `posix_fadvise(DONTNEED)`?
4. A colleague benchmarks a database by loading a 2 GiB table and querying it 10 times on a machine with 64 GiB of RAM. What do the results measure?
5. Why can `MemAvailable` stay high while `MemFree` is near zero, but not when most of the cache is tmpfs?

## Solution notes

1. Probably not. "Used" on many dashboards includes the page cache. `available` (40%) says how much a new workload could get without swapping. Check for actual pressure instead: swap-in activity, the pressure-stall information in `/proc/pressure/memory` on kernels that provide it, out-of-memory kills in `dmesg` or the journal, and `MemAvailable` trending down over time.
2. `mmap` of anonymous memory only reserves a range of virtual addresses. The kernel backs a page with RAM on the first write (a minor page fault). This is called demand paging, and it is also why memory overcommit is possible.
3. Dirty pages cannot be dropped until they are written to disk. `DONTNEED` skips dirty pages, so without `fsync` part of the file would stay cached and the "cold" read would be partly warm.
4. After the first query, the table is in the page cache (and in the database's own buffer pool). The other 9 queries measure RAM and CPU, not disk. That is fine if production also fits in memory, but it says nothing about disk-bound performance.
5. Clean file cache can be dropped and re-read from disk, so the kernel counts most of it as available. tmpfs and shared memory pages (`Shmem`) have no disk copy, so they can only go to swap. `MemAvailable` excludes them.

Further reading:

- [proc_meminfo(5)](https://man7.org/linux/man-pages/man5/proc_meminfo.5.html): every field in `/proc/meminfo`.
- [posix_fadvise(2)](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html): `POSIX_FADV_DONTNEED` and the other access hints.
- [The Linux kernel documentation: the /proc filesystem](https://docs.kernel.org/filesystems/proc.html): `/proc/<pid>/status` fields such as `VmRSS` and `RssAnon`.
- [tmpfs](https://docs.kernel.org/filesystems/tmpfs.html): how tmpfs uses the page cache and swap.
