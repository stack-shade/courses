---
title: "Embeddings and similarity"
subtitle: "Module 3: Retrieval-augmented generation"
---

<!-- layout: title -->
# Embeddings and similarity
Turn text into vectors, then find what is close.

???
In this lesson we look at the tool behind almost every retrieval system: embeddings. We will compute cosine similarity by hand, see why normalising vectors matters, and list the queries where embedding search quietly fails.

---

<!-- layout: numbers -->
# The search box that hides answers
- **4,000** help articles
- **30,000** searches a day
- **15%** use words the right article lacks (illustrative)
- **4,500** daily searches that miss an answer that exists

???
A user types "I can't get into my account". The article is called "Reset your password". No shared words, so keyword search fails. At this traffic level that is thousands of missed answers a day, and with a language model behind the box, the model answers from the wrong material.

---

<!-- layout: diagram -->
# One map for queries and documents
```mermaid
flowchart LR
    D["Documents"] --> E["Embedding model"]
    Q["Query"] --> E
    E --> V["Vectors"]
    V --> S["Cosine similarity"]
    S --> R["Top k results"]
```
Both sides must use the same model.

???
Picture a map where every text is a point and related meanings cluster together. Documents are placed on the map once, at ingestion. At query time you place the query on the same map and take its nearest neighbours. Vectors from two different models are on two different maps, so they cannot be compared.

---

<!-- layout: bullets -->
# What an embedding is
- A fixed-length vector, often **hundreds to thousands** of numbers
- Same length for a 3-word query or a 400-word passage
- Learned with **contrastive** training on matching pairs
- No single dimension has a designed meaning

???
An embedding model turns any input text into the same number of floats. The model learns those numbers by pulling matching pairs together, such as a question and its answer, and pushing other passages apart. So what counts as similar is whatever the training pairs said was similar.

---

<!-- layout: compare -->
# Bi-encoder: fast because it is blind
## What you gain
- Document vectors computed once and stored
- Query time: embed one short query
- Search scales to millions of documents
## What you give up
- Query and document never seen together
- One vector must summarise the whole passage
- Some models need query or passage prefixes

???
The search setup in this lesson is a bi-encoder. Each side is encoded separately, which is why it is cheap at query time. The price is accuracy: the model compresses each document without knowing the question. Cross-encoders in lesson fourteen fix that at a higher cost.

---

<!-- layout: section -->
# Cosine similarity
Compare direction, ignore length.

???
Now the arithmetic. We will work through one example by hand so the formula stops being abstract.

---

<!-- layout: code -->
# Worked by hand
```text
q = [2, 1, 0, 2]     |q| = √9 = 3
A = [1, 1, 0, 1]     |A| = √3 ≈ 1.732
C = [4, 2, 0, 4]     |C| = √36 = 6

q · A = 2 + 1 + 0 + 2 = 5
cos(q, A) = 5 / (3 × 1.732) ≈ 0.962

q · C = 8 + 2 + 0 + 8 = 18
cos(q, C) = 18 / (3 × 6) = 1.000
```

???
Multiply matching positions and add them to get the dot product. Divide by both lengths to get cosine. C is exactly twice q, so it points the same way and scores a perfect one, even though it is twice as long.

---

<!-- layout: anim -->
# The dot product, step by step
```anim
{
  "type": "array",
  "title": "Dot product of q and A",
  "frames": [
    { "values": ["2×1", "1×1", "0×0", "2×1", "sum: 0"], "pointers": { "i": 0 }, "highlight": [0], "caption": "Position 0: 2 times 1 is 2." },
    { "values": ["2", "1×1", "0×0", "2×1", "sum: 2"], "pointers": { "i": 1 }, "highlight": [1], "done": [0], "caption": "Position 1 adds 1." },
    { "values": ["2", "1", "0×0", "2×1", "sum: 3"], "pointers": { "i": 2 }, "highlight": [2], "done": [0, 1], "caption": "Position 2 adds 0: the query has no weight there." },
    { "values": ["2", "1", "0", "2", "sum: 5"], "done": [0, 1, 2, 3, 4], "caption": "Dot product 5, cosine 5 / (3 × 1.732) = 0.962." }
  ]
}
```

???
Step through the positions. Each one multiplies the two values and adds to the running sum. A position where either vector is zero adds nothing, so similarity only comes from dimensions both vectors use.

---

<!-- layout: bullets -->
# Normalise once, then use the dot product
- Unit vectors make cosine equal the **dot product**
- `|a − b|² = 2 − 2·cos(a, b)` for unit vectors
- So cosine, dot and Euclidean give **one ranking**
- Unnormalised dot product rewards long vectors

???
If every vector has length one, the denominators in the cosine formula disappear. Euclidean distance also becomes a simple function of cosine, so all three metrics rank the same way. Normalise at ingestion and use the dot product, which is the cheapest.

---

<!-- layout: statement -->
# A cosine score is a rank, not a probability
0.8 means different things for different models.

???
One model puts most English sentence pairs between point six and point nine. Another spreads them from zero to point eight. If you need a "nothing relevant found" threshold, derive it from a couple of hundred labelled queries, and redo it whenever the model changes.

---

<!-- layout: section -->
# Where embeddings fail
Know the weak spots before users find them.

???
Embedding search is strong on paraphrase and topic. It is weak on a handful of query types that show up every day in real traffic.

---

<!-- layout: bullets -->
# Five common failures
- **Identifiers:** E1043 and E1044 look almost the same
- **Negation:** "not waterproof" sits next to "waterproof"
- **Numbers:** "under 300 dollars" is not arithmetic
- **Domain shift:** your jargon was not in training
- **Mixed models:** vectors from two models are noise

???
Rare tokens such as error codes are blended into the surrounding words. Small words like not, before and without barely move the vector. Embeddings cannot compare quantities, so numbers belong in metadata filters. And never mix vectors from two models in one index.

---

<!-- layout: anim -->
# Meaning query versus code query
```anim
{
  "type": "bars",
  "title": "Cosine scores (illustrative)",
  "unit": "cosine",
  "max": 1,
  "frames": [
    { "bars": [{ "label": "Reset password", "value": 0.83 }, { "label": "2FA codes", "value": 0.81 }, { "label": "Close account", "value": 0.64 }], "highlight": ["Reset password"], "caption": "Login query: a clear gap at the top." },
    { "bars": [{ "label": "Export slow", "value": 0.74 }, { "label": "Export formats", "value": 0.73 }, { "label": "Export limits", "value": 0.72 }, { "label": "Export to CSV", "value": 0.71 }, { "label": "E1043 article", "value": 0.70 }], "highlight": ["E1043 article"], "caption": "Error-code query: scores bunch and the exact match is fifth." }
  ]
}
```

???
For the login question the right article wins clearly. For the error-code question every export article scores about the same, and the one that mentions the code comes fifth. That bunching is the sign that you need keyword search alongside vectors.

---

<!-- layout: numbers -->
# Worked example: the help centre
- **20,000** chunks of about 300 tokens
- **4 KiB** per 1,024-dim float32 vector
- **82 MB** for all vectors, so exact search is fine
- **$0.30** to embed everything at a hypothetical $0.05 per million tokens

???
Six million tokens at the hypothetical price costs thirty cents, and you pay it again after every model upgrade. Eighty-two megabytes fits in memory easily, so brute-force search takes milliseconds. Approximate indexes only start to matter at millions of vectors.

---

<!-- layout: quiz -->
# Vectors are unit length. Which metric ranks differently from the others?
- Cosine similarity
- Dot product
- Euclidean distance
- None: all three give the same ranking (correct)

???
For unit vectors, cosine equals the dot product, and squared Euclidean distance equals two minus two times cosine. So all three put documents in the same order. They only disagree when vectors are not normalised.

---

<!-- layout: recap -->
# Recap
- Embeddings place text on a learned map of meaning
- Same model, same prefixes, for queries and documents
- Cosine = dot product ÷ both lengths; normalise once
- Scores rank; calibrate thresholds on labelled queries
- Weak on codes, negation, numbers and new domains
- Exact search cost grows with the corpus

???
That is how embeddings work and where they break. Next lesson we decide what to embed in the first place: how to parse and split documents into chunks, and how to keep the index in sync when documents change.
