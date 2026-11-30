---
title: "Filesystems, disks and storage"
subtitle: "Module 2: How Linux runs your code"
---

<!-- layout: title -->
# Filesystems, disks and storage
From a block device to a path, and what to do when it fills up.

???
In this lesson we follow storage from the raw disk up to the directory tree. Then we use that picture to diagnose three kinds of full disk: bytes, inodes, and space held by deleted files.

---

<!-- layout: numbers -->
# Two incidents, same error
- **100%** on `df`, but `du` finds only **55 GiB** of 100
- **45 GiB** held by a deleted log that is still open
- **30%** used, yet `No space left on device`
- **6.5 million** tiny files used every inode

???
Both incidents print No space left on device, and both confuse people. The first is space held by a file that was deleted while a process still had it open. The second is an ext4 filesystem that ran out of inodes, not bytes. These numbers are illustrative but the patterns are very common.

---

<!-- layout: diagram -->
# Storage is a stack
```mermaid
flowchart TD
    D["Disk /dev/nvme0n1"] --> P["GPT partition"]
    P --> L["Optional LVM volume"]
    L --> F["ext4 or XFS"]
    F --> M["Mounted at /"]
```
The path tells you nothing; the mount table tells you everything.

???
The kernel exposes the disk as a block device. A partition table splits it, LVM can pool and carve it, a filesystem organises it, and a mount attaches it to a directory. When something is wrong, find the layer that owns the question.

---

<!-- layout: bullets -->
# Reading the devices
- `lsblk`: the tree of disks, partitions and mounts
- `sda` SATA or SAS, `nvme0n1` NVMe, `vda` virtio
- Use **GPT** for anything new; MBR tops out at 2 TiB
- `lvs`, `vgs`, `pvs` when you see `TYPE lvm`

???
lsblk is the first command on an unfamiliar machine. Device names tell you the driver. GPT is the modern partition table. RHEL installs onto LVM by default, so learn the three LVM listing commands.

---

<!-- layout: section -->
# Filesystems and inodes
The name is not the file.

???
Inside the filesystem there is one idea that explains both incidents: a file is an inode, and directory entries are just names pointing at it. Once that clicks, both incidents become easy to reason about.

---

<!-- layout: diagram -->
# Names, inodes and open files
```mermaid
flowchart LR
    N1["Name: /var/log/app.log"] --> I["Inode: metadata, link count"]
    N2["Hard link elsewhere"] --> I
    FD["Open fd in PID 4121"] --> I
    I --> B["Data blocks"]
```
Freed only when links are zero and nothing has it open.

???
rm removes a name and decrements the link count. It does not touch open file descriptors. So a log deleted while the app still writes to it keeps all its blocks until the process closes it or exits.

---

<!-- layout: compare -->
# ext4 versus XFS
## ext4
- Default on Debian and Ubuntu
- Inode count fixed at mkfs time
- Can shrink, offline only
- 5% reserved for root
## XFS
- Default on the RHEL family
- Inodes allocated as needed
- Cannot shrink at all
- Scales to very large volumes

???
Both are journaling filesystems and both grow while mounted. ext4 has a fixed inode budget, which is why the second incident happens there. XFS cannot shrink, so size it conservatively and grow it later.

---

<!-- layout: numbers -->
# The ext4 inode budget
- **1 inode per 16 KiB** by default
- **65,536** inodes in a 1 GiB filesystem, measured
- **6.5 million** inodes in 100 GiB
- **25 GiB** used when every inode holds a 1 KiB file

???
We created a one gibibyte ext4 image and it had exactly sixty-five thousand five hundred thirty-six inodes. Scale that to a hundred gibibytes and you get six and a half million. Fill them with one kibibyte files, each using a four kibibyte block, and the disk is a quarter full but cannot create anything.

---

<!-- layout: code -->
# A safe fstab line
```text
# device                                  mountpoint type options                 dump pass
UUID=3f6b2c1e-8a47-4d2b-9a55-0c7e1f2b9d10 /data      xfs  defaults,noatime,nofail 0    0
```

???
Use the UUID from blkid, because device names can change between boots. Add nofail so a missing data disk does not drop the server into emergency mode. Then run daemon-reload, findmnt verify and mount minus a before you trust it.

---

<!-- layout: section -->
# Diagnosing a full disk
Bytes, inodes, then space you cannot see.

???
Three different things can make writes fail. Check them in this order, and let the numbers tell you which one it is.

---

<!-- layout: anim -->
# Finding space du cannot see

```anim
{
  "type": "terminal",
  "title": "Finding space that du cannot see",
  "frames": [
    { "lines": ["$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/nvme0n1p2  100G  100G     0 100% /"], "caption": "df: 100 GiB used (simplified output)." },
    { "lines": ["$ sudo du -xh --max-depth=1 / 2>/dev/null | sort -h | tail -2", "43G     /var", "55G     /"], "caption": "du finds only 55 GiB." },
    { "lines": ["$ sudo lsof +L1", "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NLINK NODE NAME", "orders 4121 orders 3w REG 259,2 48318382080 0 1311234 /var/log/orders/app.log (deleted)"], "caption": "A deleted 45 GiB log, still open (spacing compressed)." },
    { "lines": ["$ sudo systemctl restart orders", "$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/nvme0n1p2  100G   55G   45G  55% /"], "caption": "Restart closes it; 45 GiB comes back." }
  ]
}
```

???
df counts allocated blocks and says the disk is full. du walks names and finds only fifty-five gibibytes. lsof plus L one lists open files with zero links, and there is the forty-five gibibyte log. Restarting the service closes it and the numbers agree again.

---

<!-- layout: anim -->
# When df and du disagree

```anim
{
  "type": "bars",
  "title": "What df and du report, in GiB",
  "unit": "GiB",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "df used", "value": 100 }, { "label": "du total", "value": 55 }], "caption": "df counts blocks; du counts named files." },
    { "bars": [{ "label": "df used", "value": 100 }, { "label": "du total", "value": 55 }, { "label": "deleted, open", "value": 45 }], "highlight": ["deleted, open"], "caption": "Deleted open files explain the gap." },
    { "bars": [{ "label": "df used", "value": 55 }, { "label": "du total", "value": 55 }, { "label": "deleted, open", "value": 0 }], "caption": "After the restart they agree." }
  ]
}
```

Confirm the fix by the numbers agreeing, not by the alert clearing.

???
A large gap between df and du almost always means deleted open files. After you free them, the two numbers should match. If they do not, something else is still holding space, perhaps another process or a mount hidden under a directory.

---

<!-- layout: bullets -->
# The full-disk checklist
- `df -h` for bytes, `df -i` for inodes
- `du -xh --max-depth=1` and descend
- `lsof +L1` or `/proc/*/fd` for deleted files
- `truncate -s 0` the file, or restart the process
- Remember ext4's 5% root reserve

???
Run these in order. The x flag on du keeps it on one filesystem. If lsof is not installed, find over slash proc slash star slash fd with lname deleted gives the same answer.

---

<!-- layout: bullets -->
# Growing a cloud disk online
- Grow the volume in the provider
- `growpart /dev/nvme0n1 2` grows the partition
- `resize2fs` for ext4, `xfs_growfs /` for XFS
- All three work while mounted

???
Growing storage is bottom-up: volume, partition, filesystem. growpart is in cloud-guest-utils on Debian and cloud-utils-growpart on Fedora. With LVM, add pvresize and lvextend between the partition and filesystem steps.

---

<!-- layout: quiz -->
# `df -h` shows 30% used but writes fail with ENOSPC. Check what next?
- `du -sh /`
- `df -i` (correct)
- `lsblk`
- `free -h`

???
Free bytes with failing writes points at inodes. df minus i shows inode use. If it is at one hundred percent, find the directory with the most files using du with the inodes flag.

---

<!-- layout: recap -->
# Recap
- Disk, partition, LVM, filesystem, mount: ask the right layer
- `rm` removes a name; open files keep their blocks
- ext4 inodes are fixed; XFS cannot shrink
- fstab: `UUID=` and `nofail`, then `findmnt --verify`
- Full disk: `df -h`, `df -i`, `du -x`, `lsof +L1`

???
That is storage from the device to the path. Next lesson we look at memory and CPU: load average, the page cache, swap and the OOM killer.
