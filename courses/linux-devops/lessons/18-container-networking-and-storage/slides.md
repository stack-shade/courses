---
title: "Container networking and storage"
subtitle: "Module 4: Containers"
---

<!-- layout: title -->
# Container networking and storage
Where a container's packets and files really go.

???
In this lesson we follow a packet from the internet into a container and back, and we find out where container data lives. By the end you will publish only what you mean to and never lose a database to docker rm again.

---

<!-- layout: bullets -->
# Two classic accidents
- `-p 5432:5432` on a cloud host: database **public**
- Host firewall front end did not block it
- `docker rm -f db` to upgrade: **data gone**
- Both come from not knowing where things live

???
The first accident exposes a database to the internet even though the firewall seemed to allow only SSH and HTTPS. The second deletes all the data during an upgrade. Both stop happening once you see how Docker wires networks and storage on the host.

---

<!-- layout: diagram -->
# The mental model
```mermaid
flowchart LR
    NET["Internet"] --> ETH["Host eth0"]
    ETH --> NAT["NAT rules"]
    NAT --> BR["Bridge"]
    BR --> V1["veth: api"]
    BR --> V2["veth: db"]
```
Containers are small computers on a virtual switch; the host routes.

???
Each container has its own network namespace and an eth0 interface. A veth pair, like a virtual cable, connects it to a bridge on the host. The host does NAT between that bridge and the real network.

---

<!-- layout: compare -->
# Default bridge versus user-defined
## Default bridge
- Created automatically as `docker0`
- No DNS by container name
- Every container shares it
## User-defined bridge
- `docker network create app-net`
- Embedded DNS at `127.0.0.11`
- Isolation between networks

???
The default network works but cannot resolve names, so you would be stuck with IP addresses that change on restart. A user-defined network gives you DNS by name and lets you split tiers apart. Use one for every multi-container app.

---

<!-- layout: anim -->
# DNS by name

```anim
{
  "type": "terminal",
  "title": "Resolve a container by name",
  "frames": [
    { "lines": ["$ docker network create app-net", "$ docker run -d --name db --network app-net -e POSTGRES_PASSWORD=x postgres:16", "$ docker run -d --name api --network app-net shop-api:1.4.1"], "caption": "Two containers join one user-defined network." },
    { "lines": ["$ docker exec api getent hosts db", "172.18.0.3      db"], "caption": "The name db resolves to the database's current address." },
    { "lines": ["$ docker exec api getent hosts db", "172.18.0.3      db", "$ docker exec api cat /etc/resolv.conf", "nameserver 127.0.0.11"], "caption": "Lookups go to Docker's embedded DNS (simplified)." }
  ]
}
```

No ports published, yet api reaches db:5432.

???
We create a network and start two containers on it. Inside the API container, the name db resolves to the database. The resolver is Docker's embedded DNS server. Notice that we never published the database port: containers on the same network reach each other directly.

---

<!-- layout: section -->
# Publishing ports
Letting the outside in, on purpose.

???
Publishing is only about traffic from outside the container network. It is also where most exposure accidents happen.

---

<!-- layout: code -->
# The -p flag
```bash
# all host interfaces, host 8080 -> container 8000
docker run -d -p 8080:8000 shop-api:1.4.1

# loopback only: reachable from the host or an SSH tunnel
docker run -d -p 127.0.0.1:5432:5432 postgres:16

# EXPOSE in a Dockerfile publishes nothing
```

???
Without an address, a published port listens on every interface. Adding one twenty seven dot zero dot zero dot one keeps it local. And remember, expose in a Dockerfile is documentation only.

---

<!-- layout: diagram -->
# A published port is a NAT rule
```mermaid
sequenceDiagram
    participant C as Client
    participant N as Host NAT
    participant A as api:8000
    C->>N: SYN to host:8080
    N->>A: rewrite to 172.18.0.2:8000
    A-->>N: reply
    N-->>C: source rewritten to host:8080
```

???
The packet is rewritten in the kernel and forwarded to the container. Because of that, rules added through some firewall front ends, such as ufw, may never see it. Docker's packet filtering docs explain this and show where to add your own rules.

---

<!-- layout: bullets -->
# Three rules for ports
- Publish **only entry points**, usually 80 and 443
- Bind admin ports to **127.0.0.1**
- Verify with a scan **from another machine**
- Databases and caches talk over the container network

???
Most apps need exactly one public entry point, the reverse proxy. Everything else talks privately. When you need to reach a database from your laptop, use a loopback publish and an SSH tunnel. And always check exposure from outside, not from the firewall config.

---

<!-- layout: anim -->
# A request across two networks

```anim
{
  "type": "graph",
  "title": "frontend and backend networks",
  "nodes": [
    { "id": "u", "label": "User", "col": 0, "row": 1 },
    { "id": "h", "label": "Host :443", "col": 1, "row": 1 },
    { "id": "p", "label": "proxy", "col": 2, "row": 1 },
    { "id": "a", "label": "api", "col": 3, "row": 1 },
    { "id": "d", "label": "db", "col": 4, "row": 0 },
    { "id": "c", "label": "cache", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "u", "to": "h", "label": "HTTPS" },
    { "from": "h", "to": "p", "label": "DNAT" },
    { "from": "p", "to": "a", "label": "frontend" },
    { "from": "a", "to": "d", "label": "backend" },
    { "from": "a", "to": "c", "label": "backend" }
  ],
  "frames": [
    { "active": ["u", "h"], "edges": [["u", "h"]], "caption": "The user hits port 443 on the host." },
    { "active": ["h", "p"], "edges": [["h", "p"]], "status": { "p": "published" }, "caption": "DNAT forwards to the proxy, the only published container." },
    { "active": ["p", "a"], "edges": [["p", "a"]], "caption": "The proxy reaches api over frontend." },
    { "active": ["a", "d", "c"], "edges": [["a", "d"], ["a", "c"]], "status": { "d": "not published", "c": "not published" }, "caption": "api reaches db and cache over the internal backend network." }
  ]
}
```

Only the proxy is reachable from outside.

???
The user connects to four four three on the host, and a NAT rule forwards to the proxy. The proxy talks to the API on the frontend network. The API, which sits on both networks, talks to the database and cache on the backend network, which is internal and has no published ports.

---

<!-- layout: section -->
# Storage
Keep data outside the container layer.

???
The container's writable layer disappears with the container. Anything you want to keep must be mounted from somewhere that outlives it.

---

<!-- layout: compare -->
# Volume versus bind mount
## Named volume
- Docker manages the directory
- Pre-filled from the image if empty
- For databases and app state
## Bind mount
- Any host path you choose
- Hides the image's files at that path
- For dev source and config files

???
Volumes are the default for data the app owns. Bind mounts map a host path in directly, which is great for live code editing in development and for read-only config. Bind mounts also bring host ownership with them, so watch the UIDs.

---

<!-- layout: code -->
# Persist and back up a database
```bash
docker run -d --name db --network backend \
  --mount type=volume,src=pgdata,dst=/var/lib/postgresql/data \
  -e POSTGRES_PASSWORD_FILE=/run/secrets/pg \
  -v /srv/secrets/pg:/run/secrets/pg:ro postgres:16

# logical backup through the database itself
docker exec db pg_dump -U postgres shop | gzip > shop-$(date +%F).sql.gz
```

???
The data directory lives on a named volume, so removing and recreating the container keeps the data. For backups, use the database's own dump tool rather than copying live files, and ship the result off the host.

---

<!-- layout: numbers -->
# Worked example: backup space
- **4 GB** database, growing about 200 MB a month
- **~1 GB** per compressed nightly dump
- **~14 GB** to keep 14 nights

???
These are illustrative numbers. A dump compresses to roughly a quarter of the database size, so fourteen nightly dumps need about fourteen gigabytes. Keep them on a different machine, because a backup on the same disk dies with that disk.

---

<!-- layout: quiz -->
# api and db share a user-defined network. What does api need to reach db on 5432?
- `-p 5432:5432` on db
- `EXPOSE 5432` in db's image
- Nothing: connect to `db:5432` (correct)
- `--network host` on both

???
Containers on the same network reach any listening port directly, and the embedded DNS resolves the name. Publishing is only for traffic from outside, and expose only documents a port.

---

<!-- layout: recap -->
# Recap
- Containers get a **network namespace**, a veth pair and a bridge
- User-defined networks give **DNS by name** and isolation
- Publishing is **NAT**: publish entry points only
- Bind admin ports to **127.0.0.1**
- Data goes in **named volumes**; back up off the host

???
You now know where packets and files go. Next lesson we describe the whole multi-service app, networks, volumes and all, in a single Compose file.
