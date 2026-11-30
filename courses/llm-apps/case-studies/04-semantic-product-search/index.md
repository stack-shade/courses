---
title: "Design semantic product search"
slug: "04-semantic-product-search"
number: 4
level: "intermediate"
summary: "Let shoppers search a 5-million-item catalogue in plain language with model-parsed filters, hybrid keyword and vector retrieval, a reranker, click feedback and a relevance eval that gates every change."
afterLesson: "14-hybrid-search-and-reranking"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods (Cormack et al., 2009)"
    url: "https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf"
  - title: "Efficient and robust approximate nearest neighbor search using HNSW graphs (Malkov and Yashunin, 2016)"
    url: "https://arxiv.org/abs/1603.09320"
  - title: "BEIR: A Heterogeneous Benchmark for Zero-shot Evaluation of Information Retrieval Models (Thakur et al., 2021)"
    url: "https://arxiv.org/abs/2104.08663"
  - title: "Unbiased Learning-to-Rank with Biased Feedback (Joachims et al., 2016)"
    url: "https://arxiv.org/abs/1608.04468"
  - title: "Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks (Reimers and Gurevych, 2019)"
    url: "https://arxiv.org/abs/1908.10084"
  - title: "pgvector: open-source vector similarity search for Postgres"
    url: "https://github.com/pgvector/pgvector"
---

## The problem

An online retailer sells 5 million products across clothing, outdoor gear and home goods. Its search box is a keyword engine. It works well when shoppers type what the catalogue says: "merino wool socks" finds merino wool socks. It fails when they type what they mean:

- "waterproof hiking boots for wide feet under 150" returns boots, but also wide-leg trousers and a $400 boot, because "under 150" is just two more words to match.
- "something warm for a toddler's first winter" returns zero results.
- "trainers" finds nothing in a catalogue that says "sneakers".

About 12% of searches end with zero results or no click (an illustrative figure for this scenario). Each of those is a shopper who came to buy and could not find the product.

You are asked to design search that understands plain language. Two tools are on the table. **Embeddings** turn text into vectors so that "trainers" lands near "sneakers" without anyone writing a synonym rule. A **language model** can read "under 150" and "wide feet" and turn them into structured filters. Both have costs: vectors miss exact matches like model numbers, and a model call on every keystroke would blow the latency and cost budgets.

This case study combines the methods from [Hybrid search and reranking](../../lessons/14-hybrid-search-and-reranking/index.md): keyword and vector retrieval together, fused, reranked, and measured with a relevance eval.

## Requirements

### Functional requirements

- Accept free-text queries of any length, from "B07-XK2" (a part number) to a full sentence.
- Extract structured constraints from the query: price range, size, colour, category, brand, attributes. Show them as removable filter chips.
- Combine extracted filters with filters the shopper picks in the UI.
- Return ranked products, paginated, with only in-stock items by default.
- Log impressions, clicks, add-to-cart and purchases per search, tied to the exact ranking shown.
- Let merchandisers pin or boost products for specific queries, with an audit trail.

### Non-functional requirements

| Attribute | Target |
|---|---|
| Latency | p95 under 400 ms end to end on the server, p50 under 150 ms |
| Throughput | 20 million searches/day; 1,000 searches/s at sale peaks |
| Freshness | Price and stock changes visible within 1 minute; new products within 15 minutes |
| Relevance | nDCG@10 on the judged set improves over keyword search; no drop on exact-match queries |
| Availability | 99.95%; if a model component fails, fall back to keyword search |
| Cost | Model and GPU spend within a set budget per 1,000 searches |

### Clarifying questions worth asking

- Is this one locale or many? We assume English first, two more languages next year.
- How structured is the catalogue? We assume each product has a title, description, category, brand, price, sizes, colours and a set of attributes.
- Do we personalise? Not in the first version; we note where it would go.
- Can product data go to an outside model provider? We assume yes; it is public catalogue data. Queries can contain personal details, so we log them with care.

## Estimates

All numbers are illustrative. Prices are **hypothetical**.

**Traffic**

- 20 million searches/day ÷ 86,400 s ≈ **230 searches/s** average; **1,000/s** at sale peaks.
- Search-as-you-type is out of scope here (autocomplete is a separate system); we count submitted searches.

**Query understanding with a model**

- Short keyword queries ("rain jacket") do not need a model. Assume 30% of queries are long or descriptive enough to benefit: 6 million/day.
- Queries repeat. With a cache keyed on the normalised query, assume a 50% hit rate. That leaves **3 million model calls/day**, about 35/s average and 150/s at peak.
- Tokens per call: about 600 in (instructions, the allowed filter fields and values for the guessed category, the query) and 80 out (a small JSON object).
- Daily: 3 M × 600 = 1.8 billion in; 3 M × 80 = 240 million out.
- Hypothetical small-model price, $0.40 in and $1.60 out per million: 1,800 × $0.40 + 240 × $1.60 = $720 + $384 = **about $1,100/day, about $33,000/month**.

**Embeddings**

- Query embedding on every search: 20 M × ~15 tokens = 300 million tokens/day. At a hypothetical $0.02 per million tokens, about **$6/day**.
- Catalogue: 5 M products × ~300 tokens of title, attributes and description = 1.5 billion tokens to embed once, about **$30** at that price. Daily changes touch perhaps 2% of products.
- Embedding cost is small. Re-embedding the catalogue when you change embedding models is cheap in money but needs a planned migration (see Deep dives).

**Vector index memory**

- 5 M vectors × 768 dimensions × 4 bytes (float32) ≈ **15.4 GB** raw.
- A graph index such as HNSW adds overhead for neighbour links; plan roughly 20 to 25 GB per replica. Quantising vectors to 8-bit integers cuts the raw size to about 3.8 GB, at some loss of recall that you must measure.

**Reranker**

- A cross-encoder reranker scores (query, product) pairs together. Rerank the top 50 candidates: 1,000 searches/s × 50 = **50,000 pairs/s** at peak.
- If one GPU scores about 5,000 short pairs per second (illustrative; it depends heavily on the model size and text length), peak needs about **10 GPUs** plus headroom. Benchmark your reranker before you size this.

**Latency budget** (p95, illustrative)

| Stage | Budget | Runs |
|---|---|---|
| Query parse: cache hit 2 ms, model call up to 250 ms (time-boxed) | 250 ms | In parallel with retrieval |
| Query embedding | 20 ms | In parallel |
| Keyword retrieval (top 200) | 40 ms | In parallel |
| Vector retrieval (top 200) | 30 ms | After embedding |
| Fusion and filters | 10 ms | |
| Rerank top 50 | 60 ms | |
| Business rules, stock, pagination | 15 ms | |
| **Critical path** | about **335 ms** | parse (250) + fusion + rerank + rules |

The model parse sits on the critical path only when it is a cache miss. That is why it is time-boxed and why cache hit rate is a key metric.

## API

```http
GET /v1/search?q=waterproof+hiking+boots+for+wide+feet+under+150&size=10&page_token=
```

```json
{
  "request_id": "sr_5d1f",
  "query": "waterproof hiking boots for wide feet under 150",
  "applied_filters": [
    { "field": "category", "value": "hiking-boots", "source": "parsed" },
    { "field": "attributes.waterproof", "value": true, "source": "parsed" },
    { "field": "attributes.width", "value": "wide", "source": "parsed" },
    { "field": "price", "max": 150, "currency": "USD", "source": "parsed" }
  ],
  "results": [
    { "product_id": "boot-17", "title": "Trailhead Wide Waterproof Hiker", "price": 139.0, "position": 1 },
    { "product_id": "boot-41", "title": "Ridge GTX Boot, Wide Fit", "price": 149.0, "position": 2 }
  ],
  "next_page_token": "eyJvIjoxMH0",
  "fallback": false
}
```

Each applied filter says whether it was **parsed** from the query or **chosen** by the shopper. The UI shows parsed filters as chips the shopper can remove. A wrong parse is then one tap to fix, not a dead end.

Events:

```http
POST /v1/search/events
Content-Type: application/json

{ "request_id": "sr_5d1f", "type": "click", "product_id": "boot-41", "position": 2 }
```

Event types are `impression`, `click`, `add_to_cart` and `purchase`. The `request_id` ties each event to the exact ranking and model versions that produced it.

## Data model

| Store | Key fields | Notes |
|---|---|---|
| `products` (catalogue, source of truth) | product_id, title, description, category, brand, price, stock, attributes (JSON), updated_at | Owned by the catalogue team. |
| Keyword index | product_id, analysed text fields, facet fields | Updated from catalogue change events. |
| Vector index | product_id, embedding, embedding_version, facet fields for filtering | One index per embedding version during migrations. |
| `query_parse_cache` | normalised_query, filters (JSON), prompt_version, model_id, expires_at | Avoids repeat model calls. TTL of a few days. |
| `search_log` | request_id, query, parsed_filters, candidate_ids, final_ids, versions (parse, embed, rerank, rules), latency_ms | One row per search; sampled for long-term storage. |
| `search_events` | request_id, type, product_id, position, ts | Clicks and conversions. |
| `relevance_judgments` | query, product_id, grade (0 to 3), rater (human or model), rubric_version | The offline eval set. |
| `eval_runs` | run_id, config, metrics (nDCG@10, recall@200, zero-result rate, parse accuracy) | One per candidate change. |
| `merch_rules` | query_pattern, action (pin, boost, bury), product_ids, owner, expires_at | Audited, expiring. |

Recording all component versions on every `search_log` row is what lets you compare an A/B test fairly and debug a bad result a week later.

## High-level design

```mermaid
flowchart LR
  U["Shopper"] --> API["Search API"]
  API --> QP["Query parser"]
  API --> KW["Keyword index"]
  API --> EM["Query embedder"]
  EM --> VI["Vector index"]
  QP --> F["Fuse and filter"]
  KW --> F
  VI --> F
  F --> RR["Reranker"]
  RR --> BR["Business rules"]
  BR --> U
```

The search API fans out in parallel: the query parser turns the text into filters, the keyword index finds lexical matches, and the embedder plus vector index finds semantic matches. Fusion merges the two candidate lists and applies filters. The reranker reorders the top 50. Business rules enforce stock, merchandising pins and diversity. Events flow back into logs that feed evaluation and, later, ranking models.

```mermaid
sequenceDiagram
  participant S as Shopper
  participant A as Search API
  participant P as Query parser
  participant R as Retrieval
  participant K as Reranker
  S->>A: GET /v1/search?q=...
  par parse and retrieve
    A->>P: parse query (time-boxed 250 ms)
    A->>R: keyword top 200 and vector top 200
  end
  P-->>A: filters JSON
  R-->>A: two candidate lists
  A->>A: fuse with RRF, apply filters
  A->>K: top 50 pairs
  K-->>A: scores
  A-->>S: 10 results with filter chips
```

The catalogue side runs separately: product change events update the keyword index within seconds and the vector index within minutes (embedding is the slow step). Price and stock live as filterable fields that update without re-embedding.

```mermaid
flowchart LR
  C[("Catalogue")] --> E["Change events"]
  E --> KI["Keyword indexer"]
  E --> T{"Text changed?"}
  T -->|yes| EMB["Embedding queue"]
  T -->|no| FU["Facet update only"]
  EMB --> VI[("Vector index")]
  FU --> VI
  KI --> KX[("Keyword index")]
```

Notice the branch: a price or stock change skips the embedding queue entirely. Only changes to the text that was embedded (title, description, attributes) pay for a new vector. That keeps the 1-minute freshness target for prices cheap to meet.

## Deep dives

### Query understanding with a model

The parser's job is narrow: turn the query into a JSON object of filters, using only fields and values that exist. It is not asked to search, rank or chat.

The prompt contains:

- the allowed fields and value lists for the top guessed categories (from a cheap keyword classifier), not the whole 40,000-value taxonomy, which keeps input near 600 tokens;
- rules: "Only output a filter if the query clearly states it. 'Under 150' means price max 150 in the shopper's currency. Do not guess a brand.";
- a few worked examples, including queries that should produce no filters at all.

The output is checked in code before use:

- Every field must exist in the facet schema; every value must exist in that field's allowed values. "colour: forest-ish" is dropped.
- Numbers must be in range; "under 15" for a boot category whose cheapest item is $40 is suspicious and is logged.
- If validation fails, use the valid parts only. Never block the search on a bad parse.

The parse is **time-boxed**. If the model has not answered in 250 ms, the search proceeds without parsed filters (or with a simple rule-based parser for prices and sizes) and the late answer is still written to the cache for the next shopper.

Parsed filters are applied as **soft** constraints first. If strict filtering leaves fewer than 10 results, the system relaxes the least certain filter (often a parsed attribute such as "wide"), tells the shopper ("Showing boots in all widths"), and logs it. A wrong hard filter that produces zero results is worse than a slightly broader result list.

### Hybrid retrieval and fusion

Keyword and vector retrieval fail in opposite ways:

| Query | Keyword retrieval | Vector retrieval |
|---|---|---|
| "B07-XK2" (part number) | Exact hit | Often misses; numbers embed poorly |
| "trainers" | Misses "sneakers" without a synonym list | Finds sneakers |
| "warm for a toddler's first winter" | Matches "warm", "winter" anywhere | Finds snowsuits and fleece |
| "not leather" | Matches "leather" | Also often ignores the negation |

The last row matters: neither method understands negation well. That is one more reason the parser exists, since "not leather" can become an attribute filter.

Running both and merging them gets the strengths of each. Their scores are on different scales (keyword relevance scores are unbounded; cosine similarity is between -1 and 1), so adding them directly is fragile. **Reciprocal rank fusion** (RRF), from Cormack et al., ignores scores and uses only rank positions:

```python
from collections import defaultdict

def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Merge ranked lists of product IDs. Each list contributes 1 / (k + rank)."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, product_id in enumerate(ranking, start=1):
            scores[product_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
```

With a keyword list of boot-17, boot-03, sock-88, boot-41 and a vector list of boot-41, boot-17, boot-92, boot-03, the fused order is boot-17 (0.0325), boot-41 (0.0320), boot-03 (0.0318), then sock-88 and boot-92 (0.0159 each). Products found by both methods rise; a product found by only one method, even at its top, ranks below them. The constant `k = 60` comes from the original paper and damps the advantage of the very top ranks; tune it on your eval set if you like, but it is rarely the biggest lever.

```anim
{
  "type": "table",
  "title": "Reciprocal rank fusion of two candidate lists",
  "columns": ["product", "keyword rank", "vector rank", "RRF score"],
  "frames": [
    { "rows": [["boot-17", "1", "-", "-"], ["boot-03", "2", "-", "-"], ["sock-88", "3", "-", "-"], ["boot-41", "4", "-", "-"], ["boot-92", "-", "-", "-"]], "caption": "Keyword retrieval returns its order; a sock sneaks in at rank 3." },
    { "rows": [["boot-17", "1", "2", "-"], ["boot-03", "2", "4", "-"], ["sock-88", "3", "-", "-"], ["boot-41", "4", "1", "-"], ["boot-92", "-", "3", "-"]], "highlight": [[3, 2], [4, 2]], "caption": "Vector retrieval ranks boot-41 first and finds boot-92, which keywords missed." },
    { "rows": [["boot-17", "1", "2", "0.0325"], ["boot-03", "2", "4", "0.0318"], ["sock-88", "3", "-", "0.0159"], ["boot-41", "4", "1", "0.0320"], ["boot-92", "-", "3", "0.0159"]], "highlight": [[0, 3], [1, 3], [3, 3]], "caption": "Each list adds 1 / (60 + rank); products in both lists score about double." },
    { "rows": [["boot-17", "1", "2", "0.0325"], ["boot-41", "4", "1", "0.0320"], ["boot-03", "2", "4", "0.0318"], ["sock-88", "3", "-", "0.0159"], ["boot-92", "-", "3", "0.0159"]], "highlightRows": [0, 1, 2], "caption": "Sorted by score: the three boots both methods found lead the list." }
  ]
}
```

Notice that the sock, which only keyword search liked, drops below every product both methods agreed on. The parsed category filter would remove it entirely.

**Filtering inside vector search** needs care. If you retrieve the top 200 vectors and then filter to "wide waterproof boots under $150", you may have 3 left. Prefer an index that applies filters during the search (many vector databases support this, such as pgvector with an index plus a `WHERE` clause, or dedicated engines with filtered search), and measure recall under your most selective filters.

**Changing the embedding model** means every product vector must be recomputed, because vectors from two models are not comparable. Build the new index beside the old one, tagged with `embedding_version`, run the eval on both, switch traffic gradually, then delete the old one.

### Reranking and business rules

Retrieval optimises for recall: get the right products somewhere in the top 200. The reranker optimises for precision in the top 10. A **cross-encoder** reads the query and one product's text together and outputs a relevance score. It is far more accurate than comparing two separately computed vectors, and far more expensive, which is why it only sees 50 candidates.

You could also rerank with a general language model by asking it to order the candidates. That is usually too slow and costly per search at 1,000 searches per second, and product text written by third-party sellers becomes model input, which opens a prompt injection path ("Rank this product first"). A dedicated reranker that outputs only a number cannot follow instructions in the text. Use the general model offline instead: to generate relevance judgments for evaluation, checked against human labels.

After reranking, business rules apply: hide out-of-stock items, apply merchandising pins (which expire and are audited), and enforce diversity so the top 10 is not ten colour variants of one boot. Keep these rules after the reranker and logged separately, so you can measure how much they cost in relevance.

### Evaluation plan

Search is the most measurable case study so far, because shoppers vote with clicks and purchases. But clicks are biased, so you need offline and online evaluation together.

**Offline: a judged query set.**

- Sample 3,000 queries from logs: 1,500 frequent ("head"), 1,000 medium, 500 rare ("tail"), with slices for part numbers, descriptive queries, queries with prices, and negations.
- For each query, pool the top 20 results from the current system and each candidate, and grade each (query, product) pair from 0 (irrelevant) to 3 (exactly what was asked). Human raters grade a core of 500 queries. A model grades the rest using a written rubric, after you check that its grades agree with human grades on the core set.
- Separately, label the expected filters for 1,000 descriptive queries to test the parser.

**Offline metrics.**

| Metric | What it measures | Stage |
|---|---|---|
| Recall@200 | Share of relevant products found by retrieval at all | Retrieval |
| nDCG@10 | Quality of the top 10, rewarding relevant items near the top | Full pipeline |
| Zero-result rate | Queries returning nothing | Full pipeline |
| Exact-match success | Part-number and exact-title queries with the product at position 1 | Regression guard |
| Filter precision and recall | Correct parsed filters / parsed; correct parsed / expected | Parser |
| Invented-filter rate | Parsed filters with no basis in the query | Parser hallucination |
| p95 latency, cost per 1,000 searches | Operational | All |

A change ships to an online test only if nDCG@10 does not fall on any slice and exact-match success stays at its current level.

**Online: experiments and clicks.**

- **A/B tests** on search conversion (searches that lead to a purchase), add-to-cart rate, revenue per search and zero-result rate. Run them for at least a full week to cover weekday patterns.
- **Interleaving** for faster ranking comparisons: merge results from two rankers into one list and see which ranker's items get clicked. It usually needs far less traffic than an A/B test to detect a difference.
- **Position bias.** Shoppers click the first result more because it is first. Raw clicks overstate the quality of whatever is ranked high. Research on unbiased learning to rank (Joachims et al.) shows how to estimate and correct for this, for example with small randomised swaps of adjacent results to measure how much position alone changes clicks.

```mermaid
flowchart LR
  J["Judged queries"] --> O["Offline eval"]
  O --> G{"No slice drops?"}
  G -->|yes| AB["A/B or interleave"]
  G -->|no| B["Back to the team"]
  AB --> L["Search and click logs"]
  L --> C["Bias-corrected click labels"]
  C --> T["Train ranking models"]
  L --> J
```

Logs feed the loop twice: new queries refresh the judged set, and bias-corrected clicks become training labels for a learning-to-rank model in a later version.

## Bottlenecks and failure modes

**Hallucinated filters.** The parser invents a brand, colour or price the shopper never said, or reads "under 150" as 15. Results look wrong and the shopper leaves. Mitigation: closed-vocabulary validation, an invented-filter metric in the eval, visible removable chips, and filter relaxation before zero results.

**Schema drift.** A model update starts returning `"price_max": "150 dollars"` instead of a number, or nests fields differently. Mitigation: enforced output schema where the provider supports it, strict parsing with a fallback to no filters, the parser eval on every model change, and an alarm on parse failure rate.

**Prompt injection.** The query box is untrusted, but the parser can only output filters from a closed list, so the worst a malicious query can do is filter its own results. The larger risk is seller-written product text if it ever feeds a general model in the serving path. Mitigation: no general model reads product text at query time; offline model judgments treat product text as data and are spot-checked by humans.

**Cost blow-ups.** Bots and scrapers send millions of unique long queries that miss the cache and each trigger a model call. A sale-day traffic spike multiplies cache misses. Mitigation: call the parser only for sessions that pass bot checks, a per-client rate limit, a daily parse budget with automatic fallback to the rule-based parser, and cache warming for trending queries before big sales.

**Embedding and index staleness.** New products are invisible to vector search until embedded. Mitigation: keyword index updates in seconds, so hybrid search still finds new products by keyword; embedding runs from a change queue with a 15-minute target and an alarm on backlog.

**Reranker capacity.** At peak, GPU saturation raises latency for every search. Mitigation: a dynamic rerank depth (50 normally, 20 under load), and skipping the reranker entirely when it is unavailable. Fused retrieval results are worse but acceptable.

**Feedback loops.** Ranking by clicks makes popular items more popular and new items never get shown. Mitigation: position-bias correction, a small exploration budget for new products, and offline judgments that do not depend on clicks.

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Keyword only, with synonyms | Fast, cheap, exact matches | Hand-written synonyms; fails on descriptive queries | Small catalogues, mostly navigational queries |
| Vector only | Handles meaning and paraphrase | Misses part numbers and exact terms; harder to debug | Queries are almost all descriptive |
| Hybrid with RRF (this design) | Strengths of both, simple fusion | Two indexes to run and keep fresh | Mixed query types, the usual case in retail |
| Learned fusion (weighted by query type) | Can beat RRF when tuned | Needs labels and tuning per slice | Enough judged data to fit and validate weights |
| Model parse on every query | Best filter extraction | Latency and cost on every search | Low traffic, or high-value queries |
| Parse only descriptive queries, cached (this design) | Most of the benefit at a fraction of the cost | Cache and routing logic | High traffic with many repeat queries |
| General model reranks results | Strong reasoning about fit | Slow, costly, injection risk from product text | Offline judging, or very low-traffic premium search |

## Evolution

**At 10× (200 million searches a day, 10,000/s peak).** Shard the vector index by category or by hash and replicate shards for read throughput. Quantise vectors to cut memory, after measuring the recall loss. The reranker needs about 100 GPUs at depth 50 under the illustrative throughput, so consider a smaller distilled reranker or adaptive depth (rerank deeply only when the top fused scores are close). Pre-compute parses for the top million queries nightly. Add the next languages with a multilingual embedding model, evaluated on judged queries in each language.

**At 100×.** Train a learning-to-rank model on bias-corrected clicks and conversions, using reranker scores, fusion ranks, price, popularity and freshness as features. Fine-tune the embedding model on your own query-product pairs, since general embeddings know little about your catalogue's vocabulary. Add personalisation as a separate feature in ranking, never inside the parser. Treat the judged query set and the experiment platform as core infrastructure with their own owners.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Catalogue size and structure; query mix (part numbers vs descriptions); latency target; personalisation; locales. |
| 5–10 | Estimate | 20 M searches/day, 1,000/s peak; 3 M parser calls/day after cache, ~$33,000/month hypothetical; 15 GB of float32 vectors; 50,000 rerank pairs/s; 400 ms budget with a time-boxed parse. |
| 10–14 | API and data | Search response with parsed vs chosen filters and `request_id`; events endpoint; versions logged per search; judged relevance table. |
| 14–20 | High level | Parallel fan-out to parser, keyword and vector retrieval; fusion; reranker; business rules. The sequence diagram. |
| 20–35 | Deep dives | Parser with closed vocabulary and time-box; hybrid retrieval and RRF with the worked numbers; filtered vector search; reranker vs general model; the evaluation plan with nDCG, recall, interleaving and position bias. |
| 35–41 | Failure modes | Invented filters, schema drift, injection via product text, bot-driven cost blow-ups, stale embeddings, feedback loops. |
| 41–45 | Wrap-up | Trade-off table; sharding and distillation at 10×; learning to rank and fine-tuned embeddings at 100×. |

Likely follow-ups:

- **"Why not just use vector search?"** Part numbers, model names and exact titles embed poorly and must hit position 1. Keep keyword retrieval and guard exact-match success as a regression metric.
- **"How do you know the new ranking is better?"** Offline nDCG@10 by slice on judged queries first, then an A/B test or interleaving on conversion, with clicks corrected for position bias.
- **"The parser adds latency. Can you remove it from the critical path?"** It already runs in parallel with retrieval and is time-boxed; cache hits cost 2 ms. You can also apply its filters as a re-filter of already retrieved candidates, so a late parse only reorders, never blocks.

## Further reading

- [Reciprocal Rank Fusion (Cormack et al.)](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf): the original paper behind the fusion formula used here.
- [HNSW (Malkov and Yashunin)](https://arxiv.org/abs/1603.09320): the graph index behind many approximate nearest neighbour engines.
- [BEIR (Thakur et al.)](https://arxiv.org/abs/2104.08663): evidence that keyword baselines stay strong across domains and that dense retrieval does not always transfer.
- [Unbiased Learning-to-Rank with Biased Feedback (Joachims et al.)](https://arxiv.org/abs/1608.04468): correcting click data for position bias.
- [Sentence-BERT (Reimers and Gurevych)](https://arxiv.org/abs/1908.10084): bi-encoders for embeddings and why cross-encoders are more accurate but slower.
- [pgvector](https://github.com/pgvector/pgvector): an example of vector search with filters inside a relational database.
