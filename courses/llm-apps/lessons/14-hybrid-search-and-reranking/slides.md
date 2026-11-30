---
title: "Hybrid search and reranking"
subtitle: "Module 3: Retrieval-augmented generation"
---

<!-- layout: title -->
# Hybrid search and reranking
Two retrievers, one merge, one careful judge.

???
Vector search and keyword search fail on different queries. In this lesson we run both, merge them with reciprocal rank fusion, and reorder the result with a cross-encoder reranker inside a latency budget.

---

<!-- layout: numbers -->
# Two methods, different misses (illustrative)
- **0.78** recall@10 for vector search
- **0.71** recall@10 for keyword search
- **0.86** recall@10 after merging both
- **200** labelled queries behind every number

???
These numbers are illustrative, but the pattern is common. Vectors miss error codes and names. Keywords miss paraphrases. Because the failures only partly overlap, merging the lists finds answers that neither finds alone.

---

<!-- layout: diagram -->
# The three-stage pipeline
```mermaid
flowchart LR
    Q["Query"] --> B["BM25 top 50"]
    Q --> V["Vector top 50"]
    B --> F["RRF fuse"]
    V --> F
    F --> R["Rerank"]
    R --> K["Top 5 to model"]
```
Cheap and wide first, expensive and precise last.

???
The retrievers only need high recall at fifty. The reranker only needs high precision at five. Each stage is judged on its own job, which keeps the whole system easy to tune.

---

<!-- layout: section -->
# BM25
Keyword search, done properly.

???
BM25 is the standard scoring function for keyword search. It runs over an inverted index: for each term, the list of documents that contain it.

---

<!-- layout: code -->
# The BM25 formula
```text
score(D, Q) = Σ_q IDF(q) × f(q,D) × (k1 + 1)
              / (f(q,D) + k1 × (1 − b + b × |D| / avgdl))

IDF(q) = ln(1 + (N − n(q) + 0.5) / (n(q) + 0.5))

k1 = 1.2   saturation of repeated terms
b  = 0.75  length normalisation
```

???
For each query term, multiply how rare it is by a term-frequency part that saturates and that discounts long documents. Lucene, under Elasticsearch and OpenSearch, defaults to k1 of one point two and b of point seven five.

---

<!-- layout: bullets -->
# Three ideas in one formula
- **Rare terms win:** IDF 5.66 for 3 of 1,000 docs, 0.92 for 400
- **Repetition saturates:** tf part 1.0, 1.375, 1.571 for 1, 2, 3 hits
- **Ceiling:** never more than k1 + 1 = 2.2
- **Long documents** get less credit per mention

???
An error code that appears in three documents is worth six times a common word. Saying a word ten times does not make a page ten times more relevant. And a mention in a short focused page counts more than a passing mention in a long one.

---

<!-- layout: numbers -->
# Worked score: "error E1043 timeout"
- **12.997** for D1: 80 tokens, mentions E1043 twice
- **8.241** of that from E1043 alone
- **5.728** for D2: 200 tokens, more "timeout", no E1043
- **2.3×** gap, driven by one rare term

???
D2 says timeout four times and error five times, but it never mentions the code and it is twice the average length. D1 wins easily because the rare term carries most of the score. This is exactly the query where embeddings struggled.

---

<!-- layout: section -->
# Reciprocal rank fusion
Merge by rank, not by score.

???
BM25 scores are unbounded and change per query. Cosine scores sit in a narrow band. Adding them lets one dominate, so we merge using ranks instead.

---

<!-- layout: code -->
# RRF in six lines
```python
def rrf(rankings, k=60):
    scores = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
```

???
Each list gives a document one over sixty plus its rank. Missing from a list means zero from that list. Cormack, Clarke and Büttcher used k of sixty, and it remains the common default because it works without tuning.

---

<!-- layout: anim -->
# Fusing two lists
```anim
{
  "type": "table",
  "title": "RRF with k = 60",
  "columns": ["doc", "vector rank", "BM25 rank", "RRF score"],
  "frames": [
    { "rows": [["d3", "1", "-", "-"], ["d1", "2", "-", "-"], ["d5", "3", "-", "-"], ["d2", "4", "-", "-"], ["d7", "5", "-", "-"], ["d4", "-", "-", "-"], ["d6", "-", "-", "-"]], "caption": "Vector ranks first. d3 leads." },
    { "rows": [["d3", "1", "3", "-"], ["d1", "2", "1", "-"], ["d5", "3", "-", "-"], ["d2", "4", "5", "-"], ["d7", "5", "-", "-"], ["d4", "-", "2", "-"], ["d6", "-", "4", "-"]], "highlight": [[1, 2], [5, 2]], "caption": "Add BM25 ranks. d1 leads there; d4 and d6 are BM25-only." },
    { "rows": [["d3", "1", "3", "0.0323"], ["d1", "2", "1", "0.0325"], ["d5", "3", "-", "0.0159"], ["d2", "4", "5", "0.0310"], ["d7", "5", "-", "0.0154"], ["d4", "-", "2", "0.0161"], ["d6", "-", "4", "0.0156"]], "highlight": [[0, 3], [1, 3], [3, 3]], "caption": "Sum 1/(60 + rank) over the lists each doc is in." },
    { "rows": [["d1", "2", "1", "0.0325"], ["d3", "1", "3", "0.0323"], ["d2", "4", "5", "0.0310"], ["d4", "-", "2", "0.0161"], ["d5", "3", "-", "0.0159"], ["d6", "-", "4", "0.0156"], ["d7", "5", "-", "0.0154"]], "highlightRows": [0, 1, 2], "caption": "Docs found by both methods fill the top three." }
  ]
}
```

???
Watch d2. It was only fourth and fifth, yet it beats d4, which was second in BM25. With k of sixty, neighbouring ranks are worth almost the same, so appearing in both lists matters most. If one retriever is clearly stronger for your traffic, weight its list.

---

<!-- layout: compare -->
# Bi-encoder versus cross-encoder
## Bi-encoder
- Query and document encoded **separately**
- Document vectors precomputed
- Searches millions in milliseconds
## Cross-encoder
- Query and document read **together**
- One model pass per pair, nothing precomputed
- Catches negation and wrong entities

???
The cross-encoder sees every query word next to every document word, so it judges relevance much better. But it cannot precompute anything, so it can only score a short list. That is why it sits after retrieval, not instead of it.

---

<!-- layout: anim -->
# Where the latency goes
```anim
{
  "type": "bars",
  "title": "Retrieval budget per query (illustrative)",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }], "caption": "Without reranking: about 36 ms." },
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }, { "label": "Rerank 50", "value": 120 }], "highlight": ["Rerank 50"], "caption": "Reranking 50 candidates dominates at 120 ms." },
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }, { "label": "Rerank 20", "value": 50 }], "highlight": ["Rerank 20"], "caption": "Reranking 20 cuts it to 50 ms." }
  ]
}
```

???
The reranker is almost always the biggest cost, and its dial is the candidate count. Plot recall at depth ten, twenty, fifty and a hundred after fusion. If twenty is almost as good as fifty, rerank twenty.

---

<!-- layout: numbers -->
# Worked example results (illustrative)
- **0.95** recall@50 after RRF fusion
- **0.70 → 0.84** recall@5 with a reranker on 50
- **0.82** recall@5 reranking 20, saving 70 ms
- **0.86** after adding an exact field for error codes

???
Fusion put the right chunk somewhere in the top fifty for most queries. The reranker moved it into the top five. Reranking twenty instead of fifty cost a little recall and brought latency inside budget. The last gain came from fixing how codes were tokenized.

---

<!-- layout: quiz -->
# Recall@50 after fusion is 0.60. What should you improve first?
- The reranker model
- The retrievers or the fusion (correct)
- The number of chunks sent to the model
- The RRF constant k

???
A reranker can only reorder what retrieval found. If four in ten queries have no right answer in the top fifty, no reranker can put one in the top five. Fix retrieval recall first: analyzers, chunking, embedding model or a second retriever.

---

<!-- layout: recap -->
# Recap
- Vectors and keywords fail on **different** queries
- BM25: IDF × saturating, length-normalised term frequency
- Merge with **RRF**: Σ 1/(60 + rank), not raw scores
- Cross-encoders read query and document **together**
- Rerank the fewest candidates that keep recall
- Index identifiers in an **exact** field

???
That is hybrid search. Next lesson we put retrieval and generation together into a full RAG pipeline, and learn to measure retrieval and answers separately so we know which half to fix.
