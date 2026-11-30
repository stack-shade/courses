---
title: "Blob storage, search and specialised stores"
slug: "15-blob-storage-search-and-specialized-stores"
number: 15
module: "building-blocks"
summary: "Object storage and media pipelines, inverted indexes, time-series, geospatial and vector stores."
objectives:
  - "Store and serve large files with object storage and a CDN"
  - "Explain how an inverted index answers a search query"
  - "Pick a specialised store for time-series, geo or vector data"
prerequisites: ["08-storage-engines-and-indexes", "13-caching", "14-asynchronous-messaging"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Amazon S3: uploading objects with presigned URLs"
    url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/PresignedUrlUploadObject.html"
  - title: "Amazon S3: multipart upload limits"
    url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html"
  - title: "Manning, Raghavan, Schütze: Introduction to Information Retrieval"
    url: "https://nlp.stanford.edu/IR-book/"
  - title: "Gorilla: A Fast, Scalable, In-Memory Time Series Database (VLDB 2015)"
    url: "https://www.vldb.org/pvldb/vol8/p1816-teller.pdf"
  - title: "Malkov and Yashunin: Efficient and robust approximate nearest neighbor search using HNSW graphs"
    url: "https://arxiv.org/abs/1603.09320"
  - title: "pgvector: open-source vector similarity search for Postgres"
    url: "https://github.com/pgvector/pgvector"
---

## Why this matters

A learning platform lets teachers upload lecture videos. The first version accepts uploads through the API servers and stores them in a `BYTEA` column in the main database. A 2 GB video takes 3 minutes to upload on a typical home connection, and for those 3 minutes one API worker and one database connection are busy streaming bytes. Twenty teachers uploading at once tie up most of the fleet. The database grows by terabytes, backups take all night, and replicas fall behind copying video data nobody queries.

Students then want to search lecture transcripts. The team tries `WHERE transcript LIKE '%gradient descent%'`. A leading wildcard cannot use a B-tree index, so the database scans every transcript, about 40 GB of text, for each query. Then the product team asks for "find similar lectures", and "show tutoring centres within 5 km", and "plot video start latency per minute for the last 30 days".

Each of these is a different shape of data with a different access pattern. A general-purpose relational database can do a bit of each, and for small data that is the right call. At scale, each shape has a store built for it. This lesson covers the five you meet most: object storage for large files, inverted indexes for text search, time-series stores, geospatial indexes, and vector indexes for similarity.

## Mental model

Think of a library. The **stacks** hold the books themselves: huge, cheap, rarely changed, fetched by call number. The **catalogue** holds small records about each book and points to its call number. The **subject index** at the back of reference books lists every word and the pages it appears on. Specialised indexes answer other questions: a map pinned to the wall for "which branch is near me", a ledger of daily visitor counts, and a librarian who can say "if you liked this book, try these".

```mermaid
flowchart LR
  API["API service"] --> DB["Primary database: metadata"]
  API --> OBJ["Object storage: bytes"]
  OBJ --> CDN["CDN"]
  DB --> CDC["Change stream"]
  CDC --> SRCH["Search index"]
  CDC --> VEC["Vector index"]
  APP["Services"] --> TS["Time-series store"]
```

The key idea: the primary database is the source of truth for **metadata** and relationships. Bytes go to object storage. Search and vector indexes are **derived** stores, fed from the source of truth and rebuildable from it. If a derived index is lost, you replay and rebuild; you do not lose data.

## Object storage

Object storage (Amazon S3, Google Cloud Storage, Azure Blob Storage, and compatible systems such as MinIO or Ceph) stores **objects**: a blob of bytes plus a little metadata, addressed by a bucket and a key such as `videos/2026/11/lec-981/source.mp4`. There are no real directories (the slashes are just characters in the key), no partial in-place updates, and no queries over content. You put whole objects, get whole objects or byte ranges, list keys by prefix, and delete.

In exchange you get very high durability, near-unlimited capacity, low cost per gigabyte, and throughput that scales with the number of parallel requests. Durability comes from storing each object redundantly across devices and facilities, often with **erasure coding**: data is split into k fragments plus m parity fragments, and any k of them can rebuild the object. A 10+4 scheme survives losing any 4 fragments while storing 1.4× the raw size, much cheaper than 3 full copies. Amazon S3 is designed for 99.999999999% (eleven nines) of annual durability per object and has offered strong read-after-write consistency since December 2020; check your provider's documentation for its guarantees.

The standard pattern: **metadata in the database, bytes in object storage.** The `lectures` table has a row with the title, owner, status and the object key. The video itself never touches the database.

### Presigned uploads

Routing uploads through your API servers wastes their workers and bandwidth. Instead, let the client upload **directly** to object storage, using a **presigned URL**: a URL that carries a signature granting permission for one specific operation (PUT this key) until an expiry time.

```mermaid
sequenceDiagram
  participant C as Client
  participant API as API service
  participant DB as Database
  participant S as Object storage
  C->>API: Request upload for a 2 GB video
  API->>DB: Insert lecture, status UPLOADING
  API-->>C: Presigned URL, expires in 15 min
  C->>S: PUT bytes directly
  S-->>API: Object-created event
  API->>DB: Status UPLOADED, enqueue processing
```

The API stays in control of **who** may upload **what**: it authenticates the user, chooses the key (never let the client choose it), and limits the expiry. It can constrain the upload too: a signed content type, and with presigned POST policies a maximum content length, so a client cannot upload 500 GB to a key meant for a profile picture. After upload, an object-created event (or a client callback, verified with a HEAD request) moves the record forward. Downloads work the same way: for private content, the API issues a short-lived presigned GET URL or signed CDN URL.

### Multipart uploads

A single PUT of a 2 GB file over a flaky connection fails often, and a failure at 95% means starting again. **Multipart upload** splits the file into parts uploaded independently and in parallel, then a final "complete" call stitches them into one object.

- **Resumable**: only failed parts are retried.
- **Faster**: several parts upload in parallel, using more bandwidth.
- **Required for very large objects**: S3, for example, documents parts of 5 MiB to 5 GiB (the last part may be smaller), up to 10,000 parts per upload. Check current limits; they change.

With 16 MiB parts, a 2 GB file is about 120 parts. Each part can have its own presigned URL. Incomplete multipart uploads keep their parts (and their cost) until aborted, so add a lifecycle rule that aborts incomplete uploads after a few days.

```anim
{
  "type": "sequence",
  "title": "A 2 GB multipart upload with one failed part",
  "participants": ["Client", "API", "Object storage"],
  "messages": [
    { "from": "Client", "to": "API", "label": "start upload, 2 GB", "caption": "The client asks the API to start an upload." },
    { "from": "API", "to": "Object storage", "label": "create multipart upload", "caption": "The API opens a multipart upload under a key it chooses." },
    { "from": "Object storage", "to": "API", "label": "upload ID", "caption": "Object storage returns an upload ID." },
    { "from": "API", "to": "Client", "label": "upload ID + signed part URLs", "caption": "The API signs one URL per 16 MiB part, about 120 in all." },
    { "from": "Client", "to": "Object storage", "label": "PUT parts 1 to 4 in parallel", "caption": "The client uploads four parts at a time, straight to storage." },
    { "from": "Object storage", "to": "Client", "label": "part 3: connection reset", "caption": "Part 3 fails mid-transfer." },
    { "from": "Client", "to": "Object storage", "label": "retry part 3 only", "caption": "Only those 16 MiB are sent again, not the whole file." },
    { "from": "Client", "to": "API", "label": "complete, 120 part ETags", "caption": "When every part is in, the client asks the API to finish." },
    { "from": "API", "to": "Object storage", "label": "complete multipart upload", "caption": "The API sends the complete call with the part list." },
    { "from": "Object storage", "to": "API", "label": "one 2 GB object", "caption": "Storage stitches the parts into one object." }
  ]
}
```

Notice that the 2 GB of bytes never pass through the API; it only handles the small start, sign and complete calls.

### Media processing pipelines

A raw upload is rarely what you serve. A video needs several resolutions and bitrates (an **adaptive bitrate ladder**, such as 1080p, 720p, 480p and 360p), cut into segments of a few seconds and described by a manifest (HLS or DASH), so the player can switch quality as bandwidth changes. Images need thumbnails and modern formats. Uploads may need malware scanning and content moderation.

This work is slow, CPU- or GPU-heavy and bursty: a perfect fit for the asynchronous patterns from lesson 14.

```mermaid
stateDiagram-v2
  [*] --> Uploading
  Uploading --> Uploaded: object created
  Uploaded --> Processing: job dequeued
  Processing --> Ready: all renditions written
  Processing --> Failed: retries exhausted
  Failed --> Processing: manual retry
  Ready --> [*]
```

A typical pipeline: the object-created event puts a job on a queue; transcoding workers (autoscaled on queue depth) read the source, write each rendition and its segments to an output prefix, and update the record to READY with the manifest key. Design notes:

- **Idempotent jobs.** Key outputs by source object and version (`lec-981/v3/720p/`), so a retried job overwrites its own output instead of creating duplicates.
- **Fan-out per rendition.** One job per rendition, or per chunk of the source, finishes faster and retries less work on failure.
- **Original kept.** Keep the source in a cheaper storage class so you can re-encode when codecs improve.
- **Serve through a CDN.** Segments are immutable, so they cache perfectly. Use byte-range requests for large files and signed URLs or cookies for paid content.

## Search with inverted indexes

### Why LIKE fails

A B-tree index sorts whole values, so it can find `title = 'Linear algebra'` or titles starting with `Linear`. It cannot find a word in the middle of a text field, ignore case and word forms ("descent", "descending"), or rank results by relevance. For that, flip the data around.

### The inverted index

A forward index maps documents to the words they contain. An **inverted index** maps each word (a **term**) to the list of documents containing it, called a **postings list**, just like the index at the back of a book.

Building it starts with **analysis**, which turns text into terms: split into tokens, lowercase, remove punctuation, perhaps remove very common words, and **stem** or lemmatise ("descending" to "descend"). The same analysis must run on queries, or "Descending" will never match "descend".

For three tiny documents:

- doc 1: "Gradient descent explained"
- doc 2: "Stochastic gradient descent in practice"
- doc 3: "Explained: linear regression"

| Term | Postings: doc ID (term frequency, positions) |
|---|---|
| descent | 1 (1, [2]), 2 (1, [3]) |
| explain | 1 (1, [3]), 3 (1, [1]) |
| gradient | 1 (1, [1]), 2 (1, [2]) |
| linear | 3 (1, [2]) |
| practice | 2 (1, [5]) |
| regression | 3 (1, [3]) |
| stochastic | 2 (1, [1]) |

```anim
{
  "type": "table",
  "title": "Building the inverted index one document at a time",
  "columns": ["term", "doc IDs"],
  "frames": [
    { "rows": [["descent", "1"], ["explain", "1"], ["gradient", "1"]], "caption": "Doc 1 is analysed into three terms, each pointing to doc 1." },
    { "rows": [["descent", "1, 2"], ["explain", "1"], ["gradient", "1, 2"], ["practice", "2"], ["stochastic", "2"]], "highlight": [[0, 1], [2, 1]], "caption": "Doc 2 extends two lists and adds two terms; the stop word in is skipped." },
    { "rows": [["descent", "1, 2"], ["explain", "1, 3"], ["gradient", "1, 2"], ["linear", "3"], ["practice", "2"], ["regression", "3"], ["stochastic", "2"]], "highlight": [[1, 1]], "caption": "Doc 3 adds linear and regression; Explained stems to explain." },
    { "rows": [["descent", "1, 2"], ["explain", "1, 3"], ["gradient", "1, 2"], ["linear", "3"], ["practice", "2"], ["regression", "3"], ["stochastic", "2"]], "highlightRows": [0, 2], "caption": "The query gradient descent intersects [1, 2] with [1, 2]: docs 1 and 2." }
  ]
}
```

Notice that each list stays sorted by doc ID as documents arrive, which is what makes intersection a single walk.

The structure has two parts. The **term dictionary** is a sorted structure (or a compact automaton) for finding a term fast, including by prefix. The **postings lists** hold sorted doc IDs, plus term frequencies for scoring and positions for phrase queries. Sorted doc IDs compress very well: store gaps between IDs (delta encoding) and pack small numbers into few bits, so a postings list for a common term with millions of entries takes a few bytes per entry or less.

### Answering a query

The query "gradient descent":

1. Analyse the query into terms `gradient`, `descent`.
2. Fetch both postings lists: [1, 2] and [1, 2].
3. For AND, intersect them by walking both sorted lists in step (skipping ahead with skip pointers on long lists). For OR, merge them.
4. For a phrase query "gradient descent", also check that the positions are adjacent: in doc 1, gradient at 1 and descent at 2. Yes.
5. Score each match. The usual baseline is **BM25**: a term counts more when it appears often in the document (with diminishing returns), counts more when it is rare across the collection (inverse document frequency), and counts less in very long documents.
6. Keep the top k results with a heap. Engines also skip documents that cannot reach the top k (techniques such as WAND or block-max indexes), which is why searching billions of documents takes milliseconds.

### Updating and scaling an index

Search engines built on Lucene (Elasticsearch, OpenSearch, Solr) write the index as **immutable segments**. New documents go to an in-memory buffer that is periodically turned into a new small segment; Elasticsearch does this every 1 second by default ("near real-time" search). Deletes mark documents in a bitmap; an update is a delete plus an add. Background **merges** combine small segments into larger ones and drop deleted documents, much like LSM compaction from lesson 8.

To scale, the index is split into **shards** by document. A query goes to every shard (**scatter**), each returns its top k, and a coordinator merges them (**gather**). Replicas of each shard add read throughput and availability.

Treat the search cluster as a **derived store**. The source of truth stays in the database; a change stream or outbox feeds the index. That means search results lag writes by seconds, and you can rebuild the index from scratch with a new mapping when analysis rules change. Never make the search index the only copy of data.

## Time-series, geospatial and vector stores

### Time-series

Metrics, sensor readings and price ticks share a shape: each point is (series identity, timestamp, value), writes are mostly appends at "now", queries scan recent time ranges and aggregate ("p95 latency per minute for the last 6 hours"), and old data is downsampled then deleted.

Time-series databases (Prometheus, InfluxDB, TimescaleDB, and others) exploit this. They partition by time so retention is "drop the oldest chunk". They store each series' points together and compress them hard: Facebook's Gorilla paper used delta-of-delta encoding for timestamps and XOR encoding for floating-point values and reported an average of about 1.37 bytes per point, down from 16 bytes uncompressed.

The usual failure is **cardinality**: every unique combination of labels is a separate series. Adding a `user_id` label to a request metric with 10 million users creates up to 10 million series and can exhaust the database's memory. Keep labels to bounded sets (status code, region, endpoint).

### Geospatial

"Find places within 5 km" cannot use a normal index on latitude and longitude separately: a range on each gives a square strip, not a circle, and two one-dimensional ranges do not combine efficiently. Geospatial indexes map two dimensions into structures that keep nearby points close together:

- **Geohash** interleaves latitude and longitude bits into a string; points sharing a prefix are in the same cell. Simple and works with any sorted key-value store, but cells near boundaries need neighbour lookups.
- **S2 and H3** divide the sphere into hierarchical cells (squares projected from a cube, and hexagons, respectively). A circle is covered with a small set of cells, each a range of cell IDs.
- **R-trees** (used by PostGIS through GiST indexes) group nearby shapes into nested bounding rectangles.

The query pattern is the same in all of them: use the index to find candidates in cells that cover the search area, then compute the exact distance and filter. For most products, a relational database with a geospatial extension is enough; a dedicated geo store appears when you need very high write rates of moving objects, such as live driver locations.

### Vector indexes

An **embedding** is a list of numbers (for example 768 or 1,536 floats) produced by a machine-learning model, placed so that similar items end up close together. "Find lectures similar to this one" becomes "find the nearest vectors to this vector", measured by cosine similarity or dot product.

Exact nearest-neighbour search compares the query with every vector. For 10 million vectors of 768 dimensions, that is 7.7 billion multiply-adds per query. **Approximate nearest neighbour (ANN)** indexes trade a little accuracy for large speedups:

- **HNSW** builds a layered graph where each vector links to near neighbours; a search greedily walks from a coarse top layer down to the bottom. It gives high recall at low latency but uses a lot of memory.
- **IVF** clusters vectors and searches only the few clusters nearest to the query. Often combined with **product quantisation**, which compresses each vector to a few dozen bytes.

Quality is measured as **recall@k**: of the true 10 nearest neighbours, how many did the index return? You tune parameters (such as HNSW's search width) to trade recall against latency.

Memory math matters. 10 million × 768 dimensions × 4 bytes = **30.7 GB** for raw float32 vectors, before the graph links. Quantisation can cut that 4–30×, at some recall cost.

**When a vector index is appropriate:**

- Similarity by meaning: semantic search, "more like this", deduplicating near-identical content, recommendations from embeddings.
- Retrieval for language-model applications (retrieval-augmented generation), where you fetch passages related to a question.

**When it is not:**

- Exact matches, identifiers, filters and sorting ("orders from customer 42 in March"). Use the database.
- Keyword precision: names, error codes, part numbers. BM25 does better. Many production systems run **hybrid search**: BM25 and vector search together, with results fused or re-ranked.
- Small collections. Below a few million vectors, an extension in your existing database (such as pgvector for PostgreSQL) avoids running a new system. A dedicated vector database earns its place with very large collections, high query rates, or heavy filtered search.

Also remember that vectors depend on the model that made them. Changing the embedding model means re-embedding and re-indexing everything, so keep the source text and treat the vector index as derived.

## Worked example

The learning platform. Assumptions (illustrative): 20,000 lectures uploaded per month, average 1.5 GB source; 2 million students; 30 million video views per month, average 400 MB delivered per view.

**Storage.** Sources: 20,000 × 1.5 GB = 30 TB per month. Renditions add roughly 60% (an illustrative ladder): 18 TB. About 48 TB per month, 576 TB after a year. Move sources older than 90 days to an infrequent-access class.

**Uploads.** Presigned multipart with 16 MiB parts: about 90 parts per 1.5 GB file, 4 in parallel. API servers handle only small "start", "sign part" and "complete" calls.

**Processing.** 20,000 uploads per month is about 670 per day. If one 1-hour lecture takes 20 CPU-minutes per rendition and there are 4 renditions, each lecture needs 80 CPU-minutes, so about 53,600 CPU-minutes per day, or roughly 37 CPU cores busy on average. Uploads cluster on weekdays, so autoscale workers on queue depth with a maximum of, say, 200 cores.

**Delivery.** 30 million views × 400 MB = 12 PB per month. That must come from a CDN. Segments are immutable, so the hit ratio is high; origin egress is a small fraction.

**Search.** 20,000 lectures per month with a 10,000-word transcript each: the index grows by about 200 million term occurrences per month, small for a search cluster. Feed it from the database's change stream; a document becomes searchable a few seconds after it reaches READY.

**Similar lectures.** About 240,000 lectures after a year, embedded as 768-dimension vectors: 240,000 × 768 × 4 bytes = 737 MB. That fits easily in pgvector with an HNSW index in the existing database. No new system needed yet.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Bytes in the database | One system, transactional | Bloated backups, replication lag, worker time | Small files, low volume |
| Object storage plus metadata row | Cheap, durable, scales, CDN-friendly | Two systems to keep in sync | Any file over a few hundred KB |
| Database full-text search | No new system, transactional | Limited ranking and scale | Modest text search |
| Dedicated search engine | Relevance, facets, scale | Derived copy that lags; another cluster | Search is a core feature |
| Vector extension in the database | No new system, joins with filters | Memory on the database, scale limits | Up to a few million vectors |
| Dedicated vector store | Scale, ANN tuning | Another derived store to sync | Large collections, high QPS |

Failure modes:

- **Orphaned objects or records.** A row says READY but the object was never written, or objects exist with no row. Drive state from storage events and run a periodic reconciliation job.
- **Unbounded presigned uploads.** No size limit or long expiry lets anyone store huge files on your bill. Constrain size, type and expiry.
- **Search drifting from the source.** A failed indexing event leaves the index stale for one document forever. Use an outbox or CDC, and periodically reindex.
- **Cardinality explosion.** An unbounded metric label crashes the time-series store. Review labels like schema changes.
- **Silent vector recall loss.** Index parameters or model changes reduce recall without errors. Measure recall@k on a fixed evaluation set.

## Common mistakes

- Streaming uploads through API servers: workers and bandwidth are tied up for minutes. Use presigned direct uploads.
- Letting the client choose the object key: users can overwrite each other's files. The server picks keys.
- Treating the search index as the source of truth: you cannot rebuild after a mapping change. Feed it from the database.
- Using `LIKE '%term%'` for search at scale: full scans, no ranking. Use full-text search or an inverted index.
- Reaching for a vector database for keyword or exact lookups: worse precision and a new system. Use BM25 or the database, and hybrid search where meaning matters.
- Forgetting lifecycle rules: incomplete multipart uploads and old renditions cost money forever. Add expiry and storage-class transitions.

## In an interview

These stores appear inside larger designs: "design YouTube", "design Dropbox", "design a search feature", "design nearby places". Interviewers check whether you put each kind of data in the right place and keep derived stores derived.

A strong answer separates metadata and bytes, uses presigned direct uploads with multipart for large files, describes the async processing pipeline and its states, serves through a CDN, and explains the search index as a derived store with a feed and a rebuild path.

Likely follow-ups:

- **"How do you prevent abuse of presigned URLs?"** The server chooses the key, signs a short expiry, constrains content type and size, and validates the object (type, size, malware scan) before marking it ready.
- **"How does search stay up to date?"** An outbox or change stream feeds indexing consumers; lag is seconds; a full reindex can run in the background into a new index and switch an alias.
- **"Would you add a vector database?"** Only if similarity by meaning is a real requirement and the scale exceeds what an extension in the existing database handles; otherwise start with pgvector or equivalent and hybrid search.

## Practice

1. A 6 GB file is uploaded with 8 MiB parts. How many parts is that, and what part size would you pick for a 600 GB file under a 10,000-part limit?

> [!TIP]
> **Answer:** 6 GB ≈ 6,000 MB ÷ 8.39 MB ≈ 716 parts (about 768 if you count 6 GiB ÷ 8 MiB). For 600 GB, the part size must be at least 600 GB ÷ 10,000 = 60 MB; choose 64 MiB or larger to leave margin.

2. Using the three-document example index, which documents match the query `explained AND regression`, and why does analysis matter here?

> [!TIP]
> **Answer:** Analysis turns "explained" into `explain`, whose postings are [1, 3]. `regression` has [3]. The intersection is doc 3. Without the same stemming on queries and documents, "explained" would not match the stored term `explain`.

3. A team wants to store 50 million 1,024-dimension float32 embeddings. How much memory do the raw vectors need, and what are two ways to reduce it?

> [!TIP]
> **Answer:** 50,000,000 × 1,024 × 4 bytes = 204.8 GB. Reduce it with quantisation (8-bit scalar or product quantisation, cutting 4× or more) or with smaller embeddings (fewer dimensions), and accept some recall loss measured against an evaluation set.

## Recap

- Keep metadata in the database and bytes in object storage; serve bytes through a CDN.
- Presigned URLs let clients upload directly while the server controls key, size, type and expiry.
- Multipart uploads make large files resumable and parallel; add lifecycle rules for incomplete uploads.
- Media processing is an async pipeline with explicit states and idempotent, versioned outputs.
- An inverted index maps terms to sorted postings lists; queries intersect lists and rank with BM25.
- Search and vector indexes are derived stores fed by CDC or an outbox and rebuildable from the source.
- Time-series stores compress per-series appends and suffer from label cardinality; geo indexes cover areas with cells.
- Use a vector index for similarity by meaning, not for exact lookups; start inside your existing database when small.

## Further reading

- [Amazon S3 presigned URL uploads](https://docs.aws.amazon.com/AmazonS3/latest/userguide/PresignedUrlUploadObject.html): how one major object store scopes and signs direct uploads.
- [Amazon S3 multipart upload limits](https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html): part sizes and counts to check against your design (limits change, so check the current page before relying on a number).
- [Introduction to Information Retrieval](https://nlp.stanford.edu/IR-book/): the free textbook on inverted indexes, postings compression and ranking.
- [Gorilla (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf): one company's time-series compression scheme and why it works.
- [HNSW paper](https://arxiv.org/abs/1603.09320): the graph-based approximate nearest-neighbour index used by most vector stores.
- [pgvector](https://github.com/pgvector/pgvector): vector similarity search inside PostgreSQL, a sensible starting point before a dedicated store.
