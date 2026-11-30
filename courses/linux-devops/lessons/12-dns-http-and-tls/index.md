---
title: "DNS, HTTP and TLS"
slug: "12-dns-http-and-tls"
number: 12
module: "servers"
summary: "DNS records and resolution, HTTP/1.1 and HTTP/2 requests, the TLS 1.3 handshake, and automated certificates with ACME."
objectives:
  - "Query DNS records and explain resolution"
  - "Read HTTP requests and responses with curl"
  - "Get and renew TLS certificates automatically"
prerequisites: ["10-linux-networking"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "RFC 1034: Domain Names, Concepts and Facilities"
    url: "https://www.rfc-editor.org/rfc/rfc1034"
  - title: "RFC 1035: Domain Names, Implementation and Specification"
    url: "https://www.rfc-editor.org/rfc/rfc1035"
  - title: "RFC 9110: HTTP Semantics"
    url: "https://www.rfc-editor.org/rfc/rfc9110"
  - title: "RFC 9112: HTTP/1.1"
    url: "https://www.rfc-editor.org/rfc/rfc9112"
  - title: "RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3"
    url: "https://www.rfc-editor.org/rfc/rfc8446"
  - title: "Let's Encrypt documentation"
    url: "https://letsencrypt.org/docs/"
---

## Why this matters

You move a site to a new server. You update the DNS `A` record from the old IP to the new one and switch the old server off. For the next day, some users get connection errors. Nothing is broken on the new server. The old record had a TTL of 86,400 seconds, so resolvers that cached it just before your change are allowed to keep handing out the old address for 24 hours.

A month later the site shows a full-page browser warning. The certificate expired. Someone installed it by hand, it was valid for 90 days, and nobody renewed it.

Both outages come from not knowing how the plumbing under a URL works. To open `https://shop.example.com/cart`, a browser has to find an IP address (DNS), set up an encrypted, authenticated channel (TLS), and then send a request and read a response (HTTP). Each layer has its own caches, timers and failure modes. This lesson gives you enough of each to debug them with `dig` and `curl`, and to automate certificates so they never expire by surprise.

## Mental model

Think of opening a URL as three questions asked in order. **Where is it?** DNS turns a name into an address. **Is it really them, and can we talk privately?** TLS proves the server owns the name and sets up encryption keys. **What do you want?** HTTP carries the request and the response inside that encrypted channel.

```mermaid
flowchart LR
    U["https://shop.example.com/cart"] --> D["DNS: name to IP"]
    D --> T["TCP: connect to IP port 443"]
    T --> S["TLS: verify name, agree keys"]
    S --> H["HTTP: GET /cart"]
    H --> R["Response 200 + HTML"]
```

Notice that each step depends on the one before it, and each can fail on its own. A wrong IP fails at DNS or TCP. A name missing from the certificate fails at TLS. A missing route in the app fails at HTTP with a status code. When you debug, find the first step that fails.

## DNS: names to addresses

### Records

DNS is a distributed database of **resource records**. Each record has a name, a type, a TTL in seconds and data. RFC 1034 describes the concepts and RFC 1035 the wire format. The types you will meet most:

| Type | Holds | Example data |
|---|---|---|
| `A` | IPv4 address | `203.0.113.10` |
| `AAAA` | IPv6 address | `2001:db8::10` |
| `CNAME` | Alias to another name | `shop.example.net.` |
| `MX` | Mail server, with priority | `10 mail.example.com.` |
| `TXT` | Free text, used for verification and email policy | `"v=spf1 -all"` |
| `NS` | Name servers for a zone | `ns1.example-dns.net.` |
| `SOA` | Zone metadata: serial, refresh timers, negative TTL | `ns1... hostmaster... 2026113001 ...` |
| `CAA` | Which certificate authorities may issue for the name | `0 issue "letsencrypt.org"` |

One rule from RFC 1034 bites often: a name that has a `CNAME` cannot have any other record. That is why you cannot put a `CNAME` on the zone apex, `example.com` itself, which must carry `SOA` and `NS` records. Many DNS providers offer a non-standard "alias" or "flattening" feature to work around it.

### Resolution

Your machine does not walk the DNS tree itself. It asks a **recursive resolver**, often run by your ISP, your cloud provider or a public service. The resolver does the walking and caches every answer for its TTL.

```mermaid
flowchart LR
    C[Your machine] -->|"1. shop.example.com?"| R[Recursive resolver]
    R -->|"2. ask"| Root[Root servers]
    R -->|"3. ask"| TLD[".com servers"]
    R -->|"4. ask"| A["example.com authoritative"]
    A -->|"5. A 203.0.113.10, TTL 300"| R
    R -->|"6. answer, cached 300 s"| C
```

Notice that the root and `.com` servers do not know the answer. They return **referrals**: the `NS` records of the next zone down. Only the **authoritative** servers for `example.com` hold the record. Once cached, the next lookup for that name skips steps 2 to 5 entirely until the TTL runs out. Failed lookups are cached too, for a time set by the zone's `SOA` record.

That caching is why TTL planning matters. Lower the TTL **before** a migration: if it is 86,400 seconds today, set it to 300 at least a day ahead, so every cache has picked up the short TTL by the time you change the address.

### Querying with dig

`dig` asks a resolver directly and shows what came back. A few forms cover most debugging:

```bash
dig shop.example.com A +short            # just the answer
dig @1.1.1.1 shop.example.com AAAA       # ask a specific resolver
dig example.com NS +short                # who is authoritative
dig shop.example.com +trace              # walk from the root yourself
```

```anim
{
  "type": "terminal",
  "title": "Check a record before and after a change",
  "frames": [
    { "lines": ["$ dig shop.example.com A +short", "198.51.100.7"], "caption": "The local resolver still returns the old address." },
    { "lines": ["$ dig shop.example.com A +short", "198.51.100.7", "$ dig @ns1.example-dns.net shop.example.com A +short", "203.0.113.10"], "caption": "The authoritative server already has the new address." },
    { "lines": ["$ dig shop.example.com A +short", "198.51.100.7", "$ dig @ns1.example-dns.net shop.example.com A +short", "203.0.113.10", "$ dig shop.example.com A | grep -A1 'ANSWER SECTION'", ";; ANSWER SECTION:", "shop.example.com. 212 IN A 198.51.100.7"], "caption": "The cached answer has 212 seconds of TTL left (output simplified)." }
  ]
}
```

Notice the method: compare what the authoritative server says with what your resolver says. If they differ, you are waiting on a cache, and the TTL column tells you how long.

## HTTP: requests and responses

### The message

HTTP is a request and response protocol. RFC 9110 defines its meaning: methods, status codes and headers. RFC 9112 defines how HTTP/1.1 writes those messages as text on a connection. A request is a method, a path, headers and an optional body:

```http
GET /cart HTTP/1.1
Host: shop.example.com
Accept: text/html
User-Agent: curl/8.5.0
```

The `Host` header is required in HTTP/1.1. It is how one server on one IP address hosts many sites: it reads `Host` and picks the right one. The response is a status line, headers and a body:

```http
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Content-Length: 5120
Cache-Control: no-store
```

Status codes are grouped by their first digit. `2xx` means success. `3xx` means go elsewhere, for example `301` with a `Location` header. `4xx` means the client asked for something wrong, like `404 Not Found` or `403 Forbidden`. `5xx` means the server failed, like `502 Bad Gateway` from a proxy whose backend is down.

`curl` lets you see all of this. `curl -I https://shop.example.com` sends a `HEAD` request and prints the response headers. `curl -v` also prints the request it sent and the TLS details. `curl --resolve shop.example.com:443:203.0.113.10 https://shop.example.com/` sends the request to a chosen IP while keeping the real name for `Host` and TLS, which is how you test a new server before switching DNS.

### HTTP/1.1 and HTTP/2

HTTP/1.1 sends one request at a time on a connection and waits for the response. Persistent connections let the next request reuse the same TCP connection, but a slow response still blocks the ones behind it. Browsers work around this by opening several connections per site.

HTTP/2, defined in RFC 9113, keeps the same methods, headers and status codes but changes the wire format. Messages are split into binary **frames**, and many **streams** share one TCP connection, so a slow response no longer blocks the others at the HTTP level. Headers are compressed with HPACK. Browsers use HTTP/2 only over TLS, and the two sides agree on it during the TLS handshake through an extension called ALPN.

| | HTTP/1.1 | HTTP/2 |
|---|---|---|
| Format on the wire | Text | Binary frames |
| Requests per connection at once | 1 | Many streams |
| Header compression | None | HPACK |
| Typical connections per site | Several | 1 |
| Negotiated how | Default | ALPN `h2` in TLS |

HTTP/2 still runs over one TCP connection, so a lost packet stalls every stream until it is resent. HTTP/3 (RFC 9114) moves to QUIC over UDP to fix that. For a server you run, the practical point is that the proxy in front of your app usually speaks HTTP/2 to browsers and plain HTTP/1.1 to the app.

## TLS: who you are talking to, privately

### What TLS gives you

TLS adds three things to a TCP connection. **Confidentiality**: nobody in the middle can read the bytes. **Integrity**: nobody can change them without detection. **Authentication**: the client can check that the server holds a certificate for the name it asked for. RFC 8446 defines TLS 1.3, the current version.

### The handshake, conceptually

In TLS 1.3 a full handshake takes one round trip before the client can send its request.

1. **ClientHello.** The client sends the TLS versions and cipher suites it supports, a key share for the key exchange, the server name it wants (the SNI extension) and the application protocols it speaks (ALPN, for example `h2` and `http/1.1`).
2. **ServerHello.** The server picks a cipher suite and sends its own key share. Both sides can now compute the same secret, and everything after this point is encrypted.
3. **Certificate, CertificateVerify, Finished.** The server sends its certificate chain, a signature over the handshake made with the certificate's private key, and a Finished message that confirms both sides saw the same handshake.
4. **Client Finished.** The client checks the certificate, sends its own Finished, and immediately sends the HTTP request.

```anim
{
  "type": "sequence",
  "title": "TCP, TLS 1.3 and an HTTP request",
  "participants": ["Browser", "Server"],
  "messages": [
    { "from": "Browser", "to": "Server", "label": "TCP SYN", "caption": "The browser opens a TCP connection to port 443." },
    { "from": "Server", "to": "Browser", "label": "SYN-ACK", "caption": "The server accepts; TCP takes one round trip." },
    { "from": "Browser", "to": "Server", "label": "ClientHello: SNI, ALPN, key share", "caption": "The browser names the site and offers keys and protocols." },
    { "from": "Server", "to": "Browser", "label": "ServerHello + key share", "caption": "The server picks parameters; both sides now derive keys." },
    { "from": "Server", "to": "Browser", "label": "Certificate, Verify, Finished", "caption": "Encrypted: the chain and a signature proving key ownership." },
    { "from": "Browser", "to": "Server", "label": "Finished", "caption": "The browser has verified the chain and the name." },
    { "from": "Browser", "to": "Server", "label": "GET /cart (HTTP/2)", "caption": "The request goes out encrypted, right after Finished." },
    { "from": "Server", "to": "Browser", "label": "200 OK + body", "caption": "The response arrives: two round trips from the first SYN." }
  ]
}
```

Notice the round trips. TCP costs one, TLS 1.3 costs one more, and then the request goes out. On a 50 ms round trip, that is about 100 ms before the first request byte leaves. Reusing a connection skips all of it, which is one reason HTTP/2's single long-lived connection helps.

### How the client checks the certificate

The certificate binds a public key to one or more names, listed in its Subject Alternative Name field. The client checks four things:

- The name it asked for (from SNI) matches a name in the certificate. A wildcard like `*.example.com` covers one label, so it covers `shop.example.com` but not `example.com` or `a.b.example.com`.
- The current time is inside the certificate's validity period.
- The chain leads to a root certificate in the client's trust store. The server must send the **intermediate** certificates. A missing intermediate is a classic "works in my browser, fails in curl" bug, because some browsers cache or fetch intermediates and command-line tools do not.
- The CertificateVerify signature proves the server holds the matching private key.

```mermaid
flowchart TD
    L["Leaf: shop.example.com"] -->|"signed by"| I["Intermediate CA"]
    I -->|"signed by"| Root["Root CA"]
    Root --> TS["Client trust store"]
```

Notice that the server sends the leaf and the intermediates, and the root comes from the client's own trust store. Certbot's `fullchain.pem` file is exactly the leaf plus intermediates, which is why servers should use it rather than `cert.pem`.

## Automated certificates with ACME

### The protocol

A certificate authority must check that you control a name before it signs a certificate for it. ACME, defined in RFC 8555, automates that check. Let's Encrypt is a free certificate authority that uses it. An ACME client on your server does this:

1. Creates an **account key** and registers with the CA.
2. Places an **order** for one or more names.
3. Completes a **challenge** for each name to prove control.
4. Sends a certificate signing request (CSR) for a new key pair.
5. Downloads the signed certificate and chain.

The two common challenge types:

- **HTTP-01.** The CA asks for a file at `http://<name>/.well-known/acme-challenge/<token>` on port 80. Your server must serve the expected content. It is simple, but port 80 must be reachable and it cannot issue wildcard certificates.
- **DNS-01.** You publish a `TXT` record at `_acme-challenge.<name>`. It works for wildcards and for servers that are not public, but your ACME client needs API access to your DNS provider.

### Certbot as an example client

Certbot is one widely used ACME client. On a server running Nginx, its Nginx plugin can answer the HTTP-01 challenge and edit the config for you:

```bash
sudo certbot --nginx -d shop.example.com -d www.shop.example.com
```

If you prefer to manage the web server config yourself, use the webroot mode. Certbot writes challenge files into a directory your server already serves, and only fetches the certificate:

```bash
sudo certbot certonly --webroot -w /var/www/acme -d shop.example.com
```

Certificates land in `/etc/letsencrypt/live/shop.example.com/`. Point the server at `fullchain.pem` and `privkey.pem`. Those files are symlinks to the newest version, so the paths never change after a renewal.

Let's Encrypt certificates are short-lived, currently 90 days, and Let's Encrypt has announced plans to shorten them further. Do not plan around a fixed number; plan around automation. Distribution packages of certbot install a systemd timer or cron job that runs `certbot renew` twice a day. Renewal only happens when a certificate is close to expiry (by default when about a third of its lifetime is left, 30 days for a 90-day certificate). After renewing, the web server must reload to pick up the new files, which you can set with `--deploy-hook "systemctl reload nginx"`. Test the whole chain with:

```bash
sudo certbot renew --dry-run
```

> [!WARNING]
> Let's Encrypt enforces rate limits on issuance. While testing, use its staging environment (`--test-cert` in certbot) so repeated failures do not lock you out of the real one.

A `CAA` record such as `example.com. CAA 0 issue "letsencrypt.org"` tells every other CA to refuse issuance for your domain. It is a cheap extra layer.

## Worked example

You are moving `shop.example.com` from an old server at `198.51.100.7` to a new one at `203.0.113.10`. Today the `A` record has a TTL of 3,600 seconds. You want HTTPS on the new server and no user-visible errors.

**Day 0, 24 hours before.** Lower the TTL to 300 seconds, keeping the old address. Any resolver that cached the record in the last hour will refetch it within that hour and see the new, shorter TTL. Waiting a full day gives a wide margin.

**Day 1, step 1: prepare the new server.** Install Nginx with a plain HTTP site for `shop.example.com` that serves `/.well-known/acme-challenge/` from `/var/www/acme`. Test it without touching DNS:

```bash
curl -I --resolve shop.example.com:80:203.0.113.10 http://shop.example.com/
```

A `200` or `301` here proves the new server answers for the name.

**Step 2: switch DNS.** Change the `A` record to `203.0.113.10`. Check the authoritative server first, then your resolver:

```bash
dig @ns1.example-dns.net shop.example.com A +short
dig shop.example.com A +short
```

With a 300-second TTL, every cache picks up the change within 5 minutes. Keep the old server running for at least that long, plus a margin.

**Step 3: get a certificate.** HTTP-01 needs the CA's lookups to reach the new server, so wait until the authoritative answer is the new IP:

```bash
sudo certbot certonly --webroot -w /var/www/acme -d shop.example.com \
  --deploy-hook "systemctl reload nginx"
```

**Step 4: enable HTTPS** with `ssl_certificate` pointing at `fullchain.pem` (the next lesson shows the Nginx config). Then check from outside:

```bash
curl -sv https://shop.example.com/ -o /dev/null 2>&1 | grep -E 'SSL connection|subject:|expire date|ALPN'
```

You should see TLS 1.3, the right subject name, an expiry about 90 days out, and ALPN choosing `h2`.

**Step 5: prove renewal.** Run `sudo certbot renew --dry-run` and `systemctl list-timers | grep certbot`. With both passing, the certificate renews about 30 days before expiry and Nginx reloads itself.

**Step 6: raise the TTL** back to 3,600 seconds once the new server has been stable for a day. Total visible downtime: zero, because the old server kept answering while caches drained.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Short TTL (60 to 300 s) | Fast changes and failover | More queries to authoritative servers | Before migrations, for records you change often |
| Long TTL (3,600 s or more) | Fewer lookups, resilience if DNS is down | Slow to change | Stable records like `MX` and `NS` |
| HTTP-01 challenge | No DNS access needed | Port 80 must be public; no wildcards | One server with a public IP |
| DNS-01 challenge | Wildcards, private servers | DNS API credentials on the server | Wildcards or internal hosts |
| HTTP/2 to clients | One connection, multiplexed streams | One lost packet stalls all streams | Almost always, for browsers |

Failure modes to expect:

- **Stale DNS after a change.** Caches hold the old answer until the TTL runs out. Lower the TTL a day ahead.
- **Certificate name mismatch.** The certificate lacks the exact name requested, often `www` or the apex. Request every name with `-d`.
- **Incomplete chain.** The server sends only the leaf. Browsers may cope while `curl` and API clients fail. Use `fullchain.pem`.
- **Renewal succeeds but the site still expires.** The files renewed but the server never reloaded. Add a deploy hook.
- **HTTP-01 fails behind a redirect or firewall.** Port 80 is closed or redirects the challenge path somewhere wrong. Keep port 80 open and serve `/.well-known/acme-challenge/` before any redirect.

## Common mistakes

- **Changing an IP without lowering the TTL first:** caches serve the old address for the full old TTL. Lower it at least one old TTL ahead.
- **Using `cert.pem` instead of `fullchain.pem`:** clients that do not fetch intermediates fail to verify. Always serve the full chain.
- **Installing a certificate by hand:** it expires in 90 days or less with nobody watching. Use an ACME client with a timer and a reload hook.
- **Testing a new server by editing DNS:** every user sees your mistakes. Use `curl --resolve` to test the name against a chosen IP.
- **Putting a `CNAME` on the apex:** it breaks the `SOA` and `NS` records. Use `A`/`AAAA` records or your provider's alias feature.
- **Running repeated test issuances against production:** you hit rate limits. Use the staging environment until it works.

## In an interview

This comes up as "What happens when you type a URL and press Enter?" or "How do you set up HTTPS for a new site?"

A strong answer walks the layers in order: resolver cache and recursive lookup, TCP connect, the TLS 1.3 handshake with SNI and certificate checks, ALPN choosing HTTP/2, then the request and status code. For HTTPS setup, it covers ACME challenges, automated renewal with a reload hook, the full chain, and TTL planning for cutovers.

Likely follow-ups:

- **"Why did some users still hit the old server after the DNS change?"** Resolvers cached the old record for its TTL. Lower the TTL ahead of the change and keep the old server running until caches expire.
- **"How does one IP serve many HTTPS sites?"** The client names the site in the TLS SNI extension, so the server picks the right certificate, and then the HTTP `Host` header picks the site.
- **"What does HTTP/2 change?"** The wire format and connection use: binary frames, many streams on one connection, header compression. Methods and status codes stay the same.

## Practice

1. A record has a TTL of 7,200 seconds. You change the address at 12:00. What is the latest time a correctly behaving resolver could still return the old address? How would you have avoided this?

> [!TIP]
> **Answer:** 14:00, if a resolver cached it just before 12:00. Lower the TTL to about 300 seconds at least 2 hours (one old TTL) before the change, and the worst case becomes 12:05.

2. `curl https://api.example.com` fails with a certificate verification error, but the same URL opens fine in a desktop browser. What is the most likely cause, and how do you fix it?

> [!TIP]
> **Answer:** The server sends only the leaf certificate, not the intermediates. The browser filled the gap from its cache or by fetching the intermediate; curl did not. Configure the server with the full chain (`fullchain.pem`).

3. You need a certificate for `*.internal.example.com` on a server with no public IP. Which ACME challenge do you use, and why?

> [!TIP]
> **Answer:** DNS-01. Wildcards require DNS-01, and HTTP-01 needs the CA to reach the server on port 80, which it cannot.

## Recap

- Opening a URL is DNS, then TCP, then TLS, then HTTP. Debug by finding the first step that fails.
- Resolvers cache answers for the TTL; lower it a day before you change an address.
- HTTP/1.1 is text with one request at a time per connection; HTTP/2 multiplexes binary streams over one connection.
- TLS 1.3 needs one round trip; the client checks the name, dates, chain and the server's signature.
- Serve `fullchain.pem`, not just the leaf.
- ACME proves control with HTTP-01 or DNS-01; automate renewal and reload with a hook.

## Further reading

- [RFC 1034: Domain Names, Concepts and Facilities](https://www.rfc-editor.org/rfc/rfc1034): the DNS model, zones, caching and the CNAME rule.
- [RFC 1035: Domain Names, Implementation and Specification](https://www.rfc-editor.org/rfc/rfc1035): record formats and the wire protocol.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110): methods, status codes and headers for every HTTP version.
- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112): the text message format and persistent connections.
- [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446): the handshake, key schedule and certificate verification.
- [Let's Encrypt documentation](https://letsencrypt.org/docs/): challenge types, rate limits, staging and certificate lifetimes.
