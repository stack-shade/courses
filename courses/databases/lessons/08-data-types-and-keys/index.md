---
title: "Data types and keys"
slug: "08-data-types-and-keys"
number: 8
module: "schema-design"
summary: "Pick column types that prevent bugs: timestamptz for instants, numeric for money, text with checks for strings, and bigint identity, UUIDv4 or UUIDv7 for primary keys."
objectives:
  - "Choose column types that make wrong data impossible or obvious"
  - "Choose between natural and surrogate keys, and between bigint identity, UUIDv4 and UUIDv7"
  - "Store points in time and amounts of money correctly"
prerequisites: ["06-data-modeling"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "RFC 9562: Universally Unique IDentifiers (UUIDs)"
    url: "https://www.rfc-editor.org/rfc/rfc9562"
  - title: "PostgreSQL documentation: Date/Time Types"
    url: "https://www.postgresql.org/docs/current/datatype-datetime.html"
  - title: "PostgreSQL documentation: Numeric Types"
    url: "https://www.postgresql.org/docs/current/datatype-numeric.html"
  - title: "PostgreSQL documentation: Character Types"
    url: "https://www.postgresql.org/docs/current/datatype-character.html"
  - title: "PostgreSQL documentation: UUID Functions"
    url: "https://www.postgresql.org/docs/current/functions-uuid.html"
  - title: "SQLite documentation: Datatypes In SQLite"
    url: "https://www.sqlite.org/datatype3.html"
---

## Why this matters

Three bugs from one schema, all found in the same quarter:

1. **The hour that moved.** A booking table stored `starts_at timestamp` (without time zone). Servers in Mumbai wrote local times; a new region in Frankfurt wrote its local times into the same column. An 18:30 booking now means 18:30 somewhere, and nobody can say where. Reminder emails for 1,200 bookings went out 4.5 hours early.
2. **The missing paisa.** Line totals were stored as `double precision`. Summing 0.10 and 0.20 gives 0.30000000000000004 in binary floating point. Across millions of lines the ledger was off by a few rupees, and the finance team spent a week proving no money was actually missing.
3. **The key that ran out.** `id integer` with a sequence. The largest value a 4-byte integer can hold is 2,147,483,647. An events table that grew by 30 million rows a day hit it in about 71 days, and every insert failed with `integer out of range` until the column was migrated to `bigint`, on a hot table, under pressure.

Each bug was a type choice made in a few seconds. Each fix took days. **Column types are constraints**: a good type makes wrong data impossible, or at least obvious, before it spreads. This lesson covers the four choices that cause most trouble: time, money, text and keys. It uses PostgreSQL types and notes where SQLite and MySQL differ.

## Mental model

Think of a column type as a contract with three clauses: what values are **allowed**, what the values **mean**, and how they **behave** in comparisons, arithmetic and indexes.

```mermaid
flowchart LR
    Q["What does the value mean?"] --> I["An instant in time"]
    Q --> M["An exact amount"]
    Q --> S["A string with rules"]
    Q --> K["An identifier"]
    I --> TZ["timestamptz"]
    M --> N["numeric plus currency"]
    S --> TX["text plus CHECK"]
    K --> B["bigint identity or UUID"]
```

Notice that the first question is about meaning, not storage size. `timestamp` and `timestamptz` are both 8 bytes in PostgreSQL. They mean different things, and that is the whole difference.

## Time: timestamptz versus timestamp

### What each type stores

PostgreSQL has two timestamp types, and their names mislead almost everyone.

- **`timestamp with time zone` (`timestamptz`)** stores an **instant**: a single point on the global timeline. On input, PostgreSQL converts the value to UTC using the offset in the literal, or the session's `TimeZone` setting if there is none. On output, it converts back to the session's `TimeZone`. It does **not** store the zone you gave it.
- **`timestamp without time zone` (`timestamp`)** stores a **wall-clock reading**: a date and a time with no zone at all. If the input literal contains an offset, PostgreSQL silently ignores it.

Here is the same literal inserted into both types in a session set to `Asia/Kolkata`, then read back from sessions in other zones:

```sql
CREATE TABLE t (with_tz timestamptz, without_tz timestamp);
SET TimeZone = 'Asia/Kolkata';
INSERT INTO t VALUES ('2026-03-14 18:30:00+05:30', '2026-03-14 18:30:00+05:30');

SET TimeZone = 'UTC';               SELECT * FROM t;
-- 2026-03-14 13:00:00+00 | 2026-03-14 18:30:00
SET TimeZone = 'America/New_York';  SELECT * FROM t;
-- 2026-03-14 09:00:00-04 | 2026-03-14 18:30:00
```

```anim
{
  "type": "table",
  "title": "One stored row, read from three sessions",
  "columns": ["Session TimeZone", "timestamptz shows", "timestamp shows"],
  "frames": [
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"]], "highlight": [[0, 1], [0, 2]], "caption": "In the writer's zone both columns look the same." },
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"], ["UTC", "13:00 +00", "18:30"]], "highlight": [[1, 1]], "caption": "In UTC, timestamptz shows the same instant as 13:00." },
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"], ["UTC", "13:00 +00", "18:30"], ["America/New_York", "09:00 -04", "18:30"]], "highlight": [[2, 1], [2, 2]], "caption": "In New York the instant is 09:00, but timestamp still says 18:30." }
  ]
}
```

Notice that the `timestamp` column never changes. It cannot, because it does not know which zone 18:30 was in. Every reader assumes their own zone, and anyone outside India gets the wrong instant. Also notice the `-04` for New York on 14 March: daylight saving time had started on 8 March 2026, and PostgreSQL applied the rule from its time zone database without help.

### Which to use

| Value | Example | Type |
|---|---|---|
| Something that happened | `created_at`, `paid_at`, log time | `timestamptz` |
| A past or near-future instant | A delivery window in the next hour | `timestamptz` |
| A future local appointment | "9:00 in Berlin on 3 March next year" | `timestamp` plus a zone name column |
| A calendar date | Birthday, invoice due date | `date` |
| A recurring local time | "Opens at 09:00 every day" | `time` plus a zone name |

The future appointment row is the exception people miss. Governments change daylight saving rules, sometimes with only weeks of notice. If you convert "9:00 Berlin next March" to a UTC instant today and the rules change, the stored instant is now 8:00 or 10:00 local time. Storing the wall-clock time and the IANA zone name (`Europe/Berlin`) keeps the user's intent; you compute the instant close to the time.

Two more rules:

- Set the server and session `TimeZone` to `UTC` for application connections, and convert to the user's zone at the edge (in the UI or API). Then logs and ad-hoc queries agree.
- Never store a fixed offset like `+05:30` as "the user's time zone". Offsets change with daylight saving; zone names do not.

### Other databases

- **MySQL** has `DATETIME`, which behaves like PostgreSQL's `timestamp` (no zone), and `TIMESTAMP`, which converts from the session time zone to UTC for storage and back on read, but only covers 1970 to January 2038. Many teams use `DATETIME` and a rule that every value is UTC.
- **SQLite** has no date or time type. Store ISO 8601 text in UTC (`'2026-03-14T13:00:00Z'`), or Unix epoch integers, and be consistent. Its date functions understand both.

## Money: numeric, never float

### Why floats fail

`real` and `double precision` are binary floating-point types. They store numbers as a binary fraction times a power of two, so most decimal fractions, including 0.1, cannot be represented exactly. In PostgreSQL:

```sql
SELECT 0.1::float8 + 0.2::float8 = 0.3::float8;   -- false
SELECT 0.1::numeric + 0.2::numeric = 0.3;         -- true
```

The error per operation is tiny, but money is summed, compared for equality and reconciled to the cent. "Off by a tiny amount" turns into reports that do not balance.

### The two safe options

- **`numeric(p, s)`** stores exact decimals. `numeric(12,2)` holds up to 10 digits before the point and exactly 2 after: up to 9,999,999,999.99. Arithmetic is exact, and a value with more decimal places is rounded to the scale on insert. It is slower than integer arithmetic, but for typical OLTP workloads that rarely matters.
- **Integer minor units** in a `bigint`: store 1,999 cents instead of 19.99. Fast and exact, and common in payment APIs. The catch is that currencies have different numbers of minor units: the Japanese yen has 0, the euro has 2, and some, such as the Kuwaiti dinar, have 3. Store the currency code next to every amount and look up the exponent from ISO 4217.

Either way, store a **currency column** (`char(3)`, an ISO 4217 code such as `INR` or `EUR`). An amount without a currency is not money; it is a number waiting to be added to the wrong number.

### Rounding rules are business rules

`numeric` is exact until you divide. Splitting 100.00 three ways gives 33.33, 33.33 and 33.34, and someone must decide who gets the extra paisa. PostgreSQL's `round()` on `numeric` rounds ties away from zero (`round(2.5)` is 3), while many accounting rules require round-half-to-even. Do rounding in one well-tested place, write down the rule, and store the rounded results.

PostgreSQL also has a `money` type. Its output format depends on the server's `lc_monetary` locale setting and it stores no currency, so most teams avoid it. MySQL's equivalent of `numeric` is `DECIMAL(p, s)`. SQLite has no exact decimal type: a column declared `NUMERIC` stores `0.1` as a floating-point value, so use integer minor units there.

## Text: text, varchar(n) and checks

In PostgreSQL, `text`, `varchar(n)` and `varchar` are stored the same way. The documentation states that there is no performance difference among them, apart from the extra space used by the blank-padded `char(n)`. The only thing `varchar(n)` adds is a length check that raises an error for longer values.

That leads to a simple default for PostgreSQL:

- Use **`text`** for strings.
- Add a **`CHECK`** for real business rules: `CHECK (char_length(username) BETWEEN 3 AND 30)`, or a pattern such as `CHECK (currency ~ '^[A-Z]{3}$')`.
- Use `varchar(n)` if you prefer it for documentation; it behaves like `text` plus a length check.
- Avoid `char(n)`: it pads with spaces, and comparisons and lengths behave in surprising ways.

A `CHECK` can express any rule, gives the rule a name in the error message, and can be added to a large table with `NOT VALID` followed by `VALIDATE CONSTRAINT` (lesson 10).

Other databases differ. In **MySQL**, `VARCHAR(n)` is the normal choice for indexed strings, because a `TEXT` column can only be indexed with a prefix length; `n` counts characters, and with `utf8mb4` each can take up to 4 bytes. In **SQLite**, a `VARCHAR(30)` declaration is accepted but the length is not enforced; only a `CHECK` enforces it.

Whatever the database, decide on case and whitespace rules at the boundary. Email uniqueness, for example, usually needs a unique index on `lower(email)`, as in lesson 06.

## Keys: natural, surrogate, sequential, random

### Natural versus surrogate

A **natural key** is an identifier from the real world: an ISBN, a country code, an email. A **surrogate key** is a value the database invents and that means nothing outside it.

Natural keys look attractive because they avoid an extra column. They fail in three common ways: they change (people change emails; ISBNs went from 10 to 13 digits), they turn out not to be unique (two people share an email inbox), and they leak into every foreign key, so a change cascades through many tables.

The usual pattern is a surrogate primary key plus a `UNIQUE` constraint on the natural key. The surrogate stays stable forever; the natural key is still enforced. Small, stable code lists such as ISO country codes are a reasonable exception.

### Three surrogate key strategies

**`bigint GENERATED ALWAYS AS IDENTITY`** is the SQL-standard way to get an auto-incrementing key in PostgreSQL 10 and later. It is 8 bytes, it sorts by insertion order, and new rows go to the right-hand edge of the primary key index. Its limit is about 9.2 × 10^18. Use `bigint`, not `integer`, for anything that might grow. `GENERATED ALWAYS` rejects explicit values unless you write `OVERRIDING SYSTEM VALUE`, which catches code that tries to invent its own IDs. MySQL uses `BIGINT AUTO_INCREMENT`; SQLite uses `INTEGER PRIMARY KEY`, which is the table's internal 64-bit row ID.

Its downsides: the database must hand out every ID, so clients cannot create an ID before the insert, and two databases that later merge will have colliding IDs. Sequential IDs in URLs also reveal your volume (order 10,482 tells a competitor how many orders you have) and invite enumeration.

**UUIDv4** is a 128-bit value with 122 random bits, defined in RFC 9562 (which replaced RFC 4122 in 2024). Anyone can generate one without coordination, and collisions are vanishingly unlikely. PostgreSQL stores `uuid` in 16 bytes; `gen_random_uuid()` is built in from PostgreSQL 13 (earlier versions need the `pgcrypto` extension).

The cost is in the index. Random keys land on random leaf pages of the B-tree. With a large table, each insert touches a page that is probably not in memory, pages split in the middle and stay half full, and the write-ahead log records more full pages after each checkpoint. The effect grows with table size and is workload-dependent, so measure it on your own data.

**UUIDv7**, also defined in RFC 9562, puts a 48-bit Unix timestamp in milliseconds in the most significant bits, followed by the version, variant and 74 random bits.

```mermaid
flowchart LR
    T["unix_ts_ms: 48 bits"] --> V["ver = 7: 4 bits"]
    V --> RA["rand_a: 12 bits"]
    RA --> VA["var = 10: 2 bits"]
    VA --> RB["rand_b: 62 bits"]
```

Notice that the timestamp comes first, so comparing two UUIDv7 values byte by byte compares their creation times first. A UUIDv4 has the same version and variant fields, but every other bit is random.

UUIDv7 keeps the "generate anywhere" property of v4 but sorts roughly by creation time, so inserts go near the right-hand edge of the index like a sequence. RFC 9562 recommends v7 over the older time-based versions. PostgreSQL 18 added a built-in `uuidv7()` function; on older versions, generate it in the application or with an extension. The trade-off: the creation time is readable from the ID, which may matter if IDs are public.

```anim
{
  "type": "array",
  "title": "Where new keys land in the index leaf pages",
  "frames": [
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "caption": "Eight leaf pages of a primary key index, ordered by key." },
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "highlight": [1, 4, 6, 2], "pointers": { "v4": 4 }, "caption": "Four UUIDv4 inserts hit four random pages across the whole index." },
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "highlight": [7], "pointers": { "v7": 7 }, "caption": "Four UUIDv7 or bigint inserts all land on the rightmost page." },
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"], "done": [8], "pointers": { "v7": 8 }, "caption": "When that page fills, a new page is added at the end; older pages stay cold." }
  ]
}
```

Notice that with v4 the set of "hot" pages is the whole index, so the whole index must fit in memory to keep inserts fast. With v7 or a sequence, only the last few pages are hot.

Here is a UUIDv7 generator in Python, following the RFC 9562 layout. It runs on Python 3.10 or later:

```python
import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """Build a UUIDv7 as laid out in RFC 9562, section 5.7."""
    unix_ms = time.time_ns() // 1_000_000          # 48-bit timestamp
    rand = int.from_bytes(os.urandom(10), "big")    # 80 random bits
    value = (unix_ms & (2**48 - 1)) << 80 | rand
    value &= ~(0xF << 76)
    value |= 0x7 << 76                              # version 7
    value &= ~(0x3 << 62)
    value |= 0x2 << 62                              # variant 10
    return uuid.UUID(int=value)


a = uuid7()
time.sleep(0.002)
b = uuid7()
print(a.version, str(a) < str(b))   # 7 True
```

Two UUIDs created in the same millisecond are ordered randomly by this simple version. RFC 9562 describes optional counter methods for stricter ordering within a millisecond.

### Choosing a key strategy

```mermaid
flowchart TD
    Q1{"Must IDs be created outside the database?"} -->|"no"| Q2{"Are IDs shown publicly?"}
    Q1 -->|"yes"| Q3{"May the ID reveal its creation time?"}
    Q2 -->|"no"| B["bigint identity"]
    Q2 -->|"yes"| Q3
    Q3 -->|"yes"| V7["UUIDv7"]
    Q3 -->|"no"| V4["UUIDv4"]
```

Notice that `bigint` wins whenever nothing forces a UUID, and that the v4 versus v7 choice comes down to whether creation time is sensitive. A common hybrid keeps a `bigint` primary key for joins and adds a UUID column for public use, as in the worked example below.

### Storage size

| Key type | Bytes per key | Ordered by time | Generated by |
|---|---|---|---|
| `integer` identity | 4 | Yes | Database; max 2,147,483,647 |
| `bigint` identity | 8 | Yes | Database |
| `uuid` (v4) | 16 | No | Anyone |
| `uuid` (v7) | 16 | Roughly, to the millisecond | Anyone |
| UUID stored as `text` | 37 on disk | Depends | Anyone; wastes space and compares slower |

The key size is multiplied by every index that contains it, including every foreign key index in child tables. Always use the native `uuid` type in PostgreSQL, never `text`. MySQL has no `uuid` type; store it as `BINARY(16)`.

## Worked example

A billing service is designing its `invoice` table. Expected volume: 200 million invoices over 5 years, created by 12 regional services, some of which must create the ID before they talk to the database (to send it to a payment provider first). Invoice IDs appear in customer-facing URLs.

**Step 1: the key.** Clients need IDs before insert, which rules out database-generated identity as the only key. Public URLs argue against exposing sequential IDs. UUIDv4 would work but makes inserts hit random index pages on a 200-million-row table. Choose **UUIDv7** for the public ID.

Keep a `bigint` identity as the internal primary key too? It costs 8 bytes per row and a second index, and it makes foreign keys in the 10 child tables half the size. For 200 million rows the raw key bytes alone are 200,000,000 × 8 = 1.6 GB for `bigint` against 3.2 GB for `uuid`, per index that contains them, before per-entry overhead. The team decides that the smaller foreign keys justify both columns.

**Step 2: the amount.** The service bills in 30 currencies, including some with 0 and 3 minor digits. A fixed `numeric(12,2)` would be wrong for those. The team stores amounts in minor units as `bigint`, with a `currency` code and the exponent looked up from ISO 4217. That is exact, fast and works for every currency.

**Step 3: time.** `issued_at` is an instant: `timestamptz`. `due_on` is a calendar date in the customer's local calendar: `date`.

**Step 4: write the DDL.**

```sql
CREATE TABLE invoice (
  invoice_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_id     uuid        NOT NULL UNIQUE,      -- UUIDv7 from the client
  customer_id   bigint      NOT NULL REFERENCES customer (customer_id),
  amount_minor  bigint      NOT NULL CHECK (amount_minor >= 0),
  currency      char(3)     NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
  issued_at     timestamptz NOT NULL DEFAULT now(),
  due_on        date        NOT NULL,
  memo          text        CHECK (char_length(memo) <= 500)
);
CREATE INDEX ON invoice (customer_id);
```

**Step 5: check the bugs from the opening.** Every instant is a `timestamptz`, so a second region cannot write ambiguous wall-clock times. No amount is a float. The internal key is `bigint`, which at 200 million rows uses about 2 × 10^-11 of its range. The public ID is generated anywhere and does not reveal invoice volume, though it does reveal creation time to the millisecond.

```anim
{
  "type": "bars",
  "title": "Raw key bytes for 200 million rows, one index",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "bigint", "value": 1.6 }], "caption": "200 million bigint keys take 1.6 GB of raw key bytes." },
    { "bars": [{ "label": "bigint", "value": 1.6 }, { "label": "uuid", "value": 3.2 }], "caption": "Native uuid doubles that to 3.2 GB." },
    { "bars": [{ "label": "bigint", "value": 1.6 }, { "label": "uuid", "value": 3.2 }, { "label": "uuid as text", "value": 7.4 }], "highlight": ["uuid as text"], "caption": "UUIDs stored as text take about 37 bytes each: 7.4 GB." }
  ]
}
```

Notice that the text version costs more than double the native type, and every index and foreign key that holds the key pays it again.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| `bigint` identity | Small, ordered, simple | Central generation, enumerable, merge collisions | Internal keys in one database |
| UUIDv4 | Generate anywhere, no information leak | 16 bytes, random index inserts | Small tables, or IDs that must reveal nothing |
| UUIDv7 | Generate anywhere, index-friendly | 16 bytes, reveals creation time | Distributed creation, large tables |
| `numeric` money | Exact, readable | Slower than integers | Most business applications |
| Integer minor units | Exact, fast | Must track currency exponent | Payments and ledgers at volume |
| `timestamptz` | Unambiguous instants | Display depends on session zone | Every past or near-future event |
| Local time plus zone name | Survives rule changes | Instant computed later | Future appointments |

Failure modes:

- **Integer exhaustion.** An `integer` key fails at 2,147,483,647. Changing the type later rewrites the table and every referencing foreign key. Start with `bigint`.
- **Session time zone surprises.** A reporting job that runs with `TimeZone` set to a local zone groups `date_trunc('day', created_at)` by local days, not UTC days. Set the zone explicitly in reporting queries.
- **Float creep.** A single `double precision` column in a money calculation pulls the whole expression into floating point.

## Common mistakes

- **Using `timestamp` for event times:** the stored value has no zone, so every reader guesses. Use `timestamptz` and keep sessions in UTC.
- **Storing money as `float` or `double`:** decimal fractions are inexact and sums drift. Use `numeric` or integer minor units with a currency code.
- **Choosing `integer` keys for growing tables:** the 2.1 billion limit arrives faster than expected. Use `bigint` from day one.
- **Storing UUIDs as `text`:** more than twice the bytes and slower comparisons in every index. Use the `uuid` type, or `BINARY(16)` in MySQL.
- **Using a natural key as the primary key:** emails and codes change, and the change cascades through every foreign key. Use a surrogate key plus a `UNIQUE` constraint.
- **Relying on `varchar(n)` in SQLite:** SQLite does not enforce the length. Use a `CHECK`.

## In an interview

Type and key choices come up in schema design questions and in "what would you change in this table?" reviews. The interviewer listens for whether you reason from meaning and growth, not habit.

A strong answer picks `timestamptz` for instants and explains the future-appointment exception, keeps money exact with a currency, uses `bigint` or UUIDv7 keys with a reason, and notes the index and storage cost of 16-byte keys.

Likely follow-ups:

- **"UUID or auto-increment?"** Auto-increment `bigint` when one database generates IDs and they are not public. UUIDv7 when clients or several services generate IDs, or IDs are public; v4 only when even the creation time must stay hidden.
- **"Why is UUIDv4 bad for a large primary key index?"** Inserts land on random leaf pages, so the working set is the whole index, pages split and stay half full, and more full pages go to the write-ahead log.
- **"How do you store a meeting next year in another country?"** As the local date and time plus an IANA zone name, converting to an instant close to the time, because time zone rules can change.

## Practice

1. A table stores `logged_at timestamp` and all servers run in UTC. A new team wants to run the same service in a region that uses local time. What breaks, and what is the fix?

> [!TIP]
> **Answer:** New rows will store local wall-clock times in a column whose old rows are UTC, and nothing marks which is which. Convert the column to `timestamptz` with `ALTER TABLE ... ALTER COLUMN logged_at TYPE timestamptz USING logged_at AT TIME ZONE 'UTC'`, which interprets existing values as UTC. This rewrites the table, so plan it as a migration (lesson 10). Then set the session `TimeZone` to UTC for application connections.

2. An events table receives 30 million rows a day with an `integer` identity key. Roughly how many days until it runs out, starting from 1?

> [!TIP]
> **Answer:** 2,147,483,647 / 30,000,000 ≈ 71.6, so about 71 days. A `bigint` key at the same rate would last about 840 million years.

3. You split a bill of 100.00 EUR among 3 people using `numeric`. What do you store?

> [!TIP]
> **Answer:** 33.33, 33.33 and 33.34, so the parts add up to exactly 100.00. Decide and document which share gets the remainder, compute it in one place, and store the rounded parts rather than recomputing them later.

## Recap

- A type is a contract: allowed values, meaning and behaviour. Choose by meaning first.
- `timestamptz` stores an instant; `timestamp` stores a zoneless wall-clock reading. Use `timestamptz` for events, and local time plus a zone name for future appointments.
- Money is `numeric` or integer minor units, always with a currency code; never floating point.
- In PostgreSQL, `text` and `varchar(n)` perform the same; express real rules with `CHECK`.
- Prefer surrogate keys plus `UNIQUE` on natural keys. Use `bigint`, never `integer`, for growing tables.
- UUIDv4 is random and index-unfriendly at scale; UUIDv7 is time-ordered and generated anywhere; both are 16 bytes.

## Further reading

- [RFC 9562: Universally Unique IDentifiers](https://www.rfc-editor.org/rfc/rfc9562): the UUID specification, including the v4 and v7 layouts and the guidance on choosing versions.
- [PostgreSQL documentation: Date/Time Types](https://www.postgresql.org/docs/current/datatype-datetime.html): how `timestamptz` input and output work and how time zones are resolved.
- [PostgreSQL documentation: Numeric Types](https://www.postgresql.org/docs/current/datatype-numeric.html): `numeric` precision and scale, floating-point inexactness, and identity-friendly integer ranges.
- [PostgreSQL documentation: Character Types](https://www.postgresql.org/docs/current/datatype-character.html): the statement that `text` and `varchar` perform the same.
- [PostgreSQL documentation: UUID Functions](https://www.postgresql.org/docs/current/functions-uuid.html): the built-in UUID generators in your PostgreSQL version.
- [SQLite documentation: Datatypes In SQLite](https://www.sqlite.org/datatype3.html): type affinity, and why declared lengths are not enforced.
