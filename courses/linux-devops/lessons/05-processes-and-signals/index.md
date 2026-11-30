---
title: "Processes and signals"
slug: "05-processes-and-signals"
number: 5
module: "command-line"
summary: "Process trees, states, signals, graceful shutdown, zombies, jobs and priorities, and inspecting what runs."
objectives:
  - "Inspect processes with ps, top and /proc"
  - "Stop and control processes with the right signal, and explain graceful shutdown"
  - "Explain zombies, orphans and why PID 1 is special"
  - "Run jobs in the background and adjust CPU priority"
prerequisites: ["02-the-shell-and-files", "04-users-permissions-and-sudo"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "signal(7): overview of signals (man7.org)"
    url: "https://man7.org/linux/man-pages/man7/signal.7.html"
  - title: "proc_pid(5): /proc/pid/ process information (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/proc_pid.5.html"
  - title: "ps(1) (man7.org)"
    url: "https://man7.org/linux/man-pages/man1/ps.1.html"
  - title: "wait(2): wait for a child to change state (man7.org)"
    url: "https://man7.org/linux/man-pages/man2/wait.2.html"
  - title: "The /proc filesystem (Linux kernel documentation)"
    url: "https://docs.kernel.org/filesystems/proc.html"
  - title: "systemd.kill(5): process killing procedure (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/systemd.kill.5.html"
---

## Why this matters

Every deploy of an orders API drops a handful of requests. The deploy script stops the old version with `kill -9`, starts the new one, and moves on. At 200 requests per second with an average request time of 150 ms, about 200 × 0.15 = 30 requests are in flight at any moment. `kill -9` ends the process instantly, so those 30 requests get a reset connection. Ten deploys a day means about 300 failed requests a day, from deploys alone, plus any half-written database work those requests left behind.

The fix is one character: send signal 15 (`SIGTERM`) instead of 9 (`SIGKILL`), and make the app finish its in-flight requests before exiting. But to know *why* that works, and to debug the cases where it does not, such as an app in a container that ignores `SIGTERM` and takes exactly 10 seconds to stop, you need a clear model of what a process is, how processes relate to each other and how signals reach them.

The same model answers the other daily questions: what is using all the CPU, why there are "defunct" processes in `ps`, and why a job died when you closed your laptop.

## Mental model

A **process** is a running program: code plus its own memory, open files, a user identity and a current state. The kernel gives each one a **process ID (PID)**. Every process except the first is created by another process, its **parent**, so processes form a tree rooted at PID 1.

```mermaid
flowchart TD
    S["systemd PID 1"] --> SSH["sshd"]
    S --> NG["nginx master"]
    S --> APP["orders API"]
    NG --> W1["nginx worker"]
    NG --> W2["nginx worker"]
    SSH --> SS["sshd session"]
    SS --> B["bash"]
    B --> T["top"]
```

Notice that your shell is just a branch of this tree. When you run `top`, bash creates a child process for it. When you log out, the kernel and sshd tell that branch to end.

New processes are created in two steps:

1. **fork**: the parent makes a near-copy of itself. The child gets a new PID and the parent's PID as its **PPID**.
2. **exec**: the child replaces its program with a new one, such as `/usr/bin/top`, keeping its PID, open file descriptors and environment.

Here is what happens when bash runs `top`:

```mermaid
sequenceDiagram
    participant B as bash PID 500
    participant K as Kernel
    participant C as child PID 501
    B->>K: fork()
    K-->>C: new process, copy of bash
    C->>K: exec("/usr/bin/top")
    Note over C: now running top, same PID 501
    B->>K: wait() for 501
    C->>K: exit(0)
    K-->>B: child 501 exited with status 0
```

Notice that the PID belongs to the process, not the program. PID 501 was bash for a moment and then became `top`. The parent waits, and the kernel hands it the child's exit status when the child ends.

When a child exits, it leaves an **exit status** for its parent to collect with `wait()`. **Signals** are small asynchronous messages, identified by a number, that the kernel delivers to a process: "please stop", "stop now", "your child exited", "reload your config". Almost everything in this lesson builds on these three ideas: the tree, fork plus exec, and signals.

## Inspecting processes

### ps: a snapshot

`ps` prints a snapshot of processes. Two styles of flags exist, BSD style (no dash) and UNIX style (dash), and both are worth knowing:

```bash
ps aux                     # BSD style: every process, with user, CPU and memory
ps -ef                     # UNIX style: every process, with PPID
ps -ef --forest            # draw the tree
ps -o pid,ppid,user,stat,ni,etime,cmd -p 4121   # custom columns for one PID
ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head    # top CPU users
pgrep -a nginx             # PIDs and command lines matching a name
pstree -p                  # tree view with PIDs (from the psmisc package)
```

A custom `ps` for a background `sleep` started from bash, on a real system:

```text
    PID    PPID STAT  NI     ELAPSED CMD
 113317  113314 S      0       00:00 sleep 300
```

### Process states

The `STAT` column is the process state. The first letter is the one that matters:

| Code | State | What it means | Worry when |
|---|---|---|---|
| `R` | Running or runnable | On a CPU or waiting in the run queue | Many `R` for long: CPU saturated |
| `S` | Interruptible sleep | Waiting for an event: input, a timer, a socket | Normal for most processes |
| `D` | Uninterruptible sleep | Waiting on I/O inside the kernel; cannot be interrupted, even by `SIGKILL` | Many `D`: disk or network storage problem |
| `T` | Stopped | Paused by `SIGSTOP` or Ctrl-Z | Forgotten stopped jobs |
| `Z` | Zombie | Exited, but the parent has not collected its status | Growing numbers: a parent bug |
| `I` | Idle | Idle kernel thread | Never; ignore |

A process moves between these states many times a second:

```mermaid
stateDiagram-v2
    [*] --> Runnable: fork
    Runnable --> Running: scheduled on a CPU
    Running --> Runnable: time slice used up
    Running --> Sleeping: waits for I/O or a timer
    Sleeping --> Runnable: event arrives
    Running --> Stopped: SIGSTOP or Ctrl-Z
    Stopped --> Runnable: SIGCONT
    Running --> Zombie: exit
    Zombie --> [*]: parent calls wait
```

Notice that `ps` shows both runnable and running as `R`, and both kinds of sleep (`S` and `D`) as "Sleeping" here. The only way out of the zombie state is the parent's `wait()`.

Extra characters add detail: `s` is a session leader, `+` is in the foreground process group, `<` has high priority and `N` low priority.

### top: live view

`top` refreshes every few seconds. The header summarises the machine; the table lists processes sorted by CPU. A simplified header:

```text
top - 10:31:02 up 34 days,  2 users,  load average: 3.91, 3.52, 2.10
Tasks: 214 total,   4 running, 210 sleeping,   0 stopped,   0 zombie
%Cpu(s): 92.1 us,  3.2 sy,  0.0 ni,  4.1 id,  0.0 wa,  0.3 hi,  0.3 si,  0.0 st
```

Useful keys inside `top`: `P` sort by CPU, `M` sort by memory, `1` show each CPU, `c` show full command lines, `k` send a signal, `q` quit. `us` is time in user code, `sy` in the kernel, `wa` waiting on I/O, and `st` stolen by the hypervisor on a VM. Lesson 9 goes deeper on load average and CPU time. `htop` is a friendlier alternative where installed.

### /proc/PID: the source of truth

Every tool above reads `/proc`. Each process has a directory named after its PID:

```bash
grep -E '^(Name|State|PPid|Uid|VmRSS|Threads)' /proc/4121/status
tr '\0' ' ' < /proc/4121/cmdline; echo   # full command line
ls -l /proc/4121/exe /proc/4121/cwd       # binary and working directory
ls -l /proc/4121/fd                       # open files and sockets
sudo cat /proc/4121/environ | tr '\0' '\n' # environment variables
```

```text
Name:	sleep
State:	S (sleeping)
PPid:	113314
Uid:	1000	1000	1000	1000
VmRSS:	     864 kB
Threads:	1
```

`VmRSS` is the resident memory actually in RAM. The four `Uid` numbers are the real, effective, saved and filesystem UIDs from lesson 4. `/proc/PID/fd` is how you find which files a process has open, including deleted log files that still hold disk space. Reading another user's `environ` or `fd` needs root, because those can contain secrets.

## Signals

### The signals you will use

`kill -l` lists them all. The ones that matter in practice:

| Signal | Number | Default action | Typical use |
|---|---|---|---|
| `SIGHUP` | 1 | Terminate | Terminal closed; many daemons treat it as "reload config" |
| `SIGINT` | 2 | Terminate | Ctrl-C in a terminal |
| `SIGQUIT` | 3 | Terminate and dump core | Ctrl-\ ; some runtimes print thread dumps |
| `SIGKILL` | 9 | Terminate; cannot be caught or ignored | Last resort |
| `SIGTERM` | 15 | Terminate | Polite "please shut down"; the default for `kill` |
| `SIGSTOP` | 19 | Stop; cannot be caught | Pause a process |
| `SIGCONT` | 18 | Continue | Resume a stopped process |
| `SIGTSTP` | 20 | Stop | Ctrl-Z in a terminal |
| `SIGCHLD` | 17 | Ignore | Sent to a parent when a child exits or stops |
| `SIGUSR1`, `SIGUSR2` | 10, 12 | Terminate | App-defined, for example "reopen log files" |

Signal numbers above are for x86 and ARM Linux; a few differ on other architectures, which is one reason to use names. A process can **catch** most signals with a handler, **ignore** them, or accept the **default action**. `SIGKILL` and `SIGSTOP` are the exceptions: the kernel acts on them directly, and the process never gets a say.

Sending signals:

```bash
kill 4121              # SIGTERM by default
kill -TERM 4121        # same, explicit
kill -HUP 4121         # ask a daemon to reload
kill -KILL 4121        # cannot be caught: last resort
pkill -TERM -f 'gunicorn orders'   # by pattern on the full command line
systemctl kill -s HUP nginx.service # signal a whole service
```

You can only signal your own processes unless you are root.

### Graceful shutdown

The difference between `SIGTERM` and `SIGKILL` is the difference between a clean deploy and dropped requests. A well-behaved server catches `SIGTERM`, stops accepting new connections, finishes the requests it has, closes database connections and exits.

```anim
{
  "type": "sequence",
  "title": "Graceful shutdown with SIGTERM",
  "participants": ["Supervisor", "App", "Clients", "Database"],
  "messages": [
    { "from": "Supervisor", "to": "App", "label": "SIGTERM", "caption": "The supervisor, such as systemd, asks the app to stop." },
    { "from": "App", "to": "App", "label": "stop accepting new connections", "caption": "The handler closes the listening socket first." },
    { "from": "App", "to": "Clients", "label": "finish 30 in-flight responses", "caption": "Requests already running complete normally." },
    { "from": "App", "to": "Database", "label": "commit and close pool", "caption": "Work is committed and connections closed cleanly." },
    { "from": "App", "to": "Supervisor", "label": "exit 0", "caption": "The app exits on its own, well inside the grace period." },
    { "from": "Supervisor", "to": "App", "label": "SIGKILL only if still running", "caption": "Only a hung app is force-killed after the timeout." }
  ]
}
```

Notice that `SIGKILL` is the supervisor's fallback, not its first move. Every common supervisor follows this pattern:

- **systemd** sends `SIGTERM` (configurable with `KillSignal=`) to the service's processes, waits `TimeoutStopSec=` (90 seconds by default), then sends `SIGKILL`.
- **docker stop** sends `SIGTERM` (or the image's `STOPSIGNAL`), waits 10 seconds by default, then `SIGKILL`.
- **Kubernetes** sends `SIGTERM` and waits `terminationGracePeriodSeconds`, 30 seconds by default, before `SIGKILL`.

Your job as the app author is to finish within that window. Your job as the operator is to set the window longer than your slowest legitimate request.

### Exit codes after a signal

When a process dies from a signal, shells report exit status 128 plus the signal number. You will see these numbers in CI logs, container statuses and systemd:

```text
$ sleep 300 & kill -TERM $!; wait $!; echo "exit=$?"
exit=143
$ sleep 300 & kill -KILL $!; wait $!; echo "exit=$?"
exit=137
```

143 is 128 + 15 (`SIGTERM`) and 137 is 128 + 9 (`SIGKILL`). A container that exits with 137 was force-killed, either after a stop timeout or by the kernel's out-of-memory killer, which also uses `SIGKILL`. Lesson 9 covers the OOM killer.

## Parents, zombies, orphans and PID 1

### Zombies

When a process exits, the kernel frees its memory and files but keeps a tiny entry: its PID and exit status. That entry waits until the parent calls `wait()` to collect it. Until then, the child is a **zombie**, shown as `Z` and `<defunct>`:

```text
    PID    PPID STAT COMMAND
 158705  158698 S    python3
 158708  158705 Z    python3 <defunct>
```

This was produced by a Python parent that forked a child which exited immediately, while the parent never called `wait()`. A zombie uses no CPU or memory, so a few are harmless. But each holds a PID, and PIDs are limited (`/proc/sys/kernel/pid_max`), so a parent that leaks thousands of zombies can eventually stop new processes from starting. You cannot kill a zombie, because it is already dead. You fix or restart the *parent*.

### Orphans and PID 1

If a parent exits before its child, the child becomes an **orphan**. The kernel **reparents** it to PID 1 (or to the nearest ancestor that has marked itself a "subreaper"). PID 1's job then includes calling `wait()` on these adopted children, so they do not stay zombies forever. systemd does this.

```anim
{
  "type": "graph",
  "title": "A child is orphaned and reaped",
  "nodes": [
    { "id": "init", "label": "systemd PID 1", "col": 2, "row": 0 },
    { "id": "sh", "label": "bash 500", "col": 1, "row": 1 },
    { "id": "app", "label": "worker 501", "col": 1, "row": 2 },
    { "id": "app2", "label": "worker 501", "col": 3, "row": 2 }
  ],
  "edges": [
    { "from": "init", "to": "sh" },
    { "from": "sh", "to": "app" },
    { "from": "init", "to": "app2", "label": "adopted" }
  ],
  "frames": [
    { "active": ["init", "sh", "app"], "edges": [["init", "sh"], ["sh", "app"]], "caption": "bash 500 started worker 501, so the worker's PPID is 500." },
    { "active": ["sh"], "muted": ["app2"], "status": { "sh": "exited" }, "caption": "bash exits first. Worker 501 is now an orphan." },
    { "active": ["init", "app2"], "edges": [["init", "app2"]], "muted": ["sh", "app"], "status": { "app2": "PPID 1" }, "caption": "The kernel reparents the worker to PID 1." },
    { "active": ["init"], "muted": ["sh", "app"], "status": { "app2": "reaped" }, "caption": "When the worker exits, PID 1 calls wait() and the zombie is cleared." }
  ]
}
```

Notice that reaping only works if PID 1 actually calls `wait()`. On a normal host, systemd always does.

Containers change this. Inside a container's PID namespace, your app may *be* PID 1. That has two consequences:

1. **Signals.** The kernel does not apply default actions to PID 1 in a namespace for signals it has not installed a handler for. An app that relies on the default "terminate on `SIGTERM`" will ignore `docker stop`, sit for 10 seconds, and then be `SIGKILL`ed with exit code 137.
2. **Zombies.** If your app spawns children and never reaps orphans, zombies pile up.

The fix is either to handle `SIGTERM` in the app, or to run a tiny init as PID 1 that forwards signals and reaps children, such as `tini` or Docker's `--init` flag. Module 4 returns to this.

## Jobs, sessions and priority

### Foreground and background jobs

In an interactive shell, each command line you start is a **job**:

```bash
long_task &          # start in the background; the shell prints [1] 4121
jobs                 # list jobs
fg %1                # bring job 1 to the foreground
# press Ctrl-Z       # stop the foreground job (SIGTSTP)
bg %1                # continue it in the background
kill %1              # signal a job by job number
```

When you close the terminal or your SSH connection drops, the shell's session gets `SIGHUP`, and by default that ends its jobs. Three ways around it, from worst to best:

- `nohup long_task > task.log 2>&1 &` makes the command ignore `SIGHUP`. Quick, but nothing restarts it if it crashes.
- A terminal multiplexer such as `tmux` or `screen` keeps a session alive on the server; you reattach later. Good for interactive work.
- For anything that must keep running, make it a **service**. `systemd-run --unit=reindex /usr/local/bin/reindex.sh` starts a one-off command as a transient systemd unit, with logs in the journal. Lesson 7 writes proper unit files.

### CPU priority: nice

The scheduler shares CPU time between runnable processes. The **nice value**, from -20 (highest priority) to 19 (lowest), adjusts each process's share. Default is 0. Anyone can make their own processes *nicer* (higher number); only root can lower the number.

```bash
nice -n 10 tar czf backup.tgz /srv/data   # start with lower priority
renice -n 10 -p 4121                      # change a running process
ionice -c3 -p 4121                        # idle I/O class: only use idle disk time
```

```text
$ renice -n 10 -p 113317
113317 (process ID) old priority 0, new priority 10
$ renice -n -5 -p 113314
renice: failed to set priority for 113314 (process ID): Permission denied
```

Nice only matters when the CPU is contended. On an idle machine, a nice-19 process still gets all the CPU it wants. For hard limits ("this job may use at most 1 CPU"), use cgroups, which systemd exposes as `CPUQuota=` and which containers use underneath (module 4).

## Worked example

After a deploy, the orders API on `web1` will not stop cleanly, and the CPU is pinned. You investigate step by step (output simplified, PIDs illustrative).

```anim
{
  "type": "terminal",
  "title": "Find and stop a stuck process",
  "frames": [
    { "lines": ["$ ps -eo pid,ppid,stat,%cpu,etime,cmd --sort=-%cpu | head -3", "    PID    PPID STAT %CPU     ELAPSED CMD", "   4121       1 Rl   99.8    02:14:07 /srv/orders/bin/orders-api", "   4380    4121 Z     0.0       01:02 [orders-api] <defunct>"], "caption": "One process uses a full CPU and has a zombie child. (Simplified.)" },
    { "lines": ["$ grep -E '^(State|Threads|VmRSS)' /proc/4121/status", "State:\tR (running)", "Threads:\t24", "VmRSS:\t  812344 kB"], "caption": "It is running, with 24 threads and about 793 MiB resident." },
    { "lines": ["$ sudo kill -TERM 4121", "$ sleep 30; ps -p 4121 -o pid,stat,cmd", "    PID STAT CMD", "   4121 Rl   /srv/orders/bin/orders-api"], "caption": "SIGTERM first. After 30 s it is still running, so it ignores or hangs on it." },
    { "lines": ["$ sudo kill -KILL 4121", "$ ps -p 4121 -o pid,stat,cmd", "    PID STAT CMD", "$ ps -eo stat | grep -c '^Z'", "0"], "caption": "SIGKILL ends it. Its zombie child is reparented and reaped." }
  ]
}
```

Notice the order: look, try `SIGTERM`, wait a bounded time, and only then `SIGKILL`. And notice that killing the parent also cleared the zombie, because PID 1 adopted and reaped it.

Step by step:

1. **Find the process.** `ps ... --sort=-%cpu` puts the busiest process first: PID 4121, parent PID 1 (started by systemd), state `R` with 99.8% of one CPU for over two hours. The `l` in `Rl` means multi-threaded.
2. **Read its details.** `/proc/4121/status` shows 24 threads and 812,344 kB, about 793 MiB, of resident memory. `ls -l /proc/4121/fd | wc -l` would show how many files and sockets it holds.
3. **Ask politely.** `kill -TERM 4121`, then wait. A healthy app would exit within its shutdown budget, say 30 seconds for this service.
4. **Force it.** It is still running, so the app either ignores `SIGTERM` or is stuck in a loop that never checks for shutdown. `kill -KILL 4121` ends it. Any requests in flight are lost, which is the cost.
5. **Check the side effects.** The zombie child is gone: when 4121 died, the kernel reparented the zombie to PID 1, and systemd reaped it.
6. **Fix the cause.** Two bugs surfaced: the app does not handle `SIGTERM`, and it never reaps its children. Add a `SIGTERM` handler that drains requests, and have the parent `wait()` for its workers. In the systemd unit, set `TimeoutStopSec=30` so a hang is force-killed after 30 seconds rather than the 90-second default. Restart the service with `sudo systemctl restart orders` rather than starting it by hand, so systemd supervises it.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `SIGTERM` then wait | Clean shutdown, no lost work | Takes up to the grace period; the app must handle it | Always the first choice |
| `SIGKILL` | Always works (except `D` state) | Drops in-flight work, skips cleanup, can leave lock files and partial writes | The process ignored `SIGTERM` within the grace period |
| `SIGHUP` to reload | No downtime for config changes | Only if the program supports it; semantics vary | Daemons documented to reload on HUP, such as Nginx |
| `nohup` or `&` | Instant background job | No restart, logging or limits | Quick one-off tasks you are watching |
| systemd service | Restarts, logs, limits, clean stop | A unit file to write | Anything that must keep running |
| `nice` and `ionice` | Polite background work | Only matters under contention; not a hard cap | Backups and batch jobs on busy machines |

Failure modes to plan for:

- **`SIGTERM` ignored.** Often an app running as PID 1 in a container without a handler, or a shell script that runs the app as a child and does not forward signals. Use `exec` in wrapper scripts so the app replaces the shell, or use a small init.
- **Processes stuck in `D`.** Not even `SIGKILL` works until the I/O returns. Look at the storage or network filesystem, not the process.
- **Zombie build-up.** A parent never calls `wait()`. Fix the parent; killing zombies does nothing.
- **Grace period shorter than requests.** Long uploads or reports get cut off at every deploy. Set the stop timeout above your slowest legitimate request, or move long work to a queue.

## Common mistakes

- **Reaching for `kill -9` first:** it skips cleanup, drops in-flight requests and can corrupt partial writes. Send `SIGTERM`, wait a bounded time, then `SIGKILL`.
- **Trying to kill a zombie:** it is already dead and only its parent can clear it. Fix or restart the parent.
- **Running long jobs with `&` over SSH:** the job dies on disconnect or is never restarted. Use `tmux` for interactive work and a systemd service for anything that matters.
- **Wrapper scripts that do not `exec`:** the shell receives `SIGTERM` and the app never does. End wrapper scripts with `exec /path/to/app "$@"`.
- **`pkill` with a loose pattern:** `pkill -f python` kills every Python process, including other people's tools. Check with `pgrep -a -f 'pattern'` first.
- **Assuming `nice` caps CPU:** a nice-19 process still uses an idle CPU fully. Use cgroups (`CPUQuota=`) for hard limits.

## In an interview

DevOps, SRE and backend interviews ask "what is the difference between `SIGTERM` and `SIGKILL`?", "what is a zombie process?", "a container takes 10 seconds to stop; why?", "what does exit code 137 mean?" or "how do you find what is using the CPU?" Backend interviews link it to graceful shutdown during deploys.

A strong answer describes the process tree and fork plus exec, explains that `SIGTERM` can be caught for graceful shutdown while `SIGKILL` and `SIGSTOP` cannot, walks through the supervisor pattern (`SIGTERM`, grace period, then `SIGKILL`) with real defaults, decodes 128 + N exit codes, explains zombies as un-reaped exit statuses fixed at the parent, and knows that PID 1 in a container needs to handle signals and reap children.

Likely follow-ups:

- **"How do you make a deploy drop zero requests?"** Stop sending new traffic first (remove the instance from the load balancer or fail its readiness check), then `SIGTERM`, let in-flight requests finish within the grace period, then exit. The app must handle `SIGTERM`.
- **"`kill -9` does not stop a process. Why?"** It is in uninterruptible sleep (`D`), usually waiting on a disk or network filesystem. It dies when the I/O completes or fails. Or it is a zombie, which is already dead.
- **"How would you debug a high-CPU process?"** `top` or `ps --sort=-%cpu` to find it, `/proc/PID/status` and `/proc/PID/fd` for context, then a profiler or `strace -p PID` to see what it is doing.

## Practice

1. A CI job log shows a test container exited with code 143, and another with 137. What happened to each?

> [!TIP]
> **Answer:** 143 is 128 + 15: it was stopped by `SIGTERM`, the polite signal, probably when the job was cancelled. 137 is 128 + 9: it was force-killed with `SIGKILL`, either after a stop grace period ran out or by the out-of-memory killer.

2. `ps` shows 3,000 processes in state `Z`, all with PPID 2210, a worker manager. What do you do?

> [!TIP]
> **Answer:** Zombies cannot be killed. The parent, PID 2210, is not calling `wait()`. Restart or fix the parent; when it exits, the zombies are reparented to PID 1, which reaps them. Then fix the bug so the manager reaps its workers.

3. You need to run a 2-hour backup on a busy web server over SSH. How do you start it so it survives a disconnect and hurts the web app as little as possible?

> [!TIP]
> **Answer:** Run it as a transient service with low priority, for example `sudo systemd-run --unit=backup --nice=10 -p IOSchedulingClass=idle /usr/local/bin/backup.sh`. It survives disconnects, logs to the journal (`journalctl -u backup`), and yields CPU and disk to the web app. `nohup nice -n 10 ionice -c3 ./backup.sh &` is a quicker but less observable alternative.

## Recap

- Processes form a tree from PID 1; new ones are made by fork then exec.
- `ps`, `top`, `pgrep` and `/proc/PID/` show what runs, its state, memory and open files.
- States: `R` running, `S` sleeping, `D` stuck on I/O, `T` stopped, `Z` zombie.
- `SIGTERM` (15) asks politely and can be handled; `SIGKILL` (9) cannot be caught.
- Supervisors send `SIGTERM`, wait a grace period (systemd 90 s, docker 10 s, Kubernetes 30 s), then `SIGKILL`.
- Exit code 128 + N means "killed by signal N": 143 is TERM, 137 is KILL.
- Zombies are fixed at the parent; orphans are adopted and reaped by PID 1, which matters in containers.
- Use services, not `&`, for long work; `nice` and `ionice` lower priority but do not cap usage.

## Further reading

- [signal(7)](https://man7.org/linux/man-pages/man7/signal.7.html): every signal, its default action and how handlers and masks work.
- [proc_pid(5)](https://man7.org/linux/man-pages/man5/proc_pid.5.html) and [proc_pid_status(5)](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html): the files under `/proc/PID/`, including `status` fields.
- [ps(1)](https://man7.org/linux/man-pages/man1/ps.1.html): output columns, state codes and both flag styles.
- [wait(2)](https://man7.org/linux/man-pages/man2/wait.2.html): how parents collect exit status and why zombies exist.
- [The /proc filesystem (kernel docs)](https://docs.kernel.org/filesystems/proc.html): the kernel's own description of `/proc`.
- [systemd.kill(5)](https://man7.org/linux/man-pages/man5/systemd.kill.5.html): how systemd stops services: `KillMode`, `KillSignal` and the escalation to `SIGKILL`.
