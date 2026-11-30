---
title: "Multi-service apps with Compose"
subtitle: "Module 4: Containers"
---

<!-- layout: title -->
# Multi-service apps with Compose
One file for the whole app, on a laptop or a server.

???
In this lesson we replace a page of docker run commands with one declarative file. We will add health checks and start order, set up a development workflow, and deploy a small app to a server.

---

<!-- layout: numbers -->
# The shop app by hand
- **12** commands to start everything
- **40** flags to get exactly right
- **1** wrong order and the API crashes on boot

???
After the last lesson, starting the shop meant creating networks and volumes, then running five containers in the right order with dozens of flags. A script helps once, but it does not know what is already running or what changed.

---

<!-- layout: diagram -->
# The mental model
```mermaid
flowchart LR
    F["compose.yaml"] --> T["Compose tool"]
    T --> P["Project: shop"]
    P --> S["Containers"]
    P --> N["Networks"]
    P --> V["Volumes"]
```
Declare the desired state; the tool makes it so.

???
A Compose file describes a project. The tool compares it with what is running under that project name and creates, recreates or removes things to match. Run the same command again after a change, and only the changed services are touched.

---

<!-- layout: bullets -->
# Follow the Compose Specification
- File name: `compose.yaml`
- **No `version:` key**: it is obsolete
- Top level: `services`, `networks`, `volumes`, `secrets`, `configs`
- Services reach each other by **service name**
- `docker compose config` shows the final model

???
The format is an open standard. The version key is obsolete, and current tools only warn about it, so leave it out. Every service joins a project network and can reach the others by name. When in doubt, compose config prints exactly what will run.

---

<!-- layout: code -->
# A service entry
```yaml
services:
  api:
    image: registry.example.com/shop/api:${API_TAG:?set API_TAG}
    environment:
      DATABASE_HOST: db
      DATABASE_PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]
    networks: [frontend, backend]
    restart: unless-stopped
```

???
Most keys map straight onto docker run flags. The dollar brace syntax is interpolation: it is filled in before anything runs, and the question mark form stops with an error if the variable is missing. The password arrives as a file through secrets, not as an environment variable.

---

<!-- layout: section -->
# Start order and health
Started is not ready.

???
The most common Compose bug is an app that starts before its database can accept connections. Health checks and conditions fix it.

---

<!-- layout: code -->
# A database health check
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

???
Every five seconds, run pg ready. An attempt that takes longer than three seconds fails. Ten failures in a row mark the container unhealthy, and failures during the first ten seconds do not count while the database boots.

---

<!-- layout: diagram -->
# Health states
```mermaid
stateDiagram-v2
    [*] --> starting
    starting --> healthy: check passes
    starting --> unhealthy: too many failures
    healthy --> unhealthy: retries failures
    unhealthy --> healthy: check passes
```
Unhealthy is a label: restart policies react to exits.

???
A container starts in the starting state and moves to healthy or unhealthy based on its checks. Plain Docker and Compose do not restart an unhealthy container. Restart policies only react to the process exiting, so make your app exit on fatal errors.

---

<!-- layout: compare -->
# depends_on: short versus long form
## Short form
- `depends_on: [db]`
- Waits for the container to **start**
- App may crash on first connect
## Long form
- `condition: service_healthy`
- `service_completed_successfully` for jobs
- Waits on a fact, not a sleep

???
The short form only orders container starts. The long form waits for a condition: healthy for databases and APIs, completed successfully for one-shot jobs such as migrations. Either way, depends_on only orders startup, so the app still needs reconnect logic.

---

<!-- layout: anim -->
# Watch the start order

```anim
{
  "type": "sequence",
  "title": "compose up with conditions",
  "participants": ["Compose", "db", "migrate", "api", "proxy"],
  "messages": [
    { "from": "Compose", "to": "db", "label": "start", "caption": "db has no dependencies and starts first." },
    { "from": "db", "to": "Compose", "label": "healthy", "caption": "pg_isready passes, so db is healthy." },
    { "from": "Compose", "to": "migrate", "label": "start", "caption": "The migration job starts." },
    { "from": "migrate", "to": "Compose", "label": "exit 0", "caption": "It completes successfully." },
    { "from": "Compose", "to": "api", "label": "start", "caption": "api's two conditions are now true." },
    { "from": "api", "to": "Compose", "label": "healthy", "caption": "The api passes its own check." },
    { "from": "Compose", "to": "proxy", "label": "start", "caption": "The proxy starts last." }
  ]
}
```

???
The database starts first and becomes healthy. Only then does the migration run, and only when it exits with zero does the API start. The proxy waits for the API to be healthy, so it never forwards traffic to a dead backend. If the migration fails, Compose stops there.

---

<!-- layout: section -->
# Development workflows
One base file, small differences per environment.

???
The same app needs debug settings and open ports on a laptop, and none of that on a server. Compose handles this by merging files.

---

<!-- layout: diagram -->
# Override files
```mermaid
flowchart LR
    B["compose.yaml"] --> M["Merged model"]
    O["compose.override.yaml"] --> M
    M --> L["Laptop: docker compose up"]
    B --> S["Server: -f compose.yaml"]
```
Without `-f`, the override is merged automatically.

???
On a laptop, plain docker compose up reads the base file and the override and merges them. On a server, pass dash f compose dot yaml so only the base is loaded and the development extras stay out.

---

<!-- layout: bullets -->
# Inside the dev override
- Loopback ports: `127.0.0.1:8000:8000`
- Debug environment variables
- `develop.watch`: **sync** code, **rebuild** on lockfile change
- `profiles: [debug]` for optional tools

???
Watch mode copies changed files into the running container and rebuilds when dependencies change, which avoids the UID and speed problems of bind-mounting the whole project. Profiles keep admin tools and load generators out of the default start.

---

<!-- layout: anim -->
# Deploy a new tag

```anim
{
  "type": "terminal",
  "title": "Update one service",
  "frames": [
    { "lines": ["$ export API_TAG=1.4.2", "$ docker compose -f compose.yaml pull api migrate", "$ docker compose -f compose.yaml up -d"], "caption": "Set the tag, pull, apply." },
    { "lines": ["$ docker compose -f compose.yaml up -d", " Container shop-db-1       Running", " Container shop-cache-1    Running", " Container shop-migrate-1  Recreated", " Container shop-api-1      Recreated", " Container shop-proxy-1    Running"], "caption": "Only changed services are recreated (simplified)." },
    { "lines": ["$ docker compose -f compose.yaml ps --format 'table {{.Service}}\\t{{.Status}}'", "SERVICE   STATUS", "api       Up 25 seconds (healthy)", "db        Up 3 days (healthy)", "proxy     Up 3 days"], "caption": "The new api is healthy; nothing else restarted." }
  ]
}
```

Rolling back is the same command with the old tag.

???
We set the new tag, pull, and run up again. Compose compares the file with what is running and recreates only the migration and the API. The database, cache and proxy keep running. To roll back, set the old tag and run the same command.

---

<!-- layout: numbers -->
# Worked example timings
- **~29 s** from db start to proxy start
- **~30 s** to mark a hung api unhealthy
- **A few seconds** of api downtime per deploy

???
These are illustrative. Startup is sequential along the chain: database ready, migration, API healthy. With a ten second interval and three retries, a hung API is flagged in about thirty seconds. Compose on one host recreates the container, so expect a short gap during deploys.

---

<!-- layout: quiz -->
# The API is unhealthy but still running with restart: unless-stopped. Why?
- The health check is misconfigured
- Restart policies react to exits, not health status (correct)
- Compose restarts only on weekends
- unless-stopped disables health checks

???
Docker's restart policy only fires when the process exits. Health status is reported but not acted on by plain Docker or Compose. Make the app exit on fatal errors, and alert on unhealthy status.

---

<!-- layout: recap -->
# Recap
- One `compose.yaml` declares the whole project
- **No `version:` key**; services meet by name
- Health checks plus `depends_on` **conditions**
- Override files, watch mode and profiles for dev
- `-f compose.yaml` on servers; never `down -v` in scripts
- Compose is one host: move on for HA

???
Compose is the right tool for local development and small single-host deployments. Next lesson we look at where images live, how to pin them by digest, and how to scan and sign them.
