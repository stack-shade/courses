---
title: "Connections, pools and ORMs"
slug: "15-connections-pools-and-orms"
number: 15
module: "performance"
summary: "What a database connection costs, how to size a connection pool with Little's law, how server-side poolers such as PgBouncer change what you can do in a session, and what ORMs hide."
objectives:
  - "Size a connection pool from throughput, hold time and database cores"
  - "Use parameters and prepared statements, and know how they interact with transaction pooling"
  - "Know when to drop below the ORM and write SQL directly"
prerequisites: ["13-query-planning-and-explain", "14-query-optimization-patterns"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "PgBouncer documentation: features and pool modes"
    url: "https://www.pgbouncer.org/features.html"
  - title: "PgBouncer documentation: configuration"
    url: "https://www.pgbouncer.org/config.html"
  - title: "PostgreSQL documentation: Connections and Authentication"
    url: "https://www.postgresql.org/docs/current/runtime-config-connection.html"
  - title: "PostgreSQL documentation: PREPARE"
    url: "https://www.postgresql.org/docs/current/sql-prepare.html"
  - title: "HikariCP wiki: About Pool Sizing"
    url: "https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing"
  - title: "Python documentation: sqlite3"
    url: "https://docs.python.org/3/library/sqlite3.html"
---

## Why this matters

A team runs 12 instances of an API service. Each uses its web framework's default connection pool of 10, so 120 connections can be open against a PostgreSQL server whose `max_connections` is 100 (the PostgreSQL default). For months this is fine, because the pools rarely fill.

Then a rolling deploy starts 12 new instances before stopping the old ones. For a minute there are 24 instances and up to 240 connection attempts. New instances fail their health checks with "too many clients" errors, the deploy rolls back, and the on-call engineer raises `max_connections` to 500. The next week, during a traffic spike, 400 connections are active at once on an 8-core database. Every query gets slower, because 400 backends are fighting over 8 cores, and throughput is lower than it was with 50 connections.

Both problems come from treating connections as free. They are not. This lesson covers what a connection costs, how to size a pool, what a server-side pooler such as PgBouncer changes, how prepared statements fit in, and what an ORM (object-relational mapper) does with your connections and queries. Examples use PostgreSQL, with notes on MySQL and SQLite.

## Mental model

A database has a small number of cores that can do work at the same moment. Connections are the queue in front of them. A pool is a fixed set of reusable connections that turns many application threads into a few busy database sessions.

```mermaid
flowchart LR
    T1["App threads: hundreds"] --> P["App pool: 10 per instance"]
    P --> B["Server-side pooler, optional"]
    B --> DB["Database: 20 to 40 busy sessions"]
    DB --> C["8 CPU cores, disks"]
```

Notice that each layer narrows. Hundreds of threads share tens of connections, which share a handful of cores. The goal is to keep the cores busy with useful work, not to give every thread its own connection. Extra connections beyond what the cores and disks can serve only add waiting inside the database, where it is more expensive than waiting in the application.

## What a connection costs

### Opening one

A new PostgreSQL connection costs, in order: a TCP handshake, often a TLS handshake, authentication (for example SCRAM, which takes several round trips), and then the server starts a new **backend process** for the session. PostgreSQL uses one operating system process per connection. MySQL uses one thread per connection. Together this takes from about a millisecond on a local network to tens of milliseconds across regions or with TLS (illustrative ranges). Opening a connection per request would add that to every request, which is the first reason pools exist.

### Keeping one

An open connection costs memory even when idle: the backend's own memory, its caches of catalog data and plans, and, when it runs a query, up to `work_mem` per sort or hash operation. Idle connections are cheap but not free.

Active connections cost more. When the number of busy sessions passes the number of cores, the operating system time-slices them. Each query now takes longer, holds its locks longer and keeps its memory longer. Internal shared structures, such as lock tables and the buffer cache's locks, see more contention. Beyond some point, adding connections *reduces* total throughput. Where that point is depends on the workload, the hardware and the database version, so measure your own system. The shape is consistent: throughput rises, flattens near the core count, then falls.

| Setting | Engine | Default | What it limits |
|---|---|---|---|
| `max_connections` | PostgreSQL | 100 | Concurrent client sessions |
| `max_connections` | MySQL | 151 | Concurrent client sessions |
| `idle_in_transaction_session_timeout` | PostgreSQL | 0 (off) | How long a session may sit idle inside an open transaction |
| Pool `maximumPoolSize` and similar | App driver or framework | Often 10 | Connections per app instance |

SQLite is different. It runs inside your process, so opening a connection is a file open, not a network handshake. Pools matter far less, and the limit you hit is that only one writer can commit at a time.

## Sizing a pool

### Little's law

**Little's law** says that, in a steady state, the average number of items in a system equals the arrival rate times the average time each item spends there. For a pool:

```text
connections busy = transactions per second × seconds each transaction holds a connection
```

If the service runs 3,000 transactions per second and each holds a connection for 4 ms, then on average 3,000 × 0.004 = **12** connections are busy. Traffic is bursty, so you need headroom, but this tells you the order of magnitude. A pool of 15 to 25 is plausible. A pool of 200 is not.

The other bound comes from the database. A widely quoted starting point from the HikariCP project's pool sizing guide is `connections = (core_count × 2) + effective_spindle_count`, where spindles count disks that can seek independently. For an 8-core server with SSDs, that suggests the low tens. Treat it as a starting point for load testing, not a law.

### The total is what matters

The database sees the **sum** of all pools. 12 instances × 10 = 120. Autoscaling to 30 instances makes it 300, without anyone changing a setting. Plan for:

- the maximum instance count, including during deploys, when old and new instances overlap;
- background workers, cron jobs, migrations and admin sessions;
- a few connections reserved for superusers (PostgreSQL keeps `superuser_reserved_connections` free for this).

```anim
{
  "type": "table",
  "title": "Adding up connections across a fleet",
  "columns": ["Source", "Instances", "Pool each", "Total"],
  "frames": [
    { "rows": [["API", "12", "10", "120"]], "highlight": [[0, 3]], "caption": "Twelve API instances with a default pool of 10 already exceed 100." },
    { "rows": [["API", "12", "10", "120"], ["Workers", "4", "10", "40"]], "highlight": [[1, 3]], "caption": "Background workers add 40 more." },
    { "rows": [["API", "12", "10", "120"], ["Workers", "4", "10", "40"], ["Deploy overlap", "12", "10", "120"]], "highlightRows": [2], "caption": "A rolling deploy briefly doubles the API instances." },
    { "rows": [["API", "12", "10", "120"], ["Workers", "4", "10", "40"], ["Deploy overlap", "12", "10", "120"], ["Sum", "-", "-", "280"]], "highlightRows": [3], "caption": "Peak demand is 280 connections against a limit of 100." }
  ]
}
```

Notice that no single pool looks large. The problem only appears when you add them up, and the worst moment is a deploy, not peak traffic.

### Hold connections briefly

Little's law also shows the other lever: hold time. A transaction that calls an external payment API for 300 ms while holding a connection turns a 4 ms hold into 304 ms. At 50 such requests per second that is 15 connections doing nothing. Keep network calls, file uploads and user think-time **outside** transactions. In PostgreSQL, sessions stuck in this state show `idle in transaction` in `pg_stat_activity`, and `idle_in_transaction_session_timeout` can end them.

When the pool is empty, a request waits for a connection. Set an acquire timeout (for example 1 to 2 seconds) so requests fail fast instead of piling up, and alert on pool wait time. That wait is your signal that either hold times grew or the pool is too small.

```mermaid
flowchart TD
    R["Request needs a connection"] --> F{"Free connection in pool?"}
    F -->|yes| U["Use it, return it quickly"]
    F -->|no| W["Wait in the pool queue"]
    W --> T{"Acquire timeout passed?"}
    T -->|no| F
    T -->|yes| E["Fail fast with an error"]
```

Notice that waiting happens in the application, where it is cheap and visible, instead of inside the database, where extra sessions slow everyone down.

## Server-side pooling with PgBouncer

When the sum of app pools is too large for the database, put a **server-side pooler** between them. PgBouncer is a common choice for PostgreSQL. (MySQL setups often use a proxy such as ProxySQL for the same job.) Applications open many cheap client connections to the pooler; the pooler keeps a small number of real server connections and lends them out.

### Pool modes

PgBouncer has three pool modes, which decide *when* a server connection goes back to the shared pool:

| Mode | Server connection is returned | Session features | Typical server connections needed |
|---|---|---|---|
| Session | When the client disconnects | All work | One per connected client |
| Transaction | When each transaction ends | Session state does not carry over | About the number of concurrent transactions |
| Statement | After each statement | Multi-statement transactions are not allowed | Fewest |

**Transaction mode** gives the biggest saving, and it is where the surprises live. Between two of your transactions, your client may be handed a different server connection, and another client may get the one you just used.

```anim
{
  "type": "sequence",
  "title": "Session state in PgBouncer transaction mode",
  "participants": ["Client A", "PgBouncer", "Server conn 1", "Client B"],
  "messages": [
    { "from": "Client A", "to": "PgBouncer", "label": "BEGIN; SET search_path ...", "caption": "Client A starts a transaction and changes a session setting." },
    { "from": "PgBouncer", "to": "Server conn 1", "label": "forward on conn 1", "caption": "PgBouncer lends server connection 1 to A for this transaction." },
    { "from": "Client A", "to": "PgBouncer", "label": "COMMIT", "caption": "A commits. Connection 1 goes back to the pool, setting and all." },
    { "from": "Client B", "to": "PgBouncer", "label": "BEGIN; SELECT ...", "caption": "Client B starts a transaction." },
    { "from": "PgBouncer", "to": "Server conn 1", "label": "forward on conn 1", "caption": "B gets connection 1 and runs with A's search_path." },
    { "from": "Client A", "to": "PgBouncer", "label": "BEGIN; SELECT ...", "caption": "A's next transaction may land on another connection without its setting." }
  ]
}
```

Notice two failures in one picture. Client A loses the state it set, and Client B inherits state it never asked for. Anything that lives in the *session* rather than the transaction is unreliable in transaction mode.

The PgBouncer documentation lists the features that do not work in transaction mode. They include session-level `SET` (use `SET LOCAL` inside the transaction instead), `LISTEN`, session-level advisory locks, `WITH HOLD` cursors, and SQL-level `PREPARE` / `DEALLOCATE`. Check the features page for your version before switching modes.

### Prepared statements through a transaction pooler

A **prepared statement** is parsed (and possibly planned) once on a server connection and then executed many times with different parameters. It lives in that server session. In transaction mode that is a problem: you prepare on server connection 1, and your next transaction may run on connection 2, where the statement does not exist.

How this plays out depends on versions and drivers, so state it carefully:

- **Older PgBouncer versions** did not support prepared statements in transaction mode. Drivers that prepare statements automatically then failed with errors saying a prepared statement does not exist or already exists. The usual fixes were to turn off automatic preparation in the driver, or use session mode.
- **PgBouncer 1.21 and later** can track **protocol-level** named prepared statements in transaction and statement mode, when the `max_prepared_statements` setting is non-zero. PgBouncer then makes sure a statement is prepared on whichever server connection runs it. The setting defaults to 0 (off) in versions 1.21 to 1.23 and to 200 from version 1.24.
- **SQL-level** `PREPARE` and `EXECUTE` statements are still not tracked. Use your driver's protocol-level API instead.

So before enabling transaction pooling, find out three things: your PgBouncer version and its `max_prepared_statements` value, whether your driver prepares statements automatically, and whether your ORM relies on any session state.

### Parameters are not optional

Separately from performance, always send values as **parameters**, never by pasting them into SQL text. Parameters are sent apart from the SQL, so a value such as `'; DROP TABLE users; --` stays a value and cannot change the statement. This is the main defence against SQL injection.

```python
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)")
con.executemany("INSERT INTO users (email) VALUES (?)", [("ana@example.com",), ("bo@example.com",)])

evil = "x' OR '1'='1"
unsafe_sql = f"SELECT count(*) FROM users WHERE email = '{evil}'"   # never do this
print("string pasted:", con.execute(unsafe_sql).fetchone()[0])
print("parameter:    ", con.execute("SELECT count(*) FROM users WHERE email = ?", (evil,)).fetchone()[0])
```

Output:

```text
string pasted: 2
parameter:     0
```

The pasted string turned the filter into "always true" and matched every row. The parameter was compared as a plain string and matched nothing. Placeholders differ by driver: `?` in SQLite, `$1` in PostgreSQL's protocol, `%s` in some Python PostgreSQL drivers.

PostgreSQL also reuses plans for prepared statements in a specific way. By default it plans the first five executions with the actual parameter values (custom plans), then switches to a generic plan if that is not estimated to be much worse. The `plan_cache_mode` setting (PostgreSQL 12 and later) can force one or the other. This matters for skewed data, where one parameter value needs a different plan from another, and for partial indexes (lesson 12).

## ORMs and what they hide

An ORM maps rows to objects. It saves a lot of code, and it hides a lot of queries. The common costs:

- **Lazy loading becomes N+1.** Accessing `order.customer` inside a loop runs one query per order (lesson 14). ORMs offer eager loading (a join, or a second query with `IN`) that you must ask for.
- **Every column, every time.** Loading full objects selects every column, including large text or JSON, and prevents index-only scans.
- **Row-by-row writes.** "Load 10,000 objects, change a field, save each" is 10,000 updates. A single `UPDATE ... WHERE ...` does it in one statement.
- **Unclear transaction scope.** Some frameworks open a transaction per request and hold the connection for the whole request, including slow external calls.
- **Session state assumptions.** Some ORMs or drivers set session parameters or prepare statements, which matters in transaction pooling mode.

```mermaid
flowchart TD
    Q["New data access"] --> S{"Simple CRUD on a few rows?"}
    S -->|yes| O["ORM, with eager loading where needed"]
    S -->|no| R{"Report, bulk write, window function or upsert?"}
    R -->|yes| SQL["Hand-written SQL, still parameterised"]
    R -->|no| B["ORM query builder, check the SQL it emits"]
```

Notice that the choice is per query, not per project. Most teams keep the ORM for everyday reads and writes and drop to SQL for reports, bulk operations and anything the ORM expresses poorly.

Two habits keep an ORM honest. Log the SQL it emits in development and read it. And add a test that counts queries per request for important endpoints, so an N+1 regression fails the build.

## Worked example

Fix the deployment from the opening. Assumptions, all illustrative: an 8-core PostgreSQL server with SSDs; `max_connections = 100`; 12 API instances (24 during deploys) and 4 workers; peak 3,000 transactions per second, average connection hold time 4 ms; checkout requests (50 per second) call a payment API for 300 ms inside a transaction.

**Step 1: compute real demand.** Little's law for normal traffic: 3,000 × 0.004 = **12** busy connections on average. Checkout adds 50 × 0.304 ≈ **15** connections, almost all of them idle inside open transactions. Total average demand is about 27.

**Step 2: cut hold time.** Move the payment call out of the transaction: write the order as `pending`, commit, call the payment API, then update the order in a second short transaction. Checkout now holds a connection for two short transactions, about 8 ms in total, so 50 × 0.008 = **0.4** connections. Demand drops to about 13.

**Step 3: pick a database-side limit.** The HikariCP starting point gives 8 × 2 + 1 = 17, counting the SSD storage as one spindle. Add headroom for bursts: allow **25** server connections for the application.

**Step 4: add a pooler.** Put PgBouncer in transaction mode in front of PostgreSQL with a server pool of 25 for the app database. App instances keep their pools of 10, but now 24 × 10 + 4 × 10 = 280 client connections go to PgBouncer, which handles many client connections cheaply. PostgreSQL sees at most 25 from the app, plus admin and migration sessions, well under 100.

```anim
{
  "type": "graph",
  "title": "Many client connections, few server connections",
  "nodes": [
    { "id": "a1", "label": "API x24", "col": 0, "row": 0 },
    { "id": "w", "label": "Workers x4", "col": 0, "row": 2 },
    { "id": "pb", "label": "PgBouncer", "col": 2, "row": 1 },
    { "id": "db", "label": "PostgreSQL", "col": 4, "row": 1 },
    { "id": "adm", "label": "Admin, migrations", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "a1", "to": "pb", "label": "240 clients" },
    { "from": "w", "to": "pb", "label": "40 clients" },
    { "from": "pb", "to": "db", "label": "25 servers" },
    { "from": "adm", "to": "db", "label": "direct" }
  ],
  "frames": [
    { "active": ["a1", "w", "db"], "edges": [], "status": { "db": "280 needed" }, "caption": "Without a pooler, 280 connections would hit a limit of 100." },
    { "active": ["a1", "w", "pb"], "edges": [["a1", "pb"], ["w", "pb"]], "status": { "pb": "280 clients" }, "caption": "Apps connect to PgBouncer instead; client connections are cheap there." },
    { "active": ["pb", "db"], "edges": [["pb", "db"]], "status": { "db": "25 busy" }, "caption": "PgBouncer lends 25 server connections, one per running transaction." },
    { "active": ["db", "adm"], "edges": [["pb", "db"], ["adm", "db"]], "status": { "db": "under 100" }, "caption": "Admin and migration sessions connect directly and still fit." }
  ]
}
```

Notice that the database's connection count now depends on the pooler setting, not on how many app instances are running. Autoscaling no longer threatens `max_connections`.

**Step 5: check session-state assumptions.** Search the code for session-level `SET`, `LISTEN`, advisory locks and SQL `PREPARE`. Replace a per-session `SET statement_timeout` with `SET LOCAL` inside each transaction, or set it per role with `ALTER ROLE`. Check the PgBouncer version and `max_prepared_statements`, and the driver's automatic preparation setting, so prepared statements work through the pooler.

**Step 6: verify.** Under a load test at peak traffic, watch PgBouncer's client wait time, the number of active server connections, PostgreSQL's `pg_stat_activity` (expect few `idle in transaction` sessions) and p99 latency. Results to look for: no "too many clients" errors during deploys, and lower p99 than with 400 direct connections.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| App-side pool only | Simple, full session features | Total connections grow with instance count | Few app instances, stable fleet size |
| Server-side pooler, session mode | Fewer connection setups; caps per-client fan-in | Little saving if clients stay connected | Clients reconnect often, need session features |
| Server-side pooler, transaction mode | Server connections ≈ concurrent transactions | Session state, `LISTEN` and SQL `PREPARE` do not carry over; prepared statements need PgBouncer 1.21+ with `max_prepared_statements` above 0 | Many app instances, short transactions |
| Larger `max_connections` | Fewer connection errors | More contention and memory; throughput can fall | Only after reducing hold time and adding pooling |
| Dropping below the ORM | Exact, efficient SQL | More code to maintain and test | Reports, bulk writes, complex queries |

Failure modes:

- **Pool exhaustion from slow transactions.** One slow dependency inside a transaction holds connections, the pool empties, and every request waits. Keep external calls outside transactions and set acquire timeouts.
- **Connection storms.** After a database restart, every instance reconnects at once. Pools with gradual ramp-up and jittered retries avoid a thundering herd.
- **State leaking between clients.** In transaction mode, a session-level `SET` on one client affects another.
- **Prepared statement errors after introducing a pooler.** The driver prepares automatically, and the pooler version or configuration does not support it.

## Common mistakes

- **Opening a connection per request:** each request pays handshakes and authentication, and bursts overwhelm the server. Use a pool.
- **Sizing the pool per instance and ignoring the total:** autoscaling and deploys multiply it. Size the sum against what the database can run.
- **Raising `max_connections` to fix "too many clients":** it trades errors for slowdowns under load. Cut hold times and add a pooler first.
- **Holding a transaction open across network calls:** the connection sits idle while others wait. Commit before calling out.
- **Switching to transaction pooling without checking session state:** `SET`, `LISTEN`, advisory locks and prepared statements can break. Audit first, test under load.
- **Trusting the ORM's SQL without reading it:** lazy loading and full-object loads hide N+1 and wide reads. Log queries and count them per request in tests.

## In an interview

Connection pools come up when a design scales out application servers, and in "the database is at 100% CPU with 500 connections" debugging questions.

A strong answer sizes the pool with Little's law (throughput × hold time), bounds it by what the database cores and disks can run, sums pools across the fleet including deploys, keeps transactions short, and adds a server-side pooler in transaction mode with a clear note on session-state and prepared-statement caveats.

Likely follow-ups:

- **"Why not just raise max_connections?"** More active sessions than cores means time-slicing and contention. Throughput can drop while latency rises.
- **"What breaks in PgBouncer transaction mode?"** Session-level settings, `LISTEN`, session advisory locks, `WITH HOLD` cursors and SQL-level `PREPARE`. Protocol-level prepared statements need PgBouncer 1.21 or later with `max_prepared_statements` set.
- **"When would you bypass the ORM?"** Reports, bulk updates, upserts and queries that need window functions or careful index use. Keep them parameterised.

## Practice

1. A service handles 1,200 requests per second. Each request runs one transaction that holds a connection for 15 ms. It runs on 6 instances. How many connections are busy on average, and what pool size per instance would you start with?

> [!TIP]
> **Answer:** 1,200 × 0.015 = 18 busy connections on average across the fleet, so 3 per instance. With headroom for bursts, start with a pool of about 6 to 8 per instance (36 to 48 in total), then check the sum against the database's capacity and load-test.

2. After moving to PgBouncer transaction mode, some requests use the wrong schema. The app runs `SET search_path TO tenant_42` when a request starts. Explain and fix.

> [!TIP]
> **Answer:** The `SET` changes the session on whichever server connection the client had at that moment. Later transactions can run on other server connections, and other clients can inherit this one. Use `SET LOCAL search_path` inside each transaction, or schema-qualify table names.

3. An ORM endpoint loads 500 invoices and calls `invoice.mark_overdue()` on each, which saves each object. What does this cost and what would you write instead?

> [!TIP]
> **Answer:** At least 500 `UPDATE` statements and round trips, possibly plus 500 `SELECT`s if fields are lazy-loaded. Write one statement: `UPDATE invoices SET status = 'overdue' WHERE due_at < now() AND status = 'open'`, with parameters for any user-supplied values.

## Recap

- A connection costs handshakes and authentication to open, a backend process or thread to keep, and contention when active.
- Size pools with Little's law: busy connections = transactions per second × hold time. Bound the total by what the database can run.
- The database sees the sum of all pools, including deploy overlap and workers. Plan for the peak sum.
- Keep transactions short; never hold a connection across an external call.
- A server-side pooler in transaction mode decouples app instance count from database connections, but session state does not carry over.
- Prepared statements live in a server session. Through PgBouncer they need version 1.21 or later with `max_prepared_statements` set, and SQL-level `PREPARE` is not supported.
- Always use parameters. Use the ORM for simple work, read the SQL it emits, and write SQL directly for reports and bulk operations.

## Further reading

- [PgBouncer: features](https://www.pgbouncer.org/features.html): pool modes and the table of session features that do and do not work in each.
- [PgBouncer: configuration](https://www.pgbouncer.org/config.html): `pool_mode`, `default_pool_size` and `max_prepared_statements`, with defaults for the current version.
- [PostgreSQL: Connections and Authentication](https://www.postgresql.org/docs/current/runtime-config-connection.html): `max_connections`, `superuser_reserved_connections` and related settings.
- [PostgreSQL: PREPARE](https://www.postgresql.org/docs/current/sql-prepare.html): prepared statements, custom versus generic plans and `plan_cache_mode`.
- [HikariCP wiki: About Pool Sizing](https://github.com/brettwooldridge/HikariCP/wiki/About-Pool-Sizing): the reasoning behind small pools and the commonly quoted sizing formula.
