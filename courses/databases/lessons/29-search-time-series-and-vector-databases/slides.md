---
title: "Search, time-series and vector databases"
subtitle: "Module 6: Scaling and beyond SQL"
---

<!-- layout: title -->
# Search, time-series and vector databases
Three index ideas for three kinds of question.

???
Some questions do not fit a B-tree. Which documents mention these words? What happened over this time range? Which items are closest in meaning? Today we look at the index behind each one: inverted indexes, time-partitioned rollups and HNSW graphs.

---

<!-- layout: numbers -->
# Three features, three problems
- **800 ms** per `ILIKE '%red%'` search over 2 million rows
- **432 million** metric points per day
- **768** numbers per product embedding

???
A leading wildcard cannot use a B-tree, so search scans every row and cannot rank. Metrics pile up at hundreds of millions of rows a day. And similarity search over embeddings is too slow if you compare against every product.

---

<!-- layout: diagram -->
# Derived indexes beside the source of truth
```mermaid
flowchart LR
    DB[("Main database")] -->|"change stream"| P[Pipeline]
    P --> S["Search index"]
    P --> V["Vector index"]
    M["Servers"] --> T["Time-series store"]
```
Derived indexes lag and can be rebuilt; metrics need their own durability.

???
Search and vector indexes are copies shaped for one question. They lag the source slightly, and if they break you rebuild them from it. Time-series data often has no other home, so it needs its own backup plan.

---

<!-- layout: anim -->
# An inverted index

```anim
{
  "type": "table",
  "title": "red AND trail",
  "columns": ["Term", "Posting list (doc IDs)"],
  "frames": [
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"]], "caption": "One sorted posting list per term." },
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"]], "highlightRows": [0, 3], "caption": "The query reads two lists." },
    { "rows": [["red", "1, 3, 4"], ["running", "1, 2"], ["shoes", "1, 4"], ["trail", "1, 4"], ["wool", "3"], ["red AND trail", "1, 4"]], "highlightRows": [5], "caption": "Merge the sorted lists: docs 1 and 4." }
  ]
}
```

???
Each term maps to a sorted list of documents that contain it. For red and trail we read just those two lists and walk them side by side, like merge sort. Documents containing neither word are never touched.

---

<!-- layout: bullets -->
# Building the index
- **Tokenise** text into words
- **Normalise**: lowercase, strip accents
- **Stem**: "running" and "runs" become "run"
- Append doc ID and positions to each posting list
- Immutable **segments** merge in the background

???
Each document passes through the same analysis steps as each query, so the terms line up. Positions enable phrase queries. Many engines write immutable segments and merge them, much like LSM compaction, which is why new documents appear after a short delay.

---

<!-- layout: code -->
# BM25 in one formula
```text
score = sum over query terms t of
  idf(t) × tf × (k1 + 1)
         / (tf + k1 × (1 − b + b × len / avg_len))

idf(t) = ln(1 + (N − n_t + 0.5) / (n_t + 0.5))
# Lucene defaults: k1 = 1.2, b = 0.75
```

???
BM25 combines three ideas. Term frequency helps but saturates, controlled by k1. Rare terms count more, through idf. And long documents are discounted, controlled by b. In our four-document example, a short document with each term once beat a long one that said red twice.

---

<!-- layout: section -->
# Time-series data
Append-heavy, range-queried, less valuable with age.

???
Metrics and sensor readings have a very regular shape. Time-series stores exploit it with time partitions, compression, rollups and retention.

---

<!-- layout: bullets -->
# Storage tricks
- **Partition by time**: prune by range, drop old chunks whole
- **Delta-of-delta** timestamps: mostly zeros
- **XOR** of consecutive values: mostly zero bits
- **Columnar** layout for fast aggregates
- Keep label **cardinality** bounded

???
Regular timestamps compress to almost nothing when you store the change in the gap. Slowly changing values compress well with XOR, as described in the Gorilla paper. The danger is cardinality: a label like user ID turns one metric into millions of series.

---

<!-- layout: diagram -->
# Downsampling tiers
```mermaid
flowchart LR
    W["Every 10 s"] --> R["Raw: 14 days"]
    R -->|"rollup"| M["1 min: 90 days"]
    M -->|"rollup"| H["1 h: 2 years"]
```
Store min, max, average and count, so spikes survive.

???
Each tier is computed from the one above before that tier expires. Keep min and max as well as the average, because an average of thirty percent can hide a burst to one hundred percent. Make retention wait for the rollup job, or you lose detail for good.

---

<!-- layout: anim -->
# What tiers save

```anim
{
  "type": "bars",
  "title": "Storage for 2 years of metrics (illustrative)",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }], "caption": "Raw for 2 years: about 5,046 GB." },
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }, { "label": "Raw, 14 days", "value": 97 }, { "label": "1 min, 90 days", "value": 259 }], "caption": "Raw for 14 days plus 1-minute rollups: 356 GB." },
    { "bars": [{ "label": "Raw, 2 years", "value": 5046 }, { "label": "Raw, 14 days", "value": 97 }, { "label": "1 min, 90 days", "value": 259 }, { "label": "1 h, 2 years", "value": 35 }], "highlight": ["1 h, 2 years"], "caption": "Add hourly rollups: about 391 GB, 13 times less." }
  ]
}
```

???
Keeping every ten-second point for two years needs about five terabytes uncompressed. Raw data for fourteen days plus one-minute rollups for ninety days needs about three hundred fifty-six gigabytes. Adding hourly rollups for two years brings the total to about three hundred ninety-one, thirteen times less.

---

<!-- layout: section -->
# Vector search
Nearest neighbours in hundreds of dimensions.

???
Embeddings put similar items near each other. The question is how to find the nearest ones without comparing against everything.

---

<!-- layout: numbers -->
# Why exact search is slow
- **10 million** vectors × 768 dims × 4 bytes = **30.7 GB**
- **~1.5 s** per query to read it all at 20 GB/s
- **0.95** recall@10: a typical kind of target for approximate search

???
Exact search reads every vector for every query. At an illustrative twenty gigabytes per second, that is about a second and a half. So large vector indexes are approximate, and you measure them by recall: how many of the true nearest neighbours they return.

---

<!-- layout: anim -->
# HNSW: long hops, then local steps

```anim
{
  "type": "graph",
  "title": "HNSW search",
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
    { "active": ["a", "q"], "status": { "a": "dist 9" }, "caption": "Start at entry point A." },
    { "active": ["a", "f"], "edges": [["a", "f"]], "status": { "f": "dist 4" }, "caption": "A long top-layer link jumps to F." },
    { "active": ["f", "g", "e"], "edges": [["f", "g"], ["f", "e"]], "status": { "g": "dist 1", "e": "dist 2" }, "caption": "In the bottom layer, check F's neighbours." },
    { "active": ["g", "e", "q"], "muted": ["a", "b", "c"], "status": { "g": "result 1", "e": "result 2" }, "caption": "Return G and E; B was never examined." }
  ]
}
```

???
The search starts at a fixed entry point in the sparse top layer. A long link jumps close to the query. Then it drops to the dense bottom layer and steps greedily to closer neighbours, keeping a candidate list. It returns G and E without ever touching most of the data, which is the speed, and the reason recall is below one.

---

<!-- layout: compare -->
# HNSW knobs and costs
## Knobs
- `M`: links per node
- `ef_construction`: build effort
- `ef_search`: query candidates
## Costs
- Memory for vectors and links
- Slow builds; deletes leave holes
- Filtering can return too few results

???
More links and larger candidate lists raise recall and cost memory and time. Ef search can be tuned per query. Plan for memory, rebuilds after many deletes, and filtered queries, where filtering after the search may leave you short of results.

---

<!-- layout: quiz -->
# Why rank "red trail shoes" with BM25 instead of counting matches?
- Counting is slower
- BM25 weights rare terms higher, saturates repeats and discounts long documents (correct)
- BM25 does not need an index
- Counting cannot handle three terms

???
Raw counts reward long documents and repetition. BM25 gives rare terms more weight through idf, makes the tenth mention worth little, and normalises by length. That is why the short, focused product ranked first in our example.

---

<!-- layout: recap -->
# Recap
- Derived indexes lag the source and can be rebuilt
- Inverted index: term to sorted posting list; BM25 ranks
- Time series: time partitions, rollups with min and max, retention
- Keep metric cardinality bounded
- HNSW: approximate, tuned against measured recall

???
Each specialised store is one index idea plus the operations around it. Next lesson, the last of the course, covers operations: backups, point-in-time recovery, upgrades, monitoring, and a framework for choosing a database.
