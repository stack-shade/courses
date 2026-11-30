---
title: "Vector search from scratch"
slug: "06-vector-search-from-scratch"
number: 6
afterLesson: "13-vector-search-and-indexes"
summary: "Build vectors, run exact cosine search, then an approximate index, and measure recall against speed."
estimatedMinutes: 30
status: "review"
---

## Goal

A vector database answers one question: which stored vectors are closest to this one? Exact search compares the query with every vector, which is always right and gets slow as the collection grows. An approximate index looks at far fewer vectors and sometimes misses a neighbour. In this lab you will:

- run exact top-10 cosine search over 5,000 vectors;
- build an **IVF** (inverted file) index with k-means and search only the closest lists;
- measure **recall@10** and the number of comparisons as you change `nprobe`;
- see why the index works well on clustered data and badly on data with no structure;
- see what happens when you rank by raw dot product on vectors that are not normalised.

This lab goes with [Vector search and indexes](../../lessons/13-vector-search-and-indexes/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step. Each run takes 1 to 8 seconds, because the maths is plain Python.

```bash
cd courses/llm-apps/labs/06-vector-search-from-scratch
python3 vsearch.py --help
```

**The data are synthetic.** There is no embedding model here. The script draws 5,000 vectors of 32 dimensions around 40 random "topic" centres, then scales each to length 1. Real text embeddings have hundreds or thousands of dimensions, but they share the property that matters: similar items cluster. Each query is a slightly perturbed copy of a stored vector, like a paraphrase of a document.

For unit-length vectors, cosine similarity equals the dot product, so exact search is "compute 5,000 dot products and keep the top 10".

The IVF index:

1. Run k-means on a sample of 2,000 vectors to find 50 centroids (`--nlist`).
2. Put every vector in the list of its closest centroid.
3. At query time, compare the query with the 50 centroids, then score only the vectors in the `nprobe` closest lists.

```mermaid
flowchart LR
    Q["Query vector"] --> C["Score 50 centroids"]
    C --> P["Pick nprobe closest lists"]
    P --> S["Score vectors in those lists"]
    S --> K["Top 10"]
    K --> R["Recall vs exact top 10"]
```

Recall@10 is the share of the exact top 10 that the index also returned, averaged over 50 queries. "Comparisons" counts centroid checks plus vectors scored.

## Steps

1. **Sweep `nprobe` on clustered data.**

   ```bash
   python3 vsearch.py
   ```

   ```text
   n=5000 dim=32 data=40 topics k=10 queries=50
   IVF: nlist=50, list sizes min/median/max = 3/114/239, build 1.6s

   method         recall@10 comparisons % of exact  ms/query
   ---------------------------------------------------------
   exact              1.000       5,000       100%     10.59
   IVF nprobe=1       0.948         172         3%      0.37
   IVF nprobe=2       0.990         261         5%      0.53
   IVF nprobe=4       1.000         457         9%      0.97
   IVF nprobe=8       1.000         867        17%      1.85
   IVF nprobe=16      1.000       1,668        33%      3.76
   IVF nprobe=50      1.000       5,050       101%     11.62

   comparisons = centroid checks + vectors scored, averaged per query
   ```

   (Timings vary by machine.) Probing one list finds 94.8% of the true neighbours with 3% of the work. Probing 4 lists finds all of them with 9% of the work. Probing all 50 is slightly worse than exact search, because you also pay for the centroid checks.

   Note the uneven list sizes (3 to 239). k-means found the topic structure, but not perfectly: some lists hold parts of two topics. Recall misses happen when a true neighbour sits just across a list boundary.

2. **Think about scale.** Exact search cost grows linearly with N: at 10 ms per query for 5,000 vectors in plain Python, 5 million vectors would take about 10 seconds per query. With IVF, the work per query is roughly `nlist + nprobe x N / nlist`. Optimised libraries are thousands of times faster per comparison than this script, but the ratio between exact and IVF stays the same.

## Break it

1. **Remove the structure.**

   ```bash
   python3 vsearch.py --uniform
   ```

   ```text
   n=5000 dim=32 data=uniform k=10 queries=50
   IVF: nlist=50, list sizes min/median/max = 85/100/127, build 1.6s

   method         recall@10 comparisons % of exact  ms/query
   ---------------------------------------------------------
   exact              1.000       5,000       100%     10.63
   IVF nprobe=1       0.220         150         3%      0.37
   IVF nprobe=2       0.324         250         5%      1.02
   IVF nprobe=4       0.476         450         9%      1.61
   IVF nprobe=8       0.644         850        17%      2.42
   IVF nprobe=16      0.852       1,647        33%      5.18
   IVF nprobe=50      1.000       5,050       101%     13.89
   ```

   With no clusters, the lists are arbitrary slices of space, and a query's neighbours are spread across many of them. You need to probe a third of the lists to reach 85% recall. Approximate indexes work because real data is not uniform. Always measure recall on your own embeddings rather than trusting defaults.

2. **Use many small lists.**

   ```bash
   python3 vsearch.py --nlist 200
   ```

   ```text
   n=5000 dim=32 data=40 topics k=10 queries=50
   IVF: nlist=200, list sizes min/median/max = 1/19/100, build 6.1s

   method         recall@10 comparisons % of exact  ms/query
   ---------------------------------------------------------
   exact              1.000       5,000       100%     10.32
   IVF nprobe=1       0.508         241         5%      0.48
   IVF nprobe=2       0.798         282         6%      0.54
   IVF nprobe=4       0.968         325         7%      0.65
   IVF nprobe=8       0.998         419         8%      0.84
   IVF nprobe=16      1.000         599        12%      1.23
   IVF nprobe=200     1.000       5,200       104%     11.33
   ```

   With 200 lists, each topic is split into about 5 lists, so `nprobe=1` reaches only half the neighbours. `nprobe` only has meaning relative to `nlist`. More lists also make the build slower (6.1 s instead of 1.6 s here), and the centroid checks start to dominate the comparison count.

3. **Skip normalisation.**

   ```bash
   python3 vsearch.py --raw-dot
   ```

   ```text
   n=5000 dim=32  vector lengths from 5.6 to 18.1
   top-10 by raw dot product vs top-10 by cosine: 39% overlap
   dot product rewards long vectors; cosine only looks at direction
   ```

   This run gives every vector a random length, then ranks by raw dot product. Only 39% of the results match the cosine ranking. Long vectors win regardless of direction. Use the distance metric your embedding model was trained for, and normalise if its documentation says to.

## Questions

1. Why does `nprobe=50` (all lists) cost more than exact search, and when would you ever set `nprobe` that high?
2. In step 1, recall at `nprobe=1` is 0.948. Which queries are most likely to lose neighbours?
3. You add 100,000 new documents a month on a new topic. What happens to an IVF index whose centroids were trained a year ago?
4. Why did the uniform data need so many more probes for the same recall?
5. Graph indexes such as HNSW are another common choice. What do you trade when you pick one over IVF?

## Solution notes

1. It scores every vector like exact search, plus 50 centroid checks. You would only do it to check recall, by using it as the exact baseline inside the same code path.
2. Queries that sit near the boundary between two lists, for example a document that mixes two topics. Their nearest neighbours are split across lists, and probing one list sees only half of them.
3. The new vectors are assigned to whatever old centroids are closest. One or two lists grow very large, so queries on the new topic scan many vectors, and recall drops because those lists mix unrelated items. Retrain the centroids periodically and rebuild, or use an index type that adapts to inserts.
4. In uniform data, a query's 10 nearest neighbours are almost as likely to be in any nearby list as in the closest one. There are no clusters for the lists to follow, so the boundary problem from question 2 applies to almost every query.
5. Graph indexes usually reach high recall with fewer comparisons and handle inserts without retraining, but they use more memory (each vector stores links to neighbours) and builds are slower. IVF is simpler, uses less memory, and combines well with compression such as product quantization. Measure both on your data.

Further reading:

- [Billion-scale similarity search with GPUs](https://arxiv.org/abs/1702.08734): Johnson, Douze and Jégou (2017), the paper behind the Faiss library, which covers IVF and product quantization.
- [Efficient and robust approximate nearest neighbor search using Hierarchical Navigable Small World graphs](https://arxiv.org/abs/1603.09320): Malkov and Yashunin (2016), the HNSW paper.
- [Faiss wiki](https://github.com/facebookresearch/faiss/wiki): practical documentation for choosing and tuning index types.
