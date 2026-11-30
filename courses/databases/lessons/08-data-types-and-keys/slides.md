---
title: "Data types and keys"
subtitle: "Module 2: Schema design"
---

<!-- layout: title -->
# Data types and keys
Time, money, text and identifiers: four choices that cause most schema bugs.

???
In this lesson we pick column types by what the value means. We cover timestamptz, exact money, text with checks, and the choice between bigint identity, UUIDv4 and UUIDv7 keys. The examples use PostgreSQL, with notes on SQLite and MySQL.

---

<!-- layout: numbers -->
# Three type choices, three incidents
- **4.5 h** early reminders from zoneless timestamps
- **0.30000000000000004** from adding 0.1 and 0.2 as floats
- **2,147,483,647** the last value of an integer key
- **~71 days** to reach it at 30 million rows a day

???
Each of these came from a type picked in seconds. A timestamp without a zone, a float for money, and a four-byte integer key. Each took days to fix on a live table. A good type makes wrong data impossible before it spreads.

---

<!-- layout: diagram -->
# Choose by meaning first
```mermaid
flowchart LR
    Q["What does it mean?"] --> I["Instant"]
    Q --> M["Exact amount"]
    Q --> S["String with rules"]
    Q --> K["Identifier"]
    I --> TZ["timestamptz"]
    M --> N["numeric plus currency"]
    S --> TX["text plus CHECK"]
```
Same storage size can mean very different things.

???
Timestamp and timestamptz are both eight bytes in PostgreSQL. What differs is what the value means. So the first question is always what the value represents, and only then how big it is.

---

<!-- layout: compare -->
# timestamptz versus timestamp
## timestamptz
- An **instant** on the global timeline
- Input converted to UTC
- Output shown in the session zone
## timestamp
- A **wall-clock reading** with no zone
- Offsets in input are silently ignored
- Every reader guesses the zone

???
Despite its name, timestamptz does not store a zone. It stores an instant in UTC and converts on the way in and out. Plain timestamp stores a date and time with no zone, and if you give it an offset, PostgreSQL drops it without warning.

---

<!-- layout: anim -->
# One row, three sessions

```anim
{
  "type": "table",
  "title": "Reading the same row",
  "columns": ["Session zone", "timestamptz", "timestamp"],
  "frames": [
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"]], "caption": "In the writer's zone both look the same." },
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"], ["UTC", "13:00 +00", "18:30"]], "highlight": [[1, 1]], "caption": "In UTC the instant shows as 13:00." },
    { "rows": [["Asia/Kolkata", "18:30 +05:30", "18:30"], ["UTC", "13:00 +00", "18:30"], ["America/New_York", "09:00 -04", "18:30"]], "highlight": [[2, 2]], "caption": "The timestamp column still says 18:30 everywhere." }
  ]
}
```

Only timestamptz follows the reader's zone.

???
We insert 18:30 India time into both columns. Read from a UTC session, timestamptz shows 13:00, the same instant. Read from New York, it shows 9:00 with daylight saving applied. The plain timestamp column says 18:30 in every session, so anyone outside India gets the wrong instant.

---

<!-- layout: bullets -->
# Which time type when
- Things that happened: **timestamptz**
- Calendar dates such as due dates: **date**
- Future local appointments: **local time plus zone name**
- Keep application sessions in **UTC**

???
Events that already happened are instants, so use timestamptz. A future appointment in another country is different, because governments can change daylight saving rules before it happens. Store the local time and an IANA zone name like Europe Berlin, and compute the instant close to the time.

---

<!-- layout: code -->
# Floats cannot hold money
```sql
SELECT 0.1::float8 + 0.2::float8 = 0.3::float8;  -- false
SELECT 0.1::numeric + 0.2::numeric = 0.3;        -- true

-- exact options
amount        numeric(12,2) NOT NULL   -- up to 9,999,999,999.99
amount_minor  bigint        NOT NULL   -- 1999 = 19.99 EUR
currency      char(3)       NOT NULL   -- ISO 4217 code
```

???
Binary floating point cannot represent most decimal fractions exactly, so sums drift and equality checks fail. Use numeric for exact decimals, or integer minor units for speed. Either way, store a currency code, because currencies have zero, two or three minor digits.

---

<!-- layout: bullets -->
# Rounding is a business rule
- 100.00 split three ways: **33.33, 33.33, 33.34**
- PostgreSQL `round(2.5::numeric)` gives **3**: ties away from zero
- Many accounting rules want round-half-to-even
- Round in one tested place; store the result

???
Numeric is exact until you divide. Someone has to decide who gets the extra cent, and which tie-breaking rule applies. Do it once, in one place, and store the rounded parts so they always add up.

---

<!-- layout: bullets -->
# Text in PostgreSQL
- `text` and `varchar(n)` perform the same
- `varchar(n)` is just text plus a length check
- Express real rules with named `CHECK` constraints
- MySQL indexes want `VARCHAR(n)`; SQLite ignores the length

???
The PostgreSQL documentation says there is no performance difference among these types. So use text and add checks for the rules you actually have, such as username length or a currency pattern. In MySQL, VARCHAR is the norm for indexed columns, and in SQLite a declared length is not enforced at all.

---

<!-- layout: section -->
# Keys
Natural or surrogate, sequential or random.

???
Now the identifier. First, should it come from the real world? Then, how should the database or the client generate it?

---

<!-- layout: compare -->
# Natural versus surrogate key
## Natural key as PK
- Email, ISBN, code from outside
- Changes cascade into every foreign key
- May turn out not to be unique
## Surrogate PK plus UNIQUE
- Meaningless, never changes
- Natural key still enforced by UNIQUE
- The usual default

???
Natural keys change. People change emails and ISBNs grew from ten to thirteen digits. If that value is in every foreign key, the change touches every child table. A surrogate key plus a unique constraint on the natural key gives you stability and still enforces uniqueness.

---

<!-- layout: compare -->
# Three surrogate key strategies
## bigint identity
- 8 bytes, ordered, appends to the index
- Database must generate it
- Sequential IDs reveal volume
## UUIDv4 and UUIDv7
- 16 bytes, generated anywhere
- v4: 122 random bits, random index inserts
- v7: 48-bit ms timestamp first, appends like a sequence

???
Bigint identity is small and fast but needs the database to hand out every ID. UUIDs can be created by any client or service. Version 4 is fully random, so inserts scatter across the index. Version 7 from RFC 9562 starts with a millisecond timestamp, so new keys land near the end, like a sequence.

---

<!-- layout: anim -->
# Where new keys land

```anim
{
  "type": "array",
  "title": "Index leaf pages hit by new keys",
  "frames": [
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "caption": "Eight leaf pages, ordered by key." },
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "highlight": [1, 2, 4, 6], "pointers": { "v4": 4 }, "caption": "UUIDv4 inserts hit random pages everywhere." },
    { "values": ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"], "highlight": [7], "pointers": { "v7": 7 }, "caption": "UUIDv7 and bigint inserts all hit the last page." }
  ]
}
```

With v4 the whole index is hot; with v7 only the end is.

???
Random keys spread inserts over the whole index, so on a large table each insert likely touches a page that is not in memory, and pages split and stay half full. Time-ordered keys put new rows on the rightmost page, so only the end of the index needs to stay in memory. The size of the effect depends on your workload, so measure it.

---

<!-- layout: numbers -->
# Key bytes for 200 million rows, one index
- **1.6 GB** as bigint
- **3.2 GB** as native uuid
- **7.4 GB** as uuid stored in text
- Every foreign key index pays it again

???
These are raw key bytes, before per-entry overhead. A uuid is twice a bigint, and a uuid stored as text is more than twice that again. Always use the native uuid type in PostgreSQL, or BINARY sixteen in MySQL.

---

<!-- layout: quiz -->
# Clients must create order IDs offline, and the orders table will be large. Which key?
- `integer` identity
- UUIDv4 as `text`
- UUIDv7 as `uuid` (correct)
- The customer's email

???
Offline creation rules out database-generated identity. UUIDv7 can be generated anywhere and is time-ordered, so it is friendly to a large B-tree index. Storing any UUID as text wastes space, and an email is a natural key that changes.

---

<!-- layout: recap -->
# Recap
- Choose types by **meaning**, then size
- `timestamptz` for instants; local time plus zone for future appointments
- Money: `numeric` or integer minor units, plus currency
- `text` plus `CHECK` in PostgreSQL
- `bigint` not `integer`; UUIDv7 when IDs are made anywhere

???
Those four choices prevent most type-related incidents. Next lesson we look at modeling patterns that come up in almost every app: hierarchies, polymorphism, soft deletes, audit history and multi-tenancy.
