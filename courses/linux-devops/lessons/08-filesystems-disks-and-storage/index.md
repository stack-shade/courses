---
title: "Filesystems, disks and storage"
slug: "08-filesystems-disks-and-storage"
number: 8
module: "linux-internals"
summary: "Block devices, partitions, filesystems, mounts and inodes, and how to diagnose a full disk, a deleted file that still takes space, and inode exhaustion."
objectives:
  - "Explain devices, partitions, filesystems and mounts"
  - "Diagnose a full disk, space held by deleted files, and inode exhaustion"
  - "Choose a filesystem and mount options, and grow a disk safely"
prerequisites: ["02-the-shell-and-files", "07-packages-and-services"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "lsblk(8) (man7.org)"
    url: "https://man7.org/linux/man-pages/man8/lsblk.8.html"
  - title: "fstab(5) (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/fstab.5.html"
  - title: "inode(7) (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/inode.7.html"
  - title: "ext4 General Information (kernel.org)"
    url: "https://docs.kernel.org/admin-guide/ext4.html"
  - title: "XFS documentation (kernel.org)"
    url: "https://docs.kernel.org/filesystems/xfs/index.html"
  - title: "systemd.mount(5) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd.mount.html"
---

## Why this matters

At 02:40 an alert fires: the root filesystem of an API server is at 100%. Writes fail with `No space left on device`. The database client cannot write its temporary files, and the API returns 500s.

You log in and run the obvious commands:

- `df -h /` says the 100 GiB filesystem has 100 GiB used.
- `du -sh` over every top-level directory adds up to about 55 GiB.

Where are the other 45 GiB? (Illustrative numbers, very common pattern.) A teammate deleted a huge log file an hour ago to free space. But the app still has that file open, so the kernel cannot free its blocks. `du` walks names and does not see it. `df` asks the filesystem and does.

A month later, the same server reports `No space left on device` while `df -h` shows 30% used. This time the filesystem has run out of **inodes**, not bytes, because a cache directory holds 6.5 million tiny files.

To fix either in minutes instead of hours, you need a picture of what sits between "a disk" and "a path": devices, partitions, filesystems, inodes and mounts.

## Mental model

Storage on Linux is a stack. Each layer takes the one below and presents something simpler to the one above.

```mermaid
flowchart TD
    D["Disk: /dev/nvme0n1"] --> P["Partition table: GPT"]
    P --> P1["Partition: /dev/nvme0n1p2"]
    P1 --> L["Optional: LVM logical volume"]
    L --> F["Filesystem: ext4 or XFS"]
    F --> M["Mounted at a directory, e.g. /"]
    M --> T["One directory tree for every path"]
```

Notice that the path `/var/log/app.log` says nothing about which disk it lives on. The mount table decides that. Every question in this lesson ("which disk?", "how full?", "why can I not write?") is answered by asking the right layer.

Inside the filesystem layer there is one more split that explains both opening incidents. A file is an **inode**: a numbered record holding the owner, mode, size, timestamps and where the data blocks are. A directory is a list of *names* that point to inode numbers. The name is not the file.

## Devices and partitions

### Block devices

The kernel exposes each disk as a **block device** under `/dev`. The name tells you the driver: `sda` for SATA and SAS (and many USB) disks, `nvme0n1` for NVMe, `vda` for virtio disks in many virtual machines, `xvda` on some Xen-based clouds. Partitions add a number: `sda1`, or `nvme0n1p1` for NVMe.

`lsblk` shows the whole tree. This is real output from a server with one large disk:

```text
$ lsblk
NAME   MAJ:MIN RM    SIZE RO TYPE MOUNTPOINT
sda      8:0    0    6.6T  0 disk
├─sda1   8:1    0    1.5M  0 part
├─sda2   8:2    0 1023.8M  0 part /boot
├─sda3   8:3    0    6.4T  0 part /
└─sda4   8:4    0    128G  0 part [SWAP]
```

The 1.5M partition is a BIOS boot partition used by GRUB on GPT disks. Newer `lsblk` versions name the last column `MOUNTPOINTS`, because one device can be mounted in several places.

### Partition tables

A **partition table** at the start of the disk splits it into ranges. Use **GPT** for anything new: it supports disks over 2 TiB and up to 128 partitions by default. The older **MBR** format tops out at 2 TiB. `fdisk`, `gdisk` and `parted` edit partition tables. On cloud VMs you rarely partition by hand; you attach a disk and either put a filesystem straight on it or grow an existing partition.

### LVM

**LVM** (Logical Volume Manager) adds a flexible layer. Physical volumes (disks or partitions) form a volume group, a pool of space. Logical volumes are carved from the pool and can be grown, moved and snapshotted without repartitioning. RHEL installs onto LVM by default; Ubuntu Server's installer also offers it. If `lsblk` shows `TYPE lvm`, use `lvs`, `vgs` and `pvs` to see the pool.

### Growing a disk

On a cloud VM, growing storage is a three-layer job, from the bottom up:

1. Grow the volume in the provider's console or API.
2. Grow the partition: `sudo growpart /dev/nvme0n1 2` (from `cloud-guest-utils` on Debian/Ubuntu, `cloud-utils-growpart` on Fedora/RHEL). With LVM, also `sudo pvresize` and `sudo lvextend`.
3. Grow the filesystem: `sudo resize2fs /dev/nvme0n1p2` for ext4, `sudo xfs_growfs /` for XFS (it takes the mount point).

Both ext4 and XFS grow while mounted. ext4 can shrink, but only unmounted. **XFS cannot shrink at all**, so size XFS volumes conservatively and grow them later.

## Filesystems and inodes

### What a filesystem stores

```mermaid
flowchart LR
    DIR["Directory /var/log"] -->|"app.log is inode 1311234"| I["Inode 1311234: owner, mode, size, link count"]
    DIR2["Directory /srv/backup"] -->|"app.log.hard is inode 1311234"| I
    I --> B["Data blocks"]
    FD["Open file descriptor in PID 4121"] --> I
```

Notice the three things pointing at the inode: two directory entries (two hard links) and an open file descriptor. The kernel frees the inode and its blocks only when **both** the link count is zero **and** no process has it open. `rm` removes a name and decrements the link count. It does not touch open descriptors. That is the first incident from the opening.

A **symbolic link** is different: it is a small file whose content is a path. It points at a name, not an inode, so it breaks if the target is renamed.

You can see inode numbers with `ls -i` and the link count with `stat`:

```text
$ stat -c '%i %h %s %n' /etc/hostname
215089577 1 22 /etc/hostname
```

Inode 215089577, 1 link, 22 bytes.

### ext4 and XFS

Most servers run one of two filesystems. Both are journaling filesystems: they log metadata changes before applying them, so a crash needs a quick journal replay rather than a full check.

| | ext4 | XFS |
|---|---|---|
| Default on | Debian, Ubuntu | RHEL and its rebuilds |
| Inodes | fixed at `mkfs` time | allocated as needed |
| Grow online | yes (`resize2fs`) | yes (`xfs_growfs`) |
| Shrink | offline only | not possible |
| Reserved space | 5% for root by default | none by default |
| Strengths | simple, mature, shrinkable | large files, parallel I/O, very large volumes |

Fedora Workstation uses Btrfs by default, a copy-on-write filesystem with snapshots and checksums. Fedora Server and most server distributions stay with XFS or ext4.

### Inodes are a budget on ext4

`mkfs.ext4` decides the number of inodes when it creates the filesystem, from a bytes-per-inode ratio in `/etc/mke2fs.conf`. The common default is one inode per 16 KiB. Creating a 1 GiB ext4 image here gave exactly that:

```text
$ truncate -s 1G img.ext4 && mkfs.ext4 -q -F img.ext4
$ dumpe2fs -h img.ext4 | grep -E 'Inode count|Block count|Reserved block count'
Inode count:              65536
Block count:              262144
Reserved block count:     13107
```

1 GiB / 16 KiB = 65,536 inodes. The reserved count is 5% of the 262,144 blocks, set aside so root can still log in and clean up when users fill the disk.

Scale that up: a 100 GiB ext4 filesystem has about 6.5 million inodes. A cache that writes 6.5 million 1 KiB files uses every inode while each file takes only one 4 KiB block, about 25 GiB. The disk is a quarter full and nothing can create a file. You cannot add inodes to ext4 after creation; you delete files, or recreate the filesystem with `mkfs.ext4 -i 4096` (one inode per 4 KiB) or `-N <count>`. XFS allocates inodes dynamically, which is one reason it suits workloads with huge numbers of small files.

## Mounts and fstab

### Mounting

`mount /dev/nvme1n1 /data` attaches a filesystem to a directory. Whatever was in `/data` before is hidden until you unmount. `findmnt` shows the mount tree and the options in force:

```text
$ findmnt /
TARGET SOURCE    FSTYPE OPTIONS
/      /dev/sda3 ext4   rw,relatime,stripe=192
```

Useful mount options:

- `relatime` (the kernel default) updates access times only occasionally; `noatime` never does, which saves writes.
- `ro` mounts read-only.
- `nodev`, `nosuid`, `noexec` stop device files, setuid bits and executables on that filesystem. They are good hardening for `/tmp` and for data volumes.

Not every mount is a disk. **tmpfs** is a filesystem that lives in memory (and swap). `/run` is always tmpfs, and on many systems `/tmp` is too; `findmnt -t tmpfs` lists them. Files there vanish at reboot and count against RAM, so a process that writes a 4 GiB temporary file into a tmpfs `/tmp` uses 4 GiB of memory, which shows up as `shared` in `free`. **Bind mounts** (`mount --bind /srv/data /var/lib/app`) make one directory appear in a second place, which is how containers see host directories.

### /etc/fstab

`/etc/fstab` lists filesystems to mount at boot. Each line has six fields:

```text
# device                                   mountpoint  type  options                  dump pass
UUID=3f6b2c1e-8a47-4d2b-9a55-0c7e1f2b9d10  /data       xfs   defaults,noatime,nofail  0    0
```

- Refer to the filesystem by `UUID=`, from `blkid` or `lsblk -f`. Device names like `/dev/sdb` can change between boots when disks are added.
- `nofail` lets the system finish booting if this disk is missing. Without it, a detached data disk drops the machine into emergency mode, which on a cloud VM with no console means you cannot log in.
- The last field is the `fsck` order at boot: `1` for root, `2` for others, `0` to skip. XFS does not use boot-time fsck, so `0` is normal for it.

On systemd systems, `systemd-fstab-generator` turns each line into a `.mount` unit at boot. After editing fstab, run `sudo systemctl daemon-reload`, then `sudo findmnt --verify` and `sudo mount -a` to catch mistakes before the next reboot does.

## Diagnosing a full disk

Three numbers can each make writes fail: bytes, inodes, and space you cannot see. Check them in that order.

```mermaid
flowchart TD
    E["Write fails: No space left on device"] --> B{"df -h at 100%?"}
    B -->|no| I{"df -i at 100%?"}
    I -->|yes| N["Too many files: du --inodes, then clean up"]
    I -->|no| R["Check disk quotas"]
    B -->|yes| G{"du -x total far below df?"}
    G -->|yes| O["Deleted open files: lsof +L1"]
    G -->|no| U["Real data: descend with du, clean or grow"]
```

Notice that every branch starts from a measurement, not a guess. The same error message has at least four different causes, and each has a different fix. Deleting random large files is the wrong move in three of the four branches: it does nothing for inodes, nothing for space held by open files, and it may delete something you need.

Two smaller cases are worth knowing. **Disk quotas**, if enabled, limit a user or project below the filesystem size, and `quota` or `xfs_quota` reports them. The **ext4 root reserve** changes how "full" looks: `df` computes `Avail` and `Use%` from the space unprivileged users may use, so it shows 100% and 0 available while `Size` minus `Used` is still about 5%. Root processes can still write there; your service, running as its own user, cannot.

```anim
{
  "type": "terminal",
  "title": "Finding space that du cannot see",
  "frames": [
    { "lines": ["$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/nvme0n1p2  100G  100G     0 100% /"], "caption": "The filesystem reports 100 GiB used (simplified output)." },
    { "lines": ["$ sudo du -xh --max-depth=1 / 2>/dev/null | sort -h | tail -4", "3.1G    /usr", "8.4G    /home", "43G     /var", "55G     /"], "caption": "Walking every name finds only 55 GiB." },
    { "lines": ["$ sudo lsof +L1", "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NLINK NODE NAME", "orders 4121 orders 3w REG 259,2 48318382080 0 1311234 /var/log/orders/app.log (deleted)"], "caption": "A deleted 45 GiB log is still open by PID 4121, with zero links (spacing compressed)." },
    { "lines": ["$ sudo systemctl restart orders", "$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/nvme0n1p2  100G   55G   45G  55% /"], "caption": "Restarting the process closes the file and the kernel frees 45 GiB." }
  ]
}
```

Notice the gap between `df` and `du`. A gap that large almost always means deleted-but-open files. `du -x` stays on one filesystem, so other mounts do not confuse the total.

The steps in general:

1. `df -h` for bytes and `df -i` for inodes. Either at 100% blocks file creation.
2. If bytes are full, `sudo du -xh --max-depth=1 /path | sort -h` and descend into the biggest directory.
3. If `df` and `du` disagree by a lot, look for deleted open files: `sudo lsof +L1`, or without lsof, `sudo find /proc/*/fd -lname '*(deleted)'`. Restart the process, or truncate the file through its descriptor: `sudo truncate -s 0 /proc/4121/fd/3`.
4. If inodes are full, find the directory with the most entries: `sudo du --inodes -x --max-depth=1 / | sort -n | tail` (GNU coreutils 8.22 and later).
5. On ext4, if `df` shows 0 available but `Size` minus `Used` is about 5%, that is the root reserve. Unprivileged services are already out of space even though root is not.

Common culprits: logs written by apps outside the journal, the journal itself (`journalctl --disk-usage`), package caches (`sudo apt clean`, `sudo dnf clean all`), old container images, core dumps and forgotten backups.

## Worked example

A 100 GiB ext4 root filesystem on an API server. Alerts fire at 90%. Here is the investigation with numbers (illustrative, modelled on the opening).

**Step 1: bytes or inodes?** `df -h /` shows `Use% 100%`, and `df -i /` shows `IUse% 4%`. It is bytes.

**Step 2: walk the tree.** `du -xh --max-depth=1 /` totals 55 GiB, of which `/var` is 43 GiB. `df` says 100 GiB used. The 45 GiB gap points at deleted open files.

**Step 3: find the holder.** `sudo lsof +L1` shows PID 4121, the `orders` service, holding `/var/log/orders/app.log (deleted)` at 48,318,382,080 bytes, which is 45 GiB. Someone ran `rm` on the log, which removed the name but not the inode.

**Step 4: free it without a restart, if you must.** `sudo truncate -s 0 /proc/4121/fd/3` sets the file length to zero. The app keeps writing, and because the log is opened in append mode, new writes go to the new end. If the app did not open the file with `O_APPEND`, its writes continue at the old offset and the file becomes sparse, which still frees the blocks but looks odd. A restart is cleaner: `sudo systemctl restart orders`.

**Step 5: fix the cause.** The app logs to a file with no rotation. Move it to stdout so the journal captures it, with the journal capped by `SystemMaxUse=`. Or add a `logrotate` rule with `copytruncate` or a reopen signal.

**Step 6: check the arithmetic.** After the restart, `df` shows 55 GiB used, matching `du`.

```anim
{
  "type": "bars",
  "title": "What df and du report, in GiB",
  "unit": "GiB",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "df used", "value": 100 }, { "label": "du total", "value": 55 }], "caption": "df counts allocated blocks; du counts only files with names." },
    { "bars": [{ "label": "df used", "value": 100 }, { "label": "du total", "value": 55 }, { "label": "deleted, open", "value": 45 }], "highlight": ["deleted, open"], "caption": "lsof +L1 accounts for the 45 GiB gap." },
    { "bars": [{ "label": "df used", "value": 55 }, { "label": "du total", "value": 55 }, { "label": "deleted, open", "value": 0 }], "caption": "After the restart the inode is freed and the two numbers agree." }
  ]
}
```

Notice that the fix is confirmed by the numbers agreeing, not by the alert clearing. If they still disagree, something else is holding space.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| ext4 | Simple, can shrink offline, reserved root space | Fixed inode count | General-purpose servers, Debian and Ubuntu defaults |
| XFS | Scales to large files and volumes, dynamic inodes | Cannot shrink | RHEL family, large data volumes, many small files |
| LVM | Grow, move and snapshot volumes | One more layer to understand | On-premises servers, many volumes on few disks |
| Separate `/var` or data volume | A runaway log cannot fill root | More mounts to manage, size up front | Databases, logs, container storage |
| `noatime` | Fewer metadata writes | Tools relying on access times break | Busy data volumes |

Failure modes to plan for:

- **Missing disk at boot.** A data volume in fstab without `nofail` blocks the boot. Always add `nofail` for non-root disks on cloud VMs.
- **Read-only remount.** When ext4 detects corruption it may remount read-only, depending on the `errors=` mount option. Writes then fail with `Read-only file system`. Check `journalctl -k` for the reason before forcing anything.
- **Slow disk, not full disk.** A disk at 100% busy shows up as high I/O wait and processes stuck in the `D` state, not as an error. `iostat -x 1` (from the `sysstat` package on both families) shows per-device utilisation and latency. Lesson 9 shows how this inflates the load average.
- **Filled root from a side path.** Core dumps, a package cache or a forgotten debug log fill `/`. Put `/var` or app data on its own volume, and alert at 80 to 90%, not at 100%.

## Common mistakes

- **Deleting an open log with `rm`:** the space is not freed until the process closes it. Truncate it (`truncate -s 0 file`) or restart the process.
- **Checking only `df -h`:** inode exhaustion looks like a disk with free space. Run `df -i` too.
- **Using `/dev/sdb` in fstab:** device names can change between boots. Use `UUID=`.
- **No `nofail` on a data disk:** a detached volume stops the boot. Add `nofail`.
- **Making XFS volumes too large "just in case":** XFS cannot shrink. Start smaller and grow.
- **Running `du` without `-x`:** it crosses into other mounts and double counts. Add `-x` to stay on one filesystem.

## In an interview

The classic question is "a disk is full; walk me through it", often with a twist such as "`df` and `du` disagree" or "there is free space but writes fail".

A strong answer covers: checking bytes with `df -h` and inodes with `df -i`; finding large directories with `du -x`; deleted-but-open files and how to find them with `lsof +L1` or `/proc/*/fd`; freeing space by truncating or restarting; the 5% ext4 reserve; and the long-term fix (log rotation or the journal, separate volumes, alerts before 100%).

Likely follow-ups:

- **"Why does deleting a file not free space?"** `rm` removes a name. The inode and blocks are freed only when the link count is zero and no process has the file open.
- **"How would you add space to a cloud VM without downtime?"** Grow the volume, `growpart` the partition, then `resize2fs` or `xfs_growfs`. All three work while mounted.
- **"What is an inode?"** The on-disk record for a file: metadata and block locations, but not its name. Directories map names to inode numbers.

## Practice

1. A 200 GiB ext4 filesystem was created with the default ratio of one inode per 16 KiB. How many inodes does it have, and roughly how much space would that many 2 KiB files use?

> [!TIP]
> **Answer:** 200 GiB / 16 KiB = 13,107,200 inodes. Each 2 KiB file still takes a full 4 KiB block, so 13.1 million files use about 50 GiB. The filesystem would report about 25% full while being unable to create files.

2. `df -i /data` shows 100% and `df -h /data` shows 31%. The filesystem is XFS. What does that suggest?

> [!TIP]
> **Answer:** XFS allocates inodes dynamically, but only up to a maximum percentage of space set by `imaxpct` at creation, and inode chunks also need contiguous free space. Hitting it is rare. First find the directory with millions of files (`du --inodes -x`), clean it up, and consider raising `imaxpct` with `xfs_growfs -m`.

3. You add `/dev/nvme1n1 /data ext4 defaults 0 2` to fstab. Give two reasons this line could hurt you, and fix it.

> [!TIP]
> **Answer:** The device name can change when disks are added or reordered, so the wrong disk could mount at `/data`. And without `nofail`, a missing disk blocks the boot. Use `UUID=<from blkid> /data ext4 defaults,nofail 0 2`, then `sudo findmnt --verify` and `sudo mount -a`.

## Recap

- Storage is a stack: disk, partition table, partition, optional LVM, filesystem, mount point.
- A file is an inode; directory entries are names pointing at it. `rm` removes a name.
- Space is freed only when no names and no open descriptors remain; find holders with `lsof +L1`.
- ext4 fixes its inode count at creation; XFS allocates inodes as needed but cannot shrink.
- Use `UUID=` and `nofail` in fstab, then test with `findmnt --verify` and `mount -a`.
- For a full disk, check `df -h`, `df -i`, `du -x`, then compare `df` with `du`.

## Further reading

- [lsblk(8)](https://man7.org/linux/man-pages/man8/lsblk.8.html): listing block devices, filesystems and mount points.
- [fstab(5)](https://man7.org/linux/man-pages/man5/fstab.5.html): the six fields and how devices can be identified.
- [inode(7)](https://man7.org/linux/man-pages/man7/inode.7.html): what an inode holds and how links relate to it.
- [ext4 General Information](https://docs.kernel.org/admin-guide/ext4.html): ext4 features and mount options from the kernel documentation.
- [XFS documentation](https://docs.kernel.org/filesystems/xfs/index.html): XFS design and administration notes from the kernel documentation.
- [systemd.mount(5)](https://www.freedesktop.org/software/systemd/man/latest/systemd.mount.html): how fstab lines become mount units, and options such as `nofail`.
