---
title: "Design search autocomplete"
subtitle: "Precompute top-k per prefix, serve it from memory"
---

<!-- layout: title -->
# Design search autocomplete
Every keystroke is a request. Every answer is an aggregate.

???
Autocomplete looks like a lookup, but each answer summarises billions of past searches, and it has to arrive before the next keystroke. The design is a data pipeline with a very small, very fast service on the end.

---

<!-- layout: bullets -->
# Requirements
- Top **10** prefix completions, ranked by recent popularity
- Server p99 under **20 ms**, visible within **100 ms**
- Daily ranking, trending within **15 minutes**
- Never show blocked or personally identifying suggestions
- Per language and region

???
We want ten suggestions for a prefix, ranked by what people searched recently. The latency budget is tight because users type a character every hundred to three hundred milliseconds. Freshness has two speeds: daily for the base ranking and minutes for trending news. Safety is a hard requirement.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **125,000/s** suggestion requests at peak
- **60,000/s** reach servers after CDN and client caches
- **100 million** candidate queries after privacy filtering
- **40 GB** prefix index, 8 shards of about 5 GB

???
Six hundred million searches a day with about six requests each gives a hundred and twenty-five thousand requests per second at peak. Caches absorb about half. The index of top ten per prefix comes to roughly forty gigabytes, which fits in memory once sharded. All of these are planning assumptions.

---

<!-- layout: code -->
# The API
```http
GET /v1/suggest?q=how%20to%20b&lang=en&region=IN&limit=10

200 OK
Cache-Control: public, max-age=300
{"q": "how to b",
 "suggestions": [{"text": "how to boil eggs", "source": "popular"},
                 {"text": "how to buy a used car", "source": "trending"}],
 "indexVersion": "2026-11-30T06"}
```

???
A plain GET with no cookies, so CDNs can cache it by URL. Five minutes of staleness is invisible, and short prefixes are shared by millions of users. The client debounces, cancels stale requests and filters its cached results locally while it waits.

---

<!-- layout: diagram -->
# Two loops
```mermaid
flowchart LR
  U["Client"] --> CDN["CDN"]
  CDN --> SS["Suggest service"]
  SS --> IX[("Prefix shards")]
  L["Search logs"] --> AGG["Aggregate"]
  AGG --> B["Index builder"]
  B --> IX
  AGG --> TR[("Trending overlay")]
```
Serve from memory. Count offline.

???
The serving loop answers from in-memory shards. The data loop counts completed searches, scores them and builds a new index snapshot daily. A side path feeds a small trending overlay every few minutes. Nothing expensive happens on the request path.

---

<!-- layout: diagram -->
# One keystroke
```mermaid
sequenceDiagram
  participant U as Client
  participant C as CDN
  participant S as Suggest service
  participant X as Shard
  U->>C: GET suggest for how to b
  C->>S: miss, forward
  S->>X: top 10 for prefix
  X-->>S: IDs and scores
  S-->>U: merged, filtered list
```
Two memory lookups and a tiny merge.

???
After debouncing and checking its own cache, the client asks the CDN. On a miss, the service normalises the prefix, hashes it to one shard and reads ten IDs. It merges any trending entries, filters the blocklist and maps IDs to text.

---

<!-- layout: compare -->
# Trie versus prefix table
## Trie with top-k per node
- Walk the prefix, read the cached list
- Pointer-heavy memory
- Shard by subtree: `s` far bigger than `x`
## Prefix to top-k table
- One hash lookup per request
- Repeats keys, but keys are short
- Hash the whole prefix: one shard per request

???
A trie is the textbook answer, and caching top ten at each node makes it fast. But once every node stores its list, the tree is only used to find the node. A hash table from prefix to list gives the same answer and shards evenly, because every request names exactly one key.

---

<!-- layout: anim -->
# Every prefix is its own key
```anim
{
  "type": "array",
  "title": "Typing weather, one request per prefix",
  "frames": [
    {
      "values": [
        "w",
        "we",
        "wea",
        "weat",
        "weath",
        "weathe",
        "weather"
      ],
      "pointers": {
        "typed": 0
      },
      "highlight": [
        0
      ],
      "caption": "The user types w; short prefixes are usually served from client or CDN cache."
    },
    {
      "values": [
        "w",
        "we",
        "wea",
        "weat",
        "weath",
        "weathe",
        "weather"
      ],
      "pointers": {
        "typed": 2
      },
      "highlight": [
        2
      ],
      "muted": [
        0,
        1
      ],
      "caption": "After the debounce, wea is hashed as a whole key to one of 8 shards."
    },
    {
      "values": [
        "w",
        "we",
        "wea",
        "weat",
        "weath",
        "weathe",
        "weather"
      ],
      "pointers": {
        "typed": 4
      },
      "highlight": [
        4
      ],
      "muted": [
        0,
        1,
        2,
        3
      ],
      "caption": "weath is a different key, so it can land on a different shard."
    },
    {
      "values": [
        "w",
        "we",
        "wea",
        "weat",
        "weath",
        "weathe",
        "weather"
      ],
      "pointers": {
        "typed": 6
      },
      "done": [
        6
      ],
      "muted": [
        0,
        1,
        2,
        3,
        4,
        5
      ],
      "caption": "Each request reads exactly one prefix entry, so no first letter overloads a shard."
    }
  ]
}
```
Hashing the whole prefix spreads load across 8 shards of about 5 GB.

???
Watch the pointer move as the user types. Debouncing skips some prefixes, and the short ones mostly come from cache. Every request that does arrive names one whole prefix, which hashes to one shard. That is why the prefix table shards evenly while a trie split by first letter does not.

---

<!-- layout: bullets -->
# Why not update in place?
- One search touches up to **15** prefix lists
- 7,000 searches per second against 60,000 reads per second
- Locks and contention on the hottest prefixes
- Rebuild offline and **swap** an immutable snapshot instead

???
Updating counts live means every search rewrites many lists that are being read at high rates. That is contention on exactly the hottest keys. Building a fresh, immutable snapshot offline and swapping it atomically is simpler and safer.

---

<!-- layout: diagram -->
# The top-k pipeline
```mermaid
flowchart LR
  L["Logs"] --> N["Normalise"]
  N --> H["Hourly counts"]
  H --> S["Decayed scores"]
  S --> E["Expand prefixes"]
  E --> K["Top 10 per prefix"]
  K --> P["Publish shards"]
```
Every stage writes a durable output, so any stage can rerun.

???
Completed searches are normalised and counted hourly. A daily job applies a seven-day half-life, drops rare queries and applies safety filters. Then each query is expanded into its prefixes, and we keep the top ten per prefix. Finally we write shard files and a manifest that servers poll.

---

<!-- layout: code -->
# Expand and keep top-k
```python
# Pseudocode: map, combine and reduce
def map_query(query_id, text, score, max_len=15):
    for i in range(1, min(len(text), max_len) + 1):
        yield text[:i], (score, query_id)

def reduce_prefix(prefix, scored_ids, k=10):
    return prefix, heapq.nlargest(k, scored_ids)
```

???
One hundred million queries become about one and a half billion prefix rows. Running the same top ten on each mapper before the shuffle is exact, because each query's score lives on one mapper. It turns tens of millions of rows for the prefix h into a few per mapper.

---

<!-- layout: bullets -->
# Trending overlay
- Count 5-minute windows with bounded-memory heavy hitters
- Trending when recent rate far exceeds the daily baseline
- A few thousand queries, pushed to all nodes every few minutes
- Reserve up to **2** of 10 slots at serve time

???
The daily index cannot know about this morning's news. A stream job finds queries whose recent rate jumps far above their baseline. The overlay is tiny, so we push it everywhere often and merge it at serve time. It passes stricter safety checks because attackers target trending.

---

<!-- layout: bullets -->
# Safety is a pipeline stage
- Blocklists in the pipeline **and** at serve time
- At least **20** distinct users before a query can appear
- Count users, not searches, to resist bots
- Human policy for sensitive topics

???
Suggestions read as endorsements, so filtering is not optional. A serve-time blocklist lets urgent fixes ship in minutes. The distinct-user floor stops one person's private query from becoming public. Counting users rather than searches makes manipulation expensive.

---

<!-- layout: bullets -->
# Failure modes
- Bad index push: checksums, sanity checks, canary rollout
- Build fails: keep serving yesterday's index
- Swap needs memory for **two** versions
- 20 ms p99: avoid GC pauses, hedge to a replica

???
The worst failure is shipping a bad index everywhere, so every snapshot is verified and canaried. A failed build is mild: yesterday's index is still correct. Size hosts for two versions during the swap, and protect the tail with compact layouts and hedged requests.

---

<!-- layout: quiz -->
# Why does the prefix table shard better than a trie?
- It uses less memory per entry
- Each request names one key, so it hits exactly one shard (correct)
- Tries cannot store top-k lists
- Hash tables are always faster than trees

???
Hashing the full prefix spreads load evenly and still sends each request to exactly one shard. A trie sharded by subtree puts everything under a popular letter on one machine. Memory is actually slightly worse for the table, which is the trade we accept.

---

<!-- layout: recap -->
# Recap
- Do the work offline; serve one memory lookup
- Prefix-to-top-k table, sharded by hashing the prefix
- Batch pipeline with time decay and a top-k combiner
- Trending overlay for minutes-level freshness
- Safety filters in the pipeline and at serve time

???
Autocomplete is a pipeline that ends in a lookup. Precompute top ten per prefix, shard by prefix hash and swap immutable snapshots. Add a small trending overlay for news, and treat safety as a stage of the pipeline, not an afterthought.
