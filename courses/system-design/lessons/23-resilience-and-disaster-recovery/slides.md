---
title: "Resilience and disaster recovery"
subtitle: "Survive overload today, recover lost data tomorrow"
---

<!-- layout: title -->
# Resilience and disaster recovery
Load shedding, degradation, backups, RPO, RTO and drills

???
This lesson is about two kinds of bad day. On the first, too much traffic arrives at once. On the second, data or a whole site is lost. We will design for both before they happen.

---

<!-- layout: numbers -->
# A flash sale on a full queue
- **2,000 req/s** service capacity
- **3,000 req/s** arriving for one minute
- **4 s** until queue wait exceeds the 2 s client timeout
- **~0** useful answers after that, at 100% CPU

???
The queue grows by a thousand requests every second. After four seconds, the newest request waits two seconds, which is exactly the client timeout. From then on, a first-in-first-out queue hands workers requests nobody is waiting for. The servers look busy and produce almost nothing useful.

---

<!-- layout: diagram -->
# The whole picture
```mermaid
flowchart LR
    C["Clients"] --> RL["Rate limiter"]
    RL --> LS["Load shedder"]
    LS --> APP["Service"]
    APP --> DB[("Primary DB")]
    DB --> REP[("Replicas")]
    DB --> BK["Backups + log archive"]
```
Left side decides what work to accept. Right side decides what you can rebuild.

???
Think of a restaurant. The rate limiter is the reservation policy. The load shedder is the host who looks at the kitchen. Replicas and backups are separate boxes on purpose, because they protect against different failures.

---

<!-- layout: section -->
# Overload
Why queues make it worse

???
Let's start with the first bad day: more work than capacity.

---

<!-- layout: bullets -->
# Throughput is not goodput
- **Little's law**: in-flight requests = arrival rate × time in system
- 2,000 req/s × 50 ms = **100** requests in flight
- **Goodput** counts answers the caller still wants
- Long FIFO queues keep throughput flat while goodput collapses
- Retries and unbounded queues multiply the overload

???
Little's law tells you how many requests should be in flight. If that number grows while throughput does not, every extra request is just waiting. Goodput is the number that matters to users. Retries without budgets and unbounded queues turn a short spike into a cascading failure.

---

<!-- layout: bullets -->
# Bound waiting time, not just length
- **Queue timeouts**: drop work past the caller's deadline
- **CoDel**: drop when the queue never drains below target delay
- **Adaptive LIFO**: under overload, serve the newest request first
- Return to FIFO when the queue drains

???
The right queue length depends on how slow requests are, so bound time instead. Controlled delay comes from network routers and treats a queue that never empties as a problem. Adaptive last-in-first-out is unfair to old requests, but under overload those callers have probably already given up.

---

<!-- layout: compare -->
# Rate limiting versus load shedding
## Rate limiting
- Protects fairness between clients
- Based on one client's quota
- Acts even when the server is idle
- Returns `429` with `Retry-After`
## Load shedding
- Protects the server's capacity
- Based on live load signals
- Acts only under pressure
- Returns `503` with `Retry-After`

???
A flash sale where every shopper stays under quota still overloads the service, so rate limiting alone is not enough. One scraper using forty percent of capacity on a quiet day is not overload, so shedding alone is not enough either. You need both.

---

<!-- layout: diagram -->
# Shed by criticality
```mermaid
flowchart TD
    R["Request"] --> Q{"Over client quota?"}
    Q -->|"yes"| X["429"]
    Q -->|"no"| L{"Over capacity?"}
    L -->|"no"| S["Serve"]
    L -->|"yes"| P{"Critical?"}
    P -->|"yes"| S
    P -->|"no"| Y["503 early"]
```
Drop prefetch and analytics first, keep checkout and login.

???
Tag every request with a criticality level at the edge and pass it downstream. The cheap per-client check runs first. When the server is over capacity, sheddable work goes first, and critical work like checkout keeps flowing.

---

<!-- layout: statement -->
# A rejection must cost far less than a success
Shed at the gateway, before parsing, authentication or database calls.

???
If you authenticate, parse and query before rejecting, you have spent most of the cost already. Put shedding as early as possible and return a tiny response. Measure the cost of a rejection in load tests.

---

<!-- layout: bullets -->
# Graceful degradation
- **Tier 0**: checkout and login, never degraded
- **Tier 1**: search and details from cache, maybe stale
- **Tier 2**: recommendations and reviews switched off
- **Tier 3**: analytics dropped or queued for later
- Flip tiers with tested kill switches, not deploys

???
Shedding refuses some users. Degradation serves everyone with less. Decide the tiers before the incident, and keep fallbacks cheap: a fallback that hits a cold database can start a second overload.

---

<!-- layout: section -->
# Disaster recovery
RPO, RTO and backups that restore

???
Now the second bad day. Overload ends when traffic drops. Lost data does not come back by itself.

---

<!-- layout: bullets -->
# Two numbers define recovery
- **RPO**: how much data, in time, you can lose
- **RTO**: how long you can be down
- Set both **per scenario**: disk, zone, region, bad delete
- **Replicas are not backups**: they copy deletes in milliseconds

???
Recovery Point Objective is about data. Recovery Time Objective is about downtime. A zone loss and a bad migration are different events and need different mechanisms. Replicas protect against hardware and site failures, never against bad writes.

---

<!-- layout: compare -->
# Fast failover versus undo
## Replicas and standby regions
- Async replica: RPO seconds, RTO minutes
- Sync replica: RPO zero for commits
- Hot standby: RTO minutes, about double cost
- All replicate bad writes
## Backups with log archive
- Nightly snapshot: RPO up to 24 h
- Base backup + WAL: RPO about 1 min
- RTO hours: restore plus replay
- Recover to any second before a mistake

???
These ranges are illustrative. The point is the pattern: everything that fails over fast also replicates mistakes fast. Real designs combine replicas for site failures with point-in-time backups for data failures.

---

<!-- layout: numbers -->
# Worked example: a 2 TB order database
- **83 min** to restore 2 TB at 400 MB/s
- **33 min** to replay 40 GB of WAL at 20 MB/s
- **~8 min** replay with 6-hourly base backups
- **1 h** delayed replica for fast undo

???
The target was a one-hour recovery time. Restoring two terabytes alone takes eighty-three minutes at our assumed speed, so backups cannot meet it. More frequent base backups shrink the replay. A replica delayed by one hour gives a fast undo for mistakes noticed quickly, and the team documents two hours for the rare late case.

---

<!-- layout: bullets -->
# An untested backup is a hope
- Automate weekly restores into an isolated environment
- Verify row counts, checksums and app queries
- Record the **measured** RTO, not the planned one
- Follow **3-2-1**: 3 copies, 2 media, 1 off-site
- Separate account, object lock, keys stored apart

???
Backups fail silently: expired credentials, a missing log segment, keys that lived only on the dead server. A scheduled restore drill is the only proof. Keep backups out of reach of the credentials and scripts that can damage production.

---

<!-- layout: bullets -->
# Drills and chaos engineering
- Failover drills measure real RPO and RTO
- Game days: scenario, hypothesis, abort criteria, observers
- Chaos: define **steady state** as user-facing output
- Hypothesise, inject real events, try to disprove
- Start with a tiny **blast radius** and a stop button

???
A drill turns guesses into numbers. Game days practise the human response as well as the system. Chaos engineering makes it continuous and scientific, but always with a controlled blast radius and agreed abort criteria.

---

<!-- layout: quiz -->
# A team has a sync replica, so RPO is zero. What breaks this?
- A zone outage
- A mistaken `DELETE` that replicates instantly (correct)
- A slow network between zones
- A spike in read traffic

???
The sync replica commits the same bad write, so for logical errors their recovery point is unbounded. Zone outages are exactly what the replica handles well. They still need point-in-time backups.

---

<!-- layout: recap -->
# Recap
- Long queues under overload serve dead requests: bound wait time
- Rate limit per client, shed on server capacity, by criticality
- Degrade optional features through tested kill switches
- Set RPO and RTO per scenario; replicas are not backups
- Restore on a schedule and record measured RTO
- Drill and experiment with a small blast radius

???
Overload and disaster both need designs made in advance. Protect goodput with shedding and degradation. Protect data with backups you have actually restored, and prove your numbers with drills.
