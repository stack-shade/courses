#!/usr/bin/env python3
"""client.py: connect to server.py on 127.0.0.1, send lines, print replies.

Examples:
  python3 client.py hello world        # send two lines, then close
  python3 client.py --hold 20 hi       # keep the connection open 20 s
  python3 client.py hi bye             # "bye" makes the server close first
"""
import argparse
import socket
import sys
import time


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="\n".join(__doc__.splitlines()[2:]))
    ap.add_argument("lines", nargs="*", default=["hello"], help="lines to send")
    ap.add_argument("--port", type=int, default=18080)
    ap.add_argument("--hold", type=float, default=0, help="seconds to stay connected after sending")
    ap.add_argument("--timeout", type=float, default=3, help="connect timeout in seconds")
    args = ap.parse_args()

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(args.timeout)
    start = time.perf_counter()
    try:
        s.connect(("127.0.0.1", args.port))
    except ConnectionRefusedError as e:
        print(f"connect failed after {1000 * (time.perf_counter() - start):.1f} ms: "
              f"[Errno {e.errno}] {e.strerror} (nothing is listening on port {args.port})")
        return 1
    except socket.timeout:
        print(f"connect timed out after {args.timeout:.1f} s (the server is not answering)")
        return 1
    me, peer = s.getsockname(), s.getpeername()
    print(f"connected in {1000 * (time.perf_counter() - start):.1f} ms: "
          f"local {me[0]}:{me[1]} -> remote {peer[0]}:{peer[1]}")

    f = s.makefile("rwb", buffering=0)
    for line in args.lines:
        f.write((line + "\n").encode())
        reply = f.readline().decode().rstrip("\n")
        print(f"sent {line!r:<10} got {reply!r}")
    if args.hold:
        print(f"holding the connection for {args.hold:g} s ...", flush=True)
        time.sleep(args.hold)
    f.close()
    s.close()
    print("closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
