---
title: "Signals and process trees"
slug: "03-signals-and-process-trees"
number: 3
afterLesson: "05-processes-and-signals"
summary: "Start small process trees, send TERM, HUP, INT and KILL, trap them, and see how parents, children, process groups, orphans and zombies behave."
estimatedMinutes: 30
status: "review"
---

## Goal

When you stop a service, a container or a CI job, the system sends signals to a tree of processes. Whether that tree shuts down cleanly depends on who receives the signal and what each process does with it. In this lab you will:

- read the parent, process group and state columns of `ps`;
- send `TERM` to a parent that traps it and watch its children become orphans;
- fix that by forwarding the signal, and by signalling the whole process group;
- see that `KILL` cannot be trapped and how exit codes encode the signal (128 + N);
- make a zombie, fail to kill it, and reap it;
- find out why a background job in a script ignores Ctrl-C.

Every process the scripts start is recorded and killed on exit. No process outside the lab is signalled.

This lab goes with [Processes and signals](../../lessons/05-processes-and-signals/index.md).

## Setup

You need bash 4 or newer, procps (`ps`, `pgrep`) and Python 3.10 or newer. No sudo.

```bash
cd courses/linux-devops/labs/03-signals-and-process-trees
chmod +x signals.sh zombie.py
./signals.sh
```

The last command prints the list of scenarios. The PIDs in your output will differ from the ones below.

The `ps` columns you will use:

| Column | Meaning |
|---|---|
| `pid` | process ID |
| `ppid` | parent's process ID |
| `pgid` | process group ID. A shell puts each pipeline or job in one group |
| `stat` | state: `S` sleeping, `R` running, `Z` zombie, `s` session leader, `+` foreground group |

> [!NOTE]
> The scripts work on macOS with a bash 4+ from Homebrew, but step 1 uses `ps --forest` and `--ppid`, which only exist in the Linux procps `ps`. On macOS, the process that adopts orphans is `launchd` (PID 1).

## Steps

1. **Look at a tiny tree.** A shell starts two background `sleep` processes and then `ps`.

   ```bash
   bash -c 'sleep 2 & sleep 2 & ps --forest -o pid,ppid,pgid,stat,comm --ppid $$ -p $$'
   ```

   ```text
       PID    PPID    PGID STAT COMMAND
    173236  173171  173236 S    bash
    173244  173236  173236 S     \_ sleep
    173245  173236  173236 S     \_ sleep
    173246  173236  173236 R     \_ ps
   ```

   Each child's `ppid` is the shell's `pid`. All four share one process group, because a non-interactive shell does not create new groups for its jobs.

2. **TERM a parent that traps it.** The "service" is a bash process with two `sleep 20` workers. Its `TERM` trap prints a message and exits 0, but it does nothing about its children.

   ```bash
   ./signals.sh 1
   ```

   ```text
   == 1. Parent traps TERM and exits; children keep running
     before: service 160980 and its children
       pid=160980  ppid=160973  pgid=160973  stat=S     bash
       pid=160984  ppid=160980  pgid=160973  stat=S     sleep
       pid=160985  ppid=160980  pgid=160973  stat=S     sleep
       [service 160980] got TERM, cleaning up and exiting
     service exit status: 0
     after: the children are still alive, with a new parent (ppid)
       pid=160984  ppid=2581    pgid=160973  stat=S     sleep
       pid=160985  ppid=2581    pgid=160973  stat=S     sleep
     pid 2581, which adopted them, is: /usr/lib/systemd/systemd --user
   ```

   A signal goes to one process, not to its tree. The children were never told to stop, so they became **orphans**. The kernel gave them a new parent: PID 1, or the nearest ancestor that registered as a "child subreaper". On a desktop or server with systemd, that is often your `systemd --user` instance, as here. In a container it is the container's PID 1. If you see `ppid=1`, your system has no subreaper above the script.

3. **Forward the signal.** This service's trap sends `TERM` to its own jobs and waits for them before exiting.

   ```bash
   ./signals.sh 2
   ```

   ```text
   == 2. Parent forwards TERM to its children before exiting
     before
       pid=161110  ppid=160973  pgid=160973  stat=S     bash
       pid=161112  ppid=161110  pgid=160973  stat=S     sleep
       pid=161113  ppid=161110  pgid=160973  stat=S     sleep
       [service 161110] got TERM, forwarding to children
     service exit status: 0
     after
       (none of these processes exist)
   ```

   This is the job of PID 1 in a container and of any wrapper script that starts workers: pass the signal on, wait for the children, then exit.

4. **Signal the process group.** `set -m` turns on job control, so the service gets its own group. A negative PID in `kill` means "every process in this group".

   ```bash
   ./signals.sh 3
   ```

   ```text
   == 3. Signal the whole process group at once
     before: all three share pgid 161148
       pid=161148  ppid=160973  pgid=161148  stat=S     bash
       pid=161150  ppid=161148  pgid=161148  stat=S     sleep
       pid=161151  ppid=161148  pgid=161148  stat=S     sleep
     $ kill -TERM -- -161148
       [service 161148] got TERM, cleaning up and exiting
     service exit status: 0
     after
       (none of these processes exist)
   ```

   This is what your terminal does when you press Ctrl-C: it sends `INT` to the whole foreground process group. The `--` stops `kill` from reading `-161148` as an option.

5. **KILL and exit codes.**

   ```bash
   ./signals.sh 4
   ```

   ```text
   == 4. KILL cannot be trapped; exit status is 128 + signal number
       [pid 161172] trapped TERM, exiting 0
     sent TERM (signal 15) to a trapping shell -> exit status   0
       [pid 161176] trapped HUP, exiting 0
     sent HUP  (signal  1) to a trapping shell -> exit status   0
     sent KILL (signal  9) to a trapping shell -> exit status 137
     sent TERM (signal 15) to plain sleep      -> exit status 143
   ```

   The trapping shell chose its own exit code (0) for `TERM` and `HUP`. `KILL` never reaches the process: the kernel ends it, so the trap does not run and no cleanup happens. The shell reports a death by signal N as 128 + N: 137 for `KILL`, 143 for `TERM`. When a container or CI job "exited with 137", something sent it `KILL`, often the out-of-memory killer or a stop timeout.

6. **Make a zombie and reap it.**

   ```bash
   python3 zombie.py
   ```

   ```text
   parent pid=169119

   1. children have exited, parent has not called wait():
       169120  169119 Z    python3 <defunct>

   2. send SIGKILL to the zombie(s):
       169120  169119 Z    python3 <defunct>
       (still there: a zombie is already dead, so there is nothing to kill)

   3. parent calls waitpid() on each child:
       reaped 169120: exit code 7
       169120: no such process (reaped)
   ```

   A zombie holds no memory and runs no code. It is only a process table entry that keeps the exit status until the parent asks for it. The only ways to remove it are for the parent to call `wait()`, or for the parent to exit so the adopter reaps it.

## Break it

1. **Ctrl-C does not reach a background job in a script.**

   ```bash
   ./signals.sh 5
   ```

   ```text
   == 5. Background jobs in a script ignore INT (Ctrl-C)
     job control off: INT sent, process exited 1801 ms later, status 0
       [pid 163668] trapped INT
     job control on : INT sent, process exited    1 ms later, status 0
   ```

   Both children have an `INT` trap. With job control off (the default in scripts), bash starts background jobs with `INT` and `QUIT` set to "ignore", so that Ctrl-C at the terminal only stops the foreground job. A signal that is ignored when a shell starts cannot be trapped, so the first child never sees the signal and simply finishes its 2-second `sleep`. Use `TERM` to stop background workers, not `INT`.

2. **A parent that never reaps.**

   ```bash
   python3 zombie.py --children 3 --no-reap
   ps -o pid,ppid,stat,comm -p 169193,169194,169195     # use the PIDs it printed
   ```

   ```text
   1. children have exited, parent has not called wait():
       169193  169191 Z    python3 <defunct>
       169194  169191 Z    python3 <defunct>
       169195  169191 Z    python3 <defunct>
   ...
       PID    PPID STAT COMMAND
   ```

   The zombies stay as long as their parent lives. When the parent exits, they are adopted and the adopter reaps them at once, so the second `ps` prints only its header. A long-running parent that forgets to `wait()` leaks one table entry per child. Run it long enough and `fork()` fails because the user or the system ran out of PIDs. A container whose PID 1 is your application (not an init process) has the same problem with any orphans it adopts.

3. **Edit the trap to skip forwarding.** Open `signals.sh`, find the `forward` branch in `start_service`, and delete `kill -TERM \$(jobs -p); wait;` from the trap. Run `./signals.sh 2` again. The `after` table now shows two orphaned `sleep` processes, just like scenario 1. The script's cleanup kills them on exit. Restore the line afterwards.

## Questions

1. In step 2, which process sent `TERM`, which process received it, and why did the `sleep` processes not receive it?
2. Why is the exit status 143 for a plain `sleep` killed by `TERM`, but 0 for the shell that trapped `TERM`?
3. A container stops with exit code 137 after `docker stop` waited its full grace period (10 seconds by default). What most likely happened inside?
4. Why does `kill -9` not remove a zombie? What does?
5. When would you signal a process group instead of a single PID?

## Solution notes

1. The script sent `TERM` to one PID, the service's bash. Signals are delivered to a process (or to a process group if you ask for one). Nothing in the kernel passes a signal down a tree. The service chose to exit without telling its children, so they kept running.
2. A process that dies *from* a signal has no exit code of its own. The shell reports 128 plus the signal number, so 128 + 15 = 143. A process that catches the signal and then calls `exit 0` ended normally, with the code it chose.
3. The runtime sent `TERM`, waited for the grace period, then sent `KILL` (128 + 9 = 137). The most common cause is a PID 1 that does not handle `TERM`. The kernel does not apply a signal's default action ("terminate") to the PID 1 of a PID namespace, so an app running as PID 1 without a `TERM` handler simply ignores it. Another cause is a shell-script entrypoint that runs the app as a child and does not forward the signal, or a process that ignores `TERM`. Run the app with `exec` so it becomes PID 1, use a small init that forwards signals, or add a trap that forwards. (The out-of-memory killer also produces 137, so check the events too.)
4. A zombie has already exited. There is no running code left to receive a signal. It disappears only when its parent calls `wait()`/`waitpid()`, or when the parent exits and the adopting process reaps it.
5. When you want to stop a whole job, such as a pipeline, a script and everything it started, or a worker pool. Shells and terminals already do this for foreground jobs, and service managers and container runtimes do something similar with cgroups. Signalling a group avoids the race of listing children and killing them one by one while new ones start.

Further reading:

- [signal(7)](https://man7.org/linux/man-pages/man7/signal.7.html): standard signals, default actions, and which signals cannot be caught.
- [wait(2)](https://man7.org/linux/man-pages/man2/wait.2.html): zombies and reaping.
- [prctl(2)](https://man7.org/linux/man-pages/man2/prctl.2.html): `PR_SET_CHILD_SUBREAPER`, the option that lets a process adopt orphans.
- [Bash Reference Manual: Signals](https://www.gnu.org/software/bash/manual/html_node/Signals.html): how bash handles `INT` and `QUIT` for background commands and traps.
