---
title: "Internet fundamentals"
slug: 04-internet-fundamentals
order: 4
stage: A
module: foundations
summary: "Trace a web request through DNS, TCP or QUIC, TLS, HTTP, proxies and CDNs, and count the round trips that make it slow."
level: beginner
estimatedMinutes: 55
status: draft
prerequisites: [03-back-of-the-envelope-estimation]
objectives:
  - "Explain how a hostname is resolved through stub, recursive and authoritative DNS servers, and how TTL affects caching"
  - "Compare TCP and UDP, and count the round trips in TCP, TLS 1.3 and QUIC handshakes"
  - "Compare HTTP/1.1, HTTP/2 and HTTP/3 in terms of connections, multiplexing and head-of-line blocking"
  - "Explain what forward proxies, reverse proxies and CDNs do and where each sits"
  - "Calculate a latency budget for a first request and a repeat request from round-trip time"
tags: [networking, dns, tcp, tls, http, cdn]
related:
  - ../labs/02-tracing-a-web-request.md
  - ../case-studies/01-url-shortener.md
slides: ../slides/04-internet-fundamentals.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A company in Virginia launches its web app in India. The server responds in 30 ms, measured on the server. Users in Mumbai report that the first page takes almost a second to show anything. The team profiles the code, finds nothing slow and starts rewriting the template engine.

The code was never the problem. Before the server's 30 ms of work, the browser had to look up the hostname, open a TCP connection, negotiate TLS and send the request, and every one of those steps crossed the Pacific or the Atlantic at least once. With a round-trip time of about 200 ms, four round trips cost 800 ms. No amount of server optimization could have recovered that time. Putting a CDN edge in Mumbai, or using a protocol with fewer round trips, could.

System design needs a working model of the network because almost every user-facing latency target is decided by the number of round trips multiplied by the distance.

## Mental model

Think of sending a parcel internationally. First you look up the recipient's street address from their name (DNS). Then you call the recipient to agree that they are ready to receive and confirm they can hear you (the TCP handshake). Then you agree on a secret code so nobody else can read your parcels (TLS). Only then do you send the parcel and wait for the reply (HTTP request and response). Each phone call is a round trip, and the longer the distance, the longer each call takes. A local depot that keeps copies of popular parcels near you (a CDN) means most calls never leave your city.

Precisely: a web request is a stack of protocols. **IP** moves packets between addresses. **DNS** maps names to addresses. **TCP** or **UDP** carries data between ports on two hosts. **TLS** adds encryption and server authentication. **HTTP** defines requests and responses. **QUIC** combines transport and TLS over UDP for HTTP/3. A **round-trip time (RTT)** is the time for a packet to reach the peer and a reply to return. User-facing latency is roughly `(number of sequential round trips × RTT) + server processing time + transfer time`.

## How it works

### IP addresses and packets

The Internet Protocol (IP) gives every network interface an address and delivers *packets* on a best-effort basis: packets can be lost, duplicated or reordered. IPv4 addresses are 32 bits (about 4.3 billion addresses, written like `93.184.215.34`). IPv6 addresses are 128 bits (written like `2606:2800:21f:cb07::1`). Routers forward each packet independently toward its destination. Anything more reliable, such as ordered delivery, is built on top.

### DNS resolution

The Domain Name System (DNS) maps names such as `api.example.com` to IP addresses. It is a distributed, hierarchical, heavily cached database.

```mermaid
sequenceDiagram
    participant B as Browser / OS stub
    participant R as Recursive resolver
    participant Root as Root server
    participant TLD as .com TLD server
    participant Auth as Authoritative server for example.com
    B->>R: A record for api.example.com?
    R->>Root: api.example.com?
    Root-->>R: Ask .com servers (referral)
    R->>TLD: api.example.com?
    TLD-->>R: Ask example.com nameservers (referral)
    R->>Auth: api.example.com?
    Auth-->>R: 203.0.113.10, TTL 300 s
    R-->>B: 203.0.113.10 (cached for 300 s)
```

Notice that the browser makes one request and the recursive resolver does the walking; on a warm cache the resolver answers immediately and the three upstream round trips disappear.

Key roles:

- **Stub resolver:** the small client in the operating system that asks one recursive resolver.
- **Recursive resolver:** run by an ISP, a company or a public service. It follows referrals from the root to the authoritative server and caches every answer.
- **Authoritative server:** holds the actual records for a zone (`example.com`) and gives definitive answers.

Common record types: `A` (IPv4 address), `AAAA` (IPv6), `CNAME` (alias to another name), `NS` (nameservers for a zone), `MX` (mail), `TXT` (arbitrary text, often for verification).

Every answer carries a **TTL (time to live)** in seconds. Resolvers and clients may cache the answer for that long. TTL is a design trade-off. A TTL of 3,600 s means fewer lookups and lower latency, but if you change the IP address during an incident, some clients keep using the old one for up to an hour. A TTL of 30 s lets you fail over quickly, at the cost of more lookups. Some clients and resolvers do not respect short TTLs perfectly, so DNS-based failover is never instant.

DNS traditionally uses UDP port 53 for queries, falling back to TCP for large responses. Encrypted variants include DNS over TLS and DNS over HTTPS.

### TCP and UDP

**TCP (Transmission Control Protocol)** provides a reliable, ordered byte stream between two hosts. It numbers bytes, acknowledges them, retransmits lost segments and controls its sending rate to avoid overwhelming the receiver (flow control) and the network (congestion control). Before any data flows, TCP performs a **three-way handshake**: `SYN`, `SYN-ACK`, `ACK`. The client can send its first data with the final `ACK`, so the handshake costs **one RTT** before the request leaves.

New connections also start slowly. TCP's congestion window begins small (commonly 10 segments, about 14 KB) and grows as acknowledgments arrive. A fresh connection cannot use the full bandwidth of a fast link for its first few round trips. Reusing warm connections avoids both the handshake and slow start.

**UDP (User Datagram Protocol)** sends independent datagrams with no handshake, no ordering, no retransmission and no congestion control. It is useful when an application prefers to handle loss itself or when old data is worthless: DNS queries, voice and video calls, online games, and QUIC.

| Property | TCP | UDP |
|---|---|---|
| Connection setup | 1 RTT handshake | None |
| Delivery | Reliable, ordered byte stream | Best effort, unordered datagrams |
| Congestion control | Built in | Application's job |
| Head-of-line blocking | Yes: a lost segment stalls all later bytes | No |
| Typical uses | HTTP/1.1, HTTP/2, databases, SSH | DNS, media, games, QUIC |

### TLS 1.3

TLS (Transport Layer Security) encrypts traffic and lets the client verify the server's identity using certificates. TLS 1.3 (RFC 8446) reduced the full handshake to **one RTT**, down from two in TLS 1.2. The client sends its supported cipher suites and a key share in `ClientHello`; the server replies with its key share, certificate and `Finished`; the client can then send encrypted application data.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: TCP handshake (1 RTT)
    C->>S: SYN
    S-->>C: SYN-ACK
    C->>S: ACK
    Note over C,S: TLS 1.3 handshake (1 RTT)
    C->>S: ClientHello + key share
    S-->>C: ServerHello + key share, Certificate, Finished
    C->>S: Finished + HTTP GET /
    S-->>C: HTTP 200 OK + body
    Note over C,S: Total before first response byte: 3 RTT
```

Notice that the HTTP request rides along with the client's TLS `Finished`, so a new HTTPS connection over TCP costs three round trips until the first response byte: TCP, TLS, then the request itself.

TLS 1.3 also supports **0-RTT resumption**: a client that connected recently can send application data in its very first flight. The catch is that 0-RTT data can be replayed by an attacker, so servers should accept it only for idempotent requests such as `GET`.

### HTTP/1.1, HTTP/2 and HTTP/3

**HTTP/1.1** sends text requests and responses over TCP. Connections are **persistent (keep-alive)** by default, so one TCP+TLS setup can serve many requests in sequence. But a connection carries one request at a time; a slow response blocks the next one. Browsers work around this by opening several connections per origin, commonly about six.

**HTTP/2** (RFC 9113) keeps the same semantics (methods, status codes, headers) but uses a binary framing layer. It **multiplexes** many concurrent streams over a single TCP connection and compresses headers with HPACK. That removes HTTP-level head-of-line blocking. However, TCP still delivers bytes in order, so one lost packet stalls *all* streams on the connection until it is retransmitted. That is **TCP head-of-line blocking**, and it hurts most on lossy mobile networks.

**HTTP/3** (RFC 9114) runs over **QUIC** (RFC 9000), a transport built on UDP. QUIC integrates TLS 1.3, so transport and cryptographic setup complete together in **one RTT** (or zero with resumption). Streams are independent at the transport level, so a lost packet only stalls the stream it belongs to. QUIC also identifies connections by connection IDs rather than by IP and port, so a phone moving from Wi-Fi to cellular can keep its connection.

| | HTTP/1.1 | HTTP/2 | HTTP/3 |
|---|---|---|---|
| Transport | TCP (+ TLS) | TCP + TLS | QUIC over UDP (TLS 1.3 built in) |
| Requests per connection at once | 1 | Many (multiplexed) | Many (multiplexed) |
| Head-of-line blocking | HTTP and TCP level | TCP level only | Per stream only |
| New-connection setup to first byte | 3 RTT (TCP + TLS 1.3 + request) | 3 RTT | 2 RTT (QUIC/TLS + request) |
| Header compression | None | HPACK | QPACK |

In practice HTTP/3 needs UDP to be allowed through firewalls, so clients fall back to HTTP/2 when UDP is blocked. Servers advertise HTTP/3 support with the `Alt-Svc` header or DNS `HTTPS` records.

### Proxies and reverse proxies

A **forward proxy** acts on behalf of clients: a corporate proxy that all employee traffic passes through for filtering or caching. The server sees the proxy, not the client.

A **reverse proxy** acts on behalf of servers: clients connect to it believing it is the server, and it forwards requests to backend instances. Reverse proxies terminate TLS, balance load across backends, cache responses, compress, enforce rate limits and hide internal topology. Most production web systems put one in front of their services. Lesson 9 covers load balancing in depth.

Because the proxy terminates the client's connection, it can keep **warm, long-lived connections** to backends. Backend requests then pay no handshake cost at all.

### CDNs

A **content delivery network (CDN)** is a large, geographically distributed set of reverse proxies called *edge* servers or points of presence. DNS or anycast routing sends each user to a nearby edge. The edge:

1. Terminates TCP/TLS or QUIC close to the user, so handshakes cost a short local RTT.
2. Serves cached content (images, scripts, video segments, even some API responses) directly.
3. Forwards cache misses to the origin over already-warm connections across the provider's backbone.

The cache rules come from HTTP caching headers such as `Cache-Control: max-age=86400` and validators such as `ETag`. Lesson 13 covers media delivery through CDNs.

### Where latency goes

For a request from a client to a distant server, the time breaks into:

- **Propagation:** distance ÷ signal speed. Light in fiber covers about 200 km per ms, so each 100 km of path adds about 1 ms of RTT.
- **Round trips:** DNS, TCP, TLS and request each need at least one, unless cached or reused.
- **Transmission:** bytes ÷ bandwidth, plus slow start on new connections.
- **Queuing:** waiting in buffers at routers, load balancers and servers under load.
- **Server processing:** the part you usually measure, and often the smallest.

## Worked example

A user in Mumbai opens `https://app.example.com`, whose only servers are in Virginia. Assumptions:

- RTT Mumbai to Virginia: **200 ms**. (Great-circle distance is about 13,000 km; the fiber-speed floor is `2 × 13,000 km ÷ 200,000 km/s = 130 ms`, and real paths are longer.)
- DNS: the local recursive resolver is 20 ms away and has a cold cache; walking root, TLD and authoritative servers adds **50 ms**. Total DNS: **70 ms**.
- Server processing: **30 ms**. Response fits in the initial congestion window, so transfer adds no extra round trip.

**Case 1: first visit, HTTP/2 over TCP and TLS 1.3.**

| Step | Time |
|---|---|
| DNS (cold) | 70 ms |
| TCP handshake (1 RTT) | 200 ms |
| TLS 1.3 handshake (1 RTT) | 200 ms |
| HTTP request and response (1 RTT) | 200 ms |
| Server processing | 30 ms |
| **Total to first byte** | **700 ms** |

**Case 2: first visit, HTTP/3 over QUIC.** QUIC merges transport and TLS setup into one RTT: `70 + 200 + 200 + 30 = 500 ms`. Saving: 200 ms, or 29%.

**Case 3: repeat request on a warm connection.** DNS is cached and the connection is reused: `200 + 30 = 230 ms`. Connection reuse cuts the cost by more than two thirds.

**Case 4: first visit through a CDN edge in Mumbai** with a 20 ms RTT to the user, and a cache hit at the edge taking 5 ms.

| Step | Time |
|---|---|
| DNS (cold, resolves to nearby edge) | 70 ms |
| TCP to edge (1 RTT) | 20 ms |
| TLS to edge (1 RTT) | 20 ms |
| Request to edge (1 RTT) | 20 ms |
| Edge cache hit | 5 ms |
| **Total** | **135 ms** |

On a cache miss, the edge forwards over a warm connection to Virginia: add `200 ms RTT + 30 ms server = 230 ms`, total **365 ms**. That is still about half of Case 1, because the three handshake round trips ran over a 20 ms path instead of a 200 ms path.

The lesson: latency engineering is mostly about **removing round trips** (connection reuse, TLS 1.3, QUIC, 0-RTT) and **shortening the remaining ones** (CDNs, edge termination, regions near users).

## Trade-offs and failure modes

| Technique | Benefit | Cost or risk |
|---|---|---|
| Long DNS TTL | Fewer lookups, resilient to DNS outages | Slow failover; stale records during incidents |
| Short DNS TTL | Fast traffic shifting | More query load and lookup latency; some clients ignore it |
| Keep-alive / connection pooling | Removes handshakes and slow start | Idle connections consume memory; load balancers must handle long-lived connections fairly |
| HTTP/2 multiplexing | One connection, many streams | TCP head-of-line blocking on lossy links |
| HTTP/3 / QUIC | Fewer RTTs, no transport HOL blocking, connection migration | UDP blocked on some networks; more CPU for user-space crypto |
| TLS 0-RTT | Saves one RTT on resumption | Replay risk; only safe for idempotent requests |
| CDN | Short RTTs, offloaded origin | Cost, cache invalidation complexity, another dependency that can fail |

Failure modes to know: a DNS provider outage makes a healthy service unreachable; an expired TLS certificate breaks every client at once; a misconfigured CDN can cache private, per-user responses and serve them to other users; and a reverse proxy with too few connections to backends becomes a hidden bottleneck.

## Common mistakes

- Measuring latency only at the server and ignoring network round trips.
- Assuming DNS changes take effect immediately.
- Opening a new connection per request between services instead of pooling.
- Believing HTTP/2 removes all head-of-line blocking; it removes only the HTTP-level kind.
- Accepting non-idempotent requests (such as `POST /payments`) as TLS 0-RTT data.
- Letting a CDN cache responses that depend on cookies or authorization headers.
- Forgetting that the speed of light sets a floor that no protocol change removes.

## Try it

Use commonly installed tools to watch the phases of a real request:

```bash
# DNS: see the answer and its TTL
dig +noall +answer example.com

# Follow the delegation chain from the root
dig +trace example.com

# Time each phase of an HTTPS request
curl -o /dev/null -s -w 'dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s first_byte=%{time_starttransfer}s total=%{time_total}s\n' https://example.com/
```

Run the `curl` command twice. Compare `connect - dns` (TCP RTT) and `tls - connect` (TLS RTT). Then run it against a site hosted far away from you and note how each phase grows by roughly the same RTT. [Lab 02: Tracing a web request](../labs/02-tracing-a-web-request.md) walks through this in detail, including comparing HTTP/1.1 and HTTP/2.

## Knowledge check

1. Your DNS record for `api.example.com` has a TTL of 3,600 s. At 10:00 you change its IP address. When can you be confident that all well-behaved clients use the new address?

<details><summary>Answer</summary>

Not before about 11:00, one TTL after the change, because resolvers and clients that fetched the record just before 10:00 may cache the old answer for up to 3,600 s. Some clients and resolvers keep records longer than the TTL, so the real tail can be longer. Lower the TTL well before a planned change.

</details>

2. How many round trips does a brand-new HTTPS request over HTTP/2, TCP and TLS 1.3 need before the first response byte, ignoring DNS? How many with HTTP/3?

<details><summary>Answer</summary>

HTTP/2 over TCP: 3 RTT (TCP handshake, TLS 1.3 handshake, request/response). HTTP/3 over QUIC: 2 RTT (combined QUIC and TLS handshake, then request/response), or 1 RTT with 0-RTT resumption.

</details>

3. Why can HTTP/2 perform worse than several HTTP/1.1 connections on a lossy mobile network?

<details><summary>Answer</summary>

HTTP/2 multiplexes all streams over one TCP connection. TCP delivers bytes in order, so a single lost packet stalls every stream until retransmission. With several HTTP/1.1 connections, a loss stalls only one connection. HTTP/3 over QUIC fixes this by making streams independent at the transport layer.

</details>

4. What is the difference between a forward proxy and a reverse proxy?

<details><summary>Answer</summary>

A forward proxy represents clients: clients are configured to send traffic through it, and servers see the proxy. A reverse proxy represents servers: clients connect to it as if it were the server, and it forwards to backends, typically terminating TLS, balancing load and caching.

</details>

5. Two cities are 4,000 km apart by fiber. What is the minimum possible RTT, and why can a real request take ten times longer?

<details><summary>Answer</summary>

Minimum RTT = `2 × 4,000 km ÷ 200,000 km/s = 40 ms`. A real request takes longer because paths are not straight, routers add queuing delay, and a new HTTPS request needs several sequential round trips (DNS, TCP, TLS, request), plus server processing and slow start for larger responses.

</details>

## Summary

- User latency ≈ sequential round trips × RTT + processing + transfer; RTT is bounded by distance.
- DNS resolves names through recursive and authoritative servers; TTL trades lookup cost against failover speed.
- TCP gives reliable ordered streams with a 1-RTT handshake; UDP gives raw datagrams; TLS 1.3 adds 1 RTT.
- HTTP/1.1 uses keep-alive but serializes requests; HTTP/2 multiplexes over TCP; HTTP/3 runs over QUIC and avoids transport head-of-line blocking.
- Reverse proxies and CDNs terminate connections near users and reuse warm connections to origins.
- Remove round trips first, then shorten the ones that remain.

## Further reading

- [RFC 1034](https://www.rfc-editor.org/rfc/rfc1034) and [RFC 1035](https://www.rfc-editor.org/rfc/rfc1035): the original DNS concepts and protocol specification.
- [RFC 9293](https://www.rfc-editor.org/rfc/rfc9293): the current consolidated TCP specification.
- [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446): TLS 1.3, including the 1-RTT handshake and 0-RTT replay caveats.
- [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110), [RFC 9113](https://www.rfc-editor.org/rfc/rfc9113) and [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114): HTTP semantics, HTTP/2 and HTTP/3.
- [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000): QUIC transport, streams and connection migration.
- Ilya Grigorik, [*High Performance Browser Networking*](https://hpbn.co/) (O'Reilly, free online): a practitioner's explanation of latency, TCP, TLS and HTTP/2.

## Next

Continue to [Lesson 05: API design](../lessons/05-api-design.md), which builds on HTTP semantics. Measure the phases yourself in [Lab 02: Tracing a web request](../labs/02-tracing-a-web-request.md).
