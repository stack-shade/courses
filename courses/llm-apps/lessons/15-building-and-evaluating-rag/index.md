---
title: "Building and evaluating RAG"
slug: "15-building-and-evaluating-rag"
number: 15
module: "retrieval"
summary: "Assemble grounded prompts with citations, rewrite queries, and measure retrieval and answer quality separately so you know which half to fix."
objectives:
  - "Assemble a grounded prompt with numbered sources and checkable citations"
  - "Measure retrieval with recall@k and MRR, and answers with faithfulness checks"
  - "Diagnose whether a bad answer came from retrieval or generation"
prerequisites: ["09-evaluating-llm-output", "14-hybrid-search-and-reranking"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks (Lewis et al., 2020)"
    url: "https://arxiv.org/abs/2005.11401"
  - title: "Lost in the Middle: How Language Models Use Long Contexts (Liu et al., 2023)"
    url: "https://arxiv.org/abs/2307.03172"
  - title: "RAGAS: Automated Evaluation of Retrieval Augmented Generation (Es et al., 2023)"
    url: "https://arxiv.org/abs/2309.15217"
  - title: "Precise Zero-Shot Dense Retrieval without Relevance Labels (HyDE, Gao et al., 2022)"
    url: "https://arxiv.org/abs/2212.10496"
  - title: "Introduction to Information Retrieval, chapter 8: Evaluation (Manning, Raghavan and Schütze)"
    url: "https://nlp.stanford.edu/IR-book/"
---

## Why this matters

Your support assistant is live. You build a test set of 300 real questions with reference answers and the ids of the chunks that contain them. The assistant gets 66 of the 300 wrong: 22% (illustrative numbers, used throughout this lesson).

The team meeting goes in circles. One person wants a bigger generation model. Another wants a new embedding model. A third wants to rewrite the prompt. All three changes cost time and money, and nobody knows which one addresses the real failures.

The way out is to stop treating the assistant as one black box. A RAG system has two halves: **retrieval** finds the evidence, and **generation** writes an answer from it. Each half can fail on its own. If you measure them separately, the 66 failures sort themselves into piles, and each pile has a different fix.

This lesson puts the pieces from the last four lessons into one pipeline, shows how to build a prompt that keeps the model grounded and makes its citations checkable, and then shows how to measure each half with numbers.

## Mental model

RAG is an open-book exam. Retrieval is finding the right pages in the book. Generation is writing the answer from those pages. A student can fail by opening the wrong pages, or by opening the right pages and then writing something the pages do not say. You grade both.

```mermaid
flowchart LR
    Q["Question"] --> W["Rewrite query"]
    W --> R["Retrieve: hybrid plus rerank"]
    R --> P["Assemble grounded prompt"]
    P --> G["Generate with citations"]
    G --> C["Check citations"]
    C --> A["Answer with sources"]
    R -.->|"grade: recall@k, MRR"| E1["Retrieval eval"]
    G -.->|"grade: faithfulness, correctness"| E2["Answer eval"]
```

Notice the two dotted lines. They measure different stages with different metrics, on the same test questions. Most RAG debugging is reading those two numbers side by side.

## From the RAG paper to the RAG pattern

### What the original paper did

The term comes from Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (2020, arXiv 2005.11401). They combined two kinds of memory:

- **Parametric memory:** what a pre-trained sequence-to-sequence model (BART) stores in its weights.
- **Non-parametric memory:** a dense vector index of Wikipedia passages, searched with a DPR bi-encoder retriever.

For each input, the retriever fetched the top passages and the generator conditioned on them. The paper describes two variants. **RAG-Sequence** uses the same retrieved passages for the whole output. **RAG-Token** can draw on a different passage for each generated token. The query encoder and the generator were fine-tuned together, while the document encoder stayed fixed so the index did not need rebuilding during training.

The paper reported strong results on open-domain question answering, and found that its generations were more specific and factual than a model without retrieval. It also showed that swapping the index for a newer Wikipedia snapshot changed the model's answers about the world without retraining. That last point is the core reason RAG is popular: you update knowledge by updating documents, not weights.

### What applications do today

Most applications today do not train anything. They use a general instruction-following model as the generator, and "augment" it by putting retrieved text into the prompt. The structure is the same: retrieve, then generate conditioned on what you retrieved.

```anim
{
  "type": "sequence",
  "title": "One RAG request, retrieval then generation",
  "participants": ["User", "App", "Retriever", "Model"],
  "messages": [
    { "from": "User", "to": "App", "label": "what about annual plans?", "caption": "A follow-up question arrives, with chat history." },
    { "from": "App", "to": "Model", "label": "rewrite as standalone query", "caption": "A small, fast model turns the follow-up into a standalone query." },
    { "from": "App", "to": "Retriever", "label": "refund policy annual plan", "caption": "The rewritten query goes to hybrid search and the reranker." },
    { "from": "Retriever", "to": "App", "label": "top 5 chunks with ids", "caption": "Five chunks come back with titles, URLs and ids." },
    { "from": "App", "to": "App", "label": "number sources [1] to [5]", "caption": "The app builds a prompt with numbered sources and rules." },
    { "from": "App", "to": "Model", "label": "grounded prompt", "caption": "The generator receives the sources and the question." },
    { "from": "Model", "to": "App", "label": "answer citing [2] and [4]", "caption": "The answer cites the sources it used." },
    { "from": "App", "to": "App", "label": "verify citations", "caption": "The app checks that every citation points to a real source." },
    { "from": "App", "to": "User", "label": "answer with linked sources", "caption": "The user sees the answer with clickable sources." }
  ]
}
```

Notice that the model is called twice: once to rewrite the query and once to answer. The app, not the model, decides what is retrieved and what the model sees. That makes retrieval a normal, testable piece of software.

## Assembling a grounded prompt

### The parts

A grounded prompt has four parts:

1. **Rules.** Answer only from the sources. Cite every claim. Say you do not know when the sources do not answer the question.
2. **Sources.** Each retrieved chunk with a short number, its title and its URL, so citations can be mapped back.
3. **Conversation context**, if any, kept short.
4. **The question.**

```python
import re

def build_prompt(question: str, chunks: list[dict]) -> str:
    """Number each retrieved chunk so the model can cite it as [n]."""
    sources = "\n\n".join(
        f"[{i}] {c['title']} ({c['url']})\n{c['text']}"
        for i, c in enumerate(chunks, start=1)
    )
    return (
        "Answer the question using only the sources below.\n"
        "Cite every claim with its source number, like [2].\n"
        "If the sources do not contain the answer, say you do not know.\n\n"
        f"Sources:\n{sources}\n\nQuestion: {question}"
    )

def check_citations(answer: str, n_sources: int) -> list[int]:
    """Return cited numbers that do not match any source."""
    cited = {int(m) for m in re.findall(r"\[(\d+)\]", answer)}
    return sorted(c for c in cited if not 1 <= c <= n_sources)

print(check_citations("Yes, within 14 days [1]. See also [3].", n_sources=1))  # [3]
```

Short numeric ids are easier for a model to copy correctly than long URLs. The app maps `[2]` back to the real URL when it renders the answer. A citation to a source that does not exist is a cheap, reliable signal of a bad answer. You can go further and check that each cited source actually contains the claim, which is the faithfulness check described below.

### How many chunks, and in what order

More chunks raise the chance that the answer is somewhere in the prompt. They also add cost, latency and distraction.

Liu et al., "Lost in the Middle" (2023, arXiv 2307.03172), tested this directly. In multi-document question answering, they placed the one document containing the answer at different positions among distractors. Accuracy was highest when the relevant document was at the beginning or the end of the context and dropped when it was in the middle, a U-shaped curve. They saw this across several models, including ones built for long contexts. In some settings, accuracy with the answer in the middle was worse than with no documents at all.

What to do with that:

- **Pass fewer, better chunks.** A good reranker and five chunks often beat twenty unranked chunks.
- **Put the best chunks at the edges.** If you pass many chunks, put the highest-ranked first and consider placing the next best last, rather than in plain rank order down the middle.
- **Measure, do not assume.** Models change. Re-run your eval with 3, 5, 10 and 20 chunks.

### Budget the tokens

Assume an illustrative context budget for one request:

| Part | Tokens |
|---|---|
| Rules and format instructions | 300 |
| 5 chunks × 400 tokens plus headers | 2,100 |
| Recent conversation, summarised | 500 |
| Question | 50 |
| **Input total** | **2,950** |
| Reserved for the answer | 600 |

At a hypothetical $3 per million input tokens and $15 per million output tokens, one request costs 2,950 × 3 / 1,000,000 + 600 × 15 / 1,000,000 ≈ $0.0089 + $0.0090 = $0.0179 if the answer uses its full reserve. Doubling to 10 chunks adds about 2,100 input tokens, or $0.0063 per request. Whether that is worth it is a question for your eval set.

## Query rewriting

What the user types is often a poor search query.

### Common rewrites

- **Condense follow-ups.** "What about annual plans?" means nothing on its own. A small, fast model rewrites it, using the chat history, into "refund policy for annual plans". This is the most important rewrite in any chat interface.
- **Expand into several queries.** Generate two to four phrasings, retrieve for each, and merge the lists with RRF (lesson 14). This helps vague questions, at the cost of more retrieval calls.
- **Decompose.** "Compare the storage limits of the Pro and Team plans" becomes two lookups, one per plan.
- **Hypothetical answers (HyDE).** Gao et al. (2022) proposed asking a model to write a plausible answer and embedding *that*, because a fake answer often looks more like the real documents than the question does. It can help when queries and documents are phrased very differently. It costs a generation call, and the fake answer can pull retrieval toward wrong facts.

```mermaid
flowchart TD
    U["User message plus history"] --> F{"Follow-up?"}
    F -->|"Yes"| C["Condense to standalone query"]
    F -->|"No"| M{"Compound question?"}
    C --> M
    M -->|"Yes"| D["Split into sub-queries"]
    M -->|"No"| S["Single query"]
    D --> R["Retrieve each, fuse with RRF"]
    S --> R
```

Notice that each rewrite adds a model call before retrieval can start. A small, fast model keeps the delay low, and you can skip rewriting entirely when the message has no history and is already a full question.

## Evaluating retrieval and answers separately

### The test set

You need questions, reference answers, and, for retrieval, the ids of the chunks (or documents) that contain the answer. Start with 100 to 300 real questions from logs. Label the relevant chunks by hand, or have a model propose them and a person confirm. Keep the set versioned, as in lesson 10.

### Retrieval metrics

- **Recall@k:** the fraction of a question's relevant chunks that appear in the top k. Averaged over questions. If the answer needs two chunks and only one is retrieved, recall is 0.5.
- **Hit rate@k:** the fraction of questions with at least one relevant chunk in the top k. Some tools call this recall@k too, so check definitions.
- **Reciprocal rank:** 1 divided by the rank of the first relevant chunk, or 0 if none is retrieved. **MRR** (mean reciprocal rank) averages it. MRR rewards putting the right chunk first, which matters when the model only sees a few.

```python
def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    """Fraction of the relevant ids that appear in the top k."""
    return len(set(retrieved[:k]) & relevant) / len(relevant)

def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    """1 / rank of the first relevant id, or 0 if none was retrieved."""
    for rank, doc_id in enumerate(retrieved, start=1):
        if doc_id in relevant:
            return 1.0 / rank
    return 0.0
```

### Answer metrics

- **Faithfulness** (also called groundedness): is every claim in the answer supported by the retrieved sources? Split the answer into individual claims, check each against the sources, and report supported claims divided by total claims. The RAGAS paper (Es et al., 2023) defines faithfulness this way and uses a model to do the splitting and checking. An answer with 5 claims of which 4 are supported scores 0.8.
- **Answer correctness:** does the answer match the reference? Use exact checks where you can, and a rubric judged by a model or a person where you cannot.
- **Answer relevance:** does the answer address the question that was asked, rather than a neighbouring one?

Faithfulness and correctness are different. An answer can be faithful to an outdated source and still be wrong. An answer can be correct from the model's own memory and still be unfaithful, which is a problem because nobody can verify it from the cited sources.

Model-based judges need the same care as in lesson 9: a clear rubric, a sample checked by people, and agreement measured before you trust the numbers.

### Diagnosing a failure

| Relevant chunk retrieved? | Answer faithful to sources? | Answer correct? | Diagnosis | Where to fix |
|---|---|---|---|---|
| No | n/a | No | Retrieval miss | Chunking, hybrid search, query rewriting, reranker |
| No | Yes, says "I don't know" | No | Correct abstention after a retrieval miss | Retrieval |
| Yes | No | No | Generation ignored or contradicted the sources | Prompt, chunk count and order, generator model |
| Yes | Yes | No | Source is wrong or outdated, or reference is wrong | Content, ingestion sync, test set |
| Yes | Yes | Yes | Working | Nothing |

```mermaid
flowchart TD
    W["Wrong answer"] --> R{"Relevant chunk in top k?"}
    R -->|"No"| RF["Fix retrieval"]
    R -->|"Yes"| F{"Answer faithful to sources?"}
    F -->|"No"| GF["Fix generation: prompt, chunk order, model"]
    F -->|"Yes"| S{"Source current and correct?"}
    S -->|"No"| CF["Fix content or sync"]
    S -->|"Yes"| LF["Check the reference label"]
```

Notice that the first question alone splits the failures into two families. You can answer it with no model calls at all, from recall@k on your labelled chunk ids.

## Worked example

Start small: five test questions, each with labelled relevant chunks, and the retriever's top 5 for each.

| Question | Relevant chunks | Top 5 retrieved | First relevant rank | Recall@5 | Reciprocal rank |
|---|---|---|---|---|---|
| Q1 | a | a, x, y, z, w | 1 | 1.0 | 1.0 |
| Q2 | b, c | x, y, b, z, w | 3 | 0.5 | 0.333 |
| Q3 | d | x, d, y, z, w | 2 | 1.0 | 0.5 |
| Q4 | e | x, y, z, w, v | none | 0.0 | 0.0 |
| Q5 | f, g | f, x, y, g, w | 1 | 1.0 | 1.0 |

```anim
{
  "type": "table",
  "title": "Computing recall@5 and MRR over five questions",
  "columns": ["question", "first hit", "recall@5", "RR"],
  "frames": [
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "-", "-", "-"], ["Q3", "-", "-", "-"], ["Q4", "-", "-", "-"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [0], "caption": "Q1: the only relevant chunk is first, so recall 1.0 and RR 1.0." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "-", "-", "-"], ["Q4", "-", "-", "-"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [1], "caption": "Q2: one of two relevant chunks found, at rank 3." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "2", "1.0", "0.5"], ["Q4", "none", "0.0", "0.0"], ["Q5", "-", "-", "-"], ["mean", "", "-", "-"]], "highlightRows": [2, 3], "caption": "Q3 hits at rank 2. Q4 misses entirely and scores zero on both." },
    { "rows": [["Q1", "1", "1.0", "1.0"], ["Q2", "3", "0.5", "0.333"], ["Q3", "2", "1.0", "0.5"], ["Q4", "none", "0.0", "0.0"], ["Q5", "1", "1.0", "1.0"], ["mean", "", "0.70", "0.567"]], "highlightRows": [5], "caption": "Q5 finds both chunks. Means: recall@5 is 0.70, MRR is 0.567." }
  ]
}
```

Notice that MRR is lower than recall@5. The right chunks are often present but not first. If the generator only reads the top two chunks, Q2's answer is lost even though recall@5 counts it as half found. Recall@1 here is (1 + 0 + 0 + 0 + 0.5) / 5 = 0.30, and hit rate@5 is 4 / 5 = 0.80.

Now scale up to the 300-question set from the opening, with 66 wrong answers. You run the retrieval metrics and a faithfulness judge (validated on 50 hand-checked answers) and sort the failures by the diagnosis table:

- **38 retrieval misses.** No relevant chunk in the top 5. Reading them, 15 are follow-up questions sent to search without context, 12 involve product codes, and 11 involve tables split from their headers.
- **17 unfaithful answers.** The right chunk was retrieved, but the answer added or contradicted details. In 10 of these, the relevant chunk was in positions 3 to 8 of 10 chunks passed.
- **7 faithful but wrong.** The answer matched an outdated chunk that the sync job never deleted.
- **4 reference errors.** The test set itself was wrong. Fix the labels.

Now the plan writes itself, in order of size: add query condensing for follow-ups and an exact field for codes (lessons 14 and 15), fix table parsing (lesson 12), cut the passed chunks from 10 to 5 after reranking, delete orphaned chunks in the sync job (lesson 12), and correct four labels. Not one of the 66 failures pointed at a bigger generation model as the first fix.

After the changes, you re-run all 300 questions. Every metric is compared with the previous run, and the run is stored with the prompt, model and index versions so the next change can be compared with this one.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Few chunks (3 to 5) after reranking | Cheaper, less distraction, better use of position | Misses answers spread over many chunks | A good reranker and focused questions |
| Many chunks (10 to 20) | Higher chance the answer is present | Cost, latency, lost-in-the-middle effects | Broad questions; models proven on your eval |
| Query condensing | Follow-ups become searchable | One extra small-model call | Any chat interface |
| Multi-query expansion | Better recall on vague questions | Several retrieval calls, fusion | Short or ambiguous queries |
| Strict "only from sources" rules | Faithful, verifiable answers | More "I don't know" answers | Support, legal, medical, policy content |
| Model-judged faithfulness | Scales to thousands of answers | Judge errors, cost | After validating the judge on human labels |

Failure modes to plan for:

- **Confident answers from the wrong chunks.** Retrieval missed, and the model wrote a fluent answer from neighbours. Track recall@k and make abstention acceptable.
- **Citation laundering.** The answer cites a real source that does not support the claim. Check faithfulness, not just that citations exist.
- **Buried evidence.** The right chunk is retrieved but sits mid-context and is ignored. Pass fewer chunks and put the best at the edges.
- **Stale truth.** The answer is faithful to an outdated chunk. Fix ingestion sync, and show source dates to users.
- **Prompt injection through documents.** A retrieved document contains instructions aimed at the model. Treat retrieved text as data, not instructions; lesson 23 covers defences.

## Common mistakes

- **Evaluating only the final answer:** you cannot tell retrieval failures from generation failures. Label relevant chunks and track recall@k next to answer quality.
- **Upgrading the generator first:** most failures in many systems are retrieval misses that a better model cannot fix. Sort failures before you spend.
- **Passing as many chunks as fit:** cost rises and evidence gets lost in the middle. Rerank and pass a few.
- **Sending follow-up questions to search unchanged:** "what about that one?" retrieves noise. Condense with the chat history first.
- **Trusting a model judge without checking it:** judge errors become your metric's errors. Validate on a human-labelled sample.
- **Accepting citations without verifying them:** the model can cite a source that does not exist or does not say what it claims. Check ids, and sample-check support.

## In an interview

The prompt is usually "design a question-answering assistant over our documents" or "our RAG answers are wrong 20% of the time; what do you do?". A strong answer describes the pipeline (ingest, hybrid retrieval, rerank, grounded prompt with numbered sources, citation checks), then spends most of its time on evaluation: a labelled set with relevant chunk ids, recall@k and MRR for retrieval, faithfulness and correctness for answers, and a diagnosis that sorts failures before choosing fixes. Mentioning lost in the middle and query condensing shows practical experience.

Likely follow-ups:

- **"How do you know whether retrieval or generation is the problem?"** Check whether a relevant chunk was in the top k. If not, it is retrieval. If yes and the answer contradicts it, it is generation.
- **"How do you measure faithfulness at scale?"** Split answers into claims and have a model check each against the cited sources, after validating that judge against human labels on a sample.
- **"What do you do when the answer is not in the documents?"** Instruct the model to say so, make that an acceptable outcome in the eval rubric, and track how often it happens as a content-gap signal.

## Practice

1. For one question the relevant chunks are {p, q, r}. The top 5 retrieved are s, q, t, p, u. Compute recall@3, recall@5 and the reciprocal rank.

> [!TIP]
> **Answer:** Top 3 are s, q, t, which contain one relevant chunk (q), so recall@3 = 1/3 ≈ 0.33. Top 5 contain q and p, so recall@5 = 2/3 ≈ 0.67. The first relevant chunk is q at rank 2, so the reciprocal rank is 0.5.

2. An answer makes 6 claims. The cited sources support 4 of them, contradict 1, and say nothing about 1. What is its faithfulness score, and what would you change if this pattern were common?

> [!TIP]
> **Answer:** 4 / 6 ≈ 0.67. Both the contradicted and the unsupported claim count against it. If common, tighten the rules (answer only from sources, cite every claim), pass fewer and better-ranked chunks, and check that the relevant chunk is not buried mid-context.

3. A conversation goes: "What does the Pro plan cost?" then "And does it include SSO?". The second message retrieves articles about SSO setup for all plans, and the answer is wrong. What happened, and what is the fix?

> [!TIP]
> **Answer:** The follow-up was sent to search without its context, so "it" (the Pro plan) was lost. Condense the follow-up with the chat history into a standalone query such as "Does the Pro plan include SSO?" before retrieval.

## Recap

- RAG retrieves evidence and then generates an answer conditioned on it; the original paper (Lewis et al., 2020) paired a DPR retriever with a BART generator.
- Updating documents updates knowledge, without retraining.
- A grounded prompt has rules, numbered sources, short context and the question; check citations in code.
- Lost in the middle: models use evidence at the start and end of the context best, so pass fewer chunks and place the best at the edges.
- Rewrite follow-ups into standalone queries before retrieval.
- Measure retrieval with recall@k and MRR, and answers with faithfulness and correctness, on the same labelled set.
- Sort failures into retrieval misses, generation errors, stale sources and label errors before choosing a fix.

## Further reading

- [Retrieval-Augmented Generation (Lewis et al.)](https://arxiv.org/abs/2005.11401): the original RAG model, RAG-Sequence and RAG-Token, and index swapping.
- [Lost in the Middle (Liu et al.)](https://arxiv.org/abs/2307.03172): how answer position in the context changes accuracy.
- [RAGAS (Es et al.)](https://arxiv.org/abs/2309.15217): reference-free metrics for faithfulness, answer relevance and context relevance.
- [HyDE (Gao et al.)](https://arxiv.org/abs/2212.10496): retrieving with a generated hypothetical answer.
- [Introduction to Information Retrieval (Manning, Raghavan and Schütze)](https://nlp.stanford.edu/IR-book/): chapter 8 covers retrieval evaluation, including recall and ranked metrics.
