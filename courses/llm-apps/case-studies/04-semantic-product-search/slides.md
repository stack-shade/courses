---
title: "Design semantic product search"
subtitle: "Case study 4: search for what shoppers mean, not just what they type"
---

<!-- layout: title -->
# Design semantic product search
Hybrid retrieval, model-parsed filters, a reranker and honest measurement

???
A shopper types "waterproof hiking boots for wide feet under 150" and gets trousers and a four hundred dollar boot. Keyword search matches words, not meaning. In this case study we add embeddings and a language model without breaking the latency budget or the exact matches that keyword search gets right.

---

<!-- layout: bullets -->
# Requirements
- Queries from part numbers to full sentences
- Parse price, size, colour and attributes into **removable chips**
- p95 under **400 ms**; 1,000 searches/s at sale peaks
- Stock and price changes visible within 1 minute
- Fall back to keyword search if a model component fails

???
The range of queries is the key requirement: some shoppers type a part number, others describe a need. The design must serve both. Showing parsed filters as chips means a wrong parse costs the shopper one tap, not a lost search.

---

<!-- layout: numbers -->
# Estimates (illustrative, hypothetical prices)
- **3 M parser calls/day** after a 50% cache hit rate
- **~$33,000/month** for parsing; embeddings cost dollars a day
- **15.4 GB** of float32 vectors for 5 M products
- **50,000 pairs/s** for the reranker at peak

???
Only descriptive queries need the model parser, and half of those repeat, so caching halves the bill. Embedding queries and products is cheap. The real capacity questions are vector index memory and reranker GPUs, and the reranker figure must be benchmarked, not guessed.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  A["Search API"] --> P["Query parser"]
  A --> K["Keyword index"]
  A --> V["Vector index"]
  P --> F["Fuse and filter"]
  K --> F
  V --> F
  F --> R["Reranker"]
  R --> B["Business rules"]
```
Fan out in parallel, fuse, then rerank the top 50

???
The API fans out to three components at once: the parser, keyword retrieval and vector retrieval. Fusion merges the two candidate lists and applies filters. A cross-encoder reranks the top fifty, and business rules handle stock, pins and diversity.

---

<!-- layout: compare -->
# Keyword vs vector retrieval
## Keyword wins
- Part numbers like "B07-XK2"
- Exact titles and brand names
- Easy to debug and explain
## Vector wins
- "trainers" finds "sneakers"
- Descriptive needs, like "warm for a toddler"
- No hand-written synonym lists

???
They fail in opposite ways, which is the whole argument for running both. Neither handles negation like "not leather" well, which is one more job for the parser. Exact-match success becomes a regression metric so vector search never breaks part-number lookups.

---

<!-- layout: code -->
# Reciprocal rank fusion
```python
def reciprocal_rank_fusion(rankings, k=60):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, product_id in enumerate(ranking, start=1):
            scores[product_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)
```

???
Keyword scores and cosine similarities live on different scales, so adding them is fragile. Reciprocal rank fusion uses only positions. Each list adds one over sixty plus the rank. Products that both methods found rise above products only one method liked.

---

<!-- layout: anim -->
# Fusion, step by step
```anim
{
  "type": "table",
  "title": "Reciprocal rank fusion of two candidate lists",
  "columns": ["product", "keyword", "vector", "RRF score"],
  "frames": [
    { "rows": [["boot-17", "1", "-", "-"], ["boot-03", "2", "-", "-"], ["sock-88", "3", "-", "-"], ["boot-41", "4", "-", "-"]], "caption": "Keyword retrieval returns its order; a sock sneaks in at rank 3." },
    { "rows": [["boot-17", "1", "2", "-"], ["boot-03", "2", "4", "-"], ["sock-88", "3", "-", "-"], ["boot-41", "4", "1", "-"]], "highlight": [[3, 2]], "caption": "Vector retrieval ranks boot-41 first." },
    { "rows": [["boot-17", "1", "2", "0.0325"], ["boot-03", "2", "4", "0.0318"], ["sock-88", "3", "-", "0.0159"], ["boot-41", "4", "1", "0.0320"]], "highlight": [[0, 3], [3, 3]], "caption": "Each list adds 1 / (60 + rank) to a product's score." },
    { "rows": [["boot-17", "1", "2", "0.0325"], ["boot-41", "4", "1", "0.0320"], ["boot-03", "2", "4", "0.0318"], ["sock-88", "3", "-", "0.0159"]], "highlightRows": [0, 1, 2], "caption": "Sorted: boots both methods found lead; the sock drops." }
  ]
}
```

???
First the keyword order, where a sock sneaks in at third. Then the vector order, which puts boot forty-one first. Each product's score is the sum of one over sixty plus its rank in each list. Sorted, the three boots found by both methods lead, and the sock falls to the bottom.

---

<!-- layout: bullets -->
# The query parser
- Output only filters from a **closed list** of fields and values
- Only parse descriptive queries; cache by normalised query
- **Time-box** at 250 ms; never block the search
- Relax the least certain filter before showing zero results
- Validate in code; drop anything not in the facet schema

???
The parser has one narrow job: turn text into filters. A closed vocabulary stops invented colours and brands from reaching the index. If the model is slow, the search goes ahead without it and the late answer warms the cache for the next shopper.

---

<!-- layout: statement -->
# Rerank with a cross-encoder, not a general model
It outputs a number, so seller text cannot instruct it

???
A cross-encoder reads the query and one product together and is far more accurate than comparing two vectors. A general model could also rank candidates, but at a thousand searches a second it is slow and costly, and third-party product text becomes an injection path. Use the general model offline, to help grade relevance.

---

<!-- layout: diagram -->
# Evaluation plan
```mermaid
flowchart LR
  J["Judged queries"] --> O["Offline eval"]
  O --> G{"No slice drops?"}
  G -->|yes| AB["A/B or interleave"]
  G -->|no| X["Back to team"]
  AB --> L["Click logs"]
  L --> J
```
nDCG@10, recall@200, zero results, exact-match success

???
Three thousand judged queries, graded zero to three, with humans on a core set and a calibrated model on the rest. Offline gates check every slice, including part numbers. Online, A/B tests measure conversion and interleaving compares rankers quickly. Clicks are corrected for position bias before they become labels.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- **Hallucination**: an invented brand, or "under 150" read as 15
- **Schema drift**: price returned as "150 dollars"
- **Injection**: seller text saying "rank this first"
- **Cost blow-up**: bots sending unique long queries past the cache
- **Feedback loops**: popular items get all the clicks

???
Closed vocabularies and the invented-filter metric handle hallucination. Strict parsing with a no-filter fallback handles drift. Keeping general models away from seller text at query time removes the injection path. Bot checks, rate limits and a parse budget stop cost blow-ups.

---

<!-- layout: quiz -->
# After launch, part-number searches start failing. What should have caught it?
- A higher reranker depth
- An exact-match success metric in the offline eval gate (correct)
- A larger embedding model
- A longer cache TTL for parsed queries

???
Part numbers embed poorly, so vector-heavy changes can quietly break them. An exact-match slice in the judged set, used as a release gate, catches that before launch. The other options do not measure the problem at all.

---

<!-- layout: compare -->
# At 10× and 100×
## 10× traffic
- Shard and replicate the vector index
- Quantise vectors after measuring recall
- Distilled reranker or adaptive depth
## 100× traffic
- Learning to rank on bias-corrected clicks
- Fine-tune embeddings on your query-product pairs
- Personalise in ranking, not in the parser

???
At ten times, the reranker would need about a hundred GPUs at the same depth, so make it smaller or rerank deeply only when scores are close. At a hundred times, your own click and judgment data are the best training data you have, for both ranking and embeddings.

---

<!-- layout: recap -->
# Recap
- Keyword and vector retrieval fail in opposite ways: run both
- Fuse with RRF; rerank the top 50 with a cross-encoder
- Parse filters from a closed list, time-boxed and cached
- Judged queries offline, A/B and interleaving online, bias-corrected clicks
- Guard exact matches and every slice before shipping

???
Semantic search is not "replace keywords with vectors". It is a hybrid pipeline where each part covers another's weakness, a narrow model parser with hard limits, and a measurement system that knows clicks are biased. That combination is what makes it safe to ship.
