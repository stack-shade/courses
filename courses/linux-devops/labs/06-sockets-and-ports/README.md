---
title: "Sockets and ports"
slug: "06-sockets-and-ports"
number: 6
afterLesson: "10-linux-networking"
summary: "Run a tiny TCP server and client on 127.0.0.1, inspect both ends with ss, and see what happens when a port is taken, closed, stuck in TIME_WAIT or flooded with more connections than the server accepts."
estimatedMinutes: 30
status: "review"
---

## Goal

"Address already in use", "connection refused" and "connection timed out" are three different problems with three different fixes. In this lab you cause each one on purpose. You will:

- start a TCP server and find its listening socket with `ss`;
- connect a client and see that one connection has two sockets, one on an ephemeral port;
- see why a second server cannot bind the same port, and how `SO_REUSEADDR` interacts with `TIME_WAIT`;
- tell "refused" (nothing listening, instant reply) from "timed out" (the server's queue is full, no reply).

All servers bind to `127.0.0.1` on high ports and stop by themselves, so nothing is reachable from other machines and nothing keeps running. No sudo.

This lab goes with [Linux networking](../../lessons/10-linux-networking/index.md).

## Setup

Linux with Python 3.10 or newer and iproute2 (`ss`).

```bash
cd courses/linux-devops/labs/06-sockets-and-ports
python3 server.py --help
python3 client.py --help
```

The manual steps use port **18080**. If something on your machine already uses it, pick another port above 1024 and pass `--port` to both scripts.

| File | What it does |
|---|---|
| `server.py` | Line-based TCP server on 127.0.0.1. Replies `echo: <line>`. Closes first when it receives `bye`. Exits after `--seconds` (default 120) |
| `client.py` | Connects, sends each argument as a line, prints replies, can `--hold` the connection open |
| `demo.py` | Runs the whole lab in about 3 seconds on a free port, calling `ss` for you |

> [!NOTE]
> macOS has no `ss`. Use `lsof -nP -iTCP:18080` or `netstat -an -p tcp | grep 18080` instead. Error numbers differ too: "Address already in use" is errno 48 on macOS (98 on Linux), and "Connection refused" is 61 (111 on Linux). The full-queue behaviour in Break it 3 can also differ.

## Steps

1. **Start a server and find its socket.** In terminal 1:

   ```bash
   python3 server.py
   ```

   ```text
   [server 18:35:09] listening on 127.0.0.1:18080 backlog=16 SO_REUSEADDR=on
   ```

   In terminal 2:

   ```bash
   ss -tlnp 'sport = :18080'
   ```

   ```text
   State  Recv-Q Send-Q Local Address:Port  Peer Address:PortProcess
   LISTEN 0      16         127.0.0.1:18080      0.0.0.0:*    users:(("python3",pid=205746,fd=3))
   ```

   The flags: `-t` TCP, `-l` listening sockets only, `-n` numbers instead of names, `-p` the owning process (you can see your own processes without root). For a listening socket, `Send-Q` is the backlog (16) and `Recv-Q` is how many finished connections are waiting for `accept()` (0). The local address `127.0.0.1` means only programs on this machine can connect. A server bound to `0.0.0.0` would accept connections on every interface.

2. **Send some lines.** In terminal 2:

   ```bash
   python3 client.py hello world
   ```

   ```text
   connected in 0.2 ms: local 127.0.0.1:43102 -> remote 127.0.0.1:18080
   sent 'hello'    got 'echo: hello'
   sent 'world'    got 'echo: world'
   closed
   ```

   The client never chose a port. The kernel gave it an **ephemeral port** (43102) from a configured range, which you can read (not change) here:

   ```bash
   cat /proc/sys/net/ipv4/ip_local_port_range
   ```

   ```text
   32768	60999
   ```

3. **See both ends of a connection.** Hold a connection open in the background and look at it:

   ```bash
   python3 client.py --hold 5 hi &
   sleep 0.5; ss -tnp '( sport = :18080 or dport = :18080 )'
   ```

   ```text
   State Recv-Q Send-Q Local Address:Port  Peer Address:Port Process
   ESTAB 0      0          127.0.0.1:43114    127.0.0.1:18080 users:(("python3",pid=205789,fd=3))
   ESTAB 0      0          127.0.0.1:18080    127.0.0.1:43114 users:(("python3",pid=205746,fd=4))
   ```

   One TCP connection is two sockets, identified by the 4-tuple (source IP, source port, destination IP, destination port). The server has one listening socket (fd 3) plus one connected socket per client (fd 4). That is why one port can serve thousands of clients.

4. **Close from the server side and look for TIME_WAIT.**

   ```bash
   python3 client.py hi bye
   ss -tan state time-wait '( sport = :18080 )'
   ```

   ```text
   connected in 0.2 ms: local 127.0.0.1:43126 -> remote 127.0.0.1:18080
   sent 'hi'       got 'echo: hi'
   sent 'bye'      got 'echo: bye'
   closed
   Recv-Q Send-Q Local Address:Port  Peer Address:Port Process
   0      0          127.0.0.1:18080    127.0.0.1:43126
   ```

   Whichever side closes first keeps the connection in `TIME_WAIT` for a while (60 seconds on Linux). This makes sure late packets from the old connection cannot be mistaken for a new one that reuses the same 4-tuple. Here the server closed first, so the `TIME_WAIT` entry sits on port 18080. Stop the server with Ctrl-C in terminal 1.

5. **Run everything in one go.** `demo.py` repeats steps 1 to 4 on a free port and adds the failure cases.

   ```bash
   python3 demo.py
   ```

   ```text
   using port 52127 on 127.0.0.1

   == 1. A listening socket
       [server 18:35:00] listening on 127.0.0.1:52127 backlog=16 SO_REUSEADDR=on
     $ ss -tln '( sport = :52127 or dport = :52127 )'
       State  Recv-Q Send-Q Local Address:Port  Peer Address:PortProcess
       LISTEN 0      16         127.0.0.1:52127      0.0.0.0:*

   == 2. An established connection has two ends
       client socket: local 127.0.0.1:42044 (ephemeral port) -> 127.0.0.1:52127
   ...
   == 3. A second server on the same port
       [server 18:35:00] bind 127.0.0.1:52127 failed: [Errno 98] Address already in use

   == 4. Server closes first -> TIME_WAIT on the server's port
       reply: 'echo: bye'
   ...
       restart without SO_REUSEADDR:
       [server 18:35:00] bind 127.0.0.1:52127 failed: [Errno 98] Address already in use
       restart with SO_REUSEADDR:
       [server 18:35:00] listening on 127.0.0.1:52127 backlog=16 SO_REUSEADDR=on

   == 5. Nothing listening -> connection refused
       connect: [Errno 111] Connection refused after 0.09 ms (the kernel answered with RST)

   all servers stopped
   ```

## Break it

1. **Port already taken.** Start a server in terminal 1 (`python3 server.py`), then try a second one in terminal 2:

   ```bash
   python3 server.py --seconds 1
   ```

   ```text
   [server 18:35:11] bind 127.0.0.1:18080 failed: [Errno 98] Address already in use
   ```

   Only one socket can listen on a given address and port (unless every one of them sets `SO_REUSEPORT`, which is a deliberate load-sharing feature). In production this usually means an old copy of the service is still running. Find it with `ss -tlnp 'sport = :18080'` and look at the `pid`. Stop the server in terminal 1 before the next experiment.

2. **Restart right after the server closed a connection.**

   ```bash
   python3 server.py --seconds 2 &
   sleep 0.5; python3 client.py hi bye; wait
   python3 server.py --no-reuse --seconds 1
   python3 server.py --seconds 1
   ```

   ```text
   [server 18:40:02] bind 127.0.0.1:18080 failed: [Errno 98] Address already in use
   [server 18:40:02] listening on 127.0.0.1:18080 backlog=16 SO_REUSEADDR=on
   ```

   (Output shortened to the two restarts.) No process is using the port, but a `TIME_WAIT` entry from the old connection still is. Without `SO_REUSEADDR`, Linux refuses to bind for up to 60 seconds, which is why a crashed service sometimes "cannot restart". Almost every server sets `SO_REUSEADDR` on its listening socket. It does not let two servers listen at once: Break it 1 still fails with it on.

3. **Fill the accept queue.**

   ```bash
   python3 demo.py --backlog
   ```

   ```text
   == 6. A server that never accepts: the queue fills up
       [server 18:34:46] listening on 127.0.0.1:57889 backlog=2 SO_REUSEADDR=on (not accepting)
       client 1: connected in 0.1 ms
       client 2: connected in 0.0 ms
       client 3: connected in 0.0 ms
       client 4: connect timed out after 1.0 s (SYN dropped, queue full)
       client 5: connect timed out after 1.0 s (SYN dropped, queue full)
     $ ss -tln '( sport = :57889 or dport = :57889 )'
       State  Recv-Q Send-Q Local Address:Port  Peer Address:PortProcess
       LISTEN 3      2          127.0.0.1:57889      0.0.0.0:*
   ```

   The kernel finishes the TCP handshake for the application and parks the connection in the accept queue. Linux allows one more than the backlog, so 3 clients "connect" even though the server never called `accept()`. After that, new SYNs are dropped silently and the clients wait and retry until they time out. `Recv-Q 3` with `Send-Q 2` on a `LISTEN` socket is the signature of a server that is too slow to accept: a stuck event loop, all worker threads busy, or a too-small backlog.

## Questions

1. What is the difference between "connection refused" and "connection timed out"? What would you check for each?
2. A server listens on `127.0.0.1:8080`. Your colleague can reach it from the same machine but not from their laptop. Why?
3. How can one server port handle 10,000 clients at the same time?
4. Your service fails to restart with "Address already in use", but `ss -tlnp` shows nothing listening. What is going on, and what is the fix?
5. On a `LISTEN` socket, what do `Recv-Q` and `Send-Q` mean? What does it mean if `Recv-Q` stays near `Send-Q`?

## Solution notes

1. "Refused" means the SYN reached a machine that sent a TCP RST back, almost always because nothing listens on that port (or a firewall rejects actively). It is fast. Check that the service is running and on which address and port it listens. "Timed out" means no answer came back at all: the packet was dropped by a firewall, a routing problem, a dead host, or a full accept queue. Check the network path and firewalls, then the server's queue.
2. `127.0.0.1` is the loopback interface. Packets from other machines never arrive on it. The server must bind to the machine's real address or to `0.0.0.0` (all interfaces), and the firewall must allow the port. In this lab, binding only to loopback is what keeps the servers private.
3. Each connection is identified by the full 4-tuple, not by the server port alone. 10,000 clients means 10,000 different (client IP, client port) pairs, so 10,000 connected sockets, all with local port 8080. The practical limits are file descriptors, memory and the server's concurrency model.
4. A `TIME_WAIT` entry from a connection the server closed still holds the port, and the new process does not set `SO_REUSEADDR`. Set `SO_REUSEADDR` on the listening socket before `bind()`. (Check with `ss -tan state time-wait '( sport = :PORT )'`.) Do not shorten `TIME_WAIT` system-wide to work around it.
5. `Send-Q` is the configured backlog limit. `Recv-Q` is the number of completed connections waiting for the application to call `accept()`. If `Recv-Q` stays near `Send-Q`, the application is not accepting fast enough and new clients will see timeouts. Fix the application first, then raise the backlog (it is also capped by the `net.core.somaxconn` sysctl).

Further reading:

- [ss(8)](https://man7.org/linux/man-pages/man8/ss.8.html): options and the filter syntax.
- [socket(7)](https://man7.org/linux/man-pages/man7/socket.7.html): `SO_REUSEADDR` and `SO_REUSEPORT`.
- [listen(2)](https://man7.org/linux/man-pages/man2/listen.2.html) and [tcp(7)](https://man7.org/linux/man-pages/man7/tcp.7.html): the backlog and the accept queue.
- [RFC 9293](https://www.rfc-editor.org/rfc/rfc9293): the current TCP specification, including connection states and `TIME-WAIT`.
