#!/usr/bin/env python3
"""memlab.py: look at Linux memory through /proc, without root.

Subcommands:
  meminfo   system memory from /proc/meminfo: free vs available vs cache
  rss       reserve memory, then touch it, and watch VmSize vs VmRSS
  cache     write a file, evict it from the page cache, then time a cold
            read and a warm read

Linux only (it reads /proc). Standard library only. Files are written only
inside a temporary directory that is deleted on exit.
"""
import argparse
import mmap
import os
import sys
import tempfile
import time

PAGE = mmap.PAGESIZE
MiB = 1024 * 1024


# ---------------------------------------------------------------- helpers

def meminfo() -> dict:
    """Parse /proc/meminfo into {name: bytes}."""
    out = {}
    with open("/proc/meminfo") as f:
        for line in f:
            name, rest = line.split(":", 1)
            parts = rest.split()
            value = int(parts[0])
            if len(parts) > 1 and parts[1] == "kB":
                value *= 1024
            out[name] = value
    return out


def status(pid="self") -> dict:
    """Return the Vm* and Rss* lines of /proc/<pid>/status in bytes."""
    out = {}
    with open(f"/proc/{pid}/status") as f:
        for line in f:
            if line.startswith(("Vm", "Rss")):
                name, rest = line.split(":", 1)
                out[name] = int(rest.split()[0]) * 1024
    return out


def mib(n: int) -> str:
    return f"{n / MiB:10.1f} MiB"


def fstype(path: str) -> str:
    """Filesystem type of the mount that holds path (longest matching prefix)."""
    path = os.path.realpath(path)
    best, kind = "", "unknown"
    with open("/proc/mounts") as f:
        for line in f:
            _, mnt, typ = line.split()[:3]
            mnt = mnt.replace("\\040", " ")
            if (path == mnt or path.startswith(mnt.rstrip("/") + "/")) and len(mnt) > len(best):
                best, kind = mnt, typ
    return kind


# ---------------------------------------------------------------- meminfo

def cmd_meminfo(_args) -> None:
    m = meminfo()
    rows = [
        ("MemTotal", "all RAM the kernel can use"),
        ("MemFree", "RAM holding nothing at all"),
        ("MemAvailable", "estimate of RAM a new program can get without swapping"),
        ("Buffers", "cache of raw block device data (metadata)"),
        ("Cached", "page cache: file contents kept in RAM"),
        ("Dirty", "cached pages changed but not yet written to disk"),
        ("Shmem", "shared memory and tmpfs files (also counted in Cached)"),
        ("AnonPages", "process memory not backed by a file (heaps, stacks)"),
        ("SwapTotal", "swap space configured"),
        ("SwapFree", "swap space unused"),
    ]
    print(f"{'field':<13}{'value':>14}   meaning")
    print("-" * 78)
    for name, meaning in rows:
        if name in m:
            print(f"{name:<13}{mib(m[name])}   {meaning}")
    total = m["MemTotal"]
    print()
    print(f"free:      {m['MemFree'] / total:6.1%} of RAM")
    print(f"available: {m['MemAvailable'] / total:6.1%} of RAM  "
          f"(free + most of the cache, which the kernel can drop)")


# ---------------------------------------------------------------- rss

def cmd_rss(args) -> None:
    size = args.mib * MiB

    def show(label: str) -> None:
        s = status()
        print(f"{label:<34}{mib(s['VmSize'])}{mib(s['VmRSS'])}{mib(s.get('RssAnon', 0))}")

    print(f"{'step':<34}{'VmSize':>14}{'VmRSS':>14}{'RssAnon':>14}")
    print("-" * 76)
    show("start")
    # Private anonymous memory, like a heap: reserved now, backed by RAM later.
    buf = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
    show(f"after reserving {args.mib} MiB")
    touch = size if args.touch_fraction >= 1 else int(size * args.touch_fraction)
    for off in range(0, touch, PAGE):    # write one byte per page
        buf[off] = 1
    show(f"after touching {touch // MiB} MiB")
    buf.close()
    show("after releasing it")
    print()
    print("VmSize = virtual address space reserved.  VmRSS = pages actually in RAM.")


# ---------------------------------------------------------------- cache

def timed_read(path: str) -> float:
    buf = bytearray(4 * MiB)
    view = memoryview(buf)
    start = time.perf_counter()
    with open(path, "rb", buffering=0) as f:
        while f.readinto(view):
            pass
    return time.perf_counter() - start


def cmd_cache(args) -> None:
    size = args.mib * MiB
    with tempfile.TemporaryDirectory(prefix="memlab-", dir=args.dir) as work:
        path = os.path.join(work, "data.bin")
        kind = fstype(work)
        print(f"temp file: {path}  (filesystem: {kind}, size: {args.mib} MiB)")
        if kind in ("tmpfs", "ramfs"):
            print("note: this directory is in RAM (tmpfs), so there is no disk to read from")

        before = meminfo()
        chunk = os.urandom(MiB)
        with open(path, "wb") as f:
            for _ in range(args.mib):
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())         # make the pages clean so they can be dropped
        after_write = meminfo()
        print(f"Cached grew by {(after_write['Cached'] - before['Cached']) / MiB:7.1f} MiB "
              f"while writing (other programs also change it, so expect noise)")

        if not args.no_evict:
            fd = os.open(path, os.O_RDONLY)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)   # drop this file's pages
            os.close(fd)
            after_evict = meminfo()
            print(f"Cached fell by {(after_write['Cached'] - after_evict['Cached']) / MiB:7.1f} MiB "
                  f"after posix_fadvise(DONTNEED) on our file")
        else:
            print("skipping eviction (--no-evict): the file is still in the page cache")

        print()
        print(f"{'read':<8}{'seconds':>10}{'MiB/s':>12}")
        print("-" * 30)
        for label in ("first", "second", "third"):
            t = timed_read(path)
            print(f"{label:<8}{t:10.3f}{args.mib / t:12.0f}")
        print()
        print("The first read comes from disk (cold cache) unless the file was still cached.")
        print("Later reads come from RAM (warm cache).")


# ---------------------------------------------------------------- main

def main() -> int:
    if not os.path.exists("/proc/meminfo"):
        print("memlab.py needs Linux: it reads /proc, which macOS does not have.", file=sys.stderr)
        return 1
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("meminfo", help="system memory summary").set_defaults(func=cmd_meminfo)

    p = sub.add_parser("rss", help="virtual vs resident memory")
    p.add_argument("--mib", type=int, default=256, help="MiB to reserve (default 256)")
    p.add_argument("--touch-fraction", type=float, default=1.0,
                   help="fraction of the reserved memory to touch (default 1.0)")
    p.set_defaults(func=cmd_rss)

    p = sub.add_parser("cache", help="cold vs warm reads through the page cache")
    p.add_argument("--mib", type=int, default=256, help="file size in MiB (default 256)")
    p.add_argument("--dir", default=None,
                   help="parent directory for the temporary directory (default: $TMPDIR or /tmp)")
    p.add_argument("--no-evict", action="store_true",
                   help="do not evict the file before the first read")
    p.set_defaults(func=cmd_cache)

    args = ap.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
