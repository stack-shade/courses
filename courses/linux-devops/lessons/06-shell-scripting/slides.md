---
title: "Shell scripting"
subtitle: "Module 2: How Linux runs your code"
---

<!-- layout: title -->
# Shell scripting
Scripts that fail loudly instead of quietly doing damage.

???
In this lesson we write bash scripts with functions and arguments, and we make them fail safely. We cover exit codes, strict mode and its gaps, and the quoting rules behind most shell bugs.

---

<!-- layout: code -->
# A backup script that looks fine
```bash
#!/bin/bash
src=$1
dest=$2
tar -czf $dest/backup-$(date +%F).tar.gz -C $src .
cd $dest
ls -t | tail -n +8 | xargs rm -f
```

???
This runs from cron every night. A space in the source path makes tar fail, but the script exits zero. A bad destination makes cd fail, and the cleanup line deletes files in the home directory. A full disk leaves a partial archive with a normal name.

---

<!-- layout: statement -->
# Every command returns a number, and nothing checks it unless you do
Zero is success. Anything from 1 to 255 is failure.

???
if, double ampersand and double pipe do not test true or false values. They test exit statuses. The script's own status is the status of its last command, so earlier failures vanish unless you check them.

---

<!-- layout: diagram -->
# The shell rewrites each line first
```mermaid
flowchart LR
    A["Your line"] --> B["Parameter and command expansion"]
    B --> C["Word splitting"]
    C --> D["Globbing"]
    D --> E["Quote removal"]
    E --> F["argv"]
```
Splitting and globbing happen after substitution.

???
The shell substitutes variables and command output first. Then it splits the result on spaces, tabs and newlines, and matches any glob characters against file names. Double quotes switch off those last two stages, which is why quoting matters so much.

---

<!-- layout: section -->
# Variables, functions and exit codes
The building blocks.

???
Before strict mode and quoting, we need the basics: arguments, parameter expansion, functions and the exit statuses they return. These are the pieces every later example is built from.

---

<!-- layout: bullets -->
# Parameter expansion does small jobs
- `${3:-7}`: default when unset or empty
- `${dir:?}`: stop the script if empty
- `${file##*/}`: basename without a process
- `${file%.log}.gz`: swap an extension
- `"$@"`: every argument, each kept whole

???
These expansions replace many small commands. The most important is the question-mark form. rm -rf with a guarded directory refuses to run when the variable is empty, instead of turning into rm -rf slash star.

---

<!-- layout: numbers -->
# Exit statuses worth memorising
- **126** found but not executable
- **127** command not found
- **130** killed by Ctrl-C, SIGINT
- **141** killed by SIGPIPE, often under pipefail

???
Statuses above 128 mean the process died from a signal: subtract 128 to get the signal number. One hundred thirty is SIGINT, one hundred thirty-seven is SIGKILL, and one hundred forty-one is SIGPIPE, which you will meet with pipefail.

---

<!-- layout: section -->
# Strict mode
A safety net with holes in it.

???
Most production scripts start with set -euo pipefail. It helps a lot. But set -e has rules that surprise nearly everyone, so we look at exactly where it does and does not stop a script.

---

<!-- layout: bullets -->
# What set -euo pipefail does
- `-e`: exit when an unchecked command fails
- `-u`: an unset variable is an error
- `pipefail`: any failing stage fails the pipeline
- Turns many silent failures into loud ones

???
Errexit stops on failure, nounset catches typos in variable names, and pipefail stops a failing first stage from being hidden by a successful last stage. Use all three in new scripts, then learn the exceptions.

---

<!-- layout: anim -->
# Where set -e does not stop you

```anim
{
  "type": "terminal",
  "title": "Where set -e does not stop a script",
  "frames": [
    { "lines": ["$ bash -c 'set -e; f(){ false; echo after false; }; if f; then echo ok; fi'", "after false", "ok"], "caption": "Inside an if, errexit is off for the whole function." },
    { "lines": ["$ bash -c 'set -e; g(){ local x=$(false); echo masked; }; g'", "masked"], "caption": "local returns 0 and hides the failure." },
    { "lines": ["$ bash -c 'set -e; i=0; ((i++)); echo next'; echo \"status $?\"", "status 1"], "caption": "((i++)) from zero returns 1 and exits the script." },
    { "lines": ["$ bash -c 'set -eo pipefail; seq 1 100000 | head -1; echo next'; echo \"status $?\"", "1", "status 141"], "caption": "head closes early, seq gets SIGPIPE, pipefail exits." }
  ]
}
```

Failures get ignored, and harmless events kill the script.

???
First, a function called from an if runs with errexit off, so its failing first line is ignored. Second, local returns zero and masks the failed command substitution. Third, double-paren i plus plus returns one when i was zero, so the script exits. Fourth, head exits after one line, seq gets SIGPIPE, and pipefail turns that into a failure.

---

<!-- layout: compare -->
# Strict mode versus explicit checks
## set -euo pipefail
- Catches what you forgot
- Ignores failures inside conditions
- False alarms from SIGPIPE and `(( ))`
## Explicit checks
- `cd "$d" || exit 1`
- Clear message for each step
- Use for every step that matters

???
Use both. Strict mode is the net under you. Explicit checks are how you handle the steps you care about, with a message that says what went wrong. Never rely on errexit alone for a destructive step.

---

<!-- layout: section -->
# Quoting
Most shell bugs are quoting bugs.

???
Now the second rule: every expansion is split and globbed unless you quote it. This one rule explains most of the shell bugs you will ever debug.

---

<!-- layout: anim -->
# One name, two arguments

```anim
{
  "type": "terminal",
  "title": "One file name, two arguments",
  "frames": [
    { "lines": ["$ f=\"my report.txt\"", "$ ls -l $f", "ls: cannot access 'my': No such file or directory", "ls: cannot access 'report.txt': No such file or directory"], "caption": "Unquoted, the value splits into two arguments." },
    { "lines": ["$ f=\"my report.txt\"", "$ ls -l \"$f\"", "-rw-rw-r--. 1 dev dev 0 Nov 30 18:16 my report.txt"], "caption": "Quoted, ls gets one argument." },
    { "lines": ["$ msg=\"files: *\"", "$ echo $msg", "files: a.log b.log my report.txt", "$ echo \"$msg\"", "files: *"], "caption": "Unquoted, the star also expands to file names." }
  ]
}
```

The glob bug is quieter: no error, just wrong output.

???
The variable holds one name with a space. Unquoted, ls receives two arguments and fails on both. Quoted, it receives one and works. The last frame is worse: echo did not fail at all, it silently printed the directory listing.

---

<!-- layout: bullets -->
# Quoting rules to live by
- Quote every expansion: `"$var"`, `"$(cmd)"`
- Pass arguments with `"$@"`, never `$*`
- Build commands in arrays, not strings
- `--` before file names that might start with a dash
- `shopt -s nullglob` when a glob may match nothing

???
These five rules prevent almost every quoting bug. ShellCheck flags most violations automatically, so run it in CI on every script.

---

<!-- layout: diagram -->
# The fixed backup flow
```mermaid
flowchart LR
    A["Check args"] --> B["mktemp"]
    B --> C["tar into tmp"]
    C -->|ok| D["mv to real name"]
    D --> E["Prune old archives"]
    C -->|fails| F["EXIT trap removes tmp"]
```
Pruning runs only after a complete archive exists.

???
The rewrite checks its arguments, writes to a temporary name, and renames only after tar succeeds. If tar fails, errexit stops the script and the EXIT trap deletes the partial file. Old archives are pruned last, from an explicit list.

---

<!-- layout: code -->
# The core of the rewrite
```bash
set -euo pipefail
tmp=""
trap 'rm -f -- "${tmp:-}"' EXIT

tmp=$(mktemp -- "$dest/.partial.XXXXXX")
tar -czf "$tmp" -C "$src" .
mv -- "$tmp" "$dest/$name"
```

???
The trap variable is global and guarded with colon-dash. Our first draft made it local inside main, and set -u then failed in the trap because main had already returned. Strict mode caught a real bug.

---

<!-- layout: quiz -->
# Under set -e, a function called inside `if f; then` fails on line 1. What happens?
- The script exits with status 1
- The function stops and returns 1
- The function keeps running its remaining lines (correct)
- Bash prints a warning and continues

???
Errexit is ignored for any command run as part of an if condition, and that includes the whole body of a function called there. The function keeps going. That is why important steps need explicit checks.

---

<!-- layout: recap -->
# Recap
- Commands return statuses; check the ones that matter
- Quote every expansion; use `"$@"` and arrays
- `set -euo pipefail` helps but has known gaps
- `${var:?}`, `--`, `mktemp` and an `EXIT` trap
- Write to a temp name, then rename

???
That is safe scripting in bash. Next lesson we install software with package managers and run our own programs as systemd services, with logs in the journal.
