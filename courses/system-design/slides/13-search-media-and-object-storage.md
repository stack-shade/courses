---
theme: default
title: "Search, media and object storage"
info: "StackShade · System Design · Lesson 13"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/13-search-media-and-object-storage.md
---

# Search, media and object storage

Lesson 13 · Building blocks

Data that does not fit in rows

<!-- Say: Two kinds of data break the row-and-B-tree model: text people search, and large files. Today we cover inverted indexes and ranking, then object storage, uploads, processing and CDN delivery. -->

---

# The recipe site

- `ILIKE '%garlic%'` → 3 s full scan
- "garlics" finds nothing
- 300 MB video upload ties a thread for 90 s
- 4 TB backup, 3.8 TB of it photos

<!-- Say: Every one of these is a sign the data is in the wrong kind of store. -->

---

# Mental models

<v-clicks>

- **Search** = the index at the back of a textbook
- Look up the word, get the pages
- **Object storage** = a coat check
- Hand in bytes, get a key; no editing one sleeve

</v-clicks>

<!-- Say: The book index is built once and read many times. The coat check never runs out of hooks and does not care what is in the pockets. -->

---

# Analysis pipeline

"Garlic-butter Shrimp, 20 min!"

→ tokenize → lowercase → stop words → stem → synonyms

`garlic` `butter` `shrimp` `20` `min`

**Same analyzer at index and query time**

<!-- Say: If the query is not analyzed the same way as the documents, Garlics with a capital G and an s never matches garlic. -->

---

# Inverted index

```mermaid
flowchart LR
  Q["query: garlic chicken"] --> T1["garlic → 1, 2"]
  Q --> T3["chicken → 2, 3"]
  T1 --> R["∩ = doc 2"]
  T3 --> R
```

<!-- Say: Each term maps to a sorted, compressed list of document IDs. A query becomes an intersection of short lists, with no document scanned. Lucene stores these as immutable segments, much like LSM SSTables. -->

---

# Ranking

- **TF**: more mentions, more relevant
- **IDF** = `log(N / df)`: rare words matter more
- ln(10⁶ / 600,000) ≈ 0.51 for "salt"
- ln(10⁶ / 2,000) ≈ 6.21 for "saffron"

<!-- Say: A match on saffron tells you twelve times more than a match on salt. -->

---

# BM25

TF-IDF plus:

<v-clicks>

- **Saturation** (`k1 ≈ 1.2`): the 8th mention adds little
- **Length normalization** (`b ≈ 0.75`): short docs win ties
- Then blend with recency, popularity, learned ranking

</v-clicks>

<!-- Say: BM25 is Lucene's default. Real products blend it with other signals and often re-rank the top few hundred results with a model. -->

---

# Keeping the index in sync

```mermaid
flowchart LR
  App --> DB[(DB)]
  DB -->|CDC| Log[(Change log)]
  Log --> Idx[Indexers]
  Idx -->|bulk| S[(Search)]
```

Rebuild into a new index, swap the alias

<!-- Say: The index is derived data, like a cache. The app writes only to the database; changes flow from the log in bulk. Search is eventually consistent, about one second by default in Elasticsearch. -->

---

# Object storage model

- Flat namespace: bucket + key
- Immutable objects, new version on write
- S3 designed for 11 nines durability
- DB holds **metadata + key**, not bytes

<!-- Say: Keys look like paths but there are no real directories. Store the key and metadata in your database and the bytes in the bucket. -->

---

# Presigned upload

```mermaid
sequenceDiagram
  participant C as Client
  participant API
  participant S3 as Object store
  C->>API: POST /uploads
  API-->>C: presigned PUT URL (15 min)
  C->>S3: PUT bytes
  S3-->>API: object-created event
```

<!-- Say: The API authorizes and signs a URL for one key and one operation. Bytes go straight to storage, never through your app servers. Limit expiry, size and content type. -->

---

# Multipart upload

- 300 MB video → 30 parts of 10 MB
- Parallel, retried individually
- S3: 5 MB to 5 GB per part, up to 10,000 parts
- Lifecycle rule: abort incomplete uploads

<!-- Say: A dropped connection now costs one 10 megabyte part, not the whole file. And orphaned parts are billed, so clean them up. -->

---

# Processing pipeline

validate → scan → strip metadata → thumbnails → transcode (HLS/DASH)

- Each step a queue consumer, idempotent by key
- Status: `pending → processing → ready | failed`

<!-- Say: This is Lesson 11 applied to media. Deterministic output keys make retries safe. -->

---

# CDN delivery

- Immutable versioned URLs + `max-age=31536000, immutable`
- Clean cache key: drop `utm_*`, keep `?w=320`
- Private media: signed URLs or cookies

300 M views × 150 KB = 45 TB → **2.25 TB origin at 95% hits**

<!-- Say: The CDN cuts latency and origin egress. Cache key noise is the usual reason a CDN hit ratio is mysteriously low. -->

---

# Failure modes

- Index drift: deleted items still searchable
- Orphaned objects and rows
- Public bucket leak
- Processing backlog during spikes

<!-- Say: Reconcile counts between the database and the index, block public access at the account level, and autoscale processors on queue age. -->

---

# Recap

- Inverted index + matching analyzer + BM25
- Index is derived data: CDC, bulk, rebuildable
- Bytes in object storage, metadata in DB
- Presigned multipart uploads, async processing, CDN

<!-- Say: Put each kind of data in the store built for it, and connect them with the patterns you already know: queues, caches and derived data. -->

---

# Next

**Lesson 14: Security fundamentals**

Apply it: search autocomplete and video streaming case studies

<!-- Say: Presigned URLs and public buckets hinted at it. Next lesson is security: threat modeling, authentication, OAuth, TLS, secrets and abuse prevention. -->
