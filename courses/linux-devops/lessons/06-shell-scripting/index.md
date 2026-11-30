---
title: "Shell scripting"
slug: "06-shell-scripting"
number: 6
module: "linux-internals"
summary: "Variables, conditions, loops, functions, exit codes, quoting and strict mode: writing bash scripts that fail loudly instead of quietly doing damage."
objectives:
  - "Write bash scripts with functions and arguments"
  - "Handle errors with exit codes and strict mode, and know where strict mode does not help"
  - "Avoid quoting and word-splitting bugs"
prerequisites: ["02-the-shell-and-files", "05-processes-and-signals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "bash(1) manual page (man7.org)"
    url: "https://man7.org/linux/man-pages/man1/bash.1.html"
  - title: "GNU Bash Reference Manual: The Set Builtin"
    url: "https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html"
  - title: "GNU Bash Reference Manual: Shell Expansions"
    url: "https://www.gnu.org/software/bash/manual/html_node/Shell-Expansions.html"
  - title: "POSIX Shell Command Language (The Open Group)"
    url: "https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html"
  - title: "BashFAQ/105: Why doesn't set -e do what I expected?"
    url: "https://mywiki.wooledge.org/BashFAQ/105"
---

## Why this matters

Here is a nightly backup script. It runs from cron at 02:00 on a database server. It looks fine and it worked on the author's laptop.

```bash
#!/bin/bash
src=$1
dest=$2
tar -czf $dest/backup-$(date +%F).tar.gz -C $src .
cd $dest
ls -t | tail -n +8 | xargs rm -f
```

Now look at what happens on real servers (illustrative scenario):

- Someone renames the data directory to `/srv/app data`. The unquoted `$src` splits into two words, `tar` fails, and the script carries on. The last command succeeds, so the script exits with status 0. Cron reports nothing. Three weeks later you need a backup and every file from those weeks is a few bytes long.
- Someone passes the wrong destination, so `cd $dest` fails. The script keeps going in cron's working directory, which is the user's home. `ls -t | tail -n +8 | xargs rm -f` deletes every file in the home directory except the newest 7.
- The disk fills halfway through `tar`. A partial archive sits next to the good ones with a normal name.

None of these bugs is exotic. Each comes from three habits: not checking exit codes, not quoting variables, and writing output files in place. This lesson fixes all three. By the end you will rewrite this script so each of those failures stops it with a clear message and a non-zero exit code.

## Mental model

A shell script is a list of commands. The shell runs each command, and each command hands back one number: its **exit status**, from 0 to 255. Zero means success. Anything else means failure. `if`, `&&`, `||` and `while` do not test true or false values. They test exit statuses.

Before the shell runs a line, it rewrites it in fixed stages. The rewrite is where most script bugs come from.

```mermaid
flowchart LR
    A["Line you typed"] --> B["Brace and tilde expansion"]
    B --> C["Parameter, command and arithmetic expansion"]
    C --> D["Word splitting on IFS"]
    D --> E["Pathname expansion: globs"]
    E --> F["Quote removal"]
    F --> G["argv passed to the program"]
```

Notice where word splitting and globbing sit: *after* the shell substitutes `$var` and `$(cmd)`. So the value of a variable can turn into several arguments, or into a list of file names, unless you stop it. Double quotes stop both stages. Everything else in this lesson follows from two rules:

1. Every command returns a status, and you decide what happens when it is not zero.
2. Every expansion is split and globbed unless you quote it.

## Scripts, variables and functions

### A script file

A script starts with a **shebang** line that tells the kernel which interpreter to run. Use `#!/usr/bin/env bash` if bash may live in different places, or `#!/bin/bash` on systems where you know the path. Make the file executable with `chmod +x deploy.sh` and run it as `./deploy.sh`.

If you write `#!/bin/sh`, you get a POSIX shell, not bash. On Debian and Ubuntu `/bin/sh` is `dash`, which has no arrays and no `[[ ]]`. On Fedora and RHEL `/bin/sh` is bash running in POSIX mode. A script with bash features and a `#!/bin/sh` line can work on Fedora and break on Ubuntu, so match the shebang to the features you use.

### Variables and arguments

Assignment has no spaces around `=`: `name=web1`. Read it back with `$name` or `${name}`. Arguments arrive as `$1`, `$2` and so on. `$#` is their count, `$0` is the script name, and `"$@"` is all of them, each as its own word.

Parameter expansion does a lot of small jobs without extra commands:

| Expansion | Result when `file=/var/log/app.log` | Use it for |
|---|---|---|
| `${file:-default}` | the value, or `default` if unset or empty | optional arguments |
| `${file:?need a file}` | the value, or exit with that message | required values |
| `${file##*/}` | `app.log` | basename without a process |
| `${file%/*}` | `/var/log` | dirname without a process |
| `${file%.log}.gz` | `/var/log/app.gz` | changing an extension |
| `${#file}` | `16` | string length |

`${var:?}` is the single most useful guard in shell scripting. `rm -rf "${build_dir:?}/"*` refuses to run when `build_dir` is empty, instead of expanding to `rm -rf /*`.

### Functions

A function groups commands and has its own arguments. It returns a status like any command, using `return N`. Declare its variables with `local` so they do not leak into the rest of the script.

```bash
#!/usr/bin/env bash
# Print a value from KEY=VALUE lines in a file.
get_key() {
  local key=$1 file=$2
  local line
  while IFS= read -r line; do
    if [[ $line == "$key="* ]]; then
      printf '%s\n' "${line#*=}"
      return 0
    fi
  done < "$file"
  return 1                 # not found: a status, not a printed message
}

if port=$(get_key PORT /etc/myapp.env); then
  echo "port is $port"
else
  echo "PORT not set" >&2
  exit 1
fi
```

Functions send data to stdout and diagnostics to stderr (`>&2`). The caller captures stdout with `$(...)` and checks the status. Keep those two channels separate and your functions compose like normal commands.

A common shape is a `main` function at the bottom, called as `main "$@"`. The whole file is parsed before anything runs, so a script that is half-downloaded or half-edited does not run its first half.

## Exit codes and conditions

### Reading exit statuses

`$?` holds the status of the last command. You rarely need it, because `if` tests a command directly:

```bash
if grep -q "^ERROR" /var/log/myapp.log; then
  echo "errors found"
fi
```

`[[ ... ]]` is a bash command that tests strings, numbers and files. Inside it, variables are not word-split, `==` does glob matching and `=~` does regular expressions. `[ ... ]` is the older `test` command, where you must quote every variable.

Some exit statuses have fixed meanings that help you debug:

| Status | Meaning | Example |
|---|---|---|
| 0 | success | `true` |
| 1 | general failure | `grep` found no match |
| 2 | misuse, bad arguments (by convention) | `ls --bogus` |
| 126 | found but not executable | running a file without `+x` |
| 127 | command not found | a typo in a command name |
| 128 + N | killed by signal N | 130 after Ctrl-C (SIGINT is 2), 137 after SIGKILL (9), 141 after SIGPIPE (13) |

A command's status matters only if something looks at it. In the opening script, nothing looked. The script's own exit status is the status of its last command, so a failed `tar` followed by a successful `xargs rm` reports success to cron.

```mermaid
flowchart LR
    T["tar fails: status 2"] --> C["cd fails: status 1"]
    C --> R["xargs rm succeeds: status 0"]
    R --> S["Script exits 0"]
    S --> K["Cron sees success"]
```

Notice that the two failures in the middle vanish. Only the last status leaves the script, so a script that does not check its commands reports whatever its final line did.

### Short-circuit operators

`a && b` runs `b` only if `a` succeeds. `a || b` runs `b` only if `a` fails. The idiom `cd "$dest" || exit 1` is the one-line fix for the second bug in the opening script.

Be careful with `a && b || c`. It is not an if-else. If `b` fails, `c` runs too.

## Strict mode and its caveats

Checking every command by hand is tedious, so many scripts start with what people call **bash strict mode**:

```bash
set -euo pipefail
```

- `set -e` (errexit): exit when a command fails.
- `set -u` (nounset): treat expanding an unset variable as an error.
- `set -o pipefail`: a pipeline fails if any command in it fails, not just the last one.

Strict mode is worth using. It turns many silent failures into loud ones. But `set -e` has rules that surprise almost everyone, and the bash manual lists them. Here is what it does *not* catch.

```mermaid
flowchart TD
    F["A command fails"] --> Q1{"Part of if, while, until, or left of && or ||?"}
    Q1 -->|yes| N1["Ignored: no exit"]
    Q1 -->|no| Q2{"In a pipeline but not last?"}
    Q2 -->|"yes, no pipefail"| N2["Ignored: no exit"]
    Q2 -->|no| Q3{"Status hidden by local or export?"}
    Q3 -->|yes| N3["Ignored: no exit"]
    Q3 -->|no| X["Script exits"]
```

Notice that the checks happen in the *context* of the command, not inside it. A function called from an `if` runs with errexit effectively off for its whole body.

### The caveats, run for real

These are real runs in bash 4.4, the default on RHEL 8. Bash 5.x behaves the same way for each of them.

```anim
{
  "type": "terminal",
  "title": "Where set -e does not stop a script",
  "frames": [
    { "lines": ["$ bash -c 'set -e; f(){ false; echo after false; }; if f; then echo ok; fi'"], "caption": "A function that fails on its first line, called from an if." },
    { "lines": ["$ bash -c 'set -e; f(){ false; echo after false; }; if f; then echo ok; fi'", "after false", "ok"], "caption": "Inside an if, errexit is off for the whole function body." },
    { "lines": ["$ bash -c 'set -e; g(){ local x=$(false); echo masked; }; g'", "masked"], "caption": "local returns 0, which hides the failed command substitution." },
    { "lines": ["$ bash -c 'set -e; i=0; ((i++)); echo next'; echo \"status $?\"", "status 1"], "caption": "((i++)) returns 1 when the old value is 0, so the script exits." },
    { "lines": ["$ bash -c 'set -eo pipefail; seq 1 100000 | head -1; echo next'; echo \"status $?\"", "1", "status 141"], "caption": "head exits early, seq gets SIGPIPE (141), and pipefail kills the script." }
  ]
}
```

Notice the two directions of surprise. Some failures are ignored, and some harmless events, such as a counter starting at zero or a reader closing a pipe early, stop the script.

The rules you need:

- **Conditions switch errexit off.** Commands in an `if` test, a `while` test, or to the left of `&&` and `||` never trigger an exit. This includes everything inside a function called from those places.
- **`local`, `export` and `declare` mask failures.** Write `local x` on one line and `x=$(cmd)` on the next.
- **Command substitution does not inherit `-e`.** In bash (outside POSIX mode), `x=$(false; echo hi)` sets `x` to `hi`. Bash 4.4 added `shopt -s inherit_errexit` to change that.
- **Arithmetic `(( ))` returns 1 when the result is 0.** Use `i=$((i + 1))` instead of `((i++))`.
- **`pipefail` reports SIGPIPE as failure.** `cmd | head -1` and `cmd | grep -q x` can stop a reader early. Under pipefail, the writer's status 141 fails the pipeline. Wrap such pipelines in an `if`, or accept 141 explicitly.
- **`set -u` and empty arrays.** In bash before 4.4, `"${arr[@]}"` on an empty array is an unbound variable error. Bash 4.4 and later allow it. Use `${var:-}` when a variable may be unset on purpose.

The lesson: strict mode is a safety net, not an error-handling strategy. Check the commands that matter with an explicit `if` or `|| { ...; exit 1; }`, and let strict mode catch the ones you forgot.

### Clean up on exit

`trap` runs a command when the shell receives a signal or exits. The `EXIT` trap runs on normal exit, on `exit N` and on a `set -e` abort, so it is the place for cleanup:

```bash
tmp=$(mktemp)
trap 'rm -f -- "$tmp"' EXIT
```

`mktemp` creates a file with a random name and mode 0600, so another user cannot predict or read it. One trap per signal is kept, so a second `trap ... EXIT` replaces the first.

## Quoting and word splitting

### What quotes do

- **Single quotes** `'...'`: everything is literal. No `$`, no `\`.
- **Double quotes** `"..."`: `$var`, `$(cmd)` and `$((expr))` expand, but the result is **not** split and **not** globbed.
- **No quotes**: the result is split on the characters in `IFS` (space, tab, newline by default), and each piece that contains `*`, `?` or `[` is matched against file names.

```anim
{
  "type": "terminal",
  "title": "One file name, two arguments",
  "frames": [
    { "lines": ["$ f=\"my report.txt\"", "$ ls -l $f"], "caption": "The variable holds one name with a space in it." },
    { "lines": ["$ f=\"my report.txt\"", "$ ls -l $f", "ls: cannot access 'my': No such file or directory", "ls: cannot access 'report.txt': No such file or directory"], "caption": "Unquoted, the value is split into two arguments." },
    { "lines": ["$ f=\"my report.txt\"", "$ ls -l \"$f\"", "-rw-rw-r--. 1 dev dev 0 Nov 30 18:16 my report.txt"], "caption": "Quoted, ls gets one argument and finds the file." },
    { "lines": ["$ msg=\"files: *\"", "$ echo $msg", "files: a.log b.log my report.txt", "$ echo \"$msg\"", "files: *"], "caption": "Unquoted, the star is also globbed into file names." }
  ]
}
```

Notice that the second failure is quieter than the first. `echo $msg` did not error. It printed the wrong thing.

### Arguments: `"$@"` and arrays

`"$@"` expands to every argument as a separate word, with spaces kept. `$*` and `$@` unquoted re-split everything. `"$*"` joins all arguments into one string. Pass arguments on with `"$@"` and nothing else.

When you build a command in pieces, use an array, not a string:

```bash
args=(--archive --compress)
if [[ ${DRY_RUN:-0} == 1 ]]; then
  args+=(--dry-run)
fi
rsync "${args[@]}" "$src/" "$dest/"
```

A string such as `opts="--exclude '*.tmp'"` keeps the single quotes as literal characters after expansion, which is never what you want.

### Globs that match nothing, and names that look like options

If `*.csv` matches no files, bash passes the literal string `*.csv`. A loop over it runs once with a file name that does not exist. `shopt -s nullglob` makes an unmatched glob expand to nothing instead.

A file named `-rf` in the current directory turns `rm *` into `rm -rf ...`. Put `--` before file arguments (`rm -- "$f"`) or use `./*` so every name starts with `./`.

### Let a linter check you

ShellCheck is a static analyser for shell scripts. It flags unquoted variables, `local x=$(...)`, a `cd` without a failure check and dozens of other patterns from this lesson. Install it with `sudo apt install shellcheck` on Debian and Ubuntu, or `sudo dnf install ShellCheck` on Fedora (on RHEL it comes from the EPEL repository). Run `bash -n script.sh` for a syntax check without running anything.

## Worked example

Rewrite the backup script from the opening so each failure stops it.

**Step 1: decide the contract.** Arguments: source directory, destination directory, number of archives to keep (default 7). Exit 0 only if a complete archive was written. Exit 2 on bad usage and 1 on other errors. Logs go to stderr with a timestamp, so cron's mail or the journal captures them.

**Step 2: write the archive to a temporary name, then rename.** `mv` within one filesystem is a single `rename()` call, so readers see either no archive or a whole one. A partial file never gets a real name.

**Step 3: quote every expansion and guard the inputs.**

**Step 4: delete old archives with a list you computed, not with whatever is in the current directory.**

```bash
#!/usr/bin/env bash
# backup.sh: archive SOURCE_DIR into DEST_DIR and keep the newest KEEP archives.
set -euo pipefail

tmp=""                                  # global, so the EXIT trap can see it
trap 'rm -f -- "${tmp:-}"' EXIT

log()   { printf '%s %s\n' "$(date +%FT%T)" "$*" >&2; }
usage() { echo "usage: $0 SOURCE_DIR DEST_DIR [KEEP]" >&2; exit 2; }

main() {
  [[ $# -ge 2 ]] || usage
  local src=$1 dest=$2 keep=${3:-7}
  [[ -d $src ]] || { log "source not found: $src"; exit 1; }
  mkdir -p -- "$dest"

  local name
  name="backup-$(date +%Y%m%d-%H%M%S).tar.gz"
  tmp=$(mktemp -- "$dest/.partial.XXXXXX")
  tar -czf "$tmp" -C "$src" .
  mv -- "$tmp" "$dest/$name"
  log "wrote $dest/$name"

  # Delete all but the newest $keep archives. Names sort by date.
  local old=()
  mapfile -t old < <(find "$dest" -maxdepth 1 -name 'backup-*.tar.gz' | sort | head -n -"$keep")
  if (( ${#old[@]} > 0 )); then
    rm -f -- "${old[@]}"
    log "pruned ${#old[@]} old archive(s)"
  fi
}

main "$@"
```

`head -n -N` (print all but the last N lines) is a GNU coreutils feature, which every mainstream Linux distribution ships.

**Step 5: test the failure paths, not just the happy path.** These are real runs of the script above, with the timestamps shortened:

```text
$ ./backup.sh; echo "rc=$?"
usage: ./backup.sh SOURCE_DIR DEST_DIR [KEEP]
rc=2
$ ./backup.sh "src dir" "out dir" 2; echo "rc=$?"
2026-11-30T18:18:23 wrote out dir/backup-20261130-181822.tar.gz
2026-11-30T18:18:23 pruned 1 old archive(s)
rc=0
$ chmod 000 "src dir"; ./backup.sh "src dir" "out dir" 2; echo "rc=$?"
tar: src dir: Cannot open: Permission denied
tar: Error is not recoverable: exiting now
rc=2
```

A directory with a space works. A `tar` failure stops the script with tar's own status, 2, and the EXIT trap removes the partial file.

**A bug we hit while writing this.** The first draft declared `local tmp` inside `main` and set the trap there. Under `set -u`, the EXIT trap runs after `main` has returned, when `tmp` no longer exists, and bash printed `tmp: unbound variable` on every successful run. The fix is the global `tmp=""` and the `${tmp:-}` in the trap. Strict mode caught a real scope bug, which is the point of it.

```anim
{
  "type": "graph",
  "title": "The safe backup flow",
  "nodes": [
    { "id": "args", "label": "Check args", "col": 0, "row": 1 },
    { "id": "tmp", "label": "mktemp file", "col": 1, "row": 1 },
    { "id": "tar", "label": "tar into tmp", "col": 2, "row": 1 },
    { "id": "mv", "label": "mv to final name", "col": 3, "row": 1 },
    { "id": "prune", "label": "Prune old", "col": 4, "row": 1 },
    { "id": "trap", "label": "EXIT trap: rm tmp", "col": 2, "row": 3 }
  ],
  "edges": [
    { "from": "args", "to": "tmp" },
    { "from": "tmp", "to": "tar" },
    { "from": "tar", "to": "mv", "label": "status 0" },
    { "from": "mv", "to": "prune" },
    { "from": "tar", "to": "trap", "label": "fails" }
  ],
  "frames": [
    { "active": ["args"], "caption": "Bad arguments exit 2 before anything is written." },
    { "active": ["tmp"], "edges": [["args", "tmp"]], "caption": "The archive goes to a hidden temporary name first." },
    { "active": ["tar", "trap"], "edges": [["tar", "trap"]], "status": { "tar": "exit 2" }, "caption": "If tar fails, set -e exits and the trap deletes the partial file." },
    { "active": ["tar", "mv"], "edges": [["tar", "mv"]], "status": { "tar": "ok" }, "caption": "If tar succeeds, one rename gives the archive its real name." },
    { "active": ["prune"], "edges": [["mv", "prune"]], "status": { "prune": "kept 2" }, "caption": "Only then are old archives pruned, from an explicit list." }
  ]
}
```

Notice that pruning comes last. If anything earlier fails, the old archives stay, which is what you want from a backup.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `set -euo pipefail` | Most forgotten checks become loud failures | Surprising exceptions; SIGPIPE and `(( ))` false alarms | Almost every new bash script |
| Explicit checks only | Every failure path is visible in the code | Verbose; easy to miss one | Short scripts where each step needs its own message |
| POSIX `sh` | Runs on minimal images and any Unix | No arrays, no `[[ ]]`, fewer safety features | Container entrypoints on very small images |
| Python or Go instead | Real data structures, exceptions, tests | Needs a runtime or a build | Logic over about 100 lines, JSON, retries, concurrency |

Failure modes to plan for:

- **Partial output.** A script killed halfway leaves half a file. Write to a temporary name and rename.
- **Two copies at once.** Cron starts a new run while the last one is still going. `flock -n /run/lock/backup.lock ./backup.sh` exits at once if another copy holds the lock.
- **Different environment under cron or systemd.** `PATH` is short, `HOME` may differ and there is no terminal. Use full paths or set `PATH` at the top, and never depend on the current directory.

## Common mistakes

- **Unquoted variables:** values with spaces or `*` turn into several arguments or file lists. Quote every expansion: `"$var"`, `"$(cmd)"`, `"${arr[@]}"`.
- **Trusting `set -e` alone:** failures inside `if` conditions, after `local`, and in non-final pipeline stages slip through. Check important commands explicitly.
- **`cd` without a check:** later commands run in the wrong directory. Write `cd -- "$dir" || exit 1`, or avoid `cd` and use absolute paths or `-C`.
- **Parsing `ls` output:** names with spaces or newlines break it. Use globs (`for f in "$dir"/*.log`) or `find ... -print0 | xargs -0`.
- **`rm -rf $dir/*` with a possibly empty variable:** it becomes `rm -rf /*`. Use `"${dir:?}"/*` so an empty value stops the script.
- **Building commands in strings:** quotes inside a string are not re-parsed. Use arrays.

## In an interview

Shell questions show up in DevOps and SRE screens as "what is wrong with this script?" or "how do you make a deploy script safe?"

A strong answer covers: quoting every expansion and why (word splitting and globbing happen after substitution); exit statuses and checking them; `set -euo pipefail` together with its known gaps; writing to temporary files and renaming; traps for cleanup; locking against concurrent runs; and knowing when to switch to a real programming language.

Likely follow-ups:

- **"Does `set -e` make a script safe?"** No. It ignores failures in conditions and in all but the last pipeline stage without `pipefail`, and `local x=$(cmd)` hides the status. It helps, but important steps still need explicit checks.
- **"What is the difference between `$*` and `"$@"`?"** `"$@"` keeps each argument as its own word, spaces included. `$*` re-splits everything, and `"$*"` glues them into one string.
- **"Why is my script exiting with 141?"** A process in a pipeline was killed by SIGPIPE (128 + 13), usually because a reader like `head` exited early, and `pipefail` reported it.

## Practice

1. A script runs `count=0; for f in *.log; do ((count++)); done; echo "$count"` under `set -e` in a directory with three `.log` files. What does it print, and why?

> [!TIP]
> **Answer:** It prints nothing and exits with status 1. On the first iteration `((count++))` evaluates to the old value, 0, and an arithmetic command whose result is 0 returns status 1, which triggers errexit. Use `count=$((count + 1))`.

2. Under `set -euo pipefail`, why can `if ps aux | grep -q '[n]ginx'; then ...` take the `else` branch even when nginx is running?

> [!TIP]
> **Answer:** `grep -q` exits as soon as it finds a match. If `ps` is still writing, it receives SIGPIPE and exits with 141, and `pipefail` makes the whole pipeline report failure. The `if` keeps the script alive but sees a non-zero status. Use `pgrep -x nginx`, or capture the output first and test that.

3. What is wrong with `files=$(ls /data); for f in $files; do gzip $f; done`, and how do you fix it?

> [!TIP]
> **Answer:** Names with spaces split into several words, names with glob characters may expand, and `ls` output is not a safe list. It also runs `gzip` from the current directory, not `/data`. Fix: `for f in /data/*; do [[ -f $f ]] && gzip -- "$f"; done`.

## Recap

- Every command returns an exit status; `if`, `&&` and `||` test statuses, not values.
- The shell splits and globs unquoted expansions after substituting them. Quote every expansion.
- Pass arguments on with `"$@"` and build commands in arrays.
- `set -euo pipefail` catches many silent failures but not those in conditions, behind `local`, or in command substitutions, and it adds SIGPIPE and `(( ))` surprises.
- Use `${var:?}` guards, `--` before file names, `mktemp` and an `EXIT` trap.
- Write output to a temporary name and rename it, so a failure never leaves a half-written file with a real name.

## Further reading

- [bash(1) manual page](https://man7.org/linux/man-pages/man1/bash.1.html): the full reference for expansions, `set`, `trap` and `shopt`.
- [GNU Bash Reference Manual: The Set Builtin](https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html): the exact list of contexts in which `-e` is ignored.
- [GNU Bash Reference Manual: Shell Expansions](https://www.gnu.org/software/bash/manual/html_node/Shell-Expansions.html): the order of expansions, word splitting and filename expansion.
- [POSIX Shell Command Language](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html): what `/bin/sh` scripts can rely on across systems.
- [BashFAQ/105](https://mywiki.wooledge.org/BashFAQ/105): worked examples of why `set -e` surprises people.
