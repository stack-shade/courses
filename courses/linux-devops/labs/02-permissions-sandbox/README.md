---
title: "Permissions in a sandbox"
slug: "02-permissions-sandbox"
number: 2
afterLesson: "04-users-permissions-and-sudo"
summary: "Predict what each file mode, directory mode and umask allows, then test every prediction on files in a throwaway directory, without sudo."
estimatedMinutes: 30
status: "review"
---

## Goal

The nine permission bits look simple until a directory is involved. In this lab you predict, then test, 15 permission checks and 4 umask values. You will:

- see what `r`, `w` and `x` mean for a file, and that they mean something different for a directory;
- learn why you can delete a read-only file, and why you sometimes cannot delete a directory you own;
- compute the mode of new files from the umask;
- break a directory tree with `chmod -R` and repair it with the capital `X` trick.

Every experiment runs as your normal user on files the script has just created in a `mktemp -d` directory. Nothing outside that directory changes, and the directory is removed when the script exits.

This lab goes with [Users, permissions and sudo](../../lessons/04-users-permissions-and-sudo/index.md).

## Setup

You need bash 4 or newer and coreutils. Do **not** run this lab as root or with `sudo`: root skips read and write permission checks, so the results would be wrong. The script refuses to run as root.

```bash
cd courses/linux-devops/labs/02-permissions-sandbox
chmod +x sandbox.sh break_it.sh
./sandbox.sh --help
```

A quick reminder of how a mode is written:

| Octal | Symbolic | On a file | On a directory |
|---|---|---|---|
| 4 | `r` | read the contents | list the names inside |
| 2 | `w` | change the contents | create, delete or rename entries inside |
| 1 | `x` | run it as a program | enter it and reach entries by name |

A mode like `640` is three digits: owner, group, others. `6` is `4+2` (`rw-`), `4` is `r--` and `0` is `---`.

> [!NOTE]
> On macOS, use `bash sandbox.sh` with a bash 4+ from Homebrew. The script prints modes with GNU `stat -c` on Linux and falls back to BSD `stat -f` on macOS. The error message text in the last column differs between the two systems, but allowed and denied are the same.

## Steps

1. **Predict first.** Print the experiments without results. Write down "allowed" or "denied" for each, and the mode of each new file and directory.

   ```bash
   ./sandbox.sh --quiz
   ```

   ```text
   sandbox: /tmp/tmp.9f3W4hM3YI   user: you   uid: 1000

   == Files (you are the owner)
    1. read a 644 file                              allowed or denied?
    2. append to a 644 file                         allowed or denied?
   ...
   15. delete a 444 file in a 700 dir               allowed or denied?

   == umask: the bits removed from new files (666) and directories (777)
       umask 022: new file = ?   new directory = ?
   ...
   ```

2. **Run the file experiments.**

   ```bash
   ./sandbox.sh
   ```

   ```text
   == Files (you are the owner)
    1. read a 644 file                              allowed  hello
    2. append to a 644 file                         allowed
    3. append to a 444 file                         DENIED   f.txt: Permission denied
    4. read a 000 file                              DENIED   cat: f.txt: Permission denied
    5. chmod a 000 file back to 600                 allowed  hello
    6. ./run.sh when mode is 644                    DENIED   ./run.sh: Permission denied
    7. sh run.sh when mode is 644                   allowed  script ran
    8. ./run.sh when mode is 755                    allowed  script ran
   ```

   Rows 3 and 4: the owner is not special when it comes to reading and writing. If the owner bits say no, the kernel says no, even for your own file. Row 5: the owner can always run `chmod`, so a mode never locks the owner out for good. Rows 6 and 7: the `x` bit only matters when the kernel runs the file. `sh run.sh` runs the program `sh`, which merely *reads* `run.sh`, so only `r` is needed.

3. **Read the directory experiments.** They are in the same output, under `== Directories`.

   ```text
   == Directories
    9. list a 700 directory                         allowed  known.txt
   10. list a 300 directory (-wx)                   DENIED   ls: cannot open directory 'd': Permission denied
   11. read d/known.txt when d is 300               allowed  inside
   12. create d/new.txt when d is 500               DENIED   touch: cannot touch 'd/new.txt': Permission deni
   13. list a 600 directory (rw-)                   allowed  known.txt
   14. read d/known.txt when d is 600               DENIED   cat: d/known.txt: Permission denied
   15. delete a 444 file in a 700 dir               allowed  deleted
   ```

   A directory is a list of names. `r` lets you read the list (row 13), `x` lets you use a name to reach the file (row 11), and `w` lets you change the list. With `x` and no `r` (row 10 and 11) you can open a file only if you already know its name. With `r` and no `x` (rows 13 and 14) you can see the names but open none of them. Row 15 surprises many people: deleting a file removes a name from the directory, so it needs `w` on the directory, not on the file.

4. **Check the umask results.**

   ```text
   == umask: the bits removed from new files (666) and directories (777)
       umask 022: new file = -rw-r--r-- 644 new directory = drwxr-xr-x 755
       umask 002: new file = -rw-rw-r-- 664 new directory = drwxrwxr-x 775
       umask 077: new file = -rw------- 600 new directory = drwx------ 700
       umask 027: new file = -rw-r----- 640 new directory = drwxr-x--- 750
   ```

   Programs usually ask for `666` for a new file and `777` for a new directory. The umask removes bits from that request: `666` minus `022` is `644`. (Strictly it is a bitwise "AND NOT", which equals subtraction here because every umask bit is also set in the request.) The umask is set per process and inherited by children. The script sets it inside a subshell `( ... )`, so your own shell's umask does not change. Run `umask` in your shell to see yours.

5. **Keep a sandbox to explore by hand.** `--keep` leaves the directory in place and prints its path.

   ```bash
   ./sandbox.sh --keep | tail -1
   ls -l /tmp/tmp.XXXXXXXXXX        # use the path printed above
   rm -rf /tmp/tmp.XXXXXXXXXX       # remove it when you are done
   ```

   ```text
   kept: /tmp/tmp.Ab12Cd34Ef
   ```

   Before keeping it, the script gives you back `rwx` on every directory, so `rm -rf` works. File modes stay as the experiments left them. Only delete the exact path that was printed.

## Break it

`break_it.sh` runs each failure in its own temporary directory.

1. **A directory you own but cannot delete.**

   ```bash
   ./break_it.sh 1
   ```

   ```text
   == 1. You own it, but you cannot delete it
   $ chmod 555 build/cache
     (exit status 0)
   $ rm -rf build
     rm: cannot remove 'build/cache/a.o': Permission denied
     rm: cannot remove 'build/cache/b.o': Permission denied
     (exit status 1)
   ...
   $ chmod u+w build/cache && rm -rf build && echo removed
     removed
   ```

   Removing `a.o` edits the list of names in `build/cache`, and that directory has no `w` bit. Build tools and package caches sometimes create read-only directories, which is why `rm -rf` of a cache can fail. `chmod -R u+w` first, then delete.

2. **`chmod -R 644` on a directory tree.**

   ```bash
   ./break_it.sh 2
   ```

   ```text
   $ chmod -R 644 site
     chmod: cannot access 'site/css': Permission denied
     chmod: cannot access 'site/index.html': Permission denied
     (exit status 1)
   $ cat site/css/main.css
     cat: site/css/main.css: Permission denied
   $ ls -l site
     ls: cannot access 'site/css': Permission denied
     ...
     d????????? ? ? ? ?            ? css
     -????????? ? ? ? ?            ? index.html
   ...
   $ chmod u+x site && chmod -R u=rwX,go=rX site
     (exit status 0)
     site/css now: drwxr-xr-x 755   site/index.html now: -rw-r--r-- 644
   ```

   `644` has no `x`, so the directory `site` can no longer be entered. `chmod` changes `site` first and then cannot reach its children. `ls -l` can still read the names (`r`) but cannot look up their details, so it prints `?`. The fix uses capital `X`: "add `x` only to directories and to files that already have an `x` bit". (The `ls -l` question-mark output is from GNU ls. macOS prints the errors but formats them differently.)

3. **`umask 000` and a secrets file.**

   ```bash
   ./break_it.sh 3
   ```

   ```text
   $ (umask 000; echo 'API_KEY=example' > secrets.env)
     secrets.env: -rw-rw-rw- 666
   $ (umask 077; echo 'API_KEY=example' > secrets2.env)
     secrets2.env: -rw------- 600
   ```

   With `umask 000` every user on the machine can read and change the file. Services that write secrets or keys should set a strict umask (`077`) before they create the file, rather than `chmod` afterwards: between the create and the `chmod` there is a short window where the file is open to everyone.

## Questions

1. Why can you delete a file with mode `444` that you cannot write to?
2. A web server runs as user `www`. It must serve `/srv/site/index.html`. Which permission does `www` need on `/srv`, on `/srv/site` and on the file?
3. With umask `027`, what mode does a new file get, and what mode does a new directory get? Who in the group can do what?
4. Why does `sh run.sh` work when `./run.sh` fails?
5. Your teammate "fixed" a permissions problem with `chmod -R 777`. What risks did that create?

## Solution notes

1. Deleting removes a name from a directory. The kernel checks `w` and `x` on the directory, not anything on the file. (On a directory with the sticky bit, such as `/tmp`, you must also own the file or the directory. That is why other users cannot delete your files in `/tmp`.) `rm` without `-f` asks before removing a write-protected file, but that is a courtesy from `rm`, not a kernel check.
2. `x` on `/srv` and on `/srv/site` (to pass through by name) and `r` on `index.html`. It does not need `r` on the directories unless it must list them, for example to generate an index page.
3. Files: `666` minus `027` gives `640` (`rw-r-----`). Directories: `777` minus `027` gives `750` (`rwxr-x---`). Group members can read files and enter and list directories but not change anything. Others get nothing.
4. The kernel checks `x` when it is asked to run `./run.sh` itself. With `sh run.sh` the kernel runs `/bin/sh`, which is executable, and `sh` opens `run.sh` as a normal file, which only needs `r`. So removing `x` is not a security control for scripts.
5. Every user and every compromised service on the machine can now change those files, including scripts that something later runs, which is a direct path to running code as another user. Files that should never be executable became executable. The right fix is to find which user needs which access and grant just that, with ownership (`chown`), groups or `u=rwX,go=rX`.

Further reading:

- [GNU Coreutils: file permissions](https://www.gnu.org/software/coreutils/manual/html_node/File-permissions.html): symbolic modes, capital `X` and numeric modes.
- [chmod(1) and umask(2) man pages](https://man7.org/linux/man-pages/): the Linux man-pages project.
- [path_resolution(7)](https://man7.org/linux/man-pages/man7/path_resolution.7.html): how the kernel checks search (`x`) permission on each directory of a path.
