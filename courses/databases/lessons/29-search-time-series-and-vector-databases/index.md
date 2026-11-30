---
title: "Search, time-series and vector databases"
slug: "29-search-time-series-and-vector-databases"
number: 29
module: "scaling"
summary: "Inverted indexes and BM25 for text search, downsampling and retention for time-series data, and HNSW graphs for vector similarity search."
objectives:
  - "Explain how an inverted index answers text queries and how BM25 ranks results"
  - "Store time-series data efficiently with time partitions, downsampling and retention"
  - "Explain approximate vector indexes such as HNSW and their recall, memory and filtering trade-offs"
prerequisites: ["11-how-indexes-work", "23-lsm-trees-and-compaction", "28-nosql-data-models"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Information Retrieval (Manning, Raghavan and Schütze)"
    url: "https://nlp.stanford.edu/IR-book/"
  - title: "PostgreSQL documentation: Full Text Search"
    url: "https://www.postgresql.org/docs/current/textsearch.html"
  - title: "Gorilla: A Fast, Scalable, In-Memory Time Series Database (VLDB 2015)"
    url: "https://www.vldb.org/pvldb/vol8/p1816-teller.pdf"
  - title: "Efficient and robust approximate nearest neighbor search using HNSW graphs (Malkov and Yashunin)"
    url: "https://arxiv.org/abs/1603.09320"
  - title: "pgvector: open-source vector similarity search for PostgreSQL"
    url: "https://github.com/pgvector/pgvector"
---

## Why this matters

A sports shop has 2 million products in PostgreSQL. Three features land on the roadmap in the same quarter.

**Search.** Customers type "red trail shoes". The first version runs `WHERE description ILIKE '%red%' AND description ILIKE '%trail%' ...`. A B-tree cannot help with a pattern that starts with `%`, so every search scans all 2 million rows, about 800 ms each. It also returns results in no useful order, and "running" does not match "run".

**Metrics.** The shop's 2,000 servers each report 25 metrics every 10 seconds. That is 5,000 points per second, 432 million rows a day. Stored as ordinary rows, a year is over 150 billion rows, and nobody needs 10-second detail from last March.

**"More like this".** Product pages should show similar items, judged by meaning, not shared words. A machine-learning model turns each product into a list of 768 numbers, called an **embedding**. Finding the nearest neighbours by comparing against all 2 million embeddings on every page view is too slow.

Each feature needs a different kind of index. General-purpose databases now offer versions of all three, and specialised stores exist for each. This lesson explains the three index ideas so that you can judge either option.

## Mental model

All three are **derived indexes**. The source of truth stays in the main database. A pipeline copies data into a structure shaped for one kind of question.

```mermaid
flowchart LR
    DB[("Main database")] -->|"change stream"| P[Pipeline]
    P --> S["Search index: term to documents"]
    P --> V["Vector index: graph of near neighbours"]
    M["Servers and sensors"] --> T["Time-series store: time-ordered chunks"]
    S --> Q1["Which documents match these words?"]
    V --> Q2["Which items are closest in meaning?"]
    T --> Q3["What happened over this time range?"]
```

Notice two consequences. First, the derived index is always a little behind the source, so search results can miss a product added a second ago. Second, if the index is lost or corrupted, you can rebuild it from the source. Time-series data is the exception: it often has no other home, so it needs its own durability plan.

## Search: inverted indexes and BM25

### The inverted index

A book's index maps words to page numbers. An **inverted index** does the same for documents: for each term, it stores a sorted list of the IDs of documents that contain it, called a **posting list**.

Building it takes a few steps for each document:

1. **Tokenise:** split text into words.
2. **Normalise:** lowercase, and often remove accents.
3. **Stem or lemmatise:** reduce "running" and "runs" to "run", so they match each other.
4. **Drop stop words** such as "the" and "for", or keep them and weight them low.
5. **Append** the document ID, and often the positions of the term, to each term's posting list.

```anim
{
  "type": "table",
  "title": "An inverted index answers: red AND trail",
  "columns": ["Term", "Posting list (doc IDs)"],
  "frames": [
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"]], "caption": "Four product descriptions produce one posting list per term." },
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"]], "highlightRows": [0, 3], "caption": "The query needs two lists: red and trail." },
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"], ["red AND trail", "1, 4"]], "highlightRows": [5], "caption": "Walk both sorted lists together; IDs in both are 1 and 4." }
  ]
}
```

Notice that the query never looks at documents that contain neither term. The work depends on the length of the posting lists, not on the size of the collection. Because the lists are sorted, an AND query walks them side by side like the merge step of merge sort. Storing positions also allows phrase queries such as `"trail shoes"`, which need the terms next to each other.

Posting lists compress well. Store the gaps between sorted IDs instead of the IDs (1, 3, 4 becomes 1, 2, 1), and small gaps fit in one or two bytes.

Search engines in the Lucene family write the index in immutable **segments** and merge small segments into larger ones in the background, much like LSM compaction in lesson 23. A new document becomes searchable when the next segment is opened, often within a second, so search is near-real-time rather than immediate. PostgreSQL offers the same core idea with `tsvector` columns and GIN indexes.

### Ranking with BM25

Matching is half the job. "red" appears in thousands of products, so results must be ranked. **BM25** is the standard ranking function for text. For each query term found in a document, it adds a score built from three ideas:

- **Term frequency (tf):** a document that mentions "trail" three times is more likely about trails than one that mentions it once. But the benefit **saturates**, so the tenth mention adds very little. The parameter `k1` controls how fast it saturates.
- **Inverse document frequency (idf):** rare terms matter more. Matching "gore-tex" says more than matching "red".
- **Length normalisation:** a long document has more chances to mention any term, so its term counts are discounted. The parameter `b`, from 0 to 1, controls how much.

```text
score(D, Q) = sum over terms t in Q of
    idf(t) × tf × (k1 + 1) / (tf + k1 × (1 − b + b × len(D) / avg_len))

idf(t) = ln(1 + (N − n_t + 0.5) / (n_t + 0.5))
# N = number of documents, n_t = documents containing t
```

Lucene's default parameters are `k1 = 1.2` and `b = 0.75`. This runnable example builds an index over the four documents above and ranks a query:

```python
import math
from collections import Counter, defaultdict

docs = {
    1: "red running shoes for trail running",
    2: "blue running jacket",
    3: "red wool socks",
    4: "trail shoes with red laces and red soles",
}

index: dict[str, dict[int, int]] = defaultdict(dict)   # term -> {doc: tf}
lengths = {}
for doc_id, text in docs.items():
    terms = text.lower().split()
    lengths[doc_id] = len(terms)
    for term, tf in Counter(terms).items():
        index[term][doc_id] = tf

N = len(docs)
avgdl = sum(lengths.values()) / N


def bm25(query: str, k1: float = 1.2, b: float = 0.75) -> list[tuple[int, float]]:
    scores: dict[int, float] = defaultdict(float)
    for term in query.lower().split():
        postings = index.get(term, {})
        idf = math.log((N - len(postings) + 0.5) / (len(postings) + 0.5) + 1)
        for doc_id, tf in postings.items():
            norm = 1 - b + b * lengths[doc_id] / avgdl
            scores[doc_id] += idf * tf * (k1 + 1) / (tf + k1 * norm)
    return sorted(scores.items(), key=lambda kv: -kv[1])


for doc_id, score in bm25("red trail shoes"):
    print(doc_id, round(score, 3))
# 1 1.611
# 4 1.533
# 3 0.426
```

Document 4 mentions "red" twice, yet document 1 ranks first. Document 4 has 8 words against an average of 5, so length normalisation discounts it, and saturation means the second "red" adds less than the first. "red" also has the lowest idf (0.36, against 0.69 for "trail" and "shoes"), because three of the four documents contain it. Document 3 matches only "red", so it scores lowest.

## Time-series data

Time-series data is a stream of measurements, each with a timestamp, a series identity (such as `host=web-17, metric=cpu`) and a value. It has a recognisable shape:

- Writes are almost all appends of new points, at a steady high rate.
- Points are rarely updated after they are written.
- Queries ask for a time range and aggregate: "average CPU per 5 minutes over the last 6 hours".
- Recent data is read far more often than old data, and old data is wanted at lower detail.

### Storage tricks

Time-series stores, and time-series extensions to relational databases, exploit that shape:

- **Partition by time.** Data goes into chunks of, say, one day. Queries prune chunks by time, and old chunks can be dropped whole, as in lesson 27.
- **Group by series and compress.** Within a chunk, a series' timestamps arrive at regular intervals, so storing the difference between consecutive deltas gives mostly zeros. Values change slowly, so storing the XOR of consecutive floating-point values gives mostly zero bits. Facebook's Gorilla paper describes both techniques, and they shrink typical metric data many times over.
- **Columnar layout.** Store timestamps together and values together, as in lesson 24, so aggregation reads only the columns it needs.

The biggest risk is **cardinality**: the number of distinct series. Each combination of labels is a separate series. Add a `user_id` label to a request metric, and 2 million users times 50 endpoints is 100 million series, each with its own index entry and compression state. Keep labels to values with small, bounded sets, such as host, region and status code.

### Downsampling and retention

**Downsampling** replaces many raw points with one summary point per interval. For 10-second CPU readings, a 1-minute rollup keeps the minimum, maximum, average and count of the six raw points. Keeping min and max matters: an average hides a 2-second spike to 100%.

**Retention** deletes data older than a set age. Together they form tiers:

```mermaid
flowchart LR
    W["Writes every 10 s"] --> R["Raw tier: keep 14 days"]
    R -->|"rollup job each minute"| M["1-minute tier: keep 90 days"]
    M -->|"rollup job each hour"| H["1-hour tier: keep 2 years"]
    R -.->|"drop chunks older than 14 days"| X["Deleted"]
```

Notice that each tier is computed from the one above it before that tier's data expires. If the rollup job falls behind and retention runs anyway, the detail is gone for good.

```anim
{
  "type": "bars",
  "title": "Storage for 2 years of metrics (uncompressed, illustrative)",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }], "caption": "Keeping every 10-second point for 2 years needs about 5,046 GB." },
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }, { "label": "Raw, 14 days", "value": 97 }], "highlight": ["Raw, 14 days"], "caption": "Keep raw points for only 14 days: 97 GB." },
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }, { "label": "Raw, 14 days", "value": 97 }, { "label": "1 min, 90 days", "value": 259 }], "highlight": ["1 min, 90 days"], "caption": "Add 1-minute rollups with four aggregates for 90 days: 259 GB." },
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }, { "label": "Raw, 14 days", "value": 97 }, { "label": "1 min, 90 days", "value": 259 }, { "label": "1 h, 2 years", "value": 35 }], "highlight": ["1 h, 2 years"], "caption": "Add 1-hour rollups for 2 years: 35 GB. All tiers total about 391 GB." }
  ]
}
```

Notice that the 1-minute tier is the largest of the three tiers. It keeps four values per point, so it is only about 2.4 times smaller than raw per day, and it is kept six times longer. The calculation is in the worked example.

## Vector databases

An **embedding** is a list of numbers, a vector, produced by a model so that similar items get nearby vectors. "Similar" is measured by a distance such as cosine distance or Euclidean distance. A **vector search** asks for the k vectors nearest to a query vector: the k nearest neighbours.

### Why exact search is slow

Exact search compares the query with every vector. With 10 million vectors of 768 dimensions stored as 4-byte floats, the vectors take 10,000,000 × 768 × 4 bytes = 30.7 GB. Each query must read all of it. Even at an optimistic 20 GB/s of memory bandwidth (illustrative), that is about 1.5 s per query per core. B-trees do not help: there is no sort order that keeps all near neighbours together in 768 dimensions.

So vector indexes are **approximate**. They return most of the true nearest neighbours, much faster. The quality measure is **recall**: of the true top 10, how many did the index return? A recall of 0.95 means 9.5 of 10 on average.

### HNSW

**HNSW** (Hierarchical Navigable Small World) is the most widely used vector index. It builds a graph in which each vector is a node linked to some of its near neighbours, and it stacks several layers of such graphs.

```mermaid
flowchart TD
    L2["Top layer: few nodes, long links"] --> L1["Middle layer: more nodes, shorter links"]
    L1 --> L0["Bottom layer: every vector, links to near neighbours"]
    L0 --> RES["Best candidates become the result"]
```

Notice the resemblance to a skip list. Each new vector is placed in the bottom layer and, with a probability that shrinks per layer, also in the layers above. The top layers are sparse and act like motorways. The bottom layer is dense and acts like local streets.

A search works like this:

1. Start at a fixed entry point in the top layer.
2. **Greedy step:** look at the current node's neighbours and move to whichever is closest to the query. Repeat until no neighbour is closer.
3. Drop to the next layer, starting from that node, and repeat.
4. In the bottom layer, keep a list of the best `ef_search` candidates seen so far instead of a single node, explore their neighbours, and return the top k.

```anim
{
  "type": "graph",
  "title": "HNSW search: long hops first, then local steps",
  "nodes": [
    { "id": "a", "label": "A entry", "col": 0, "row": 0 },
    { "id": "b", "label": "B", "col": 0, "row": 3 },
    { "id": "c", "label": "C", "col": 1, "row": 1 },
    { "id": "f", "label": "F", "col": 3, "row": 1 },
    { "id": "e", "label": "E", "col": 3, "row": 3 },
    { "id": "g", "label": "G", "col": 5, "row": 2 },
    { "id": "q", "label": "Query", "col": 5, "row": 4 }
  ],
  "edges": [
    { "from": "a", "to": "f", "label": "top layer" },
    { "from": "a", "to": "c" },
    { "from": "b", "to": "c" },
    { "from": "c", "to": "f" },
    { "from": "f", "to": "g" },
    { "from": "f", "to": "e" },
    { "from": "e", "to": "g" }
  ],
  "frames": [
    { "active": ["a", "q"], "status": { "a": "dist 9" }, "caption": "Search starts at the entry point A, distance 9 from the query." },
    { "active": ["a", "f"], "edges": [["a", "f"]], "status": { "a": "dist 9", "f": "dist 4" }, "caption": "In the sparse top layer, one long link jumps to F, distance 4." },
    { "active": ["f"], "status": { "f": "layer 0" }, "caption": "No top-layer neighbour is closer, so drop to the dense bottom layer at F." },
    { "active": ["f", "g", "e"], "edges": [["f", "g"], ["f", "e"]], "status": { "g": "dist 1", "e": "dist 2" }, "caption": "Check F's neighbours: G is distance 1, E is distance 2." },
    { "active": ["g", "e", "q"], "muted": ["a", "b", "c"], "status": { "g": "result 1", "e": "result 2" }, "caption": "Nothing closer remains. Return G and E. B was never examined." }
  ]
}
```

Notice that the search computed distances for five of the six stored vectors here and never touched B, and in a real index with millions of vectors it examines a few thousand. That is where the speed comes from, and also why recall is below 1: a greedy walk can miss a close vector that is not linked to the path.

Three parameters set the trade-offs. `M` is how many links each node keeps: more links mean better recall and more memory. `ef_construction` is how hard the build searches for good links: higher means better graphs and slower builds. `ef_search` is the candidate list size at query time: higher means better recall and slower queries, and you can change it per query.

Practical issues to plan for:

- **Memory.** HNSW is fastest when the graph and vectors fit in RAM. 30.7 GB of vectors plus links needs a large machine; quantising vectors to fewer bits shrinks this at some cost in recall.
- **Build time.** Inserting millions of vectors is slow compared with a B-tree build.
- **Deletes and updates.** Removing a node leaves holes in the graph. Many implementations mark nodes deleted and rebuild later.
- **Filtering.** "Nearest red shoes under $100" is hard. Filtering after the search can leave fewer than k results; filtering during the walk can break the graph's connectivity. Check how your store handles it.

Other index families exist. **IVF** clusters vectors and searches only the few clusters nearest the query. **Product quantisation** compresses vectors heavily so more fit in memory. A vector index can live in a dedicated vector database or inside a general one, such as PostgreSQL with the pgvector extension, which offers both HNSW and IVFFlat indexes.

## Worked example

The sports shop builds all three features. Assumptions are illustrative.

**Search.** 2 million product descriptions, average 60 words. That is 120 million term occurrences. Posting lists with positions, compressed, take a few bytes per occurrence, so the index is on the order of a gigabyte and fits in memory. A query for three terms reads three posting lists instead of scanning 2 million rows. The shop starts with PostgreSQL full-text search with a GIN index, because it is already running PostgreSQL. It plans to move to a dedicated search engine only when it needs typo tolerance, facets and custom ranking at higher traffic.

**Metrics.** 2,000 servers × 25 metrics = 50,000 series, one point every 10 s, so 5,000 points/s or 432 million points/day. At 16 bytes per raw point (8-byte timestamp, 8-byte float), uncompressed:

| Tier | Points per day | Bytes per point | Per day | Kept for | Total |
|---|---|---|---|---|---|
| Raw, 10 s | 432 M | 16 | 6.9 GB | 14 days | 97 GB |
| 1 minute | 72 M | 40 | 2.9 GB | 90 days | 259 GB |
| 1 hour | 1.2 M | 40 | 48 MB | 730 days | 35 GB |
| Raw only, for comparison | 432 M | 16 | 6.9 GB | 730 days | 5,046 GB |

Rollup points store a timestamp and four values (min, max, average, count): 8 + 4 × 8 = 40 bytes. The tiered plan needs about 391 GB, 13 times less than keeping raw data for two years, before compression shrinks both further. Series labels are host, metric and region only, so cardinality stays at 50,000.

**Similar products.** 2 million embeddings × 768 dimensions × 4 bytes = 6.1 GB of vectors. An HNSW index with `M = 16` keeps the vectors and graph in memory on one 32 GB machine. The team measures recall against exact search on 1,000 sample queries and raises `ef_search` until recall@10 reaches its target of 0.95, then checks p99 latency. To show only in-stock items, it fetches 50 neighbours and filters to 10 after the search, falling back to a larger fetch when too few survive.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Full-text in the main database | One system, transactional updates | Fewer ranking and language features | Moderate search needs on data you already store |
| Dedicated search engine | Rich ranking, facets, typo tolerance, scale | A second system, sync lag, reindexing | Search is a core product feature |
| Relational tables for metrics | Familiar SQL, joins | Heavy storage and slow range aggregates at scale | Low volume, or with a time-series extension |
| Time-series store | Compression, rollups, fast range queries | Weak updates and joins; cardinality limits | High-rate metrics, sensors, events |
| Exact vector search | Perfect recall, simple | Reads every vector per query | Under roughly a hundred thousand vectors, or offline jobs |
| HNSW index | Fast queries, high recall | Memory, slow builds, hard filtering and deletes | Large collections queried online |

Failure modes:

- **Search drift.** The pipeline from the database to the search index stalls and results go stale. Monitor the index's lag behind the source.
- **Cardinality explosion.** A new label with unbounded values multiplies series and memory. Review new labels like schema changes.
- **Rollup gap.** Retention deletes raw data before the rollup job ran. Make retention depend on rollup progress.
- **Silent recall loss.** Recall drops after data changes or parameter tuning, and nothing errors. Measure recall against exact search on a sample regularly.

## Common mistakes

- **Using `LIKE '%term%'` for search:** it scans every row and cannot rank. Use an inverted index, in the database or in a search engine.
- **Treating the search index as the source of truth:** it cannot be rebuilt if it is the only copy. Keep the source in the database and reindex from it.
- **Averaging away spikes in rollups:** an average of 30% hides a burst to 100%. Store min, max and count alongside the average.
- **Putting user IDs or request IDs in metric labels:** series count explodes. Put high-cardinality data in logs or traces instead.
- **Adopting a vector index without measuring recall:** you do not know what you are missing. Compare against exact search on a sample.
- **Filtering after a top-10 vector search:** you may return 2 results instead of 10. Over-fetch, or use a store with filtered search.

## In an interview

These come up as features inside a bigger design: "add search to the product catalogue", "store metrics from 10,000 devices", "show similar items".

A strong answer keeps the main database as the source of truth, feeds a derived index through a change stream, and states the lag. For search it names the inverted index and BM25-style ranking. For time series it names time partitioning, downsampling with min and max, retention and cardinality. For vectors it names approximate search, recall and memory sizing.

Likely follow-ups:

- **"Why not just use LIKE?"** A leading wildcard cannot use a B-tree, so it scans every row, and it has no ranking or stemming.
- **"How much storage do the metrics need?"** Multiply series by points per day by bytes per point by retention, per tier, as in the table above.
- **"How do you know the vector index is good enough?"** Measure recall@k against exact search on a sample of real queries, then tune `ef_search` against latency.

## Practice

1. Posting lists are `shoes: 2, 5, 9, 14, 21` and `waterproof: 5, 7, 14, 30`. What does `shoes AND waterproof` return, and how many comparisons does the merge-style walk need at most?

> [!TIP]
> **Answer:** Documents 5 and 14. A merge walk advances the pointer with the smaller ID each step, so it needs at most 5 + 4 − 1 = 8 comparisons, without reading any other document.

2. 1,000 sensors report one value per second. You keep raw data for 7 days and 1-minute rollups (timestamp plus 4 values) for a year. Using 16 bytes per raw point and 40 bytes per rollup point, how much storage does each tier need, uncompressed?

> [!TIP]
> **Answer:** Raw: 1,000 × 86,400 × 16 B = 1.38 GB/day, × 7 = about 9.7 GB. Rollups: 1,000 × 1,440 × 40 B = 57.6 MB/day, × 365 = about 21 GB.

3. A vector index over 50 million 1,024-dimension float vectors must fit in memory. How large are the vectors alone, and name one way to reduce it.

> [!TIP]
> **Answer:** 50,000,000 × 1,024 × 4 B = 204.8 GB, before graph links. Quantise vectors (for example to 8-bit or with product quantisation), use a model with fewer dimensions, or shard the index across machines.

## Recap

- Search, time-series and vector indexes are usually derived from a source of truth and lag behind it.
- An inverted index maps each term to a sorted posting list; AND queries merge lists.
- BM25 ranks by saturating term frequency, rarer terms and length normalisation.
- Time-series stores partition by time, compress by series and drop old chunks whole.
- Downsample into tiers with min, max, average and count, and keep cardinality bounded.
- Vector search is approximate at scale; HNSW walks a layered graph from long hops to local steps.
- Tune HNSW against measured recall, and plan for memory, deletes and filtering.

## Further reading

- [Introduction to Information Retrieval](https://nlp.stanford.edu/IR-book/): inverted indexes, posting-list compression and probabilistic ranking, including BM25.
- [PostgreSQL: Full Text Search](https://www.postgresql.org/docs/current/textsearch.html): `tsvector`, `tsquery`, dictionaries and GIN indexes.
- [Gorilla (VLDB 2015)](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf): timestamp and value compression for time-series data.
- [HNSW paper (Malkov and Yashunin)](https://arxiv.org/abs/1603.09320): the layered graph index and its search algorithm.
- [pgvector](https://github.com/pgvector/pgvector): HNSW and IVFFlat vector indexes inside PostgreSQL, with their tuning parameters.
