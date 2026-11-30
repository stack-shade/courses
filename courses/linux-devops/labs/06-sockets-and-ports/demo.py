#!/usr/bin/env python3
"""demo.py: the whole sockets lab in one run (about 3 seconds).

It starts server.py on a free high port on 127.0.0.1, then shows, with ss:
  1. the listening socket
  2. both ends of an established connection
  3. what happens when a second server wants the same port
  4. TIME_WAIT after the server closes first, and SO_REUSEADDR
  5. "connection refused" once nothing listens
  6. (--backlog) a full accept queue

Every process it starts is stopped before it exits.
"""
import argparse
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = "127.0.0.1"
procs = []


def free_port() -> int:
    """Ask the kernel for an unused port, then release it."""
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def start_server(port: int, *extra: str, wait: bool = True) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py"),
                          "--port", str(port), "--seconds", "30", *extra],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    procs.append(p)
    first = p.stdout.readline().rstrip()    # "listening on ..." or "bind ... failed"
    print("   ", first)
    return p


def stop(p: subprocess.Popen) -> None:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def ss(args: str, port: int) -> None:
    """Run ss with a filter on our port and print its output, indented."""
    cmd = f"ss {args} '( sport = :{port} or dport = :{port} )'"
    print(f"  $ {cmd}")
    if not shutil.which("ss"):
        print("    (ss not found: install iproute2, or see the README for macOS)")
        return
    out = subprocess.run(["ss", *args.split(), f"( sport = :{port} or dport = :{port} )"],
                         capture_output=True, text=True).stdout
    for line in out.rstrip().splitlines():
        print("    " + line.rstrip())


def connect(port: int, timeout: float = 2.0):
    s = socket.socket()
    s.settimeout(timeout)
    s.connect((HOST, port))
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=0, help="port to use (default: pick a free one)")
    ap.add_argument("--backlog", action="store_true", help="also run the full accept queue demo")
    args = ap.parse_args()
    port = args.port or free_port()
    print(f"using port {port} on {HOST}\n")

    try:
        print("== 1. A listening socket")
        srv = start_server(port)
        ss("-tln", port)

        print("\n== 2. An established connection has two ends")
        c = connect(port)
        me = c.getsockname()
        print(f"    client socket: local {me[0]}:{me[1]} (ephemeral port) -> {HOST}:{port}")
        time.sleep(0.1)
        ss("-tn", port)

        print("\n== 3. A second server on the same port")
        stop(start_server(port))

        print("\n== 4. Server closes first -> TIME_WAIT on the server's port")
        f = c.makefile("rwb", buffering=0)
        f.write(b"bye\n")
        print(f"    reply: {f.readline().decode().strip()!r}")
        time.sleep(0.2)                      # let the server close its end first
        f.close()
        c.close()
        time.sleep(0.2)
        ss("-tan state time-wait", port)
        stop(srv)
        print("    restart without SO_REUSEADDR:")
        stop(start_server(port, "--no-reuse"))
        print("    restart with SO_REUSEADDR:")
        srv = start_server(port)

        print("\n== 5. Nothing listening -> connection refused")
        stop(srv)
        t = time.perf_counter()
        try:
            connect(port).close()
            print("    unexpectedly connected")
        except ConnectionRefusedError as e:
            print(f"    connect: [Errno {e.errno}] {e.strerror} after "
                  f"{1000 * (time.perf_counter() - t):.2f} ms (the kernel answered with RST)")

        if args.backlog:
            print("\n== 6. A server that never accepts: the queue fills up")
            srv = start_server(port, "--no-accept", "--backlog", "2")
            held = []
            for i in range(1, 6):
                t = time.perf_counter()
                try:
                    held.append(connect(port, timeout=1.0))
                    print(f"    client {i}: connected in {1000 * (time.perf_counter() - t):.1f} ms")
                except socket.timeout:
                    print(f"    client {i}: connect timed out after 1.0 s (SYN dropped, queue full)")
            ss("-tln", port)
            for s in held:
                s.close()
            stop(srv)
    finally:
        for p in procs:
            stop(p)
    print("\nall servers stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
