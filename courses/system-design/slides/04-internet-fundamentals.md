---
theme: default
title: "Internet fundamentals"
info: "StackShade · System Design · Lesson 04"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/04-internet-fundamentals.md
---

# Internet fundamentals

DNS, TCP, TLS, HTTP, proxies and CDNs, counted in round trips

StackShade · System Design · Lesson 04

<!-- Say: This lesson gives you a working model of the network. Almost every user-facing latency target is decided by round trips times distance. -->

---

# 30 ms on the server, 1 s for the user

- Servers in Virginia, users in Mumbai
- RTT ≈ 200 ms
- DNS + TCP + TLS + request ≈ 4 round trips ≈ 800 ms

Rewriting the template engine will not help.

<!-- Say: The team profiled the code and found nothing, because the code was never the problem. The round trips were. -->

---

# The stack

| Layer | Job |
|---|---|
| IP | Move packets between addresses, best effort |
| DNS | Names → addresses |
| TCP / UDP | Bytes between ports |
| TLS | Encryption + server identity |
| HTTP | Requests and responses |
| QUIC | Transport + TLS over UDP, for HTTP/3 |

`latency ≈ round trips × RTT + processing + transfer`

<!-- Say: Keep this formula in mind for the rest of the lesson. We will count round trips at every layer. -->

---

# DNS resolution

```mermaid
sequenceDiagram
    participant B as Stub
    participant R as Recursive resolver
    participant Root
    participant TLD as .com TLD
    participant A as Authoritative
    B->>R: api.example.com?
    R->>Root: ?
    Root-->>R: ask .com
    R->>TLD: ?
    TLD-->>R: ask example.com NS
    R->>A: ?
    A-->>R: 203.0.113.10, TTL 300
    R-->>B: 203.0.113.10
```

<!-- Say: The browser asks once. The recursive resolver walks root, top-level domain and authoritative servers, and caches every answer. On a warm cache those upstream trips disappear. -->

---

# TTL is a trade-off

| TTL | Upside | Downside |
|---|---|---|
| 3,600 s | Fewer lookups | Up to 1 h to fail over |
| 30 s | Fast traffic shifting | More lookups; some clients ignore it |

Lower the TTL **before** a planned change.

<!-- Say: DNS failover is never instant. Some resolvers hold records longer than the TTL, so plan for a tail. -->

---

# TCP vs UDP

| | TCP | UDP |
|---|---|---|
| Setup | 1 RTT handshake | none |
| Delivery | Reliable, ordered | Best effort |
| Congestion control | Built in | App's job |
| HOL blocking | Yes | No |

TCP slow start: first window ~10 segments (~14 KB).

<!-- Say: TCP gives a reliable ordered stream but costs a handshake and starts slowly. Reusing warm connections avoids both. -->

---

# TCP + TLS 1.3

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: SYN
    S-->>C: SYN-ACK
    C->>S: ACK
    C->>S: ClientHello + key share
    S-->>C: ServerHello, Cert, Finished
    C->>S: Finished + GET /
    S-->>C: 200 OK
```

**3 RTT** to the first response byte.

<!-- Say: One round trip for TCP, one for TLS 1.3, one for the request itself. TLS 1.2 needed two round trips for its handshake. -->

---

# 0-RTT: fast but replayable

- Resumed TLS 1.3 / QUIC can send data in the first flight
- An attacker can replay it
- Accept only idempotent requests (`GET`)

<!-- Say: Never accept a payment POST as zero round trip data. A replay would charge twice. -->

---

# HTTP/1.1 → HTTP/2 → HTTP/3

| | HTTP/1.1 | HTTP/2 | HTTP/3 |
|---|---|---|---|
| Transport | TCP | TCP | QUIC/UDP |
| Concurrency | 1 per connection | Multiplexed | Multiplexed |
| HOL blocking | HTTP + TCP | TCP only | Per stream |
| New conn to first byte | 3 RTT | 3 RTT | 2 RTT |

<!-- Say: HTTP/2 removes HTTP-level head-of-line blocking, but one lost TCP packet still stalls every stream. QUIC makes streams independent and merges transport and TLS setup. -->

---

# Keep-alive and connection reuse

<v-clicks>

- HTTP/1.1 connections persist by default
- Browsers open ~6 per origin
- Pools between services remove handshakes and slow start
- QUIC connection IDs survive Wi-Fi → cellular

</v-clicks>

<!-- Say: The cheapest round trip is the one you never make. Pool connections everywhere. -->

---

# Proxies and CDNs

- **Forward proxy:** acts for clients
- **Reverse proxy:** acts for servers; TLS, load balancing, caching
- **CDN:** many reverse proxies near users
  - short handshakes at the edge
  - cache hits served locally
  - misses go to origin on warm connections

<!-- Say: The CDN wins twice: handshakes run over a short path, and cache misses travel on connections that are already open. -->

---

# Worked example: Mumbai → Virginia

RTT 200 ms · DNS 70 ms · server 30 ms

| Case | Total |
|---|---|
| HTTP/2, first visit | 70 + 200 + 200 + 200 + 30 = **700 ms** |
| HTTP/3, first visit | 70 + 200 + 200 + 30 = **500 ms** |
| Warm connection | 200 + 30 = **230 ms** |

<!-- Say: QUIC saves one full round trip, about twenty-nine percent. Connection reuse saves about two thirds. -->

---

# With a CDN edge in Mumbai

Edge RTT 20 ms, cache hit 5 ms

- Hit: `70 + 20 + 20 + 20 + 5 = 135 ms`
- Miss: `135 + 200 + 30 = 365 ms`

Physics floor: `2 × 13,000 km ÷ 200,000 km/s = 130 ms` RTT.

<!-- Say: Even a cache miss is about half of the original seven hundred milliseconds, because the handshakes ran over twenty milliseconds instead of two hundred. -->

---

# Failure modes

- DNS provider outage → healthy service unreachable
- Expired certificate → every client fails at once
- CDN caches a per-user response → data leak
- Reverse proxy with too few backend connections → hidden bottleneck

<!-- Say: Each of these has caused major public outages. Monitor certificate expiry and never let a CDN cache responses that depend on cookies or authorization. -->

---

# Try it

```bash
dig +noall +answer example.com
dig +trace example.com
curl -o /dev/null -s -w 'dns=%{time_namelookup} connect=%{time_connect} tls=%{time_appconnect} ttfb=%{time_starttransfer}\n' https://example.com/
```

`connect − dns` ≈ TCP RTT · `tls − connect` ≈ TLS RTT

<!-- Say: Run this against a nearby and a distant site, and watch each phase grow by about one RTT. Lab two goes deeper. -->

---

# Recap

- Count round trips, then multiply by RTT
- DNS TTL trades lookup cost against failover speed
- TCP 1 RTT + TLS 1.3 1 RTT + request 1 RTT
- HTTP/3 over QUIC: 2 RTT, no transport HOL blocking
- Reuse connections; move edges close to users

<!-- Say: Remove round trips first, then shorten the ones that remain. -->

---

# Next: API design

[Lesson 05 →](../lessons/05-api-design.md) · [Lab 02: Tracing a web request](../labs/02-tracing-a-web-request.md)

<!-- Say: Next we build on HTTP semantics to design APIs: resources, status codes, pagination and safe retries. -->
