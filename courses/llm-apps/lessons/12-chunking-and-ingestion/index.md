---
title: "Chunking and ingestion"
slug: "12-chunking-and-ingestion"
number: 12
module: "retrieval"
summary: "Turn raw documents into clean, well-sized, well-labelled chunks, and keep the index in sync as those documents change."
objectives:
  - "Build an ingestion pipeline from raw documents to embedded chunks"
  - "Choose chunk size, overlap and boundaries, and compute their cost"
  - "Keep an index in sync as documents are edited, moved and deleted"
prerequisites: ["11-embeddings-and-similarity"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Dense Passage Retrieval for Open-Domain Question Answering (Karpukhin et al., 2020)"
    url: "https://arxiv.org/abs/2004.04906"
  - title: "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks (Lewis et al., 2020)"
    url: "https://arxiv.org/abs/2005.11401"
  - title: "Dense X Retrieval: What Retrieval Granularity Should We Use? (Chen et al., 2023)"
    url: "https://arxiv.org/abs/2312.06648"
  - title: "Introducing Contextual Retrieval (Anthropic engineering post)"
    url: "https://www.anthropic.com/research/contextual-retrieval"
---

## Why this matters

Your company has a 300-page product manual. It is about 150,000 tokens. Support wants an assistant that answers questions from it.

The simplest plan is to paste the whole manual into every request. At a hypothetical $3 per million input tokens, that is 150,000 × $3 / 1,000,000 = $0.45 per question. At 10,000 questions a day, it is $4,500 a day, before the answer is even generated. Every request also waits for the model to read 150,000 tokens, and lesson 15 shows that models use long contexts unevenly.

The opposite plan is one embedding per document. Then the manual is one vector, a blurry average of 300 pages, and every question matches it about equally well.

The working plan sits between: split the manual into **chunks** of a few hundred tokens, embed each chunk, and retrieve the five best per question. Five chunks of 500 tokens is 2,500 tokens, or $0.0075 per question at the same hypothetical price, 60 times cheaper.

But the split decides what the model can see. Cut a table away from its header and the numbers lose their meaning. Cut a warning from the step it applies to and the assistant gives unsafe advice. And when the refund policy changes next month, an old chunk that still says "30 days" will keep being retrieved unless your pipeline deletes it. This lesson is about getting those details right.

## Mental model

Think of ingestion as a factory line. Raw documents go in one end. Clean, labelled, embedded chunks come out the other and land in an index. A second loop watches the sources and sends only changed documents back through the line.

```mermaid
flowchart LR
    S["Sources"] --> L["Load"]
    L --> P["Parse to text and structure"]
    P --> C["Clean"]
    C --> K["Chunk"]
    K --> M["Attach metadata"]
    M --> E["Embed"]
    E --> I[("Index")]
    S -.->|"changed or deleted"| W["Sync job"]
    W -.-> L
    W -.->|"delete stale chunks"| I
```

Notice two things. Most quality problems start upstream of the embedding model, at parsing and chunking. And the dotted loop is not optional. An index that is built once and never synced drifts away from the truth within weeks.

## Parsing: garbage in, confident garbage out

Before you can chunk text you need text. That sounds trivial and is where many pipelines quietly fail.

### Common source formats and their traps

- **PDF.** A PDF stores positioned characters, not paragraphs. A naive extractor can merge two columns line by line, repeat the page header on every page, split words at line ends with hyphens and turn a table into a stream of loose numbers. Scanned PDFs contain images and need optical character recognition (OCR) first.
- **HTML.** The useful article is wrapped in navigation, cookie banners, footers and "related posts". If you embed all of it, every page shares the same boilerplate and looks similar to every other.
- **Office documents and slides.** Speaker notes, comments and tracked changes may or may not be wanted. Decide explicitly.
- **Tables and spreadsheets.** A row like "Pro | 25 | 10 GB" means nothing without the header "Plan | Seats | Storage".
- **Code.** Splitting in the middle of a function separates the signature from the body.

### Keep structure, not only text

A good parser outputs more than a string. It keeps the heading path ("Billing > Refunds > Annual plans"), the page number, list and table boundaries, and code blocks. You will use that structure twice: to choose chunk boundaries, and as metadata for filtering and citations.

> [!TIP]
> Look at your parsed output before you tune anything else. Print 20 random parsed pages and read them. If a human cannot follow the text, neither can the embedding model or the generator.

### Clean, but do not over-clean

Remove repeated headers and footers, navigation and boilerplate. Fix hyphenation at line breaks. Normalise whitespace and Unicode. Do *not* strip things that carry meaning: units, version numbers, error codes, and the words "not" and "only". Lesson 11 showed that embeddings already blur those. Cleaning should not finish the job.

## Chunk size and overlap

A chunk is the unit you embed, retrieve and show the model. Its size sets a trade-off that no single number wins.

### The trade-off

Small chunks (say 100 to 200 tokens) give precise vectors. A question about one setting matches the one paragraph about that setting. But a small chunk may lack the context needed to answer: the paragraph says "set it to 30" and the subject of "it" was two paragraphs earlier.

Large chunks (say 1,000 tokens or more) carry full context, but their vectors average several ideas and match specific questions less sharply. Each retrieved chunk also uses more of the prompt, so you can afford fewer of them.

Most embedding models also have a maximum input length. Text past that limit is truncated, often silently. Count tokens with the embedding model's own tokenizer, not with words or characters, and keep chunks under its limit.

For reference, Dense Passage Retrieval (Karpukhin et al., 2020) split Wikipedia into 100-word passages, and the original RAG paper (Lewis et al., 2020) reused that kind of index. Many production systems start somewhere between 200 and 800 tokens and tune from there with an eval set. Treat any default as a starting point, not an answer.

### Overlap

**Overlap** repeats the last few tokens of one chunk at the start of the next. If a key sentence falls on a boundary, at least one chunk contains it whole. The price is duplicated storage and embedding cost, and duplicate near-identical results at query time.

The arithmetic for fixed windows: with chunk size *S*, overlap *O* and document length *L* tokens, the window moves forward by a **stride** of *S − O*, and the number of chunks is:

```text
chunks = ceil((L − O) / (S − O))
```

For a 10,000-token document with *S* = 512 and *O* = 64, the stride is 448 and the count is ceil(9,936 / 448) = ceil(22.18) = 23 chunks. You embed 23 × 512 = 11,776 token slots for 10,000 tokens of content, about 18% more, and the last chunk holds only 144 tokens.

```python
def chunk_tokens(tokens: list[str], size: int, overlap: int) -> list[list[str]]:
    """Split a token list into windows of `size` that share `overlap` tokens."""
    if not 0 <= overlap < size:
        raise ValueError("need 0 <= overlap < size")
    step = size - overlap
    chunks = []
    for start in range(0, len(tokens), step):
        chunks.append(tokens[start:start + size])
        if start + size >= len(tokens):
            break
    return chunks

tokens = [f"t{i}" for i in range(10_000)]
chunks = chunk_tokens(tokens, size=512, overlap=64)
print(len(chunks), len(chunks[-1]))           # 23 144
print(chunks[0][-64:] == chunks[1][:64])      # True
```

Here is the same idea at a size you can see: 12 sentences, windows of 4 sentences, overlap of 1.

```anim
{
  "type": "array",
  "title": "Windows of 4 sentences with 1 sentence of overlap",
  "frames": [
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "caption": "A document of 12 sentences, before chunking." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 0, "end": 3 }, "highlight": [0, 1, 2, 3], "caption": "Chunk 1 covers S1 to S4." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 3, "end": 6 }, "highlight": [3, 4, 5, 6], "done": [0, 1, 2], "caption": "The window moves by a stride of 3, so chunk 2 repeats S4." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 6, "end": 9 }, "highlight": [6, 7, 8, 9], "done": [0, 1, 2, 3, 4, 5], "caption": "Chunk 3 covers S7 to S10 and repeats S7." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 9, "end": 11 }, "highlight": [9, 10, 11], "done": [0, 1, 2, 3, 4, 5, 6, 7, 8], "caption": "The last chunk holds only S10 to S12: three sentences." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "done": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], "caption": "Four chunks, 15 sentence slots for 12 sentences: 25% duplication." }
  ]
}
```

Notice that the boundary sentences S4, S7 and S10 each appear in two chunks, and the final chunk is short. Both effects are normal. With ceil((12 − 1) / 3) = 4 chunks, the formula agrees with the picture.

| Chunk size | Precision of match | Context per chunk | Chunks per 2,500-token prompt | Typical fit |
|---|---|---|---|---|
| About 128 tokens | High | Low; pronouns lose their subject | About 19 | FAQs, short definitions |
| About 512 tokens | Medium | Medium | About 5 | Manuals, articles, policies |
| About 1,024 tokens | Lower | High | About 2 | Long reasoning, legal clauses |

## Choosing boundaries

Fixed windows ignore the text. Better pipelines cut where the author already cut.

### Strategies, from simple to involved

- **Fixed-size windows.** Every *S* tokens with overlap *O*. Simple and predictable. Cuts through sentences, tables and code.
- **Recursive splitting.** Try to split on the strongest separator first (blank lines between sections), and only if a piece is still too big fall back to weaker ones (paragraphs, then sentences, then words). Pieces respect natural breaks most of the time.
- **Structure-aware splitting.** Use the parsed structure: one chunk per section or subsection, splitting large sections further and merging tiny ones. Keep tables whole with their header, and code blocks whole with their function signature.
- **Semantic splitting.** Embed consecutive sentences and start a new chunk where similarity between neighbours drops. This finds topic shifts in unstructured text, at the cost of an extra embedding pass.
- **Proposition-level units.** Chen et al. (2023) in "Dense X Retrieval" used a model to rewrite passages into short, self-contained factual statements and found that retrieving at that granularity helped on several open-domain question-answering tasks. It costs a model call per passage at ingestion.

```mermaid
flowchart TD
    D["Parsed document"] --> H{"Has headings?"}
    H -->|"Yes"| S["Split by section"]
    H -->|"No"| R["Recursive split: paragraph, sentence"]
    S --> B{"Section over size limit?"}
    B -->|"Yes"| R
    B -->|"No"| T{"Under minimum size?"}
    T -->|"Yes"| G["Merge with neighbour"]
    T -->|"No"| O["Emit chunk"]
    R --> O
    G --> O
```

Notice that structure comes first and fixed sizes are only the fallback. The size limits still apply, because the embedding model's input limit and your prompt budget do not care how the author formatted the document.

### Give every chunk its context

A chunk that says "This limit is 25 per month" is useless out of place. Which limit? For which plan? Two techniques put the context back:

- **Contextual headers.** Prepend the document title and heading path to the chunk text before embedding, for example "Pricing guide > Pro plan > API limits". It is cheap and often helps both retrieval and the final answer.
- **Generated context.** Ask a model to write one or two sentences that situate the chunk within the whole document, and prepend that. Anthropic's "Contextual Retrieval" engineering post describes this approach and reports fewer retrieval failures in its tests. It costs one model call per chunk at ingestion, which prompt caching of the shared document can reduce.

### Small to big

You can also decouple what you *match* from what you *show*. Embed small chunks, around 128 to 256 tokens, for precise matching, but store a pointer to a larger **parent** section. At query time, retrieve the small chunks and pass their parent sections to the model. This is often called parent-child or small-to-big retrieval. You get sharp matching and full context, at the cost of a second lookup and more prompt tokens per hit. Remove duplicate parents when two children of the same section are both retrieved.

## Metadata and keeping the index fresh

### What to store with each chunk

Every chunk should carry enough metadata to filter it, cite it, secure it and replace it.

| Field | Example | Used for |
|---|---|---|
| `doc_id` | `manual-v7` | Grouping, deleting a whole document |
| `chunk_id` | `manual-v7#s4.2#0` | Upserts and deletes |
| `source_url`, `title`, `heading_path` | `Billing > Refunds` | Citations, contextual headers |
| `updated_at` | `2026-10-02` | Freshness filters and ranking |
| `acl` or `tenant_id` | `team:support` | Access control at query time |
| `content_hash` | SHA-256 of chunk text | Skipping unchanged chunks |
| `embed_model` | model id and version | Refusing mixed-model queries |

The `acl` field deserves emphasis. If a user cannot open a document, retrieval must not return its chunks, because the model will happily quote them. Copy permissions in at ingestion and filter on them in every query.

### Syncing changes

Documents are edited, moved and deleted. A sync job compares the source with the index and does the minimum work.

```mermaid
sequenceDiagram
    participant S as Source system
    participant J as Sync job
    participant X as Index
    S->>J: doc changed (event or scheduled scan)
    J->>J: parse and re-chunk the doc
    J->>X: fetch stored chunk ids and hashes
    J->>X: upsert chunks whose hash changed
    J->>X: delete chunk ids no longer produced
    S->>J: doc deleted
    J->>X: delete all chunks with this doc_id
```

Notice the delete steps. Upserting the new chunks is not enough: if a section shrank from 5 chunks to 3, chunks 4 and 5 still exist and still say the old thing.

```python
import hashlib

def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def plan_sync(doc_id: str, new_chunks: list[str], stored: dict[str, str]):
    """Compare new chunk texts with stored {chunk_id: hash} for one document."""
    wanted = {f"{doc_id}#{i}": content_hash(t) for i, t in enumerate(new_chunks)}
    to_upsert = [cid for cid, h in wanted.items() if stored.get(cid) != h]
    to_delete = [cid for cid in stored if cid not in wanted]
    return to_upsert, to_delete

stored = {"faq#0": content_hash("Intro"), "faq#1": content_hash("Old refund rule"),
          "faq#2": content_hash("Contact us")}
print(plan_sync("faq", ["Intro", "New refund rule"], stored))
# (['faq#1'], ['faq#2'])
```

One weakness: these chunk ids are positions. Insert a paragraph near the top and every later chunk shifts by one, so every later hash changes and the whole document is re-embedded. Ids built from the heading path (`faq#refunds#0`) limit the churn to the section that changed.

### Re-embedding after a model change

Changing the embedding model invalidates every vector (lesson 11). Do it like a blue-green deploy: build a second index with the new model in the background, run your eval set against both, then switch reads to the new index and delete the old one. Keep the parsed and chunked text in storage so that re-embedding does not mean re-parsing.

```anim
{
  "type": "graph",
  "title": "One edited document through the sync job",
  "nodes": [
    { "id": "src", "label": "Source", "col": 0, "row": 1 },
    { "id": "job", "label": "Sync job", "col": 1, "row": 1 },
    { "id": "chunk", "label": "Chunker", "col": 2, "row": 0 },
    { "id": "emb", "label": "Embedder", "col": 3, "row": 0 },
    { "id": "idx", "label": "Index", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "src", "to": "job", "label": "changed" },
    { "from": "job", "to": "chunk" },
    { "from": "chunk", "to": "emb", "label": "1 new hash" },
    { "from": "emb", "to": "idx", "label": "upsert" },
    { "from": "job", "to": "idx", "label": "delete" }
  ],
  "frames": [
    { "active": ["src", "job"], "edges": [["src", "job"]], "caption": "The source reports that the FAQ changed." },
    { "active": ["job", "chunk"], "edges": [["job", "chunk"]], "status": { "chunk": "2 chunks" }, "caption": "Re-chunking yields 2 chunks where there were 3." },
    { "active": ["chunk", "emb"], "edges": [["chunk", "emb"]], "status": { "emb": "1 to embed" }, "caption": "Only the chunk whose hash changed is embedded." },
    { "active": ["emb", "idx"], "edges": [["emb", "idx"]], "status": { "idx": "upserted" }, "caption": "The new refund rule replaces the old one." },
    { "active": ["job", "idx"], "edges": [["job", "idx"]], "status": { "idx": "faq#2 gone" }, "caption": "The orphaned third chunk is deleted, so no stale text remains." }
  ]
}
```

Notice that the delete arrow comes straight from the sync job, not through the embedder. Deletes need no model call, and they are the step most often forgotten.

## Worked example

You are ingesting the support knowledge base for a software product. Assumptions (illustrative):

- 20,000 documents, averaging 10,000 tokens each: 200 million tokens in total.
- Fixed windows of 512 tokens with 64 tokens of overlap, after structure-aware splitting (we use the fixed-window count as an upper bound).
- Embedding model: 1,024 dimensions, float32. Hypothetical price $0.05 per million tokens.
- About 2% of documents change each week.

**Step 1: chunk count.** Each document yields ceil((10,000 − 64) / 448) = 23 chunks. 20,000 × 23 = 460,000 chunks.

**Step 2: tokens to embed.** 460,000 × 512 = 235,520,000 token slots (the last chunk of each document is shorter, so this is an upper bound). At the hypothetical price, 235.52 × $0.05 ≈ $11.78 for the initial build. Adding contextual headers of about 20 tokens per chunk adds 460,000 × 20 = 9.2 million tokens, another $0.46.

**Step 3: vector storage.** 1,024 × 4 bytes = 4,096 bytes per vector. 460,000 × 4,096 = 1,884,160,000 bytes, about 1.9 GB of raw vectors, plus the chunk text and metadata (roughly 2 KB of text per 512-token chunk, so about another 0.9 GB).

**Step 4: weekly sync.** 2% of 20,000 is 400 changed documents. With hash-based diffing and section-based chunk ids, suppose an average of 4 of the 23 chunks change per edited document. That is 1,600 chunks, or 1,600 × 512 ≈ 0.82 million tokens, about $0.04 a week. Without hashing you would re-embed all 400 × 23 = 9,200 chunks. Either is cheap here. The real cost of skipping the diff is not money but stale chunks, if you also skip the deletes.

**Step 5: a quality check.** You sample 50 retrieved chunks for real questions and find that 9 of them are table fragments with no header row, so answers about plan limits are wrong. You change the parser to repeat the table header in each chunk that contains table rows, re-run ingestion for the 1,200 documents that contain tables, and re-run your eval set. This kind of fix usually matters more than tuning the chunk size from 512 to 400.

**Step 6: an embedding model upgrade.** You build a second index with the new model from the stored chunk text: 235.52 million tokens again, about $11.78 at the same hypothetical price. Both indexes stay live while you compare recall@5 on 300 labelled questions. You switch only when the new index wins.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Fixed windows with overlap | Simple, predictable size and cost | Cuts sentences, tables and code | Unstructured text, first prototype |
| Recursive splitting | Respects paragraphs and sentences | Uneven sizes | General prose |
| Structure-aware splitting | Chunks match sections; good citations | Needs a good parser per format | Manuals, docs sites, wikis, code |
| Semantic splitting | Finds topic shifts without headings | Extra embedding pass, tuning | Transcripts, long unstructured text |
| Generated context per chunk | Chunks understandable out of place | One model call per chunk at ingestion | Chunks often depend on document context |
| Small-to-big retrieval | Precise match, full context shown | Two lookups, more prompt tokens | Answers need surrounding text |

Failure modes to plan for:

- **Stale chunks.** Upserts without deletes leave old text that the model keeps quoting. Delete chunk ids that the latest ingestion no longer produces.
- **Silent truncation.** Chunks longer than the embedding model's input limit lose their tail without an error. Count with the model's tokenizer and enforce a limit.
- **Permission leaks.** Chunks from a restricted document retrieved for any user. Store access metadata and filter on it in every query.
- **Boilerplate matches.** Navigation and footer text embedded with every page makes unrelated pages look alike. Strip boilerplate during parsing.
- **Mixed-model index.** A partial re-embed leaves two kinds of vectors in one index. Build a new index and switch atomically.

## Common mistakes

- **Tuning chunk size before checking the parser:** a 512 versus 400 token debate is pointless if tables come out as loose numbers. Read parsed output first.
- **Counting words or characters instead of tokens:** chunks overflow the embedding model's limit and are truncated. Use the embedding model's tokenizer.
- **Upserting without deleting:** shrunk or removed sections stay in the index forever. Diff the chunk ids and delete orphans.
- **Dropping headings and titles:** a chunk that says "this limit" with no subject cannot be matched or understood. Prepend the title and heading path.
- **Forgetting access control at ingestion:** retrieval will surface documents a user cannot open. Copy permissions into chunk metadata.
- **Throwing away the parsed text:** a model upgrade then means re-parsing every source. Store chunk text separately from vectors.

## In an interview

This topic comes up as "how would you get our documents into a RAG system?" or "the assistant quotes an old policy; why?" A strong answer walks the pipeline: parse with structure, clean boilerplate, split on structure with a size limit and modest overlap, prepend titles and heading paths, attach metadata including access control and content hashes, embed, and upsert. Then it covers sync: change detection, hash diffs, deletes of orphaned chunks, and blue-green re-embedding for model upgrades. It ends with "and I would pick the chunk size with an eval set, not by intuition".

Likely follow-ups:

- **"What chunk size would you use?"** Start around 300 to 600 tokens with 10 to 15% overlap, structure-aware, then compare a few sizes on labelled questions using recall@k.
- **"How do you handle a document that is deleted at the source?"** The sync job receives the deletion (event or scan) and deletes every chunk with that `doc_id`, and the index should never be the only record of what exists.
- **"How do you handle tables?"** Keep each table whole when it fits; otherwise split by rows and repeat the header row in every piece.

## Practice

1. A 6,000-token document is chunked with size 400 and overlap 50. How many chunks are produced, how many tokens are in the last one, and what is the duplication overhead?

> [!TIP]
> **Answer:** The stride is 350. Chunks = ceil((6,000 − 50) / 350) = ceil(17.0) = 17. The 17th chunk starts at 16 × 350 = 5,600 and holds 400 tokens, ending exactly at 6,000. Token slots = 17 × 400 = 6,800, so overhead is 800 / 6,000 ≈ 13%.

2. A section shrinks from 5 chunks to 3 after an edit. Your pipeline re-chunks and upserts the 3 new chunks. What does the index contain now, and what should the pipeline have done?

> [!TIP]
> **Answer:** It contains the 3 new chunks plus the 2 old chunks 4 and 5, which still hold the old text and can be retrieved. The pipeline should compare the new chunk ids with the stored ids for that document and delete the 2 that are no longer produced.

3. Users ask "What is the storage limit on the Pro plan?" and the assistant answers with the Team plan's limit. The relevant table is split across two chunks. Suggest two fixes.

> [!TIP]
> **Answer:** Keep tables whole when they fit the size limit, or split them by rows and repeat the header row in every piece. Also prepend the heading path (for example "Pricing > Plan limits") and include the plan name in each row's text, so the row can be matched and understood on its own.

## Recap

- Ingestion is a pipeline: load, parse, clean, chunk, add metadata, embed, upsert, and keep syncing.
- Most retrieval bugs start at parsing. Read your parsed output.
- Chunk size trades match precision against context. Count tokens with the embedding model's tokenizer.
- Chunks = ceil((L − O) / (S − O)). Overlap protects boundaries at the cost of duplication.
- Split on structure first, with size limits as the fallback; keep tables and code whole.
- Prepend titles and heading paths, or generated context, so chunks make sense out of place.
- Store ids, hashes, timestamps, access control and the embedding model with every chunk.
- Sync means upserting changed chunks and deleting orphaned ones; re-embed model changes into a new index.

## Further reading

- [Dense Passage Retrieval (Karpukhin et al.)](https://arxiv.org/abs/2004.04906): splits Wikipedia into 100-word passages and trains a dense retriever over them.
- [Retrieval-Augmented Generation (Lewis et al.)](https://arxiv.org/abs/2005.11401): the original RAG model, built on a passage index.
- [Dense X Retrieval (Chen et al.)](https://arxiv.org/abs/2312.06648): compares passages, sentences and propositions as retrieval units.
- [Introducing Contextual Retrieval (Anthropic)](https://www.anthropic.com/research/contextual-retrieval): prepending model-generated context to each chunk before embedding and keyword indexing.
