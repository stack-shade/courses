---
title: "The shell, files and pipes"
subtitle: "Module 1: The Linux command line"
---

<!-- layout: title -->
# The shell, files and pipes
Predict what the shell does with every line you type.

???
This lesson is about the shell as a tool you can predict. We move around, manage files safely, and connect commands with pipes and redirection. The thread running through it is simple: the shell rewrites your line before anything runs.

---

<!-- layout: numbers -->
# A disk alert at 02:00
- **97%** of the root disk used
- **40 GB** of app logs in `/var/log/app`
- **Minutes** until writes start failing

???
Here is the scenario. A disk is nearly full and the app will start failing when it hits one hundred percent. You need to find what is using the space and delete exactly the right files, with only a shell.

---

<!-- layout: diagram -->
# What the shell does to your line
```mermaid
flowchart LR
    T["Your line"] --> P["Split words"]
    P --> E["Expand ~ $VAR globs"]
    E --> Q["Remove quotes"]
    Q --> R["Redirections"]
    R --> X["Run with argv"]
```
The program never sees what you typed.

???
The shell splits your line into words, expands variables and globs, removes quotes and sets up redirections. Only then does it start the program with a list of arguments. If you can run these steps in your head, nothing the shell does will surprise you.

---

<!-- layout: bullets -->
# Three channels every program gets
- **fd 0** stdin: input, the keyboard by default
- **fd 1** stdout: normal output, the terminal
- **fd 2** stderr: errors, also the terminal
- Pipes and redirection repoint these before start

???
Every process starts with three file descriptors. Zero is input, one is output and two is errors. Redirection and pipes simply point these numbers somewhere else before the program runs.

---

<!-- layout: code -->
# Look before you leap
```bash
pwd; ls -la              # where am I, what is here
stat notes.txt           # size, inode, permissions
du -xh --max-depth=1 /var | sort -h
df -h                    # free space per filesystem
find /var/log -name '*.gz' -mtime +7 -print
```

???
These are the read-only commands for finding your way around. du and sort together show which directory is biggest. find with print previews a set of files before you do anything to them.

---

<!-- layout: statement -->
# rm -rf has no undo
Preview with ls or find -print, then delete the same path.

???
There is no recycle bin on a server. Before any recursive delete, run the same path through ls or find with print and read the list. Never build the path from a variable that might be empty.

---

<!-- layout: code -->
# Guard every destructive command
```bash
# WRONG: empty LOG_DIR makes this rm -rf /*
rm -rf $LOG_DIR/*

# Better: stop if empty, quote, end options
rm -rf -- "${LOG_DIR:?}"/*

# Best for cleanup by age: preview, then delete
find /var/log/app -name 'app.log.*' -mtime +7 -print
find /var/log/app -name 'app.log.*' -mtime +7 -delete
```

???
The first line is the classic disaster: if the variable is empty, the shell expands it to slash star. The question-mark form stops with an error instead, and the double dash stops file names being read as flags. For age-based cleanup, find with print and then delete is the safest pattern.

---

<!-- layout: section -->
# Expansion
Globs, variables and quotes.

???
Now we look closely at the expansion step, because that is where most shell bugs live. Three things get expanded: globs, variables and command substitutions.

---

<!-- layout: bullets -->
# Glob rules that bite
- `*` skips names starting with a dot
- `?` matches exactly one character
- An unmatched glob stays as literal text
- `{a,b}` expands even if no file exists

???
Star does not match dotfiles, so rm star leaves dot env behind. If a pattern matches nothing, bash passes the pattern through unchanged by default. Brace expansion is different from globbing, because it generates words whether or not files exist.

---

<!-- layout: anim -->
# Why you quote variables

```anim
{
  "type": "array",
  "title": "Arguments rm receives",
  "frames": [
    { "values": ["rm", "$f"], "highlight": [1], "caption": "f holds the name my file.txt." },
    { "values": ["rm", "my", "file.txt"], "highlight": [1, 2], "caption": "Unquoted, it splits into two arguments." },
    { "values": ["rm", "my", "file.txt"], "muted": [1, 2], "caption": "rm looks for the wrong files." },
    { "values": ["rm", "\"$f\""], "highlight": [1], "caption": "Now with double quotes." },
    { "values": ["rm", "my file.txt"], "done": [1], "caption": "One argument: the right file." }
  ]
}
```

Quote every variable unless you want splitting.

???
The variable holds a name with a space. Without quotes, the shell splits it into two arguments, and rm looks for files called my and file dot t x t. With double quotes, the value stays one argument and rm deletes the right file.

---

<!-- layout: section -->
# Pipes and redirection
Repoint the three channels.

???
With expansion understood, we can connect commands. Redirection points a descriptor at a file, and a pipe connects one program's output to the next one's input.

---

<!-- layout: compare -->
# Order of 2>&1 matters
## > file 2>&1
- stdout goes to the file
- stderr copies stdout: the file
- Both streams captured
## 2>&1 > file
- stderr copies stdout: the terminal
- Then stdout moves to the file
- Errors still on screen

???
Redirections apply left to right, and two greater-than ampersand one means copy what descriptor one points to right now. In the first form, that is already the file. In the second, it is still the terminal, so errors escape.

---

<!-- layout: anim -->
# A pipeline finds the big directory

```anim
{
  "type": "graph",
  "title": "du | sort | tail",
  "nodes": [
    { "id": "du", "label": "du -xh", "col": 0, "row": 1 },
    { "id": "sort", "label": "sort -h", "col": 2, "row": 1 },
    { "id": "tail", "label": "tail -n 3", "col": 4, "row": 1 },
    { "id": "tty", "label": "Terminal", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "du", "to": "sort", "label": "pipe" },
    { "from": "sort", "to": "tail", "label": "pipe" },
    { "from": "tail", "to": "tty", "label": "stdout" },
    { "from": "du", "to": "tty", "label": "stderr" }
  ],
  "frames": [
    { "active": ["du", "sort"], "edges": [["du", "sort"]], "caption": "du writes one size per directory into the pipe." },
    { "active": ["sort", "tail"], "edges": [["sort", "tail"]], "status": { "sort": "smallest first" }, "caption": "sort -h orders human sizes like 2.1G and 41G." },
    { "active": ["tail", "tty"], "edges": [["tail", "tty"]], "status": { "tail": "3 biggest" }, "caption": "tail keeps the last three lines: the biggest." },
    { "active": ["du", "tty"], "edges": [["du", "tty"]], "status": { "du": "errors" }, "caption": "Permission errors from du skip the pipe and go to the terminal." }
  ]
}
```

stderr skips the pipe on purpose.

???
du writes a size for each directory into the pipe. sort with dash h understands human sizes and orders them smallest first. tail keeps the last three, which are the biggest. Any errors from du travel on standard error, which skips the pipe and stays visible.

---

<!-- layout: bullets -->
# Exit status
- `0` means success; anything else is failure
- `$?` holds the last command's status
- `&&` runs on success, `||` on failure
- A pipeline reports its **last** command unless `pipefail`

???
Every command returns a number, and zero means it worked. You chain commands with double ampersand and double bar. Watch out for pipelines: without pipefail, a failure early in the pipe is hidden.

---

<!-- layout: bullets -->
# Getting help
- `man ls`; search with `/`, quit with `q`
- `man 5 passwd` picks the file-format section
- `man -k word` searches descriptions
- `ls --help`, `help cd`, `type -a echo`

???
You do not need to remember flags. Man pages are organised into sections, so the passwd command and the passwd file have different pages. help covers bash builtins, and type tells you what a name actually is.

---

<!-- layout: quiz -->
# The current app.log was deleted but df shows no space freed. Why?
- The filesystem caches deletes for an hour
- A process still has the file open (correct)
- rm only deletes the name in the current shell
- df only updates after a reboot

???
Deleting a file removes its name, but the data stays until every process closes it. The app still has its log open, so the space is held. Truncate the file or have the app reopen its logs instead.

---

<!-- layout: recap -->
# Recap
- The shell expands your line before the program runs
- Quote variables; preview with `echo`
- Preview deletes with `find -print`; guard with `${var:?}`
- `> file 2>&1` captures both streams
- Pipes connect stdout to stdin; check exit status

???
Predict expansion, quote your variables and preview every destructive command. Redirection order matters, and pipes are how small tools combine into answers. Next lesson, we use those pipes to process text and logs with grep, sed, awk and jq.
