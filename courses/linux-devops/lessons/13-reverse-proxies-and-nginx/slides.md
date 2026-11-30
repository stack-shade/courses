---
title: "Reverse proxies and Nginx"
subtitle: "Module 3: Networking and servers"
---

<!-- layout: title -->
# Reverse proxies and Nginx
One front door for TLS, routing, files and load balancing.

???
In this lesson we put a reverse proxy in front of an app. We build one Nginx config, piece by piece, that redirects to HTTPS, terminates TLS, serves static files, proxies with the right headers, caches, compresses and balances two app instances.

---

<!-- layout: bullets -->
# Why not expose the app directly?
- HTTPS code in every app
- **40 static files** per page tie up app workers
- Two sites need to share **one IP**
- A crash shows users "connection refused"
- Scaling to two instances needs a splitter

???
Every one of these problems lands on the app if nothing sits in front of it. A reverse proxy handles all of them in one place. The app can then do one job: build responses.

---

<!-- layout: diagram -->
# The front desk
```mermaid
flowchart LR
    C[Browser] -->|"HTTPS"| N[Nginx]
    N -->|"/static/"| F[Files]
    N -->|"/"| U[Upstream]
    U --> A1["App :3001"]
    U --> A2["App :3002"]
```
Apps listen on 127.0.0.1 only.

???
The browser talks only to Nginx. Nginx serves files itself and sends everything else to an upstream group of app instances. Because the apps bind to loopback, the internet cannot reach them directly. Nginx decides where a request goes in two steps: first the server block, then the location.

---

<!-- layout: section -->
# Choosing a block
Server by name, location by path.

???
Most Nginx bugs come from not knowing which block handled a request. Let's make the rules explicit.

---

<!-- layout: bullets -->
# Server selection
- Match the `listen` address and port first
- Then compare `Host` with each `server_name`
- No match: the `default_server`, else the **first listed**
- Add a catch-all that returns `444`

???
If a request arrives with an unknown name or a bare IP, Nginx still serves it from the default server. If you never chose one, that is whichever server block loaded first. An explicit catch-all that closes the connection avoids serving the wrong site.

---

<!-- layout: anim -->
# Location matching is not first-match

```anim
{
  "type": "table",
  "title": "Which location handles GET /static/logo.png?",
  "columns": ["location", "matches?", "result"],
  "frames": [
    { "rows": [["= /healthz", "-", "-"], ["/static/", "-", "-"], ["/", "-", "-"], ["~* \\.png$", "-", "-"]], "caption": "Four candidate locations for the path /static/logo.png." },
    { "rows": [["= /healthz", "no", "skip"], ["/static/", "-", "-"], ["/", "-", "-"], ["~* \\.png$", "-", "-"]], "highlight": [[0, 1]], "caption": "No exact match." },
    { "rows": [["= /healthz", "no", "skip"], ["/static/", "yes, 8 chars", "remember"], ["/", "yes, 1 char", "shorter"], ["~* \\.png$", "-", "-"]], "highlightRows": [1], "caption": "The longest prefix is /static/, so Nginx remembers it." },
    { "rows": [["= /healthz", "no", "skip"], ["/static/", "yes, 8 chars", "remembered"], ["/", "yes, 1 char", "shorter"], ["~* \\.png$", "yes", "WINS"]], "highlightRows": [3], "caption": "A regex matches, and a regex beats a plain prefix." },
    { "rows": [["= /healthz", "no", "skip"], ["^~ /static/", "yes, 8 chars", "WINS"], ["/", "yes, 1 char", "shorter"], ["~* \\.png$", "not checked", "-"]], "highlightRows": [1], "caption": "With ^~ on /static/, regex checks are skipped and the prefix wins." }
  ]
}
```

Exact, then `^~` prefix, then first regex, then longest prefix.

???
Nginx first checks exact matches. Then it remembers the longest prefix, here slash static. Then it tries regex locations in file order, and the png regex matches, so it wins. Adding the caret tilde modifier to the prefix makes Nginx skip the regex checks, and the prefix wins again.

---

<!-- layout: section -->
# Proxying
Paths, headers and timeouts.

???
Now the core job: forwarding a request to the app with enough context for the app to behave correctly. Three details matter most: the path, the headers and the timeouts.

---

<!-- layout: compare -->
# One slash in proxy_pass
## No URI part
- `proxy_pass http://127.0.0.1:3000;`
- `/api/users` arrives as `/api/users`
- App knows its own prefix
## With a URI part
- `proxy_pass http://127.0.0.1:3000/;`
- `/api/users` arrives as `/users`
- App thinks it lives at the root

???
If proxy_pass has nothing after the address, the path is passed unchanged. If it has a URI part, even a single slash, Nginx replaces the matched location prefix with it. Pick one deliberately and confirm in the app's access log.

---

<!-- layout: code -->
# Headers the app needs
```nginx
proxy_http_version 1.1;
proxy_set_header Connection "";
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
```

???
Without these, the app sees every request coming from localhost, with the upstream name as the host, over plain HTTP. Host keeps links correct, the forwarded-for headers carry the client address, and forwarded-proto stops HTTPS redirect loops. Set them at server level, and remember that a location setting any proxy_set_header loses all the inherited ones.

---

<!-- layout: anim -->
# One request through the proxy

```anim
{
  "type": "graph",
  "title": "One HTTPS request through the reverse proxy",
  "nodes": [
    { "id": "b", "label": "Browser", "col": 0, "row": 2 },
    { "id": "n", "label": "Nginx :443", "col": 2, "row": 2 },
    { "id": "s", "label": "server block", "col": 2, "row": 0 },
    { "id": "l", "label": "location /", "col": 3, "row": 0 },
    { "id": "u", "label": "upstream", "col": 4, "row": 2 },
    { "id": "a1", "label": "App :3001", "col": 5, "row": 1 },
    { "id": "a2", "label": "App :3002", "col": 5, "row": 3 }
  ],
  "edges": [
    { "from": "b", "to": "n", "label": "TLS" },
    { "from": "n", "to": "s", "label": "Host" },
    { "from": "s", "to": "l", "label": "path" },
    { "from": "n", "to": "u", "label": "HTTP/1.1" },
    { "from": "u", "to": "a1" },
    { "from": "u", "to": "a2" }
  ],
  "frames": [
    { "active": ["b", "n"], "edges": [["b", "n"]], "status": { "n": "TLS done" }, "caption": "The browser completes TLS with Nginx, which holds the certificate." },
    { "active": ["n", "s"], "edges": [["n", "s"]], "caption": "Nginx picks the server block whose server_name matches Host." },
    { "active": ["s", "l"], "edges": [["s", "l"]], "caption": "It matches the path /cart to location /." },
    { "active": ["n", "u", "a1"], "edges": [["n", "u"], ["u", "a1"]], "status": { "a1": "busy" }, "caption": "proxy_pass sends plain HTTP to the first app instance, with forwarded headers." },
    { "active": ["n", "u", "a2"], "edges": [["n", "u"], ["u", "a2"]], "status": { "a1": "busy", "a2": "busy" }, "caption": "The next request goes round-robin to the second instance." },
    { "active": ["b", "n"], "edges": [["b", "n"]], "status": { "n": "200 OK" }, "caption": "Nginx relays the response over the client's encrypted connection." }
  ]
}
```

TLS ends at Nginx; the hop to the app is plain HTTP on loopback.

???
The browser finishes the TLS handshake with Nginx. Nginx picks the server block by Host, then the location by path. proxy_pass sends the request to the first app instance, and the next request goes to the second one, round-robin. The response travels back over the browser's encrypted connection.

---

<!-- layout: code -->
# Terminate TLS, redirect HTTP
```nginx
server {
    listen 443 ssl;
    http2 on;
    server_name shop.example.com;
    ssl_certificate     /etc/letsencrypt/live/shop.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/shop.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
}
server {
    listen 80;
    server_name shop.example.com;
    location / { return 301 https://shop.example.com$request_uri; }
}
```

???
The HTTPS server holds the full chain and the private key and refuses protocols older than TLS one point two. The http2 directive needs Nginx one point twenty-five point one or later. The port eighty server redirects everything, and in the full config it also serves the ACME challenge path so renewals keep working.

---

<!-- layout: bullets -->
# Cheap wins at the proxy
- `root` + `expires 7d` for static files
- `proxy_cache` for shared, public responses
- `gzip on` for text, JSON, CSS and JS
- Buffering frees app workers from slow clients

???
Static files never need the app. A one-minute cache on a popular public endpoint can cut app traffic from thousands of requests a minute to one per URL. Compression shrinks text responses. And buffering means a phone on a slow link ties up Nginx, which is cheap, instead of an app worker.

---

<!-- layout: code -->
# Two instances behind one name
```nginx
upstream shop_app {
    server 127.0.0.1:3001 max_fails=3 fail_timeout=10s;
    server 127.0.0.1:3002 max_fails=3 fail_timeout=10s;
    keepalive 16;
}
```

???
Requests go round-robin by default, or to the least busy server with least_conn. After three failures in ten seconds, a server is skipped for ten seconds. That is passive health checking. Keepalive reuses connections to the backends, which needs HTTP one point one and an empty Connection header.

---

<!-- layout: numbers -->
# Reading proxy errors
- **502** nothing valid came back: app down or not listening
- **504** app too slow: past `proxy_read_timeout`, default **60 s**
- **301 loop** app does not see `X-Forwarded-Proto`

???
These three cover most first-day proxy problems. A 502 sends you to the app's service logs and ss to check the port. A 504 means find the slow request before you raise the timeout. A redirect loop means the app thinks every request is plain HTTP.

---

<!-- layout: statement -->
# nginx -t, then reload
A reload swaps workers gracefully; a bad config is refused.

???
Always test the config before reloading. On reload, the master reads the new config and starts new workers, while old workers finish their requests and exit. If the config is invalid, the master logs it and keeps serving the old config, which is why skipping nginx -t can make you think a change is live when it is not.

---

<!-- layout: quiz -->
# location /app/ has proxy_pass http://127.0.0.1:8080/; What path does the app get for /app/login?
- /app/login
- /login (correct)
- /app/app/login
- /

???
The proxy_pass URL has a URI part, a single slash. Nginx replaces the matched prefix slash app slash with it, so the app receives slash login. Without the trailing slash, it would receive slash app slash login.

---

<!-- layout: recap -->
# Recap
- One front door: TLS, routing, files, caching, balancing
- Server by `listen` and `Host`; location by path rules
- Exact, `^~` prefix, first regex, longest prefix
- `proxy_pass` URI part replaces the prefix
- Forward `Host`, client IP and scheme; watch inheritance
- `nginx -t` before every reload

???
That is the reverse proxy. Next lesson we close every port except the ones Nginx and SSH need, keep the server patched, and slow down brute-force attempts.
