---
title: "How a request travels"
subtitle: "Every hop between a click and a response"
---

<!-- layout: title -->
# How a request travels
DNS, TCP, TLS, HTTP versions, CDNs and proxies, priced in round trips

???
In this lesson we follow one request from a browser to a server and back. We will not memorise packet headers. Instead we will count round trips, because that is what users actually feel, and we will see which design choices remove them.

---

<!-- layout: numbers -->
# Why is Sydney slow?
- **40 ms** server time per request
- **200 ms** round trip from Sydney to the US east coast (illustrative)
- **4 RTTs** before the first byte on a new HTTPS request
- **~800 ms** total, of which the server is about 5%

???
Here is the problem. The server takes forty milliseconds, but a user in Sydney waits close to a second on a first visit. The code is the same everywhere. What differs is distance, multiplied by the number of round trips a new connection needs.

---

<!-- layout: diagram -->
# The path of a request
```mermaid
flowchart LR
    U["Browser"] --> R["DNS resolver"]
    U --> E["CDN edge"]
    E --> LB["Load balancer"]
    LB --> P["Reverse proxy"]
    P --> A["App server"]
    A --> D["Database"]
```
Every arrow is a connection that is opened, reused or terminated.

???
This is the whole journey. DNS happens first and separately. After that, each arrow is a connection. Each one costs something, and each one is also a place where we can cache, filter or route traffic.

---

<!-- layout: statement -->
# Cost equals round trips times RTT of the hop
Three handshakes over 10 ms are cheap. Over 200 ms they are not.

???
This is the one formula to keep. Count how many round trips happen, then multiply by the round-trip time of the hop where they happen. Most latency wins come from reducing one factor or the other.

---

<!-- layout: bullets -->
# The cold-request budget
- **DNS:** zero to several RTTs, usually cached
- **TCP handshake:** 1 RTT
- **TLS 1.3 handshake:** 1 RTT
- **HTTP request and response:** 1 RTT plus server time
- **Large bodies:** extra RTTs while the congestion window grows

???
Here is the budget for a brand-new HTTPS request. DNS is often free because answers are cached. TCP and TLS 1.3 cost one round trip each. The request itself costs one more. A new connection also starts with a small sending window, so big responses need extra trips.

---

<!-- layout: statement -->
# Setup is paid per connection, not per request
Keep-alive and connection pools turn a three-RTT request into a one-RTT request.

???
The handshakes only happen when a connection is new. Reuse the connection and every later request costs a single round trip plus server time. That is why keep-alive and connection pools belong at every hop.

---

<!-- layout: compare -->
# TLS 1.3: full handshake versus 0-RTT
## Full handshake
- One round trip, down from two in TLS 1.2
- Client sends its key share up front
- Safe for every request
## 0-RTT resumption
- Request rides in the very first flight
- Saves a full round trip on repeat visits
- Early data can be **replayed**
- Allow only safe, idempotent requests

???
TLS 1.3 brought the handshake down to one round trip. Returning clients can go further and send data with zero round trips. The catch is that an attacker can replay that early data, so it must only carry requests that are safe to repeat, never payments or other writes.

---

<!-- layout: bullets -->
# Three versions of HTTP
- **HTTP/1.1:** one request at a time per connection
- **HTTP/2:** many streams over one TCP connection
- **HTTP/2 weakness:** one lost packet stalls every stream
- **HTTP/3:** runs on QUIC over UDP, loss stalls one stream
- **QUIC:** transport and TLS handshake combined, connection migration

???
All three versions share the same semantics: methods, status codes and headers. What changes is how requests share a connection. HTTP/2 multiplexes, but TCP's strict ordering means one lost packet blocks everything. HTTP/3 on QUIC handles loss per stream and saves a round trip on setup.

---

<!-- layout: numbers -->
# Round trips to first byte, new connection
- **3 RTTs** HTTP/1.1 or HTTP/2 over TCP with TLS 1.3
- **2 RTTs** HTTP/3 over QUIC
- **1 RTT** QUIC with 0-RTT resumption

???
Put simply, a new connection over TCP and TLS 1.3 needs three round trips before the response arrives. QUIC needs two. With resumption and early data, QUIC can get the response back in one. Remember that UDP is sometimes blocked, so a TCP fallback must always work.

---

<!-- layout: diagram -->
# Where TLS terminates
```mermaid
flowchart LR
    U["User"] -->|"TLS"| E["CDN edge"]
    E -->|"TLS, re-encrypted"| LB["Load balancer"]
    LB -->|"mTLS or plain HTTP"| A["App servers"]
```
Whoever terminates TLS sees plaintext and holds a key.

???
Terminating TLS means decrypting it. The common shape is to terminate at the edge near the user, re-encrypt across the internet to your load balancer, and then choose mutual TLS or plain HTTP inside. Each choice decides who can read your traffic.

---

<!-- layout: compare -->
# Edge termination versus in-house termination
## At the CDN edge
- Handshakes over a short RTT
- Edge can cache, filter and absorb attacks
- A third party sees plaintext
## At your load balancer
- Keys stay in your infrastructure
- One place to manage certificates
- Handshakes cross the long user RTT

???
Terminating at the edge is fast and lets the edge do useful work, but it means trusting a provider with plaintext. Terminating at your own load balancer keeps keys in-house, but every new user pays the long round trips. Many teams do both: edge first, then re-encrypt to origin.

---

<!-- layout: bullets -->
# How a CDN decides what to cache
- **Cache key:** scheme, host, path, query, plus `Vary` headers
- **`max-age` / `s-maxage`:** how long a copy stays fresh
- **`private` / `no-store`:** keep it out of shared caches
- **`ETag` + `304`:** revalidate without resending the body
- **`stale-while-revalidate`:** serve stale while refreshing

???
A CDN stores responses under a cache key. Cache-Control headers decide how long they stay fresh and whether shared caches may keep them at all. When a copy goes stale, the edge asks the origin if it changed, and a three-oh-four reply avoids resending the body.

---

<!-- layout: anim -->
# Revalidation: a round trip without a body
```anim
{
  "type": "sequence",
  "title": "The edge revalidates a stale copy",
  "participants": ["Browser", "CDN edge", "Origin"],
  "messages": [
    { "from": "Browser", "to": "CDN edge", "label": "GET /products/42", "caption": "The browser asks the edge." },
    { "from": "CDN edge", "to": "Origin", "label": "If-None-Match: \"v7\"", "caption": "The edge's copy is stale, so it asks if v7 is current." },
    { "from": "Origin", "to": "CDN edge", "label": "304 Not Modified", "caption": "Nothing changed: no body is sent." },
    { "from": "CDN edge", "to": "Browser", "label": "200 OK from cache", "caption": "The edge serves its refreshed copy." }
  ]
}
```
Stale does not mean refetch the whole response.

???
When a cached copy passes its max-age, the edge does not throw it away. It sends a conditional request carrying the ETag, here version seven. If the origin still has version seven it answers three hundred four Not Modified with no body. The edge marks its copy fresh and serves it, paying one long round trip but almost no bytes.

---

<!-- layout: bullets -->
# What an edge does beyond caching
- Fast handshakes close to the user
- Warm, pooled connections back to origin
- HTTP/3 outside, HTTP/2 or 1.1 inside
- DDoS absorption, firewall rules, rate limits
- Origin shield collapses misses into one fetch

???
Even when nothing can be cached, the edge earns its place. It makes handshakes cheap and forwards over connections that are already warm. It also shields the origin from attacks and from stampedes of cache misses after a deploy or purge.

---

<!-- layout: numbers -->
# Worked example: Sydney to US east coast
- **700 ms** no CDN, first visit
- **40 ms** CDN cache hit
- **270 ms** CDN cache miss, warm edge-to-origin pool
- **63 ms** expected with a 90% hit ratio (illustrative)

???
With no CDN, a first visit costs DNS plus three long round trips plus server time: seven hundred milliseconds. A cache hit at a Sydney edge costs forty. Even a miss is only two hundred and seventy, because the handshakes happen over ten milliseconds and the edge reuses its connection to the origin.

---

<!-- layout: anim -->
# Worked example: where the time goes
```anim
{
  "type": "bars",
  "title": "Time to first byte from Sydney",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "No CDN, cold", "value": 700 }], "caption": "Direct to the origin, first visit: 700 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "CDN miss", "value": 270 }], "highlight": ["CDN miss"], "caption": "Through the edge, even a miss takes 270 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "CDN miss", "value": 270 }, { "label": "CDN hit", "value": 40 }], "highlight": ["CDN hit"], "caption": "A hit takes 40 ms." }
  ]
}
```
The miss is fast because the handshakes moved to a 10 ms hop.

???
Going straight to the US east coast, a first visit pays DNS plus three round trips of two hundred milliseconds: seven hundred in total. Through the Sydney edge, the handshakes cost ten milliseconds each, and the edge reuses a warm connection to the origin, so even a miss is two hundred seventy. A cache hit is forty. With a ninety percent hit ratio, the expected first visit is about sixty-three milliseconds.

---

<!-- layout: statement -->
# For dynamic traffic, the CDN's biggest win is moving handshakes
To go lower still, move the data or compute closer to users.

???
The uncacheable API call still saves hundreds of milliseconds through the edge, just by shortening the hop where setup happens. If that is not enough, the next step is putting data closer, which is the multi-region topic later in the course.

---

<!-- layout: bullets -->
# Failure modes to plan for
- **Cache leakage:** personalised response stored under a shared key
- **Thundering herd:** many edges miss after expiry or purge
- **Idle-timeout mismatch:** sporadic `502` errors on reused connections
- **Stale DNS:** traffic keeps reaching a dead region

???
These are the ways this layer breaks in practice. Mark personal responses private. Protect the origin with a shield and request collapsing. Make each upstream idle timeout longer than the one in front of it. And do not rely on DNS alone for fast failover.

---

<!-- layout: quiz -->
# A payment request arrives as TLS 1.3 early data. What should the server do?
- Process it, since it is encrypted
- Reply 425 Too Early so it retries after the handshake (correct)
- Process it twice to confirm it
- Downgrade the connection to TLS 1.2

???
Encryption does not stop replay. Early data can be recorded and sent again, so a state-changing request like a payment must wait until the full handshake completes. The 425 Too Early status exists exactly for this.

---

<!-- layout: recap -->
# Recap
- Count round trips, then multiply by the RTT of the hop
- New HTTPS over TCP: about 3 RTTs; HTTP/3: about 2
- Reuse connections at every hop
- 0-RTT only for safe, idempotent requests
- Terminate TLS near users and re-encrypt to origin
- CDNs cache by key and speed up uncacheable traffic too

???
To sum up: latency is mostly round trips times distance. Reuse connections everywhere, be careful with early data, and decide deliberately where TLS ends. A CDN helps both cached and uncached traffic. Next, we design the API that rides on top of all this.
