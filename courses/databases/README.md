# Databases in Depth: From SQL to Storage Engines

Model data well, write fast queries, keep it correct under concurrency, and know how the engine works underneath.

This is the companion classroom for the StackShade databases series. It starts with what a database gives you that files cannot, moves through SQL and schema design to indexes, query plans and transactions, then opens the engine: pages, B-trees, LSM trees, the write-ahead log and MVCC. It ends with replication, sharding, operations and how to choose a database. Every lesson starts from a concrete problem, builds a mental model, shows the mechanism, works through real numbers, and ends with the trade-offs and failure modes that matter in production and in interviews.

## Who this course is for

- Developers who use databases through an ORM and want to understand them properly.
- Students taking or revising a databases course.
- Backend engineers preparing for interviews.

You should be comfortable writing small programs in any language. No prior SQL is required; Module 1 starts from the beginning. The labs need Python 3.10 or newer and nothing else, because SQLite ships with Python. The projects use PostgreSQL, which you can run in Docker or install from a package; each project README gives the setup options.

By the end you will be able to:

- write correct SQL with joins, aggregates, CTEs and window functions;
- design schemas that stay correct and easy to change;
- read query plans and fix slow queries with the right indexes;
- choose isolation levels and avoid concurrency bugs;
- explain how B-trees, LSM trees, MVCC and the WAL work;
- replicate, partition and operate databases safely;
- choose between relational and other data models.

## How the course is organised

The course has six modules and 30 lessons, about 36 hours in total including labs and projects. Each module ends with a checkpoint. Around the lessons sit four kinds of practice:

| Type | What it is | Where |
|---|---|---|
| Lesson | A 2,500–3,500 word article, a slide deck and a short quiz | `lessons/NN-slug/` |
| Case study | A full database design for a realistic problem, in interview order, with a slide deck | `case-studies/NN-slug/` |
| Lab | A small Python program using the built-in `sqlite3` module or plain data structures, plus "break it" experiments | `labs/NN-slug/` |
| Project | A multi-day build with milestones and a rubric of measurable checks | `projects/<slug>/` |
| Checkpoint | 10–12 questions across a module plus one design prompt with a rubric | `checkpoints/` |

The [glossary](glossary.json) defines the course's key terms and names the lesson that teaches each one.

```mermaid
flowchart LR
    A["Lesson article"] --> B["Quiz"]
    B --> C["Lab"]
    C --> D["Case study"]
    D --> E["Checkpoint"]
    E --> F["Project"]
```

A typical path through one topic: read the lesson, take its quiz, run the lab that measures it, then see it used inside a complete case study. Checkpoints close each module, and projects tie several modules together.

## Modules and lessons

### Module 1: SQL foundations

What a database gives you and how to ask it questions.

| # | Lesson | What you learn |
|---|---|---|
| 1 | [What a database does](lessons/01-what-a-database-does/index.md) | Durability, concurrency, queries and integrity: what you get from a database that files cannot give you. |
| 2 | [The relational model and SQL basics](lessons/02-relational-model-and-sql-basics/index.md) | Tables, rows, keys, NULL and the SELECT statement from FROM to ORDER BY. |
| 3 | [Joins and aggregation](lessons/03-joins-and-aggregation/index.md) | Inner and outer joins, GROUP BY, HAVING and the mistakes that double-count rows. |
| 4 | [Subqueries, CTEs and window functions](lessons/04-subqueries-ctes-and-window-functions/index.md) | Subqueries, common table expressions, recursive queries and window functions for rankings and running totals. |
| 5 | [Writing data and constraints](lessons/05-writing-data-and-constraints/index.md) | INSERT, UPDATE, DELETE, upserts, RETURNING and constraints that protect data. |

Checkpoint: [`checkpoint-01`](checkpoints/checkpoint-01.json)

### Module 2: Schema design

Turn requirements into tables that stay correct, fast and easy to change.

| # | Lesson | What you learn |
|---|---|---|
| 6 | [Data modeling](lessons/06-data-modeling/index.md) | Entities, relationships, cardinality and turning requirements into an ER diagram. |
| 7 | [Normalization and denormalization](lessons/07-normalization-and-denormalization/index.md) | Functional dependencies, normal forms, update anomalies and when to denormalize on purpose. |
| 8 | [Data types and keys](lessons/08-data-types-and-keys/index.md) | Choosing types, surrogate versus natural keys, UUIDs versus sequences, time zones and money. |
| 9 | [Common modeling patterns](lessons/09-common-modeling-patterns/index.md) | Many-to-many, hierarchies, polymorphism, soft deletes, audit history and multi-tenancy. |
| 10 | [Schema migrations](lessons/10-schema-migrations/index.md) | Versioned migrations, backward-compatible changes and expand-and-contract rollouts. |

Checkpoint: [`checkpoint-02`](checkpoints/checkpoint-02.json)

### Module 3: Indexes and query performance

Find out why a query is slow and make it fast.

| # | Lesson | What you learn |
|---|---|---|
| 11 | [How indexes work](lessons/11-how-indexes-work/index.md) | What an index is, B-tree lookups and range scans, and the write cost of every index. |
| 12 | [Index design](lessons/12-index-design/index.md) | Composite column order, covering, partial and expression indexes, and index-only scans. |
| 13 | [Query planning and EXPLAIN](lessons/13-query-planning-and-explain/index.md) | How the planner uses statistics and costs, scan and join methods, and reading EXPLAIN output. |
| 14 | [Query optimization patterns](lessons/14-query-optimization-patterns/index.md) | N+1 queries, keyset pagination, sargable predicates, batching and rewriting slow queries. |
| 15 | [Connections, pools and ORMs](lessons/15-connections-pools-and-orms/index.md) | Connection costs, pooling, prepared statements, ORMs and what they hide. |

Checkpoint: [`checkpoint-03`](checkpoints/checkpoint-03.json)

### Module 4: Transactions and concurrency

Keep data correct when many users change it at once.

| # | Lesson | What you learn |
|---|---|---|
| 16 | [Transactions and ACID](lessons/16-transactions-and-acid/index.md) | Atomicity, consistency, isolation and durability, with what each one does and does not promise. |
| 17 | [Isolation levels and anomalies](lessons/17-isolation-levels-and-anomalies/index.md) | Dirty reads, non-repeatable reads, phantoms, lost updates and write skew, and the levels that prevent them. |
| 18 | [Locking and deadlocks](lessons/18-locking-and-deadlocks/index.md) | Row and table locks, SELECT FOR UPDATE, optimistic concurrency and deadlock detection. |
| 19 | [Multi-version concurrency control](lessons/19-mvcc/index.md) | Row versions, snapshots, visibility rules and the cleanup they need. |
| 20 | [Write-ahead logging and recovery](lessons/20-write-ahead-logging-and-recovery/index.md) | The WAL, fsync, checkpoints and crash recovery. |

Checkpoint: [`checkpoint-04`](checkpoints/checkpoint-04.json)

### Module 5: Storage engines and internals

How databases lay out, cache and organise data on disk.

| # | Lesson | What you learn |
|---|---|---|
| 21 | [Pages, buffers and storage layout](lessons/21-pages-buffers-and-storage-layout/index.md) | Pages, heap files, row layout, the buffer pool and why sequential I/O wins. |
| 22 | [B-trees in depth](lessons/22-b-trees-in-depth/index.md) | Node layout, fan-out, splits and merges, and why B-tree height stays small. |
| 23 | [LSM trees and compaction](lessons/23-lsm-trees-and-compaction/index.md) | Memtables, SSTables, Bloom filters, compaction strategies and read, write and space amplification. |
| 24 | [Column stores and analytics](lessons/24-column-stores-and-analytics/index.md) | Columnar layout, compression, vectorised execution and OLTP versus OLAP. |
| 25 | [Inside a relational database](lessons/25-inside-a-relational-database/index.md) | A tour of a real engine: processes, memory, vacuum, large values and system catalogs. |

Checkpoint: [`checkpoint-05`](checkpoints/checkpoint-05.json)

### Module 6: Scaling and beyond SQL

Replicate, partition, operate and choose databases.

| # | Lesson | What you learn |
|---|---|---|
| 26 | [Replication and high availability](lessons/26-replication-and-high-availability/index.md) | Physical and logical replication, sync versus async, lag, failover and read replicas. |
| 27 | [Partitioning and sharding](lessons/27-partitioning-and-sharding/index.md) | Table partitioning, shard keys, hot spots, cross-shard queries and resharding. |
| 28 | [NoSQL data models](lessons/28-nosql-data-models/index.md) | Document, key-value, wide-column and graph models and the access patterns they serve. |
| 29 | [Search, time-series and vector databases](lessons/29-search-time-series-and-vector-databases/index.md) | Inverted indexes, time-series storage and retention, and vector similarity search. |
| 30 | [Operations and choosing a database](lessons/30-operations-and-choosing-a-database/index.md) | Backups and restores, point-in-time recovery, upgrades, monitoring and a framework for choosing a database. |

Checkpoint: [`checkpoint-06`](checkpoints/checkpoint-06.json)

## Case studies

| # | Case study | Level | Take it after |
|---|---|---|---|
| 01 | [Design an e-commerce database schema](case-studies/01-e-commerce-schema/index.md) | Beginner | Lesson 9: Common modeling patterns |
| 02 | [Design a multi-tenant SaaS database](case-studies/02-multi-tenant-saas-database/index.md) | Intermediate | Lesson 10: Schema migrations |
| 03 | [Investigate a slow query](case-studies/03-slow-query-investigation/index.md) | Intermediate | Lesson 14: Query optimization patterns |
| 04 | [Design inventory that never oversells](case-studies/04-inventory-without-overselling/index.md) | Intermediate | Lesson 18: Locking and deadlocks |
| 05 | [Design an analytics warehouse](case-studies/05-analytics-warehouse/index.md) | Advanced | Lesson 24: Column stores and analytics |
| 06 | [Migrate a billion-row table without downtime](case-studies/06-large-table-migration/index.md) | Advanced | Lesson 25: Inside a relational database |
| 07 | [Shard a growing database](case-studies/07-sharding-a-growing-database/index.md) | Advanced | Lesson 27: Partitioning and sharding |
| 08 | [Design a global leaderboard](case-studies/08-global-leaderboard/index.md) | Advanced | Lesson 29: Search, time-series and vector databases |

## Labs

Every lab runs on Python 3.10 or newer with the standard library only. The SQL labs use Python's built-in `sqlite3` module, so there is nothing to install: no database server, no Docker, no packages. The internals labs (deadlocks, MVCC, WAL, B-tree, LSM tree) build the mechanism itself in plain Python.

| # | Lab | Take it after |
|---|---|---|
| 01 | [SQL joins with SQLite](labs/01-sql-joins-with-sqlite/README.md) | Lesson 3: Joins and aggregation |
| 02 | [Window functions in practice](labs/02-window-functions/README.md) | Lesson 4: Subqueries, CTEs and window functions |
| 03 | [Indexes and query plans](labs/03-indexes-and-query-plans/README.md) | Lesson 13: Query planning and EXPLAIN |
| 04 | [Keyset versus offset pagination](labs/04-keyset-pagination/README.md) | Lesson 14: Query optimization patterns |
| 05 | [Reproduce isolation anomalies](labs/05-isolation-anomalies/README.md) | Lesson 17: Isolation levels and anomalies |
| 06 | [Deadlock detection](labs/06-deadlock-detection/README.md) | Lesson 18: Locking and deadlocks |
| 07 | [MVCC from scratch](labs/07-mvcc-from-scratch/README.md) | Lesson 19: Multi-version concurrency control |
| 08 | [WAL and crash recovery](labs/08-wal-and-crash-recovery/README.md) | Lesson 20: Write-ahead logging and recovery |
| 09 | [A B-tree from scratch](labs/09-b-tree-from-scratch/README.md) | Lesson 22: B-trees in depth |
| 10 | [An LSM tree from scratch](labs/10-lsm-tree-from-scratch/README.md) | Lesson 23: LSM trees and compaction |

## Projects

| Project | Level | Take it after |
|---|---|---|
| [Design a schema and its migrations](projects/schema-and-migrations/README.md) | Foundation | Lesson 10: Schema migrations |
| [Run a query performance audit](projects/query-performance-audit/README.md) | Intermediate | Lesson 15: Connections, pools and ORMs |
| [Build a durable key-value store](projects/key-value-store/README.md) | Advanced | Lesson 23: LSM trees and compaction |
| [Design and operate the database for a real app](projects/database-for-a-real-app/README.md) | Capstone | Lesson 30: Operations and choosing a database |

## How to use each part

### Lessons

Each lesson follows the same order: why it matters, a mental model, two to five topic sections, a worked example, a trade-offs table, common mistakes, an interview section, practice exercises with hidden answers, a recap and further reading. Read the mental model first even if you know the topic; later sections build on it. Type the SQL examples into SQLite or PostgreSQL yourself rather than only reading them. Try each practice exercise before you open its answer. Then take the quiz in `quiz.json`; every answer has an explanation, so a wrong answer is still useful.

### Case studies

Case studies follow the order of a real design interview: problem, requirements, estimates, API, data model, high-level design, deep dives, bottlenecks, trade-offs, evolution at 10× and 100×, and a timed 45-minute walkthrough. Before reading one, give yourself 30 minutes to sketch your own tables, keys and indexes from the problem statement alone. Then compare: the differences teach more than the reading.

### Labs

Labs are short Python programs that run in seconds and print readable tables. Each README lists exact commands with the output they produce, then "break it" experiments that show a failure mode, then questions with solution notes. Check your Python and its bundled SQLite version first:

```bash
python3 --version
python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
```

Then open a lab folder, read its README and run the command it gives. Predict the result before you run each command. Changing one flag at a time and writing down what moved is the point of the lab.

### Projects

Projects are larger: 10 to 20 hours each. Each has a brief, setup options, requirements, milestones with time estimates, deliverables and a rubric table you can use to grade yourself or a peer. The rubrics ask for evidence, not opinions: query timings before and after, plans, restore drills and crash tests.

The projects use PostgreSQL. You can run it in Docker (for example `docker run --name pg -e POSTGRES_PASSWORD=devpass -p 5432:5432 -d postgres:16`) or install it from your system's package manager; the schema project also allows SQLite, and the key-value store project needs no database server at all. The four projects grow in scope: design and evolve a schema, tune a slow workload, build a storage engine with a crash test harness, then design and operate a production-style database with replication, point-in-time recovery, monitoring and a design document.

### Checkpoints

Take the checkpoint at the end of each module. Score the multiple-choice part, then spend 30–45 minutes on the design prompt and grade it against its rubric. If you miss several questions on one lesson, reread its mental model and worked example.

## Presenting the slides

Every lesson and case study has a `slides.md` deck written for recording or teaching live. Slides are separated by `---` lines. Each slide begins with a layout directive such as `<!-- layout: diagram -->`, and its speaker notes follow a `???` line at the end of the slide. Some slides use the `anim` layout, which steps through an animation of a mechanism such as a B-tree split or a lock queue. Lesson decks have 15–19 slides and case-study decks 12–16, which fits a 10–20 minute video.

- **In the browser:** the course website renders each deck in a presenter view with the layouts and animations applied and the notes shown to the presenter only. Open any lesson on https://stack-shade.github.io/courses/databases/ and choose **Slides**; press `?` for the keyboard shortcuts.
- **As PowerPoint:** the site build generates a `.pptx` from each `slides.md`. Generated files are build artifacts and are not committed.
- **Without tooling:** `slides.md` is plain Markdown. You can present from any Markdown viewer and read the notes from the `???` sections.

Tips for presenting: the notes are written as what you say, so read them aloud once before recording. Diagram and animation slides carry the explanation, so slow down on them. Quiz slides mark the right option with `(correct)`; pause before revealing it.

## Contributing and checking content

The file format is defined in [the content format](../../shared/standards/content-format.md), and `course.json` is the single source of truth for slugs, titles and order. Before submitting a change, run the validator from the repository root:

```bash
python3 scripts/validate-content.py --course databases
```

It reports missing files as warnings and structural problems in existing files as errors.
