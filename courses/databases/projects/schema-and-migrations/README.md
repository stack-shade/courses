---
title: "Design a schema and its migrations"
slug: "schema-and-migrations"
level: "foundation"
afterLesson: "10-schema-migrations"
summary: "Design the schema for a real app, write versioned migrations, and evolve it three times without breaking the code that is already running."
estimatedHours: 10
status: "review"
---

## Brief

You are the first backend engineer on a small product. The founders have written down what the app must do, and nobody has designed the database yet. Your job is to turn those requirements into a schema that keeps the data correct, then prove you can change that schema safely while an older version of the app keeps running against it.

Pick one of these apps, or propose your own of similar size (at least eight tables once modelled):

- **A clinic booking app.** Clinics have practitioners, practitioners have weekly availability, patients book appointments, appointments can be cancelled or rescheduled, and no practitioner can be double-booked.
- **A library lending app.** Branches hold copies of titles, members borrow and return copies, members can place holds, and overdue fines accrue per day.
- **A small marketplace.** Sellers list items with variants and stock, buyers place orders with several lines, orders move through a fixed set of states, and the price at the time of purchase is kept forever.

The point is not the app. It is the full loop from Module 2: requirements, an entity-relationship design, normalisation, types and keys, constraints, then migrations that change a live schema without downtime.

Read first: [Data modeling](../../lessons/06-data-modeling/index.md), [Normalization and denormalization](../../lessons/07-normalization-and-denormalization/index.md), [Data types and keys](../../lessons/08-data-types-and-keys/index.md), [Common modeling patterns](../../lessons/09-common-modeling-patterns/index.md) and [Schema migrations](../../lessons/10-schema-migrations/index.md). The [e-commerce schema case study](../../case-studies/01-e-commerce-schema/index.md) is a good model for the marketplace option.

### Setup options

Use **PostgreSQL** (version 14 or newer) if you can. It enforces more rules in the schema and makes the migration exercises realistic. **SQLite** is allowed for this project; the limits are listed below.

| Option | How | Notes |
|---|---|---|
| PostgreSQL in Docker | `docker run --name pg -e POSTGRES_PASSWORD=devpass -p 5432:5432 -d postgres:16`, then `docker exec -it pg psql -U postgres` | Nothing installed on the host except Docker. Delete with `docker rm -f pg`. |
| PostgreSQL from a package | Debian or Ubuntu: `sudo apt install postgresql`. macOS with Homebrew: `brew install postgresql@16` then `brew services start postgresql@16`. Windows: the installer linked from the official download page. | Package versions differ by distribution; check with `psql --version`. |
| SQLite | Python's built-in `sqlite3` module, or the `sqlite3` command-line shell | Run `PRAGMA foreign_keys = ON;` on every connection, or foreign keys are not enforced. `ALTER TABLE` supports only a few changes (add column; rename column from 3.25; drop column from 3.35); most other changes need the table-rebuild procedure from the SQLite docs. |

If you choose SQLite, say so in your write-up and explain how each migration would differ on PostgreSQL.

## Requirements

Schema:

- At least eight tables, in third normal form unless you write down a deliberate denormalisation and how the copy stays in sync.
- Every table has a primary key. Write one sentence per table on why you chose a surrogate key (sequence or UUID) or a natural key.
- Every business rule you can enforce in the schema is enforced there: `NOT NULL`, `UNIQUE`, `CHECK`, foreign keys with a chosen `ON DELETE` behaviour, and at least one rule that needs more than a single-column check. Examples: "no overlapping appointments for one practitioner" (an exclusion constraint on PostgreSQL), "at most one active hold per member and title" (a partial unique index), or "an order line's quantity is positive".
- Money is stored as an integer number of minor units or as `numeric`, never as a floating-point type. Timestamps that mark real events are stored with time zone (`timestamptz` on PostgreSQL) or as UTC with the rule written down.
- Indexes exist for every foreign key you will join or delete through, and for the three most frequent lookups you expect. Name each lookup.

Migrations:

- Every schema change is a numbered migration file in version control. Migration 0001 creates the first schema from an empty database.
- A migration runner applies pending migrations in order and records each one in a `schema_migrations` table (version, name, applied time, checksum). You may use a migration tool (for example Flyway, Alembic, sqitch or golang-migrate) or write a runner of about 50 lines. Running it twice in a row must do nothing the second time.
- Each migration either has a tested down migration or is marked forward-only with a written rollback plan.
- Destructive changes (drop column, drop table, tighten a constraint) are never in the same release as the code change that stops using the old shape.

Evolution under load: after the first schema is live, deliver these three change requests with the expand-and-contract method. An "old app" script must keep running against the database during each change.

1. **Rename a column** that the old app reads and writes. For example, `patients.phone` becomes `patients.mobile_phone`.
2. **Change a relationship from one-to-many to many-to-many.** For example, a title had one author and now has many; an appointment had one service and now has several.
3. **Add a `NOT NULL` column with a computed backfill** to your largest table, after you have loaded at least 1,000,000 rows into it.

The old app script is a loop that runs the app's main reads and writes from before the change, for example 50 operations per second. It counts errors and records the slowest operation. The target is zero errors and no operation slower than 1 second during any migration step.

## Milestones

1. **Requirements and access patterns (1.5 h).** List the entities, the business rules and the ten most important queries and writes, each with an expected frequency (illustrative numbers are fine, but label them). This list drives every later choice.
2. **Model and first schema (2.5 h).** Draw the entity-relationship diagram in any tool. Write migration 0001 with all tables, keys, constraints and indexes. Load seed data: a few hundred rows per table by hand or script, then at least 1,000,000 rows in the largest table using `generate_series` (PostgreSQL) or a recursive CTE or Python loop (SQLite).
3. **Constraint tests (1.5 h).** Write a test file with at least 15 statements that must fail (a double booking, a negative quantity, an orphan row, a duplicate email in different letter case) and at least 5 that must succeed. Each failing statement names the constraint that stops it. Run the file in one command.
4. **Migration runner and CI script (1.5 h).** One command creates an empty database, applies every migration, runs the constraint tests, rolls back the last migration, and applies it again. It exits non-zero on any failure.
5. **Three changes under load (3 h).** For each change request, write the expand, migrate, contract steps as separate migrations. Run the old app script throughout. Record errors, the slowest operation, the time each step took and the longest lock wait you saw.

## Deliverables

- A repository with the migrations, the runner (or tool config), the seed and load scripts, the constraint tests, the old app script and the CI script.
- `SCHEMA.md` (2 to 4 pages): requirements, access patterns, the ER diagram, one paragraph per table on keys and constraints, and the deliberate denormalisations, if any.
- `MIGRATIONS.md`: for each change request, the steps, which app version runs at each step, the measurements, and what you would do differently on a table 100 times larger.
- A schema snapshot after all migrations: `pg_dump --schema-only` output for PostgreSQL, or `.schema` output for SQLite.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Model quality | 20% | ER design follows the access patterns; 3NF or justified exceptions; keys explained per table | Reasonable model; some choices unexplained | Repeated facts, missing entities or unclear keys |
| Integrity in the schema | 20% | At least 15 invalid writes rejected by named constraints, including one multi-row rule; test file passes in one command | Main constraints present; fewer than 10 tested | Rules enforced only in app code or not at all |
| Types, money and time | 10% | No float money; timestamps with zone or documented UTC; types chosen to prevent bad values | Mostly correct with one slip | Float money or ambiguous times |
| Migration discipline | 20% | Empty-to-current in one command; second run is a no-op; down migrations tested or rollback plans written; checksums detect edited migrations | Versioned files and a runner, partly tested | Hand-run SQL or edited history |
| Zero-downtime evolution | 20% | All three changes done with expand-and-contract; old app script logs 0 errors; slowest operation and lock waits measured and under 1 s; backfill batched | Changes work but with brief errors or unmeasured locks | Breaking change or table rewrite that blocks the app |
| Communication | 10% | A reader can run everything in 10 minutes; trade-offs stated plainly | Complete but hard to follow | Hard to run or missing write-up |

## Stretch goals

- Run the backfill on a 10,000,000-row table and compare batch sizes of 1,000, 10,000 and 100,000 rows: total time, the longest single batch and the effect on the old app's slowest operation.
- Add an audit history table for one entity, filled by a trigger, and show how you would migrate it when the audited table changes.
- Add a second schema for multi-tenancy (a `tenant_id` on every row with row-level security on PostgreSQL) and migrate the existing data into one tenant.
- Repeat change request 2 on the other engine (SQLite if you used PostgreSQL, or the reverse) and write down every difference.

## Hints

- Write the access patterns before the tables. When you are unsure whether two things are one table or two, check which queries need them together.
- A rename under load is really three releases: add the new column and write to both, backfill and switch reads, then drop the old column after no code uses it. A view or a generated column can shorten this on PostgreSQL; say which you chose.
- On PostgreSQL, set `lock_timeout` (for example `SET lock_timeout = '2s';`) at the start of each migration. A migration that cannot get its lock should fail fast and be retried, not queue behind a long transaction and block every query behind it.
- Build indexes on large live tables with `CREATE INDEX CONCURRENTLY` on PostgreSQL. It cannot run inside a transaction block, so your runner needs a way to mark such migrations.
- Backfill in batches keyed by primary key ranges, commit each batch, and sleep briefly between batches if the old app slows down. One giant `UPDATE` holds row locks on every row until it commits and creates a large burst of WAL.
- Adding a `NOT NULL` column is safest in steps: add it as nullable, backfill, add a `CHECK (col IS NOT NULL) NOT VALID` constraint, validate it, then set `NOT NULL`. Check the PostgreSQL docs for your version on which of these steps take strong locks.
- Never edit a migration that has been applied anywhere. Write a new one. The checksum in `schema_migrations` is there to catch this.
