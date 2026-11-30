---
title: "Design a real-time leaderboard"
subtitle: "Case study 3: ranks and top-k over millions of changing scores"
---

<!-- layout: title -->
# Design a real-time leaderboard
A heap for the top k, a Fenwick tree for every rank

???
Ten million players, and every match changes a score. The home screen wants the top ten and your exact rank, both fresh within a second. In this case study we split that into two questions and give each its own data structure.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **10 M** players, scores from **0 to 1,000,000**
- **20,000** submits/s and **50,000** rank lookups/s
- **8 MB** Fenwick tree: one counter per possible score
- **~20** steps per rank query or update

???
These are illustrative numbers. The key one is the Fenwick tree size: it depends on the score range, not on the number of players. A million buckets in a typed array is eight megabytes, and log base two of a million is about twenty.

---

<!-- layout: compare -->
# Why the obvious answers fail
## Sorted array of players
- Top 10 is trivial
- Each update shifts millions of entries
- About 40 MB of memory moved per update
## Scan to count higher scores
- No extra structure at all
- 10 M comparisons per rank lookup
- 50,000 lookups/s makes it impossible

???
A sorted array makes reads easy and writes impossible. Scanning makes writes easy and reads impossible. We need a structure where both sides are logarithmic.

---

<!-- layout: statement -->
# Rank = 1 + players − prefix(score)
Count the players at or below your score; everyone else is above you.

???
This is competition ranking: tied players share a rank, and the next rank skips ahead. The Fenwick tree gives the count of players with score less than or equal to yours as a prefix sum. Subtract from the total and add one.

---

<!-- layout: code -->
# Fenwick add and prefix
```python
def add(self, i, delta):
    i += 1
    while i <= self.n:
        self.tree[i] += delta
        i += i & -i          # up: add the lowest set bit

def prefix(self, i):
    i += 1
    total = 0
    while i > 0:
        total += self.tree[i]
        i -= i & -i          # down: clear the lowest set bit
    return total
```

???
Each cell covers a block of buckets whose length is the lowest set bit of its index. An update climbs by adding that bit; a query descends by clearing it. Both loops run about log of S times.

---

<!-- layout: anim -->
# A rank query, then an update
```anim
{
  "type": "array",
  "title": "Fenwick rank query and update",
  "frames": [
    {"values": [0, 1, 0, 1, 0, 2, 0, 1], "caption": "Players per score bucket 0 to 7, from scores 1, 3, 5, 5 and 7."},
    {"values": ["-", 0, 1, 0, 2, 0, 2, 0, 5], "muted": [0], "caption": "Fenwick cell i sums the (i & -i) buckets that end at bucket i-1."},
    {"values": ["-", 0, 1, 0, 2, 0, 2, 0, 5], "muted": [0], "pointers": {"i": 6}, "highlight": [6], "caption": "rank for score 5 needs prefix(5), so start at cell 6, which holds buckets 4-5."},
    {"values": ["-", 0, 1, 0, 2, 0, 2, 0, 5], "muted": [0], "pointers": {"i": 4}, "highlight": [4], "done": [6], "caption": "Dropping the lowest set bit turns 6 into 4; cell 4 holds buckets 0-3."},
    {"values": ["-", 0, 1, 0, 2, 0, 2, 0, 5], "muted": [0], "done": [4, 6], "caption": "4 of 5 players score 5 or less, so one is higher and the rank is 2."},
    {"values": ["-", 0, 1, 0, 1, 0, 2, 1, 5], "muted": [0], "highlight": [4, 7, 8], "caption": "Moving player 2 from 3 to 6 subtracts at cells 4, 8 and adds at cells 7, 8."}
  ],
  "caption": "Cell 0 is unused. A query or update visits at most about log2(n) cells."
}
```
Two cells answer the query; four writes move a player.

???
Five players score one, three, five, five and seven. To rank a player on five we need prefix of five: start at cell six, clear the lowest bit to reach cell four, and we have four players at or below. One player is above, so the rank is two. Moving a player from three to six subtracts at cells four and eight and adds at cells seven and eight.

---

<!-- layout: bullets -->
# Top k with a min-heap
- Heap of `(score, -player)`: the **weakest member** sits at the root
- Outsider beats the root: evict it and join
- Member improves: push a new entry; the old one goes **stale**
- Skip stale entries when they reach the root: **lazy deletion**

???
The top k changes far less often than scores do. Keeping the weakest member at the root makes the entry test a single comparison. Rather than searching the heap to delete an old entry, we leave it and skip it later.

---

<!-- layout: statement -->
# When a member falls out, the heap cannot know who replaces it
So rebuild the top k from the Fenwick tree, in O(k log S).

???
The heap knows nothing about players outside it. If a member drops below the weakest member, an outsider might deserve the place. We walk down from the best score with Fenwick descents, which takes k times log S steps. In a best-score-ever game, scores never fall, so this never happens.

---

<!-- layout: diagram -->
# Serving architecture
```mermaid
flowchart LR
  GS["Game servers"] --> API["Score API"]
  API --> DB[("Score store")]
  API --> Q["Change stream"]
  Q --> R1["Rank server 1"]
  Q --> R2["Rank server 2"]
  C["Clients"] --> R1
  C --> R2
```
Events carry the old and the new score.

???
The score store is the durable truth and rejects out-of-date versions. Each change event carries both the old and new score, so a rank server applies it with two Fenwick updates and needs no large player map. Rank servers are replicated, because the counting structure is only eight megabytes.

---

<!-- layout: compare -->
# Fenwick vs ordered structures
## Fenwick over score buckets
- O(log S), memory independent of players
- Bounded integer scores only
- Merge shards by adding counters
## Order-statistic tree or skip list
- O(log n), one node per player
- Any key: floats, exact tie-breaks
- Positional lists built in

???
If scores are small integers, the Fenwick tree is smaller and simpler, and counts from shards simply add up. If scores are floats or you need exact tie-breaking and lists at any position, index the players instead. Redis sorted sets are an example of the skip list approach.

---

<!-- layout: bullets -->
# Failure modes to plan for
- **Reordered events**: per-player versions in the store
- **Count drift**: rebuild from the store; alert on mismatched totals
- **End-of-season burst**: batch deltas per bucket
- **Forged scores**: only game servers may submit

???
Most leaderboard bugs are not in the data structure but in the event flow. Versions stop a delayed message from overwriting a newer score. A periodic check that the Fenwick total equals the player count catches drift early.

---

<!-- layout: quiz -->
# Scores become floats. What is the simplest exact fix?
- Keep the Fenwick tree, one bucket per float value
- Switch to an order-statistic tree or skip list (correct)
- Use the top-k heap for all ranks
- Sort all players on every query

???
You cannot allocate a counter per possible float value. An ordered structure over players handles any comparable key in log n time. Coarse buckets would also work, but they give only approximate ranks.

---

<!-- layout: recap -->
# Recap
- Split the problem: **heap** for the top k, **counts** for rank
- Fenwick tree: O(log S) update and rank, size set by the score range
- Lazy deletion keeps heap updates cheap; rebuild when a member falls out
- Ordered trees and skip lists win for arbitrary keys
- Versions and old-plus-new events keep replicas correct

???
The top of the table and the rank of everyone else are different questions, and each gets its own structure. The Fenwick tree's size depends on the score range, which makes it tiny and easy to replicate. Know when to switch to an ordered structure, and remember the event flow is where production bugs live.
