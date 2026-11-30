---
title: "Reverse proxies and Nginx"
slug: "13-reverse-proxies-and-nginx"
number: 13
module: "servers"
summary: "How a reverse proxy works, and how to configure Nginx to serve static files, route to apps, terminate TLS, cache, compress and balance load."
objectives:
  - "Configure Nginx as a reverse proxy"
  - "Terminate TLS and redirect HTTP"
  - "Add caching, compression and basic load balancing"
prerequisites: ["12-dns-http-and-tls"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "nginx documentation"
    url: "https://nginx.org/en/docs/"
  - title: "nginx: How nginx processes a request"
    url: "https://nginx.org/en/docs/http/request_processing.html"
  - title: "nginx: ngx_http_core_module (server, location)"
    url: "https://nginx.org/en/docs/http/ngx_http_core_module.html"
  - title: "nginx: ngx_http_proxy_module (proxy_pass, proxy_set_header)"
    url: "https://nginx.org/en/docs/http/ngx_http_proxy_module.html"
  - title: "nginx: ngx_http_ssl_module"
    url: "https://nginx.org/en/docs/http/ngx_http_ssl_module.html"
  - title: "nginx: ngx_http_upstream_module"
    url: "https://nginx.org/en/docs/http/ngx_http_upstream_module.html"
---

## Why this matters

You have a web app that listens on port 3000. You could open port 3000 to the world and be done. Then the requests start to pile up.

The site needs HTTPS, and you do not want certificate code inside every app. Browsers ask for 40 static files per page, and each one ties up an app worker that could be rendering pages. A second app, the docs site, needs to live on the same server and the same IP address. The app crashes during a deploy, and users see a raw "connection refused" instead of a friendly error. And when traffic doubles, you want to run two copies of the app and split the load.

A **reverse proxy** solves all of these in one place. It is a server that accepts client connections and forwards each request to the right backend. Nginx is one widely used reverse proxy, and its configuration language is a good way to learn the ideas, because each idea maps to a directive you can read.

In this lesson you will build one config file, piece by piece, for a shop at `shop.example.com`: HTTP to HTTPS redirect, TLS termination, static files, proxying with the right headers, caching, compression and two app instances behind one name.

## Mental model

Think of the reverse proxy as the front desk of an office building. Every visitor comes to the desk. The desk checks ID (TLS), hands out leaflets itself (static files), and sends everyone else to the right floor (the app), adding a note about who they are and how they arrived (forwarded headers). Visitors never walk the corridors on their own.

```mermaid
flowchart LR
    C[Browser] -->|"HTTPS :443"| N[Nginx]
    N -->|"/static/"| F["Files on disk"]
    N -->|"/ and /api/"| U["Upstream shop_app"]
    U --> A1["App :3001"]
    U --> A2["App :3002"]
    N -->|"Host: docs"| D["Docs site files"]
```

Notice two things. First, the browser has one connection, to Nginx. The apps listen only on `127.0.0.1`, so the internet cannot reach them directly. Second, Nginx makes its routing decision in two steps: it picks a **server** block by address and name, then a **location** block by path. Most Nginx confusion comes from not knowing which block won.

## How Nginx chooses a block

### Config structure

Nginx config is a tree of **contexts** written as blocks with braces, and **directives** that end in a semicolon. The main file, usually `/etc/nginx/nginx.conf`, holds an `http` block that includes other files, such as `/etc/nginx/conf.d/*.conf` or, on Debian and Ubuntu packages, `/etc/nginx/sites-enabled/*`. Inside `http` you write `server` blocks. Inside each server, `location` blocks.

Most directives **inherit** downwards: a value set in `server` applies to every `location` that does not set it. There is a catch for array-like directives such as `proxy_set_header` and `add_header`. If a location sets even one of them, it replaces all the inherited ones, not just that one. You will see this matter below.

### Picking a server block

For each request, Nginx first matches the IP and port in the `listen` directives. Among the servers on that port, it compares the request's `Host` header with each `server_name`. If none match, it uses the **default server** for that port: the one marked `default_server`, or else the first one listed.

```mermaid
flowchart TD
    R[Request arrives] --> L{"Matches a listen address and port?"}
    L --> N{"Host matches a server_name?"}
    N -->|yes| S[Use that server]
    N -->|no| D["Use default_server, else the first listed"]
```

Notice that the fallback never fails: some server always answers. That fallback surprises people. If the docs site is listed first, a request for an unknown name, or for the bare IP, gets the docs site. A safe pattern is an explicit catch-all that closes the connection:

```nginx
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;
    return 444;
}
```

`444` is a special Nginx code that closes the connection without a response. The name `_` is just a name that will never match a real host.

### Picking a location block

Within the server, Nginx matches the request path against `location` blocks. The rules are not "first match wins," and that is the most common source of bugs:

| Form | Example | How it matches | Priority |
|---|---|---|---|
| Exact | `location = /healthz` | Path equals the string | Wins immediately |
| Prefix, no regex | `location ^~ /static/` | Longest prefix; if chosen, skip regex | Beats regex |
| Regex, case-sensitive | `location ~ \.php$` | Checked in file order | First regex match beats plain prefix |
| Regex, case-insensitive | `location ~* \.(png\|jpg)$` | Checked in file order | Same as above |
| Plain prefix | `location /api/` | Longest prefix is remembered | Used only if no regex matches |

The algorithm in plain steps: check exact matches; find the longest matching prefix and remember it; if that prefix has `^~`, use it; otherwise try the regex locations in the order they appear and use the first that matches; if none do, use the remembered prefix.

```mermaid
flowchart TD
    E{"Exact = match?"} -->|yes| U1[Use it]
    E -->|no| P[Remember longest prefix]
    P --> C{"Prefix has ^~ ?"}
    C -->|yes| U2[Use the prefix]
    C -->|no| X{"Any regex matches, in file order?"}
    X -->|yes| U3[Use first regex]
    X -->|no| U4[Use remembered prefix]
```

The animation below runs one request through those steps.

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

Notice the fourth step. A regex location added later in the file can silently steal requests from a prefix location you thought was in charge. If you mean "everything under this path, no exceptions," write `^~`.

## Proxying to an app

### proxy_pass and the trailing slash

`proxy_pass` sends the request to a backend. The URL you give it decides how the path is rewritten, and one slash changes everything:

- `location /api/ { proxy_pass http://127.0.0.1:3000; }` has no URI part after the address. The original path is passed unchanged: `/api/users` goes to the app as `/api/users`.
- `location /api/ { proxy_pass http://127.0.0.1:3000/; }` has a URI part, `/`. Nginx replaces the matched prefix `/api/` with `/`: `/api/users` goes to the app as `/users`.

Pick one on purpose. The first suits an app that knows its own `/api/` routes. The second suits an app that thinks it lives at the root.

### Headers the app needs

When Nginx proxies, the app sees a connection from `127.0.0.1`, not from the user. By default Nginx also sets the `Host` header to the name in `proxy_pass` (for example `shop_app`), not the name the browser used. The app needs the original facts, so you pass them as headers:

```nginx
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
```

- `Host $host` passes the name the client asked for, so the app builds correct links.
- `X-Real-IP` and `X-Forwarded-For` carry the client's address. `$proxy_add_x_forwarded_for` appends the client address to any `X-Forwarded-For` the request already had.
- `X-Forwarded-Proto $scheme` tells the app whether the client used `https`, so it does not redirect an HTTPS user to `http` in a loop.

> [!WARNING]
> Your app should trust these headers only from the proxy. If the app port is reachable from the internet, anyone can send a fake `X-Forwarded-For`. Bind the app to `127.0.0.1` or a private address.

### Timeouts and errors

If the app is down, Nginx returns `502 Bad Gateway`. If the app accepts the connection but answers too slowly, Nginx returns `504 Gateway Timeout` after `proxy_read_timeout`, which defaults to 60 seconds. Set `proxy_connect_timeout` low, such as 5 seconds, so a dead backend fails fast. WebSocket connections are long-lived, so they need the `Upgrade` headers and a long read timeout in their own location.

### Buffering and slow clients

A proxy also protects the app from slow clients. Picture a phone on a weak mobile link downloading a 2 MB page at 100 KB per second. That takes 20 seconds. Without a proxy, one app worker is tied up for all 20 seconds. With Nginx in front, `proxy_buffering` is on by default: Nginx reads the whole response from the app over loopback in a few milliseconds, frees the worker, and then feeds the bytes to the phone at whatever pace it can take. Nginx also reads the full request body from the client before passing it on, so a slow upload does not hold an app worker either.

Nginx handles many slow connections cheaply because each worker process runs an event loop over thousands of sockets, rather than one thread per connection. That is the main reason to put it in front of app servers that use a fixed pool of workers.

Turn buffering off (`proxy_buffering off;`) only for responses that must stream as they are produced, such as server-sent events.

### Logs

Every request writes a line to the access log, by default `/var/log/nginx/access.log` on most packages, and problems go to `/var/log/nginx/error.log`. When a user reports an error, the error log usually names the cause directly, for example "connect() failed (111: Connection refused) while connecting to upstream". Adding `$upstream_response_time` to a custom `log_format` shows how long the app took, separate from the time spent sending to the client.

### Following one request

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

Notice where TLS ends. The browser's encrypted connection stops at Nginx, and the hop to the app is plain HTTP on loopback. That is **TLS termination**. It is fine when the hop never leaves the machine, and it needs re-encryption when the app lives on another host across a network you do not trust.

## TLS termination and redirects

Nginx holds the certificate from the last lesson and does the handshake. The HTTPS server block needs three directives at minimum:

```nginx
listen 443 ssl;
ssl_certificate     /etc/letsencrypt/live/shop.example.com/fullchain.pem;
ssl_certificate_key /etc/letsencrypt/live/shop.example.com/privkey.pem;
```

Add `ssl_protocols TLSv1.2 TLSv1.3;` to refuse older protocols, and `http2 on;` to offer HTTP/2 through ALPN. The `http2` directive exists in Nginx 1.25.1 and later; older versions write `listen 443 ssl http2;` instead.

The port 80 server does two jobs. It answers ACME HTTP-01 challenges, and it redirects everything else to HTTPS with a `301`:

```nginx
location /.well-known/acme-challenge/ {
    root /var/www/acme;
}

location / {
    return 301 https://shop.example.com$request_uri;
}
```

Notice the order of concerns. The challenge path must be served over plain HTTP, so it gets its own location that wins over `/` by being a longer prefix. Once HTTPS works, a `Strict-Transport-Security` header tells browsers to use HTTPS for this site on every later visit, even if the user types `http://`.

## Static files, caching, compression and load balancing

### Static files

Nginx serves files from disk far more cheaply than an app process. With `root`, the full request path is appended to the directory:

```nginx
location /static/ {
    root /srv/shop/current/public;
    expires 7d;
}
```

A request for `/static/app.css` reads `/srv/shop/current/public/static/app.css`. The `expires 7d` line adds caching headers so browsers keep the file for 7 days. `alias` is the alternative that replaces the prefix instead of appending; mixing them up is a common source of 404s.

### Response caching

Nginx can store backend responses and serve repeats without calling the app. You declare a cache zone at the `http` level and use it in a location:

```nginx
proxy_cache_path /var/cache/nginx/shop levels=1:2 keys_zone=shop_cache:10m
                 max_size=1g inactive=60m use_temp_path=off;
```

Then `proxy_cache shop_cache;` and `proxy_cache_valid 200 1m;` in `location /api/products` cache successful product listings for 1 minute. With 500 requests per second to that endpoint, a 1-minute cache means the app sees roughly one request per minute per distinct URL instead of 30,000. By default, Nginx does not cache responses that set cookies or say `Cache-Control: private`, so do not cache per-user pages unless you know exactly what the key includes.

### Compression

`gzip on;` with a `gzip_types` list compresses text responses. `text/html` is always included; add CSS, JavaScript, JSON and SVG. A 200 KB JavaScript bundle often shrinks to a fraction of that size. Do not bother compressing images like PNG or JPEG, which are already compressed.

### Load balancing

An `upstream` block names a group of backends:

```nginx
upstream shop_app {
    server 127.0.0.1:3001 max_fails=3 fail_timeout=10s;
    server 127.0.0.1:3002 max_fails=3 fail_timeout=10s;
    keepalive 16;
}
```

Requests are spread **round-robin** by default. `least_conn` sends each request to the server with the fewest active connections, which helps when request times vary a lot. `max_fails=3 fail_timeout=10s` is **passive health checking**: after 3 failed attempts within 10 seconds, Nginx skips that server for 10 seconds. `keepalive 16` keeps up to 16 idle connections per worker open to the backends, which saves a TCP handshake per request. It only works with `proxy_http_version 1.1` and an empty `Connection` header.

## Worked example

Here is the complete config for the shop, built from the pieces above. It assumes Nginx 1.25.1 or later, two app instances on ports 3001 and 3002, and a certificate already issued by certbot.

```nginx
# /etc/nginx/conf.d/shop.conf
upstream shop_app {
    server 127.0.0.1:3001 max_fails=3 fail_timeout=10s;
    server 127.0.0.1:3002 max_fails=3 fail_timeout=10s;
    keepalive 16;
}

proxy_cache_path /var/cache/nginx/shop levels=1:2 keys_zone=shop_cache:10m
                 max_size=1g inactive=60m use_temp_path=off;

map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      '';
}

server {
    listen 80;
    listen [::]:80;
    server_name shop.example.com www.shop.example.com;

    location /.well-known/acme-challenge/ {
        root /var/www/acme;
    }

    location / {
        return 301 https://shop.example.com$request_uri;
    }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name shop.example.com;

    ssl_certificate     /etc/letsencrypt/live/shop.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/shop.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_session_cache   shared:SSL:10m;

    add_header Strict-Transport-Security "max-age=31536000" always;

    gzip on;
    gzip_types text/css application/javascript application/json image/svg+xml;
    gzip_min_length 1024;
    client_max_body_size 10m;

    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_connect_timeout 5s;
    proxy_read_timeout 60s;

    location /static/ {
        root /srv/shop/current/public;
        expires 7d;
        access_log off;
    }

    location = /healthz {
        access_log off;
        proxy_pass http://shop_app;
    }

    location /api/products {
        proxy_pass http://shop_app;
        proxy_cache shop_cache;
        proxy_cache_valid 200 1m;
    }

    location /ws/ {
        proxy_pass http://shop_app;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 1h;
    }

    location / {
        proxy_pass http://shop_app;
    }
}
```

Walk through three requests:

1. **`http://www.shop.example.com/cart`** arrives on port 80. The first server matches `www.shop.example.com`. The path is not under the ACME prefix, so `location /` returns `301` to `https://shop.example.com/cart`.
2. **`https://shop.example.com/static/app.css`** matches the second server. The longest prefix is `/static/`, and there are no regex locations, so Nginx reads the file from disk. No app worker is involved.
3. **`https://shop.example.com/ws/chat`** matches `/ws/`. That location sets its own `proxy_set_header` lines, so **none** of the server-level ones are inherited. That is why it repeats `Host` and the forwarded headers. Leave them out, and the app sees `Host: shop_app` on WebSocket requests only.

Now apply it safely:

```bash
sudo nginx -t
sudo systemctl reload nginx
curl -sI https://shop.example.com/static/app.css | grep -i -E '^(HTTP|cache-control|expires)'
```

`nginx -t` parses every file and fails on errors without touching the running server. A reload makes the master process read the new config and start new worker processes; old workers finish their current requests and exit. If the new config is invalid, the master logs the error and keeps running the old one. No connections drop.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| TLS terminated at the proxy | One place for certificates; app stays simple | Plain HTTP between proxy and app | Proxy and app on the same host or a trusted private network |
| Re-encrypt to the backend | Encrypted end to end | Certificates on every backend, more CPU | Backends across an untrusted network |
| Round-robin | Simple, even spread | Ignores slow requests | Similar request costs |
| `least_conn` | Follows real load | Slightly more state | Request times vary a lot |
| Proxy cache | Large drop in app load | Stale data for up to the cache time | Public, shared responses |

Failure modes to expect:

- **502 Bad Gateway.** The app is not listening or crashed. Check `journalctl -u` for the app and `ss -ltnp` for the port.
- **504 Gateway Timeout.** The app accepted but did not answer within `proxy_read_timeout`. Find the slow request before raising the timeout.
- **Redirect loop.** The app does not know the client used HTTPS and redirects to HTTPS forever. Pass `X-Forwarded-Proto` and configure the app to trust it from the proxy.
- **Wrong site served.** An unknown `Host` falls through to the default server. Add an explicit `default_server` catch-all.
- **Headers missing in one location.** A location set one `proxy_set_header` or `add_header` and lost all inherited ones. Repeat them, or move special cases into an included snippet.

## Common mistakes

- **Exposing the app port to the internet:** clients can bypass TLS and forge forwarded headers. Bind apps to `127.0.0.1` and open only 80 and 443.
- **Forgetting the trailing-slash rule in `proxy_pass`:** paths arrive at the app with or without the prefix by surprise. Decide which you want and test with the app's access log.
- **Reloading without `nginx -t`:** the reload is refused and you think your change is live. Always test first, and read the output.
- **Using `cert.pem` in `ssl_certificate`:** clients that do not fetch intermediates fail. Use `fullchain.pem`.
- **Caching responses that depend on the user:** one user's page can be served to another. Cache only shared responses, and check what the cache key includes.
- **Adding one `add_header` in a location:** the server-level `Strict-Transport-Security` header vanishes there. Repeat the inherited headers in that location.

## In an interview

Expect "What does a reverse proxy do?", "How would you put HTTPS in front of an app?" or "How do you run two copies of an app behind one domain?"

A strong answer names the jobs: TLS termination, routing by host and path, static files, caching, compression, load balancing and a buffer that hides backend restarts. It mentions forwarded headers and why the app must trust them only from the proxy, passive health checks, and testing with `nginx -t` before a graceful reload.

Likely follow-ups:

- **"How does the app learn the client's IP?"** From `X-Real-IP` or `X-Forwarded-For` set by the proxy. The app must accept these only from the proxy's address.
- **"What happens to in-flight requests on reload?"** Old workers finish them; new workers take new connections. Nothing drops.
- **"502 versus 504?"** 502 means the proxy got no valid response, often because nothing is listening. 504 means the backend did not answer in time.

## Practice

1. A server has `location /images/ { ... }` and, later in the file, `location ~* \.(jpg|png)$ { ... }`. Which block handles `/images/cat.png`? How do you make `/images/` always win?

> [!TIP]
> **Answer:** The regex location, because a matching regex beats a plain prefix. Write `location ^~ /images/` so that when it is the longest prefix, regex checks are skipped.

2. With `location /app/ { proxy_pass http://127.0.0.1:8080/; }`, what path does the backend receive for `/app/login?next=/home`?

> [!TIP]
> **Answer:** `/login?next=/home`. Because `proxy_pass` has a URI part (`/`), Nginx replaces the matched prefix `/app/` with `/` and keeps the query string.

3. Your API at `/api/products` gets 600 requests per second for 20 distinct URLs, and responses can be 30 seconds stale. Roughly how many requests per second reach the app with `proxy_cache_valid 200 30s`?

> [!TIP]
> **Answer:** About 20 URLs ÷ 30 s ≈ 0.7 requests per second, plus a few extra when entries expire at the same time. Without the cache, the app sees all 600.

## Recap

- A reverse proxy is the single front door: TLS, routing, static files, caching and load balancing.
- Nginx picks a `server` by listen address and `Host`, then a `location` by path.
- Location order: exact, then longest prefix with `^~`, then first regex, then longest prefix.
- `proxy_pass` with a URI part replaces the matched prefix; without one it passes the path unchanged.
- Pass `Host`, `X-Forwarded-For` and `X-Forwarded-Proto`, and watch header inheritance in locations.
- Test with `nginx -t`, then reload; old workers finish their requests.

## Further reading

- [nginx documentation](https://nginx.org/en/docs/): the index of modules, directives and how-to guides.
- [How nginx processes a request](https://nginx.org/en/docs/http/request_processing.html): server selection by name and the default server.
- [ngx_http_core_module](https://nginx.org/en/docs/http/ngx_http_core_module.html): `server`, `location` matching order, `root` and `alias`.
- [ngx_http_proxy_module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html): `proxy_pass` URI rules, `proxy_set_header` and caching.
- [ngx_http_ssl_module](https://nginx.org/en/docs/http/ngx_http_ssl_module.html): certificates, protocols and session caching.
- [ngx_http_upstream_module](https://nginx.org/en/docs/http/ngx_http_upstream_module.html): load-balancing methods, `max_fails` and `keepalive`.
