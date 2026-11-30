---
title: "Linux networking"
subtitle: "Module 2: How Linux runs your code"
---

<!-- layout: title -->
# Linux networking
Find the first step that fails, then ask why.

???
In this lesson we follow a request from a program to the wire. We inspect interfaces, routes and sockets with iproute2, trace name resolution, and debug a connection that will not connect, one layer at a time.

---

<!-- layout: statement -->
# A health check fails, and an hour goes to guessing
The app listened on 127.0.0.1, and a firewall dropped port 8000.

???
Restarting the app, rebooting the host and opening a ticket all missed the two real causes. Each layer of a connection fails in a recognisable way. Read the failure and you can skip the guessing.

---

<!-- layout: diagram -->
# One request, six steps
```mermaid
flowchart LR
    A["App"] --> N["Resolve name"]
    N --> R["Pick route"]
    R --> F["Firewalls"]
    F --> S["Server socket"]
    S --> T["TLS, then HTTP"]
```
Each step has its own tool.

???
getent, resolvectl and dig for names. ip route for routes. Firewall tools and tcpdump for drops. ss for sockets. curl minus v for the whole chain. Find the first box that did not work.

---

<!-- layout: compare -->
# Old tools, modern tools
## net-tools
- `ifconfig`
- `route -n`
- `netstat -tlnp`
- Missing on many minimal images
## iproute2
- `ip addr`, `ip link`
- `ip route`, `ip route get`
- `ss -tlnp`
- Installed everywhere

???
The iproute2 package is called iproute2 on Debian and Ubuntu and iproute on Fedora and RHEL. It is on every mainstream distribution. Learn these commands and treat the net-tools versions as legacy.

---

<!-- layout: code -->
# Which route will the kernel use?
```text
$ ip route
default via 10.0.1.1 dev ens5 proto dhcp src 10.0.1.20 metric 100
10.0.1.0/24 dev ens5 proto kernel scope link src 10.0.1.20 metric 100

$ ip route get 1.1.1.1
1.1.1.1 via 10.0.1.1 dev ens5 src 10.0.1.20 uid 1000
    cache
```

???
The kernel picks the most specific matching route. The local subnet goes straight out the interface; everything else goes to the default gateway. ip route get asks the kernel directly, including which source address it will use.

---

<!-- layout: bullets -->
# The bind address decides who can connect
- `127.0.0.1:8000`: this machine only
- `10.0.1.20:8000`: that one address only
- `0.0.0.0:8000` or `[::]:8000`: every address
- Ports below 1024 need `CAP_NET_BIND_SERVICE`

???
A server listening on loopback cannot be reached from another host, whatever the firewall says. Check the local address column in ss before you blame the network.

---

<!-- layout: code -->
# Reading ss -tlnp
```text
$ sudo ss -tlnp
State  Recv-Q Send-Q Local Address:Port  Peer Address:Port Process
LISTEN 0      128          0.0.0.0:22         0.0.0.0:*     users:(("sshd",pid=812,fd=3))
LISTEN 0      2048       127.0.0.1:8000       0.0.0.0:*     users:(("python3",pid=4121,fd=6))
```

???
t for TCP, l for listening, n for numbers, p for the process, which needs root. For a listening socket, Send-Q is the backlog limit and Recv-Q is connections waiting to be accepted. Here the app on port eight thousand listens only on loopback.

---

<!-- layout: section -->
# Name resolution
Apps do not ask DNS directly.

???
Programs call getaddrinfo, which follows nsswitch.conf. That is why dig and your app can disagree.

---

<!-- layout: anim -->
# How a name resolves

```anim
{
  "type": "graph",
  "title": "How getaddrinfo resolves api.example.com",
  "nodes": [
    { "id": "app", "label": "App", "col": 0, "row": 1 },
    { "id": "nss", "label": "nsswitch.conf", "col": 1, "row": 1 },
    { "id": "hosts", "label": "/etc/hosts", "col": 2, "row": 0 },
    { "id": "res", "label": "resolved 127.0.0.53", "col": 2, "row": 2 },
    { "id": "dns", "label": "Upstream DNS", "col": 4, "row": 2 },
    { "id": "dig", "label": "dig", "col": 4, "row": 0 }
  ],
  "edges": [
    { "from": "app", "to": "nss" },
    { "from": "nss", "to": "hosts", "label": "files" },
    { "from": "nss", "to": "res", "label": "resolve or dns" },
    { "from": "res", "to": "dns", "label": "cache miss" },
    { "from": "dig", "to": "dns", "label": "direct query" }
  ],
  "frames": [
    { "active": ["app", "nss"], "edges": [["app", "nss"]], "caption": "getaddrinfo reads the hosts line in nsswitch.conf." },
    { "active": ["nss", "hosts"], "edges": [["nss", "hosts"]], "status": { "hosts": "no entry" }, "caption": "/etc/hosts is checked first." },
    { "active": ["nss", "res", "dns"], "edges": [["nss", "res"], ["res", "dns"]], "status": { "dns": "203.0.113.10" }, "caption": "resolved asks upstream and caches the answer." },
    { "active": ["dig", "dns"], "edges": [["dig", "dns"]], "status": { "dig": "skips hosts" }, "caption": "dig skips nsswitch and /etc/hosts entirely." }
  ]
}
```

Use `getent hosts` to see what the app sees.

???
The app's lookup goes through nsswitch: files first, so a stale hosts entry wins over DNS. Then systemd-resolved, on Ubuntu and Fedora through the stub at one two seven dot zero dot zero dot fifty-three, which forwards and caches. dig talks to a DNS server directly, so it cannot show you a hosts-file problem.

---

<!-- layout: bullets -->
# DNS tools by job
- `getent hosts name`: what applications get
- `resolvectl status` and `query`: resolved's view, per interface
- `resolvectl flush-caches` after fixing a record
- `dig @1.1.1.1 name`: what a specific server says
- dig: `dnsutils` on Debian, `bind-utils` on Fedora

???
Use getent to reproduce the app's view, resolvectl on hosts that run systemd-resolved, and dig to ask a specific DNS server. Asking a public server tells you whether the record or your local resolver is wrong.

---

<!-- layout: section -->
# Debugging a connection
Refused, timed out and unreachable are different answers.

???
Now the method. curl minus v and curl's exit codes tell you which layer failed, even inside scripts.

---

<!-- layout: anim -->
# Four failures, four layers

```anim
{
  "type": "terminal",
  "title": "Four failures, four layers",
  "frames": [
    { "lines": ["$ curl -sS http://no-such-host.invalid/", "curl: (6) Could not resolve host: no-such-host.invalid"], "caption": "Exit 6: the name did not resolve." },
    { "lines": ["$ curl -sS http://127.0.0.1:9/", "curl: (7) Failed to connect to 127.0.0.1 port 9: Connection refused"], "caption": "Exit 7, refused: nothing listens there." },
    { "lines": ["$ curl -sS --connect-timeout 3 http://192.0.2.1/", "curl: (28) Connection timed out after 3000 milliseconds"], "caption": "Exit 28: packets dropped somewhere." },
    { "lines": ["$ curl -sS https://expired.badssl.com/", "curl: (60) SSL certificate problem: certificate has expired"], "caption": "Exit 60: TCP worked, TLS did not." }
  ]
}
```

Real runs with curl 7.61; newer versions word some messages differently.

???
Exit six is DNS. Exit seven with refused means the host answered with a reset because nothing listens. Exit twenty-eight is a timeout: no reply at all, usually a firewall drop or a bad route. Exit sixty means the connection worked but certificate verification failed.

---

<!-- layout: diagram -->
# What came back instead of SYN-ACK
```mermaid
sequenceDiagram
    participant C as Client
    participant H as Host
    C->>H: SYN to port 9000
    H-->>C: RST: refused
    C->>H: SYN to port 5432
    Note over C,H: dropped: timeout
```
Refused proves the path works; silence proves little.

???
A reset comes from the host's own kernel, so DNS, routes and firewalls were all fine. Silence could be a drop anywhere. Linux retries the SYN six times by default, so an attempt with no timeout can hang for about two minutes.

---

<!-- layout: numbers -->
# The worked example, step by step
- **Timeout (28)**: tcpdump shows SYNs arrive, no reply
- **ufw default deny** drops silently; allow **10.0.0.0/24** to **8000**
- **Refused (7)**: the error moved up a layer
- **127.0.0.1:8000** in ss; rebind to **0.0.0.0**, then **200**

???
The timeout plus SYNs arriving means the host firewall drops them. After allowing the load balancer's subnet, the error changes to refused, which is progress. ss shows the app bound to loopback; rebinding fixes it and the health check returns two hundred.

---

<!-- layout: anim -->
# Where the time goes in one request

```anim
{
  "type": "bars",
  "title": "Time spent in each phase of one HTTPS request",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "DNS", "value": 42 }], "caption": "Name lookup: 42 ms, cold cache." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }], "caption": "TCP handshake: 47 ms." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }, { "label": "TLS", "value": 70 }], "caption": "TLS 1.3 handshake: 70 ms." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }, { "label": "TLS", "value": 70 }, { "label": "Server wait", "value": 59 }], "highlight": ["DNS", "TLS"], "caption": "Setup was 73% of the 218 ms total." }
  ]
}
```

Measured with `curl -w` timing variables.

???
This is one real request to example.com. Resolving, connecting and the TLS handshake took a hundred and fifty-nine of the two hundred and eighteen milliseconds; the server itself answered in fifty-nine. That is why connection reuse matters so much for short requests.

---

<!-- layout: quiz -->
# `dig` returns 10.0.3.7, but the app connects to 10.0.9.9. Check first?
- `dig +trace`
- `getent hosts` for the same name (correct)
- `ip neigh`
- `ss -s`

???
The app resolves through getaddrinfo and nsswitch, which consults slash etc slash hosts and resolver caches that dig skips. getent follows the same path as the app and will show where ten dot zero dot nine dot nine comes from.

---

<!-- layout: recap -->
# Recap
- Resolve, route, connect, TLS, HTTP: find the first failure
- `ip -br addr`, `ip route get`, `ss -tlnp`
- `getent` for the app's view, `dig` for DNS's view
- Refused: nothing listens. Timeout: dropped. Unreachable: rejected
- curl exit codes 6, 7, 28 and 60 name the layer

???
That completes module two. Next module we use these tools on real servers: SSH, DNS and TLS in depth, reverse proxies, firewalls and a first deployment.
