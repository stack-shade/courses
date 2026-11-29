---
theme: default
title: "Data models and transactions"
info: "StackShade · System Design · Lesson 06"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/06-data-models-and-transactions.md
---

# Data models and transactions

Shape your data, then protect it under concurrency

StackShade · System Design · Lesson 06

<!-- Say: Data models and transaction guarantees are among the hardest decisions to reverse. Every line of code and every stored byte depends on them. -->

---

# The seat sold twice

<v-clicks>

- Concert = one document with a seats array
- Two fans click the last front-row seat 10 ms apart
- Both read "free", both write "sold"
- Later: venue renames break nested copies in reports

</v-clicks>

<!-- Say: Two failures from week-one decisions: a race no transaction protected, and duplicated data that drifted out of sync. -->

---

# Five data models

| Model | Access | Good fit |
|---|---|---|
| Relational | Rows, joins, SQL | Orders, accounts, inventory |
| Document | Whole aggregate | Catalogs, profiles |
| Key-value | One value by key | Sessions, URL mappings |
| Wide-column | Partition + sorted range | Time series, inboxes |
| Graph | Traversals | Social graphs, fraud rings |

<!-- Say: Each model makes some operations efficient and others painful. Many systems use more than one, which is called polyglot persistence. -->

---

# Normalize vs denormalize

- **Normalize:** each fact once, referenced by ID (1NF, 2NF, 3NF)
- **Denormalize:** copy data for faster reads
- Denormalize hot read paths whose copied data rarely changes
- Always know who updates the copies

<!-- Say: Normalization makes updates cheap and keeps one source of truth. Denormalization trades write fan-out and drift risk for read speed. -->

---

# URL shortener schema

```mermaid
erDiagram
    USERS ||--o{ LINKS : owns
    LINKS ||--o{ CLICK_HOURLY : aggregates
    USERS {
        bigint id PK
        text email UK
    }
    LINKS {
        text code PK
        bigint owner_id FK
        text long_url
    }
    CLICK_HOURLY {
        text code FK
        timestamp hour
        bigint clicks
    }
```

<!-- Say: Each fact lives in one table, and clicks are pre-aggregated per hour, the dominant-term decision from lesson three. -->

---

# ACID

<v-clicks>

- **Atomicity:** all or nothing (log / undo)
- **Consistency:** valid state to valid state (constraints + your code)
- **Isolation:** concurrent txns don't interfere beyond the level allows
- **Durability:** committed data survives crashes (log flush + replication)

</v-clicks>

ACID "C" ≠ CAP "C" ≠ replication consistency.

<!-- Say: Same word, different meanings. ACID consistency is about invariants, not replicas. -->

---

# Anomalies

- **Dirty read:** read uncommitted data
- **Non-repeatable read:** same row, new value
- **Phantom:** same query, new rows
- **Lost update:** read-modify-write overwrites another write
- **Write skew:** each txn writes a different row; together they break an invariant

<!-- Say: Learn these five by name. Every isolation level is defined by which ones it allows. -->

---

# Write skew: zero admins

```mermaid
sequenceDiagram
    participant A as Txn Ana
    participant DB
    participant B as Txn Ben
    A->>DB: count admins
    DB-->>A: 2
    B->>DB: count admins
    DB-->>B: 2
    A->>DB: demote Ana
    B->>DB: demote Ben
    A->>DB: COMMIT ok
    B->>DB: COMMIT ok
```

<!-- Say: They write different rows, so snapshot isolation sees no conflict. Both commit, and the team has zero admins. Only serializable, or locking the rows read, catches this. -->

---

# Isolation levels

| Level | Dirty | Non-rep. | Phantom | Lost upd. | Skew |
|---|---|---|---|---|---|
| Read uncommitted | ✗ | ✗ | ✗ | ✗ | ✗ |
| Read committed | ✓ | ✗ | ✗ | ✗ | ✗ |
| Snapshot | ✓ | ✓ | ✓ reads | ✓ usually | ✗ |
| Serializable | ✓ | ✓ | ✓ | ✓ | ✓ |

✓ prevented · ✗ possible

<!-- Say: Read this table left to right. Each stronger level prevents more anomalies and costs more coordination. -->

---

# Names lie

- ANSI *Repeatable Read* allows phantoms
- PostgreSQL: default Read Committed; *Repeatable Read* = snapshot; *Serializable* = SSI
- MySQL InnoDB: default Repeatable Read; plain read-modify-write can still lose updates

Read the docs. Test.

<!-- Say: The same level name means different guarantees in different databases. This causes real production bugs. -->

---

# Fixes short of serializable

- Atomic update: `SET n = n + 1`
- `SELECT ... FOR UPDATE`
- Compare-and-set on a version column
- Unique constraint: `PRIMARY KEY (event_id, seat)`
- Or serializable + application retry

<!-- Say: The unique constraint is the simplest fix for the double-sold seat. The database itself refuses the second insert. -->

---

# Worked example: the wallet

Balance $30.00, two $20.00 purchases 3 ms apart, Read Committed

<v-clicks>

- Both read 3000 cents, both write 1000 → lost update
- Fix: `UPDATE wallets SET balance = balance - 2000 WHERE user_id = 42 AND balance >= 2000`
- Check rows affected: second request gets 0, fails cleanly

</v-clicks>

<!-- Say: One atomic statement with a guard condition. Store money as integer cents, never floating point. -->

---

# Choosing a model

1. List queries and their rates
2. List invariants that must never break
3. Multi-row invariants or ad hoc queries → relational
4. Single aggregate by key → document / key-value
5. Huge append writes by partition + time → wide-column
6. Multi-hop traversals → graph

<!-- Say: Work from access patterns, not fashion. For the URL shortener, relational with a cache wins, with key-value noted as a future migration. -->

---

# Common mistakes

- Choosing by popularity
- Trusting isolation level names
- Read-modify-write in app code
- Uniqueness checked in app code
- Early denormalization
- Money as float

<!-- Say: Any one of these can cause silent data corruption that only shows up months later. -->

---

# Recap

- Model from access patterns and invariants
- Normalize by default; denormalize deliberately
- ACID via logs, locks or MVCC, and your code
- Know the five anomalies and which level stops each
- Constraints and atomic updates are cheap fixes

<!-- Say: You can now pick a model and an isolation level and defend both. -->

---

# Next: Storage engine internals

[Lesson 07 →](../lessons/07-storage-engine-internals.md) · [Lab 03](../labs/03-indexes-and-query-plans.md)

<!-- Say: Next we open the database and see how logs, B-trees and LSM-trees deliver these guarantees. -->
