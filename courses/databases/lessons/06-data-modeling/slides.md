---
title: "Data modeling"
subtitle: "Module 2: Schema design"
---

<!-- layout: title -->
# Data modeling
From a requirements note to tables that match the shape of the data.

???
In this lesson we turn written requirements into an entity-relationship design and then into PostgreSQL tables. The key skill is reading cardinality, because it decides where every foreign key goes.

---

<!-- layout: numbers -->
# One text column, three broken features
- **40,000** events, each with a comma-separated attendee list
- **2 million** tickets with no table of their own
- **37** strings to edit when one email changes
- **0** places to store a price per ticket

???
Here is a weekend app that stored attendees as a string. A simple question like how many events one person attended needs a full scan and string parsing. These are modeling problems, not performance problems, and a bigger server will not fix them.

---

<!-- layout: diagram -->
# The modeling pipeline
```mermaid
flowchart LR
    R["Requirements"] --> N["Entities"]
    R --> V["Relationships"]
    N --> T["Tables"]
    V --> C["Cardinality"]
    C --> F["Foreign keys or junction tables"]
    T --> S["Schema"]
    F --> S
```
Entities become tables. Cardinality decides what relationships become.

???
Circle the nouns to find entities, draw lines for the verbs, and write numbers on each end of each line. Entities map almost directly to tables. Relationships only become tables when they are many-to-many.

---

<!-- layout: section -->
# Entities and attributes
What deserves its own table?

???
First we decide which nouns are entities and which are just facts about something else. Getting this wrong is what produced the comma-separated attendee list.

---

<!-- layout: bullets -->
# Is this noun an entity?
- Does it have its **own identity**?
- Do you store **several facts** about it?
- Does it live on **its own timeline**?
- Synonyms and report names are **not** new entities

???
Two attendees with the same name are still two people, so attendee is an entity. A price of 799 is just a value, so it is an attribute. A venue exists before and after any event, which is a strong sign that it is an entity.

---

<!-- layout: compare -->
# Attribute shape decides the mapping
## One column
- Simple: `capacity`
- Optional: nullable `bio`
- Derived: usually a query, not a column
## More than one column
- Composite: street, city, postcode
- Multivalued: a child table, one row per value
- Weak entity: parent key in its primary key

???
Simple attributes are one column each. A multivalued attribute, such as several phone numbers, needs a child table. That is exactly what the weekend app got wrong when it stored a list in one string.

---

<!-- layout: section -->
# Relationships and cardinality
Read every relationship in both directions.

???
Now we connect the entities. For each relationship we record a maximum and a minimum on each end.

---

<!-- layout: bullets -->
# Two numbers on each end
- **Maximum:** one or many on the other side?
- **Minimum:** zero or at least one?
- Say both sentences out loud
- "One event, exactly one venue. One venue, zero or more events."

???
The maximum is cardinality and the minimum is optionality. Reading both directions catches most mistakes, because people tend to think only about the direction they need today. Here the venue end is one-to-one and the event end is zero-to-many.

---

<!-- layout: diagram -->
# The ticketing domain
```mermaid
flowchart LR
    V[Venue] -->|"1..1 hosts 0..N"| E[Event]
    E -->|"1..1 offers 1..N"| TT["Ticket tier"]
    TT -->|"1..1 sells 0..N"| T[Ticket]
    A[Attendee] -->|"1..1 holds 0..N"| T
    E -->|"0..N run by 1..N"| O[Organizer]
    A -->|"1..1 has 0..1"| P[Profile]
```
Only event and organizer is many on both sides.

???
Every edge with a one on one end becomes a foreign key on the other end. The event-to-organizer edge is many-to-many, so it needs a junction table. The profile edge is an optional one-to-one.

---

<!-- layout: compare -->
# Optionality becomes a column rule
## The schema can enforce
- Min 1 on the one end: FK `NOT NULL`
- Min 0 on the one end: nullable FK
- Max 1 both ways: `UNIQUE` FK
## The schema cannot enforce
- "Every event has at least one tier"
- Needs the creating transaction
- Or a deferred trigger check

???
Foreign keys prove that a child points to a real parent. They cannot prove that a parent has children. Write those minimum-one rules down and enforce them in the code that creates the rows together.

---

<!-- layout: anim -->
# Mapping the design to tables

```anim
{
  "type": "table",
  "title": "ER element to table",
  "columns": ["ER element", "Rule", "Result"],
  "frames": [
    { "rows": [["Venue, Event", "Strong entity", "One table each"]], "highlight": [[0, 2]], "caption": "Strong entities become tables." },
    { "rows": [["Venue, Event", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id"]], "highlight": [[1, 2]], "caption": "One-to-many becomes a foreign key on the many side." },
    { "rows": [["Venue, Event", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id"], ["Event, Organizer", "M:N", "event_organizer"]], "highlight": [[2, 2]], "caption": "Many-to-many becomes a junction table." },
    { "rows": [["Venue, Event", "Strong entity", "One table each"], ["Venue hosts Event", "1:N", "event.venue_id"], ["Event, Organizer", "M:N", "event_organizer"], ["Ticket tier", "Weak", "PK (event_id, tier_no)"]], "highlightRows": [3], "caption": "A weak entity borrows its parent's key." }
  ]
}
```

Only the many-to-many relationship created a new table.

???
Strong entities each get a table. The one-to-many relationship between venue and event becomes the venue_id column on event. The many-to-many relationship between event and organizer becomes a junction table. The ticket tier is weak, so its key is the event key plus a tier number.

---

<!-- layout: code -->
# The junction table
```sql
CREATE TABLE event_organizer (
  event_id     bigint NOT NULL
               REFERENCES event (event_id) ON DELETE CASCADE,
  organizer_id bigint NOT NULL
               REFERENCES organizer (organizer_id),
  role         text   NOT NULL DEFAULT 'host',
  PRIMARY KEY (event_id, organizer_id)
);
CREATE INDEX ON event_organizer (organizer_id);
```

???
The primary key is the pair of foreign keys, which also stops duplicate links. The role lives here because it describes the link, not either entity. The second index serves lookups from the organizer side, since the primary key index starts with event_id.

---

<!-- layout: bullets -->
# Why not an array of IDs?
- No foreign keys on array elements
- Reverse lookups need `= ANY` and a GIN index
- Nowhere clean for relationship attributes
- Fine for display-only values owned by the row

???
PostgreSQL lets you store a bigint array, and it looks compact. But nothing stops dangling IDs, queries from the other side get awkward, and the role has nowhere to go. Keep arrays for values that are never joined.

---

<!-- layout: statement -->
# PostgreSQL does not index foreign keys for you
Add an index on every foreign key column unless you have a reason not to.

???
Primary keys and unique constraints get indexes automatically. Foreign key columns do not. Without one, deleting a venue or listing its events scans the whole event table. MySQL's InnoDB creates the index for you; SQLite does not, and it needs PRAGMA foreign_keys equals ON to enforce foreign keys at all.

---

<!-- layout: anim -->
# The original question, answered by joins

```anim
{
  "type": "graph",
  "title": "Events Priya attended",
  "nodes": [
    { "id": "q", "label": "Query", "col": 0, "row": 1 },
    { "id": "a", "label": "attendee", "col": 1, "row": 1 },
    { "id": "t", "label": "ticket", "col": 2, "row": 1 },
    { "id": "e", "label": "event", "col": 3, "row": 1 }
  ],
  "edges": [
    { "from": "q", "to": "a", "label": "lower(email)" },
    { "from": "a", "to": "t", "label": "attendee_id" },
    { "from": "t", "to": "e", "label": "event_id" }
  ],
  "frames": [
    { "active": ["q", "a"], "edges": [["q", "a"]], "status": { "a": "1 row" }, "caption": "A unique index finds one attendee." },
    { "active": ["a", "t"], "edges": [["a", "t"]], "status": { "t": "12 rows" }, "caption": "An index on attendee_id finds her tickets." },
    { "active": ["t", "e"], "edges": [["t", "e"]], "status": { "e": "7 this year" }, "caption": "Join to event and filter by year." }
  ]
}
```

A few dozen rows instead of 40,000 strings. Counts are illustrative.

???
The query starts at the unique index on lowercase email and finds one attendee. It follows the attendee_id index to her tickets, then joins each ticket to its event by primary key. Changing her email is now a single-row update.

---

<!-- layout: quiz -->
# A user can follow many users and be followed by many. What do you build?
- A `followed_ids` array on `user`
- A `follower_id` column on `user`
- A `follow` junction table with two keys to `user` (correct)
- A JSON document per user

???
Following is many-to-many on the same entity. A junction table with follower_id and followee_id, a composite primary key, an index on followee_id and a check that the two differ is the standard answer. A single column can hold only one follower.

---

<!-- layout: recap -->
# Recap
- Nouns become entities, verbs become relationships
- Record maximum and minimum on **both ends**
- 1:N is a foreign key; M:N is a **junction table**
- Relationship attributes live on the junction table
- Minimum-one rules need the creating transaction
- Index foreign keys yourself in PostgreSQL

???
That is the modeling workflow. Next lesson we check a design for hidden redundancy with functional dependencies and normal forms, and decide when to keep a copy on purpose.
