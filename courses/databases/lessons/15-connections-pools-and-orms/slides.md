---
title: "Connections, pools and ORMs"
subtitle: "Module 3: Indexes and query performance"
---

<!-- layout: title -->
# Connections, pools and ORMs
More connections is not more throughput.

???
The last lesson in this module moves from queries to the connections that carry them. We size pools with Little's law, see what a server-side pooler changes, handle prepared statements carefully, and look at what ORMs hide.

---

<!-- layout: numbers -->
# A deploy that ran out of connections
- **12 instances × 10** = 120 connections
- **100** PostgreSQL default `max_connections`
- **24 instances** during a rolling deploy
- **400 active** sessions on 8 cores after raising the limit

???
No single pool looked big. Together they passed the server limit, and a deploy doubled them. Raising the limit traded errors for a slowdown, because four hundred busy sessions fought over eight cores.

---

<!-- layout: diagram -->
# Each layer narrows
```mermaid
flowchart LR
    T["Hundreds of app threads"] --> P["App pools"]
    P --> B["Pooler, optional"]
    B --> DB["Tens of busy sessions"]
    DB --> C["8 cores"]
```
Wait in the app, not inside the database.

???
Threads share pooled connections, which share a few cores. The goal is to keep cores busy with useful work. Extra sessions beyond that just wait inside the database, where waiting costs memory and contention.

---

<!-- layout: bullets -->
# What a connection costs
- Open: TCP, often **TLS**, authentication
- PostgreSQL starts a **process** per connection; MySQL a thread
- Idle: memory and caches per backend
- Active beyond core count: **contention**, falling throughput

???
Opening a connection takes several round trips, which is why we pool. Keeping one costs memory. And when more sessions are active than the cores can run, each query takes longer and holds locks longer, so total throughput can drop.

---

<!-- layout: code -->
# Little's law for pools
```text
busy connections = transactions/s × hold time (s)

3,000 tx/s × 0.004 s = 12 busy connections
  checkout: 50 tx/s × 0.304 s = 15 more, mostly idle

starting point (HikariCP guide):
  connections = cores × 2 + effective spindles
  8 × 2 + 1 = 17
```

???
Little's law tells you how many connections are busy on average. Here it is twelve, not hundreds. The HikariCP guide offers a starting point from the database side. Both are starting points for a load test, not final answers.

---

<!-- layout: anim -->
# The database sees the sum

```anim
{
  "type": "table",
  "title": "Connections across the fleet",
  "columns": ["Source", "Instances", "Pool", "Total"],
  "frames": [
    { "rows": [["API", "12", "10", "120"]], "highlight": [[0, 3]], "caption": "The API alone already passes 100." },
    { "rows": [["API", "12", "10", "120"], ["Workers", "4", "10", "40"]], "highlight": [[1, 3]], "caption": "Workers add 40." },
    { "rows": [["API", "12", "10", "120"], ["Workers", "4", "10", "40"], ["Deploy overlap", "12", "10", "120"], ["Sum", "-", "-", "280"]], "highlightRows": [3], "caption": "A deploy pushes the peak to 280." }
  ]
}
```

???
Twelve API instances with ten connections each already exceed the limit of one hundred. Workers add forty more. During a rolling deploy, old and new instances overlap, and the peak demand reaches two hundred eighty.

---

<!-- layout: compare -->
# Hold time is the other lever
## Payment call inside the transaction
- 304 ms per checkout hold
- 50/s × 0.304 s ≈ 15 connections
- Mostly `idle in transaction`
## Payment call outside
- Two short transactions, ~8 ms
- 50/s × 0.008 s ≈ 0.4 connections
- Same work, fewer connections

???
Holding a connection while you wait on an external service wastes it. Commit a pending order, call the payment provider, then update the order in a second short transaction. The connection count for checkout drops from fifteen to under one.

---

<!-- layout: section -->
# Server-side pooling
Many cheap client connections, few real server connections.

???
When the sum of pools is too big, put a pooler like PgBouncer in front of PostgreSQL. MySQL setups often use a proxy such as ProxySQL. The pooler lends a small set of server connections to many clients.

---

<!-- layout: bullets -->
# PgBouncer pool modes
- **Session**: server connection held until the client leaves
- **Transaction**: returned after each transaction
- **Statement**: returned after each statement; no multi-statement transactions
- Transaction mode saves most, and changes session behaviour

???
The mode decides when a server connection goes back to the pool. Session mode keeps every feature but saves little. Transaction mode needs only about as many server connections as concurrent transactions, but your session is no longer yours between transactions.

---

<!-- layout: anim -->
# Session state in transaction mode

```anim
{
  "type": "sequence",
  "title": "A SET leaks to another client",
  "participants": ["Client A", "PgBouncer", "Server conn 1", "Client B"],
  "messages": [
    { "from": "Client A", "to": "PgBouncer", "label": "BEGIN; SET search_path ...", "caption": "A changes a session setting inside a transaction." },
    { "from": "PgBouncer", "to": "Server conn 1", "label": "forward on conn 1", "caption": "A runs on server connection 1." },
    { "from": "Client A", "to": "PgBouncer", "label": "COMMIT", "caption": "Connection 1 returns to the pool with A's setting." },
    { "from": "Client B", "to": "PgBouncer", "label": "BEGIN; SELECT ...", "caption": "B starts a transaction." },
    { "from": "PgBouncer", "to": "Server conn 1", "label": "forward on conn 1", "caption": "B inherits A's search_path." }
  ]
}
```

???
Client A sets the search path with a plain SET, which changes the server session. After commit, that server connection goes back to the pool still carrying the setting. Client B gets it next and runs with A's search path. Meanwhile A's next transaction may land elsewhere without it. Use SET LOCAL inside the transaction instead.

---

<!-- layout: bullets -->
# Not reliable in transaction mode
- Session-level `SET`: use `SET LOCAL`
- `LISTEN` and session advisory locks
- `WITH HOLD` cursors
- SQL-level `PREPARE` and `DEALLOCATE`
- Check the PgBouncer features page for your version

???
Anything that lives in the session rather than the transaction is unreliable once server connections are shared per transaction. The PgBouncer documentation keeps the authoritative list, so check it for the version you run.

---

<!-- layout: compare -->
# Prepared statements through PgBouncer
## Older versions
- Not supported in transaction mode
- Driver auto-prepare caused errors
- Fix: disable auto-prepare or use session mode
## 1.21 and later
- Tracks protocol-level named statements
- Needs `max_prepared_statements` set non-zero
- SQL-level `PREPARE` still not tracked

???
A prepared statement lives in one server session, which is exactly what transaction mode shares. Recent PgBouncer versions can track protocol-level prepared statements when configured. Check your version, its setting, and whether your driver prepares automatically.

---

<!-- layout: code -->
# Always use parameters
```python
evil = "x' OR '1'='1"
con.execute(f"SELECT count(*) FROM users "
            f"WHERE email = '{evil}'")      # 2 rows: injected
con.execute("SELECT count(*) FROM users "
            "WHERE email = ?", (evil,))     # 0 rows: safe
```

???
Pasting a value into SQL text lets the value change the statement. Here it turned the filter into always true. A parameter is sent separately and compared as plain data. This is the lesson's runnable SQLite example.

---

<!-- layout: diagram -->
# ORM or SQL?
```mermaid
flowchart TD
    Q["New query"] --> S{"Simple CRUD?"}
    S -->|yes| O["ORM with eager loading"]
    S -->|no| R{"Report, bulk or upsert?"}
    R -->|yes| SQL["Hand-written SQL"]
    R -->|no| B["Query builder, read its SQL"]
```
Decide per query, not per project.

???
ORMs hide lazy-loading N plus one queries, full-row selects and row-by-row writes. Keep the ORM for everyday work with eager loading where needed. Write SQL for reports, bulk updates and upserts, and keep it parameterised.

---

<!-- layout: numbers -->
# Worked example: after the fix
- **280** client connections to PgBouncer
- **25** server connections for the app
- **~13** busy connections on average at peak
- **0** "too many clients" errors during deploys

???
Moving the payment call out of the transaction cut demand to about thirteen busy connections. PgBouncer in transaction mode accepts all the client connections and uses twenty-five server connections. The database limit no longer depends on how many instances are running.

---

<!-- layout: quiz -->
# 2,000 tx/s, each holding a connection for 10 ms. How many busy on average?
- 2
- 20 (correct)
- 200
- 2,000

???
Little's law: two thousand per second times one hundredth of a second is twenty connections busy on average. Size the pool with some headroom above that, then check the total against the database.

---

<!-- layout: recap -->
# Recap
- Pools: **busy = rate × hold time**; bound by database cores
- The database sees the **sum** of pools, including deploys
- Keep transactions **short**; no external calls inside
- Transaction pooling drops **session state**; check prepared statements
- Parameters always; read the SQL your **ORM** emits

???
That closes the performance module. You can now find why a query is slow, design the indexes it needs, read its plan, fix its shape and keep the connections that carry it under control. The checkpoint pulls these together.
