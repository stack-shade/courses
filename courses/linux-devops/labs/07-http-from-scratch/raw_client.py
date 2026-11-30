#!/usr/bin/env python3
r"""raw_client.py: send hand-written HTTP requests over one TCP connection.

Each REQUEST argument is the exact text to send. Write \r\n for CRLF.
All requests go over the same connection, one after another, and the client
prints each response as it arrives, so you can see keep-alive at work.

Examples:
  python3 raw_client.py 'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n'
  python3 raw_client.py 'GET / HTTP/1.1\r\nHost: x\r\n\r\n' 'GET /nope HTTP/1.1\r\nHost: x\r\n\r\n'
"""
import argparse
import socket
import sys
import time


def unescape(s: str) -> bytes:
    return s.replace("\\r", "\r").replace("\\n", "\n").encode("latin-1")


def show(data: bytes, prefix: str) -> None:
    text = data.decode("latin-1").replace("\r\n", "\\r\\n\n")
    for line in text.splitlines():
        print(f"{prefix}{line}")


def read_response(sock: socket.socket, buf: bytearray, method: str):
    """Read one response. Returns (raw_bytes, closed_by_server)."""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(65536)
        if not chunk:
            raw = bytes(buf)
            buf.clear()
            return raw, True
        buf += chunk
    head_end = buf.index(b"\r\n\r\n") + 4
    length = 0
    for line in bytes(buf[:head_end]).decode("latin-1").split("\r\n")[1:]:
        name, _, value = line.partition(":")
        if name.strip().lower() == "content-length":
            length = int(value.strip())
    if method == "HEAD":
        length = 0
    while len(buf) < head_end + length:
        chunk = sock.recv(65536)
        if not chunk:
            break
        buf += chunk
    raw = bytes(buf[:head_end + length])
    del buf[:head_end + length]
    return raw, False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="\n".join(__doc__.splitlines()[2:]))
    ap.add_argument("requests", nargs="+", help="raw request text; use \\r\\n for CRLF")
    ap.add_argument("--port", type=int, default=18081)
    ap.add_argument("--timeout", type=float, default=3.0, help="seconds to wait for a response")
    args = ap.parse_args()

    sock = socket.create_connection(("127.0.0.1", args.port), timeout=args.timeout)
    me = sock.getsockname()
    print(f"connected from 127.0.0.1:{me[1]} to 127.0.0.1:{args.port}")
    buf = bytearray()
    for i, r in enumerate(args.requests, 1):
        data = unescape(r)
        method = data.split(b" ", 1)[0].decode("latin-1", "replace")
        print(f"\n--> request {i} ({len(data)} bytes)")
        show(data, "    ")
        t = time.perf_counter()
        try:
            sock.sendall(data)
            raw, closed = read_response(sock, buf, method)
        except (socket.timeout, TimeoutError):
            print(f"<-- no complete response within {args.timeout:g} s")
            return 1
        except ConnectionError as e:
            print(f"<-- connection error: {e}")
            return 1
        ms = 1000 * (time.perf_counter() - t)
        if raw:
            print(f"<-- response {i} ({len(raw)} bytes, {ms:.0f} ms)")
            show(raw, "    ")
        if closed:
            print("<-- server closed the connection")
            return 0 if raw else 1
    sock.close()
    print("\nclient closed the connection")
    return 0


if __name__ == "__main__":
    sys.exit(main())
