---
title: "Linux networking"
slug: "10-linux-networking"
number: 10
module: "linux-internals"
summary: "Interfaces, addresses, routes, sockets and name resolution, inspected with ip, ss, dig, resolvectl and curl -v, and a layer-by-layer method for a connection that will not connect."
objectives:
  - "Inspect interfaces, addresses, routes and sockets with iproute2"
  - "Trace how a name resolves and how a connection opens"
  - "Debug a connection that will not connect, one layer at a time"
prerequisites: ["07-packages-and-services", "09-memory-cpu-and-performance"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "ip(8) (man7.org)"
    url: "https://man7.org/linux/man-pages/man8/ip.8.html"
  - title: "ip-route(8) (man7.org)"
    url: "https://man7.org/linux/man-pages/man8/ip-route.8.html"
  - title: "ss(8) (man7.org)"
    url: "https://man7.org/linux/man-pages/man8/ss.8.html"
  - title: "nsswitch.conf(5) (man7.org)"
    url: "https://man7.org/linux/man-pages/man5/nsswitch.conf.5.html"
  - title: "resolvectl(1) (man7.org)"
    url: "https://man7.org/linux/man-pages/man1/resolvectl.1.html"
  - title: "systemd-resolved.service(8) (freedesktop.org)"
    url: "https://www.freedesktop.org/software/systemd/man/latest/systemd-resolved.service.html"
  - title: "IP sysctl documentation (kernel.org)"
    url: "https://docs.kernel.org/networking/ip-sysctl.html"
  - title: "curl man page (curl.se)"
    url: "https://curl.se/docs/manpage.html"
---

## Why this matters

You deploy a new API server. The load balancer marks it unhealthy. From the load balancer host, `curl http://10.0.1.20:8000/health` hangs for a while and gives up.

People start guessing. One restarts the app. One reboots the server. One opens a ticket with the cloud provider. An hour later someone notices the app is listening on `127.0.0.1`, which only accepts connections from the same machine, and that a firewall is dropping port 8000 anyway. (An illustrative scenario; both causes are very common.)

The guessing was the expensive part. A connection passes through a fixed sequence of steps: resolve the name, pick a route, open a TCP connection, maybe negotiate TLS, then speak HTTP. Each step fails in a different, recognisable way. "Could not resolve host", "Connection refused", "Connection timed out" and "No route to host" each point to a different layer, and Linux has a tool to inspect each one. With the steps in your head, this incident takes five minutes and three commands.

## Mental model

Follow one request from your program to the wire.

```mermaid
flowchart LR
    A["App: connect to api.example.com:443"] --> N["Resolver: name to IP"]
    N --> R["Routing table: which interface and next hop"]
    R --> I["Interface: eth0 with an IP address"]
    I --> F["Firewalls on the path"]
    F --> S["Server socket listening on IP and port"]
    S --> T["TLS, then HTTP"]
```

Notice that each box has its own command. `getent`, `dig` and `resolvectl` for the name; `ip route` for the route; `ip addr` for the interface; `ss` for sockets on either end; `curl -v` for the whole chain at once. When something fails, find the first box that did not work, and only then think about why.

The modern tools come from the **iproute2** package (`iproute2` on Debian and Ubuntu, `iproute` on Fedora and RHEL), which is installed on every mainstream distribution. The older `ifconfig`, `route` and `netstat` come from `net-tools`, which many minimal images no longer include.

| Old (net-tools) | Modern (iproute2) | Shows |
|---|---|---|
| `ifconfig` | `ip addr`, `ip link` | interfaces and addresses |
| `route -n` | `ip route` | routing table |
| `arp -n` | `ip neigh` | neighbour (ARP) cache |
| `netstat -tlnp` | `ss -tlnp` | listening TCP sockets and owners |
| `netstat -i` | `ip -s link` | per-interface counters |

## Interfaces, addresses and routes

### Interfaces and addresses

An **interface** is where packets enter and leave: a physical NIC, a virtual NIC in a VM, the loopback `lo`, or a bridge. Modern systems name them predictably from hardware location, such as `enp0s3` or `ens5`; containers and some clouds still use `eth0`.

```text
$ ip -br addr
lo               UNKNOWN        127.0.0.1/8 ::1/128
ens5             UP             10.0.1.20/24 fe80::4f1:2bff:fe3a:91c2/64
```

`-br` (brief) gives one line per interface: name, state and addresses in CIDR form. `10.0.1.20/24` means the address is 10.0.1.20 and the first 24 bits are the network, so every address from 10.0.1.0 to 10.0.1.255 is on the same local link. `fe80::/64` addresses are IPv6 link-local addresses, present on every IPv6-enabled interface.

`sudo ip addr add 10.0.1.21/24 dev ens5` adds an address immediately, but it is gone at reboot. Persistent configuration belongs to the network manager your distribution uses: NetworkManager (`nmcli`) on Fedora and RHEL, netplan driving systemd-networkd on Ubuntu Server, and `/etc/network/interfaces` (ifupdown) on a default Debian server install.

### Routes

For every outgoing packet, the kernel looks up the destination in the **routing table** and picks the most specific matching route (longest prefix match).

```text
$ ip route
default via 10.0.1.1 dev ens5 proto dhcp src 10.0.1.20 metric 100
10.0.1.0/24 dev ens5 proto kernel scope link src 10.0.1.20 metric 100
```

The second line says 10.0.1.0/24 is directly reachable on `ens5`. The first, the **default route**, sends everything else to the gateway 10.0.1.1. You do not have to work out which route wins; ask the kernel:

```text
$ ip route get 1.1.1.1
1.1.1.1 via 10.0.1.1 dev ens5 src 10.0.1.20 uid 1000
    cache
```

The output names the gateway, the interface and the source address the kernel will use. On a host with several interfaces, the source address is often the surprise.

```mermaid
flowchart TD
    P["Packet to 10.0.2.7"] --> Q{"Most specific matching route"}
    Q -->|"10.0.0.0/16 via 10.0.1.254"| V["Send to VPN gateway"]
    Q -->|"no match beyond default"| D["Send to default gateway"]
    Q -->|"10.0.1.0/24 dev ens5"| L["Deliver on the local link"]
    L --> NB["ip neigh: find the MAC address"]
```

Notice that the /16 route wins for 10.0.2.7 over the default route, because 16 bits of match beat 0. A missing or wrong specific route is a common reason one subnet is unreachable while the internet works fine.

For destinations on the local link, the kernel needs the neighbour's MAC address. `ip neigh` shows the cache, with states such as `REACHABLE`, `STALE` and `FAILED`. A `FAILED` entry for your gateway means layer 2 is broken, and nothing above it will work.

## Sockets and ports

### What a socket is

A **socket** is the kernel object a program reads and writes. A TCP connection is identified by four values: local IP, local port, remote IP and remote port. A server first creates a **listening** socket bound to an address and port. Each accepted client gets its own connected socket.

The address a server binds to decides who can reach it:

- `127.0.0.1:8000`: only programs on the same machine.
- `10.0.1.20:8000`: only connections arriving at that one address.
- `0.0.0.0:8000` (IPv4) or `[::]:8000` (IPv6, often also accepting IPv4): every address on the host.

Ports below 1024 are privileged: binding to them needs root or the `CAP_NET_BIND_SERVICE` capability. In a systemd unit, `AmbientCapabilities=CAP_NET_BIND_SERVICE` lets a non-root service bind port 443. Outgoing connections take a source port from the **ephemeral range**, `net.ipv4.ip_local_port_range`, which is 32768 to 60999 by default.

### Reading ss

```text
$ sudo ss -tlnp
State  Recv-Q Send-Q Local Address:Port  Peer Address:Port Process
LISTEN 0      128          0.0.0.0:22         0.0.0.0:*     users:(("sshd",pid=812,fd=3))
LISTEN 0      2048       127.0.0.1:8000       0.0.0.0:*     users:(("python3",pid=4121,fd=6))
```

The flags read as: `-t` TCP, `-l` listening, `-n` numeric (no name lookups), `-p` show the owning process (needs root for other users' processes). Swap `-l` for `-a` to see all states, or add `-u` for UDP.

For a listening socket, `Send-Q` is the maximum accept backlog and `Recv-Q` is how many connections are waiting to be accepted. A `Recv-Q` near `Send-Q` means the app is not accepting fast enough. For a connected socket, `Recv-Q` is bytes received but not yet read by the app, and `Send-Q` is bytes sent but not yet acknowledged by the peer.

Other useful forms:

- `ss -tn state established '( dport = :5432 )'`: connections to a PostgreSQL server.
- `ss -tan state time-wait | wc -l`: connections in TIME-WAIT, the state the side that closes first keeps for a while so stray packets from the old connection are not confused with a new one.
- `ss -s`: totals per state.

## Name resolution

### The path a name takes

Programs do not talk to DNS servers directly. They call the C library's `getaddrinfo()`, which follows the `hosts:` line in `/etc/nsswitch.conf`. A typical Fedora line looks like this:

```text
hosts: files myhostname resolve [!UNAVAIL=return] dns
```

`files` is `/etc/hosts`. `myhostname` resolves the machine's own name. `resolve` asks **systemd-resolved**. `dns` uses the classic resolver, which reads nameservers from `/etc/resolv.conf`. The first source that answers wins, so a stale line in `/etc/hosts` overrides DNS for every program on the machine.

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
    { "active": ["app", "nss"], "edges": [["app", "nss"]], "caption": "The app calls getaddrinfo, which reads the hosts line in nsswitch.conf." },
    { "active": ["nss", "hosts"], "edges": [["nss", "hosts"]], "status": { "hosts": "no entry" }, "caption": "files comes first: /etc/hosts has no entry, so the lookup continues." },
    { "active": ["nss", "res"], "edges": [["nss", "res"]], "status": { "res": "cache miss" }, "caption": "systemd-resolved is asked next, here through its stub at 127.0.0.53." },
    { "active": ["res", "dns"], "edges": [["res", "dns"]], "status": { "dns": "203.0.113.10" }, "caption": "resolved forwards to the upstream server and caches the answer." },
    { "active": ["dig", "dns"], "edges": [["dig", "dns"]], "status": { "dig": "skips hosts" }, "caption": "dig talks to a DNS server directly and never reads /etc/hosts or nsswitch." }
  ]
}
```

Notice the last frame. `dig` is a DNS tool, not a resolver test. If `dig` and your app disagree, the difference is in `/etc/hosts`, nsswitch or the resolved cache. To see what applications see, use `getent hosts api.example.com`, which goes through the same `getaddrinfo()` path.

### systemd-resolved and resolvectl

Ubuntu and Fedora run **systemd-resolved** by default. Their `/etc/resolv.conf` points at a local stub listener, `nameserver 127.0.0.53`, and the real upstream servers, per interface, are known only to resolved. Debian and RHEL do not use it by default; there, `/etc/resolv.conf` lists the real servers, usually written by NetworkManager or DHCP.

On hosts that use resolved:

- `resolvectl status` shows the DNS servers and search domains per interface.
- `resolvectl query api.example.com` resolves through resolved and reports which interface and protocol answered.
- `resolvectl flush-caches` clears its cache after you fix a record.

```text
$ resolvectl query api.example.com
api.example.com: 203.0.113.10                    -- link: ens5

-- Information acquired via protocol DNS in 23.1ms.
-- Data is authenticated: no
```

(Simplified output; the trailing lines vary by systemd version.)

### dig

`dig` comes from `dnsutils` on Debian and Ubuntu (newer releases name it `bind9-dnsutils`) and from `bind-utils` on Fedora and RHEL. It shows exactly what a DNS server answers:

```text
$ dig example.com A +noall +answer
example.com.		234	IN	A	104.20.23.154
example.com.		234	IN	A	172.66.147.243
```

Real output; the addresses for example.com change over time. The 234 is the **TTL**, the seconds a resolver may cache the answer. `dig @1.1.1.1 example.com` asks a specific server, which tells you whether your local resolver or the record itself is wrong. `dig +short` prints only the answers. Lesson 12 covers record types and the full resolution chain.

## Debugging a connection

### curl -v walks every layer

`curl -v` prints each step: resolution, TCP connect, TLS handshake, the request it sends (lines starting with `>`) and the response headers (lines starting with `<`). A healthy run, abridged:

```text
$ curl -v https://api.example.com/health
*   Trying 203.0.113.10:443...
* Connected to api.example.com (203.0.113.10) port 443
* SSL connection using TLSv1.3 / TLS_AES_256_GCM_SHA384
* Server certificate:
*  subject: CN=api.example.com
*  SSL certificate verify ok.
> GET /health HTTP/2
> Host: api.example.com
< HTTP/2 200
< content-type: application/json
```

(Abridged; exact wording varies between curl versions.) The value of `-v` is in where it stops. The first line that is missing tells you the layer that failed.

```anim
{
  "type": "terminal",
  "title": "Four failures, four layers",
  "frames": [
    { "lines": ["$ curl -sS http://no-such-host.invalid/", "curl: (6) Could not resolve host: no-such-host.invalid"], "caption": "Exit 6: name resolution failed. Check getent, resolvectl and dig." },
    { "lines": ["$ curl -sS http://127.0.0.1:9/", "curl: (7) Failed to connect to 127.0.0.1 port 9: Connection refused"], "caption": "Exit 7, refused: the host answered, but nothing listens on that address and port." },
    { "lines": ["$ curl -sS --connect-timeout 3 http://192.0.2.1/", "curl: (28) Connection timed out after 3000 milliseconds"], "caption": "Exit 28, timeout: packets are dropped, often by a firewall or a wrong route." },
    { "lines": ["$ curl -sS https://expired.badssl.com/", "curl: (60) SSL certificate problem: certificate has expired"], "caption": "Exit 60: TCP worked, TLS verification failed." }
  ]
}
```

Notice that the exit codes separate the layers even in scripts. These are real runs with curl 7.61 on RHEL 8; newer curl versions word some messages differently, but the exit codes are stable. "No route to host" (also exit 7) usually means a router or firewall answered with an ICMP rejection, which is what firewalld's default zone sends.

### Refused, timed out, unreachable

A TCP connection opens with a three-way handshake: the client sends SYN, the server replies SYN-ACK, the client sends ACK. What comes back instead of the SYN-ACK tells you which layer stopped it.

```mermaid
sequenceDiagram
    participant C as Client
    participant H as Server host
    C->>H: SYN to port 8000
    H-->>C: SYN-ACK, a socket is listening
    C->>H: SYN to port 9000
    H-->>C: RST, nothing listens: refused
    C->>H: SYN to port 5432
    Note over C,H: firewall drops it, no reply: timeout
```

Notice that "refused" is good news of a kind. The packet reached the host and its kernel answered, so DNS, routing and firewalls are all fine; only the socket is missing. A timeout tells you much less, because silence looks the same wherever the packet was dropped. The client retries the SYN several times with growing gaps before giving up, which is why a connection attempt with no timeout set can hang for about two minutes with Linux defaults (`net.ipv4.tcp_syn_retries` is 6).

| Symptom | What happened on the wire | Usual cause | Next command |
|---|---|---|---|
| Could not resolve host | no address for the name | typo, missing record, wrong resolver | `getent hosts`, `resolvectl query`, `dig` |
| Connection refused | the host replied with a TCP reset | nothing listening, or bound to another address | `ss -tlnp` on the server |
| Connection timed out | no reply at all | firewall dropping, security group, wrong route | `ip route get`, firewall rules, `tcpdump` |
| No route to host | an ICMP unreachable came back | firewall rejecting, or no route | firewall rules, `ip route` |
| TLS error | connected, handshake failed | wrong name, expired or untrusted certificate | `curl -v`, `openssl s_client` |
| HTTP 4xx or 5xx | the whole chain worked | the application | app logs, `journalctl -u` |

Firewalls differ by family: Fedora and RHEL use firewalld (`sudo firewall-cmd --list-all`), Ubuntu offers ufw (`sudo ufw status verbose`), and both sit on nftables underneath (`sudo nft list ruleset`). Cloud security groups are outside the host and invisible to all of these.

When the server side is unclear, watch packets arrive: `sudo tcpdump -ni any tcp port 8000`. SYN packets arriving with no reply mean the host firewall or the socket is the problem. No packets at all mean the drop is somewhere before the host.

## Worked example

The opening incident, solved one layer at a time. The load balancer is 10.0.0.5, the app server 10.0.1.20, on Ubuntu with ufw enabled.

**Step 1: name and route.** The load balancer uses the IP directly, so DNS is not involved. On the load balancer, `ip route get 10.0.1.20` shows `via 10.0.0.1 dev ens5`, a sane route.

**Step 2: what does the client see?** `curl -sS --connect-timeout 5 http://10.0.1.20:8000/health` prints `curl: (28) Connection timed out after 5001 milliseconds`. A timeout, not a refusal: packets are being dropped.

**Step 3: are packets reaching the server?** On the server, `sudo tcpdump -ni ens5 tcp port 8000` shows SYN packets arriving from 10.0.0.5, with no replies. The network delivers them; the host drops them.

**Step 4: the host firewall.** `sudo ufw status verbose` shows `Default: deny (incoming)` and only `22/tcp ALLOW IN`. ufw's deny drops silently, which matches the timeout. Allow the load balancer's subnet only:

```bash
sudo ufw allow from 10.0.0.0/24 to any port 8000 proto tcp
# Fedora/RHEL equivalent with firewalld:
# sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv4" source address="10.0.0.0/24" port port="8000" protocol="tcp" accept'
# sudo firewall-cmd --reload
```

**Step 5: retry.** Now the client gets `curl: (7) Failed to connect to 10.0.1.20 port 8000: Connection refused`. Progress: the error moved up one layer. The host answers with a reset, so nothing is listening on 10.0.1.20:8000.

**Step 6: the socket.** On the server, `sudo ss -tlnp 'sport = :8000'` shows `127.0.0.1:8000 ... users:(("python3",pid=4121,fd=6))`. The app binds to loopback only. Change its listen address to `0.0.0.0:8000` (or `10.0.1.20:8000`) in its config or unit, then `sudo systemctl restart api`.

**Step 7: confirm and measure.** `curl -sS -o /dev/null -w '%{http_code}\n' http://10.0.1.20:8000/health` prints `200`. The health check goes green.

To see where time goes on a healthy request, `curl -w` prints the timing of each phase. One real HTTPS request to example.com gave these cumulative times: name lookup 42 ms, TCP connected at 89 ms, TLS done at 159 ms, first byte at 218 ms.

```anim
{
  "type": "bars",
  "title": "Time spent in each phase of one HTTPS request",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "DNS", "value": 42 }], "caption": "Resolving the name took 42 ms on a cold cache." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }], "caption": "The TCP handshake took 47 ms, about one round trip." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }, { "label": "TLS", "value": 70 }], "caption": "The TLS 1.3 handshake took another 70 ms." },
    { "bars": [{ "label": "DNS", "value": 42 }, { "label": "TCP connect", "value": 47 }, { "label": "TLS", "value": 70 }, { "label": "Server wait", "value": 59 }], "highlight": ["DNS", "TLS"], "caption": "The server answered 59 ms later; setup was 73% of the total 218 ms." }
  ]
}
```

Notice how much of a short request is setup. A second run with a warm DNS cache took 7.5 ms for the lookup. This is why connection reuse and keep-alive matter so much, a topic lessons 12 and 13 return to. The command was `curl -s -o /dev/null -w 'dns=%{time_namelookup} connect=%{time_connect} tls=%{time_appconnect} ttfb=%{time_starttransfer}\n' https://example.com`; your numbers will differ with distance and network.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Bind to `127.0.0.1` | Unreachable from outside, even if the firewall is open | Needs a local proxy for outside traffic | App behind a reverse proxy on the same host |
| Bind to `0.0.0.0` | Reachable on every interface | Exposed wherever the firewall allows | App reached directly by a load balancer |
| Firewall drop | Gives scanners nothing | Clients wait for timeouts; harder to debug | Internet-facing default policy |
| Firewall reject | Fast, clear failure for clients | Confirms the host exists | Internal networks where fast failure helps |
| systemd-resolved | Per-interface DNS, caching, split DNS for VPNs | One more layer between apps and DNS | Laptops, VPN users, Ubuntu and Fedora defaults |

Failure modes to plan for:

- **Stale `/etc/hosts` entries.** A test entry left in place overrides DNS for every program. `getent hosts` shows it; `dig` does not.
- **Ephemeral port exhaustion.** A client opening many short connections to one destination can use up the roughly 28,000 ports in the default range, mostly stuck in TIME-WAIT. Reuse connections with keep-alive or pooling.
- **Accept queue overflow.** A slow app lets the listen backlog fill; new connections are dropped or reset. Watch `Recv-Q` on listening sockets in `ss -tlnp`.

## Common mistakes

- **Using `dig` to test what the app sees:** `dig` skips `/etc/hosts`, nsswitch and the resolved cache. Use `getent hosts`.
- **Treating "refused" and "timed out" as the same:** refused means the host answered and nothing listens; timed out means packets were dropped. Different layers, different fixes.
- **Binding to `127.0.0.1` and expecting remote clients:** loopback is local only. Check the bind address with `ss -tlnp`.
- **Adding addresses or routes with `ip` and expecting them after reboot:** `ip` changes are runtime only. Use NetworkManager, netplan or ifupdown.
- **Running `ss -p` without root:** the process column is empty for other users' sockets. Use `sudo`.
- **Forgetting the cloud security group:** the host firewall can be open while the provider drops traffic. If `tcpdump` sees nothing, look outside the host.

## In an interview

Classic prompts: "what happens when you type a URL and press Enter?" and "a service cannot reach the database; how do you debug it?"

A strong answer goes layer by layer: name resolution through nsswitch, `/etc/hosts` and DNS; route selection by longest prefix; the TCP handshake and what refused, timed out and unreachable mean; TLS; then HTTP. It names the tool for each step (`getent`, `resolvectl`, `dig`, `ip route get`, `ss`, `curl -v`, `tcpdump`) and narrows down by finding the first step that fails.

Likely follow-ups:

- **"What is the difference between Connection refused and a timeout?"** Refused is a TCP reset from the host: it is reachable, but nothing listens there. A timeout means no reply, usually a firewall dropping packets or a routing problem.
- **"`dig` returns the right IP but the app connects elsewhere. Why?"** The app resolves through `getaddrinfo`, which may hit `/etc/hosts` or a resolver cache first. Compare with `getent hosts`.
- **"How do you see which process owns port 8000?"** `sudo ss -tlnp 'sport = :8000'`.

## Practice

1. A server has routes `default via 10.0.0.1`, `10.0.0.0/16 dev eth0` and `10.8.0.0/24 via 10.0.0.50`. Which route does a packet to 10.8.0.9 take, and what single command confirms it?

> [!TIP]
> **Answer:** `10.8.0.0/24 via 10.0.0.50`, because 24 matching bits beat the /16 and the default. `ip route get 10.8.0.9` prints the chosen route, interface and source address.

2. `dig api.internal +short` returns `10.0.3.7`, but the app logs connection errors to `10.0.9.9`. What do you check first?

> [!TIP]
> **Answer:** `getent hosts api.internal`, which follows the same path as the app. It probably returns 10.0.9.9 from a stale `/etc/hosts` line, or from a cached answer; fix the file or run `resolvectl flush-caches` on hosts that use systemd-resolved.

3. A client gets "Connection refused" from 10.0.1.20:5432. `ss -tlnp` on the server shows `LISTEN ... 127.0.0.1:5432`. Explain the error and two possible fixes.

> [!TIP]
> **Answer:** The host received the SYN, but no socket listens on 10.0.1.20:5432, so the kernel replied with a reset. Fix by binding PostgreSQL to the private address or `0.0.0.0` (with the firewall limited to clients), or keep it on loopback and connect through an SSH tunnel or a local proxy.

## Recap

- A connection is a chain: resolve, route, connect, TLS, HTTP. Find the first link that fails.
- `ip -br addr`, `ip route` and `ip route get` show interfaces and the route the kernel will really use.
- `ss -tlnp` shows listening sockets, their bind address and their owner; the bind address decides who can connect.
- Apps resolve through nsswitch: `/etc/hosts`, then systemd-resolved or DNS. `getent hosts` matches the app; `dig` asks DNS directly.
- `curl -v` and curl's exit codes separate DNS (6), connect (7), timeout (28) and TLS (60) failures.
- Refused means nothing listens; timed out means packets are dropped; unreachable means something rejected them.

## Further reading

- [ip(8)](https://man7.org/linux/man-pages/man8/ip.8.html): the iproute2 command and its objects: link, address, route, neighbour.
- [ip-route(8)](https://man7.org/linux/man-pages/man8/ip-route.8.html): route selection and `ip route get`.
- [ss(8)](https://man7.org/linux/man-pages/man8/ss.8.html): socket listing, state filters and the meaning of each column.
- [nsswitch.conf(5)](https://man7.org/linux/man-pages/man5/nsswitch.conf.5.html): how name lookups choose between files, DNS and other sources.
- [systemd-resolved.service(8)](https://www.freedesktop.org/software/systemd/man/latest/systemd-resolved.service.html): the stub resolver, per-link DNS and how `/etc/resolv.conf` is managed.
- [IP sysctl documentation](https://docs.kernel.org/networking/ip-sysctl.html): kernel networking settings such as the ephemeral port range.
