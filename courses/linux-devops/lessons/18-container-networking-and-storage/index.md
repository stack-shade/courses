---
title: "Container networking and storage"
slug: "18-container-networking-and-storage"
number: 18
module: "containers"
summary: "Bridge networks and veth pairs, port publishing, DNS by container name, and where data lives: volumes, bind mounts and tmpfs."
objectives:
  - "Connect containers over user-defined networks and reach them by name"
  - "Publish only the ports you mean to, on the interfaces you mean to"
  - "Persist and back up data with volumes, and choose between volumes and bind mounts"
prerequisites: ["10-linux-networking", "16-how-containers-work"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Docker docs: Networking overview"
    url: "https://docs.docker.com/engine/network/"
  - title: "Docker docs: Bridge network driver"
    url: "https://docs.docker.com/engine/network/drivers/bridge/"
  - title: "Docker docs: Packet filtering and firewalls"
    url: "https://docs.docker.com/engine/network/packet-filtering-firewalls/"
  - title: "Docker docs: Volumes"
    url: "https://docs.docker.com/engine/storage/volumes/"
  - title: "Docker docs: Bind mounts"
    url: "https://docs.docker.com/engine/storage/bind-mounts/"
  - title: "network_namespaces(7), Linux manual page"
    url: "https://man7.org/linux/man-pages/man7/network_namespaces.7.html"
---

## Why this matters

A developer runs PostgreSQL in a container on a cloud server with `docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=devpass postgres:16`. The server's firewall only allows ports 22 and 443, so they assume the database is private. It is not. Docker publishes the port on every interface and inserts its own packet-filtering rules, and with some host firewall front ends, such as ufw, those rules take effect before the firewall's own. Automated scanners probe common database ports constantly, so an exposed database with a weak password can be found quickly.

A week later, the same developer upgrades the database by running `docker rm -f db` and starting a new container from a newer image. All the data is gone. It lived in the old container's writable layer, which `docker rm` deleted.

Both mistakes come from the same gap: not knowing where a container's network and files actually live on the host. This lesson fills it. You will see that a container's network is a namespace connected to a virtual switch, that publishing a port is a NAT rule, and that persistent data must live outside the container's overlay filesystem.

## Mental model

Picture each container as a small computer with one network card, all plugged into a virtual switch inside the host. The host is the router between that switch and the outside world.

```mermaid
flowchart LR
    NET["Internet"] --> ETH["Host eth0 203.0.113.10"]
    ETH --> NAT["NAT and filter rules"]
    NAT --> BR["Bridge br-app 172.18.0.1"]
    BR --> V1["veth to api 172.18.0.2"]
    BR --> V2["veth to db 172.18.0.3"]
```

Notice where each piece lives. The bridge and the NAT rules are on the host. Each container has its own network namespace with its own `eth0`, connected to the bridge by a **veth pair**: a virtual cable with one end inside the container and one end on the host bridge. Traffic between containers stays on the bridge. Traffic to the outside goes through the host's routing and NAT.

Storage has a similar picture. The container's root filesystem is the overlay from lesson 16: throwaway. Anything you want to keep is **mounted** into that filesystem from somewhere that outlives the container.

## Networks, bridges and DNS

### What a bridge network is

When Docker starts, it creates a default network called `bridge`, backed by a Linux bridge device named `docker0`. A container started without `--network` joins it. Docker gives the container an address from the network's subnet (often `172.17.0.0/16` for the default bridge), creates a veth pair, moves one end into the container's network namespace as `eth0`, and attaches the other end to the bridge.

For outgoing traffic, the host masquerades: it rewrites the container's private source address to the host's address, the same NAT you met in the Linux networking lesson. That is why a container can reach the internet without any configuration.

### Use user-defined networks

The default `bridge` network has an important limitation: containers on it cannot find each other by name. You would have to use IP addresses, which change on every restart.

A **user-defined bridge network** fixes this. Docker runs an embedded DNS server for containers on user-defined networks, reachable inside each container at `127.0.0.11`. It resolves container names (and network aliases) to their current addresses on that network.

```anim
{
  "type": "terminal",
  "title": "Name resolution on a user-defined network",
  "frames": [
    { "lines": ["$ docker network create app-net", "3c1f9a0e7b2d..."], "caption": "Create a user-defined bridge network." },
    { "lines": ["$ docker network create app-net", "3c1f9a0e7b2d...", "$ docker run -d --name db --network app-net -e POSTGRES_PASSWORD=x postgres:16", "$ docker run -d --name api --network app-net shop-api:1.4.1"], "caption": "Start the database and the API on that network." },
    { "lines": ["$ docker exec api getent hosts db", "172.18.0.3      db"], "caption": "Inside api, the name db resolves to the database container's address." },
    { "lines": ["$ docker exec api getent hosts db", "172.18.0.3      db", "$ docker exec api cat /etc/resolv.conf", "nameserver 127.0.0.11", "options ndots:0"], "caption": "Lookups go to Docker's embedded DNS server (output simplified)." }
  ]
}
```

Notice that the API connects to `db:5432`, not to an IP address, and that the database port was never published. Containers on the same network reach each other on any port the target listens on. Publishing is only about traffic from *outside* the network.

User-defined networks also give you isolation. Containers on different networks cannot reach each other unless one is attached to both. A container can join several networks, which lets you build tiers:

```mermaid
flowchart LR
    U["Users"] -->|"443 published"| P["proxy"]
    P --> A["api"]
    A --> D["db"]
    A --> R["cache"]
    subgraph front["network: frontend"]
        P
    end
    subgraph back["network: backend (internal)"]
        D
        R
    end
```

Notice that `api` belongs to both networks (it is drawn outside the boxes because it bridges them), while `db` and `cache` sit only on `backend`. The proxy cannot open a connection to the database at all. Creating `backend` with `docker network create --internal backend` also blocks it from reaching the internet, which suits a database that never needs to call out.

### Other network drivers

| Driver | What it does | Use it for |
|---|---|---|
| `bridge` | A private virtual switch on one host, with NAT to the outside | The default for single-host apps |
| `host` | No network namespace: the container uses the host's interfaces and ports | Maximum throughput or many ports; gives up isolation |
| `none` | Only a loopback interface | Batch jobs that must not touch the network |
| `overlay` | A virtual network spanning several hosts | Swarm services across machines |
| `macvlan` / `ipvlan` | The container gets an address on the physical LAN | Legacy apps that must appear as real hosts |

With `--network host`, `-p` flags are ignored and port conflicts with host processes become your problem. Kubernetes uses its own network plugins instead of Docker's networks; the ideas (namespaces, veth pairs, NAT) carry over.

## Publishing ports

**Publishing** a port makes a container port reachable from outside its network. The flag is `-p [host_ip:]host_port:container_port[/protocol]`.

```bash
docker run -d -p 8080:8000 shop-api:1.4.1             # all host interfaces, port 8080
docker run -d -p 127.0.0.1:8080:8000 shop-api:1.4.1   # loopback only
docker run -d -p 8080:8000/udp some-udp-service       # UDP instead of TCP
```

Under the hood Docker adds a destination NAT (DNAT) rule on the host that rewrites packets arriving at the host port to the container's address and port, plus filter rules that allow that forwarded traffic. Docker also runs a small userland proxy process for some cases, such as connections from the host to itself.

```mermaid
sequenceDiagram
    participant C as Client
    participant H as Host 203.0.113.10:8080
    participant N as NAT rules
    participant A as api 172.18.0.2:8000
    C->>H: TCP SYN to port 8080
    H->>N: match DNAT rule for 8080
    N->>A: rewrite to 172.18.0.2:8000
    A-->>N: reply
    N-->>C: rewrite source back to host:8080
```

Notice that the packet never visits a process listening on the host's port 8080 in the normal path. It is rewritten in the kernel and forwarded. That is why rules in a host firewall front end that only look at the host's own incoming traffic may not see it. Docker's documentation on packet filtering warns that published ports can bypass rules set with ufw, and explains how to add rules to Docker's own chains instead.

Three rules keep you safe:

1. **Publish only what users must reach.** In a typical web app that is the reverse proxy on 80 and 443. Databases, caches and internal APIs talk over the container network with nothing published.
2. **Bind to loopback for local-only access.** `-p 127.0.0.1:5432:5432` lets you connect from the host with a client or an SSH tunnel, without exposing the port on public interfaces.
3. **Do not rely on the host firewall alone.** Check from outside with a port scanner from another machine, and read `ss -ltnp` and `docker ps` on the host.

`EXPOSE` in a Dockerfile publishes nothing. It is documentation, and `docker run -P` uses it to publish exposed ports to random high host ports.

## Storage: volumes, bind mounts and tmpfs

The container's writable layer is the wrong place for data you care about. It is deleted with the container, it is slow for heavy writes because of copy-up and overlay bookkeeping, and it is hard to back up. Docker offers three kinds of mount instead.

```mermaid
flowchart TD
    C["Container filesystem"] --> V["Volume: Docker-managed directory"]
    C --> B["Bind mount: any host path"]
    C --> T["tmpfs: memory only"]
    V --> VD["/var/lib/docker/volumes/name/_data"]
    B --> BD["e.g. /srv/app/config"]
    T --> TD["Lost when the container stops"]
```

Notice that all three bypass the overlay filesystem. Writes go straight to the host filesystem or to memory.

| Type | Where data lives | Survives `docker rm` | Typical use |
|---|---|---|---|
| Named volume | A directory Docker manages, by default under `/var/lib/docker/volumes` | Yes | Databases and app state |
| Bind mount | A host path you choose | Yes (it is a host directory) | Source code in development, config files |
| tmpfs mount | Host memory | No | Scratch space and secrets that must never hit disk |

### Named volumes

```bash
docker volume create pgdata
docker run -d --name db --network app-net \
  --mount type=volume,src=pgdata,dst=/var/lib/postgresql/data \
  -e POSTGRES_PASSWORD_FILE=/run/secrets/pg -v /srv/secrets/pg:/run/secrets/pg:ro \
  postgres:16
```

Now `docker rm -f db` and a new `docker run` with the same `--mount` attaches the same data. The `--mount` syntax is more explicit than the short `-v pgdata:/var/lib/postgresql/data` form and fails loudly on typos, so prefer it in scripts.

One useful behaviour: when you mount an **empty** named volume over a directory that already has files in the image, Docker copies those files into the volume first. Bind mounts never do this; they hide whatever the image had at that path.

Volumes can also use drivers that store data on network storage, but the data's safety then depends on that storage. A volume on one host's disk is lost with that disk.

### Bind mounts

A bind mount maps a host path into the container. It is perfect for development, where you edit code on the host and the container sees the change immediately:

```bash
docker run --rm -p 127.0.0.1:8000:8000 \
  --mount type=bind,src="$(pwd)",dst=/app shop-api:dev
```

Bind mounts bring host permissions with them. Files keep their host UIDs. If the container runs as UID 10001 and the host directory belongs to UID 1000 with mode `755`, the app can read but not write. Fix it by matching UIDs, adjusting ownership on a dedicated directory, or using a named volume. Add `readonly` (or `:ro` in the short form) for anything the container should not change, such as config files.

### Backing up a volume

A volume is just a directory, so you can archive it with a throwaway container that mounts both the volume and a host directory:

```bash
docker run --rm \
  --mount type=volume,src=pgdata,dst=/data,readonly \
  --mount type=bind,src=/srv/backups,dst=/backup \
  alpine:3.20 tar czf /backup/pgdata-$(date +%F).tgz -C /data .
```

For a running database, a file copy can capture a half-written state. Use the database's own tool, such as `pg_dump`, run through `docker exec`, or stop the container first.

## Worked example

You are deploying a shop on one server: a reverse proxy, the API (3 replicas would be nice later, 1 for now), PostgreSQL and a cache. Requirements: only HTTPS is public, the database persists across upgrades, and you can restore last night's data.

**Step 1: create two networks.**

```bash
docker network create frontend
docker network create --internal backend
```

**Step 2: start the data tier on `backend` only.** PostgreSQL gets a named volume `pgdata`. The cache gets none, since it can be rebuilt. Neither publishes a port.

**Step 3: start the API on both networks.** Run it on `backend`, then attach it to `frontend` with `docker network connect frontend api`. It reaches `db:5432` and `cache:6379` by name. It publishes nothing.

**Step 4: start the proxy on `frontend` and publish 80 and 443.** `-p 80:80 -p 443:443`. The proxy forwards to `api:8000`.

```anim
{
  "type": "graph",
  "title": "A request across two bridge networks",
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
    { "active": ["u", "h"], "edges": [["u", "h"]], "caption": "A user connects to port 443 on the host's public address." },
    { "active": ["h", "p"], "edges": [["h", "p"]], "status": { "p": "published" }, "caption": "A DNAT rule forwards the packet to the proxy container." },
    { "active": ["p", "a"], "edges": [["p", "a"]], "caption": "The proxy reaches api by name over the frontend network." },
    { "active": ["a", "d", "c"], "edges": [["a", "d"], ["a", "c"]], "caption": "The api queries db and cache by name over the backend network." },
    { "active": ["d", "c"], "status": { "d": "not published", "c": "not published" }, "muted": ["u", "h", "p"], "caption": "db and cache have no published ports and no route to the internet." }
  ]
}
```

Notice that only one hop crosses from outside to inside, and it lands on the proxy. The proxy has no path to the database.

**Step 5: verify exposure.** From another machine, scan the server: only 22, 80 and 443 should answer. On the host, `docker ps` should show port mappings only on the proxy.

**Step 6: plan storage and backups.** Assume the database is 4 GB and grows 200 MB a month (illustrative). A nightly `pg_dump` compresses to roughly a quarter of that, about 1 GB. Keeping 14 nightly dumps needs about 14 GB on the backup disk, rising slowly. Copy dumps off the host, because a backup on the same disk as the volume dies with the disk.

**Step 7: rehearse an upgrade.** Take a fresh dump, `docker rm -f db`, start `postgres:16` with a newer patch tag and the same `pgdata` volume, and confirm the row counts. A major version upgrade of PostgreSQL needs its own procedure, because the on-disk format changes; reusing the volume across major versions does not work by itself.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Default `bridge` network | Zero setup | No name resolution; everything shares one network | Quick single-container tests |
| User-defined bridge | DNS by name; isolation per network | One more command or Compose file entry | Any multi-container app |
| `host` network | No NAT overhead; simple for many ports | No network isolation; port clashes with the host | Network-heavy daemons you trust |
| Publish on all interfaces | Reachable from anywhere | Bypasses some host firewalls; public exposure | Public entry points only |
| Publish on `127.0.0.1` | Local or tunnelled access only | Remote clients need SSH tunnels | Admin access to databases and dashboards |
| Named volume | Managed, portable, pre-populated | Data tied to one host's disk | Databases and app state |
| Bind mount | Direct access to host files | Host-path coupling and UID mismatches | Development and config files |

Failure modes to plan for:

- **Accidental exposure.** A `-p 5432:5432` meant for local use is open to the internet. Default to `127.0.0.1:` for anything that is not a public entry point.
- **Data loss on `docker rm`.** Data written to the container layer disappears. Mount a volume at the app's data path, and check that path against the image documentation.
- **Anonymous volume sprawl.** Images with a `VOLUME` instruction create unnamed volumes on every run. `docker volume ls` grows and the disk fills. Name your volumes and prune deliberately.
- **Permission denied on bind mounts.** The container user's UID cannot write the host directory. Align UIDs or use a named volume.
- **Backups on the same disk.** A disk failure takes the volume and the backups. Ship backups elsewhere and test restores.

## Common mistakes

- **Publishing database ports "temporarily":** the port is public as soon as the container starts, whatever the host firewall says. Use the container network, or bind to `127.0.0.1`.
- **Using container IP addresses in config:** addresses change on restart. Use a user-defined network and container names.
- **Running stateful services without a volume:** `docker rm` or an image upgrade deletes the data. Mount a named volume at the data directory.
- **Thinking `EXPOSE` opens a port:** it only documents one. Publishing is `-p` at run time.
- **Copying a live database directory as a backup:** the copy can be inconsistent. Use the database's dump or snapshot tool, and test restores.
- **Bind-mounting the whole project in production:** it couples the container to a host path and hides the image's files. Ship code in the image; reserve bind mounts for development and config.

## In an interview

The question often sounds like "How do two containers talk to each other?" or "Where should a containerised database keep its data?" A strong answer explains network namespaces, veth pairs and a bridge; DNS by name on user-defined networks; that publishing is a NAT rule that should be limited to entry points; and that persistent data goes in volumes, with backups taken through the application and stored off the host.

Likely follow-ups:

- **"Two containers on the same network: do you need `-p` between them?"** No. Publishing is for traffic from outside the network. Containers on the same network reach any listening port directly.
- **"Your firewall blocks 6379 but Redis is reachable from the internet. Why?"** The port was published, and Docker's NAT and filter rules can take effect before rules added through some firewall front ends. Remove the publish, or bind to loopback, and put any extra rules in Docker's documented chain.
- **"Volume or bind mount?"** Volume for data the app owns; bind mount for host files you control, such as development source or a config file, usually read-only.

## Practice

1. You run `docker run -d -p 6379:6379 redis:7` on a cloud host. List two ways to keep Redis usable by your API container without exposing it to the internet.

> [!TIP]
> **Answer:** Remove `-p` and put Redis and the API on the same user-defined network, connecting to `redis:6379`. Or, if you need host access, publish with `-p 127.0.0.1:6379:6379`. Ideally do the first and use an SSH tunnel for occasional admin access.

2. A container running as UID 10001 writes uploads to a bind mount from `/srv/uploads`, owned by UID 1000 with mode `755`. Uploads fail. Why, and what are two fixes?

> [!TIP]
> **Answer:** Bind mounts keep host ownership, and UID 10001 has no write permission on a `755` directory owned by UID 1000. Either `chown 10001 /srv/uploads` on the host, or switch to a named volume and let the image create the directory with the right owner.

3. Your database is 10 GB and dumps compress to 30% of that. You keep 7 daily and 4 weekly dumps. How much backup space do you need?

> [!TIP]
> **Answer:** Each dump is about 10 × 0.3 = 3 GB. Eleven dumps need about 33 GB, plus headroom for growth.

## Recap

- Each container has its own network namespace, connected to a host bridge by a veth pair.
- Use user-defined networks: they give DNS by container name through Docker's embedded server at `127.0.0.11`, and isolation between networks.
- Containers on one network reach each other on any port; publishing is only for traffic from outside.
- Publishing adds kernel NAT rules that can bypass some host firewall front ends; publish only entry points and bind admin ports to `127.0.0.1`.
- The container's writable layer is temporary; keep data in named volumes.
- Bind mounts suit development and config files, and they bring host UIDs and permissions with them.
- Back up through the application, store backups off the host, and rehearse restores.

## Further reading

- [Docker networking overview](https://docs.docker.com/engine/network/): drivers, user-defined networks, DNS and port publishing.
- [Bridge network driver](https://docs.docker.com/engine/network/drivers/bridge/): differences between the default bridge and user-defined bridges.
- [Packet filtering and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/): how Docker programs NAT and filter rules, and how to add your own.
- [Volumes](https://docs.docker.com/engine/storage/volumes/): creating, mounting, backing up and pre-populating volumes.
- [Bind mounts](https://docs.docker.com/engine/storage/bind-mounts/): host paths, read-only mounts and how bind mounts hide image content.
- [network_namespaces(7)](https://man7.org/linux/man-pages/man7/network_namespaces.7.html): the kernel feature behind per-container network stacks, including veth pairs.
