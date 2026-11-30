---
title: "Design a code search assistant"
subtitle: "Case study 6: exact, symbol and semantic search with cited answers"
---

<!-- layout: title -->
# Design a code search assistant
Plain-language answers about 2,000 repositories, cited to file, line and commit

???
In this case study we design an assistant that answers questions about a large codebase. It sounds like the docs assistant with code instead of prose. It is not. Code is full of exact identifiers, its meaning lives in the call graph, and it changes thousands of times a day under per-repository permissions.

---

<!-- layout: bullets -->
# What we must build
- Plain-language questions, scoped to all, some or one repository
- Every claim cites **repo, path, lines and commit**
- Direct modes too: text, regex, symbol, semantic
- **Never** show code from a repository the user cannot open
- Default branches fresh within **15 minutes** of a push

???
Engineers want two things: fast exact search they already trust, and plain-language answers for when they do not know the names. Every answer must be checkable in one click, which is why citations pin a commit. Permission safety is a hard requirement: zero leaks.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **3 million chunks** from 90 million indexed lines
- **About 9 GB** of vectors, about 2.3 GB quantized
- **80,000 changed files a day** from 20,000 commits
- **About 2 questions/s** at peak, plus about 10 searches/s

???
We exclude about forty percent of lines as vendored, generated or minified from semantic indexing. The rest is three million function-sized chunks. Churn is high but re-embedding is cheap. The real indexing cost is parsing and patching indexes.

---

<!-- layout: compare -->
# Tokens per question
## Without prompt caching
- 4 model calls in a short loop
- 32,000 input, 800 output tokens
- About $0.036 per question, hypothetical
## With prompt caching
- Each call repeats the last as a prefix
- 18,000 of 32,000 input tokens cached
- About $0.020 per question, hypothetical

???
A tool loop resends the growing conversation on every call. That is exactly the pattern prompt caching rewards. If cached input costs a tenth of the normal price, the cost per question drops by about forty-five percent. Prices here are hypothetical; redo the maths with your provider's rates.

---

<!-- layout: code -->
# The ask API
```text
POST /v1/ask
{ "question": "How does billing retry a failed payment?",
  "scope": { "repos": ["payments-*"], "ref": "default" } }

event: step   {"tool": "search_text", "args": {"query": "retry"}, "hits": 214}
event: step   {"tool": "find_symbol", "args": {"name": "DunningScheduler"}}
event: delta  {"text": "Retries are scheduled by DunningScheduler [1]..."}
event: done   {"citations": [{"repo": "payments-core", "commit": "4e1d9a2",
               "path": "src/billing/dunning.py", "start_line": 120}]}
```

???
The stream shows each tool step. That is how a twelve-second answer feels acceptable: the engineer sees the assistant narrowing from two hundred matches to one class. Citations carry the commit hash, so links never drift when the code changes.

---

<!-- layout: bullets -->
# The data model
- Chunks keyed by **Git blob hash**, shared across repos
- `files` maps (repo, path) to a blob
- `symbols` and `symbol_refs` hold the call graph
- `repo_access` mirrors Git host groups
- `answers` log tool calls, cited spans, prompt and model versions

???
Keying chunks by content hash means a vendored file in three hundred repositories is embedded once, and an unchanged file costs nothing on the next push. Results always join back through files and repo access, so a shared chunk is only shown through a path the user may open.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  G["Push webhook"] --> P["Filter and parse"]
  P --> I[("Trigram, symbol, vector indexes")]
  U["Engineer"] --> A["Ask API"]
  A --> L["Tool loop"]
  L --> F["Permission filter"]
  F --> I
```
Every tool call passes the permission filter first.

???
Three indexes answer three kinds of question: exact strings, definitions and references, and similar meaning. The tool loop lets the model choose among them. The permission filter sits in front of all of them, inside the index query, so nothing forbidden is ever retrieved.

---

<!-- layout: compare -->
# Chunking code
## Fixed 50-line windows
- Works for any file type
- Cuts functions in half
- Citations land mid-function
## Syntax-tree chunks
- One chunk per function or method
- Header: path, class, key imports
- Needs a parser per language

???
Use a syntax tree. A parser such as Tree-sitter finds function and class boundaries. Prepend a header with the file path and enclosing class, because a method called run means nothing alone. Fall back to blank-line splitting for files you cannot parse.

---

<!-- layout: bullets -->
# Three searches, one loop
- **Exact text**: `MAX_RETRY_ATTEMPTS`, via a trigram index
- **Symbol**: "what calls `chargeCustomer`", via the call graph
- **Semantic**: "how do we retry payments", via embeddings
- Budget: **6 tool calls**, 40,000 tokens, 25 seconds

???
No single method covers code questions. Embeddings blur exact names; exact search needs you to know the names; neither knows the call graph. So the model gets all three as tools in a short loop, with hard budgets, because the step budget is also our latency budget.

---

<!-- layout: anim -->
# A search that changes strategy
```anim
{
  "type": "bars",
  "title": "Candidate spans after each step",
  "unit": "spans",
  "frames": [
    { "bars": [{ "label": "search_text", "value": 214 }], "caption": "Exact search for retry returns 214 matches: too broad." },
    { "bars": [{ "label": "search_text", "value": 214 }, { "label": "semantic", "value": 10 }], "highlight": ["semantic"], "caption": "Semantic search returns 10 spans; DunningScheduler ranks first." },
    { "bars": [{ "label": "search_text", "value": 214 }, { "label": "semantic", "value": 10 }, { "label": "references", "value": 3 }], "highlight": ["references"], "caption": "The symbol graph returns 3 call sites." },
    { "bars": [{ "label": "search_text", "value": 214 }, { "label": "semantic", "value": 10 }, { "label": "references", "value": 3 }, { "label": "cited", "value": 4 }], "highlight": ["cited"], "caption": "The answer cites 4 verified spans." }
  ]
}
```

???
Watch the candidate count. The first search fails, but usefully: two hundred and fourteen hits tell the model to switch to semantic search. Then the call graph adds three call sites. The final answer cites four spans, each checked against the index at its commit.

---

<!-- layout: bullets -->
# Permissions and secrets
- Filter by allowed repos **inside** the index query
- Post-filtering can return nothing when allowed matches exist
- Cache group lists for 5 minutes; invalidate on change events
- Secret scanner: flagged files stay out of the vector index

???
Never fetch then drop. If the top ten are forbidden, a post-filter returns nothing even though allowed matches sit further down. And scan for secrets before indexing, or the assistant becomes the fastest way to find leaked keys.

---

<!-- layout: numbers -->
# Evaluation plan
- **300 questions** written by code owners, with expected line ranges
- **Recall@10 by tag**: identifier, concept, call-graph, cross-repo
- **100%** citation validity and **0** permission leaks
- **At least 80%** correct, graded by the question's author

???
Tags are the point. Embeddings usually do well on concept questions and poorly on identifier questions, and the per-tag split shows why we keep exact search. Restricted cases check that a test user never sees forbidden code. Pin the index snapshot during eval runs, and refresh labels monthly because code moves.

---

<!-- layout: bullets -->
# LLM failure modes
- **Invented identifiers** in prose: check backticked names against symbols
- **Look-alike symbols** across repos blended into one answer
- **Stale line numbers**: pin citations to commits
- **Injection in comments**: tool results are data; no write tools
- **Loop runaway**: step budget plus "what I could not confirm"

???
Citation checks catch invented locations, but not invented names in the prose. A cheap post-check looks up every backticked identifier in the symbol index. Comments and READMEs can carry injected instructions, so treat all code as untrusted data and give the model nothing it can change.

---

<!-- layout: quiz -->
# Why not post-filter results by permission?
- Post-filtering is slower than pre-filtering
- Forbidden results crowd out allowed ones, so answers go empty (correct)
- The model cannot read filtered results
- Post-filtering breaks citation links

???
The answer is the second option. If you fetch the top ten and then drop the forbidden ones, you can drop all ten while allowed matches existed at rank eleven and beyond. Filtering inside the query ranks only what the user may see, and nothing forbidden ever reaches the prompt.

---

<!-- layout: recap -->
# Recap
- Code needs exact, symbol **and** semantic search
- Syntax-tree chunks with headers; chunks keyed by blob hash
- A short tool loop with step, token and time budgets
- Permission pre-filter in every query; commit-pinned citations
- Evaluate by question tag; zero leaks is a hard gate

???
A code assistant earns trust by being precise and checkable. Use the right index for each question, let the model choose within budgets, and never let permissions depend on the model. Next, we move from reading code to writing queries: a text-to-SQL assistant.
