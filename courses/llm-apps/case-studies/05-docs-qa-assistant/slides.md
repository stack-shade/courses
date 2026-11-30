---
title: "Design a documentation Q&A assistant"
subtitle: "Case study 5: grounded answers, citations and honest refusal"
---

<!-- layout: title -->
# Design a documentation Q&A assistant
Grounded answers, version-aware retrieval, and refusal when the docs are silent

???
In this case study we design an assistant that answers questions over a product's documentation. It looks like a simple RAG demo, but the hard parts are trust: citing sources, picking the right version, and saying "I could not find that" instead of guessing. We follow the usual order: requirements, estimates, API, data, design, deep dives and wrap-up.

---

<!-- layout: bullets -->
# What we must build
- Plain-language question in, **streamed answer** out
- Every factual sentence **cites a doc section**
- Answers use only the **selected product version**
- `not_found` with closest pages when docs are silent
- Doc changes searchable within **10 minutes**

???
The functional list is short. The two requirements that shape the design are citations and refusal. A confident wrong answer costs more than no answer, because the user trusts it and builds on it. Freshness matters too, because release notes ship with launches.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **85,000 chunks**, about 350 MB of vectors, across 5 versions
- **6 questions/s** at peak, from 100,000 a day
- **About 4,250 input tokens** and 300 output tokens per answer
- **About $0.006 per question** at hypothetical prices

???
The corpus is small: four thousand pages per version fit in memory as vectors. Traffic is modest too. The cost is dominated by input tokens, mostly the eight retrieved chunks. So the cheapest saving is sending fewer, better chunks, not a cheaper model.

---

<!-- layout: compare -->
# Where the first second goes
## Before the model
- Rewrite follow-up: 300 ms
- Hybrid search: 60 ms
- Rerank 40 candidates: 150 ms
## The model
- Time to first token: about 600 ms
- Decode 300 tokens: about 5 s
- First token total: about 1.14 s

???
Our target is a first token in under one and a half seconds at p95. Retrieval and reranking are cheap. The model's prefill dominates. The rewrite step is the easiest to remove: the first question in a conversation already stands alone, so skip it there.

---

<!-- layout: code -->
# The answer API
```text
POST /v1/answers
{ "question": "Why does my webhook fire twice?",
  "conversation_id": "conv_8f2k1", "product_version": "4.2" }

event: retrieval   {"sources": [{"n": 1, "title": "Delivery..."}]}
event: delta       {"text": "Webhooks are delivered at least once..."}
event: done        {"status": "answered", "citations": [1]}
```

???
The API streams server-sent events. Sources arrive first, so the widget can draw source cards while text streams. The final event carries a status: answered, not found, or partial. When the provider is down, the API returns 503 with a hint to fall back to plain search.

---

<!-- layout: bullets -->
# The data model
- `documents` and `chunks`: version, heading path, content hash
- Vector and keyword indexes are **derived** from `chunks`
- `answers` store retrieved ids, cited ids, prompt and model version
- `eval_cases` label relevant chunks; empty means "should refuse"

???
The relational tables are the source of truth, and the search indexes can be rebuilt from them. The answers table is what makes debugging possible: with the retrieved and cited ids stored, you can tell whether a bad answer was retrieval's fault or the model's.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  P["Docs publish"] --> W["Chunk and embed"]
  W --> I[("Hybrid index")]
  U["Widget"] --> A["Answer API"]
  A --> R["Retrieve and rerank"]
  R --> I
  A --> M["Model provider"]
```
Ingestion writes the index; the query path only reads it.

???
There are two paths. Ingestion turns publish events into chunks and vectors. The query path retrieves, reranks and generates. They share only the index, so a slow re-index never blocks answers, and a provider outage never blocks ingestion.

---

<!-- layout: anim -->
# One question, step by step
```anim
{
  "type": "sequence",
  "title": "Answering a follow-up question",
  "participants": ["Widget", "Answer API", "Retriever", "Main model"],
  "messages": [
    { "from": "Widget", "to": "Answer API", "label": "question, version 4.2", "caption": "A follow-up question arrives with the selected version." },
    { "from": "Answer API", "to": "Answer API", "label": "rewrite to standalone", "caption": "A small model turns the follow-up into a standalone query." },
    { "from": "Answer API", "to": "Retriever", "label": "hybrid search, top 40", "caption": "Keyword and vector search run, filtered to version 4.2." },
    { "from": "Retriever", "to": "Answer API", "label": "8 chunks, top score 0.71", "caption": "The reranker keeps 8 chunks; the top score clears the threshold." },
    { "from": "Answer API", "to": "Main model", "label": "numbered sources + question", "caption": "The prompt lists numbered sources and demands citations." },
    { "from": "Main model", "to": "Widget", "label": "answer with [n] markers", "caption": "The cited answer streams back after citation checks." }
  ]
}
```

???
Step through it. The rewrite makes a follow-up searchable. Retrieval filters by version before ranking. The key moment is the threshold check: if the best chunk scored too low, we would return not found right here and never call the main model. Only then do we generate, with numbered sources.

---

<!-- layout: bullets -->
# Chunking for docs
- Split on **H2 and H3 headings**; never inside a code block
- Prefix each chunk with its **heading path** before embedding
- Content hash: re-embed only changed chunks
- **Delete** chunks of removed pages in the same job

???
Docs have structure, so use it. A chunk that says "set it to five" is useless without its heading path. Content hashes make a typical release re-index take seconds. And delete stale chunks, or a removed feature keeps answering questions.

---

<!-- layout: compare -->
# Who decides to refuse?
## Retrieval threshold
- Runs before the model, costs nothing
- Tuned on labelled unanswerable questions
- Stops fluent answers from weak evidence
## The model
- Second line of defence
- Catches on-topic chunks that miss the point
- Replies exactly `NOT_FOUND`

???
We use both. The score threshold is cheap and measurable. The model's own refusal catches the case where chunks are on topic but do not answer the question. Both produce the same not found status, with the closest pages and a link to support.

---

<!-- layout: numbers -->
# Evaluation plan
- **300 answerable + 60 unanswerable** questions with labelled chunks
- **recall@8 and MRR** measure retrieval alone
- **At least 95%** faithfulness from a calibrated model grader
- **At least 90%** refusal on unanswerable, under 5% over-refusal

???
Measure retrieval and generation separately, because you fix them in different places. Questions come from closed tickets with doc links, search logs and the docs team. Every prompt, chunker or model change runs this suite in CI, and production thumbs-down cases become new eval cases.

---

<!-- layout: bullets -->
# LLM failure modes
- **Misattributed citation**: valid [n], unsupported claim
- **Wrong version**: missing filter or unversioned shared pages
- **Over-refusal**: threshold too strict, users stop asking
- **Injection** in indexed community pages
- **Rewrite drift**: "in Python" disappears from the query

???
Citation validation in code catches bad numbers, but only sampled faithfulness grading catches a real number attached to a claim the source does not make. Over-refusal is as important as hallucination, because users quietly stop using an assistant that never answers.

---

<!-- layout: bullets -->
# At 10× and 100×
- **10×**: exact answer cache keyed by query, version and index version
- **10×**: route simple questions to a smaller model, proven by evals
- **100×**: per-chunk ACLs filtered **inside** retrieval
- **100×**: per-tenant indexes and per-tenant eval sets

???
At ten times the traffic, cost grows to thousands of dollars a day at hypothetical prices, so cache and route. At a hundred times, with many tenants and private docs, access control becomes the main problem. A chunk the user cannot see must never reach the prompt.

---

<!-- layout: quiz -->
# Recall@8 is high but faithfulness is low. Where is the bug?
- In chunking, because chunks are too small
- In generation: prompt, ordering or model (correct)
- In the keyword index
- In the embedding model

???
The answer is generation. High recall means the right chunks reached the prompt. The model then failed to use them faithfully. Look at the prompt, the order of sources and the model choice, not at retrieval.

---

<!-- layout: recap -->
# Recap
- Answer only from docs, cite every claim, refuse when silent
- Version filter and heading-aware chunks with content hashes
- Threshold refusal before generation; citation checks after
- Evaluate retrieval and generation separately, gate every change
- ACL filtering in retrieval is the 100× problem

???
A docs assistant earns trust by being checkable. Keep the pipeline fixed and simple, measure every part, and treat refusal as a feature. Next, we apply the same ideas to code, where exact identifiers matter much more.
