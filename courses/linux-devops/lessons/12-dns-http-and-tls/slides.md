---
title: "DNS, HTTP and TLS"
subtitle: "Module 3: Networking and servers"
---

<!-- layout: title -->
# DNS, HTTP and TLS
What happens between a URL and a response.

???
In this lesson we follow a URL through three protocols. DNS finds the server, TLS proves who it is and encrypts the connection, and HTTP carries the request. Then we automate certificates so they never expire by surprise.

---

<!-- layout: numbers -->
# Two outages, no broken servers
- **86,400 s** TTL kept the old IP cached for a day
- **90 days** certificate lifetime, renewed by nobody
- **0** bugs in the new server itself

???
The first outage came from a DNS record cached for a full day after a migration. The second came from a certificate installed by hand and forgotten. Neither had anything to do with application code. Both are about understanding the plumbing.

---

<!-- layout: diagram -->
# Three questions, in order
```mermaid
flowchart LR
    U[URL] --> D["DNS: where?"]
    D --> T["TCP connect"]
    T --> S["TLS: really them?"]
    S --> H["HTTP: what do you want?"]
```
Debug by finding the first step that fails.

???
Every HTTPS request asks these questions in this order. DNS turns a name into an address, TCP connects, TLS authenticates and encrypts, and HTTP carries the request. When something breaks, find the earliest step that fails, because everything after it fails too.

---

<!-- layout: section -->
# DNS
Records, resolvers and caches.

???
We start with DNS, the distributed database that maps names to addresses and much more. Most "the site is down" reports after a move turn out to be DNS caches.

---

<!-- layout: bullets -->
# Records you will meet
- `A` and `AAAA`: IPv4 and IPv6 addresses
- `CNAME`: an alias; no other records on that name
- `MX`, `TXT`: mail servers and verification text
- `NS`, `SOA`: who is authoritative, zone timers
- `CAA`: which authorities may issue certificates

???
Every record has a name, a type, a TTL and data. The CNAME rule from RFC 1034 is the one that trips people: a name with a CNAME cannot have any other record, so you cannot put one on the zone apex. CAA is a cheap way to say which certificate authorities may issue for your domain.

---

<!-- layout: anim -->
# Is it DNS? Compare two answers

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

If authoritative and cached answers differ, you are waiting on a TTL.

???
First we ask our usual resolver and get the old address. Then we ask the authoritative server directly and get the new one. So the change is live, and our resolver is serving a cached copy. The full output shows two hundred and twelve seconds left on that cache entry.

---

<!-- layout: statement -->
# Lower the TTL a day before you move
Caches keep an answer for the whole TTL they saw.

???
A resolver that cached your record just before a change may serve it for the full TTL. So drop the TTL to about three hundred seconds at least one old TTL ahead of the change. Raise it again once the new server is stable.

---

<!-- layout: section -->
# HTTP
Methods, headers, status codes and versions.

???
Next, the protocol that carries the actual request. The meaning is the same in every version; what changes is the wire format.

---

<!-- layout: code -->
# A request and its response
```http
GET /cart HTTP/1.1
Host: shop.example.com
Accept: text/html

HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Content-Length: 5120
```

???
A request is a method, a path and headers. The Host header is required in HTTP/1.1 and lets one IP serve many sites. The response starts with a status code: two hundreds succeed, three hundreds redirect, four hundreds are the client's fault, five hundreds are the server's.

---

<!-- layout: compare -->
# HTTP/1.1 versus HTTP/2
## HTTP/1.1
- Text messages
- One request at a time per connection
- Browsers open several connections
## HTTP/2
- Binary frames, compressed headers
- Many streams on one connection
- Agreed through ALPN during TLS

???
HTTP/2 keeps the same methods and status codes but multiplexes many requests over one connection. That removes HTTP-level head-of-line blocking. It still runs over one TCP connection, so a lost packet stalls every stream, which is what HTTP/3 over QUIC addresses.

---

<!-- layout: section -->
# TLS
Prove the name, then encrypt.

???
Now the layer that makes HTTPS trustworthy. TLS gives you confidentiality, integrity and proof that the server holds a certificate for the name.

---

<!-- layout: anim -->
# One round trip for TCP, one for TLS 1.3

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

???
TCP takes one round trip. The ClientHello names the site with SNI, offers protocols with ALPN, and carries a key share. The ServerHello completes the key exchange, and from then on everything is encrypted, including the certificate. After both Finished messages, the request goes out, about two round trips after the first packet.

---

<!-- layout: bullets -->
# What the client checks
- Requested name is in the certificate's **SAN** list
- Current time is inside the **validity** period
- Chain reaches a root in the **trust store**
- Server's signature proves it holds the **private key**
- Serve `fullchain.pem` so intermediates are included

???
These four checks are what make the padlock mean something. The chain check is where many real failures come from. If the server sends only the leaf, some browsers patch it up while curl and API clients fail, so always serve the full chain.

---

<!-- layout: diagram -->
# ACME in five steps
```mermaid
flowchart LR
    A[Account key] --> O[Order names]
    O --> C["Challenge: HTTP-01 or DNS-01"]
    C --> F[Send CSR]
    F --> D[Download cert + chain]
```
Certbot is one client; the protocol is RFC 8555.

???
ACME automates the proof that you control a name. HTTP-01 serves a token on port 80, DNS-01 publishes a TXT record and is the only option for wildcards. Then you send a signing request and download the certificate with its chain.

---

<!-- layout: code -->
# Certbot, then prove renewal
```bash
sudo certbot certonly --webroot -w /var/www/acme \
  -d shop.example.com \
  --deploy-hook "systemctl reload nginx"

sudo certbot renew --dry-run
systemctl list-timers | grep certbot
```

???
Webroot mode writes the challenge file into a directory your server already serves, and leaves your config alone. The deploy hook reloads Nginx after each renewal, so the new certificate is actually used. The dry run and the timer check prove the automation works before you need it.

---

<!-- layout: quiz -->
# curl fails certificate verification but the browser is fine. Most likely cause?
- The certificate has expired
- The server sends the leaf without intermediates (correct)
- HTTP/2 is disabled
- The DNS TTL is too long

???
An expired certificate fails everywhere, including the browser. A missing intermediate is different: browsers may fill the gap from a cache, while curl does not. Serving fullchain dot pem fixes it.

---

<!-- layout: recap -->
# Recap
- URL to response: **DNS, TCP, TLS, HTTP**
- Caches keep answers for the **TTL**; lower it before moves
- HTTP/2 multiplexes streams on one connection
- TLS 1.3: one round trip; name, dates, chain, signature
- Automate ACME renewal and reload with a hook

???
Those are the three protocols under every web request. Next lesson we put a reverse proxy in front of an app and use all of this: virtual hosts by name, TLS termination with the certificate we just got, and HTTP/2 to the browser.
