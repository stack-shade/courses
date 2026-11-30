---
title: "Embeddings and similarity"
slug: "11-embeddings-and-similarity"
number: 11
module: "retrieval"
summary: "What embedding vectors capture, how cosine similarity ranks them, and the queries where embedding search quietly fails."
objectives:
  - "Explain what an embedding represents and why queries and documents must share one model"
  - "Compute and interpret cosine similarity, dot product and Euclidean distance by hand"
  - "Spot queries where embedding search fails and pick a fallback"
prerequisites: ["02-tokens-and-context-windows"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Efficient Estimation of Word Representations in Vector Space (Mikolov et al., 2013)"
    url: "https://arxiv.org/abs/1301.3781"
  - title: "Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks (Reimers and Gurevych, 2019)"
    url: "https://arxiv.org/abs/1908.10084"
  - title: "Dense Passage Retrieval for Open-Domain Question Answering (Karpukhin et al., 2020)"
    url: "https://arxiv.org/abs/2004.04906"
  - title: "BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models (Thakur et al., 2021)"
    url: "https://arxiv.org/abs/2104.08663"
  - title: "MTEB: Massive Text Embedding Benchmark (Muennighoff et al., 2022)"
    url: "https://arxiv.org/abs/2210.07316"
---

## Why this matters

You run the help centre for a software product. It has 4,000 articles. A user types "I can't get into my account" into the search box. The article they need is titled "Reset your password". The two strings share no words at all, so a plain keyword search returns nothing useful, and the user opens a support ticket instead.

Multiply that by real traffic. Suppose 30,000 searches a day, and 15% of them use words that do not appear in the right article (an illustrative figure; measure your own). That is 4,500 searches a day where the answer exists and the search box hides it.

Now put a language model behind that search box. A model can only answer from what you put in its context window. If the retrieval step picks the wrong articles, the model writes a fluent, confident answer from the wrong material. Retrieval quality sets the ceiling for the whole application.

**Embeddings** are the standard tool for this gap. They turn text into lists of numbers so that texts with similar meaning get similar numbers, even when they share no words. This lesson explains what those numbers capture, how to compare them with **cosine similarity**, and where the approach breaks.

## Mental model

Think of a map. Every piece of text gets a point on it. Texts about passwords and logins cluster in one area. Texts about invoices and refunds cluster in another. To search, you place the query on the same map and take the nearest points.

```mermaid
flowchart LR
    D["Help articles"] --> E1["Embedding model"]
    E1 --> V[("Stored vectors")]
    Q["User query"] --> E2["Same embedding model"]
    E2 --> QV["Query vector"]
    QV --> S["Compare: cosine similarity"]
    V --> S
    S --> R["Top k nearest articles"]
```

Notice that the query and the documents go through the *same* model. The map only makes sense if both sides were drawn with the same projection. A vector from one model is meaningless next to vectors from another, even when the two models output the same number of dimensions.

The real map is not two-dimensional. A typical text embedding has a few hundred to a few thousand dimensions. You cannot picture that, but the arithmetic is the same as in two or three dimensions, and the intuition of "nearby means related" carries over.

## What an embedding is

An **embedding** is a fixed-length list of numbers (a **vector**) that a model produces for a piece of input. For text, the input is a word, a sentence, a paragraph or a whole chunk of a document. The output length does not depend on the input length: a three-word query and a 400-word paragraph both become, say, 1,024 numbers.

### How the numbers get their meaning

No one designs what dimension 17 means. The model learns the numbers during training, and training pushes related texts together.

The early, famous version is word2vec (Mikolov et al., 2013). It learned one vector per word by predicting words from their neighbours. Words used in similar contexts ended up with similar vectors. That paper popularised the observation that vector arithmetic can capture some relations, as in "king minus man plus woman lands near queen".

Modern text embedding models embed whole passages, not single words. They are usually transformer encoders trained with a **contrastive** objective. The training data is pairs that should match: a question and the passage that answers it, a title and its article, two paraphrases. For each pair the model is rewarded when the matching pair scores higher than many non-matching pairs in the same batch. Sentence-BERT (Reimers and Gurevych, 2019) and Dense Passage Retrieval (Karpukhin et al., 2020) are two well-known examples of this recipe.

```mermaid
flowchart LR
    Q["Question"] --> EQ["Encoder"]
    P["Matching passage"] --> EP["Encoder"]
    N["Other passages in batch"] --> EN["Encoder"]
    EQ --> L["Loss: pull match closer, push others away"]
    EP --> L
    EN --> L
    L --> U["Update encoder weights"]
```

Notice that the loss never says what any dimension means. It only says which pairs should be close. The meaning of the space comes entirely from the choice of pairs.

So an embedding captures whatever the training pairs taught the model to treat as "the same". If the training data paired questions with answers, the model learns that "How do I reset my password?" should sit near "Click Forgot password on the sign-in page". That is what makes it useful for search.

### Bi-encoders

The setup in this lesson is called a **bi-encoder**: the query and each document are encoded separately, and you compare the two vectors afterwards. The big advantage is that document vectors can be computed once, at ingestion time, and stored. At query time you embed only the query, which is one short model call.

The cost is that the model never sees the query and the document together. It has to compress each document into one vector without knowing what will be asked. Lesson 14 introduces cross-encoders, which read both together and score more accurately, at a much higher cost per pair.

### Asymmetric search and instructions

Queries and documents look different. A query is short and often a question. A document is long and declarative. Some embedding models are trained for this **asymmetric** case and expect a prefix or an instruction on one side, for example a marker that says "this is a query" versus "this is a passage". The exact format is model-specific, so read the model card. Getting it wrong does not raise an error. It just lowers retrieval quality, which you will only see if you measure.

## Cosine similarity and friends

To find the nearest documents you need a way to score how close two vectors are. Three scores are common. They are closely related, and once your vectors are normalised they give the same ranking.

### The arithmetic

Take a query vector and three document vectors in four dimensions. Real vectors are longer, but the steps are identical.

```text
q = [2, 1, 0, 2]
A = [1, 1, 0, 1]
B = [0, 2, 2, 1]
C = [4, 2, 0, 4]
```

The **dot product** multiplies matching positions and adds them up:

- q · A = 2×1 + 1×1 + 0×0 + 2×1 = 5
- q · B = 2×0 + 1×2 + 0×2 + 2×1 = 4
- q · C = 2×4 + 1×2 + 0×0 + 2×4 = 18

The **length** (or norm) of a vector is the square root of its dot product with itself:

- |q| = √(4 + 1 + 0 + 4) = √9 = 3
- |A| = √(1 + 1 + 0 + 1) = √3 ≈ 1.732
- |B| = √(0 + 4 + 4 + 1) = √9 = 3
- |C| = √(16 + 4 + 0 + 16) = √36 = 6

**Cosine similarity** divides the dot product by both lengths:

```text
cos(q, v) = (q · v) / (|q| × |v|)
```

- cos(q, A) = 5 / (3 × 1.732) ≈ 0.962
- cos(q, B) = 4 / (3 × 3) ≈ 0.444
- cos(q, C) = 18 / (3 × 6) = 1.000

The result is the cosine of the angle between the two vectors. It runs from −1 (opposite directions) through 0 (unrelated, at right angles) to 1 (same direction).

Look at C. It is exactly 2 × q, so it points the same way and gets a perfect 1.0. Its length does not matter to cosine. That is the point of cosine: it compares direction, which carries the meaning, and ignores magnitude.

```anim
{
  "type": "array",
  "title": "Dot product of q and A, one position at a time",
  "frames": [
    { "values": ["2×1", "1×1", "0×0", "2×1", "sum: 0"], "pointers": { "i": 0 }, "highlight": [0], "caption": "Start at position 0: 2 times 1 is 2." },
    { "values": ["2", "1×1", "0×0", "2×1", "sum: 2"], "pointers": { "i": 1 }, "highlight": [1], "done": [0], "caption": "Position 1 adds 1 times 1. The running sum is 2." },
    { "values": ["2", "1", "0×0", "2×1", "sum: 3"], "pointers": { "i": 2 }, "highlight": [2], "done": [0, 1], "caption": "Position 2 adds 0, because the query has no weight there." },
    { "values": ["2", "1", "0", "2×1", "sum: 3"], "pointers": { "i": 3 }, "highlight": [3], "done": [0, 1, 2], "caption": "Position 3 adds 2 times 1." },
    { "values": ["2", "1", "0", "2", "sum: 5"], "done": [0, 1, 2, 3, 4], "caption": "The dot product is 5. Divide by 3 × 1.732 to get cosine 0.962." }
  ]
}
```

Notice that a dimension where either vector is zero contributes nothing. Similarity comes only from dimensions where both vectors carry weight.

### Dot product, cosine and Euclidean distance

If you **normalise** every vector to length 1 (divide each number by the vector's length), the denominators in the cosine formula become 1 × 1. Then cosine similarity *is* the dot product. Many embedding APIs return unit-length vectors already, and many vector databases ask you to pick "cosine", "dot product" or "Euclidean" as the metric.

For unit vectors, the squared Euclidean distance has a direct link to cosine:

```text
|a − b|² = |a|² + |b|² − 2(a · b) = 2 − 2·cos(a, b)
```

So for normalised vectors, ranking by highest cosine, highest dot product or lowest Euclidean distance gives the same order. A cosine of 0.96 corresponds to a squared distance of 2 − 1.92 = 0.08.

The three only disagree when vectors are *not* normalised. Then the raw dot product rewards long vectors. In the example, if B were doubled to [0, 4, 4, 2], its dot product with q would rise to 8, beating A's 5, even though its direction (cosine 0.444) is a poor match.

| Score | Formula | Range | Uses length? | Same ranking as cosine? |
|---|---|---|---|---|
| Cosine similarity | (a · b) / (\|a\| \|b\|) | −1 to 1 | No | Yes |
| Dot product | Σ aᵢbᵢ | Any real number | Yes | Only for unit vectors |
| Euclidean distance | √Σ(aᵢ − bᵢ)² | 0 and up, lower is closer | Yes | Only for unit vectors |

> [!TIP]
> Normalise once at ingestion time and store unit vectors. Then use the dot product, which is the cheapest of the three, and you get cosine ranking for free.

### What a score means, and what it does not

A cosine score is only meaningful *relative to other scores from the same model*. One model may place almost every pair of English sentences between 0.6 and 0.9. Another spreads them from 0.0 to 0.8. A fixed threshold such as "ignore anything under 0.75" that works for one model can drop every result with another.

Treat raw scores as a ranking signal, not a probability. If you need a threshold (for example to say "I found nothing relevant"), set it from labelled data: embed 100 to 200 real queries, mark which results were relevant, and pick the cut-off that separates them.

### Exact search in code

Here is exact search over a small in-memory index, with only the standard library. It normalises once, then scores by dot product.

```python
import heapq
import math

def normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]

def top_k(query: list[float], index: dict[str, list[float]], k: int = 3):
    """Exact search: score every stored unit vector against the query."""
    q = normalize(query)
    scored = ((sum(a * b for a, b in zip(q, v)), doc_id) for doc_id, v in index.items())
    return heapq.nlargest(k, scored)

index = {name: normalize(v) for name, v in {
    "A": [1, 1, 0, 1], "B": [0, 2, 2, 1], "C": [4, 2, 0, 4], "D": [0, 0, 3, 4],
}.items()}
for score, doc_id in top_k([2, 1, 0, 2], index, k=2):
    print(doc_id, round(score, 3))   # C 1.0, then A 0.962
```

This scores every vector, so its cost grows linearly with the number of documents. That is fine for thousands of vectors and too slow for tens of millions. Lesson 13 covers the indexes that fix this.

## Where embeddings fail

Embedding search is good at paraphrase and topic. It is weak at several kinds of query that real users type every day. Knowing these in advance tells you when to add keyword search, filters or a reranker.

```mermaid
flowchart TD
    Q["Query arrives"] --> T{"Exact token matters?"}
    T -->|"Error code, SKU, name"| K["Keyword search or filter"]
    T -->|"No"| N{"Negation or number?"}
    N -->|"Yes"| R["Retrieve wide, then rerank"]
    N -->|"No"| D{"In the model's domain?"}
    D -->|"No"| E["Evaluate first, consider hybrid"]
    D -->|"Yes"| V["Vector search is a good default"]
```

Notice that most branches still retrieve something. The question is which tool ranks it, and whether you add a second signal.

### Exact identifiers and rare tokens

A query like "error E1043" or "part 7741-B" depends on one exact string. An embedding model splits that string into sub-word tokens and blends them into a vector dominated by the surrounding words. "Error E1043" and "error E1044" can land almost on top of each other. Keyword search (BM25, lesson 14) or a metadata filter handles these far better.

### Negation and small words that flip meaning

"Laptops that are not waterproof" and "waterproof laptops" share almost every token and topic. Many embedding models place them very close together. The same goes for "before" versus "after" or "with" versus "without". If those words decide relevance, retrieve a wider set and let a reranker or the language model read the text.

### Numbers and ranges

"Flights under 300 dollars" does not make a vector that is closer to documents with lower prices. Embeddings do not do arithmetic. Pull numbers and dates out into structured metadata at ingestion time and filter on them.

### Domain shift

A model trained mostly on web text may not know that two terms in your field are synonyms, or may think two different internal product names are the same thing. The BEIR benchmark (Thakur et al., 2021) tested retrievers on domains they were not trained on and found that the classic keyword method BM25 was a strong baseline that several dense retrievers failed to beat zero-shot. Public leaderboards such as MTEB help you shortlist models, but your own labelled queries decide.

### Mixing models or versions

Vectors from two different embedding models live in unrelated spaces. If you upgrade the model, you must re-embed every stored document. A half-migrated index returns quietly wrong results, not errors. Store the model name and version next to every vector.

### Length and dilution

One vector has to summarise its whole input. Embed a 30-page manual as one vector and it becomes a vague average of everything in it, close to nothing in particular. This is why documents are split into chunks first, which is the topic of lesson 12.

## Worked example

You are building search for the help centre from the opening. Assume (all illustrative):

- 4,000 articles, split into 20,000 chunks of about 300 tokens each.
- An embedding model that outputs 1,024-dimensional float32 vectors, already normalised.
- Hypothetical embedding price: $0.05 per million input tokens.

**Step 1: ingestion cost.** 20,000 chunks × 300 tokens = 6,000,000 tokens. At the hypothetical $0.05 per million, the one-off embedding cost is 6 × $0.05 = $0.30. Re-embedding after a model upgrade costs the same again.

**Step 2: storage.** Each vector is 1,024 numbers × 4 bytes = 4,096 bytes, or 4 KiB. 20,000 vectors × 4,096 bytes = 81,920,000 bytes, about 82 MB. That fits in memory on a small server, so exact search is fine here.

**Step 3: query cost.** Exact search does 20,000 dot products of 1,024 dimensions each: 20,480,000 multiply-adds per query. Vectorised code on one CPU core handles that in milliseconds. Embedding the query itself, a network call to the model, is likely the slower part.

**Step 4: check a real query.** The query "I can't get into my account" is embedded. The top three results by cosine come back with scores 0.83, 0.81 and 0.64 (illustrative). The first two are "Reset your password" and "Two-factor codes not arriving". The third is "Close your account". Both of the first two are plausible. The third is a topic neighbour ("account") but the wrong intent, and its score is clearly lower.

**Step 5: check a failure.** The query "error E1043 on export" returns articles about export problems in general, all scoring 0.70 to 0.74. The one article that mentions E1043 is fifth. The exact code barely moved the vector. This is the identifier failure from the previous section. The fix is a keyword index next to the vector index, merged as in lesson 14.

```anim
{
  "type": "bars",
  "title": "Cosine scores for two queries (illustrative)",
  "unit": "cosine",
  "max": 1,
  "frames": [
    { "bars": [{ "label": "Reset password", "value": 0.83 }, { "label": "2FA codes", "value": 0.81 }, { "label": "Close account", "value": 0.64 }], "highlight": ["Reset password"], "caption": "Login query: the right article wins by a clear margin." },
    { "bars": [{ "label": "Export slow", "value": 0.74 }, { "label": "Export formats", "value": 0.73 }, { "label": "Export limits", "value": 0.72 }, { "label": "Export to CSV", "value": 0.71 }, { "label": "E1043 article", "value": 0.70 }], "highlight": ["E1043 article"], "caption": "Error-code query: scores bunch together and the exact match ranks fifth." }
  ]
}
```

Notice the shape, not the exact values. When the right answer depends on meaning, there is a gap at the top. When it depends on one rare token, the scores bunch together and the ranking is close to arbitrary.

**Step 6: set a "no result" threshold.** You label 150 real queries. Relevant top results score from 0.62 to 0.88. Irrelevant ones score from 0.35 to 0.66. The ranges overlap, so no threshold is perfect. A cut-off at 0.60 keeps nearly every relevant result and drops about half the junk. You document that the threshold is tied to this model and must be re-derived on any model change.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Keyword search only | Exact matches, no model, easy to explain | Misses paraphrase and synonyms | Users search by codes, names and exact phrases |
| Embedding search only | Finds paraphrases and related topics | Weak on identifiers, negation, numbers | Natural-language questions over prose |
| Embeddings plus metadata filters | Exact constraints on dates, product, language | Must extract metadata at ingestion | Queries mix meaning with hard constraints |
| Larger embedding dimension | Often better quality | More memory and slower search per vector | Quality gains show up on your own eval set |
| Domain-tuned embedding model | Better fit to your vocabulary | Training data, upkeep, re-embedding | Off-the-shelf models fail your eval set |

Failure modes to watch:

- **Silent model mismatch.** Query and documents embedded by different models or versions. Results look plausible and are wrong. Fix: store the model id with each vector and refuse mixed queries.
- **Threshold drift.** A score threshold tuned on one model drops or floods results after a model change. Fix: re-derive thresholds from labelled queries.
- **Topic neighbour, wrong intent.** "Close your account" returned for a login problem. Fix: a reranker or the generator reads the text and decides.
- **Unmeasured quality.** Search "seems fine" in a demo and fails on real queries with codes and negations. Fix: a labelled query set from day one.

## Common mistakes

- **Comparing vectors from two different models:** the spaces are unrelated, so the scores are noise. Re-embed everything when you change models, and tag vectors with the model id.
- **Using raw dot product on unnormalised vectors:** long vectors win regardless of direction. Normalise at ingestion, or use cosine.
- **Treating a cosine score as a probability:** 0.8 does not mean "80% relevant", and the scale differs between models. Calibrate thresholds on labelled queries.
- **Embedding whole long documents:** the vector becomes a blurry average. Chunk first.
- **Expecting embeddings to match exact codes or numbers:** they blur identifiers and cannot compare quantities. Add keyword search and structured filters.
- **Skipping the model's query or passage prefix:** quality drops without any error. Follow the model card exactly and check with an eval set.

## In an interview

Embeddings come up in any RAG or search design question, often as "how would you find relevant documents for this question?" A strong answer explains that a bi-encoder maps queries and documents into one vector space, that you normalise and rank by cosine or dot product, that document vectors are computed once at ingestion, and that pure vector search is weak on exact identifiers, negation and numbers, so you pair it with keyword search and metadata filters and measure on labelled queries.

Likely follow-ups:

- **"Cosine or dot product?"** Identical ranking for unit vectors. Normalise once, then use the dot product because it is cheaper.
- **"What happens when you upgrade the embedding model?"** Every stored vector must be re-embedded with the new model. Run both indexes side by side, evaluate, then switch.
- **"Why did a search for an error code return the wrong page?"** Embeddings blur rare tokens. Add BM25 or an exact-match filter and fuse the results.

## Practice

1. Compute the cosine similarity of q = [1, 2, 2] and v = [2, 0, 1]. Then normalise both vectors and confirm that their dot product gives the same number.

> [!TIP]
> **Answer:** q · v = 2 + 0 + 2 = 4. |q| = √9 = 3 and |v| = √5 ≈ 2.236. Cosine = 4 / (3 × 2.236) ≈ 0.596. Normalised, q = [0.333, 0.667, 0.667] and v = [0.894, 0, 0.447]. Their dot product is 0.298 + 0 + 0.298 ≈ 0.596, the same.

2. You store 2 million chunks as 768-dimensional float32 vectors. How much memory do the raw vectors take? How many multiply-adds does one exact search need?

> [!TIP]
> **Answer:** 768 × 4 bytes = 3,072 bytes per vector, so 2,000,000 × 3,072 = 6,144,000,000 bytes, about 6.1 GB. One exact search does 2,000,000 × 768 = 1,536,000,000 multiply-adds.

3. A user searches "routers that do not support mesh". Explain why vector search might return mesh routers first, and give two fixes.

> [!TIP]
> **Answer:** The query shares almost every token and the topic with "routers that support mesh", and the single word "not" barely moves the embedding. Fixes: store "supports mesh" as a structured attribute and filter on it, or retrieve a wider candidate set and let a cross-encoder reranker or the model read the text and drop the mismatches.

## Recap

- An embedding is a fixed-length vector that places text on a learned map where related meanings sit close together.
- Queries and documents must be embedded with the same model, and with the prefixes that model expects.
- Cosine similarity is the dot product divided by both lengths; it compares direction and ignores magnitude.
- For unit vectors, cosine, dot product and Euclidean distance give the same ranking, so normalise once and use the dot product.
- Scores are relative to a model. Calibrate any threshold on labelled queries.
- Embeddings are weak on exact identifiers, negation, numbers and unfamiliar domains. Add keyword search and filters.
- Exact search cost grows linearly with the corpus, which motivates the indexes in lesson 13.

## Further reading

- [Efficient Estimation of Word Representations in Vector Space (Mikolov et al.)](https://arxiv.org/abs/1301.3781): the word2vec paper that made learned word vectors mainstream.
- [Sentence-BERT (Reimers and Gurevych)](https://arxiv.org/abs/1908.10084): how to train sentence embeddings for cosine comparison, and why bi-encoders are fast.
- [Dense Passage Retrieval (Karpukhin et al.)](https://arxiv.org/abs/2004.04906): contrastive training of question and passage encoders for retrieval.
- [BEIR benchmark (Thakur et al.)](https://arxiv.org/abs/2104.08663): how retrievers hold up on domains they were not trained on.
- [MTEB benchmark (Muennighoff et al.)](https://arxiv.org/abs/2210.07316): a broad benchmark for comparing embedding models across tasks.
