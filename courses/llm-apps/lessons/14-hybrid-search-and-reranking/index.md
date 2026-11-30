---
title: "Hybrid search and reranking"
slug: "14-hybrid-search-and-reranking"
number: 14
module: "retrieval"
summary: "Keyword search with BM25, merging keyword and vector results with reciprocal rank fusion, and sharpening the final order with a cross-encoder reranker inside a latency budget."
objectives:
  - "Explain when keyword search beats vectors, and compute a BM25 score"
  - "Merge result lists with reciprocal rank fusion"
  - "Add a cross-encoder reranker and budget its latency"
prerequisites: ["11-embeddings-and-similarity", "13-vector-search-and-indexes"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Probabilistic Relevance Framework: BM25 and Beyond (Robertson and Zaragoza, 2009)"
    url: "https://doi.org/10.1561/1500000019"
  - title: "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods (Cormack, Clarke and Büttcher, SIGIR 2009)"
    url: "https://doi.org/10.1145/1571941.1572114"
  - title: "Passage Re-ranking with BERT (Nogueira and Cho, 2019)"
    url: "https://arxiv.org/abs/1901.04085"
  - title: "Sentence-BERT (Reimers and Gurevych, 2019)"
    url: "https://arxiv.org/abs/1908.10084"
  - title: "BEIR benchmark (Thakur et al., 2021)"
    url: "https://arxiv.org/abs/2104.08663"
---

## Why this matters

Back to the help centre from lesson 11. You label 200 real queries with the articles that answer them, and measure how often the right article is in the top 10.

Suppose vector search finds it for 156 of the 200 queries (recall@10 of 0.78) and keyword search finds it for 142 (0.71). Those figures are illustrative, but the pattern behind them is common. The two methods fail on *different* queries. Vector search misses "error E1043 on export" because the code barely moves the embedding. Keyword search misses "I can't get into my account" because it shares no words with "Reset your password".

If the two failure sets overlap only partly, merging the two result lists catches queries that either method alone would miss. Say the merged list finds the answer for 172 queries (0.86). Then a reranker reorders the merged candidates so that the best one is first rather than seventh, which matters because the language model only sees the top few.

This lesson builds that three-stage pipeline: **BM25** keyword search, **reciprocal rank fusion** to merge, and a **cross-encoder** to rerank, with a latency budget for each stage.

## Mental model

Think of hiring. Two recruiters search for candidates in different ways: one searches by exact keywords on CVs, the other by "people like this". Each gives you a ranked shortlist. You merge the shortlists, and then a careful interviewer, who is slow and expensive, spends time with only the top 50 and picks the best 5.

```mermaid
flowchart LR
    Q["Query"] --> B["BM25: top 50"]
    Q --> V["Vector ANN: top 50"]
    B --> F["Fuse with RRF"]
    V --> F
    F --> C["Top 50 candidates"]
    C --> R["Cross-encoder rerank"]
    R --> K["Top 5 to the model"]
```

Notice the shape: cheap, wide retrieval first, then an expensive, accurate judge on a short list. Each stage only needs to be good at its own job. The retrievers need high recall at 50. The reranker needs high precision at 5.

## BM25: keyword search done properly

### The inverted index

Keyword search uses an **inverted index**: for every term, a list of the documents that contain it and how often. A query looks up its terms, reads only those lists, and scores the documents that appear. Rare terms have short lists, so lookups are fast even for millions of documents.

```mermaid
flowchart LR
    Q["Query: error e1043"] --> T1["Term: error"]
    Q --> T2["Term: e1043"]
    T1 --> P1["Posting list: 400 docs"]
    T2 --> P2["Posting list: 3 docs"]
    P1 --> S["Score docs found in the lists"]
    P2 --> S
    S --> K["Top k by BM25"]
```

Notice that documents with none of the query terms are never touched. That is why keyword search scales so well, and also why it returns nothing for a paraphrase that shares no terms.

### The formula

**BM25** is the standard scoring function for this kind of search. It comes from the probabilistic relevance framework described by Robertson and Zaragoza. For a query Q with terms q₁ … qₙ and a document D:

```text
score(D, Q) = Σ over query terms q of
              IDF(q) × f(q, D) × (k1 + 1)
                       ─────────────────────────────────────────
                       f(q, D) + k1 × (1 − b + b × |D| / avgdl)
```

where:

- **f(q, D)** is how many times term q appears in D (term frequency).
- **|D|** is the length of D in tokens, and **avgdl** is the average length across the corpus.
- **k1** controls how fast repeated occurrences stop adding score (saturation). Values from 1.2 to 2.0 are typical.
- **b** controls length normalisation, from 0 (none) to 1 (full). 0.75 is the usual default.
- **IDF(q)** rewards rare terms. A common form, used by Lucene, is `ln(1 + (N − n(q) + 0.5) / (n(q) + 0.5))`, where N is the number of documents and n(q) the number that contain q. The "1 +" keeps it positive; the classic form without it goes negative for terms in more than half the documents.

Lucene, the library underneath Elasticsearch and OpenSearch, uses BM25 with k1 = 1.2 and b = 0.75 by default.

### Three ideas inside the formula

1. **Rare terms matter more.** In a corpus of N = 1,000 articles, a term in 3 articles gets IDF = ln(1 + 997.5 / 3.5) ≈ 5.66. A term in 400 articles gets ln(1 + 600.5 / 400.5) ≈ 0.92. An error code is worth six times a common word.
2. **Repetition saturates.** With k1 = 1.2 and an average-length document, the term-frequency part is 1.0 for one occurrence, 1.375 for two, 1.571 for three, 1.774 for five and 1.964 for ten. It can never exceed k1 + 1 = 2.2. Saying "error" 50 times does not make a page 50 times more relevant.
3. **Long documents are discounted.** A term appearing once in a 200-token document counts for less than once in an 80-token document, because the long one had more chances to mention it in passing.

### A worked score

Query: "error E1043 timeout". Corpus: N = 1,000 articles, average length 100 tokens. Document frequencies: E1043 appears in 3, timeout in 50, error in 400. Use k1 = 1.2 and b = 0.75.

| Term | IDF | D1 (80 tokens) tf | D1 term score | D2 (200 tokens) tf | D2 term score |
|---|---|---|---|---|---|
| E1043 | 5.656 | 2 | 8.241 | 0 | 0 |
| timeout | 2.987 | 1 | 3.253 | 4 | 4.309 |
| error | 0.916 | 3 | 1.504 | 5 | 1.419 |
| **Total** | | | **12.997** | | **5.728** |

For D1, the length factor is 1 − 0.75 + 0.75 × 80/100 = 0.85, so k1 times that is 1.02. The E1043 part is 2 × 2.2 / (2 + 1.02) = 1.457, times IDF 5.656 gives 8.241. D2 mentions timeout four times and error five times, but it never mentions the code, and it is twice average length. D1 wins by more than 2×, almost entirely because of the rare term.

A compact implementation:

```python
import math
from collections import Counter

class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.2, b: float = 0.75):
        self.docs = [Counter(d) for d in docs]
        self.lens = [len(d) for d in docs]
        self.avgdl = sum(self.lens) / len(docs)
        self.k1, self.b, self.n = k1, b, len(docs)
        self.df = Counter(term for d in self.docs for term in d)

    def idf(self, term: str) -> float:
        n_t = self.df.get(term, 0)
        return math.log(1 + (self.n - n_t + 0.5) / (n_t + 0.5))

    def score(self, query: list[str], i: int) -> float:
        tf, dl, total = self.docs[i], self.lens[i], 0.0
        for term in query:
            f = tf.get(term, 0)
            norm = self.k1 * (1 - self.b + self.b * dl / self.avgdl)
            total += self.idf(term) * f * (self.k1 + 1) / (f + norm)
        return total

docs = [["export", "fails", "error", "e1043"], ["export", "to", "csv"],
        ["login", "error", "after", "reset"]]
bm = BM25(docs)
print([round(bm.score(["error", "e1043"], i), 3) for i in range(3)])
# [1.399, 0.0, 0.453]
```

This scores every document for clarity. A real engine only touches documents in the query terms' posting lists.

### Tokenization decides what matches

BM25 matches tokens, so the **analyzer** that turns text into tokens matters as much as the formula. Lowercasing, stemming ("exports" to "export") and stop-word removal help prose. They can hurt identifiers: a tokenizer that splits "E1043" into "e" and "1043", or "user_id" into two words, weakens exact matching. For codes, SKUs and function names, index them in a separate field with a simple, exact analyzer.

### When keyword search beats vectors

- Exact identifiers: error codes, SKUs, ticket numbers, function names, legal clause numbers.
- Rare names and jargon the embedding model never saw.
- Queries where the user quotes a phrase they saw.
- Domains far from the embedding model's training data. The BEIR benchmark found BM25 a strong zero-shot baseline across many domains.

Vectors win on paraphrase, synonyms, questions phrased differently from the answer, and cross-language search with a multilingual model. Hybrid search gets both.

## Merging results: reciprocal rank fusion

You now have two ranked lists. How do you merge them?

### Why you cannot just add scores

BM25 scores are unbounded and depend on the query: 13.0 for one query, 4.2 for another. Cosine scores sit in a narrow band such as 0.6 to 0.9. Adding them lets BM25 dominate whenever it is large. Normalising each list to 0–1 (min-max) helps but is fragile: one outlier stretches the scale, and a query with no real matches still produces a "1.0".

### The RRF formula

**Reciprocal rank fusion** (RRF), from Cormack, Clarke and Büttcher (SIGIR 2009), ignores scores and uses only ranks:

```text
RRF(d) = Σ over result lists r of  1 / (k + rank_r(d))
```

A document missing from a list contributes nothing from that list. The constant k damps the effect of top ranks; the paper used k = 60, and that value remains the common default. In their experiments, RRF beat each individual system and other fusion methods such as Condorcet fusion, despite having no training.

With k = 60, rank 1 is worth 1/61 ≈ 0.01639, rank 2 is 1/62 ≈ 0.01613, rank 5 is 1/65 ≈ 0.01538. The differences between neighbouring ranks are small. What matters most is *appearing in more than one list*.

### A worked merge

Vector search returns d3, d1, d5, d2, d7. BM25 returns d1, d4, d3, d6, d2.

```anim
{
  "type": "table",
  "title": "Reciprocal rank fusion with k = 60",
  "columns": ["doc", "vector rank", "BM25 rank", "RRF score"],
  "frames": [
    { "rows": [["d3", "1", "-", "-"], ["d1", "2", "-", "-"], ["d5", "3", "-", "-"], ["d2", "4", "-", "-"], ["d7", "5", "-", "-"], ["d4", "-", "-", "-"], ["d6", "-", "-", "-"]], "caption": "Start with the vector ranks. d3 is first." },
    { "rows": [["d3", "1", "3", "-"], ["d1", "2", "1", "-"], ["d5", "3", "-", "-"], ["d2", "4", "5", "-"], ["d7", "5", "-", "-"], ["d4", "-", "2", "-"], ["d6", "-", "4", "-"]], "highlight": [[1, 2], [5, 2]], "caption": "Add the BM25 ranks. d1 is first there; d4 and d6 appear only in BM25." },
    { "rows": [["d3", "1", "3", "0.0323"], ["d1", "2", "1", "0.0325"], ["d5", "3", "-", "0.0159"], ["d2", "4", "5", "0.0310"], ["d7", "5", "-", "0.0154"], ["d4", "-", "2", "0.0161"], ["d6", "-", "4", "0.0156"]], "highlight": [[0, 3], [1, 3], [3, 3]], "caption": "Score each doc: 1/(60 + rank), summed over the lists it appears in." },
    { "rows": [["d1", "2", "1", "0.0325"], ["d3", "1", "3", "0.0323"], ["d2", "4", "5", "0.0310"], ["d4", "-", "2", "0.0161"], ["d5", "3", "-", "0.0159"], ["d6", "-", "4", "0.0156"], ["d7", "5", "-", "0.0154"]], "highlightRows": [0, 1, 2], "caption": "Sort by RRF. The three docs found by both methods take the top three places." }
  ]
}
```

Notice d2. It was only fourth and fifth in the two lists, yet it beats d4, which was second in BM25. Agreement between methods outweighs a high rank in one. That is usually what you want, and it is also RRF's weakness: a document that only one method can find, such as the E1043 article, will sit below the documents both methods agree on. If one retriever is much stronger for your traffic, give its list a weight greater than 1.

```python
def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fuse ranked lists of doc ids with reciprocal rank fusion."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

print(rrf([["d3", "d1", "d5", "d2", "d7"], ["d1", "d4", "d3", "d6", "d2"]])[:3])
# [('d1', 0.0325...), ('d3', 0.0322...), ('d2', 0.0310...)]
```

## Reranking with a cross-encoder

Fusion gives you a good candidate set in a rough order. The model only reads the top few, so the order matters. A **reranker** re-scores each candidate with a more accurate, more expensive model.

### Bi-encoder versus cross-encoder

A bi-encoder (lesson 11) encodes the query and the document separately and compares vectors. A **cross-encoder** feeds the query and one document *together* into a transformer and outputs one relevance score. Because every layer can compare query words with document words, it catches things a single vector misses: negation, which entity a number belongs to, whether the passage actually answers the question.

```mermaid
flowchart TD
    subgraph BI["Bi-encoder: precompute documents"]
        Q1["Query"] --> E1["Encoder"]
        D1["Document"] --> E2["Encoder"]
        E1 --> S1["Cosine"]
        E2 --> S1
    end
    subgraph CR["Cross-encoder: one pass per pair"]
        P["Query + Document"] --> E3["Encoder"]
        E3 --> S2["Relevance score"]
    end
```

Notice the cost difference. Bi-encoder document vectors are computed once at ingestion. A cross-encoder has nothing to precompute: every query needs one full model pass per candidate. That is why it reranks 20 to 100 candidates, never millions. Sentence-BERT's authors describe exactly this trade-off, and Nogueira and Cho (2019) showed large gains from reranking retrieved passages with a BERT cross-encoder.

You can also use a language model as a reranker, by asking it to score or order the candidates. It is usually more flexible and more expensive than a dedicated cross-encoder.

### Budget the latency

The reranker's cost grows with the number of candidates and their length. With 50 candidates of 300 tokens and a 20-token query, it processes 50 × 320 = 16,000 tokens per query. Many cross-encoders also have an input limit of a few hundred tokens per pair, so long chunks are truncated; check the model card.

```anim
{
  "type": "bars",
  "title": "Retrieval latency budget per query (illustrative)",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }], "caption": "Without reranking: about 36 ms, with both searches in parallel." },
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }, { "label": "Rerank 50", "value": 120 }], "highlight": ["Rerank 50"], "caption": "Reranking 50 candidates dominates the budget at 120 ms." },
    { "bars": [{ "label": "Embed query", "value": 20 }, { "label": "BM25 ‖ vector", "value": 15 }, { "label": "RRF", "value": 1 }, { "label": "Rerank 20", "value": 50 }], "highlight": ["Rerank 20"], "caption": "Reranking 20 candidates cuts it to 50 ms if recall at 20 holds up." }
  ]
}
```

Notice that the reranker is the stage to tune first, and the dial is the candidate count. Measure recall at 20, 50 and 100 after fusion. If recall at 20 is almost as high as at 50, rerank 20.

Ways to keep reranking inside budget:

- Rerank fewer candidates, chosen by the recall curve.
- Truncate long candidates to the part most likely to matter, such as the first few hundred tokens.
- Batch all pairs into one call on a GPU.
- Cache reranker scores for frequent queries.
- Skip reranking when the top fused result is far ahead of the rest.

## Worked example

You are adding hybrid search to the help centre: 20,000 chunks, 200 labelled queries, a retrieval budget of 150 ms at p95, and the model receives the top 5 chunks. All recall and latency numbers are illustrative.

**Step 1: baselines.** On the 200 queries, vector search alone has recall@5 of 0.62 and recall@50 of 0.88. BM25 alone has recall@5 of 0.55 and recall@50 of 0.83. You look at the misses: 31 vector misses involve codes or product names; 26 BM25 misses are paraphrases.

**Step 2: fuse.** You take the top 50 from each and merge with RRF, k = 60. Recall@50 of the fused list is 0.95: 190 of 200 queries have the right chunk somewhere in the 50. Recall@5 is 0.70, better than either alone but still weak at the top.

**Step 3: rerank.** A cross-encoder reranks the fused top 50. Recall@5 rises to 0.84: 168 of 200 queries now have the answer in what the model sees. The reranker adds 120 ms at p95, for a total of about 156 ms. That is over budget.

**Step 4: tune the candidate count.** Fused recall@20 is 0.92, only 0.03 below recall@50. Reranking 20 candidates costs 50 ms and gives recall@5 of 0.82. Total p95 about 86 ms. You lose 0.02 of recall@5 and save 70 ms. You choose 20.

**Step 5: fix the identifier field.** Ten of the remaining misses are queries with error codes that the standard analyzer split into pieces. You add a separate keyword field with an exact analyzer for codes and include it in BM25. Recall@5 rises to 0.86.

**Step 6: record the decision.** You write down the pipeline: BM25 (two fields) and vector top 50 each, RRF with k = 60, rerank top 20, pass top 5. You add the 200-query eval to CI so every change to analyzers, embedding model, fusion or reranker reports recall@5 and p95 latency.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| BM25 only | Exact terms, cheap, explainable | Misses paraphrase | Code, logs, product catalogs, legal text |
| Vectors only | Paraphrase, synonyms, multilingual | Misses identifiers and rare terms | Natural-language questions over prose |
| Hybrid with RRF | Catches both failure types, no tuning of score scales | Two indexes to run and sync | Mixed traffic, which is most real traffic |
| Weighted score fusion | Can favour the stronger retriever | Needs normalisation and tuning per corpus | You have labelled data to tune weights |
| Cross-encoder rerank | Much better top-k precision | Latency and compute per candidate | The model sees only a few chunks |
| LLM reranker | Flexible criteria, reasoning | Highest cost and latency | Low traffic, high value per query |

Failure modes to plan for:

- **Analyzer mismatch.** The analyzer splits or stems identifiers, so BM25 misses the exact codes it should catch. Use an exact field for codes.
- **Reranker truncation.** Long chunks are cut at the reranker's input limit, so the relevant sentence is never seen. Rerank shorter chunks or the most relevant window.
- **Candidate starvation.** The reranker can only reorder what retrieval found. If recall@50 is low, a better reranker will not help.
- **Latency creep.** Candidate counts grow "just to be safe" and the reranker eats the budget. Choose the count from a recall curve.
- **Two indexes out of sync.** A document updated in the vector index but not in the keyword index produces contradictory results. Drive both from one ingestion pipeline.

## Common mistakes

- **Adding raw BM25 and cosine scores:** their scales differ, so one dominates. Use RRF or normalise carefully.
- **Expecting the reranker to fix poor retrieval:** it only reorders candidates. Measure recall at the candidate depth first.
- **Reranking hundreds of candidates:** latency grows linearly with no recall gain past the knee. Rerank the smallest count that keeps recall.
- **Using one analyzer for prose and identifiers:** stemming and splitting break codes. Index identifiers in a separate exact field.
- **Tuning on intuition:** hybrid changes feel better in demos and may not be. Compare recall@k and latency on a labelled set.
- **Forgetting that BM25 needs corpus statistics:** IDF and average length come from the whole index, so scores shift as the corpus changes. Do not hard-code BM25 score thresholds.

## In an interview

This comes up as "our RAG system misses obvious answers" or "users search by product code and get the wrong page". A strong answer explains that dense and sparse retrieval fail on different queries, describes BM25 (IDF, saturation with k1, length normalisation with b), fuses with RRF because score scales differ, and adds a cross-encoder reranker on a short candidate list. It closes with measurement: recall@50 for the retrievers, recall@5 or MRR after reranking, and a latency budget per stage.

Likely follow-ups:

- **"Why k = 60 in RRF?"** It is the value Cormack et al. used and it works well without tuning. It flattens the gap between top ranks, so agreement across lists matters more than one list's top spot.
- **"How many candidates would you rerank?"** Plot recall at depth 10, 20, 50 and 100 after fusion, and pick the smallest depth near the plateau that fits the latency budget.
- **"Can you skip the reranker?"** Yes, if the model can take more chunks and the generation step handles some noise, or if recall@5 is already high. Measure both options.

## Practice

1. With k1 = 1.2 and b = 0.75, compute the term-frequency part of BM25, f × (k1 + 1) / (f + k1 × (1 − b + b × |D| / avgdl)), for f = 2 in a document that is exactly average length, and in a document twice average length.

> [!TIP]
> **Answer:** Average length: the length factor is 1, so 2 × 2.2 / (2 + 1.2) = 4.4 / 3.2 = 1.375. Twice average: the factor is 0.25 + 1.5 = 1.75, so k1 × 1.75 = 2.1 and the result is 4.4 / 4.1 ≈ 1.073. The longer document gets about 22% less credit for the same two occurrences.

2. Three lists rank documents as follows: list A: x, y, z. List B: y, z, x. List C: w, y, z. Using RRF with k = 60, which document ranks first?

> [!TIP]
> **Answer:** y wins. y = 1/62 + 1/61 + 1/62 ≈ 0.04865. z = 1/63 + 1/62 + 1/63 ≈ 0.04788. x = 1/61 + 1/63 ≈ 0.03227. w = 1/61 ≈ 0.01639. w is first in list C but appears in only one list, so it ranks last.

3. After fusion, recall@10 is 0.80, recall@30 is 0.91 and recall@100 is 0.93. Reranking costs about 2.5 ms per candidate. How many candidates would you rerank, and why?

> [!TIP]
> **Answer:** About 30. Going from 30 to 100 gains only 0.02 recall for 175 ms more reranking (70 × 2.5 ms), while going from 10 to 30 gains 0.11 for 50 ms. The knee of the curve is near 30.

## Recap

- Keyword and vector search fail on different queries; hybrid search catches both kinds.
- BM25 sums, over query terms, IDF times a saturating, length-normalised term frequency; k1 = 1.2 and b = 0.75 are common defaults.
- Rare terms carry most of the BM25 score, which is why it wins on codes and names.
- Do not add raw scores from different retrievers. RRF sums 1/(k + rank), usually with k = 60.
- RRF rewards agreement between lists; weight a list if one retriever is clearly stronger.
- A cross-encoder reads query and document together, so it is more accurate and must be limited to a short candidate list.
- Pick the rerank depth from a recall curve and a latency budget, and keep both measured in CI.

## Further reading

- [The Probabilistic Relevance Framework: BM25 and Beyond (Robertson and Zaragoza)](https://doi.org/10.1561/1500000019): the theory and variants of BM25 from its authors.
- [Reciprocal Rank Fusion (Cormack, Clarke and Büttcher)](https://doi.org/10.1145/1571941.1572114): the short paper that introduced RRF and k = 60.
- [Passage Re-ranking with BERT (Nogueira and Cho)](https://arxiv.org/abs/1901.04085): an early, clear demonstration of cross-encoder reranking.
- [Sentence-BERT (Reimers and Gurevych)](https://arxiv.org/abs/1908.10084): the bi-encoder versus cross-encoder cost trade-off.
- [BEIR (Thakur et al.)](https://arxiv.org/abs/2104.08663): BM25, dense retrievers and rerankers compared across many domains.
