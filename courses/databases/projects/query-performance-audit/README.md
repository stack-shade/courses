---
title: "Run a query performance audit"
slug: "query-performance-audit"
level: "intermediate"
afterLesson: "15-connections-pools-and-orms"
summary: "Load realistic data, find the slowest queries from real statistics, fix them with indexes and rewrites, and report the gains with before-and-after plans and timings."
estimatedHours: 12
status: "review"
---

## Brief

A product team says "the app got slow". Nobody knows which queries are slow, why, or what fixing them would cost. You will run the audit a senior engineer would run: build a realistic dataset and workload, measure where the database spends its time, fix the worst offenders one at a time, and show every gain with evidence. You will also measure what each fix costs, because every index makes writes slower and takes disk space.

You may audit the schema from the [schema project](../schema-and-migrations/README.md), or use the reference app below.

**Reference app: an order-tracking system.** Tables: `customers` (200,000 rows), `products` (20,000), `orders` (5,000,000), `order_lines` (15,000,000) and `events` (20,000,000 status changes and page views). All sizes are suggestions for a laptop; scale them down if your machine struggles and say so. Make the data skewed, because real data is: a few customers place many orders, a few products appear in most lines, and recent rows are queried far more than old ones.

Read first: [How indexes work](../../lessons/11-how-indexes-work/index.md), [Index design](../../lessons/12-index-design/index.md), [Query planning and EXPLAIN](../../lessons/13-query-planning-and-explain/index.md), [Query optimization patterns](../../lessons/14-query-optimization-patterns/index.md) and [Connections, pools and ORMs](../../lessons/15-connections-pools-and-orms/index.md). The [slow query case study](../../case-studies/03-slow-query-investigation/index.md) walks through one investigation end to end. [Lab 03](../../labs/03-indexes-and-query-plans/README.md) and [Lab 04](../../labs/04-keyset-pagination/README.md) practise the same moves on SQLite.

### Setup options

This project needs **PostgreSQL** (version 14 or newer). It relies on `pg_stat_statements`, `EXPLAIN (ANALYZE, BUFFERS)` and `pgbench`, which SQLite does not have.

| Option | How | Notes |
|---|---|---|
| PostgreSQL in Docker (recommended) | `docker run --name pgaudit -e POSTGRES_PASSWORD=devpass -p 5432:5432 --shm-size=1g -d postgres:16 -c shared_preload_libraries=pg_stat_statements` | The `-c` flag is passed to the server and loads the statistics extension at start. `pgbench` is inside the image: `docker exec -it pgaudit pgbench --help`. |
| PostgreSQL from a package | Debian or Ubuntu: `sudo apt install postgresql`. macOS with Homebrew: `brew install postgresql@16`. Windows: the installer from the official download page. | Add `shared_preload_libraries = 'pg_stat_statements'` to `postgresql.conf` and restart the server. |

Then, in the database you audit, run `CREATE EXTENSION pg_stat_statements;`.

> [!IMPORTANT]
> Write down your machine (CPU, RAM, disk type), PostgreSQL version and any settings you changed from the defaults. Timings mean nothing without them, and you must keep them fixed between "before" and "after".

## Requirements

Workload:

- A data generator script that builds the dataset from a fixed random seed, so anyone can rebuild the same data.
- A workload of at least 12 query shapes, run by `pgbench` custom scripts (`pgbench -f`) or your own driver, with a stated mix (for example 60% order lookups, 20% dashboards, 10% searches, 10% writes). It must include at least one of each:
  - a lookup on a non-key column (orders by customer, newest first);
  - a range filter on a timestamp;
  - a predicate wrapped in a function, such as `lower(email) = $1` or `date(created_at) = $1`;
  - a join plus aggregate for a dashboard (revenue per product category per day for the last 30 days);
  - a top-N-per-group query (each customer's latest three orders);
  - deep `OFFSET` pagination;
  - a text search with a leading wildcard (`LIKE '%term%'`);
  - an N+1 pattern as an ORM would issue it (one query for orders, then one per order for its lines);
  - at least two writes (insert an order with its lines, update an order's status).

Measurement:

- Run `ANALYZE` after loading, then a warm-up run, then a measured run of at least 5 minutes. Reset statistics before each measured run with `SELECT pg_stat_statements_reset();`.
- Rank query shapes by total time from `pg_stat_statements` (`total_exec_time`, `calls`, `mean_exec_time`, `rows`). Fix the top five by total time, not by mean time. Explain in one sentence each why total time is the right ranking for this audit.
- For each query you fix, record the median and p95 latency over at least 5 runs or from the workload log, before and after. Say whether the cache was warm or cold.
- For each index you add, record its size (`pg_relation_size`) and the change in write throughput for the write queries in the workload.

## Milestones

1. **Data and workload (3 h).** Write the generator and the workload scripts. Check the skew: report the top 1% of customers' share of orders and the share of `events` rows from the last 7 days.
2. **Baseline (1.5 h).** Run the measured workload. Save the `pg_stat_statements` top 15, the overall transactions per second, the p95 latency per query shape, and the table and index sizes.
3. **Diagnose (2 h).** For each of the top five, save `EXPLAIN (ANALYZE, BUFFERS)` output. Mark the node where most time goes, compare estimated with actual rows, and write a one-line hypothesis ("sequential scan of 5 M orders because no index on customer_id").
4. **Fix and re-measure (3.5 h).** Apply one change at a time: an index (composite, covering, partial or expression), a query rewrite (sargable predicate, keyset pagination, a single join instead of N+1, a CTE or `LATERAL` rewrite), or a statistics fix (`ANALYZE`, a higher statistics target, extended statistics). After each change, re-run the plan and the timing. Keep changes that help; revert and record changes that do not.
5. **Connections and the final run (2 h).** Run the full workload at 8, 32 and 128 concurrent clients with direct connections, then with a connection pooler (for example PgBouncer) or an app-side pool limited to a small number of server connections. Then re-run the full baseline workload with all fixes and compare it with milestone 2.

## Deliverables

- A repository with the generator, workload scripts, the migration that adds your indexes, and a script that reruns the measured workload.
- `AUDIT.md`, written for the product team:
  - a summary table: query shape, total time share before and after, p95 before and after, the fix, and its cost (index size, write slowdown);
  - one section per fixed query with the before and after plans (trimmed to the relevant nodes), the hypothesis and the result;
  - one section on queries you chose not to fix and why;
  - the connection test results table and what pool size you recommend;
  - a list of indexes you would remove: duplicate, unused (check `pg_stat_user_indexes.idx_scan`) or covered by another index.
- Raw output in an `evidence/` folder: `pg_stat_statements` snapshots and full `EXPLAIN` output for each before and after.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Realistic setup | 10% | Seeded, skewed data; workload mix stated and justified; machine and settings recorded | Data generated but uniform, or mix unstated | Tiny or hand-typed data |
| Finding the right queries | 15% | Top five chosen by total time from `pg_stat_statements`, with the ranking shown | Slow queries found by guessing, then confirmed | No statistics used |
| Diagnosis | 20% | Each plan read correctly: costly node named, estimate errors found, hypothesis stated before the fix | Plans shown, partly explained | Fixes with no plan evidence |
| Measured gains | 25% | Median and p95 over at least 5 runs for each fix; at least three of the top five improve 10x or more, or the report shows why that is not possible; workload throughput before and after | Single timings or averages only | No before-and-after numbers |
| Cost of fixes | 15% | Every index's size and write slowdown measured; at least one unused or redundant index found and removed | Costs mentioned without numbers | Indexes added freely, no cost shown |
| Connections and pooling | 5% | Throughput and p95 at 8, 32 and 128 clients, with and without a pool; recommended pool size justified | One concurrency level tested | Not tested |
| Report quality | 10% | A product manager can read the summary in 2 minutes; an engineer can reproduce every number | Complete but long | Raw output with no story |

## Stretch goals

- Turn on `auto_explain` with a duration threshold during the workload and catch a slow plan you did not expect.
- Partition `events` by month and measure the effect on the last-30-days queries and on deleting a month of old data.
- Build a regression check: a script that runs the top ten queries' `EXPLAIN` and fails if any plan switches from an index scan back to a sequential scan.
- Reproduce one fix on SQLite with `EXPLAIN QUERY PLAN` and compare the plan choices.

## Hints

- `EXPLAIN` alone shows estimates. `EXPLAIN (ANALYZE, BUFFERS)` runs the query and shows actual rows, actual time and pages read. Wrap `ANALYZE` of a write in `BEGIN; ... ROLLBACK;` so it does not change your data.
- When estimated and actual rows differ by 10x or more, fix the statistics before adding indexes. The planner can only choose well with good estimates.
- Composite index column order matters: equality columns first, then the range or sort column. An index on `(customer_id, created_at DESC)` serves "this customer's newest orders" with no sort.
- A function on a column hides it from a plain index. Rewrite `date(created_at) = '2026-01-01'` as a half-open range on `created_at`, or add an expression index that matches the function exactly.
- A leading-wildcard `LIKE` cannot use a B-tree index. On PostgreSQL a trigram index from the `pg_trgm` extension can help; full-text search is another option. Say which you tried.
- Run every timing at least five times and use the median. The first run after a restart reads from disk; later runs read from memory. Report which one you measured.
- In `psql`, `\timing on` prints how long each statement took on the client side. That includes network time, which is small on localhost.
