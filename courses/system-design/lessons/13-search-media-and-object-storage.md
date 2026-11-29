---
title: "Search, media and object storage"
slug: 13-search-media-and-object-storage
order: 13
stage: B
module: building-blocks
summary: "Build full-text search on an inverted index and handle large files with object storage, presigned uploads, processing pipelines and CDN delivery."
level: intermediate
estimatedMinutes: 55
status: draft
prerequisites: [07-storage-engine-internals, 08-caching, 11-asynchronous-processing]
objectives:
  - "Explain how an inverted index answers a text query and why tokenization choices matter"
  - "Calculate a simple TF-IDF or BM25-style score and explain what it rewards"
  - "Design an index update pipeline that keeps search in sync with the source database"
  - "Design an upload path with presigned URLs, multipart upload and an asynchronous processing pipeline"
  - "Choose CDN cache keys and TTLs for media and estimate egress savings"
tags: [search, object-storage, media, cdn]
related:
  - ../case-studies/07-file-storage-and-sync.md
  - ../case-studies/08-video-streaming.md
  - ../case-studies/09-search-autocomplete.md
  - ../labs/06-queue-workers-and-retries.md
slides: ../slides/13-search-media-and-object-storage.md
video: null
lastReviewed: 2026-11-29
---

# Search, media and object storage

## Why this matters

A recipe-sharing site lets people upload photos and short videos and search for recipes. The first version stores images as `BYTEA` columns in PostgreSQL and searches with `WHERE body ILIKE '%garlic%'`. At 200,000 recipes the search takes 3 s, because `ILIKE` with a leading wildcard cannot use a B-tree index and must scan every row. A search for "garlics" finds nothing. Uploads of a 300 MB video tie up an app server thread for 90 s, time out on mobile networks, and restart from zero. The database backup has grown to 4 TB, of which 3.8 TB is photos.

Two kinds of data do not fit the row-and-index model of Lessons 06 and 07. **Text that people search** needs a structure that maps words to documents, not documents to words. **Large binary files** need storage that is cheap per byte, scales without limits, and can be served straight to users from the edge. This lesson covers both, because they meet in nearly every product: users upload media, the system processes it, and other users find it through search.

## Mental model

**Search** works like the index at the back of a textbook. You do not read every page to find "photosynthesis"; you look it up in the index, which lists pages 42, 87 and 301. The index is built once and read many times. A search engine is that index for millions of documents, plus a rule for ordering the pages so the most useful one comes first.

**Object storage** works like a coat check. You hand over a coat (bytes), get a ticket (a key such as `uploads/2026/11/abc123.jpg`), and later present the ticket to get the same coat back. You cannot alter one sleeve; you hand in a new coat. The coat check does not care what is in the pockets, and it never runs out of hooks.

Precisely:

- An **inverted index** maps each term to a **postings list**: the documents that contain it, often with positions and counts.
- **Object storage** is a flat namespace of immutable objects addressed by bucket and key, accessed over HTTP, with each object stored durably as a unit along with metadata. Amazon S3 and compatible stores (Google Cloud Storage, Azure Blob Storage, MinIO, Ceph RGW) follow this model.

## How it works

### Tokenization and analysis

Before indexing, text passes through an **analyzer**:

1. **Tokenize:** split "Garlic-butter Shrimp, 20 min!" into `Garlic`, `butter`, `Shrimp`, `20`, `min`.
2. **Normalize:** lowercase, strip accents (`crème` to `creme`).
3. **Remove stop words** (optional): drop `the`, `and`.
4. **Stem or lemmatize:** reduce word forms to a common root: `garlics` to `garlic`, `baking` and `baked` to `bake` (Porter or Snowball stemmers for English).
5. **Expand** (optional): synonyms (`scallion` and `green onion`), or n-grams for prefix and typo-tolerant matching in autocomplete.

The same analyzer must run on the query, or "Garlics" in the query will not match `garlic` in the index. Language matters: Chinese and Japanese have no spaces between words and need dictionary-based segmentation.

### The inverted index

```mermaid
flowchart LR
  subgraph Docs
    D1["doc 1: garlic butter shrimp"]
    D2["doc 2: lemon garlic chicken"]
    D3["doc 3: butter chicken"]
  end
  subgraph Index["Inverted index"]
    T1["garlic → 1, 2"]
    T2["butter → 1, 3"]
    T3["chicken → 2, 3"]
    T4["shrimp → 1"]
    T5["lemon → 2"]
  end
  D1 --> T1
  D2 --> T1
  D1 --> T2
  D3 --> T2
```

Notice that a query for "garlic chicken" becomes an intersection of two short sorted lists, `{1, 2} ∩ {2, 3} = {2}`, without reading any document.

Postings lists are sorted by document ID and compressed (delta encoding plus variable-byte or bit-packing), so lists of millions of IDs fit in memory and intersect quickly. Lucene, which powers Elasticsearch, OpenSearch and Solr, writes the index as immutable **segments**, much like the SSTables of an LSM tree from Lesson 07: new documents go into a new small segment, deletes are marked in a bitmap, and background merges combine segments.

### Ranking: TF-IDF and BM25

Matching finds candidates; ranking orders them. Two intuitions:

- **Term frequency (TF):** a document that mentions "garlic" 8 times is probably more about garlic than one mentioning it once.
- **Inverse document frequency (IDF):** a match on a rare word ("saffron") says more than a match on a common one ("salt"). `IDF = log(N / df)`, where `N` is the number of documents and `df` is how many contain the term.

**TF-IDF** multiplies the two. **BM25**, the default in Lucene since version 6, improves it in two ways: term frequency **saturates** (the 8th mention adds far less than the 2nd, controlled by a parameter `k1`, typically 1.2), and scores are **normalized by document length** (a match in a 50-word recipe counts more than one in a 5,000-word blog post, controlled by `b`, typically 0.75). Production search then blends text relevance with other signals: recency, popularity, personalization, or a learned ranking model applied to the top few hundred candidates.

### Index update pipelines

The search index is a **derived** copy of the source database, like a cache. It must be kept in sync:

```mermaid
flowchart LR
  App -->|write| DB[(Primary DB)]
  DB -->|change data capture| Log[(Change log / topic)]
  Log --> Indexer[Indexer workers]
  Indexer -->|bulk index| Search[(Search cluster)]
  User -->|query| Search
  Indexer -.failures.-> DLQ[DLQ]
```

Notice that the app writes only to the database; the index follows from the change log, so no writer can forget to update search.

Avoid having the app write to both the database and the search engine (the dual-write problem from Lesson 11). Instead, capture changes from the database log (for example with Debezium) or publish events through a transactional outbox, and let indexer workers apply them in **bulk** requests (hundreds to thousands of documents each). Search is then **eventually consistent**: Elasticsearch, by default, makes new documents searchable after a refresh interval of 1 s. Keep the ability to **rebuild the whole index** from the source of truth into a new index and switch an alias, which is how you change analyzers or mappings without downtime.

### Object storage model

- Objects are immutable; "updating" writes a new version.
- Keys look like paths but the namespace is flat; listing by prefix is the only "directory".
- Durability comes from replication or erasure coding across devices and facilities. S3 is designed for 99.999999999% (eleven nines) annual durability of objects.
- Storage is cheap compared with database disk, and there are colder tiers for rarely read data.
- Since December 2020, S3 provides strong read-after-write consistency for all PUTs and DELETEs; other stores vary, so check.

The database stores **metadata and the key**, not the bytes: `photos(id, owner_id, object_key, content_type, size_bytes, status, created_at)`.

### Presigned and multipart uploads

Proxying uploads through app servers wastes their bandwidth and threads. Instead:

1. The client asks the API for permission to upload: `POST /uploads {content_type, size}`.
2. The API checks authorization and quota, creates a metadata row with `status = pending`, and returns a **presigned URL**: a URL signed with the service's credentials that allows one specific operation (PUT to one key) until it expires (for example in 15 minutes), optionally with a size limit and content type.
3. The client uploads directly to object storage.
4. Object storage emits an event (or the client calls `POST /uploads/{id}/complete`), which starts processing.

For large files, **multipart upload** splits the file into parts (S3 allows 5 MB to 5 GB per part, up to 10,000 parts), uploaded in parallel and retried individually. A 300 MB video in 10 MB parts means a dropped connection costs one 10 MB part, not the whole file. Set a lifecycle rule to abort incomplete multipart uploads after a few days, because orphaned parts are billed.

### Processing pipelines

After upload, media goes through asynchronous jobs: validate the file type by content (not by extension), scan for malware, strip location metadata from photos, generate thumbnails at several sizes, and for video, **transcode** into multiple resolutions and bitrates and package them into segments for adaptive streaming (HLS or DASH). Each step is a queue consumer (Lesson 11), idempotent by object key, writing outputs to deterministic keys such as `processed/abc123/720p/`. The metadata row moves from `pending` to `processing` to `ready` (or `failed`), and clients show a placeholder until it is ready.

### CDN delivery and cache keys

Serve processed media from a CDN in front of the bucket. Edge caches near users cut latency and, more importantly, cut **origin egress**, which is often the largest media cost. Key choices:

- **Immutable, versioned keys.** If the content at a URL never changes, set `Cache-Control: public, max-age=31536000, immutable`. A new version gets a new URL.
- **Cache key hygiene.** The cache key is usually host + path + selected query parameters. Strip tracking parameters (`utm_source`) from the key, or every variation becomes a separate miss. Include parameters that change the response (`?w=320`), and use `Vary` carefully.
- **Private media.** Use signed URLs or signed cookies at the CDN with short expiry, so the CDN still caches but only authorized users can fetch.

## Worked example

The recipe site expects 2,000,000 photo uploads per month, average 4 MB original, plus 3 thumbnails totalling 400 KB. Photos are viewed 300,000,000 times per month, mostly the 800 px rendition (150 KB).

**Step 1: storage growth.** Per photo: 4 MB + 0.4 MB = 4.4 MB. Per month: 2,000,000 × 4.4 MB = 8.8 TB. Per year: about 106 TB. Object storage handles this without planning partitions; a database would not.

**Step 2: egress without a CDN.** 300,000,000 views × 150 KB = 45 TB/month served from the origin.

**Step 3: egress with a CDN.** With a 95% CDN hit ratio, the origin serves 5%: 2.25 TB/month. The CDN still delivers 45 TB to users, but typically at a lower per-GB price than origin egress, and with edge latency of tens of milliseconds instead of a cross-continent round trip.

**Step 4: upload path.** Peak uploads are about 3× average. Average rate: 2,000,000 / (30 × 86,400 s) ≈ 0.77 uploads/s; peak ≈ 2.3 uploads/s, or about 9 MB/s of ingest. Through app servers that is manageable, but each mobile upload over a 2 Mbit/s link holds a connection for 4 MB × 8 / 2 Mbit/s = 16 s. Presigned uploads move that wait off your servers entirely.

**Step 5: search index size.** 200,000 recipes × about 2 KB of text = 400 MB of source text. Inverted indexes typically land at a fraction to about the same size as the source text, depending on stored fields and positions; budget about 1 GB per replica. One small search node with a replica is enough; search scale here is about query rate, not size.

## Trade-offs and failure modes

| Option | Strength | Weakness |
|---|---|---|
| SQL `LIKE '%x%'` | No extra system | Full scan, no stemming, no ranking |
| Database full-text (PostgreSQL `tsvector`, GIN index) | Transactional, one system | Limited ranking and scaling, analyzer options |
| Dedicated search engine | Ranking, analyzers, facets, scale | Another cluster, eventual consistency, sync pipeline |
| Blobs in database | Transactional with metadata | Bloated backups, expensive storage, app serves bytes |
| Object storage + CDN | Cheap, durable, edge delivery | Metadata consistency, lifecycle and security to manage |

Failure modes:

- **Index drift.** The indexer silently drops updates and search shows deleted or stale recipes. Monitor indexing lag and run periodic reconciliation counts.
- **Orphaned objects.** Uploads whose metadata row was never completed, or rows whose object was deleted. Use lifecycle rules and a cleanup job keyed on `status`.
- **Public bucket leaks.** A bucket accidentally made public exposes every user's files. Block public access at the account level and serve through the CDN.
- **Cache key explosion.** Query-string noise turns a 95% CDN hit ratio into 30%.
- **Processing backlog.** A video spike saturates transcoders; users see "processing" for hours. Autoscale on queue age.

## Common mistakes

- Storing large binaries in the database.
- Using different analyzers at index and query time.
- Writing to the database and the search engine from the app in two separate calls.
- Trusting the client-supplied content type or file extension.
- Presigned URLs with long expiry and no size limit.
- Mutable URLs with long CDN TTLs, so users see old images after an update.
- No plan for full reindexing when the mapping changes.

## Try it

Build a tiny inverted index in Python: take 10 short recipe descriptions, lowercase and split on non-letters, build `dict[str, set[int]]`, and answer AND queries by intersecting sets. Then add a naive suffix-stripping stemmer (strip a trailing "s") and see which queries start to match. Finally compute IDF for each term with `math.log(N / df)` and rank results by summed TF × IDF.

For object storage, read the [file storage and sync case study](../case-studies/07-file-storage-and-sync.md) and the [video streaming case study](../case-studies/08-video-streaming.md), and sketch the upload sequence with presigned URLs and the job pipeline. The upload pipeline's workers follow the same patterns as [Lab 06](../labs/06-queue-workers-and-retries.md).

## Knowledge check

1. Why is `WHERE body ILIKE '%garlic%'` slow, and how does an inverted index avoid the problem?

<details><summary>Answer</summary>

A leading wildcard prevents a B-tree index from narrowing the search, so the database scans every row and does a substring match on each. An inverted index precomputes term-to-document lists at write time, so the query looks up `garlic` and reads its postings list directly.
</details>

2. In a collection of 1,000,000 recipes, "salt" appears in 600,000 and "saffron" in 2,000. Compute natural-log IDF for each and explain what it means for ranking.

<details><summary>Answer</summary>

`IDF(salt) = ln(1,000,000 / 600,000) = ln(1.67) ≈ 0.51`. `IDF(saffron) = ln(1,000,000 / 2,000) = ln(500) ≈ 6.21`. A match on "saffron" contributes about 12× more to the score, because a rare term is far more informative about what the user wants.
</details>

3. What does BM25 change compared with plain TF-IDF?

<details><summary>Answer</summary>

It saturates term frequency, so repeated mentions add diminishing value (parameter `k1`), and it normalizes for document length, so matches in shorter documents count more than equally many matches in long ones (parameter `b`).
</details>

4. Describe the presigned upload flow and two controls you should put on the presigned URL.

<details><summary>Answer</summary>

The client asks the API to upload; the API authorizes, creates a pending metadata row, and returns a URL signed for a PUT to one specific key. The client uploads directly to object storage, and a completion event triggers processing. Controls: short expiry (minutes), a maximum content length, a fixed content type, and a server-chosen key so the client cannot overwrite others' objects.
</details>

5. A CDN's hit ratio for images is 40% even though the images rarely change. What would you check?

<details><summary>Answer</summary>

Check the cache key: tracking or random query parameters create a distinct key per request; `Vary` headers (such as `Vary: Cookie`) fragment the cache; short or missing `Cache-Control` TTLs; and mutable URLs forcing purges. Normalize the key, use versioned immutable URLs and long TTLs.
</details>

## Summary

- Inverted indexes map terms to postings lists, turning text queries into fast list intersections; the analyzer must match at index and query time.
- TF-IDF rewards frequent terms in a document and rare terms in the collection; BM25 adds saturation and length normalization.
- Treat the search index as derived data fed by change data capture or an outbox, applied in bulk, and rebuildable by alias swap.
- Store bytes in object storage and metadata in the database; upload with presigned, multipart requests; process asynchronously into deterministic keys.
- Deliver media through a CDN with immutable versioned URLs and a clean cache key, which cuts latency and origin egress.

## Further reading

- [Robertson and Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond" (Foundations and Trends in IR, 2009)](https://www.staff.city.ac.uk/~sbrp622/papers/foundations_bm25_review.pdf) — the authors' own account of BM25.
- [Manning, Raghavan, Schütze, *Introduction to Information Retrieval* (Cambridge, 2008), free online](https://nlp.stanford.edu/IR-book/) — inverted indexes, compression, tokenization and TF-IDF.
- [Apache Lucene documentation](https://lucene.apache.org/core/documentation.html) — segments, analyzers and similarity scoring in the engine behind Elasticsearch and Solr.
- [Amazon S3 User Guide: presigned URLs, multipart upload and consistency model](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) — the de facto object storage API.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) and [RFC 8246: HTTP Immutable Responses](https://www.rfc-editor.org/rfc/rfc8246) — the rules CDNs follow for TTLs and `immutable`.
- [RFC 8216: HTTP Live Streaming](https://www.rfc-editor.org/rfc/rfc8216) — how transcoded video is packaged into segments and playlists.

## Next

Continue with [Lesson 14: Security fundamentals](../lessons/14-security-fundamentals.md). Apply this lesson in the [search autocomplete case study](../case-studies/09-search-autocomplete.md) and the [video streaming case study](../case-studies/08-video-streaming.md).
