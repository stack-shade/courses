---
title: "Write robust bash scripts"
slug: "04-robust-bash-scripts"
number: 4
afterLesson: "06-shell-scripting"
summary: "Run a fragile backup script against spaces in names, a missing directory and failed commands, watch it report success while deleting the wrong files, then compare it with a strict-mode version and break strict mode three ways."
estimatedMinutes: 30
status: "review"
---

## Goal

A shell script that works on your test folder can still destroy data on the first odd input. In this lab you run two scripts that do the same job: back up `*.log` files, count `ERROR` lines, and delete `*.tmp` scratch files. You will:

- watch `fragile.sh` exit with status 0 after copying nothing and deleting a file it should never touch;
- see which line of `robust.sh` prevents each failure: strict mode, quoting, globs instead of `ls`, argument checks, `--`, and a cleanup trap;
- break strict mode itself in three ways that catch experienced engineers.

Both scripts only ever run inside a `mktemp -d` sandbox that `lab.sh` creates and deletes. `fragile.sh` refuses to run if you start it directly.

This lab goes with [Shell scripting](../../lessons/06-shell-scripting/index.md).

## Setup

You need bash 4 or newer and coreutils.

```bash
cd courses/linux-devops/labs/04-robust-bash-scripts
chmod +x lab.sh fragile.sh robust.sh break_it.sh
./lab.sh help
```

Each run gets a fresh sandbox with this layout:

```text
important.tmp          a file that is not ours: it must survive every run
logs/app.log           2 ERROR lines
logs/db.log            1 ERROR line
logs/scratch.tmp
my logs/app.log        2 ERROR lines
my logs/web server.log 1 ERROR line
my logs/cache.tmp
```

Read both scripts before you start. They are short:

```bash
cat fragile.sh robust.sh
```

> [!NOTE]
> On macOS, run the scripts with a bash 4+ from Homebrew (`bash lab.sh`). The system bash 3.2 behaves differently in scenario 2: `cd` with two arguments silently uses the first instead of failing with "too many arguments".

## Steps

1. **Run every scenario.**

   ```bash
   ./lab.sh
   ```

   ```text
   scenario           script     exit  .bak  SRC .tmp important.tmp last line of output
   ------------------------------------------------------------------------------------------------
   normal names       fragile.sh    0  0     0        kept          backed up 0 files, 3 error lines
   normal names       robust.sh     0  2     0        kept          backed up 2 files, 3 error lines
   spaces in names    fragile.sh    0  0     1        DELETED       backed up 0 files, 0 error lines
   spaces in names    robust.sh     0  2     0        kept          backed up 2 files, 3 error lines
   typo in SRC        fragile.sh    0  0     -        DELETED       backed up 0 files, 0 error lines
   typo in SRC        robust.sh     1  0     -        kept          robust.sh: source directory not found: 'logz'
   ```

   Columns: `exit` is the script's exit status, `.bak` is how many backups exist afterwards, `SRC .tmp` is how many scratch files are left in the source directory (`-` means the directory does not exist), and `important.tmp` says whether the unrelated file survived.

   `fragile.sh` exits 0 every time, so a cron job or CI step would report success. It backed up nothing in any scenario, and in two of them it deleted `important.tmp`.

2. **Normal names: the missing directory.**

   ```bash
   ./lab.sh 1
   ```

   ```text
   $ ./fragile.sh 'logs' 'backup'
     | cp: cannot create regular file 'backup/app.log.bak': No such file or directory
     | cp: cannot create regular file 'backup/db.log.bak': No such file or directory
     | ls: cannot access 'backup': No such file or directory
     | backed up 0 files, 3 error lines
     exit status: 0
   ...
   $ ./robust.sh 'logs' 'backup'
     | backed up 2 files, 3 error lines
     exit status: 0
   ```

   Even on normal input, `fragile.sh` fails because nobody created `backup/`. Without `set -e`, each `cp` error is printed and ignored, and the exit status is that of the last command, `echo`, which always succeeds. `robust.sh` runs `mkdir -p -- "$dest"` first.

3. **Spaces in names: word splitting.**

   ```bash
   ./lab.sh 2
   ```

   ```text
   $ ./fragile.sh 'my logs' 'backup dir'
     | ./fragile.sh: line 19: cd: too many arguments
     | cat: '*.log': No such file or directory
     | ls: cannot access '*.log': No such file or directory
     | ls: cannot access 'backup': No such file or directory
     | ls: cannot access 'dir': No such file or directory
     | backed up 0 files, 0 error lines
     exit status: 0
     .bak files created: 0   .tmp left in SRC: 1   important.tmp: DELETED
   ```

   Unquoted `$src` becomes two words, `my` and `logs`, so `cd` fails. The script carries on in the sandbox root, where `rm -f *.tmp` deletes `important.tmp`. The same split would hit `for f in $(ls *.log)`: the file `web server.log` would become the two names `web` and `server.log`. `robust.sh` quotes every expansion, loops over a glob (`logs=( *.log )`) and never parses `ls`.

4. **A typo in an argument.**

   ```bash
   ./lab.sh 3
   ```

   ```text
   $ ./fragile.sh 'logz' 'backup'
     | ./fragile.sh: line 19: cd: logz: No such file or directory
     ...
     | backed up 0 files, 0 error lines
     exit status: 0
     .bak files created: 0   .tmp left in SRC: -   important.tmp: DELETED
   ...
   $ ./robust.sh 'logz' 'backup'
     | robust.sh: source directory not found: 'logz'
     exit status: 1
   ```

   This is the classic `cd $dir; rm *` accident: the `cd` fails and the delete runs in the wrong place. `robust.sh` stops twice over: it checks `[[ -d $src ]]` before doing anything, and with `set -e` a failed `cd` would end the script anyway.

5. **Map each fix to a line.** Compare the two scripts side by side.

   ```bash
   diff fragile.sh robust.sh
   ```

   | Problem in fragile.sh | Line in robust.sh that prevents it |
   |---|---|
   | errors ignored, exit 0 | `set -euo pipefail` |
   | `cd $src` splits on spaces | `cd -- "$src"` |
   | `for f in $(ls *.log)` | `logs=( *.log )` and `for f in "${logs[@]}"` |
   | `*.log` stays literal when nothing matches | `shopt -s nullglob` and the `${#logs[@]}` check |
   | a file named `-n.log` read as an option | `--` before file names |
   | no `DEST` directory | `mkdir -p -- "$dest"` |
   | half-finished backup left behind | copy into `$staging`, `mv` at the end, `trap ... EXIT` removes `$staging` |
   | wrong arguments | `(( $# == 2 ))` and `[[ -d $src ]]` checks with a clear message |

   If you have ShellCheck installed, run `shellcheck fragile.sh`. It flags most of these lines on its own.

## Break it

Strict mode helps, but it has sharp edges. `break_it.sh` runs each example under `set -euo pipefail` in a child bash.

1. **A search that finds nothing stops the script.**

   ```bash
   ./break_it.sh 1
   ```

   ```text
   --- count ERROR lines in a log that has none
     > n=$(cat clean.log | grep ERROR | wc -l)
     > echo "errors: $n"
     | (no output)
     exit status: 1

   --- fixed: grep exit 1 means no match, which is fine here
     > n=$(cat clean.log | { grep ERROR || [[ $? -eq 1 ]]; } | wc -l)
     > echo "errors: $n"
     | errors: 0
     exit status: 0
   ```

   `grep` exits 1 when nothing matches. With `pipefail` the whole pipeline then fails, and `set -e` ends the script without a message. That is why `robust.sh` treats exit 1 as "zero matches" and still fails on exit 2 (a real error such as an unreadable file). Avoid a blanket `|| true`: it would hide real errors too.

2. **`local v=$(cmd)` hides the failure.**

   ```bash
   ./break_it.sh 2
   ```

   ```text
   --- local and the command substitution on one line
     | cat: missing.conf: No such file or directory
     | still running, v=""
     | script finished
     exit status: 0

   --- fixed: declare first, assign on its own line
     | cat: missing.conf: No such file or directory
     exit status: 1
   ```

   The exit status of `local v=$(...)` is the status of `local`, which succeeded. The failure of `cat` is lost. The same applies to `export` and `readonly`. Declare the variable first, then assign it on its own line.

3. **`set -e` is off inside a condition.**

   ```bash
   ./break_it.sh 3
   ```

   ```text
   --- a function that fails half-way, called from if
     |   deploy: marking release as live
     | deploy succeeded
     exit status: 0

   --- the same function called on its own line
     | (no output)
     exit status: 1
   ```

   Bash ignores `set -e` for every command that runs as part of an `if` or `while` test, or on the left of `&&` or `||`, including everything inside a function called there. So `if deploy; then` runs the whole function with error checking off, and the release is marked live after a failed upload. Inside such functions, check each step yourself (`false || return 1`), or call the function on its own line and test `$?` afterwards.

## Questions

1. Why did `fragile.sh` exit with status 0 in every scenario?
2. Which single change to `fragile.sh` would have saved `important.tmp` in scenario 3? Which would have saved it in scenario 2?
3. Why does `robust.sh` copy into a staging directory and `mv` at the end, instead of copying straight into `DEST`?
4. Why is `for f in $(ls *.log)` wrong even if you quote `"$f"` inside the loop?
5. `set -e` has exceptions (Break it 3). Is it still worth using? What else do you need?

## Solution notes

1. A script's exit status is the status of its last command. The last command was `echo`, which succeeded. Without `set -e`, earlier failures from `cd`, `cat`, `cp` and `ls` were printed to stderr and then ignored.
2. Scenario 3: `cd $src || exit 1` (or `set -e`). The failed `cd` is the root cause. Scenario 2: quoting, `cd "$src"`. `set -e` alone would also have stopped the script at the failed `cd` and saved the file, but it would still be unable to back up a directory with a space in its name.
3. If a `cp` fails half-way, `set -e` stops the script and the trap deletes the staging directory. `DEST` never holds a partial set of backups that looks complete. `mv` within one filesystem is a rename, so the files appear in `DEST` almost at once. (It is one rename per file, not one atomic step for the whole set. For a truly atomic switch, write a new directory and swap a symlink.)
4. The `$(...)` output is split into words on spaces, tabs and newlines *before* the loop starts, so `web server.log` is already two items, `web` and `server.log`. Quoting `"$f"` later cannot join them again. A glob (`for f in *.log`) gives each file name as one item, whatever characters it contains.
5. Yes. It turns most silent failures into loud ones, which is the right default. But it is a safety net, not error handling. Also quote every expansion, check arguments early, handle expected non-zero exits on purpose (like grep's exit 1), keep `local` separate from assignments, and avoid relying on `set -e` inside functions called from conditions. Run ShellCheck in CI.

Further reading:

- [Bash Reference Manual: The Set Builtin](https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html): the exact rules for `-e`, `-u` and `-o pipefail`, including where `-e` is ignored.
- [Bash Reference Manual: Word Splitting](https://www.gnu.org/software/bash/manual/html_node/Word-Splitting.html) and [Filename Expansion](https://www.gnu.org/software/bash/manual/html_node/Filename-Expansion.html): why unquoted variables split and how `nullglob` changes globs.
- [ShellCheck](https://www.shellcheck.net/): a static analyser that catches most of the bugs in `fragile.sh`.
