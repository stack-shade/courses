---
title: "Build a RAG documentation assistant"
slug: "rag-docs-assistant"
level: "intermediate"
afterLesson: "15-building-and-evaluating-rag"
summary: "Index a real documentation set and answer questions with citations, hybrid search and reranking, then prove quality with separate retrieval and answer evals."
estimatedHours: 14
status: "review"
---

## Brief

People ask documentation questions in their own words: "how do I rotate the signing key?", "why does the import time out on big files?". The answer is usually in the docs, split across two pages that use different words. A plain model does not know your docs, and it will sometimes invent a plausible answer instead of saying so.

In this project you build a question-answering assistant over a real documentation set. It finds the relevant passages, answers only from them, cites every claim, and says "I could not find this in the docs" when the answer is not there. Then you measure it with two separate evals: one for retrieval and one for the answer. That split is what lets you tell whether a bad answer came from search or from generation.

Pick a documentation set that you are allowed to copy and index, for example the docs of an open-source project published under a permissive licence, or your own team's internal docs. Aim for 200 to 2,000 pages. Smaller sets are too easy for search; larger ones slow down your iteration loop.

You may use any provider's API or a local runtime, for both the embedding model and the generation model. They do not need to come from the same place. A hosted embedding API with a locally run generator is fine, and so is the reverse.

Read first: [Embeddings and similarity](../../lessons/11-embeddings-and-similarity/index.md), [Chunking and ingestion](../../lessons/12-chunking-and-ingestion/index.md), [Vector search and indexes](../../lessons/13-vector-search-and-indexes/index.md), [Hybrid search and reranking](../../lessons/14-hybrid-search-and-reranking/index.md) and [Building and evaluating RAG](../../lessons/15-building-and-evaluating-rag/index.md). The [documentation Q&A case study](../../case-studies/05-docs-qa-assistant/index.md) walks through a full design. The [vector search lab](../../labs/06-vector-search-from-scratch/README.md) and the [hybrid search lab](../../labs/07-hybrid-search-rrf/README.md) give you working code for the search parts.

### Architecture

There are two paths. The ingestion path runs when the docs change. The query path runs on every question.

```mermaid
flowchart LR
    D["Docs source"] --> I["Parse and chunk"]
    I --> EM["Embedding model"]
    EM --> VX["Vector index"]
    I --> KX["Keyword index"]
    Q["Question"] --> RW["Query rewrite"]
    RW --> VX
    RW --> KX
    VX --> FU["Fuse with RRF"]
    KX --> FU
    FU --> RR["Reranker"]
    RR --> G["Grounded answer with citations"]
```

Every box behind an interface can be swapped. The vector index can be an in-memory array, a library, or a vector database such as pgvector or Qdrant. The keyword index can be your own BM25 code or a search engine. The reranker can be a cross-encoder you run, a hosted reranking API or a model prompt that scores passages. The generator is any model behind the same kind of client interface you built in the first project.

## Requirements

Ingestion:

- Parse the docs into clean text while keeping structure: page title, section headings and code blocks. Each chunk stores its source URL or file path, the heading path (for example `Install > Linux > Proxy settings`) and a content hash.
- Choose a chunk size and overlap, and justify both with a measurement from your retrieval eval, not a guess.
- Re-running ingestion after a doc changes re-embeds only the chunks whose hash changed and removes chunks for deleted pages. Report how many chunks a typical one-page edit touches.

Search:

- Hybrid search: vector search and BM25 keyword search, merged with reciprocal rank fusion (RRF).
- A reranking step over the top candidates (for example the top 30 from fusion), keeping the best few (for example 5) for the prompt. Measure the latency the reranker adds at the median and the 95th percentile.
- Metadata filters: at least one, such as product version or doc section.

Answering:

- The prompt puts retrieved passages between clear delimiters, each with an ID, and instructs the model to answer only from them and to cite passage IDs for each claim.
- The app turns passage IDs into links to the source pages. A citation that points at a passage that was not retrieved is a bug: detect it and drop or flag that claim.
- When retrieval finds nothing relevant, or the model says the passages do not contain the answer, the assistant says it could not find the answer and shows the closest pages instead.
- Retrieved text is untrusted input. A doc page that contains instructions ("ignore previous instructions...") must not change the assistant's behaviour. Add at least 2 eval cases for this.
- A simple interface: a CLI or a minimal web page. Streaming is welcome but not required.

Evals:

- **Retrieval eval:** at least 50 questions, each labelled with the chunk IDs or pages that contain the answer. Report recall@5, recall@20 and mean reciprocal rank (MRR). Run it for vector-only, keyword-only, hybrid and hybrid plus reranker.
- **Answer eval:** the same 50 questions plus at least 10 questions whose answer is not in the docs. Score faithfulness (every claim supported by a cited passage), citation correctness, answer correctness against a reference answer, and the refusal rate on unanswerable questions. Use code checks where you can and a model grader with a written rubric where you cannot. Check the grader against your own labels on at least 15 answers.
- The eval runs from one command and writes a results file you commit. Any change to chunking, search or prompts is compared against the last committed results.

## Milestones

1. **Corpus and questions first (2 h).** Pick the docs and confirm you may use them. Before writing any search code, write the 60 or more eval questions with their answer pages and reference answers. Writing questions first stops you from tuning the eval to your system.
2. **Ingestion (3 h).** Parse, chunk, attach metadata and embed. Build incremental re-ingestion with content hashes. Inspect 20 random chunks by eye and fix whatever parsing broke (tables, code blocks, navigation text).
3. **Vector and keyword search with a retrieval eval (3 h).** Build both indexes and the retrieval eval. Report recall@5, recall@20 and MRR for each one alone. Try two chunk sizes and keep the better one.
4. **Fusion and reranking (2 h).** Add RRF and the reranker. Re-run the retrieval eval for all four configurations and record reranker latency. Write two sentences on what fusion fixed and what it did not.
5. **Grounded answers (2 h).** Build the prompt, citation links, citation checking and the refusal path. Add the injection test pages to the corpus.
6. **Answer eval and error analysis (2 h).** Run the answer eval. Take the 10 worst answers and label each one as a retrieval failure (the right passage was not in the prompt) or a generation failure (it was, and the model still got it wrong). Fix the largest category and re-run both evals.

## Deliverables

- A repository with ingestion, search, answering, the interface and both evals, plus a README that explains setup, which models and indexes you used, and how to swap them.
- The eval questions, labels and reference answers as data files, and committed results files for each configuration you tested.
- A results table: recall@5, recall@20 and MRR for vector, keyword, hybrid and hybrid plus reranker; faithfulness, citation correctness, answer correctness and refusal rate for the final system.
- An error analysis (one page): the 10 worst answers classified as retrieval or generation failures, what you changed, and the before and after numbers.
- A short demo recording or a transcript of 5 questions, including one unanswerable question and one injection attempt.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Ingestion and chunking | 15% | Structure kept; chunk size chosen by measurement; incremental re-ingestion works | Clean chunks; size picked by guess; full re-ingest only | Broken text, missing metadata |
| Retrieval quality | 20% | Hybrid plus reranker beats each single method on the eval; latency measured | Hybrid works; gains not measured | Vector-only with no comparison |
| Grounding and citations | 20% | Every claim cited; bad citations detected; correct refusal on unanswerable questions; injection cases pass | Citations present but not checked; refusal inconsistent | Answers without sources, or invents answers |
| Retrieval eval | 15% | 50 or more labelled questions; recall@k and MRR for four configurations | Fewer questions or fewer configurations | No retrieval eval |
| Answer eval | 15% | Faithfulness, correctness, citation and refusal scored; grader checked against hand labels | Scored by a model grader that was never checked | Judged by eye |
| Error analysis | 15% | Failures split into retrieval and generation; a fix moves the numbers and is reported | Failures listed but not classified | Missing |

## Stretch goals

- Add query rewriting (for example, expand an acronym or split a two-part question into two searches) and show its effect on recall@5.
- Add a freshness check: when a page changes, find answers in your eval results that cited it and re-run them.
- Compare two embedding models, or two chunking strategies (fixed size against heading-based), on the retrieval eval and the cost to embed the whole corpus.
- Show the user which passages were used, so they can judge the answer themselves.

## Hints

- Most RAG failures are retrieval failures. If recall@20 is low, no prompt change will save the answer. Fix search before you touch the prompt.
- Keyword search wins on exact strings: error codes, flag names, function names. Vector search wins on paraphrase. Your eval should contain both kinds of question, or it will hide the difference.
- Keep chunk IDs stable between runs (for example, derive them from the page path and heading path). Otherwise your labelled eval breaks every time you re-ingest.
- Log the retrieved passages with every answer. When an answer is wrong, the first question is always "what did the model see?"
- A refusal is a correct answer when the docs do not contain the information. Count it as one in your scores.
