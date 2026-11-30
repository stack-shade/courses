---
title: "Chunking and ingestion"
subtitle: "Module 3: Retrieval-augmented generation"
---

<!-- layout: title -->
# Chunking and ingestion
From raw documents to clean, labelled, fresh chunks.

???
Before you can retrieve anything you need something worth retrieving. In this lesson we build the ingestion pipeline: parsing, chunking, metadata, embedding, and the sync job that keeps the index true as documents change.

---

<!-- layout: numbers -->
# Why not paste the whole manual?
- **150,000 tokens** in a 300-page manual
- **$0.45** per question at a hypothetical $3 per million input tokens
- **$4,500 a day** at 10,000 questions
- **$0.0075** per question with five 500-token chunks

???
Pasting everything is slow and expensive, and models use long contexts unevenly. One vector for the whole manual is too vague to match anything. Retrieving a few well-chosen chunks is sixty times cheaper and usually more accurate.

---

<!-- layout: diagram -->
# The ingestion line
```mermaid
flowchart LR
    S["Sources"] --> P["Parse"]
    P --> C["Clean"]
    C --> K["Chunk"]
    K --> M["Metadata"]
    M --> E["Embed"]
    E --> I[("Index")]
    S -.->|"changes"| I
```
The dotted sync loop is not optional.

???
Documents go in one end and labelled, embedded chunks come out the other. Most quality problems start at parsing and chunking, before any model runs. And without a sync loop, the index drifts away from the truth within weeks.

---

<!-- layout: bullets -->
# Parsing traps
- **PDF:** merged columns, repeated headers, loose table numbers
- **HTML:** navigation and footers on every page
- **Tables:** rows mean nothing without the header
- **Code:** signature split from body
- Keep the **heading path** and page numbers

???
A PDF stores positioned characters, not paragraphs, so naive extraction scrambles it. HTML boilerplate makes every page look alike to the embedder. The fix starts with reading twenty parsed pages yourself, and keeping structure so you can use it for boundaries and citations.

---

<!-- layout: compare -->
# Chunk size is a trade-off
## Small, about 128 tokens
- Sharp, specific vectors
- Pronouns lose their subject
- About 19 fit in a 2,500-token prompt
## Large, about 1,024 tokens
- Full context in each chunk
- Vectors average several ideas
- About 2 fit in the same prompt

???
No single size wins. Small chunks match precisely but may not contain enough to answer. Large chunks carry context but match vaguely and crowd the prompt. Start in the few-hundred-token range and pick with an eval set.

---

<!-- layout: code -->
# Fixed windows with overlap
```text
stride = S − O
chunks = ceil((L − O) / (S − O))

L = 10,000 tokens, S = 512, O = 64
stride = 448
chunks = ceil(9,936 / 448) = 23
slots  = 23 × 512 = 11,776   (+18%)
last chunk = 10,000 − 22 × 448 = 144 tokens
```

???
Overlap repeats the tail of one chunk at the head of the next, so a sentence on a boundary survives whole in at least one chunk. The cost is duplicated tokens: here about eighteen percent more to embed and store.

---

<!-- layout: anim -->
# Sliding windows over a document
```anim
{
  "type": "array",
  "title": "Windows of 4 sentences, overlap 1",
  "frames": [
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "caption": "Twelve sentences before chunking." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 0, "end": 3 }, "highlight": [0, 1, 2, 3], "caption": "Chunk 1: S1 to S4." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 3, "end": 6 }, "highlight": [3, 4, 5, 6], "done": [0, 1, 2], "caption": "Stride 3: chunk 2 repeats S4." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 6, "end": 9 }, "highlight": [6, 7, 8, 9], "done": [0, 1, 2, 3, 4, 5], "caption": "Chunk 3: S7 to S10." },
    { "values": ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12"], "pointers": { "start": 9, "end": 11 }, "highlight": [9, 10, 11], "done": [0, 1, 2, 3, 4, 5, 6, 7, 8], "caption": "The last chunk is short: S10 to S12." }
  ]
}
```

???
Watch the window slide by three sentences each time. Each boundary sentence appears in two chunks, and the final chunk is shorter than the rest. That gives four chunks and fifteen sentence slots for twelve sentences.

---

<!-- layout: bullets -->
# Cut where the author cut
- **Recursive:** sections, then paragraphs, then sentences
- **Structure-aware:** one chunk per section, size-limited
- **Semantic:** split where neighbour similarity drops
- **Propositions:** short self-contained facts, one model call each
- Keep tables and code blocks whole

???
Fixed windows ignore the text. Structure-aware splitting uses headings first and falls back to size limits. Semantic splitting finds topic shifts in unstructured text. Proposition-level units cost a model call per passage but can retrieve more precisely.

---

<!-- layout: statement -->
# A chunk must make sense on its own
"This limit is 25 per month." Which limit? Which plan?

???
Prepend the document title and heading path to every chunk before embedding. You can go further and have a model write one or two sentences of context per chunk. Both put back the subject that splitting removed.

---

<!-- layout: bullets -->
# Small to big
- Embed small chunks for **precise matching**
- Store a pointer to the **parent section**
- Retrieve children, send parents to the model
- Remove duplicate parents

???
This decouples what you match from what you show. Small chunks find the right spot; the parent section gives the model enough context to answer. The cost is a second lookup and more prompt tokens per hit.

---

<!-- layout: bullets -->
# Metadata on every chunk
- `doc_id`, `chunk_id`, `heading_path` for upserts and citations
- `updated_at` for freshness
- `acl` or `tenant_id` so users only see what they may open
- `content_hash` to skip unchanged chunks
- `embed_model` to refuse mixed vectors

???
Metadata lets you filter, cite, secure and replace each chunk. Access control matters most: if retrieval returns a chunk from a document the user cannot open, the model will quote it. Copy permissions in at ingestion and filter in every query.

---

<!-- layout: anim -->
# One edit through the sync job
```anim
{
  "type": "graph",
  "title": "Sync an edited FAQ",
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
    { "active": ["src", "job"], "edges": [["src", "job"]], "caption": "The FAQ changed at the source." },
    { "active": ["job", "chunk"], "edges": [["job", "chunk"]], "status": { "chunk": "2 chunks" }, "caption": "Re-chunking gives 2 chunks where there were 3." },
    { "active": ["chunk", "emb"], "edges": [["chunk", "emb"]], "status": { "emb": "1 to embed" }, "caption": "Only the changed chunk is embedded." },
    { "active": ["emb", "idx"], "edges": [["emb", "idx"]], "status": { "idx": "upserted" }, "caption": "The new refund rule replaces the old one." },
    { "active": ["job", "idx"], "edges": [["job", "idx"]], "status": { "idx": "faq#2 gone" }, "caption": "The orphaned third chunk is deleted." }
  ]
}
```

???
The sync job hashes the new chunks and embeds only the one that changed. Then it deletes the chunk id that the new version no longer produces. That delete is the step most pipelines forget, and it is why assistants keep quoting old policies.

---

<!-- layout: numbers -->
# Worked example: 20,000 documents
- **460,000** chunks at 23 per 10,000-token document
- **1.9 GB** of 1,024-dim float32 vectors
- **$11.78** to embed at a hypothetical $0.05 per million tokens
- **9 of 50** sampled chunks were headless table fragments

???
The arithmetic is cheap at this scale. The expensive mistake was in parsing: table rows without headers gave wrong plan limits. Repeating the header row in each table chunk fixed more than any chunk-size tuning would have.

---

<!-- layout: quiz -->
# A section shrinks from 5 chunks to 3. You upsert the 3 new ones. What is in the index?
- Exactly the 3 new chunks
- The 3 new chunks plus 2 stale ones (correct)
- The 5 old chunks only
- Nothing, the document is re-indexed from scratch

???
Upserts only overwrite ids that you write. Chunks four and five still exist with the old text. The sync job must diff chunk ids and delete the ones the new version no longer produces.

---

<!-- layout: recap -->
# Recap
- Parse with structure; read the output before tuning
- Size chunks in **tokens**; overlap protects boundaries
- Split on structure, keep tables and code whole
- Prepend titles and heading paths for context
- Store ids, hashes, access control, model id
- Sync means upsert changes **and delete orphans**

???
That is the ingestion pipeline. Next lesson we look at what happens when the index holds millions of vectors, and why exact search stops being an option.
