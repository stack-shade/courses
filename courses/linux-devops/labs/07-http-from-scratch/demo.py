#!/usr/bin/env python3
"""demo.py: start http_server.py for a few seconds and run the lab's requests.

Prints each exchange from raw_client.py, then the server's log, so you can
match every request to the connection (conn#) and request number (req#) that
served it. Takes about 3 seconds. The server is stopped before this exits.
"""
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

CASES = [
    ("one GET", ["GET / HTTP/1.1\\r\\nHost: localhost\\r\\n\\r\\n"]),
    ("three requests on one connection (keep-alive)",
     ["GET / HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n",
      "GET /nope HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n",
      "DELETE / HTTP/1.1\\r\\nHost: x\\r\\nConnection: close\\r\\n\\r\\n"]),
    ("a POST with a body", ["POST /echo HTTP/1.1\\r\\nHost: x\\r\\nContent-Length: 5\\r\\n\\r\\nhello"]),
    ("HTTP/1.1 without Host", ["GET / HTTP/1.1\\r\\n\\r\\n"]),
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    port = free_port()
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, "http_server.py"),
                            "--port", str(port), "--seconds", "10"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        print(srv.stdout.readline().rstrip())
        for title, reqs in CASES:
            print(f"\n==================== {title}")
            out = subprocess.run([sys.executable, os.path.join(HERE, "raw_client.py"),
                                  "--port", str(port), *reqs],
                                 capture_output=True, text=True, timeout=10)
            print(out.stdout.rstrip())
        time.sleep(0.2)
    finally:
        srv.terminate()
        log, _ = srv.communicate(timeout=5)
    print("\n==================== server log")
    print(log.rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
