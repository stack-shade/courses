---
title: "Processes and signals"
subtitle: "Module 1: The Linux command line"
---

<!-- layout: title -->
# Processes and signals
What runs on a machine, how to inspect it, and how to stop it cleanly.

???
This lesson is about processes: how they are created, how to see what they are doing, and how to control them with signals. The practical payoff is clean deploys, fast CPU debugging and understanding why containers sometimes take ten seconds to stop.

---

<!-- layout: numbers -->
# Every deploy drops requests
- **200 req/s** at **150 ms** each
- **30 requests** in flight at any moment
- **kill -9** resets all of them
- **10 deploys/day** means about **300** failures

???
In-flight requests are arrival rate times duration: two hundred times zero point one five is thirty. kill dash nine ends the process instantly, so those thirty connections are reset on every deploy. Switching to SIGTERM and a graceful shutdown fixes it.

---

<!-- layout: diagram -->
# Processes form a tree
```mermaid
flowchart TD
    S["systemd PID 1"] --> SSH["sshd"]
    S --> NG["nginx master"]
    S --> APP["orders API"]
    NG --> W["nginx worker"]
    SSH --> B["bash"]
    B --> T["top"]
```
Every process has a parent, up to PID 1.

???
The kernel starts systemd as PID one, and every other process descends from it. Your shell is one branch of the tree. When you run a command, the shell creates a child process for it.

---

<!-- layout: bullets -->
# fork, exec, wait
- **fork**: the parent makes a copy with a new PID
- **exec**: the child swaps in a new program, same PID
- **exit**: the child leaves a status code
- **wait**: the parent collects that status

???
New processes are made in two steps. Fork copies the parent, and exec replaces the program in the child. When the child exits, its parent must call wait to collect the status, which matters when we get to zombies.

---

<!-- layout: code -->
# Inspecting processes
```bash
ps -ef --forest                            # the whole tree
ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head
pgrep -a nginx                             # PIDs by name
top                                        # live; P = CPU, M = memory
grep -E '^(State|PPid|VmRSS)' /proc/4121/status
ls -l /proc/4121/fd                        # open files and sockets
```

???
ps gives a snapshot, top gives a live view, and pgrep finds PIDs by name. All of them read slash proc. The status file shows state, parent and resident memory, and the fd directory lists every open file and socket.

---

<!-- layout: compare -->
# States that matter
## Normal
- `R` running or runnable
- `S` sleeping, waiting for an event
- `I` idle kernel thread
## Worth a look
- `D` stuck on I/O, even SIGKILL waits
- `T` stopped by Ctrl-Z or SIGSTOP
- `Z` zombie, parent has not called wait

???
Most processes sit in S most of the time, which is fine. Many processes in D point at a disk or network storage problem. A growing number of zombies points at a buggy parent.

---

<!-- layout: section -->
# Signals
Small messages that ask, or force, a process to act.

???
Signals are how you, the shell and supervisors like systemd talk to running processes. Most can be caught and handled. Two cannot.

---

<!-- layout: numbers -->
# The signals you will use
- **15 SIGTERM** please shut down; can be handled
- **9 SIGKILL** stop now; cannot be caught
- **1 SIGHUP** hang-up; many daemons reload config
- **2 SIGINT** Ctrl-C; **20 SIGTSTP** Ctrl-Z

???
SIGTERM is the default for kill, and well-behaved apps shut down cleanly on it. SIGKILL is handled by the kernel and the process never gets a say. SIGHUP often means reload, and Ctrl-C and Ctrl-Z send SIGINT and SIGTSTP.

---

<!-- layout: anim -->
# Graceful shutdown

```anim
{
  "type": "sequence",
  "title": "Graceful shutdown with SIGTERM",
  "participants": ["Supervisor", "App", "Clients", "Database"],
  "messages": [
    { "from": "Supervisor", "to": "App", "label": "SIGTERM", "caption": "The supervisor asks the app to stop." },
    { "from": "App", "to": "App", "label": "stop accepting new connections", "caption": "The handler closes the listening socket." },
    { "from": "App", "to": "Clients", "label": "finish 30 in-flight responses", "caption": "Running requests complete." },
    { "from": "App", "to": "Database", "label": "commit and close pool", "caption": "Work is committed cleanly." },
    { "from": "App", "to": "Supervisor", "label": "exit 0", "caption": "The app exits inside the grace period." },
    { "from": "Supervisor", "to": "App", "label": "SIGKILL only if still running", "caption": "Only a hung app is force-killed." }
  ]
}
```

SIGKILL is the fallback, not the first move.

???
The supervisor sends SIGTERM. The app stops accepting new connections, finishes the thirty requests in flight, commits its work and closes its database pool. Then it exits on its own. Only if it is still running after the grace period does the supervisor send SIGKILL.

---

<!-- layout: numbers -->
# Grace periods before SIGKILL
- **90 s** systemd default `TimeoutStopSec`
- **10 s** `docker stop` default
- **30 s** Kubernetes `terminationGracePeriodSeconds`

???
Every common supervisor uses the same pattern with a different default. Your app must finish within the window. Set the window longer than your slowest legitimate request.

---

<!-- layout: code -->
# Exit codes after a signal
```text
$ sleep 300 & kill -TERM $!; wait $!; echo "exit=$?"
exit=143      # 128 + 15, SIGTERM
$ sleep 300 & kill -KILL $!; wait $!; echo "exit=$?"
exit=137      # 128 + 9, SIGKILL or the OOM killer
```

???
Shells report death by signal as one hundred twenty-eight plus the signal number. One forty-three means SIGTERM and one thirty-seven means SIGKILL. You will see one thirty-seven in container statuses after a stop timeout or an out-of-memory kill.

---

<!-- layout: anim -->
# Orphans are adopted by PID 1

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
    { "active": ["init", "sh", "app"], "edges": [["init", "sh"], ["sh", "app"]], "caption": "bash 500 is the worker's parent." },
    { "active": ["sh"], "muted": ["app2"], "status": { "sh": "exited" }, "caption": "bash exits first: the worker is orphaned." },
    { "active": ["init", "app2"], "edges": [["init", "app2"]], "muted": ["sh", "app"], "status": { "app2": "PPID 1" }, "caption": "The kernel reparents it to PID 1." },
    { "active": ["init"], "muted": ["sh", "app"], "status": { "app2": "reaped" }, "caption": "PID 1 calls wait() when it exits." }
  ]
}
```

In a container, your app may be PID 1.

???
The worker's parent, bash, exits first, so the worker becomes an orphan. The kernel reparents it to PID one. When the worker later exits, systemd calls wait and the zombie entry is cleared. In a container, your app may be PID one and has to do this job itself.

---

<!-- layout: bullets -->
# PID 1 in a container
- No default actions for unhandled signals
- Unhandled SIGTERM: stop waits, then exit **137**
- Must reap orphaned children itself
- Fix: handle SIGTERM, or use `tini` or `--init`

???
The kernel protects PID one in a namespace from signals it has no handler for. So an app that relies on the default SIGTERM action ignores docker stop and is killed after ten seconds. A tiny init forwards signals and reaps zombies.

---

<!-- layout: compare -->
# Keeping work running
## Quick and fragile
- `cmd &` dies with the session
- `nohup cmd &` ignores SIGHUP
- No restart, no limits
## Supervised
- `tmux` for interactive work
- `systemd-run --unit=job cmd`
- Logs in the journal, clean stop

???
Background jobs with an ampersand die when your SSH session ends. nohup survives the hang-up but nothing restarts it. For anything that matters, run it under systemd, even as a transient unit.

---

<!-- layout: quiz -->
# kill -9 does not stop a process in state D. Why?
- SIGKILL needs root to work on D processes
- It is waiting on I/O inside the kernel and cannot be interrupted yet (correct)
- D means it is a zombie that must be reaped
- D processes only respond to SIGTERM

???
D is uninterruptible sleep: the process is inside the kernel waiting for I/O, often a slow disk or a hung network filesystem. Signals are delivered only when that I/O returns or fails. Debug the storage, not the process.

---

<!-- layout: recap -->
# Recap
- Processes form a tree from PID 1, made by fork and exec
- `ps`, `top` and `/proc/PID` show state, memory and files
- SIGTERM first, wait the grace period, then SIGKILL
- 137 means killed; 143 means terminated
- Zombies are fixed at the parent; PID 1 reaps orphans

???
That closes module one. You can now navigate a system, process its text, control access and manage its processes. Module two goes underneath: scripts, services, storage, memory and networking.
