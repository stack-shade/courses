---
title: "Design an autocomplete engine"
slug: "02-autocomplete-engine"
number: 2
level: "intermediate"
summary: "Suggest the most popular completions on every keystroke with a trie that caches the top-k terms per node, work out what that cache costs in memory, and keep rankings fresh as popularity changes."
afterLesson: "18-tries"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Fredkin, Trie Memory (Communications of the ACM, 1960)"
    url: "https://doi.org/10.1145/367390.367400"
  - title: "Morrison, PATRICIA: Practical Algorithm To Retrieve Information Coded in Alphanumeric (Journal of the ACM, 1968)"
    url: "https://doi.org/10.1145/321479.321481"
  - title: "Python docs: heapq"
    url: "https://docs.python.org/3/library/heapq.html"
  - title: "Python docs: tracemalloc"
    url: "https://docs.python.org/3/library/tracemalloc.html"
  - title: "Elasticsearch reference: Suggesters"
    url: "https://www.elastic.co/docs/reference/elasticsearch/rest-apis/search-suggesters"
---

## The problem

A user types "wea" into a search box. Before they type the next letter, the box should offer "weather", "weather tomorrow" and "wearable fitness tracker": the most popular searches that start with "wea". The suggestions must change on every keystroke and appear fast enough to feel instant, so the server has a few milliseconds per request, not hundreds.

The naive approach scans every known query and keeps those that start with the prefix. With 10 million known queries, that is 10 million string comparisons per keystroke. At 20,000 keystrokes per second it is 200 billion comparisons per second. That is hopeless.

A **trie** (a prefix tree, from the [Tries](../../lessons/18-tries/index.md) lesson) fixes the "find all matches" part: walk one edge per character and you are at the node whose subtree holds exactly the queries with that prefix. But the subtree under "w" may hold a million queries. Finding the 10 most popular among them is still far too slow.

The idea of this case study is to **precompute the answer at every node**. Each trie node stores its own list of the top k completions. A query becomes "walk the prefix, read the list". The hard parts are what that costs in memory, and how to keep the lists correct as popularity changes, including when a term becomes *less* popular.

## Requirements

### Functional requirements

- `suggest(prefix)` returns up to k completions (k = 10 here), most popular first. Ties break alphabetically so results are stable.
- Popularity comes from search logs: how often each full query was searched, weighted toward recent searches.
- Rankings update as new logs arrive, at least hourly. A breaking news term should appear within the hour.
- Operators can remove a term at once, for example an offensive or legally blocked query.

### Non-functional requirements

- Server-side lookup p99 under 10 ms, with the trie work itself well under 1 ms.
- Updates must never make the service return wrong or half-updated lists.
- Memory must fit on ordinary servers, so the whole index can be replicated.

### Clarifying questions worth asking

- Are suggestions personalised? This design assumes not: the same prefix gives the same answer for everyone, which makes results cacheable.
- Is it prefix-only, or should "york new" match "new york"? Prefix-only here; infix and typo tolerance are mentioned under Evolution.
- How many languages and what alphabet? This affects the number of children per node.
- How fresh must rankings be: hourly, or within seconds?

## Estimates

Illustrative assumptions:

- **10,000,000 distinct queries** kept in the index after dropping very rare ones. Average length **18 characters**.
- **5,000 searches per second** at peak. With a short client-side debounce, about 4 suggestion requests per search, so **20,000 suggest calls per second**.
- **k = 10** suggestions per prefix.

**Node count.** A trie never has more nodes than the total number of characters, here 10,000,000 × 18 = 180 million. Shared prefixes cut that down. In a synthetic test of 100,000 random strings over a 16-letter alphabet, the trie had 455,000 nodes for 803,000 characters, or 57%. Real queries share much more ("how to ...", "weather in ..."), so assume an illustrative **60 million nodes**, one third of the characters.

**Memory per node with top-k cached.** Two layouts:

| Layout | Per node | 60 M nodes |
|---|---|---|
| CPython objects: a slotted node, a children dict and a list of (score, term) tuples, k = 5 | About 310 bytes, measured with `tracemalloc` on the synthetic test | About 18.6 GB |
| Compact arrays: child edges as (char, index) pairs about 8 bytes, 10 term IDs × 4 bytes, own term ID 4 bytes | About 56 bytes | About 3.4 GB |

Add the term strings themselves: 10 M × 18 bytes ≈ 180 MB, and 10 M scores × 4 bytes ≈ 40 MB. The compact layout fits comfortably on one server, so every server can hold a full copy. The Python layout is fine for a million terms but not for sixty million nodes. Prototype in Python, then store the production index in flat arrays.

**Complexity budget.** `suggest` is O(L + k): L steps down the trie, then copy k items. For L = 18 and k = 10 that is a few dozen memory reads, comfortably under a microsecond in compiled code and a few microseconds in Python. The expensive side is updates, covered in the deep dives.

## API

Two interfaces: what the search box calls, and what the ranking pipeline calls.

```python
from typing import Protocol


class Suggester(Protocol):
    def suggest(self, prefix: str) -> list[str]: ...              # best first, at most k
    def set_score(self, term: str, score: float | None) -> None: ...  # insert, change or remove
    def remove(self, term: str) -> None: ...                       # blocklist, takes effect at once
```

Over the network, the search box calls something like `GET /suggest?q=wea&limit=10`. The response is a JSON list of strings. The prefix should be normalised the same way the index was built: lower-cased, with Unicode normalised and repeated spaces collapsed. If the server and the index normalise differently, users see suggestions disappear when they type a capital letter.

Popularity updates do not go through the public API. A ranking pipeline computes new scores in batches and either calls `set_score` for the terms that changed or builds a whole new index offline.

## Data model

Each trie node holds three things:

- `children`: a map from the next character to the child node.
- `score`: the popularity of the query that ends exactly here, or `None` if no query ends here. "wea" may be a node without being a query; "weather" is both a node and a query.
- `top`: the best k `(score, term)` pairs in this node's subtree, best first.

The key invariant is:

> `node.top` equals the best k of: the node's own term (if any) plus every term in its subtree, ordered by score descending, then term ascending.

There is a useful consequence. Any term in a node's top k is either the node's own term or is in the top k of the child whose subtree contains it. If a term were outside its child's top k, then k better terms would exist in that child's subtree, and all of them are also in the parent's subtree, so the term could not be in the parent's top k either. So a node can rebuild its list by merging its children's lists plus its own term, without looking deeper. That is what makes updates cheap.

```mermaid
flowchart TD
  R["root: car, cat"] --> C["c: car, cat"]
  R --> D["d: do"]
  C --> CA["ca: car, cat"]
  CA --> CAR["car 9"]
  CA --> CAT["cat 7"]
  CA --> CAB["cab 3"]
  D --> DO["do 5"]
```

With k = 2, every node shows its cached pair. The root's list comes only from the lists of `c` and `d`, never from the leaves directly.

## High-level design

Two paths share the index: a read path that must be fast, and an update path that can be slow but must be safe.

```mermaid
flowchart LR
  U["Search box"] --> E["Edge cache"]
  E --> S["Suggest service"]
  S --> T["In-memory trie"]
  L["Search logs"] --> A["Count aggregator"]
  A --> B["Index builder"]
  B --> O[("Snapshot store")]
  O --> S
  A --> S
```

The read path never waits for the update path. The builder writes complete snapshots; small online updates go straight to the service.

The read path, step by step:

```mermaid
sequenceDiagram
  participant U as Search box
  participant E as Edge cache
  participant S as Suggest service
  participant T as Trie
  U->>U: wait for a short pause in typing
  U->>E: GET /suggest?q=wea
  E-->>U: cached list, if fresh
  E->>S: forward on miss
  S->>T: walk w, e, a
  T-->>S: node.top
  S-->>E: 10 suggestions
  E-->>U: 10 suggestions
```

Because suggestions are not personalised, the edge cache can store the response for popular short prefixes like "w" or "we" for a minute or so. Those prefixes are also the most requested, so the cache absorbs a large share of the traffic. The client-side debounce matters as much: a fast typist produces five keystrokes in under a second, and only the last one needs an answer.

## Deep dives

### A trie with cached top-k per node

Here is the full engine. `set_score` handles insertion, increases, decreases and removal in one code path: set the score at the term's node, then recompute the cached list at every node on the path, from the leaf up to the root.

```python
import heapq


class TrieNode:
    __slots__ = ("children", "score", "top")

    def __init__(self) -> None:
        self.children: dict[str, TrieNode] = {}
        self.score: int | None = None          # set when a term ends here
        self.top: list[tuple[int, str]] = []   # best k (score, term), best first


def _rank_key(item: tuple[int, str]) -> tuple[int, str]:
    score, term = item
    return (-score, term)                      # higher score first, then alphabetical


class Autocomplete:
    """Trie where every node caches the top-k terms in its subtree."""

    def __init__(self, k: int = 5) -> None:
        self.k = k
        self.root = TrieNode()

    def _path(self, term: str) -> list[TrieNode]:
        """Nodes from the root to the end of term, creating missing nodes."""
        node, path = self.root, [self.root]
        for ch in term:
            node = node.children.setdefault(ch, TrieNode())
            path.append(node)
        return path

    def _recompute(self, node: TrieNode, prefix_term: str) -> None:
        """A node's top-k comes from its own term plus its children's top-k lists."""
        candidates = [t for child in node.children.values() for t in child.top]
        if node.score is not None:
            candidates.append((node.score, prefix_term))
        node.top = heapq.nsmallest(self.k, candidates, key=_rank_key)

    def set_score(self, term: str, score: int | None) -> None:
        """Insert a term or change its score, up or down. Cost O(L * k * children)."""
        path = self._path(term)
        path[-1].score = score
        for depth in range(len(path) - 1, -1, -1):   # bottom-up: leaf first, root last
            self._recompute(path[depth], term[:depth])

    def remove(self, term: str) -> None:
        """Drop a term, for example one on a blocklist. Nodes stay; their lists shrink."""
        self.set_score(term, None)

    def suggest(self, prefix: str) -> list[str]:
        """O(len(prefix)) to walk, O(k) to read the cached answer."""
        node = self.root
        for ch in prefix:
            node = node.children.get(ch)
            if node is None:
                return []
        return [term for _, term in node.top]
```

`_recompute` is where the invariant is maintained. It gathers the children's lists (at most k items from each child) plus the node's own term, and keeps the best k with `heapq.nsmallest`. The ranking key `(-score, term)` puts higher scores first and breaks ties alphabetically.

Why bottom-up? A node's list depends on its children's lists. If you recomputed the root first, it would merge the stale list of `c`. Going from the leaf to the root guarantees every child is already correct when its parent is rebuilt.

The animation replays the next test with k = 2. Watch which nodes change.

```anim
{
  "type": "graph",
  "title": "Trie with cached top-2 per node",
  "nodes": [
    {"id": "root", "label": "root", "col": 0, "row": 1},
    {"id": "c", "label": "c", "col": 1, "row": 0},
    {"id": "ca", "label": "ca", "col": 2, "row": 0},
    {"id": "car", "label": "car", "col": 3, "row": 0},
    {"id": "cat", "label": "cat", "col": 3, "row": 1},
    {"id": "cab", "label": "cab", "col": 3, "row": 2},
    {"id": "d", "label": "d", "col": 1, "row": 3},
    {"id": "do", "label": "do", "col": 2, "row": 3}
  ],
  "edges": [
    {"from": "root", "to": "c"},
    {"from": "c", "to": "ca"},
    {"from": "ca", "to": "car"},
    {"from": "ca", "to": "cat"},
    {"from": "ca", "to": "cab"},
    {"from": "root", "to": "d"},
    {"from": "d", "to": "do"}
  ],
  "frames": [
    {"active": [], "status": {"root": "car,cat", "c": "car,cat", "ca": "car,cat", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "Each node caches its best two terms; scores are car 9, cat 7, cab 3, do 5."},
    {"active": ["root", "c", "ca"], "edges": [["root", "c"], ["c", "ca"]], "status": {"root": "car,cat", "c": "car,cat", "ca": "car,cat", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "suggest('ca') walks two edges and returns the cached list car, cat."},
    {"active": ["cab"], "status": {"root": "car,cat", "c": "car,cat", "ca": "car,cat", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "set_score('cab', 10) starts at the leaf, whose own list is just cab."},
    {"active": ["ca"], "edges": [["ca", "cab"]], "status": {"root": "car,cat", "c": "car,cat", "ca": "cab,car", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "ca merges its children's lists, and cab 10 now beats car 9."},
    {"active": ["c", "root"], "edges": [["c", "ca"], ["root", "c"]], "status": {"root": "cab,car", "c": "cab,car", "ca": "cab,car", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "c and root repeat the merge, so only four nodes change."},
    {"active": ["cab", "ca", "c", "root"], "edges": [["ca", "cab"], ["c", "ca"], ["root", "c"]], "status": {"root": "car,cat", "c": "car,cat", "ca": "car,cat", "car": "car", "cat": "cat", "cab": "cab", "d": "do", "do": "do"}, "caption": "set_score('cab', 1) recomputes the same path and cat returns from its child list."}
  ],
  "caption": "Badges show each node's cached list. Updates touch only the path to the term."
}
```

Notice two things. A query touches only the prefix path and returns a stored list. An update also touches only one path: the nodes for `d` and `do` never change, however many terms the trie holds.

The tests cover a rise, a fall and a removal. The fall is the interesting case: when `cab` drops to 1, `cat` must come back into the top 2, even though `cat` was not in `c`'s cached list at that moment. It comes back because `ca` rebuilds from its children, and `cat`'s own list still holds `cat`.

```python
ac = Autocomplete(k=2)
for term, score in [("car", 9), ("cat", 7), ("cab", 3), ("do", 5)]:
    ac.set_score(term, score)
assert ac.suggest("ca") == ["car", "cat"]
assert ac.suggest("") == ["car", "cat"]
assert ac.suggest("d") == ["do"] and ac.suggest("x") == []
ac.set_score("cab", 10)                      # a rise: cab climbs to the top
assert ac.suggest("c") == ["cab", "car"]
ac.set_score("cab", 1)                       # a fall: cat must come back
assert ac.suggest("c") == ["car", "cat"]
ac.remove("car")
assert ac.suggest("c") == ["cat", "cab"]
```

A randomised test compares every answer against a brute-force scan over a dictionary of scores. It uses a three-letter alphabet so that prefixes collide constantly:

```python
import random
import string


def brute_force(scores: dict[str, int], prefix: str, k: int) -> list[str]:
    matches = [(s, t) for t, s in scores.items() if t.startswith(prefix)]
    return [t for _, t in sorted(matches, key=_rank_key)[:k]]


def random_test(rounds: int = 3_000, seed: int = 1) -> None:
    rng = random.Random(seed)
    ac, scores = Autocomplete(k=3), {}
    for _ in range(rounds):
        term = "".join(rng.choice("abc") for _ in range(rng.randint(1, 4)))
        if rng.random() < 0.15 and term in scores:
            ac.remove(term)
            del scores[term]
        else:
            scores[term] = rng.randint(0, 50)
            ac.set_score(term, scores[term])
        prefix = term[: rng.randint(0, len(term))]
        assert ac.suggest(prefix) == brute_force(scores, prefix, 3)


random_test()
```

**Cost of an update.** For a term of length L, `set_score` rebuilds L + 1 nodes. Each rebuild merges up to (number of children × k) candidates. Near the root a node may have 40 children (letters, digits, space), so 400 candidates; deep nodes usually have one or two children. For L = 18 and k = 10, an update is on the order of 1,000 candidate comparisons. That is fine for thousands of updates per second, and far too slow to rescore all 10 million terms every hour one by one. That leads to batch building.

### The memory maths, and how to cut it

Caching k terms at every node multiplies storage: 60 million nodes × 10 entries is 600 million list slots. The compact estimate of 3.4 GB works, but it is worth knowing the levers.

**Store term IDs, not strings.** Each list entry is a 4-byte ID into a term table. The score lives in the term table, so the list does not need to repeat it. This is already in the 56-byte estimate.

**Cache only where the subtree is large.** Deep nodes have few terms below them. A node under "weather tomorrow in" might hold 30 terms; finding the best 10 by walking that subtree costs about the same as reading a cached list. Cache top-k only at nodes whose subtree holds more than some threshold T terms, say T = 1,000 (illustrative), and walk the subtree everywhere else. Each term is counted in the subtree of at most L + 1 nodes, so the number of nodes with more than T terms is at most N × (L + 1) / T. For N = 10 million, L = 18 and T = 1,000, that is at most about 190,000 cached lists instead of 60 million. Queries on deep prefixes now cost a walk of up to T terms, which is still well under a millisecond.

**Compress chains.** Many nodes have exactly one child: "weather tomorro" leads only to "weather tomorrow". A **radix tree** (also called a compressed trie, or PATRICIA tree) stores the whole chain as one edge labelled with a string. A single-child node can never have a different top-k from its child unless it has its own term, so the merged edge loses nothing.

**Smaller k deeper down.** Users rarely scroll past the first few suggestions on long prefixes. Some systems show fewer suggestions as the prefix grows.

| Lever | Memory effect (illustrative) | Cost |
|---|---|---|
| Term IDs instead of strings | Each list entry 4 bytes, not 20 to 60 | One extra lookup per suggestion |
| Cache only when subtree > T terms | 60 M lists down to about 0.19 M | Deep queries walk up to T terms |
| Radix tree | Removes single-child chains; often a large cut in node count | More complex inserts that split edges |
| Compact arrays instead of objects | About 310 → 56 bytes per node | Harder to update in place; favours rebuilds |

### Keeping rankings fresh

Popularity changes all the time. Three questions decide the update design: how scores are computed, how often they change, and how changes reach the trie.

**Scores: decayed counts.** A plain all-time count would rank a query from five years ago above this week's news. A common fix is an **exponentially decayed count**: each search contributes weight 1 when it happens, and that weight halves every half-life, for example one week. The catch is that, done literally, every term's score shrinks every hour, so every term changes and every trie path must be rebuilt.

The trick is to notice that decay multiplies *every* score by the same factor. Multiplying all scores by the same positive number never changes their order. So instead of shrinking old searches, give new searches a growing weight: a search at time t adds 2^(t / half-life). Only terms that were actually searched change. This idea is sometimes called **forward decay**.

```python
class ForwardDecayScores:
    """Exponentially decayed counts without touching every term each hour.

    A search at time t adds 2 ** ((t - t0) / half_life). Every stored score would be
    multiplied by the same factor to decay it, so the ranking never needs that step.
    """

    def __init__(self, half_life_hours: float = 168.0, t0: float = 0.0) -> None:
        self.half_life = half_life_hours
        self.t0 = t0
        self.raw: dict[str, float] = {}

    def record(self, term: str, t_hours: float, count: int = 1) -> float:
        weight = 2.0 ** ((t_hours - self.t0) / self.half_life)
        self.raw[term] = self.raw.get(term, 0.0) + count * weight
        return self.raw[term]

    def decayed(self, term: str, now_hours: float) -> float:
        """The classic decayed count, for display and tests."""
        return self.raw.get(term, 0.0) * 2.0 ** (-(now_hours - self.t0) / self.half_life)


scores = ForwardDecayScores(half_life_hours=168.0)
ranker = Autocomplete(k=2)
ranker.set_score("weather", scores.record("weather", t_hours=0, count=10))
ranker.set_score("webinar", scores.record("webinar", t_hours=168, count=6))
assert abs(scores.decayed("weather", 168) - 5.0) < 1e-9   # one half-life later: 10 -> 5
assert ranker.suggest("we") == ["webinar", "weather"]      # 6 fresh beats 5 decayed
```

The test shows the effect. "weather" got 10 searches a week ago, which decays to 5 today. "webinar" got 6 searches today. Ranking by the raw forward-decayed scores puts "webinar" first, which matches the decayed counts. The raw scores grow without bound, so the builder re-bases `t0` to the current time during each full rebuild to keep the numbers in a safe floating-point range.

**Applying changes: online, batch, or both.**

- **Online updates** call `set_score` for each changed term. At about 1,000 comparisons per update, a service can absorb tens of thousands of changes per hour without noticing. This is how removals and trending terms take effect within seconds.
- **Batch rebuilds** construct a fresh index from a full score snapshot. Insert every term first, then fill the cached lists in one post-order pass, children before parents. Each node is merged exactly once, so the total cost is proportional to (number of nodes × k), with no repeated path rebuilds.

```python
def build(scores: dict[str, int], k: int = 5) -> Autocomplete:
    """Offline build: insert every term, then fill top-k in one post-order pass."""
    ac = Autocomplete(k)
    for term, score in scores.items():
        ac._path(term)[-1].score = score
    stack = [(ac.root, "", False)]
    while stack:                              # iterative post-order: children first
        node, prefix, children_done = stack.pop()
        if children_done:
            ac._recompute(node, prefix)
            continue
        stack.append((node, prefix, True))
        for ch, child in node.children.items():
            stack.append((child, prefix + ch, False))
    return ac


snapshot = {"car": 9, "cat": 7, "cab": 3, "do": 5, "dog": 8}
built = build(snapshot, k=2)
assert built.suggest("c") == ["car", "cat"] and built.suggest("do") == ["dog", "do"]
online = Autocomplete(k=2)
for term, score in snapshot.items():
    online.set_score(term, score)
for prefix in ["", "c", "ca", "d", "do", "dog", "z"]:
    assert built.suggest(prefix) == online.suggest(prefix)
```

The test confirms that a batch build and a sequence of online updates produce identical answers for every prefix.

A practical design combines them: rebuild the full index every few hours from the complete log aggregate, ship it to every server as an immutable snapshot, and apply only the hour's changes online on top. The server swaps snapshots by replacing one reference, so readers always see either the old index or the new one, never a half-built mix.

```mermaid
flowchart LR
  L["Hourly log counts"] --> F["Forward-decayed scores"]
  F --> B["Post-order build"]
  BL["Blocklist"] --> B
  B --> N["New snapshot"]
  N --> SW["Atomic swap"]
  F --> ON["Online set_score for changed terms"]
  BL --> ON
  SW --> LIVE["Live index"]
  ON --> LIVE
```

Both paths read the same blocklist, so a removed term stays removed after the next swap. The online path only touches terms whose scores changed since the last snapshot.

**Removals must win.** If an operator removes a term, the next snapshot must not bring it back. Keep the blocklist as an input to the builder as well as an online `remove` call.

### Serving at 20,000 requests per second

The trie lookup is the cheap part. The rest of the read path decides the latency users feel.

- **Debounce on the client.** Send a request only after a short pause in typing, and cancel requests that are no longer the latest. This cuts the request rate most for fast typists, and it removes the bug where a slow answer for "we" arrives after the answer for "wea" and overwrites it.
- **Cache popular prefixes at the edge.** One- and two-character prefixes are a tiny key space and the most requested. A short TTL keeps them fresh enough.
- **Replicate, do not shard, the index.** At 3.4 GB the whole index fits on every server. Sharding by first letter would make load uneven, because far more queries start with "s" than with "x". Replication keeps every server able to answer every prefix, and you add servers for throughput.
- **Normalise once.** Normalise in the builder and in the service with the same function, shipped as shared code.

## Bottlenecks and failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| Hot prefixes | One- and two-letter prefixes dominate traffic | Edge cache with a short TTL; precompute their responses |
| Slow full rebuild | Rankings lag for hours as the index grows | Post-order build in compiled code; incremental online layer on top |
| Half-built index served | Missing or inconsistent suggestions during a deploy | Build offline, swap a single reference atomically, keep the old snapshot for rollback |
| Removed term returns | A blocked query reappears after the next rebuild | Feed the blocklist into the builder, not only into online removes |
| Out-of-order responses | Suggestions for an older prefix overwrite newer ones | Client cancels stale requests or drops responses that do not match the current text |
| Memory blow-up | Process grows past its limit as the vocabulary grows | Subtree threshold for caching, radix compression, term IDs |
| Spam or manipulation | Bots search a term repeatedly to push it up | Count unique users per term, cap per-user contributions, review new risers |

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Trie with top-k at every node (our baseline) | O(L + k) lookups; simple updates along one path | k entries per node: the most memory | Up to a few million terms, or with compact arrays |
| Top-k only above a subtree threshold | Far less memory | Deep prefixes walk a small subtree | Large vocabularies |
| Plain trie, search subtree per query | Least memory, trivial updates | A short prefix can scan millions of terms | Small dictionaries only |
| Sorted array of terms plus binary search | Very compact; the matching range is contiguous | Top-k inside a range needs a range-max structure, such as a segment tree | Static dictionaries rebuilt offline |
| Precomputed map from every prefix to its top-k | Fastest reads: one hash lookup | Stores every prefix of every term; slow to update | Small, very hot vocabularies |
| Finite-state transducer, as some search libraries use | Very compact; shares suffixes as well as prefixes | Complex to build; usually immutable | Large, mostly static indexes inside a search engine |

## Evolution

**At 10× (100 million terms, 200,000 requests per second).** The compact index grows to tens of gigabytes. Apply the subtree threshold and radix compression first; together they usually bring the index back under the memory of one server. Request volume is handled by more replicas and a larger share of edge-cached prefixes. Full rebuilds become a scheduled offline job, with online updates restricted to trending terms and removals.

**At 100× (many languages and personalisation).** Build one index per language or market, and route by the user's locale. Personalisation breaks edge caching, so split the result: a global top-k from the trie, merged at query time with a small per-user list (recent searches) scored on the fly. Typo tolerance needs more than a trie walk: search the trie for prefixes within edit distance one of the typed text, which multiplies the number of paths explored, so it is usually limited to longer prefixes. A learned ranking model can re-order the top 50 candidates from the trie, but the trie still does the cheap first cut.

## Interview walkthrough

This question appears both as a coding task ("implement a trie with top-k suggestions") and as a system design task. A 45-minute plan that covers both:

| Minutes | Phase | What to say and do |
|---|---|---|
| 0–4 | Clarify | k? Personalised? Prefix-only? How fresh? Number of terms and request rate. |
| 4–8 | Estimate | 10 M terms × 18 chars; about 60 M nodes; 20,000 suggest calls/s; memory per node with and without top-k. |
| 8–12 | Approach | Scan is O(N); plain trie still searches the subtree; cache top-k per node makes reads O(L + k). State the invariant. |
| 12–25 | Code | `TrieNode`, `_recompute`, bottom-up `set_score`, `suggest`. Explain why the merge only needs children's lists. |
| 25–30 | Test | k = 2 example: rise, fall, removal. Mention a brute-force differential test. |
| 30–38 | Design | Memory levers; forward decay; batch post-order build plus online layer; snapshot swap. |
| 38–45 | Wrap up | Edge caching, debounce, replication over sharding; 10× and 100× changes. |

Likely follow-ups:

- **"What happens when a term's score decreases?"** Recompute every node on its path from the children's lists, bottom-up. A term that should re-enter a node's top-k is still in the list of the child that contains it, so nothing deeper needs to be read.
- **"Why not sort all completions at query time?"** For short prefixes the subtree holds a large share of all terms. Sorting it per keystroke is O(m log m) for m matches, which is millions of operations.
- **"How do you remove an offensive suggestion right now?"** Call `remove` on every replica, which recomputes one path, and add the term to the builder's blocklist so it never returns.

## Further reading

- [Fredkin, Trie Memory (1960)](https://doi.org/10.1145/367390.367400): the paper that named the trie.
- [Morrison, PATRICIA (1968)](https://doi.org/10.1145/321479.321481): the compressed trie behind radix trees.
- [Python docs: heapq](https://docs.python.org/3/library/heapq.html): `nsmallest` and `nlargest`, used to keep each node's best k.
- [Python docs: tracemalloc](https://docs.python.org/3/library/tracemalloc.html): how the per-node memory figures in this case study were measured.
- [Elasticsearch reference: Suggesters](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/search-suggesters): an example of a production search engine's completion feature, built on a compact in-memory structure.
