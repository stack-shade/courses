---
title: "Vector search and indexes"
slug: "13-vector-search-and-indexes"
number: 13
module: "retrieval"
summary: "Why exact nearest-neighbour search stops scaling, how HNSW graphs and IVF with product quantization trade recall for speed, and how to size an index's memory."
objectives:
  - "Explain why exact search does not scale, with the arithmetic"
  - "Describe how HNSW and IVF-PQ trade recall for speed and memory"
  - "Size the memory of a vector index for a given corpus"
prerequisites: ["11-embeddings-and-similarity", "12-chunking-and-ingestion"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Efficient and robust approximate nearest neighbor search using Hierarchical Navigable Small World graphs (Malkov and Yashunin)"
    url: "https://arxiv.org/abs/1603.09320"
  - title: "Billion-scale similarity search with GPUs (Johnson, Douze and Jégou)"
    url: "https://arxiv.org/abs/1702.08734"
  - title: "The Faiss library (Douze et al., 2024)"
    url: "https://arxiv.org/abs/2401.08281"
  - title: "Faiss wiki"
    url: "https://github.com/facebookresearch/faiss/wiki"
  - title: "ANN-Benchmarks"
    url: "https://ann-benchmarks.com/"
---

## Why this matters

Your retrieval system has grown. It now holds 10 million chunks: product docs, support tickets and internal wiki pages. Each chunk has a 768-dimensional float32 embedding.

The raw vectors take 10,000,000 × 768 × 4 bytes = 30.72 GB. Exact search compares the query with every one of them: 10,000,000 × 768 = 7.68 billion multiply-adds, and it reads all 30.72 GB from memory. If one server can stream memory at an illustrative 20 GB/s, a single query takes about 30.72 / 20 ≈ 1.5 seconds just to read the data. Your product needs 50 queries per second with retrieval under 50 ms.

You cannot make exact search 1,500 times faster with a bigger machine. You need an index that looks at a tiny fraction of the vectors and still finds most of the true nearest neighbours. Those are **approximate nearest neighbour** (ANN) indexes. This lesson explains the two families you will meet everywhere, graph indexes (HNSW) and cluster-and-compress indexes (IVF with product quantization), and how to work out how much memory each one needs.

## Mental model

Think of finding the closest house to a given address in a big country.

Exact search knocks on every door. A **graph index** is like driving: take the motorway to the right region, switch to main roads, then walk the last few streets, always moving to whichever neighbour is closer. A **cluster index** is like a postcode system: work out which few postcodes the address is probably in, and only search those.

```mermaid
flowchart LR
    Q["Query vector"] --> R["Route: graph hops or nearest clusters"]
    R --> C["Candidate set: about 0.1 to 1% of vectors"]
    C --> S["Score candidates"]
    S --> K["Top k"]
    K --> E["Optional: re-score with full vectors"]
```

Notice that every ANN index does the same two things: cheaply narrow the search to a small candidate set, then score only those candidates. Its quality is measured by **recall@k**: of the true k nearest neighbours (found by exact search), what fraction did the index return? A recall@10 of 0.95 means that, on average, 9.5 of the true top 10 came back.

## Exact search and why it stops scaling

Exact k-nearest-neighbour (kNN) search, also called a **flat** index, stores every vector and scores the query against all of them. Its cost per query is *N × d* multiply-adds for *N* vectors of *d* dimensions, and it reads *N × d × 4* bytes for float32.

| Vectors (768-dim, float32) | Raw memory | Multiply-adds per query | Read time at 20 GB/s (illustrative) |
|---|---|---|---|
| 100,000 | 307 MB | 76.8 million | about 15 ms |
| 1,000,000 | 3.07 GB | 768 million | about 150 ms |
| 10,000,000 | 30.72 GB | 7.68 billion | about 1.5 s |
| 100,000,000 | 307.2 GB | 76.8 billion | about 15 s |

Exact search is not wrong. It has perfect recall, no build step, instant inserts and deletes, and no parameters to tune. Below a few hundred thousand vectors it is often the right choice. It is also the right final step when a metadata filter has already narrowed the candidates to a few thousand. And you always need it offline, to compute the true neighbours that you measure ANN recall against.

Batching many queries together and running on a GPU helps, because the matrix multiply reuses each vector for many queries. But the cost still grows linearly with *N*, and at tens of millions of vectors you need a smarter structure.

## HNSW: a layered graph you walk greedily

**HNSW** (Hierarchical Navigable Small World) is described by Malkov and Yashunin (arXiv 1603.09320). It is the most common index in vector databases today.

### The structure

Every vector is a node. Each node is linked to a handful of its near neighbours. That graph alone, a **navigable small world** graph, already supports greedy search: start somewhere, look at your neighbours, move to the one closest to the query, repeat until no neighbour is closer.

The problem with one flat graph is that greedy search takes many short hops to cross it. HNSW adds a hierarchy, like a skip list:

- Layer 0 contains every node.
- Each node is also placed in higher layers with exponentially decreasing probability. The paper draws a node's top layer as floor(−ln(U) × mL) for uniform random U, with mL = 1/ln(M) recommended. With M = 16, about 1 in 16 nodes reaches layer 1, 1 in 256 reaches layer 2, and so on.
- Higher layers are sparse, so their links are long jumps. Layer 0 is dense, so its links are short and precise.

```mermaid
flowchart TD
    L2["Layer 2: a few nodes, long links"] --> L1["Layer 1: about 1 in M nodes"]
    L1 --> L0["Layer 0: every node, short links"]
    E["Entry point at top layer"] --> L2
    L0 --> R["Best candidates, return top k"]
```

Notice that the same node can appear in several layers. Dropping a layer means "stay on this node, but now use its denser set of links".

### The search

1. Start at the fixed entry point in the top layer.
2. Greedily move to whichever neighbour is closest to the query until no neighbour improves.
3. Drop to the next layer at that node and repeat.
4. In layer 0, run a wider search that keeps a list of the best `efSearch` candidates found so far instead of a single current node, then return the top k from that list.

```anim
{
  "type": "graph",
  "title": "HNSW greedy search across three layers",
  "nodes": [
    { "id": "A2", "label": "A (L2)", "col": 0, "row": 0 },
    { "id": "F2", "label": "F (L2)", "col": 5, "row": 0 },
    { "id": "A1", "label": "A (L1)", "col": 0, "row": 2 },
    { "id": "C1", "label": "C (L1)", "col": 2, "row": 2 },
    { "id": "F1", "label": "F (L1)", "col": 5, "row": 2 },
    { "id": "A0", "label": "A", "col": 0, "row": 4 },
    { "id": "B0", "label": "B", "col": 1, "row": 4 },
    { "id": "C0", "label": "C", "col": 2, "row": 4 },
    { "id": "D0", "label": "D", "col": 3, "row": 4 },
    { "id": "E0", "label": "E", "col": 4, "row": 4 },
    { "id": "F0", "label": "F", "col": 5, "row": 4 }
  ],
  "edges": [
    { "from": "A2", "to": "F2" },
    { "from": "A2", "to": "A1" },
    { "from": "F2", "to": "F1" },
    { "from": "A1", "to": "C1" },
    { "from": "F1", "to": "C1" },
    { "from": "A1", "to": "A0" },
    { "from": "C1", "to": "C0" },
    { "from": "F1", "to": "F0" },
    { "from": "A0", "to": "B0" },
    { "from": "C0", "to": "B0" },
    { "from": "C0", "to": "D0" },
    { "from": "D0", "to": "E0" },
    { "from": "E0", "to": "F0" }
  ],
  "frames": [
    { "active": ["A2"], "status": { "A2": "d=0.9" }, "caption": "Start at the entry point A in the top layer. Distance to query: 0.9." },
    { "active": ["A2", "F2"], "edges": [["A2", "F2"]], "status": { "A2": "d=0.9", "F2": "d=0.6" }, "caption": "Neighbour F is closer at 0.6, so move to F." },
    { "active": ["F2", "F1"], "edges": [["F2", "F1"]], "status": { "F1": "d=0.6" }, "caption": "F has no closer neighbour in layer 2. Drop to layer 1 at F." },
    { "active": ["F1", "C1"], "edges": [["F1", "C1"]], "status": { "F1": "d=0.6", "C1": "d=0.5" }, "caption": "In layer 1, neighbour C is closer at 0.5. Move to C." },
    { "active": ["C1", "C0"], "edges": [["C1", "C0"]], "status": { "C0": "d=0.5" }, "caption": "No closer neighbour in layer 1. Drop to layer 0 at C." },
    { "active": ["C0", "B0", "D0"], "edges": [["C0", "B0"], ["C0", "D0"]], "status": { "B0": "d=0.7", "D0": "d=0.1" }, "caption": "Check C's neighbours: B is 0.7, D is 0.1. Move to D." },
    { "active": ["D0", "E0"], "edges": [["D0", "E0"]], "status": { "D0": "best 0.1", "E0": "d=0.3" }, "muted": ["A0", "A1", "A2"], "caption": "E is 0.3, not closer. D is the nearest neighbour after 6 distance checks." }
  ]
}
```

Notice how few distances were computed: six, out of six nodes in this toy, but in a real index of 10 million nodes the search typically touches a few thousand. The upper layers did the long-distance travel, so layer 0 only had to walk the last few steps.

### The knobs

- **M**: links per node in the upper layers. The paper recommends twice as many (2M) in layer 0, and common implementations do this. Higher M gives better recall and more memory. Values from 8 to 64 are common; 16 is a frequent starting point.
- **efConstruction**: the candidate list size while inserting. Higher means a better graph and a slower build.
- **efSearch**: the candidate list size at query time. It must be at least k. Raising it trades latency for recall, and you can change it per query without rebuilding.

Parameter names differ between libraries and databases, so check the documentation of the one you use.

### What HNSW costs

HNSW keeps the full vectors *and* the links in memory. With M = 16 and 4-byte neighbour ids, layer 0 has up to 32 links, or 128 bytes per node. The upper layers add on average about 64 × (1/15) ≈ 4 bytes per node. So the graph adds roughly 132 bytes to each 3,072-byte vector, about 4%. At 10 million vectors that is about 32 GB in total.

HNSW gives high recall at low latency and handles inserts well. Its weak points are memory (everything in RAM), slow builds at large scale, and deletes. Many implementations mark deleted nodes and skip them rather than repairing the graph, so heavy churn can degrade recall until you rebuild.

## IVF and product quantization: cluster, then compress

The second family comes from the FAISS work. Johnson, Douze and Jégou's "Billion-scale similarity search with GPUs" (arXiv 1702.08734) built billion-vector indexes on GPUs using this combination.

### IVF: search only the nearest clusters

An **inverted file** (IVF) index runs k-means on a training sample to find `nlist` centroids. Each vector is stored in the list of its nearest centroid. At query time:

1. Compare the query with all `nlist` centroids.
2. Pick the `nprobe` nearest ones.
3. Scan only the vectors in those lists.

```mermaid
flowchart LR
    Q["Query"] --> C["Compare with nlist centroids"]
    C --> P["Pick nprobe nearest lists"]
    P --> S["Scan vectors in those lists"]
    S --> T["Top k"]
    T --> R["Optional re-rank with full vectors"]
```

Notice where recall is lost: if a true neighbour sits just across a cluster boundary, in a list you did not probe, it is missed. Raising `nprobe` fixes that at a linear cost in scanned vectors.

The FAISS wiki's index-selection guidelines suggest `nlist` somewhere between about 4√N and 16√N. For N = 10 million, √N ≈ 3,162, so that range is about 12,650 to 50,600. With `nlist` = 16,384 the average list holds 10,000,000 / 16,384 ≈ 610 vectors. With `nprobe` = 32 you scan about 32 × 610 ≈ 19,500 vectors, 0.2% of the index.

### Product quantization: 32× smaller vectors

IVF cuts the *number* of vectors you scan. **Product quantization** (PQ) cuts the *size* of each one.

Split each 768-dimensional vector into m = 96 sub-vectors of 8 dimensions. For each of the 96 positions, run k-means with 256 centroids on training data. Now each sub-vector is replaced by the id of its nearest centroid, which fits in one byte. A 768-dim float32 vector of 3,072 bytes becomes a 96-byte code: a 32× reduction.

At query time, you compute a small table once per query: the distance from each query sub-vector to each of the 256 centroids at that position (96 × 256 entries). The approximate distance to any stored code is then 96 table lookups and additions, no multiplications over the original 768 dimensions.

The price is accuracy. PQ distances are approximations, so close calls are ranked wrongly. The standard fix is to **re-rank**: fetch the top 100 or so by PQ distance, load their full vectors (from RAM, SSD or the database), and re-score them exactly.

### Simpler compression

- **Scalar quantization to int8** stores one byte per dimension instead of four: 4× smaller, small accuracy loss.
- **Binary quantization** stores one bit per dimension: 32× smaller, much coarser, usually followed by re-ranking.
- **Half precision** (float16) halves memory with very small loss.

Compression and graph indexes combine. Many systems run HNSW over int8 or PQ-compressed vectors and re-rank with full precision.

### Sizing memory

```python
def index_bytes(n: int, d: int, kind: str, m: int = 16, pq_bytes: int = 96,
                nlist: int = 16_384) -> int:
    """Rough memory for common index layouts (excludes metadata and text)."""
    if kind == "flat":                     # float32 vectors
        return n * d * 4
    if kind == "hnsw":                     # float32 vectors + graph links
        links = 2 * m * 4 + (m * 4) / (m - 1)   # layer 0 + expected upper layers
        return int(n * (d * 4 + links))
    if kind == "sq8":                      # one byte per dimension
        return n * d
    if kind == "ivfpq":                    # PQ codes + 8-byte ids + centroids
        return n * (pq_bytes + 8) + nlist * d * 4
    raise ValueError(kind)

for kind in ("flat", "hnsw", "sq8", "ivfpq"):
    print(f"{kind:6} {index_bytes(10_000_000, 768, kind) / 1e9:6.2f} GB")
# flat 30.72, hnsw 32.04, sq8 7.68, ivfpq 1.09
```

```anim
{
  "type": "bars",
  "title": "Memory for 10 million 768-dim vectors",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Flat float32", "value": 30.72 }], "caption": "Exact search keeps every float32 vector: 30.72 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }], "caption": "HNSW adds about 132 bytes of links per vector: 32.04 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }, { "label": "int8 vectors", "value": 7.68 }], "caption": "Scalar quantization to one byte per dimension: 7.68 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }, { "label": "int8 vectors", "value": 7.68 }, { "label": "IVF-PQ 96 B", "value": 1.09 }], "highlight": ["IVF-PQ 96 B"], "caption": "IVF with 96-byte PQ codes and ids: about 1.09 GB." }
  ]
}
```

Notice that HNSW is not a compression method. It makes search fast but uses slightly *more* memory than the flat index. Only quantization shrinks memory.

## Vector databases and filtering

A library such as FAISS or hnswlib gives you an index in one process. A **vector database**, such as pgvector inside PostgreSQL, Qdrant, Milvus or Weaviate, adds what a production service needs: persistence, inserts and deletes while serving, metadata storage and filtering, replication, sharding across machines, and access control.

### Filtering is harder than it looks

Real queries come with conditions: `tenant_id = 42`, `language = "de"`, `updated_at > 2026-01-01`. There are two basic approaches:

- **Post-filtering.** Run the ANN search for the top k, then drop results that fail the filter. If the filter matches 1% of the corpus, the top 10 may contain zero matching results.
- **Pre-filtering.** Restrict the search to matching vectors first. With exact search over a small filtered set, this is simple and correct. With a graph index, skipping non-matching nodes can disconnect the graph and hurt recall.

Databases handle this in different ways: over-fetching and then filtering, filter-aware graph traversal, or switching to exact search when the filter is very selective. Read your database's documentation on filtered search and test recall with your real filters. For strict tenant isolation, a separate index or partition per large tenant is often simpler and safer.

## Worked example

You must serve semantic search over 10 million chunks of 768-dim embeddings. Requirements: recall@10 of at least 0.95 against exact search, p95 retrieval latency under 30 ms, 50 queries per second. Servers have 64 GB of RAM. All latency and recall figures below are illustrative; you get real ones by benchmarking on your own data.

**Step 1: rule out flat search.** 7.68 billion multiply-adds and 30.72 GB read per query. Even at an optimistic 1.5 s per query on one server, 50 QPS would need about 75 servers' worth of memory bandwidth. Rejected.

**Step 2: HNSW sizing.** 32.04 GB for vectors plus graph. It fits in 64 GB with room for the operating system and the metadata. If a search visits about 2,000 nodes, it does 2,000 × 768 ≈ 1.5 million multiply-adds, about 5,000 times less than exact search. You run a recall benchmark with 1,000 held-out queries and tune efSearch: at efSearch = 40 recall@10 is 0.93, at efSearch = 100 it is 0.97 and p95 latency is 8 ms. You pick 100.

**Step 3: growth check.** The corpus will reach 40 million chunks within a year. HNSW then needs about 128 GB, which no longer fits one server. Options: shard across machines (each shard returns its top 10, and you merge), or compress.

**Step 4: the compressed option.** IVF16384 with PQ96 at 40 million vectors needs 40,000,000 × 104 bytes ≈ 4.16 GB plus 50 MB of centroids. With `nprobe` = 32 each query scans about 0.2% of the codes, around 78,000, with 96 lookups each. Recall@10 from PQ distances alone comes in at 0.80 on your benchmark. You add re-ranking: take the top 200 by PQ distance and re-score them with full vectors stored on local SSD (200 × 3,072 bytes ≈ 600 KB of reads per query). Recall@10 rises to 0.96.

**Step 5: decide.** For the next six months, HNSW on one 64 GB server plus a replica for availability. Plan the IVF-PQ with re-ranking path for the 40 million mark, and keep the recall benchmark in CI so that any index change has to prove itself.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Flat (exact) | Perfect recall, no build, easy updates | Cost linear in N | Under a few hundred thousand vectors, or after a selective filter |
| HNSW | High recall at low latency, good inserts | Full vectors plus links in RAM, slow large builds, weak deletes | Up to tens of millions of vectors that fit in memory |
| IVF (float vectors) | Simple, tunable with nprobe | Needs training; misses near cluster edges | Large corpora, batch-built indexes |
| IVF-PQ plus re-rank | 32× or more memory reduction | Approximate distances, needs training and re-ranking | Hundreds of millions to billions of vectors |
| Scalar or binary quantization | 4× to 32× smaller, easy | Lower precision, usually needs re-ranking | Memory-bound HNSW or flat indexes |

Failure modes to plan for:

- **Unmeasured recall.** Default parameters return plausible but incomplete results. Measure recall@k against exact search on held-out queries.
- **Selective filters with post-filtering.** Queries return fewer than k results, or none. Test with real filters and use filter-aware search or partitions.
- **Recall decay after churn.** Many deletes and updates degrade an HNSW graph. Monitor recall and rebuild periodically.
- **Stale IVF centroids.** Centroids trained on last year's data fit new content poorly, so lists become unbalanced. Retrain when the data distribution shifts.
- **Memory surprise.** Index plus metadata plus text exceeds RAM and the server swaps. Size with arithmetic before you load data.

## Common mistakes

- **Reaching for ANN at 50,000 vectors:** exact search is fast at that size and has perfect recall. Start flat and switch when latency demands it.
- **Thinking HNSW saves memory:** it adds links on top of full vectors. Quantize if memory is the problem.
- **Tuning by feel instead of measuring recall:** you cannot see missed neighbours by looking at results. Compute exact neighbours offline and track recall@k.
- **Using PQ distances as final scores:** approximation errors reorder close results. Re-rank the top candidates with full vectors.
- **Ignoring filters in benchmarks:** unfiltered recall can look excellent while filtered queries return nothing. Benchmark with production filters.
- **Setting efSearch below k:** the search cannot return k good results from a smaller candidate list. Keep efSearch at least k, usually well above.

## In an interview

This comes up as "how would you search 100 million embeddings in under 50 ms?" A strong answer starts with the arithmetic for exact search, then names the two ANN families: HNSW for high recall in RAM, IVF-PQ for memory-bound scale. It explains the knobs (M and efSearch, nlist and nprobe), sizes the memory with numbers, mentions re-ranking compressed results with full vectors, and insists on measuring recall@k against exact search. It also raises filtering and sharding.

Likely follow-ups:

- **"How do you know your ANN index is good enough?"** Compute exact top-k for a few thousand held-out queries, then measure the index's recall@k and latency at several parameter settings and pick the cheapest one that meets the target.
- **"The index no longer fits in memory. What now?"** Shard by id range or tenant and merge top-k from each shard, or quantize (int8, PQ) and re-rank with full vectors stored on SSD.
- **"Why do filtered queries return fewer than k results?"** Post-filtering after ANN drops most of the top k when the filter is selective. Use filter-aware search, over-fetch, or switch to exact search over the filtered subset.

## Practice

1. Size a flat index, an HNSW index with M = 32, and an IVF-PQ index with 64-byte codes for 50 million 1,024-dim float32 vectors. Ignore centroids.

> [!TIP]
> **Answer:** Flat: 50,000,000 × 1,024 × 4 = 204.8 GB. HNSW with M = 32: links ≈ 2 × 32 × 4 + 128/31 ≈ 260 bytes per vector, so 50,000,000 × (4,096 + 260) ≈ 217.8 GB. IVF-PQ: 50,000,000 × (64 + 8) = 3.6 GB.

2. An IVF index has 1 million vectors and `nlist` = 4,096. With `nprobe` = 16, about how many vectors does a query scan, and what fraction of the index is that? What happens to recall and latency if you raise `nprobe` to 64?

> [!TIP]
> **Answer:** About 1,000,000 / 4,096 ≈ 244 vectors per list, so 16 × 244 ≈ 3,900 vectors, about 0.4% of the index. At `nprobe` = 64 the scan grows to about 15,600 vectors (1.6%), roughly 4× the list-scanning work, and recall rises because fewer true neighbours sit in unprobed lists.

3. A team reports recall@10 = 0.99 for their HNSW index, but users of one small tenant complain that search returns only two or three results. Explain the likely cause.

> [!TIP]
> **Answer:** The recall benchmark was unfiltered. In production the tenant filter is applied after the ANN search, so most of the top 10 belong to other tenants and are dropped. Use filter-aware search, over-fetch, exact search over the tenant's vectors, or a per-tenant index.

## Recap

- Exact search costs N × d multiply-adds and reads every vector: fine for small N, impossible at tens of millions with tight latency.
- ANN indexes narrow the search to a small candidate set, and their quality is recall@k against exact search.
- HNSW is a layered graph: greedy search from a sparse top layer down to a dense bottom layer, tuned with M and efSearch.
- HNSW keeps full vectors plus about 4% extra for links, so it saves time, not memory.
- IVF searches only the nprobe nearest of nlist clusters; PQ compresses each vector to a few bytes, about 32× smaller in the 96-byte example.
- Re-rank compressed results with full vectors to recover precision.
- Vector databases add persistence, updates, filtering and sharding; test filtered recall explicitly.

## Further reading

- [HNSW (Malkov and Yashunin)](https://arxiv.org/abs/1603.09320): the layered graph, its parameters and the construction heuristics.
- [Billion-scale similarity search with GPUs (Johnson, Douze and Jégou)](https://arxiv.org/abs/1702.08734): IVF with product quantization at billion scale.
- [The Faiss library (Douze et al.)](https://arxiv.org/abs/2401.08281): a broad overview of index types, quantization and trade-offs.
- [Faiss wiki](https://github.com/facebookresearch/faiss/wiki): practical guidelines for choosing and tuning an index.
- [ANN-Benchmarks](https://ann-benchmarks.com/): recall versus queries-per-second curves for many libraries on public datasets.
