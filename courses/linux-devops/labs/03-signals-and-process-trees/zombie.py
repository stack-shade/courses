#!/usr/bin/env python3
"""zombie.py: make a zombie process, try to kill it, then reap it.

A child that has exited stays in the process table as a zombie until its
parent collects its exit status with wait(). This script forks a child that
exits at once, shows it as a zombie with ps, sends it SIGKILL (which does
nothing), and finally calls waitpid() to reap it.

Linux and macOS. Uses only the standard library and the ps command.
"""
import argparse
import os
import signal
import subprocess
import sys
import time


def ps_row(pid: int) -> str:
    """Return 'pid ppid stat command' for pid, or a note if it is gone."""
    out = subprocess.run(
        ["ps", "-o", "pid=,ppid=,stat=,comm=", "-p", str(pid)],
        capture_output=True, text=True,
    ).stdout.strip()
    return out if out else f"{pid}: no such process (reaped)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--children", type=int, default=1,
                    help="how many children to fork (default 1)")
    ap.add_argument("--no-reap", action="store_true",
                    help="exit without calling waitpid(); see who reaps them")
    args = ap.parse_args()

    print(f"parent pid={os.getpid()}")
    kids = []
    for _ in range(args.children):
        pid = os.fork()
        if pid == 0:
            os._exit(7)          # child: exit at once with status 7
        kids.append(pid)

    time.sleep(0.3)              # let the children exit
    print("\n1. children have exited, parent has not called wait():")
    for pid in kids:
        print("   ", ps_row(pid))

    print("\n2. send SIGKILL to the zombie(s):")
    for pid in kids:
        os.kill(pid, signal.SIGKILL)
    time.sleep(0.1)
    for pid in kids:
        print("   ", ps_row(pid))
    print("    (still there: a zombie is already dead, so there is nothing to kill)")

    if args.no_reap:
        print("\n3. parent exits now WITHOUT reaping. Run this to check afterwards:")
        print(f"    ps -o pid,ppid,stat,comm -p {','.join(map(str, kids))}")
        return 0

    print("\n3. parent calls waitpid() on each child:")
    for pid in kids:
        _, status = os.waitpid(pid, 0)
        print(f"    reaped {pid}: exit code {os.waitstatus_to_exitcode(status)}")
    for pid in kids:
        print("   ", ps_row(pid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
