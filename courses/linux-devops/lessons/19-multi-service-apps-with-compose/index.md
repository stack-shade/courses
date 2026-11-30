---
title: "Multi-service apps with Compose"
slug: "19-multi-service-apps-with-compose"
number: 19
module: "containers"
summary: "Describe services, networks, volumes, secrets, health checks and start order in one Compose file, then use it for development and small deployments."
objectives:
  - "Describe a multi-service app as a Compose file that follows the Compose Specification"
  - "Add health checks and start order with depends_on conditions"
  - "Use override files, watch mode and profiles for development, and know when Compose is enough for production"
prerequisites: ["17-writing-dockerfiles", "18-container-networking-and-storage"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Compose Specification"
    url: "https://compose-spec.io/"
  - title: "Docker docs: Compose file reference"
    url: "https://docs.docker.com/reference/compose-file/"
  - title: "Docker docs: Control startup order in Compose"
    url: "https://docs.docker.com/compose/how-tos/startup-order/"
  - title: "Docker docs: Use Compose Watch"
    url: "https://docs.docker.com/compose/how-tos/file-watch/"
  - title: "Docker docs: Merge Compose files"
    url: "https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/"
---

## Why this matters

By the end of the last lesson, the shop app needed this to start: create two networks, create a volume, run the database with five flags, run the cache, run a migration and wait for it, run the API with seven flags and attach it to a second network, then run the proxy. That is about 12 commands and 40 flags. A new teammate gets one flag wrong and loses an afternoon. The order matters too: start the API before the database accepts connections and it crashes on boot.

Writing it as a shell script helps a little, but a script only describes *how* to start things once. It does not know what is already running, what changed since last time, or how to tear everything down cleanly.

**Compose** solves this with a declarative file. You describe the services, networks, volumes and secrets your app needs, and the tool makes the running state match. Run `docker compose up -d` on a laptop or a small server and you get the same app. Change one service's image tag and run the same command again, and only that service is recreated. The format is an open standard, the **Compose Specification**, implemented by Docker Compose and other tools such as Podman Compose.

## Mental model

A Compose file is a description of a **project**: a named group of services and the resources they share. The tool reads the file, compares it with what is running under that project name, and creates, recreates or removes containers to match.

```mermaid
flowchart LR
    F["compose.yaml"] --> T["Compose tool"]
    T --> P["Project: shop"]
    P --> S1["Containers per service"]
    P --> N["Networks"]
    P --> V["Named volumes"]
    P --> SE["Secrets as files"]
```

Notice that the tool, not the file, does the work. The same file gives the same result wherever you run it, as long as the images and the files it references are there. That is the desired-state idea you will meet again in infrastructure as code and Kubernetes.

Three things come for free:

- **A default network.** Every service joins a network named `<project>_default` unless you define your own, and each service is reachable by its **service name** through the embedded DNS you saw in lesson 18.
- **Name prefixes.** Containers, networks and volumes get the project name as a prefix, so two projects on one host do not collide. The project name comes from the top-level `name:` key, the `-p` flag, or the directory name.
- **Change detection.** `docker compose up -d` recreates only services whose configuration or image changed.

## Writing a Compose file

The default file name is `compose.yaml`. Older names such as `docker-compose.yml` still work. Do not add a top-level `version:` key. The Compose Specification made it obsolete: current tools ignore it and Docker Compose prints a warning when it sees it.

The top-level keys you will use:

| Key | Holds | Example |
|---|---|---|
| `name` | The project name | `name: shop` |
| `services` | One entry per container type | `api`, `db`, `proxy` |
| `networks` | Networks services can join | `backend: { internal: true }` |
| `volumes` | Named volumes | `pgdata: {}` |
| `secrets` | Sensitive values mounted as files | `db_password: { file: ./secrets/db.txt }` |
| `configs` | Non-sensitive config files mounted into services | `nginx_conf: { file: ./nginx.conf }` |

A service entry describes one kind of container. The common service keys map closely to `docker run` flags:

```yaml
services:
  api:
    build: ./api                      # or image: registry/name:tag
    image: registry.example.com/shop/api:${API_TAG:-dev}
    ports:
      - "127.0.0.1:8000:8000"         # same syntax as -p
    environment:
      DATABASE_HOST: db
    volumes:
      - ./api/config:/app/config:ro   # bind mount
    networks: [backend]
    restart: unless-stopped
```

When a service has both `build` and `image`, Compose builds the image and tags it with that name, which lets you push the result later.

### Environment and interpolation

Two different mechanisms both involve variables, and mixing them up is a classic source of bugs.

- **`environment:` and `env_file:`** set variables *inside the container*.
- **Interpolation** replaces `${VAR}` in the Compose file itself, *before* anything runs, using your shell environment and an `.env` file in the project directory.

Interpolation supports defaults and required values: `${API_TAG:-dev}` uses `dev` if `API_TAG` is unset or empty, and `${DB_PASSWORD:?set DB_PASSWORD}` stops with that error message if it is missing. Run `docker compose config` to print the file after interpolation and merging. It is the fastest way to see what Compose will actually do.

### Secrets

Passwords in `environment:` are visible in `docker inspect` and to anything in the container that reads the environment. The `secrets` key mounts a value as a file instead, by default at `/run/secrets/<name>`:

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]

secrets:
  db_password:
    file: ./secrets/db_password.txt
```

Many official images, including PostgreSQL's, read `*_FILE` variables for exactly this reason. Keep the secrets directory out of Git. Lesson 25 covers secret management in more depth.

## Health checks and start order

`depends_on` controls the order in which Compose starts services. In its short form, a list of names, it only waits until the dependency's container has *started*. A started PostgreSQL container can still need several seconds before it accepts connections, so an API that connects at boot will fail.

The fix has two parts. First, give the dependency a **health check**: a command the runtime runs periodically inside the container. Exit code 0 means healthy, anything else counts as a failure.

```yaml
  db:
    image: postgres:16
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U shop -d shop"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 10s
```

The fields mean: run the test every `interval`; fail an attempt that takes longer than `timeout`; mark the container `unhealthy` after `retries` consecutive failures; and do not count failures during the first `start_period`, while the service boots.

```mermaid
stateDiagram-v2
    [*] --> starting
    starting --> healthy: a check passes
    starting --> unhealthy: retries failures after start_period
    healthy --> unhealthy: retries consecutive failures
    unhealthy --> healthy: a check passes
```

Notice that `unhealthy` is only a label. Plain Docker and Compose do not restart a container because it is unhealthy; the restart policy reacts to the process *exiting*. Orchestrators such as Kubernetes act on failed probes, but that is a separate mechanism.

Second, use the long form of `depends_on` with a **condition**:

| Condition | Compose waits until the dependency... | Typical use |
|---|---|---|
| `service_started` | has started (the short form's behaviour) | A cache the app reconnects to lazily |
| `service_healthy` | reports healthy | Databases and APIs |
| `service_completed_successfully` | has run and exited with code 0 | One-shot migrations and seed jobs |

```anim
{
  "type": "sequence",
  "title": "docker compose up with health conditions",
  "participants": ["Compose", "db", "migrate", "api", "proxy"],
  "messages": [
    { "from": "Compose", "to": "db", "label": "start", "caption": "db has no dependencies, so it starts first." },
    { "from": "db", "to": "Compose", "label": "healthy (pg_isready ok)", "caption": "After a few checks, pg_isready passes and db reports healthy." },
    { "from": "Compose", "to": "migrate", "label": "start", "caption": "migrate needed db healthy; now it runs the schema migration." },
    { "from": "migrate", "to": "Compose", "label": "exited with code 0", "caption": "The one-shot job finishes successfully." },
    { "from": "Compose", "to": "api", "label": "start", "caption": "api needed db healthy and migrate completed; both are true." },
    { "from": "api", "to": "Compose", "label": "healthy (/healthz 200)", "caption": "The api's own health check passes." },
    { "from": "Compose", "to": "proxy", "label": "start", "caption": "Last, the proxy starts, so it never forwards to a dead api." }
  ]
}
```

Notice that each start waits on a *fact* about the dependency, not on a sleep. If the migration exits non-zero, Compose stops there and reports the failure instead of starting an API against a half-migrated schema.

Two cautions. `depends_on` only orders startup; it does not keep watching. If the database restarts later, your app must reconnect on its own, with retries and backoff. And a health check that calls a deep endpoint (checking every downstream dependency) can mark a service unhealthy because of someone else's outage. Keep the check about the service itself.

### Restart policies and resource limits

Health checks tell you a service is sick. **Restart policies** decide what happens when its main process exits. The `restart` key takes the same values as `docker run --restart`:

| Value | Restarts the container when... | Typical use |
|---|---|---|
| `"no"` (default) | never | One-shot jobs such as migrations |
| `on-failure` | it exits with a non-zero code | Workers that should stop cleanly when told to |
| `always` | it exits for any reason, and when the Docker daemon starts | Rarely needed; restarts even containers you stopped by hand after a daemon restart |
| `unless-stopped` | it exits for any reason, unless you stopped it yourself | Long-running services on a single server |

Quote `"no"`, because YAML reads a bare `no` as the boolean false. Docker waits a little longer between each restart of a container that keeps crashing, so a crash loop does not spin the CPU, but the loop still hides the real problem. Watch for containers whose restart count keeps rising in `docker inspect`.

Resource limits from lesson 16 belong in the Compose file too, so the leaky worker cannot take down its neighbours. The Compose Specification places them under `deploy.resources.limits`, for example `memory: 1g` and `cpus: "0.5"`, and Docker Compose applies them to containers on a single host. Write them for every long-running service. A limit that lives only in someone's memory of a `docker run` flag is a limit that disappears on the next deploy.

Finally, remember that a restart is not a fix. If the database keeps getting OOM killed and restarted, the restart policy keeps the site up while the memory problem stays. Pair restart policies with alerts on restart counts and health status, which you will set up in the monitoring lesson.

## Development workflows

The same app needs different settings on a laptop and on a server. Compose handles this by **merging** files.

```mermaid
flowchart LR
    B["compose.yaml: shared base"] --> M["Merged model"]
    O["compose.override.yaml: dev extras"] --> M
    M --> L["docker compose up on a laptop"]
    B --> PR["docker compose -f compose.yaml up on a server"]
```

Notice the two paths. Running `docker compose up` with no `-f` flag reads `compose.yaml` and, if it exists, `compose.override.yaml`, and merges them. Passing `-f compose.yaml` explicitly loads only the files you name, so a server can skip the development extras. Later files override single values such as `image`, and maps such as `environment` merge by key.

A development override typically publishes ports on loopback, turns on debug settings, and enables **watch mode**:

```yaml
# compose.override.yaml
services:
  api:
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      DEBUG: "1"
    develop:
      watch:
        - action: sync
          path: ./api/src
          target: /app/src
        - action: rebuild
          path: ./api/requirements.txt
  db:
    ports:
      - "127.0.0.1:5432:5432"
```

With `docker compose watch`, Compose copies changed source files into the running container (`sync`) and rebuilds the image when the lockfile changes (`rebuild`). A `sync+restart` action also exists for config files that need a process restart. This replaces the bind-mount-the-whole-project approach, which suffers from UID mismatches and slow file sharing on Docker Desktop.

**Profiles** keep optional services out of the default start. Give a service `profiles: [debug]`, and it starts only with `docker compose --profile debug up`. Use them for admin tools, load generators and one-off utilities.

The everyday commands:

| Command | Does |
|---|---|
| `docker compose up -d` | Create or update everything in the background |
| `docker compose ps` | List the project's containers with health status |
| `docker compose logs -f api` | Follow one service's logs |
| `docker compose exec db psql -U shop` | Run a command in a running container |
| `docker compose run --rm migrate` | Run a one-off container for a service |
| `docker compose config` | Print the merged, interpolated model |
| `docker compose down` | Remove containers and networks; add `-v` to also delete named volumes |

> [!WARNING]
> `docker compose down -v` deletes the project's named volumes, including your database. Never put it in a deploy script.

## Worked example

You deploy the shop to one 4 vCPU, 8 GiB server with Compose. Services: `proxy`, `api`, `migrate`, `db`, `cache`. Requirements: only 80 and 443 public; the API starts only after the database is ready and migrations ran; restarts are automatic; deploys take one command.

**Step 1: write the shared file.** Below is the core of `compose.yaml`. An extension field (`x-api`) with a YAML anchor shares settings between `api` and `migrate`; the Compose Specification ignores top-level keys starting with `x-`.

```yaml
name: shop

x-api: &api
  image: registry.example.com/shop/api:${API_TAG:?set API_TAG}
  environment:
    DATABASE_HOST: db
    DATABASE_USER: shop
    DATABASE_PASSWORD_FILE: /run/secrets/db_password
    REDIS_URL: redis://cache:6379/0
  secrets: [db_password]
  networks: [backend]

services:
  migrate:
    <<: *api
    command: ["python", "manage.py", "migrate"]
    depends_on:
      db: { condition: service_healthy }

  api:
    <<: *api
    networks: [frontend, backend]
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 20s
    depends_on:
      db: { condition: service_healthy }
      migrate: { condition: service_completed_successfully }
      cache: { condition: service_started }

  db:
    image: postgres:16
    environment:
      POSTGRES_DB: shop
      POSTGRES_USER: shop
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]
    volumes: ["pgdata:/var/lib/postgresql/data"]
    networks: [backend]
    restart: unless-stopped
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U shop -d shop"]
      interval: 5s
      timeout: 3s
      retries: 10

  cache:
    image: redis:7
    networks: [backend]
    restart: unless-stopped

  proxy:
    image: nginx:1.30
    ports: ["80:80", "443:443"]
    volumes: ["./nginx:/etc/nginx/conf.d:ro", "./certs:/etc/nginx/certs:ro"]
    networks: [frontend]
    restart: unless-stopped
    depends_on:
      api: { condition: service_healthy }

networks:
  frontend: {}
  backend: { internal: true }

volumes:
  pgdata: {}

secrets:
  db_password:
    file: ./secrets/db_password.txt
```

**Step 2: check what Compose will do.** `API_TAG=1.4.1 docker compose -f compose.yaml config` prints the merged model. Without `API_TAG` it stops with "set API_TAG", so you can never deploy an unknown tag by accident.

**Step 3: estimate startup time.** Assume (illustrative) the database is ready after about 6 s, migrations take about 15 s, and the API needs about 8 s to pass its first health check. Startup is sequential along the chain: 6 + 15 + 8 ≈ 29 s before the proxy starts. With `interval: 10s`, the API's first check may land up to 10 s after it is actually ready, so plan for 30 to 40 s.

**Step 4: work out how fast a sick API is noticed.** After `start_period`, it takes `retries` consecutive failures at `interval` spacing to mark it unhealthy: about 3 × 10 s = 30 s, plus up to 3 s of timeout on the last check. That is the delay before `docker compose ps` shows `unhealthy`. It is not a restart; only a crash triggers `restart: unless-stopped`.

**Step 5: deploy an update.** Set the new tag and run:

```bash
export API_TAG=1.4.2
docker compose -f compose.yaml pull api migrate
docker compose -f compose.yaml up -d
```

```anim
{
  "type": "terminal",
  "title": "Deploying a new API tag with Compose",
  "frames": [
    { "lines": ["$ docker compose -f compose.yaml ps --format 'table {{.Service}}\\t{{.Status}}'", "SERVICE   STATUS", "api       Up 3 days (healthy)", "cache     Up 3 days", "db        Up 3 days (healthy)", "proxy     Up 3 days"], "caption": "Before the deploy, four long-running services are up; migrate is a finished one-shot job." },
    { "lines": ["$ export API_TAG=1.4.2", "$ docker compose -f compose.yaml pull api migrate", "$ docker compose -f compose.yaml up -d"], "caption": "Set the new tag, pull the new image, and apply the file again." },
    { "lines": ["$ docker compose -f compose.yaml up -d", " Container shop-db-1       Running", " Container shop-cache-1    Running", " Container shop-migrate-1  Recreated", " Container shop-api-1      Recreated", " Container shop-proxy-1    Running"], "caption": "Only migrate and api changed, so only they are recreated (output simplified)." },
    { "lines": ["$ docker compose -f compose.yaml ps --format 'table {{.Service}}\\t{{.Status}}'", "SERVICE   STATUS", "api       Up 25 seconds (healthy)", "cache     Up 3 days", "db        Up 3 days (healthy)", "proxy     Up 3 days"], "caption": "The new api passes its health check; the other services never restarted." }
  ]
}
```

Notice the `Running` lines: the database, cache and proxy were left alone. Compose sees that only the image for `api` and `migrate` changed. It runs `migrate` again, then recreates `api`. The database, cache and proxy keep running. The API is down for a few seconds while its container is replaced; Compose on one host does not do zero-downtime rolling updates by itself. That gap is acceptable for this app; if it is not for yours, lesson 23 covers deployment strategies and Kubernetes does rolling updates natively.

**Step 6: roll back.** `export API_TAG=1.4.1` and run `docker compose -f compose.yaml up -d` again. Because the tag is the only change, the rollback is the same command as the deploy. If the migration in 1.4.2 changed the schema in a way 1.4.1 cannot read, the rollback breaks: make migrations backward compatible.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Shell script of `docker run` commands | No new tool | Imperative; no change detection or clean teardown | Never for more than one container |
| Compose on one host | One declarative file; fast to learn; great locally | Single host; no rescheduling on host failure; brief downtime on recreate | Development, CI test stacks, small internal or low-traffic apps |
| Compose with override files | One base, small per-environment differences | Merge rules take learning | Dev and prod from the same definition |
| An orchestrator such as Kubernetes | Multi-host scheduling, rolling updates, self-healing | Much more complexity and operational cost | Many services, high availability, many machines |

Failure modes to plan for:

- **Start races.** Short-form `depends_on` lets the app start before the database is ready. Add a health check and `condition: service_healthy`, and make the app retry its connection anyway.
- **Unhealthy but running.** A hung process stays `unhealthy` forever because restart policies react to exits, not health. Make the app exit on fatal errors, and alert on health status.
- **Wrong file merged.** Running `docker compose up` on a server picks up a leftover `compose.override.yaml` with debug settings and published database ports. Pass `-f` explicitly in deploy scripts.
- **Interpolation surprises.** `$` in a password inside the Compose file is treated as a variable. Escape it as `$$`, or better, use a secret file.
- **Volume deletion.** `down -v` deletes data. Keep it out of scripts and back up volumes before risky changes.

## Common mistakes

- **Adding `version: "3.8"` at the top:** the key is obsolete under the Compose Specification and only produces a warning. Leave it out.
- **Relying on start order without health checks:** "started" is not "ready", so the app crashes on boot. Use `condition: service_healthy` with a real readiness test.
- **Putting secrets in `environment:`:** they show in `docker inspect` and process listings. Use `secrets:` and `*_FILE` variables.
- **Publishing every service's port "for debugging":** the database becomes reachable from outside. Publish only the proxy in the base file, and put loopback ports in the dev override.
- **Using `container_name` everywhere:** fixed names stop you running two copies of the project and block `--scale`. Let Compose name containers.
- **Assuming Compose gives high availability:** it runs on one host and does not move containers if that host dies. Pick an orchestrator when you need that.

## In an interview

You might be asked "How would you run this app locally and on a small server?" or "What does `depends_on` actually guarantee?" A strong answer describes a Compose project with services, user-defined networks, named volumes and secrets; health checks with `service_healthy` and `service_completed_successfully` conditions; override files for development; pinned image tags set through interpolation; and a clear statement of Compose's limits on one host.

Likely follow-ups:

- **"Your API starts before Postgres is ready. Fix it."** Add a `pg_isready` health check on the database and `depends_on: db: condition: service_healthy` on the API, and add connection retries in the app for later restarts.
- **"How do you keep dev-only settings out of production?"** Put them in `compose.override.yaml`, which loads automatically only when no `-f` is given, and deploy with `-f compose.yaml`.
- **"When would you move off Compose?"** When you need more than one host, rolling updates without downtime, or automatic rescheduling after a machine failure.

## Practice

1. A service has a health check with `interval: 15s`, `timeout: 5s`, `retries: 4` and `start_period: 30s`. The process hangs at minute 5. Roughly how long until it is marked unhealthy, and what happens next with `restart: unless-stopped`?

> [!TIP]
> **Answer:** About 4 failed checks spaced 15 s apart, each taking up to 5 s to time out, so roughly 50 to 65 s. Nothing else happens automatically: the container stays running and `unhealthy`, because the restart policy only reacts to the process exiting.

2. A teammate's `compose.yaml` starts with `version: "3.9"` and uses `depends_on: [db]`. What two changes do you suggest and why?

> [!TIP]
> **Answer:** Remove `version`, since the Compose Specification made it obsolete. Change `depends_on` to the long form with `condition: service_healthy` and add a health check to `db`, because the short form only waits for the container to start, not for the database to accept connections.

3. Your server runs `docker compose up -d` from a directory that also contains `compose.override.yaml` with `ports: ["5432:5432"]` on `db`. What is the risk and the fix?

> [!TIP]
> **Answer:** Without `-f`, the override is merged and the database is published on all interfaces. Deploy with `docker compose -f compose.yaml up -d`, and use `127.0.0.1:5432:5432` even in development overrides.

## Recap

- A Compose file declares a project's services, networks, volumes and secrets; the tool makes the running state match it.
- Follow the Compose Specification: name the file `compose.yaml` and omit the obsolete `version` key.
- Services reach each other by service name on the project's networks.
- Use health checks with `depends_on` conditions; "started" is not "ready".
- Restart policies react to exits, not to `unhealthy`.
- Use `compose.override.yaml`, watch mode and profiles for development, and `-f compose.yaml` on servers.
- Compose suits development and small single-host deployments; move to an orchestrator for multiple hosts and rolling updates.

## Further reading

- [The Compose Specification](https://compose-spec.io/): the open standard behind the file format, including the status of the `version` key.
- [Compose file reference](https://docs.docker.com/reference/compose-file/): every service, network, volume and secret attribute, with examples.
- [Control startup order](https://docs.docker.com/compose/how-tos/startup-order/): `depends_on` conditions and health checks in practice.
- [Use Compose Watch](https://docs.docker.com/compose/how-tos/file-watch/): `sync`, `rebuild` and `sync+restart` actions for development.
- [Merge Compose files](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/): how overrides combine with the base file.
