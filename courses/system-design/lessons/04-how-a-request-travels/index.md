---
title: "How a request travels"
slug: "04-how-a-request-travels"
number: 4
module: "foundations"
summary: "DNS, TCP, TLS, HTTP versions, CDNs and proxies: every hop between a click and a response."
objectives:
  - "Trace a request from browser to server and back"
  - "Explain where latency comes from on each hop"
  - "Choose where to terminate TLS and what a CDN edge can do"
prerequisites: ["03-back-of-the-envelope-estimation"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3"
    url: "https://www.rfc-editor.org/rfc/rfc8446"
  - title: "RFC 9000: QUIC, A UDP-Based Multiplexed and Secure Transport"
    url: "https://www.rfc-editor.org/rfc/rfc9000"
  - title: "RFC 9114: HTTP/3"
    url: "https://www.rfc-editor.org/rfc/rfc9114"
  - title: "RFC 9113: HTTP/2"
    url: "https://www.rfc-editor.org/rfc/rfc9113"
  - title: "RFC 9110: HTTP Semantics"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "RFC 9111: HTTP Caching"
    url: "https://www.rfc-editor.org/rfc/rfc9111"
  - title: "RFC 1034: Domain Names, Concepts and Facilities"
    url: "https://www.rfc-editor.org/rfc/rfc1034"
  - title: "RFC 8470: Using Early Data in HTTP"
    url: "https://www.rfc-editor.org/rfc/rfc8470"
---

## Why this matters

A team runs a product API from one region on the US east coast. The server handles a typical request in 40 ms. Local users are happy. Users in Sydney say the first screen takes almost a second.

The code is not slower in Sydney. The distance is longer. Light in optical fibre covers about 200 km per millisecond, so each 1,000 km of cable adds about 10 ms to a round trip. Sydney to the US east coast is around 16,000 km in a straight line, and cables are longer than straight lines. A **round-trip time** (RTT: a packet there and a reply back) of about 200 ms is realistic (illustrative; measure your own paths).

Now count the round trips a brand-new HTTPS request needs before the first useful byte: DNS, then one for the TCP handshake, one for the TLS 1.3 handshake, and one for the request itself. That is roughly four RTTs, about 800 ms, against 40 ms of server time. The server is 5% of the wait.

This lesson is about the other 95%: where each round trip comes from, which ones you can remove, and which design choices change the number users feel.

## Mental model

Think of a request as a parcel passing a series of checkpoints. At each checkpoint the first parcel does paperwork: look up an address, shake hands, agree on keys. Later parcels on the same route skip it. Distance sets the price of each exchange, and each piece of paperwork costs at least one trip there and back.

```mermaid
flowchart LR
    U["Browser"] --> R["DNS resolver"]
    U --> E["CDN edge"]
    E --> S["Origin shield"]
    S --> LB["Load balancer"]
    LB --> P["Reverse proxy"]
    P --> A["App server"]
    A --> D["Database"]
```

Notice that DNS comes first, separately. Every arrow to the right is a connection that is opened, reused or terminated: a cost, and also a place to cache, filter or route. The design question is not "how do I remove hops" but "where is the long hop, and how often do we pay for it".

Two rules carry the whole lesson:

1. **Cost = round trips × RTT of the hop where they happen.** Three handshakes over 10 ms are cheap. The same three over 200 ms are not.
2. **Setup is paid per connection, not per request.** Reusing a connection turns a four-RTT request into a one-RTT request.

## RTT is the unit of cost

Count round trips first, multiply by distance second. For API calls and HTML pages, round trips dominate bandwidth.

Here is a budget for one HTTPS request. "Cold" means nothing is cached or reused. "Warm" means the client already has a DNS answer and an open TLS connection.

| Hop | What happens | Cold cost | Warm cost | Design lever |
|---|---|---|---|---|
| DNS | Name resolved to an IP address | 0 to several RTTs | 0 (cached) | Sensible TTLs, anycast DNS, few hostnames |
| TCP | Three-way handshake | 1 RTT | 0 (kept alive) | Keep-alive, pools, terminate near the user |
| TLS 1.3 | Key exchange, certificate check | 1 RTT | 0, or 0-RTT on resumption | TLS 1.3, session resumption |
| HTTP | Request out, response back | 1 RTT + server time | 1 RTT + server time | Edge caching, fewer sequential calls |
| Transfer | Body delivered | Extra RTTs for large bodies | Fewer | Compression, smaller payloads, warm connections |

The transfer row needs a note. A new TCP connection starts slowly. It sends a small initial window (commonly 10 segments, about 14 KB) and grows it each successful round trip. A 200 KB response on a fresh connection can need several extra RTTs. A connection already in use has a large window. That is another reason warm connections matter.

> [!NOTE]
> The client may send its HTTP request together with the final ACK of the TCP handshake. So TCP costs one RTT before data, not one and a half.

### DNS: usually cheap, sometimes not

The browser asks a recursive resolver (run by the ISP, the company network or a public DNS service) for the address. If the resolver has a cached answer, the cost is one short RTT to the resolver. If not, the resolver walks the hierarchy: root, top-level domain, then the domain's authoritative servers. Answers are cached for the **TTL** (time to live) the authoritative server sets ([RFC 1034](https://www.rfc-editor.org/rfc/rfc1034)).

DNS is also a routing tool. Global services answer the same name differently depending on where the resolver is, or announce one **anycast** address from many sites so the network delivers packets to the nearest. That is how the edge gets close to users without users doing anything.

The design trade-off is the TTL. A short TTL (30 to 60 s) lets you move traffic quickly, but costs more lookups. A long TTL is cheap but slow to change. Some clients cache longer than the TTL, so never build a failover plan that needs DNS to change within seconds.

## Connection setup and HTTP versions

### TLS 1.3, resumption and 0-RTT

TLS 1.2 needed two round trips for a full handshake. TLS 1.3 ([RFC 8446](https://www.rfc-editor.org/rfc/rfc8446)) needs one: the client sends its key share in the first message, so the server can answer with its key share, certificate and encrypted data straight away.

A returning client can resume with a pre-shared key from an earlier session. It may then send **0-RTT early data**: the HTTP request travels in the first flight, saving a full RTT.

The catch: early data can be **replayed**. An attacker who records the first flight can send it again, and RFC 8446 leaves replay protection to the application. Accept early data only for requests that are safe to repeat, such as GETs for public content. HTTP defines `425 Too Early` ([RFC 8470](https://www.rfc-editor.org/rfc/rfc8470)) so a server can ask the client to retry after the handshake. Never let a payment or any other non-idempotent write ride in 0-RTT.

### HTTP/1.1, HTTP/2 and HTTP/3

All three versions share the same semantics (methods, status codes, headers) from [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110). They differ in how requests share a connection.

- **HTTP/1.1** keeps connections alive by default but carries one request at a time per connection. Browsers open several connections per host (commonly six), each paying its own handshakes.
- **HTTP/2** ([RFC 9113](https://www.rfc-editor.org/rfc/rfc9113)) multiplexes many streams over one TCP connection. Its weakness is **TCP head-of-line blocking**: TCP delivers bytes strictly in order, so one lost packet stalls every stream until it is retransmitted.
- **HTTP/3** ([RFC 9114](https://www.rfc-editor.org/rfc/rfc9114)) runs over **QUIC** ([RFC 9000](https://www.rfc-editor.org/rfc/rfc9000)), a transport on top of UDP. QUIC handles loss per stream, so a lost packet stalls only its own stream. It merges the transport and TLS 1.3 handshakes into one round trip, supports 0-RTT with the same replay caveat, and identifies connections by an ID rather than by IP address, so a phone moving from Wi-Fi to cellular keeps its connection.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: TCP plus TLS 1.3, new connection
    C->>S: TCP SYN
    S->>C: SYN-ACK
    C->>S: ACK and TLS ClientHello
    S->>C: ServerHello, certificate, Finished
    C->>S: Finished and HTTP request
    S->>C: HTTP response
    Note over C,S: QUIC with HTTP/3, new connection
    C->>S: QUIC Initial with TLS ClientHello
    S->>C: Handshake reply with certificate
    C->>S: Handshake done and HTTP request
    S->>C: HTTP response
```

Read the diagram as a count. Over TCP the response arrives after three round trips. Over QUIC it arrives after two.

| Version | Transport | Parallel requests | Effect of one lost packet | RTTs to first byte, new connection |
|---|---|---|---|---|
| HTTP/1.1 | TCP | One per connection | Stalls that connection | 3 |
| HTTP/2 | TCP | Many streams | Stalls all streams | 3 |
| HTTP/3 | QUIC over UDP | Many streams | Stalls one stream | 2 |

HTTP/3 has costs. Some networks block UDP, so clients need a TCP fallback. Servers advertise HTTP/3 with an `Alt-Svc` header or a DNS HTTPS record, so first visits often use HTTP/2. QUIC also tends to use more CPU per byte than kernel TCP. A sound default: speak HTTP/3 to users at the edge, and HTTP/1.1 or HTTP/2 on short, clean links inside your network.

### Keep-alive and connection pools

Setup is expensive and reuse is cheap. So:

- Clients keep connections open and send many requests over them.
- Every proxy, load balancer and service client holds a **connection pool** to its next hop. A request from edge to origin then rides a warm connection and pays the long RTT once, not three or four times.
- Idle timeouts must line up. If a load balancer drops idle connections after 60 s but the proxy in front keeps them for 120 s, the proxy will sometimes send on a dead connection and get a reset. Make each upstream's idle timeout longer than the one of the component in front of it.

## Where to terminate TLS

Terminating TLS means decrypting it. Whoever terminates sees plaintext, holds a certificate key, and opens a new connection to the next hop. This is an architectural decision, not a config detail.

```mermaid
flowchart LR
    U["User"] -->|"TLS"| E["CDN edge"]
    E -->|"TLS, re-encrypted"| LB["Load balancer"]
    LB -->|"mTLS or plain HTTP"| A["App servers"]
```

The diagram shows the common public shape: terminate near the user, re-encrypt to origin, decide separately about the inside.

| Where | Gains | Costs |
|---|---|---|
| CDN edge | Handshake over a short RTT; edge can cache, filter and absorb attacks | A third party holds your certificate and sees plaintext |
| Your load balancer | Keys stay in your infrastructure; one place to manage certificates | Handshakes over the long user RTT unless a CDN is in front |
| Re-encrypt to origin | Edge visibility and no plaintext on networks you do not control | Extra CPU; certificates at two layers |
| End to end or mTLS | Strong service identity; plaintext only inside the app | Certificate issuance and rotation per service; middle layers cannot inspect |

Re-encrypting costs CPU, not round trips, thanks to warm pools. **Mutual TLS** (mTLS) means both sides present certificates, which lets services authenticate each other in a zero-trust network. If a load balancer passes TLS through without decrypting, it can route only on addresses and the TLS server name, not on paths or headers.

A good default: TLS 1.3 from user to edge, TLS from edge to origin, and mTLS between internal services if your platform makes certificates cheap. Write the choice down. "Who can see plaintext?" will come up in every security review.

## What a CDN edge does

A **CDN** (content delivery network) is a fleet of reverse proxies in many locations. The nearby edge answers from cache or fetches from your origin.

### Cache keys, freshness and revalidation

The edge stores responses under a **cache key**, by default the scheme, host, path and query string. Same key, same cached copy. The `Vary` response header adds request headers to the key, for example `Vary: Accept-Encoding`. A key with too much in it (tracking parameters, the whole `Cookie` header) makes almost every request a miss. A key with too little can serve one user's content to another.

Freshness comes from `Cache-Control` ([RFC 9111](https://www.rfc-editor.org/rfc/rfc9111)):

- `max-age=N`: fresh for N seconds. `s-maxage=N` overrides it for shared caches such as CDNs.
- `no-store`: never store. `private`: only the user's own browser may store it.
- `no-cache`: may store, but must revalidate before each use.
- `stale-while-revalidate=N`: serve a stale copy for up to N seconds while refreshing in the background (RFC 5861).

When a copy goes stale, the edge sends a **conditional request** with `If-None-Match` (carrying the `ETag`). If nothing changed, the origin replies `304 Not Modified` with no body, and the copy is fresh again.

```anim
{
  "type": "sequence",
  "title": "The edge revalidates a stale copy",
  "participants": ["Browser", "CDN edge", "Origin"],
  "messages": [
    { "from": "Browser", "to": "CDN edge", "label": "GET /products/42", "caption": "The browser asks the nearby edge for the page." },
    { "from": "CDN edge", "to": "CDN edge", "label": "copy found, max-age passed", "caption": "The edge has the key, but the copy is stale." },
    { "from": "CDN edge", "to": "Origin", "label": "GET, If-None-Match: \"v7\"", "caption": "It asks the origin whether version v7 is still current." },
    { "from": "Origin", "to": "CDN edge", "label": "304 Not Modified", "caption": "Nothing changed, so the origin sends no body." },
    { "from": "CDN edge", "to": "Browser", "label": "200 OK from cache", "caption": "The edge marks its copy fresh and serves it." }
  ]
}
```

Notice that the long hop still costs a round trip, but it carries headers only, not the page body.

```mermaid
flowchart TD
    Q["Request reaches edge"] --> K{"Key in cache?"}
    K -->|"No"| M["Miss: fetch from shield or origin"]
    K -->|"Yes"| F{"Still fresh?"}
    F -->|"Yes"| H["Hit: serve from edge"]
    F -->|"No"| V["Revalidate with ETag"]
    V -->|"304"| H
    V -->|"200"| N["Store new copy and serve"]
    M --> N
```

The diagram shows three outcomes to budget for. A hit costs one short RTT. A revalidation costs an origin round trip but almost no bytes. A miss costs a full origin fetch.

### Origin shield and request collapsing

A CDN may have hundreds of locations. If each misses independently, one popular object expiring can trigger hundreds of origin fetches at once. An **origin shield** is a mid-tier cache between edges and origin: edges miss to the shield, and only the shield goes to the origin. Many CDNs also **collapse** concurrent misses for one key into a single origin request. Together they turn a stampede after a deploy or purge into a trickle.

### Beyond caching

Even for uncacheable responses, such as a logged-in API call, the edge helps. It completes TCP and TLS over a short RTT and forwards over a warm connection. It translates protocols (HTTP/3 outside, HTTP/2 inside). It absorbs DDoS traffic, runs firewall rules and rate limits. It can also redirect, steer traffic between regions, and run small functions.

Behind the edge sit a load balancer and often a reverse proxy (lesson 12 covers them). Each layer pools connections, needs aligned timeouts, and adds a few milliseconds.

## Worked example

A user in Sydney opens a product page. The HTML is the same for all logged-out users for 60 seconds. The origin is on the US east coast. All numbers are illustrative:

- User to origin RTT: 200 ms. User to Sydney edge RTT: 10 ms. Edge to origin RTT: 190 ms.
- DNS: 60 ms with a cold resolver, 10 ms when the resolver has the answer.
- Origin processing: 40 ms. TLS 1.3 over TCP. Response fits in the initial window.

**Step 1: no CDN, first visit.**

| Step | Cost |
|---|---|
| DNS, cold resolver | 60 ms |
| TCP handshake, 1 RTT | 200 ms |
| TLS 1.3 handshake, 1 RTT | 200 ms |
| Request and response, 1 RTT | 200 ms |
| Origin processing | 40 ms |
| **Time to first byte** | **700 ms** |

**Step 2: no CDN, next request on the same connection.** No DNS, TCP or TLS: 200 + 40 = **240 ms**. Reuse saved 460 ms, but every request still crosses the Pacific.

**Step 3: CDN, cache hit.** DNS 10 ms, TCP 10 ms, TLS 10 ms, request 10 ms: **40 ms**.

```anim
{
  "type": "terminal",
  "title": "Timing the cold request from Sydney",
  "frames": [
    { "lines": ["$ curl -so /dev/null -w @fmt.txt https://origin.example.com/products/42", "dns      0.060000", "connect  0.260000", "tls      0.460000", "ttfb     0.700000"], "caption": "Straight to the origin: each handshake adds 200 ms, first byte at 700 ms (illustrative)." },
    { "lines": ["$ curl -so /dev/null -w @fmt.txt https://origin.example.com/products/42", "dns      0.060000", "connect  0.260000", "tls      0.460000", "ttfb     0.700000", "$ curl -so /dev/null -w @fmt.txt https://www.example.com/products/42", "dns      0.010000", "connect  0.020000", "tls      0.030000", "ttfb     0.040000"], "caption": "Through the Sydney edge on a cache hit, each step costs 10 ms: 40 ms total." }
  ]
}
```

Notice that curl's timings are cumulative, so subtract neighbours to see each step: 200 ms per round trip to the origin, 10 ms to the edge.

**Step 4: CDN, cache miss.** The user side is still 40 ms. The edge has a warm pool to the origin, so it pays no handshakes: 190 + 40 = 230 ms. Total **270 ms**, well under 700 ms, because the three setup round trips happened over 10 ms instead of 200 ms.

**Step 5: expected value.** With a 90% hit ratio (illustrative), expected first-visit time is 0.9 × 40 + 0.1 × 270 = 36 + 27 = **63 ms**.

```anim
{
  "type": "bars",
  "title": "Time to first byte for the Sydney user",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "No CDN, cold", "value": 700 }], "caption": "A first visit straight to the origin takes 700 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "No CDN, warm", "value": 240 }], "highlight": ["No CDN, warm"], "caption": "Reusing the connection drops it to 240 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "No CDN, warm", "value": 240 }, { "label": "CDN hit", "value": 40 }], "highlight": ["CDN hit"], "caption": "A cache hit at the Sydney edge takes 40 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "No CDN, warm", "value": 240 }, { "label": "CDN hit", "value": 40 }, { "label": "CDN miss", "value": 270 }], "highlight": ["CDN miss"], "caption": "A miss costs 270 ms, because handshakes still happen over 10 ms." },
    { "bars": [{ "label": "No CDN, cold", "value": 700 }, { "label": "No CDN, warm", "value": 240 }, { "label": "CDN hit", "value": 40 }, { "label": "CDN miss", "value": 270 }, { "label": "Expected, 90% hit", "value": 63 }], "highlight": ["Expected, 90% hit"], "caption": "At a 90% hit ratio the expected first visit is 63 ms." }
  ]
}
```

Notice that even a CDN miss beats the cold direct request by 430 ms, purely because the handshakes moved to a short hop.

**Step 6: the uncacheable API call.** It behaves like step 4: about 270 ms on a new connection and 200 ms (10 + 190) on a warm one. The CDN still saves about 430 ms on a first request, purely by moving handshakes. Going lower means moving data or compute closer, such as a read replica in the region. That is the multi-region question of lesson 26.

The takeaway: for dynamic traffic, the CDN's biggest win is not caching. It is making the expensive round trips happen over a short distance.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| CDN in front | Short handshakes, caching, DDoS absorption | Third party sees plaintext; cache-key bugs can leak data | Users far from your region, or meaningful static content |
| TLS only at your load balancer | Keys stay in-house; simple | Long-RTT handshakes; no edge protection | Regional users, strict key-custody rules |
| mTLS to services | Strong identity; no plaintext in transit | Certificate management; less inspection | Zero-trust networks, regulated data |
| HTTP/3 at the edge | One fewer RTT; better on lossy mobile links; connection migration | UDP sometimes blocked; more CPU; needs fallback | Mobile-heavy or high-loss audiences |
| 0-RTT resumption | One fewer RTT on repeat visits | Replayable early data | Safe, idempotent requests only |
| Short DNS TTL | Faster traffic moves | More lookups; not always honoured | DNS-based regional steering |

Failure modes to plan for:

- **Cache leakage.** A personalised response cached under a shared key reaches other users. Mark it `private` or `no-store` and keep the key explicit.
- **Thundering herd on expiry or purge.** Edges miss together and flood the origin. Use a shield, collapsing and `stale-while-revalidate`.
- **Idle-timeout mismatch.** Proxies reuse connections the next hop already closed, causing sporadic `502` errors at low traffic. Align timeouts and retry idempotent requests once.
- **Stale DNS in failover.** Traffic keeps reaching a dead region for minutes. Fail over with anycast or load balancers, not DNS alone.

## Common mistakes

- **Blaming the server for network latency:** profiling code when most of the time is handshakes over a long RTT. Measure DNS, connect, TLS and time to first byte separately first.
- **Ignoring connection reuse:** a new HTTP client per request pays TCP and TLS every time. Use a shared client with a pool.
- **Caching with the wrong key:** session cookies in the key kill the hit ratio, and leaving out something that changes the response leaks data. Define the key deliberately and test it.
- **Sending writes in 0-RTT:** early data can be replayed, so a payment could run twice. Allow 0-RTT only for safe methods.
- **Assuming HTTP/3 everywhere:** UDP is sometimes blocked and first visits often use TCP. Keep a solid HTTP/2 path.
- **Counting on DNS for instant failover:** resolvers and clients cache answers. Fail over at a layer you control.

## In an interview

This shows up as "what happens when you type a URL and press enter", or mid-design as "why is this slow for users in another continent". A strong answer:

- Walks the path in order: DNS, TCP, TLS, HTTP, edge, load balancer, app, data store.
- Counts round trips and multiplies by RTT instead of reciting protocol details.
- Separates first-request cost from steady state, and names connection reuse.
- Says what the CDN does for both cacheable and uncacheable traffic, and where TLS terminates.

Likely follow-ups:

- **"How do you make this faster for users in Asia?"** Put an edge near them, cache what you can, keep warm connections to origin. If dynamic latency is still too high, move data closer.
- **"Why not HTTP/3 internally too?"** Internal links are short and rarely lossy, so QUIC gains little while CPU and tooling costs remain.
- **"Is 0-RTT safe?"** Only for requests that are safe to replay. Anything that changes state must wait for the full handshake.

## Practice

1. A mobile app in Mumbai calls an API in Frankfurt. RTT is 120 ms. Each screen makes three sequential calls, and the app opens a new HTTPS connection (TCP plus TLS 1.3) for each. Server time is 20 ms per call. Ignore DNS. How long does a screen take, and how long with one reused connection?

> [!TIP]
> **Answer:** A call on a new connection costs 3 RTTs × 120 ms + 20 ms = 380 ms, so three calls take 1,140 ms. With one reused connection: 380 ms for the first call, then 120 + 20 = 140 ms each for the other two, total 660 ms. Merging the three calls into one request gives 380 ms cold or 140 ms warm.

2. Product page HTML is identical for all logged-out users, yet the CDN hit ratio is 3%. The response has `Cache-Control: public, max-age=300`, and the cache key includes the full query string. What is the likely cause, and what do you change?

> [!TIP]
> **Answer:** Inbound links carry unique tracking parameters, so nearly every URL is a distinct cache key. Configure the CDN to drop parameters that do not change the response and keep only those that do, such as product ID or language.

## Recap

- RTT is the unit of network cost: count round trips, then multiply by the RTT of the hop where they happen.
- A new HTTPS request over TCP and TLS 1.3 needs about three RTTs plus DNS. HTTP/3 over QUIC needs about two.
- Connection reuse removes setup cost, so keep-alive and pools belong at every hop.
- 0-RTT saves a round trip on resumption, but early data is replayable and must be limited to safe requests.
- HTTP/2 multiplexes over one TCP connection but suffers head-of-line blocking on loss. HTTP/3 removes it at the transport layer.
- Terminate TLS near the user, re-encrypt to origin, and decide explicitly who sees plaintext.
- A CDN caches by key and `Cache-Control`, revalidates with `ETag`, protects the origin with a shield, and speeds up even uncacheable traffic by moving handshakes to a short hop.

## Further reading

- [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446): the handshake, resumption, and the replay properties of 0-RTT data (section 8).
- [RFC 9000: QUIC](https://www.rfc-editor.org/rfc/rfc9000): streams, connection IDs and migration, and why loss on one stream does not block others.
- [RFC 9114: HTTP/3](https://www.rfc-editor.org/rfc/rfc9114): how HTTP maps onto QUIC and how clients discover HTTP/3 support.
- [RFC 9113: HTTP/2](https://www.rfc-editor.org/rfc/rfc9113): multiplexing and flow control over one TCP connection.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111): the rules for freshness, `Cache-Control` and validation that every CDN builds on.
- [RFC 1034: Domain Names, Concepts and Facilities](https://www.rfc-editor.org/rfc/rfc1034): the original model of resolvers, authoritative servers and TTL caching.
