---
title: "The shell, files and pipes"
slug: "02-the-shell-and-files"
number: 2
module: "command-line"
summary: "Navigation, file operations, globbing and quoting, pipes, redirection and getting help."
objectives:
  - "Move around the filesystem and manipulate files safely"
  - "Predict how the shell expands globs, variables and quotes before a command runs"
  - "Combine commands with pipes and redirection, including stderr"
  - "Find help with man pages, --help and type"
prerequisites: ["01-what-linux-is"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "GNU Bash Reference Manual"
    url: "https://www.gnu.org/software/bash/manual/bash.html"
  - title: "GNU Coreutils manual"
    url: "https://www.gnu.org/software/coreutils/manual/coreutils.html"
  - title: "glob(7): globbing pathnames (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/glob.7.html"
  - title: "pipe(7): overview of pipes and FIFOs (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/pipe.7.html"
  - title: "man-pages(7): conventions and sections of the manual (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/man-pages.7.html"
---

## Why this matters

It is 02:00 and an alert says the root disk on a web server is at 97%. The app writes logs to `/var/log/app/`, there are 40 GB of them, and when the disk hits 100% the app will fail to write and start returning errors. You have minutes.

You need to answer three questions fast: what is using the space, which files are safe to delete, and how to delete exactly those files and nothing else. A graphical file manager does not exist on the server. The shell is all you have.

The shell is also where small mistakes get expensive. Consider this cleanup line:

```bash
rm -rf "$LOG_DIR"/*
```

If `LOG_DIR` is empty because of a typo, the shell expands the pattern to `/*`, and `rm` starts deleting the whole filesystem. The command you typed and the command that ran were different, because the shell rewrote it first.

This lesson teaches you to move around, manage files, and connect commands into pipelines, and above all to predict exactly what the shell will do with the line you type.

## Mental model

The shell is a translator that sits between you and the kernel. You type a line of text. The shell rewrites it, then asks the kernel to run a program with a list of arguments and three open channels.

```mermaid
flowchart LR
    T["You type a line"] --> P["Split into words"]
    P --> E["Expand: ~, $VAR, globs"]
    E --> Q["Remove quotes"]
    Q --> R["Set up redirections and pipes"]
    R --> X["Run program with argv"]
    X --> O["stdout fd 1, stderr fd 2"]
```

Notice that the program never sees your original line. `ls *.log` does not receive the text `*.log`. The shell finds the matching files first and hands `ls` a list such as `app.log error.log`. If you understand the expansion steps, you can predict every command. If you do not, the shell will surprise you.

Every program also starts with three **file descriptors**, small numbers the kernel uses to identify open files:

- **0, standard input (stdin):** where the program reads input. By default, your keyboard.
- **1, standard output (stdout):** where normal output goes. By default, your terminal.
- **2, standard error (stderr):** where error messages go. Also your terminal by default.

Pipes and redirection are just ways to point those three numbers somewhere else before the program starts.

## Moving around and looking

### Paths

Every process has a **current working directory**. `pwd` prints it and `cd` changes it.

- An **absolute path** starts at the root: `/var/log/nginx`.
- A **relative path** starts from the current directory: `logs/app.log`.
- `.` is the current directory, `..` is its parent, `~` is your home directory, and `cd -` returns to the previous directory.

### Listing

`ls` lists a directory. The flags you will use daily:

```bash
ls -l        # long format: permissions, owner, size, time
ls -la       # include hidden files (names starting with .)
ls -lh       # human-readable sizes (K, M, G)
ls -lt       # newest first
ls -ld /tmp  # the directory itself, not its contents
```

A long listing on a real system:

```text
-rw-rw-r--  1 dev dev    0 Nov 30 18:13 app.log
-rw-rw-r--  1 dev dev    0 Nov 30 18:13 my file.txt
-rw-rw-r--  1 dev dev   54 Nov 30 18:13 out.txt
```

From left to right: type and permissions (lesson 4), link count, owner, group, size in bytes, modification time and name.

For details on one file, `stat` shows everything the filesystem stores about it, including its **inode** number, the internal ID the filesystem uses for the file:

```bash
stat notes.txt
```

```text
  File: notes.txt
  Size: 0         	Blocks: 0          IO Block: 4096   regular empty file
Device: 803h/2051d	Inode: 168560368   Links: 1
Access: (0664/-rw-rw-r--)  Uid: ( 1000/     dev)   Gid: ( 1000/     dev)
```

`file` guesses what a file contains by reading its first bytes, not its name. `file /usr/bin/ls` reports an ELF 64-bit executable; `file report.pdf` might reveal it is actually HTML.

### Finding files and space

Two commands answer most "where is it?" questions:

```bash
find /var/log -name '*.gz' -mtime +7     # .gz files modified more than 7 days ago
du -xh --max-depth=1 /var | sort -h      # size of each directory under /var
df -h                                    # free space per mounted filesystem
```

`du -x` stays on one filesystem, so it does not wander into `/proc` or a network mount. `sort -h` understands human sizes like `2.1G` and `512M`.

## Working with files safely

### The core commands

| Command | Does | Safer habit |
|---|---|---|
| `mkdir -p a/b/c` | Creates directories, including parents | `-p` also makes it a no-op if they exist |
| `cp src dst` | Copies a file | `cp -i` asks before overwriting; `-r` for directories; `-a` keeps permissions and times |
| `mv src dst` | Moves or renames | `mv -i` asks before overwriting; `-n` never overwrites |
| `rm file` | Deletes a file | There is no recycle bin. `rm -i` asks first |
| `rm -r dir` | Deletes a directory tree | List it first with `ls` or `find` |
| `ln -s target link` | Creates a symbolic link | Check with `ls -l` that it points where you think |
| `touch file` | Creates an empty file or updates its time | |

The `-v` (verbose) flag on `cp`, `mv` and `rm` prints each action, which is useful in scripts and when you are unsure:

```text
$ cp -v notes.txt a/
'notes.txt' -> 'a/notes.txt'
$ mv -v notes.txt a/b/
renamed 'notes.txt' -> 'a/b/notes.txt'
$ rm -v a/notes.txt
removed 'a/notes.txt'
```

### Names, inodes and links

A file name is not the file. A directory is a list of names, and each name points to an **inode**, the record that holds the file's size, owner, permissions and the location of its data. That design explains two kinds of link and one surprise about deleting.

```mermaid
flowchart LR
    N1["name: app.conf"] --> I["inode 4211: data and metadata"]
    N2["hard link: app.conf.hard"] --> I
    S["symlink: current.conf"] -->|"stores the path app.conf"| N1
```

Notice the difference in what each link points to. A **hard link** (`ln app.conf app.conf.hard`) is a second name for the same inode. Both names are equal; the data stays until the last name is removed and no process has the file open. A **symbolic link** (`ln -s app.conf current.conf`) is a tiny file that stores a path. If you delete or rename `app.conf`, the symlink breaks and points at nothing.

Two practical consequences follow. First, `rm` removes a name, not the data. If a process still has the file open, the space is only freed when that process closes it, which matters in the worked example below. Second, deployments often switch versions by repointing a symlink, for example `current -> releases/2026-11-30`, because `ln -sfn` can change what one path means without copying files. Hard links cannot cross filesystems or point at directories; symlinks can do both.

### Deleting without regret

> [!WARNING]
> `rm -rf` deletes recursively and never asks. There is no undo. Before you run it, run the same path with `ls` or `find ... -print` and read the list. Never build its path from a variable that might be empty.

Practical rules:

- **Preview, then act.** Run `find /var/log/app -name '*.log.*' -mtime +14 -print`, read the list, then rerun with `-delete` in place of `-print`.
- **Guard variables.** In bash, `"${LOG_DIR:?}"` stops with an error if the variable is unset or empty: `rm -rf -- "${LOG_DIR:?}"/*`. Lesson 6 covers this in depth.
- **End options with `--`.** A file named `-rf` would be read as flags. `rm -- -rf` treats everything after `--` as a file name.
- **Prefer moving to deleting** when you are not sure: `mv` the files into a holding directory, check the app, then delete.

## How the shell expands a line

### Globs

**Globbing** is the shell matching file names against patterns:

| Pattern | Matches | Example |
|---|---|---|
| `*` | Any string, including empty | `*.log` matches `app.log`, `error.log` |
| `?` | Exactly one character | `app.log.?` matches `app.log.1` but not `app.log.10` |
| `[abc]`, `[0-9]` | One character from the set or range | `app.log.[1-3]` |
| `{a,b}` | Brace expansion: each word, whether or not files exist | `cp app.conf{,.bak}` copies to `app.conf.bak` |

Two details catch people. First, `*` does not match names starting with a dot, so `rm *` leaves `.env` behind. Second, if a glob matches nothing, bash leaves it as literal text:

```bash
echo *.log
echo *.LOG
```

```text
app.log error.log
*.LOG
```

So `rm *.LOG` would try to delete a file literally named `*.LOG` and print an error, rather than silently do nothing. (Bash options `nullglob` and `failglob` change this; the default is to keep the pattern.)

### Variables and quotes

The shell also expands variables (`$HOME`, `$LOG_DIR`) and command substitutions (`$(date +%F)`). After expansion, unquoted results are **split on whitespace** into separate words and then globbed again. Quotes control this:

- **Single quotes** `'...'` keep everything literal. `'$HOME'` stays `$HOME`.
- **Double quotes** `"..."` expand `$variables` and `$(commands)` but stop word splitting and globbing.
- **No quotes** means expand, split and glob.

Here is what happens to a file called `my file.txt`, as seen by `rm`:

```anim
{
  "type": "array",
  "title": "Arguments rm receives",
  "frames": [
    { "values": ["rm", "$f"], "highlight": [1], "caption": "You type rm $f, where f holds the name my file.txt." },
    { "values": ["rm", "my", "file.txt"], "highlight": [1, 2], "caption": "Unquoted, the value splits on the space into two arguments." },
    { "values": ["rm", "my", "file.txt"], "muted": [1, 2], "caption": "rm looks for files named my and file.txt, and fails or deletes the wrong files." },
    { "values": ["rm", "\"$f\""], "highlight": [1], "caption": "Now you type rm \"$f\" with double quotes." },
    { "values": ["rm", "my file.txt"], "done": [1], "caption": "Quoted, the value stays one argument and rm deletes the right file." }
  ]
}
```

Notice that `rm` itself is innocent. The shell decided how many arguments it got. The rule is simple: **quote every variable** unless you specifically want splitting.

You can always preview an expansion by putting `echo` in front of a command. `echo rm -rf "$LOG_DIR"/*` shows the exact arguments without running anything.

## Pipes and redirection

### Redirection

**Redirection** points a file descriptor at a file before the program runs:

| Syntax | Effect |
|---|---|
| `cmd > file` | stdout to `file`, truncating it first |
| `cmd >> file` | stdout appended to `file` |
| `cmd < file` | stdin read from `file` |
| `cmd 2> file` | stderr to `file` |
| `cmd > file 2>&1` | stdout to `file`, then stderr to wherever stdout now points |
| `cmd &> file` | bash shorthand for the line above |
| `cmd 2> /dev/null` | discard errors |

The order of `2>&1` matters, because the shell applies redirections left to right. `2>&1` means "make fd 2 a copy of what fd 1 is *right now*".

```bash
ls nosuch > out.txt 2>&1   # both stdout and stderr go to out.txt
ls nosuch 2>&1 > out.txt   # stderr still goes to the terminal
```

In the second line, fd 2 copied fd 1 while fd 1 still pointed at the terminal. Only afterwards did fd 1 move to the file.

> [!WARNING]
> `>` truncates the target before the command runs. `sort data.txt > data.txt` empties `data.txt` before `sort` reads it, and you lose the data. Write to a new file and rename it, or use `sort -o data.txt data.txt`, which GNU sort handles safely.

### Pipes

A **pipe** `|` connects stdout of one program to stdin of the next. The kernel creates a small in-memory buffer between them, and both programs run at the same time. The writer blocks when the buffer is full, and the reader blocks when it is empty.

```mermaid
flowchart LR
    A["du -xh --max-depth=1 /var"] -->|"stdout to stdin"| B["sort -h"]
    B -->|"stdout to stdin"| C["tail -n 5"]
    C --> T["Terminal"]
    A -.->|"stderr"| T
```

Notice that stderr skips the pipe and goes straight to the terminal. That is deliberate: errors stay visible even when output is being processed. If you want errors in the pipeline too, use `2>&1 |` (or `|&` in bash).

Useful pieces for pipelines:

- `tee file` writes its input to a file and also passes it on: `make 2>&1 | tee build.log`.
- `wc -l` counts lines: `ls /etc | wc -l`.
- `head -n 20` and `tail -n 20` keep the first or last lines; `tail -f` follows a growing log.
- `xargs` turns input lines into arguments: `find . -name '*.tmp' -print0 | xargs -0 rm --`.

### Exit status

Every command returns an **exit status**, a number from 0 to 255. Zero means success; anything else is failure. The shell stores the last one in `$?`.

```text
$ ls nosuch
ls: cannot access 'nosuch': No such file or directory
$ echo $?
2
```

`&&` runs the next command only on success, and `||` only on failure: `mkdir -p backup && cp app.conf backup/`. In a pipeline, `$?` is the status of the *last* command only, so `false | true` reports success. Bash's `set -o pipefail` makes the pipeline fail if any part fails; lesson 6 uses it in every script.

## Getting help

You will not remember every flag. Know where to look:

- **`man ls`** opens the manual page. Press `/` to search, `n` for the next match, `q` to quit.
- **Manual sections** separate topics with the same name: section 1 is user commands, 2 is system calls, 3 is library functions, 5 is file formats, 7 is overviews, and 8 is admin commands. `man 5 passwd` describes the `/etc/passwd` file; `man 1 passwd` describes the command.
- **`man -k keyword`** (same as `apropos`) searches page descriptions.
- **`ls --help`** prints a short summary for most GNU tools.
- **`help cd`** documents bash builtins, which have no separate man page.
- **`type -a name`** shows whether a name is a builtin, alias, function or file, and every match on your `PATH`:

```text
$ type -a echo
echo is a shell builtin
echo is /usr/bin/echo
```

Minimal container images often leave out man pages. In that case, read the same pages online at man7.org or in the GNU manuals.

## Worked example

Back to the 02:00 alert. The root filesystem is at 97%, and you suspect logs. The plan: find the space, preview what to delete, delete exactly that, and confirm.

```anim
{
  "type": "terminal",
  "title": "Free disk space safely",
  "frames": [
    { "lines": ["$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/vda1        50G   49G  1.6G  97% /"], "caption": "The root filesystem has 1.6 GB left of 50 GB. (Illustrative output.)" },
    { "lines": ["$ sudo du -xh --max-depth=1 /var | sort -h | tail -n 3", "2.1G\t/var/cache", "41G\t/var/log", "44G\t/var"], "caption": "/var/log holds 41 GB, so drill into it next." },
    { "lines": ["$ sudo du -xh --max-depth=1 /var/log | sort -h | tail -n 2", "40G\t/var/log/app", "41G\t/var/log"], "caption": "Almost all of it is the app's log directory." },
    { "lines": ["$ sudo find /var/log/app -name 'app.log.*' -mtime +7 -print | wc -l", "35"], "caption": "Preview: 35 rotated logs are older than seven days." },
    { "lines": ["$ sudo find /var/log/app -name 'app.log.*' -mtime +7 -delete", "$ df -h /", "Filesystem      Size  Used Avail Use% Mounted on", "/dev/vda1        50G   21G   30G  42% /"], "caption": "Delete exactly the previewed files. The disk drops to 42%." }
  ]
}
```

Notice that the delete command is the preview command with `-print` swapped for `-delete`. You never typed a path by hand at the dangerous step.

Step by step, with the numbers:

1. **Measure.** `df -h /` shows 49 GB used of 50 GB. At an illustrative 2 GB of new logs per hour, you have under an hour.
2. **Locate.** `du -xh --max-depth=1 /var | sort -h | tail -n 3` lists the biggest directories last. `/var/log` is 41 GB. One more level shows `/var/log/app` at 40 GB.
3. **Preview.** `find /var/log/app -name 'app.log.*' -mtime +7 -print` lists rotated logs (the current file is `app.log`, without a suffix) modified more than seven days ago. Pipe to `wc -l` for a count, then look at a few with `| head`.
4. **Check for open files.** A file a process still has open does not free its space when deleted. The current `app.log` is open; the old rotated ones should not be. After deleting, `sudo lsof +L1` lists any deleted files that a process still holds open.
5. **Delete.** Rerun the same `find` with `-delete`.
6. **Confirm and fix the cause.** `df -h /` shows 42%. The real fix is log rotation with a retention limit, which lesson 7 covers with logrotate and the systemd journal.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Globs (`rm *.log`) | Short, fast to type | Silent mismatch with dotfiles; literal pattern if nothing matches; argument list limit on huge directories | Interactive work in a directory you can see |
| `find ... -delete` | Precise filters by name, age, size; previewable; no argument limit | Longer to type; `-delete` placement matters | Cleanup by age or pattern, scripts, cron jobs |
| `find -print0 \| xargs -0` | Handles any file name, batches arguments | One more moving part | Running a command other than delete on many files |
| `> file` | Simple capture | Truncates first; errors are lost unless `2>&1` | Writing a new output file |
| `tee` | Watch output and save it | Hides the first command's exit status unless `pipefail` is on | Long builds and deploys you want to watch and keep |

Failure modes to plan for:

- **Empty variable in a path.** `rm -rf "$DIR"/*` with an empty `DIR` becomes `rm -rf /*`. Use `${DIR:?}`.
- **"Argument list too long".** A glob matching hundreds of thousands of files exceeds the kernel's limit on arguments. Use `find` instead.
- **Space not freed after delete.** A process still holds the file open. Restart or signal the process so it reopens its log, or truncate with `: > file` instead of deleting.
- **Pipeline hides a failure.** Without `pipefail`, a failed first stage is ignored if the last stage succeeds.

## Common mistakes

- **Unquoted variables:** names with spaces split into several arguments and globs expand unexpectedly. Write `"$var"` every time.
- **Running `rm -rf` without a preview:** a wrong path deletes data with no undo. Run `ls` or `find -print` with the same path first.
- **Redirecting into the file you are reading:** `cmd file > file` empties the file before `cmd` reads it. Write to a temporary file and `mv` it into place.
- **Putting `2>&1` before `>`:** stderr still goes to the terminal. Write `> file 2>&1`, or `&> file` in bash.
- **Deleting a log a process has open:** `df` shows no space freed. Truncate it with `: > app.log` or have the app reopen its logs.
- **Assuming `*` matches dotfiles:** `.env` and `.git` are skipped. List them with `ls -a`.

## In an interview

DevOps and SRE interviews often include a live shell exercise: "the disk is full, find out why", "count the errors in this log", or "what does `2>&1` do?" Backend interviews ask about pipes and exit codes when discussing scripts and CI jobs.

A strong answer shows the expansion order (the shell expands globs and variables before the program runs), the three standard file descriptors, why redirection order matters, and safe habits: quoting variables, previewing deletes with `find -print`, using `--`, and `${var:?}` in scripts. Mentioning that deleted-but-open files keep their space is a common bonus point.

Likely follow-ups:

- **"What is the difference between `>` and `>>`?"** `>` truncates the file first and `>>` appends. Both create the file if it is missing.
- **"`df` says the disk is full but `du` finds much less. Why?"** Usually files that were deleted while a process still had them open. `lsof +L1` lists them. Restarting or signalling the process releases the space.
- **"Why might `ls | grep foo` be a bad idea in a script?"** Parsing `ls` output breaks on unusual file names. Use a glob (`*foo*`) or `find -name '*foo*'`.

## Practice

1. A directory contains `a.txt`, `b.txt` and `.hidden.txt`. What does `echo *.txt` print? What does `echo *.md` print?

> [!TIP]
> **Answer:** `echo *.txt` prints `a.txt b.txt`, because `*` skips names that start with a dot. `echo *.md` prints `*.md` literally, because bash leaves an unmatched glob unchanged by default.

2. You run `./backup.sh > backup.log 2>&1` and later `./backup.sh 2>&1 > backup.log`. Where do the error messages go in each case?

> [!TIP]
> **Answer:** In the first, both stdout and stderr go to `backup.log`. In the second, `2>&1` copies stdout while it still points to the terminal, so errors appear on screen and only normal output goes to the file.

3. Write a safe command to delete `.tmp` files older than three days under `/srv/build`, and the command you would run first.

> [!TIP]
> **Answer:** Preview with `find /srv/build -name '*.tmp' -mtime +3 -print`, read the list, then run `find /srv/build -name '*.tmp' -mtime +3 -delete`. The quotes stop the shell from expanding `*.tmp` in the current directory.

## Recap

- The shell rewrites your line (variables, globs, quotes) before the program runs; preview with `echo`.
- Every process starts with stdin (0), stdout (1) and stderr (2).
- Quote every variable: `"$var"` keeps it as one argument.
- `rm -rf` has no undo: preview with `ls` or `find -print`, guard variables with `${var:?}`, end options with `--`.
- Redirections apply left to right: `> file 2>&1` captures both streams.
- Pipes run programs concurrently and connect stdout to stdin; stderr skips the pipe.
- Exit status 0 means success; `&&`, `||` and `pipefail` build on it.
- `man`, `man -k`, `--help`, `help` and `type -a` answer most questions without a browser.

## Further reading

- [GNU Bash Reference Manual](https://www.gnu.org/software/bash/manual/bash.html): the "Shell Expansions" and "Redirections" sections define exactly what the shell does to your line.
- [GNU Coreutils manual](https://www.gnu.org/software/coreutils/manual/coreutils.html): every flag of `ls`, `cp`, `mv`, `rm`, `du`, `df`, `sort` and friends.
- [glob(7)](https://man7.org/linux/man-pages/man7/glob.7.html): the pattern rules for `*`, `?` and `[...]`.
- [pipe(7)](https://man7.org/linux/man-pages/man7/pipe.7.html): how pipes buffer and block between processes.
- [man-pages(7)](https://man7.org/linux/man-pages/man7/man-pages.7.html): the manual sections and what each covers.
