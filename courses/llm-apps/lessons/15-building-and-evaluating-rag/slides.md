---
title: "Building and evaluating RAG"
subtitle: "Module 3: Retrieval-augmented generation"
---

<!-- layout: title -->
# Building and evaluating RAG
Grounded answers, checkable citations, and two separate grades.

???
In this lesson we put the whole module together. We build a grounded prompt with citations, rewrite queries before retrieval, and measure retrieval and answers separately, so that when the assistant is wrong, we know which half to fix.

---

<!-- layout: numbers -->
# A 22% failure rate, three opinions (illustrative)
- **300** labelled test questions
- **66** wrong answers
- **3** proposed fixes: bigger model, new embeddings, new prompt
- **0** data on which fix matches the failures

???
Without separate measurements the team argues from intuition. Each proposed change costs time and money. The way out is to grade retrieval and generation on their own, so the failures sort into piles with different fixes.

---

<!-- layout: diagram -->
# An open-book exam with two grades
```mermaid
flowchart LR
    Q["Question"] --> W["Rewrite"]
    W --> R["Retrieve and rerank"]
    R --> P["Grounded prompt"]
    P --> G["Generate with citations"]
    R -.-> E1["recall@k, MRR"]
    G -.-> E2["faithfulness, correctness"]
```

???
Retrieval is finding the right pages; generation is writing the answer from them. A student can open the wrong pages, or open the right pages and write something they do not say. We grade both, on the same questions.

---

<!-- layout: bullets -->
# The original RAG paper
- Lewis et al., 2020: **BART generator** plus **DPR retriever**
- Non-parametric memory: a dense index of Wikipedia passages
- **RAG-Sequence** and **RAG-Token** variants
- Swapping the index updated answers without retraining

???
The paper combined what a model stores in its weights with an external index it could search. The key practical lesson is the last one: you update knowledge by updating documents. Today most apps keep the same structure but use a general model and put retrieved text in the prompt instead of training.

---

<!-- layout: anim -->
# Retrieval, then generation
```anim
{
  "type": "sequence",
  "title": "One RAG request",
  "participants": ["User", "App", "Retriever", "Model"],
  "messages": [
    { "from": "User", "to": "App", "label": "what about annual plans?", "caption": "A follow-up arrives with chat history." },
    { "from": "App", "to": "Model", "label": "rewrite as standalone query", "caption": "A small model condenses the follow-up." },
    { "from": "App", "to": "Retriever", "label": "refund policy annual plan", "caption": "Hybrid search and reranking run." },
    { "from": "Retriever", "to": "App", "label": "top 5 chunks with ids", "caption": "Five chunks return with titles and URLs." },
    { "from": "App", "to": "Model", "label": "grounded prompt [1] to [5]", "caption": "Numbered sources plus rules go to the generator." },
    { "from": "Model", "to": "App", "label": "answer citing [2] and [4]", "caption": "The answer cites what it used." },
    { "from": "App", "to": "App", "label": "verify citations", "caption": "Code checks every citation maps to a source." },
    { "from": "App", "to": "User", "label": "answer with linked sources", "caption": "The user sees the answer and clickable sources." }
  ]
}
```

???
Notice that the model is called twice: once to rewrite the query, once to answer. The app decides what is retrieved and what the model sees, so retrieval is ordinary software you can test. The app also checks the citations before showing anything.

---

<!-- layout: code -->
# A grounded prompt
```python
def build_prompt(question, chunks):
    sources = "\n\n".join(
        f"[{i}] {c['title']} ({c['url']})\n{c['text']}"
        for i, c in enumerate(chunks, start=1))
    return ("Answer using only the sources below.\n"
            "Cite every claim like [2].\n"
            "If the sources do not answer it, say you do not know.\n\n"
            f"Sources:\n{sources}\n\nQuestion: {question}")
```

???
Rules, numbered sources, then the question. Short numbers are easier for the model to copy than URLs, and the app maps them back. A citation to a number that does not exist is a cheap, reliable signal that the answer is bad.

---

<!-- layout: statement -->
# Evidence in the middle gets used least
Lost in the Middle, Liu et al., 2023: a U-shaped accuracy curve.

???
When the one relevant document was placed among distractors, accuracy was highest at the start or end of the context and lowest in the middle, across several models. So pass fewer, better-ranked chunks, put the best at the edges, and re-measure when you change models.

---

<!-- layout: bullets -->
# Rewrite the query first
- **Condense** follow-ups using chat history
- **Expand** vague queries into 2 to 4 phrasings, fuse with RRF
- **Decompose** compound questions into sub-queries
- **HyDE:** embed a hypothetical answer, not the question

???
Users type poor search queries. Condensing follow-ups is the most important rewrite in any chat product. Each rewrite costs a model call before retrieval, so use a small, fast model and skip rewriting when the message already stands alone.

---

<!-- layout: section -->
# Evaluating the two halves
Same test questions, different metrics.

???
Now the measurement. You need questions, reference answers, and the ids of the chunks that contain each answer. A hundred to three hundred real questions is a good start.

---

<!-- layout: compare -->
# Retrieval metrics versus answer metrics
## Retrieval
- **Recall@k:** share of relevant chunks in top k
- **Hit rate@k:** any relevant chunk in top k
- **MRR:** mean of 1 / rank of first hit
## Answers
- **Faithfulness:** supported claims ÷ total claims
- **Correctness:** matches the reference
- **Relevance:** answers the question asked

???
Retrieval metrics need only labelled chunk ids and no model calls. Faithfulness asks whether every claim is backed by the sources; correctness asks whether it matches the truth. An answer can be faithful to an outdated source and still be wrong.

---

<!-- layout: anim -->
# Computing recall@5 and MRR
```anim
{
  "type": "table",
  "title": "Five questions, top 5 retrieved",
  "columns": ["question", "first hit", "recall@5", "RR"],
  "frames": [
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "-", "-", "-"], ["Q3", "-", "-", "-"], ["Q4", "-", "-", "-"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [0], "caption": "Q1: hit at rank 1." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "-", "-", "-"], ["Q4", "-", "-", "-"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [1], "caption": "Q2: one of two relevant chunks, at rank 3." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "2", "1.0", "0.5"], ["Q4", "none", "0.0", "0.0"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [2, 3], "caption": "Q3 hits at rank 2; Q4 misses completely." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "2", "1.0", "0.5"], ["Q4", "none", "0.0", "0.0"], ["Q5", "1", "1.0", "1.0"], ["mean", "", "0.70", "0.567"]], "highlightRows": [5], "caption": "Means: recall@5 0.70, MRR 0.567." }
  ]
}
```

???
Each row adds one question. Recall at five counts how many relevant chunks made the top five; reciprocal rank rewards the first hit being high. MRR is lower than recall because the right chunk is often present but not first, which matters when the model reads only the top few.

---

<!-- layout: diagram -->
# Sort every failure
```mermaid
flowchart TD
    W["Wrong answer"] --> R{"Relevant chunk in top k?"}
    R -->|"No"| RF["Fix retrieval"]
    R -->|"Yes"| F{"Faithful to sources?"}
    F -->|"No"| GF["Fix generation"]
    F -->|"Yes"| CF["Fix content or label"]
```

???
The first question needs no model at all, just recall on labelled chunk ids. If the chunk was missing, it is a retrieval problem. If it was there and the answer contradicts it, it is generation. If the answer is faithful and still wrong, the source or the label is wrong.

---

<!-- layout: numbers -->
# The 66 failures, sorted (illustrative)
- **38** retrieval misses: follow-ups, codes, split tables
- **17** unfaithful answers, mostly evidence buried mid-context
- **7** faithful to an outdated chunk
- **4** wrong reference labels

???
More than half the failures were retrieval misses, and none pointed to a bigger generator as the first fix. The plan follows directly: condense follow-ups, add an exact field for codes, fix table parsing, pass five chunks instead of ten, delete orphaned chunks, and correct four labels.

---

<!-- layout: quiz -->
# The right chunk was retrieved at rank 2, but the answer contradicts it. Which half failed?
- Retrieval
- Generation (correct)
- The test set
- Ingestion

???
Retrieval did its job: the evidence was in the prompt near the top. The answer contradicted it, so the generation step failed. Fixes are the prompt rules, the number and order of chunks, or the generator model.

---

<!-- layout: recap -->
# Recap
- RAG: retrieve evidence, then generate from it
- Numbered sources, strict rules, **citations checked in code**
- Pass fewer chunks; best ones at the **edges**
- Condense follow-ups before retrieval
- Retrieval: **recall@k, MRR**; answers: **faithfulness, correctness**
- Sort failures before choosing a fix

???
That completes the retrieval module. Next module we let the model take actions: tool calling, the agent loop and the protocols that connect models to real systems.
