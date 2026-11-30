---
title: "Vector search and indexes"
subtitle: "Module 3: Retrieval-augmented generation"
---

<!-- layout: title -->
# Vector search and indexes
Find near neighbours without checking every vector.

???
In this lesson we scale retrieval from thousands of vectors to tens of millions. We will see why exact search stops working, how HNSW graphs and IVF with product quantization trade recall for speed, and how to size an index's memory with real arithmetic.

---

<!-- layout: numbers -->
# Exact search at 10 million vectors
- **30.72 GB** of 768-dim float32 vectors
- **7.68 billion** multiply-adds per query
- **About 1.5 s** just to read memory at an illustrative 20 GB/s
- **50 ms** retrieval budget you actually have

???
Ten million times seven hundred sixty-eight times four bytes is thirty point seven gigabytes, and exact search reads all of it for every query. That is more than a second per query on one server. We need to look at a tiny fraction of the vectors instead.

---

<!-- layout: diagram -->
# Every ANN index does two things
```mermaid
flowchart LR
    Q["Query"] --> R["Route cheaply"]
    R --> C["Small candidate set"]
    C --> S["Score candidates"]
    S --> K["Top k"]
```
Quality is recall@k against exact search.

???
Approximate nearest neighbour indexes first narrow the search to maybe a tenth of a percent of the vectors, then score only those. You measure them with recall at k: of the true top k from exact search, how many came back.

---

<!-- layout: bullets -->
# Exact search still has a place
- Perfect recall, no build, instant updates
- Fine below **a few hundred thousand** vectors
- Right after a selective metadata filter
- Always needed offline to **measure ANN recall**

???
Do not reach for an approximate index too early. Exact search is simple and correct, and at small scale it is fast. You also need it to compute the true neighbours that every recall benchmark compares against.

---

<!-- layout: section -->
# HNSW
A layered graph you walk greedily.

???
HNSW, from Malkov and Yashunin, is the index you will meet most often in vector databases. It is a graph of neighbours with express layers on top, like a skip list.

---

<!-- layout: diagram -->
# Layers like motorways and side streets
```mermaid
flowchart TD
    E["Entry point"] --> L2["Layer 2: few nodes, long links"]
    L2 --> L1["Layer 1: about 1 in M nodes"]
    L1 --> L0["Layer 0: all nodes, short links"]
    L0 --> K["Top k from efSearch candidates"]
```

???
Every node lives in layer zero. Each node also reaches higher layers with exponentially falling probability, so with M of sixteen about one in sixteen reaches layer one. Upper layers make long jumps, the bottom layer makes the precise final steps.

---

<!-- layout: anim -->
# Greedy search, layer by layer
```anim
{
  "type": "graph",
  "title": "HNSW search for the nearest node",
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
    { "active": ["A2"], "status": { "A2": "d=0.9" }, "caption": "Start at entry point A in the top layer." },
    { "active": ["A2", "F2"], "edges": [["A2", "F2"]], "status": { "F2": "d=0.6" }, "caption": "F is closer, so move to F." },
    { "active": ["F2", "F1"], "edges": [["F2", "F1"]], "caption": "Nothing closer in layer 2. Drop to layer 1." },
    { "active": ["F1", "C1"], "edges": [["F1", "C1"]], "status": { "C1": "d=0.5" }, "caption": "C is closer at 0.5. Move to C." },
    { "active": ["C1", "C0"], "edges": [["C1", "C0"]], "caption": "Nothing closer in layer 1. Drop to layer 0." },
    { "active": ["C0", "B0", "D0"], "edges": [["C0", "B0"], ["C0", "D0"]], "status": { "B0": "d=0.7", "D0": "d=0.1" }, "caption": "D is much closer at 0.1. Move to D." },
    { "active": ["D0", "E0"], "edges": [["D0", "E0"]], "status": { "D0": "best 0.1", "E0": "d=0.3" }, "caption": "E is farther. D is the answer." }
  ]
}
```

???
We start at the entry point at the top and always move to a closer neighbour. When nothing is closer, we drop a layer at the same node. In layer zero the real search keeps a list of efSearch candidates, not just one, and returns the best k.

---

<!-- layout: bullets -->
# The HNSW knobs
- **M:** links per node; 2M in layer 0
- **efConstruction:** build-time candidate list; slower build, better graph
- **efSearch:** query-time list, at least k; tune per query
- Weak spots: RAM, large builds, heavy deletes

???
M sets graph density and memory. efConstruction sets graph quality at build time. efSearch is the dial you turn at query time to trade latency for recall, without rebuilding. Names vary by library, so check the docs of the one you use.

---

<!-- layout: section -->
# IVF and product quantization
Search fewer vectors, and make each one smaller.

???
The second family comes from the FAISS work on billion-scale search. IVF cuts how many vectors you scan, and product quantization cuts how many bytes each one takes.

---

<!-- layout: compare -->
# Two separate savings
## IVF: fewer vectors
- k-means into **nlist** clusters
- Probe the **nprobe** nearest lists
- nlist 16,384, nprobe 32: scan **0.2%**
- Misses neighbours across cluster edges
## PQ: smaller vectors
- Split 768 dims into **96 × 8**
- 256 centroids each, **1 byte** per part
- 3,072 bytes becomes **96 bytes**
- Distances are approximate: re-rank

???
IVF compares the query with every centroid, then scans only a few lists. With these numbers that is about nineteen thousand five hundred of ten million vectors. Product quantization replaces each eight-dimension slice with the id of its nearest centroid, so each vector shrinks thirty-two times, and you re-score the top results with full vectors.

---

<!-- layout: code -->
# Memory sizing
```python
n, d = 10_000_000, 768
flat  = n * d * 4                       # 30.72 GB
links = 2*16*4 + (16*4)/15              # ~132 B (M=16)
hnsw  = n * (d * 4 + links)             # 32.04 GB
sq8   = n * d                           # 7.68 GB
ivfpq = n * (96 + 8) + 16_384 * d * 4   # 1.09 GB
```

???
Flat is vectors times dimensions times four bytes. HNSW adds about a hundred and thirty-two bytes of links per vector with M of sixteen. One-byte scalar quantization is four times smaller. IVF-PQ stores ninety-six bytes of code plus an eight-byte id, plus the centroids.

---

<!-- layout: anim -->
# HNSW is fast, not small
```anim
{
  "type": "bars",
  "title": "Memory for 10 million 768-dim vectors",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Flat float32", "value": 30.72 }], "caption": "Flat: every float32 vector, 30.72 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }], "caption": "HNSW adds links: 32.04 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }, { "label": "int8 vectors", "value": 7.68 }], "caption": "int8 quantization: 7.68 GB." },
    { "bars": [{ "label": "Flat float32", "value": 30.72 }, { "label": "HNSW M=16", "value": 32.04 }, { "label": "int8 vectors", "value": 7.68 }, { "label": "IVF-PQ 96 B", "value": 1.09 }], "highlight": ["IVF-PQ 96 B"], "caption": "IVF-PQ: about 1.09 GB." }
  ]
}
```

???
The first two bars are the surprise. HNSW makes search thousands of times faster but uses slightly more memory than flat search. Only quantization shrinks memory, which is why large systems combine a fast index with compressed vectors and a re-rank step.

---

<!-- layout: bullets -->
# Filtering is the hard part
- **Post-filter:** top 10, then drop non-matches; may leave zero
- **Pre-filter:** search only matches; can break graph connectivity
- Selective filter? Exact search over the subset
- Large tenants: a **separate index or partition**

???
Real queries carry conditions like tenant or language. If you filter after the ANN search and the filter matches one percent of the corpus, the top ten may contain nothing usable. Test recall with your real filters, not just unfiltered benchmarks.

---

<!-- layout: numbers -->
# Worked example: pick an index
- **32 GB** HNSW fits a 64 GB server today
- **0.97** recall@10 at efSearch 100, p95 8 ms (illustrative)
- **128 GB** HNSW at 40 million vectors: too big
- **4.2 GB** IVF-PQ plus re-rank of top 200 at 40 million

???
Today HNSW fits and meets the recall target after tuning efSearch on a held-out benchmark. At forty million vectors it would not fit, so we plan IVF with product quantization and re-rank the top two hundred with full vectors from SSD. The recall benchmark stays in CI so every change must prove itself.

---

<!-- layout: quiz -->
# Your HNSW index uses too much RAM. Which change actually reduces memory?
- Raise efSearch
- Raise M
- Quantize vectors to int8 or PQ codes (correct)
- Lower efConstruction

???
efSearch and efConstruction change search and build effort, not stored size. Raising M adds more links and more memory. Quantizing the vectors is what shrinks the footprint, usually with a re-rank step to keep precision.

---

<!-- layout: recap -->
# Recap
- Exact search costs **N × d** per query; fine at small scale
- ANN narrows to candidates; measure **recall@k**
- HNSW: greedy descent through layers; tune M and efSearch
- IVF scans **nprobe** of **nlist** lists; PQ shrinks vectors 32×
- Size memory with arithmetic before loading data
- Benchmark recall **with your real filters**

???
That is how vector indexes scale. Next lesson we add a second kind of search, keyword search with BM25, merge it with vectors using reciprocal rank fusion, and sharpen the final order with a reranker.
