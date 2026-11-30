---
title: "Build a text search engine"
slug: "text-search-engine"
level: "intermediate"
afterLesson: "19-segment-trees-and-fenwick-trees"
summary: "Index a document collection with an inverted index and a trie, answer boolean, ranked and prefix queries, prove every answer matches a brute-force scan, and show how query cost grows with corpus size."
estimatedHours: 14
status: "review"
---

## Brief

A search box looks simple. You type "graph sea" and get the best documents that contain "graph" and a word starting with "sea", in a few milliseconds, over thousands of documents. Under the hood are a few structures from this course: a hash map from each word to a sorted list of documents, two-pointer merging of those lists, a heap for the top results, and a trie for prefixes.

In this project you build that engine for a corpus of a few thousand documents, small enough for one laptop and large enough that a full scan per query is visibly slow. The key discipline is the same as in real search teams: a slow, obviously correct reference answers every query too, and your fast engine must agree with it.

Python 3.10 or newer is the reference language. Other languages are fine. Use only the standard library for the index and the queries. You may use a web framework or a test runner around them.

For a corpus, use any plain-text collection you have the right to use. Public-domain books from [Project Gutenberg](https://www.gutenberg.org/), split into chapters or paragraphs, work well. You can also generate documents from a word list with a Zipf-like word frequency for benchmarks.

Read first: [Hash maps and sets](../../lessons/04-hash-maps-and-sets/index.md), [Two pointers](../../lessons/06-two-pointers/index.md), [Sorting](../../lessons/10-sorting/index.md), [Heaps and priority queues](../../lessons/14-heaps-and-priority-queues/index.md) and [Tries](../../lessons/18-tries/index.md). The [autocomplete engine case study](../../case-studies/02-autocomplete-engine/index.md) covers top-k per prefix in depth.

## Requirements

Functional:

- **Tokenise** each document the same way at index time and at query time: lower-case, split on anything that is not a letter or digit, and drop tokens shorter than 2 characters. Write the rule down and test it.
- **Boolean queries:** `AND` (the default between words), `OR` and `NOT`. For example, `graph AND (search OR traversal) NOT tree`. Return document ids in increasing order.
- **Ranked queries:** return the top k documents (default k = 10) by a stated scoring function. TF-IDF or BM25 are both fine. Break ties by smaller document id, so the order is fully defined.
- **Prefix queries:** `sea*` matches every term that starts with `sea`. Also provide `complete(prefix, k)`, which returns the k most frequent terms with that prefix.
- **Phrase queries (positions):** `"binary search"` matches only documents where the words appear next to each other. Store word positions in the postings.
- **Updates:** add a document and delete a document without rebuilding the whole index. Deleted documents never appear in results.
- **Interface:** a command-line tool (`search.py index <dir>` and `search.py query "<query>"`) or a small HTTP endpoint. Either one is fine.

Non-functional (state your machine in the report):

- Every query type has a brute-force reference that scans the raw documents. The engine returns exactly the same ids, in the same order, and ranked scores within 1e-9 of the reference.
- Postings lists are sorted by document id, and intersection runs in O(m + n) for lists of lengths m and n, or better with galloping.
- `complete(prefix, k)` costs O(len(prefix) + k) per call once the trie is built. You may precompute top-k lists per node to get there; say which way you did it.
- Report index build time, index memory and query latency (p50 and p95) at three corpus sizes, each about double the last.

## Milestones

1. **Corpus, tokeniser and reference (2 h).** Load the corpus into `{doc_id: text}`. Write the tokeniser and its tests. Write `reference.py`: for each query type, a function that scans every document and computes the answer directly. Keep it short and obviously correct, because it is the source of truth for the rest of the project.
2. **Inverted index and boolean queries (3 h).** Build `term -> [(doc_id, [positions])]` with postings sorted by id. Write `intersect`, `union` and `difference` with two pointers over sorted lists, and a small parser for `AND`, `OR`, `NOT` and parentheses. Test: generate 2,000 random queries from the corpus vocabulary and compare every result with the reference.
3. **Ranked retrieval (3 h).** Compute document frequencies and document lengths at index time. Score only documents that contain at least one query term. Keep the top k with a size-k min-heap rather than sorting every candidate. Test scores and order against the reference on 500 random queries. Add a test with many tied scores to check the tie-break.
4. **Trie, prefixes and phrases (3 h).** Build a trie over the vocabulary, storing the corpus frequency of each term. Implement `sea*` expansion and `complete(prefix, k)`. Implement phrase matching by intersecting postings and then checking positions with two pointers. Test all three against the reference, including prefixes that match nothing and prefixes that are whole words.
5. **Updates and interface (1.5 h).** Support add and delete. Deletion can mark a document as gone and filter it out, with a `compact()` that rebuilds affected postings. Wire up the command line or HTTP interface.
6. **Benchmarks and write-up (1.5 h).** Measure the numbers in the requirements. Show that a two-word `AND` query reads far fewer postings than the reference scans words, and count the postings visited per query to prove it.

## Deliverables

- A repository with the engine, `reference.py`, tests, and a one-command benchmark.
- `README.md`: how to index a folder and run each query type, with example output.
- `REPORT.md`: the tokenisation rule, the scoring formula with its parameters, a benchmark table (corpus size, documents, terms, build time, memory, p50 and p95 per query type, engine and reference), and a paragraph on the biggest cost you found.
- A short note on one change you would make for a corpus 100 times larger, backed by your measurements.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Correctness against the reference | 30% | Randomised tests for boolean, ranked, prefix, phrase and update paths; ids, order and scores match; tie-break tested | Most query types tested against the reference | Only hand-picked examples; no reference |
| Data structure choices | 15% | Sorted postings, two-pointer merges, size-k heap and trie used where they fit, each justified with its cost | Right structures, thin justification | Sorting all candidates or scanning documents per query |
| Benchmarks and complexity claims | 25% | Three corpus sizes; postings visited and comparisons counted; claimed costs checked with counts and timings; reference timed for contrast | Timings at one or two sizes | No measurements |
| Code quality | 20% | Index, query parser, scoring and interface are separate modules; types and docstrings; no duplicated tokenisation | Works, but modules tangled | One large script; tokeniser differs between paths |
| Write-up | 10% | Clear scoring formula, table and scale note tied to numbers | Report complete but vague | Missing |

## Stretch goals

- **Galloping intersection.** When one postings list is much shorter, search the longer one with exponential then binary search. Count comparisons for list-length ratios of 1, 10 and 1,000 against the two-pointer merge.
- **Postings compression.** Store gaps between document ids with variable-byte encoding, and report memory saved and decode cost.
- **Live popularity.** Count how often each completion is chosen, and keep completions ranked by recent popularity. A Fenwick tree over time buckets is one way to answer "picks in the last hour" quickly.
- **Typo tolerance.** Suggest terms within edit distance 1 of an unknown word by walking the trie with a row of the edit-distance table (see [DP on sequences and strings](../../lessons/27-dp-on-sequences-and-strings/index.md)).

## Hints

- Build the reference first and keep it dumb. If the reference is clever, it can share a bug with the engine.
- Use the same `tokenize()` function everywhere. Most "the engine disagrees with the reference" bugs are two slightly different tokenisers.
- Floating-point scores can differ in the last bits if you add terms in a different order. Compare with a tolerance, and sort by `(-score, doc_id)` in both the engine and the reference.
- For `NOT`, compute the difference of sorted lists. Never materialise "all documents except these" unless the whole query is a `NOT`.
- Precomputing a top-k list at every trie node makes `complete` fast but multiplies memory. Measure both versions and report the trade-off.
- A random query generator is your best test. Pick words from the vocabulary, weighted by frequency, plus a few rare words and a few words that do not exist.
- For BM25, the usual reference is Robertson and Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond" (Foundations and Trends in Information Retrieval, 2009). Common starting parameters are k1 between 1.2 and 2.0 and b = 0.75. State the values you use.
- Manning, Raghavan and Schütze, [Introduction to Information Retrieval](https://nlp.stanford.edu/IR-book/), chapters 1 to 6, covers inverted indexes, postings intersection, tolerant retrieval and scoring.
