#!/usr/bin/env python3
"""http_server.py: a small HTTP/1.1 server written on a raw TCP socket.

It parses the request line, the headers and a Content-Length body by hand,
so you can see every step that a real web server does for you.

Routes:
  GET  /           200, a short text body
  GET  /slow       200 after 1 second
  GET  /old        301 redirect to /
  POST /echo       200, echoes the request body
  anything else    404, or 405 if the path exists but the method does not

Connections stay open between requests (HTTP/1.1 keep-alive) until the client
sends "Connection: close", is idle for 5 seconds, or sends a bad request.
Binds to 127.0.0.1 only and exits after --seconds (default 120).
"""
import argparse
import socket
import sys
import threading
import time

HOST = "127.0.0.1"
IDLE_TIMEOUT = 5.0
MAX_HEADER_BYTES = 8192

REASONS = {200: "OK", 301: "Moved Permanently", 400: "Bad Request",
           404: "Not Found", 405: "Method Not Allowed", 413: "Content Too Large"}
ROUTES = {"/": {"GET", "HEAD"}, "/slow": {"GET"}, "/old": {"GET"}, "/echo": {"POST"}}

conn_counter = 0
counter_lock = threading.Lock()


def log(msg: str) -> None:
    print(f"[server] {msg}", flush=True)


class BadRequest(Exception):
    pass


class ShortBody(Exception):
    pass


def read_request(f):
    """Read one request from file-like f. Return None on a clean EOF."""
    line = f.readline(MAX_HEADER_BYTES + 1)
    if not line:
        return None
    if len(line) > MAX_HEADER_BYTES or not line.endswith(b"\r\n"):
        raise BadRequest("request line too long or not ended by CRLF")
    parts = line.decode("latin-1").rstrip("\r\n").split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/1."):
        raise BadRequest(f"malformed request line {line!r}")
    method, target, version = parts

    headers = {}
    total = len(line)
    while True:
        h = f.readline(MAX_HEADER_BYTES + 1)
        total += len(h)
        if total > MAX_HEADER_BYTES:
            raise BadRequest("headers too large")
        if h in (b"\r\n", b""):
            break
        name, sep, value = h.decode("latin-1").partition(":")
        if not sep or name != name.strip():
            raise BadRequest(f"malformed header line {h!r}")
        headers[name.lower()] = value.strip()

    if version == "HTTP/1.1" and "host" not in headers:
        raise BadRequest("HTTP/1.1 request without a Host header")
    body = b""
    if "content-length" in headers:
        if not headers["content-length"].isdigit():
            raise BadRequest("bad Content-Length")
        n = int(headers["content-length"])
        if n > 1_000_000:
            raise BadRequest("body too large")
        body = f.read(n)
        if len(body) < n:
            raise ShortBody(f"got {len(body)} of {n} body bytes")
    return method, target, version, headers, body


def respond(f, status: int, body: bytes, keep_alive: bool, extra=None, head=False) -> None:
    lines = [f"HTTP/1.1 {status} {REASONS[status]}",
             "Content-Type: text/plain; charset=utf-8",
             f"Content-Length: {len(body)}",
             f"Connection: {'keep-alive' if keep_alive else 'close'}"]
    lines += [f"{k}: {v}" for k, v in (extra or {}).items()]
    f.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
    if not head:
        f.write(body)
    f.flush()


def handle(conn: socket.socket, peer) -> None:
    global conn_counter
    with counter_lock:
        conn_counter += 1
        cid = conn_counter
    conn.settimeout(IDLE_TIMEOUT)
    f = conn.makefile("rwb")
    n = 0
    try:
        while True:
            try:
                req = read_request(f)
            except socket.timeout:
                log(f"conn#{cid}: idle for {IDLE_TIMEOUT:g}s, closing")
                return
            except ShortBody as e:
                log(f"conn#{cid}: client closed before sending the whole body ({e})")
                return
            except BadRequest as e:
                log(f"conn#{cid}: 400 ({e})")
                respond(f, 400, f"bad request: {e}\n".encode(), keep_alive=False)
                return
            if req is None:
                log(f"conn#{cid}: client closed after {n} request(s)")
                return
            n += 1
            method, target, version, headers, body = req
            conn_hdr = headers.get("connection", "").lower()
            keep = (conn_hdr != "close") if version == "HTTP/1.1" else (conn_hdr == "keep-alive")
            path = target.split("?", 1)[0]

            extra = None
            if path not in ROUTES:
                status, out = 404, f"no such path: {path}\n".encode()
            elif method not in ROUTES[path]:
                status, out = 405, f"{method} not allowed on {path}\n".encode()
                extra = {"Allow": ", ".join(sorted(ROUTES[path]))}
            elif path == "/":
                status, out = 200, b"hello from a raw socket\n"
            elif path == "/slow":
                time.sleep(1)
                status, out = 200, b"sorry, that took a while\n"
            elif path == "/old":
                status, out, extra = 301, b"moved to /\n", {"Location": "/"}
            else:  # POST /echo
                status, out = 200, b"you sent: " + body + b"\n"

            log(f"conn#{cid} req#{n}: {method} {target} {version} -> {status}"
                f"{'' if keep else '  (closing)'}")
            respond(f, status, out, keep, extra, head=(method == "HEAD"))
            if not keep:
                return
    except (ConnectionError, BrokenPipeError):
        log(f"conn#{cid}: connection reset by client")
    finally:
        try:
            f.close()
        except OSError:
            pass
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=18081, help="TCP port, 1025-65535 (default 18081)")
    ap.add_argument("--seconds", type=float, default=120, help="exit after this many seconds")
    args = ap.parse_args()
    if not 1024 < args.port < 65536:
        ap.error("use a port between 1025 and 65535")

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind((HOST, args.port))
    except OSError as e:
        log(f"bind {HOST}:{args.port} failed: {e.strerror}")
        return 1
    srv.listen(16)
    srv.settimeout(0.2)
    log(f"listening on http://{HOST}:{args.port}/")
    deadline = time.monotonic() + args.seconds
    try:
        while time.monotonic() < deadline:
            try:
                conn, peer = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=handle, args=(conn, peer), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        srv.close()
        log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
