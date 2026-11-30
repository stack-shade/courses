#!/usr/bin/env python3
"""server.py: a tiny line-based TCP server on 127.0.0.1.

Each client gets one thread. For every line it receives, the server answers
"echo: <line>". When a client sends "bye", the server answers and closes the
connection first (so the TIME_WAIT state ends up on the server's side).

It only ever binds to 127.0.0.1 (loopback), never to a public address, and
it stops by itself after --seconds (default 120) or on Ctrl-C.
"""
import argparse
import socket
import sys
import threading
import time

HOST = "127.0.0.1"


def log(msg: str) -> None:
    print(f"[server {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def handle(conn: socket.socket, peer) -> None:
    log(f"accepted {peer[0]}:{peer[1]}")
    f = conn.makefile("rwb", buffering=0)
    try:
        for raw in f:
            line = raw.decode(errors="replace").rstrip("\r\n")
            f.write(f"echo: {line}\n".encode())
            if line == "bye":
                log(f"{peer[0]}:{peer[1]} said bye, server closes first")
                return
        log(f"{peer[0]}:{peer[1]} closed the connection")
    finally:
        f.close()        # the file object holds the socket open, so close both
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=18080, help="TCP port, 1025-65535 (default 18080)")
    ap.add_argument("--backlog", type=int, default=16, help="listen() backlog (default 16)")
    ap.add_argument("--no-reuse", action="store_true", help="do not set SO_REUSEADDR")
    ap.add_argument("--no-accept", action="store_true",
                    help="listen but never call accept(): connections wait in the queue")
    ap.add_argument("--seconds", type=float, default=120, help="exit after this many seconds")
    args = ap.parse_args()
    if not 1024 < args.port < 65536:
        ap.error("use a port between 1025 and 65535 (no root needed)")

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if not args.no_reuse:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind((HOST, args.port))
    except OSError as e:
        log(f"bind {HOST}:{args.port} failed: [Errno {e.errno}] {e.strerror}")
        return 1
    srv.listen(args.backlog)
    log(f"listening on {HOST}:{args.port} backlog={args.backlog} "
        f"SO_REUSEADDR={'off' if args.no_reuse else 'on'}"
        f"{' (not accepting)' if args.no_accept else ''}")

    deadline = time.monotonic() + args.seconds
    srv.settimeout(0.2)
    try:
        while time.monotonic() < deadline:
            if args.no_accept:
                time.sleep(0.2)
                continue
            try:
                conn, peer = srv.accept()
            except socket.timeout:
                continue
            conn.settimeout(None)
            threading.Thread(target=handle, args=(conn, peer), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        srv.close()
        log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
