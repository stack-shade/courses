---
title: "Design an autocomplete engine"
subtitle: "Case study 2: top-k suggestions on every keystroke"
---

<!-- layout: title -->
# Design an autocomplete engine
Tries, cached top-k per node, and rankings that stay fresh

???
Every keystroke in a search box asks the same question: what are the most popular queries that start with what I have typed so far? In this case study we answer it in microseconds with a trie that stores its answers in advance. Then we work out what that costs in memory and how to keep the answers fresh.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **10 M** distinct queries, **18** characters on average
- **~60 M** trie nodes after prefix sharing
- **20,000** suggest calls per second at peak
- **56 bytes** per node compact, about **310** in CPython

???
These numbers are illustrative. Sixty million nodes is a guess at one third of all characters, because real queries share many prefixes. The compact layout fits in about three and a half gigabytes, while plain Python objects would need about eighteen.

---

<!-- layout: compare -->
# Why a plain trie is not enough
## Plain trie
- Walk to the prefix node in **O(L)**
- Then search its whole subtree
- Prefix "w" may hold a million terms
## Cached top-k
- Walk to the prefix node in **O(L)**
- Read its stored list in **O(k)**
- Cost no longer depends on subtree size

???
The trie finds the matching subtree quickly, but short prefixes have enormous subtrees. Sorting them on every keystroke is far too slow. Storing the best k at each node turns the query into a walk plus a copy.

---

<!-- layout: diagram -->
# Top-2 cached at every node
```mermaid
flowchart TD
  R["root: car, cat"] --> C["c: car, cat"]
  R --> D["d: do"]
  C --> CA["ca: car, cat"]
  CA --> CAR["car 9"]
  CA --> CAT["cat 7"]
  CA --> CAB["cab 3"]
```
A node's list is built only from its children's lists and its own term.

???
Here k is two. The root never looks at the leaves directly; it merges the lists of c and d. That works because any term in a node's top k must also be in the top k of the child that contains it.

---

<!-- layout: code -->
# The recompute step
```python
def _recompute(self, node, prefix_term):
    candidates = [t for child in node.children.values()
                  for t in child.top]
    if node.score is not None:
        candidates.append((node.score, prefix_term))
    node.top = heapq.nsmallest(self.k, candidates,
                               key=_rank_key)
```

???
This is the whole invariant in six lines. Gather each child's list, add the node's own term, and keep the best k. The ranking key sorts by score descending and then alphabetically, so ties are stable.

---

<!-- layout: anim -->
# A query, a rise and a fall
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
Only nodes on one path ever change.

???
First, suggest c a walks two edges and returns the cached list. Then cab jumps to a score of ten, and we rebuild from the leaf up: cab, then ca, then c, then the root. When cab falls back to one, the same path rebuilds and cat returns, because cat was still in its own child's list. The d branch is never touched.

---

<!-- layout: statement -->
# Rebuild bottom-up, never top-down
A parent merges its children's lists, so every child must already be correct.

???
If you rebuilt the root first, it would merge a stale list from c. Going from the leaf to the root fixes this. Each update costs about the term length times the merge size, roughly a thousand comparisons for an eighteen character term.

---

<!-- layout: bullets -->
# Cutting memory
- Store **term IDs**, not strings, in each list
- Cache top-k only where the subtree holds more than **T** terms
- **Radix tree**: collapse single-child chains into one edge
- Flat arrays instead of objects: about **310 to 56** bytes per node

???
The biggest lever is the threshold. Nodes with more than T terms below them number at most N times L plus one, divided by T. For ten million terms and T of one thousand, that is about one hundred and ninety thousand lists instead of sixty million.

---

<!-- layout: compare -->
# Two ways to apply new scores
## Online updates
- `set_score` per changed term
- About 1,000 comparisons each
- Seconds to take effect
## Batch rebuild
- Insert all, then one post-order pass
- Every node merged exactly once
- Ship as a snapshot, swap atomically

???
Online updates are perfect for removals and trending terms. Rescoring all ten million terms that way would be wasteful, so a full rebuild runs every few hours and is shipped as an immutable snapshot. Readers always see a complete index, old or new.

---

<!-- layout: bullets -->
# Forward decay keeps updates small
- Decay multiplies **every** score by the same factor
- Same factor for all means the **order never changes**
- So weight new searches by **2^(t / half-life)** instead
- Only searched terms change; re-base during rebuilds

???
A literal decayed count changes every term every hour, which would rebuild every path. Since decay is a common factor, we can instead make new searches heavier over time. The ranking is the same, and only the terms that were actually searched need an update.

---

<!-- layout: diagram -->
# The read path
```mermaid
sequenceDiagram
  participant U as Search box
  participant E as Edge cache
  participant S as Suggest service
  U->>E: GET /suggest?q=wea
  E-->>U: cached list, if fresh
  E->>S: forward on miss
  S-->>E: 10 suggestions
  E-->>U: 10 suggestions
```

???
The search box waits for a short pause in typing before it sends a request. Short prefixes are few and very popular, so an edge cache with a short lifetime answers many of them. The service itself only walks the trie and copies a list.

---

<!-- layout: quiz -->
# cab's score falls below cat's. What must happen?
- Nothing: lists only change on increases
- Rebuild the whole trie
- Rebuild the nodes on cab's path, leaf to root (correct)
- Rebuild only the root's list

???
Decreases matter because a term may need to leave a list and another must take its place. The replacement is always in some child's list on the same path, so rebuilding that path bottom-up is enough. A full rebuild works but is far more work than needed.

---

<!-- layout: recap -->
# Recap
- Trie walk plus cached list: **O(L + k)** per keystroke
- Lists merge from children, so updates touch **one path**
- Memory: IDs, subtree threshold, radix tree, flat arrays
- Forward decay plus snapshots keep rankings fresh
- Debounce, edge cache, and replicate the index

???
The core trick is to pay at update time so that reads are trivial. The invariant about children's lists makes updates cheap and correct, even for decreases. Around that core, memory levers and a snapshot pipeline make it practical at tens of millions of terms.
