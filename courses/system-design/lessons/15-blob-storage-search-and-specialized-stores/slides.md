---
title: "Blob storage, search and specialised stores"
subtitle: "The right store for files, text, time, places and meaning"
---

<!-- layout: title -->
# Blob storage, search and specialised stores
Files, text, time, places and meaning.

???
A general-purpose database can do a little of everything. At scale, some shapes of data deserve a store built for them. This lesson covers object storage and media pipelines, inverted indexes, and time-series, geospatial and vector stores.

---

<!-- layout: numbers -->
# One database doing everything
- **2 GB** video streamed through an API worker for **3 min**
- **40 GB** of transcripts scanned per `LIKE` query
- **Terabytes** of video in nightly database backups

???
Here is an illustrative platform that put videos in the database and searched with LIKE. Uploads tie up workers and connections, every search scans every transcript, and backups balloon. Each problem has a store built to solve it.

---

<!-- layout: diagram -->
# Source of truth and derived stores
```mermaid
flowchart LR
  API["API"] --> DB["Database: metadata"]
  API --> OBJ["Object storage: bytes"]
  OBJ --> CDN["CDN"]
  DB --> CDC["Change stream"]
  CDC --> S["Search index"]
  CDC --> V["Vector index"]
```
Derived stores can be rebuilt from the source.

???
The database holds metadata and relationships. Bytes live in object storage and are served by a CDN. Search and vector indexes are fed from a change stream. If a derived index is lost or its rules change, you rebuild it.

---

<!-- layout: bullets -->
# Object storage
- Whole objects by bucket and key; no in-place edits
- Prefix listing, byte-range reads, no content queries
- Erasure coding: **10+4** survives 4 losses at 1.4× size
- Metadata row in the database, bytes in the bucket

???
Object storage trades features for scale. You put and get whole objects, list keys by prefix and read byte ranges. Durability comes from spreading fragments across devices, often with erasure coding. The pattern is always a metadata row plus an object key.

---

<!-- layout: diagram -->
# Presigned direct upload
```mermaid
sequenceDiagram
  participant C as Client
  participant API as API
  participant S as Object storage
  C->>API: Ask to upload
  API-->>C: Presigned URL, 15 min
  C->>S: PUT bytes directly
  S-->>API: Object-created event
```
The API decides who uploads what; the bytes skip it.

???
The client asks the API for permission. The API authenticates the user, picks the key, and signs a short-lived URL for that one operation. The client uploads straight to storage, and a storage event tells the API the upload finished. Workers never stream bytes.

---

<!-- layout: bullets -->
# Lock down presigned URLs
- Server chooses the key, never the client
- Short expiry, minutes not days
- Constrain content type and maximum size
- Validate, scan, then mark the object ready

???
A presigned URL is a capability. Whoever holds it can perform that operation until it expires. So keep expiry short, choose keys on the server, constrain type and size, and only mark the upload ready after you check it.

---

<!-- layout: numbers -->
# Multipart uploads
- **5 MiB – 5 GiB** per part in S3's documented limits
- **10,000** parts maximum per upload
- **~90 parts** for 1.5 GB at 16 MiB
- **Resume** by retrying only failed parts

???
Multipart splits a large file into parts uploaded in parallel and then stitched together. A failure costs one part, not the whole file. Check your provider's current limits. And add a lifecycle rule that aborts incomplete uploads, or their parts cost money forever.

---

<!-- layout: anim -->
# Multipart: retry a part, not the file
```anim
{
  "type": "sequence",
  "title": "A 2 GB upload in 16 MiB parts",
  "participants": ["Client", "API", "Object storage"],
  "messages": [
    { "from": "API", "to": "Client", "label": "upload ID + signed part URLs", "caption": "The API signs about 120 part URLs." },
    { "from": "Client", "to": "Object storage", "label": "PUT parts 1 to 4 in parallel", "caption": "Parts go straight to storage, four at a time." },
    { "from": "Object storage", "to": "Client", "label": "part 3: connection reset", "caption": "Part 3 fails." },
    { "from": "Client", "to": "Object storage", "label": "retry part 3 only", "caption": "Only 16 MiB is resent." },
    { "from": "API", "to": "Object storage", "label": "complete multipart upload", "caption": "The API stitches the parts into one object." }
  ]
}
```

???
The API hands the client an upload ID and a signed URL for each sixteen mebibyte part, about one hundred and twenty for two gigabytes. The client uploads four parts at a time directly to storage. When part three fails, only that part is sent again. Finally the API issues the complete call and storage joins the parts into one object.

---

<!-- layout: diagram -->
# Media pipeline states
```mermaid
stateDiagram-v2
  [*] --> Uploading
  Uploading --> Uploaded
  Uploaded --> Processing
  Processing --> Ready
  Processing --> Failed
  Failed --> Processing
  Ready --> [*]
```
Outputs keyed by source and version, so retries are idempotent.

???
After upload, a queue job transcodes the source into an adaptive bitrate ladder of segmented renditions with a manifest. Workers autoscale on queue depth. Writing outputs under a versioned prefix means a retried job overwrites its own work. Segments are immutable, so the CDN caches them perfectly.

---

<!-- layout: statement -->
# An inverted index is the index at the back of a book
Each term points to the documents that contain it.

???
A B-tree sorts whole values, so it cannot find a word in the middle of text or rank results. An inverted index flips the data: for each term, a sorted list of the documents containing it, with counts and positions.

---

<!-- layout: code -->
# Postings lists
```text
docs: 1 "Gradient descent explained"
      2 "Stochastic gradient descent in practice"
      3 "Explained: linear regression"

descent   -> 1, 2
explain   -> 1, 3
gradient  -> 1, 2
"gradient AND descent" -> intersect -> 1, 2
```

???
Analysis lowercases and stems the text, so explained becomes explain. Each term has a sorted postings list. A query intersects lists by walking them in step. Positions let you check phrases, and BM25 ranks the matches.

---

<!-- layout: anim -->
# Answering a query from postings
```anim
{
  "type": "table",
  "title": "Postings from the three example documents",
  "columns": ["term", "doc IDs"],
  "frames": [
    { "rows": [["descent", "1, 2"], ["explain", "1, 3"], ["gradient", "1, 2"], ["regression", "3"]], "caption": "Four terms and their sorted postings lists." },
    { "rows": [["descent", "1, 2"], ["explain", "1, 3"], ["gradient", "1, 2"], ["regression", "3"]], "highlightRows": [0, 2], "caption": "gradient descent: intersect [1, 2] with [1, 2] to get docs 1 and 2." },
    { "rows": [["descent", "1, 2"], ["explain", "1, 3"], ["gradient", "1, 2"], ["regression", "3"]], "highlightRows": [1, 3], "caption": "explained AND regression: [1, 3] meets [3], so only doc 3." }
  ]
}
```

???
Here are four terms from our three documents, each with a sorted list of doc IDs. For gradient descent we fetch two lists and intersect them, which gives docs one and two. For explained and regression, analysis first turns explained into explain, and the intersection is doc three. The engine never reads a document to find matches.

---

<!-- layout: bullets -->
# How search engines stay fast and fresh
- Sorted doc IDs, delta-encoded, compress tightly
- Immutable segments, refreshed about every second
- Background merges drop deleted documents
- Shards scatter the query; a coordinator gathers top k
- Feed from CDC or an outbox; never the only copy

???
Postings compress well because they are sorted. New documents become small segments, searchable after a refresh, and merges tidy up like LSM compaction. Big indexes are sharded by document. And the index is always derived from the database.

---

<!-- layout: bullets -->
# Time-series and geospatial
- Time-series: append at now, query recent ranges
- Gorilla compression: about **1.37 bytes** per point
- Beware label cardinality: one series per combination
- Geo: cover the area with cells, then filter exactly
- Geohash, S2, H3, R-trees; PostGIS often suffices

???
Time-series stores partition by time and compress each series hard. Their classic failure is an unbounded label like user ID creating millions of series. Geospatial indexes turn two dimensions into cells. You find candidates in the cells covering a circle, then compute exact distances.

---

<!-- layout: numbers -->
# Vector indexes
- **768** floats per embedding, for example
- **30.7 GB** for 10 million raw float32 vectors
- **recall@10** measures what approximate search misses

???
An embedding places similar items near each other. Exact search compares against every vector, so we use approximate indexes like HNSW graphs or IVF clusters. They trade a little recall for big speedups. Memory adds up fast, which is why quantisation exists.

---

<!-- layout: compare -->
# When a vector index fits
## Use it for
- Similarity by meaning
- "More like this" and recommendations
- Retrieval for language-model apps
## Avoid it for
- Exact IDs, filters and sorting
- Names, error codes, part numbers
- Small collections a database extension handles

???
Vector search shines when the question is about meaning. It is the wrong tool for exact lookups and keyword precision, where BM25 or the database does better. Hybrid search combines both. Under a few million vectors, an extension like pgvector in your existing database is usually enough.

---

<!-- layout: numbers -->
# Worked example: lecture platform
- **48 TB/month** of sources and renditions
- **12 PB/month** delivered, so a CDN is mandatory
- **~37 cores** of average transcoding load
- **737 MB** of vectors for 240,000 lectures

???
Twenty thousand uploads a month at one and a half gigabytes, plus renditions, is about forty-eight terabytes. Thirty million views at four hundred megabytes is twelve petabytes, which only a CDN can serve. Transcoding averages around thirty-seven cores. And the similarity index fits in the existing database.

---

<!-- layout: quiz -->
# Where should search results come from if the index is lost?
- They are gone; the index was the only copy
- Rebuild the index from the database via a reindex or replay (correct)
- Restore from the CDN cache
- Read them from object storage metadata

???
The search index is a derived store. The database remains the source of truth, so you rebuild by reindexing from it or replaying the change stream. That is also how you change analysis rules safely: build a new index and switch an alias.

---

<!-- layout: recap -->
# Recap
- Metadata in the database, bytes in object storage, served by CDN
- Presigned, multipart uploads with tight constraints
- Async media pipelines with versioned, idempotent outputs
- Inverted index: terms to sorted postings, ranked by BM25
- Time-series, geo and vector stores fit specific shapes
- Derived stores are fed from, and rebuildable from, the source

???
Match each shape of data to a store built for it, but keep one source of truth. That closes the building-blocks module. The next module asks what changes when all these pieces run on many machines that fail independently.
