---
title: "Data modeling"
slug: "06-data-modeling"
number: 6
module: "schema-design"
summary: "Find the entities, relationships and cardinalities hidden in a requirements document, draw them as an ER diagram and map the diagram to PostgreSQL tables."
objectives:
  - "Identify entities, attributes and relationships from written requirements"
  - "Draw an ER diagram with cardinality and optionality on every relationship"
  - "Map an ER design to tables, keys and foreign keys"
prerequisites: ["02-relational-model-and-sql-basics", "05-writing-data-and-constraints"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Entity-Relationship Model: Toward a Unified View of Data (Chen, ACM TODS 1976)"
    url: "https://dl.acm.org/doi/10.1145/320434.320440"
  - title: "PostgreSQL documentation: Constraints"
    url: "https://www.postgresql.org/docs/current/ddl-constraints.html"
  - title: "PostgreSQL documentation: CREATE TABLE"
    url: "https://www.postgresql.org/docs/current/sql-createtable.html"
  - title: "Database System Concepts (Silberschatz, Korth and Sudarshan), companion site"
    url: "https://db-book.com/"
  - title: "SQLite documentation: Foreign Key Support"
    url: "https://www.sqlite.org/foreignkeys.html"
---

## Why this matters

A small team builds an event-ticketing app in a weekend. They make one table, `events`, with a text column called `attendees` that holds a comma-separated list of email addresses. It works for the demo.

Six months later the app has 40,000 events and about 2 million ticket sales. Three questions arrive in the same week:

1. "How many events did priya@example.com attend this year?" The only way to answer is to read all 40,000 rows and split every `attendees` string. No index can help, because the email is buried inside a longer string.
2. "Priya changed her email address. Update it everywhere." She appears in 37 different strings. Missing one means her ticket history is now split across two identities.
3. "We want early-bird and regular prices." There is nowhere to put a price per ticket, so someone adds `attendees_early` and `attendees_regular` columns, and every query gets longer.

These are not performance problems. They are modeling problems. The data has a shape (people buy tickets for events, events have price tiers), and the table did not follow that shape.

**Data modeling** is the step where you work out that shape before you write `CREATE TABLE`. You read the requirements, find the things the business cares about, find how they relate, and decide how many of one can relate to how many of the other. That last part, **cardinality**, decides where the foreign keys go. Get it right and most queries become simple joins. Get it wrong and every feature fights the schema.

In this module we use **PostgreSQL** syntax by default. Where SQLite or MySQL differ in a way that matters, the lesson says so.

## Mental model

Think of a data model as a map you draw from the requirements, in three layers. First you circle the nouns. Then you draw lines for the verbs. Then you write numbers on each end of each line.

```mermaid
flowchart LR
    R["Requirements text"] --> N["Nouns: entities"]
    R --> V["Verbs: relationships"]
    N --> A["Attributes and keys"]
    V --> C["Cardinality on each end"]
    A --> T["Tables and columns"]
    C --> F["Foreign keys and junction tables"]
    T --> S["Schema"]
    F --> S
```

Notice that the two halves meet only at the end. Entities become tables almost directly. Relationships do not become tables by default; their cardinality decides whether they become a foreign key column on one side or a separate junction table.

This picture has a name: an **entity-relationship (ER) diagram**, from Peter Chen's 1976 paper. Notations vary, but every version records four things:

- **Entities**: things with their own identity that you store facts about (an attendee, an event).
- **Attributes**: the facts (an attendee's email, an event's start time).
- **Relationships**: how entities connect (an attendee *holds* a ticket *for* an event).
- **Cardinality and optionality**: how many on each side, and whether the link is required.

This lesson draws ER diagrams as mermaid flowcharts with the cardinality written on each edge, because that renders everywhere and keeps the focus on the ideas rather than the symbols.

## Entities, attributes and identifiers

### Finding entities

Start with the written requirements and underline the nouns. Not every noun is an entity. Ask three questions of each one:

1. **Does it have its own identity?** Two attendees with the same name are still two people. Two prices of 799 are just the same number. Attendees are entities; a price is an attribute.
2. **Do you store several facts about it?** A venue has a name, a city and a capacity. That makes it an entity. If you only ever stored the venue name as text, it could stay an attribute of the event.
3. **Does it exist on its own timeline?** A venue exists before any event is booked there and after the last one ends. That independence is a strong sign of an entity.

Some nouns are just synonyms ("customer", "buyer" and "attendee" may be one entity) or report names ("monthly sales summary" is a query, not an entity). Resolve these with whoever wrote the requirements.

### Kinds of attributes

Attributes are not all the same shape, and the shape decides how they map to columns:

| Attribute kind | Example | Maps to |
|---|---|---|
| Simple | `capacity` of a venue | One column |
| Composite | `address` = street, city, postcode | Several columns, or a separate table if shared |
| Multivalued | an attendee's several phone numbers | A child table, one row per value |
| Derived | `tickets_sold` for an event | Usually a query, not a column |
| Optional | an attendee's `bio` | A nullable column, or a 1:1 side table |

The **multivalued** row is the one that the weekend app got wrong. A list stored in one column cannot be indexed, constrained or joined. A child table can.

The **derived** row matters too. If you store `tickets_sold` as a column, you now have two sources of truth: the column and the count of ticket rows. Lesson 07 covers when such a copy is worth it and how to keep it correct.

### Identifiers and weak entities

Every entity needs a way to tell instances apart: an **identifier**, which becomes the primary key. Some entities have a natural identifier from the real world (an ISBN for a book). Many do not, so you add a **surrogate key**, a meaningless number or UUID generated by the database. Lesson 08 covers that choice in detail.

A **weak entity** cannot be identified on its own. A ticket tier called "Early bird" means nothing without its event: every event can have an "Early bird" tier. Its identifier is the parent's key plus a local part, such as `(event_id, tier_no)`. Weak entities usually disappear when their parent does, which maps naturally to `ON DELETE CASCADE`.

## Relationships and cardinality

A relationship connects two entities. On each end you record two numbers:

- **Maximum (cardinality):** can one instance on this side link to one, or to many, on the other side?
- **Minimum (optionality):** must it link to at least one, or can it link to zero?

Read each end separately, as a sentence. "One event is held at **exactly one** venue. One venue hosts **zero or more** events." That gives the venue end `1..1` and the event end `0..N`. Writing both sentences out loud catches most mistakes, because people tend to think only about the direction they care about today.

### The three shapes

| Shape | Sentence test | Example | Where the key goes |
|---|---|---|---|
| One-to-many (1:N) | One A has many B; one B has one A | Venue hosts events | Foreign key on the many side (`event.venue_id`) |
| Many-to-many (M:N) | One A has many B; one B has many A | Events and organizers | A junction table with two foreign keys |
| One-to-one (1:1) | One A has at most one B, and back | Attendee and profile | Foreign key with a `UNIQUE` constraint, or the same primary key |

Here is the ticketing domain with cardinality on every edge. Each label reads from the left node to the right node, then back.

```mermaid
flowchart LR
    V[Venue] -->|"1..1 hosts 0..N"| E[Event]
    E -->|"1..1 offers 1..N"| TT["Ticket tier"]
    TT -->|"1..1 sells 0..N"| T[Ticket]
    A[Attendee] -->|"1..1 holds 0..N"| T
    E -->|"0..N run by 1..N"| O[Organizer]
    A -->|"1..1 has 0..1"| P[Profile]
```

Notice the event-to-organizer edge: many on both sides. That one will need a junction table. Every other edge has "1..1" on one end, so it becomes a foreign key on the other end. The `1..N` between event and ticket tier says an event must have at least one tier; a plain foreign key cannot enforce that, so the application or a deferred check must.

### Optionality becomes NULL or NOT NULL

The minimum on each end translates into a column rule:

- Minimum 1 on the "one" end ("every event has a venue"): the foreign key column is `NOT NULL`.
- Minimum 0 on the "one" end ("a ticket may have a promo code"): the foreign key column is nullable.
- Minimum 1 on the "many" end ("every event has at least one tier"): no single column can say this. You enforce it in the application, in a transaction, or with a trigger.

That third case surprises people. Foreign keys enforce "this child points to a real parent". They cannot enforce "this parent has at least one child". Write that rule down so it does not get lost.

### Relationship attributes

Some facts belong to the relationship, not to either entity. An organizer's role at an event ("host" or "sponsor") is not a fact about the organizer, who might host one event and sponsor another. It is not a fact about the event either. It belongs on the junction table, `event_organizer.role`.

### When a relationship should become an entity

Watch for relationships that grow their own attributes, their own lifecycle and their own relationships. "Attendee attends event" starts as an M:N line. Then you add a price paid, a seat, a check-in time and a refund status. At that point the relationship is really a **ticket**, an entity in its own right, with a 1:N link to the attendee and a 1:N link to the tier. Promoting it early makes the model easier to talk about.

## From ER diagram to tables

Once the diagram is agreed, mapping it to tables is close to mechanical. These rules cover almost every case:

1. **Each strong entity becomes a table** with a primary key.
2. **Each simple attribute becomes a column.** Pick the type and the `NULL` rule from the attribute's meaning.
3. **Each 1:N relationship becomes a foreign key** on the many side, pointing at the one side.
4. **Each M:N relationship becomes a junction table** whose primary key is the pair of foreign keys. Relationship attributes become extra columns.
5. **Each 1:1 relationship becomes a foreign key with `UNIQUE`**, usually on the optional side. Sharing the primary key is a common variant.
6. **Each weak entity becomes a table** whose primary key includes the parent's key.
7. **Each multivalued attribute becomes a child table** with one row per value.

```anim
{
  "type": "table",
  "title": "Mapping the ER design to tables",
  "columns": ["ER element", "Rule", "Result"],
  "frames": [
    { "rows": [["Venue, Event, Attendee", "Strong entity", "One table each"]], "highlight": [[0, 2]], "caption": "Each strong entity becomes a table with a surrogate primary key." },
    { "rows": [["Venue, Event, Attendee", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id NOT NULL"]], "highlight": [[1, 2]], "caption": "The one-to-many edge becomes a foreign key on the many side." },
    { "rows": [["Venue, Event, Attendee", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id NOT NULL"], ["Event and Organizer", "M:N", "event_organizer table"]], "highlight": [[2, 2]], "caption": "The many-to-many edge becomes a junction table with a composite key." },
    { "rows": [["Venue, Event, Attendee", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id NOT NULL"], ["Event and Organizer", "M:N", "event_organizer table"], ["Ticket tier", "Weak entity", "PK (event_id, tier_no)"]], "highlight": [[3, 2]], "caption": "The weak entity borrows its parent's key into its own primary key." },
    { "rows": [["Venue, Event, Attendee", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id NOT NULL"], ["Event and Organizer", "M:N", "event_organizer table"], ["Ticket tier", "Weak entity", "PK (event_id, tier_no)"], ["Attendee and Profile", "1:1 optional", "PK is also FK"]], "highlightRows": [4], "caption": "The optional one-to-one becomes a side table whose key is the attendee key." }
  ]
}
```

Notice that only the many-to-many edge produced a new table. Every other relationship became a column or part of a key.

### Why not an array column for many-to-many?

PostgreSQL has array and JSONB columns, so you could store `organizer_ids bigint[]` on the event. It is tempting and it looks compact. It costs you three things:

- **No foreign keys.** PostgreSQL cannot enforce that every element of an array points at a real organizer. Deleted organizers leave dangling IDs.
- **Awkward queries from the other side.** "Which events does organizer 42 run?" needs `WHERE 42 = ANY (organizer_ids)` and a GIN index, instead of a plain B-tree index on a junction column.
- **No place for relationship attributes.** The role has to become a parallel array or a JSON object, and the two drift apart.

Arrays and JSONB are fine for values that are truly owned by the row and never joined, such as a list of tags you only display. For relationships between entities, use a junction table.

### Indexes the mapping implies

PostgreSQL creates an index for every primary key and `UNIQUE` constraint. It does **not** create one for a foreign key column. A query such as "all events at venue 7" or a `DELETE` on a venue (which must check for referencing events) will scan the whole `event` table unless you add an index on `event.venue_id`. As a rule, index every foreign key column unless you have a reason not to.

MySQL with InnoDB behaves differently: it requires an index on foreign key columns and creates one automatically if none exists. SQLite does not create one, and it does not even enforce foreign keys unless each connection runs `PRAGMA foreign_keys = ON`.

## Worked example

A requirements note from the ticketing team reads:

> Venues host events. Each event happens at one venue at one start time. An event sells tickets in one or more tiers, such as early bird and regular, each with its own price and quota. Attendees buy tickets; one attendee can hold several tickets for the same event. One or more organizers run each event, each in a role such as host or sponsor. Attendees can optionally fill in a profile with a bio and a photo. Emails must be unique regardless of case.

**Step 1: circle the nouns.** Venue, event, start time, ticket, tier, price, quota, attendee, organizer, role, profile, bio, photo, email.

**Step 2: sort nouns into entities and attributes.** Start time, price, quota, role, bio, photo and email are single values with no identity of their own: attributes. Venue, event, tier, ticket, attendee, organizer and profile have identity: entities. Tier is weak, because "Early bird" only means something inside one event. Ticket started life as the verb "buy", but it has a price paid and a purchase time, so it is promoted to an entity.

**Step 3: draw the relationships and write both sentences for each.**

- One event is at exactly one venue; one venue hosts zero or more events. **1:N.**
- One event offers one or more tiers; one tier belongs to exactly one event. **1:N, weak.**
- One tier sells zero or more tickets; one ticket is in exactly one tier. **1:N.**
- One attendee holds zero or more tickets; one ticket belongs to exactly one attendee. **1:N.**
- One event is run by one or more organizers; one organizer runs zero or more events. **M:N with a role.**
- One attendee has zero or one profile; one profile belongs to exactly one attendee. **1:1, optional.**

```mermaid
flowchart TD
    V[venue] -->|"1 to 0..N"| E[event]
    E -->|"1 to 1..N"| TT["ticket_tier (event_id, tier_no)"]
    TT -->|"1 to 0..N"| T[ticket]
    A[attendee] -->|"1 to 0..N"| T
    E -->|"1 to 0..N"| EO[event_organizer]
    O[organizer] -->|"1 to 0..N"| EO
    A -->|"1 to 0..1"| P[attendee_profile]
```

Notice that the many-to-many has turned into two one-to-many edges meeting at `event_organizer`. Every edge now points from a "one" to a "many", so every edge is one foreign key on the lower table.

**Step 4: write the DDL.** PostgreSQL 10 or later, for `GENERATED ALWAYS AS IDENTITY`:

```sql
CREATE TABLE venue (
  venue_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name      text    NOT NULL,
  city      text    NOT NULL,
  capacity  integer NOT NULL CHECK (capacity > 0)
);

CREATE TABLE event (
  event_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  venue_id   bigint      NOT NULL REFERENCES venue (venue_id),
  title      text        NOT NULL,
  starts_at  timestamptz NOT NULL
);
CREATE INDEX ON event (venue_id);

CREATE TABLE organizer (
  organizer_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name         text NOT NULL
);

CREATE TABLE event_organizer (
  event_id     bigint NOT NULL REFERENCES event (event_id) ON DELETE CASCADE,
  organizer_id bigint NOT NULL REFERENCES organizer (organizer_id),
  role         text   NOT NULL DEFAULT 'host',
  PRIMARY KEY (event_id, organizer_id)
);
CREATE INDEX ON event_organizer (organizer_id);

CREATE TABLE ticket_tier (
  event_id  bigint        NOT NULL REFERENCES event (event_id) ON DELETE CASCADE,
  tier_no   smallint      NOT NULL,
  name      text          NOT NULL,
  price     numeric(10,2) NOT NULL CHECK (price >= 0),
  quota     integer       NOT NULL CHECK (quota > 0),
  PRIMARY KEY (event_id, tier_no)
);

CREATE TABLE attendee (
  attendee_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email       text NOT NULL,
  full_name   text NOT NULL
);
CREATE UNIQUE INDEX attendee_email_key ON attendee (lower(email));

CREATE TABLE ticket (
  ticket_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_id     bigint      NOT NULL,
  tier_no      smallint    NOT NULL,
  attendee_id  bigint      NOT NULL REFERENCES attendee (attendee_id),
  purchased_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (event_id, tier_no) REFERENCES ticket_tier (event_id, tier_no)
);
CREATE INDEX ON ticket (attendee_id);
CREATE INDEX ON ticket (event_id, tier_no);

CREATE TABLE attendee_profile (
  attendee_id bigint PRIMARY KEY REFERENCES attendee (attendee_id) ON DELETE CASCADE,
  bio         text,
  avatar_url  text
);
```

Points to check against the requirements:

- "Emails unique regardless of case" became a unique index on `lower(email)`. A plain `UNIQUE (email)` would let `Priya@Example.com` and `priya@example.com` both in.
- "Several tickets for the same event" means there is deliberately **no** unique constraint on `(attendee_id, event_id)` in `ticket`.
- The 1:1 profile shares the attendee's key, so a second profile for the same attendee is impossible by construction.
- "One or more tiers" and "one or more organizers" are minimum-1 rules on the many side. The schema cannot enforce them; the event-creation code must create the event, its tiers and its organizers in one transaction.
- In SQLite, replace `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` with `INTEGER PRIMARY KEY` and turn on `PRAGMA foreign_keys = ON`. In MySQL, use `BIGINT AUTO_INCREMENT PRIMARY KEY`; expression indexes such as `lower(email)` need MySQL 8.0.13 or later, and a case-insensitive collation is the more common approach there.

**Step 5: test the model with the original questions.** "How many events did Priya attend this year?" is now:

```sql
SELECT count(DISTINCT t.event_id)
FROM ticket t
JOIN attendee a ON a.attendee_id = t.attendee_id
JOIN event e    ON e.event_id    = t.event_id
WHERE lower(a.email) = 'priya@example.com'
  AND e.starts_at >= date_trunc('year', now());
```

The unique index finds Priya in a few page reads, the `ticket (attendee_id)` index finds her tickets, and the join to `event` filters by year. With 2 million tickets this touches a few dozen rows instead of 40,000 strings. Changing her email is a one-row `UPDATE`. A new price tier is an `INSERT`, not a new column.

```anim
{
  "type": "graph",
  "title": "Answering 'events Priya attended' through the model",
  "nodes": [
    { "id": "q", "label": "Query", "col": 0, "row": 1 },
    { "id": "a", "label": "attendee", "col": 1, "row": 1 },
    { "id": "t", "label": "ticket", "col": 2, "row": 1 },
    { "id": "e", "label": "event", "col": 3, "row": 1 },
    { "id": "r", "label": "Result", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "q", "to": "a", "label": "lower(email)" },
    { "from": "a", "to": "t", "label": "attendee_id" },
    { "from": "t", "to": "e", "label": "event_id" },
    { "from": "e", "to": "r", "label": "this year" }
  ],
  "frames": [
    { "active": ["q", "a"], "edges": [["q", "a"]], "status": { "a": "1 row" }, "caption": "The unique index on lower(email) finds one attendee row." },
    { "active": ["a", "t"], "edges": [["a", "t"]], "status": { "a": "1 row", "t": "12 rows" }, "caption": "The attendee_id index finds her 12 tickets, an illustrative count." },
    { "active": ["t", "e"], "edges": [["t", "e"]], "status": { "t": "12 rows", "e": "9 events" }, "caption": "Each ticket joins to its event by primary key." },
    { "active": ["e", "r"], "edges": [["e", "r"]], "status": { "r": "7" }, "caption": "Filtering to this year and counting distinct events gives the answer." }
  ]
}
```

Notice that each hop follows one foreign key with an index behind it. The comma-separated design had no hops to follow, only a full scan.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Junction table for M:N | Foreign keys, indexes both ways, room for relationship attributes | One more table and join | Both sides are entities you query from either direction |
| Array or JSONB list in a row | Compact, one read | No foreign keys, harder reverse lookups | Values owned by the row, never joined, such as display tags |
| 1:1 side table | Keeps optional or large columns out of the hot table | Extra join, two inserts | Columns are optional, rarely read, or have different access rules |
| Merge 1:1 into one table | Simpler queries | Many NULL columns, wider rows | Both sides are always present and read together |
| Promote relationship to entity | Clear lifecycle, its own key and attributes | More tables to explain | The link has its own attributes, states or children |
| Composite natural key for weak entity | Encodes ownership, no extra ID | Wider foreign keys in child tables | The child is only ever reached through its parent |

Failure modes to watch for:

- **Missing relationship found late.** A requirement such as "tickets can be transferred" adds a history of owners. If the model only has `ticket.attendee_id`, transfers overwrite the previous owner and the history is lost.
- **Cardinality guessed from today's data.** Every current event has one organizer, so someone models `event.organizer_id`. The first co-hosted event forces a migration of a hot table.
- **Fan traps.** Joining venue to events and venue to staff in the same query multiplies rows: 10 events and 4 staff produce 40 rows, and any sum over events is counted 4 times. The ER diagram shows this risk as two 1:N edges leaving the same node.

## Common mistakes

- **Storing lists in a column:** comma-separated IDs cannot be indexed, constrained or joined. Use a child table or a junction table.
- **Modeling only one direction of a relationship:** "an event has organizers" hides "an organizer has many events". Write both sentences and read the maximum on each end.
- **Treating report names as entities:** a "daily sales summary" table becomes a second source of truth. Model the facts and derive summaries with queries or views.
- **Forgetting to index foreign keys in PostgreSQL:** deletes on the parent and joins from the parent side scan the child table. Add an index on each foreign key column.
- **Putting relationship attributes on an entity:** `organizer.role` breaks as soon as one organizer hosts one event and sponsors another. Put the role on the junction table.
- **Assuming the schema enforces minimum-one rules:** a foreign key cannot require a parent to have children. Enforce it in the transaction that creates them, and test it.

## In an interview

Data modeling comes up as "design the schema for X", usually as the first 10 minutes of a larger design question. Interviewers watch whether you ask about the domain before you write tables.

A strong answer lists the entities, states each relationship as two sentences with cardinality, maps them to tables with keys and foreign keys, points out where the schema cannot enforce a rule, and mentions the indexes the main queries need.

Likely follow-ups:

- **"How would you model a user following other users?"** A self-referencing M:N: a `follow (follower_id, followee_id)` junction table with both columns referencing `user`, a composite primary key, an index on `followee_id`, and a `CHECK (follower_id <> followee_id)`.
- **"Why not put the tags in a JSON array?"** You lose foreign keys and cheap reverse lookups. If tags are entities that you filter and count by, use a junction table. If they are display-only, an array is acceptable.
- **"Where does the price live: on the product or on the order line?"** Both. The product has the current price. The order line copies the price at the time of sale, because it is a fact about that sale and must not change when the product price changes.

## Practice

1. A library lends books. A book title can have many physical copies. A member can borrow many copies over time, and a copy is borrowed by many members over time, one at a time. Each loan has a due date and a return date. List the entities and the cardinality of each relationship.

> [!TIP]
> **Answer:** Entities: `book` (the title), `copy`, `member` and `loan`. Book to copy is 1:N (a copy is one book; a book has 0..N copies). The member-copy link is M:N over time, with attributes, so promote it to the `loan` entity: member to loan is 1:N and copy to loan is 1:N. "One at a time" is a rule on loans: at most one loan per copy with `returned_at IS NULL`. In PostgreSQL, a partial unique index on `loan (copy_id) WHERE returned_at IS NULL` enforces it.

2. An app stores `user.manager_id` referencing `user.user_id`. Product now says some people report to two managers. What is the cardinality change, and what table do you add?

> [!TIP]
> **Answer:** The relationship goes from 1:N (one manager, many reports) to M:N. Add a junction table such as `reporting_line (report_id, manager_id)` with both columns referencing `user`, a composite primary key, an index on `manager_id`, and perhaps a `kind` column for "solid" or "dotted" lines. Migrate existing `manager_id` values into it, then drop the column using the expand-and-contract steps from lesson 10.

3. In the worked example, why does `ticket` reference `ticket_tier` with the pair `(event_id, tier_no)` rather than having separate foreign keys to `event` and to some tier ID?

> [!TIP]
> **Answer:** The tier's key is `(event_id, tier_no)`, so the composite foreign key guarantees the ticket's tier belongs to the ticket's event. Two separate foreign keys could point to event 5 and a tier of event 9, and nothing would stop it.

## Recap

- Model the domain before writing tables: nouns become entities, verbs become relationships.
- Record both the maximum (one or many) and the minimum (zero or one) on each end of every relationship.
- 1:N becomes a foreign key on the many side; M:N becomes a junction table; optional 1:1 becomes a side table with a unique or shared key.
- Weak entities include the parent's key; multivalued attributes become child tables.
- Relationship attributes live on the junction table. Promote a relationship to an entity when it grows its own data.
- Foreign keys cannot enforce "at least one child". Enforce that in the creating transaction.
- In PostgreSQL, index foreign key columns yourself.

## Further reading

- [The Entity-Relationship Model (Chen, 1976)](https://dl.acm.org/doi/10.1145/320434.320440): the paper that introduced ER diagrams and the entity and relationship vocabulary.
- [Database System Concepts companion site](https://db-book.com/): a standard textbook whose ER chapters cover weak entities, cardinality notation and mapping rules in depth.
- [PostgreSQL documentation: Constraints](https://www.postgresql.org/docs/current/ddl-constraints.html): primary keys, foreign keys, unique and check constraints, and referential actions.
- [PostgreSQL documentation: CREATE TABLE](https://www.postgresql.org/docs/current/sql-createtable.html): identity columns and every table-level option used in the example.
- [SQLite documentation: Foreign Key Support](https://www.sqlite.org/foreignkeys.html): why SQLite needs `PRAGMA foreign_keys = ON` and how its enforcement works.
