---
title: "Hybrid search with BM25 and RRF"
slug: "07-hybrid-search-rrf"
number: 7
afterLesson: "14-hybrid-search-and-reranking"
summary: "Implement BM25, fuse it with vector results using reciprocal rank fusion and measure recall@k."
estimatedMinutes: 30
status: "review"
---

## Goal

Keyword search and vector search fail on different queries. Keyword search misses a question that uses different words from the answer. Vector search misses an exact error code or product SKU it has no meaning for. Hybrid search runs both and merges the rankings. In this lab you will:

- implement **BM25**, the standard keyword ranking function;
- compare it with a simulated dense (embedding) retriever on keyword, paraphrase and mixed queries;
- merge the two rankings with **reciprocal rank fusion** (RRF) and with a naive score sum;
- measure **recall@k** and **MRR** per query type;
- see how BM25's length normalisation and RRF's constant change the results.

This lab goes with [Hybrid search and reranking](../../lessons/14-hybrid-search-and-reranking/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/07-hybrid-search-rrf
python3 hybrid.py --help
```

**The data.** 30 short help-centre articles for a made-up shop, and 16 labelled queries of three types:

| Type | Example | What it tests |
|---|---|---|
| keyword | `E-4012`, `KX-220 pairing` | exact identifiers |
| paraphrase | `how do I get my money back` | different words, same meaning |
| mixed | `card declined at checkout` | both |

**BM25** scores a document by summing, over query words it contains, `idf x tf x (k1 + 1) / (tf + k1 x (1 - b + b x doclen / avglen))`. Rare words (high idf) count more. Repeating a word helps less each time (`k1`). Long documents are penalised (`b`).

**The dense retriever is simulated.** There is no embedding model. A hand-written table maps words to about 25 concepts (`money` and `refund` both map to a money concept, `broken` and `damaged` both map to damage). Documents and queries become concept vectors compared by cosine. Like a real embedding, it matches meaning across different words, and it has nothing to say about a token like `E-4012`. Unlike a real embedding, its table was written with these queries in view, so its paraphrase scores are flattering.

**Fusion:**

- **RRF:** `score(d) = sum over retrievers of 1 / (k + rank of d)`, with `k = 60` by default. It uses only ranks, so the two score scales never meet.
- **sum:** BM25 score plus cosine score. Included as the naive baseline.

```mermaid
flowchart LR
    Q["Query"] --> B["BM25 ranking"]
    Q --> D["Dense ranking"]
    B --> F["RRF: sum of 1 / (60 + rank)"]
    D --> F
    F --> T["Fused top k"]
```

**Metrics:** recall@3 is the share of a query's relevant articles that appear in the top 3. MRR is the mean of `1 / rank` of the first relevant article (1.0 if it is always first).

## Steps

1. **Compare the four methods.**

   ```bash
   python3 hybrid.py
   ```

   ```text
   30 docs, 16 queries, recall@3, BM25 k1=1.2 b=0.75, RRF k=60 weights=1,1

    # type        bm25 dense   sum   rrf  query
   ----------------------------------------------------------------------
    1 keyword     1.00  0.00  1.00  1.00  E-4012
    2 keyword     1.00  1.00  1.00  1.00  KX-220 pairing
    3 keyword     1.00  0.00  1.00  1.00  E-5003
   ...
    7 paraphrase  0.00  1.00  1.00  1.00  how do I get my money back
   ...
   10 paraphrase  0.00  1.00  0.00  0.00  can I stop my purchase before it leaves
   ...
   14 mixed       0.50  1.00  0.50  0.50  refund after I return something
   ...

   method     keyword paraphrase      mixed     all    MRR
   -------------------------------------------------------
   bm25          1.00       0.14       0.83    0.59   0.59
   dense         0.67       1.00       1.00    0.88   0.78
   sum           1.00       0.86       0.83    0.91   0.85
   rrf           1.00       0.86       0.83    0.91   0.88

   cells are mean recall@3; MRR = mean of 1/rank of the first relevant doc
   ```

   (Per-query rows shortened.) BM25 is perfect on identifiers and nearly useless on paraphrases (0.14). The dense retriever is the opposite: it cannot find `E-4012` at all. RRF keeps BM25's keyword wins and most of the dense paraphrase wins, and has the best MRR. It is not perfect: on queries 10 and 14, BM25's wrong answers push the right article from dense down to rank 4.

2. **Look inside two queries.**

   ```bash
   python3 hybrid.py --show-query 1
   python3 hybrid.py --show-query 7
   ```

   ```text
   query 1: "E-4012"  (keyword; relevant: d04, d27)

   bm25   d27*(2.6)  d04*(2.3)
   dense  (nothing retrieved)
   sum    d27*  d04*
   rrf    d27*  d04*

   query 7: "how do I get my money back"  (paraphrase; relevant: d01)

   bm25   d20 (2.9)
   dense  d13 (0.50)  d01*(0.45)  d18 (0.38)  d14 (0.30)
   sum    d20   d13   d01*  d18   d14
   rrf    d13   d20   d01*  d18   d14
   ```

   For query 1, the dense retriever has no concept for `E-4012`, so it returns nothing and fusion falls back to BM25. For query 7, BM25 matches only the word `get` (in "get ten percent off" in the student discount article), which is noise. The dense retriever ranks the gift card article first, because "cash" and "money" share a concept. That is semantic drift: related, not relevant.

3. **Give fusion a little more room.**

   ```bash
   python3 hybrid.py --k 5
   ```

   ```text
   method     keyword paraphrase      mixed     all    MRR
   -------------------------------------------------------
   bm25          1.00       0.14       0.83    0.59   0.59
   dense         0.67       1.00       1.00    0.88   0.78
   sum           1.00       1.00       1.00    1.00   0.85
   rrf           1.00       1.00       1.00    1.00   0.88
   ```

   At recall@5 both fusion methods find every relevant article, and neither single retriever does. This is the usual role of hybrid retrieval: get the right documents into a candidate set of 20 to 100, then let a reranker or the model sort out the order.

## Break it

1. **Add raw scores instead of ranks.** Look again at query 7 in step 2. The `sum` row puts the student discount article first. Its BM25 score of 2.9 is larger than any cosine score can be (at most 1.0), so one noisy keyword match outweighs the best dense match. BM25 scores have no fixed range: they depend on the corpus, the query length and word rarity. Adding them to cosines lets the larger scale win. RRF avoids this by using ranks only. If you do want to combine scores, normalise each retriever's scores per query first, and test it.

2. **Turn off BM25 length normalisation.**

   ```bash
   python3 hybrid.py --b 0
   python3 hybrid.py --b 0 --show-query 16
   ```

   ```text
   16 mixed       0.50  1.00  1.00  1.00  card declined at checkout

   bm25          1.00       0.14       0.67    0.56   0.59

   bm25   d04*(6.5)  d05 (2.5)  d15 (2.5)  d27*(2.5)
   ```

   (Filtered to the changed lines.) With `b = 0`, a long article that mentions `checkout` once scores the same as a short one. Article d27 is short and entirely about the E-4012 error; it drops from rank 2 to rank 4, below two longer articles that only mention checkout in passing. Length normalisation is what lets a short, focused article beat a long one that mentions everything.

3. **Change the RRF constant.**

   ```bash
   python3 hybrid.py --rrf-k 1
   ```

   ```text
   10 paraphrase  0.00  1.00  0.00  1.00  can I stop my purchase before it leaves
   14 mixed       0.50  1.00  0.50  1.00  refund after I return something

   rrf           1.00       1.00       1.00    1.00   0.90
   ```

   (Filtered to the changed lines.) A small `k` makes rank 1 worth much more than rank 3 (1/2 vs 1/4), so each retriever's top answer gets through. Here that fixes both misses. Do not conclude that `k = 1` is better in general. With 16 queries you can tune almost any setting to look perfect. The value 60 comes from the original RRF paper and is a reasonable default. Tune it only on a larger eval set, and check the result on queries you did not tune on.

## Questions

1. Why does BM25 score 0.14 on paraphrase queries, and what would a real system add to help it?
2. Why can the dense retriever not find `E-4012`, even in principle?
3. RRF ignores the actual scores. What information does that throw away, and why is it usually a good trade?
4. In Break it 2, why does a short article benefit from `b = 0.75`?
5. Your hybrid top 5 now contains the right article, but often at rank 4 or 5. What would you add next?

## Solution notes

1. BM25 only scores words that appear in both the query and the document. "Money back" shares no words with "Refunds are issued to the original payment method". Systems help BM25 with stemming (so "refunds" matches "refund"), synonym lists, or query rewriting by a model. Hybrid search is the more general fix.
2. An embedding model maps text to a meaning-like vector. An error code has no meaning beyond its exact characters, and a real model may split it into fragments shared by many other codes, so `E-4012` and `E-4021` end up close together. Exact identifiers need exact matching.
3. It throws away how confident each retriever was. A BM25 score of 12 (a strong exact match) and a score of 0.3 (noise) both count only as "rank 1". It is a good trade because the two score scales are not comparable, and ranks mean the same thing for every query and corpus, with no calibration.
4. BM25 divides term frequency by a factor that grows with document length. A short document that contains the query word is more likely to be about that word. Without normalisation, longer documents win just by containing more words.
5. A reranker: a model (often a cross-encoder) that reads the query and each of the top 20 to 50 candidates together and scores relevance directly. It is too slow to run on the whole corpus but works well on a short list.

Further reading:

- [Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods](https://doi.org/10.1145/1571941.1572114): Cormack, Clarke and Büttcher (SIGIR 2009), the RRF paper.
- [The Probabilistic Relevance Framework: BM25 and Beyond](https://doi.org/10.1561/1500000019): Robertson and Zaragoza (2009), a full treatment of BM25.
- [Dense Passage Retrieval for Open-Domain Question Answering](https://arxiv.org/abs/2004.04906): Karpukhin et al. (2020), on learned dense retrievers.
